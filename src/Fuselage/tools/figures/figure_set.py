"""A figure script's entry points, and the check that its committed images are current.

Every figure script has the same outside: `draw_all(out)` writes its figures into a directory
and returns their paths, `main` is its command line with an `--out` option, and a test asserts
that the images committed beside the document are byte for byte what the script draws now. That
last check is what keeps a figure from drifting away from the code it illustrates, so it is
written once here rather than in every test file.
"""

from __future__ import annotations

import argparse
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
) -> int:
    """The command line of a figure script: write every figure, print each path."""
    parser = argparse.ArgumentParser(description=(doc or "").split("\n")[0])
    parser.add_argument(
        "--out", type=Path, default=default_out, help="directory to write the figures to"
    )
    args = parser.parse_args(argv)
    for path in draw_all(args.out):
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
