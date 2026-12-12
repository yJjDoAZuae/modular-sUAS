"""The equivalence check: the FreeCAD OML solid against OpenVSP's evaluation of a `.vsp3` (oml.md
section 6; IP-OML-14).

It reports four measures, each with its own tolerance once IP-OML-16 sets them; until then the
report carries no verdict (oml.md section 6, OQ-DES-OML3):

- **at the stations**, two ways: every station's exact section, sampled, projected onto OpenVSP's
  surface; and OpenVSP's own section at that station, found at the parameter those projections land
  on, measured to the FreeCAD solid. This bounds OpenVSP's approximation of each cross-section;
- **between the stations**, two ways: OpenVSP's surface sampled away from its stations, measured to
  the FreeCAD solid; and the FreeCAD patches' interiors, the loft's and the end caps', projected
  onto OpenVSP's surface. This bounds the two lofts' difference;
- **the volume** and **the wetted area**: FreeCAD's exact solid against OpenVSP's `CompGeom`, on its
  tessellation, which the report records.

Distances are OpenVSP's exact projection (`ProjPnt01I`) one way and OpenCASCADE's exact
point-to-shape distance the other. OpenVSP's model unit is the meter and FreeCAD's the millimeter;
the report is in mm. The FreeCAD side runs through a geometry-bridge session given by the caller.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import ModuleType

import numpy as np

from oml import definition as od
from oml import loft, net
from oml import sections as sec

MM_PER_M = 1000.0
#: OpenVSP's surface sampled on this grid in its own parameters u (along, 0 to 1) and w (around).
U_SAMPLES = 41
W_SAMPLES = 64
#: Each station's exact section and each patch sampled at this many points around the circumference, and patches at
#: this many along.
SECTION_SAMPLES = 64
PATCH_SAMPLES = 5
#: How far in u from a station OpenVSP's samples count as at it.
STATION_U_BAND = 0.02


def _section_points(st: od.Station) -> np.ndarray:
    """A station's exact section, as points in m."""
    if isinstance(st.section, od.Point):
        return np.array([[st.x_m, st.y_m, st.z_m]])
    s = sec.build(st)
    pts = [g.point(t) for g in s.segments for t in np.linspace(0, 1, 6)[:-1]]
    idx = np.linspace(0, len(pts) - 1, SECTION_SAMPLES).astype(int)
    return np.array([[st.x_m, pts[i][0] + st.y_m, pts[i][1] + st.z_m] for i in idx])


def _to_openvsp(vsp: ModuleType, geom: str, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each point's distance to OpenVSP's surface in m, and the u it projects to."""
    out, us = [], []
    for p in points:
        r = vsp.ProjPnt01I(geom, vsp.vec3d(*map(float, p)))
        out.append(float(r[0]))
        us.append(float(r[2]))
    return np.array(out), np.array(us)


def _openvsp_points(vsp: ModuleType, geom: str, u: float) -> np.ndarray:
    return np.array(
        [
            [q.x(), q.y(), q.z()]
            for w in np.linspace(0.0, 1.0, W_SAMPLES, endpoint=False)
            for q in [vsp.CompPnt01(geom, 0, float(u), float(w))]
        ]
    )


def _stats(d_mm: np.ndarray) -> dict:
    return {
        "max_mm": float(np.max(d_mm)),
        "rms_mm": float(math.sqrt(float(np.mean(d_mm**2)))),
        "points": int(d_mm.size),
    }


#: The OpenVSP set `CompGeom` is run on: the first user set, holding the checked fuselage alone.
CHECK_SET_NAME = "SET_FIRST_USER"


def compgeom(vsp: ModuleType, geom: str) -> dict:
    """OpenVSP's own volume and wetted area of fuselage `geom` alone, by `CompGeom`, in mm. Every
    other geometry is left out of the set it runs on, since a `.vsp3` may hold several bodies."""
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
    return {
        "volume_mm3": float(vsp.GetDoubleResults(rid, "Theo_Vol")[0]) * MM_PER_M**3,
        "area_mm2": float(vsp.GetDoubleResults(rid, "Wet_Area")[0]) * MM_PER_M**2,
    }


def check(vsp: ModuleType, geom: str, definition: od.Definition, fc) -> dict:
    """The four measures for fuselage `geom` in the open OpenVSP model against the FreeCAD solid
    of `definition`, built through the bridge session `fc`."""
    solid_module = fc.module("oml_solid")
    solid = solid_module.build(net.control_net(definition, 1.0))
    summary = solid_module.summary(solid)

    # At the stations.
    exact_to_vsp, vsp_to_exact, station_us = [], [], []
    for st in definition.stations:
        if isinstance(st.section, od.Point):
            continue
        pts = _section_points(st)
        d, us = _to_openvsp(vsp, geom, pts)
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

    # Between the stations.
    us = [
        u
        for u in np.linspace(0.0, 1.0, U_SAMPLES)
        if all(abs(u - s) > STATION_U_BAND for s in station_us)
    ]
    theirs = np.concatenate([_openvsp_points(vsp, geom, float(u)) for u in us])
    vsp_between = np.array(solid_module.distances_to_solid_mm(solid, (MM_PER_M * theirs).tolist()))
    grid = np.linspace(0.0, 1.0, PATCH_SAMPLES + 2)[1:-1]
    ours = np.array(
        [
            loft.patch_point(p, s, f)
            for p in net.cell_patches(definition)
            for s in grid
            for f in grid
        ]
    )
    ours_between, _ = _to_openvsp(vsp, geom, ours)
    between = {
        "freecad_to_openvsp": _stats(MM_PER_M * ours_between),
        "openvsp_to_freecad": _stats(vsp_between),
    }

    theirs_totals = compgeom(vsp, geom)
    tess = {
        name: float(vsp.GetParmVal(vsp.FindParm(geom, name, "Shape")))
        for name in ("Tess_U", "Tess_W")
    }
    return {
        "body": definition.name,
        "at_stations": at,
        "between_stations": between,
        "volume": {
            "freecad_mm3": summary["volume_mm3"],
            "openvsp_mm3": theirs_totals["volume_mm3"],
            "relative": theirs_totals["volume_mm3"] / summary["volume_mm3"] - 1.0,
        },
        "wetted_area": {
            "freecad_mm2": summary["area_mm2"],
            "openvsp_mm2": theirs_totals["area_mm2"],
            "relative": theirs_totals["area_mm2"] / summary["area_mm2"] - 1.0,
        },
        "openvsp_tessellation": tess,
        "verdict": None,
        "note": "no verdict: the tolerances of oml.md section 6 are not yet set (IP-OML-16)",
    }


def write(report: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
