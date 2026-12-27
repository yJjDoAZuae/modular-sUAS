"""The flange chamfer and rounded corner the OQ-ARCH-13 figures draw."""

import math

import draw_flange_chamfer as dfc
import pytest

G = dfc.geometry()
C = dfc.rounded_corner(G)


def test_the_rounded_corner_touches_the_boss_and_the_wall_face():
    cx, cy = C["center"]
    bolt, r = C["bolt"], G["radius"]
    assert math.hypot(cx - bolt, cy - bolt) == pytest.approx(r + G["boss"])
    # The wall runs along the diagonal through the bolt; its face is half a wall off it.
    off_diagonal = (cy - cx) / math.sqrt(2)
    assert off_diagonal - G["wall"] / 2 == pytest.approx(r)


def test_the_marked_touch_points_lie_on_both_surfaces():
    cx, cy = C["center"]
    bolt, r = C["bolt"], G["radius"]
    bx, by = C["on_boss"]
    assert math.hypot(bx - bolt, by - bolt) == pytest.approx(G["boss"])
    assert math.hypot(bx - cx, by - cy) == pytest.approx(r)
    wx, wy = C["on_wall"]
    assert (wy - wx) / math.sqrt(2) == pytest.approx(G["wall"] / 2)
    assert math.hypot(wx - cx, wy - cy) == pytest.approx(r)


def test_the_snapshot_section_matches_the_quoted_chamfer():
    prm = dfc.load_snapshot()["params"]
    assert prm["plate_thickness"] == pytest.approx(0.8)
    assert prm["flange_chamfer"] == pytest.approx(1.0)
    assert prm["plate_thickness"] + prm["flange_chamfer"] == pytest.approx(prm["chm_top"])
    assert prm["flange_thickness"] + prm["flange_chamfer"] == pytest.approx(prm["chm_deep"])


def test_an_unknown_variant_is_refused():
    with pytest.raises(ValueError, match="no such variant"):
        dfc.geometry(9.0, "end_bolt", "3/16in")
