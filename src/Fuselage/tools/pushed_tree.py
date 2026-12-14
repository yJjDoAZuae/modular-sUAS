"""Run a whole-tree check against the commit being pushed, never against the working tree.

**Why this exists.** `source_spelling.py` and `doc_check.py` read files from disk: the first
reads every path `git ls-files` names, the second walks `doc/`, untracked files included. Run
directly as pre-push hooks they therefore checked whatever happened to be in the working tree at
push time. An uncommitted edit could fail a push whose commits were clean, and an untracked
draft could pass or fail it, neither of which says anything about what is being pushed. Observed
2026-12-14: a push of a clean commit failed while an unrelated uncommitted edit sat in the tree.

So each check runs inside a temporary clone of the pushed commit, made outside the repository.
The checks run from that clone's own copies, so their `__file__`-anchored root is the clone, and
`git ls-files` there lists exactly the pushed commit's files. The repository being pushed from is
only read: `--shared` borrows its objects, and nothing is written to its index, refs or working
tree.

The commit comes from `PRE_COMMIT_TO_REF`, which pre-commit sets for a pre-push hook. Without
it, as when run by hand, `HEAD` is checked.

    python pushed_tree.py source_spelling.py     # one check, against the pushed commit
    python pushed_tree.py doc_check.py --quiet   # extra arguments go to the check

Standard library only: pre-commit runs this in its own interpreter, with nothing else installed.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

#: The repository root, from `src/Fuselage/tools`.
ROOT = Path(__file__).resolve().parents[3]

#: Where the checks live, relative to the repository root.
TOOLS = Path("src", "Fuselage", "tools")

#: The object name git uses for "no commit": the local side of a pushed branch deletion.
NO_COMMIT = "0" * 40


def pushed_commit(environ: dict[str, str]) -> str | None:
    """The commit to check, or `None` when the push deletes a branch and adds nothing."""
    ref = environ.get("PRE_COMMIT_TO_REF") or "HEAD"
    return None if ref == NO_COMMIT else ref


def _git(*args: str, cwd: Path) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
    return done.stdout.decode("utf-8").strip()


def _local_config(key: str, root: Path) -> str | None:
    """A repository-local setting, carried into the clone.

    The identity check reads every configuration scope, the local one included, and a clone
    does not inherit the local scope.
    """
    done = subprocess.run(
        ["git", "config", "--local", "--get", key],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return done.stdout.decode("utf-8").strip() if done.returncode == 0 else None


def _remove_tree(path: Path) -> None:
    """Delete the clone. Git marks its object files read-only, which Windows refuses to delete."""

    def clear_and_retry(func, target, _exc):
        Path(target).chmod(stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onexc=clear_and_retry)


def run_check(script: str, args: list[str], commit: str, root: Path = ROOT) -> int:
    """Clone `commit` of the repository at `root` to a temporary directory, and run `script`
    from inside the clone. Returns the check's exit status."""
    sha = _git("rev-parse", "--verify", commit + "^{commit}", cwd=root)
    work = Path(tempfile.mkdtemp(prefix="pushed-tree-"))
    try:
        clone = work / "repo"
        _git("clone", "--quiet", "--shared", "--no-checkout", str(root), str(clone), cwd=work)
        for key in ("user.name", "user.email"):
            value = _local_config(key, root)
            if value is not None:
                _git("config", "--local", key, value, cwd=clone)
        _git("checkout", "--quiet", "--detach", sha, cwd=clone)
        print(f"Checking commit {sha[:12]}, not the working tree.")
        sys.stdout.flush()
        done = subprocess.run([sys.executable, str(clone / TOOLS / script), *args], cwd=clone)
        return done.returncode
    finally:
        _remove_tree(work)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("usage: pushed_tree.py <check script> [check arguments]", file=sys.stderr)
        return 2
    commit = pushed_commit(dict(os.environ))
    if commit is None:
        print("Branch deletion: no commit to check.")
        return 0
    return run_check(argv[0], argv[1:], commit)


if __name__ == "__main__":
    sys.exit(main())
