"""How far OpenVSP's own point station is from OQ-DES-OML19's fields 1 and 4.

OpenVSP has no field to choose: its point station's lengthwise derivative is the periodic cubic
spline, in its own section parameter, through the four side vectors l S_q (cos(theta_q) a +
sin(theta_q) e_q), e_q the unit vector toward side q (oml.md section 2.4, steps 2, 3 and 5). That
is itself a differential shape through the same four vectors as field 4's ellipse, and field 4 is
written in OpenVSP as the point station with those side controls, unchanged. What differs is the
curve between the four side vectors (a cubic spline against exact quarter ellipses) and which
point of the neighbor each direction is joined to (OpenVSP's section parameter against the loft's
matched pieces).

For each span of point_tip.py's pointed square, blunt square and blunt rectangle with an
elliptical tip, this builds the two-station definition through `oml.vsp_io.build`, samples
OpenVSP's surface at 60 x 128 parameter points, folds each into the first quarter by the
section's two mirror planes, and measures its distance to the span under fields 1 and 4: in the
plane across the body through the sample, the distance to that plane's section of the span.
Reported over the whole span and over its first tenth along the body, next to the point, in mm.

Writes doc/data/oml19_point_tip_vsp.csv, anchored to this file.

    uv run python src/Fuselage/tools/oml_station_study/point_tip_vsp.py
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import point_tip as pt  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import vsp_io  # noqa: E402
from oml_export import import_vsp  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
CASES = (pt.CASES[0], pt.CASES[1], pt.CASES[3])
FIELDS = ("normal", "ellipse")
U_SAMPLES = np.linspace(0.005, 0.995, 40)
W_SAMPLES = np.linspace(0.0, 1.0, 65)[:-1]
COLUMNS_PER_PIECE = 201
TIP_FRACTION = 0.1


def _side_lines(prefix: str, side: str, c: pt.Controls) -> str:
    return (
        f"[segment.station.controls.{prefix}.{side}]\n"
        f"angle_rad = {c.angle_rad!r}\n"
        f"strength = {c.strength!r}\ncurvature = {c.curvature!r}\n\n"
    )


def definition(case: pt.Case) -> od.Segment:
    """The span as a two-station definition: the point, then the rounded rectangle. Right and
    left take the case's first controls, top and bottom its second."""
    sides = {"right": 0, "left": 0, "top": 1, "bottom": 1}
    text = 'format = 1\nname = "PointTip"\n\n[[segment]]\nname = "PointTip"\n\n[segment.tessellation]\npoints_round = 17\n\n[[segment.station]]\nname = "tip"\nx_m = 0.0\n\n'
    text += '[segment.station.section]\ntype = "point"\n\n'
    text += "".join(_side_lines("next", s, case.point[i]) for s, i in sides.items())
    text += f'[[segment.station]]\nname = "neighbor"\nx_m = {case.gap_m!r}\npoints_along = 6\n\n'
    text += (
        '[segment.station.section]\ntype = "rounded_rectangle"\n'
        f"width_m = {case.width_m!r}\nheight_m = {case.height_m!r}\ncorner_radius_m = 0.01\n\n"
    )
    text += "".join(_side_lines("previous", s, case.neighbor[i]) for s, i in sides.items())
    return od.only_segment(od.parse(text, f"point_tip_vsp {case.name}"))


class Cutter:
    """The span's sections across the body, from its pole rows at dense columns of v."""

    def __init__(self, span: pt.Span) -> None:
        cols = [(k, float(f)) for k in range(3) for f in np.linspace(0, 1, COLUMNS_PER_PIECE)]
        self.rows = np.array([span.rows(k, f) for k, f in cols])  # (n, 6, 3)

    def _points(self, u: np.ndarray) -> np.ndarray:
        i = np.arange(6)
        binom = np.array([math.comb(5, j) for j in i])
        b = binom * u[:, None] ** i * (1 - u[:, None]) ** (5 - i)  # (n, 6) quintic Bernstein
        return np.einsum("ni,nik->nk", b, self.rows)

    def section(self, x0: float) -> np.ndarray:
        lo, hi = np.zeros(len(self.rows)), np.ones(len(self.rows))
        for _ in range(60):
            mid = (lo + hi) / 2
            below = self._points(mid)[:, 0] < x0
            lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
        return self._points((lo + hi) / 2)[:, 1:]

    def distance(self, p: np.ndarray) -> float:
        poly = self.section(float(p[0]))
        q = p[1:]
        a, b = poly[:-1], poly[1:]
        keep = np.linalg.norm(b - a, axis=1) > 0.0  # the pieces' shared ends repeat a point
        a, b = a[keep], b[keep]
        ab = b - a
        t = np.clip(np.einsum("ij,ij->i", q - a, ab) / np.einsum("ij,ij->i", ab, ab), 0, 1)
        return float(np.min(np.linalg.norm(a + t[:, None] * ab - q, axis=1)))


def main() -> int:
    vsp, _ = import_vsp()
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml19_point_tip_vsp.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["case", "field", "quantity", "value"])
        for case in CASES:
            vsp.ClearVSPModel()
            geom = vsp_io.build(vsp, definition(case))
            vsp.Update()
            samples = []
            for u in U_SAMPLES:
                for w in W_SAMPLES:
                    p = vsp.CompPnt01(geom, 0, float(u), float(w))
                    samples.append(np.array([p.x(), abs(p.y()), -abs(p.z())]))
            for field in FIELDS:
                cut = Cutter(pt.Span(case, field))
                d = np.array([cut.distance(p) for p in samples])
                near = np.array([p[0] < TIP_FRACTION * case.gap_m for p in samples])
                for q, v in (
                    ("max_mm", 1000 * d.max()),
                    ("rms_mm", 1000 * math.sqrt(float(np.mean(d**2)))),
                    ("tip_max_mm", 1000 * d[near].max()),
                ):
                    out.writerow([case.name, field, q, f"{v:.6g}"])
                    print(case.name, field, q, f"{v:.4g}")
    vsp.ClearVSPModel()
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
