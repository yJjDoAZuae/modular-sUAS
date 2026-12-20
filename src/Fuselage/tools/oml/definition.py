"""The OML definition: one body's stations, cross-sections, loft controls and mirror planes.

The file layout is specified in doc/schemas/oml_definition.md and its role in doc/design/oml.md
section 2.3. Everything is SI, as the file is, so nothing is converted here.

**Every constraint is checked where the file is read**, and a violation raises `DefinitionError`
naming the file, the station and the field. The construction relies on these constraints, and a
value that broke one would otherwise surface as a geometry failure that names none of them.
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from functools import cache
from pathlib import Path
from typing import get_args

import numpy as np

from oml import placement, spiral, symmetry

FORMAT = 1

#: How far a mirror plane's normal may be from unit length, or from perpendicular to the body
#: axis. Written by hand as decimals, so a tolerance far above rounding and far below a typo.
NORMAL_TOL = 1e-9
#: How far a stack's section may move off a mirror plane, as a fraction of its offset, or turn its
#: normal: above rounding, since a loop's last offset and turns are computed, and below any intent.
SAME_PLACE = 1e-9

#: A cross-section's section parameter t runs from 0 to this, once around (oml.md section 2.4).
T_PERIOD = 4.0


#: The defaults a designer may leave out: OpenVSP's own, a rectangle's keystone and unit strength.
DEFAULT_KEYSTONE = 0.5

#: OpenVSP's points around a section (`Tess_W`): it takes only 8k + 1 in this range and rounds any
#: other value up, so the reader refuses another value rather than let it change (oml_definition.md).
POINTS_ROUND_RANGE = (9, 1001)
POINTS_ROUND_STEP = 8

#: OpenVSP's points around a pod, an ellipsoid or a Cobra (`Tess_W`): it takes only 4k + 1 in this
#: range and rounds any other value up (measured 2026-12-17, OpenVSP 3.50.5), so the reader refuses
#: another value.
KIND_POINTS_ROUND_RANGE = (5, 1001)
KIND_POINTS_ROUND_STEP = 4

#: OpenVSP's points along one span (`SectTess_U`), or along a whole body of a kind without
#: stations (`Tess_U`), the range the schema allows.
POINTS_ALONG_RANGE = (2, 1000)

#: The range of a pod's fineness ratio OpenVSP holds (`FineRatio`, OpenVSP 3.50.5).
POD_FINENESS_RANGE = (1.0, 1000.0)

#: The range of a Cobra's exponents, OpenVSP's own (`CobraGeom.cpp`): at 1 an outline or a section
#: is straight lines that meet at a corner on each axis, above 1 it is smooth (oml.md section 3.11).
COBRA_POWER_RANGE = (1.0, 10.0)
#: The exponent at which a superellipse of equal exponents is straight lines.
STRAIGHT_POWER = 1.0
#: The exponent at which a superellipse is an ellipse, and a Cobra section of equal radii a circle.
ELLIPSE_POWER = 2.0
#: OpenVSP's limits on a superellipse's exponents, and on the height of its widest points above its
#: center over half its height. Past 1 either way its two halves overlap.
SUPER_POWER_RANGE = (0.2, 20.0)
WIDEST_HEIGHT_RANGE = (-10.0, 10.0)
DEFAULT_STRENGTH = 1.0


class DefinitionError(ValueError):
    """A definition file that breaks a constraint, with where: file, segment, station and field.
    A field inside a segment is named relative to its `[[segment]]` table."""

    def __init__(
        self,
        source: str,
        station: str | None,
        field: str | None,
        message: str,
        segment: str | None = None,
    ):
        self.source = source
        self.segment = segment
        self.station = station
        self.field = field
        where = [source]
        if segment is not None:
            where.append(f"segment {segment!r}")
        if station is not None:
            where.append(f"station {station!r}")
        if field is not None:
            where.append(field)
        super().__init__(": ".join(where) + ": " + message)


class Side(Enum):
    """A section's four sides, in the order of OpenVSP's section parameter t = 0, 1, 2, 3."""

    RIGHT = "right"
    BOTTOM = "bottom"
    LEFT = "left"
    TOP = "top"


class Corner(Enum):
    """The corners between consecutive sides, at t = 0.5, 1.5, 2.5, 3.5 with key corners."""

    BOTTOM_RIGHT = "bottom_right"
    BOTTOM_LEFT = "bottom_left"
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"


#: Which two corners end each side: a side's length bounds the sum of their radii.
SIDE_CORNERS = {
    Side.RIGHT: (Corner.TOP_RIGHT, Corner.BOTTOM_RIGHT),
    Side.BOTTOM: (Corner.BOTTOM_RIGHT, Corner.BOTTOM_LEFT),
    Side.LEFT: (Corner.BOTTOM_LEFT, Corner.TOP_LEFT),
    Side.TOP: (Corner.TOP_LEFT, Corner.TOP_RIGHT),
}


class Direction(Enum):
    """Toward the previous station or the next: OpenVSP's L and R sides of a station."""

    PREVIOUS = "previous"
    NEXT = "next"


class ClosureType(Enum):
    """How OpenVSP closes the body at a first or last station that is not a point: its fuselage
    end caps (`NO_END_CAP` ... `POINT_END_CAP`, oml.md section 3.8). FreeCAD closes an open, flat or
    point end with a planar face, and builds edge, sharp and round caps (section 3.3 items 11, 12)."""

    OPEN = "open"
    FLAT = "flat"
    ROUND = "round"
    EDGE = "edge"
    SHARP = "sharp"
    POINT = "point"


#: Each closure type's value of OpenVSP's `CapUMinOption` / `CapUMaxOption`.
CLOSURE_OPTION = {
    ClosureType.OPEN: 0,
    ClosureType.FLAT: 1,
    ClosureType.ROUND: 2,
    ClosureType.EDGE: 3,
    ClosureType.SHARP: 4,
    ClosureType.POINT: 5,
}
#: OpenVSP's limits on its end-cap parameters (`CapUMinLength`, `...Offset`, `...Strength`).
CLOSURE_LENGTH_RANGE = (0.0, 20.0)
CLOSURE_OFFSET_RANGE = (-20.0, 20.0)
CLOSURE_STRENGTH_RANGE = (0.0, 1.0)


@dataclass(frozen=True, slots=True)
class Closure:
    """An end's closure as OpenVSP holds it, with OpenVSP's defaults (oml.md section 2.3)."""

    type: ClosureType = ClosureType.OPEN
    length: float = 1.0
    offset: float = 0.0
    strength: float = 0.5
    sweep: bool = False


OPEN = Closure()

#: The parameters each closure type's construction uses (oml.md section 3.8): only the sharp cap
#: uses its strength, and open, flat and point ends use none. A file that writes a parameter its
#: type does not use is refused.
CLOSURE_PARAMETERS: dict[ClosureType, tuple[str, ...]] = {
    ClosureType.OPEN: (),
    ClosureType.FLAT: (),
    ClosureType.POINT: (),
    ClosureType.EDGE: ("length", "offset", "sweep"),
    ClosureType.ROUND: ("length", "offset", "sweep"),
    ClosureType.SHARP: ("length", "offset", "strength", "sweep"),
}
#: The strength OpenVSP fixes on a type that does not use it (`Geom::UpdateEndCaps`): 1 on a round
#: cap, 0 on an edge cap, its default otherwise.
FIXED_STRENGTH = {ClosureType.ROUND: 1.0, ClosureType.EDGE: 0.0}


def closure(
    type: ClosureType,
    length: float = OPEN.length,
    offset: float = OPEN.offset,
    strength: float = OPEN.strength,
    sweep: bool = OPEN.sweep,
) -> Closure:
    """A closure holding only what its type uses, every other parameter at the value OpenVSP
    keeps for it, so that a closure equals itself after a trip through a `.vsp3`."""
    used = CLOSURE_PARAMETERS[type]
    return Closure(
        type,
        length if "length" in used else OPEN.length,
        offset if "offset" in used else OPEN.offset,
        strength if "strength" in used else FIXED_STRENGTH.get(type, OPEN.strength),
        sweep if "sweep" in used else OPEN.sweep,
    )


#: The key a definition file once used to choose a spread per corner. It is refused by name,
#: since every corner now takes the same spread (oml.md section 2.3) and a file that still writes
#: it was written for a rule the design no longer has.
RETIRED_CORNER_RULE = "corner_rule"


def corner_spread(psi: float) -> float:
    """The fraction g(psi) of the way from one side's control value to the next's.

    psi is the corner's own parameter. Every corner takes the quintic smoothstep (OQ-DES-OML11):
    its first and second derivatives are zero at both ends, so the controls add neither a crease
    nor a curvature step where the corner meets its sides (oml.md section 3.3).
    """
    if not 0.0 <= psi <= 1.0:
        raise ValueError(f"corner parameter {psi} is outside [0, 1]")
    return psi**3 * (10.0 + psi * (-15.0 + 6.0 * psi))


@dataclass(frozen=True, slots=True)
class SideControls:
    """One side's loft controls toward one neighbor. None means not set: left to OpenVSP's solve.

    Strength and slew come with the angle, as OpenVSP's angle flag brings them, so they are set
    exactly when the angle is.
    """

    angle_rad: float | None
    strength: float | None
    slew_rad: float | None
    curvature: float | None


UNSET = SideControls(None, None, None, None)

Controls = Mapping[Direction, Mapping[Side, SideControls]]


@dataclass(frozen=True, slots=True)
class Point:
    pass


@dataclass(frozen=True, slots=True)
class Circle:
    diameter_m: float


@dataclass(frozen=True, slots=True)
class Ellipse:
    width_m: float
    height_m: float


@dataclass(frozen=True, slots=True)
class SuperEllipse:
    """OpenVSP's superellipse: in each half, above and below its widest points,
    |y / a|^y_power + |z / b|^z_power = 1, with `a` half the width and `b` the half's own height, so
    that `y_power` shapes the top or bottom and `z_power` the widest points. Those are
    `widest_height` above the center, over half the height (oml.md section 3.1)."""

    width_m: float
    height_m: float
    y_power: float
    z_power: float
    lower_y_power: float
    lower_z_power: float
    widest_height: float = 0.0

    @property
    def even(self) -> bool:
        """Whether its lower half is its upper one's reflection."""
        lower = self.lower_y_power, self.lower_z_power
        return self.widest_height == 0.0 and lower == (self.y_power, self.z_power)


@dataclass(frozen=True, slots=True)
class RoundedRectangle:
    width_m: float
    height_m: float
    corner_radius_m: Mapping[Corner, float]
    skew: float
    vskew: float
    keystone: float
    key_corner: bool


@dataclass(frozen=True, slots=True)
class SpiralRoundedRectangle:
    width_m: float
    height_m: float
    corner_radius_m: Mapping[Corner, float]
    transition_length_m: Mapping[Corner, float]


# The free-form sections are named for the curve each is, not after OpenVSP's `EDIT_CURVE`, whose
# meaning they do not carry: their loft controls are measured from the section's own outward
# direction (oml.md section 3.1). Each maps to an `EDIT_CURVE` of the matching curve type in the
# import and export.


@dataclass(frozen=True, slots=True)
class Polygon:
    """Straight lines through the points, closed back to the first."""

    width_m: float
    height_m: float
    points: tuple[tuple[float, float], ...]
    t: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class HermiteSpline:
    """Cubics through the points, each slope the central difference on the points about it, as
    OpenVSP's "PCHIP" edit curve builds them (not the monotone PCHIP)."""

    width_m: float
    height_m: float
    points: tuple[tuple[float, float], ...]
    t: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class BezierSpline:
    """Cubic Bezier segments, three control points each; `smooth` marks the segment ends whose
    handles are in line, and `t` holds those ends' parameters only."""

    width_m: float
    height_m: float
    points: tuple[tuple[float, float], ...]
    t: tuple[float, ...]
    smooth: tuple[bool, ...]


FreeForm = Polygon | HermiteSpline | BezierSpline


def _ring(section: FreeForm) -> symmetry.Stretch:
    smooth = section.smooth if isinstance(section, BezierSpline) else None
    return symmetry.Stretch(section.points, section.t, smooth)


def _free_form(cls: type, w: float, h: float, ring: symmetry.Stretch) -> FreeForm:
    if cls is BezierSpline:
        assert ring.smooth is not None
        return BezierSpline(w, h, ring.points, ring.t, ring.smooth)
    return (Polygon if cls is Polygon else HermiteSpline)(w, h, ring.points, ring.t)


# The airfoils (oml.md section 3.10), each OpenVSP's type of the same name, held by its formula's own
# parameters. Every one lies along its chord with its leading edge at the front; `thickness`, a
# position along it and a height are fractions of the chord, and `inverted` turns it upside down,
# OpenVSP's `Invert`. A NACA form's published trailing edge is blunt, and a sharp one is OpenVSP's.


@dataclass(frozen=True, slots=True)
class Naca4Digit:
    chord_m: float
    thickness: float
    sharp_trailing_edge: bool
    #: The mean line's greatest height and where it is; no place where it has no height.
    camber: float = 0.0
    camber_position: float | None = None
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Naca4DigitModified:
    """The 4-digit form with its maximum thickness moved and its nose radius set by an index, 6 for
    the 4-digit form's own."""

    chord_m: float
    thickness: float
    thickness_position: float
    leading_edge_index: float
    sharp_trailing_edge: bool
    #: The mean line's greatest height and where it is; no place where it has no height.
    camber: float = 0.0
    camber_position: float | None = None
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Naca5Digit:
    """The 4-digit form's thickness; the two differ only in their mean lines."""

    chord_m: float
    thickness: float
    sharp_trailing_edge: bool
    #: The lift coefficient the mean line is designed for, and where it is highest; no place where
    #: it is straight.
    lift_coefficient: float = 0.0
    camber_position: float | None = None
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Naca5DigitModified:
    """The modified 4-digit form's thickness."""

    chord_m: float
    thickness: float
    thickness_position: float
    leading_edge_index: float
    sharp_trailing_edge: bool
    #: The lift coefficient the mean line is designed for, and where it is highest; no place where
    #: it is straight.
    lift_coefficient: float = 0.0
    camber_position: float | None = None
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Naca16Series:
    """The modified form at half the chord, whose mean line carries the same load all along."""

    chord_m: float
    thickness: float
    sharp_trailing_edge: bool
    lift_coefficient: float = 0.0
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Cst:
    """A class-shape-transformation airfoil: each surface's height over the chord is
    x^(1/2) (1 - x) times the sum of its coefficients, each with its Bernstein polynomial in x. The
    lower surface's coefficients are negative where it lies below the chord."""

    chord_m: float
    upper: tuple[float, ...]
    lower: tuple[float, ...]
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class KarmanTrefftz:
    """A Kármán–Trefftz airfoil, the image of a circle that passes through 1 in the plane it is
    mapped from. The circle's center is at (-`epsilon`, `kappa`) there, in units of the distance
    from the origin to 1: the first sets the thickness and the second the camber."""

    chord_m: float
    epsilon: float
    kappa: float
    trailing_edge_angle_rad: float
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Biconvex:
    """Two parabolic arcs, sharp at both ends."""

    chord_m: float
    thickness: float
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class Wedge:
    """Straight lines from a sharp leading edge to a level stretch on each surface, or a corner
    where it has no length, and on to a sharp trailing edge."""

    chord_m: float
    thickness: float
    #: Where each surface first reaches its full height, and how far it stays level.
    upper_position: float
    lower_position: float
    upper_flat: float
    lower_flat: float
    #: The height of the middle of the two level stretches.
    mean_height: float
    #: OpenVSP's parameter at the corners, in its order around from the trailing edge: the lower
    #: surface's from the rear, then the upper's from the front. Not part of the shape.
    corner_t: tuple[float, ...]
    inverted: bool = False


class Curve(Enum):
    """The curve drawn through an airfoil's points (oml.md section 3.10), which every section given
    by points names."""

    OPENVSP = "openvsp"
    SPLINE = "spline"
    FAIRING = "fairing"
    CST = "cst"


@dataclass(frozen=True, slots=True)
class Naca6Series:
    """A 6-series airfoil, whose ordinates are computed and then joined by the curve named."""

    chord_m: float
    series: str
    thickness: float
    lift_coefficient: float
    #: Where the mean line's load stops being uniform, the NACA's a. None in a 6A series, whose mean
    #: line is the one NACA gave it.
    uniform_load_to: float | None
    curve: Curve
    #: How far a fairing may pass from a point.
    distance: float | None = None
    #: A CST fit's degree.
    degree: int | None = None
    inverted: bool = False


NacaForm = Naca4Digit | Naca4DigitModified | Naca5Digit | Naca5DigitModified | Naca16Series
Airfoil = NacaForm | Naca6Series | Cst | KarmanTrefftz | Biconvex | Wedge

#: The 6-series published, in OpenVSP's order.
SIX_SERIES = ("63", "64", "65", "66", "67", "63A", "64A", "65A")
#: OpenVSP's limits on one's thickness and design lift coefficient.
SIX_SERIES_MAX_THICKNESS = 0.5
SIX_SERIES_MAX_LIFT = 2.0

#: The positions of maximum thickness the NACA reports give the modified form's slope at the
#: trailing edge for; at any other it is OpenVSP's fit (OQ-DES-OML50).
TABULATED_POSITIONS = (0.2, 0.3, 0.4, 0.5, 0.6)
#: How close a position is to a tabulated one to be it: rounding.
SAME_POSITION = 1e-12
#: The ranges of the modified form's position and leading-edge index, OpenVSP's.
THICKNESS_POSITION_RANGE = (0.2, 0.6)
LEADING_EDGE_INDEX_RANGE = (0.0, 9.0)
#: OpenVSP's ranges of a 4-digit mean line's height and its place, and its largest design lift
#: coefficient of a 5-digit or 16-series one. At a height of 0.09 itself OpenVSP draws no camber.
CAMBER_LIMIT = 0.09
CAMBER_POSITION_RANGE = (0.1, 0.9)
MAX_LIFT = 1.0
#: A 5-digit mean line is highest ahead of this: its place is m (1 - sqrt(m / 3)) for an m of at
#: most the whole chord.
FIVE_DIGIT_POSITION_LIMIT = 1.0 - math.sqrt(1.0 / 3.0)
#: OpenVSP's ranges of a Kármán–Trefftz airfoil's parameters.
EPSILON_RANGE = (0.0, 10.0)
KAPPA_RANGE = (-5.0, 5.0)
#: OpenVSP's range of a CST surface's degree.
CST_DEGREE_RANGE = (2, 30)
#: The highest degree of curve FreeCAD holds, and the highest CST degree whose curve, 2 n + 3 in s,
#: stays within it.
MAX_DEGREE = 25
CST_EXACT_DEGREE = (MAX_DEGREE - 3) // 2
#: The shortest level stretch OpenVSP draws on a wedge: it takes any no longer as none.
WEDGE_MIN_FLAT = 0.001
#: OpenVSP's parameter at a wedge's front corners, lower and upper, and from there to the rear ones,
#: unless the designer moves them.
WEDGE_FRONT_T = (1.0, 3.0)
WEDGE_FLAT_T = 0.4


def tabulated_position(position: float) -> float | None:
    """The reports' position of maximum thickness this is, or None where it is none of them."""
    return next((m for m in TABULATED_POSITIONS if abs(m - position) <= SAME_POSITION), None)


def openvsp_extensions(section: Section) -> list[str]:
    """What of the section is OpenVSP's choice where the NACA reports give none (oml.md section
    3.10, OQ-DES-OML50). The file says so beside it."""
    out = []
    if isinstance(section, NacaForm) and section.sharp_trailing_edge:
        out.append("the sharp trailing edge")
    if isinstance(section, Naca4DigitModified | Naca5DigitModified):
        if tabulated_position(section.thickness_position) is None:
            out.append("the slope at the trailing edge for this thickness_position")
        if not float(section.leading_edge_index).is_integer():
            out.append("the nose radius between whole numbers of leading_edge_index")
    return out


def is_level(section: Airfoil) -> bool:
    """Whether an airfoil's upper surface is its lower one's reflection."""
    if isinstance(section, Cst):
        return section.lower == tuple(-a for a in section.upper)
    if isinstance(section, Wedge):
        return (
            section.mean_height == 0.0
            and section.upper_position == section.lower_position
            and section.upper_flat == section.lower_flat
            and all(
                abs(a + b - T_PERIOD) <= SAME_VALUE
                for a, b in zip(section.corner_t, section.corner_t[::-1], strict=True)
            )
        )
    if isinstance(section, KarmanTrefftz):
        return section.kappa == 0.0
    return not any(getattr(section, f, 0.0) for f in ("camber", LIFT))


def is_upright(section: Airfoil) -> bool:
    """Whether an airfoil's front half is its rear half's reflection."""
    if isinstance(section, Wedge):
        half, split = T_PERIOD / 2, 2 if section.lower_flat else 1
        surfaces = (
            (section.lower_position, section.lower_flat, section.corner_t[:split], half),
            (section.upper_position, section.upper_flat, section.corner_t[split:], 3 * half),
        )
        return all(
            abs(2 * position + flat - 1.0) <= SAME_VALUE
            and abs(t[0] + t[-1] - around) <= SAME_VALUE
            for position, flat, t, around in surfaces
        )
    return isinstance(section, Biconvex)


def wedge_corner_t(lower_flat: float, upper_flat: float) -> tuple[float, ...]:
    """OpenVSP's own parameters at a wedge's corners."""
    lower, upper = WEDGE_FRONT_T
    return (
        *((lower - WEDGE_FLAT_T,) if lower_flat else ()),
        lower,
        upper,
        *((upper + WEDGE_FLAT_T,) if upper_flat else ()),
    )


Section = (
    Point
    | Circle
    | Ellipse
    | SuperEllipse
    | RoundedRectangle
    | SpiralRoundedRectangle
    | FreeForm
    | Airfoil
)
#: The sections drawn through points that each carry a section parameter t of their own.
LABELED = (*get_args(FreeForm), Wedge)
#: The sections given by a width and a height of their own.
SIZED = (Ellipse, SuperEllipse, RoundedRectangle, SpiralRoundedRectangle, *get_args(FreeForm))

#: The file's name for each type. A name outside this table is refused (oml.md section 3.1).
SECTION_TYPES: dict[str, type] = {
    "point": Point,
    "circle": Circle,
    "ellipse": Ellipse,
    "superellipse": SuperEllipse,
    "rounded_rectangle": RoundedRectangle,
    "spiral_rounded_rectangle": SpiralRoundedRectangle,
    "polygon": Polygon,
    "hermite_spline": HermiteSpline,
    "bezier_spline": BezierSpline,
    "naca_4_digit": Naca4Digit,
    "naca_4_digit_modified": Naca4DigitModified,
    "naca_5_digit": Naca5Digit,
    "naca_5_digit_modified": Naca5DigitModified,
    "naca_16_series": Naca16Series,
    "naca_6_series": Naca6Series,
    "cst_airfoil": Cst,
    "karman_trefftz": KarmanTrefftz,
    "biconvex": Biconvex,
    "wedge": Wedge,
}
TYPE_NAMES = {cls: name for name, cls in SECTION_TYPES.items()}


class StationSymmetry(Enum):
    """A section's own symmetry, about the vertical and level lines through its center, as OpenVSP
    holds it per station (oml.md section 2.3)."""

    LEFT_RIGHT = "left_right"
    TOP_BOTTOM = "top_bottom"
    BOTH = "both"


#: The normals' (y, z) of the planes each names, through the section's own center.
STATION_PLANES: dict[StationSymmetry, tuple[tuple[float, float], ...]] = {
    StationSymmetry.LEFT_RIGHT: ((1.0, 0.0),),
    StationSymmetry.TOP_BOTTOM: ((0.0, 1.0),),
    StationSymmetry.BOTH: ((1.0, 0.0), (0.0, 1.0)),
}
#: The single symmetries each names.
_PARTS = {
    StationSymmetry.LEFT_RIGHT: (StationSymmetry.LEFT_RIGHT,),
    StationSymmetry.TOP_BOTTOM: (StationSymmetry.TOP_BOTTOM,),
    StationSymmetry.BOTH: (StationSymmetry.LEFT_RIGHT, StationSymmetry.TOP_BOTTOM),
}


NO_ROTATION = (0.0, 0.0, 0.0)


class StackPolicy(Enum):
    """How a stack's chain of sections ends (OpenVSP's `OrderPolicy`; oml.md section 3.11)."""

    #: At its last section, like a fuselage.
    FREE = "free"
    #: Back at its first, whose section and place the last one repeats: the surface is a ring.
    LOOP = "loop"


@dataclass(frozen=True, slots=True)
class Station:
    name: str
    x_m: float
    y_m: float
    z_m: float
    continuity: int
    section: Section
    controls: Controls
    closure: Closure = OPEN
    #: OpenVSP's analysis facets along the span from the previous station; None on the first
    #: station, which has no such span. Not part of the shape (oml.md section 2.1).
    points_along: int | None = None
    #: The symmetry the station names beyond what the body's mirror planes give it. Its values are
    #: held whole here; the file holds only those of the cell the two leave.
    symmetry: StationSymmetry | None = None
    #: In a stack, the section's offset from the one before, in that one's frame; None in a
    #: fuselage. `x_m` is then the distance along the chain, where the loft is laid out before
    #: each section is moved to its place (oml.md section 3.11).
    delta_m: tuple[float, float, float] | None = None
    #: The section's turns about its own x, y and z, in that order, after it is placed: in a stack
    #: from the frame of the one before, in a fuselage about its center.
    rotation_rad: tuple[float, float, float] = NO_ROTATION


def back_to_first(
    at: placement.Placement,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """The offset and turns that bring a loop's last section, from `at` where the one before it
    sits, back to the first one's place, as OpenVSP finds them."""
    turn, offset = placement.inverse(at)
    x, y, z = (float(v) + 0.0 for v in offset)
    return (x, y, z), placement.rotation_angles(turn)


def is_flat_point_end(point: Station, neighbor: Station, toward_neighbor: Direction) -> bool:
    """Whether `point`, a point station at an end, lies in its neighbor's plane with angles of
    +-90 degrees and zero curvature toward it on every side, at both stations: a flat end written
    the way today's `.vsp3` writes it, which a definition writes as the neighbor's flat closure
    instead (oml.md section 2.3). Lofted, it folds (OQ-DES-OML21)."""
    if not isinstance(point.section, Point) or point.x_m != neighbor.x_m:
        return False
    # Turned from its neighbor, the point's angles of +-90 degrees are not in the neighbor's plane.
    later = neighbor if toward_neighbor is Direction.NEXT else point
    turned = later.rotation_rad != NO_ROTATION
    if later.delta_m is None:
        turned = point.rotation_rad != NO_ROTATION or neighbor.rotation_rad != NO_ROTATION
    if turned:
        return False
    back = Direction.PREVIOUS if toward_neighbor is Direction.NEXT else Direction.NEXT
    for st, d in ((point, toward_neighbor), (neighbor, back)):
        for c in st.controls[d].values():
            if c.angle_rad is None or abs(abs(c.angle_rad) - math.pi / 2) > 1e-12:
                return False
            if c.curvature != 0.0:
                return False
    return True


@dataclass(frozen=True, slots=True)
class MirrorPlane:
    name: str
    normal: tuple[float, float, float]


@cache
def cell_of(planes: tuple[MirrorPlane, ...], named: StationSymmetry | None = None) -> symmetry.Cell:
    """The symmetry cell a body's planes leave, or with `named` the one they and a station's own
    symmetry leave together (oml.md section 2.3); `symmetry.CellError` where they leave none the
    body can be built from."""
    ties = () if named is None else STATION_PLANES[named]
    return symmetry.cell(
        [(f"mirror plane {p.name!r}", (p.normal[1], p.normal[2])) for p in planes],
        [(f"the station's symmetry {named.value!r}", n) for n in ties] if named else (),
    )


def given_by_planes(cell: symmetry.Cell) -> set[StationSymmetry]:
    """Which of a section's two symmetries the cell's planes give."""
    return {s for s in _PARTS[StationSymmetry.BOTH] if cell.reflects(STATION_PLANES[s][0])}


@dataclass(frozen=True, slots=True)
class Limits:
    min_corner_radius_m: float
    max_setback_m: float


#: The coordinate axes: the only normals of the planes OpenVSP copies a component in
#: (`Sym_Planar_Flag`: XY, XZ, YZ) and the only axes it copies one about (`Sym_Axial_Flag`).
COORDINATE_AXES: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)
#: OpenVSP's range for `Sym_Rot_N`: the bodies around the axis, the original among them.
AXIS_COUNT_RANGE = (2, 1000)


@dataclass(frozen=True, slots=True)
class Copies:
    """OpenVSP's copies of a segment (oml.md section 2.1): the body reflected in every combination
    of `planes`, 2^k bodies, and each of those rotated about `axis` to `axis_count` evenly spaced
    places, as OpenVSP's surface count shows (2^k times the count). A coordinate plane either holds
    a coordinate axis or is normal to it, so the set of bodies does not depend on the order. A copy
    adds a body; unlike a mirror plane it does not constrain the stations."""

    planes: tuple[tuple[float, float, float], ...] = ()
    axis: tuple[float, float, float] | None = None
    axis_count: int | None = None


NO_COPIES = Copies()


def round_refusal(stations: Sequence[Station]) -> tuple[str, str, str] | None:
    """Why `stations` are not a round run of circles (oml.md section 3.9), as the station, the
    field and the message a refusal names; None where they are one.

    Each station must be a circle, or a point at an end, centered on the segment's axis, the line
    through the first station's center along x; and toward each neighbor every side must carry the
    same controls. One it leaves blank is found alike on every side, since every station of the run
    is a circle. Then the loft is the same in every direction about the axis, and its outline on one
    side, revolved, is the whole lofted surface. Any closure is taken: an edge, sharp or round cap, which is not round about the
    axis in general, is built from its patches and fused to the revolved loft (OQ-DES-OML65)."""
    axis = (stations[0].y_m, stations[0].z_m)
    last = len(stations) - 1
    for i, st in enumerate(stations):
        if not isinstance(st.section, Circle | Point):
            return (
                st.name,
                "section.type",
                f"is {TYPE_NAMES[type(st.section)]!r}; every station of a round segment is a "
                "circle on its axis, or a point at an end (oml.md section 3.9)",
            )
        if st.rotation_rad != NO_ROTATION:
            return (
                st.name,
                "rotation_rad",
                f"is {st.rotation_rad!r}; a round segment's stations all face along its axis "
                "(oml.md section 3.9)",
            )
        for field, value, want in (("y_m", st.y_m, axis[0]), ("z_m", st.z_m, axis[1])):
            if value != want:
                return (
                    st.name,
                    field,
                    f"is {value!r}, off the segment's axis at {want!r}: every station of a round "
                    "segment is centered on its axis (oml.md section 3.9)",
                )
        for d in Direction:
            if (i == 0 and d is Direction.PREVIOUS) or (i == last and d is Direction.NEXT):
                continue
            sides = set(st.controls[d].values())
            if len(sides) > 1:
                return (
                    st.name,
                    "controls." + d.value,
                    "differ by side; a round segment's controls are the same on all sides "
                    "(oml.md section 3.9)",
                )
    return None


@dataclass(frozen=True, slots=True)
class Pod:
    """OpenVSP's pod (oml.md section 3.11): a body of revolution whose outline is fixed by its
    length and fineness ratio. The fineness ratio is OpenVSP's, the length over the largest
    *radius*, not over the diameter as the term usually means: OpenVSP's default pod, length 10 m
    and fineness 15, is 1.333 m across (measured 2026-12-17)."""

    length_m: float
    fineness_ratio: float


@dataclass(frozen=True, slots=True)
class Ellipsoid:
    """OpenVSP's ellipsoid (oml.md section 3.11): along +x from its origin to twice its x radius,
    centered on the axis, its y and z radii across it (measured 2026-12-17, OpenVSP 3.50.5)."""

    #: The radii along x, y and z: OpenVSP's `A_Radius`, `B_Radius` and `C_Radius`.
    radii_m: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Cobra:
    """OpenVSP's Cobra (oml.md section 3.11): a superellipse nose joined to straight aft lines in
    plan and side view, its sections superellipses above and below z = 0. The fields are OpenVSP's
    thirteen parameters, each named for what it sets; the file keys are the same names."""

    #: The nose superellipse's length ahead of its top and its exponent (`XradN`, `PowX`).
    nose_x_radius_m: float
    x_power: float
    #: The nose's half-width and its upper and lower half-heights (`YradN`, `ZradNU`, `ZradNL`).
    nose_y_radius_m: float
    nose_upper_radius_m: float
    nose_lower_radius_m: float
    #: The nose section's exponents above and below z = 0 (`PowNU`, `PowNL`).
    nose_upper_power: float
    nose_lower_power: float
    #: The aft body's length from the nose's top to the aft section (`XlenA`).
    aft_length_m: float
    #: The aft section's half-width and half-heights (`YradA`, `ZradAU`, `ZradAL`).
    aft_y_radius_m: float
    aft_upper_radius_m: float
    aft_lower_radius_m: float
    #: The aft section's exponents above and below z = 0 (`PowAU`, `PowAL`).
    aft_upper_power: float
    aft_lower_power: float


class RevolvedMode(Enum):
    """Which part of a revolved cross-section is swept around the axis (oml.md section 3.9)."""

    UPPER = "upper"
    LOWER = "lower"
    FLOW_THROUGH = "flow_through"


@dataclass(frozen=True, slots=True)
class Revolved:
    """A revolved cross-section, OpenVSP's body of revolution (oml.md section 3.9): one section in
    a plane through the axis, its width along the axis and its left-hand edge at the segment's
    origin. The upper or lower half of it, or in the flow-through mode all of it, held off the
    axis, is swept around the axis."""

    mode: RevolvedMode
    section: Section
    #: The flow-through ring's diameter, across the axis between the middles of the section's
    #: left-hand edges, and the section's tilt about that edge's middle, positive turning its far
    #: end toward the axis; OpenVSP's `Diameter` and `Angle`, which act in no other mode.
    diameter_m: float | None = None
    angle_rad: float | None = None


#: The kinds of segment that are not lofts, each written as a table of its own name (oml.md
#: section 3.11, OQ-DES-OML66).
Kind = Pod | Ellipsoid | Cobra | Revolved
KIND_TABLES: dict[str, type] = {
    "pod": Pod,
    "ellipsoid": Ellipsoid,
    "cobra": Cobra,
    "revolved": Revolved,
}

#: A Cobra's thirteen fields, which are its file keys, in OpenVSP's order.
COBRA_FIELDS = tuple(Cobra.__dataclass_fields__)
#: Those that are exponents.
COBRA_POWERS = (
    "x_power",
    "nose_upper_power",
    "nose_lower_power",
    "aft_upper_power",
    "aft_lower_power",
)
#: Those that are lengths along the body, which OpenVSP cannot take as zero: it crashes at a nose
#: length of 0 and refuses an aft length of 0 (measured 2026-12-17, OpenVSP 3.50.5).
COBRA_LENGTHS = ("nose_x_radius_m", "aft_length_m")


def _cobra_upper_is_lower(c: Cobra) -> bool:
    return (
        c.nose_upper_radius_m == c.nose_lower_radius_m
        and c.aft_upper_radius_m == c.aft_lower_radius_m
        and c.nose_upper_power == c.nose_lower_power
        and c.aft_upper_power == c.aft_lower_power
    )


def _cobra_square(c: Cobra) -> bool:
    """Whether every section's half-width equals its half-heights, above and below, so that each
    section is symmetric about the diagonal planes y = +-z."""
    return (
        _cobra_upper_is_lower(c)
        and c.nose_y_radius_m == c.nose_upper_radius_m
        and c.aft_y_radius_m == c.aft_upper_radius_m
    )


def kind_symmetric_about(kind: Kind, normal: tuple[float, float, float]) -> bool:
    """Whether the kind is symmetric about the plane through its axis with this unit normal. A pod
    and a revolved cross-section are round about their axis; an ellipsoid is symmetric about y = 0 and z = 0, and about every plane
    through its axis only where its y and z radii are equal. A Cobra is symmetric about y = 0;
    about z = 0 where its upper and lower radii and exponents are equal; about y = +-z where its
    half-widths equal those too; and about every plane through its axis where, besides, every
    exponent is 2, so that every section is a circle (oml.md section 3.11)."""
    _nx, ny, nz = normal
    if isinstance(kind, Pod | Revolved):
        return True
    if isinstance(kind, Ellipsoid):
        _a, b, c = kind.radii_m
        return b == c or abs(ny) <= NORMAL_TOL or abs(nz) <= NORMAL_TOL
    if abs(nz) <= NORMAL_TOL:
        return True
    if abs(ny) <= NORMAL_TOL:
        return _cobra_upper_is_lower(kind)
    if not _cobra_square(kind):
        return False
    if abs(abs(ny) - abs(nz)) <= NORMAL_TOL:
        return True
    return all(getattr(kind, f) == ELLIPSE_POWER for f in COBRA_POWERS)


def cobra_refusal(c: Cobra) -> tuple[str, str] | None:
    """Why the definition cannot hold this Cobra, as its field and the reason, or None. The reader
    and the import both refuse on it. Radii may be 0, as OpenVSP takes them (a zero nose radius
    makes that outline a line from the tip, a zero aft radius a pointed end), but the body must keep
    a width and a height somewhere."""
    low, high = COBRA_POWER_RANGE
    for f in COBRA_FIELDS:
        x = getattr(c, f)
        if f in COBRA_POWERS and not low <= x <= high:
            return f, f"must be from {low!r} to {high!r}, not {x!r}: the range OpenVSP holds"
        if f in COBRA_LENGTHS and x <= 0.0:
            return f, f"must be > 0, not {x!r}: OpenVSP cannot build a Cobra with it 0"
        if f not in COBRA_POWERS and x < 0.0:
            return f, f"must be >= 0, not {x!r}"
    if c.nose_y_radius_m == 0.0 and c.aft_y_radius_m == 0.0:
        return "nose_y_radius_m", "and aft_y_radius_m are both 0: the Cobra has no width"
    heights = (
        c.nose_upper_radius_m,
        c.nose_lower_radius_m,
        c.aft_upper_radius_m,
        c.aft_lower_radius_m,
    )
    if not any(heights):
        return "nose_upper_radius_m", "and every other half-height are 0: the Cobra has no height"
    return None


def kind_symmetry(kind: Kind) -> str:
    """The planes a kind is symmetric about, in words, for a refusal."""
    if isinstance(kind, Ellipsoid):
        return "with its y and z radii different it is symmetric about y = 0 and z = 0 only"
    if isinstance(kind, Cobra):
        return (
            "a Cobra is symmetric about y = 0; about z = 0 only where its upper and lower radii and "
            "exponents are equal; about y = +-z only where its half-widths equal those; and about "
            "another plane only where, besides, every exponent is 2"
        )
    return "it is symmetric about every plane through its axis"


@dataclass(frozen=True, slots=True)
class Segment:
    """One segment of the definition (oml.md section 2.1): a loft, one OpenVSP fuselage
    component, or, where `kind` is set, one of OpenVSP's other bodies with no stations (section
    3.11). It carries the definition's limits, which the file holds once for every segment, so
    that it builds on its own."""

    name: str
    stations: tuple[Station, ...]
    mirror_planes: tuple[MirrorPlane, ...]
    limits: Limits | None
    #: OpenVSP's analysis facets around each section. Not part of the shape: the analyst's, kept
    #: so that it survives a round trip through a `.vsp3` (oml.md section 2.1).
    points_round: int
    copies: Copies = NO_COPIES
    #: A round run of circles (oml.md section 3.9): built by revolving the loft's outline on one
    #: side of the axis, which the reader allows only where `round_refusal` finds nothing.
    round: bool = False
    #: Where the segment sits (oml.md section 2.1): turned about its own origin by these angles,
    #: about z, then y, then x of the fixed axes, then moved by the location, in its parent's frame
    #: or, without a parent, the model's. Its stations and mirror planes are in its own frame.
    location_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_rad: tuple[float, float, float] = (0.0, 0.0, 0.0)
    parent: str | None = None
    #: The body when the segment is not a loft, which then has no stations (oml.md section 3.11).
    kind: Kind | None = None
    #: OpenVSP's points along the whole body (`Tess_U`) of a kind without stations; a loft holds
    #: its points along on each span's last station instead.
    points_along: int | None = None
    #: Set for a stack, whose stations are each placed from the one before (oml.md section 3.11).
    stack: StackPolicy | None = None

    @property
    def moved(self) -> bool:
        """Whether any station sits other than where the loft lays it out: in a stack, or turned in
        a fuselage (oml.md section 3.11)."""
        return self.stack is not None or any(st.rotation_rad != NO_ROTATION for st in self.stations)


@dataclass(frozen=True, slots=True)
class Definition:
    """A shape: always a list of segments, one for a shape of one loft (oml.md section 2.1)."""

    name: str
    segments: tuple[Segment, ...]
    limits: Limits | None


def only_segment(definition: Definition) -> Segment:
    """The definition's one segment, for a consumer that takes one: the rendered views, whose
    sections are a segment's stations. The import, the export and the FreeCAD builder take every
    segment; a consumer of one refuses more rather than using part (oml.md section 2.1)."""
    if len(definition.segments) != 1:
        raise ValueError(
            f"{definition.name!r} holds {len(definition.segments)} segments; this takes a "
            "definition of one segment (oml.md section 2.1)"
        )
    return definition.segments[0]


# ------------------------------------------------------------------------- the symmetry cell

#: How far an imported section's center may be from a mirror plane and still be on it: far above a
#: `.vsp3`'s rounding, far below any offset a designer would mean.
CENTER_ROUNDING_M = 1e-9
_SIDES = tuple(Side)
_CORNERS = tuple(Corner)


def _from_cell(st: Station, planes: tuple[MirrorPlane, ...]) -> Station:
    """The station its cell's values make, every other value the reflection of one of them. A
    rectangle's skews and keystone, which the planes fix, are left for the reader to check. The
    center is held by the body's planes only, since a station's own symmetry is about its center."""
    cell = cell_of(planes, st.symmetry)
    if cell.whole:
        return st
    (y, z), _ = cell_of(planes).center(st.y_m, st.z_m)
    sc = st.section
    if isinstance(sc, SIZED) and (cell.diagonal or (cell.oblique and isinstance(sc, Ellipse))):
        sc = replace(sc, height_m=sc.width_m)
    if isinstance(sc, SuperEllipse) and (cell.diagonal or level_plane(cell)):
        z_power = sc.y_power if cell.diagonal else sc.z_power
        sc = replace(
            sc,
            z_power=z_power,
            lower_y_power=sc.y_power,
            lower_z_power=z_power,
            widest_height=0.0,
        )
    if isinstance(sc, Airfoil) and level_plane(cell):
        sc = _upper_twice(sc)
    if isinstance(sc, RoundedRectangle | SpiralRoundedRectangle):
        sc = replace(sc, corner_radius_m=_corners_from_cell(sc.corner_radius_m, cell))
    if isinstance(sc, SpiralRoundedRectangle):
        sc = replace(sc, transition_length_m=_corners_from_cell(sc.transition_length_m, cell))
    if isinstance(sc, FreeForm):
        stretch = cell.fold(_ring(sc))
        cell.check(stretch, sc.width_m, sc.height_m, not isinstance(sc, HermiteSpline))
        sc = _free_form(
            type(sc), sc.width_m, sc.height_m, cell.unfold(stretch, sc.width_m, sc.height_m)
        )
    controls = {d: _sides_from_cell(st.controls[d], cell) for d in Direction}
    return replace(st, y_m=y, z_m=z, section=sc, controls=controls)


def _upper_twice(section: Airfoil) -> Airfoil:
    """The airfoil with its upper surface's own values given to its lower one, or as it is where
    the two are alike already."""
    if is_level(section):
        return section
    if isinstance(section, Cst):
        return replace(section, lower=tuple(-a for a in section.upper))
    if isinstance(section, Wedge):
        upper = section.corner_t[-2 if section.upper_flat else -1 :]
        return replace(
            section,
            lower_position=section.upper_position,
            lower_flat=section.upper_flat,
            corner_t=(*(T_PERIOD - t for t in upper[::-1]), *upper),
        )
    return section


def _corners_from_cell(values: Mapping[Corner, float], cell: symmetry.Cell) -> dict[Corner, float]:
    return {c: values[_CORNERS[cell.corner_source(k)]] for k, c in enumerate(_CORNERS)}


def _sides_from_cell(
    sides: Mapping[Side, SideControls], cell: symmetry.Cell
) -> dict[Side, SideControls]:
    out = {}
    for k, side in enumerate(_SIDES):
        held, sign = cell.side_sources[k]
        c = sides[_SIDES[held]]
        slew = c.slew_rad
        out[side] = c if not slew or sign > 0 else replace(c, slew_rad=-slew)
    return out


def _planes_refusal(st: Station, planes: tuple[MirrorPlane, ...]) -> tuple[str, str] | None:
    """What of a station's own values its mirror planes and its own symmetry do not allow, as the
    field and the reason: a center off a plane, a rectangle skewed or keystoned about one, a slew a
    plane crosses."""
    cell, body = cell_of(planes, st.symmetry), cell_of(planes)
    _, fixed = body.center(st.y_m, st.z_m)
    for k, field in enumerate(("y_m", "z_m")):
        value = (st.y_m, st.z_m)[k]
        if k in fixed and body.center(st.y_m, st.z_m)[0][k] != value:
            return field, (
                f"is {value!r}, off {fixed[k]}: every mirror plane passes through the "
                "segment's x axis, and the section's center must lie on it (oml.md section 3.2)"
            )
    sc = st.section
    if isinstance(sc, RoundedRectangle | SpiralRoundedRectangle) and cell.oblique:
        return "section.type", _oblique_rectangle(cell.oblique)
    if isinstance(sc, SuperEllipse):
        if cell.oblique:
            return "section.type", _oblique_superellipse(cell.oblique)
        plane = cell.diagonal or level_plane(cell)
        if plane and not sc.even:
            return "section.type", (
                f"is a superellipse whose halves differ, which is not symmetric about {plane}"
            )
        if cell.diagonal and sc.z_power != sc.y_power:
            return "section.z_power", (
                f"is {sc.z_power!r} and y_power {sc.y_power!r}; {cell.diagonal} exchanges the two, "
                "so they must be equal"
            )
    if isinstance(sc, Airfoil):
        for name, n in cell.planes:
            if abs(n[0]) < symmetry.SAME:
                allowed, what = is_level(sc), "whose upper and lower surfaces differ"
            else:
                allowed = abs(n[1]) < symmetry.SAME and is_upright(sc)
                what = (
                    "whose front and rear differ" if abs(n[1]) < symmetry.SAME else "of one chord"
                )
            if not allowed:
                return "section.type", (
                    f"is a {TYPE_NAMES[type(sc)]} {what}, which is not symmetric about {name}"
                )
    if isinstance(sc, RoundedRectangle):
        upright = next((name for name, n in cell.planes if min(map(abs, n)) < symmetry.SAME), None)
        level = level_plane(cell)
        for field, skew in (("skew", sc.skew), ("vskew", sc.vskew)):
            if skew != 0.0 and upright:
                return "section." + field, (
                    f"is {skew!r}, and {upright} allows only 0: a skewed rectangle "
                    "is not symmetric about it"
                )
        if cell.diagonal and sc.vskew != sc.skew:
            return "section.vskew", (
                f"is {sc.vskew!r} and skew {sc.skew!r}; {cell.diagonal} exchanges "
                "the two, so they must be equal"
            )
        if sc.keystone != DEFAULT_KEYSTONE and (level or cell.diagonal):
            return "section.keystone", (
                f"is {sc.keystone!r}, and {level or cell.diagonal} allows only "
                f"{DEFAULT_KEYSTONE!r}: a section whose top and bottom widths differ is not "
                "symmetric about it"
            )
    return crossed_slew(st, cell)


def crossed_slew(st: Station, cell: symmetry.Cell) -> tuple[str, str] | None:
    """Why a slew on a side whose middle a plane crosses carries the body off that plane, as the
    field and what is wrong with it; None where no side has one."""
    for d in Direction:
        for k, side in enumerate(_SIDES):
            plane = cell.no_slew[k]
            if plane and st.controls[d][side].slew_rad:
                return f"controls.{d.value}.{side.value}.slew_rad", (
                    f"is {st.controls[d][side].slew_rad!r}, and {plane} allows the {side.value} "
                    "side none: a slew there would carry the loft off the plane (oml.md section "
                    "3.2)"
                )
    return None


def off_planes(st: Station, planes: tuple[MirrorPlane, ...]) -> tuple[str, str] | None:
    """Why a station's turns, or a stack's section's offset from the one before, carry the body off a
    mirror plane, as the field and what is wrong; None where they do not. Every section's place has
    to map each plane to itself and each of its two sides to its own (oml.md section 3.11)."""
    turn, offset = placement.step(st.delta_m or NO_ROTATION, st.rotation_rad)
    for plane in planes:
        n = np.array(plane.normal)
        moved = abs(float(offset @ n)) > SAME_PLACE * float(np.linalg.norm(offset))
        if moved or float(np.linalg.norm(turn @ n - n)) > SAME_PLACE:
            return "delta_m" if moved else "rotation_rad", (
                f"moves the section off mirror plane {plane.name!r}; every section has to stand "
                "across the body's planes (oml.md section 3.11)"
            )
    return None


def level_plane(cell: symmetry.Cell) -> str | None:
    """The plane of the cell, if any, that exchanges top and bottom."""
    return next((name for name, n in cell.planes if abs(n[0]) < symmetry.SAME), None)


def _oblique_superellipse(plane: str) -> str:
    return (
        f"is a superellipse, which is not symmetric about {plane}: only its own axes, or, where its "
        "width and height and its exponents are equal, the planes between them, can be given"
    )


def _oblique_rectangle(plane: str) -> str:
    return (
        f"is a rectangle, which is not symmetric about {plane}: only the planes "
        "through its side midpoints, or a square's through its corners, can be given"
    )


def mirrored(segment: Segment) -> Segment:
    """The segment with every station's values outside its symmetry cell replaced by the reflections
    of those inside, for an import, whose source gives both and rounds them apart. A free-form
    section's Bezier segments are cut where a plane crosses them, which moves nothing. Raises
    ValueError, naming the station, where the cell's values themselves break a plane's symmetry."""
    cell = cell_of(segment.mirror_planes)  # the body's, which holds the stations' centers
    out = []
    for st in segment.stations:
        center, _ = cell.center(st.y_m, st.z_m)
        if max(abs(center[0] - st.y_m), abs(center[1] - st.z_m)) <= CENTER_ROUNDING_M:
            st = replace(st, y_m=center[0], z_m=center[1])
        refusal = _planes_refusal(st, segment.mirror_planes)
        if refusal is not None:
            raise ValueError(f"station {st.name!r}: {refusal[0]}: {refusal[1]}")
        try:
            out.append(_from_cell(st, segment.mirror_planes))
        except symmetry.CellError as e:
            raise ValueError(f"station {st.name!r}: section.{e.field} {e}") from e
    return replace(segment, stations=tuple(out))


#: How far, in its own unit, a value may lie from its image for a station to be symmetric: far
#: above a `.vsp3`'s rounding, far below any difference a designer would mean.
SAME_VALUE = 1e-12


def _same_section(a: Section, b: Section) -> bool:
    """Whether `b`, the section `a`'s cell makes, is `a` to rounding. A Bezier ring may have gained
    ends where planes cut it, so `a`'s ends are looked for among `b`'s."""
    if isinstance(a, Airfoil):
        return a == b  # its values are its own type's, each of which OpenVSP holds exactly
    if isinstance(a, FreeForm) and isinstance(b, FreeForm):
        step = 3 if isinstance(a, BezierSpline) else 1
        ends = [(t, *b.points[step * k]) for k, t in enumerate(b.t)]
        return all(
            any(
                max(abs(u - v) for u, v in zip((t, *a.points[step * k]), end, strict=True))
                <= SAME_VALUE
                for end in ends
            )
            for k, t in enumerate(a.t)
        )
    flat = []
    for section in (a, b):
        values: list[float] = []
        for field in getattr(type(section), "__dataclass_fields__", {}):
            v = getattr(section, field)
            values += [v[c] for c in Corner] if isinstance(v, Mapping) else [float(v)]
        flat.append(values)
    return all(abs(u - v) <= SAME_VALUE for u, v in zip(*flat, strict=True))


def named_symmetry(
    st: Station, planes: tuple[MirrorPlane, ...], tied: set[StationSymmetry]
) -> Station:
    """The station naming those of the symmetries `tied` in its source that the body's planes do
    not give it already and its own values have. A source may tie only some of a section's values,
    as OpenVSP does: a skewed rectangle with its radii tied has no symmetry to name."""
    left = tied - given_by_planes(cell_of(planes))
    for named in (StationSymmetry.BOTH, *_PARTS[StationSymmetry.BOTH]):
        if not set(_PARTS[named]) <= left:
            continue
        out = replace(st, symmetry=named)
        try:
            if _planes_refusal(out, planes) is not None:
                continue
            made = _from_cell(out, planes)
        except symmetry.CellError:
            continue  # this symmetry and the body's planes leave no cell
        if made.controls == st.controls and _same_section(st.section, made.section):
            return out
    return st


# ------------------------------------------------------------------------------------- reading


#: The keys of a 5-digit or 16-series mean line's lift and of where a mean line is highest.
LIFT = "lift_coefficient"
CAMBER_AT = "camber_position"


class _Reader:
    """Reads one file, knowing where it is, so that every refusal can say so."""

    def __init__(self, source: str):
        self.source = source
        self.segment: str | None = None
        self.station: str | None = None
        #: Whether the segment is a stack, whose sections may be left facing backward.
        self.stack: StackPolicy | None = None
        #: The body's mirror planes, their cell, and the cell of the station being read.
        self.planes: tuple[MirrorPlane, ...] = ()
        self.body_cell = self.cell = symmetry.cell(())

    def outside(self, field: str, plane: str, why: str) -> DefinitionError:
        return self.fail(
            field,
            f"is outside the symmetry cell: {plane} {why}; remove it (oml.md section 2.3)",
        )

    def fail(self, field: str | None, message: str) -> DefinitionError:
        return DefinitionError(self.source, self.station, field, message, self.segment)

    def keys(self, table: Mapping[str, object], allowed: Sequence[str], prefix: str) -> None:
        for key in table:
            if key not in allowed:
                raise self.fail(prefix + key, f"is not a key here; expected one of {list(allowed)}")

    def table(self, value: object, field: str) -> Mapping[str, object]:
        if not isinstance(value, dict):
            raise self.fail(field, "must be a table")
        return value

    def number(self, value: object, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.fail(field, f"must be a number, not {value!r}")
        if not math.isfinite(value):
            raise self.fail(field, f"must be finite, not {value!r}")
        return float(value)

    def positive(self, value: object, field: str) -> float:
        x = self.number(value, field)
        if x <= 0.0:
            raise self.fail(field, f"must be > 0, not {x!r}")
        return x

    def integer(self, value: object, field: str, bounds: tuple[int, int]) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise self.fail(field, f"must be an integer, not {value!r}")
        if not bounds[0] <= value <= bounds[1]:
            raise self.fail(field, f"must be from {bounds[0]} to {bounds[1]}, not {value!r}")
        return value

    def string(self, value: object, field: str) -> str:
        if not isinstance(value, str) or not value:
            raise self.fail(field, "must be a non-empty string")
        return value

    def required(self, table: Mapping[str, object], key: str, prefix: str) -> object:
        if key not in table:
            raise self.fail(prefix + key, "is required")
        return table[key]

    # ------------------------------------------------------------------------- the whole file

    def definition(self, data: Mapping[str, object]) -> Definition:
        self.keys(data, ("format", "name", "limits", "segment"), "")
        fmt = self.required(data, "format", "")
        if isinstance(fmt, bool) or fmt != FORMAT:
            raise self.fail("format", f"is {fmt!r}; this reader knows format {FORMAT}")
        name = self.string(self.required(data, "name", ""), "name")
        limits = self.limits(data["limits"]) if "limits" in data else None
        raw = self.required(data, "segment", "")
        if not isinstance(raw, list) or not raw:
            raise self.fail("segment", "must be an array of at least one segment")
        segments: list[Segment] = []
        for i, entry in enumerate(raw):
            segments.append(self.segment_entry(entry, i, segments, limits))
        self.parents(segments)
        self.segment = None
        return Definition(name, tuple(segments), limits)

    def parents(self, segments: Sequence[Segment]) -> None:
        """Each parent is another segment of the definition, and no chain of parents loops back,
        so that every segment's placement composes up a chain that ends (oml.md section 2.1)."""
        names = {sg.name: sg for sg in segments}
        for sg in segments:
            self.segment = sg.name
            if sg.parent is None:
                continue
            if sg.parent not in names:
                raise self.fail("parent", f"{sg.parent!r} is not a segment of this definition")
            seen = [sg.name]
            above = sg.parent
            while above is not None:
                if above in seen:
                    chain = " -> ".join([*seen, above])
                    raise self.fail("parent", f"the chain of parents loops: {chain}")
                seen.append(above)
                above = names[above].parent

    def segment_entry(
        self, entry: object, index: int, before: Sequence[Segment], limits: Limits | None
    ) -> Segment:
        self.segment = f"#{index}"
        t = self.table(entry, "segment")
        name = self.string(self.required(t, "name", ""), "name")
        self.segment = name
        if any(sg.name == name for sg in before):
            raise self.fail("name", "is used by an earlier segment")
        self.keys(
            t,
            (
                "name",
                "round",
                "location_m",
                "rotation_rad",
                "parent",
                "tessellation",
                "mirror_plane",
                "copies",
                "stack",
                "station",
                *KIND_TABLES,
            ),
            "",
        )
        location = self.vector3(t.get("location_m", [0.0, 0.0, 0.0]), "location_m")
        rotation = self.vector3(t.get("rotation_rad", [0.0, 0.0, 0.0]), "rotation_rad")
        parent = self.string(t["parent"], "parent") if "parent" in t else None
        if parent == name:
            raise self.fail("parent", "names the segment itself")
        kinds = [k for k in KIND_TABLES if k in t]
        if len(kinds) > 1:
            raise self.fail(kinds[1], f"a segment is one kind, and this one also holds {kinds[0]}")
        if kinds and "station" in t:
            raise self.fail(
                "station",
                f"a segment with a {kinds[0]} table is that kind, with no stations; a segment "
                "with stations is a loft (oml.md section 3.11)",
            )
        if not kinds and "station" not in t:
            raise self.fail(
                "station",
                "is required: a segment holds stations, as a loft, or one table naming its kind, "
                f"one of {list(KIND_TABLES)} (oml.md section 3.11)",
            )
        is_round = t.get("round", False)
        if not isinstance(is_round, bool):
            raise self.fail("round", f"must be true or false, not {is_round!r}")
        if kinds and "round" in t:
            raise self.fail(
                "round", f"declares a round run of a loft's stations; a {kinds[0]} has none"
            )
        self.stack = self.stack_policy(t["stack"]) if "stack" in t else None
        if self.stack is not None and kinds:
            raise self.fail("stack", f"places stations, and a {kinds[0]} has none")
        if self.stack is not None and is_round:
            raise self.fail("round", "declares a round run along one straight axis, not a stack")
        planes = self.mirror_planes(t.get("mirror_plane", []))
        copies = self.copies(t["copies"], planes) if "copies" in t else NO_COPIES
        if kinds:
            kind = self.kind(kinds[0], t[kinds[0]], limits)
            for plane in planes:
                if not kind_symmetric_about(kind, plane.normal):
                    raise self.fail(
                        "mirror_plane.normal",
                        f"of plane {plane.name!r}: the {kinds[0]} is not symmetric about it; "
                        f"{kind_symmetry(kind)} (oml.md section 3.11)",
                    )
            points_round, points_along = self.kind_tessellation(
                self.required(t, "tessellation", ""), kind
            )
            return Segment(
                name,
                (),
                planes,
                limits,
                points_round,
                copies,
                False,
                location,
                rotation,
                parent,
                kind,
                points_along,
            )
        points_round = self.tessellation(self.required(t, "tessellation", ""))
        try:
            self.planes, self.body_cell = planes, cell_of(planes)
        except symmetry.CellError as e:
            raise self.fail("mirror_plane", str(e)) from e
        raw = t["station"]
        if not isinstance(raw, list) or len(raw) < 2:
            raise self.fail("station", "must be an array of at least two stations")
        stations: list[Station] = []
        at = placement.IDENTITY
        for i, entry in enumerate(raw):
            stations.append(self.station_entry(entry, i, len(raw), stations, limits, at))
            step = self.step(stations[-1])
            if self.stack is not None and i:
                at = placement.compose(at, step)
        for point, neighbor, d in (
            (stations[0], stations[1], Direction.NEXT),
            (stations[-1], stations[-2], Direction.PREVIOUS),
        ):
            if is_flat_point_end(point, neighbor, d):
                self.station = point.name
                raise self.fail(
                    "section.type",
                    f"a point in the plane of station {neighbor.name!r}, at +-90 degrees with no "
                    "curvature, is not a way to write a flat end: remove this station and give "
                    f'{neighbor.name!r} a closure with type = "flat" (oml.md section 2.3)',
                )
        if is_round:
            refusal = round_refusal(stations)
            if refusal is not None:
                self.station = refusal[0]
                raise self.fail(refusal[1], refusal[2])
        self.station = None
        return Segment(
            name,
            tuple(stations),
            planes,
            limits,
            points_round,
            copies,
            is_round,
            location,
            rotation,
            parent,
            stack=self.stack,
        )

    def stack_policy(self, value: object) -> StackPolicy:
        t = self.table(value, "stack")
        self.keys(t, ("policy",), "stack.")
        policy, names = t.get("policy", StackPolicy.FREE.value), [p.value for p in StackPolicy]
        if policy not in names:
            raise self.fail("stack.policy", f"{policy!r} is not one of {names}")
        return StackPolicy(policy)

    def step(self, st: Station) -> placement.Placement:
        """A stack's section's move from the one before, refused where it, or a fuselage's station's
        turn, leaves a mirror plane."""
        refusal = off_planes(st, self.planes)
        if refusal is not None:
            raise self.fail(*refusal)
        return placement.step(st.delta_m or NO_ROTATION, st.rotation_rad)

    def kind(self, table: str, value: object, limits: Limits | None) -> Kind:
        if table == "revolved":
            return self.revolved(value, limits)
        readers = {"pod": self.pod, "ellipsoid": self.ellipsoid, "cobra": self.cobra}
        return readers[table](value)

    def revolved(self, value: object, limits: Limits | None) -> Revolved:
        t = self.table(value, "revolved")
        mode_name = self.string(self.required(t, "mode", "revolved."), "revolved.mode")
        modes = {m.value: m for m in RevolvedMode}
        if mode_name not in modes:
            raise self.fail("revolved.mode", f"must be one of {list(modes)}, not {mode_name!r}")
        mode = modes[mode_name]
        ring = mode is RevolvedMode.FLOW_THROUGH
        for key in ("diameter_m", "angle_rad"):
            if key in t and not ring:
                raise self.fail(
                    f"revolved.{key}",
                    f"acts in the {RevolvedMode.FLOW_THROUGH.value} mode only; this is "
                    f"{mode_name!r} (oml.md section 3.9)",
                )
        self.keys(t, ("mode", "diameter_m", "angle_rad", "section"), "revolved.")
        # The one section is its own, with no mirror plane of the body through it.
        self.cell = symmetry.cell(())
        held = self.required(t, "section", "revolved.")
        airfoil = self.airfoil(self.table(held, "section"))
        section = self.section(held, True, limits) if airfoil is None else airfoil
        if isinstance(section, Point):
            raise self.fail("section.type", "a point has no outline to revolve")
        if not ring:
            return Revolved(mode, section)
        field = "revolved.diameter_m"
        diameter = self.number(self.required(t, "diameter_m", "revolved."), field)
        if diameter < 0.0:
            raise self.fail(field, f"must be >= 0, not {diameter!r}")
        angle = self.number(t.get("angle_rad", 0.0), "revolved.angle_rad")
        if abs(angle) > math.pi:
            raise self.fail("revolved.angle_rad", f"must be from -pi to pi, not {angle!r}")
        return Revolved(mode, section, diameter, angle)

    def cobra(self, value: object) -> Cobra:
        """OpenVSP's thirteen parameters, each under its field name. Radii may be 0, as OpenVSP
        takes them (a zero nose radius makes that outline a line from the tip, a zero aft radius
        a pointed end), but the body must keep a width and a height somewhere."""
        t = self.table(value, "cobra")
        self.keys(t, COBRA_FIELDS, "cobra.")
        values = {f: self.number(self.required(t, f, "cobra."), f"cobra.{f}") for f in COBRA_FIELDS}
        c = Cobra(**values)
        refusal = cobra_refusal(c)
        if refusal is not None:
            raise self.fail(f"cobra.{refusal[0]}", refusal[1])
        return c

    def ellipsoid(self, value: object) -> Ellipsoid:
        t = self.table(value, "ellipsoid")
        self.keys(t, ("radii_m",), "ellipsoid.")
        field = "ellipsoid.radii_m"
        a, b, c = self.vector3(self.required(t, "radii_m", "ellipsoid."), field)
        for r in (a, b, c):
            if r <= 0.0:
                raise self.fail(field, f"must be > 0 each, not {r!r}")
        return Ellipsoid((a, b, c))

    def pod(self, value: object) -> Pod:
        t = self.table(value, "pod")
        self.keys(t, ("length_m", "fineness_ratio"), "pod.")
        length = self.positive(self.required(t, "length_m", "pod."), "pod.length_m")
        field = "pod.fineness_ratio"
        fineness = self.number(self.required(t, "fineness_ratio", "pod."), field)
        low, high = POD_FINENESS_RANGE
        if not low <= fineness <= high:
            raise self.fail(
                field, f"must be from {low!r} to {high!r}, OpenVSP's range, not {fineness!r}"
            )
        return Pod(length, fineness)

    def kind_tessellation(self, value: object, kind: Kind) -> tuple[int, int]:
        """A kind's points around and along the whole body, OpenVSP's `Tess_W` and `Tess_U`: a pod,
        an ellipsoid and a Cobra all take 4k + 1 points around (measured 2026-12-17). A revolved
        cross-section has the two the other way about: its points along follow its section, and
        those are the 4k + 1."""
        if isinstance(kind, Revolved):
            return self.revolved_tessellation(value)
        t = self.table(value, "tessellation")
        self.keys(t, ("points_round", "points_along"), "tessellation.")
        field = "tessellation.points_round"
        n = self.integer(
            self.required(t, "points_round", "tessellation."), field, KIND_POINTS_ROUND_RANGE
        )
        if (n - 1) % KIND_POINTS_ROUND_STEP:
            raise self.fail(
                field,
                f"is {n}; OpenVSP takes only 4k + 1 points around a pod, an ellipsoid or a Cobra and "
                "would round it up",
            )
        along = self.integer(
            self.required(t, "points_along", "tessellation."),
            "tessellation.points_along",
            POINTS_ALONG_RANGE,
        )
        return n, along

    def revolved_tessellation(self, value: object) -> tuple[int, int]:
        t = self.table(value, "tessellation")
        self.keys(t, ("points_round", "points_along"), "tessellation.")
        around = self.integer(
            self.required(t, "points_round", "tessellation."),
            "tessellation.points_round",
            POINTS_ALONG_RANGE,
        )
        field = "tessellation.points_along"
        n = self.integer(
            self.required(t, "points_along", "tessellation."), field, KIND_POINTS_ROUND_RANGE
        )
        if (n - 1) % KIND_POINTS_ROUND_STEP:
            raise self.fail(
                field,
                f"is {n}; OpenVSP takes only 4k + 1 points along a revolved section and would "
                "round it up",
            )
        return around, n

    def vector3(self, value: object, field: str) -> tuple[float, float, float]:
        if not isinstance(value, list) or len(value) != 3:
            raise self.fail(field, "must be three numbers")
        x, y, z = (self.number(c, field) for c in value)
        return (x, y, z)

    def tessellation(self, value: object) -> int:
        t = self.table(value, "tessellation")
        self.keys(t, ("points_round",), "tessellation.")
        field = "tessellation.points_round"
        n = self.integer(
            self.required(t, "points_round", "tessellation."), field, POINTS_ROUND_RANGE
        )
        if (n - 1) % POINTS_ROUND_STEP:
            raise self.fail(
                field,
                f"is {n}; OpenVSP takes only 8k + 1 points around and would round it up",
            )
        return n

    def limits(self, value: object) -> Limits:
        t = self.table(value, "limits")
        self.keys(t, ("min_corner_radius_m", "max_setback_m"), "limits.")
        return Limits(
            self.positive(
                self.required(t, "min_corner_radius_m", "limits."), "limits.min_corner_radius_m"
            ),
            self.positive(self.required(t, "max_setback_m", "limits."), "limits.max_setback_m"),
        )

    def mirror_planes(self, value: object) -> tuple[MirrorPlane, ...]:
        if not isinstance(value, list):
            raise self.fail("mirror_plane", "must be an array of tables")
        planes: list[MirrorPlane] = []
        for entry in value:
            t = self.table(entry, "mirror_plane")
            self.keys(t, ("name", "normal"), "mirror_plane.")
            name = self.string(self.required(t, "name", "mirror_plane."), "mirror_plane.name")
            if any(p.name == name for p in planes):
                raise self.fail("mirror_plane.name", f"{name!r} is used twice")
            raw = self.required(t, "normal", "mirror_plane.")
            if not isinstance(raw, list) or len(raw) != 3:
                raise self.fail("mirror_plane.normal", "must be three numbers")
            n = tuple(self.number(c, "mirror_plane.normal") for c in raw)
            length = math.sqrt(sum(c * c for c in n))
            if abs(length - 1.0) > NORMAL_TOL:
                raise self.fail(
                    "mirror_plane.normal", f"of plane {name!r} has length {length!r}, not 1"
                )
            if abs(n[0]) > NORMAL_TOL:
                raise self.fail(
                    "mirror_plane.normal",
                    f"of plane {name!r} has x component {n[0]!r}: the plane must "
                    "contain the body axis",
                )
            planes.append(MirrorPlane(name, (n[0], n[1], n[2])))
        return tuple(planes)

    def copies(self, value: object, mirror_planes: Sequence[MirrorPlane]) -> Copies:
        t = self.table(value, "copies")
        self.keys(t, ("planes", "axis", "axis_count"), "copies.")
        raw = t.get("planes", [])
        if not isinstance(raw, list):
            raise self.fail("copies.planes", "must be an array of normals")
        normals: list[tuple[float, float, float]] = []
        for entry in raw:
            n = self.coordinate_axis(entry, "copies.planes")
            if n in normals:
                raise self.fail("copies.planes", f"names the plane normal to {list(n)} twice")
            for plane in mirror_planes:
                if all(
                    abs(abs(a) - abs(b)) <= NORMAL_TOL for a, b in zip(plane.normal, n, strict=True)
                ):
                    raise self.fail(
                        "copies.planes",
                        f"the plane normal to {list(n)} is mirror plane {plane.name!r}: the body "
                        "meets its copy there along a crease, not square, so a copy's plane is "
                        "never a mirror plane (oml.md section 3.2)",
                    )
            normals.append(n)
        for key, other in (("axis", "axis_count"), ("axis_count", "axis")):
            if key in t and other not in t:
                raise self.fail("copies." + other, f"is required with copies.{key}")
        axis = count = None
        if "axis" in t:
            axis = self.coordinate_axis(t["axis"], "copies.axis")
            count = self.integer(t["axis_count"], "copies.axis_count", AXIS_COUNT_RANGE)
        if not normals and axis is None:
            raise self.fail("copies", "holds no plane and no axis; leave it out for no copies")
        return Copies(tuple(sorted(normals, key=COORDINATE_AXES.index)), axis, count)

    def coordinate_axis(self, value: object, field: str) -> tuple[float, float, float]:
        """One of the coordinate axes, exactly: OpenVSP copies a component only in the
        coordinate planes and about the coordinate axes."""
        if not isinstance(value, list) or len(value) != 3:
            raise self.fail(field, "must be three numbers")
        n = [self.number(c, field) for c in value]
        for axis in COORDINATE_AXES:
            if all(abs(a - b) <= NORMAL_TOL for a, b in zip(n, axis, strict=True)):
                return axis
        raise self.fail(
            field,
            f"is {n}; OpenVSP copies only in the coordinate planes and about the coordinate "
            "axes, so it must be [1.0, 0.0, 0.0], [0.0, 1.0, 0.0] or [0.0, 0.0, 1.0]",
        )

    # --------------------------------------------------------------------------- a station

    def station_entry(
        self,
        entry: object,
        index: int,
        count: int,
        before: Sequence[Station],
        limits: Limits | None,
        at: placement.Placement = placement.IDENTITY,
    ) -> Station:
        """The station at `index`; in a stack, `at` is where the section before it sits."""
        self.station = f"#{index}"
        t = self.table(entry, "station")
        name = self.string(self.required(t, "name", ""), "name")
        self.station = name
        if any(s.name == name for s in before):
            raise self.fail("name", "is used by an earlier station")
        closing = self.stack is StackPolicy.LOOP and index == count - 1
        if closing:
            for key in ("section", "symmetry", "delta_m", "rotation_rad", "closure"):
                if key in t:
                    raise self.fail(
                        key,
                        "is not allowed on a loop's last station, which repeats the first one's "
                        "section and place (oml.md section 3.11)",
                    )
        self.keys(
            t,
            (
                "name",
                *(("x_m", "y_m", "z_m") if self.stack is None else ("delta_m",)),
                "rotation_rad",
                "continuity",
                "points_along",
                "symmetry",
                "section",
                "controls",
                "closure",
            ),
            "",
        )
        named = self.station_symmetry(t["symmetry"]) if "symmetry" in t else None
        if closing:
            named = before[0].symmetry
        self.cell = cell_of(self.planes, named)
        points_along = None
        if index == 0:
            if "points_along" in t:
                raise self.fail(
                    "points_along", "is not allowed on the first station: no span ends here"
                )
        else:
            points_along = self.integer(
                self.required(t, "points_along", ""), "points_along", POINTS_ALONG_RANGE
            )
        delta, turn = None, NO_ROTATION
        if self.stack is not None:
            delta, turn = self.move(t, index, at if closing else None)
            x = before[-1].x_m + math.hypot(*delta) if before else 0.0
        else:
            x = self.number(self.required(t, "x_m", ""), "x_m")
            if before and x < before[-1].x_m:
                raise self.fail("x_m", f"{x!r} is behind the previous station's {before[-1].x_m!r}")
            turn = self.turn(t)
        y = self.number(t.get("y_m", 0.0), "y_m")
        z = self.number(t.get("z_m", 0.0), "z_m")
        if self.body_cell.inclined:
            if "z_m" in t:
                raise self.outside("z_m", self.body_cell.inclined, "gives it from y_m")
            (_, z), _ = self.body_cell.center(y, z)
        continuity = t.get("continuity", 0)
        if isinstance(continuity, bool) or continuity not in (0, 1, 2):
            raise self.fail("continuity", f"must be 0, 1 or 2, not {continuity!r}")
        end = index in (0, count - 1)
        if end and continuity != 0:
            raise self.fail("continuity", "must be 0 at the first and last station")
        if closing:
            section = before[0].section
        else:
            section = self.section(self.required(t, "section", ""), end, limits)
            if self.stack is StackPolicy.LOOP and isinstance(section, Point):
                raise self.fail("section.type", "a loop has no end for a point to close")
        controls = self.controls(t.get("controls", {}), int(continuity))
        closure = OPEN
        if "closure" in t:
            if not end or isinstance(section, Point):
                raise self.fail(
                    "closure",
                    "is allowed only on the first or last station, and not on a point",
                )
            if self.stack is StackPolicy.LOOP:
                raise self.fail("closure", "a loop closes on itself and has no end to close")
            closure = self.closure(t["closure"])
        # An end station has one span, so its controls toward the missing neighbor mean nothing;
        # they are dropped, so that a definition equals itself after a trip through a .vsp3.
        if index == 0:
            controls[Direction.PREVIOUS] = dict.fromkeys(Side, UNSET)
        if index == count - 1:
            controls[Direction.NEXT] = dict.fromkeys(Side, UNSET)
        out = Station(
            name,
            x,
            y,
            z,
            int(continuity),
            section,
            controls,
            closure,
            points_along,
            named,
            delta,
            turn,
        )
        refusal = _planes_refusal(out, self.planes)
        if refusal is not None:
            raise self.fail(*refusal)
        return out

    def move(
        self,
        t: Mapping[str, object],
        index: int,
        closing: placement.Placement | None,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """A stack's section's offset and turns from the one before: none on the first, and on a
        loop's last, those back to the first from `closing`, where the one before it sits."""
        if closing is not None:
            return back_to_first(closing)
        if index == 0:
            for key in ("delta_m", "rotation_rad"):
                if key in t:
                    raise self.fail(key, "is not allowed on the first station: none is before it")
            return NO_ROTATION, NO_ROTATION
        delta = self.vector3(self.required(t, "delta_m", ""), "delta_m")
        return delta, self.turn(t)

    def turn(self, t: Mapping[str, object]) -> tuple[float, float, float]:
        turn = self.vector3(t.get("rotation_rad", list(NO_ROTATION)), "rotation_rad")
        if max(map(abs, turn)) > math.pi:
            raise self.fail("rotation_rad", f"{turn!r} is outside [-pi, pi]")
        return turn

    def station_symmetry(self, value: object) -> StationSymmetry:
        names = [s.value for s in StationSymmetry]
        if value not in names:
            raise self.fail("symmetry", f"{value!r} is not one of {names}")
        named = StationSymmetry(value)
        given = given_by_planes(self.body_cell)
        repeated = [p.value for p in _PARTS[named] if p in given]
        if repeated:
            raise self.fail(
                "symmetry",
                f"names {repeated}, which the segment's mirror planes give every station; "
                "name only what they do not (oml.md section 2.3)",
            )
        try:
            cell_of(self.planes, named)
        except symmetry.CellError as e:
            raise self.fail("symmetry", str(e)) from e
        return named

    def closure(self, value: object) -> Closure:
        t = self.table(value, "closure")
        self.keys(t, ("type", "length", "offset", "strength", "sweep"), "closure.")
        type_name = t.get("type", ClosureType.OPEN.value)
        names = [c.value for c in ClosureType]
        if type_name not in names:
            raise self.fail("closure.type", f"{type_name!r} is not one of {names}")
        kind = ClosureType(type_name)
        for key in t:
            if key != "type" and key not in CLOSURE_PARAMETERS[kind]:
                raise self.fail(
                    "closure." + key,
                    f"a {type_name} closure does not use it (oml.md section 2.3); remove the key",
                )
        out = {}
        for key, (lo, hi), default in (
            ("length", CLOSURE_LENGTH_RANGE, OPEN.length),
            ("offset", CLOSURE_OFFSET_RANGE, OPEN.offset),
            ("strength", CLOSURE_STRENGTH_RANGE, OPEN.strength),
        ):
            v = self.number(t.get(key, default), "closure." + key)
            if not lo <= v <= hi:
                raise self.fail("closure." + key, f"{v!r} is outside OpenVSP's [{lo}, {hi}]")
            out[key] = v
        sweep = t.get("sweep", False)
        if not isinstance(sweep, bool):
            raise self.fail("closure.sweep", "must be true or false")
        return closure(kind, out["length"], out["offset"], out["strength"], sweep)

    # ------------------------------------------------------------------------ cross-sections

    def section(self, value: object, end: bool, limits: Limits | None) -> Section:
        t = self.table(value, "section")
        type_name = self.required(t, "type", "section.")
        if RETIRED_CORNER_RULE in t:
            raise self.fail(
                "section." + RETIRED_CORNER_RULE,
                "is no longer a field: every corner spreads its sides' controls by the same "
                "quintic rule (oml.md section 3.3); remove the key",
            )
        if type_name not in SECTION_TYPES:
            raise self.fail(
                "section.type",
                f"{type_name!r} is not a supported type; supported: {list(SECTION_TYPES)}",
            )
        airfoil = self.airfoil(t)
        if airfoil is not None:
            return airfoil
        if type_name == "point":
            self.keys(t, ("type",), "section.")
            if not end:
                raise self.fail(
                    "section.type", "a point is allowed only at the first or last station"
                )
            return Point()
        if type_name == "circle":
            self.keys(t, ("type", "diameter_m"), "section.")
            return Circle(self.dimension(t, "diameter_m"))
        if type_name == "ellipse":
            self.keys(t, ("type", "width_m", "height_m"), "section.")
            w = self.dimension(t, "width_m")
            return Ellipse(w, self.height(t, w, self.cell.diagonal or self.cell.oblique))
        if type_name == "superellipse":
            return self.superellipse(t)
        if type_name.endswith("rounded_rectangle") and self.cell.oblique:
            raise self.fail("section.type", _oblique_rectangle(self.cell.oblique))
        if type_name == "rounded_rectangle":
            return self.rounded_rectangle(t)
        if type_name == "spiral_rounded_rectangle":
            return self.spiral(t, limits)
        return self.free_form(t, SECTION_TYPES[type_name])

    def superellipse(self, t: Mapping[str, object]) -> SuperEllipse:
        cell = self.cell
        if cell.oblique:
            raise self.fail("section.type", _oblique_superellipse(cell.oblique))
        self.keys(t, ("type", *SuperEllipse.__dataclass_fields__), "section.")
        plane = cell.diagonal or level_plane(cell)
        for key in ("lower_y_power", "lower_z_power", "widest_height"):
            if plane and key in t:
                raise self.outside(
                    "section." + key, plane, "makes the lower half the upper one's image"
                )
        if cell.diagonal and "z_power" in t:
            raise self.outside("section.z_power", cell.diagonal, "makes it y_power")
        w = self.dimension(t, "width_m")
        h = self.height(t, w, cell.diagonal)
        y_power = self.fraction(t, "y_power", *SUPER_POWER_RANGE)
        held = {"z_power": y_power} if cell.diagonal else t
        z_power = self.fraction(held, "z_power", *SUPER_POWER_RANGE)
        lower = {"lower_y_power": y_power, "lower_z_power": z_power, "widest_height": 0.0} | dict(t)
        return SuperEllipse(
            w,
            h,
            y_power,
            z_power,
            self.fraction(lower, "lower_y_power", *SUPER_POWER_RANGE),
            self.fraction(lower, "lower_z_power", *SUPER_POWER_RANGE),
            self.fraction(lower, "widest_height", *WIDEST_HEIGHT_RANGE),
        )

    def airfoil(self, t: Mapping[str, object]) -> Airfoil | None:
        """The section if it is an airfoil, or None if it is of another type or of none."""
        cls = SECTION_TYPES.get(str(t.get("type")))
        if cls is None or not issubclass(cls, Airfoil):
            return None
        names = cls.__dataclass_fields__
        self.keys(t, ("type", *names), "section.")
        level = level_plane(self.cell)
        for key in ("lower", "lower_position", "lower_flat"):
            if level and key in t:
                raise self.outside(
                    "section." + key, level, "makes the lower surface the upper one's image"
                )
        held: dict[str, object] = {"chord_m": self.dimension(t, "chord_m")}
        for key in ("sharp_trailing_edge", "inverted"):
            if key in names:
                value = (
                    t.get(key, False) if key == "inverted" else self.required(t, key, "section.")
                )
                if not isinstance(value, bool):
                    raise self.fail("section." + key, "must be true or false")
                held[key] = value
        if "thickness" in names:
            held["thickness"] = self.fraction(t, "thickness")
            if not held["thickness"]:
                raise self.fail("section.thickness", "must be > 0")
        if issubclass(cls, Naca4DigitModified | Naca5DigitModified):
            for key, (low, high) in (
                ("thickness_position", THICKNESS_POSITION_RANGE),
                ("leading_edge_index", LEADING_EDGE_INDEX_RANGE),
            ):
                held[key] = self.fraction(t, key, low, high)
        if issubclass(cls, NacaForm):
            held |= self.camber(t, cls)
        elif cls is KarmanTrefftz:
            held |= {
                "epsilon": self.fraction(t, "epsilon", *EPSILON_RANGE),
                "kappa": self.fraction(t, "kappa", *KAPPA_RANGE),
                "trailing_edge_angle_rad": self.fraction(
                    t, "trailing_edge_angle_rad", high=math.pi
                ),
            }
        elif cls is Naca6Series:
            held |= self.six_series(t)
        elif cls is Cst:
            held["upper"] = upper = self.coefficients(t, "upper")
            held["lower"] = tuple(-a for a in upper) if level else self.coefficients(t, "lower")
        elif cls is Wedge:
            held |= self.wedge(t, level is not None)
        make: Callable[..., Airfoil] = cls
        return make(**held)

    def fraction(
        self, t: Mapping[str, object], key: str, low: float = 0.0, high: float = 1.0
    ) -> float:
        value = self.number(self.required(t, key, "section."), "section." + key)
        if not low <= value <= high:
            raise self.fail("section." + key, f"must be from {low!r} to {high!r}, not {value!r}")
        return value

    def camber(self, t: Mapping[str, object], cls: type) -> dict[str, object]:
        """A NACA form's mean line: how high, and where it is highest if it is curved at all."""
        height = "camber" if issubclass(cls, Naca4Digit | Naca4DigitModified) else LIFT
        if height not in t:
            if CAMBER_AT in t:
                raise self.fail("section." + CAMBER_AT, f"needs a {height}")
            return {}
        held: dict[str, object] = {}
        if height == LIFT:
            held[height] = self.fraction(t, height, high=MAX_LIFT)
        else:
            held[height] = self.fraction(t, height, high=CAMBER_LIMIT)
            if held[height] == CAMBER_LIMIT:
                raise self.fail(
                    "section.camber", f"must be < {CAMBER_LIMIT}, where OpenVSP draws no camber"
                )
        if cls is Naca16Series or not held[height]:
            if CAMBER_AT in t:
                raise self.fail("section." + CAMBER_AT, "does not belong to this mean line")
            return held
        if height == LIFT:
            place = self.fraction(t, CAMBER_AT, high=FIVE_DIGIT_POSITION_LIMIT)
            if not 0.0 < place < FIVE_DIGIT_POSITION_LIMIT:
                raise self.fail(
                    "section." + CAMBER_AT, f"must be between 0 and {FIVE_DIGIT_POSITION_LIMIT!r}"
                )
        else:
            place = self.fraction(t, CAMBER_AT, *CAMBER_POSITION_RANGE)
        return held | {CAMBER_AT: place}

    def six_series(self, t: Mapping[str, object]) -> dict[str, object]:
        series = self.required(t, "series", "section.")
        if series not in SIX_SERIES:
            raise self.fail("section.series", f"must be one of {', '.join(SIX_SERIES)}")
        if self.fraction(t, "thickness") > SIX_SERIES_MAX_THICKNESS:
            raise self.fail("section.thickness", f"must be at most {SIX_SERIES_MAX_THICKNESS}")
        load = None
        if not str(series).endswith("A"):
            load = self.fraction(t, "uniform_load_to")
        elif "uniform_load_to" in t:
            raise self.fail(
                "section.uniform_load_to", f"does not belong to the {series} series' own mean line"
            )
        return {
            "series": series,
            "lift_coefficient": self.fraction(t, "lift_coefficient", high=SIX_SERIES_MAX_LIFT),
            "uniform_load_to": load,
            **self.curve(t),
        }

    def curve(self, t: Mapping[str, object]) -> dict[str, object]:
        """The curve a section given by points names, and what that curve needs (OQ-DES-OML51)."""
        name = self.required(t, "curve", "section.")
        try:
            curve = Curve(name)
        except ValueError:
            names = ", ".join(repr(c.value) for c in Curve)
            raise self.fail("section.curve", f"must be one of {names}, not {name!r}") from None
        held: dict[str, object] = {"curve": curve}
        for key, owner in (("distance", Curve.FAIRING), ("degree", Curve.CST)):
            if key in t and curve is not owner:
                raise self.fail("section." + key, f"belongs to the {owner.value!r} curve only")
        if curve is Curve.FAIRING:
            held["distance"] = self.fraction(t, "distance")
            if not held["distance"]:
                raise self.fail("section.distance", "must be > 0")
        if curve is Curve.CST:
            degree = self.required(t, "degree", "section.")
            low, high = CST_DEGREE_RANGE[0], CST_EXACT_DEGREE
            if isinstance(degree, bool) or not isinstance(degree, int) or not low <= degree <= high:
                raise self.fail("section.degree", f"must be a whole number from {low} to {high}")
            held["degree"] = degree
        return held

    def coefficients(self, t: Mapping[str, object], key: str) -> tuple[float, ...]:
        """A CST surface's coefficients, one more than its degree."""
        field = "section." + key
        raw = self.required(t, key, "section.")
        low, high = CST_DEGREE_RANGE
        if not isinstance(raw, list) or not low < len(raw) <= high + 1:
            raise self.fail(field, f"must be a list of {low + 1} to {high + 1} numbers")
        return tuple(self.number(v, field) for v in raw)

    def wedge(self, t: Mapping[str, object], level: bool) -> dict[str, object]:
        """A wedge's surfaces and its corners' t. In a level plane's cell the lower surface is the
        upper one's image, and `corner_t` lists the upper one's corners alone."""
        held: dict[str, float] = {}
        for side in ("upper",) if level else ("upper", "lower"):
            position = held[f"{side}_position"] = self.fraction(t, f"{side}_position")
            key = f"{side}_flat"
            flat = held[key] = self.fraction(t, key) if key in t else 0.0
            if 0.0 < flat <= WEDGE_MIN_FLAT:
                raise self.fail(
                    "section." + key,
                    f"is {flat!r}; OpenVSP draws none of {WEDGE_MIN_FLAT!r} or less, so leave it out",
                )
            if position + flat > 1.0:
                raise self.fail("section." + key, f"ends at {position + flat!r} of the chord")
        if level:
            held |= {f"lower_{key}": held[f"upper_{key}"] for key in ("position", "flat")}
        held["mean_height"] = self.fraction(t, "mean_height") if "mean_height" in t else 0.0
        default = wedge_corner_t(held["lower_flat"], held["upper_flat"])
        raw = t.get("corner_t")
        if raw is None:
            return {**held, "corner_t": default}
        field = "section.corner_t"
        count = len(default) // 2 if level else len(default)
        if not isinstance(raw, list) or len(raw) != count:
            raise self.fail(field, f"must be a list of {count} numbers, one for each corner")
        corner_t = tuple(self.number(v, field) for v in raw)
        if level:
            corner_t = (*(T_PERIOD - v for v in corner_t[::-1]), *corner_t)
        half = T_PERIOD / 2
        split = 2 if held["lower_flat"] else 1
        around = (0.0, *corner_t[:split], half, *corner_t[split:], T_PERIOD)
        if any(a >= b for a, b in zip(around[:-1], around[1:], strict=True)):
            raise self.fail(
                field,
                f"must rise from 0 to {T_PERIOD}, the lower surface's below {half} and the upper's "
                "above",
            )
        return {**held, "corner_t": corner_t}

    def dimension(self, t: Mapping[str, object], key: str) -> float:
        return self.positive(self.required(t, key, "section."), "section." + key)

    def height(self, t: Mapping[str, object], width: float, plane: str | None) -> float:
        """The section's height, which `plane`, where there is one, makes the width."""
        if plane is None:
            return self.dimension(t, "height_m")
        if "height_m" in t:
            raise self.outside("section.height_m", plane, "makes it the width")
        return width

    def per_corner(
        self, t: Mapping[str, object], key: str, minimum: float, strict: bool
    ) -> dict[Corner, float]:
        field = "section." + key
        raw = self.required(t, key, "section.")
        if isinstance(raw, dict):
            self.keys(raw, [c.value for c in Corner], field + ".")
            held = []
            for k, c in enumerate(Corner):
                plane = self.cell.corner_outside(k)
                if plane is None:
                    held.append(c)
                elif c.value in raw:
                    source = _CORNERS[self.cell.corner_source(k)].value
                    raise self.outside(f"{field}.{c.value}", plane, f"gives it from {source}")
            missing = [c.value for c in held if c.value not in raw]
            if missing:
                raise self.fail(field, f"gives no value for {missing}")
            values = _corners_from_cell(
                {c: self.number(raw[c.value], field) for c in held}, self.cell
            )
        else:
            values = dict.fromkeys(Corner, self.number(raw, field))
        for corner, v in values.items():
            if v < minimum or (strict and v == minimum):
                bound = ">" if strict else ">="
                raise self.fail(field, f"{corner.value} is {v!r}; it must be {bound} {minimum!r}")
        return values

    def rounded_rectangle(self, t: Mapping[str, object]) -> RoundedRectangle:
        self.keys(
            t,
            (
                "type",
                "width_m",
                "height_m",
                "corner_radius_m",
                "skew",
                "vskew",
                "keystone",
                "key_corner",
            ),
            "section.",
        )
        w = self.dimension(t, "width_m")
        h = self.height(t, w, self.cell.diagonal)
        radii = self.per_corner(t, "corner_radius_m", 0.0, strict=False)
        length = {Side.RIGHT: h, Side.LEFT: h, Side.BOTTOM: w, Side.TOP: w}
        for side, (a, b) in SIDE_CORNERS.items():
            if radii[a] + radii[b] > length[side]:
                raise self.fail(
                    "section.corner_radius_m",
                    f"{a.value} and {b.value} sum to {radii[a] + radii[b]!r}, more "
                    f"than the {side.value} side's {length[side]!r}",
                )
        keystone = self.number(t.get("keystone", DEFAULT_KEYSTONE), "section.keystone")
        if not 0.0 < keystone < 1.0:
            raise self.fail("section.keystone", f"must be in (0, 1), not {keystone!r}")
        key_corner = t.get("key_corner", True)
        if not isinstance(key_corner, bool):
            raise self.fail("section.key_corner", "must be true or false")
        skew = self.number(t.get("skew", 0.0), "section.skew")
        if self.cell.diagonal and "vskew" in t:
            raise self.outside("section.vskew", self.cell.diagonal, "makes it the skew")
        return RoundedRectangle(
            w,
            h,
            radii,
            skew,
            skew if self.cell.diagonal else self.number(t.get("vskew", 0.0), "section.vskew"),
            keystone,
            key_corner,
        )

    def spiral(self, t: Mapping[str, object], limits: Limits | None) -> SpiralRoundedRectangle:
        self.keys(
            t,
            (
                "type",
                "width_m",
                "height_m",
                "corner_radius_m",
                "transition_length_m",
            ),
            "section.",
        )
        if limits is None:
            raise self.fail("limits", "a spiral_rounded_rectangle needs the file's limits table")
        w = self.dimension(t, "width_m")
        h = self.height(t, w, self.cell.diagonal)
        field = "section.corner_radius_m"
        radii = self.per_corner(t, "corner_radius_m", 0.0, strict=True)
        for corner, r in radii.items():
            if r < limits.min_corner_radius_m:
                raise self.fail(
                    field,
                    f"the {corner.value} corner's radius R = {r!r} m is below "
                    f"limits.min_corner_radius_m R_min = {limits.min_corner_radius_m!r} m",
                )
        lengths = self.per_corner(t, "transition_length_m", 0.0, strict=True)
        # Every corner of this section turns a quarter turn: its sides are the rectangle's.
        for corner in Corner:
            setback = (
                radii[corner] * spiral.corner(lengths[corner] / radii[corner], math.pi / 2).setback
            )
            if setback > limits.max_setback_m:
                raise self.fail(
                    "section",
                    f"the {corner.value} corner's setback T = {setback!r} m exceeds "
                    f"limits.max_setback_m T_max = {limits.max_setback_m!r} m",
                )
            if setback > min(w, h) / 2:
                raise self.fail(
                    "section",
                    f"the {corner.value} corner's setback T = {setback!r} m reaches past the "
                    f"midpoint of a side, half of the {min(w, h)!r} m one",
                )
        return SpiralRoundedRectangle(w, h, radii, lengths)

    def free_form(self, t: Mapping[str, object], cls: type) -> FreeForm:
        bezier = cls is BezierSpline
        keys = ("type", "width_m", "height_m", "points", "t") + (("smooth",) if bezier else ())
        self.keys(t, keys, "section.")
        w = self.dimension(t, "width_m")
        h = self.height(t, w, self.cell.diagonal)
        # Around a whole section a Bezier curve closes on its first point, which is not repeated; a
        # cell's stretch does not close, and holds the point that ends its last segment.
        whole = self.cell.whole
        fewest = 3 if whole else 4 if bezier else 1
        raw_points = self.required(t, "points", "section.")
        if not isinstance(raw_points, list) or len(raw_points) < fewest:
            raise self.fail("section.points", f"must be an array of at least {fewest} points")
        points = []
        for p in raw_points:
            if not isinstance(p, list) or len(p) != 2:
                raise self.fail("section.points", f"{p!r} is not a pair of numbers")
            points.append(
                (self.number(p[0], "section.points"), self.number(p[1], "section.points"))
            )
        if bezier:
            over = 0 if whole else 1
            if len(points) % 3 != over:
                raise self.fail(
                    "section.points",
                    "a closed cubic Bezier curve has three points per segment"
                    if whole
                    else "a cubic Bezier curve from plane to plane has three points per segment "
                    "and one more",
                )
            ends = len(points) // 3 + over
        else:
            ends = len(points)
        raw_t = self.required(t, "t", "section.")
        if not isinstance(raw_t, list) or len(raw_t) != ends:
            raise self.fail(
                "section.t",
                f"must hold {ends} values, one per point"
                + (" ending a segment" if ends != len(points) else ""),
            )
        knot_t = tuple(self.number(v, "section.t") for v in raw_t)
        if any(b <= a for a, b in zip(knot_t, knot_t[1:], strict=False)) or (
            whole and (knot_t[0] != 0.0 or knot_t[-1] >= T_PERIOD)
        ):
            rule = f"start at 0 and increase strictly below {T_PERIOD}"
            raise self.fail(
                "section.t", f"must {rule if whole else 'increase strictly'}: {list(knot_t)}"
            )
        raw_smooth = t.get("smooth", [True] * ends)
        if bezier and (
            not isinstance(raw_smooth, list)
            or len(raw_smooth) != ends
            or not all(isinstance(s, bool) for s in raw_smooth)
        ):
            raise self.fail("section.smooth", f"must be {ends} booleans")
        ring = symmetry.Stretch(tuple(points), knot_t, tuple(raw_smooth) if bezier else None)
        if not whole:
            try:
                self.cell.check(ring, w, h, cls is not HermiteSpline)
            except symmetry.CellError as e:
                raise self.fail("section." + e.field, str(e)) from e
            ring = self.cell.unfold(ring, w, h)
            if len(ring.points) < 3:
                raise self.fail("section.points", "and their reflections are fewer than three")
        return _free_form(cls, w, h, ring)

    # --------------------------------------------------------------------------- loft controls

    def controls(self, value: object, continuity: int) -> dict[Direction, dict[Side, SideControls]]:
        t = self.table(value, "controls")
        self.keys(t, ("both", "previous", "next"), "controls.")
        if "both" in t and ("previous" in t or "next" in t):
            raise self.fail("controls.both", "excludes previous and next")
        if "both" in t:
            both = self.direction(t["both"], "controls.both")
            out = {Direction.PREVIOUS: both, Direction.NEXT: both}
        else:
            out = {
                d: self.direction(t[d.value], "controls." + d.value)
                if d.value in t
                else dict.fromkeys(Side, UNSET)
                for d in Direction
            }
        if continuity >= 1:
            for side in Side:
                p, n = out[Direction.PREVIOUS][side], out[Direction.NEXT][side]
                pairs = [
                    ("angle_rad", p.angle_rad, n.angle_rad),
                    ("strength", p.strength, n.strength),
                    ("slew_rad", p.slew_rad, n.slew_rad),
                ]
                if continuity == 2:
                    pairs.append(("curvature", p.curvature, n.curvature))
                for key, a, b in pairs:
                    if a != b:
                        raise self.fail(
                            "controls",
                            f"continuity {continuity} needs the {side.value} "
                            f"side's {key} equal toward both neighbors; "
                            f"they are {a!r} and {b!r}",
                        )
        return out

    def direction(self, value: object, prefix: str) -> dict[Side, SideControls]:
        t = self.table(value, prefix)
        names = ["all_sides"] + [s.value for s in Side]
        self.keys(t, names, prefix + ".")
        common = self.side_table(t.get("all_sides", {}), prefix + ".all_sides")
        out = {}
        for k, side in enumerate(_SIDES):
            plane = self.cell.side_outside(k)
            if plane is not None:
                if side.value in t:
                    source = _SIDES[self.cell.side_sources[k][0]].value
                    raise self.outside(
                        f"{prefix}.{side.value}", plane, f"gives it from the {source} side's"
                    )
                continue
            merged = dict(common)
            merged.update(self.side_table(t.get(side.value, {}), f"{prefix}.{side.value}"))
            out[side] = self.side_controls(merged)
            crossing = self.cell.no_slew[k]
            if crossing is not None and out[side].slew_rad:
                raise self.fail(
                    merged["slew_rad"][1],
                    f"is {out[side].slew_rad!r}, and {crossing} allows the {side.value} side none: "
                    "a slew there would carry the loft off the plane (oml.md section 3.2)",
                )
        return _sides_from_cell(out, self.cell)

    def side_table(self, value: object, prefix: str) -> dict[str, tuple[float, str]]:
        """Each given key's value, with the field it was written in, for a refusal to name."""
        t = self.table(value, prefix)
        self.keys(t, ("angle_rad", "strength", "slew_rad", "curvature"), prefix + ".")
        return {k: (self.number(v, f"{prefix}.{k}"), f"{prefix}.{k}") for k, v in t.items()}

    def side_controls(self, given: Mapping[str, tuple[float, str]]) -> SideControls:
        if "angle_rad" not in given:
            for key in ("strength", "slew_rad"):
                if key in given:
                    raise self.fail(given[key][1], "is given without angle_rad, which sets it")
            curvature = given["curvature"][0] if "curvature" in given else None
            return SideControls(None, None, None, curvature)
        angle, field = given["angle_rad"]
        most, named = (math.pi / 2, "pi/2") if self.stack is None else (math.pi, "pi")
        if abs(angle) > most:
            raise self.fail(field, f"{angle!r} is outside [-{named}, {named}]")
        strength = DEFAULT_STRENGTH
        if "strength" in given:
            strength, field = given["strength"]
            if strength <= 0.0:
                raise self.fail(field, f"must be > 0, not {strength!r}")
        slew = 0.0
        if "slew_rad" in given:
            slew, field = given["slew_rad"]
            if abs(slew) > math.pi / 2:
                raise self.fail(field, f"{slew!r} is outside [-pi/2, pi/2]")
        curvature = given["curvature"][0] if "curvature" in given else None
        return SideControls(angle, strength, slew, curvature)


def parse(text: str, source: str) -> Definition:
    """A definition from a file's text; `source` names it in every refusal."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise DefinitionError(source, None, None, f"is not valid TOML: {e}") from e
    return _Reader(source).definition(data)


def read(path: Path) -> Definition:
    """Read and check a definition file."""
    return parse(Path(path).read_text(encoding="utf-8"), str(path))


# ------------------------------------------------------------------------------------- writing


def _number(x: float) -> str:
    """A float as TOML reads it back exactly: `repr` is the shortest round-tripping form."""
    return repr(float(x))


def _string(s: str) -> str:
    out = s.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{out}"'


def _per_corner(values: Mapping[Corner, float], cell: symmetry.Cell) -> str:
    held = [c for k, c in enumerate(Corner) if cell.corner_outside(k) is None]
    if all(values[c] == values[held[0]] for c in held):
        return _number(values[held[0]])
    return "{ " + ", ".join(f"{c.value} = {_number(values[c])}" for c in held) + " }"


def _airfoil_lines(section: Airfoil, level: bool) -> list[str]:
    """The airfoil's keys; in a level plane's cell, its upper surface's alone."""
    lines = []
    for name in type(section).__dataclass_fields__:
        value = getattr(section, name)
        if level and name.startswith("lower"):
            continue
        if value is None or (name == "inverted" and not value):
            continue
        if isinstance(section, NacaForm) and name in ("camber", LIFT) and not value:
            continue
        if isinstance(section, Wedge) and (
            (name in ("upper_flat", "lower_flat", "mean_height") and value == 0.0)
            or (
                name == "corner_t"
                and value == wedge_corner_t(section.lower_flat, section.upper_flat)
            )
        ):
            continue
        if isinstance(value, bool):
            lines.append(f"{name} = {str(value).lower()}")
        elif isinstance(value, int):
            lines.append(f"{name} = {value}")
        elif isinstance(value, str | Curve):
            lines.append(f'{name} = "{value.value if isinstance(value, Curve) else value}"')
        elif isinstance(value, tuple):
            if level and name == "corner_t":
                value = value[len(value) // 2 :]
            lines.append(f"{name} = [" + ", ".join(_number(v) for v in value) + "]")
        else:
            lines.append(f"{name} = {_number(value)}")
    return lines


def _section_lines(section: Section, cell: symmetry.Cell) -> list[str]:
    """The section's keys in the symmetry cell, in the order the schema lists them, defaults left
    out."""
    lines = [f"type = {_string(TYPE_NAMES[type(section)])}"]
    if isinstance(section, Airfoil):
        return [f"# OpenVSP's, not NACA's: {what}" for what in openvsp_extensions(section)] + [
            *lines,
            *_airfoil_lines(section, level_plane(cell) is not None),
        ]
    if isinstance(section, SIZED):
        lines.append(f"width_m = {_number(section.width_m)}")
        if not cell.diagonal and not (cell.oblique and isinstance(section, Ellipse)):
            lines.append(f"height_m = {_number(section.height_m)}")
    if isinstance(section, Circle):
        lines.append(f"diameter_m = {_number(section.diameter_m)}")
    elif isinstance(section, SuperEllipse):
        lines.append(f"y_power = {_number(section.y_power)}")
        if not cell.diagonal:
            lines.append(f"z_power = {_number(section.z_power)}")
        for name, same in (
            ("lower_y_power", section.y_power),
            ("lower_z_power", section.z_power),
            ("widest_height", 0.0),
        ):
            if getattr(section, name) != same:
                lines.append(f"{name} = {_number(getattr(section, name))}")
    elif isinstance(section, RoundedRectangle):
        lines.append(f"corner_radius_m = {_per_corner(section.corner_radius_m, cell)}")
        if section.skew != 0.0:
            lines.append(f"skew = {_number(section.skew)}")
        if section.vskew != 0.0 and not cell.diagonal:
            lines.append(f"vskew = {_number(section.vskew)}")
        if section.keystone != DEFAULT_KEYSTONE:
            lines.append(f"keystone = {_number(section.keystone)}")
        if not section.key_corner:
            lines.append("key_corner = false")
    elif isinstance(section, SpiralRoundedRectangle):
        lines += [
            f"corner_radius_m = {_per_corner(section.corner_radius_m, cell)}",
            f"transition_length_m = {_per_corner(section.transition_length_m, cell)}",
        ]
    elif isinstance(section, FreeForm):
        held = _ring(section) if cell.whole else cell.fold(_ring(section))
        points = ", ".join(f"[{_number(x)}, {_number(y)}]" for x, y in held.points)
        lines += [f"points = [{points}]", "t = [" + ", ".join(_number(v) for v in held.t) + "]"]
        if held.smooth is not None and not all(held.smooth):
            lines.append("smooth = [" + ", ".join(str(s).lower() for s in held.smooth) + "]")
    return lines


def section_text(station: Station, planes: tuple[MirrorPlane, ...]) -> str:
    """A station's section as its definition file holds it, the keys of its section table."""
    return "\n".join(_section_lines(station.section, cell_of(planes, station.symmetry)))


def _side_lines(c: SideControls) -> list[str]:
    lines = []
    if c.angle_rad is not None:
        lines.append(f"angle_rad = {_number(c.angle_rad)}")
        lines.append(
            f"strength = {_number(c.strength if c.strength is not None else DEFAULT_STRENGTH)}"
        )
        if c.slew_rad:
            lines.append(f"slew_rad = {_number(c.slew_rad)}")
    if c.curvature is not None:
        lines.append(f"curvature = {_number(c.curvature)}")
    return lines


def _direction_tables(
    prefix: str, sides: Mapping[Side, SideControls], cell: symmetry.Cell
) -> list[str]:
    held = [s for k, s in enumerate(_SIDES) if cell.side_outside(k) is None]
    if all(sides[s] == sides[held[0]] for s in held):
        groups = [("all_sides", sides[held[0]])]
    else:
        groups = [(s.value, sides[s]) for s in held]
    out = []
    for key, controls in groups:
        if controls == UNSET:
            continue
        out += ["", f"[{prefix}.{key}]", *_side_lines(controls)]
    return out


def dumps(definition: Definition) -> str:
    """The definition as a file, in the layout a designer writes, with defaults left out."""
    lines = [f"format = {FORMAT}", f"name = {_string(definition.name)}"]
    if definition.limits is not None:
        lim = definition.limits
        lines.append(
            f"limits = {{ min_corner_radius_m = {_number(lim.min_corner_radius_m)}, "
            f"max_setback_m = {_number(lim.max_setback_m)} }}"
        )
    for segment in definition.segments:
        lines += _segment_lines(segment)
    return "\n".join(lines) + "\n"


def _vector(v: tuple[float, float, float]) -> str:
    return "[" + ", ".join(_number(c) for c in v) + "]"


def _segment_lines(segment: Segment) -> list[str]:
    lines = ["", "[[segment]]", f"name = {_string(segment.name)}"]
    if segment.round:
        lines.append("round = true")
    if segment.location_m != (0.0, 0.0, 0.0):
        lines.append(f"location_m = {_vector(segment.location_m)}")
    if segment.rotation_rad != (0.0, 0.0, 0.0):
        lines.append(f"rotation_rad = {_vector(segment.rotation_rad)}")
    if segment.parent is not None:
        lines.append(f"parent = {_string(segment.parent)}")
    if segment.stack is not None:
        lines += ["", "[segment.stack]", f"policy = {_string(segment.stack.value)}"]
    lines += ["", "[segment.tessellation]", f"points_round = {segment.points_round}"]
    if segment.points_along is not None:
        lines.append(f"points_along = {segment.points_along}")
    if isinstance(segment.kind, Pod):
        lines += [
            "",
            "[segment.pod]",
            f"length_m = {_number(segment.kind.length_m)}",
            f"fineness_ratio = {_number(segment.kind.fineness_ratio)}",
        ]
    if isinstance(segment.kind, Ellipsoid):
        lines += ["", "[segment.ellipsoid]", f"radii_m = {_vector(segment.kind.radii_m)}"]
    if isinstance(segment.kind, Cobra):
        lines += ["", "[segment.cobra]"]
        lines += [f"{f} = {_number(getattr(segment.kind, f))}" for f in COBRA_FIELDS]
    if isinstance(segment.kind, Revolved):
        k = segment.kind
        lines += ["", "[segment.revolved]", f"mode = {_string(k.mode.value)}"]
        if k.diameter_m is not None:
            lines.append(f"diameter_m = {_number(k.diameter_m)}")
        if k.angle_rad:
            lines.append(f"angle_rad = {_number(k.angle_rad)}")
        whole = symmetry.cell(())
        lines += ["", "[segment.revolved.section]", *_section_lines(k.section, whole)]
    for plane in segment.mirror_planes:
        normal = ", ".join(_number(c) for c in plane.normal)
        lines += [
            "",
            "[[segment.mirror_plane]]",
            f"name = {_string(plane.name)}",
            f"normal = [{normal}]",
        ]
    if segment.copies != NO_COPIES:
        lines += ["", "[segment.copies]"]
        if segment.copies.planes:
            planes = ", ".join(_vector(n) for n in segment.copies.planes)
            lines.append(f"planes = [{planes}]")
        if segment.copies.axis is not None:
            lines.append(f"axis = {_vector(segment.copies.axis)}")
            lines.append(f"axis_count = {segment.copies.axis_count}")
    # A kind without stations needs no cell, and takes planes a loft's cell does not.
    planes = segment.mirror_planes if segment.stations else ()
    inclined = cell_of(planes).inclined
    for st in segment.stations:
        cell = cell_of(planes, st.symmetry)
        if _from_cell(st, planes) != st:
            raise ValueError(
                f"station {st.name!r} of segment {segment.name!r} does not mirror across the "
                "segment's mirror planes and its own symmetry, and the file holds its symmetry "
                "cell's values only "
                "(oml.md section 2.3)"
            )
        lines += [
            "",
            "[[segment.station]]",
            f"name = {_string(st.name)}",
        ]
        closing = segment.stack is StackPolicy.LOOP and st is segment.stations[-1]
        if segment.stack is None:
            lines.append(f"x_m = {_number(st.x_m)}")
        elif st is not segment.stations[0] and not closing:
            if st.delta_m is None:
                raise ValueError(f"station {st.name!r} of a stack has no offset")
            lines.append(f"delta_m = {_vector(st.delta_m)}")
        if st.rotation_rad != NO_ROTATION and not closing:
            lines.append(f"rotation_rad = {_vector(st.rotation_rad)}")
        if st.y_m != 0.0:
            lines.append(f"y_m = {_number(st.y_m)}")
        if st.z_m != 0.0 and not inclined:
            lines.append(f"z_m = {_number(st.z_m)}")
        if st.continuity != 0:
            lines.append(f"continuity = {st.continuity}")
        if st.points_along is not None:
            lines.append(f"points_along = {st.points_along}")
        if st.symmetry is not None and not closing:
            lines.append(f"symmetry = {_string(st.symmetry.value)}")
        if not closing:
            lines += ["", "[segment.station.section]", *_section_lines(st.section, cell)]
        if st.closure != OPEN:
            lines += ["", "[segment.station.closure]", f"type = {_string(st.closure.type.value)}"]
            used = CLOSURE_PARAMETERS[st.closure.type]
            for key in ("length", "offset", "strength"):
                if key in used and getattr(st.closure, key) != getattr(OPEN, key):
                    lines.append(f"{key} = {_number(getattr(st.closure, key))}")
            if "sweep" in used and st.closure.sweep:
                lines.append("sweep = true")
        previous, following = st.controls[Direction.PREVIOUS], st.controls[Direction.NEXT]
        if previous == following:
            lines += _direction_tables("segment.station.controls.both", previous, cell)
        else:
            lines += _direction_tables("segment.station.controls.previous", previous, cell)
            lines += _direction_tables("segment.station.controls.next", following, cell)
    return lines


def write(definition: Definition, path: Path) -> None:
    """Write a fresh definition file. Never over an existing one: a designer's comments live in
    it, and the tools never rewrite a designer's file (oml.md section 2.3)."""
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        f.write(dumps(definition))
