"""The values the span figures compute, against the numbers `oml.md` quotes beside them.

OML76, OML79 and OML95 are measured on bodies the loft builds, so these tests also pin the
loft's behavior on the documents' worked examples.
"""

import math

import draw_oml_layout_spans as ds
import numpy as np
import pytest
from oml import definition as od


@pytest.mark.parametrize(("angle", "largest", "at_mm"), [(-10.0, 1.94, 21), (-30.0, 4.43, 20)])
def test_crease_along_span(angle, largest, at_mm):
    pts = ds.crease_along(angle)
    x, top = max(pts, key=lambda p: p[1])
    assert top == pytest.approx(largest, abs=0.005)
    assert x * 1000 == pytest.approx(at_mm, abs=1)
    # No crease between the two squares, whose sides are parallel.
    assert max(c for x_m, c in pts if x_m > 0.0501) < 1e-5  # degrees: rounding only


def test_joint_cut_smooth_at_the_station_and_turned_between():
    a, b, joint, at_station = ds.joint_cut_mm(1.0)
    assert at_station < 1e-3  # degrees: the station's own outline is smooth at its joints
    a, b, joint, between = ds.joint_cut_mm(ds.CREASE_PEAK_FRACTION)
    assert between == pytest.approx(2.45, abs=0.005)
    # The cut is a plane section: both pieces end at the joint.
    assert a[-1] == pytest.approx(b[0], abs=1e-9)


@pytest.mark.parametrize(("share", "k"), [(0.0, 2), (1.0, 3), (1.0, 8), (0.5, 3)])
def test_push_rate_corrections_are_continuous_at_the_joint(share, k):
    s_over_r = 50 * math.sin(math.radians(-10.0)) / 10.0
    slopes = ds.side_slopes()
    e = 1e-9
    built = ds.push_rate(np.array([-e, e]), s_over_r, None)
    assert built[1] - built[0] == pytest.approx(-s_over_r)  # the step that creases: 0.868
    fixed = ds.push_rate(np.array([-e, e]), s_over_r, share, k, slopes)
    assert fixed[1] - fixed[0] == pytest.approx(0.0, abs=1e-6)
    # The side supplies its share of the corner's rate at the joint.
    assert fixed[0] == pytest.approx(-share * s_over_r, abs=1e-6)
    # No correction changes the rate where it is not added: zero at the half side's middle, and
    # the corner's own rate at its middle for a side correction.
    middle = ds.push_rate(np.array([-1.0, 0.5]), s_over_r, share, k, slopes)
    assert middle[0] == pytest.approx(0.0, abs=1e-12)
    if share == 1.0:
        assert middle[1] == pytest.approx(-s_over_r)


def test_circle_pieces_and_spread():
    half, corner = ds.circle_pieces()
    assert math.degrees(half) == pytest.approx(37.6, abs=0.05)
    assert math.degrees(corner) == pytest.approx(14.8, abs=0.05)
    assert 2 * half + corner == pytest.approx(math.pi / 2)
    assert ds.spread(half, 1) == pytest.approx(0.356, abs=5e-4)
    assert ds.spread(half, 2) == pytest.approx(0.349, abs=5e-4)
    for alternative in (1, 2):
        assert ds.spread(0.0, alternative) == pytest.approx(0.0, abs=1e-12)
        assert ds.spread(math.pi / 2, alternative) == pytest.approx(1.0, abs=1e-12)


def test_arc_parameter_runs_from_zero_to_one():
    assert ds.arc_parameter(0.0, 1.0) == pytest.approx(0.0)
    assert ds.arc_parameter(0.5, 1.0) == pytest.approx(0.5)
    assert ds.arc_parameter(1.0, 1.0) == pytest.approx(1.0)
    assert ds.arc_parameter(math.radians(30.0), math.pi / 2) == pytest.approx(0.341, abs=5e-4)


@pytest.mark.parametrize("psi", [0.0, 0.2, 0.5, 0.9, 1.0])
def test_facing_angle_inverts_the_quarter_parameter(psi):
    assert ds.arc_parameter(ds.facing_angle(psi), math.pi / 2) == pytest.approx(psi, abs=1e-12)


def test_superellipse_alternatives_agree_and_depart_from_the_facing_direction():
    pts, phis, rule, alts, cuts = ds.super_quarter()
    # The loft cuts the quarter at the rectangle's length shares in its own parameter, so
    # alternatives 1 and 2 give the same fraction, to the layout's own rounding of its cuts.
    assert np.max(np.abs(alts[0] - alts[1])) < 1e-5
    assert phis[0] == pytest.approx(0.0, abs=1e-9)
    assert phis[-1] == pytest.approx(math.pi / 2, abs=1e-9)
    assert math.degrees(ds.super_shift()) == pytest.approx(16.9, abs=0.05)


def test_partly_set_corner_directions():
    before, after = ds.corner_directions(2)
    assert abs(ds._angle_deg(after) - ds._angle_deg(before)) == pytest.approx(1.50, abs=0.005)
    before, after = ds.corner_directions(4)
    assert ds._angle_deg(after) == pytest.approx(ds._angle_deg(before))
    assert math.hypot(*after) / math.hypot(*before) == pytest.approx(2.5)


def test_partly_set_export_found_directions():
    back = ds.found_right(od.Direction.PREVIOUS)
    ahead = ds.found_right(od.Direction.NEXT)
    assert math.degrees(back.angle_rad) == pytest.approx(-5.71, abs=0.005)
    assert back.strength == pytest.approx(1.0, abs=1e-9)
    assert math.degrees(ahead.angle_rad) == pytest.approx(-16.70, abs=0.005)
    assert ahead.strength == pytest.approx(1.039, abs=5e-4)


def test_ring_volumes():
    """OQ-DES-OML80 once quoted the segment's centroid as 4.03 mm and its sweep as 10,349 mm^3;
    unrounded it is 4.036 mm and 10,367 mm^3, which accounts for the built solid's excess."""
    area, beyond = ds.ring_beyond()
    assert area == pytest.approx(408.75, abs=0.005)
    assert beyond == pytest.approx(4.036, abs=5e-4)
    signed = ds.ring_signed_mm3()
    assert signed == pytest.approx(1_973_921, abs=0.5)
    sweep = 2 * math.pi * area * beyond
    assert sweep == pytest.approx(10_367, abs=0.5)
    assert ds.RING_BUILT_MM3 - signed == pytest.approx(sweep, abs=1)


@pytest.mark.parametrize(("s", "radius_mm"), [(0.25, 1.553), (0.5, 7.5), (0.75, 13.447)])
def test_sharp_to_round_loft_rounds_at_once(s, radius_mm):
    """The loft blends the square corner's point with the round corner's arc, so the corner is an
    arc of radius g(s) r: measured on the section the loft builds, by how far it cuts in along
    the diagonal, r (sqrt 2 - 1)."""
    yz = ds.lofted_quadrant_mm(s)
    half = ds.SOFTEN_WIDTH_M * 500
    cut = half * math.sqrt(2) - max(yz.sum(1)) / math.sqrt(2)
    assert cut / (math.sqrt(2) - 1) == pytest.approx(radius_mm, abs=0.002)
    assert ds.corner_radius_mm(s) == pytest.approx(radius_mm, abs=0.001)


@pytest.mark.parametrize(
    ("s", "turn_deg"), [(0.0, 90.0), (0.25, 82.75), (0.5, 49.45), (0.75, 10.25), (1.0, 0.0)]
)
def test_sharp_to_round_crease_fades(s, turn_deg):
    assert ds.crease_angle_deg(s) == pytest.approx(turn_deg, abs=0.005)


def test_sharp_to_round_hold_keeps_the_corner_square_then_rounds():
    assert ds.held_fraction(0.3) == 0.0
    assert ds.held_fraction(ds.SOFTEN_HOLD) == 0.0
    assert ds.held_fraction(0.75) == pytest.approx(0.5)
    assert ds.held_fraction(1.0) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("slopes", "seconds"),
    [((1.0, 1.0), (None, None)), ((0.67, 0.93), (None, 0.0)), ((1.07, 1.04), (0.0, None)),
     ((1.13, 1.09), (0.0, 0.0)), ((4.05, 1.0), (None, 0.0)), ((0.92, 0.8), (0.5, None))],
)  # fmt: skip
def test_held_polynomial_meets_its_ends(slopes, seconds):
    c = ds.held_polynomial(slopes, seconds)
    k = len(c) - 1
    assert c[0] == 0.0 and c[-1] == 1.0
    assert np.all(np.diff(c) >= 0.0)
    assert k * (c[1] - c[0]) == pytest.approx(slopes[0])
    assert k * (c[-1] - c[-2]) == pytest.approx(slopes[1])
    for end, second in enumerate(seconds):
        if second is not None:
            assert ds._second(c, end) == pytest.approx(second, abs=1e-12)


def test_side_middle_shares_its_speed_ratio():
    a, b = ds.side_middles(ds.keystone_body())
    assert a.ratio == pytest.approx(b.ratio, rel=1e-12)
    assert a.lengths == pytest.approx((0.04, 0.04))


@pytest.mark.parametrize(
    ("variant", "square", "keystoned"),
    [("as built", 0.795, 0.134), ("1", 0.0, 0.0), ("2", 0.0, 0.0), ("3", 0.0, 0.0),
     ("4", 0.464, 0.464)],
)  # fmt: skip
def test_side_middle_kinks(variant, square, keystoned):
    assert ds.kink(variant) == pytest.approx((square, keystoned), abs=1e-3)


def test_side_middle_step_is_zero_at_the_stations_and_largest_between():
    pts = ds.middle_step()
    assert pts[0][1] < 1e-8 and pts[-1][1] < 1e-8
    s, top = max(pts, key=lambda p: p[1])
    assert top == pytest.approx(2.07e-3, rel=0.01)
    assert s == pytest.approx(0.525)
