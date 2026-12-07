"""Whether FreeCAD holds a span from a point station under OQ-DES-OML19's field 4 exactly.

Field 4 is the differential ellipse of point_tip.py. For four spans (the pointed square, the blunt
square, the blunt rectangle with an elliptical tip, and the blunt square whose sides differ in
curvature) this writes each piece's exact rational Bezier patch (`point_tip.exact_patch`),
reference points of the span's defining formula, and the principal curvatures beside the point, to
a JSON file on a local temporary directory, and runs
point_tip_freecad_worker.py under `freecadcmd` on it. The worker builds the patches as OpenCASCADE
B-spline surfaces and closes the whole span into a solid with a planar face at the neighbor.

The solid's expected volume comes from the divergence theorem, independently of FreeCAD:
V = (1/3) (x_N A + |sum of the integrals of r . (S_u x S_v) over the 12 patches|), A being the
neighbor's section area at x = x_N; the point is the origin, so the cap at the neighbor contributes
x_N A and the patches the rest. The integrals use 20 x 20 Gauss-Legendre points per patch.

Lengths go to FreeCAD in mm (its model unit) and are compared there. Writes
doc/data/oml19_point_tip_freecad.csv, anchored to this file.

    uv run python src/Fuselage/tools/oml_station_study/point_tip_freecad.py
"""

from __future__ import annotations

import csv
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import point_tip as pt  # noqa: E402
from geometry_bridge.api import freecadcmd_path  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
CASES = (pt.CASES[0], pt.CASES[1], pt.CASES[3], pt.CASES[4])
FIELD = "ellipse"
MM = 1000.0
CURVATURE_AT = (1e-3, 0.5)
TIMEOUT_S = 600


def expected_volume_m3(span: pt.Span) -> float:
    nodes, weights = np.polynomial.legendre.leggauss(20)
    nodes, weights = (nodes + 1) / 2, weights / 2
    flux = 0.0
    for k in range(3):
        for u, wu in zip(nodes, weights, strict=True):
            for f, wf in zip(nodes, weights, strict=True):
                su, sv, *_ = pt.frame(span, k, float(f), float(u))
                flux += wu * wf * float(pt.point(span, k, float(f), float(u)) @ np.cross(su, sv))
    c = span.case
    r = 0.01
    area = c.width_m * c.height_m - (4 - math.pi) * r * r
    return (c.gap_m * area + abs(4 * flux)) / 3


def payload(case: pt.Case) -> dict:
    span = pt.Span(case, FIELD)
    pieces = []
    grid = np.linspace(0, 1, 11)
    for k in range(3):
        poles, weights = pt.exact_patch(span, k)
        checks = [
            (float(u), float(f), (MM * pt.point(span, k, float(f), float(u))).tolist())
            for u in grid
            for f in grid
        ]
        pieces.append(
            {
                "poles": (MM * poles).tolist(),
                "weights": weights.tolist(),
                "checks": checks,
                "curvature_at": CURVATURE_AT,
                "curvature_ref_per_m": list(
                    pt.principal_curvatures(span, k, CURVATURE_AT[1], CURVATURE_AT[0])
                ),
                "degree_v": poles.shape[1] - 1,
            }
        )
    return {
        "name": case.name,
        "pieces": pieces,
        "volume_ref_mm3": expected_volume_m3(span) * MM**3,
    }


def run(data: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        worker = tmp_path / "worker.py"
        shutil.copy(_HERE / "point_tip_freecad_worker.py", worker)
        src, dst = tmp_path / "in.json", tmp_path / "out.json"
        src.write_text(json.dumps(data), encoding="utf-8")
        env = dict(os.environ, POINT_TIP_JSON=str(src), POINT_TIP_RESULT=str(dst))
        proc = subprocess.run(
            [freecadcmd_path(), str(worker)],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
        )
        if not dst.exists():
            raise RuntimeError(f"freecadcmd wrote no result:\n{proc.stdout}\n{proc.stderr}")
        return json.loads(dst.read_text(encoding="utf-8"))


def main() -> int:
    data = {"cases": [payload(c) for c in CASES]}
    result = run(data)
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml19_point_tip_freecad.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["case", "piece", "quantity", "value"])
        out.writerow(["", "", "freecad_version", ".".join(result["freecad"])])
        for sent, got in zip(data["cases"], result["cases"], strict=True):
            name = sent["name"]
            for k, (a, b) in enumerate(zip(sent["pieces"], got["pieces"], strict=True)):
                ref = sorted(a["curvature_ref_per_m"])
                rows = {
                    "degree_v": a["degree_v"],
                    "face_valid": b["valid"],
                    "degenerate_edges": b["degenerate_edges"],
                    "max_deviation_mm": b["max_deviation_mm"],
                    "curvature_min_per_m_freecad": MM * b["curvature_per_mm"][0],
                    "curvature_max_per_m_freecad": MM * b["curvature_per_mm"][1],
                    "curvature_min_per_m_formula": ref[0],
                    "curvature_max_per_m_formula": ref[1],
                    "apex_normal": b["apex_normal"],
                }
                for q, v in rows.items():
                    out.writerow([name, k, q, v])
            for q in (
                "span_faces",
                "rim_edges",
                "cap_is_planar",
                "closed",
                "free_edges_after_cap",
                "solid_valid",
                "volume_mm3",
            ):
                out.writerow([name, "", q, got[q]])
            out.writerow([name, "", "volume_ref_mm3", sent["volume_ref_mm3"]])
    print(path.read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
