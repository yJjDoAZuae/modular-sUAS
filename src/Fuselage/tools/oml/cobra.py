"""OpenVSP's Cobra (oml.md section 3.11): its formula, as OpenVSP 3.50.5's `CobraGeom.cpp` defines
it, in the segment's own frame from its nose at x = 0.

At each position along the body the Cobra's section is a superellipse in each half, above and
below z = 0, about the axis. Its half-width follows the waterline outline in plan view and its two
half-heights the upper and lower keel outlines in side view; each outline is a superellipse nose
joined, from its tangent point, to a straight line ending at the aft section. The section's
exponent is the nose's up to the last of the tangent points and blends to the aft value by a
cosine. OpenVSP itself only approximates this formula with cubic patches; FreeCAD's fit is of the
formula (section 3.5), so this module is the shape.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from oml import definition as od

#: How closely the tangent point is found, in the outline's x relative to its nose length: far
#: below the fit's tolerance (oml.md section 3.5), above rounding.
TANGENT_TOL = 1e-15

#: The grid the body's height is searched on before it is refined (`Formula.size_m`).
SIZE_SAMPLES = 2000


@dataclass(frozen=True, slots=True)
class Outline:
    """One outline: the superellipse (x / a)^p + (r / b)^p = 1 for x up to its tangent point x0,
    then the straight line to the aft point (x_aft, r_aft), in OpenVSP's frame whose origin is the
    nose superellipse's center. Where the aft point lies inside the superellipse no tangent exists,
    and the line starts from the top, x0 = 0, with a crease (measured 2026-12-17). At p = 1 the nose
    is itself a straight line and has no tangent point either (`outline`)."""

    a: float
    b: float
    p: float
    x_aft: float
    r_aft: float
    x0: float
    r0: float

    @property
    def creased(self) -> bool:
        """Whether the nose curve and the aft line meet at an angle."""
        if self.p == od.STRAIGHT_POWER:
            return self.x0 == 0.0 and (self.r_aft - self.b) * self.a != self.b * self.x_aft
        return not _tangent_exists(self)

    def radius(self, x: float) -> float:
        """The outline's distance from the axis at x."""
        if x <= -self.a:
            return 0.0
        if x < self.x0:
            return _superellipse(self.a, self.b, self.p, x)
        return self.r_aft + (x - self.x_aft) * (self.r0 - self.r_aft) / (self.x0 - self.x_aft)


def _superellipse(a: float, b: float, p: float, x: float) -> float:
    return b * max(1.0 - abs(x / a) ** p, 0.0) ** (1.0 / p)


def _slope(a: float, b: float, p: float, x: float) -> float:
    """dr/dx of the superellipse at x, inside (-a, a)."""
    ax = abs(x / a)
    f = 1.0 - ax**p
    return -(b / a) * ax ** (p - 1.0) * math.copysign(1.0, x) * f ** (1.0 / p - 1.0)


def _tangent_exists(o: Outline) -> bool:
    if o.r_aft == o.b:
        return True
    return not (abs(o.x_aft) < o.a and o.r_aft < _superellipse(o.a, o.b, o.p, o.x_aft))


def outline(a: float, b: float, p: float, x_aft: float, r_aft: float) -> Outline:
    """The outline from the nose superellipse (a, b, p) to the aft point (x_aft, r_aft): the
    point where the line through the aft point is tangent to the superellipse, found by bisection
    on its tangency condition, or the top where no tangent exists, as OpenVSP takes it. With p = 1
    the nose is the line from the tip to the top, and the tangent's limit as p falls to 1 is a
    corner at the top, or, where the aft point lies outside that line carried on, no corner at all:
    one line from the tip to the aft point."""
    if x_aft <= 0.0:
        raise ValueError(f"the aft length must be > 0, not {x_aft!r}")
    if p == od.STRAIGHT_POWER:
        if (r_aft - b) * a > b * x_aft:
            return Outline(a, b, p, x_aft, r_aft, -a, 0.0)
        return Outline(a, b, p, x_aft, r_aft, 0.0, b)
    if r_aft == b:
        return Outline(a, b, p, x_aft, r_aft, 0.0, b)
    probe = Outline(a, b, p, x_aft, r_aft, 0.0, b)
    if not _tangent_exists(probe):
        return probe

    def gap(x: float) -> float:
        """Where the tangent at x passes above (> 0) or below the aft point."""
        return _superellipse(a, b, p, x) + _slope(a, b, p, x) * (x_aft - x) - r_aft

    # A narrower aft point touches the superellipse behind its top, a wider one ahead of it; in
    # both brackets the tangent passes above the aft point at the lower end and below at the upper.
    lo, hi = (0.0, min(a, x_aft)) if r_aft < b else (-a, 0.0)
    while hi - lo > TANGENT_TOL * a:
        mid = 0.5 * (lo + hi)
        if gap(mid) > 0.0:
            lo = mid
        else:
            hi = mid
    x0 = 0.5 * (lo + hi)
    return Outline(a, b, p, x_aft, r_aft, x0, _superellipse(a, b, p, x0))


@dataclass(frozen=True, slots=True)
class Formula:
    """The Cobra's three outlines and the section exponents' blend, ready to evaluate."""

    cobra: od.Cobra
    waterline: Outline
    upper: Outline
    lower: Outline

    @property
    def length_m(self) -> float:
        return self.cobra.nose_x_radius_m + self.cobra.aft_length_m

    def size_m(self) -> float:
        """The body's size, its largest width or height along the body (oml.md section 6). Each
        outline rises to its largest radius, the nose's or the aft's, and falls after it, so the
        width is twice the larger of the two; the height, the sum of two such outlines, is searched
        on a grid and refined by a golden-section search about the grid's largest value."""
        width = 2.0 * max(self.cobra.nose_y_radius_m, self.cobra.aft_y_radius_m)

        def height(x: float) -> float:
            return self.upper.radius(x) + self.lower.radius(x)

        a, end = self.cobra.nose_x_radius_m, self.cobra.aft_length_m
        step = (a + end) / SIZE_SAMPLES
        xs = [-a + i * step for i in range(SIZE_SAMPLES + 1)]
        best = max(xs, key=height)
        lo, hi = max(-a, best - step), min(end, best + step)
        g = (math.sqrt(5.0) - 1.0) / 2.0
        while hi - lo > TANGENT_TOL * (a + end):
            m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
            if height(m1) < height(m2):
                lo = m1
            else:
                hi = m2
        return max(width, height(best), height(0.5 * (lo + hi)))

    def _blend(self, x: float, start: float, nose: float, aft: float) -> float:
        end = self.cobra.aft_length_m
        if x <= start or nose == aft:
            return nose
        return nose + 0.5 * (aft - nose) * (1.0 - math.cos(math.pi * (x - start) / (end - start)))

    def section(self, x_m: float) -> tuple[float, float, float, float, float]:
        """The section at x_m in the segment's frame: its half-width, its upper and lower
        half-heights, and its upper and lower exponents."""
        x = x_m - self.cobra.nose_x_radius_m
        c = self.cobra
        start_u = max(0.0, self.waterline.x0, self.upper.x0)
        start_l = max(0.0, self.waterline.x0, self.lower.x0)
        return (
            self.waterline.radius(x),
            self.upper.radius(x),
            self.lower.radius(x),
            self._blend(x, start_u, c.nose_upper_power, c.aft_upper_power),
            self._blend(x, start_l, c.nose_lower_power, c.aft_lower_power),
        )

    def point(self, x_m: float, y_dir: float, z_dir: float) -> tuple[float, float]:
        """The section point at x_m in the direction (y_dir, z_dir) from the axis, as OpenVSP's
        `SQ_SuperEllipse2D_YZCalc` places it: on the superellipse of the half that direction
        points into."""
        half_width, upper, lower, p_upper, p_lower = self.section(x_m)
        height, p = (upper, p_upper) if z_dir >= 0.0 else (lower, p_lower)
        if half_width == 0.0 or height == 0.0:
            return 0.0, 0.0
        y1, z1 = abs(y_dir), abs(z_dir)
        if y1 * height >= z1 * half_width:
            alpha = z1 * half_width / (y1 * height)
            y = half_width / (1.0 + alpha**p) ** (1.0 / p)
            z = height * max(1.0 - (y / half_width) ** p, 0.0) ** (1.0 / p)
        else:
            alpha = y1 * height / (z1 * half_width)
            z = height / (1.0 + alpha**p) ** (1.0 / p)
            y = half_width * max(1.0 - (z / height) ** p, 0.0) ** (1.0 / p)
        return math.copysign(y, y_dir), math.copysign(z, z_dir)


def formula(c: od.Cobra) -> Formula:
    """The Cobra's formula from its parameters."""
    return Formula(
        c,
        outline(c.nose_x_radius_m, c.nose_y_radius_m, c.x_power, c.aft_length_m, c.aft_y_radius_m),
        outline(
            c.nose_x_radius_m,
            c.nose_upper_radius_m,
            c.x_power,
            c.aft_length_m,
            c.aft_upper_radius_m,
        ),
        outline(
            c.nose_x_radius_m,
            c.nose_lower_radius_m,
            c.x_power,
            c.aft_length_m,
            c.aft_lower_radius_m,
        ),
    )
