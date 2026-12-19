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

Distances are OpenVSP's exact projection (`ProjPnt01I`) one way and OpenCASCADE's exact
point-to-shape distance the other. OpenVSP's model unit is the meter and FreeCAD's the millimeter;
the report's distances are in mm and its angles in radians. The FreeCAD side runs through a
geometry-bridge session given by the caller.
"""

from __future__ import annotations

import json
import math
from enum import Enum
from pathlib import Path
from types import ModuleType

import numpy as np

from oml import cobra, loft, net, pod, revolved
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
#: How far in u from a station OpenVSP's samples count as at it.
STATION_U_BAND = 0.02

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
    """The larger of the section's width and height as the definition gives them."""
    if isinstance(section, od.Point):
        return 0.0
    if isinstance(section, od.Circle):
        return section.diameter_m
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


def _to_openvsp(
    vsp: ModuleType, geom: str, points: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each point's distance to OpenVSP's surface in m, and the u and w it projects to."""
    out, us, ws = [], [], []
    for p in points:
        r = vsp.ProjPnt01I(geom, vsp.vec3d(*map(float, p)))
        out.append(float(r[0]))
        us.append(float(r[2]))
        ws.append(float(r[3]))
    return np.array(out), np.array(us), np.array(ws)


def _ws() -> np.ndarray:
    return np.linspace(0.0, 1.0, W_SAMPLES, endpoint=False)


def _openvsp_points(vsp: ModuleType, geom: str, u: float) -> np.ndarray:
    return np.array(
        [[q.x(), q.y(), q.z()] for w in _ws() for q in [vsp.CompPnt01(geom, 0, float(u), float(w))]]
    )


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
    A segment without stations closes to a point at its ends, rounded or pointed, and
    OpenVSP's normal there is a convention of its parameters: at a pointed tip every direction of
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
    solid_module = fc.module("oml_solid")
    solid = solid_module.build(net.control_net(definition, CHECK_UNIT_SIZE, placement))
    summary = solid_module.summary(solid)

    # At the stations.
    exact_to_vsp, vsp_to_exact, station_us = [], [], []
    for st in definition.stations:
        if isinstance(st.section, od.Point):
            continue
        pts = _placed(_section_points(st), placement)
        d, us, _ = _to_openvsp(vsp, geom, pts)
        exact_to_vsp.append(d)
        u = float(np.median(us))
        station_us.append(u)
        theirs = _openvsp_points(vsp, geom, u)
        vsp_to_exact.append(
            np.array(solid_module.distances_to_solid_mm(solid, (MM_PER_M * theirs).tolist()))
        )
    at = {
        "freecad_to_openvsp": _stats(MM_PER_M * np.concatenate(exact_to_vsp)),
        "openvsp_to_freecad": _stats(np.concatenate(vsp_to_exact)),
    }

    # Between the stations: OpenVSP's grid to the solid, with the normals there.
    us = [
        u
        for u in np.linspace(0.0, 1.0, U_SAMPLES)
        if all(abs(u - s) > STATION_U_BAND for s in station_us)
    ]
    uw = [(float(u), float(w)) for u in us for w in _ws()]
    theirs = np.concatenate([_openvsp_points(vsp, geom, float(u)) for u in us])
    theirs_mm = (MM_PER_M * theirs).tolist()
    vsp_between = np.array(solid_module.distances_to_solid_mm(solid, theirs_mm))
    vsp_angles = _angles_rad(
        _openvsp_normals(vsp, geom, uw), solid_module.nearest_normals(solid, theirs_mm)
    )

    # Between the stations: the patches' interiors to OpenVSP, with the normals there.
    grid = np.linspace(0.0, 1.0, PATCH_SAMPLES + 2)[1:-1]
    samples = [(p, s, f) for p in net.cell_patches(definition) for s in grid for f in grid]
    ours = _placed(np.array([loft.patch_point(p, s, f) for p, s, f in samples]), placement)
    ours_normals = np.array([loft.patch_normal(p, s, f) for p, s, f in samples]) @ placement[0].T
    ours_between, ours_u, ours_w = _to_openvsp(vsp, geom, ours)
    theirs_at_ours = _openvsp_normals(vsp, geom, list(zip(ours_u, ours_w, strict=True)))
    ours_angles = _angles_rad(ours_normals, [[list(c)] for c in theirs_at_ours])

    # The largest distance between the grid points (IP-OML-33).
    def allowed(u: float) -> bool:
        return all(abs(u - s) > STATION_U_BAND for s in station_us)

    def distances_mm(points_uw: list[tuple[float, float]]) -> list[float]:
        pts = [vsp.CompPnt01(geom, 0, float(u), float(w)) for u, w in points_uw]
        mm = [[MM_PER_M * q.x(), MM_PER_M * q.y(), MM_PER_M * q.z()] for q in pts]
        return solid_module.distances_to_solid_mm(solid, mm)

    cell = (1.0 / (U_SAMPLES - 1), 1.0 / W_SAMPLES)
    peak_mm, (peak_u, peak_w), searched = search_peak(distances_mm, uw, vsp_between, cell, allowed)
    q = vsp.CompPnt01(geom, 0, peak_u, peak_w)
    openvsp_to_freecad = _stats(vsp_between)
    openvsp_to_freecad.update(
        {
            "grid_max_mm": openvsp_to_freecad["max_mm"],
            "max_mm": max(peak_mm, openvsp_to_freecad["max_mm"]),
            "at_m": [q.x(), q.y(), q.z()],
            "searched_points": searched,
        }
    )
    between = {
        "freecad_to_openvsp": _stats(MM_PER_M * ours_between),
        "openvsp_to_freecad": openvsp_to_freecad,
    }

    # The largest angle between the normals between the grid points, by the same search
    # (OQ-DES-OML62; IP-OML-67).
    def angles_rad(points_uw: list[tuple[float, float]]) -> np.ndarray:
        pts = [vsp.CompPnt01(geom, 0, float(u), float(w)) for u, w in points_uw]
        mm = [[MM_PER_M * q.x(), MM_PER_M * q.y(), MM_PER_M * q.z()] for q in pts]
        return _angles_rad(
            _openvsp_normals(vsp, geom, points_uw), solid_module.nearest_normals(solid, mm)
        )

    angle_rad, (angle_u, angle_w), angle_searched = search_peak(
        angles_rad, uw, vsp_angles, cell, allowed
    )
    openvsp_angle = _angle_stats(vsp_angles, theirs)
    openvsp_angle["grid_max_rad"] = openvsp_angle["max_rad"]
    openvsp_angle["searched_points"] = angle_searched
    if angle_rad > openvsp_angle["max_rad"]:
        a = vsp.CompPnt01(geom, 0, angle_u, angle_w)
        openvsp_angle.update({"max_rad": angle_rad, "at_m": [a.x(), a.y(), a.z()]})
    normal_angle = {
        "freecad_to_openvsp": _angle_stats(ours_angles, ours),
        "openvsp_to_freecad": openvsp_angle,
    }

    theirs_totals = compgeom(vsp, geom)
    report = {
        "body": definition.name,
        "tolerances": tolerances(definition, CHECK_UNIT_SIZE),
        "at_stations": at,
        "between_stations": between,
        "normal_angle": normal_angle,
        **_totals(summary, theirs_totals),
    }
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
    vsp_angles = _angles_rad(
        _openvsp_normals_off_poles(vsp, geom, uw, size_m),
        solid_module.nearest_normals(solid, theirs_mm),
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
        return _angles_rad(
            _openvsp_normals_off_poles(vsp, geom, points_uw, size_m),
            solid_module.nearest_normals(solid, mm),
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
    ours_d, ours_u, ours_w = _to_openvsp(vsp, geom, ours)
    freecad_to_openvsp = _stats(MM_PER_M * ours_d)
    freecad_to_openvsp["at_m"] = [float(c) for c in ours[int(np.argmax(ours_d))]]
    # A sample on a crease of the solid has the normal of each face there, and OpenVSP's surface
    # beside it has one side's, so the angle is to the nearer, as the other way.
    ours_angles = _angles_rad(
        _openvsp_normals_off_poles(vsp, geom, list(zip(ours_u, ours_w, strict=True)), size_m),
        solid_module.nearest_normals(solid, samples["points"]),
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
    report.update(judge(report, source))
    return report


def write(report: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
