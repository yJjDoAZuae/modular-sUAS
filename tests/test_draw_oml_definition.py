"""Tests for draw_oml_definition.py: the figures of doc/design/oml.md section 2.1.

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
    assert sorted(p.name for p in paths) == ["anatomy.svg", "placement.svg"]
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
