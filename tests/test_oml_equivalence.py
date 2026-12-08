"""The equivalence check (oml.md section 6; IP-OML-14): the FreeCAD OML solid against OpenVSP's
evaluation of today's `.vsp3`, through the geometry bridge and real OpenVSP.

The check carries no verdict until IP-OML-16 sets the four tolerances, so these tests pin what does
not depend on them: the report is complete and finite, OpenVSP's surface at each station is the
station's exact section, and the volume and wetted area agree to well inside the gross error the
tail's length-scale bug showed (3.4 % and 9.7 %, oml.md section 2.3).
"""

import json
import math
from pathlib import Path

import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od
from oml import equivalence, vsp_io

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


@pytest.mark.parametrize("shape", ["nose", "tail"])
def test_oml_equivalence_today_report_complete(vsp, fc, tmp_path: Path, shape):
    definition = od.read(oml_export.OML_DIR / f"{shape}.toml")
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    report = equivalence.check(vsp, vsp_io.find_geom(vsp, definition.name), definition, fc)
    path = tmp_path / f"{shape}_equivalence.json"
    equivalence.write(report, path)
    back = json.loads(path.read_text(encoding="utf-8"))

    assert back["body"] == definition.name and back["verdict"] is None
    for measure in MEASURES:
        for way in ("freecad_to_openvsp", "openvsp_to_freecad"):
            stats = back[measure][way]
            assert stats["points"] > 0
            assert math.isfinite(stats["max_mm"]) and 0.0 <= stats["rms_mm"] <= stats["max_mm"]
    assert back["at_stations"]["freecad_to_openvsp"]["max_mm"] < AT_STATIONS_MM
    assert back["at_stations"]["openvsp_to_freecad"]["max_mm"] < AT_STATIONS_MM
    for total in ("volume", "wetted_area"):
        assert abs(back[total]["relative"]) < GROSS_RELATIVE
    assert back["openvsp_tessellation"]["Tess_W"] > 0


def test_oml_equivalence_compgeom_measures_one_body(vsp):
    """Today's `.vsp3` holds the nose and the tail. `CompGeom` on each alone gives different
    volumes, neither of them the two together, which an unisolated run reported for both."""
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    nose = equivalence.compgeom(vsp, vsp_io.find_geom(vsp, "Nose"))
    tail = equivalence.compgeom(vsp, vsp_io.find_geom(vsp, "Tail"))
    assert nose["volume_mm3"] == pytest.approx(897707.5, rel=1e-4)
    assert tail["volume_mm3"] == pytest.approx(594462.8, rel=1e-4)
