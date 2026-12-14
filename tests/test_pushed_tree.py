"""Tests for pushed_tree.py: a pre-push check judges the pushed commit, not the working tree.

**The regression these pin.** On 2026-12-14 a push of clean commits failed because the
whole-tree checks read the working tree, which held an unrelated uncommitted edit. Each test
builds a throwaway repository under `tmp_path`, with a stand-in check that fails when any tracked
file carries a marker, and asserts the verdict follows the commit whatever the working tree holds.
"""

import subprocess
from pathlib import Path

import pushed_tree as pt

#: Built from parts so that this file does not itself carry the marker.
MARKER = "FAIL" + "_MARK"

#: The stand-in check: fails when a file `git ls-files` lists contains the marker. It builds the
#: marker from parts too, or it would find it in itself.
CHECK = """\
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
marker = ('FAIL' + '_MARK').encode()
listed = subprocess.check_output(['git', 'ls-files'], cwd=root).decode().split()
marked = [f for f in listed if marker in (root / f).read_bytes()]
print('marked:', marked)
sys.exit(1 if marked else 0)
"""


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return done.stdout.decode().strip()


def _repo(tmp_path: Path, note: str) -> Path:
    """A repository whose single commit holds the stand-in check and `note.txt`."""
    repo = tmp_path / "origin"
    tools = repo / pt.TOOLS
    tools.mkdir(parents=True)
    (tools / "check.py").write_text(CHECK, encoding="utf-8")
    (repo / "note.txt").write_text(note, encoding="utf-8")
    _git(repo, "init", "--quiet")
    _git(repo, "add", ".")
    _git(repo, "commit", "--quiet", "-m", "fixture")
    return repo


def test_a_clean_commit_passes_with_a_failing_uncommitted_edit(tmp_path):
    repo = _repo(tmp_path, "clean\n")
    (repo / "note.txt").write_text(MARKER, encoding="utf-8")  # tracked, uncommitted
    (repo / "draft.txt").write_text(MARKER, encoding="utf-8")  # untracked
    assert pt.run_check("check.py", [], "HEAD", root=repo) == 0


def test_a_failing_commit_fails_with_a_clean_working_tree(tmp_path):
    repo = _repo(tmp_path, MARKER)
    (repo / "note.txt").write_text("clean\n", encoding="utf-8")  # uncommitted repair
    assert pt.run_check("check.py", [], "HEAD", root=repo) == 1


def test_the_working_tree_is_left_as_it_was(tmp_path):
    repo = _repo(tmp_path, "clean\n")
    (repo / "note.txt").write_text("edited\n", encoding="utf-8")
    before = _git(repo, "status", "--porcelain")
    pt.run_check("check.py", [], "HEAD", root=repo)
    assert _git(repo, "status", "--porcelain") == before
    assert (repo / "note.txt").read_text(encoding="utf-8") == "edited\n"


def test_the_pushed_commit_comes_from_pre_commit():
    assert pt.pushed_commit({"PRE_COMMIT_TO_REF": "abc123"}) == "abc123"


def test_a_manual_run_checks_head():
    assert pt.pushed_commit({}) == "HEAD"


def test_a_branch_deletion_has_nothing_to_check():
    assert pt.pushed_commit({"PRE_COMMIT_TO_REF": pt.NO_COMMIT}) is None
