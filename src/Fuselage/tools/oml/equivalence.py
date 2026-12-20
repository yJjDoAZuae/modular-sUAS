"""The equivalence check: the FreeCAD OML solid against OpenVSP's evaluation of a `.vsp3` (oml.md
section 6; IP-OML-14, IP-OML-31).

It reports these measures, the tolerance of each, and a verdict on each that is judged (oml.md
section 6, OQ-DES-OML3; IP-OML-16):

- **at the stations**, two ways: every station's exact section, sampled, projected onto OpenVSP's
  surface; and OpenVSP's own section at that station, found at the parameter those projections land
  on, measured to the FreeCAD solid. This bounds OpenVSP's approximation of each cross-section;
- **between the stations**, two ways: OpenVSP's surface sampled away from its stations, measured to
  the FreeCAD solid; and the FreeCAD patches' interiors, the loft's and the end caps', projected
  onto OpenVSP's surface. This bounds the two lofts' difference;
- **the angle between the two surfaces' normals** at every point where the distance between the
  stations is measured, both ways, and OpenVSP's way searched between the grid points for its peak
  as the distance is (oml.md section 6, OQ-DES-OML62; IP-OML-67);
- **the volume** and **the wetted area**: FreeCAD's exact solid against OpenVSP's `CompGeom`, run at
  `COMPGEOM_POINTS_ROUND` points around whatever the file holds.

For a segment without stations, a pod, an ellipsoid or a Cobra, the whole surface is measured both
ways in place of the measures at and between the stations, and judged against the at-stations
tolerance (oml.md section 6, OQ-DES-OML68; IP-OML-70).

The tolerances are in proportion to the body's size, its largest width or height (oml.md section 6,
OQ-DES-OML24).

Distances are OpenVSP's own projection (`Projection`) one way and OpenCASCADE's exact
point-to-shape distance the other. OpenVSP's model unit is the meter and FreeCAD's the millimeter;
the report's distances are in mm and its angles in radians. The FreeCAD side runs through a
geometry-bridge session given by the caller.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from types import ModuleType

import numpy as np

from oml import cobra, cobra_fit, loft, net, pod, revolved
from oml import definition as od
from oml import placement as pl
from oml import sections as sec

MM_PER_M = 1000.0
#: OpenVSP's surface sampled on this grid in its own parameters u (along, 0 to 1) and w (around).
U_SAMPLES = 41
W_SAMPLES = 64
#: Each station's exact section and each patch sampled at this many points around the circumference, and patches at
#: this many along.
SECTION_SAMPLES = 64
PATCH_SAMPLES = 5
#: The grid over each curved face of a segment without stations that is projected onto OpenVSP's
#: surface, in each of the face's parameters (OQ-DES-OML68).
FACE_SAMPLES = 24
#: A point of OpenVSP's surface is at a pole, where the surface closes to a point and its normal
#: has no direction, when the points around it at that u lie within this fraction of the body's
#: size of one another. A pole's points coincide to rounding, about 1e-16 of the size.
POLE_FRACTION = 1e-9
#: The values of w at which a pole's points around the body are compared.
POLE_WS = (0.0, 0.25, 0.5, 0.75)
#: How far in u from a station OpenVSP's samples count as at it, and at most this share of the u one
#: of the file's own spans covers, which is short where the export has added stations.
STATION_U_BAND = 0.02
STATION_SPAN_SHARE = 0.1
#: The grid's least samples along each of the file's own spans.
SPAN_U_SAMPLES = 4

#: The farthest two neighboring samples around OpenVSP's surface may lie apart, as a fraction of its
#: size across, looked at on this many sections along it; and the least step in w they are brought to.
SAMPLE_GAP = 0.1
SPREAD_U_SAMPLES = 11
LEAST_W_STEP = 1e-4
#: How far in w to each side of a point its surface is looked at for a crease, and the least turn
#: between the two that is one. `CompNorm01` mixes the two faces' normals within about 3e-5 of it.
CREASE_W = 1e-4
CREASE_ANGLE_RAD = 0.01
#: How many places of each part of OpenVSP's surface, its body and its two ends, a point's projection
#: onto it is started from, and how near one another two samples are one place, as a fraction of the
#: surface's size.
PROJECTION_STARTS = 4
PROJECTION_SAME = 1e-9
#: The step in u and w that a surface's directions at a point are taken over.
PROJECTION_DELTA = 1e-7
#: A projection's steps are kept within this fraction of a cell of the samples, which starts at 1, is
#: divided by `PROJECTION_SHRINK` where no step comes nearer, and ends the search at the last.
PROJECTION_SHRINK = 4
PROJECTION_LEAST_REACH = 1e-6
#: A step that comes nearer by less than this fraction of the distance counts as none.
PROJECTION_GAIN = 1e-4
#: The parts of each step tried. Where the surface's two directions are almost parallel the whole step
#: overshoots, and the search would creep on the small gains of the steps along one direction.
PROJECTION_PARTS = (1.0, 0.5, 0.25)
#: The most steps one search takes. Nearly all end within 20; the rest creep along an edge, and the
#: walk below takes over from them.
PROJECTION_ROUNDS = 100
#: A point found farther from the surface than this fraction of the body's length is looked for
#: again by walking, in steps down to the second number in u and w.
PROJECTION_FAR = 1e-4
PROJECTION_LEAST_STEP = 1e-9

#: The search for the largest distance between the grid points (oml.md section 6; IP-OML-33): from
#: each of the `SEARCH_STARTS` largest grid values, a square of (2 `SEARCH_STEPS` + 1)^2 points
#: over one grid cell each way, then `SEARCH_ROUNDS` - 1 more around the best found, each a quarter
#: the size. On today's nose it finds 0.161 mm where the grid reads 0.117 mm.
SEARCH_STARTS = 5
SEARCH_STEPS = 4
SEARCH_ROUNDS = 3

#: The tolerances, decided 2026-12-16 (oml.md section 6, OQ-DES-OML24): the distance at the stations
#: and between them as fractions of the body's size, the angle between the normals, and the volume
#: and wetted area relative to FreeCAD's.
AT_STATIONS_FRACTION = 2e-4
BETWEEN_STATIONS_FRACTION = 1e-3
NORMAL_ANGLE_RAD = math.radians(3.0)
TOTALS_RELATIVE = 5e-3


class Source(Enum):
    """Where the checked `.vsp3` came from, which decides what is judged (oml.md section 6). An
    exported file carries the stations the export adds to bring OpenVSP's loft within the
    between-stations tolerances; an authored one, drawn by a designer, has none and differs from
    the loft between its stations by design."""

    EXPORTED = "exported"
    AUTHORED = "authored"


class Verdict(Enum):
    PASS = "pass"
    FAIL = "fail"
    NOT_JUDGED = "not judged"


#: The two ways each distance and angle is measured.
WAYS = ("freecad_to_openvsp", "openvsp_to_freecad")


#: The points around each section `CompGeom` runs at, whatever the file holds: `CompGeom` measures
#: OpenVSP's facets, and the tail read 2.9 % less volume at 17 than at 401 (oml.md section 6).
COMPGEOM_POINTS_ROUND = 401


def _section_extent_m(section: od.Section) -> float:
    """The larger of the section's width and height as the definition gives them; an airfoil gives
    its chord."""
    if isinstance(section, od.Point):
        return 0.0
    if isinstance(section, od.Circle):
        return section.diameter_m
    if isinstance(section, od.Airfoil):
        return section.chord_m
    return max(section.width_m, section.height_m)


def body_size_m(definition: od.Segment, unit_size: float) -> float:
    """The body's size at unit size `unit_size`, which the unit size multiplies: a loft's largest
    station width or height, and a kind's largest width or height along its body (oml.md section
    6, OQ-DES-OML68)."""
    kind = definition.kind
    if isinstance(kind, od.Pod):
        size = 2.0 * pod.radius_m(kind)
    elif isinstance(kind, od.Ellipsoid):
        size = 2.0 * max(kind.radii_m[1], kind.radii_m[2])
    elif isinstance(kind, od.Cobra):
        size = cobra.formula(kind).size_m()
    elif isinstance(kind, od.Revolved):
        size = 2.0 * revolved.radius_m(kind, definition.name)
    else:
        size = max(_section_extent_m(st.section) for st in definition.stations)
    return unit_size * size


def tolerances(definition: od.Segment, unit_size: float) -> dict:
    """Each measure's tolerance for this body at unit size `unit_size`: distances in mm, the angle
    in radians, the totals as fractions."""
    size_m = body_size_m(definition, unit_size)
    return {
        "size_m": size_m,
        "at_stations_mm": AT_STATIONS_FRACTION * size_m * MM_PER_M,
        "between_stations_mm": BETWEEN_STATIONS_FRACTION * size_m * MM_PER_M,
        "normal_angle_rad": NORMAL_ANGLE_RAD,
        "volume_relative": TOTALS_RELATIVE,
        "wetted_area_relative": TOTALS_RELATIVE,
    }


def _section_points(st: od.Station) -> np.ndarray:
    """A station's exact section, as points in m."""
    if isinstance(st.section, od.Point):
        return np.array([[st.x_m, st.y_m, st.z_m]])
    s = sec.build(st)
    pts = [g.point(t) for g in s.segments for t in np.linspace(0, 1, 6)[:-1]]
    idx = np.linspace(0, len(pts) - 1, SECTION_SAMPLES).astype(int)
    return np.array([[st.x_m, pts[i][0] + st.y_m, pts[i][1] + st.z_m] for i in idx])


#: The steps in u and w to the eight points around one, and those to its four corners.
AROUND = tuple((i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)
DIAGONALS = tuple((i, j) for i, j in AROUND if i and j)
#: Two directions whose plane is narrower than this, as a squared sine, give no plane.
NO_PLANE = 1e-14


def _on_plane(along: np.ndarray, aside: np.ndarray, to: np.ndarray) -> tuple:
    """The multiples of two directions that come nearest to `to`; none of either where the two
    make no plane. Each may be a row of vectors."""

    def dot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return np.sum(a * b, axis=-1)

    aa, bb, ab = dot(along, along), dot(aside, aside), dot(along, aside)
    det = aa * bb - ab * ab
    plane = det > NO_PLANE * aa * bb
    det = np.where(plane, det, 1)
    ta, tb = dot(along, to), dot(aside, to)
    return plane * (bb * ta - ab * tb) / det, plane * (aa * tb - ab * ta) / det


def _on_line(along: np.ndarray, to: np.ndarray) -> np.ndarray:
    """The multiple of a direction that comes nearest to `to`, 0 of one without length."""
    length = np.sum(along * along, axis=-1)
    return np.sum(along * to, axis=-1) / np.where(length > 0.0, length, 1)


def _surface_at(vsp: ModuleType, geom: str, uw: np.ndarray) -> np.ndarray:
    """OpenVSP's surface at rows of u, kept to its ends, and w, which goes around."""
    u, w = np.clip(uw[:, 0], 0.0, 1.0), uw[:, 1] % 1.0
    found = vsp.CompVecPnt01(geom, 0, u.tolist(), w.tolist())
    return np.array([[q.x(), q.y(), q.z()] for q in found])


def searched(
    vsp: ModuleType, geom: str, p: np.ndarray, uw: np.ndarray, cell: tuple[float, float]
) -> tuple[np.ndarray, np.ndarray]:
    """Each point's nearest distance in m and its u and w, searched for from the row of `uw` beside
    it, in steps of at most `cell` in u and in w.

    OpenVSP's own local search, `ProjPnt01Guess` in OpenVSP 3.50.5, is not used: it reads outside
    its memory and ends the process from some starts, on a flat end cap and where a corner has
    narrowed almost to a point (IP-OML-109).

    Each step tries the nearest point of the plane through the surface's directions in u and w,
    and of the line along each, on each side of the point apart: a crease has other directions
    on its two sides, and those of the loft run along u or along w."""
    uw, here = uw.copy(), _surface_at(vsp, geom, uw)
    d = np.linalg.norm(here - p, axis=1)
    reach = np.ones(len(p))
    # A distance this short is none: the search would go on halving it.
    nothing = PROJECTION_SAME * float(np.ptp(here, axis=0).max())
    for _ in range(PROJECTION_ROUNDS):
        live = np.flatnonzero(reach > PROJECTION_LEAST_REACH)
        if not len(live):
            break
        at, to = uw[live], p[live] - here[live]
        sides = []
        for axis in (0, 1):
            for sign in (-1, 1):
                step = np.zeros(2)
                step[axis] = sign * PROJECTION_DELTA
                sides.append(
                    (_surface_at(vsp, geom, at + step) - here[live]) / (sign * PROJECTION_DELTA)
                )
        none = np.zeros_like(sides[0])
        tried = [(a, b) for a in (*sides[:2], none) for b in (*sides[2:], none)][:-1]
        nearest = d[live].copy()
        best_uw, best_at = at.copy(), here[live].copy()
        longest = np.zeros(len(live))
        for along, aside in tried:
            one = along is none or aside is none
            steps = (
                np.stack(_on_plane(along, aside, to), axis=1)
                if not one
                else np.stack([_on_line(along, to), _on_line(aside, to)], axis=1)
            )
            farthest = np.abs(steps / np.array(cell)).max(axis=1)
            longest = np.maximum(longest, farthest)
            steps *= (reach[live] / np.maximum(farthest, reach[live]))[:, None]
            for part in PROJECTION_PARTS:
                to_uw = at + part * steps
                to_uw[:, 0] = np.clip(to_uw[:, 0], 0.0, 1.0)
                points = _surface_at(vsp, geom, to_uw)
                gaps = np.linalg.norm(points - p[live], axis=1)
                better = gaps < nearest
                nearest = np.where(better, gaps, nearest)
                best_uw[better], best_at[better] = to_uw[better], points[better]
        gained = d[live] - nearest > PROJECTION_GAIN * np.maximum(d[live], nothing)
        uw[live], here[live], d[live] = best_uw, best_at, nearest
        reach[live] = np.where(
            gained, reach[live], np.minimum(reach[live], longest) / PROJECTION_SHRINK
        )
    uw[:, 1] %= 1.0
    return d, uw


class Projection:
    """Points projected onto OpenVSP's surface: the nearest of what a search over the surface finds
    from the `PROJECTION_STARTS` places closest to the point, of those sampled on its body and on each
    of its ends. A point just inside the body at the rim of a flat end has its nearest samples on the
    end, from where no search crosses the rim to the nearer body.

    OpenVSP's own global search (`ProjPnt01I`) is not used: it settles in the wrong place on a surface
    with sharp edges, and takes far longer."""

    def __init__(self, vsp: ModuleType, geom: str, spans: int = 1) -> None:
        self._vsp, self._geom = vsp, geom
        # A sample at every boundary between spans, so at every crease around the body.
        along = max(SPAN_U_SAMPLES, math.ceil((U_SAMPLES - 1) / spans))
        us = np.linspace(0.0, 1.0, along * spans + 1)
        ws = np.array([*_spread_ws(vsp, geom), 1.0])
        self._cell = (float(us[1]), float(np.diff(ws).max()))
        uw = np.stack(np.meshgrid(us, ws, indexing="ij"), axis=-1)
        points = _surface_at(vsp, geom, uw.reshape(-1, 2)).reshape(*uw.shape[:2], 3)
        self._size = float(np.ptp(points.reshape(-1, 3), axis=0).max())
        # Where the surface stands still around the body, at a pole or along a corner that is
        # square at a station, the samples inside that stretch lead nowhere: only its ends stay.
        still = np.linalg.norm(np.diff(points, axis=1), axis=2) <= PROJECTION_SAME * self._size
        stays = np.ones(uw.shape[:2], dtype=bool)
        stays[:, 1:-1] = ~(still[:, 1:] & still[:, :-1])
        self._uw, self._points = uw[stays], points[stays]
        # OpenVSP gives the first and the last span of u to the surface's ends.
        ends = self._uw[:, 0] <= us[along], self._uw[:, 0] >= us[-1 - along]
        body = (self._uw[:, 0] >= us[along]) & (self._uw[:, 0] <= us[-1 - along])
        parts = (*ends, body) if spans > 2 else (np.ones(len(self._uw), dtype=bool),)
        self._parts = [np.flatnonzero(part) for part in parts]

    def _starts(self, p: np.ndarray) -> list[list[int]]:
        """The samples at the places nearest a point, on each part of the surface. Samples at one
        place count once: a square corner covers a stretch of w, and would otherwise be the only
        place the search starts."""
        out = []
        for part in self._parts:
            places: list[np.ndarray] = []
            found = []
            for k in part[np.argsort(np.linalg.norm(self._points[part] - p, axis=1))]:
                here = self._points[k]
                if all(math.dist(here, q) > PROJECTION_SAME * self._size for q in places):
                    if len(places) == PROJECTION_STARTS:
                        break
                    places.append(here)
                found.append(int(k))
            out.append(found)
        return out

    def _walked(self, p: np.ndarray, start: tuple[float, float, float]) -> tuple:
        """The nearest point a walk over the surface reaches from `start`, its steps halved where
        none of the points it tries is nearer. It crosses creases that run across u and w.

        It tries the eight points around it; the nearest point of the plane through it and its
        neighbors in u and w, on each of its four sides apart, since a crease has a plane on each
        side; and as far again as it has come since its steps were halved. The eight alone creep
        along a crease that runs across u and w: they stopped 1.5 mm short of the nearest point
        after 400,000 steps (IP-OML-109)."""

        def at(u: float, w: float) -> np.ndarray:
            q = self._vsp.CompPnt01(self._geom, 0, u, w)
            return np.array([q.x(), q.y(), q.z()])

        def moved(i: float, j: float) -> tuple[float, float]:
            return min(max(u + i * du, 0.0), 1.0), (w + j * dw) % 1.0

        (d, u, w), (du, dw) = start, self._cell
        here, (u0, w0), moves = at(u, w), (u, w), 0
        while max(du, dw) > PROJECTION_LEAST_STEP:
            around = {ij: moved(*ij) for ij in AROUND}
            points = {ij: at(*uw) for ij, uw in around.items()}
            tried = [(math.dist(points[ij], p), around[ij], points[ij]) for ij in AROUND]
            for i, j in DIAGONALS:
                a, b = _on_plane(points[i, 0] - here, points[0, j] - here, p - here)
                if abs(a) * du <= self._cell[0] and abs(b) * dw <= self._cell[1]:
                    uw = moved(a * i, b * j)
                    point = at(*uw)
                    tried.append((math.dist(point, p), uw, point))
            if moves > 1:
                turned = (w - w0 + 0.5) % 1.0 - 0.5  # the short way around
                uw = min(max(2 * u - u0, 0.0), 1.0), (w + turned) % 1.0
                point = at(*uw)
                tried.append((math.dist(point, p), uw, point))
            nearest = min(tried, key=lambda x: x[0])
            if nearest[0] < d:
                d, (u, w), here = nearest
                moves += 1
            else:
                du, dw = du / 2, dw / 2
                (u0, w0), moves = (u, w), 0
        return d, u, w

    def __call__(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Each point's distance in m, and the u and w it projects to."""
        points = np.asarray(points, dtype=float)
        # One group of starts for each part of the surface, each point's together.
        groups = [group for p in points for group in self._starts(p)]
        of = np.repeat(np.arange(len(groups)), [len(g) for g in groups])
        rows = [k for g in groups for k in g]
        d, uw = searched(
            self._vsp, self._geom, points[of // len(self._parts)], self._uw[rows], self._cell
        )
        first = np.concatenate([[0], np.cumsum([len(g) for g in groups])])
        out = []
        for i, p in enumerate(points):
            found = []
            for j in range(i * len(self._parts), (i + 1) * len(self._parts)):
                k = first[j] + int(np.argmin(d[first[j] : first[j + 1]]))
                found.append((float(d[k]), float(uw[k, 0]), float(uw[k, 1])))
            if min(found)[0] > PROJECTION_FAR * self._size:
                found += [self._walked(p, start) for start in found]
            out.append(min(found))
        return tuple(np.array(column) for column in zip(*out, strict=True))  # type: ignore


def _ws() -> np.ndarray:
    return np.linspace(0.0, 1.0, W_SAMPLES, endpoint=False)


def _openvsp_points(
    vsp: ModuleType, geom: str, u: float, ws: Sequence[float] | None = None
) -> np.ndarray:
    return np.array(
        [
            [q.x(), q.y(), q.z()]
            for w in (_ws() if ws is None else ws)
            for q in [vsp.CompPnt01(geom, 0, float(u), float(w))]
        ]
    )


def _spread_ws(vsp: ModuleType, geom: str) -> list[float]:
    """The samples around the body, `W_SAMPLES` even in OpenVSP's parameter, halved wherever two
    neighbors lie farther apart on the surface than `SAMPLE_GAP` of its size across: a free-form
    section's parameter can cover a long side in a small part of a turn."""
    us = np.linspace(0.0, 1.0, SPREAD_U_SAMPLES)
    rows = {
        float(w): np.array([_openvsp_points(vsp, geom, float(u), [w])[0] for u in us])
        for w in [*_ws(), 1.0]
    }
    every = np.array(list(rows.values()))
    longest = SAMPLE_GAP * float(np.ptp(every[..., 1:], axis=(0, 1)).max())
    todo = list(zip(rows, list(rows)[1:], strict=False))
    while todo:
        a, b = todo.pop()
        far = float(np.linalg.norm(rows[a] - rows[b], axis=1).max())
        if far <= longest or b - a < LEAST_W_STEP:
            continue
        mid = (a + b) / 2
        rows[mid] = np.array([_openvsp_points(vsp, geom, float(u), [mid])[0] for u in us])
        todo += [(a, mid), (mid, b)]
    return sorted(w for w in rows if w < 1.0)


def _openvsp_normals(vsp: ModuleType, geom: str, uw: list[tuple[float, float]]) -> np.ndarray:
    return np.array(
        [
            [n.x(), n.y(), n.z()]
            for u, w in uw
            for n in [vsp.CompNorm01(geom, 0, float(u), float(w))]
        ]
    )


def _openvsp_normals_off_poles(
    vsp: ModuleType, geom: str, uw: list[tuple[float, float]], size_m: float
) -> np.ndarray:
    """OpenVSP's normals at `uw`, with a zero normal, which has no direction, at a pole of its
    surface: a place along the body where every point around it is one point. Around is OpenVSP's w,
    but u on a body of revolution, whose w runs along its section, so both are looked along.
    A segment without stations closes to a point at its ends, rounded or pointed, as a loft does
    whose end station is a point, and OpenVSP's normal there is a convention of its parameters: at a pointed tip every direction of
    the tip's cone is a normal (oml.md section 6)."""
    normals = _openvsp_normals(vsp, geom, uw)
    poles: dict[tuple[float | None, float | None], bool] = {}

    def is_pole(u: float | None, w: float | None) -> bool:
        if (u, w) not in poles:
            ring = np.array(
                [
                    [q.x(), q.y(), q.z()]
                    for s in POLE_WS
                    for q in [vsp.CompPnt01(geom, 0, s if u is None else u, s if w is None else w)]
                ]
            )
            poles[u, w] = float(np.ptp(ring, axis=0).max()) <= POLE_FRACTION * size_m
        return poles[u, w]

    for i, (u, w) in enumerate(uw):
        if is_pole(u, None) or is_pole(None, w):
            normals[i] = 0.0
    return normals


def _angles_rad(a: np.ndarray, b: list[list[list[float]]]) -> np.ndarray:
    """The angle between each normal of `a` and the nearest of its candidates in `b`, without their
    sign: the two surfaces' normals follow their own parameters, which need not agree on which side
    is out. A point of `b` has several candidates where it lies on a crease of the FreeCAD solid
    (`oml_solid.nearest_normals`). NaN where a normal has no direction, as OpenVSP's has at the
    pole of a flat end cap."""
    out = np.full(len(a), np.nan)
    for i, (n, candidates) in enumerate(zip(a, b, strict=True)):
        na = float(np.linalg.norm(n))
        cos = [
            abs(float(np.dot(n, c))) / (na * float(np.linalg.norm(c)))
            for c in map(np.asarray, candidates)
            if na > 0.0 and np.linalg.norm(c) > 0.0
        ]
        if cos:
            out[i] = math.acos(min(1.0, max(cos)))
    return out


def _angles_to_solid_rad(
    module, solid, normals: np.ndarray, points_mm: list[list[float]], near_mm: float
) -> np.ndarray:
    """The angle from each of OpenVSP's normals, at `points_mm`, to the solid's nearest. Beside a
    crease OpenVSP's own may lie a little to one side, within the tolerance for distance, `near_mm`,
    and the nearest face is then the one past it, so a crease so near offers both its faces'."""
    angles = _angles_rad(normals, module.nearest_normals(solid, points_mm))
    over = [k for k, a in enumerate(angles) if a > NORMAL_ANGLE_RAD]
    if over:
        beside = module.crease_normals(solid, [points_mm[k] for k in over], near_mm)
        for k, candidates in zip(over, beside, strict=True):
            if candidates:
                angles[k] = min(angles[k], _angles_rad(normals[[k]], [candidates])[0])
    return angles


def _stats(d_mm: np.ndarray) -> dict:
    return {
        "max_mm": float(np.max(d_mm)),
        "rms_mm": float(math.sqrt(float(np.mean(d_mm**2)))),
        "points": int(d_mm.size),
    }


def _angle_stats(a: np.ndarray, where: np.ndarray) -> dict:
    """The largest angle and the point it lies at in m, over the points where both normals have a
    direction; the rest are counted as skipped."""
    k = int(np.nanargmax(a))
    measured = int(np.count_nonzero(~np.isnan(a)))
    return {
        "max_rad": float(a[k]),
        "at_m": [float(c) for c in where[k]],
        "points": measured,
        "skipped": int(a.size) - measured,
    }


def search_peak(
    evaluate,
    starts: list[tuple[float, float]],
    values: np.ndarray,
    cell: tuple[float, float],
    allowed,
) -> tuple[float, tuple[float, float], int]:
    """The largest value of `evaluate` found between the grid points, by a local search in
    OpenVSP's parameters u and w from each of the largest grid values.

    `evaluate` takes a list of (u, w) and returns one value per point; `starts` and `values` are
    the grid and its values; `cell` is the grid's spacing in u and w; `allowed(u)` says whether a u
    may be searched, so that the search keeps the grid's distance from the stations. w wraps
    around; u is clamped to [0, 1]. Returns the largest value, where it lies, and how many points
    were evaluated. A local search finds the largest value near the grid's largest ones, which is
    what a grid misses, not provably the global largest.
    """
    order = np.argsort(np.nan_to_num(values, nan=-np.inf))[::-1][:SEARCH_STARTS]
    best = (float(values[order[0]]), starts[order[0]])
    evaluated = 0
    offsets = range(-SEARCH_STEPS, SEARCH_STEPS + 1)
    for k in order:
        local = (float(values[k]), starts[k])
        du, dw = cell
        for _ in range(SEARCH_ROUNDS):
            cu, cw = local[1]
            candidates = [
                (min(1.0, max(0.0, cu + i * du / SEARCH_STEPS)), (cw + j * dw / SEARCH_STEPS) % 1.0)
                for i in offsets
                for j in offsets
            ]
            candidates = [c for c in candidates if allowed(c[0])]
            if not candidates:
                break
            # a point with no value (an angle where a normal has no direction) is never the peak
            got = np.nan_to_num(np.asarray(evaluate(candidates), dtype=float), nan=-np.inf)
            evaluated += len(candidates)
            m = int(np.nanargmax(got))
            if got[m] > local[0]:
                local = (float(got[m]), candidates[m])
            du, dw = du / SEARCH_STEPS, dw / SEARCH_STEPS
        if local[0] > best[0]:
            best = local
    return best[0], best[1], evaluated


#: The unit size the check builds the FreeCAD solid at: the `.vsp3` holds the body at size 1.
CHECK_UNIT_SIZE = 1.0

#: The OpenVSP set `CompGeom` is run on: the first user set, holding the checked fuselage alone.
CHECK_SET_NAME = "SET_FIRST_USER"


def compgeom(vsp: ModuleType, geom: str) -> dict:
    """OpenVSP's own volume and wetted area of fuselage `geom` alone, by `CompGeom`, in mm, at
    `COMPGEOM_POINTS_ROUND` points around. Every other geometry is left out of the set it runs on,
    since a `.vsp3` may hold several bodies, and the fuselage's own points around are restored
    afterward, so the model is left as it was."""
    file_round = vsp.GetParmVal(geom, "Tess_W", "Shape")
    vsp.SetParmVal(geom, "Tess_W", "Shape", float(COMPGEOM_POINTS_ROUND))
    vsp.Update()
    try:
        check_set = getattr(vsp, CHECK_SET_NAME)
        for g in vsp.FindGeoms():
            vsp.SetSetFlag(g, check_set, g == geom)
        vsp.SetAnalysisInputDefaults("CompGeom")
        vsp.SetIntAnalysisInput("CompGeom", "Set", [check_set])
        # By default CompGeom writes a .csv and a .txt beside the model, or into the working
        # directory for an unsaved one: inside the repository. The results are read from the API.
        vsp.SetIntAnalysisInput("CompGeom", "WriteCSVFlag", [0])
        vsp.SetIntAnalysisInput("CompGeom", "WriteTXTFlag", [0])
        rid = vsp.ExecAnalysis("CompGeom")
        tess = {
            name: float(vsp.GetParmVal(vsp.FindParm(geom, name, "Shape")))
            for name in ("Tess_U", "Tess_W")
        }
        return {
            "volume_mm3": float(vsp.GetDoubleResults(rid, "Theo_Vol")[0]) * MM_PER_M**3,
            "area_mm2": float(vsp.GetDoubleResults(rid, "Wet_Area")[0]) * MM_PER_M**2,
            "tessellation": tess,
        }
    finally:
        vsp.SetParmVal(geom, "Tess_W", "Shape", file_round)
        vsp.Update()


def _placed(points: np.ndarray, placement: tuple[pl.Matrix, pl.Vector]) -> np.ndarray:
    """Points in a segment's frame, in m, moved into the model's by `placement`."""
    r, t = placement
    return points @ r.T + t


def judge(report: dict, source: Source) -> dict:
    """Each judged measure's verdict against its tolerance, and the report's: it passes only if
    every judged measure does (oml.md section 6). The distance and the angle between the stations
    are judged for an exported file only. A segment without stations has its whole surface judged
    against the at-stations tolerance whatever the source, since it differs from OpenVSP's only by
    OpenVSP's approximation (OQ-DES-OML68). A measure equal to its tolerance passes."""
    tol = report["tolerances"]

    def within(value: float, limit: float) -> Verdict:
        return Verdict.PASS if value <= limit else Verdict.FAIL

    between = source is Source.EXPORTED
    verdicts = {}
    for way in WAYS:
        if "surface" in report:
            # A segment without stations: its whole surface against the at-stations tolerance
            # (OQ-DES-OML68).
            verdicts[f"surface.{way}"] = within(
                report["surface"][way]["max_mm"], tol["at_stations_mm"]
            )
        else:
            verdicts[f"at_stations.{way}"] = within(
                report["at_stations"][way]["max_mm"], tol["at_stations_mm"]
            )
            verdicts[f"between_stations.{way}"] = (
                within(report["between_stations"][way]["max_mm"], tol["between_stations_mm"])
                if between
                else Verdict.NOT_JUDGED
            )
        verdicts[f"normal_angle.{way}"] = (
            within(report["normal_angle"][way]["max_rad"], tol["normal_angle_rad"])
            if between
            else Verdict.NOT_JUDGED
        )
    for total in ("volume", "wetted_area"):
        verdicts[total] = within(abs(report[total]["relative"]), tol[f"{total}_relative"])
    judged = [v for v in verdicts.values() if v is not Verdict.NOT_JUDGED]
    overall = Verdict.PASS if all(v is Verdict.PASS for v in judged) else Verdict.FAIL
    return {
        "source": source.value,
        "verdicts": {k: v.value for k, v in verdicts.items()},
        "verdict": overall.value,
    }


@dataclass(frozen=True, slots=True)
class Exact:
    """The FreeCAD side of a check: the definition's solid, and the points and normals of its own
    surface that are measured to OpenVSP's, all placed in the model."""

    definition: od.Segment
    module: object
    solid: object
    points: np.ndarray
    normals: np.ndarray


def exact(
    definition: od.Segment, fc, placement: tuple[pl.Matrix, pl.Vector] = pl.IDENTITY
) -> Exact:
    """The definition's solid at unit size `CHECK_UNIT_SIZE`, and every patch of its symmetry cell,
    the loft's and the end caps', sampled on a grid of interior points."""
    module = fc.module("oml_solid")
    solid = module.build(net.control_net(definition, CHECK_UNIT_SIZE, placement))
    grid = np.linspace(0.0, 1.0, PATCH_SAMPLES + 2)[1:-1]
    samples = [(p, s, f) for p in net.cell_patches(definition) for s in grid for f in grid]
    points = _placed(np.array([loft.patch_point(p, s, f) for p, s, f in samples]), placement)
    normals = np.array([loft.patch_normal(p, s, f) for p, s, f in samples]) @ placement[0].T
    return Exact(definition, module, solid, points, normals)


@dataclass(frozen=True, slots=True)
class Region:
    """A stretch of OpenVSP's parameter u between two of the definition's stations, or between an end
    of the body and the station next to it: a span, by its index, or an end cap, which is no span."""

    span: int | None
    u0: float
    u1: float


def regions(stations: int, station_us: Sequence[tuple[int, float]]) -> list[Region]:
    """The spans and end caps between the stations that have a section, `station_us` their indices
    and their u. A station that is a point lies at an end of u."""
    out = []
    before, u0 = -1, 0.0
    for k, u in station_us:
        out.append(Region(k - 1 if k > 0 else None, u0, u))
        before, u0 = k, u
    out.append(Region(before if before < stations - 1 else None, u0, 1.0))
    return out


@dataclass
class Measured:
    """One measure over the surface: its value at every sampled point, the points (m), the region
    each lies in, and the largest value a search between the samples found in each region."""

    values: np.ndarray
    at: np.ndarray
    region: np.ndarray
    peaks: dict[int, tuple[float, np.ndarray]] = field(default_factory=dict)
    searched: int | None = None

    def largest(self, region: int | None = None) -> tuple[float, np.ndarray]:
        """The largest value found, in one region or in all of them, and the point it lies at; -inf
        where nothing was measured."""
        best = (-math.inf, np.full(3, np.nan))
        own = np.ones(len(self.values), bool) if region is None else self.region == region
        kept = np.where(own, np.nan_to_num(self.values, nan=-np.inf), -np.inf)
        if len(kept) and np.isfinite(kept.max()):
            k = int(np.argmax(kept))
            best = float(kept[k]), self.at[k]
        for r, peak in self.peaks.items():
            if region in (None, r) and peak[0] > best[0]:
                best = peak
        return best

    def _searched(self, name: str, grid: float) -> dict:
        return {} if self.searched is None else {name: grid, "searched_points": self.searched}

    def stats(self) -> dict:
        value, at = self.largest()
        out = _stats(self.values)
        return {
            **out,
            "max_mm": value,
            "at_m": [float(c) for c in at],
            **self._searched("grid_max_mm", out["max_mm"]),
        }

    def angle_stats(self) -> dict:
        value, at = self.largest()
        out = _angle_stats(self.values, self.at)
        return {
            **out,
            "max_rad": value,
            "at_m": [float(c) for c in at],
            **self._searched("grid_max_rad", out["max_rad"]),
        }


@dataclass(frozen=True, slots=True)
class Between:
    """What was measured between the stations: OpenVSP's surface to the solid and the solid's
    surface to OpenVSP's, each a distance (mm) and an angle between the normals (rad). The second
    pair is missing where the first already passed the limits given and the rest was not needed."""

    regions: tuple[Region, ...]
    theirs_mm: Measured
    theirs_rad: Measured
    ours_mm: Measured
    ours_rad: Measured

    def largest(self, region: int) -> tuple[float, float]:
        """A region's largest distance (mm) and angle (rad), either way."""
        return (
            max(m.largest(region)[0] for m in (self.theirs_mm, self.ours_mm)),
            max(m.largest(region)[0] for m in (self.theirs_rad, self.ours_rad)),
        )


def _own_spans(vsp: ModuleType, geom: str) -> int:
    """How many spans the file's own stations make."""
    return int(vsp.GetNumXSec(vsp.GetXSecSurf(geom, 0))) - 1


def between(
    vsp: ModuleType,
    geom: str,
    body: Exact,
    station_us: Sequence[tuple[int, float]],
    limits: tuple[float, float] | None = None,
    projection: Projection | None = None,
) -> Between:
    """The distance and the angle between the two surfaces, between the definition's stations.

    OpenVSP's surface is sampled on a grid, leaving out what lies at a station, and in each region
    the largest values are searched for between the samples (IP-OML-33, IP-OML-67); then the
    solid's samples are projected onto OpenVSP's surface. Given `limits`, a distance in mm and an
    angle in rad, the measuring stops after the samples or the search that already exceed one,
    since the body then fails whatever the rest shows."""
    module, solid = body.module, body.solid
    found = regions(len(body.definition.stations), station_us)
    own_spans = _own_spans(vsp, geom)
    band = min(STATION_U_BAND, STATION_SPAN_SHARE / (own_spans + 2))
    count = max(U_SAMPLES, SPAN_U_SAMPLES * (own_spans + 2) + 1)

    def region_of(u: float) -> int:
        return next((k for k, r in enumerate(found) if u <= r.u1), len(found) - 1)

    def allowed(u: float) -> bool:
        return all(abs(u - s) > band for _, s in station_us)

    def points_at(uw: Sequence[tuple[float, float]]) -> np.ndarray:
        pts = [vsp.CompPnt01(geom, 0, float(u), float(w)) for u, w in uw]
        return np.array([[q.x(), q.y(), q.z()] for q in pts])

    def distances_mm(uw: Sequence[tuple[float, float]]) -> np.ndarray:
        return np.array(module.distances_to_solid_mm(solid, (MM_PER_M * points_at(uw)).tolist()))

    near_mm = tolerances(body.definition, CHECK_UNIT_SIZE)["between_stations_mm"]
    size_m = body_size_m(body.definition, CHECK_UNIT_SIZE)

    def angles_rad(uw: Sequence[tuple[float, float]]) -> np.ndarray:
        """At OpenVSP's own crease `CompNorm01` gives a mixture of the two faces' normals, half a
        crease from either, so there the angle is the larger of those just to each side."""
        angles = angles_at(uw)
        over = [k for k, a in enumerate(angles) if a > CREASE_ANGLE_RAD]
        sides = [
            (uw[k][0], (uw[k][1] + step) % 1.0) for k in over for step in (-CREASE_W, CREASE_W)
        ]
        if sides:
            turned = _openvsp_normals(vsp, geom, sides)
            beside = angles_at(sides)
            for j, k in enumerate(over):
                across = _angles_rad(turned[[2 * j]], [[turned[2 * j + 1].tolist()]])[0]
                if across > CREASE_ANGLE_RAD:
                    angles[k] = beside[2 * j : 2 * j + 2].max()
        return angles

    def angles_at(uw: Sequence[tuple[float, float]]) -> np.ndarray:
        mm = (MM_PER_M * points_at(uw)).tolist()
        normals = _openvsp_normals_off_poles(vsp, geom, list(uw), size_m)
        return _angles_to_solid_rad(module, solid, normals, mm, near_mm)

    ws = _spread_ws(vsp, geom)
    uw = [(float(u), w) for u in np.linspace(0.0, 1.0, count) if allowed(u) for w in ws]
    theirs = points_at(uw)
    where = np.array([region_of(u) for u, _ in uw])
    theirs_mm = Measured(distances_mm(uw), theirs, where)
    theirs_rad = Measured(angles_rad(uw), theirs, where)
    nothing = np.zeros(0)
    ours_mm, ours_rad = (Measured(nothing, np.zeros((0, 3)), nothing) for _ in range(2))
    out = Between(tuple(found), theirs_mm, theirs_rad, ours_mm, ours_rad)

    def failed() -> bool:
        return limits is not None and any(
            value > limit
            for m, limit in zip((theirs_mm, theirs_rad), limits, strict=True)
            for value, _ in [m.largest()]
        )

    if failed():
        return out
    cell = (1.0 / (count - 1), 1.0 / W_SAMPLES)
    for measured, evaluate in ((theirs_mm, distances_mm), (theirs_rad, angles_rad)):
        measured.searched = 0
        for k, region in enumerate(found):
            own = np.flatnonzero(where == k)
            if not len(own) or not np.any(np.isfinite(measured.values[own])):
                continue
            value, at, searched = search_peak(
                evaluate,
                [uw[j] for j in own],
                measured.values[own],
                cell,
                lambda u, r=region: r.u0 <= u <= r.u1 and allowed(u),
            )
            measured.peaks[k] = value, points_at([at])[0]
            measured.searched += searched
        if failed():
            return out
    distance, us, ws = (projection or Projection(vsp, geom, own_spans + 2))(body.points)
    normals = _openvsp_normals_off_poles(vsp, geom, list(zip(us, ws, strict=True)), size_m)
    in_region = np.array([region_of(u) for u in us])
    angles = _angles_rad(body.normals, [[list(c)] for c in normals])
    return Between(
        tuple(found),
        theirs_mm,
        theirs_rad,
        Measured(MM_PER_M * distance, body.points, in_region),
        Measured(angles, body.points, in_region),
    )


def check(
    vsp: ModuleType,
    geom: str,
    definition: od.Segment,
    fc,
    source: Source,
    placement: tuple[pl.Matrix, pl.Vector] = pl.IDENTITY,
) -> dict:
    """The measures for fuselage `geom` in the open OpenVSP model against the FreeCAD solid of
    `definition` at unit size `CHECK_UNIT_SIZE`, built through the bridge session `fc`, with each
    measure's tolerance and the verdicts `source` calls for (`judge`).

    `placement` is the segment's in the model (`placement.placement`): its stations are in its own
    frame and OpenVSP's surface is in the model's, so the solid and every point taken from the
    definition are placed before they are measured, and every position reported is the model's
    (oml.md section 2.1)."""
    if definition.kind is not None:
        return _check_kind(vsp, geom, definition, fc, source, placement)
    body = exact(definition, fc, placement)
    solid_module, solid = body.module, body.solid

    projection = Projection(vsp, geom, _own_spans(vsp, geom) + 2)

    # At the stations.
    exact_to_vsp, vsp_to_exact = [], []
    station_us: list[tuple[int, float]] = []
    places = loft.station_places(definition)
    for k, st in enumerate(definition.stations):
        if isinstance(st.section, od.Point):
            continue
        at = pl.compose(placement, places[k])
        pts = _placed(_section_points(st), at)
        d, us, _ = projection(pts)
        exact_to_vsp.append(d)
        u = float(np.median(us))
        station_us.append((k, u))
        theirs = _openvsp_points(vsp, geom, u)
        vsp_to_exact.append(
            np.array(solid_module.distances_to_solid_mm(solid, (MM_PER_M * theirs).tolist()))
        )
    at = {
        "freecad_to_openvsp": _stats(MM_PER_M * np.concatenate(exact_to_vsp)),
        "openvsp_to_freecad": _stats(np.concatenate(vsp_to_exact)),
    }

    found = between(vsp, geom, body, station_us, projection=projection)
    between_stations = {
        "freecad_to_openvsp": found.ours_mm.stats(),
        "openvsp_to_freecad": found.theirs_mm.stats(),
    }
    normal_angle = {
        "freecad_to_openvsp": found.ours_rad.angle_stats(),
        "openvsp_to_freecad": found.theirs_rad.angle_stats(),
    }

    theirs_totals = compgeom(vsp, geom)
    report = {
        "body": definition.name,
        "tolerances": tolerances(definition, CHECK_UNIT_SIZE),
        "at_stations": at,
        "between_stations": between_stations,
        "normal_angle": normal_angle,
        **_totals(solid_module.summary(solid), theirs_totals),
    }
    if any(isinstance(st.section, od.SuperEllipse | od.Airfoil) for st in definition.stations):
        report["approximated"] = [
            {"station": st.name, **found}
            for st in definition.stations
            for found in sec.approximations(st.section)
        ]
    report.update(judge(report, source))
    return report


def _totals(summary: dict, theirs: dict) -> dict:
    """The volume and wetted area, FreeCAD's against OpenVSP's `CompGeom`, and the tessellation
    `CompGeom` ran at."""
    return {
        "volume": {
            "freecad_mm3": summary["volume_mm3"],
            "openvsp_mm3": theirs["volume_mm3"],
            "relative": theirs["volume_mm3"] / summary["volume_mm3"] - 1.0,
        },
        "wetted_area": {
            "freecad_mm2": summary["area_mm2"],
            "openvsp_mm2": theirs["area_mm2"],
            "relative": theirs["area_mm2"] / summary["area_mm2"] - 1.0,
        },
        "openvsp_tessellation": theirs["tessellation"],
    }


def _check_kind(
    vsp: ModuleType,
    geom: str,
    definition: od.Segment,
    fc,
    source: Source,
    placement: tuple[pl.Matrix, pl.Vector],
) -> dict:
    """The check of a segment without stations (oml.md section 6, OQ-DES-OML68): its whole surface
    measured both ways, OpenVSP's on a grid of its parameters and the solid's on a grid over each
    of its curved faces, with the largest distance and angle searched for between OpenVSP's grid
    points; every distance judged against the at-stations tolerance."""
    solid_module = fc.module("oml_solid")
    solid = solid_module.build(net.control_net(definition, CHECK_UNIT_SIZE, placement))
    summary = solid_module.summary(solid)
    size_m = body_size_m(definition, CHECK_UNIT_SIZE)

    uw = [(float(u), float(w)) for u in np.linspace(0.0, 1.0, U_SAMPLES) for w in _ws()]
    theirs = np.concatenate(
        [_openvsp_points(vsp, geom, u) for u in np.linspace(0.0, 1.0, U_SAMPLES)]
    )
    theirs_mm = (MM_PER_M * theirs).tolist()
    vsp_d = np.array(solid_module.distances_to_solid_mm(solid, theirs_mm))
    near_mm = tolerances(definition, CHECK_UNIT_SIZE)["at_stations_mm"]
    vsp_angles = _angles_to_solid_rad(
        solid_module,
        solid,
        _openvsp_normals_off_poles(vsp, geom, uw, size_m),
        theirs_mm,
        near_mm,
    )

    def everywhere(_u: float) -> bool:
        return True

    def distances_mm(points_uw):
        pts = [vsp.CompPnt01(geom, 0, float(u), float(w)) for u, w in points_uw]
        return solid_module.distances_to_solid_mm(
            solid, [[MM_PER_M * q.x(), MM_PER_M * q.y(), MM_PER_M * q.z()] for q in pts]
        )

    def angles_rad(points_uw):
        pts = [vsp.CompPnt01(geom, 0, float(u), float(w)) for u, w in points_uw]
        mm = [[MM_PER_M * q.x(), MM_PER_M * q.y(), MM_PER_M * q.z()] for q in pts]
        return _angles_to_solid_rad(
            solid_module,
            solid,
            _openvsp_normals_off_poles(vsp, geom, points_uw, size_m),
            mm,
            near_mm,
        )

    cell = (1.0 / (U_SAMPLES - 1), 1.0 / W_SAMPLES)
    peak_mm, (pu, pw), searched = search_peak(distances_mm, uw, vsp_d, cell, everywhere)
    k = int(np.argmax(vsp_d))
    at = theirs[k]
    if peak_mm > vsp_d[k]:
        q = vsp.CompPnt01(geom, 0, pu, pw)
        at = np.array([q.x(), q.y(), q.z()])
    openvsp_to_freecad = _stats(vsp_d)
    openvsp_to_freecad.update(
        {
            "grid_max_mm": openvsp_to_freecad["max_mm"],
            "max_mm": max(peak_mm, openvsp_to_freecad["max_mm"]),
            "at_m": [float(c) for c in at],
            "searched_points": searched,
        }
    )

    samples = solid_module.surface_samples(solid, FACE_SAMPLES)
    ours = np.array(samples["points"]) / MM_PER_M
    ours_d, ours_u, ours_w = Projection(vsp, geom)(ours)
    freecad_to_openvsp = _stats(MM_PER_M * ours_d)
    freecad_to_openvsp["at_m"] = [float(c) for c in ours[int(np.argmax(ours_d))]]
    # A sample on a crease of the solid has the normal of each face there, and OpenVSP's surface
    # beside it has one side's, so the angle is to the nearer, as the other way.
    ours_angles = _angles_to_solid_rad(
        solid_module,
        solid,
        _openvsp_normals_off_poles(vsp, geom, list(zip(ours_u, ours_w, strict=True)), size_m),
        samples["points"],
        near_mm,
    )

    angle_rad, (au, aw), angle_searched = search_peak(angles_rad, uw, vsp_angles, cell, everywhere)
    openvsp_angle = _angle_stats(vsp_angles, theirs)
    openvsp_angle["grid_max_rad"] = openvsp_angle["max_rad"]
    openvsp_angle["searched_points"] = angle_searched
    if angle_rad > openvsp_angle["max_rad"]:
        a = vsp.CompPnt01(geom, 0, au, aw)
        openvsp_angle.update({"max_rad": angle_rad, "at_m": [a.x(), a.y(), a.z()]})

    theirs_totals = compgeom(vsp, geom)
    report = {
        "body": definition.name,
        "kind": type(definition.kind).__name__.lower(),
        "tolerances": tolerances(definition, CHECK_UNIT_SIZE),
        "surface": {
            "freecad_to_openvsp": freecad_to_openvsp,
            "openvsp_to_freecad": openvsp_to_freecad,
        },
        "normal_angle": {
            "freecad_to_openvsp": _angle_stats(ours_angles, ours),
            "openvsp_to_freecad": openvsp_angle,
        },
        **_totals(summary, theirs_totals),
    }
    if isinstance(definition.kind, od.Revolved):
        report["approximated"] = revolved.approximations(definition.kind)
    elif isinstance(definition.kind, od.Cobra):
        scaled = net.scaled(definition, CHECK_UNIT_SIZE)
        assert isinstance(scaled.kind, od.Cobra)  # scaling keeps a segment's kind
        report["approximated"] = cobra_fit.approximations(scaled.kind)
    report.update(judge(report, source))
    return report


def write(report: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
