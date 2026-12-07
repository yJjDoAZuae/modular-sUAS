"""The corner-fixed layout for OQ-DES-OML2, built in FreeCAD in one symmetry cell and mirrored.

Alternative 5 composes every piece of a station with a cubic so that the station's parameter speed
is continuous at its joints. On a corner arc that triples the degree of the controls' field, and a
quintic spread of the controls across a corner then needs a patch of degree 27, over FreeCAD's 25.
The corner-fixed layout leaves every corner arc in its own rational form and reparameterizes only
the half sides: at a corner joint the half side takes the corner's own end speed, and at a side
midpoint the two half sides meet at the geometric mean of theirs.

This builds today's bodies under it, with the controls' field each needs:

- the tail's span from its 100 mm square to its 30 x 60 mm station 2, whose sides carry different
  controls, so each corner arc carries the quintic spread of OQ-DES-OML11's alternative 1, written
  in the arc's own rational parameter;
- the nose from its 60 mm circle through its 85 mm circle and its square to its second square, three
  spans with two stations between them, controls equal round each station.

Each span is the quintic span (oml.md section 2.4, step 7), built as one exact rational Bezier patch
per piece: quintic along the body, and round it the two stations' rational forms over the product
of their denominators. Only the pieces inside the symmetry cell are built, the cell being bounded by
the definition's mirror planes and holding the direction just above +y; a piece the cell's boundary
crosses is cut there exactly by Bezier subdivision. FreeCAD then mirrors the cell across each plane
until the set closes, and sews the result.

Measured: each patch's degree against FreeCAD's limit; the largest distance between each built patch
and the span's defining formula evaluated point by point (an independent path: trigonometric
evaluation of the arcs, the spread by `definition.corner_spread`); the sewn shell's validity and its
free edges; the turn of the surface normal across every seam of the shell, the piece joints, the
mirror seams and the stations between spans; across each station between spans, the first and
second derivatives from its two faces at the same point; and every section's largest curvature
against its stations', from exact derivatives of the patches. The nose is also built under
alternative 5 for comparison, whose degree with equal controls is within the limit.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
import vsp_loft_replica as rp
from oml import definition as od
from oml import sections as sec
from oml_station_study import circle_joints as cj
from oml_station_study import measure_joining as mj
from oml_station_study import two_spans as ts

Vec = np.ndarray

#: FreeCAD 1.1.3 refuses a B-spline surface above this degree (measured 2026-12-04: 26 raises
#: `Geom_BSplineSurface: invalid degree`).
FREECAD_MAX_DEGREE = 25
#: The quintic smoothstep's Bernstein coefficients: zero slope and second derivative at both ends.
QUINTIC_SPREAD = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 1.0])
#: A point this close to a mirror plane, in m, lies on it.
ON_PLANE_M = 1e-12
#: Samples per piece when finding where a mirror plane crosses it.
CROSSING_SAMPLES = 200
#: The direction, in (y, z), whose cell is built: just above +y, so it is inside exactly one cell.
CELL_REFERENCE = np.array([math.cos(1e-3), math.sin(1e-3)])
#: Fractions of a span at which sections are measured, and fractions of a seam's length sampled.
SECTION_S = np.linspace(0.0, 1.0, 41)
SEAM_SAMPLES = 9
#: Grid on which each patch is compared with the defining formula.
CHECK_S = (0.0, 0.25, 0.6, 1.0)
CHECK_F = (0.0, 0.2, 0.5, 0.85, 1.0)
#: A seam whose x extent is below this, in mm, lies along a station.
STATION_SEAM_MM = 1e-6


@dataclass(frozen=True, slots=True)
class SideControl:
    """One side's controls toward the span: angle (rad), strength and curvature (dimensionless)."""

    angle_rad: float
    strength: float
    curvature: float


@dataclass(frozen=True, slots=True)
class FieldStation:
    """A station with its controls by side, in `definition.Side` order (right, bottom, left, top),
    and its center's offset along z. `station` carries the section, x and extents; its own scalar
    controls are not used."""

    station: mj.Station
    sides: tuple[SideControl, SideControl, SideControl, SideControl]
    center_z_m: float = 0.0
    is_circle: bool = False


def is_corner(piece: int) -> bool:
    """Per quarter a half side, the corner and a half side: the corner is the middle one."""
    return piece % 3 == 1


def piece_sides(piece: int) -> tuple[int, int]:
    """The sides a piece's two ends belong to. Quarter q runs from side q's midpoint through the
    corner between sides q and q + 1 to side q + 1's midpoint; only a corner's ends differ."""
    q, i = divmod(piece, 3)
    if i == 0:
        return q, q
    if i == 2:
        return (q + 1) % 4, (q + 1) % 4
    return q, (q + 1) % 4


# --- layouts -------------------------------------------------------------------------------------


def corner_fixed(a: mj.Station, b: mj.Station) -> tuple[mj.Station, mj.Station]:
    """The two stations with end slopes under the corner-fixed layout. A piece's speed in v at an
    end is its length times its end speed factor times the slope there, over its share. A corner
    keeps slopes (1, 1), its own form; a half side takes the corner's speed at the corner joint and
    meets the other half side at the geometric mean of their speeds at the side midpoint."""
    share = mj.shares(a.section, b.section)
    n = len(share)
    out = []
    for st in (a, b):
        speed = [
            seg.length_m * mj.end_speed_factor(seg) / w
            for seg, w in zip(st.section.segments, share, strict=True)
        ]
        if min(speed) <= 0.0:
            raise mj.NotMonotone("a piece of zero length has no speed to match")
        slopes = []
        for k in range(n):
            if is_corner(k):
                slopes.append((1.0, 1.0))
                continue
            prev, nxt = (k - 1) % n, (k + 1) % n
            start = speed[prev] / speed[k] if is_corner(prev) else math.sqrt(speed[prev] / speed[k])
            end = speed[nxt] / speed[k] if is_corner(nxt) else math.sqrt(speed[nxt] / speed[k])
            arc = isinstance(st.section.segments[k], sec.Arc)
            if arc and max(start, end) > mj.MONOTONE_SLOPE_LIMIT:
                raise mj.NotMonotone(f"piece {k}: end slopes {start:.3f}, {end:.3f} on an arc")
            slopes.append((start, end))
        out.append(mj._replace_slopes(st, tuple(slopes)))
    return out[0], out[1]


def reparameterization(alpha: float, beta: float) -> np.ndarray:
    """Bernstein coefficients of a monotone polynomial r with r(0) = 0, r(1) = 1, r'(0) = alpha,
    r'(1) = beta: the cubic where it is monotone (both slopes at most 3), otherwise the least degree
    k whose coefficients 0, alpha / k, ..., 1 - beta / k, 1 can rise evenly, k >= alpha + beta.
    Only a line takes a degree above 3 here: its field is constant, so its patch's degree is k."""
    if max(alpha, beta) <= mj.MONOTONE_SLOPE_LIMIT:
        return mj.cubic_reparameterization(alpha, beta)
    k = max(4, math.ceil(alpha + beta))
    inner = np.linspace(alpha / k, 1 - beta / k, k - 1)
    return np.concatenate([[0.0], inner, [1.0]])


def _form_fraction(st: mj.Station, piece: int, f: float) -> float:
    """The piece's own form parameter at v fraction `f`: its reparameterization applied."""
    return mj._bernstein_eval(reparameterization(*st.end_slopes[piece]), f)


def station_point(st: mj.Station, piece: int, f: float) -> tuple[Vec, Vec]:
    """The station's point and outward normal in (y, z) at v fraction `f`, by trigonometry."""
    seg = st.section.segments[piece]
    t = _form_fraction(st, piece, f)
    g = mj.rational_angle_fraction(seg.turn_rad, t) if isinstance(seg, sec.Arc) else t
    return seg.point(g), seg.normal(g)


def inverse_fraction(st: mj.Station, piece: int, t: float) -> float:
    """The v fraction at which the piece reaches form parameter `t`, by bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(ts.BISECTION_STEPS):
        mid = (lo + hi) / 2
        if _form_fraction(st, piece, mid) < t:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


LAYOUTS = {"corner-fixed": corner_fixed, "alternative 5": mj.matched}


# --- Bernstein algebra ---------------------------------------------------------------------------


def _elevate(c: np.ndarray, degree: int) -> np.ndarray:
    """The same polynomial in the Bernstein basis of a higher degree."""
    while len(c) - 1 < degree:
        n = len(c) - 1
        i = np.arange(n + 2).reshape((-1,) + (1,) * (c.ndim - 1))
        padded_lo = np.concatenate([np.zeros_like(c[:1]), c])
        padded_hi = np.concatenate([c, np.zeros_like(c[:1])])
        c = i / (n + 1) * padded_lo + (1 - i / (n + 1)) * padded_hi
    return c


def _compose(c: np.ndarray, r: np.ndarray) -> np.ndarray:
    """c(r(f)) for a Bernstein polynomial c of degree n and r of degree m: degree n m."""
    n = len(c) - 1
    one = 1.0 - r
    out = 0.0
    for i in range(n + 1):
        term = np.ones(1)
        for _ in range(i):
            term = mj._bernstein_product(term, r)
        for _ in range(n - i):
            term = mj._bernstein_product(term, one)
        out = out + math.comb(n, i) * mj._bernstein_product(term, c[i : i + 1])
    return np.asarray(out)


def _blend(values: tuple[float, float], spread: np.ndarray) -> np.ndarray:
    """(1 - g) a + g b in Bernstein form; a constant where the two sides agree."""
    a, b = values
    if a == b:
        return np.array([a])
    return a + (b - a) * spread


# --- one station piece, one span patch -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PieceTerms:
    """A station piece's position, first and second derivative across it, in 3D, as homogeneous
    Bernstein numerators in v of one degree, over the weight `w` of its own degree."""

    c: np.ndarray
    d: np.ndarray
    e: np.ndarray
    w: np.ndarray


def piece_terms(fs: FieldStation, piece: int, scale_m: float) -> PieceTerms:
    """The terms in the piece's own form parameter, with the controls' field on it, then composed
    with the piece's cubic unless that is the identity (a corner under the corner-fixed layout).

    On a corner whose sides' controls differ, each control coefficient follows the quintic spread in
    the arc's own rational parameter t, as OQ-DES-OML11's alternative 1 blends components, so the
    field is rational of degree 2 + 5 over the arc's weights. Elsewhere the controls are constant."""
    st = fs.station
    seg = st.section.segments[piece]
    if isinstance(seg, sec.Arc):
        poles, w = seg.rational_quadratic()
        num_p = poles * w[:, None]
        num_n = (num_p - np.outer(w, seg.center)) / seg.radius_m
    elif isinstance(seg, sec.Line):
        num_p, w = np.array([seg.start, seg.end]), np.ones(1)
        num_n = seg.normal(0.0)[None, :]
    else:
        raise TypeError("only lines and arcs are built here")
    first, second = (fs.sides[i] for i in piece_sides(piece))
    if fs.is_circle and len({*fs.sides}) > 1:
        raise ValueError(
            "a circle whose sides' controls differ is not built here: its spread over the quarter "
            "is not yet exact within the degree limit (OQ-DES-OML11)"
        )
    spread = QUINTIC_SPREAD if is_corner(piece) else np.array([0.0])

    def coefficient(fn) -> np.ndarray:  # noqa: ANN001
        return _blend((fn(first), fn(second)), spread)

    cp = coefficient(lambda c: c.strength * math.cos(c.angle_rad))
    cn = coefficient(lambda c: c.strength * math.sin(c.angle_rad))
    ep = coefficient(lambda c: -c.curvature * math.sin(c.angle_rad))
    en = coefficient(lambda c: c.curvature * math.cos(c.angle_rad))
    axis = np.hstack([w[:, None], np.zeros((len(w), 2))])
    normal = np.hstack([np.zeros((len(num_n), 1)), num_n])
    position = np.hstack(
        [
            _elevate(st.x_m * w, len(num_p) - 1)[:, None],
            num_p + _elevate(np.outer(w, [0.0, fs.center_z_m]), len(num_p) - 1),
        ]
    )
    d = scale_m * (_sum(mj._bernstein_product(cp, axis), mj._bernstein_product(cn, normal)))
    e = scale_m * (_sum(mj._bernstein_product(ep, axis), mj._bernstein_product(en, normal)))
    degree = max(len(x) - 1 for x in (position, d, e))
    c, d, e = (_elevate(x, degree) for x in (position, d, e))
    slopes = st.end_slopes[piece] if st.end_slopes is not None else (1.0, 1.0)
    if slopes != (1.0, 1.0):
        r = reparameterization(*slopes)
        c, d, e, w = (_compose(x, r) for x in (c, d, e, w))
    return PieceTerms(c, d, e, w)


def _sum(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    degree = max(len(a), len(b)) - 1
    return _elevate(a, degree) + _elevate(b, degree)


def span_patch(
    a: FieldStation, b: FieldStation, piece: int, scales_m: tuple[float, float]
) -> tuple[np.ndarray, np.ndarray]:
    """One piece of the quintic span, exactly: poles 6 x (M + 1) x 3 in m, first index along the
    body, and weights 6 x (M + 1). The quintic's Bezier poles in s are C_a, C_a + D_a / 5,
    C_a + 2 D_a / 5 + E_a / 20 and their mirror at b; over the common denominator w_a w_b each is
    a polynomial in v of degree M = max(m_a + d_b, m_b + d_a)."""
    ta, tb = piece_terms(a, piece, scales_m[0]), piece_terms(b, piece, scales_m[1])
    ca, da, ea = (mj._bernstein_product(x, tb.w) for x in (ta.c, ta.d, ta.e))
    cb, db, eb = (mj._bernstein_product(x, ta.w) for x in (tb.c, tb.d, tb.e))
    den = mj._bernstein_product(ta.w, tb.w)
    degree = max(len(x) - 1 for x in (ca, cb, den))
    ca, da, ea, cb, db, eb = (_elevate(x, degree) for x in (ca, da, ea, cb, db, eb))
    den = _elevate(den, degree)
    rows = [
        ca,
        ca + da / 5,
        ca + 2 * da / 5 + ea / 20,
        cb - 2 * db / 5 + eb / 20,
        cb - db / 5,
        cb,
    ]
    return np.array([r / den[:, None] for r in rows]), np.tile(den, (6, 1))


def _components(c: SideControl) -> Vec:
    """A side's derivative coefficients on the axis and the normal: S cos, S sin, -K sin, K cos."""
    return np.array(
        [
            c.strength * math.cos(c.angle_rad),
            c.strength * math.sin(c.angle_rad),
            -c.curvature * math.sin(c.angle_rad),
            c.curvature * math.cos(c.angle_rad),
        ]
    )


def defining_point(
    a: FieldStation, b: FieldStation, scales_m: tuple[float, float], s: float, piece: int, f: float
) -> Vec:
    """The span's point by its definition, evaluated directly: each station's point and normal by
    trigonometry at its own form's parameter, the controls blended by `definition.corner_spread`."""
    h = rp.quintic_hermite_basis(s)
    out = np.zeros(3)
    for fs, scale, hc, hd, he in (
        (a, scales_m[0], h[0], h[1], h[2]),
        (b, scales_m[1], h[5], h[4], h[3]),
    ):
        st = fs.station
        p, n = station_point(st, piece, f)
        t = _form_fraction(st, piece, f)
        first, second = (fs.sides[i] for i in piece_sides(piece))
        g = od.corner_spread(od.CornerRule.QUINTIC, min(1.0, max(0.0, t)))

        n3 = np.array([0.0, n[0], n[1]])
        cp, cn, ep, en = (1 - g) * _components(first) + g * _components(second)
        c3 = np.array([st.x_m, p[0], p[1] + fs.center_z_m])
        out += hc * c3 + scale * (hd * (cp * mj.AXIS + cn * n3) + he * (ep * mj.AXIS + en * n3))
    return out


# --- the symmetry cell ---------------------------------------------------------------------------


def _plane_values(fs: FieldStation, piece: int, f: float, normals: Sequence[Vec]) -> Vec:
    p = station_point(fs.station, piece, f)[0]
    yz = np.array([p[0], p[1] + fs.center_z_m])
    return np.array([n[1] * yz[0] + n[2] * yz[1] for n in normals])


def _breakpoints(fs: FieldStation, piece: int, normals: Sequence[Vec]) -> list[float]:
    fs_grid = np.linspace(0.0, 1.0, CROSSING_SAMPLES + 1)
    values = np.array([_plane_values(fs, piece, float(f), normals) for f in fs_grid])
    out = {0.0, 1.0}
    for j in range(len(normals)):
        col = values[:, j]
        for i, v in enumerate(col):
            if abs(v) < ON_PLANE_M:
                out.add(float(fs_grid[i]))
        for i in range(CROSSING_SAMPLES):
            if col[i] * col[i + 1] < 0 and min(abs(col[i]), abs(col[i + 1])) >= ON_PLANE_M:
                lo, hi = float(fs_grid[i]), float(fs_grid[i + 1])
                sign_lo = math.copysign(1.0, col[i])
                for _ in range(ts.BISECTION_STEPS):
                    mid = (lo + hi) / 2
                    if math.copysign(1.0, _plane_values(fs, piece, mid, normals)[j]) == sign_lo:
                        lo = mid
                    else:
                        hi = mid
                out.add((lo + hi) / 2)
    return sorted(out)


def cell_ranges(
    a: FieldStation, b: FieldStation, normals: Sequence[Vec]
) -> list[tuple[int, float, float]]:
    """The pieces inside the symmetry cell and the range of v of each that is, from where the
    mirror planes cross both stations. Both stations must be crossed at the same v; a station not
    symmetric about a plane would not be, and is refused."""
    signs = [math.copysign(1.0, float(n[1:] @ CELL_REFERENCE)) for n in normals]
    oriented = [s * n for s, n in zip(signs, normals, strict=True)]
    out = []
    for piece in range(len(a.station.section.segments)):
        ba, bb = _breakpoints(a, piece, oriented), _breakpoints(b, piece, oriented)
        if len(ba) != len(bb) or max(abs(x - y) for x, y in zip(ba, bb, strict=True)) > 1e-9:
            raise ValueError(
                f"piece {piece}: the mirror planes cross the two stations at different v"
            )
        for lo, hi in zip(ba, ba[1:], strict=False):
            mid = (lo + hi) / 2
            if all(_plane_values(a, piece, mid, oriented) > ON_PLANE_M):
                if out and out[-1][0] == piece and out[-1][2] == lo:
                    out[-1] = (piece, out[-1][1], hi)
                else:
                    out.append((piece, lo, hi))
    return out


# --- curvature from the patches ------------------------------------------------------------------


def section_curvature(
    poles: np.ndarray, weights: np.ndarray, s: float, f0: float, f1: float
) -> float:
    """The largest curvature of the patch's section at `s` over v in [f0, f1], from exact
    derivatives of its rational form, at samples clustered toward the ends."""
    bs = cj._bernstein_matrix(5, np.array([s]))[0]
    hom = np.tensordot(
        bs, np.concatenate([poles * weights[..., None], weights[..., None]], axis=2), 1
    )
    n = len(hom) - 1
    h1 = n * np.diff(hom, axis=0)
    h2 = (n - 1) * np.diff(h1, axis=0)
    fs = f0 + (f1 - f0) * cj._fractions()
    x0, x1, x2 = (cj._bernstein_matrix(n - i, fs) @ h for i, h in enumerate((hom, h1, h2)))
    w0, w1, w2 = x0[:, 3:], x1[:, 3:], x2[:, 3:]
    p = x0[:, :3] / w0
    d1 = (x1[:, :3] - p * w1) / w0
    d2 = (x2[:, :3] - 2 * d1 * w1 - p * w2) / w0
    speed = np.linalg.norm(d1, axis=1)
    keep = speed > cj.SPEED_FLOOR_M
    return float(np.max(np.linalg.norm(np.cross(d1[keep], d2[keep]), axis=1) / speed[keep] ** 3))


def station_curvature_per_m(fs: FieldStation) -> float:
    return max(seg.curvature(0.5) for seg in fs.station.section.segments)


# --- bodies --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Body:
    name: str
    stations: tuple[FieldStation, ...]
    #: The loft scale of each station, from both its neighbors in the full body (points included).
    scales_m: tuple[float, ...]
    mirror_normals: tuple[Vec, ...]


def _ext(x: float, z: float, hw: float, hh: float) -> rp.StationExtent:
    return rp.StationExtent(np.array([x, 0.0, z]), hw, hh)


def _square(x: float) -> mj.Station:
    return mj.Station(
        x, sec.rounded_rectangle(mj._rr(0.1, 0.1, 0.01, 0.5), "square"), 0, 1, 0, 0.05, 0.05
    )


def _all(c: SideControl) -> tuple[SideControl, SideControl, SideControl, SideControl]:
    return (c, c, c, c)


def tail() -> Body:
    """The tail's span from station 1 to station 2 (oml/tail.toml): station 2's sides differ."""
    s1 = FieldStation(_square(0.15), _all(SideControl(0.0, 1.5, 0.0)))
    rect = mj.Station(
        0.25,
        sec.rounded_rectangle(mj._rr(0.03, 0.06, 0.01, 0.5), "tail station 2"),
        0,
        1,
        0,
        0.015,
        0.03,
    )
    right = SideControl(-0.2181661564992912, 3.0, 0.0)
    s2 = FieldStation(
        rect,
        (right, SideControl(-0.5235987755982988, 1.25, 0.0), right, SideControl(0.0, 0.75, 0.0)),
        center_z_m=0.02,
    )
    ext = [
        _ext(0.15, 0.0, 0.0, 0.0),
        _ext(0.15, 0.0, 0.05, 0.05),
        _ext(0.25, 0.02, 0.015, 0.03),
        _ext(0.25, 0.02, 0.0, 0.0),
    ]
    scales = (rp.loft_scale_m(ext[1], [ext[0], ext[2]]), rp.loft_scale_m(ext[2], [ext[1], ext[3]]))
    return Body("tail station 1 to 2", (s1, s2), scales, (np.array([0.0, 1.0, 0.0]),))


def nose() -> Body:
    """The nose from station 1 to station 4 (oml/nose.toml). Both circles take the square's
    proportions: the 85 mm one from its neighbor, and the span between the circles from the nearest
    rounded rectangle, the square, under the one-layout rule."""
    turns = cj.proportional_side_turns(_square(0.0).section)
    c60 = mj.Station(0.0, cj.circle_with_arc_sides(0.06, turns), 0, 1, 0, 0.03, 0.03)
    c85 = mj.Station(0.006, cj.circle_with_arc_sides(0.085, turns), 0, 1, 0, 0.0425, 0.0425)
    stations = (
        FieldStation(c60, _all(SideControl(math.pi / 2, 0.75, 0.0)), is_circle=True),
        FieldStation(c85, _all(SideControl(math.radians(30), 1.25, -1.0)), is_circle=True),
        FieldStation(_square(0.05), _all(SideControl(0.0, 1.25, 0.0))),
        FieldStation(_square(0.1), _all(SideControl(0.0, 1.0, 0.0))),
    )
    ext = [
        _ext(0.0, 0.0, 0.0, 0.0),
        _ext(0.0, 0.0, 0.03, 0.03),
        _ext(0.006, 0.0, 0.0425, 0.0425),
        _ext(0.05, 0.0, 0.05, 0.05),
        _ext(0.1, 0.0, 0.05, 0.05),
        _ext(0.1, 0.0, 0.0, 0.0),
    ]
    scales = tuple(rp.loft_scale_m(ext[i], [ext[i - 1], ext[i + 1]]) for i in range(1, 5))
    r = math.sqrt(0.5)
    normals = (np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]), np.array([0.0, r, -r]))
    return Body("nose station 1 to 4", stations, scales, normals)


# --- FreeCAD -------------------------------------------------------------------------------------


@dataclass
class SpanBuild:
    a: FieldStation
    b: FieldStation
    scales_m: tuple[float, float]
    ranges: list[tuple[int, float, float]]
    patches: dict[int, tuple[np.ndarray, np.ndarray]]


def layout_spans(bd: Body, layout: str) -> list[SpanBuild]:
    out = []
    for i in range(len(bd.stations) - 1):
        a, b = bd.stations[i], bd.stations[i + 1]
        sa, sb = LAYOUTS[layout](a.station, b.station)
        a, b = replace(a, station=sa), replace(b, station=sb)
        scales = (bd.scales_m[i], bd.scales_m[i + 1])
        ranges = cell_ranges(a, b, bd.mirror_normals)
        patches = {k: span_patch(a, b, k, scales) for k in sorted({r[0] for r in ranges})}
        out.append(SpanBuild(a, b, scales, ranges, patches))
    return out


def max_degree(spans: list[SpanBuild]) -> int:
    return max(p.shape[1] - 1 for sp in spans for p, _ in sp.patches.values())


def _point(v) -> Vec:  # noqa: ANN001
    return np.array([v.x, v.y, v.z])


def measure(Part, App, bd: Body, layout: str) -> dict[str, object]:  # noqa: ANN001
    result: dict[str, object] = {"body": bd.name, "layout": layout}
    try:
        spans = layout_spans(bd, layout)
    except mj.NotMonotone as refusal:
        result["refused"] = str(refusal)
        return result
    result["degree"] = max_degree(spans)
    result["slopes"] = [
        (round(min(min(x) for x in st.end_slopes), 3), round(max(max(x) for x in st.end_slopes), 3))
        for sp in spans
        for st in (sp.a.station, sp.b.station)
    ]
    result["patches_per_span"] = [len(sp.ranges) for sp in spans]
    if result["degree"] > FREECAD_MAX_DEGREE:
        result["built"] = False
        return result
    # Exactness: each full piece patch against the definition, in m.
    err = 0.0
    surfaces: list[dict[int, object]] = []
    for sp in spans:
        built = {k: ts.build_patch(Part, App, p, w) for k, (p, w) in sp.patches.items()}
        surfaces.append(built)
        for k, srf in built.items():
            for s in CHECK_S:
                for f in CHECK_F:
                    q = defining_point(sp.a, sp.b, sp.scales_m, s, k, f)
                    err = max(err, float(np.linalg.norm(_point(srf.value(f, s)) - q)))
    result["patch_error_m"] = err
    # The cell: each range cut from its piece's patch, in mm.
    cell_faces = []
    for sp in spans:
        for k, f0, f1 in sp.ranges:
            p, w = sp.patches[k]
            srf = ts.build_patch(Part, App, p, w, ts.M_TO_MM)
            if (f0, f1) != (0.0, 1.0):
                srf.segment(f0, f1, 0.0, 1.0)
            cell_faces.append(Part.Face(srf))
    result["cell_faces"] = len(cell_faces)
    # Mirror until the set closes.
    faces = list(cell_faces)
    keys = {_face_key(f) for f in faces}
    frontier = list(faces)
    while frontier:
        new = []
        for face in frontier:
            for n in bd.mirror_normals:
                m = face.mirror(App.Vector(0, 0, 0), App.Vector(*map(float, n)))
                key = _face_key(m)
                if key not in keys:
                    keys.add(key)
                    new.append(m)
        faces += new
        frontier = new
    result["faces"] = len(faces)
    shell = Part.Shell(faces)
    shell.sewShape(ts.SEW_TOLERANCE_M * ts.M_TO_MM)
    result["valid"] = bool(shell.isValid())
    owners: dict[int, list] = {}
    edges: dict[int, object] = {}
    for face in shell.Faces:
        for e in face.Edges:
            owners.setdefault(e.hashCode(), []).append(face)
            edges[e.hashCode()] = e
    free = [edges[h] for h, fl in owners.items() if len(fl) == 1]
    ends = {bd.stations[0].station.x_m * ts.M_TO_MM, bd.stations[-1].station.x_m * ts.M_TO_MM}
    result["free_edges"] = len(free)
    result["free_edges_off_ends"] = sum(
        1
        for e in free
        if not any(
            abs(e.BoundBox.XMin - x) < STATION_SEAM_MM
            and abs(e.BoundBox.XMax - x) < STATION_SEAM_MM
            for x in ends
        )
    )
    lateral, across = 0.0, 0.0
    for h, fl in owners.items():
        if len(fl) != 2:
            continue
        e = edges[h]
        turn = 0.0
        for v in e.discretize(SEAM_SAMPLES):
            ns = []
            for face in fl:
                u, w = face.Surface.parameter(v)
                ns.append(_point(face.normalAt(u, w)))
            angle = ts._turn(ns[0], ns[1])
            turn = max(turn, min(angle, math.pi - angle))
        if e.BoundBox.XLength < STATION_SEAM_MM:
            across = max(across, turn)
        else:
            lateral = max(lateral, turn)
    result["seam_turn_along_body_deg"] = math.degrees(lateral)
    result["seam_turn_across_stations_deg"] = math.degrees(across)
    # Across each station between spans: derivatives from both faces at one point.
    joins = []
    for left, right, sl, sr in zip(surfaces, surfaces[1:], spans, spans[1:], strict=False):
        joins.append(_station_join(left, right, sl.b.station, sr.a.station))
    result["station_joins"] = joins
    # Curvature of every section of the cell, against the stations'.
    over = []
    for sp in spans:
        reference = max(station_curvature_per_m(sp.a), station_curvature_per_m(sp.b))
        worst = max(
            section_curvature(*sp.patches[k], float(s), f0, f1)
            for k, f0, f1 in sp.ranges
            for s in SECTION_S
        )
        over.append((worst / 1000, reference / 1000))
    result["curvature_per_mm"] = over
    return result


def _face_key(face) -> tuple[float, ...]:  # noqa: ANN001
    c = face.CenterOfMass
    return (round(c.x, 6), round(c.y, 6), round(c.z, 6), round(face.Area, 6))


def _station_join(left: dict, right: dict, b_left: mj.Station, b_right: mj.Station) -> dict:
    """As `two_spans.compare_station`, over the cell's pieces only."""
    worst = {"gap_m": 0.0, "first_rel": 0.0, "second_rel": 0.0, "normal_turn_deg": 0.0}
    for k in left:
        for f in map(float, ts.STATION_SAMPLES):
            f_r = inverse_fraction(b_right, k, _form_fraction(b_left, k, f))
            pl, sl, ssl, nl = ts._derivatives(left[k], f, 1.0)
            pr, sr, ssr, nr = ts._derivatives(right[k], f_r, 0.0)
            worst["gap_m"] = max(worst["gap_m"], float(np.linalg.norm(pl - pr)))
            worst["first_rel"] = max(
                worst["first_rel"], float(np.linalg.norm(sl - sr) / np.linalg.norm(sl))
            )
            worst["second_rel"] = max(
                worst["second_rel"], float(np.linalg.norm(ssl - ssr) / np.linalg.norm(sl))
            )
            worst["normal_turn_deg"] = max(worst["normal_turn_deg"], math.degrees(ts._turn(nl, nr)))
    return worst


# --- ruled lofts over the rectangle proportions ----------------------------------------------------


def proportions_study() -> None:
    """The corner-fixed layout's ruled loft from the circle to each rectangle of the arc-angle rule
    study, beside alternative 5's: largest curvature, overshoot against the stations' own, and edge."""
    print("rectangle,layout,max_curvature_per_mm,overshoot_pct,max_edge_deg,slope_min,slope_max")
    for name, width, height, radius, keystone, diameter in cj.PROPORTIONS_M:
        rect = sec.rounded_rectangle(mj._rr(width, height, radius, keystone), name)
        reference = max(1 / radius, 2 / diameter)
        a = cj._station(cj.circle_with_arc_sides(diameter, cj.proportional_side_turns(rect)), 0.0)
        b = cj._station(rect, 0.05)
        share = mj.shares(a.section, b.section)
        for label, rule in LAYOUTS.items():
            try:
                x, y = rule(a, b)
            except mj.NotMonotone as refusal:
                print(f"{name},{label},refused: {refusal}", flush=True)
                continue
            kappa = max(cj.ruled_section_curvature(x, y, s) for s in cj.SPAN_FRACTIONS)
            edge = max(
                mj.ruled_joint_edge_rad(x, y, share, s, mj.Spread.MATCHED)
                for s in cj.SPAN_FRACTIONS
            )
            slopes = [v for pair in x.end_slopes + y.end_slopes for v in pair]
            print(
                f"{name},{label},{kappa / 1000:.5f},{100 * (kappa / reference - 1):.2f},"
                f"{math.degrees(edge):.2e},{min(slopes):.3f},{max(slopes):.3f}",
                flush=True,
            )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proportions", action="store_true", help="the ruled-loft study only")
    args = parser.parse_args(argv)
    if args.proportions:
        proportions_study()
        return
    from geometry_bridge.api import freecad_session

    session = freecad_session()
    try:
        Part, App = session.module("Part"), session.module("FreeCAD")
        for bd in (tail(), nose()):
            for layout in LAYOUTS:
                print(measure(Part, App, bd, layout), flush=True)
    finally:
        session.close()


if __name__ == "__main__":
    main()
