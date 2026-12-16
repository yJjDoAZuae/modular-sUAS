"""How a spiral corner's pieces correspond to a neighboring station's in a span (OQ-DES-OML18).

The decided loft (oml.md section 3.3) divides both stations of a span into the same list of pieces
and joins piece k to piece k, corners left in their own form, a spiral corner's transitions
reweighted by the Moebius map t = mu f / ((1 - f) + mu f) so that the two stations' ratios of
parameter speed agree across each joint (item 8). A spiral corner is three pieces, a PH quintic
transition, an arc and the mirrored transition; a plain corner is one arc. Which points of one
corner are joined to which of the other's is not yet decided. Three rules are measured:

- "turn": each corner is split, exactly, wherever the other has a joint, the joints placed at equal
  turn from the corner's start, so that joined joints have parallel tangents;
- "length": the same, the joints placed at equal fractions of each corner's length;
- "piece": transition to transition and arc to arc, with no further split (two spiral corners
  only; beside a plain arc it is "length", since a plain arc has no piece of its own to match).

A scan over where a plain arc is split beside the spiral ("A_scan") shows the two rules in context.

A piece is split by mapping a sub-interval of its own parameter, which is Bezier subdivision and
keeps its form and degree. At every joint the speed ratios are matched by reweighting; only the
ratio of the two stations' factors on each piece matters, and that is fixed from the middle piece
(factor 1, by the corner's symmetry) outward. Moebius maps fixing 0 and 1 compose by multiplying
their factors, so which station carries the reweighting joins the same points; `section_gap`
checks that exactly, at corresponding parameters, against reweighting the other station instead.

The lengthwise field is axial (theta = 0) at both stations, so every section between them is the
blend (1 - h) C_a + h C_b at equal piece parameter, h the cubic Hermite weight. A field along a
plain arc's normal only rescales its arc about its center, which the range of plain radii covers.
Section curvature and its rate in arc length come from exact first to third derivatives of each
piece, at 19 values of h; a piece's share of the section parameter cancels from both.

Lengths are in units of the forward station's arc radius R. Writes doc/data/oml18_spiral_pieces.csv,
anchored to this file.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import spiral_transition as st

_HERE = Path(__file__).resolve().parent
_DATA = _HERE.parents[3] / "doc" / "data"

#: The decided transition's length, in units of R.
L_T = 1.132
#: Samples in each piece's parameter, and blend weights between the stations.
SAMPLES = 2001
H = np.linspace(0.05, 0.95, 19)
#: Plain radii beside the spiral, in units of R; the radius matching the spiral's setback is added.
PLAIN_RADII = (0.5, 1.0, 3.0)
TURNS_RAD = tuple(math.radians(d) for d in (90.0, 120.0))
#: Second spiral corners: (arc radius, transition length), in units of R. The last is the first
#: scaled, as a check that a similar pair is joined exactly.
SECOND_SPIRALS = ((1.0, 0.6), (0.6, 0.3), (1.5, 1.125), (2.0, 2.0 * 1.132))
#: Split fractions of the plain arc's turn scanned beside the spiral, at 90 degrees.
SCAN = np.linspace(0.25, 0.48, 24)
#: Gauss-Legendre nodes for arc length.
_GX, _GW = np.polynomial.legendre.leggauss(64)

Curve = Callable[[np.ndarray], tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]


def _cross(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]


def moebius(c: Curve, mu: float) -> Curve:
    """c composed with t = mu f / ((1 - f) + mu f): start speed times mu, end speed over mu."""
    if mu == 1.0:
        return c

    def f(x: np.ndarray):  # noqa: ANN202
        d = 1.0 + (mu - 1.0) * x
        t1 = (mu / d**2)[:, None]
        t2 = (-2.0 * mu * (mu - 1.0) / d**3)[:, None]
        t3 = (6.0 * mu * (mu - 1.0) ** 2 / d**4)[:, None]
        p, p1, p2, p3 = c(mu * x / d)
        return p, p1 * t1, p2 * t1**2 + p1 * t2, p3 * t1**3 + 3.0 * p2 * t1 * t2 + p1 * t3

    return f


def sub(c: Curve, t0: float, t1: float) -> Curve:
    """c on [t0, t1] of its parameter, mapped to [0, 1]: Bezier subdivision."""
    dt = t1 - t0

    def f(x: np.ndarray):  # noqa: ANN202
        p, p1, p2, p3 = c(t0 + dt * x)
        return p, p1 * dt, p2 * dt**2, p3 * dt**3

    return f


def bezier(poles: np.ndarray) -> Curve:
    d1 = st._diff(poles)
    d2 = st._diff(d1)
    d3 = st._diff(d2)
    return lambda t: (st._eval(poles, t), st._eval(d1, t), st._eval(d2, t), st._eval(d3, t))


def arc(center: np.ndarray, radius: float, start: float, turn: float) -> Curve:
    """The symmetric rational quadratic arc of `turn` from angle `start`, on its own parameter.

    Its angle from the start is half + 2 atan(k (2 tau - 1)), k = tan(half / 2), half = turn / 2.
    """
    half = 0.5 * turn
    k = math.tan(0.5 * half)

    def f(tau: np.ndarray):  # noqa: ANN202
        y = 2.0 * tau - 1.0
        q = 1.0 + (k * y) ** 2
        a = start + half + 2.0 * np.arctan(k * y)
        a1 = (4.0 * k / q)[:, None]
        a2 = (-16.0 * k**3 * y / q**2)[:, None]
        a3 = (-32.0 * k**3 * (1.0 - 3.0 * (k * y) ** 2) / q**3)[:, None]
        u = np.column_stack([np.cos(a), np.sin(a)])
        v = np.column_stack([-np.sin(a), np.cos(a)])
        return (
            center + radius * u,
            radius * a1 * v,
            radius * (a2 * v - a1**2 * u),
            radius * (a3 * v - 3.0 * a1 * a2 * u - a1**3 * v),
        )

    return f


def reflect(c: Curve, d: np.ndarray) -> Curve:
    """c reflected across the line through the origin along unit d, run backward."""
    m = 2.0 * np.outer(d, d) - np.eye(2)

    def f(x: np.ndarray):  # noqa: ANN202
        p, p1, p2, p3 = c(1.0 - x)
        return p @ m.T, -(p1 @ m.T), p2 @ m.T, -(p3 @ m.T)

    return f


@dataclass(frozen=True)
class Corner:
    pieces: list[Curve]


def spiral(radius: float, length: float, turn: float) -> Corner:
    """A spiral corner of `turn` at the vertex (origin), entering along +x."""
    w = st.best_ph_quintic(length / radius).shape * math.sqrt(radius)
    phi = 2.0 * float(np.angle(w[-1]))
    if turn < 2.0 * phi:
        msg = f"a {math.degrees(turn):.1f} deg turn leaves no arc at L_t/R = {length / radius}"
        raise ValueError(msg)
    poles = st.ph_points(w)
    x_end, y_end = poles[-1]
    setback = x_end - radius * math.sin(phi) + (y_end + radius * math.cos(phi)) * math.tan(turn / 2)
    poles = poles - np.array([setback, 0.0])
    tr = bezier(poles)
    center = poles[-1] + radius * np.array([-math.sin(phi), math.cos(phi)])
    bis = np.array([-1.0 + math.cos(turn), math.sin(turn)])
    bis /= np.linalg.norm(bis)
    return Corner([tr, arc(center, radius, phi - math.pi / 2, turn - 2.0 * phi), reflect(tr, bis)])


def plain(radius: float, turn: float) -> Corner:
    start = np.array([-radius * math.tan(turn / 2), 0.0])
    return Corner([arc(start + np.array([0.0, radius]), radius, -math.pi / 2, turn)])


def _one(c: Curve, t: float, i: int) -> np.ndarray:
    return c(np.array([t]))[i][0]


def turn_at(c: Curve, t: float) -> float:
    d = _one(c, t, 1)
    return math.atan2(d[1], d[0])


def length_at(c: Curve, t: float) -> float:
    x = 0.5 * t * (_GX + 1.0)
    return float(0.5 * t * np.sum(_GW * np.linalg.norm(c(x)[1], axis=1)))


def _solve(g: Callable[[float], float], target: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if g(mid) < target else (lo, mid)
    return 0.5 * (lo + hi)


def joints(c: Corner, by: str) -> list[float]:
    """Each piece's end, as a fraction of the corner's turn or length."""
    if by == "turn":
        ends = [turn_at(p, 1.0) for p in c.pieces]
        return [e / ends[-1] for e in ends]
    ls = np.cumsum([length_at(p, 1.0) for p in c.pieces])
    return list(ls / ls[-1])


def split(c: Corner, fractions: list[float], by: str) -> Corner:
    """c split at each of `fractions` of its turn or length that is not already a joint."""
    lengths = [length_at(p, 1.0) for p in c.pieces]
    total = turn_at(c.pieces[-1], 1.0) if by == "turn" else sum(lengths)
    pieces, before = [], 0.0
    for p in c.pieces:
        if by == "turn":
            g = lambda t, p=p: turn_at(p, t)  # noqa: E731
            lo, hi = turn_at(p, 0.0), turn_at(p, 1.0)
        else:
            g = lambda t, p=p, b=before: b + length_at(p, t)  # noqa: E731
            lo, hi = before, before + length_at(p, 1.0)
            before = hi
        cuts = [0.0]
        for fr in fractions:
            v = fr * total
            if lo + 1e-9 * total < v < hi - 1e-9 * total:
                cuts.append(_solve(g, v))
        cuts.append(1.0)
        pieces += [sub(p, t0, t1) for t0, t1 in zip(cuts[:-1], cuts[1:], strict=True)]
    return Corner(pieces)


def correspond(a: Corner, b: Corner, rule: str) -> tuple[Corner, Corner]:
    if rule == "piece":
        return a, b
    fr = sorted({round(x, 12) for x in joints(a, rule)[:-1] + joints(b, rule)[:-1]})
    return split(a, fr, rule), split(b, fr, rule)


def speed(c: Curve, t: float) -> float:
    return float(np.linalg.norm(_one(c, t, 1)))


def factors(a: Corner, b: Corner) -> list[float]:
    """The ratio of a's factor to b's on each piece so the speed ratios agree at every joint.

    A piece's factor multiplies its start speed and divides its end speed, so joint k needs the
    product of pieces k's and k+1's factors to equal a's ratio across it over b's. The middle
    piece takes 1, by the corner's symmetry, and the rest follow outward.
    """
    n = len(a.pieces)
    need = [
        (speed(a.pieces[k], 1.0) / speed(a.pieces[k + 1], 0.0))
        / (speed(b.pieces[k], 1.0) / speed(b.pieces[k + 1], 0.0))
        for k in range(n - 1)
    ]
    mu = [1.0] * n
    mid = n // 2
    for k in range(mid + 1, n):
        mu[k] = need[k - 1] / mu[k - 1]
    for k in range(mid - 1, -1, -1):
        mu[k] = need[k] / mu[k + 1]
    return mu


def measure(a: Corner, b: Corner) -> dict[str, float]:
    """Over every section between the stations, a reweighted: largest curvature, largest rate of
    change of curvature inside the corner, largest step in curvature and edge at a joint."""
    mu = factors(a, b)
    x = np.linspace(0.0, 1.0, SAMPLES)
    qa = [moebius(p, m)(x) for p, m in zip(a.pieces, mu, strict=True)]
    qb = [p(x) for p in b.pieces]
    kmax = dkmax = step = edge = 0.0
    for h in H:
        ends = []
        for ea, eb in zip(qa, qb, strict=True):
            p1, p2, p3 = ((1.0 - h) * ea[i] + h * eb[i] for i in (1, 2, 3))
            sp = np.linalg.norm(p1, axis=1)
            cr = _cross(p1, p2)
            kappa = cr / sp**3
            dk = (_cross(p1, p3) * sp**2 - 3.0 * cr * np.sum(p1 * p2, axis=1)) / sp**6
            kmax = max(kmax, float(np.max(np.abs(kappa))))
            dkmax = max(dkmax, float(np.max(np.abs(dk))))
            ends.append((kappa[0], kappa[-1], p1[0], p1[-1]))
        for left, right in zip(ends[:-1], ends[1:], strict=True):
            step = max(step, abs(float(left[1] - right[0])))
            d0, d1 = left[3], right[2]
            c = float(np.dot(d0, d1) / (np.linalg.norm(d0) * np.linalg.norm(d1)))
            edge = max(edge, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
    return {"max_kappa": kmax, "max_dkappa_ds": dkmax, "joint_step": step, "edge_deg": edge}


def section_gap(a: Corner, b: Corner) -> float:
    """Largest distance between the sections with a reweighted and with b reweighted instead,
    compared at corresponding parameters: b's alone at g = t(mu, f) joins what a's alone does at f.
    """
    mu = factors(a, b)
    x = np.linspace(0.0, 1.0, SAMPLES)
    worst = 0.0
    for pa, pb, m in zip(a.pieces, b.pieces, mu, strict=True):
        g = m * x / ((1.0 - x) + m * x)
        ref_a, ref_b = moebius(pa, m)(x)[0], pb(x)[0]
        alt_a, alt_b = pa(g)[0], moebius(pb, 1.0 / m)(g)[0]
        for h in H:
            d = ((1 - h) * ref_a + h * ref_b) - ((1 - h) * alt_a + h * alt_b)
            worst = max(worst, float(np.max(np.linalg.norm(d, axis=1))))
    return worst


def row(
    part: str, turn_deg: float, neighbor: str, rule: str, am: Corner, bm: Corner, frac: float
) -> dict[str, object]:
    mu = factors(am, bm)
    return {
        "part": part,
        "turn_deg": turn_deg,
        "neighbor": neighbor,
        "rule": rule,
        "split_fraction": frac,
        "pieces": len(am.pieces),
        "max_factor": max(max(mu), 1.0 / min(mu)),
        "section_gap": section_gap(am, bm),
        **measure(am, bm),
    }


def main() -> None:
    rows: list[dict[str, object]] = []
    for turn in TURNS_RAD:
        turn_deg = round(math.degrees(turn), 9)
        a = spiral(1.0, L_T, turn)
        rows.append(row("A", turn_deg, "itself", "piece", a, a, float("nan")))
        # The plain radius whose setback equals the spiral's, so their sides agree.
        tb = -float(a.pieces[0](np.array([0.0]))[0][0, 0])
        for rb in (*PLAIN_RADII, tb / math.tan(turn / 2)):
            b = plain(rb, turn)
            name = f"plain r={rb:.3f}"
            for rule in ("turn", "length"):
                am, bm = correspond(a, b, rule)
                frac = joints(a, rule)[0] if rule == "turn" else joints(a, "length")[0]
                rows.append(row("A", turn_deg, name, rule, am, bm, frac))
            if turn_deg == 90.0:
                for fr in SCAN:
                    bm = split(b, [float(fr), 1.0 - float(fr)], "turn")
                    rows.append(row("A_scan", turn_deg, name, "scan", a, bm, float(fr)))
    turn = math.radians(90.0)
    a = spiral(1.0, L_T, turn)
    for rb, ltb in SECOND_SPIRALS:
        b = spiral(rb, ltb, turn)
        for rule in ("piece", "turn", "length"):
            am, bm = correspond(a, b, rule)
            name = f"spiral R={rb}, L_t={ltb:.3f}"
            rows.append(row("B", 90.0, name, rule, am, bm, float("nan")))
    keys = list(rows[0].keys())
    out = _DATA / "oml18_spiral_pieces.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=keys)
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})
    for r in rows:
        if r["part"] != "A_scan":
            print({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
