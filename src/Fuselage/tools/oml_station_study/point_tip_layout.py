"""A span from a point station on the loft's own layout of v, built as oml.md section 3.3 item 10
says: the point's unit circle laid out and parameterized as a circle station in the same span
would be. It checks the degree that item 10 derived, and whether that reparameterization is needed.

A point has no length, so each piece's share of v is the neighbor's own proportion (item 1's
averaged lengths, with the point's lengths zero). Each station's half sides then take the end
slopes of item 4, by the same rule as `loft.end_slopes`, computed with those shares: the neighbor's
by `loft.piece_terms` on its own pieces, the point's circle (`loft.divided_circle`, cut by
`loft.span_pieces`) composed with `loft.reparameterization`. The point's derivatives are
point_tip.py's field 4, the differential ellipse.

For the pointed square (and the same with its neighbor leaving along the axis), the blunt square
and the elliptical tip of point_tip.py it measures:

- the degree of each piece's exact patch round the body;
- the largest distance between the patch and the span's defining formula, evaluated independently
  from each station's own parameter (`loft.own_parameter`) at 41 x 41 points;
- the angle between the surface's normals on the two sides of each joint inside the quarter, at
  u from 10^-3 to 0.9, with the point's circle reparameterized as item 10 says and with it left
  in its own parameter (the neighbor reparameterized in both);
- the patches built in FreeCAD by point_tip_freecad_worker.py: valid faces, distance to the
  formula, and the whole span closed into a solid by a planar face at the neighbor, its volume
  against the divergence-theorem integral of the exact patches.

Derivatives in v are the rational patches' exact derivatives. Lengths are in m, and in mm in
FreeCAD. Writes doc/data/oml19_point_tip_layout.csv, anchored to this file.

    uv run python src/Fuselage/tools/oml_station_study/point_tip_layout.py
"""

from __future__ import annotations

import csv
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import point_tip as pt  # noqa: E402
import point_tip_freecad as ptf  # noqa: E402
from oml import loft  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"
#: The pointed square again with its neighbor leaving along the axis, which separates the edge the
#: neighbor's own 10 degree angle leaves at its joints (oml.md section 3.3, "What remains") from
#: anything the point adds.
POINTED_AXIAL = replace(
    pt.CASES[0],
    name="pointed square, neighbor along the axis",
    neighbor=(pt.Controls(0.0, 1.0, 0.0),) * 2,
)
CASES = (pt.CASES[0], POINTED_AXIAL, pt.CASES[1], pt.CASES[3])
#: Pieces of the first quarter: half side, corner, half side.
QUARTER = (0, 1, 2)
JOINT_U = (1e-3, 1e-2, 0.1, 0.5, 0.9)
MM = 1000.0


def _slopes(pieces: list[loft.Piece], share: list[float]) -> list[tuple[float, float]]:
    """Item 4's end slopes for one station with the given shares, as `loft.end_slopes`."""
    n = len(share)
    start = [loft.piece_speed(p, 0) / w for p, w in zip(pieces, share, strict=True)]
    end = [loft.piece_speed(p, 1) / w for p, w in zip(pieces, share, strict=True)]
    out = []
    for k, p in enumerate(pieces):
        if p.is_corner:
            out.append((1.0, 1.0))
            continue
        prev, nxt = (k - 1) % n, (k + 1) % n
        s0 = end[prev] / start[k] if pieces[prev].is_corner else math.sqrt(end[prev] / start[k])
        s1 = start[nxt] / end[k] if pieces[nxt].is_corner else math.sqrt(start[nxt] / end[k])
        out.append((s0, s1))
    return out


class PointSpan:
    """The span laid out: the point's circle pieces and slopes, and the neighbor as a SpanStation."""

    def __init__(self, case: pt.Case, reparameterize_point: bool = True) -> None:
        self.case = case
        neighbor = pt.section(case.width_m, case.height_m)
        circle = loft.divided_circle(2.0, loft.proportional_side_turns(neighbor))
        self.pa, self.pb = loft.span_pieces(circle, neighbor)
        lengths = [loft.piece_length(p) for p in self.pb]
        share = [x / sum(lengths) for x in lengths]
        self.slopes_a = _slopes(list(self.pa), share)
        if not reparameterize_point:
            self.slopes_a = [(1.0, 1.0)] * len(self.pa)
        self.l = pt.length_scale(case)
        nr, nb = case.neighbor
        sides = tuple(
            loft.SideControl(math.radians(c.angle_deg), c.strength, c.curvature)
            for c in (nr, nb, nr, nb)
        )
        station = SimpleNamespace(x_m=case.gap_m, y_m=0.0, z_m=0.0)
        self.b = loft.SpanStation(
            station,  # type: ignore[arg-type]
            neighbor,
            self.pb,
            sides,  # type: ignore[arg-type]
            self.l,
            False,
            tuple(_slopes(list(self.pb), share)),
            (),
        )
        self.a_ss = loft.SpanStation(
            SimpleNamespace(x_m=0.0, y_m=0.0, z_m=0.0),  # type: ignore[arg-type]
            circle,
            self.pa,
            sides,  # type: ignore[arg-type]
            self.l,
            True,
            tuple(self.slopes_a),
            (),
        )
        right, bottom = (np.array(c.coefficients()) for c in case.point)
        self.right, self.bottom = right, bottom

    # --- the point's terms, over the circle's weight squared, reparameterized
    def point_terms(self, k: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        prod = loft.bernstein_product
        num_c, _, wc = loft._form(self.pa[k].segment)
        yy, zz = prod(num_c[:, 0], num_c[:, 0]), prod(num_c[:, 1], num_c[:, 1])
        ly, lz = prod(num_c[:, 0], wc), prod(num_c[:, 1], wc)
        wp = prod(wc, wc)
        r, b = self.right, self.bottom

        def vec(i_ax: int, i_lat: int) -> np.ndarray:
            return self.l * np.column_stack(
                [r[i_ax] * yy + b[i_ax] * zz, r[i_lat] * ly, b[i_lat] * lz]
            )

        c, d, e = np.zeros((len(wp), 3)), vec(0, 1), vec(2, 3)
        slopes = self.slopes_a[k]
        if slopes != (1.0, 1.0):
            rp = loft.reparameterization(*slopes)
            c, d, e, wp = (loft.compose(x, rp) for x in (c, d, e, wp))
        return c, d, e, wp

    def patch(self, k: int) -> tuple[np.ndarray, np.ndarray]:
        prod = loft.bernstein_product
        ca, da, ea, wa = self.point_terms(k)
        tb = loft.piece_terms(self.b, k)
        ca, da, ea = (prod(x, tb.w) for x in (ca, da, ea))
        cb, db, eb = (prod(x, wa) for x in (tb.c, tb.d, tb.e))
        den = prod(wa, tb.w)
        deg = max(len(x) - 1 for x in (ca, cb, da, db, ea, eb, den))
        ca, da, ea, cb, db, eb = (loft.elevate(x, deg) for x in (ca, da, ea, cb, db, eb))
        den = loft.elevate(den[:, None], deg)[:, 0]
        rows = [
            ca,
            ca + da / 5,
            ca + 2 * da / 5 + ea / 20,
            cb - 2 * db / 5 + eb / 20,
            cb - db / 5,
            cb,
        ]
        return np.array([r / den[:, None] for r in rows]), np.tile(den, (6, 1))

    # --- the defining formula, evaluated independently of the patches
    def formula(self, k: int, f: float, u: float) -> np.ndarray:
        ta = loft.own_parameter(self.a_ss, k, f)
        tb = loft.own_parameter(self.b, k, f)
        p = pt.at(self.pa[k].segment, ta)[0]
        q, n = pt.at(self.pb[k].segment, tb)
        r, b = self.right, self.bottom
        yy, zz = p[0] ** 2, p[1] ** 2
        da = self.l * np.array([r[0] * yy + b[0] * zz, r[1] * p[0], b[1] * p[1]])
        ea = self.l * np.array([r[2] * yy + b[2] * zz, r[3] * p[0], b[3] * p[1]])
        cpb, cnb, epb, enb = self.case.neighbor[0].coefficients()
        pb = np.array([self.case.gap_m, *q])
        db = self.l * np.array([cpb, *(cnb * n)])
        eb = self.l * np.array([epb, *(enb * n)])
        rows = np.array(
            [
                np.zeros(3),
                da / 5,
                2 * da / 5 + ea / 20,
                pb - 2 * db / 5 + eb / 20,
                pb - db / 5,
                pb,
            ]
        )
        return pt.bernstein(u) @ rows


def derivatives(poles: np.ndarray, weights: np.ndarray, u: float, f: float) -> tuple:
    """The rational patch's point and exact first derivatives in u and f."""
    hom = poles * weights[:, :, None]
    m = poles.shape[1] - 1
    bu, bf = pt.bernstein(u), pt.bernstein(f, m)
    dbu, dbf = pt.bernstein(u, order=1), pt.bernstein(f, m, order=1)
    n0 = np.einsum("i,j,ijk->k", bu, bf, hom)
    w0 = np.einsum("i,j,ij->", bu, bf, weights)
    nu = np.einsum("i,j,ijk->k", dbu, bf, hom)
    wu = np.einsum("i,j,ij->", dbu, bf, weights)
    nf = np.einsum("i,j,ijk->k", bu, dbf, hom)
    wf = np.einsum("i,j,ij->", bu, dbf, weights)
    s = n0 / w0
    return s, (nu - wu * s) / w0, (nf - wf * s) / w0


def joint_angle_deg(span: PointSpan, k: int, u: float) -> float:
    """The angle between the unit normals at the end of piece k and the start of piece k + 1."""
    normals = []
    for piece, f in ((k, 1.0), (k + 1, 0.0)):
        poles, weights = span.patch(piece)
        _, su, sf = derivatives(poles, weights, u, f)
        n = np.cross(su, sf)
        normals.append(n / np.linalg.norm(n))
    c = float(np.clip(normals[0] @ normals[1], -1.0, 1.0))
    return math.degrees(math.acos(c))


def volume_ref_mm3(span: PointSpan) -> float:
    nodes, weights = np.polynomial.legendre.leggauss(24)
    nodes, weights = (nodes + 1) / 2, weights / 2
    flux = 0.0
    for k in QUARTER:
        poles, pw = span.patch(k)
        for u, wu in zip(nodes, weights, strict=True):
            for f, wf in zip(nodes, weights, strict=True):
                s, su, sf = derivatives(poles, pw, float(u), float(f))
                flux += wu * wf * float(s @ np.cross(su, sf))
    c = span.case
    area = c.width_m * c.height_m - (4 - math.pi) * 0.01**2
    return (c.gap_m * area + abs(4 * flux)) / 3 * MM**3


def main() -> int:
    rows: list[list] = []
    payload = []
    for case in CASES:
        span = PointSpan(case)
        own = PointSpan(case, reparameterize_point=False)
        rows.append(
            [
                case.name,
                "",
                "point_slopes",
                repr([tuple(round(x, 4) for x in s) for s in span.slopes_a[:3]]),
            ]
        )
        rows.append(
            [
                case.name,
                "",
                "neighbor_slopes",
                repr([tuple(round(x, 4) for x in s) for s in span.b.end_slopes[:3]]),
            ]
        )
        pieces = []
        grid = np.linspace(0, 1, 41)
        for k in QUARTER:
            poles, weights = span.patch(k)
            gap = max(
                float(np.linalg.norm(pt.patch_value(poles, weights, u, f) - span.formula(k, f, u)))
                for u in grid
                for f in grid
            )
            rows.append([case.name, k, "degree_v", poles.shape[1] - 1])
            rows.append([case.name, k, "formula_gap_m", f"{gap:.3g}"])
            checks = [
                (float(u), float(f), (MM * span.formula(k, float(f), float(u))).tolist())
                for u in np.linspace(0, 1, 11)
                for f in np.linspace(0, 1, 11)
            ]
            pieces.append(
                {
                    "poles": (MM * poles).tolist(),
                    "weights": weights.tolist(),
                    "checks": checks,
                    "curvature_at": [1e-3, 0.5],
                }
            )
        for k in QUARTER[:-1]:
            for u in JOINT_U:
                rows.append(
                    [
                        case.name,
                        f"{k}|{k + 1}",
                        f"joint_deg_reparameterized_u{u:g}",
                        f"{joint_angle_deg(span, k, u):.3g}",
                    ]
                )
                rows.append(
                    [
                        case.name,
                        f"{k}|{k + 1}",
                        f"joint_deg_own_parameter_u{u:g}",
                        f"{joint_angle_deg(own, k, u):.3g}",
                    ]
                )
        payload.append(
            {"name": case.name, "pieces": pieces, "volume_ref_mm3": volume_ref_mm3(span)}
        )
    result = ptf.run({"cases": payload})
    for sent, got in zip(payload, result["cases"], strict=True):
        for k, b in enumerate(got["pieces"]):
            rows.append([sent["name"], k, "freecad_face_valid", b["valid"]])
            rows.append([sent["name"], k, "freecad_degenerate_edges", b["degenerate_edges"]])
            rows.append(
                [sent["name"], k, "freecad_max_deviation_mm", f"{b['max_deviation_mm']:.3g}"]
            )
        for q in ("closed", "free_edges_after_cap", "solid_valid", "volume_mm3"):
            rows.append([sent["name"], "", f"freecad_{q}", got[q]])
        rows.append([sent["name"], "", "volume_ref_mm3", sent["volume_ref_mm3"]])
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml19_point_tip_layout.csv"
    with path.open("w", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["case", "piece", "quantity", "value"])
        out.writerows(rows)
    for r in rows:
        print(*r, sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
