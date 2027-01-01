"""The span figures of `doc/design/oml.md`'s open questions on layout.

  * `joint_crease.svg` (OQ-DES-OML76) -- the section across the body at the square station and
    21.7 mm from the circle, where it turns by 2.45° at a joint; and, around the outline, how the
    push along the normal turns, as built and by each alternative.
  * `crease_along_span.svg` (OQ-DES-OML76) -- a circle, a square set at an angle and a square,
    with the joints' lengthwise lines that crease, and the largest crease along the body.
  * `side_spread.svg` (OQ-DES-OML95) -- a superellipse's quarter and a circle's beside a
    square, and the fraction of the way from one side's values to the next around each, by the
    facing direction and by each alternative.
  * `partly_set_spans.svg` (OQ-DES-OML78) -- a station with its top and bottom set and its sides
    blank, the direction leaving it at the corner in the spans either side, and the ratio
    alternative 4 spreads round the corner.
  * `partly_set_export.svg` (OQ-DES-OML79) -- what each alternative writes for that station's
    sides, and the directions the loft finds for its blank right side.
  * `revolved_off_axis.svg` (OQ-DES-OML80) -- revolved halves that end off the axis or dip
    across it, and a ring too small for its section, with the volumes each way.
  * `sharp_to_round.svg` (OQ-DES-OML104) -- a span from a square corner to a round one: the
    corner along the span under each alternative, its radius, and the turn at the corner.
  * `side_middle_step.svg` (OQ-DES-OML108) -- a square and a keystoned rectangle, the lines along
    which the span's curvature steps at a straight side's middle, how fast each station's outline is
    traced along that side by each alternative, and the step along the span.

OML76, OML79 and OML95 draw what `oml.loft` builds for bodies made through the definition
reader; OML78 and OML80's first two panels are schematic, as their captions say. Lengths are
millimeters on the page; the bodies are defined in meters.

    uv run python src/Fuselage/tools/draw_oml_layout_spans.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, replace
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


#: The square of OML76, OML79 and OML95: 100 mm with 10 mm corners (m).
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
    svg = _page(900, 1930, "The crease at a rounded rectangle's joint, and each alternative")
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
         ("The loft as built, which keeps the crease. The rate jumps from 0 to "
          f"{rate} at the joint,",
          "where the straight side meets the arc; between the stations this jump is the crease "
          "of panel B.")),
        (0.0, 2, "teal", "plbl",
         ("Alternative 1, a correction on the corner arc. The arc's rate now starts from 0 at "
          "the joint,",
          "which is the side's rate there, so the rate no longer jumps and the surface has no "
          "crease.")),
        (1.0, SPREAD_K, "green", "xlbl",
         ("Alternative 2, a correction spread along the straight side. Its rate reaches "
          f"{rate} at the joint,",
          "which is the arc's rate there, so the rate no longer jumps and the surface has no "
          "crease.")),
        (1.0, CONCENTRATED_K, "purple", "nclbl",
         ("Alternative 3, the same as 2 but kept close to the joint (the power k of the text "
          f"is {CONCENTRATED_K}, against",
          f"{SPREAD_K} for alternative 2). The rate still meets {rate} at the joint, but most of "
          "the side keeps a rate near 0.")),
        (0.5, SPREAD_K, "ink", "klbl",
         ("Alternative 4, the correction split, here half on the side and half on the arc. The two "
          "rates meet",
          f"halfway, at {-s_over_r / 2:.3f}, so the rate no longer jumps and the surface has no "
          "crease.")),
        (BEND_SIDE_SHARE, SPREAD_K, "green dash", "xlbl",
         ("Alternative 8, the split that adds the least bending to the direction field: here the "
          f"side takes {BEND_SIDE_SHARE:.3f}",
          f"of the step and the arc {1 - BEND_SIDE_SHARE:.3f}, from their lengths, 40 mm and "
          "7.85 mm, and the arc's turn of 45°.")),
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
        "read back into length along the outline. Alternatives 5, 6 and 7 have no row of their "
        "own. Alternative 5 is",
        "alternative 4 with the share found for each span. Alternative 6 adds one of the "
        "other corrections only at",
        "joints where the next station's outline is not parallel to this one's, so at each joint "
        "it draws either as",
        "the first row or as the correction chosen. Alternative 7 splits the step by a power p of "
        "the two curvatures;",
        "the side's curvature is 0, so with p above 0 it draws as alternative 1, with p below 0 "
        "as alternative 2, and",
        "with p = 0 as alternative 4 at a half share. Panel D shows a joint where the "
        "alternatives all differ.",
    ), step=16)  # fmt: skip
    _joint_splits(svg, g.bottom + 300)
    return svg.save(out, "joint_crease.svg")


#: Panel D's joint: the `bezier_spline`'s first smooth point, between a segment of curvature
#: 0.0089 1/mm and one of 0.0300 1/mm (OQ-DES-OML76's evidence of 2026-12-30).
SPLIT_CURVATURES_PER_MM = (0.0089, 0.0300)
#: Alternative 8's share for the flatter segment at that joint, from the two segments' lengths and
#: curvature along them, as OQ-DES-OML76's evidence of 2026-12-30 measured it.
SPLIT_BEND_SHARE = 0.533


def bend_cost(phi: float, n: int = 20001) -> float:
    """F of OQ-DES-OML76's least-bending split for a stretch of constant curvature turning phi
    (rad): the integral over x in [0, 1] of (g'' - phi^2 g)^2 + (2 phi g')^2, g = x (1 - x)^3."""
    x = np.linspace(0.0, 1.0, n)
    g = x * (1 - x) ** 3
    g1 = (1 - x) ** 2 * (1 - 4 * x)
    g2 = 6 * (1 - x) * (2 * x - 1)
    f = (g2 - phi**2 * g) ** 2 + (2 * phi * g1) ** 2
    return float(np.sum((f[1:] + f[:-1]) / 2) / (n - 1))


def bend_side_share(side_mm: float, arc_mm: float, turn_rad: float) -> float:
    """The straight side's share of the step at its joint with an arc, by the least-bending split:
    each stretch's share in proportion to its length over F."""
    ws, wa = side_mm / bend_cost(0.0), arc_mm / bend_cost(turn_rad)
    return ws / (ws + wa)


#: Panel C's alternative 8: the square's 40 mm half side against half of its 10 mm corner's arc.
BEND_SIDE_SHARE = bend_side_share(40.0, 5 * math.pi / 2, math.pi / 4)


def split_shares(k_flat: float, k_sharp: float) -> dict[str, float]:
    """The flatter segment's share of the step at a joint, by each alternative that splits it."""
    return {
        "1": 0.0,
        "7, p = 1": k_flat / (k_flat + k_sharp),
        "4": 0.5,
        "8": SPLIT_BEND_SHARE,
        "7, p = -1": k_sharp / (k_flat + k_sharp),
        "2": 1.0,
    }


def split_rate(
    t: np.ndarray, k_own: float, k_other: float, share: float, s_mm: float
) -> np.ndarray:
    """The rate around the outline of the push s n on one segment, at the fraction t of it from
    the joint, with this segment's share of the correction: -s k plus the share of the step
    s (k - k_other), carried by the rate of t (1 - t)^3, the form the loft builds on a free-form
    segment (1 at the joint, 0 at the far end)."""
    w = (1 - t) ** 2 * (1 - 4 * t)
    return -s_mm * k_own + share * s_mm * (k_own - k_other) * w


def _joint_splits(svg: Svg, top: float) -> None:
    s_mm = 50 * math.sin(math.radians(CREASE_ANGLES_DEG[0]))
    k_flat, k_sharp = SPLIT_CURVATURES_PER_MM
    svg.text((20, top), "D. At a joint between two curved segments: where each split puts the "
             "step", "klbl")  # fmt: skip
    svg.notes((20, top + 18), (
        f"A joint where the curvature steps from {k_flat:.4f} to {k_sharp:.4f} per mm, the sides set at "
        "-10° as above (s = -8.68 mm).",
        "Left of the joint, the flatter segment; right, the more curved one, each drawn from the "
        "joint to its far end.",
    ), "lbl", step=15)  # fmt: skip
    g = Axes(svg, (110, top + 66, 600, 170), (-1.0, 1.0), (0.0, 0.32))
    g.frame()
    g.line((0, 0.0), (0, 0.32), "rule")
    svg.text((g.x(0.0) + 6, g.top + 12), "joint", "lbl")
    left, right = np.linspace(0.0, 1.0, 401), np.linspace(0.0, 1.0, 401)
    raw_l, raw_r = -s_mm * k_flat, -s_mm * k_sharp
    g.series(-left, np.full_like(left, raw_l), "red dash")
    g.series(right, np.full_like(right, raw_r), "red dash")
    g.line((0.0, raw_l), (0.0, raw_r), "red dash")
    styles = {"1": "teal", "7, p = 1": "teal dash", "4": "ink", "8": "purple",
              "7, p = -1": "green dash", "2": "green"}  # fmt: skip
    shares = split_shares(k_flat, k_sharp)
    label_y = g.bottom + 30.0
    for alt, cls in styles.items():
        lam = shares[alt]
        g.series(-left, split_rate(left, k_flat, k_sharp, lam, s_mm), f"{cls} thick")
        g.series(right, split_rate(right, k_sharp, k_flat, 1 - lam, s_mm), f"{cls} thick")
        meet = raw_l + lam * s_mm * (k_flat - k_sharp)
        svg.dot(g.at(0.0, meet), "dotk", 3)
        label_y = min(g.y(meet) + 4, label_y - 15)
        svg.text((g.right + 8, label_y), f"{alt}: {meet:.3f}, {lam:.2f}", "lbl")
    for v in (0.0, 0.1, 0.2, 0.3):
        svg.text((100, g.y(v) + 4), f"{v:.1f}", "lbl", "end")
    g.y_title("rate, mm per mm of outline")
    svg.text((g.x(-1.0), g.bottom + 16), "the flatter segment's far end", "lbl")
    svg.text((g.x(1.0), g.bottom + 16), "the more curved segment's far end", "lbl", "end")
    svg.notes((20, g.bottom + 44), (
        f"Red dashes: the loft as built, {raw_l:.3f} on one side and {raw_r:.3f} on the other, "
        "stepping at the joint;",
        "between the stations this step is a crease. Each correction makes both rates meet at the "
        "joint (black dots),",
        "at a value between the two. Teal: alternative 1, all on the more curved side, which "
        "meets the flatter side's",
        "rate. Green: alternative 2, all on the flatter side. Black: alternative 4 at a half "
        "share. Teal dashes:",
        "alternative 7 with p = 1, each side's share in proportion to its curvature. Green "
        "dashes: alternative 7 with",
        "p = -1, in proportion to its radius of curvature. Purple: alternative 8, the least "
        "added bending, from the",
        "two segments' lengths and the curvature along them. The segments' speeds are taken as "
        "constant, and only this",
        "joint's correction is drawn. At the right, each alternative's number, the rate at which "
        "the two meet, and",
        "the flatter side's share of the step.",
    ), step=16)  # fmt: skip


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


# ---------------------------------------------------------------- OML95
#: The circle beside the square (m).
SPREAD_CIRCLE_M = 0.08
#: The superellipse between two rounded rectangles (m, and its exponent on every side).
SPREAD_SUPER_M, SPREAD_SUPER_POWER = (0.1, 0.08), 3.0
SPREAD_RECT_M, SPREAD_RECT_CORNER_M = (0.1, 0.08), 0.015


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


def facing_angle(psi: float) -> float:
    """The facing angle (rad) at which a quarter's rational parameter is `psi`: the inverse of
    `arc_parameter` over 90°, so that the facing-direction rule's value there is g(psi)."""
    return 2 * math.atan(math.tan(math.pi / 8) * (2 * psi - 1)) + math.pi / 4


def spread(phi: float, alternative: int) -> float:
    """The fraction g of the way from the right side's values to the bottom's at angle `phi`
    round the circle's quarter: by alternative 1, in the quarter's own parameter (the decided
    rule of OQ-DES-OML11), or by alternative 2, in the loft's parameter shared with the square."""
    if alternative == 1:
        return smoothstep(arc_parameter(phi, math.pi / 2))
    half_turn, corner_turn = circle_pieces()
    sh, sc = square_shares()
    if phi <= half_turn:
        return smoothstep(sh * arc_parameter(phi, half_turn))
    if phi <= half_turn + corner_turn:
        return smoothstep(sh + sc * arc_parameter(phi - half_turn, corner_turn))
    return smoothstep(sh + sc + sh * arc_parameter(phi - half_turn - corner_turn, half_turn))


def super_span() -> loft.Span:
    """The span from a rounded rectangle to the superellipse, laid out by the loft."""
    w, h = SPREAD_SUPER_M
    p = SPREAD_SUPER_POWER
    se = (
        f'type = "superellipse"\nwidth_m = {w!r}\nheight_m = {h!r}\ny_power = {p!r}\n'
        f"z_power = {p!r}\nlower_y_power = {p!r}\nlower_z_power = {p!r}\n"
    )
    r = bodies.rounded_rectangle(*SPREAD_RECT_M, SPREAD_RECT_CORNER_M)
    return loft.layout(bodies.body(r, se, r), 0)


def super_quarter() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[float]]:
    """Along the superellipse's first quarter, from the right side's middle to the bottom's: its
    points (mm), its facing angle (rad), and the fraction g by the facing-direction rule and by
    alternatives 1 and 2; and the own parameter at its pieces' ends.

    The quarter is one segment, so alternative 1's fraction is its own parameter t. Alternative 2
    counts the pieces in the shares of the loft's parameter, which are the rounded rectangle's
    lengths; each piece keeps its own parameter (the station's end slopes are 1), so the fraction
    is linear in t across each piece."""
    span = super_span()
    seg = span.b.section.segments[0]
    pieces = [p for p in span.b.pieces if p.segment is seg]
    lengths = [p.segment.length_m * (p.t1 - p.t0) for p in span.a.pieces[: len(pieces)]]
    shares = np.cumsum([0.0, *lengths]) / sum(lengths)
    ts, alt2 = [], []
    for k, p in enumerate(pieces):
        for u in np.linspace(0, 1, 120, endpoint=k == len(pieces) - 1):
            ts.append(p.t0 + (p.t1 - p.t0) * u)
            alt2.append(shares[k] + (shares[k + 1] - shares[k]) * u)
    pts = np.array([seg.point(t) for t in ts]) * 1000
    phis = np.array([math.atan2(-seg.normal(t)[1], seg.normal(t)[0]) for t in ts])
    rule = np.array([smoothstep(arc_parameter(f, math.pi / 2)) for f in phis])
    g1 = np.array([smoothstep(t) for t in ts])
    g2 = np.array([smoothstep(x) for x in alt2])
    return pts, phis, rule, np.vstack([g1, g2]), [p.t0 for p in pieces] + [pieces[-1].t1]


def super_shift() -> float:
    """The largest angle (rad) between where alternative 1 reaches a value on the superellipse's
    quarter and where the facing-direction rule reaches it."""
    span = super_span()
    seg = span.b.section.segments[0]
    return max(
        abs(math.atan2(-seg.normal(t)[1], seg.normal(t)[0]) - facing_angle(t))
        for t in np.linspace(0, 1, 401)
    )


def fig_side_spread(out: Path) -> Path:
    svg = _page(900, 700, "How a station's four side values are spread around its section")
    pts, phis, rule, alts, cuts = super_quarter()
    w, h = (x / 2 * 1000 for x in SPREAD_SUPER_M)
    rw, rh = (x / 2 * 1000 for x in SPREAD_RECT_M)
    rc = SPREAD_RECT_CORNER_M * 1000
    svg.notes((20, 26), ("A. One quarter of the superellipse (exponent 3,",
                         f"{2 * w:g} x {2 * h:g} mm), seen along the body"), "klbl",
              step=16)  # fmt: skip
    f = Frame(50, 80, 6.0)
    svg.path([f(rw, 0), f(rw, -(rh - rc))], "ghost")
    svg.path(f.all(arc_points((rw - rc, -(rh - rc)), rc, 0, -math.pi / 2, 30)), "ghost")
    svg.path([f(rw - rc, -rh), f(0, -rh)], "ghost")
    svg.text(f(rw + 1, -6), "rounded rectangle", "lbl")
    svg.text(f(rw + 1, -9.5), "beside it", "lbl")
    svg.path(f.all(pts), "ink")
    for x in (0.25, 0.5, 0.75):
        svg.dot(f(pts[int(np.argmin(np.abs(rule - x)))]), "dotk", 3.2)
        svg.ring(f(pts[int(np.argmin(np.abs(alts[0] - x)))]), "teal", 6.0)
    k = int(np.argmin(np.abs(rule - 0.5)))
    svg.callout(f(pts[k]), (150, 200), ("g = ½ by the facing", "direction"), "klbl")
    k = int(np.argmin(np.abs(alts[0] - 0.5)))
    svg.callout(f(pts[k]), (150, 290), ("g = ½ by alternatives", "1 and 2"), "plbl")
    svg.dot(f(0, 0), "dotk", 2.5)
    svg.text(f(1, 2), "center")
    svg.notes((20, 400), ("Black dots: where the facing-direction rule puts g = ¼, ½ and ¾.",
                          "Teal rings: where alternatives 1 and 2 put them. On this section",
                          "the two alternatives agree: the loft cuts the quarter at the",
                          "rectangle's length shares, in the quarter's own parameter."),
              step=16)  # fmt: skip

    svg.notes((470, 26), ("B. The fraction g of the way from the right side's values",
                          "to the bottom's, around the superellipse's quarter"), "klbl",
              step=16)  # fmt: skip
    b = Axes(svg, (510, 70, 360, 230), (0.0, 90.0), (0.0, 1.0))
    b.y_ticks((0, 0.25, 0.5, 0.75, 1), grid=True)
    b.x_ticks((0, 15, 30, 45, 60, 75, 90), fmt="{:g}°".format)
    svg.text(((b.left + b.right) / 2, b.bottom + 34), "facing angle, turned from the right side's middle",
             "lbl", "middle")  # fmt: skip
    degs = np.degrees(phis)
    b.series(degs, rule, "ink dash")
    b.series(degs, alts[0], "teal thick")
    shift = math.degrees(super_shift())
    svg.notes((470, 352), ("black dashes: by the facing direction (not buildable here)",),
              "klbl")  # fmt: skip
    svg.notes((470, 368), ("teal: alternatives 1 and 2, which agree here",), "plbl")
    svg.notes((470, 390), (f"The teal curve reaches each value up to {shift:.1f}° of facing",
                           "angle from where the black one does."), step=16)  # fmt: skip

    svg.notes((20, 470), ("C. A quarter of an 80 mm circle beside a 100 mm square with 10 mm corners,",
                          "where the two alternatives differ: alternative 2's g less alternative 1's"),
              "klbl", step=16)  # fmt: skip
    half_turn, corner_turn = circle_pieces()
    cphis = np.linspace(0, math.pi / 2, 400)
    diff = [spread(p, 2) - spread(p, 1) for p in cphis]
    top = math.ceil(max(abs(d) for d in diff) * 200) / 200
    c = Axes(svg, (70, 510, 460, 130), (0.0, 90.0), (-top, top))
    c.y_ticks((-top, 0, top), grid=True, fmt="{:+.3f}".format)
    c.x_ticks((0, 15, 30, 45, 60, 75, 90), fmt="{:g}°".format)
    svg.text(((c.left + c.right) / 2, c.bottom + 34), "angle around the circle from the right "
             "side's middle", "lbl", "middle")  # fmt: skip
    for edge in (half_turn, half_turn + corner_turn):
        c.line((math.degrees(edge), -top), (math.degrees(edge), top), "red dash thin")
    c.series((0.0, 90.0), (0.0, 0.0), "teal thick")
    c.series(np.degrees(cphis), diff, "purple")
    at = math.degrees(half_turn)
    svg.notes((560, 520), ("teal: alternative 1, the decided", "rule of OQ-DES-OML11 (zero",
                           "by definition)"), "plbl", step=16)  # fmt: skip
    svg.notes((560, 576), ("purple: alternative 2, in the", "loft's parameter"), "nclbl",
              step=16)  # fmt: skip
    svg.notes((560, 616), ("Red dashes: the piece matched to", f"the square's corner. At {at:.1f}°:",
                           f"g = {spread(half_turn, 1):.3f} by 1, {spread(half_turn, 2):.3f} by 2."),
              step=16)  # fmt: skip
    return svg.save(out, "side_spread.svg")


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
    svg = _page(900, 1035, "A partly set station's surface either side")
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

    # D: the weight r is taken through, by alternative, and its second derivative, which steps
    # where the change starts and ends unless it is zero there.
    svg.text((20, 745), "D. The weight g that r follows around the corner, and its second "
             "derivative", "klbl")  # fmt: skip
    weights = (
        ("teal thick", "quintic, alternative 4", lambda u: smoothstep(u),
         lambda u: 60 * u - 180 * u**2 + 120 * u**3),
        ("purple thick", "rational cubic, alternative 5", lambda u: u**3 / (u**3 + (1 - u) ** 3),
         _rational_cubic_second),
        ("red thick", "cubic, alternative 6", lambda u: 3 * u**2 - 2 * u**3, lambda u: 6 - 12 * u),
    )  # fmt: skip
    g = Axes(svg, (80, 770, 330, 170), (0.0, 1.0), (0.0, 1.0))
    g.frame()
    g.x_ticks((0, 0.5, 1))
    g.y_ticks((0, 0.5, 1), grid=True)
    for cls, _, fn, _ in weights:
        g.series(fs, [fn(u) for u in fs], cls)
    svg.text((g.x(0.5), g.bottom + 34), "λ: 0 at the set side, 1 at the blank side", "lbl", "middle")
    h = Axes(svg, (520, 770, 330, 170), (-0.2, 1.2), (-15.0, 15.0))
    h.frame()
    h.x_ticks((0, 0.5, 1))
    h.y_ticks((-12, -6, 0, 6, 12), grid=True)
    wide = np.linspace(-0.2, 1.2, 281)
    for cls, _, _, second in weights:
        h.series(wide, [second(u) if 0.0 <= u <= 1.0 else 0.0 for u in wide], cls)
    svg.text((h.x(0.5), h.bottom + 34), "g″(λ); outside 0 to 1, g is constant", "lbl", "middle")
    for i, (cls, name, _, _) in enumerate(weights):
        y = 1010  # one row of captions under the panel
        x = (80, 330, 640)[i]
        svg.line((x, y - 4), (x + 30, y - 4), cls)
        svg.text((x + 38, y), name, "lbl")
    return svg.save(out, "partly_set_spans.svg")


def _rational_cubic_second(u: float) -> float:
    """The second derivative of λ³ / (λ³ + (1 − λ)³), by the quotient rule."""
    n, n1, n2 = u**3, 3 * u**2, 6 * u
    d, d1, d2 = 1 - 3 * u + 3 * u**2, -3 + 6 * u, 6.0
    return (n2 * d - n * d2) / d**2 - 2 * d1 * (n1 * d - n * d1) / d**3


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


# ---------------------------------------------------------------- OML108
#: The keystoned rectangle that faces the square 50 mm on: 100 mm wide, 80 mm high, 10 mm
#: corners, its top 2 k of the width (OpenVSP's keystone k).
KEYSTONE, KEYSTONE_HEIGHT_M = 0.3, 0.08
#: Panel A's view of both stations, (y0, z0, y1, z1) in m: the keystoned rectangle is 140 mm wide at
#: its bottom.
MIDDLE_WINDOW_M = (-0.075, -0.052, 0.075, 0.054)
#: Where panel B names each station: the point (x, y, z) in m beside it.
MIDDLE_LABELS_M = {
    "square": (0.0, -0.02, -0.066),
    "keystoned rectangle": (bodies.SPACING_M, 0.03, -0.06),
}
#: Panel C's range of tracing speed, mm per unit of the span's parameter.
SPEED_RANGE_MM = (20.0, 60.0)


def keystone_body() -> od.Segment:
    """The 100 mm square, then the keystoned rectangle 50 mm on, both leaving along the axis."""
    keystoned = bodies.rounded_rectangle(SQUARE_M, KEYSTONE_HEIGHT_M, SQUARE_CORNER_M)
    return bodies.body(square(), keystoned + f"keystone = {KEYSTONE!r}\n")


def _second(c: np.ndarray, end: int) -> float:
    """The second derivative of the Bernstein polynomial `c` at its start (0) or end (1)."""
    k = len(c) - 1
    return float(
        k * (k - 1) * ((c[2] - 2 * c[1] + c[0]) if end == 0 else (c[-1] - 2 * c[-2] + c[-3]))
    )


def held_polynomial(
    slopes: tuple[float, float], seconds: tuple[float | None, float | None], least: int = 3
) -> np.ndarray:
    """The least-degree monotone polynomial r with r(0) = 0, r(1) = 1, the end slopes `slopes`,
    and, at each end where `seconds` gives one, that second derivative; the coefficients not so
    fixed rise evenly between those that are, as on a steep half side (oml.md section 3.3,
    item 4)."""
    a, b = slopes
    for k in range(max(least, 3 + sum(s is not None for s in seconds)), 64):
        c = np.zeros(k + 1)
        c[1], c[-2], c[-1] = a / k, 1 - b / k, 1.0
        lo, hi = 1, k - 1
        if seconds[0] is not None:
            c[2], lo = seconds[0] / (k * (k - 1)) + 2 * c[1] - c[0], 2
        if seconds[1] is not None:
            c[-3], hi = seconds[1] / (k * (k - 1)) + 2 * c[-2] - c[-1], k - 2
        c[lo : hi + 1] = np.linspace(c[lo], c[hi], hi - lo + 1)
        if np.all(np.diff(c) >= 0.0):
            return c
    raise ValueError(f"no monotone polynomial for slopes {slopes} and seconds {seconds}")


#: What panel C draws: the loft as built, and alternatives 1 to 4 of OQ-DES-OML108. Alternatives 5
#: and 6 draw as 4 on this body, whose two stations' half sides are all straight.
MIDDLE_VARIANTS = ("as built", "1", "2", "3", "4")


def _line(piece: loft.Piece) -> loft.sec.Line:
    """The straight segment a half side lies on. The OQ-DES-OML108 figures read a side's middle and
    direction, which only a straight segment has, so any other kind is a mistake in the caller."""
    if not isinstance(piece.segment, loft.sec.Line):
        raise TypeError(f"expected a straight half side, got {type(piece.segment).__name__}")
    return piece.segment


@dataclass(frozen=True)
class SideMiddle:
    """A straight side's middle at one station of a span: the two half sides' lengths (m), their
    end slopes, and their polynomials as built."""

    lengths: tuple[float, float]
    slopes: tuple[tuple[float, float], tuple[float, float]]
    built: tuple[np.ndarray, np.ndarray]

    @property
    def ratio(self) -> float:
        """rho: the second half's speed at the middle over the first's, in the patches' own
        parameters. Both stations of a span share it."""
        return self.lengths[1] * self.slopes[1][0] / (self.lengths[0] * self.slopes[0][1])

    def rates(self, polys: tuple[np.ndarray, np.ndarray]) -> tuple[float, float]:
        """g, the rate at which the outline's tracing speed changes per length along it, each
        side of the middle, in the second half's parameter."""
        return (self.ratio * _second(polys[0], 1) / self.slopes[0][1],
                _second(polys[1], 0) / self.slopes[1][0])  # fmt: skip

    def held(
        self, g: tuple[float, float] | None, corners_too: bool = False
    ) -> tuple[np.ndarray, np.ndarray]:
        """The two halves' polynomials with the rates `g` at the middle (zero second derivative
        there when None), and with zero second derivative at the corners too if asked."""
        g1, g2 = (0.0, 0.0) if g is None else g
        corner = 0.0 if corners_too else None
        least = (len(self.built[0]) - 1, len(self.built[1]) - 1)
        first = held_polynomial(
            self.slopes[0], (corner, g1 * self.slopes[0][1] / self.ratio), least[0]
        )
        second = held_polynomial(self.slopes[1], (g2 * self.slopes[1][0], corner), least[1])
        return first, second


def side_middles(d: od.Segment) -> tuple[SideMiddle, SideMiddle]:
    """The middle of the left side at the square and at the keystoned rectangle: the side the
    keystone tilts, so that the two stations' sides there are not parallel."""
    span = loft.layout(d, 0)
    n = len(span.a.pieces)
    out = []
    for ss in (span.a, span.b):
        pairs = [q for q in range(n)
                 if isinstance(ss.pieces[q].segment, loft.sec.Line)
                 and isinstance(ss.pieces[(q + 1) % n].segment, loft.sec.Line)]  # fmt: skip
        q = min(pairs, key=lambda q: float(_line(ss.pieces[q]).end[0]))
        h1, h2 = q, (q + 1) % n

        def slope(h: int, ss: loft.SpanStation = ss) -> tuple[float, float]:
            return ss.end_slopes[h] if ss.end_slopes else (1.0, 1.0)

        def length(h: int, ss: loft.SpanStation = ss) -> float:
            return _line(ss.pieces[h]).length_m * (ss.pieces[h].t1 - ss.pieces[h].t0)

        s1, s2 = slope(h1), slope(h2)
        out.append(SideMiddle(
            (length(h1), length(h2)), (s1, s2),
            (loft.reparameterization(*s1, ss.side_degree),
             loft.reparameterization(*s2, ss.side_degree))))  # fmt: skip
    return out[0], out[1]


def middle_polynomials(variant: str) -> tuple[tuple[np.ndarray, np.ndarray], ...]:
    """Each station's two half sides' polynomials under `variant`, at the square then the
    keystoned rectangle."""
    a, b = side_middles(keystone_body())
    if variant == "as built":
        return a.built, b.built
    if variant in ("1", "2"):
        return a.held(None, variant == "2"), b.held(None, variant == "2")
    ga, gb = a.rates(a.built), b.rates(b.built)
    if variant == "3":
        return a.held((sum(ga) / 2,) * 2), b.held((sum(gb) / 2,) * 2)
    # 4: both stations take the mean kink, each about its own halves' mean rate
    kink = ((ga[1] - ga[0]) + (gb[1] - gb[0])) / 2

    def mean_kink(m: SideMiddle, g: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
        return m.held((sum(g) / 2 - kink / 2, sum(g) / 2 + kink / 2))

    return mean_kink(a, ga), mean_kink(b, gb)


def kink(variant: str) -> tuple[float, float]:
    """How much the rate g jumps at the middle, at the square and at the keystoned rectangle."""
    out = []
    for m, polys in zip(side_middles(keystone_body()), middle_polynomials(variant), strict=True):
        g = m.rates(polys)
        out.append(g[1] - g[0])
    return out[0], out[1]


def tracing_speed(
    m: SideMiddle, polys: tuple[np.ndarray, np.ndarray], n: int = 60
) -> tuple[np.ndarray, np.ndarray]:
    """The speed (mm per unit of the second half's parameter) at which the station's outline is
    traced, against the fraction of the side's length from its first end."""
    total = sum(m.lengths)
    xs, vs = [], []
    for h, (poly, scale, offset) in enumerate(
        ((polys[0], m.ratio, 0.0), (polys[1], 1.0, m.lengths[0]))
    ):
        dp = (len(poly) - 1) * np.diff(poly)
        for u in np.linspace(0.0, 1.0, n):
            xs.append((offset + m.lengths[h] * float(loft.bernstein_eval(poly, u))) / total)
            vs.append(scale * m.lengths[h] * float(loft.bernstein_eval(dp, u)) * 1000)
    return np.array(xs), np.array(vs)


def across_curvature(
    patch: loft.Patch,
    s: float,
    f: float,
    side: int,
    facing: np.ndarray | None = None,
    e: float = 2e-4,
) -> tuple[float, np.ndarray]:
    """The surface's normal curvature (1/m) at right angles to the patch's edge f = 0 or 1, read
    from one side of it (`side` +1 reads forward from f, -1 backward), and the normal it is
    measured along, turned to agree with `facing` when given. One-sided differences, since the
    curvature is what may step at the edge."""

    def x(a: float, b: float) -> np.ndarray:
        return loft.patch_point(patch, s + a * e, f + side * b * e)

    xf = side * (-3 * x(0, 0) + 4 * x(0, 1) - x(0, 2)) / (2 * e)
    xs = (x(1, 0) - x(-1, 0)) / (2 * e)
    xff = (2 * x(0, 0) - 5 * x(0, 1) + 4 * x(0, 2) - x(0, 3)) / e**2
    xss = (x(1, 0) - 2 * x(0, 0) + x(-1, 0)) / e**2
    xsf = (
        side
        * ((-3 * x(1, 0) + 4 * x(1, 1) - x(1, 2)) - (-3 * x(-1, 0) + 4 * x(-1, 1) - x(-1, 2)))
        / (4 * e * e)
    )
    normal = np.cross(xs, xf)
    normal /= np.linalg.norm(normal)
    if facing is not None and normal @ facing < 0:
        normal = -normal
    across = np.cross(normal, xs)
    across /= np.linalg.norm(across)
    p, q = np.linalg.lstsq(np.column_stack([xs, xf]), across, rcond=None)[0]
    return float(
        p * p * (xss @ normal) + 2 * p * q * (xsf @ normal) + q * q * (xff @ normal)
    ), normal


def middle_step(per_span: int = 41) -> list[tuple[float, float]]:
    """The step in the surface's curvature across the left side's middle, along the span as
    built: (fraction of the span from the square, 1/mm)."""
    d = keystone_body()
    patches = loft.span_patches(d, 0)
    span = loft.layout(d, 0)
    n = len(patches)
    pairs = [q for q in range(n)
             if isinstance(span.a.pieces[q].segment, loft.sec.Line)
             and isinstance(span.a.pieces[(q + 1) % n].segment, loft.sec.Line)]  # fmt: skip
    q = min(pairs, key=lambda q: float(_line(span.a.pieces[q]).end[0]))
    out = []
    for s in np.linspace(0.0, 1.0, per_span):
        s_in = float(min(max(s, 3e-4), 1 - 3e-4))
        before, normal = across_curvature(patches[q], s_in, 1.0, -1)
        after, _ = across_curvature(patches[(q + 1) % n], s_in, 0.0, 1, normal)
        out.append((float(s), abs(after - before) * 1e-3))
    return out


#: The alternatives' names in the figure's panel C.
MIDDLE_NAMES = {
    "as built": ("As built",),
    "1": ("1. Zero at", "the middle"),
    "2": ("2. Zero at the", "middle and corners"),
    "3": ("3. No kink at", "either station"),
    "4": ("4. The same", "kink at both"),
}


def fig_side_middle_step(out: Path) -> Path:
    svg = _page(
        900, 1150, "The step in curvature at a straight side's middle, and each alternative"
    )
    d = keystone_body()
    svg.notes((20, 22), (
        f"The body: a {SQUARE_M * 1000:g} mm square with {SQUARE_CORNER_M * 1000:g} mm corners; "
        f"{bodies.SPACING_M * 1000:g} mm on, a rectangle {SQUARE_M * 1000:g} mm wide and "
        f"{KEYSTONE_HEIGHT_M * 1000:g} mm high, keystoned",
        f"to {2 * KEYSTONE:g} of its width at the top. Every side leaves both stations along the "
        "body (angle 0).",
    ), step=16)  # fmt: skip

    # A: the two outlines, looking along the body
    svg.text((20, 70), "A. The two stations, looking along the body", "klbl")
    patches = loft.span_patches(d, 0)
    span = loft.layout(d, 0)
    f = Frame.fitted(MIDDLE_WINDOW_M, 390, 30, 96)
    for s, cls in ((0.0, "ink thick"), (1.0, "teal thick")):
        for p in patches:
            svg.path([f(loft.patch_point(p, s, u)[1:]) for u in np.linspace(0, 1, 24)], cls)
    n = len(span.a.pieces)
    pairs = [q for q in range(n)
             if isinstance(span.a.pieces[q].segment, loft.sec.Line)
             and isinstance(span.a.pieces[(q + 1) % n].segment, loft.sec.Line)]  # fmt: skip

    def turned(q: int) -> bool:
        """Whether the side whose middle follows piece q has turned between the stations."""
        u = np.asarray(_line(span.a.pieces[q]).direction, dtype=float)
        w = np.asarray(_line(span.b.pieces[q]).direction, dtype=float)
        return abs(float(u[0] * w[1] - u[1] * w[0])) > 1e-9

    tilted = [q for q in pairs if turned(q)]
    for ss in (span.a, span.b):
        for q in pairs:
            svg.dot(f(np.asarray(_line(ss.pieces[q]).end, dtype=float)), "dotk", 3.5)
    for q in tilted:
        svg.ring(f(np.asarray(_line(span.a.pieces[q]).end, dtype=float)), "red", 9)
    u = np.asarray(_line(span.a.pieces[tilted[0]]).direction, dtype=float)
    w = np.asarray(_line(span.b.pieces[tilted[0]]).direction, dtype=float)
    turn = math.degrees(math.acos(min(1.0, abs(float(u @ w)))))
    left_mid = np.asarray(
        _line(span.a.pieces[min(tilted, key=lambda q: float(_line(span.a.pieces[q]).end[0]))]).end,
        dtype=float,
    )
    svg.notes((f(left_mid)[0] + 14, f(left_mid)[1] - 4), ("left side's middle:", f"the side turns {turn:.1f}°",
              "between the stations"), "gclbl", step=13)  # fmt: skip
    svg.text((40, 402), "black: the square    teal: the keystoned rectangle", "klbl")
    svg.notes((40, 420), (
        "Dots: each straight side's middle, where its two",
        "half sides meet. Red rings: the middles of the left",
        "and right sides, which the keystone tilts; the top",
        "and bottom sides stay parallel to the square's.",
    ), step=15)  # fmt: skip

    # B: the span, with the lines along which the curvature steps
    svg.text((470, 70), "B. The span, with the lines where its curvature steps (red)", "klbl")
    view = Oblique(640, 230, 2000, depth=0.45, angle_rad=math.radians(28))

    def v(p: np.ndarray) -> tuple[float, float]:
        return view(float(p[0]), float(p[1]), float(p[2]))

    for q, p in enumerate(patches):
        for s in (0.25, 0.5, 0.75):
            svg.path([v(loft.patch_point(p, s, u)) for u in np.linspace(0, 1, 9)], "ghost thin")
        line = [v(loft.patch_point(p, s, 1.0)) for s in np.linspace(0, 1, 20)]
        svg.path(line, "red thick" if q in tilted else "ink thin")
        for s in (0.0, 1.0):
            svg.path([v(loft.patch_point(p, s, u)) for u in np.linspace(0, 1, 12)], "ink")
    for name, at in MIDDLE_LABELS_M.items():
        svg.text(view(*at), name, "klbl", "middle" if name == "square" else "start")
    svg.notes((470, 420), (
        "The red lines run along the body from the middle of the",
        "left and right sides at one station to the same at the next.",
        "Across them the surface's direction is continuous, but its",
        "curvature around the body steps between the stations.",
    ), step=15)  # fmt: skip

    # C: the speed at which each station's outline is traced along its left side
    svg.text((20, 522), "C. How fast each station's outline is traced along its left side, by "
             "alternative (mm per unit of the span's parameter)", "klbl")  # fmt: skip
    middles = side_middles(d)
    lo, hi = SPEED_RANGE_MM
    for k, variant in enumerate(MIDDLE_VARIANTS):
        left = 70 + 168 * k
        c = Axes(svg, (left, 582, 130, 150), (0.0, 1.0), (lo, hi))
        if k == 0:
            c.y_ticks((20, 30, 40, 50, 60), grid=True)
        else:
            for t in (20, 30, 40, 50, 60):
                svg.line((c.left, c.y(t)), (c.right, c.y(t)), "rule")
        c.frame(left=False)
        c.x_ticks((0.0, 0.5, 1.0), "{:g}".format)
        c.line((0.5, lo), (0.5, hi), "ghost")
        for m, polys, cls in zip(
            middles, middle_polynomials(variant), ("ink", "teal"), strict=True
        ):
            xs, vs = tracing_speed(m, polys)
            c.series(xs, vs, cls)
        ka, kb = kink(variant)
        svg.notes((left - 4, 550), MIDDLE_NAMES[variant], "klbl", step=13)
        svg.text((left, 772), f"kink {round(ka, 2) + 0:.2f}", "klbl")
        svg.text((left, 786), f"kink {round(kb, 2) + 0:.2f}", "plbl")
    svg.notes((20, 812), (
        "Across: the fraction of the side's length from its lower end; the side's middle is at 0.5 "
        "(gray). Up: the speed, in mm",
        "per unit of the span's parameter, at which the station's outline is traced there. "
        "Black: the square; teal: the keystoned",
        "rectangle. The kink is how much the rate at which that speed changes per length along the "
        "side jumps at the middle,",
        "per unit of the span's parameter. The surface's curvature steps across the red lines "
        "unless the two stations' kinks are",
        "equal, and as built they are not. Alternatives 1 and 2 make every rate zero at the middle, "
        "3 removes each station's kink,",
        "and 4 gives both stations the mean of the two kinks as built. On this side 5 and 6 do what "
        "4 does.",
    ), step=15)  # fmt: skip

    # D: the step along the span, as built
    svg.text((20, 924), "D. The step in curvature across the left side's middle, along the span, "
             "as built", "klbl")  # fmt: skip
    pts = middle_step()
    top = max(pts, key=lambda p: p[1])
    dd = Axes(svg, (110, 960, 600, 120), (0.0, 1.0), (0.0, 2.5e-3))
    dd.y_ticks((0.0, 1e-3, 2e-3), lambda y: f"{y * 1000:g} × 10⁻³" if y else "0", grid=True)
    dd.frame(left=False)
    dd.x_ticks((0.0, 0.25, 0.5, 0.75, 1.0), lambda x: f"{x * bodies.SPACING_M * 1000:g} mm")
    dd.series([p[0] for p in pts], [p[1] for p in pts], "red thick")
    svg.text((dd.x(top[0]) + 8, dd.y(top[1]) - 6), f"largest {top[1] * 1000:.2f} × 10⁻³ mm⁻¹, "
             f"{top[0] * bodies.SPACING_M * 1000:.1f} mm from the square", "gclbl")  # fmt: skip
    svg.text((20, 948), "mm⁻¹", "lbl")
    svg.notes((20, 1116), (
        "Zero at each station, where the section is straight along the whole side. Under every "
        "alternative the step is below",
        "10⁻⁸ mm⁻¹ all along the span (measured; the evidence is in the question).",
    ), step=15)  # fmt: skip
    return svg.save(out, "side_middle_step.svg")


FIGURES = (
    fig_joint_crease,
    fig_crease_along_span,
    fig_side_spread,
    fig_partly_set_spans,
    fig_partly_set_export,
    fig_revolved_off_axis,
    fig_sharp_to_round,
    fig_side_middle_step,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
