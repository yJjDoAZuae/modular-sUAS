"""Circles inside a body under OQ-DES-OML2's alternative 5: a circle between two spans, and a span
between two circles.

Under alternative 5 a circle takes its pieces from its neighbor: each half side an arc turning a
quarter turn times that half side's share of the neighbor's quarter length. Inside a body that leaves
two cases the single-span studies did not cover.

A circle between two spans takes its arcs from each neighbor in turn, so its piece joints are at
different points of it on its two sides (`--between`). Measured as `two_spans` measures a station,
on a body from a 100 mm square through an 85 mm circle to a 100 x 80 mm keystone 0.3, built in
FreeCAD: at each point of the circle, from the two faces, the gap and the differences of the first
and second derivatives across it and of the normals. The point's place on the second face is found
from its angle: which piece holds it, and that piece's parameter by inverting its
reparameterization. The faces' edges along the circle end at different points on its two sides; the
shell is sewn as the faces are, and again with each face first split, along its own lines of
constant v, at the other side's joints, to see whether sewing needs that done for it (it does not:
OCCT's sewing splits the edges itself).

A span between two circles joins two layouts of arcs (`--circles`). Measured on today's nose span
from its 60 mm to its 85 mm circle as a straight ruled loft, whose section should be the circle
between them: with both circles in one layout, and with each in a different one, as each would be
if it kept the layout from its other neighbor. At each fraction of the span: the section's largest
departure from that circle, its tightest bend relative to that circle's, and the edge.

A span must keep every symmetry its two stations share (oml.md section 3.4, item 7), and a circle's
layout has only its neighbor's symmetries (`--symmetry`). Measured on those circle pairs and on
three spans under the rule: each section, mapped by the left/right mirror, the top/bottom mirror and
a quarter turn, against itself.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from enum import Enum

import numpy as np
from oml import sections as sec
from oml_station_study import circle_joints as cj
from oml_station_study import measure_joining as mj
from oml_station_study import two_spans as ts

Vec = np.ndarray

#: The body through a circle: the square's and keystone's x, the circle's x and diameter.
SQUARE_X_M = 0.0
CIRCLE_X_M = 0.05
#: The circle's controls (angle, curvature) measured: none, each alone, and both.
CIRCLE_CONTROLS = ((0.0, 0.0), (math.radians(10.0), 0.0), (0.0, 0.5), (math.radians(10.0), 0.5))
#: Two angles closer than this, in rad, are one joint.
SAME_ANGLE_RAD = 1e-12

#: Today's nose circles' diameters.
SMALL_CIRCLE_DIAMETER_M = 0.06
LARGE_CIRCLE_DIAMETER_M = 0.085
#: The neighbors whose proportions the circles' layouts are taken from: (name, width, height,
#: corner radius, keystone), lengths in m.
LAYOUT_SOURCES_M = {
    "square": (0.1, 0.1, 0.01, 0.5),
    "keystone 0.3": (0.1, 0.08, 0.01, 0.3),
    "square r40": (0.1, 0.1, 0.04, 0.5),
    "100 x 40": (0.1, 0.04, 0.01, 0.5),
}  # fmt: skip
#: The pairs measured: (small circle's layout, large circle's layout).
CIRCLE_PAIRS = (
    ("square", "square"),
    ("keystone 0.3", "keystone 0.3"),
    ("square", "keystone 0.3"),
    ("keystone 0.3", "square"),
    ("square r40", "100 x 40"),
)

#: Samples per piece when testing a section's symmetry, and the span fractions tested.
SYMMETRY_SAMPLES = 400
SYMMETRY_S = (0.25, 0.5, 0.75)
#: A symmetry is kept when the mapped section lies within this of the section, m: above the
#: polyline's chord sag (about 2 x 10^-8 m, where a symmetry maps samples between samples; where it
#: maps samples onto samples a kept one shows 10^-17 m) and a thousand times below the departures a
#: broken one shows (10^-4 m and more).
SYMMETRY_KEPT_M = 1e-7


def _layout(name: str) -> list[tuple[float, float]]:
    width, height, radius, keystone = LAYOUT_SOURCES_M[name]
    rect = sec.rounded_rectangle(mj._rr(width, height, radius, keystone), name)
    return cj.proportional_side_turns(rect)


def _angle_fraction(seg: sec.Arc, theta: float) -> float | None:
    """Where angle `theta` falls on the arc as a fraction of its turn, or None if off it."""
    d = (theta - seg.start_angle_rad) * math.copysign(1.0, seg.turn_rad) % math.tau
    if math.tau - d < SAME_ANGLE_RAD:
        d = 0.0
    g = d / abs(seg.turn_rad)
    return min(g, 1.0) if g <= 1.0 + SAME_ANGLE_RAD else None


def _locate(section: sec.Section, theta: float) -> tuple[int, float]:
    for k, seg in enumerate(section.segments):
        if not isinstance(seg, sec.Arc):
            raise TypeError("a circle's pieces are arcs")
        g = _angle_fraction(seg, theta)
        if g is not None:
            return k, g
    raise ValueError(f"angle {theta} is on no piece")


def _joint_angles(section: sec.Section) -> list[float]:
    return [seg.start_angle_rad % math.tau for seg in section.segments if isinstance(seg, sec.Arc)]


def _station_angle(st: mj.Station, piece: int, f: float) -> float:
    seg = st.section.segments[piece]
    if not isinstance(seg, sec.Arc):
        raise TypeError("a circle's pieces are arcs")
    return seg.start_angle_rad + seg.turn_rad * mj._local(st, piece, f, mj.Spread.MATCHED)


@dataclass(frozen=True, slots=True)
class CircleBody:
    body: ts.Body
    #: Per span, per piece, the u at which its face is split: its ends and the other side's joints.
    splits: tuple[list[list[float]], list[list[float]]]


def circle_body(angle_rad: float, curvature: float) -> CircleBody:
    """The square, the circle (its arcs in each neighbor's proportions on that side) and the
    keystone, with the circle's controls as given, matched span by span."""
    square = mj.Station(
        SQUARE_X_M,
        sec.rounded_rectangle(mj._rr(*LAYOUT_SOURCES_M["square"]), "square"),
        0.0,
        ts.KEYSTONE_STRENGTH,
        0.0,
        cj.RECTANGLE_M["width_m"] / 2,
        cj.RECTANGLE_M["width_m"] / 2,
    )
    _, _, keystone = ts.stations(0.0, 0.0)
    radius = cj.CIRCLE_DIAMETER_M / 2
    circle = mj.Station(
        CIRCLE_X_M, sec.circle(cj.CIRCLE_DIAMETER_M), angle_rad, 1.0, curvature, radius, radius
    )
    left = replace(
        circle,
        section=cj.circle_with_arc_sides(
            cj.CIRCLE_DIAMETER_M, cj.proportional_side_turns(square.section)
        ),
    )
    right = replace(
        circle,
        section=cj.circle_with_arc_sides(
            cj.CIRCLE_DIAMETER_M, cj.proportional_side_turns(keystone.section)
        ),
    )
    sa, sb, sc = ts.scales(square, circle, keystone)
    a1, b1 = mj.matched(square, left)
    b2, c2 = mj.matched(right, keystone)
    n = len(circle.section.segments)
    spans = (
        [ts.span_patch(a1, b1, k, sa, sb) for k in range(n)],
        [ts.span_patch(b2, c2, k, sb, sc) for k in range(n)],
    )
    splits = (_splits(b1, b2), _splits(b2, b1))
    return CircleBody(ts.Body(spans, b1, b2, ((a1, b1), (b2, c2)), (sa, sb, sc)), splits)


def _splits(own: mj.Station, other: mj.Station) -> list[list[float]]:
    out = []
    for k in range(len(own.section.segments)):
        us = [0.0, 1.0]
        for theta in _joint_angles(other.section):
            piece, g = _locate(own.section, theta)
            if piece == k and SAME_ANGLE_RAD < g < 1.0 - SAME_ANGLE_RAD:
                us.append(ts.inverse_fraction(own, k, g))
        out.append(sorted(us))
    return out


def compare_circle(left, right, b_left: mj.Station, b_right: mj.Station) -> ts.StationJoin:  # noqa: ANN001
    """As `two_spans.compare_station`, with the point found on the second face by its angle, since
    the two sides' pieces differ."""
    worst = dict.fromkeys(ts.StationJoin.__slots__, 0.0)
    for k, p in enumerate(left):
        for f in map(float, ts.STATION_SAMPLES):
            kr, g = _locate(b_right.section, _station_angle(b_left, k, f))
            f_r = ts.inverse_fraction(b_right, kr, g)
            pl, sl, ssl, nl = ts._derivatives(p, f, 1.0)
            pr, sr, ssr, nr = ts._derivatives(right[kr], f_r, 0.0)
            pv, _, _, nv = ts._derivatives(right[k], f, 0.0)
            norm = float(np.linalg.norm(sl))
            for key, value in (
                ("gap_m", float(np.linalg.norm(pl - pr))),
                ("first_derivative_rel", float(np.linalg.norm(sl - sr)) / norm),
                ("second_derivative_rel", float(np.linalg.norm(ssl - ssr)) / norm),
                ("normal_turn_rad", ts._turn(nl, nr)),
                ("equal_v_gap_m", float(np.linalg.norm(pl - pv))),
                ("equal_v_normal_turn_rad", ts._turn(nl, nv)),
            ):
                worst[key] = max(worst[key], value)
    return ts.StationJoin(**worst)


def sewn(Part, App, cb: CircleBody, split: bool) -> ts.Shell:  # noqa: ANN001
    """The faces in mm, each whole or split at `cb.splits`, sewn at Precision::Confusion."""
    faces = []
    for patches, splits in zip(cb.body.spans, cb.splits, strict=True):
        for (poles, weights), us in zip(patches, splits, strict=True):
            surface = ts.build_patch(Part, App, poles, weights, ts.M_TO_MM)
            bounds = us if split else [0.0, 1.0]
            for u0, u1 in zip(bounds[:-1], bounds[1:], strict=True):
                faces.append(surface.toShape(u0, u1, 0.0, 1.0))
    shell = Part.Shell(faces)
    shell.sewShape(ts.SEW_TOLERANCE_M * ts.M_TO_MM)
    uses: dict[int, int] = {}
    for face in shell.Faces:
        for e in face.Edges:
            uses[e.hashCode()] = uses.get(e.hashCode(), 0) + 1
    free = sum(1 for n in uses.values() if n == 1)
    return ts.Shell(len(shell.Faces), len(uses), free, bool(shell.isValid()))


def between_study() -> None:
    from geometry_bridge.api import freecad_session

    print(
        "circle_angle_deg,circle_curvature,patch_error_m,gap_m,first_derivative_rel,"
        "second_derivative_rel,normal_turn_deg,equal_v_gap_m,equal_v_normal_turn_deg,"
        "seam_edge_first_span_deg,seam_edge_second_span_deg,"
        "whole_faces,whole_edges,whole_free_edges,whole_valid,"
        "split_faces,split_edges,split_free_edges,split_valid"
    )
    session = freecad_session()
    try:
        Part, App = session.module("Part"), session.module("FreeCAD")
        for angle, curvature in CIRCLE_CONTROLS:
            cb = circle_body(angle, curvature)
            bd = cb.body
            left = [ts.build_patch(Part, App, p, w) for p, w in bd.spans[0]]
            right = [ts.build_patch(Part, App, p, w) for p, w in bd.spans[1]]
            j = compare_circle(left, right, bd.middle_first, bd.middle_second)
            whole, split = sewn(Part, App, cb, False), sewn(Part, App, cb, True)
            print(
                f"{math.degrees(angle):g},{curvature:g},{ts.patch_error_m(Part, App, bd):.2e},"
                f"{j.gap_m:.2e},{j.first_derivative_rel:.2e},{j.second_derivative_rel:.2e},"
                f"{math.degrees(j.normal_turn_rad):.2e},{j.equal_v_gap_m:.3e},"
                f"{math.degrees(j.equal_v_normal_turn_rad):.4f},"
                f"{math.degrees(ts.largest_seam_turn_rad(left)):.4f},"
                f"{math.degrees(ts.largest_seam_turn_rad(right)):.4f},"
                f"{whole.faces},{whole.edges},{whole.free_edges},{whole.valid},"
                f"{split.faces},{split.edges},{split.free_edges},{split.valid}",
                flush=True,
            )
    finally:
        session.close()


@dataclass(frozen=True, slots=True)
class CircleSpan:
    #: Over the span: the section's largest departure from the circle between the two, its
    #: tightest bend over that circle's less 1, and the largest edge.
    roundness_m: float
    overshoot: float
    edge_rad: float


def circle_span(small: list[tuple[float, float]], large: list[tuple[float, float]]) -> CircleSpan:
    """The ruled loft from the small circle to the large, each in the layout given, matched."""
    a = cj._station(cj.circle_with_arc_sides(SMALL_CIRCLE_DIAMETER_M, small), 0.0)
    b = cj._station(cj.circle_with_arc_sides(LARGE_CIRCLE_DIAMETER_M, large), CIRCLE_X_M)
    am, bm = mj.matched(a, b)
    share = mj.shares(a.section, b.section)
    fs = cj._fractions()
    roundness, overshoot, edge = 0.0, 0.0, 0.0
    for s in cj.SPAN_FRACTIONS:
        r_s = ((1 - s) * SMALL_CIRCLE_DIAMETER_M + s * LARGE_CIRCLE_DIAMETER_M) / 2
        for k in range(len(a.section.segments)):
            pa, _, _ = cj.piece_derivatives(am, k, fs)
            pb, _, _ = cj.piece_derivatives(bm, k, fs)
            r = np.linalg.norm((1 - s) * pa + s * pb, axis=1)
            roundness = max(roundness, float(np.max(np.abs(r - r_s))))
        overshoot = max(overshoot, cj.ruled_section_curvature(am, bm, s) * r_s - 1)
        edge = max(edge, mj.ruled_joint_edge_rad(am, bm, share, s, mj.Spread.MATCHED))
    return CircleSpan(roundness, overshoot, edge)


def circles_study() -> None:
    print("small_layout,large_layout,roundness_mm,overshoot_pct,max_edge_deg")
    for small, large in CIRCLE_PAIRS:
        try:
            r = circle_span(_layout(small), _layout(large))
        except mj.NotMonotone as refusal:
            print(f"{small},{large},refused: {refusal}", flush=True)
            continue
        print(
            f"{small},{large},{r.roundness_m * ts.M_TO_MM:.3e},{100 * r.overshoot:.3f},"
            f"{math.degrees(r.edge_rad):.6f}",
            flush=True,
        )


class Symmetry(Enum):
    """The symmetries a station of today's bodies can have, as maps of the (y, z) plane."""

    LEFT_RIGHT = "left/right"
    TOP_BOTTOM = "top/bottom"
    QUARTER_TURN = "quarter turn"


_SYMMETRY_MATRIX = {
    Symmetry.LEFT_RIGHT: np.diag([-1.0, 1.0]),
    Symmetry.TOP_BOTTOM: np.diag([1.0, -1.0]),
    Symmetry.QUARTER_TURN: np.array([[0.0, -1.0], [1.0, 0.0]]),
}


def _span_scales(a: mj.Station, b: mj.Station) -> tuple[float, float]:
    ext = [
        ts.rp.StationExtent(np.array([st.x_m, 0.0, 0.0]), st.half_width_m, st.half_height_m)
        for st in (a, b)
    ]
    return ts.rp.loft_scale_m(ext[0], [ext[1]]), ts.rp.loft_scale_m(ext[1], [ext[0]])


def span_section(a: mj.Station, b: mj.Station, s: float) -> np.ndarray:
    """The matched span's section at `s` as (y, z) points, `SYMMETRY_SAMPLES` per piece on a grid
    symmetric in the piece fraction, so a symmetry that maps pieces to pieces maps samples to
    samples."""
    am, bm = mj.matched(a, b)
    scales = _span_scales(a, b)
    fs = np.linspace(0.0, 1.0, SYMMETRY_SAMPLES)
    return np.array(
        [
            mj.span_point(am, bm, scales, s, k, float(f), mj.Spread.MATCHED)[1:]
            for k in range(len(a.section.segments))
            for f in fs
        ]
    )


def symmetry_departure_m(points: np.ndarray, symmetry: Symmetry) -> float:
    """How far the section mapped by `symmetry` lies from the section: the largest distance of a
    mapped sample from the closed polyline through the samples. Zero, to rounding, when the
    symmetry maps samples onto samples; otherwise accurate to the polyline's chord sag, below
    10^-7 m at these sample counts."""
    mapped = points @ _SYMMETRY_MATRIX[symmetry].T
    a, b = points, np.roll(points, -1, axis=0)
    ab = b - a
    # Each piece's last sample is the next piece's first, so some segments have no length; their
    # nearest point is their end, which the guarded denominator gives (t = 0).
    length2 = np.einsum("ij,ij->i", ab, ab)
    safe = np.where(length2 > 0.0, length2, 1.0)
    worst = 0.0
    for q in mapped:
        t = np.clip(np.einsum("ij,ij->i", q - a, ab) / safe, 0.0, 1.0)
        d = float(np.min(np.linalg.norm(a + t[:, None] * ab - q, axis=1)))
        if not math.isfinite(d):
            raise ValueError("a section point is not finite")
        worst = max(worst, d)
    return worst


@dataclass(frozen=True, slots=True)
class SymmetryCase:
    name: str
    first: mj.Station
    second: mj.Station
    #: The symmetries both stations have, which the span must keep.
    shared: frozenset[Symmetry]


def symmetry_cases() -> list[SymmetryCase]:
    """Every circle pair of `CIRCLE_PAIRS`, which share every symmetry, and three spans under
    alternative 5's rule: the nose circle to the square, the square to the trapezoid, and a circle
    in the trapezoid's layout to the trapezoid."""
    every = frozenset(Symmetry)
    out = []
    for small, large in CIRCLE_PAIRS:
        a = cj._station(cj.circle_with_arc_sides(SMALL_CIRCLE_DIAMETER_M, _layout(small)), 0.0)
        b = cj._station(
            cj.circle_with_arc_sides(LARGE_CIRCLE_DIAMETER_M, _layout(large)), CIRCLE_X_M
        )
        out.append(SymmetryCase(f"circles, {small} / {large}", a, b, every))
    circle, square, trapezoid = ts.stations(0.0, 0.0)
    mirror = frozenset({Symmetry.LEFT_RIGHT})
    in_trapezoid = cj._station(
        cj.circle_with_arc_sides(cj.CIRCLE_DIAMETER_M, _layout("keystone 0.3")), 0.0
    )
    out += [
        SymmetryCase("nose circle / square", circle, square, every),
        SymmetryCase("square / trapezoid", square, trapezoid, mirror),
        SymmetryCase(
            "circle in the trapezoid's layout / trapezoid", in_trapezoid, trapezoid, mirror
        ),
    ]
    return out


def symmetry_study() -> None:
    print("case,shared," + ",".join(f"{s.value} mm" for s in Symmetry) + ",keeps_shared")
    for case in symmetry_cases():
        worst = dict.fromkeys(Symmetry, 0.0)
        for s in SYMMETRY_S:
            points = span_section(case.first, case.second, s)
            for sym in Symmetry:
                worst[sym] = max(worst[sym], symmetry_departure_m(points, sym))
        keeps = all(worst[sym] < SYMMETRY_KEPT_M for sym in case.shared)
        print(
            f"{case.name},{' '.join(s.value for s in Symmetry if s in case.shared)},"
            + ",".join(f"{worst[s] * ts.M_TO_MM:.3e}" for s in Symmetry)
            + f",{keeps}",
            flush=True,
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--between", action="store_true", help="a circle between two spans")
    group.add_argument("--circles", action="store_true", help="a span between two circles")
    group.add_argument("--symmetry", action="store_true", help="which symmetries each span keeps")
    args = parser.parse_args(argv)
    if args.between:
        between_study()
    elif args.circles:
        circles_study()
    else:
        symmetry_study()


if __name__ == "__main__":
    main()
