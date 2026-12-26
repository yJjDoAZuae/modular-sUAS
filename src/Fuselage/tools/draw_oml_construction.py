"""The figures of `doc/design/oml.md` section 3, the exact construction in FreeCAD, drawn by the
construction's own code.

Section 3 says how FreeCAD builds the solid from the definition. Each figure here is drawn from
the functions that build it (`oml.sections` and its neighbors), not from a separate sketch, so a
figure cannot show a shape the construction does not make:

  * `section_types.svg` (3.1) -- one of each cross-section type the construction builds, each
    100 mm across, grouped by what "exact" means for it.
  * `square_at_plane.svg` (3.2) -- a circle centered on a mirror plane reflects smoothly; one
    centered off it reflects into a crease.
  * `fuse_by_halves.svg` (3.2) -- the three Booleans that fuse a body with its copy across a plane
    it nearly lies on (a schematic).
  * `pieces.svg` (3.3) -- the matched pieces of the nose's span from its circle to its square.
  * `corner_spread.svg` (3.3) -- the quintic smoothstep, and the angle and strength it gives across
    tail station 2's corner.
  * `spiral_corner.svg` (3.6) -- a 90-degree spiral corner, drawn from `oml.spiral.corner`, beside
    a plain corner of the same radius, and the curvature along each.
  * `equal_parameter.svg` (3.7) -- joining by equal parameter against joining by matched pieces,
    and the edge angle and peak curvature the mismatch leaves.
  * `transition_ramps.svg` (3.8) -- the spiral transition's curvature rate for three lengths.
  * `revolved_modes.svg` (3.9) -- an ellipse revolved in upper mode, and as a flow-through ring
    at an Angle of 0 and of 10 degrees.
  * `airfoil_construction.svg` (3.10) -- a NACA 0012 built exactly in the square root of x.
  * `other_bodies.svg` (3.11) -- OpenVSP's pod and a Cobra, from `oml.pod` and `oml.cobra`.

Geometry is in meters until it is placed on the page; labels are in millimeters, the unit a
reader of the part works in.

    uv run python src/Fuselage/tools/draw_oml_construction.py [--out DIR]

Writes `doc/design/img/oml_construction/*.svg` by default.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from draw_oml_loft import Svg  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import sections as sc  # noqa: E402
from oml import spiral as sp  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_construction"

MM = 1000.0

_CORNERS = list(od.Corner)
# A free-form outline in fractions of the width and height, with the t of each point.
_FREE_POINTS = ((0.5, 0.0), (0.3, -0.5), (-0.3, -0.5), (-0.5, 0.0), (-0.2, 0.5), (0.2, 0.5))
_FREE_T = (0.0, 0.75, 1.25, 2.0, 2.75, 3.25)
_BEZIER_POINTS = (
    (0.5, 0.0),
    (0.5, -0.3),
    (0.3, -0.5),
    (0.0, -0.5),
    (-0.3, -0.5),
    (-0.5, -0.3),
    (-0.5, 0.0),
    (-0.5, 0.15),
    (-0.2, 0.5),
    (0.0, 0.5),
    (0.2, 0.5),
    (0.5, 0.15),
)

INTENT, CURVE, FITTED, PUBLISHED = (
    "exact to intent",
    "exact to the curve",
    "approximated (fitted)",
    "from the publication",
)

# name, values, how exact it is, and the builder
SECTION_TYPES: tuple[tuple[str, str, str, Callable[[], sc.Section]], ...] = (
    ("point", "a vertex", INTENT, lambda: sc.Section(())),
    ("circle", "diameter 100 mm", INTENT, lambda: sc.circle(0.1)),
    ("ellipse", "100 × 70 mm", INTENT, lambda: sc.ellipse(od.Ellipse(0.1, 0.07))),
    (
        "rounded_rectangle",
        "100 × 80 mm, r 10 mm",
        INTENT,
        lambda: sc.rounded_rectangle(
            od.RoundedRectangle(0.1, 0.08, dict.fromkeys(_CORNERS, 0.01), 0, 0, 0.5, True), "s"
        ),
    ),
    (
        "spiral_rounded_rectangle",
        "r 15 mm, transitions 15 mm",
        INTENT,
        lambda: sc.spiral_rounded_rectangle(
            od.SpiralRoundedRectangle(
                0.1, 0.08, dict.fromkeys(_CORNERS, 0.015), dict.fromkeys(_CORNERS, 0.015)
            ),
            "s",
        ),
    ),
    (
        "polygon",
        "six points",
        CURVE,
        lambda: sc.free_form(od.Polygon(0.1, 0.08, _FREE_POINTS, _FREE_T), "s"),
    ),
    (
        "hermite_spline",
        "the same six points",
        CURVE,
        lambda: sc.free_form(od.HermiteSpline(0.1, 0.08, _FREE_POINTS, _FREE_T), "s"),
    ),
    (
        "bezier_spline",
        "four smooth segments",
        CURVE,
        lambda: sc.free_form(
            od.BezierSpline(0.1, 0.08, _BEZIER_POINTS, (0.0, 1.0, 2.0, 3.0), (True,) * 4), "s"
        ),
    ),
    (
        "superellipse",
        "exponents 2.5 top, 5 bottom",
        FITTED,
        lambda: sc.superellipse(od.SuperEllipse(0.1, 0.08, 2.5, 2.5, 5.0, 5.0)),
    ),
    (
        "naca_4_digit",
        "NACA 4414, chord 100 mm",
        PUBLISHED,
        lambda: sc.airfoil_section(
            od.Naca4Digit(
                chord_m=0.1,
                thickness=0.14,
                sharp_trailing_edge=False,
                camber=0.04,
                camber_position=0.4,
            )
        ),
    ),
)

_CLASS_STYLE = {INTENT: "teal", CURVE: "purple", FITTED: "red", PUBLISHED: "green"}
_CLASS_TEXT = {INTENT: "plbl", CURVE: "nclbl", FITTED: "gclbl", PUBLISHED: "xlbl"}


def outline(section: sc.Section, n: int = 40) -> np.ndarray:
    """Points around a section, segment by segment, as the construction evaluates it."""
    if section.is_point:
        return np.zeros((1, 2))
    return np.array(
        [g.point(f) for g in section.segments for f in np.linspace(0.0, 1.0, n, endpoint=False)]
    )


def fig_section_types(out: Path) -> Path:
    W, H = 900, 420
    svg = Svg(
        W,
        H,
        "one of each cross-section type the construction builds, each 100 mm across, colored by "
        "what exact means for it",
    )
    k = 1.15  # px per mm
    cols = 5
    for n, (name, values, kind, build) in enumerate(SECTION_TYPES):
        cx, cy = 90 + 180 * (n % cols), 120 + 175 * (n // cols)
        pts = outline(build())
        svg.line((cx - 62, cy), (cx + 62, cy), "join")
        svg.line((cx, cy - 52), (cx, cy + 52), "join")
        if len(pts) == 1:
            svg.dot((cx, cy), "dotk", 3.5)
        else:
            svg.path([(cx + y * MM * k, cy - z * MM * k) for y, z in pts], "secf", close=True)
            svg.path(
                [(cx + y * MM * k, cy - z * MM * k) for y, z in pts], _CLASS_STYLE[kind], close=True
            )
        svg.text((cx, cy + 66), name, _CLASS_TEXT[kind], "middle")
        svg.text((cx, cy + 78), values, "lbl", "middle")
    x = 16
    for kind in (INTENT, CURVE, FITTED, PUBLISHED):
        svg.line((x, 22), (x + 22, 22), _CLASS_STYLE[kind])
        svg.text((x + 28, 26), kind, _CLASS_TEXT[kind])
        x += 46 + 7 * len(kind)
    svg.text(
        (W - 16, H - 10), "drawn by oml.sections; gray cross: the station's center", "lbl", "end"
    )
    return svg.save(out, "section_types.svg")


# ---------------------------------------------------------------- 3.2, mirror planes and copies
def fig_square_at_plane(out: Path) -> Path:
    """Reflecting a curve that meets the plane square continues it smoothly; one that meets it at
    an angle gives a crease. Both are a 100 mm circle's arc down to the plane z = 0: centered on
    the plane it meets it square; centered 17.1 mm above, it meets it 20 degrees off square."""
    W, H = 840, 400
    svg = Svg(
        W,
        H,
        "a cell's outline meeting a mirror plane square reflects into a smooth curve; one meeting "
        "it off square reflects into a crease",
    )
    k = 2.2
    radius = 0.05
    lean = np.radians(20.0)
    for p, (rise, title, sub) in enumerate(
        (
            (0.0, "centered on z = 0: meets it square", "the reflection continues it smoothly"),
            (
                radius * np.sin(lean),
                "centered 17.1 mm above: 20° off square",
                "the reflection makes a 40° crease",
            ),
        )
    ):
        cx, cy = 130 + 420 * p, 200
        end = -np.arcsin(rise / radius)
        ang = np.linspace(np.pi / 2, end, 80)
        pts = np.column_stack([radius * np.cos(ang), rise + radius * np.sin(ang)])

        def to(q, cx=cx, cy=cy):
            return (cx + q[0] * MM * k, cy - q[1] * MM * k)

        svg.line((cx - 20, cy), (cx + 190, cy), "rule")
        svg.text((cx + 192, cy + 4), "z = 0", "lbl")
        svg.path([to(q) for q in pts], "teal")
        svg.path([to((q[0], -q[1])) for q in pts], "ghost")
        svg.dot(to((0.0, rise)), "dotk", 2.4)
        foot = np.array(to(pts[-1]))
        svg.dot(foot)
        svg.text((cx - 10, 30), title, "plbl")
        svg.text((cx - 10, 44), sub, "lbl")
        up = np.array([np.sin(-end), -np.cos(-end)])  # page direction of the tangent, upward
        svg.arrow(foot, foot + 40 * up, "green", head=6)
        svg.arrow(foot, foot + 40 * np.array([up[0], -up[1]]), "green", head=6)
        svg.text((foot[0] + 12, foot[1] - 30), "tangent", "xlbl")
        svg.text((foot[0] + 12, foot[1] + 38), "its image's", "xlbl")
    svg.text(
        (W / 2, H - 12),
        "teal: a 100 mm circle's arc down to the plane, the cell's outline; dashed: its "
        "reflection in z = 0; black dot: the center",
        "lbl",
        "middle",
    )
    return svg.save(out, "square_at_plane.svg")


def _clip(poly: np.ndarray, keep_positive: bool) -> np.ndarray:
    """The part of a closed polygon on one side of y = 0 (Sutherland-Hodgman, one plane)."""
    out = []
    for a, b in zip(poly, np.roll(poly, -1, axis=0), strict=True):
        ina, inb = (a[1] >= 0) == keep_positive, (b[1] >= 0) == keep_positive
        if ina:
            out.append(a)
        if ina != inb:
            f = a[1] / (a[1] - b[1])
            out.append(a + f * (b - a))
    return np.array(out)


def fig_fuse_by_halves(out: Path) -> Path:
    """A schematic top view of the three Booleans that fuse a body with its copy across a plane
    it nearly lies on, so that no Boolean ever meets faces lying almost on each other."""
    W, H = 900, 330
    svg = Svg(
        W,
        H,
        "fusing a body with its mirror copy by halves: cut at the plane, fuse one half with the "
        "other's image, then fuse that with its own image",
    )
    x = np.linspace(0.0, 0.2, 60)
    center = 0.006 - 0.014 * (x / 0.2) ** 2  # nearly symmetric about y = 0, crossing it
    half = 0.018 + 0.006 * np.cos(np.pi * x / 0.2)
    body = np.vstack(
        [np.column_stack([x, center + half]), np.column_stack([x, center - half])[::-1]]
    )
    image = body * np.array([1.0, -1.0])
    k = 1.0
    panels = (
        (
            "1. the body and its image",
            "they overlap almost everywhere:",
            "fusing them whole can fail",
        ),
        ("2. cut at the plane", "fuse the upper half with the", "image of the lower half"),
        ("3. fuse with its own image", "the two share a planar face", "on y = 0: a safe Boolean"),
    )
    for p, (title, s1, s2) in enumerate(panels):
        ox, oy = 50 + 290 * p, 180

        def to(q, ox=ox, oy=oy):
            return (ox + q[0] * MM * k, oy - q[1] * MM * k)

        svg.line((ox - 14, oy), (ox + 214, oy), "rule")
        svg.text((ox + 216, oy + 4), "y = 0", "lbl")
        if p == 0:
            svg.path([to(q) for q in body], "secf", close=True)
            svg.path([to(q) for q in body], "teal", close=True)
            svg.path([to(q) for q in image], "ghost", close=True)
        elif p == 1:
            upper = _clip(body, True)
            lower_image = _clip(body, False) * np.array([1.0, -1.0])
            svg.path([to(q) for q in upper], "secf", close=True)
            svg.path([to(q) for q in upper], "teal", close=True)
            svg.path([to(q) for q in lower_image], "band", close=True)
            svg.path([to(q) for q in lower_image], "purple", close=True)
            svg.path([to(q) for q in _clip(body, False)], "ghost", close=True)
        else:
            upper = _clip(body, True)
            lower_image = _clip(body, False) * np.array([1.0, -1.0])
            for shape in (upper, lower_image):
                svg.path([to(q) for q in shape], "secf", close=True)
                svg.path([to(q * np.array([1.0, -1.0])) for q in shape], "band", close=True)
            svg.path([to(q) for q in upper], "teal", close=True)
            svg.path([to(q) for q in lower_image], "teal", close=True)
            svg.path([to(q * np.array([1.0, -1.0])) for q in upper], "purple", close=True)
            svg.path([to(q * np.array([1.0, -1.0])) for q in lower_image], "purple", close=True)
        svg.text((ox, 34), title, "plbl")
        svg.text((ox, 48), s1, "lbl")
        svg.text((ox, 60), s2, "lbl")
    svg.text(
        (W / 2, H - 12),
        "schematic top view; teal: the body or its upper part; purple: images in y = 0; "
        "dashed: what is set aside",
        "lbl",
        "middle",
    )
    return svg.save(out, "fuse_by_halves.svg")


# ---------------------------------------------------------------- 3.3, the loft's layout and field
NOSE_CIRCLE_R = 0.0425  # nose station 2
NOSE_SQUARE_HALF, NOSE_SQUARE_R = 0.05, 0.01  # nose station 3


def matched_pieces() -> tuple[list[float], list[float]]:
    """Item 1 and 2 of section 3.3 on the top-right quarter of nose stations 2 and 3: the square's
    piece lengths (half side, corner, half side) and the circle's arc turns in their proportions."""
    side = NOSE_SQUARE_HALF - NOSE_SQUARE_R
    corner = np.pi / 2 * NOSE_SQUARE_R
    lengths = [side, corner, side]
    quarter = sum(lengths)
    turns = [np.pi / 2 * piece / quarter for piece in lengths]
    return lengths, turns


def fig_pieces(out: Path) -> Path:
    """The pieces a span between nose stations 2 and 3 joins, one quarter shown, each piece of one
    station joined to the same piece of the other."""
    W, H = 840, 420
    svg = Svg(
        W,
        H,
        "the matched pieces of a span from an 85 mm circle to a 100 mm square with 10 mm corners: "
        "the circle is divided in the square's proportions",
    )
    k = 5.0
    ox, oy = 90, 370
    lengths, turns = matched_pieces()
    side, corner = lengths[0], lengths[1]

    def to(q):
        return (ox + q[0] * MM * k, oy - q[1] * MM * k)

    def square_at(piece: int, f: float) -> np.ndarray:
        if piece == 0:  # right half side, upward
            return np.array([NOSE_SQUARE_HALF, side * f])
        if piece == 1:  # corner arc
            a = np.pi / 2 * f
            c = NOSE_SQUARE_HALF - NOSE_SQUARE_R
            return np.array([c + NOSE_SQUARE_R * np.cos(a), c + NOSE_SQUARE_R * np.sin(a)])
        return np.array([side * (1 - f), NOSE_SQUARE_HALF])  # top half side, leftward

    def circle_at(piece: int, f: float) -> np.ndarray:
        a = sum(turns[:piece]) + turns[piece] * f
        return NOSE_CIRCLE_R * np.array([np.cos(a), np.sin(a)])

    colors = ("teal", "red", "teal")
    for piece in range(3):
        fs = np.linspace(0, 1, 40)
        svg.path([to(square_at(piece, f)) for f in fs], colors[piece])
        svg.path([to(circle_at(piece, f)) for f in fs], colors[piece])
        for f in np.linspace(0, 1, 6 if piece != 1 else 3)[1:-1]:
            svg.line(to(circle_at(piece, f)), to(square_at(piece, f)), "join")
    for piece in range(4):
        a = circle_at(min(piece, 2), 1.0 if piece == 3 else 0.0)
        b = square_at(min(piece, 2), 1.0 if piece == 3 else 0.0)
        svg.line(to(a), to(b), "ink")
        svg.dot(to(a), "dotk")
        svg.dot(to(b), "dotk")
    svg.line(to((0, 0)), to((0.058, 0)), "rule")
    svg.line(to((0, 0)), to((0, 0.058)), "rule")
    # labels
    svg.text((to((0.05, 0.02))[0] + 8, to((0.05, 0.02))[1]), "half side 40 mm", "plbl")
    svg.text((to((0.02, 0.05))[0], to((0.02, 0.05))[1] - 8), "half side 40 mm", "plbl", "middle")
    c = to((0.047, 0.047))
    svg.text((c[0] + 8, c[1] - 6), f"corner arc {corner * MM:.1f} mm", "gclbl")
    deg = [np.degrees(t) for t in turns]
    p = to(circle_at(0, 0.5))
    svg.text(
        (p[0] - 6, p[1]), f"{deg[0]:.1f}° = {NOSE_CIRCLE_R * turns[0] * MM:.1f} mm", "plbl", "end"
    )
    p = to(circle_at(1, 0.5))
    svg.text(
        (p[0] - 8, p[1] + 2),
        f"{deg[1]:.1f}° = {NOSE_CIRCLE_R * turns[1] * MM:.1f} mm",
        "gclbl",
        "end",
    )
    svg.text((to((0.0, 0.0))[0] - 6, to((0.0, 0.0))[1] + 14), "axis", "lbl", "end")
    tx = 470
    svg.text((tx, 40), "one quarter, end on, both stations centered together", "plbl")
    rows = [
        "outer: station 3, 100 mm square, corners r 10 mm",
        "inner: station 2, 85 mm circle",
        "",
        "the circle is divided in the square's proportions:",
        f"  half side: 90° × 40 / {sum(lengths) * MM:.1f} = {deg[0]:.1f}°",
        f"  corner:    90° × 15.7 / {sum(lengths) * MM:.1f} = {deg[1]:.1f}°",
        "",
        "black: the joints, joined piece to piece",
        "gray: points at equal fractions of each piece",
    ]
    for j, s in enumerate(rows):
        svg.text((tx, 58 + 13 * j), s, "lbl")
    return svg.save(out, "pieces.svg")


# Tail station 2's right and bottom sides, toward station 1: angle (rad) and strength.
TAIL2_RIGHT = (-0.2181661564992912, 0.8347300123683029)
TAIL2_BOTTOM = (-0.5235987755982988, 0.34780417182012624)


def smoothstep(psi: np.ndarray) -> np.ndarray:
    """Section 3.3: the quintic that spreads two sides' controls across a corner."""
    return 10 * psi**3 - 15 * psi**4 + 6 * psi**5


def corner_blend(psi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The angle (rad) and strength the blend of components gives across tail station 2's
    bottom-right corner."""
    g = smoothstep(psi)
    da = TAIL2_RIGHT[1] * np.array([np.cos(TAIL2_RIGHT[0]), np.sin(TAIL2_RIGHT[0])])
    db = TAIL2_BOTTOM[1] * np.array([np.cos(TAIL2_BOTTOM[0]), np.sin(TAIL2_BOTTOM[0])])
    d = np.outer(1 - g, da) + np.outer(g, db)
    return np.arctan2(d[:, 1], d[:, 0]), np.hypot(d[:, 0], d[:, 1])


def fig_corner_spread(out: Path) -> Path:
    """The smoothstep, and the angle and strength it gives across tail station 2's corner when the
    components are blended, against blending the angle and strength themselves."""
    W, H = 900, 330
    svg = Svg(
        W,
        H,
        "the quintic smoothstep across a corner, and the angle and strength the blend of components "
        "gives on tail station 2",
    )
    psi = np.linspace(0, 1, 121)
    g = smoothstep(psi)
    ang, strength = corner_blend(psi)
    naive_ang = (1 - g) * TAIL2_RIGHT[0] + g * TAIL2_BOTTOM[0]
    naive_s = (1 - g) * TAIL2_RIGHT[1] + g * TAIL2_BOTTOM[1]
    plots = (
        ("g(ψ) = 10ψ³ − 15ψ⁴ + 6ψ⁵", [(g, "teal")], (0.0, 1.0), ("0", "1")),
        (
            "angle across the corner",
            [(np.degrees(ang), "teal"), (np.degrees(naive_ang), "ghost")],
            (-32.0, -10.0),
            ("−32°", "−10°"),
        ),
        (
            "strength across the corner",
            [(strength, "teal"), (naive_s, "ghost")],
            (0.3, 0.9),
            ("0.3", "0.9"),
        ),
    )
    for p, (title, curves, (lo, hi), (lo_s, hi_s)) in enumerate(plots):
        x0, y0, w, h = 60 + 290 * p, 80, 220, 170

        def to(x, y, x0=x0, y0=y0, w=w, h=h, lo=lo, hi=hi):
            return (x0 + w * x, y0 + h * (hi - y) / (hi - lo))

        svg.line((x0, y0), (x0, y0 + h), "rule")
        svg.line((x0, y0 + h), (x0 + w, y0 + h), "rule")
        svg.text((x0 - 4, y0 + 4), hi_s, "lbl", "end")
        svg.text((x0 - 4, y0 + h + 4), lo_s, "lbl", "end")
        svg.text((x0, y0 + h + 16), "ψ = 0", "lbl", "middle")
        svg.text((x0 + w, y0 + h + 16), "1", "lbl", "middle")
        for vals, cls in curves:
            svg.path([to(x, y) for x, y in zip(psi, vals, strict=True)], cls)
        svg.text((x0, 50), title, "plbl")
        if p == 1:
            m = to(0.5, float(np.degrees(ang[60])))
            svg.dot(m)
            svg.text((m[0] + 6, m[1] - 6), f"{np.degrees(ang[60]):.1f}°".replace("-", "−"), "nclbl")
            n = to(0.5, float(np.degrees(naive_ang[60])))
            svg.text(
                (n[0] + 6, n[1] + 12), f"{np.degrees(naive_ang[60]):.2f}°".replace("-", "−"), "lbl"
            )
        if p == 2:
            m = to(0.5, float(strength[60]))
            svg.dot(m)
            svg.text((m[0] + 6, m[1] - 6), f"{strength[60]:.3f}", "nclbl")
            n = to(0.5, float(naive_s[60]))
            svg.text((n[0] + 6, n[1] + 14), f"{naive_s[60]:.3f}", "lbl")
        svg.text((x0, y0 + h + 34), ("right side", "", "right side")[p], "lbl")
        svg.text((x0 + w, y0 + h + 34), ("bottom", "", "bottom")[p], "lbl", "end")
    svg.text(
        (W / 2, H - 12),
        "tail station 2, right side θ −12.5°, S 0.835 to bottom θ −30°, S 0.348; teal: blend of "
        "components; dashed: blend of angle and strength",
        "lbl",
        "middle",
    )
    return svg.save(out, "corner_spread.svg")


# ---------------------------------------------------------------- 3.6, the spiral corner
SPIRAL_LENGTH_R = 1.132  # the decided transition length, L_t / R


def spiral_corner_pieces(turn: float = np.pi / 2, n: int = 60):
    """A spiral corner in units of R, the first side along +x toward the virtual vertex (T, 0)
    and the corner turning left: its transition, arc and mirrored transition as point arrays, and
    their curvature against distance along the corner."""

    shape = sp.corner(SPIRAL_LENGTH_R, turn)
    tr = shape.transition
    t = np.linspace(0.0, 1.0, n)
    first = sp.bezier_eval(tr.poles, t)
    kappa_t = sp.ph_profile(tr.w, t).kappa
    s_t = np.array([sp.ph_length(tr.w, x) for x in t])
    x_end, y_end = tr.end
    # the arc's center is one R inside the transition's end, normal to its tangent there
    center = np.array([x_end - np.sin(tr.turn), y_end + np.cos(tr.turn)])
    a = np.linspace(-np.pi / 2 + tr.turn, -np.pi / 2 + tr.turn + shape.arc_turn, n)
    arc = center + np.column_stack([np.cos(a), np.sin(a)])
    vertex = np.array([shape.setback, 0.0])
    # the second transition is the first reflected in the corner's bisector through the vertex
    d = np.array([np.cos(np.pi / 2 + turn / 2), np.sin(np.pi / 2 + turn / 2)])
    mirror = 2.0 * np.outer(d, d) - np.eye(2)
    second = (first - vertex) @ mirror.T + vertex
    s_arc = tr.length + shape.arc_turn * np.linspace(0, 1, n)
    s = np.concatenate([s_t, s_arc, tr.length + shape.arc_turn + (tr.length - s_t[::-1])])
    kappa = np.concatenate([kappa_t, np.ones(n), kappa_t[::-1]])
    return shape, first, arc, second[::-1], center, vertex, s, kappa


def fig_spiral_corner(out: Path) -> Path:
    """A 90-degree spiral corner beside a plain one of the same radius, and the curvature along
    each, in units of the arc radius R."""
    W, H = 900, 400
    svg = Svg(
        W,
        H,
        "a 90 degree spiral corner, its setback and pieces, beside a plain corner of the same "
        "radius, and the curvature along each",
    )
    shape, first, arc, second, center, vertex, s, kappa = spiral_corner_pieces()
    k = 120.0  # px per R
    ox, oy = 170, 330

    def to(q):
        return (ox + q[0] * k, oy - q[1] * k)

    T = shape.setback
    svg.line(to((-0.4, 0)), to((0, 0)), "ink")
    svg.line(to((T, T)), to((T, T + 0.4)), "ink")
    svg.line(to((0, 0)), to(vertex), "rule")
    svg.line(to(vertex), to((T, T)), "rule")
    svg.path([to(q) for q in first], "teal")
    svg.path([to(q) for q in arc], "red")
    svg.path([to(q) for q in second], "teal")
    # the plain corner of the same radius, dashed
    a = np.linspace(-np.pi / 2, 0, 40)
    plain = np.array([T - 1.0, 1.0]) + np.column_stack([np.cos(a), np.sin(a)])
    svg.path([to(q) for q in plain], "ghost")
    svg.dot(to(vertex), "dotk")
    svg.text((to(vertex)[0] + 6, to(vertex)[1] + 14), "virtual vertex", "lbl")
    svg.dot(to(center))
    svg.line(to(center), to(arc[len(arc) // 2]), "join")
    svg.text((to(center)[0] - 6, to(center)[1] + 4), "arc center, on the bisector", "nclbl", "end")
    # setback dimension under the first side
    y_dim = -0.22
    svg.line(to((0, -0.05)), to((0, y_dim - 0.05)), "rule")
    svg.line(to((T, -0.05)), to((T, y_dim - 0.05)), "rule")
    svg.arrow(to((T / 2, y_dim)), to((0, y_dim)), "purple", head=5)
    svg.arrow(to((T / 2, y_dim)), to((T, y_dim)), "purple", head=5)
    svg.text(
        (to((T / 2, y_dim))[0], to((T / 2, y_dim))[1] + 14),
        f"setback T = {T:.3f} R",
        "nclbl",
        "middle",
    )
    svg.text((to((0.45, 0.2))[0], to((0.45, 0.2))[1]), "transition", "plbl")
    svg.text((to((1.2, 0.75))[0] - 2, to((1.2, 0.75))[1]), "arc", "gclbl", "end")
    svg.text((to((T, 0.75))[0] + 8, to((T, 0.75))[1]), "dashed: plain arc, r = R", "lbl")
    # curvature along the corner, both centered on the corner's middle
    x0, y0, w, h = 560, 120, 300, 180
    total = s[-1]
    plain_len = np.pi / 2
    span = (-0.5 - total / 2, 0.5 + total / 2)

    def tp(si, ki):
        return (x0 + w * (si - span[0]) / (span[1] - span[0]), y0 + h * (1.15 - ki) / 1.25)

    svg.line(tp(span[0], 0), tp(span[1], 0), "rule")
    svg.line(tp(span[0], 1), tp(span[1], 1), "join")
    svg.text((x0 - 4, tp(0, 1)[1] + 4), "1/R", "lbl", "end")
    svg.text((x0 - 4, tp(0, 0)[1] + 4), "0", "lbl", "end")
    sc_ = s - total / 2
    pts = [tp(span[0], 0.0)] + [tp(a_, b_) for a_, b_ in zip(sc_, kappa, strict=True)]
    pts += [tp(span[1], 0.0)]
    svg.path(pts, "teal")
    plain_pts = [tp(span[0], 0), tp(-plain_len / 2, 0), tp(-plain_len / 2, 1)]
    plain_pts += [tp(plain_len / 2, 1), tp(plain_len / 2, 0), tp(span[1], 0)]
    svg.path(plain_pts, "ghost")
    svg.text((x0, 96), "curvature along the corner", "plbl")
    svg.text((x0, y0 + h + 18), "distance along the section", "lbl")
    marks = [
        (-total / 2, "side"),
        (-total / 2 + SPIRAL_LENGTH_R, ""),
        (total / 2 - SPIRAL_LENGTH_R, ""),
        (total / 2, "side"),
    ]
    for si, _ in marks:
        svg.line(tp(si, -0.06), tp(si, 0.0), "rule")
    svg.text(
        (tp(-total / 2 + SPIRAL_LENGTH_R / 2, 0.5)[0] - 10, tp(0, 0.5)[1]), "rising", "plbl", "end"
    )
    svg.text((tp(0, 1)[0], tp(0, 1.08)[1]), "arc", "gclbl", "middle")
    svg.text((tp(total / 2 - SPIRAL_LENGTH_R / 2, 0.5)[0] + 10, tp(0, 0.5)[1]), "falling", "plbl")
    phi = np.degrees(shape.transition.turn)
    notes = [
        f"transition length L_t = {SPIRAL_LENGTH_R} R, turn φ = {phi:.2f}°",
        f"arc turn 90° − 2φ = {np.degrees(shape.arc_turn):.2f}°, length {shape.arc_turn:.3f} R",
        "dashed: the plain 90° corner of radius R,",
        "whose curvature jumps from 0 to 1/R",
    ]
    for j, line in enumerate(notes):
        svg.text((x0, 30 + 13 * j), line, "lbl")
    return svg.save(out, "spiral_corner.svg")


# ---------------------------------------------------------------- 3.7, blending at equal parameter
BLEND_CIRCLE_R = 0.05  # m, the worked example of oml_loft.md section 2.1
BLEND_HALF = 0.05  # m, half the 0.1 m square
BLEND_CORNER_R = 0.01  # m


def blend_quarters(v: np.ndarray, thirds: bool) -> tuple[np.ndarray, np.ndarray]:
    """A quarter circle parameterized by angle, and a quarter of the rounded square parameterized
    either by arc length or with each of its three pieces given a third of v, each at v in [0, 1]."""
    a = BLEND_CIRCLE_R * np.column_stack([np.cos(v * np.pi / 2), np.sin(v * np.pi / 2)])
    side = BLEND_HALF - BLEND_CORNER_R
    arc = BLEND_CORNER_R * np.pi / 2
    total = 2 * side + arc
    if thirds:
        breaks, lengths = (1 / 3, 2 / 3), (side, arc, side)
        s = np.where(
            v < breaks[0],
            v * 3 * lengths[0],
            np.where(
                v < breaks[1],
                side + (v - breaks[0]) * 3 * arc,
                side + arc + (v - breaks[1]) * 3 * side,
            ),
        )
    else:
        s = v * total
    k = np.empty_like(a)
    on_first = s <= side
    on_arc = (s > side) & (s < side + arc)
    on_last = s >= side + arc
    k[on_first] = np.column_stack([np.full(on_first.sum(), BLEND_HALF), s[on_first]])
    ang = (s[on_arc] - side) / BLEND_CORNER_R
    k[on_arc] = side + BLEND_CORNER_R * np.column_stack([np.cos(ang), np.sin(ang)])
    k[on_last] = np.column_stack(
        [side - (s[on_last] - side - arc), np.full(on_last.sum(), BLEND_HALF)]
    )
    return a, k


def blend_edge_angle(w: float, v_joint: float = 1 / 3, h: float = 1e-7) -> float:
    """The turn, in degrees, of the blend's tangent across the rectangle's joint at `v_joint`, with
    its pieces given a third of v each."""
    v = np.array([v_joint - 2 * h, v_joint - h, v_joint + h, v_joint + 2 * h])
    a, k = blend_quarters(v, thirds=True)
    b = (1 - w) * a + w * k
    t_minus, t_plus = b[1] - b[0], b[3] - b[2]
    cos = np.dot(t_minus, t_plus) / np.linalg.norm(t_minus) / np.linalg.norm(t_plus)
    return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))


def blend_peak_curvature(w: float, n: int = 20001) -> float:
    """The largest curvature, in 1/m, of the blend at weight `w` with the rectangle's speed
    proportional to arc length, sampled at n points of v."""
    v = np.linspace(0.0, 1.0, n)
    a, k = blend_quarters(v, thirds=False)
    b = (1 - w) * a + w * k
    d1 = np.gradient(b, v, axis=0)
    d2 = np.gradient(d1, v, axis=0)
    cross = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    kappa = np.abs(cross) / np.linalg.norm(d1, axis=1) ** 3
    return float(kappa[2:-2].max())


def fig_equal_parameter(out: Path) -> Path:
    """The same circle and rounded square, blended at equal parameter under two parameterizations
    of the square: one smooth, one with an edge at each of its joints."""
    W, H = 900, 360
    svg = Svg(
        W,
        H,
        "a quarter circle and a quarter rounded square blended at equal parameter, smooth when the "
        "square runs at constant speed and creased when each of its pieces takes a third of v",
    )
    k = 4600.0  # px per m
    rulings = np.linspace(0.0, 1.0, 13)
    for p, (thirds, title) in enumerate(
        [
            (False, "square's speed proportional to arc length"),
            (True, "each piece of the square a third of v"),
        ]
    ):
        ox, oy = 60 + 450 * p, 300

        def to(q, ox=ox, oy=oy):
            return (ox + q[0] * k, oy - q[1] * k)

        v = np.linspace(0.0, 1.0, 601)
        a, sq = blend_quarters(v, thirds)
        ra, rk = blend_quarters(rulings, thirds)
        for i in range(len(rulings)):
            svg.line(to(ra[i]), to(rk[i]), "join")
        for w in (0.25, 0.75):
            svg.path([to(q) for q in (1 - w) * a + w * sq], "purple")
        svg.path([to(q) for q in 0.5 * a + 0.5 * sq], "red")
        svg.path([to(q) for q in a], "teal")
        svg.path([to(q) for q in sq], "ink")
        for i in range(len(rulings)):
            svg.dot(to(rk[i]), "dotk", 2.0)
            svg.dot(to(ra[i]), "hteal", 2.0)
        svg.text((ox, 30), title, "plbl")
        if thirds:
            for vj in (1 / 3, 2 / 3):
                aj, kj = blend_quarters(np.array([vj]), True)
                q = to(0.5 * aj[0] + 0.5 * kj[0])
                svg.dot(q, "hred", 4.0)
            q = to(
                0.5 * blend_quarters(np.array([1 / 3]), True)[0][0]
                + 0.5 * blend_quarters(np.array([1 / 3]), True)[1][0]
            )
            svg.text(
                (q[0] + 10, q[1] + 4), f"edge {blend_edge_angle(0.5):.2f}° at w = 1/2", "gclbl"
            )
        else:
            svg.text(
                (ox, 46),
                f"peak curvature at w = 1/2: {blend_peak_curvature(0.5):.0f} m⁻¹, below the corner's 100",
                "lbl",
            )
    legend = [
        ("teal", "circle, radius 50 mm, v by angle"),
        ("ink", "square 100 mm, corners 10 mm"),
        ("red", "blend at w = 1/2"),
        ("purple", "blends at w = 1/4 and 3/4"),
        ("join", "lines joining equal v"),
    ]
    for j, (cls, label) in enumerate(legend):
        x, y = 60 + 300 * (j % 3), H - 28 + 16 * (j // 3)
        svg.line((x, y - 4), (x + 22, y - 4), cls)
        svg.text((x + 28, y), label, "lbl")
    return svg.save(out, "equal_parameter.svg")


# ---------------------------------------------------------------- 3.8, the transition's shape
RAMP_LENGTHS_R = (0.5, SPIRAL_LENGTH_R, 2.0)  # transition lengths L_t / R drawn


def transition_ramp(
    length: float, n: int = 201
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """The decided transition at `length` (in R): its points, its distance along itself as a
    fraction of its length, its rate of curvature rise over a linear ramp's 1/(R L_t), and the
    peak of that ratio."""
    tr = sp.transition(length)
    t = np.linspace(0.0, 1.0, n)
    pts = sp.bezier_eval(tr.poles, t)
    s = np.array([sp.ph_length(tr.w, x) for x in t]) / tr.length
    return pts, s, sp.ph_profile(tr.w, t).dkappa_ds * tr.length, tr.peak_ratio


def fig_transition_ramps(out: Path) -> Path:
    """The decided transition at three lengths: its shape, and how fast its curvature rises
    against a linear ramp's constant rate."""
    W, H = 900, 370
    svg = Svg(
        W,
        H,
        "the decided spiral transition at three lengths: its shape, and the rate its curvature "
        "rises at, as a share of a linear ramp's, touching its peak twice",
    )
    classes = ("teal", "red", "purple")
    labels = ("plbl", "gclbl", "nclbl")
    k = 190.0
    ox, oy = 50, 300
    x0, y0, w, h = 540, 80, 320, 210
    lo, hi = 0.4, 1.25

    def tp(si, ri):
        return (x0 + w * si, y0 + h * (hi - ri) / (hi - lo))

    svg.line(tp(0, lo), tp(1, lo), "rule")
    svg.line(tp(0, lo), tp(0, hi), "rule")
    svg.path([tp(0, 1), tp(1, 1)], "ghost")
    for r in (0.5, 1.0):
        svg.text((x0 - 4, tp(0, r)[1] + 4), f"{r:g}", "lbl", "end")
    svg.text((x0, tp(0, lo)[1] + 16), "0", "lbl", "middle")
    svg.text((x0 + w, tp(0, lo)[1] + 16), "L_t", "lbl", "middle")
    svg.text((x0 + w / 2, tp(0, lo)[1] + 32), "distance along the transition", "lbl", "middle")
    svg.text((x0, 40), "rate of curvature rise, dκ/ds, as a share of", "plbl")
    svg.text((x0, 54), "a linear ramp's 1/(R L_t) (dashed)", "plbl")
    svg.line((ox - 10, oy), (ox + 2.1 * k, oy), "ink")
    svg.text((ox, 40), "shape, in units of R, from where it leaves the side", "plbl")
    for j, length in enumerate(RAMP_LENGTHS_R):
        pts, s, ratio, peak = transition_ramp(length)
        svg.path([(ox + p[0] * k, oy - p[1] * k) for p in pts], classes[j])
        end = pts[-1]
        svg.dot((ox + end[0] * k, oy - end[1] * k), "dotk")
        svg.path([tp(a, b) for a, b in zip(s, ratio, strict=True)], classes[j])
        svg.text((ox + end[0] * k + 8, oy - end[1] * k - 8), f"L_t = {length:g} R", labels[j])
        svg.text(
            (x0 + 8, tp(0, lo)[1] - 50 + 14 * j), f"L_t = {length:g} R: peak {peak:.3f}", labels[j]
        )
    return svg.save(out, "transition_ramps.svg")


# ---------------------------------------------------------------- 3.9, the revolved cross-section
REVOLVED_SECTION = (0.1, 0.05)  # m, the ellipse drawn: width along the axis, height across it
REVOLVED_DIAMETER_M = 0.12
REVOLVED_ANGLE_RAD = np.radians(10.0)


def revolved_points(kind: od.Revolved, n: int = 60) -> np.ndarray:
    """The outline FreeCAD revolves, as (x, radius) points in m, from `oml.revolved.outline`."""
    from math import comb

    from oml import revolved

    out = []
    for span in revolved.outline(kind, "figure"):
        deg = len(span.weights) - 1
        t = np.linspace(0.0, 1.0, n)[:, None]
        basis = np.hstack([comb(deg, i) * t**i * (1 - t) ** (deg - i) for i in range(deg + 1)])
        wb = basis * span.weights
        out.append((wb @ span.poles) / wb.sum(axis=1, keepdims=True))
    return np.vstack(out)


def fig_revolved_modes(out: Path) -> Path:
    """One ellipse section placed by each mode: its upper half swept into a spheroid, and all of it
    held off the axis and swept into a ring, untilted and tilted about its front point."""
    W, H = 900, 330
    svg = Svg(
        W,
        H,
        "an ellipse section in the plane through the axis: its upper half swept into a spheroid, and "
        "all of it held half the diameter off the axis and swept into a ring, untilted and tilted",
    )
    section = od.Ellipse(*REVOLVED_SECTION)
    k = 1500.0
    panels = [
        ("upper mode", od.Revolved(od.RevolvedMode.UPPER, section)),
        (
            "flow-through, Angle 0",
            od.Revolved(od.RevolvedMode.FLOW_THROUGH, section, REVOLVED_DIAMETER_M, 0.0),
        ),
        (
            "flow-through, Angle 10°",
            od.Revolved(
                od.RevolvedMode.FLOW_THROUGH,
                section,
                REVOLVED_DIAMETER_M,
                float(REVOLVED_ANGLE_RAD),
            ),
        ),
    ]
    for p, (title, kind) in enumerate(panels):
        ox, oy = 50 + 295 * p, 250

        def to(q, ox=ox, oy=oy):
            return (ox + q[0] * k, oy - q[1] * k)

        pts = revolved_points(kind)
        svg.line((ox - 20, oy), (ox + 0.14 * k + 20, oy), "axis")
        svg.text((ox + 0.14 * k + 20, oy + 14), "axis", "lbl", "end")
        svg.path([to(q) for q in pts], "sec", close=p > 0)
        svg.dot(to((0.0, 0.0 if p == 0 else REVOLVED_DIAMETER_M / 2)), "dotk", 3.0)
        svg.text((ox, 30), title, "plbl")
        if p == 0:
            svg.text((ox, 46), "upper half swept: a spheroid", "lbl")
        else:
            svg.line(to((0.0, 0.0)), to((0.0, REVOLVED_DIAMETER_M / 2)), "rule")
            svg.text((ox - 4, oy - REVOLVED_DIAMETER_M / 2 * k / 2), "D/2", "lbl", "end")
            svg.text((ox, 46), "all of it swept: a ring", "lbl")
        if p == 2:
            # the untilted section, for comparison, and the chord's turn about the front point
            base = revolved_points(panels[1][1])
            svg.path([to(q) for q in base], "ghost", close=True)
            front = np.array([0.0, REVOLVED_DIAMETER_M / 2])
            a = REVOLVED_ANGLE_RAD
            svg.line(to(front), to(front + [0.1, 0.0]), "join")
            svg.line(to(front), to(front + 0.1 * np.array([np.cos(a), -np.sin(a)])), "red")
            svg.text(to(front + [0.1, 0.004]), "α", "gclbl")
    svg.text(
        (50, H - 12),
        "Dots: the middle of the section's front edge, on the axis in the upper mode and D/2 off it in a ring.",
        "lbl",
    )
    return svg.save(out, "revolved_modes.svg")


# ---------------------------------------------------------------- 3.10, airfoil sections
AIRFOIL_CHORD_M = 0.1


def bezier_points(poles: np.ndarray, t: np.ndarray) -> np.ndarray:
    """A polynomial Bezier span's points at each t."""
    from math import comb

    deg = len(poles) - 1
    basis = np.column_stack([comb(deg, i) * t**i * (1 - t) ** (deg - i) for i in range(deg + 1)])
    return basis @ poles


def naca_0012_upper() -> np.ndarray:
    """The NACA 0012's upper surface as `oml.airfoil` builds it: one Bezier span in s = sqrt(x)."""
    from oml import airfoil

    _lower, upper = airfoil.surfaces(od.Naca4Digit(AIRFOIL_CHORD_M, 0.12, False))
    assert len(upper) == 1
    return upper[0]


def fig_airfoil_construction(out: Path) -> Path:
    """The exact symmetric 4-digit airfoil as one span in s, and a cambered one's thickness laid
    perpendicular to its mean line, which steps in curvature at maximum camber."""
    from oml import airfoil
    from oml import mean_line as ml

    W, H = 900, 560
    svg = Svg(
        W,
        H,
        "the NACA 0012 upper surface as one Bezier span in s with its poles and equal steps of s, "
        "and the NACA 2412 with its mean line and thickness laid perpendicular to it",
    )
    k = 8000.0
    # A: NACA 0012, exact
    ox, oy = 50, 150
    poles = naca_0012_upper()

    def ta(q):
        return (ox + q[0] * k, oy - q[1] * k)

    pts = bezier_points(poles, np.linspace(0, 1, 300))
    svg.line((ox - 5, oy), (ox + AIRFOIL_CHORD_M * k + 5, oy), "axis")
    svg.path([ta(q) for q in pts], "sec")
    svg.path([ta(q) for q in pts * [1, -1]], "ghost")
    svg.path([ta(q) for q in poles], "poly")
    for q in poles:
        svg.dot(ta(q), "dot", 2.4)
    for q in bezier_points(poles, np.linspace(0, 1, 11)):
        svg.line(ta((q[0], 0.0)), ta(q), "join")
        svg.dot(ta(q), "dotk", 2.0)
    svg.text((ox, 30), f"A. NACA 0012: exact, one span of degree {len(poles) - 1} in s", "plbl")
    svg.text((ox, 46), "purple: its Bézier poles; ticks: equal steps of s = √x", "lbl")
    svg.text((ox, oy + 80), "x = s²: steps of s crowd toward the leading edge,", "lbl")
    svg.text((ox, oy + 94), "where √x is steep, and the curve is a polynomial in s", "lbl")
    # B: NACA 2412, its mean line and thickness laid perpendicular
    ox2, oy2 = 50, 420
    camber, position = 0.02, 0.4
    line = ml.four_digit(camber, position)
    lower, upper = airfoil.surfaces(od.Naca4Digit(AIRFOIL_CHORD_M, 0.12, False, camber, position))

    def tb(q):
        return (ox2 + q[0] * k, oy2 - q[1] * k)

    svg.line((ox2 - 5, oy2), (ox2 + AIRFOIL_CHORD_M * k + 5, oy2), "axis")
    for side in (lower, upper):
        for span in side:
            svg.path([tb(q) for q in bezier_points(span, np.linspace(0, 1, 120))], "sec")
    x = np.linspace(0, 1, 200)
    yc = np.where(x < position, line.ahead(x), line.behind(x))
    svg.path(
        [tb((AIRFOIL_CHORD_M * a, AIRFOIL_CHORD_M * b)) for a, b in zip(x, yc, strict=True)], "red"
    )
    root, *rest = airfoil.FOUR_DIGIT
    half = (0.12 / airfoil.REFERENCE_THICKNESS) * (
        root * np.sqrt(x) + sum(c * x ** (j + 1) for j, c in enumerate(rest))
    )
    for xi in (0.1, 0.25, 0.4, 0.6, 0.8):
        p = line.ahead if xi < position else line.behind
        slope = float(p.deriv()(xi))
        nrm = np.array([-slope, 1.0]) / np.hypot(slope, 1.0)
        c = np.array([xi, float(p(xi))])
        t = float(np.interp(xi, x, half))
        svg.line(tb(AIRFOIL_CHORD_M * (c - t * nrm)), tb(AIRFOIL_CHORD_M * (c + t * nrm)), "teal")
    mc = (AIRFOIL_CHORD_M * position, AIRFOIL_CHORD_M * camber)
    svg.dot(tb(mc), "hred", 3.5)
    svg.text((tb(mc)[0] + 6, tb(mc)[1] + 80), "maximum camber, x = 0.4:", "gclbl")
    svg.text((tb(mc)[0] + 6, tb(mc)[1] + 94), "the mean line's two parabolas meet", "gclbl")
    svg.text((ox2, 290), "B. NACA 2412: cambered, fitted (§3.5)", "plbl")
    svg.text((ox2, 306), "red: mean line; teal: thickness laid perpendicular to it", "lbl")
    return svg.save(out, "airfoil_construction.svg")


# ---------------------------------------------------------------- 3.11, the pod and the Cobra
POD = (1.0, 5.0)  # length (m) and OpenVSP's fineness ratio, length over the largest radius
COBRA = {
    "nose_x_radius_m": 0.3,
    "x_power": 2.5,
    "nose_y_radius_m": 0.2,
    "nose_upper_radius_m": 0.15,
    "nose_lower_radius_m": 0.12,
    "nose_upper_power": 2.0,
    "nose_lower_power": 2.0,
    "aft_length_m": 1.0,
    "aft_y_radius_m": 0.1,
    "aft_upper_radius_m": 0.06,
    "aft_lower_radius_m": 0.04,
    "aft_upper_power": 4.0,
    "aft_lower_power": 3.0,
}


def fig_other_bodies(out: Path) -> Path:
    """OpenVSP's pod from its two Bezier spans, and a Cobra's outlines in side and plan view with
    their tangent points, and its sections, from the formula of section 3.11."""
    from oml import cobra as cb
    from oml import pod as pd

    W, H = 900, 600
    svg = Svg(
        W,
        H,
        "OpenVSP's pod outline from its two cubic Bezier spans, and a Cobra's outlines in side and "
        "plan view, each a superellipse nose joined to a straight aft line, with its sections",
    )
    # A: the pod
    pod = od.Pod(*POD)
    k = 330.0
    ox, oy = 40, 150

    def ta(q):
        return (ox + q[0] * k, oy - q[1] * k)

    svg.line((ox - 10, oy), (ox + POD[0] * k + 10, oy), "axis")
    for span in pd.outline_m(pod):
        svg.path([ta(q) for q in span], "poly")
        for q in span:
            svg.dot(ta(q), "dot", 2.4)
        pts = bezier_points(span, np.linspace(0, 1, 80))
        svg.path([ta(q) for q in pts], "sec")
        svg.path([ta(q) for q in pts * [1, -1]], "ghost")
    r = pd.radius_m(pod)
    svg.line(ta((0.5 * POD[0], 0)), ta((0.5 * POD[0], r)), "rule")
    svg.text((ta((0.5 * POD[0], r / 2))[0] + 6, ta((0.5 * POD[0], r / 2))[1]), "r = L / f", "lbl")
    svg.text((ox, 30), f"A. Pod: L = {POD[0]:g} m, fineness f = {POD[1]:g}", "plbl")
    svg.text((ox, 46), "two cubic Bézier spans (poles purple), revolved", "lbl")
    # B and C: the Cobra in side and plan view; D: its sections
    c = od.Cobra(**COBRA)
    f = cb.formula(c)
    a = c.nose_x_radius_m
    kb = 330.0
    xs = np.linspace(-a, c.aft_length_m, 400)

    def outline_pts(o, sign):
        return [(x + a, sign * o.radius(x)) for x in xs]

    for j, (title, top, bottom, top_label, bottom_label) in enumerate(
        [
            ("B. Cobra, side view", f.upper, f.lower, "H_U(X)", "H_L(X)"),
            ("C. Cobra, plan view", f.waterline, f.waterline, "W(X)", ""),
        ]
    ):
        bx, by = 40, 330 + 170 * j

        def tb(q, bx=bx, by=by):
            return (bx + q[0] * kb, by - q[1] * kb)

        svg.line((bx - 10, by), (bx + (a + c.aft_length_m) * kb + 10, by), "axis")
        svg.path([tb(q) for q in outline_pts(top, 1)], "sec")
        svg.path([tb(q) for q in outline_pts(bottom, -1)], "sec")
        for o, sign in ((top, 1), (bottom, -1)):
            svg.dot(tb((o.x0 + a, sign * o.r0)), "hred", 3.0)
        svg.line(tb((a, -0.17)), tb((a, 0.17)), "join")
        end = a + c.aft_length_m
        svg.line(tb((end, -bottom.r_aft)), tb((end, top.r_aft)), "sec")
        svg.text((bx, by - 85), title, "plbl")
        svg.text((tb((0.62 * (a + c.aft_length_m), 0))[0], by - 40 - 30 * j), top_label, "lbl")
        if bottom_label:
            svg.text((tb((0.62 * (a + c.aft_length_m), 0))[0], by + 50), bottom_label, "lbl")
    svg.text(
        (40, H - 14),
        "Red dots: the tangent points, where each nose superellipse meets its "
        "straight aft line. Gray line: the nose's top, X = 0.",
        "lbl",
    )
    # D: sections at the nose's top, midway along the aft body, and at the aft face
    dx, dy = 650, 420
    kd = 600.0
    svg.text((dx - 80, 245), "D. Cobra, sections", "plbl")
    svg.text((dx - 80, 261), "teal: X = 0, the nose's top", "plbl")
    svg.text((dx - 80, 275), "purple: X = L_A / 2", "nclbl")
    svg.text((dx - 80, 289), "red: X = L_A, the flat aft face", "gclbl")
    svg.line((dx - 130, dy), (dx + 130, dy), "join")
    svg.line((dx, dy - 110), (dx, dy + 90), "join")
    for x_m, cls in ((a, "teal"), (a + c.aft_length_m / 2, "purple"), (a + c.aft_length_m, "red")):
        ang = np.linspace(0, 2 * np.pi, 241)
        pts = [f.point(x_m, np.cos(t), np.sin(t)) for t in ang]
        svg.path([(dx + y * kd, dy - z * kd) for y, z in pts], cls, close=True)
    return svg.save(out, "other_bodies.svg")


FIGURES = (
    fig_section_types,
    fig_square_at_plane,
    fig_fuse_by_halves,
    fig_pieces,
    fig_corner_spread,
    fig_spiral_corner,
    fig_equal_parameter,
    fig_transition_ramps,
    fig_revolved_modes,
    fig_airfoil_construction,
    fig_other_bodies,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 3 into `out`."""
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
