"""Tests for oml_station_study.circle_stations: circles inside a body under OQ-DES-OML2's
alternative 5 (oml.md).

Pinned: that a span between two circles in one layout of arcs is the circle between them, and in two
layouts is not; and that a circle between two spans, its arcs different on its two sides, keeps the
continuity its controls set and sews into a shell open only at its ends.
"""

import math

import pytest
from oml_station_study import circle_stations as cs


@pytest.mark.parametrize("layout", ["square", "keystone 0.3"])
def test_oml_circle_stations_circles_in_one_layout_loft_to_circles(layout):
    r = cs.circle_span(cs._layout(layout), cs._layout(layout))
    assert r.roundness_m < 1e-15
    assert r.overshoot < 1e-12


def test_oml_circle_stations_circles_in_two_layouts_go_out_of_round():
    r = cs.circle_span(cs._layout("square"), cs._layout("keystone 0.3"))
    assert r.roundness_m == pytest.approx(2.154e-4, rel=1e-3)
    assert r.overshoot == pytest.approx(0.096, rel=1e-2)


@pytest.fixture
def body():
    return cs.circle_body(math.radians(10.0), 0.5)


def test_oml_circle_stations_circle_has_different_joints_on_its_two_sides(body):
    first, second = (
        cs._joint_angles(st.section) for st in (body.body.middle_first, body.body.middle_second)
    )
    assert (
        len(set(map(lambda x: round(x, 9), first)) & set(map(lambda x: round(x, 9), second))) == 4
    )


def test_oml_circle_stations_faces_agree_across_the_circle_at_one_point(Part, App, body):
    bd = body.body
    left = [cs.ts.build_patch(Part, App, p, w) for p, w in bd.spans[0]]
    right = [cs.ts.build_patch(Part, App, p, w) for p, w in bd.spans[1]]
    j = cs.compare_circle(left, right, bd.middle_first, bd.middle_second)
    # Zero by construction; the bounds are room for floating-point rounding only.
    assert j.gap_m < 1e-15
    assert j.first_derivative_rel < 1e-13
    assert j.second_derivative_rel < 1e-13
    assert math.degrees(j.normal_turn_rad) < 1e-10
    # At equal v the faces are far apart: the comparison is not vacuous.
    assert j.equal_v_gap_m > 1e-3


_CASES = {case.name: case for case in cs.symmetry_cases()}


@pytest.mark.parametrize(
    "name",
    [
        "circles, square / square",
        "circles, keystone 0.3 / keystone 0.3",
        "nose circle / square",
        "square / trapezoid",
        "circle in the trapezoid's layout / trapezoid",
    ],
)
def test_oml_circle_stations_spans_under_the_rule_keep_shared_symmetry(name):
    case = _CASES[name]
    points = cs.span_section(case.first, case.second, 0.5)
    for symmetry in case.shared:
        assert cs.symmetry_departure_m(points, symmetry) < cs.SYMMETRY_KEPT_M, symmetry


def test_oml_circle_stations_circles_in_two_layouts_break_shared_symmetry():
    # The circles share every symmetry; the span keeps only those both layouts have.
    trapezoid = _CASES["circles, square / keystone 0.3"]
    points = cs.span_section(trapezoid.first, trapezoid.second, 0.5)
    assert cs.symmetry_departure_m(points, cs.Symmetry.LEFT_RIGHT) < cs.SYMMETRY_KEPT_M
    assert cs.symmetry_departure_m(points, cs.Symmetry.TOP_BOTTOM) > 1e-4
    extreme = _CASES["circles, square r40 / 100 x 40"]
    points = cs.span_section(extreme.first, extreme.second, 0.5)
    assert cs.symmetry_departure_m(points, cs.Symmetry.TOP_BOTTOM) < cs.SYMMETRY_KEPT_M
    assert cs.symmetry_departure_m(points, cs.Symmetry.QUARTER_TURN) > 1e-3


def test_oml_circle_stations_sew_without_splitting_into_a_shell_open_at_its_ends(Part, App, body):
    shell = cs.sewn(Part, App, body, split=False)
    # 12 + 12 end edges free; the circle's 20 arcs (12 joints a side, 4 in common) each shared.
    assert (shell.faces, shell.edges, shell.free_edges, shell.valid) == (24, 68, 24, True)
