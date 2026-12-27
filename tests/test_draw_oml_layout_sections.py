"""The values the section-type figures compute, against the numbers `oml.md` quotes beside them.

Each open question's worked example quotes the numbers its figure draws; these tests pin the
figure's computation to them. OML72's figure samples OpenVSP and is covered by
`test_figure_scripts`; its own construction (the general section's handles) is checked here.
"""

import math

import draw_oml_layout_sections as ds
import numpy as np
import pytest
from figures.geometry import bezier_points, bezier_tangent


def test_sharp_point_parts_of_e():
    assert ds.sharp_length_mm() == pytest.approx(50.99, abs=0.005)
    assert ds.e_normal_mm(ds.SHARP_TOP_DEG) == pytest.approx(25.48, abs=0.005)
    assert ds.e_normal_mm(ds.SHARP_SIDE_DEG) == pytest.approx(25.40, abs=0.005)
    assert ds.e_along_mm(ds.SHARP_TOP_DEG) == pytest.approx(0.890, abs=5e-4)
    assert ds.e_along_mm(ds.SHARP_SIDE_DEG) == pytest.approx(2.222, abs=5e-4)


def test_sharp_point_alternatives_on_the_example():
    mean = ds.mean_along_mm()
    assert mean == pytest.approx(1.556, abs=5e-4)
    assert ds.tipped_deg(ds.SHARP_TOP_DEG) == pytest.approx(3.49, abs=0.005)
    assert ds.tipped_deg(ds.SHARP_SIDE_DEG) == pytest.approx(3.51, abs=0.005)
    assert mean / ds.e_along_mm(ds.SHARP_TOP_DEG) == pytest.approx(1.75, abs=0.005)
    assert mean / ds.e_along_mm(ds.SHARP_SIDE_DEG) == pytest.approx(0.70, abs=0.005)


def test_general_section_handles_meet_the_widest_point_at_the_angles_set():
    up, lo = ds.GENERAL_LOWERED.halves()
    assert up[-1] == pytest.approx((1.5, -0.3 * 1.5))
    arrive = bezier_tangent(up, 1.0)
    leave = bezier_tangent(lo, 0.0)
    # Each angle is the tangent line's, measured from the horizontal on the inside: the upper
    # curve arrives heading 60 deg below the horizontal, and the lower one, at 110 deg, leaves
    # heading 180 - 110 = 70 deg below it. At 90 deg both run straight down.
    assert math.degrees(math.atan2(-arrive[1], arrive[0])) == pytest.approx(60.0)
    assert math.degrees(math.atan2(-leave[1], leave[0])) == pytest.approx(180.0 - 110.0)
    assert up[0] == pytest.approx((0.0, 1.5)) and lo[-1] == pytest.approx((0.0, -1.5))


@pytest.mark.parametrize("section", [ds.GENERAL_DEFAULT, ds.GENERAL_LOWERED])
def test_general_section_halves_lie_on_openvsps_curve(section):
    """The handles the figure draws are OpenVSP's: its sampled section lies on the two halves
    (mirrored for the left), to within the spacing of the dense sampling used to measure it."""
    from figures import vsp

    up, lo = section.halves()
    t = np.linspace(0, 1, 20001)
    curve = np.vstack([bezier_points(up, t), bezier_points(lo, t)])
    for y, z in vsp.section_points("GENERAL_FUSE", section.params()):
        gap = np.min(np.hypot(curve[:, 0] - abs(y), curve[:, 1] - z))
        assert gap < 1e-4


def test_openvsp_round_on_the_worked_example():
    up, lo = ds.ROUND_SECTION.halves()
    corner = up[-1]
    eli = ds.eli_round(up, lo, ds.ROUND_R_M)
    assert eli.trim == pytest.approx(0.450, abs=5e-4)
    assert np.linalg.norm(eli.center - corner) == pytest.approx(0.636, abs=5e-4)
    ratio = ds.round_curvature_ratio()
    assert ratio.min() == pytest.approx(0.53, abs=0.005)
    assert ratio.max() == pytest.approx(1.01, abs=0.005)
    assert ds.rounds_apart_m() * 1000 == pytest.approx(57, abs=0.5)


def test_tangent_circle_touches_both_curves_at_its_radius():
    up, lo = ds.ROUND_SECTION.halves()
    center, sa, sb = ds.tangent_circle(up, lo, ds.ROUND_R_M)
    corner = up[-1]
    assert np.linalg.norm(center - corner) == pytest.approx(0.580, abs=5e-4)
    for poles, t in ((up, sa), (lo, sb)):
        p = bezier_points(poles, np.array([t]))[0]
        assert np.linalg.norm(p - center) == pytest.approx(ds.ROUND_R_M, abs=1e-9)
        assert np.dot(p - center, bezier_tangent(poles, t)) == pytest.approx(0.0, abs=1e-9)
    touch = bezier_points(up, np.array([sa]))[0]
    assert np.linalg.norm(touch - corner) == pytest.approx(0.328, abs=5e-4)


def test_cusp_example_and_star_tip():
    s = ds.cusp_side_part_mm()
    assert s == pytest.approx(-4.36, abs=0.005)
    # The star's half thickness near the tip is d^2/200 to leading order.
    d = np.array([0.1])
    assert ds.star_half_thickness_mm(d)[0] == pytest.approx(0.1**2 / 200, rel=2e-3)
    # The cut lies where the star is the flat's width thick.
    back = np.array([ds.CUT_BACK_MM])
    assert 2 * ds.star_half_thickness_mm(back)[0] == pytest.approx(ds.CUT_FLAT_MM, rel=0.02)


@pytest.mark.parametrize(
    ("alternative", "labels"),
    [
        ("2", (0, 0.462, 1.412, 2, 2.758, 3.446)),
        ("3", (0, 0.375, 1.348, 2.192, 3.139, 3.670)),
        ("4", (0, 0.462, 1.412, 2, 3, 3.617)),
        ("5", (0, 0.431, 1.436, 2.154, 3.062, 3.641)),
    ],
)
def test_free_form_quarter_labels(alternative, labels):
    starts = None if alternative == "5" else ds.quarter_starts()[alternative]
    assert ds.quarter_labels(starts) == pytest.approx(labels, abs=5e-4)


def test_polygon_length_to_refuses_a_point_off_the_outline():
    with pytest.raises(ValueError, match="not on the outline"):
        ds.Polygon(ds.QUARTER_KNOTS_MM).length_to((0.0, 0.0))


def test_sharp_point_sides_meet_where_their_profiles_cross():
    """Alternative 5's corner at 15 mm along the span: each side's profile read there."""
    assert ds.nu_at_mm(ds.SHARP_TOP_DEG, 15.0) == pytest.approx(48.72, abs=0.005)
    assert ds.nu_at_mm(ds.SHARP_SIDE_DEG, 15.0) == pytest.approx(48.35, abs=0.005)
    for deg in (ds.SHARP_TOP_DEG, ds.SHARP_SIDE_DEG):
        prof = ds.side_profile_mm(deg)
        assert prof[0] == pytest.approx([0.0, 50.0])
        assert prof[-1] == pytest.approx([50.0, 40.0])
