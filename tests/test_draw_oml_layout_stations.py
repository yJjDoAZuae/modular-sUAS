"""The values the station and corner figures compute, against the numbers `oml.md` quotes.

Each figure prints its key numbers in its labels, and the open questions on layout quote the same
numbers in their worked examples. These tests pin the computation to those examples, so a figure
and its paragraph cannot drift apart unnoticed.
"""

import math

import draw_oml_layout_stations as ds
import pytest


def test_rounded_span_corner_reach_and_lean():
    reach = [ds.corner_reach_mm(r) for r in (40.0, 25.0, 10.0)]
    assert reach == pytest.approx([54.1, 60.4, 66.6], abs=0.05)
    assert ds.corner_lean_deg() == pytest.approx(14.0, abs=0.05)


def test_rounded_span_station_spacings():
    even = [ds.SPAN_LENGTH_MM * s for s in ds.even_shares()]
    middle = [ds.SPAN_LENGTH_MM * s for s in ds.middle_shares()]
    assert even == pytest.approx([7.1, 14.3, 21.4, 28.6, 35.7, 42.9], abs=0.05)
    assert middle == pytest.approx([9.7, 16.1, 22.1, 27.9, 33.9, 40.3], abs=0.05)


def test_tip_span_steps_along_the_outline():
    blunt = ds.tip_stations(ds.blunt_radius, "outline")
    assert blunt == pytest.approx([1.3, 5.0, 10.9, 18.8, 28.3, 38.9], abs=0.05)
    # On a cone equal steps along the outline are equal steps along the body.
    cone = ds.tip_stations(ds.cone_radius, "outline")
    assert cone == pytest.approx(ds.tip_stations(ds.cone_radius, "even"), abs=1e-3)


def test_cap_depth_and_its_rate():
    straight, tilted = math.radians(90), math.radians(70)
    assert ds.cap_depth_mm(straight) == pytest.approx(40.0, abs=1e-9)
    assert ds.cap_depth_mm(tilted) == pytest.approx(28.0, abs=0.05)
    assert ds.cap_depth_per_degree_mm(straight) == pytest.approx(0.70, abs=0.005)
    assert ds.cap_depth_per_degree_mm(tilted) == pytest.approx(0.52, abs=0.005)


def test_highest_point_of_a_turned_rectangle_lies_on_the_corner():
    turn = math.radians(ds.QUARTER_TURN_DEG)
    x, _ = ds.highest_point(turn)
    # Past the joint: inside the corner's span of x, not over the straight top.
    joint_x, _ = ds._turn((ds.QUARTER_A_MM - ds.QUARTER_R_MM, ds.QUARTER_B_MM), turn)
    assert x > joint_x


def test_fixed_plane_at_75_degrees_misses_the_inner_wall():
    x, outer_y, misses = ds.fixed_plane_cut(math.radians(75))
    assert outer_y == pytest.approx(0.288, abs=5e-4)
    assert ds.DUCT_BEND_R_M - outer_y == pytest.approx(0.71, abs=0.005)
    assert misses
    assert x == pytest.approx(math.sin(math.radians(75)), abs=1e-12)


def test_spiral_quarter_layouts():
    pieces = ds.spiral_pieces()
    total = sum(length for _, length in pieces)
    assert total == pytest.approx(82.18, abs=0.005)
    start, end = ds.spiral_corner_shares()
    assert (start, end) == pytest.approx((0.176, 0.713), abs=5e-4)
    assert ds.spiral_t_by_length(pieces[0][1]) == pytest.approx(0.193, abs=5e-4)
    assert ds.spiral_t_by_length(total - pieces[-1][1]) == pytest.approx(0.685, abs=5e-4)
    # The turns of one quarter add to a quarter turn.
    turns = 2 * ds.SPIRAL_TURN_TRANSITION_RAD + ds.SPIRAL_TURN_ARC_RAD
    assert turns == pytest.approx(math.pi / 2, abs=1e-6)


def test_spiral_gap_is_largest_inside_the_corner():
    """OQ-DES-OML97 once quoted 2.2 mm as the largest gap; that is only the gap at the corner's
    end. Sharing the corner by turn lags inside the second transition by 6.8 mm."""
    start, end = ds.spiral_corner_shares()
    assert ds.spiral_apart_mm(start) == pytest.approx(1.4, abs=0.05)
    assert ds.spiral_apart_mm(end) == pytest.approx(2.2, abs=0.05)
    assert ds.spiral_largest_apart_mm() == pytest.approx(6.8, abs=0.05)


def test_tip_rate_jump():
    across, top, bottom = ds.tip_half_axes_mm()
    assert (across, top, bottom) == pytest.approx((24.7, 36.1, 12.5), abs=0.05)
    jump = top - bottom
    assert jump == pytest.approx(23.5, abs=0.05)
    assert jump * math.sin(math.radians(ds.TIP_ROLL_DEG)) == pytest.approx(6.1, abs=0.05)


def test_narrow_corner_angles():
    assert ds.facing_angle_deg(0.01) == pytest.approx(78.7, abs=0.05)
    assert ds.facing_angle_deg(1.0) == pytest.approx(2.9, abs=0.05)
    assert ds.facing_angle_deg(12.0) == pytest.approx(0.24, abs=0.005)
    gap = math.hypot(ds.NARROW_R_MM, ds.NARROW_D_MM) - ds.NARROW_R_MM
    assert gap == pytest.approx(0.041, abs=5e-4)


def test_moved_corner_folds_only_past_its_radius():
    def arc_x_range(k):
        arc = ds.moved_corner(k)[41:100]
        return arc[0, 0], arc[-1, 0]

    # Moved less than the radius the arc runs left to right (x rising); past it, backward.
    first, last = arc_x_range(0.25)
    assert last > first
    first, last = arc_x_range(1.0)
    assert last < first
