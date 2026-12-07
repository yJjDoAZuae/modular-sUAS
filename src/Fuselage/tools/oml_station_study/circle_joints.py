"""How a straight ruled loft from a circle to a rounded rectangle behaves under each joint-speed rule.

The measurement behind OQ-DES-OML2's alternative 5 (doc/design/oml.md). Alternative 5 makes each
station's parameter speed continuous at its joints, which removes the edge between stations whose
sides are not parallel, but a circle's sides have zero length and so zero speed, which forces its
corners to slow to zero speed at their ends. This measures what that does on a ruled loft from a
circle, under:

- the joint rule: speed made continuous at every joint, or only at joints where the two stations'
  tangents differ (`measure_joining.JointRule`);
- the circle's pieces: sides of zero length, as today, or short arcs of the circle itself, of turn
  `side_turn_rad` each, so that every piece of the circle has a length.

The loft is the true ruled surface: its section at s is (1 - s) C_a + s C_b, at equal v. Its
curvature is measured at samples clustered toward each piece's ends,
since a ridge caused by a corner slowing to zero speed is confined to a stretch whose length
shrinks with s, using exact derivatives of each piece's rational Bezier form; edges are measured from exact end tangents (`measure_joining.ruled_joint_edge_rad`).
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from oml import sections as sec
from oml_station_study import measure_joining as mj

Vec = np.ndarray

#: Samples per piece: an even run through the middle, and a geometric run toward each end,
#: reaching END_SAMPLE_REACH of the piece from it.
MIDDLE_SAMPLES = 800
END_SAMPLES = 300
END_SAMPLE_REACH = 1e-7

#: Span fractions measured: dense toward the circle, where a slowed corner's ridge grows.
SPAN_FRACTIONS = (
    0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99,
)  # fmt: skip

#: A section speed below this, per unit piece fraction, is a stall, where curvature is undefined.
SPEED_FLOOR_M = 1e-12

CIRCLE_DIAMETER_M = 0.085
RECTANGLE_M = {"width_m": 0.1, "height_m": 0.1, "radius_m": 0.01}


def circle_with_arc_sides(
    diameter_m: float, side_turn_rad: float | Sequence[tuple[float, float]]
) -> sec.Section:
    """A circle with the rounded rectangle's pieces, each half side an arc of the circle and each
    corner the arc between, so that no piece has zero length. `side_turn_rad` is one turn for every
    half side, or per quarter the turns of the half side before its corner and after it. At 0 it is
    `sections.circle`."""
    base = sec.circle(diameter_m)
    if isinstance(side_turn_rad, (int, float)):
        if side_turn_rad == 0.0:
            return base
        turns = [(float(side_turn_rad), float(side_turn_rad))] * 4
    else:
        turns = list(side_turn_rad)
    radius = diameter_m / 2
    out: list[sec.Segment] = []
    # `base` is, per quarter, a half side, the corner arc, and a half side.
    for corner, (before, after) in zip(base.segments[1::3], turns, strict=True):
        if not isinstance(corner, sec.Arc):
            raise TypeError("a circle's every third piece, from the second, is its corner")
        sign = math.copysign(1.0, corner.turn_rad)
        first, b, a = corner.start_angle_rad, sign * before, sign * after
        inner = corner.turn_rad - b - a
        if inner * sign <= 0.0 or min(before, after) <= 0.0:
            raise ValueError("each half side's arc must turn, and leave the corner some turn")
        out += [
            _arc(corner.center, radius, first, b),
            _arc(corner.center, radius, first + b, inner),
            _arc(corner.center, radius, first + corner.turn_rad - a, a),
        ]
    return sec.Section(tuple(out))


def proportional_side_turns(rectangle: sec.Section) -> list[tuple[float, float]]:
    """Per quarter, the circle's half-side turns that give its pieces the rectangle's own
    proportions: each a quarter turn times that half side's share of the rectangle's quarter
    length (half side, corner, half side)."""
    segs = rectangle.segments
    out = []
    for q in range(4):
        before, corner, after = (segs[3 * q + i].length_m for i in range(3))
        total = before + corner + after
        out.append((math.pi / 2 * before / total, math.pi / 2 * after / total))
    return out


def _arc(center: Vec, radius_m: float, start_rad: float, turn_rad: float) -> sec.Arc:
    mid = start_rad + turn_rad / 2
    vertex = center + radius_m / math.cos(turn_rad / 2) * np.array([math.cos(mid), math.sin(mid)])
    return sec.Arc(center, radius_m, start_rad, turn_rad, vertex)


def _fractions() -> Vec:
    ends = np.geomspace(END_SAMPLE_REACH, 0.05, END_SAMPLES)
    middle = np.linspace(0.05, 0.95, MIDDLE_SAMPLES)
    return np.unique(np.concatenate([[0.0], ends, middle, 1 - ends[::-1], [1.0]]))


def _bernstein_matrix(n: int, fs: Vec) -> Vec:
    """Rows: the degree-`n` Bernstein basis at each fraction in `fs`."""
    if n < 0:
        return np.zeros((len(fs), 0))
    i = np.arange(n + 1)
    comb = np.array([math.comb(n, k) for k in i], dtype=float)
    return comb * fs[:, None] ** i * (1 - fs[:, None]) ** (n - i)


def piece_derivatives(st: mj.Station, piece: int, fs: Vec) -> tuple[Vec, Vec, Vec]:
    """A station piece's points and first two derivatives in its fraction at each of `fs`,
    exactly, from its rational Bezier form (`measure_joining.station_piece_nurbs`):
    differentiating the form avoids the rounding that differencing samples a few nanometers apart
    suffers."""
    poles, weights = mj.station_piece_nurbs(st, piece)
    c = np.hstack([poles * weights[:, None], weights[:, None]])
    n = len(c) - 1
    c1 = n * np.diff(c, axis=0)
    c2 = (n - 1) * np.diff(c1, axis=0)
    h0 = _bernstein_matrix(n, fs) @ c
    h1 = _bernstein_matrix(n - 1, fs) @ c1
    h2 = _bernstein_matrix(n - 2, fs) @ c2 if n >= 2 else np.zeros_like(h0)
    w0, w1, w2 = h0[:, 2:], h1[:, 2:], h2[:, 2:]
    p = h0[:, :2] / w0
    d1 = (h1[:, :2] - p * w1) / w0
    d2 = (h2[:, :2] - 2 * d1 * w1 - p * w2) / w0
    return p, d1, d2


def _with_unit_slopes(st: mj.Station) -> mj.Station:
    """The station under alternative 2: slopes of 1 make every cubic the identity."""
    return replace(st, end_slopes=((1.0, 1.0),) * len(st.section.segments))


def ruled_section_curvature(a: mj.Station, b: mj.Station, s: float) -> float:
    """The largest curvature inside any piece of the ruled loft's section at `s`, from exact
    derivatives. Stations without end slopes are taken under alternative 2."""
    a, b = (st if st.end_slopes is not None else _with_unit_slopes(st) for st in (a, b))
    fs = _fractions()
    worst = 0.0
    for piece in range(len(a.section.segments)):
        _, da1, da2 = piece_derivatives(a, piece, fs)
        _, db1, db2 = piece_derivatives(b, piece, fs)
        d1 = (1 - s) * da1 + s * db1
        d2 = (1 - s) * da2 + s * db2
        speed = np.linalg.norm(d1, axis=1)
        keep = speed > SPEED_FLOOR_M
        cross = np.abs(d1[keep, 0] * d2[keep, 1] - d1[keep, 1] * d2[keep, 0])
        if keep.any():
            worst = max(worst, float(np.max(cross / speed[keep] ** 3)))
    return worst


@dataclass(frozen=True, slots=True)
class Row:
    rectangle: str
    side_turn_deg: float
    rule: str
    curvature_per_m: list[float]
    max_edge_rad: float


def rectangles() -> dict[str, sec.Section]:
    """Rounded rectangles the circle is lofted to: a square and a rectangle, whose sides are
    parallel to the circle's tangents at the joints, and two keystones, whose sides are not."""
    out = {}
    for name, height, keystone in (
        ("square", 0.1, 0.5),
        ("100 x 80", 0.08, 0.5),
        ("keystone 0.4", 0.08, 0.4),
        ("keystone 0.3", 0.08, 0.3),
    ):
        rr = mj._rr(RECTANGLE_M["width_m"], height, RECTANGLE_M["radius_m"], keystone)
        out[name] = sec.rounded_rectangle(rr, name)
    return out


def _station(section: sec.Section, x_m: float) -> mj.Station:
    return mj.Station(x_m, section, 0.0, 1.0, 0.0, 0.05, 0.05)


def study(side_turns_rad: tuple[float, ...]) -> list[Row]:
    rows = []
    for name, rect in rectangles().items():
        for turn in side_turns_rad:
            a = _station(circle_with_arc_sides(CIRCLE_DIAMETER_M, turn), 0.0)
            b = _station(rect, 0.05)
            share = mj.shares(a.section, b.section)
            variants = [("own", a, b, mj.Spread.OWN)]
            for rule in mj.JointRule:
                try:
                    am, bm = mj.matched(a, b, rule)
                except mj.NotMonotone as refusal:
                    # Recorded, not skipped silently: a rule that cannot be built here is a result.
                    print(f"{name},{math.degrees(turn):g},matched {rule.value},refused: {refusal}")
                    continue
                variants.append((f"matched {rule.value}", am, bm, mj.Spread.MATCHED))
            for label, x, y, spread in variants:
                kappa = [ruled_section_curvature(x, y, s) for s in SPAN_FRACTIONS]
                edge = max(mj.ruled_joint_edge_rad(x, y, share, s, spread) for s in SPAN_FRACTIONS)
                rows.append(Row(name, math.degrees(turn), label, kappa, edge))
                print(_csv(rows[-1]), flush=True)
    return rows


def _csv(r: Row) -> str:
    worst = max(r.curvature_per_m)
    at = SPAN_FRACTIONS[r.curvature_per_m.index(worst)]
    return (
        f"{r.rectangle},{r.side_turn_deg:g},{r.rule},{worst / 1000:.5f},{at:g},"
        f"{math.degrees(r.max_edge_rad):.6f},"
        + ",".join(f"{k / 1000:.5f}" for k in r.curvature_per_m)
    )


def nose_with_controls(side_turns_rad: tuple[float, ...]) -> None:
    """Today's nose span from its 85 mm circle to its square on the quintic span with today's
    controls (angle 30 degrees, strength 1.25, curvature -1 at the circle), the circle's half
    sides arcs of each turn, under alternative 2 and alternative 5: the curvature and edge by
    `measure_joining.measure_span`. Printed as CSV."""
    a0, b = mj.cases()["nose circle to square"]
    print("side_turn_deg,rule,max_curvature_per_mm,at_s,max_edge_deg")
    for turn in side_turns_rad:
        a = replace(a0, section=circle_with_arc_sides(CIRCLE_DIAMETER_M, turn))
        for label, x, y, spread in (
            ("own", a, b, mj.Spread.OWN),
            ("matched every", *mj.matched(a, b), mj.Spread.MATCHED),
        ):
            r = mj.measure_span(x, y, spread)
            print(
                f"{math.degrees(turn):g},{label},{r.max_curvature_per_m / 1000:.5f},"
                f"{r.worst_s:.3f},{math.degrees(r.max_edge_rad):.4f}",
                flush=True,
            )


#: The rectangle proportions the arc-angle rule is measured on: (name, width, height, corner
#: radius, keystone, circle diameter), lengths in m.
PROPORTIONS_M = (
    ("square r5", 0.1, 0.1, 0.005, 0.5, 0.085),
    ("square r10", 0.1, 0.1, 0.01, 0.5, 0.085),
    ("square r20", 0.1, 0.1, 0.02, 0.5, 0.085),
    ("square r30", 0.1, 0.1, 0.03, 0.5, 0.085),
    ("square r40", 0.1, 0.1, 0.04, 0.5, 0.085),
    ("100 x 80 r10", 0.1, 0.08, 0.01, 0.5, 0.085),
    ("100 x 60 r10", 0.1, 0.06, 0.01, 0.5, 0.085),
    ("100 x 40 r10", 0.1, 0.04, 0.01, 0.5, 0.085),
    ("100 x 60 r20", 0.1, 0.06, 0.02, 0.5, 0.085),
    ("100 x 80 r10 keystone 0.4", 0.1, 0.08, 0.01, 0.4, 0.085),
    ("100 x 80 r10 keystone 0.3", 0.1, 0.08, 0.01, 0.3, 0.085),
    ("100 x 60 r10 keystone 0.3", 0.1, 0.06, 0.01, 0.3, 0.085),
    ("square r10, 60 mm circle", 0.1, 0.1, 0.01, 0.5, 0.06),
    ("100 x 80 r10 keystone 0.3, 60 mm circle", 0.1, 0.08, 0.01, 0.3, 0.06),
)  # fmt: skip

#: The uniform half-side turns swept for comparison: 5 to 42.5 degrees in steps of 2.5.
UNIFORM_TURNS_RAD = tuple(math.radians(5.0 + 2.5 * i) for i in range(16))


def _span_result(a: mj.Station, b: mj.Station) -> tuple[float, float]:
    """Alternative 5's largest curvature over the span and largest edge, for a ruled loft."""
    am, bm = mj.matched(a, b)
    share = mj.shares(a.section, b.section)
    kappa = max(ruled_section_curvature(am, bm, s) for s in SPAN_FRACTIONS)
    edge = max(mj.ruled_joint_edge_rad(am, bm, share, s, mj.Spread.MATCHED) for s in SPAN_FRACTIONS)
    return kappa, edge


def angle_rule_study() -> None:
    """For each rectangle in PROPORTIONS_M, alternative 5's ruled loft from the circle under the
    proportional rule and under each uniform turn. Printed as CSV: overshoot is the largest
    curvature over the larger of the two stations' own, less 1."""
    print("rectangle,rule,turns_deg,max_curvature_per_mm,overshoot_pct,max_edge_deg")
    for name, width, height, radius, keystone, diameter in PROPORTIONS_M:
        rect = sec.rounded_rectangle(mj._rr(width, height, radius, keystone), name)
        reference = max(1 / radius, 2 / diameter)
        b = _station(rect, 0.05)
        rules: list[tuple[str, Sequence[tuple[float, float]]]] = [
            ("proportional", proportional_side_turns(rect))
        ]
        rules += [(f"uniform {math.degrees(t):g}", [(t, t)] * 4) for t in UNIFORM_TURNS_RAD]
        for label, turns in rules:
            shown = "/".join(f"{math.degrees(x):.1f}" for x in (turns[0][0], turns[0][1]))
            try:
                a = _station(circle_with_arc_sides(diameter, turns), 0.0)
                kappa, edge = _span_result(a, b)
            except (mj.NotMonotone, ValueError) as refusal:
                print(f"{name},{label},{shown},refused: {refusal}", flush=True)
                continue
            print(
                f"{name},{label},{shown},{kappa / 1000:.5f},{100 * (kappa / reference - 1):.2f},"
                f"{math.degrees(edge):.6f}",
                flush=True,
            )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--side-turns-deg", type=float, nargs="+", default=[0.0, 5.0, 15.0],
        help="the circle's half-side arcs' turns to measure, in degrees",
    )  # fmt: skip
    parser.add_argument(
        "--nose", action="store_true",
        help="measure today's nose span with its controls instead of the ruled lofts",
    )  # fmt: skip
    parser.add_argument(
        "--angle-rule", action="store_true",
        help="measure the arc-angle rule on rectangles of other proportions",
    )  # fmt: skip
    args = parser.parse_args(argv)
    if args.angle_rule:
        angle_rule_study()
        return
    if args.nose:
        nose_with_controls(tuple(math.radians(t) for t in args.side_turns_deg))
        return
    print(
        "rectangle,side_turn_deg,rule,max_curvature_per_mm,at_s,max_edge_deg,"
        + ",".join(f"k_at_{s:g}" for s in SPAN_FRACTIONS)
    )
    study(tuple(math.radians(t) for t in args.side_turns_deg))


if __name__ == "__main__":
    main()
