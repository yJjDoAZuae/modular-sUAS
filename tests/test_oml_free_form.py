"""Spans that touch a free-form station (oml.md section 3.3; IP-OML-35): the layout in OpenVSP's
parameter t, the stand-in normal on a cubic segment, sharp points, and whole bodies against
OpenVSP's surface of the same stations, today's exact bodies, and FreeCAD's solid of them."""

import functools
import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import definition as od
from oml import free_form as ff
from oml import loft, net, plane_sections, vsp_io
from oml import sections as sec

NOSE = od.only_segment(od.read(oml_export.OML_DIR / "nose.toml"))
TAIL = od.only_segment(od.read(oml_export.OML_DIR / "tail.toml"))
#: The largest turn of the normal across a seam that is not an edge, degrees.
NO_EDGE_DEG = 1e-4


def _both(one: od.SideControls) -> dict:
    return {d: dict.fromkeys(od.Side, one) for d in od.Direction}


ZERO = _both(od.SideControls(0.0, 1.0, 0.0, 0.0))
#: Every control set to something; the slew turns each side the same way about the axis.
SWING = {od.Side.RIGHT: 1, od.Side.BOTTOM: -1, od.Side.LEFT: -1, od.Side.TOP: 1}
SET = {
    d: {s: od.SideControls(-0.1, 1.1, 0.15 * SWING[s], 0.3) for s in od.Side} for d in od.Direction
}
BLANK = _both(od.UNSET)
DIFFERING = {
    d: {
        s: od.SideControls(a, 1.0 + a, 0.0, 0.0)
        for s, a in zip(od.Side, (0.1, -0.1, 0.2, 0.05), strict=True)
    }
    for d in od.Direction
}

BOX = ((0.5, 0.0), (0.5, -0.5), (0.0, -0.5), (-0.5, -0.5), (-0.5, 0.0), (-0.5, 0.5), (0.0, 0.5))
SQUARE_POLYGON = od.Polygon(0.1, 0.1, (*BOX, (0.5, 0.5)), (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5))
PENTAGON = od.Polygon(
    0.1,
    0.06,
    ((0.5, 0.1), (0.2, -0.5), (-0.4, -0.3), (-0.5, 0.2), (0.1, 0.5)),
    (0.0, 0.9, 1.7, 2.6, 3.3),
)
HERMITE = od.HermiteSpline(0.1, 0.06, PENTAGON.points, PENTAGON.t)
#: Two of its four points are sharp.
BEZIER = od.BezierSpline(
    0.1,
    0.06,
    (
        *((0.5, 0.0), (0.5, -0.3), (0.3, -0.5), (0.0, -0.5), (-0.2, -0.5), (-0.5, -0.2)),
        *((-0.5, 0.0), (-0.5, 0.3), (-0.1, 0.5), (0.0, 0.5), (0.2, 0.5), (0.5, 0.25)),
    ),
    (0.0, 1.2, 2.0, 2.9),
    (False, True, True, False),
)


def _rectangle(radius: float, width: float = 0.1) -> od.RoundedRectangle:
    return od.RoundedRectangle(width, 0.08, dict.fromkeys(od.Corner, radius), 0.0, 0.0, 0.5, True)


CIRCLE = od.Circle(0.08)


def _body(*stations: tuple) -> od.Segment:
    """Stations 0.05 m apart, each a section and its controls; C2 at every inner station."""
    last = len(stations) - 1
    return replace(
        NOSE,
        stations=tuple(
            replace(
                NOSE.stations[2],
                name=f"s{i}",
                x_m=0.05 * i,
                section=section,
                controls=controls,
                continuity=0 if i in (0, last) else 2,
                points_along=None if i == 0 else NOSE.stations[2].points_along,
            )
            for i, (section, controls) in enumerate(stations)
        ),
        mirror_planes=(),
    )


def _with_station(body: od.Segment, k: int, **changes) -> od.Segment:
    stations = list(body.stations)
    stations[k] = replace(stations[k], **changes)
    return replace(body, stations=tuple(stations))


# --------------------------------------------------------------------------------- layout in t


def test_oml_free_form_rectangle_laid_out_as_openvsp():
    """OpenVSP's surface of a rounded rectangle passes each joint at the t the layout gives it."""
    section = od.RoundedRectangle(0.1, 0.06, dict.fromkeys(od.Corner, 0.01), 0.0, 0.0, 0.5, False)
    body = _body((section, ZERO), (section, ZERO))
    vsp, _ = oml_export.import_vsp()
    vsp.ClearVSPModel()
    try:
        geom = vsp_io.build(vsp, replace(body, location_m=(0.0, 0.0, 0.0)))
        for stretch in ff.stretches(body.stations[0], sec.build(body.stations[0])):
            p = vsp.CompPnt01(geom, 0, 1.5 / 3.0, stretch.t0 / 4.0)
            assert stretch.segment.point(0.0) == pytest.approx([p.y(), p.z()], abs=1e-9)
    finally:
        vsp.ClearVSPModel()


def test_oml_free_form_circle_even_in_angle():
    body = _body((CIRCLE, ZERO), (SQUARE_POLYGON, ZERO))
    span = loft.layout(body, 0)
    assert span.a.t == pytest.approx([0.5 * i for i in range(9)])
    for k in range(8):
        angle = -0.5 * math.pi * 0.5 * k
        expected = 0.04 * np.array([math.cos(angle), math.sin(angle)])
        assert loft.station_point(span.a, k, 0.0) == pytest.approx(expected, abs=1e-15)


CASES = {
    "polygon to rounded": ((SQUARE_POLYGON, SET), (_rectangle(0.01), SET)),
    "pentagon to rounded": ((PENTAGON, SET), (_rectangle(0.01), SET)),
    "bezier to pentagon": ((BEZIER, SET), (PENTAGON, SET)),
    "hermite to circle": ((HERMITE, SET), (CIRCLE, SET)),
    "bezier to square": ((BEZIER, SET), (_rectangle(0.0), SET)),
    "differing rounded sides": ((SQUARE_POLYGON, SET), (_rectangle(0.01), DIFFERING)),
    "differing circle sides": ((HERMITE, SET), (CIRCLE, DIFFERING)),
    "blank run": ((BEZIER, SET), (PENTAGON, BLANK), (HERMITE, BLANK), (_rectangle(0.01), SET)),
    "blank circle": ((PENTAGON, SET), (CIRCLE, BLANK), (SQUARE_POLYGON, SET)),
}


@pytest.mark.parametrize("name", CASES)
def test_oml_free_form_patches_meet_and_equal_the_definition(name):
    """Neighboring patches share their edge, round a sharp point or not, and every patch is the
    surface the stations' points and derivatives define."""
    body = _body(*CASES[name])
    patches = loft.loft(body)
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        own = [p for p in patches if p.span == i]
        for p, following in zip(own, own[1:] + own[:1], strict=True):
            for s in (0.0, 0.3, 0.6, 1.0):
                edge = loft.patch_point(p, s, 1.0)
                assert np.linalg.norm(edge - loft.patch_point(following, s, 0.0)) < 1e-14
            for s in (0.0, 0.4, 1.0):
                for f in (0.0, 0.3, 1.0):
                    defined = loft.defining_point(span, p.piece, s, f)
                    assert np.linalg.norm(loft.patch_point(p, s, f) - defined) < 1e-14


# ------------------------------------------------------------------- the normal's stand-in


def test_oml_free_form_quintic_speed_matches_to_second_order():
    c = sec.build(_body((HERMITE, SET)).stations[0]).segments[1]
    quintic = ff.quintic_speed(c, "s")
    assert len(quintic) == 6

    def speed(f: float) -> float:
        hodograph = 3.0 * np.diff(c.poles, axis=0)
        return float(np.linalg.norm(loft.bernstein_eval(hodograph, f)))

    h = 1e-4
    for f in (h, 1.0 - h):
        for step in (-h, 0.0, h):
            # Equal value, slope and bending leave a difference of the third order.
            assert loft.bernstein_eval(quintic, f + step) == pytest.approx(
                speed(f + step), rel=1e-8
            )


def test_oml_free_form_steep_quintic_refused():
    """A segment that doubles back, its speed falling sharply inside it, drives the quintic below
    zero."""
    poles = np.array([[0.0, 0.0], [0.04, -0.02], [0.0, 0.04], [0.06, 0.0]])
    with pytest.raises(ff.FreeFormRefused, match="station 's3'"):
        ff.quintic_speed(sec.Bezier(poles), "s3")


def test_oml_free_form_zero_handle_refused_only_where_normal_needed():
    points = list(BEZIER.points)
    points[1] = points[0]
    section = replace(BEZIER, points=tuple(points))
    with pytest.raises(loft.LoftRefused, match="'s0'"):
        loft.loft(_body((section, SET), (PENTAGON, ZERO)))
    loft.loft(_body((section, ZERO), (PENTAGON, ZERO)))


# ------------------------------------------------------------------------------ sharp points


def test_oml_free_form_sharp_point_shares_direction():
    """At a polygon's vertex both sides leave along s (n_A + n_B) / (1 + n_A . n_B), s the tangent
    of the angle times the strength: each side's own normal part is kept."""
    angle = 0.2
    set_ = _both(od.SideControls(angle, 1.0, 0.0, 0.0))
    body = _body((SQUARE_POLYGON, set_), (SQUARE_POLYGON, ZERO))
    patch = next(p for p in loft.loft(body) if p.span == 0 and p.piece == 0)
    h = 1e-6
    along = loft.patch_point(patch, h, 1.0) - loft.patch_point(patch, 0.0, 1.0)
    # The vertex at t = 0.5 is the bottom right one: normals (1, 0) and (0, -1).
    assert along[1] / along[0] == pytest.approx(math.tan(angle), rel=1e-4)
    assert along[2] / along[0] == pytest.approx(-math.tan(angle), rel=1e-4)


def test_oml_free_form_cusp_refused_naming_point():
    cusp = od.Polygon(
        0.1, 0.1, ((0.5, 0.0), (0.0, -0.5), (0.0, 0.0), (0.0, -0.5), (-0.5, 0.5)), (0, 1, 1.5, 2, 3)
    )
    with pytest.raises(loft.LoftRefused, match="'s0'.*point"):
        loft.layout(_body((cusp, SET), (PENTAGON, SET)), 0)


# --------------------------------------------------------------------------------- refusals


def test_oml_loft_free_form_refuses_unmeasured_neighbor():
    spiral = od.SpiralRoundedRectangle(
        0.1, 0.08, dict.fromkeys(od.Corner, 0.01), dict.fromkeys(od.Corner, 0.004)
    )
    for other, kind in (
        (od.Ellipse(0.1, 0.06), "ellipse"),
        (spiral, "spiral_rounded_rectangle"),
    ):
        with pytest.raises(loft.LoftRefused, match=f"span 's0' to 's1'.*{kind}"):
            loft.layout(_body((BEZIER, ZERO), (other, ZERO)), 0)
    with pytest.raises(loft.LoftRefused, match=r"span 's0' to 's1'.*side"):
        loft.layout(_body((BEZIER, DIFFERING), (CIRCLE, ZERO)), 0)


# ------------------------------------------------------------------------------- whole bodies


def _blank_export(body: od.Segment, i: int, added: int, keep_ends: bool) -> od.Segment:
    """Span i with `added` evenly spaced stations, every station the plane's section of the exact
    loft as a `bezier_spline`, and every control blank: what the export writes of it and the import
    reads back."""
    cut = plane_sections.SpanSections(body, i)
    a, b = body.stations[i : i + 2]
    stations = []
    for k, x in enumerate(np.linspace(a.x_m, b.x_m, added + 2)):
        end = k in (0, added + 1)
        st = replace(a if k == 0 else b, x_m=float(x), name=f"e{k}", controls=BLANK)
        st = replace(st, continuity=0 if end else 2, closure=st.closure if end else a.closure)
        if not (end and keep_ends):
            at = cut.at(float(x))
            st = replace(st, section=at.curve, y_m=at.y_m, z_m=at.z_m)
        stations.append(st)
    return replace(body, stations=tuple(stations))


def _nose_export(keep_ends: bool) -> od.Segment:
    """Today's nose with its stations written as `bezier_spline`s, its controls as they are."""
    body = NOSE
    for k in (1, 2) if keep_ends else range(len(NOSE.stations)):
        at = plane_sections.SpanSections(NOSE, max(k - 1, 0)).at(NOSE.stations[k].x_m)
        body = _with_station(body, k, section=at.curve, y_m=at.y_m, z_m=at.z_m)
    return body


#: Each exported body, and how far in mm it may be from OpenVSP's surface of the same stations and
#: from today's exact body.
EXPORTED = {
    "tail": (lambda: _blank_export(TAIL, 0, 8, False), TAIL, 0.025, 0.09),
    "tail, own ends": (lambda: _blank_export(TAIL, 0, 8, True), TAIL, 0.03, None),
    "nose": (lambda: _nose_export(False), NOSE, 0.03, 0.005),
    "nose, own ends": (lambda: _nose_export(True), NOSE, 0.03, None),
}


@functools.cache
def _exported(name: str) -> tuple[od.Segment, list[loft.Patch]]:
    body = EXPORTED[name][0]()
    return body, loft.loft(body)


def _homogeneous(patch: loft.Patch) -> np.ndarray:
    w = patch.weights[..., None]
    return np.concatenate([patch.poles * w, w], axis=2)


def _distance_m(h: np.ndarray, point: np.ndarray, s: float, f: float) -> float:
    """The distance from a point to a patch, by Newton's method from (s, f), kept on the patch."""
    for _ in range(12):
        row, rate = (
            loft.bernstein_eval(h, s),
            loft.bernstein_eval((len(h) - 1) * np.diff(h, axis=0), s),
        )
        p, ps = loft.bernstein_eval(row, f), loft.bernstein_eval(rate, f)
        pf = loft.bernstein_eval((len(row) - 1) * np.diff(row, axis=0), f)
        at = p[:3] / p[3]
        jacobian = np.column_stack([(d[:3] - at * d[3]) / p[3] for d in (ps, pf)])
        step = np.linalg.lstsq(jacobian, point - at, rcond=None)[0]
        new = min(1.0, max(0.0, s + step[0])), min(1.0, max(0.0, f + step[1]))
        if abs(new[0] - s) + abs(new[1] - f) < 1e-12:
            break
        s, f = new
    return float(np.linalg.norm(point - at))


def _farthest_mm(points: list[np.ndarray], patches: list[loft.Patch]) -> float:
    """The farthest any of the points is from the surface the patches make."""
    forms = [_homogeneous(p) for p in patches]
    index, samples = [], []
    for k, h in enumerate(forms):
        for s in np.linspace(0.0, 1.0, 17):
            row = loft.bernstein_eval(h, s)
            for f in np.linspace(0.0, 1.0, 7):
                q = loft.bernstein_eval(row, f)
                samples.append(q[:3] / q[3])
                index.append((k, s, f))
    cloud, worst = np.array(samples), 0.0
    for point in points:
        near: dict[int, tuple[float, float]] = {}
        for j in np.argsort(np.sum((cloud - point) ** 2, axis=1))[:6]:
            near.setdefault(index[j][0], index[j][1:])
        worst = max(worst, min(_distance_m(forms[k], point, *at) for k, at in near.items()))
    return 1e3 * worst


def _points(patches: list[loft.Patch], along: tuple[float, ...]) -> list[np.ndarray]:
    return [loft.patch_point(p, s, 0.5) for p in patches for s in along]


def _from_openvsp_mm(body: od.Segment, points: list[np.ndarray]) -> float:
    """The farthest any of the points is from OpenVSP's surface of the body's stations."""
    vsp, _ = oml_export.import_vsp()
    vsp.ClearVSPModel()
    try:
        here = replace(body, location_m=(0.0, 0.0, 0.0), rotation_rad=(0.0, 0.0, 0.0), parent=None)
        geom = vsp_io.build(vsp, here)
        worst = 0.0
        for p in points:
            worst = max(worst, vsp.ProjPnt01I(geom, vsp.vec3d(*map(float, p)))[0])
        return 1e3 * worst
    finally:
        vsp.ClearVSPModel()


@pytest.mark.parametrize("name", EXPORTED)
def test_oml_free_form_export_near_openvsp_and_exact(name):
    body, patches = _exported(name)
    _, exact, from_openvsp, from_exact = EXPORTED[name]
    along = (0.5,) if len(patches) > 300 else (0.15, 0.5, 0.85)
    points = _points(patches, along)
    assert _from_openvsp_mm(body, points) < from_openvsp
    if from_exact is not None:
        assert _farthest_mm(points[::3], loft.loft(exact)) < from_exact


@requires_freecad
@pytest.mark.parametrize("name", EXPORTED)
def test_oml_free_form_export_one_valid_solid(fc, name):
    solid = fc.module("oml_solid")
    built = solid.build(net.control_net(_exported(name)[0], 1.0))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1


def _hand_square() -> od.BezierSpline:
    """Today's 100 mm square as a designer writes it: each straight half side with its handles at
    thirds, each corner one cubic, labeled with OpenVSP's layout of the rounded rectangle."""
    h, r = 0.5, 0.1
    k = 4.0 / 3.0 * (math.sqrt(2.0) - 1.0) * r
    s = h - r
    quarter = (
        *((h, 0.0), (h, -s / 3), (h, -2 * s / 3), (h, -s), (h, -s - k), (s + k, -h)),
        *((s, -h), (2 * s / 3, -h), (s / 3, -h)),
    )
    points = []
    for q in range(4):
        for y, z in quarter:
            points.append(((y, z), (z, -y), (-y, -z), (-z, y))[q])
    share = s / (2 * h)
    t = [v for q in range(4) for v in (q, q + share, q + 1 - share)]
    return od.BezierSpline(0.1, 0.1, tuple(points), tuple(map(float, t)), (True,) * 12)


def test_oml_loft_free_form_span_joins_equal_t():
    # The tail's two end stations, every control leaving along the axis: OpenVSP's own surface.
    body = _blank_export(TAIL, 0, 0, False)
    body = replace(body, stations=tuple(replace(st, controls=ZERO) for st in body.stations))
    assert _from_openvsp_mm(body, _points(loft.loft(body), (0.15, 0.5, 0.85))) < 0.001
    # The nose's first square written by hand, before the identical square: today's prism.
    body = _with_station(NOSE, 2, section=_hand_square())
    ours = [p for p in loft.loft(body) if p.span == 2]
    today = [p for p in loft.loft(NOSE) if p.span == 2]
    assert _farthest_mm(_points(ours, (0.15, 0.5, 0.85)), today) < 0.003


def _two_sided(circle_exact: bool) -> od.Segment:
    """Today's nose with its first square blank at C2, and its 85 mm circle as it is or written as
    the export writes it."""
    body = _with_station(NOSE, 2, controls=BLANK, continuity=2)
    if circle_exact:
        return body
    at = plane_sections.SpanSections(NOSE, 0).at(NOSE.stations[1].x_m)
    return _with_station(body, 1, section=at.curve, y_m=at.y_m, z_m=at.z_m)


def test_oml_loft_blank_two_sided_station_is_local():
    body = _two_sided(False)
    built, found = loft.as_built(body)
    assert found == {2}
    # A C2 station's derivatives go as its spans' lengths, which a control does not know of, so its
    # strength differs toward the two by their ratio and its curvature by the ratio squared.
    before, after = (loft.span_length_m(*body.stations[k : k + 2]) for k in (1, 2))
    for direction, ratio in ((od.Direction.PREVIOUS, 1.0), (od.Direction.NEXT, after / before)):
        for control in built.stations[2].controls[direction].values():
            assert math.degrees(control.angle_rad) == pytest.approx(4.292, abs=5e-4)
            assert control.strength / ratio == pytest.approx(1.2998, abs=5e-5)
            assert control.curvature / ratio**2 == pytest.approx(-0.2684, abs=5e-5)
            assert control.slew_rad == pytest.approx(0.0, abs=1e-9)
    # The span beyond the square is the one those values make with no free-form station near.
    exact = _with_station(_two_sided(True), 2, controls=built.stations[2].controls)
    beyond = [p for p in loft.loft(body) if p.span == 2]
    same = [p for p in loft.loft(exact) if p.span == 2]
    assert _farthest_mm(_points(beyond, (0.15, 0.5, 0.85)), same) < 1e-4


@requires_freecad
def test_oml_loft_blank_two_sided_station_builds(fc):
    solid = fc.module("oml_solid")
    body = _two_sided(False)
    built = solid.build(net.control_net(body, 1.0))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    x = 1e3 * body.stations[2].x_m
    across = [e for e in solid.seam_angles(built) if abs(e["x_mm"] - x) < 1e-3]
    assert across
    assert max(e["angle_deg"] for e in across) < NO_EDGE_DEG


@pytest.mark.parametrize("toward", od.Direction)
def test_oml_loft_control_set_toward_one_neighbor_no_crease(toward):
    """Today's nose with its 85 mm circle at C2 and set toward one neighbor only: the value holds
    toward the other too (regression: a crease of 24 degrees there)."""
    controls = {d: ZERO[d] if d is toward else BLANK[d] for d in od.Direction}
    body = _with_station(NOSE, 1, controls=controls, continuity=2)
    patches = loft.loft(body)
    before, after = ([p for p in patches if p.span == i] for i in (0, 1))
    for p in after:
        for f in (0.1, 0.5, 0.9):
            point, normal = loft.patch_point(p, 0.0, f), loft.patch_normal(p, 0.0, f)
            turns = []
            for q in before:
                for g in np.linspace(0.0, 1.0, 201):
                    gap = np.linalg.norm(loft.patch_point(q, 1.0, g) - point)
                    turns.append((gap, float(loft.patch_normal(q, 1.0, g) @ normal)))
            assert math.degrees(math.acos(min(1.0, min(turns)[1]))) < 0.5


@pytest.mark.parametrize("body", [NOSE, TAIL], ids=["nose", "tail"])
def test_oml_plane_section_lies_on_the_loft(body):
    """A plane's section of the exact loft, as the export writes it: 48 cubics, labels rising
    through one turn, and every point of it on the loft."""
    i = len(body.stations) - 2
    a, b = body.stations[i : i + 2]
    x = 0.6 * a.x_m + 0.4 * b.x_m
    cut = plane_sections.SpanSections(body, i).at(x)
    assert len(cut.curve.t) == 48
    assert np.all(np.diff([*cut.curve.t, od.T_PERIOD]) > 0.0)
    st = replace(a, section=cut.curve, y_m=cut.y_m, z_m=cut.z_m)
    whole = replace(body, mirror_planes=())
    surface = [p for p in loft.loft(whole) if p.span == i]
    points = [
        np.array([x, cut.y_m, cut.z_m]) + np.array([0.0, *g.point(f)])
        for g in sec.build(st).segments
        for f in (0.0, 0.5)
    ]
    ends, middles = points[::2], points[1::2]
    far = _farthest_mm(ends, surface), _farthest_mm(middles, surface)
    assert far[0] < 1e-6
    assert far[1] < 0.01


# ------------------------------------------------------------------------------------- tips

TIPS = {
    "pointed": _both(od.SideControls(0.5, 1.0, 0.0, 0.2)),
    "blunt": _both(od.SideControls(math.pi / 2, 1.0, 0.0, 0.0)),
    "blank": BLANK,
}
TIP_SECTIONS = {"polygon": (PENTAGON, 5), "hermite": (HERMITE, 7), "bezier": (BEZIER, 7)}


def _tip(tip: str, section: str) -> od.Segment:
    body = _body((od.Point(), TIPS[tip]), (TIP_SECTIONS[section][0], ZERO))
    return _with_station(body, 1, closure=od.closure(od.ClosureType.FLAT))


@pytest.mark.parametrize("section", TIP_SECTIONS)
@pytest.mark.parametrize("tip", TIPS)
def test_oml_loft_tip_beside_free_form(tip, section):
    """A point is laid out as a circle there is: quarters at whole values of t."""
    body = _tip(tip, section)
    span = loft.layout(body, 0)
    patches = loft.loft(body)
    assert max(p.degrees[1] for p in patches) <= TIP_SECTIONS[section][1]
    for p in patches:
        for s in (0.0, 0.3, 1.0):
            got = loft.patch_point(p, s, 0.4)
            assert np.linalg.norm(got - loft.defining_point(span, p.piece, s, 0.4)) < 1e-14


def test_oml_loft_flat_tip_beside_free_form_refused():
    body = _with_station(_tip("blunt", "polygon"), 0, x_m=0.05)
    body = _with_station(body, 1, controls=TIPS["blunt"])
    with pytest.raises(loft.LoftRefused, match="s0.*flat"):
        loft.layout(body, 0)


@requires_freecad
@pytest.mark.parametrize("section", TIP_SECTIONS)
@pytest.mark.parametrize("tip", ["pointed", "blunt"])
def test_oml_solid_tip_beside_free_form(fc, tip, section):
    solid = fc.module("oml_solid")
    s = solid.summary(solid.build(net.control_net(_tip(tip, section), 1.0)))
    assert s["valid"] and s["closed"] and s["solids"] == 1
