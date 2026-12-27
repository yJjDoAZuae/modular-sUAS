"""The flange fillets the OQ-ARCH-14 figures draw, against the values their captions quote."""

import math

import draw_fillet_scope as dfs
import pytest

FLANGE = dfs.load(dfs.FLANGE_BRANCH[0])
BOLT = dfs.load(dfs.BOLT_BRANCH[0])


def test_the_section_areas_are_the_closed_forms_freecad_migration_quotes():
    built, fillet = dfs.BUILT_OVER_R2, dfs.FILLET_OVER_R2
    assert built == pytest.approx(0.06441, abs=5e-6)
    assert fillet == pytest.approx(0.02151, abs=5e-6)
    assert round(100 * dfs.FILLET_FRACTION) == 33
    assert round(100 * (1 - dfs.FILLET_FRACTION)) == 67


def test_each_variant_takes_its_own_branch_of_the_conditional():
    f, b = FLANGE["params"], BOLT["params"]
    assert f["gtw_start"] == pytest.approx(f["flange_inner_x"])
    assert f["flange_inner_x"] + f["bolt_offset"] == pytest.approx(8.80)
    assert b["gtw_start"] == pytest.approx(-b["bolt_offset"])
    assert -b["bolt_offset"] - b["flange_inner_x"] == pytest.approx(2.30)


def test_the_outer_corner_center_is_each_face_minus_the_radius():
    p = FLANGE["params"]
    r = p["flange_fillet_radius"]
    assert p["ocf_cx"] == pytest.approx(p["flange_inner_x"] - r)
    assert p["ocf_cy"] == pytest.approx(p["flange_y"] - r)


def test_the_bolt_hole_removes_the_fillet_only_in_the_small_variant():
    assert dfs.faces(FLANGE, "flange", "GreebleToWebFilletInPart")
    assert not dfs.faces(BOLT, "flange", "GreebleToWebFilletInPart")


def test_the_greeble_fillet_arc_is_tangent_to_the_web_face():
    p = FLANGE["params"]
    web_c = p["gtw_ey"] - p["gtw_ex"]
    distance = (p["gtw_cy"] - p["gtw_cx"] - web_c) / math.sqrt(2)
    assert abs(distance) == pytest.approx(p["flange_fillet_radius"])
