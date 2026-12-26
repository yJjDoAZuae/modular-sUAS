"""The figures of `doc/design/oml.md` section 2, the OML definition, drawn from the real
definition files.

Section 2 says what a definition holds, how it is stored, and how OpenVSP turns it into a
surface. A list of fields says what is stored but not what it looks like, so each figure shows the
fields on today's bodies, computed from `oml/nose.toml` and `oml/tail.toml` rather than sketched:

  * `anatomy.svg` (2.1) -- today's nose seen from above: its four stations, the cross-section each
    holds, the loft control at station 2, and, end on, the three mirror planes and the symmetry
    cell they leave.
  * `placement.svg` (2.1) -- the nose and the tail seen from the side, each in its own frame, and
    the tail's location of 0.15 m that places its frame in the model's.
  * `cells.svg` (2.3) -- the symmetry cell under one, two and three mirror planes, and the stretch
    of outline whose values the file stores.
  * `flat_end.svg` (2.3) -- the tail's front end closed by a point station and by a flat closure,
    with the strength rescaled so that the control vector, and so the surface, stays the same.
  * `parameters.svg` (2.4) -- the surface's parameters u, along, and t, around, on the nose.
  * `length_scale.svg` (2.4) -- each nose station's length scale, the shorter neighboring span.
  * `side_spline.svg` (2.4) -- tail station 2's angle spread around its section by OpenVSP's
    periodic cubic spline.
  * `relative_sizes.svg` (2.5) -- skew, vertical skew and keystone, from the construction's own
    `oml.sections.polygon`, and free-form points as fractions of the width and height.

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


# ---------------------------------------------------------------- section 2.3, the file
CELL_PLANES = (
    ("one plane: y = 0", "the cell is half the section", lambda y, z: y >= -1e-9),
    ("two planes: y = 0, z = 0", "the cell is a quarter", lambda y, z: y >= -1e-9 and z >= -1e-9),
    (
        "three planes: y = 0, z = 0, y = z",
        "the cell is an eighth",
        lambda y, z: y >= -1e-9 and z >= -1e-9 and z <= y + 1e-9,
    ),
)
CELL_HOLDS = (
    ("right, top and bottom sides", "2 corner radii (the right ones)"),
    ("right and top sides", "1 corner radius"),
    ("right side only", "1 corner radius; width only,", "the plane y = z fixes the height"),
)


def fig_cells(out: Path) -> Path:
    """The part of a station the file stores under each set of mirror planes, on the nose's
    100 mm square with 10 mm corners."""
    W, H = 840, 345
    svg = Svg(
        W,
        H,
        "the symmetry cell under one, two and three mirror planes, and the part of the "
        "section's outline the file stores",
    )
    k = 1.5  # px per mm
    outline = rounded_square(0.05, 0.01, n=40)
    for p, ((title, sub, inside), holds) in enumerate(zip(CELL_PLANES, CELL_HOLDS, strict=True)):
        cx, cy = 140 + 280 * p, 150

        def to(y_m, z_m, cx=cx, cy=cy):
            return (cx + y_m * MM * k, cy - z_m * MM * k)

        # the cell: the part of the plane inside every half-space, clipped to a disc
        r = 0.068
        ring = [
            (r * math.cos(a), r * math.sin(a))
            for a in np.linspace(-math.pi, math.pi, 720, endpoint=False)
        ]
        arc = [q for q in ring if inside(*q)]
        wedge = arc if p == 0 else [(0.0, 0.0), *arc]
        svg.path([to(*q) for q in wedge], "band", close=True)
        svg.path([to(*q) for q in outline], "ghost", close=True)
        # the stored stretch of the outline, drawn heavy, run by run
        run: list[tuple[float, float]] = []
        for q in [*outline, outline[0]]:
            if inside(*q):
                run.append(to(*q))
            elif run:
                if len(run) > 1:
                    svg.path(run, "teal")
                run = []
        if len(run) > 1:
            svg.path(run, "teal")
        # the planes
        rp = 0.072
        svg.line(to(0, -rp), to(0, rp), "rule")
        svg.text((to(0, -rp)[0] + 4, to(0, -rp)[1]), "y = 0", "lbl")
        if p >= 1:
            svg.line(to(-rp, 0), to(rp, 0), "rule")
            svg.text((to(rp, 0)[0] - 26, to(rp, 0)[1] - 4), "z = 0", "lbl")
        if p == 2:
            d = rp * 0.72
            svg.line(to(-d, -d), to(d, d), "rule")
            svg.text((to(d, d)[0] + 4, to(d, d)[1] + 2), "y = z", "lbl")
        svg.text((cx, 26), title, "plbl", "middle")
        svg.text((cx, 40), sub, "lbl", "middle")
        svg.text((cx, 270), "the file stores:", "klbl", "middle")
        for j, s in enumerate(holds):
            svg.text((cx, 284 + 12 * j), s, "lbl", "middle")
    svg.text((W - 12, H - 8), "heavy: the outline the stored values describe", "nclbl", "end")
    return svg.save(out, "cells.svg")


# The tail as OpenVSP stores it: a point station in station 1's plane closes the forward end.
VSP_TAIL_FORWARD_STRENGTH = 1.5
VSP_TAIL_FORWARD_SCALE_M = 0.05  # station 1's half width: the span to the point
VSP_TAIL_AFT_SCALE_M = 0.03  # station 2's span to its own aft point


def fig_flat_end(out: Path) -> Path:
    """The tail before and after the import drops the point station that closes its front end,
    and the control vector at station 1 that the rescaling keeps the same length."""
    W, H = 860, 380
    svg = Svg(
        W,
        H,
        "the tail's front end closed by a point station, and by a flat closure after the import, "
        "with the same control vector",
    )
    k = 2.0
    top, bottom = tail_side()
    pos = [np.array([TAIL_X[i], 0.0, TAIL_Z[i]]) for i in range(2)]
    scale = length_scale_m(pos, TAIL_HALF_W, TAIL_HALF_H, 0)
    vec_m = VSP_TAIL_FORWARD_STRENGTH * VSP_TAIL_FORWARD_SCALE_M
    for p in range(2):
        ox, oy = 150 + 400 * p, 205

        def to(x_m, z_m, ox=ox, oy=oy):
            return (ox + x_m * MM * k, oy - z_m * MM * k)

        svg.path([to(x, z) for x, z in top], "sec")
        svg.path([to(x, z) for x, z in bottom], "sec")
        svg.line(to(0.1, 0.05), to(0.1, -0.01), "sec")
        svg.line(to(-0.01, 0), to(0.11, 0), "rule")
        svg.line(to(0, 0.05), to(0, -0.05), "sec" if p == 1 else "join")
        # the control vector at station 1's top: angle 0, length strength x length scale
        a = np.array(to(0, 0.05))
        svg.arrow(a, a + np.array([vec_m * MM * k, 0.0]), "green")
        svg.text((a[0] + 4, a[1] - 22), "control vector at station 1", "xlbl")
        if p == 0:
            svg.dot(to(0, 0))
            svg.text((to(0, 0)[0] - 8, to(0, 0)[1] + 4), "point station", "nclbl", "end")
            svg.arrow(to(-0.008, 0), to(-0.008, 0.05), "purple", head=5)
            svg.text((to(-0.008, 0.025)[0] - 4, to(0, 0.025)[1] + 4), "ℓ = 50 mm", "nclbl", "end")
            svg.text(
                (a[0] + 4, a[1] - 10),
                f"{VSP_TAIL_FORWARD_STRENGTH:g} × 50 mm = {vec_m * MM:.0f} mm",
                "xlbl",
            )
            svg.text((ox + 100, 22), "as the .vsp3 stores it", "plbl", "middle")
            svg.text((ox + 100, 36), "a point station closes the front end;", "lbl", "middle")
            svg.text((ox + 100, 48), "station 1's nearest neighbor is that point", "lbl", "middle")
        else:
            s_new = vec_m / scale
            svg.text((to(0, -0.05)[0] - 6, to(0, -0.03)[1]), "flat closure", "nclbl", "end")
            svg.text(
                (a[0] + 4, a[1] - 10),
                f"{s_new:.3f} × {scale * MM:.1f} mm = {vec_m * MM:.0f} mm",
                "xlbl",
            )
            svg.text((ox + 100, 22), "as the definition stores it", "plbl", "middle")
            svg.text((ox + 100, 36), "a flat closure on station 1; its nearest", "lbl", "middle")
            svg.text(
                (ox + 100, 48),
                f"neighbor is station 2, ℓ = {scale * MM:.1f} mm",
                "lbl",
                "middle",
            )
        svg.text((to(0, -0.05)[0], to(0, -0.05)[1] + 34), "station 1", "lbl", "middle")
        svg.text((to(0.1, -0.05)[0], to(0.1, -0.05)[1] + 34), "station 2", "lbl", "middle")
    svg.text(
        (W / 2, H - 12),
        "same vector, same surface: the strength is rescaled by old ℓ / new ℓ",
        "klbl",
        "middle",
    )
    return svg.save(out, "flat_end.svg")


# ---------------------------------------------------------------- section 2.4, OpenVSP's loft
def fig_parameters(out: Path) -> Path:
    """The surface's two parameters on today's nose: u along the body, one unit per span, and t
    around each section, one unit per quarter. The lengthwise curves drawn are those at t = 0, 1,
    2 and 3, the side midpoints, which the diagonal mirror plane makes equal to the plan outline."""
    W, H = 820, 400
    svg = Svg(
        W,
        H,
        "today's nose in an oblique view: u counts stations along the body, t runs once around "
        "every cross-section",
    )
    k = 2.6
    ox, oy = 150, 200
    ca, sa = 0.42 * math.cos(math.radians(35)), 0.42 * math.sin(math.radians(35))

    def to(x, y, z):
        return (ox + k * MM * (x - ca * y), oy - k * MM * (z - sa * y))

    outline = nose_outline()

    def section(i, t):
        """Station i's outline at section parameter t: right, bottom, left, top at 0, 1, 2, 3."""
        a = math.pi * t / 2
        u, v = math.cos(a), -math.sin(a)  # y and z of the assumed-circle direction
        half = NOSE_HALF[i]
        if i < 2:
            return half * u, half * v
        # the rounded square's point on the ray at this angle (a picture of the shape, not
        # OpenVSP's parameterization between the side midpoints)
        corners = rounded_square(half, 0.01, n=24)
        # fill in the straight sides, which rounded_square leaves as gaps between its arcs
        sq = np.array(
            [
                np.array(a) + f * (np.array(b) - np.array(a))
                for a, b in zip(corners, corners[1:] + corners[:1], strict=True)
                for f in np.linspace(0, 1, 40, endpoint=False)
            ]
        )
        ang = np.arctan2(sq[:, 1], sq[:, 0])
        j = int(np.argmin(np.abs(np.angle(np.exp(1j * (ang - math.atan2(v, u)))))))
        return float(sq[j, 0]), float(sq[j, 1])

    ts = np.linspace(0, 4, 241)
    for i, x in enumerate(NOSE_X):
        pts = [to(x, *section(i, t)) for t in ts]
        svg.path(pts, "secf", close=True)
    # the side-midpoint curves at t = 0 (right), 1 (bottom), 2 (left, behind) and 3 (top)
    for (sy, sz), dash in (((1, 0), False), ((0, -1), False), ((-1, 0), True), ((0, 1), False)):
        pts = [to(x, sy * h, sz * h) for x, h in outline]
        svg.path(pts, "ghost" if dash else "teal")
    svg.line(to(-0.015, 0, 0), to(0.125, 0, 0), "rule")
    svg.text((to(0.125, 0, 0)[0] + 4, to(0.125, 0, 0)[1] + 4), "body axis", "lbl")
    for i, x in enumerate(NOSE_X):
        p = to(x, 0.0, NOSE_HALF[i])
        svg.text((p[0] + (0 if i else -8), p[1] - 34 - 13 * (i == 1)), f"u = {i}", "klbl", "middle")
        svg.line((p[0], p[1] - 4), (p[0], p[1] - 30 - 13 * (i == 1)), "join")
    # t labels on station 4
    for t, name, dx, dy in (
        (0, "t = 0, right", -8, 16),
        (1, "t = 1, bottom", 8, 14),
        (2, "t = 2, left", 8, -6),
        (3, "t = 3, top", 12, -6),
    ):
        p = to(0.1, *section(3, t))
        svg.dot(p)
        svg.text((p[0] + dx, p[1] + dy), name, "nclbl", "end" if dx < 0 else "start")
    # the direction of increasing t on station 4
    arc = [to(0.1, *(0.85 * np.array(section(3, t)))) for t in np.linspace(0.15, 0.85, 20)]
    svg.path(arc[:-1], "purple")
    svg.arrow(arc[-3], arc[-1], "purple", head=6)
    svg.text((W - 16, 26), "heavy: the lengthwise curves at t = 0, 1, 3", "plbl", "end")
    svg.text((W - 16, 40), "dashed: t = 2, behind the body", "lbl", "end")
    svg.text((W - 16, 54), "every span is one unit of u, whatever its length", "lbl", "end")
    return svg.save(out, "parameters.svg")


def fig_length_scale(out: Path) -> Path:
    """Each nose station's length scale: the shorter of its two neighboring spans, measured
    between side midpoints, since the centers lie on the axis."""
    W, H = 820, 372
    svg = Svg(
        W,
        H,
        "the length scale of each station of today's nose: the shorter distance to a neighboring "
        "station",
    )
    k = 4.8
    ox, oy = 150, 290

    def to(x, y):
        return (ox + k * MM * x, oy - k * MM * y)

    outline = nose_outline()
    svg.path([to(x, y) for x, y in outline], "sec")
    svg.line(to(-0.006, 0), to(0.108, 0), "rule")
    pos = [np.array([x, 0.0]) for x in NOSE_X]
    scales = [length_scale_m(pos, NOSE_HALF, NOSE_HALF, i) for i in range(4)]
    for i, x in enumerate(NOSE_X):
        svg.line(to(x, 0), to(x, NOSE_HALF[i]), "join")
        svg.dot(to(x, NOSE_HALF[i]))
    for i in range(3):
        a, b = to(NOSE_X[i], NOSE_HALF[i]), to(NOSE_X[i + 1], NOSE_HALF[i + 1])
        svg.line(a, b, "red")
        d = math.hypot(NOSE_X[i + 1] - NOSE_X[i], NOSE_HALF[i + 1] - NOSE_HALF[i])
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if i == 0:
            svg.text((m[0] - 14, m[1] + 4), f"{d * MM:.2f} mm", "gclbl", "end")
        elif i == 1:
            svg.text((m[0], m[1] + 18), f"{d * MM:.2f} mm", "gclbl", "middle")
        else:
            svg.text((m[0], m[1] - 8), f"{d * MM:.2f} mm", "gclbl", "middle")
    rows = [
        ("station 1", "60 mm circle", "only neighbor: 2"),
        ("station 2", "85 mm circle", "min(13.87, 44.63)"),
        ("station 3", "100 mm square", "min(44.63, 50.00)"),
        ("station 4", "100 mm square", "only neighbor: 3"),
    ]
    for i, x in enumerate(NOSE_X):
        p = to(x, 0)
        dx = {0: -6, 1: 14}.get(i, 0)
        anchor = {0: "end", 1: "start"}.get(i, "middle")
        y0 = oy + 16
        svg.text((p[0] + dx, y0), rows[i][0], "plbl", anchor)
        svg.text((p[0] + dx, y0 + 12), f"ℓ = {scales[i] * MM:.2f} mm", "klbl", anchor)
    svg.text(
        (W / 2, 346),
        "red: the distance between neighboring stations' side midpoints, √(Δx² + Δ(half size)²)",
        "gclbl",
        "middle",
    )
    svg.text(
        (W / 2, 360),
        "each station's ℓ is the shorter of its two; black: the nose's outline, half the body",
        "lbl",
        "middle",
    )
    return svg.save(out, "length_scale.svg")


# Tail station 2's angles toward station 1, by side: right, bottom, left (the right's mirror
# image across y = 0), top.
TAIL2_ANGLE = (-0.2181661564992912, -0.5235987755982988, -0.2181661564992912, 0.0)


def periodic_spline(values: tuple[float, ...], t: np.ndarray) -> np.ndarray:
    """Section 2.4 step 3: the periodic cubic spline, period 4, through four values at t = 0,
    1, 2 and 3."""
    v = np.asarray(values, float)
    n = len(v)
    a = np.zeros((n, n))
    rhs = np.zeros(n)
    for q in range(n):
        a[q, (q - 1) % n], a[q, q], a[q, (q + 1) % n] = 1.0, 4.0, 1.0
        rhs[q] = 6.0 * (v[(q + 1) % n] - 2 * v[q] + v[(q - 1) % n])
    m = np.linalg.solve(a, rhs)
    tt = np.mod(t, n)
    q = np.minimum(np.floor(tt).astype(int), n - 1)
    s = tt - q
    q1 = (q + 1) % n
    return (
        (1 - s) * v[q]
        + s * v[q1]
        + ((1 - s) ** 3 - (1 - s)) * m[q] / 6.0
        + (s**3 - s) * m[q1] / 6.0
    )


def fig_side_spline(out: Path) -> Path:
    """Tail station 2's angle around its section: four side values joined by a periodic spline."""
    W, H = 820, 300
    svg = Svg(
        W,
        H,
        "the loft angle around tail station 2: four side values joined by a periodic cubic spline",
    )
    x0, x1, yz = 90, 560, 70
    deg_lo, deg_hi = -35.0, 5.0

    def tx(t):
        return x0 + (x1 - x0) * t / 4

    def vy(d):
        return yz + (deg_hi - d) / (deg_hi - deg_lo) * 180

    for d in (0, -10, -20, -30):
        svg.line((x0, vy(d)), (x1, vy(d)), "join")
        svg.text((x0 - 6, vy(d) + 4), f"{d}°", "lbl", "end")
    for t in range(5):
        svg.line((tx(t), vy(deg_hi)), (tx(t), vy(deg_lo)), "join")
    names = ("right", "bottom", "left", "top", "right")
    for t in range(5):
        svg.text((tx(t), vy(deg_lo) + 16), f"t = {t}", "lbl", "middle")
        svg.text((tx(t), vy(deg_lo) + 28), names[t], "plbl", "middle")
    ts = np.linspace(0, 4, 241)
    th = np.degrees(periodic_spline(TAIL2_ANGLE, ts))
    svg.path([(tx(t), vy(d)) for t, d in zip(ts, th, strict=True)], "teal")
    for t in range(5):
        d = math.degrees(TAIL2_ANGLE[t % 4])
        svg.dot((tx(t), vy(d)), "dotk", 3.2)
    svg.text((tx(1) + 8, vy(-30) + 16), "−30°", "klbl")
    svg.text((tx(0) + 6, vy(-12.5) - 6), "−12.5°", "klbl")
    svg.text((tx(3), vy(0) - 6), "0°", "klbl", "middle")
    # the section itself, end on, with the sides marked
    cx, cy, ks = 700, 150, 1.9
    pts = []  # the 30 x 60 mm rounded rectangle
    for q, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        ccx, ccy = sx * 0.005, sy * 0.02
        for j in range(17):
            a = math.pi / 2 * (q + j / 16)
            pts.append((ccx + 0.01 * math.cos(a), ccy + 0.01 * math.sin(a)))
    svg.path([(cx + ks * MM * y, cy - ks * MM * z) for y, z in pts], "secf", close=True)
    for name, (y, z), anchor, dy in (
        ("right, −12.5°", (0.015, 0), "start", 4),
        ("bottom, −30°", (0, -0.03), "middle", 16),
        ("left, −12.5°", (-0.015, 0), "end", 4),
        ("top, 0°", (0, 0.03), "middle", -8),
    ):
        p = (cx + ks * MM * y, cy - ks * MM * z)
        svg.dot(p)
        svg.text(
            (p[0] + (6 if anchor == "start" else -6 if anchor == "end" else 0), p[1] + dy),
            name,
            "nclbl",
            anchor,
        )
    svg.text((cx, 30), "tail station 2, end on", "plbl", "middle")
    svg.text((cx, 44), "30 × 60 mm, corners r 10 mm", "lbl", "middle")
    svg.text((x0, 30), "angle θ(t) toward station 1", "plbl")
    svg.text((x0, 44), "dots: the four values the definition gives; curve: the spline", "lbl")
    return svg.save(out, "side_spline.svg")


# ---------------------------------------------------------------- section 2.5, relative sizes
def rounded_polygon(poly: list[np.ndarray], radius: float, n: int = 16) -> list[np.ndarray]:
    """Round every odd (corner) point of OpenVSP's eight-point polygon by a tangent arc."""
    out: list[np.ndarray] = []
    m = len(poly)
    for j in range(m):
        if j % 2 == 0:
            out.append(poly[j])
            continue
        a, v, b = poly[j - 1], poly[j], poly[(j + 1) % m]
        e_in = (v - a) / np.linalg.norm(v - a)
        e_out = (b - v) / np.linalg.norm(b - v)
        turn = math.atan2(e_in[0] * e_out[1] - e_in[1] * e_out[0], float(e_in @ e_out))
        back = radius * math.tan(abs(turn) / 2)
        start = v - e_in * back
        inward = np.array([e_in[1], -e_in[0]])  # to the right of travel: inside, clockwise
        center = start + inward * radius
        a0 = math.atan2(*(start - center)[::-1])
        for f in np.linspace(0, 1, n + 1):
            ang = a0 + turn * f
            out.append(center + radius * np.array([math.cos(ang), math.sin(ang)]))
    return out


def fig_relative_sizes(out: Path) -> Path:
    """Skew, vertical skew and keystone on a 100 x 80 mm rounded rectangle, from the polygon the
    exact construction itself starts from (`oml.sections.polygon`), and a free-form section's
    points given as fractions of the station's width and height."""
    from oml import definition as od
    from oml import sections

    W, H = 900, 330
    svg = Svg(
        W,
        H,
        "a rounded rectangle's skew, vertical skew and keystone, and a free-form section's points, "
        "all written as fractions of the section's width and height",
    )
    w, h, r = 0.1, 0.08, 0.01
    k = 1.25
    cases = (
        ("skew 0.2", dict(skew=0.2), ["top moves +0.2 × 100 / 2 = +10 mm", "bottom moves −10 mm"]),
        (
            "vertical skew 0.2",
            dict(vskew=0.2),
            ["right side moves +0.2 × 80 / 2", "= +8 mm; left −8 mm"],
        ),
        (
            "keystone 0.3",
            dict(keystone=0.3),
            ["top width 2 × 0.3 × 100 = 60 mm", "bottom 2 × 0.7 × 100 = 140 mm"],
        ),
    )
    plain = rounded_polygon(sections.polygon(od.RoundedRectangle(w, h, {}, 0.0, 0.0, 0.5, True)), r)
    for p, (title, kw, notes) in enumerate(cases):
        cx, cy = 110 + 225 * p, 160
        args = dict(skew=0.0, vskew=0.0, keystone=0.5) | kw
        rr = od.RoundedRectangle(w, h, {}, args["skew"], args["vskew"], args["keystone"], True)
        poly = sections.polygon(rr)
        shape = rounded_polygon(poly, r)

        def to(q, cx=cx, cy=cy):
            return (cx + q[0] * MM * k, cy - q[1] * MM * k)

        svg.path([to(q) for q in plain], "ghost", close=True)
        svg.path([to(q) for q in shape], "secf", close=True)
        for j in range(0, 8, 2):
            svg.dot(to(poly[j]))
        svg.text((cx, 40), title, "plbl", "middle")
        for j, s in enumerate(notes):
            svg.text((cx, 270 + 12 * j), s, "lbl", "middle")
    # a free-form section's points as fractions of the width and height
    cx, cy = 110 + 225 * 3, 160
    frac = [(0.5, 0.0), (0.3, -0.5), (-0.3, -0.5), (-0.5, 0.0), (-0.2, 0.5), (0.2, 0.5)]

    def tf(q):
        return (cx + q[0] * w * MM * k, cy - q[1] * h * MM * k)

    svg.path(
        [tf((sx * 0.5, sz * 0.5)) for sx, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1))],
        "ghost",
        close=True,
    )
    svg.path([tf(q) for q in frac], "secf", close=True)
    for q in frac:
        svg.dot(tf(q))
    p0 = tf((0.2, 0.5))
    svg.text((p0[0] + 6, p0[1] - 6), "(0.2, 0.5)", "nclbl")
    svg.text((cx, 40), "free-form points", "plbl", "middle")
    svg.text((cx, 270), "(0.2, 0.5) is y = 0.2 × 100 = 20 mm,", "lbl", "middle")
    svg.text((cx, 282), "z = 0.5 × 80 = 40 mm", "lbl", "middle")
    svg.text(
        (W / 2, H - 10),
        "every panel: width 100 mm, height 80 mm, corners r 10 mm; gray: the plain rectangle; "
        "dots: the polygon's side midpoints",
        "lbl",
        "middle",
    )
    return svg.save(out, "relative_sizes.svg")


FIGURES = (
    fig_anatomy,
    fig_placement,
    fig_cells,
    fig_flat_end,
    fig_parameters,
    fig_length_scale,
    fig_side_spline,
    fig_relative_sizes,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 2 into `out`."""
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
