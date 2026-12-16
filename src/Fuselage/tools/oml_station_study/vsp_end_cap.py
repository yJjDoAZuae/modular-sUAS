"""How OpenVSP closes the end of a fuselage, as its own mesh shows it (OQ-DES-OML22).

OpenVSP can close a fuselage's first cross-section in two flat ways: its own end cap
(`CapUMinOption` = `FLAT_END_CAP`), or a point station in that cross-section's plane with angles of
90 degrees and zero curvature, as today's nose and tail are written. For each, on a 100 mm square
with 10 mm corners (and that square with keystone 0.3), this builds a short fuselage through
`oml.vsp_io.build`, exports OpenVSP's own triangle mesh (`EXPORT_STL`, OpenVSP's default
tessellation), and measures the triangles lying in the end station's plane:

- how many there are, and how many face out of the body (-x), into it (+x), or have zero area;
- their total area, against the section's own;
- the vertex the most of them share, the hub where the facets converge, and how many meet there;
- for the keystone section, how far that hub lies from the section's centroid.

The point station is also built with its neighbor's strength toward it at 1.5, which makes the
FreeCAD-style loft of the cap fold over itself (OQ-DES-OML21), to see whether OpenVSP's mesh shows
inverted triangles there.

It then checks the reading of OpenVSP's cap construction (Code-Eli's
`piecewise_multicap_surface_creator`, at the commit OpenVSP 3.50.5 builds, 709ed73905b8) against
OpenVSP's own mesh. Each cap splits the end section at the middle of its parameter, pairs each
point of one half with the point of the other at the mirrored parameter, and joins each pair by a
profile built from the pair's chord c, the body's outward lengthwise direction t at each end (a
unit vector), the length factor L, the offset O and the strength S:

- flat: straight lines to the pair's midpoint;
- point: straight lines to the seam's middle (a fuselage passes no point offset);
- edge: straight lines to the tip m + (c L / 2) t + O d, m the midpoint of the two points pushed
  out by c L / 2 along their own t, and d the vector between those pushed points;
- sharp: quadratic Beziers to the same tip, with middle control point at c L S / 2 along t;
- round: a circular arc of chord c tangent to t at both ends, as two cubic Beziers each spanning
  half of it (handle k tan(theta / 8) r, with Code-Eli's k = 1.332441), stretched by L along t.

On the vertical slice y = 0 of a 100 mm by 60 mm end, the paired points are the bottom and top
sides' midpoints, (0, -30) and (0, 30) mm, and t is along -x, so each recipe gives an exact
profile there. The check is the largest distance from OpenVSP's mesh vertices on that slice to the
recipe's profile, in mm, for each cap at several L, S and O.

Lengths are reported in mm. Writes doc/data/oml22_vsp_end_cap.csv and
doc/data/oml22_vsp_cap_profiles.csv, anchored to this file.

    uv run python src/Fuselage/tools/oml_station_study/vsp_end_cap.py
"""

from __future__ import annotations

import collections
import csv
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_TOOLS = _HERE.parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from oml import definition as od  # noqa: E402
from oml import sections as sec  # noqa: E402
from oml import vsp_io  # noqa: E402
from oml_export import import_vsp  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
CASES = (
    ("square", 0.5, "flat_cap", 1.0),
    ("square", 0.5, "point", 1.0),
    ("square", 0.5, "point", 1.5),
    ("keystone 0.3", 0.3, "flat_cap", 1.0),
    ("keystone 0.3", 0.3, "point", 1.0),
)


def _controls(direction: str, angle: float, strength: float) -> str:
    return (
        f"[segment.station.controls.{direction}.all_sides]\nangle_rad = {angle!r}\n"
        f"strength = {strength!r}\ncurvature = 0.0\n\n"
    )


def definition(keystone: float, end: str, neighbor_strength: float) -> od.Segment:
    half_pi = math.pi / 2
    text = 'format = 1\nname = "EndCap"\n\n[[segment]]\nname = "EndCap"\n\n[segment.tessellation]\npoints_round = 17\n\n'
    if end == "point":
        text += '[[segment.station]]\nname = "tip"\nx_m = 0.0\n\n[segment.station.section]\ntype = "point"\n\n'
        text += _controls("next", half_pi, 1.0)
    for i, x in enumerate((0.0, 0.1)):
        # the first station ends no span; behind a point tip, the first rectangle ends one
        along = "points_along = 6" if i or end == "point" else ""
        text += (
            f'[[segment.station]]\nname = "s{i}"\nx_m = {x}\n{along}\n[segment.station.section]\n'
            'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\n'
            f"corner_radius_m = 0.01\nkeystone = {keystone}\n\n"
        )
        if end == "point" and i == 0:
            text += _controls("previous", half_pi, neighbor_strength)
            text += _controls("next", 0.0, 1.0)
        else:
            text += _controls("next" if i == 0 else "previous", 0.0, 1.0)
    return od.only_segment(od.parse(text, f"vsp_end_cap {end}"))


def read_stl(path: Path) -> np.ndarray:
    tris, cur = [], []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("vertex"):
            cur.append([float(v) for v in line.split()[1:]])
            if len(cur) == 3:
                tris.append(cur)
                cur = []
    return np.array(tris)


def centroid(keystone: float) -> np.ndarray:
    rr = od.RoundedRectangle(0.1, 0.1, dict.fromkeys(od.Corner, 0.01), 0.0, 0.0, keystone, True)
    s = sec.rounded_rectangle(rr, "end")
    pts = np.array([g.point(f) for g in s.segments for f in np.linspace(0, 1, 400)[:-1]])
    y, z = pts[:, 0], pts[:, 1]
    yn, zn = np.roll(y, -1), np.roll(z, -1)
    c = y * zn - yn * z
    area = c.sum() / 2
    return np.array([((y + yn) * c).sum(), ((z + zn) * c).sum()]) / (6 * area)


def measure(vsp, tmp: Path) -> list[list]:
    rows = []
    for name, keystone, end, strength in CASES:
        vsp.ClearVSPModel()
        geom = vsp_io.build(vsp, definition(keystone, end, strength))
        if end == "flat_cap":
            vsp.SetParmVal(vsp.FindParm(geom, "CapUMinOption", "EndCap"), vsp.FLAT_END_CAP)
        vsp.Update()
        path = tmp / "mesh.stl"
        vsp.ExportFile(str(path), vsp.SET_ALL, vsp.EXPORT_STL)
        tris = read_stl(path)
        xs = tris[:, :, 0]
        cap = tris[np.all(np.abs(xs - xs.min()) < 1e-9, axis=1)]
        normal_x = np.cross(cap[:, 1] - cap[:, 0], cap[:, 2] - cap[:, 0])[:, 0]
        area = 0.5 * np.abs(normal_x)
        hub, meeting = collections.Counter(
            tuple(np.round(v, 9)) for t in cap for v in t
        ).most_common(1)[0]
        label = [name, end, strength]
        values = {
            "end_triangles": len(cap),
            "facing_out": int((normal_x < 0).sum()),
            "facing_in": int((normal_x > 0).sum()),
            "zero_area": int((area < 1e-15).sum()),
            "end_area_mm2": round(1e6 * float(area.sum()), 1),
            "hub_y_mm": round(1000 * hub[1], 3),
            "hub_z_mm": round(1000 * hub[2], 3),
            "triangles_at_hub": meeting,
        }
        if keystone != 0.5:
            c = centroid(keystone)
            values["hub_from_centroid_mm"] = round(1000 * math.dist(c, hub[1:]), 3)
        rows += [[*label, q, v] for q, v in values.items()]
    exact = 0.01 - (4 - math.pi) * 0.01**2
    rows.append(["square", "section", "", "section_area_mm2", round(1e6 * exact, 1)])
    return rows


CAP_OPTION = {"flat": 1, "round": 2, "edge": 3, "sharp": 4, "point": 5}
#: (cap, L, S, O) checked on the slice y = 0.
PROFILE_CASES = (
    ("round", 1.0, 0.5, 0.0),
    ("round", 0.5, 0.5, 0.0),
    ("round", 1.0, 0.5, 0.2),
    ("edge", 1.0, 0.5, 0.0),
    ("edge", 0.5, 0.5, 0.0),
    ("sharp", 1.0, 0.5, 0.0),
    ("sharp", 1.0, 1.0, 0.0),
    ("sharp", 0.5, 0.25, 0.0),
    ("flat", 1.0, 0.5, 0.0),
    ("point", 1.0, 0.5, 0.0),
)
HALF_GAP_M = 0.03  # half the 60 mm height, m
#: Code-Eli's `cubic_bezier_circle_const`: 0.5519150244935106 / (sqrt(2) - 1), the handle that
#: minimizes a cubic quarter circle's largest radial error, not the textbook 4/3.
CUBIC_CIRCLE_K = 1.332440737409712


def _bezier(ctrl: np.ndarray, s: np.ndarray) -> np.ndarray:
    n = len(ctrl) - 1
    b = np.array([math.comb(n, i) * s**i * (1 - s) ** (n - i) for i in range(n + 1)])
    return b.T @ ctrl


def recipe(cap: str, length: float, strength: float, offset: float) -> np.ndarray:
    """The cap's profile on the slice y = 0, as (x, z) points in m, from the source's recipe."""
    up, dn = np.array([0.0, HALF_GAP_M]), np.array([0.0, -HALF_GAP_M])
    t = np.array([-1.0, 0.0])  # outward lengthwise direction at both ends
    c = np.linalg.norm(up - dn)
    disp = (up - dn) / c
    s = np.linspace(0, 1, 4000)
    if cap in ("flat", "point"):
        return np.vstack([np.outer(1 - s, up), np.outer(1 - s, dn)])
    if cap in ("edge", "sharp"):
        pt_up, pt_dn = up + t * c * length / 2, dn + t * c * length / 2
        tip = (pt_up + pt_dn) / 2 + (pt_up - pt_dn) * offset
        if cap == "edge":
            return np.vstack([_bezier(np.array([up, tip]), s), _bezier(np.array([tip, dn]), s)])
        cu, cd = up + t * c * length / 2 * strength, dn + t * c * length / 2 * strength
        return np.vstack([_bezier(np.array([up, cu, tip]), s), _bezier(np.array([tip, cd, dn]), s)])
    theta = math.pi  # tangents perpendicular to the chord on both sides
    radius = c / (2 * math.sin(theta / 2))
    b = radius * math.tan(theta / 4)
    pt_up, pt_dn = up + t * b * length, dn + t * b * length
    split = (pt_up + pt_dn) / 2 + (pt_up - pt_dn) * offset
    f = CUBIC_CIRCLE_K * math.tan(theta / 8)
    upper = np.array([up, up + t * radius * f * length, split + disp * radius * f, split])
    lower = np.array([split, split - disp * radius * f, dn + t * radius * f * length, dn])
    return np.vstack([_bezier(upper, s), _bezier(lower, s)])


def _to_polyline(poly: np.ndarray, q: np.ndarray) -> float:
    a, b = poly[:-1], poly[1:]
    keep = np.linalg.norm(b - a, axis=1) > 0
    a, b = a[keep], b[keep]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", q - a, ab) / np.einsum("ij,ij->i", ab, ab), 0, 1)
    return float(np.min(np.linalg.norm(a + t[:, None] * ab - q, axis=1)))


def profiles(vsp, tmp: Path) -> list[list]:
    rows = []
    for cap, length, strength, offset in PROFILE_CASES:
        vsp.ClearVSPModel()
        lines = [
            "format = 1",
            'name = "Profile"',
            "",
            "[[segment]]",
            'name = "Profile"',
            "",
            "[segment.tessellation]",
            "points_round = 17",
            "",
        ]
        for i, x in enumerate((0.0, 0.1)):
            lines += [
                "[[segment.station]]",
                f'name = "s{i}"',
                f"x_m = {x}",
                "points_along = 6" if i else "",
                "",
                "[segment.station.section]",
                'type = "rounded_rectangle"',
                "width_m = 0.1",
                "height_m = 0.06",
                "corner_radius_m = 0.01",
                "",
                _controls("next" if i == 0 else "previous", 0.0, 1.0),
            ]
        geom = vsp_io.build(vsp, od.only_segment(od.parse("\n".join(lines), "profile")))
        for name, value in (
            ("CapUMinOption", CAP_OPTION[cap]),
            ("CapUMinLength", length),
            ("CapUMinStrength", strength),
            ("CapUMinOffset", offset),
            ("CapUMinTess", 21),
        ):
            vsp.SetParmVal(vsp.FindParm(geom, name, "EndCap"), value)
        vsp.Update()
        path = tmp / "profile.stl"
        vsp.ExportFile(str(path), vsp.SET_ALL, vsp.EXPORT_STL)
        verts = np.unique(read_stl(path).reshape(-1, 3).round(12), axis=0)
        on_slice = verts[(np.abs(verts[:, 1]) < 1e-9) & (verts[:, 0] <= 1e-12)]
        curve = recipe(cap, length, strength, offset)
        gap = max(_to_polyline(curve, q[[0, 2]]) for q in on_slice)
        depth = -float(on_slice[:, 0].min())
        label = [cap, length, strength, offset]
        rows.append([*label, "slice_points", len(on_slice)])
        rows.append([*label, "depth_mm", round(1000 * depth, 4)])
        rows.append([*label, "largest_distance_to_recipe_mm", f"{1000 * gap:.3g}"])
    return rows


def main() -> int:
    vsp, _ = import_vsp()
    with tempfile.TemporaryDirectory() as tmp:
        rows = measure(vsp, Path(tmp))
        prof = profiles(vsp, Path(tmp))
    vsp.ClearVSPModel()
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml22_vsp_end_cap.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["section", "closure", "neighbor_strength", "quantity", "value"])
        out.writerows(rows)
    path = _DATA / "oml22_vsp_cap_profiles.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["cap", "length", "strength", "offset", "quantity", "value"])
        out.writerows(prof)
    for r in rows + prof:
        print(*r, sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
