"""How far the FreeCAD end caps (oml.md section 3.3 item 12) lie from OpenVSP's own (IP-OML-25).

Each body is two stations 100 mm apart, the first closed by an edge, sharp or round cap. It is
exported through `oml.vsp_io.build`, so that OpenVSP builds its own cap from the same closure, and
OpenVSP's triangle mesh of the cap (its vertices ahead of the first station, at a cap tessellation
of 21) is measured against the FreeCAD construction's cap patches (`oml.caps.cap_patches`, whole,
in mm) by OpenCASCADE's exact point-to-shape distance, through the geometry bridge. The two differ
where the section curves: OpenVSP builds its cap on the control points of its own cubic
re-approximation of the section, the construction on the exact section's; and OpenVSP's round cap
is two cubics where the construction's is an exact arc.

A body that leaves the capped end at an angle or a slew is measured too, since a cap starts along the
body's own direction: the loft holds that direction along a flat side and turns it at the corner,
where OpenVSP turns it all along the side (oml.md section 3.3), so the two caps start apart.

Writes doc/data/oml23_cap_vs_openvsp.csv and oml60_cap_directions.csv, anchored to this file.

    uv run python src/Fuselage/tools/oml_station_study/cap_vs_openvsp.py
"""

from __future__ import annotations

import csv
import math
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_TOOLS = _HERE.parent
for p in (_HERE, _TOOLS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from geometry_bridge.api import freecad_session  # noqa: E402
from oml import caps, vsp_io  # noqa: E402
from oml import definition as od  # noqa: E402
from oml_export import import_vsp  # noqa: E402
from vsp_end_cap import read_stl  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
SECTIONS = {
    "100 x 60 rectangle": 'type = "rounded_rectangle", width_m = 0.1, height_m = 0.06, '
    "corner_radius_m = 0.01",
    "100 mm square": 'type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01',
    "85 mm circle": 'type = "circle", diameter_m = 0.085',
}
CLOSURES = {
    "edge": 'type = "edge"',
    "sharp S 0.5": 'type = "sharp", strength = 0.5',
    "round": 'type = "round"',
    "round L 0.5": 'type = "round", length = 0.5',
}
#: The end station's controls the directions are measured at: the field, and its value on the right,
#: bottom, left and top.
_TEN, _TWENTY = math.radians(10), math.radians(20)
DIRECTIONS_RAD = {
    "20 deg angle, all sides": ("angle_rad", (_TWENTY,) * 4),
    "10 deg angle, right and left": ("angle_rad", (_TEN, 0.0, _TEN, 0.0)),
    "10 deg slew, one turn around": ("slew_rad", (_TEN, -_TEN, -_TEN, _TEN)),
    "10 deg slew, right and left": ("slew_rad", (_TEN, 0.0, _TEN, 0.0)),
}


def directed(definition: od.Segment, field: str, values_rad: tuple[float, ...]) -> od.Segment:
    """The body with its first station's `field` set side by side."""
    first, *others = definition.stations
    sides = {
        side: replace(c, **{field: value})
        for (side, c), value in zip(
            first.controls[od.Direction.NEXT].items(), values_rad, strict=True
        )
    }
    first = replace(first, controls={**first.controls, od.Direction.NEXT: sides})
    return replace(definition, stations=(first, *others))


def body(section: str, closure: str) -> od.Segment:
    text = 'format = 1\nname = "Capped"\n[[segment]]\nname = "Capped"\n\n[segment.tessellation]\npoints_round = 17\n'
    for i, x in enumerate((0.0, 0.1)):
        text += f'[[segment.station]]\nname = "s{i}"\nx_m = {x}\nsection = {{ {section} }}\n'
        if i:
            text += "points_along = 6\n"
        if i == 0:
            text += f"closure = {{ {closure} }}\n"
        text += (
            f"[segment.station.controls.{'next' if i == 0 else 'previous'}.all_sides]\n"
            "angle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
        )
    return od.only_segment(od.parse(text, "capped.toml"))


def openvsp_cap_points(vsp, definition: od.Segment, tmp: Path) -> np.ndarray:
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, definition)
    vsp.SetParmVal(vsp.FindParm(geom, "CapUMinTess", "EndCap"), 21)
    vsp.SetParmVal(vsp.FindParm(geom, "Tess_W", "Shape"), 49)
    vsp.Update()
    path = tmp / "cap.stl"
    vsp.ExportFile(str(path), vsp.SET_ALL, vsp.EXPORT_STL)
    verts = np.unique(read_stl(path).reshape(-1, 3).round(12), axis=0)
    return verts[verts[:, 0] < -1e-9]


def measure(vsp, solid, definition: od.Segment, tmp: Path) -> list[str]:
    """OpenVSP's cap against the construction's: its points, depth and the distance, in mm."""
    pts = openvsp_cap_points(vsp, definition, tmp)
    patches = [
        {"poles": (1000 * p.poles).tolist(), "weights": p.weights.tolist()}
        for p in caps.cap_patches(definition, caps.FIRST_END)
    ]
    dist = np.array(solid.distances_to_patches_mm(patches, (1000 * pts).tolist()))
    depth = -1000 * pts[:, 0].min()
    return [
        str(len(pts)),
        f"{depth:.4f}",
        f"{dist.max():.4g}",
        f"{np.sqrt(np.mean(dist**2)):.4g}",
    ]


def write(name: str, header: list[str], rows: list[list[str]]) -> None:
    _DATA.mkdir(parents=True, exist_ok=True)
    with (_DATA / name).open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(header)
        out.writerows(rows)


def main() -> int:
    vsp, _ = import_vsp()
    rows, directions = [], []
    with tempfile.TemporaryDirectory() as tmp, freecad_session() as fc:
        solid = fc.module("oml_solid")
        for sname, section in SECTIONS.items():
            for cname, closure in CLOSURES.items():
                rows.append([sname, cname, *measure(vsp, solid, body(section, closure), Path(tmp))])
                print(*rows[-1], sep=" | ")
        for sname in ("100 x 60 rectangle", "100 mm square"):
            for cname in ("edge", "round"):
                for dname, (field, values_rad) in DIRECTIONS_RAD.items():
                    d = directed(body(SECTIONS[sname], CLOSURES[cname]), field, values_rad)
                    directions.append([sname, cname, dname, *measure(vsp, solid, d, Path(tmp))])
                    print(*directions[-1], sep=" | ")
    measures = ["openvsp_points", "openvsp_depth_mm", "max_mm", "rms_mm"]
    write("oml23_cap_vs_openvsp.csv", ["section", "cap", *measures], rows)
    write("oml60_cap_directions.csv", ["section", "cap", "end_controls", *measures], directions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
