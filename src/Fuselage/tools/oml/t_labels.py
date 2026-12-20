"""Writing a free-form station's `t` labels from its neighbors (oml.md section 3.3; oml_loft.md
section 4.4; IP-OML-62).

The loft joins a free-form station to its neighbor at equal t, so the labels decide which points are
joined. This gives each knot the neighbor's t at the point whose outward normal points the same way
(rule G), side to side and corner to corner; where that names no point for some knot, the whole
station is labeled by the fraction of each quarter's length instead (rule L), and the result says
so. No point moves. A station between two neighbors takes a weight between the labels each calls
for. Everything is SI.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from oml import approximate as ap
from oml import definition as od
from oml import free_form as ff
from oml import sections as sec

#: Directions this close, in radians, are one: those of a side whose ends are written to eight
#: digits, a tenth of a section apart.
SAME_DIRECTION_RAD = 1e-6
#: Pieces a curved segment's turn is summed over, so that none turns half a turn or more.
TURN_PIECES = 4
#: Halvings of a segment's parameter when a point is found on it: to the last digit.
HALVINGS = 60


class LabelsRefused(ValueError):
    """Labels that cannot be written, naming the station."""


class _NoRuleG(Exception):
    """Rule G names no point for some knot, or not in order: why."""


@dataclass(frozen=True, slots=True)
class Labeled:
    """The segment with the station labeled, the station, its new `t` once around, and what the tool
    has to say of it."""

    segment: od.Segment
    station: od.Station
    t: tuple[float, ...]
    notes: tuple[str, ...]


# ------------------------------------------------------------------- a section by its normals


@dataclass(frozen=True, slots=True)
class _Edge:
    """One segment of a section: its stretch of t, its length from the section's start to its ends,
    and the angle its outward normal turns through, rising the way the section runs. `by_length` is
    the stretch's: its t runs evenly in its length, not in its segment's own parameter."""

    segment: sec.Segment
    t: tuple[float, float]
    s: tuple[float, float]
    beta: tuple[float, float]
    straight: bool
    by_length: bool

    def t_at(self, fraction: float) -> float:
        """The t at a fraction of the segment's own parameter."""
        if self.by_length:
            fraction = _length_to(self.segment, fraction) / self.segment.length_m
        return self.t[0] + fraction * (self.t[1] - self.t[0])


@dataclass(frozen=True, slots=True)
class _Straight:
    """Edges in one line."""

    beta: float
    t: tuple[float, float]
    s: tuple[float, float]


@dataclass(frozen=True, slots=True)
class _Outline:
    """A convex section once around. `turn[k]` is the normal's angle just before and after the start
    of edge k, two angles only at a sharp point."""

    edges: tuple[_Edge, ...]
    turn: tuple[tuple[float, float], ...]
    straights: tuple[_Straight, ...]
    length_m: float


def _turn(a: np.ndarray, b: np.ndarray) -> float:
    """The angle from one direction to another, positive the way a section turns."""
    return -math.atan2(float(a[0] * b[1] - a[1] * b[0]), float(a @ b))


def _is_straight(g: sec.Segment) -> bool:
    if isinstance(g, sec.Line):
        return True
    if not isinstance(g, sec.Bezier):
        return False
    chord = g.poles[3] - g.poles[0]
    legs = [d for d in np.diff(g.poles, axis=0) if np.any(d)]
    return bool(np.any(chord)) and all(abs(_turn(chord, d)) <= SAME_DIRECTION_RAD for d in legs)


def _edge_turn(g: sec.Segment) -> float:
    """The angle a curved segment's normal turns through; refused where it turns back."""
    if isinstance(g, sec.Arc):
        return abs(g.turn_rad)
    if isinstance(g, sec.EllipseArc):
        return _turn(ff.end_direction(g, 0), ff.end_direction(g, 1))
    if isinstance(g, sec.Spline):
        # Where the formula is nearly straight, its fit may bend either way by as little as the fit's
        # own checks leave uncounted.
        bent = [g.curvature(float(f)) for f in (g.knots[1:] + g.knots[:-1]) / 2]
        if min(bent) < -ap.COUNTED * max(abs(k) for k in bent):
            raise _NoRuleG("it is concave somewhere, so its outward normal turns back")
        return _turn(ff.end_direction(g, 0), ff.end_direction(g, 1))
    assert isinstance(g, sec.Bezier)
    d1 = 3 * np.diff(g.poles, axis=0)
    d2 = 2 * np.diff(d1, axis=0)

    def bend(f: float) -> float:
        a = g._d(f, 1)
        b = d2[0] + f * (d2[1] - d2[0])
        return float(a[1] * b[0] - a[0] * b[1])

    # A cubic's first derivative crossed with its second is a quadratic.
    start, middle, end = bend(0.0), bend(0.5), bend(1.0)
    second = 2 * (start - 2 * middle + end)
    least = min(start, end)
    if second > 0.0 and 0.0 < (at := (3 * start - 4 * middle + end) / (2 * second)) < 1.0:
        least = min(least, bend(at))
    scale = float(np.max(np.linalg.norm(d1, axis=1)))
    if least < -SAME_DIRECTION_RAD * scale**2:
        raise _NoRuleG("it is concave somewhere, so its outward normal turns back")
    ways = [
        ff.end_direction(g, 0),
        *(g.tangent(k / TURN_PIECES) for k in range(1, TURN_PIECES)),
        ff.end_direction(g, 1),
    ]
    return sum(_turn(a, b) for a, b in zip(ways, ways[1:], strict=False))


def _outline(stretches: Sequence[ff.Stretch]) -> _Outline:
    way = ff.end_direction(stretches[0].segment, 0)
    # The outward normal's angle from the right side's, +y.
    beta = math.atan2(-way[0], -way[1])
    first, length = beta, 0.0
    edges: list[_Edge] = []
    turn: list[tuple[float, float]] = []
    for k, x in enumerate(stretches):
        if k:
            jump = _joint(stretches[k - 1].segment, x.segment)
            turn.append((beta, beta + jump))
            beta += jump
        straight = _is_straight(x.segment)
        after = beta if straight else beta + _edge_turn(x.segment)
        reached = length + x.segment.length_m
        t, s, turned = (x.t0, x.t1), (length, reached), (beta, after)
        edges.append(_Edge(x.segment, t, s, turned, straight, x.by_length))
        beta, length = after, reached
    jump = _joint(stretches[-1].segment, stretches[0].segment)
    if abs(beta + jump - first - 2 * math.pi) > len(edges) * SAME_DIRECTION_RAD:
        raise _NoRuleG("its outward normal does not turn once around it")
    return _Outline(tuple(edges), ((first - jump, first), *turn), _straights(edges, turn), length)


def _joint(a: sec.Segment, b: sec.Segment) -> float:
    """The angle the normal turns through at a point between two segments, zero where smooth."""
    jump = _turn(ff.end_direction(a, 1), ff.end_direction(b, 0))
    if abs(jump) <= SAME_DIRECTION_RAD:
        return 0.0
    if jump < 0.0:
        raise _NoRuleG("it is concave somewhere, so its outward normal turns back")
    return jump


def _straights(
    edges: Sequence[_Edge], turn: Sequence[tuple[float, float]]
) -> tuple[_Straight, ...]:
    """The section's straight stretches, each as far as it runs on in one line; the one through its
    start is held by what comes before it, its t and length below zero."""
    runs: list[list[_Edge]] = []
    for k, e in enumerate(edges):
        joined = k > 0 and edges[k - 1].straight and turn[k - 1][0] == turn[k - 1][1]
        if e.straight:
            if joined:
                runs[-1].append(e)
            else:
                runs.append([e])
    out = [_Straight(r[0].beta[0], (r[0].t[0], r[-1].t[1]), (r[0].s[0], r[-1].s[1])) for r in runs]
    last, first = edges[-1], edges[0]
    if len(out) > 1 and first.straight and last.straight and _smooth_start(edges):
        tail, length = out.pop(), last.s[1]
        out[0] = _Straight(
            out[0].beta, (tail.t[0] - od.T_PERIOD, out[0].t[1]), (tail.s[0] - length, out[0].s[1])
        )
    return tuple(out)


def _smooth_start(edges: Sequence[_Edge]) -> bool:
    return _joint(edges[-1].segment, edges[0].segment) == 0.0


def _wrapped(beta: float, low: float) -> float:
    """The turn from `low` up to `beta`, from 0 to a whole one."""
    return (beta - low) % (2 * math.pi)


def _near(a: float, b: float) -> bool:
    return abs(math.remainder(a - b, 2 * math.pi)) <= SAME_DIRECTION_RAD


def _turned_to(e: _Edge, beta: float) -> float:
    """The fraction of a curved edge's parameter at which its normal has the angle."""
    along = _wrapped(beta, e.beta[0])
    if isinstance(e.segment, sec.Arc):
        return min(along / (e.beta[1] - e.beta[0]), 1.0)
    start = ff.end_direction(e.segment, 0)
    want = np.array(
        [
            start[0] * math.cos(along) + start[1] * math.sin(along),
            start[1] * math.cos(along) - start[0] * math.sin(along),
        ]
    )
    lo, hi = 0.0, 1.0
    for _ in range(HALVINGS):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _turn(e.segment.tangent(mid), want) > 0.0 else (lo, mid)
    return (lo + hi) / 2


def _length_to(g: sec.Segment, f: float) -> float:
    """The length from a segment's start to a fraction of its parameter."""
    if isinstance(g, sec.EllipseArc):
        return replace(g, turn_rad=f * g.turn_rad).length_m
    if isinstance(g, sec.Spline):
        return g.length_to(f)
    if not isinstance(g, sec.Bezier):
        return f * g.length_m
    p = [*g.poles]
    held = [p[0]]
    while len(p) > 1:
        p = [a + f * (b - a) for a, b in zip(p, p[1:], strict=False)]
        held.append(p[0])
    return sec.Bezier(np.array(held)).length_m


# ------------------------------------------------------------------------- rule G and rule L


def _straight_at(outline: _Outline, beta: float) -> _Straight | None:
    return next((x for x in outline.straights if _near(x.beta, beta)), None)


def _sharp_facing(outline: _Outline, beta: float) -> int | None:
    """The sharp point whose normal turns through the angle, by the edge it starts."""
    for k, (low, high) in enumerate(outline.turn):
        if high > low and _wrapped(beta, low - SAME_DIRECTION_RAD) <= (
            high - low + 2 * SAME_DIRECTION_RAD
        ):
            return k
    return None


def _sharp_at(outline: _Outline, t: float) -> int | None:
    """The sharp point at a value of t, by the edge it starts."""
    for k, (low, high) in enumerate(outline.turn):
        gap = math.remainder(outline.edges[k].t[0] - t, od.T_PERIOD)
        if high > low and abs(gap) <= ff.SAME_T:
            return k
    return None


def _curved_at(outline: _Outline, beta: float) -> tuple[_Edge, float]:
    for e in outline.edges:
        if not e.straight and _wrapped(beta, e.beta[0] - SAME_DIRECTION_RAD) <= (
            e.beta[1] - e.beta[0] + 2 * SAME_DIRECTION_RAD
        ):
            near = min(
                max(math.remainder(beta - e.beta[0], 2 * math.pi), 0.0), e.beta[1] - e.beta[0]
            )
            if _wrapped(beta, e.beta[0]) <= e.beta[1] - e.beta[0]:
                near = _wrapped(beta, e.beta[0])
            return e, _turned_to(e, e.beta[0] + near)
    raise AssertionError(f"no part of a convex section faces {beta!r} rad")


def _along(own: _Outline, side: _Straight, k: int) -> float | None:
    """How far along a straight side a knot is, exactly 0 or 1 at its ends; None for one off it, or
    at a sharp end."""
    low, high = own.turn[k]
    if low != high:
        return None
    for turn in (0.0, own.length_m):
        along = (own.edges[k].s[0] - turn - side.s[0]) / (side.s[1] - side.s[0])
        if abs(along - round(along)) <= ff.NO_LENGTH * len(own.edges):
            along = float(round(along))
        if 0.0 <= along <= 1.0:
            return along
    return None


def _by_normal(own: _Outline, other: _Outline, t: Sequence[float]) -> list[float]:
    """Rule G: each knot's t is the neighbor's where its normal is the knot's, and 0, 1, 2 and 3
    stay (oml_loft.md section 4.4)."""
    count = len(own.edges)
    placed: dict[int, float] = {
        k: float(round(v)) for k, v in enumerate(t) if abs(v - round(v)) <= ff.SAME_T
    }
    facing: dict[int, int] = {}
    for x in own.straights:
        partner = _straight_at(other, x.beta)
        if partner is None:
            raise _NoRuleG("it has a straight side facing no straight side of the neighbor's")
        for k in range(count):
            fraction = _along(own, x, k)
            if k in placed or fraction is None:
                continue
            label = partner.t[0] + fraction * (partner.t[1] - partner.t[0])
            # Where a curve goes on from the side's end, and the neighbor's side ends at a sharp
            # point, the curve's ends straddle the point with the rest of it.
            point = None if 0.0 < fraction < 1.0 else _sharp_at(other, label)
            if point is None:
                placed[k] = label
            else:
                facing[k] = point
    for k in range(count):
        if k in placed or k in facing:
            continue
        low, high = own.turn[k]
        beta = (low + high) / 2
        if (stretch := _straight_at(other, beta)) is not None:
            placed[k] = sum(stretch.t) / 2
        elif (point := _sharp_facing(other, beta)) is not None:
            facing[k] = point
        else:
            e, f = _curved_at(other, beta)
            placed[k] = e.t_at(f)

    anchors = {own.edges[k].s[0]: v for k, v in placed.items()}
    for point in sorted(set(facing.values())):
        low, high = other.turn[point]
        middle, label = (low + high) / 2, other.edges[point].t[0]
        corner = _sharp_facing(own, middle)
        if corner is not None:
            # A sharp knot keeps the one label its own bisector names.
            if facing.get(corner) == point:
                anchors[own.edges[corner].s[0]] = label
            continue
        e, f = _curved_at(own, middle)
        s = e.s[0] + _length_to(e.segment, f)
        near = [x for x in anchors if abs(x - s) <= ff.NO_LENGTH]
        if not near:
            anchors[s] = label
    return _in_order(own, anchors)


def _in_order(own: _Outline, anchors: dict[float, float]) -> list[float]:
    """Every knot's label from those placed by their length along the section, the rest by length
    between the nearest on each side, all rising once around from the first knot's 0."""
    at = sorted(anchors)
    labels: list[float] = []
    for s in at:
        # The neighbor's t counts from its own start, so a label is the one nearest the last.
        before = labels[-1] if labels else 0.0
        v = anchors[s] % od.T_PERIOD
        labels.append(v + od.T_PERIOD if v < before - ff.SAME_T else v)
    at.append(own.length_m)
    labels.append(od.T_PERIOD)
    if any(b - a <= ff.SAME_T for a, b in zip(labels, labels[1:], strict=False)):
        raise _NoRuleG("its knots would not be labeled in order")
    return [float(np.interp(e.s[0], at, labels)) for e in own.edges]


def _by_length(
    station: od.Station, own: Sequence[ff.Stretch], other: Sequence[ff.Stretch], t: Sequence[float]
) -> list[float]:
    """Rule L: each knot at the neighbor's t at the same fraction of the same quarter's length."""
    start = {}
    for q in range(round(od.T_PERIOD)):
        found = [k for k, v in enumerate(t) if abs(v - q) <= ff.SAME_T]
        if not found:
            raise LabelsRefused(
                f"station {station.name!r}: no point of it is labeled t = {q}, and how its quarters "
                "are then found, to label it by their length, is not decided (OQ-DES-OML87); give "
                "it a point at the middle of each side"
            )
        start[q] = found[0]
    start[round(od.T_PERIOD)] = len(t)
    out = []
    for q in range(round(od.T_PERIOD)):
        mine = [x.segment.length_m for x in own[start[q] : start[q + 1]]]
        reached = np.concatenate([[0.0], np.cumsum(mine)])
        out += [_at_length(other, q, float(r)) for r in reached[:-1] / reached[-1]]
    return out


def _at_length(stretches: Sequence[ff.Stretch], quarter: int, fraction: float) -> float:
    """The t at a fraction of the length of one quarter of a section."""
    parts = []
    for x in stretches:
        a, b = max(x.t0, float(quarter)), min(x.t1, float(quarter + 1))
        if b - a > ff.SAME_T:
            f0, f1 = ((v - x.t0) / (x.t1 - x.t0) for v in (a, b))
            if x.by_length:
                s0, s1 = f0 * x.segment.length_m, f1 * x.segment.length_m
            else:
                s0, s1 = _length_to(x.segment, f0), _length_to(x.segment, f1)
            parts.append((x, f0, f1, s0, s1 - s0))
    lengths = [p[4] for p in parts]
    starts = [0.0, *np.cumsum(lengths)]
    want = fraction * starts[-1]
    k = min(bisect.bisect_right(starts, want) - 1, len(parts) - 1)
    x, f0, f1, s0, size = parts[k]
    along = s0 + want - starts[k]
    if isinstance(x.segment, sec.Bezier | sec.EllipseArc) and not x.by_length:
        lo, hi = f0, f1
        for _ in range(HALVINGS):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if _length_to(x.segment, mid) < along else (lo, mid)
        f = (lo + hi) / 2 if along > s0 else f0
    else:
        f = f0 + (along - s0) / size * (f1 - f0)
    return float(x.t0 + f * (x.t1 - x.t0))


# ------------------------------------------------------------------------------------ the tool


def as_bezier(h: od.HermiteSpline, station: od.Station) -> od.BezierSpline:
    """The same cubics as a `bezier_spline`, whose curve does not depend on `t`."""
    size = np.array([h.width_m, h.height_m])
    cubics = [g for g in sec.build(station).segments if isinstance(g, sec.Bezier)]
    poles = [p / size for g in cubics for p in g.poles[:3]]
    points = tuple((float(y), float(z)) for y, z in poles)
    return od.BezierSpline(h.width_m, h.height_m, points, h.t, (True,) * len(h.t))


def labels_from(station: od.Station, neighbor: od.Station) -> tuple[list[float], str | None]:
    """The `t` one neighbor calls for, and why rule G could not give it where rule L did."""
    if isinstance(neighbor.section, od.Point):
        raise LabelsRefused(
            f"station {station.name!r}: its neighbor {neighbor.name!r} is a point, whose layout in "
            "OpenVSP's section parameter is not decided (oml.md section 3.3)"
        )
    try:
        own, other = (ff.stretches(st, sec.build(st)) for st in (station, neighbor))
    except (ff.FreeFormRefused, sec.SectionRefused) as e:
        raise LabelsRefused(f"station {station.name!r}: {e}") from e
    t = [x.t0 for x in own]
    try:
        return _by_normal(_outline(own), _outline(other), t), None
    except _NoRuleG as e:
        return _by_length(station, own, other, t), str(e)


def write_labels(segment: od.Segment, name: str, weight: float | None = None) -> Labeled:
    """Label the free-form station `name` from its neighbors. Between two, `weight` from 0 to 1 says
    how far its labels go from those the station before calls for to those the one after does; it has
    no default, since no weight removes the twist between neighbors laid out differently."""
    k = next((i for i, st in enumerate(segment.stations) if st.name == name), None)
    if k is None:
        raise LabelsRefused(f"segment {segment.name!r} has no station {name!r}")
    station = segment.stations[k]
    if not isinstance(station.section, od.FreeForm):
        raise LabelsRefused(
            f"station {name!r}: a {od.TYPE_NAMES[type(station.section)]} holds no t to write; only "
            "a free-form section does"
        )
    near = [segment.stations[j] for j in (k - 1, k + 1) if 0 <= j < len(segment.stations)]
    if len(near) == 2 and (weight is None or not 0.0 <= weight <= 1.0):
        given = "none was given" if weight is None else f"not {weight!r}"
        raise LabelsRefused(
            f"station {name!r}: between {near[0].name!r} and {near[1].name!r} it needs a weight "
            f"from 0 (match {near[0].name!r}) to 1 (match {near[1].name!r}); {given}"
        )
    if len(near) == 1 and weight is not None:
        raise LabelsRefused(
            f"station {name!r}: an end station has one neighbor and takes no weight"
        )
    notes = []
    if isinstance(station.section, od.HermiteSpline):
        station = replace(station, section=as_bezier(station.section, station))
        notes.append(
            f"station {name!r}: written as a bezier_spline of the same curve, since a "
            "hermite_spline's curve moves with its t"
        )
    if weight in (0.0, 1.0):  # a neighbor of no weight has no say, nor any reason to refuse
        near, weight = [near[round(weight)]], None
    found = []
    for st in near:
        t, why = labels_from(station, st)
        found.append(np.array(t))
        if why is not None:
            notes.append(
                f"station {name!r}: labeled against {st.name!r} by length (rule L), because {why}"
            )
    joined = found[0] if weight is None else weight * found[1] + (1.0 - weight) * found[0]
    labels = tuple(float(v) for v in joined)
    assert isinstance(station.section, od.FreeForm)
    section = replace(station.section, t=labels)
    station = replace(station, section=section)
    if segment.mirror_planes or station.symmetry is not None:
        # The labels mirror as the two sections do, but for rounding, and a file holds one cell.
        try:
            station = od.mirrored(replace(segment, stations=(station,))).stations[0]
        except ValueError as e:
            raise LabelsRefused(str(e)) from e
        assert isinstance(station.section, od.FreeForm)
        labels = station.section.t
    stations = list(segment.stations)
    stations[k] = station
    return Labeled(replace(segment, stations=tuple(stations)), station, labels, tuple(notes))
