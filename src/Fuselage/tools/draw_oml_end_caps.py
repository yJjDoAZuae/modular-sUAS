"""The figure of OpenVSP's end caps in `doc/design/oml.md` section 3.8: each cap's profile, and how
its points are paired.

Coordinates are the fuselage's: x along it, y to the right, z up. The end station is a 100 mm by
60 mm rounded rectangle with 10 mm corners, in the plane x = 0, the body behind it (x > 0).

  * `profiles.svg` -- left, the vertical slice y = 0 through the end, with each cap's profile by
    OpenVSP's recipe (`oml_station_study/vsp_end_cap.py`, checked against OpenVSP's own mesh);
    right, the end section seen from ahead, with the pairs each cap joins.

    uv run python src/Fuselage/tools/draw_oml_end_caps.py [--out DIR]

Writes `doc/design/img/oml_caps/` by default.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
for p in (_HERE, _HERE / "oml_station_study"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import point_tip as pt  # noqa: E402
import vsp_end_cap as ve  # noqa: E402
from figures import figure_set  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_caps"
#: Text sizes (page units): these figures are shown narrower than the page, so their text is
#: drawn larger than the house default.
LABEL_PX, TITLE_PX = 15, 16
LINE = 21
PANELS = (
    (
        "edge",
        "straight lines to a ridge",
        (("edge", 1.0, 0.5, 0.0, "teal", "L = 1"), ("edge", 0.5, 0.5, 0.0, "purple", "L = 0.5")),
    ),
    (
        "sharp",
        "quadratic curves to a ridge",
        (
            ("sharp", 1.0, 0.25, 0.0, "teal", "L = 1, S = 0.25"),
            ("sharp", 1.0, 0.5, 0.0, "red", "L = 1, S = 0.5"),
            ("sharp", 1.0, 1.0, 0.0, "purple", "L = 1, S = 1"),
        ),
    ),
    (
        "round",
        "circular arc, stretched by L",
        (("round", 1.0, 0.5, 0.0, "red", "L = 1"), ("round", 0.5, 0.5, 0.0, "purple", "L = 0.5")),
    ),
    (
        "offset",
        "O moves the tip across the gap",
        (
            ("round", 1.0, 0.5, 0.2, "red", "round, O = 0.2"),
            ("edge", 1.0, 0.5, 0.2, "teal", "edge, O = 0.2"),
        ),
    ),
)


def fig_profiles(out: Path) -> Path:
    W, H = 1180, 780
    svg = Svg(
        W,
        H,
        "OpenVSP's end caps in profile, and the pairs each joins",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    s = 3.6  # px per mm
    svg.text(
        (40, 34), "each cap on the slice y = 0, seen from the right (x to the right, z up)", "ttl"
    )
    for k, (name, what, curves) in enumerate(PANELS):
        ox, oy = 190 + 285 * k, 240  # page point of x = 0, z = 0

        def side(x_m: float, z_m: float, ox: float = ox, oy: float = oy) -> tuple[float, float]:
            return (ox + s * 1000 * x_m, oy - s * 1000 * z_m)

        svg.text((ox - 50, 72), name, "klbl", "middle")
        svg.text((ox - 50, 72 + LINE), what, "lbl", "middle")
        svg.path([side(0.0, 0.03), side(0.025, 0.03)], "sec")
        svg.path([side(0.0, -0.03), side(0.025, -0.03)], "sec")
        svg.line(side(0.0, 0.036), side(0.0, -0.036), "rule")
        for cap, length, strength, offset, cls, _ in curves:
            svg.path([side(x, z) for x, z in ve.recipe(cap, length, strength, offset)], cls)
        for z in (0.03, -0.03):
            svg.dot(side(0.0, z), "dotk", 3.5)
        for i, (_, _, _, _, cls, label) in enumerate(curves):
            y = oy + s * 40 + LINE * i
            svg.line((ox - 130, y - 5), (ox - 100, y - 5), cls)
            svg.text((ox - 92, y), label, "lbl")
    o = (40, 200)
    svg.arrow(o, (o[0] + 50, o[1]), "ink", head=9)
    svg.text((o[0] + 2, o[1] + 22), "x", "klbl")
    svg.arrow(o, (o[0], o[1] - 50), "ink", head=9)
    svg.text((o[0] + 8, o[1] - 50), "z", "klbl")

    # Below: the end section seen from ahead, with pairs joined.
    cx, cy, es = 260, 600, 2.4

    def end(y_m: float, z_m: float) -> tuple[float, float]:
        return (cx - es * 1000 * y_m, cy - es * 1000 * z_m)  # seen from ahead: +y to the left

    svg.text(
        (40, 480),
        "the end, seen from ahead (y to the left, z up), and the pairs each cap joins",
        "ttl",
    )
    segs = pt.section(0.1, 0.06).segments
    ring = [pt.at(g, float(f))[0] for g in segs for f in np.linspace(0, 1, 30)]
    svg.path([end(y, z) for y, z in ring], "sec", True)
    for y in np.linspace(-0.045, 0.045, 7):
        pts_ = [pt.at(g, float(f))[0] for g in segs for f in np.linspace(0, 1, 400)]
        near = [q for q in pts_ if abs(q[0] - y) < 3e-4]
        top = max(q[1] for q in near)
        bot = min(q[1] for q in near)
        svg.line(end(y, top), end(y, bot), "join")
        svg.dot(end(y, top), "dotk", 3.0)
        svg.dot(end(y, bot), "dotk", 3.0)
    svg.line(end(0.06, 0.0), end(-0.06, 0.0), "rule")
    svg.text((end(-0.06, 0.0)[0] + 8, end(0.0, 0.0)[1] + 5), "split", "lbl")
    lines = [
        "Dots: pairs of points of the end section, bottom and top, which each cap joins by its profile. Flat and point",
        "caps join them by straight lines in the end plane, x = 0. The end is a 100 mm by 60 mm rounded rectangle.",
    ]
    svg.notes((40, 700), lines, "lbl", step=LINE)
    return svg.save(out, "profiles.svg")


FIGURES = (fig_profiles,)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md's end caps into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
