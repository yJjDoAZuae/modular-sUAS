"""The figures of approximated sections in `doc/design/oml.md`: of OQ-DES-OML58, why a curvature
tolerance cannot be relative to the local curvature everywhere, nor met at a step; and of
OQ-DES-OML85, what can be done with a corner.

  * `curvature.svg` -- left, the NACA 2412's upper-surface curvature near its point of maximum
    camber, x = 0.4 of the chord, where the formula's curvature steps, beside a C2 cubic B-spline
    fitted to the surface with 24 poles, which smooths the step, as intended; right, a superellipse's curvature along
    its quarter from the axis, for exponents 2.5 and 4, zero at the axis.
  * `superellipse_axis.svg` -- a superellipse with the exponent that shapes each of its axis
    points; the top of the section for six exponents, red where it needs a cap; and the curvature
    beside the axis for exponents 1.5 and 2.2, the formula's and the cap's, both from
    `oml.superellipse`, so the figure shows the caps as built.
  * `kind_change.svg` -- curvature beside the top for exponents at and just above 2; the top at
    an exponent of 1 and just above it; and, from above, the two ways of joining the surfaces
    where a Cobra's exponent leaves 2 (OQ-DES-OML101).
  * `corner.svg` -- the curvature of a NACA 1112's lower surface either side of its corner at
    maximum camber: the formula's, a surface that takes the corner in with an even rise, and one
    that rounds it with a rise of its own, from `doc/data/oml85_corner_curvature.csv`.

All quantities are dimensionless: lengths are fractions of the chord, or of the semi-axis for the
superellipse, and curvature is per chord or per semi-axis. The fit is the one recorded in
`doc/data/oml58_approximated_fit.csv`: clamped, end points fixed, least squares, uniform knots in s
with x = s^2.

    uv run python src/Fuselage/tools/draw_oml_approximated.py [--out DIR]

Writes `doc/design/img/oml_approximated/` by default.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import data, figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.svg import Svg  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import superellipse as se  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_approximated"
#: The shared stylesheet's 10 and 11 px text is too small to read in this figure.
#: Text sizes (page units): these figures are shown narrower than the page, so their text is
#: drawn larger than the house default.
LABEL_PX, TITLE_PX = 14, 15

THICKNESS, CAMBER, CAMBER_AT = 0.12, 0.02, 0.4  # the NACA 2412
THICKNESS_COEFFS = (0.2969, -0.1260, -0.3516, 0.2843, -0.1015)  # Abbott and von Doenhoff
FIT_POLES = 24


def naca_upper(s: np.ndarray) -> np.ndarray:
    """The 2412's upper surface at s in [0, 1], x = s^2, thickness perpendicular to the mean line."""
    x = s * s
    a0, a1, a2, a3, a4 = THICKNESS_COEFFS
    yt = 5 * THICKNESS * (a0 * s + a1 * x + a2 * x**2 + a3 * x**3 + a4 * x**4)
    m, p = CAMBER, CAMBER_AT
    fwd = x < p
    yc = np.where(
        fwd, m / p**2 * (2 * p * x - x**2), m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x**2)
    )
    slope = np.where(fwd, 2 * m / p**2 * (p - x), 2 * m / (1 - p) ** 2 * (p - x))
    th = np.arctan(slope)
    return np.c_[x - yt * np.sin(th), yc + yt * np.cos(th)]


def curvature_by_differences(f, s: np.ndarray, h: float = 1e-5) -> np.ndarray:
    a, b, c = f(s - h), f(s), f(s + h)
    d1, d2 = (c - a) / (2 * h), (c - 2 * b + a) / h**2
    return (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.hypot(d1[:, 0], d1[:, 1]) ** 3


def basis(knots: np.ndarray, p: int, u: np.ndarray) -> np.ndarray:
    """The B-spline basis functions of degree p at u, by Cox and de Boor's recursion."""
    n = len(knots) - p - 1
    b = np.zeros((len(u), len(knots) - 1))
    for i in range(len(knots) - 1):
        b[:, i] = (knots[i] <= u) & (u < knots[i + 1])
    b[u >= knots[-1], np.searchsorted(knots, knots[-1]) - 1] = 1.0
    for k in range(1, p + 1):
        nb = np.zeros((len(u), len(knots) - 1 - k))
        for i in range(len(knots) - 1 - k):
            d1, d2 = knots[i + k] - knots[i], knots[i + k + 1] - knots[i + 1]
            left = (u - knots[i]) / d1 * b[:, i] if d1 > 0 else 0.0
            right = (knots[i + k + 1] - u) / d2 * b[:, i + 1] if d2 > 0 else 0.0
            nb[:, i] = left + right
        b = nb
    return b[:, :n]


def fitted_curvature(u_eval: np.ndarray, poles: int, p: int = 3) -> np.ndarray:
    """Curvature of a clamped least-squares fit to the upper surface, end points fixed."""
    u = np.linspace(0, 1, 6000)
    pts = naca_upper(u)
    knots = np.r_[[0.0] * (p + 1), np.linspace(0, 1, poles - p + 1)[1:-1], [1.0] * (p + 1)]
    a = basis(knots, p, u)
    ctrl = np.zeros((poles, 2))
    ctrl[0], ctrl[-1] = pts[0], pts[-1]
    rhs = pts - np.outer(a[:, 0], ctrl[0]) - np.outer(a[:, -1], ctrl[-1])
    ctrl[1:-1] = np.linalg.lstsq(a[:, 1:-1], rhs, rcond=None)[0]

    def derivative(kn, deg, c):
        d = np.array(
            [deg * (c[i + 1] - c[i]) / (kn[i + deg + 1] - kn[i + 1]) for i in range(len(c) - 1)]
        )
        return kn[1:-1], deg - 1, d

    k1, p1, c1 = derivative(knots, p, ctrl)
    k2, p2, c2 = derivative(k1, p1, c1)
    d1, d2 = basis(k1, p1, u_eval) @ c1, basis(k2, p2, u_eval) @ c2
    return (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.hypot(d1[:, 0], d1[:, 1]) ** 3


def superellipse_curvature(n: float, y: np.ndarray) -> np.ndarray:
    """Curvature of |x|^n + |y|^n = 1 near the x axis, x as a function of y."""
    xp = -(y ** (n - 1)) * (1 - y**n) ** (1 / n - 1)
    xpp = -(n - 1) * y ** (n - 2) * (1 - y**n) ** (1 / n - 2)
    return np.abs(xpp) / (1 + xp**2) ** 1.5


def _panel(svg, box, xs_list, ys_list, classes, xr, yr, xlabel, ylabel, ticks_x, ticks_y):  # noqa: ANN001
    """One chart of curves; returns its model-to-page map for placing labels."""
    chart = Axes(svg, box, xr, yr)
    chart.axes(ticks_x, ticks_y, xlabel, ylabel)
    for xs, ys, cls in zip(xs_list, ys_list, classes, strict=True):
        chart.series(xs, ys, cls)
    return chart.at


def fig_curvature(out: Path) -> Path:
    W, H = 1180, 560
    svg = Svg(
        W,
        H,
        "an approximated section's curvature: a step a C2 fit cannot follow, and a zero",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )

    # Left: the 2412's upper surface near x = 0.4.
    x_lo, x_hi = 0.3, 0.55
    joint = np.sqrt(CAMBER_AT)
    fore = np.linspace(np.sqrt(x_lo), joint - 1e-4, 700)
    aft = np.linspace(joint + 1e-4, np.sqrt(x_hi), 700)
    s = np.r_[fore, np.nan, aft]  # the formula's curve is broken at its step
    k_formula = -curvature_by_differences(naca_upper, s)
    s_fit = np.linspace(np.sqrt(x_lo), np.sqrt(x_hi), 1400)
    k_fit = -fitted_curvature(s_fit, FIT_POLES)
    to = _panel(
        svg,
        (90, 60, 440, 380),
        [s * s, s_fit * s_fit],
        [k_formula, k_fit],
        ["ink", "red"],
        (x_lo, x_hi),
        (0.3, 0.7),
        "x, fraction of the chord",
        "upper surface's curvature, per chord",
        (0.3, 0.35, 0.4, 0.45, 0.5, 0.55),
        (0.3, 0.4, 0.5, 0.6, 0.7),
    )
    svg.line(to(CAMBER_AT, 0.3), to(CAMBER_AT, 0.7), "rule")
    svg.text(to(CAMBER_AT + 0.004, 0.68), "maximum camber, x = 0.4", "lbl")
    svg.text(to(0.43, 0.62), "NACA formula,", "klbl")
    svg.text(to(0.43, 0.60), "steps by 0.131", "klbl")
    svg.text(to(0.43, 0.56), "C2 cubic fit,", "gclbl")
    svg.text(to(0.43, 0.54), f"{FIT_POLES} poles", "gclbl")

    # Right: the superellipse near its axis.
    y = np.linspace(0, 0.5, 1500)
    to = _panel(
        svg,
        (680, 60, 440, 380),
        [y, y],
        [superellipse_curvature(2.5, y), superellipse_curvature(4.0, y)],
        ["teal", "purple"],
        (0.0, 0.5),
        (0.0, 1.6),
        "distance from the axis, fraction of the semi-axis",
        "curvature, per semi-axis",
        (0.0, 0.1, 0.2, 0.3, 0.4, 0.5),
        (0.0, 0.4, 0.8, 1.2, 1.6),
    )
    svg.text(to(0.02, 1.5), "n = 2.5: zero at the axis,", "plbl")
    svg.text(to(0.02, 1.42), "rising with infinite slope", "plbl")
    svg.text(to(0.02, 1.28), "n = 4: zero at the axis,", "nclbl")
    svg.text(to(0.02, 1.20), "rising as y squared", "nclbl")

    svg.text(
        (30, H - 46),
        "Left: a C2 curve cannot step; it smooths the step over a short length, by design.",
        "lbl",
    )
    svg.text(
        (30, H - 24),
        "Right: a tolerance relative to the local curvature cannot be met where that is zero.",
        "lbl",
    )
    return svg.save(out, "curvature.svg")


def fig_corner(out: Path) -> Path:
    path = _HERE.parents[2] / "doc" / "data" / "oml85_corner_curvature.csv"
    rows = data.rows(path)
    x, formula, absorbed, rounded = (
        np.array([float(r[k]) for r in rows]) for k in ("x", "formula", "absorbed", "rounded")
    )
    svg = Svg(
        760,
        560,
        "a corner of a cambered airfoil, taken in or rounded",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    step = int(np.argmax(np.diff(formula))) + 1
    broken = np.insert(formula, step, np.nan)
    to = _panel(
        svg,
        (90, 60, 620, 380),
        [np.insert(x, step, x[step]), x, x],
        [broken, absorbed, rounded],
        ["ink", "teal", "red"],
        (0.08, 0.12),
        (-1.0, 6.0),
        "x, fraction of the chord",
        "lower surface's curvature, per chord",
        (0.08, 0.09, 0.1, 0.11, 0.12),
        (-1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0),
    )
    svg.text(to(0.1035, 5.4), "rounded: one rise of its own,", "gclbl")
    svg.text(to(0.1035, 5.05), "moved by 1.0 × 10⁻⁵ of the chord", "gclbl")
    svg.text(to(0.0815, 2.6), "taken in: no rise of its own,", "plbl")
    svg.text(to(0.0815, 2.25), "moved by 4.3 × 10⁻⁵", "plbl")
    svg.text(to(0.1035, 0.75), "the formula: a step, and at it a", "klbl")
    svg.text(to(0.1035, 0.4), "corner of 0.96° (not a curvature)", "klbl")
    svg.text(
        (30, 560 - 34),
        "Each smooth curve turns by the corner's angle over its own window near x = 0.1.",
        "lbl",
    )
    return svg.save(out, "corner.svg")


#: The superellipse drawn whole, and the exponents whose tops are drawn, with n = 2.
SHAPE_POWERS = (1.5, 4.0)
TOP_POWERS = (0.6, 1.0, 1.5, 2.0, 2.2, 4.0)
#: The two exponents whose curvature beside the axis is drawn, each with the distance shown.
CAP_PANELS = ((1.5, 0.01, 60.0), (2.2, 0.02, 1.0))
#: Exponents just above 2, and just above 1, that kind_change draws beside 2 and 1.
NEAR_ELLIPSE = (2.01, 2.1)
NEAR_STRAIGHT = 1.0000001
#: Alternative 1's two sides apart beside the axis points, over the half-width (OQ-DES-OML101).
SIDES_APART = "3.4 × 10⁻⁷"


def superellipse_quarter(m: float, n: float, count: int = 400) -> tuple[np.ndarray, np.ndarray]:
    """|y|^m + |z|^n = 1 from the top (y = 0) to the widest point (z = 0), over the half-widths."""
    t = np.linspace(0.0, np.pi / 2, count)
    return np.sin(t) ** (2 / m), np.cos(t) ** (2 / n)


def top_kind(m: float) -> tuple[str, str]:
    """What the top of the curve is at exponent `m`, and what its curvature does there."""
    if m < od.STRAIGHT_POWER:
        return "a cusp", "curvature infinite"
    if m == od.STRAIGHT_POWER:
        return "a corner", "no difficulty"
    if m < od.ELLIPSE_POWER:
        return "smooth", "curvature infinite"
    if m == od.ELLIPSE_POWER:
        return "smooth", "no difficulty"
    if m < se.GRADUAL_POWER:
        return "smooth", "curvature drops to 0"
    return "smooth, flat", "no difficulty"


def graph_curvature(z1: np.ndarray, z2: np.ndarray) -> np.ndarray:
    """The curvature of a graph z(y) from its first and second derivatives."""
    return np.abs(z2) / (1 + z1**2) ** 1.5


def fig_superellipse_axis(out: Path) -> Path:
    W, H = 1060, 900
    svg = Svg(
        W,
        H,
        "a superellipse with the exponent that shapes each axis point, the top for six values of "
        "m, and the curvature beside the axis for two of them with and without a cap",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    # A: the whole curve.
    m, n = SHAPE_POWERS
    svg.text((20, 28), "A. Each exponent shapes the curve at its own axis", "klbl")
    cx, cy, r = 250.0, 250.0, 150.0
    y, z = superellipse_quarter(m, n)
    ys = np.concatenate([y, y[::-1], -y, -y[::-1]])
    zs = np.concatenate([z, -z[::-1], -z, z[::-1]])
    svg.line((cx - 190, cy), (cx + 190, cy), "ghost")
    svg.line((cx, cy - 180), (cx, cy + 180), "ghost")
    svg.path(zip(cx + r * ys, cy - r * zs, strict=True), "ink")
    for p, cls in (((cx, cy - r), "hred"), ((cx, cy + r), "hred")):
        svg.dot(p, cls, 5)
    for p in ((cx + r, cy), (cx - r, cy)):
        svg.dot(p, "hteal", 5)
    svg.text((cx + 14, cy - r - 12), "top and bottom: shaped by m", "gclbl")
    svg.notes((cx + r - 10, cy - 34), ("widest points:", "shaped by n"), "plbl", anchor="end")
    svg.text((cx + 196, cy + 5), "y", "lbl")
    svg.text((cx - 6, cy - 186), "z", "lbl", "end")
    svg.text((cx, cy + 210), f"drawn with m = {m:g} and n = {n:g}", "lbl", "middle")

    # B: the top for each exponent, red where it is capped.
    svg.text((540, 28), "B. The top of the curve for different values of m", "klbl")
    for i, m in enumerate(TOP_POWERS):
        x0, y0 = 600 + (i % 3) * 165, 80 + (i // 3) * 200
        y, z = superellipse_quarter(m, 2.0, 500)
        near = (y <= 0.55) & (z > 0.15)
        q = np.concatenate([-y[near][::-1], y[near]])
        h = np.concatenate([z[near][::-1], z[near]])
        cls = "red" if se.capped(m) else "ink"
        svg.line((x0, y0 - 14), (x0, y0 + 95), "ghost")
        svg.path(zip(x0 + 100 * q, y0 + 100 * (1 - h), strict=True), cls)
        shape, note = top_kind(m)
        svg.text((x0, y0 + 118), f"m = {m:g}", "klbl", "middle")
        svg.text((x0, y0 + 138), shape, "lbl", "middle")
        svg.text((x0, y0 + 158), note, "gclbl" if se.capped(m) else "lbl", "middle")

    # C and D: the curvature beside the axis, the formula's and the cap's.
    notes = {
        1.5: (
            ("red: the formula, rising without limit", "gclbl"),
            ("teal: the cap, which levels off", "plbl"),
        ),
        2.2: (
            ("red: the formula, zero on the axis", "gclbl"),
            ("teal: the cap, also zero there,", "plbl"),
            ("rising in two straight lines", "plbl"),
        ),
    }
    for (m, reach, k_max), left, letter in zip(CAP_PANELS, (90, 600), "CD", strict=True):
        half = se.half(m)
        svg.text((left - 70, 520), f"{letter}. Curvature beside the axis, m = {m:g}", "klbl")
        chart = Axes(svg, (left, 580, 400, 240), (0.0, reach), (0.0, k_max))
        svg.rect((chart.x(0.0), chart.top), chart.x(half.cap) - chart.x(0.0), chart.height, "fteal")
        x_ticks = np.linspace(0.0, reach, 6)
        y_ticks = np.linspace(0.0, k_max, 5 if k_max == 1.0 else 4)
        chart.axes(x_ticks, y_ticks, "distance from the axis, y / a", "curvature × a")
        v = reach * np.linspace(0.0, 1.0, 600)[1:] ** 3
        k = graph_curvature(*se.formula_jets(m, v)[1:])
        chart.series(v, np.where(k <= k_max, k, np.nan), "red")
        vc = np.linspace(0.0, half.cap, 200)
        chart.series(vc, graph_curvature(*half.jets(vc)[1:]), "teal thick")
        svg.text((chart.x(half.cap) + 8, chart.top + 16), "← cap", "plbl")
        first_y = chart.top + 50 if m < od.ELLIPSE_POWER else chart.bottom - 80
        for j, (line, cls) in enumerate(notes[m]):
            svg.text((left + 130, first_y + 20 * j), line, cls)
    return svg.save(out, "superellipse_axis.svg")


def fig_kind_change(out: Path) -> Path:
    W, H = 1000, 660
    svg = Svg(
        W,
        H,
        "curvature beside the axis for exponents at and above 2, the top of the section at and just "
        "above an exponent of 1, and the two ways to join the surfaces at the station",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    # A: curvature beside the top at 2 and just above it.
    svg.text((20, 26), "A. Curvature beside the top, exponent at or near 2", "klbl")
    reach = 0.02
    chart = Axes(svg, (80, 66, 380, 184), (0.0, reach), (0.0, 1.2))
    chart.axes(
        (0, 0.005, 0.01, 0.015, 0.02),
        (0.0, 1.0),
        "distance from the axis / half-width",
        "curvature",
    )
    v = np.linspace(0.0, reach, 600)
    # Each label sits this far above (+) or below (-) its curve's end, in curvature.
    for p, cls, label, offset in (
        (od.ELLIPSE_POWER, "teal", "exponent 2: an ellipse", 0.07),
        (NEAR_ELLIPSE[0], "red", f"{NEAR_ELLIPSE[0]:g}", -0.13),
        (NEAR_ELLIPSE[1], "green", f"{NEAR_ELLIPSE[1]:g}", -0.13),
    ):
        k = graph_curvature(*se.half(p).jets(v)[1:])
        chart.series(v, k, cls)
        text_cls = {"teal": "plbl", "red": "gclbl", "green": "xlbl"}[cls]
        svg.text(chart.at(0.011, float(k[-1]) + offset), label, text_cls)
    svg.text(chart.at(0.0008, 0.06), "0 on the axis for every exponent above 2", "lbl")

    # B: the top at 1 and just above it.
    svg.text((520, 26), "B. The top at an exponent of 1 and just above it", "klbl")
    r = 1e-4
    chart = Axes(svg, (600, 66, 340, 184), (-r, r), (-r, 0.0))
    in_r = "{:g}".format  # ticks read in units of r, the axes' titles say so
    chart.axes(
        (-r, 0.0, r),
        (-r, 0.0),
        "distance from the axis, 10⁻⁴ of the half-width",
        "height below the corner, 10⁻⁴",
        x_fmt=lambda t: in_r(round(t / r)),
        y_fmt=lambda t: in_r(round(t / r)),
    )
    v = np.linspace(-r, r, 601)
    chart.series(v, -np.abs(v), "teal")
    rounded = se.half(NEAR_STRAIGHT).jets(np.abs(v))[0] - 1.0
    chart.series(v, rounded, "red")
    svg.text(chart.at(0.1 * r, -0.03 * r), "exponent 1: a corner", "plbl")
    svg.text(chart.at(0.0, -0.5 * r), f"{NEAR_STRAIGHT:.7f}: a rounded corner", "gclbl", "middle")

    # C and D: the body from above, joined along one edge or by strips that close to a point.
    for left, title, strips in (
        (40, "C. Alternative 1, from above", False),
        (520, "D. Alternative 2, from above", True),
    ):
        svg.text((left - 20, 340), title, "klbl")
        y1, y2, xs, xe = 385.0, 555.0, left + 110.0, left + 420.0
        svg.rect((left, y1), xe - left, y2 - y1, "box")
        mid = (y1 + y2) / 2
        svg.line((left - 10, mid), (xe + 14, mid), "ghost")
        svg.line((xs, y1), (xs, y2), "teal")
        svg.text((xs, y1 - 8), "the station", "plbl", "middle")
        if strips:
            t = np.linspace(0.0, 1.0, 60)
            upper = [(xs + (xe - xs) * f, mid - 16 * f * f) for f in t]
            lower = [(xs + (xe - xs) * f, mid + 16 * f * f) for f in t]
            svg.polygon(upper + lower[::-1], "fred")
            svg.path(upper, "red")
            svg.path(lower, "red")
            svg.text((xe - 6, mid - 28), "the strip, drawn 100× too wide", "gclbl", "end")
            svg.text((xs + 8, mid + 34), "closed to a point here", "gclbl")
        else:
            svg.notes(
                (xs + 8, mid - 40),
                ("one edge; the two sides are up to", f"{SIDES_APART} of the half-width apart"),
                "plbl",
            )
        svg.text(((left + xs) / 2, y2 + 20), "exponent 2", "lbl", "middle")
        svg.text(((xs + xe) / 2, y2 + 20), "exponent rising from 2", "lbl", "middle")
    svg.text(
        (20, H - 30),
        "In C and D the nose is to the left. The broken line is the top of the body, where the "
        "two upper surfaces meet.",
        "lbl",
    )
    return svg.save(out, "kind_change.svg")


FIGURES = (fig_curvature, fig_superellipse_axis, fig_kind_change, fig_corner)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md's approximated-section discussion into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
