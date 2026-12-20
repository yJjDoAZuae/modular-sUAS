"""The Cobra's fitted surface (oml.md sections 3.5 and 3.11; IP-OML-72): the superellipse's caps, the
surfaces against the formula itself, and the FreeCAD solid built from them.

The fit checks itself while it is made. These tests measure its result again from the poles and knots
FreeCAD is given, with an evaluation of their own.
"""

import math
from dataclasses import replace

import numpy as np
import pytest
from conftest import requires_freecad
from oml import approximate as ap
from oml import cobra as cb
from oml import cobra_fit as cf
from oml import definition as od
from oml import net
from oml import superellipse as se
from test_oml_cobra import CASES, WIDE_AFT, _meridian_gap


def _powers(nose: float, aft: float | None = None) -> od.Cobra:
    """The tapered Cobra with one exponent at the nose and one at the aft end, or one for both."""
    aft = nose if aft is None else aft
    return replace(
        CASES["tapered"],
        nose_upper_power=nose,
        nose_lower_power=nose,
        aft_upper_power=aft,
        aft_lower_power=aft,
    )


def _halves(upper: float, lower: float) -> od.Cobra:
    """The tapered Cobra with one exponent in its upper half and another in its lower."""
    return replace(
        CASES["tapered"],
        nose_upper_power=upper,
        aft_upper_power=upper,
        nose_lower_power=lower,
        aft_lower_power=lower,
    )


#: A Cobra whose upper half is nearly as high aft as at the nose. The piece joining the nose to the
#: straight line is then shorter than the nose curve's cap, so it has to start on the cap: started on
#: the formula it left a step in curvature that grew with every round of refinement.
STARTS_IN_CAP = od.Cobra(
    1.742, 1.99, 1.016, 1.202, 0.598, 2.0, 4.88, 2.158, 1.21, 1.243, 0.682, 1.888639716452879, 5.88
)
#: A Cobra whose radii aft are close to the nose's. The joining piece again starts inside the cap, and
#: the end of the cap left before it was judged by the formula's curvature, which a cap does not have.
CAP_BEFORE_JOIN = od.Cobra(
    0.791, 1.723, 1.058, 1.284, 1.419, 1.911, 3.15, 1.753, 1.0229, 1.2602, 1.41906, 1.911, 3.15
)
#: A creased Cobra whose aft surfaces have so few pieces along that its volume was once taken from a
#: mesh, which took more than 4 GB.
CREASED_HALVES = od.Cobra(
    0.906, 2.0, 0.887, 1.335, 1.226, 2.605, 1.245, 0.791, 0.751, 1.213, 0.128, 2.605, 1.342
)
#: The Cobras that are built: every case the formula is checked on, with the creased one's blend from
#: 2 to 3 (OQ-DES-OML101) taken out, and sections of each kind.
BUILT = {
    **{k: v for k, v in CASES.items() if k != "creased"},
    "creased": replace(CASES["creased"], aft_upper_power=2.0, aft_lower_power=2.0),
    "wide aft": WIDE_AFT,
    "exponent 1": replace(_powers(1.0), x_power=1.0),
    "exponent 1.5": _powers(1.5),
    "exponent 10": replace(_powers(10.0), x_power=10.0),
    "1.5 to 2": _powers(1.5, 2.0),
    "3 to 2.5": _powers(3.0, 2.5),
    "starts in cap": STARTS_IN_CAP,
    "cap before join": CAP_BEFORE_JOIN,
    "1.5 over 3": _halves(1.5, 3.0),
    "2 over 5": _halves(2.0, 5.0),
    "creased, two exponents": CREASED_HALVES,
}
#: Exponents beside those where the section's curve changes kind.
EDGES = [1.0 + 1e-9, 2.0 - 1e-9, 2.0 + 1e-9, 3.0 - 1e-9]
#: Blends close to where they change kind, and across where a cap ends.
BLENDS = [(1.001, 1.99), (2.001, 3.0), (3.0, 2.01), (2.5, 10.0)]
#: The distance limit of section 3.5, with a tenth more for the test's own search for the nearest
#: point.
LIMIT = 1.1 * ap.DISTANCE_LIMIT


# --- the superellipse's caps -------------------------------------------------------------------


@pytest.mark.parametrize("p", [2.0 + 1e-9, 2.01, 2.05, 2.5, 2.99, 2.9999, 3.0, 3.5, 10.0])
def test_oml_superellipse_curvature_zero_on_axis(p):
    """Above an exponent of 2 the curvature on an axis is exactly 0, as the formula's is, and the
    height there is the formula's within 4e-7 of the half-width."""
    height, slope, second = se.half(p).jets(np.array([0.0]))
    assert second[0] == 0.0 and slope[0] == 0.0
    assert abs(height[0] - 1.0) < 4e-7


@pytest.mark.parametrize("p", [1.001, 1.5, 1.99, 2.0 + 1e-9, 2.05, 2.5, 2.9999])
def test_oml_superellipse_cap_meets_formula(p):
    """A cap meets the formula's height, slope and second derivative at its end, is continuous in its
    second derivative at its bend, and stays within the half of the distance limit it may take."""
    h = se.half(p)
    assert h.cap > 0.0
    ends = [h.cap] + ([h.bend * h.cap] if h.bend else [])
    for at in ends:
        near = np.array([at * (1.0 - 1e-9), at * (1.0 + 1e-9)])
        for k, values in enumerate(h.jets(near)):
            assert abs(values[1] - values[0]) < 1e-5 * max(1.0, abs(values[1])), k
    v = np.linspace(0.0, h.cap, 200)[1:]
    moved = np.abs(h.jets(v)[0] - se.formula_jets(p, v)[0]).max()
    assert moved <= se.CAP_SHARE * ap.DISTANCE_LIMIT * se.SIZE * 1.005


def test_oml_superellipse_kinds_without_cap():
    """An exponent of 1 is straight, 2 a circle, and from 3 up the formula is kept to the axis."""
    v = np.linspace(0.0, 0.7, 50)
    assert se.half(1.0).cap == se.half(2.0).cap == se.half(3.0).cap == 0.0
    assert np.allclose(se.half(1.0).jets(v)[0], 1.0 - v, atol=1e-15)
    assert np.allclose(se.half(2.0).jets(v)[0], np.sqrt(1.0 - v**2), atol=1e-15)
    assert se.half(2.0).jets(np.array([0.0]))[2][0] == -1.0


def test_oml_superellipse_bend_is_continuous_in_exponent():
    """The bend of a zero cap moves without a jump from 2 to 3, so that a blend of exponents has no
    step: between exponents 0.001 apart it moves by less than 0.002 of the cap."""
    bends = [se.half(float(p)).bend for p in np.arange(2.0005, 3.0, 0.001)]
    assert bends[0] == pytest.approx(se.LEAST_BEND, rel=1e-3)
    assert bends[-1] == pytest.approx(se.GRADUAL_BEND, rel=1e-3)
    assert np.abs(np.diff(bends)).max() < 2e-3


# --- the surfaces ------------------------------------------------------------------------------


def _basis(knots: np.ndarray, degree: int, at: float) -> np.ndarray:
    """Every B-spline basis function at one parameter, by Cox and de Boor's recurrence."""
    span = min(int(np.searchsorted(knots, at, side="right")) - 1, len(knots) - degree - 2)
    n = np.zeros(len(knots) - 1)
    n[span] = 1.0
    for d in range(1, degree + 1):
        for i in range(span - d, span + 1):
            left = knots[i + d] - knots[i]
            right = knots[i + d + 1] - knots[i + 1] if i + d + 1 < len(knots) else 0.0
            a = (at - knots[i]) / left * n[i] if left > 0.0 else 0.0
            b = (knots[i + d + 1] - at) / right * n[i + 1] if right > 0.0 else 0.0
            n[i] = a + b
    return n[: len(knots) - degree - 1]


def _points_m(spline: dict, along: int, across: int) -> np.ndarray:
    """Points of one of the surfaces FreeCAD is given, spread evenly over its parameters, in m."""
    poles, weights = np.array(spline["poles"]), np.array(spline["weights"])
    rows = []
    for knots, repeats, count in zip(
        spline["knots"], spline["repeats"], (along, across), strict=True
    ):
        full, degree = np.repeat(knots, repeats), repeats[0] - 1
        at = np.linspace(knots[0], knots[-1], count)
        rows.append(np.array([_basis(full, degree, float(t)) for t in at]))
    top = np.einsum("ai,bj,ijk,ij->abk", *rows, poles, weights)
    return top / np.einsum("ai,bj,ij->ab", *rows, weights)[..., None] / net.MM_PER_M


@pytest.mark.parametrize("name", BUILT)
def test_oml_cobra_fit_within_distance(name):
    """Every surface lies within 0.002 % of the body's size of the formula, measured from the poles
    FreeCAD is given."""
    f = cb.formula(BUILT[name])
    for spline in net.cobra_splines(BUILT[name]):
        for x, y, z in _points_m(spline, 41, 17).reshape(-1, 3):
            if math.hypot(y, z) > ap.DISTANCE_LIMIT * f.size_m():
                assert _meridian_gap(f, x, y, z) < LIMIT * f.size_m()


@pytest.mark.parametrize("name", BUILT)
def test_oml_cobra_fit_halves_meet_at_side(name):
    """The upper and lower surfaces have the same edge along the side, whatever their exponents: a
    cap below 2 stops short of the formula's half-width, and one above does not."""
    quarters = cf.fit(BUILT[name]).quarters
    size = cb.formula(BUILT[name]).size_m()
    for upper, lower in zip(quarters[::2], quarters[1::2], strict=True):
        assert np.array_equal(upper.along, lower.along)
        assert np.abs(upper.poles[:, 0] - lower.poles[:, 0]).max() < 1e-13 * size


@pytest.mark.parametrize("p", EDGES)
def test_oml_cobra_fit_beside_special_exponents(p):
    """An exponent as close as 1e-9 to one where the section changes kind is built as any other."""
    got = cf.fit(_powers(p))
    assert got.distance < ap.DISTANCE_LIMIT and got.curvature < ap.CURVATURE_LIMIT


@pytest.mark.parametrize("nose, aft", BLENDS)
def test_oml_cobra_fit_blends(nose, aft):
    """A blend of exponents that stays on one side of 2 is one surface within the limits."""
    got = cf.fit(_powers(nose, aft))
    assert len(got.quarters) == len(("upper", "lower"))
    assert got.distance < ap.DISTANCE_LIMIT and got.curvature < ap.CURVATURE_LIMIT


@pytest.mark.parametrize("name", ["tapered", "exponent 10", "3 to 2.5"])
def test_oml_cobra_fit_sections_flat_on_axes(name):
    """Above an exponent of 2 each section's curvature on the axes is 0: the last three poles at
    either end of every section are at one distance from the axis they end on."""
    size = cb.formula(BUILT[name]).size_m()
    for q in cf.fit(BUILT[name]).quarters:
        sides, tops = q.poles[:, :3, 1], q.poles[:, -3:, 2]
        assert np.ptp(sides, axis=1).max() < 1e-13 * size
        assert np.ptp(tops, axis=1).max() < 1e-13 * size


def test_oml_cobra_fit_exponent_2_is_exact():
    """With every section an ellipse the surface across is a rational conic, exact at every knot and
    pole: no distance is left but the outlines'."""
    for q in cf.fit(CASES["default"]).quarters:
        assert q.degree_across == 2
        assert np.array_equal(q.weights, cf.CONIC_WEIGHTS)


def test_oml_cobra_fit_keeps_crease():
    """Where an outline is creased at the nose's top the surface is two that meet there in one edge,
    and the outline's slope steps from the nose's to the aft line's."""
    c = BUILT["creased"]
    assert cb.formula(c).upper.creased
    quarters = cf.fit(c).quarters
    assert len(quarters) == 4
    nose, aft = quarters[0], quarters[2]
    assert np.allclose(nose.poles[-1], aft.poles[0], atol=1e-15)
    assert np.allclose(nose.poles[-1, :, 0], c.nose_x_radius_m)
    top = [q[1, -1] - q[0, -1] for q in (nose.poles[-2:], aft.poles[:2])]
    slopes = [d[2] / d[0] for d in top]
    assert slopes[0] == pytest.approx(0.0, abs=1e-9)
    assert slopes[1] == pytest.approx(
        (c.aft_upper_radius_m - c.nose_upper_radius_m) / c.aft_length_m
    )


@pytest.mark.parametrize(
    "nose, aft, named, not_named",
    [
        (2.0, 2.5, "OQ-DES-OML101", "OQ-DES-OML102"),
        (1.5, 3.0, "OQ-DES-OML101", "OQ-DES-OML102"),
        (3.0, 2.0, "OQ-DES-OML101", "OQ-DES-OML102"),
        (1.0, 1.5, "OQ-DES-OML102", "OQ-DES-OML101"),
        (1.0, 3.0, "OQ-DES-OML101", None),
    ],
)
def test_oml_cobra_fit_open_blends_name_question(nose, aft, named, not_named):
    """A blend of exponents on which the section's curve changes kind is refused, naming the question
    that decides how it is built."""
    with pytest.raises(cf.ExponentRefused, match=named) as refused:
        cf.fit(_powers(nose, aft))
    assert not_named is None or not_named not in str(refused.value)
    assert (nose == 1.0) == ("OQ-DES-OML102" in str(refused.value))


def test_oml_cobra_net_closes_aft_end_with_area_only():
    """A Cobra whose aft end has an area is closed there by a plane; one whose aft end is a point is
    closed already."""
    segment = od.Segment("C", (), (), None, 9, kind=CASES["default"], points_along=10)
    got = net.control_net(segment)
    c = CASES["default"]
    assert got["patches"] == []
    assert got["flat_ends"][0]["point"][0] == (c.nose_x_radius_m + c.aft_length_m) * net.MM_PER_M
    assert net.control_net(replace(segment, kind=CASES["pointed aft"]))["flat_ends"] == []


# --- the FreeCAD solid -------------------------------------------------------------------------


def _volume_m3(c: od.Cobra) -> float:
    """The formula's volume: the superellipses' areas, over the length, with the nose's stations
    crowded toward the tip."""
    f = cb.formula(c)
    nose, w = np.polynomial.legendre.leggauss(400)
    total = 0.0
    ends = sorted(
        {
            0.0,
            c.nose_x_radius_m,
            f.length_m,
            *(c.nose_x_radius_m + o.x0 for o in (f.waterline, f.upper, f.lower)),
        }
    )
    for a, b in zip(ends[:-1], ends[1:], strict=True):
        s = (nose + 1.0) / 2.0
        for at, weight in zip(a + (b - a) * s**2, w * s * (b - a), strict=True):
            wide, up, down, pu, pl = f.section(float(at))
            for high, p in ((up, pu), (down, pl)):
                quarter = math.gamma(1.0 + 1.0 / p) ** 2 / math.gamma(1.0 + 2.0 / p)
                total += float(weight) * 2.0 * wide * high * quarter
    return total


@requires_freecad
@pytest.mark.parametrize("name", BUILT)
def test_oml_cobra_solid_is_formula(fc, name):
    """FreeCAD's Cobra is one valid closed solid of the fitted surfaces and an aft face, whose
    points lie on the formula within the distance limit and whose volume and extent are the
    formula's (oml.md section 3.11)."""
    c = BUILT[name]
    f = cb.formula(c)
    solid = fc.module("oml_solid")
    segment = od.Segment("C", (), (), None, 33, kind=c, points_along=25)
    built = solid.build(net.control_net(segment))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    surfaces, ends = len(net.cobra_splines(c)), 0 if name == "pointed aft" else 1
    assert (s["faces"], s["planar_faces"]) == (surfaces + ends, s["planar_faces"])
    size = f.size_m()
    assert s["volume_mm3"] == pytest.approx(_volume_m3(c) * net.MM_PER_M**3, rel=1e-4)
    box = np.array(s["bound_box_mm"]) / net.MM_PER_M
    xs = np.linspace(0.0, f.length_m, 2001)
    wide, up, down = (max(f.section(float(x))[k] for x in xs) for k in range(3))
    expected = [0.0, -wide, -down, f.length_m, wide, up]
    assert np.allclose(box, expected, atol=LIMIT * size)
    for x, y, z in np.array(solid.surface_points(built, 12)) / net.MM_PER_M:
        if x < f.length_m - LIMIT * size and math.hypot(y, z) > LIMIT * size:
            assert _meridian_gap(f, x, y, z) < LIMIT * size


@requires_freecad
def test_oml_cobra_trimmed_volume(fc):
    """The volume of a Cobra whose fitted surfaces a cut has trimmed is half the whole's when the cut
    takes away the half on one side of its mirror plane."""
    c = CREASED_HALVES
    solid = fc.module("oml_solid")
    segment = od.Segment("C", (), (), None, 33, kind=c, points_along=25)
    built = solid.build(net.control_net(segment))
    far_mm = 2.0 * cb.formula(c).size_m() * net.MM_PER_M
    corner = fc.module("FreeCAD").Vector(-far_mm, 0.0, -far_mm)
    box = fc.module("Part").makeBox(3.0 * far_mm, far_mm, 2.0 * far_mm, corner)
    half = solid.summary(built.cut(box))["volume_mm3"]
    assert half == pytest.approx(solid.summary(built)["volume_mm3"] / 2.0, rel=4e-4)
