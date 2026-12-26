"""Tests for draw_oml_why.py: the figures of doc/design/oml.md section 1.

These check that the charted values are the ones section 1's tables give;
`test_figure_scripts.py` checks that each figure is written and matches the committed copy.
"""

import re

import draw_oml_why as dw

DOC = dw._HERE.parents[2] / "doc" / "design" / "oml.md"


def _section(start: str, end: str) -> str:
    text = DOC.read_text(encoding="utf-8")
    return text[text.index(start) : text.index(end)]


def _rows(text: str) -> list[list[float]]:
    """The numbers in each table row of a piece of the document."""
    return [
        [float(n) for n in re.findall(r"\d+(?:\.\d+)?", line)]
        for line in text.splitlines()
        if line.startswith("| ") and re.match(r"\| \d", line)
    ]


def test_nose_ridge_values_are_section_1_1s_table():
    rows = _rows(_section("### 1.1 ", "### 1.2 "))
    # Each row: distance, the junction's curvature, any radius in bold, the corner's curvature.
    table = [(r[0], r[1], r[-1]) for r in rows]
    assert table == list(dw.NOSE_RIDGE)


def test_tail_radii_values_are_section_1_2s_table():
    rows = _rows(_section("### 1.2 ", "### 1.3 "))
    (xa, xb, ra, rb, *_), *rest = rows
    assert ((xa, xb), (ra, rb)) == dw.TAIL_FIRST_ROW
    assert [(r[0], r[1]) for r in rest] == list(dw.TAIL_RADII)
