"""Airfoil sections built from their published formulas (oml.md section 3.10), exactly where the
formula is a polynomial.

An airfoil's formula gives its height over its chord as a function of x, the distance behind its
leading edge, with a square root of x that makes the nose round. Written in s, where x = s^2, the
root is s and the height a polynomial, so each surface is one or two Bezier spans with no
approximation. A part with no square root is a polynomial in x already and is built in x. The NACA
forms are the reports' (Abbott and von Doenhoff, Theory of Wing Sections, 1959, chapter 6); where
those are silent the form is OpenVSP's, and `definition.openvsp_extensions` says so.

Coefficients are converted in exact arithmetic, so a span of high degree carries only the rounding
of its poles.

A cambered NACA airfoil's thickness is laid perpendicular to its mean line, which divides by the
length of a direction, and a CST surface above degree 11 is past the degree FreeCAD holds. Those are
fitted (`approximate`), from the same formulas.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from functools import lru_cache

import numpy as np
from numpy.typing import NDArray

from oml import airfoil_table, approximate, mean_line, naca6
from oml import definition as od

Vec = NDArray[np.float64]
#: A polynomial's coefficients, the constant first.
Poly = list[Fraction]

#: The thickness the NACA forms' coefficients are given for; others are in proportion.
REFERENCE_THICKNESS = 0.2
#: The 4-digit form's coefficients of x^(1/2), x, x^2, x^3 and x^4.
FOUR_DIGIT = (0.2969, -0.1260, -0.3516, 0.2843, -0.1015)
#: Where OpenVSP holds the 4-digit form's height and slope when it closes the trailing edge.
SHARP_FORWARD_X = 0.1
SHARP_MIDDLE_X = 0.3

#: The modified form's leading-edge radius over the chord is this times the square of
#: thickness times index / 6.
LE_RADIUS = 1.1019
NORMAL_INDEX = 6.0
#: The index whose radius is three times the normal one, and the last the square law holds to.
LARGE_INDEX = 9.0
LAST_SQUARE_INDEX = 8.0
LARGE_INDEX_RADIUS = 3.0
#: The modified form's half-thickness at a blunt trailing edge, over the thickness.
BLUNT_HALF = 0.01
#: The modified form's trailing-edge slope d1 at the reports' five positions of maximum thickness.
D1 = dict(zip(od.TABULATED_POSITIONS, (0.200, 0.234, 0.315, 0.465, 0.700), strict=True))
#: OpenVSP's fit to it at any other position (Code-Eli's `four_digit_mod_thickness.hpp`):
#: (c1 + c2 m + c3 m^2) / (1 + c4 m).
D1_FIT = (0.244364095382286, -0.677199764201376, 1.609809719636767, -0.672612098884539)
#: The 16-series is the modified form at this position of maximum thickness and this index.
SIXTEEN_POSITION = 0.5
SIXTEEN_INDEX = 4.0
#: The points of a 6-series airfoil computed on each surface, evenly spaced around the circle it is
#: mapped from. Near a 6A series' round end, 3e-4 of the chord across, they are 1e-4 apart.
SIX_SERIES_POINTS = 201
#: The equivalence report's distances are in mm.
MM_PER_M = 1e3
#: The part of the distance a fitted airfoil may be from its formula that smoothing a step in its
#: curvature may use, the rest being the fit's own. The second is for a step whose corner the first
#: is too little to round, and leaves a fit of more poles.
SMOOTHING_SHARES = (0.5, 0.9)


def _bernstein(coefficients: Sequence[Fraction], a: Fraction, b: Fraction, degree: int) -> Poly:
    """A polynomial's Bernstein coefficients at `degree` over the interval a to b."""
    # p(a + (b - a) u) in powers of u, by Horner's rule on the shifted variable
    shifted: Poly = [Fraction(0)]
    for c in reversed(coefficients):
        longer = [Fraction(0)] * (len(shifted) + 1)
        for i, v in enumerate(shifted):
            longer[i] += a * v
            longer[i + 1] += (b - a) * v
        longer[0] += c
        shifted = longer
    while len(shifted) > degree + 1 and shifted[-1] == 0:
        shifted.pop()
    shifted += [Fraction(0)] * (degree + 1 - len(shifted))
    return [
        sum(
            (Fraction(math.comb(i, k), math.comb(degree, k)) * shifted[k] for k in range(i + 1)),
            Fraction(0),
        )
        for i in range(degree + 1)
    ]


def _in_s(powers_of_x: Sequence[float], root: float = 0.0) -> Poly:
    """root x^(1/2) + c0 + c1 x + c2 x^2 ... as a polynomial in s."""
    out = [Fraction(0)] * (2 * len(powers_of_x))
    for k, c in enumerate(powers_of_x):
        out[2 * k] += Fraction(c)
    out[1] += Fraction(root)
    return out


def four_digit_coefficients(sharp: bool) -> tuple[float, ...]:
    """The 4-digit form's five coefficients. Sharp, they are OpenVSP's: solved again for no
    thickness at the trailing edge, with the published form's slope there, its height at 0.1 and
    its height and slope at 0.3 of the chord kept."""
    if not sharp:
        return FOUR_DIGIT

    def height(x: float) -> list[float]:
        return [math.sqrt(x), x, x**2, x**3, x**4]

    def slope(x: float) -> list[float]:
        return [0.5 / math.sqrt(x), 1.0, 2 * x, 3 * x**2, 4 * x**3]

    a = np.array(
        [
            height(1.0),
            slope(1.0),
            height(SHARP_FORWARD_X),
            height(SHARP_MIDDLE_X),
            slope(SHARP_MIDDLE_X),
        ]
    )
    kept = a @ np.array(FOUR_DIGIT)
    kept[0] = 0.0
    return tuple(float(v) for v in np.linalg.solve(a, kept))


def modified_coefficients(
    position: float, index: float, sharp: bool
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The modified form's coefficients, at the reference thickness: ahead of the maximum thickness
    those of x^(1/2), x, x^2 and x^3, and behind it those of 1, (1 - x), (1 - x)^2 and (1 - x)^3.
    The slope at the trailing edge is given, the maximum is at `position`, and the two parts share
    their curvature there."""
    t, m = REFERENCE_THICKNESS, position

    def radius(i: float) -> float:
        return LE_RADIUS * (t * i / NORMAL_INDEX) ** 2

    if index <= LAST_SQUARE_INDEX:
        r = radius(index)
    else:
        # between the two whole indices, along the line between their radii
        part = (index - LAST_SQUARE_INDEX) / (LARGE_INDEX - LAST_SQUARE_INDEX)
        r8, r9 = radius(LAST_SQUARE_INDEX), LARGE_INDEX_RADIUS * radius(NORMAL_INDEX)
        r = r8 + part * (r9 - r8)
    a0 = math.sqrt(2 * r)

    d0 = 0.0 if sharp else BLUNT_HALF * t
    tabulated = od.tabulated_position(m)
    if tabulated is not None:
        d1 = D1[tabulated]
    else:
        c1, c2, c3, c4 = D1_FIT
        d1 = (c1 + c2 * m + c3 * m**2) / (1.0 + c4 * m)
    # behind: half the thickness and no slope at m
    back = 1.0 - m
    rise = t / 2 - d0 - d1 * back
    d3 = -(2 * rise / back + d1) / back**2
    d2 = rise / back**2 - d3 * back
    bend = 2 * d2 + 6 * d3 * back
    # ahead: the same half thickness, no slope and the same curvature at m
    root = math.sqrt(m)
    a = np.array([[m, m**2, m**3], [1.0, 2 * m, 3 * m**2], [0.0, 2.0, 6 * m]])
    wanted = [t / 2 - a0 * root, -0.5 * a0 / root, bend + 0.25 * a0 / (m * root)]
    a1, a2, a3 = (float(v) for v in np.linalg.solve(a, np.array(wanted)))
    return (a0, a1, a2, a3), (d0, d1, d2, d3)


#: A surface's height over the chord as polynomials in s, each with where it starts and ends.
Pieces = list[tuple[Poly, float, float]]


def _four_digit(thickness: float, sharp: bool) -> Pieces:
    root, *rest = four_digit_coefficients(sharp)
    scale = Fraction(thickness / REFERENCE_THICKNESS)
    return [([scale * c for c in _in_s([0.0, *rest], root)], 0.0, 1.0)]


def _modified(thickness: float, position: float, index: float, sharp: bool) -> Pieces:
    (root, *ahead), behind = modified_coefficients(position, index, sharp)
    scale = Fraction(thickness / REFERENCE_THICKNESS)
    # (1 - x)^k in powers of x
    powers = [0.0] * 4
    for k, d in enumerate(behind):
        for j in range(k + 1):
            powers[j] += d * math.comb(k, j) * (-1) ** j
    joint = math.sqrt(position)
    return [
        ([scale * c for c in _in_s([0.0, *ahead], root)], 0.0, joint),
        ([scale * c for c in _in_s(powers)], joint, 1.0),
    ]


def _cst(coefficients: Sequence[float]) -> Pieces:
    """x^(1/2) (1 - x) times the sum of the coefficients each with its Bernstein polynomial in x."""
    n = len(coefficients) - 1
    shape = [Fraction(0)] * (n + 2)
    for i, a in enumerate(coefficients):
        for j in range(n - i + 1):
            c = Fraction(a) * math.comb(n, i) * math.comb(n - i, j) * (-1) ** j
            # times (1 - x)
            shape[i + j] += c
            shape[i + j + 1] -= c
    in_s = [Fraction(0)] * (2 * len(shape))
    for k, c in enumerate(shape):
        in_s[2 * k + 1] = c
    return [(in_s, 0.0, 1.0)]


def _thickness(section: od.NacaForm) -> Pieces:
    """Half the thickness over the chord, along it."""
    if isinstance(section, od.Naca4DigitModified | od.Naca5DigitModified):
        return _modified(
            section.thickness,
            section.thickness_position,
            section.leading_edge_index,
            section.sharp_trailing_edge,
        )
    if isinstance(section, od.Naca16Series):
        return _modified(
            section.thickness, SIXTEEN_POSITION, SIXTEEN_INDEX, section.sharp_trailing_edge
        )
    return _four_digit(section.thickness, section.sharp_trailing_edge)


def _heights(section: od.NacaForm | od.Cst) -> tuple[Pieces, Pieces]:
    """The lower and upper surfaces' heights over the chord, before any inversion."""
    if isinstance(section, od.Cst):
        return _cst(section.lower), _cst(section.upper)
    upper = _thickness(section)
    return [([-c for c in p], a, b) for p, a, b in upper], upper


def _mean_line(section: od.Airfoil) -> mean_line.MeanLine | None:
    """The 4- or 5-digit section's mean line, or None where it has none of either."""
    if isinstance(section, od.Naca4Digit | od.Naca4DigitModified) and section.camber:
        assert section.camber_position is not None  # the reader requires it
        return mean_line.four_digit(section.camber, section.camber_position)
    if isinstance(section, od.Naca5Digit | od.Naca5DigitModified) and section.lift_coefficient:
        assert section.camber_position is not None
        return mean_line.five_digit(section.lift_coefficient, section.camber_position)
    return None


def approximated(section: od.Airfoil) -> bool:
    """Whether the section is fitted to its formula, not built exactly."""
    if isinstance(section, od.Cst):
        return max(len(section.lower), len(section.upper)) - 1 > od.CST_EXACT_DEGREE
    return _mean_line(section) is not None


def _laid(line: np.polynomial.Polynomial, half: Pieces, side: float) -> approximate.Formula:
    """The surface that lies `half` the thickness from the mean line, perpendicular to it, above
    it where `side` is 1 and below where it is -1. Its parameter is s, where x = s^2, or x itself
    where the thickness has no square root."""
    power = _power(half)
    pieces = [np.polynomial.Polynomial([float(c) for c in p[:: 3 - power]]) for p, _, _ in half]
    joints = [b ** (3 - power) for _, _, b in half[:-1]]

    def jets(u: Vec) -> approximate.Jets:
        which = np.searchsorted(joints, u, side="right")
        h, h1, h2 = (side * np.choose(which, [p.deriv(k)(u) for p in pieces]) for k in range(3))
        x, x1, x2 = u**power, power * u ** (power - 1), np.full(len(u), power * (power - 1.0))
        y, slope, bend, bend1 = mean_line.heights(line, x)
        # the direction's angle and its rates along the parameter
        turn, turn1 = bend * x1, bend1 * x1**2 + bend * x2
        square = 1.0 + slope**2
        rate = turn / square
        rate1 = turn1 / square - 2.0 * slope * turn**2 / square**2
        length = np.sqrt(square)
        along = np.column_stack([1.0 / length, slope / length])
        across = np.column_stack([-slope / length, 1.0 / length])

        def times(a: Vec, v: Vec) -> Vec:
            return a[:, None] * v

        return (
            np.column_stack([x, y]) + times(h, across),
            np.column_stack([x1, slope * x1]) + times(h1, across) - times(h * rate, along),
            np.column_stack([x2, slope * x2 + turn * x1])
            + times(h2 - h * rate**2, across)
            - times(2.0 * h1 * rate + h * rate1, along),
        )

    return jets


def _power(pieces: Pieces) -> int:
    """The power of the parameter x is: 2 where a height has a square root of x, or 1."""
    return 2 if any(any(p[1::2]) for p, _, _ in pieces) else 1


def _cst_formula(coefficients: Sequence[float]) -> approximate.Formula:
    """A CST surface in s, where x = s^2, from its Bernstein polynomials themselves: the powers of x
    that `_cst` takes would lose every digit at OpenVSP's highest degrees."""
    series = [np.array(coefficients, dtype=float)]
    for _ in range(2):
        series.append((len(series[-1]) - 1) * np.diff(series[-1]))

    def jets(s: Vec) -> approximate.Jets:
        x = s**2
        shape, shape1, shape2 = (_bernstein_sum(c, x) for c in series)
        of_s, of_s1 = 2.0 * s * shape1, 4.0 * x * shape2 + 2.0 * shape1
        front, front1, front2 = s - s**3, 1.0 - 3.0 * x, -6.0 * s
        one = np.ones(len(s))
        return (
            np.column_stack([x, front * shape]),
            np.column_stack([2.0 * s, front1 * shape + front * of_s]),
            np.column_stack([2.0 * one, front2 * shape + 2.0 * front1 * of_s + front * of_s1]),
        )

    return jets


def _bernstein_sum(coefficients: Vec, x: Vec) -> Vec:
    """The coefficients each with its Bernstein polynomial at x."""
    n = len(coefficients) - 1
    terms = (math.comb(n, i) * c * x**i * (1.0 - x) ** (n - i) for i, c in enumerate(coefficients))
    return np.asarray(sum(terms, np.zeros(len(x))))


def _formulas(section: od.Airfoil) -> tuple[approximate.Formula, approximate.Formula]:
    """The lower and upper surfaces' own formulas, over the chord, for a section that is fitted."""
    if isinstance(section, od.Cst):
        return _cst_formula(section.lower), _cst_formula(section.upper)
    line = _mean_line(section)
    assert line is not None and isinstance(section, od.NacaForm)
    half = _thickness(section)
    joint = line.joint ** (1.0 / _power(half))
    low, high = (
        approximate.joined(_laid(line.ahead, half, side), _laid(line.behind, half, side), joint)
        for side in (-1.0, 1.0)
    )
    return low, high


def formula_points(section: od.Airfoil) -> Vec:
    """Points (x, z) in m all round a fitted section, from its formula."""
    u = np.linspace(0.0, 1.0, approximate.CHECKS)
    points = np.concatenate([f(u)[0] for f in _formulas(section)]) * section.chord_m
    return points * [1.0, -1.0] if section.inverted else points


@lru_cache
def fits(
    section: od.Airfoil, distance: float
) -> tuple[approximate.Fit | None, approximate.Fit | None]:
    """The lower and the upper surface of a section that is not exact, over its chord and before any
    inversion, no farther than `distance` from the formula. None for a surface that is exact."""
    formulas = _formulas(section)
    u = np.linspace(0.0, 1.0, approximate.CHECKS)
    largest = max(float(np.abs(approximate.curvature(*f(u)[1:])).max()) for f in formulas)
    if isinstance(section, od.Cst):
        low, high = (
            approximate.fit(f, largest, distance) if len(c) - 1 > od.CST_EXACT_DEGREE else None
            for f, c in zip(formulas, (section.lower, section.upper), strict=True)
        )
        return low, high
    line = _mean_line(section)
    assert line is not None and isinstance(section, od.NacaForm)
    half = _thickness(section)
    root = 1.0 / _power(half)
    # the thickness's two parts share their curvature, and no more
    joints = {b ** (2.0 * root): approximate.CURVATURE_KNOT for _, _, b in half[:-1]}
    at = line.joint**root
    out = []
    for formula, side, name in zip(formulas, (-1.0, 1.0), ("lower", "upper"), strict=True):
        refused: approximate.NotFitted | None = None
        for share in SMOOTHING_SHARES:
            try:
                step, target = None, formula
                if line.step():
                    parts = _laid(line.ahead, half, side), _laid(line.behind, half, side)
                    formula, target, step = approximate.smoothed(*parts, at, share * distance)
                out.append(approximate.fit(formula, largest, distance, joints, step, target))
                break
            except approximate.NotFitted as e:
                refused = e
        else:
            raise ValueError(
                f"the {name} surface of a {od.TYPE_NAMES[type(section)]} airfoil: {refused} "
                "(oml.md OQ-DES-OML85)"
            )
    return out[0], out[1]


def _surface(pieces: Pieces, chord_m: float) -> list[Vec]:
    """One surface from the leading edge back, as Bezier poles (x, z) in m from the leading edge."""
    out = []
    for in_s, start, end in pieces:
        p, a, b, power = in_s, Fraction(start), Fraction(end), 2
        if not any(p[1::2]):
            # With no square root the height is a polynomial in x itself. Written in s the curve
            # would stop at the leading edge, with no tangent there, and FreeCAD can't revolve it.
            p, a, b, power = p[::2], a**2, b**2, 1
        degree = max(power, max((k for k, c in enumerate(p) if c != 0), default=0))
        if degree > od.MAX_DEGREE:
            raise ValueError(
                f"a curve of degree {degree}, past the {od.MAX_DEGREE} FreeCAD takes; a CST airfoil "
                f"of degree above {od.CST_EXACT_DEGREE} is fitted, not built as its formula"
            )
        x = _bernstein([Fraction(0)] * power + [Fraction(1)], a, b, degree)
        z = _bernstein(p, a, b, degree)
        out.append(chord_m * np.array([[float(u), float(v)] for u, v in zip(x, z, strict=True)]))
    for before, after in zip(out[:-1], out[1:], strict=True):
        after[0] = before[-1]  # the same point, each rounded its own way
    return out


def cst_surface(coefficients: Sequence[float]) -> list[Vec]:
    """A CST surface of a chord of 1, sharp at the trailing edge, as `surfaces` gives one."""
    return _surface(_cst(coefficients), 1.0)


def _wedge(w: od.Wedge) -> tuple[list[Vec], list[Vec]]:
    """The wedge's lines, each surface from the leading edge back."""
    half, c = w.thickness / 2, w.chord_m

    def surface(position: float, flat: float, height: float) -> list[Vec]:
        corners = [(0.0, 0.0), (position, height)]
        if flat:
            corners.append((position + flat, height))
        corners.append((1.0, 0.0))
        return [
            c * np.array([p, q]) for p, q in zip(corners[:-1], corners[1:], strict=True) if p != q
        ]

    lower = surface(w.lower_position, w.lower_flat, w.mean_height - half)
    upper = surface(w.upper_position, w.upper_flat, w.mean_height + half)
    return lower, upper


def six_series_points(section: od.Naca6Series) -> airfoil_table.Table:
    """The airfoil's points, fractions of the chord."""
    if section.uniform_load_to is None and section.lift_coefficient:
        raise ValueError(
            f"a cambered {section.series} series airfoil: the two parts of its published mean line "
            "do not meet, and how they are joined is open (oml.md OQ-DES-OML81)"
        )
    upper, lower = naca6.ordinates(
        section.series,
        section.thickness,
        section.uniform_load_to,
        section.lift_coefficient,
        SIX_SERIES_POINTS,
    )
    return lower, upper


def through(
    points: airfoil_table.Table, curve: od.Curve, distance: float | None, degree: int | None
) -> airfoil_table.Surfaces:
    """The curve a section given by points names, through them."""
    if curve is od.Curve.OPENVSP:
        return airfoil_table.openvsp_curve(points)
    if curve is od.Curve.SPLINE:
        return airfoil_table.spline(points)
    if curve is od.Curve.FAIRING:
        assert distance is not None  # the reader requires it
        return airfoil_table.fairing(points, distance)
    assert degree is not None
    low, high = (
        cst_surface([float(c) for c in side])
        for side in airfoil_table.cst_coefficients(points, degree)
    )
    return airfoil_table.cst_between(points, low, high)


def _infinite(section: od.Airfoil) -> tuple[str, str] | None:
    """What in the section's formula has an infinite curvature, if anything does, and the open
    question of how it is fitted."""
    if isinstance(section, od.Naca16Series) and section.lift_coefficient:
        return "a cambered 16-series airfoil's mean line", "OQ-DES-OML84"
    if isinstance(section, od.KarmanTrefftz):
        return "a Kármán–Trefftz airfoil's trailing edge", "OQ-DES-OML86"
    return None


def _distance(section: od.Airfoil, size_m: float | None) -> float:
    """How far a fit of the section may be from its formula, over the chord."""
    size = section.chord_m if size_m is None else size_m
    return approximate.DISTANCE_LIMIT * size / section.chord_m


def approximations(section: od.Airfoil, size_m: float | None = None) -> list[dict[str, object]]:
    """What the equivalence report says of each of the section's surfaces that is fitted, not built
    exactly: how far the fit is from its formula, in distance and in curvature, the second over the
    section's largest; and where the formula's curvature steps, the size of the step, over the same,
    and how far along the surface the fit is smoothing it."""
    if not approximated(section):
        return []
    out: list[dict[str, object]] = []
    to_mm = MM_PER_M * section.chord_m
    for name, f in zip(("lower", "upper"), fits(section, _distance(section, size_m)), strict=True):
        if f is None:
            continue
        found: dict[str, object] = {
            "surface": name,
            "poles": f.poles,
            "distance_mm": f.distance * to_mm,
            "curvature": f.curvature,
        }
        if f.step is not None:
            found |= {"step": f.step[0], "smoothed_over_mm": f.step[1] * to_mm}
        out.append(found)
    return out


def surfaces(section: od.Airfoil, size_m: float | None = None) -> tuple[list[Vec], list[Vec]]:
    """The lower and the upper surface, each a run of Bezier spans from the leading edge to the
    trailing edge, as rows of poles (x, z) in m with the leading edge at the origin. `size_m` is the
    size of the body the section is part of, which the distance a fit is held to is in proportion
    to; left out, it is the chord."""
    if infinite := _infinite(section):
        what, question = infinite
        raise ValueError(
            f"{what} has an infinite curvature, and how it is fitted is open (oml.md {question})"
        )
    if isinstance(section, od.Wedge):
        lower, upper = _wedge(section)
    elif isinstance(section, od.Biconvex):
        # z = 2 t x (1 - x), a parabola: its middle pole is where its end tangents meet
        c, t = section.chord_m, section.thickness
        upper = [c * np.array([[0.0, 0.0], [0.5, t], [1.0, 0.0]])]
        lower = [s * [1.0, -1.0] for s in upper]
    elif isinstance(section, od.Naca6Series):
        found = through(six_series_points(section), section.curve, section.distance, section.degree)
        lower, upper = ([section.chord_m * s for s in side] for side in found)
    else:
        assert isinstance(section, od.NacaForm | od.Cst)
        fitted: tuple[approximate.Fit | None, approximate.Fit | None] = None, None
        if approximated(section):
            fitted = fits(section, _distance(section, size_m))
        lower, upper = (
            [section.chord_m * p for p in f.spans]
            if f is not None
            else _surface(_heights(section)[side], section.chord_m)
            for side, f in enumerate(fitted)
        )
        if isinstance(section, od.Cst) or section.sharp_trailing_edge:
            for surface in (lower, upper):
                surface[-1][-1, 1] = 0.0  # on the chord, but for the coefficients' rounding
    if section.inverted:
        lower, upper = [s * [1.0, -1.0] for s in upper], [s * [1.0, -1.0] for s in lower]
    return lower, upper
