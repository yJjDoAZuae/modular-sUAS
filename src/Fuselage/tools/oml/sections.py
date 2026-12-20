"""Exact cross-sections, in SI, as the geometry their type names (oml.md section 3.1).

A section is a closed sequence of segments, starting at the right side's midpoint (OpenVSP's t = 0,
facing +y) and running toward the bottom, as OpenVSP's section parameter does. Each side is split
at its midpoint, so that a section's segments are the same sequence on every rounded rectangle and
on a circle written as one: per quarter, the half side leaving the midpoint, the corner's arc, and
the half side reaching the next midpoint (oml.md section 3.3). A spiral-transition rounded
rectangle's corner is three segments instead of one arc: a PH quintic transition, the arc and the
mirrored transition (item 9). Coordinates are (y, z) in the station's plane, about the section's
center.

What is here is each section's exact shape: points, true normals and curvature along each segment,
and each arc's exact rational quadratic form (oml_loft.md section 3.1). How the loft lays its
parameter over the segments belongs to the loft.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import airfoil, own_parameter, spiral
from oml import definition as od
from oml import superellipse_fit as sf

Vec = NDArray[np.float64]

#: The corners in the order a section meets them from t = 0: one per quarter.
CORNER_ORDER = (
    od.Corner.BOTTOM_RIGHT,
    od.Corner.BOTTOM_LEFT,
    od.Corner.TOP_LEFT,
    od.Corner.TOP_RIGHT,
)


#: How far, as a fraction of the section's size, a corner's arc may appear to pass a side's
#: midpoint before it is refused: rounding only, since a circle's arcs meet exactly there.
SPLIT_TOL = 1e-12

#: How far a smooth Bezier-spline point's two handles may be from collinear, as the sine of the
#: angle between them: rounding only, since a smooth point is meant to be exactly G1.
SMOOTH_TOL = 1e-12

#: Gauss-Legendre nodes for a curved segment's length; ample for these smooth speeds.
QUADRATURE_NODES = 32

MM_PER_M = 1000.0

#: How much of OpenVSP's t each half of a blunt trailing edge takes, whatever its length: its
#: `TMAGIC`, measured on its curves 2026-12-20.
EDGE_T = 0.004

#: Where a segment end counts as lying on a mirror plane, as a fraction of the section's size.
ON_PLANE_TOL = 1e-12


class SectionRefused(ValueError):
    """A section whose stated dimensions cannot be built as the geometry they name."""


def _perp_out(direction: Vec) -> Vec:
    """The outward normal of a side traversed in the section's direction (interior on the right)."""
    return np.array([-direction[1], direction[0]])


@dataclass(frozen=True, slots=True)
class Line:
    """A straight piece. `direction` is the side's unit direction, carried separately so that a
    side of zero length, a circle's, still has the tangent and normal of the side it stands for."""

    start: Vec
    end: Vec
    direction: Vec

    @property
    def length_m(self) -> float:
        return float(np.linalg.norm(self.end - self.start))

    def point(self, fraction: float) -> Vec:
        return self.start + (self.end - self.start) * fraction

    def tangent(self, fraction: float) -> Vec:
        return self.direction

    def normal(self, fraction: float) -> Vec:
        return _perp_out(self.tangent(fraction))

    def curvature(self, fraction: float) -> float:
        return 0.0


@dataclass(frozen=True, slots=True)
class Arc:
    """A circular arc from `start_angle_rad`, turning `turn_rad` (negative: clockwise in (y, z),
    the direction a section runs in), with `vertex` the meeting point of its end tangents."""

    center: Vec
    radius_m: float
    start_angle_rad: float
    turn_rad: float
    vertex: Vec

    @property
    def length_m(self) -> float:
        return self.radius_m * abs(self.turn_rad)

    def _angle(self, fraction: float) -> float:
        return self.start_angle_rad + self.turn_rad * fraction

    def point(self, fraction: float) -> Vec:
        a = self._angle(fraction)
        return self.center + self.radius_m * np.array([math.cos(a), math.sin(a)])

    def normal(self, fraction: float) -> Vec:
        a = self._angle(fraction)
        return np.array([math.cos(a), math.sin(a)])

    def tangent(self, fraction: float) -> Vec:
        a = self._angle(fraction)
        s = math.copysign(1.0, self.turn_rad)
        return s * np.array([-math.sin(a), math.cos(a)])

    def curvature(self, fraction: float) -> float:
        """Positive: convex, bending toward the interior."""
        return 1.0 / self.radius_m

    def rational_quadratic(self) -> tuple[Vec, Vec]:
        """Control points (3 x 2) and weights of the arc as an exact rational quadratic Bezier:
        ends, the tangents' meeting point, and middle weight cos(turn/2) (oml_loft.md 3.1)."""
        poles = np.array([self.point(0.0), self.vertex, self.point(1.0)])
        weights = np.array([1.0, math.cos(abs(self.turn_rad) / 2), 1.0])
        return poles, weights


@dataclass(frozen=True, slots=True)
class EllipseArc:
    """A quarter of an ellipse with semi-axes `a_m` along y and `b_m` along z, from parameter angle
    `start_angle_rad` turning `turn_rad` (negative: clockwise). Its natural parameter is the angle
    fraction, which is not arc length. `pace` multiplies its rational form's speed at its start and
    divides it at its end, so that two quarters of different heights can meet at one speed (oml.md
    section 3.3, item 13)."""

    center: Vec
    a_m: float
    b_m: float
    start_angle_rad: float
    turn_rad: float
    pace: float = 1.0

    def _angle(self, fraction: float) -> float:
        return self.start_angle_rad + self.turn_rad * fraction

    def point(self, fraction: float) -> Vec:
        t = self._angle(fraction)
        return self.center + np.array([self.a_m * math.cos(t), self.b_m * math.sin(t)])

    def tangent(self, fraction: float) -> Vec:
        t = self._angle(fraction)
        d = math.copysign(1.0, self.turn_rad) * np.array(
            [-self.a_m * math.sin(t), self.b_m * math.cos(t)]
        )
        return d / np.linalg.norm(d)

    def normal(self, fraction: float) -> Vec:
        t = self._angle(fraction)
        n = np.array([self.b_m * math.cos(t), self.a_m * math.sin(t)])
        return n / np.linalg.norm(n)

    def curvature(self, fraction: float) -> float:
        t = self._angle(fraction)
        a, b = self.a_m, self.b_m
        return a * b / ((a * math.sin(t)) ** 2 + (b * math.cos(t)) ** 2) ** 1.5

    @property
    def length_m(self) -> float:
        """By Gauss-Legendre quadrature of the speed, which is smooth."""
        nodes, weights = np.polynomial.legendre.leggauss(QUADRATURE_NODES)
        t = self.start_angle_rad + self.turn_rad * (nodes + 1) / 2
        speed = np.hypot(self.a_m * np.sin(t), self.b_m * np.cos(t))
        return float(abs(self.turn_rad) / 2 * (weights @ speed))

    def rational_quadratic(self) -> tuple[Vec, Vec]:
        """The quarter as an exact rational quadratic: the affine image of a circle's quarter."""
        p0, p2 = self.point(0.0), self.point(1.0)
        corner = p0 + p2 - self.center
        k = self.pace
        weights = np.array([1.0, math.cos(abs(self.turn_rad) / 2) * k, k * k])
        return np.array([p0, corner, p2]), weights


@dataclass(frozen=True, slots=True)
class Bezier:
    """A cubic Bezier segment, (4 x 2) poles. Its natural parameter is the Bezier parameter."""

    poles: Vec

    def _d(self, fraction: float, order: int) -> Vec:
        p, t = self.poles, fraction
        if order == 0:
            b = np.array([(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3])
            return b @ p
        q = 3 * np.diff(p, axis=0)
        if order == 1:
            return np.array([(1 - t) ** 2, 2 * t * (1 - t), t * t]) @ q
        r = 2 * np.diff(q, axis=0)
        return np.array([1 - t, t]) @ r

    def point(self, fraction: float) -> Vec:
        return self._d(fraction, 0)

    def tangent(self, fraction: float) -> Vec:
        d = self._d(fraction, 1)
        return d / np.linalg.norm(d)

    def normal(self, fraction: float) -> Vec:
        return _perp_out(self.tangent(fraction))

    def curvature(self, fraction: float) -> float:
        """Positive where it bends toward the interior, on the right of its direction."""
        d1, d2 = self._d(fraction, 1), self._d(fraction, 2)
        return float(-(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) ** 3)

    @property
    def length_m(self) -> float:
        nodes, weights = np.polynomial.legendre.leggauss(QUADRATURE_NODES)
        speeds = [np.linalg.norm(self._d((x + 1) / 2, 1)) for x in nodes]
        return float(weights @ np.array(speeds) / 2)


@dataclass(frozen=True, slots=True)
class PHQuintic:
    """A spiral corner's transition: a planar Pythagorean-hodograph quintic, (6 x 2) Bezier poles.

    Its speed is a polynomial, so its length is exact by quadrature and its unit normal is rational
    (oml.md section 3.6). Its natural parameter is the Bezier parameter, which is not arc length.
    `speed` holds that polynomial's Bernstein coefficients, degree 4: |C'(t)| = speed(t) exactly,
    so the outward normal is the derivative turned outward over it, a ratio of polynomials.
    """

    poles: Vec
    speed: Vec

    def _d(self, fraction: float, order: int) -> Vec:
        c = self.poles
        for _ in range(order):
            c = (len(c) - 1) * np.diff(c, axis=0)
        n = len(c) - 1
        t = fraction
        basis = np.array([math.comb(n, i) * t**i * (1 - t) ** (n - i) for i in range(n + 1)])
        return basis @ c

    def point(self, fraction: float) -> Vec:
        return self._d(fraction, 0)

    def tangent(self, fraction: float) -> Vec:
        d = self._d(fraction, 1)
        return d / np.linalg.norm(d)

    def normal(self, fraction: float) -> Vec:
        return _perp_out(self.tangent(fraction))

    def curvature(self, fraction: float) -> float:
        """Positive where it bends toward the interior, on the right of its direction."""
        d1, d2 = self._d(fraction, 1), self._d(fraction, 2)
        return float(-(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) ** 3)

    @property
    def length_m(self) -> float:
        """Exact: the speed is a polynomial of degree 4, which this quadrature integrates exactly."""
        nodes, weights = np.polynomial.legendre.leggauss(QUADRATURE_NODES)
        speeds = [np.linalg.norm(self._d((x + 1) / 2, 1)) for x in nodes]
        return float(weights @ np.array(speeds) / 2)


def _piece_rows(c: Vec, wide: Vec, f: Vec, order: int) -> Vec:
    """One derivative of a Bezier piece at a fraction of it, for many pieces at once, a row each."""
    n = c.shape[1] - 1
    if order > n:
        return np.zeros((len(f), c.shape[2]))
    for _ in range(order):
        c = (c.shape[1] - 1) * np.diff(c, axis=1) / wide[:, None, None]
    n -= order
    basis = np.stack([math.comb(n, i) * f**i * (1 - f) ** (n - i) for i in range(n + 1)], 1)
    return np.asarray(np.einsum("ij,ijk->ik", basis, c))


#: How near a place is to a knot, in the segment's parameter, for it to be the knot: rounding only.
SAME_KNOT = 1e-12
#: How far apart the second derivatives on a knot's two sides are, over the sum of the first's and
#: the second's sizes, for them to be one: rounding only.
SAME_SECOND = 1e-6


@dataclass(frozen=True, slots=True)
class Spline:
    """A smooth part of a superellipse or an airfoil: Bezier pieces of one degree n between `knots`,
    which run from 0 to 1, with `poles` (pieces x n + 1 x 2) and, where it is rational, `weights`
    (pieces x n + 1). Its direction and its speed are continuous across every knot."""

    knots: Vec
    poles: Vec
    weights: Vec | None = None

    def between(self, t0: float, t1: float) -> Spline:
        """The one piece a stretch between two knots lies on, so that its derivatives at both ends
        are that piece's: the second steps at a knot where the curvature does."""
        k = int(np.searchsorted(self.knots, (t0 + t1) / 2, side="right")) - 1
        weights = None if self.weights is None else self.weights[k : k + 1]
        return Spline(self.knots[k : k + 2], self.poles[k : k + 1], weights)

    def jet_on(self, t: float, t0: float, t1: float) -> tuple[Vec, Vec, Vec, Vec]:
        """The point and its first three derivatives at a place on a stretch, from t0 to t1, that no
        knot falls in: at a knot, the stretch's own side's. Where the second is the same on both sides of a knot, only the third steps
        there, and both sides take the mean of the two, so that a normal fitted to them keeps its
        second derivative across the knot."""
        own = self.between(t0, t1)
        point, first, second, third = (own._rows(np.array([t]), order)[0] for order in range(4))
        k = int(np.searchsorted(self.knots, (t0 + t1) / 2, side="right")) - 1
        after = t > (t0 + t1) / 2
        other = k + 1 if after else k - 1
        knot = self.knots[k + 1 if after else k]
        if abs(t - knot) < SAME_KNOT and 0 <= other < len(self.poles):
            beside = self.between(self.knots[other], self.knots[other + 1])
            across, beyond = (beside._rows(np.array([knot]), order)[0] for order in (2, 3))
            size = np.linalg.norm(first) + np.linalg.norm(second)
            if np.linalg.norm(across - second) <= SAME_SECOND * size:
                third = (third + beyond) / 2.0
        return point, first, second, third

    def homogeneous(self) -> Vec:
        """The poles times their weights, with the weights in a third column."""
        w = np.ones(self.poles.shape[:2]) if self.weights is None else self.weights
        return np.concatenate([self.poles * w[..., None], w[..., None]], axis=2)

    def _rows(self, at: Vec, order: int, before: bool = False) -> Vec:
        """The points at `at`, or their derivatives of one order, a row each; at a knot, the piece
        after it, or the one `before`."""
        k = np.searchsorted(self.knots, at, side="left" if before else "right") - 1
        k = np.clip(k, 0, len(self.poles) - 1)
        wide = self.knots[k + 1] - self.knots[k]
        f = (at - self.knots[k]) / wide
        if self.weights is None:
            return _piece_rows(self.poles[k], wide, f, order)
        c = self.homogeneous()[k]
        # The derivatives of the point c / w, from those of c and w by the rule for a product.
        found: list[Vec] = []
        of = [_piece_rows(c, wide, f, j) for j in range(order + 1)]
        for j in range(order + 1):
            lead = of[j][:, :2].copy()
            for i in range(j):
                lead -= math.comb(j, i) * of[j - i][:, 2:] * found[i]
            found.append(lead / of[0][:, 2:])
        return found[order]

    def points(self, at: Vec) -> Vec:
        return self._rows(at, 0)

    def jet(self, fraction: float) -> tuple[Vec, Vec, Vec, Vec]:
        """The point and its first three derivatives. The third is the mean of the two sides' at a
        knot, where alone it steps."""
        at = np.array([fraction])
        c, d, e = (self._rows(at, order)[0] for order in (0, 1, 2))
        return c, d, e, (self._rows(at, 3)[0] + self._rows(at, 3, before=True)[0]) / 2.0

    def point(self, fraction: float) -> Vec:
        return self._rows(np.array([fraction]), 0)[0]

    def tangent(self, fraction: float) -> Vec:
        d = self._rows(np.array([fraction]), 1)[0]
        return d / np.linalg.norm(d)

    def normal(self, fraction: float) -> Vec:
        return _perp_out(self.tangent(fraction))

    def curvature(self, fraction: float) -> float:
        """Positive where it bends toward the interior, on the right of its direction."""
        at = np.array([fraction])
        d1, d2 = self._rows(at, 1)[0], self._rows(at, 2)[0]
        return float(-(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) ** 3)

    def length_to(self, fraction: float) -> float:
        """The length from the start to a place, by quadrature of the speed on each piece."""
        nodes, weights = np.polynomial.legendre.leggauss(QUADRATURE_NODES)
        ends = np.append(self.knots[self.knots < fraction], fraction)
        low, wide = ends[:-1, None], np.diff(ends)[:, None]
        rates = self._rows((low + wide * (nodes + 1) / 2).ravel(), 1)
        speed = np.hypot(rates[:, 0], rates[:, 1]).reshape(len(wide), len(nodes))
        return float((speed @ weights * wide[:, 0]).sum() / 2)

    @property
    def length_m(self) -> float:
        return self.length_to(1.0)


Segment = Line | Arc | EllipseArc | Bezier | PHQuintic | Spline


@dataclass(frozen=True, slots=True)
class Section:
    """A closed section: its segments in order around it, or none for a point. `parts` gives each
    segment's quarter and the part of the quarter's own parameter it covers, on a smooth section
    (oml.md section 3.3, item 13) whose quarters are not one segment each."""

    segments: tuple[Segment, ...]
    parts: tuple[tuple[int, float, float], ...] = ()

    def quarters(self) -> list[list[tuple[Segment, float, float]]]:
        """A smooth section's segments by quarter, each with the part of the quarter it covers."""
        parts = self.parts or [(q, 0.0, 1.0) for q in range(len(self.segments))]
        out: list[list[tuple[Segment, float, float]]] = [[] for _ in range(4)]
        for g, (q, a, b) in zip(self.segments, parts, strict=True):
            out[q].append((g, a, b))
        return out

    @property
    def is_point(self) -> bool:
        return not self.segments


def polygon(rr: od.RoundedRectangle) -> list[Vec]:
    """OpenVSP's eight polygon points before rounding: the side midpoints at even index (t = 0, 1,
    2, 3) and the corners at odd. From OpenVSP 3.50.5's `CreateRoundedRectangle`: keystone k sets
    the top width to 2k w and the bottom to 2(1 - k) w; skew shifts the top by +skew w/2 and the
    bottom by -skew w/2 along y; vskew shifts the right side by +vskew h/2 and the left by -vskew
    h/2 along z. Here about the section's center, with the right side at +y."""
    w2, h2 = rr.width_m / 2, rr.height_m / 2
    wt2, wb2 = rr.keystone * rr.width_m, (1.0 - rr.keystone) * rr.width_m
    ws, hs = rr.skew * w2, rr.vskew * h2
    return [
        np.array(p, dtype=float)
        for p in [
            (w2, hs),
            (wb2 - ws, -h2 + hs),
            (-ws, -h2),
            (-wb2 - ws, -h2 - hs),
            (-w2, -hs),
            (-wt2 + ws, h2 - hs),
            (ws, h2),
            (wt2 + ws, h2 + hs),
        ]
    ]


def _corner_arc(before: Vec, vertex: Vec, after: Vec, radius_m: float) -> tuple[Vec, Vec, Arc]:
    """The tangent arc of `radius_m` rounding `vertex`, with where it leaves and meets the sides."""
    e_in = (vertex - before) / np.linalg.norm(vertex - before)
    e_out = (after - vertex) / np.linalg.norm(after - vertex)
    cross = e_in[0] * e_out[1] - e_in[1] * e_out[0]
    turn = math.atan2(cross, float(e_in @ e_out))  # negative: a clockwise, convex corner
    setback = radius_m * math.tan(abs(turn) / 2)
    start, end = vertex - e_in * setback, vertex + e_out * setback
    center = start - _perp_out(e_in) * radius_m
    angle = math.atan2(*(start - center)[::-1])
    return start, end, Arc(center, radius_m, angle, turn, vertex)


def _half_side(a: Vec, b: Vec, direction: Vec, size_m: float) -> Line:
    """Half a side from a to b. One its corner leaves nothing of but rounding has no length at all,
    so that the loft can tell."""
    if abs(float((b - a) @ direction)) <= SPLIT_TOL * size_m:
        return Line(a, a, direction)
    return Line(a, b, direction)


def rounded_rectangle(rr: od.RoundedRectangle, station: str) -> Section:
    """The rounded rectangle exactly: straight sides and circular corner arcs tangent to them.

    Refused, naming the station and side, where two corners' arcs would overlap along a side: the
    reader checks that against the nominal width and height, and this against the actual sides,
    which skew and keystone change.
    """
    pts = polygon(rr)
    corners: list[tuple[Vec, Vec, Arc | None]] = []
    for q, corner in enumerate(CORNER_ORDER):
        i = 2 * q + 1
        before, vertex, after = pts[i - 1], pts[i], pts[(i + 1) % 8]
        r = rr.corner_radius_m[corner]
        if r == 0.0:
            corners.append((vertex, vertex, None))
        else:
            corners.append(_corner_arc(before, vertex, after, r))
    size = max(rr.width_m, rr.height_m)
    segments: list[Segment] = []
    for q, corner in enumerate(CORNER_ORDER):
        mid, vertex, next_mid = pts[2 * q], pts[2 * q + 1], pts[(2 * q + 2) % 8]
        start, end, arc = corners[q]
        # Each half side runs from a side's midpoint to a corner's arc. An arc reaching past the
        # midpoint would give that half a negative length: the segment sequence every section
        # shares has no place for it (OQ-DES-OML15), so it is refused rather than reordered.
        for a, b, toward in ((mid, start, vertex - mid), (end, next_mid, next_mid - vertex)):
            if float((b - a) @ toward) < -SPLIT_TOL * size * float(np.linalg.norm(toward)):
                raise SectionRefused(
                    f"station {station!r}: the {corner.value} corner's arc reaches past the "
                    "midpoint of a side it joins"
                )
        into = (vertex - mid) / np.linalg.norm(vertex - mid)
        out_of = (next_mid - vertex) / np.linalg.norm(next_mid - vertex)
        segments.append(_half_side(mid, start, into, size))
        if arc is not None:
            segments.append(arc)
        segments.append(_half_side(end, next_mid, out_of, size))
    return Section(tuple(segments))


def _spiral_corner(
    mid: Vec, vertex: Vec, next_mid: Vec, radius_m: float, length_m: float, label: str
) -> list[Segment]:
    """One quarter of a spiral section: the half side from `mid`, the corner, the half side to
    `next_mid`. The corner is a transition, the arc (absent where the corner is too shallow for
    one) and the transition reflected across the corner's bisector and run backward.

    The transition is computed in its own frame, x along the side and y toward the inside of the
    corner, turning counterclockwise. A section runs clockwise with its interior on the right, so
    the frame's y axis is mapped to the right of the side, which reflects the turn.
    """
    e_in = (vertex - mid) / np.linalg.norm(vertex - mid)
    e_out = (next_mid - vertex) / np.linalg.norm(next_mid - vertex)
    turn = math.acos(max(-1.0, min(1.0, float(e_in @ e_out))))
    shape = spiral.corner(length_m / radius_m, turn)
    setback = shape.setback * radius_m
    for half, name in ((vertex - mid, "side it leaves"), (next_mid - vertex, "side it meets")):
        if setback > float(np.linalg.norm(half)) * (1.0 + SPLIT_TOL):
            raise SectionRefused(
                f"{label}: its setback {setback!r} m reaches past the midpoint of the {name}"
            )
    start = vertex - e_in * setback
    inward = -_perp_out(e_in)

    def place(local: Vec) -> Vec:
        return start + local[..., :1] * e_in + local[..., 1:] * inward

    tr = shape.transition
    first = place(tr.poles * radius_m)
    # The speed |w|^2 in Bernstein form: products of w's coefficients with their conjugates.
    w = tr.w
    speed = np.zeros(5)
    for i in range(3):
        for j in range(3):
            speed[i + j] += (
                math.comb(2, i)
                * math.comb(2, j)
                / math.comb(4, i + j)
                * ((w[i] * np.conj(w[j])).real)
            )
    speed *= radius_m
    bisector = (e_out - e_in) / np.linalg.norm(e_out - e_in)
    rel = first - vertex
    mirrored = (vertex + 2.0 * np.outer(rel @ bisector, bisector) - rel)[::-1]
    segments: list[Segment] = [_half_side(mid, start, e_in, radius_m), PHQuintic(first, speed)]
    if shape.arc_turn > 0.0:
        x, y = tr.end
        center = place(radius_m * np.array([x - math.sin(tr.turn), y + math.cos(tr.turn)]))
        arc_start, arc_end = first[-1], mirrored[0]
        angle = math.atan2(*(arc_start - center)[::-1])
        along = (first[-1] - first[-2]) / np.linalg.norm(first[-1] - first[-2])
        arc_vertex = arc_start + along * radius_m * math.tan(shape.arc_turn / 2)
        arc = Arc(center, radius_m, angle, -shape.arc_turn, arc_vertex)
        if np.linalg.norm(arc.point(1.0) - arc_end) > SPLIT_TOL * 1e3 * radius_m:
            raise AssertionError(f"{label}: the arc does not meet the mirrored transition")
        segments.append(arc)
    segments += [
        PHQuintic(mirrored, speed[::-1].copy()),
        _half_side(vertex + e_out * setback, next_mid, e_out, radius_m),
    ]
    return segments


def spiral_rounded_rectangle(s: od.SpiralRoundedRectangle, station: str) -> Section:
    """The spiral-transition rounded rectangle exactly: straight sides, and at each corner a PH
    quintic transition, an arc of the corner's radius and the mirrored transition (oml.md section
    3.6). Its pieces in each quarter are the half side, the corner's pieces and the next half side
    (oml.md section 3.3 item 9). Refused, naming the station and corner, where a corner's setback
    reaches past a side's midpoint; the definition's reader checks that and T_max first."""
    rr = od.RoundedRectangle(
        s.width_m, s.height_m, dict.fromkeys(od.Corner, 0.0), 0.0, 0.0, od.DEFAULT_KEYSTONE, True
    )
    pts = polygon(rr)
    segments: list[Segment] = []
    for q, c in enumerate(CORNER_ORDER):
        segments += _spiral_corner(
            pts[2 * q],
            pts[2 * q + 1],
            pts[(2 * q + 2) % 8],
            s.corner_radius_m[c],
            s.transition_length_m[c],
            f"station {station!r}, {c.value} corner",
        )
    return Section(tuple(segments))


def circle(diameter_m: float) -> Section:
    """A circle, written as the rounded rectangle whose corner radius is half its width, so that it
    has the same segments as the rounded rectangles it lofts between (oml.md section 3.3). Its
    sides have zero length."""
    rr = od.RoundedRectangle(
        width_m=diameter_m,
        height_m=diameter_m,
        corner_radius_m=dict.fromkeys(od.Corner, diameter_m / 2),
        skew=0.0,
        vskew=0.0,
        keystone=od.DEFAULT_KEYSTONE,
        key_corner=True,
    )
    return rounded_rectangle(rr, "circle")


def ellipse(e: od.Ellipse) -> Section:
    """The ellipse exactly, as four quarters from the right side's point, clockwise."""
    a, b = e.width_m / 2, e.height_m / 2
    quarter = -math.pi / 2
    return Section(tuple(EllipseArc(np.zeros(2), a, b, q * quarter, quarter) for q in range(4)))


@dataclass(frozen=True, slots=True)
class _Half:
    """The upper or the lower half of a superellipse: its height, positive away from the middle, and
    its exponents, with `size_m` the whole section's."""

    height_m: float
    y_power: float
    z_power: float
    width_m: float
    size_m: float

    @property
    def flat(self) -> bool:
        """Whether its quarters are straight lines: where its exponents are 1, or it has no height."""
        powers = {self.y_power, self.z_power}
        return powers == {od.STRAIGHT_POWER} or self.height_m == 0.0

    @property
    def round(self) -> bool:
        return not self.flat and {self.y_power, self.z_power} == {od.ELLIPSE_POWER}

    def fit(self, pace: float = 1.0) -> sf.Quarter:
        half = self.size_m / 2
        a, b = self.width_m / 2 / half, abs(self.height_m) / half
        return sf.quarter(self.y_power, self.z_power, a, b, pace)

    @property
    def speed_m(self) -> float:
        """How fast its quarters' own parameter runs at the widest points."""
        if self.round:
            return math.sqrt(2.0) * self.height_m
        return self.fit().length * self.size_m / 2

    def quarter(self, pace: float, center_m: float, way: Vec, outward: bool) -> Segment:
        """One quarter, between the widest point on the side of `way[0]` and the top or bottom on
        that of `way[1]`: toward the widest point, or `outward`, away from it."""
        size = np.array([self.width_m / 2, self.height_m]) * way
        middle = np.array([0.0, center_m])
        ends = [middle + size * [1.0, 0.0], middle + size * [0.0, 1.0]]
        if self.flat:
            start, end = ends if outward else ends[::-1]
            return Line(start, end, (end - start) / np.linalg.norm(end - start))
        if self.round:
            turn = -math.pi / 2
            angle = math.atan2(way[1], 0.0) if not outward else math.atan2(0.0, way[0])
            return EllipseArc(
                middle,
                self.width_m / 2,
                self.height_m,
                angle,
                turn,
                pace if outward else 1.0 / pace,
            )
        fitted = self.fit(pace)
        poles = fitted.poles * self.size_m / 2 * way * [1.0, math.copysign(1.0, self.height_m)]
        knots = np.array(fitted.knots)
        if outward:
            return Spline(knots, poles + middle)
        return Spline(1.0 - knots[::-1], poles[::-1, ::-1] + middle)


def _halves(s: od.SuperEllipse, size_m: float | None = None) -> tuple[_Half, _Half, float]:
    """The upper and lower halves, and the height of the widest points above the center. A fit's
    limit is in proportion to the section's size, or to `size_m` where that is smaller."""
    middle, h = s.widest_height * s.height_m / 2, s.height_m / 2
    size = max(s.width_m, h + max(abs(middle), h))
    size = size if size_m is None else min(size, size_m)
    upper = _Half(h - middle, s.y_power, s.z_power, s.width_m, size)
    lower = _Half(h + middle, s.lower_y_power, s.lower_z_power, s.width_m, size)
    return upper, lower, middle


def _paces(s: od.SuperEllipse) -> tuple[float, float]:
    """What the speed of the upper and of the lower quarters at the widest points is multiplied by."""
    upper, lower, _ = _halves(s)
    smooth = min(upper.height_m, lower.height_m) > 0.0 and (
        min(s.z_power, s.lower_z_power) > od.STRAIGHT_POWER
    )
    if s.even or not smooth:
        return 1.0, 1.0
    speeds = upper.speed_m, lower.speed_m
    mean = math.sqrt(speeds[0] * speeds[1])
    return mean / speeds[0], mean / speeds[1]


def superellipse(s: od.SuperEllipse, size_m: float | None = None) -> Section:
    """The superellipse as four quarters from the right side's widest point, clockwise. A quarter
    is a straight line where both its exponents are 1, an ellipse's where both are 2, and otherwise
    fitted to the formula (oml.md section 3.5).

    Each quarter's own parameter runs evenly along its length, an ellipse's as its rational form's
    does. Where the upper and the lower half meet smoothly at the widest points but run there at
    different speeds, each is paced to their geometric mean (section 3.3, item 13). `size_m` is the
    size of the body the section is part of, where its fit's limit is to follow that."""
    upper, lower, middle = _halves(s, size_m)
    paces = _paces(s)
    up, down = np.array([1.0, 1.0]), np.array([1.0, -1.0])
    left = np.array([-1.0, 1.0])
    return Section(
        (
            lower.quarter(paces[1], middle, down, True),
            lower.quarter(paces[1], middle, down * left, False),
            upper.quarter(paces[0], middle, up * left, True),
            upper.quarter(paces[0], middle, up, False),
        )
    )


def airfoil_section(s: od.Airfoil) -> Section:
    """The airfoil as OpenVSP places it at a station: its chord along y and centered, its trailing
    edge at the right, and the lower surface first. A blunt trailing edge is a straight line, whose
    middle is where the section starts. Each surface is two quarters, which meet where OpenVSP's t
    is 1 and 3."""
    lower, upper, _ = airfoil.at_station(s)
    back = np.array([s.chord_m / 2, 0.0])
    surfaces = [[p - back for p in spans] for spans in (lower, upper)]
    ends = [spans[-1][-1] for spans in surfaces]
    middle = (ends[0] + ends[1]) / 2
    blunt = not np.array_equal(*ends)
    # OpenVSP's t runs evenly in length from the edge's corner to the nose at t = 2.
    front = 1.0 / (2.0 - (EDGE_T if blunt else 0.0))
    quarters = []
    for spans, end in zip(surfaces, ends, strict=True):
        nose, tail = own_parameter.cut_at_length(spans, front)
        edge = [np.array([end, middle])] if blunt else []
        quarters.append((nose, [*tail, *edge]))
    (low_nose, low_tail), (up_nose, up_tail) = quarters
    around = (
        [p[::-1] for p in low_tail[::-1]],
        [p[::-1] for p in low_nose[::-1]],
        up_nose,
        up_tail,
    )
    segments: list[Segment] = []
    parts = []
    for c in own_parameter.laid(around, blunt):
        if c.poles.shape[:2] == (1, 2) and c.weights is None:
            a, b = c.poles[0]
            segments.append(Line(a, b, (b - a) / np.linalg.norm(b - a)))
        else:
            segments.append(Spline(c.knots, c.poles, c.weights))
        parts.append((c.quarter, c.start, c.end))
    return Section(tuple(segments), tuple(parts))


def _wedge_outline(s: od.Wedge) -> tuple[Vec, tuple[float, ...]]:
    """The wedge's corners as OpenVSP places it at a station, around from the trailing edge under
    the lower surface first, and the t of each. Turned over, it runs the other way around. A corner
    on an edge is left out, its line having no length."""
    lower, upper = airfoil.wedge_corners(s)
    points = np.vstack([lower[:0:-1], upper[:-1]]) - [s.chord_m / 2, 0.0]
    nose = len(lower) - 1
    t = (0.0, *s.corner_t[: nose - 1], od.T_PERIOD / 2, *s.corner_t[nose - 1 :])
    if s.inverted:
        points = np.vstack([points[:1], points[:0:-1]]) * [1.0, -1.0]
        t = (0.0, *(od.T_PERIOD - x for x in t[:0:-1]))
    same = [any(np.array_equal(points[k], points[j]) for j in (0, k - 1)) for k in range(len(t))]
    kept = [k for k in range(len(t)) if k == 0 or not same[k]]
    return points[kept], tuple(t[k] for k in kept)


def wedge(s: od.Wedge) -> Section:
    """The wedge's lines between its corners."""
    points, _ = _wedge_outline(s)
    ends = zip(points, np.roll(points, -1, axis=0), strict=True)
    return Section(tuple(Line(a, b, (b - a) / np.linalg.norm(b - a)) for a, b in ends))


def labels(s: od.Section) -> tuple[float, ...]:
    """The t at which each segment of a section of `od.LABELED` starts."""
    if isinstance(s, od.Wedge):
        return _wedge_outline(s)[1]
    assert isinstance(s, od.FreeForm)
    return tuple(s.t)


def has_blunt_edge(section: Section) -> bool:
    """Whether an airfoil's section starts in the middle of a blunt trailing edge, so that its first
    and last segments are the edge's two halves: no other line runs on through that point."""
    first, last = section.segments[0], section.segments[-1]
    return (
        isinstance(first, Line)
        and isinstance(last, Line)
        and own_parameter.smooth(last.direction, first.direction)
    )


def approximations(s: od.Section, size_m: float | None = None) -> list[dict[str, object]]:
    """What the equivalence report says of a section's quarters that are fitted to a formula, not
    exact: the largest distance from it, the curvature's error, over the largest or, where that is
    infinite, over the formula's beside it, and how far each cap reaches from its axis, at the
    widest point and at the top or bottom, over the half's own width or height. Of an airfoil it
    says what `airfoil.at_station` does."""
    if isinstance(s, od.Airfoil):
        return airfoil.at_station(s)[2]
    if not isinstance(s, od.SuperEllipse):
        return []
    upper, lower, _ = _halves(s, size_m)
    out: list[dict[str, object]] = []
    for name, half, pace in zip(("upper", "lower"), (upper, lower), _paces(s), strict=True):
        if half.flat or half.round or (name == "lower" and s.even):
            continue
        fitted = half.fit(pace)
        out.append(
            {
                "surface": "both halves" if s.even else f"{name} half",
                "poles": fitted.poles.shape[0] * 3 + 3,
                "distance_mm": fitted.distance * half.size_m * MM_PER_M,
                "curvature": fitted.curvature,
                "caps": list(fitted.caps),
            }
        )
    return out


def _scaled(ec: od.FreeForm) -> list[Vec]:
    """A free-form section's points in meters: fractions of width along y and of height along z,
    as OpenVSP 3.50.5's `EditCurveXSec` scales its non-dimensional points."""
    return [np.array([x * ec.width_m, z * ec.height_m]) for x, z in ec.points]


def pchip_slopes(points: list[Vec], t: list[float]) -> list[Vec]:
    """A `hermite_spline`'s slopes, d point / d t at each point: OpenVSP's for its closed "PCHIP"
    edit curve.

    Not the monotone PCHIP of Fritsch and Carlson: Code-Eli's `set_chip` takes each slope as the
    second-order central difference on the three points about it, with unequal spacing, wrapping
    around the closed curve (Code-Eli 709ed73, `piecewise_cubic_spline_creator.hpp`, `d1o2.hpp`).
    """
    n = len(points)
    knots = [*t, t[0] + od.T_PERIOD]
    out = []
    for i in range(n):
        h1 = knots[i] - knots[i - 1] if i > 0 else knots[n] - knots[n - 1]
        h2 = knots[i + 1] - knots[i]
        p0, p1, p2 = points[i - 1], points[i], points[(i + 1) % n]
        out.append(
            -h2 / (h1 * (h1 + h2)) * p0 + (h2 - h1) / (h1 * h2) * p1 + h1 / (h2 * (h1 + h2)) * p2
        )
    return out


def free_form(ec: od.FreeForm, station: str) -> Section:
    """A free-form section as the curve OpenVSP builds from the same points, closed back to the
    first.

    Polygon: lines between consecutive points. Hermite spline: cubic Hermite segments with
    OpenVSP's slopes, each written as a Bezier with handles a third of the segment's parameter span
    along them. Bezier spline: the points as poles, three per segment; where a point is marked
    smooth its two handles must be in line with it, and a curve that breaks that is refused.
    """
    pts = _scaled(ec)
    n = len(pts)
    if isinstance(ec, od.Polygon):
        lines = []
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            if not np.linalg.norm(b - a):
                raise SectionRefused(
                    f"station {station!r}: polygon points {i} and {(i + 1) % n} coincide"
                )
            lines.append(Line(a, b, (b - a) / np.linalg.norm(b - a)))
        return Section(tuple(lines))
    if isinstance(ec, od.HermiteSpline):
        m = pchip_slopes(pts, list(ec.t))
        knots = [*ec.t, od.T_PERIOD]
        pchip: list[Segment] = []
        for i in range(n):
            dt = knots[i + 1] - knots[i]
            p0, p1 = pts[i], pts[(i + 1) % n]
            poles = np.array([p0, p0 + dt * m[i] / 3, p1 - dt * m[(i + 1) % n] / 3, p1])
            pchip.append(Bezier(poles))
        return Section(tuple(pchip))
    segs = [
        Bezier(np.array([pts[3 * i], pts[3 * i + 1], pts[3 * i + 2], pts[(3 * i + 3) % n]]))
        for i in range(n // 3)
    ]
    for i, smooth in enumerate(ec.smooth):
        if not smooth:
            continue
        anchor, before, after = segs[i].poles[0], segs[i - 1].poles[2], segs[i].poles[1]
        a, b = anchor - before, after - anchor
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        if la and lb and (abs(a[0] * b[1] - a[1] * b[0]) > SMOOTH_TOL * la * lb or a @ b < 0):
            raise SectionRefused(
                f"station {station!r}: Bezier-spline point {3 * i} is marked smooth but its "
                "handles are not in line with it"
            )
    return Section(tuple(segs))


def build(station: od.Station) -> Section:
    """A station's section. Types whose construction is not yet here are refused by name."""
    s = station.section
    if isinstance(s, od.Point):
        return Section(())
    if isinstance(s, od.Circle):
        return circle(s.diameter_m)
    if isinstance(s, od.RoundedRectangle):
        return rounded_rectangle(s, station.name)
    if isinstance(s, od.Ellipse):
        return ellipse(s)
    if isinstance(s, od.SuperEllipse):
        return superellipse(s)
    if isinstance(s, od.Wedge):
        return wedge(s)
    if isinstance(s, od.Airfoil):
        try:
            return airfoil_section(s)
        except ValueError as e:
            raise SectionRefused(f"station {station.name!r}: {e}") from e
    if isinstance(s, od.FreeForm):
        return free_form(s, station.name)
    if isinstance(s, od.SpiralRoundedRectangle):
        return spiral_rounded_rectangle(s, station.name)
    raise SectionRefused(
        f"station {station.name!r}: a {od.TYPE_NAMES[type(s)]} section is not built yet"
    )


def squareness_rad(section: Section, normal: tuple[float, float, float]) -> float:
    """The largest angle by which the section crosses a mirror plane off square.

    The plane passes through the body axis with unit normal (0, n_y, n_z). Where a segment end lies
    on it, the section's tangent there must lie along the normal for the reflected section to
    continue it smoothly (oml_loft.md section 5.1); the angle returned is the worst departure.
    Measured about the section's own center, which the mirror planes pass through.
    """
    n = np.array(normal[1:])
    worst = 0.0
    size = max(float(np.linalg.norm(seg.point(0.0))) for seg in section.segments)
    for seg in section.segments:
        for fraction in (0.0, 0.5, 1.0):
            p = seg.point(fraction)
            if abs(float(p @ n)) <= ON_PLANE_TOL * size and seg.length_m > 0.0:
                t = seg.tangent(fraction)
                worst = max(worst, math.acos(min(1.0, abs(float(t @ n)))))
    return worst
