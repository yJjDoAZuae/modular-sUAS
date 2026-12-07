"""Tests for oml_station_study.measure_joining: the measurement behind OQ-DES-OML2 (oml.md).

What makes its numbers trustworthy is pinned here, not the numbers: that an exact arc's own
parameter is the angle fraction exactly when two arcs turn alike and not otherwise, and that the
surface it measures is a NURBS surface, shown by FreeCAD building a section of it as NURBS curves
and reporting the same points and curvature.
"""

import math
from dataclasses import replace

import numpy as np
import pytest
from oml_station_study import measure_joining as mj


def test_oml_joining_rational_spread_is_symmetric_and_uneven():
    quarter = math.pi / 2
    assert mj.rational_angle_fraction(quarter, 0.0) == pytest.approx(0.0, abs=1e-15)
    assert mj.rational_angle_fraction(quarter, 0.5) == pytest.approx(0.5)
    assert mj.rational_angle_fraction(quarter, 1.0) == pytest.approx(1.0)
    assert mj.rational_angle_fraction(quarter, 0.25) == pytest.approx(0.23998, abs=1e-5)


def test_oml_joining_arcs_of_different_turn_spread_differently():
    gap = max(
        abs(mj.rational_angle_fraction(math.pi / 2, t) - mj.rational_angle_fraction(math.pi / 3, t))
        for t in np.linspace(0, 1, 401)
    )
    assert gap == pytest.approx(0.00575, abs=5e-5)


def test_oml_joining_equal_turns_join_alike_under_both_spreads():
    """Between the nose's circle and square every corner turns 90 degrees, so the two spreads
    join the same points: the 2026-11-30 decision and alternative 2 agree there."""
    a, b = mj.cases()["nose circle to square"]
    scales = (0.0139, 0.0139)
    for piece in range(12):
        for f in (0.1, 0.37, 0.8):
            own = mj.span_point(a, b, scales, 0.4, piece, f, mj.Spread.OWN)
            length = mj.span_point(a, b, scales, 0.4, piece, f, mj.Spread.LENGTH)
            if piece % 3 == 1:  # an arc: equal turns, so the spreads differ only by the map
                assert np.linalg.norm(own - length) < 1e-3
            else:
                assert np.allclose(own, length, atol=1e-15)


@pytest.mark.parametrize(
    ("case", "edge_deg"), [("square to keystone 0.4", 1.581), ("square to keystone 0.3", 3.512)]
)
def test_oml_joining_ruled_loft_edge_does_not_depend_on_shares(case, edge_deg):
    """A straight ruled loft between stations whose sides are not parallel has an edge at its
    piece joints, and no choice of shares removes it (OQ-DES-OML2 evidence)."""
    a, b = mj.cases()[case]
    n = len(a.section.segments)
    rules = [
        mj.shares(a.section, b.section),
        [1 / n] * n,
        *(
            [
                seg.length_m / sum(x.length_m for x in st.section.segments)
                for seg in st.section.segments
            ]
            for st in (a, b)
        ),
    ]
    edges = [
        max(mj.ruled_joint_edge_rad(a, b, share, s) for s in np.linspace(0.01, 0.99, 99))
        for share in rules
    ]
    assert math.degrees(edges[0]) == pytest.approx(edge_deg, abs=2e-3)
    assert max(edges) - min(edges) < 1e-6


def test_oml_joining_ruled_loft_nose_has_no_edge():
    a, b = mj.cases()["nose circle to square"]
    share = mj.shares(a.section, b.section)
    assert max(mj.ruled_joint_edge_rad(a, b, share, s) for s in np.linspace(0.01, 0.99, 25)) < 1e-6


def test_oml_joining_section_is_exactly_its_nurbs_form():
    a, b = mj.cases()["square to keystone 0.3"]
    s = 0.55
    for k, (poles, w) in enumerate(mj.section_pieces(a, b, s)):
        n = len(poles) - 1
        for f in np.linspace(0, 1, 9):
            basis = np.array([math.comb(n, i) * f**i * (1 - f) ** (n - i) for i in range(n + 1)])
            p = (basis * w) @ poles / (basis @ w)
            q = mj.span_point(a, b, (0.0, 0.0), s, k, float(f), mj.Spread.OWN)[1:]
            assert np.linalg.norm(p - q) < 1e-15


def _ruled_patches(Part, App, a, b):
    """The ruled loft from station a to b built in FreeCAD, one NURBS patch per piece: each
    station's piece as its exact rational Bezier, ruled to the other's."""
    out = []
    for k in range(len(a.section.segments)):
        (pa, wa), (pb, wb) = mj.station_piece_nurbs(a, k), mj.station_piece_nurbs(b, k)
        n = len(pa) - 1
        patch = Part.BSplineSurface()
        patch.buildFromPolesMultsKnots(
            [
                [App.Vector(a.x_m, *map(float, pa[i])), App.Vector(b.x_m, *map(float, pb[i]))]
                for i in range(n + 1)
            ],
            [n + 1, n + 1],
            [2, 2],
            [0.0, 1.0],
            [0.0, 1.0],
            False,
            False,
            n,
            1,
            [[float(wa[i]), float(wb[i])] for i in range(n + 1)],
        )
        out.append(patch)
    return out


def _largest_seam_turn_deg(patches):
    """The largest angle between two neighboring patches' normals along their shared seam, each
    normal the cross product of FreeCAD's own first derivatives there. Not `normal()`, whose own
    numerical approximation reads about 1e-6 degrees where the derivatives agree to rounding."""
    worst = 0.0
    for p, q in zip(patches, patches[1:] + patches[:1], strict=True):
        for v in np.linspace(0.05, 0.95, 7):
            n1, n2 = (
                np.cross(np.array(s.getDN(u, float(v), 1, 0)), np.array(s.getDN(u, float(v), 0, 1)))
                for s, u in ((p, 1.0), (q, 0.0))
            )
            turn = math.atan2(float(np.linalg.norm(np.cross(n1, n2))), float(n1 @ n2))
            worst = max(worst, math.degrees(turn))
    return worst


def test_oml_joining_matched_ruled_loft_built_in_freecad_has_no_edge(Part, App):
    """The matched spread's ruled loft, built in FreeCAD as exact NURBS patches, has a continuous
    normal across every seam; the own-form spread's, built the same way, has the edge."""
    a, b = mj.cases()["square to keystone 0.3"]
    am, bm = mj.matched(a, b)
    n = len(a.section.segments)
    ao, bo = (replace(st, end_slopes=((1.0, 1.0),) * n) for st in (a, b))
    for st in (am, bm):
        for k, patch in enumerate(_ruled_patches(Part, App, am, bm)):
            for f in (0.0, 0.3, 1.0):
                p = patch.value(f, 0.0 if st is am else 1.0)
                q = mj.section_point(st, k, f, mj.Spread.MATCHED)[0]
                assert math.hypot(p.y - q[0], p.z - q[1]) < 1e-12
    # By construction zero; 1e-10 degrees is room for floating-point rounding only.
    assert _largest_seam_turn_deg(_ruled_patches(Part, App, am, bm)) < 1e-10
    assert _largest_seam_turn_deg(_ruled_patches(Part, App, ao, bo)) > 1.0


def test_oml_joining_section_built_in_freecad(Part, App):
    """FreeCAD builds the section as rational Bezier curves and reports the points and the
    curvature the measurement uses: the surface measured is one FreeCAD holds exactly."""
    a, b = mj.cases()["square to keystone 0.3"]
    s = 0.55
    worst_point, worst_kappa = 0.0, 0.0
    for k, (poles, w) in enumerate(mj.section_pieces(a, b, s)):
        n = len(poles) - 1
        curve = Part.BSplineCurve()
        curve.buildFromPolesMultsKnots(
            [App.Vector(float(y), float(z), 0.0) for y, z in poles],
            [n + 1, n + 1],
            [0.0, 1.0],
            False,
            n,
            [float(x) for x in w],
        )
        for f in np.linspace(0.05, 0.95, 7):
            p = curve.value(float(f))
            q = mj.span_point(a, b, (0.0, 0.0), s, k, float(f), mj.Spread.OWN)[1:]
            worst_point = max(worst_point, math.hypot(p.x - q[0], p.y - q[1]))
            if n > 1:
                h = 1e-5
                pts = [
                    mj.span_point(a, b, (0.0, 0.0), s, k, float(f) + d, mj.Spread.OWN)[1:]
                    for d in (-h, 0.0, h)
                ]
                d1 = (pts[2] - pts[0]) / (2 * h)
                d2 = (pts[2] - 2 * pts[1] + pts[0]) / h**2
                ours = abs(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) ** 3
                worst_kappa = max(worst_kappa, abs(curve.curvature(float(f)) - ours) / ours)
    assert worst_point < 1e-12
    assert worst_kappa < 1e-4
