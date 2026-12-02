"""Tests for draw_oml_loft.py: every figure of doc/design/oml.md section 2.4 is written and parses.

The figures' content is checked by eye when they change, against the design document; these
only guard that each is produced, is well-formed SVG (a stray `<` in a label once made one
unreadable), and carries the title the document's alt text describes.
"""

import xml.etree.ElementTree as ET

import draw_oml_loft as dl

SVG_NS = "{http://www.w3.org/2000/svg}"


def test_draw_all_writes_every_figure_as_well_formed_svg(tmp_path):
    paths = dl.draw_all(tmp_path)
    assert sorted(p.name for p in paths) == sorted(
        ["parameter.svg", "frame.svg", "sampling.svg", "span.svg", "equal_t.svg"]
    )
    for path in paths:
        root = ET.parse(path).getroot()
        assert root.tag == SVG_NS + "svg"
        assert root.find(SVG_NS + "title") is not None


def test_labels_with_angle_brackets_are_escaped(tmp_path):
    span = dl.fig_span(tmp_path).read_text(encoding="utf-8")
    assert "K &lt; 0" in span


def test_committed_figures_match_what_the_script_draws(tmp_path):
    """The SVGs are committed so the design document reads on GitHub without running anything;
    this keeps them from drifting from the script that is their source."""
    for path in dl.draw_all(tmp_path):
        committed = dl.IMG_DIR / path.name
        assert committed.read_bytes() == path.read_bytes(), (
            f"{committed.name} is stale: run draw_oml_loft.py"
        )
