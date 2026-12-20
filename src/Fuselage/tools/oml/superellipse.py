"""A superellipse of one exponent, y^p + z^p = 1, as the approximated class builds it (oml.md
section 3.5, "Next to the axes"): the formula with a cap where its curvature beside an axis is
infinite or climbs from zero too fast for a polynomial.

The curve is its own image in y = z, so one half of a quarter is enough: the graph z = g(y) from the
axis y = 0 to the diagonal. The exponents here are those of OpenVSP's Cobra, from 1 up. Everything is
over the curve's own half-width, with no units.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import approximate as ap
from oml import definition as od

Vec = NDArray[np.float64]
#: The exponent from which the curvature reaches zero on the axis gradually, with no cap.
GRADUAL_POWER = 3.0
#: How long the cap is whose curvature is zero on the axis (OQ-DES-OML70).
ZERO_CAP = 0.01
#: The part of the distance limit a cap of finite curvature may use (OQ-DES-OML70). The limit is over
#: the curve's size, which is twice its half-width.
CAP_SHARE = 0.5
SIZE = 2.0
#: Where a zero cap's two straight lines meet as the exponent reaches 3, over its length.
GRADUAL_BEND = 1.0 / 3.0
#: The bend comes no nearer the axis than this, over the cap's length, and leaves its own course to
#: level off there where it would come within twice this, below an exponent of about 2.08. Just above
#: 2 it would run into the axis, where no smooth surface could follow it.
LEAST_BEND = 0.02
#: From this exponent to 3 the two lines are so nearly one that rounding decides where they meet, and
#: the bend goes evenly to its place at 3 instead.
NEARLY_GRADUAL = 2.99
#: A cap reaches no farther than this part of the way to the diagonal.
LONGEST_CAP = 0.5
#: The halvings that find a cap's length, and the points its distance is found at.
HALVINGS = 60
MOVED_AT = np.linspace(0.0, 1.0, 101)[1:]


def capped(p: float) -> bool:
    """Whether the curve has a cap beside its axes."""
    return od.STRAIGHT_POWER < p < GRADUAL_POWER and p != od.ELLIPSE_POWER


def _formula(p: float, v: Vec) -> tuple[Vec, Vec, Vec]:
    """g(v) = (1 - v^p)^(1/p) and its first two derivatives, for v > 0."""
    q = 1.0 / p
    g = 1.0 - v**p
    g1 = -p * v ** (p - 1.0)
    g2 = -p * (p - 1.0) * v ** (p - 2.0)
    first = q * g ** (q - 1.0) * g1
    return g**q, first, q * (q - 1.0) * g ** (q - 2.0) * g1**2 + q * g ** (q - 1.0) * g2


def _even_cap(p: float, v: float) -> tuple[float, float, float]:
    """c0, c2 and c4 of the cap c0 + c2 y^2 + c4 y^4 that meets the formula's height, slope and
    second derivative at v."""
    f, f1, f2 = (float(x) for x in _formula(p, np.array(v)))
    c4 = (f2 - f1 / v) / (8.0 * v * v)
    c2 = (f1 / v - 4.0 * c4 * v * v) / 2.0
    return f - c2 * v * v - c4 * v**4, c2, c4


@dataclass(frozen=True, slots=True)
class Half:
    """The graph z = g(y) from the axis to the diagonal. `cap` is where the cap ends, 0 with none;
    `bend` where the two straight lines of a zero cap meet, over `cap`."""

    p: float
    diagonal: float
    cap: float
    #: The cap's coefficients: of 1, y^2 and y^4 where its curvature is finite on the axis; where it
    #: is zero, the second derivative's height at the bend and at the cap's end.
    shape: tuple[float, ...]
    bend: float
    #: The height on the axis of a zero cap.
    top: float = 1.0

    def jets(self, v: Vec) -> tuple[Vec, Vec, Vec]:
        """The height and its first two derivatives at distances `v` from the axis."""
        v = np.asarray(v, dtype=float)
        on_axis = v <= 0.0
        out = [np.array(x) for x in _formula(self.p, np.where(on_axis, self.diagonal, v))]
        if self.p == od.STRAIGHT_POWER:
            return 1.0 - v, -np.ones_like(v), np.zeros_like(v)
        out[0][on_axis], out[1][on_axis] = self.top, 0.0
        out[2][on_axis] = -1.0 if self.p == od.ELLIPSE_POWER else 0.0
        inside = v < self.cap
        if not inside.any():
            return out[0], out[1], out[2]
        y = v[inside]
        if len(self.shape) == len(("1", "y^2", "y^4")):
            c0, c2, c4 = self.shape
            out[0][inside] = c0 + c2 * y**2 + c4 * y**4
            out[1][inside] = 2.0 * c2 * y + 4.0 * c4 * y**3
            out[2][inside] = 2.0 * c2 + 12.0 * c4 * y**2
            return out[0], out[1], out[2]
        low, high = self.shape
        at = self.bend * self.cap
        rise, onward = low / at, (high - low) / (self.cap - at)
        a, d = np.minimum(y, at), np.maximum(y - at, 0.0)
        out[2][inside] = rise * a + onward * d
        out[1][inside] = rise * a**2 / 2.0 + low * d + onward * d**2 / 2.0
        out[0][inside] = (
            self.top
            + rise * a**3 / 6.0
            + low * at / 2.0 * d
            + low * d**2 / 2.0
            + onward * d**3 / 6.0
        )
        return out[0], out[1], out[2]


def _zero_cap(p: float, diagonal: float) -> Half:
    """The cap whose second derivative rises from 0 in two straight lines to the formula's, and whose
    height on the axis, and height and slope at its end, are the formula's. The bend is held where
    rounding would otherwise place it: just above an exponent of 2, where it runs into the axis, and
    just below 3, where the two lines become one."""
    if p < NEARLY_GRADUAL:
        at = _bend(p) or 0.0
        level = LEAST_BEND + at**2 / (4.0 * LEAST_BEND)
        return _bent_cap(p, diagonal, at if at >= 2.0 * LEAST_BEND else level)
    last = _bend(NEARLY_GRADUAL) or GRADUAL_BEND
    rest = (GRADUAL_POWER - p) / (GRADUAL_POWER - NEARLY_GRADUAL)
    return _bent_cap(p, diagonal, GRADUAL_BEND + rest * (last - GRADUAL_BEND))


def _at_end(p: float) -> tuple[float, float, float]:
    """The formula's height, slope and second derivative where a zero cap ends."""
    f, f1, f2 = (float(x) for x in _formula(p, np.array(ZERO_CAP)))
    return f, f1, f2


def _bend(p: float) -> float | None:
    """Where the two lines of a zero cap meet, over its length, or None where they would meet on the
    axis. With s the distance over the cap's length, the slope at its end fixes the integral A of the
    second derivative, over its value at the end, and the height there the integral of (1 - s) times
    it. The bend is at s = 1 + K - 2 A, with K the second derivative there."""
    f, f1, f2 = _at_end(p)
    whole = f1 / (ZERO_CAP * f2)
    moment = (f - 1.0) / (ZERO_CAP**2 * f2)

    def miss(k: Vec) -> Vec:
        return np.asarray(whole - _moment(k, 1.0 + k - 2.0 * whole) - moment)

    # K on the formula's own curve is the starting side: there the bend lies past where it must
    grid = np.linspace(max(0.0, 2.0 * whole - 1.0), 1.0, 2001)[1:-1]
    signs = np.sign(miss(grid))
    changes = np.flatnonzero(signs[1:] != signs[:-1])
    if not len(changes):
        return None
    i = int(changes[-1])
    low, high = float(grid[i]), float(grid[i + 1])
    for _ in range(HALVINGS):
        middle = (low + high) / 2.0
        low, high = (middle, high) if np.sign(miss(np.array(middle))) == signs[i] else (low, middle)
    return 1.0 + low - 2.0 * whole


def _moment(k: Vec, s: Vec) -> Vec:
    """The integral over the cap of the distance from the axis times the second derivative, which is
    `k` at the bend `s` and 1 at the end."""
    rest = 1.0 - s
    return np.asarray(k * s * s / 3.0 + rest * (s * (k + 1.0) / 2.0 + rest * (k + 2.0) / 6.0))


def _bent_cap(p: float, diagonal: float, s: float) -> Half:
    """The zero cap with its bend at `s`, which has the formula's height, slope and second derivative
    at its end. Its height on the axis is the formula's where `s` is `_bend`'s, and within 4e-7 of it
    where the bend is held."""
    f, f1, f2 = _at_end(p)
    k = 2.0 * f1 / (ZERO_CAP * f2) - 1.0 + s
    top = f - ZERO_CAP * f1 + ZERO_CAP**2 * f2 * float(_moment(np.array(k), np.array(s)))
    return Half(p, diagonal, ZERO_CAP, (k * f2, f2), s, top)


@functools.lru_cache(maxsize=4096)
def half(p: float, distance: float = ap.DISTANCE_LIMIT) -> Half:
    """The half of a quarter of y^p + z^p = 1 beside one axis, with the cap oml.md section 3.5
    gives its exponent."""
    if p < od.STRAIGHT_POWER:
        raise ValueError(f"an exponent below 1, {p!r}, has a cusp, which this half does not build")
    diagonal = 2.0 ** (-1.0 / p)
    if not capped(p):
        return Half(p, diagonal, 0.0, (), 0.0)
    if p > od.ELLIPSE_POWER:
        return _zero_cap(p, diagonal)
    allowed = CAP_SHARE * distance * SIZE

    top = 1.0  # the formula's height on the axis

    def moved(v: float) -> float:
        c0, c2, c4 = _even_cap(p, v)
        y = v * MOVED_AT
        along = np.abs(c0 + c2 * y**2 + c4 * y**4 - _formula(p, y)[0])
        return max(abs(c0 - top), float(along.max()))

    low, high = 0.0, LONGEST_CAP * diagonal
    if moved(high) > allowed:
        for _ in range(HALVINGS):
            middle = (low + high) / 2.0
            low, high = (middle, high) if moved(middle) <= allowed else (low, middle)
        high = low
    return Half(p, diagonal, high, _even_cap(p, high), 0.0)


def formula_jets(p: float, v: Vec) -> tuple[Vec, Vec, Vec]:
    """The formula itself, with no cap, at distances `v` > 0 from the axis."""
    return _formula(p, np.asarray(v, dtype=float))


def fewest(h: Half) -> int:
    """The fewest pieces from a cap to the diagonal, each no more than `GRADING` times as far from
    the axis at its end as at its start."""
    return max(1, math.ceil(math.log(h.diagonal / h.cap, ap.GRADING)))


def spaced(start: float, end: float, pieces: int) -> list[float]:
    """Where `pieces` pieces end from `start` to `end`, each the same number of times as long as the
    one before, with `start` itself."""
    ends = start * (end / start) ** (np.arange(pieces) / pieces)
    return [*(float(x) for x in ends), end]


def graded(h: Half, pieces: int) -> list[float]:
    """Where the pieces of a half end, from the axis to the diagonal: at the cap's bend and end, and
    then at `pieces` more crowded toward the axis. Without a cap they are even."""
    if h.p == od.STRAIGHT_POWER:
        return [0.0, h.diagonal]
    if h.cap:
        bend = [h.bend * h.cap] if h.bend else []
        return [0.0, *bend, *spaced(h.cap, h.diagonal, max(pieces, fewest(h)))]
    return [float(x) for x in h.diagonal * np.arange(pieces + 1) / pieces]
