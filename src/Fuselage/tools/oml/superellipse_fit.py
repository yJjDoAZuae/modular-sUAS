"""A superellipse's quarter as a quintic B-spline (oml.md section 3.5; IP-OML-77).

The quarter runs from its widest point, where the exponent on z rules, to its top, where the exponent
on y does. Each half of it is the formula with its cap (`superellipse`). The fit is a quintic for each
piece between two knots, with the curve's own point and first two derivatives at both ends, so it is
continuous in curvature and has the curve's curvature at every knot; a piece that misses a check is cut
in two. Its parameter runs evenly along the curve's length, but for `pace`, the factor its speed at
the widest point is multiplied by, so that an upper and a lower quarter of different lengths meet
there at one speed (section 3.3, item 13).

Everything here is over half of the section's size, the larger of its width and height, with no
units.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import approximate as ap
from oml import superellipse as se

Vec = NDArray[np.float64]

#: The part of the distance limit the quintics may be from the curve with its caps. The caps may take
#: another half.
FIT_SHARE = 0.4
#: The shares of the curvature limit the fit is tried within, until its curvature turns as many times
#: as the curve's.
CLOSENESS = (0.9, 0.4, 0.2, 0.1, 0.05, 0.02, 0.005)
#: The points each piece is checked at.
CHECKED = np.linspace(0.0, 1.0, 61)
NODES, NODE_WEIGHTS = np.polynomial.legendre.leggauss(12)
#: A piece this many times as far from the axis at its end as at its start is cut at the geometric
#: mean of the two.
FAR = 3.0
#: A piece no longer than this is not cut again: the fit has failed.
SHORTEST = 1e-12
#: A side so nearly straight that it bows by the distance limit turns by this angle: an error in
#: curvature is judged over no less than it, divided by the distance from the axis.
STRAIGHT_TURN_RAD = 8.0 * ap.DISTANCE_LIMIT
#: The places a half's length is added up between, over its parameter: crowded toward the axis.
ADDED_UP = np.concatenate([[0.0], np.geomspace(1e-9, 1.0, 240)])


@dataclass(frozen=True, slots=True)
class Quarter:
    """The fitted quarter from its widest point (a, 0) to its top (0, b)."""

    #: The parameter at the pieces' ends, from 0 to 1.
    knots: tuple[float, ...]
    #: Each piece's six poles, pieces by poles by (y, z).
    poles: Vec
    length: float
    #: The farthest the quarter is from the formula, over the section's size, and its curvature's
    #: largest difference from the curve's with its caps, over the largest or, where that has no
    #: limit, over the curve's beside it.
    distance: float
    curvature: float
    #: How far the caps at the widest point and at the top reach from their axes.
    caps: tuple[float, float]


@dataclass(frozen=True, slots=True)
class _At:
    """The curve at a run of places: points, unit directions toward the top, curvature vectors and
    signed curvature, positive where it is convex."""

    point: Vec
    way: Vec
    bend: Vec
    curvature: Vec


@dataclass(frozen=True, slots=True)
class _Side:
    """One half of the quarter, its axis point the widest point or the top."""

    half: se.Half
    a: float
    b: float
    top: bool
    #: The places its length is added up between, and the length to each.
    places: Vec
    reached: Vec

    def jets(self, v: Vec, formula: bool = False) -> tuple[Vec, Vec, Vec]:
        """The point (y, z) at each v, and its first two derivatives."""
        h = self.half
        f, f1, f2 = se.formula_jets(h.p, v, h.q) if formula else h.jets(v)
        across = self.a if self.top else self.b
        along = self.b if self.top else self.a
        one, none = np.ones_like(v), np.zeros_like(v)
        if h.tip:  # v runs down from the tip, and the height is across the axis
            x = (across * f, across * f1, across * f2)
            w = (along * (1.0 - v), -along * one, none)
        else:
            x = (across * v, across * one, none)
            w = (along * f, along * f1, along * f2)
        pairs = zip(x, w, strict=True) if self.top else zip(w, x, strict=True)
        p, d, dd = (np.stack(pair, axis=-1) for pair in pairs)
        return p, d, dd

    def at(self, v: Vec, formula: bool = False) -> _At:
        p, d, dd = self.jets(v, formula)
        speed = np.hypot(d[:, 0], d[:, 1])[:, None]
        way = d / speed
        bend = (dd - (dd * way).sum(axis=1)[:, None] * way) / speed**2
        if self.top:  # v runs away from the top, and the quarter toward it
            way = -way
        return _At(p, way, bend, way[:, 0] * bend[:, 1] - way[:, 1] * bend[:, 0])

    def lengths(self, low: Vec, high: Vec) -> Vec:
        """The length between each two of the places."""
        at = low[:, None] + (high - low)[:, None] * (NODES + 1.0) / 2.0
        first = self.jets(at.ravel())[1]
        speed = np.hypot(first[:, 0], first[:, 1]).reshape(at.shape)
        return np.asarray((speed @ NODE_WEIGHTS) * (high - low) / 2.0)

    def length_to(self, v: Vec) -> Vec:
        """The length from the axis point to each place."""
        k = np.clip(np.searchsorted(self.places, v, side="right") - 1, 0, len(self.places) - 1)
        return np.asarray(self.reached[k] + self.lengths(self.places[k], v))


def _side(p: float, q: float, a: float, b: float, top: bool) -> _Side:
    height = (a if top else b) if p < 1.0 else (b if top else a)
    half = se.half(p, ap.DISTANCE_LIMIT / height, q)
    places = half.diagonal * ADDED_UP
    if half.cap:
        places = np.unique([*places, half.bend * half.cap, half.cap])
    bare = _Side(half, a, b, top, places, np.zeros(len(places)))
    reached = np.concatenate([[0.0], np.cumsum(bare.lengths(places[:-1], places[1:]))])
    return _Side(half, a, b, top, places, reached)


def hermite(ends: tuple[tuple[Vec, Vec, Vec], tuple[Vec, Vec, Vec]], h: float) -> Vec:
    """The quintic over a stretch `h` long with the point and first two derivatives at its ends."""
    (a, a1, a2), (b, b1, b2) = ends
    return np.array(
        [
            a,
            a + h * a1 / 5.0,
            a + 2.0 * h * a1 / 5.0 + h * h * a2 / 20.0,
            b - 2.0 * h * b1 / 5.0 + h * h * b2 / 20.0,
            b - h * b1 / 5.0,
            b,
        ]
    )


def _bernstein(n: int, u: Vec) -> Vec:
    return np.stack([math.comb(n, i) * u**i * (1.0 - u) ** (n - i) for i in range(n + 1)], axis=-1)


@dataclass(frozen=True, slots=True)
class _Piece:
    """A stretch of one half, checked."""

    start: float
    end: float
    poles: Vec
    distance: float
    fault: float
    #: The curve's curvature and the fit's, in the quarter's order, and how small a rise or fall of
    #: either is not counted.
    curve: Vec
    fitted: Vec
    ignored: Vec


@dataclass(frozen=True, slots=True)
class _Curve:
    """The whole quarter: both halves, its length, and its pace."""

    sides: tuple[_Side, _Side]
    length: float
    pace: float
    largest: float | None

    def parameter(self, side: _Side, v: Vec) -> Vec:
        """The quarter's parameter: with s the length from the widest point over the whole, and k
        the pace, s = k u / (1 + (k - 1) u)."""
        s = side.length_to(v) / self.length
        if side.top:
            s = 1.0 - s
        return np.asarray(s if self.pace == 1.0 else s / (self.pace - (self.pace - 1.0) * s))

    def piece(self, side: _Side, a: float, b: float) -> _Piece:
        v = a + (b - a) * CHECKED
        if side.top:
            v = v[::-1]
        u, at = self.parameter(side, v), side.at(v)
        k = self.pace
        ends = []
        for i in (0, -1):
            over = 1.0 + (k - 1.0) * u[i]
            rate = self.length * k / over**2
            more = -2.0 * self.length * k * (k - 1.0) / over**3
            ends.append((at.point[i], at.way[i] * rate, at.bend[i] * rate**2 + at.way[i] * more))
        h = float(u[-1] - u[0])
        poles = hermite((ends[0], ends[1]), h)
        t = (u - u[0]) / h
        ours = _bernstein(5, t) @ poles
        first = 5.0 * _bernstein(4, t) @ np.diff(poles, axis=0)
        second = 20.0 * _bernstein(3, t) @ np.diff(poles, n=2, axis=0)
        bent = ap.curvature(first, second)
        if self.largest is None:
            beside = np.maximum(np.minimum(at.point[:, 0], at.point[:, 1]), 1e-300)
            floor = STRAIGHT_TURN_RAD / beside
            scale = np.maximum(np.abs(at.curvature), floor)
            ignored = np.maximum(ap.COUNTED * np.maximum(scale, 1.0), ap.CURVATURE_LIMIT * floor)
        else:
            scale = np.full_like(bent, self.largest)
            ignored = ap.COUNTED * scale
        off = np.hypot(*(ours - at.point).T)
        fault = np.abs(bent - at.curvature) / scale
        return _Piece(
            float(u[0]),
            float(u[-1]),
            poles,
            float(off.max()),
            float(fault.max()),
            at.curvature,
            bent,
            ignored,
        )

    def pieces(self, side: _Side, closeness: float) -> list[_Piece]:
        """One half's pieces in the quarter's order, cut until each is within its share of the
        limits."""
        h = side.half
        ends = [0.0, *([h.bend * h.cap] if h.bend else []), *([h.cap] if h.cap else []), h.diagonal]
        todo = list(zip(ends[:-1], ends[1:], strict=True))
        done = []
        while todo:
            a, b = todo.pop()
            found = self.piece(side, a, b)
            if (
                found.distance <= FIT_SHARE * ap.DISTANCE_LIMIT * se.SIZE
                and found.fault <= closeness * ap.CURVATURE_LIMIT
            ):
                done.append(found)
                continue
            if b - a <= SHORTEST:
                raise ap.NotFitted("a superellipse's quarter is not fitted within its limits")
            middle = math.sqrt(a * b) if a > 0.0 and b > FAR * a else (a + b) / 2.0
            todo += [(a, middle), (middle, b)]
        return sorted(done, key=lambda x: x.start)


def _turns(k: Vec, ignored: Vec) -> int:
    """How many times the curvature turns from rising to falling or back, with any rise or fall no
    larger than `ignored` there left out."""
    count = way = 0
    high = low = float(k[0])
    for x, small in zip(map(float, k), map(float, ignored), strict=True):
        high, low = max(high, x), min(low, x)
        if way >= 0 and x < high - small:
            count += way > 0
            way, high, low = -1, x, x
        elif way <= 0 and x > low + small:
            count += way < 0
            way, high, low = 1, x, x
    return count


def _from_formula(side: _Side, v: Vec) -> float:
    """How far the curve with its cap is from the formula, at the most."""
    inside = v[(v > 0.0) & (v < side.half.cap)]
    if not len(inside):
        return 0.0
    ours, exact = side.at(inside), side.at(inside, formula=True)
    across = np.stack([-exact.way[:, 1], exact.way[:, 0]], axis=-1)
    return float(np.abs(((ours.point - exact.point) * across).sum(axis=1)).max())


@functools.lru_cache(maxsize=512)
def quarter(y_power: float, z_power: float, a: float, b: float, pace: float = 1.0) -> Quarter:
    """The quarter of (y / a)^y_power + (z / b)^z_power = 1, with `a` and `b` over half the section's
    size, from its widest point to its top."""
    sides = (_side(z_power, y_power, a, b, False), _side(y_power, z_power, a, b, True))
    length = sum(float(x.reached[-1]) for x in sides)
    dense = [x.half.diagonal * np.linspace(0.0, 1.0, 2001) ** 4 for x in sides]
    largest = None
    if all(x.half.level for x in sides):
        bent = (np.abs(x.at(v).curvature).max() for x, v in zip(sides, dense, strict=True))
        largest = float(max(bent))
    curve = _Curve(sides, length, pace, largest)
    for closeness in CLOSENESS:
        found = [p for x in sides for p in curve.pieces(x, closeness)]
        wanted, ours, ignored = (
            np.concatenate([getattr(p, k) for p in found]) for k in ("curve", "fitted", "ignored")
        )
        if _turns(wanted, ignored) == _turns(ours, ignored):
            break
    else:
        raise ap.NotFitted("a superellipse's curvature turns more times than its formula's")
    capped = max(_from_formula(x, v) for x, v in zip(sides, dense, strict=True))
    for before, after in zip(found[:-1], found[1:], strict=True):
        after.poles[0] = before.poles[-1]
    return Quarter(
        (*(p.start for p in found), 1.0),
        np.array([p.poles for p in found]),
        length,
        (capped + max(p.distance for p in found)) / se.SIZE,
        max(p.fault for p in found),
        (sides[0].half.cap, sides[1].half.cap),
    )
