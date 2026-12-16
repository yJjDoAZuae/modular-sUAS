"""What a point station's direction field does to the surface at the point (OQ-DES-OML19).

A span from a point station P to its neighbor N is the decided quintic in the span parameter u
(oml.md section 2.4, step 7): Bezier poles C_P, C_P + D_P / 5, C_P + 2 D_P / 5 + E_P / 20 and their
mirror at N, joined at equal v. At an ordinary station the derivatives are

    D = l (S cos(theta) a + S sin(theta) n),    E = l (-K sin(theta) a + K cos(theta) n),

a the body axis, n the section's true outward normal and l the length scale (section 2.5). At a
point there is no n; the question is what stands in its place, as a function of the neighbor's v.
Three exact fields d(v) are measured:

- "normal":  1, the neighbor's own true outward normal at the joined point;
- "blended": 2, the neighbor's side normals, blended across each corner by the quintic smoothstep
  in the corner's parameter (the same blend the controls take);
- "chord":   3, the direction from the point toward the joined point, scaled so that it is a unit
  vector at each side's midpoint: ((y - y_P) / w_half, (z - z_P) / h_half);
- "ellipse": 4, a differential ellipse built from the point's own side controls. The unit circle is
  divided into the neighbor's pieces in the neighbor's proportions (loft.divided_circle, as the
  loft divides any circle), and its point p(v) is stretched by the side controls: the derivatives'
  parts across the body are (S_right sin(theta_right) p_y, S_bottom sin(theta_bottom) p_z) times l
  and likewise for E with K cos(theta). Their parts along the axis are blended by p_y^2 and p_z^2,
  which sum to 1: l (S_r cos(theta_r) p_y^2 + S_b cos(theta_b) p_z^2) for D and likewise with
  -K sin(theta) for E. That blend, not the quintic, is what makes a blunt tip's curvature by
  direction Euler's form for any four side controls. Equal sides give a circle, so the field is a
  unit vector.

What is measured, on today's 100 mm square with 10 mm corners and on a 100 mm by 60 mm rectangle
with 10 mm corners:

- tip_normal: the surface's unit normal at u = 1e-3 round the whole quarter, as its angle from the
  body axis. A tangent plane at P exists exactly when that angle tends to one value for every v.
- tip_shape: the section of the surface by a plane across the body at a distance x0 behind P, as
  the ratio of its radius toward the corner's middle to its radius toward a side's midpoint. The
  neighbor's own ratio is 1.331 (square) and a circle's is 1.
- limit: the loft from a copy of the neighbor scaled by eps about P's position, with the point's
  controls and its own true normals, against the loft from the point under each field: the largest
  distance between them at equal (u, v), in mm. A field is the limit of a shrinking station exactly
  when that distance tends to zero with eps. limit_circle is the same against a circle of diameter
  eps times the neighbor's width, divided in the neighbor's proportions.
- tip_curvature: on a blunt tip, the surface's two principal curvatures at u = 1e-3 and 1e-4, over
  the straight sides' pieces and over the corner's, in 1/m. The tip has one curvature exactly when
  the pair tends to the same values at every v.
- exact_patch: field 4's exact rational Bezier patch of each piece, built from the pieces' exact
  forms as the loft builds its patches, against the defining formula: its degree in v and the
  largest distance at 41 x 41 parameter points.

Derivatives in u are exact (the Bezier's); derivatives in v are central differences of the pole
rows, which are O(1) functions of v, so the u-scaling near the point is exact. Lengths are in m.
The FreeCAD check of field 4's patches is point_tip_freecad.py and the comparison with OpenVSP is
point_tip_vsp.py. Writes doc/data/oml19_point_tip.csv, anchored to this file.
"""

from __future__ import annotations

import csv
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_TOOLS = _HERE.parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from oml import definition as od  # noqa: E402
from oml import loft  # noqa: E402
from oml import sections as sec  # noqa: E402

_DATA = _HERE.parents[3] / "doc" / "data"

FIELDS = ("normal", "blended", "chord", "ellipse")
#: Samples of each segment's own parameter round the quarter.
PER_SEGMENT = 41
#: Step of the central differences in v.
DV = 1e-5
#: Cut distances behind the point, as fractions of the span's length along the body.
CUTS = (1e-3, 1e-2, 0.1, 0.5)
EPSILONS = (0.1, 0.01, 0.001)
U_GRID = np.linspace(0.0, 1.0, 51)


def smoothstep(t: float) -> float:
    return t * t * t * (10 - 15 * t + 6 * t * t)


@dataclass(frozen=True)
class Controls:
    angle_rad: float
    strength: float
    curvature: float

    def coefficients(self) -> tuple[float, float, float, float]:
        a = self.angle_rad
        s, k = self.strength, self.curvature
        return s * math.cos(a), s * math.sin(a), -k * math.sin(a), k * math.cos(a)


@dataclass(frozen=True)
class Case:
    name: str
    width_m: float
    height_m: float
    gap_m: float  # the neighbor's distance behind the point along the body
    point: tuple[Controls, Controls]  # on the right side, on the bottom side
    neighbor: tuple[Controls, Controls]  # likewise


def section(width_m: float, height_m: float) -> sec.Section:
    rr = od.RoundedRectangle(width_m, height_m, dict.fromkeys(od.Corner, 0.01), 0.0, 0.0, 0.5, True)
    return sec.rounded_rectangle(rr, "neighbor")


def quarter(width_m: float, height_m: float) -> list:
    return list(section(width_m, height_m).segments[:3])


def circle_quarter(width_m: float, height_m: float, diameter_m: float = 2.0) -> list:
    """The first quarter of a circle divided into the neighbor's pieces in its proportions."""
    turns = loft.proportional_side_turns(section(width_m, height_m))
    return list(loft.divided_circle(diameter_m, turns).segments[:3])


def angle_fraction(seg: sec.Segment, t: float) -> float:
    """The fraction of an arc's angle at its rational quadratic's own parameter t, which is the
    parameter the loft uses on an arc (`loft._rational_turn_param` is the inverse); a line's
    parameter is its own."""
    if not isinstance(seg, sec.Arc):
        return t
    h = abs(seg.turn_rad) / 2
    return (h + 2 * math.atan(math.tan(h / 2) * (2 * t - 1))) / (2 * h)


def at(seg: sec.Segment, t: float) -> tuple[np.ndarray, np.ndarray]:
    """A segment's point and true outward normal at the loft's own parameter t."""
    a = angle_fraction(seg, t)
    return seg.point(a), seg.normal(a)


def length_scale(case: Case, eps: float = 0.0) -> float:
    dw = (1 - eps) * case.width_m / 2
    dh = (1 - eps) * case.height_m / 2
    return math.sqrt(case.gap_m**2 + max(dw * dw, dh * dh))


class Span:
    """The span from the point (or a scaled copy of the neighbor) to the neighbor, as pole rows
    that are functions of (segment index, own parameter f)."""

    def __init__(
        self, case: Case, field: str, eps: float | None = None, shrink: str = "copy"
    ) -> None:
        self.case, self.field, self.eps, self.shrink = case, field, eps, shrink
        self.segs = quarter(case.width_m, case.height_m)
        self.circle = circle_quarter(case.width_m, case.height_m)
        self.side_n = (self.segs[0].normal(0.0), self.segs[2].normal(1.0))
        if eps is not None and shrink == "circle":
            d = eps * case.width_m
            dw, dh = (case.width_m - d) / 2, (case.height_m - d) / 2
            self.l_a = math.sqrt(case.gap_m**2 + max(dw * dw, dh * dh))
        else:
            self.l_a = length_scale(case, eps or 0.0)
        self.l_b = length_scale(case)

    def _spread(self, k: int, f: float) -> float:
        return {0: 0.0, 1: smoothstep(f), 2: 1.0}[k]

    def _controls(self, pair: tuple[Controls, Controls], k: int, f: float) -> np.ndarray:
        g = self._spread(k, f)
        a, b = (np.array(c.coefficients()) for c in pair)
        return a if np.array_equal(a, b) else (1 - g) * a + g * b

    def direction(self, k: int, f: float) -> np.ndarray:
        """The field standing in for the normal at the point's end."""
        seg = self.segs[k]
        if self.eps is not None and self.shrink == "circle":
            return at(self.circle[k], f)[0]
        if self.eps is not None or self.field == "normal":
            return at(seg, f)[1]
        if self.field == "blended":
            g = self._spread(k, f)
            return (1 - g) * self.side_n[0] + g * self.side_n[1]
        q = at(seg, f)[0]
        return np.array([q[0] / (self.case.width_m / 2), q[1] / (self.case.height_m / 2)])

    def rows(self, k: int, f: float) -> np.ndarray:
        q, n = at(self.segs[k], f)
        cp, cn, ep, en = self._controls(self.case.point, k, f)
        if self.eps is None:
            pa = np.zeros(3)
        elif self.shrink == "circle":
            pa = np.array([0.0, *(self.eps * self.case.width_m / 2 * at(self.circle[k], f)[0])])
        else:
            pa = np.array([0.0, *(self.eps * q)])
        if self.eps is None and self.field == "ellipse":
            c = at(self.circle[k], f)[0]
            right, bottom = (np.array(x.coefficients()) for x in self.case.point)
            yy, zz = c[0] ** 2, c[1] ** 2
            da = self.l_a * np.array(
                [right[0] * yy + bottom[0] * zz, right[1] * c[0], bottom[1] * c[1]]
            )
            ea = self.l_a * np.array(
                [right[2] * yy + bottom[2] * zz, right[3] * c[0], bottom[3] * c[1]]
            )
        else:
            d = self.direction(k, f)
            da = self.l_a * np.array([cp, *(cn * d)])
            ea = self.l_a * np.array([ep, *(en * d)])
        cpb, cnb, epb, enb = self._controls(self.case.neighbor, k, f)
        pb = np.array([self.case.gap_m, *q])
        db = self.l_b * np.array([cpb, *(cnb * n)])
        eb = self.l_b * np.array([epb, *(enb * n)])
        return np.array(
            [
                pa,
                pa + da / 5,
                pa + 2 * da / 5 + ea / 20,
                pb - 2 * db / 5 + eb / 20,
                pb - db / 5,
                pb,
            ]
        )

    def row_derivatives(self, k: int, f: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        lo, hi = max(f - DV, 0.0), min(f + DV, 1.0)
        mid = (lo + hi) / 2
        h = (hi - lo) / 2
        r0, rm, r1 = self.rows(k, lo), self.rows(k, mid), self.rows(k, hi)
        return rm, (r1 - r0) / (2 * h), (r1 - 2 * rm + r0) / (h * h)


def bernstein(u: float, n: int = 5, order: int = 0) -> np.ndarray:
    """Weights on the rows of the value (order 0) or of its u-derivatives (order 1, 2)."""

    def b(i: int, m: int) -> float:
        if i < 0 or i > m:
            return 0.0
        return math.comb(m, i) * u**i * (1 - u) ** (m - i)

    if order == 0:
        return np.array([b(i, n) for i in range(n + 1)])
    if order == 1:
        return np.array([n * (b(i - 1, n - 1) - b(i, n - 1)) for i in range(n + 1)])
    return np.array(
        [n * (n - 1) * (b(i - 2, n - 2) - 2 * b(i - 1, n - 2) + b(i, n - 2)) for i in range(n + 1)]
    )


def point(span: Span, k: int, f: float, u: float) -> np.ndarray:
    return bernstein(u) @ span.rows(k, f)


def frame(span: Span, k: int, f: float, u: float) -> tuple[np.ndarray, ...]:
    r, rv, rvv = span.row_derivatives(k, f)
    b0, b1, b2 = (bernstein(u, order=o) for o in (0, 1, 2))
    return b1 @ r, b0 @ rv, b2 @ r, b1 @ rv, b0 @ rvv


def unit_normal(span: Span, k: int, f: float, u: float) -> np.ndarray:
    su, sv, *_ = frame(span, k, f, u)
    n = np.cross(su, sv)
    return n / np.linalg.norm(n)


def principal_curvatures(span: Span, k: int, f: float, u: float) -> tuple[float, float]:
    su, sv, suu, suv, svv = frame(span, k, f, u)
    n = np.cross(su, sv)
    n /= np.linalg.norm(n)
    first = np.array([[su @ su, su @ sv], [su @ sv, sv @ sv]])
    second = np.array([[suu @ n, suv @ n], [suv @ n, svv @ n]])
    vals = np.linalg.eigvals(np.linalg.solve(first, second)).real
    lo, hi = sorted(vals)
    return lo, hi


def _spread_poly(k: int, values: tuple[float, float]) -> np.ndarray:
    """A control's coefficient as a polynomial in the piece's own parameter: constant along a side
    piece, the quintic smoothstep across the corner where the sides differ."""
    a, b = values
    if k == 0 or a == b:
        return np.array([a])
    if k == 2:
        return np.array([b])
    return a + (b - a) * loft.QUINTIC_SPREAD


def exact_patch(span: Span, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Field 4's span on piece k as an exact rational Bezier patch, quintic in u: Cartesian poles
    6 x (M + 1) x 3 in m and weights 6 x (M + 1), each piece in its own parameter on both stations.
    Built as `loft.span_patch` builds a patch: each end's homogeneous numerators over its weight,
    crossed with the other end's weight."""
    case = span.case
    seg, arc = span.segs[k], span.circle[k]
    num_p, num_n, w = loft._form(seg)
    num_c, _, wc = loft._form(arc)
    pt, nb = (
        (np.array(c.coefficients()) for c in case.point),
        (np.array(c.coefficients()) for c in case.neighbor),
    )
    (pr, pb), (nr, nbt) = pt, nb
    cpb, cnb, epb, enb = (_spread_poly(k, (nr[i], nbt[i])) for i in range(4))
    prod = loft.bernstein_product
    # The point's terms over the circle's weight squared: p_y^2 and p_z^2 for the parts along the
    # axis, p times the weight for the parts across the body.
    yy, zz = prod(num_c[:, 0], num_c[:, 0]), prod(num_c[:, 1], num_c[:, 1])
    wp = prod(wc, wc)

    def axial(i: int) -> np.ndarray:
        return pr[i] * yy + pb[i] * zz

    def lateral(sy: float, sz: float) -> np.ndarray:
        return np.column_stack([sy * prod(num_c[:, 0], wc), sz * prod(num_c[:, 1], wc)])

    def vec(axial: np.ndarray, across: np.ndarray) -> np.ndarray:
        deg = max(len(axial), len(across)) - 1
        return np.column_stack([loft.elevate(axial[:, None], deg), loft.elevate(across, deg)])

    ca = np.zeros((len(wp), 3))
    da = span.l_a * vec(axial(0), lateral(pr[1], pb[1]))
    ea = span.l_a * vec(axial(2), lateral(pr[3], pb[3]))
    deg_p = max(len(num_p), len(w)) - 1
    cb = np.column_stack(
        [loft.elevate((case.gap_m * w)[:, None], deg_p), loft.elevate(num_p, deg_p)]
    )
    db = span.l_b * vec(prod(cpb, w), prod(cnb, num_n))
    eb = span.l_b * vec(prod(epb, w), prod(enb, num_n))
    ca, da, ea = (prod(x, w) for x in (ca, da, ea))
    cb, db, eb = (prod(x, wp) for x in (cb, db, eb))
    den = prod(wp, w)
    deg = max(len(x) - 1 for x in (ca, da, ea, cb, db, eb, den))
    ca, da, ea, cb, db, eb = (loft.elevate(x, deg) for x in (ca, da, ea, cb, db, eb))
    den = loft.elevate(den[:, None], deg)[:, 0]
    rows = [ca, ca + da / 5, ca + 2 * da / 5 + ea / 20, cb - 2 * db / 5 + eb / 20, cb - db / 5, cb]
    return np.array([r / den[:, None] for r in rows]), np.tile(den, (6, 1))


def patch_value(poles: np.ndarray, weights: np.ndarray, u: float, f: float) -> np.ndarray:
    bu = bernstein(u)
    bf = bernstein(f, poles.shape[1] - 1)
    hom = np.einsum("i,j,ijk->k", bu, bf, poles * weights[:, :, None])
    return hom / np.einsum("i,j,ij->", bu, bf, weights)


def samples() -> list[tuple[int, float]]:
    return [(k, float(f)) for k in range(3) for f in np.linspace(0, 1, PER_SEGMENT)]


def cut_radius(span: Span, k: int, f: float, x0: float) -> float:
    """The distance from the body axis at which the plane x = x0 meets the line of constant v."""
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if point(span, k, f, mid)[0] < x0:
            lo = mid
        else:
            hi = mid
    return float(np.linalg.norm(point(span, k, f, (lo + hi) / 2)[1:]))


def cut_section(span: Span, x0: float) -> list[np.ndarray]:
    """The section by the plane x = x0, as (y, z) points round the quarter."""
    out = []
    for k, f in samples():
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if point(span, k, f, mid)[0] < x0:
                lo = mid
            else:
                hi = mid
        out.append(point(span, k, f, (lo + hi) / 2)[1:])
    return out


BLUNT_TIP = Controls(math.radians(90.0), 1.0, -1.0)
ALONG = (Controls(math.radians(0.0), 1.0, 0.0),) * 2


def flat(strength: float) -> Controls:
    return Controls(math.radians(90.0), strength, 0.0)


CASES = (
    Case(
        "pointed square",
        0.1,
        0.1,
        0.1,
        (Controls(math.radians(30.0), 1.0, 0.0),) * 2,
        (Controls(math.radians(10.0), 1.0, 0.0),) * 2,
    ),
    Case("blunt square", 0.1, 0.1, 0.05, (BLUNT_TIP,) * 2, ALONG),
    Case("blunt rectangle", 0.1, 0.06, 0.05, (BLUNT_TIP,) * 2, ALONG),
    Case(
        "blunt rectangle, elliptical tip",
        0.1,
        0.06,
        0.05,
        (BLUNT_TIP, Controls(math.radians(90.0), 0.6, -1.0)),
        ALONG,
    ),
    Case(
        "blunt square, sides' curvature differ",
        0.1,
        0.1,
        0.05,
        (BLUNT_TIP, Controls(math.radians(90.0), 1.0, -2.0)),
        ALONG,
    ),
)
#: Today's flat end caps on a rounded rectangle, with their own controls (nose.toml, tail.toml);
#: the tail's aft cap's quarters toward its bottom and toward its top are both measured.
CAPS = (
    Case("nose aft cap", 0.1, 0.1, 0.0, (flat(1.0),) * 2, (flat(1.0),) * 2),
    Case("tail front cap", 0.1, 0.1, 0.0, (flat(0.75),) * 2, (flat(1.5),) * 2),
    Case(
        "tail aft cap, right to bottom", 0.03, 0.06, 0.0, (flat(0.75),) * 2, (flat(3.0), flat(1.25))
    ),
    Case("tail aft cap, right to top", 0.03, 0.06, 0.0, (flat(0.75),) * 2, (flat(3.0), flat(0.75))),
)


def fold(span: Span, k: int, f: float, u: float) -> float:
    """The sine of the angle from the patch's u-direction to its v-direction, signed about the
    body axis: negative where the cap's parameterization folds over itself."""
    su, sv, *_ = frame(span, k, f, u)
    return float(np.cross(su, sv)[0] / (np.linalg.norm(su) * np.linalg.norm(sv)))


def measure(write: Callable[[dict], None]) -> None:
    for case in CAPS:
        for field in FIELDS:
            span = Span(case, field)
            sines = [fold(span, k, f, u) for k, f in samples() for u in U_GRID[1:]]
            for label, value in (("min", min(sines)), ("max", max(sines))):
                write(
                    {
                        "case": case.name,
                        "field": field,
                        "quantity": f"cap_fold_sine_{label}",
                        "at": U_GRID[1],
                        "value": value,
                    }
                )
    for case in CASES:
        for field in FIELDS:
            span = Span(case, field)
            angles = [
                math.degrees(math.acos(min(1.0, abs(unit_normal(span, k, f, 1e-3)[0]))))
                for k, f in samples()
            ]
            write(
                {
                    "case": case.name,
                    "field": field,
                    "quantity": "tip_normal_deg_min",
                    "at": 1e-3,
                    "value": min(angles),
                }
            )
            write(
                {
                    "case": case.name,
                    "field": field,
                    "quantity": "tip_normal_deg_max",
                    "at": 1e-3,
                    "value": max(angles),
                }
            )
            for frac in CUTS:
                x0 = frac * case.gap_m
                r_side = cut_radius(span, 0, 0.0, x0)
                r_mid = cut_radius(span, 1, 0.5, x0)
                write(
                    {
                        "case": case.name,
                        "field": field,
                        "quantity": "tip_shape_ratio",
                        "at": frac,
                        "value": r_mid / r_side,
                    }
                )
            for shrink in ("copy", "circle"):
                if shrink == "circle" and case.width_m != case.height_m:
                    continue
                for eps in EPSILONS:
                    shrunk = Span(case, field, eps, shrink)
                    gap = max(
                        float(np.linalg.norm(point(span, k, f, u) - point(shrunk, k, f, u)))
                        for k, f in samples()[::4]
                        for u in U_GRID
                    )
                    name = "limit_gap_mm" if shrink == "copy" else "limit_circle_gap_mm"
                    write(
                        {
                            "case": case.name,
                            "field": field,
                            "quantity": name,
                            "at": eps,
                            "value": 1000 * gap,
                        }
                    )
            if case.point[0].angle_rad == math.radians(90.0):
                for u in (1e-3, 1e-4):
                    for where, ks in (("side", (0, 2)), ("corner", (1,))):
                        kk = [
                            principal_curvatures(span, k, f, u)
                            for k, f in samples()
                            if k in ks and 0.02 <= f <= 0.98
                        ]
                        for i, label in enumerate(("kappa_min", "kappa_max")):
                            vals = [c[i] for c in kk]
                            for end, value in (("lo", min(vals)), ("hi", max(vals))):
                                write(
                                    {
                                        "case": case.name,
                                        "field": field,
                                        "quantity": f"tip_{label}_{end}_{where}",
                                        "at": u,
                                        "value": value,
                                    }
                                )
            if field == "ellipse":
                for k in range(3):
                    poles, weights = exact_patch(span, k)
                    grid = np.linspace(0, 1, 41)
                    gap = max(
                        float(
                            np.linalg.norm(patch_value(poles, weights, u, f) - point(span, k, f, u))
                        )
                        for u in grid
                        for f in grid
                    )
                    for quantity, value in (
                        ("exact_patch_degree_v", poles.shape[1] - 1),
                        ("exact_patch_gap_m", gap),
                    ):
                        write(
                            {
                                "case": case.name,
                                "field": field,
                                "quantity": f"{quantity}_piece{k}",
                                "at": 0,
                                "value": value,
                            }
                        )


def main() -> int:
    _DATA.mkdir(parents=True, exist_ok=True)
    path = _DATA / "oml19_point_tip.csv"
    with path.open("w", newline="") as fh:
        out = csv.DictWriter(fh, ["case", "field", "quantity", "at", "value"])
        out.writeheader()

        def write(row: dict) -> None:
            row["value"] = f"{row['value']:.6g}"
            out.writerow(row)
            print(row)

        measure(write)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
