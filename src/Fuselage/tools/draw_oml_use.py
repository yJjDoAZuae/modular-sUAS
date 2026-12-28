"""The figures of `doc/design/oml.md` section 7 and its Integration section: how the designer's
views show a section's curvature, and how the cowl's wall is eroded from the exact blank.

  * `curvature_comb.svg` (7.1) -- the curvature comb the rendered views draw, on a rounded
    rectangle with circular corners and on one with spiral corners, from `oml.sections` and the
    views' own comb rule (`freecad/oml_views.py`).
  * `wall_erosion.svg` (Integration) -- the wall eroded point by point: each point moved inward
    along the section's normal, and the two ways it goes wrong that a station is refused for, a
    blunt corner and a stretch curving tighter than the wall (a schematic, drawn far thicker).
  * `sharp_point_wall.svg` (OQ-DES-OML105) -- the wall at a sharp point: the miter at a convex
    point, the arc at a concave one, a rounded inner corner, and a side the miters use up.

    uv run python src/Fuselage/tools/draw_oml_use.py [--out DIR]

Writes `doc/design/img/oml_use/*.svg` by default.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.svg import Svg  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import sections as sc  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_use"

# ---------------------------------------------------------------- 7.1, the comb
#: The rendered views' comb rule (freecad/oml_views.py): the tightest curvature drawn gets a tooth
#: this fraction of the body's larger half size. The test reads the views' own value.
COMB_FRACTION = 0.35
#: Teeth around a whole section, spread by arc length, as the views draw them.
COMB_TEETH = 240
COMB_WIDTH_M, COMB_HEIGHT_M, COMB_RADIUS_M = 0.1, 0.08, 0.015
#: The spiral corner's transition length, as a multiple of its radius: the decided length, as in
#: section 3.6's figure.
COMB_TRANSITION_R = 1.132


def comb_sections() -> list[tuple[str, sc.Section]]:
    """The two sections the comb figure draws: circular corners, then spiral corners."""
    radius = dict.fromkeys(od.Corner, COMB_RADIUS_M)
    plain = od.RoundedRectangle(COMB_WIDTH_M, COMB_HEIGHT_M, radius, 0.0, 0.0, 0.5, True)
    spiral = od.SpiralRoundedRectangle(
        COMB_WIDTH_M,
        COMB_HEIGHT_M,
        radius,
        dict.fromkeys(od.Corner, COMB_TRANSITION_R * COMB_RADIUS_M),
    )
    return [
        ("circular corners", sc.rounded_rectangle(plain, "a")),
        ("spiral corners", sc.spiral_rounded_rectangle(spiral, "b")),
    ]


def comb(section: sc.Section, scale: float) -> list[tuple[np.ndarray, np.ndarray, float]]:
    """The comb's teeth: each a point of the section, its tip along the outward normal at the
    curvature there times `scale`, and the curvature (1/m)."""
    total = sum(g.length_m for g in section.segments)
    teeth = []
    for g in section.segments:
        count = max(2, round(COMB_TEETH * g.length_m / total) + 1)
        for f in np.linspace(0.0, 1.0, count):
            p, kappa = np.asarray(g.point(f)), float(g.curvature(f))
            teeth.append((p, p + np.asarray(g.normal(f)) * kappa * scale, kappa))
    return teeth


def comb_scale(sections: list[sc.Section]) -> float:
    """One scale for every view of a run, so that teeth compare across them (m²)."""
    kappa = max(
        float(g.curvature(f))
        for s in sections
        for g in s.segments
        for f in np.linspace(0.0, 1.0, 41)
    )
    return COMB_FRACTION * 0.5 * max(COMB_WIDTH_M, COMB_HEIGHT_M) / kappa


def fig_curvature_comb(out: Path) -> Path:
    W, H = 900, 400
    svg = Svg(
        W,
        H,
        "the curvature comb the rendered views draw, on a rounded rectangle with circular corners, "
        "where the teeth jump from nothing to full length at each joint, and with spiral corners, "
        "where they grow and shrink smoothly",
    )
    named = comb_sections()
    scale = comb_scale([s for _, s in named])
    k = 2300.0
    for j, (name, section) in enumerate(named):
        ox, oy = 225 + 450 * j, 190

        def to(q, ox=ox, oy=oy):
            return (ox + q[0] * k, oy - q[1] * k)

        teeth = comb(section, scale)
        for p, tip, _ in teeth:
            svg.line(to(p), to(tip), "joinm")
        svg.path([to(tip) for _, tip, _ in teeth], "green", close=True)
        pts = [g.point(f) for g in section.segments for f in np.linspace(0, 1, 30)]
        svg.path([to(q) for q in pts], "sec", close=True)
        svg.text((ox, 40), name, "klbl", "middle")
    svg.text(
        (90, 362),
        "Green: the comb. Each tooth stands on the outward normal, as long as the curvature there",
        "lbl",
    )
    svg.text(
        (90, 378),
        f"times one scale for both: the tightest curvature, 1/{COMB_RADIUS_M * 1000:g} mm, gets "
        f"{COMB_FRACTION:g} of the larger half size, 50 mm. "
        f"100 × 80 mm, {COMB_RADIUS_M * 1000:g} mm corners.",
        "lbl",
    )
    return svg.save(out, "curvature_comb.svg")


# ---------------------------------------------------------------- Integration, the wall
#: The wall thickness, 0.6 mm at U = 1 (cowl.md section 6.2).
WALL_M = 0.0006
#: How much thinner than the wall a blunt corner may leave it before the station is refused.
THINNING_LIMIT_M = 5e-6


def corner_thinning(turn_rad: float, wall_m: float = WALL_M) -> float:
    """How much nearer the far side than the wall a point moved in from one side of a blunt corner
    lies: eta (1 - cos a)."""
    return wall_m * (1.0 - math.cos(turn_rad))


def refusal_turn_rad(wall_m: float = WALL_M, limit_m: float = THINNING_LIMIT_M) -> float:
    """The turn between neighboring points at which the thinning reaches the limit."""
    return math.acos(1.0 - limit_m / wall_m)


def fig_wall_erosion(out: Path) -> Path:
    W, H = 900, 380
    svg = Svg(
        W,
        H,
        "the wall eroded point by point: points of the section moved inward along its normal; a "
        "blunt corner, where a point moved in from one side lies nearer the other; and a curve "
        "tighter than the wall, where the moved points fold back",
    )
    eta = 1.0  # the wall, in the schematic's own units
    # A: a smooth stretch: points moved inward by the wall.
    ox, oy, k = 40, 250, 52.0

    ta = Frame(ox, oy, k)

    s = np.linspace(0.0, 1.0, 13)
    curve = np.column_stack([4.6 * s, 2.2 * np.sin(np.pi * s * 0.9)])
    d = np.gradient(curve, axis=0)
    inward = np.column_stack([d[:, 1], -d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
    svg.path([ta(q) for q in curve], "sec")
    svg.path([ta(q) for q in curve + eta * inward], "teal")
    for p, n in zip(curve, inward, strict=True):
        svg.arrow(ta(p), ta(p + eta * n), "purple", head=3)
        svg.dot(ta(p), "dotk", 2.0)
    svg.text((ox, 40), "A: each point moved inward by the wall η", "klbl")
    svg.text((ox, 58), "along the section's normal in its plane", "lbl")
    # B: a blunt corner turning toward the inside by a.
    a = math.radians(40.0)
    ox, oy, k = 360, 270, 52.0

    tb = Frame(ox, oy, k)

    corner = np.array([2.6, 0.0])
    ahead = np.array([math.cos(a), math.sin(a)])
    far = corner + 3.0 * ahead
    inside = [tb(q) for q in ((-0.6, 0.0), corner, far, (far[0] - 4.0, far[1]), (-0.6, far[1]))]
    svg.add(
        '<path class="band" d="M ' + " L ".join(f"{x:.1f},{y:.1f}" for x, y in inside) + ' Z"/>'
    )
    svg.path([tb(q) for q in ((-0.6, 0.0), corner, far)], "sec")
    moved = corner + [0.0, eta]
    svg.arrow(tb(corner), tb(moved), "purple", head=4)
    n2 = np.array([-math.sin(a), math.cos(a)])
    foot = moved - n2 * float(np.dot(moved - corner, n2))
    svg.line(tb(moved), tb(foot), "red")
    svg.dot(tb(corner), "dotk", 2.5)
    svg.dot(tb(moved), "hteal", 3.0)
    svg.text((tb(moved)[0] - 8, tb(moved)[1] - 6), "moved η in from the first side", "nclbl", "end")
    svg.text((tb(foot)[0] + 10, tb(foot)[1] + 10), "only η cos a from the second", "gclbl")
    svg.text((tb(corner)[0] + 40, tb(corner)[1] + 4), "turn a", "lbl")
    svg.text((tb((-0.5, 0.0))[0], tb((-0.5, 0.0))[1] - 8), "inside (shaded)", "lbl")
    svg.text((ox - 20, 40), "B: a blunt corner turning by a", "klbl")
    svg.text((ox - 20, 58), "leaves the wall η(1 − cos a) thin", "lbl")
    # C: a convex stretch curving tighter than the wall.
    ox, oy, k = 790, 215, 95.0

    tc = Frame(ox, oy, k)

    r = 0.5 * eta
    ang = np.linspace(math.radians(20), math.radians(160), 9)
    arc = np.column_stack([r * np.cos(ang), r * np.sin(ang)])
    moved_c = arc - eta * np.column_stack([np.cos(ang), np.sin(ang)])
    svg.path([tc(q) for q in arc], "sec")
    for p, q in zip(arc, moved_c, strict=True):
        svg.arrow(tc(p), tc(q), "purple", head=3)
    svg.path([tc(q) for q in moved_c], "red")
    svg.dot(tc((0, 0)), "dotk", 2.0)
    svg.text((ox - 110, 40), "C: curving tighter than η", "klbl")
    svg.text((ox - 110, 58), "the moved points cross the", "lbl")
    svg.text((ox - 110, 74), "center and fold back (red)", "lbl")
    svg.text((W - 8, tc((r, r))[1] - 4), f"radius {r:g} η", "lbl", "end")
    limit_deg = math.degrees(refusal_turn_rad())
    svg.text(
        (40, H - 30),
        f"A station is refused if its moved points fold, leave the section, or turn between "
        f"neighbors by more than {limit_deg:.1f}°,",
        "lbl",
    )
    svg.text(
        (40, H - 14),
        f"which thins a {WALL_M * 1000:g} mm wall by {THINNING_LIMIT_M * 1000:g} mm. "
        "Schematic: the wall is drawn far thicker than the section's features.",
        "lbl",
    )
    return svg.save(out, "wall_erosion.svg")


# ---------------------------------------------------------------- OML105, the wall at a sharp point
#: The figure's convex point and concave point: the angle inside the section at each.
WALL_CONVEX_DEG = 70.0
WALL_CONCAVE_DEG = 250.0


def miter_depth(wall_m: float, inside_rad: float) -> float:
    """How far inside a convex point the two sides' eroded curves meet, along its bisector:
    eta / sin(phi / 2), for the angle phi inside the section there (straight sides)."""
    return wall_m / math.sin(inside_rad / 2)


def side_loss(wall_m: float, inside_rad: float) -> float:
    """How much of a straight side the miter at one of its convex ends takes: eta / tan(phi / 2)."""
    return wall_m / math.tan(inside_rad / 2)


def rounded_depth(wall_m: float, radius_m: float, inside_rad: float) -> float:
    """The wall along a convex point's bisector when the inner corner is rounded with radius r: the
    round's center is where the sides eroded by eta + r meet, (eta + r) / sin(phi / 2) inside, and
    the round lies r nearer the point."""
    return (wall_m + radius_m) / math.sin(inside_rad / 2) - radius_m


def fig_sharp_point_wall(out: Path) -> Path:
    W, H = 900, 720
    svg = Svg(
        W,
        H,
        "the wall at a sharp point: at a convex point the two sides' eroded curves meet at a miter; "
        "at a concave point the inner outline is an arc of radius eta about the point; a rounded "
        "inner corner; and a side the miters at its two ends use up",
    )
    eta = 1.0  # the wall, in the schematic's own units
    h = math.radians(WALL_CONVEX_DEG) / 2
    up = np.array([0.0, 1.0])
    # A convex point at the origin, the section above it: each side's direction away from the
    # point, and its inward normal.
    d1, d2 = np.array([-math.sin(h), math.cos(h)]), np.array([math.sin(h), math.cos(h)])
    n1, n2 = np.array([math.cos(h), math.sin(h)]), np.array([-math.cos(h), math.sin(h)])

    # A: the miter.
    fa = Frame(200, 310, 34.0)
    m = miter_depth(eta, 2 * h) * up
    svg.path([fa(5.0 * d1), fa((0, 0)), fa(5.0 * d2)], "sec")
    svg.path([fa(eta * n1 + 4.6 * d1), fa(m), fa(eta * n2 + 4.6 * d2)], "teal thick")
    svg.line(fa((0, 0)), fa(m), "ink dash")
    for d, n in ((d1, n1), (d2, n2)):
        svg.arrow(fa(3.0 * d), fa(3.0 * d + eta * n), "purple", head=3)
        svg.dot(fa(eta * n), "hred", 2.5)
    svg.dot(fa((0, 0)), "dotk", 3)
    svg.dot(fa(m), "hteal", 3.5)
    svg.text((fa(m)[0] + 14, fa(m)[1] + 16), "miter", "plbl")
    svg.text(
        (fa((0, 0))[0] + 10, fa((0, 0))[1] + 16), f"inside angle φ = {WALL_CONVEX_DEG:g}°", "lbl"
    )
    svg.text((40, 40), "A. A convex point: each side eroded on its own,", "klbl")
    svg.text((40, 58), "joined where the eroded curves meet, η / sin(φ/2) in.", "lbl")
    svg.text((40, 74), "Red: today's points moved η from each side's end, which", "lbl")
    svg.text((40, 90), "land outside the other side: the station is refused", "lbl")

    # B: a concave point, the notch below it; the section wraps round above.
    fb = Frame(660, 170, 42.0)
    g = (2 * math.pi - math.radians(WALL_CONCAVE_DEG)) / 2  # half the angle outside the section
    e1, e2 = np.array([-math.sin(g), -math.cos(g)]), np.array([math.sin(g), -math.cos(g)])
    m1, m2 = np.array([-math.cos(g), math.sin(g)]), np.array([math.cos(g), math.sin(g)])
    arc = [eta * np.array([math.cos(t), math.sin(t)]) for t in np.linspace(math.pi - g, g, 25)]
    svg.path([fb(4.4 * e1), fb((0, 0)), fb(4.4 * e2)], "sec")
    svg.path(
        [fb(eta * m1 + 4.0 * e1)] + [fb(q) for q in arc] + [fb(eta * m2 + 4.0 * e2)], "teal thick"
    )
    svg.line(fb((0, 0)), fb(arc[12]), "ink dash")
    svg.text((fb(arc[12])[0] + 8, fb(arc[12])[1] - 6), "radius η", "plbl")
    svg.dot(fb((0, 0)), "dotk", 3)
    svg.text((480, 40), f"B. A concave point (inside angle {WALL_CONCAVE_DEG:g}°): every", "klbl")
    svg.text((480, 58), "point within η of it is wall, so the inner outline is", "lbl")
    svg.text((480, 74), "an arc of radius η about it, tangent to both sides", "lbl")

    # C: the convex point with its inner corner rounded, r = eta.
    fc = Frame(200, 660, 34.0)
    r = eta
    center = miter_depth(eta + r, 2 * h) * up
    rnd = [center + r * np.array([math.cos(t), math.sin(t)])
           for t in np.linspace(math.pi + h, 2 * math.pi - h, 25)]  # fmt: skip
    svg.path([fc(5.0 * d1), fc((0, 0)), fc(5.0 * d2)], "sec")
    svg.path([fc(eta * n1 + 1.2 * d1), fc(m), fc(eta * n2 + 1.2 * d2)], "ghost")
    svg.path(
        [fc(eta * n1 + 4.6 * d1)] + [fc(q) for q in rnd] + [fc(eta * n2 + 4.6 * d2)], "teal thick"
    )
    svg.dot(fc(center), "dotk", 2.5)
    svg.line(fc(center), fc(rnd[12]), "ink thin")
    svg.line(fc((0, 0)), fc(rnd[12]), "ink dash")
    svg.text((fc(center)[0] + 120, fc(center)[1] + 4), "center: the sides", "lbl")
    svg.text((fc(center)[0] + 120, fc(center)[1] + 20), "eroded by η + r meet", "lbl")
    svg.text((40, 380), "C. The inner corner rounded with radius r (here r = η):", "klbl")
    svg.text((40, 398), "the wall at the point grows from η / sin(φ/2) to", "lbl")
    svg.text((40, 414), "(η + r) / sin(φ/2) − r. Gray: the miter of A", "lbl")

    # D: a short side between two convex points, each with 125 degrees inside.
    fd = Frame(560, 640, 34.0)
    span, lean = 2.4, math.radians(55.0)
    inside_d = math.pi - lean
    left, right = np.array([0.0, 0.0]), np.array([span, 0.0])
    p_l = left + 3.2 * np.array([-math.cos(lean), math.sin(lean)])
    p_r = right + 3.2 * np.array([math.cos(lean), math.sin(lean)])
    loss = side_loss(eta, inside_d)
    svg.path([fd(p_l), fd(left), fd(right), fd(p_r)], "sec")
    ml, mr = left + [loss, eta], right + [-loss, eta]
    out_l = np.array([-math.cos(lean), math.sin(lean)])
    out_r = np.array([math.cos(lean), math.sin(lean)])
    svg.path([fd(ml + 2.6 * out_l), fd(ml), fd(mr), fd(mr + 2.6 * out_r)], "teal thick")
    svg.line(fd(left + [0, -0.5]), fd(left + [loss, -0.5]), "red")
    svg.line(fd(right + [-loss, -0.5]), fd(right + [0, -0.5]), "red")
    svg.text((fd(right)[0] + 14, fd(right)[1] + 22), "η / tan(φ/2) taken at each end", "gclbl")
    svg.text((480, 380), "D. A short side between two convex points keeps", "klbl")
    svg.text((480, 398), "ℓ − η (cot φ₁/2 + cot φ₂/2) of its length inside;", "lbl")
    svg.text((480, 414), "at zero or less the wall uses it up", "lbl")
    svg.text(
        (40, H - 14),
        "Schematic: the wall η is drawn far thicker than the section's features. Black: the outline; "
        "teal: the inner outline.",
        "lbl",
    )
    return svg.save(out, "sharp_point_wall.svg")


FIGURES = (fig_curvature_comb, fig_wall_erosion, fig_sharp_point_wall)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 7 and its Integration section into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
