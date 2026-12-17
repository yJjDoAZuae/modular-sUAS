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

import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od
from oml import equivalence, vsp_io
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
