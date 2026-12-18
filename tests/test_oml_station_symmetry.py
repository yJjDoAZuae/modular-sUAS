"""Tests for a station that names its own symmetry (oml.md section 2.3; IP-OML-58).

The station's file holds only the values of the cell its symmetry and the body's mirror planes
leave, and OpenVSP's own settings for it are written and read back. In OpenVSP the settings must
move nothing: a station written with them has the surface of the same station written without.
"""

import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import oml_export
import pytest
import test_oml_symmetry as cells
from oml import definition as od
from oml import loft, vsp_io

RIGHT = "[segment.station.controls.next.right]\nangle_rad = 0.1\nslew_rad = 0.05\n"
TOP = "[segment.station.controls.next.top]\nangle_rad = 0.2\n"
BOTTOM = "[segment.station.controls.next.bottom]\nangle_rad = -0.1\n"
WHOLE = cells.RECT + cells.HEIGHT
#: OpenVSP 3.50.5 rebuilds one station written twice to this distance, in meters.
REBUILD_M = 1e-12


@pytest.fixture(scope="module")
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _named(text: str, symmetry: str) -> str:
    return text.replace("x_m = 0.0\n", f'x_m = 0.0\nsymmetry = "{symmetry}"\n', 1)


def _free(case: str, symmetry: str) -> str:
    """A free-form station about its own symmetry, in a body without mirror planes."""
    text = re.sub(
        r'\n\[\[segment.mirror_plane\]\]\nname = "p\d"\nnormal = \[.*\]\n', "\n", cells._free(case)
    )
    return _named(text, symmetry)


CASES = {
    "rectangle, both": _named(
        cells._text("", WHOLE + "corner_radius_m = 0.01\n", RIGHT + TOP), "both"
    ),
    "rectangle, top to bottom under y = 0": _named(
        cells._text("y0", WHOLE + "corner_radius_m = { top_right = 0.02 }\n", RIGHT + TOP),
        "top_bottom",
    ),
    "keystoned rectangle, left to right": _named(
        cells._text(
            "",
            WHOLE + "corner_radius_m = { top_right = 0.02, bottom_right = 0.01 }\nkeystone = 0.4\n",
            RIGHT + TOP + BOTTOM,
        ),
        "left_right",
    ),
    "circle, both": _named(
        cells._text("", 'type = "circle"\ndiameter_m = 0.1\n', RIGHT + TOP), "both"
    ),
    "polygon, left to right": _free("polygon y0", "left_right"),
    "polygon, both": _free("polygon on both", "both"),
    "hermite, top to bottom": _free("hermite z0", "top_bottom"),
    "hermite, left to right": _free("hermite y0", "left_right"),
    "bezier, both": _free("bezier both", "both"),
    "bezier, left to right": _free("bezier y0", "left_right"),
}


def _whole(segment: od.Segment) -> od.Segment:
    """The same body with every station written whole: no plane and no symmetry named."""
    return replace(
        segment,
        mirror_planes=(),
        stations=tuple(replace(st, symmetry=None) for st in segment.stations),
    )


@pytest.mark.parametrize("case", list(CASES))
def test_oml_station_symmetry_holds_its_cell_and_is_written_back(case):
    definition = cells._read(CASES[case])
    st = od.only_segment(definition).stations[0]
    for normal in od.STATION_PLANES[st.symmetry]:
        # A chain of chords cuts a curve's corner by their sag, far below a point out of place.
        assert cells._mirror_gap_m(st, (0.0, *normal)) < 1e-7
    text = od.dumps(definition)
    assert f'symmetry = "{st.symmetry.value}"' in text
    assert cells._read(text) == definition


def test_oml_definition_named_symmetry_holds_crossed_slew():
    """The slew of a side the station's own plane crosses is that side's own value, as OpenVSP's
    ties leave it, and the station is the same one written whole."""
    segment = od.only_segment(
        cells._read(
            _named(cells._text("", WHOLE + "corner_radius_m = 0.01\n", RIGHT + TOP), "both")
        )
    )
    sides = segment.stations[0].controls[od.Direction.NEXT]
    assert sides[od.Side.RIGHT] == sides[od.Side.LEFT] == od.SideControls(0.1, 1.0, 0.05, None)
    whole = cells._text(
        "",
        WHOLE + "corner_radius_m = 0.01\n",
        RIGHT + RIGHT.replace("right", "left") + TOP + TOP.replace("top", "bottom"),
    )
    assert _whole(segment) == od.only_segment(cells._read(whole))


def test_oml_definition_mirror_plane_allows_no_crossed_slew():
    """What a station's own symmetry leaves free a body's plane does not."""
    text = cells._text("z0", WHOLE + "corner_radius_m = 0.01\n", RIGHT + TOP)
    assert cells._refused(text).field == "controls.next.right.slew_rad"


def test_oml_definition_todays_tail_square_holds_one_radius():
    text = oml_export.OML_DIR.joinpath("tail.toml").read_text(encoding="utf-8")
    definition = od.parse(text, "tail.toml")
    st = od.only_segment(definition).stations[0]
    assert st.symmetry is od.StationSymmetry.TOP_BOTTOM
    assert set(st.section.corner_radius_m.values()) == {0.01}
    assert od.dumps(definition) == text
    tied, free = od.only_segment(definition), _whole(od.only_segment(definition))
    free = replace(free, mirror_planes=tied.mirror_planes)
    for a, b in zip(loft.loft(tied), loft.loft(free), strict=True):
        assert np.array_equal(a.poles, b.poles) and np.array_equal(a.weights, b.weights)
    one = text.replace("corner_radius_m = 0.01", "corner_radius_m = { top_right = 0.01 }", 1)
    assert od.parse(one, "tail.toml") == definition
    two = one.replace("top_right = 0.01", "top_right = 0.01, bottom_right = 0.01", 1)
    with pytest.raises(od.DefinitionError) as caught:
        od.parse(two, "tail.toml")
    assert caught.value.field == "section.corner_radius_m.bottom_right"
    assert "the station's symmetry 'top_bottom'" in str(caught.value)


@pytest.mark.parametrize(
    ("planes", "value", "said"),
    [
        ("", '"diagonal"', "is not one of"),
        ("", "true", "is not one of"),
        ("y0", '"both"', "['left_right']"),
        ("nose", '"top_bottom"', "['top_bottom']"),
        ("inclined", '"left_right"', "cover it once"),
    ],
)
def test_oml_definition_bad_station_symmetry_refused(planes, value, said):
    """A name OpenVSP has no setting for, one the body's planes already give, and one that leaves
    no cell with them."""
    text = cells._text(planes, 'type = "circle"\ndiameter_m = 0.1\n')
    error = cells._refused(text.replace("x_m = 0.0\n", f"x_m = 0.0\nsymmetry = {value}\n", 1))
    assert (error.station, error.field) == ("a", "symmetry")
    assert said in str(error)


def _surface(vsp, geom: str) -> np.ndarray:
    grid = np.linspace(0.0, 1.0, 41)
    points = (vsp.CompPnt01(geom, 0, float(u), float(w)) for u in grid for w in grid)
    return np.array([(p.x(), p.y(), p.z()) for p in points])


@pytest.mark.parametrize("case", list(CASES))
def test_oml_export_named_symmetry_moves_nothing_and_imports(vsp, tmp_path: Path, case):
    definition = cells._read(CASES[case])
    segment = od.only_segment(definition)
    vsp.ClearVSPModel()
    expected = _surface(vsp, vsp_io.build(vsp, _whole(segment)))
    vsp_io.export(vsp, definition, tmp_path / "b.vsp3")  # refuses a value that reads back changed
    assert np.abs(_surface(vsp, vsp_io.find_geom(vsp, "b")) - expected).max() < REBUILD_M
    imported = od.only_segment(
        vsp_io.import_model(vsp, "b", [("b", segment.mirror_planes)])
    ).stations[0]
    assert imported.symmetry is segment.stations[0].symmetry
    assert type(imported.section) is type(segment.stations[0].section)


@pytest.mark.parametrize("shape", ["nose", "tail"])
def test_oml_export_implied_settings_leave_todays_surface(vsp, shape):
    segment = od.only_segment(od.read(oml_export.OML_DIR / f"{shape}.toml"))
    parms = vsp_io.station_parms(segment)
    assert all(p["RLSym"] == 1.0 for p in parms)
    assert [p["AllSym"] for p in parms] == [float(shape == "nose")] * len(parms)
    vsp.ClearVSPModel()
    tied = _surface(vsp, vsp_io.build(vsp, segment))
    vsp.ClearVSPModel()
    free = _surface(vsp, vsp_io.build(vsp, _whole(segment)))
    assert np.abs(tied - free).max() == 0.0


def test_oml_export_edit_curve_without_points_at_its_halves_is_not_tied(vsp):
    """OpenVSP adds points at the top and bottom of an edit curve whose halves it ties, which moves
    a curve through its points, so the setting stays off and the import reads the side ties."""
    segment = od.only_segment(cells._read(CASES["hermite, left to right"]))
    assert 3.0 not in segment.stations[0].section.t
    parms = vsp_io.station_parms(segment)[0]
    assert (parms["SymType"], parms["RLSym"]) == (0.0, 1.0)
    polygon = od.only_segment(cells._read(CASES["polygon, both"]))
    assert vsp_io.station_parms(polygon)[0]["SymType"] == 1.0


def test_oml_import_settings_that_no_symmetry_matches_are_not_named(vsp):
    """OpenVSP ties a skewed rectangle's radii and sides as any other's; its shape has none of the
    symmetry, so the station is imported whole."""
    text = cells._text("", WHOLE + "corner_radius_m = 0.01\nskew = 0.2\n")
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, od.only_segment(cells._read(text)))
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 0)
    for name, value in (("RLSym", 1.0), ("TBSym", 1.0), ("RoundedRect_RadiusSymmetryType", 3.0)):
        vsp.SetParmVal(vsp.GetXSecParm(xs, name), value)
    vsp.Update()
    st = od.only_segment(vsp_io.import_model(vsp, "b", [("b", ())])).stations[0]
    assert st.symmetry is None and st.section.skew == pytest.approx(0.2)
