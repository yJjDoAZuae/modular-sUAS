"""The gentlest steepest ramp for a spiral corner's transition, as a cubic and as PH curves.

OQ-DES-OML13 decided each transition of a spiral-transition rounded rectangle (oml.md section 3.6)
is one planar cubic whose free numbers minimize its peak rate of curvature change dkappa/ds at the
given transition length, subject to monotone curvature. OQ-DES-OML14's alternative 2 replaces the
cubic by a Pythagorean-hodograph (PH) quintic, the lowest-degree polynomial curve whose unit normal
is rational, so that the lengthwise loft field is exact on the transition. Whether that costs or
gains ramp quality was unknown; this measures it, and the PH septic beside it, the next PH degree.

Every family is written in a frame with x along the side from where the transition starts and y
toward the inside of the corner, in units of the arc radius R: the whole transition scales with R,
so every result depends only on L_t / R (oml.md section 3.6).

- **Cubic**: poles (0,0), (a,0), (a+b,0), (a+b,0) + c (cos phi, sin phi), with b = 3 c^2 /
  (2 sin phi) so the end curvature is exactly 1/R. Free: phi and c; a is solved from the length.
- **PH quintic**: hodograph w(t)^2 with w a complex quadratic in Bernstein form. w0 and w1 real
  give the start tangent along the side and zero start curvature; w2 = rho e^{i phi/2} gives the
  end tangent; the end curvature fixes w1 = rho^3 / (4 sin(phi/2)). Free: phi and rho; w0 is solved
  from the length. Two free numbers, as for the cubic.
- **PH septic**: w a complex cubic; w0, w1 real; w3 = rho e^{i phi/2}; the end curvature fixes
  Im(w2). Free: phi, rho, w1 and Re(w2); w0 is solved from the length. Its start is seeded from
  the quintic's optimum degree-elevated, which it contains, so it can only do as well or better.

The objective is the peak dkappa/ds times L_t R, the ratio to a linear curvature ramp of the same
length (a clothoid), which is the least peak any monotone ramp from 0 to 1/R over L_t can have.
Infeasible shapes (curvature not monotone, a pole order reversed, no length solution) are
penalized. The optimizer is a multistart Nelder-Mead on a dense sample of t, and the reported peak
is re-evaluated on a finer sample.

Also measured, for the questions the choice raises:

- the cubic optimum's ratio of largest to smallest parameter speed, the prerequisite OQ-DES-OML14
  names for its alternative 3 (the unnormalized hodograph normal);
- how closely the PH quintic optimum is held by cubic segments, which is how OpenVSP's cubic
  `EDIT_CURVE` would receive it: each segment is the cubic Hermite interpolant of the quintic over
  an equal share of its parameter, and the error is the largest distance from the quintic and the
  largest curvature difference at the same parameter, as fractions of R and 1/R.

Writes doc/data/oml14_spiral_transition_shapes.csv and
doc/data/oml14_spiral_transition_vsp_cubics.csv, anchored to this file.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_DATA = _HERE.parents[3] / "doc" / "data"

#: Transition lengths L_t / R measured: from a short transition to one twice the radius.
LENGTHS = (0.25, 0.5, 0.75, 1.0, 1.132, 1.5, 2.0)
#: Parameter samples while optimizing, and when reporting the optimum.
SAMPLES_SEARCH = 1201
SAMPLES_REPORT = 40001
#: dkappa/ds below this (in 1/R^2) counts as a fall in curvature.
MONOTONE_TOL = -1e-9
#: Penalty floor for an infeasible shape, above any feasible ratio.
INFEASIBLE = 1e3
#: Gauss-Legendre nodes for path length; exact for the PH speeds, converged for the cubic's.
_GL_X, _GL_W = np.polynomial.legendre.leggauss(64)


@dataclass(frozen=True)
class Profile:
    """A transition's sampled geometry, in units of R."""

    t: np.ndarray
    point: np.ndarray  # (n, 2)
    speed: np.ndarray  # |C'(t)|
    kappa: np.ndarray  # curvature
    dkappa_ds: np.ndarray


def _bernstein(n: int, t: np.ndarray) -> np.ndarray:
    """Bernstein basis of degree n at t, shape (len(t), n + 1)."""
    k = np.arange(n + 1)
    binom = np.array([math.comb(n, i) for i in k], dtype=float)
    return binom * t[:, None] ** k * (1.0 - t[:, None]) ** (n - k)


def _diff(c: np.ndarray) -> np.ndarray:
    """Bezier coefficients of the derivative."""
    return (len(c) - 1) * np.diff(c, axis=0)


def _eval(c: np.ndarray, t: np.ndarray) -> np.ndarray:
    return _bernstein(len(c) - 1, t) @ c


def _cross(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]


# --- the cubic ---------------------------------------------------------------------------------


def cubic_poles(a: float, c: float, phi: float) -> np.ndarray:
    b = 3.0 * c * c / (2.0 * math.sin(phi))
    return np.array(
        [[0.0, 0.0], [a, 0.0], [a + b, 0.0], [a + b + c * math.cos(phi), c * math.sin(phi)]]
    )


def curve_length(poles: np.ndarray) -> float:
    d = _diff(poles)
    t = 0.5 * (_GL_X + 1.0)
    return float(0.5 * np.sum(_GL_W * np.linalg.norm(_eval(d, t), axis=1)))


def cubic_profile(poles: np.ndarray, t: np.ndarray) -> Profile:
    d1 = _diff(poles)
    d2 = _diff(d1)
    d3 = _diff(d2)
    p, v, acc, jerk = _eval(poles, t), _eval(d1, t), _eval(d2, t), _eval(d3, t)
    sp = np.linalg.norm(v, axis=1)
    cr = _cross(v, acc)
    kappa = cr / sp**3
    dk_dt = (_cross(v, jerk) * sp**2 - 3.0 * cr * np.sum(v * acc, axis=1)) / sp**5
    return Profile(t, p, sp, kappa, dk_dt / sp)


def solve_cubic(phi: float, c: float, length: float) -> np.ndarray | None:
    """The cubic of this phi and c with path length `length`, or None if none exists.

    The length grows with a (the straight run before the bend), so it is found by bisection.
    """
    lo, hi = 0.0, length
    if curve_length(cubic_poles(lo, c, phi)) > length:
        return None
    if curve_length(cubic_poles(hi, c, phi)) < length:
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if curve_length(cubic_poles(mid, c, phi)) < length:
            lo = mid
        else:
            hi = mid
    return cubic_poles(0.5 * (lo + hi), c, phi)


# --- PH curves ---------------------------------------------------------------------------------


def ph_points(w: np.ndarray) -> np.ndarray:
    """Bezier poles of the PH curve whose hodograph is w(t)^2, starting at the origin.

    The hodograph's Bernstein coefficients are the product of w with itself; the curve's poles are
    their running sum divided by the curve's degree.
    """
    n = len(w) - 1
    h = np.zeros(2 * n + 1, dtype=complex)
    for i in range(n + 1):
        for j in range(n + 1):
            h[i + j] += math.comb(n, i) * math.comb(n, j) * w[i] * w[j]
    h /= np.array([math.comb(2 * n, k) for k in range(2 * n + 1)])
    p = np.concatenate([[0.0], np.cumsum(h) / (2 * n + 1)])
    return np.column_stack([p.real, p.imag])


def ph_length(w: np.ndarray) -> float:
    """Path length: the integral of |w|^2, exact by Gauss-Legendre."""
    t = 0.5 * (_GL_X + 1.0)
    return float(0.5 * np.sum(_GL_W * np.abs(_eval(w, t)) ** 2))


def ph_profile(w: np.ndarray, t: np.ndarray) -> Profile:
    d1 = _diff(w)
    d2 = _diff(d1) if len(w) > 2 else np.zeros(1, dtype=complex)
    wv, w1, w2 = _eval(w, t), _eval(d1, t), _eval(d2, t)
    sigma = np.abs(wv) ** 2
    im1 = np.imag(np.conj(wv) * w1)
    kappa = 2.0 * im1 / sigma**2
    dsigma = 2.0 * np.real(np.conj(wv) * w1)
    dk_dt = 2.0 * (np.imag(np.conj(wv) * w2) * sigma - 2.0 * im1 * dsigma) / sigma**3
    return Profile(t, _eval(ph_points(w), t), sigma, kappa, dk_dt / sigma)


def solve_w0(w_rest: Callable[[float], np.ndarray], length: float) -> np.ndarray | None:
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


def ph_quintic(phi: float, rho: float, length: float) -> np.ndarray | None:
    h = 0.5 * phi
    w1 = rho**3 / (4.0 * math.sin(h))
    w2 = rho * complex(math.cos(h), math.sin(h))
    return solve_w0(lambda x: np.array([x, w1, w2], dtype=complex), length)


def ph_septic(phi: float, rho: float, w1: float, x2: float, length: float) -> np.ndarray | None:
    h = 0.5 * phi
    w3 = rho * complex(math.cos(h), math.sin(h))
    # End curvature 1: -6 Im(conj(w3) w2) / rho^4 = 1.
    y2 = (x2 * math.sin(h) - rho**3 / 6.0) / math.cos(h)
    return solve_w0(lambda x: np.array([x, w1, complex(x2, y2), w3], dtype=complex), length)


def elevate(w: np.ndarray) -> np.ndarray:
    """Degree-elevate a complex Bezier polynomial by one: the same curve, one more coefficient."""
    n = len(w) - 1
    out = np.empty(n + 2, dtype=complex)
    out[0], out[-1] = w[0], w[-1]
    for i in range(1, n + 1):
        out[i] = (i * w[i - 1] + (n + 1 - i) * w[i]) / (n + 1)
    return out


# --- the objective and the search --------------------------------------------------------------


def ramp_ratio(prof: Profile, length: float) -> float:
    """Peak dkappa/ds over a linear ramp's, or a penalty if curvature is not monotone."""
    worst = float(np.min(prof.dkappa_ds))
    if worst < MONOTONE_TOL or not np.all(np.isfinite(prof.dkappa_ds)):
        return INFEASIBLE - worst
    if abs(prof.kappa[0]) > 1e-9 or abs(prof.kappa[-1] - 1.0) > 1e-6:
        return INFEASIBLE + 1.0
    return float(np.max(prof.dkappa_ds)) * length


def nelder_mead(
    f: Callable[[np.ndarray], float], x0: np.ndarray, step: np.ndarray, iters: int = 600
) -> tuple[np.ndarray, float]:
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


@dataclass(frozen=True)
class Result:
    family: str
    length: float
    ratio: float
    phi: float
    end: np.ndarray
    speed_ratio: float
    shape: np.ndarray  # cubic poles, or the PH hodograph's w


T_SEARCH = np.linspace(0.0, 1.0, SAMPLES_SEARCH)
T_REPORT = np.linspace(0.0, 1.0, SAMPLES_REPORT)


def _report(family: str, length: float, shape: np.ndarray, profile_of) -> Result:  # noqa: ANN001
    prof = profile_of(shape, T_REPORT)
    end = prof.point[-1]
    # The end tangent exactly: the cubic's last leg, or a PH curve's w(1)^2.
    if family == "cubic":
        leg = shape[-1] - shape[-2]
        phi = math.atan2(leg[1], leg[0])
    else:
        phi = 2.0 * float(np.angle(shape[-1]))
    return Result(
        family,
        length,
        ramp_ratio(prof, length),
        phi,
        end,
        float(prof.speed.max() / prof.speed.min()) if family == "cubic" else float("nan"),
        shape,
    )


def best_cubic(length: float) -> Result:
    phi_c = 0.5 * length  # a clothoid's turn

    def shape(x: np.ndarray) -> np.ndarray | None:
        phi, c = x[0] * phi_c, x[1] * length
        if not (0.0 < phi < math.pi / 2 and c > 0.0):
            return None
        return solve_cubic(phi, c, length)

    def f(x: np.ndarray) -> float:
        p = shape(x)
        return INFEASIBLE * 2 if p is None else ramp_ratio(cubic_profile(p, T_SEARCH), length)

    grid = [np.array([u, v]) for u in np.linspace(0.6, 1.6, 21) for v in np.linspace(0.05, 0.9, 18)]
    starts = sorted(grid, key=f)[:6]
    best = min((nelder_mead(f, s, np.array([0.05, 0.03])) for s in starts), key=lambda r: r[1])
    poles = shape(best[0])
    assert poles is not None
    return _report("cubic", length, poles, cubic_profile)


def best_ph_quintic(length: float) -> Result:
    phi_c = 0.5 * length

    def shape(x: np.ndarray) -> np.ndarray | None:
        phi, rho = x[0] * phi_c, x[1] * math.sqrt(length)
        if not (0.0 < phi < math.pi / 2 and rho > 0.0):
            return None
        return ph_quintic(phi, rho, length)

    def f(x: np.ndarray) -> float:
        w = shape(x)
        return INFEASIBLE * 2 if w is None else ramp_ratio(ph_profile(w, T_SEARCH), length)

    grid = [np.array([u, v]) for u in np.linspace(0.6, 1.6, 21) for v in np.linspace(0.2, 1.6, 29)]
    starts = sorted(grid, key=f)[:6]
    best = min((nelder_mead(f, s, np.array([0.05, 0.05])) for s in starts), key=lambda r: r[1])
    w = shape(best[0])
    assert w is not None
    return _report("ph_quintic", length, w, ph_profile)


def best_ph_septic(length: float, quintic: Result, seed: int = 0) -> Result:
    phi_c = 0.5 * length
    s = math.sqrt(length)

    def shape(x: np.ndarray) -> np.ndarray | None:
        phi, rho = x[0] * phi_c, x[1] * s
        if not (0.0 < phi < math.pi / 2 and rho > 0.0):
            return None
        return ph_septic(phi, rho, x[2] * s, x[3] * s, length)

    def f(x: np.ndarray) -> float:
        w = shape(x)
        return INFEASIBLE * 2 if w is None else ramp_ratio(ph_profile(w, T_SEARCH), length)

    # The quintic's optimum, elevated: (w0, w1, w2) -> (w0, (w0 + 2 w1)/3, (2 w1 + w2)/3, w2).
    we = elevate(quintic.shape)
    x0 = np.array(
        [
            quintic.phi / phi_c,
            abs(we[3]) / s,
            we[1].real / s,
            we[2].real / s,
        ]
    )
    rng = np.random.default_rng(seed)
    starts = [x0] + [x0 * (1.0 + 0.15 * rng.standard_normal(4)) for _ in range(15)]
    runs = [nelder_mead(f, st, 0.05 * np.abs(x0) + 0.01, iters=1500) for st in starts]
    xb, _ = min(runs, key=lambda r: r[1])
    xb, _ = nelder_mead(f, xb, 0.01 * np.abs(xb) + 0.002, iters=1500)
    w = shape(xb)
    assert w is not None
    return _report("ph_septic", length, w, ph_profile)


# --- holding the quintic with cubics, as OpenVSP's EDIT_CURVE would -------------------------------


def cubic_hold(w: np.ndarray, segments: int) -> tuple[float, float]:
    """Largest distance (in R) and curvature difference (in 1/R) of a C1 piecewise-cubic hold.

    Each segment is the cubic Hermite interpolant of the quintic over an equal share of its
    parameter, so the hold passes through the quintic with its tangent at every segment joint.
    """
    t = T_REPORT
    prof = ph_profile(w, t)
    poles = ph_points(w)
    d1 = _diff(poles)
    dist = 0.0
    dk = 0.0
    edges = np.linspace(0.0, 1.0, segments + 1)
    for t0, t1 in zip(edges[:-1], edges[1:], strict=True):
        h = t1 - t0
        p0, p1 = _eval(poles, np.array([t0, t1]))
        m0, m1 = _eval(d1, np.array([t0, t1])) * h
        hermite = np.array([p0, p0 + m0 / 3.0, p1 - m1 / 3.0, p1])
        mask = (t >= t0) & (t <= t1)
        u = (t[mask] - t0) / h
        approx = cubic_profile(hermite, u)
        dist = max(dist, float(np.max(np.linalg.norm(approx.point - prof.point[mask], axis=1))))
        dk = max(dk, float(np.max(np.abs(approx.kappa - prof.kappa[mask]))))
    return dist, dk


def main() -> None:
    rows: list[dict[str, object]] = []
    holds: list[dict[str, object]] = []
    for length in LENGTHS:
        cu = best_cubic(length)
        q5 = best_ph_quintic(length)
        q7 = best_ph_septic(length, q5)
        for r in (cu, q5, q7):
            rows.append(
                {
                    "L_t_over_R": length,
                    "family": r.family,
                    "peak_over_linear_ramp": round(r.ratio, 4),
                    "turn_phi_deg": round(math.degrees(r.phi), 3),
                    "end_X_over_R": round(float(r.end[0]), 4),
                    "end_Y_over_R": round(float(r.end[1]), 4),
                    "cubic_speed_max_over_min": (
                        "" if math.isnan(r.speed_ratio) else round(r.speed_ratio, 3)
                    ),
                }
            )
            print(
                f"L/R={length:5.3f} {r.family:10s} peak/linear={r.ratio:7.4f} "
                f"phi={math.degrees(r.phi):6.2f} deg  X={r.end[0]:.4f} Y={r.end[1]:.4f}"
                + ("" if math.isnan(r.speed_ratio) else f"  speed max/min={r.speed_ratio:.3f}")
            )
        for n in (1, 2, 4):
            dist, dk = cubic_hold(q5.shape, n)
            holds.append(
                {
                    "L_t_over_R": length,
                    "cubic_segments": n,
                    "max_distance_over_R": f"{dist:.2e}",
                    "max_curvature_error_over_inv_R": f"{dk:.2e}",
                }
            )
            print(f"    PH quintic held by {n} cubic(s): distance {dist:.2e} R, kappa {dk:.2e}/R")
    _DATA.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("oml14_spiral_transition_shapes.csv", rows),
        ("oml14_spiral_transition_vsp_cubics.csv", holds),
    ):
        with (_DATA / name).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)


if __name__ == "__main__":
    main()
