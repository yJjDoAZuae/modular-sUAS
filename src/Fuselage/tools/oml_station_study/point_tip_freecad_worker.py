"""The FreeCAD side of point_tip_freecad.py, run by `freecadcmd` (FreeCAD's own Python).

It imports nothing from the project, only FreeCAD and the standard library, and reads the patches
and reference values the driver wrote to the JSON file named by POINT_TIP_JSON. Lengths are in mm,
as FreeCAD's model unit. For each case it builds the three patches of one quarter of a span from a
point station as rational B-spline surfaces and records:

- whether each face is valid, and how many of its edges are degenerate (the point);
- the largest distance from the surface to the driver's reference points of the defining formula;
- the principal curvatures OpenCASCADE reports beside the point, against the driver's;
- whether a normal can be evaluated at the point itself;
- the quarter mirrored into the whole span (12 faces), sewn, closed by the planar face its free
  edges bound at the neighbor, and made a solid: whether it is closed and valid, and its volume.

Writes its results to the JSON file named by POINT_TIP_RESULT.
"""

import json
import os
from pathlib import Path

import FreeCAD as App
import Part


def surface(piece):
    poles = [[App.Vector(*p) for p in row] for row in piece["poles"]]
    m = len(poles[0]) - 1
    s = Part.BSplineSurface()
    s.buildFromPolesMultsKnots(
        poles, [6, 6], [m + 1, m + 1], [0.0, 1.0], [0.0, 1.0], False, False, 5, m, piece["weights"]
    )
    return s


def free_edges(shape):
    return [
        e
        for e in shape.Edges
        if not e.Degenerated and len(shape.ancestorsOfType(e, Part.Face)) == 1
    ]


def check(case):
    out = {"name": case["name"], "pieces": []}
    faces = []
    for piece in case["pieces"]:
        s = surface(piece)
        face = s.toShape()
        faces.append(face)
        dev = max((s.value(u, f) - App.Vector(*ref)).Length for u, f, ref in piece["checks"])
        u, f = piece["curvature_at"]
        kmax, kmin = s.curvature(u, f, "Max"), s.curvature(u, f, "Min")
        try:
            n = s.normal(0.0, 0.5)
            apex_normal = [n.x, n.y, n.z]
        except Part.OCCError as exc:
            apex_normal = f"raises: {exc}"
        out["pieces"].append(
            {
                "valid": face.isValid(),
                "degenerate_edges": sum(1 for e in face.Edges if e.Degenerated),
                "max_deviation_mm": dev,
                "curvature_per_mm": sorted([kmin, kmax]),
                "apex_normal": apex_normal,
            }
        )
    quarter = Part.Compound(faces)
    half = Part.Compound([quarter, quarter.mirror(App.Vector(), App.Vector(0, 1, 0))])
    whole = Part.Compound([half, half.mirror(App.Vector(), App.Vector(0, 0, 1))])
    shell = Part.Shell(whole.Faces)
    shell.sewShape()
    shell = Part.Shell(shell.Faces)
    rim = free_edges(shell)
    cap = Part.Face(Part.Wire(Part.__sortEdges__(rim)))
    closed = Part.Shell(shell.Faces + [cap])
    closed.sewShape()
    closed = Part.Shell(closed.Faces)
    solid = Part.Solid(closed)
    out.update(
        {
            "span_faces": len(shell.Faces),
            "rim_edges": len(rim),
            "cap_is_planar": cap.Surface.TypeId == "Part::GeomPlane",
            "closed": closed.isClosed(),
            "free_edges_after_cap": len(free_edges(closed)),
            "solid_valid": solid.isValid(),
            "volume_mm3": solid.Volume,
        }
    )
    return out


def main():
    with Path(os.environ["POINT_TIP_JSON"]).open(encoding="utf-8") as fh:
        data = json.load(fh)
    result = {"freecad": App.Version()[:3], "cases": [check(c) for c in data["cases"]]}
    with Path(os.environ["POINT_TIP_RESULT"]).open("w", encoding="utf-8") as fh:
        json.dump(result, fh)


main()
