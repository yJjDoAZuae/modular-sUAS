"""Tests for prose_check.py, the checker for broken sentences in documentation.

The broken sentences below were all written into this project's documents and rejected on reading;
the sound ones are their rewrites or forms the checker must leave alone. They pin what the checker
reports, not the parser's every decision, so a sentence the parser misreads is not listed here.
"""

import pytest

pytest.importorskip("spacy")
import prose_check as pc  # noqa: E402
from spacy.language import Language  # noqa: E402


@pytest.fixture(scope="module")
def nlp() -> Language:
    try:
        return pc.load_model()
    except OSError:
        pytest.skip(f"spaCy model {pc.MODEL} is not installed")


def kinds(nlp: Language, sentence: str, noun_phrase_ok: bool = False) -> tuple[pc.Kind, ...]:
    return pc.sentence_kinds(nlp, sentence, noun_phrase_ok=noun_phrase_ok)


@pytest.mark.parametrize(
    ("sentence", "kind"),
    [
        ("Between curved segments it is not.", pc.Kind.CUT_OFF),
        ("When the segments are curved, it does not.", pc.Kind.CUT_OFF),
        ("One rule with the rounded rectangle's corners.", pc.Kind.NO_VERB),
        ("The section OpenVSP draws, so an import and an export pass the check.",
         pc.Kind.NOUN_AS_CLAUSE),
        ("OpenVSP's default, with X = 3 m, X = 0 and every strength 0.83.", pc.Kind.NO_VERB),
    ],
)  # fmt: skip
def test_prose_check_broken_sentence_is_reported(
    nlp: Language, sentence: str, kind: pc.Kind
) -> None:
    assert kind in kinds(nlp, sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "For curved segments, the rule does not produce that arc.",
        "The rule is the same as at a rounded rectangle's corners.",
        "The section is the one OpenVSP draws, so an import and an export pass the check.",
        "Take OpenVSP's default section, with X = 3 m, X = 0 and every strength 0.83.",
        # A comparison may end on its auxiliary: the verb is in the main clause.
        "A round of radius X is the arc tangent to both, as a rounded rectangle's corner is.",
        "The definition holds this radius wherever OpenVSP's file holds it, as the export does.",
        # The plans' status word.
        "IP-OML-74 is to do.",
        # A colon introduces a series whose items, after semicolons, are noun phrases.
        "Three had no type: X, four cubic curves; X, a closed cubic through points; and X, a fixed "
        "polygon of 10 corners.",
    ],
)
def test_prose_check_sound_sentence_is_not_reported(nlp: Language, sentence: str) -> None:
    assert kinds(nlp, sentence) == ()


def test_prose_check_list_item_may_be_a_noun_phrase(nlp: Language) -> None:
    item = "the edit curve X, which can round any of its points with a radius of its own."
    assert kinds(nlp, item, noun_phrase_ok=True) == ()


def test_prose_check_label_is_removed_before_the_sentence_is_read(nlp: Language) -> None:
    assert kinds(nlp, "*Benefits.* The section is the one OpenVSP draws.") == ()
    assert pc.LABEL.sub("", "**`superellipse`** — OpenVSP's `SUPER_ELLIPSE`. The section is two.") \
        == "The section is two."  # fmt: skip


def test_prose_check_reads_only_sentences_not_in_the_old_text(nlp: Language) -> None:
    old = "Between curved segments it is not. The rule is fixed.\n"
    new = "Between curved segments it is not. The rule is fixed. It does not.\n"
    found = pc.check_text(nlp, "page.md", new, old)
    assert [f.sentence for f in found] == ["It does not."]
    assert len(pc.check_text(nlp, "page.md", new, None)) == 2


def test_prose_check_skips_tables_math_captions_and_headings(nlp: Language) -> None:
    page = "\n".join([
        "# One rule with the corners",
        "",
        "| A | One rule with the corners |",
        "",
        "$$",
        "x = y",
        "$$",
        "",
        "*Figure 3. One rule with the rounded rectangle's corners, drawn to scale.*",
        "",
    ])  # fmt: skip
    assert pc.check_text(nlp, "page.md", page, None) == []


def test_prose_check_paragraphs_split_list_items_and_skip_blocks() -> None:
    lines = ["Some prose", "continues here.", "", "- an item", "  that wraps", "- another", "```",
             "code", "```", "After."]  # fmt: skip
    got = [(p.first, p.last, p.text, p.list_item) for p in pc.paragraphs(lines)]
    assert got == [
        (1, 2, "Some prose continues here.", False),
        (4, 5, "an item that wraps", True),
        (6, 6, "another", True),
        (10, 10, "After.", False),
    ]
