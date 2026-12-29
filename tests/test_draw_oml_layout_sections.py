"""The values the section-type figures compute, against the numbers `oml.md` quotes beside them.

Each worked example quotes the numbers its figure draws; these tests pin the
figure's computation to them. OML72's figure samples OpenVSP and is covered by
`test_figure_scripts`; its own construction (the general section's handles) is checked here.
"""

import math

import draw_oml_layout_sections as ds
import numpy as np
import pytest
from figures.geometry import (
    bezier_curvature,
    bezier_derivative,
    bezier_points,
    bezier_split,
    bezier_tangent,
)


def test_sharp_point_parts_of_e():
    assert ds.sharp_length_mm() == pytest.approx(50.99, abs=0.005)
    assert ds.e_normal_mm(ds.SHARP_TOP_DEG) == pytest.approx(25.48, abs=0.005)
    assert ds.e_normal_mm(ds.SHARP_SIDE_DEG) == pytest.approx(25.40, abs=0.005)
    assert ds.e_along_mm(ds.SHARP_TOP_DEG) == pytest.approx(0.890, abs=5e-4)
    assert ds.e_along_mm(ds.SHARP_SIDE_DEG) == pytest.approx(2.222, abs=5e-4)


def test_sharp_point_profile_bend_is_its_second_derivative_by_x():
    """The worked example of §3.3's corner: each side's profile bends, by x, as l K / (a^2 cos
    theta), and the corner takes both sides' values along their own normals."""
    assert ds.station_speed_mm() == pytest.approx(50.88, abs=0.005)
    assert ds.profile_bend_per_mm(ds.SHARP_TOP_DEG) == pytest.approx(0.009855, abs=5e-7)
    assert ds.profile_bend_per_mm(ds.SHARP_SIDE_DEG) == pytest.approx(0.009887, abs=5e-7)
    for deg in (ds.SHARP_TOP_DEG, ds.SHARP_SIDE_DEG):
        near = ds.side_profile_mm(deg, 100001)[:400]
        fit = np.polyfit(near[:, 0], near[:, 1], 4)
        assert 2 * fit[-3] == pytest.approx(ds.profile_bend_per_mm(deg), rel=1e-6)
        assert fit[-2] == pytest.approx(math.tan(math.radians(deg)), rel=1e-8)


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


def test_outline_curvature_steps_where_each_round_starts():
    s1, k1 = ds.outline_curvature(1)
    s2, k2 = ds.outline_curvature(2)
    breaks1, breaks2 = s1[np.isnan(k1)], s2[np.isnan(k2)]
    # the arc starts at the touch points, OpenVSP's cubics at the cuts and meet at the middle
    assert breaks1[:2] == pytest.approx([-0.269, 0.269], abs=1e-3)
    assert breaks2[:3] == pytest.approx([-0.372, 0.0, 0.372], abs=1e-3)
    on_arc = np.abs(s1) < 0.26
    assert np.allclose(k1[on_arc], 1.0)
    on_cubics = (np.abs(s2) < 0.36) & ~np.isnan(k2)
    assert np.min(k2[on_cubics]) == pytest.approx(0.53, abs=0.005)
    # beside each round the curve is slightly concave: negative curvature
    assert np.nanmax(k1[(np.abs(s1) > 0.28) & (np.abs(s1) < 0.55)]) < 0
    assert np.nanmax(k2[(np.abs(s2) > 0.38) & (np.abs(s2) < 0.55)]) < 0


def test_alternative_3_switch_moves_the_round_in_proportion_to_the_bow():
    assert ds.alt3_shift_m(0.0) == pytest.approx(4.25e-6, abs=1e-7)
    assert ds.alt3_shift_m(1e-3) * 1000 == pytest.approx(0.314, abs=0.002)
    assert ds.alt3_shift_m(1e-2) * 1000 == pytest.approx(3.07, abs=0.01)


def test_least_radius_ratios_from_the_measured_sections():
    ratios = [v for _, v in ds.least_radius_ratios()]
    assert len(ratios) == 6
    assert min(ratios) == pytest.approx(0.882, abs=0.001)
    assert max(ratios) == pytest.approx(1.045, abs=0.001)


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
    # The star's half thickness near the tip is d^2/200 to leading order, and the quarter drawn as
    # a cubic Bezier is the same curve.
    d = np.array([0.1])
    assert ds.star_half_thickness_mm(d)[0] == pytest.approx(0.1**2 / 200, rel=2e-3)
    pts = bezier_points(ds.STAR_SIDE_MM, np.array([0.01, 0.1, 0.3]))
    assert pts[:, 1] == pytest.approx(ds.star_half_thickness_mm(50 - pts[:, 0]), rel=1e-9)


@pytest.mark.parametrize(("w_mm", "alpha_deg"), [(0.0, 4.0), (0.4, 4.0), (0.1, 0.0), (0.02, 2.0)])
def test_wedge_tip_keeps_the_extent_and_both_minimums(w_mm, alpha_deg):
    pieces, d_star, u2 = ds.wedge_tip_mm(ds.STAR_SIDE_MM, w_mm, alpha_deg, ds.TIP_L_MM)
    t = np.linspace(0, 1, 801)
    pts = np.vstack([bezier_points(q, t) for _, q in pieces])
    # The extent is the tip's own: no point beyond it.
    assert pts[:, 0].max() == pytest.approx(ds.CUSP_HALF_MM, abs=1e-12)
    # Behind the cap the thickness is at least w and the sides open at least at alpha.
    behind = pts[ds.CUSP_HALF_MM - pts[:, 0] >= w_mm / 2 - 1e-12]
    assert 2 * behind[:, 1].min() >= w_mm - 1e-12
    for name, q in pieces:
        if name == "cap":
            continue
        tan = bezier_points(bezier_derivative(q), t)
        opening = 2 * np.degrees(np.arctan2(tan[:, 1], -tan[:, 0]))
        assert opening.min() >= alpha_deg - 1e-9
    # The blend bends one way only, so it stays outside the wedge's face it leaves along.
    kap = bezier_curvature(pieces[-1][1], t)
    assert (kap <= 1e-12).all()
    # It rejoins the side with the side's own direction and curvature.
    rest = bezier_split(ds.STAR_SIDE_MM, u2)[1]
    assert bezier_tangent(pieces[-1][1], 1.0) == pytest.approx(bezier_tangent(rest, 0.0), abs=1e-9)
    end = bezier_curvature(pieces[-1][1], np.array([1.0]))[0]
    assert end == pytest.approx(bezier_curvature(rest, np.array([0.0]))[0], rel=1e-9)
    # The side overtakes the wedge where its half thickness equals the wedge's.
    h = ds.star_half_thickness_mm(np.array([d_star]))[0]
    assert h == pytest.approx(w_mm / 2 + d_star * math.tan(math.radians(alpha_deg) / 2), rel=1e-9)


def test_wedge_tip_refuses_a_transition_that_does_not_fit():
    with pytest.raises(ValueError, match="longer than"):
        ds.wedge_tip_mm(ds.STAR_SIDE_MM, 0.0, 0.2, 1.0)


def test_fade_vanishes_to_its_order_and_meets_one_smoothly():
    for q in (3, 4):
        t = np.array([1e-3, 2e-3])
        f = ds.fade(t, q)
        assert f[1] / f[0] == pytest.approx(2.0**q, rel=1e-2)
        eps = 1e-4
        near = ds.fade(np.array([1 - 2 * eps, 1 - eps, 1.0]), q)
        assert near[2] == pytest.approx(1.0)
        assert (near[2] - near[1]) / eps == pytest.approx(0.0, abs=1e-6)
    assert ds.fade(np.array([0.5]))[0] == pytest.approx(0.5)


def test_linear_fade_exceeds_the_half_thickness_near_the_tip_and_the_smoothstep_does_not():
    u = np.array([1e-3])
    d = 50 - bezier_points(ds.STAR_SIDE_MM, u)[:, 0]
    half = ds.star_half_thickness_mm(d)[0]
    assert abs(ds.cusp_push_mm(u, "linear")[0]) / half == pytest.approx(87, rel=0.02)
    assert abs(ds.cusp_push_mm(u, "smoothstep")[0]) / half == pytest.approx(0.007, rel=0.05)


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


def _inside_angles_deg(points):
    """Each vertex's inside angle of a closed outline, in order."""
    out = []
    for k, p in enumerate(points):
        a, b = np.subtract(points[k - 1], p), np.subtract(points[(k + 1) % len(points)], p)
        out.append(math.degrees(math.acos(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b))))
    return out


def test_sharp_point_stress_outlines_have_the_angles_named():
    """The stress figure's shapes carry the corner angles OQ-DES-OML71's Evidence names."""
    shapes = {name: first for name, first, _ in ds.stress_outlines()}
    assert sorted(_inside_angles_deg(shapes["trapezoid: 60° and 120°"])) == pytest.approx(
        [60, 60, 120, 120]
    )
    assert min(_inside_angles_deg(shapes["wedge: a 20° point"])) == pytest.approx(20)
    assert max(_inside_angles_deg(shapes["ridges of 170° and 160°"])) == pytest.approx(170)
    assert _inside_angles_deg(shapes["octagon: 135°"]) == pytest.approx([135] * 8)
    lens = np.array(shapes["lens: 30° and 19° points"])
    assert np.ptp(lens[:, 0]) == pytest.approx(120)
    assert np.ptp(lens[:, 1]) == pytest.approx(16, abs=0.05)  # sampled: no point at the peak
    exact_tip_deg = 4 * math.degrees(math.atan(16 / 120))  # two arcs, each 2 atan(2 sag / chord)
    assert exact_tip_deg == pytest.approx(30.4, abs=0.05)
    assert exact_tip_deg - 2 < min(_inside_angles_deg(list(map(tuple, lens)))) < exact_tip_deg
    for name, first, second in ds.stress_outlines():
        assert len(first) == len(second), name


def test_sharp_point_meeting_shift_is_delta_over_sine():
    assert ds.meeting_shift(1.0, 90.0) == pytest.approx(1.0)
    assert ds.meeting_shift(1.0, 10.0) == pytest.approx(5.76, abs=0.005)
    assert ds.meeting_shift(1.0, 160.0) == pytest.approx(2.92, abs=0.005)
    assert ds.meeting_shift(2.0, ds.STRESS_TURN_DEG) == pytest.approx(
        2 / math.sin(math.radians(15))
    )


def test_direct_corner_edge_deviations_read_from_the_data():
    """The figure's series are the measured edge deviations: the direct construction falls below
    the kernel's 0.0001 mm tolerance by 101 points on every span, the general fuse does not reach
    its declared 0.005 mm, and the L section's 401-point edge is the closest measured."""
    recs = ds.data.rows(ds.DATA_DIR / "oml71_edge_tolerance.csv")
    l_section, worst, fuse_dev, fuse_tol = ds.edge_deviations(recs)
    assert [n for n, _ in l_section] == [26, 101, 201, 401]
    assert [n for n, _ in worst] == [101, 201, 401]
    assert all(d < 1e-4 for _, d in worst)
    assert l_section[0][1] > 1e-4  # 26 points are too few
    assert fuse_tol == pytest.approx(0.005)
    assert fuse_dev < fuse_tol / 10
    assert l_section[-1][1] == pytest.approx(1.79e-11, rel=0.01)


def test_collapsed_corner_parts_of_e_across_the_patch():
    """OQ-DES-OML106's alternatives: 1 and 2 run the part along the body from the top's own to the
    side's own, 3 holds their mean; 1 spreads the in-plane part from each side's own (shortest in
    the middle, where the two square normals mix), 2 and 3 hold the one in both sides' surfaces."""
    top, side = ds.e_along_mm(ds.SHARP_TOP_DEG), ds.e_along_mm(ds.SHARP_SIDE_DEG)
    for alt in (1, 2):
        assert ds.collapsed_e_along_mm(alt, 0.0) == pytest.approx(top)
        assert ds.collapsed_e_along_mm(alt, 1.0) == pytest.approx(side)
    assert ds.collapsed_e_along_mm(3, 0.3) == pytest.approx(1.556, abs=5e-4)
    assert ds.collapsed_e_plane_mm(1, 0.0) == pytest.approx(25.48, abs=0.005)
    assert ds.collapsed_e_plane_mm(1, 0.5) == pytest.approx(17.99, abs=0.01)
    for alt in (2, 3):
        assert ds.collapsed_e_plane_mm(alt, 0.5) == pytest.approx(35.98, abs=0.01)
    assert ds.smoothstep(0.5) == pytest.approx(0.5)


def test_collapsed_corner_section_read_from_the_data():
    """Alternative 1's section ends past the other side's line (the outline crosses itself);
    alternative 2's ends lie on the two sides as set."""
    recs = ds.fold_section(ds.data.rows(ds.DATA_DIR / "oml106_fold_section.csv"))
    top_z, side_y = recs["top line"][0][1], recs["side line"][0][0]
    a1, a2 = recs["A1"], recs["A2"]
    assert a1[0][0] > side_y + 1 and a1[-1][1] > top_z + 1
    assert a2[0][0] <= side_y + 0.01 and a2[-1][1] <= top_z + 0.01


def test_corner_dent_worked_example_motions():
    """OQ-DES-OML107's worked example a fifth of the way along: the blended corner of 2.46 mm, the
    sides moved in 1.88 mm and the level top not at all."""
    r, _ = ds.dent_base()
    assert r == pytest.approx(2.4634, abs=1e-4)
    assert ds.dent_motion_mm(ds.DENT_SIDE_DEG) == pytest.approx(-1.8751, abs=1e-4)
    assert ds.dent_motion_mm(ds.DENT_TOP_DEG) == pytest.approx(0.0)


def test_corner_dent_today_dents_and_carried_is_a_circle():
    """Today's corner meets the sides where they end, and its curvature turns negative; the carried
    corner is one circle of radius r plus the mean motion about the moved center, meeting the sides
    at its ends with the sides' own directions."""
    r, _ = ds.dent_base()
    side, top = ds.dent_motion_mm(ds.DENT_SIDE_DEG), ds.dent_motion_mm(ds.DENT_TOP_DEG)
    today = ds.dent_corner(False, 2001)
    assert today[0] == pytest.approx([r + side, 0.0])
    assert today[-1] == pytest.approx([0.0, r + top])
    assert ds.signed_curvature_per_mm(today)[5:-5].min() < -5.0
    half = (top - side) / 2
    carried = ds.dent_corner(True, 2001)
    radii = np.hypot(carried[:, 0] + half, carried[:, 1] - half)
    assert radii == pytest.approx(r + (side + top) / 2)
    assert carried[0] == pytest.approx([r + side, half])
    assert carried[-1] == pytest.approx([-half, r + top])
    assert ds.signed_curvature_per_mm(carried)[5:-5].min() > 0


def test_corner_dent_section_read_from_the_data():
    """Today's cut stands proud of its side (reaching past where the side runs); the carried
    corner's does not; all three constructions are there."""
    recs = ds.dent_section(ds.data.rows(ds.DATA_DIR / "oml107_dent_section.csv"))
    assert set(recs) == {"today", "carried", "openvsp"}
    side_y = recs["carried"][-1][0]
    assert recs["today"][-1][0] == pytest.approx(side_y, abs=0.01)
    assert max(y for y, _ in recs["today"]) > side_y + 0.4
    assert max(y for y, _ in recs["carried"]) <= side_y + 1e-3
