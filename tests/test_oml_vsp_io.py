"""Tests for oml.vsp_io: a definition to and from OpenVSP's `.vsp3` (doc/design/oml.md sections 4, 5).

The parameter list is pure and tested directly. The export is exercised against real OpenVSP, as
test_oml_station_study does: OpenVSP is installed on this machine and `oml_export.import_vsp`
finds it. The strongest check is the committed nose, written as a definition and exported: its
surface must be the committed model's own.
"""

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import oml_export
import pytest
from oml import definition as od
from oml import equivalence, loft, vsp_io
from oml import placement as pl

#: Today's nose (cad/modular_sUAS_nose_tail.vsp3, `Nose`, at U = 1) as a definition file: a 60 mm
#: circle closed flat, an 85 mm circle, and two 100 mm squares with 10 mm corners, the last closed
#: flat (oml.md section 2.3).
NOSE = """
format = 1
name = "Nose"

[[segment]]
name = "Nose"

[segment.tessellation]
points_round = 201

[[segment.station]]
name = "cap"
x_m = 0.0
section = { type = "circle", diameter_m = 0.06 }
closure = { type = "flat" }
[segment.station.controls.both.all_sides]
angle_rad = 1.5707963267948966
strength = 0.75
curvature = 0.0

[[segment.station]]
name = "shoulder"
x_m = 0.006
points_along = 50
section = { type = "circle", diameter_m = 0.085 }
[segment.station.controls.both.all_sides]
angle_rad = 0.5235987755982988
strength = 1.25
curvature = -1.0

[[segment.station]]
name = "square"
x_m = 0.05
points_along = 50
section = { type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01 }
[segment.station.controls.both.all_sides]
angle_rad = 0.0
strength = 1.25
curvature = 0.0

[[segment.station]]
name = "bulkhead"
x_m = 0.1
points_along = 2
section = { type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01 }
closure = { type = "flat" }
[segment.station.controls.previous.all_sides]
angle_rad = 0.0
strength = 1.0
curvature = 0.0
"""


@pytest.fixture(scope="module")
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _nose() -> od.Definition:
    return od.parse(NOSE, "nose.toml")


# --------------------------------------------------------------------------- the parameter list


def test_oml_export_first_station_lofts_from_its_l_controls():
    first = vsp_io.station_parms(od.only_segment(_nose()))[0]
    assert first["RightLAngle"] == pytest.approx(90.0)
    assert first["RightRAngleSet"] == 0.0


def test_oml_export_last_station_lofts_from_its_l_controls():
    bulkhead = vsp_io.station_parms(od.only_segment(_nose()))[3]
    assert bulkhead["TopLAngle"] == 0.0
    assert bulkhead["TopRAngleSet"] == 0.0


def test_oml_export_positions_are_fractions_of_the_length():
    parms = vsp_io.station_parms(od.only_segment(_nose()))
    assert [p["XLocPercent"] for p in parms] == pytest.approx([0, 0.06, 0.5, 1])


def test_oml_export_unset_controls_carry_only_their_flags():
    text = NOSE.replace(
        "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.25\ncurvature = 0.0\n",
        "",
    )
    square = vsp_io.station_parms(od.only_segment(od.parse(text, "nose.toml")))[2]
    assert square["TopLAngleSet"] == 0.0 and "TopLAngle" not in square
    assert square["TopLCurveSet"] == 0.0 and "TopLCurve" not in square


def test_oml_export_spiral_as_cubic_edit_curve():
    """OpenVSP has no spiral type, so the export writes the section as a cubic edit curve with its
    symmetry off, every point smooth and its segment ends at the side midpoints (oml.md 3.6)."""
    text = NOSE.replace(
        'section = { type = "circle", diameter_m = 0.085 }',
        'section = { type = "spiral_rounded_rectangle", width_m = 0.085, height_m = 0.085, '
        "corner_radius_m = 0.01, transition_length_m = 0.01 }",
    ).replace(
        'name = "Nose"\n',
        'name = "Nose"\nlimits = { min_corner_radius_m = 0.001, max_setback_m = 0.05 }\n',
        1,
    )
    definition = od.parse(text, "nose.toml")
    index = next(
        i
        for i, s in enumerate(od.only_segment(definition).stations)
        if isinstance(s.section, od.SpiralRoundedRectangle)
    )
    parms = vsp_io.station_parms(od.only_segment(definition))[index]
    assert parms["CurveType"] == vsp_io.CURVE_TYPE[od.BezierSpline]
    assert parms["SymType"] == vsp_io.EDIT_SYMMETRY_NONE
    assert parms["AllSym"] == parms["TBSym"] == parms["RLSym"] == 0.0
    ec = vsp_io.for_openvsp(od.only_segment(definition)).stations[index].section
    assert isinstance(ec, od.BezierSpline) and all(ec.smooth)
    assert {0.0, 1.0, 2.0, 3.0} <= set(ec.t)


# ------------------------------------------------------------------------- against OpenVSP


def test_oml_export_holds_every_value(vsp, tmp_path: Path):
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    assert (tmp_path / "nose.vsp3").stat().st_size > 0


@pytest.mark.parametrize("shape", ["nose", "tail"])
def test_oml_export_of_today_shape_is_the_committed_surface(vsp, tmp_path: Path, shape):
    """Each committed definition, exported, is the committed model's own surface, its ends closed by
    OpenVSP's flat end caps where the committed model closes them with point stations. The two have
    different station lists, so their parameters differ; each surface's points are projected onto
    the other's (measured 2026-12-07: within 2.5e-12 m both ways on the nose). On the tail, dropping
    the point stations changes both stations' length scales, so this holds only because the import
    rescales their strengths (oml.md section 2.3); without it the surfaces were 9.1 mm apart."""
    definition = od.read(oml_export.OML_DIR / f"{shape}.toml")
    vsp_io.export(vsp, definition, tmp_path / f"{shape}.vsp3")
    built = vsp_io.find_geom(vsp, definition.name)
    vsp.InsertVSPFile(str(oml_export.VSP3), "")  # merged into the model holding the export
    vsp.Update()
    original = next(
        g for g in vsp.FindGeoms() if vsp.GetGeomName(g) == definition.name and g != built
    )
    worst = 0.0
    for src, dst in ((built, original), (original, built)):
        for u in np.linspace(0.0, 1.0, 13):
            for w in np.linspace(0.0, 1.0, 17):
                worst = max(worst, float(vsp.ProjPnt01I(dst, vsp.CompPnt01(src, 0, u, w))[0]))
    assert worst < 1e-9


def test_oml_export_rounded_rectangle_corners_land_where_named(vsp, tmp_path: Path):
    text = NOSE.replace(
        "corner_radius_m = 0.01 }\n[segment.station.controls.both",
        "corner_radius_m = { top_right = 0.04, bottom_right = 0.002, bottom_left = 0.001, "
        "top_left = 0.003 } }\n[segment.station.controls.both",
        1,
    )
    vsp_io.export(vsp, od.parse(text, "nose.toml"), tmp_path / "corners.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    u = 2 / 3  # the square, station 2 of 0..3
    # Each corner's bisector point sits r(sqrt 2 - 1) inside the square's corner, so the corner
    # with the largest radius is the one furthest from the square's own corner.
    inset = {}
    for corner, w, sy, sz in [
        (od.Corner.BOTTOM_RIGHT, 0.125, 1, -1),
        (od.Corner.BOTTOM_LEFT, 0.375, -1, -1),
        (od.Corner.TOP_LEFT, 0.625, -1, 1),
        (od.Corner.TOP_RIGHT, 0.875, 1, 1),
    ]:
        p = vsp.CompPnt01(geom, 0, u, w)
        inset[corner] = math.hypot(0.05 * sy - p.y(), 0.05 * sz - p.z())
    assert max(inset, key=inset.get) is od.Corner.TOP_RIGHT
    assert min(inset, key=inset.get) is od.Corner.BOTTOM_LEFT


def test_oml_export_clamped_value_refused(vsp, tmp_path: Path):
    """A value OpenVSP clamps is caught on reading the file back, not shipped.

    OpenVSP holds a station's offset to within one body length of the axis, as a fraction of the
    length in [-1, 1]; an offset larger than the body is long is clamped in silence.
    """
    text = NOSE.replace("x_m = 0.006\n", "x_m = 0.006\nz_m = 0.25\n")
    with pytest.raises(RuntimeError, match="'shoulder': ZLocPercent"):
        vsp_io.export(vsp, od.parse(text, "nose.toml"), tmp_path / "clamped.vsp3")


# ------------------------------------------------------------------------------------- import

Y0 = od.MirrorPlane("y0", (0.0, 1.0, 0.0))
Z0 = od.MirrorPlane("z0", (0.0, 0.0, 1.0))


def _with_segment(d: od.Definition, **changes: object) -> od.Definition:
    """The definition with its one segment's fields changed."""
    (segment,) = d.segments
    return replace(d, segments=(replace(segment, **changes),))


def _renamed(d: od.Definition) -> od.Definition:
    """The definition with every segment's stations named as the import names them, by index."""
    return replace(
        d,
        segments=tuple(
            replace(
                sg,
                stations=tuple(replace(s, name=f"station_{i}") for i, s in enumerate(sg.stations)),
            )
            for sg in d.segments
        ),
    )


def test_oml_import_definition_round_trips(vsp, tmp_path: Path):
    original = _with_segment(_nose(), mirror_planes=(Y0, Z0))
    vsp_io.export(vsp, original, tmp_path / "nose.vsp3")
    imported = vsp_io.import_file(
        vsp, tmp_path / "nose.vsp3", "Nose", [("Nose", (Y0, Z0))], tmp_path / "nose.toml"
    )
    assert imported == _renamed(original)
    assert od.read(tmp_path / "nose.toml") == imported


def test_oml_import_reads_flags_not_unset_values(vsp, tmp_path: Path):
    """An unset control's value in a .vsp3 is OpenVSP's solve output, and stays out."""
    text = NOSE.replace(
        "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.25\ncurvature = 0.0\n",
        "",
    )
    original = od.parse(text, "nose.toml")
    vsp_io.export(vsp, original, tmp_path / "unset.vsp3")
    imported = vsp_io.import_model(vsp, "Nose", [("Nose", ())])
    square = od.only_segment(imported).stations[2].controls[od.Direction.NEXT][od.Side.TOP]
    assert square == od.UNSET


@pytest.mark.parametrize("continuity", [1, 2])
@pytest.mark.parametrize(
    "controls",
    [
        od.UNSET,
        od.SideControls(0.1, 1.0, 0.0, None),
        od.SideControls(None, None, None, 5.0),
        od.SideControls(0.1, 1.0, 0.0, 5.0),
    ],
    ids=["blank", "angle", "curvature", "both"],
)
def test_oml_export_smooth_station_holds_whatever_is_blank(vsp, continuity, controls):
    """OpenVSP ties a smooth station's two directions only where the control is set, so a station
    that leaves some or all of them blank reads back as written."""
    body = _five_circles()
    station = replace(
        body.stations[2],
        continuity=continuity,
        controls={d: dict.fromkeys(od.Side, controls) for d in od.Direction},
    )
    body = replace(body, stations=(*body.stations[:2], station, *body.stations[3:]))
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    assert vsp_io.readback_errors(vsp, geom, body) == []


def test_oml_import_ellipse_round_trips(vsp, tmp_path: Path):
    text = NOSE.replace(
        'section = { type = "circle", diameter_m = 0.085 }',
        'section = { type = "ellipse", width_m = 0.085, height_m = 0.07 }',
    )
    original = od.parse(text, "nose.toml")
    vsp_io.export(vsp, original, tmp_path / "ellipse.vsp3")
    assert vsp_io.import_model(vsp, "Nose", [("Nose", ())]) == _renamed(original)


def test_oml_import_unsupported_type_refused(vsp, tmp_path: Path):
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    vsp.ChangeXSecShape(vsp.GetXSecSurf(geom, 0), 2, vsp.XS_SUPER_ELLIPSE)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="station_2.*XS_SUPER_ELLIPSE"):
        vsp_io.import_segment(vsp, geom, ())


def test_oml_import_asymmetric_plane_refused(vsp, tmp_path: Path):
    text = NOSE.replace("x_m = 0.006\n", "x_m = 0.006\nz_m = 0.004\n")
    vsp_io.export(vsp, od.parse(text, "nose.toml"), tmp_path / "high.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    assert vsp_io.import_segment(vsp, geom, (Y0,)).mirror_planes == (Y0,)
    with pytest.raises(vsp_io.ModelRefused, match="'z0'") as caught:
        vsp_io.import_segment(vsp, geom, (Y0, Z0))
    assert "m from its image" in str(caught.value)


def test_oml_import_slew_across_a_plane_refused(vsp):
    """The slew of a side whose middle the plane crosses is refused by its station and side, from the
    values, where the surface alone would say only that the body is not symmetric."""
    definition = od.parse(NOSE, "nose.toml")
    body = replace(od.only_segment(definition), mirror_planes=())
    last = body.stations[-1]
    sides = dict(last.controls[od.Direction.PREVIOUS])
    sides[od.Side.TOP] = replace(sides[od.Side.TOP], slew_rad=0.1)
    slewed = replace(last, symmetry=None, controls={**last.controls, od.Direction.PREVIOUS: sides})
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, replace(body, stations=(*body.stations[:-1], slewed)))
    with pytest.raises(
        vsp_io.ModelRefused, match=r"previous\.top\.slew_rad.*'y0'.*the top side none"
    ):
        vsp_io.import_segment(vsp, geom, (Y0,))


def test_oml_import_today_model_symmetric_about_its_planes(vsp):
    """Today's nose has three mirror planes and its tail one (oml.md section 3.2)."""
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    diagonal = od.MirrorPlane("diagonal", (0.0, math.sqrt(0.5), -math.sqrt(0.5)))
    nose = vsp_io.import_model(vsp, "Nose", [("Nose", (Y0, Z0, diagonal))])
    tail = vsp_io.import_model(vsp, "Tail", [("Tail", (Y0,))])
    assert len(od.only_segment(nose).stations) == 4
    assert len(od.only_segment(tail).stations) == 2


@pytest.mark.parametrize("shape", ["nose", "tail"])
def test_oml_committed_definitions_are_today_model(vsp, shape):
    """oml/nose.toml and oml/tail.toml are what importing today's model writes."""
    committed = od.read(oml_export.OML_DIR / f"{shape}.toml")
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    planes = od.only_segment(committed).mirror_planes
    assert vsp_io.import_model(vsp, committed.name, [(committed.name, planes)]) == committed


@pytest.mark.parametrize("type_name", ["polygon", "hermite_spline", "bezier_spline"])
def test_oml_free_form_exports_as_edit_curve_and_imports_as_itself(vsp, tmp_path: Path, type_name):
    """Each free-form type goes out as an `EDIT_CURVE` of its own curve type and comes back as
    the same type, its points, parameters and smooth flags unchanged (oml.md section 3.1)."""
    points = (
        "[[0.5, 0.0], [0.5, -0.3], [0.3, -0.5], [0.0, -0.5], [-0.2, -0.5], [-0.5, -0.2], "
        "[-0.5, 0.0], [-0.5, 0.3], [-0.1, 0.5], [0.0, 0.5], [0.2, 0.5], [0.5, 0.25]]"
    )
    knot_t = (
        "[0.0, 1.2, 2.0, 2.9]"
        if type_name == "bezier_spline"
        else ("[0.0, 0.3, 0.7, 1.0, 1.3, 1.7, 2.0, 2.3, 2.7, 3.0, 3.3, 3.7]")
    )
    smooth = "smooth = [false, true, true, false]\n" if type_name == "bezier_spline" else ""
    text = NOSE.replace(
        'section = { type = "circle", diameter_m = 0.085 }',
        f'[segment.station.section]\ntype = "{type_name}"\nwidth_m = 0.085\nheight_m = 0.07\n'
        f"points = {points}\nt = {knot_t}\n{smooth}",
    )
    original = od.parse(text, "nose.toml")
    parms = vsp_io.station_parms(od.only_segment(original))[1]
    assert (
        parms["CurveType"] == vsp_io.CURVE_TYPE[type(od.only_segment(original).stations[1].section)]
    )
    vsp_io.export(vsp, original, tmp_path / "edit.vsp3")
    imported = vsp_io.import_model(vsp, "Nose", [("Nose", ())])
    got = od.only_segment(imported).stations[1].section
    want = od.only_segment(original).stations[1].section
    assert type(got) is type(want)
    assert got == replace(want, points=got.points, t=got.t)
    assert np.allclose(got.points, want.points, atol=1e-15)
    assert np.allclose(got.t, want.t, atol=1e-15)


# ------------------------------------------------------------------------------------ closures


@pytest.mark.parametrize(
    "closure",
    [
        od.OPEN,
        od.closure(od.ClosureType.FLAT),
        od.closure(od.ClosureType.POINT),
        od.closure(od.ClosureType.EDGE, length=0.5, offset=0.2),
        od.closure(od.ClosureType.SHARP, length=1.5, strength=0.25, sweep=True),
        od.closure(od.ClosureType.ROUND, length=0.75, offset=-0.1),
    ],
    ids=lambda c: c.type.value,
)
def test_oml_closure_round_trips_openvsp(vsp, tmp_path: Path, closure):
    """Each end's closure is written to OpenVSP's end-cap parameters and read back (oml.md 2.3)."""
    nose = _nose()
    stations = list(od.only_segment(nose).stations)
    stations[-1] = replace(stations[-1], closure=closure)
    original = _with_segment(nose, stations=tuple(stations))
    vsp_io.export(vsp, original, tmp_path / "closure.vsp3")
    assert vsp_io.import_model(vsp, "Nose", [("Nose", ())]) == _renamed(original)


def test_oml_round_ext_cap_refused(vsp, tmp_path: Path):
    """OpenVSP's round, extended end caps are not characterized, so the import refuses them."""
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    vsp.SetParmVal(vsp.FindParm(geom, "CapUMaxOption", "EndCap"), vsp.ROUND_EXT_END_CAP_TE)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="station_3.*round, extended"):
        vsp_io.import_segment(vsp, geom, ())


#: Today's nose as one of twin ducts: its stations converge on the center plane y = 0 from
#: y = 0.03 m, and it is copied in that plane (oml.md OQ-DES-OML43). Symmetric about z = 0 only.
DUCT = NOSE.replace("x_m = 0.006\n", "x_m = 0.006\ny_m = 0.03\n").replace(
    '[[segment.station]]\nname = "cap"',
    '[segment.copies]\nplanes = [[0.0, 1.0, 0.0]]\n\n[[segment.station]]\nname = "cap"',
)


def test_oml_import_converging_copy_round_trips(vsp, tmp_path: Path):
    """A duct converging to the center plane with the XZ copy exports to OpenVSP's XZ flag and
    imports with its copy (oml.md sections 4 and 5; IP-OML-39)."""
    original = _with_segment(od.parse(DUCT, "duct.toml"), mirror_planes=(Z0,))
    vsp_io.export(vsp, original, tmp_path / "duct.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    assert vsp.GetParmVal(geom, "Sym_Planar_Flag", "Sym") == vsp.SYM_XZ
    assert vsp.GetParmVal(geom, "Sym_Axial_Flag", "Sym") == 0.0
    assert vsp_io.import_model(vsp, "Nose", [("Nose", (Z0,))]) == _renamed(original)


def test_oml_import_axial_copy_round_trips(vsp, tmp_path: Path):
    """Three copies about the x axis, with the YZ copy too, go out as OpenVSP's flags and count and
    come back; OpenVSP draws 2 x 3 surfaces."""
    copies = od.Copies(planes=((1.0, 0.0, 0.0),), axis=(1.0, 0.0, 0.0), axis_count=3)
    original = _with_segment(_nose(), copies=copies)
    vsp_io.export(vsp, original, tmp_path / "axial.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    assert vsp.GetParmVal(geom, "Sym_Planar_Flag", "Sym") == vsp.SYM_YZ
    assert vsp.GetParmVal(geom, "Sym_Axial_Flag", "Sym") == vsp.SYM_ROT_X
    assert vsp.GetParmVal(geom, "Sym_Rot_N", "Sym") == 3.0
    assert vsp.GetNumMainSurfs(geom) == 1
    assert vsp_io.import_model(vsp, "Nose", [("Nose", ())]) == _renamed(original)


def _twin() -> od.Definition:
    """A duct converging on the center plane with its XZ copy, and a body of circles and squares
    behind it: two segments, each one fuselage component (oml.md section 2.1; IP-OML-43)."""
    (duct,) = od.parse(DUCT, "duct.toml").segments
    (body,) = _nose().segments
    duct = replace(duct, name="Duct", mirror_planes=(Z0,))
    body = replace(
        body,
        name="Body",
        mirror_planes=(Y0, Z0),
        location_m=(0.08, 0.0, 0.0),
    )
    return od.Definition("Twin", (duct, body), None)


def test_oml_import_components_as_segments(vsp, tmp_path: Path):
    """Each segment exports as a fuselage component of its name, and the named components import
    as the segments of one definition, each checked against its own mirror planes."""
    original = _twin()
    vsp_io.export(vsp, original, tmp_path / "twin.vsp3")
    assert sorted(vsp.GetGeomName(g) for g in vsp.FindGeoms()) == ["Body", "Duct"]
    duct = vsp_io.find_geom(vsp, "Duct")
    assert vsp.GetParmVal(duct, "Sym_Planar_Flag", "Sym") == vsp.SYM_XZ
    components = [("Duct", (Z0,)), ("Body", (Y0, Z0))]
    imported = vsp_io.import_file(
        vsp, tmp_path / "twin.vsp3", "Twin", components, tmp_path / "t.toml"
    )
    assert imported == _renamed(original)
    assert od.read(tmp_path / "t.toml") == imported


#: How much farther a station's exact section, placed as the definition places its segment, may lie
#: from OpenVSP's surface than the same section of the segment exported unplaced. OpenVSP's own
#: approximation of a section (7.2e-6 m on the nose's 85 mm circle) is the same either way; what is
#: left is the placement, which agrees to rounding (measured 1e-17 m; 1e-14 m in
#: oml64_placement.csv).
PLACED_ON_SURFACE_M = 1e-12


def _station_distances_m(vsp, definition: od.Definition, placed: bool) -> np.ndarray:
    """Each station's exact section's farthest distance from the OpenVSP component of its
    segment's name, the section placed by `placement.placement` or left in the segment's frame."""
    out = []
    for segment in definition.segments:
        geom = vsp_io.find_geom(vsp, segment.name)
        r, t = pl.placement(definition, segment) if placed else pl.IDENTITY
        project = equivalence.Projection(vsp, geom)
        for st in segment.stations:
            d, _, _ = project(equivalence._section_points(st) @ r.T + t)
            out.append(float(np.max(d)))
    return np.array(out)


def _placed_off_surface_m(vsp, definition: od.Definition, tmp_path: Path) -> float:
    """How much farther from OpenVSP's surface the stations lie, placed in the model open in `vsp`,
    than unplaced in a model of the same segments exported without their placements. The model in
    `vsp` is replaced by the unplaced one."""
    placed = _station_distances_m(vsp, definition, placed=True)
    bare = replace(
        definition,
        segments=tuple(
            replace(sg, location_m=(0.0, 0.0, 0.0), rotation_rad=(0.0, 0.0, 0.0), parent=None)
            for sg in definition.segments
        ),
    )
    vsp_io.export(vsp, bare, tmp_path / "unplaced.vsp3")
    return float(np.max(np.abs(placed - _station_distances_m(vsp, bare, placed=False))))


def _placed_pair() -> od.Definition:
    """A body moved and turned about all three axes, and a pod placed in the body's frame."""
    (body,) = _nose().segments
    body = replace(body, name="Body", location_m=(0.1, 0.02, -0.01), rotation_rad=(0.1, -0.2, 0.3))
    pod = replace(
        body,
        name="Pod",
        location_m=(0.05, 0.03, 0.0),
        rotation_rad=(0.0, 0.0, 0.25),
        parent="Body",
    )
    return od.Definition("Pair", (body, pod), None)


def _close_placement(got: od.Definition, want: od.Definition) -> bool:
    """The two definitions are the same but for rounding in the placement, which passes through
    OpenVSP's degrees."""
    for a, b in zip(got.segments, want.segments, strict=True):
        if not (
            np.allclose(a.location_m, b.location_m, rtol=0.0, atol=1e-15)
            and np.allclose(a.rotation_rad, b.rotation_rad, rtol=0.0, atol=1e-15)
        ):
            return False
    exact = [
        replace(sg, location_m=w.location_m, rotation_rad=w.rotation_rad)
        for sg, w in zip(got.segments, want.segments, strict=True)
    ]
    return replace(got, segments=tuple(exact)) == want


def test_oml_import_placed_child_round_trips(vsp, tmp_path: Path):
    """A body moved and turned, and a pod placed in its frame, go out as OpenVSP's location,
    rotations and attachment and come back; OpenVSP draws each where the definition places it
    (oml.md section 2.1; OQ-DES-OML64)."""
    original = _placed_pair()
    vsp_io.export(vsp, original, tmp_path / "pair.vsp3")
    pod = vsp_io.find_geom(vsp, "Pod")
    assert vsp.GetGeomName(vsp.GetGeomParent(pod)) == "Body"
    imported = vsp_io.import_model(vsp, "Pair", [("Body", ()), ("Pod", ())])
    assert _close_placement(imported, _renamed(original))
    assert _placed_off_surface_m(vsp, original, tmp_path) < PLACED_ON_SURFACE_M


def test_oml_import_station_offset_becomes_location(vsp, tmp_path: Path):
    """A segment whose first station is off its origin exports as a component whose stations start
    at its origin, and imports so: the same body, the offset now its location (oml.md section
    2.1)."""
    shift = 0.08
    (body,) = _nose().segments
    moved = replace(body, stations=tuple(replace(s, x_m=s.x_m + shift) for s in body.stations))
    original = od.Definition("Nose", (moved,), None)
    vsp_io.export(vsp, original, tmp_path / "moved.vsp3")
    (got,) = vsp_io.import_model(vsp, "Nose", [("Nose", ())]).segments
    assert got.location_m == pytest.approx((shift, 0.0, 0.0), abs=1e-15)
    assert [s.x_m for s in got.stations] == pytest.approx([s.x_m for s in body.stations], abs=1e-15)
    (want,) = _renamed(_nose()).segments
    assert (
        replace(
            got,
            location_m=want.location_m,
            stations=tuple(
                replace(s, x_m=w.x_m) for s, w in zip(got.stations, want.stations, strict=True)
            ),
        )
        == want
    )
    imported = od.Definition("Nose", (got,), None)
    assert _placed_off_surface_m(vsp, imported, tmp_path) < PLACED_ON_SURFACE_M


def test_oml_import_rotation_center_folded_into_location(vsp, tmp_path: Path):
    """A component turned about a center along its length, OpenVSP's `Origin`, imports with that
    center folded into its location: the definition places it where OpenVSP draws it."""
    original = _with_segment(_nose(), rotation_rad=(0.2, 0.3, -0.4), location_m=(0.01, 0.0, 0.02))
    vsp_io.export(vsp, original, tmp_path / "origin.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    vsp.SetParmVal(geom, "Origin", "XForm", 0.4)
    vsp.Update()
    imported = vsp_io.import_model(vsp, "Nose", [("Nose", ())])
    (segment,) = imported.segments
    assert not np.allclose(segment.location_m, (0.01, 0.0, 0.02))
    assert _placed_off_surface_m(vsp, imported, tmp_path) < PLACED_ON_SURFACE_M


def test_oml_import_parent_rotation_center_carries_child(vsp, tmp_path: Path):
    """A parent turned about a center along its length carries its child with it: the parent's
    folded location places the child where OpenVSP draws it (measured 2e-17 m)."""
    vsp_io.export(vsp, _placed_pair(), tmp_path / "pair.vsp3")
    vsp.SetParmVal(vsp_io.find_geom(vsp, "Body"), "Origin", "XForm", 0.4)
    vsp.Update()
    imported = vsp_io.import_model(vsp, "Pair", [("Body", ()), ("Pod", ())])
    assert imported.segments[1].parent == "Body"
    assert _placed_off_surface_m(vsp, imported, tmp_path) < PLACED_ON_SURFACE_M


@pytest.mark.parametrize("flag", vsp_io.ATTACH_FLAGS)
def test_oml_import_child_not_in_parent_frame_refused(vsp, tmp_path: Path, flag):
    """A child attached to its parent in translation or rotation alone is refused, naming the
    flag: the definition holds a child placed in its parent's frame in both only (oml.md section
    2.1)."""
    vsp_io.export(vsp, _placed_pair(), tmp_path / "pair.vsp3")
    vsp.SetParmVal(vsp_io.find_geom(vsp, "Pod"), flag, "Attach", 0.0)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match=f"'Pod': {flag} is 0.0"):
        vsp_io.import_model(vsp, "Pair", [("Body", ()), ("Pod", ())])


def test_oml_import_child_without_its_parent_refused(vsp, tmp_path: Path):
    vsp_io.export(vsp, _placed_pair(), tmp_path / "pair.vsp3")
    with pytest.raises(vsp_io.ModelRefused, match="parent 'Body'.s frame, which is not one"):
        vsp_io.import_model(vsp, "Pair", [("Pod", ())])


def test_oml_import_component_not_in_model_refused(vsp, tmp_path: Path):
    vsp_io.export(vsp, _twin(), tmp_path / "twin.vsp3")
    with pytest.raises(vsp_io.ModelRefused, match="0 components named 'Intake'"):
        vsp_io.import_model(vsp, "Twin", [("Duct", (Z0,)), ("Intake", ())])


def test_oml_import_component_given_twice_refused(vsp, tmp_path: Path):
    vsp_io.export(vsp, _twin(), tmp_path / "twin.vsp3")
    with pytest.raises(vsp_io.ModelRefused, match="'Duct' is given twice"):
        vsp_io.import_model(vsp, "Twin", [("Duct", (Z0,)), ("Duct", ())])


def test_oml_import_segment_checks_its_own_planes(vsp, tmp_path: Path):
    """The body is symmetric about y = 0, which the duct, off the center plane, is not: each
    segment is checked against its own planes, and the duct given that plane is refused, naming
    the duct. The duct's copy is dropped here, since its plane is y = 0 too."""
    twin = _twin()
    duct = replace(twin.segments[0], copies=od.NO_COPIES)
    vsp_io.export(vsp, replace(twin, segments=(duct, twin.segments[1])), tmp_path / "twin.vsp3")
    with pytest.raises(
        vsp_io.ModelRefused, match="'Duct' is not symmetric about mirror plane 'y0'"
    ):
        vsp_io.import_model(vsp, "Twin", [("Duct", (Y0, Z0)), ("Body", (Y0, Z0))])


def test_oml_import_copy_in_component_frame_refused(vsp, tmp_path: Path):
    """With `Sym_Ancestor_Origin_Flag` off, OpenVSP copies about the component's own origin, not
    the model's; the definition holds copies in the model's frame only."""
    vsp_io.export(
        vsp,
        _with_segment(_nose(), copies=od.Copies(planes=((1.0, 0.0, 0.0),))),
        tmp_path / "own.vsp3",
    )
    geom = vsp_io.find_geom(vsp, "Nose")
    vsp.SetParmVal(geom, "Sym_Ancestor_Origin_Flag", "Sym", 0.0)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="'Nose'.*frame other than the model's"):
        vsp_io.import_segment(vsp, geom, ())


def test_oml_import_copy_in_mirror_plane_refused(vsp, tmp_path: Path):
    """A copy's plane given as a mirror plane is refused, naming the plane: the body meets its copy
    there along a crease (oml.md section 3.2)."""
    vsp_io.export(
        vsp,
        _with_segment(_nose(), copies=od.Copies(planes=((0.0, 1.0, 0.0),))),
        tmp_path / "both.vsp3",
    )
    geom = vsp_io.find_geom(vsp, "Nose")
    with pytest.raises(vsp_io.ModelRefused, match="mirror plane 'y0'"):
        vsp_io.import_segment(vsp, geom, (Y0,))


@pytest.mark.parametrize(("kind", "name"), [("STACK", "Stack")])
def test_oml_import_other_kind_refused(vsp, kind, name):
    """A component that is not a fuselage is refused naming its kind, where an ellipsoid or a
    Cobra imported as no stations and a stack raised `KeyError` (oml.md section 4; IP-OML-44)."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom(kind)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match=f"is a {name};"):
        vsp_io.import_segment(vsp, geom, ())


def test_oml_import_void_refused(vsp, tmp_path: Path):
    """A fuselage OpenVSP cuts from others as a void is refused, where it imported as a solid."""
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    vsp.SetParmVal(vsp.FindParm(geom, "Negative_Volume_Flag", "Negative_Volume_Props"), 1.0)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="'Nose': Negative_Volume_Flag"):
        vsp_io.import_segment(vsp, geom, ())


@pytest.mark.parametrize("parm", vsp_io.STATION_CURVE_DEFAULTS)
def test_oml_import_moved_station_refused(vsp, tmp_path: Path, parm):
    """A station whose curve OpenVSP moves, turns or scales is refused naming the station and the
    parameter, with no mirror plane given, so the refusal is not the symmetry check's."""
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 1)
    vsp.SetParmVal(vsp.GetXSecParm(xs, parm), vsp_io.STATION_CURVE_DEFAULTS[parm] + 0.2)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match=f"station 'station_1': {parm} is"):
        vsp_io.import_segment(vsp, geom, ())


def test_oml_import_chevron_refused(vsp, tmp_path: Path):
    """A chevron on the last station is refused naming the station, where it was caught only as
    an asymmetry about z0."""
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 3)
    vsp.SetParmVal(vsp.GetXSecParm(xs, "Chevron_Type"), 1.0)
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match="station 'station_3': it has a chevron"):
        vsp_io.import_segment(vsp, geom, ())


def test_oml_export_writes_tessellation(vsp, tmp_path: Path):
    """The definition's points around and along go out in place of OpenVSP's defaults, 17 and 6,
    and survive the reopened file (oml.md section 5; IP-OML-30)."""
    vsp_io.export(vsp, _nose(), tmp_path / "nose.vsp3")
    geom = vsp_io.find_geom(vsp, "Nose")
    surf = vsp.GetXSecSurf(geom, 0)
    along = [
        vsp.GetParmVal(vsp.GetXSecParm(vsp.GetXSec(surf, i), "SectTess_U"))
        for i in range(1, vsp.GetNumXSec(surf))
    ]
    assert vsp.GetParmVal(geom, "Tess_W", "Shape") == 201
    assert along == [50, 50, 2]


# ------------------------------------------------------------------------- round run of circles

SQUARE_SECTION = 'section = { type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01 }'
ROUND_NOSE = NOSE.replace(
    SQUARE_SECTION, 'section = { type = "circle", diameter_m = 0.1 }'
).replace('[[segment]]\nname = "Nose"\n', '[[segment]]\nname = "Nose"\nround = true\n')


def test_oml_import_round_run_round_trips(vsp, tmp_path: Path):
    """A round run of circles exports as an OpenVSP fuselage of circles, and a fuselage whose
    stations are all circles on its axis with the same controls on all sides imports as round
    (oml.md section 3.9; IP-OML-45)."""
    original = _with_segment(od.parse(ROUND_NOSE, "nose.toml"), mirror_planes=(Y0, Z0))
    assert original.segments[0].round
    vsp_io.export(vsp, original, tmp_path / "nose.vsp3")
    assert vsp_io.import_model(vsp, "Nose", [("Nose", (Y0, Z0))]) == _renamed(original)


def test_oml_import_capped_round_run_round_trips(vsp, tmp_path: Path):
    """The same round run with a round cap behind exports and imports as round, its cap with it,
    since a round segment takes every closure (oml.md section 3.9, OQ-DES-OML65; IP-OML-66)."""
    text = ROUND_NOSE.replace(
        'closure = { type = "flat" }\n[segment.station.controls.previous',
        'closure = { type = "round" }\n[segment.station.controls.previous',
    )
    original = _with_segment(od.parse(text, "nose.toml"), mirror_planes=(Y0, Z0))
    assert original.segments[0].stations[-1].closure.type is od.ClosureType.ROUND
    vsp_io.export(vsp, original, tmp_path / "nose.vsp3")
    assert vsp_io.import_model(vsp, "Nose", [("Nose", (Y0, Z0))]) == _renamed(original)


#: OpenVSP's surface sampled this many times along the body and around it.
REBUILD_GRID = 25
#: How far a rebuilt surface may lie from the first one (m).
REBUILD_M = 1e-9


def _curvature_only(sections, places_m) -> od.Segment:
    """Stations 20 mm or more apart whose two ends set a curvature of 0.2 on every side and leave
    everything else blank, as the stations between do."""
    curved = dict.fromkeys(od.Side, od.SideControls(None, None, None, 0.2))
    blank = dict.fromkeys(od.Side, od.UNSET)
    last = len(sections) - 1
    stations = tuple(
        od.Station(
            f"s{k}",
            *place,
            0 if k in (0, last) else 2,
            section,
            dict.fromkeys(od.Direction, curved if k in (0, last) else blank),
            od.OPEN,
            None if k == 0 else 11,
        )
        for k, (section, place) in enumerate(zip(sections, places_m, strict=True))
    )
    (like,) = _nose().segments
    return replace(like, name="Curved", stations=stations, mirror_planes=())


def _five_circles() -> od.Segment:
    """The circles of oml33_curvature_alone.csv, 20 mm apart."""
    diameters = (0.06, 0.08, 0.085, 0.07, 0.072)
    return _curvature_only(
        [od.Circle(d) for d in diameters], [(0.02 * k, 0.0, 0.0) for k in range(5)]
    )


def _swept_rectangles() -> od.Segment:
    """Four rounded rectangles whose centers move across the body and up it, so that the surface
    leaves every side's middle partly along the side."""
    square = replace(_nose().segments[0].stations[2].section, height_m=0.08)
    places = [(0.0, 0.0, 0.0), (0.05, 0.01, 0.004), (0.1, 0.025, 0.012), (0.15, 0.03, 0.03)]
    return _curvature_only([square] * 4, places)


def _surface(vsp, geom: str) -> np.ndarray:
    grid = np.linspace(0.0, 1.0, REBUILD_GRID)
    points = [vsp.CompPnt01(geom, 0, u, w) for u in grid for w in grid]
    return np.array([[p.x(), p.y(), p.z()] for p in points])


def test_oml_export_curvature_alone_holds_when_rebuilt(vsp, tmp_path: Path):
    """Five circles whose ends set a curvature and leave the direction blank: the export writes the
    direction the loft finds as set, so OpenVSP gives the same surface after a station is changed
    and changed back, twice, and after the file is saved and reopened; left blank, it moved by up
    to 0.256 mm (oml33_curvature_alone.csv; oml.md section 5)."""
    body = _five_circles()
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    first = _surface(vsp, geom)
    diameter = vsp.GetXSecParm(vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 2), "Circle_Diameter")
    for _ in range(2):
        vsp.SetParmVal(diameter, 0.09)
        vsp.Update()
        assert np.abs(_surface(vsp, geom) - first).max() > REBUILD_M
        vsp.SetParmVal(diameter, 0.085)
        vsp.Update()
        assert np.abs(_surface(vsp, geom) - first).max() < REBUILD_M
    path = tmp_path / "curved.vsp3"
    vsp.WriteVSPFile(str(path))
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(path))
    vsp.Update()
    (geom,) = vsp.FindGeoms()
    assert np.abs(_surface(vsp, geom) - first).max() < REBUILD_M
    assert vsp_io.readback_errors(vsp, geom, body) == []


@pytest.mark.parametrize("body", [_five_circles(), _swept_rectangles()], ids=["circles", "swept"])
def test_oml_export_curvature_alone_writes_the_found_direction(vsp, body):
    """OpenVSP's surface leaves the middle of each side of both ends in the direction the loft
    finds there: its angle, and on a body whose centers move sideways its slew, with OpenVSP's
    signs on all four sides."""
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    last = len(body.stations) - 1
    step = 1e-5

    def at(u: float, w: float) -> np.ndarray:
        p = vsp.CompPnt01(geom, 0, u, w)
        return np.array([p.x(), p.y(), p.z()])

    for k, toward, u, du in (
        (0, od.Direction.NEXT, 0.0, step),
        (last, od.Direction.PREVIOUS, 1.0, -step),
    ):
        span = loft.layout(body, 0 if k == 0 else last - 1)
        for q, side in enumerate(od.Side):
            piece = q * (len(span.a.pieces) // 4)
            h = 1e-6
            s = 0.0 if k == 0 else 1.0
            mine = loft.defining_point(span, piece, s + math.copysign(h, du), 0.0)
            mine = (mine - loft.defining_point(span, piece, s, 0.0)) / math.copysign(h, du)
            theirs = (at(u + du, q / 4) - at(u, q / 4)) / du
            cosine = mine @ theirs / np.linalg.norm(mine) / np.linalg.norm(theirs)
            assert math.degrees(math.acos(min(1.0, cosine))) < 0.05
            angle, slew, strength = loft.found_direction(body, k, toward, side)
            assert strength > 0.0
            written = vsp_io.for_openvsp(body).stations[k].controls[toward][side]
            assert written.angle_rad == angle
            assert written.slew_rad == pytest.approx(slew, abs=1e-12)
            assert written.curvature == 0.2


def _under_planes(section: str, planes: tuple[od.MirrorPlane, ...]) -> od.Definition:
    """The nose's first circle replaced by `section`, with each square given by its cell's values."""
    tables = "".join(
        f'[[segment.mirror_plane]]\nname = "{p.name}"\nnormal = {list(p.normal)}\n\n'
        for p in planes
    )
    text = NOSE.replace(
        'section = { type = "circle", diameter_m = 0.085 }', f"[segment.station.section]\n{section}"
    ).replace("[[segment.station]]\n", tables + "[[segment.station]]\n", 1)
    return od.parse(text, "nose.toml")


@pytest.mark.parametrize(
    "section",
    [
        'type = "rounded_rectangle"\nwidth_m = 0.085\nheight_m = 0.08\n'
        "corner_radius_m = { bottom_right = 0.01, top_right = 0.02 }",
        'type = "polygon"\nwidth_m = 0.085\nheight_m = 0.07\n'
        "points = [[0.2, 0.5], [0.5, 0.0], [0.3, -0.4]]\nt = [3.4, 4.0, 4.8]",
        'type = "hermite_spline"\nwidth_m = 0.085\nheight_m = 0.07\n'
        "points = [[0.2, 0.5], [0.5, 0.0], [0.0, -0.5]]\nt = [3.4, 4.0, 5.0]",
        'type = "bezier_spline"\nwidth_m = 0.085\nheight_m = 0.07\n'
        "points = [[0.0, 0.5], [0.3, 0.5], [0.5, 0.3], [0.5, 0.0], [0.5, -0.1], [0.2, -0.4], "
        "[0.0, -0.4]]\nt = [3.0, 4.0, 5.0]",
    ],
    ids=["rounded rectangle", "polygon", "hermite", "bezier"],
)
def test_oml_symmetry_cell_exports_whole_and_imports_as_its_cell(vsp, tmp_path: Path, section):
    """The export writes OpenVSP the reflected full set, and the import of it, given the planes,
    writes the cell's values and keeps the surface (oml.md section 2.3; IP-OML-56)."""
    original = _under_planes(section, (Y0,))
    vsp_io.export(vsp, original, tmp_path / "cell.vsp3")
    before = _surface(vsp, vsp_io.find_geom(vsp, "Nose"))
    imported = vsp_io.import_file(
        vsp, tmp_path / "cell.vsp3", "Nose", [("Nose", (Y0,))], tmp_path / "cell.toml"
    )
    text = (tmp_path / "cell.toml").read_text(encoding="utf-8")
    assert "left" not in text
    assert od.read(tmp_path / "cell.toml") == imported
    vsp.ClearVSPModel()
    again = vsp_io.build(vsp, od.only_segment(imported))
    assert np.abs(_surface(vsp, again) - before).max() < REBUILD_M
