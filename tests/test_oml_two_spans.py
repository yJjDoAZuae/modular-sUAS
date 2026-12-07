"""Tests for oml_station_study.two_spans: a station between two spans under OQ-DES-OML2's
alternative 5 (oml.md), built in FreeCAD.

Pinned: that the patches are the span exactly, that the two faces meeting at the square agree in
point, first and second derivative across it and normal when compared at one point although their
parameters there differ, and that FreeCAD sews them into a valid shell open only at its two ends.
"""

import math

import pytest
from oml_station_study import two_spans as ts

#: Controls with both an angle and a curvature: the square's derivatives across it vary round it.
CONTROLS = (math.radians(10.0), 0.5)


@pytest.fixture
def body():
    return ts.body(*CONTROLS)


def test_oml_two_spans_square_is_parameterized_differently_in_each_span(body):
    assert body.middle_first.end_slopes != body.middle_second.end_slopes


def test_oml_two_spans_patches_are_the_span(Part, App, body):
    assert ts.patch_error_m(Part, App, body) < 1e-15


def test_oml_two_spans_faces_agree_across_the_station_at_one_point(Part, App, body):
    left = [ts.build_patch(Part, App, p, w) for p, w in body.spans[0]]
    right = [ts.build_patch(Part, App, p, w) for p, w in body.spans[1]]
    j = ts.compare_station(left, right, body.middle_first, body.middle_second)
    # Zero by construction; the bounds are room for floating-point rounding only.
    assert j.gap_m < 1e-15
    assert j.first_derivative_rel < 1e-13
    assert j.second_derivative_rel < 1e-13
    assert math.degrees(j.normal_turn_rad) < 1e-10
    # Compared at equal v instead, the faces are far apart: the check above is not vacuous.
    assert j.equal_v_gap_m > 1e-4
    assert math.degrees(j.equal_v_normal_turn_rad) > 1.0


def test_oml_two_spans_sew_into_a_shell_open_only_at_its_ends(Part, App, body):
    shell = ts.sewn_shell(Part, App, body)
    assert (shell.faces, shell.edges, shell.free_edges, shell.valid) == (24, 60, 24, True)


def test_oml_two_spans_without_square_controls_have_no_seam_edge(Part, App):
    bd = ts.body(0.0, 0.0)
    for patches in bd.spans:
        surfaces = [ts.build_patch(Part, App, p, w) for p, w in patches]
        assert math.degrees(ts.largest_seam_turn_rad(surfaces)) < 1e-10
