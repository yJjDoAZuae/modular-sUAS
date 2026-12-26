"""The airfoil figures of `doc/design/oml.md`'s open questions on section types.

  * `six_a_mean_line.svg` (OQ-DES-OML81) -- the 6A-series mean line, and the four ways of
    joining its curved front to its straight back where the published values leave a step.
  * `table_airfoil.svg` (OQ-DES-OML82) -- OpenVSP's Clark Y table, and the two ways a
    definition file can hold such a table.
  * `table_thickness.svg` (OQ-DES-OML83) -- OpenVSP's rule for making a table airfoil thinner,
    on the Clark Y at half its thickness, and where the rule is applied.
  * `sixteen_series_ends.svg` (OQ-DES-OML84) -- a NACA 16-212, and its mean line's slope and
    curvature near the nose, published and held within 0.5 % of each end.
  * `four_digit_corner.svg` (OQ-DES-OML85) -- a NACA 2112, the corner its two mean-line
    parabolas leave on each surface, and how a fit takes the corner in.
  * `karman_trefftz_edge.svg` (OQ-DES-OML86) -- a Karman-Trefftz airfoil mapped from its circle,
    and its curvature growing without limit toward the trailing edge.

Every curve is computed here from the published definition; the Clark Y is OpenVSP's own table,
read from its install as the airfoil tests read it. Lengths are fractions of the chord.

    uv run python src/Fuselage/tools/draw_oml_layout_airfoils.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
import oml_export  # noqa: E402
from figures import figure_set  # noqa: E402
from figures.chart import Axes, power_label  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402
from oml import airfoil as af  # noqa: E402
from oml import airfoil_table as at  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_layout"

#: Text sizes (page units) for these figures, shown about 900 units wide.
LABEL_PX, TITLE_PX = 11, 12


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


def _broken(xs: np.ndarray, ys: np.ndarray, jump: float) -> np.ndarray:
    """`ys` with a NaN put between neighbors that differ by more than `jump`, so a plotted
    series breaks at a step instead of drawing a vertical line through it."""
    out = ys.astype(float).copy()
    out[1:][np.abs(np.diff(ys)) > jump] = np.nan
    return out


# ---------------------------------------------------------------- OML81: 6A mean line
#: The 6A-series mean line: the a = 0.8 line scaled by this, straight behind the change-over
#: with this slope (Abbott and von Doenhoff, for a lift coefficient of 1).
SIX_A_A, SIX_A_SCALE, SIX_A_SLOPE = 0.8, 0.97948, 0.24521
#: OpenVSP's own: straight from this x with this slope.
OPENVSP_SWITCH_X, OPENVSP_SLOPE = 0.82, 0.2377


def _log_term(u: float) -> float:
    return 0.5 * u * u * math.log(abs(u)) - 0.25 * u * u if u != 0 else 0.0


def six_a_front(x: float) -> float:
    """The curved front: the a = 0.8 mean line for a lift coefficient of 1, times the scale."""
    a = SIX_A_A
    g = -1 / (1 - a) * (a * a * (0.5 * math.log(a) - 0.25) + 0.25)
    h = (1 - a) * (0.5 * math.log(1 - a) - 0.25) + g
    y = ((_log_term(a - x) - _log_term(1 - x)) / (1 - a) - x * math.log(x) + g - h * x) / (
        2 * math.pi * (a + 1)
    )
    return SIX_A_SCALE * y


def six_a_front_slope(x: float) -> float:
    a = SIX_A_A
    g = -1 / (1 - a) * (a * a * (0.5 * math.log(a) - 0.25) + 0.25)
    h = (1 - a) * (0.5 * math.log(1 - a) - 0.25) + g
    d = ((1 - x) * math.log(1 - x) - (a - x) * math.log(abs(a - x))) / (1 - a) - math.log(x) - 1
    return SIX_A_SCALE * (d - h) / (2 * math.pi * (a + 1))


def _halve(f: Callable[[float], float], lo: float, hi: float) -> float:
    """The root of `f` between `lo` (where it is positive) and `hi`, by halving."""
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


def six_a_changeover() -> tuple[float, float]:
    """Where the front's slope reaches the straight part's, and the step the published values
    leave there (straight part less front)."""
    xs = _halve(lambda x: six_a_front_slope(x) + SIX_A_SLOPE, 0.81, 0.95)
    return xs, SIX_A_SLOPE * (1 - xs) - six_a_front(xs)


def six_a_tangent() -> tuple[float, float]:
    """Alternative 2: the line from the trailing edge touching the front; where, and its slope."""
    xt = _halve(lambda x: six_a_front(x) + six_a_front_slope(x) * (1 - x), 0.81, 0.87441)
    return xt, -six_a_front_slope(xt)


def fig_six_a_mean_line(out: Path) -> Path:
    svg = _page(900, 690, "The 6A-series mean line")
    xs, step = six_a_changeover()
    xt, st = six_a_tangent()
    svg.text((20, 26), "A. The 6A-series mean line at a lift coefficient of 1", "klbl")
    a = Axes(svg, (70, 70, 790, 140), (0.0, 1.0), (0.0, 0.08))
    a.axes((0, 0.2, 0.4, 0.6, 0.8, 1.0), (0, 0.04, 0.08), "x, distance behind the nose over the chord",
           "height over the chord", grid=True)  # fmt: skip
    front = np.linspace(0.002, xs, 300)
    a.series(front, [six_a_front(x) for x in front], "ink thick")
    back = np.linspace(xs, 1, 30)
    a.series(back, SIX_A_SLOPE * (1 - back), "red thick")
    svg.text(a.at(0.3, 0.072), f"the a = 0.8 line × {SIX_A_SCALE}, to x = {xs:.4f}", "klbl")
    svg.text(a.at(0.99, 0.045), f"straight, slope −{SIX_A_SLOPE}", "gclbl", "end")

    svg.text(
        (20, 300), "B. Near the change-over: each line less the published straight line,", "klbl"
    )
    svg.text((20, 316), "in units of 10⁻⁴ of the chord", "klbl")
    b = Axes(svg, (70, 360, 790, 240), (0.81, 1.0), (-18.0, 2.0))
    b.axes((0.85, 0.9, 0.95, 1.0), range(-18, 3, 4), "x", "difference (10⁻⁴)", grid=True)
    x = np.linspace(0.81, 0.9999, 800)
    f = np.array([six_a_front(v) for v in x])
    straight = SIX_A_SLOPE * (1 - x)
    lines = (
        (np.where(x < xs, f, straight), "ink thick"),
        (np.where(x < xt, f, st * (1 - x)), "green"),
        (np.where(x < xs, f + step * x / xs, straight), "purple dash"),
        (np.where(x < OPENVSP_SWITCH_X, f, OPENVSP_SLOPE * (1 - x)), "teal"),
    )
    for ys, cls in lines:
        d = (ys - straight) * 1e4
        b.series(x, _broken(x, d, 1.0), cls)
    b.line((xs, -step * 1e4), (xs, 0), "ghost")
    svg.notes(b.at(xs + 0.003, -3.2), (f"1. published: a step of {step * 1e4:.1f}", f"at x = {xs:.4f}"),
              "klbl", step=14)  # fmt: skip
    for i, (s, cls) in enumerate(
        (
            (f"2. tangent from the trailing edge, touching at {xt:.4f}", "xlbl"),
            ("3. front part raised (dashed): meets the straight part", "nclbl"),
            (f"4. OpenVSP's: straight from {OPENVSP_SWITCH_X}, a kink there", "plbl"),
        )
    ):
        svg.text((b.x(0.9), b.y(-9.0) + 16 * i), s, cls)
    svg.notes(
        (20, 664),
        ("Alternative 1 bridges the step with the section's own curve through the published "
         "points,", "so its shape there depends on the points taken."),
        step=15,
    )  # fmt: skip
    return svg.save(out, "six_a_mean_line.svg")


# ---------------------------------------------------------------- OML82, OML83: tables
#: The table airfoil drawn, as OpenVSP ships it.
CLARK_Y = "clarky_Lednicer.dat"


def clark_y() -> at.Table:
    """OpenVSP's Clark Y table, read from its install the way the airfoil tests read it."""
    _vsp, root = oml_export.import_vsp()
    path = root.parent / "airfoil" / CLARK_Y
    return at.read(path.read_text(encoding="latin-1"), CLARK_Y)


def _code_box(svg: Svg, corner: tuple[float, float], title: str, lines: tuple[str, ...], cls: str,
              title_cls: str) -> None:  # fmt: skip
    svg.rect(corner, 410, 120, cls)
    svg.text((corner[0] + 10, corner[1] - 8), title, title_cls)
    # SVG collapses leading spaces; a no-break space keeps the code's indentation.
    kept = [line.replace(" ", "\u00a0") for line in lines]
    svg.notes((corner[0] + 12, corner[1] + 20), kept, "klbl", step=16)


def fig_table_airfoil(out: Path) -> Path:
    lower, upper = clark_y()
    svg = _page(900, 450, "A table airfoil in the definition")
    svg.text((20, 26), f"A. The Clark Y as OpenVSP 3.50.5 ships it, {len(upper)} points on each "
             "surface", "klbl")  # fmt: skip
    f = Frame(60, 150, 780)
    svg.path(f.all(upper), "ink")
    svg.path(f.all(lower), "ink")
    for p in upper:
        svg.dot(f(p), "dotk", 2.2)
    for p in lower:
        svg.marker(f(p), "square", "hred", 1.8)
    svg.text(f(0.5, 0.105), "upper surface (dots)", "klbl", "middle")
    svg.text(f(0.5, -0.055), "lower surface (squares)", "gclbl", "middle")
    svg.text((20, 218), "The points crowd toward the nose, where the curvature is largest. "
             "Coordinates are fractions of the chord.")  # fmt: skip
    svg.text((20, 250), "B. The same section held two ways in the definition file", "klbl")
    _code_box(
        svg, (20, 280), "1. The definition holds the points",
        ("[segment.station.section]", 'type = "table_airfoil"', 'name = "CLARK Y AIRFOIL"',
         "upper = [[0.0, 0.0], [0.0005, 0.002339],", "         ... 61 points ...]",
         "lower = [[0.0, 0.0], ... 61 points ...]"),
        "box", "xlbl",
    )  # fmt: skip
    _code_box(
        svg, (470, 280), "2. The definition names a file",
        ("[segment.station.section]", 'type = "table_airfoil"', f'file = "{CLARK_Y}"', "",
         f"# {CLARK_Y} must sit beside", "# the definition, and must not change"),
        "box", "nclbl",
    )  # fmt: skip
    svg.notes((20, 436), ("Illustrative layouts only: the key names are not decided, and "
                          "alternative 3 allows either in each section.",))  # fmt: skip
    return svg.save(out, "table_airfoil.svg")


def _at_length(surface: np.ndarray, share: float) -> np.ndarray:
    """The point a share of the way along a surface's straight segments."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(surface, axis=0), axis=1))]
    s = share * d[-1]
    return np.array([np.interp(s, d, surface[:, 0]), np.interp(s, d, surface[:, 1])])


def thinned(table: at.Table, ratio: float, share: float) -> tuple[np.ndarray, ...]:
    """OpenVSP's rule at one share of each surface's length: the upper and lower points, their
    middle, and each moved toward the middle by `ratio` along the chord as well as across it."""
    lower, upper = table
    u, lo = _at_length(upper, share), _at_length(lower, share)
    m = (u + lo) / 2
    return u, lo, m, m + ratio * (u - m), m + ratio * (lo - m)


#: The thickness ratio drawn, and the shares of each surface's length marked.
THIN_RATIO, THIN_SHARES = 0.5, (0.1, 0.25, 0.5, 0.75)


def fig_table_thickness(out: Path) -> Path:
    table = clark_y()
    svg = _page(900, 480, "Making a table airfoil thinner")
    svg.text((20, 26), "A. OpenVSP's rule on the Clark Y made half as thick: points at equal "
             "fractions of each surface's length", "klbl")  # fmt: skip
    f = Frame(60, 175, 780)
    shares = np.linspace(0, 1, 400)
    rows = np.array([np.concatenate(thinned(table, THIN_RATIO, s)) for s in shares])
    up, lo, mid, up2, lo2 = (rows[:, 2 * i : 2 * i + 2] for i in range(5))
    svg.path(f.all(up), "ghost")
    svg.path(f.all(lo), "ghost")
    svg.path(f.all(up2), "ink thick")
    svg.path(f.all(lo2), "red thick")
    svg.path(f.all(mid), "green thin")
    for s in THIN_SHARES:
        u, low, m, u2, l2 = thinned(table, THIN_RATIO, s)
        svg.line(f(u), f(low), "purple thin")
        for p in (u, low):
            svg.dot(f(p), "dot", 3)
        svg.dot(f(m), "hgreen", 3.5)
        svg.dot(f(u2), "dotk", 3.5)
        svg.marker(f(l2), "square", "hred", 3)
        svg.text((f(u)[0], f(u)[1] - 10), f"s = {s:g}", "nclbl", "middle")
    svg.notes(f(0.62, 0.115), ("table (gray dashes)", "moved upper surface"), step=14)
    svg.text(f(0.62, -0.045), "moved lower surface", "gclbl")
    svg.text(f(0.30, -0.048), "middle line (green)", "xlbl")
    svg.notes(
        (20, 250),
        ("Purple: each pair of points at one fraction s of their surfaces' lengths. Each point "
         "moves toward",
         f"their middle (green dot) by the ratio of the thicknesses, {THIN_RATIO}, along the chord "
         "as well as",
         "across it. Drawn through the table's straight segments."),
        step=15,
    )  # fmt: skip
    svg.text((20, 316), "B. Where the rule is applied, in alternatives 2 and 3", "klbl")
    for y, label, steps, cls, text in (
        (350, "Alternative 2", ("table's points", "the section's curve", "OpenVSP's rule"), "box",
         "nclbl"),
        (400, "Alternative 3", ("table's points", "OpenVSP's rule", "the section's curve"), "box",
         "xlbl"),
    ):  # fmt: skip
        svg.text((20, y + 4), label, text)
        x = 160.0
        for i, name in enumerate(steps):
            w = 7 * len(name) + 24
            svg.block((x, y - 14), w, 26, name, cls=cls)
            if i < len(steps) - 1:
                svg.arrow((x + w + 2, y), (x + w + 26, y), "ink", 6)
            x += w + 30
    svg.notes(
        (20, 444),
        ("Alternative 3 applies the rule to the points for the spline, the smoothed curve and the "
         "CST fit, so",
         "each is then built as chosen; for OpenVSP's own curve it applies the rule to the curve, "
         "as alternative 2 does."),
        step=15,
    )  # fmt: skip
    return svg.save(out, "table_thickness.svg")


# ---------------------------------------------------------------- OML84: 16-series ends
#: The section drawn: NACA 16-212.
SIXTEEN_LIFT, SIXTEEN_THICKNESS = 0.2, 0.12
#: Alternative 1 holds the mean line by a quartic within this share of each end.
SIXTEEN_HELD = 0.005


def sixteen_mean_line(x: np.ndarray | float, lift: float = SIXTEEN_LIFT) -> np.ndarray:
    """The a = 1 mean line, carrying the same load along the whole chord, and its first three
    derivatives: y = -k ((1 - x) ln(1 - x) + x ln x), k = c_l / (4 pi)."""
    x = np.asarray(x, float)
    k = lift / (4 * math.pi)
    return np.array(
        [
            -k * ((1 - x) * np.log(1 - x) + x * np.log(x)),
            k * np.log((1 - x) / x),
            -k / (x * (1 - x)),
            -k * (1 / (1 - x) ** 2 - 1 / x**2),
        ]
    )


def sixteen_quartic(held: float = SIXTEEN_HELD) -> np.polynomial.Polynomial:
    """Alternative 1: the quartic through the nose matching the line's height and first three
    derivatives at x = `held`."""
    h = held
    a = np.array(
        [[h, h**2, h**3, h**4], [1, 2 * h, 3 * h**2, 4 * h**3], [0, 2, 6 * h, 12 * h**2],
         [0, 0, 6, 24 * h]]
    )  # fmt: skip
    return np.polynomial.Polynomial([0, *np.linalg.solve(a, sixteen_mean_line(h))])


def sixteen_half_thickness(x: np.ndarray) -> np.ndarray:
    """Half the 16-series' thickness over the chord: the modified 4-digit form with its maximum
    at half the chord and a nose index of 4."""
    (a0, a1, a2, a3), (d0, d1, d2, d3) = af.modified_coefficients(
        af.SIXTEEN_POSITION, af.SIXTEEN_INDEX, True
    )
    scale = SIXTEEN_THICKNESS / af.REFERENCE_THICKNESS
    b = 1 - x
    ahead = a0 * np.sqrt(x) + a1 * x + a2 * x**2 + a3 * x**3
    behind = d0 + d1 * b + d2 * b**2 + d3 * b**3
    return scale * np.where(x < af.SIXTEEN_POSITION, ahead, behind)


def _curvature(slope: np.ndarray, second: np.ndarray) -> np.ndarray:
    return np.abs(second) / (1 + slope**2) ** 1.5


def fig_sixteen_series_ends(out: Path) -> Path:
    svg = _page(900, 705, "The 16-series mean line at its ends")
    svg.text((20, 26), f"A. A NACA 16-212 at true scale: 12 % thick, mean line (red) for a lift "
             f"coefficient of {SIXTEEN_LIFT}", "klbl")  # fmt: skip
    f = Frame(60, 120, 790)
    xs = 0.5 * (1 - np.cos(np.linspace(1e-4, math.pi - 1e-4, 400)))
    y, y1, *_ = sixteen_mean_line(xs)
    t, th = sixteen_half_thickness(xs), np.arctan(y1)
    for side in (1, -1):
        svg.path(f.all(np.c_[xs - side * t * np.sin(th), y + side * t * np.cos(th)]), "ink")
    svg.path(f.all(np.c_[xs, y]), "red")
    svg.line(f(0, 0), f(1, 0), "ghost")
    top = float(sixteen_mean_line(0.5)[0])
    svg.text((f(0.5, top)[0], f(0.5, top)[1] - 6), f"highest {top:.4f} at mid-chord", "gclbl",
             "middle")  # fmt: skip
    svg.text((60, 190), "nose, x = 0", "lbl")
    svg.text((850, 190), "trailing edge, x = 1", "lbl", "end")

    q = sixteen_quartic()
    q1, q2 = q.deriv(), q.deriv(2)
    xl = np.logspace(-6, math.log10(0.5), 300)
    xq = np.logspace(-6, math.log10(SIXTEEN_HELD), 100)
    _, l1, l2, _ = sixteen_mean_line(xl)
    decades = [10.0**e for e in range(-6, 0)]
    svg.text((20, 246), "B. The mean line's slope, as an angle, near the nose", "klbl")
    b = Axes(svg, (70, 280, 350, 320), (1e-6, 0.5), (0.0, 14.0), x_log=True)
    b.axes(decades, range(0, 15, 2), "x, distance behind the nose over the chord", "degrees",
           grid=True, x_fmt=power_label)  # fmt: skip
    b.series(xl, np.degrees(np.arctan(l1)), "red thick")
    b.series(xq, np.degrees(np.arctan(q1(xq))), "green thick dash")
    b.x_grid([SIXTEEN_HELD], "ghost")
    svg.text((b.x(SIXTEEN_HELD) + 4, b.top + 12), f"x = {SIXTEEN_HELD}", "lbl")
    at_tip = math.degrees(math.atan(float(sixteen_mean_line(1e-6)[1])))
    svg.notes(b.at(2e-6, 13.2), (f"published: {at_tip:.1f}° at 10⁻⁶,", "and no limit at the nose"),
              "gclbl", step=14)  # fmt: skip
    nose = math.degrees(math.atan(q1(0.0)))
    svg.notes(b.at(2e-6, 6.0), ("alternative 1 (dashed):", f"{nose:.2f}° at the nose"), "xlbl",
              step=14)  # fmt: skip

    svg.text((470, 246), "C. The mean line's curvature, per chord", "klbl")
    c = Axes(svg, (510, 280, 350, 320), (1e-6, 0.5), (1.0, 1e5), x_log=True, y_log=True)
    c.axes(decades, [10.0**e for e in range(0, 6)], "x, distance behind the nose over the chord",
           "per chord", grid=True, x_fmt=power_label, y_fmt=power_label)  # fmt: skip
    kap = _curvature(l1, l2)
    c.series(xl, np.where(kap >= 1, kap, np.nan), "red thick")
    qk = _curvature(q1(xq), q2(xq))
    c.series(xq, qk, "green thick dash")
    c.x_grid([SIXTEEN_HELD], "ghost")
    svg.text(c.at(2.2e-6, 10**4.55), "published: grows as 1/x", "gclbl")
    svg.text(c.at(2.2e-6, 10**0.85), f"alternative 1: at most {qk.max():.1f}", "xlbl")
    svg.notes(
        (20, 690),
        ("The trailing edge is the mirror image: the line is symmetric about mid-chord. "
         "Alternative 1 holds the line within 0.5 % of each end.",),
    )  # fmt: skip
    return svg.save(out, "sixteen_series_ends.svg")


# ---------------------------------------------------------------- OML85: 4-digit corner
#: The section drawn: NACA 2112.
CAMBER, CAMBER_AT, THICKNESS_2112 = 0.02, 0.1, 0.12


def four_digit_mean(x: float) -> tuple[float, float]:
    """The 4-digit mean line's height and slope: two parabolas meeting at the highest point."""
    m, p = CAMBER, CAMBER_AT
    if x < p:
        return m / p**2 * (2 * p * x - x * x), m / p**2 * (2 * p - 2 * x)
    return m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x), m / (1 - p) ** 2 * (2 * p - 2 * x)


def four_digit_half(x: float) -> float:
    """Half the published 4-digit thickness over the chord."""
    terms = (math.sqrt(x), x, x**2, x**3, x**4)
    return (
        THICKNESS_2112
        / af.REFERENCE_THICKNESS
        * sum(c * v for c, v in zip(af.FOUR_DIGIT, terms, strict=True))
    )


def four_digit_surface(x: float, side: int) -> tuple[float, float]:
    """A point of the upper (`side` 1) or lower (-1) surface: thickness laid square to the line."""
    y, slope = four_digit_mean(x)
    th, t = math.atan(slope), four_digit_half(x)
    return x - side * t * math.sin(th), y + side * t * math.cos(th)


def _direction_deg(x: float, side: int, e: float = 2e-6) -> float:
    a, b = four_digit_surface(x, side), four_digit_surface(x + e, side)
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def _circle_curvature(xs: tuple[float, float, float], side: int) -> float:
    """The signed curvature of the circle through three surface points, per chord."""
    a, b, c = (np.array(four_digit_surface(x, side)) for x in xs)
    cross = (b - a)[0] * (c - a)[1] - (b - a)[1] * (c - a)[0]
    lengths = np.linalg.norm(b - a) * np.linalg.norm(c - b) * np.linalg.norm(a - c)
    return float(2 * cross / lengths)


def corner(side: int) -> tuple[float, float]:
    """The corner a surface turns at the parabolas' joint (degrees), and the jump in its
    curvature across it (per chord): the turn and the J of the fit's estimate."""
    p, e, d = CAMBER_AT, 1e-6, 2e-5
    before = math.degrees(
        math.atan2(
            *reversed(
                np.subtract(four_digit_surface(p - e, side), four_digit_surface(p - e - d, side))
            )
        )
    )
    after = math.degrees(math.atan2(*reversed(np.subtract(
        four_digit_surface(p + e + d, side), four_digit_surface(p + e, side)))))  # fmt: skip
    jump = _circle_curvature((p + 1e-3, p + 2e-3, p + 3e-3), side) - _circle_curvature(
        (p - 3e-3, p - 2e-3, p - 1e-3), side
    )
    return abs(after - before), abs(jump)


def fig_four_digit_corner(out: Path) -> Path:
    svg = _page(900, 720, "The corner at the 4-digit mean line's joint")
    p = CAMBER_AT
    svg.text((20, 26), "A. A NACA 2112 at true scale: camber 2 %, highest at 10 % of the chord, "
             "12 % thick", "klbl")  # fmt: skip
    f = Frame(60, 115, 790)
    xs = 0.5 * (1 - np.cos(np.linspace(1e-5, math.pi, 400)))
    for side in (1, -1):
        svg.path(f.all([four_digit_surface(x, side) for x in xs]), "ink")
    svg.path(f.all([(x, four_digit_mean(x)[0]) for x in np.linspace(0, p, 60)]), "red")
    svg.path(f.all([(x, four_digit_mean(x)[0]) for x in np.linspace(p, 1, 200)]), "purple")
    for side in (1, -1):
        svg.dot(f(four_digit_surface(p, side)), "ring ink", 4)
    svg.notes(f(0.04, -0.085), ("front parabola (red) and back parabola (purple) of the mean line "
                                f"meet at x = {p};", "the circles mark the corners on the two "
                                "surfaces"), step=15)  # fmt: skip

    svg.text((20, 246), f"B. Each surface's direction near x = {p}", "klbl")
    b = Axes(svg, (70, 290, 350, 330), (0.08, 0.12), (-14.0, 16.0))
    b.axes((0.08, 0.09, 0.10, 0.11, 0.12), range(-14, 17, 4),
           "x, distance behind the nose over the chord", "degrees", grid=True)  # fmt: skip
    for side, cls, text in ((1, "ink thick", "klbl"), (-1, "green thick", "xlbl")):
        for lo, hi in ((0.08, p - 1e-5), (p + 1e-5, 0.12)):
            xx = np.linspace(lo, hi, 80)
            b.series(xx, [_direction_deg(x, side) for x in xx], cls)
        b.line((p, _direction_deg(p - 1e-5, side)), (p, _direction_deg(p + 1e-5, side)), "ghost")
        turn, _ = corner(side)
        name = "upper" if side == 1 else "lower"
        svg.text(b.at(0.104, 5.0 * side), f"{name}: turns {turn:.2f}° at once", text, "middle")

    svg.text((470, 246), "C. Taking the corner in with no rise of curvature", "klbl")
    phi_deg, jump = corner(-1)
    phi = math.radians(phi_deg)
    run = phi / jump
    lo, hi = -1.6 * run, 0.9 * run
    c = Axes(svg, (500, 300, 360, 260), (lo, hi), (0.0, (phi + jump * hi) / 0.95))
    c.frame()
    area = [c.at(-run, 0)] + [c.at(s, jump * (s + run)) for s in np.linspace(-run, 0, 20)]
    svg.polygon([*area, c.at(0, 0)], "fpurple")
    svg.line(c.at(lo, 0), c.at(0, 0), "ink thick")
    svg.line(c.at(0, phi), c.at(hi, phi + jump * hi), "ink thick")
    svg.line(c.at(0, 0), c.at(0, phi), "ghost")
    svg.line(c.at(-run, 0), c.at(hi, phi + jump * hi), "purple dash")
    svg.text((c.x(0) + 6, c.y(phi * 0.45)), "φ, the corner", "klbl")
    svg.text((c.x(-run), c.bottom + 16), "φ/J before it", "nclbl", "middle")
    svg.text((c.x(0), c.bottom + 16), "corner", "klbl", "middle")
    svg.notes((c.left + 4, c.top + 4), ("angle turned, beyond the", "first side's own curvature"),
              step=14)  # fmt: skip
    svg.text((c.right, c.y(phi + jump * hi) + 40), "slope J", "klbl", "end")
    svg.notes(
        (500, c.bottom + 50),
        ("black: the formula; purple dashed: the fit, turning as the",
         "second side does from φ/J before the corner. Shaded: the",
         "fit's angle less the formula's; its area, φ²/2J, is how far",
         f"the fit pulls away. 2112, lower: φ = {phi_deg:.2f}°, J = {jump:.2f}",
         "per chord."),
        step=15,
    )  # fmt: skip
    return svg.save(out, "four_digit_corner.svg")


# ---------------------------------------------------------------- OML86: Karman-Trefftz
#: The airfoil drawn: the circle's center (-epsilon, kappa) and the trailing-edge angle (deg).
KT_EPSILON, KT_KAPPA, KT_EDGE_DEG = 0.1, 0.1, 10.0


class KarmanTrefftz:
    """The Karman-Trefftz map of a circle through 1 onto an airfoil with a trailing-edge angle,
    and the image's derivatives along the circle, for its curvature."""

    def __init__(self, epsilon: float, kappa: float, edge_deg: float) -> None:
        self.n = 2 - math.radians(edge_deg) / math.pi
        self.c = complex(-epsilon, kappa)
        self.radius = abs(1 - self.c)
        self.a0 = float(np.angle(1 - self.c))
        th = np.linspace(1e-6, 2 * math.pi - 1e-6, 400001)
        w, _, _ = self.parts(th)
        k = int(np.argmin(w.real))
        self.nose, self.nose_angle = w[k], float(th[k])
        self.chord = self.n - self.nose.real

    def parts(self, th: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The image w and its first two derivatives along the circle's angle `th`, measured from
        the point 1."""
        e = np.exp(1j * (self.a0 + th))
        z, z1, z2 = self.c + self.radius * e, 1j * self.radius * e, -self.radius * e
        n = self.n
        a, b = (z + 1) ** n, (z - 1) ** n
        w = n * (a + b) / (a - b)
        g = 4 * n * n * a * b / ((z * z - 1) * (a - b) ** 2)
        lg = (
            n / (z + 1)
            + n / (z - 1)
            - 2 * z / (z * z - 1)
            - 2 * n * (a / (z + 1) - b / (z - 1)) / (a - b)
        )
        return w, g * z1, g * lg * z1**2 + g * z2

    def curvature(self, th: np.ndarray) -> np.ndarray:
        """Signed curvature of the image, per chord."""
        _, d1, d2 = self.parts(th)
        return np.imag(np.conj(d1) * d2) / np.abs(d1) ** 3 * self.chord

    def angle_at(self, distance: float, side: int) -> float:
        """The circle angle whose image is `distance` (over the chord) from the trailing edge, on
        the upper (`side` 1) or lower (-1) surface."""
        lo, hi = 1e-14, 1.0
        for _ in range(120):
            mid = math.sqrt(lo * hi)
            r = abs(self.parts(np.array([side * mid]))[0][0] - self.n) / self.chord
            lo, hi = (mid, hi) if r < distance else (lo, mid)
        return side * lo

    def passes_nose(self) -> float:
        """The distance from the trailing edge (over the chord) inside which the upper surface is
        more sharply curved than the nose, found by halving its logarithm."""
        nose = abs(self.curvature(np.array([self.nose_angle]))[0])
        lo, hi = 1e-9, 1e-2
        for _ in range(60):
            mid = math.sqrt(lo * hi)
            k = abs(self.curvature(np.array([self.angle_at(mid, 1)]))[0])
            lo, hi = (mid, hi) if k > nose else (lo, mid)
        return lo


def karman_trefftz() -> KarmanTrefftz:
    return KarmanTrefftz(KT_EPSILON, KT_KAPPA, KT_EDGE_DEG)


def fig_karman_trefftz_edge(out: Path) -> Path:
    kt = karman_trefftz()
    svg = _page(900, 660, "The Karman-Trefftz trailing edge")
    svg.text((20, 26), "A. The circle it is mapped from", "klbl")
    f = Frame(170, 165, 85)
    svg.line(f(-1.6, 0), f(1.6, 0), "ghost")
    svg.line(f(0, -1.2), f(0, 1.3), "ghost")
    svg.path(f.all(arc_points((kt.c.real, kt.c.imag), kt.radius, 0, 2 * math.pi, 300)), "ink")
    svg.dot(f(kt.c.real, kt.c.imag), "dotk", 3)
    svg.dot(f(1, 0), "hred", 4.5)
    svg.dot(f(-1, 0), "dot", 3)
    svg.text((f(kt.c.real, 0)[0], f(0, kt.c.imag)[1] - 12),
             f"center ({kt.c.real:g}, {kt.c.imag:g})", "klbl", "middle")  # fmt: skip
    svg.text((f(1, 0)[0] + 6, f(1, 0)[1] + 16), "1: becomes the trailing edge", "gclbl")
    svg.text((f(-1, 0)[0] + 6, f(-1, 0)[1] + 16), "−1", "lbl")

    svg.text((400, 26), f"B. Its image: the airfoil, edge angle τ = {KT_EDGE_DEG:g}°", "klbl")
    w, _, _ = kt.parts(np.linspace(1e-9, 2 * math.pi - 1e-9, 2000))
    g = Frame(430, 150, 430 / kt.chord, kt.nose.real, 0)
    svg.path(g.all(np.c_[w.real, w.imag]), "ink")
    svg.dot(g(kt.n, 0), "hred", 4.5)
    svg.text((g(kt.n, 0)[0] - 4, g(kt.n, 0)[1] + 22), "trailing edge", "gclbl", "end")
    svg.notes((430, 220), ("w = n [(ζ + 1)ⁿ + (ζ − 1)ⁿ] / [(ζ + 1)ⁿ − (ζ − 1)ⁿ],",
              f"n = 2 − τ/π = {kt.n:.3f}"), "klbl", step=16)  # fmt: skip

    svg.text((20, 300), "C. Each surface's curvature, per chord, against the distance from the "
             "trailing edge over the chord", "klbl")  # fmt: skip
    c = Axes(svg, (90, 330, 730, 250), (1e-9, 1e-2), (0.1, 1e4), x_log=True, y_log=True)
    svg.rect((c.x(1e-9), c.top), c.x(1e-3) - c.x(1e-9), c.height, "fgreen")
    c.axes([10.0**e for e in range(-9, -1)], [10.0**e for e in range(-1, 5)],
           "distance from the trailing edge over the chord; black the upper surface, purple the "
           "lower", "per chord", grid=True, x_fmt=power_label, y_fmt=power_label)  # fmt: skip
    ds = np.logspace(-9, -2, 60)
    for side, cls in ((1, "ink thick"), (-1, "purple thick")):
        ks = [abs(kt.curvature(np.array([kt.angle_at(d, side)]))[0]) for d in ds]
        c.series(ds, ks, cls)
    nose = abs(kt.curvature(np.array([kt.nose_angle]))[0])
    c.level(nose, "red dash")
    svg.text((c.right, c.y(nose) - 6), f"the nose's curvature, {nose:.0f}", "gclbl", "end")
    passes = kt.passes_nose()
    c.line((passes, 0.1), (passes, nose), "ghost")
    mantissa, exponent = f"{passes:.0e}".split("e")
    svg.text((c.x(passes) + 4, c.bottom - 8), f"{mantissa} × {power_label(10.0 ** int(exponent))}")
    svg.text(c.at(2e-9, 10**3.6), "alternative 1 excepts the last 0.1 % (shaded) from the limits "
             "on curvature", "xlbl")  # fmt: skip
    power = 1 / kt.n - 1
    svg.notes(c.at(2e-9, 10**0.2), (f"grows as (distance)^(1/n − 1) = (distance)^{power:.3f}:",
              f"about {10 ** -power:.2f} times for each tenfold step closer"), "klbl", step=15)  # fmt: skip
    return svg.save(out, "karman_trefftz_edge.svg")


FIGURES = (
    fig_six_a_mean_line,
    fig_table_airfoil,
    fig_table_thickness,
    fig_sixteen_series_ends,
    fig_four_digit_corner,
    fig_karman_trefftz_edge,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
