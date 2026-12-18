"""The decided loft between a definition's stations, as exact rational Bezier patches (oml.md 3.3).

Each span joins two stations. Both are divided into the same list of pieces, per quarter a half
side, the corner's pieces and the next half side, and piece k of one is joined to piece k of the
other; each piece takes a share of the section parameter v in proportion to its two stations'
lengths averaged (item 1). A circle has no sides, so in each span it is divided into arcs in its
neighbor's proportions, and both circles of a span between circles take one layout (items 2 and 3).
A plain corner is one piece, its arc. A spiral corner is a transition, its arc and the mirrored
transition, and in a span with a spiral corner each corner is cut wherever the other has a joint,
at the same fraction of its own length (item 9).

Corners keep their own exact form. Each half side is reparameterized by a monotone polynomial so
that its station's parameter speed is continuous at every joint (item 4). At a joint inside a
corner, the forward station's pieces are reparameterized by the exact rational-linear (Moebius)
map, chosen so that the two stations' speed ratios across the joint agree (items 8 and 9). The
lengthwise derivatives are the field of section 2.4, step 5, measured from each section's true
outward normal, its components blended across each corner by the quintic smoothstep in the corner's
own parameter psi: an arc's rational parameter on a plain corner, and on a spiral corner linear in
each piece with its rate matched at the inner joints (section 3.3).

A span is then the quintic Hermite span of section 2.4, step 7, built exactly: for each piece, one
rational Bezier patch, quintic along the body and, around it, the two stations' rational forms over
the product of their denominators. Only the pieces inside the symmetry cell are built, and a piece
the cell's boundary crosses is cut there exactly (section 3.2).

Everything is SI. Nothing here imports FreeCAD: the patches are poles and weights in meters, which
`freecad/oml_solid.py` turns into surfaces in millimeters.

A point station's derivatives are the differential ellipse of section 3.3 item 10, on a unit
circle laid out as a circle station in the same span would be. Refused by name: a point lying flat
in its neighbor's plane, written as the neighbor's flat closure instead (section 2.3); spans
touching an ellipse or a free-form section (polygon, Hermite spline, Bezier spline; their layouts
are not built); a circle whose sides' controls differ (IP-OML-22); and controls the FreeCAD field
does not define, a slew or an unset angle or curvature (OQ-DES-OML20).

A corner of radius zero is a corner piece of zero length, at which both sides take one shared
direction and curvature (section 3.3). Refused by name there: one on a mirror plane, and one whose
sides' second derivatives differ along the body (OQ-DES-OML71).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import definition as od
from oml import sections as sec

Vec = NDArray[np.float64]

#: FreeCAD refuses a B-spline or Bezier surface above this degree in either direction: it is
#: OpenCASCADE's `BSplCLib::MaxDegree` (oml.md section 3.3 item 5).
MAX_DEGREE = 25
#: The largest end slope a cubic reparameterization can take and stay monotone.
CUBIC_SLOPE_LIMIT = 3.0
#: The floor on a station's length scale, in model units (m), as OpenVSP's (section 2.4, step 4).
LOFT_SCALE_MIN_M = 1e-4
#: The quintic smoothstep's Bernstein coefficients: zero slope and second derivative at both ends.
QUINTIC_SPREAD = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 1.0])
#: Pieces per quarter in a span without a spiral corner, and the quarter's middle piece there.
PIECES_PER_QUARTER = 3
#: Where no rounded rectangle is near, each half side of a circle turns this: three equal arcs.
EQUAL_SIDE_TURN_RAD = math.pi / 6
#: Joints of two corners this close, as a fraction of their length, are one joint.
SAME_JOINT = 1e-12
#: A point this close to a mirror plane, in m, lies on it.
ON_PLANE_M = 1e-12
#: Samples per piece when finding where a mirror plane crosses it, and bisection steps after.
CROSSING_SAMPLES = 200
BISECTION_STEPS = 60
#: The direction, in (y, z) about the section's center, whose symmetry cell is built: just above
#: +y, so that it lies inside exactly one cell.
CELL_REFERENCE = np.array([math.cos(1e-3), math.sin(1e-3)])
AXIS = np.array([1.0, 0.0, 0.0])
#: Each side's outward direction in a section's (y, z), in the order of `od.Side`: right, bottom,
#: left, top. A point station's differential ellipse is stretched along these (item 10).
SIDE_DIRECTIONS = np.array([[1.0, 0.0], [0.0, -1.0], [-1.0, 0.0], [0.0, 1.0]])
_SIDES = tuple(od.Side)
#: Gauss-Legendre nodes for a piece's length: exact for a transition's degree-4 speed.
_GL_X, _GL_W = np.polynomial.legendre.leggauss(16)


class LoftRefused(ValueError):
    """A span the decided loft cannot build, or does not build yet, naming the span."""


# --------------------------------------------------------------------------- Bernstein algebra


def bernstein_product(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The Bernstein coefficients of the product of two polynomials given by theirs."""
    p, q = len(a) - 1, len(b) - 1
    out = np.zeros((p + q + 1,) + np.broadcast_shapes(a.shape[1:], b.shape[1:]))
    for i in range(p + 1):
        for j in range(q + 1):
            k = i + j
            out[k] = out[k] + math.comb(p, i) * math.comb(q, j) / math.comb(p + q, k) * (
                a[i] * b[j]
            )
    return out


def elevate(c: np.ndarray, degree: int) -> np.ndarray:
    """The same polynomial in the Bernstein basis of a higher degree."""
    while len(c) - 1 < degree:
        n = len(c) - 1
        i = np.arange(n + 2).reshape((-1,) + (1,) * (c.ndim - 1))
        lo = np.concatenate([np.zeros_like(c[:1]), c])
        hi = np.concatenate([c, np.zeros_like(c[:1])])
        c = i / (n + 1) * lo + (1 - i / (n + 1)) * hi
    return c


def compose(c: np.ndarray, r: np.ndarray) -> np.ndarray:
    """c(r(f)) for a Bernstein polynomial c of degree n and r of degree m: degree n m."""
    n = len(c) - 1
    one = 1.0 - r
    out: np.ndarray | float = 0.0
    for i in range(n + 1):
        term = np.ones(1)
        for _ in range(i):
            term = bernstein_product(term, r)
        for _ in range(n - i):
            term = bernstein_product(term, one)
        out = out + math.comb(n, i) * bernstein_product(term, c[i : i + 1])
    return np.asarray(out)


def bernstein_eval(c: np.ndarray, f: float) -> np.ndarray:
    n = len(c) - 1
    basis = np.array([math.comb(n, i) * f**i * (1 - f) ** (n - i) for i in range(n + 1)])
    return np.tensordot(basis, c, 1)


def _sum(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    degree = max(len(a), len(b)) - 1
    return elevate(a, degree) + elevate(b, degree)


def subdivide(c: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """The Bernstein coefficients, along axis 0, of the same polynomial on [lo, hi] mapped to
    [0, 1]: two de Casteljau splits, exact."""

    def split(c: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray]:
        rows = [c]
        while len(rows[-1]) > 1:
            r = rows[-1]
            rows.append((1 - t) * r[:-1] + t * r[1:])
        return np.array([r[0] for r in rows]), np.array([r[-1] for r in rows[::-1]])

    if hi < 1.0:
        c = split(c, hi)[0]
    if lo > 0.0:
        c = split(c, lo / hi)[1]
    return c


def moebius(c: np.ndarray, mu: float) -> np.ndarray:
    """Homogeneous Bernstein coefficients reparameterized by t = mu f / ((1 - f) + mu f): the i-th
    multiplied by mu^i, exact (oml_loft.md section 3.2). Every array a piece carries must be at one
    degree first, so the map applies to its numerators and its weight alike."""
    return c * (mu ** np.arange(len(c))).reshape((-1,) + (1,) * (c.ndim - 1))


# ---------------------------------------------------------------------------------- stations


@dataclass(frozen=True, slots=True)
class SideControl:
    """One side's controls toward a span: angle (rad), strength and curvature (dimensionless)."""

    angle_rad: float
    strength: float
    curvature: float

    @property
    def components(self) -> Vec:
        """The derivatives' coefficients on the body axis and the normal: S cos, S sin, -K sin,
        K cos (section 3.3)."""
        a = self.angle_rad
        return np.array(
            [
                self.strength * math.cos(a),
                self.strength * math.sin(a),
                -self.curvature * math.sin(a),
                self.curvature * math.cos(a),
            ]
        )


@dataclass(frozen=True, slots=True)
class Piece:
    """One piece of a station in a span: the part of `segment`'s own parameter from `t0` to `t1`,
    the sides its two ends belong to, and, on a corner, the corner spread's parameter psi at its two
    ends (None on a half side)."""

    segment: sec.Segment
    t0: float
    t1: float
    sides: tuple[int, int]
    psi: tuple[float, float] | None

    @property
    def is_corner(self) -> bool:
        return self.psi is not None


@dataclass(frozen=True, slots=True)
class SpanStation:
    """One end of a span: its definition station, its section divided for the span (`section`, the
    whole segments, and `pieces`, which may cut a corner's segments), its controls toward the span
    by side (right, bottom, left, top), its length scale, and each piece's reparameterization: the
    end slopes of a half side's polynomial, (1, 1) on a corner, and the Moebius factor of a corner
    piece, 1 where it keeps its own parameter."""

    station: od.Station
    section: sec.Section
    pieces: tuple[Piece, ...]
    sides: tuple[SideControl, SideControl, SideControl, SideControl]
    scale_m: float
    is_circle: bool
    end_slopes: tuple[tuple[float, float], ...] = ()
    factors: tuple[float, ...] = ()
    is_point: bool = False
    sharp: tuple[SharpPoint, ...] = ()
    added: tuple[SideAddition, ...] = ()


@dataclass(frozen=True, slots=True)
class SharpPoint:
    """A square corner of a station: its corner piece of zero length, and the one first and second
    derivative along the body, `d` and `e` (3D, m), that both its sides take there (section 3.3;
    oml_loft.md section 4.5)."""

    segment: sec.Arc
    d: Vec
    e: Vec


@dataclass(frozen=True, slots=True)
class SideAddition:
    """What a half side beside a square corner adds to its derivatives along the body: `tau` to
    the first and `kappa` to the second, each along the side's unit direction `tangent` and linear
    in the half side's own parameter from its start to its end (m)."""

    segment: sec.Line
    tangent: Vec
    tau: tuple[float, float]
    kappa: tuple[float, float]


def is_corner(piece: int) -> bool:
    """In a span without a spiral corner: per quarter a half side, the corner, a half side."""
    return piece % PIECES_PER_QUARTER == 1


def piece_sides(piece: int) -> tuple[int, int]:
    """In a span without a spiral corner, the sides a piece's two ends belong to: quarter q runs
    from side q's midpoint through the corner between sides q and q + 1 to side q + 1's midpoint."""
    q, i = divmod(piece, PIECES_PER_QUARTER)
    if i == 0:
        return q, q
    if i == 2:
        return (q + 1) % 4, (q + 1) % 4
    return q, (q + 1) % 4


def extent(st: od.Station) -> tuple[float, float]:
    """A station's half width and half height, as OpenVSP's length scale reads them; zero for a
    point."""
    s = st.section
    if isinstance(s, od.Point):
        return 0.0, 0.0
    if isinstance(s, od.Circle):
        return s.diameter_m / 2, s.diameter_m / 2
    return s.width_m / 2, s.height_m / 2


def length_scale_m(definition: od.Segment, i: int) -> float:
    """Station i's length scale (section 2.4, step 4): the shorter of its distances to its
    neighbors, each counting the move of the center and the larger change in half width or half
    height, floored at 1e-4 m. Confirmed against OpenVSP's surface by the replica it comes from
    (`vsp_loft_replica.loft_scale_m`)."""
    return stations_length_scale_m(definition.stations, i)


def stations_length_scale_m(st: Sequence[od.Station], i: int) -> float:
    """`length_scale_m` on a run of stations not yet made a definition, as an import builds it."""
    hw, hh = extent(st[i])
    lengths = []
    for j in (i - 1, i + 1):
        if 0 <= j < len(st):
            jw, jh = extent(st[j])
            move = (st[j].x_m - st[i].x_m) ** 2
            move += (st[j].y_m - st[i].y_m) ** 2 + (st[j].z_m - st[i].z_m) ** 2
            lengths.append(math.sqrt(move + max((jw - hw) ** 2, (jh - hh) ** 2)))
    return max(min(lengths), LOFT_SCALE_MIN_M)


def _span_label(a: od.Station, b: od.Station) -> str:
    return f"span {a.name!r} to {b.name!r}"


def _controls(st: od.Station, toward: od.Direction, label: str) -> tuple[SideControl, ...]:
    out = []
    for side in od.Side:
        c = st.controls[toward][side]
        if c.angle_rad is None or c.curvature is None:
            raise LoftRefused(
                f"{label}: station {st.name!r} leaves its {side.value} side's "
                f"{'angle' if c.angle_rad is None else 'curvature'} unset, which the FreeCAD loft "
                "does not define (OQ-DES-OML20)"
            )
        if c.slew_rad:
            raise LoftRefused(
                f"{label}: station {st.name!r} has a slew on its {side.value} side, which the "
                "FreeCAD loft does not define (OQ-DES-OML20)"
            )
        strength = od.DEFAULT_STRENGTH if c.strength is None else c.strength
        out.append(SideControl(c.angle_rad, strength, c.curvature))
    return tuple(out)


# ----------------------------------------------------------------------- the circle's layout


def proportional_side_turns(neighbor: sec.Section) -> list[tuple[float, float]]:
    """Per quarter, a circle's half-side turns in a rounded rectangle's proportions: each a quarter
    turn times that half side's share of the rectangle's quarter length (item 2). A spiral corner's
    pieces count together as its corner."""
    out = []
    for quarter in _quarters(neighbor):
        before, after = quarter[0].length_m, quarter[-1].length_m
        total = sum(g.length_m for g in quarter)
        out.append((math.pi / 2 * before / total, math.pi / 2 * after / total))
    return out


def _arc(center: Vec, radius_m: float, start_rad: float, turn_rad: float) -> sec.Arc:
    mid = start_rad + turn_rad / 2
    vertex = center + radius_m / math.cos(turn_rad / 2) * np.array([math.cos(mid), math.sin(mid)])
    return sec.Arc(center, radius_m, start_rad, turn_rad, vertex)


def divided_circle(diameter_m: float, side_turns: Sequence[tuple[float, float]]) -> sec.Section:
    """A circle with the rounded rectangle's twelve pieces, each half side an arc of the circle
    turning as given and each corner the arc between them, so that no piece has zero length."""
    base = sec.circle(diameter_m)
    radius = diameter_m / 2
    out: list[sec.Segment] = []
    for corner, (before, after) in zip(base.segments[1::3], side_turns, strict=True):
        if not isinstance(corner, sec.Arc):
            raise TypeError("a circle's every third piece, from the second, is its corner")
        sign = math.copysign(1.0, corner.turn_rad)
        first, b, a = corner.start_angle_rad, sign * before, sign * after
        inner = corner.turn_rad - b - a
        # Beside a square corner the corner's share is zero, and so is its arc, which the span then
        # drops with the square corner's piece (section 3.3).
        if abs(inner) <= SAME_JOINT * abs(corner.turn_rad):
            inner = 0.0
        if inner * sign < 0.0 or min(before, after) <= 0.0:
            raise ValueError("each half side's arc must turn, and the corner's must not turn back")
        out += [
            _arc(corner.center, radius, first, b),
            _arc(corner.center, radius, first + b, inner),
            _arc(corner.center, radius, first + corner.turn_rad - a, a),
        ]
    return sec.Section(tuple(out))


def circle_layout(definition: od.Segment, i: int) -> list[tuple[float, float]]:
    """The half-side turns both circles of span i take where neither of its stations is a rounded
    rectangle (item 3): the layout of the rounded rectangle nearest the span along the body, the
    forward one where two are equally near, or three equal arcs per quarter where the body has
    none. A spiral-transition rounded rectangle counts as a rounded rectangle."""
    st = definition.stations
    x0, x1 = st[i].x_m, st[i + 1].x_m
    best: tuple[float, int] | None = None
    for j, s in enumerate(st):
        if isinstance(s.section, od.RoundedRectangle | od.SpiralRoundedRectangle):
            distance = max(x0 - s.x_m, s.x_m - x1, 0.0)
            if best is None or distance < best[0]:
                best = (distance, j)
    if best is None:
        return [(EQUAL_SIDE_TURN_RAD, EQUAL_SIDE_TURN_RAD)] * 4
    return proportional_side_turns(with_square_corners(sec.build(st[best[1]])))


def square_corner(vertex: Vec, into: Vec, out_of: Vec) -> sec.Arc:
    """A square corner as a corner piece of zero length (section 3.3): an arc of radius zero at the
    corner, its point fixed and its normal turning from the side before's to the side after's."""
    n0, n1 = (np.array([-d[1], d[0]]) for d in (into, out_of))
    turn = math.atan2(float(n0[0] * n1[1] - n0[1] * n1[0]), float(n0 @ n1))
    return sec.Arc(vertex.copy(), 0.0, math.atan2(n0[1], n0[0]), turn, vertex.copy())


def is_square_corner(seg: sec.Segment) -> bool:
    """A corner piece of zero length standing for a square corner, which turns; a divided circle's
    corner beside one has zero length too, but does not turn."""
    return isinstance(seg, sec.Arc) and seg.radius_m == 0.0 and seg.turn_rad != 0.0


def with_square_corners(section: sec.Section) -> sec.Section:
    """The section with a corner piece of zero length wherever two straight sides meet at a
    corner of radius zero, so that every quarter has its corner (section 3.3). Two straight
    segments meeting with one direction are a side's two halves, at its midpoint."""
    segs = list(section.segments)
    if not segs or all(isinstance(g, sec.Arc) for g in segs):
        return section
    out: list[sec.Segment] = []
    for k, g in enumerate(segs):
        out.append(g)
        nxt = segs[(k + 1) % len(segs)]
        if (
            isinstance(g, sec.Line)
            and isinstance(nxt, sec.Line)
            and float(g.direction @ nxt.direction) < 1.0 - SAME_JOINT
        ):
            out.append(square_corner(g.end, g.direction, nxt.direction))
    return sec.Section(tuple(out))


def _quarters(section: sec.Section) -> list[list[sec.Segment]]:
    """The section's segments by quarter: its half side, its corner's segments, its next half side.

    A divided circle is three arcs a quarter. Every other section the loft builds starts at a side's
    midpoint with a straight half side and has one at each end of each quarter, with only curved
    segments between, so a quarter ends exactly where two straight segments meet."""
    segs = list(section.segments)
    if all(isinstance(g, sec.Arc) for g in segs):
        quarters = [
            segs[i : i + PIECES_PER_QUARTER] for i in range(0, len(segs), PIECES_PER_QUARTER)
        ]
    else:
        quarters = [[segs[0]]]
        for prev, g in zip(segs, segs[1:], strict=False):
            if isinstance(prev, sec.Line) and isinstance(g, sec.Line):
                quarters.append([])
            quarters[-1].append(g)
    if len(quarters) != 4 or any(len(q) < 3 for q in quarters):
        raise AssertionError(f"a section of {len(quarters)} quarters reached the loft")
    return quarters


def span_sections(definition: od.Segment, i: int) -> tuple[sec.Section, sec.Section]:
    """Both stations of span i, built, with each circle divided as the span requires."""
    a, b = definition.stations[i], definition.stations[i + 1]
    label = _span_label(a, b)
    points = [isinstance(st.section, od.Point) for st in (a, b)]
    if all(points):
        raise LoftRefused(f"{label}: a span between two points has no section to loft")
    if any(points):
        point, neighbor = (a, b) if points[0] else (b, a)
        toward = od.Direction.NEXT if points[0] else od.Direction.PREVIOUS
        if od.is_flat_point_end(point, neighbor, toward):
            raise LoftRefused(
                f"{label}: point {point.name!r} lies flat in the plane of {neighbor.name!r}, which "
                "lofted folds; write it as the neighbor's flat closure (oml.md section 2.3)"
            )
    for st in (a, b):
        kind = od.TYPE_NAMES[type(st.section)]
        if isinstance(st.section, od.Point):
            continue
        if isinstance(st.section, od.Ellipse | od.FreeForm):
            raise LoftRefused(f"{label}: a {kind} station's pieces are not decided ({st.name!r})")
    if any(points):
        return _point_span_sections(definition, i, 0 if points[0] else 1, label)
    built = []
    for st in (a, b):
        try:
            built.append(with_square_corners(sec.build(st)))
        except sec.SectionRefused as e:
            kind = od.TYPE_NAMES[type(st.section)]
            raise LoftRefused(f"{label}: a {kind} station cannot be lofted: {e}") from e
    circles = [isinstance(st.section, od.Circle) for st in (a, b)]
    if all(circles):
        turns = circle_layout(definition, i)
        da, db = (st.section.diameter_m for st in (a, b))  # type: ignore[union-attr]
        return divided_circle(da, turns), divided_circle(db, turns)
    out = list(built)
    for k, st in enumerate((a, b)):
        if circles[k]:
            turns = proportional_side_turns(built[1 - k])
            out[k] = divided_circle(st.section.diameter_m, turns)  # type: ignore[union-attr]
    return out[0], out[1]


def _point_span_sections(
    definition: od.Segment, i: int, k: int, label: str
) -> tuple[sec.Section, sec.Section]:
    """A span from a point: the neighbor built as in any span (a circle divided as item 3 lays a
    circle out beside a point), and the point's unit circle divided into the neighbor's pieces in
    the neighbor's proportions, as a circle station there would be (item 10)."""
    neighbor = definition.stations[i + 1 - k]
    if isinstance(neighbor.section, od.Circle):
        turns = circle_layout(definition, i)
        other = divided_circle(neighbor.section.diameter_m, turns)
    else:
        try:
            other = with_square_corners(sec.build(neighbor))
        except sec.SectionRefused as e:
            kind = od.TYPE_NAMES[type(neighbor.section)]
            raise LoftRefused(f"{label}: a {kind} station cannot be lofted: {e}") from e
        turns = proportional_side_turns(other)
    unit = divided_circle(2.0, turns)
    return (unit, other) if k == 0 else (other, unit)


# -------------------------------------------------------------------------- pieces and corners


def _rational_turn_param(turn_rad: float, angle_fraction: float) -> float:
    """The symmetric rational quadratic's own parameter at a fraction of its arc's angle:
    tan((alpha - h) / 2) = tan(h / 2) (2 tau - 1), h half the turn."""
    h = abs(turn_rad) / 2
    return 0.5 * (math.tan((angle_fraction * 2 * h - h) / 2) / math.tan(h / 2) + 1.0)


def _partial_length(seg: sec.Segment, t: float) -> float:
    """The length from the segment's start to its own parameter t."""
    if isinstance(seg, sec.Line):
        return seg.length_m * t
    if isinstance(seg, sec.Arc):
        half = abs(seg.turn_rad) / 2
        k = math.tan(half / 2)
        angle = half + 2.0 * math.atan(k * (2 * t - 1)) if t > 0 else 0.0
        return seg.radius_m * angle
    if isinstance(seg, sec.PHQuintic):
        x = 0.5 * t * (_GL_X + 1.0)
        n = len(seg.speed) - 1
        basis = np.array(
            [[math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)] for u in x]
        )
        return float(0.5 * t * np.sum(_GL_W * (basis @ seg.speed)))
    raise TypeError(f"the loft has no {type(seg).__name__} piece")


def _param_at_length(seg: sec.Segment, length: float) -> float:
    """The segment's own parameter where its length from the start reaches `length`."""
    if isinstance(seg, sec.Line):
        return length / seg.length_m
    if isinstance(seg, sec.Arc):
        return _rational_turn_param(seg.turn_rad, length / seg.length_m)
    lo, hi = 0.0, 1.0
    for _ in range(BISECTION_STEPS):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _partial_length(seg, mid) < length else (lo, mid)
    return (lo + hi) / 2


def _end_speed(seg: sec.Segment, t: float) -> float:
    """The segment's speed in its own parameter at t: exact for a line, an arc's symmetric rational
    quadratic and a transition's polynomial speed."""
    if isinstance(seg, sec.Line):
        return seg.length_m
    if isinstance(seg, sec.Arc):
        half = abs(seg.turn_rad) / 2
        k = math.tan(half / 2)
        y = 2 * t - 1
        return seg.radius_m * 4.0 * k / (1.0 + (k * y) ** 2)
    if isinstance(seg, sec.PHQuintic):
        return float(bernstein_eval(seg.speed, t))
    raise TypeError(f"the loft has no {type(seg).__name__} piece")


def _corner_psi(corner: list[sec.Segment]) -> list[tuple[float, float]]:
    """The corner spread's parameter at the ends of each of a corner's segments (section 3.3): a
    plain arc's own parameter, 0 to 1; on a spiral corner, linear in each piece, the arc's share
    and each transition's in the ratio of their speeds at the inner joints (OQ-DES-OML17), and a
    half each where there is no arc."""
    if len(corner) == 1:
        return [(0.0, 1.0)]
    if len(corner) == 2:
        return [(0.0, 0.5), (0.5, 1.0)]
    transition, arc = corner[0], corner[1]
    a = 1.0 / (2.0 + _end_speed(arc, 0.0) / _end_speed(transition, 1.0))
    return [(0.0, a), (a, 1.0 - a), (1.0 - a, 1.0)]


def _joint_fractions(corner: list[sec.Segment]) -> list[float]:
    lengths = np.cumsum([g.length_m for g in corner])
    return list(lengths[:-1] / lengths[-1])


def _cut_corner(
    corner: list[sec.Segment], fractions: list[float], sides: tuple[int, int]
) -> list[Piece]:
    """The corner's pieces, each segment cut wherever `fractions` of the corner's length fall
    inside it (item 9), each carrying its part of the corner spread's parameter."""
    total = sum(g.length_m for g in corner)
    psi = _corner_psi(corner)
    pieces = []
    before = 0.0
    for k, g in enumerate(corner):
        cuts = [0.0]
        if total == 0.0:
            # A corner of zero length, a square corner or a circle's corner beside one, is cut at
            # the other corner's joints by the fraction of its turn (section 3.3).
            for fr in fractions:
                turn = g.turn_rad if isinstance(g, sec.Arc) else 0.0
                cuts.append(_rational_turn_param(turn, fr) if turn else fr)
        for fr in fractions if total else ():
            inside = fr * total - before
            if SAME_JOINT * total < inside < g.length_m - SAME_JOINT * total:
                cuts.append(_param_at_length(g, inside))
        cuts.append(1.0)
        p0, p1 = psi[k]
        for t0, t1 in zip(cuts[:-1], cuts[1:], strict=True):
            pieces.append(Piece(g, t0, t1, sides, (p0 + (p1 - p0) * t0, p0 + (p1 - p0) * t1)))
        before += g.length_m
    return pieces


def span_pieces(a: sec.Section, b: sec.Section) -> tuple[tuple[Piece, ...], tuple[Piece, ...]]:
    """Both stations' pieces, in order around the section: per quarter its half side, its corner's
    pieces cut at both corners' joints (item 9), and the next half side."""
    qa, qb = _quarters(a), _quarters(b)
    out_a: list[Piece] = []
    out_b: list[Piece] = []
    for q in range(4):
        sides = (q, (q + 1) % 4)
        ca, cb = qa[q][1:-1], qb[q][1:-1]
        fractions = sorted(set(_joint_fractions(ca)) | set(_joint_fractions(cb)))
        merged: list[float] = []
        for fr in fractions:
            if not merged or fr - merged[-1] > SAME_JOINT:
                merged.append(fr)
        for quarter, corner, out in ((qa[q], ca, out_a), (qb[q], cb, out_b)):
            out.append(Piece(quarter[0], 0.0, 1.0, (q, q), None))
            out += _cut_corner(corner, merged, sides)
            out.append(Piece(quarter[-1], 0.0, 1.0, (sides[1], sides[1]), None))
    if len(out_a) != len(out_b):
        raise AssertionError("the two stations' corners were cut into different numbers of pieces")
    # A corner piece of zero length at both stations, two square corners, has no area: dropped.
    keep = [
        k
        for k, (p, q) in enumerate(zip(out_a, out_b, strict=True))
        if not (p.is_corner and piece_length(p) == 0.0 and piece_length(q) == 0.0)
    ]
    return tuple(out_a[k] for k in keep), tuple(out_b[k] for k in keep)


# --------------------------------------------------------------- shares, speeds, reparameterization


def piece_length(p: Piece) -> float:
    return _partial_length(p.segment, p.t1) - _partial_length(p.segment, p.t0)


def piece_speed(p: Piece, end: int) -> float:
    """The piece's speed in its own parameter (its segment's, from t0 to t1, mapped to [0, 1]) at
    its start (end = 0) or its end (end = 1)."""
    return _end_speed(p.segment, p.t1 if end else p.t0) * (p.t1 - p.t0)


def shares(a: sec.Section | Sequence[Piece], b: sec.Section | Sequence[Piece]) -> list[float]:
    """Each piece's share of v: its two stations' lengths averaged, over the sum (item 1)."""

    def lengths(x: sec.Section | Sequence[Piece]) -> list[float]:
        if isinstance(x, sec.Section):
            return [g.length_m for g in x.segments]
        return [piece_length(p) for p in x]

    la, lb = lengths(a), lengths(b)
    mean = [(p + q) / 2 for p, q in zip(la, lb, strict=True)]
    total = sum(mean)
    return [m / total for m in mean]


def end_speed_factor(seg: sec.Segment) -> float:
    """A whole segment's speed at either end in its own form's parameter, as a multiple of its
    length: 1 for a line, sin(half) / half for an arc's symmetric rational quadratic."""
    if isinstance(seg, sec.Arc):
        half = abs(seg.turn_rad) / 2
        return math.sin(half) / half
    return 1.0


def corner_factors(pa: Sequence[Piece], pb: Sequence[Piece], label: str) -> list[float]:
    """The Moebius factor of each of the forward station's pieces (1 off the corners) so that at
    every joint inside a corner the two stations' ratios of speed across it agree (items 8 and 9).
    A factor multiplies its piece's start speed and divides its end speed, so joint k needs the
    product of pieces k's and k + 1's factors to equal the forward station's ratio over the aft's;
    the corner's middle piece takes 1, or the two either side of its middle joint share that
    joint's need equally, by the corner's symmetry, and the rest follow outward."""
    mu = [1.0] * len(pa)
    k = 0
    while k < len(pa):
        if not pa[k].is_corner:
            k += 1
            continue
        run = [k]
        while (
            run[-1] + 1 < len(pa)
            and pa[run[-1] + 1].is_corner
            and pa[run[-1] + 1].sides == pa[k].sides
        ):
            run.append(run[-1] + 1)
        if any(piece_length(x[j]) == 0.0 for x in (pa, pb) for j in run):
            # A square corner has no speed to match across its joints; its piece is collapsed to
            # the point, and the other station's corner keeps its own parameter.
            k = run[-1] + 1
            continue
        need = []
        for j in run[:-1]:
            ra = piece_speed(pa[j], 1) / piece_speed(pa[j + 1], 0)
            rb = piece_speed(pb[j], 1) / piece_speed(pb[j + 1], 0)
            need.append(ra / rb)
        n = len(run)
        local = [1.0] * n
        if n % 2:
            mid = n // 2
            for i in range(mid + 1, n):
                local[i] = need[i - 1] / local[i - 1]
            for i in range(mid - 1, -1, -1):
                local[i] = need[i] / local[i + 1]
        else:
            right = n // 2
            local[right - 1] = local[right] = math.sqrt(need[right - 1])
            for i in range(right + 1, n):
                local[i] = need[i - 1] / local[i - 1]
            for i in range(right - 2, -1, -1):
                local[i] = need[i] / local[i + 1]
        for j, m in zip(run, local, strict=True):
            if not m > 0.0 or not math.isfinite(m):
                raise LoftRefused(f"{label}: piece {j} needs a reparameterization factor of {m}")
            mu[j] = m
        k = run[-1] + 1
    return mu


def end_slopes(
    a: sec.Section | Sequence[Piece],
    b: sec.Section | Sequence[Piece],
    label: str,
    factors: Sequence[float] | None = None,
    share: Sequence[float] | None = None,
) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[float, float], ...]]:
    """Each piece's reparameterization slopes at its two ends, on both stations (item 4). A piece's
    speed in v at an end is its own speed there, times its slope or Moebius factor, over its share.
    A corner piece keeps slopes (1, 1); a half side takes the neighboring corner piece's speed at the
    corner joint and meets the other half side at the geometric mean of their speeds at the side
    midpoint. A slope above 3 on an arc, a circle's half side, cannot be met without multiplying its
    degree, and is refused, naming the span and the piece. `factors` are the forward station's
    Moebius factors; the aft station's pieces keep their own parameter. `share` overrides item 1's
    averaged shares: a span from a point takes its neighbor's own proportions (item 10)."""
    pa = a if not isinstance(a, sec.Section) else span_pieces(a, b)[0]  # type: ignore[arg-type]
    pb = b if not isinstance(b, sec.Section) else span_pieces(a, b)[1]  # type: ignore[arg-type]
    share = list(share) if share is not None else shares(pa, pb)
    n = len(share)
    out = []
    for pieces, mu in ((pa, factors or [1.0] * n), (pb, [1.0] * n)):
        start = [piece_speed(p, 0) * m / w for p, m, w in zip(pieces, mu, share, strict=True)]
        end = [piece_speed(p, 1) / m / w for p, m, w in zip(pieces, mu, share, strict=True)]
        # A square corner's piece has zero length: collapsed to its point, it has no speed.
        square = [p.is_corner and piece_length(p) == 0.0 for p in pieces]
        moving = [min(a, b) for a, b, sq in zip(start, end, square, strict=True) if not sq]
        if min(moving) <= 0.0:
            k = int(np.argmin(np.where(square, np.inf, np.minimum(start, end))))
            raise LoftRefused(f"{label}: piece {k} has zero length, so no speed to match")
        slopes = []
        for k, p in enumerate(pieces):
            if p.is_corner:
                slopes.append((1.0, 1.0))
                continue
            prev, nxt = (k - 1) % n, (k + 1) % n
            own0, own1 = start[k], end[k]
            # Beside a square corner the section turns, so there is no speed to keep continuous:
            # the half side keeps its own there.
            if square[prev]:
                s0 = 1.0
            else:
                s0 = end[prev] / own0 if pieces[prev].is_corner else math.sqrt(end[prev] / own0)
            if square[nxt]:
                s1 = 1.0
            else:
                s1 = start[nxt] / own1 if pieces[nxt].is_corner else math.sqrt(start[nxt] / own1)
            if isinstance(p.segment, sec.Arc) and max(s0, s1) > CUBIC_SLOPE_LIMIT:
                raise LoftRefused(
                    f"{label}: piece {k}, a circle's half side, needs an end slope of "
                    f"{max(s0, s1):.3f}, above {CUBIC_SLOPE_LIMIT}: its reparameterization "
                    "would run backward"
                )
            slopes.append((s0, s1))
        out.append(tuple(slopes))
    return out[0], out[1]


def reparameterization(alpha: float, beta: float) -> np.ndarray:
    """Bernstein coefficients of a monotone polynomial r with r(0) = 0, r(1) = 1, r'(0) = alpha and
    r'(1) = beta (item 4): the cubic where both slopes are at most 3; above that, on a straight half
    side, the least degree k >= alpha + beta whose coefficients 0, alpha / k, ..., 1 - beta / k, 1
    rise evenly."""
    if max(alpha, beta) <= CUBIC_SLOPE_LIMIT:
        return np.array([0.0, alpha / 3, 1 - beta / 3, 1.0])
    k = max(4, math.ceil(alpha + beta))
    return np.concatenate([[0.0], np.linspace(alpha / k, 1 - beta / k, k - 1), [1.0]])


# ------------------------------------------------------------------------- one piece, one patch


@dataclass(frozen=True, slots=True)
class PieceTerms:
    """A station piece's position and its first and second derivatives along the body, in 3D, as
    homogeneous Bernstein numerators in v of one degree, over the weight `w`."""

    c: np.ndarray
    d: np.ndarray
    e: np.ndarray
    w: np.ndarray


def _form(seg: sec.Segment) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A whole segment's exact form in its own parameter: the homogeneous numerators of its point
    and its true outward normal in (y, z), over its weight."""
    if isinstance(seg, sec.Arc):
        poles, w = seg.rational_quadratic()
        num_p = poles * w[:, None]
        return num_p, (num_p - np.outer(w, seg.center)) / seg.radius_m, w
    if isinstance(seg, sec.Line):
        return np.array([seg.start, seg.end]), seg.normal(0.0)[None, :], np.ones(1)
    if isinstance(seg, sec.PHQuintic):
        # Over the polynomial speed s: the point P s / s, and the derivative turned outward, whose
        # length is s, over s (section 3.6).
        speed = seg.speed
        deriv = 5 * np.diff(seg.poles, axis=0)
        outward = np.column_stack([-deriv[:, 1], deriv[:, 0]])
        return bernstein_product(seg.poles, speed), outward, speed
    raise TypeError(f"the loft has no {type(seg).__name__} piece")


def _blend(values: tuple[float, float], spread: np.ndarray) -> np.ndarray:
    a, b = values
    if a == b:
        return np.array([a])
    return a + (b - a) * spread


def piece_terms(ss: SpanStation, piece: int) -> PieceTerms:
    """A piece's terms in its own parameter with the field on it, then reparameterized: by its
    polynomial on a half side, by its Moebius factor on a corner piece.

    The field's four coefficients are constant along a side; across a corner whose sides differ,
    each follows the quintic smoothstep in the corner spread's parameter psi, linear in the piece's
    own parameter, so the field there is rational of degree 5 more than the piece's own form
    (section 3.3)."""
    st = ss.station
    p = ss.pieces[piece]
    sharp = next((x for x in ss.sharp if x.segment is p.segment), None)
    if sharp is not None:
        # A square corner's piece, collapsed to its point, takes the one shared direction along
        # its whole length (section 3.3).
        point = np.array(
            [[st.x_m, sharp.segment.center[0] + st.y_m, sharp.segment.center[1] + st.z_m]]
        )
        return _reparameterized(ss, piece, point, sharp.d[None, :], sharp.e[None, :], np.ones(1))
    num_p, num_n, w = _form(p.segment)
    if (p.t0, p.t1) != (0.0, 1.0):
        num_p, num_n, w = (subdivide(x, p.t0, p.t1) for x in (num_p, num_n, w))
    if ss.is_point:
        c, d, e, w = _point_terms(ss, p, num_p, w)
        return _reparameterized(ss, piece, c, d, e, w)
    if ss.is_circle and len(set(ss.sides)) > 1:
        c, d, e, w = _differing_circle_terms(ss, p, num_p, num_n, w)
        return _reparameterized(ss, piece, c, d, e, w)
    first, second = (ss.sides[i] for i in p.sides)
    if p.psi is not None and first != second:
        spread = compose(QUINTIC_SPREAD, np.array(p.psi))
    else:
        spread = np.array([0.0])
    cp, cn, ep, en = (_blend((first.components[k], second.components[k]), spread) for k in range(4))
    axis = np.hstack([w[:, None], np.zeros((len(w), 2))])
    normal = np.hstack([np.zeros((len(num_n), 1)), num_n])
    offset = np.outer(w, [st.y_m, st.z_m])
    position = np.hstack(
        [elevate(st.x_m * w, len(num_p) - 1)[:, None], num_p + elevate(offset, len(num_p) - 1)]
    )
    d = ss.scale_m * _sum(bernstein_product(cp, axis), bernstein_product(cn, normal))
    e = ss.scale_m * _sum(bernstein_product(ep, axis), bernstein_product(en, normal))
    extra = next((x for x in ss.added if x.segment is p.segment), None)
    if extra is not None:
        # A half side beside a square corner: the part the shared direction adds along it, linear
        # in its own parameter; a half side's weight is 1.
        along = np.array([0.0, *extra.tangent])
        d = _sum(d, np.outer(extra.tau, along))
        e = _sum(e, np.outer(extra.kappa, along))
    return _reparameterized(ss, piece, position, d, e, w)


def _reparameterized(
    ss: SpanStation, piece: int, c: np.ndarray, d: np.ndarray, e: np.ndarray, w: np.ndarray
) -> PieceTerms:
    """The piece's terms at a common degree, composed with its reparameterization: its polynomial
    on a half side, its Moebius factor on a corner piece (items 4 and 8)."""
    degree = max(len(x) - 1 for x in (c, d, e))
    c, d, e = (elevate(x, degree) for x in (c, d, e))
    slopes = ss.end_slopes[piece] if ss.end_slopes else (1.0, 1.0)
    factor = ss.factors[piece] if ss.factors else 1.0
    if slopes != (1.0, 1.0):
        r = reparameterization(*slopes)
        c, d, e, w = (compose(x, r) for x in (c, d, e, w))
    elif factor != 1.0:
        degree = max(len(x) - 1 for x in (c, w))
        c, d, e, w = (moebius(elevate(x, degree), factor) for x in (c, d, e, w))
    return PieceTerms(c, d, e, w)


#: The angle in (y, z) of each side's midpoint direction, in the order of `od.Side`. A section's
#: quarter q runs from side q's midpoint to side q + 1's, the way the section parameter increases.
SIDE_ANGLES_RAD = np.arctan2(SIDE_DIRECTIONS[:, 1], SIDE_DIRECTIONS[:, 0])


def _quarter_of(direction: Vec) -> tuple[int, float]:
    """The quarter a direction from a circle's center lies in, and the fraction of the quarter's
    turn it has made (0 at side q's midpoint, 1 at side q + 1's)."""
    angle = math.atan2(direction[1], direction[0])
    for q in range(4):
        # The section runs clockwise in (y, z).
        turned = (SIDE_ANGLES_RAD[q] - angle) % (2 * math.pi)
        if turned < math.pi / 2 + 1e-12:
            return q, min(1.0, turned / (math.pi / 2))
    raise AssertionError("a direction in no quarter")


def _differing_circle_terms(
    ss: SpanStation, p: Piece, num_p: np.ndarray, num_n: np.ndarray, w: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A circle piece's terms where the circle's sides' controls differ (item 7): each control
    coefficient spread across the whole quarter by the quintic smoothstep in the quarter's own
    parameter psi, the 90 degree arc's rational one. The piece keeps its own arc form, in which psi
    is a Moebius map N(t) / Dn(t) of the piece's own parameter, fixed by its ends and its middle; so
    the spread's numerator has degree 5 over Dn^5, which every term of the piece takes on."""
    seg = p.segment
    if not isinstance(seg, sec.Arc):
        raise AssertionError("a divided circle's piece that is not an arc")

    def direction(t: float) -> Vec:
        return bernstein_eval(num_p, t) / float(bernstein_eval(w, t)) - seg.center

    # The quarter is the piece's middle's: an end on a side's midpoint belongs to two quarters.
    q, _ = _quarter_of(direction(0.5))

    def psi_at(t: float) -> float:
        d = direction(t)
        turned = (SIDE_ANGLES_RAD[q] - math.atan2(d[1], d[0])) % (2 * math.pi)
        if turned > 1.5 * math.pi:  # just short of the quarter's start, by rounding
            turned -= 2 * math.pi
        fraction = min(1.0, max(0.0, turned / (math.pi / 2)))
        return _rational_turn_param(math.pi / 2, fraction)

    psi0, psi_mid, psi1 = psi_at(0.0), psi_at(0.5), psi_at(1.0)
    mu = (psi_mid - psi0) / (psi1 - psi_mid)
    numer = np.array([psi0, mu * psi1])  # N(t), Bernstein degree 1
    denom = np.array([1.0, mu])  # Dn(t)

    def power(c: np.ndarray, k: int) -> np.ndarray:
        out = np.array([1.0])
        for _ in range(k):
            out = bernstein_product(out, c)
        return out

    rest = denom - numer  # Dn - N
    spread = np.zeros(6)
    for i, coeff in enumerate(QUINTIC_SPREAD):
        if coeff:
            spread = spread + coeff * math.comb(5, i) * bernstein_product(
                power(numer, i), power(rest, 5 - i)
            )
    denom5 = power(denom, 5)
    first, second = ss.sides[q], ss.sides[(q + 1) % 4]
    coeffs = [
        first.components[k] * denom5 + (second.components[k] - first.components[k]) * spread
        for k in range(4)
    ]
    st = ss.station
    axis = np.hstack([w[:, None], np.zeros((len(w), 2))])
    normal = np.hstack([np.zeros((len(num_n), 1)), num_n])
    offset = np.outer(w, [st.y_m, st.z_m])
    position = np.hstack(
        [elevate(st.x_m * w, len(num_p) - 1)[:, None], num_p + elevate(offset, len(num_p) - 1)]
    )
    position = bernstein_product(denom5, position)
    cp, cn, ep, en = coeffs
    d = ss.scale_m * _sum(bernstein_product(cp, axis), bernstein_product(cn, normal))
    e = ss.scale_m * _sum(bernstein_product(ep, axis), bernstein_product(en, normal))
    return position, d, e, bernstein_product(denom5, w)


def _quarter_sides(direction: Vec) -> tuple[int, int]:
    """The two sides bounding the quarter a direction from the center lies in: those whose outward
    directions it is closest to."""
    order = np.argsort(-(SIDE_DIRECTIONS @ direction))
    return int(order[0]), int(order[1])


def _point_terms(
    ss: SpanStation, p: Piece, num_c: np.ndarray, wc: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A point's terms on one piece of its unit circle, over the circle's weight squared (item 10):
    the point itself, and the differential ellipse stretched by the quarter's two sides' controls,
    the parts along the axis blended by the squared components of the circle's point along those
    sides' directions."""
    st = ss.station
    mid = bernstein_eval(num_c, 0.5) / float(bernstein_eval(wc, 0.5))
    wp = bernstein_product(wc, wc)
    axial_d = np.zeros(len(wp))
    axial_e = np.zeros(len(wp))
    across_d = np.zeros((len(wp), 2))
    across_e = np.zeros((len(wp), 2))
    for side in _quarter_sides(mid):
        direction = SIDE_DIRECTIONS[side]
        along = num_c @ direction
        sq = bernstein_product(along, along)
        lat = np.outer(bernstein_product(along, wc), direction)
        cp, cn, ep, en = ss.sides[side].components
        axial_d, axial_e = axial_d + cp * sq, axial_e + ep * sq
        across_d, across_e = across_d + cn * lat, across_e + en * lat
    position = np.outer(wp, [st.x_m, st.y_m, st.z_m])
    d = ss.scale_m * np.column_stack([axial_d, across_d])
    e = ss.scale_m * np.column_stack([axial_e, across_e])
    return position, d, e, wp


def span_patch(a: SpanStation, b: SpanStation, piece: int) -> tuple[np.ndarray, np.ndarray]:
    """One piece of the quintic span, exactly: poles 6 x (M + 1) x 3 in m, the first index along
    the body, and weights 6 x (M + 1). The quintic's Bezier poles in s are C_a, C_a + D_a / 5,
    C_a + 2 D_a / 5 + E_a / 20 and their mirror at b (section 2.4, step 7); over the common
    denominator w_a w_b each is a polynomial in v."""
    ta, tb = piece_terms(a, piece), piece_terms(b, piece)
    ca, da, ea = (bernstein_product(x, tb.w) for x in (ta.c, ta.d, ta.e))
    cb, db, eb = (bernstein_product(x, ta.w) for x in (tb.c, tb.d, tb.e))
    den = bernstein_product(ta.w, tb.w)
    degree = max(len(x) - 1 for x in (ca, cb, den))
    ca, da, ea, cb, db, eb = (elevate(x, degree) for x in (ca, da, ea, cb, db, eb))
    den = elevate(den, degree)
    rows = [ca, ca + da / 5, ca + 2 * da / 5 + ea / 20, cb - 2 * db / 5 + eb / 20, cb - db / 5, cb]
    return np.array([r / den[:, None] for r in rows]), np.tile(den, (6, 1))


# --------------------------------------------------------------------------- the symmetry cell


def station_point(ss: SpanStation, piece: int, f: float) -> Vec:
    """The station's point in (y, z), about the body axis, at v fraction `f` of the piece, from its
    exact rational form: independent of the field."""
    terms = piece_terms(ss, piece)
    hom = bernstein_eval(terms.c, f)
    return hom[1:] / float(bernstein_eval(terms.w, f))


def _plane_values(
    ss: SpanStation, piece: int, f: float, normals: Sequence[Vec], cache: dict
) -> Vec:
    if ss.is_point:
        # A point has no extent; where the mirror planes cross it is where they cross its unit
        # circle, the directions its derivatives take.
        yz = _circle_point(ss, piece, f)
        return np.array([n[1] * yz[0] + n[2] * yz[1] for n in normals])
    key = (id(ss), piece)
    if key not in cache:
        cache[key] = piece_terms(ss, piece)
    terms = cache[key]
    yz = bernstein_eval(terms.c, f)[1:] / float(bernstein_eval(terms.w, f))
    return np.array([n[1] * yz[0] + n[2] * yz[1] for n in normals])


def _circle_point(ss: SpanStation, piece: int, f: float) -> Vec:
    """A point station's unit circle at v fraction `f` of the piece, about its center."""
    seg = ss.pieces[piece].segment
    return seg.point(_arc_angle_fraction(seg, own_parameter(ss, piece, f))) - seg.center


def _breakpoints(ss: SpanStation, piece: int, normals: Sequence[Vec], cache: dict) -> list[float]:
    grid = np.linspace(0.0, 1.0, CROSSING_SAMPLES + 1)
    values = np.array([_plane_values(ss, piece, float(f), normals, cache) for f in grid])
    out = {0.0, 1.0}
    for j in range(len(normals)):
        col = values[:, j]
        for i, v in enumerate(col):
            if abs(v) < ON_PLANE_M:
                out.add(float(grid[i]))
        for i in range(CROSSING_SAMPLES):
            if col[i] * col[i + 1] < 0 and min(abs(col[i]), abs(col[i + 1])) >= ON_PLANE_M:
                lo, hi = float(grid[i]), float(grid[i + 1])
                sign_lo = math.copysign(1.0, col[i])
                for _ in range(BISECTION_STEPS):
                    mid = (lo + hi) / 2
                    value = _plane_values(ss, piece, mid, normals, cache)[j]
                    if math.copysign(1.0, value) == sign_lo:
                        lo = mid
                    else:
                        hi = mid
                out.add((lo + hi) / 2)
    return sorted(out)


def cell_ranges(
    a: SpanStation, b: SpanStation, normals: Sequence[Vec], label: str
) -> list[tuple[int, float, float]]:
    """The pieces inside the symmetry cell, each with the range of v inside it, from where the
    mirror planes cross both stations. Both stations must be crossed at the same v; one that is not
    symmetric about a plane would not be, and the span is refused."""
    signs = [math.copysign(1.0, float(n[1:] @ CELL_REFERENCE)) for n in normals]
    oriented = [s * n for s, n in zip(signs, normals, strict=True)]
    out: list[tuple[int, float, float]] = []
    cache: dict = {}
    for piece in range(len(a.pieces)):
        ba, bb = _breakpoints(a, piece, oriented, cache), _breakpoints(b, piece, oriented, cache)
        if len(ba) != len(bb) or max(abs(x - y) for x, y in zip(ba, bb, strict=True)) > 1e-9:
            raise LoftRefused(
                f"{label}: the mirror planes cross piece {piece} of its two stations at different v"
            )
        for lo, hi in zip(ba, ba[1:], strict=False):
            if all(_plane_values(a, piece, (lo + hi) / 2, oriented, cache) > ON_PLANE_M):
                if out and out[-1][0] == piece and out[-1][2] == lo:
                    out[-1] = (piece, out[-1][1], hi)
                else:
                    out.append((piece, lo, hi))
    return out


# ----------------------------------------------------------------------------- sharp points


#: Two sides' parts of a derivative that must agree at a square corner agree within this, relative
#: to the station's length scale.
SAME_PART = 1e-12


def sharp_points(
    definition: od.Segment,
    st: od.Station,
    section: sec.Section,
    sides: tuple[SideControl, ...],
    scale_m: float,
    label: str,
) -> tuple[tuple[SideControl, ...], tuple[SharpPoint, ...], tuple[SideAddition, ...], list[str]]:
    """A station's square corners (section 3.3; oml_loft.md section 4.5): every side joined to
    another through one takes their mean speed along the body by scaling its strength, each change
    reported; at each, both sides take the one first and second derivative whose part along each
    side's normal is that side's own; and the part this adds along each side is spread along it
    linearly in its length, from its value at one end to its value at the other, zero at an end that
    is not a square corner.

    Refused, naming the station: a square corner on a mirror plane, which cannot meet the plane
    square (section 3.4 item 3); and two sides whose second derivatives along the body differ at a
    square corner, which no one second derivative can give both (OQ-DES-OML71)."""
    if not section.segments or all(
        isinstance(g, sec.Arc) and g.radius_m > 0 for g in section.segments
    ):
        return sides, (), (), []
    quarters = _quarters(section)
    square = [len(q) == 3 and is_square_corner(q[1]) for q in quarters]
    if not any(square):
        return sides, (), (), []
    for q, quarter in enumerate(quarters):
        if not square[q]:
            continue
        corner = quarter[1].center + np.array([st.y_m, st.z_m])
        for plane in definition.mirror_planes:
            if abs(plane.normal[1] * corner[0] + plane.normal[2] * corner[1]) <= ON_PLANE_M:
                raise LoftRefused(
                    f"{label}: station {st.name!r} has a square corner on mirror plane "
                    f"{plane.name!r}, which it cannot meet square (oml.md section 3.4 item 3)"
                )
    # Equal speeds along the body: the sides joined through square corners, by union.
    group = list(range(4))

    def root(k: int) -> int:
        while group[k] != k:
            k = group[k]
        return k

    for q in range(4):
        if square[q]:
            group[root((q + 1) % 4)] = root(q)
    out = list(sides)
    notes = []
    for r in {root(k) for k in range(4)}:
        members = [k for k in range(4) if root(k) == r]
        if len(members) < 2:
            continue
        speeds = [sides[k].strength * math.cos(sides[k].angle_rad) for k in members]
        mean = sum(speeds) / len(speeds)
        for k, a in zip(members, speeds, strict=True):
            if abs(a - mean) <= SAME_PART * abs(mean):
                continue
            if a == 0.0:
                raise LoftRefused(
                    f"{label}: station {st.name!r}'s {_SIDES[k].value} side leaves square to the "
                    "body, so no strength gives it its square corners' speed along the body"
                )
            c = sides[k]
            out[k] = SideControl(c.angle_rad, c.strength * mean / a, c.curvature)
            notes.append(
                f"{label}: at station {st.name!r} the {_SIDES[k].value} side takes strength "
                f"{out[k].strength:.6g} for {c.strength:.6g}, so that the sides its square corners "
                "join leave at one speed along the body (oml.md section 3.3)"
            )
    # The one first and second derivative at each square corner.
    sharp = []
    tau_at: dict[tuple[int, int], tuple[float, float]] = {}
    for q, quarter in enumerate(quarters):
        if not square[q]:
            continue
        first, after = quarter[0], quarter[-1]
        a_side, b_side = q, (q + 1) % 4
        ca, cb = (scale_m * out[k].components for k in (a_side, b_side))
        na, nb = first.normal(1.0), after.normal(0.0)
        c = float(na @ nb)

        def solve(x: float, y: float, na=na, nb=nb, c=c) -> Vec:
            return (x - c * y) / (1 - c * c) * na + (y - c * x) / (1 - c * c) * nb

        if abs(ca[2] - cb[2]) > SAME_PART * scale_m:
            raise LoftRefused(
                f"{label}: station {st.name!r}'s {_SIDES[a_side].value} and "
                f"{_SIDES[b_side].value} sides' second derivatives along the body differ at "
                "their square corner, which no one second derivative can give both "
                "(OQ-DES-OML71)"
            )
        pv, qv = solve(ca[1], cb[1]), solve(ca[3], cb[3])
        sharp.append(SharpPoint(quarter[1], np.array([ca[0], *pv]), np.array([ca[2], *qv])))
        tau_at[(a_side, 1)] = (float(pv @ first.direction), float(qv @ first.direction))
        tau_at[(b_side, 0)] = (float(pv @ after.direction), float(qv @ after.direction))
    added = []
    for k in range(4):
        start, end = tau_at.get((k, 0), (0.0, 0.0)), tau_at.get((k, 1), (0.0, 0.0))
        if start == end == (0.0, 0.0):
            continue
        before, here = quarters[k - 1][-1], quarters[k][0]
        total = before.length_m + here.length_m
        fr = before.length_m / total
        mid = tuple(s0 + (s1 - s0) * fr for s0, s1 in zip(start, end, strict=True))
        for g, lo, hi in ((before, start, mid), (here, mid, end)):
            if isinstance(g, sec.Line):
                added.append(SideAddition(g, g.direction, (lo[0], hi[0]), (lo[1], hi[1])))
    return tuple(out), tuple(sharp), tuple(added), notes


# ------------------------------------------------------------------------------------ the loft


@dataclass(frozen=True, slots=True)
class Patch:
    """One exact rational Bezier patch of the loft: span `span`, piece `piece`, the part of the
    piece's v from `v_range[0]` to `v_range[1]` mapped to [0, 1]. Poles (6 x (M + 1) x 3, m), the
    first index along the body, and weights (6 x (M + 1))."""

    span: int
    piece: int
    v_range: tuple[float, float]
    poles: np.ndarray
    weights: np.ndarray

    @property
    def degrees(self) -> tuple[int, int]:
        """Its degree along the body and around it."""
        return self.poles.shape[0] - 1, self.poles.shape[1] - 1


@dataclass(frozen=True, slots=True)
class Span:
    """One span laid out: its two stations, ready to build, and the label refusals name it by."""

    index: int
    a: SpanStation
    b: SpanStation
    label: str
    notes: tuple[str, ...] = ()


def layout(definition: od.Segment, i: int) -> Span:
    """Span i of the definition, laid out by the decided rules, or refused naming it."""
    a, b = definition.stations[i], definition.stations[i + 1]
    label = _span_label(a, b)
    sa, sb = span_sections(definition, i)
    pa, pb = span_pieces(sa, sb)
    sides_a = _controls(a, od.Direction.NEXT, label)
    sides_b = _controls(b, od.Direction.PREVIOUS, label)
    scale_a, scale_b = length_scale_m(definition, i), length_scale_m(definition, i + 1)
    sides_a, sharp_a, added_a, notes_a = sharp_points(definition, a, sa, sides_a, scale_a, label)
    sides_b, sharp_b, added_b, notes_b = sharp_points(definition, b, sb, sides_b, scale_b, label)
    circles = [isinstance(st.section, od.Circle) for st in (a, b)]
    for st, sides, circle in ((a, sides_a, circles[0]), (b, sides_b, circles[1])):
        if circle and len(set(sides)) > 1:
            if all(circles):
                raise LoftRefused(
                    f"{label}: both stations are circles and {st.name!r}'s sides' controls "
                    "differ, which no patch within the degree limit can hold (item 7)"
                )
            continue
    points = [isinstance(st.section, od.Point) for st in (a, b)]
    share = None
    if any(points):
        # A point has no length: each piece's share is the neighbor's own proportion (item 10).
        neighbor = pb if points[0] else pa
        share = shares(neighbor, neighbor)
    factors = corner_factors(pa, pb, label)
    slopes_a, slopes_b = end_slopes(pa, pb, label, factors, share)
    return Span(
        i,
        SpanStation(
            a,
            sa,
            pa,
            sides_a,
            scale_a,
            circles[0],
            slopes_a,
            tuple(factors),
            points[0],
            sharp_a,
            added_a,
        ),
        SpanStation(
            b,
            sb,
            pb,
            sides_b,
            scale_b,
            circles[1],
            slopes_b,
            (),
            points[1],
            sharp_b,
            added_b,
        ),
        label,
        tuple(notes_a + notes_b),
    )


def mirror_normals(definition: od.Segment) -> list[Vec]:
    return [np.array(p.normal) for p in definition.mirror_planes]


def span_patches(definition: od.Segment, i: int) -> list[Patch]:
    """Every patch of span i inside the symmetry cell, each piece cut exactly where the cell's
    boundary crosses it. Refused, naming the span, where a patch would exceed FreeCAD's degree."""
    span = layout(definition, i)
    ranges = cell_ranges(span.a, span.b, mirror_normals(definition), span.label)
    out = []
    whole: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for piece, lo, hi in ranges:
        if piece not in whole:
            whole[piece] = span_patch(span.a, span.b, piece)
        poles, weights = whole[piece]
        hom = np.concatenate([poles * weights[..., None], weights[..., None]], axis=2)
        cut = np.array([subdivide(row, lo, hi) for row in hom])
        patch = Patch(i, piece, (lo, hi), cut[..., :3] / cut[..., 3:], cut[..., 3])
        if max(patch.degrees) > MAX_DEGREE:
            raise LoftRefused(
                f"{span.label}: piece {piece}'s patch has degree {patch.degrees}, above "
                f"FreeCAD's {MAX_DEGREE}"
            )
        out.append(patch)
    return out


def loft(definition: od.Segment) -> list[Patch]:
    """Every patch of every span inside the symmetry cell."""
    return [p for i in range(len(definition.stations) - 1) for p in span_patches(definition, i)]


# ------------------------------------------------------------------- evaluating, for checking


def patch_point(patch: Patch, s: float, f: float) -> Vec:
    """The patch's point at s along the body and f of its v range, from its rational form."""
    hom = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], axis=2)
    row = bernstein_eval(hom, s)
    p = bernstein_eval(row, f)
    return p[:3] / p[3]


def _bernstein_derivative_eval(c: np.ndarray, t: float) -> np.ndarray:
    """The derivative in t of the Bernstein polynomial with coefficients `c` along axis 0."""
    n = len(c) - 1
    if n == 0:
        return np.zeros_like(c[0])
    return n * bernstein_eval(c[1:] - c[:-1], t)


def patch_normal(patch: Patch, s: float, f: float) -> Vec:
    """The patch's unit normal at (s, f), from its exact first derivatives by the quotient rule on
    its homogeneous form. Its sign follows the patch's parameters, not the body's outside, and it
    is undefined on an edge the patch collapses to a point."""
    hom = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], axis=2)
    h = bernstein_eval(bernstein_eval(hom, s), f)
    hs = bernstein_eval(_bernstein_derivative_eval(hom, s), f)
    hf = _bernstein_derivative_eval(bernstein_eval(hom, s), f)
    p = h[:3] / h[3]
    ps = (hs[:3] - p * hs[3]) / h[3]
    pf = (hf[:3] - p * hf[3]) / h[3]
    n = np.cross(ps, pf)
    return n / np.linalg.norm(n)


def own_parameter(ss: SpanStation, piece: int, f: float) -> float:
    """The piece's segment's own parameter at v fraction `f`: its reparameterization, then its part
    of the segment."""
    p = ss.pieces[piece]
    slopes = ss.end_slopes[piece] if ss.end_slopes else (1.0, 1.0)
    factor = ss.factors[piece] if ss.factors else 1.0
    if slopes != (1.0, 1.0):
        t = float(bernstein_eval(reparameterization(*slopes), f))
    else:
        t = factor * f / ((1.0 - f) + factor * f)
    return p.t0 + (p.t1 - p.t0) * t


def _arc_angle_fraction(seg: sec.Arc, t: float) -> float:
    """The fraction of an arc's angle at its symmetric rational quadratic's own parameter t, the
    inverse of `_rational_turn_param`, computed from the quadratic itself."""
    half = abs(seg.turn_rad) / 2
    w = math.cos(half)
    b0, b1, b2 = (1 - t) ** 2, 2 * t * (1 - t) * w, t * t
    x = (b0 + b2) * math.cos(half) + b1 / math.cos(half)
    y = (b2 - b0) * math.sin(half)
    return (math.atan2(y, x) + half) / (2 * half)


def defining_point(span: Span, piece: int, s: float, f: float) -> Vec:
    """The span's point by its definition, evaluated directly rather than through the patch: each
    station's point and true normal from its segment (an arc by trigonometry, a transition by its
    Bezier and derivative), the controls blended by `definition.corner_spread`, combined by the
    quintic Hermite basis (section 2.4, step 7)."""
    h = np.array(
        [
            1 - 10 * s**3 + 15 * s**4 - 6 * s**5,
            s - 6 * s**3 + 8 * s**4 - 3 * s**5,
            0.5 * (s**2 - 3 * s**3 + 3 * s**4 - s**5),
            0.5 * (s**3 - 2 * s**4 + s**5),
            -4 * s**3 + 7 * s**4 - 3 * s**5,
            10 * s**3 - 15 * s**4 + 6 * s**5,
        ]
    )
    out = np.zeros(3)
    for ss, hc, hd, he in ((span.a, h[0], h[1], h[2]), (span.b, h[5], h[4], h[3])):
        p = ss.pieces[piece]
        seg = p.segment
        t = own_parameter(ss, piece, f)
        st = ss.station
        if ss.is_point:
            q = _circle_point(ss, piece, f)
            dd = np.zeros(3)
            ee = np.zeros(3)
            for side in _quarter_sides(q):
                direction = SIDE_DIRECTIONS[side]
                along = float(q @ direction)
                cp, cn, ep, en = ss.sides[side].components
                dd += cp * along**2 * AXIS + cn * along * np.array([0.0, *direction])
                ee += ep * along**2 * AXIS + en * along * np.array([0.0, *direction])
            c3 = np.array([st.x_m, st.y_m, st.z_m])
            out += hc * c3 + ss.scale_m * (hd * dd + he * ee)
            continue
        sharp = next((x for x in ss.sharp if x.segment is seg), None)
        if sharp is not None:
            c3 = np.array([st.x_m, seg.center[0] + st.y_m, seg.center[1] + st.z_m])
            out += hc * c3 + hd * sharp.d + he * sharp.e
            continue
        g = _arc_angle_fraction(seg, t) if isinstance(seg, sec.Arc) else t
        point, n = seg.point(g), seg.normal(g)
        first, second = (ss.sides[i] for i in p.sides)
        if ss.is_circle and len(set(ss.sides)) > 1:
            q, fraction = _quarter_of(point - seg.center)
            psi = _rational_turn_param(math.pi / 2, fraction)
            first, second = ss.sides[q], ss.sides[(q + 1) % 4]
            g = od.corner_spread(min(1.0, max(0.0, psi)))
            cp, cn, ep, en = (1 - g) * first.components + g * second.components
            n3 = np.array([0.0, n[0], n[1]])
            c3 = np.array([st.x_m, point[0] + st.y_m, point[1] + st.z_m])
            out += hc * c3 + ss.scale_m * (hd * (cp * AXIS + cn * n3) + he * (ep * AXIS + en * n3))
            continue
        if p.psi is not None:
            local = (t - p.t0) / (p.t1 - p.t0)
            psi = p.psi[0] + (p.psi[1] - p.psi[0]) * local
            spread = od.corner_spread(min(1.0, max(0.0, psi)))
        else:
            spread = 0.0
        cp, cn, ep, en = (1 - spread) * first.components + spread * second.components
        n3 = np.array([0.0, n[0], n[1]])
        c3 = np.array([st.x_m, point[0] + st.y_m, point[1] + st.z_m])
        out += hc * c3 + ss.scale_m * (hd * (cp * AXIS + cn * n3) + he * (ep * AXIS + en * n3))
        extra = next((x for x in ss.added if x.segment is seg), None)
        if extra is not None:
            along = np.array([0.0, *extra.tangent])
            tau = extra.tau[0] + (extra.tau[1] - extra.tau[0]) * t
            kappa = extra.kappa[0] + (extra.kappa[1] - extra.kappa[0]) * t
            out += (hd * tau + he * kappa) * along
    return out
