"""The loft's section by a plane across the body, as the closed cubic-Bezier edit curve the export
writes it as (oml.md section 5, "Edit-curve spans"; OQ-DES-OML27).

An OpenVSP station is planar, while a station of the loft's own lengthwise parameter is not: the
section's sides and corners reach a plane at different parameters. So each point is solved for on the
exact patches. The curve's frame puts OpenVSP's four quarter points, t = 0 to 3, at the section's
right side, bottom, left side and top; its knots are at the loft's piece joints and at the quarter
points, four segments a piece; and t follows the loft's own parameter, the joints taking one t on
every station of a span, so that OpenVSP joins neighboring stations by the loft's correspondence. A
station has one section, so where two spans meet the second takes its joints' t from the first.
A span that touches a free-form station is already laid out in OpenVSP's t, and keeps it.
Everything is SI.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from oml import definition as od
from oml import loft
from oml import sections as sec

Vec = NDArray[np.float64]
#: What t is at each of a span's joints between the sides' middles, by the joint's place.
JointLabels = dict[int, float]

#: Cubic segments on each of the loft's pieces (oml.md section 5).
SEGMENTS_PER_PIECE = 4
#: Samples of a piece when looking for the section's highest and lowest points.
EXTREME_SAMPLES = 16
#: Halvings of an interval when a point of the section is solved for: to the last digit.
HALVINGS = 80
#: How close, as a fraction of the section's size, a side's middle must be to the section's highest
#: or lowest point to be taken for it: a straight side has no one such point.
SAME_HEIGHT = 1e-12
#: How close, as a fraction of the section's size, two spans' joints on the station they share are
#: one point: each span finds its own by dividing the station's section.
SAME_PLACE = 1e-9
#: A quarter point this close to one of the loft's joints, in pieces, is at it.
AT_JOINT = 1e-9
#: The least t between two knots. OpenVSP 3.50.5 keeps an edit curve's points 4e-4 apart in t, and
#: corrupts its heap at about 1e-5, so a short piece is written with fewer segments.
LEAST_KNOT_T = 1e-3
#: Samples of each piece when a point of one span's section is looked for on another's.
MATCH_SAMPLES = 16


class SectionRefused(ValueError):
    """A section the export cannot write as an edit curve."""


@dataclass(frozen=True, slots=True)
class PlaneSection:
    """A section by a plane across the body: its edit curve, and the center of its frame (m)."""

    curve: od.BezierSpline
    y_m: float
    z_m: float


class SpanSections:
    """Sections of one span of the loft by planes across the body. Around a section, `g` counts the
    loft's pieces: piece k runs from g = k to k + 1. `middles` holds the joints at the sides'
    middles, from the right side's around to it again. They need not be evenly spaced: a corner that
    is square at both stations has no piece, and one that is not has.

    `mirrored` asks for the joints' t to be alike top and bottom, as a capped end's must be."""

    def __init__(self, definition: od.Segment, i: int, mirrored: bool = False) -> None:
        whole = replace(definition, mirror_planes=())
        span = loft.layout(whole, i)
        self.label = span.label
        self.ends = (definition.stations[i].x_m, definition.stations[i + 1].x_m)
        patches = loft.span_patches(whole, i)
        self._hom = [
            np.concatenate([p.poles * p.weights[..., None], p.weights[..., None]], axis=2)
            for p in patches
        ]
        self.pieces = len(self._hom)
        # Whether each piece runs smoothly on from the one before, so that the joint between them
        # needs no knot: the two are one of the loft's pieces, cut at a fitted curve's knot.
        self._runs_on = [
            j > 0 and p.piece == patches[j - 1].piece and p.v_range[0] > 0.0
            for j, p in enumerate(patches)
        ]
        # Beside a straight side's middle a quarter point can take a knot's place; on a smooth
        # section, whose curvature changes all along it, every knot counts.
        sections = [st.section for st in definition.stations[i : i + 2]]
        self._curved = any(isinstance(s, loft.SMOOTH) for s in sections)
        self._in_t: list[float] = []
        self._mirrored = mirrored
        self.joint_t: JointLabels = {}
        self.middles: tuple[int, ...] = ()
        if span.a.t:
            ends = [(span.a.t[p.piece], span.a.t[p.piece + 1]) for p in patches]
            self._in_t = [
                t0 + (t1 - t0) * p.v_range[0] for (t0, t1), p in zip(ends, patches, strict=True)
            ] + [od.T_PERIOD]
            return
        self.middles = loft.side_starts([span.a.pieces[p.piece] for p in patches])
        # A piece without a patch, between two square corners, has no length and so no share.
        shares = loft.shares(span.a.pieces, span.b.pieces)
        kept = [shares[p.piece] * (p.v_range[1] - p.v_range[0]) for p in patches]
        self._v = np.concatenate([[0.0], np.cumsum(kept) / sum(kept)])
        self.joint_t = self._own_labels()

    def _own_labels(self) -> JointLabels:
        """The joints' t by this span's own shares: in each quarter, between whole values at the
        sides' middles, the share of the quarter passed. For a capped end each is averaged with its
        mirror image's where the two quarters have the same pieces: OpenVSP's cap joins t on the
        bottom to 4 - t on the top, and so joins the points the solid's cap does."""
        v = self._v
        out = {}
        for q, (start, end) in enumerate(zip(self.middles, self.middles[1:], strict=False)):
            for k in range(start + 1, end):
                out[k] = q + float((v[k] - v[start]) / (v[end] - v[start]))
        counts = np.diff(self.middles)
        if self._mirrored and np.array_equal(counts, counts[::-1]):
            n = self.pieces
            out = {k: (t + od.T_PERIOD - out[n - k]) / 2 for k, t in out.items()}
        return out

    def _joints_by_point(self, x_m: float) -> list[tuple[Vec, list[int]]]:
        """The section's joints by the point they are at, in order around it. Two or more are at
        one point where the pieces between them have no length there: a corner that is square at
        this station and round at the span's other one."""
        n = self.pieces
        points = [self._point(x_m, float(k))[0] for k in range(n)]
        within = SAME_HEIGHT * float(np.ptp(points, axis=0).max())
        apart = [float(np.linalg.norm(points[k] - points[k - 1])) > within for k in range(n)]
        starts = [k for k in range(n) if apart[k]]
        stops = [*starts[1:], starts[0] + n]
        return [(points[a], list(range(a, b))) for a, b in zip(starts, stops, strict=True)]

    def _joints_at(self, x_m: float, point: Vec) -> list[int]:
        """The joints at a point of the section, if any."""
        runs = self._joints_by_point(x_m)
        size = float(np.ptp([p for p, _ in runs], axis=0).max())
        gaps = [float(np.linalg.norm(p - point)) for p, _ in runs]
        j = int(np.argmin(gaps))
        return runs[j][1] if gaps[j] <= SAME_PLACE * size else []

    def _place(self, x_m: float, point: Vec) -> float:
        """Where around the section a point on it is."""
        grid = np.arange(self.pieces * MATCH_SAMPLES) / MATCH_SAMPLES
        cloud = np.array([self._point(x_m, float(g))[0] for g in grid])
        gaps = np.linalg.norm(cloud - point, axis=1)
        g = float(grid[int(np.argmin(gaps))])
        if gaps.min() > SAME_HEIGHT * float(np.ptp(cloud, axis=0).max()):
            lo, hi = g - 1.0 / MATCH_SAMPLES, g + 1.0 / MATCH_SAMPLES
            for _ in range(HALVINGS):
                mid = (lo + hi) / 2
                at, along = self._point(x_m, mid)
                lo, hi = (mid, hi) if float((point - at) @ along) > 0.0 else (lo, mid)
            g = (lo + hi) / 2
        return g if g >= 0.0 else g + self.pieces

    def match(self, other: SpanSections, x_m: float) -> bool:
        """Give this span as many joints as `other` has at each point of the station they share, by
        pieces of no length, and say whether any were missing.

        The station has one section, whose corner covers a stretch of t where `other` rounds it
        farther along. OpenVSP joins equal t, so this span's sections must stay at their own point
        for that stretch too."""
        missing = False
        for point, theirs in other._joints_by_point(x_m):
            if len(theirs) < 2:
                continue
            mine = self._joints_at(x_m, point) or [self._split(self._place(x_m, point))]
            turn = [other.pieces * (k // other.pieces) for k in theirs]
            t = [other._joint_label(k - n) for k, n in zip(theirs, turn, strict=True)]
            gaps = [(b - a) % od.T_PERIOD for a, b in zip(t, t[1:], strict=False)]
            # A side of no length has its middle at the corner too: match each side of it.
            there, here = other._middle_among(theirs), self._middle_among(mine)
            before = 0 if there is None or here is None else max(0, there - here)
            after = max(0, len(theirs) - len(mine) - before)
            if after:
                self._stand(mine[-1] % self.pieces, gaps[len(gaps) - after :], False)
            if before:
                self._stand(mine[0] % self.pieces or self.pieces, gaps[:before], True)
            missing |= bool(before or after)
        if missing and self.middles:
            self.joint_t = self._own_labels()
        return missing

    def _middle_among(self, joints: Sequence[int]) -> int | None:
        """Which of some joints, counted from 0, is at the middle of a side, if any."""
        return next((j for j, k in enumerate(joints) if k % self.pieces in self.middles), None)

    def _joint_label(self, k: int) -> float:
        """The t this span gives its joint k by itself."""
        if self._in_t:
            return self._in_t[k]
        return float(self.middles.index(k)) if k in self.middles else self.joint_t[k]

    def _split(self, g: float) -> int:
        """Make a joint of a place within a piece, and return its number."""
        k, f = int(g), g - int(g)
        around = np.moveaxis(self._hom[k], 1, 0)
        self._hom[k : k + 1] = [
            np.moveaxis(loft.subdivide(around, lo, hi), 0, 1) for lo, hi in ((0, f), (f, 1))
        ]
        self._runs_on.insert(k + 1, False)
        if self._in_t:
            self._in_t.insert(k + 1, self._in_t[k] + (self._in_t[k + 1] - self._in_t[k]) * f)
        else:
            self._v = np.insert(self._v, k + 1, self._v[k] + (self._v[k + 1] - self._v[k]) * f)
        self.middles = tuple(m + (m > k) for m in self.middles)
        self.pieces += 1
        return k + 1

    def _stand(self, k: int, widths: Sequence[float], before: bool) -> None:
        """Put pieces of no length, `widths` in t, at joint k: after it, or `before` it."""
        count, total = len(widths), sum(widths)
        point = self._hom[k - 1][:, -1:]
        self._hom[k:k] = [np.repeat(point, 2, axis=1)] * count
        self._runs_on[k : k + 1] = [False] * (count + len(self._runs_on[k : k + 1]))
        steps = np.concatenate([[0.0], np.cumsum(widths)])
        if self._in_t:
            at = self._in_t
            # The stretch is centered on the corner, and leaves room on both sides of it.
            room = min(at[k] - at[k - 1], at[k + 1] - at[k]) if 0 < k < self.pieces else 0.0
            scale = min(total, room) / total
            at[k : k + 1] = [at[k] + scale * float(w - total / 2) for w in steps]
        else:
            q = next(
                j for j in range(4) if k <= self.middles[j + 1] - (not before)
            )  # the quarter the pieces are in
            steps *= self._v[self.middles[q + 1]] - self._v[self.middles[q]]
            v = np.concatenate([self._v[:k], self._v[k] + steps, self._v[k + 1 :] + steps[-1]])
            self._v = v / v[-1]
            self.middles = tuple(m + count * (m > k or (before and m == k)) for m in self.middles)
        self.pieces += count

    def take_labels(self, other: SpanSections, x_m: float) -> None:
        """Give the joints the t that `other`'s section has at each, on the station they share."""
        t = other._t_of if other._in_t else other._labeling(x_m)[0]
        for point, mine in self._joints_by_point(x_m):
            theirs: Sequence[float] = other._joints_at(x_m, point)
            if len(theirs) != len(mine):
                theirs = [other._place(x_m, point)] * len(mine)
            for k, g in zip(mine, theirs, strict=True):
                if k % self.pieces not in self.middles:
                    self.joint_t[k % self.pieces] = t(g % other.pieces) % od.T_PERIOD

    def surface_point(self, piece: int, f: float, s: float) -> Vec:
        """The loft's point (x, y, z) on a piece, at fraction `f` around it and `s` along the span."""
        h = loft.bernstein_eval(loft.bernstein_eval(self._hom[piece], s), f)
        return h[:3] / h[3]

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

    def _beside(self, side: int) -> tuple[int, int, int]:
        """The joints at the middles of the side before this one, this one, and the side after."""
        m, n = self.middles, self.pieces
        return m[side - 1] if side else m[3] - n, m[side], m[side + 1]

    def _extreme(self, x_m: float, side: int, sign: float) -> float:
        """Where the section is lowest (sign -1) or highest (+1), near the middle of that side."""
        before, middle, after = self._beside(side)
        # Even in each piece, so that a sample falls on every joint.
        grid = np.linspace(before, after, 1 + EXTREME_SAMPLES * (after - before))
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

    def _at_height(self, x_m: float, z_m: float, side: int, rising: bool) -> float:
        """Where the section crosses a height beside a side's middle, the middle itself where it is
        at that height."""
        before, middle, after = self._beside(side)
        if abs(self._point(x_m, middle)[0][1] - z_m) <= SAME_HEIGHT * max(abs(z_m), 1e-3):
            return float(middle)
        lo, hi = float(before), float(after)
        for _ in range(HALVINGS):
            mid = (lo + hi) / 2
            below = self._point(x_m, mid)[0][1] < z_m
            lo, hi = (mid, hi) if below == rising else (lo, mid)
        return (lo + hi) / 2

    def _labeling(self, x_m: float) -> tuple[Callable[[float], float], list[float], tuple]:
        """t as a function of the place around the section by the plane at `x_m`; the quarter points,
        from the right around to it again; and the frame's center and size."""
        n = self.pieces
        low, high = self._extreme(x_m, 1, -1.0), self._extreme(x_m, 3, 1.0)
        bottom, top = (float(self._point(x_m, g)[0][1]) for g in (low, high))
        z = (bottom + top) / 2
        right, left = self._at_height(x_m, z, 0, False), self._at_height(x_m, z, 2, True)
        low, high, right, left = (
            float(round(g)) if abs(g - round(g)) <= AT_JOINT else g
            for g in (low, high, right, left)
        )
        y_right, y_left = (float(self._point(x_m, g)[0][0]) for g in (right, left))
        center = np.array([(y_right + y_left) / 2, z])
        size = np.array([y_right - y_left, top - bottom])

        quarters = [right, low, left, high, right + n]
        # What t is at each joint: whole at the quarter points, and at every joint but the sides'
        # middles the same at every station of the span.
        fixed = {g: float(q) for q, g in enumerate(quarters)}
        fixed |= {float(k): t for k, t in self.joint_t.items()}
        anchors = sorted(fixed)
        if any(fixed[b] <= fixed[a] for a, b in zip(anchors, anchors[1:], strict=False)):
            raise SectionRefused(
                f"{self.label}: at x = {x_m!r} m a quarter point lies past a corner's joint, so "
                "the section has no place in OpenVSP's parameter; where its quarter points go then "
                "is not decided (OQ-DES-OML91)"
            )

        def v(g: float) -> float:
            turns, rest = divmod(g, n)
            k = int(rest)
            return float(turns + self._v[k] + (self._v[k + 1] - self._v[k]) * (rest - k))

        def t(g: float) -> float:
            # Once around is four, wherever the first quarter point is in its piece.
            if not right <= g <= right + n:
                turns = math.floor((g - right) / n)
                return od.T_PERIOD * turns + t(g - n * turns)
            j = min(max(int(np.searchsorted(anchors, g, side="right")) - 1, 0), len(anchors) - 2)
            a, b = anchors[j], anchors[j + 1]
            return fixed[a] + (fixed[b] - fixed[a]) * (v(g) - v(a)) / (v(b) - v(a))

        return t, quarters, (center, size)

    def _knots(self, t: Callable[[float], float]) -> list[float]:
        """Every joint, and each piece's even division, fewer where the piece is short in t. Pieces
        that run smoothly on from one another are divided as one."""
        out = []
        starts = [k for k in range(self.pieces) if not self._runs_on[k]]
        for first, last in zip(starts, [*starts[1:], self.pieces], strict=True):
            run = t(float(last)) - t(float(first))
            if run < LEAST_KNOT_T:
                raise SectionRefused(
                    f"{self.label}: the loft's piece {first} covers {run:.1e} of OpenVSP's section "
                    "parameter, and it keeps an edit curve's points apart by more"
                )
            most = min(SEGMENTS_PER_PIECE, int(run / LEAST_KNOT_T))
            for k in range(first, last):
                count = math.ceil(most * (t(k + 1.0) - t(float(k))) / run - AT_JOINT)
                out += [k + j / count for j in range(count)]
        return out

    def _thinned(
        self, t: Callable[[float], float], knots: list[float], quarters: Sequence[float]
    ) -> list[float]:
        """The knots, once around and the first again, without those that stand nearer than
        `LEAST_KNOT_T` to another and that the section does not need: it needs the quarter points
        and the joints its pieces do not run smoothly through."""
        n = self.pieces
        first = [g % n for g in quarters]
        joints = [float(k) for k in range(n) if not self._runs_on[k]]
        least = LEAST_KNOT_T * (1.0 - AT_JOINT)
        kept = knots[:1]
        for j, g in enumerate(knots[1:], start=1):
            if g % n not in first:
                stops = first if g % n in joints else first + joints
                beyond = next(h for h in knots[j + 1 :] if h % n in stops)
                # Two joints this close are of a section the export has already refused.
                if min(t(g) - t(kept[-1]), t(beyond) - t(g)) < least:
                    continue
            kept.append(g)
        return kept

    def at(self, x_m: float) -> PlaneSection:
        """The section by the plane x = `x_m`."""
        if not self.ends[0] <= x_m <= self.ends[1]:
            raise ValueError(f"{self.label}: x = {x_m!r} m is not between its stations")
        if self._in_t:
            return self._at_in_t(x_m)
        n = self.pieces
        t, quarters, (center, size) = self._labeling(x_m)
        # Every quarter point is within half a segment of a knot, which it replaces on a section
        # with straight sides.
        knots = self._knots(t)
        for g in quarters[:4]:
            gaps = [abs((k - g + n / 2) % n - n / 2) for k in knots]
            j = int(np.argmin(gaps))
            if self._curved and gaps[j] > AT_JOINT:
                knots.append(g % n)
            else:
                knots[j] = g % n
        start = quarters[0] % n
        knots = sorted(g if g >= start else g + n for g in knots)
        if quarters[0] < 0.0:
            knots = [g - n for g in knots]
        knots = self._thinned(t, [*knots, knots[0] + n], quarters)
        return self._curve(x_m, knots, t, center, size)

    def _t_of(self, g: float) -> float:
        """t at a place around a section of a span laid out in t."""
        turns, rest = divmod(g, self.pieces)
        k, joints = int(rest), self._in_t
        return od.T_PERIOD * turns + joints[k] + (joints[k + 1] - joints[k]) * (rest - k)

    def _at_in_t(self, x_m: float) -> PlaneSection:
        """The section of a span laid out in OpenVSP's own t, which its joints already have."""
        t = self._t_of
        knots = self._thinned(t, [*self._knots(t), float(self.pieces)], (0.0,))
        points = np.array([self._point(x_m, g)[0] for g in knots])
        low, high = points.min(axis=0), points.max(axis=0)
        return self._curve(x_m, knots, t, (low + high) / 2, high - low)

    def _curve(
        self, x_m: float, knots: list[float], t: Callable[[float], float], center: Vec, size: Vec
    ) -> PlaneSection:
        """The edit curve through the section at `knots`, each segment the cubic Hermite interpolant
        of the exact section in t."""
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
