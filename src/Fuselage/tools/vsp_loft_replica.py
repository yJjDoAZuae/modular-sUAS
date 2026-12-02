"""A replica of the parts of OpenVSP 3.50.5's loft that decide where its section junctions fall.

`doc/design/oml.md` section 2.4 states how OpenVSP evaluates a fuselage definition. Two steps of
that are not visible through OpenVSP's API and had to be reproduced to confirm the rest:

* **the named curve** a rounded rectangle or circle cross-section starts as
  (`VspCurve::CreateRoundedRectangle`, Code-Eli's `piecewise::round` and
  `piecewise_circle_creator`), and
* **its re-approximation** into a piecewise cubic Hermite curve by binary subdivision
  (`VspCurve::ToBinaryCubic`, Code-Eli's `piecewise_binary_cubic_creator`), whose junctions are
  where OpenVSP samples the lengthwise derivative field.

The reconstruction that used these reproduced OpenVSP's own surface to 2e-12 mm on today's nose
and tail, but only once both were right: with a circle's four Bezier junctions in place of the
re-approximation's eight the surface erred by 0.05 mm, and without the key-corner placement the
tail erred by 0.014 mm. So these are transcriptions of the source, not approximations of its
behavior, and a change here should be checked against OpenVSP again.

Two lengthwise steps are here too, because the export study (`oml_station_study/`) builds its
target from them: the derivative scale a station's controls multiply (`FuseXSec::GetScale`, step
4) and the quintic Hermite basis a span is evaluated in (step 7). Both were confirmed by the
same reconstruction, and the study's builder reproduced the committed nose with them to 1e-14 mm.

The figures in `draw_oml_loft.py` are drawn from these. The FreeCAD construction does not use
them: it evaluates the derivative field exactly instead of sampling it (oml.md section 3.3).

Lengths are in meters (OpenVSP model units, fixed as meters by this project) and angles in
radians. The section parameter `t` runs 0 to 4 round a section, starting at its right side and
passing the bottom at 1, the left at 2 and the top at 3, as OpenVSP's does.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Vec = NDArray[np.float64]

# Code-Eli's cubic_bezier_circle_const: a cubic's handle per unit radius per unit tan(turn/4).
BEZIER_CIRCLE_CONST = 4.0 / 3.0
# ToBinaryCubic's arguments in XSecCurve::Update: position tolerance per unit section diagonal,
# the tangent-angle discontinuity threshold, and the minimum and maximum bisection depths.
REAPPROX_REL_TOL = 1e-6
REAPPROX_ANGLE_TOL_RAD = 0.01
REAPPROX_MIN_DEPTH = 2
REAPPROX_MAX_DEPTH = 12
# CreateRoundedRectangle clamps a corner's arc-length fraction of its quarter to this range.
CORNER_FRACTION_MIN = 0.001
CORNER_FRACTION_MAX = 0.999
# The section parameter's period, and the split point ToBinaryCubic re-approximates each half from.
T_PERIOD = 4.0
T_HALF = T_PERIOD / 2
# FuseXSec::GetScale's floor, so a station that coincides with its neighbor still has a scale.
LOFT_SCALE_MIN_M = 1e-4


def bezier(cp: Vec, s: float) -> Vec:
    """A Bezier curve's point at local parameter `s` in [0, 1], by its Bernstein form."""
    n = len(cp) - 1
    return sum(math.comb(n, i) * (1 - s) ** (n - i) * s**i * cp[i] for i in range(n + 1))


def bezier_derivative(cp: Vec, s: float) -> Vec:
    """d/ds of `bezier(cp, s)`."""
    n = len(cp) - 1
    d = np.array([n * (cp[i + 1] - cp[i]) for i in range(n)])
    return bezier(d, s) if n > 1 else d[0]


@dataclass(frozen=True)
class Segment:
    """One Bezier piece of a section, on the parameter interval [t0, t1]."""

    t0: float
    t1: float
    cp: Vec


class Piecewise:
    """A closed piecewise Bezier curve on t in [0, 4], with one-sided derivatives at junctions.

    The one-sided derivatives matter: the re-approximation builds each Hermite piece from the
    derivative leaving its start and the derivative arriving at its end, and at an arc end those
    differ in length by the speed step the whole construction turns on.
    """

    def __init__(self, segments: list[Segment]) -> None:
        self.segments = segments

    def _index(self, t: float, from_right: bool) -> int:
        for k, seg in enumerate(self.segments):
            inside = seg.t0 <= t < seg.t1 if from_right else seg.t0 < t <= seg.t1
            if inside:
                return k
        return 0 if t <= self.segments[0].t0 else len(self.segments) - 1

    def point(self, t: float) -> Vec:
        seg = self.segments[self._index(t, True)]
        return bezier(seg.cp, (t - seg.t0) / (seg.t1 - seg.t0))

    def derivative(self, t: float, from_right: bool = True) -> Vec:
        """dC/dt, taken from the segment leaving `t` or, with `from_right=False`, arriving."""
        seg = self.segments[self._index(t, from_right)]
        dt = seg.t1 - seg.t0
        return bezier_derivative(seg.cp, (t - seg.t0) / dt) / dt

    def junctions(self) -> list[float]:
        return [seg.t0 for seg in self.segments] + [self.segments[-1].t1]


def rounded_rectangle(
    width_m: float, height_m: float, radius_m: float, key_corner: bool
) -> Piecewise:
    """OpenVSP's rounded rectangle before re-approximation, keystone 0.5 and no skew.

    A polygon through the side midpoints (at integer t) and the corners, each corner then cut
    back by its radius along both sides and replaced, over the parameter interval of the lengths
    it removed, by two cubic halves of the tangent arc. With `key_corner` (OpenVSP's default) a
    corner sits at the middle of its quarter of t; without, at its quarter's length fraction.
    Coordinates are OpenVSP's local ones: x from 0 to the width, y up.
    """
    w2, h2 = width_m / 2, height_m / 2
    pts = [
        np.array(p, float)
        for p in [
            (width_m, 0),
            (width_m, -h2),
            (w2, -h2),
            (0, -h2),
            (0, 0),
            (0, h2),
            (w2, h2),
            (width_m, h2),
        ]
    ]
    pts.append(pts[0])
    u = [0.0] * 9
    for q in range(4):
        u[2 * q] = float(q)
        if key_corner:
            u[2 * q + 1] = q + 0.5
        else:
            d1 = float(np.linalg.norm(pts[2 * q] - pts[2 * q + 1]))
            d2 = float(np.linalg.norm(pts[2 * q + 1] - pts[2 * q + 2]))
            u[2 * q + 1] = q + min(max(d1 / (d1 + d2), CORNER_FRACTION_MIN), CORNER_FRACTION_MAX)
    u[8] = 4.0
    half_turn = math.pi / 4  # each half of a 90 degree corner
    handle = BEZIER_CIRCLE_CONST * math.tan(half_turn / 4) * radius_m
    segments: list[Segment] = []
    for q in range(4):
        i = 2 * q + 1
        a, corner, b = pts[i - 1], pts[i], pts[i + 1]
        speed_in = float(np.linalg.norm(corner - a)) / (u[i] - u[i - 1])
        speed_out = float(np.linalg.norm(b - corner)) / (u[i + 1] - u[i])
        t_in, t_out = u[i] - radius_m / speed_in, u[i] + radius_m / speed_out
        e_in = (corner - a) / np.linalg.norm(corner - a)
        e_out = (b - corner) / np.linalg.norm(b - corner)
        start, end = corner - e_in * radius_m, corner + e_out * radius_m
        mid_chord = (start + end) / 2
        to_corner = (corner - mid_chord) / np.linalg.norm(corner - mid_chord)
        center = corner - to_corner * (radius_m / math.sin(math.pi / 4))
        arc_mid = center + to_corner * radius_m
        chord_dir = (end - start) / np.linalg.norm(end - start)
        arc1 = np.array([start, start + e_in * handle, arc_mid - chord_dir * handle, arc_mid])
        arc2 = np.array([arc_mid, arc_mid + chord_dir * handle, end - e_out * handle, end])
        segments += [
            Segment(u[i - 1], t_in, np.array([a, start])),
            Segment(t_in, u[i], arc1),
            Segment(u[i], t_out, arc2),
            Segment(t_out, u[i + 1], np.array([end, b])),
        ]
    return Piecewise(segments)


def circle_point(radius_m: float, t: float) -> Vec:
    """OpenVSP's circle: four cubic quarter-arcs, one per unit of t, right, bottom, left, top."""
    q = int(math.floor(t)) % 4
    s = t - math.floor(t)
    k = BEZIER_CIRCLE_CONST * (math.sqrt(2) - 1)
    a0 = -math.pi / 2 * q
    p0 = np.array([math.cos(a0), math.sin(a0)])
    p3 = np.array([math.cos(a0 - math.pi / 2), math.sin(a0 - math.pi / 2)])
    t0 = np.array([math.sin(a0), -math.cos(a0)])
    t3 = np.array([math.sin(a0 - math.pi / 2), -math.cos(a0 - math.pi / 2)])
    return bezier(np.array([p0, p0 + k * t0, p3 - k * t3, p3]) * radius_m, s)


def circle_junctions() -> list[float]:
    """A circle's junctions after re-approximation: every half unit of t.

    Its quarter-arcs are already cubic, so the Hermite cubic on any bisection of one reproduces it
    exactly, and the bisection stops at the minimum depth: two levels below each half section.
    """
    return [k / 2 for k in range(9)]


def reapproximated_junctions(parent: Piecewise, tolerance_m: float) -> list[float]:
    """The junctions OpenVSP's binary-cubic re-approximation of a closed `parent` leaves.

    Each half, t in [0, 2] and [2, 4], is bisected at least REAPPROX_MIN_DEPTH and at most
    REAPPROX_MAX_DEPTH times, until the cubic Hermite through the parent's end points and
    one-sided end derivatives is within `tolerance_m` of it at the piece's midpoint and at the
    parent's junctions and segment midpoints. Neither half of a rounded rectangle has a tangent
    discontinuity above REAPPROX_ANGLE_TOL_RAD, so each is one piece before bisecting.
    """
    parent_junctions = parent.junctions()
    found: list[float] = []

    def hermite(p0: Vec, m0: Vec, p1: Vec, m1: Vec, dt: float, s: float) -> Vec:
        return bezier(np.array([p0, p0 + dt * m0 / 3, p1 - dt * m1 / 3, p1]), s)

    def matches(t0: float, p0: Vec, m0: Vec, t1: float, p1: Vec, m1: Vec) -> bool:
        for a, b in zip(parent_junctions[:-1], parent_junctions[1:], strict=True):
            if a <= t1 and b >= t0:
                for tc in (a, (a + b) / 2):
                    if t0 <= tc <= t1:
                        approx = hermite(p0, m0, p1, m1, t1 - t0, (tc - t0) / (t1 - t0))
                        if np.linalg.norm(parent.point(tc) - approx) > tolerance_m:
                            return False
        return True

    def bisect(t0: float, p0: Vec, m0: Vec, t1: float, p1: Vec, m1: Vec, depth: int) -> None:
        tm = (t0 + t1) / 2
        pm = parent.point(tm)
        needed = (
            depth < REAPPROX_MIN_DEPTH
            or np.linalg.norm(pm - hermite(p0, m0, p1, m1, t1 - t0, 0.5)) > tolerance_m
            or not matches(t0, p0, m0, t1, p1, m1)
        )
        if needed and depth < REAPPROX_MAX_DEPTH:
            mm = parent.derivative(tm)
            bisect(t0, p0, m0, tm, pm, mm, depth + 1)
            bisect(tm, pm, mm, t1, p1, m1, depth + 1)
        else:
            found.append(t0)

    for a, b in ((0.0, T_HALF), (T_HALF, T_PERIOD)):
        end = parent.point(0.0) if b == T_PERIOD else parent.point(b)
        bisect(
            a, parent.point(a), parent.derivative(a, True), b, end, parent.derivative(b, False), 0
        )
    return sorted(found) + [T_PERIOD]


def rounded_rectangle_junctions(
    width_m: float, height_m: float, radius_m: float, key_corner: bool
) -> list[float]:
    """A rounded rectangle's junctions after re-approximation, at OpenVSP's own tolerance."""
    tolerance_m = REAPPROX_REL_TOL * math.hypot(width_m, height_m)
    return reapproximated_junctions(
        rounded_rectangle(width_m, height_m, radius_m, key_corner), tolerance_m
    )


def periodic_spline(knots: list[float] | Vec, values: Vec) -> Callable[[float], Vec]:
    """The periodic C2 cubic spline through `values` at `knots`, as Code-Eli builds it.

    OpenVSP uses this twice: to spread each loft control round the section from its four side
    values, and to interpolate the lengthwise derivatives between a section's junctions. The last
    value must equal the first. Returns an evaluator of t, wrapping t into the knots' period.
    """
    t = np.asarray(knots, float)
    y = np.asarray(values, float)
    n = len(t) - 1
    h = np.diff(t)
    system = np.zeros((n, n))
    rhs = np.zeros((n,) + y.shape[1:])
    for i in range(n):
        im1 = (i - 1) % n
        system[i, im1] += h[im1] / 6
        system[i, i] += (h[im1] + h[i]) / 3
        system[i, (i + 1) % n] += h[i] / 6
        previous = y[i - 1] if i > 0 else y[n - 1]
        rhs[i] = (y[i + 1] - y[i]) / h[i] - (y[i] - previous) / h[im1]
    m = np.linalg.solve(system, rhs.reshape(n, -1)).reshape(rhs.shape)
    m = np.concatenate([m, m[:1]])

    def evaluate(x: float) -> Vec:
        x = t[0] + (x - t[0]) % (t[-1] - t[0])
        i = min(int(np.searchsorted(t, x, side="right")) - 1, n - 1)
        a = (t[i + 1] - x) / h[i]
        b = (x - t[i]) / h[i]
        return a * y[i] + b * y[i + 1] + ((a**3 - a) * m[i] + (b**3 - b) * m[i + 1]) * h[i] ** 2 / 6

    return evaluate


@dataclass(frozen=True, slots=True)
class StationExtent:
    """What `FuseXSec::GetScale` reads of a station: its center and its half-width and height."""

    position_m: Vec
    half_width_m: float
    half_height_m: float


def loft_scale_m(station: StationExtent, neighbors: list[StationExtent]) -> float:
    """The length a station's strength and curvature are multiplied by (oml.md section 2.4, step 4).

    The shorter of the station's distances to its neighbors, where each distance counts the larger
    change in half-width or half-height as well as the move of the center. Using the shorter one
    keeps a short span's tangent from overshooting into its neighbor.
    """
    if not neighbors:
        raise ValueError("a station's scale needs at least one neighbor")
    lengths = [
        math.sqrt(
            float(np.sum((n.position_m - station.position_m) ** 2))
            + max(
                (n.half_width_m - station.half_width_m) ** 2,
                (n.half_height_m - station.half_height_m) ** 2,
            )
        )
        for n in neighbors
    ]
    return max(min(lengths), LOFT_SCALE_MIN_M)


def quintic_hermite_basis(s: float, order: int = 0) -> Vec:
    """H0..H5 of a span at local parameter `s` in [0, 1], or their `order`-th derivative.

    A span's point is H0 C_i + H1 D_i + H2 E_i + H3 E_j + H4 D_j + H5 C_j (step 7): positions,
    first and second derivatives at its two stations. Each basis function carries exactly one of
    those six conditions: H1 has unit slope at s = 0, H2 unit second derivative, and so on.
    """
    if order == 0:
        return np.array(
            [
                1 - 10 * s**3 + 15 * s**4 - 6 * s**5,
                s - 6 * s**3 + 8 * s**4 - 3 * s**5,
                0.5 * (s**2 - 3 * s**3 + 3 * s**4 - s**5),
                0.5 * (s**3 - 2 * s**4 + s**5),
                -4 * s**3 + 7 * s**4 - 3 * s**5,
                10 * s**3 - 15 * s**4 + 6 * s**5,
            ]
        )
    if order == 1:
        return np.array(
            [
                -30 * s**2 + 60 * s**3 - 30 * s**4,
                1 - 18 * s**2 + 32 * s**3 - 15 * s**4,
                0.5 * (2 * s - 9 * s**2 + 12 * s**3 - 5 * s**4),
                0.5 * (3 * s**2 - 8 * s**3 + 5 * s**4),
                -12 * s**2 + 28 * s**3 - 15 * s**4,
                30 * s**2 - 60 * s**3 + 30 * s**4,
            ]
        )
    if order == 2:
        return np.array(
            [
                -60 * s + 180 * s**2 - 120 * s**3,
                -36 * s + 96 * s**2 - 60 * s**3,
                0.5 * (2 - 18 * s + 36 * s**2 - 20 * s**3),
                0.5 * (6 * s - 24 * s**2 + 20 * s**3),
                -24 * s + 84 * s**2 - 60 * s**3,
                60 * s - 180 * s**2 + 120 * s**3,
            ]
        )
    raise ValueError(f"order must be 0, 1 or 2, not {order}")
