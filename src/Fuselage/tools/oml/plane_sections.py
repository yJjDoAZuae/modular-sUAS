"""The loft's section by a plane across the body, as the closed cubic-Bezier edit curve the export
writes it as (oml.md section 5, "Edit-curve spans"; OQ-DES-OML27).

An OpenVSP station is planar, while a station of the loft's own lengthwise parameter is not: the
section's sides and corners reach a plane at different parameters. So each point is solved for on the
exact patches. The curve's frame puts OpenVSP's four quarter points, t = 0 to 3, at the section's
right side, bottom, left side and top; its knots are at the loft's piece joints and at the quarter
points, four segments a piece; and t follows the loft's own parameter, the joints taking one t on
every station of a span, so that OpenVSP joins neighboring stations by the loft's correspondence.
Everything is SI.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from oml import definition as od
from oml import loft
from oml import sections as sec

Vec = NDArray[np.float64]

#: Cubic segments on each of the loft's pieces (oml.md section 5).
SEGMENTS_PER_PIECE = 4
#: Samples of a piece when looking for the section's highest and lowest points.
EXTREME_SAMPLES = 16
#: Halvings of an interval when a point of the section is solved for: to the last digit.
HALVINGS = 80
#: How close, as a fraction of the section's size, a side's middle must be to the section's highest
#: or lowest point to be taken for it: a straight side has no one such point.
SAME_HEIGHT = 1e-12
#: A quarter point this close to one of the loft's joints, in pieces, is at it.
AT_JOINT = 1e-9


@dataclass(frozen=True, slots=True)
class PlaneSection:
    """A section by a plane across the body: its edit curve, and the center of its frame (m)."""

    curve: od.BezierSpline
    y_m: float
    z_m: float


class SpanSections:
    """Sections of one span of the loft by planes across the body. Around a section, `g` counts the
    loft's pieces: piece k runs from g = k to k + 1."""

    def __init__(self, definition: od.Segment, i: int) -> None:
        whole = replace(definition, mirror_planes=())
        span = loft.layout(whole, i)
        if span.a.t:
            raise ValueError(
                f"{span.label}: it touches a free-form station, which the export keeps"
            )
        self.label = span.label
        self.ends = (definition.stations[i].x_m, definition.stations[i + 1].x_m)
        self._hom = [
            np.concatenate([p.poles * p.weights[..., None], p.weights[..., None]], axis=2)
            for p in loft.span_patches(whole, i)
        ]
        self.pieces = len(self._hom)
        if self.pieces % 4 or self.pieces != len(span.a.pieces):
            raise ValueError(f"{span.label}: a section of {self.pieces} pieces has no four sides")
        shares = loft.shares(span.a.pieces, span.b.pieces)
        self._v = np.concatenate([[0.0], np.cumsum(shares)])

    def _wrapped(self, g: float, before: bool) -> tuple[int, float]:
        """The piece and the fraction along it, from the piece before a joint or the one after."""
        g %= self.pieces
        k = int(math.floor(g))
        if before and g == k:
            return (k - 1) % self.pieces, 1.0
        return k % self.pieces, g - k

    def _point(self, x_m: float, g: float, before: bool = False) -> tuple[Vec, Vec]:
        """The section's point in (y, z) and its derivative in g."""
        k, f = self._wrapped(g, before)
        hom = np.moveaxis(self._hom[k], 1, 0)
        around = loft.bernstein_eval(hom, f)  # the lengthwise curve at f
        turning = loft.bernstein_eval((len(hom) - 1) * np.diff(hom, axis=0), f)
        x0, x1 = self.ends

        def along(s: float) -> float:
            h = loft.bernstein_eval(around, s)
            return float(h[0] / h[3])

        if x_m == x0:
            s = 0.0
        elif x_m == x1:
            s = 1.0
        else:
            lo, hi = 0.0, 1.0
            for _ in range(HALVINGS):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if along(mid) < x_m else (lo, mid)
            s = (lo + hi) / 2
        h = loft.bernstein_eval(around, s)
        hf = loft.bernstein_eval(turning, s)
        hs = loft.bernstein_eval((len(around) - 1) * np.diff(around, axis=0), s)
        p = h[:3] / h[3]
        pf, ps = ((d[:3] - p * d[3]) / h[3] for d in (hf, hs))
        # Along the plane, s changes with f so that x does not; at a station the plane is the
        # station's own, where x does not change with f at all.
        slope = pf - ps * (pf[0] / ps[0]) if pf[0] else pf
        return p[1:], slope[1:]

    def _extreme(self, x_m: float, side: int, sign: float) -> float:
        """Where the section is lowest (sign -1) or highest (+1), near the middle of that side."""
        middle = side * self.pieces // 4
        grid = np.linspace(
            middle - self.pieces / 4,
            middle + self.pieces / 4,
            1 + 2 * EXTREME_SAMPLES * (self.pieces // 4),
        )
        height = [sign * self._point(x_m, float(g))[0][1] for g in grid]
        j = int(np.argmax(height))
        size = max(height) - min(height)
        if height[j] - sign * self._point(x_m, middle)[0][1] <= SAME_HEIGHT * size:
            return float(middle)
        lo, hi = float(grid[j - 1]), float(grid[j + 1])
        for _ in range(HALVINGS):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sign * self._point(x_m, mid)[1][1] > 0.0 else (lo, mid)
        return (lo + hi) / 2

    def _at_height(self, x_m: float, z_m: float, middle: float, rising: bool) -> float:
        """Where the section crosses a height beside a side's middle, the middle itself where it is
        at that height."""
        if abs(self._point(x_m, middle)[0][1] - z_m) <= SAME_HEIGHT * max(abs(z_m), 1e-3):
            return middle
        lo, hi = middle - self.pieces / 4, middle + self.pieces / 4
        for _ in range(HALVINGS):
            mid = (lo + hi) / 2
            below = self._point(x_m, mid)[0][1] < z_m
            lo, hi = (mid, hi) if below == rising else (lo, mid)
        return (lo + hi) / 2

    def at(self, x_m: float) -> PlaneSection:
        """The section by the plane x = `x_m`."""
        if not self.ends[0] <= x_m <= self.ends[1]:
            raise ValueError(f"{self.label}: x = {x_m!r} m is not between its stations")
        n = self.pieces
        low, high = self._extreme(x_m, 1, -1.0), self._extreme(x_m, 3, 1.0)
        bottom, top = (float(self._point(x_m, g)[0][1]) for g in (low, high))
        z = (bottom + top) / 2
        right, left = self._at_height(x_m, z, 0.0, False), self._at_height(x_m, z, n / 2, True)
        low, high, right, left = (
            float(round(g)) if abs(g - round(g)) <= AT_JOINT else g
            for g in (low, high, right, left)
        )
        y_right, y_left = (float(self._point(x_m, g)[0][0]) for g in (right, left))
        center = np.array([(y_right + y_left) / 2, z])
        size = np.array([y_right - y_left, top - bottom])

        quarters = [right, low, left, high, right + n]
        # What t is at each joint, whole at the quarter points and, at every joint but the sides'
        # middles, the quarter's count and the loft's own share of it, the same at every station.
        fixed = {g: float(q) for q, g in enumerate(quarters)}
        for k in range(n):
            q, i = divmod(k, n // 4)
            if i:
                start, end = self._v[q * n // 4], self._v[(q + 1) * n // 4]
                fixed[float(k)] = q + float((self._v[k] - start) / (end - start))
        anchors = sorted(fixed)
        if any(fixed[b] <= fixed[a] for a, b in zip(anchors, anchors[1:], strict=False)):
            raise ValueError(
                f"{self.label}: at x = {x_m!r} m a quarter point lies past a corner's joint, so "
                "the section has no place in OpenVSP's parameter"
            )

        def v(g: float) -> float:
            turns, rest = divmod(g, n)
            k = int(rest)
            return float(turns + self._v[k] + (self._v[k + 1] - self._v[k]) * (rest - k))

        def t(g: float) -> float:
            j = min(max(int(np.searchsorted(anchors, g, side="right")) - 1, 0), len(anchors) - 2)
            a, b = anchors[j], anchors[j + 1]
            return fixed[a] + (fixed[b] - fixed[a]) * (v(g) - v(a)) / (v(b) - v(a))

        # Every quarter point is within half a segment of a knot, which it replaces.
        start_at = round(right * SEGMENTS_PER_PIECE)
        knots = [(start_at + j) / SEGMENTS_PER_PIECE for j in range(n * SEGMENTS_PER_PIECE + 1)]
        for g in quarters:
            knots[round(g * SEGMENTS_PER_PIECE) - start_at] = g
        poles: list[Vec] = []
        labels = [t(g) for g in knots]
        for a, b, ta, tb in zip(knots, knots[1:], labels, labels[1:], strict=False):
            (p0, m0), (p1, m1) = self._point(x_m, a), self._point(x_m, b, before=True)
            # The derivative in t at each end: t is linear in v beside each, and v in g.
            rate0, rate1 = self._rate(t, a, b, 0), self._rate(t, a, b, 1)
            poles += [p0, p0 + m0 / rate0 * (tb - ta) / 3, p1 - m1 / rate1 * (tb - ta) / 3]
        points = [(p - center) / size for p in poles]
        curve = od.BezierSpline(
            float(size[0]),
            float(size[1]),
            tuple((float(y), float(w)) for y, w in points),
            tuple(labels[:-1]),
            tuple(_in_line(points, 3 * k, size) for k in range(len(knots) - 1)),
        )
        return PlaneSection(curve, float(center[0]), float(center[1]))

    def _rate(self, t, a: float, b: float, end: int) -> float:
        """dt/dg just inside one end of a segment, over a stretch no joint falls in."""
        if end == 0:
            stop = min(b, math.floor(a) + 1.0)
            return (t(stop) - t(a)) / (stop - a)
        start = max(a, math.ceil(b) - 1.0)
        return (t(b) - t(start)) / (b - start)


def _in_line(points: list[Vec], k: int, size: Vec) -> bool:
    """Whether a knot's two handles are in line through it, as a smooth point's must be."""
    before, after = (points[k] - points[k - 1]) * size, (points[k + 1] - points[k]) * size
    cross = abs(before[0] * after[1] - before[1] * after[0])
    lengths = float(np.linalg.norm(before) * np.linalg.norm(after))
    return bool(cross <= sec.SMOOTH_TOL * lengths and before @ after > 0.0)
