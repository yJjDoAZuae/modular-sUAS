"""The figures of approximated sections in `doc/design/oml.md`: of OQ-DES-OML58, why a curvature
tolerance cannot be relative to the local curvature everywhere, nor met at a step; and of
OQ-DES-OML85, what can be done with a corner.

  * `curvature.svg` -- left, the NACA 2412's upper-surface curvature near its point of maximum
    camber, x = 0.4 of the chord, where the formula's curvature steps, beside a C2 cubic B-spline
    fitted to the surface with 24 poles, which smooths the step, as intended; right, a superellipse's curvature along
    its quarter from the axis, for exponents 2.5 and 4, zero at the axis.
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

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import draw_oml_loft as dl  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_approximated"
#: The shared stylesheet's 10 and 11 px text is too small to read in this figure.
dl.CSS = dl.CSS.replace("font-size:10px", "font-size:14px").replace(
    "font-size:11px", "font-size:15px"
)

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


def _panel(svg, box, xs_list, ys_list, classes, xr, yr, xlabel, ylabel, ticks_x, ticks_y):
    x0, y0, w, h = box

    def to(x, y):
        return (x0 + (x - xr[0]) / (xr[1] - xr[0]) * w, y0 + h - (y - yr[0]) / (yr[1] - yr[0]) * h)

    svg.line(to(xr[0], yr[0]), to(xr[1], yr[0]), "axis")
    svg.line(to(xr[0], yr[0]), to(xr[0], yr[1]), "axis")
    for t in ticks_x:
        svg.line(to(t, yr[0]), (to(t, yr[0])[0], to(t, yr[0])[1] + 5), "axis")
        svg.text((to(t, yr[0])[0], to(t, yr[0])[1] + 20), f"{t:g}", "lbl", "middle")
    for t in ticks_y:
        svg.line(to(xr[0], t), (to(xr[0], t)[0] - 5, to(xr[0], t)[1]), "axis")
        svg.text((to(xr[0], t)[0] - 8, to(xr[0], t)[1] + 5), f"{t:g}", "lbl", "end")
    svg.text((x0 + w / 2, y0 + h + 42), xlabel, "lbl", "middle")
    svg.text((x0, y0 - 12), ylabel, "lbl")
    for xs, ys, cls in zip(xs_list, ys_list, classes, strict=True):
        segs, cur = [], []
        for x, y in zip(xs, ys, strict=True):
            if np.isnan(y):
                if cur:
                    segs.append(cur)
                cur = []
                continue
            cur.append(to(x, y))
        if cur:
            segs.append(cur)
        for seg in segs:
            svg.path(seg, cls)
    return to


def fig_curvature(out: Path) -> Path:
    W, H = 1180, 560
    svg = dl.Svg(
        W, H, "an approximated section's curvature: a step a C2 fit cannot follow, and a zero"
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
    data = _HERE.parents[2] / "doc" / "data" / "oml85_corner_curvature.csv"
    with data.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    x, formula, absorbed, rounded = (
        np.array([float(r[k]) for r in rows]) for k in ("x", "formula", "absorbed", "rounded")
    )
    svg = dl.Svg(760, 560, "a corner of a cambered airfoil, taken in or rounded")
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


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=IMG_DIR)
    args = ap.parse_args(argv)
    print(fig_curvature(args.out))
    print(fig_corner(args.out))


if __name__ == "__main__":
    main()
