"""A figure script's entry points, and the check that its committed images are current.

Every figure script has the same outside: `draw_all(out)` writes its figures into a directory
and returns their paths, `main` is its command line with an `--out` option, and a test asserts
that the images committed beside the document are byte for byte what the script draws now. That
last check is what keeps a figure from drifting away from the code it illustrates, so it is
written once here rather than in every test file.
"""

from __future__ import annotations

import argparse
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

Figure = Callable[[Path], Path | list[Path]]


def draw(figures: Sequence[Figure], out: Path) -> list[Path]:
    """Run each figure function into `out`; a function may write one file or several."""
    paths: list[Path] = []
    for figure in figures:
        result = figure(out)
        paths.extend(result if isinstance(result, list) else [result])
    return paths


def main(
    draw_all: Callable[[Path], list[Path]],
    default_out: Path,
    doc: str | None,
    argv: list[str] | None = None,
    rendered: Callable[[Path, Path], list[Path]] | None = None,
) -> int:
    """The command line of a figure script: write every figure, print each path.

    A script whose figures include renders of the real geometry passes `rendered`, which takes
    the output directory and a work directory for the raw renders. Those figures take minutes
    and need OpenSCAD and Inkscape, so `--no-renders` skips them; the raw renders go to a local
    temporary directory unless `--work` names one to keep.
    """
    parser = argparse.ArgumentParser(description=(doc or "").split("\n")[0])
    parser.add_argument(
        "--out", type=Path, default=default_out, help="directory to write the figures to"
    )
    if rendered is not None:
        parser.add_argument(
            "--no-renders", action="store_true", help="draw only the figures that need no render"
        )
        parser.add_argument("--work", type=Path, help="keep the raw renders in this directory")
    args = parser.parse_args(argv)
    for path in draw_all(args.out):
        print(path)
    if rendered is not None and not args.no_renders:
        if args.work is not None:
            paths = rendered(args.out, args.work)
        else:
            with tempfile.TemporaryDirectory(prefix="figures-") as work:
                paths = rendered(args.out, Path(work))
        for path in paths:
            print(path)
    return 0


def stale(draw_all: Callable[[Path], list[Path]], committed: Path, scratch: Path) -> list[str]:
    """The figures whose committed copy in `committed` differs from what `draw_all` writes into
    `scratch`, or is missing; empty when every committed image is current."""
    out = []
    for path in draw_all(scratch):
        kept = committed / path.name
        if not kept.exists() or kept.read_bytes() != path.read_bytes():
            out.append(path.name)
    return out
