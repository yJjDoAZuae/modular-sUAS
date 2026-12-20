"""The parameter a section made of polynomial curves keeps in the loft (oml.md section 3.3, item 13).

An airfoil comes as Bezier spans, each with a parameter of its own. The loft wants one parameter
around each of the section's four quarters, running from 0 to 1, whose speed does not jump wherever
the outline is smooth, since a jump would leave an edge along the body. Here the spans that join
smoothly are made one curve, its knots placed so that the speed goes on from span to span. Where two
quarters meet smoothly but run there at different speeds, each is given a pace: its parameter t is
made k u / (1 + (k - 1) u), which multiplies its speed by k at its start and divides it by k at its
end, and keeps its shape exactly. The paces are the smallest that make every such pair agree.

Nothing here knows of sections or stations. Everything is SI.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Vec = NDArray[np.float64]

#: How far two directions may be from one, as the sine of the angle between them, before the point
#: they meet at is sharp: the two sides' ends there then part by less than 1e-10 m.
SHARP_SINE = 1e-9
#: A pace this close to 1 is 1: rounding, in two quarters that are each other's image.
SAME_PACE = 1e-12
#: Nodes of the quadrature of a span's length, ample for a span of an airfoil.
NODES, NODE_WEIGHTS = np.polynomial.legendre.leggauss(48)
#: Halvings that find the place at a given length along a span.
HALVINGS = 60


@dataclass(frozen=True, slots=True)
class Curve:
    """One smooth curve of one quarter, covering it from `start` to `end`, of 0 to 1. Its own
    parameter runs from 0 to 1, with Bezier spans between `knots`: poles (spans x n + 1 x 2) and,
    where it has a pace, weights (spans x n + 1)."""

    quarter: int
    start: float
    end: float
    knots: Vec
    poles: Vec
    weights: Vec | None


def direction(span: Vec, end: int) -> Vec:
    """The unit direction a span runs in at its start (0) or its end (1): toward the next pole that
    differs, where the one beside the end does not."""
    poles = span if end == 0 else span[::-1]
    d = next(p - poles[0] for p in poles[1:] if np.any(p != poles[0]))
    return np.asarray((d if end == 0 else -d) / np.linalg.norm(d))


def smooth(a: Vec, b: Vec) -> bool:
    """Whether two directions are one, to rounding."""
    return float(a @ b) > 0.0 and abs(float(a[0] * b[1] - a[1] * b[0])) <= SHARP_SINE


def split(span: Vec, f: float) -> tuple[Vec, Vec]:
    """A span cut in two at a fraction of its parameter, by de Casteljau's construction."""
    rows, first, second = span, [span[0]], [span[-1]]
    while len(rows) > 1:
        rows = (1.0 - f) * rows[:-1] + f * rows[1:]
        first.append(rows[0])
        second.append(rows[-1])
    return np.array(first), np.array(second[::-1])


def raised(span: Vec, degree: int) -> Vec:
    """The same span written at a higher degree."""
    while len(span) <= degree:
        n = len(span)
        share = (np.arange(1, n) / n)[:, None]
        span = np.vstack([span[:1], share * span[:-1] + (1.0 - share) * span[1:], span[-1:]])
    return span


def length(span: Vec) -> float:
    rates = (len(span) - 1) * np.diff(span, axis=0)[:, None, :]
    t = (NODES[:, None] + 1.0) / 2.0
    while len(rates) > 1:  # de Casteljau's construction at every node at once
        rates = (1.0 - t) * rates[:-1] + t * rates[1:]
    speed = np.hypot(rates[0, :, 0], rates[0, :, 1])
    return float(np.broadcast_to(speed, NODES.shape) @ NODE_WEIGHTS / 2.0)


def cut_at_length(spans: Sequence[Vec], fraction: float) -> tuple[list[Vec], list[Vec]]:
    """A run of spans cut in two where a fraction of its length is reached."""
    lengths = [length(s) for s in spans]
    left = fraction * sum(lengths)
    k = 0
    while k < len(spans) - 1 and left >= lengths[k]:
        left -= lengths[k]
        k += 1
    lo, hi = 0.0, 1.0
    for _ in range(HALVINGS):
        mid = (lo + hi) / 2.0
        lo, hi = (mid, hi) if length(split(spans[k], mid)[0]) < left else (lo, mid)
    f = (lo + hi) / 2.0
    if f * lengths[k] <= SAME_PACE * sum(lengths):  # at the joint between two spans
        return list(spans[:k]), list(spans[k:])
    a, b = split(spans[k], f)
    return [*spans[:k], a], [b, *spans[k + 1 :]]


@dataclass(frozen=True, slots=True)
class _Run:
    """The spans of one quarter that join smoothly, and the part of the quarter they cover."""

    quarter: int
    start: float
    end: float
    knots: Vec
    spans: list[Vec]

    def speed(self, end: int) -> float:
        """How fast the point moves at an end as the quarter's parameter goes evenly along."""
        s, h = self.spans[-1 if end else 0], np.diff(self.knots)[-1 if end else 0]
        step = s[-1] - s[-2] if end else s[1] - s[0]
        return (len(s) - 1) * float(np.linalg.norm(step)) / h / (self.end - self.start)


def _runs(quarter: int, spans: Sequence[Vec], edge: tuple[int, float] | None) -> list[_Run]:
    """A quarter's smooth runs, each with the part of it that its length is of the quarter's, but for
    the one `edge` names, which has the part given."""
    groups = [[spans[0]]]
    for before, after in zip(spans, spans[1:], strict=False):
        if smooth(direction(before, 1), direction(after, 0)):
            groups[-1].append(after)
        else:
            groups.append([after])
    lengths = [sum(length(s) for s in g) for g in groups]
    share = np.array(lengths) / sum(lengths)
    if edge is not None:
        k, held = edge
        share *= (1.0 - held) / (1.0 - share[k])
        share[k] = held
    ends = np.concatenate([[0.0], np.cumsum(share)])
    ends[-1] = 1.0
    out = []
    for g, a, b in zip(groups, ends[:-1], ends[1:], strict=True):
        wide = [1.0]
        for before, after in zip(g, g[1:], strict=False):
            rates = (
                (len(s) - 1) * float(np.linalg.norm(d))
                for s, d in ((before, before[-1] - before[-2]), (after, after[1] - after[0]))
            )
            rate = next(rates)
            wide.append(wide[-1] * next(rates) / rate)
        knots = np.concatenate([[0.0], np.cumsum(wide) / sum(wide)])
        knots[-1] = 1.0
        out.append(_Run(quarter, float(a), float(b), knots, g))
    return out


def _paces(runs: Sequence[_Run]) -> Vec:
    """Each run's pace. Where two quarters meet smoothly, the first's speed over its pace has to be
    the second's times its own; of the paces that do it these are the closest to 1, by the sum of
    their logarithms' squares. They give two runs that meet at one place the geometric mean of their
    speeds there."""
    rows, wanted = [], []
    for k, run in enumerate(runs):
        after = runs[(k + 1) % len(runs)]
        if not smooth(direction(run.spans[-1], 1), direction(after.spans[0], 0)):
            continue
        row = np.zeros(len(runs))
        row[k] += 1.0
        row[(k + 1) % len(runs)] += 1.0
        rows.append(row)
        wanted.append(np.log(run.speed(1) / after.speed(0)))
    if not rows:
        return np.ones(len(runs))
    found, *_ = np.linalg.lstsq(np.array(rows), np.array(wanted), rcond=None)
    if np.abs(np.array(rows) @ found - wanted).max() > SHARP_SINE:
        raise AssertionError("no paces give a closed smooth outline one speed at every quarter")
    return np.where(np.abs(found) <= SAME_PACE, 1.0, np.exp(found))


def laid(quarters: Sequence[Sequence[Vec]], edged: bool = False) -> list[Curve]:
    """The curves of a closed outline, given as each quarter's spans in order around it. `edged`
    says it starts in the middle of a straight edge, whose halves then take equal parts of the first
    and the last quarter, so that neither needs a pace to run on into the other."""
    edges: list[tuple[int, float] | None] = [None] * len(quarters)
    if edged:
        mean = sum(length(s) for q in (quarters[0], quarters[-1]) for s in q) / 2.0
        part = length(quarters[0][0]) / mean
        edges[0], edges[-1] = (0, part), (-1, part)
    runs = [r for q, spans in enumerate(quarters) for r in _runs(q, spans, edges[q])]
    out = []
    for run, k in zip(runs, map(float, _paces(runs)), strict=True):
        degree = max(len(s) for s in run.spans) - 1
        poles = np.array([raised(s, degree) for s in run.spans])
        for before, after in zip(poles, poles[1:], strict=False):
            after[0] = before[-1]
        knots, weights = run.knots, None
        if k != 1.0:
            knots = knots / (k - (k - 1.0) * knots)
            # The weight is (1 + (k - 1) u)^n, over its values' geometric mean at the two ends, so
            # that a quarter and its mirror image have the same weights.
            rise = (1.0 + (k - 1.0) * knots) / np.sqrt(k)
            j = np.arange(degree + 1)
            weights = rise[:-1, None] ** (degree - j) * rise[1:, None] ** j
        out.append(Curve(run.quarter, run.start, run.end, knots, poles, weights))
    return out
