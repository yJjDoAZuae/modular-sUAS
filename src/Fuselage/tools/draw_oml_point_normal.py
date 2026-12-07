"""The figures of OQ-DES-OML19 and OQ-DES-OML21 in `doc/design/oml.md`: what direction a point
station's loft controls take toward each point of its neighbor, and what that does to the surface
at and near the point. Drawn on today's 100 mm square with 10 mm corners.

  * `normals.svg` -- one quarter of the square, with the point station at its center and, for each
    of the three directions, the direction the surface leaves the point toward each joined point.
  * `tip_sections.svg` -- sections of a pointed nose across the body, close to the point and
    further away, each scaled to the same size, under each direction.
  * `cap_fold.svg` -- a flat end cap's lines of constant section parameter near one corner, on the
    nose's aft cap and on the tail's front cap, where they cross.

The geometry is `oml_station_study/point_tip.py`'s, which evaluates the span's defining quintic.

    uv run python src/Fuselage/tools/draw_oml_point_normal.py [--out DIR]

Writes `doc/design/img/oml_point/` by default.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
for p in (_HERE, _HERE / "oml_station_study"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import draw_oml_loft as dl  # noqa: E402
import point_tip as pt  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_point"
TITLES = {
    "normal": "1. the neighbor's true normal",
    "blended": "2. side normals, blended",
    "chord": "3. toward the joined point",
    "ellipse": "4. a differential ellipse",
}
SQUARE = pt.CASES[0]


def _quarter_points(span: pt.Span, per: int) -> list[tuple[int, float]]:
    return [(k, float(f)) for k in range(3) for f in np.linspace(0, 1, per)]


def _direction(span: pt.Span, k: int, f: float) -> np.ndarray:
    """The part across the body of the point's derivative, over l S sin(theta) at a side."""
    if span.field != "ellipse":
        return span.direction(k, f)
    c = pt.at(span.circle[k], f)[0]
    right, bottom = (x.strength * np.sin(np.radians(x.angle_deg)) for x in span.case.point)
    return np.array([c[0], c[1] * bottom / right])


def fig_normals(out: Path) -> Path:
    W, H = 1160, 400
    svg = dl.Svg(W, H, "the direction the surface leaves a point station toward each joined point")
    for panel, field in enumerate(pt.FIELDS):
        span = pt.Span(SQUARE, field)
        ox, oy, scale = 40 + 280 * panel, 70, 4400.0

        def to(p, ox=ox, oy=oy, scale=scale):
            return (ox + p[0] * scale, oy - p[1] * scale)

        svg.text((ox, 34), TITLES[field], "ttl")
        for seg in span.segs:
            svg.path([to(seg.point(f)) for f in np.linspace(0, 1, 60)], "sec")
        for k, f in _quarter_points(span, 7):
            svg.line(to((0, 0)), to(pt.at(span.segs[k], f)[0]), "join")
        arrow = 0.022  # m on the page, for a unit direction
        for k, f in _quarter_points(span, 7):
            d = _direction(span, k, f)
            svg.arrow(to((0, 0)), to(arrow * d), "red", head=6)
        locus = [to(arrow * _direction(span, k, f)) for k, f in _quarter_points(span, 40)]
        svg.path(locus, "teal")
        svg.dot(to((0, 0)), "dotk", 3.4)
    lines = [
        "One quarter of the 100 mm square with 10 mm corners (black), the point station at its center, and gray lines to",
        "points of the square it is joined to. Red arrows: the direction the surface leaves the point toward each joined",
        "point, drawn at the point, as long as the direction vector. Teal: the curve the arrow tips trace, which is the shape",
        "of the surface's section right at the point. Along a straight side, 1 and 2 are identical: every joined point on",
        "the side gets the side's own normal, so all those arrows lie on top of each other. They differ only at the corner.",
        "Under 4 the arrows are the points of a circle divided like the square, so they turn along the sides as well.",
    ]
    for i, t in enumerate(lines):
        svg.text((40, H - 90 + 14 * i), t, "lbl")
    return svg.save(out, "normals.svg")


def _full(quarter: list[np.ndarray]) -> list[np.ndarray]:
    """The square's whole section from one quarter, by its symmetry."""
    q = np.array(quarter)
    parts = [q, q[::-1] * [-1, 1], q * [-1, -1], q[::-1] * [1, -1]]
    return list(np.vstack(parts))


def fig_tip_sections(out: Path) -> Path:
    W, H = 1160, 400
    svg = dl.Svg(
        W, H, "sections of a pointed nose close to the point, each scaled to the same size"
    )
    cuts = ((1e-3, "teal", "0.1 %"), (0.1, "purple", "10 %"), (0.5, "green", "50 %"))
    for panel, field in enumerate(pt.FIELDS):
        span = pt.Span(SQUARE, field)
        cx, cy, size = 140 + 280 * panel, 180, 100.0
        svg.text((cx - 110, 40), TITLES[field], "ttl")
        neighbor = [pt.at(span.segs[k], f)[0] for k, f in _quarter_points(span, 30)]
        for frac, cls, _ in cuts:
            quarter = pt.cut_section(span, frac * SQUARE.gap_m)
            r = np.linalg.norm(quarter[0])
            svg.path(
                [(cx + p[0] / r * size, cy - p[1] / r * size) for p in _full(quarter)], cls, True
            )
        r = np.linalg.norm(neighbor[0])
        svg.path(
            [(cx + p[0] / r * size, cy - p[1] / r * size) for p in _full(neighbor)], "sec", True
        )
    y = H - 82
    for i, (_, cls, label) in enumerate(cuts):
        x = 40 + 150 * i
        svg.line((x, y), (x + 24, y), cls)
        svg.text((x + 30, y + 4), f"{label} of the way", "lbl")
    svg.line((490, y), (514, y), "sec")
    svg.text((520, y + 4), "the square itself (under 3 all four coincide)", "lbl")
    lines = [
        "A pointed nose: the point 100 mm ahead of the square, leaving it at 30 degrees from the body axis. Each closed",
        "curve is the surface's section across the body, scaled so that its distance to a side's midpoint is the same.",
        "Close to the point the section is a circle under 1 and 4, a diamond under 2 and the square's own shape under 3.",
    ]
    for i, t in enumerate(lines):
        svg.text((40, y + 26 + 14 * i), t, "lbl")
    return svg.save(out, "tip_sections.svg")


def fig_cap_fold(out: Path) -> Path:
    W, H = 900, 600
    svg = dl.Svg(W, H, "a flat end cap's lines of constant section parameter near one corner")
    caps = (pt.CAPS[0], pt.CAPS[1])
    lo, hi, scale = 0.012, 0.056, 8000.0  # the window, m from the center in y and in -z

    def inside(p: np.ndarray) -> bool:
        return lo <= p[0] <= hi and -hi <= p[1] <= -lo

    for panel, case in enumerate(caps):
        span = pt.Span(case, "normal")
        ox, oy = 60 + 430 * panel - lo * scale, 70 - lo * scale

        def to(p, ox=ox, oy=oy):
            return (ox + p[0] * scale, oy - p[1] * scale)

        def curve(k: int, f: float, span: pt.Span = span) -> list:
            pts = (pt.point(span, k, f, float(u))[1:] for u in np.linspace(0, 1, 160))
            return [to(p) for p in pts if inside(p)]

        sl = case.neighbor[0].strength * pt.length_scale(case)
        svg.text((60 + 430 * panel, 40), f"{case.name}: S l = {sl / 0.01:.1f} R", "ttl")
        for f in np.linspace(0, 1, 11):
            svg.path(curve(1, float(f)), "red")
        for k in (0, 2):
            for f in np.linspace(0.75, 1, 3) if k == 0 else np.linspace(0, 0.25, 3):
                svg.path(curve(k, float(f)), "ghost")
        seg = span.segs[1]
        svg.path([to(seg.point(f)) for f in np.linspace(0, 1, 60)], "sec")
        for row, cls in ((4, "teal"), (3, "purple")):
            pts = (span.rows(1, float(f))[row][1:] for f in np.linspace(0, 1, 60))
            svg.path([to(p) for p in pts if inside(p)], cls)
        svg.dot(to(seg.center), "dotk", 3.0)
        c = to(seg.center)
        svg.text((c[0] - 8, c[1] + 18), "corner's center", "klbl", "end")
    y = H - 130
    legend = (
        ("red", "lines of constant section parameter in the corner, from a quarter of the way out"),
        ("ghost", "the same beside the corner, on the two straight sides"),
        ("teal", "the quintic's pole row next to the square: the corner offset inward by S l / 5"),
        ("purple", "the next pole row: the corner offset inward by 2 S l / 5"),
    )
    for i, (cls, label) in enumerate(legend):
        svg.line((40, y + 14 * i - 4), (64, y + 14 * i - 4), cls)
        svg.text((70, y + 14 * i), label, "lbl")
    lines = [
        "Both caps are flat: the point lies in the square's plane, and the square's controls toward it are 90 degrees,",
        "strength S, length scale l. Where an offset row passes the corner's center it turns inside out. On the nose's cap",
        "(left) the red lines are squeezed almost to a point at the corner's center but keep their order; on the tail's cap",
        "(right) they cross each other, so the cap's parameterization folds over itself in every corner.",
    ]
    for i, t in enumerate(lines):
        svg.text((40, y + 62 + 14 * i), t, "lbl")
    return svg.save(out, "cap_fold.svg")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=IMG_DIR)
    out = ap.parse_args(argv).out
    for fig in (fig_normals, fig_tip_sections, fig_cap_fold):
        print(fig(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
