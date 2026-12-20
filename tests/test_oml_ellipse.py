"""The loft to an ellipse, which keeps its own parameter (oml.md section 3.3, item 13; IP-OML-76)."""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import added_stations as ads
from oml import caps, loft, net
from oml import definition as od
from test_oml_free_form import (
    BEZIER,
    BLANK,
    CIRCLE,
    DIFFERING,
    HERMITE,
    PENTAGON,
    SET,
    SQUARE_POLYGON,
    ZERO,
    _body,
)
from test_oml_loft import _derivatives

#: A turn of the normal across a joint above this, in degrees, is an edge. An ellipse's normal is
#: held within 1e-6, so a surface that leans on it turns by that much, 6e-5 degrees, at most twice.
NO_EDGE_DEG = 2e-4

WIDE = od.Ellipse(0.1, 0.06)
TALL = od.Ellipse(0.05, 0.08)


def _rounded(width_m: float, height_m: float, *radii_m: float, **changes) -> od.RoundedRectangle:
    radii = dict(zip(od.Corner, radii_m * (4 // len(radii_m)), strict=True))
    return replace(
        od.RoundedRectangle(width_m, height_m, radii, 0.0, 0.0, od.DEFAULT_KEYSTONE, True),
        **changes,
    )


def _angled(angle_rad: float) -> dict:
    one = od.SideControls(angle_rad, 1.0, 0.0, 0.0)
    return {d: dict.fromkeys(od.Side, one) for d in od.Direction}


SPIRAL = od.SpiralRoundedRectangle(
    0.1, 0.06, dict.fromkeys(od.Corner, 0.01), dict.fromkeys(od.Corner, 0.004)
)
POINT_CONTROLS = _angled(math.radians(60))

#: The neighbors, each joined to the ellipse with its controls set or leaving straight.
NEIGHBORS = {
    "rounded": _rounded(0.1, 0.06, 0.01),
    "small corners": _rounded(0.1, 0.06, 0.001),
    "narrow": _rounded(0.03, 0.06, 0.01),
    "square": _rounded(0.1, 0.1, 0.01),
    "uneven corners": _rounded(0.1, 0.08, 0.01, 0.02, 0.005, 0.03),
    "keystone and skew": _rounded(0.1, 0.08, 0.01, keystone=0.3, skew=0.1),
    "square corners": _rounded(0.1, 0.08, 0.0),
    "two square corners": _rounded(0.1, 0.08, 0.0, 0.01, 0.01, 0.0),
    "spiral": SPIRAL,
    "circle": CIRCLE,
    "ellipse": TALL,
}


def _normal(p: loft.Patch, s: float, f: float) -> np.ndarray:
    return loft.patch_normal(p, s, f)


def _worst_edge_deg(patches: list[loft.Patch], leave_out: int = 0) -> float:
    """The largest turn of the normal between one patch and the next around a whole span."""
    worst = []
    for p, following in zip(patches, patches[1:] + patches[:1], strict=True):
        for s in (0.1, 0.35, 0.5, 0.65, 0.9):
            a, b = _normal(p, s, 1.0), _normal(following, s, 0.0)
            worst.append(math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), a @ b)))
    return max(worst)


def _meets_definition_m(body: od.Segment, patches: list[loft.Patch]) -> float:
    """The farthest any patch is from the surface its stations define."""
    worst = 0.0
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        for p in (p for p in patches if p.span == i):
            for s in (0.0, 0.4, 0.7, 1.0):
                for f in (0.0, 0.3, 0.8, 1.0):
                    lo, hi = p.v_range
                    defined = loft.defining_point(span, p.piece, s, lo + (hi - lo) * f)
                    worst = max(worst, float(np.linalg.norm(loft.patch_point(p, s, f) - defined)))
    return worst


@pytest.mark.parametrize(
    "controls", [ZERO, SET, _angled(math.radians(-30))], ids=["0", "set", "-30"]
)
@pytest.mark.parametrize("name", NEIGHBORS)
@pytest.mark.parametrize("ahead", [True, False], ids=["ellipse ahead", "ellipse behind"])
def test_oml_ellipse_span_is_the_definition(name, controls, ahead):
    """Every patch is the surface the two stations' points and derivatives define, and shares its
    edge with the next."""
    ends = ((WIDE, controls), (NEIGHBORS[name], ZERO))
    body = _body(*(ends if ahead else ends[::-1]))
    patches = loft.loft(body)
    # With a part measured from the normal, within the quintic's 1e-6 of the length scale.
    exact = controls is ZERO
    assert _meets_definition_m(body, patches) < (1e-14 if exact else 2e-7)
    for p, following in zip(patches, patches[1:] + patches[:1], strict=True):
        for s in (0.0, 0.3, 0.6, 1.0):
            edge = loft.patch_point(p, s, 1.0)
            assert np.linalg.norm(edge - loft.patch_point(following, s, 0.0)) < 1e-14
    if "square corners" not in name:
        assert _worst_edge_deg(patches) < NO_EDGE_DEG


RUNS = {
    "blank between": ((_rounded(0.1, 0.06, 0.01), ZERO), (WIDE, BLANK), (CIRCLE, ZERO)),
    "two blank": ((WIDE, SET), (TALL, BLANK), (_rounded(0.1, 0.08, 0.01), BLANK), (CIRCLE, ZERO)),
    "two rectangles": (
        (_rounded(0.1, 0.1, 0.01), ZERO),
        (WIDE, BLANK),
        (_rounded(0.06, 0.1, 0.02), ZERO),
    ),
    "spiral": ((SPIRAL, ZERO), (WIDE, BLANK), (_rounded(0.1, 0.08, 0.01), ZERO)),
    "point": ((od.Point(), POINT_CONTROLS), (WIDE, SET)),
    "point and rectangle": (
        (od.Point(), POINT_CONTROLS),
        (WIDE, BLANK),
        (_rounded(0.1, 0.1, 0.01), ZERO),
    ),
    "circle with four sides": (
        (CIRCLE, DIFFERING),
        (WIDE, ZERO),
    ),
    "polygon": ((SQUARE_POLYGON, SET), (WIDE, SET)),
    "pentagon": ((WIDE, SET), (PENTAGON, ZERO)),
    "hermite": ((HERMITE, SET), (TALL, SET)),
    "blank by a spline": ((BEZIER, SET), (WIDE, BLANK), (PENTAGON, SET)),
}


@pytest.mark.parametrize("name", RUNS)
def test_oml_ellipse_run_is_the_definition(name):
    body = _body(*RUNS[name])
    patches = loft.loft(body)
    assert _meets_definition_m(body, patches) < 2e-7


def test_oml_ellipses_loft_to_ellipses():
    """Between two ellipses that leave straight the section is an ellipse everywhere, as each
    quarter's points are one circle's, stretched."""
    patches = loft.loft(_body((WIDE, ZERO), (TALL, ZERO)))
    assert [p.degrees for p in patches] == [(5, 4)] * 4
    for s in (0.2, 0.5, 0.9):
        half = [abs(loft.patch_point(patches[q], s, 0.0)[1 + q]) for q in (0, 1)]
        for p in patches:
            for f in (0.1, 0.5, 0.8):
                y, z = loft.patch_point(p, s, f)[1:] / half
                assert math.hypot(y, z) == pytest.approx(1.0, abs=1e-12)


def test_oml_ellipse_keeps_its_own_parameter():
    """Beside a rounded rectangle an ellipse is cut at the rectangle's proportions by length, its
    pieces' shares are the parts of its own parameter, and nothing reshapes it."""
    span = loft.layout(_body((WIDE, ZERO), (NEIGHBORS["uneven corners"], ZERO)), 0)
    assert all(slopes == (1.0, 1.0) for slopes in span.a.end_slopes or ())
    assert not span.a.factors
    for q in range(4):
        ours, theirs = (x.pieces[3 * q : 3 * q + 3] for x in (span.a, span.b))
        lengths = [[loft.piece_length(p) for p in x] for x in (ours, theirs)]
        assert lengths[0][0] / sum(lengths[0]) == pytest.approx(lengths[1][0] / sum(lengths[1]))
        assert lengths[0][2] / sum(lengths[0]) == pytest.approx(lengths[1][2] / sum(lengths[1]))
        assert [p.t1 for p in ours[:-1]] == [p.t0 for p in ours[1:]]
        assert (ours[0].t0, ours[-1].t1) == (0.0, 1.0)


@pytest.mark.parametrize(
    "ellipse", [WIDE, TALL, od.Ellipse(0.1, 0.01)], ids=["wide", "tall", "thin"]
)
def test_oml_ellipse_normal_within_its_limit(ellipse):
    body = _body((ellipse, SET), (NEIGHBORS["rounded"], ZERO))
    for piece in loft.layout(body, 0).a.pieces:
        breaks = loft.normal_breaks(piece)
        for lo, hi in zip(breaks, breaks[1:], strict=False):
            t0, t1 = (piece.t0 + (piece.t1 - piece.t0) * f for f in (lo, hi))
            stand_in = loft._quintic_normal(piece.segment, t0, t1)
            for f in np.linspace(0.0, 1.0, 41):
                t = t0 + (t1 - t0) * f
                exact = piece.segment.normal(loft._arc_angle_fraction(piece.segment, t))
                off = np.linalg.norm(loft.bernstein_eval(stand_in, f) - exact)
                assert off <= 1.1 * loft.NORMAL_LIMIT


def test_oml_ellipse_differing_sides_refused():
    with pytest.raises(loft.LoftRefused, match="ellipse whose four sides.*OQ-DES-OML95"):
        loft.loft(_body((WIDE, DIFFERING), (CIRCLE, ZERO)))


def test_oml_ellipse_beside_a_side_the_corners_use_up():
    """A rectangle with no straight part on one side leaves the ellipse's quarter no half side
    there; beside two rectangles that disagree the side is refused, as without the ellipse."""
    full = _rounded(0.1, 0.06, 0.03)
    patches = loft.loft(_body((WIDE, SET), (full, ZERO)))
    assert _worst_edge_deg(patches) < NO_EDGE_DEG
    for ends in ((full, _rounded(0.1, 0.06, 0.01)), (_rounded(0.1, 0.06, 0.01), full)):
        with pytest.raises(loft.LoftRefused, match="OQ-DES-OML100"):
            loft.loft(_body((ends[0], ZERO), (WIDE, BLANK), (ends[1], ZERO)))


# ------------------------------------------------------------------------------- whole bodies


def _volume_mm3(body: od.Segment) -> float:
    """The body's volume from its patches and flat ends by the divergence theorem, without
    FreeCAD."""
    nodes, weights = np.polynomial.legendre.leggauss(16)
    nodes, weights = (nodes + 1) / 2, weights / 2
    flux = 0.0
    last = len(body.stations) - 2
    for patch in loft.loft(body):
        for s, ws in zip(nodes, weights, strict=True):
            for f, wf in zip(nodes, weights, strict=True):
                ps, pf, *_ = _derivatives(patch, float(s), float(f))
                flux += ws * wf * float(loft.patch_point(patch, s, f) @ np.cross(ps, pf))
        for span, s, sign in ((0, 0.0, -1.0), (last, 1.0, 1.0)):
            if patch.span != span:
                continue
            for f, wf in zip(nodes, weights, strict=True):
                x, y, z = loft.patch_point(patch, s, f)
                _, pf, *_ = _derivatives(patch, s, float(f))
                flux += sign * wf * x * (z * pf[1] - y * pf[2]) / 2
    return abs(flux) / 3 * 1e9


SOLIDS = {
    "rounded": ((WIDE, SET), (NEIGHBORS["rounded"], ZERO)),
    "straight": ((WIDE, ZERO), (NEIGHBORS["square"], ZERO)),
    "keystone": ((NEIGHBORS["keystone and skew"], ZERO), (WIDE, _angled(-0.17))),
    "square corners": ((WIDE, _angled(-0.17)), (NEIGHBORS["square corners"], ZERO)),
    "spiral": ((SPIRAL, ZERO), (WIDE, _angled(-0.17))),
    "circle": ((CIRCLE, ZERO), (WIDE, SET)),
    "ellipse": ((WIDE, ZERO), (TALL, ZERO)),
    "polygon": ((SQUARE_POLYGON, ZERO), (WIDE, SET)),
    "blank": RUNS["two blank"],
    "blank by a spline": RUNS["blank by a spline"],
}


@requires_freecad
@pytest.mark.parametrize("name", SOLIDS)
def test_oml_ellipse_body_is_one_valid_solid(fc, name):
    body = _body(*SOLIDS[name])
    solid = fc.module("oml_solid")
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]
    assert found["volume_mm3"] == pytest.approx(_volume_mm3(body), rel=1e-5)


def _capped(controls: dict, kind: od.ClosureType) -> od.Segment:
    body = _body((WIDE, controls), (NEIGHBORS["rounded"], ZERO))
    first = replace(body.stations[0], closure=od.closure(kind))
    return replace(body, stations=(first, *body.stations[1:]))


@requires_freecad
@pytest.mark.parametrize("kind", [od.ClosureType.ROUND, od.ClosureType.EDGE, od.ClosureType.SHARP])
def test_oml_ellipse_cap(fc, kind):
    """A cap closes an ellipse the body leaves straight; the profile of a round one is a half
    ellipsoid's, its tip half the height ahead at the middle. At an angle it waits for its
    question."""
    solid = fc.module("oml_solid")
    body = _capped(ZERO, kind)
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]
    assert found["bound_box_mm"][0] == pytest.approx(-30.0, abs=0.1)
    with pytest.raises(caps.CapRefused, match="'s0'.*ellipse.*OQ-DES-OML96"):
        net.control_net(_capped(SET, kind), 1.0)


# ------------------------------------------------------------------------------------- OpenVSP


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


@pytest.mark.parametrize("neighbor", ["ellipse", "circle"])
def test_oml_ellipse_between_round_stations_is_openvsps(neighbor):
    """Between ellipses and circles that leave straight OpenVSP joins the same points, so they go
    out as they are; beside a rounded rectangle it does not, so the sections go out labeled."""
    assert ads.ways(_body((WIDE, ZERO), (NEIGHBORS[neighbor], ZERO))) == (ads.SpanWay.OWN,)
    assert ads.ways(_body((WIDE, ZERO), (NEIGHBORS["rounded"], ZERO))) == (ads.SpanWay.EDIT_CURVE,)


EXPORTED = {
    "ellipses": ((WIDE, ZERO), (TALL, ZERO)),
    "rounded": ((WIDE, ZERO), (NEIGHBORS["rounded"], ZERO)),
    "angled": ((WIDE, _angled(-0.17)), (NEIGHBORS["square"], ZERO)),
    "three": ((CIRCLE, ZERO), (WIDE, ZERO), (NEIGHBORS["rounded"], ZERO)),
    "polygon": ((SQUARE_POLYGON, ZERO), (WIDE, ZERO)),
}


@requires_freecad
@pytest.mark.parametrize("name", EXPORTED)
def test_oml_ellipse_export_holds_the_tolerances(vsp, fc, name):
    body = _body(*EXPORTED[name])
    chosen = ads.choose(vsp, body, fc)
    tolerance = ads.eq.tolerances(body, 1.0)
    assert max(chosen.distance_mm) <= tolerance["between_stations_mm"]
    assert max(chosen.angle_rad) <= tolerance["normal_angle_rad"]
