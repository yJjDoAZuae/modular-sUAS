"""Every figure script writes the figures its document links, and the committed copies are current.

The figures are committed so the design documents read on GitHub without running anything. This
keeps each from drifting from the script that is its source: a script that changes what it
draws fails here until its figures are redrawn and committed with it. The checks were written
once per script before the shared library existed, and half the scripts had none; one
parametrized test now covers them all, and `test_every_figure_script_is_listed` makes a new
script join it.

The figures' content is checked by eye when they change, against the document; the per-script
test files check the values the captions quote. What a reviewer's eye misses at a glance --
labels piled on one another, or cut by the edge of their view -- is checked here on every
figure (`figures.labels`), since an earlier set shipped unreadable that way.
"""

import importlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from figures import figure_set, labels

SVG_NS = "{http://www.w3.org/2000/svg}"
TOOLS = Path(__file__).resolve().parents[1] / "src" / "Fuselage" / "tools"

#: Each figure script and the files `draw_all` writes.
SCRIPTS = {
    "draw_arch_oq": ("reproducibility_sampling.svg", "scad_digits.svg"),
    "draw_bolt_flange_fillet": (
        "concurrency.svg",
        "concurrency_fixed.svg",
        "construction_near.svg",
        "construction_nominal.svg",
        "context_bulkhead.svg",
        "context_octant.svg",
        "residue_detail.svg",
        "scan.svg",
        "terms.svg",
    ),
    "draw_bulkhead_types": (),
    "draw_bulkhead_web": ("web_sections.svg",),
    "draw_corner_joint": (
        "case1.1.svg",
        "case1.2.svg",
        "case1.3.svg",
        "case1.4.svg",
        "case2.1.svg",
        "case2.2.svg",
        "case2.3.svg",
        "case2.4.svg",
        "case3.1.svg",
        "case3.2.svg",
        "case3.3.svg",
        "case3.4.svg",
        "case4.1.svg",
        "case4.2.svg",
        "case4.3.svg",
        "case4.4.svg",
        "case5.1.svg",
        "case5.2.svg",
        "case5.3.svg",
        "case5.4.svg",
        "case6.1.svg",
        "case6.2.svg",
        "case6.3.svg",
        "case6.4.svg",
    ),
    "draw_cowl_oq": (
        "cached_mesh.svg",
        "fused_ducts.svg",
        "inclined_wall.svg",
        "open_edge.svg",
        "seed_spacing.svg",
        "smoother_inside.svg",
        "wall_checks.svg",
        "wall_measures.svg",
    ),
    "draw_fillet_scope": ("bulkhead.svg", "greeble_buried.svg", "outer_corner.svg"),
    "draw_flange_chamfer": ("rounded_corner.svg", "section.svg", "where.svg"),
    "draw_flat_offset": ("bore_branch.svg", "panel_branch.svg"),
    "draw_oml_approximated": (
        "corner.svg",
        "curvature.svg",
        "kind_change.svg",
        "superellipse_axis.svg",
    ),
    "draw_oml_construction": (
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
    ),
    "draw_oml_definition": (
        "anatomy.svg",
        "cells.svg",
        "flat_end.svg",
        "length_scale.svg",
        "parameters.svg",
        "placement.svg",
        "relative_sizes.svg",
        "side_spline.svg",
    ),
    "draw_oml_end_caps": ("profiles.svg",),
    "draw_oml_io": (
        "added_spacing.svg",
        "check_sampling.svg",
        "copy_origin.svg",
        "crease_angle.svg",
        "edit_curve_frame.svg",
    ),
    "draw_oml_layout_airfoils": (
        "four_digit_corner.svg",
        "karman_trefftz_edge.svg",
        "six_a_mean_line.svg",
        "sixteen_series_ends.svg",
        "table_airfoil.svg",
        "table_thickness.svg",
    ),
    "draw_oml_layout_sections": (
        "cusp_tips.svg",
        "free_form_quarters.svg",
        "general_section_types.svg",
        "rounded_joint.svg",
        "sharp_point_second_derivative.svg",
    ),
    "draw_oml_layout_spans": (
        "circle_spread.svg",
        "crease_along_span.svg",
        "partly_set_export.svg",
        "partly_set_spans.svg",
        "revolved_off_axis.svg",
    ),
    "draw_oml_layout_stations": (
        "cap_direction.svg",
        "narrow_corner_angle.svg",
        "offset_past_radius.svg",
        "quarter_points_corner.svg",
        "rounded_span_stations.svg",
        "spiral_t_layout.svg",
        "tip_rate_jump.svg",
        "tip_span_stations.svg",
        "turned_station_planes.svg",
    ),
    "draw_oml_loft": ("equal_t.svg", "frame.svg", "parameter.svg", "sampling.svg", "span.svg"),
    "draw_oml_offset": ("offset_failures.svg", "wall_normal_vs_plane.svg"),
    "draw_oml_point_normal": ("cap_fold.svg", "normals.svg", "tip_sections.svg"),
    "draw_oml_slew": ("curves.svg", "frame.svg", "unset.svg"),
    "draw_oml_spiral_pieces": ("corners.svg", "curvature.svg", "rules.svg", "two_spirals.svg"),
    "draw_oml_stations": ("circle_span_departure.svg", "circle_two_sides.svg", "layouts.svg"),
    "draw_oml_use": ("curvature_comb.svg", "wall_erosion.svg"),
    "draw_oml_why": ("nose_ridge.svg", "tail_radii.svg"),
    "draw_register_rows": ("row2_greeble_socket.svg", "row5_bulkhead_face.svg"),
}

#: Figures whose labels were found colliding or cut when the label check was added
#: (2026-12-27), drawn before it and not yet fixed. Every other figure must pass it.
LABEL_EXEMPT = {
    ("draw_oml_approximated", "corner.svg"),
    ("draw_oml_approximated", "curvature.svg"),
    ("draw_oml_approximated", "kind_change.svg"),
    ("draw_oml_loft", "equal_t.svg"),
    ("draw_oml_stations", "layouts.svg"),
    ("draw_oml_use", "wall_erosion.svg"),
}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_script_writes_its_figures_and_the_committed_copies_match(name, tmp_path):
    module = importlib.import_module(name)
    paths = module.draw_all(tmp_path / "drawn")
    assert sorted(p.name for p in paths) == sorted(SCRIPTS[name])
    for path in paths:
        if path.suffix == ".svg":
            root = ET.parse(path).getroot()
            assert root.tag == SVG_NS + "svg"
            assert root.find(SVG_NS + "title") is not None
            if (name, path.name) not in LABEL_EXEMPT:
                text = path.read_text(encoding="utf-8")
                assert not labels.overlaps(text), f"{path.name}: labels overlap"
                assert not labels.off_frame(text), f"{path.name}: labels cut off"
    stale = figure_set.stale(lambda _out: paths, module.IMG_DIR, tmp_path)
    assert not stale, f"stale or missing in {module.IMG_DIR.name}: {stale}; run {name}.py"


def test_every_figure_script_is_listed():
    """A script drawing with the library is a figure script, and joins the check above."""
    found = {
        p.stem
        for p in TOOLS.glob("draw_*.py")
        if re.search(r"^from figures[ .]", p.read_text(encoding="utf-8"), re.M)
    }
    assert found == set(SCRIPTS)
