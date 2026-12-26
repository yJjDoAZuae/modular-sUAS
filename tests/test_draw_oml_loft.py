"""Tests for draw_oml_loft.py: the figures of doc/design/oml.md section 2.4.

`test_figure_scripts.py` checks that each figure is written, is well-formed SVG and matches the
committed copy. This keeps the case that once broke one: a stray `<` in a label made the SVG
unreadable.
"""

import draw_oml_loft as dl


def test_labels_with_angle_brackets_are_escaped(tmp_path):
    span = dl.fig_span(tmp_path).read_text(encoding="utf-8")
    assert "K &lt; 0" in span
