"""Tests for draw_oml_use.py: the figures of doc/design/oml.md section 7 and its Integration
section.

Besides guarding that each figure is written as well-formed SVG and matches the committed copy,
these check what the captions say: that the comb follows the rendered views' own rule, that a
circular corner's comb jumps at its joints where a spiral corner's does not, and the wall's
refusal angle.
"""

import ast
import math
import xml.etree.ElementTree as ET

import draw_oml_use as du
import numpy as np

SVG_NS = "{http://www.w3.org/2000/svg}"
VIEWS = du._HERE.parent / "freecad" / "oml_views.py"


def _views_constant(name: str) -> float:
    """A module constant of freecad/oml_views.py, read without importing FreeCAD."""
    for node in ast.parse(VIEWS.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} is not in {VIEWS.name}")


def test_draw_all_writes_every_figure_as_well_formed_svg(tmp_path):
    paths = du.draw_all(tmp_path)
    assert sorted(p.name for p in paths) == ["curvature_comb.svg", "wall_erosion.svg"]
    for path in paths:
        root = ET.parse(path).getroot()
        assert root.tag == SVG_NS + "svg"
        assert root.find(SVG_NS + "title") is not None


def test_committed_figures_match_what_the_script_draws(tmp_path):
    for path in du.draw_all(tmp_path):
        committed = du.IMG_DIR / path.name
        assert committed.read_bytes() == path.read_bytes(), (
            f"{committed.name} is stale: run draw_oml_use.py"
        )


def test_comb_follows_the_rendered_views_rule():
    assert _views_constant("COMB_FRACTION") == du.COMB_FRACTION
    assert _views_constant("COMB_TEETH") == du.COMB_TEETH
    sections = [s for _, s in du.comb_sections()]
    scale = du.comb_scale(sections)
    longest = max(np.linalg.norm(tip - p) for s in sections for p, tip, _ in du.comb(s, scale))
    # The tightest curvature, the 15 mm corner's, gets 0.35 of the 50 mm half size.
    assert math.isclose(longest, 0.35 * 0.05, rel_tol=1e-9)


def test_circular_corners_comb_jumps_and_spiral_corners_does_not():
    (_, plain), (_, spiral) = du.comb_sections()
    scale = du.comb_scale([plain, spiral])

    def largest_jump(section):
        kappa = np.array([k for _, _, k in du.comb(section, scale)])
        return float(np.max(np.abs(np.diff(kappa))))

    assert math.isclose(largest_jump(plain), 1.0 / du.COMB_RADIUS_M, rel_tol=1e-9)
    assert largest_jump(spiral) < 0.2 / du.COMB_RADIUS_M


def test_wall_refusal_angle_thins_the_wall_by_the_limit():
    turn = du.refusal_turn_rad()
    assert math.isclose(math.degrees(turn), 7.40, abs_tol=0.005)
    assert math.isclose(du.corner_thinning(turn), 0.005e-3, rel_tol=1e-9)
