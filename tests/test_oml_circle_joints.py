"""Tests for oml_station_study.circle_joints: the circle-to-rounded-rectangle measurement behind
OQ-DES-OML2's alternative 5 (oml.md).

What makes its numbers trustworthy is pinned: that the arc-sided circle is the circle, that the
curvature from exact derivatives reproduces known curvatures, and the two results the OQ rests on,
that a circle with sides of zero length forces an unbounded ridge when speeds are matched, and that
one with arc sides does not.
"""

import math

import numpy as np
import pytest
from oml import sections as sec
from oml_station_study import circle_joints as cj
from oml_station_study import measure_joining as mj


@pytest.mark.parametrize("side_deg", [5.0, 15.0, 35.0])
def test_oml_circle_joints_arc_sided_circle_is_the_circle(side_deg):
    section = cj.circle_with_arc_sides(0.085, math.radians(side_deg))
    segs = section.segments
    n = len(segs)
    assert n == len(sec.circle(0.085).segments)
    for k in range(n):
        nxt = segs[(k + 1) % n]
        assert np.linalg.norm(segs[k].point(1.0) - nxt.point(0.0)) < 1e-15
        assert segs[k].tangent(1.0) @ nxt.tangent(0.0) == pytest.approx(1.0, abs=1e-14)
        for f in (0.0, 0.3, 1.0):
            assert np.linalg.norm(segs[k].point(f)) == pytest.approx(0.0425, abs=1e-15)
    assert sum(s.length_m for s in segs) == pytest.approx(math.pi * 0.085, rel=1e-14)


def test_oml_circle_joints_proportional_turns_give_the_rectangles_proportions():
    rect = sec.rounded_rectangle(mj._rr(0.1, 0.06, 0.01, 0.3), "keystone")
    turns = cj.proportional_side_turns(rect)
    circle = cj.circle_with_arc_sides(0.085, turns)
    n = len(circle.segments)
    for k in range(n):
        nxt = circle.segments[(k + 1) % n]
        assert np.linalg.norm(circle.segments[k].point(1.0) - nxt.point(0.0)) < 1e-15
    for q in range(4):
        c = [circle.segments[3 * q + i].length_m for i in range(3)]
        r = [rect.segments[3 * q + i].length_m for i in range(3)]
        assert np.allclose(np.array(c) / sum(c), np.array(r) / sum(r), atol=1e-14)


def test_oml_circle_joints_exact_curvature_reproduces_known_values():
    a = cj._station(cj.circle_with_arc_sides(0.085, 0.0), 0.0)
    b = cj._station(cj.rectangles()["keystone 0.3"], 0.05)
    assert cj.ruled_section_curvature(a, b, 0.0) == pytest.approx(1 / 0.0425, rel=1e-12)
    assert cj.ruled_section_curvature(a, b, 1.0) == pytest.approx(1 / 0.01, rel=1e-12)
    sq, ks = mj.cases()["square to keystone 0.3"]
    am, bm = mj.matched(sq, ks)
    # measure_joining's sampled study found 0.10478 per mm at most on the quintic span, whose
    # sections are the ruled loft's reached at other s: the peaks agree.
    peak = max(cj.ruled_section_curvature(am, bm, float(s)) for s in np.linspace(0.3, 0.8, 101))
    assert peak == pytest.approx(104.78, rel=1e-3)


def test_oml_circle_joints_zero_length_sides_matched_ridge_is_unbounded():
    """With the circle's sides of zero length, continuous speed slows its corners to zero at their
    ends, and the ruled loft's curvature grows without bound toward the circle."""
    a = cj._station(cj.circle_with_arc_sides(0.085, 0.0), 0.0)
    b = cj._station(cj.rectangles()["keystone 0.3"], 0.05)
    am, bm = mj.matched(a, b)
    k = [cj.ruled_section_curvature(am, bm, s) for s in (0.1, 0.01, 0.001)]
    assert k[0] > 10 / 0.01  # ten times the rectangle's corner at s = 0.1
    assert k[1] > 50 * k[0]
    assert k[2] > 50 * k[1]


def test_oml_circle_joints_arc_sides_matched_has_no_edge_or_ridge():
    a = cj._station(cj.circle_with_arc_sides(0.085, math.radians(35.0)), 0.0)
    b = cj._station(cj.rectangles()["keystone 0.3"], 0.05)
    am, bm = mj.matched(a, b)
    share = mj.shares(a.section, b.section)
    for s in (0.001, 0.1, 0.5, 0.9, 0.99):
        assert cj.ruled_section_curvature(am, bm, s) < 1.001 / 0.01
        assert mj.ruled_joint_edge_rad(am, bm, share, s, mj.Spread.MATCHED) < 1e-6


def test_oml_circle_joints_short_arc_sides_are_refused_not_monotone():
    a = cj._station(cj.circle_with_arc_sides(0.085, math.radians(2.0)), 0.0)
    b = cj._station(cj.rectangles()["square"], 0.05)
    with pytest.raises(mj.NotMonotone):
        mj.matched(a, b)
