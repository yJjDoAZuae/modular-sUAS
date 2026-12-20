"""The equivalence check (oml.md section 6; IP-OML-14): the FreeCAD OML solid against OpenVSP's
evaluation of today's `.vsp3`, through the geometry bridge and real OpenVSP.

These tests pin that the report is complete and finite, that OpenVSP's surface at each station is
the station's exact section, that the volume and wetted area agree to well inside the gross error
the tail's length-scale bug showed (3.4 % and 9.7 %, oml.md section 2.3), and the verdicts against
the tolerances (IP-OML-16): an authored file is not judged between its stations, an exported one
is.
"""

import json
import math
from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od
from oml import equivalence, net, revolved, vsp_io
from oml import placement as pl

pytestmark = requires_freecad

#: Measured 2026-12-08: 0.0072 mm on the nose and 0.0005 mm on the tail. OpenVSP draws a circle as
#: four cubics, whose radius departs from the true one by up to 2.7e-4 of it, 0.0115 mm on the
#: nose's 85 mm circle; the bound is that, rounded up. Not a tolerance (IP-OML-16).
AT_STATIONS_MM = 0.012
#: Measured 2026-12-08: 0.01 % on the nose and 0.22 % on the tail. Not a tolerance (IP-OML-16):
#: a floor under which a missing region or a mis-scaled span cannot hide.
GROSS_RELATIVE = 0.01
MEASURES = ("at_stations", "between_stations")


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _check(vsp, definition: od.Definition, fc, source: equivalence.Source) -> dict:
    """The check of a one-segment definition against the component of its name in the open model,
    the segment placed as the definition places it."""
    segment = od.only_segment(definition)
    geom = vsp_io.find_geom(vsp, segment.name)
    return equivalence.check(vsp, geom, segment, fc, source, pl.placement(definition, segment))


@pytest.mark.parametrize("shape", ["nose", "tail"])
def test_oml_equivalence_today_nose_tail(vsp, fc, tmp_path: Path, shape):
    """Today's nose and tail against the committed `.vsp3`, a file a designer drew: the report is
    complete, and the file passes every measure judged for an authored file, the distance and the
    angle between the stations left unjudged."""
    definition = od.read(oml_export.OML_DIR / f"{shape}.toml")
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    report = _check(vsp, definition, fc, equivalence.Source.AUTHORED)
    path = tmp_path / f"{shape}_equivalence.json"
    equivalence.write(report, path)
    back = json.loads(path.read_text(encoding="utf-8"))

    assert back["body"] == definition.name and back["source"] == "authored"
    assert back["verdict"] == "pass", back["verdicts"]
    for way in equivalence.WAYS:
        assert back["verdicts"][f"between_stations.{way}"] == "not judged"
        assert back["verdicts"][f"normal_angle.{way}"] == "not judged"
    for measure in MEASURES:
        for way in ("freecad_to_openvsp", "openvsp_to_freecad"):
            stats = back[measure][way]
            assert stats["points"] > 0
            assert math.isfinite(stats["max_mm"]) and 0.0 <= stats["rms_mm"] <= stats["max_mm"]
    assert back["at_stations"]["freecad_to_openvsp"]["max_mm"] < AT_STATIONS_MM
    assert back["at_stations"]["openvsp_to_freecad"]["max_mm"] < AT_STATIONS_MM
    for total in ("volume", "wetted_area"):
        assert abs(back[total]["relative"]) < GROSS_RELATIVE
    assert back["openvsp_tessellation"]["Tess_W"] == equivalence.COMPGEOM_POINTS_ROUND
    for way in ("freecad_to_openvsp", "openvsp_to_freecad"):
        angle = back["normal_angle"][way]
        measured = angle["points"] + angle["skipped"]
        assert measured == back["between_stations"][way]["points"]
        assert 0.0 <= angle["max_rad"] <= math.pi / 2
    assert back["tolerances"]["size_m"] == pytest.approx(0.1)


def test_oml_equivalence_compgeom_measures_one_body(vsp):
    """Today's `.vsp3` holds the nose and the tail. `CompGeom` on each alone gives different
    volumes, neither of them the two together, which an unisolated run reported for both."""
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    nose = equivalence.compgeom(vsp, vsp_io.find_geom(vsp, "Nose"))
    tail = equivalence.compgeom(vsp, vsp_io.find_geom(vsp, "Tail"))
    # at 401 points around (IP-OML-31); 897707.5 mm^3 at the nose's own 201
    assert nose["volume_mm3"] == pytest.approx(897798.8, rel=1e-4)
    assert tail["volume_mm3"] == pytest.approx(594462.8, rel=1e-4)


def test_oml_equivalence_tolerances_scale_with_body():
    """Each distance tolerance is a fixed fraction of the body's largest station width or height,
    so today's tail at U = 2 gets twice the tolerance it has at U = 1; the angle and the totals do
    not scale (oml.md section 6, OQ-DES-OML24)."""
    tail = od.only_segment(od.read(oml_export.OML_DIR / "tail.toml"))
    one, two = equivalence.tolerances(tail, 1.0), equivalence.tolerances(tail, 2.0)
    assert one["size_m"] == pytest.approx(0.1)
    assert one["at_stations_mm"] == pytest.approx(0.02)
    assert one["between_stations_mm"] == pytest.approx(0.1)
    for scaled in ("size_m", "at_stations_mm", "between_stations_mm"):
        assert two[scaled] == pytest.approx(2 * one[scaled])
    for fixed in ("normal_angle_rad", "volume_relative", "wetted_area_relative"):
        assert two[fixed] == one[fixed]
    assert one["normal_angle_rad"] == pytest.approx(math.radians(3.0))


#: Measured 2026-12-16 on the check's grid: the largest angle between the normals on today's tail,
#: exported with no stations added, at x = 212.9 mm on a bottom corner; and the search between the
#: grid points, which finds 24.71 degrees at x = 219.0 mm (oml62_angle_peak.csv, oml.md
#: OQ-DES-OML62).
TAIL_EXPORT_ANGLE_DEG = 21.43
TAIL_EXPORT_PEAK_ANGLE_DEG = 24.71
TAIL_EXPORT_PEAK_X_M = 0.219


def test_oml_equivalence_reports_normal_angle(vsp, fc, tmp_path: Path):
    """The angle between the two surfaces' normals is measured at every point where the distance
    between the stations is, both ways. OpenVSP's normal has no direction at the pole of a flat
    end cap; such points are counted as skipped, not measured."""
    tail = od.read(oml_export.OML_DIR / "tail.toml")
    vsp_io.export(vsp, tail, tmp_path / "tail.vsp3")
    report = _check(vsp, tail, fc, equivalence.Source.EXPORTED)
    angles = report["normal_angle"]
    theirs = angles["openvsp_to_freecad"]
    assert math.degrees(theirs["grid_max_rad"]) == pytest.approx(TAIL_EXPORT_ANGLE_DEG, abs=0.5)
    assert theirs["skipped"] > 0
    for a in angles.values():
        assert math.isfinite(a["max_rad"])


def test_oml_equivalence_finds_angle_peak_between_samples(vsp, fc, tmp_path: Path):
    """On today's tail exported with no stations added, the check's grid reads the largest angle
    between the normals 3.3 degrees short of its peak, more than the 3 degree tolerance; the search
    between the grid points finds the peak (oml.md section 6, OQ-DES-OML62; IP-OML-67)."""
    tail = od.read(oml_export.OML_DIR / "tail.toml")
    vsp_io.export(vsp, tail, tmp_path / "tail.vsp3")
    report = _check(vsp, tail, fc, equivalence.Source.EXPORTED)
    found = report["normal_angle"]["openvsp_to_freecad"]
    assert found["max_rad"] > found["grid_max_rad"]
    assert math.degrees(found["max_rad"]) == pytest.approx(TAIL_EXPORT_PEAK_ANGLE_DEG, abs=0.3)
    assert found["at_m"][0] == pytest.approx(TAIL_EXPORT_PEAK_X_M, abs=0.003)
    assert found["searched_points"] > 0
    assert report["verdict"] == "fail"
    assert report["verdicts"]["normal_angle.openvsp_to_freecad"] == "fail"
    assert report["verdicts"]["between_stations.openvsp_to_freecad"] == "fail"


def test_oml_equivalence_compgeom_ignores_file_tessellation(vsp):
    """`CompGeom` runs at 401 points around whatever the file holds, so the tail at 17 measures
    what it does as committed, and the file's own value is left as it was."""
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    tail = vsp_io.find_geom(vsp, "Tail")
    committed = equivalence.compgeom(vsp, tail)
    vsp.SetParmVal(tail, "Tess_W", "Shape", 17.0)
    vsp.Update()
    coarse = equivalence.compgeom(vsp, tail)
    assert coarse["volume_mm3"] == pytest.approx(committed["volume_mm3"], rel=1e-12)
    assert coarse["area_mm2"] == pytest.approx(committed["area_mm2"], rel=1e-12)
    assert vsp.GetParmVal(tail, "Tess_W", "Shape") == 17.0


def test_oml_equivalence_finds_peak_between_samples(vsp, fc):
    """The nose's largest difference between its stations, 0.161 mm at x = 21.7 mm, is about 0.01
    wide in OpenVSP's parameter around the body, so the check's 64 points around fall on either side
    of it and read 0.117 mm. The search between the grid points finds it (oml.md section 6;
    IP-OML-33; the dense grid of oml24_loft_fit.csv reads 0.1608 mm)."""
    nose = od.read(oml_export.OML_DIR / "nose.toml")
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    report = _check(vsp, nose, fc, equivalence.Source.AUTHORED)
    found = report["between_stations"]["openvsp_to_freecad"]
    assert found["grid_max_mm"] == pytest.approx(0.117, abs=0.002)
    assert found["max_mm"] == pytest.approx(0.161, abs=0.002)
    assert found["at_m"][0] == pytest.approx(0.0217, abs=0.001)
    assert found["searched_points"] > 0


def _report(between_mm: float, angle_rad: float) -> dict:
    """A report of today's tail whose every measure is at its tolerance but the distance and the
    angle between the stations, which are as given."""
    tol = equivalence.tolerances(od.only_segment(od.read(oml_export.OML_DIR / "tail.toml")), 1.0)
    report = {"tolerances": tol, "at_stations": {}, "between_stations": {}, "normal_angle": {}}
    for way in equivalence.WAYS:
        report["at_stations"][way] = {"max_mm": tol["at_stations_mm"]}
        report["between_stations"][way] = {"max_mm": between_mm}
        report["normal_angle"][way] = {"max_rad": angle_rad}
    for total in ("volume", "wetted_area"):
        report[total] = {"relative": -tol[f"{total}_relative"]}
    return report


def test_oml_equivalence_authored_file_no_between_verdict():
    """An authored file differs from the loft between its stations by design, so a difference there
    far past the tolerance leaves it passing; the same report from an exported file fails, naming
    the two measures. A measure equal to its tolerance passes (oml.md section 6)."""
    report = _report(between_mm=2.3, angle_rad=math.radians(24.7))
    authored = equivalence.judge(report, equivalence.Source.AUTHORED)
    exported = equivalence.judge(report, equivalence.Source.EXPORTED)
    assert authored["verdict"] == "pass"
    assert exported["verdict"] == "fail"
    failed = sorted(k for k, v in exported["verdicts"].items() if v == "fail")
    assert failed == [
        f"{m}.{w}" for m in ("between_stations", "normal_angle") for w in equivalence.WAYS
    ]
    tol = report["tolerances"]
    at_limit = _report(tol["between_stations_mm"], tol["normal_angle_rad"])
    assert equivalence.judge(at_limit, equivalence.Source.EXPORTED)["verdict"] == "pass"


#: A pod and an ellipsoid as oml49_openvsp_components.csv measured them: OpenVSP's surfaces lie
#: within 1.57e-4 m and 3.76e-4 of the radius of the exact ones, its circles drawn as cubics.
KIND_SEGMENTS = {
    "pod": od.Segment("Pod", (), (), None, 33, kind=od.Pod(4.0, 5.0), points_along=25),
    "ellipsoid": od.Segment(
        "Ellipsoid", (), (), None, 33, kind=od.Ellipsoid((1.0, 0.5, 0.3)), points_along=25
    ),
    "ring": od.Segment(
        "Ring",
        (),
        (),
        None,
        33,
        kind=od.Revolved(od.RevolvedMode.FLOW_THROUGH, od.Ellipse(2.0, 0.4), 4.0, 0.2),
        points_along=25,
    ),
    "spindle": od.Segment(
        "Spindle",
        (),
        (),
        None,
        33,
        kind=od.Revolved(
            od.RevolvedMode.UPPER,
            od.Polygon(2.0, 1.0, ((0.5, 0.0), (0.0, -0.5), (-0.5, 0.0), (0.0, 0.5)), (0, 1, 2, 3)),
        ),
        points_along=25,
    ),
}
#: Measured 2026-12-18 by the check: the largest distance from OpenVSP's surface to the solid, in
#: mm, against at-stations tolerances of 0.32 mm for the pod, 0.2 mm for the ellipsoid and 0.9 mm for
#: the ring. A spindle is two cones, pointed at both ends and creased at its widest.
KIND_SURFACE_MM = {"pod": 0.1569, "ellipsoid": 0.1869, "ring": 0.4854, "spindle": 0.098}
#: The tapered Cobra of test_oml_cobra.py: its nose section is the widest, 2 x 0.6 m.
COBRA_SIZE_M = 1.2


@pytest.mark.parametrize("name", sorted(KIND_SEGMENTS))
def test_oml_equivalence_kind_whole_surface(vsp, fc, tmp_path: Path, name):
    """A segment without stations, exported, is measured over its whole surface both ways and
    judged against the at-stations tolerance; the report names where the largest difference is
    (oml.md section 6, OQ-DES-OML68)."""
    segment = KIND_SEGMENTS[name]
    definition = od.Definition(segment.name, (segment,), None)
    vsp_io.export(vsp, definition, tmp_path / f"{name}.vsp3")
    report = _check(vsp, definition, fc, equivalence.Source.EXPORTED)
    assert report["kind"] == type(segment.kind).__name__.lower()
    assert "at_stations" not in report and "between_stations" not in report
    for way in equivalence.WAYS:
        stats = report["surface"][way]
        assert stats["points"] > 0 and len(stats["at_m"]) == 3
        assert 0.0 <= stats["rms_mm"] <= stats["max_mm"]
    assert report["surface"]["openvsp_to_freecad"]["searched_points"] > 0
    assert report["surface"]["openvsp_to_freecad"]["max_mm"] == pytest.approx(
        KIND_SURFACE_MM[name], rel=0.02
    )
    for way in equivalence.WAYS:
        # the two poles skipped, where the surface closes to a point. A ring has none, but OpenVSP
        # gives no normal along its front and rear edges, where it bunches its parameter
        assert report["normal_angle"][way]["skipped"] > 0
    assert report["verdict"] == "pass", report["verdicts"]


def test_oml_equivalence_lists_approximated_sections(vsp, fc, tmp_path: Path):
    """A section fitted to its formula is listed as approximated, with how far the fit is from it
    and where it smooths the formula's step in curvature (OQ-DES-OML58); an exact one is not."""
    section = od.Naca4Digit(1.0, 0.12, True, 0.02, 0.4)
    kind = od.Revolved(od.RevolvedMode.FLOW_THROUGH, section, 2.0, 0.0)
    segment = od.Segment("Duct", (), (), None, 33, kind=kind, points_along=25)
    definition = od.Definition("Duct", (segment,), None)
    vsp_io.export(vsp, definition, tmp_path / "duct.vsp3")
    report = _check(vsp, definition, fc, equivalence.Source.EXPORTED)
    assert report["verdict"] == "pass", report["verdicts"]
    assert [f["surface"] for f in report["approximated"]] == ["lower", "upper"]
    for fitted in report["approximated"]:
        assert 6 < fitted["poles"] < 40
        assert 0.0 < fitted["distance_mm"] <= 2e-5 * report["tolerances"]["size_m"] * 1e3
        assert 0.0 < fitted["curvature"] <= 0.01
        assert 0.0 < fitted["step"] < 0.01
        assert 0.0 < fitted["smoothed_over_mm"] < 200.0
    exact = od.Revolved(od.RevolvedMode.FLOW_THROUGH, od.Naca4Digit(1.0, 0.12, True), 2.0, 0.0)
    assert revolved.approximations(exact) == []


def test_oml_equivalence_kind_sizes():
    """A kind's size is the largest width or height it reaches along its body: a pod's diameter,
    an ellipsoid's larger cross radius twice, a Cobra's from its formula (oml.md section 6)."""
    pod_size = equivalence.body_size_m(KIND_SEGMENTS["pod"], 1.0)
    assert pod_size == pytest.approx(2 * 4.0 / 5.0)
    assert equivalence.body_size_m(KIND_SEGMENTS["ellipsoid"], 2.0) == pytest.approx(2.0 * 1.0)
    tapered = od.Cobra(1.0, 2.0, 0.6, 0.5, 0.4, 3.0, 2.5, 3.0, 0.3, 0.25, 0.2, 4.0, 3.0)
    cobra = od.Segment("Cobra", (), (), None, 33, kind=tapered, points_along=25)
    assert equivalence.body_size_m(cobra, 1.0) == pytest.approx(COBRA_SIZE_M, rel=1e-6)
    assert equivalence.tolerances(cobra, 1.0)["at_stations_mm"] == pytest.approx(
        2e-4 * COBRA_SIZE_M * 1e3, rel=1e-6
    )


def test_oml_equivalence_kind_surface_judged_at_stations_tolerance():
    """A segment without stations is judged on its whole surface against the at-stations
    tolerance whether its file was exported or authored; over it, the report fails naming the
    surface (OQ-DES-OML68)."""
    tol = equivalence.tolerances(KIND_SEGMENTS["pod"], 1.0)
    for over in (False, True):
        d = tol["at_stations_mm"] * (1.5 if over else 1.0)
        report = {
            "tolerances": tol,
            "surface": {way: {"max_mm": d} for way in equivalence.WAYS},
            "normal_angle": {way: {"max_rad": 0.0} for way in equivalence.WAYS},
            "volume": {"relative": 0.0},
            "wetted_area": {"relative": 0.0},
        }
        for source in equivalence.Source:
            judged = equivalence.judge(report, source)
            assert judged["verdict"] == ("fail" if over else "pass")
            failed = sorted(k for k, v in judged["verdicts"].items() if v == "fail")
            assert failed == ([f"surface.{w}" for w in equivalence.WAYS] if over else [])
            assert not any(k.startswith("at_stations") for k in judged["verdicts"])


def _cobra_report(vsp, fc, kind: od.Cobra) -> dict:
    cobra = od.Segment("Cobra", (), (), None, 33, kind=kind, points_along=25)
    vsp.ClearVSPModel()
    vsp_io.build(vsp, cobra)
    return _check(vsp, od.Definition("Cobra", (cobra,), None), fc, equivalence.Source.EXPORTED)


def test_oml_equivalence_cobra_fails_at_its_nose(vsp, fc):
    """OpenVSP's default Cobra, exported, fails the check where OpenVSP's surface leaves the formula,
    in its first span behind the tip, and the report says where (oml.md section 6, OQ-DES-OML69).
    Its solid is listed as approximated, with the errors the fit reached. FreeCAD's volume and area
    are the formula's: half a sphere and a cylinder of radius 1 m."""
    report = _cobra_report(vsp, fc, od.Cobra(1, 2, 1, 1, 1, 2, 2, 1, 1, 1, 1, 2, 2))
    assert report["verdict"] == "fail"
    tolerance = report["tolerances"]["at_stations_mm"]
    for way in equivalence.WAYS:
        worst = report["surface"][way]
        assert 5.0 < worst["max_mm"] / tolerance < 50.0
        assert worst["at_m"][0] < 2.0 / 24
    [fitted] = report["approximated"]
    assert fitted["distance_mm"] < 2e-5 * 2000.0 and fitted["curvature"] < 0.01
    assert fitted["caps"] == {"upper": [0.0, 0.0], "lower": [0.0, 0.0]}
    assert report["volume"]["freecad_mm3"] == pytest.approx(5 / 3 * math.pi * 1e9, rel=5e-5)
    assert report["wetted_area"]["freecad_mm2"] == pytest.approx(5 * math.pi * 1e6, rel=5e-5)


def test_oml_equivalence_wider_aft_cobra_fails_along_its_aft_body(vsp, fc):
    """A Cobra wider aft than at its nose fails along its aft body as well, where OpenVSP's line
    starts short of the tangent point: by 4.6e-4 of the size (oml.md section 6)."""
    kind = od.Cobra(0.8, 2.5, 0.3, 0.3, 0.3, 2.0, 2.0, 2.0, 0.6, 0.5, 0.5, 2.0, 2.0)
    report = _cobra_report(vsp, fc, kind)
    assert report["verdict"] == "fail"
    solid = fc.module("oml_solid")
    segment = od.Segment("Cobra", (), (), None, 33, kind=kind, points_along=25)
    built = solid.build(net.control_net(segment, 1.0, pl.IDENTITY))
    geom = vsp.FindGeoms()[0]
    aft = []
    for u in np.linspace(0.0, 0.5, 41):
        for w in np.linspace(0.0, 1.0, 16, endpoint=False):
            p = vsp.CompPnt01(geom, 0, float(u), float(w))
            if 0.8 < p.x() < 2.6:
                aft.append([p.x() * 1e3, p.y() * 1e3, p.z() * 1e3])
    worst = max(solid.distances_to_solid_mm(built, aft))
    assert worst == pytest.approx(4.6e-4 * 1200.0, rel=0.15)
    assert worst > report["tolerances"]["at_stations_mm"]
