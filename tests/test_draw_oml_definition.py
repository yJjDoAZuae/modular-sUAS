"""Tests for draw_oml_definition.py: the figures of doc/design/oml.md section 2.

The figures claim to be computed from today's definitions, so besides guarding that each is
written as well-formed SVG and matches the committed copy, these check the geometry they draw:
the outline passes through every station, the length scales are section 2.4's, and the values the
script holds are the ones in `oml/nose.toml` and `oml/tail.toml`.
"""

import tomllib
import xml.etree.ElementTree as ET

import draw_oml_definition as dd
import numpy as np
import pytest

SVG_NS = "{http://www.w3.org/2000/svg}"
OML_DIR = dd._HERE.parent / "oml"


def test_draw_all_writes_every_figure_as_well_formed_svg(tmp_path):
    paths = dd.draw_all(tmp_path)
    assert sorted(p.name for p in paths) == [
        "anatomy.svg",
        "cells.svg",
        "flat_end.svg",
        "length_scale.svg",
        "parameters.svg",
        "placement.svg",
        "relative_sizes.svg",
        "side_spline.svg",
    ]
    for path in paths:
        root = ET.parse(path).getroot()
        assert root.tag == SVG_NS + "svg"
        assert root.find(SVG_NS + "title") is not None


def test_committed_figures_match_what_the_script_draws(tmp_path):
    for path in dd.draw_all(tmp_path):
        committed = dd.IMG_DIR / path.name
        assert committed.read_bytes() == path.read_bytes(), (
            f"{committed.name} is stale: run draw_oml_definition.py"
        )


def test_nose_outline_passes_through_every_station():
    outline = dd.nose_outline()
    for x, half in zip(dd.NOSE_X, dd.NOSE_HALF, strict=True):
        nearest = outline[np.argmin(np.abs(outline[:, 0] - x))]
        assert nearest[1] == pytest.approx(half, abs=1e-9)


def test_nose_length_scales_are_section_2_4s():
    pos = [np.array([x, 0.0]) for x in dd.NOSE_X]
    scales = [dd.length_scale_m(pos, dd.NOSE_HALF, dd.NOSE_HALF, i) for i in range(4)]
    # oml.md section 2.4's span figure quotes 13.87 mm at station 2 and 44.63 mm at station 3
    assert scales[1] * 1000 == pytest.approx(13.87, abs=0.005)
    assert scales[2] * 1000 == pytest.approx(44.63, abs=0.005)


def test_nose_values_are_nose_toml():
    stations = tomllib.loads((OML_DIR / "nose.toml").read_text(encoding="utf-8"))["segment"][0][
        "station"
    ]
    assert [s["x_m"] for s in stations] == dd.NOSE_X
    halves = [s["section"].get("diameter_m", s["section"].get("width_m")) / 2 for s in stations]
    assert halves == pytest.approx(dd.NOSE_HALF)
    controls = [next(iter(s["controls"].values()))["all_sides"] for s in stations]
    assert [c["angle_rad"] for c in controls] == pytest.approx(dd.NOSE_ANGLE)
    assert [c["strength"] for c in controls] == pytest.approx(dd.NOSE_STRENGTH)
    assert [c["curvature"] for c in controls] == pytest.approx(dd.NOSE_CURVATURE)


def test_tail_values_are_tail_toml():
    segment = tomllib.loads((OML_DIR / "tail.toml").read_text(encoding="utf-8"))["segment"][0]
    assert segment["location_m"][0] == dd.TAIL_LOCATION_X
    stations = segment["station"]
    assert [s["x_m"] for s in stations] == dd.TAIL_X
    assert [s.get("z_m", 0.0) for s in stations] == dd.TAIL_Z
    assert [s["section"]["width_m"] / 2 for s in stations] == pytest.approx(dd.TAIL_HALF_W)
    assert [s["section"]["height_m"] / 2 for s in stations] == pytest.approx(dd.TAIL_HALF_H)
    first = stations[0]["controls"]["next"]["all_sides"]
    last = stations[1]["controls"]["previous"]
    assert (
        pytest.approx(
            [
                (first["angle_rad"], first["strength"]),
                (last["top"]["angle_rad"], last["top"]["strength"]),
            ]
        )
        == dd.TAIL_TOP
    )
    assert (
        pytest.approx(
            [
                (first["angle_rad"], first["strength"]),
                (last["bottom"]["angle_rad"], last["bottom"]["strength"]),
            ]
        )
        == dd.TAIL_BOTTOM
    )


def _tail_stations():
    return tomllib.loads((OML_DIR / "tail.toml").read_text(encoding="utf-8"))["segment"][0][
        "station"
    ]


def test_flat_end_rescaling_gives_tail_tomls_strength():
    # oml.md section 2.3, Figure 7: OpenVSP's strength 1.5 over a 50 mm scale is the definition's
    # strength over the 107.8 mm scale left once the point station is dropped
    pos = [np.array([dd.TAIL_X[i], 0.0, dd.TAIL_Z[i]]) for i in range(2)]
    scale = dd.length_scale_m(pos, dd.TAIL_HALF_W, dd.TAIL_HALF_H, 0)
    assert scale * 1000 == pytest.approx(107.8, abs=0.05)
    rescaled = dd.VSP_TAIL_FORWARD_STRENGTH * dd.VSP_TAIL_FORWARD_SCALE_M / scale
    assert rescaled == pytest.approx(
        _tail_stations()[0]["controls"]["next"]["all_sides"]["strength"]
    )


def test_side_spline_angles_are_tail_tomls_and_spline_interpolates_them():
    controls = _tail_stations()[1]["controls"]["previous"]
    right, bottom, top = (controls[k]["angle_rad"] for k in ("right", "bottom", "top"))
    # the left side is the right's mirror image across y = 0
    assert pytest.approx((right, bottom, right, top)) == dd.TAIL2_ANGLE
    t = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    assert dd.periodic_spline(dd.TAIL2_ANGLE, t) == pytest.approx([*dd.TAIL2_ANGLE, right])


def test_periodic_spline_of_equal_values_is_constant():
    t = np.linspace(0, 4, 17)
    assert dd.periodic_spline((0.3, 0.3, 0.3, 0.3), t) == pytest.approx(np.full(17, 0.3))


def test_cells_halve_the_section_once_per_plane():
    rng = np.random.default_rng(0)
    pts = rng.uniform(-1, 1, size=(20000, 2))
    for k, (_, _, inside) in enumerate(dd.CELL_PLANES, start=1):
        share = np.mean([inside(y, z) for y, z in pts])
        assert share == pytest.approx(0.5**k, abs=0.01)


def test_rounded_polygon_of_a_plain_rectangle_stays_inside_it():
    from oml import definition as od
    from oml import sections

    poly = sections.polygon(od.RoundedRectangle(0.1, 0.08, {}, 0.0, 0.0, 0.5, True))
    pts = np.array(dd.rounded_polygon(poly, 0.01))
    assert np.max(np.abs(pts[:, 0])) == pytest.approx(0.05)
    assert np.max(np.abs(pts[:, 1])) == pytest.approx(0.04)
    # the corner arc's middle is r (1 - 1/sqrt 2) in from the sharp corner along each axis
    corner = pts[np.argmax(pts[:, 0] + pts[:, 1])]
    assert corner == pytest.approx([0.04 + 0.01 / np.sqrt(2), 0.03 + 0.01 / np.sqrt(2)], abs=2e-4)
