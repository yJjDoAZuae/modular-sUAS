"""The Cobra's formula fitted as B-spline surfaces (oml.md sections 3.5 and 3.11; IP-OML-72).

A section of the Cobra is a superellipse of half-width W and half-height H, so its points are
(W y, H z) for a point (y, z) of the superellipse of the section's exponent whose half-width and
half-height are 1. The surface over one quarter of the body is therefore built from functions of one
parameter each: along the body x, W, H and the exponent, and across it y and z. Both directions are
quintic and continuous in curvature, each a run of pieces that take the target's value and first two
derivatives at their ends. Pieces are halved until the sections and the outlines meet section 3.5's
limits, checked against the formula itself.

Where an outline passes from its nose curve to its straight aft line its curvature steps, and the
target goes evenly from one to the other over a window, as a fit of section 3.5 does. Lengths are in
m, and X is the distance behind the nose's top.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numpy.polynomial import Chebyshev
from numpy.typing import NDArray

from oml import approximate as ap
from oml import cobra as cb
from oml import definition as od
from oml import superellipse as se

Vec = NDArray[np.float64]
#: A function's value and first two derivatives.
Jet = tuple[float, float, float]
Curve = Callable[[float], Jet]
MM_PER_M = 1000.0

#: The pieces a half quarter of a section, and of the nose's curve, starts with.
ACROSS = 4
ALONG = 4
#: The pieces the straight aft part, a blend of exponents and a window start with.
AFT = 2
BLEND = 6
IN_WINDOW = 8
#: The part of the distance limit an outline's cap or window may take. Section 3.5 gives each half
#: of it, and a section's cap takes the other half; where the two meet, the rest is left for the fit
#: between its pieces' ends.
OUTLINE_SHARE = 0.4
#: The part the window of a blend of exponents may take, which starts where an outline's window may.
POWER_SHARE = 0.25
OUTLINE_LIMIT = 0.5 * ap.DISTANCE_LIMIT
#: A window reaches this part of the way to the nearer end of what it joins.
WIDEST = 0.5
#: An aft line that starts nearer the nose's top than this many times its cap is joined by one
#: piece across the top.
NEAR_TOP = 2.0
#: A window may be this part of a cap long however near the cap's end it lies.
CLOSE_TO_CAP = 0.05
#: The step of the exponent its derivatives are found over.
POWER_STEP = 2e-3
#: Below 2 the step is also no more than this part of the way to 2, down to the least step.
POWER_STEPS_TO_2 = 10.0
LEAST_POWER_STEP = 1e-4
#: Five points' places in steps, and what each counts for in a first and a second derivative.
FIVE = (-2, -1, 0, 1, 2)
FIRST_BY_FIVE = np.array([1.0, -8.0, 0.0, 8.0, -1.0]) / 12.0
SECOND_BY_FIVE = np.array([-1.0, 16.0, -30.0, 16.0, -1.0]) / 12.0
#: The points each piece is checked at along and across, and the most rounds of halving.
CHECKED_ALONG = np.linspace(0.0, 1.0, 9)
CHECKED_ACROSS = np.linspace(0.0, 1.0, 13)
CHECKED_OUTLINE = np.linspace(0.0, 1.0, 33)
ROUNDS = 8
#: The part of the curvature limit past which a section's own pieces are halved, not the body's.
ACROSS_SHARE = 0.5
#: The part of the curvature limit the window at the start of a blend of exponents may take, and
#: what is left of an outline's window on the line behind it.
BEND_SHARE = 0.25
#: The places in a cap, and beyond it, a section's change of curvature is found at.
BENT_AT = 101
#: The angle a side turns through, in rad, that bows by the distance limit over its length. Just
#: above an exponent of 1 the sides turn less, and double precision does not hold their curvature to
#: a part of its own: a fit's error is judged over no less than this angle over the distance from
#: the axis.
STRAIGHT_TURN_RAD = 8.0 * ap.DISTANCE_LIMIT * se.SIZE / 2.0
#: The points an outline's window is checked at, in it and behind it.
WINDOW_CHECKS = 81
#: Two ends of pieces closer than this, over the nose's length, are one.
SAME = 1e-9
#: Below an exponent of 2, the pieces a half starts with, the part of them in the cap, and the most
#: they may crowd toward the axis.
CROWDED = 8
IN_CAP = 0.25
STEEPEST = 40.0
#: The pieces a half of a blend from between 2 and 3 starts with beyond its cap, and where they start.
OPENING = 9
OPENS_AT = 0.1
#: The law of a cap's length, and how near 2 the pieces of a blend stop following it.
CAP_LAW = (1.01, 1.08)
LEVELS_OFF = 0.05
FOLLOWED = 1.98
#: The exponent whose section, with its cap, stands for 2's in a blend that reaches 2 from below.
BELOW_ELLIPSE = od.ELLIPSE_POWER - 1e-9
#: The questions a blend of exponents waits on that passes from 2 to above it, and from 1.
OPEN_THROUGH_2 = "OQ-DES-OML101"
OPEN_FROM_1 = "OQ-DES-OML102"


class ExponentRefused(ValueError):
    """A blend of exponents whose sections change kind on the way."""


# --- across the body ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Across:
    """The quarter of a section of half-width and half-height 1, from its widest point to its top,
    for any exponent between two. Every exponent's section has the same knots."""

    low: float
    high: float
    #: Where the pieces of half of it end, before they are halved: the distances from the axis at
    #: the middle exponent, which serve as the parameter of every exponent's section.
    starts: tuple[float, ...]
    #: How many equal parts each of those pieces is in.
    parts: tuple[int, ...]
    knots: Vec
    #: The distance limit its caps take half of, over a curve of half-width 1's size.
    distance: float = ap.DISTANCE_LIMIT

    @property
    def exact(self) -> bool:
        """Whether every section is a quarter of an ellipse, which a rational conic is exactly."""
        return self.low == self.high == od.ELLIPSE_POWER

    def half(self, p: float) -> se.Half:
        """Half of the section of exponent `p`. In a blend that reaches 2 from below, the section at
        2 has the cap the sections beside it have: an ellipse itself has none, and the surface
        would step there by half the distance limit."""
        beside = self.low < od.ELLIPSE_POWER == self.high
        return se.half(min(p, BELOW_ELLIPSE) if beside else p, self.distance)


#: A quarter of a circle of radius 1 as a rational conic: its poles and weights.
CONIC = np.array([[1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
CONIC_WEIGHTS = np.array([1.0, math.sqrt(0.5), 1.0])


def _by_length(p1: Vec, p2: Vec) -> tuple[Vec, Vec]:
    """The first two derivatives of a curve by its own length, from those by its parameter."""
    n2 = float(p1 @ p1)
    t = p1 / math.sqrt(n2)
    return t, (p2 - t * float(t @ p2)) / n2


def _near_cap(p: float, distance: float) -> float:
    """Where the cap of an exponent up to 2 ends, but leveling off toward 2. With e = 2 - p, and d
    the distance the cap may move the curve, a cap's length is (d exp(1.01 + 1.08 (p - 1)) / e)^(1/p)
    within 2 % from 1.001 to 1.99. Toward 2 it grows without limit, which no shared set of knots can
    follow, so e levels off there. A piece then no longer ends where the cap does, but so near 2 the
    cap and the formula differ little there."""
    d = se.CAP_SHARE * distance * se.SIZE
    followed = min(p, FOLLOWED)

    def law(p: float, away: float) -> float:
        grown = math.exp(CAP_LAW[0] + CAP_LAW[1] * (p - od.STRAIGHT_POWER))
        return float((d * grown / away) ** (1.0 / p))

    level = math.hypot((od.ELLIPSE_POWER - p) ** 2, LEVELS_OFF**2) ** 0.5
    exact = law(followed, od.ELLIPSE_POWER - followed)
    return law(p, level) * se.half(followed, distance).cap / exact


def _crowded(cap: float, diagonal: float, pieces: int) -> list[float]:
    """Where `pieces` pieces end from the axis to the diagonal, A sinh(B w) at even steps of w, with
    the cap's end at w = `IN_CAP`. One smooth law for every exponent lets the pieces of a short cap
    and a long one share knots: pieces even in the cap and growing beyond it would have a break in
    their spacing at its end, which halving them does not smooth."""
    low, high = 0.0, STEEPEST
    for _ in range(ap.HALVINGS):
        b = (low + high) / 2.0
        near = math.sinh(b * IN_CAP) / math.sinh(b) < cap / diagonal
        low, high = (low, b) if near else (b, high)
    if high * IN_CAP < SAME:
        return [diagonal * k / pieces for k in range(pieces + 1)]
    return [diagonal * math.sinh(high * k / pieces) / math.sinh(high) for k in range(pieces + 1)]


def _opening(cap: float, diagonal: float, pieces: int) -> list[float]:
    """Where `pieces` pieces end from a cap's end to the diagonal, with the cap's end itself:
    A (w + C w^3) at even steps of w, from a tenth of the way. The pieces open out from the cap but
    stay short at the corner, which a blend to a high exponent makes sharp."""
    w0 = OPENS_AT
    c = (w0 * diagonal / cap - 1.0) / (1.0 - w0**3 * diagonal / cap)
    w = w0 + (1.0 - w0) * np.arange(pieces + 1) / pieces
    return [float(v) for v in diagonal * (w + c * w**3) / (1.0 + c)]


def _ends(low: float, high: float, p: float, distance: float) -> list[float]:
    """Where the pieces of half a section of exponent `p` end, as many for every exponent of the
    blend from `low` to `high`: distances from the axis, the last the diagonal's."""
    h = se.half(p, distance)
    if low < od.ELLIPSE_POWER and se.capped(low):
        toward_2 = low < high > od.ELLIPSE_POWER - 2.0 * LEVELS_OFF
        return _crowded(_near_cap(p, distance) if toward_2 else h.cap, h.diagonal, CROWDED)
    if se.capped(low):
        # from 3 up there is no cap, but there are the others' pieces
        bend = h.bend if p < se.GRADUAL_POWER else se.GRADUAL_BEND
        return [0.0, bend * se.ZERO_CAP, *_opening(se.ZERO_CAP, h.diagonal, OPENING)]
    pieces = 1 if p == od.STRAIGHT_POWER else ACROSS
    return [h.diagonal * k / pieces for k in range(pieces + 1)]


def across(
    low: float, high: float, parts: tuple[int, ...] = (), distance: float = ap.DISTANCE_LIMIT
) -> Across:
    """The quarter sections for exponents from `low` to `high`, each of the pieces a half starts with
    in as many parts as `parts` gives, or whole. Raises
    ExponentRefused where the curve changes kind in between: at 1, where it has corners, and just
    above 2, where its curvature on the axes drops from an ellipse's to zero."""
    if low < high:
        waits = [
            f"at {at:g} the section's curve changes kind; how that is built is open in oml.md {name}"
            for at, changes, name in (
                (od.STRAIGHT_POWER, low == od.STRAIGHT_POWER, OPEN_FROM_1),
                (od.ELLIPSE_POWER, low <= od.ELLIPSE_POWER < high, OPEN_THROUGH_2),
            )
            if changes
        ]
        if waits:
            raise ExponentRefused(
                f"its section exponents blend between {low:g} and {high:g}, and {', and '.join(waits)}"
            )
    if low == high == od.ELLIPSE_POWER:
        return Across(low, high, (), (), np.array([0.0, 1.0]))
    starts = _ends(low, high, (low + high) / 2.0, distance)
    parts = parts or (1,) * (len(starts) - 1)
    half = np.append(
        np.concatenate(
            [
                np.linspace(u, v, n, endpoint=False)
                for u, v, n in zip(starts[:-1], starts[1:], parts, strict=True)
            ]
        ),
        starts[-1],
    )
    return Across(
        low, high, tuple(starts), parts, np.append(half, 2.0 * half[-1] - half[-2::-1]), distance
    )


def halved(a: Across, missed: set[int]) -> Across:
    """The same sections with those pieces across in twice as many parts in which one of the pieces
    numbered in `missed` lies, from either end."""
    of = np.repeat(np.arange(len(a.parts)), a.parts)
    found = {int(np.concatenate([of, of[::-1]])[i]) for i in missed}
    parts = tuple(n * (1 + (i in found)) for i, n in enumerate(a.parts))
    return across(a.low, a.high, parts, a.distance)


def bezier(value: Vec, first: Vec, second: Vec, knots: Vec) -> Vec:
    """Quintic Bezier poles of each piece between `knots`, from the function's value and first two
    derivatives there: pieces by six poles by whatever the function's values are."""
    h = np.diff(knots).reshape((-1,) + (1,) * (value.ndim - 1))
    n, m = ap.DEGREE, ap.DEGREE * (ap.DEGREE - 1)
    a, b, c = value[:-1], first[:-1] * h / n, second[:-1] * h * h / m
    d, e, f = value[1:], first[1:] * h / n, second[1:] * h * h / m
    return np.stack([a, a + b, a + 2.0 * b + c, d - 2.0 * e + f, d - e, d], axis=1)


def section_poles(a: Across, p: float) -> Vec:
    """The Bezier poles of the unit quarter of exponent `p`: pieces by poles by (y, z). Over the
    first half the curve is (g(v), v), with v, the distance from the axis, a smooth function of the
    shared parameter, and the second half is its image in y = z. The whole is then widened so that
    it meets the side axis at 1: below an exponent of 2 a cap ends short of it, and from 2 up it does
    not, so that an upper and a lower half of two exponents would not meet along the side."""
    if a.exact:
        return CONIC[None]
    v, rate, gain = _distance(a, p)
    g, g1, g2 = a.half(p).jets(v)
    point = np.stack([g, v], axis=1)
    first = np.stack([g1 * rate, rate], axis=1)
    second = np.stack([g2 * rate**2 + g1 * gain, gain], axis=1)
    poles = bezier(
        np.concatenate([point, point[-2::-1, ::-1]]),
        np.concatenate([first, -first[-2::-1, ::-1]]),
        np.concatenate([second, second[-2::-1, ::-1]]),
        a.knots,
    )
    poles[..., 0] /= g[0]
    return poles


def _distance(a: Across, p: float) -> tuple[Vec, Vec, Vec]:
    """The distance from the axis, and its first two derivatives by the shared parameter, at the
    knots of the first half of exponent `p`'s section. It takes the pieces' ends at the middle
    exponent to those at `p` and is continuous in its second derivative, so that halving the pieces
    halves a smooth curve's."""
    at, ends = np.array(a.starts), np.array(_ends(a.low, a.high, p, a.distance))
    # A zero cap's bend moves with the exponent, from the axis just above 2 to a third of the cap at
    # 3. The uneven pace that takes is kept inside the cap.
    n = 2 if a.low > od.ELLIPSE_POWER and se.capped(a.low) else 0
    rate, gain = _smooth(at[n:], ends[n:])
    if n:
        pace = np.diff(ends[: n + 1]) / np.diff(at[: n + 1])
        rate = np.concatenate([pace[:1], 2.0 / (1.0 / pace[:-1] + 1.0 / pace[1:]), rate])
        gain = np.concatenate([np.zeros(n), gain])
    # on the diagonal the curve runs on into its image with the same second derivative
    h = a.half(p)
    gain[-1] = float(h.jets(np.array([h.diagonal]))[2][0]) * rate[-1] ** 2 / 2.0
    pieces = bezier(ends, rate, gain, at)
    out: list[list[float]] = [[], [], []]
    for poles, long, n in zip(pieces, np.diff(at), a.parts, strict=True):
        for k, basis in enumerate(bernstein(ap.DEGREE, np.arange(n) / n)):
            out[k] += list(basis @ poles / long**k)
    last = (ends[-1], rate[-1], gain[-1])
    v, first, second = (np.array([*q, end]) for q, end in zip(out, last, strict=True))
    return v, first, second


def _smooth(at: Vec, ends: Vec) -> tuple[Vec, Vec]:
    """The first two derivatives at its knots of the natural cubic spline that takes `at` to `ends`.
    One section's caps may be many times as long as another's, and with the rate matched only knot
    by knot the curve between would bend where it should not."""
    h = np.diff(at)
    pace = np.diff(ends) / h
    if len(h) == 1:
        return np.full(2, pace[0]), np.zeros(2)
    lhs = np.diag(2.0 * (h[:-1] + h[1:])) + np.diag(h[1:-1], 1) + np.diag(h[1:-1], -1)
    gain = np.concatenate([[0.0], np.linalg.solve(lhs, 6.0 * np.diff(pace)), [0.0]])
    rate = pace - h * (2.0 * gain[:-1] + gain[1:]) / 6.0
    last = pace[-1] + h[-1] * (gain[-2] + 2.0 * gain[-1]) / 6.0
    return np.append(rate, last), gain


# --- along the body ----------------------------------------------------------------------------


def _window(left: Curve, right: Curve, at: float, half: float, end: float) -> Curve:
    """A function that is `left`, then over a window of `2 half` takes up the second derivative of
    `right` evenly, and then is `right` but for a small movement that fades to nothing at `end`.
    The window is placed where the slope at its end comes out `right`'s."""

    def apart(x: float) -> Jet:
        a, b = left(x), right(x)
        return b[0] - a[0], b[1] - a[1], b[2] - a[2]

    def missed(middle: float) -> float:
        gained = sum(
            float(w) * apart(middle + half * float(z))[2] * float(ap.EVEN_STEP(z))
            for z, w in zip(ap.NODES, ap.NODE_WEIGHTS, strict=True)
        )
        return half * gained - apart(middle + half)[1]

    low, high = at - half, at + half
    start = missed(low)
    if start * missed(high) > 0.0:
        raise ap.NotFitted("no window takes up the step in an outline's curvature")
    for _ in range(ap.HALVINGS):
        middle = (low + high) / 2.0
        low, high = (middle, high) if missed(middle) * start > 0.0 else (low, middle)
    middle = (low + high) / 2.0
    a, b = middle - half, middle + half
    second = Chebyshev.interpolate(
        lambda xs: np.array(
            [apart(float(x))[2] * float(ap.EVEN_STEP((x - middle) / half)) for x in xs]
        ),
        ap.WINDOW_DEGREE,
        domain=[a, b],
    )
    first = second.integ(lbnd=a)
    value = first.integ(lbnd=a)
    off = float(value(b)) - apart(b)[0]
    off_rate = float(first(b)) - apart(b)[1]
    rest = end - b

    def jets(x: float) -> Jet:
        if x <= a:
            return left(x)
        if x <= b:
            g = left(x)
            return g[0] + float(value(x)), g[1] + float(first(x)), g[2] + float(second(x))
        g, z = right(x), (x - b) / rest
        fade = [
            (off * float(p.deriv(k)(z)) + off_rate * rest * float(q.deriv(k)(z))) / rest**k
            for k in range(3)
            for p, q in [(ap.FADING[0], ap.FADING[1])]
        ]
        return g[0] + fade[0], g[1] + fade[1], g[2] + fade[2]

    return jets


def cap_distance(f: cb.Formula, share: float, *radii_m: float) -> float:
    """The distance limit for the caps of a curve whose largest half-width is the largest of
    `radii_m`, so that they take `share` of the body's. The limit is over the body's size, and a
    long nose or a tall half section is larger than the half of it a curve alone would have."""
    widest = se.SIZE * max(radii_m)
    least = min(1.0, f.size_m() / widest) if widest else 1.0
    return ap.DISTANCE_LIMIT * share / se.CAP_SHARE * least


def one_line(o: cb.Outline, h: se.Half) -> bool:
    """Whether the outline is one line from the tip: in the formula, or because its line leaves the
    nose's curve inside the cap at the tip, where the two are closer than the cap is to either."""
    return o.x0 <= -o.a or o.r0 <= h.cap * o.b


@dataclass(frozen=True, slots=True)
class Track:
    """One outline as it is built: its nose radius, 0 where it is one line from the tip; and the
    function of X it follows from `start` on, before which it is the nose's curve. `places` are the
    X at which a piece must end, and `rounded` the stretches whose curvature is not the
    formula's."""

    radius: float
    start: float
    follows: Curve
    places: list[float] = field(default_factory=list)
    rounded: list[tuple[float, float]] = field(default_factory=list)


def _line(o: cb.Outline, r0: float) -> Curve:
    slope = (o.r_aft - r0) / (o.x_aft - o.x0)
    return lambda x: (r0 + (x - o.x0) * slope, slope, 0.0)


def _nose(o: cb.Outline, h: se.Half | None) -> Curve:
    """The nose's curve as a function of X, with its cap, or the formula with no half given."""

    def jets(x: float) -> Jet:
        s = np.array([abs(x) / o.a])
        # below 2 the formula has no second derivative on the axis itself
        g = se.formula_jets(o.p, np.maximum(s, SAME)) if h is None else h.jets(s)
        back = -1.0 if x < 0.0 else 1.0
        return (
            o.b * float(g[0][0]),
            back * o.b / o.a * float(g[1][0]),
            o.b / o.a**2 * float(g[2][0]),
        )

    return jets


def _moved(target: Curve, o: cb.Outline, xs: Vec) -> float:
    """How far the target lies from the outline's formula, across it."""
    nose, line = _nose(o, None), _line(o, o.r0)
    worst = 0.0
    for x in xs:
        exact = nose(float(x)) if x < o.x0 else line(float(x))
        worst = max(worst, abs(target(float(x))[0] - exact[0]) / math.hypot(1.0, exact[1]))
    return worst


def _bridge(o: cb.Outline, h: se.Half, allowed: float, line: Curve) -> tuple[Curve, float] | None:
    """One quintic piece across the nose's top, from the nose's curve to the aft line, as long as
    keeps it within the distance allowed, or None where even the shortest does not. `h` is half of
    the nose's curve with its cap, which the piece may start inside."""
    nose = _nose(o, h)

    def piece(v: float) -> Curve:
        value, first, second = (np.array([a, b]) for a, b in zip(nose(-v), line(v), strict=True))
        poles = bezier(value, first, second, np.array([-v, v]))[0]

        def jets(x: float) -> Jet:
            if x <= -v:
                return nose(x)
            if x >= v:
                return line(x)
            b = bernstein(ap.DEGREE, np.array([(x + v) / (2.0 * v)]))
            at = [float((row @ poles)[0]) / (2.0 * v) ** k for k, row in enumerate(b)]
            return at[0], at[1], at[2]

        return jets

    low, high = abs(o.x0), WIDEST * min(o.a, o.x_aft)
    for _ in range(ap.HALVINGS):
        v = (low + high) / 2.0
        near = _moved(piece(v), o, np.linspace(-v, v, WINDOW_CHECKS)) <= allowed
        low, high = (v, high) if near else (low, v)
    return (piece(low), low) if low > abs(o.x0) else None


def track(o: cb.Outline, h: se.Half, allowed: float, tip: float) -> Track:
    """The outline as it is built. `h` is half of the nose's curve, `allowed` is how far a window may
    move it, and `tip` the X of the body's tip."""
    if one_line(o, h):
        rise = o.r_aft / (o.x_aft - tip)
        return Track(0.0, tip, lambda x: ((x - tip) * rise, rise, 0.0))
    nose, cap = _nose(o, h), h.cap * o.a
    if o.creased or o.p == od.STRAIGHT_POWER or (o.x0 == 0.0 and o.p > od.ELLIPSE_POWER):
        # the line starts at the cap's own top; with no crease the curvature there is zero on both
        # sides, so nothing steps
        return Track(o.b, 0.0, _line(o, nose(0.0)[0]), [0.0], [(-cap, 0.0)] if cap else [])
    line = _line(o, o.r0)
    if cap and abs(o.x0) < NEAR_TOP * cap:
        bridge = _bridge(o, h, allowed, line)
        if bridge:
            across_top, v = bridge
            # a piece shorter than the cap leaves the cap's own end before it
            return Track(o.b, -v, across_top, [-v, 0.0, v], [(-max(v, cap), v)])
    # a window crosses neither the nose's top, where the curve is the less smooth, nor a cap's end;
    # within the cap it may cross the top
    inner = abs(o.x0) if o.x0 else o.a
    if cap:
        inner = max(abs(abs(o.x0) - cap), CLOSE_TO_CAP * cap)
    room = WIDEST * min(o.a - abs(o.x0), o.x_aft - o.x0, inner)
    bend = BEND_SHARE * ap.CURVATURE_LIMIT * _largest(o, h)

    def attempt(half: float) -> Curve | None:
        try:
            got = _window(nose, line, o.x0, half, o.x_aft)
        except ap.NotFitted:
            return None
        near = np.linspace(o.x0 - 2.0 * half, o.x0 + 2.0 * half, WINDOW_CHECKS)
        behind = np.linspace(o.x0, o.x_aft, WINDOW_CHECKS)
        xs = np.concatenate([near[near < o.x_aft], behind])
        # behind the window the line is bent by the movement that fades out along it
        bent = max(abs(got(float(x))[2]) for x in behind if x > o.x0 + 2.0 * half)
        return got if bent <= bend and _moved(got, o, xs) <= allowed else None

    low, high = 0.0, room / 2.0
    best = attempt(high)
    if best is not None:
        low = high
    else:
        for _ in range(ap.HALVINGS // 2):
            half = (low + high) / 2.0
            got = attempt(half)
            if got is None:
                high = half
            else:
                low, best = half, got
    if best is None:
        raise ap.NotFitted("no window takes up the step in an outline's curvature")
    reach = 2.0 * low
    places = [float(x) for x in np.linspace(o.x0 - reach, o.x0 + reach, IN_WINDOW + 1)]
    rounded = [(o.x0 - reach, o.x0 + reach)]
    if cap and o.x0 > -cap:
        rounded.insert(0, (-cap, cap))
    return Track(o.b, o.x0 - reach, best, places, rounded)


def moved_by_power(p: float) -> float:
    """How far a section of half-width and half-height 1 moves for a small change of its exponent,
    over that change: the most it moves anywhere, on the diagonal, where its distance from the
    center is 2^(1/2 - 1/p)."""
    return math.sqrt(2.0) * 2.0 ** (-1.0 / p) * math.log(2.0) / p**2


def bent_by_power(p: float, towards: float, distance: float) -> float:
    """How much a section's curvature changes for a small change of its exponent from `p` toward
    another, over that change: the most beside an axis, over the same curvature the checks take."""
    step = math.copysign(min(POWER_STEP, abs(towards - p)), towards - p)
    a, b = se.half(p, distance), se.half(p + step, distance)
    s = np.linspace(0.0, 1.0, BENT_AT)
    v = np.concatenate(
        [a.cap * s, (a.cap ** (1.0 - s) * a.diagonal**s) if a.cap else a.diagonal * s]
    )

    def bend(h: se.Half) -> Vec:
        _g, first, second = h.jets(v)
        return np.asarray(np.abs(second) / (1.0 + first**2) ** 1.5)

    before, after = bend(a), bend(b)
    largest = np.full_like(before, before.max()) if p >= od.ELLIPSE_POWER else before
    floor = np.maximum(largest, STRAIGHT_TURN_RAD / np.maximum(v, a.cap or a.diagonal))
    return float((np.abs(after - before) / floor).max() / abs(step))


def power_track(
    f: cb.Formula, start: float, nose: float, aft: float, allowed: float, distance: float
) -> tuple[Curve, list[float]]:
    """A half's exponent as a function of X: the nose's, then the blend, whose second derivative
    steps where it starts, over a window, as long as moves no section by more than `allowed`, and
    no section's curvature by more than `BEND_SHARE` of its limit. `distance` is the sections' caps'
    distance limit. And where its pieces must end."""
    if nose == aft:
        return (lambda _x: (nose, 0.0, 0.0)), []
    end = f.cobra.aft_length_m
    k = math.pi / (end - start)

    def blend(x: float) -> Jet:
        s, d = k * (x - start), 0.5 * (aft - nose)
        return nose + d * (1.0 - math.cos(s)), d * k * math.sin(s), d * k * k * math.cos(s)

    most = min(
        allowed / (f.size_m() / 2.0 * moved_by_power(min(nose, aft))),
        BEND_SHARE * ap.CURVATURE_LIMIT / bent_by_power(nose, aft, distance),
    )

    def off(half: float) -> tuple[Curve, float]:
        got = _window(lambda _x: (nose, 0.0, 0.0), blend, start, half, end)
        xs = np.linspace(start - 2.0 * half, start + 2.0 * half, WINDOW_CHECKS)
        exact = (blend(max(float(x), start))[0] for x in xs)
        return got, max(abs(got(float(x))[0] - e) for x, e in zip(xs, exact, strict=True))

    low, high = 0.0, WIDEST / 2.0 * min(end - start, start + f.cobra.nose_x_radius_m)
    for _ in range(ap.HALVINGS // 2):
        half = (low + high) / 2.0
        low, high = (half, high) if off(half)[1] <= most else (low, half)
    near = np.linspace(start - 2.0 * low, start + 2.0 * low, IN_WINDOW // 2 + 1)
    places = (*near, *np.linspace(start + 2.0 * low, end, BLEND + 1)[1:])
    return off(low)[0], [float(x) for x in places]


@dataclass(frozen=True, slots=True)
class Place:
    """Where a piece along the body ends: at X, and, near the tip where the nose's curve is steep,
    how far that curve is from the axis over its radius."""

    x: float
    out: float | None = None


class _Body:
    """The targets along the body, and where its pieces end. `distances` are the distance limits of
    the caps of the upper and the lower sections."""

    def __init__(self, f: cb.Formula, distances: dict[str, float]):
        c = f.cobra
        self.f = f
        self.a, self.p, self.end = c.nose_x_radius_m, c.x_power, c.aft_length_m
        self.size = f.size_m()
        allowed = OUTLINE_SHARE * ap.DISTANCE_LIMIT * self.size
        self.outlines = {"width": f.waterline, "upper": f.upper, "lower": f.lower}
        radii = (c.nose_y_radius_m, c.nose_upper_radius_m, c.nose_lower_radius_m)
        self.half = se.half(c.x_power, cap_distance(f, OUTLINE_SHARE, c.nose_x_radius_m, *radii))
        # a cap rounds the nose's tip off, and an outline that is one line starts where it then is
        curved = any(not one_line(o, self.half) for o in self.outlines.values())
        self.tip = -self.a * float(self.half.jets(np.array([0.0]))[0][0]) if curved else -self.a
        self.tracks = {n: track(o, self.half, allowed, self.tip) for n, o in self.outlines.items()}
        wanted = [x for t in self.tracks.values() for x in t.places]
        self.powers: dict[str, Curve] = {}
        for name, o, nose, aft in (
            ("upper", f.upper, c.nose_upper_power, c.aft_upper_power),
            ("lower", f.lower, c.nose_lower_power, c.aft_lower_power),
        ):
            start = max(0.0, f.waterline.x0, o.x0)
            self.powers[name], found = power_track(
                f, start, nose, aft, POWER_SHARE * ap.DISTANCE_LIMIT * self.size, distances[name]
            )
            wanted += found
        self.radius = max(t.radius for t in self.tracks.values())
        #: Whether the nose is straight in every outline, so that X is as good a parameter as any.
        self.straight = self.radius == 0.0 or self.p == od.STRAIGHT_POWER
        #: The length of the nose's curve at its largest radius, where it is straight.
        self.slant = math.hypot(self.a, self.radius)
        self.crease = any(
            o.creased and self.tracks[n].radius > 0.0 for n, o in self.outlines.items()
        )
        self.places = self._first_places(wanted)

    def at(self, x: float) -> Place:
        """The place at X, by the nose's curve where that is steep."""
        if self.straight or x >= -self.half.diagonal * self.a:
            return Place(x)
        return Place(x, float(se.formula_jets(self.p, np.array([-x / self.a]))[0][0]))

    def steep(self, out: float) -> Place:
        return Place(-self.a * float(self.half.jets(np.array([out]))[0][0]), out)

    def _first_places(self, wanted: list[float]) -> list[Place]:
        found = [Place(0.0), Place(self.end)]
        if self.straight:
            found.append(Place(-self.a))
            far = 0.0
        else:
            ends = se.graded(self.half, ALONG)
            found += [self.steep(v) for v in ends]
            far = max([0.0, *wanted])
            found += [Place(-self.a * v) for v in ends[1:]]
            found += [Place(self.a * v) for v in ends[1:] if self.a * v < min(far, self.end)]
            far = max(p.x for p in found if p.x < self.end)
        found += [Place(float(x)) for x in np.linspace(far, self.end, AFT + 1)[1:-1]]
        found += [self.at(x) for x in wanted if self.tip < x < self.end]
        return self.ordered(found)

    def ordered(self, places: list[Place]) -> list[Place]:
        """The places from the tip aft, each once; the ends and the nose's top stay as they are."""

        def key(p: Place) -> tuple[bool, float]:
            return (True, p.x) if p.out is None else (False, p.out)

        kept: list[Place] = []
        for p in sorted(places, key=key):
            if kept and key(kept[-1])[0] == key(p)[0]:
                scale = 1.0 if p.out is not None else self.a
                if key(p)[1] - key(kept[-1])[1] <= SAME * scale:
                    if p.x in (0.0, self.end):
                        kept[-1] = p
                    continue
            elif kept and abs(p.x - kept[-1].x) <= SAME * self.a:
                continue
            kept.append(p)
        return kept

    def middle(self, p: Place, q: Place) -> Place:
        if p.out is not None and q.out is not None:
            return self.steep((p.out + q.out) / 2.0)
        return self.at((p.x + q.x) / 2.0)

    def nose_jets(self, p: Place, behind: bool) -> tuple[Jet, Jet]:
        """X, and the nose curve's distance from the axis over its radius, by the length along that
        curve drawn at its largest radius; from the nose's top aft, the length is X. `behind` tells
        the two apart at the top itself."""
        if p.x > 0.0 or (p.x == 0.0 and (behind or not self.straight)):
            return (p.x, 1.0, 0.0), (float(self.half.jets(np.array([0.0]))[0][0]), 0.0, 0.0)
        if self.straight:
            return (p.x, self.a / self.slant, 0.0), (1.0 + p.x / self.a, 1.0 / self.slant, 0.0)
        at = abs(p.x) / self.a if p.out is None else p.out
        g, g1, g2 = (float(v[0]) for v in self.half.jets(np.array([at])))
        if p.out is None:
            point = (p.x, g)
            t, k = _by_length(
                np.array([self.a, -self.radius * g1]), np.array([0.0, self.radius * g2])
            )
        else:
            point = (-self.a * g, p.out)
            t, k = _by_length(np.array([-self.a * g1, self.radius]), np.array([-self.a * g2, 0.0]))
        return (
            (point[0], float(t[0]), float(k[0])),
            (point[1], float(t[1]) / self.radius, float(k[1]) / self.radius),
        )

    def length(self, p: Place, q: Place) -> float:
        """The parameter's length of the piece from p to q."""
        if p.x >= 0.0:
            return q.x - p.x
        if self.straight:
            return (q.x - p.x) / self.a * self.slant
        if p.out is not None and q.out is not None:
            low, high, up, on = p.out, q.out, self.a, self.radius
        elif p.out is not None:  # from the steep part over the diagonal
            middle = Place(-self.half.diagonal * self.a, self.half.diagonal)
            flat = Place(middle.x)
            if q.x - flat.x <= SAME * self.a:
                return self.length(p, middle)
            return self.length(p, middle) + self.length(flat, q)
        else:
            low, high, up, on = -q.x / self.a, -p.x / self.a, self.radius, self.a
        v = low + (high - low) * (ap.NODES + 1.0) / 2.0
        speed = np.hypot(up * self.half.jets(v)[1], on)
        return float((speed * ap.NODE_WEIGHTS).sum() * (high - low) / 2.0)

    def knots(self, places: list[Place]) -> Vec:
        pairs = zip(places[:-1], places[1:], strict=True)
        return np.concatenate([[0.0], np.cumsum([self.length(p, q) for p, q in pairs])])

    def jets(self, places: list[Place]) -> dict[str, Vec]:
        """Each target by the parameter at a run's places: rows of value and two derivatives."""
        behind = places[0].x >= 0.0
        out: dict[str, list[Jet]] = {n: [] for n in ("x", "width", "upper", "lower", "pu", "pl")}
        for p in places:
            along, nose = self.nose_jets(p, behind)
            out["x"].append((along[0] + self.a, along[1], along[2]))
            for name, t in self.tracks.items():
                on_nose = p.x < t.start or (p.x == t.start == 0.0 and not behind)
                if not t.radius or not on_nose:
                    out[name].append(_through(t.follows(p.x), along))
                elif p.x < 0.0 or self.straight:
                    r = t.radius
                    out[name].append((r * nose[0], r * nose[1], r * nose[2]))
                else:
                    out[name].append(_through(_nose(self.outlines[name], self.half)(p.x), along))
            out["pu"].append(_through(self.powers["upper"](p.x), along))
            out["pl"].append(_through(self.powers["lower"](p.x), along))
        return {n: np.array(v).T for n, v in out.items()}


def _through(g: Jet, x: Jet) -> Jet:
    """A function of X by the parameter X is itself a function of."""
    return g[0], g[1] * x[1], g[2] * x[1] ** 2 + g[1] * x[2]


def _spread(a: Across, power: Vec) -> tuple[Vec, Vec, Vec]:
    """The unit section's poles and their first two derivatives by the parameter along the body, at
    each place, where the exponent's value and derivatives are the rows of `power`."""
    held: dict[float, Vec] = {}

    def poles(p: float) -> Vec:
        if p not in held:
            held[p] = section_poles(a, p)
        return held[p]

    rows = []
    for at, d, dd in power.T:
        p = min(max(float(at), a.low), a.high)
        here = poles(p)
        nothing = np.zeros_like(here)
        if d == 0.0 and dd == 0.0:
            rows.append((here, nothing, nothing))
            continue
        # the steps stay within the blend, past whose ends the curve may be of another kind
        h = min(POWER_STEP, (a.high - a.low) / len(FIVE))
        if a.high <= od.ELLIPSE_POWER:
            # toward 2 from below the caps lengthen ever faster
            h = min(h, max(LEAST_POWER_STEP, (od.ELLIPSE_POWER - p) / POWER_STEPS_TO_2))
        middle = min(max(p, a.low + 2.0 * h), a.high - 2.0 * h)
        five = np.array([poles(middle + k * h) for k in FIVE])
        by2 = np.tensordot(SECOND_BY_FIVE, five, axes=1) / h**2
        by = np.tensordot(FIRST_BY_FIVE, five, axes=1) / h + by2 * (p - middle)
        rows.append((here, by * d, by2 * d * d + by * dd))
    value, first, second = (np.array(part) for part in zip(*rows, strict=True))
    return value, first, second


def _product(f: Vec, g: tuple[Vec, Vec, Vec]) -> tuple[Vec, Vec, Vec]:
    """The derivatives of a function of the parameter times an array of them."""
    f0, f1, f2 = (r.reshape((-1,) + (1,) * (g[0].ndim - 1)) for r in f)
    return f0 * g[0], f1 * g[0] + f0 * g[1], f2 * g[0] + 2.0 * f1 * g[1] + f0 * g[2]


def _net(jets: dict[str, Vec], knots: Vec, half: str, a: Across) -> Vec:
    """The Bezier poles (x, y, z) of one quarter over a run of places, as pieces along by poles
    along by pieces across by poles across by 3."""
    unit = _spread(a, jets["pu" if half == "upper" else "pl"])
    flat = np.zeros_like(unit[0][..., 0])
    y = (unit[0][..., 0], unit[1][..., 0], unit[2][..., 0])
    z = (unit[0][..., 1], unit[1][..., 1], unit[2][..., 1])
    parts = (
        _product(jets["x"], (np.ones_like(flat), flat, flat)),
        _product(jets["width"], y),
        _product(jets[half], z),
    )
    net = np.stack([bezier(*part, knots) for part in parts], axis=-1)
    if half == "lower":
        net[..., 2] *= -1.0
    return net


def joined(pieces: Vec, knots: Vec) -> Vec:
    """Quintic Bezier pieces, the first axis, and their poles, the second, as one spline's poles with
    each inner knot three times. The pieces meet with the same curvature, so it is the same curve."""
    h = np.diff(knots)
    out = [pieces[0, 0], pieces[0, 1]]
    for i, b in enumerate(pieces):
        out += [b[2], b[3]]
        if i + 1 < len(pieces):
            out.append(b[3] + (b[4] - b[3]) * (h[i] + h[i + 1]) / h[i])
    return np.array([*out, pieces[-1, 4], pieces[-1, 5]])


# --- the checks --------------------------------------------------------------------------------


def bernstein(n: int, s: Vec) -> tuple[Vec, Vec, Vec]:
    """The Bernstein polynomials of degree n at `s`, a row for each, and their first two
    derivatives."""

    def basis(m: int) -> Vec:
        return np.array([math.comb(m, i) * s**i * (1.0 - s) ** (m - i) for i in range(m + 1)]).T

    def down(b: Vec, m: int) -> Vec:
        pad = np.zeros((len(s), 1))
        return np.asarray(m * (np.hstack([pad, b]) - np.hstack([b, pad])))

    return basis(n), down(basis(n - 1), n), down(down(basis(n - 2), n - 1), n)


def evaluate(net: Vec, weights: Vec, s: Vec) -> tuple[Vec, Vec, Vec]:
    """Points and two derivatives at `s` of rational Bezier curves whose poles are the first axis."""
    shape = (slice(None),) + (None,) * (net.ndim - 1)
    q, w = [], []
    for b in bernstein(len(weights) - 1, s):
        q.append(np.tensordot(b * weights, net, axes=1))
        w.append((b @ weights)[shape])
    p = q[0] / w[0]
    d = (q[1] - p * w[1]) / w[0]
    return p, d, (q[2] - 2.0 * d * w[1] - p * w[2]) / w[0]


def _bend(d: Vec, dd: Vec) -> Vec:
    """The size of the curvature, from a curve's first two derivatives."""
    cross = d[..., 0] * dd[..., 1] - d[..., 1] * dd[..., 0]
    return np.asarray(np.abs(cross) / np.maximum(np.hypot(d[..., 0], d[..., 1]), 1e-300) ** 3)


def _beside(
    y: Vec, z: Vec, p: float, wide: float, high: float, h: se.Half | None = None
) -> tuple[Vec, Vec]:
    """How far, to first order, points lie from the superellipse of exponent p, half-width `wide` and
    half-height `high`, and the superellipse's curvature beside them. `y` and `z` are the points'
    places over the half-width and half-height. With `h`, the curvature is that of the half with its
    cap."""
    y, z = np.maximum(y, 0.0), np.maximum(z, 0.0)
    out = (y**p + z**p) ** (1.0 / p)
    flat = y <= z
    s = np.maximum(np.where(flat, y, z) / out, 1e-12)
    across_, up = np.where(flat, wide, high), np.where(flat, high, wide)
    _g, g1, g2 = se.formula_jets(p, s) if h is None else h.jets(s)
    first, second = g1 * up / across_, g2 * up / across_**2
    # along the axis the graph is drawn over, the point is off by (out - 1) times its height plus
    # its run times the slope, and across the curve by that over the slope's secant
    height = np.where(flat, z, y) * up
    run = np.where(flat, y, z) * across_
    off = np.abs(out - 1.0) / out * np.abs(height - run * first) / np.hypot(1.0, first)
    return np.asarray(off), np.asarray(np.abs(second) / (1.0 + first**2) ** 1.5)


@dataclass(slots=True)
class _Found:
    """What the checks found: the worst, and which pieces along, and which across
    each half, miss."""

    distance: float = 0.0
    curvature: float = 0.0
    along: set[int] = field(default_factory=set)
    across: dict[str, set[int]] = field(default_factory=dict)


def _section_miss(
    poles: Vec, p: float, h: se.Half, wide: float, high: float, size: float
) -> tuple[Vec, Vec]:
    """How far a section's pieces, pieces by poles by (y, z), lie from the superellipse of exponent
    `p`, over the body's size, and how far their curvature is from its own with its caps, `h`: over
    the largest, or, where that has no limit, over the superellipse's beside them."""
    at, d, dd = evaluate(np.moveaxis(poles, 1, 0), np.ones(ap.DEGREE + 1), CHECKED_ACROSS)
    y, z = at[..., 0] / wide, at[..., 1] / high
    if p == od.STRAIGHT_POWER:
        off = np.abs(y + z - 1.0) * wide * high / math.hypot(wide, high)
        return off / size, np.zeros_like(off)
    off, _formula = _beside(y, z, p, wide, high)
    # the section is its own curve with caps, widened to meet the side axis at `wide`
    y = y * float(h.jets(np.array([0.0]))[0][0])
    _off, formula = _beside(y, z, p, wide, high, h)
    largest = formula if p < od.ELLIPSE_POWER else np.full_like(formula, float(formula.max()))
    beside = np.maximum(np.minimum(y, z), h.cap or h.diagonal) * max(wide, high)
    largest = np.maximum(largest, STRAIGHT_TURN_RAD / beside)
    return off / size, np.abs(_bend(d, dd) - formula) / largest


def _over(off: Vec, wrong: Vec) -> NDArray[np.bool_]:
    """Which pieces across are over a limit somewhere."""
    return np.asarray(
        (np.maximum(off / ap.DISTANCE_LIMIT, wrong / ap.CURVATURE_LIMIT) > 1.0).any(axis=0)
    )


def _check_sections(
    net: Vec, a: Across, body: _Body, half: str, first: int, outline: list[float], found: _Found
) -> None:
    """The quarter's sections, at and between its pieces' ends, against the superellipses of the
    formula's exponents with the half-width and half-height the sections have, and against their
    caps' own curvature. How far those half-widths are from the formula's is the outlines' to say:
    their distance on each piece, `outline`, is added to the sections' own. Compared at one X with
    the formula's, a section where the surface is steep, as at the tip, would seem much farther off
    than its surface is."""
    up = np.array([1.0, 1.0 if half == "upper" else -1.0])
    for i, piece in enumerate(net):
        found.distance = max(found.distance, outline[i])
        if a.exact:
            continue  # an ellipse, whose half-widths are the outlines'
        rows = np.tensordot(bernstein(ap.DEGREE, CHECKED_ALONG)[0], piece, axes=1)
        for row in rows:
            _wide, _upper, _lower, pu, pl = body.f.section(float(row[0, 0, 0]))
            p = pu if half == "upper" else pl
            h = a.half(p)
            top = float(h.jets(np.array([0.0]))[0][0])
            wide, high = row[0, 0, 1], abs(row[-1, -1, 2]) / top
            if min(wide, high) <= ap.DISTANCE_LIMIT * body.size:
                continue  # too small or thin for the limits to say anything of its shape
            off, wrong = _section_miss(row[..., 1:] * up, p, h, wide, high, body.size)
            found.distance = max(found.distance, float(off.max()) + outline[i])
            found.curvature = max(found.curvature, float(wrong.max()))
            missed = _over(off + outline[i], wrong)
            if not missed.any():
                continue
            # where the exact section of this exponent misses too, or takes half of the curvature
            # limit, its own pieces are too long
            exact = section_poles(a, p) * np.array([wide, high])
            off, wrong = _section_miss(exact, p, h, wide, high, body.size)
            at_fault = missed & _over(off + outline[i], wrong / ACROSS_SHARE)
            if at_fault.any():
                found.across.setdefault(half, set()).update(
                    int(j) for j in np.flatnonzero(at_fault)
                )
            if (missed & ~at_fault).any():
                found.along.add(first + i)


def _largest(o: cb.Outline, h: se.Half) -> float:
    """The largest curvature of an outline's nose, or, where that has no limit, the largest outside
    its caps."""
    s = np.geomspace(h.cap or SAME, h.diagonal, ap.MOVED_AT)
    g = se.formula_jets(o.p, s)[0]
    return float(max(_beside(y, z, o.p, o.a, o.b)[1].max() for y, z in ((s, g), (g, s))))


def _check_outline(
    knots: Vec, jets: dict[str, Vec], name: str, body: _Body, first: int, found: _Found
) -> list[float]:
    """An outline, at and between its pieces' ends, against the formula's: its distance, and, outside
    its caps and windows, its curvature. Returns each piece's distance over the body's size."""
    moved = []
    o, t = body.outlines[name], body.tracks[name]
    curve = np.stack([jets["x"], jets[name]], axis=-1)
    bent = t.radius > 0.0 and o.p != od.STRAIGHT_POWER
    largest = _largest(o, body.half) if bent else 0.0
    cap = body.half.cap
    slope = (o.r_aft - o.r0) / (o.x_aft - o.x0)
    for i, piece in enumerate(bezier(curve[0], curve[1], curve[2], knots)):
        at, d, dd = evaluate(piece, np.ones(ap.DEGREE + 1), CHECKED_OUTLINE)
        x, r = at[:, 0] - body.a, at[:, 1]
        if not t.radius:
            on_line = np.ones(len(x), dtype=bool)
        elif o.creased:  # the piece's own side of the crease, even at the crease itself
            on_line = np.full(len(x), x.mean() > o.x0)
        else:
            on_line = x >= o.x0
        off = np.abs(r - np.array([o.radius(float(v)) for v in x])) / math.hypot(1.0, slope)
        formula = np.zeros(len(x))
        if bent:
            beside, k = _beside(np.abs(x) / o.a, r / o.b, o.p, o.a, o.b)
            off, formula = np.where(on_line, off, beside), np.where(on_line, 0.0, k)
        elif t.radius:
            nose = np.abs(r - o.b * (1.0 + x / o.a)) * o.a / math.hypot(o.a, o.b)
            off = np.where(on_line, off, nose)
        away = float(off.max()) / body.size
        moved.append(away)
        found.distance = max(found.distance, away)
        if away > OUTLINE_LIMIT:
            found.along.add(first + i)
        free = np.ones(len(x), dtype=bool)
        for low, high in t.rounded:
            free &= (x < low - SAME * o.a) | (x > high + SAME * o.a)
        if cap:
            free &= (x > -o.a * body.half.diagonal) | (r > cap * o.b * (1.0 + SAME))
        if bent and free.any():
            miss = float((np.abs(_bend(d, dd) - formula))[free].max()) / largest
            found.curvature = max(found.curvature, miss)
            if miss > ap.CURVATURE_LIMIT:
                found.along.add(first + i)
    return moved


# --- the fit -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Quarter:
    """One quarter of the body, or the part of it before or behind a crease, as a B-spline surface:
    its poles along the body, across it, and (x, y, z), in m; its weights across; and its knots, the
    inner ones three times along, and across where the degree is five."""

    poles: Vec
    weights: Vec
    along: Vec
    across: Vec
    degree_across: int


@dataclass(frozen=True, slots=True)
class Fitted:
    """The whole fit: the upper and the lower quarters on the side of +y, each in one surface or, at
    a crease, two; and what the checks found, over the body's size and the largest curvature."""

    quarters: tuple[Quarter, ...]
    distance: float
    curvature: float
    #: Under each outline's name, the stretches along the body, in m from the tip, whose curvature
    #: is not the formula's: its caps' at the nose's top, and its window's.
    rounded: dict[str, list[tuple[float, float]]]


def _runs(places: list[Place], crease: bool) -> list[tuple[int, list[Place]]]:
    """The places as one run, or two that meet at the nose's top where an outline is creased."""
    if not crease:
        return [(0, places)]
    i = next(i for i, p in enumerate(places) if p.x == 0.0)
    return [(0, places[: i + 1]), (i, places[i:])]


def _surface(net: Vec, knots: Vec, a: Across) -> Quarter:
    along = joined(net, knots)
    if a.exact:
        return Quarter(along[:, 0], CONIC_WEIGHTS, knots, a.knots, len(CONIC) - 1)
    poles = np.moveaxis(joined(np.moveaxis(along, (1, 2), (0, 1)), a.knots), 0, 1)
    return Quarter(poles, np.ones(poles.shape[1]), knots, a.knots, ap.DEGREE)


@functools.lru_cache(maxsize=8)
def fit(c: od.Cobra) -> Fitted:
    """The Cobra's surface on the side of +y, as B-spline surfaces within section 3.5's limits.
    Raises ExponentRefused for a blend of exponents that is still open, and NotFitted where the
    limits are not met."""
    spans = {
        "upper": sorted((c.nose_upper_power, c.aft_upper_power)),
        "lower": sorted((c.nose_lower_power, c.aft_lower_power)),
    }
    f = cb.formula(c)
    radii = {
        "upper": (c.nose_upper_radius_m, c.aft_upper_radius_m),
        "lower": (c.nose_lower_radius_m, c.aft_lower_radius_m),
    }
    distances = {
        n: cap_distance(f, se.CAP_SHARE, c.nose_y_radius_m, c.aft_y_radius_m, *r)
        for n, r in radii.items()
    }
    acrosses = {n: across(low, high, (), distances[n]) for n, (low, high) in spans.items()}
    body = _Body(f, distances)
    places = body.places
    for _ in range(ROUNDS):
        found = _Found()
        nets = []
        for first, run in _runs(places, body.crease):
            knots, jets = body.knots(run), body.jets(run)
            moved = {n: _check_outline(knots, jets, n, body, first, found) for n in body.outlines}
            for half, a in acrosses.items():
                net = _net(jets, knots, half, a)
                outline = [max(w, h) for w, h in zip(moved["width"], moved[half], strict=True)]
                _check_sections(net, a, body, half, first, outline, found)
                nets.append((net, knots, half))
        if not found.along and not found.across:
            break
        for n, missed in found.across.items():
            acrosses[n] = halved(acrosses[n], missed)
        new = [body.middle(places[i], places[i + 1]) for i in found.along]
        places = body.ordered([*places, *new])
    else:
        raise ap.NotFitted(
            f"the Cobra's surface does not meet the limits of oml.md section 3.5: its distance is "
            f"{found.distance:.2g} of its size, and its curvature is off by {found.curvature:.2g}"
        )
    return Fitted(
        tuple(_surface(net, knots, acrosses[half]) for net, knots, half in nets),
        found.distance,
        found.curvature,
        {
            n: [(low + body.a, high + body.a) for low, high in t.rounded]
            for n, t in body.tracks.items()
        },
    )


def approximations(c: od.Cobra) -> list[dict[str, object]]:
    """What the equivalence report says of a Cobra's fitted surface: how far it may be from the
    formula, in distance and in its sections' and outlines' curvature, the second over the largest
    or, where that is infinite, over the formula's beside it; its poles; each section half's caps at
    the nose and at the aft end, over the half-width or half-height they lie along; and the
    stretches along the body over which an outline's curvature is not the formula's."""
    got, f = fit(c), cb.formula(c)
    caps = {}
    for name, nose, aft, radii in (
        (
            "upper",
            c.nose_upper_power,
            c.aft_upper_power,
            (c.nose_upper_radius_m, c.aft_upper_radius_m),
        ),
        (
            "lower",
            c.nose_lower_power,
            c.aft_lower_power,
            (c.nose_lower_radius_m, c.aft_lower_radius_m),
        ),
    ):
        distance = cap_distance(f, se.CAP_SHARE, c.nose_y_radius_m, c.aft_y_radius_m, *radii)
        caps[name] = [se.half(p, distance).cap for p in (nose, aft)]
    return [
        {
            "surface": "whole",
            "poles": sum(q.poles.shape[0] * q.poles.shape[1] for q in got.quarters),
            "distance_mm": got.distance * f.size_m() * MM_PER_M,
            "curvature": got.curvature,
            "caps": caps,
            "rounded_mm": {
                n: [[low * MM_PER_M, high * MM_PER_M] for low, high in found]
                for n, found in got.rounded.items()
                if found
            },
        }
    ]
