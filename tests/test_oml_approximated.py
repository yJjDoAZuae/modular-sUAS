"""Airfoil surfaces fitted to their formulas (oml.md section 3.5, section 3.10; IP-OML-52).

The formulas are evaluated here from the NACA reports' equations, apart from the code's own, and the
fitted spans are measured against them: how far they are, how far their curvature is, and how many
times it rises and falls.
"""

import math

import numpy as np
import pytest
from oml import airfoil, approximate, mean_line
from oml import definition as od

#: The design's limits (OQ-DES-OML58), over the body's size and the section's largest curvature.
DISTANCE = 2e-5
CURVATURE = 0.01
COUNTED = 1e-4
#: The points along each span and the formula's, close enough that the distance between the two
#: polygons is the curves'.
SAMPLES = 200
FORMULA_SAMPLES = 40001
#: How close two spans' curvatures are where they meet, over the largest: rounding.
SAME_CURVATURE = 1e-6

NACA_2412 = od.Naca4Digit(1.0, 0.12, False, 0.02, 0.4)
NACA_23012 = od.Naca5Digit(1.0, 0.12, False, 0.3, 0.15)
MODIFIED = od.Naca4DigitModified(1.0, 0.12, 0.4, 6.0, False, 0.02, 0.4)


def _line(section: od.NacaForm, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The mean line's height and slope, from Theory of Wing Sections, chapter 6."""
    p = section.camber_position
    if isinstance(section, od.Naca4Digit | od.Naca4DigitModified):
        m = section.camber
        back = (1 - p) ** 2
        y = np.where(
            x < p, m / p**2 * (2 * p * x - x**2), m / back * (1 - 2 * p + 2 * p * x - x**2)
        )
        return y, np.where(x < p, 2 * m / p**2 * (p - x), 2 * m / back * (p - x))
    # the 230 line: m = 0.2025 and k1 = 15.957 to the reports' figures
    m, k1 = 0.2025, 15.957
    y = np.where(
        x < m, k1 / 6 * (x**3 - 3 * m * x**2 + m**2 * (3 - m) * x), k1 * m**3 / 6 * (1 - x)
    )
    slope = np.where(
        x < m, k1 / 6 * (3 * x**2 - 6 * m * x + m**2 * (3 - m)), np.full(len(x), -k1 * m**3 / 6)
    )
    return y, slope


def _formula(section: od.NacaForm, side: float) -> np.ndarray:
    """The surface's points (x, z): the half thickness laid perpendicular to the mean line."""
    x = np.linspace(0.0, 1.0, FORMULA_SAMPLES) ** 2
    half = 0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1015 * x**4
    half *= section.thickness / 0.2 * side
    y, slope = _line(section, x)
    angle = np.arctan(slope)
    return np.column_stack([x - half * np.sin(angle), y + half * np.cos(angle)])


def _points(spans: list[np.ndarray]) -> np.ndarray:
    u = np.linspace(0.0, 1.0, SAMPLES)
    out = []
    for p in spans:
        n = len(p) - 1
        out.append(
            np.array([math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)]).T @ p
        )
    return np.concatenate(out)


def _farthest(points: np.ndarray, curve: np.ndarray) -> float:
    """How far the farthest of the points is from the curve's polygon."""
    a, d = curve[:-1], np.diff(curve, axis=0)
    squared = np.maximum((d**2).sum(axis=1), np.finfo(float).tiny)
    worst = 0.0
    for q in points:
        t = np.clip(((q - a) * d).sum(axis=1) / squared, 0.0, 1.0)
        worst = max(worst, float(np.hypot(*(a + t[:, None] * d - q).T).min()))
    return worst


def _curvatures(span: np.ndarray) -> np.ndarray:
    """A Bezier span's curvature at `SAMPLES` places, from its derivatives' own poles."""
    n = len(span) - 1
    first, second = n * np.diff(span, axis=0), n * (n - 1) * np.diff(span, 2, axis=0)
    u = np.linspace(0.0, 1.0, SAMPLES)

    def at(poles):
        k = len(poles) - 1
        rows = [math.comb(k, i) * u**i * (1 - u) ** (k - i) for i in range(k + 1)]
        return np.array(rows).T @ poles

    d, dd = at(first), at(second)
    return (d[:, 0] * dd[:, 1] - d[:, 1] * dd[:, 0]) / np.hypot(*d.T) ** 3


@pytest.mark.parametrize("section", [NACA_2412, NACA_23012])
def test_oml_approximated_section_is_its_formula(section):
    """The fitted surfaces lie on the reports' equations within the distance allowed, whole, and end
    where they end."""
    allowed = DISTANCE
    if isinstance(section, od.Naca5Digit):
        allowed += 1e-5  # the reports' m and k1 are rounded to four and five figures
    for side, spans in zip((-1.0, 1.0), airfoil.surfaces(section), strict=True):
        ours, formula = _points(spans), _formula(section, side)
        assert _farthest(ours[::7], formula) < allowed
        assert _farthest(formula[::97], ours) < allowed
        assert np.array_equal(spans[0][0], [0.0, 0.0])
        assert spans[-1][-1] == pytest.approx(formula[-1], abs=allowed)


@pytest.mark.parametrize("section", [NACA_2412, NACA_23012, MODIFIED])
def test_oml_approximated_section_keeps_curvature_shape(section):
    """The fit is continuous in curvature everywhere, the nose included, and its curvature is the
    formula's within 1 % of the largest but in a step's window, with the formula's rises and falls
    and no others."""
    surfaces = airfoil.surfaces(section)
    ours = [[_curvatures(s) for s in spans] for spans in surfaces]
    largest = max(float(np.abs(np.concatenate(k)).max()) for k in ours)
    for k in ours:
        for before, after in zip(k[:-1], k[1:], strict=True):
            assert before[-1] == pytest.approx(after[0], abs=SAME_CURVATURE * largest)
    # both surfaces turn the same way at the nose, whose radius is 1.1019 t^2 along x, and less
    # along the mean line by its slope there
    assert abs(ours[0][0][0]) == pytest.approx(abs(ours[1][0][0]), rel=CURVATURE)
    _y, slope = _line(section, np.zeros(1))
    radius = 1.1019 * section.thickness**2 / math.hypot(1.0, slope[0])
    assert abs(ours[0][0][0]) * radius == pytest.approx(1.0, rel=CURVATURE)
    for k, spans, formula in zip(ours, surfaces, airfoil._formulas(section), strict=True):
        u = np.linspace(0.0, 1.0, FORMULA_SAMPLES)
        theirs = approximate.curvature(*formula(u)[1:])
        counts = [len(t) for t in approximate.turns(theirs, COUNTED * largest)]
        found = [len(t) for t in approximate.turns(np.concatenate(k), COUNTED * largest)]
        # the step itself is a rise beside a fall, which smoothing it may take away together
        assert found[1] == counts[1]
        assert counts[0] - found[0] in (0, 2)
        assert len(spans) < 20


def test_oml_approximated_curvature_is_the_derivatives():
    """The formulas' derivatives, which every check rests on, against differences of their
    points."""
    step = 1e-4
    u = np.linspace(0.05, 0.95, 37)
    cst = od.Cst(1.0, tuple(0.17 + 0.02 * math.sin(i) for i in range(31)), (-0.1,) * 3)
    for section in (NACA_2412, NACA_23012, MODIFIED, cst):
        for formula in airfoil._formulas(section):
            before, at, after = (formula(u + d) for d in (-step, 0.0, step))
            assert (after[0] - before[0]) / (2 * step) == pytest.approx(at[1], abs=2e-5)
            assert (after[1] - before[1]) / (2 * step) == pytest.approx(at[2], abs=2e-3)


def test_oml_approximated_mean_lines_are_the_reports():
    """The 230 mean line's constants are the reports', and every line starts and ends on the
    chord, meeting itself where its parts join."""
    assert mean_line.five_digit_joint(0.15) == pytest.approx(0.2025, abs=1e-3)
    cubic = mean_line.five_digit(0.3, 0.15)
    assert 6 * cubic.ahead.coef[3] == pytest.approx(15.957, rel=5e-3)
    for at, m, k1 in ((0.05, 0.0580, 361.4), (0.1, 0.1260, 51.64), (0.25, 0.3910, 3.230)):
        assert mean_line.five_digit_joint(at) == pytest.approx(m, abs=1e-3)
        assert 6 * mean_line.five_digit(0.3, at).ahead.coef[3] == pytest.approx(k1, rel=0.04)
    for line in (cubic, mean_line.four_digit(0.02, 0.4)):
        assert line.ahead(0.0) == 0.0
        assert line.behind(1.0) == pytest.approx(0.0, abs=1e-15)
        for k in range(line.order):
            assert line.ahead.deriv(k)(line.joint) == pytest.approx(
                line.behind.deriv(k)(line.joint), abs=1e-12
            )
        assert line.step() != 0.0


def test_oml_approximated_high_degree_cst():
    """A CST of degree 12 and one of 30 are fitted, past the degree FreeCAD holds, while a side
    within it stays exact."""
    for upper in ((0.2, *(0.1,) * 12), tuple(0.17 + 0.02 * math.sin(i) for i in range(31))):
        section = od.Cst(1.0, upper, (-0.1,) * 3)
        lower, spans = airfoil.surfaces(section)
        assert len(lower) == 1 and len(spans) > 1
        x = np.linspace(0.0, 1.0, FORMULA_SAMPLES) ** 2
        n = len(upper) - 1
        shape = sum(a * math.comb(n, i) * x**i * (1 - x) ** (n - i) for i, a in enumerate(upper))
        formula = np.column_stack([x, np.sqrt(x) * (1 - x) * shape])
        assert _farthest(_points(spans)[::11], formula) < DISTANCE


def test_oml_approximated_limit_follows_the_body():
    """The distance allowed is in proportion to the body, so the same section is fitted closer in a
    thin body than in a large ring."""
    (near,), (far,) = (
        {round(f["distance_mm"], 12) for f in airfoil.approximations(NACA_2412, size)[:1]}
        for size in (0.12, 3.0)
    )
    assert near <= DISTANCE * 0.12 * 1e3
    assert near < far <= DISTANCE * 3.0 * 1e3


@pytest.mark.parametrize("position", [0.2, 0.1])
def test_oml_approximated_corner_refused(position):
    """A mean line that turns hard ahead of the greatest thickness leaves a corner in each surface
    that the limits do not let a fit round (OQ-DES-OML85)."""
    with pytest.raises(ValueError, match="OML85"):
        airfoil.surfaces(od.Naca4Digit(1.0, 0.24, True, 0.06, position))


def test_oml_approximated_turns():
    """A rise no larger than the limit is not counted, and one larger is, once."""
    u = np.linspace(0.0, 1.0, 1001)
    rise = np.sin(2 * np.pi * u)
    assert [len(t) for t in approximate.turns(rise, 1e-3)] == [2, 1]
    wavy = rise + 3e-4 * np.sin(600 * u)
    assert [len(t) for t in approximate.turns(wavy, 1e-3)] == [2, 1]
    assert len(approximate.turns(wavy, 1e-6)[0]) > 2
