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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

FORMAT = 1

#: How far a mirror plane's normal may be from unit length, or from perpendicular to the body
#: axis. Written by hand as decimals, so a tolerance far above rounding and far below a typo.
NORMAL_TOL = 1e-9

#: A cross-section's section parameter t runs from 0 to this, once round (oml.md section 2.4).
T_PERIOD = 4.0

#: The bound on an edit curve's normalized coordinates: points are fractions of width and height.
EDIT_POINT_LIMIT = 0.5

#: The defaults a designer may leave out: OpenVSP's own, a rectangle's keystone and unit strength.
DEFAULT_KEYSTONE = 0.5
DEFAULT_STRENGTH = 1.0


class DefinitionError(ValueError):
    """A definition file that breaks a constraint, with where: file, station and field."""

    def __init__(self, source: str, station: str | None, field: str | None, message: str):
        self.source = source
        self.station = station
        self.field = field
        where = [source]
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


class CornerRule(Enum):
    """How each loft control changes across a corner (oml.md section 3.3)."""

    LINEAR = "linear"
    CUBIC = "cubic"
    QUINTIC = "quintic"


class EditMode(Enum):
    """How an edit curve joins its points: OpenVSP's `CurveType`."""

    LINEAR = "linear"
    PCHIP = "pchip"
    CUBIC_BEZIER = "cubic_bezier"


def corner_spread(rule: CornerRule, psi: float) -> float:
    """The fraction g(psi) of the way from one side's control value to the next's.

    psi is the fraction of the corner's turn. The quintic has zero first and second derivatives at
    both ends, so it adds neither a crease nor a curvature step where the corner meets its sides;
    the cubic adds no crease; the linear adds both (oml.md section 3.3).
    """
    if not 0.0 <= psi <= 1.0:
        raise ValueError(f"corner fraction {psi} is outside [0, 1]")
    if rule is CornerRule.LINEAR:
        return psi
    if rule is CornerRule.CUBIC:
        return psi * psi * (3.0 - 2.0 * psi)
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
    corner_rule: Mapping[Corner, CornerRule]


@dataclass(frozen=True, slots=True)
class Ellipse:
    width_m: float
    height_m: float


@dataclass(frozen=True, slots=True)
class RoundedRectangle:
    width_m: float
    height_m: float
    corner_radius_m: Mapping[Corner, float]
    skew: float
    vskew: float
    keystone: float
    key_corner: bool
    corner_rule: Mapping[Corner, CornerRule]


@dataclass(frozen=True, slots=True)
class SpiralRoundedRectangle:
    width_m: float
    height_m: float
    corner_radius_m: Mapping[Corner, float]
    transition_length_m: Mapping[Corner, float]
    corner_rule: Mapping[Corner, CornerRule]


@dataclass(frozen=True, slots=True)
class EditCurve:
    width_m: float
    height_m: float
    mode: EditMode
    points: tuple[tuple[float, float], ...]
    u: tuple[float, ...]
    smooth: tuple[bool, ...]


Section = Point | Circle | Ellipse | RoundedRectangle | SpiralRoundedRectangle | EditCurve

#: The file's name for each type. A name outside this table is refused (oml.md section 3.1).
SECTION_TYPES: dict[str, type] = {
    "point": Point,
    "circle": Circle,
    "ellipse": Ellipse,
    "rounded_rectangle": RoundedRectangle,
    "spiral_rounded_rectangle": SpiralRoundedRectangle,
    "edit_curve": EditCurve,
}
TYPE_NAMES = {cls: name for name, cls in SECTION_TYPES.items()}


@dataclass(frozen=True, slots=True)
class Station:
    name: str
    x_m: float
    y_m: float
    z_m: float
    continuity: int
    section: Section
    controls: Controls


@dataclass(frozen=True, slots=True)
class MirrorPlane:
    name: str
    normal: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Limits:
    min_corner_radius_m: float
    max_setback_m: float


@dataclass(frozen=True, slots=True)
class Definition:
    name: str
    stations: tuple[Station, ...]
    mirror_planes: tuple[MirrorPlane, ...]
    limits: Limits | None


# ------------------------------------------------------------------------------------- reading


class _Reader:
    """Reads one file, knowing where it is, so that every refusal can say so."""

    def __init__(self, source: str):
        self.source = source
        self.station: str | None = None

    def fail(self, field: str | None, message: str) -> DefinitionError:
        return DefinitionError(self.source, self.station, field, message)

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
        self.keys(data, ("format", "name", "limits", "mirror_plane", "station"), "")
        fmt = self.required(data, "format", "")
        if isinstance(fmt, bool) or fmt != FORMAT:
            raise self.fail("format", f"is {fmt!r}; this reader knows format {FORMAT}")
        name = self.string(self.required(data, "name", ""), "name")
        limits = self.limits(data["limits"]) if "limits" in data else None
        planes = self.mirror_planes(data.get("mirror_plane", []))
        raw = data.get("station", [])
        if not isinstance(raw, list) or len(raw) < 2:
            raise self.fail("station", "must be an array of at least two stations")
        stations: list[Station] = []
        for i, entry in enumerate(raw):
            stations.append(self.station_entry(entry, i, len(raw), stations, limits))
        self.station = None
        return Definition(name, tuple(stations), planes, limits)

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

    # --------------------------------------------------------------------------- a station

    def station_entry(
        self,
        entry: object,
        index: int,
        count: int,
        before: Sequence[Station],
        limits: Limits | None,
    ) -> Station:
        self.station = f"#{index}"
        t = self.table(entry, "station")
        name = self.string(self.required(t, "name", ""), "name")
        self.station = name
        if any(s.name == name for s in before):
            raise self.fail("name", "is used by an earlier station")
        self.keys(t, ("name", "x_m", "y_m", "z_m", "continuity", "section", "controls"), "")
        x = self.number(self.required(t, "x_m", ""), "x_m")
        if before and x < before[-1].x_m:
            raise self.fail("x_m", f"{x!r} is behind the previous station's {before[-1].x_m!r}")
        y = self.number(t.get("y_m", 0.0), "y_m")
        z = self.number(t.get("z_m", 0.0), "z_m")
        continuity = t.get("continuity", 0)
        if isinstance(continuity, bool) or continuity not in (0, 1, 2):
            raise self.fail("continuity", f"must be 0, 1 or 2, not {continuity!r}")
        end = index in (0, count - 1)
        if end and continuity != 0:
            raise self.fail("continuity", "must be 0 at the first and last station")
        section = self.section(self.required(t, "section", ""), end, limits)
        controls = self.controls(t.get("controls", {}), int(continuity))
        # An end station has one span, so its controls toward the missing neighbor mean nothing;
        # they are dropped, so that a definition equals itself after a trip through a .vsp3.
        if index == 0:
            controls[Direction.PREVIOUS] = dict.fromkeys(Side, UNSET)
        if index == count - 1:
            controls[Direction.NEXT] = dict.fromkeys(Side, UNSET)
        return Station(name, x, y, z, int(continuity), section, controls)

    # ------------------------------------------------------------------------ cross-sections

    def section(self, value: object, end: bool, limits: Limits | None) -> Section:
        t = self.table(value, "section")
        type_name = self.required(t, "type", "section.")
        if type_name not in SECTION_TYPES:
            raise self.fail(
                "section.type",
                f"{type_name!r} is not a supported type; supported: {list(SECTION_TYPES)}",
            )
        if type_name == "point":
            self.keys(t, ("type",), "section.")
            if not end:
                raise self.fail(
                    "section.type", "a point is allowed only at the first or last station"
                )
            return Point()
        if type_name == "circle":
            self.keys(t, ("type", "diameter_m", "corner_rule"), "section.")
            return Circle(self.dimension(t, "diameter_m"), self.corner_rule(t))
        if type_name == "ellipse":
            self.keys(t, ("type", "width_m", "height_m"), "section.")
            return Ellipse(self.dimension(t, "width_m"), self.dimension(t, "height_m"))
        if type_name == "rounded_rectangle":
            return self.rounded_rectangle(t)
        if type_name == "spiral_rounded_rectangle":
            return self.spiral(t, limits)
        return self.edit_curve(t)

    def dimension(self, t: Mapping[str, object], key: str) -> float:
        return self.positive(self.required(t, key, "section."), "section." + key)

    def per_corner(
        self, t: Mapping[str, object], key: str, minimum: float, strict: bool
    ) -> dict[Corner, float]:
        field = "section." + key
        raw = self.required(t, key, "section.")
        if isinstance(raw, dict):
            self.keys(raw, [c.value for c in Corner], field + ".")
            missing = [c.value for c in Corner if c.value not in raw]
            if missing:
                raise self.fail(field, f"gives no value for {missing}")
            values = {c: self.number(raw[c.value], field) for c in Corner}
        else:
            values = dict.fromkeys(Corner, self.number(raw, field))
        for corner, v in values.items():
            if v < minimum or (strict and v == minimum):
                bound = ">" if strict else ">="
                raise self.fail(field, f"{corner.value} is {v!r}; it must be {bound} {minimum!r}")
        return values

    def corner_rule(self, t: Mapping[str, object]) -> dict[Corner, CornerRule]:
        raw = t.get("corner_rule", CornerRule.QUINTIC.value)
        names = [r.value for r in CornerRule]
        field = "section.corner_rule"
        if isinstance(raw, dict):
            self.keys(raw, [c.value for c in Corner], field + ".")
            given = raw
        else:
            given = {c.value: raw for c in Corner}
        rules = {}
        for c in Corner:
            name = given.get(c.value, CornerRule.QUINTIC.value)
            if name not in names:
                raise self.fail(field, f"{name!r} is not one of {names}")
            rules[c] = CornerRule(name)
        return rules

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
                "corner_rule",
            ),
            "section.",
        )
        w, h = self.dimension(t, "width_m"), self.dimension(t, "height_m")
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
        return RoundedRectangle(
            w,
            h,
            radii,
            self.number(t.get("skew", 0.0), "section.skew"),
            self.number(t.get("vskew", 0.0), "section.vskew"),
            keystone,
            key_corner,
            self.corner_rule(t),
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
                "corner_rule",
            ),
            "section.",
        )
        if limits is None:
            raise self.fail("limits", "a spiral_rounded_rectangle needs the file's limits table")
        return SpiralRoundedRectangle(
            self.dimension(t, "width_m"),
            self.dimension(t, "height_m"),
            self.per_corner(t, "corner_radius_m", limits.min_corner_radius_m, strict=False),
            self.per_corner(t, "transition_length_m", 0.0, strict=True),
            self.corner_rule(t),
        )

    def edit_curve(self, t: Mapping[str, object]) -> EditCurve:
        self.keys(t, ("type", "width_m", "height_m", "mode", "points", "u", "smooth"), "section.")
        w, h = self.dimension(t, "width_m"), self.dimension(t, "height_m")
        mode_name = self.required(t, "mode", "section.")
        modes = [m.value for m in EditMode]
        if mode_name not in modes:
            raise self.fail("section.mode", f"{mode_name!r} is not one of {modes}")
        mode = EditMode(mode_name)
        raw_points = self.required(t, "points", "section.")
        if not isinstance(raw_points, list) or len(raw_points) < 3:
            raise self.fail("section.points", "must be an array of at least three points")
        points = []
        for p in raw_points:
            if not isinstance(p, list) or len(p) != 2:
                raise self.fail("section.points", f"{p!r} is not a pair of numbers")
            xy = (self.number(p[0], "section.points"), self.number(p[1], "section.points"))
            if any(abs(c) > EDIT_POINT_LIMIT for c in xy):
                raise self.fail("section.points", f"{list(xy)} lies outside [-0.5, 0.5]")
            points.append(xy)
        if mode is EditMode.CUBIC_BEZIER:
            if len(points) % 3:
                raise self.fail(
                    "section.points", "a closed cubic Bezier curve has three points per segment"
                )
            ends = len(points) // 3
        else:
            ends = len(points)
        raw_u = self.required(t, "u", "section.")
        if not isinstance(raw_u, list) or len(raw_u) != ends:
            raise self.fail(
                "section.u",
                f"must hold {ends} values, one per point"
                + (" ending a segment" if ends != len(points) else ""),
            )
        u = tuple(self.number(v, "section.u") for v in raw_u)
        if u[0] != 0.0 or any(b <= a for a, b in zip(u, u[1:], strict=False)) or u[-1] >= T_PERIOD:
            raise self.fail(
                "section.u", f"must start at 0 and increase strictly below {T_PERIOD}: {list(u)}"
            )
        raw_smooth = t.get("smooth", [True] * ends)
        if (
            not isinstance(raw_smooth, list)
            or len(raw_smooth) != ends
            or not all(isinstance(s, bool) for s in raw_smooth)
        ):
            raise self.fail("section.smooth", f"must be {ends} booleans")
        return EditCurve(w, h, mode, tuple(points), u, tuple(raw_smooth))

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
        for side in Side:
            merged = dict(common)
            merged.update(self.side_table(t.get(side.value, {}), f"{prefix}.{side.value}"))
            out[side] = self.side_controls(merged)
        return out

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
        if abs(angle) > math.pi / 2:
            raise self.fail(field, f"{angle!r} is outside [-pi/2, pi/2]")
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


def _per_corner(values: Mapping[Corner, float]) -> str:
    first = values[Corner.BOTTOM_RIGHT]
    if all(v == first for v in values.values()):
        return _number(first)
    return "{ " + ", ".join(f"{c.value} = {_number(values[c])}" for c in Corner) + " }"


def _corner_rule(rules: Mapping[Corner, CornerRule]) -> str | None:
    kinds = set(rules.values())
    if kinds == {CornerRule.QUINTIC}:
        return None
    if len(kinds) == 1:
        return _string(kinds.pop().value)
    shown = [
        f"{c.value} = {_string(rules[c].value)}"
        for c in Corner
        if rules[c] is not CornerRule.QUINTIC
    ]
    return "{ " + ", ".join(shown) + " }"


def _section_lines(section: Section) -> list[str]:
    """The section's keys, in the order the schema lists them, defaults left out."""
    lines = [f"type = {_string(TYPE_NAMES[type(section)])}"]
    rule: str | None = None
    if isinstance(section, Circle):
        lines.append(f"diameter_m = {_number(section.diameter_m)}")
        rule = _corner_rule(section.corner_rule)
    elif isinstance(section, Ellipse):
        lines += [
            f"width_m = {_number(section.width_m)}",
            f"height_m = {_number(section.height_m)}",
        ]
    elif isinstance(section, RoundedRectangle):
        lines += [
            f"width_m = {_number(section.width_m)}",
            f"height_m = {_number(section.height_m)}",
            f"corner_radius_m = {_per_corner(section.corner_radius_m)}",
        ]
        if section.skew != 0.0:
            lines.append(f"skew = {_number(section.skew)}")
        if section.vskew != 0.0:
            lines.append(f"vskew = {_number(section.vskew)}")
        if section.keystone != DEFAULT_KEYSTONE:
            lines.append(f"keystone = {_number(section.keystone)}")
        if not section.key_corner:
            lines.append("key_corner = false")
        rule = _corner_rule(section.corner_rule)
    elif isinstance(section, SpiralRoundedRectangle):
        lines += [
            f"width_m = {_number(section.width_m)}",
            f"height_m = {_number(section.height_m)}",
            f"corner_radius_m = {_per_corner(section.corner_radius_m)}",
            f"transition_length_m = {_per_corner(section.transition_length_m)}",
        ]
        rule = _corner_rule(section.corner_rule)
    elif isinstance(section, EditCurve):
        points = ", ".join(f"[{_number(x)}, {_number(y)}]" for x, y in section.points)
        lines += [
            f"width_m = {_number(section.width_m)}",
            f"height_m = {_number(section.height_m)}",
            f"mode = {_string(section.mode.value)}",
            f"points = [{points}]",
            "u = [" + ", ".join(_number(v) for v in section.u) + "]",
        ]
        if not all(section.smooth):
            lines.append("smooth = [" + ", ".join(str(s).lower() for s in section.smooth) + "]")
    if rule is not None:
        lines.append(f"corner_rule = {rule}")
    return lines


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


def _direction_tables(prefix: str, sides: Mapping[Side, SideControls]) -> list[str]:
    first = sides[Side.RIGHT]
    if all(c == first for c in sides.values()):
        groups = [("all_sides", first)]
    else:
        groups = [(s.value, sides[s]) for s in Side]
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
    for plane in definition.mirror_planes:
        normal = ", ".join(_number(c) for c in plane.normal)
        lines += ["", "[[mirror_plane]]", f"name = {_string(plane.name)}", f"normal = [{normal}]"]
    for st in definition.stations:
        lines += ["", "[[station]]", f"name = {_string(st.name)}", f"x_m = {_number(st.x_m)}"]
        if st.y_m != 0.0:
            lines.append(f"y_m = {_number(st.y_m)}")
        if st.z_m != 0.0:
            lines.append(f"z_m = {_number(st.z_m)}")
        if st.continuity != 0:
            lines.append(f"continuity = {st.continuity}")
        lines += ["", "[station.section]", *_section_lines(st.section)]
        previous, following = st.controls[Direction.PREVIOUS], st.controls[Direction.NEXT]
        if previous == following:
            lines += _direction_tables("station.controls.both", previous)
        else:
            lines += _direction_tables("station.controls.previous", previous)
            lines += _direction_tables("station.controls.next", following)
    return "\n".join(lines) + "\n"


def write(definition: Definition, path: Path) -> None:
    """Write a fresh definition file. Never over an existing one: a designer's comments live in
    it, and the tools never rewrite a designer's file (oml.md section 2.3)."""
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        f.write(dumps(definition))
