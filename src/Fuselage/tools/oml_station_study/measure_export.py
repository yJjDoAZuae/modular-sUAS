"""Build an export's stations in OpenVSP and measure how far its surface is from the target.

**Why this exists.** OQ-DES-OML12 (doc/design/oml.md) asks how the export constructs the stations
it adds so that OpenVSP's surface holds a tolerance of the FreeCAD OML. This is the measurement
behind it, kept so the evidence can be re-run when the corner rule, the tolerance or OpenVSP
changes. `target.py` supplies the target and the station layouts; this builds each layout as a
fuselage through OpenVSP's API, in memory (the committed .vsp3 is only ever read), and measures.

**How the distance is taken.** Points of the export's surface, evaluated by OpenVSP
(`CompPnt01`) between each pair of its stations, are projected onto the target's closed form
(`target.SpanProjector`), which is seeded globally and cannot stop at a far local foot. An earlier
version went the other way, projecting target points onto the export's surface with OpenVSP's
local projection (`ProjPnt01Guess`) seeded from the target's parameters. That overstated some
cases several times over (the nose with 2 edit-curve stations added: 3.64 mm against 1.35 mm).
The global projection (`ProjVecPnt01`) took minutes for a few hundred points.

Usage, from the repository root (lengths printed in millimeters, as CSV rows matching
doc/data/oml_export_stations.csv):

    uv run python src/Fuselage/tools/oml_station_study/measure_export.py nose 2 0,2,4,8,16
    uv run python src/Fuselage/tools/oml_station_study/measure_export.py tail 1 0,2 --derivatives unset
    uv run python src/Fuselage/tools/oml_station_study/measure_export.py --validate

Each case takes from seconds to a few minutes, growing with the number of stations.
"""

from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import numpy as np

_HERE = Path(__file__).resolve().parent
# tools/, for oml_export, vsp_loft_replica and this package. Imported by its package name even
# when run as a script, so the tests and the script share one `target` and one set of enums.
sys.path.insert(0, str(_HERE.parent))

import oml_export  # noqa: E402
import vsp_loft_replica as rp  # noqa: E402
from oml_station_study import target as tg  # noqa: E402

MM_PER_M = 1000.0
# Export surface points: sections at the midpoints of equal steps between each pair of the
# export's stations (never on a station, where the error is zero), and points round each.
SECTIONS_PER_SUBSPAN = 12
POINTS_PER_QUARTER = 32

_VSP_KIND = {
    tg.SectionKind.POINT: "XS_POINT",
    tg.SectionKind.CIRCLE: "XS_CIRCLE",
    tg.SectionKind.ROUNDED_RECTANGLE: "XS_ROUNDED_RECTANGLE",
    tg.SectionKind.EDIT_CURVE: "XS_EDIT_CURVE",
}


def _set(vsp: ModuleType, xsec: str, name: str, value: float) -> None:
    parm = vsp.GetXSecParm(xsec, name)
    if not parm:
        raise KeyError(f"OpenVSP has no cross-section parameter {name!r}")
    vsp.SetParmVal(parm, float(value))


def build(vsp: ModuleType, stations: list[tg.ExportStation], name: str) -> str:
    """Add the stations to the open model as one fuselage, and return its geometry id.

    Three behaviors of OpenVSP's API each broke an earlier version of this and are handled here:
    a station's position is clamped between its neighbors' last-updated positions, so each is
    set and updated in order; the first station lofts its one span from its left controls; and
    each side's left-equals-right ties default to on and would copy the left values over the right.
    """
    geom = vsp.AddGeom("FUSELAGE")
    vsp.SetGeomName(geom, name)
    x_min = min(s.x_m for s in stations)
    length = max(s.x_m for s in stations) - x_min
    vsp.SetParmVal(geom, "Length", "Design", length)
    surf = vsp.GetXSecSurf(geom, 0)
    while vsp.GetNumXSec(surf) < len(stations):
        vsp.InsertXSec(geom, vsp.GetNumXSec(surf) - 2, vsp.XS_CIRCLE)
    while vsp.GetNumXSec(surf) > len(stations):
        vsp.CutXSec(geom, 1)
    vsp.Update()
    for i, st in enumerate(stations):
        vsp.ChangeXSecShape(surf, i, getattr(vsp, _VSP_KIND[st.kind]))
    vsp.Update()
    for i, st in enumerate(stations):
        xs = vsp.GetXSec(surf, i)
        _set(vsp, xs, "XLocPercent", (st.x_m - x_min) / length)
        _set(vsp, xs, "YLocPercent", 0.0)
        _set(vsp, xs, "ZLocPercent", st.z_m / length)
        vsp.Update()
        if st.kind is tg.SectionKind.CIRCLE:
            _set(vsp, xs, "Circle_Diameter", 2 * st.half_width_m)
        elif st.kind is tg.SectionKind.ROUNDED_RECTANGLE:
            _set(vsp, xs, "RoundedRect_Width", 2 * st.half_width_m)
            _set(vsp, xs, "RoundedRect_Height", 2 * st.half_height_m)
            _set(vsp, xs, "RoundRectXSec_Radius", st.radius_m)
            _set(vsp, xs, "RoundRectXSec_KeyCorner", 1)
        elif st.kind is tg.SectionKind.EDIT_CURVE:
            _set(vsp, xs, "SymType", 0)
            _set(vsp, xs, "CurveType", vsp.CEDIT)
            _set(vsp, xs, "AbsoluteFlag", 0)
            _set(vsp, xs, "Width", 2 * st.half_width_m)
            _set(vsp, xs, "Height", 2 * st.half_height_m)
            vsp.Update()
            u, points = tg.edit_curve(st.half_width_m, st.half_height_m, st.radius_m)
            scaled = [
                vsp.vec3d(y / (2 * st.half_width_m), z / (2 * st.half_height_m), 0.0)
                for y, z in points
            ]
            vsp.SetEditXSecPnts(xs, u, scaled, [0.0] * len(u))
            vsp.Update()
        for flag in ("AllSym", "TBSym", "RLSym"):
            _set(vsp, xs, flag, 0)
        _set(vsp, xs, "ContinuityTop", st.continuity)
        left, right = (st.right, None) if i == 0 else (st.left, st.right)
        for lr, controls in (("L", left), ("R", right)):
            on = 0 if controls is None else 1
            for what in ("Angle", "Curve", "Strength", "Slew"):
                _set(vsp, xs, f"Top{lr}{what}Set", on)
        for side in tg.Side:
            for what in ("AngleEq", "SlewEq", "StrengthEq", "CurveEq"):
                _set(vsp, xs, f"{side.value}LR{what}", 0)
        for lr, controls in (("L", left), ("R", right)):
            if controls is None:
                continue
            for side, c in controls.items():
                p = f"{side.value}{lr}"
                _set(vsp, xs, f"{p}Angle", math.degrees(c.angle_rad))
                _set(vsp, xs, f"{p}Slew", math.degrees(c.slew_rad))
                _set(vsp, xs, f"{p}Strength", c.strength)
                _set(vsp, xs, f"{p}Curve", c.curvature)
    vsp.Update()
    return str(geom)


@dataclass(frozen=True, slots=True)
class Measurement:
    """Distances from a span's target points to the export's surface."""

    max_m: float
    corner_max_m: float
    side_max_m: float
    rms_m: float


def measure(vsp: ModuleType, geom: str, lay: tg.Layout, span: int) -> Measurement:
    """The export's distance from the target over one span, all four quarters of each section."""
    last = len(lay.stations) - 1
    projector = tg.SpanProjector(lay.spans[span])
    corners: list[float] = []
    sides: list[float] = []
    quarter_points = int(rp.T_PERIOD) * POINTS_PER_QUARTER
    ws = (np.arange(quarter_points) + 0.5) / quarter_points
    sigmas = (np.arange(SECTIONS_PER_SUBSPAN) + 0.5) / SECTIONS_PER_SUBSPAN
    for k in range(lay.starts[span], lay.starts[span + 1]):
        for sigma in sigmas:
            for w in ws:
                p = vsp.CompPnt01(geom, 0, (k + float(sigma)) / last, float(w))
                d, on_corner = projector.distance_m(np.array([p.x(), p.y(), p.z()]))
                (corners if on_corner else sides).append(d)
    every = np.array(corners + sides)
    return Measurement(
        float(every.max()), max(corners), max(sides), float(np.sqrt(np.mean(every**2)))
    )


def validate(vsp: ModuleType) -> float:
    """Largest distance between the committed nose and its unchanged export, in meters.

    The export with no stations added must be the model itself: this is what shows `NOSE` and
    the builder are faithful. Measured by evaluating both surfaces at the same (u, w).
    """
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(oml_export.VSP3))
    vsp.Update()
    original = next(g for g in vsp.FindGeoms() if vsp.GetGeomName(g) == "Nose")
    built = build(vsp, tg.layout(tg.NOSE, 0, tg.Derivatives.SET).stations, "NoseRebuilt")
    worst = 0.0
    for u in np.linspace(0.001, 0.999, 41):
        for w in np.linspace(0.0, 1.0, 41):
            a = vsp.CompPnt01(original, 0, u, w)
            b = vsp.CompPnt01(built, 0, u, w)
            worst = max(worst, math.dist((a.x(), a.y(), a.z()), (b.x(), b.y(), b.z())))
    vsp.ClearVSPModel()
    return worst


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("shape", nargs="?", choices=sorted(tg.SHAPES))
    ap.add_argument("span", nargs="?", type=int, help="the span measured, by its first station")
    ap.add_argument("added", nargs="?", help="stations added per span, comma separated")
    ap.add_argument("--sections", choices=["rr", "edit"], default="rr")
    ap.add_argument("--derivatives", choices=["set", "unset"], default="set")
    ap.add_argument("--spacing", choices=[s.value for s in tg.Spacing], default="even")
    ap.add_argument(
        "--flip-slew", action="store_true", help="reverse every side's slew sign, to test the sign"
    )
    ap.add_argument("--validate", action="store_true", help="check the builder against the model")
    args = ap.parse_args(argv)
    vsp, _ = oml_export.import_vsp()
    if args.validate:
        print(f"rebuilt nose vs committed nose: max {validate(vsp) * MM_PER_M:.3e} mm")
        return
    if args.shape is None or args.span is None or args.added is None:
        ap.error("shape, span and added are required unless --validate")
    sections = tg.SectionKind(args.sections)
    derivatives = tg.Derivatives(args.derivatives)
    shape = tg.SHAPES[args.shape]
    if not 0 <= args.span < len(shape) - 1:
        ap.error(f"{args.shape} has spans 0 to {len(shape) - 2}")
    signs = {side: -sign if args.flip_slew else sign for side, sign in tg.SLEW_SIGN.items()}
    slew = "flipped" if args.flip_slew else "confirmed"
    spacing = tg.Spacing(args.spacing)
    print(
        "shape,span,section,derivatives,slew,spacing,added,stations,"
        "max_mm,corner_max_mm,side_max_mm,rms_mm"
    )
    vsp.ClearVSPModel()
    for added in (int(v) for v in args.added.split(",")):
        lay = tg.layout(shape, added, derivatives, sections, signs, spacing)
        if lay.closes[args.span]:
            ap.error(f"span {args.span} closes to a point; the export adds no stations there")
        geom = build(vsp, lay.stations, f"{args.shape}_{added}")
        m = measure(vsp, geom, lay, args.span)
        print(
            f"{args.shape},{args.span},{sections.value},{derivatives.value},{slew},"
            f"{spacing.value},{added},"
            f"{len(lay.stations)},{m.max_m * MM_PER_M:.4f},{m.corner_max_m * MM_PER_M:.4f},"
            f"{m.side_max_m * MM_PER_M:.4f},{m.rms_m * MM_PER_M:.4f}",
            flush=True,
        )
        vsp.DeleteGeom(geom)


if __name__ == "__main__":
    main()
