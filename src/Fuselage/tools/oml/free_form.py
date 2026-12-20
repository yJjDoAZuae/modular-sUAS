"""What the loft needs of a section in a span that touches a free-form station (oml.md section 3.3;
oml_loft.md sections 3.4, 4.3 and 4.5).

Such a span is laid out in OpenVSP's section parameter t, which counts quarters of a turn from the
middle of the right side. Here are each section's segments with their stretches of t (a free-form
section by its definition's labels, a rounded rectangle and a circle as OpenVSP lays them out), the
quintic speed that stands in for a cubic segment's own where a control is measured from its normal,
and the section's sharp points. Nothing here knows of spans or lengthwise derivatives: the loft
(`oml.loft`) cuts the segments and builds the patches. Everything is SI.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import definition as od
from oml import own_parameter
from oml import sections as sec

Vec = NDArray[np.float64]

#: Two sections' boundaries this close in t are one boundary: labels typed or stored to eight digits
#: of the same point, some 1e-8 m apart on a section 0.1 m across. Nothing is moved by it; the two
#: points are joined.
SAME_T = 1e-7
#: OpenVSP's limits on where a rounded rectangle's corner falls in its quarter of t where it goes by
#: length (`CreateRoundedRectangle`).
CORNER_FRACTION = (0.001, 0.999)
#: A segment this short, as a fraction of the section's size, has no length: a circle's side.
NO_LENGTH = 1e-12


#: Each side's outward direction in (y, z), in the order a section meets them.
SIDES = np.array([[1.0, 0.0], [0.0, -1.0], [-1.0, 0.0], [0.0, 1.0]])


class FreeFormRefused(ValueError):
    """A section the layout in t, or a control measured from its normal, cannot take."""


@dataclass(frozen=True, slots=True)
class Stretch:
    """One segment of a section with the t of its two ends. `corner` is set on the halves of a
    rounded rectangle's corner: the part of the corner's turn the half covers, and the whole turn,
    by which the controls' spread across the corner is found. `quarter` is the one it lies in.
    `by_length` says its t runs evenly in its length, as a superellipse's and an airfoil's do in
    OpenVSP."""

    segment: sec.Segment
    t0: float
    t1: float
    quarter: int
    corner: tuple[float, float, float] | None = None
    by_length: bool = False


# --------------------------------------------------------------------------- the layout in t


def _half_arc(arc: sec.Arc, half: int) -> sec.Arc:
    turn = arc.turn_rad / 2
    start = arc.start_angle_rad + half * turn
    middle = start + turn / 2
    vertex = arc.center + arc.radius_m / math.cos(turn / 2) * np.array(
        [math.cos(middle), math.sin(middle)]
    )
    return sec.Arc(arc.center, arc.radius_m, start, turn, vertex)


def _rounded_rectangle(rr: od.RoundedRectangle, section: sec.Section) -> list[Stretch]:
    """OpenVSP's layout: the rectangle without its rounding has each side's middle at a whole t and
    each corner at the middle of its quarter, or, without `key_corner`, at the fraction of the
    quarter's length; each corner's arc takes the t of the lengths it cuts off, in two halves that
    meet at the corner's own t."""
    points = sec.polygon(rr)
    # A square corner's piece of zero length takes no t: the corner is a boundary.
    segments = iter(
        [g for g in section.segments if not (isinstance(g, sec.Arc) and g.radius_m == 0.0)]
    )
    size = max(rr.width_m, rr.height_m)
    out: list[Stretch] = []
    for q in range(4):
        before, vertex, after = points[2 * q], points[2 * q + 1], points[(2 * q + 2) % 8]
        first, second = (float(np.linalg.norm(x - vertex)) for x in (before, after))
        share = 0.5 if rr.key_corner else first / (first + second)
        corner_t = q + (
            0.5 if rr.key_corner else min(max(share, CORNER_FRACTION[0]), CORNER_FRACTION[1])
        )
        into = next(segments)
        arc = next(segments) if rr.corner_radius_m[sec.CORNER_ORDER[q]] > 0.0 else None
        out_of = next(segments)
        start = q + (corner_t - q) * into.length_m / first
        end = q + 1 - (q + 1 - corner_t) * out_of.length_m / second
        if into.length_m > NO_LENGTH * size:
            out.append(Stretch(into, float(q), start, q))
        else:
            start = float(q)
        if out_of.length_m <= NO_LENGTH * size:
            end = float(q + 1)
        if isinstance(arc, sec.Arc):
            out.append(Stretch(_half_arc(arc, 0), start, corner_t, q, (0.0, 0.5, arc.turn_rad)))
            out.append(Stretch(_half_arc(arc, 1), corner_t, end, q, (0.5, 1.0, arc.turn_rad)))
        if out_of.length_m > NO_LENGTH * size:
            out.append(Stretch(out_of, end, float(q + 1), (q + 1) % 4))
    return out


def _airfoil(section: sec.Section) -> list[Stretch]:
    """OpenVSP's layout: each half of a blunt trailing edge takes `sec.EDGE_T`, and the rest of each
    surface runs evenly in its length. Its quarters meet where that comes to t = 1 and 3."""
    edge = sec.EDGE_T if sec.has_blunt_edge(section) else 0.0
    out = []
    for q, quarter in enumerate(section.quarters()):
        lengths = np.array([g.length_m for g, *_ in quarter])
        start, end = float(q), float(q + 1)
        held: dict[int, tuple[float, float]] = {}
        if edge and q in (0, 3):
            k = 0 if q == 0 else len(quarter) - 1
            held[k] = (start, start + edge) if q == 0 else (end - edge, end)
            start, end = (held[k][1], end) if q == 0 else (start, held[k][0])
            lengths[k] = 0.0
        at = start + (end - start) * np.concatenate([[0.0], np.cumsum(lengths)]) / lengths.sum()
        at[-1] = end
        for k, (g, *_) in enumerate(quarter):
            t0, t1 = held.get(k, (float(at[k]), float(at[k + 1])))
            out.append(Stretch(g, t0, t1, q, by_length=True))
    return out


def stretches(station: od.Station, section: sec.Section) -> list[Stretch]:
    """The section's segments in order, each with its stretch of t, covering 0 to 4. A point's
    section is its unit circle, laid out as a circle's, and an ellipse's t runs evenly in the angle
    of the circle it is stretched from, as OpenVSP's does."""
    s = station.section
    if isinstance(s, od.Ellipse):
        return [Stretch(g, float(q), float(q + 1), q) for q, g in enumerate(section.segments)]
    if isinstance(s, od.SuperEllipse):
        return [
            Stretch(g, float(q), float(q + 1), q, by_length=True)
            for q, g in enumerate(section.segments)
        ]
    if isinstance(s, od.Airfoil) and not isinstance(s, od.LABELED):
        return _airfoil(section)
    if isinstance(s, od.Circle | od.Point):
        arcs = [g for g in section.segments if isinstance(g, sec.Arc)]
        return [Stretch(g, float(q), float(q + 1), q) for q, g in enumerate(arcs)]
    if isinstance(s, od.RoundedRectangle):
        return _rounded_rectangle(s, section)
    if not isinstance(s, od.LABELED):
        raise FreeFormRefused(
            f"station {station.name!r}: how a {od.TYPE_NAMES[type(s)]} is laid out in OpenVSP's "
            "section parameter is not decided (oml.md section 3.3)"
        )
    labels = [*sec.labels(s), od.T_PERIOD]
    return [
        Stretch(g, a, b, round((a + b) / 2) % 4)
        for g, a, b in zip(section.segments, labels[:-1], labels[1:], strict=True)
    ]


def boundaries(stations: Sequence[Sequence[Stretch]]) -> list[float]:
    """Every boundary in t any of the stations has, in order, those within `SAME_T` of one another
    taken as one."""
    out: list[float] = []
    for t in sorted({t for station in stations for g in station for t in (g.t0, g.t1)}):
        if not out or t - out[-1] > SAME_T:
            out.append(t)
    out[-1] = od.T_PERIOD
    return out


@dataclass(frozen=True, slots=True)
class Part:
    """The part of a stretch between two neighboring boundaries, as fractions of its stretch of t."""

    stretch: Stretch
    f0: float
    f1: float


def cut(station: od.Station, own: Sequence[Stretch], at: Sequence[float]) -> list[Part]:
    """The station's segments cut at every boundary in `at`: one part for each interval between two.
    Refused, naming the station, where two of its own boundaries are taken as one, since the segment
    between them would be lost."""
    out = []
    k = 0
    for a, b in zip(at, at[1:], strict=False):
        while k < len(own) and own[k].t1 <= a + SAME_T:
            k += 1
        g = own[k]
        if g.t0 > b - SAME_T:
            raise AssertionError(f"station {station.name!r}: no segment from t = {a} to {b}")
        span = g.t1 - g.t0
        f0 = 0.0 if a - g.t0 <= SAME_T else (a - g.t0) / span
        f1 = 1.0 if g.t1 - b <= SAME_T else (b - g.t0) / span
        out.append(Part(g, f0, f1))
    if len({id(p.stretch) for p in out}) != len(own):
        raise FreeFormRefused(
            f"station {station.name!r}: two of its points are within {SAME_T:g} of each other in "
            "the section parameter t, too close to be told apart"
        )
    return out


# ---------------------------------------------------------------- the quintic standing in for speed


def quintic_speed(bezier: sec.Bezier, name: str) -> Vec:
    """The Bernstein coefficients of the quintic equal to the cubic segment's speed and to its first
    and second derivatives at both ends (oml_loft.md section 3.4), by which its outward direction is
    divided. Refused, naming the station, where the segment's speed is zero at an end, so that it has
    no such derivatives, and where the quintic is not positive everywhere."""
    d1 = 3 * np.diff(bezier.poles, axis=0)
    d2 = 2 * np.diff(d1, axis=0)
    d3 = d2[1] - d2[0]
    ends = []
    for first, second in ((d1[0], d2[0]), (d1[2], d2[1])):
        speed = float(np.linalg.norm(first))
        if speed == 0.0:
            raise FreeFormRefused(
                f"station {name!r}: a free-form segment has a handle of zero length, so it has no "
                "speed there to measure a control's outward direction by"
            )
        rate = float(first @ second) / speed
        ends.append((speed, rate, float(second @ second + first @ d3 - rate**2) / speed))
    (s0, r0, a0), (s1, r1, a1) = ends
    out = np.array(
        [s0, s0 + r0 / 5, s0 + 2 * r0 / 5 + a0 / 20, s1 - 2 * r1 / 5 + a1 / 20, s1 - r1 / 5, s1]
    )
    if _least(out) <= 0.0:
        raise FreeFormRefused(
            f"station {name!r}: the quintic standing in for a free-form segment's speed is not "
            "positive everywhere on it, so a control has no outward direction there (oml.md "
            "section 3.3)"
        )
    return out


def _least(c: Vec) -> float:
    """The least value on [0, 1] of the polynomial with these Bernstein coefficients: exact from them
    where they are all positive, else at an end or where its derivative is zero."""
    if c.min() > 0.0:
        return float(c.min())
    n = len(c) - 1
    power = np.zeros(n + 1)
    for i, b in enumerate(c):
        for j in range(n - i + 1):
            power[i + j] += b * math.comb(n, i) * math.comb(n - i, j) * (-1) ** j
    p = np.polynomial.Polynomial(power)
    roots = np.asarray(p.deriv().roots(), complex)
    at = [float(r.real) for r in roots if abs(r.imag) < 1e-9 and 0.0 < r.real < 1.0]
    return float(min(p(t) for t in (0.0, 1.0, *at)))


# ----------------------------------------------------------------------------- sharp points


def end_direction(g: sec.Segment, end: int) -> Vec:
    """The unit direction the section runs in at the segment's start (0) or end (1). A cubic whose
    handle there has zero length takes the direction to the next control point that differs."""
    if isinstance(g, sec.Bezier):
        poles = g.poles if end == 0 else g.poles[::-1]
        for p in poles[1:]:
            d = p - poles[0]
            if np.any(d):
                return (d if end == 0 else -d) / np.linalg.norm(d)
    return g.tangent(float(end))


@dataclass(frozen=True, slots=True)
class Added:
    """What a segment beside a sharp point adds to a station's derivative along the body, along the
    segment's own direction: linear in its parameter from `at[0]` to `at[1]`, each as multiples of
    the derivative's part along the normal and its part along the outline."""

    segment: sec.Segment
    normal: tuple[float, float]
    outline: tuple[float, float]


def additions(section: sec.Section, name: str) -> tuple[Added, ...]:
    """What each segment beside a sharp point adds where the same controls hold all the way around
    (oml_loft.md section 4.5). At the point both sides take the one vector whose part along each
    side's normal is the controls', s: s (n_A + n_B) / (1 + n_A . n_B). Straight segments in one line
    are one side, along which the part added is linear in length. Refused, naming the point: a cusp,
    whose two sides' normals are opposite."""
    # A straight side of zero length is a circle's; a corner piece of radius zero stands for a
    # sharp point, which here is the point itself.
    segs = [
        g for g in section.segments if not (isinstance(g, sec.Line | sec.Arc) and g.length_m == 0.0)
    ]
    n = len(segs)
    at: dict[tuple[int, int], tuple[float, float]] = {}
    straight = [False] * n
    for k, g in enumerate(segs):
        nxt = segs[(k + 1) % n]
        a, b = end_direction(g, 1), end_direction(nxt, 0)
        if own_parameter.smooth(a, b):
            straight[k] = isinstance(g, sec.Line) and isinstance(nxt, sec.Line)
            continue
        if own_parameter.smooth(a, -b):
            p = g.point(1.0)
            raise FreeFormRefused(
                f"station {name!r}: its point at ({p[0]:.6g}, {p[1]:.6g}) m is a cusp, whose two "
                "sides leave it in one direction, so no one direction along the body lies in both "
                "(OQ-DES-OML75)"
            )
        normals = np.array([[-a[1], a[0]], [-b[1], b[0]]])
        shared = normals.sum(axis=0) / (1.0 + float(a @ b))
        at[k, 1] = (float(shared @ a), -1.0)
        at[(k + 1) % n, 0] = (float(shared @ b), -1.0)
    if not at:
        return ()
    still = (0.0, 0.0)
    out = []
    first = next(k for k in range(n) if not straight[k - 1])
    k = first
    while k < first + n:
        side = [k % n]
        while straight[side[-1]] and len(side) < n:
            side.append((side[-1] + 1) % n)
        k += len(side)
        start, end = at.get((side[0], 0), still), at.get((side[-1], 1), still)
        if start == end == still:
            continue
        lengths = np.array([segs[j].length_m for j in side])
        reached = np.concatenate([[0.0], np.cumsum(lengths) / lengths.sum()])
        normal, outline = (
            [s + (e - s) * r for r in reached] for s, e in zip(start, end, strict=True)
        )
        for i, j in enumerate(side):
            out.append(Added(segs[j], (normal[i], normal[i + 1]), (outline[i], outline[i + 1])))
    return tuple(out)


def middle(station: od.Station, section: sec.Section, quarter: int) -> tuple[Vec, Vec, Vec]:
    """The section's point where t = `quarter`, the middle of that side, with the direction a control
    there is measured from and the way the section runs: at a sharp point, the one its two sides
    share, and none along the section."""
    s = station.section
    if isinstance(s, od.RoundedRectangle):
        points = sec.polygon(s)
        along = points[2 * quarter + 1] - points[2 * quarter]
        along = along / np.linalg.norm(along)
        return points[2 * quarter], np.array([-along[1], along[0]]), along
    if not isinstance(s, od.FreeForm | od.SuperEllipse | od.Airfoil):
        if isinstance(s, od.Circle):
            size = (s.diameter_m, s.diameter_m)
        elif isinstance(s, od.Ellipse | od.SpiralRoundedRectangle):
            size = (s.width_m, s.height_m)
        else:
            raise TypeError(f"a {type(s).__name__} has no sides")
        out, along = SIDES[quarter], SIDES[(quarter + 1) % 4]
        return out * np.array(size) / 2, out, along
    own = stretches(station, section)
    k = next(i for i, x in enumerate(own) if x.t0 - SAME_T <= quarter < x.t1 - SAME_T)
    x = own[k]
    if quarter - x.t0 > SAME_T:
        f = (quarter - x.t0) / (x.t1 - x.t0)
        return x.segment.point(f), x.segment.normal(f), x.segment.tangent(f)
    a, b = end_direction(own[k - 1].segment, 1), end_direction(x.segment, 0)
    if own_parameter.smooth(a, b):
        return x.segment.point(0.0), np.array([-b[1], b[0]]), b
    normals = np.array([[-a[1], a[0]], [-b[1], b[0]]])
    return x.segment.point(0.0), normals.sum(axis=0) / (1.0 + float(a @ b)), np.zeros(2)
