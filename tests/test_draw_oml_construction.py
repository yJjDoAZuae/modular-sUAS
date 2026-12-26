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
        "corner_spread.svg",
        "fuse_by_halves.svg",
        "pieces.svg",
        "section_types.svg",
        "square_at_plane.svg",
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
