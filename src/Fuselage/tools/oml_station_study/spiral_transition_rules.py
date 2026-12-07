"""The PH quintic transition under each of OQ-DES-OML13's rules, and at a corner with no arc.

OQ-DES-OML14 made each transition of a spiral-transition rounded rectangle (oml.md section 3.6) a
planar Pythagorean-hodograph (PH) quintic, with two free numbers once its length is fixed: its
turn phi and its end parameter rho. OQ-DES-OML13 asks which rule chooses them. spiral_transition.py
measured only its alternative 1, the least peak dkappa/ds. This measures the other two, and the
case every alternative must also cover:

- **Alternative 2, the least total ramp:** minimize J = integral of (dkappa/ds)^2 ds. Reported as
  J L_t R^2, its ratio to a linear ramp's 1 / (R^2 L_t), which by the Cauchy-Schwarz inequality is
  the least any ramp from 0 to 1/R over L_t can have. Each optimum is scored under both objectives,
  so what each rule costs under the other's measure is read directly.
- **Alternative 3, the turn written:** phi fixed at a multiple of alternative 1's, and rho chosen
  by alternative 1's objective. Reports the peak over a linear ramp's at each multiple, and the
  range of phi for which any monotone transition of that length exists.
- **A corner with no arc:** a corner turning Theta below 2 phi has two transitions meeting with no
  arc between them, each turning tau = Theta / 2 with its end curvature kappa_e free below 1/R.
  The rule's objective then has a different bound: with kappa(0) = 0 and dkappa/ds <= M, the turn
  over L_t is at most M L_t^2 / 2, so no transition has a peak below 2 tau / L_t^2. Reports the
  quintic's least peak over that bound, and its end curvature, under alternative 1's objective.

Everything is in units of R, the arc radius, as in spiral_transition.py, whose quintic, profile and
search it reuses. Writes doc/data/oml13_spiral_transition_rules.csv,
doc/data/oml13_spiral_transition_written_turn.csv and doc/data/oml13_spiral_transition_no_arc.csv,
anchored to this file.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable

import numpy as np
import spiral_transition as st

#: Multiples of alternative 1's turn at which alternative 3 is reported.
TURN_FACTORS = (0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2)
#: Step of the scan for the range of turns that admit a monotone transition.
FEASIBLE_STEP = 0.01
#: A no-arc corner's transition turn tau, as a fraction of alternative 1's turn phi.
NO_ARC_FRACTIONS = (0.25, 0.5, 0.75, 0.9)


def total_ramp_ratio(prof: st.Profile, length: float) -> float:
    """J L_t over a linear ramp's, or a penalty if curvature is not monotone or misses 1/R."""
    worst = float(np.min(prof.dkappa_ds))
    if worst < st.MONOTONE_TOL or not np.all(np.isfinite(prof.dkappa_ds)):
        return st.INFEASIBLE - worst
    if abs(prof.kappa[0]) > 1e-9 or abs(prof.kappa[-1] - 1.0) > 1e-6:
        return st.INFEASIBLE + 1.0
    # ds = sigma dt.
    j = float(np.trapezoid(prof.dkappa_ds**2 * prof.speed, prof.t))
    return j * length


def _quintic_search(
    length: float, objective: Callable[[st.Profile, float], float]
) -> tuple[np.ndarray, float]:
    """The quintic of this length minimizing `objective`, over phi and rho, as in
    spiral_transition.best_ph_quintic."""
    phi_c = 0.5 * length

    def shape(x: np.ndarray) -> np.ndarray | None:
        phi, rho = x[0] * phi_c, x[1] * math.sqrt(length)
        if not (0.0 < phi < math.pi / 2 and rho > 0.0):
            return None
        return st.ph_quintic(phi, rho, length)

    def f(x: np.ndarray) -> float:
        w = shape(x)
        return st.INFEASIBLE * 2 if w is None else objective(st.ph_profile(w, st.T_SEARCH), length)

    grid = [np.array([u, v]) for u in np.linspace(0.6, 1.6, 21) for v in np.linspace(0.2, 1.6, 29)]
    starts = sorted(grid, key=f)[:6]
    best = min((st.nelder_mead(f, s, np.array([0.05, 0.05])) for s in starts), key=lambda r: r[1])
    w = shape(best[0])
    assert w is not None
    return w, 2.0 * float(np.angle(w[-1]))


def best_at_turn(phi: float, length: float) -> tuple[float, np.ndarray] | None:
    """The least peak ratio of a quintic of this turn and length, over rho; None if none is
    monotone."""
    s = math.sqrt(length)

    def f(x: np.ndarray) -> float:
        if x[0] <= 0.0:
            return st.INFEASIBLE * 2
        w = st.ph_quintic(phi, x[0] * s, length)
        if w is None:
            return st.INFEASIBLE * 2
        return st.ramp_ratio(st.ph_profile(w, st.T_SEARCH), length)

    grid = [np.array([v]) for v in np.linspace(0.05, 2.5, 99)]
    vals = [f(x) for x in grid]
    if min(vals) >= st.INFEASIBLE:
        return None
    starts = [grid[i] for i in np.argsort(vals)[:3]]
    xb, fb = min((st.nelder_mead(f, x, np.array([0.02])) for x in starts), key=lambda r: r[1])
    if fb >= st.INFEASIBLE:
        return None
    w = st.ph_quintic(phi, xb[0] * s, length)
    assert w is not None
    return st.ramp_ratio(st.ph_profile(w, st.T_REPORT), length), w


def no_arc_ratio(prof: st.Profile, tau: float, length: float) -> float:
    """Peak dkappa/ds over the bound 2 tau / L_t^2, or a penalty if not monotone or above 1/R."""
    worst = float(np.min(prof.dkappa_ds))
    if worst < st.MONOTONE_TOL or not np.all(np.isfinite(prof.dkappa_ds)):
        return st.INFEASIBLE - worst
    if abs(prof.kappa[0]) > 1e-9 or prof.kappa[-1] > 1.0 + 1e-9:
        return st.INFEASIBLE + 1.0
    return float(np.max(prof.dkappa_ds)) * length**2 / (2.0 * tau)


def no_arc_quintic(tau: float, rho: float, kappa_e: float, length: float) -> np.ndarray | None:
    """The quintic turning tau with end curvature kappa_e: w1 = kappa_e rho^3 / (4 sin(tau/2))."""
    h = 0.5 * tau
    w1 = kappa_e * rho**3 / (4.0 * math.sin(h))
    w2 = rho * complex(math.cos(h), math.sin(h))
    return st.solve_w0(lambda x: np.array([x, w1, w2], dtype=complex), length)


def best_no_arc(tau: float, length: float) -> tuple[float, float]:
    """The least peak ratio of a no-arc transition, and its end curvature in 1/R."""
    s = math.sqrt(length)
    k_lin = 2.0 * tau / length  # a linear ramp's end curvature

    def shape(x: np.ndarray) -> np.ndarray | None:
        if x[0] <= 0.0 or not (0.0 < x[1] * k_lin <= 1.0):
            return None
        return no_arc_quintic(tau, x[0] * s, x[1] * k_lin, length)

    def f(x: np.ndarray) -> float:
        w = shape(x)
        return (
            st.INFEASIBLE * 2
            if w is None
            else no_arc_ratio(st.ph_profile(w, st.T_SEARCH), tau, length)
        )

    grid = [
        np.array([u, v])
        for u in np.linspace(0.1, 2.5, 49)
        for v in np.linspace(0.5, min(1.5, 1.0 / k_lin), 21)
    ]
    starts = sorted(grid, key=f)[:6]
    best = min((st.nelder_mead(f, x, np.array([0.03, 0.03])) for x in starts), key=lambda r: r[1])
    w = shape(best[0])
    assert w is not None
    prof = st.ph_profile(w, st.T_REPORT)
    return no_arc_ratio(prof, tau, length), float(prof.kappa[-1])


def _write(name: str, rows: list[dict[str, object]]) -> None:
    st._DATA.mkdir(parents=True, exist_ok=True)
    with (st._DATA / name).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    rules: list[dict[str, object]] = []
    turns: list[dict[str, object]] = []
    no_arc: list[dict[str, object]] = []
    for length in st.LENGTHS:
        w1, phi1 = _quintic_search(length, st.ramp_ratio)
        w2, phi2 = _quintic_search(length, total_ramp_ratio)
        for rule, w, phi in (("alt1_least_peak", w1, phi1), ("alt2_least_total", w2, phi2)):
            prof = st.ph_profile(w, st.T_REPORT)
            peak = st.ramp_ratio(prof, length)
            total = total_ramp_ratio(prof, length)
            rules.append(
                {
                    "L_t_over_R": length,
                    "rule": rule,
                    "peak_over_linear_ramp": round(peak, 4),
                    "total_over_linear_ramp": round(total, 4),
                    "turn_phi_deg": round(math.degrees(phi), 3),
                }
            )
            print(
                f"L/R={length:5.3f} {rule:17s} peak={peak:.4f} total={total:.4f} "
                f"phi={math.degrees(phi):.3f}"
            )

        lo = hi = None
        for k in np.arange(FEASIBLE_STEP, 2.0 + 1e-9, FEASIBLE_STEP):
            phi = k * phi1
            if phi >= math.pi or phi >= length:  # kappa <= 1/R caps the turn at L_t
                break
            if best_at_turn(phi, length) is not None:
                lo = round(float(k), 2) if lo is None else lo
                hi = round(float(k), 2)
        for k in TURN_FACTORS:
            r = best_at_turn(k * phi1, length)
            turns.append(
                {
                    "L_t_over_R": length,
                    "turn_over_alt1": k,
                    "turn_phi_deg": round(math.degrees(k * phi1), 3),
                    "peak_over_linear_ramp": "" if r is None else round(r[0], 4),
                    "arc_length_change_over_R": round(-2.0 * (k - 1.0) * phi1, 4) + 0.0,
                    "feasible_turn_over_alt1_min": lo,
                    "feasible_turn_over_alt1_max": hi,
                }
            )
        print(f"    turns admitting a monotone quintic: {lo} to {hi} of alternative 1's")

        for frac in NO_ARC_FRACTIONS:
            tau = frac * phi1
            ratio, kappa_e = best_no_arc(tau, length)
            no_arc.append(
                {
                    "L_t_over_R": length,
                    "turn_tau_over_alt1_phi": frac,
                    "corner_turn_deg": round(math.degrees(2.0 * tau), 3),
                    "peak_over_bound": round(ratio, 4),
                    "end_kappa_times_R": round(kappa_e, 4),
                    "linear_ramp_end_kappa_times_R": round(2.0 * tau / length, 4),
                }
            )
            print(f"    no arc, tau={frac:.2f} phi: peak/bound={ratio:.4f} kappa_e={kappa_e:.4f}")

    _write("oml13_spiral_transition_rules.csv", rules)
    _write("oml13_spiral_transition_written_turn.csv", turns)
    _write("oml13_spiral_transition_no_arc.csv", no_arc)


if __name__ == "__main__":
    main()
