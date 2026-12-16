"""How the corner spread's parameter psi should run across a spiral corner (OQ-DES-OML17).

Across a corner whose two sides carry different loft controls, the field's components blend by the
quintic smoothstep g(psi) (OQ-DES-OML11). A spiral corner is a PH quintic transition, an arc and
the mirrored transition (oml.md section 3.6), and OQ-DES-OML17 asks how psi runs across them:

1. linear in each piece's own parameter, the shares chosen so dpsi/ds is continuous at the inner
   joints (its second rate steps there);
2. a polynomial of degree 2 in the transitions' parameter (and linear in the arc's, by symmetry),
   matching psi, dpsi/ds and d2psi/ds2 at the inner joints;
3. on the arc only, linear in its parameter as on a plain corner; each transition holds its own
   side's controls.

This measures, for each, the largest curvature of the sections between two stations and the step
in it at the inner joints, in the manner of oml.md section 3.8's spread measurement. Curvature is a
property of the surface, not its parameterization, and the two stations here have the same
section, so every quantity is computed exactly from the section's arc length s, its tangent angle
and curvature, and psi with its first two rates in s; no surface is sampled and refitted.

The span is the cubic Hermite loft along the body x:

    P(u, s) = (x = h3(u) L, c(s)) + h1(u) D_a(s) + h2(u) D_b(s)

with c(s) the section, L the span and D the lengthwise field L (A x + N n_out), A = S cos(theta),
N = S sin(theta) and n_out the section's outward normal. Station a has S = 1, theta = 0 all round.
Station b has the tail's top-right corner controls from section 3.8: S = 3, theta = -12.5 deg on
side 1 and S = 0.75, theta = 0 on side 2, its components blended by g(psi); and, to tell apart
what causes a step in curvature at the inner joints, controls that change only the strength, only
the angle, or nothing. Lengths are in units
of the arc radius R; the corner turns 90 deg with the decided transition at L_t = 1.132 R.

Writes doc/data/oml17_spiral_spread.csv, anchored to this file.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
import spiral_transition as st

#: The corner's turn and the decided transition's length, in units of R.
CORNER_TURN_RAD = math.radians(90.0)
L_T = 1.132
#: Spans along the body, in units of R: the tail's proportions, and half of it.
SPANS = (7.0, 3.5)
Controls = tuple[tuple[float, float], tuple[float, float]]
#: Station b's side controls ((strength, angle) on side 1, on side 2): today's tail's top-right
#: corner, measured at every span, and controls that isolate each source of the inner joints'
#: curvature step, measured at the first span.
TAIL: Controls = ((3.0, math.radians(-12.5)), (0.75, 0.0))
ISOLATING: dict[str, Controls] = {
    "no_spread_angle_-12.5": ((3.0, math.radians(-12.5)), (3.0, math.radians(-12.5))),
    "strength_only_3_to_0.75": ((3.0, 0.0), (0.75, 0.0)),
    "angle_only_-12.5_to_0": ((1.0, math.radians(-12.5)), (1.0, 0.0)),
}
#: Samples in each piece's own parameter, and sections between the stations.
SAMPLES = 4001
U_VALUES = np.linspace(0.0, 1.0, 81)[1:-1]


class Rule(Enum):
    LINEAR_MATCHED = "alt1_linear_matched_rates"
    QUADRATIC = "alt2_degree_2"
    ARC_ONLY = "alt3_arc_only"
    PLAIN_CORNER = "reference_plain_90deg_arc"


@dataclass(frozen=True)
class Track:
    """A run of the section by arc length s, with psi and its rates in s."""

    s: np.ndarray
    angle: np.ndarray  # tangent angle (rad)
    kappa: np.ndarray
    kappa_s: np.ndarray
    psi: np.ndarray
    psi_s: np.ndarray
    psi_ss: np.ndarray


def g(p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The quintic smoothstep and its first two derivatives."""
    return (
        10 * p**3 - 15 * p**4 + 6 * p**5,
        30 * p**2 * (1 - p) ** 2,
        60 * p * (1 - p) * (1 - 2 * p),
    )


def transition(w: np.ndarray, t: np.ndarray) -> dict[str, np.ndarray]:
    """The PH transition's arc length, tangent angle, curvature and speed by its parameter t."""
    prof = st.ph_profile(w, t)
    wv = st._eval(w, t)
    dw = st._eval(st._diff(w), t)
    sigma = np.abs(wv) ** 2
    sigma_t = 2.0 * np.real(np.conj(wv) * dw)
    # Arc length: sigma is a degree-4 polynomial, integrated exactly by Gauss-Legendre per sample.
    x, wt = st._GL_X, st._GL_W
    s = np.array(
        [0.5 * ti * np.sum(wt * np.abs(st._eval(w, 0.5 * ti * (x + 1.0))) ** 2) for ti in t]
    )
    return {
        "s": s,
        "angle": 2.0 * np.angle(wv),
        "kappa": prof.kappa,
        "kappa_s": prof.dkappa_ds,
        "sigma": sigma,
        "sigma_t": sigma_t,
    }


def arc_speed(tau: np.ndarray, half: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The symmetric rational quadratic arc of unit radius and half-angle `half`: its angle from
    the start, and its speed and the speed's rate in tau.

    For this arc tan((alpha - half) / 2) = tan(half / 2) (2 tau - 1); checked against the rational
    Bezier form in `_check_arc`.
    """
    k = math.tan(0.5 * half)
    xx = 2.0 * tau - 1.0
    alpha = half + 2.0 * np.arctan(k * xx)
    speed = 4.0 * k / (1.0 + (k * xx) ** 2)
    speed_t = -16.0 * k**3 * xx / (1.0 + (k * xx) ** 2) ** 2
    return alpha, speed, speed_t


def _check_arc(half: float) -> float:
    """Largest angle difference between `arc_speed` and the rational quadratic it stands for."""
    tau = np.linspace(0.0, 1.0, 101)
    p = np.array(
        [
            [math.cos(-half), math.sin(-half)],
            [1 / math.cos(half), 0.0],
            [math.cos(half), math.sin(half)],
        ]
    )
    wts = np.array([1.0, math.cos(half), 1.0])
    b = st._bernstein(2, tau)
    pts = (b * wts) @ p / (b @ wts)[:, None]
    ang = np.arctan2(pts[:, 1], pts[:, 0]) + half
    return float(np.max(np.abs(ang - arc_speed(tau, half)[0])))


def _psi_rates(psi_t, psi_tt, sigma, sigma_t):  # noqa: ANN001, ANN202
    """psi's rates in arc length from its rates in a piece's parameter of speed sigma."""
    return psi_t / sigma, (psi_tt * sigma - psi_t * sigma_t) / sigma**3


def corner(rule: Rule, w: np.ndarray) -> tuple[list[Track], list[float]]:
    """The corner's pieces, in order, and the arc lengths of its inner joints."""
    if rule is Rule.PLAIN_CORNER:
        tau = np.linspace(0.0, 1.0, SAMPLES)
        alpha, sp, sp_t = arc_speed(tau, 0.5 * CORNER_TURN_RAD)
        one = np.ones_like(tau)
        ps, pss = _psi_rates(one, 0 * tau, sp, sp_t)
        return [Track(alpha, alpha, one, 0 * tau, tau, ps, pss)], []

    t = np.linspace(0.0, 1.0, SAMPLES)
    tr = transition(w, t)
    phi = float(tr["angle"][-1])
    arc_turn = CORNER_TURN_RAD - 2.0 * phi
    assert arc_turn > 0.0, "a 90 deg corner has an arc at L_t = 1.132 R"
    half = 0.5 * arc_turn
    tau = np.linspace(0.0, 1.0, SAMPLES)
    alpha, sa, sa_t = arc_speed(tau, half)
    sig1, sig1_t = float(tr["sigma"][-1]), float(tr["sigma_t"][-1])
    sa0, sa0_t = float(sa[0]), float(sa_t[0])

    if rule is Rule.LINEAR_MATCHED:
        # a / sigma_T(1) = b / sigma_A(0), 2 a + b = 1.
        a = 1.0 / (2.0 + sa0 / sig1)
        b = 1.0 - 2.0 * a
        t_psi, t_pt, t_ptt = a * t, a + 0 * t, 0 * t
        a_psi, a_pt = a + b * tau, b + 0 * tau
    elif rule is Rule.QUADRATIC:
        # psi = a1 t + a2 t^2 on the transition, 1/2 + c (tau - 1/2) on the arc; match psi and its
        # first two rates in s at the joint.
        m = np.array(
            [
                [1.0, 1.0, 0.5],
                [1.0 / sig1, 2.0 / sig1, -1.0 / sa0],
                [-sig1_t / sig1**3, (2.0 * sig1 - 2.0 * sig1_t) / sig1**3, sa0_t / sa0**3],
            ]
        )
        a1, a2, c = np.linalg.solve(m, np.array([0.5, 0.0, 0.0]))
        t_psi, t_pt, t_ptt = a1 * t + a2 * t**2, a1 + 2 * a2 * t, 2 * a2 + 0 * t
        a_psi, a_pt = 0.5 + c * (tau - 0.5), c + 0 * tau
    else:  # ARC_ONLY
        t_psi, t_pt, t_ptt = 0 * t, 0 * t, 0 * t
        a_psi, a_pt = tau, 1.0 + 0 * tau

    ps1, pss1 = _psi_rates(t_pt, t_ptt, tr["sigma"], tr["sigma_t"])
    piece1 = Track(tr["s"], tr["angle"], tr["kappa"], tr["kappa_s"], t_psi, ps1, pss1)
    psa, pssa = _psi_rates(a_pt, 0 * tau, sa, sa_t)
    one = np.ones_like(tau)
    piece2 = Track(L_T + alpha, phi + alpha, one, 0 * tau, a_psi, psa, pssa)
    # The mirrored transition, run from the arc to side 2: t from 1 to 0.
    r = slice(None, None, -1)
    piece3 = Track(
        L_T + arc_turn + (L_T - tr["s"][r]),
        CORNER_TURN_RAD - tr["angle"][r],
        tr["kappa"][r],
        -tr["kappa_s"][r],
        1.0 - t_psi[r],
        ps1[r],
        -pss1[r],
    )
    return [piece1, piece2, piece3], [L_T, L_T + arc_turn]


def section_curvature(tr: Track, u: float, span: float, sides: Controls) -> np.ndarray:
    """Curvature of the section at u, from exact first and second derivatives in s."""
    h2 = u**3 - u**2
    (a1, n1), (a2, n2) = ((sv * math.cos(th), sv * math.sin(th)) for sv, th in sides)
    gv, g1, g2 = g(tr.psi)
    da, dn = a2 - a1, n2 - n1
    n_ = n1 + dn * gv
    a_s, n_s = da * g1 * tr.psi_s, dn * g1 * tr.psi_s
    a_ss = da * (g2 * tr.psi_s**2 + g1 * tr.psi_ss)
    n_ss = dn * (g2 * tr.psi_s**2 + g1 * tr.psi_ss)
    tx, ty = np.cos(tr.angle), np.sin(tr.angle)
    lx, ly = -ty, tx  # left normal, toward the corner's center
    k, ks = tr.kappa, tr.kappa_s
    # Field at station b, D_b = L (A e_x + N n_out), n_out = -left; n_out' = kappa t.
    # D_b' = L (A' e_x + N' n_out + N kappa t)
    # D_b'' = L (A'' e_x + N'' n_out + 2 N' kappa t + N (kappa' t + kappa^2 left))
    d1 = np.stack([a_s, -n_s * lx + n_ * k * tx, -n_s * ly + n_ * k * ty]) * span
    d2 = (
        np.stack(
            [
                a_ss,
                -n_ss * lx + 2 * n_s * k * tx + n_ * (ks * tx + k * k * lx),
                -n_ss * ly + 2 * n_s * k * ty + n_ * (ks * ty + k * k * ly),
            ]
        )
        * span
    )
    p1 = np.stack([0 * tx, tx, ty]) + h2 * d1
    p2 = np.stack([0 * tx, k * lx, k * ly]) + h2 * d2
    cr = np.cross(p1.T, p2.T)
    return np.linalg.norm(cr, axis=1) / np.linalg.norm(p1, axis=0) ** 3


def measure(
    rule: Rule, w: np.ndarray, span: float, sides: Controls, name: str
) -> dict[str, object]:
    pieces, joints = corner(rule, w)
    peak, where, u_at = 0.0, 0.0, 0.0
    step = 0.0
    for u in U_VALUES:
        ks = [section_curvature(p, float(u), span, sides) for p in pieces]
        for p, kv in zip(pieces, ks, strict=True):
            i = int(np.argmax(kv))
            if kv[i] > peak:
                peak, where, u_at = float(kv[i]), float(p.s[i]), float(u)
        for left, right in zip(ks[:-1], ks[1:], strict=False):
            step = max(step, abs(float(left[-1] - right[0])))
    psi_rate_step = 0.0
    psi_jump = 0.0
    for left, right in zip(pieces[:-1], pieces[1:], strict=False):
        assert abs(float(left.psi[-1] - right.psi[0])) < 1e-12, "psi is continuous"
        psi_jump = max(psi_jump, abs(float(left.psi_s[-1] - right.psi_s[0])))
        psi_rate_step = max(psi_rate_step, abs(float(left.psi_ss[-1] - right.psi_ss[0])))
    monotone = all(bool(np.all(p.psi_s >= -1e-12)) for p in pieces)
    total = float(pieces[-1].s[-1])
    spread = [p for p in pieces if float(np.ptp(p.psi)) > 0.0]
    return {
        "controls": name,
        "rule": rule.value,
        "span_over_R": span,
        "spread_length_over_R": round(sum(float(p.s[-1] - p.s[0]) for p in spread), 4),
        "corner_length_over_R": round(total, 4),
        "peak_section_curvature_times_R": round(peak, 4),
        "peak_at_s_over_R": round(where, 4),
        "peak_at_u": round(u_at, 4),
        "inner_joint_curvature_step_times_R": f"{step:.2e}",
        "psi_rate_jump_at_joints_times_R": f"{psi_jump:.1e}",
        "psi_second_rate_step_at_joints_times_R2": f"{psi_rate_step:.3e}",
        "psi_monotone": monotone,
        "inner_joints_s_over_R": ";".join(f"{j:.4f}" for j in joints),
    }


def main() -> None:
    half = 0.5 * math.radians(24.7)
    print(f"arc parameterization check: {_check_arc(half):.1e} rad")
    w = st.best_ph_quintic(L_T).shape
    rows = []
    runs = [("tail", TAIL, span) for span in SPANS]
    runs += [(name, sides, SPANS[0]) for name, sides in ISOLATING.items()]
    for name, sides, span in runs:
        for rule in Rule:
            r = measure(rule, w, span, sides, name)
            rows.append(r)
            print(
                f"{name:24s} L={span} {rule.value:28s} peak kappa R={r['peak_section_curvature_times_R']} "
                f"at s={r['peak_at_s_over_R']} u={r['peak_at_u']}; step at joints "
                f"{r['inner_joint_curvature_step_times_R']}; spread over "
                f"{r['spread_length_over_R']} of {r['corner_length_over_R']} R; "
                f"psi'' step {r['psi_second_rate_step_at_joints_times_R2']}; "
                f"psi' jump {r['psi_rate_jump_at_joints_times_R']}; monotone {r['psi_monotone']}"
            )
    st._DATA.mkdir(parents=True, exist_ok=True)
    with (st._DATA / "oml17_spiral_spread.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
