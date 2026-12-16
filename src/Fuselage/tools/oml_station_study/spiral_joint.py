"""A spiral corner's inner joint, kept in its own form up to a Moebius reparameterization.

A spiral corner is three pieces, a transition, an arc and a transition (oml.md section 3.6). The
decided loft (OQ-DES-OML2, alternative 6) leaves corners in their own form so that the controls'
field across them keeps its degree, and reshapes only the half sides. Left in its own form, a
spiral corner's inner joint, between a transition and its arc, keeps an edge in the loft wherever
the two stations' ratios of parameter speed across it differ, since the shares of the section
parameter v are common to both stations (oml_loft.md section 3.2). Reshaping the transition by a
cubic, as a half side is, removes the edge but triples its degree, which puts OQ-DES-OML14's
alternative 2 (the PH quintic transition) over FreeCAD's limit of 25.

A Moebius reparameterization t = mu f / ((1 - f) + mu f), mu > 0, is the rational-linear one. On a
rational Bezier piece of degree n it is exact and changes only the weights, the i-th homogeneous
control point scaled by mu^i (Farin, "Curves and Surfaces for CAGD", section on rational Bezier
reparameterization); it is monotone for every mu > 0; and it scales the piece's end speeds by mu at
its start and 1/mu at its end. A piece whose position and field are written over a common
denominator with numerator degree m and denominator degree d is first elevated so the
denominator also has degree m, then reweighted, so it enters the patch with m = d = m.

This checks, on one inner joint:

1. the edge in the loft across the joint, with both pieces in their own form and with the
   transition reweighted so the two stations' speed ratios across the joint agree;
2. that the reweighted piece is the same curve and field (largest distance, point by point);
3. the patch degree with the PH quintic transition, with and without the quintic spread, and that
   FreeCAD builds that patch as one rational Bezier surface agreeing with the defining formula.

Station a is a PH quintic transition (the L_t / R = 1.132 optimum of spiral_transition.py) at
R = 1 followed by its arc; station b, one unit along the body, a plain arc of radius 1.5 turned
10 degrees from a and cut at 30 % of its turn, so the two stations' speed ratios across the joint
differ. Lengths are in units of station a's R. The loft is the cubic Hermite span with
lengthwise field D = S (cos theta p + sin theta n), theta and S per station, so the field's normal
enters exactly as OQ-DES-OML14's problem describes. Patch data for FreeCAD is written to the path
given on the command line.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import spiral_transition as st

#: Station b's distance along the body, in units of station a's R.
SPAN = 1.0


class Control(NamedTuple):
    """A station's lengthwise control: its strength and its angle."""

    strength: float
    angle_rad: float


#: Lengthwise controls at stations a and b.
CONTROLS = (Control(1.0, math.radians(12.0)), Control(1.2, math.radians(-8.0)))
#: Quintic smoothstep's Bernstein coefficients (OQ-DES-OML11).
SPREAD = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 1.0])


def bprod(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Product of two Bernstein polynomials (coefficients along axis 0)."""
    n, m = len(a) - 1, len(b) - 1
    out = np.zeros((n + m + 1,) + np.broadcast_shapes(a.shape[1:], b.shape[1:]))
    for i in range(n + 1):
        for j in range(m + 1):
            out[i + j] += math.comb(n, i) * math.comb(m, j) / math.comb(n + m, i + j) * a[i] * b[j]
    return out


def elevate(c: np.ndarray, degree: int) -> np.ndarray:
    while len(c) - 1 < degree:
        n = len(c) - 1
        i = np.arange(n + 2).reshape((-1,) + (1,) * (c.ndim - 1))
        lo = np.concatenate([np.zeros_like(c[:1]), c])
        hi = np.concatenate([c, np.zeros_like(c[:1])])
        c = i / (n + 1) * lo + (1 - i / (n + 1)) * hi
    return c


@dataclass(frozen=True)
class Piece:
    """Position and field as homogeneous Bernstein numerators over the weight w, one degree."""

    c: np.ndarray  # (m+1, 3)
    d: np.ndarray  # (m+1, 3)
    w: np.ndarray  # (m+1,) after elevation; its true degree is `den_degree`
    den_degree: int

    @property
    def m(self) -> int:
        return len(self.c) - 1

    def moebius(self, mu: float) -> Piece:
        """Exact reparameterization: start speed times mu, end speed divided by mu."""
        s = mu ** np.arange(self.m + 1)
        return Piece(self.c * s[:, None], self.d * s[:, None], self.w * s, self.m)

    def eval(self, f: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Point, field, and their exact derivatives in f."""
        b = st._bernstein(self.m, np.array([f]))[0]
        lower = st._bernstein(self.m - 1, np.array([f]))[0]
        db = -self.m * np.diff(np.concatenate([[0.0], lower, [0.0]]))
        w, dw = b @ self.w, db @ self.w
        p, dp = b @ self.c, db @ self.c
        d, dd = b @ self.d, db @ self.d
        return p / w, d / w, (dp * w - p * dw) / w**2, (dd * w - d * dw) / w**2


def _lift(points2: np.ndarray, x: float) -> np.ndarray:
    return np.column_stack([np.full(len(points2), x), points2])


def ph_piece(
    w: np.ndarray, x: float, ctrl: tuple[float, float], spread: tuple[float, float] | None
) -> Piece:
    """The PH transition and its field, over its speed sigma = |w|^2 (degree 4)."""
    poles2 = st.ph_points(w)  # degree 5
    # sigma and the normal's numerator i w^2, as Bernstein polynomials of degree 4.
    w2 = np.zeros(5, dtype=complex)
    for i in range(3):
        for j in range(3):
            w2[i + j] += math.comb(2, i) * math.comb(2, j) / math.comb(4, i + j) * w[i] * w[j]
    sigma = np.zeros(5)
    for i in range(3):
        for j in range(3):
            sigma[i + j] += (
                math.comb(2, i)
                * math.comb(2, j)
                / math.comb(4, i + j)
                * (w[i] * np.conj(w[j])).real
            )
    normal2 = np.column_stack([-w2.imag, w2.real])  # i w^2: the left normal, times sigma
    pos = bprod(_lift(poles2, x), sigma[:, None])  # degree 9, over sigma
    axis = np.column_stack([sigma, np.zeros(5), np.zeros(5)])
    nrm = np.column_stack([np.zeros(5), normal2])
    s_, th = ctrl
    if spread is None:
        d = s_ * (math.cos(th) * axis + math.sin(th) * nrm)
    else:  # theta spreads from spread[0] to spread[1] by the quintic smoothstep: blend components
        ca = (
            s_ * math.cos(spread[0])
            + (s_ * math.cos(spread[1]) - s_ * math.cos(spread[0])) * SPREAD
        )
        cn = (
            s_ * math.sin(spread[0])
            + (s_ * math.sin(spread[1]) - s_ * math.sin(spread[0])) * SPREAD
        )
        d = bprod(ca[:, None], axis) + bprod(cn[:, None], nrm)
    m = max(len(pos), len(d)) - 1
    return Piece(elevate(pos, m), elevate(d, m), elevate(sigma, m), 4)


def arc_piece(
    center: np.ndarray,
    radius: float,
    a0: float,
    a1: float,
    x: float,
    ctrl: tuple[float, float],
    spread: tuple[float, float] | None,
) -> Piece:
    """A counterclockwise arc from angle a0 to a1 as the symmetric rational quadratic."""
    half = 0.5 * (a1 - a0)
    p0 = center + radius * np.array([math.cos(a0), math.sin(a0)])
    p2 = center + radius * np.array([math.cos(a1), math.sin(a1)])
    mid = 0.5 * (a0 + a1)
    p1 = center + radius / math.cos(half) * np.array([math.cos(mid), math.sin(mid)])
    wts = np.array([1.0, math.cos(half), 1.0])
    num = _lift(np.array([p0, p1, p2]), x) * wts[:, None]
    num[:, 0] = x * wts
    nrm = np.column_stack([np.zeros(3), (np.array([p0, p1, p2]) - center) * wts[:, None] / radius])
    nrm = -nrm  # toward the center: the left normal of a counterclockwise arc
    axis = np.column_stack([wts, np.zeros(3), np.zeros(3)])
    s_, th = ctrl
    if spread is None:
        d = s_ * (math.cos(th) * axis + math.sin(th) * nrm)
    else:
        ca = (
            s_ * math.cos(spread[0])
            + (s_ * math.cos(spread[1]) - s_ * math.cos(spread[0])) * SPREAD
        )
        cn = (
            s_ * math.sin(spread[0])
            + (s_ * math.sin(spread[1]) - s_ * math.sin(spread[0])) * SPREAD
        )
        d = bprod(ca[:, None], axis) + bprod(cn[:, None], nrm)
    m = max(len(num), len(d)) - 1
    return Piece(elevate(num, m), elevate(d, m), elevate(wts, m), 2)


def surface_dv(pa: Piece, pb: Piece, fa: float, share: float, u: float) -> np.ndarray:
    """d S / d v of the cubic Hermite span at u, on a piece of share `share`, exactly."""
    h = np.array([2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, u**3 - u**2, -2 * u**3 + 3 * u**2])
    _, _, ca_v, dda = pa.eval(fa)
    _, _, cb_v, ddb = pb.eval(fa)
    return (h[0] * ca_v + h[1] * dda + h[2] * ddb + h[3] * cb_v) / share


def angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    c = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def build(spread: bool) -> dict[str, object]:
    q5 = st.best_ph_quintic(1.132)
    w = q5.shape
    phi_t = 2.0 * float(np.angle(w[-1]))  # exact: the end tangent is w2^2
    arc_turn = math.radians(25.0)
    # With the spread, the angle turns across the transition by the quintic smoothstep and holds
    # its end value over the arc and the next piece, so the field is continuous at the joint with
    # zero rate there, and only the speed ratio can make an edge.
    tha, thb = CONTROLS[0][1], CONTROLS[1][1]
    ta_end, tb_end = tha + math.radians(10), thb - math.radians(6)
    sa1, sa2 = ((tha, ta_end), (ta_end, ta_end)) if spread else (None, None)
    sb1, sb2 = ((thb, tb_end), (tb_end, tb_end)) if spread else (None, None)
    # Station a: transition, then its arc of radius 1 tangent at the transition's end.
    t1 = ph_piece(w, 0.0, CONTROLS[0], sa1)
    end = st.ph_points(w)[-1]
    center_a = end + np.array([-math.sin(phi_t), math.cos(phi_t)])
    a0 = phi_t - math.pi / 2
    arc_a = arc_piece(center_a, 1.0, a0, a0 + arc_turn, 0.0, CONTROLS[0], sa2)
    # Station b: one arc of radius 1.5 turned 10 degrees, cut where the lengths' proportion falls.
    rb, rot = 1.5, math.radians(10.0)
    turn_b = phi_t + arc_turn
    cut = 0.3 * turn_b  # not in proportion, so the stations' speed ratios differ
    center_b = np.array([0.1, 1.5])
    b0 = rot - math.pi / 2
    b1 = arc_piece(center_b, rb, b0, b0 + cut, SPAN, CONTROLS[1], sb1)
    b2 = arc_piece(center_b, rb, b0 + cut, b0 + turn_b, SPAN, CONTROLS[1], sb2)
    la1, la2, lb1, lb2 = 1.132, arc_turn, rb * cut, rb * (turn_b - cut)
    d1 = (la1 + lb1) / (la1 + la2 + lb1 + lb2)
    d2 = 1.0 - d1

    def edge(p1a: Piece, p2a: Piece) -> float:
        worst = 0.0
        for u in (0.25, 0.5, 0.75):
            left = surface_dv(p1a, b1, 1.0, d1, u)
            right = surface_dv(p2a, b2, 0.0, d2, u)
            worst = max(worst, angle_deg(left, right))
        return worst

    own = edge(t1, arc_a)
    # Speeds in v at the joint, each piece in its own form.
    sp = lambda p, f, d: float(np.linalg.norm(p.eval(f)[2])) / d  # noqa: E731
    ratio_b = sp(b1, 1.0, d1) / sp(b2, 0.0, d2)
    mu = (
        sp(t1, 1.0, d1) / sp(arc_a, 0.0, d2)
    ) / ratio_b  # end speed / mu matches station b's ratio
    t1m = t1.moebius(mu)
    fixed = edge(t1m, arc_a)
    # The reweighted piece is the same curve and field: compare at matching parameters.
    err = 0.0
    for f in np.linspace(0.0, 1.0, 201):
        t = mu * f / ((1 - f) + mu * f)
        p0, d0, _, _ = t1.eval(t)
        p1, dd1, _, _ = t1m.eval(f)
        err = max(err, float(np.linalg.norm(p0 - p1)), float(np.linalg.norm(d0 - dd1)))
    # The patch on the transition's segment, over w_a w_b: cubic Hermite along the body.
    pa, pb = t1m, b1
    ca, da = bprod(pa.c, pb.w[:, None]), bprod(pa.d, pb.w[:, None])
    cb, db = bprod(pb.c, pa.w[:, None]), bprod(pb.d, pa.w[:, None])
    den = bprod(pa.w[:, None], pb.w[:, None])[:, 0]
    deg = max(len(ca), len(cb)) - 1
    ca, da, cb, db = (elevate(x, deg) for x in (ca, da, cb, db))
    den = elevate(den, deg)
    rows = [ca, ca + da / 3, cb - db / 3, cb]
    poles = [(r / den[:, None]).tolist() for r in rows]
    # Reference points from the defining formula, for FreeCAD to compare.
    ref = []
    for u in (0.0, 0.3, 0.7, 1.0):
        h = [2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, u**3 - u**2, -2 * u**3 + 3 * u**2]
        for f in (0.0, 0.2, 0.5, 0.9, 1.0):
            xa, dxa, _, _ = pa.eval(f)
            xb, dxb, _, _ = pb.eval(f)
            ref.append([u, f, (h[0] * xa + h[1] * dxa + h[2] * dxb + h[3] * xb).tolist()])
    return {
        "spread": spread,
        "mu": mu,
        "edge_own_deg": own,
        "edge_moebius_deg": fixed,
        "reweight_max_error": err,
        "piece_degrees_a": [t1m.m, t1.den_degree, t1m.m],
        "piece_degrees_b": [b1.m, b1.den_degree],
        "patch_degree_v": deg,
        "poles": poles,
        "weights": [den.tolist()] * 4,
        "reference": ref,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    results = [build(False), build(True)]
    for r in results:
        print(
            f"spread={r['spread']}: mu={r['mu']:.4f} edge own={r['edge_own_deg']:.4f} deg, "
            f"reweighted={r['edge_moebius_deg']:.2e} deg; same curve and field to "
            f"{r['reweight_max_error']:.1e}; transition (m, own d, d)={r['piece_degrees_a']}, "
            f"arc (m, d)={r['piece_degrees_b']}; patch degree round the body {r['patch_degree_v']}"
        )
    args.out.write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    main()
