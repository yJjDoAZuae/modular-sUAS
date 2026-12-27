"""The superellipse figures' values, against what `oml.md` says beside Figure 31 and OML101."""

import draw_oml_approximated as da
import numpy as np
import pytest
from oml import superellipse as se


@pytest.mark.parametrize("m", da.TOP_POWERS)
def test_a_top_is_drawn_red_exactly_where_its_curvature_needs_a_cap(m):
    _, note = da.top_kind(m)
    assert se.capped(m) == (note != "no difficulty")


@pytest.mark.parametrize(("m", "reach", "k_max"), da.CAP_PANELS)
def test_each_cap_panel_shows_its_whole_cap_and_the_cap_stays_on_the_chart(m, reach, k_max):
    half = se.half(m)
    assert 0.0 < half.cap < reach
    v = np.linspace(0.0, half.cap, 200)
    k = da.graph_curvature(*half.jets(v)[1:])
    assert k.max() <= k_max


def test_a_cap_meets_the_formula_at_its_end():
    for m, _, _ in da.CAP_PANELS:
        half = se.half(m)
        end = np.array([half.cap * (1 + 1e-9)])
        capped = da.graph_curvature(*half.jets(end)[1:])
        formula = da.graph_curvature(*se.formula_jets(m, end)[1:])
        assert capped[0] == pytest.approx(formula[0], rel=1e-3)


@pytest.mark.parametrize(
    ("p", "at", "fraction"), [(2.1, 0.02, 0.74), (2.1, 0.01, 0.69), (2.01, 0.01, 0.97)]
)
def test_curvature_beside_the_top_is_the_worked_examples(p, at, fraction):
    k = da.graph_curvature(*se.half(p).jets(np.array([at]))[1:])
    ellipse = da.graph_curvature(*se.half(2.0).jets(np.array([at]))[1:])
    assert k[0] / ellipse[0] == pytest.approx(fraction, abs=0.006)


def test_the_curve_runs_from_the_top_to_the_widest_point():
    y, z = da.superellipse_quarter(1.5, 4.0)
    assert (y[0], z[0]) == pytest.approx((0.0, 1.0))
    assert (y[-1], z[-1]) == pytest.approx((1.0, 0.0), abs=1e-6)
    assert np.abs(y**1.5 + z**4 - 1).max() < 1e-9
