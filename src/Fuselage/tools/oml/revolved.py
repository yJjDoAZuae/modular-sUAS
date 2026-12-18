"""The revolved cross-section (oml.md section 3.9): the outline FreeCAD revolves, exactly.

The segment is one cross-section lying in a plane through the axis, its width along the axis, and
a mode. In the upper and lower modes the half of the section above or below its horizontal center
line is the body's outline, so the section's height above that line is the body's radius; in the
flow-through mode the whole section, held off the axis, sweeps out a ring. The outline is the
section's own pieces: lines, circular and elliptical arcs and Bezier curves, each a rational
Bezier span, placed by a shift and a turn, which keep it exact.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import definition as od
from oml import sections

Vec = NDArray[np.float64]

#: How close to the axis, as a fraction of the section's size, a point of the outline is on it:
#: rounding only, since a section's midpoints are placed on its center line exactly.
ON_AXIS_TOL = 1e-12


@dataclass(frozen=True, slots=True)
class Span:
    """One rational Bezier span of the outline: poles as rows (x, radius) in m, and weights."""

    poles: Vec
    weights: Vec

    def radii(self) -> Vec:
        """The radius at the span's start, at each place inside it where the radius is level, and
        at its end: between them they hold its smallest and its largest. The radius is a ratio of
        polynomials n / d, level where n' d - n d' = 0."""
        num = _power(self.poles[:, 1] * self.weights)
        den = _power(self.weights)
        level = num.deriv() * den - num * den.deriv()
        inside = [
            float(r.real)
            for r in _trimmed(level).roots()
            if abs(r.imag) <= ON_AXIS_TOL and 0 < float(r.real) < 1
        ]
        at = np.array([0.0, *sorted(inside), 1.0])
        return np.asarray(num(at) / den(at))


def _trimmed(p: np.polynomial.Polynomial) -> np.polynomial.Polynomial:
    """The polynomial without leading terms that are only rounding: they cancel exactly for an arc
    or an unweighted span, and a root cannot be found through a zero one."""
    return p.trim(float(np.abs(p.coef).max()) * ON_AXIS_TOL)


def _power(bernstein: Vec) -> np.polynomial.Polynomial:
    """A polynomial from its Bernstein coefficients on 0 to 1."""
    n = len(bernstein) - 1
    t = np.polynomial.Polynomial([0.0, 1.0])
    out = np.polynomial.Polynomial([0.0])
    for i, b in enumerate(bernstein):
        out = out + float(b) * math.comb(n, i) * t**i * (1 - t) ** (n - i)
    return out


def _span(segment: sections.Segment) -> Span:
    """A section's piece as a rational Bezier span, poles as (y, z) about the section's center."""
    if isinstance(segment, sections.Line):
        return Span(np.array([segment.start, segment.end]), np.ones(2))
    if isinstance(segment, sections.Arc | sections.EllipseArc):
        return Span(*segment.rational_quadratic())
    return Span(segment.poles, np.ones(len(segment.poles)))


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


def _halves(section: od.Section, name: str) -> tuple[list[Span], list[Span]]:
    """The section's spans from its right-hand middle through the bottom to its left-hand middle,
    t = 0 to 2, and back over the top, t = 2 to 4."""
    station = od.Station(name, 0.0, 0.0, 0.0, 0, section, {})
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
        span = _span(piece)
        if t1 <= half:
            lower.append(span)
        elif t0 >= half:
            upper.append(span)
        else:
            a, b = _split(span, (half - t0) / (t1 - t0))
            lower.append(a)
            upper.append(b)
    return lower, upper


def width_m(section: od.Section) -> float:
    """The section's width, which lies along the axis from the segment's origin."""
    assert not isinstance(section, od.Point)  # the reader refuses one
    return section.diameter_m if isinstance(section, od.Circle) else section.width_m


def _placed(span: Span, kind: od.Revolved) -> Span:
    """The span in the plane through the axis, as (x, radius). The section's left-hand edge, half
    its width from its center, is at the segment's origin."""
    x, z = span.poles[:, 0] + width_m(kind.section) / 2, span.poles[:, 1]
    if kind.mode is od.RevolvedMode.UPPER:
        return Span(np.column_stack([x, z]), span.weights)
    if kind.mode is od.RevolvedMode.LOWER:
        return Span(np.column_stack([x, -z]), span.weights)
    assert kind.diameter_m is not None and kind.angle_rad is not None  # a ring has both
    c, s = math.cos(kind.angle_rad), math.sin(kind.angle_rad)
    r = kind.diameter_m / 2 - s * x + c * z
    return Span(np.column_stack([c * x + s * z, r]), span.weights)


def outline(kind: od.Revolved, name: str) -> list[Span]:
    """The outline, in m, as spans that follow one another: from the axis at the front to the axis
    behind in the upper and lower modes, closed on itself in the flow-through mode. `name` is the
    segment's, for a refusal.

    What body an outline makes that does not keep to one side of the axis, touching it at its two
    ends only, is open (OQ-DES-OML80), so such a section is refused."""
    lower, upper = _halves(kind.section, name)
    ring = kind.mode is od.RevolvedMode.FLOW_THROUGH
    if ring:
        half = lower + upper
    elif kind.mode is od.RevolvedMode.UPPER:
        half = upper
    else:
        half = [Span(s.poles[::-1], s.weights[::-1]) for s in lower[::-1]]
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
