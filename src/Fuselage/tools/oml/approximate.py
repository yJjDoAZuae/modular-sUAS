"""Curves whose formula no rational curve reproduces, fitted by splines (oml.md section 3.5).

A formula is given with its first two derivatives, so the fit's curvature is checked against the
formula's own. The fit is a quintic B-spline, continuous in curvature everywhere. Its knots are
placed by the fit: from a few, every stretch between two knots that misses a check is halved until
none does, which keeps the poles few. The checks are the design's: how far the fit is from the
formula, how far its curvature is, and that its curvature rises and falls as many times as the
formula's and changes sign as many times.

Where the formula's curvature steps, the fit is drawn to a target whose curvature goes from one side
of the step to the other over a window, so it does not ring beside the step.

Everything here is over the curve's own size, with no units.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
from numpy.polynomial import Chebyshev, Polynomial
from numpy.typing import NDArray

Vec = NDArray[np.float64]
#: A curve's points (x, z) at a run of parameters, and their first and second derivatives.
Jets = tuple[Vec, Vec, Vec]
Formula = Callable[[Vec], Jets]

DEGREE = 5
#: How many times a knot is taken for the spline to be continuous in curvature there and no more.
CURVATURE_KNOT = DEGREE - 2
#: A stretch between knots is at most this many times as long as the one beside it. A curve fitted
#: across a larger change of length rings beside it.
GRADING = 4.0
#: The limits decided in OQ-DES-OML58. The fit's distance from the formula, over the body's size, and
#: its curvature's, over the largest curvature.
DISTANCE_LIMIT = 2e-5
CURVATURE_LIMIT = 0.01
#: A rise or a fall of the curvature smaller than this, over the largest, is not counted.
COUNTED = 1e-4
#: A formula's rise close to `COUNTED` is counted or not by rounding, so the fit's count is held
#: between the formula's with that limit this many times larger and smaller.
COUNT_BAND = 2.0
#: How close the fit's curvature is brought to its target's, over `COUNTED`, where a count is wrong.
COUNT_CLOSENESS = 0.3

#: The longest stretch the fit starts from, over the parameter, and the most poles it may take.
FIRST_SPAN = 0.25
MAX_POLES = 200
#: The points each stretch between knots is fitted to, and the fewest it is checked at; over the
#: whole curve the checks are at no fewer than `CHECKS`, evenly spaced.
FITTED_PER_SPAN = 17
CHECKED_PER_SPAN = 41
CHECKS = 4001


#: A step from 0 to 1 over z from -1 to 1 whose first three derivatives are 0 at both ends.
EVEN_STEP = Polynomial([1 / 2, 35 / 32, 0.0, -35 / 32, 0.0, 21 / 32, 0.0, -5 / 32])
#: A step's window stays within this part of the way from it to the nearer end of the curve, and is
#: no narrower than this part of that.
WIDEST = 0.5
NARROWEST = 1e-3
#: The places either side of a step its window's middle is looked for at.
PLACES = 24
#: The points and weights an integral over a window is taken at, over z from -1 to 1.
NODES, NODE_WEIGHTS = np.polynomial.legendre.leggauss(24)
#: What fades a movement out, over z from 0 to 1: from a value of 1, a slope of 1 and a second
#: derivative of 1 at the start, with the other two 0 there, to nothing at the end.
FADING = (
    Polynomial([1.0, 0.0, 0.0, -10.0, 15.0, -6.0]),
    Polynomial([0.0, 1.0, 0.0, -6.0, 8.0, -3.0]),
    Polynomial([0.0, 0.0, 0.5, -1.5, 1.5, -0.5]),
)
#: How long a change of pace fades over, at most, over how fast the pace differs: short enough that
#: the parameter never runs backward.
PACED_OVER = 4.0
#: The degree of the polynomial that holds what a window adds to the curve's second derivative.
WINDOW_DEGREE = 20
#: The halvings that place a window and that find how wide it may be.
HALVINGS = 40
WINDOW_HALVINGS = 10
#: The points a smoothed curve's distance from its formula is found at, in its window and either side.
MOVED_AT = 401


class NotFitted(ValueError):
    """No fit within the limits."""


@dataclass(frozen=True, slots=True)
class Step:
    """Where a formula's curvature steps, and the window the target changes over, in the
    parameter."""

    at: float
    start: float
    end: float


@dataclass(frozen=True, slots=True)
class Fit:
    """A fitted curve as quintic Bezier spans, with what its checks found, all over the size the
    formula is in."""

    spans: list[Vec]
    poles: int
    distance: float
    #: The largest difference of curvature outside the step's window, over the largest curvature.
    curvature: float
    #: The step in the formula's curvature, over the largest, and how far along the curve the fit
    #: differs from the formula by more than a quarter of it. None where there is no step.
    step: tuple[float, float] | None


def curvature(first: Vec, second: Vec) -> Vec:
    """The curvature, positive where the curve turns to its left."""
    cross = first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0]
    return np.asarray(cross / np.hypot(*first.T) ** 3)


def bezier(span: Vec, u: Vec) -> Jets:
    """A Bezier span's points at `u` and their first and second derivatives."""
    out = []
    for order in range(3):
        if len(span) > order:
            rows = span
            for _ in range(order):
                rows = (len(rows) - 1) * np.diff(rows, axis=0)
            rows = rows[:, None, :]
            t = u[:, None]
            while len(rows) > 1:
                rows = (1.0 - t) * rows[:-1] + t * rows[1:]
            out.append(np.broadcast_to(rows[0], (len(u), 2)).copy())
        else:
            out.append(np.zeros((len(u), 2)))
    return out[0], out[1], out[2]


def turns(k: Vec, smallest: float) -> tuple[list[int], list[int]]:
    """Where `k` turns from rising to falling or back, and where it changes sign, with any rise or
    fall no larger than `smallest` ignored."""
    turning: list[int] = []
    crossing: list[int] = []
    rising: bool | None = None
    high = low = 0
    sign = 0.0
    for i, v in enumerate(k):
        if v > k[high]:
            high = i
        if v < k[low]:
            low = i
        if rising is not False and k[high] - v > smallest:
            if rising:
                turning.append(high)
            rising, low = False, i
        elif rising is not True and v - k[low] > smallest:
            if rising is False:
                turning.append(low)
            rising, high = True, i
        if abs(v) > smallest:
            if sign * v < 0.0:
                crossing.append(i)
            sign = math.copysign(1.0, v)
    return turning, crossing


def _basis(knots: Vec, degree: int, u: Vec) -> tuple[Vec, NDArray[np.int64]]:
    """The B-spline functions that are not 0 at each `u`, a row for each, and the first's index."""
    last = len(knots) - degree - 2
    i = np.clip(np.searchsorted(knots, u, side="right") - 1, degree, last)
    rows = np.ones((len(u), 1))
    for k in range(1, degree + 1):
        wider = np.zeros((len(u), k + 1))
        for j in range(k):
            a, b = knots[i - k + 1 + j], knots[i + 1 + j]
            share = rows[:, j] / (b - a)
            wider[:, j] += share * (b - u)
            wider[:, j + 1] += share * (u - a)
        rows = wider
    return rows, i - degree


def _at(knots: Vec, poles: Vec, u: Vec) -> Jets:
    out = []
    degree = len(knots) - len(poles) - 1
    for _ in range(3):
        rows, first = _basis(knots, degree, u)
        out.append((rows[:, :, None] * poles[first[:, None] + np.arange(degree + 1)]).sum(axis=1))
        poles = (
            degree
            * np.diff(poles, axis=0)
            / (knots[degree + 1 : -1] - knots[1 : -degree - 1])[:, None]
        )
        knots, degree = knots[1:-1], degree - 1
    return out[0], out[1], out[2]


def joined(ahead: Formula, behind: Formula, at: float) -> Formula:
    """One formula ahead of `at` and another from there on."""

    def jets(u: Vec) -> Jets:
        fore = (u < at)[:, None]
        p, d, dd = (np.where(fore, a, b) for a, b in zip(ahead(u), behind(u), strict=True))
        return p, d, dd

    return jets


def _paced(ahead: Formula, behind: Formula, at: float) -> Formula:
    """`behind` run through at the pace of `ahead` where the two meet, at `at`, and at its own again
    by its end or sooner. The curve is the same one: only its parameter is another."""
    one = np.array([at])
    ours, theirs = ahead(one), behind(one)
    along = theirs[1][0] / float(theirs[1][0] @ theirs[1][0])
    rate = float(ours[1][0] @ along)
    rate2 = float((ours[2][0] - theirs[2][0] * rate**2) @ along)
    length = min(1.0 - at, PACED_OVER / max(abs(rate2), 1e-300))
    change = FADING[1] * ((rate - 1.0) * length) + FADING[2] * (rate2 * length**2)

    def jets(u: Vec) -> Jets:
        z = np.minimum((u - at) / length, 1.0)
        v = u + change(z)
        v1 = (1.0 + change.deriv()(z) / length)[:, None]
        v2 = (change.deriv(2)(z) / length**2)[:, None]
        point, first, second = behind(v)
        return point, first * v1, second * v1**2 + first * v2

    return jets


def _transition(
    ahead: Formula, behind: Formula, at: float, half: float, room: float
) -> tuple[Formula, Step]:
    """A curve that is `ahead`, then over a window of `2 half` goes evenly to the curvature of
    `behind`, and then is `behind`, but for a small movement shared by the two sides that fades to
    nothing at the curve's ends. The window reaches no farther than `room` from `at`.

    The two meet at `at`, perhaps at a corner. Their difference's second derivative is taken in by
    the even step, so the curvature goes from one to the other without turning back. Where the
    window lies sets how much the curve turns in it, and it is placed so the direction is `behind`'s
    at its end, or as near that as it can be: a corner moves the window along the curve."""

    def apart(u: Vec) -> Jets:
        a, b, c = (y - x for x, y in zip(ahead(u), behind(u), strict=True))
        return a, b, c

    along = ahead(np.array([at]))[1][0]
    across = np.array([-along[1], along[0]])

    def left(middle: Vec) -> Vec:
        """How far the direction at the end of each window is from `behind`'s."""
        u = middle[:, None] + half * NODES
        seconds = (apart(u.ravel())[2] @ across).reshape(u.shape)
        gained = half * (seconds * EVEN_STEP(NODES) * NODE_WEIGHTS).sum(axis=1)
        return np.asarray(gained - apart(middle + half)[1] @ across)

    reach = room - half
    ways = np.geomspace(NARROWEST * reach, reach, PLACES)
    middles = at + np.concatenate([-ways[::-1], [0.0], ways])
    miss = left(middles)
    changes = np.flatnonzero(miss[:-1] * miss[1:] <= 0.0)
    if len(changes):
        k = int(changes[np.argmin(np.abs(middles[changes] - at))])
        low, high = float(middles[k]), float(middles[k + 1])
        for _ in range(HALVINGS):
            middle = (low + high) / 2.0
            same = float(left(np.array([middle]))[0]) * float(miss[k]) > 0.0
            low, high = (middle, high) if same else (low, middle)
        middle = (low + high) / 2.0
    else:
        middle = float(middles[np.argmin(np.abs(miss))])

    a, b = middle - half, middle + half
    seconds = [
        Chebyshev.interpolate(
            lambda u, k=k: apart(u)[2][:, k] * EVEN_STEP((u - middle) / half),
            WINDOW_DEGREE,
            domain=[a, b],
        )
        for k in range(2)
    ]
    rates = [c.integ(lbnd=a) for c in seconds]
    moves = [c.integ(lbnd=a) for c in rates]
    # what is left at the window's end. Each side takes half of the movement, fading over the rest
    # of it with no curvature to begin with
    end = apart(np.array([b]))
    off = np.array([c(b) for c in moves]) - end[0][0]
    off_rate = np.array([c(b) for c in rates]) - end[1][0]
    length = 1.0 - b

    def jets(u: Vec) -> Jets:
        before, inside = (u < a)[:, None], (u <= b)[:, None]
        held = np.clip(u, a, b)
        rest, toward = np.maximum(u - b, 0.0) / length, 1.0 - np.minimum(u, a) / a
        out = []
        for k, (fore, aft, curve) in enumerate(
            zip(ahead(u), behind(u), (moves, rates, seconds), strict=True)
        ):
            value, slope = FADING[0].deriv(k), FADING[1].deriv(k)
            within = np.column_stack([c(held) for c in curve]) - (off / 2.0 if k == 0 else 0.0)
            faded = np.outer(value(toward), off / 2.0) / (-a) ** k
            fading = np.outer(value(rest), off / 2.0) + np.outer(slope(rest), off_rate) * length
            moved = np.where(inside, fore + within, aft + fading / length**k)
            out.append(np.where(before, fore - faded, moved))
        return out[0], out[1], out[2]

    return jets, Step(at, min(a, at), max(b, at))


def smoothed(
    ahead: Formula, behind: Formula, at: float, distance: float
) -> tuple[Formula, Formula, Step]:
    """Two curves with one parameter. The first is the formula, `ahead` as far as `at` and `behind`
    from there on. The second is the target for a fit: the same curve, with the step
    in its curvature at `at`, and any corner, taken over the widest window that moves it no farther
    than `distance`."""
    room = WIDEST * min(at, 1.0 - at)
    paced = _paced(ahead, behind, at)
    formula = joined(ahead, paced, at)

    def attempt(half: float) -> tuple[Formula, Step] | None:
        target, step = _transition(ahead, paced, at, half, room)
        runs = zip((0.0, step.start, step.end), (step.start, step.end, 1.0), strict=True)
        u = np.concatenate([np.linspace(start, end, MOVED_AT) for start, end in runs])
        moved = _away(formula(u), target(u)[0])
        return (target, step) if float(moved.max()) <= distance else None

    low, high = room * NARROWEST, room / 2.0
    best = attempt(high)
    if best is not None:
        return formula, *best
    best = attempt(low)
    if best is None:
        raise NotFitted(
            "its formula has a corner that no continuous curvature rounds within the distance "
            "allowed without a rise or a fall of its own"
        )
    for _ in range(WINDOW_HALVINGS):
        half = math.sqrt(low * high)
        found = attempt(half)
        if found is None:
            high = half
        else:
            low, best = half, found
    return formula, *best


def _away(formula: Jets, points: Vec) -> Vec:
    """How far the points are from the formula's at the same parameters, across its direction."""
    along = formula[1]
    across = np.column_stack([-along[:, 1], along[:, 0]]) / np.hypot(*along.T)[:, None]
    return np.asarray(np.abs(((points - formula[0]) * across).sum(axis=1)))


def _graded(breaks: list[float]) -> list[float]:
    """The breaks, with every stretch halved that is longer than `FIRST_SPAN` or too long beside its
    neighbor."""
    while True:
        lengths = np.diff(breaks)
        beside = np.minimum(np.append(lengths[1:], np.inf), np.insert(lengths[:-1], 0, np.inf))
        long = (lengths > GRADING * beside) | (lengths > FIRST_SPAN)
        if not long.any():
            return breaks
        middles = [
            (a + b) / 2.0 for a, b, too in zip(breaks[:-1], breaks[1:], long, strict=True) if too
        ]
        breaks = sorted([*breaks, *middles])


def _least_squares(target: Formula, knots: Vec, u: Vec) -> Vec:
    """The poles of the spline closest to the target at `u`, holding the target's point, direction
    and curvature at its start, and its point at its end."""
    p, n = DEGREE, len(knots) - DEGREE - 1
    point, first, second = (j[0] for j in target(knots[:1]))
    poles = np.zeros((n, 2))
    poles[0] = point
    poles[1] = point + first * (knots[p + 1] - knots[1]) / p
    onward = first + second * (knots[p + 1] - knots[2]) / (p - 1)
    poles[2] = poles[1] + onward * (knots[p + 2] - knots[2]) / p
    poles[-1] = target(knots[-1:])[0][0]
    rows, start = _basis(knots, p, u)
    matrix = np.zeros((len(u), n))
    matrix[np.arange(len(u))[:, None], start[:, None] + np.arange(p + 1)] = rows
    free = slice(3, n - 1)
    left = target(u)[0] - matrix @ poles
    poles[free] = np.linalg.lstsq(matrix[:, free], left, rcond=None)[0]
    return poles


def _spans(knots: Vec, poles: Vec) -> list[Vec]:
    """The spline's polynomial pieces as Bezier poles. A piece's pole j is the spline's blossom at
    its start, taken degree - j times, and its end, taken j times."""
    p = DEGREE
    out = []
    for i in range(p, len(knots) - p - 1):
        a, b = knots[i], knots[i + 1]
        if a == b:
            continue
        piece = []
        for j in range(p + 1):
            d = poles[i - p : i + 1]
            for r, t in enumerate([a] * (p - j) + [b] * j, start=1):
                low = knots[i - p + r : i + 1]
                high = knots[i + 1 : i + 1 + p - r + 1]
                w = ((t - low) / (high - low))[:, None]
                d = (1.0 - w) * d[:-1] + w * d[1:]
            piece.append(d[0])
        out.append(np.array(piece))
    for before, after in zip(out[:-1], out[1:], strict=True):
        after[0] = before[-1]
    return out


def _shape_kept(formula: Vec, fitted: Vec, smallest: float, inside: NDArray[np.bool_]) -> bool:
    """Whether the fit's curvature has the formula's extrema and changes of sign, no more and no
    fewer. Inside a step's window it may have fewer, since smoothing the step may remove one the
    step makes, but none the formula lacks."""
    few = turns(formula, COUNT_BAND * smallest)
    many = turns(formula, smallest / COUNT_BAND)
    for least, most, ours in zip(few, many, turns(fitted, smallest), strict=True):
        if not sum(not inside[i] for i in least) <= len(ours) <= len(most):
            return False
        if sum(inside[i] for i in ours) > sum(inside[i] for i in most):
            return False
    return True


def fit(
    formula: Formula,
    largest: float,
    distance: float = DISTANCE_LIMIT,
    joints: Mapping[float, int] | None = None,
    step: Step | None = None,
    target: Formula | None = None,
) -> Fit:
    """The quintic spline that meets the checks against `formula`, whose parameter runs from 0 to 1.

    `largest` is the largest curvature of the section the curve is part of, and `distance` the
    distance allowed. `joints` are parameters the spline has a knot at, each with how many times:
    three leave it continuous in curvature there and no more. `step` is where the formula's
    curvature steps, and `target` what is fitted there in its place."""
    target = target or formula
    places = dict(joints or {})
    if step is not None:
        places |= {p: places.get(p, 1) for p in (step.start, step.at, step.end)}
    inner = {p for p in places if 0.0 < p < 1.0}
    breaks = _graded([0.0, *sorted(inner), 1.0])
    smallest = COUNTED * largest

    def sampled(per_span: int, over_all: int) -> Vec:
        parts = [
            np.linspace(a, b, max(per_span, math.ceil(over_all * (b - a)) + 1))
            for a, b in zip(breaks[:-1], breaks[1:], strict=True)
        ]
        return np.unique(np.concatenate(parts))

    def between(u: Vec) -> NDArray[np.bool_]:
        if step is None:
            return np.zeros(len(u), dtype=bool)
        return np.asarray((u >= step.start) & (u <= step.end))

    u = sampled(CHECKED_PER_SPAN, CHECKS)
    if not _shape_kept(curvature(*formula(u)[1:]), curvature(*target(u)[1:]), smallest, between(u)):
        raise NotFitted(
            "its curvature cannot be made continuous within the distance allowed without a rise or "
            "a fall its formula does not have"
        )
    while True:
        inside_knots = [k for p in breaks[1:-1] for k in [p] * places.get(p, 1)]
        knots = np.array([0.0] * (DEGREE + 1) + inside_knots + [1.0] * (DEGREE + 1))
        count = len(knots) - DEGREE - 1
        if count > MAX_POLES:
            raise NotFitted(f"no curve of {MAX_POLES} poles meets the limits of oml.md section 3.5")
        poles = _least_squares(target, knots, sampled(FITTED_PER_SPAN, 0))

        u = sampled(CHECKED_PER_SPAN, CHECKS)
        points, first, second = formula(u)
        ours, ours_first, ours_second = _at(knots, poles, u)
        away = _away((points, first, second), ours)
        inside = between(u)
        k, k_ours = curvature(first, second), curvature(ours_first, ours_second)
        k_target = curvature(*target(u)[1:])
        off, off_target = np.abs(k_ours - k) / largest, np.abs(k_ours - k_target) / largest
        missed = (away > distance) | (off_target > CURVATURE_LIMIT)
        missed |= ~inside & (off > CURVATURE_LIMIT)
        if not _shape_kept(k, k_ours, smallest, inside):
            closeness = COUNT_CLOSENESS * COUNTED
            # every stretch, where the count is wrong though the curvature is this close
            missed |= off_target > min(closeness, float(off_target.max()) / 2.0)
        if not missed.any():
            break
        last = len(breaks) - 2
        halved = np.unique(np.clip(np.searchsorted(breaks, u[missed], side="right") - 1, 0, last))
        breaks = _graded(sorted([*breaks, *((breaks[i] + breaks[i + 1]) / 2.0 for i in halved)]))

    found = None
    if step is not None:
        size = abs(float(np.diff(_either_side(formula, step.at))[0]))
        lengths = np.hypot(*np.diff(points, axis=0).T)
        beyond = np.abs(k_ours - k)[1:] > size / 4.0
        found = size / largest, float(lengths[beyond & inside[1:]].sum())
    return Fit(_spans(knots, poles), count, float(away.max()), float(off[~inside].max()), found)


def _either_side(formula: Formula, at: float) -> Vec:
    """The formula's curvature just before and just after `at`."""
    beside = at * np.array([1.0 - BESIDE, 1.0 + BESIDE])
    return curvature(*formula(beside)[1:])


#: How far either side of a step its curvature is read, over the parameter.
BESIDE = 1e-9
