"""OpenVSP's edge, sharp and round end caps, built exactly on the FreeCAD section (oml.md section 3.3
item 12; IP-OML-25).

OpenVSP builds every end cap the same way (oml.md section 3.8, "OpenVSP's end caps"): it splits the
end section at the middle of its parameter into a bottom half and a top half, pairs each control
point of the bottom half with the top half's at the mirrored parameter, and joins each pair by a
profile. Here the recipe is applied to the FreeCAD section's own exact control net:

- each half is the section's own pieces, the bottom half running from the right side's midpoint
  down to the left side's, the top half reversed, so that piece k of the bottom half pairs with
  piece k of the reversed top half;
- each piece carries the station's lengthwise field, at the piece's own degree and over its own
  weight, as the loft builds it (`loft.piece_terms`), so that column j of a piece has a point P_j, a
  weight w_j and an outward lengthwise direction t_j (the unit vector of the field's control point,
  outward from the body);
- each column of paired points is joined by the profile of the closure's type, built from the
  pair's chord c, the two directions, and the closure's length factor L, offset O, strength S and
  sweep flag. The round cap's arc is an exact rational quadratic rather than Code-Eli's two cubics.

A cap is two rational Bezier patches per pair of pieces, the top half's (from the top point to the
tip) and the bottom half's (from the tip to the bottom point), quadratic or linear across the gap
and of the piece's degree around the body, each column's weights its section weight times the
profile's own. A pair whose two pieces carry different weights, or do not mirror each other, has no
rule yet and is refused, naming the station (oml.md section 3.3 item 12). Every quantity here is SI.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from oml import definition as od
from oml import loft
from oml import sections as sec

#: Patches of a cap carry this span index: -1 at the first station, the span count at the last.
FIRST_END = 0
LAST_END = -1

#: How closely the top half must mirror the bottom half for a cap to be built, in position (m) and
#: in weight (as a ratio): far above rounding, far below any asymmetry a designer would mean.
MIRROR_TOL_M = 1e-12
MIRROR_WEIGHT_TOL = 1e-12

#: Where one of a station's terms lies: its piece, and the part of it, in fractions.
Place = tuple[int, tuple[float, float]]

#: The mirror planes a cap respects: it joins top to bottom, so it is symmetric about the vertical
#: plane through the axis and, with no offset, the horizontal one, and about no other.
CAP_PLANES = (np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))


class CapRefused(ValueError):
    """An end cap the construction does not build, with why."""


def _one_degree(t: loft.PieceTerms) -> loft.PieceTerms:
    """The terms with points and weights at one degree, a column for each: a line's weight is a
    constant, raised to its points' degree."""
    degree = max(len(t.c), len(t.w)) - 1
    return loft.PieceTerms(*(loft.elevate(x, degree) for x in (t.c, t.d, t.e, t.w)))


def _end_station_terms(
    definition: od.Segment, end: int
) -> tuple[od.Station, list[loft.PieceTerms], list[Place]]:
    """The end station's pieces with its field, in each piece's own parameter; or, where it leaves a
    control blank, as the loft lays the station out in its end span, the one layout in which the
    field the loft finds is written (oml.md section 3.3). With them goes each one's place."""
    st = definition.stations[end]
    if isinstance(st.section, od.LABELED):
        raise CapRefused(
            f"station {st.name!r}: how a round, edge or sharp cap is built on a "
            f"{od.TYPE_NAMES[type(st.section)]} is not decided (OQ-DES-OML96)"
        )
    toward = od.Direction.NEXT if end == FIRST_END else od.Direction.PREVIOUS
    given = loft.given_controls(st, toward)
    if not given.whole:
        span = loft.layout(definition, 0 if end == FIRST_END else len(definition.stations) - 2)
        laid = span.a if end == FIRST_END else span.b
        if isinstance(st.section, loft.SMOOTH) and _any_turned(laid):
            raise _angled(st)
        return st, *_all_terms(laid)
    if isinstance(st.section, loft.SMOOTH) and any(c.components[[1, 2]].any() for c in given.sides):
        raise _angled(st)
    if isinstance(st.section, od.Circle):
        third = math.pi / 6
        section = loft.divided_circle(st.section.diameter_m, [(third, third)] * 4)
    else:
        section = loft.with_square_corners(sec.build(st))
    if isinstance(st.section, loft.SMOOTH):
        pieces = loft.whole_quarters(section)
    else:
        pieces, _ = loft.span_pieces(section, section)
    index = 0 if end == FIRST_END else len(definition.stations) - 1
    scale = loft.length_scale_m(definition, index)
    # A square corner's two sides take one direction there, as in the span beside it.
    sides, sharp, added, _ = loft.sharp_points(
        definition, st, section, given.sides, scale, f"station {st.name!r}"
    )
    ss = loft.SpanStation(
        st,
        section,
        pieces,
        sides,
        scale,
        isinstance(st.section, od.Circle),
        sharp=sharp,
        added=added,
    )
    return st, *_all_terms(ss)


def _any_turned(ss: loft.SpanStation) -> bool:
    """Whether any derivative the station sets or takes from its run is measured from a normal."""
    run = () if ss.solved is None else ss.solved.run
    laid = [ss, *(x for towards in run for x in towards if x is not None)]
    return any(loft.turned(x, p) for x in laid for p in x.pieces)


def _all_terms(ss: loft.SpanStation) -> tuple[list[loft.PieceTerms], list[Place]]:
    """Every piece's terms, each cut where the loft cuts its patch, in order around the section, and
    the place of each."""
    out, places = [], []
    for k in range(len(ss.pieces)):
        at = [0.0, *loft.patch_breaks([ss], k), 1.0]
        for lo, hi in zip(at, at[1:], strict=False):
            out.append(_one_degree(loft.piece_terms(loft.windowed(ss, lo, hi), k)))
            places.append((k, (lo, hi)))
    return out, places


def _angled(st: od.Station) -> CapRefused:
    return CapRefused(
        f"station {st.name!r}: how a round, edge or sharp cap is built on a "
        f"{od.TYPE_NAMES[type(st.section)]} that the body leaves at an angle or a slew is not "
        "decided (OQ-DES-OML96)"
    )


def _cartesian(hom: np.ndarray, w: np.ndarray) -> np.ndarray:
    return hom / w[:, None]


def _is_point(t: loft.PieceTerms) -> bool:
    """Whether a piece has no length, as a square corner's has none."""
    points = _cartesian(t.c, t.w)
    return float(np.max(np.abs(points - points[0]))) <= MIRROR_TOL_M


def _profile(
    closure: od.Closure,
    pup: np.ndarray,
    pdn: np.ndarray,
    tup: np.ndarray,
    tdn: np.ndarray,
    fwd: np.ndarray,
) -> tuple[list[np.ndarray], list[np.ndarray], list[float]]:
    """One column's profile: the top half's control points (from the top point to the tip), the
    bottom half's (from the tip to the bottom point), and their weights, shared by both halves."""
    chord = float(np.linalg.norm(pup - pdn))
    kind = closure.type
    degree = {od.ClosureType.EDGE: 1, od.ClosureType.SHARP: 2, od.ClosureType.ROUND: 2}[kind]
    if chord == 0.0:
        return [pup] * (degree + 1), [pdn] * (degree + 1), [1.0] * (degree + 1)
    ksweep = 1.0
    if closure.sweep:
        ave = (tup + tdn) / 2
        ave = ave / np.linalg.norm(ave)
        ksweep = 1.0 / math.sin(math.acos(max(-1.0, min(1.0, float(ave @ fwd)))))
    length = closure.length
    if kind is od.ClosureType.ROUND:
        disp = (pup - pdn) / chord
        theta_up = math.acos(max(-1.0, min(1.0, float(disp @ tup))))
        theta_dn = math.acos(max(-1.0, min(1.0, float(disp @ tdn))))
        theta = math.pi + theta_dn - theta_up
        radius = chord / (2 * math.sin(theta / 2))
        b = radius * math.tan(theta / 4)
        hup, hdn = pup + tup * b * length * ksweep, pdn + tdn * b * length * ksweep
        tip = (hup + hdn) / 2 + (hup - hdn) * closure.offset
        w = math.cos(theta / 4)
        return [pup, hup, tip], [tip, hdn, pdn], [1.0, w, 1.0]
    pushed_up = pup + tup * chord * length * ksweep / 2
    pushed_dn = pdn + tdn * chord * length * ksweep / 2
    tip = (pushed_up + pushed_dn) / 2 + (pushed_up - pushed_dn) * closure.offset
    if kind is od.ClosureType.EDGE:
        return [pup, tip], [tip, pdn], [1.0, 1.0]
    s = closure.strength
    cup = pup + tup * chord * length * ksweep / 2 * s
    cdn = pdn + tdn * chord * length * ksweep / 2 * s
    return [pup, cup, tip], [tip, cdn, pdn], [1.0, 1.0, 1.0]


def cap_patches(definition: od.Segment, end: int) -> list[loft.Patch]:
    """The end cap at the first (`end` = 0) or last (`end` = -1) station, whole: two exact patches
    per pair of pieces. Empty for an open, flat or point end, which FreeCAD closes with a planar
    face (oml.md section 3.3 item 11)."""
    st = definition.stations[end]
    if isinstance(st.section, od.Point):
        return []
    closure = st.closure
    if closure.type not in (od.ClosureType.EDGE, od.ClosureType.SHARP, od.ClosureType.ROUND):
        return []
    for plane in definition.mirror_planes:
        n = np.array(plane.normal)
        if not any(abs(abs(float(n @ c)) - 1.0) < 1e-12 for c in CAP_PLANES):
            raise CapRefused(
                f"station {st.name!r}: a {closure.type.value} cap joins top to bottom, so it is not "
                f"symmetric about mirror plane {plane.name!r}"
            )
        if abs(n[2]) > 0.5 and closure.offset != 0.0:
            raise CapRefused(
                f"station {st.name!r}: a cap with an offset is not symmetric about the horizontal "
                f"mirror plane {plane.name!r}"
            )
    st, terms, places = _end_station_terms(definition, end)
    n = len(terms)
    if n % 2:
        raise CapRefused(f"station {st.name!r}: a section of {n} pieces has no middle to split at")
    sign = -1.0 if end == FIRST_END else 1.0  # the field's +u direction, turned outward
    first_point = _cartesian(terms[0].c, terms[0].w)[0]
    last_point = _cartesian(terms[n // 2 - 1].c, terms[n // 2 - 1].w)[-1]
    fwd = last_point - first_point
    fwd = fwd / np.linalg.norm(fwd)
    index = FIRST_END if end == FIRST_END else len(definition.stations) - 1
    uppers, lowers = [], []
    for k in range(n // 2):
        bottom, top = terms[k], terms[n - 1 - k]
        if _is_point(bottom) and _is_point(top):
            continue  # two square corners: their pieces have no length, and no cap between them
        top_c, top_d, top_w = top.c[::-1], top.d[::-1], top.w[::-1]
        weight_tol = MIRROR_WEIGHT_TOL * max(1.0, float(np.max(np.abs(bottom.w))))
        if len(top_w) != len(bottom.w) or np.max(np.abs(top_w - bottom.w)) > weight_tol:
            raise CapRefused(
                f"station {st.name!r}: piece {k} and its mirror carry different weights, for which "
                "no rule is set (OQ-DES-OML96)"
            )
        pdn = _cartesian(bottom.c, bottom.w)
        pup = _cartesian(top_c, top_w)
        if np.max(np.abs(pdn[:, :2] - pup[:, :2])) > MIRROR_TOL_M:
            raise CapRefused(
                f"station {st.name!r}: piece {k} is not mirrored top to bottom, which a cap on this "
                "construction needs (OQ-DES-OML96)"
            )
        tdn = sign * _cartesian(bottom.d, bottom.w)
        tup = sign * _cartesian(top_d, top_w)
        upper, lower, weights = [], [], []
        for j in range(len(bottom.w)):
            unit_up = tup[j] / np.linalg.norm(tup[j])
            unit_dn = tdn[j] / np.linalg.norm(tdn[j])
            u_rows, l_rows, profile_w = _profile(closure, pup[j], pdn[j], unit_up, unit_dn, fwd)
            upper.append(u_rows)
            lower.append(l_rows)
            weights.append([float(bottom.w[j]) * pw for pw in profile_w])
        upper_poles = np.transpose(np.array(upper), (1, 0, 2))
        lower_poles = np.transpose(np.array(lower), (1, 0, 2))
        w = np.array(weights).T
        piece, part = places[k]
        uppers.append(loft.Patch(index, piece, part, upper_poles, w))
        lowers.append(loft.Patch(index, n + piece, part, lower_poles, w))
    return uppers + lowers


def _plane_values(
    patch: loft.Patch, s: float, f: float, normals: Sequence[np.ndarray]
) -> np.ndarray:
    p = loft.patch_point(patch, s, f)
    return np.array([float(n[1:] @ p[1:]) for n in normals])


def cell_cap_patches(definition: od.Segment, end: int) -> list[loft.Patch]:
    """The end cap's patches inside the symmetry cell, each cut exactly where a mirror plane
    crosses it, as the loft cuts its own (oml.md section 3.3 item 5)."""
    normals = loft.mirror_normals(definition)
    signs = [math.copysign(1.0, float(n[1:] @ loft.CELL_REFERENCE)) for n in normals]
    oriented = [s * n for s, n in zip(signs, normals, strict=True)]
    out = []
    for patch in cap_patches(definition, end):
        grid = np.linspace(0.0, 1.0, loft.CROSSING_SAMPLES + 1)
        cuts = {0.0, 1.0}
        for j in range(len(oriented)):
            col = np.array([_plane_values(patch, 0.5, float(f), oriented)[j] for f in grid])
            for i in range(loft.CROSSING_SAMPLES):
                if col[i] * col[i + 1] < 0 and min(abs(col[i]), abs(col[i + 1])) >= loft.ON_PLANE_M:
                    lo, hi = float(grid[i]), float(grid[i + 1])
                    sign_lo = math.copysign(1.0, col[i])
                    for _ in range(loft.BISECTION_STEPS):
                        mid = (lo + hi) / 2
                        if (
                            math.copysign(1.0, _plane_values(patch, 0.5, mid, oriented)[j])
                            == sign_lo
                        ):
                            lo = mid
                        else:
                            hi = mid
                    cuts.add((lo + hi) / 2)
        edges = sorted(cuts)
        hom = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], 2)
        for lo, hi in zip(edges, edges[1:], strict=False):
            if not all(_plane_values(patch, 0.5, (lo + hi) / 2, oriented) > loft.ON_PLANE_M):
                continue
            cut = np.array([loft.subdivide(row, lo, hi) for row in hom])
            first, last = patch.v_range
            part = tuple(first + (last - first) * f if f else first for f in (lo, hi))
            part = (part[0], last if hi == 1.0 else part[1])
            out.append(
                loft.Patch(patch.span, patch.piece, part, cut[..., :3] / cut[..., 3:], cut[..., 3])
            )
    return out
