"""The two register rows the figures draw, against the values `dimension_scheme.md` quotes."""

import draw_register_rows as drr
import pytest


def test_row2_socket_radius_is_the_sum_of_four_terms():
    r1, r2, r3, r4 = drr.socket_radii()
    assert (r1, r2, r3) == pytest.approx((2.0, 2.05, 3.25))
    assert r4 == pytest.approx(3.3)


def test_row5_face_position_ignores_corner_radius_and_its_span_uses_it():
    d = drr.bulkhead_face()
    assert d["face"] == pytest.approx(45.1375)
    assert d["span"] == pytest.approx(32.7375)
    assert d["face"] == pytest.approx(
        drr.P["unit_width"] / 2 - drr.P["panel_thickness"] - drr.P["panel_tolerance"]
    )
