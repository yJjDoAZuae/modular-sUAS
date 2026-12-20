"""The revolved cross-section (oml.md section 3.9): the outline FreeCAD revolves, exactly.

The segment is one cross-section lying in a plane through the axis, its width along the axis, and
a mode. In the upper and lower modes the half of the section above or below its horizontal center
line is the body's outline, so the section's height above that line is the body's radius; in the
flow-through mode the whole section, held off the axis, sweeps out a ring. The outline is the
section's own pieces: lines, circular and elliptical arcs, Bezier curves and a superellipse's fitted
quarters, each of rational Bezier spans, placed by a shift and a turn, which keep it exact.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

from oml import airfoil, sections
from oml import definition as od

Vec = NDArray[np.float64]

#: How close to the axis, as a fraction of the section's size, a point of the outline is on it:
#: rounding only, since a section's midpoints are placed on its center line exactly.
ON_AXIS_TOL = 1e-12
#: How close to a span's end, in its parameter, a place where the radius is level is the end itself:
#: the radius there differs from the end's by the square of this, rounding.
AT_END = math.sqrt(ON_AXIS_TOL)


@dataclass(frozen=True, slots=True)
class Span:
    """One rational Bezier span of the outline: poles as rows (x, radius) in m, and weights. A span
    of a superellipse's fitted quarter has its `stretch` of the quarter's parameter: the spans whose
    stretches follow on are one curve."""

    poles: Vec
    weights: Vec
    stretch: tuple[float, float] | None = None

    def radii(self) -> Vec:
        """The radius at the span's start, at each place inside it where the radius is level, and
        at its end: between them they hold its smallest and its largest.

        The radius is a ratio of polynomials n / d, level where n' d - n d' = 0. An end tangent to
        the axis is a repeated root there, which rounding would scatter into the span, so the zeros
        at the two ends are divided out: n = t^j (1 - t)^k q, level inside where
        (j (1 - t) - k t) q d + t (1 - t) (q' d - q d') = 0. The roots are taken from that
        polynomial's Chebyshev series, since powers of the parameter lose nine digits at degree
        25."""
        num, den = self.poles[:, 1] * self.weights, self.weights
        n = len(den) - 1
        off = np.flatnonzero(np.abs(num) > ON_AXIS_TOL * np.abs(num).max())
        if not len(off):
            return np.array([self.poles[0, 1], self.poles[-1, 1]])
        j, k = int(off[0]), n - int(off[-1])
        m = n - j - k
        q = np.array([num[i + j] * math.comb(n, i + j) / math.comb(m, i) for i in range(m + 1)])
        dq = m * np.diff(q) if m else np.zeros(1)
        dd = n * np.diff(den)

        def level(x: Vec) -> Vec:
            t = (np.asarray(x) + 1) / 2
            qt, dt = _bernstein_at(q, t), _bernstein_at(den, t)
            slope = _bernstein_at(dq, t) * dt - qt * _bernstein_at(dd, t)
            return (j * (1 - t) - k * t) * qt * dt + t * (1 - t) * slope

        series = np.polynomial.Chebyshev.interpolate(level, m + n + 1)
        roots = series.trim(float(np.abs(series.coef).max()) * ON_AXIS_TOL).roots()
        places = [(float(r.real) + 1) / 2 for r in roots if abs(r.imag) <= ON_AXIS_TOL]
        at = np.array(sorted(t for t in places if AT_END < t < 1 - AT_END))
        between = _bernstein_at(num, at) / _bernstein_at(den, at)
        return np.array([self.poles[0, 1], *between, self.poles[-1, 1]])


def _bernstein_at(coefficients: Vec, t: Vec) -> Vec:
    """A polynomial's values at `t` from its Bernstein coefficients."""
    n = len(coefficients) - 1
    terms = (math.comb(n, i) * c * t**i * (1 - t) ** (n - i) for i, c in enumerate(coefficients))
    return np.asarray(sum(terms, np.zeros_like(t)))


def _spans(segment: sections.Segment) -> list[Span]:
    """A section's piece as rational Bezier spans, poles as (y, z) about the section's center."""
    if isinstance(segment, sections.Spline):
        ends = [float(k) for k in segment.knots]
        ones = np.ones(segment.poles.shape[1])
        return [Span(p, ones, w) for p, w in zip(segment.poles, pairwise(ends), strict=True)]
    if isinstance(segment, sections.Line):
        return [Span(np.array([segment.start, segment.end]), np.ones(2))]
    if isinstance(segment, sections.Arc | sections.EllipseArc):
        return [Span(*segment.rational_quadratic())]
    return [Span(segment.poles, np.ones(len(segment.poles)))]


def _split(span: Span, fraction: float) -> tuple[Span, Span]:
    """The span cut in two at `fraction` by de Casteljau's construction, each part exact."""
    rows = np.column_stack([span.poles * span.weights[:, None], span.weights])
    first, second = [rows[0]], [rows[-1]]
    while len(rows) > 1:
        rows = (1.0 - fraction) * rows[:-1] + fraction * rows[1:]
        first.append(rows[0])
        second.append(rows[-1])
    a, b = np.array(first), np.array(second[::-1])
    return Span(a[:, :2] / a[:, 2:], a[:, 2]), Span(b[:, :2] / b[:, 2:], b[:, 2])


def _halves(kind: od.Revolved, name: str) -> tuple[list[Span], list[Span]]:
    """The section's spans from its right-hand middle through the bottom to its left-hand middle,
    t = 0 to 2, and back over the top, t = 2 to 4. An airfoil's is from its trailing edge under to
    its leading edge and back over."""
    section = kind.section
    if isinstance(section, od.Airfoil):
        under, over = airfoil.surfaces(section, size_m(kind))
        half = section.chord_m / 2
        # about the middle of the chord, as every section's poles are about its own center
        low = [Span(p[::-1] - [half, 0.0], np.ones(len(p))) for p in under[::-1]]
        return low, [Span(p - [half, 0.0], np.ones(len(p))) for p in over]
    station = od.Station(name, 0.0, 0.0, 0.0, 0, section, {})
    if isinstance(section, od.SuperEllipse):
        pieces = sections.superellipse(section, size_m(kind)).segments
    else:
        pieces = sections.build(station).segments
    half = od.T_PERIOD / 2
    if isinstance(section, od.FreeForm):
        knots = [*section.t, od.T_PERIOD]
    else:
        # Every other section has the same number of pieces in each quarter.
        knots = [od.T_PERIOD * i / len(pieces) for i in range(len(pieces) + 1)]
    size = max(p.length_m for p in pieces)
    lower: list[Span] = []
    upper: list[Span] = []
    for piece, t0, t1 in zip(pieces, knots[:-1], knots[1:], strict=True):
        # A circle's sides have no length, but for rounding.
        if piece.length_m <= ON_AXIS_TOL * size:
            continue
        spans = _spans(piece)
        if t1 <= half:
            lower += spans
        elif t0 >= half:
            upper += spans
        else:
            [span] = spans  # a fitted quarter starts and ends at a whole t
            a, b = _split(span, (half - t0) / (t1 - t0))
            lower.append(a)
            upper.append(b)
    return lower, upper


def width_m(section: od.Section) -> float:
    """The section's width, which lies along the axis from the segment's origin."""
    assert not isinstance(section, od.Point)  # the reader refuses one
    if isinstance(section, od.Airfoil):
        return section.chord_m
    return section.diameter_m if isinstance(section, od.Circle) else section.width_m


def size_m(kind: od.Revolved) -> float | None:
    """The body's largest diameter where its section is fitted to a formula, which the fit's limit
    is in proportion to. None where the section is exact. A superellipse's ring is wider than the
    circle its center is on, which its size is taken from."""
    section = kind.section
    if isinstance(section, od.SuperEllipse):
        return section.height_m if kind.diameter_m is None else kind.diameter_m
    if not isinstance(section, od.Airfoil) or not airfoil.approximated(section):
        return None
    points = airfoil.formula_points(section) - [section.chord_m / 2, 0.0]
    return 2.0 * float(_placed(Span(points, np.ones(len(points))), kind).poles[:, 1].max())


def approximations(kind: od.Revolved) -> list[dict[str, object]]:
    """What the equivalence report says of the section's surfaces that are fitted to a formula."""
    section = kind.section
    if isinstance(section, od.Airfoil):
        return airfoil.approximations(section, size_m(kind))
    return sections.approximations(section, size_m(kind))


def _placed(span: Span, kind: od.Revolved) -> Span:
    """The span in the plane through the axis, as (x, radius). The section's left-hand edge, half
    its width from its center, is at the segment's origin."""
    x, z = span.poles[:, 0] + width_m(kind.section) / 2, span.poles[:, 1]
    if kind.mode is od.RevolvedMode.UPPER:
        return replace(span, poles=np.column_stack([x, z]))
    if kind.mode is od.RevolvedMode.LOWER:
        return replace(span, poles=np.column_stack([x, -z]))
    assert kind.diameter_m is not None and kind.angle_rad is not None  # a ring has both
    c, s = math.cos(kind.angle_rad), math.sin(kind.angle_rad)
    r = kind.diameter_m / 2 - s * x + c * z
    return replace(span, poles=np.column_stack([c * x + s * z, r]))


def _reversed(span: Span) -> Span:
    stretch = None if span.stretch is None else (1.0 - span.stretch[1], 1.0 - span.stretch[0])
    return Span(span.poles[::-1], span.weights[::-1], stretch)


def runs(spans: list[Span]) -> list[list[Span]]:
    """An outline's spans, those of one fitted quarter together."""
    out: list[list[Span]] = []
    for s in spans:
        last = out[-1][-1].stretch if out else None
        if last is not None and s.stretch is not None and last[1] == s.stretch[0]:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def outline(kind: od.Revolved, name: str) -> list[Span]:
    """The outline, in m, as spans that follow one another: from the axis at the front to the axis
    behind in the upper and lower modes, closed on itself in the flow-through mode. `name` is the
    segment's, for a refusal.

    What body an outline makes that does not keep to one side of the axis, touching it at its two
    ends only, is open (OQ-DES-OML80), so such a section is refused."""
    lower, upper = _halves(kind, name)
    ring = kind.mode is od.RevolvedMode.FLOW_THROUGH
    if ring:
        half = lower + upper
        end, start = half[-1].poles[-1], half[0].poles[0]
        if not np.array_equal(end, start) and isinstance(kind.section, od.Airfoil):
            # a blunt trailing edge is the straight line between the two surfaces' ends
            half = [*half, Span(np.array([end, start]), np.ones(2))]
    elif kind.mode is od.RevolvedMode.UPPER:
        half = upper
    else:
        half = [_reversed(s) for s in lower[::-1]]
    spans = [_placed(s, kind) for s in half]
    tol = ON_AXIS_TOL * max(float(np.abs(s.poles).max()) for s in spans)
    radii = [s.radii() for s in spans]
    if not ring:
        ends = (float(radii[0][0]), float(radii[-1][-1]))
        if any(abs(r) > tol for r in ends):
            raise ValueError(
                f"{name!r}: the {kind.mode.value} half of its section ends {ends[0]!r} m and "
                f"{ends[1]!r} m off the section's center line, which is the axis; what body that "
                "makes is open (oml.md OQ-DES-OML80)"
            )
        for s, row in ((spans[0], 0), (spans[-1], -1)):
            s.poles[row, 1] = 0.0
    inside = np.concatenate(radii) if ring else np.concatenate(radii)[1:-1]
    if not ring and not len(inside):
        # one span with no level place between its ends lies wholly on the axis
        inside = np.zeros(1)
    if len(inside) and float(inside.min()) <= tol:
        where = "section" if ring else f"{kind.mode.value} half of its section"
        raise ValueError(
            f"{name!r}: the {where} meets or crosses the axis, reaching a radius of "
            f"{float(inside.min())!r} m; what body that makes is open (oml.md OQ-DES-OML80)"
        )
    return spans


def radius_m(kind: od.Revolved, name: str) -> float:
    """The body's largest radius."""
    return max(float(s.radii().max()) for s in outline(kind, name))
