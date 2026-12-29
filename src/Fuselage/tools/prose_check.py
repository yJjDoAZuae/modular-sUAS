"""Find broken sentences in documentation prose: fragments, cut-off verb phrases, and noun phrases
standing where a clause belongs.

**Why this exists.** Documents written for this project, open questions above all, have repeatedly
carried sentences that are not sentences: "Between curved segments it is not." (the verb phrase
stops at "not"), "One rule with the rounded rectangle's corners." (no verb), "The section OpenVSP
draws, so an import and an export pass the check." (a noun phrase used as if it were a clause).
Each was rejected on reading. Rereading did not catch them reliably, because the writer supplies
the missing words without noticing; a parser does not.

**What it is and is not.** It parses each sentence with spaCy's English model and reports the
three patterns above. It does not judge vagueness, jargon or whether a claim is right, and its
parser mistakes some verbs for nouns ("names", "form", "steps"), so **a finding is a place to
look, not a verdict**. Every finding is either rewritten or read and judged sound; none is
suppressed, for the reason `doc_check.py` gives.

By default it reads only the paragraphs that contain lines changed since a git revision, because
the point is to stop new broken sentences, and the older text would bury them:

    python prose_check.py doc/design/oml.md                 # paragraphs changed since HEAD
    python prose_check.py --base 7c0bd91 doc/design/oml.md  # changed since a revision
    python prose_check.py --against ../other/clone doc/design/oml.md   # changed against a copy
    python prose_check.py --all doc/design/oml.md           # every paragraph

Exit code is 1 when anything is found.

What is skipped, each because it is a recognized form rather than a broken sentence: tables, code
and display math; headings and image lines; figure captions (`*Figure N.*`), which are
conventionally noun phrases; a list item that is a noun phrase, as in a list of places or keys;
and a leading label such as `*Benefits.*` or `**Exact to intent.**`, which is removed before the
sentence after it is read.
"""

from __future__ import annotations

import argparse
import difflib
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spacy.language import Language
    from spacy.tokens import Doc

#: The repository root, from `src/Fuselage/tools`.
ROOT = Path(__file__).resolve().parents[3]

#: The English model the parse uses. The small one: the medium one was tried on oml.md and made
#: the same noun-for-verb mistakes on the same sentences.
MODEL = "en_core_web_sm"


class Kind(Enum):
    """What is wrong with a sentence."""

    CUT_OFF = "cut-off verb phrase"
    NO_VERB = "no main verb"
    NOUN_AS_CLAUSE = "noun phrase used as a clause"


@dataclass(frozen=True)
class Finding:
    """One broken sentence: the file, the line its paragraph starts on, what is wrong, and the
    sentence as read (math, code and links replaced)."""

    path: str
    line: int
    kinds: tuple[Kind, ...]
    sentence: str


@dataclass(frozen=True)
class Paragraph:
    """A run of prose lines joined into one string, with the line numbers it spans."""

    first: int
    last: int
    text: str
    list_item: bool
    caption: bool


#: A sentence ending on an auxiliary or "not" has lost the rest of its verb phrase ("it is not.").
CUT_OFF_END = re.compile(
    r"\b(is|are|was|were|be|been|does|do|did|has|have|had|can|cannot|could|will|would|"
    r"should|may|might|must|not)\s*[.!?]$",
    re.IGNORECASE,
)

#: ...unless the auxiliary closes a comparison whose verb is in the main clause: "as a rounded
#: rectangle's corner is", "wherever the file does", "than OpenVSP does".
COMPARISON = re.compile(r"\b(as|than|wherever|whenever|where|so)\b(?:\W+\w+){0,8}\W*$", re.I)

#: The plans' status word, which ends sentences such as "IP-OML-74 is to do." without cutting
#: anything off.
STATUS_END = re.compile(r"\bto do\s*[.!?]$", re.I)

#: A leading label: italic ("*Benefits.*"), bold ("**Exact to intent.**"), or a schema entry's
#: name and the OpenVSP type it is ("**`superellipse`** — OpenVSP's `SUPER_ELLIPSE`.").
LABEL = re.compile(
    r"^(\*\*`[^`]+`\*\*(?:\s*—\s*[^.]*\.)?|\*\*[^*]{1,80}?[.:]\*\*|\*[^*]{1,60}?[.:]\*)\s*"
)

#: A Markdown list marker.
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")

#: Lines that are not prose.
NOT_PROSE = ("|", "#", "![", "<", ">", "---", "```")


def paragraphs(lines: list[str]) -> Iterator[Paragraph]:
    """The prose paragraphs of a Markdown page, each list item its own paragraph."""
    buf: list[str] = []
    first = 0
    list_item = False
    in_code = in_math = False

    def flush(last: int) -> Iterator[Paragraph]:
        if buf:
            text = " ".join(buf)
            yield Paragraph(first, last, text, list_item, text.startswith("*Figure"))

    for n, line in enumerate(lines, 1):
        s = line.strip()
        fence = s.startswith("```")
        math = s == "$$"
        block = in_code or in_math or fence or math or not s or s.startswith(NOT_PROSE)
        if fence:
            in_code = not in_code
        if math:
            in_math = not in_math
        marker = LIST_MARKER.match(line)
        if block or marker:
            yield from flush(n - 1)
            buf = []
            if block:
                continue
            list_item = True
            first = n
            s = line[marker.end() :].strip() if marker else s
        elif not buf:
            list_item = False
            first = n
        buf.append(s)
    yield from flush(len(lines))


def mask(text: str) -> str:
    """The paragraph with math, code and link targets replaced by plain words, so the parser reads
    the sentence around them rather than their symbols."""
    text = LABEL.sub("", text)
    text = re.sub(r"\$\$.*?\$\$", " X ", text)
    text = re.sub(r"\$[^$]+\$", "X", text)
    text = re.sub(r"`[^`]+`", "X", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "")
    return re.sub(r"(?<![\w*])\*(?=\S)|(?<=\S)\*(?![\w*])", "", text)


def load_model() -> Language:
    """spaCy's English pipeline, without the parts this check does not read."""
    import spacy

    return spacy.load(MODEL, disable=["ner", "lemmatizer"])


def clause_kinds(doc: Doc) -> set[Kind]:
    """What is wrong with one clause's parse, judged by its root."""
    kinds: set[Kind] = set()
    for root in (t for t in doc if t.dep_ == "ROOT"):
        words = [t for t in root.subtree if not t.is_punct]
        if len(words) <= 3:
            continue
        if root.pos_ not in ("VERB", "AUX"):
            kinds.add(Kind.NO_VERB)
            continue
        # A noun phrase standing where a clause belongs ("The section OpenVSP draws, so ...") is
        # parsed with two subjects before the verb, or with a subject hung on the verb's subject.
        subj = ("nsubj", "nsubjpass")
        subjects = [c for c in root.children if c.dep_ in subj and c.i < root.i]
        stray = [t for s in subjects for t in s.children if t.dep_ in subj]
        if len(subjects) >= 2 or stray:
            kinds.add(Kind.NOUN_AS_CLAUSE)
    return kinds


def sentence_kinds(nlp: Language, sentence: str, *, noun_phrase_ok: bool) -> tuple[Kind, ...]:
    """What is wrong with one sentence. Each half of a semicolon is judged as a clause of its own,
    since a verbless half ("between curves, the curve OpenVSP draws") is the same fault, unless a
    colon comes first: then the semicolons separate the items of a series, which may be noun
    phrases. A list item may be a noun phrase too, with or without a clause inside it."""
    s = LABEL.sub("", sentence).strip()
    if not re.search(r"[A-Za-z]{2}", s):
        return ()
    kinds: set[Kind] = set()
    end = CUT_OFF_END.search(s)
    if end and not STATUS_END.search(s) and not COMPARISON.search(s[: end.start()] + " x"):
        kinds.add(Kind.CUT_OFF)
    continuation = s[:1].islower()
    colon_first = ":" in s and (";" not in s or s.index(":") < s.index(";"))
    for part in [s] if colon_first else s.split(";"):
        part = part.strip()
        if len(part.split()) < 4:
            continue
        found = clause_kinds(nlp(part))
        if noun_phrase_ok or continuation:
            found.discard(Kind.NO_VERB)
        if noun_phrase_ok:
            found.discard(Kind.NOUN_AS_CLAUSE)
        kinds |= found
    return tuple(k for k in Kind if k in kinds)


def changed_lines(old: str, new: str) -> set[int]:
    """The 1-based line numbers of `new` that are not in `old`."""
    out: set[int] = set()
    sm = difflib.SequenceMatcher(a=old.splitlines(), b=new.splitlines(), autojunk=False)
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            out.update(range(j1 + 1, j2 + 1))
    return out


def git_text(base: str, path: Path) -> str:
    """The file as it was at a git revision; empty if it did not exist there."""
    rel = path.resolve().relative_to(ROOT).as_posix()
    r = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{base}:{rel}"], capture_output=True, text=True,
        encoding="utf-8", check=False,
    )  # fmt: skip
    return r.stdout if r.returncode == 0 else ""


def flat(text: str) -> str:
    """A page's prose as one masked, whitespace-collapsed string, for finding a sentence in it."""
    return " ".join(" ".join(mask(p.text) for p in paragraphs(text.splitlines())).split())


def check_text(nlp: Language, path: str, text: str, old: str | None) -> list[Finding]:
    """Every broken sentence that is not in `old`, the earlier text (every one, if None).

    Lines are compared first, to pick the paragraphs worth parsing, and then sentences, because a
    paragraph written as one long line would otherwise be read whole for a one-word change."""
    lines = None if old is None else changed_lines(old, text)
    before = "" if old is None else flat(old)
    found: list[Finding] = []
    for para in paragraphs(text.splitlines()):
        if para.caption:
            continue
        if lines is not None and not lines.intersection(range(para.first, para.last + 1)):
            continue
        for sent in nlp(mask(para.text)).sents:
            if old is not None and " ".join(sent.text.split()) in before:
                continue
            kinds = sentence_kinds(nlp, sent.text, noun_phrase_ok=para.list_item)
            if kinds:
                found.append(Finding(path, para.first, kinds, " ".join(sent.text.split())))
    return found


def report(findings: Iterable[Finding]) -> int:
    """Print each finding; the count."""
    n = 0
    for f in findings:
        n += 1
        print(f"{f.path}:{f.line}: {', '.join(k.value for k in f.kinds)}: {f.sentence}")
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path)
    where = ap.add_mutually_exclusive_group()
    where.add_argument("--base", default="HEAD", help="git revision to compare with")
    where.add_argument("--against", type=Path, help="a directory holding the old copies")
    where.add_argument("--all", action="store_true", help="every paragraph")
    args = ap.parse_args(argv)
    nlp = load_model()
    findings: list[Finding] = []
    for path in args.files:
        text = path.read_text(encoding="utf-8")
        old: str | None
        if args.all:
            old = None
        elif args.against is not None:
            copy = args.against / path
            old = copy.read_text(encoding="utf-8") if copy.exists() else ""
        else:
            old = git_text(args.base, path)
        findings += check_text(nlp, str(path), text, old)
    n = report(findings)
    print(f"{n} finding(s)", file=sys.stderr)
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
