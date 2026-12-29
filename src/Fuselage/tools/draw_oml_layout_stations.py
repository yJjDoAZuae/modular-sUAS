"""The station and corner figures of `doc/design/oml.md`'s open questions on layout.

  * `rounded_span_stations.svg` (OQ-DES-OML88) -- a span between two rounded squares of
    different corner radius, where a corner leans out while the side middles do not, and two
    spacings for added stations.
  * `tip_span_stations.svg` (OQ-DES-OML89) -- six stations added to a span from a blunt and a
    pointed tip, by three rules.
  * `cap_direction.svg` (OQ-DES-OML90) -- a round cap leaving the end section in the body's
    direction, and how far its depth moves for each degree of error in that direction.
  * `quarter_points_corner.svg` (OQ-DES-OML91) -- where a rounded rectangle's quarter points fall
    when it is level and when it is turned.
  * `turned_station_planes.svg` (OQ-DES-OML92) -- planes square to one axis against planes that
    turn with a bent duct.
  * `spiral_t_layout.svg` (OQ-DES-OML97) -- one quarter of a spiral-cornered section unrolled,
    with the parameter laid out by length and as a rounded rectangle.
  * `tip_rate_jump.svg` (OQ-DES-OML98) -- the rate a tip's surface leaves at, jumping between
    its top and bottom halves at a side middle, and the part of the jump across the next side.
  * `narrow_corner_angle.svg` (OQ-DES-OML99) -- the angle between two nearly coincident corners'
    surfaces at their nearest points, against the corner radius.
  * `offset_past_radius.svg` (OQ-DES-OML103) -- a corner moved inward by less than, exactly, and
    more than its radius.

The quoted numbers are computed here from the stated geometry. Lengths are millimeters except in
the duct of OML92, which the document gives in meters.

    uv run python src/Fuselage/tools/draw_oml_layout_stations.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
from figures import figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points, rounded_rectangle  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_layout"

#: Text sizes (page units) for these figures, shown about 900 units wide.
LABEL_PX, TITLE_PX = 11, 12


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


def _closed(pts: np.ndarray) -> np.ndarray:
    return np.vstack([pts, pts[:1]])


# ---------------------------------------------------------------- OML88
#: The span: both ends 100 mm square, 50 mm apart, corner radius 40 mm then 10 mm; six added.
SPAN_HALF_MM, SPAN_LENGTH_MM, SPAN_RADII_MM, SPAN_ADDED = 50.0, 50.0, (40.0, 10.0), 6


def corner_reach_mm(radius: float, half: float = SPAN_HALF_MM) -> float:
    """How far out along the diagonal a rounded square's corner reaches."""
    return math.sqrt(2) * (half - radius * (1 - 1 / math.sqrt(2)))


def corner_lean_deg() -> float:
    """The corner's lean along the span, its radius taken to change evenly."""
    first, last = (corner_reach_mm(r) for r in SPAN_RADII_MM)
    return math.degrees(math.atan((last - first) / SPAN_LENGTH_MM))


def even_shares(n: int = SPAN_ADDED) -> list[float]:
    return [k / (n + 1) for k in range(1, n + 1)]


def middle_shares(n: int = SPAN_ADDED) -> list[float]:
    """Alternative 2: halfway between even and the cosine spacing that crowds the middle."""
    return [0.5 * (f + math.acos(1 - 2 * f) / math.pi) for f in even_shares(n)]


def fig_rounded_span_stations(out: Path) -> Path:
    svg = _page(900, 650, "Added stations on a span between rounded squares")
    first, last = SPAN_RADII_MM
    middle = (first + last) / 2
    svg.text((20, 26), "A. Looking along the body: the span's two ends and the added station "
             "halfway", "klbl")  # fmt: skip
    f = Frame(200, 185, 2.2)
    for r, cls in ((first, "ghost"), (last, "ink thick"), (middle, "purple dash")):
        svg.path(f.all(_closed(rounded_rectangle(SPAN_HALF_MM, SPAN_HALF_MM, r))), cls)
    for p in ((SPAN_HALF_MM, 0), (0, SPAN_HALF_MM), (-SPAN_HALF_MM, 0), (0, -SPAN_HALF_MM)):
        svg.dot(f(p), "hred", 4)
    k = 1 / math.sqrt(2)
    for r, cls in ((first, "dot"), (middle, "hpurple"), (last, "dotk")):
        svg.dot(f(corner_reach_mm(r) * k, corner_reach_mm(r) * k), cls, 3.2)
    svg.line(f(0, 0), f(corner_reach_mm(last) * k + 6, corner_reach_mm(last) * k + 6), "ghost")
    reach = ", ".join(f"{corner_reach_mm(r):.1f}" for r in (first, middle, last))
    for y, s, cls in (
        (70, f"gray: first end, corner radius {first:g} mm", "lbl"),
        (88, f"black: last end, corner radius {last:g} mm", "klbl"),
        (106, f"purple dashed: an added station, {middle:g} mm", "nclbl"),
        (124, f"both ends {2 * SPAN_HALF_MM:g} mm square, {SPAN_LENGTH_MM:g} mm apart", "lbl"),
        (150, "red: the side middles, where a rounded", "gclbl"),
        (166, "rectangle's controls are given; they stay", "gclbl"),
        (182, f"{SPAN_HALF_MM:g} mm from the axis all along the span", "gclbl"),
        (208, "small dots: where each corner crosses the", "klbl"),
        (224, f"diagonal: {reach} mm out", "klbl"),
    ):
        svg.text((335, y), s, cls)

    svg.text((20, 335), "B. Along the body: distance from the axis of a side middle and of a "
             "corner", "klbl")  # fmt: skip
    b = Axes(svg, (80, 400, 440, 200), (0.0, SPAN_LENGTH_MM), (45.0, 70.0))
    b.axes(range(0, 51, 10), range(45, 71, 5), "distance along the span, mm", "mm from the axis",
           grid=True)  # fmt: skip
    b.line((0, SPAN_HALF_MM), (SPAN_LENGTH_MM, SPAN_HALF_MM), "red thick")
    svg.text(b.at(2, SPAN_HALF_MM - 1.5), "side middle: 0° all along", "gclbl")
    b.line((0, corner_reach_mm(first)), (SPAN_LENGTH_MM, corner_reach_mm(last)), "ink thick")
    svg.text(b.at(25, 66.5), f"corner: leans out {corner_lean_deg():.1f}°", "klbl")
    at = b.at(SPAN_LENGTH_MM / 2, corner_reach_mm(middle))
    svg.dot(at, "hpurple", 4)
    svg.line((at[0] - 70, at[1]), (at[0] + 70, at[1]), "purple dash")
    svg.notes((at[0] + 74, at[1] + 18), ("four side values of 0° give the", "corner 0° at the added station:",
              f"{corner_lean_deg():.0f}° wrong"), "nclbl", step=14)  # fmt: skip
    svg.text((80, 352), "(the corner's radius taken to change evenly along the span)")

    svg.text((600, 335), f"C. Six added stations, {SPAN_LENGTH_MM:g} mm span", "klbl")
    x0, x1 = 620.0, 860.0
    for row, (name, shares, cls, text) in enumerate(
        (
            ("even (alternatives 1, 3)", even_shares(), "green", "xlbl"),
            ("toward the middle (alternative 2)", middle_shares(), "purple", "nclbl"),
        )
    ):
        y = 400 + 90 * row
        svg.line((x0, y), (x1, y), "axis")
        for e in (x0, x1):
            svg.line((e, y - 16), (e, y + 16), "ink thick")
        for s in shares:
            svg.line((x0 + (x1 - x0) * s, y - 10), (x0 + (x1 - x0) * s, y + 10), cls)
        svg.text((x0, y - 24), name, text)
        svg.notes((x0, y + 30), (", ".join(f"{SPAN_LENGTH_MM * s:.1f}" for s in shares) + " mm",),
                  text)  # fmt: skip
    return svg.save(out, "rounded_span_stations.svg")


# ---------------------------------------------------------------- OML89
#: The span from a tip: 50 mm long, six stations added.
TIP_SPAN_MM, TIP_ADDED = 50.0, 6


def blunt_radius(x: float) -> float:
    """A quarter circle of the span's radius: the blunt tip's outline."""
    return math.sqrt(max(0.0, TIP_SPAN_MM**2 - (TIP_SPAN_MM - x) ** 2))


def cone_radius(x: float) -> float:
    return x


def tip_stations(outline, rule: str) -> list[float]:  # noqa: ANN001
    """Six stations' distances from the tip: "even" along the body, "crowded" toward the tip
    (the square of even), or "outline" at equal steps along the outline."""
    shares = [j / (TIP_ADDED + 1) for j in range(1, TIP_ADDED + 1)]
    if rule == "even":
        return [TIP_SPAN_MM * f for f in shares]
    if rule == "crowded":
        return [TIP_SPAN_MM * f * f for f in shares]
    xs = np.linspace(0, TIP_SPAN_MM, 20000)
    ys = np.array([outline(x) for x in xs])
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
    return [float(np.interp(f * s[-1], s, xs)) for f in shares]


def fig_tip_span_stations(out: Path) -> Path:
    svg = _page(900, 570, "Stations added to a span from a tip")
    svg.text((20, 26), "Six stations added to a 50 mm span from a tip, seen from the side (upper "
             "half; the tip is at the left)", "klbl")  # fmt: skip
    rules = (
        ("even", "1. Even along the body", "green", "xlbl"),
        ("crowded", "2. Crowded toward the tip", "purple", "nclbl"),
        ("outline", "3 and 5. Equal steps along the outline", "teal", "plbl"),
    )
    scale = 3.0
    for row, (outline, title) in enumerate(
        (
            (blunt_radius, "A blunt tip: a quarter circle of 50 mm radius"),
            (cone_radius, "A pointed tip: a cone, 50 mm long and 50 mm in radius"),
        )
    ):
        top = 60 + 245 * row
        svg.text((20, top), title, "klbl")
        base = top + 30 + scale * TIP_SPAN_MM + 10
        for col, (rule, name, cls, text) in enumerate(rules):
            f = Frame(40 + 295 * col, base, scale)
            svg.text((f.ox, top + 22), name, text)
            svg.line(f(0, 0), f(TIP_SPAN_MM, 0), "ghost")
            xs = np.linspace(0, TIP_SPAN_MM, 200)
            svg.path(f.all([(x, outline(x)) for x in xs]), "ink thick")
            svg.line(f(TIP_SPAN_MM, 0), f(TIP_SPAN_MM, outline(TIP_SPAN_MM)), "ink thick")
            stations = tip_stations(outline, rule)
            for x in stations:
                svg.line(f(x, 0), f(x, outline(x)), cls)
            svg.text((f.ox, base + 16), ", ".join(f"{x:.1f}" for x in stations) + " mm", text)
    svg.text((20, 552), "Numbers: each station's distance from the tip. On the cone, equal steps "
             "along the outline are even steps along the body.")  # fmt: skip
    return svg.save(out, "tip_span_stations.svg")


# ---------------------------------------------------------------- OML90
#: The end section's height: the chord of the cap's arc.
CAP_CHORD_MM = 80.0


def cap_depth_mm(alpha_rad: float) -> float:
    """How far a round cap stands out from the end, leaving at `alpha_rad` from the line across
    the end: (c/2) tan(alpha/2)."""
    return CAP_CHORD_MM / 2 * math.tan(alpha_rad / 2)


def cap_depth_per_degree_mm(alpha_rad: float) -> float:
    """The depth's derivative with alpha, per degree: (c/4) / cos^2(alpha/2) times pi/180."""
    return CAP_CHORD_MM / 4 / math.cos(alpha_rad / 2) ** 2 * math.pi / 180


def cap_arc(alpha_rad: float) -> np.ndarray:
    """The cap's profile: the circular arc through the end's top and bottom leaving each at
    `alpha_rad` from the line across the end, its center on the axis."""
    r = CAP_CHORD_MM / (2 * math.sin(alpha_rad))
    return arc_points((-r * math.cos(alpha_rad), 0), r, -alpha_rad, alpha_rad, 80)


def fig_cap_direction(out: Path) -> Path:
    svg = _page(900, 580, "A round cap and the direction it leaves in")
    half = CAP_CHORD_MM / 2
    svg.text((20, 26), "A. A round cap seen from the side: a circular arc leaving the end in the "
             "body's direction", "klbl")  # fmt: skip
    for i, (deg, title) in enumerate(((90, "body leaves the end straight"),
                                      (70, "body leaves the end at −20°"))):  # fmt: skip
        f = Frame(130 + 410 * i, 200, 2.0)
        svg.text((f.ox - 100, 60), title, "klbl")
        tilt = math.radians(90 - deg)
        for side in (1, -1):
            svg.line(f(-50, side * (half + 50 * math.tan(tilt))), f(0, side * half), "ink thick")
            svg.arrow(f(0, side * half), (f(0, 0)[0] + 40 * math.cos(tilt),
                      f(0, side * half)[1] - side * 40 * math.sin(tilt)), "red", 8)  # fmt: skip
        svg.line(f(0, half + 5), f(0, -half - 5), "ghost")
        svg.path(f.all(cap_arc(math.radians(deg))), "purple thick")
        d = cap_depth_mm(math.radians(deg))
        svg.dimension(
            f(0, -half - 15), f(d, -half - 15), f"depth {d:.1f} mm", "ink", "klbl", gap=-14
        )
        svg.text((f(0, 0)[0] + 44, f(0, half)[1] - 6 + (16 if i else 0)), "t̂", "gclbl")
    svg.notes((20, 362), (f"The end section is {CAP_CHORD_MM:g} mm tall (c = {CAP_CHORD_MM:g} mm). "
              "Black: the last span. Red: the direction t̂ the cap starts in. Purple: the cap.",))  # fmt: skip

    svg.text((20, 400), "B. How far the cap's depth moves for each degree of error in t̂", "klbl")
    svg.text((20, 420), "depth = (c/2) tan(α/2), with α the angle between t̂ and the line across "
             "the end: 90° on a straight end")  # fmt: skip
    b = Axes(svg, (110, 460, 710, 70), (60.0, 90.0), (0.4, 0.75))
    b.axes((60, 70, 80, 90), (0.5, 0.6, 0.7), "α, degrees", "mm per degree", grid=True,
           y_fmt="{:.1f}".format)  # fmt: skip
    alphas = np.linspace(60, 90, 60)
    b.series(alphas, [cap_depth_per_degree_mm(math.radians(a)) for a in alphas], "ink thick")
    for deg in (70, 90):
        rate = cap_depth_per_degree_mm(math.radians(deg))
        svg.dot(b.at(deg, rate), "hred", 4)
        svg.text((b.x(deg) - 6, b.y(rate) - 8), f"{rate:.2f} mm per degree", "gclbl", "end")
    return svg.save(out, "cap_direction.svg")


# ---------------------------------------------------------------- OML91
#: The rectangle: half width, half height and corner radius (mm); the turn drawn (degrees).
QUARTER_A_MM, QUARTER_B_MM, QUARTER_R_MM, QUARTER_TURN_DEG = 50.0, 40.0, 10.0, 8.0


def _turn(p: tuple[float, float], g: float) -> tuple[float, float]:
    c, s = math.cos(g), math.sin(g)
    return c * p[0] - s * p[1], s * p[0] + c * p[1]


def highest_point(turn_rad: float) -> tuple[float, float]:
    """The highest point of the turned rectangle: the top of its upper right corner's circle."""
    a, b, r = QUARTER_A_MM, QUARTER_B_MM, QUARTER_R_MM
    cx, cy = _turn((a - r, b - r), turn_rad)
    return cx, cy + r


def fig_quarter_points_corner(out: Path) -> Path:
    svg = _page(900, 460, "Quarter points on a turned rounded rectangle")
    a, b, r = QUARTER_A_MM, QUARTER_B_MM, QUARTER_R_MM
    outline = _closed(rounded_rectangle(a, b, r, 30))
    joints = [(a, b - r), (a - r, b), (-(a - r), b), (-a, b - r), (-a, -(b - r)), (-(a - r), -b),
              (a - r, -b), (a, -(b - r))]  # fmt: skip
    middles = [(a, 0), (0, -b), (-a, 0), (0, b)]
    for i, (deg, title) in enumerate(((0.0, "A. Level: each quarter point lies between two joints"),
                                      (QUARTER_TURN_DEG, "B. Turned 8° (drawn large; 2° in the "
                                       "text)"))):  # fmt: skip
        f = Frame(230 + 440 * i, 230, 3.2)
        g = math.radians(deg)
        svg.text((f.ox - 210, 30), title, "klbl")
        svg.path(f.all([_turn(p, g) for p in outline]), "ink thick")
        for p in joints:
            x, y = f(_turn(p, g))
            svg.line((x - 5, y - 5), (x + 5, y + 5), "ink")
            svg.line((x - 5, y + 5), (x + 5, y - 5), "ink")
        if deg == 0:
            for k, (p, dx, dy) in enumerate(zip(middles, (12, 0, -12, 0), (4, 22, 4, -12),
                                                strict=True)):  # fmt: skip
                svg.dot(f(p), "hred", 4)
                anchor = "start" if dx > 0 else ("end" if dx < 0 else "middle")
                svg.text((f(p)[0] + dx, f(p)[1] + dy), f"t = {k}", "gclbl", anchor)
        else:
            hi = highest_point(g)
            lo = (-hi[0], -hi[1])
            svg.dot(f(hi), "hred", 4)
            svg.dot(f(lo), "hred", 4)
            for p in middles:
                svg.dot(f(_turn(p, g)), "ring green", 4)
            svg.text((f(hi)[0] + 20, f(hi)[1] - 14), "highest point: past the joint, on the "
                     "corner", "gclbl", "end")  # fmt: skip
            svg.text((f(lo)[0] - 8, f(lo)[1] + 22), "lowest point: likewise", "gclbl", "middle")
            top = f(_turn((0, b), g))
            svg.text((top[0], top[1] + 22), "side middle", "xlbl", "middle")
    svg.notes(
        (20, 420),
        ("Crosses: the joints where a straight side meets a corner, numbered the same on every "
         "station of the span. Red: the",
         "highest and lowest points, where the quarter points go now. Green circles: the middles "
         "of the sides, where alternative 2",
         "puts them; they always lie between the same two joints."),
        step=15,
    )  # fmt: skip
    return svg.save(out, "quarter_points_corner.svg")


# ---------------------------------------------------------------- OML92
#: The duct: centerline radius and width (m).
DUCT_BEND_R_M, DUCT_WIDTH_M = 1.0, 0.4


def fixed_plane_cut(angle_rad: float) -> tuple[float, float, bool]:
    """Where a plane square to the fixed axis, through the centerline at `angle_rad`, crosses the
    duct: its x, the outer wall's y there, and whether it misses the inner wall."""
    r, w = DUCT_BEND_R_M, DUCT_WIDTH_M
    x = r * math.sin(angle_rad)
    outer = r + w / 2
    return x, r - math.sqrt(outer * outer - x * x), x >= r - w / 2


def fig_turned_station_planes(out: Path) -> Path:
    svg = _page(900, 540, "Station planes along a bent duct")
    r, w = DUCT_BEND_R_M, DUCT_WIDTH_M

    def on(angle: float, radius: float = r) -> tuple[float, float]:
        return radius * math.sin(angle), r - radius * math.cos(angle)

    for i, title in enumerate(("A. Planes square to one fixed axis, at the middle of each span",
                               "B. Alternative 3: planes that turn with the span")):  # fmt: skip
        f = Frame(90 + 440 * i, 400, 280)
        svg.text((f.ox - 50, 30), title, "klbl")
        angles = np.linspace(0, math.pi / 2, 80)
        for radius in (r - w / 2, r + w / 2):
            svg.path(f.all([on(p, radius) for p in angles]), "ink thick")
        svg.path(f.all([on(p) for p in angles]), "ghost")
        for deg in (0, 30, 60, 90):
            p = math.radians(deg)
            svg.line(f(on(p, r - w / 2)), f(on(p, r + w / 2)), "teal thick")
        for deg in (15, 45, 75):
            p = math.radians(deg)
            if i == 0:
                x, y0, misses = fixed_plane_cut(p)
                inner = r - math.sqrt((r - w / 2) ** 2 - x * x) if not misses else r
                svg.line(f(x, y0), f(x, inner), "red thick")
            else:
                svg.line(f(on(p, r - w / 2)), f(on(p, r + w / 2)), "green thick")
        x, y0, _ = fixed_plane_cut(math.radians(75))
        notes = (
            ("the plane at 75° misses the inner wall", f"and runs {r - y0:.2f} m along the duct,",
             "through two of the designer's stations")
            if i == 0
            else ("each stands across the duct;", "neighbors meet only near the bend's center,",
                  f"{r:g} m from the centerline, outside the duct")
        )  # fmt: skip
        svg.notes(f(-0.25, 1.15), notes, "gclbl" if i == 0 else "xlbl", step=15)
        svg.text((f(0, 0)[0] - 8, f(0, 0)[1] + 4), "0°", "lbl", "end")
        svg.text((f(on(math.pi / 2, r + w / 2))[0] + 8, f(on(math.pi / 2))[1] + 4), "90°", "lbl")
    svg.notes((20, 505), (f"Seen from above: a duct {w:g} m wide bent through 90° on a centerline "
              f"(dashed) of {r:g} m radius. Teal bars: the designer's", "stations, every 30°."),
              step=15)  # fmt: skip
    return svg.save(out, "turned_station_planes.svg")


# ---------------------------------------------------------------- OML97
#: The quarter: 100 mm x 80 mm section, corner tangent length, arc length and transition
#: length (mm), and each piece's turn (rad).
SPIRAL_TANGENT_MM, SPIRAL_ARC_MM, SPIRAL_TRANSITION_MM = 24.13119, 15 * 0.42958439, 17.0
SPIRAL_TURN_TRANSITION_RAD, SPIRAL_TURN_ARC_RAD = 0.5706060, 0.4295844


def spiral_pieces() -> list[tuple[str, float]]:
    a, b = 40 - SPIRAL_TANGENT_MM, 50 - SPIRAL_TANGENT_MM
    return [("straight", a), ("transition", SPIRAL_TRANSITION_MM), ("arc", SPIRAL_ARC_MM),
            ("transition", SPIRAL_TRANSITION_MM), ("straight", b)]  # fmt: skip


def spiral_t_by_length(s: float) -> float:
    return s / sum(length for _, length in spiral_pieces())


def spiral_corner_shares() -> tuple[float, float]:
    """Where the corner starts and ends in t when laid out as a rounded rectangle: the straight
    sides keep OpenVSP's shares of a 100 x 80 rounded rectangle."""
    pieces = spiral_pieces()
    a, b = pieces[0][1], pieces[-1][1]
    ct = 40 / 90
    return ct * a / 40, 1 - (1 - ct) * b / 50


def spiral_t_as_rectangle(s: float) -> float:
    """t as a rounded rectangle lays it out: the sides by length, and the corner shared by its
    turn, which in a transition grows as the square of the distance into it."""
    pieces = spiral_pieces()
    a, b = pieces[0][1], pieces[-1][1]
    total = sum(length for _, length in pieces)
    start, end = spiral_corner_shares()
    if s <= a:
        return start * s / a
    if s >= total - b:
        return end + (1 - end) * (s - (total - b)) / b
    tt, ta, lt = SPIRAL_TURN_TRANSITION_RAD, SPIRAL_TURN_ARC_RAD, SPIRAL_TRANSITION_MM
    u = s - a
    if u <= lt:
        turned = tt * (u / lt) ** 2
    elif u <= lt + SPIRAL_ARC_MM:
        turned = tt + ta * (u - lt) / SPIRAL_ARC_MM
    else:
        v = (u - lt - SPIRAL_ARC_MM) / lt
        turned = tt + ta + tt * (1 - (1 - v) ** 2)
    return start + (end - start) * turned / (2 * tt + ta)


def _where(t_of, t: float) -> float:  # noqa: ANN001
    lo, hi = 0.0, sum(length for _, length in spiral_pieces())
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if t_of(mid) < t else (lo, mid)
    return lo


def spiral_apart_mm(t: float) -> float:
    """How far apart along the outline the two layouts put the same t."""
    return abs(_where(spiral_t_by_length, t) - _where(spiral_t_as_rectangle, t))


def spiral_largest_apart_mm() -> float:
    """The farthest apart the two layouts put the same t. It falls inside the corner, not at its
    ends, because the turn-shared layout lags where a transition turns slowly."""
    return max(spiral_apart_mm(t) for t in np.linspace(0, 1, 2001))


def fig_spiral_t_layout(out: Path) -> Path:
    svg = _page(900, 390, "The parameter on a spiral-cornered section")
    pieces = spiral_pieces()
    total = sum(length for _, length in pieces)
    start, end = spiral_corner_shares()
    svg.text((20, 26), "One quarter of a 100 mm × 80 mm spiral section, from the right side's "
             "middle (t = 0) to the bottom's (t = 1), unrolled", "klbl")  # fmt: skip
    x0, x1, yb = 60.0, 840.0, 150.0

    def px(s: float) -> float:
        return x0 + (x1 - x0) * s / total

    kinds = {
        "straight": ("box", "klbl"),
        "transition": ("fpurple", "nclbl"),
        "arc": ("boxr", "gclbl"),
    }
    s0 = 0.0
    for name, length in pieces:
        fill, text = kinds[name]
        svg.rect((px(s0), yb - 14), px(s0 + length) - px(s0), 28, fill)
        svg.text(((px(s0) + px(s0 + length)) / 2, yb + 4), name, text, "middle")
        svg.text(((px(s0) + px(s0 + length)) / 2, yb + 32), f"{length:.1f} mm", "lbl", "middle")
        s0 += length
    for k, (t_of, cls, text, name, y) in enumerate(
        (
            (spiral_t_by_length, "green", "xlbl", "1. by length", yb - 50),
            (spiral_t_as_rectangle, "purple", "nclbl", "2. as a rounded rectangle", yb + 80),
        )
    ):
        svg.text((x0, y - 30 if k == 0 else y + 44), name, text)
        for tv in np.arange(0, 1.0001, 0.1):
            if k == 1 and start < tv < end:
                continue
            x = px(_where(t_of, tv))
            svg.line((x, y - 8), (x, y + 8), cls)
            svg.text((x, y - 12 if k == 0 else y + 22), f"{tv:.1f}", text, "middle")
        if k == 1:
            for tv, s in ((start, pieces[0][1]), (end, total - pieces[-1][1])):
                svg.line((px(s), y - 12), (px(s), y + 12), f"{cls} thick")
                svg.text((px(s), y - 16), f"{tv:.3f}", text, "middle")
            svg.text(((px(pieces[0][1]) + px(total - pieces[-1][1])) / 2, y + 22),
                     "the corner shares the rest by its turn", text, "middle")  # fmt: skip
        svg.line((x0, y), (x1, y), cls)
    by_length = (spiral_t_by_length(pieces[0][1]), spiral_t_by_length(total - pieces[-1][1]))
    svg.notes(
        (20, 326),
        (f"Ticks: where t reaches 0.1, 0.2, … By length the corner runs from t = {by_length[0]:.3f}"
         f" to {by_length[1]:.3f};",
         f"as a rounded rectangle, from {start:.3f} to {end:.3f}. So a neighbor's point at a given t"
         " is joined to",
         f"places {spiral_apart_mm(start):.1f} and {spiral_apart_mm(end):.1f} mm apart at the "
         f"corner's ends, and up to {spiral_largest_apart_mm():.1f} mm apart inside it."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "spiral_t_layout.svg")


# ---------------------------------------------------------------- OML98
#: The tip: length scale (mm) and the angles it leaves at on the sides, top and bottom (deg). The
#: scale is the one the loft gives the pointed tip of OQ-DES-OML98's evidence, ahead of an 80 mm
#: square 60 mm on.
TIP_SCALE_MM, TIP_SIDE_DEG, TIP_TOP_DEG, TIP_BOTTOM_DEG = 72.111, 20.0, 30.0, 10.0
#: The next station's roll drawn (deg).
TIP_ROLL_DEG = 15.0


def tip_half_axes_mm() -> tuple[float, float, float]:
    """The tip's rate of leaving, per radian round it: across, up and down."""
    return tuple(TIP_SCALE_MM * math.sin(math.radians(d))
                 for d in (TIP_SIDE_DEG, TIP_TOP_DEG, TIP_BOTTOM_DEG))  # type: ignore[return-value]  # fmt: skip


def fig_tip_rate_jump(out: Path) -> Path:
    svg = _page(900, 480, "The rate a tip leaves at, jumping at a side middle")
    ay, at, ab = tip_half_axes_mm()
    jump = at - ab
    svg.text((20, 26), "A. Looking along the body at a tip: the part of D across it", "klbl")
    f = Frame(200, 250, 5.5)
    ps = np.linspace(0, math.pi / 2, 60)
    for side in (1, -1):
        svg.path(f.all(np.c_[side * ay * np.cos(ps), at * np.sin(ps)]), "ink thick")
        svg.path(f.all(np.c_[side * ay * np.cos(ps), -ab * np.sin(ps)]), "purple thick")
    svg.line(f(-ay - 6, 0), f(ay + 6, 0), "ghost")
    svg.line(f(0, -ab - 6), f(0, at + 6), "ghost")
    svg.dot(f(ay, 0), "hred", 5)
    svg.text(
        (f(0, at)[0] + 8, f(0, at)[1] - 6), f"top: ℓ sin {TIP_TOP_DEG:g}° = {at:.1f} mm", "klbl"
    )
    svg.text((f(0, -ab)[0] + 8, f(0, -ab)[1] + 18),
             f"bottom: ℓ sin {TIP_BOTTOM_DEG:g}° = {ab:.1f} mm", "nclbl")  # fmt: skip
    svg.notes((30, 360), (f"Red dot: the right side's middle, {ay:.1f} mm out. Both halves",
              f"arrive there going straight up, the top half at {at:.1f} and the",
              f"bottom half at {ab:.1f} mm per radian of the way around the tip."), "gclbl",
              step=16)  # fmt: skip

    svg.text((500, 26), "B. That jump beside the next station's side", "klbl")
    across = jump * math.sin(math.radians(TIP_ROLL_DEG))
    svg.notes((500, 50), (f"red: the jump, {at:.1f} − {ab:.1f} = {jump:.1f} mm per radian, up",),
              "gclbl")  # fmt: skip
    svg.notes((500, 66), ("black: the next station's side there",), "klbl")
    svg.notes((500, 82), ("purple: the jump's part across the side,", "which creases"), "nclbl",
              step=16)  # fmt: skip
    k = 4.0
    for i, (roll, title) in enumerate(((0.0, ("upright:", "all along the side")),
                                       (TIP_ROLL_DEG, (f"rolled {TIP_ROLL_DEG:g}°:",
                                        f"{across:.1f} mm across it")))):  # fmt: skip
        bx, by = 590 + 190 * i, 280
        r = math.radians(roll)
        svg.line((bx - 110 * math.sin(r), by + 110 * math.cos(r)),
                 (bx + 110 * math.sin(r), by - 110 * math.cos(r)), "ink thick")  # fmt: skip
        svg.arrow((bx, by), (bx, by - k * jump), "red", 9)
        if roll:
            a = jump * math.sin(r)
            svg.arrow((bx, by), (bx - k * a * math.cos(r), by - k * a * math.sin(r)), "purple", 9)
        svg.notes((bx, by + 134), title, "klbl", step=16, anchor="middle")
    svg.text((20, 462), f"The tip leaves at {TIP_SIDE_DEG:g}° on the right and left, "
             f"{TIP_TOP_DEG:g}° on the top and {TIP_BOTTOM_DEG:g}° on the bottom, with strength 1 "
             f"and length scale ℓ = {TIP_SCALE_MM:.1f} mm.")  # fmt: skip
    return svg.save(out, "tip_rate_jump.svg")


# ---------------------------------------------------------------- OML99
#: The two corners drawn: radius, and how far apart their top sides are (mm).
NARROW_R_MM, NARROW_D_MM = 0.01, 0.05


def facing_angle_deg(radius: float, apart: float = NARROW_D_MM) -> float:
    """The angle between the two surfaces' directions at their nearest points: arctan(d / r)."""
    return math.degrees(math.atan(apart / radius))


def fig_narrow_corner_angle(out: Path) -> Path:
    svg = _page(900, 490, "The angle between two nearly coincident corners")
    r, d = NARROW_R_MM, NARROW_D_MM
    svg.text((20, 26), "A. One corner of a cross-section, magnified 4000 times", "klbl")
    f = Frame(330, 120, 4000)

    def corner_path(drop: float) -> list[tuple[float, float]]:
        arc = arc_points((-r, -r - drop), r, math.pi / 2, 0, 30)
        return [f(-0.065, -drop), *f.all(arc), f(0, -0.066)]

    svg.path(corner_path(0), "ink thick")
    svg.path(corner_path(d), "purple dash")
    ang = math.atan2(d, r)
    p = (0.0, -r)
    q = (-r + r * math.cos(ang), -r - d + r * math.sin(ang))
    svg.line(f(p), f(q), "red dash thin")
    svg.dot(f(p), "dotk", 3.5)
    svg.dot(f(q), "hpurple", 3.5)
    svg.arrow(f(p), (f(p)[0] + 70, f(p)[1]), "ink", 9)
    svg.arrow(f(q), (f(q)[0] + 70 * math.cos(ang), f(q)[1] - 70 * math.sin(ang)), "purple", 9)
    svg.text((f(p)[0] + 12, f(p)[1] - 8), "P: faces straight out", "klbl")
    svg.text((f(q)[0] - 10, f(q)[1] + 26), f"Q: faces {math.degrees(ang):.1f}° up from P's "
             "direction", "nclbl", "end")  # fmt: skip
    svg.dimension(f(-0.06, 0), f(-0.06, -d), f"d = {d:g} mm apart", gap=-10)
    svg.text((f(-r, 0)[0] - 20, f(-r, 0)[1] - 8), f"r = {r:g} mm", "klbl")
    gap = math.hypot(r, d) - r
    svg.notes((30, 420), ("Black, solid: the FreeCAD solid's corner. Purple, dashed: OpenVSP's,",
              f"its top side {d:g} mm lower; the right sides lie on each other.",
              f"Q is the point of OpenVSP's surface nearest P, {gap:.3f} mm away.",
              "Arrows: the direction each surface faces at its point."), step=16)  # fmt: skip

    svg.text((560, 26), "B. The angle at the nearest points", "klbl")
    svg.notes((560, 44), ("against the corner's radius r, for sides", f"d = {d:g} mm apart: "
              "arctan(d / r)"), step=16)  # fmt: skip
    b = Axes(svg, (600, 90, 270, 290), (1e-3, 100.0), (0.0, 90.0), x_log=True)
    b.axes([10.0**e for e in range(-3, 3)], (0, 30, 60, 90), "corner radius r (mm), logarithmic",
           "degrees", x_fmt="{:g}".format)  # fmt: skip
    b.level(3, "red dash")
    svg.text(b.at(0.002, 6), "3°, the limit", "gclbl")
    radii = np.geomspace(1e-3, 100, 201)
    b.series(radii, [facing_angle_deg(x) for x in radii], "ink thick")
    for x in (0.01, 1, 12):
        a = facing_angle_deg(x)
        svg.dot(b.at(x, a), "hpurple", 4)
        label = f"{x:g} mm: {a:.2f}°" if a < 1 else f"{x:g} mm: {a:.1f}°"
        if x == 12:
            svg.text((b.x(x) + 6, b.y(a) - 16), label, "nclbl", "middle")
        else:
            svg.text((b.x(x) + 6, b.y(a) - (34 if x == 1 else 8)), label, "nclbl")
    return svg.save(out, "narrow_corner_angle.svg")


# ---------------------------------------------------------------- OML103
#: The corner's radius (mm), and the three distances it is moved inward.
OFFSET_RHO_MM, OFFSET_MOVES_MM = 0.5, (0.25, 0.5, 1.0)


def moved_corner(k: float, rho: float = OFFSET_RHO_MM) -> np.ndarray:
    """A corner (top side, quarter arc, right side) with every point moved inward along its
    normal by `k`: the arc becomes one of radius rho - k, traced backward when that is negative."""
    top = np.c_[np.linspace(-1.4, 0, 41), np.full(41, -k)]
    t = np.pi / 2 * (1 - np.arange(1, 60) / 60)
    arc = np.c_[(rho - k) * np.cos(t), -rho + (rho - k) * np.sin(t)]
    side = np.c_[np.full(41, rho - k), -rho - 1.2 * np.arange(41) / 40]
    return np.vstack([top, arc, side])


def fig_offset_past_radius(out: Path) -> Path:
    svg = _page(900, 400, "A corner moved inward past its radius")
    rho = OFFSET_RHO_MM
    notes = ("a smaller corner, radius 0.25 mm", "the corner shrinks to a point",
             "the outline runs backward: a fold")  # fmt: skip
    titles = ("less than", "equal to", "more than")
    for j, (k, note, rel) in enumerate(zip(OFFSET_MOVES_MM, notes, titles, strict=True)):
        f = Frame(170 + 300 * j, 90, 100)
        svg.text((f.ox - 140, 30), f"moved in {k:g} mm, {rel} the radius", "klbl")
        svg.path(f.all(moved_corner(0)), "ghost")
        folds = k > rho
        svg.path(f.all(moved_corner(k)), "red thick" if folds else "ink thick")
        svg.dot(f(0, -rho), "dotk", 3)
        svg.text((f.ox - 140, 296), note, "gclbl" if folds else "klbl")
        if folds:
            svg.text(f(-0.6, -0.72), "the arc, traced backward", "gclbl", "end")
    svg.notes(
        (20, 322),
        (f"Gray, dashed: a corner of radius {rho:g} mm. Black dot: its center of curvature.",
         "Each point is moved inward along its normal by the same distance. An arc of radius ρ",
         "moved in by k becomes an arc of radius ρ − k; past k = ρ that radius is negative and",
         "the arc is traced backward."),
        step=17,
    )  # fmt: skip
    return svg.save(out, "offset_past_radius.svg")


FIGURES = (
    fig_rounded_span_stations,
    fig_tip_span_stations,
    fig_cap_direction,
    fig_quarter_points_corner,
    fig_turned_station_planes,
    fig_spiral_t_layout,
    fig_tip_rate_jump,
    fig_narrow_corner_angle,
    fig_offset_past_radius,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
