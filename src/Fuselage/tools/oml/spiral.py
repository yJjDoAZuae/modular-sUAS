"""The spiral corner's transition: the Pythagorean-hodograph quintic of least peak dkappa/ds.

A spiral-transition rounded rectangle (oml.md section 3.6) rounds each corner with a transition, an
arc of radius R and a mirrored transition. Along a transition the curvature rises monotonically
from zero, where it leaves the straight side, to exactly 1/R, where it meets the arc. Each
transition is a planar PH quintic (OQ-DES-OML14): its derivative is w(t)^2 for a complex quadratic
w, so its speed |w|^2 is a polynomial and its unit normal is rational, which keeps the loft's
lengthwise field exact on it.

A transition's whole shape scales with R, so everything here is in units of R: a transition is a
function of L_t / R alone and is computed once per value (`transition`), its two free numbers
chosen for the least peak dkappa/ds subject to monotone curvature (OQ-DES-OML13). A corner that
turns too little to leave room for an arc instead has two transitions meeting on its bisector, each
turning half the corner with its end curvature free below 1/R (`no_arc_transition`). The frame of a
transition has x along the side from where the transition starts and y toward the inside of the
corner, so it turns counterclockwise; a section that runs the other way reflects it.

The search is a multistart Nelder-Mead over a dense sample of the curve, as in the study that chose
the rule (oml_station_study/spiral_transition.py), whose numbers this reproduces. It is a local
search: the optimum is the best found, not a proven global one.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

ComplexArray = NDArray[np.complex128]
Array = NDArray[np.float64]

#: Parameter samples while searching, and when reporting a transition's peak.
SAMPLES_SEARCH = 1201
SAMPLES_REPORT = 40001
#: dkappa/ds below this (in 1/R^2) counts as curvature falling: a transition must not.
MONOTONE_TOL = -1e-9
#: How far a transition's end curvature may be from the 1/R it is solved for, in 1/R.
END_CURVATURE_TOL = 1e-6
#: Penalty floor for an infeasible shape, above any feasible ratio.
INFEASIBLE = 1e3
#: Gauss-Legendre nodes for path length: exact for a PH quintic's degree-4 speed.
_GL_X, _GL_W = np.polynomial.legendre.leggauss(16)


# --------------------------------------------------------------------------------- polynomials


def bernstein(n: int, t: Array) -> Array:
    """The Bernstein basis of degree n at each t, shape (len(t), n + 1)."""
    k = np.arange(n + 1)
    binom = np.array([math.comb(n, i) for i in k], dtype=float)
    return binom * t[:, None] ** k * (1.0 - t[:, None]) ** (n - k)


def bezier_derivative(c: NDArray) -> NDArray:
    """The Bezier coefficients of a Bezier polynomial's derivative."""
    return (len(c) - 1) * np.diff(c, axis=0)


def bezier_eval(c: NDArray, t: Array) -> NDArray:
    return bernstein(len(c) - 1, t) @ c


def ph_poles(w: ComplexArray) -> Array:
    """The Bezier poles, (2n + 2) x 2, of the PH curve whose hodograph is w(t)^2, from the origin.

    w(t)^2 has Bernstein coefficients that are the products of w's with itself; the curve's poles
    are their running sum over the curve's degree.
    """
    n = len(w) - 1
    h = np.zeros(2 * n + 1, dtype=complex)
    for i in range(n + 1):
        for j in range(n + 1):
            h[i + j] += math.comb(n, i) * math.comb(n, j) * w[i] * w[j]
    h /= np.array([math.comb(2 * n, k) for k in range(2 * n + 1)])
    p = np.concatenate([[0.0], np.cumsum(h) / (2 * n + 1)])
    return np.column_stack([p.real, p.imag])


def ph_length(w: ComplexArray, upto: float = 1.0) -> float:
    """Path length from t = 0 to `upto`: the integral of the polynomial speed |w|^2, exactly."""
    t = 0.5 * upto * (_GL_X + 1.0)
    return float(0.5 * upto * np.sum(_GL_W * np.abs(bezier_eval(w, t)) ** 2))


@dataclass(frozen=True)
class Profile:
    """A transition's curvature and its rate along the curve, sampled in t, in units of R."""

    kappa: Array
    dkappa_ds: Array


def ph_profile(w: ComplexArray, t: Array) -> Profile:
    """Exact curvature and dkappa/ds of the PH curve: kappa = 2 Im(conj(w) w') / |w|^4."""
    d1 = bezier_derivative(w)
    d2 = bezier_derivative(d1)
    wv, w1, w2 = bezier_eval(w, t), bezier_eval(d1, t), bezier_eval(d2, t)
    sigma = np.abs(wv) ** 2
    im1 = np.imag(np.conj(wv) * w1)
    kappa = 2.0 * im1 / sigma**2
    dsigma = 2.0 * np.real(np.conj(wv) * w1)
    dk_dt = 2.0 * (np.imag(np.conj(wv) * w2) * sigma - 2.0 * im1 * dsigma) / sigma**3
    return Profile(kappa, dk_dt / sigma)


def solve_w0(w_rest: Callable[[float], ComplexArray], length: float) -> ComplexArray | None:
    """The hodograph with positive real w0 whose curve has path length `length`.

    The length is a quadratic in w0, found from three evaluations; its larger root is taken.
    """
    l0, lp, lm = (ph_length(w_rest(x)) for x in (0.0, 1.0, -1.0))
    qa = 0.5 * (lp + lm) - l0
    qb = 0.5 * (lp - lm)
    qc = l0 - length
    disc = qb * qb - 4.0 * qa * qc
    if qa <= 0.0 or disc < 0.0:
        return None
    root = (-qb + math.sqrt(disc)) / (2.0 * qa)
    if root <= 0.0:
        return None
    return w_rest(root)


def ph_quintic(turn: float, rho: float, end_curvature: float, length: float) -> ComplexArray | None:
    """The PH quintic of this length turning `turn`, ending at `end_curvature` (1/R units).

    w0 and w1 real give a start along the side with zero curvature; w2 = rho e^{i turn/2} gives the
    end tangent; the end curvature fixes w1 = end_curvature rho^3 / (4 sin(turn/2))
    (oml_loft.md section 3.3). w0 then follows from the length.
    """
    h = 0.5 * turn
    w1 = end_curvature * rho**3 / (4.0 * math.sin(h))
    w2 = rho * complex(math.cos(h), math.sin(h))
    return solve_w0(lambda x: np.array([x, w1, w2], dtype=complex), length)


def nelder_mead(
    f: Callable[[Array], float], x0: Array, step: Array, iters: int = 600
) -> tuple[Array, float]:
    """A plain Nelder-Mead; the objective is a sampled maximum, so no gradient is used."""
    n = len(x0)
    simplex = [x0] + [x0 + step[i] * np.eye(n)[i] for i in range(n)]
    vals = [f(x) for x in simplex]
    for _ in range(iters):
        order = np.argsort(vals)
        simplex = [simplex[i] for i in order]
        vals = [vals[i] for i in order]
        centroid = np.mean(simplex[:-1], axis=0)
        xr = centroid + (centroid - simplex[-1])
        fr = f(xr)
        if fr < vals[0]:
            xe = centroid + 2.0 * (centroid - simplex[-1])
            fe = f(xe)
            simplex[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            simplex[-1], vals[-1] = xr, fr
        else:
            xc = centroid + 0.5 * (simplex[-1] - centroid)
            fc = f(xc)
            if fc < vals[-1]:
                simplex[-1], vals[-1] = xc, fc
            else:
                simplex = [simplex[0] + 0.5 * (x - simplex[0]) for x in simplex]
                vals = [f(x) for x in simplex]
        if max(vals) - min(vals) < 1e-10:
            break
    best = int(np.argmin(vals))
    return simplex[best], vals[best]


# ---------------------------------------------------------------------------- the transition


@dataclass(frozen=True)
class Transition:
    """One transition, in units of R, in its own frame (x along the side, y toward the inside).

    `peak_ratio` is the peak dkappa/ds over the least any monotone ramp of the same length and
    turn can have: a linear ramp's 1/(R L_t) with an arc, 2 tau / L_t^2 without one.
    """

    w: ComplexArray
    length: float  # L_t / R
    turn: float  # rad
    end_curvature: float  # 1/R
    peak_ratio: float

    @property
    def poles(self) -> Array:
        """Its Bezier poles, 6 x 2, from (0, 0)."""
        return ph_poles(self.w)

    @property
    def end(self) -> Array:
        """Where it ends, (X, Y)."""
        return self.poles[-1]


T_SEARCH = np.linspace(0.0, 1.0, SAMPLES_SEARCH)
T_REPORT = np.linspace(0.0, 1.0, SAMPLES_REPORT)


def _monotone_peak(prof: Profile) -> float | None:
    """The peak dkappa/ds, or None where curvature falls anywhere or the sample is not finite."""
    if not np.all(np.isfinite(prof.dkappa_ds)) or float(np.min(prof.dkappa_ds)) < MONOTONE_TOL:
        return None
    if abs(float(prof.kappa[0])) > 1e-9:
        return None
    return float(np.max(prof.dkappa_ds))


@functools.cache
def transition(length: float) -> Transition:
    """The transition of path length `length` (in R) ending at curvature 1/R with the least peak
    dkappa/ds, subject to curvature rising monotonically and never above 1/R (OQ-DES-OML13).

    Its turn phi is an output. Raises ValueError where no monotone transition is found.
    """
    if not length > 0.0:
        raise ValueError(f"transition length {length!r} R must be positive")
    phi_c = 0.5 * length  # a clothoid's turn, the natural scale of phi

    def shape(x: Array) -> ComplexArray | None:
        phi, rho = x[0] * phi_c, x[1] * math.sqrt(length)
        if not (0.0 < phi < math.pi / 2 and rho > 0.0):
            return None
        return ph_quintic(phi, rho, 1.0, length)

    def f(x: Array) -> float:
        w = shape(x)
        if w is None:
            return 2.0 * INFEASIBLE
        prof = ph_profile(w, T_SEARCH)
        peak = _monotone_peak(prof)
        if peak is None or abs(float(prof.kappa[-1]) - 1.0) > END_CURVATURE_TOL:
            return INFEASIBLE
        return peak * length

    grid = [np.array([u, v]) for u in np.linspace(0.6, 1.6, 21) for v in np.linspace(0.2, 1.6, 29)]
    starts = sorted(grid, key=f)[:6]
    best = min((nelder_mead(f, s, np.array([0.05, 0.05])) for s in starts), key=lambda r: r[1])
    if best[1] >= INFEASIBLE:
        raise ValueError(f"no monotone transition of length {length!r} R was found")
    w = shape(best[0])
    assert w is not None
    prof = ph_profile(w, T_REPORT)
    peak = _monotone_peak(prof)
    if peak is None:
        raise ValueError(f"the transition of length {length!r} R is not monotone when refined")
    turn = 2.0 * float(np.angle(w[-1]))  # exact: the end tangent is w2^2
    return Transition(w, length, turn, float(prof.kappa[-1]), peak * length)


@functools.cache
def no_arc_transition(length: float, turn: float) -> Transition:
    """The transition of a corner too shallow for an arc: path length `length` (in R) turning
    `turn`, half the corner, with its end curvature free but never above 1/R, chosen for the least
    peak dkappa/ds subject to monotone curvature (oml.md section 3.6).

    Raises ValueError where no monotone transition is found.
    """
    if not length > 0.0 or not 0.0 < turn < math.pi / 2:
        raise ValueError(f"no-arc transition of length {length!r} R and turn {turn!r} rad")
    scale = math.sqrt(length)
    k_lin = 2.0 * turn / length  # a linear ramp's end curvature for this turn

    def shape(x: Array) -> ComplexArray | None:
        if x[0] <= 0.0 or not 0.0 < x[1] * k_lin <= 1.0:
            return None
        return ph_quintic(turn, x[0] * scale, x[1] * k_lin, length)

    def f(x: Array) -> float:
        w = shape(x)
        if w is None:
            return 2.0 * INFEASIBLE
        prof = ph_profile(w, T_SEARCH)
        peak = _monotone_peak(prof)
        if peak is None or float(prof.kappa[-1]) > 1.0 + 1e-9:
            return INFEASIBLE
        return peak * length**2 / (2.0 * turn)

    grid = [
        np.array([u, v])
        for u in np.linspace(0.1, 2.5, 49)
        for v in np.linspace(0.5, min(1.5, 1.0 / k_lin), 21)
    ]
    starts = sorted(grid, key=f)[:6]
    best = min((nelder_mead(f, s, np.array([0.03, 0.03])) for s in starts), key=lambda r: r[1])
    if best[1] >= INFEASIBLE:
        raise ValueError(
            f"no monotone transition of length {length!r} R turning {turn!r} rad was found"
        )
    w = shape(best[0])
    assert w is not None
    prof = ph_profile(w, T_REPORT)
    peak = _monotone_peak(prof)
    if peak is None:
        raise ValueError(f"the no-arc transition of length {length!r} R is not monotone")
    return Transition(w, length, turn, float(prof.kappa[-1]), peak * length**2 / (2.0 * turn))


@dataclass(frozen=True)
class CornerShape:
    """A spiral corner of turn Theta in units of R: its transition, and its arc's turn (0 where the
    corner is too shallow for an arc, in which case the transition turns Theta / 2)."""

    transition: Transition
    arc_turn: float  # rad
    setback: float  # T / R: from the corner's virtual vertex back along a side to the transition


def corner(length: float, corner_turn: float) -> CornerShape:
    """The spiral corner of transition length `length` (in R) turning `corner_turn` (rad).

    The setback is T(Theta) of oml.md section 3.6: X - sin(phi) + (Y + cos(phi)) tan(Theta / 2)
    with an arc, which with the arc's turn zero reduces to X + Y tan(Theta / 2), the setback of two
    transitions meeting on the bisector.
    """
    if not 0.0 < corner_turn < math.pi:
        raise ValueError(f"corner turn {corner_turn!r} rad must be in (0, pi)")
    tr = transition(length)
    if corner_turn >= 2.0 * tr.turn:
        x, y = tr.end
        t = x - math.sin(tr.turn) + (y + math.cos(tr.turn)) * math.tan(corner_turn / 2)
        return CornerShape(tr, corner_turn - 2.0 * tr.turn, t)
    shallow = no_arc_transition(length, corner_turn / 2)
    x, y = shallow.end
    return CornerShape(shallow, 0.0, x + y * math.tan(corner_turn / 2))
