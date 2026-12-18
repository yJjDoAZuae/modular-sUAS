"""Airfoils given as tables of coordinates (oml.md section 3.10; IP-OML-87): reading the two layouts
databases publish, and the four curves a section may name, on three of OpenVSP's example tables.
"""

import math

import numpy as np
import oml_export
import pytest
from oml import airfoil
from oml import airfoil_table as at
from oml import definition as od

#: OpenVSP's curve is ours but for the cubics it redraws its own with, to this much of the chord.
OPENVSP = 3e-6
#: Rounding, on values near 1 and on a curvature near 100.
ROUNDING = 1e-12
CURVATURE = 1e-8
FILES = ("n0012.dat", "clarky_Lednicer.dat", "e205_Selig.dat")


@pytest.fixture(scope="module")
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


@pytest.fixture(scope="module")
def tables():
    _, root = oml_export.import_vsp()
    return {f: at.read((root.parent / "airfoil" / f).read_text(), f) for f in FILES}


def _derivatives(poles: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, ...]:
    """Points, and first and second derivatives, along a Bezier span."""

    def at_u(q: np.ndarray) -> np.ndarray:
        n = len(q) - 1
        return np.array([math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)]).T @ q

    n = len(poles) - 1
    return (
        at_u(poles),
        at_u(n * np.diff(poles, axis=0)),
        at_u(n * (n - 1) * np.diff(poles, 2, axis=0)),
    )


def _curvature(poles: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p, d, e = _derivatives(poles, u)
    return p, (d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]) / np.hypot(*d.T) ** 3


def _extrema(spans: list[np.ndarray], samples: int) -> int:
    """The local extrema of curvature between 0.5 % and 99 % of the chord."""
    found = [_curvature(s, np.linspace(0, 1, samples)) for s in spans]
    x, k = np.concatenate([p for p, _ in found])[:, 0], np.concatenate([k for _, k in found])
    k = k[(x > 0.005) & (x < 0.99)]
    steps = np.diff(k)
    steps = steps[np.abs(steps) > 1e-9 * np.abs(k).max()]
    return int((np.sign(steps[1:]) != np.sign(steps[:-1])).sum())


def _loop(surfaces: at.Surfaces) -> list[np.ndarray]:
    lower, upper = surfaces
    return [s[::-1] for s in lower[::-1]] + upper


def _cst(table: at.Table, degree: int) -> at.Surfaces:
    return airfoil.through(table, od.Curve.CST, None, degree)


def _points(surfaces: at.Surfaces) -> tuple[np.ndarray, np.ndarray]:
    """The ends of each surface's spans, the curve's points at the table's."""
    lower, upper = (np.array([side[0][0], *(s[-1] for s in side)]) for side in surfaces)
    return lower, upper


def _continuous_curvature(surfaces: at.Surfaces) -> None:
    """Every two spans around the section, at the nose too, meet with one direction and curvature."""
    ends = [_derivatives(s, np.array([0.0, 1.0])) for s in _loop(surfaces)]
    curvature = [_curvature(s, np.array([0.0, 1.0]))[1] for s in _loop(surfaces)]
    for (p, d, _), (q, e, _), k, m in zip(
        ends[:-1], ends[1:], curvature[:-1], curvature[1:], strict=True
    ):
        assert p[1] == pytest.approx(q[0], abs=ROUNDING)
        a, b = d[1] / np.hypot(*d[1]), e[0] / np.hypot(*e[0])
        assert a == pytest.approx(b, abs=CURVATURE)
        assert k[1] == pytest.approx(m[0], abs=CURVATURE, rel=CURVATURE)


SELIG = "NAME\n1.0 0.01\n0.5 0.06\n0.0 0.0\n0.4 -0.05\n1.0 -0.01\n"
LEDNICER = "NAME\n3. 3.\n\n0.0 0.0\n0.5 0.06\n1.0 0.01\n\n0.0 0.0\n0.4 -0.05\n1.0 -0.01\n"


def test_oml_airfoil_table_reads_both_layouts():
    """The same airfoil in a Selig and in a Lednicer file is the same table."""
    for text in (SELIG, LEDNICER):
        lower, upper = at.read(text, "a.dat")
        assert lower.tolist() == [[0.0, 0.0], [0.4, -0.05], [1.0, -0.01]]
        assert upper.tolist() == [[0.0, 0.0], [0.5, 0.06], [1.0, 0.01]]


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("NAME\n", "no points"),
        (SELIG.replace("0.5 0.06", "0.5 x"), "line 3"),
        (SELIG.replace("0.5 0.06", "0.5 nan"), "line 3"),
        (LEDNICER.replace("3. 3.", "4. 3."), "holds 6"),
        (SELIG.replace("0.5 0.06\n", ""), "fewer than 3"),
        (SELIG.replace("0.5 0.06", "0.5 4.0"), "past 3"),
        (SELIG.replace("0.5 0.06", "0.5 0.06\n0.5 0.06"), "twice"),
        (LEDNICER.replace("\n\n0.0 0.0\n0.4", "\n\n0.0 0.001\n0.4"), "one leading edge"),
    ],
)
def test_oml_airfoil_table_refused(text, says):
    """A file that is not a table, or one no curve can be drawn through, is refused naming it."""
    with pytest.raises(ValueError, match=f"a.dat.*{says}"):
        at.read(text, "a.dat")


@pytest.mark.parametrize("name", FILES)
def test_oml_airfoil_table_openvsp_curve_is_openvsps(vsp, tables, name):
    """OpenVSP's curve through each table, whose slope at a point is the parabola's through it and
    its neighbors, and whose ends are the parabola's at the last point."""
    lower, upper = tables[name]
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("BODYOFREVOLUTION")
    vsp.ChangeBORXSecShape(geom, vsp.XS_FILE_AIRFOIL)
    vsp.Update()
    sides = [[vsp.vec3d(float(x), float(z), 0.0) for x, z in side] for side in (upper, lower)]
    vsp.SetBORAirfoilPnts(geom, *sides)
    for parm, value in (("Mode", vsp.BOR_FLOWTHROUGH), ("Diameter", 10.0), ("Angle", 0.0)):
        vsp.SetParmVal(vsp.FindParm(geom, parm, "Design"), value)
    vsp.Update()
    u = np.linspace(0, 1, 200)
    ours = np.concatenate([_derivatives(s, u)[0] for s in _loop(at.openvsp_curve(tables[name]))])
    starts, steps = ours[:-1], np.diff(ours, axis=0)
    squares = np.maximum((steps**2).sum(axis=1), 1e-300)
    for w in np.linspace(0, 1, 801):
        p = vsp.CompPnt01(geom, 0, 0.0, float(w))
        point = np.array([p.x(), math.hypot(p.y(), p.z()) - 5])
        if point[0] > 1 - 1e-6:  # on the line OpenVSP closes a blunt trailing edge with
            continue
        t = np.clip(((point - starts) * steps).sum(axis=1) / squares, 0, 1)
        assert np.hypot(*(starts + t[:, None] * steps - point).T).min() < OPENVSP, w


@pytest.mark.parametrize("name", FILES)
def test_oml_airfoil_table_spline_passes_with_one_curvature(tables, name):
    """The spline goes through every point, its curvature continuous around the nose as elsewhere
    and 0 at the trailing edge."""
    surfaces = at.spline(tables[name])
    for found, wanted in zip(_points(surfaces), tables[name], strict=True):
        assert found == pytest.approx(wanted, abs=ROUNDING)
    _continuous_curvature(surfaces)
    for side in surfaces:
        assert _curvature(side[-1], np.array([1.0]))[1] == pytest.approx(0, abs=CURVATURE)


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("distance", [1e-5, 1e-4, 1e-3])
def test_oml_airfoil_table_fairing_keeps_its_distance(tables, name, distance):
    """The fairing keeps every point within its distance, uses all of it, holds the ends and the
    leading edge, and has one curvature everywhere."""
    surfaces = at.fairing(tables[name], distance)
    off = [np.hypot(*(a - b).T) for a, b in zip(_points(surfaces), tables[name], strict=True)]
    assert 0.99 * distance < max(d.max() for d in off) <= distance
    assert all(d[0] == d[-1] == 0 for d in off)
    _continuous_curvature(surfaces)


def test_oml_airfoil_table_waviness(tables):
    """The curvature extrema of each curve through the NACA 0012's table, whose shape has 1, and the
    curvature of its nose, which the exact shape's radius of 1.1019 t^2 makes 63.0."""
    exact = 1 / (1.1019 * 0.12**2)
    table = tables["n0012.dat"]
    for surfaces, extrema, nose in (
        (at.spline(table), 10, 0.03),
        (at.fairing(table, 1e-5), 7, 0.05),
        (at.fairing(table, 1e-4), 3, 0.04),
        (at.fairing(table, 1e-3), 1, 0.01),
        (_cst(table, 6), 1, 0.08),
        (_cst(table, 10), 3, 0.05),
    ):
        for side in surfaces:
            assert _extrema(side, 60001 if len(side) == 1 else 1500) == extrema
            assert abs(_curvature(side[0], np.array([0.0]))[1][0]) == pytest.approx(exact, rel=nose)
    assert _extrema(at.openvsp_curve(table)[1], 1500) > 80


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("degree", [6, 10])
def test_oml_airfoil_table_cst_fit(tables, name, degree):
    """The CST fit is one curve a surface, from the leading edge to the trailing edge's points, both
    of one nose radius, and reproduces a table made from a CST airfoil."""
    surfaces = _cst(tables[name], degree)
    for side, points in zip(surfaces, tables[name], strict=True):
        assert len(side) == 1 and len(side[0]) == 2 * degree + 4
        assert side[0][0] == pytest.approx(points[0], abs=ROUNDING)
        assert np.array_equal(side[0][-1], points[-1])
    _continuous_curvature(surfaces)
    made = tuple(
        np.array([_derivatives(side[0], np.array([u]))[0][0] for u in np.linspace(0, 1, 40)])
        for side in surfaces
    )
    for side, again in zip(surfaces, _cst(made, degree), strict=True):
        assert again[0] == pytest.approx(side[0], abs=1e-9)


def test_oml_airfoil_table_cst_fit_needs_points(tables):
    """A degree with more coefficients than the points settle is refused."""
    lower, upper = tables["e205_Selig.dat"]
    with pytest.raises(ValueError, match="needs 8 points"):
        _cst((lower[[0, 5, 9, 15, 20, 29]], upper), 6)
