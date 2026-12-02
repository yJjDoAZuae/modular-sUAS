"""Tests for vsp_loft_replica.py: the facts doc/design/oml.md section 2.4 states from it.

The replica was confirmed against OpenVSP 3.50.5's own surface (to 2e-12 mm on today's nose and
tail) by a reconstruction that needs OpenVSP's API and so does not run here. These pin the
replica's outputs that the design document quotes, so a change to it that would falsify the
document fails here first.
"""

import math

import numpy as np
import pytest
import vsp_loft_replica as rp


def test_rounded_rectangle_square_has_88_junctions_after_reapproximation():
    assert len(rp.rounded_rectangle_junctions(0.1, 0.1, 0.01, True)) - 1 == 88


def test_rounded_rectangle_30_by_60_has_122_junctions_after_reapproximation():
    assert len(rp.rounded_rectangle_junctions(0.03, 0.06, 0.01, True)) - 1 == 122


def test_circle_junctions_are_every_half_unit():
    assert rp.circle_junctions() == [k / 2 for k in range(9)]


def test_reapproximation_crowds_junctions_at_an_arc_end():
    jt = rp.rounded_rectangle_junctions(0.1, 0.1, 0.01, True)
    near_arc_end = [t for t in jt if abs(t - 0.4) < 0.02]
    mid_side = [t for t in jt if 0.05 < t < 0.3]
    assert len(near_arc_end) == 7
    assert len(mid_side) <= 1


def test_key_corner_puts_the_corner_midpoint_at_half_a_quarter():
    par = rp.rounded_rectangle(0.03, 0.06, 0.01, True)
    corner_center = np.array([0.03 - 0.01, -0.03 + 0.01])
    mid = par.point(0.5)
    assert np.linalg.norm(mid - corner_center) == pytest.approx(0.01, rel=1e-9)
    assert math.degrees(
        math.atan2(-(mid - corner_center)[1], (mid - corner_center)[0])
    ) == pytest.approx(45.0)


def test_without_key_corner_the_corner_sits_at_its_length_fraction():
    par = rp.rounded_rectangle(0.03, 0.06, 0.01, False)
    corner_center = np.array([0.03 - 0.01, -0.03 + 0.01])
    mid = par.point(2.0 / 3.0)
    assert np.linalg.norm(mid - corner_center) == pytest.approx(0.01, rel=1e-9)


def test_arc_runs_at_pi_over_four_of_the_side_speed_on_a_square():
    par = rp.rounded_rectangle(0.1, 0.1, 0.01, True)
    side = np.linalg.norm(par.derivative(0.2))
    arc = np.linalg.norm(par.derivative(0.45))
    assert side == pytest.approx(0.1)
    assert arc / side == pytest.approx(math.pi / 4, rel=0.01)


def test_circle_point_is_on_the_circle_at_its_junctions():
    for t in (0.0, 1.0, 2.0, 3.0):
        assert np.linalg.norm(rp.circle_point(0.0425, t)) == pytest.approx(0.0425)


def test_circle_covers_18_degrees_between_t_0_4_and_0_6():
    a = rp.circle_point(1.0, 0.4)
    b = rp.circle_point(1.0, 0.6)
    angle = math.degrees(math.acos(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))))
    assert angle == pytest.approx(17.6, abs=0.1)


@pytest.mark.parametrize(("samples", "minimum"), [(4, 0.97227), (8, 0.99885)])
def test_sampled_unit_field_sags_between_samples(samples, minimum):
    knots = np.linspace(0, 4, samples + 1)
    values = np.array([[math.cos(math.pi * k / 2), math.sin(math.pi * k / 2)] for k in knots])
    field = rp.periodic_spline(knots, values)
    mags = [np.linalg.norm(field(t)) for t in np.linspace(0, 4, 801)]
    assert min(mags) == pytest.approx(minimum, abs=1e-4)


def test_periodic_spline_interpolates_and_wraps():
    knots = [0.0, 1.0, 2.0, 3.0, 4.0]
    values = np.array([1.0, 3.0, -2.0, 0.5, 1.0])
    f = rp.periodic_spline(knots, values)
    for k, v in zip(knots, values, strict=True):
        assert float(f(k)) == pytest.approx(v)
    assert float(f(4.3)) == pytest.approx(float(f(0.3)))
