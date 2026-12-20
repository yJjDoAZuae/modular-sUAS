"""A quarter of a superellipse, y^p + z^q = 1, beside each of its axes, as the approximated class
builds it (oml.md section 3.5, "Next to the axes"): the formula with a cap where its curvature beside
an axis is infinite or climbs from zero too fast for a polynomial.

Each half of the quarter is a graph that starts at the axis point its own exponent shapes and ends
where both terms are a half. From an exponent of 1 up it is z = g(y), from y = 0. Below 1 the curve
arrives along the axis, and it is y = g(d), with d the distance down from the tip. OpenVSP's Cobra has
one exponent of 1 or more, so its two halves are one; a fuselage's section has two of any size
(`superellipse_fit`). Everything is over the curve's own half-widths, with no units.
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
#: How long the cap is whose curvature is zero on the axis (OQ-DES-OML70). Beside a tip it is half as
#: long as often as it must be to stay within the distance a cap may take, as it must where the other
#: exponent is above 12 or so.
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


def _rise(p: float) -> float:
    """The power of the distance from the axis point at which the half leaves it."""
    return p if p >= od.STRAIGHT_POWER else 1.0 / p


def capped(p: float) -> bool:
    """Whether the curve has a cap beside the axis point this exponent shapes."""
    rise = _rise(p)
    return od.STRAIGHT_POWER < rise < GRADUAL_POWER and rise != od.ELLIPSE_POWER


def _formula(p: float, v: Vec, q: float | None = None) -> tuple[Vec, Vec, Vec]:
    """The half's height and its first two derivatives, for v > 0: (1 - v^p)^(1/q), or, below an
    exponent of 1, (1 - (1 - v)^q)^(1/p), with v the distance down from the tip."""
    q = p if q is None else q
    if p < od.STRAIGHT_POWER:
        left = 1.0 - v
        r = 1.0 / p
        g = -np.expm1(q * np.log1p(-v))
        g1 = q * left ** (q - 1.0)
        g2 = -q * (q - 1.0) * left ** (q - 2.0)
    else:
        r = 1.0 / q
        g = 1.0 - v**p
        g1 = -p * v ** (p - 1.0)
        g2 = -p * (p - 1.0) * v ** (p - 2.0)
    first = r * g ** (r - 1.0) * g1
    return g**r, first, r * (r - 1.0) * g ** (r - 2.0) * g1**2 + r * g ** (r - 1.0) * g2


def _even_cap(p: float, v: float, q: float | None = None) -> tuple[float, float, float]:
    """c0, c2 and c4 of the cap c0 + c2 y^2 + c4 y^4 that meets the formula's height, slope and
    second derivative at v."""
    f, f1, f2 = (float(x) for x in _formula(p, np.array(v), q))
    c4 = (f2 - f1 / v) / (8.0 * v * v)
    c2 = (f1 / v - 4.0 * c4 * v * v) / 2.0
    return f - c2 * v * v - c4 * v**4, c2, c4


def _tip_cap(p: float, v: float, q: float) -> tuple[float, float, float, float]:
    """The same for c0 + c1 d + c2 d^2 + c3 d^3 beside a tip, where c0 is 0: the two sides of the
    tip meet on the axis, at an angle."""
    f, f1, f2 = (float(x) for x in _formula(p, np.array(v), q))
    c3 = (f2 * v * v / 2.0 - f1 * v + f) / v**3
    c2 = (f2 - 6.0 * c3 * v) / 2.0
    return 0.0, f1 - 2.0 * c2 * v - 3.0 * c3 * v * v, c2, c3


@dataclass(frozen=True, slots=True)
class Half:
    """One half of a quarter as a graph from its axis point to where both terms are a half,
    `diagonal`. `cap` is where the cap ends, 0 with none; `bend` where the two straight lines of a
    zero cap meet, over `cap`."""

    p: float
    diagonal: float
    cap: float
    #: The cap's coefficients: of 1, y^2 and y^4 where its curvature is finite on the axis, and of 1
    #: to d^3 beside a tip; where its curvature is zero there, the second derivative's height at the
    #: bend and at the cap's end.
    shape: tuple[float, ...]
    bend: float
    #: The height on the axis of a zero cap.
    top: float = 1.0
    #: The other exponent, which shapes the quarter's other axis point.
    q: float = 0.0
    #: How far the half is lowered so that a tip is on its axis, fading to nothing at the diagonal.
    lowered: float = 0.0

    @property
    def tip(self) -> bool:
        """Whether the curve arrives at the axis point along the axis, and is drawn from its tip."""
        return self.p < od.STRAIGHT_POWER

    @property
    def level(self) -> bool:
        """Whether the curvature is finite everywhere on the half's formula."""
        rise = _rise(self.p)
        return rise >= od.ELLIPSE_POWER or rise == od.STRAIGHT_POWER

    def jets(self, v: Vec) -> tuple[Vec, Vec, Vec]:
        """The height and its first two derivatives at distances `v` from the axis point."""
        out = self._jets(np.asarray(v, dtype=float))
        if not self.lowered:
            return out
        length = self.diagonal - self.cap
        z = np.clip((v - self.cap) / length, 0.0, 1.0)
        fade = ap.FADING[0]
        z0, z1, z2 = (
            x - self.lowered * fade.deriv(k)(z) / length**k if k else x - self.lowered * fade(z)
            for k, x in enumerate(out)
        )
        return z0, z1, z2

    def _jets(self, v: Vec) -> tuple[Vec, Vec, Vec]:
        if self.p == self.q == od.STRAIGHT_POWER:
            return 1.0 - v, -np.ones_like(v), np.zeros_like(v)
        on_axis = v <= 0.0
        out = [np.array(x) for x in _formula(self.p, np.where(on_axis, self.diagonal, v), self.q)]
        if on_axis.any():
            for x, value in zip(out, self._on_axis(), strict=True):
                x[on_axis] = value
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
        if len(self.shape) == len(("1", "d", "d^2", "d^3")):
            c0, c1, c2, c3 = self.shape
            out[0][inside] = c0 + y * (c1 + y * (c2 + y * c3))
            out[1][inside] = c1 + y * (2.0 * c2 + 3.0 * y * c3)
            out[2][inside] = 2.0 * c2 + 6.0 * c3 * y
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

    def _on_axis(self) -> tuple[float, float, float]:
        """The height, slope and second derivative at the axis point of a half with no cap."""
        rise = _rise(self.p)
        # The curve leaves the axis point as `top` and this much of v^rise.
        share = self.q**rise if self.tip else -1.0 / self.q
        second = 2.0 * share if rise == od.ELLIPSE_POWER else 0.0
        if rise != od.STRAIGHT_POWER:
            return self.top, 0.0, second
        return self.top, share, share * (1.0 - 1.0 / self.q)


def _zero_cap(p: float, diagonal: float, q: float, cap: float) -> Half:
    """The cap whose second derivative rises from 0 in two straight lines to the formula's, and whose
    height on the axis, and height and slope at its end, are the formula's. The bend is held where
    rounding would otherwise place it: just above an exponent of 2, where it runs into the axis, and
    just below 3, where the two lines become one."""
    rise = _rise(p)
    if rise < NEARLY_GRADUAL:
        at = _bend(p, q, cap) or 0.0
        level = LEAST_BEND + at**2 / (4.0 * LEAST_BEND)
        return _bent_cap(p, diagonal, at if at >= 2.0 * LEAST_BEND else level, q, cap)
    nearly = 1.0 / NEARLY_GRADUAL if p < od.STRAIGHT_POWER else NEARLY_GRADUAL
    last = _bend(nearly, nearly if q == p else q, cap) or GRADUAL_BEND
    rest = (GRADUAL_POWER - rise) / (GRADUAL_POWER - NEARLY_GRADUAL)
    return _bent_cap(p, diagonal, GRADUAL_BEND + rest * (last - GRADUAL_BEND), q, cap)


def _at_end(p: float, q: float, cap: float) -> tuple[float, float, float]:
    """The formula's height, slope and second derivative where a zero cap ends."""
    f, f1, f2 = (float(x) for x in _formula(p, np.array(cap), q))
    return f, f1, f2


def _start(p: float) -> float:
    """The formula's height at the axis point."""
    return 0.0 if p < od.STRAIGHT_POWER else 1.0


def _bend(p: float, q: float, cap: float) -> float | None:
    """Where the two lines of a zero cap meet, over its length, or None where they would meet on the
    axis. With s the distance over the cap's length, the slope at its end fixes the integral A of the
    second derivative, over its value at the end, and the height there the integral of (1 - s) times
    it. The bend is at s = 1 + K - 2 A, with K the second derivative there."""
    f, f1, f2 = _at_end(p, q, cap)
    whole = f1 / (cap * f2)
    moment = (f - _start(p)) / (cap**2 * f2)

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


def _bent_cap(p: float, diagonal: float, s: float, q: float, cap: float) -> Half:
    """The zero cap with its bend at `s`, which has the formula's height, slope and second derivative
    at its end. Its height on the axis is the formula's where `s` is `_bend`'s, and within 4e-7 of it
    where the bend is held. A tip must be on the axis, so the half beside one is lowered by that."""
    f, f1, f2 = _at_end(p, q, cap)
    k = 2.0 * f1 / (cap * f2) - 1.0 + s
    top = f - cap * f1 + cap**2 * f2 * float(_moment(np.array(k), np.array(s)))
    lowered = top if p < od.STRAIGHT_POWER else 0.0
    return Half(p, diagonal, cap, (k * f2, f2), s, top, q, lowered)


def _off(h: Half) -> float:
    """How far a half's cap is from the formula, along its height."""
    y = h.cap * MOVED_AT
    held = h.jets(np.append(0.0, y))[0]
    return max(
        abs(float(held[0]) - _start(h.p)), float(np.abs(held[1:] - _formula(h.p, y, h.q)[0]).max())
    )


@functools.lru_cache(maxsize=4096)
def half(p: float, distance: float = ap.DISTANCE_LIMIT, q: float | None = None) -> Half:
    """The half of a quarter of y^p + z^q = 1 beside the axis point p shapes, with the cap oml.md
    section 3.5 gives its exponent. Without `q` the two are one. `distance` is how far the fit may
    be from the formula, over the curve's size, along the half's height."""
    q = p if q is None else q
    tip = p < od.STRAIGHT_POWER
    diagonal = -math.expm1(-math.log(2.0) / q) if tip else 2.0 ** (-1.0 / p)
    top = _start(p)
    if not capped(p):
        return Half(p, diagonal, 0.0, (), 0.0, top, q)
    allowed = CAP_SHARE * distance * SIZE
    if _rise(p) > od.ELLIPSE_POWER:
        held = _zero_cap(p, diagonal, q, ZERO_CAP)
        while tip and _off(held) > allowed:
            held = _zero_cap(p, diagonal, q, held.cap / 2.0)
        return held

    def shape(v: float) -> tuple[float, ...]:
        return _tip_cap(p, v, q) if tip else _even_cap(p, v, q)

    def moved(v: float) -> float:
        return _off(Half(p, diagonal, v, shape(v), 0.0, top, q))

    low, high = 0.0, LONGEST_CAP * diagonal
    if moved(high) > allowed:
        for _ in range(HALVINGS):
            middle = (low + high) / 2.0
            low, high = (middle, high) if moved(middle) <= allowed else (low, middle)
        high = low
    return Half(p, diagonal, high, shape(high), 0.0, top, q)


def formula_jets(p: float, v: Vec, q: float | None = None) -> tuple[Vec, Vec, Vec]:
    """The formula itself, with no cap, at distances `v` > 0 from the axis point."""
    return _formula(p, np.asarray(v, dtype=float), q)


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
