"""The corner section the flat_offset figures draw, against `design_basis.md` INT-3."""

import math

import draw_flat_offset as dfo
import pytest

BORE, PANEL = (dfo.geometry(case[3]) for case in dfo.CASES)


def test_the_bore_branch_governs_at_1u_and_the_chamfer_is_its_floor():
    assert BORE["governs"] == "bore"
    assert BORE["flat_offset"] == pytest.approx(-2.65)
    assert BORE["flat_height"] == pytest.approx(0.525)
    assert dfo.chamfer_width(BORE) == pytest.approx(BORE["longeron_chamfer"], abs=0.005)


def test_the_panel_branch_pushes_the_chamfer_past_its_floor_and_the_flat_face_goes():
    assert PANEL["governs"] == "panel"
    assert PANEL["flat_offset"] == pytest.approx(-2.85)
    assert PANEL["flat_height"] == pytest.approx(0.0, abs=1e-12)
    assert dfo.chamfer_width(PANEL) == pytest.approx(1.80, abs=0.005)


def test_the_mouth_is_narrower_than_the_longeron():
    for g in (BORE, PANEL):
        mouth = g["bore_r"] * math.sqrt(2)
        assert mouth < 2 * g["longeron_radius"]
    assert BORE["bore_r"] * math.sqrt(2) == pytest.approx(2.8991, abs=5e-5)


def test_the_section_is_a_wedge_above_y_equals_x_with_the_bore_empty():
    solid = dfo.predicate(BORE)
    assert solid(-1.0, 6.0)  # inside the wedge
    assert not solid(6.0, 1.0)  # below y = x: the mirror mask
    assert not solid(0.5, 0.5)  # in the bore
    assert not solid(-1.0, -1.0)  # the third quadrant mask
