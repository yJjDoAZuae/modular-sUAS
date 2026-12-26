"""Tests for draw_oml_construction.py: the figures of doc/design/oml.md section 3.

The figures are drawn by the construction's own code, so besides guarding that each is written as
well-formed SVG and matches the committed copy, these check the numbers their captions quote:
the circle's arcs in the square's proportions, the mid-corner angle and strength on today's tail,
and that each section drawn has the size its label gives.
"""

import tomllib
import xml.etree.ElementTree as ET

import draw_oml_construction as dc
import numpy as np
import pytest

SVG_NS = "{http://www.w3.org/2000/svg}"
OML_DIR = dc._HERE.parent / "oml"


def test_draw_all_writes_every_figure_as_well_formed_svg(tmp_path):
    paths = dc.draw_all(tmp_path)
    assert sorted(p.name for p in paths) == [
        "airfoil_construction.svg",
        "corner_spread.svg",
        "equal_parameter.svg",
        "fuse_by_halves.svg",
        "other_bodies.svg",
        "pieces.svg",
        "revolved_modes.svg",
        "section_types.svg",
        "spiral_corner.svg",
        "square_at_plane.svg",
        "transition_ramps.svg",
    ]
    for path in paths:
        root = ET.parse(path).getroot()
        assert root.tag == SVG_NS + "svg"
        assert root.find(SVG_NS + "title") is not None


def test_committed_figures_match_what_the_script_draws(tmp_path):
    for path in dc.draw_all(tmp_path):
        committed = dc.IMG_DIR / path.name
        assert committed.read_bytes() == path.read_bytes(), (
            f"{committed.name} is stale: run draw_oml_construction.py"
        )


def test_every_section_type_is_about_100_mm_across():
    for name, _, _, build in dc.SECTION_TYPES:
        pts = dc.outline(build())
        if name == "point":
            assert pts.shape == (1, 2)
            continue
        width = pts[:, 0].max() - pts[:, 0].min()
        assert width == pytest.approx(0.1, abs=0.007), name


def test_circle_arcs_take_the_squares_proportions():
    # oml.md section 3.3, Figure 22 and item 2: 37.6, 14.8 and 37.6 degrees
    lengths, turns = dc.matched_pieces()
    assert sum(turns) == pytest.approx(np.pi / 2)
    assert np.degrees(turns) == pytest.approx([37.62, 14.77, 37.62], abs=0.01)
    assert lengths[1] * 1000 == pytest.approx(15.71, abs=0.01)


def test_smoothstep_leaves_each_side_flat():
    eps = 1e-6
    for end in (0.0, 1.0):
        psi = np.array([end - eps, end, end + eps]).clip(0, 1)
        g = dc.smoothstep(psi)
        assert abs(g[-1] - g[0]) < 1e-12
    assert dc.smoothstep(np.array([0.0, 0.5, 1.0])) == pytest.approx([0.0, 0.5, 1.0])


def test_corner_blend_matches_the_quoted_mid_corner_values():
    # oml.md section 3.3: -17.6 degrees where blending the angle gives -21.25, strength 1 % lower
    ang, strength = dc.corner_blend(np.array([0.5]))
    assert np.degrees(ang[0]) == pytest.approx(-17.6, abs=0.05)
    naive = (dc.TAIL2_RIGHT[1] + dc.TAIL2_BOTTOM[1]) / 2
    assert strength[0] / naive == pytest.approx(0.99, abs=0.002)


def test_tail_corner_values_are_tail_toml():
    station = tomllib.loads((OML_DIR / "tail.toml").read_text(encoding="utf-8"))["segment"][0][
        "station"
    ][1]["controls"]["previous"]
    assert pytest.approx((station["right"]["angle_rad"], station["right"]["strength"])) == (
        dc.TAIL2_RIGHT
    )
    assert pytest.approx((station["bottom"]["angle_rad"], station["bottom"]["strength"])) == (
        dc.TAIL2_BOTTOM
    )


def test_clip_keeps_the_side_asked_for():
    square = np.array([[0.0, -1.0], [1.0, -1.0], [1.0, 1.0], [0.0, 1.0]])
    upper = dc._clip(square, True)
    assert upper[:, 1].min() == pytest.approx(0.0)
    assert upper[:, 1].max() == pytest.approx(1.0)


def test_spiral_corner_pieces_join_and_reach_the_second_side():
    shape, first, arc, second, center, vertex, s, kappa = dc.spiral_corner_pieces()
    assert np.allclose(first[-1], arc[0], atol=1e-9)
    assert np.allclose(arc[-1], second[0], atol=1e-6)
    # a 90-degree corner: the mirrored transition ends on the second side, T above the vertex
    assert np.allclose(second[-1], vertex + [0.0, shape.setback], atol=1e-6)
    assert abs(shape.setback - 1.6080) < 1e-3
    assert abs(np.hypot(*(arc - center).T) - 1.0).max() < 1e-12
    assert abs(kappa[0]) < 1e-9
    assert abs(kappa.max() - 1.0) < 1e-6
    assert np.all(np.diff(s) >= -1e-12)


def test_blend_matches_the_worked_example_of_oml_loft():
    # oml_loft.md section 2.1: 47, 73 and 91 1/m with arc-length speed; an edge with thirds
    peaks = [dc.blend_peak_curvature(w) for w in (0.25, 0.5, 0.75)]
    assert [round(p) for p in peaks] == [47, 73, 91]
    assert all(p < 1.0 / dc.BLEND_CORNER_R for p in peaks)
    # exact tangents at the first joint turn from 101.797 to 108.832 degrees
    assert dc.blend_edge_angle(0.5) == pytest.approx(7.035, abs=1e-3)
    assert dc.blend_edge_angle(0.5, 2 / 3) == pytest.approx(7.035, abs=1e-3)


def test_blend_quarters_are_continuous_and_meet_at_both_ends():
    v = np.linspace(0.0, 1.0, 3001)
    for thirds in (False, True):
        a, k = dc.blend_quarters(v, thirds)
        assert np.allclose(a[0], k[0]) and np.allclose(a[-1], k[-1])
        assert np.abs(np.diff(k, axis=0)).max() < 1e-4


def test_transition_ramps_match_the_measured_least_peaks():
    # oml.md section 3.8, "A spiral transition's shape": the PH quintic's least peak dkappa/ds
    expected = {0.5: 1.0090, dc.SPIRAL_LENGTH_R: 1.0479, 2.0: 1.1633}
    for length, peak in expected.items():
        _pts, s, ratio, peak_ratio = dc.transition_ramp(length)
        assert peak_ratio == pytest.approx(peak, abs=1e-4)
        # the sampled ratio reaches the peak and never exceeds it
        assert ratio.max() == pytest.approx(peak_ratio, abs=1e-4)
        assert s[0] == 0.0 and s[-1] == pytest.approx(1.0, abs=1e-12)


def test_revolved_points_follow_the_placement_formula():
    width, height = dc.REVOLVED_SECTION
    section = dc.od.Ellipse(width, height)
    upper = dc.revolved_points(dc.od.Revolved(dc.od.RevolvedMode.UPPER, section))
    assert upper[:, 1].min() == pytest.approx(0.0, abs=1e-12)
    assert upper[:, 1].max() == pytest.approx(height / 2, rel=1e-6)
    assert upper[:, 0].min() == pytest.approx(0.0, abs=1e-12)
    a, d = float(dc.REVOLVED_ANGLE_RAD), dc.REVOLVED_DIAMETER_M
    ring = dc.revolved_points(dc.od.Revolved(dc.od.RevolvedMode.FLOW_THROUGH, section, d, a))
    # the far end of the chord, (width, 0) from the front edge's middle, goes to
    # x' = x cos a + z sin a and radius D/2 - x sin a + z cos a
    far = np.array([width * np.cos(a), d / 2 - width * np.sin(a)])
    assert np.min(np.hypot(*(ring - far).T)) < 1e-6


def test_naca_0012_is_one_exact_span_in_s():
    # x = s^2: the poles' x run as a polynomial in s of degree 2 inside the degree 8 span, and the
    # curve matches the published half thickness at every s
    from oml import airfoil

    poles = dc.naca_0012_upper()
    assert len(poles) == 9
    s = np.linspace(0.0, 1.0, 41)
    pts = dc.bezier_points(poles, s) / dc.AIRFOIL_CHORD_M
    assert np.allclose(pts[:, 0], s**2, atol=1e-12)
    root, *rest = airfoil.FOUR_DIGIT
    x = s**2
    published = 0.6 * (root * s + sum(c * x ** (j + 1) for j, c in enumerate(rest)))
    assert np.abs(pts[:, 1] - published).max() < 1e-12


def test_pod_and_cobra_figure_values():
    from oml import cobra as cb
    from oml import pod as pd

    length, fineness = dc.POD
    spans = pd.outline_m(dc.od.Pod(length, fineness))
    pts = np.vstack([dc.bezier_points(s, np.linspace(0, 1, 401)) for s in spans])
    # OpenVSP's fineness ratio is the length over the largest radius, reached at half the length
    assert pts[:, 1].max() == pytest.approx(length / fineness, rel=1e-12)
    assert pts[np.argmax(pts[:, 1]), 0] == pytest.approx(length / 2, abs=1e-3)
    f = cb.formula(dc.od.Cobra(**dc.COBRA))
    for o in (f.waterline, f.upper, f.lower):
        # the aft line leaves the nose curve along its tangent: the slopes either side agree
        h = 1e-7
        before = (o.radius(o.x0 - h) - o.radius(o.x0 - 2 * h)) / h
        after = (o.radius(o.x0 + 2 * h) - o.radius(o.x0 + h)) / h
        assert 0.0 < o.x0 < dc.COBRA["nose_x_radius_m"]
        assert before == pytest.approx(after, abs=1e-4)
