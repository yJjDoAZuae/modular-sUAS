"""The figures of `doc/design/oml.md` section 1: the measured defects of OpenVSP's STEP surface that
the exact OML replaces.

Both are charts of the measurements section 1 tabulates (taken 2026-11-29 on the STEP surface as
read), drawn with one logarithmic axis each:

  * `nose_ridge.svg` (1.1) -- the nose's curvature at the corner-to-side junction, against the
    corner's own, along the blend from its circle to its rounded rectangle, at `U` = 3.
  * `tail_radii.svg` (1.2) -- the tail's tightest radius at each tabulated station along its cell,
    at `U` = 1, against the intended 10 mm corner and the 0.6 mm wall.

    uv run python src/Fuselage/tools/draw_oml_why.py [--out DIR]

Writes `doc/design/img/oml_why/*.svg` by default.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from draw_oml_loft import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_why"

#: Section 1.1's table: distance from the tip (mm), curvature at the junction and the corner's
#: curvature (1/mm), at U = 3.
NOSE_RIDGE = (
    (18.0, 0.0078, 0.0078),
    (26.0, 0.14, 0.0085),
    (58.0, 0.83, 0.020),
    (90.0, 0.41, 0.029),
    (125.0, 0.060, 0.033),
    (150.0, 0.038, 0.033),
)
#: Section 1.2's table: distance aft of the cell's forward end (mm) and the tightest radius in the
#: surface there (mm), at U = 1; and its first row, a range: 0 to 8 mm aft, 8.7 to 8.9 mm.
TAIL_RADII = ((10.0, 8.3), (32.0, 1.0), (40.0, 0.61), (72.0, 0.17), (80.0, 0.14))
TAIL_FIRST_ROW = ((0.0, 8.0), (8.7, 8.9))
TAIL_CORNER_MM = 10.0
WALL_MM = 0.6


class LogChart:
    """A plot area with a linear x axis and a logarithmic y axis, in SVG units."""

    def __init__(self, svg: Svg, box, x_range, y_range) -> None:
        self.svg, (self.x0, self.y0, self.w, self.h) = svg, box
        self.xr, self.yr = x_range, (math.log10(y_range[0]), math.log10(y_range[1]))

    def at(self, x: float, y: float) -> tuple[float, float]:
        fx = (x - self.xr[0]) / (self.xr[1] - self.xr[0])
        fy = (math.log10(y) - self.yr[0]) / (self.yr[1] - self.yr[0])
        return (self.x0 + fx * self.w, self.y0 + self.h * (1.0 - fy))

    def axes(self, x_ticks, y_ticks, x_label: str, y_label: str) -> None:
        svg = self.svg
        for y in y_ticks:
            a, b = self.at(self.xr[0], y), self.at(self.xr[1], y)
            svg.line(a, b, "rule")
            svg.text((a[0] - 8, a[1] + 4), f"{y:g}", "lbl", "end")
        for x in x_ticks:
            p = self.at(x, 10 ** self.yr[0])
            svg.line(p, (p[0], p[1] + 5), "axis")
            svg.text((p[0], p[1] + 19), f"{x:g}", "lbl", "middle")
        svg.line(
            self.at(self.xr[0], 10 ** self.yr[0]), self.at(self.xr[1], 10 ** self.yr[0]), "axis"
        )
        svg.text((self.x0 + self.w / 2, self.y0 + self.h + 40), x_label, "lbl", "middle")
        svg.text((self.x0, self.y0 - 14), y_label, "lbl")


def _square(svg: Svg, p, cls: str, half: float = 4.0) -> None:
    svg.add(
        f'<rect class="{cls}" x="{p[0] - half:.1f}" y="{p[1] - half:.1f}" '
        f'width="{2 * half:.1f}" height="{2 * half:.1f}"/>'
    )


def fig_nose_ridge(out: Path) -> Path:
    W, H = 900, 380
    svg = Svg(
        W,
        H,
        "the nose's curvature at the corner-to-side junction, rising to 0.83 per mm (a 1.2 mm "
        "radius) midway along the blend, against the corner's own curvature, which never exceeds "
        "0.038 per mm",
    )
    chart = LogChart(svg, (110, 50, 600, 260), (0.0, 160.0), (0.005, 1.5))
    chart.axes(
        (0, 25, 50, 75, 100, 125, 150),
        (0.01, 0.1, 1),
        "distance from the tip, mm (U = 3)",
        "curvature across the section, 1/mm (log scale)",
    )
    junction = [chart.at(x, k) for x, k, _ in NOSE_RIDGE]
    corner = [chart.at(x, c) for x, _, c in NOSE_RIDGE]
    svg.path(junction, "red")
    svg.path(corner, "teal")
    for p in junction:
        svg.dot(p, "hred", 4.0)
    for p in corner:
        _square(svg, p, "hteal")
    peak = chart.at(58.0, 0.83)
    svg.text((peak[0] + 12, peak[1] + 20), "0.83 /mm: a 1.2 mm radius", "lbl")
    end_j, end_c = junction[-1], corner[-1]
    svg.text((end_j[0] + 12, end_j[1] - 8), "● at the junction", "lbl")
    svg.text((end_c[0] + 12, end_c[1] + 14), "■ the corner itself", "lbl")
    first = chart.at(18.0, 0.0078)
    svg.text((first[0] + 8, first[1] + 18), "circle", "lbl")
    svg.text((end_c[0] - 4, end_c[1] + 32), "rounded rectangle", "lbl", "middle")
    return svg.save(out, "nose_ridge.svg")


def fig_tail_radii(out: Path) -> Path:
    W, H = 900, 400
    svg = Svg(
        W,
        H,
        "the tail's tightest radius along its cell, falling from near the intended 10 mm corner to "
        "0.14 mm, below the 0.6 mm wall from 42 mm aft",
    )
    chart = LogChart(svg, (110, 50, 600, 260), (0.0, 96.0), (0.1, 20.0))
    chart.axes(
        (0, 16, 32, 48, 64, 80, 96),
        (0.1, 1, 10),
        "distance aft of the cell's forward end, mm (U = 1)",
        "tightest radius in the surface, mm (log scale)",
    )
    for value, words in ((TAIL_CORNER_MM, "intended corner, 10 mm"), (WALL_MM, "wall, 0.6 mm")):
        a, b = chart.at(0.0, value), chart.at(96.0, value)
        svg.line(a, b, "joinm")
        svg.text((b[0] + 8, b[1] + 4), words, "lbl")
    (xa, xb), (ra, rb) = TAIL_FIRST_ROW
    (u0, v1), (u1, v0) = chart.at(xa, rb), chart.at(xb, ra)
    svg.add(
        f'<rect class="hred" x="{u0:.1f}" y="{v1:.1f}" width="{u1 - u0:.1f}" '
        f'height="{max(v0 - v1, 3.0):.1f}"/>'
    )
    points = [chart.at(x, r) for x, r in TAIL_RADII]
    svg.path([chart.at(xb, (ra + rb) / 2), *points], "red")
    for p in points:
        svg.dot(p, "hred", 4.0)
    last = points[-1]
    svg.text((last[0] + 10, last[1] + 4), "0.14 mm, 1/70 of the corner", "lbl")
    svg.text(
        (110, H - 26),
        "The six rows of section 1.2's table, the first a range drawn as a bar, of 49 stations measured.",
        "lbl",
    )
    svg.text(
        (110, H - 10),
        "The radius is below the wall at 27 of the 49, every one from 42 to 94 mm aft.",
        "lbl",
    )
    return svg.save(out, "tail_radii.svg")


FIGURES = (fig_nose_ridge, fig_tail_radii)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 1 into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    return [figure(out) for figure in FIGURES]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=IMG_DIR, help="directory to write the SVGs to")
    args = parser.parse_args(argv)
    for path in draw_all(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
