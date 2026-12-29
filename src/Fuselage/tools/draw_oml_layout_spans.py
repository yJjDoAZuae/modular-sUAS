"""The span figures of `doc/design/oml.md`'s open questions on layout.

  * `joint_crease.svg` (OQ-DES-OML76) -- the section across the body at the square station and
    21.7 mm from the circle, where it turns by 2.45° at a joint; and, around the outline, how the
    push along the normal turns, as built and by each alternative.
  * `crease_along_span.svg` (OQ-DES-OML76) -- a circle, a square set at an angle and a square,
    with the joints' lengthwise lines that crease, and the largest crease along the body.
  * `circle_spread.svg` (OQ-DES-OML77) -- a circle beside a square in three pieces, and the
    fraction of the way from one side's values to the next around it, by each alternative.
  * `partly_set_spans.svg` (OQ-DES-OML78) -- a station with its top and bottom set and its sides
    blank, the direction leaving it at the corner in the spans either side, and the ratio
    alternative 4 spreads round the corner.
  * `partly_set_export.svg` (OQ-DES-OML79) -- what each alternative writes for that station's
    sides, and the directions the loft finds for its blank right side.
  * `revolved_off_axis.svg` (OQ-DES-OML80) -- revolved halves that end off the axis or dip
    across it, and a ring too small for its section, with the volumes each way.
  * `sharp_to_round.svg` (OQ-DES-OML104) -- a span from a square corner to a round one: the
    corner along the span under each alternative, its radius, and the turn at the corner.

OML76, OML77 and OML79 draw what `oml.loft` builds for bodies made through the definition
reader; OML78 and OML80's first two panels are schematic, as their captions say. Lengths are
millimeters on the page; the bodies are defined in meters.

    uv run python src/Fuselage/tools/draw_oml_layout_spans.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
from figures import bodies, figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.frame import Frame, Oblique  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import loft  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_layout"

#: Text sizes (page units) for these figures, shown about 900 units wide.
LABEL_PX, TITLE_PX = 11, 12


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


def _closed(pts: np.ndarray) -> np.ndarray:
    return np.vstack([pts, pts[:1]])


def smoothstep(x: float) -> float:
    """The loft's quintic spread, 10x^3 - 15x^4 + 6x^5, from its Bernstein coefficients."""
    return float(loft.bernstein_eval(loft.QUINTIC_SPREAD, x))


#: The square of OML76, OML77 and OML79: 100 mm with 10 mm corners (m).
SQUARE_M, SQUARE_CORNER_M = 0.1, 0.01


def square(width_m: float = SQUARE_M) -> str:
    return bodies.rounded_rectangle(width_m, width_m, SQUARE_CORNER_M)


# ---------------------------------------------------------------- OML76
#: The body: an 85 mm circle, then the square set at an angle, then the square.
CREASE_CIRCLE_M, CREASE_ANGLES_DEG = 0.085, (-10.0, -30.0)
#: A crease shown red on the body: larger than this (deg).
CREASE_SHOWN_DEG = 0.3


def crease_body(angle_deg: float) -> od.Segment:
    d = bodies.body(bodies.circle(CREASE_CIRCLE_M), square(), square())
    s0, s1, s2 = d.stations
    middle = replace(s1, controls=bodies.every_side(math.radians(angle_deg)))
    return replace(d, stations=(s0, middle, s2))


def crease_deg(patches: list[loft.Patch], q: int, s: float) -> float:
    """The crease across the joint after piece q at a fraction s along the span: the angle
    between the two patches' normals there."""
    a = loft.patch_normal(patches[q], s, 1.0)
    b = loft.patch_normal(patches[(q + 1) % len(patches)], s, 0.0)
    return math.degrees(math.acos(min(1.0, abs(float(a @ b)))))


def crease_along(angle_deg: float, per_span: int = 41) -> list[tuple[float, float]]:
    """The largest crease at any joint, at points along the body: (x m, degrees)."""
    d = crease_body(angle_deg)
    out = []
    for i in range(len(d.stations) - 1):
        patches = loft.span_patches(d, i)
        for s in np.linspace(0, 1, per_span):
            worst = max(crease_deg(patches, q, float(s)) for q in range(len(patches)))
            out.append((d.stations[i].x_m + (d.stations[i + 1].x_m - d.stations[i].x_m) * s, worst))
    return out


#: Where the crease is largest on the body at -10°: a fraction of the span from the circle.
CREASE_PEAK_FRACTION = 0.43
#: The square's half side beside a corner, and its corner's length (mm).
HALF_SIDE_MM = SQUARE_M * 500 - SQUARE_CORNER_M * 1000
CORNER_LENGTH_MM = math.pi / 2 * SQUARE_CORNER_M * 1000


def joint_cut_mm(fraction: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """The section across the -10° body at `fraction` of the span from the circle, near the
    top-right corner's lower joint: the corner piece and the half side after it (y, z in mm),
    the joint, and the turn of the section there (deg). The cut is planar: every patch's
    curve at one fraction lies at one x."""
    patches = loft.span_patches(crease_body(CREASE_ANGLES_DEG[0]), 0)
    corner, side = patches[10], patches[11]
    u = np.linspace(0, 1, 120)
    a = np.array([loft.patch_point(corner, fraction, t)[1:] for t in u]) * 1000
    b = np.array([loft.patch_point(side, fraction, t)[1:] for t in u]) * 1000
    e = 1e-7
    ta = loft.patch_point(corner, fraction, 1.0)[1:] - loft.patch_point(corner, fraction, 1 - e)[1:]
    tb = loft.patch_point(side, fraction, e)[1:] - loft.patch_point(side, fraction, 0.0)[1:]
    cos = float(ta @ tb) / float(np.linalg.norm(ta) * np.linalg.norm(tb))
    return a, b, a[-1], math.degrees(math.acos(min(1.0, cos)))


#: The powers k of the side correction drawn in the figure, tau being u^k (1 - u) from the joint:
#: spread along the whole half side (the least k that adds no step in curvature at the side's
#: middle), and kept close to the joint.
SPREAD_K, CONCENTRATED_K = 3, 8


def side_slopes() -> tuple[float, float]:
    """The square's half side's reparameterization in the -10° body's first span, from its middle
    to the joint: the polynomial's slopes at its two ends."""
    b = loft.layout(crease_body(CREASE_ANGLES_DEG[0]), 0).b
    first = b.pieces[0]
    assert isinstance(b.pieces[1].segment, loft.sec.Arc) and first.psi is None
    return b.end_slopes[0] if b.end_slopes else (1.0, 1.0)


def push_rate(
    at: np.ndarray,
    s_over_r: float,
    side_share: float | None,
    k: int = 2,
    slopes: tuple[float, float] = (1.0, 1.0),
) -> np.ndarray:
    """How fast the station's push along the normal turns, per length of outline, along the
    outline's own direction. `at` runs from -1 at the middle of the half side through 0 at the
    joint to 0.5 at the middle of the corner, each piece by its own fraction of its length.

    `side_share` is None for the loft as built; otherwise the share of the joint's rate the half
    side's correction supplies, the corner's correction supplying the rest: 0 corrects on the
    corner alone, 1 on the side alone. The side's part is u^k (1 - u) in the patch's parameter u,
    which runs along the half side by the polynomial with `slopes` at the middle and the joint;
    the corner's is the cubic in the arc's own rational parameter. Both are exact, so the rate is
    read through the two reparameterizations, not in the length."""
    out = np.zeros_like(at)
    on_corner = at > 0
    out[on_corner] = -s_over_r
    if side_share is None:
        return out
    if side_share < 1.0:
        # The corner's part, (1 - 6t + 6t^2) in the arc's parameter t, over the arc's speed in t.
        turn = math.pi / 2
        t = np.array([arc_parameter(float(x) * turn, turn) for x in at[on_corner]])
        tk = math.tan(turn / 4)
        speed_ratio = (1 + (tk * (2 * t - 1)) ** 2) / (1 + tk**2)
        out[on_corner] += (1 - side_share) * s_over_r * (1 - 6 * t + 6 * t**2) * speed_ratio
    if side_share > 0.0:
        r = loft.reparameterization(*slopes)
        dr = len(r) - 1
        dr_coeffs = dr * np.diff(r)
        v = at[~on_corner] + 1
        grid = np.linspace(0.0, 1.0, 4001)
        r_grid = np.array([float(loft.bernstein_eval(r, g)) for g in grid])
        u = np.interp(v, r_grid, grid)
        r_dot = np.array([float(loft.bernstein_eval(dr_coeffs, x)) for x in u])
        g_dot = k * u ** (k - 1) * (1 - u) - u**k
        out[~on_corner] = side_share * s_over_r * g_dot * slopes[1] / r_dot
    return out


def fig_joint_crease(out: Path) -> Path:
    svg = _page(900, 1380, "The crease at a rounded rectangle's joint, and each alternative")
    svg.notes((20, 22), (
        "The body: an 85 mm circle; 50 mm on, a 100 mm square with 10 mm corner arcs, whose sides "
        "leave it at -10°;",
        "then the same square 50 mm further on. Panels A and B look along the body at the square's "
        "top-right corner.",
    ), step=16)  # fmt: skip
    windows = (
        (1.0, "A. Cut across the body at the square,", "50 mm from the circle (at the station)"),
        (CREASE_PEAK_FRACTION, "B. Cut across the body 21.7 mm from the circle",
         "(between the stations, where the crease is sharpest)"),
    )  # fmt: skip
    for k, (fraction, title, sub) in enumerate(windows):
        left = 20 + 450 * k
        svg.text((left, 70), title, "klbl")
        svg.text((left, 86), sub, "klbl")
        a, b, joint, turn = joint_cut_mm(fraction)
        window = (joint[0] - 13, joint[1] - 14, joint[0] + 13, joint[1] + 9)
        f = Frame.fitted(window, 300, left + 60, 100)

        def inside(
            pts: np.ndarray, w: tuple[float, ...] = window, f: Frame = f
        ) -> list[tuple[float, float]]:
            keep = (
                (pts[:, 0] >= w[0])
                & (pts[:, 0] <= w[2])
                & (pts[:, 1] >= w[1])
                & (pts[:, 1] <= w[3])
            )
            return [f(q) for q in pts[keep]]

        svg.path(inside(a), "ink thick")
        svg.path(inside(b), "teal thick")
        for pts, sgn in ((a, 1.0), (b, -1.0)):
            t = (pts[-1] - pts[-2]) if sgn > 0 else (pts[1] - pts[0])
            t = t / np.linalg.norm(t)
            svg.line(f(joint), f(joint + sgn * 9.0 * t), "red dash")
        svg.dot(f(joint), "dotk", 4)
        svg.notes((f(joint)[0] + 10, f(joint)[1] + 4), ("joint: where the", "side meets the arc"),
                  "klbl", step=14)  # fmt: skip
        svg.text(f(joint + [-6.0, 6.0]), "corner arc", "klbl", "end")
        svg.text(f(joint + [-11.0, -9.0]), "straight side", "plbl")
        if turn < 0.01:
            lines = ("Red dashes: the directions in which the arc and",
                     "the side arrive at the joint. They coincide:",
                     "the cut is smooth here.")  # fmt: skip
        else:
            lines = ("Red dashes: the same two directions. They differ",
                     f"by {turn:.2f}°, so the cut has a corner here. Along the",
                     "body, this corner traces the crease.")  # fmt: skip
        svg.notes((left + 10, 410), lines, "gclbl" if turn >= 0.01 else "klbl", step=16)

    s_over_r = 50 * math.sin(math.radians(CREASE_ANGLES_DEG[0])) / (SQUARE_CORNER_M * 1000)
    top = 490.0
    svg.text((20, top), "C. Around the square's outline: how fast the across-body part of the "
             "surface's leaving direction turns", "klbl")  # fmt: skip
    xi = np.linspace(-1.0, 0.5, 1501)
    rate = f"{-s_over_r:.3f}"
    slopes = side_slopes()
    rows = (
        (None, 2, "red", "gclbl",
         ("Alternative 1, the crease kept: the loft as built. The rate jumps from 0 to "
          f"{rate} at the joint,",
          "where the straight side meets the arc; between the stations this jump is the crease "
          "of panel B.")),
        (0.0, 2, "teal", "plbl",
         ("Alternative 2, a correction on the corner arc. The arc's rate now starts from 0 at "
          "the joint,",
          "which is the side's rate there, so the rate no longer jumps and the surface has no "
          "crease.")),
        (1.0, SPREAD_K, "green", "xlbl",
         ("Alternative 3, a correction spread along the straight side. Its rate reaches "
          f"{rate} at the joint,",
          "which is the arc's rate there, so the rate no longer jumps and the surface has no "
          "crease.")),
        (1.0, CONCENTRATED_K, "purple", "nclbl",
         ("Alternative 4, the same as 3 but kept close to the joint (the power k of the text "
          f"is {CONCENTRATED_K}, against",
          f"{SPREAD_K} for alternative 3). The rate still meets {rate} at the joint, but most of "
          "the side keeps a rate near 0.")),
        (0.5, SPREAD_K, "ink", "klbl",
         ("Alternative 5, the correction split, half on the side and half on the arc. The two "
          "rates meet",
          f"halfway, at {-s_over_r / 2:.3f}, so the rate no longer jumps and the surface has no "
          "crease.")),
    )  # fmt: skip
    for j, (share, k, cls, lbl, name) in enumerate(rows):
        y0 = top + 22 + 120 * j
        svg.notes((40, y0 + 8), name, lbl, step=15)
        g = Axes(svg, (110, y0 + 36, 600, 60), (-1.0, 0.5), (-0.4, 1.4))
        g.frame()
        g.line((0, -0.4), (0, 1.4), "rule")
        svg.text((g.x(0.0) + 6, g.top + 10), "joint", "lbl")
        g.level(0.0, "axis")
        g.series(xi, push_rate(xi, s_over_r, share, k, slopes), f"{cls} thick")
        svg.text((100, g.y(-s_over_r) + 4), rate, "lbl", "end")
        svg.text((100, g.y(0) + 4), "0", "lbl", "end")
        svg.text((g.right + 8, g.y(-s_over_r) + 4), "mm per mm of outline", "lbl")
    for x, label, anchor in ((-1.0, "side's middle, 40 mm from the joint", "start"),
                             (0.5, "arc's middle, 7.85 mm past the joint", "end")):  # fmt: skip
        svg.text((g.x(x), g.bottom + 16), label, "lbl", anchor)
    svg.notes((20, g.bottom + 46), (
        "What is plotted. At every point of the square's outline the surface leaves the station "
        "leaning 10° inward.",
        "The part of that leaving direction that lies across the body points along the outline's "
        "normal (the line",
        "at right angles to the outline) and has the length s = 50 mm × sin(-10°) = -8.68 mm. "
        "Along the straight side",
        "the normal keeps one direction, so this part does not turn. Around the arc, of radius "
        "R = 10 mm, the normal",
        f"turns steadily, so this part turns at -s/R = {rate} mm per mm of outline. Between the "
        "stations the surface's",
        "direction around the body is made from these parts, so a jump in the rate becomes a "
        "jump in the surface's",
        "direction there. Each correction adds a small part along the outline that removes the "
        "jump. The side and",
        "the arc are each drawn by their own fraction of their length, so the arc is drawn at "
        "about 2.5 times the side's scale.",
        "Each correction is drawn exactly as the loft would build it: in the patch's own "
        "parameter around the body,",
        "read back into length along the outline. Alternatives 6 and 7 have no row of their own. "
        "Alternative 6 is",
        "alternative 5 with the share found for each span. Alternative 7 adds one of the "
        "corrections 2 to 6 only at",
        "joints where the next station's outline is not parallel to this one's, so at each joint "
        "it draws either as",
        "row 1 or as the correction chosen.",
    ), step=16)  # fmt: skip
    return svg.save(out, "joint_crease.svg")


def fig_crease_along_span(out: Path) -> Path:
    svg = _page(900, 900, "The crease along a span from a circle to a square set at an angle")
    first = CREASE_ANGLES_DEG[0]
    svg.text((20, 26), f"A. The body at {first:g}°: an {CREASE_CIRCLE_M * 1000:g} mm circle, then a "
             f"{SQUARE_M * 1000:g} mm square with {SQUARE_CORNER_M * 1000:g} mm corners, then the "
             f"same square, {bodies.SPACING_M * 1000:g} mm apart", "klbl")  # fmt: skip
    d = crease_body(first)
    view = Oblique(300, 230, 2400, depth=0.45, angle_rad=math.radians(28))

    def v(p: np.ndarray) -> tuple[float, float]:
        return view(float(p[0]), float(p[1]), float(p[2]))

    f = np.linspace(0, 1, 12)
    for i in range(len(d.stations) - 1):
        patches = loft.span_patches(d, i)
        n = len(patches)
        worst = [max(crease_deg(patches, q, float(s)) for s in np.linspace(0.05, 0.95, 10))
                 for q in range(n)]  # fmt: skip
        for q in range(n):
            for s in (0.0, 0.25, 0.5, 0.75) if i == 0 else (0.0, 0.5):
                svg.path([v(loft.patch_point(patches[q], s, u)) for u in np.linspace(0, 1, 9)],
                         "ghost thin")  # fmt: skip
            line = [v(loft.patch_point(patches[q], s, 1.0)) for s in np.linspace(0, 1, 30)]
            svg.path(line, "red thick" if worst[q] > CREASE_SHOWN_DEG else "ink thin")
        for q in range(n):
            for s in (0.0, 1.0) if i == 0 else (1.0,):
                svg.path([v(loft.patch_point(patches[q], s, u)) for u in f], "ink")
    for x_m, label in ((0.0, "circle"), (0.05, f"square, set at {first:g}°"), (0.1, "square")):
        svg.text(view(x_m, 0, -0.062), label, "klbl", "middle")
    svg.notes((40, 412), ("Red: the joints' lengthwise lines across which the surface creases. "
                          "Between the two squares,",
                          "whose sides are parallel, the same lines carry no crease."), "gclbl",
              step=16)  # fmt: skip

    svg.text((20, 480), "B. The largest crease at any joint, along the body, from the loft as "
             "built", "klbl")  # fmt: skip
    b = Axes(svg, (110, 520, 710, 300), (0.0, 0.1), (0.0, 5.0))
    b.y_ticks(range(6), fmt="{:g}°".format, grid=True)
    for x_m, label in ((0.0, "circle"), (0.05, "square at θ"), (0.1, "square")):
        b.line((x_m, 0), (x_m, 5), "ghost")
        svg.text((b.x(x_m), b.bottom + 16), label, "lbl", "middle")
        svg.text((b.x(x_m), b.bottom + 30), f"{x_m * 1000:.0f} mm", "lbl", "middle")
    for angle, cls, text in ((CREASE_ANGLES_DEG[0], "teal thick", "plbl"),
                             (CREASE_ANGLES_DEG[1], "red thick", "gclbl")):  # fmt: skip
        pts = crease_along(angle)
        b.series([p[0] for p in pts], [p[1] for p in pts], cls)
        x_top, top = max(pts, key=lambda p: p[1])
        # Labeled in the empty span between the squares, level with each peak.
        svg.text((b.x(0.06), b.y(top) + 4), f"θ = {angle:g}°: largest {top:.2f}° at "
                 f"{x_top * 1000:.0f} mm", text)  # fmt: skip
    svg.text((20, 872), "Zero at each station, largest near the middle of the span from the "
             "circle, and zero on the span between the squares.")  # fmt: skip
    return svg.save(out, "crease_along_span.svg")


# ---------------------------------------------------------------- OML77
#: The circle beside the square (m).
SPREAD_CIRCLE_M = 0.08


def circle_pieces() -> tuple[float, float]:
    """The turns (rad) of the circle's first quarter in the loft's layout beside the square: the
    piece matched to the square's half side, and the one matched to its corner."""
    d = bodies.body(square(), bodies.circle(SPREAD_CIRCLE_M), square())
    pieces = loft.layout(d, 0).b.pieces
    return abs(pieces[0].segment.turn_rad), abs(pieces[1].segment.turn_rad)


def square_shares() -> tuple[float, float]:
    """The square's half side and corner as shares of its quarter's length: the loft's
    parameter shares on the circle beside it."""
    half = SQUARE_M / 2 - SQUARE_CORNER_M
    corner = math.pi / 2 * SQUARE_CORNER_M
    quarter = 2 * half + corner
    return half / quarter, corner / quarter


def arc_parameter(phi: float, turn: float) -> float:
    """The parameter of a symmetric rational quadratic arc of `turn` at angle `phi` from its
    start: tan((phi - h)/2) = tan(h/2)(2 tau - 1), h half the turn."""
    h = turn / 2
    return 0.5 * (math.tan((phi - h) / 2) / math.tan(h / 2) + 1.0)


def spread(phi: float, alternative: int) -> float:
    """The fraction of the way from the right side's values to the bottom's at angle `phi`
    round the circle's quarter, by alternative 1, 2 or 3."""
    half_turn, corner_turn = circle_pieces()
    if alternative == 1:
        return smoothstep(arc_parameter(phi, math.pi / 2))
    if alternative == 2:
        if phi <= half_turn:
            return 0.0
        if phi <= half_turn + corner_turn:
            return smoothstep(arc_parameter(phi - half_turn, corner_turn))
        return 1.0
    sh, sc = square_shares()
    if phi <= half_turn:
        return smoothstep(sh * arc_parameter(phi, half_turn))
    if phi <= half_turn + corner_turn:
        return smoothstep(sh + sc * arc_parameter(phi - half_turn, corner_turn))
    return smoothstep(sh + sc + sh * arc_parameter(phi - half_turn - corner_turn, half_turn))


def fig_circle_spread(out: Path) -> Path:
    svg = _page(900, 570, "How a circle spreads side-by-side values beside a square")
    half_turn, corner_turn = circle_pieces()
    r = SPREAD_CIRCLE_M / 2 * 1000
    a, c = SQUARE_M / 2 * 1000, SQUARE_CORNER_M * 1000
    svg.notes((20, 26), (f"A. One quarter, seen along the body: the {2 * r:g} mm circle",
                         f"and the {2 * a:g} mm square beside it ({c:g} mm corners)"), "klbl",
              step=16)  # fmt: skip
    f = Frame(60, 90, 6.0)
    svg.path([f(a, 0), f(a, -(a - c))], "ghost")
    svg.path(f.all(arc_points((a - c, -(a - c)), c, 0, -math.pi / 2, 30)), "ghost")
    svg.path([f(a - c, -a), f(0, -a)], "ghost")
    svg.text(f(a + 1, -20), "square:", "lbl")
    svg.text(f(a + 1, -23), "half side", "lbl")
    svg.text(f(a + 2, -47), "corner", "lbl")
    start = 0.0
    for turn, cls in (
        (half_turn, "teal thick"),
        (corner_turn, "red thick"),
        (half_turn, "teal thick"),
    ):
        svg.path(f.all(arc_points((0, 0), r, -start, -(start + turn), 40)), cls)
        start += turn
    for angle, on_square in ((0, (a, 0)), (half_turn, (a, -(a - c))),
                             (half_turn + corner_turn, (a - c, -a)), (math.pi / 2, (0, -a))):  # fmt: skip
        p = (r * math.cos(-angle), r * math.sin(-angle))
        svg.line(f(p), f(on_square), "ghost")
        svg.dot(f(p), "dotk", 3.5)
        svg.dot(f(on_square), "dot", 3.5)
    svg.notes(f(2, -3), ("circle: three pieces, matched", "to the square's half side,",
                         "corner and half side"), "plbl", step=18)  # fmt: skip
    svg.text(f(22, -14), f"{math.degrees(half_turn):.1f}°", "plbl")
    svg.text(f(16, -27), f"{math.degrees(corner_turn):.1f}°", "gclbl")
    svg.text(f(5, -44), f"{math.degrees(half_turn):.1f}°", "plbl")
    svg.dot(f(0, 0), "dotk", 2.5)
    svg.text(f(1, 2), "center")
    svg.notes((20, 448), ("Dashes join matched points. The red piece is the one",
                          "matched to the corner; the teal ones to the half sides."), step=16)  # fmt: skip

    svg.notes((420, 26), ("B. The fraction g of the way from the right side's values",
                          "to the bottom's, around the circle's quarter"), "klbl", step=16)  # fmt: skip
    b = Axes(svg, (460, 90, 410, 310), (0.0, 90.0), (0.0, 1.0))
    b.y_ticks((0, 0.25, 0.5, 0.75, 1), grid=True)
    b.x_ticks((0, 15, 30, 45, 60, 75, 90), fmt="{:g}°".format)
    svg.text(((b.left + b.right) / 2, b.bottom + 34), "angle around the circle from the right "
             "side's middle", "lbl", "middle")  # fmt: skip
    for edge in (half_turn, half_turn + corner_turn):
        b.line((math.degrees(edge), 0), (math.degrees(edge), 1), "red dash thin")
    svg.text((b.x(45), b.y(1) - 8), "corner's piece", "gclbl", "middle")
    phis = np.linspace(0, math.pi / 2, 400)
    degs = np.degrees(phis)
    b.series(degs, [spread(p, 1) for p in phis], "teal thick")
    b.series(degs, [spread(p, 3) for p in phis], "purple dash")
    b.series(degs, [spread(p, 2) for p in phis], "red")
    svg.text((420, 456), "1. quintic in ψ, the quarter's own parameter", "plbl")
    svg.text((420, 472), "3. quintic in the loft's parameter (dashed)", "nclbl")
    svg.text((420, 488), "2. only across the corner's piece", "gclbl")
    at = math.degrees(half_turn)
    svg.notes((420, 512), (f"At {at:.1f}°, the end of the first piece: g = {spread(half_turn, 1):.3f} "
                           f"in 1,", f"{spread(half_turn, 3):.3f} in 3, and 0 in 2.",
                           f"Alternative 2 makes the whole change within {math.degrees(corner_turn):.1f}°; "
                           "1 and 3 over 90°."), step=16)  # fmt: skip
    return svg.save(out, "circle_spread.svg")


# ---------------------------------------------------------------- OML78
#: The illustration: the set top's angle, the blank side's found direction taken as, and the two
#: spans' lengths (mm); the middle station 90 mm with 10 mm corners.
PARTLY_SET_DEG, PARTLY_FOUND_DEG, SPAN_BEFORE_MM, SPAN_AFTER_MM = -5.0, -10.0, 20.0, 80.0
#: How much larger than true the angles are drawn in panel B.
ANGLE_DRAWN = 3


def _direction(deg: float, length: float) -> np.ndarray:
    return np.array([length * math.cos(math.radians(deg)), length * math.sin(math.radians(deg))])


def corner_directions(alternative: int) -> tuple[np.ndarray, np.ndarray]:
    """The derivative leaving the station at the corner's middle, toward the span before and the
    span after: the set side's and the blank side's directions averaged, each span's speed in
    proportion to its length (alternative 2), or the ratio between the spans spread too (4)."""
    set_dir = _direction(PARTLY_SET_DEG, SPAN_BEFORE_MM)
    before = 0.5 * set_dir + 0.5 * _direction(PARTLY_FOUND_DEG, SPAN_BEFORE_MM)
    if alternative == 2:
        after = 0.5 * set_dir + 0.5 * _direction(PARTLY_FOUND_DEG, SPAN_AFTER_MM)
    else:
        after = (1 + (SPAN_AFTER_MM / SPAN_BEFORE_MM - 1) * smoothstep(0.5)) * before
    return before, after


def _angle_deg(v: np.ndarray) -> float:
    return math.degrees(math.atan2(v[1], v[0]))


def fig_partly_set_spans(out: Path) -> Path:
    svg = _page(900, 730, "A partly set station's surface either side")
    svg.text((20, 26), "A. The middle station, seen along the body", "klbl")
    f = Frame(150, 160, 1.9)
    h, r = 45.0, 10.0
    svg.path([f(-35, 45), f(35, 45)], "teal thick")
    svg.path([f(-35, -45), f(35, -45)], "teal thick")
    svg.path([f(45, -35), f(45, 35)], "purple thick")
    svg.path([f(-45, -35), f(-45, 35)], "purple thick")
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        a0 = math.pi / 2 * k
        svg.path(f.all(arc_points((sx * (h - r), sy * (h - r)), r, a0, a0 + math.pi / 2, 12)),
                 "red thick")  # fmt: skip
    svg.text(f(0, 52), f"top: set at {PARTLY_SET_DEG:g}°", "plbl", "middle")
    svg.text(f(0, -60), "bottom: set", "plbl", "middle")
    svg.text(f(50, 0), "right: blank", "nclbl")
    svg.text(f(-50, 0), "blank", "nclbl", "end")
    svg.notes(f(44, 52), ("corner: the change", "from set to blank"), "gclbl", step=14)
    svg.notes((20, 290), ("The middle square, 90 mm, with 10 mm corners,",
                          f"between a 100 mm square {SPAN_BEFORE_MM:g} mm before it and a",
                          f"60 mm square {SPAN_AFTER_MM:g} mm after it."), step=16)  # fmt: skip

    svg.notes((440, 26), ("B. The direction leaving the station at the corner's middle,",
                          f"in the span before ({SPAN_BEFORE_MM:g} mm) and the span after "
                          f"({SPAN_AFTER_MM:g} mm)"), "klbl", step=16)  # fmt: skip
    for oy, alternative, title in ((140, 2, "2. Each side by its own rule"),
                                   (370, 4, "4. The ratio between the spans spread too")):  # fmt: skip
        ox = 460.0
        before, after = corner_directions(alternative)
        svg.text((ox, oy - 70), title, "klbl")
        svg.line((ox - 10, oy), (ox + 330, oy), "ghost")
        svg.text((ox + 330, oy - 6), "along the body", "lbl", "end")
        a1, a2 = _angle_deg(before), _angle_deg(after)
        for a, length, cls, text, label, dy in ((a1, 80, "teal", "plbl", f"before: {a1:.2f}°", -10),
                                                (a2, 220, "red", "gclbl", f"after: {a2:.2f}°", 16)):  # fmt: skip
            e = (ox + length * math.cos(math.radians(ANGLE_DRAWN * a)),
                 oy - length * math.sin(math.radians(ANGLE_DRAWN * a)))  # fmt: skip
            svg.arrow((ox, oy), e, cls, 9)
            svg.text((e[0] + 8, e[1] + dy), label, text)
        if alternative == 2:
            note, cls = (
                f"{abs(a2 - a1):.2f}° apart: the surface creases across the station",
                "gclbl",
            )
        else:
            ratio = np.linalg.norm(after) / np.linalg.norm(before)
            note, cls = (
                f"same direction: no crease; the after one is {ratio:.1f} times as long",
                "xlbl",
            )
        svg.text((ox, oy + 128), note, cls)
    svg.notes((20, 360), ("Panel B is an illustration in the plane of the corner's",
                          f"normal, with angles drawn {ANGLE_DRAWN} times their size: the set top",
                          f"at {PARTLY_SET_DEG:g}°, the blank side's found direction taken as "
                          f"{PARTLY_FOUND_DEG:g}°,",
                          "each span's speed in proportion to its length."), step=16)  # fmt: skip

    ratio = SPAN_AFTER_MM / SPAN_BEFORE_MM
    svg.text((20, 550), "C. Alternative 4: the ratio of the after span's derivative to the before "
             "span's, around the corner", "klbl")  # fmt: skip
    c = Axes(svg, (80, 572, 780, 120), (0.0, 1.0), (1.0, ratio))
    c.y_ticks(range(1, int(ratio) + 1), grid=True)
    fs = np.linspace(0, 1, 200)
    c.series(fs, [1 + (ratio - 1) * smoothstep(u) for u in fs], "green thick")
    svg.text((c.x(0), c.bottom + 18), "set side: 1, the derivative as written", "plbl")
    svg.text((c.x(1), c.bottom + 18), f"blank side: {SPAN_AFTER_MM:g} / {SPAN_BEFORE_MM:g} = "
             f"{ratio:g}, the spans' lengths", "nclbl", "end")  # fmt: skip
    mid = 1 + (ratio - 1) * smoothstep(0.5)
    svg.text((c.x(0.5) + 8, c.y(mid) + 4), f"{mid:g} at the middle", "xlbl")
    return svg.save(out, "partly_set_spans.svg")


# ---------------------------------------------------------------- OML79
#: The body: a 100 mm square, a 90 mm square with its top and bottom set and its sides blank, and
#: a 60 mm square, every other control blank.
EXPORT_WIDTHS_M, EXPORT_SET_DEG = (0.1, 0.09, 0.06), -5.0
#: How far each way of writing the station lies from the loft, as the document measures it (mm).
EXPORT_OFF_MM = {"now": 7.7, "2": 3.6, "3": 1.4}


def export_body() -> od.Segment:
    d = bodies.body(*(square(w) for w in EXPORT_WIDTHS_M))
    blank = bodies.controls({})
    middle = bodies.controls({
        s: od.SideControls(math.radians(EXPORT_SET_DEG), 1.0, 0.0, 0.0)
        for s in (od.Side.TOP, od.Side.BOTTOM)
    })  # fmt: skip
    s0, s1, s2 = d.stations
    return replace(d, stations=(replace(s0, controls=blank), replace(s1, controls=middle),
                                replace(s2, controls=blank)))  # fmt: skip


def found_right(toward: od.Direction) -> od.SideControls:
    """The controls the loft finds on the middle station's blank right side."""
    return loft.found_controls(export_body(), 1, toward, od.Side.RIGHT)


def fig_partly_set_export(out: Path) -> Path:
    svg = _page(900, 650, "Writing a partly set station to OpenVSP")
    svg.text((20, 26), "A. The middle station's four sides: as defined, and what OpenVSP holds "
             "after it rebuilds the body", "klbl")  # fmt: skip
    set_cls, blank_cls, wrong_cls, found_cls = "teal", "purple", "red", "green"
    panels = (
        (110, "As defined", (f"set {EXPORT_SET_DEG:g}°", set_cls), ("blank", blank_cls),
         ("top and bottom set,", "sides blank"), "lbl"),
        (330, "Written as now", (f"set {EXPORT_SET_DEG:g}°", set_cls), ("set: stored", wrong_cls),
         ("OpenVSP copies the top's", "flag: sides set to stored",
          f"numbers; {EXPORT_OFF_MM['now']:g} mm off"), "gclbl"),
        (550, "Alternative 2", ("blank", blank_cls), ("blank", blank_cls),
         ("all written blank; the set", f"{EXPORT_SET_DEG:g}° is lost; {EXPORT_OFF_MM['2']:g} mm off"),
         "nclbl"),
        (770, "Alternative 3", (f"set {EXPORT_SET_DEG:g}°", set_cls), ("set: found", found_cls),
         ("sides written with the loft's", f"found values; {EXPORT_OFF_MM['3']:g} mm off"), "xlbl"),
    )  # fmt: skip
    text_of = {"teal": "plbl", "purple": "nclbl", "red": "gclbl", "green": "xlbl"}
    for cx, title, (top_label, top_cls), (side_label, side_cls), note, note_cls in panels:
        f = Frame(cx, 140, 0.9)
        for a, b in (((-35, 45), (35, 45)), ((-35, -45), (35, -45))):
            svg.path([f(a), f(b)], f"{top_cls} thick")
        for a, b in (((45, 35), (45, -35)), ((-45, 35), (-45, -35))):
            svg.path([f(a), f(b)], f"{side_cls} thick")
        for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            a0 = math.pi / 2 * k
            svg.path(f.all(arc_points((sx * 35, sy * 35), 10, a0, a0 + math.pi / 2, 10)), "ghost")
        svg.text((cx, 140 - 72), title, "klbl", "middle")
        svg.text(f(0, 50), top_label, text_of[top_cls], "middle")
        svg.text(f(52, -2), side_label, text_of[side_cls])
        svg.notes((cx, 140 + 66), note, note_cls, step=15, anchor="middle")
    svg.text((20, 262), "Colors: teal set by the designer, purple blank, red set to numbers nobody "
             "chose, green set to the values the loft finds.")  # fmt: skip

    svg.text((20, 310), "B. The right side seen from above: its half-width along the body, and the "
             "directions the loft finds at the middle station", "klbl")  # fmt: skip
    f = Frame(140, 540, 6.0, 0, 25)
    xs = [round(i * bodies.SPACING_M * 1000) for i in range(3)]
    halves = [w * 1000 / 2 for w in EXPORT_WIDTHS_M]
    svg.line(f(0, 25), f(100, 25), "ghost")
    svg.text((f(0, 25)[0] - 8, f(0, 25)[1] + 4), "25 mm", "lbl", "end")
    for x, y, w in zip(xs, halves, EXPORT_WIDTHS_M, strict=True):
        svg.line(f(x, 25), f(x, y), "axis")
        svg.text(f(x, 21.5), f"{x} mm", "lbl", "middle")
        svg.text((f(x, y)[0], f(x, y)[1] - 10), f"{w * 1000:g} mm square", "klbl", "middle")
    svg.text((f(0, halves[0])[0] - 8, f(0, halves[0])[1] + 4), f"{halves[0]:g} mm", "lbl", "end")
    svg.path([f(x, y) for x, y in zip(xs, halves, strict=True)], "purple thick")
    for toward, sgn, at in (
        (od.Direction.PREVIOUS, -1, (3, 43)),
        (od.Direction.NEXT, 1, (55, 28.5)),
    ):
        found = found_right(toward)
        deg = math.degrees(found.angle_rad or 0.0)
        length = 30
        tip = (xs[1] + sgn * length * math.cos(math.radians(deg)),
               halves[1] + sgn * length * math.sin(math.radians(deg)))  # fmt: skip
        svg.arrow(f(xs[1], halves[1]), f(tip), "green", 9)
        neighbor = EXPORT_WIDTHS_M[0 if sgn < 0 else 2] * 1000
        strength = f"{found.strength:.3f}".rstrip("0").rstrip(".")
        svg.text(f(at), f"toward the {neighbor:g} mm square: {deg:.2f}°, strength {strength}",
                 "xlbl")  # fmt: skip
    svg.notes(
        (20, 600),
        ("The half-width of the right side along the body, true to scale, its axis starting at 25 "
         "mm. Each found direction is the",
         "straight taper to that neighbor, since the middle station allows a kink there (continuity "
         "0). Alternative 3 writes these as",
         f"the right side's values toward each neighbor, OpenVSP's RightLAngle and RightRAngle; the "
         f"top and bottom keep their set {EXPORT_SET_DEG:g}°."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "partly_set_export.svg")


# ---------------------------------------------------------------- OML80
#: The ring of panel C: the circle's radius and how far its center is held off the axis (mm),
#: and the volumes the document measures: OpenVSP's, and the solid FreeCAD builds (mm^3).
RING_R_MM, RING_OFFSET_MM = 50.0, 40.0
RING_OPENVSP_MM3, RING_BUILT_MM3 = 1_974_054, 1_984_287


def ring_signed_mm3() -> float:
    """Pappus's theorem, signed: 2 pi x the section's area x its centroid's distance."""
    return 2 * math.pi * math.pi * RING_R_MM**2 * RING_OFFSET_MM


def ring_beyond() -> tuple[float, float]:
    """The circular segment beyond the axis: its area (mm^2), and how far its centroid lies
    beyond the axis (mm), from 2 c^3 / (3 A) with c the half chord."""
    r, d = RING_R_MM, RING_OFFSET_MM
    c = math.sqrt(r * r - d * d)
    area = r * r * math.acos(d / r) - d * c
    return area, 2 * c**3 / (3 * area) - d


def fig_revolved_off_axis(out: Path) -> Path:
    svg = _page(900, 620, "A revolved section that ends off its axis or crosses it")
    xs = np.linspace(0, 200, 400)
    for ox, title, lines, outline, dips in (
        (40.0, "A. A half that ends off the axis",
         ("upper half, its front end 10 mm above the", "center line: the end is closed by a disc (red)"),
         50 * np.sin(np.pi * xs / 200) + 10 * (1 - xs / 200), False),
        (480.0, "B. A half that dips across the axis",
         ("upper half, its top pressed 10 mm below the", "center line in the middle"),
         50 * np.sin(np.pi * xs / 200) - 60 * np.exp(-(((xs - 100) / 22) ** 2)), True),
    ):  # fmt: skip
        f = Frame(ox, 180, 1.6)
        svg.text((ox, 40), title, "klbl")
        svg.notes((ox, 56), lines, step=14)
        kept = np.maximum(outline, 0)
        svg.polygon(f.all([(0, 0), *zip(xs, kept, strict=True), (200, 0)]), "fgreen")
        svg.polygon(f.all([(0, 0), *zip(xs, -kept, strict=True), (200, 0)]), "fgreen")
        if dips:
            beyond = np.maximum(-outline, 0)
            for sgn in (1, -1):
                svg.polygon(
                    f.all([*zip(xs, sgn * beyond, strict=True), (200, 0), (0, 0)]), "fpurple"
                )
        svg.line(f(-10, 0), f(210, 0), "ghost")
        svg.text(f(212, -2), "axis", "lbl")
        svg.path(f.all(np.c_[xs, outline]), "ink thick")
        svg.path(f.all(np.c_[xs, -outline]), "ink dash thin")
        if outline[0] != 0:
            svg.line(f(0, 0), f(0, outline[0]), "red thick")
    svg.notes(
        (40, 300),
        ("Black: the outline; black dashes: its image across the axis, which the sweep also makes. "
         "Green: what alternative 2",
         "builds, the outline's own side swept. Purple: the part across the axis, swept with its "
         "radius taken as positive, which",
         "alternative 3 adds; in B it gives a third solid between the two lobes, as OpenVSP's "
         "surface shows. A and B are schematic;",
         "C is to scale."),
        step=16,
    )  # fmt: skip

    r, d = RING_R_MM, RING_OFFSET_MM
    svg.text((40, 400), f"C. A ring too small for its section: a {2 * r:g} mm circle held {d:g} mm "
             f"off the axis (a ring of {2 * d:g} mm diameter)", "klbl")  # fmt: skip
    f = Frame(170, 570, 1.15)
    circle = arc_points((0, d), r, 0, 2 * math.pi, 300)
    svg.polygon(f.all(circle), "fgreen")
    svg.path(f.all(circle), "ink thick")
    half_angle = math.acos(d / r)
    segment = arc_points((0, d), r, -math.pi / 2 - half_angle, -math.pi / 2 + half_angle, 60)
    svg.polygon(f.all(segment), "fpurple")
    svg.polygon(f.all(segment * [1, -1]), "fpurple")
    svg.path(f.all(_closed(segment * [1, -1])), "purple thin")
    svg.line(f(-80, 0), f(80, 0), "ghost")
    svg.text(f(82, -3), "axis", "lbl")
    svg.text(f(40, 85), "the section", "klbl")
    svg.notes(
        f(0, -24),
        (f"purple: the part {r - d:g} mm beyond the axis,", "and its image, inside the ring"),
        "nclbl",
        step=14,
        anchor="middle",
    )
    area, beyond = ring_beyond()
    signed = ring_signed_mm3()
    sweep = 2 * math.pi * area * beyond
    svg.notes(
        (330, 480),
        ("OpenVSP counts the purple part as negative volume (Pappus's theorem, signed):",
         f"2π × {math.pi * r * r:,.0f} mm² × {d:g} mm = {signed:,.0f} mm³ (OpenVSP: "
         f"{RING_OPENVSP_MM3:,}).",
         "Alternatives 2 and 3 take it as positive. Its image lies inside the swept ring,",
         f"so it adds nothing, and the solid is the main part's sweep: {RING_BUILT_MM3:,} mm³.",
         f"The difference is the purple part's own sweep: 2π × {area:.2f} mm² × {beyond:.3f} mm",
         f"= {sweep:,.0f} mm³; the built solid is {RING_BUILT_MM3 - signed:,.0f} mm³ above the "
         "signed volume."),
        step=18,
    )  # fmt: skip
    return svg.save(out, "revolved_off_axis.svg")


# ---------------------------------------------------------------- OML104
#: The span: a 100 mm square with square corners, then the same square with 15 mm corners, 60 mm
#: on, every control along the axis, so the sides stay flat and parallel (m).
SOFTEN_WIDTH_M, SOFTEN_CORNER_M, SOFTEN_SPAN_M = 0.1, 0.015, 0.06
#: Alternative 3's corner stays sharp over this fraction of the span, then rounds.
SOFTEN_HOLD = 0.5
#: The places along the span that the figure draws (fractions of the span).
SOFTEN_AT = (0.0, 0.25, 0.5, 0.75, 1.0)


def soften_body() -> od.Segment:
    """The span as the definition reader takes it: what `oml.loft` builds is alternative 1."""
    return bodies.body(
        bodies.rounded_rectangle(SOFTEN_WIDTH_M, SOFTEN_WIDTH_M, 0.0),
        bodies.rounded_rectangle(SOFTEN_WIDTH_M, SOFTEN_WIDTH_M, SOFTEN_CORNER_M),
        spacing_m=SOFTEN_SPAN_M,
    )


def lofted_quadrant_mm(s: float) -> np.ndarray:
    """The section the loft builds at fraction s of the span, the quadrant toward +y and +z
    (y, z in mm), ordered from the right side round to the top."""
    patches = loft.span_patches(soften_body(), 0)
    pts = np.array([loft.patch_point(q, s, u) for q in patches for u in np.linspace(0, 1, 121)])
    yz = pts[:, 1:] * 1000
    yz = yz[(yz[:, 0] > -1e-9) & (yz[:, 1] > -1e-9)]
    order = np.argsort(np.arctan2(yz[:, 1], yz[:, 0]))
    return yz[order]


def _rational_quadratic(poles: np.ndarray, middle_weight: float, n: int = 61) -> np.ndarray:
    v = np.linspace(0, 1, n)[:, None]
    b = np.hstack([(1 - v) ** 2, 2 * v * (1 - v) * middle_weight, v**2])
    return (b @ poles) / b.sum(1, keepdims=True)


def _crease_pieces_mm() -> tuple[tuple[np.ndarray, ...], tuple[np.ndarray, ...]]:
    """Alternative 2's two corner pieces at each station, as rational quadratics' poles (mm).
    At the square station each piece is the last corner radius of a side, ending at the
    corner C; at the round station each is half the corner arc, ending at its middle M."""
    h, r = SOFTEN_WIDTH_M * 500, SOFTEN_CORNER_M * 1000
    c, t_side, t_top = np.array([h, h]), np.array([h, h - r]), np.array([h - r, h])
    m = np.array([h - r, h - r]) + r * np.array([1.0, 1.0]) / math.sqrt(2)
    k = r * math.tan(math.radians(22.5))
    square = (np.array([t_side, (t_side + c) / 2, c]), np.array([c, (c + t_top) / 2, t_top]))
    round_ = (np.array([t_side, [h, h - r + k], m]), np.array([m, [h - r + k, h], t_top]))
    return square, round_


#: The middle weight of a rational quadratic that draws a 45 degree arc exactly.
HALF_ARC_WEIGHT = math.cos(math.radians(22.5))


def crease_quadrant_mm(s: float) -> np.ndarray:
    """Alternative 2's section at fraction s: the sides as at both stations, and the two corner
    pieces blended point by point with the loft's quintic spread."""
    g = smoothstep(s)
    square, round_ = _crease_pieces_mm()
    h = SOFTEN_WIDTH_M * 500
    pieces = [(1 - g) * _rational_quadratic(a, HALF_ARC_WEIGHT)
              + g * _rational_quadratic(b, HALF_ARC_WEIGHT) for a, b in zip(square, round_, strict=True)]  # fmt: skip
    return np.vstack([[[h, 0.0]], pieces[0], pieces[1], [[0.0, h]]])


def crease_angle_deg(s: float) -> float:
    """Alternative 2's crease at fraction s: the turn between the two pieces' tangents where
    they meet, in the section."""
    g = smoothstep(s)
    square, round_ = _crease_pieces_mm()

    def end_tangent(poles: np.ndarray, at_end: bool) -> np.ndarray:
        # a rational quadratic with end weights 1 leaves its ends at 2 w (P1 - P0)
        return 2 * HALF_ARC_WEIGHT * ((poles[2] - poles[1]) if at_end else (poles[1] - poles[0]))

    a = (1 - g) * end_tangent(square[0], True) + g * end_tangent(round_[0], True)
    b = (1 - g) * end_tangent(square[1], False) + g * end_tangent(round_[1], False)
    cos = float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b))
    return math.degrees(math.acos(min(1.0, max(-1.0, cos))))


def held_fraction(s: float) -> float:
    """Alternative 3: where along today's rounding the section at s is. Sharp up to the hold,
    then the whole rounding over the rest of the span."""
    return 0.0 if s <= SOFTEN_HOLD else (s - SOFTEN_HOLD) / (1 - SOFTEN_HOLD)


def corner_radius_mm(s: float) -> float:
    """Alternative 1's corner radius at fraction s: the loft blends the point C with the arc,
    (1 - g) C + g arc(v), which is an arc of radius g r."""
    return smoothstep(s) * SOFTEN_CORNER_M * 1000


def fig_sharp_to_round(out: Path) -> Path:
    svg = _page(900, 820, "Where a corner that is square at one station and round at the next "
                "becomes smooth")  # fmt: skip
    span_mm, r_mm = SOFTEN_SPAN_M * 1000, SOFTEN_CORNER_M * 1000
    svg.notes((20, 26), (f"A. The corner of the section at five places along the span: a "
                         f"{SOFTEN_WIDTH_M * 1000:g} mm square with square corners,",
                         f"then the same square with {r_mm:g} mm corners, {span_mm:g} mm on"),
              "klbl", step=16)  # fmt: skip
    styles = ("ink thick", "teal", "purple", "red", "ink thick dash")
    views = (
        ("1. Rounds at once (today's loft)", lofted_quadrant_mm),
        ("2. Crease fades to the round station", crease_quadrant_mm),
        (f"3. Sharp for {SOFTEN_HOLD * span_mm:g} mm, then rounds",
         lambda s: lofted_quadrant_mm(held_fraction(s))),
    )  # fmt: skip
    for i, (name, section) in enumerate(views):
        left = 70 + 285 * i
        ax = Axes(svg, (left, 96, 220, 220), (30.0, 52.0), (30.0, 52.0))
        ax.frame()
        ax.x_ticks((30, 40, 50))
        ax.y_ticks((30, 40, 50))
        svg.text((left, 82), name, "klbl")
        with svg.clip((left, 96), 220, 220):
            for s, cls in zip(SOFTEN_AT, styles, strict=True):
                yz = section(s)
                ax.series(yz[:, 0], yz[:, 1], cls)
    svg.text((70 + 110, 354), "y, across toward the side (mm)", "lbl", "middle")
    svg.text((70 + 285 * 2 + 110, 354), "x = 15 and 30 mm lie on the square", "lbl", "middle")
    svg.text((20, 86), "z (mm)", "lbl")
    x0 = 70.0
    for s, cls in zip(SOFTEN_AT, styles, strict=True):
        label = f"x = {s * span_mm:g} mm"
        if s == 0.0:
            label += " (square station)"
        elif s == 1.0:
            label += " (round station)"
        svg.line((x0, 382), (x0 + 24, 382), cls)
        svg.text((x0 + 30, 386), label, "lbl")
        x0 += 60 + 7.0 * len(label)

    svg.text((20, 418), "B. How the corner changes along the span", "klbl")
    xs = np.linspace(0.0, 1.0, 241)
    rad = Axes(svg, (70, 470, 330, 180), (0.0, span_mm), (0.0, 16.0))
    rad.axes((0, 15, 30, 45, 60), (0, 5, 10, 15), "x, along the span (mm)",
             "corner radius (mm)")  # fmt: skip
    rad.series(xs * span_mm, [corner_radius_mm(s) for s in xs], "ink thick")
    rad.series(xs * span_mm, [corner_radius_mm(held_fraction(s)) for s in xs], "ink thin")
    rad.end_label(span_mm * 0.42, corner_radius_mm(0.42), "1", "klbl", -14, -4)
    rad.end_label(span_mm * 0.75, corner_radius_mm(held_fraction(0.75)), "3", "klbl", 8, 10)
    svg.text((rad.left + 8, rad.top + 14), "2 has no radius: its corner is a crease", "lbl")

    ang = Axes(svg, (520, 470, 330, 180), (0.0, span_mm), (0.0, 100.0))
    ang.axes((0, 15, 30, 45, 60), (0, 30, 60, 90), "x, along the span (mm)",
             "turn of the section at the corner (°)")  # fmt: skip
    ang.series([0.0, 0.0, span_mm], [90.0, 0.0, 0.0], "ink thick")
    ang.series(xs * span_mm, [crease_angle_deg(s) for s in xs], "ink thick dash")
    hold = SOFTEN_HOLD * span_mm
    ang.series([0.0, hold, hold, span_mm], [90.0, 90.0, 0.0, 0.0], "ink thin")
    ang.end_label(2.0, 45.0, "1", "klbl", 4, 4)
    ang.end_label(0.62 * span_mm, crease_angle_deg(0.62), "2", "klbl", 6, -4)
    ang.end_label(hold, 70.0, "3", "klbl", 6, 4)
    svg.notes(
        (20, 738),
        ("In B the numbers name the alternatives. 1 is what the loft builds now: the corner is "
         "an arc whose radius grows",
         "from zero, so it is smooth everywhere but at the square station. 2 keeps a crease "
         "whose turn shrinks to nothing",
         f"at the round station. 3 keeps the corner square for {hold:g} mm, then rounds it over "
         "the rest of the span as 1 does",
         "over the whole. The sides are flat and parallel in all three."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "sharp_to_round.svg")


FIGURES = (
    fig_joint_crease,
    fig_crease_along_span,
    fig_circle_spread,
    fig_partly_set_spans,
    fig_partly_set_export,
    fig_revolved_off_axis,
    fig_sharp_to_round,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
