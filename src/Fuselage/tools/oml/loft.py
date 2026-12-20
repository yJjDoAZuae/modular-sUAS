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
outward normal and turned about it by the slew, its components blended across each corner by the quintic smoothstep in the corner's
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
in its neighbor's plane, written as the neighbor's flat closure instead (section 2.3).

A smooth section, an ellipse, has no straight sides or corners, and keeps its own parameter (item
13). A run with one takes its shares of v from that parameter: beside a rounded rectangle each of
its quarters is cut in the rectangle's proportions, and only the rectangle's straight sides are
reparameterized. Its outward normal is not a ratio of polynomials, so where a control is measured
from it, it is a quintic on each part of the piece (`normal_breaks`), and the patch is cut there.

A span that touches a free-form section (polygon, Hermite spline, Bezier spline), which has no sides
or corners, is laid out instead in OpenVSP's section parameter t (section 3.3; `oml.free_form`): both
its stations are cut at every boundary either has, and points of equal t are joined. Its pieces keep
their own parameters. A cubic segment's outward normal is not rational, so where a control is
measured from it, it is the turned derivative over a quintic equal to the speed to second order at
both ends. A blank station between such a span and an ordinary one has no one layout: its controls
are found at its sides' middles and set (`as_built`).

A control left blank is found, not refused (section 3.3, "How blank controls are found"). The spans
on either side of a station that leaves a derivative they share are one run. A run is solved whole,
each side by itself (`oml.lengthwise`), so each blank derivative is a fixed weighted sum of the run's
sections and set derivatives, an exact curve around the section; where a station's sides are solved
differently the results are blended as set controls are. For that the run has one layout: every
corner is cut at every joint any corner of the run has, and the shares of v are the run's. A span
whose stations set everything is a run of one, laid out from its own two stations.

A corner of radius zero is a corner piece of zero length, at which both sides take one shared
direction and curvature (section 3.3). Refused by name there: one on a mirror plane, one whose
sides' second derivatives differ along the body (OQ-DES-OML71). Where controls are blank the two
sides' derivatives there are the ones their solves find.
"""

from __future__ import annotations

import functools
import math
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import get_args

import numpy as np
from numpy.typing import NDArray

from oml import airfoil, symmetry
from oml import definition as od
from oml import free_form as ff
from oml import lengthwise as lw
from oml import placement as pl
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
#: An end slope this close to 1 is 1, its difference rounding.
SAME_SLOPE = 1e-12
#: A point this close to a mirror plane, in m, lies on it.
ON_PLANE_M = 1e-12
#: Two pieces' weights this close, relative to their first, are one denominator.
SAME_WEIGHT = 1e-13
#: A station's weight in a blank derivative below this is rounding, the weights being of order 1.
NO_WEIGHT = 1e-13
#: A surface runs backward along the body where it loses more than this, relative to the span's
#: fastest rate along the body; rounding alone stays well below it.
BACKWARD = 1e-9
#: How far a smooth section's quintic normal may be from its true unit normal (item 13), the samples
#: it is measured at on each part, and the halvings of a piece after which it is refused.
NORMAL_LIMIT = 1e-6
NORMAL_SAMPLES = 16
NORMAL_HALVINGS = 12
#: A cut this close to a mirror plane's, as a fraction of the piece, is on it.
SAME_CUT = 1e-9
#: Samples along a span and across each piece for the freedom report's distance.
FREEDOM_SAMPLES = (33, 5)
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


def bernstein_basis(n: int, f: np.ndarray) -> np.ndarray:
    """The Bernstein polynomials of degree n at each place in `f`, a row each."""
    return np.column_stack([math.comb(n, i) * f**i * (1 - f) ** (n - i) for i in range(n + 1)])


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
    """One side's controls toward a span: angle (rad), strength and curvature (dimensionless), and
    how far the slew turns the derivatives about the outward normal, toward the way the section
    parameter increases (rad): the slew as entered, negated on the bottom and left. `parts` holds
    which of the derivatives' parts are kept, those along the axis and the normal and the one along
    the outline, 1 or 0 each."""

    angle_rad: float
    strength: float
    curvature: float
    turn_rad: float = 0.0
    parts: tuple[float, float] = (1.0, 1.0)

    @property
    def components(self) -> Vec:
        """The derivatives' coefficients on the body axis, the normal and the outline's direction,
        the first's then the second's (section 3.3, "The slew")."""
        across, slid = self.parts
        ahead, aside = across * math.cos(self.turn_rad), slid * math.sin(self.turn_rad)
        level = self.strength * math.cos(self.angle_rad)
        bend = -self.curvature * math.sin(self.angle_rad)
        return np.array(
            [
                level * ahead,
                across * self.strength * math.sin(self.angle_rad),
                level * aside,
                bend * ahead,
                across * self.curvature * math.cos(self.angle_rad),
                bend * aside,
            ]
        )


@dataclass(frozen=True, slots=True)
class Piece:
    """One piece of a station in a span: the part of `segment`'s own parameter from `t0` to `t1`,
    the sides its two ends belong to, and, on a corner, the corner spread's parameter psi at its two
    ends (None on a half side). `quarter` is the one of the four it is in, from the right side's
    middle to the bottom's and so on, unless the span is laid out in t. `psi` is linear in the piece's own parameter between them, or where
    `psi_middle` gives its value at the piece's middle, the rational-linear map through the three."""

    segment: sec.Segment
    t0: float
    t1: float
    sides: tuple[int, int]
    psi: tuple[float, float] | None
    psi_middle: float | None = None
    quarter: int = 0

    @property
    def is_corner(self) -> bool:
        return self.psi is not None


@dataclass(frozen=True, slots=True)
class SpanStation:
    """One end of a span: its definition station, its section divided for the span (`section`, the
    whole segments, and `pieces`, which may cut a corner's segments), its controls toward the span
    by side (right, bottom, left, top), its length scale, and each piece's reparameterization: the
    end slopes of a half side's polynomial, (1, 1) on a corner, and the Moebius factor of a corner
    piece, 1 where it keeps its own parameter. Where a derivative is solved, `paces` scales each
    side's first one, so that the sides its square corners join leave at one speed. `t` holds the
    pieces' boundaries in OpenVSP's section parameter where the span is laid out in it, because it
    touches a free-form station; it is empty in every other span."""

    station: od.Station
    section: sec.Section
    pieces: tuple[Piece, ...]
    sides: tuple[SideControl, ...]
    scale_m: float
    is_circle: bool
    end_slopes: tuple[tuple[float, float], ...] = ()
    factors: tuple[float, ...] = ()
    is_point: bool = False
    sharp: tuple[SharpPoint, ...] = ()
    added: tuple[SideAddition, ...] = ()
    solved: Solved | None = None
    paces: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0)
    t: tuple[float, ...] = ()
    #: The least degree of a steep half side's polynomial, the same at every station of its run.
    side_degree: int = 0
    #: The part of each piece, in fractions of it, that its terms are given on.
    window: tuple[float, float] = (0.0, 1.0)


@dataclass(frozen=True, slots=True)
class Solved:
    """Where a station leaves a derivative toward the span blank: its run, and how its derivatives
    toward the span are made from the run's sections and set derivatives.

    `run` holds every station of the run twice, as laid out toward its previous and its next span
    (None where the run has no span there), each with the controls it sets and zeros for the ones
    it leaves blank. `rows` holds, per side, the weights of the first and the second derivative on
    the run's points and set values, as `lengthwise.weights` orders them."""

    run: tuple[tuple[SpanStation | None, SpanStation | None], ...]
    rows: tuple[np.ndarray, ...]
    #: The move that takes each station of the run from where it is laid out to where it sits from
    #: this one, so that what is found is in this station's own frame. Empty where every station
    #: sits where it is laid out, as in a fuselage with none turned (section 3.11).
    moves: tuple[pl.Placement, ...] = ()
    cache: dict = field(default_factory=dict, compare=False, repr=False)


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
    """What a segment beside a sharp point adds to its derivatives along the body: `tau` to the
    first and `kappa` to the second, each along the segment's own direction and linear in its own
    parameter from its start to its end (m). `tangent` is a straight segment's direction; a curved
    one's turns along it, and is its outward normal as the loft holds it, turned a quarter turn."""

    segment: sec.Segment
    tangent: Vec | None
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
    if isinstance(s, od.Airfoil):
        return s.chord_m / 2, airfoil.height_m(s) / 2
    return s.width_m / 2, s.height_m / 2


def length_scale_m(definition: od.Segment, i: int) -> float:
    """Station i's length scale (section 2.4, step 4): the shorter of its distances to its
    neighbors, each counting the move of the center and the larger change in half width or half
    height, floored at 1e-4 m. Confirmed against OpenVSP's surface by the replica it comes from
    (`vsp_loft_replica.loft_scale_m`)."""
    return stations_length_scale_m(definition.stations, i)


def stations_length_scale_m(st: Sequence[od.Station], i: int) -> float:
    """`length_scale_m` on a run of stations not yet made a definition, as an import builds it."""
    return min(span_length_m(st[i], st[j]) for j in (i - 1, i + 1) if 0 <= j < len(st))


def span_length_m(a: od.Station, b: od.Station) -> float:
    """How long a span counts as: the move of the section's center combined with the larger change
    in half width or half height, floored at 1e-4 m. A station's length scale is the shorter of its
    spans', and a run's spans are weighed by it where controls are blank (OQ-DES-OML32)."""
    (aw, ah), (bw, bh) = extent(a), extent(b)
    move = (b.x_m - a.x_m) ** 2 + (b.y_m - a.y_m) ** 2 + (b.z_m - a.z_m) ** 2
    return max(math.sqrt(move + max((bw - aw) ** 2, (bh - ah) ** 2)), LOFT_SCALE_MIN_M)


def _span_label(a: od.Station, b: od.Station) -> str:
    return f"span {a.name!r} to {b.name!r}"


@dataclass(frozen=True, slots=True)
class Given:
    """A station's controls toward one neighbor, by side: their values, zero where blank, and
    whether each side sets its direction and its curvature. A curvature set where the direction is
    blank bends along the outward normal, which the zero angle says (OQ-DES-OML33)."""

    sides: tuple[SideControl, ...]
    direction: tuple[bool, ...]
    curvature: tuple[bool, ...]

    @property
    def whole(self) -> bool:
        return all(self.direction) and all(self.curvature)


def given_controls(st: od.Station, toward: od.Direction) -> Given:
    """The station's controls toward one neighbor."""
    out = []
    controls = [st.controls[toward][side] for side in od.Side]
    for sign, c in zip(symmetry.SLEW_SIGN, controls, strict=True):
        strength = od.DEFAULT_STRENGTH if c.strength is None else c.strength
        out.append(
            SideControl(
                0.0 if c.angle_rad is None else c.angle_rad,
                0.0 if c.angle_rad is None else strength,
                0.0 if c.curvature is None else c.curvature,
                sign * c.slew_rad if c.slew_rad else 0.0,
            )
        )
    return Given(
        tuple(out),
        tuple(c.angle_rad is not None for c in controls),
        tuple(c.curvature is not None for c in controls),
    )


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
    turning as given and each corner the arc between them."""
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
        if inner * sign < 0.0 or min(before, after) < 0.0:
            raise ValueError("no half side's arc, and no corner's, may turn back")
        out += [
            _arc(corner.center, radius, first, b),
            _arc(corner.center, radius, first + b, inner),
            _arc(corner.center, radius, first + corner.turn_rad - a, a),
        ]
    return sec.Section(tuple(out))


def circle_layout(
    definition: od.Segment, first: int, last: int | None = None
) -> list[tuple[float, float]]:
    """The half-side turns every circle of a run of spans takes, from station `first` to `last`,
    the span after `first` by default (items 2 and 3): the layout of the rounded rectangle nearest
    the run along the body, so its own where it has one, the forward one where two are equally near,
    or three equal arcs per quarter where the body has none. A spiral-transition rounded rectangle
    counts as a rounded rectangle."""
    st = definition.stations
    x0, x1 = st[first].x_m, st[first + 1 if last is None else last].x_m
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
    segments meeting with one direction are a side's two halves, at its midpoint. A smooth section
    whose quarters hold several segments has no corners of this kind."""
    segs = list(section.segments)
    if not segs or section.parts or all(isinstance(g, sec.Arc) for g in segs):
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


def _refuse_point_span(a: od.Station, b: od.Station, label: str) -> None:
    """Refuse a span between two points, and one to a point lying flat in its neighbor's plane."""
    points = [isinstance(st.section, od.Point) for st in (a, b)]
    if all(points):
        raise LoftRefused(f"{label}: a span between two points has no section to loft")
    if any(points):
        point, neighbor = (a, b) if points[0] else (b, a)
        toward = od.Direction.NEXT if points[0] else od.Direction.PREVIOUS
        if od.is_flat_point_end(point, neighbor, toward):
            raise LoftRefused(
                f"{label}: point {point.name!r} lies flat in the plane of {neighbor.name!r}, "
                "which lofted folds; write it as the neighbor's flat closure (oml.md section "
                "2.3)"
            )


def run_sections(definition: od.Segment, first: int, last: int) -> tuple[sec.Section, ...]:
    """The stations of the run of spans from `first` to `last`, built, every circle divided as the
    run requires. A point is its unit circle, divided as a circle there would be (item 10)."""
    stations = definition.stations[first : last + 1]
    for a, b in zip(stations, stations[1:], strict=False):
        _refuse_point_span(a, b, _span_label(a, b))
    built = [
        None
        if isinstance(st.section, od.Circle | od.Point)
        else _built(st, _span_label(*stations[max(k - 1, 0) : max(k - 1, 0) + 2]))
        for k, st in enumerate(stations)
    ]
    if None not in built:
        return tuple(x for x in built if x is not None)
    if all(x is None for x in built) and _sides_differ(definition, first, last):
        # Among circles and points the layout changes no surface, and equal arcs need no
        # reparameterization, which would multiply the spread's degree (item 7).
        turns = [(EQUAL_SIDE_TURN_RAD, EQUAL_SIDE_TURN_RAD)] * 4
    else:
        turns = circle_layout(definition, first, last)
    out = []
    for st, section in zip(stations, built, strict=True):
        if section is not None:
            out.append(section)
        else:
            diameter = st.section.diameter_m if isinstance(st.section, od.Circle) else 2.0
            out.append(divided_circle(diameter, turns))
    return tuple(out)


def _sides_differ(definition: od.Segment, first: int, last: int) -> bool:
    """Whether any station of a run sets its four sides differently, toward a neighbor in it."""
    towards = [(k, od.Direction.NEXT) for k in range(first, last)]
    towards += [(k, od.Direction.PREVIOUS) for k in range(first + 1, last + 1)]
    for k, toward in towards:
        given = given_controls(definition.stations[k], toward)
        if any(len(set(x)) > 1 for x in (given.sides, given.direction, given.curvature)):
            return True
    return False


def _built(st: od.Station, label: str) -> sec.Section:
    """A station's exact section, or the span refused, naming it. A free-form section has no
    quarters, and a smooth one no corners between them, so their sharp points have no corner
    pieces."""
    try:
        section = sec.build(st)
        whole = isinstance(st.section, (*od.LABELED, *SMOOTH))
        return section if whole else with_square_corners(section)
    except sec.SectionRefused as e:
        kind = od.TYPE_NAMES[type(st.section)]
        raise LoftRefused(f"{label}: a {kind} station cannot be lofted: {e}") from e


def touches_free_form(definition: od.Segment, i: int) -> bool:
    """Whether span i has a station at either end whose points carry t, free-form or a wedge, and so
    is laid out in OpenVSP's section parameter t (section 3.3, OQ-DES-OML34). It goes by the span's
    own two stations alone, so that such a station changes no span that does not touch it."""
    return any(isinstance(st.section, od.LABELED) for st in definition.stations[i : i + 2])


def run_in_t(
    definition: od.Segment, first: int, last: int
) -> tuple[tuple[sec.Section, ...], tuple[tuple[Piece, ...], ...], tuple[float, ...]]:
    """The stations of a run of spans that touch free-form stations, from `first` to `last`: their
    sections, their pieces, and the boundaries in t the pieces lie between. Every station is cut at
    every boundary any of them has, so that piece k of each covers one interval of t, in its
    segment's own parameter (section 3.3; oml_loft.md section 4.3)."""
    stations = definition.stations[first : last + 1]
    sections, laid = [], []
    for k, st in enumerate(stations):
        j = max(k - 1, 0)
        label = _span_label(*stations[j : j + 2])
        if k:
            _refuse_point_span(stations[j], st, label)
        if isinstance(st.section, od.SpiralRoundedRectangle):
            near = next(x for x in stations[max(k - 1, 0) : k + 2] if x is not st)
            raise LoftRefused(
                f"{label}: {st.name!r} is a {od.TYPE_NAMES[type(st.section)]} next to the "
                f"{od.TYPE_NAMES[type(near.section)]} station {near.name!r}, and how it is laid out in OpenVSP's section "
                "parameter there is not decided (oml.md section 3.3)"
            )
        # A point is its unit circle, laid out as a circle there would be (item 10).
        section = sec.circle(2) if isinstance(st.section, od.Point) else _built(st, label)
        try:
            if isinstance(st.section, (*od.LABELED, *SMOOTH)):
                ff.additions(section, st.name)  # a cusp is refused whatever the controls
            laid.append(ff.stretches(st, section))
        except ff.FreeFormRefused as e:
            raise LoftRefused(f"{label}: {e}") from e
        sections.append(section)
    at = ff.boundaries(laid)
    pieces = []
    for st, own in zip(stations, laid, strict=True):
        try:
            parts = ff.cut(st, own, at)
        except ff.FreeFormRefused as e:
            raise LoftRefused(f"{_span_label(stations[0], stations[-1])}: {e}") from e
        pieces.append(tuple(_piece_in_t(x) for x in parts))
    return tuple(sections), tuple(pieces), tuple(at)


def _piece_in_t(part: ff.Part) -> Piece:
    """One part of a stretch of t as a piece: t runs evenly with a line's and a cubic's own
    parameter, evenly in angle along an arc, and evenly in length along a superellipse."""
    g = part.stretch
    seg = g.segment
    q, after = g.quarter, (g.quarter + 1) % 4
    if g.by_length:
        whole = seg.length_m
        ends = (
            f if f in (0.0, 1.0) else _param_at_length(seg, f * whole) for f in (part.f0, part.f1)
        )
        return Piece(seg, next(ends), next(ends), (q, after), None)
    if not isinstance(seg, sec.Arc | sec.EllipseArc):
        return Piece(seg, part.f0, part.f1, (q, q), None)
    t0, t1 = (_rational_turn_param(seg.turn_rad, f) for f in (part.f0, part.f1))
    if g.corner is None:
        # An ellipse's, or a circle's, whose controls spread across its whole quarter (item 7).
        return Piece(seg, t0, t1, (q, after), None)
    lo, hi, turn = g.corner

    def psi(t: float) -> float:
        return _rational_turn_param(turn, lo + (hi - lo) * _arc_angle_fraction(seg, t))

    return Piece(seg, t0, t1, (q, after), (psi(t0), psi(t1)), psi((t0 + t1) / 2))


#: The sections without straight sides or corners, which keep their own parameter (item 13).
SMOOTH = (
    od.Ellipse,
    od.SuperEllipse,
    *(x for x in get_args(od.Airfoil) if x not in od.LABELED),
)


def run_with_smooth(
    definition: od.Segment, first: int, last: int
) -> tuple[tuple[sec.Section, ...], tuple[tuple[Piece, ...], ...], tuple[float, ...]]:
    """The stations of a run with a smooth section and no free-form one, from `first` to `last`:
    their sections, their pieces and the pieces' shares of v (item 13). The shares are the parts of
    the smooth section's own parameter, so that it is nowhere reshaped. Circles, and the unit
    circles of points, are laid out as ellipses of equal axes."""
    stations = definition.stations[first : last + 1]
    for a, b in zip(stations, stations[1:], strict=False):
        _refuse_point_span(a, b, _span_label(a, b))
    sections = []
    for k, st in enumerate(stations):
        if isinstance(st.section, od.Circle | od.Point):
            size = st.section.diameter_m if isinstance(st.section, od.Circle) else 2.0
            arcs = [g for g in sec.circle(size).segments if g.length_m > 0.0]
            sections.append(sec.Section(tuple(arcs)))
        else:
            near = min(k, len(stations) - 2)
            label = _span_label(*stations[near : near + 2])
            sections.append(_built(st, label))
            if isinstance(st.section, SMOOTH):
                try:
                    ff.additions(sections[-1], st.name)  # a cusp is refused whatever the controls
                except ff.FreeFormRefused as e:
                    raise LoftRefused(f"{label}: {e}") from e
    cornered = [
        k
        for k, st in enumerate(stations)
        if isinstance(st.section, od.RoundedRectangle | od.SpiralRoundedRectangle)
    ]
    own = [None if k in cornered else x.quarters() for k, x in enumerate(sections)]
    rows: list[list[Piece]] = [[] for _ in stations]
    share: list[float] = []
    smooth = next(k for k, st in enumerate(stations) if isinstance(st.section, SMOOTH))
    matched = _matched_pieces([sections[k] for k in cornered]) if cornered else []
    quarters = [_quarters(sections[k]) for k in cornered]
    for q in range(4):
        ends = [0.0, 1.0]
        if cornered:
            ends = _cuts_beside((own[smooth] or [])[q], [x[q] for x in quarters])
        joints = sorted({b for x in own if x is not None for _, _, b in x[q]})
        cut = _with_joints(ends, joints)
        corner = ends[-2] - ends[1]
        beside = [[p for p in row if p.quarter == q] for row in matched]
        for i, t0, t1 in cut:
            side = q if i == 0 else (q + 1) % 4
            for k, x in enumerate(own):
                if x is None:
                    continue
                g, start, end = _segment_at(x[q], t0, t1)
                at = [min(max((t - start) / (end - start), 0.0), 1.0) for t in (t0, t1)]
                if not cornered:
                    rows[k].append(Piece(g, at[0], at[1], (q, (q + 1) % 4), None, None, q))
                elif i in (0, len(ends) - 2):
                    rows[k].append(Piece(g, at[0], at[1], (side, side), None, None, q))
                else:
                    psi = tuple((t - ends[1]) / corner if corner else 0.0 for t in (t0, t1))
                    spread = (psi[0], psi[1])
                    rows[k].append(Piece(g, at[0], at[1], (q, (q + 1) % 4), spread, None, q))
            wide = ends[i + 1] - ends[i]
            within = ((t0 - ends[i]) / wide, (t1 - ends[i]) / wide) if wide else (0.0, 1.0)
            for k, row in zip(cornered, beside, strict=True):
                rows[k].append(_part_of(row[i], *within))
            share.append((t1 - t0) / 4)
    for k, part in enumerate(share):
        if part == 0.0 and any(piece_length(rows[j][k]) > 0.0 for j in cornered):
            flat = _SIDES[rows[smooth][k].sides[0]].value
            raise _used_up(_span_label(stations[0], stations[-1]), flat)
    keep = [k for k, part in enumerate(share) if part > 0.0]
    return (
        tuple(sections),
        tuple(tuple(row[k] for k in keep) for row in rows),
        tuple(share[k] for k in keep),
    )


def _with_joints(ends: list[float], joints: Sequence[float]) -> list[tuple[int, float, float]]:
    """The stretches between a quarter's cuts, each cut again at every joint between two segments of
    a smooth section inside it, with the number of the stretch it is part of."""
    out = []
    for i, (lo, hi) in enumerate(zip(ends, ends[1:], strict=False)):
        inside: list[float] = []
        for t in joints:
            if t - (inside[-1] if inside else lo) > SAME_CUT and hi - t > SAME_CUT:
                inside.append(t)
        at = [lo, *inside, hi]
        out += [(i, a, b) for a, b in zip(at, at[1:], strict=False)]
    return out


def _segment_at(
    quarter: Sequence[tuple[sec.Segment, float, float]], t0: float, t1: float
) -> tuple[sec.Segment, float, float]:
    """The segment of a smooth section's quarter that a stretch of its parameter is on."""
    middle = (t0 + t1) / 2
    return next((x for x in quarter if middle <= x[2]), quarter[-1])


def _part_of(p: Piece, f0: float, f1: float) -> Piece:
    """The part of a piece between two fractions of it."""
    if (f0, f1) == (0.0, 1.0):
        return p
    t0, t1 = (p.t0 + (p.t1 - p.t0) * f for f in (f0, f1))
    psi = p.psi
    if psi is not None:
        psi = (psi[0] + (psi[1] - psi[0]) * f0, psi[0] + (psi[1] - psi[0]) * f1)
    return replace(p, t0=t0, t1=t1, psi=psi)


def whole_quarters(section: sec.Section) -> tuple[Piece, ...]:
    """A smooth section's pieces where nothing cuts it: its quarters' segments."""
    return tuple(
        Piece(g, 0.0, 1.0, (q, (q + 1) % 4), None, None, q)
        for q, quarter in enumerate(section.quarters())
        for g, *_ in quarter
    )


def _cuts_beside(
    own: Sequence[tuple[sec.Segment, float, float]], quarters: Sequence[Sequence[sec.Segment]]
) -> list[float]:
    """Where a smooth section's quarter is cut beside rounded rectangles, in its own parameter, its
    ends included: at the lengths the half sides take of the first rectangle's quarter, its corner
    there round where any of them has one that is, and between those at every joint of a corner, at
    the same fraction of the length between (items 9 and 13)."""
    quarter = next((x for x in quarters if sum(c.length_m for c in x[1:-1]) > 0.0), quarters[0])
    total = sum(x.length_m for x in quarter)
    before = quarter[0].length_m / total
    after = 1.0 - quarter[-1].length_m / total
    if after - before <= SAME_JOINT:
        after = before
    fractions = _merged_joints([x[1:-1] for x in quarters])
    lengths = [before, *(before + fr * (after - before) for fr in fractions), after]
    return [0.0, *(_own_at_length(own, x) if 0.0 < x < 1.0 else x for x in lengths), 1.0]


def _own_at_length(own: Sequence[tuple[sec.Segment, float, float]], fraction: float) -> float:
    """A smooth quarter's own parameter where it has run a fraction of its length."""
    sizes = [g.length_m for g, *_ in own]
    left = fraction * sum(sizes)
    for (g, a, b), size in zip(own, sizes, strict=True):
        if left <= size:
            return a + (b - a) * _param_at_length(g, left)
        left -= size
    return 1.0


def _used_up(label: str, side: str) -> LoftRefused:
    return LoftRefused(
        f"{label}: the corners leave no straight part of the {side} side at one station "
        "and some at the other, and how the side opens out between them is not decided "
        "(OQ-DES-OML100)"
    )


def span_sections(definition: od.Segment, i: int) -> tuple[sec.Section, sec.Section]:
    """Both stations of span i, built as a run of that one span."""
    a, b = run_sections(definition, i, i + 1)
    return a, b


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
    if isinstance(seg, sec.Spline):
        return seg.length_to(t)
    if isinstance(seg, sec.EllipseArc):
        part = replace(seg, turn_rad=seg.turn_rad * _arc_angle_fraction(seg, t))
        return part.length_m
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
    if isinstance(seg, sec.EllipseArc):
        return float(np.linalg.norm(_rational_jet(seg, t)[1]))
    if isinstance(seg, sec.Spline):
        return float(np.linalg.norm(seg.jet(t)[1]))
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


def run_pieces(sections: Sequence[sec.Section]) -> tuple[tuple[Piece, ...], ...]:
    """Every station's pieces, in order around the section: per quarter its half side, its corner's
    pieces cut at every joint any of the stations' corners has there (item 9), and the next half
    side."""
    out = _matched_pieces(sections)
    # A piece of zero length at every station has no area: dropped. It is a corner square at them
    # all, or half a side that the corners leave nothing of.
    keep = [
        k
        for k, column in enumerate(zip(*out, strict=True))
        if not all(piece_length(p) == 0.0 for p in column)
    ]
    return tuple(tuple(pieces[k] for k in keep) for pieces in out)


def _merged_joints(corners: Sequence[list[sec.Segment]]) -> list[float]:
    """Every joint any of these corners has, as a fraction of its length, in order."""
    merged: list[float] = []
    for fr in sorted({fr for corner in corners for fr in _joint_fractions(corner)}):
        if not merged or fr - merged[-1] > SAME_JOINT:
            merged.append(fr)
    return merged


def _matched_pieces(sections: Sequence[sec.Section]) -> list[list[Piece]]:
    """`run_pieces` with every piece, those of zero length too."""
    quarters = [_quarters(s) for s in sections]
    out: list[list[Piece]] = [[] for _ in sections]
    for q in range(4):
        sides = (q, (q + 1) % 4)
        corners = [x[q][1:-1] for x in quarters]
        merged = _merged_joints(corners)
        for x, corner, pieces in zip(quarters, corners, out, strict=True):
            pieces += [
                replace(p, quarter=q)
                for p in (
                    Piece(x[q][0], 0.0, 1.0, (q, q), None),
                    *_cut_corner(corner, merged, sides),
                    Piece(x[q][-1], 0.0, 1.0, (sides[1], sides[1]), None),
                )
            ]
    if len({len(pieces) for pieces in out}) != 1:
        raise AssertionError("the stations' corners were cut into different numbers of pieces")
    return out


def span_pieces(a: sec.Section, b: sec.Section) -> tuple[tuple[Piece, ...], tuple[Piece, ...]]:
    """Both stations' pieces, as a run of that one span."""
    pa, pb = run_pieces((a, b))
    return pa, pb


def _speed_reference(pieces: Sequence[Sequence[Piece]]) -> list[Piece]:
    """The pieces whose ratios of speed at the joints inside a corner every station of a run takes
    (items 8 and 9): the last station's, or at a corner that is square there the last one's where
    it is not."""
    out = list(pieces[-1])
    k = 0
    while k < len(out):
        corner = [k]
        while (
            out[k].is_corner
            and corner[-1] + 1 < len(out)
            and out[corner[-1] + 1].is_corner
            and out[corner[-1] + 1].sides == out[k].sides
        ):
            corner.append(corner[-1] + 1)
        for station in reversed(pieces):
            if all(piece_length(station[j]) > 0.0 for j in corner):
                for j in corner:
                    out[j] = station[j]
                break
        k = corner[-1] + 1
    return out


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


def corner_factors(
    pa: Sequence[Piece], pb: Sequence[Piece], label: str, share: Sequence[float] = ()
) -> list[float]:
    """The Moebius factor of each of the forward station's pieces (1 off the corners) so that at
    every joint inside a corner the two stations' ratios of speed across it agree (items 8 and 9).
    A factor multiplies its piece's start speed and divides its end speed, so joint k needs the
    product of pieces k's and k + 1's factors to equal the forward station's ratio over the aft's;
    the corner's middle piece takes 1, or the two either side of its middle joint share that
    joint's need equally, by the corner's symmetry, and the rest follow outward. With `share`, each
    piece's part of v, the ratio needed is the one that makes the speed in v the same on both sides
    of the joint, which a smooth section's own is (item 13)."""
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
            if share:
                rb = share[j] / share[j + 1]
            else:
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
            side = list(od.Side)[pieces[k].sides[0]].value
            raise _used_up(label, side)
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
            # A slope of 1 but for rounding is 1: the piece keeps its own parameter and its degree.
            slopes.append(tuple(x if abs(x - 1) > SAME_SLOPE else round(x) for x in (s0, s1)))
        out.append(tuple(slopes))
    return out[0], out[1]


def reparameterization(alpha: float, beta: float, least: int = 0) -> np.ndarray:
    """Bernstein coefficients of a monotone polynomial r with r(0) = 0, r(1) = 1, r'(0) = alpha and
    r'(1) = beta (item 4): the cubic where both slopes are at most 3; above that, on a straight half
    side, the least degree k >= alpha + beta, and at least `least`, whose coefficients 0, alpha / k,
    ..., 1 - beta / k, 1 rise evenly."""
    if max(alpha, beta) <= CUBIC_SLOPE_LIMIT:
        return np.array([0.0, alpha / 3, 1 - beta / 3, 1.0])
    k = max(4, math.ceil(alpha + beta), least)
    return np.concatenate([[0.0], np.linspace(alpha / k, 1 - beta / k, k - 1), [1.0]])


# ------------------------------------------------------------------------- one piece, one patch


@dataclass(frozen=True, slots=True)
class PieceTerms:
    """A station piece's position and its first and second derivatives along the body, in 3D, as
    homogeneous Bernstein numerators in v of one degree, over the weight `w`. Where the station's
    derivatives are solved, and on a point or a circle whose sides differ, `denominators` are the
    factors `w` is the product of, up to a constant, so that a patch need take one that both its
    stations have only once."""

    c: np.ndarray
    d: np.ndarray
    e: np.ndarray
    w: np.ndarray
    denominators: tuple[np.ndarray, ...] = ()


def _form(seg: sec.Segment) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A whole segment's exact form in its own parameter: the homogeneous numerators of its point
    and its true outward normal in (y, z), over its weight."""
    if isinstance(seg, sec.Arc):
        poles, w = seg.rational_quadratic()
        num_p = poles * w[:, None]
        return num_p, (num_p - np.outer(w, seg.center)) / seg.radius_m, w
    if isinstance(seg, sec.EllipseArc):
        poles, w = seg.rational_quadratic()
        return poles * w[:, None], np.zeros((1, 2)), w
    if isinstance(seg, sec.Line):
        return np.array([seg.start, seg.end]), seg.normal(0.0)[None, :], np.ones(1)
    if isinstance(seg, sec.PHQuintic):
        # Over the polynomial speed s: the point P s / s, and the derivative turned outward, whose
        # length is s, over s (section 3.6).
        speed = seg.speed
        deriv = 5 * np.diff(seg.poles, axis=0)
        outward = np.column_stack([-deriv[:, 1], deriv[:, 0]])
        return bernstein_product(seg.poles, speed), outward, speed
    if isinstance(seg, sec.Bezier):
        return seg.poles, np.zeros((1, 2)), np.ones(1)
    raise TypeError(f"the loft has no {type(seg).__name__} piece")


def _cubic_form(seg: sec.Bezier, name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A cubic segment's form where a derivative has a part along its normal or its outline: over the
    quintic that stands in for its speed, as `_form` gives a transition over its own (section 3.3;
    oml_loft.md section 3.4). Where none has, it keeps its polynomial form, `_form`'s."""
    try:
        speed = ff.quintic_speed(seg, name)
    except ff.FreeFormRefused as e:
        raise LoftRefused(str(e)) from e
    deriv = 3 * np.diff(seg.poles, axis=0)
    outward = np.column_stack([-deriv[:, 1], deriv[:, 0]])
    return bernstein_product(seg.poles, speed), outward, speed


def _rational_jet(seg: sec.EllipseArc, t: float) -> tuple[Vec, Vec, Vec, Vec]:
    """The point and its first three derivatives in the rational quadratic's own parameter."""
    poles, w = seg.rational_quadratic()
    hom = np.column_stack([poles * w[:, None], w])
    h0 = bernstein_eval(hom, t)
    h1 = _bernstein_derivative_eval(hom, t)
    h2 = 2.0 * (hom[0] - 2.0 * hom[1] + hom[2])
    c = h0[:2] / h0[2]
    d = (h1[:2] - h1[2] * c) / h0[2]
    e = (h2[:2] - 2.0 * h1[2] * d - h2[2] * c) / h0[2]
    j = -(3.0 * h1[2] * e + 3.0 * h2[2] * d) / h0[2]
    return c, d, e, j


def _normal_jet(seg: sec.EllipseArc | sec.Spline, t: float, t0: float, t1: float) -> np.ndarray:
    """The unit outward normal and its first two derivatives in the piece's own parameter, rows, at a
    place on a stretch from t0 to t1 that no knot falls in."""
    if isinstance(seg, sec.Spline):
        _, *rates = seg.jet_on(t, t0, t1)
    else:
        _, *rates = _rational_jet(seg, t)
    m, m1, m2 = (np.array([-x[1], x[0]]) for x in rates)
    size = float(np.linalg.norm(m))
    n = m / size
    grow = float(n @ m1)
    n1 = (m1 - grow * n) / size
    n2 = (m2 - 2.0 * grow * n1 - (float(n1 @ m1) + float(n @ m2)) * n) / size
    return np.array([n, n1, n2])


def _quintic_normal(seg: sec.EllipseArc | sec.Spline, t0: float, t1: float) -> np.ndarray:
    """The Bernstein coefficients, on [t0, t1], of the quintic equal to the unit outward normal and
    to its first two derivatives at both ends (item 13)."""
    h = t1 - t0
    a, a1, a2 = _normal_jet(seg, t0, t0, t1)
    b, b1, b2 = _normal_jet(seg, t1, t0, t1)
    return np.array(
        [
            a,
            a + h * a1 / 5,
            a + 2 * h * a1 / 5 + h * h * a2 / 20,
            b - 2 * h * b1 / 5 + h * h * b2 / 20,
            b - h * b1 / 5,
            b,
        ]
    )


#: Where each smooth piece's normal is cut, by its segment's own data and its part of it.
_NORMAL_PARTS: dict[tuple, tuple[float, ...]] = {}


def _normal_parts(seg: sec.EllipseArc | sec.Spline, first: float, last: float) -> tuple[float, ...]:
    """The halvings of a stretch on which the quintic normal is within `NORMAL_LIMIT`, in
    fractions of it."""
    whole = last - first

    def off(t0: float, t1: float) -> float:
        c = _quintic_normal(seg, t0, t1)
        places = [(f, t0 + (t1 - t0) * f) for f in np.linspace(0.0, 1.0, NORMAL_SAMPLES + 1)]
        return max(
            float(np.linalg.norm(bernstein_eval(c, f) - _normal_jet(seg, t, t0, t1)[0]))
            for f, t in places
        )

    out, todo = [0.0], [(0.0, 1.0, 0)]
    while todo:
        t0, t1, halved = todo.pop()
        if off(first + whole * t0, first + whole * t1) <= NORMAL_LIMIT:
            out.append(t1)
            continue
        if halved == NORMAL_HALVINGS:
            corners = np.array([seg.point(first), seg.point(last)])
            w, h = 2e3 * np.abs(corners).max(axis=0)
            raise LoftRefused(
                f"a smooth section {w:g} mm by {h:g} mm is too narrow for its outward normal to be "
                f"held within {NORMAL_LIMIT:g} (oml.md section 3.3, item 13)"
            )
        mid = (t0 + t1) / 2
        todo += [(mid, t1, halved + 1), (t0, mid, halved + 1)]
    return tuple(out)


def _knots_in(p: Piece) -> list[float]:
    """The knots of a fitted quarter inside a piece, in fractions of it."""
    if not isinstance(p.segment, sec.Spline):
        return []
    at = (p.segment.knots - p.t0) / (p.t1 - p.t0)
    return [float(x) for x in at if SAME_CUT < x < 1.0 - SAME_CUT]


def normal_breaks(p: Piece) -> tuple[float, ...]:
    """Where a smooth section's piece is cut for its normal, in fractions of it, its ends included:
    at every knot of a fitted quarter, and each stretch between halved until the quintic on each part
    is within `NORMAL_LIMIT` of the unit normal. Halves of one piece nest, so the cuts two ellipses
    of a span need never leave a sliver between them."""
    seg = p.segment
    if isinstance(seg, sec.EllipseArc):
        key: tuple = (seg.a_m, seg.b_m, seg.start_angle_rad, seg.turn_rad, seg.pace, p.t0, p.t1)
    elif isinstance(seg, sec.Spline):
        data = [x.tobytes() for x in (seg.knots, seg.poles, seg.weights) if x is not None]
        key = (*data, p.t0, p.t1)
    else:
        raise AssertionError("only a smooth section's normal is cut")
    if key not in _NORMAL_PARTS:
        ends = [0.0, *_knots_in(p), 1.0]
        found = {1.0}
        for lo, hi in zip(ends, ends[1:], strict=False):
            first, last = (p.t0 + (p.t1 - p.t0) * f for f in (lo, hi))
            found |= {lo + (hi - lo) * f for f in _normal_parts(seg, first, last)[:-1]}
        _NORMAL_PARTS[key] = tuple(sorted(found))
    return _NORMAL_PARTS[key]


def turned(ss: SpanStation, p: Piece) -> bool:
    """Whether a derivative this station sets on a piece has a part measured from its normal."""
    return any(np.any(ss.sides[i].components[[1, 2, 4, 5]]) for i in p.sides)


def patch_breaks(ends: Sequence[SpanStation], piece: int) -> list[float]:
    """The places inside a piece of a span, in fractions of it, where its patch is cut: at every knot
    of a fitted quarter, and so that every smooth section whose normal a derivative is measured from
    has a quintic for it on each part. They are those of the span's own stations and of their
    runs'."""
    stations = list(ends)
    for ss in ends:
        if ss.solved is not None:
            stations += [x for towards in ss.solved.run for x in towards if x is not None]
    found: set[float] = set()
    for ss in stations:
        p = ss.pieces[piece]
        if not isinstance(p.segment, sec.EllipseArc | sec.Spline):
            continue
        found |= set(normal_breaks(p)[1:-1] if turned(ss, p) else _knots_in(p))
    out: list[float] = []
    for f in sorted(found):
        # Two stations' knots are one where only rounding parts them.
        if f - (out[-1] if out else 0.0) > SAME_CUT and 1.0 - f > SAME_CUT:
            out.append(f)
    return out


def windowed(ss: SpanStation, lo: float, hi: float) -> SpanStation:
    """The station with each piece's terms given on the part from `lo` to `hi` of it, and those of
    its run's stations with them."""
    if (lo, hi) == (0.0, 1.0):
        return ss
    solved = ss.solved
    if solved is not None:
        run = tuple(
            (
                None if a is None else replace(a, window=(lo, hi)),
                None if b is None else replace(b, window=(lo, hi)),
            )
            for a, b in solved.run
        )
        solved = replace(solved, run=run, cache={})
    return replace(ss, window=(lo, hi), solved=solved)


def _on_window(ss: SpanStation, c: np.ndarray) -> np.ndarray:
    return c if ss.window == (0.0, 1.0) or len(c) == 1 else subdivide(c, *ss.window)


def _slid(num_n: np.ndarray) -> np.ndarray:
    """The outline's direction, the way the section parameter increases, from the outward normal's
    numerators in (y, z): the normal turned a quarter turn, over the same weight."""
    return np.column_stack([num_n[:, 1], -num_n[:, 0]])


def _field(coefficients: Sequence[np.ndarray], w: np.ndarray, num_n: np.ndarray) -> np.ndarray:
    """A derivative's numerators in 3D from its coefficients on the axis, the normal and the
    outline's direction, each a polynomial or a constant, over the weight `w`."""
    still = np.zeros((len(num_n), 1))
    out = bernstein_product(coefficients[0], np.hstack([w[:, None], np.zeros((len(w), 2))]))
    out = _sum(out, bernstein_product(coefficients[1], np.hstack([still, num_n])))
    if np.any(coefficients[2]):
        out = _sum(out, bernstein_product(coefficients[2], np.hstack([still, _slid(num_n)])))
    return out


def _blend(values: tuple[float, float], spread: np.ndarray) -> np.ndarray:
    a, b = values
    if a == b:
        return np.array([a])
    return a + (b - a) * spread


def piece_terms(ss: SpanStation, piece: int) -> PieceTerms:
    """A piece's terms in its own parameter with the field on it, then reparameterized: by its
    polynomial on a half side, by its Moebius factor on a corner piece.

    The field's six coefficients are constant along a side; across a corner whose sides differ,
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
    if ss.solved is not None:
        return _solved_terms(ss, piece)
    measured = turned(ss, p)
    if isinstance(p.segment, sec.EllipseArc | sec.Spline):
        # It is nowhere reparameterized, so the window is a part of its own parameter.
        t0, t1 = (p.t0 + (p.t1 - p.t0) * f for f in ss.window)
        if isinstance(p.segment, sec.Spline):
            hom = _between_knots(p.segment, t0, t1)
            num_p, w = hom[:, :2], np.ones(1) if p.segment.weights is None else hom[:, 2]
        else:
            num_p, _, w = _form(p.segment)
            num_p, w = (subdivide(x, t0, t1) for x in (num_p, w))
        num_n = np.zeros((1, 2))
        if measured:
            num_n = bernstein_product(_quintic_normal(p.segment, t0, t1), w)
        return _uniform_terms(ss, p, (t0, t1), num_p, num_n, w)
    if isinstance(p.segment, sec.Bezier) and measured:
        num_p, num_n, w = _cubic_form(p.segment, st.name)
    else:
        num_p, num_n, w = _form(p.segment)
    if (p.t0, p.t1) != (0.0, 1.0):
        num_p, num_n, w = (subdivide(x, p.t0, p.t1) for x in (num_p, num_n, w))
    if ss.is_point:
        c, d, e, wp = _point_terms(ss, p, num_p, w)
        return _factored(_reparameterized(ss, piece, c, d, e, wp), ss, piece, (w, w))
    if ss.is_circle and len(set(ss.sides)) > 1:
        q, spread, over = _circle_spread(p, num_p, w)
        around = ss.sides[q], ss.sides[(q + 1) % 4]
        c, d, e, whole = _spread_terms(ss, around, spread, over, num_p, num_n, w)
        return _factored(_reparameterized(ss, piece, c, d, e, whole), ss, piece, (over, w))
    first, second = (ss.sides[i] for i in p.sides)
    if p.psi_middle is not None and first != second:
        spread, over = _psi_spread(p)
        c, d, e, w = _spread_terms(ss, (first, second), spread, over, num_p, num_n, w)
        return _reparameterized(ss, piece, c, d, e, w)
    if p.psi is not None and first != second:
        spread = compose(QUINTIC_SPREAD, np.array(p.psi))
    else:
        spread = np.array([0.0])
    blended = [_blend((first.components[k], second.components[k]), spread) for k in range(6)]
    offset = np.outer(w, [st.y_m, st.z_m])
    position = np.hstack(
        [elevate(st.x_m * w, len(num_p) - 1)[:, None], num_p + elevate(offset, len(num_p) - 1)]
    )
    d, e = (ss.scale_m * _field(x, w, num_n) for x in (blended[:3], blended[3:]))
    extra = next((x for x in ss.added if x.segment is p.segment), None)
    if extra is not None:
        # Beside a sharp point: the part the shared direction adds along the segment, linear in its
        # own parameter. A straight segment's weight is 1, and a cubic's turned normal is its
        # direction over the same quintic as the rest.
        if extra.tangent is not None:
            along = np.array([[0.0, *extra.tangent]])
        else:
            slid = _slid(num_n)
            along = np.hstack([np.zeros((len(slid), 1)), slid])
        d = _sum(d, bernstein_product(_part(extra.tau, p), along))
        e = _sum(e, bernstein_product(_part(extra.kappa, p), along))
    return _reparameterized(ss, piece, position, d, e, w)


def _between_knots(seg: sec.Spline, t0: float, t1: float) -> np.ndarray:
    """A fitted quarter's poles, times their weights and with them, on a stretch of its parameter that
    no knot falls in."""
    k = int(np.searchsorted(seg.knots, (t0 + t1) / 2)) - 1
    start, wide = float(seg.knots[k]), float(seg.knots[k + 1] - seg.knots[k])
    lo, hi = ((t - start) / wide for t in (t0, t1))
    if min(lo, 1.0 - hi) * wide < -SAME_CUT:
        raise AssertionError("a fitted quarter's stretch runs past a knot")
    return subdivide(seg.homogeneous()[k], max(lo, 0.0), min(hi, 1.0))


def _uniform_terms(
    ss: SpanStation,
    p: Piece,
    ends: tuple[float, float],
    num_p: np.ndarray,
    num_n: np.ndarray,
    w: np.ndarray,
) -> PieceTerms:
    """A smooth piece's terms on the stretch `ends` of its segment's own parameter, its station's
    controls the same all the way around, with what a sharp point beside it adds."""
    st, side = ss.station, ss.sides[p.sides[0]]
    count = len(num_p) - 1
    offset = elevate(np.outer(w, [st.y_m, st.z_m]), count)
    position = np.column_stack([elevate(st.x_m * w, count), num_p + offset])
    parts = [np.array([x]) for x in side.components]
    d, e = (ss.scale_m * _field(x, w, num_n) for x in (parts[:3], parts[3:]))
    extra = next((x for x in ss.added if x.segment is p.segment), None)
    if extra is not None:
        slid = _slid(num_n)
        along = np.hstack([np.zeros((len(slid), 1)), slid])
        d = _sum(d, bernstein_product(_linear(extra.tau, ends), along))
        e = _sum(e, bernstein_product(_linear(extra.kappa, ends), along))
    degree = max(len(x) - 1 for x in (position, d, e))
    return PieceTerms(*(elevate(x, degree) for x in (position, d, e)), w)


def _linear(values: tuple[float, float], at: tuple[float, float]) -> np.ndarray:
    """What is linear along a segment from one end to the other, at two places on it."""
    return np.array([values[0] + (values[1] - values[0]) * t for t in at])


def _part(ends: tuple[float, float], p: Piece) -> np.ndarray:
    """What is linear along a segment from one end to the other, on the piece's part of it."""
    return _linear(ends, (p.t0, p.t1))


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
        r = reparameterization(*slopes, ss.side_degree)
        c, d, e, w = (compose(x, r) for x in (c, d, e, w))
    elif factor != 1.0:
        degree = max(len(x) - 1 for x in (c, w))
        c, d, e, w = (moebius(elevate(x, degree), factor) for x in (c, d, e, w))
    return PieceTerms(*(_on_window(ss, x) for x in (c, d, e, w)))


def _factored(
    t: PieceTerms, ss: SpanStation, piece: int, factors: tuple[np.ndarray, ...]
) -> PieceTerms:
    """The terms with the factors their weight was made of, in the run's parameter; without them
    beside a Moebius factor, which raises the weight's degree apart from theirs."""
    if ss.factors and ss.factors[piece] != 1:
        return t
    taken = (_tidy(x, x)[1] for x in (_in_run_parameter(ss, piece, f) for f in factors))
    return replace(t, denominators=tuple(x for x in taken if len(x) > 1))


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


def _circle_spread(p: Piece, num_p: np.ndarray, w: np.ndarray) -> tuple[int, Vec, Vec]:
    """The quarter a circle's piece lies in, and the quintic smoothstep across that whole quarter
    (item 7) in the piece's own parameter, as a numerator and a denominator of degree 5. The spread
    runs in the quarter's own parameter psi, the 90 degree arc's rational one; on the piece's own
    arc form psi is a Moebius map N(t) / Dn(t), fixed by its ends and its middle."""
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

    return q, *_moebius_spread(psi_at(0.0), psi_at(0.5), psi_at(1.0))


def _moebius_spread(psi0: float, psi_mid: float, psi1: float) -> tuple[Vec, Vec]:
    """The quintic smoothstep of the rational-linear map of a piece's own parameter that takes these
    values at its start, middle and end, as a numerator and a denominator of degree 5."""
    # A piece of zero length, a circle's corner in a square corner's proportions, is at one psi.
    mu = (psi_mid - psi0) / (psi1 - psi_mid) if psi1 != psi_mid else 1.0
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
    return spread, power(denom, 5)


def _psi_spread(p: Piece) -> tuple[Vec, Vec]:
    """`_moebius_spread` across a corner piece that gives its spread's parameter at three points."""
    if p.psi is None or p.psi_middle is None:
        raise AssertionError("a piece whose spread's parameter is not given at its middle")
    return _moebius_spread(p.psi[0], p.psi_middle, p.psi[1])


def _spread_terms(
    ss: SpanStation,
    sides: tuple[SideControl, SideControl],
    spread: np.ndarray,
    denom5: np.ndarray,
    num_p: np.ndarray,
    num_n: np.ndarray,
    w: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """An arc piece's terms with its two sides' control coefficients spread by `spread` over
    `denom5`, which every term of the piece takes on."""
    first, second = sides
    coeffs = [
        first.components[k] * denom5 + (second.components[k] - first.components[k]) * spread
        for k in range(6)
    ]
    st = ss.station
    offset = np.outer(w, [st.y_m, st.z_m])
    position = np.hstack(
        [elevate(st.x_m * w, len(num_p) - 1)[:, None], num_p + elevate(offset, len(num_p) - 1)]
    )
    position = bernstein_product(denom5, position)
    d, e = (ss.scale_m * _field(x, w, num_n) for x in (coeffs[:3], coeffs[3:]))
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
    sides' directions. A slew's part leaves each side along the circle, so the whole is one linear
    map of the circle's point within the quarter, as the ellipse is."""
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
        lat = bernstein_product(along, wc)
        cp, cn, ct, ep, en, et = ss.sides[side].components
        onward = SIDE_DIRECTIONS[(side + 1) % 4]
        axial_d, axial_e = axial_d + cp * sq, axial_e + ep * sq
        across_d = across_d + np.outer(lat, cn * direction + ct * onward)
        across_e = across_e + np.outer(lat, en * direction + et * onward)
    position = np.outer(wp, [st.x_m, st.y_m, st.z_m])
    d = ss.scale_m * np.column_stack([axial_d, across_d])
    e = ss.scale_m * np.column_stack([axial_e, across_e])
    return position, d, e, wp


# ------------------------------------------------------------------ blank controls, as curves

#: A rational curve: its homogeneous numerators, over its weight.
Curve = tuple[np.ndarray, np.ndarray]


def _tidy(num: np.ndarray, w: np.ndarray) -> Curve:
    """The same curve with a first weight of 1, and no weight at all where it is constant, so that
    two pieces with one denominator are seen to have it."""
    num, w = num / w[0], w / w[0]
    if np.max(np.abs(w - 1.0)) <= SAME_WEIGHT:
        w = np.ones(1)
    return num, w


def _same_denominator(a: np.ndarray, b: np.ndarray) -> bool:
    return len(a) == len(b) and bool(np.max(np.abs(a - b)) <= SAME_WEIGHT * np.max(np.abs(a)))


def _own_curve(ss: SpanStation, piece: int) -> Curve:
    """A station's own piece of section, in the run's parameter."""
    st = ss.station
    seg = ss.pieces[piece].segment
    if ss.is_point:
        return np.array([[st.x_m, st.y_m, st.z_m]]), np.ones(1)
    if is_square_corner(seg):
        return np.array([[st.x_m, seg.center[0] + st.y_m, seg.center[1] + st.z_m]]), np.ones(1)
    still = (SideControl(0.0, 0.0, 0.0),) * 4
    terms = piece_terms(replace(ss, sides=still, sharp=(), added=(), solved=None), piece)
    return _tidy(terms.c, terms.w)


#: Every part of the derivatives a side sets, and those along its axis and normal, and its outline.
ALL_PARTS, ACROSS, SLID = (1.0, 1.0), (1.0, 0.0), (0.0, 1.0)


def _one_side(ss: SpanStation, side: int, parts: tuple[float, float] = ALL_PARTS) -> SpanStation:
    """The station with one side's controls all the way around, as that side's solve reads it."""
    uniform = (replace(ss.sides[side], parts=parts),) * 4
    if ss.t or isinstance(ss.station.section, SMOOTH):
        # In a span laid out in t, and on a smooth section, no piece stands for a sharp point, so
        # each side's solve takes the one direction its sides share there, and what every station
        # finds from it is one too.
        added = uniform_additions(ss.section, uniform[0], ss.scale_m, ss.station.name)
        return replace(ss, sides=uniform, sharp=(), added=added, solved=None)
    return replace(ss, sides=uniform, solved=None)


def _run_slews(ss: SpanStation, sides: Sequence[int]) -> bool:
    """Whether any station of a solved station's run has a slew on one of these sides."""
    if ss.solved is None:
        return False
    return any(
        there.sides[side].turn_rad
        for towards in ss.solved.run
        for there in towards
        if there is not None
        for side in sides
    )


def _solved_parts(
    ss: SpanStation,
    piece: int,
    side: int,
    order: int,
    kept: tuple[float, float] = ALL_PARTS,
) -> list[tuple[float, np.ndarray, np.ndarray]]:
    """Derivative `order` (0 the first, 1 the second) toward the span on one side, as the weighted
    curves of the run it is the sum of (section 3.3; oml_loft.md section 6.7), with `kept` of the
    set values' parts; the slew's alone has none of the run's points."""
    solved = ss.solved
    if solved is None:
        raise AssertionError("a station with every control set has nothing to solve")
    row = solved.rows[side][order]
    n = len(solved.run)
    parts = []
    for k, towards in enumerate(solved.run):
        if abs(row[k]) > NO_WEIGHT and kept != SLID:
            key = (k, piece)
            if key not in solved.cache:
                own = next(x for x in towards if x is not None)
                solved.cache[key] = _own_curve(own, piece)
            num, w = solved.cache[key]
            if solved.moves:
                turn, shift = solved.moves[k]
                num = _sum(num @ turn.T, np.outer(w, shift))
            parts.append((float(row[k]), num, w))
        for s, there in enumerate(towards):
            for o in (0, 1):
                weight = float(row[n + lw.VALUES * k + 2 * o + s])
                if abs(weight) <= NO_WEIGHT:
                    continue
                if there is None:
                    raise AssertionError("a run's end has a weight on the side it does not have")
                key = (k, piece, s, side, kept)
                if key not in solved.cache:
                    solved.cache[key] = piece_terms(_one_side(there, side, kept), piece)
                terms = solved.cache[key]
                num, w = _tidy((terms.d, terms.e)[o], terms.w)
                if solved.moves:
                    num = num @ solved.moves[k][0].T
                parts.append((weight, num, w))
    return parts


def _solved_alike(ss: SpanStation, a: int, b: int) -> bool:
    """Whether two sides' solves give this station one field: the same weights, on set values that
    are the same on both sides, and no scaling of one that the other does not have."""
    solved = ss.solved
    if solved is None:
        raise AssertionError("a station with every control set has nothing to solve")
    if not np.array_equal(solved.rows[a], solved.rows[b]) or ss.paces[a] != ss.paces[b]:
        return False
    n = len(solved.run)
    for k, towards in enumerate(solved.run):
        for s, there in enumerate(towards):
            for o in (0, 1):
                used = np.max(np.abs(solved.rows[a][:, n + lw.VALUES * k + 2 * o + s]))
                if there is None or used <= NO_WEIGHT:
                    continue
                first, second = there.sides[a].components, there.sides[b].components
                if not np.array_equal(first[3 * o : 3 * o + 3], second[3 * o : 3 * o + 3]):
                    return False
    return True


def _in_run_parameter(ss: SpanStation, piece: int, c: np.ndarray) -> np.ndarray:
    """A polynomial of the piece's own parameter in the run's. Beside a Moebius factor it is the
    numerator over the same power of the map's denominator: two arrays of one degree keep their
    ratio."""
    slopes = ss.end_slopes[piece] if ss.end_slopes else (1.0, 1.0)
    factor = ss.factors[piece] if ss.factors else 1.0
    if slopes != (1.0, 1.0):
        c = compose(c, reparameterization(*slopes, ss.side_degree))
    elif factor != 1.0:
        c = moebius(c, factor)
    return _on_window(ss, c)


def uniform_additions(
    section: sec.Section, control: SideControl, scale_m: float, name: str
) -> tuple[SideAddition, ...]:
    """What the segments beside each sharp point of a section add to its derivatives where one
    control holds all the way around (section 3.3; oml_loft.md section 4.5)."""
    _, cn, ct, _, en, et = scale_m * control.components
    if not np.any([cn, ct, en, et]):
        return ()
    out = []
    for x in ff.additions(section, name):
        tau, kappa = (
            (n * x.normal[0] + t * x.outline[0], n * x.normal[1] + t * x.outline[1])
            for n, t in ((cn, ct), (en, et))
        )
        if isinstance(x.segment, sec.Line):
            out.append(SideAddition(x.segment, x.segment.direction, tau, kappa))
        elif isinstance(x.segment, sec.Bezier | sec.EllipseArc | sec.Spline):
            out.append(SideAddition(x.segment, None, tau, kappa))
        else:
            raise AssertionError("a sharp point beside an arc")
    return tuple(out)


def _solved_terms(ss: SpanStation, piece: int) -> PieceTerms:
    """A piece's terms where its station leaves some derivative toward the span blank: each side's
    solve gives it as a weighted sum of the run's curves, over the product of their different
    denominators, and where the piece's two sides are solved differently the two are blended as set
    controls are: across a corner by the quintic smoothstep in the corner's psi, across a circle's
    whole quarter (item 7), and at a point by the squared components of its unit circle (item 10)."""
    p = ss.pieces[piece]
    position, own = _own_curve(ss, piece)
    sides: tuple[int, int] = p.sides
    spread, spread_w = np.zeros(1), np.ones(1)
    circle: np.ndarray | None = None
    if ss.is_point or ss.is_circle:
        num_p, _, w = _form(p.segment)
        if (p.t0, p.t1) != (0.0, 1.0):
            num_p, w = subdivide(num_p, p.t0, p.t1), subdivide(w, p.t0, p.t1)
        if ss.is_point:
            sides = _quarter_sides(bernstein_eval(num_p, 0.5) / float(bernstein_eval(w, 0.5)))
            if not _solved_alike(ss, *sides):
                circle = _in_run_parameter(ss, piece, np.column_stack([num_p, w]))
        else:
            q, num_g, den_g = _circle_spread(p, num_p, w)
            sides = (q, (q + 1) % 4)
            if not _solved_alike(ss, *sides):
                spread = _in_run_parameter(ss, piece, num_g)
                spread_w = _in_run_parameter(ss, piece, den_g)
    elif p.psi_middle is not None and not _solved_alike(ss, *sides):
        spread, spread_w = (_on_window(ss, x) for x in _psi_spread(p))
    elif p.psi is not None and not _solved_alike(ss, *sides):
        spread = _in_run_parameter(ss, piece, compose(QUINTIC_SPREAD, np.array(p.psi)))
        spread_w = _in_run_parameter(ss, piece, np.ones(len(spread)))
        if np.max(np.abs(spread_w - 1.0)) <= SAME_WEIGHT:
            spread_w = np.ones(1)
    blended = circle is not None or len(spread) > 1
    extra_part = next((x for x in ss.added if x.segment is p.segment), None)
    # At a point blended between its sides, what a slew gives is found apart from the rest.
    apart = circle is not None and _run_slews(ss, sides)
    parts = {
        (side, order, kept): _solved_parts(ss, piece, side, order, kept)
        for side in (set(sides) if blended else {sides[0]})
        for order in (0, 1)
        for kept in ((ACROSS, SLID) if apart else (ALL_PARTS,))
    }
    denominators = [own]
    for group in parts.values():
        for _, _, w in group:
            if not any(_same_denominator(w, x) for x in denominators):
                denominators.append(w)

    def over_all(num: np.ndarray, w: np.ndarray) -> np.ndarray:
        """The numerator `num` had over `w`, over every denominator instead."""
        taken = next(k for k, x in enumerate(denominators) if _same_denominator(w, x))
        for k, x in enumerate(denominators):
            if k != taken:
                num = bernstein_product(x, num)
        return num

    def derivative(
        side: int, order: int, kept: tuple[float, float] = ACROSS if apart else ALL_PARTS
    ) -> np.ndarray:
        total = np.zeros((1, 3))
        for weight, num, w in parts[side, order, kept]:
            total = _sum(total, weight * over_all(num, w))
        return total * ss.paces[side] if order == 0 else total

    c = over_all(position, own)
    weight = np.ones(1)
    for x in denominators:
        weight = bernstein_product(weight, x)
    out = []
    for order in (0, 1):
        first = derivative(sides[0], order)
        if not blended:
            if extra_part is not None:
                # Beside a square corner: the part the shared direction adds along the half side.
                ends = _part((extra_part.tau, extra_part.kappa)[order], p)
                if extra_part.tangent is None:
                    raise AssertionError("a cubic segment whose sides are solved apart")
                along = np.outer(
                    _in_run_parameter(ss, piece, ends), np.array([0.0, *extra_part.tangent])
                )
                first = _sum(first, bernstein_product(weight, along))
            out.append(first)
            continue
        second = derivative(sides[1], order)
        if circle is None:
            kept = _sum(bernstein_product(spread_w, first), -bernstein_product(spread, first))
            out.append(_sum(kept, bernstein_product(spread, second)))
            continue
        total = np.zeros((1, 3))
        for side, value in zip(sides, (first, second), strict=True):
            direction = SIDE_DIRECTIONS[side]
            along = circle[:, :2] @ direction
            axial = bernstein_product(bernstein_product(along, along), value[:, :1])
            whole = bernstein_product(circle[:, 2], circle[:, 2])
            across = bernstein_product(whole, value[:, 1:] @ direction)
            total = _sum(total, np.column_stack([axial, np.outer(across, direction)]))
            if apart:
                # A slew's part leaves each side along the circle, as `_point_terms` has it.
                onward = SIDE_DIRECTIONS[(side + 1) % 4]
                slid = bernstein_product(whole, derivative(side, order, SLID)[:, 1:] @ onward)
                total = _sum(total, np.outer(slid, [0.0, *onward]))
        out.append(total)
    if blended:
        extra = spread_w if circle is None else bernstein_product(circle[:, 2], circle[:, 2])
        c, weight = bernstein_product(extra, c), bernstein_product(extra, weight)
        denominators.append(extra)
    degree = max(len(x) - 1 for x in (c, *out))
    return PieceTerms(
        elevate(c, degree),
        elevate(out[0], degree),
        elevate(out[1], degree),
        weight,
        tuple(x for x in denominators if len(x) > 1),
    )


def _first_weight_one(t: PieceTerms) -> PieceTerms:
    """The same curves with a first weight of 1, as the denominators a solve leaves have."""
    k = t.w[0]
    return PieceTerms(t.c / k, t.d / k, t.e / k, t.w / k, t.denominators)


def _missing_factors(ta: PieceTerms, tb: PieceTerms) -> tuple[np.ndarray, np.ndarray]:
    """What each station's numerators of a span are multiplied by so that both are over one
    denominator: each the other's weight, or, where one's factors are known (`PieceTerms`), only the
    factors of the other's it does not have already: a run's stations share most of theirs, and two
    circles divided alike share all. The surface is the same and its degree lower."""
    if not ta.denominators and not tb.denominators:
        return tb.w, ta.w
    has = []
    for t in (ta, tb):
        factors = list(t.denominators)
        if not factors:
            _, w = _tidy(t.w, t.w)
            factors = [w] if len(w) > 1 else []
        has.append(factors)

    def lacking(mine: list[np.ndarray], theirs: list[np.ndarray]) -> np.ndarray:
        left = list(mine)
        out = np.ones(1)
        for x in theirs:
            match = next((k for k, y in enumerate(left) if _same_denominator(x, y)), None)
            if match is None:
                out = bernstein_product(out, x)
            else:
                left.pop(match)
        return out

    return lacking(has[0], has[1]), lacking(has[1], has[0])


def span_patch(a: SpanStation, b: SpanStation, piece: int) -> tuple[np.ndarray, np.ndarray]:
    """One piece of the quintic span, exactly: poles 6 x (M + 1) x 3 in m, the first index along
    the body, and weights 6 x (M + 1). The quintic's Bezier poles in s are C_a, C_a + D_a / 5,
    C_a + 2 D_a / 5 + E_a / 20 and their mirror at b (section 2.4, step 7); over the two stations'
    common denominator, w_a w_b where both set every control, each is a polynomial in v."""
    ta, tb = piece_terms(a, piece), piece_terms(b, piece)
    for_a, for_b = _missing_factors(ta, tb)
    # Two stations without known factors keep the weights they are written with; a shared factor is
    # matched with its first coefficient 1, so where one has any the numerators are scaled to that.
    if ta.denominators or tb.denominators:
        ta, tb = _first_weight_one(ta), _first_weight_one(tb)
    ca, da, ea = (bernstein_product(x, for_a) for x in (ta.c, ta.d, ta.e))
    cb, db, eb = (bernstein_product(x, for_b) for x in (tb.c, tb.d, tb.e))
    den = bernstein_product(ta.w, for_a)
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
    if isinstance(ss.pieces[piece].segment, sec.Spline):
        return _spline_plane_values(ss, piece, np.array([f]), normals)[0]
    key = (id(ss), piece)
    if key not in cache:
        cache[key] = _own_curve(ss, piece)
    c, w = cache[key]
    yz = bernstein_eval(c, f)[1:] / float(bernstein_eval(w, f))
    return np.array([n[1] * yz[0] + n[2] * yz[1] for n in normals])


def _spline_plane_values(
    ss: SpanStation, piece: int, at: np.ndarray, normals: Sequence[Vec]
) -> np.ndarray:
    """How far a fitted quarter's points are off each plane, a row for each place in `at`."""
    p, st = ss.pieces[piece], ss.station
    assert isinstance(p.segment, sec.Spline)
    yz = p.segment.points(p.t0 + (p.t1 - p.t0) * at) + [st.y_m, st.z_m]
    return yz @ np.array([n[1:] for n in normals]).reshape(-1, 2).T


def _circle_point(ss: SpanStation, piece: int, f: float) -> Vec:
    """A point station's unit circle at v fraction `f` of the piece, about its center."""
    seg = ss.pieces[piece].segment
    return seg.point(_arc_angle_fraction(seg, own_parameter(ss, piece, f))) - seg.center


@functools.cache
def _basis(count: int) -> np.ndarray:
    """The Bernstein basis of `count` coefficients at the samples mirror planes are looked for by."""
    return bernstein_basis(count - 1, np.linspace(0.0, 1.0, CROSSING_SAMPLES + 1))


def _breakpoints(ss: SpanStation, piece: int, normals: Sequence[Vec], cache: dict) -> list[float]:
    grid = np.linspace(0.0, 1.0, CROSSING_SAMPLES + 1)
    if ss.is_point:
        values = np.array([_plane_values(ss, piece, float(f), normals, cache) for f in grid])
    elif isinstance(ss.pieces[piece].segment, sec.Spline):
        values = _spline_plane_values(ss, piece, grid, normals)
    else:
        # All the samples at once: they are most of a body's time where it has many patches.
        _plane_values(ss, piece, 0.0, normals, cache)
        c, w = cache[id(ss), piece]
        yz = (_basis(len(c)) @ c)[:, 1:] / (_basis(len(w)) @ w)[:, None]
        values = yz @ np.array([n[1:] for n in normals]).reshape(-1, 2).T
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
#: A side whose speed along the body is below this fraction of the fastest of those its square
#: corners join it to has none, and cannot be scaled to theirs.
NO_SPEED = 1e-9


def refuse_corner_on_plane(
    definition: od.Segment, st: od.Station, section: sec.Section, label: str
) -> None:
    """Refuse a square corner on a mirror plane, which it cannot meet square, naming both."""
    for seg in section.segments:
        if not is_square_corner(seg):
            continue
        corner = seg.center + np.array([st.y_m, st.z_m])
        for plane in definition.mirror_planes:
            if abs(plane.normal[1] * corner[0] + plane.normal[2] * corner[1]) <= ON_PLANE_M:
                raise LoftRefused(
                    f"{label}: station {st.name!r} has a square corner on mirror plane "
                    f"{plane.name!r}, which it cannot meet square (oml.md section 3.4 item 3)"
                )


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
    if isinstance(st.section, SMOOTH) or all(
        isinstance(g, sec.Arc) and g.radius_m > 0 for g in section.segments
    ):
        return sides, (), (), []
    quarters = _quarters(section)
    square = _square_quarters(quarters)
    if not any(square):
        return sides, (), (), []
    refuse_corner_on_plane(definition, st, section, label)
    speeds = [float(c.components[0]) for c in sides]
    paces = _equal_speeds(st, square, speeds, label)
    out = tuple(
        c if pace == 1.0 else replace(c, strength=c.strength * pace)
        for c, pace in zip(sides, paces, strict=True)
    )
    notes = [
        f"{label}: at station {st.name!r} the {_SIDES[k].value} side takes strength "
        f"{out[k].strength:.6g} for {sides[k].strength:.6g}, so that the sides its square corners "
        "join leave at one speed along the body (oml.md section 3.3)"
        for k in range(4)
        if paces[k] != 1.0
    ]
    at = {}
    for q, quarter in enumerate(quarters):
        for side, n in ((q, quarter[0].normal(1.0)), ((q + 1) % 4, quarter[-1].normal(0.0))):
            if square[q]:
                cp, cn, ct, ep, en, et = scale_m * out[side].components
                t = np.array([n[1], -n[0]])
                at[q, side] = (
                    np.array([cp, *(cn * n + ct * t)]),
                    np.array([ep, *(en * n + et * t)]),
                )
    sharp, added = _shared_at_corners(st, quarters, square, at, scale_m, label)
    return out, sharp, added, notes


def _square_quarters(quarters: Sequence[Sequence[sec.Segment]]) -> list[bool]:
    return [len(q) == 3 and is_square_corner(q[1]) for q in quarters]


def _equal_speeds(
    st: od.Station, square: Sequence[bool], speeds: Sequence[float], label: str
) -> tuple[float, ...]:
    """What each side's first derivative is multiplied by so that the sides joined through square
    corners leave the station at their mean speed along the body; exactly 1 where nothing changes."""
    group = list(range(4))

    def root(k: int) -> int:
        while group[k] != k:
            k = group[k]
        return k

    for q in range(4):
        if square[q]:
            group[root((q + 1) % 4)] = root(q)
    paces = [1.0] * 4
    for r in {root(k) for k in range(4)}:
        members = [k for k in range(4) if root(k) == r]
        mean = sum(speeds[k] for k in members) / len(members)
        fastest = max(abs(speeds[k]) for k in members)
        for k in members:
            if abs(speeds[k] - mean) <= SAME_PART * abs(mean):
                continue
            if abs(speeds[k]) <= NO_SPEED * fastest or speeds[k] * mean <= 0.0:
                raise LoftRefused(
                    f"{label}: station {st.name!r}'s {_SIDES[k].value} side leaves with no speed "
                    "forward along the body, so nothing scales it to the speed of the sides its "
                    "square corners join it to"
                )
            paces[k] = mean / speeds[k]
    return tuple(paces)


def _shared_at_corners(
    st: od.Station,
    quarters: Sequence[Sequence[sec.Segment]],
    square: Sequence[bool],
    at: Mapping[tuple[int, int], tuple[Vec, Vec]],
    scale_m: float,
    label: str,
) -> tuple[tuple[SharpPoint, ...], tuple[SideAddition, ...]]:
    """The one first and second derivative at each square corner, and what each adds along its two
    sides (oml_loft.md section 4.5). `at[q, side]` holds the two derivatives a side has of its own at
    quarter q's corner, with any part along the side included."""
    sharp = []
    tau_at: dict[tuple[int, int], tuple[float, float]] = {}
    for q, quarter in enumerate(quarters):
        if not square[q]:
            continue
        first, after = quarter[0], quarter[-1]
        a_side, b_side = q, (q + 1) % 4
        (da, ea), (db, eb) = at[q, a_side], at[q, b_side]
        na, nb = first.normal(1.0), after.normal(0.0)
        c = float(na @ nb)

        def solve(x: float, y: float, na=na, nb=nb, c=c) -> Vec:
            return (x - c * y) / (1 - c * c) * na + (y - c * x) / (1 - c * c) * nb

        if abs(ea[0] - eb[0]) > SAME_PART * scale_m:
            raise LoftRefused(
                f"{label}: station {st.name!r}'s {_SIDES[a_side].value} and "
                f"{_SIDES[b_side].value} sides' second derivatives along the body differ at "
                "their square corner, which no one second derivative can give both "
                "(OQ-DES-OML71)"
            )
        pv, qv = (solve(float(x[1:] @ na), float(y[1:] @ nb)) for x, y in ((da, db), (ea, eb)))
        sharp.append(SharpPoint(quarter[1], np.array([da[0], *pv]), np.array([ea[0], *qv])))
        for side, end, seg, d, e in ((a_side, 1, first, da, ea), (b_side, 0, after, db, eb)):
            tau_at[side, end] = (
                float((pv - d[1:]) @ seg.direction),
                float((qv - e[1:]) @ seg.direction),
            )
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
    return tuple(sharp), tuple(added)


def _both_ways(pieces: Sequence[Piece]) -> tuple[list[tuple[int, Piece]], list[tuple[int, Piece]]]:
    """The pieces numbered, backward and forward: keyed by segment, the first keeps each segment's
    first piece and the second its last."""
    forward = list(enumerate(pieces))
    return forward[::-1], forward


def solved_sharp_points(
    definition: od.Segment, ss: SpanStation, label: str
) -> tuple[SpanStation, list[str]]:
    """A solved station's square corners, by the rule of `sharp_points`: each side's derivatives are
    the ones its own solve finds, scaled to the joined sides' mean speed along the body, and at each
    corner both sides take the one that lies in both their surfaces. The run's other stations keep
    the derivatives their own solves gave them, so one corner changes nothing beyond its station."""
    quarters = _quarters(ss.section)
    square = _square_quarters(quarters)
    if not any(square):
        return ss, []
    refuse_corner_on_plane(definition, ss.station, ss.section, label)
    # The piece a half side starts on and the one it ends on: one, unless the span cuts it.
    starts, ends = ({id(p.segment): k for k, p in order} for order in _both_ways(ss.pieces))
    speeds = [float(_found(ss, starts[id(quarters[k][0])], 0.0, k)[0][0]) for k in range(4)]
    paces = _equal_speeds(ss.station, square, speeds, label)
    ss = replace(ss, paces=paces)
    at = {}
    for q, quarter in enumerate(quarters):
        if square[q]:
            at[q, q] = _found(ss, ends[id(quarter[0])], 1.0, q)
            after = (q + 1) % 4
            at[q, after] = _found(ss, starts[id(quarter[-1])], 0.0, after)
    sharp, added = _shared_at_corners(ss.station, quarters, square, at, ss.scale_m, label)
    notes = [
        f"{label}: at station {ss.station.name!r} the {_SIDES[k].value} side's direction is scaled "
        f"by {paces[k]:.6g}, so that the sides its square corners join leave at one speed along "
        "the body (oml.md section 3.3)"
        for k in range(4)
        if paces[k] != 1.0
    ]
    return replace(ss, sharp=sharp, added=added), notes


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
    """One span laid out: its two stations, ready to build, and the label refusals name it by.
    `found` says one of them has controls the loft found at its sides' middles (`as_built`)."""

    index: int
    a: SpanStation
    b: SpanStation
    label: str
    notes: tuple[str, ...] = ()
    found: bool = False


def line_settings(definition: od.Segment) -> tuple[list[lw.Setting], ...]:
    """What every station states along each side's lengthwise lines, by side."""
    stations = definition.stations
    out = []
    written = [
        any(
            c.angle_rad is not None or c.curvature is not None
            for d in od.Direction
            for c in st.controls[d].values()
        )
        for st in stations
    ]
    for side in od.Side:
        line = []
        for st, as_written in zip(stations, written, strict=True):
            before, after = (
                st.controls[d][side] for d in (od.Direction.PREVIOUS, od.Direction.NEXT)
            )
            line.append(
                lw.Setting(
                    st.continuity,
                    (before.angle_rad is not None, after.angle_rad is not None),
                    (before.curvature is not None, after.curvature is not None),
                    as_written,
                )
            )
        out.append(line)
    return tuple(out)


def layout_run(settings: Sequence[Sequence[lw.Setting]], i: int) -> tuple[int, int]:
    """The first and last station of the run span i belongs to: the spans joined through stations
    that leave a derivative on any side to be found, which one layout must serve."""
    first, last = i, i + 1
    end = len(settings[0]) - 1
    while first > 0 and any(lw.joins(line[first]) for line in settings):
        first -= 1
    while last < end and any(lw.joins(line[last]) for line in settings):
        last += 1
    return first, last


def _run_shares(
    definition: od.Segment, first: int, pieces: Sequence[Sequence[Piece]]
) -> list[float]:
    """Each piece's share of v: the run's stations' lengths averaged, over the sum (item 1). A point
    has no length, so it takes its neighbors' proportions (item 10)."""
    lengths = [
        [piece_length(p) for p in station]
        for k, station in enumerate(pieces)
        if not isinstance(definition.stations[first + k].section, od.Point)
    ]
    mean = [sum(column) / len(column) for column in zip(*lengths, strict=True)]
    total = sum(mean)
    return [m / total for m in mean]


def as_built(definition: od.Segment) -> tuple[od.Segment, frozenset[int]]:
    """The definition with every blank control the loft finds at the sides' middles set, and which
    stations those are (section 3.3, "How blank controls are found"; OQ-DES-OML37).

    A station between a span that touches a free-form station and one that does not has two layouts,
    so a run through it has none. On each side that shares a derivative across it, the whole run is
    solved along the line through the sides' middles alone, which needs no layout. The direction
    found there becomes the side's angle, strength and slew, and the part of the second derivative a
    curvature can express, across the direction and in its plane with the normal, its curvature."""
    settings = line_settings(definition)
    spans = [touches_free_form(definition, i) for i in range(len(definition.stations) - 1)]
    two_sided = [
        k
        for k in range(1, len(spans))
        if spans[k - 1] != spans[k] and any(lw.joins(line[k]) for line in settings)
    ]
    if not two_sided:
        return definition, frozenset()
    stations = list(definition.stations)
    for k in two_sided:
        first, last = layout_run(settings, k)
        weights = run_weights(definition, settings, first, last)
        st = definition.stations[k]
        controls = {d: dict(sides) for d, sides in st.controls.items()}
        scale = length_scale_m(definition, k)
        for q, side in enumerate(od.Side):
            if not lw.joins(settings[q][k]):
                continue
            rows = weights[q] @ _seen_from(
                definition, k, first, last, _middle_values(definition, first, last, q)
            )
            near = _span_label(definition.stations[k - 1], st)
            _, normal, along = ff.middle(st, _section_or_none(st, near), q)
            normal = _across(normal)
            for d, direction in enumerate((od.Direction.PREVIOUS, od.Direction.NEXT)):
                at = lw.VALUES * (k - first) + d
                was = controls[direction][side]
                found = _as_controls(rows[at], rows[at + 2], normal, along, scale)
                if found is None:
                    raise LoftRefused(
                        f"{_span_label(definition.stations[k - 1 + d], definition.stations[k + d])}: "
                        f"the loft finds no speed forward along the body at the middle of "
                        f"{st.name!r}'s {side.value} side; set a control, or move a station"
                    )
                if was.angle_rad is not None:
                    found = replace(was, curvature=found.curvature)
                elif side in (od.Side.BOTTOM, od.Side.LEFT):
                    # A slew is entered negated there (section 3.3, "The slew").
                    found = replace(found, slew_rad=-(found.slew_rad or 0.0))
                if was.curvature is not None:
                    found = replace(found, curvature=was.curvature)
                controls[direction][side] = found
        stations[k] = replace(st, controls=controls)
    return replace(definition, stations=tuple(stations)), frozenset(two_sided)


def _as_controls(d: Vec, e: Vec, normal: Vec, along: Vec, scale_m: float) -> od.SideControls | None:
    """A first and a second derivative along the body as the controls that give them, the slew as it
    turns toward the way the section runs; None where the first does not run forward."""
    forward, up = float(d[0]), float(d[1:] @ normal)
    aside = float(d[1:] @ along)
    speed = float(np.linalg.norm([forward, up, aside]))
    if forward <= NO_SPEED * scale_m:
        return None
    level = math.hypot(forward, aside)
    angle, slew = math.atan2(up, level), math.atan2(aside, forward)
    if abs(slew) <= SAME_PART:
        slew = 0.0
    # The unit vector a curvature acts along: across the direction, in its plane with the normal.
    curvature = (
        math.cos(angle) * float(e[1:] @ normal)
        - math.sin(angle) * (math.cos(slew) * float(e[0]) + math.sin(slew) * float(e[1:] @ along))
    ) / scale_m
    return od.SideControls(angle, speed / scale_m, slew, curvature)


def _moves_from(definition: od.Segment, k: int, first: int, last: int) -> tuple[pl.Placement, ...]:
    """The move of each station from `first` to `last` from where the loft lays it out to where it
    sits from station k, in the frame station k is laid out in; empty where all sit where they are
    laid out."""
    if not definition.moved:
        return ()
    at = station_places(definition)
    back = pl.inverse(at[k])
    return tuple(pl.compose(back, at[j]) for j in range(first, last + 1))


def station_places(definition: od.Segment) -> list[pl.Placement]:
    """For each station, the move from where the loft lays it out, unturned and, in a stack, at its
    distance along a straight axis, to where it sits in the segment (oml.md section 3.11)."""
    if not definition.moved:
        return [pl.IDENTITY] * len(definition.stations)
    return [
        pl.compose(at, (np.eye(3), np.array([-st.x_m, -st.y_m, -st.z_m])))
        for at, st in zip(pl.stations(definition), definition.stations, strict=True)
    ]


def _seen_from(
    definition: od.Segment, k: int, first: int, last: int, values: np.ndarray
) -> np.ndarray:
    """A run's points and derivatives, ordered as `lengthwise.weights` takes them, in the frame of
    station k."""
    n, out = last - first + 1, values.copy()
    for j, (turn, shift) in enumerate(_moves_from(definition, k, first, last)):
        of_j = slice(n + lw.VALUES * j, n + lw.VALUES * (j + 1))
        out[j] = turn @ values[j] + shift
        out[of_j] = values[of_j] @ turn.T
    return out


def _section_or_none(st: od.Station, label: str) -> sec.Section:
    """The section `ff.middle` needs of a station: its own where its sides' middles have to be
    looked for on it, and an empty one where its type alone gives them."""
    looked_for = isinstance(st.section, od.FreeForm | od.SuperEllipse | od.Airfoil)
    return _built(st, label) if looked_for else sec.Section(())


def _across(normal: Vec) -> Vec:
    """The vector whose product with a derivative is its part along a side's outward normal, from
    what `ff.middle` gives: at a sharp point the one direction both sides share, longer than 1."""
    return normal / float(normal @ normal)


def _middle_values(definition: od.Segment, first: int, last: int, side: int) -> np.ndarray:
    """The run's points and set derivatives at the middle of one side, in the order
    `lengthwise.weights` takes them."""
    n = last - first + 1
    values = np.zeros(((1 + lw.VALUES) * n, 3))
    for k in range(n):
        st = definition.stations[first + k]
        center = np.array([st.x_m, st.y_m, st.z_m])
        if isinstance(st.section, od.Point):
            point, normal, along = (
                np.zeros(2),
                SIDE_DIRECTIONS[side],
                SIDE_DIRECTIONS[(side + 1) % 4],
            )
        else:
            near = min(max(first + k - 1, first), last - 1)
            label = _span_label(*definition.stations[near : near + 2])
            section = _section_or_none(st, label)
            point, normal, along = ff.middle(st, section, side)
        frame = np.array([AXIS, [0.0, *normal], [0.0, *along]])
        values[k] = center + np.array([0.0, *point])
        scale = length_scale_m(definition, first + k)
        for d, direction in enumerate((od.Direction.PREVIOUS, od.Direction.NEXT)):
            parts = scale * given_controls(st, direction).sides[side].components
            values[n + lw.VALUES * k + d] = parts[:3] @ frame
            values[n + lw.VALUES * k + 2 + d] = parts[3:] @ frame
    return values


@dataclass(frozen=True, slots=True)
class _Run:
    """The run of spans one layout serves: its first station, every station's section and pieces, and
    either, for a run that touches free-form stations, the pieces' boundaries in t, or the pieces
    whose speeds the others match and the shares of v."""

    first: int
    sections: tuple[sec.Section, ...]
    pieces: tuple[tuple[Piece, ...], ...]
    t: tuple[float, ...] = ()
    reference: tuple[Piece, ...] = ()
    share: tuple[float, ...] = ()
    #: Which stations keep their own parameter (item 13): none in a run without a smooth section.
    own: tuple[bool, ...] = ()


def _run(definition: od.Segment, first: int, last: int, in_t: bool) -> _Run:
    if in_t:
        sections, pieces, t = run_in_t(definition, first, last)
        return _Run(first, sections, pieces, t)
    kinds = [st.section for st in definition.stations[first : last + 1]]
    if any(isinstance(x, SMOOTH) for x in kinds):
        sections, pieces, shares_ = run_with_smooth(definition, first, last)
        own = tuple(isinstance(x, (*SMOOTH, od.Circle, od.Point)) for x in kinds)
        return _Run(first, sections, pieces, (), pieces[own.index(True)], shares_, own)
    sections = run_sections(definition, first, last)
    pieces = run_pieces(sections)
    share = _run_shares(definition, first, pieces)
    return _Run(first, sections, pieces, (), tuple(_speed_reference(pieces)), tuple(share))


def _laid_station(
    definition: od.Segment, run: _Run, k: int, toward: od.Direction, label: str
) -> tuple[SpanStation, bool, list[str]]:
    """Station k of a run laid out toward one neighbor, whether it sets every control toward it, and
    what was changed to build it."""
    st = definition.stations[k]
    own, section = run.pieces[k - run.first], run.sections[k - run.first]
    given = given_controls(st, toward)
    scale = length_scale_m(definition, k)
    sides: tuple[SideControl, ...] = given.sides
    sharp: tuple[SharpPoint, ...] = ()
    added: tuple[SideAddition, ...] = ()
    said: list[str] = []
    own_parameter_kept = bool(run.own) and run.own[k - run.first]
    if isinstance(st.section, (*od.LABELED, *SMOOTH)):
        if any(len(set(x)) > 1 for x in (given.sides, given.direction, given.curvature)):
            raise _differing_free_form(st, label)
        if isinstance(st.section, (*od.LABELED, *SMOOTH)):
            added = uniform_additions(section, sides[0], scale, st.name)
    elif given.whole and not own_parameter_kept:
        sides, sharp, added, said = sharp_points(definition, st, section, sides, scale, label)
    factors: Sequence[float] = ()
    slopes: tuple[tuple[float, float], ...] = ()
    if not run.t and not own_parameter_kept:
        factors = corner_factors(own, run.reference, label, run.share if run.own else ())
        slopes, _ = end_slopes(own, own, label, factors, run.share)
    return (
        SpanStation(
            st,
            section,
            own,
            sides,
            scale,
            isinstance(st.section, od.Circle),
            slopes,
            tuple(factors) if any(m != 1.0 for m in factors) else (),
            isinstance(st.section, od.Point),
            sharp,
            added,
            t=run.t,
        ),
        given.whole,
        said,
    )


def _differing_free_form(st: od.Station, label: str) -> LoftRefused:
    return LoftRefused(
        f"{label}: {st.name!r} is a {od.TYPE_NAMES[type(st.section)]} whose four sides carry "
        "different controls, set or found, and how they are spread around a section without corners "
        "is not decided (OQ-DES-OML95)"
    )


def layout(definition: od.Segment, i: int) -> Span:
    """Span i of the definition, laid out by the decided rules, or refused naming it.

    A half side's polynomial has the degree its own length needs at each station. With a control
    blank the side may be shorter between two stations than at either, and then runs backward along
    itself there. So where a run has a steep side, the degree goes up, at every station of the run
    alike, until no straight piece does (oml_loft.md section 3.2)."""
    span = _layout(definition, i, 0)
    if not (_steep(span) and any(ss.solved is not None for ss in (span.a, span.b))):
        return span
    first, last = layout_run(line_settings(as_built(definition)[0]), i)
    for known, run_start, least in _SIDE_DEGREES:
        if known is definition and run_start == first:
            return _layout(definition, i, least)
    for least in range(MAX_DEGREE):
        run = [_layout(definition, k, least) for k in range(first, last)]
        if not any(_side_runs_backward(p) for x in run for p in _patches(definition, x)):
            _SIDE_DEGREES.append((definition, first, least))
            return run[i - first]
    raise AssertionError("a patch above FreeCAD's degree is refused before this")


#: The degrees `layout` found last, by the definition, which is never changed, and its run's first
#: station: one loft asks for every span of a run, and each search lays the whole run out.
_SIDE_DEGREES: deque[tuple[od.Segment, int, int]] = deque(maxlen=16)


def _steep(span: Span) -> bool:
    """Whether a half side's polynomial anywhere in the span's run is above the cubic."""
    stations = [span.a, span.b]
    for ss in (span.a, span.b):
        if ss.solved is not None:
            stations += [x for towards in ss.solved.run for x in towards if x is not None]
    return any(max(x) > CUBIC_SLOPE_LIMIT for ss in stations for x in ss.end_slopes)


def _layout(definition: od.Segment, i: int, side_degree: int) -> Span:
    """Span i laid out with a steep half side's polynomials of at least one degree."""
    label = _span_label(definition.stations[i], definition.stations[i + 1])
    definition, found_at = as_built(definition)
    settings = line_settings(definition)
    first, last = layout_run(settings, i)
    run = _run(definition, first, last, touches_free_form(definition, i))
    notes: list[str] = []
    ends = []
    for k, toward in ((i, od.Direction.NEXT), (i + 1, od.Direction.PREVIOUS)):
        ss, whole, said = _laid_station(definition, run, k, toward, label)
        ss = replace(ss, side_degree=side_degree)
        ends.append((ss, whole))
        notes.extend(said)
    if not all(whole for _, whole in ends):
        n = last - first + 1

        def towards(k: int, direction: od.Direction) -> SpanStation:
            ss = _laid_station(definition, run, k, direction, label)[0]
            return replace(ss, side_degree=side_degree)

        laid = tuple(
            (
                towards(k, od.Direction.PREVIOUS) if k > first else None,
                towards(k, od.Direction.NEXT) if k < last else None,
            )
            for k in range(first, last + 1)
        )
        weights = run_weights(definition, settings, first, last)
        cache: dict = {}
        for e, (ss, whole) in enumerate(ends):
            if whole:
                continue
            at = lw.VALUES * (i + e - first)
            rows = (
                [at + lw.D_PREVIOUS, at + lw.E_PREVIOUS] if e else [at + lw.D_NEXT, at + lw.E_NEXT]
            )
            if any(w.shape != (lw.VALUES * n, (1 + lw.VALUES) * n) for w in weights):
                raise AssertionError("the run's weights are not the run's size")
            found = Solved(
                laid,
                tuple(w[rows] for w in weights),
                _moves_from(definition, i + e, first, last),
                cache,
            )
            solved = replace(ss, added=(), solved=found)
            if isinstance(ss.station.section, (*od.LABELED, *SMOOTH)):
                # Every side's solve already leaves each sharp point in one direction.
                if not all(_solved_alike(solved, 0, side) for side in range(1, 4)):
                    raise _differing_free_form(ss.station, label)
                ends[e] = (solved, whole)
                continue
            if run.own and run.own[i + e - first]:
                ends[e] = (solved, whole)  # a circle or a point: no corner to share
                continue
            joined, said = solved_sharp_points(definition, solved, label)
            ends[e] = (joined, whole)
            notes.extend(said)
    return Span(i, ends[0][0], ends[1][0], label, tuple(notes), bool(found_at & {i, i + 1}))


def run_weights(
    definition: od.Segment,
    settings: Sequence[Sequence[lw.Setting]],
    first: int,
    last: int,
    measures: Sequence[int] = lw.LEAST_JERK,
) -> tuple[np.ndarray, ...]:
    """Each side's weights over the run from station `first` to `last` (`lengthwise.weights`), its
    spans counted by their lengths (OQ-DES-OML32)."""
    st = definition.stations
    lengths = [span_length_m(st[k], st[k + 1]) for k in range(first, last)]
    return tuple(lw.weights(line[first : last + 1], lengths, measures) for line in settings)


def mirror_normals(definition: od.Segment) -> list[Vec]:
    return [np.array(p.normal) for p in definition.mirror_planes]


def runs_backward(patch: Patch) -> bool:
    """Whether the surface runs backward along the body anywhere on the patch. The stations lie
    across the body and the weights are the same along it, so the rate along the body is a
    polynomial over a positive one: where all its Bernstein coefficients are positive it is, and
    where not the patch is halved until they are or a corner, which the surface reaches, is
    negative."""
    along = patch.poles[..., 0] * patch.weights
    rate = (len(along) - 1) * np.diff(along, axis=0)
    floor = -BACKWARD * float(np.max(np.abs(rate)))
    todo = [rate]
    while todo:
        c = todo.pop()
        if c.min() >= floor:
            continue
        if min(c[0, 0], c[0, -1], c[-1, 0], c[-1, -1]) < floor:
            return True
        for rows in (subdivide(c, 0.0, 0.5), subdivide(c, 0.5, 1.0)):
            todo += [subdivide(rows.T, 0.0, 0.5).T, subdivide(rows.T, 0.5, 1.0).T]
    return False


def span_patches(definition: od.Segment, i: int) -> list[Patch]:
    """Every patch of span i inside the symmetry cell, each piece cut exactly where the cell's
    boundary crosses it. Refused, naming the span, where a patch would exceed FreeCAD's degree, and
    where a span with a blank control comes out running backward along the body (OQ-DES-OML32)."""
    return _patches(definition, layout(definition, i))


def _patches(definition: od.Segment, span: Span) -> list[Patch]:
    """Every patch of a span laid out, inside the symmetry cell."""
    i = span.index
    ranges = cell_ranges(span.a, span.b, mirror_normals(definition), span.label)
    out = []
    whole: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for piece, lo, hi in ranges:
        if all(
            any(x.segment is ss.pieces[piece].segment for x in ss.sharp) for ss in (span.a, span.b)
        ):
            # Between two square corners a corner piece has no area, whatever the rest of the run has.
            continue
        breaks = patch_breaks((span.a, span.b), piece)
        if breaks:
            inner = [f for f in breaks if lo + SAME_CUT < f < hi - SAME_CUT]
            parts = []
            for f0, f1 in zip([lo, *inner], [*inner, hi], strict=True):
                poles, weights = span_patch(
                    windowed(span.a, f0, f1), windowed(span.b, f0, f1), piece
                )
                parts.append(Patch(i, piece, (f0, f1), poles, weights))
        else:
            if piece not in whole:
                whole[piece] = span_patch(span.a, span.b, piece)
            poles, weights = whole[piece]
            hom = np.concatenate([poles * weights[..., None], weights[..., None]], axis=2)
            cut = np.array([subdivide(row, lo, hi) for row in hom])
            parts = [Patch(i, piece, (lo, hi), cut[..., :3] / cut[..., 3:], cut[..., 3])]
        for patch in parts:
            _refuse_patch(definition, span, patch)
            out.append(patch)
    return out


def _refuse_patch(definition: od.Segment, span: Span, patch: Patch) -> None:
    """Refuse a patch above FreeCAD's degree, or one that runs backward where a control is blank."""
    piece = patch.piece
    if max(patch.degrees) > MAX_DEGREE:
        raise LoftRefused(
            f"{span.label}: piece {piece}'s patch has degree {patch.degrees}, above "
            f"FreeCAD's {MAX_DEGREE}"
        )
    blank = span.found or any(ss.solved is not None for ss in (span.a, span.b))
    # With its stations turned a body may turn back on itself, so it has no one way forward.
    if not definition.moved and blank and runs_backward(patch):
        raise LoftRefused(
            f"{span.label}: with its blank controls found, the surface runs backward along "
            f"the body on piece {piece}; set a control, or move a station"
        )


#: Where each patch is looked at for a fold, in fractions of it: along the body, and around it.
FOLD_ALONG, FOLD_AROUND = np.linspace(0.0, 1.0, 17), np.linspace(0.0, 1.0, 9)
#: How far backward a section has to run, over the square of its speed, to be a fold: past rounding.
FOLD_SHARE = 1e-6
#: How far, in m, a section's points are from one line for it to be straight there: rounding only.
STRAIGHT_M = 1e-11


def _going_back(patch: Patch) -> list[Vec]:
    """The points (m) of each of the sections looked at across a patch that runs backward anywhere,
    against the way both its ends go around."""
    hom = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], axis=2)
    along = bernstein_basis(hom.shape[0] - 1, FOLD_ALONG)
    m = hom.shape[1] - 1
    point = np.einsum("si,ijk,fj->sfk", along, hom, bernstein_basis(m, FOLD_AROUND))
    rate = np.einsum(
        "si,ijk,fj->sfk", along, m * np.diff(hom, axis=1), bernstein_basis(m - 1, FOLD_AROUND)
    )
    around = (rate[..., :3] * point[..., 3:] - point[..., :3] * rate[..., 3:]) / point[..., 3:] ** 2
    share = FOLD_ALONG[:, None, None]
    ahead = (1.0 - share) * around[:1] + share * around[-1:]
    back = ((around * ahead).sum(2) < -FOLD_SHARE * (ahead * ahead).sum(2)).any(axis=1)
    return [at[:, :3] / at[:, 3:] for at in point[back]]


def _side_runs_backward(patch: Patch) -> bool:
    """Whether a section runs backward along a straight line anywhere on a patch."""
    return any(_off_line_m(points) <= STRAIGHT_M for points in _going_back(patch))


def folds(patch: Patch) -> bool:
    """Whether the sections across a patch run backward anywhere but along a straight line. An inward angle moves each point along its own normal, so where a section curves more
    tightly than that the points cross over, and the surface folds (oml.md section 3.3). Where the
    section is straight, running backward covers the same line again and folds nothing."""
    return any(_off_line_m(points) > STRAIGHT_M for points in _going_back(patch))


def _off_line_m(points: np.ndarray) -> float:
    """How far points lie from the line through the first of them and the one farthest from it."""
    apart = points - points[0]
    far = apart[np.linalg.norm(apart, axis=1).argmax()]
    size = float(np.linalg.norm(far))
    return float(np.linalg.norm(np.cross(apart, far / size), axis=1).max()) if size else 0.0


def refuse_folds(definition: od.Segment, patches: Sequence[Patch]) -> None:
    """Raises LoftRefused where the surface folds over itself. FreeCAD calls such a solid valid, and
    then cuts it wrongly without saying so."""
    for p in patches:
        if folds(p):
            a, b = definition.stations[p.span : p.span + 2]
            raise LoftRefused(
                f"{definition.name!r}: between {a.name!r} and {b.name!r} the surface folds over "
                "itself: an angle moves its points past one another, inward of the section's "
                "tightest curve or beside a tip. How it is built there is not decided (oml.md OQ-DES-OML103); a "
                "smaller angle or strength, or a larger radius, does not fold"
            )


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
        t = float(bernstein_eval(reparameterization(*slopes, ss.side_degree), f))
    else:
        t = factor * f / ((1.0 - f) + factor * f)
    return p.t0 + (p.t1 - p.t0) * t


def _arc_angle_fraction(seg: sec.Arc | sec.EllipseArc, t: float) -> float:
    """The fraction of an arc's angle at its rational quadratic's own parameter t, the inverse of
    `_rational_turn_param` where it has no pace, computed from the quadratic itself."""
    half = abs(seg.turn_rad) / 2
    if half == 0.0:  # a circle's corner in a square corner's proportions: it does not turn
        return t
    w = math.cos(half)
    k = seg.pace if isinstance(seg, sec.EllipseArc) else 1.0
    b0, b1, b2 = (1 - t) ** 2, 2 * t * (1 - t) * w * k, t * t * k * k
    x = (b0 + b2) * math.cos(half) + b1 / math.cos(half)
    y = (b2 - b0) * math.sin(half)
    return (math.atan2(y, x) + half) / (2 * half)


def _defined_terms(ss: SpanStation, piece: int, f: float) -> tuple[Vec, Vec, Vec]:
    """A station's point and its first and second derivative along the body at v fraction `f` of a
    piece, by their definitions: the point and true normal from the segment (an arc by
    trigonometry, a transition by its Bezier and derivative), and the controls blended by
    `definition.corner_spread`."""
    p = ss.pieces[piece]
    seg = p.segment
    st = ss.station
    if ss.is_point:
        q = _circle_point(ss, piece, f)
        c = np.array([st.x_m, st.y_m, st.z_m])
        d, e = np.zeros(3), np.zeros(3)
        for side in _quarter_sides(q):
            direction = np.array([0.0, *SIDE_DIRECTIONS[side]])
            onward = np.array([0.0, *SIDE_DIRECTIONS[(side + 1) % 4]])
            along = float(q @ SIDE_DIRECTIONS[side])
            if ss.solved is not None:
                for out, value, slid in zip(
                    (d, e),
                    _found(ss, piece, f, side, ACROSS),
                    _found(ss, piece, f, side, SLID),
                    strict=True,
                ):
                    out += along**2 * value[0] * AXIS + float(value @ direction) * direction
                    out += float(slid @ onward) * onward
                continue
            cp, cn, ct, ep, en, et = ss.scale_m * ss.sides[side].components
            d += cp * along**2 * AXIS + along * (cn * direction + ct * onward)
            e += ep * along**2 * AXIS + along * (en * direction + et * onward)
        return c, d, e
    sharp = next((x for x in ss.sharp if x.segment is seg), None)
    if sharp is not None:
        return np.array([st.x_m, seg.center[0] + st.y_m, seg.center[1] + st.z_m]), sharp.d, sharp.e
    t = own_parameter(ss, piece, f)
    g = _arc_angle_fraction(seg, t) if isinstance(seg, sec.Arc | sec.EllipseArc) else t
    point = seg.point(g)
    if not isinstance(seg, sec.Bezier):
        n = seg.normal(g)
    elif ss.solved is None and any(np.any(ss.sides[i].components[[1, 2, 4, 5]]) for i in p.sides):
        rate = _bernstein_derivative_eval(seg.poles, t)
        n = np.array([-rate[1], rate[0]]) / bernstein_eval(ff.quintic_speed(seg, st.name), t)
    else:
        n = np.zeros(2)
    c = np.array([st.x_m, point[0] + st.y_m, point[1] + st.z_m])
    sides, psi = p.sides, 0.0
    if isinstance(seg, sec.Arc) and ss.is_circle:
        # Across the whole quarter (item 7); the same as anywhere else where the sides agree.
        q_index, fraction = _quarter_of(
            seg.point(_arc_angle_fraction(seg, _middle(p))) - seg.center
        )
        _, fraction = _turned_from(q_index, point - seg.center)
        sides, psi = (q_index, (q_index + 1) % 4), _rational_turn_param(math.pi / 2, fraction)
    elif p.psi is not None:
        local = (t - p.t0) / (p.t1 - p.t0)
        psi = p.psi[0] + (p.psi[1] - p.psi[0]) * local
        if p.psi_middle is not None:
            mu = (p.psi_middle - p.psi[0]) / (p.psi[1] - p.psi_middle)
            psi = ((1 - local) * p.psi[0] + mu * local * p.psi[1]) / (1 - local + mu * local)
    spread = od.corner_spread(min(1.0, max(0.0, psi)))
    if ss.solved is not None:
        (da, ea), (db, eb) = (_found(ss, piece, f, side) for side in sides)
        d, e = (1 - spread) * da + spread * db, (1 - spread) * ea + spread * eb
    else:
        first, second = (ss.sides[side].components for side in sides)
        frame = np.array([AXIS, [0.0, n[0], n[1]], [0.0, n[1], -n[0]]])
        parts = ss.scale_m * ((1 - spread) * first + spread * second)
        d, e = parts[:3] @ frame, parts[3:] @ frame
    extra = next((x for x in ss.added if x.segment is seg), None)
    if extra is not None:
        tangent = np.array([n[1], -n[0]]) if extra.tangent is None else extra.tangent
        along3 = np.array([0.0, *tangent])
        d = d + (extra.tau[0] + (extra.tau[1] - extra.tau[0]) * t) * along3
        e = e + (extra.kappa[0] + (extra.kappa[1] - extra.kappa[0]) * t) * along3
    return c, d, e


def _middle(p: Piece) -> float:
    return (p.t0 + p.t1) / 2


def _turned_from(quarter: int, direction: Vec) -> tuple[int, float]:
    """A direction's fraction of the turn across a given quarter, 0 and 1 at its ends."""
    angle = math.atan2(direction[1], direction[0])
    turned = (SIDE_ANGLES_RAD[quarter] - angle) % (2 * math.pi)
    if turned > 1.5 * math.pi:
        turned -= 2 * math.pi
    return quarter, min(1.0, max(0.0, turned / (math.pi / 2)))


def _run_values(
    solved: Solved,
    piece: int,
    f: float,
    side: int,
    kept: tuple[float, float] = ALL_PARTS,
) -> np.ndarray:
    """The run's points and one side's set derivatives at one point of the section, in the order
    `lengthwise.weights` takes them, with `kept` of the set values' parts."""
    n = len(solved.run)
    values = np.zeros(((1 + lw.VALUES) * n, 3))
    for k, towards in enumerate(solved.run):
        for s, there in enumerate(towards):
            if there is None:
                continue
            c, d, e = _defined_terms(_one_side(there, side, kept), piece, f)
            if solved.moves:
                turn, shift = solved.moves[k]
                c, d, e = turn @ c + shift, turn @ d, turn @ e
            values[k] = np.zeros(3) if kept == SLID else c
            values[n + lw.VALUES * k + s] = d
            values[n + lw.VALUES * k + 2 + s] = e
    return values


def _found(
    ss: SpanStation,
    piece: int,
    f: float,
    side: int,
    kept: tuple[float, float] = ALL_PARTS,
) -> tuple[Vec, Vec]:
    """A blank station's derivatives as one side's solve gives them, summed point by point, the
    first at the side's pace."""
    if ss.solved is None:
        raise AssertionError("a station with every control set has nothing to solve")
    d, e = ss.solved.rows[side] @ _run_values(ss.solved, piece, f, side, kept)
    return ss.paces[side] * d, e


def side_starts(pieces: Sequence[Piece]) -> tuple[int, ...]:
    """The piece that starts at each side's middle, from the right side's, and the number of pieces.
    The quarters need not have as many pieces each: a corner that is square at every station has
    none, nor has half a side that the corners leave nothing of."""
    out = [next(k for k, p in enumerate(pieces) if p.quarter == q) for q in range(4)]
    return (*out, len(pieces))


def side_middle(ss: SpanStation, side: int) -> tuple[int, float]:
    """The piece and the fraction along it where a side's middle is."""
    if not ss.t:
        return side_starts(ss.pieces)[side], 0.0
    piece = next(k for k, t in enumerate(ss.t[1:]) if side < t - ff.SAME_T)
    lo, hi = ss.t[piece], ss.t[piece + 1]
    return piece, max(0.0, (side - lo) / (hi - lo))


def _sharp_middle(ss: SpanStation, side: int) -> Vec | None:
    """Where a superellipse or an airfoil has a sharp point at a side's middle, the one direction its
    two sides share there (`ff.middle`); a slew has no part along it."""
    if not isinstance(ss.station.section, od.SuperEllipse | od.Airfoil):
        return None
    _, shared, along = ff.middle(ss.station, ss.section, side)
    return None if np.any(along) else shared


def found_direction(
    definition: od.Segment, k: int, toward: od.Direction, side: od.Side
) -> tuple[float, float, float]:
    """The direction station k leaves in toward one neighbor at the middle of one side, set or
    found, as a side's controls write it: the angle and the slew, in rad, and the strength (section
    3.3, "The slew": entered negated on the bottom and left)."""
    i = k - 1 if toward is od.Direction.PREVIOUS else k
    span = layout(definition, i)
    ss = span.a if toward is od.Direction.NEXT else span.b
    q = _SIDES.index(side)
    _, d, _ = _defined_terms(ss, *side_middle(ss, q))
    shared = _sharp_middle(ss, q)
    if shared is not None:
        up = float(d[1:] @ _across(shared))
        return math.atan2(up, float(d[0])), 0.0, math.hypot(up, float(d[0])) / ss.scale_m
    out = SIDE_DIRECTIONS[q]
    # The way the section parameter increases: right to bottom to left to top.
    onward = SIDE_DIRECTIONS[(q + 1) % 4]
    along, up, across = float(d[0]), float(d[1:] @ out), float(d[1:] @ onward)
    slew = math.atan2(across, along)
    if side in (od.Side.BOTTOM, od.Side.LEFT):
        slew = -slew
    return math.atan2(up, math.hypot(along, across)), slew, float(np.linalg.norm(d)) / ss.scale_m


def found_controls(
    definition: od.Segment, k: int, toward: od.Direction, side: od.Side
) -> od.SideControls:
    """Station k's controls toward one neighbor on one side, with each the loft finds written as a
    value: the direction and the curvature its surface has at that side's middle."""
    was = definition.stations[k].controls[toward][side]
    span = layout(definition, k - 1 if toward is od.Direction.PREVIOUS else k)
    ss = span.a if toward is od.Direction.NEXT else span.b
    q = _SIDES.index(side)
    _, d, e = _defined_terms(ss, *side_middle(ss, q))
    shared = _sharp_middle(ss, q)
    if shared is None:
        found = side_controls(d, e, side, ss.scale_m)
    else:
        found = _as_controls(d, e, _across(shared), np.zeros(2), ss.scale_m)
    if found is None:
        raise LoftRefused(
            f"{span.label}: the loft finds no speed forward along the body at the middle of "
            f"{definition.stations[k].name!r}'s {side.value} side; set a control, or move a station"
        )
    if was.angle_rad is not None:
        found = replace(was, curvature=found.curvature)
    return found if was.curvature is None else replace(found, curvature=was.curvature)


def side_controls(d: Vec, e: Vec, side: od.Side, scale_m: float) -> od.SideControls | None:
    """The controls that give a side's middle the first and second derivative `d` and `e` along the
    body, the slew entered as a definition holds it; None where `d` does not run forward."""
    q = _SIDES.index(side)
    found = _as_controls(d, e, SIDE_DIRECTIONS[q], SIDE_DIRECTIONS[(q + 1) % 4], scale_m)
    if found is None or side not in (od.Side.BOTTOM, od.Side.LEFT):
        return found
    return replace(found, slew_rad=-(found.slew_rad or 0.0))


def defining_point(span: Span, piece: int, s: float, f: float) -> Vec:
    """The span's point by its definition, evaluated directly rather than through the patch: each
    station's point and derivatives (`_defined_terms`), combined by the quintic Hermite basis
    (section 2.4, step 7)."""
    h = lw.HERMITE @ s ** np.arange(6)
    ca, da, ea = _defined_terms(span.a, piece, f)
    cb, db, eb = _defined_terms(span.b, piece, f)
    return h @ np.array([ca, da, ea, eb, db, cb])


# ----------------------------------------------------------------------- what the loft chose


@dataclass(frozen=True, slots=True)
class Freedom:
    """What one side's run left the loft to choose (section 3.3, OQ-DES-OML57): the run's first and
    last station, how many free parameters its settings leave, and for each span how many touch it
    and the largest distance, in m, between the surface built and the least-degree curve through the
    same conditions. A span none touches is fixed by the conditions, and its distance is zero."""

    side: od.Side
    stations: tuple[str, str]
    free_parameters: int
    touching: tuple[int, ...]
    departure_m: tuple[float, ...]

    def __str__(self) -> str:
        spans = ", ".join(
            f"{n} ({d * 1e3:.3g} mm)" for n, d in zip(self.touching, self.departure_m, strict=True)
        )
        return (
            f"{self.side.value} side, {self.stations[0]!r} to {self.stations[1]!r}: "
            f"{self.free_parameters} free parameters; touching each span, with its distance from "
            f"the least-degree curve: {spans}"
        )


def freedom_report(definition: od.Segment) -> list[Freedom]:
    """What the loft chose in each run of each side that leaves it a choice. A free span is built,
    never refused: the report is information."""
    definition, _ = as_built(definition)
    settings = line_settings(definition)
    grid_s = np.linspace(0.0, 1.0, FREEDOM_SAMPLES[0])
    basis = np.power.outer(grid_s, np.arange(6)) @ lw.HERMITE.T
    grid_f = np.linspace(0.0, 1.0, FREEDOM_SAMPLES[1])
    out = []
    for side, line in zip(od.Side, settings, strict=True):
        index = _SIDES.index(side)
        for start, stop in lw.runs(line):
            # A station where this side's run ends still states its own settings toward it.
            count, touching = lw.freedom(line[start : stop + 1])
            if not count:
                continue
            departure = []
            for j, touched in zip(range(start, stop), touching, strict=True):
                if not touched:
                    departure.append(0.0)
                    continue
                first, last = layout_run(settings, j)
                span = layout(definition, j)
                solved = span.a.solved or span.b.solved
                if solved is None:
                    raise AssertionError("a free span with every control set")
                least = run_weights(definition, settings, first, last, lw.LEAST_DEGREE)[index]
                change = run_weights(definition, settings, first, last)[index] - least
                a, b = lw.VALUES * (j - first), lw.VALUES * (j + 1 - first)
                rows = [a + lw.D_NEXT, a + lw.E_NEXT, b + lw.E_PREVIOUS, b + lw.D_PREVIOUS]
                worst = 0.0
                for k, p in enumerate(span.a.pieces):
                    if index not in p.sides:
                        continue
                    for f in grid_f:
                        moved = basis[:, 1:5] @ (
                            change[rows] @ _run_values(solved, k, float(f), index)
                        )
                        worst = max(worst, float(np.max(np.linalg.norm(moved, axis=1))))
                departure.append(worst)
            names = (definition.stations[start].name, definition.stations[stop].name)
            out.append(Freedom(side, names, count, touching, tuple(departure)))
    return out
