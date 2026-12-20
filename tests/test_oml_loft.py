"""The decided loft (oml.md section 3.3; IP-OML-11), measured on its exact patches.

Today's bodies close their ends flat, with no point stations (oml.md section 2.3), so "today's
spans" are the ones between their sections: the nose's circle to circle, circle to square and
square to square, and the tail's square to its 30 x 60 mm station. Spans from a point are measured
on bodies of their own (section 3.3 item 10).
"""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from oml import definition as od
from oml import loft, vsp_io
from oml import sections as sec

NOSE = od.only_segment(od.read(oml_export.OML_DIR / "nose.toml"))
TAIL = od.only_segment(od.read(oml_export.OML_DIR / "tail.toml"))
#: Today's spans between two sections: (body, span index).
TODAY = [(NOSE, 0), (NOSE, 1), (NOSE, 2), (TAIL, 0)]
TODAY_IDS = ["nose circles", "nose circle-square", "nose squares", "tail"]

CONTROLS = """[segment.station.controls.both.all_sides]
angle_rad = 0.0
strength = 1.0
curvature = 0.0
"""


def _body(*sections: str, planes: str = "") -> od.Segment:
    """A body of the given section tables (without the header), stations 0.05 m apart, every
    control set to leave along the axis."""
    text = (
        'format = 1\nname = "Body"\n[[segment]]\nname = "Body"\n\n[segment.tessellation]\npoints_round = 17\n'
        + planes
    )
    for i, s in enumerate(sections):
        along = "points_along = 10\n" if i else ""
        text += f'\n[[segment.station]]\nname = "s{i}"\nx_m = {0.05 * i!r}\n{along}[segment.station.section]\n{s}'
        if "point" not in s:
            text += CONTROLS
    return od.only_segment(od.parse(text, "body.toml"))


SQUARE = 'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\ncorner_radius_m = 0.01\n'
TRAPEZOID = (
    'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.08\ncorner_radius_m = 0.01\n'
    "keystone = 0.3\n"
)
CIRCLE_85 = 'type = "circle"\ndiameter_m = 0.085\n'
CIRCLE_60 = 'type = "circle"\ndiameter_m = 0.06\n'
CIRCLE_100 = 'type = "circle"\ndiameter_m = 0.1\n'
POINT = 'type = "point"\n'


# --------------------------------------------------------------------------------- layouts


@pytest.mark.parametrize("neighbor", [SQUARE, TRAPEZOID], ids=["square", "trapezoid"])
def test_oml_loft_circle_arcs_in_neighbor_proportions(neighbor):
    body = _body(CIRCLE_85, neighbor)
    circle, other = loft.span_sections(body, 0)
    segs, near = circle.segments, other.segments
    for q in range(4):
        quarter = [near[3 * q + i].length_m for i in range(3)]
        for i in range(3):
            arc = segs[3 * q + i]
            assert isinstance(arc, sec.Arc)
            share = quarter[i] / sum(quarter)
            assert abs(arc.turn_rad) == pytest.approx(math.pi / 2 * share, rel=1e-12)
        # The quarter points, the side midpoints, are joints: quarter q starts at angle -q pi/2.
        start = segs[3 * q].point(0.0)
        expected = 0.0425 * np.array([math.cos(-q * math.pi / 2), math.sin(-q * math.pi / 2)])
        assert np.linalg.norm(start - expected) < 1e-15


def test_oml_loft_circles_share_one_layout():
    square_turns = loft.proportional_side_turns(sec.build(_body(SQUARE, SQUARE).stations[0]))
    trapezoid_turns = loft.proportional_side_turns(
        sec.build(_body(TRAPEZOID, TRAPEZOID).stations[0])
    )
    # Point, circle, circle, square: both the circle-to-circle and the point-to-circle span take
    # the square's layout, and both circles of the circle-to-circle span carry it.
    body = _body(POINT, CIRCLE_60, CIRCLE_85, SQUARE)
    assert loft.circle_layout(body, 0) == square_turns
    assert loft.circle_layout(body, 1) == square_turns
    a, b = loft.span_sections(body, 1)
    for sa, sb in zip(a.segments, b.segments, strict=True):
        assert sa.turn_rad == pytest.approx(sb.turn_rad, rel=1e-12)
    # Equally near rounded rectangles on both sides: the forward one's layout.
    tie = _body(TRAPEZOID, CIRCLE_60, CIRCLE_85, SQUARE)
    assert loft.circle_layout(tie, 1) == trapezoid_turns
    # No rounded rectangle anywhere: three equal arcs per quarter.
    none = _body(POINT, CIRCLE_60, CIRCLE_85, POINT)
    assert loft.circle_layout(none, 1) == [(math.pi / 6, math.pi / 6)] * 4


@pytest.mark.parametrize(("body", "i"), [(TAIL, 0), (NOSE, 1)], ids=["tail", "circle-square"])
def test_oml_loft_corners_keep_own_form(body, i):
    span = loft.layout(body, i)
    share = loft.shares(span.a.section, span.b.section)
    for ss in (span.a, span.b):
        segs = ss.section.segments
        n = len(segs)
        raw = [g.length_m * loft.end_speed_factor(g) / w for g, w in zip(segs, share, strict=True)]
        for k in range(n):
            if loft.is_corner(k):
                assert ss.end_slopes[k] == (1.0, 1.0)
                # The station's edge of the corner patch is the arc's own rational quadratic.
                poles, weights = loft.span_patch(span.a, span.b, k)
                if ss is span.a:
                    arc_poles, arc_w = segs[k].rational_quadratic()
                    for f in (0.0, 0.3, 0.7, 1.0):
                        hom = loft.bernstein_eval(
                            np.hstack([arc_poles * arc_w[:, None], arc_w[:, None]]), f
                        )
                        row = loft.bernstein_eval(
                            np.concatenate(
                                [poles[0] * weights[0][:, None], weights[0][:, None]], 1
                            ),
                            f,
                        )
                        p = row[:3] / row[3]
                        expected = hom[:2] / hom[2] + np.array([ss.station.y_m, ss.station.z_m])
                        assert np.linalg.norm(p[1:] - expected) < 1e-15
                continue
            start, end = ss.end_slopes[k]
            prev, nxt = (k - 1) % n, (k + 1) % n
            for slope, other in ((start, prev), (end, nxt)):
                speed = raw[k] * slope
                if loft.is_corner(other):
                    assert speed == pytest.approx(raw[other], rel=1e-12)
                else:
                    assert speed == pytest.approx(math.sqrt(raw[k] * raw[other]), rel=1e-12)


def test_oml_loft_steep_half_side_degree():
    span = loft.layout(TAIL, 0)
    steep = [
        (k, s)
        for ss in (span.a, span.b)
        for k, s in enumerate(ss.end_slopes)
        if max(s) > loft.CUBIC_SLOPE_LIMIT
    ]
    assert steep, "today's tail needs an end slope above 3 on a straight half side"
    for _k, (alpha, beta) in steep:
        assert max(alpha, beta) == pytest.approx(4.05, abs=0.01)
        r = loft.reparameterization(alpha, beta)
        assert len(r) - 1 == max(4, math.ceil(alpha + beta)) == 6
        assert np.all(np.diff(r) >= 0.0)  # monotone: its Bernstein coefficients rise


def test_oml_loft_backward_arc_refused():
    """A circle divided against the item 2 proportions, whose half sides then turn far less than
    its corners: matching its speed would need a slope above 3 on an arc. Under item 2's own
    layout the slopes stay near 1, so this is the refusal, exercised directly."""
    square = sec.build(_body(SQUARE, SQUARE).stations[0])
    circle = loft.divided_circle(0.085, [(0.01, 0.01)] * 4)
    with pytest.raises(loft.LoftRefused, match=r"span 'a' to 'b': piece \d+, a circle's half side"):
        loft.end_slopes(circle, square, "span 'a' to 'b'")


#: Four sides set four ways, and a tip's sides alike.
FOUR_WAYS = {
    side: od.SideControls(a, 1.0 + a, 0.0, max(a, 0.0))
    for side, a in zip(od.Side, (0.1, -0.1, 0.2, 0.05), strict=True)
}
ALIKE = dict.fromkeys(od.Side, od.SideControls(0.5, 1.0, 0.0, 0.2))


def _differing(first: str, controls: dict, last: str) -> od.Segment:
    """`first` to a circle whose four sides differ, and that to `last`."""
    body = _body(first, CIRCLE_85, last)
    a, b, c = body.stations
    return replace(
        body,
        stations=(
            replace(a, controls={**a.controls, od.Direction.NEXT: controls}),
            replace(b, controls={**b.controls, od.Direction.PREVIOUS: FOUR_WAYS}),
            c,
        ),
    )


@pytest.mark.parametrize(
    "first, controls, degree",
    [(CIRCLE_60, FOUR_WAYS, 7), (POINT, ALIKE, 9), (POINT, FOUR_WAYS, 9)],
    ids=["circle", "tip", "tip that differs"],
)
def test_oml_loft_differing_circles_within_the_degree_limit(first, controls, degree):
    """Two circles whose sides differ share the spread's denominator, and take equal arcs whatever
    the rest of the body has: the surface is the same beside a rectangle as beside a circle, and is
    the one the stations' points and derivatives define."""
    beside_square, beside_circle = (
        loft.span_patches(_differing(first, controls, last), 0) for last in (SQUARE, CIRCLE_100)
    )
    assert max(max(p.degrees) for p in beside_square) == degree
    span = loft.layout(_differing(first, controls, SQUARE), 0)
    for p, q in zip(beside_square, beside_circle, strict=True):
        assert p.poles == pytest.approx(q.poles, abs=1e-15)
        for s in (0.2, 0.7):
            for f in (0.0, 0.4, 1.0):
                got = loft.patch_point(p, s, f)
                assert np.linalg.norm(got - loft.defining_point(span, p.piece, s, f)) < 1e-14


def test_oml_loft_side_middles_with_mixed_corners():
    """A quarter whose corner is square at every station has one piece fewer, so a side's middle is
    not at an even share of the pieces: each is still found where the side is."""
    mixed = SQUARE.replace(
        "corner_radius_m = 0.01",
        "corner_radius_m = { top_right = 0.0, bottom_right = 0.0, "
        "bottom_left = 0.01, top_left = 0.01 }",
    )
    span = loft.layout(_body(mixed, mixed), 0)
    assert len(span.a.pieces) == 10
    for k, direction in enumerate(loft.SIDE_DIRECTIONS):
        middle = loft.station_point(span.a, *loft.side_middle(span.a, k))
        assert middle == pytest.approx(0.05 * direction, abs=1e-15)


#: Corners that use up the right and left sides.
NO_SIDES = 'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.08\ncorner_radius_m = 0.04\n'


@pytest.mark.parametrize("other", [CIRCLE_85, NO_SIDES], ids=["circle", "the same"])
def test_oml_loft_sides_the_corners_use_up(other):
    """A corner radius of half the height leaves the sides no length. They are dropped, not lofted
    as slivers as wide as the rounding, and the corners meet smoothly at the sides' middles."""
    body = _body(NO_SIDES, other)
    patches = loft.span_patches(body, 0)
    assert len(patches) == 8
    for p, q in zip(patches, [*patches[1:], patches[0]], strict=True):
        for s in (0.0, 0.3, 0.7, 1.0):
            assert np.linalg.norm(loft.patch_point(p, s, 1.0) - loft.patch_point(p, s, 0.0)) > 5e-3
            turn = np.cross(loft.patch_normal(p, s, 1.0), loft.patch_normal(q, s, 0.0))
            assert np.linalg.norm(turn) < 1e-9
    span = loft.layout(body, 0)
    for k, direction in enumerate(loft.SIDE_DIRECTIONS):
        middle = loft.station_point(span.a, *loft.side_middle(span.a, k))
        assert middle == pytest.approx(np.array([0.05, 0.04]) * direction, abs=1e-15)


@pytest.mark.parametrize("stations", [(NO_SIDES, SQUARE), (SQUARE, NO_SIDES)])
def test_oml_loft_side_at_one_station_only_refused(stations):
    with pytest.raises(loft.LoftRefused, match="right side.*OQ-DES-OML100"):
        loft.layout(_body(*stations), 0)


def test_oml_loft_corners_past_the_middle_refused():
    # A keystone so strong that the top corners' arcs pass the top side's midpoint.
    body = _body(SQUARE, SQUARE)
    rr = replace(body.stations[1].section, keystone=0.02)
    body = replace(body, stations=(body.stations[0], replace(body.stations[1], section=rr)))
    with pytest.raises(loft.LoftRefused, match="span 's0' to 's1'.*rounded_rectangle.*midpoint"):
        loft.layout(body, 0)


@pytest.mark.parametrize(("body", "i"), TODAY, ids=TODAY_IDS)
def test_oml_loft_shares_by_averaged_length(body, i):
    a, b = loft.span_sections(body, i)
    lengths = [(p.length_m + q.length_m) / 2 for p, q in zip(a.segments, b.segments, strict=True)]
    shares = loft.shares(a, b)
    assert shares == pytest.approx([x / sum(lengths) for x in lengths], rel=1e-15)
    assert sum(shares) == pytest.approx(1.0, rel=1e-15)


@pytest.mark.parametrize(("body", "i"), TODAY, ids=TODAY_IDS)
def test_oml_loft_patch_degree_within_limit(body, i):
    for patch in loft.span_patches(body, i):
        assert max(patch.degrees) <= loft.MAX_DEGREE


@pytest.mark.parametrize(("body", "i"), TODAY, ids=TODAY_IDS)
def test_oml_loft_patches_are_the_defining_formula(body, i):
    """Each patch equals the span's definition, evaluated independently by trigonometry with the
    controls blended by `definition.corner_spread`, to rounding."""
    span = loft.layout(body, i)
    for patch in loft.span_patches(body, i):
        lo, hi = patch.v_range
        for s in (0.0, 0.25, 0.6, 1.0):
            for f in (0.0, 0.2, 0.5, 0.85, 1.0):
                got = loft.patch_point(patch, s, f)
                want = loft.defining_point(span, patch.piece, s, lo + (hi - lo) * f)
                assert np.linalg.norm(got - want) < 1e-15


def test_oml_corner_controls_quintic():
    """Today's tail station 2, whose sides' controls differ: across each corner every component of
    the derivatives follows the quintic smoothstep in the arc's own parameter, and along every side
    it is constant."""
    span = loft.layout(TAIL, 0)
    ss = span.b
    for k in range(len(ss.section.segments)):
        terms = loft.piece_terms(ss, k)
        seg = ss.section.segments[k]
        first, second = (ss.sides[j] for j in loft.piece_sides(k))
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            w = float(loft.bernstein_eval(terms.w, f))
            d = loft.bernstein_eval(terms.d, f) / w
            e = loft.bernstein_eval(terms.e, f) / w
            if loft.is_corner(k):
                # The arc's parameter is the piece's: a corner is not reparameterized.
                g = od.corner_spread(f)
                cp, cn, _, ep, en, _ = (1 - g) * first.components + g * second.components
                hom = loft.bernstein_eval(
                    np.hstack(
                        [
                            seg.rational_quadratic()[0] * seg.rational_quadratic()[1][:, None],
                            seg.rational_quadratic()[1][:, None],
                        ]
                    ),
                    f,
                )
                n = (hom[:2] / hom[2] - seg.center) / seg.radius_m
            else:
                cp, cn, _, ep, en, _ = first.components
                n = seg.normal(0.0)
            n3 = np.array([0.0, *n])
            assert np.allclose(d, ss.scale_m * (cp * loft.AXIS + cn * n3), atol=1e-15, rtol=0)
            assert np.allclose(e, ss.scale_m * (ep * loft.AXIS + en * n3), atol=1e-15, rtol=0)


@pytest.mark.parametrize(("body", "i"), TODAY, ids=TODAY_IDS)
def test_oml_loft_keeps_shared_symmetry(body, i):
    """Each section, reflected in every mirror plane both stations share, lies on itself; between two
    circles every section is round (oml.md section 3.4 item 7). Measured on the whole section from
    the defining formula, not only the built cell."""
    span = loft.layout(body, i)
    n = len(span.a.section.segments)
    center = lambda s: (  # noqa: E731
        (1 - s) * np.array([span.a.station.y_m, span.a.station.z_m])
        + s * np.array([span.b.station.y_m, span.b.station.z_m])
    )
    for s in (0.25, 0.5, 0.75):
        pts = np.array(
            [
                loft.defining_point(span, k, s, f)[1:]
                for k in range(n)
                for f in np.linspace(0, 1, 400)
            ]
        )
        c = center(s) if span.a.station.z_m == span.b.station.z_m else None
        for plane in body.mirror_planes:
            normal = np.array(plane.normal[1:])
            mirrored = pts - 2.0 * np.outer(pts @ normal, normal)
            gaps = [float(np.min(np.linalg.norm(pts - q, axis=1))) for q in mirrored[::7]]
            spacing = float(np.max(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
            assert max(gaps) < spacing
        if all(isinstance(st.section, od.Circle) for st in (span.a.station, span.b.station)):
            radii = np.linalg.norm(pts - c, axis=1)
            assert np.ptp(radii) < 1e-15


# ------------------------------------------------------------------------ spiral spans (IP-OML-20)

LIMITS = "limits = { min_corner_radius_m = 0.002, max_setback_m = 0.04 }\n"
RECT = 'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.08\ncorner_radius_m = 0.01\n'
DIFFERING = """[segment.station.controls.both.right]
angle_rad = 0.2
strength = 1.5
curvature = 0.0
[segment.station.controls.both.bottom]
angle_rad = -0.1
strength = 1.0
curvature = 0.3
[segment.station.controls.both.top]
angle_rad = 0.0
strength = 0.8
curvature = 0.0
"""


def _spiral(radius: float, length: float, width: float = 0.1, height: float = 0.08) -> str:
    return (
        f'type = "spiral_rounded_rectangle"\nwidth_m = {width!r}\nheight_m = {height!r}\n'
        f"corner_radius_m = {radius!r}\ntransition_length_m = {length!r}\n"
    )


def _span(first: str, second: str, controls: str = CONTROLS) -> od.Segment:
    text = (
        'format = 1\nname = "Body"\n'
        + LIMITS
        + '[[segment]]\nname = "Body"\n[segment.tessellation]\npoints_round = 17\n'
    )
    text += '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n'
    text += (
        '\n[[segment.station]]\nname = "a"\nx_m = 0.0\n[segment.station.section]\n'
        + first
        + controls
    )
    text += (
        '\n[[segment.station]]\nname = "b"\nx_m = 0.06\npoints_along = 10\n[segment.station.section]\n'
        + second
        + controls
    )
    return od.only_segment(od.parse(text, "body.toml"))


DECIDED = _spiral(0.01, 0.01132)
NEIGHBORS = {
    "rounded rectangle": RECT,
    "circle": CIRCLE_85,
    "spiral, shorter transitions": _spiral(0.01, 0.006),
    "spiral, twice the size": _spiral(0.02, 0.02264, 0.2, 0.16),
}


#: The angle, in degrees, below which a joint has no edge. Evaluating the derivatives of these
#: high-degree rational patches at a joint is good to about 1e-6 degrees: the same 8.5e-7 degrees
#: appears at joints that nothing reparameterizes, and OQ-DES-OML14's study measured it too, against
#: the 2.26 degree edge the reweighting removes.
NO_EDGE_DEG = 1e-5


def _corner_runs(pieces) -> list[list[int]]:  # noqa: ANN001
    runs: list[list[int]] = []
    for k, p in enumerate(pieces):
        if p.is_corner:
            if runs and runs[-1][-1] == k - 1 and pieces[k - 1].sides == p.sides:
                runs[-1].append(k)
            else:
                runs.append([k])
    return runs


def _edge_deg(span: loft.Span, k: int, s: float) -> float:
    """The angle between the surface's derivatives in v either side of the joint after piece k, at
    s along the body, from the exact patches."""

    def tangent(piece: int, end: int) -> np.ndarray:
        poles, weights = loft.span_patch(span.a, span.b, piece)
        hom = np.concatenate([poles * weights[..., None], weights[..., None]], axis=2)
        row = loft.bernstein_eval(hom, s)  # (M + 1) x 4, homogeneous, round the body
        n = len(row) - 1
        h, dh = (row[-1], n * (row[-1] - row[-2])) if end else (row[0], n * (row[1] - row[0]))
        return (dh[:3] * h[3] - h[:3] * dh[3]) / h[3] ** 2

    a, b = tangent(k, 1), tangent(k + 1, 0)
    c = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


@pytest.mark.parametrize("neighbor", list(NEIGHBORS), ids=list(NEIGHBORS))
def test_oml_loft_spiral_corner_cut_at_length_fractions(neighbor):
    body = _span(DECIDED, NEIGHBORS[neighbor])
    span = loft.layout(body, 0)
    assert len(span.a.pieces) == len(span.b.pieces)
    corners = (
        [list(q[1:-1]) for q in loft._quarters(span.a.section)],
        [list(q[1:-1]) for q in loft._quarters(span.b.section)],
    )
    for q, (run_a, run_b) in enumerate(
        zip(_corner_runs(span.a.pieces), _corner_runs(span.b.pieces), strict=True)
    ):
        joints = sorted(
            set(loft._joint_fractions(corners[0][q])) | set(loft._joint_fractions(corners[1][q]))
        )
        for ss, run in ((span.a, run_a), (span.b, run_b)):
            lengths = np.cumsum([loft.piece_length(ss.pieces[k]) for k in run])
            fractions = list(lengths[:-1] / lengths[-1])
            # Every joint or cut of either corner, and nothing else, at the same fraction on both.
            merged = [x for i, x in enumerate(joints) if i == 0 or x - joints[i - 1] > 1e-12]
            assert fractions == pytest.approx(merged, abs=1e-12)
    if neighbor == "spiral, twice the size":
        assert len(span.a.pieces) == 4 * 5  # the same L_t / R: nothing is cut
    for k in range(len(span.a.pieces) - 1):
        for s in (0.3, 0.7):
            assert _edge_deg(span, k, s) < NO_EDGE_DEG
    assert span.b.factors == ()  # the forward station carries the reparameterization


@pytest.mark.parametrize("controls", [CONTROLS, DIFFERING], ids=["constant", "spread"])
def test_oml_loft_spiral_inner_joint_reweighted(controls):
    """The spiral station forward, beside a plain one whose speed ratios across the joints differ:
    each reweighted piece is its own form with its i-th homogeneous coefficient times mu^i, so its
    shape and field are unchanged; there is no edge at a joint; and every patch is within the
    degree limit."""
    body = _span(DECIDED, RECT, controls)
    span = loft.layout(body, 0)
    reweighted = [k for k, m in enumerate(span.a.factors) if abs(m - 1.0) > 1e-9]
    assert reweighted, "the stations' speed ratios across the joints should differ"
    plain = replace(span.a, factors=(1.0,) * len(span.a.pieces))
    for k in reweighted:
        mu = span.a.factors[k]
        got, own = loft.piece_terms(span.a, k), loft.piece_terms(plain, k)
        for f in (0.0, 0.3, 0.7, 1.0):
            t = mu * f / ((1 - f) + mu * f)
            for x, y in ((got.c, own.c), (got.d, own.d), (got.e, own.e)):
                lhs = loft.bernstein_eval(x, f) / loft.bernstein_eval(got.w, f)
                rhs = loft.bernstein_eval(y, t) / loft.bernstein_eval(own.w, t)
                assert np.allclose(lhs, rhs, atol=1e-15, rtol=0)
    for k in range(len(span.a.pieces) - 1):
        assert _edge_deg(span, k, 0.5) < NO_EDGE_DEG
    assert all(max(p.degrees) <= loft.MAX_DEGREE for p in loft.span_patches(body, 0))


@pytest.mark.parametrize("length", [0.004, 0.01132, 0.016, 0.02], ids=lambda x: f"L_t={x}")
def test_oml_spiral_corner_spread_rate_matched(length):
    """psi runs 0 to 1, linear in each piece; its rate along the section is equal either side of each
    inner joint; with no arc (L_t = 2 R) each transition takes half; the field's spread has degree 5
    in each piece's parameter."""
    section = sec.build(_span(_spiral(0.01, length), RECT).stations[0])
    for quarter in loft._quarters(section):
        corner = quarter[1:-1]
        psi = loft._corner_psi(corner)
        assert psi[0][0] == 0.0 and psi[-1][1] == 1.0
        assert all(p[1] == q[0] for p, q in zip(psi, psi[1:], strict=False))
        if len(corner) == 2:
            assert psi == [(0.0, 0.5), (0.5, 1.0)]
        for k in range(len(corner) - 1):
            left = (psi[k][1] - psi[k][0]) / loft._end_speed(corner[k], 1.0)
            right = (psi[k + 1][1] - psi[k + 1][0]) / loft._end_speed(corner[k + 1], 0.0)
            assert left == pytest.approx(right, rel=1e-12)
        for p0, p1 in psi:
            assert len(loft.compose(loft.QUINTIC_SPREAD, np.array([p0, p1]))) - 1 == 5


# ------------------------------------------------------------------------ point stations (item 10)


def _tip_body(
    tip_angle_deg: float,
    tip_curvature: float,
    gap_m: float,
    body_angle_deg: float,
    section: str = 'type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01',
    top_bottom_strength: float = 1.0,
    aft: bool = False,
) -> od.Segment:
    """A point and one station `gap_m` from it: the point first, or last with `aft`. The point's
    right and left sides have strength 1, its top and bottom `top_bottom_strength`."""
    angle = math.radians(tip_angle_deg)
    tip_controls = "\n".join(
        f"[segment.station.controls.{'previous' if aft else 'next'}.{side}]\nangle_rad = {angle!r}\n"
        f"strength = {strength!r}\ncurvature = {tip_curvature!r}"
        for side, strength in (
            ("right", 1.0),
            ("top", top_bottom_strength),
        )
    )
    tip = f'[[segment.station]]\nname = "tip"\nx_m = {gap_m if aft else 0.0!r}\nsection = {{ type = "point" }}\n'
    tip += "points_along = 10\n" if aft else ""
    tip += tip_controls + "\n"
    body = (
        f'[[segment.station]]\nname = "body"\nx_m = {0.0 if aft else gap_m!r}\nsection = {{ {section} }}\n'
        + ("" if aft else "points_along = 10\n")
        + f"[segment.station.controls.{'next' if aft else 'previous'}.all_sides]\n"
        f"angle_rad = {math.radians(body_angle_deg)!r}\nstrength = 1.0\ncurvature = 0.0\n"
    )
    planes = (
        '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n'
        '[[segment.mirror_plane]]\nname = "z0"\nnormal = [0.0, 0.0, 1.0]\n'
    )
    stations = body + tip if aft else tip + body
    return od.only_segment(
        od.parse(
            f'format = 1\nname = "Tip"\n[[segment]]\nname = "Tip"\n\n[segment.tessellation]\npoints_round = 17\n{planes}{stations}',
            "tip.toml",
        )
    )


POINT_BODIES = {
    "pointed": _tip_body(30.0, 0.0, 0.1, 10.0),
    "blunt": _tip_body(90.0, -1.0, 0.05, 0.0),
    "elliptical": _tip_body(
        90.0,
        -1.0,
        0.05,
        0.0,
        'type = "rounded_rectangle", width_m = 0.1, height_m = 0.06, corner_radius_m = 0.01',
        0.6,
    ),
    "aft": _tip_body(-30.0, 0.0, 0.1, -10.0, aft=True),
    "circle": _tip_body(30.0, 0.0, 0.1, 10.0, 'type = "circle", diameter_m = 0.085'),
}


@pytest.mark.parametrize("name", list(POINT_BODIES))
def test_oml_loft_point_patches_are_the_defining_formula(name):
    """Every patch of a span from a point equals the span's definition (oml.md section 3.3 item 10),
    evaluated independently, within the degree limit (measured on the loft's own layout: 15 on a
    half side, 6 on a corner)."""
    body = POINT_BODIES[name]
    span = loft.layout(body, 0)
    patches = loft.span_patches(body, 0)
    assert patches
    for patch in patches:
        assert max(patch.degrees) <= loft.MAX_DEGREE
        lo, hi = patch.v_range
        for s in np.linspace(0, 1, 7):
            for f in np.linspace(0, 1, 7):
                want = loft.defining_point(span, patch.piece, s, lo + (hi - lo) * f)
                assert np.linalg.norm(loft.patch_point(patch, s, f) - want) < 1e-15


def _derivatives(patch: loft.Patch, s: float, f: float) -> tuple[np.ndarray, ...]:
    """The rational patch's first and second derivatives in s and f, exactly, by the quotient rule
    on its homogeneous Bernstein form."""
    hom = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], axis=2)

    def basis(n: int, t: float, order: int) -> np.ndarray:
        def b(i: int, m: int) -> float:
            return math.comb(m, i) * t**i * (1 - t) ** (m - i) if 0 <= i <= m else 0.0

        if order == 0:
            return np.array([b(i, n) for i in range(n + 1)])
        if order == 1:
            return np.array([n * (b(i - 1, n - 1) - b(i, n - 1)) for i in range(n + 1)])
        return np.array(
            [
                n * (n - 1) * (b(i - 2, n - 2) - 2 * b(i - 1, n - 2) + b(i, n - 2))
                for i in range(n + 1)
            ]
        )

    ns, nf = hom.shape[0] - 1, hom.shape[1] - 1
    h = {
        (a, c): np.einsum("i,j,ijk->k", basis(ns, s, a), basis(nf, f, c), hom)
        for a in range(3)
        for c in range(3)
        if a + c <= 2
    }
    w = {k: v[3] for k, v in h.items()}
    x = {k: v[:3] for k, v in h.items()}
    p = x[0, 0] / w[0, 0]
    ps = (x[1, 0] - w[1, 0] * p) / w[0, 0]
    pf = (x[0, 1] - w[0, 1] * p) / w[0, 0]
    pss = (x[2, 0] - 2 * w[1, 0] * ps - w[2, 0] * p) / w[0, 0]
    pff = (x[0, 2] - 2 * w[0, 1] * pf - w[0, 2] * p) / w[0, 0]
    psf = (x[1, 1] - w[1, 0] * pf - w[0, 1] * ps - w[1, 1] * p) / w[0, 0]
    return ps, pf, pss, psf, pff


def test_oml_loft_blunt_tip_one_curvature():
    """A blunt tip (angle 90 degrees) whose right and left sides have strength 1 and top and bottom
    0.6, curvature -1 all round, beside a 100 mm by 60 mm station 50 mm aft: close to the point the
    two principal curvatures are K / (S_y^2 l) and K / (S_z^2 l) at every v (oml.md section 3.3
    item 10), within 0.3 % at s = 1e-4 (measured 0.1 %)."""
    body = POINT_BODIES["elliptical"]
    scale = loft.length_scale_m(body, 0)
    want = sorted([-1.0 / (0.6**2 * scale), -1.0 / scale])
    for patch in loft.span_patches(body, 0):
        for f in (0.1, 0.5, 0.9):
            ps, pf, pss, psf, pff = _derivatives(patch, 1e-4, f)
            n = np.cross(ps, pf)
            n /= np.linalg.norm(n)
            first = np.array([[ps @ ps, ps @ pf], [ps @ pf, pf @ pf]])
            second = np.array([[pss @ n, psf @ n], [psf @ n, pff @ n]])
            got = sorted(np.linalg.eigvals(np.linalg.solve(first, second)).real)
            assert got == pytest.approx(want, rel=3e-3)


# ------------------------------------------------------- a circle whose sides' controls differ


def _differing_circle(second: str) -> od.Segment:
    """An 85 mm circle whose four sides' controls all differ, 50 mm ahead of `second`."""
    text = (
        'format = 1\nname = "Circle"\n'
        "limits = { min_corner_radius_m = 0.001, max_setback_m = 0.05 }\n"
        '[[segment]]\nname = "Circle"\n[segment.tessellation]\npoints_round = 17\n'
        '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n'
        '[[segment.station]]\nname = "circle"\nx_m = 0.0\n'
        'section = { type = "circle", diameter_m = 0.085 }\n'
        "[segment.station.controls.next.right]\nangle_rad = 0.2\nstrength = 1.25\ncurvature = -1.0\n"
        "[segment.station.controls.next.top]\nangle_rad = 0.5\nstrength = 0.8\ncurvature = 0.0\n"
        "[segment.station.controls.next.bottom]\nangle_rad = -0.1\nstrength = 1.5\ncurvature = 0.5\n"
        f'[[segment.station]]\nname = "second"\nx_m = 0.05\npoints_along = 10\nsection = {{ {second} }}\n'
        "[segment.station.controls.previous.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
    )
    return od.only_segment(od.parse(text, "circle.toml"))


@pytest.mark.parametrize(
    "second",
    [
        'type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01',
        'type = "rounded_rectangle", width_m = 0.03, height_m = 0.06, corner_radius_m = 0.01',
        'type = "spiral_rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01, '
        "transition_length_m = 0.01132",
    ],
    ids=["square", "30 x 60", "spiral"],
)
def test_oml_loft_differing_circle_spread_within_limit(second):
    """A circle whose sides' controls differ spreads them across each whole quarter in the
    quarter's own parameter (oml.md section 3.3 item 7): every patch equals the span's definition,
    which spreads them by the circle point's angle, and is within degree 24 (measured 24 beside a
    rounded rectangle's half side, as derived)."""
    body = _differing_circle(second)
    span = loft.layout(body, 0)
    for patch in loft.span_patches(body, 0):
        assert max(patch.degrees) <= 24
        lo, hi = patch.v_range
        for s in np.linspace(0, 1, 7):
            for f in np.linspace(0, 1, 7):
                want = loft.defining_point(span, patch.piece, s, lo + (hi - lo) * f)
                assert np.linalg.norm(loft.patch_point(patch, s, f) - want) < 1e-14


def test_oml_loft_patch_normal_is_exact():
    """`loft.patch_normal` is the unit cross product of the patch's exact first derivatives, at
    interior points of every patch of today's nose (IP-OML-31)."""
    nose = od.only_segment(od.read(oml_export.OML_DIR / "nose.toml"))
    for patch in loft.loft(nose):
        for s, f in ((0.3, 0.4), (0.7, 0.9)):
            ds, df = _derivatives(patch, s, f)[:2]
            expected = np.cross(ds, df)
            expected /= np.linalg.norm(expected)
            assert loft.patch_normal(patch, s, f) == pytest.approx(expected, abs=1e-12)


# ------------------------------------------------------------------------------- square corners


def square_corner_body(
    corner_radii_m: tuple[float, float],
    angle_rad: float,
    top_angle_rad: float | None = None,
    planes: str = "",
    closed: bool = False,
) -> od.Segment:
    """A 100 mm square to an 80 mm square 50 mm on (oml59_square_corner.csv), each with the given
    corner radius, every side at `angle_rad` toward the span but the top and bottom, which take
    `top_angle_rad` where it is given; `closed` closes both ends flat."""
    text = (
        'format = 1\nname = "Body"\n[[segment]]\nname = "Body"\n[segment.tessellation]\n'
        "points_round = 17\n" + planes
    )
    for i, (width, radius) in enumerate(zip((0.1, 0.08), corner_radii_m, strict=True)):
        along = "points_along = 10\n" if i else ""
        along += 'closure = { type = "flat" }\n' if closed else ""
        text += (
            f'\n[[segment.station]]\nname = "s{i}"\nx_m = {0.05 * i!r}\n{along}'
            f'[segment.station.section]\ntype = "rounded_rectangle"\nwidth_m = {width!r}\n'
            # The diagonal plane makes the height the width, and a file may not give it.
            + ("" if "diagonal" in planes else f"height_m = {width!r}\n")
            + f"corner_radius_m = {radius!r}\n"
            "[segment.station.controls.both.all_sides]\n"
            f"angle_rad = {angle_rad!r}\nstrength = 1.0\ncurvature = 0.0\n"
        )
        if top_angle_rad is not None:
            for side in ("top", "bottom"):
                text += f"[segment.station.controls.both.{side}]\nangle_rad = {top_angle_rad!r}\n"
    return od.only_segment(od.parse(text, "body.toml"))


#: The straight taper from the 100 mm square to the 80 mm one 50 mm on: atan(0.2).
STRAIGHT_TAPER_RAD = -math.atan(0.2)


def _side_patches(patches: list[loft.Patch], axis: int) -> list[loft.Patch]:
    """The patches of the side facing +y (axis 1) or +z (axis 2): their middles lie farther out
    along it than across."""
    out = []
    for p in patches:
        mid = loft.patch_point(p, 0.5, 0.5)
        if mid[axis] > abs(mid[3 - axis]) + 1e-6:
            out.append(p)
    return out


def square_corner_checks(body: od.Segment) -> dict:
    """What the square-corner tests measure on the span's exact patches: their largest distance
    from the definition, the largest gap between neighboring patches, and each side's largest
    spread across it, at one point along the body, along its normal (zero on a flat wrap)."""
    span = loft.layout(body, 0)
    patches = loft.span_patches(body, 0)
    grid = np.linspace(0.0, 1.0, 9)
    worst = 0.0
    for p in patches:
        lo, hi = p.v_range
        for s in grid:
            for f in grid:
                want = loft.defining_point(span, p.piece, s, lo + (hi - lo) * f)
                worst = max(worst, float(np.linalg.norm(loft.patch_point(p, s, f) - want)))
    gap = max(
        float(np.linalg.norm(loft.patch_point(p, s, 1.0) - loft.patch_point(q, s, 0.0)))
        for p, q in zip(patches, patches[1:] + patches[:1], strict=True)
        for s in grid
    )
    spread = 0.0
    for axis in (1, 2):
        for p in _side_patches(patches, axis):
            for s in grid:
                values = [loft.patch_point(p, s, f)[axis] for f in grid]
                spread = max(spread, max(values) - min(values))
    return {"patches": patches, "span": span, "definition": worst, "gap": gap, "spread": spread}


def test_oml_loft_square_corner_patches_exact_and_closed():
    """Between two squares with square corners each corner piece has no area and is dropped, the
    sides meet at the corners, the patches are the definition to rounding, and every side is its
    own flat wrap (oml.md section 3.3; oml_loft.md section 4.5)."""
    for angle in (math.radians(-5.0), STRAIGHT_TAPER_RAD):
        got = square_corner_checks(square_corner_body((0.0, 0.0), angle))
        assert len(got["patches"]) == 8
        assert got["definition"] < 1e-15 and got["gap"] < 1e-15
        assert got["spread"] < 1e-9


def _to_polyline(points: np.ndarray, q: np.ndarray) -> float:
    """The distance from `q` to the polyline through `points`, onto its nearest segments."""
    k = int(np.argmin(np.linalg.norm(points - q, axis=1)))
    best = math.inf
    for j in (k - 1, k):
        if 0 <= j < len(points) - 1:
            u = points[j + 1] - points[j]
            t = min(1.0, max(0.0, float((q - points[j]) @ u / (u @ u))))
            best = min(best, float(np.linalg.norm(points[j] + t * u - q)))
    return best


def test_oml_loft_square_corner_equal_speeds():
    """The square span with the top and bottom at -2 degrees and the sides at -5: each station's
    sides take the mean speed along the body, the top and bottom by strength 0.9984 and the sides
    1.0016, each change reported naming the station and the side; each side moves less than
    0.003 mm from the surface its strength as set gives it (oml59_sharp_point_cases.csv)."""
    body = square_corner_body((0.0, 0.0), math.radians(-5.0), math.radians(-2.0))
    got = square_corner_checks(body)
    span = got["span"]
    for ss in (span.a, span.b):
        strengths = [c.strength for c in ss.sides]
        assert strengths == pytest.approx([1.0016, 0.9984, 1.0016, 0.9984], abs=5e-5)
    assert len(span.notes) == 8
    assert all("'s0'" in n or "'s1'" in n for n in span.notes)
    assert {n.split(" the ")[1].split(" side")[0] for n in span.notes} == {
        "right",
        "bottom",
        "left",
        "top",
    }
    assert got["definition"] < 1e-15 and got["gap"] < 1e-15
    # Each side against its profile with its strength as set: the quintic Hermite of its station
    # positions and derivatives, the same for every point across a flat wrap.
    scale = loft.length_scale_m(body, 0)
    for axis, angle in ((1, math.radians(-5.0)), (2, math.radians(-2.0))):
        d = scale * np.array([math.cos(angle), math.sin(angle)])
        s = np.linspace(0.0, 1.0, 2001)
        h0, h1 = 1 - 10 * s**3 + 15 * s**4 - 6 * s**5, s - 6 * s**3 + 8 * s**4 - 3 * s**5
        h4, h5 = -4 * s**3 + 7 * s**4 - 3 * s**5, 10 * s**3 - 15 * s**4 + 6 * s**5
        start, end = np.array([0.0, 0.05]), np.array([0.05, 0.04])
        profile = np.outer(h0, start) + np.outer(h1, d) + np.outer(h4, d) + np.outer(h5, end)
        for p in _side_patches(got["patches"], axis):
            for sf in np.linspace(0.0, 1.0, 11):
                for f in np.linspace(0.0, 1.0, 5):
                    q = loft.patch_point(p, sf, f)
                    assert _to_polyline(profile, np.array([q[0], q[axis]])) < 3e-6


def test_oml_loft_square_corner_on_mirror_plane_refused():
    """A square station with square corners under the diagonal plane, which crosses its corners
    and cannot meet them square, is refused, naming the station and the plane (section 3.4 item
    3)."""
    diagonal = (
        '[[segment.mirror_plane]]\nname = "diagonal"\n'
        f"normal = [0.0, {math.sqrt(0.5)!r}, {-math.sqrt(0.5)!r}]\n"
    )
    body = square_corner_body((0.0, 0.01), -0.1, planes=diagonal)
    with pytest.raises(loft.LoftRefused, match="station 's0'.*mirror plane 'diagonal'"):
        loft.layout(body, 0)


def test_oml_loft_square_corner_differing_second_derivatives_refused():
    """Square corners whose sides have a curvature and leave at different angles have second
    derivatives whose parts along the body differ, which no one second derivative gives both
    sides: refused, naming the station and the two sides, while OQ-DES-OML71 is open."""
    body = square_corner_body((0.0, 0.0), math.radians(-5.0), math.radians(-2.0))
    curved = replace(
        body,
        stations=tuple(
            replace(
                st,
                controls={
                    d: {side: replace(c, curvature=0.5) for side, c in sides.items()}
                    for d, sides in st.controls.items()
                },
            )
            for st in body.stations
        ),
    )
    with pytest.raises(loft.LoftRefused, match=r"station 's0'.*sides.*OQ-DES-OML71"):
        loft.layout(curved, 0)


# --------------------------------------------------------------------------- blank controls

BLANK_SIDES = dict.fromkeys(od.Side, od.UNSET)
BLANK = {d: BLANK_SIDES for d in od.Direction}


def _both(sides: dict[od.Side, od.SideControls]) -> dict:
    """Controls the same toward both neighbors, the sides not named left blank."""
    return {d: {**BLANK_SIDES, **sides} for d in od.Direction}


def blanked(st: od.Station) -> od.Station:
    return replace(st, controls=BLANK)


def _rectangle(width_m: float, height_m: float, radius_m: float) -> od.RoundedRectangle:
    like = TAIL.stations[0].section
    assert isinstance(like, od.RoundedRectangle)
    corners = dict.fromkeys(od.Corner, radius_m)
    return replace(like, width_m=width_m, height_m=height_m, corner_radius_m=corners)


def _between(name: str, part: float, z_m: float, section, continuity: int = 2, controls=None):
    """A station the given part of the way along today's tail, blank unless controls are given."""
    a, b = TAIL.stations
    x = a.x_m + part * (b.x_m - a.x_m)
    return od.Station(name, x, 0.0, z_m, continuity, section, controls or BLANK, od.OPEN, 10)


def _square_taper(angle_rad: float) -> od.Segment:
    """A 100 mm square to an 80 mm one 50 mm on, with square corners, the top and bottom of both
    set at an angle and their sides blank (IP-OML-64)."""
    a, b = TAIL.stations
    whole = od.SideControls(angle_rad, 1.0, 0.0, 0.0)
    controls = _both(dict.fromkeys((od.Side.TOP, od.Side.BOTTOM), whole))
    first = replace(a, section=_rectangle(0.1, 0.1, 0.0), controls=controls)
    last = replace(b, section=_rectangle(0.08, 0.08, 0.0), controls=controls)
    return replace(TAIL, stations=(first, replace(last, x_m=a.x_m + 0.05, z_m=a.z_m)))


def blank_bodies() -> dict[str, od.Segment]:
    """Today's nose and tail with stations blanked or blank ones added: each kind of blank station,
    alone and beside set ones, a circle and a point in a run, and square corners (IP-OML-34)."""
    a, b = TAIL.stations
    m1 = _between("m1", 0.3, 0.002, _rectangle(0.088, 0.092, 0.010))
    m2 = _between("m2", 0.65, 0.013, _rectangle(0.052, 0.074, 0.010))
    direction = od.SideControls(math.radians(-25), 1.0, 0.0, None)
    curvature = od.SideControls(None, None, None, 0.3)
    whole = od.SideControls(math.radians(-10), 1.0, 0.0, 0.0)
    n0, n1, n2, n3 = NOSE.stations
    tip = replace(blanked(n0), name="tip", x_m=n0.x_m - 0.03, section=od.Point(), closure=od.OPEN)

    def tail(*stations: od.Station) -> od.Segment:
        return replace(TAIL, stations=stations)

    def nose(*stations: od.Station) -> od.Segment:
        return replace(NOSE, stations=stations)

    def square(st: od.Station, width_m: float, height_m: float) -> od.Station:
        return replace(st, section=_rectangle(width_m, height_m, 0.0))

    sides = {s: whole for s in (od.Side.LEFT, od.Side.RIGHT)}
    return {
        "two blank added": tail(a, m1, m2, b),
        "every control blank": tail(blanked(a), m1, m2, blanked(b)),
        "one side's direction set": tail(
            a, replace(m1, controls=_both({od.Side.BOTTOM: direction})), m2, b
        ),
        "left and right set": tail(a, m1, replace(m2, controls=_both(sides)), b),
        "direction set, curvature blank": tail(
            a, replace(m1, controls=_both(dict.fromkeys(od.Side, direction))), m2, b
        ),
        "curvature set, direction blank": tail(
            a, replace(m1, controls=_both(dict.fromkeys(od.Side, curvature))), m2, b
        ),
        "C1": tail(a, replace(m1, continuity=1), replace(m2, continuity=1), b),
        "C0": tail(a, replace(m1, continuity=0), replace(m2, continuity=0), b),
        "a circle among rectangles": tail(
            blanked(a), replace(m1, section=od.Circle(0.07)), m2, blanked(b)
        ),
        "nose, its circle blank": nose(n0, blanked(n1), n2, n3),
        "nose, its first square blank": nose(n0, n1, blanked(n2), n3),
        "nose, every control blank": nose(*(blanked(st) for st in NOSE.stations)),
        "a blank point, then blank stations": nose(tip, blanked(n1), blanked(n2), blanked(n3)),
        "square corners, one rounded end": tail(
            square(a, 0.1, 0.1), square(m1, 0.09, 0.09), square(m2, 0.06, 0.07), blanked(b)
        ),
        "a square corner among rounded": tail(blanked(a), square(m1, 0.09, 0.09), m2, blanked(b)),
        "square corners, top and bottom set": _square_taper(math.radians(-5.0)),
    }


BLANK_BODIES = blank_bodies()


@pytest.mark.parametrize("name", BLANK_BODIES)
def test_oml_loft_blank_side_keeps_its_direction(name):
    """No section runs backward along itself. A side that is shorter between its stations than at
    them, beside a square corner among rounded ones, did by 0.13 mm."""
    for patch in loft.loft(BLANK_BODIES[name]):
        for s in np.linspace(0.0, 1.0, 33):
            at = np.array([loft.patch_point(patch, s, f) for f in np.linspace(0.0, 1.0, 33)])
            step = np.diff(at, axis=0)
            moving = step[np.linalg.norm(step, axis=1) > 1e-9]
            assert np.all((moving[1:] * moving[:-1]).sum(1) > 0.0)


def _at_definition_mm(body: od.Segment) -> float:
    """The farthest a patch lies from its defining equations, evaluated point by point."""
    worst = 0.0
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        for patch in loft.span_patches(body, i):
            lo, hi = patch.v_range
            for s in (0.0, 0.3, 0.8, 1.0):
                for f in (0.0, 0.25, 0.6, 1.0):
                    want = loft.defining_point(span, patch.piece, s, lo + (hi - lo) * f)
                    worst = max(worst, float(np.linalg.norm(loft.patch_point(patch, s, f) - want)))
    return 1e3 * worst


@pytest.mark.parametrize("name", BLANK_BODIES)
def test_oml_loft_blank_controls_exact(name):
    """With controls left blank every patch is still exact: it lies on the surface its run's solve
    defines, each station's sections and set derivatives evaluated directly and summed by the
    solve's weights at each point (oml.md section 3.3, "How blank controls are found")."""
    assert _at_definition_mm(BLANK_BODIES[name]) < 1e-11


@pytest.mark.parametrize("body", [NOSE, TAIL], ids=["nose", "tail"])
def test_oml_loft_set_controls_need_no_solve(body):
    """Today's nose and tail set every control, so no span is solved, each is laid out by itself and
    nothing is free."""
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        assert span.a.solved is None and span.b.solved is None
        assert loft.layout_run(loft.line_settings(body), i) == (i, i + 1)
    assert loft.freedom_report(body) == []


def _joint_angle_deg(body: od.Segment) -> float:
    """The largest angle between the normals of two patches along a joint between the stations."""
    worst = 0.0
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        count = len(span.a.pieces)
        patches = [
            loft.Patch(i, k, (0.0, 1.0), *loft.span_patch(span.a, span.b, k)) for k in range(count)
        ]
        for k in range(count):
            for s in (0.1, 0.4, 0.7, 0.95):
                one = loft.patch_normal(patches[k], s, 1.0)
                other = loft.patch_normal(patches[(k + 1) % count], s, 0.0)
                cosine = min(1.0, abs(float(one @ other)))
                worst = max(worst, math.degrees(math.acos(cosine)))
    return worst


@pytest.mark.parametrize(
    "name",
    [
        "two blank added",
        "a circle among rectangles",
        "nose, its circle blank",
        "left and right set",
    ],
)
def test_oml_loft_blank_run_no_edge_at_joints(name):
    """A run shares one layout, so a blank station's solved direction turns no joint: the surface
    has no edge along the body, with a circle in the run or without (section 3.3)."""
    assert _joint_angle_deg(BLANK_BODIES[name]) < NO_EDGE_DEG


#: oml42_run_symmetry.csv: how far today's nose is out of round between its two circles.
OUT_OF_ROUND_MM = {"nose, its circle blank": 0.1567, "nose, every control blank": 0.4692}


@pytest.mark.parametrize("name", OUT_OF_ROUND_MM)
def test_oml_loft_blank_run_keeps_run_symmetry(name):
    """A span keeps the symmetries its whole run shares and no constraint is added for others
    (section 3.4 item 7): today's nose, its first circle blank, is the same turned a quarter or
    mirrored in y = z, though built here with no mirror plane; but the span between its two circles
    is not round, the square further along shaping it, by the distance measured."""
    body = replace(BLANK_BODIES[name], mirror_planes=())
    out_of_round = 0.0
    for i in range(len(body.stations) - 1):
        span = loft.layout(body, i)
        count = len(span.a.pieces)
        quarter = count // 4
        for s in (0.2, 0.5, 0.8):
            for k in range(quarter):
                for f in (0.0, 0.3, 0.8):
                    p = loft.defining_point(span, k, s, f)
                    turned = loft.defining_point(span, k + quarter, s, f)
                    assert np.linalg.norm(turned - [p[0], p[2], -p[1]]) < 1e-13
                    mirrored = loft.defining_point(span, quarter - 1 - k, s, 1.0 - f)
                    assert np.linalg.norm(mirrored - [p[0], -p[2], -p[1]]) < 1e-13
    span = loft.layout(body, 0)
    middle = [loft.defining_point(span, 0, s, 0.0) for s in np.linspace(0.0, 1.0, 2001)]
    x = np.array([p[0] for p in middle])
    radius = np.array([math.hypot(p[1], p[2]) for p in middle])
    for s in np.linspace(0.02, 0.98, 49):
        for k in range(3):
            for f in (0.0, 0.5, 1.0):
                p = loft.defining_point(span, k, s, f)
                off = abs(math.hypot(p[1], p[2]) - float(np.interp(p[0], x, radius)))
                out_of_round = max(out_of_round, 1e3 * off)
    assert out_of_round == pytest.approx(OUT_OF_ROUND_MM[name], rel=0.05)


#: oml31_blank_controls.csv: the loft's line against OpenVSP 3.50.5's where nothing is left to
#: choose, 2e-8 mm on five circles; the bound is that, rounded up.
OPENVSP_MM = 1e-6


@pytest.mark.parametrize("setting", ["every control set", "every station C0"])
def test_oml_loft_circles_agree_with_openvsp_where_nothing_is_free(setting):
    """Five circles 20 mm apart, with every control set or every station C0 and blank, loft to
    OpenVSP's surface along the sides' middles, where its circle is exact (section 3.3)."""
    vsp, _ = oml_export.import_vsp()
    whole = od.SideControls(0.2, 1.1, 0.0, 0.3)
    controls = _both(dict.fromkeys(od.Side, whole)) if setting == "every control set" else BLANK
    inner = 2 if setting == "every control set" else 0
    stations = tuple(
        od.Station(
            f"c{i}",
            0.02 * i,
            0.0,
            0.0,
            inner if 0 < i < 4 else 0,
            od.Circle(d),
            controls,
            od.OPEN,
            10 if i else None,
        )
        for i, d in enumerate((0.060, 0.080, 0.085, 0.070, 0.072))
    )
    body = replace(NOSE, name="Circles", stations=stations, mirror_planes=())
    vsp.ClearVSPModel()
    try:
        geom = vsp_io.build(vsp, body)
        for i in range(4):
            span = loft.layout(body, i)
            for s in (0.15, 0.5, 0.85):
                for side in range(4):
                    p = loft.defining_point(span, 3 * side, s, 0.0)
                    found = vsp.ProjPnt01I(geom, vsp.vec3d(*map(float, p)))[0]
                    assert 1e3 * float(found) < OPENVSP_MM
    finally:
        vsp.ClearVSPModel()


def test_oml_loft_freedom_report_names_run_and_side():
    """The report gives, per run and side, the free parameters, the spans they touch and each free
    span's distance from the least-degree curve (oml.md section 3.3, OQ-DES-OML57)."""
    report = loft.freedom_report(BLANK_BODIES["left and right set"])
    by_side: dict[od.Side, list[loft.Freedom]] = {}
    for found in report:
        by_side.setdefault(found.side, []).append(found)
    # Right and left: the second added station sets both, so the run ends there. Top and bottom:
    # the run goes on to the end, two blank C2 stations in it.
    (right,) = by_side[od.Side.RIGHT]
    assert right.stations == ("station_1", "m2")
    assert (right.free_parameters, right.touching) == (2, (2, 2))
    (top,) = by_side[od.Side.TOP]
    assert top.stations == ("station_1", "station_2")
    assert (top.free_parameters, top.touching) == (4, (2, 4, 2))
    for found in report:
        assert all(0.0 < d < 5e-3 for d in found.departure_m)
        assert found.side.value in str(found) and "mm" in str(found)


def test_oml_loft_blank_run_above_degree_limit_refused():
    """A run whose patches would need more than FreeCAD's degree, four spiral corners of different
    proportions, is refused naming the span (section 3.3)."""

    def spiral(radius_m: float, transition_m: float) -> od.SpiralRoundedRectangle:
        corners = list(od.Corner)
        return od.SpiralRoundedRectangle(
            0.1, 0.1, dict.fromkeys(corners, radius_m), dict.fromkeys(corners, transition_m)
        )

    shapes = [(0.010, 0.0113), (0.012, 0.0110), (0.014, 0.0150), (0.011, 0.0090)]
    stations = tuple(
        replace(
            _between(f"s{i}", i / 3, 0.0, spiral(*shape), 2 if 0 < i < 3 else 0),
            points_along=10 if i else None,
        )
        for i, shape in enumerate(shapes)
    )
    with pytest.raises(loft.LoftRefused, match=r"span 's0' to 's1'.*degree.*above FreeCAD's 25"):
        loft.loft(replace(TAIL, stations=stations))


def test_oml_loft_blank_span_running_backward_refused():
    """A blank station behind one that sets far too great a strength is overrun, the surface turning
    back along the body: refused naming the span (OQ-DES-OML32)."""
    a, b = TAIL.stations
    far = od.SideControls(0.0, 12.0, 0.0, 0.0)
    middle = _between("middle", 0.4, 0.0, _rectangle(0.08, 0.08, 0.01))
    body = replace(
        TAIL,
        stations=(replace(a, controls=_both(dict.fromkeys(od.Side, far))), middle, blanked(b)),
    )
    with pytest.raises(loft.LoftRefused, match="span 'station_1' to 'middle'.*runs backward"):
        loft.loft(body)


def _crossings(ring: np.ndarray) -> int:
    """How many times a closed polyline (n x 2) crosses itself."""
    step = np.roll(ring, -1, axis=0) - ring
    n, count = len(ring), 0
    for i in range(n):
        for j in range(i + 2, n if i else n - 1):
            across = step[i, 0] * step[j, 1] - step[i, 1] * step[j, 0]
            if abs(across) < 1e-18:
                continue
            gap = ring[j] - ring[i]
            t = (gap[0] * step[j, 1] - gap[1] * step[j, 0]) / across
            u = (gap[0] * step[i, 1] - gap[1] * step[i, 0]) / across
            count += 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6
    return count


def _worst_section(body: od.Segment) -> tuple[float, int]:
    """The largest gap between neighboring patches' edges, in m, and the most self-crossings of any
    section sampled, over the whole body (which needs no mirror planes)."""
    gap, crossings = 0.0, 0
    for i in range(len(body.stations) - 1):
        patches = sorted(loft.span_patches(body, i), key=lambda p: (p.piece, p.v_range))
        for s in np.linspace(0.0, 1.0, 9):
            ring = []
            for p, after in zip(patches, patches[1:] + patches[:1], strict=True):
                end, start = loft.patch_point(p, s, 1.0), loft.patch_point(after, s, 0.0)
                gap = max(gap, float(np.linalg.norm(end - start)))
                ring += [
                    loft.patch_point(p, s, f)[1:] for f in np.linspace(0, 1, 8, endpoint=False)
                ]
            points = np.array(ring)
            kept = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1) > 1e-9
            crossings = max(crossings, _crossings(points[kept]))
    return gap, crossings


def test_oml_loft_square_corner_beside_blank_side_closes():
    """A square corner between a set side and a blank one takes the direction that lies in both: the
    sides meet at it all along the span, no section crosses itself, and the blank side's direction is
    scaled to the mean speed along the body, reported naming the station and the side (IP-OML-64)."""
    body = replace(_square_taper(math.radians(-5.0)), mirror_planes=())
    gap, crossings = _worst_section(body)
    assert gap < 1e-15 and crossings == 0
    span = loft.layout(body, 0)
    for ss in (span.a, span.b):
        assert len(ss.sharp) == 4
        assert any(f"{ss.station.name!r} the right side's direction" in n for n in span.notes)


@pytest.mark.parametrize("radii_m", [(0.02, 0.0, 0.0), (0.02, 0.0, 0.01)])
def test_oml_loft_square_corner_in_blank_run_no_fold(radii_m):
    """A square corner whose run has rounded ones too: each side's solve gives the corner its own
    direction along the body, since the rounded corners' ends lie apart, and left so the two sides
    cross beyond it. The one shared direction keeps every section from crossing itself."""
    a, _ = TAIL.stations
    stations = tuple(
        replace(blanked(a), name=f"s{k}", x_m=0.05 * k, section=_rectangle(0.1, 0.1, r))
        for k, r in enumerate(radii_m)
    )
    stations = (stations[0], replace(stations[1], continuity=2), stations[2])
    gap, crossings = _worst_section(replace(TAIL, stations=stations, mirror_planes=()))
    assert gap < 1e-15 and crossings == 0


def test_oml_loft_square_corner_found_second_derivatives_differ_refused():
    """A middle station with its top and bottom set and its sides blank, all three square: the two
    sides' found second derivatives along the body differ, which no decided rule joins: refused
    naming the station and the sides (OQ-DES-OML71)."""
    a, _ = TAIL.stations
    taper = _square_taper(math.radians(-5.0))
    first, last = (
        replace(blanked(a), name=f"s{k}", x_m=x, section=_rectangle(w, w, 0.0))
        for k, x, w in ((0, 0.0, 0.1), (2, 0.11, 0.08))
    )
    middle = replace(taper.stations[0], name="s1", x_m=0.05, section=_rectangle(0.09, 0.09, 0.0))
    body = replace(TAIL, stations=(first, replace(middle, continuity=2), last))
    with pytest.raises(loft.LoftRefused, match="station 's0''s right and bottom.*OQ-DES-OML71"):
        loft.loft(body)


def test_oml_loft_square_taper_blank_is_a_frustum():
    """A 100 mm square to an 80 mm one, both with square corners and every control blank, is the
    straight taper between them: four flat patches of degree 1 around the body."""
    a, b = TAIL.stations
    body = replace(
        TAIL,
        stations=(
            replace(blanked(a), section=_rectangle(0.1, 0.1, 0.0)),
            replace(blanked(b), z_m=a.z_m, section=_rectangle(0.08, 0.08, 0.0)),
        ),
    )
    patches = loft.loft(body)
    assert all(p.degrees[1] == 1 for p in patches)
    for p in patches:
        for s in (0.25, 0.5, 0.75):
            for f in (0.0, 0.4, 1.0):
                x, y, z = loft.patch_point(p, s, f) - [a.x_m, 0.0, a.z_m]
                half = 0.05 - 0.01 * x / (b.x_m - a.x_m)
                assert max(abs(y), abs(z)) == pytest.approx(half, abs=1e-15)
