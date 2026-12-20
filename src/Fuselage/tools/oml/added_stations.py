"""The stations an export adds so that OpenVSP's surface holds the loft within the between-stations
tolerances (oml.md section 5; OQ-DES-OML12, 24, 27, 30; IP-OML-13).

OpenVSP lofts the same stations differently: it measures angles from an assumed circle, splines the
four sides' controls around the whole section, and joins points of equal parameter rather than
corresponding features. Between its own stations its surface therefore leaves the FreeCAD loft, and
the export writes sections of the loft there as further stations, as few as hold the tolerances.

A span is written in one of four ways (`SpanWay`). `written` makes the segment an export writes for
a given way and count on each span, as an ordinary definition segment, and `choose` finds the counts
by building each in OpenVSP and measuring it with the equivalence check's own measure. Everything is
SI but the measured distances, which are the check's, in mm.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from types import ModuleType

import numpy as np

from oml import definition as od
from oml import equivalence as eq
from oml import lengthwise as lw
from oml import loft, placement, plane_sections, vsp_io

#: Where a span's section is tested for being a rounded rectangle, in the span's parameter.
TEST_PARAMETERS = (0.25, 0.5, 0.75)
#: Points of each of the loft's pieces held against the rounded rectangle.
TEST_SAMPLES = 5
#: How far, as a fraction of its size, a section may leave the rounded rectangle and be one.
SAME_SECTION = 1e-9
#: Which way each quarter of a section lies from its center, from the bottom right around.
QUARTER_SIGNS = ((1, -1), (-1, -1), (-1, 1), (1, 1))
#: The search stops where this many added stations in a row have brought a span's error no lower.
STALLED = 8
#: The labels written are whole multiples of one over this.
LABEL_STEPS = 2**12
#: The decimal places to which a label is computed the same at every station.
LABEL_PLACES = 9
#: The least step of t between two knots OpenVSP 3.50.5 keeps: it holds them 4e-4 apart.
LEAST_STEP_T = 4.1e-4
#: The fewest points along a span OpenVSP takes (`SectTess_U`).
LEAST_POINTS_ALONG = 2
#: The caps that join the section's bottom to its top by a profile.
PROFILED = (od.ClosureType.ROUND, od.ClosureType.EDGE, od.ClosureType.SHARP)
BLANK = dict.fromkeys(od.Side, od.UNSET)


class AddedStationsRefused(ValueError):
    """A span no number of added stations brings within the tolerances."""


class SpanWay(Enum):
    """How the export writes a span."""

    #: Its two stations as the definition has them, and none between.
    OWN = "own"
    #: Every station an edit curve of the loft's section, the added ones evenly spaced.
    EDIT_CURVE = "edit curve"
    #: As an edit-curve span, but touching a free-form station, so that its labels are already the
    #: ones the loft joins it by.
    FREE_FORM = "free form"
    #: As OWN, its every section a rounded rectangle. How stations are added to one is not decided
    #: (OQ-DES-OML88): with the controls OQ-DES-OML12 gives them the surface's direction stays 9 to
    #: 12 degrees off at any count.
    ROUNDED_RECTANGLE = "rounded rectangle"


@dataclass(frozen=True, slots=True)
class Choice:
    """What an export writes for one segment: the segment with its added stations, each span's way
    and count, and the largest distance (mm) and angle (rad) measured on each span, either way."""

    segment: od.Segment
    ways: tuple[SpanWay, ...]
    counts: tuple[int, ...]
    distance_mm: tuple[float, ...]
    angle_rad: tuple[float, ...]


def _closes(definition: od.Segment, i: int) -> bool:
    """Whether span i closes to a point: it gets no station."""
    return any(isinstance(st.section, od.Point) for st in definition.stations[i : i + 2])


def _departs(definition: od.Segment, i: int) -> bool:
    """Whether OpenVSP is known to loft span i differently: an airfoil with its own parameter meets a
    section that is not it at another size; a circle, an ellipse or a superellipse
    meets a section that is none of them, or an angle, curvature or slew is set on a section that is
    not a circle. Between two of the three both join the same points, but for a superellipse of
    unequal halves, whose own parameter departs a little from OpenVSP's (oml.md section 3.3)."""
    a, b = definition.stations[i : i + 2]
    foils = [
        isinstance(st.section, od.Airfoil) and not isinstance(st.section, od.LABELED)
        for st in (a, b)
    ]
    if any(foils) and not _same_but_for_chord(a.section, b.section):
        return True
    round_ = [isinstance(st.section, od.Circle | od.Ellipse | od.SuperEllipse) for st in (a, b)]
    if any(round_) and not all(round_):
        return True
    circles = [isinstance(st.section, od.Circle) for st in (a, b)]
    return any(
        bool(value)
        for st, toward, circle in (
            (a, od.Direction.NEXT, circles[0]),
            (b, od.Direction.PREVIOUS, circles[1]),
        )
        if not circle
        for c in st.controls[toward].values()
        for value in (c.angle_rad, c.curvature, c.slew_rad)
    )


def _same_but_for_chord(a: od.Section, b: od.Section) -> bool:
    return isinstance(a, od.Airfoil) and type(a) is type(b) and replace(a, chord_m=b.chord_m) == b


def _is_rounded(definition: od.Segment, i: int) -> bool:
    """Whether every section of span i is a rounded rectangle across the body, by measuring some."""
    if not all(
        isinstance(st.section, od.RoundedRectangle) for st in definition.stations[i : i + 2]
    ):
        return False
    cut = plane_sections.SpanSections(definition, i)
    return all(_rounded_at(cut, s) for s in TEST_PARAMETERS)


def _rounded_at(cut: plane_sections.SpanSections, s: float) -> bool:
    """Whether the loft's section at lengthwise parameter `s` is planar, with straight sides and
    round corners."""
    middles = cut.middles
    sides = [cut.surface_point(k, 0.0, s) for k in middles[:4]]
    center = np.array([sides[0][1] + sides[2][1], sides[1][2] + sides[3][2]]) / 2
    half = np.array([sides[0][1] - sides[2][1], sides[3][2] - sides[1][2]]) / 2
    allowed = SAME_SECTION * 2 * float(half.max())
    for q, sign in enumerate(QUARTER_SIGNS):
        # The half side leaving a side's middle ends where the corner starts.
        end = cut.surface_point(middles[q], 1.0, s)[1:]
        radius = float(np.linalg.norm(center + half * sign - end))
        for k in range(middles[q], middles[q + 1]):
            for f in np.linspace(0, 1, TEST_SAMPLES):
                x, *p = cut.surface_point(k, float(f), s)
                inside = (np.array(p) - center) * sign - (half - radius)
                off = float(np.linalg.norm(np.maximum(inside, 0.0)))
                off += min(float(inside.max()), 0.0) - radius
                if max(abs(off), abs(x - sides[0][0])) > allowed:
                    return False
    return True


def ways(definition: od.Segment, converted: frozenset[int] = frozenset()) -> tuple[SpanWay, ...]:
    """How each span is written: those OpenVSP is known to loft differently, and those in
    `converted`, which measured too far off as they were, with edit curves unless every one of them
    holds rounded rectangles throughout.

    Where one span has edit curves, every span that does not close to a point has them. The station
    two spans share has one section, whose labels must serve both.

    A stack, and a fuselage with a turned station, goes out with its own stations: its sections do
    not all stand across one axis, so no plane across it cuts one, and how it is cut is not decided
    (OQ-DES-OML92)."""
    spans = range(len(definition.stations) - 1)
    if definition.moved:
        return (SpanWay.OWN,) * len(spans)
    open_spans = [i for i in spans if not _closes(definition, i)]
    chosen = [i for i in open_spans if i in converted or _departs(definition, i)]
    out = [SpanWay.OWN] * len(spans)
    if chosen and all(_is_rounded(definition, i) for i in chosen):
        for i in chosen:
            out[i] = SpanWay.ROUNDED_RECTANGLE
    elif chosen:
        for i in open_spans:
            out[i] = (
                SpanWay.FREE_FORM if loft.touches_free_form(definition, i) else SpanWay.EDIT_CURVE
            )
    return tuple(out)


def _cuts(definition: od.Segment, way: Sequence[SpanWay]) -> dict[int, plane_sections.SpanSections]:
    """Every span written with edit curves, ready to cut, its joints labeled so that each station's
    one section serves both its spans. A span that touches a free-form station has OpenVSP's own
    labels; the spans between take theirs from such a neighbor, or, with none, from the first, or
    from one with a capped end, whose labels are alike top and bottom."""
    capped = {
        i
        for i, st in ((0, definition.stations[0]), (len(way) - 1, definition.stations[-1]))
        if st.closure.type in PROFILED
    }
    cuts = {
        i: plane_sections.SpanSections(definition, i, mirrored=i in capped)
        for i, w in enumerate(way)
        if w in (SpanWay.EDIT_CURVE, SpanWay.FREE_FORM)
    }
    # A corner square at a station and round beyond it is two joints at one point there, and every
    # span of cut sections that the station reaches needs both.
    pairs = [(i, j) for i in cuts for j in (i - 1, i + 1) if j in cuts]
    while any([cuts[i].match(cuts[j], definition.stations[max(i, j)].x_m) for i, j in pairs]):
        pass
    out = {i: cut for i, cut in cuts.items() if way[i] is SpanWay.FREE_FORM}
    todo = sorted((i for i in cuts if i not in out), key=lambda i: i not in capped)
    while todo:
        i, other = next(((i, j) for i in todo for j in (i - 1, i + 1) if j in out), (todo[0], None))
        todo.remove(i)
        out[i] = cuts[i]
        if other is not None:
            out[i].take_labels(out[other], definition.stations[max(i, other)].x_m)
    return out


def _agreeing(stations: Sequence[od.Station]) -> list[od.Station]:
    """The stations with every edit curve's labels on a grid of 1 / `LABEL_STEPS`, so that two are
    either the same or well apart.

    The labels are the export's own, so moving one moves no point of a section. OpenVSP 3.50.5
    redraws each section between its corners by halving t over and over, and joins all the stations
    at every value that gives. Two that agree only to rounding, a halving between one station's
    corners and another's exact 1.5, put its surface up to 47 mm off its sections or crashed it. On
    this grid they are the same or well apart."""

    def one(t: float) -> float:
        # What differs only by rounding must not fall to either side of a half step.
        return round(round(t, LABEL_PLACES) * LABEL_STEPS) / LABEL_STEPS

    out = []
    for st in stations:
        if isinstance(st.section, od.BezierSpline):
            t = [one(v) for v in st.section.t]
            if min(b - a for a, b in zip(t, [*t[1:], od.T_PERIOD], strict=True)) < LEAST_STEP_T:
                raise AddedStationsRefused(
                    f"station {st.name!r}: two knots of its section are too close in OpenVSP's "
                    "section parameter for it to keep them apart"
                )
            st = replace(st, section=replace(st.section, t=tuple(t)))
        out.append(st)
    return out


def _scaled(c: od.SideControls, scale: float) -> od.SideControls:
    """The controls that give the same derivatives where the station's length scale is `scale`
    times smaller."""
    strength = c.strength
    if strength is None and c.angle_rad is not None:
        strength = od.DEFAULT_STRENGTH
    return replace(
        c,
        strength=None if strength is None else strength * scale,
        curvature=None if c.curvature is None else c.curvature * scale,
    )


def _points_along(points: int | None, count: int) -> int | None:
    """Each part's share of a span's points along the body, so that the whole span keeps at least
    as many facets as the definition gives it."""
    if points is None:
        return None
    return max(LEAST_POINTS_ALONG, 1 + math.ceil((points - 1) / (count + 1)))


def written(definition: od.Segment, way: Sequence[SpanWay], counts: Sequence[int]) -> od.Segment:
    """The segment the export writes, with `counts[i]` stations added to span i, written `way[i]`.

    A span with stations added stands alone in OpenVSP: the stations at its ends are written with
    continuity 0, so whatever the loft found on their other side by continuity is written there as
    values, and every control is rescaled to the station's new length scale.

    The added stations are cut from, and the values found on, the surface the definition itself
    gives. Writing a direction found at a side's middle (`vsp_io.direction_written`) sets it along
    the whole side, which is another surface, up to 4.8 mm away (IP-OML-98)."""
    if all(w in (SpanWay.OWN, SpanWay.ROUNDED_RECTANGLE) for w in way) and not any(counts):
        return definition
    source = vsp_io.direction_written(definition)
    old = source.stations
    cuts = _cuts(definition, way)
    stations: list[od.Station] = []
    place: list[int] = []  # where each of the definition's stations went
    for k, st in enumerate(old):
        near = [i for i in (k - 1, k) if i in cuts]
        if near:
            # Beside a free-form station the labels are that span's.
            near.sort(key=lambda i: way[i] is not SpanWay.FREE_FORM)
            at = cuts[near[0]].at(st.x_m)
            st = replace(st, section=at.curve, y_m=at.y_m, z_m=at.z_m)
        if k:
            st = replace(st, points_along=_points_along(st.points_along, counts[k - 1]))
        place.append(len(stations))
        stations.append(st)
        if k == len(old) - 1 or not counts[k]:
            continue
        a, b, count = old[k], old[k + 1], counts[k]
        if k not in cuts:
            raise ValueError(
                f"span {a.name!r} to {b.name!r} is written as it is, with no station added"
            )
        blank = replace(
            b,
            continuity=2,
            controls={d: dict(BLANK) for d in od.Direction},
            closure=od.OPEN,
            symmetry=None,
            points_along=_points_along(b.points_along, count),
        )
        cut = cuts[k]
        for j in range(1, count + 1):
            x = a.x_m + j * (b.x_m - a.x_m) / (count + 1)
            at = cut.at(x)
            stations.append(
                replace(
                    blank,
                    name=f"{a.name}_{j}",
                    x_m=x,
                    y_m=at.y_m,
                    z_m=at.z_m,
                    section=at.curve,
                )
            )

    stations = _agreeing(stations)
    settings = loft.line_settings(definition)
    for k, st in enumerate(old):
        scale = loft.length_scale_m(source, k) / loft.stations_length_scale_m(stations, place[k])
        ends = [i for i in (k - 1, k) if 0 <= i < len(counts) and counts[i]]
        controls = {}
        for toward, i in ((od.Direction.PREVIOUS, k - 1), (od.Direction.NEXT, k)):
            sides = st.controls[toward]
            if i in ends:
                controls[toward] = dict(BLANK)
                continue
            controls[toward] = {
                side: _scaled(
                    loft.found_controls(definition, k, toward, side)
                    if ends and 0 <= i < len(counts) and lw.joins(settings[q][k])
                    else sides[side],
                    scale,
                )
                for q, side in enumerate(od.Side)
            }
        n = place[k]
        stations[n] = replace(
            stations[n], controls=controls, continuity=0 if ends else st.continuity
        )
    return replace(definition, stations=tuple(stations))


def choose(vsp: ModuleType, definition: od.Segment, fc) -> Choice:
    """The fewest stations to add to each span, from none, for OpenVSP's surface to hold the loft
    within the between-stations tolerances, found by building and measuring.

    A count goes up only on a span measured over a tolerance, and a span left as it was that
    measures over is converted first, so nothing rests on `_departs` being complete. The model
    open in `vsp` is cleared; the segment is built alone, in its own frame."""
    bare = replace(
        definition,
        location_m=(0.0, 0.0, 0.0),
        rotation_rad=(0.0, 0.0, 0.0),
        parent=None,
        copies=od.NO_COPIES,
    )
    body = eq.exact(bare, fc)
    tolerance = eq.tolerances(bare, eq.CHECK_UNIT_SIZE)
    limits = tolerance["between_stations_mm"], tolerance["normal_angle_rad"]
    spans = len(bare.stations) - 1
    counts = [0] * spans
    converted: frozenset[int] = frozenset()
    way = ways(bare)
    history: list[list[float]] = [[] for _ in range(spans)]
    while True:
        segment = written(bare, way, counts)
        vsp.ClearVSPModel()
        geom = vsp_io.build(vsp, segment)
        found = eq.between(vsp, geom, body, _station_us(segment, bare, counts), limits)
        worst = {r.span: found.largest(k) for k, r in enumerate(found.regions)}
        over = [
            i
            for i, (distance, angle) in worst.items()
            if i is not None and (distance > limits[0] or angle > limits[1])
        ]
        fixable = [i for i in over if not bare.moved and not _closes(bare, i)]
        if not fixable:
            break
        changed = False
        for i in fixable:
            distance, angle = worst[i]
            if way[i] is SpanWay.OWN:
                converted |= {i}
                changed = True
                continue
            if way[i] is SpanWay.ROUNDED_RECTANGLE:
                raise AddedStationsRefused(
                    f"{definition.name!r}: span {bare.stations[i].name!r} to "
                    f"{bare.stations[i + 1].name!r} is {distance:.3g} mm and "
                    f"{math.degrees(angle):.3g} degrees from the loft as it is, against "
                    f"{limits[0]:.3g} mm and {math.degrees(limits[1]):.3g} degrees, and how "
                    "stations are added to a span of rounded rectangles is not decided "
                    "(OQ-DES-OML88)"
                )
            history[i].append(max(distance / limits[0], angle / limits[1]))
            if len(history[i]) > STALLED and min(history[i][-STALLED:]) >= min(
                history[i][:-STALLED]
            ):
                raise AddedStationsRefused(
                    f"{definition.name!r}: span {bare.stations[i].name!r} to "
                    f"{bare.stations[i + 1].name!r} is {distance:.3g} mm and "
                    f"{math.degrees(angle):.3g} degrees from the loft with {counts[i]} stations "
                    f"added, against {limits[0]:.3g} mm and {math.degrees(limits[1]):.3g} "
                    f"degrees, and the last {STALLED} stations added brought it no nearer"
                )
            counts[i] += 1
        if changed:
            way = ways(bare, converted)
    vsp.ClearVSPModel()
    return Choice(
        written(definition, way, counts),
        way,
        tuple(counts),
        *(tuple(worst.get(i, (0.0, 0.0))[m] for i in range(spans)) for m in range(2)),
    )


def export(vsp: ModuleType, definition: od.Definition, path: Path, fc) -> dict:
    """Write the definition to a new `.vsp3` with the stations each loft needs to hold the
    tolerances, and measure the file against the definition's solid with the equivalence check.

    Returns the stations added to each span and the check's report, by segment. A segment without
    stations is written and checked as it is."""
    chosen = {sg.name: choose(vsp, sg, fc) for sg in definition.segments if sg.kind is None}
    vsp_io.export(
        vsp,
        replace(
            definition,
            segments=tuple(
                chosen[sg.name].segment if sg.name in chosen else sg for sg in definition.segments
            ),
        ),
        path,
    )
    return {
        sg.name: {
            "stations_added": list(chosen[sg.name].counts) if sg.name in chosen else [],
            "check": eq.check(
                vsp,
                vsp_io.find_geom(vsp, sg.name),
                sg,
                fc,
                eq.Source.EXPORTED,
                placement.placement(definition, sg),
            ),
        }
        for sg in definition.segments
    }


def _station_us(
    segment: od.Segment, definition: od.Segment, counts: Sequence[int]
) -> list[tuple[int, float]]:
    """OpenVSP's u at each of the definition's stations that has a section, in the segment written
    from it: the file's spans cover equal parts of u, and so does a cap at each closed end."""
    caps = [
        not isinstance(st.section, od.Point) and st.closure.type is not od.ClosureType.OPEN
        for st in (segment.stations[0], segment.stations[-1])
    ]
    parts = len(segment.stations) - 1 + sum(caps)
    out = []
    n = 0
    for k, st in enumerate(definition.stations):
        if not isinstance(st.section, od.Point):
            out.append((k, (caps[0] + n) / parts))
        n += 1 + (counts[k] if k < len(counts) else 0)
    return out


def main(argv: list[str] | None = None) -> int:
    """Export a definition to a `.vsp3` whose surface holds the loft, and check the file.

    uv run python -m oml.added_stations DEFINITION.toml OUT.vsp3
    (run from src/Fuselage/tools).

    Writes the check's report beside the file as OUT.json. Exits 1 if any segment fails.
    """
    import argparse

    import oml_export
    from geometry_bridge.api import freecad_session

    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("definition", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    vsp, _ = oml_export.import_vsp()
    with freecad_session() as fc:
        report = export(vsp, od.read(args.definition), args.out, fc)
    eq.write(report, args.out.with_suffix(".json"))
    for name, found in report.items():
        print(f"{name}: {found['stations_added']} stations added, {found['check']['verdict']}")
    return int(any(f["check"]["verdict"] != eq.Verdict.PASS.value for f in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
