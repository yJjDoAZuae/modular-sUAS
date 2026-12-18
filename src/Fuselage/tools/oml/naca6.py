"""The NACA 6-series airfoils (oml.md section 3.10): any thickness of a family, from its published
ordinates.

A 6-series thickness form is the image of a circle. Two functions of the circle's angle phi, psi
and epsilon, turn the circle into a near-circle, and the Joukowski transformation turns that into
the airfoil. In units of a quarter of a thin airfoil's chord, with phi = 0 at the leading edge,

    x = -2 cosh(psi) cos(phi - epsilon),    y = 2 sinh(psi) sin(phi - epsilon),

and a family's other thicknesses scale psi and epsilon by one factor (Ladson, Brooks, Hill and
Sproles, NASA TM-4741, 1996). epsilon is the conjugate of psi: for a symmetric airfoil psi is a
cosine series in phi and epsilon the sine series of the same coefficients. So the family is one
set of coefficients, and they are what is recovered here from the published ordinates: first by
Theodorsen and Garrick's inverse mapping (NACA Report 452), which takes each published point to
its psi, then by least squares on the ordinates of every thickness the family is published at.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

Vec = NDArray[np.float64]

#: The published thickness ordinates, in percent of the chord: a column for each airfoil. The 63-
#: to 67- families are NACA Report 824's basic thickness forms, the 67- family's one form its
#: 67,1-015; the 63A- to 65A- families, which that report does not hold, are NACA Technical Note
#: 1368's (Loftin, 1947). The note's 64A010 prints 2.905 at 7.5 percent, where its sequel, Report
#: 903, prints 2.805, the value that follows the family's other thicknesses; that one is used.
ORDINATES_CSV = Path(__file__).resolve().parent / "naca_6series_ordinates.csv"

#: The trailing-edge radius of each 6A- family's 12 percent form, over the chord (Technical Note
#: 1368). The 63- to 67- families' trailing edges are sharp. A 6A- form's sides run straight to a
#: small round end, on which no ordinate is published but at x = 1, where the note gives the height
#: the sides would reach, not the round end's own, 0.
TRAILING_EDGE_RADIUS = {"63A": 2.8e-4, "64A": 2.8e-4, "65A": 2.9e-4}

#: The places the straight side of a 6A- form is drawn through, as fractions of the chord. The sides
#: are straight from about 0.8, and 0.95 is the last station published ahead of the trailing edge:
#: behind it no ordinate holds the mapping, which bulges up to 1.1e-3 of the chord off the side.
STRAIGHT_SIDE = (0.85, 0.95)

#: The points a 6A- form's heights at `STRAIGHT_SIDE` are read between: the form is all but straight
#: there, so the error is far below the ordinates' rounding.
SIDE_POINTS = 2001

#: The thickness, in percent, whose psi and epsilon a family's coefficients are, where the family
#: is published at it; else the thickest published.
REFERENCE_THICKNESS_PERCENT = 12

#: The highest harmonic of psi, and the weight on the sum of (n^3 a_n)^2, the integral of the
#: square of psi's third derivative, against the squared misfits of y over the thickness. Over the
#: eight families, ten times more or less weight predicts ordinates left out of the fit worse
#: (oml49_naca_6series.csv).
HARMONICS = 80
SMOOTHING = 1e-6

#: Rows of the least squares that must hold exactly, the trailing edge and the reference
#: thickness, outweigh the ordinates' by this factor.
EXACT_WEIGHT = 1e3

#: An iteration has converged when it moves its unknown by less than this, and is given up after
#: this many steps.
CONVERGED = 1e-12
#: The same for a family's coefficients, which the angles and scales found to `CONVERGED` fix to
#: a little less closely.
STEP_CONVERGED = 1e-10
MAX_STEPS = 100

#: The chord fraction ahead of which a cambered section's slope is held at its value there: the
#: mean line's own slope is infinite at the nose, and Report 824 takes it at 0.005.
NOSE_SLOPE_AT = 0.005

#: The mean line a = 0.8 (modified) of the 6A- series (Technical Note 1368, figure 17): the a = 0.8
#: line scaled by this factor, until its slope falls to this one, which it then keeps to the
#: trailing edge. The slope is the figure's, per unit of design lift coefficient; the factor is the
#: one TM-4741's program uses, and gives the figure's slopes within 1.3e-5.
MODIFIED_LINE_A = 0.8
MODIFIED_LINE_FACTOR = 0.97948
MODIFIED_LINE_END_SLOPE = -0.24521

_N = np.arange(HARMONICS + 1)
_ALTERNATING = np.where(_N % 2 == 0, 1.0, -1.0)


@cache
def _tables() -> dict[str, dict[int, Vec]]:
    """Every published form, by family and then by its thickness in percent."""
    rows = list(csv.reader(ORDINATES_CSV.read_text(encoding="utf-8").splitlines()))
    values = np.array([[float(c) for c in row] for row in rows[1:]]) / 100.0
    out: dict[str, dict[int, Vec]] = {}
    for j, name in enumerate(rows[0][1:], start=1):
        out.setdefault(name[:-3].rstrip("-"), {})[int(name[-3:])] = values[:, [0, j]]
    return out


def families() -> tuple[str, ...]:
    """The families published: 63, 64, 65, 66, 67, 63A, 64A and 65A."""
    return tuple(_tables())


def published(family: str) -> dict[int, Vec]:
    """Each published thickness form of the family, by its thickness in percent: rows (x, y) over
    the chord."""
    if family not in _tables():
        raise ValueError(f"no NACA 6-series family {family!r}; there are {', '.join(families())}")
    return _tables()[family]


@dataclass(frozen=True, slots=True)
class Mapping:
    """One family's mapping: psi's cosine coefficients, at the family's reference thickness."""

    family: str
    coefficients: tuple[float, ...]

    def functions(self, phi: Vec) -> tuple[Vec, Vec]:
        """psi and epsilon at the circle's angles `phi`."""
        a = np.array(self.coefficients)
        angle = np.multiply.outer(phi, _N)
        return np.cos(angle) @ a, np.sin(angle) @ a

    def outline(self, thickness: float, phi: Vec) -> Vec:
        """The upper surface of the form `thickness` chords thick, rows (x, y) over the chord, at
        the circle's angles `phi`, 0 at the leading edge and pi at the trailing edge."""
        at = _Form(np.array(self.coefficients), thickness)
        psi, epsilon = self.functions(phi)
        psi, epsilon = at.scale * psi, at.scale * epsilon
        x = (at.nose - 2.0 * np.cosh(psi) * np.cos(phi - epsilon)) / at.chord
        return np.column_stack([x, 2.0 * np.sinh(psi) * np.sin(phi - epsilon) / at.chord])


class NotConverged(ValueError):
    """A 6-series form or mapping whose solution was not reached."""


def _newton(step: Callable[[float], float], start: float, what: str) -> float:
    value = start
    for _ in range(MAX_STEPS):
        change = step(value)
        value += change
        if abs(change) < CONVERGED:
            return value
    raise NotConverged(f"{what} did not converge")


class _Form:
    """One thickness of the family with psi coefficients `a`: the factor `scale` on psi and
    epsilon that gives it, its chord and its leading edge's distance ahead of the origin."""

    def __init__(self, a: Vec, thickness: float) -> None:
        self.a = a
        self.ends = np.array([a.sum(), a @ _ALTERNATING])
        self.widest = math.pi / 2

        def step(scale: float) -> float:
            self._set(scale)
            got, rate = self._thickness()
            return (thickness - got) / rate

        # psi is nearly the thickness ratio's multiple, so the ratio itself is a start.
        start = thickness / self._unscaled()
        self._set(_newton(step, start, f"a 6-series form {thickness} chords thick"))

    def _unscaled(self) -> float:
        self._set(1.0)
        return self._thickness()[0]

    def _set(self, scale: float) -> None:
        self.scale = scale
        self.nose, self.tail = 2.0 * np.cosh(scale * self.ends)
        self.chord = self.nose + self.tail

    def _thickness(self) -> tuple[float, float]:
        """The thickness over the chord, at the angle where y is level, and its rate of change with
        the scale. The angle is kept, the start for the next scale."""
        k, a = self.scale, self.a

        def step(phi: float) -> float:
            c, s = np.cos(_N * phi), np.sin(_N * phi)
            psi, d_psi, dd_psi = k * (c @ a), -k * ((s * _N) @ a), -k * ((c * _N**2) @ a)
            angle = phi - k * (s @ a)
            turn, d_turn = 1.0 - k * ((c * _N) @ a), k * ((s * _N**2) @ a)
            ch, sh, ct, st = math.cosh(psi), math.sinh(psi), math.cos(angle), math.sin(angle)
            slope = ch * d_psi * st + sh * ct * turn
            bend = (sh * d_psi**2 + ch * dd_psi) * st + 2.0 * ch * d_psi * ct * turn
            bend += sh * (ct * d_turn - st * turn**2)
            return float(-slope / bend)

        self.widest = phi = _newton(step, self.widest, "the widest point of a 6-series form")
        psi, epsilon = float(np.cos(_N * phi) @ a), float(np.sin(_N * phi) @ a)
        ch, sh = math.cosh(k * psi), math.sinh(k * psi)
        ct, st = math.cos(phi - k * epsilon), math.sin(phi - k * epsilon)
        rate = 4.0 * (ch * psi * st - sh * ct * epsilon)
        stretch = 2.0 * float(np.sinh(k * self.ends) @ self.ends)
        t = 4.0 * sh * st / self.chord
        return t, (rate - t * stretch) / self.chord

    def heights(self, x: Vec) -> tuple[Vec, Vec]:
        """y at the chord fractions `x`, strictly between the ends, and its derivatives with
        respect to psi's coefficients with the thickness held."""
        k, a = self.scale, self.a
        at = np.append(x, self._x(self.widest))
        phi = np.arccos(1.0 - 2.0 * at)
        for _ in range(MAX_STEPS):
            cos, sin = np.cos(np.multiply.outer(phi, _N)), np.sin(np.multiply.outer(phi, _N))
            psi, angle = k * (cos @ a), phi - k * (sin @ a)
            ch, sh, ct, st = np.cosh(psi), np.sinh(psi), np.cos(angle), np.sin(angle)
            d_psi, turn = -k * ((sin * _N) @ a), 1.0 - k * ((cos * _N) @ a)
            dx = 2.0 * (ch * st * turn - sh * ct * d_psi)
            change = (at * self.chord - self.nose + 2.0 * ch * ct) / dx
            if np.abs(change).max() < CONVERGED:
                break
            phi = np.clip(phi + change, CONVERGED, math.pi - CONVERGED)
        else:
            raise NotConverged("the angles of a 6-series form's ordinates did not converge")
        dy = 2.0 * (ch * d_psi * st + sh * ct * turn)
        y = 2.0 * sh * st / self.chord

        def along(d_psi_k: Vec, d_eps_k: Vec, ends: Vec) -> Vec:
            """y's change at fixed x for changes of k psi, k epsilon and k psi at the two ends."""
            d_nose, d_tail = 2.0 * np.sinh(k * self.ends)[:, None] * ends
            d_chord = d_nose + d_tail
            at_x = -2.0 * (sh * ct)[:, None] * d_psi_k - 2.0 * (ch * st)[:, None] * d_eps_k
            d_phi = (np.outer(at, d_chord) - d_nose - at_x) / dx[:, None]
            at_y = 2.0 * (ch * st)[:, None] * d_psi_k - 2.0 * (sh * ct)[:, None] * d_eps_k
            return np.asarray((at_y + dy[:, None] * d_phi - np.outer(y, d_chord)) / self.chord)

        by_a = along(k * cos, k * sin, k * np.vstack([np.ones(len(_N)), _ALTERNATING]))
        by_k = along((cos @ a)[:, None], (sin @ a)[:, None], self.ends[:, None])[:, 0]
        # The widest point's height is held: the scale moves to undo what a coefficient does there.
        held = by_a - np.outer(by_k, by_a[-1] / by_k[-1])
        self.widest_by_a = by_a[-1]
        return y[:-1], held[:-1]

    def _x(self, phi: float) -> float:
        psi = self.scale * float(np.cos(_N * phi) @ self.a)
        angle = phi - self.scale * float(np.sin(_N * phi) @ self.a)
        return float((self.nose - 2.0 * math.cosh(psi) * math.cos(angle)) / self.chord)


def _end_psi(radius: float, chord: float) -> float:
    """psi at an end whose radius is `radius` chords, where the chord is `chord` units: there
    radius x chord = 2 sinh^2(psi) / cosh(psi), a quadratic in cosh(psi)."""
    r = radius * chord / 2.0
    return math.acosh((r + math.sqrt(r * r + 4.0)) / 2.0)


def _inverse_mapping(form: Vec, tail_radius: float) -> Vec:
    """psi's coefficients from one published form by Theodorsen and Garrick's inverse mapping.

    Each point's psi and theta = phi - epsilon follow from its x and y; the nose's radius, which
    places the origin, is taken as its first ordinate's parabola's. phi is found by repeating
    phi = theta + epsilon(phi), epsilon the conjugate of the psi of the round before."""
    x, y = form[1:-1].T
    nose_radius = float(y[0] ** 2 / (2.0 * x[0]))
    chord = 4.0
    for _ in range(MAX_STEPS):
        ends = np.array([_end_psi(nose_radius, chord), _end_psi(tail_radius, chord)])
        before, chord = chord, 2.0 * float(np.cosh(ends).sum())
        if abs(chord - before) < CONVERGED:
            break
    w = np.arccosh((2.0 * math.cosh(ends[0]) - x * chord + 1j * y * chord) / 2.0)
    theta = np.concatenate([[0.0], np.abs(w.imag), [math.pi]])
    psi = np.concatenate([ends[:1], w.real, ends[1:]])
    smooth = np.diag(math.sqrt(SMOOTHING) * _N**3.0)
    a = np.zeros(len(_N))
    phi = theta
    for _ in range(MAX_STEPS):
        rows = np.vstack([np.cos(np.multiply.outer(phi, _N)), smooth])
        before_a = a
        a = np.linalg.lstsq(rows, np.concatenate([psi, np.zeros(len(_N))]), rcond=None)[0]
        if np.abs(a - before_a).max() < CONVERGED:
            return np.asarray(a)
        phi = theta + np.sin(np.multiply.outer(phi, _N)) @ a
    raise NotConverged("the inverse mapping of a 6-series form did not converge")


@cache
def mapping(family: str) -> Mapping:
    """The family's mapping, recovered from its published ordinates (see the module's docstring):
    Gauss-Newton steps, halved where one would not lower the misfit, from the inverse mapping of
    its reference form."""
    forms = published(family)
    reference = REFERENCE_THICKNESS_PERCENT
    if reference not in forms:
        reference = max(forms)
    tail_radius = TRAILING_EDGE_RADIUS.get(family, 0.0)
    smooth = np.diag(math.sqrt(SMOOTHING) * _N**3.0)

    def system(a: Vec) -> tuple[Vec, Vec]:
        rows, rhs = [smooth], [-smooth @ a]
        for percent, form in forms.items():
            at = _Form(a, percent / 100.0)
            y, by_a = at.heights(form[1:-1, 0])
            rows.append(by_a * (100.0 / percent))
            rhs.append((form[1:-1, 1] - y) * (100.0 / percent))
            if percent == reference:
                # The coefficients are the reference form's own: its scale is 1.
                rows.append(EXACT_WEIGHT * at.widest_by_a[None])
                rhs.append(np.array([EXACT_WEIGHT * (at.scale - 1.0) * percent / 200.0]))
                tail = _end_psi(tail_radius, at.chord)
        rows.append(EXACT_WEIGHT * _ALTERNATING[None])
        rhs.append(np.array([EXACT_WEIGHT * (tail - float(a @ _ALTERNATING))]))
        return np.vstack(rows), np.concatenate(rhs)

    a = _inverse_mapping(forms[reference], tail_radius)
    rows, rhs = system(a)
    for _ in range(MAX_STEPS):
        step = np.linalg.lstsq(rows, rhs, rcond=None)[0]
        misfit = float(rhs @ rhs)
        for _ in range(MAX_STEPS):
            try:
                new_rows, new_rhs = system(a + step)
            except NotConverged:  # a step too long for any form to be found there
                pass
            else:
                if float(new_rhs @ new_rhs) <= misfit or np.abs(step).max() < CONVERGED:
                    break
            step = step / 2.0
        a, rows, rhs = a + step, new_rows, new_rhs
        if np.abs(step).max() < STEP_CONVERGED:
            return Mapping(family, tuple(float(c) for c in a))
    raise NotConverged(f"the NACA {family}-series mapping did not converge")


def thickness_form(family: str, thickness: float, count: int) -> Vec:
    """The upper surface of the family's basic thickness form, `thickness` chords thick: rows
    (x, y) over the chord at `count` points evenly spaced around the circle, from the leading
    edge, (0, 0), to the trailing edge, (1, 0). The lower surface is its image."""
    out = mapping(family).outline(thickness, np.linspace(0.0, math.pi, count))
    if family in TRAILING_EDGE_RADIUS:
        _straighten(out, mapping(family), thickness)
    out[0] = 0.0, 0.0
    out[-1] = 1.0, 0.0
    return out


def _straighten(out: Vec, form: Mapping, thickness: float) -> None:
    """Give a 6A- form's points the shape NACA describes behind the first of `STRAIGHT_SIDE`: the
    straight side, and the round end that touches both sides and ends at x = 1."""
    fine = form.outline(thickness, np.linspace(0.0, math.pi, SIDE_POINTS))
    (x0, x1), (y0, y1) = STRAIGHT_SIDE, np.interp(STRAIGHT_SIDE, *fine.T)
    slope = (y1 - y0) / (x1 - x0)
    reached = y0 + slope * (1.0 - x0)  # the height the side would have at x = 1
    length = math.hypot(1.0, slope)
    radius = reached / (length + slope)
    center = 1.0 - radius
    x = out[:, 0]
    side, end = x > x0, x > center - radius * slope / length
    out[side, 1] = y0 + slope * (x[side] - x0)
    out[end, 1] = np.sqrt(np.maximum(radius**2 - (x[end] - center) ** 2, 0.0))


def mean_line(x: Vec, a: float, lift: float) -> tuple[Vec, Vec]:
    """The 6-series mean line for a design lift coefficient `lift`, whose load is uniform from the
    nose to x = a and falls evenly to 0 at the trailing edge (Report 824): its height at the chord
    fractions `x` and its slope there, held ahead of `NOSE_SLOPE_AT`."""
    if not 0.0 <= a <= 1.0:
        raise ValueError(f"a mean line's uniform load ends between x = 0 and 1, not at a = {a!r}")
    at = np.maximum(x, NOSE_SLOPE_AT)

    def u_log_u(u: Vec) -> Vec:
        safe = np.where(u > 0.0, u, 1.0)
        return np.asarray(u * np.log(safe))

    def log(u: Vec) -> Vec:
        return np.asarray(np.log(np.where(u > 0.0, u, 1.0)))

    if a == 1.0:
        scale = -lift / (4.0 * math.pi)
        return scale * (u_log_u(1.0 - x) + u_log_u(x)), scale * (log(at) - log(1.0 - at))
    g_a = 0.0 if a == 0.0 else a * a * (math.log(a) / 2.0 - 0.25)
    g = -(g_a + 0.25) / (1.0 - a)
    h = (1.0 - a) * (math.log(1.0 - a) / 2.0 - 0.25) + g

    def load(u: Vec) -> Vec:
        """(u^2 / 2) ln|u| - u^2 / 4, the load's part from its corner at u = 0."""
        return np.asarray(u * np.sign(u) * u_log_u(np.abs(u)) / 2.0 - u * u / 4.0)

    def d_load(u: Vec) -> Vec:
        return np.asarray(np.sign(u) * u_log_u(np.abs(u)))

    scale = lift / (2.0 * math.pi * (a + 1.0))
    y = scale * ((load(a - x) - load(1.0 - x)) / (1.0 - a) - u_log_u(x) + g - h * x)
    slope = scale * ((d_load(1.0 - at) - d_load(a - at)) / (1.0 - a) - log(at) - 1.0 - h)
    return y, slope


@cache
def _modified_line_straight_from() -> float:
    """Where the scaled a = 0.8 line's slope first falls to the modified line's end slope. Behind
    its corner the slope falls, then rises again at the trailing edge, so the first place is found
    by halving the stretch from the corner to midway."""
    low, high = MODIFIED_LINE_A, (MODIFIED_LINE_A + 1.0) / 2.0
    while high - low > CONVERGED:
        middle = (low + high) / 2.0
        slope = MODIFIED_LINE_FACTOR * mean_line(np.array([middle]), MODIFIED_LINE_A, 1.0)[1][0]
        low, high = (middle, high) if slope > MODIFIED_LINE_END_SLOPE else (low, middle)
    return high


def modified_mean_line(x: Vec, lift: float) -> tuple[Vec, Vec]:
    """The 6A- series' mean line, a = 0.8 (modified), for a design lift coefficient `lift`: its
    height and slope at the chord fractions `x`, straight near the trailing edge so that a cambered
    6A- section's sides stay straight there. As published, its height steps up by 5.9e-4 `lift` of
    the chord where the straight part starts (OQ-DES-OML81)."""
    y, slope = mean_line(x, MODIFIED_LINE_A, lift)
    y, slope = MODIFIED_LINE_FACTOR * y, MODIFIED_LINE_FACTOR * slope
    straight = x > _modified_line_straight_from()
    end = MODIFIED_LINE_END_SLOPE * lift
    return np.where(straight, end * (x - 1.0), y), np.where(straight, end, slope)


def ordinates(
    family: str, thickness: float, a: float | None, lift: float, count: int
) -> tuple[Vec, Vec]:
    """A cambered 6-series airfoil's upper and lower surfaces, rows (x, y) over the chord from the
    leading edge to the trailing edge, each of `count` points: the thickness form laid
    perpendicular to the mean line `a`, or the modified a = 0.8 line where `a` is None."""
    form = thickness_form(family, thickness, count)
    x, half = form.T
    y, slope = modified_mean_line(x, lift) if a is None else mean_line(x, a, lift)
    length = np.hypot(1.0, slope)
    off = np.column_stack([-slope, np.ones(len(x))]) * (half / length)[:, None]
    line = np.column_stack([x, y])
    return line + off, line - off
