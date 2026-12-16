"""What a slew does to the FreeCAD loft's surface (OQ-DES-OML20).

OpenVSP's slew phi turns a station's lengthwise derivatives about the outward direction (oml.md
section 2.4, step 5). In the FreeCAD construction, whose outward direction is the section's true
normal n (section 3.3), a slew turns them about n:

    D = l S (cos(theta) (cos(phi) a + sin(phi) t) + sin(theta) n),

and likewise E, with a the body axis and t the section's unit tangent in the direction of
increasing v. The slew adds a part along t and nothing else. Here every side carries the same slew,
turning toward increasing v, so it turns the same way round the body everywhere.

Two-station spans, each lengthwise curve the quintic of section 2.4, step 7, joining each of a
rounded rectangle's 12 pieces to the same piece of the other in its own parameter:

- "square to square": today's 100 mm square with 10 mm corners at x = 0 and again at x = 100 mm;
- "square to tail": the square, then the tail's 30 mm by 60 mm station (10 mm corners) 100 mm aft
  and 20 mm up, as the tail's span 1 to 2;
- "circle to circle": a 100 mm circle at x = 0 and again at x = 100 mm, each divided into three
  equal arcs per quarter: a section curved all the way round, with no straight part.

Both stations' controls are theta = 0, S = 1, K = 0, or theta = 10 degrees outward, with the same
slew at both. Measured, against the same span without slew:

- flat_across: on square to square, the largest curvature across the right side's panel at
  mid-span, in 1/m: zero means the panel is still flat across (a flat wrap, section 3.4 item 6);
- shape_moved: the largest distance from the slewed surface to the unslewed one, in the plane across
  the body through each point, in mm: how much of the slew changes the shape rather than only where
  each point of the surface lies on it;
- asymmetry: the largest distance from the slewed surface, mirrored in the plane z = 0, back to
  itself, in mm (square to square and circle to circle, whose stations are symmetric about it).
  Without slew it is zero.

Lengths are in m and reported in mm. Writes doc/data/oml20_slew.csv, anchored to this file.
"""

from __future__ import annotations

import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_TOOLS = _HERE.parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import point_tip as pt  # noqa: E402
from oml import loft  # noqa: E402
from oml import sections as sec  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
SLEWS_RAD = tuple(math.radians(d) for d in (0.0, 5.0, 10.0, 20.0))
ANGLES_RAD = tuple(math.radians(d) for d in (0.0, 10.0))
PER_PIECE = 41
DV = 1e-5


@dataclass(frozen=True)
class Station:
    x_m: float
    z_m: float
    width_m: float
    height_m: float
    circle: bool = False

    def segments(self) -> tuple:
        """A rounded rectangle with 10 mm corners, or a circle of diameter `width_m` divided into
        three equal arcs per quarter, as the loft divides a circle where no rounded rectangle is
        near (section 3.3 item 3)."""
        if self.circle:
            third = math.pi / 6
            return loft.divided_circle(self.width_m, [(third, third)] * 4).segments
        return pt.section(self.width_m, self.height_m).segments


SQUARE = Station(0.0, 0.0, 0.1, 0.1)
SPANS = {
    "square to square": (SQUARE, Station(0.1, 0.0, 0.1, 0.1)),
    "square to tail": (SQUARE, Station(0.1, 0.02, 0.03, 0.06)),
    "circle to circle": (Station(0.0, 0.0, 0.1, 0.1, True), Station(0.1, 0.0, 0.1, 0.1, True)),
}
#: Spans whose stations are both symmetric about the plane z = 0.
SYMMETRIC = ("square to square", "circle to circle")


def _scale(a: Station, b: Station) -> float:
    dw, dh = (a.width_m - b.width_m) / 2, (a.height_m - b.height_m) / 2
    return math.sqrt((b.x_m - a.x_m) ** 2 + (b.z_m - a.z_m) ** 2 + max(dw * dw, dh * dh))


def tangent(seg: sec.Segment, t: float) -> np.ndarray:
    return seg.tangent(pt.angle_fraction(seg, t))


class SlewSpan:
    def __init__(self, a: Station, b: Station, angle_rad: float, slew_rad: float) -> None:
        self.st = (a, b)
        self.secs = tuple(s.segments() for s in (a, b))
        self.l = _scale(a, b)
        th, ph = angle_rad, slew_rad
        self.th, self.ph = th, ph

    def _end(self, i: int, k: int, f: float) -> tuple[np.ndarray, np.ndarray]:
        st, seg = self.st[i], self.secs[i][k]
        q, n = pt.at(seg, f)
        t = tangent(seg, f)
        a = np.array([1.0, 0.0, 0.0])
        n3, t3 = np.array([0.0, *n]), np.array([0.0, *t])
        c = np.array([st.x_m, q[0], q[1] + st.z_m])
        d = self.l * (
            math.cos(self.th) * (math.cos(self.ph) * a + math.sin(self.ph) * t3)
            + math.sin(self.th) * n3
        )
        return c, d

    def rows(self, k: int, f: float) -> np.ndarray:
        ca, da = self._end(0, k, f)
        cb, db = self._end(1, k, f)
        return np.array([ca, ca + da / 5, ca + 2 * da / 5, cb - 2 * db / 5, cb - db / 5, cb])

    def point(self, k: int, f: float, u: float) -> np.ndarray:
        return pt.bernstein(u) @ self.rows(k, f)

    def columns(self) -> np.ndarray:
        cols = [(k, f) for k in range(12) for f in np.linspace(0, 1, PER_PIECE)]
        return np.array([self.rows(k, float(f)) for k, f in cols])


def section_at(rows: np.ndarray, x0: float) -> np.ndarray:
    """The plane x = x0's section of the surface, as (y, z) points in v order."""
    i = np.arange(6)
    binom = np.array([math.comb(5, j) for j in i])

    def pts(u: np.ndarray) -> np.ndarray:
        b = binom * u[:, None] ** i * (1 - u[:, None]) ** (5 - i)
        return np.einsum("ni,nik->nk", b, rows)

    lo, hi = np.zeros(len(rows)), np.ones(len(rows))
    for _ in range(60):
        mid = (lo + hi) / 2
        below = pts(mid)[:, 0] < x0
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    return pts((lo + hi) / 2)[:, 1:]


def polyline_distance(poly: np.ndarray, q: np.ndarray) -> float:
    a, b = poly[:-1], poly[1:]
    keep = np.linalg.norm(b - a, axis=1) > 0
    a, b = a[keep], b[keep]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", q - a, ab) / np.einsum("ij,ij->i", ab, ab), 0, 1)
    return float(np.min(np.linalg.norm(a + t[:, None] * ab - q, axis=1)))


def closed(poly: np.ndarray) -> np.ndarray:
    return np.vstack([poly, poly[:1]])


def across_curvature(span: SlewSpan, u: float) -> float:
    """The largest curvature across the right side's panel at u: the curvature of the line of
    constant u along the side, normal to the panel, from central differences in v."""
    worst = 0.0
    for k, f in ((0, 0.5), (11, 0.5)):  # the right side's two half sides
        p0, p1, p2 = (span.point(k, f + d, u) for d in (-DV, 0.0, DV))
        d1 = (p2 - p0) / (2 * DV)
        d2 = (p2 - 2 * p1 + p0) / DV**2
        worst = max(worst, float(np.linalg.norm(np.cross(d1, d2)) / np.linalg.norm(d1) ** 3))
    return worst


def measure() -> list[list]:
    rows = []
    for name, (a, b) in SPANS.items():
        for angle in ANGLES_RAD:
            base = SlewSpan(a, b, angle, 0.0).columns()
            for slew in SLEWS_RAD:
                span = SlewSpan(a, b, angle, slew)
                cols = span.columns()
                xs = np.linspace(a.x_m, b.x_m, 41)[1:-1]
                moved, asym = 0.0, 0.0
                for x0 in xs:
                    s_slew, s_base = section_at(cols, x0), section_at(base, x0)
                    ring = closed(s_base)
                    moved = max(moved, max(polyline_distance(ring, q) for q in s_slew))
                    if name in SYMMETRIC:
                        own = closed(s_slew)
                        mirrored = s_slew * np.array([1.0, -1.0])
                        asym = max(asym, max(polyline_distance(own, q) for q in mirrored))
                label = [name, round(math.degrees(angle), 9), round(math.degrees(slew), 9)]
                rows.append([*label, "shape_moved_mm", f"{1000 * moved:.4g}"])
                if name in SYMMETRIC:
                    rows.append([*label, "asymmetry_mm", f"{1000 * asym:.4g}"])
                if name == "square to square":
                    rows.append([*label, "flat_across_per_m", f"{across_curvature(span, 0.5):.3g}"])
    return rows


def main() -> int:
    rows = measure()
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml20_slew.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["span", "angle_deg", "slew_deg", "quantity", "value"])
        out.writerows(rows)
    for r in rows:
        print(*r, sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
