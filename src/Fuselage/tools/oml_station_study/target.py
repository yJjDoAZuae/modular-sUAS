"""The true-normal OML an OpenVSP export is measured against, and the stations the export adds.

**Why this exists.** The decided FreeCAD construction (doc/design/oml.md section 3.3) measures
each loft control from a section's true normal, and OpenVSP cannot represent that exactly: it
reads the four side values against an imagined circle. The export therefore adds stations until
OpenVSP's surface is within a tolerance of FreeCAD's, and OQ-DES-OML12 asks how those stations
are made, counted and placed. This module is the half of that study that needs no OpenVSP: the
target surface, and the station layouts an export is built from. `measure_export.py` builds
them in OpenVSP and measures the gap. The results are doc/data/oml_export_stations.csv.

**Why the target is a closed form rather than a FreeCAD build.** With every control equal round
a station, the decided construction moves each straight side and each corner arc by the same
normal offset, so every section of a span is an exact rounded rectangle:

    half-width  hw(s) = H0 hw_i + H5 hw_j + b(s)      (half-height and corner radius likewise)
    center x    x(s)  = H0 x_i  + H5 x_j  + a(s)
    b(s) = H1 S_i l_i sin th_i + H2 K_i l_i cos th_i + H3 K_j l_j cos th_j + H4 S_j l_j sin th_j
    a(s) = H1 S_i l_i cos th_i - H2 K_i l_i sin th_i - H3 K_j l_j sin th_j + H4 S_j l_j cos th_j

with H the quintic Hermite basis, th the angle, S the strength, K the curvature and l the
station's scale (oml.md section 2.4, steps 4, 5 and 7). That is exact, so the measured gap is
OpenVSP's alone. It holds only for uniform controls: the authored tail, whose controls differ
by side, is not a rounded rectangle between stations. Reaching it needs the corner rule decided
by OQ-DES-OML11 (oml.md section 3.3, a quintic smoothstep across each corner), which this closed
form does not carry.

Lengths are meters (OpenVSP model units, fixed as meters by this project) and angles radians.
The section parameter `t` runs 0 to 4 from the right side's midpoint through the bottom at 1,
the left at 2 and the top at 3, as OpenVSP's does; y is right and z up.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import Enum

import numpy as np
import vsp_loft_replica as rp
from numpy.typing import NDArray

Vec = NDArray[np.float64]

AXIS = np.array([1.0, 0.0, 0.0])
UP = np.array([0.0, 0.0, 1.0])

# Where the target points, and an edit-curve export's arcs, put each corner arc within its
# quarter of t. Binary fractions, so a station's t values are exact in floating point.
ARC_START_FRACTION = 3 / 8
ARC_END_FRACTION = 5 / 8
# Below this a slew is zero, and the strength is the in-plane length alone.
SLEW_ZERO_RAD = 1e-12
# Each quarter of t's corner: the signs of its center's y and z, and where its arc starts.
# Every arc turns clockwise (seen from the front) by a quarter turn.
QUARTER_CORNERS = ((1, -1, 0.0), (-1, -1, -math.pi / 2), (-1, 1, math.pi), (1, 1, math.pi / 2))
QUARTER_TURN_RAD = math.pi / 2
# SpanProjector: the seed table's nodes in s and in t, the refinement's Gauss-Newton iterations,
# and its finite-difference step in s and t (both dimensionless parameters).
PROJECTION_S_NODES = 101
PROJECTION_T_NODES = 512
PROJECTION_ITERATIONS = 12
PROJECTION_STEP = 1e-6
# side_carried_mismatch and predicted_positions: points round a section (a multiple of four, so
# the side midpoints are among them), and nodes in s where the mismatch is tabulated.
MISMATCH_T_NODES = 128
MISMATCH_S_NODES = 201


class SectionKind(Enum):
    """The OpenVSP cross-section type a station is exported as."""

    POINT = "point"
    CIRCLE = "circle"
    ROUNDED_RECTANGLE = "rr"
    EDIT_CURVE = "edit"


class Derivatives(Enum):
    """Whether an added station's lengthwise derivatives are imposed or left to OpenVSP."""

    SET = "set"
    UNSET = "unset"


class Spacing(Enum):
    """Where a span's added stations sit in its parameter s.

    EVEN is evenly; COSINE crowds them toward the span's ends; INVERSE_COSINE, the inverse map,
    crowds them toward its middle; MIDSPAN is halfway between EVEN and INVERSE_COSINE. The export's
    error between stations is largest mid-span and vanishes at the definition's stations, which is
    why the last two exist.
    """

    EVEN = "even"
    COSINE = "cosine"
    INVERSE_COSINE = "inverse-cosine"
    MIDSPAN = "midspan"
    PREDICTED = "predicted"


def added_positions(added: int, spacing: Spacing) -> list[float]:
    """The s of each of `added` stations inside a span, in order, for the spacings that need no
    target. PREDICTED needs the span: see `predicted_positions`."""
    if spacing is Spacing.PREDICTED:
        raise ValueError("predicted spacing depends on the span; use predicted_positions")
    fractions = [k / (added + 1) for k in range(1, added + 1)]

    def inverse_cosine(f: float) -> float:
        return math.acos(1 - 2 * f) / math.pi

    if spacing is Spacing.EVEN:
        return fractions
    if spacing is Spacing.COSINE:
        return [(1 - math.cos(math.pi * f)) / 2 for f in fractions]
    if spacing is Spacing.INVERSE_COSINE:
        return [inverse_cosine(f) for f in fractions]
    return [(f + inverse_cosine(f)) / 2 for f in fractions]


class Side(Enum):
    """A section's four sides, by the prefix OpenVSP's control parameters carry."""

    RIGHT = "Right"
    BOTTOM = "Bottom"
    LEFT = "Left"
    TOP = "Top"


@dataclass(frozen=True, slots=True)
class SideGeometry:
    """A side midpoint's outward normal, its direction of increasing t, and what moves it."""

    normal: Vec
    increasing_t: Vec
    half_extent: str  # "half_width_m" or "half_height_m"


SIDE_GEOMETRY = {
    Side.RIGHT: SideGeometry(np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), "half_width_m"),
    Side.BOTTOM: SideGeometry(np.array([0, 0, -1.0]), np.array([0, -1.0, 0]), "half_height_m"),
    Side.LEFT: SideGeometry(np.array([0, -1.0, 0]), np.array([0, 0, 1.0]), "half_width_m"),
    Side.TOP: SideGeometry(np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), "half_height_m"),
}
# OpenVSP's slew sign per side, relative to a turn toward increasing t. Right and left were
# confirmed as a pair (the opposite pair doubled the tail's error); top and bottom are not
# exercised by any shape here, so theirs follow the pattern unconfirmed.
SLEW_SIGN = {Side.RIGHT: 1, Side.BOTTOM: -1, Side.LEFT: -1, Side.TOP: 1}


@dataclass(frozen=True, slots=True)
class Controls:
    """A station's loft controls on one side of it, equal round the section."""

    angle_rad: float
    strength: float
    curvature: float


@dataclass(frozen=True, slots=True)
class Station:
    """One station of a shape's definition. A circle has half-width = half-height = radius."""

    kind: SectionKind
    x_m: float
    z_m: float
    half_width_m: float
    half_height_m: float
    radius_m: float
    left: Controls
    right: Controls

    def extent(self) -> rp.StationExtent:
        return rp.StationExtent(
            np.array([self.x_m, 0.0, self.z_m]), self.half_width_m, self.half_height_m
        )


def _c(angle_deg: float, strength: float, curvature: float) -> Controls:
    """Controls as the .vsp3 states them, in degrees, converted here at the file's boundary."""
    return Controls(math.radians(angle_deg), strength, curvature)


# The committed nose (cad/modular_sUAS_nose_tail.vsp3, `Nose`) at U = 1. Transcribed, not read,
# so the study runs without the model; test_oml_station_study rebuilds it in OpenVSP and checks
# it against the model's own surface, which is what catches a drift between the two.
NOSE = (
    Station(SectionKind.POINT, 0.0, 0.0, 0.0, 0.0, 0.0, _c(90, 1.0, 0), _c(90, 1.0, 0)),
    Station(SectionKind.CIRCLE, 0.0, 0.0, 0.03, 0.03, 0.03, _c(90, 0.75, 0), _c(90, 0.75, 0)),
    Station(
        SectionKind.CIRCLE, 0.006, 0.0, 0.0425, 0.0425, 0.0425, _c(30, 1.25, -1), _c(30, 1.25, -1)
    ),
    Station(
        SectionKind.ROUNDED_RECTANGLE, 0.05, 0.0, 0.05, 0.05, 0.01, _c(0, 1.25, 0), _c(0, 1.25, 0)
    ),
    Station(
        SectionKind.ROUNDED_RECTANGLE, 0.1, 0.0, 0.05, 0.05, 0.01, _c(0, 1.0, 0), _c(-90, 1.0, 0)
    ),
    Station(SectionKind.POINT, 0.1, 0.0, 0.0, 0.0, 0.0, _c(-90, 1.0, 0), _c(-90, 1.0, 0)),
)
# The committed tail's stations, with station 2's controls made equal round the section
# (angle -12.5 deg, strength 3, curvature 0): the authored ones differ by side, which needs the
# corner rule (oml.md section 3.3) that the closed form above does not carry. A stand-in for the
# tail, not the tail.
TAIL_UNIFORM = (
    Station(SectionKind.POINT, 0.0, 0.0, 0.0, 0.0, 0.0, _c(90, 0.75, 0), _c(90, 0.75, 0)),
    Station(
        SectionKind.ROUNDED_RECTANGLE, 0.0, 0.0, 0.05, 0.05, 0.01, _c(90, 1.5, 0), _c(0, 1.5, 0)
    ),
    Station(
        SectionKind.ROUNDED_RECTANGLE,
        0.1,
        0.02,
        0.015,
        0.03,
        0.01,
        _c(-12.5, 3.0, 0),
        _c(-90, 3.0, 0),
    ),
    Station(SectionKind.POINT, 0.1, 0.02, 0.0, 0.0, 0.0, _c(-90, 0.75, 0), _c(-90, 0.75, 0)),
)
SHAPES = {"nose": NOSE, "tail": TAIL_UNIFORM}


def loft_scale_m(stations: tuple[Station, ...] | list[Station], i: int) -> float:
    """Station `i`'s scale among `stations`, by OpenVSP's rule."""
    neighbors = [stations[j].extent() for j in (i - 1, i + 1) if 0 <= j < len(stations)]
    return rp.loft_scale_m(stations[i].extent(), neighbors)


@dataclass(frozen=True, slots=True)
class Section:
    """A target section, or its derivative with respect to the span's parameter s."""

    x_m: float
    z_m: float
    half_width_m: float
    half_height_m: float
    radius_m: float


class TargetSpan:
    """The decided construction's span from station `i` to `i + 1`, in closed form."""

    def __init__(self, stations: tuple[Station, ...], i: int) -> None:
        self.start, self.end = stations[i], stations[i + 1]
        scale_start, scale_end = loft_scale_m(stations, i), loft_scale_m(stations, i + 1)
        # OpenVSP lofts the first station's one span from its left controls.
        leaving = self.start.right if i > 0 else self.start.left
        arriving = self.end.left
        sa, ca = math.sin(leaving.angle_rad), math.cos(leaving.angle_rad)
        sb, cb = math.sin(arriving.angle_rad), math.cos(arriving.angle_rad)
        d_start, e_start = leaving.strength * scale_start, leaving.curvature * scale_start
        d_end, e_end = arriving.strength * scale_end, arriving.curvature * scale_end
        # Coefficients of H0..H5 for the normal offset b(s) and the axial shift a(s).
        self._normal = np.array([0.0, d_start * sa, e_start * ca, e_end * cb, d_end * sb, 0.0])
        self._axial = np.array([0.0, d_start * ca, -e_start * sa, -e_end * sb, d_end * cb, 0.0])

    def section(self, s: float, order: int = 0) -> Section:
        h = rp.quintic_hermite_basis(s, order)
        normal, axial = float(h @ self._normal), float(h @ self._axial)

        def blend(start: float, end: float) -> float:
            return float(h[0] * start + h[5] * end)

        a, b = self.start, self.end
        return Section(
            x_m=blend(a.x_m, b.x_m) + axial,
            z_m=blend(a.z_m, b.z_m),
            half_width_m=blend(a.half_width_m, b.half_width_m) + normal,
            half_height_m=blend(a.half_height_m, b.half_height_m) + normal,
            radius_m=blend(a.radius_m, b.radius_m) + normal,
        )


def point_at_t(section: Section, t: float) -> tuple[Vec, bool]:
    """A target section's point at parameter `t`, and whether it lies on a corner arc.

    Each quarter of t runs half a side, the corner arc between ARC_START_FRACTION and
    ARC_END_FRACTION, then half the next side: linear along the sides, by angle round the arc.
    That is an edit-curve export's own parameterization, so for one the `t` is an exact seed for
    OpenVSP's local projection.
    """
    hw, hh, x, z = section.half_width_m, section.half_height_m, section.x_m, section.z_m
    r = max(section.radius_m, 0.0)
    q = int(t) % 4
    f = t - math.floor(t)
    mids = [(hw, 0.0), (0.0, -hh), (-hw, 0.0), (0.0, hh)]
    sy, sz, start = QUARTER_CORNERS[q]
    cy, cz = sy * (hw - r), sz * (hh - r)

    def arc(a: float) -> tuple[float, float]:
        return cy + r * math.cos(a), cz + r * math.sin(a)

    def lerp(p: tuple[float, float], q2: tuple[float, float], g: float) -> tuple[float, float]:
        return p[0] + (q2[0] - p[0]) * g, p[1] + (q2[1] - p[1]) * g

    if f < ARC_START_FRACTION:
        p, corner = lerp(mids[q], arc(start), f / ARC_START_FRACTION), False
    elif f <= ARC_END_FRACTION:
        g = (f - ARC_START_FRACTION) / (ARC_END_FRACTION - ARC_START_FRACTION)
        p, corner = arc(start - QUARTER_TURN_RAD * g), True
    else:
        g = (f - ARC_END_FRACTION) / (1 - ARC_END_FRACTION)
        p, corner = lerp(arc(start - QUARTER_TURN_RAD), mids[(q + 1) % 4], g), False
    return np.array([x, p[0], p[1] + z]), corner


class SpanProjector:
    """Distance from a point to a target span, by projection onto its closed form.

    **Why the projection is onto the target, not onto OpenVSP's surface.** Projecting target points
    onto OpenVSP's surface with its local projection, seeded from the target's parameters, overstated
    the nose's error with 2 edit-curve stations added nearly threefold (3.64 mm against 1.35 mm):
    the seed sat where the export's parameterization crowds, and the projection stopped at a farther
    local foot. Here every point is seeded from the nearest node of a dense table over the whole span
    and then refined, so no seed can be far from the foot.
    """

    def __init__(self, span: TargetSpan) -> None:
        self.span = span
        self._s = np.linspace(0.0, 1.0, PROJECTION_S_NODES)
        self._t = np.arange(PROJECTION_T_NODES) * rp.T_PERIOD / PROJECTION_T_NODES
        self._table = np.array(
            [[point_at_t(span.section(float(s)), float(t))[0] for t in self._t] for s in self._s]
        )

    def _at(self, s: float, t: float) -> Vec:
        return point_at_t(self.span.section(s), t % rp.T_PERIOD)[0]

    def distance_m(self, point: Vec) -> tuple[float, bool]:
        """The point's distance to the span, and whether its foot lies on a corner arc."""
        gaps = np.linalg.norm(self._table - point, axis=2)
        i, j = np.unravel_index(int(np.argmin(gaps)), gaps.shape)
        s, t = float(self._s[i]), float(self._t[j])
        best = (float(gaps[i, j]), s, t)
        h = PROJECTION_STEP
        for _ in range(PROJECTION_ITERATIONS):
            gap = self._at(s, t) - point
            lo, hi = max(s - h, 0.0), min(s + h, 1.0)
            along_s = (self._at(hi, t) - self._at(lo, t)) / (hi - lo)
            along_t = (self._at(s, t + h) - self._at(s, t - h)) / (2 * h)
            ds, dt = np.linalg.lstsq(np.column_stack([along_s, along_t]), -gap, rcond=None)[0]
            s, t = min(max(s + float(ds), 0.0), 1.0), t + float(dt)
            d = float(np.linalg.norm(self._at(s, t) - point))
            if d < best[0]:
                best = (d, s, t)
        d, s, t = best
        return d, point_at_t(self.span.section(s), t % rp.T_PERIOD)[1]


def normal_at_t(section: Section, t: float) -> Vec:
    """A target section's outward unit normal at `t`, in its plane as (y, z)."""
    q = int(t) % 4
    f = t - math.floor(t)
    if f < ARC_START_FRACTION:
        return SIDE_GEOMETRY[list(Side)[q]].normal[1:]
    if f > ARC_END_FRACTION:
        return SIDE_GEOMETRY[list(Side)[(q + 1) % 4]].normal[1:]
    start = QUARTER_CORNERS[q][2]
    g = (f - ARC_START_FRACTION) / (ARC_END_FRACTION - ARC_START_FRACTION)
    a = start - QUARTER_TURN_RAD * g
    return np.array([math.cos(a), math.sin(a)])


def side_carried_mismatch(span: TargetSpan, s: float) -> float:
    """How far the target's outward speed round the section at `s` departs from what four side
    values carry, in m per unit of s.

    **Why this predicts the export's error.** An added station sets its derivatives exactly at its
    four side midpoints, and OpenVSP spreads them round the section by a periodic spline. Where the
    target's sections change shape, as a circle squares up, the corners move outward faster than
    the sides, and the spline cannot follow. At the definition's own stations the blending's slopes
    vanish and this is zero. Measured on the nose and tail spans with 8 stations added evenly, each
    gap's largest error was 0.10 to 0.16 times its width in s times this quantity's largest value in
    it, on both spans.
    """
    h = PROJECTION_STEP
    lo, hi = max(s - h, 0.0), min(s + h, 1.0)
    before, after, here = span.section(lo), span.section(hi), span.section(s)
    ts = np.arange(MISMATCH_T_NODES) * rp.T_PERIOD / MISMATCH_T_NODES
    speeds = np.array(
        [
            float(
                ((point_at_t(after, t)[0] - point_at_t(before, t)[0]) / (hi - lo))[1:]
                @ normal_at_t(here, t)
            )
            for t in (float(x) for x in ts)
        ]
    )
    per_quarter = MISMATCH_T_NODES // int(rp.T_PERIOD)
    sides = speeds[::per_quarter]
    spread = rp.periodic_spline(
        np.arange(int(rp.T_PERIOD) + 1, dtype=float), np.append(sides, sides[0])
    )
    return float(max(abs(v - float(spread(float(t)))) for v, t in zip(speeds, ts, strict=True)))


def predicted_positions(span: TargetSpan, added: int) -> list[float]:
    """The s of `added` stations that give every gap of the span the same predicted error.

    A gap's predicted error is its width in s times the largest `side_carried_mismatch` in it
    (see that function for the evidence). The gaps are found by the smallest common bound that
    `added + 1` gaps can meet, by bisection on the bound and, within it, on each gap's end.
    """
    grid = np.linspace(0.0, 1.0, MISMATCH_S_NODES)
    mismatch = np.array([side_carried_mismatch(span, float(s)) for s in grid])

    def cost(a: float, b: float) -> float:
        inside = mismatch[(grid > a) & (grid < b)]
        ends = np.interp([a, b], grid, mismatch)
        return (b - a) * float(max(ends.max(), inside.max() if inside.size else 0.0))

    def gaps(bound: float) -> list[float]:
        edges = [0.0]
        while edges[-1] < 1.0 and len(edges) <= added + 1:
            a = edges[-1]
            if cost(a, 1.0) <= bound:
                edges.append(1.0)
                break
            lo, hi = a, 1.0
            for _ in range(PROJECTION_ITERATIONS * 4):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if cost(a, mid) <= bound else (lo, mid)
            edges.append(lo)
        return edges

    lo, hi = 0.0, cost(0.0, 1.0)
    for _ in range(PROJECTION_ITERATIONS * 4):
        mid = (lo + hi) / 2
        edges = gaps(mid)
        lo, hi = (lo, mid) if edges[-1] == 1.0 and len(edges) <= added + 2 else (mid, hi)
    edges = gaps(hi)
    inner = edges[1:-1]
    # A bound met by fewer gaps leaves stations over; split the widest gaps until all are used.
    while len(inner) < added:
        full = [0.0, *inner, 1.0]
        k = max(range(len(full) - 1), key=lambda i: cost(full[i], full[i + 1]))
        inner = sorted([*inner, (full[k] + full[k + 1]) / 2])
    return inner


def edit_curve(
    half_width_m: float, half_height_m: float, radius_m: float
) -> tuple[list[float], list[tuple[float, float]]]:
    """A rounded rectangle as a closed cubic edit curve, with its arc ends at fixed t.

    Per quarter, from the right side's midpoint clockwise: half a side, the corner arc as two
    cubic halves, half the next side, with the arc ends at q + ARC_START_FRACTION and
    q + ARC_END_FRACTION on every station. Returns the edit curve's parameter (t / 4, in [0, 1])
    and its control points in the section plane (y right, z up), centered on the section.
    """
    hw, hh, r = half_width_m, half_height_m, radius_m
    mids = [(hw, 0.0), (0.0, -hh), (-hw, 0.0), (0.0, hh)]
    half_turn = QUARTER_TURN_RAD / 2  # each arc is drawn as two cubic halves
    handle = rp.BEZIER_CIRCLE_CONST * math.tan(half_turn / 4) * r
    points: list[tuple[float, float]] = []
    ts: list[float] = []

    def line(a: tuple[float, float], b: tuple[float, float], t0: float, t1: float) -> None:
        for f in (0.0, 1 / 3, 2 / 3):
            points.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            ts.append(t0 + (t1 - t0) * f)

    for q, (sy, sz, start) in enumerate(QUARTER_CORNERS):
        cy, cz = sy * (hw - r), sz * (hh - r)

        def on_arc(a: float, cy: float = cy, cz: float = cz) -> tuple[float, float]:
            return cy + r * math.cos(a), cz + r * math.sin(a)

        def clockwise(a: float) -> tuple[float, float]:
            return math.sin(a), -math.cos(a)

        mid, end = start - half_turn, start - QUARTER_TURN_RAD
        t_mid = q + (ARC_START_FRACTION + ARC_END_FRACTION) / 2
        line(mids[q], on_arc(start), q, q + ARC_START_FRACTION)
        for a0, a1, t0, t1 in (
            (start, mid, q + ARC_START_FRACTION, t_mid),
            (mid, end, t_mid, q + ARC_END_FRACTION),
        ):
            p0, p3, d0, d3 = on_arc(a0), on_arc(a1), clockwise(a0), clockwise(a1)
            points += [
                p0,
                (p0[0] + handle * d0[0], p0[1] + handle * d0[1]),
                (p3[0] - handle * d3[0], p3[1] - handle * d3[1]),
            ]
            ts += [t0, t0 + (t1 - t0) / 3, t0 + 2 * (t1 - t0) / 3]
        line(on_arc(end), mids[(q + 1) % 4], q + ARC_END_FRACTION, q + 1)
    points.append(points[0])
    ts.append(rp.T_PERIOD)
    return [t / rp.T_PERIOD for t in ts], points


@dataclass(frozen=True, slots=True)
class SideControls:
    """One side's controls as OpenVSP takes them at one station."""

    angle_rad: float
    slew_rad: float
    strength: float
    curvature: float


def side_controls(
    first: Vec, second: Vec, side: Side, scale_m: float, slew_sign: int
) -> SideControls:
    """OpenVSP's controls at a side midpoint that reproduce the target's derivatives there.

    `first` and `second` are the target's first and second derivatives at the midpoint, per unit
    of the export span's own parameter. At a side midpoint the true normal and OpenVSP's imagined
    circle agree, so these are exact there; between the midpoints OpenVSP interpolates them, and
    that, round the corners, is the error being measured.
    """
    geo = SIDE_GEOMETRY[side]
    dp, dn, dc = first @ AXIS, first @ geo.normal, first @ geo.increasing_t
    angle = math.atan2(dn, dp)
    slew = math.atan2(dc, math.hypot(dp, dn))
    in_plane = math.hypot(dp, dn)
    strength = (in_plane if abs(slew) <= SLEW_ZERO_RAD else float(np.linalg.norm(first))) / scale_m
    across = math.cos(angle) * geo.normal - math.sin(angle) * AXIS
    return SideControls(angle, slew * slew_sign, strength, float(second @ across) / scale_m)


def _midpoint_derivative(d: Section, side: Side) -> Vec:
    geo = SIDE_GEOMETRY[side]
    return d.x_m * AXIS + getattr(d, geo.half_extent) * geo.normal + d.z_m * UP


@dataclass(frozen=True, slots=True)
class ExportStation:
    """A station of the export: its section, and each side's controls, or None where unset."""

    kind: SectionKind
    x_m: float
    z_m: float
    half_width_m: float
    half_height_m: float
    radius_m: float
    continuity: int
    left: dict[Side, SideControls] | None
    right: dict[Side, SideControls] | None


@dataclass(frozen=True, slots=True)
class _Row:
    span: int
    s: float
    defined: bool  # one of the definition's own stations
    index: int  # the definition station it is, when defined
    section: Section
    kind: SectionKind


@dataclass(frozen=True, slots=True)
class Layout:
    """An export's stations, the target spans, which of them close to a point, and the export
    station each span starts at (with the last station appended, so span i is starts[i] to
    starts[i + 1])."""

    stations: list[ExportStation]
    spans: list[TargetSpan]
    closes: list[bool]
    starts: list[int]


def layout(
    shape: tuple[Station, ...],
    added: int,
    derivatives: Derivatives,
    sections: SectionKind = SectionKind.ROUNDED_RECTANGLE,
    slew_sign: dict[Side, int] | None = None,
    spacing: Spacing = Spacing.EVEN,
) -> Layout:
    """The export of `shape` with `added` stations in each span, placed in its parameter s by
    `spacing`.

    Spans that close to a point get none, and keep the definition's own controls rescaled to
    the export's scale: they are already exact. `sections` is ROUNDED_RECTANGLE (definition
    circles stay circles) or EDIT_CURVE (every non-point station). With Derivatives.UNSET the
    added stations' controls are left to OpenVSP's C2 continuity solve.
    """
    if sections not in (SectionKind.ROUNDED_RECTANGLE, SectionKind.EDIT_CURVE):
        raise ValueError(f"sections must be a rounded rectangle or an edit curve, not {sections}")
    signs = SLEW_SIGN if slew_sign is None else slew_sign
    spans = [TargetSpan(shape, i) for i in range(len(shape) - 1)]
    closes = [
        SectionKind.POINT in (shape[i].kind, shape[i + 1].kind) for i in range(len(shape) - 1)
    ]

    rows: list[_Row] = []
    placements: list[tuple[int, float]] = []
    for i in range(len(spans)):
        placements.append((i, 0.0))
        if not closes[i]:
            positions = (
                predicted_positions(spans[i], added)
                if spacing is Spacing.PREDICTED
                else added_positions(added, spacing)
            )
            placements += [(i, s) for s in positions]
    placements.append((len(spans) - 1, 1.0))
    for span, s in placements:
        defined = s in (0.0, 1.0)
        index = span if s == 0.0 else span + 1
        kind = shape[index].kind if defined else SectionKind.ROUNDED_RECTANGLE
        if sections is SectionKind.EDIT_CURVE and kind is not SectionKind.POINT:
            kind = SectionKind.EDIT_CURVE
        sec = spans[span].section(s)
        hw, hh = max(sec.half_width_m, 0.0), max(sec.half_height_m, 0.0)
        sec = replace(
            sec, half_width_m=hw, half_height_m=hh, radius_m=min(max(sec.radius_m, 0.0), hw, hh)
        )
        rows.append(_Row(span, s, defined, index, sec, kind))

    extents = [
        rp.StationExtent(
            np.array([r.section.x_m, 0.0, r.section.z_m]),
            r.section.half_width_m,
            r.section.half_height_m,
        )
        for r in rows
    ]
    out: list[ExportStation] = []
    last = len(rows) - 1
    for k, row in enumerate(rows):
        scale = rp.loft_scale_m(extents[k], [extents[j] for j in (k - 1, k + 1) if 0 <= j <= last])
        imposed = derivatives is Derivatives.SET or row.defined
        by_side: dict[str, dict[Side, SideControls] | None] = {}
        for which in ("left", "right"):
            if not imposed or (which == "left" and k == 0) or (which == "right" and k == last):
                by_side[which] = None
                continue
            # The span this side lofts into, this station's s in it, and the export's step in s.
            if which == "right":
                span, s0 = (row.span, row.s) if row.s < 1.0 else (row.span + 1, 0.0)
                nxt = rows[k + 1]
                step = (nxt.s if nxt.span == span else 1.0) - s0
            else:
                span, s0 = (row.span, row.s) if row.s > 0.0 else (row.span - 1, 1.0)
                prv = rows[k - 1]
                step = s0 - (prv.s if prv.span == span else 0.0)
            if closes[span]:
                st = shape[row.index]
                c = st.left if which == "left" or row.index == 0 else st.right
                own = loft_scale_m(shape, row.index)
                by_side[which] = {
                    side: SideControls(
                        c.angle_rad, 0.0, c.strength * own / scale, c.curvature * own / scale
                    )
                    for side in Side
                }
                continue
            d1, d2 = spans[span].section(s0, 1), spans[span].section(s0, 2)
            by_side[which] = {
                side: side_controls(
                    _midpoint_derivative(d1, side) * step,
                    _midpoint_derivative(d2, side) * step**2,
                    side,
                    scale,
                    signs[side],
                )
                for side in Side
            }
        sec = row.section
        out.append(
            ExportStation(
                kind=row.kind,
                x_m=sec.x_m,
                z_m=sec.z_m,
                half_width_m=sec.half_width_m,
                half_height_m=sec.half_height_m,
                radius_m=sec.radius_m,
                continuity=0 if imposed else 2,
                left=by_side["left"],
                right=by_side["right"],
            )
        )
    starts = [k for k, row in enumerate(rows) if row.s == 0.0] + [last]
    return Layout(out, spans, closes, starts)
