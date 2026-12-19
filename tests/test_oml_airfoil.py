"""Airfoil sections built from their published formulas (oml.md section 3.10; IP-OML-48, 52).

Each surface is a polynomial in s, where x = s^2 along the chord, so its Bezier spans are measured
against the formula itself, evaluated here from the NACA reports' equations apart from the code's
own. OpenVSP's curve of the same parameters passes through points of its own version, so it is
measured against the agreement oml50_naca_published.csv records.
"""

import math
from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import airfoil, net, revolved, vsp_io
from oml import definition as od

#: How closely the built spans match the formula, as a fraction of the chord.
FORMULA = 1e-12
#: How closely FreeCAD's integrated volume matches the outline's integral, relative.
VOLUME_RELATIVE = 1e-9
#: Points along each span, and around OpenVSP's section.
SAMPLES = 400
VSP_SAMPLES = 161

NACA_0012 = od.Naca4Digit(0.5, 0.12, False)
SHARP_0012 = od.Naca4Digit(0.5, 0.12, True)
MODIFIED = od.Naca4DigitModified(0.5, 0.12, 0.4, 6.0, False)
#: A position the reports do not tabulate, and an index between whole numbers: OpenVSP's extensions.
EXTENDED = od.Naca4DigitModified(2.0, 0.15, 0.35, 8.5, True)
CST = od.Cst(1.5, (0.17, 0.157, 0.162, 0.2), (-0.15, -0.1, 0.05))
#: The highest degree FreeCAD holds exactly, upside down.
CST_11 = od.Cst(
    1.0,
    tuple(0.17 - 0.005 * i for i in range(12)),
    tuple(-0.1 - 0.003 * i for i in range(12)),
    True,
)
WEDGE = od.Wedge(1.0, 0.1, 0.3, 0.2, 0.4, 0.0, 0.02, (1.2, 2.9, 3.5), True)
#: Each section, with how far OpenVSP's curve may lie from it over the chord. The tabulated modified
#: forms differ by OpenVSP's fit to the slope at the trailing edge, and the CST's nose by the 101
#: points OpenVSP joins.
SECTIONS = {
    "naca_0012": (NACA_0012, 2e-6),
    "sharp_0012": (SHARP_0012, 2e-6),
    "modified": (MODIFIED, 6e-5),
    "extended": (EXTENDED, 2e-6),
    "index_9": (od.Naca4DigitModified(2.0, 0.15, 0.35, 9.0, True), 5e-6),
    "index_0": (od.Naca4DigitModified(2.0, 0.15, 0.35, 0.0, True), 4e-6),
    "five_digit": (od.Naca5Digit(1.0, 0.2, True), 2e-6),
    "five_digit_modified": (od.Naca5DigitModified(1.0, 0.2, 0.3, 4.0, False), 1e-4),
    "sixteen": (od.Naca16Series(1.0, 0.12, False), 3e-5),
    "six_64_012": (od.Naca6Series(0.5, "64", 0.12, 0.0, 1.0, od.Curve.OPENVSP), 6e-5),
    "six_66_cambered": (
        od.Naca6Series(1.0, "66", 0.21, 0.6, 0.0, od.Curve.OPENVSP, None, None, True),
        2e-4,
    ),
    "six_65a": (od.Naca6Series(1.0, "65A", 0.1, 0.0, None, od.Curve.OPENVSP), 2.5e-4),
    "cst": (CST, 1e-5),
    "cst_11": (CST_11, 3e-5),
    "cst_level_nose": (od.Cst(1.0, (0.0, 0.0, 0.2), (-0.2, -0.1, -0.1)), 1e-5),
    "naca_2412": (od.Naca4Digit(1.0, 0.12, True, 0.02, 0.4), 6e-5),
    "naca_23012": (od.Naca5Digit(2.0, 0.12, True, 0.3, 0.15, True), 6e-5),
    "modified_2412": (od.Naca4DigitModified(1.0, 0.12, 0.35, 6.0, True, 0.02, 0.4), 6e-5),
    "modified_23012": (od.Naca5DigitModified(1.0, 0.12, 0.35, 6.0, True, 0.3, 0.15), 6e-5),
    "cst_12": (od.Cst(1.0, (0.2, *(0.1,) * 12), (-0.1,) * 13), 6e-5),
    "biconvex": (od.Biconvex(1.0, 0.1), 2e-6),
    "wedge": (WEDGE, FORMULA),
}
#: Sections whose formula has an infinite curvature, which the file and OpenVSP hold and nothing
#: builds while how they are fitted is open, with the question that asks it.
INFINITE = {
    "naca_16_212": (od.Naca16Series(1.0, 0.12, True, 0.2), "OML84"),
    "karman_trefftz": (od.KarmanTrefftz(1.0, 0.1, 0.1, math.radians(10.0), True), "OML86"),
}


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _points(poles: np.ndarray, samples: int = SAMPLES) -> np.ndarray:
    n = len(poles) - 1
    u = np.linspace(0.0, 1.0, samples)
    basis = [math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)]
    return np.array(basis).T @ poles


def _upper(section: od.Airfoil) -> np.ndarray:
    """The upper surface's points, (x, z) over the chord."""
    _lower, upper = airfoil.surfaces(section)
    return np.concatenate([_points(p) for p in upper]) / section.chord_m


def test_oml_airfoil_four_digit_is_published_form():
    """The NACA 0012 is the reports' equation, and its tabulated ordinates and nose radius."""
    x, z = _upper(NACA_0012).T
    form = 0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1015 * x**4
    assert z == pytest.approx(0.6 * form, abs=FORMULA)
    # Report 824's ordinates of the 0012, in percent
    for at, ordinate in ((1.25, 1.894), (10, 4.683), (30, 6.002), (60, 4.563), (100, 0.126)):
        assert 100 * np.interp(at / 100, x, z) == pytest.approx(ordinate, abs=6e-4)
    # its nose radius is 1.58 % of the chord: z^2 / 2 x close to the nose
    near = 1
    assert z[near] ** 2 / (2 * x[near]) == pytest.approx(0.0158, rel=0.01)


def test_oml_airfoil_modified_form_meets_the_reports_conditions():
    """The modified form's own conditions: its nose radius 1.1019 (t I / 6)^2, its maximum half the
    thickness at the stated position, level there with one curvature from both sides, and the
    reports' half-thickness and slope at the trailing edge."""
    t, m = MODIFIED.thickness, MODIFIED.thickness_position
    (a0, a1, a2, a3), (d0, d1, d2, d3) = airfoil.modified_coefficients(m, 6.0, False)
    scale = t / airfoil.REFERENCE_THICKNESS
    assert (scale * a0) ** 2 / 2 == pytest.approx(1.1019 * t**2)
    assert (scale * d0, d1) == pytest.approx((0.01 * t, 0.315))
    back = 1 - m
    assert a0 * math.sqrt(m) + a1 * m + a2 * m**2 + a3 * m**3 == pytest.approx(0.1)
    assert d0 + d1 * back + d2 * back**2 + d3 * back**3 == pytest.approx(0.1)
    assert a0 / (2 * math.sqrt(m)) + a1 + 2 * a2 * m + 3 * a3 * m**2 == pytest.approx(0, abs=1e-12)
    assert d1 + 2 * d2 * back + 3 * d3 * back**2 == pytest.approx(0, abs=1e-12)
    assert -a0 / (4 * m**1.5) + 2 * a2 + 6 * a3 * m == pytest.approx(2 * d2 + 6 * d3 * back)
    x, z = _upper(MODIFIED).T
    ahead = a0 * np.sqrt(x) + a1 * x + a2 * x**2 + a3 * x**3
    behind = d0 + d1 * (1 - x) + d2 * (1 - x) ** 2 + d3 * (1 - x) ** 3
    assert z == pytest.approx(scale * np.where(x < m, ahead, behind), abs=FORMULA)


def test_oml_airfoil_sixteen_series_is_modified_form():
    """The 16-series is the modified form of index 4 with its maximum at half the chord."""
    sixteen = airfoil.surfaces(od.Naca16Series(1.0, 0.12, False))
    modified = airfoil.surfaces(od.Naca4DigitModified(1.0, 0.12, 0.5, 4.0, False))
    for a, b in zip(sixteen, modified, strict=True):
        assert all(np.array_equal(p, q) for p, q in zip(a, b, strict=True))


def test_oml_airfoil_cst_is_its_formula():
    """A CST surface is x^(1/2) (1 - x) times its Bernstein sum, up to the highest exact degree."""
    for section in (CST, CST_11):
        coefficients = section.upper if not section.inverted else [-a for a in section.lower]
        x, z = _upper(section).T
        n = len(coefficients) - 1
        shape = sum(
            a * math.comb(n, i) * x**i * (1 - x) ** (n - i) for i, a in enumerate(coefficients)
        )
        assert z == pytest.approx(np.sqrt(x) * (1 - x) * shape, abs=FORMULA)


@pytest.mark.parametrize("name", INFINITE)
def test_oml_airfoil_infinite_curvature_refused_when_built(name):
    section, question = INFINITE[name]
    with pytest.raises(ValueError, match=question):
        airfoil.surfaces(section)


def test_oml_airfoil_biconvex_and_wedge_are_their_formulas():
    x, z = _upper(od.Biconvex(2.0, 0.1)).T
    assert z == pytest.approx(0.2 * x * (1 - x), abs=FORMULA)
    lower, upper = airfoil.surfaces(WEDGE)
    # upside down, so its upper surface is the lower one's mirror image
    assert np.array([p[0] for p in upper] + [upper[-1][1]]) == pytest.approx(
        np.array([[0, 0], [0.2, 0.03], [1, 0]]), abs=FORMULA
    )
    assert np.array([p[0] for p in lower] + [lower[-1][1]]) == pytest.approx(
        np.array([[0, 0], [0.3, -0.07], [0.7, -0.07], [1, 0]]), abs=FORMULA
    )


def _segment(section: od.Airfoil, ring: bool) -> od.Segment:
    kind = (
        od.Revolved(od.RevolvedMode.FLOW_THROUGH, section, 3.0 * section.chord_m, 0.2)
        if ring
        else od.Revolved(od.RevolvedMode.UPPER, section)
    )
    return od.Segment("S", (), (), None, 33, kind=kind, points_along=41)


@pytest.mark.parametrize("name", SECTIONS)
def test_oml_airfoil_is_openvsp_curve_and_round_trips(vsp, tmp_path: Path, name):
    """Each type goes to OpenVSP as its own type and comes back with the same parameters, and
    OpenVSP's curve lies on the section within the agreement recorded for it."""
    section, allowed = SECTIONS[name]
    segment = _segment(section, ring=True)
    vsp_io.export(vsp, od.Definition("S", (segment,), None), tmp_path / "s.vsp3")
    geom = vsp_io.find_geom(vsp, "S")
    assert vsp_io.import_segment(vsp, geom, ()).kind.section == section
    ours = np.concatenate(
        [_points(s.poles, 4 * SAMPLES) for s in revolved.outline(segment.kind, "S")]
    )
    a, d = ours[:-1], np.diff(ours, axis=0)
    squared = np.maximum((d**2).sum(axis=1), np.finfo(float).tiny)
    worst = 0.0
    for w in np.linspace(0.0, 1.0, VSP_SAMPLES):
        p = vsp.CompPnt01(geom, 0, 0.0, float(w))
        q = np.array([p.x(), math.hypot(p.y(), p.z())])
        t = np.clip(((q - a) * d).sum(axis=1) / squared, 0.0, 1.0)
        worst = max(worst, float(np.hypot(*(a + t[:, None] * d - q).T).min()))
    assert worst / section.chord_m < allowed


@pytest.mark.parametrize("name", INFINITE)
def test_oml_airfoil_infinite_curvature_still_round_trips(vsp, tmp_path: Path, name):
    """What nothing builds yet the file and OpenVSP still hold, every parameter."""
    section, _question = INFINITE[name]
    definition = od.Definition("S", (_segment(section, ring=True),), None)
    assert od.parse(od.dumps(definition), "s.toml") == definition
    vsp_io.export(vsp, definition, tmp_path / "s.vsp3")
    assert vsp_io.import_segment(vsp, vsp_io.find_geom(vsp, "S"), ()).kind.section == section


@pytest.mark.parametrize(
    ("shape", "parms", "named"),
    [
        ("XS_FOUR_SERIES", {"Camber": 0.09, "CamberLoc": 0.4}, "Camber is 0.09"),
        ("XS_FOUR_DIGIT_MOD", {"Camber": 0.09, "CamberLoc": 0.4}, "Camber is 0.09"),
        ("XS_FIVE_DIGIT", {"IdealCl": 0.3, "CamberLoc": 0.0}, "CamberLoc is 0.0"),
        ("XS_FIVE_DIGIT_MOD", {"IdealCl": 0.3, "CamberLoc": 0.423}, "CamberLoc is 0.423"),
    ],
)
def test_oml_airfoil_import_mean_line_at_its_limit_refused(vsp, shape, parms, named):
    """At the ends of its ranges OpenVSP draws no camber, or a line its equations do not give: the
    model is refused naming the parameter, not read as an airfoil OpenVSP does not show."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("BODYOFREVOLUTION")
    vsp.Update()
    vsp.ChangeBORXSecShape(geom, getattr(vsp, shape))
    vsp.Update()
    for parm, value in parms.items():
        vsp.SetParmVal(vsp.FindParm(geom, parm, vsp_io.XSEC_CURVE), value)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match=named):
        vsp_io.import_segment(vsp, geom, ())


@pytest.mark.parametrize("name", SECTIONS)
def test_oml_airfoil_reads_and_round_trips(name):
    definition = od.Definition("S", (_segment(SECTIONS[name][0], ring=True),), None)
    assert od.parse(od.dumps(definition), "s.toml") == definition


def test_oml_airfoil_file_says_what_is_openvsps():
    """The file marks each choice the NACA reports do not make (OQ-DES-OML50), and a form wholly
    theirs carries no mark."""

    def marks(section: od.Airfoil) -> list[str]:
        text = od.dumps(od.Definition("S", (_segment(section, ring=True),), None))
        return [line for line in text.splitlines() if line.startswith("# OpenVSP's")]

    assert len(marks(EXTENDED)) == 3
    assert len(marks(SHARP_0012)) == 1
    assert marks(NACA_0012) == marks(MODIFIED) == marks(CST) == []


SIX = od.Naca6Series(1.0, "64", 0.12, 0.2, 0.5, od.Curve.SPLINE)
FAIRED = od.Naca6Series(1.0, "64", 0.12, 0.2, 0.5, od.Curve.FAIRING, distance=1e-4)
FITTED = od.Naca6Series(1.0, "65A", 0.12, 0.0, None, od.Curve.CST, degree=10)


@pytest.mark.parametrize("section", [SIX, FAIRED, FITTED])
def test_oml_airfoil_six_series_is_its_points_joined(section):
    """A 6-series section is the curve it names through the routine's points, as near them as that
    curve is to pass, and comes back from OpenVSP and the file as each can hold it."""
    for side, points in zip(
        airfoil.surfaces(section), airfoil.six_series_points(section), strict=True
    ):
        ends = np.array([side[0][0], *(s[-1] for s in side)])
        assert ends[[0, -1]] == pytest.approx(points[[0, -1]], abs=FORMULA)
        if section.curve is not od.Curve.CST:
            off = np.hypot(*(ends - points).T).max()
            assert off <= (section.distance or FORMULA)
    text = od.dumps(od.Definition("S", (_segment(section, ring=True),), None))
    assert od.parse(text, "s.toml").segments[0].kind.section == section


def test_oml_airfoil_six_series_comes_back_with_openvsps_curve(vsp, tmp_path: Path):
    """OpenVSP has no name for a curve, so a spline's section comes back with every parameter and the
    curve OpenVSP draws."""
    vsp_io.export(vsp, od.Definition("S", (_segment(SIX, ring=True),), None), tmp_path / "s.vsp3")
    back = vsp_io.import_segment(vsp, vsp_io.find_geom(vsp, "S"), ()).kind.section
    assert back == od.Naca6Series(1.0, "64", 0.12, 0.2, 0.5, od.Curve.OPENVSP)


def test_oml_airfoil_six_a_cambered_refused_when_built():
    """A cambered 6A section is read, and refused when built while its mean line is open."""
    section = od.Naca6Series(1.0, "64A", 0.1, 0.2, None, od.Curve.SPLINE)
    with pytest.raises(ValueError, match="OML81"):
        airfoil.surfaces(section)


FILE = """format = 1
name = "S"

[[segment]]
name = "S"

[segment.tessellation]
points_round = 33
points_along = 41

[segment.revolved]
mode = "upper"

[segment.revolved.section]
"""
SIX_TEXT = """type = "naca_6_series"
chord_m = 1.0
series = "64"
thickness = 0.12
lift_coefficient = 0.2
uniform_load_to = 0.5
curve = "spline\""""


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ('type = "naca_4_digit"\nchord_m = 1.0\nthickness = 0.12', "sharp_trailing_edge"),
        (
            'type = "naca_4_digit"\nchord_m = 1.0\nthickness = 0.0\nsharp_trailing_edge = true',
            "thickness",
        ),
        (
            'type = "naca_4_digit"\nchord_m = 1.0\nthickness = 0.1\nsharp_trailing_edge = true\n'
            "camber = 0.02",
            "camber_position",
        ),
        *(
            (f'type = "{kind}"\nchord_m = 1.0\nthickness = 0.1\nsharp_trailing_edge = true\n{t}', f)
            for kind, t, f in (
                ("naca_4_digit", "camber = 0.09\ncamber_position = 0.4", "camber"),
                ("naca_4_digit", "camber = 0.02\ncamber_position = 0.95", "camber_position"),
                ("naca_4_digit", "camber_position = 0.4", "camber_position"),
                ("naca_4_digit", "lift_coefficient = 0.3", "lift_coefficient"),
                ("naca_5_digit", "lift_coefficient = 1.1", "lift_coefficient"),
                (
                    "naca_5_digit",
                    "lift_coefficient = 0.3\ncamber_position = 0.43",
                    "camber_position",
                ),
                (
                    "naca_16_series",
                    "lift_coefficient = 0.3\ncamber_position = 0.4",
                    "camber_position",
                ),
            )
        ),
        (
            'type = "karman_trefftz"\nchord_m = 1.0\nepsilon = 0.1\nkappa = 6.0\n'
            "trailing_edge_angle_rad = 0.1",
            "kappa",
        ),
        (
            'type = "naca_4_digit_modified"\nchord_m = 1.0\nthickness = 0.1\n'
            "sharp_trailing_edge = true\nthickness_position = 0.7\nleading_edge_index = 6.0",
            "thickness_position",
        ),
        (SIX_TEXT.replace('"64"', '"62"'), "series"),
        (SIX_TEXT.replace('"64"', '"64A"'), "uniform_load_to"),
        (SIX_TEXT.replace("uniform_load_to = 0.5\n", ""), "uniform_load_to"),
        (SIX_TEXT.replace("thickness = 0.12", "thickness = 0.6"), "thickness"),
        (SIX_TEXT.replace('curve = "spline"', ""), "curve"),
        (SIX_TEXT.replace('"spline"', '"smooth"'), "curve"),
        (SIX_TEXT.replace('"spline"', '"fairing"'), "distance"),
        (SIX_TEXT.replace('"spline"', '"cst"'), "degree"),
        (SIX_TEXT.replace('"spline"', '"cst"\ndegree = 12'), "degree"),
        (SIX_TEXT + "\ndegree = 6", "degree"),
        ('type = "cst_airfoil"\nchord_m = 1.0\nupper = [0.1, 0.1]\nlower = [0.1, 0.1]', "upper"),
        (
            'type = "wedge"\nchord_m = 1.0\nthickness = 0.1\nupper_position = 0.5\n'
            "lower_position = 0.5\nupper_flat = 0.6",
            "upper_flat",
        ),
        (
            'type = "wedge"\nchord_m = 1.0\nthickness = 0.1\nupper_position = 0.5\n'
            "lower_position = 0.5\nupper_flat = 0.0005",
            "upper_flat",
        ),
        (
            'type = "wedge"\nchord_m = 1.0\nthickness = 0.1\nupper_position = 0.5\n'
            "lower_position = 0.5\ncorner_t = [2.5, 3.0]",
            "corner_t",
        ),
    ],
)
def test_oml_airfoil_refused(text, field):
    """Each key out of its range, missing or unknown is refused naming it."""
    with pytest.raises(od.DefinitionError, match=f"section.{field}"):
        od.parse(FILE + text + "\n", "s.toml")


def test_oml_airfoil_half_on_the_axis_refused():
    """Half a section with no height lies wholly on the axis and makes no body (OQ-DES-OML80)."""
    flat = od.Cst(1.0, (0.0, 0.0, 0.0), (-0.2, -0.1, -0.1))
    with pytest.raises(ValueError, match="OML80"):
        revolved.outline(_segment(flat, ring=False).kind, "S")


@requires_freecad
def test_oml_airfoil_solids_exact(fc):
    """Each section FreeCAD revolves, sharp or blunt, is one valid solid of the volume its outline
    sweeps, pi times the integral of r^2 dx around it."""
    solid = fc.module("oml_solid")
    nodes, weights = np.polynomial.legendre.leggauss(80)
    u = (nodes + 1) / 2
    for name, (section, _) in SECTIONS.items():
        for ring in (False, True):
            segment = _segment(section, ring)
            try:
                spans = revolved.outline(segment.kind, "S")
            except ValueError:
                # half of a blunt trailing edge ends off the axis, and an inverted cambered
                # section's upper surface crosses it (OQ-DES-OML80)
                assert not ring, name
                crosses = name in ("six_66_cambered", "naca_23012")
                assert crosses or not section.sharp_trailing_edge, name
                continue
            exact_m3 = 0.0
            for span in spans:
                n = len(span.poles) - 1
                basis = [math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)]
                x = np.polynomial.Polynomial.fit(u, np.array(basis).T @ span.poles[:, 0], n).deriv()
                r = np.array(basis).T @ span.poles[:, 1]
                exact_m3 += math.pi * float(weights / 2 @ (r**2 * x(u)))
            s = solid.summary(solid.build(net.control_net(segment)))
            assert s["valid"] and s["closed"] and s["solids"] == 1, (name, ring)
            assert s["volume_mm3"] == pytest.approx(
                abs(exact_m3) * net.MM_PER_M**3, rel=VOLUME_RELATIVE
            ), (name, ring)
