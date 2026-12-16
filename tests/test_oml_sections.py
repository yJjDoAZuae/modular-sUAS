"""Tests for oml.sections: the exact cross-sections (doc/design/oml.md section 3.1).

The sections are pure and tested directly: arcs are circular with curvature 1/R, sides straight,
every joint tangent-continuous, and each arc's rational quadratic is the arc. The skew and keystone
reading of OpenVSP's source is confirmed against OpenVSP's own surface: its sides must lie on
these sides exactly, and its corners, which it approximates by cubics, within their error.
"""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from oml import definition as od
from oml import sections as sec
from oml import vsp_io


def _rr(**kw) -> od.RoundedRectangle:
    base = dict(
        width_m=0.1,
        height_m=0.06,
        corner_radius_m=dict.fromkeys(od.Corner, 0.01),
        skew=0.0,
        vskew=0.0,
        keystone=0.5,
        key_corner=True,
    )
    base.update(kw)
    return od.RoundedRectangle(**base)


SKEWED = _rr(
    corner_radius_m={
        od.Corner.BOTTOM_RIGHT: 0.008,
        od.Corner.BOTTOM_LEFT: 0.004,
        od.Corner.TOP_LEFT: 0.006,
        od.Corner.TOP_RIGHT: 0.012,
    },
    skew=0.1,
    vskew=-0.15,
    keystone=0.4,
)


def _joints(section: sec.Section):
    segs = section.segments
    return [(segs[i], segs[(i + 1) % len(segs)]) for i in range(len(segs))]


@pytest.mark.parametrize("rr", [_rr(), SKEWED], ids=["plain", "skewed"])
def test_oml_rounded_rectangle_closed_and_tangent_continuous(rr):
    section = sec.rounded_rectangle(rr, "s")
    for a, b in _joints(section):
        assert np.allclose(a.point(1.0), b.point(0.0), atol=1e-15)
        if a.length_m > 0 and b.length_m > 0:
            assert np.allclose(a.tangent(1.0), b.tangent(0.0), atol=1e-12)


@pytest.mark.parametrize("rr", [_rr(), SKEWED], ids=["plain", "skewed"])
def test_oml_rounded_rectangle_corner_exact(rr):
    """Corner curvature is 1/R along the whole arc; the sides have none."""
    section = sec.rounded_rectangle(rr, "s")
    arcs = [s for s in section.segments if isinstance(s, sec.Arc)]
    assert [a.radius_m for a in arcs] == [rr.corner_radius_m[c] for c in sec.CORNER_ORDER]
    for arc in arcs:
        for f in np.linspace(0, 1, 11):
            assert np.linalg.norm(arc.point(f) - arc.center) == pytest.approx(arc.radius_m)
            assert arc.curvature(f) == pytest.approx(1 / arc.radius_m)
    for line in section.segments:
        if isinstance(line, sec.Line):
            assert line.curvature(0.5) == 0.0


def test_oml_rounded_rectangle_starts_at_right_midpoint_and_runs_down():
    section = sec.rounded_rectangle(_rr(), "s")
    first = section.segments[0]
    assert np.allclose(first.point(0.0), [0.05, 0.0])
    assert np.allclose(first.tangent(0.0), [0.0, -1.0])
    assert np.allclose(first.normal(0.0), [1.0, 0.0])


def test_oml_arc_rational_quadratic_is_the_arc():
    arc = next(s for s in sec.rounded_rectangle(SKEWED, "s").segments if isinstance(s, sec.Arc))
    poles, w = arc.rational_quadratic()
    for t in np.linspace(0, 1, 21):
        b = np.array([(1 - t) ** 2, 2 * t * (1 - t), t**2]) * w
        p = (b @ poles) / b.sum()
        assert np.linalg.norm(p - arc.center) == pytest.approx(arc.radius_m, rel=1e-14)


def test_oml_circle_is_a_rounded_rectangle_with_zero_sides():
    section = sec.circle(0.085)
    lines = [s for s in section.segments if isinstance(s, sec.Line)]
    assert len(lines) == 8 and all(line.length_m == pytest.approx(0, abs=1e-15) for line in lines)
    for seg in section.segments:
        for f in (0.0, 0.3, 1.0):
            assert np.linalg.norm(seg.point(f)) == pytest.approx(0.0425)


@pytest.mark.parametrize(
    "normal", [(0, 1, 0), (0, 0, 1), (0, math.sqrt(0.5), -math.sqrt(0.5))], ids=["y0", "z0", "d"]
)
def test_oml_section_square_at_mirror_planes(normal):
    square = _rr(height_m=0.1)
    assert sec.squareness_rad(sec.rounded_rectangle(square, "s"), normal) < 1e-12
    assert sec.squareness_rad(sec.circle(0.085), normal) < 1e-12


def test_oml_skewed_section_not_square_at_its_plane():
    assert sec.squareness_rad(sec.rounded_rectangle(_rr(skew=0.2), "s"), (0, 0, 1)) > 0.01


def test_oml_corner_past_side_midpoint_refused():
    rr = _rr(corner_radius_m={**dict.fromkeys(od.Corner, 0.005), od.Corner.TOP_RIGHT: 0.04})
    with pytest.raises(sec.SectionRefused, match="'s'.*top_right"):
        sec.rounded_rectangle(rr, "s")


def test_oml_spiral_setback_past_midpoint_refused():
    """Built directly, past the reader's own check: a 0.02 m tall section's corners, each set back
    about 0.016 m, would overlap along its 0.02 m sides."""
    corners = dict.fromkeys(od.Corner, 0.01)
    spiral = od.SpiralRoundedRectangle(0.1, 0.02, corners, corners)
    station = od.Station("e", 0.0, 0.0, 0.0, 0, spiral, {})
    with pytest.raises(sec.SectionRefused, match="'e'.*bottom_right.*midpoint"):
        sec.build(station)


def test_oml_ellipse_exact():
    section = sec.ellipse(od.Ellipse(0.1, 0.06))
    for seg in section.segments:
        for f in np.linspace(0, 1, 9):
            y, z = seg.point(f)
            assert (y / 0.05) ** 2 + (z / 0.03) ** 2 == pytest.approx(1.0)
    # Curvature a/b^2 at the ends of the major axis (a along y here), b/a^2 at the minor.
    assert section.segments[0].curvature(0.0) == pytest.approx(0.05 / 0.03**2)
    assert section.segments[0].curvature(1.0) == pytest.approx(0.03 / 0.05**2)
    perimeter = sum(seg.length_m for seg in section.segments)
    h = ((0.05 - 0.03) / (0.05 + 0.03)) ** 2
    ramanujan = math.pi * (0.08) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
    assert perimeter == pytest.approx(ramanujan, rel=1e-9)
    poles, w = section.segments[1].rational_quadratic()
    for t in np.linspace(0, 1, 11):
        b = np.array([(1 - t) ** 2, 2 * t * (1 - t), t**2]) * w
        y, z = (b @ poles) / b.sum()
        assert (y / 0.05) ** 2 + (z / 0.03) ** 2 == pytest.approx(1.0, rel=1e-14)


def test_oml_bezier_spline_smooth_point_with_kinked_handles_refused():
    ec = od.BezierSpline(0.1, 0.1, CUBIC_POINTS, CUBIC_U, (True,) * 4)
    sec.free_form(ec, "c")  # a circle-like curve, smooth everywhere
    kinked = list(CUBIC_POINTS)
    kinked[1] = (0.45, -0.1)  # the handle after point 0 leaves at an angle to the one before
    with pytest.raises(sec.SectionRefused, match="'c'.*point 0"):
        sec.free_form(replace(ec, points=tuple(kinked)), "c")


#: A closed Bezier spline close to a circle, three poles per quarter.
_K = 0.5 * 0.5523
CUBIC_POINTS = (
    (0.5, 0.0),
    (0.5, -_K),
    (_K, -0.5),
    (0.0, -0.5),
    (-_K, -0.5),
    (-0.5, -_K),
    (-0.5, 0.0),
    (-0.5, _K),
    (-_K, 0.5),
    (0.0, 0.5),
    (_K, 0.5),
    (0.5, _K),
)
CUBIC_U = (0.0, 1.0, 2.0, 3.0)

# ------------------------------------------------------------------------- against OpenVSP


def _distance_to(section: sec.Section, p: np.ndarray) -> float:
    best = math.inf
    for seg in section.segments:
        if isinstance(seg, sec.Line):
            d = seg.end - seg.start
            f = 0.0 if seg.length_m == 0 else float(np.clip((p - seg.start) @ d / (d @ d), 0, 1))
            best = min(best, float(np.linalg.norm(p - seg.point(f))))
        else:
            a = math.atan2(*(p - seg.center)[::-1]) - seg.start_angle_rad
            f = (a / seg.turn_rad) % (2 * math.pi / abs(seg.turn_rad))
            cands = [0.0, 1.0] + ([f] if 0 <= f <= 1 else [])
            best = min(best, min(float(np.linalg.norm(p - seg.point(c))) for c in cands))
    return best


def test_oml_skewed_section_matches_openvsp():
    """OpenVSP's section lies on this one: exactly on the sides, and within its cubic
    approximation of an arc (about 3e-4 R for a 90 degree corner in two halves) on the corners."""
    vsp, _ = oml_export.import_vsp()
    text = (
        'format = 1\nname = "Skewed"\n[[segment]]\nname = "Skewed"\n\n[segment.tessellation]\npoints_round = 17\n'
        '[[segment.station]]\nname = "a"\nx_m = 0.0\nsection = { type = "point" }\n'
        '[[segment.station]]\nname = "b"\nx_m = 0.05\npoints_along = 10\n'
        '[segment.station.section]\ntype = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.06\n'
        "corner_radius_m = { bottom_right = 0.008, bottom_left = 0.004, top_left = 0.006, "
        "top_right = 0.012 }\nskew = 0.1\nvskew = -0.15\nkeystone = 0.4\n"
        '[[segment.station]]\nname = "c"\nx_m = 0.1\npoints_along = 10\nsection = { type = "point" }\n'
    )
    definition = od.only_segment(od.parse(text, "skewed.toml"))
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, definition)
    section = sec.rounded_rectangle(SKEWED, "b")
    on_sides, on_corners = 0.0, 0.0
    for w in np.linspace(0, 1, 401, endpoint=False):
        p = vsp.CompPnt01(geom, 0, 0.5, float(w))
        assert p.x() == pytest.approx(0.05, abs=1e-12)
        q = np.array([p.y(), p.z()])
        d = _distance_to(section, q)
        near_corner = any(
            np.linalg.norm(q - a.center) < a.radius_m * 1.5
            for a in section.segments
            if isinstance(a, sec.Arc)
        )
        if near_corner:
            on_corners = max(on_corners, d)
        else:
            on_sides = max(on_sides, d)
    vsp.ClearVSPModel()
    assert on_sides < 1e-9
    assert on_corners < 5e-4 * 0.012


#: The largest radial departure of the standard cubic quarter circle, as a fraction of R.
CUBIC_QUARTER_ERROR = 2.8e-4

#: Sections of each type, as their definition file writes them, with their exact form.
OPENVSP_CASES = {
    "ellipse": 'type = "ellipse"\nwidth_m = 0.1\nheight_m = 0.06\n',
    "polygon": (
        'type = "polygon"\nwidth_m = 0.1\nheight_m = 0.06\n'
        "points = [[0.5, 0.1], [0.2, -0.5], [-0.4, -0.3], [-0.5, 0.2], [0.1, 0.5]]\n"
        "t = [0.0, 0.9, 1.7, 2.6, 3.3]\n"
    ),
    "hermite_spline": (
        'type = "hermite_spline"\nwidth_m = 0.1\nheight_m = 0.06\n'
        "points = [[0.5, 0.1], [0.2, -0.5], [-0.4, -0.3], [-0.5, 0.2], [0.1, 0.5]]\n"
        "t = [0.0, 0.9, 1.7, 2.6, 3.3]\n"
    ),
    "bezier_spline": (
        'type = "bezier_spline"\nwidth_m = 0.1\nheight_m = 0.06\n'
        "points = [[0.5, 0.0], [0.5, -0.3], [0.3, -0.5], [0.0, -0.5], [-0.2, -0.5], "
        "[-0.5, -0.2], [-0.5, 0.0], [-0.5, 0.3], [-0.1, 0.5], [0.0, 0.5], [0.2, 0.5], "
        "[0.5, 0.25]]\nt = [0.0, 1.2, 2.0, 2.9]\nsmooth = [false, true, true, false]\n"
    ),
}


@pytest.mark.parametrize("case", list(OPENVSP_CASES))
def test_oml_free_form_matches_openvsp(case):
    """OpenVSP's section is this one, to within what OpenVSP does to it.

    Polygon: to rounding. Hermite and Bezier splines: within OpenVSP's re-approximation tolerance,
    1e-6 of the section's diagonal (oml.md section 2.4, step 1); measured 2026-12-02 at 3e-9 m and
    8e-8 m against its 1.2e-7 m, so not to rounding. Ellipse: OpenVSP builds it from four cubic
    quarters, as its circle, and a cubic quarter departs from the arc by up to 2.7e-4 of its
    radius, so within that of the semi-major axis; this one is exact (oml.md section 3.1).
    """
    vsp, _ = oml_export.import_vsp()
    text = (
        'format = 1\nname = "Case"\n[[segment]]\nname = "Case"\n\n[segment.tessellation]\npoints_round = 17\n'
        '[[segment.station]]\nname = "a"\nx_m = 0.0\nsection = { type = "point" }\n'
        '[[segment.station]]\nname = "b"\nx_m = 0.05\npoints_along = 10\n[segment.station.section]\n'
        + OPENVSP_CASES[case]
        + '[[segment.station]]\nname = "c"\nx_m = 0.1\npoints_along = 10\nsection = { type = "point" }\n'
    )
    definition = od.only_segment(od.parse(text, f"{case}.toml"))
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, definition)
    assert not vsp_io.readback_errors(vsp, geom, definition)
    section = sec.build(definition.stations[1])
    polyline = np.array([seg.point(f) for seg in section.segments for f in np.linspace(0, 1, 4001)])
    worst = 0.0
    for w in np.linspace(0, 1, 397, endpoint=False):
        p = vsp.CompPnt01(geom, 0, 0.5, float(w))
        q = np.array([p.y(), p.z()])
        a, b = polyline[:-1], polyline[1:]
        d = b - a
        f = np.clip(
            np.einsum("ij,ij->i", q - a, d) / np.maximum(np.einsum("ij,ij->i", d, d), 1e-300), 0, 1
        )
        worst = max(worst, float(np.min(np.linalg.norm(a + d * f[:, None] - q, axis=1))))
    vsp.ClearVSPModel()
    limits = {
        "ellipse": CUBIC_QUARTER_ERROR * 0.05,
        "polygon": 1e-12,
        "hermite_spline": 1e-6 * math.hypot(0.1, 0.06),
        "bezier_spline": 1e-6 * math.hypot(0.1, 0.06),
    }
    assert worst < limits[case]
