"""A station between two spans under OQ-DES-OML2's alternative 5, built in FreeCAD.

Alternative 5 reparameterizes each station's pieces by a cubic chosen from both stations of a span,
so a station shared by two spans is parameterized differently in each: its two faces meet along
the same curve at different v. The OQ derives that this does not change the continuity across the
station, because the loft's controls act on the curve's points (its point and normal there), not on
v. This builds such a body in FreeCAD and measures it at matching points.

The body is today's nose span, from its 85 mm circle to its 100 mm square, continued to a 100 x 80
mm keystone 0.3, under four settings of the square's controls: none, an angle, a curvature, and
both. With either nonzero, its derivatives across the station depend on where on the curve they are
taken, so matching them at equal v rather than at equal points would show. Each span is the quintic span (oml.md section 2.4, step 7) with the true-normal
field, built as one exact rational Bezier patch per piece: quintic along the body, and round it the
product of the two stations' rational forms, degree 12 between arcs, 9 between an arc and a line, 6
between lines.

Measured across the square, at each point of its curve, from the two faces: the gap between them,
and the differences of their first and second derivatives across the station and of their normals.
The square's parameter on the second face is found from its parameter on the first by inverting
the second's reparameterization (bisection; both are monotone), so the comparison is at one point,
not at one v. The same faces compared at equal v show how far apart the two parameterizations are.
Then the faces are sewn into one shell and its free edges counted: only the two ends should be.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace

import numpy as np
import vsp_loft_replica as rp
from oml import sections as sec
from oml_station_study import circle_joints as cj
from oml_station_study import measure_joining as mj

Vec = np.ndarray

#: The keystone the body continues to, its x, and its half-height.
KEYSTONE = 0.3
KEYSTONE_X_M = 0.1
KEYSTONE_HEIGHT_M = 0.08
#: The square's controls (angle, curvature) measured: none, each alone, and both. Nonzero, its
#: derivatives across the station vary round it.
SQUARE_CONTROLS = ((0.0, 0.0), (math.radians(10.0), 0.0), (0.0, 0.5), (math.radians(10.0), 0.5))
#: The keystone's strength.
KEYSTONE_STRENGTH = 1.0
#: Fractions of the span at which seams inside it are compared, inside the open span.
SEAM_S = np.linspace(0.05, 0.95, 19)
#: Piece fractions on the first face at which the station is compared.
STATION_SAMPLES = np.linspace(0.0, 1.0, 21)
#: Bisection steps inverting a reparameterization: past the double's resolution on [0, 1].
BISECTION_STEPS = 80
#: Fractions of the span at which each patch is checked against `measure_joining.span_point`.
CHECK_S = (0.0, 0.3, 0.7, 1.0)
CHECK_F = (0.0, 0.25, 0.6, 1.0)
#: FreeCAD's model unit is the millimeter; the shell is built and sewn in it.
M_TO_MM = 1000.0
#: Sewing tolerance: OCCT's Precision::Confusion (1e-7 in FreeCAD's model unit, the mm), the
#: smallest gap it tells apart.
SEW_TOLERANCE_M = 1e-10


def stations(
    square_angle_rad: float, square_curvature: float
) -> tuple[mj.Station, mj.Station, mj.Station]:
    """The circle, the square and the keystone, unmatched. The circle's arcs are in the square's
    proportions (alternative 5's rule); the circle keeps today's nose controls."""
    nose_a, nose_b = mj.cases()["nose circle to square"]
    a = replace(
        nose_a,
        section=cj.circle_with_arc_sides(
            cj.CIRCLE_DIAMETER_M, cj.proportional_side_turns(nose_b.section)
        ),
    )
    b = replace(nose_b, angle_rad=square_angle_rad, curvature=square_curvature)
    c = mj.Station(
        KEYSTONE_X_M,
        sec.rounded_rectangle(
            mj._rr(
                cj.RECTANGLE_M["width_m"], KEYSTONE_HEIGHT_M, cj.RECTANGLE_M["radius_m"], KEYSTONE
            ),
            "keystone",
        ),
        0.0,
        KEYSTONE_STRENGTH,
        0.0,
        cj.RECTANGLE_M["width_m"] / 2,
        KEYSTONE_HEIGHT_M / 2,
    )
    return a, b, c


def scales(a: mj.Station, b: mj.Station, c: mj.Station) -> tuple[float, float, float]:
    """Each station's loft scale from its neighbors; the square's from both, so it is one value
    on both sides of it."""
    ext = [
        rp.StationExtent(np.array([st.x_m, 0.0, 0.0]), st.half_width_m, st.half_height_m)
        for st in (a, b, c)
    ]
    return (
        rp.loft_scale_m(ext[0], [ext[1]]),
        rp.loft_scale_m(ext[1], [ext[0], ext[2]]),
        rp.loft_scale_m(ext[2], [ext[1]]),
    )


def _homogeneous_terms(st: mj.Station, piece: int, scale: float) -> tuple[Vec, Vec, Vec, Vec]:
    """The station's position, first and second derivative across it, in 3D, as numerators over
    the piece's weights, and those weights: each a rational Bezier in v sharing one denominator.
    The normal of an arc is (P - center) / R, rational with P's own weights; a line's is constant."""
    poles, w = mj.station_piece_nurbs(st, piece)
    seg = st.section.segments[piece]
    num_p = poles * w[:, None]
    if isinstance(seg, sec.Arc):
        num_n = (num_p - np.outer(w, seg.center)) / seg.radius_m
    else:
        num_n = np.outer(w, seg.normal(0.0))
    axis = np.outer(w, mj.AXIS)
    n3 = np.hstack([np.zeros((len(w), 1)), num_n])
    c = np.hstack([(st.x_m * w)[:, None], num_p])
    ca, sa = math.cos(st.angle_rad), math.sin(st.angle_rad)
    d = st.strength * scale * (ca * axis + sa * n3)
    e = st.curvature * scale * (ca * n3 - sa * axis)
    return c, d, e, w


def span_patch(
    a: mj.Station, b: mj.Station, piece: int, scale_a: float, scale_b: float
) -> tuple[np.ndarray, np.ndarray]:
    """One piece of the quintic span from a to b, exactly: poles (5 + 1) x (m + 1) x 3, first
    index along the body, and weights of the same shape without the last axis, where m is the sum
    of the two stations' degrees round the body. The quintic's Bezier poles in s are C_a,
    C_a + D_a / 5, C_a + 2 D_a / 5 + E_a / 20, and their mirror at b; over the common denominator
    w_a w_b each is a polynomial in v."""
    ca, da, ea, wa = _homogeneous_terms(a, piece, scale_a)
    cb, db, eb, wb = _homogeneous_terms(b, piece, scale_b)
    ca, da, ea = (mj._bernstein_product(x, wb) for x in (ca, da, ea))
    cb, db, eb = (mj._bernstein_product(x, wa) for x in (cb, db, eb))
    den = mj._bernstein_product(wa, wb)
    rows = [
        ca,
        ca + da / 5,
        ca + 2 * da / 5 + ea / 20,
        cb - 2 * db / 5 + eb / 20,
        cb - db / 5,
        cb,
    ]
    poles = np.array([r / den[:, None] for r in rows])
    weights = np.tile(den, (6, 1))
    return poles, weights


def inverse_fraction(st: mj.Station, piece: int, g: float) -> float:
    """The piece fraction at which the matched station lands at fraction-by-form `g`: its
    reparameterization inverted by bisection, which is monotone by construction."""
    lo, hi = 0.0, 1.0
    for _ in range(BISECTION_STEPS):
        mid = (lo + hi) / 2
        if mj._local(st, piece, mid, mj.Spread.MATCHED) < g:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@dataclass(frozen=True, slots=True)
class StationJoin:
    """How the two faces meet along the square's curve, worst over every piece and sample."""

    #: At one point: the gap between the faces, and the differences of their derivatives across
    #: the station, each relative to the first derivative's length (the second derivative is zero
    #: where the square's curvature is, so it cannot be its own reference).
    gap_m: float
    first_derivative_rel: float
    second_derivative_rel: float
    normal_turn_rad: float
    #: The same faces compared at equal v: how far the two parameterizations put one v apart.
    equal_v_gap_m: float
    equal_v_normal_turn_rad: float


def compare_station(left, right, b_left, b_right) -> StationJoin:  # noqa: ANN001
    """The faces of the first span (ending at s = 1) and the second (starting at s = 0) along the
    shared station. `left` and `right` are FreeCAD surfaces per piece; `b_left` and `b_right` the
    station as each span matched it."""
    worst = dict.fromkeys(StationJoin.__slots__, 0.0)
    for k, (p, q) in enumerate(zip(left, right, strict=True)):
        for f in map(float, STATION_SAMPLES):
            g = mj._local(b_left, k, f, mj.Spread.MATCHED)
            f_r = inverse_fraction(b_right, k, g)
            at_point = _derivatives(p, f, 1.0), _derivatives(q, f_r, 0.0)
            at_v = at_point[0], _derivatives(q, f, 0.0)
            (pl, sl, ssl, nl), (pr, sr, ssr, nr) = at_point
            worst["gap_m"] = max(worst["gap_m"], float(np.linalg.norm(pl - pr)))
            worst["first_derivative_rel"] = max(
                worst["first_derivative_rel"], float(np.linalg.norm(sl - sr) / np.linalg.norm(sl))
            )
            worst["second_derivative_rel"] = max(
                worst["second_derivative_rel"],
                float(np.linalg.norm(ssl - ssr) / np.linalg.norm(sl)),
            )
            worst["normal_turn_rad"] = max(worst["normal_turn_rad"], _turn(nl, nr))
            worst["equal_v_gap_m"] = max(
                worst["equal_v_gap_m"], float(np.linalg.norm(at_v[0][0] - at_v[1][0]))
            )
            worst["equal_v_normal_turn_rad"] = max(
                worst["equal_v_normal_turn_rad"], _turn(at_v[0][3], at_v[1][3])
            )
    return StationJoin(**worst)


def _derivatives(surface, u: float, v: float) -> tuple[Vec, Vec, Vec, Vec]:  # noqa: ANN001
    """Point, first and second derivative across the station (in s), and the normal as the cross
    product of FreeCAD's own first derivatives."""
    p = surface.value(u, v)
    point = np.array([p.x, p.y, p.z])
    du = np.array(surface.getDN(u, v, 1, 0))
    dv = np.array(surface.getDN(u, v, 0, 1))
    dvv = np.array(surface.getDN(u, v, 0, 2))
    return point, dv, dvv, np.cross(du, dv)


def _turn(n1: Vec, n2: Vec) -> float:
    return math.atan2(float(np.linalg.norm(np.cross(n1, n2))), float(n1 @ n2))


def build_patch(Part, App, poles: np.ndarray, weights: np.ndarray, factor: float = 1.0):  # noqa: ANN001, ANN201
    """A FreeCAD B-spline surface from one span patch: u round the body, v along it."""
    nv, nu = poles.shape[0] - 1, poles.shape[1] - 1
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        [
            [App.Vector(*map(float, poles[j, i] * factor)) for j in range(nv + 1)]
            for i in range(nu + 1)
        ],
        [nu + 1, nu + 1],
        [nv + 1, nv + 1],
        [0.0, 1.0],
        [0.0, 1.0],
        False,
        False,
        nu,
        nv,
        [[float(weights[j, i]) for j in range(nv + 1)] for i in range(nu + 1)],
    )
    return surface


@dataclass(frozen=True, slots=True)
class Body:
    """The two spans as patches: per span, per piece, (poles, weights)."""

    spans: tuple[list[tuple[np.ndarray, np.ndarray]], list[tuple[np.ndarray, np.ndarray]]]
    middle_first: mj.Station
    middle_second: mj.Station
    matched: tuple[tuple[mj.Station, mj.Station], tuple[mj.Station, mj.Station]]
    scales: tuple[float, float, float]


def body(square_angle_rad: float, square_curvature: float) -> Body:
    a, b, c = stations(square_angle_rad, square_curvature)
    sa, sb, sc = scales(a, b, c)
    a1, b1 = mj.matched(a, b)
    b2, c2 = mj.matched(b, c)
    n = len(b.section.segments)
    first = [span_patch(a1, b1, k, sa, sb) for k in range(n)]
    second = [span_patch(b2, c2, k, sb, sc) for k in range(n)]
    return Body((first, second), b1, b2, ((a1, b1), (b2, c2)), (sa, sb, sc))


def patch_error_m(Part, App, bd: Body) -> float:  # noqa: ANN001
    """The largest distance between a built patch and the span's defining formula,
    `measure_joining.span_point`, over a grid: confirms the patch is the span."""
    worst = 0.0
    for (x, y), patches, (s0, s1) in zip(
        bd.matched,
        bd.spans,
        ((bd.scales[0], bd.scales[1]), (bd.scales[1], bd.scales[2])),
        strict=True,
    ):
        for k, (poles, weights) in enumerate(patches):
            surface = build_patch(Part, App, poles, weights)
            for s in CHECK_S:
                for f in CHECK_F:
                    p = surface.value(f, s)
                    q = mj.span_point(x, y, (s0, s1), s, k, f, mj.Spread.MATCHED)
                    worst = max(worst, float(np.linalg.norm(np.array([p.x, p.y, p.z]) - q)))
    return worst


def largest_seam_turn_rad(surfaces: list) -> float:  # noqa: ANN001
    """The largest angle between neighboring pieces' normals along their seams inside one span,
    over the open span: the edge between pieces, which the station's own continuity is separate
    from."""
    worst = 0.0
    for p, q in zip(surfaces, surfaces[1:] + surfaces[:1], strict=True):
        for s in SEAM_S:
            n1 = _derivatives(p, 1.0, float(s))[3]
            n2 = _derivatives(q, 0.0, float(s))[3]
            worst = max(worst, _turn(n1, n2))
    return worst


@dataclass(frozen=True, slots=True)
class Shell:
    faces: int
    edges: int
    free_edges: int
    valid: bool


def sewn_shell(Part, App, bd: Body) -> Shell:  # noqa: ANN001
    """All patches as faces in mm, sewn at Precision::Confusion. Free edges are those bounding one
    face: the two ends' 12 each, and none along the square if its two faces share its curve."""
    faces = [
        Part.Face(build_patch(Part, App, poles, weights, M_TO_MM))
        for patches in bd.spans
        for poles, weights in patches
    ]
    shell = Part.Shell(faces)
    shell.sewShape(SEW_TOLERANCE_M * M_TO_MM)
    # An edge's hash is its shared underlying edge's, so an edge two faces share counts twice.
    uses: dict[int, int] = {}
    for face in shell.Faces:
        for e in face.Edges:
            uses[e.hashCode()] = uses.get(e.hashCode(), 0) + 1
    free = sum(1 for n in uses.values() if n == 1)
    return Shell(len(shell.Faces), len(uses), free, bool(shell.isValid()))


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    from geometry_bridge.api import freecad_session

    print(
        "square_angle_deg,square_curvature,patch_error_m,gap_m,first_derivative_rel,"
        "second_derivative_rel,normal_turn_deg,equal_v_gap_m,equal_v_normal_turn_deg,"
        "seam_edge_first_span_deg,seam_edge_second_span_deg,faces,edges,free_edges,valid"
    )
    session = freecad_session()
    try:
        Part, App = session.module("Part"), session.module("FreeCAD")
        for angle, curvature in SQUARE_CONTROLS:
            bd = body(angle, curvature)
            left = [build_patch(Part, App, p, w) for p, w in bd.spans[0]]
            right = [build_patch(Part, App, p, w) for p, w in bd.spans[1]]
            j = compare_station(left, right, bd.middle_first, bd.middle_second)
            sh = sewn_shell(Part, App, bd)
            print(
                f"{math.degrees(angle):g},{curvature:g},{patch_error_m(Part, App, bd):.2e},"
                f"{j.gap_m:.2e},{j.first_derivative_rel:.2e},{j.second_derivative_rel:.2e},"
                f"{math.degrees(j.normal_turn_rad):.2e},{j.equal_v_gap_m:.3e},"
                f"{math.degrees(j.equal_v_normal_turn_rad):.4f},"
                f"{math.degrees(largest_seam_turn_rad(left)):.4f},"
                f"{math.degrees(largest_seam_turn_rad(right)):.4f},"
                f"{sh.faces},{sh.edges},{sh.free_edges},{sh.valid}",
                flush=True,
            )
    finally:
        session.close()


if __name__ == "__main__":
    main()
