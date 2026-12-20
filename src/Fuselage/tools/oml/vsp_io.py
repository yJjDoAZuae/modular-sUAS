"""A definition to and from OpenVSP's `.vsp3`, through OpenVSP's own Python API.

The API, not the file's XML, because the XML's section-type labels are stale and have already
produced wrong answers (oml.md section 4). Every parameter this module writes is listed first, as
data, by `station_parms`: the same list sets the model and then checks it, reopened from disk, so
that a value the API silently clamps or ignores is caught rather than shipped (oml.md section 5).

Lengths pass unchanged, since the project fixes OpenVSP's model unit at 1 m; OpenVSP's angles are
in degrees and are converted here, at the file's boundary.
"""

from __future__ import annotations

import math
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

import numpy as np

from oml import definition as od
from oml import equivalence as eq
from oml import loft, naca6, revolved, symmetry
from oml import placement as pl
from oml import sections as sec

#: The component each kind of segment becomes (no kind is a loft), by the name `AddGeom` takes and
#: by the name `GetGeomTypeName` gives back.
VSP_KIND = {
    type(None): "FUSELAGE",
    od.Pod: "POD",
    od.Ellipsoid: "ELLIPSOID",
    od.Cobra: "COBRA",
    od.Revolved: "BODYOFREVOLUTION",
}
VSP_KIND_NAME = {
    type(None): "Fuselage",
    od.Pod: "Pod",
    od.Ellipsoid: "Ellipsoid",
    od.Cobra: "Cobra",
    od.Revolved: "BodyOfRevolution",
}

#: A stack's component: a loft whose sections are each placed from the one before (oml.md section
#: 3.11), and how OpenVSP ends the chain (`StackGeom.cpp`'s `STACK_FREE` and `STACK_LOOP`).
STACK = "STACK"
STACK_NAME = "Stack"
STACK_RELATIVE = 1.0  # `vsp.REL`: placed by its offsets, not by where it ends up
ORDER_POLICY = {od.StackPolicy.FREE: 0, od.StackPolicy.LOOP: 1}
#: A stack's section's offset from the one before, in meters, and any section's turns, in degrees:
#: a stack's from the one before, a fuselage's about its center.
DELTA_PARMS = ("XDelta", "YDelta", "ZDelta")
TURN_PARMS = ("XRotate", "YRotate", "ZRotate")

#: OpenVSP's `Mode` of a body of revolution (`BOR_FLOWTHROUGH`, `BOR_UPPER`, `BOR_LOWER`).
BOR_MODE = {
    od.RevolvedMode.FLOW_THROUGH: 0,
    od.RevolvedMode.UPPER: 1,
    od.RevolvedMode.LOWER: 2,
}

#: The file type each definition section becomes, by the name of OpenVSP's constant.
VSP_TYPE = {
    od.Point: "XS_POINT",
    od.Circle: "XS_CIRCLE",
    od.Ellipse: "XS_ELLIPSE",
    od.SuperEllipse: "XS_SUPER_ELLIPSE",
    od.RoundedRectangle: "XS_ROUNDED_RECTANGLE",
    od.Polygon: "XS_EDIT_CURVE",
    od.HermiteSpline: "XS_EDIT_CURVE",
    od.BezierSpline: "XS_EDIT_CURVE",
    od.Naca4Digit: "XS_FOUR_SERIES",
    od.Naca4DigitModified: "XS_FOUR_DIGIT_MOD",
    od.Naca5Digit: "XS_FIVE_DIGIT",
    od.Naca5DigitModified: "XS_FIVE_DIGIT_MOD",
    od.Naca16Series: "XS_ONE_SIX_SERIES",
    od.Naca6Series: "XS_SIX_SERIES",
    od.Cst: "XS_CST_AIRFOIL",
    od.KarmanTrefftz: "XS_VKT_AIRFOIL",
    od.Biconvex: "XS_BICONVEX",
    od.Wedge: "XS_WEDGE",
}

#: The `CurveType` of the `EDIT_CURVE` each free-form section is written as: OpenVSP's LINEAR,
#: PCHIP and CEDIT. The import reads an `EDIT_CURVE` back as the type its curve type names.
CURVE_TYPE = {od.Polygon: 0, od.HermiteSpline: 1, od.BezierSpline: 2}

#: OpenVSP's `SYM_NONE` for an edit curve: every point is the designer's, none mirrored.
EDIT_SYMMETRY_NONE = 0
#: and `SYM_RL`: the left half mirrors the right. An edit curve has no top-to-bottom setting
#: (its upper limit is `SYM_RL`, OpenVSP 3.50.5).
EDIT_SYMMETRY_LEFT_RIGHT = 1

#: OpenVSP's names for the rounded rectangle's corner radii. The unsuffixed one is the top right,
#: measured 2026-12-02 by evaluating a section built with four different radii.
RADIUS_PARM = {
    od.Corner.TOP_RIGHT: "RoundRectXSec_Radius",
    od.Corner.BOTTOM_RIGHT: "RoundRectXSec_RadiusBR",
    od.Corner.BOTTOM_LEFT: "RoundRectXSec_RadiusBL",
    od.Corner.TOP_LEFT: "RoundRectXSec_RadiusTL",
}

#: OpenVSP's names for the superellipse's parameters, by the definition's fields.
SUPER_PARMS = {
    "width_m": "Super_Width",
    "height_m": "Super_Height",
    "y_power": "Super_M",
    "z_power": "Super_N",
    "lower_y_power": "Super_M_bot",
    "lower_z_power": "Super_N_bot",
    "widest_height": "Super_MaxWidthLoc",
}

#: OpenVSP's prefix for each side's controls, and its L and R for each direction.
SIDE_PREFIX = {
    od.Side.RIGHT: "Right",
    od.Side.BOTTOM: "Bottom",
    od.Side.LEFT: "Left",
    od.Side.TOP: "Top",
}
LR = {od.Direction.PREVIOUS: "L", od.Direction.NEXT: "R"}
#: The left and right ties OpenVSP turns on, whatever is written, at each continuity: C1 needs the
#: two sides' angle, slew and strength equal, C2 their curvature too (measured 2026-12-08). It holds
#: each tie off where the control it ties is blank, the slew and strength following the angle
#: (measured 2026-12-18; `_held_ties`). The definition already requires those controls equal there
#: (oml_definition.md), so writing the ties on loses nothing, and the export's read-back holds.
TIED_BY_CONTINUITY = {
    0: (),
    1: ("AngleEq", "SlewEq", "StrengthEq"),
    2: ("AngleEq", "SlewEq", "StrengthEq", "CurveEq"),
}

_LR, _TB = od.StationSymmetry.LEFT_RIGHT, od.StationSymmetry.TOP_BOTTOM
#: OpenVSP's setting tying a rounded rectangle's four corner radii (`SYM_NONE`, `SYM_RL`, `SYM_TB`,
#: `SYM_ALL`), by the symmetries of the section it stands for.
RADIUS_SYMMETRY: dict[frozenset[od.StationSymmetry], int] = {
    frozenset(): 0,
    frozenset({_LR}): 1,
    frozenset({_TB}): 2,
    frozenset({_LR, _TB}): 3,
}

#: A fuselage's end-cap parameters, at its first station (`CapUMin...`) and its last
#: (`CapUMax...`), in OpenVSP's `EndCap` group (oml.md section 2.3).
CAP_PREFIX = {0: "CapUMin", -1: "CapUMax"}
#: OpenVSP's round, extended end caps (`ROUND_EXT_END_CAP_NONE` ... `_BOTH`), which the definition
#: does not hold, since their construction was not characterized (oml.md section 3.8).
ROUND_EXT_OPTIONS = (6, 7, 8, 9)
CLOSURE_OF_OPTION = {v: k for k, v in od.CLOSURE_OPTION.items()}

#: The parameter group a body of revolution's section is in.
XSEC_CURVE = "XSecCurve"
#: A CST airfoil's coefficients are each in their surface's own group instead.
COEFFICIENT_GROUP = {"Au_": "UpperCoeff", "Al_": "LowerCoeff"}

#: How closely a value read back from a reopened file must match the one written. The file stores
#: doubles as decimal text, so it round-trips them to about 1e-15 relative; this is far above that
#: and far below any value's own size.
READBACK_TOL = 1e-12


def _side_parms(prefix: str, controls: od.SideControls) -> dict[str, float]:
    """One side's controls toward one neighbor, as OpenVSP's parameters and set flags."""
    angle_set = controls.angle_rad is not None
    out = {
        f"{prefix}AngleSet": float(angle_set),
        f"{prefix}StrengthSet": float(angle_set),
        f"{prefix}SlewSet": float(angle_set),
        f"{prefix}CurveSet": float(controls.curvature is not None),
    }
    if controls.angle_rad is not None:
        out[f"{prefix}Angle"] = math.degrees(controls.angle_rad)
        out[f"{prefix}Strength"] = (
            od.DEFAULT_STRENGTH if controls.strength is None else controls.strength
        )
        out[f"{prefix}Slew"] = math.degrees(controls.slew_rad or 0.0)
    if controls.curvature is not None:
        out[f"{prefix}Curve"] = controls.curvature
    return out


def _halves_meet_at_points(t: Sequence[float]) -> bool:
    """Whether a free-form section has points at its bottom and top, where its left half meets its
    right, t = 1 and 3. Given OpenVSP's left-to-right edit-curve symmetry without them, it adds them, which moves
    a curve through its points: 4 mm on a Hermite spline 100 mm wide (OpenVSP 3.50.5)."""
    return all(any(abs(v - half) < symmetry.SAME_T for v in t) for half in (1, 3))


def _section_parms(station: od.Station, cell: symmetry.Cell) -> dict[str, float]:
    tied = frozenset(od.given_by_planes(cell))
    s = station.section
    if isinstance(s, od.Point):
        return {}
    if isinstance(s, od.Circle):
        return {"Circle_Diameter": s.diameter_m}
    if isinstance(s, od.Ellipse):
        return {"Ellipse_Width": s.width_m, "Ellipse_Height": s.height_m}
    if isinstance(s, od.SuperEllipse):
        return {parm: getattr(s, field) for field, parm in SUPER_PARMS.items()} | {
            # On, it has OpenVSP copy the upper half's exponents to the lower.
            "Super_TopBotSym": float(_TB in tied),
        }
    if isinstance(s, od.RoundedRectangle):
        out = {
            "RoundedRect_Width": s.width_m,
            "RoundedRect_Height": s.height_m,
            "RoundedRect_RadiusSymmetryType": float(RADIUS_SYMMETRY[tied]),
            "RoundRect_Skew": s.skew,
            "RoundRect_VSkew": s.vskew,
            "RoundRect_Keystone": s.keystone,
            "RoundRectXSec_KeyCorner": float(s.key_corner),
        }
        out.update({RADIUS_PARM[c]: r for c, r in s.corner_radius_m.items()})
        return out
    if isinstance(s, od.FreeForm):
        return {
            "Width": s.width_m,
            "Height": s.height_m,
            "SymType": float(
                EDIT_SYMMETRY_LEFT_RIGHT
                if _LR in tied and _halves_meet_at_points(s.t)
                else EDIT_SYMMETRY_NONE
            ),
            "CloseFlag": 1.0,
            "CurveType": float(CURVE_TYPE[type(s)]),
        }
    if isinstance(s, od.Airfoil):
        return _airfoil_parms(s)
    raise ValueError(
        f"station {station.name!r}: a {od.TYPE_NAMES[type(s)]} section cannot be exported yet"
    )


#: OpenVSP's names for the airfoils' parameters, by the definition's fields. A CST's coefficients and
#: a wedge's corners, which are not one parameter each, are apart.
AIRFOIL_PARMS = {
    "chord_m": "Chord",
    "thickness": "ThickChord",
    "thickness_position": "ThickLoc",
    "leading_edge_index": "LERadIndx",
    "sharp_trailing_edge": "SharpTEFlag",
    "upper_position": "ThickLoc",
    "lower_position": "ThickLocLow",
    "upper_flat": "FlatUp",
    "lower_flat": "FlatLow",
    "mean_height": "ZCamber",
    "inverted": "Invert",
    "lift_coefficient": "IdealCl",
    "camber": "Camber",
    "camber_position": "CamberLoc",
    "epsilon": "Epsilon",
    "kappa": "Kappa",
}


def _airfoil_parms(s: od.Airfoil) -> dict[str, float]:
    """The airfoil's parameters, its switches first: OpenVSP copies one value to another by them on
    update, the upper surface's to a wedge's lower one and a CST's first coefficient."""
    out: dict[str, float] = {}
    if isinstance(s, od.Naca4Digit | od.Naca4DigitModified):
        out["CamberInputFlag"] = 0.0
    if isinstance(s, od.Wedge):
        out["SymmThick"] = 0.0
    if isinstance(s, od.Cst):
        out["ContLERad"] = 0.0
    for field in type(s).__dataclass_fields__:
        if field in AIRFOIL_PARMS and getattr(s, field) is not None:
            out[AIRFOIL_PARMS[field]] = float(getattr(s, field))
    if isinstance(s, od.Cst):
        out |= {"UpDegree": float(len(s.upper) - 1), "LowDegree": float(len(s.lower) - 1)}
        out |= {f"Au_{i}": a for i, a in enumerate(s.upper)}
        out |= {f"Al_{i}": a for i, a in enumerate(s.lower)}
    if isinstance(s, od.KarmanTrefftz):
        out["Tau"] = math.degrees(s.trailing_edge_angle_rad)
    if isinstance(s, od.Naca6Series):
        out["Series"] = float(od.SIX_SERIES.index(s.series))
        # a 6A series holds a = 0.8 whatever it is given
        out["A"] = naca6.MODIFIED_LINE_A if s.uniform_load_to is None else s.uniform_load_to
    if isinstance(s, od.Wedge):
        u = [t / od.T_PERIOD for t in s.corner_t]
        front = 1 if s.lower_flat else 0
        out |= {"UForeLow": u[front], "UForeUp": u[front + 1]}
        if s.lower_flat:
            out["DuLow"] = u[front] - u[0]
        if s.upper_flat:
            out["DuUp"] = u[-1] - u[front + 1]
    return out


def edit_points(ec: od.FreeForm) -> tuple[list[float], list[tuple[float, float]]]:
    """A free-form section's points as OpenVSP's `EDIT_CURVE` API takes them: every point's
    U = t/4, handles too, and the first point repeated at U = 1 to close the curve. A Bezier
    spline's handles are given U a third of the way along their segment, where OpenVSP keeps them."""
    period = od.T_PERIOD
    if isinstance(ec, od.BezierSpline):
        knots = [*ec.t, period]
        u = []
        for i in range(len(ec.t)):
            dt = knots[i + 1] - knots[i]
            u += [knots[i], knots[i] + dt / 3, knots[i] + 2 * dt / 3]
    else:
        u = list(ec.t)
    return [t / period for t in u] + [1.0], [*ec.points, ec.points[0]]


#: The farthest point of one curve from another along a cubic piece is found from this many evenly
#: spaced points, then refined by golden-section steps in the grid cell either side of the largest
#: until the bracket is this fraction of the piece's parameter. Each point's distance is exact.
FARTHEST_GRID_POINTS = 33
FARTHEST_BRACKET = 1e-9
#: The golden section's step, the fraction of a bracket each refinement keeps.
GOLDEN_SECTION = (math.sqrt(5.0) - 1.0) / 2.0

#: The most cubics the export splits one arc or transition into before refusing it: far more than
#: the tolerance needs on any section the reader allows (one to two on today's spiral test section).
MAX_CUBICS_PER_SEGMENT = 64


def _derivative(seg: sec.Segment, fraction: float) -> np.ndarray:
    """The segment's derivative with respect to its own parameter, exactly."""
    if isinstance(seg, sec.Line):
        return seg.end - seg.start
    if isinstance(seg, sec.Arc):
        return seg.tangent(fraction) * seg.radius_m * abs(seg.turn_rad)
    if isinstance(seg, sec.PHQuintic):
        return seg._d(fraction, 1)
    raise TypeError(f"a spiral section has no {type(seg).__name__} segment")


def _bezier(points: Sequence[np.ndarray]) -> list[np.polynomial.Polynomial]:
    """The Bezier curve of `points` as one polynomial in its parameter per coordinate, exactly."""
    n = len(points) - 1
    t = np.polynomial.Polynomial([0.0, 1.0])
    basis = [math.comb(n, i) * t**i * (1 - t) ** (n - i) for i in range(n + 1)]
    return [sum(b * float(q[k]) for b, q in zip(basis, points, strict=True)) for k in range(2)]


def _peak(f: np.polynomial.Polynomial) -> float:
    """The largest value of the polynomial `f` over [0, 1]: at an end or at a root of its
    derivative there, found exactly as roots of a polynomial."""
    roots = f.deriv().roots() if f.degree() > 0 else np.array([])
    ts = [0.0, 1.0] + [float(r.real) for r in roots if abs(r.imag) < 1e-12 and 0.0 < r.real < 1.0]
    return max(float(f(t)) for t in ts)


def _cubic(seg: sec.Segment, a: float, b: float) -> list[np.ndarray]:
    """The cubic the export writes for the part of `seg` from fraction `a` to `b`: an arc's the
    standard cubic arc, with handles (4/3) tan(delta/4) R along the end tangents, the best cubic of a
    circular arc and the one OpenVSP builds its own from; any other's the cubic Hermite interpolant
    of its ends' points and derivatives."""
    p0, p3 = seg.point(a), seg.point(b)
    if isinstance(seg, sec.Arc):
        handle = 4.0 / 3.0 * math.tan(abs(seg.turn_rad) * (b - a) / 4.0) * seg.radius_m
        return [p0, p0 + handle * seg.tangent(a), p3 - handle * seg.tangent(b), p3]
    return [
        p0,
        p0 + (b - a) / 3.0 * _derivative(seg, a),
        p3 - (b - a) / 3.0 * _derivative(seg, b),
        p3,
    ]


def _distance_m(curve: list[np.polynomial.Polynomial], p: np.ndarray) -> float:
    """The distance from `p` to the polynomial curve over [0, 1], exactly: the least of the squared
    distance, a polynomial, at an end or a root of its derivative."""
    x, y = curve
    f = (x - float(p[0])) ** 2 + (y - float(p[1])) ** 2
    return math.sqrt(max(-_peak(-f), 0.0))


def _farthest_m(a: list[np.polynomial.Polynomial], b: list[np.polynomial.Polynomial]) -> float:
    """How far curve `a` strays from curve `b`: the largest over `a`'s points of the distance to
    `b`, each distance exact, the largest found on a grid and refined by golden section."""

    def at(t: float) -> float:
        return _distance_m(b, np.array([a[0](t), a[1](t)]))

    grid = np.arange(FARTHEST_GRID_POINTS) / (FARTHEST_GRID_POINTS - 1)
    values = [at(float(t)) for t in grid]
    k = int(np.argmax(values))
    lo, hi = float(grid[max(k - 1, 0)]), float(grid[min(k + 1, len(grid) - 1)])
    while hi - lo > FARTHEST_BRACKET:
        m1, m2 = hi - GOLDEN_SECTION * (hi - lo), lo + GOLDEN_SECTION * (hi - lo)
        if at(m1) < at(m2):
            lo = m1
        else:
            hi = m2
    return max(max(values), at(0.5 * (lo + hi)))


def _cubic_error_m(seg: sec.Segment, a: float, b: float) -> float:
    """How far the export's cubic for the part of `seg` from `a` to `b` lies from it, in m, both
    ways, as the equivalence check measures a station both ways (oml.md section 6). For an arc,
    exactly: the largest of the cubic's distance from the circle, | |C(t) - c| - R |, at the
    extremes of |C(t) - c|^2, a polynomial. For a transition, the farthest either curve strays from
    the other (`_farthest_m`)."""
    cubic = _bezier(_cubic(seg, a, b))
    if isinstance(seg, sec.Arc):
        x, y = cubic
        cx, cy = (float(c) for c in seg.center)
        r2 = (x - cx) ** 2 + (y - cy) ** 2
        far = math.sqrt(max(_peak(r2), 0.0)) - seg.radius_m
        near = seg.radius_m - math.sqrt(max(-_peak(-r2), 0.0))
        return max(far, near, 0.0)
    if isinstance(seg, sec.PHQuintic):
        sub = np.polynomial.Polynomial([a, b - a])
        piece = [q(sub) for q in _bezier(list(seg.poles))]
        return max(_farthest_m(cubic, piece), _farthest_m(piece, cubic))
    raise TypeError(f"a spiral section has no {type(seg).__name__} segment to split")


def _cubic_count(seg: sec.Segment, tol_m: float) -> int:
    """The fewest cubics, at equal steps of the segment's own parameter, that hold it within
    `tol_m` (oml.md section 3.6, "Split for OpenVSP"). A straight half side is one cubic, which holds
    it exactly. Raises ValueError where `MAX_CUBICS_PER_SEGMENT` does not reach the tolerance."""
    if isinstance(seg, sec.Line):
        return 1
    for n in range(1, MAX_CUBICS_PER_SEGMENT + 1):
        if all(_cubic_error_m(seg, k / n, (k + 1) / n) <= tol_m for k in range(n)):
            return n
    raise ValueError(
        f"{MAX_CUBICS_PER_SEGMENT} cubics do not hold a {type(seg).__name__} within {tol_m!r} m"
    )


def spiral_edit_curve(s: od.SpiralRoundedRectangle, station: str, tol_m: float) -> od.BezierSpline:
    """The Bezier spline the export writes, as a cubic `EDIT_CURVE`, for a spiral section, which
    OpenVSP has no type for.

    Each straight half side is one cubic, which holds it exactly. Each transition and arc is split
    into the fewest cubics, at equal steps of its own parameter, that hold it within `tol_m`
    (`_cubic_count`), each passing through the exact curve's points and tangents at its ends, so the
    curve is tangent-continuous at every point, which is marked smooth. Every quarter starts at a side's midpoint, OpenVSP's fixed
    quarter point, and its segments share the quarter's unit of t in proportion to their length.
    Points are fractions of the width along y and of the height along z, as OpenVSP's edit curve
    takes them (oml.md section 3.6).
    """
    section = sec.spiral_rounded_rectangle(s, station)
    # Each quarter begins with the half side leaving a side's midpoint, which is where the section
    # builder starts it; a half side of zero length is dropped after grouping, not before.
    mids = [np.array(p) for p in ((s.width_m / 2, 0.0), (0.0, -s.height_m / 2))]
    mids += [-m for m in mids]
    quarters: list[list[sec.Segment]] = []
    for g in section.segments:
        if isinstance(g, sec.Line) and any(
            np.allclose(g.start, m, rtol=0, atol=1e-15) for m in mids
        ):
            quarters.append([])
        quarters[-1].append(g)
    quarters = [[g for g in quarter if g.length_m > 0.0] for quarter in quarters]
    if len(quarters) != 4:
        raise AssertionError(
            f"station {station!r}: the spiral section has {len(quarters)} quarters"
        )
    points: list[tuple[float, float]] = []
    u: list[float] = []
    for q, quarter in enumerate(quarters):
        total = sum(g.length_m for g in quarter)
        reached = 0.0
        for g in quarter:
            n = _cubic_count(g, tol_m)
            for k in range(n):
                a, b = k / n, (k + 1) / n
                p0, p1, p2, _ = _cubic(g, a, b)
                u.append(q + reached / total + (g.length_m * a) / total)
                for p in (p0, p1, p2):
                    points.append((float(p[0] / s.width_m), float(p[1] / s.height_m)))
            reached += g.length_m
    return od.BezierSpline(s.width_m, s.height_m, tuple(points), tuple(u), (True,) * len(u))


def direction_written(definition: od.Segment) -> od.Segment:
    """The definition with the direction the loft finds set wherever a side sets a curvature and
    leaves its direction blank. OpenVSP reads the angle stored in the blank field there and then
    overwrites it, so that one file gives a new surface each time it is rebuilt; written set, the
    direction holds (oml.md section 5, OQ-DES-OML33)."""
    last = len(definition.stations) - 1
    stations = []
    for k, st in enumerate(definition.stations):
        controls = {d: dict(sides) for d, sides in st.controls.items()}
        for d, sides in st.controls.items():
            if k == (0 if d is od.Direction.PREVIOUS else last):
                continue
            for side, c in sides.items():
                if c.curvature is None or c.angle_rad is not None:
                    continue
                angle, slew, strength = loft.found_direction(definition, k, d, side)
                if strength <= loft.NO_SPEED:
                    raise ValueError(
                        f"{definition.name!r}: station {st.name!r}'s {side.value} side sets a "
                        "curvature and leaves its direction blank, and the loft finds no speed "
                        "there, so there is no direction to write"
                    )
                if abs(slew) <= loft.SAME_PART:
                    slew = 0.0
                controls[d][side] = od.SideControls(angle, strength, slew, c.curvature)
        stations.append(replace(st, controls=controls))
    return replace(definition, stations=tuple(stations))


def _component_names(definition: od.Segment) -> tuple[str, str]:
    """The component a segment becomes, as `AddGeom` and as `GetGeomTypeName` name it."""
    if definition.stack is not None:
        return STACK, STACK_NAME
    return VSP_KIND[type(definition.kind)], VSP_KIND_NAME[type(definition.kind)]


def for_openvsp(definition: od.Segment) -> od.Segment:
    """The definition as OpenVSP receives it: the direction the loft finds set wherever a side sets
    only a curvature (`direction_written`), and each spiral section replaced by its cubic edit
    curve, split finely enough to hold the section within the distance tolerance at the stations
    (oml.md sections 3.6 and 6). Of the kinds without stations only a revolved cross-section has a
    section, and the others go unchanged."""
    kind = definition.kind
    if kind is not None:
        if isinstance(kind, od.Revolved) and isinstance(kind.section, od.SpiralRoundedRectangle):
            tol_m = eq.AT_STATIONS_FRACTION * eq.body_size_m(definition, eq.CHECK_UNIT_SIZE)
            section = spiral_edit_curve(kind.section, definition.name, tol_m)
            return replace(definition, kind=replace(kind, section=section))
        return definition
    definition = direction_written(definition)
    tol_m = eq.AT_STATIONS_FRACTION * eq.body_size_m(definition, eq.CHECK_UNIT_SIZE)
    stations = tuple(
        replace(st, section=spiral_edit_curve(st.section, st.name, tol_m))
        if isinstance(st.section, od.SpiralRoundedRectangle)
        else st
        for st in definition.stations
    )
    return replace(definition, stations=stations)


def body_extent_m(definition: od.Segment) -> tuple[float, float]:
    """Where the body starts along x and its length; OpenVSP places stations as fractions of it.
    A pod, an ellipsoid, a Cobra and a revolved cross-section start at their own origin, the last
    untilted, as OpenVSP measures its length."""
    if isinstance(definition.kind, od.Pod):
        return 0.0, definition.kind.length_m
    if isinstance(definition.kind, od.Ellipsoid):
        return 0.0, 2.0 * definition.kind.radii_m[0]
    if isinstance(definition.kind, od.Cobra):
        return 0.0, definition.kind.nose_x_radius_m + definition.kind.aft_length_m
    if isinstance(definition.kind, od.Revolved):
        return 0.0, revolved.width_m(definition.kind.section)
    x0 = definition.stations[0].x_m
    length = definition.stations[-1].x_m - x0
    if definition.stack is not None:
        return x0, length
    if length <= 0.0:
        raise ValueError(f"{definition.name!r} has no length: every station is at x = {x0!r}")
    return x0, length


def _side_ties(st: od.Station, cell: symmetry.Cell) -> dict[str, float]:
    """OpenVSP's ties of one side's controls to another's, as the body's mirror planes and the
    station's own symmetry make them, so that OpenVSP mirrors a designer's edits (oml.md section
    2.3). `AllSym` gives every side the top's values, its slew too, which a diagonal plane reverses
    from side to side, so it is set only where the four are the same."""
    tied = od.given_by_planes(cell)
    alike = all(len(set(st.controls[d].values())) == 1 for d in od.Direction)
    return {
        "AllSym": float(cell.exchanges and len(tied) == 2 and alike),
        "TBSym": float(_TB in tied),
        "RLSym": float(_LR in tied),
    }


def _held_ties(st: od.Station, side: od.Side) -> tuple[str, ...]:
    """The left and right ties OpenVSP holds on at one side of a station, whatever is written. Both
    directions' controls are equal wherever the continuity ties any, so one of them decides."""
    controls = st.controls[od.Direction.NEXT][side]
    return tuple(
        tie
        for tie in TIED_BY_CONTINUITY[st.continuity]
        if (controls.curvature if tie == "CurveEq" else controls.angle_rad) is not None
    )


def station_parms(definition: od.Segment) -> list[dict[str, float]]:
    """Every cross-section parameter the export sets, per station, in OpenVSP's names and units.

    OpenVSP's first station lofts its one span from its L controls (oml.md section 2.4, step 6),
    so the first station's controls toward the next station are written as its L controls. A
    spiral section is written as its cubic edit curve (`for_openvsp`).
    """
    definition = for_openvsp(definition)
    x0, length = body_extent_m(definition)
    last = len(definition.stations) - 1
    out = []
    for i, st in enumerate(definition.stations):
        cell = od.cell_of(definition.mirror_planes, st.symmetry)
        p = {
            **(_stack_place(definition, i) if definition.stack else _place(st, x0, length)),
            "ContinuityTop": float(st.continuity),
            **_side_ties(st, cell),
        }
        if i > 0:
            if st.points_along is None:
                raise ValueError(f"station {st.name!r} has no points_along for its span")
            p["SectTess_U"] = float(st.points_along)
        p.update(_section_parms(st, cell))
        for side, name in SIDE_PREFIX.items():
            held = _held_ties(st, side)
            for tie in ("AngleEq", "SlewEq", "StrengthEq", "CurveEq"):
                p[f"{name}LR{tie}"] = float(tie in held)
            if i == 0:
                sides = {"L": st.controls[od.Direction.NEXT][side], "R": od.UNSET}
            elif i == last:
                sides = {"L": st.controls[od.Direction.PREVIOUS][side], "R": od.UNSET}
            else:
                sides = {LR[d]: st.controls[d][side] for d in od.Direction}
            for lr, controls in sides.items():
                p.update(_side_parms(name + lr, controls))
        out.append(p)
    return out


def _place(st: od.Station, x0: float, length: float) -> dict[str, float]:
    """A fuselage's station's center, which OpenVSP holds as fractions of the length."""
    return {
        "XLocPercent": (st.x_m - x0) / length,
        "YLocPercent": st.y_m / length,
        "ZLocPercent": st.z_m / length,
        **_turns(st),
    }


def _turns(st: od.Station) -> dict[str, float]:
    return {n: math.degrees(a) for n, a in zip(TURN_PARMS, st.rotation_rad, strict=True)}


def _stack_place(definition: od.Segment, i: int) -> dict[str, float]:
    """A stack's section's offset and turns from the one before. OpenVSP holds the first at the
    origin and places a loop's last itself, so neither is written."""
    st = definition.stations[i]
    closing = definition.stack is od.StackPolicy.LOOP and i == len(definition.stations) - 1
    if st.delta_m is None:
        raise ValueError(f"station {st.name!r} of a stack has no offset")
    if i == 0 or closing:
        return {}
    return {
        "XSAbsRelFlag": STACK_RELATIVE,
        **dict(zip(DELTA_PARMS, st.delta_m, strict=True)),
        **_turns(st),
    }


def cap_parms(definition: od.Segment) -> dict[str, float]:
    """The fuselage's end-cap parameters for each end's closure, in OpenVSP's names."""
    out = {}
    for index, prefix in CAP_PREFIX.items():
        c = definition.stations[index].closure
        out.update(
            {
                f"{prefix}Option": float(od.CLOSURE_OPTION[c.type]),
                f"{prefix}Length": c.length,
                f"{prefix}Offset": c.offset,
                f"{prefix}Strength": c.strength,
                f"{prefix}SweepFlag": float(c.sweep),
            }
        )
    return out


def _set_cap(vsp: ModuleType, geom: str, name: str, value: float) -> None:
    parm = vsp.FindParm(geom, name, "EndCap")
    if not parm:
        raise KeyError(f"OpenVSP has no end-cap parameter {name!r}")
    vsp.SetParmVal(parm, float(value))


def _set(vsp: ModuleType, xsec: str, name: str, value: float) -> None:
    parm = vsp.GetXSecParm(xsec, name)
    if not parm:
        raise KeyError(f"OpenVSP has no cross-section parameter {name!r}")
    vsp.SetParmVal(parm, float(value))


#: OpenVSP's planar copy flags, the bits of `Sym_Planar_Flag` (`SYM_XY`, `SYM_XZ`, `SYM_YZ`),
#: each with the normal of its plane.
PLANAR_COPY: dict[int, tuple[float, float, float]] = {
    1: (0.0, 0.0, 1.0),
    2: (0.0, 1.0, 0.0),
    4: (1.0, 0.0, 0.0),
}
#: OpenVSP's axial copy flags, the values of `Sym_Axial_Flag` (`SYM_ROT_X`, `SYM_ROT_Y`,
#: `SYM_ROT_Z`), each with its axis.
AXIAL_COPY: dict[int, tuple[float, float, float]] = {
    8: (1.0, 0.0, 0.0),
    16: (0.0, 1.0, 0.0),
    32: (0.0, 0.0, 1.0),
}


def copy_parms(definition: od.Segment) -> dict[str, float]:
    """OpenVSP's component symmetry for the segment's copies (oml.md section 5). `Sym_Ancestor` and
    `Sym_Ancestor_Origin_Flag` stay at OpenVSP's defaults, 1 and on, which copy a component with no
    parent about the model's origin (measured 2026-12-16); a child's copies are made about the
    model's origin too, by `Sym_Ancestor` 0, since the definition holds copies in the model's frame
    only (oml.md section 2.1)."""
    copies = definition.copies
    parms = {
        "Sym_Planar_Flag": float(sum(bit for bit, n in PLANAR_COPY.items() if n in copies.planes)),
        "Sym_Axial_Flag": 0.0,
    }
    if copies.axis is not None:
        parms["Sym_Axial_Flag"] = float(next(b for b, a in AXIAL_COPY.items() if a == copies.axis))
        parms["Sym_Rot_N"] = float(copies.axis_count)
    if definition.parent is not None and copies != od.NO_COPIES:
        parms["Sym_Ancestor"] = 0.0
    return parms


def xform_parms(definition: od.Segment, parent_x0_m: float = 0.0) -> dict[str, float]:
    """The component's transform for the segment's placement (oml.md section 2.1), in OpenVSP's
    names and degrees. A fuselage's own frame starts at its first station, so its location is the
    segment's moved by the turned offset of that station, R (x0, 0, 0), and, for a child, less its
    parent's own first station's x, `parent_x0_m`, from which OpenVSP measures it. `Origin` is 0:
    the rotation is about the component's origin."""
    x0, _length = body_extent_m(for_openvsp(definition))
    r = pl.rotation_matrix(definition.rotation_rad)
    location = np.array(definition.location_m) + r @ (x0 * pl.X_AXIS)
    location[0] -= parent_x0_m
    parms = {name: float(v) for name, v in zip(LOCATION_PARMS, location, strict=True)}
    for name, angle in zip(ROTATION_PARMS, definition.rotation_rad, strict=True):
        parms[name] = math.degrees(angle)
    parms["Origin"] = 0.0
    return parms


def design_parms(definition: od.Segment) -> dict[str, float]:
    """The component's own shape parameters, OpenVSP's `Design` group: a fuselage's length, over
    which its stations are placed, a pod's length and fineness ratio, an ellipsoid's radii, a
    Cobra's thirteen parameters, its symmetry flags cleared first so that its lower values hold
    (oml.md section 3.11), or a revolved cross-section's mode and, for a ring, its diameter and tilt,
    which act in no other mode (section 3.9)."""
    if isinstance(definition.kind, od.Revolved):
        k = definition.kind
        out = {"Mode": float(BOR_MODE[k.mode])}
        if k.mode is od.RevolvedMode.FLOW_THROUGH:
            assert k.diameter_m is not None and k.angle_rad is not None  # a ring has both
            out |= {"Diameter": k.diameter_m, "Angle": math.degrees(k.angle_rad)}
        return out
    if isinstance(definition.kind, od.Pod):
        return {"Length": definition.kind.length_m, "FineRatio": definition.kind.fineness_ratio}
    if isinstance(definition.kind, od.Ellipsoid):
        return dict(zip(ELLIPSOID_RADII, definition.kind.radii_m, strict=True))
    if isinstance(definition.kind, od.Cobra):
        parms = dict.fromkeys(COBRA_SYMMETRY_FLAGS, 0.0)
        for field, name in COBRA_PARMS.items():
            parms[name] = getattr(definition.kind, field)
        return parms
    if definition.stack is not None:
        return {"OrderPolicy": float(ORDER_POLICY[definition.stack])}
    return {"Length": body_extent_m(definition)[1]}


def tess_parms(definition: od.Segment) -> dict[str, float]:
    """The component's tessellation, OpenVSP's `Shape` group: points around, and for a kind
    without stations points along the whole body; a fuselage holds those on each station. A body
    of revolution's W runs along its section, so its two counts change places (section 3.9)."""
    if isinstance(definition.kind, od.Revolved):
        assert definition.points_along is not None  # the reader requires it of a kind
        return {
            "Tess_W": float(definition.points_along),
            "Tess_U": float(definition.points_round),
        }
    parms = {"Tess_W": float(definition.points_round)}
    if definition.points_along is not None:
        parms["Tess_U"] = float(definition.points_along)
    return parms


def _section_parm(vsp: ModuleType, geom: str, name: str) -> str:
    """The id of a parameter of a body of revolution's section."""
    return str(vsp.FindParm(geom, name, COEFFICIENT_GROUP.get(name[:3], XSEC_CURVE)))


def revolved_section_parms(kind: od.Revolved, name: str) -> dict[str, float]:
    """A revolved cross-section's parameters in OpenVSP's names. No mirror plane passes through the
    section, so nothing in it is tied."""
    station = od.Station(name, 0.0, 0.0, 0.0, 0, kind.section, {})
    return _section_parms(station, symmetry.cell(()))


def revolved_point_parms(section: od.FreeForm) -> dict[str, float]:
    """A free-form section's points as the parameters OpenVSP keeps them in, which are the only way
    to them on a body of revolution: its edit-curve functions take a fuselage's cross-section."""
    u, points = edit_points(section)
    out: dict[str, float] = {}
    for i, (at, (x, y)) in enumerate(zip(u, points, strict=True)):
        out |= {f"U_{i}": at, f"X_{i}": x, f"Y_{i}": y}
    if isinstance(section, od.BezierSpline):
        out |= {f"G1_{3 * k}": float(smooth) for k, smooth in enumerate(section.smooth)}
    return out


def _set_point_count(vsp: ModuleType, geom: str, count: int) -> None:
    """Give a body of revolution's edit curve `count` points. No function of OpenVSP's does, so the
    open model is written, the count changed in its file, and read back: OpenVSP makes as many
    points as the file says, at places of its own, and keeps every component's id."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "points.vsp3"
        vsp.WriteVSPFile(str(path))
        tree = ET.parse(path)
        counts = [
            found
            for g in tree.iter("Geom")
            if g.findtext("ParmContainer/ID") == geom
            for found in g.findall("XSecCurve/EditCurveXSec/NumPts")
        ]
        if len(counts) != 1:
            raise RuntimeError(f"OpenVSP's file has {len(counts)} point counts for {geom!r}, not 1")
        counts[0].text = str(count)
        tree.write(path, encoding="utf-8", xml_declaration=True)
        vsp.ClearVSPModel()
        vsp.ReadVSPFile(str(path))
    vsp.Update()


def _build_revolved_section(vsp: ModuleType, geom: str, kind: od.Revolved, name: str) -> None:
    """Give the body of revolution its section. An edit curve's type and symmetry come before its
    count, since changing either converts the points there are."""

    def put(parms: dict[str, float]) -> None:
        for parm, value in parms.items():
            vsp.SetParmVal(_section_parm(vsp, geom, parm), value)

    vsp.ChangeBORXSecShape(geom, getattr(vsp, VSP_TYPE[type(kind.section)]))
    vsp.Update()
    parms = revolved_section_parms(kind, name)
    if isinstance(kind.section, od.Cst):
        # makes as many coefficients as each degree has, which setting the degree does not
        put({"ContLERad": parms["ContLERad"]})
        for make, coefficients in (
            (vsp.SetBORUpperCST, kind.section.upper),
            (vsp.SetBORLowerCST, kind.section.lower),
        ):
            make(geom, len(coefficients) - 1, list(coefficients))
        vsp.Update()
    if not isinstance(kind.section, od.FreeForm):
        # twice, since OpenVSP sets some parameters' limits from others' values on update
        for _ in range(2):
            put(parms)
            vsp.Update()
        return
    for parm in ("SymType", "CloseFlag", "CurveType", "Width", "Height"):
        put({parm: parms[parm]})
        vsp.Update()
    points = revolved_point_parms(kind.section)
    count = sum(parm.startswith("U_") for parm in points)
    _set_point_count(vsp, geom, count)
    # Each point's U is held between its neighbors' at the last update, so points far from where
    # they belong arrive over several passes: 67 for 81 points placed at random, never more than
    # there are points (OpenVSP 3.50.5, 2026-12-18). The export's read-back checks that they did.
    for _ in range(count):
        put(points)
        vsp.Update()
        if not any(
            _read_differs(vsp.GetParmVal(_section_parm(vsp, geom, parm)), value)
            for parm, value in points.items()
        ):
            break


def build(
    vsp: ModuleType, definition: od.Segment, parent_geom: str = "", parent_x0_m: float = 0.0
) -> str:
    """Add the definition to the open model as one component, a fuselage or the segment's kind,
    placed as the segment is, as a child of `parent_geom` where it has a parent, and return its
    geometry id.

    A station's position is clamped between its neighbors' last-updated positions, so positions
    are set in order with an update after each; the side ties default to on and copy L over R, so
    they are cleared before the controls are set (oml.md section 2.4).
    """
    definition = for_openvsp(definition)
    _x0, length = body_extent_m(definition)
    geom = vsp.AddGeom(_component_names(definition)[0], parent_geom)
    vsp.SetGeomName(geom, definition.name)
    for name, value in design_parms(definition).items():
        vsp.SetParmVal(geom, name, "Design", value)
    for name, value in xform_parms(definition, parent_x0_m).items():
        vsp.SetParmVal(geom, name, "XForm", value)
    if parent_geom:
        for flag in ATTACH_FLAGS:
            vsp.SetParmVal(geom, flag, "Attach", ATTACH_COMPONENT)
    for name, value in tess_parms(definition).items():
        vsp.SetParmVal(geom, name, "Shape", value)
    for name, value in copy_parms(definition).items():
        vsp.SetParmVal(geom, name, "Sym", value)
    if definition.kind is not None:
        vsp.Update()
        if isinstance(definition.kind, od.Revolved):
            _build_revolved_section(vsp, geom, definition.kind, definition.name)
        return str(geom)
    parms = station_parms(definition)
    surf = vsp.GetXSecSurf(geom, 0)
    count = len(definition.stations)
    while vsp.GetNumXSec(surf) < count:
        vsp.InsertXSec(geom, vsp.GetNumXSec(surf) - 2, vsp.XS_CIRCLE)
    while vsp.GetNumXSec(surf) > count:
        vsp.CutXSec(geom, 1)
    vsp.Update()
    for i, st in enumerate(definition.stations):
        vsp.ChangeXSecShape(surf, i, getattr(vsp, VSP_TYPE[type(st.section)]))
    vsp.Update()
    for i, st in enumerate(definition.stations):
        if isinstance(st.section, od.FreeForm):
            xs = vsp.GetXSec(surf, i)
            for name in ("SymType", "CloseFlag", "CurveType", "Width", "Height"):
                _set(vsp, xs, name, parms[i][name])
            vsp.Update()
            u, pts = edit_points(st.section)
            vsp.SetEditXSecPnts(xs, u, [vsp.vec3d(x, z, 0.0) for x, z in pts], [0.0] * len(u))
            vsp.Update()
            if isinstance(st.section, od.BezierSpline):
                for k, smooth in enumerate(st.section.smooth):
                    _set(vsp, xs, f"G1_{3 * k}", float(smooth))
        if isinstance(st.section, od.Cst):
            # makes as many coefficients as each degree has, which setting the degree does not
            xs = vsp.GetXSec(surf, i)
            _set(vsp, xs, "ContLERad", parms[i]["ContLERad"])
            for make, coefficients in (
                (vsp.SetUpperCST, st.section.upper),
                (vsp.SetLowerCST, st.section.lower),
            ):
                make(xs, len(coefficients) - 1, list(coefficients))
        if isinstance(st.section, od.Airfoil):
            # once here and once with the rest, since OpenVSP sets some parameters' limits from
            # others' values on update
            vsp.Update()
            for name, value in _airfoil_parms(st.section).items():
                _set(vsp, vsp.GetXSec(surf, i), name, value)
    vsp.Update()
    for i, p in enumerate(parms):
        xs = vsp.GetXSec(surf, i)
        for name in ("XLocPercent", "YLocPercent", "ZLocPercent"):
            if name in p:
                _set(vsp, xs, name, p[name])
        vsp.Update()
    for i, p in enumerate(parms):
        xs = vsp.GetXSec(surf, i)
        ties = {k: v for k, v in p.items() if "LR" in k and k.endswith("Eq")}
        for name, value in ties.items():
            _set(vsp, xs, name, value)
        for name, value in p.items():
            if name not in ties:
                _set(vsp, xs, name, value)
    for name, value in cap_parms(definition).items():
        _set_cap(vsp, geom, name, value)
    vsp.Update()
    if definition.stack is od.StackPolicy.LOOP:
        # OpenVSP 3.50.5 scales the section before a loop's last by where the last one was an
        # update ago (2026-12-19: 0.23 m off on a nacelle 1.9 m long). Opening the loop and closing
        # it again leaves the last one in place both times.
        for policy in (od.StackPolicy.FREE, od.StackPolicy.LOOP):
            vsp.SetParmVal(geom, "OrderPolicy", "Design", float(ORDER_POLICY[policy]))
            vsp.Update()
    return str(geom)


def find_geom(vsp: ModuleType, name: str) -> str:
    found = [g for g in vsp.FindGeoms() if vsp.GetGeomName(g) == name]
    if len(found) != 1:
        raise ValueError(f"the model has {len(found)} geometries named {name!r}, not one")
    return str(found[0])


def _read_differs(got: float, wrote: float) -> bool:
    """Whether a value read back differs from the one written by more than rounding: relative to
    the value, or absolute below one unit, so that a written zero is not held to zero exactly."""
    return abs(got - wrote) > READBACK_TOL * max(1.0, abs(wrote))


def readback_errors(
    vsp: ModuleType, geom: str, definition: od.Segment, parent_x0_m: float = 0.0
) -> list[str]:
    """Every parameter of `geom` that differs from what `station_parms` asks for, its placement and
    parent included."""
    errors = []
    for name, value in xform_parms(definition, parent_x0_m).items():
        got = vsp.GetParmVal(geom, name, "XForm")
        if _read_differs(got, value):
            errors.append(f"{name} reads {got!r}, not {value!r}")
    parent_id = vsp.GetGeomParent(geom)
    got_parent = None if parent_id in NO_PARENT else vsp.GetGeomName(parent_id)
    if got_parent != definition.parent:
        errors.append(f"its parent reads {got_parent!r}, not {definition.parent!r}")
    definition = for_openvsp(definition)
    for name, value in copy_parms(definition).items():
        got = vsp.GetParmVal(geom, name, "Sym")
        if got != value:
            errors.append(f"{name}: wrote {value!r}, read {got!r}")
    kind, wrote_kind = vsp.GetGeomTypeName(geom), _component_names(definition)[1]
    if kind != wrote_kind:
        return [f"it is a {kind}, not a {wrote_kind}"]
    for name, value in design_parms(definition).items():
        got = vsp.GetParmVal(geom, name, "Design")
        if _read_differs(got, value):
            errors.append(f"{name} reads {got!r}, not {value!r}")
    for name, value in tess_parms(definition).items():
        got = vsp.GetParmVal(geom, name, "Shape")
        if got != value:
            errors.append(f"{name} reads {got!r}, not {value!r}")
    if isinstance(definition.kind, od.Revolved):
        section = definition.kind.section
        curve = SectionCurve(vsp, geom, True)
        expected_type = getattr(vsp, VSP_TYPE[type(section)])
        if curve.shape() != expected_type:
            return [*errors, f"its section's type reads {curve.shape()}, not {expected_type}"]
        wrote = revolved_section_parms(definition.kind, definition.name)
        if isinstance(section, od.FreeForm):
            wrote |= revolved_point_parms(section)
            if len(curve.points()[0]) != sum(parm.startswith("U_") for parm in wrote):
                return [*errors, f"its section has {len(curve.points()[0])} points"]
        for name, value in wrote.items():
            got = curve.get(name)
            if _read_differs(got, value):
                errors.append(f"its section's {name} reads {got!r}, not {value!r}")
    if definition.kind is not None:
        return errors
    for name, value in cap_parms(definition).items():
        got = vsp.GetParmVal(vsp.FindParm(geom, name, "EndCap"))
        if _read_differs(got, value):
            errors.append(f"{name} reads {got!r}, not {value!r}")
    surf = vsp.GetXSecSurf(geom, 0)
    if vsp.GetNumXSec(surf) != len(definition.stations):
        return [f"{vsp.GetNumXSec(surf)} stations, not {len(definition.stations)}"]
    for i, (st, p) in enumerate(zip(definition.stations, station_parms(definition), strict=True)):
        xs = vsp.GetXSec(surf, i)
        expected_type = getattr(vsp, VSP_TYPE[type(st.section)])
        if vsp.GetXSecShape(xs) != expected_type:
            errors.append(f"station {st.name!r}: type {vsp.GetXSecShape(xs)}, not {expected_type}")
            continue
        for name, value in p.items():
            got = vsp.GetParmVal(vsp.GetXSecParm(xs, name))
            if _read_differs(got, value):
                errors.append(f"station {st.name!r}: {name} reads {got!r}, not {value!r}")
        if isinstance(st.section, od.FreeForm):
            u, pts = edit_points(st.section)
            got_u = list(vsp.GetEditXSecUVec(xs))
            got_pts = [(v.x(), v.y()) for v in vsp.GetEditXSecCtrlVec(xs, True)]
            flat = [c for xy in pts for c in xy] + u
            got = [c for xy in got_pts for c in xy] + got_u
            if len(got) != len(flat) or any(
                _read_differs(a, b) for a, b in zip(got, flat, strict=True)
            ):
                errors.append(f"station {st.name!r}: the edit curve's points did not hold")
    return errors


def export(vsp: ModuleType, definition: od.Definition, path: Path) -> None:
    """Write each segment to a new `.vsp3` as a component of the segment's name, a fuselage of its
    own stations or the segment's kind, then reopen it and check every value (oml.md section 5).

    The model open in `vsp` is cleared. Raises RuntimeError naming every parameter that did not
    survive the write; the file is left in place so that it can be inspected.
    """
    vsp.ClearVSPModel()
    by_name = {sg.name: sg for sg in definition.segments}

    def parent_x0_m(segment: od.Segment) -> float:
        if segment.parent is None:
            return 0.0
        return body_extent_m(for_openvsp(by_name[segment.parent]))[0]

    geoms: dict[str, str] = {}
    pending = list(definition.segments)
    while pending:  # parents before their children; the reader refused a loop
        for segment in pending:
            if segment.parent is None or segment.parent in geoms:
                parent_geom = "" if segment.parent is None else geoms[segment.parent]
                geoms[segment.name] = build(vsp, segment, parent_geom, parent_x0_m(segment))
                pending.remove(segment)
                break
    vsp.WriteVSPFile(str(path))
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(path))
    vsp.Update()
    errors = []
    for segment in definition.segments:
        found = readback_errors(vsp, find_geom(vsp, segment.name), segment, parent_x0_m(segment))
        errors += [f"segment {segment.name!r}: {e}" for e in found]
    if errors:
        raise RuntimeError(f"{path}: the export did not hold its values:\n  " + "\n  ".join(errors))


# ------------------------------------------------------------------------------------- import

#: How far OpenVSP's surface may depart from its own mirror image before a claimed mirror plane is
#: refused. OpenVSP's two sides of today's model agree to about 1e-6 m (oml.md section 1.4); this
#: is ten times that, far below any asymmetry a designer would mean. Not yet tied to the
#: equivalence tolerances of section 6, which are unset.
SYMMETRY_TOL_M = 1e-5

#: The grid OpenVSP's surface is sampled on to check a mirror plane, in its own dimensionless
#: parameters u (along the body, 0 to 1) and w (around it, 0 to 1).
SYMMETRY_U_SAMPLES = 21
SYMMETRY_W_SAMPLES = 32

#: Cross-section placement OpenVSP allows and the definition does not hold (oml_definition.md).
UNSUPPORTED_PLACEMENT = ("Spin",)
#: The same of a stack's section; `VAlign` shifts its curve along its own vertical by a share of
#: its height.
STACK_UNSUPPORTED = ("Spin", "VAlign")

#: A station's own move, turn and scale of its curve in the section's plane, at OpenVSP's defaults.
#: Each moves OpenVSP's surface (by 0.014 to 0.021 m on today's nose, 2026-12-16) and the definition
#: holds none of them (oml.md section 4), so a station that sets one is refused. OpenVSP 3.50.5's
#: fuselage section has no `DeltaZ`.
STATION_CURVE_DEFAULTS = {"DeltaX": 0.0, "DeltaY": 0.0, "Theta": 0.0, "Scale": 1.0, "ShiftLE": 0.0}

#: The kind of component the import reads, as OpenVSP's `GetGeomTypeName` gives it.
FUSELAGE_KIND = VSP_KIND_NAME[type(None)]
#: An ellipsoid's radii along x, y and z, in OpenVSP's `Design` group.
ELLIPSOID_RADII = ("A_Radius", "B_Radius", "C_Radius")
#: A Cobra's parameters in OpenVSP's `Design` group, by the definition's field names
#: (`CobraGeom.cpp`).
COBRA_PARMS = {
    "nose_x_radius_m": "XradN",
    "x_power": "PowX",
    "nose_y_radius_m": "YradN",
    "nose_upper_radius_m": "ZradNU",
    "nose_lower_radius_m": "ZradNL",
    "nose_upper_power": "PowNU",
    "nose_lower_power": "PowNL",
    "aft_length_m": "XlenA",
    "aft_y_radius_m": "YradA",
    "aft_upper_radius_m": "ZradAU",
    "aft_lower_radius_m": "ZradAL",
    "aft_upper_power": "PowAU",
    "aft_lower_power": "PowAL",
}
#: OpenVSP's flags that copy a Cobra's upper radius and exponent to its lower ones on update. The
#: definition holds both, so the export clears them before it sets the lower values.
COBRA_SYMMETRY_FLAGS = ("NoseULSymm", "AftULSymm")

#: The component's transform: its location and its rotations about x, y and z, in OpenVSP's
#: degrees, which the definition holds as the segment's placement (oml.md section 2.1).
LOCATION_PARMS = ("X_Rel_Location", "Y_Rel_Location", "Z_Rel_Location")
ROTATION_PARMS = ("X_Rel_Rotation", "Y_Rel_Rotation", "Z_Rel_Rotation")
#: The attach flags' value that places a child in its parent component's frame, in translation
#: and in rotation alike: the only attachment the definition holds (oml.md section 2.1).
ATTACH_COMPONENT = 1.0
ATTACH_FLAGS = ("Trans_Attach_Flag", "Rots_Attach_Flag")
ZERO = (0.0, 0.0, 0.0)
#: `GetGeomParent`'s answer for a component with no parent.
NO_PARENT = ("", "NONE")


class ModelRefused(ValueError):
    """A model the definition cannot hold, or a mirror plane its surface does not have."""


def _get(vsp: ModuleType, xsec: str, name: str) -> float:
    parm = vsp.GetXSecParm(xsec, name)
    if not parm:
        raise KeyError(f"OpenVSP has no cross-section parameter {name!r}")
    return float(vsp.GetParmVal(parm))


@dataclass(frozen=True, slots=True)
class SectionCurve:
    """One section's curve in the open model: a fuselage's cross-section by its id, or a body of
    revolution's one section, which has none, by the component's."""

    vsp: ModuleType
    id: str
    revolved: bool = False

    def shape(self) -> int:
        vsp = self.vsp
        return int(vsp.GetBORXSecShape(self.id) if self.revolved else vsp.GetXSecShape(self.id))

    def get(self, name: str) -> float:
        if not self.revolved:
            return _get(self.vsp, self.id, name)
        parm = _section_parm(self.vsp, self.id, name)
        if not parm:
            raise KeyError(f"OpenVSP has no section parameter {name!r}")
        return float(self.vsp.GetParmVal(parm))

    def points(self) -> tuple[list[float], list[tuple[float, float]]]:
        """An edit curve's points, each one's U and its place as fractions of the section's width
        and height, the first repeated at the end as OpenVSP closes the curve."""
        vsp = self.vsp
        if not self.revolved:
            places = [(v.x(), v.y()) for v in vsp.GetEditXSecCtrlVec(self.id, True)]
            return list(vsp.GetEditXSecUVec(self.id)), places
        names = {
            vsp.GetParmName(p)
            for p in vsp.GetGeomParmIDs(self.id)
            if vsp.GetParmGroupName(p) == XSEC_CURVE
        }
        count = sum(n.startswith("U_") for n in names)
        return (
            [self.get(f"U_{i}") for i in range(count)],
            [(self.get(f"X_{i}"), self.get(f"Y_{i}")) for i in range(count)],
        )


def _read_side(vsp: ModuleType, xs: str, prefix: str) -> od.SideControls:
    """One side's controls as the definition holds them. An unset control's value is OpenVSP's
    output, not part of the definition (oml.md section 2.4, step 6), so it is not read."""
    angle = strength = slew = curvature = None
    if _get(vsp, xs, f"{prefix}AngleSet"):
        angle = math.radians(_get(vsp, xs, f"{prefix}Angle"))
        strength = _get(vsp, xs, f"{prefix}Strength")
        slew = math.radians(_get(vsp, xs, f"{prefix}Slew"))
    if _get(vsp, xs, f"{prefix}CurveSet"):
        curvature = _get(vsp, xs, f"{prefix}Curve")
    return od.SideControls(angle, strength, slew, curvature)


def _read_section(vsp: ModuleType, curve: SectionCurve, where: str) -> od.Section:
    shape = curve.shape()
    if shape == vsp.XS_POINT:
        return od.Point()
    if shape == vsp.XS_CIRCLE:
        return od.Circle(curve.get("Circle_Diameter"))
    if shape == vsp.XS_ELLIPSE:
        return od.Ellipse(curve.get("Ellipse_Width"), curve.get("Ellipse_Height"))
    if shape == vsp.XS_SUPER_ELLIPSE:
        # Where its halves are tied, OpenVSP has already copied the upper exponents to the lower.
        return od.SuperEllipse(**{field: curve.get(p) for field, p in SUPER_PARMS.items()})
    if shape == vsp.XS_ROUNDED_RECTANGLE:
        return od.RoundedRectangle(
            width_m=curve.get("RoundedRect_Width"),
            height_m=curve.get("RoundedRect_Height"),
            corner_radius_m={c: curve.get(name) for c, name in RADIUS_PARM.items()},
            skew=curve.get("RoundRect_Skew"),
            vskew=curve.get("RoundRect_VSkew"),
            keystone=curve.get("RoundRect_Keystone"),
            key_corner=bool(curve.get("RoundRectXSec_KeyCorner")),
        )
    if shape == vsp.XS_EDIT_CURVE:
        return _read_edit_curve(curve, where)
    airfoil = next(
        (c for c, n in VSP_TYPE.items() if getattr(vsp, n) == shape and issubclass(c, od.Airfoil)),
        None,
    )
    if airfoil is not None:
        return _read_airfoil(curve, airfoil, where)
    names = {getattr(vsp, n): n for n in dir(vsp) if n.startswith("XS_")}
    raise ModelRefused(
        f"{where}: cross-section type {names.get(shape, shape)} is not supported "
        "(oml.md section 3.1)"
    )


def _read_airfoil(curve: SectionCurve, cls: type[od.Airfoil], where: str) -> od.Airfoil:
    held: dict[str, object] = {}
    for field in cls.__dataclass_fields__:
        if field in AIRFOIL_PARMS:
            held[field] = curve.get(AIRFOIL_PARMS[field])
    for field in ("sharp_trailing_edge", "inverted"):
        if field in held:
            held[field] = bool(held[field])
    if "camber_position" in held:
        _check_camber(held, where)
    if cls is od.KarmanTrefftz:
        held["trailing_edge_angle_rad"] = math.radians(curve.get("Tau"))
    if cls is od.Cst:
        for field, degree, name in (("upper", "UpDegree", "Au"), ("lower", "LowDegree", "Al")):
            count = int(curve.get(degree)) + 1
            held[field] = tuple(curve.get(f"{name}_{i}") for i in range(count))
    if cls is od.Naca6Series:
        series = od.SIX_SERIES[int(curve.get("Series"))]
        load = None if series.endswith("A") else curve.get("A")
        # OpenVSP holds no name for a curve; this is the one it draws
        held |= {"series": series, "uniform_load_to": load, "curve": od.Curve.OPENVSP}
    if cls is od.Wedge:
        low, up = curve.get("UForeLow"), curve.get("UForeUp")
        u = [low, up]
        for field in ("lower_flat", "upper_flat"):
            if curve.get(AIRFOIL_PARMS[field]) <= od.WEDGE_MIN_FLAT:
                held[field] = 0.0  # OpenVSP draws no level stretch so short
        if held["lower_flat"]:
            u.insert(0, low - curve.get("DuLow"))
        if held["upper_flat"]:
            u.append(up + curve.get("DuUp"))
        held["corner_t"] = tuple(od.T_PERIOD * v for v in u)
    make: Callable[..., od.Airfoil] = cls
    return make(**held)


def _check_camber(held: dict[str, object], where: str) -> None:
    """Refuse a mean line at the end of OpenVSP's range its equations have no line for, and drop
    the place of one with no height, which OpenVSP holds and does not draw."""
    if not held.get("camber", held.get("lift_coefficient")):
        held["camber_position"] = None
    elif held.get("camber") == od.CAMBER_LIMIT:
        raise ModelRefused(
            f"{where}: Camber is {od.CAMBER_LIMIT}, the end of its range, where OpenVSP draws the "
            "airfoil with no camber; set it just below, or to 0"
        )
    elif "lift_coefficient" in held:
        place = held["camber_position"]
        assert isinstance(place, float)
        if not 0.0 < place < od.FIVE_DIGIT_POSITION_LIMIT:
            raise ModelRefused(
                f"{where}: CamberLoc is {place!r}; a 5-digit mean line is highest between 0 and "
                f"{od.FIVE_DIGIT_POSITION_LIMIT!r} of the chord"
            )


def _read_edit_curve(curve: SectionCurve, where: str) -> od.FreeForm:
    """An `EDIT_CURVE` as the free-form type its curve type names: closed, its points without
    the closing repeat, a Bezier spline's parameter at its anchors only. Corner rounding of
    edit-curve points has no field in the definition, so a curve that uses it is refused rather
    than read without it. OpenVSP's G1 flags are read for a Bezier spline only: the other two
    curve types do not use them."""
    if not curve.get("CloseFlag"):
        raise ModelRefused(f"{where}: an open edit curve is not a closed section")
    cls = {v: k for k, v in CURVE_TYPE.items()}[int(curve.get("CurveType"))]
    # OpenVSP's edit-curve API calls the parameter U and gives it as a fraction of a turn, t / 4
    u, places = curve.points()
    knot_t = [v * od.T_PERIOD for v in u[:-1]]
    pts = places[:-1]
    for i in range(len(pts) + 1):
        if curve.get(f"R_{i}") != 0.0:
            raise ModelRefused(
                f"{where}: edit-curve point {i} has a corner radius, "
                "which the definition does not hold"
            )
    width, height = curve.get("Width"), curve.get("Height")
    if cls is od.BezierSpline:
        anchors = range(0, len(pts), 3)
        knot_t = [knot_t[i] for i in anchors]
        smooth = tuple(bool(curve.get(f"G1_{i}")) for i in anchors)
        return od.BezierSpline(width, height, tuple(pts), tuple(knot_t), smooth)
    if cls is od.Polygon:
        return od.Polygon(width, height, tuple(pts), tuple(knot_t))
    return od.HermiteSpline(width, height, tuple(pts), tuple(knot_t))


#: OpenVSP's component symmetry, which adds copies of the whole body: reflected in a plane
#: (`Sym_Planar_Flag`) or rotated about an axis (`Sym_Axial_Flag`). The definition holds no copy
#: (oml.md section 2.1), so the import refuses one rather than drop it without a word.
def _read_copies(
    vsp: ModuleType, geom: str, name: str, mirror_planes: tuple[od.MirrorPlane, ...]
) -> od.Copies:
    """The component's copies, which must be made in the model's own frame. `Sym_Ancestor` 0
    copies about the model's origin, and so does 1 with `Sym_Ancestor_Origin_Flag` on for a
    component with no parent; with the flag off a copy is made about the component's own origin,
    and one in a YZ plane lands 2 x0 away (measured 2026-12-16; oml.md section 4)."""
    planar = int(vsp.GetParmVal(geom, "Sym_Planar_Flag", "Sym"))
    axial = int(vsp.GetParmVal(geom, "Sym_Axial_Flag", "Sym"))
    if planar == 0 and axial == 0:
        return od.NO_COPIES
    ancestor = int(vsp.GetParmVal(geom, "Sym_Ancestor", "Sym"))
    origin = int(vsp.GetParmVal(geom, "Sym_Ancestor_Origin_Flag", "Sym"))
    parent = vsp.GetGeomParent(geom)
    if not (ancestor == 0 or (ancestor == 1 and origin == 1 and parent in ("", "NONE"))):
        raise ModelRefused(
            f"{name!r}: its copies are made in a frame other than the model's (Sym_Ancestor "
            f"{ancestor}, Sym_Ancestor_Origin_Flag {origin}); the definition holds copies in the "
            "model's own frame only (oml.md section 2.1)"
        )
    planes = tuple(
        sorted((n for bit, n in PLANAR_COPY.items() if planar & bit), key=od.COORDINATE_AXES.index)
    )
    for plane in mirror_planes:
        for n in planes:
            if all(
                abs(abs(a) - abs(b)) <= od.NORMAL_TOL for a, b in zip(plane.normal, n, strict=True)
            ):
                raise ModelRefused(
                    f"{name!r}: it is copied in mirror plane {plane.name!r}; the body meets its "
                    "copy there along a crease, so a copy's plane is never a mirror plane "
                    "(oml.md section 3.2)"
                )
    if axial == 0:
        return od.Copies(planes)
    if axial not in AXIAL_COPY:
        raise ModelRefused(f"{name!r}: Sym_Axial_Flag is {axial}, not one of OpenVSP's axes")
    count = int(vsp.GetParmVal(geom, "Sym_Rot_N", "Sym"))
    return od.Copies(planes, AXIAL_COPY[axial], count)


def _refuse_moved(curve: SectionCurve, where: str) -> None:
    for parm, default in STATION_CURVE_DEFAULTS.items():
        value = curve.get(parm)
        if value != default:
            raise ModelRefused(
                f"{where}: {parm} is {value!r}, not OpenVSP's {default!r}; "
                "the definition holds no move, turn or scale of a section (oml.md section 4)"
            )


def _read_revolved(vsp: ModuleType, geom: str, name: str) -> od.Revolved:
    """A body of revolution as a revolved cross-section (oml.md section 3.9). Its diameter and tilt
    act in the flow-through mode only, so they are read in that mode only."""
    curve = SectionCurve(vsp, geom, True)
    where = f"{name!r}'s section"
    _refuse_moved(curve, where)
    section = _read_section(vsp, curve, where)
    if isinstance(section, od.Point):
        raise ModelRefused(f"{where}: a point has no outline to revolve")
    setting = int(vsp.GetParmVal(geom, "Mode", "Design"))
    mode = next(m for m, v in BOR_MODE.items() if v == setting)
    if mode is not od.RevolvedMode.FLOW_THROUGH:
        return od.Revolved(mode, section)
    return od.Revolved(
        mode,
        section,
        vsp.GetParmVal(geom, "Diameter", "Design"),
        math.radians(vsp.GetParmVal(geom, "Angle", "Design")),
    )


def read_segment(
    vsp: ModuleType, geom: str, mirror_planes: tuple[od.MirrorPlane, ...]
) -> od.Segment:
    """The segment component `geom` in the open model defines, named after it, with the mirror
    planes given: a fuselage or one of the kinds without stations (oml.md sections 3.9 and 3.11).

    Stations are named by index, since OpenVSP's cross-sections carry no names. Every corner's
    spread rule is the quintic, the default, since a `.vsp3` has no field for it. OpenVSP's first
    station lofts from its L controls, so they become its controls toward the next station.
    """
    name = vsp.GetGeomName(geom)
    kind = vsp.GetGeomTypeName(geom)
    readable = (*VSP_KIND_NAME.values(), STACK_NAME)
    if kind not in readable:
        raise ModelRefused(
            f"{name!r} is a {kind}; the import reads {', '.join(readable)} only (oml.md section 4)"
        )
    if vsp.GetParmVal(geom, "Negative_Volume_Flag", "Negative_Volume_Props") != 0.0:
        raise ModelRefused(
            f"{name!r}: Negative_Volume_Flag is set; OpenVSP cuts it from other components as a "
            "void, and the definition holds a solid (oml.md section 4)"
        )
    if vsp.GetParmVal(geom, "Scale", "XForm") != 1.0:
        raise ModelRefused(f"{name!r}: its scale is not 1")
    location, rotation, parent = _read_placement(vsp, geom, name)
    copies = _read_copies(vsp, geom, name, mirror_planes)
    points_w = int(vsp.GetParmVal(geom, "Tess_W", "Shape"))
    if kind not in (FUSELAGE_KIND, STACK_NAME):
        points_u = int(vsp.GetParmVal(geom, "Tess_U", "Shape"))
        # A body of revolution's W runs along its section and its U around the axis.
        around, along = points_w, points_u
        if kind == VSP_KIND_NAME[od.Revolved]:
            around, along = points_u, points_w
        # A pod's and an ellipsoid's end caps leave the surface where it is, since both their ends
        # are points; a Cobra closes its aft end with its own flat face, ending at a point, which
        # no cap option moves (measured 2026-12-17). So none is read.
        return od.Segment(
            name,
            (),
            mirror_planes,
            None,
            around,
            copies,
            False,
            location,
            rotation,
            parent,
            _read_kind(vsp, geom, kind),
            along,
        )
    stack = None
    if kind == STACK_NAME:
        setting = int(vsp.GetParmVal(geom, "OrderPolicy", "Design"))
        stack = next(p for p, v in ORDER_POLICY.items() if v == setting)
    length = 0.0 if stack else vsp.GetParmVal(geom, "Length", "Design")
    surf = vsp.GetXSecSurf(geom, 0)
    count = vsp.GetNumXSec(surf)
    stations: list[od.Station] = []
    at = pl.IDENTITY
    for i in range(count):
        xs = vsp.GetXSec(surf, i)
        station = f"station_{i}"
        for parm in STACK_UNSUPPORTED if stack else UNSUPPORTED_PLACEMENT:
            if _get(vsp, xs, parm) != 0.0:
                raise ModelRefused(
                    f"station {station!r}: {parm} is not 0, which the definition does not hold "
                    "(oml.md section 4)"
                )
        curve = SectionCurve(vsp, xs)
        _refuse_moved(curve, f"station {station!r}")
        if _get(vsp, xs, "Chevron_Type") != 0.0:
            raise ModelRefused(
                f"station {station!r}: it has a chevron, which the definition does not hold "
                "(oml.md section 4)"
            )
        section = _read_section(vsp, curve, f"station {station!r}")
        controls = {d: dict.fromkeys(od.Side, od.UNSET) for d in od.Direction}
        for side, prefix in SIDE_PREFIX.items():
            if i == 0:
                controls[od.Direction.NEXT][side] = _read_side(vsp, xs, prefix + "L")
            elif i == count - 1:
                controls[od.Direction.PREVIOUS][side] = _read_side(vsp, xs, prefix + "L")
            else:
                for d in od.Direction:
                    controls[d][side] = _read_side(vsp, xs, prefix + LR[d])
        continuity = 0 if i in (0, count - 1) else int(_get(vsp, xs, "ContinuityTop"))
        closure = od.OPEN
        if i in (0, count - 1) and not isinstance(section, od.Point):
            closure = _read_closure(vsp, geom, CAP_PREFIX[0 if i == 0 else -1], station)
        if stack:
            closing = stack is od.StackPolicy.LOOP and i == count - 1
            if closing and closure != od.OPEN:
                # OpenVSP caps both coincident ends of a loop, which leaves two bodies' worth of
                # surface in one place; a ring has no end to close.
                raise ModelRefused(
                    f"station {station!r}: a looped stack has an end cap, and its ends are joined"
                )
            delta, turn = (
                od.back_to_first(at) if closing else _read_step(vsp, xs) if i else (ZERO, ZERO)
            )
            x = stations[-1].x_m + math.hypot(*delta) if stations else 0.0
            where = {"x_m": x, "y_m": 0.0, "z_m": 0.0, "delta_m": delta, "rotation_rad": turn}
            at = pl.compose(at, pl.step(delta, turn))
        else:
            where = {
                "x_m": _get(vsp, xs, "XLocPercent") * length,
                "y_m": _get(vsp, xs, "YLocPercent") * length,
                "z_m": _get(vsp, xs, "ZLocPercent") * length,
                "rotation_rad": _read_turns(vsp, xs),
            }
        stations.append(
            od.Station(
                name=station,
                **where,
                continuity=continuity,
                section=section,
                controls=controls,
                closure=closure,
                points_along=None if i == 0 else int(_get(vsp, xs, "SectTess_U")),
            )
        )
    if stack is od.StackPolicy.LOOP and isinstance(stations[0].section, od.Point):
        # The last section would repeat the point, and nothing would be closed.
        raise ModelRefused(f"{name!r}: a looped stack's first section is a point")
    kept = tuple(_flat_ends(stations))
    if stack:
        # A dropped first point leaves the next section at the origin, where the point was.
        kept = (replace(kept[0], delta_m=ZERO, rotation_rad=ZERO), *kept[1:])
    for st in kept:
        refusal = od.off_planes(st, mirror_planes)
        if refusal is not None:
            raise ModelRefused(f"station {st.name!r}: {refusal[0]} {refusal[1]}")
    # A fuselage of circles on its axis with the same controls on all sides is read as round
    # (oml.md section 3.9): the same surface, built by revolving its outline.
    is_round = stack is None and od.round_refusal(kept) is None
    return od.Segment(
        name,
        kept,
        mirror_planes,
        None,
        points_w,
        copies,
        is_round,
        location,
        rotation,
        parent,
        stack=stack,
    )


def _read_step(
    vsp: ModuleType, xs: str
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """A stack's section's offset and turns from the one before. OpenVSP keeps them up to date
    where the section is placed absolutely (`XSAbsRelFlag`), so they are read either way."""
    x, y, z = (_get(vsp, xs, p) for p in DELTA_PARMS)
    return (x, y, z), _read_turns(vsp, xs)


def _read_turns(vsp: ModuleType, xs: str) -> tuple[float, float, float]:
    x, y, z = (math.radians(_get(vsp, xs, p)) for p in TURN_PARMS)
    return x, y, z


def _read_ties(vsp: ModuleType, geom: str) -> dict[str, set[od.StationSymmetry]]:
    """Each station's symmetries as OpenVSP's settings tie them, by the name the import gives the
    station: those every setting OpenVSP has for the section agrees on, its side ties and a rounded
    rectangle's radii, a superellipse's halves or an edit curve's. An edit curve has no top-to-bottom setting, so its
    side ties alone say that one."""
    out = {}
    surf = vsp.GetXSecSurf(geom, 0)
    for i in range(vsp.GetNumXSec(surf)):
        xs = vsp.GetXSec(surf, i)
        tied = {
            s
            for s, parm in ((_LR, "RLSym"), (_TB, "TBSym"))
            if _get(vsp, xs, "AllSym") or _get(vsp, xs, parm)
        }
        shape = vsp.GetXSecShape(xs)
        if shape == vsp.XS_ROUNDED_RECTANGLE:
            setting = int(_get(vsp, xs, "RoundedRect_RadiusSymmetryType"))
            tied &= next(s for s, v in RADIUS_SYMMETRY.items() if v == setting)
        if shape == vsp.XS_SUPER_ELLIPSE and not _get(vsp, xs, "Super_TopBotSym"):
            tied.discard(_TB)
        # Off on an edit curve that could have it on, its setting says the halves are apart.
        if (
            shape == vsp.XS_EDIT_CURVE
            and not _get(vsp, xs, "SymType")
            and _halves_meet_at_points([od.T_PERIOD * u for u in vsp.GetEditXSecUVec(xs)])
        ):
            tied.discard(_LR)
        out[f"station_{i}"] = tied
    return out


def _read_kind(vsp: ModuleType, geom: str, kind: str) -> od.Kind:
    """The kind's own parameters from OpenVSP's `Design` group."""
    if kind == VSP_KIND_NAME[od.Pod]:
        return od.Pod(
            vsp.GetParmVal(geom, "Length", "Design"), vsp.GetParmVal(geom, "FineRatio", "Design")
        )
    if kind == VSP_KIND_NAME[od.Revolved]:
        return _read_revolved(vsp, geom, vsp.GetGeomName(geom))
    if kind == VSP_KIND_NAME[od.Cobra]:
        # OpenVSP has already copied the upper values to the lower ones where a symmetry flag is
        # set (`CobraGeom::UpdateSurf`), so the lower values read are those it builds.
        c = od.Cobra(**{f: vsp.GetParmVal(geom, name, "Design") for f, name in COBRA_PARMS.items()})
        refusal = od.cobra_refusal(c)
        if refusal is not None:
            field, reason = refusal
            raise ModelRefused(
                f"{vsp.GetGeomName(geom)!r}: its {COBRA_PARMS[field]} ({field}) {reason}"
            )
        return c
    a, b, c = (vsp.GetParmVal(geom, name, "Design") for name in ELLIPSOID_RADII)
    return od.Ellipsoid((a, b, c))


def _read_placement(
    vsp: ModuleType, geom: str, name: str
) -> tuple[tuple[float, float, float], tuple[float, float, float], str | None]:
    """The component's placement as the segment's: its location, its rotations in radians and its
    parent's name (oml.md section 2.1). The stations are read in the component's own frame, from
    its origin, so OpenVSP's location is the segment's; a rotation center `Origin` along the
    component's length is folded exactly into the location, l + c - R c. A parent is held only with
    both attach flags set to the component."""
    rotation = tuple(math.radians(vsp.GetParmVal(geom, p, "XForm")) for p in ROTATION_PARMS)
    r = pl.rotation_matrix(rotation)
    location = np.array([vsp.GetParmVal(geom, p, "XForm") for p in LOCATION_PARMS])
    origin = vsp.GetParmVal(geom, "Origin", "XForm") * _component_length_m(vsp, geom)
    center = origin * pl.X_AXIS
    location = location + center - r @ center
    parent_id = vsp.GetGeomParent(geom)
    parent = None
    if parent_id not in NO_PARENT:
        parent = vsp.GetGeomName(parent_id)
        for flag in ATTACH_FLAGS:
            value = vsp.GetParmVal(geom, flag, "Attach")
            if value != ATTACH_COMPONENT:
                raise ModelRefused(
                    f"{name!r}: {flag} is {value!r}; the definition holds a child placed in its "
                    "parent component's frame, in translation and rotation alike, only (oml.md "
                    "section 2.1)"
                )
    rx, ry, rz = rotation
    return (float(location[0]), float(location[1]), float(location[2])), (rx, ry, rz), parent


def _component_length_m(vsp: ModuleType, geom: str) -> float:
    """The length OpenVSP measures the rotation center `Origin` along: a fuselage's and a pod's
    `Length`, and an ellipsoid's whole length, twice its x radius, since it has no `Length`
    (measured 2026-12-17: at `Origin` 0.5 an ellipsoid turns about its center); and a Cobra's
    whole length, its nose and aft lengths, since it has none either (measured the same day). A body
    of revolution's is its section's width, along the axis, whatever its tilt (measured
    2026-12-18). A stack has none: its `Origin` moves nothing (measured 2026-12-19)."""
    if vsp.GetGeomTypeName(geom) == VSP_KIND_NAME[od.Revolved]:
        return revolved.width_m(_read_revolved(vsp, geom, vsp.GetGeomName(geom)).section)
    if vsp.GetGeomTypeName(geom) == VSP_KIND_NAME[od.Ellipsoid]:
        return 2.0 * vsp.GetParmVal(geom, ELLIPSOID_RADII[0], "Design")
    if vsp.GetGeomTypeName(geom) == VSP_KIND_NAME[od.Cobra]:
        return vsp.GetParmVal(geom, "XradN", "Design") + vsp.GetParmVal(geom, "XlenA", "Design")
    if vsp.GetGeomTypeName(geom) == STACK_NAME:
        return 0.0  # a stack turns about its first section, whatever its `Origin`
    return vsp.GetParmVal(geom, "Length", "Design")


def _model_placement(vsp: ModuleType, geom: str) -> tuple[pl.Matrix, pl.Vector]:
    """Where the component sits in the model: its own placement, then its parents' in turn."""
    name = vsp.GetGeomName(geom)
    location, rotation, _parent = _read_placement(vsp, geom, name)
    out = (pl.rotation_matrix(rotation), np.array(location))
    parent_id = vsp.GetGeomParent(geom)
    if parent_id in NO_PARENT:
        return out
    return pl.compose(_model_placement(vsp, parent_id), out)


def _read_closure(vsp: ModuleType, geom: str, prefix: str, station: str) -> od.Closure:
    def get(name: str) -> float:
        return float(vsp.GetParmVal(vsp.FindParm(geom, prefix + name, "EndCap")))

    option = int(get("Option"))
    if option in ROUND_EXT_OPTIONS:
        raise ModelRefused(
            f"station {station!r}: {prefix}Option {option} is a round, extended end cap, which "
            "the definition does not hold (oml.md section 3.8)"
        )
    return od.closure(
        CLOSURE_OF_OPTION[option],
        get("Length"),
        get("Offset"),
        get("Strength"),
        bool(get("SweepFlag")),
    )


def _rescaled(st: od.Station, ratio: float) -> od.Station:
    """The station with every strength and curvature times `ratio`. Both are multiples of the
    station's length scale (oml.md section 2.4, steps 3 and 4), so where that scale changes by
    1 / `ratio` the derivatives they give are unchanged."""

    def one(c: od.SideControls) -> od.SideControls:
        return replace(
            c,
            strength=None if c.strength is None else c.strength * ratio,
            curvature=None if c.curvature is None else c.curvature * ratio,
        )

    return replace(
        st, controls={d: {q: one(c) for q, c in st.controls[d].items()} for d in st.controls}
    )


def _flat_ends(stations: list[od.Station]) -> list[od.Station]:
    """Each end point station lying flat in its neighbor's plane, as today's `.vsp3` closes its
    ends, dropped and written as its neighbor's flat closure (oml.md section 2.3). The neighbor
    becomes an end station: its continuity is OpenVSP's at an end, 0, and its controls toward the
    dropped point mean nothing.

    Dropping a station changes its neighbor's length scale, and so possibly its neighbor's
    neighbor's: the span to the point, the half width or half height in the end plane, is often
    the shorter one. Every remaining station's strengths and curvatures are rescaled by its old
    scale over its new one, so that the surface is unchanged (oml.md section 2.4, step 4)."""
    before = {st.name: loft.stations_length_scale_m(stations, i) for i, st in enumerate(stations)}
    out = list(stations)
    for end, inner, toward in ((0, 1, od.Direction.NEXT), (-1, -2, od.Direction.PREVIOUS)):
        if len(out) > 2 and od.is_flat_point_end(out[end], out[inner], toward):
            neighbor = out[inner]
            back = od.Direction.PREVIOUS if toward is od.Direction.NEXT else od.Direction.NEXT
            controls = {d: dict(neighbor.controls[d]) for d in od.Direction}
            controls[back] = dict.fromkeys(od.Side, od.UNSET)
            out[inner] = replace(
                neighbor,
                continuity=0,
                controls=controls,
                closure=od.closure(od.ClosureType.FLAT),
                # a new first station ends no span; a new last one keeps the span it ends
                points_along=None if end == 0 else neighbor.points_along,
            )
            del out[end]
    if len(out) == len(stations):
        return out
    return [
        _rescaled(st, before[st.name] / loft.stations_length_scale_m(out, i))
        for i, st in enumerate(out)
    ]


def mirrored_w(plane: od.MirrorPlane, w: float) -> float:
    """Where the image of the section point at `w` sits around a section symmetric about `plane`.

    OpenVSP's w = t/4 runs from +y (t = 0) through -z (t = 1). A plane through the axis lies along
    the in-section direction at some w_p, and reflection maps w to 2 w_p - w, exactly for a circle
    and to within a section's parameterization's departure from symmetry otherwise.
    """
    _nx, ny, nz = plane.normal
    w_plane = math.atan2(ny, nz) / (2 * math.pi)  # the direction (nz, -ny) in (y, z)
    return (2 * w_plane - w) % 1.0


def largest_asymmetry_m(
    vsp: ModuleType,
    geom: str,
    plane: od.MirrorPlane,
    placement: tuple[pl.Matrix, pl.Vector] = pl.IDENTITY,
) -> float:
    """How far OpenVSP's surface lies from its own image in `plane`, at its worst sample.

    Each image is projected onto the surface by a search started at the image's expected parameters. A
    search that settles in the wrong place can only report a larger distance, so it can refuse a
    symmetric body but never pass an asymmetric one.

    The plane is the segment's own, so each point is taken back to the segment's frame by its
    `placement` in the model, reflected there, and placed again (oml.md section 2.1).
    """
    n = np.array(plane.normal)
    r, t = placement
    images, expected = [], []
    for k in range(SYMMETRY_U_SAMPLES):
        u = (k + 0.5) / SYMMETRY_U_SAMPLES
        for j in range(SYMMETRY_W_SAMPLES):
            w = j / SYMMETRY_W_SAMPLES
            p = vsp.CompPnt01(geom, 0, u, w)
            own = r.T @ (np.array([p.x(), p.y(), p.z()]) - t)
            images.append(r @ (own - 2 * float(own @ n) * n) + t)
            expected.append((u, mirrored_w(plane, w)))
    cell = (1 / SYMMETRY_U_SAMPLES, 1 / SYMMETRY_W_SAMPLES)
    distances, _ = eq.searched(vsp, geom, np.array(images), np.array(expected), cell)
    return float(distances.max())


def import_segment(
    vsp: ModuleType,
    geom: str,
    mirror_planes: tuple[od.MirrorPlane, ...],
    symmetry_tol_m: float = SYMMETRY_TOL_M,
) -> od.Segment:
    """Read `geom` to a segment, refusing any mirror plane its surface is not symmetric about.

    A mirror plane is a claim about the design, and the construction enforces it, so the import
    does not let it impose a symmetry the authored shape does not have (oml.md section 4).
    """
    segment = read_segment(vsp, geom, mirror_planes)
    if isinstance(segment.kind, od.Pod | od.Revolved):
        # A pod or a revolved cross-section is a surface of revolution, symmetric about every plane through its axis, and every
        # mirror plane contains the axis; the search below, whose starting guesses follow a
        # fuselage's parameters around a section, would report 1.6 m on a pod 0.8 m in radius.
        return segment
    # OpenVSP's own ties do not prevent a slew that breaks a plane, and the values show it exactly
    # (oml.md section 4).
    cell = od.cell_of(mirror_planes)
    for st in segment.stations:
        slewed = od.crossed_slew(st, cell)
        if slewed is not None:
            raise ModelRefused(f"{segment.name!r}, station {st.name!r}: {slewed[0]} {slewed[1]}")
    placement = _model_placement(vsp, geom)
    for plane in mirror_planes:
        worst = largest_asymmetry_m(vsp, geom, plane, placement)
        if worst > symmetry_tol_m:
            raise ModelRefused(
                f"{segment.name!r} is not symmetric about mirror plane {plane.name!r}: its "
                f"surface lies up to {worst!r} m from its image, over the {symmetry_tol_m!r} m "
                "allowed"
            )
    # The surface mirrors, so what is kept is the cell's values, the rest following from them
    # exactly rather than as the file rounds them (oml.md section 2.3).
    # A station then names what OpenVSP ties and the planes do not already give.
    try:
        segment = od.mirrored(segment)
        if segment.stations:
            ties = _read_ties(vsp, geom)
            segment = replace(
                segment,
                stations=tuple(
                    od.named_symmetry(st, mirror_planes, ties[st.name]) for st in segment.stations
                ),
            )
        return od.mirrored(segment)
    except ValueError as e:
        raise ModelRefused(f"{segment.name!r}: {e}") from e


#: One component of a model to import: its name, and the mirror planes its segment is given.
Component = tuple[str, tuple[od.MirrorPlane, ...]]


def import_model(
    vsp: ModuleType,
    name: str,
    components: Sequence[Component],
    symmetry_tol_m: float = SYMMETRY_TOL_M,
) -> od.Definition:
    """The definition `name` whose segments are the named components of the open model, in the
    order given, each named after its component and checked against its own mirror planes
    (oml.md section 4). A `.vsp3` does not say which components are one shape's segments, so the
    import is told (OQ-DES-OML46); a name that is not exactly one component is refused."""
    if not components:
        raise ModelRefused(f"{name!r}: no component was given to import")
    names = [component for component, _ in components]
    for component in names:
        if names.count(component) > 1:
            raise ModelRefused(f"{name!r}: component {component!r} is given twice")
    segments = []
    for component, planes in components:
        found = [g for g in vsp.FindGeoms() if vsp.GetGeomName(g) == component]
        if len(found) != 1:
            raise ModelRefused(
                f"{name!r}: the model has {len(found)} components named {component!r}, not one"
            )
        segments.append(import_segment(vsp, str(found[0]), planes, symmetry_tol_m))
    for segment in segments:
        if segment.parent is not None and segment.parent not in names:
            raise ModelRefused(
                f"{name!r}: component {segment.name!r} is placed in its parent "
                f"{segment.parent!r}'s frame, which is not one of the components imported"
            )
    return od.Definition(name, tuple(segments), None)


def import_file(
    vsp: ModuleType, vsp3: Path, name: str, components: Sequence[Component], out: Path
) -> od.Definition:
    """Import the named components of `vsp3` as definition `name` and write it as a fresh
    definition file `out`."""
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(vsp3))
    vsp.Update()
    definition = import_model(vsp, name, components)
    od.write(definition, out)
    return definition


def _component(text: str) -> Component:
    """`COMPONENT` or `COMPONENT=name:ny,nz/name:ny,nz`, each plane's normal normalized here: a
    plane through the body axis has n_x = 0."""
    component, _, planes = text.partition("=")
    found = []
    for plane in filter(None, planes.split("/")):
        name, _, normal = plane.partition(":")
        ny, nz = (float(c) for c in normal.split(","))
        length = math.hypot(ny, nz)
        found.append(od.MirrorPlane(name, (0.0, ny / length, nz / length)))
    return component, tuple(found)


def main(argv: list[str] | None = None) -> None:
    """Import fuselages and pods of a `.vsp3`, each one segment, to a fresh definition file.

    uv run python -m oml.vsp_io MODEL.vsp3 NAME OUT.toml Duct=z0:0,1 Body=y0:1,0/z0:0,1
    (run from src/Fuselage/tools).
    """
    import argparse

    import oml_export

    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("vsp3", type=Path)
    ap.add_argument("name", help="the definition's name")
    ap.add_argument("out", type=Path)
    ap.add_argument(
        "components",
        type=_component,
        nargs="+",
        help="a component and its mirror planes, COMPONENT=name:ny,nz/name:ny,nz",
    )
    args = ap.parse_args(argv)
    vsp, _ = oml_export.import_vsp()
    import_file(vsp, args.vsp3, args.name, args.components, args.out)


if __name__ == "__main__":
    main()
