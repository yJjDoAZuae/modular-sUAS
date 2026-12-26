"""The values the airfoil figures compute, against the numbers `oml.md` quotes beside them.

Each figure states its key numbers in its labels (the 6A step and where it falls, the 16-series
slope at the nose, the 2112's corners, the Karman-Trefftz curvature); they are computed from the
published definitions, so these tests pin the computation to the document's worked examples.
"""

import math

import draw_oml_layout_airfoils as da
import numpy as np
import pytest


def test_six_a_changeover_and_step():
    xs, step = da.six_a_changeover()
    assert xs == pytest.approx(0.8744, abs=5e-5)
    assert step * 1e4 == pytest.approx(5.9, abs=0.05)
    assert da.six_a_front_slope(xs) == pytest.approx(-da.SIX_A_SLOPE, abs=1e-9)


def test_six_a_tangent_touches_the_front():
    xt, slope = da.six_a_tangent()
    assert xt == pytest.approx(0.8627, abs=5e-5)
    assert da.six_a_front(xt) == pytest.approx(slope * (1 - xt), abs=1e-12)


def test_sixteen_series_slope_and_curvature_near_the_nose():
    _, slope, *_ = da.sixteen_mean_line(1e-6)
    assert math.degrees(math.atan(slope)) == pytest.approx(12.4, abs=0.05)
    q = da.sixteen_quartic()
    assert math.degrees(math.atan(q.deriv()(0.0))) == pytest.approx(7.37, abs=0.005)
    x = np.linspace(0, da.SIXTEEN_HELD, 2001)
    kappa = np.abs(q.deriv(2)(x)) / (1 + q.deriv()(x) ** 2) ** 1.5
    assert kappa.max() == pytest.approx(18.6, abs=0.05)
    assert float(da.sixteen_mean_line(0.5)[0]) == pytest.approx(0.0110, abs=5e-5)


def test_sixteen_series_half_thickness_peaks_at_half_the_chord():
    x = np.linspace(0.01, 0.99, 981)
    t = da.sixteen_half_thickness(x)
    assert x[np.argmax(t)] == pytest.approx(0.5, abs=0.002)
    assert t.max() == pytest.approx(da.SIXTEEN_THICKNESS / 2, rel=1e-6)


def test_four_digit_corners_and_the_lower_surfaces_jump():
    """oml.md: the upper surface turns 1.46°, the lower 2.13° with J = 4.09 per chord."""
    assert da.corner(1)[0] == pytest.approx(1.46, abs=0.005)
    turn, jump = da.corner(-1)
    assert turn == pytest.approx(2.13, abs=0.005)
    assert jump == pytest.approx(4.09, abs=0.01)


def test_karman_trefftz_curvature_against_the_documents_table():
    kt = da.karman_trefftz()
    assert kt.n == pytest.approx(1.944, abs=5e-4)
    assert abs(kt.curvature(np.array([kt.nose_angle]))[0]) == pytest.approx(50.9, abs=0.05)
    for distance, quoted in ((1e-3, 3.4), (1e-5, 36.4), (1e-6, 113), (1e-7, 346)):
        k = abs(kt.curvature(np.array([kt.angle_at(distance, 1)]))[0])
        assert k == pytest.approx(quoted, rel=0.01)
    assert kt.passes_nose() == pytest.approx(5e-6, rel=0.1)


def test_power_label_writes_decades_with_superscripts():
    from figures.chart import power_label

    assert (
        power_label(1e-6) == "10⁻⁶" and power_label(1e4) == "10⁴" and power_label(5e-6) == "5e-06"
    )
