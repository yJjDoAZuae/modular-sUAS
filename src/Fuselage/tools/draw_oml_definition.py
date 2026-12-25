"""The figures of `doc/design/oml.md` section 2.1, what the OML definition holds, drawn from the
real definition files.

Section 2.1 lists the parts of a definition: segments, their placement, stations, a cross-section
per station, loft controls, mirror planes and copies. A list of fields says what is stored but
not what it looks like, so each figure shows the fields on today's bodies, computed from
`oml/nose.toml` and `oml/tail.toml` rather than sketched:

  * `anatomy.svg` -- today's nose seen from above: its four stations, the cross-section each
    holds, the loft control at station 2, and, end on, the three mirror planes and the symmetry
    cell they leave.
  * `placement.svg` -- the nose and the tail seen from the side, each in its own frame, and the
    tail's location of 0.15 m that places its frame in the model's.

The outlines are the lengthwise curves of section 2.4, step 7: a quintic Bezier per span whose
control points come from each station's angle, strength and curvature, scaled by the station's
length scale (step 4). The nose's plan-view outline is exactly its side-middle curve, since the
diagonal mirror plane makes every station square or round; the tail's side outline is its top
and bottom curves. Geometry is in meters until it is placed on the page; labels are in
millimeters, the unit a reader of the part works in.

    uv run python src/Fuselage/tools/draw_oml_definition.py [--out DIR]

Writes `doc/design/img/oml_definition/*.svg` by default.
"""

from __future__ import annotations

import argparse
import math
import sys
from math import comb
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from draw_oml_loft import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_definition"

MM = 1000.0


def length_scale_m(
    pos: list[np.ndarray], half_w: list[float], half_h: list[float], i: int
) -> float:
    """Section 2.4 step 4: the shorter distance to a neighbor, counting the larger change in half
    width or half height as well as the move of the center."""
    out = []
    for j in (i - 1, i + 1):
        if 0 <= j < len(pos):
            d = pos[j] - pos[i]
            grow = max((half_w[j] - half_w[i]) ** 2, (half_h[j] - half_h[i]) ** 2)
            out.append(math.sqrt(float(d @ d) + grow))
    return min(out)


def span_curve(c0, d0, e0, c1, d1, e1, n=120) -> np.ndarray:
    """Section 2.4 step 7: the quintic Bezier from one station's point, D and E to the next's."""
    b = [c0, c0 + d0 / 5, c0 + 2 * d0 / 5 + e0 / 20, c1 - 2 * d1 / 5 + e1 / 20, c1 - d1 / 5, c1]
    s = np.linspace(0.0, 1.0, n)
    return np.array(
        [sum(comb(5, k) * (1 - u) ** (5 - k) * u**k * b[k] for k in range(6)) for u in s]
    )


def control_vectors(theta: float, strength: float, curvature: float, scale: float, outward: float):
    """D and E in the (x, r) plane of one side, where `outward` is +1 or -1 along r."""
    tau = np.array([math.cos(theta), outward * math.sin(theta)])
    nu = np.array([-outward * math.sin(theta), outward * math.cos(theta)])
    return strength * scale * tau, curvature * scale * nu


# ---------------------------------------------------------------- today's nose, from nose.toml
NOSE_X = [0.0, 0.006, 0.05, 0.1]
NOSE_HALF = [0.03, 0.0425, 0.05, 0.05]
NOSE_ANGLE = [math.pi / 2, math.radians(30.0), 0.0, 0.0]
NOSE_STRENGTH = [0.75, 1.25, 1.25, 1.0]
NOSE_CURVATURE = [0.0, -1.0, 0.0, 0.0]


def nose_outline() -> np.ndarray:
    pos = [np.array([x, 0.0]) for x in NOSE_X]
    scale = [length_scale_m(pos, NOSE_HALF, NOSE_HALF, i) for i in range(4)]
    pts = []
    for i in range(3):
        d0, e0 = control_vectors(NOSE_ANGLE[i], NOSE_STRENGTH[i], NOSE_CURVATURE[i], scale[i], 1)
        d1, e1 = control_vectors(
            NOSE_ANGLE[i + 1], NOSE_STRENGTH[i + 1], NOSE_CURVATURE[i + 1], scale[i + 1], 1
        )
        c0 = np.array([NOSE_X[i], NOSE_HALF[i]])
        c1 = np.array([NOSE_X[i + 1], NOSE_HALF[i + 1]])
        pts.append(span_curve(c0, d0, e0, c1, d1, e1))
    return np.vstack(pts)


def rounded_square(half: float, radius: float, n: int = 24) -> list[tuple[float, float]]:
    pts = []
    for q, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        cx, cy = sx * (half - radius), sy * (half - radius)
        for k in range(n + 1):
            a = math.pi / 2 * (q + k / n)
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def fig_anatomy(out: Path) -> Path:
    W, H = 790, 440
    svg = Svg(
        W,
        H,
        "today's nose from above: four stations, their cross-sections, a loft control, "
        "and end on the three mirror planes and the symmetry cell",
    )
    k = 2.4  # px per mm in the plan view
    ox, oy = 70, 290  # page position of x = 0 on the axis

    def to(x_m, y_m):
        return (ox + x_m * MM * k, oy - y_m * MM * k)

    outline = nose_outline()
    for x in NOSE_X:
        svg.line(to(x, 0.058), to(x, -0.058), "join")
    svg.path([to(x, y) for x, y in outline], "sec")
    svg.path([to(x, -y) for x, y in outline], "sec")
    svg.line(to(0.0, 0.03), to(0.0, -0.03), "sec")
    svg.line(to(0.1, 0.05), to(0.1, -0.05), "sec")
    svg.line(to(-0.012, 0.0), to(0.108, 0.0), "rule")
    svg.text((to(0.108, 0)[0] + 4, oy + 3), "x", "lbl")

    # each station's cross-section end on, to scale, above its plane
    ks = 0.55  # px per mm in the end views
    inset_y = 105
    kind = [
        ("circle", "60 mm"),
        ("circle", "85 mm"),
        ("square 100 mm", "corners r 10 mm"),
        ("square 100 mm", "corners r 10 mm"),
    ]
    for i, x in enumerate(NOSE_X):
        cx = to(x, 0)[0]
        icx = {0: cx - 34, 1: cx + 22}.get(i, cx)  # stations 1 and 2 are 14 px apart
        half = NOSE_HALF[i] * MM * ks
        if i < 2:
            svg.add(f'<circle class="secf" cx="{icx:.1f}" cy="{inset_y:.1f}" r="{half:.1f}"/>')
        else:
            sq = rounded_square(NOSE_HALF[i] * MM * ks, 10 * ks)
            svg.path([(icx + u, inset_y - v) for u, v in sq], "secf", close=True)
        svg.line((icx, inset_y + half + 3), (cx, to(x, 0.058)[1]), "join")
        svg.text((icx, 20), f"station {i + 1}", "plbl", "middle")
        svg.text((icx, 32), f"x = {x * MM:g} mm", "lbl", "middle")
        svg.text((icx, 44), kind[i][0], "lbl", "middle")
        svg.text((icx, 56), kind[i][1], "lbl", "middle")

    # the loft control at station 2: the direction the surface leaves it, 30 degrees off the axis
    c2 = np.array(to(0.006, 0.0425))
    th = math.radians(30.0)
    tip = c2 + 46 * np.array([math.cos(th), -math.sin(th)])
    svg.line(c2, c2 + np.array([46.0, 0.0]), "rule")
    arc = [c2 + 30 * np.array([math.cos(a), -math.sin(a)]) for a in np.linspace(0, th, 16)]
    svg.path(arc, "green")
    svg.arrow(c2, tip, "green")
    svg.text((c2[0] + 34, c2[1] - 3), "30°", "xlbl")
    lx, ly = to(0.11, 0.0)[0] + 18, 165
    svg.line((lx - 4, ly - 4), (tip[0] + 2, tip[1] - 2), "join")
    for j, s in enumerate(
        ["loft control, station 2:", "angle 30°, strength 1.25,", "curvature −1, continuity C2"]
    ):
        svg.text((lx, ly + 12 * j), s, "xlbl")

    # end on: the three mirror planes and the cell they leave, on station 3's square
    ex, ey, ke = 640, 290, 1.3
    cell = [(ex, ey), (ex + 50 * ke, ey), (ex + 50 * ke, ey - 40 * ke)]
    cell += [
        (ex + (40 + 10 * math.cos(a)) * ke, ey - (40 + 10 * math.sin(a)) * ke)
        for a in np.linspace(0, math.pi / 4, 10)
    ]
    svg.path(cell, "band", close=True)
    svg.path([(ex + u, ey - v) for u, v in rounded_square(50 * ke, 10 * ke)], "sec", close=True)
    r = 64 * ke
    svg.line((ex - r, ey), (ex + r, ey), "rule")
    svg.line((ex, ey - r), (ex, ey + r), "rule")
    svg.line((ex - r * 0.72, ey + r * 0.72), (ex + r * 0.72, ey - r * 0.72), "rule")
    svg.text((ex + r + 4, ey + 4), "z = 0", "lbl")
    svg.text((ex + 5, ey - r + 4), "y = 0", "lbl")
    svg.text((ex + r * 0.72 + 6, ey - r * 0.72 - 2), "y = z", "lbl")
    svg.text((ex + 33 * ke, ey - 12 * ke), "cell", "nclbl", "middle")
    svg.text((ex, 150), "end on, station 3", "plbl", "middle")
    return svg.save(out, "anatomy.svg")


# ---------------------------------------------------------------- the tail, from tail.toml
TAIL_LOCATION_X = 0.15
TAIL_X = [0.0, 0.1]
TAIL_Z = [0.0, 0.02]
TAIL_HALF_W = [0.05, 0.015]
TAIL_HALF_H = [0.05, 0.03]
TAIL_TOP = [(0.0, 0.6956083436402525), (0.0, 0.20868250309207573)]
TAIL_BOTTOM = [(0.0, 0.6956083436402525), (-0.5235987755982988, 0.34780417182012624)]


def tail_side() -> tuple[np.ndarray, np.ndarray]:
    pos = [np.array([TAIL_X[i], 0.0, TAIL_Z[i]]) for i in range(2)]
    scale = [length_scale_m(pos, TAIL_HALF_W, TAIL_HALF_H, i) for i in range(2)]
    curves = []
    for side, outward in ((TAIL_TOP, 1), (TAIL_BOTTOM, -1)):
        c = [np.array([TAIL_X[i], TAIL_Z[i] + outward * TAIL_HALF_H[i]]) for i in range(2)]
        d0, e0 = control_vectors(side[0][0], side[0][1], 0.0, scale[0], outward)
        d1, e1 = control_vectors(side[1][0], side[1][1], 0.0, scale[1], outward)
        curves.append(span_curve(c[0], d0, e0, c[1], d1, e1))
    return curves[0], curves[1]


def fig_placement(out: Path) -> Path:
    W, H = 880, 450
    svg = Svg(
        W,
        H,
        "the nose and the tail from the side, each in its own frame, and the tail's "
        "location placing its frame in the model's",
    )
    k = 2.4
    ox, oy = 60, 205

    def to(x_m, z_m):
        return (ox + x_m * MM * k, oy - z_m * MM * k)

    svg.arrow(to(-0.012, 0), to(0.3, 0), "ink")
    svg.text((to(0.3, 0)[0] + 5, oy + 4), "model x", "klbl")
    svg.arrow(to(0, -0.066), to(0, 0.072), "ink")
    svg.text((to(0, 0.072)[0] + 6, to(0, 0.072)[1] + 8), "model z", "klbl")

    nose = nose_outline()
    svg.path([to(x, z) for x, z in nose], "sec")
    svg.path([to(x, -z) for x, z in nose], "sec")
    svg.line(to(0.1, 0.05), to(0.1, -0.05), "sec")
    svg.line(to(0, 0.03), to(0, -0.03), "sec")
    svg.text(to(0.05, 0.058), "nose: its frame is the model's", "klbl", "middle")

    top, bottom = tail_side()
    lx = TAIL_LOCATION_X
    svg.path([to(lx + x, z) for x, z in top], "sec2")
    svg.path([to(lx + x, z) for x, z in bottom], "sec2")
    svg.line(to(lx, 0.05), to(lx, -0.05), "sec2")
    svg.line(to(lx + 0.1, 0.05), to(lx + 0.1, -0.01), "sec2")

    # the tail's own frame, at its location
    svg.arrow(to(lx, 0), to(lx + 0.03, 0), "purple")
    svg.arrow(to(lx, 0), to(lx, 0.03), "purple")
    svg.dot(to(lx, 0))
    svg.text((to(lx, 0)[0] + 5, oy + 14), "tail's origin", "nclbl")
    svg.text(to(lx + 0.05, 0.058), "tail: its own frame", "nclbl", "middle")

    # station 2's center, 20 mm above the tail's axis
    c = to(lx + 0.1, 0.02)
    svg.dot(c)
    svg.line(to(lx + 0.1, 0.0), to(lx + 0.112, 0.0), "rule")
    svg.line(to(lx + 0.1, 0.02), to(lx + 0.112, 0.02), "rule")
    svg.arrow(to(lx + 0.108, 0.0), to(lx + 0.108, 0.02), "purple", head=5)
    svg.text((to(lx + 0.112, 0.01)[0] + 4, to(lx + 0.112, 0.01)[1] + 4), "z = 20 mm", "nclbl")

    # the location: from the model's origin to the tail's, below the bodies
    zl = -0.062
    svg.line(to(0, -0.052), to(0, zl - 0.006), "rule")
    svg.line(to(lx, -0.052), to(lx, zl - 0.006), "rule")
    svg.arrow(to(0, zl), to(lx, zl), "red")
    svg.text(to(lx / 2, zl - 0.007), "location (0.15, 0, 0) m", "gclbl", "middle")

    # the tail's stations, measured in its frame and in the model's
    for x, lbl in ((0.0, "tail station 1"), (0.1, "tail station 2")):
        p = to(lx + x, -0.087)
        svg.text((p[0], p[1] - 0), lbl, "nclbl", "middle")
        svg.text((p[0], p[1] + 12), f"own x = {x * MM:g} mm", "lbl", "middle")
        svg.text((p[0], p[1] + 24), f"model x = {(lx + x) * MM:g} mm", "lbl", "middle")
    return svg.save(out, "placement.svg")


FIGURES = (fig_anatomy, fig_placement)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 2.1 into `out`."""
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
