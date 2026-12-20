"""The Cobra (oml.md section 3.11; IP-OML-55): OpenVSP's Cobra held as its formula, read from and
written to the definition and OpenVSP's own component.

The Cobra is defined by OpenVSP's `CobraGeom.cpp` as a formula: at each position along the body a
section that is a superellipse above and below z = 0, whose half-width and half-heights follow
outlines made of a superellipse nose joined to a straight line to the aft section. `oml.cobra`
evaluates it; OpenVSP draws it as cubic patches. Its FreeCAD solid is IP-OML-72's.
"""

import math
from pathlib import Path

import numpy as np
import oml_export
import pytest
from oml import cobra as cb
from oml import definition as od
from oml import net, vsp_io
from oml import placement as pl

#: Cobras the formula was checked on (oml68_kind_departures.csv), and two with zero radii, which
#: OpenVSP takes: a nose with no width, whose plan outline is a line from the tip, and a pointed aft.
CASES = {
    "default": od.Cobra(1, 2, 1, 1, 1, 2, 2, 1, 1, 1, 1, 2, 2),
    "tapered": od.Cobra(1.0, 2.0, 0.6, 0.5, 0.4, 3.0, 2.5, 3.0, 0.3, 0.25, 0.2, 4.0, 3.0),
    "creased": od.Cobra(2.0, 2.0, 1.0, 1.0, 1.0, 2.0, 2.0, 1.0, 0.2, 0.2, 0.2, 3.0, 3.0),
    "nose without width": od.Cobra(1.0, 2.0, 0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 0.5, 0.5, 0.5, 2.0, 2.0),
    "pointed aft": od.Cobra(1.0, 2.0, 1.0, 1.0, 1.0, 2.0, 2.0, 3.0, 0.0, 0.0, 0.0, 2.0, 2.0),
}
WIDE_AFT = od.Cobra(0.8, 2.5, 0.3, 0.3, 0.3, 2.0, 2.0, 2.0, 0.6, 0.5, 0.5, 2.0, 2.0)
#: The share of the length behind the tip where OpenVSP's patches leave the formula (up to 3.2 %,
#: oml68_kind_departures.csv), left out of the comparison; OQ-DES-OML69 judges it.
NOSE_SPAN = 0.04
#: The first of the nine spans the tests ask OpenVSP for, which at an exponent of 1 are of equal
#: length; its patch leaves the formula's straight nose by up to 0.9 % of the size.
FIRST_SPAN = 1.0 / 9.0
#: How far OpenVSP's surface may lie from the formula elsewhere, over the body's size: twice the
#: largest measured, 6.7e-5 (oml68_kind_departures.csv), within OpenVSP's own fitting tolerance.
ON_FORMULA = 1.4e-4
#: OpenVSP's aft line on the wide-aft Cobra, whose tangent search stops short: 4.6e-4 of the size.
WIDE_AFT_DEPARTURE = 4.6e-4
#: Points of OpenVSP's main surface sampled, along and around; its flat aft face is u > 0.5.
ALONG, AROUND = 200, 24


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _size_m(f: cb.Formula) -> float:
    """The body's size: the largest width or height it reaches (oml.md section 6)."""
    xs = np.linspace(0.0, f.length_m, 2001)
    return max(max(2 * s[0], s[1] + s[2]) for s in map(f.section, xs))


def _meridian_gap(f: cb.Formula, px: float, py: float, pz: float) -> float:
    """The distance from the point to the formula's surface in the plane through the axis that
    holds it: the nearest point of the formula's curve in that plane, searched then refined."""
    pr = math.hypot(py, pz)

    def d(x: float) -> float:
        x = min(max(x, 0.0), f.length_m)
        y, z = f.point(x, py, pz)
        return math.hypot(x - px, math.hypot(y, z) - pr)

    span = 0.02 * f.length_m
    xs = np.linspace(px - span, px + span, 201)
    k = int(np.argmin([d(x) for x in xs]))
    lo, hi = xs[max(k - 1, 0)], xs[min(k + 1, 200)]
    for _ in range(60):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if d(m1) < d(m2):
            hi = m2
        else:
            lo = m1
    return d(0.5 * (lo + hi))


def _openvsp_gap(vsp, c: od.Cobra, nose_span: float = NOSE_SPAN) -> float:
    """The largest distance of OpenVSP's Cobra surface from the formula, behind the nose span,
    over the body's size."""
    segment = od.Segment("C", (), (), None, 9, kind=c, points_along=10)
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, segment)
    f = cb.formula(c)
    worst = 0.0
    for i in range(1, ALONG):
        for j in range(AROUND):
            p = vsp.CompPnt01(geom, 0, 0.5 * i / ALONG, j / AROUND)
            if p.x() < nose_span * f.length_m or math.hypot(p.y(), p.z()) < 1e-9:
                continue
            worst = max(worst, _meridian_gap(f, p.x(), p.y(), p.z()))
    return worst / _size_m(f)


#: Cases whose sections OpenVSP's cubics hold: a nose without width has sections up to 20 times
#: taller than wide, which OpenVSP's cubics around the section leave by up to 3 % of the size
#: between the points where they meet the formula (measured 2026-12-17); its outlines are checked
#: on their own below.
WHOLE_SURFACE = ["default", "tapered", "creased", "pointed aft"]


@pytest.mark.parametrize("name", WHOLE_SURFACE)
def test_oml_cobra_formula_on_openvsp_surface(vsp, name):
    """OpenVSP's surface of each Cobra lies on `oml.cobra`'s formula behind its nose span, within
    OpenVSP's own fitting tolerance, zero radii included: the formula is `CobraGeom.cpp`'s."""
    assert _openvsp_gap(vsp, CASES[name]) < ON_FORMULA


def test_oml_cobra_zero_nose_radius_outlines_on_openvsp(vsp):
    """With a nose radius of 0, OpenVSP's surface meets the formula's half-width and half-height
    behind the nose span within the bound the other Cobras meet: its plan outline is the line
    from the tip to the aft point."""
    c = CASES["nose without width"]
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, od.Segment("C", (), (), None, 9, kind=c, points_along=10))
    f = cb.formula(c)
    size = _size_m(f)
    for i in range(1, ALONG):
        side = vsp.CompPnt01(geom, 0, 0.5 * i / ALONG, 0.0)
        top = vsp.CompPnt01(geom, 0, 0.5 * i / ALONG, 0.75)
        if side.x() < NOSE_SPAN * f.length_m:
            continue
        assert abs(side.y() - f.section(side.x())[0]) < ON_FORMULA * size
        assert abs(top.z() - f.section(top.x())[1]) < ON_FORMULA * size


def test_oml_cobra_wide_aft_departure_is_openvsp(vsp):
    """Where the aft section is wider than the nose OpenVSP's tangent search stops short of the
    tangent point, and its aft line leaves the formula by the 4.6e-4 of the size measured
    (oml68_kind_departures.csv); the formula keeps the true tangent."""
    assert _openvsp_gap(vsp, WIDE_AFT) == pytest.approx(WIDE_AFT_DEPARTURE, rel=0.1)


def test_oml_cobra_outline_tangent_or_creased():
    """Each outline joins its nose superellipse at the tangent point, its line touching the curve
    there; where the aft point lies inside the curve no tangent exists and the line starts at the
    top, x = 0, with a crease, as OpenVSP takes it (oml.md section 3.11)."""
    tapered = cb.formula(CASES["tapered"]).waterline
    assert not tapered.creased
    h = 1e-7
    slope_curve = (tapered.radius(tapered.x0 - h) - tapered.radius(tapered.x0 - 2 * h)) / h
    slope_line = (tapered.r_aft - tapered.r0) / (tapered.x_aft - tapered.x0)
    assert slope_curve == pytest.approx(slope_line, abs=1e-5)
    creased = cb.formula(CASES["creased"]).waterline
    assert creased.creased
    assert (creased.x0, creased.r0) == (0.0, 1.0)


def test_oml_cobra_zero_nose_radius_is_line_from_tip():
    """A nose radius of 0 makes that outline the line from the tip to the aft point."""
    w = cb.formula(CASES["nose without width"]).waterline
    assert (w.x0, w.r0) == pytest.approx((-1.0, 0.0), abs=1e-12)
    assert w.radius(1.0) == pytest.approx(0.5 * 2.0 / 4.0, abs=1e-12)


def _text(cobra: od.Cobra, extra: str = "", points_round: int = 9) -> str:
    keys = "".join(f"{f} = {getattr(cobra, f)!r}\n" for f in od.COBRA_FIELDS)
    return (
        'format = 1\nname = "C"\n[[segment]]\nname = "C"\n'
        f"[segment.tessellation]\npoints_round = {points_round}\npoints_along = 10\n"
        f"[segment.cobra]\n{keys}{extra}"
    )


def _plane(ny: float, nz: float) -> str:
    return f'[[segment.mirror_plane]]\nname = "p"\nnormal = [0.0, {ny!r}, {nz!r}]\n'


def test_oml_cobra_reads_and_round_trips():
    """A segment holding a cobra table is a Cobra: no stations, its thirteen parameters; written
    back to an equal definition (oml.md section 3.11)."""
    c = CASES["tapered"]
    d = od.parse(_text(c, _plane(1.0, 0.0)), "c.toml")
    assert d.segments[0].kind == c
    assert d.segments[0].stations == ()
    assert od.parse(od.dumps(d), "c.toml") == d


def _with(**changes) -> od.Cobra:
    values = {f: float(getattr(CASES["tapered"], f)) for f in od.COBRA_FIELDS}
    values.update(changes)
    return od.Cobra(**values)


@pytest.mark.parametrize(
    ("text", "field", "message"),
    [
        (_text(_with(x_power=0.9)), "cobra.x_power", "from 1.0 to 10.0"),
        (_text(_with(aft_upper_power=11.0)), "cobra.aft_upper_power", "from 1.0 to 10.0"),
        (_text(_with(nose_x_radius_m=0.0)), "cobra.nose_x_radius_m", "must be > 0"),
        (_text(_with(aft_length_m=0.0)), "cobra.aft_length_m", "must be > 0"),
        (_text(_with(aft_y_radius_m=-0.1)), "cobra.aft_y_radius_m", "must be >= 0"),
        (
            _text(_with(nose_y_radius_m=0.0, aft_y_radius_m=0.0)),
            "cobra.nose_y_radius_m",
            "no width",
        ),
        (
            _text(
                _with(
                    nose_upper_radius_m=0.0,
                    nose_lower_radius_m=0.0,
                    aft_upper_radius_m=0.0,
                    aft_lower_radius_m=0.0,
                )
            ),
            "cobra.nose_upper_radius_m",
            "no height",
        ),
        (_text(CASES["tapered"]).replace("x_power", "x_pow"), "cobra.x_pow", "not a key"),
        (_text(CASES["tapered"], points_round=11), "tessellation.points_round", "4k + 1"),
        (_text(CASES["tapered"], _plane(0.0, 1.0)), "mirror_plane.normal", "not symmetric"),
    ],
    ids=[
        "x power below 1",
        "exponent above 10",
        "no nose length",
        "no aft length",
        "negative radius",
        "no width",
        "no height",
        "unknown key",
        "points around",
        "z0 with upper and lower unequal",
    ],
)
def test_oml_cobra_refused(text, field, message):
    """A Cobra is refused, naming the field, where an exponent is outside [1, 10], a length is not
    positive, a radius is negative, the body has no width or no height, a key is unknown, its
    points around are not 4k + 1, or a mirror plane is not one of its own (oml.md section 3.11)."""
    with pytest.raises(od.DefinitionError) as caught:
        od.parse(text, "c.toml")
    assert (caught.value.segment, caught.value.field) == ("C", field)
    assert message in str(caught.value)


@pytest.mark.parametrize(
    ("cobra", "symmetric", "not_symmetric"),
    [
        (CASES["tapered"], [(1.0, 0.0)], [(0.0, 1.0), (0.6, 0.8)]),
        (
            _with(
                nose_lower_radius_m=0.5,
                aft_lower_radius_m=0.25,
                aft_lower_power=4.0,
                nose_lower_power=3.0,
            ),
            [(1.0, 0.0), (0.0, 1.0)],
            [(math.sqrt(0.5), math.sqrt(0.5))],
        ),
        (
            CASES["creased"],
            [(1.0, 0.0), (0.0, 1.0), (math.sqrt(0.5), -math.sqrt(0.5))],
            [(0.6, 0.8)],
        ),
        (CASES["default"], [(1.0, 0.0), (0.0, 1.0), (0.6, 0.8)], []),
    ],
    ids=["y0 only", "y0 and z0", "and the diagonals", "round"],
)
def test_oml_cobra_symmetry(cobra, symmetric, not_symmetric):
    """A Cobra is symmetric about y = 0; about z = 0 where its upper and lower radii and exponents
    are equal; about y = +-z where its half-widths equal those; and about every plane through its
    axis where every exponent is 2 besides (oml.md section 3.11)."""
    for ny, nz in symmetric:
        assert od.kind_symmetric_about(cobra, (0.0, ny, nz))
    for ny, nz in not_symmetric:
        assert not od.kind_symmetric_about(cobra, (0.0, ny, nz))


def test_oml_cobra_scales_lengths_not_exponents():
    """At a unit size every length and radius scales and no exponent does."""
    c = CASES["tapered"]
    got = net.scaled(od.Segment("C", (), (), None, 9, kind=c, points_along=10), 2.0).kind
    for f in od.COBRA_FIELDS:
        factor = 1.0 if f in od.COBRA_POWERS else 2.0
        assert getattr(got, f) == getattr(c, f) * factor


def test_oml_cobra_solid_not_built_yet():
    """The Cobra's FreeCAD solid is IP-OML-72's; until then asking for it is refused, naming it."""
    segment = od.Segment("C", (), (), None, 9, kind=CASES["tapered"], points_along=10)
    with pytest.raises(ValueError, match="IP-OML-72"):
        net.control_net(segment)


def test_oml_cobra_export_import_round_trip(vsp, tmp_path: Path):
    """A Cobra with different upper and lower values, placed, turned and copied, exports as
    OpenVSP's Cobra with its symmetry flags cleared and imports back to the same segment, its
    mirror plane checked against OpenVSP's surface (oml.md sections 4 and 5)."""
    placed = od.Segment(
        "Cobra",
        (),
        (od.MirrorPlane("y0", (0.0, 1.0, 0.0)),),
        None,
        13,
        location_m=(0.5, 0.3, -0.1),
        rotation_rad=(0.1, -0.2, 0.3),
        kind=CASES["tapered"],
        points_along=12,
    )
    definition = od.Definition("C", (placed,), None)
    path = tmp_path / "cobra.vsp3"
    vsp_io.export(vsp, definition, path)
    geom = vsp_io.find_geom(vsp, "Cobra")
    assert vsp.GetGeomTypeName(geom) == "Cobra"
    assert vsp.GetParmVal(geom, "NoseULSymm", "Design") == 0.0
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(path))
    vsp.Update()
    got = vsp_io.import_model(vsp, "C", [("Cobra", placed.mirror_planes)]).segments[0]
    assert got.kind == placed.kind
    assert (got.points_round, got.points_along, got.stations) == (13, 12, ())
    assert got.location_m == pytest.approx(placed.location_m, abs=1e-15)
    assert got.rotation_rad == pytest.approx(placed.rotation_rad, abs=1e-15)
    assert pl.placement(od.Definition("C", (got,), None), got)[1] == pytest.approx(
        pl.placement(definition, placed)[1], abs=1e-15
    )


def test_oml_cobra_import_reads_symmetry_flags(vsp):
    """With OpenVSP's symmetry flags set, its default, the lower radius and exponent are the
    upper's, and the import reads them so."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("COBRA")
    vsp.SetParmVal(geom, "ZradNU", "Design", 0.7)
    vsp.SetParmVal(geom, "PowAU", "Design", 3.0)
    vsp.SetParmVal(geom, "ZradNL", "Design", 0.2)
    vsp.Update()
    got = vsp_io.import_segment(vsp, geom, ()).kind
    assert (got.nose_lower_radius_m, got.aft_lower_power) == (0.7, 3.0)


def test_oml_cobra_import_reads_exponents_below_2(vsp):
    """OpenVSP takes exponents from 1, and the definition holds every one it takes."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("COBRA")
    vsp.SetParmVal(geom, "PowX", "Design", 1.5)
    vsp.SetParmVal(geom, "PowNU", "Design", 1.0)
    vsp.SetParmVal(geom, "PowAU", "Design", 1.2)
    vsp.Update()
    got = vsp_io.import_segment(vsp, geom, ()).kind
    assert (got.x_power, got.nose_upper_power, got.aft_upper_power) == (1.5, 1.0, 1.2)
    text = od.dumps(od.parse(_text(got), "c.toml"))
    assert od.parse(text, "c.toml").segments[0].kind == got


@pytest.mark.parametrize("power", [1.2, 1.5])
def test_oml_cobra_formula_below_2_on_openvsp_surface(vsp, power):
    """With every exponent between 1 and 2, OpenVSP's surface lies on the formula as it does above
    2."""
    c = _with(**dict.fromkeys(od.COBRA_POWERS, power))
    assert _openvsp_gap(vsp, c) < ON_FORMULA


def test_oml_cobra_exponent_1_on_openvsp_surface(vsp):
    """With every exponent 1 each outline and section is straight lines, and OpenVSP's surface lies
    on them behind its first span, where its patch leaves the tip (oml.md section 3.11)."""
    c = _with(**dict.fromkeys(od.COBRA_POWERS, 1.0))
    assert _openvsp_gap(vsp, c, FIRST_SPAN) < ON_FORMULA


@pytest.mark.parametrize(
    ("r_aft", "x0", "r0", "creased"),
    [(0.3, 0.0, 0.6, True), (0.6, 0.0, 0.6, True), (1.2, 0.0, 0.6, True), (3.0, -1.0, 0.0, False)],
    ids=["narrower", "level", "wider", "wider than the nose line reaches"],
)
def test_oml_cobra_outline_at_exponent_1(r_aft, x0, r0, creased):
    """At an exponent of 1 the nose is a line from the tip to the top. The aft line meets it there
    at a corner, unless the aft point lies outside the nose line carried on, where the outline is
    one line; either way it is the limit of the outlines of exponents just above 1."""
    o = cb.outline(1.0, 0.6, 1.0, 3.0, r_aft)
    assert (o.x0, o.r0, o.creased) == (x0, r0, creased)
    near = cb.outline(1.0, 0.6, 1.0005, 3.0, r_aft)
    for x in np.linspace(-1.0, 3.0, 41):
        assert o.radius(x) == pytest.approx(near.radius(x), abs=1e-3)


def test_oml_cobra_import_refuses_broken_plane(vsp):
    """A Cobra given z = 0 where its upper and lower halves differ is refused by the import's
    search, as a fuselage is."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("COBRA")
    vsp.SetParmVal(geom, "NoseULSymm", "Design", 0.0)
    vsp.SetParmVal(geom, "ZradNL", "Design", 0.4)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="mirror plane 'z0'"):
        vsp_io.import_segment(vsp, geom, (od.MirrorPlane("z0", (0.0, 0.0, 1.0)),))


def test_oml_cobra_import_folds_rotation_center(vsp):
    """OpenVSP measures a Cobra's rotation center along its whole length, its nose and aft lengths,
    as it has no `Length`: turned half a turn about z at `Origin` 0.5, the default Cobra, 2 m long,
    turns about x = 1 m, so its segment sits 2 m along x, turned the same (measured 2026-12-17)."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("COBRA")
    vsp.SetParmVal(geom, "Origin", "XForm", 0.5)
    vsp.SetParmVal(geom, "Z_Rel_Rotation", "XForm", 180.0)
    vsp.Update()
    got = vsp_io.import_segment(vsp, geom, ())
    assert got.location_m == pytest.approx((2.0, 0.0, 0.0), abs=1e-12)
    assert got.rotation_rad == pytest.approx((0.0, 0.0, np.pi), abs=1e-15)
