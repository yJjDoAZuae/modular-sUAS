"""How spreading the section parameter within matched pieces changes a loft's curvature.

The measurement behind OQ-DES-OML2 (doc/design/oml.md). Two layouts of the section parameter v are
compared on the same span, with the same pieces (per quarter: half a side, the corner, half a side)
and the same share of v per piece:

- `OWN`: v spread within each piece as its exact form spreads it, a line by length and an arc as
  the symmetric rational quadratic (alternative 2). Its surface is a NURBS surface by construction:
  every term is a ratio of polynomials in v, so evaluating it here is evaluating that surface, with
  no approximation.
- `LENGTH`: v spread evenly by length within each piece (alternatives 4, and the 2026-11-30
  decision), which no NURBS surface holds exactly where joined arcs differ in turn. It is the
  reference the other is compared with.
- `MATCHED`: as `OWN`, then each station's piece reparameterized by a cubic polynomial so that the
  station's parameter speed is the same on both sides of every joint. Still a NURBS surface by
  construction: a ratio of polynomials composed with a polynomial is a ratio of polynomials.

Each section of the span is planar, since the stations' controls are equal round each, so its
curvature is measured in its plane: inside each piece from consecutive samples, and at each joint as
the turn of the tangent across it, which is zero unless the section has an edge there.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from enum import Enum

import numpy as np
import vsp_loft_replica as rp
from oml import definition as od
from oml import sections as sec

Vec = np.ndarray

#: Samples per piece when measuring a section's curvature, and sections per span.
SAMPLES_PER_PIECE = 2000
SECTIONS_PER_SPAN = 41

AXIS = np.array([1.0, 0.0, 0.0])


class Spread(Enum):
    OWN = "own"
    LENGTH = "length"
    MATCHED = "matched"


#: The largest end slope a cubic reparameterization may take and stay monotone (r' >= 0
#: throughout holds for end slopes in [0, 3]).
MONOTONE_SLOPE_LIMIT = 3.0

#: A piece shorter than this fraction of its section's longest is of zero length, as a circle's
#: sides are, built from a subtraction that leaves rounding residue.
ZERO_LENGTH_FRACTION = 1e-9


def rational_angle_fraction(turn_rad: float, t: float) -> float:
    """Where the symmetric rational quadratic of an arc turning `turn_rad` puts its parameter `t`,
    as a fraction of the arc's angle. Equal to t only at 0, 1/2 and 1; it depends on the turn, which
    is why two arcs of different turn are not joined at equal angle fractions."""
    half = abs(turn_rad) / 2
    w = math.cos(half)
    # In the arc's own frame, from angle -half to +half on a unit circle: P0 = (cos, -sin),
    # P1 = (1 / cos, 0), where the end tangents meet, and P2 = (cos, sin).
    b0, b1, b2 = (1 - t) ** 2, 2 * t * (1 - t) * w, t * t
    x = (b0 + b2) * math.cos(half) + b1 / math.cos(half)
    y = (b2 - b0) * math.sin(half)
    return (math.atan2(y, x) + half) / abs(turn_rad)


@dataclass(frozen=True, slots=True)
class Station:
    """A station of the span: its x, its section, and its controls, equal round the section."""

    x_m: float
    section: sec.Section
    angle_rad: float
    strength: float
    curvature: float
    half_width_m: float
    half_height_m: float
    #: Per piece, the cubic reparameterization's slopes at its start and end; None but for
    #: `Spread.MATCHED`.
    end_slopes: tuple[tuple[float, float], ...] | None = None


def end_speed_factor(seg: sec.Segment) -> float:
    """A piece's speed at either end, as a multiple of its length, in its own form's parameter:
    1 for a line, and sin(half) / half for the symmetric rational quadratic of an arc turning
    2 half, whose end speed is 2 w |P1 - P0| = 2 R sin(half)."""
    if isinstance(seg, sec.Arc):
        half = abs(seg.turn_rad) / 2
        return math.sin(half) / half
    return 1.0


class NotMonotone(ValueError):
    """A joint's speed cannot be reached by a cubic that keeps the parameter moving forward."""


class JointRule(Enum):
    """Which joints `matched` makes the parameter speed continuous at."""

    #: Every joint.
    EVERY = "every"
    #: Only joints where the two stations' tangents differ: where they agree, a weighted sum of
    #: the two cannot turn whatever the speeds, so those joints keep alternative 2's speeds.
    NON_PARALLEL = "non_parallel"


#: Two stations' tangents at a joint closer than this are parallel.
PARALLEL_TOL_RAD = 1e-9


def matched(a: Station, b: Station, rule: JointRule = JointRule.EVERY) -> tuple[Station, Station]:
    """The two stations with end slopes that make each one's parameter speed continuous at the
    joints `rule` selects. A piece's speed in v at an end is its length, times its end speed
    factor, times the slope there, divided by its share. At each such joint the common speed is the
    geometric mean of the two pieces' unreparameterized speeds, so each slope is the square root
    of their ratio; beside a piece of zero length, such as a circle's side, it is zero. At any
    other joint the slopes are 1, the piece's own form unchanged."""
    share = shares(a.section, b.section)
    n = len(share)
    selected = [
        rule is JointRule.EVERY or _joint_turn_rad(a, b, k) > PARALLEL_TOL_RAD for k in range(n)
    ]
    out = []
    for st in (a, b):
        segs = st.section.segments
        speed = [
            seg.length_m * end_speed_factor(seg) / w for seg, w in zip(segs, share, strict=True)
        ]
        floor = ZERO_LENGTH_FRACTION * max(speed)
        speed = [x if x > floor else 0.0 for x in speed]
        joint = [math.sqrt(speed[k] * speed[(k + 1) % n]) for k in range(n)]
        slopes = []
        for k in range(n):
            if speed[k] == 0.0:
                slopes.append((1.0, 1.0))
                continue
            pair = (
                joint[k - 1] / speed[k] if selected[k - 1] else 1.0,
                joint[k] / speed[k] if selected[k] else 1.0,
            )
            if max(pair) > MONOTONE_SLOPE_LIMIT:
                raise NotMonotone(
                    f"piece {k}: end slopes {pair[0]:.3f}, {pair[1]:.3f} exceed {MONOTONE_SLOPE_LIMIT}"
                )
            slopes.append(pair)
        out.append(_replace_slopes(st, tuple(slopes)))
    return out[0], out[1]


def _joint_turn_rad(a: Station, b: Station, k: int) -> float:
    """The angle between the two stations' tangents at the joint after piece `k`."""
    ta, tb = (st.section.segments[k].tangent(1.0) for st in (a, b))
    return math.acos(min(1.0, float(ta @ tb)))


def _replace_slopes(st: Station, slopes: tuple[tuple[float, float], ...]) -> Station:
    return replace(st, end_slopes=slopes)


def cubic_reparameterization(alpha: float, beta: float) -> Vec:
    """Bernstein coefficients of the cubic r with r(0) = 0, r(1) = 1, r'(0) = alpha, r'(1) = beta."""
    return np.array([0.0, alpha / 3, 1 - beta / 3, 1.0])


def _bernstein_eval(c: Vec, f: float) -> float:
    n = len(c) - 1
    return float(sum(math.comb(n, i) * f**i * (1 - f) ** (n - i) * c[i] for i in range(n + 1)))


def shares(a: sec.Section, b: sec.Section) -> list[float]:
    """Each piece's share of v: in proportion to its two stations' lengths averaged."""
    lengths = [(p.length_m + q.length_m) / 2 for p, q in zip(a.segments, b.segments, strict=True)]
    total = sum(lengths)
    return [length / total for length in lengths]


def _local(st: Station, piece: int, f: float, spread: Spread) -> float:
    """The fraction along the piece by length at which piece fraction `f` lands."""
    seg = st.section.segments[piece]
    if spread is Spread.MATCHED:
        if st.end_slopes is None:
            raise ValueError("Spread.MATCHED needs stations from matched()")
        f = _bernstein_eval(cubic_reparameterization(*st.end_slopes[piece]), f)
    if spread is not Spread.LENGTH and isinstance(seg, sec.Arc):
        return rational_angle_fraction(seg.turn_rad, f)
    return f


def section_point(st: Station, piece: int, f: float, spread: Spread) -> tuple[Vec, Vec]:
    """The station's point and true outward normal at piece fraction `f`, in (y, z)."""
    seg = st.section.segments[piece]
    g = _local(st, piece, f, spread)
    return seg.point(g), seg.normal(g)


def span_point(
    a: Station,
    b: Station,
    scales: tuple[float, float],
    s: float,
    piece: int,
    f: float,
    spread: Spread,
) -> Vec:
    """The quintic Hermite span (oml.md section 2.4, step 7) with the true-normal field."""
    h = rp.quintic_hermite_basis(s)
    out = np.zeros(3)
    for st, scale, hc, hd, he in (
        (a, scales[0], h[0], h[1], h[2]),
        (b, scales[1], h[5], h[4], h[3]),
    ):
        p, n = section_point(st, piece, f, spread)
        n3 = np.array([0.0, n[0], n[1]])
        c = np.array([st.x_m, p[0], p[1]])
        d = st.strength * scale * (math.cos(st.angle_rad) * AXIS + math.sin(st.angle_rad) * n3)
        e = st.curvature * scale * (math.cos(st.angle_rad) * n3 - math.sin(st.angle_rad) * AXIS)
        out += hc * c + hd * d + he * e
    return out


@dataclass(frozen=True, slots=True)
class Result:
    max_curvature_per_m: float
    max_edge_rad: float
    worst_s: float


def measure_span(a: Station, b: Station, spread: Spread) -> Result:
    """The largest curvature round any section inside the span, and the largest edge."""
    ext = [
        rp.StationExtent(np.array([st.x_m, 0.0, 0.0]), st.half_width_m, st.half_height_m)
        for st in (a, b)
    ]
    scales = (rp.loft_scale_m(ext[0], [ext[1]]), rp.loft_scale_m(ext[1], [ext[0]]))
    share = shares(a.section, b.section)
    worst = (0.0, 0.0, 0.0)
    for s in (np.arange(SECTIONS_PER_SPAN) + 0.5) / SECTIONS_PER_SPAN:
        kappa, edge = 0.0, 0.0
        ends: list[tuple[Vec, Vec]] = []
        for piece, w in enumerate(share):
            if w == 0.0:
                continue
            fs = np.linspace(0.0, 1.0, SAMPLES_PER_PIECE + 1)
            pts = np.array(
                [span_point(a, b, scales, float(s), piece, float(f), spread)[1:] for f in fs]
            )
            seg = np.diff(pts, axis=0)
            lengths = np.linalg.norm(seg, axis=1)
            keep = lengths > 0
            if keep.sum() >= 2:
                u = seg[keep] / lengths[keep, None]
                cross = u[:-1, 0] * u[1:, 1] - u[:-1, 1] * u[1:, 0]
                turn = np.arctan2(cross, np.einsum("ij,ij->i", u[:-1], u[1:]))
                mid = (lengths[keep][:-1] + lengths[keep][1:]) / 2
                kappa = max(kappa, float(np.max(np.abs(turn) / mid)))
                start = -3 * pts[0] + 4 * pts[1] - pts[2]
                end = 3 * pts[-1] - 4 * pts[-2] + pts[-3]
                ends.append((start / np.linalg.norm(start), end / np.linalg.norm(end)))
        for (_, out), (into, _) in zip(ends, ends[1:] + ends[:1], strict=True):
            edge = max(edge, math.acos(min(1.0, float(out @ into))))
        if kappa > worst[0]:
            worst = (kappa, worst[1], float(s))
        worst = (worst[0], max(worst[1], edge), worst[2])
    return Result(*worst)


def ruled_joint_edge_rad(
    a: Station, b: Station, share: list[float], s: float, spread: Spread = Spread.OWN
) -> float:
    """The largest turn of the tangent across a piece joint in the straight ruled loft's section
    (1 - s) C_a + s C_b, with v spread as each piece's exact form spreads it and `share` the
    pieces' shares of v. A piece's tangent in v is its tangent in its own fraction divided by its
    share; the shares are common to both stations, so they scale both terms alike and cannot
    change the tangent's direction across a joint. This measures that, rather than assuming it."""
    n = len(share)
    worst = 0.0
    for k in range(n):
        k2 = (k + 1) % n
        out = (
            sum(
                (wt * _piece_tangent(st, k, 1.0, spread) for st, wt in ((a, 1 - s), (b, s))),
                np.zeros(2),
            )
            / share[k]
        )
        into = (
            sum(
                (wt * _piece_tangent(st, k2, 0.0, spread) for st, wt in ((a, 1 - s), (b, s))),
                np.zeros(2),
            )
            / share[k2]
        )
        norms = float(np.linalg.norm(out) * np.linalg.norm(into))
        if norms > 0.0:
            worst = max(worst, math.acos(min(1.0, float(out @ into) / norms)))
    return worst


def _piece_tangent(st: Station, piece: int, f: float, spread: Spread) -> Vec:
    """The derivative of a station's piece in its own fraction, at an end, by a one-sided
    second-order difference."""
    h = 1e-6 if f == 0.0 else -1e-6
    p = [section_point(st, piece, f + i * h, spread)[0] for i in range(3)]
    return (-3 * p[0] + 4 * p[1] - p[2]) / (2 * h)


def _bernstein_product(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The Bernstein coefficients of the product of two polynomials given by theirs."""
    p, q = len(a) - 1, len(b) - 1
    out = np.zeros((p + q + 1,) + np.broadcast_shapes(a.shape[1:], b.shape[1:]))
    for i in range(p + 1):
        for j in range(q + 1):
            k = i + j
            out[k] = out[k] + math.comb(p, i) * math.comb(q, j) / math.comb(p + q, k) * (
                a[i] * b[j]
            )
    return out


def station_piece_nurbs(st: Station, piece: int) -> tuple[np.ndarray, np.ndarray]:
    """One station piece under `Spread.MATCHED` as a single rational Bezier, (poles in (y, z),
    weights): its own exact form (a line, or the arc's rational quadratic) composed with its cubic
    reparameterization. Degree 3 for a line, 6 for an arc."""
    if st.end_slopes is None:
        raise ValueError("needs stations from matched()")
    seg = st.section.segments[piece]
    if isinstance(seg, sec.Arc):
        poles, weights = seg.rational_quadratic()
    elif isinstance(seg, sec.Line):
        poles, weights = np.array([seg.start, seg.end]), np.ones(2)
    else:
        raise ValueError("only lines and arcs are composed here")
    n = len(poles) - 1
    r = cubic_reparameterization(*st.end_slopes[piece])
    one = np.ones(4) - r
    homogeneous = np.hstack([poles * weights[:, None], weights[:, None]])
    out = np.zeros((3 * n + 1, 3))
    for i in range(n + 1):
        term = np.ones(1)
        for _ in range(i):
            term = _bernstein_product(term, r)
        for _ in range(n - i):
            term = _bernstein_product(term, one)
        out += math.comb(n, i) * term[:, None] * homogeneous[i]
    return out[:, :2] / out[:, 2:], out[:, 2]


def section_pieces(a: Station, b: Station, s: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """The span's section at `s`, with v spread as each piece's exact form spreads it, as one
    rational Bezier per piece: (poles in (y, z), weights). For stations whose angle and curvature
    are zero, where the section in its plane is H0 C_a + H5 C_b; it shows that the surface
    measured here is a NURBS surface, by building its sections as NURBS curves."""
    if any(st.angle_rad or st.curvature for st in (a, b)):
        raise ValueError("the NURBS form is written here for zero angle and curvature only")
    h = rp.quintic_hermite_basis(s)
    out = []
    for pa, pb in zip(a.section.segments, b.section.segments, strict=True):
        if isinstance(pa, sec.Line) and isinstance(pb, sec.Line):
            poles = np.array([h[0] * pa.start + h[5] * pb.start, h[0] * pa.end + h[5] * pb.end])
            out.append((poles, np.ones(2)))
            continue
        if not (isinstance(pa, sec.Arc) and isinstance(pb, sec.Arc)):
            raise ValueError("pieces must correspond: line to line, arc to arc")
        qa, wa = pa.rational_quadratic()
        qb, wb = pb.rational_quadratic()
        num = h[0] * _bernstein_product(qa * wa[:, None], wb) + h[5] * _bernstein_product(
            qb * wb[:, None], wa
        )
        den = _bernstein_product(wa, wb)
        out.append((num / den[:, None], den))
    return out


def _rr(width_m: float, height_m: float, radius_m: float, keystone: float) -> od.RoundedRectangle:
    return od.RoundedRectangle(
        width_m=width_m,
        height_m=height_m,
        corner_radius_m=dict.fromkeys(od.Corner, radius_m),
        skew=0.0,
        vskew=0.0,
        keystone=keystone,
        key_corner=True,
        corner_rule=dict.fromkeys(od.Corner, od.CornerRule.QUINTIC),
    )


def cases() -> dict[str, tuple[Station, Station]]:
    """Today's nose span from its 85 mm circle to its 100 mm square, with its own controls, and
    two spans between rounded rectangles whose corners turn through different angles."""
    nose_a = Station(0.006, sec.circle(0.085), math.radians(30), 1.25, -1.0, 0.0425, 0.0425)
    nose_b = Station(
        0.05, sec.rounded_rectangle(_rr(0.1, 0.1, 0.01, 0.5), "b"), 0.0, 1.25, 0.0, 0.05, 0.05
    )
    square = Station(
        0.0, sec.rounded_rectangle(_rr(0.1, 0.1, 0.01, 0.5), "a"), 0.0, 1.0, 0.0, 0.05, 0.05
    )
    out = {"nose circle to square": (nose_a, nose_b)}
    out["nose circle to square, ruled"] = (
        replace(nose_a, angle_rad=0.0, strength=1.0, curvature=0.0),
        replace(nose_b, angle_rad=0.0, strength=1.0, curvature=0.0),
    )
    for keystone in (0.4, 0.3):
        other = Station(
            0.05,
            sec.rounded_rectangle(_rr(0.1, 0.08, 0.01, keystone), "b"),
            0.0,
            1.0,
            0.0,
            0.05,
            0.04,
        )
        out[f"square to keystone {keystone}"] = (square, other)
    tilt = math.radians(10)
    a, b = out["square to keystone 0.3"]
    out["square to keystone 0.3, angle 10 deg"] = (
        _with_angle(a, tilt),
        _with_angle(b, tilt),
    )
    return out


def _with_angle(st: Station, angle_rad: float) -> Station:
    return replace(st, angle_rad=angle_rad)


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    print("case,spread,max_curvature_per_mm,largest_section_curvature_per_mm,max_edge_deg,at_s")
    for name, (a, b) in cases().items():
        ends = max(seg.curvature(0.5) for st in (a, b) for seg in st.section.segments)
        for spread in Spread:
            if spread is Spread.MATCHED:
                a, b = matched(a, b)
            r = measure_span(a, b, spread)
            print(
                f"{name},{spread.value},{r.max_curvature_per_m / 1000:.5f},{ends / 1000:.5f},"
                f"{math.degrees(r.max_edge_rad):.4f},{r.worst_s:.3f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
