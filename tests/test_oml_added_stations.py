"""The stations an export adds (oml.md section 5; IP-OML-13): which spans get them, that each lies on
the loft, that OpenVSP's surface passes through its own sections, and that the count chosen holds
the between-stations tolerances, by the equivalence check's own measure in real OpenVSP."""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import added_stations as ads
from oml import definition as od
from oml import equivalence as eq
from oml import loft, plane_sections, vsp_io
from oml import sections as sec
from test_oml_free_form import BLANK, CIRCLE, DIFFERING, NOSE, PENTAGON, TAIL, _body, _both
from test_oml_free_form import _rectangle as rectangle

W = ads.SpanWay
MM = 1e3


def _set(angle: float) -> dict:
    return _both(od.SideControls(angle, 1.0, 0.0, 0.0))


def _flat_ended(body: od.Segment) -> od.Segment:
    last = len(body.stations) - 1
    return replace(
        body,
        stations=tuple(
            replace(st, closure=od.closure(od.ClosureType.FLAT)) if i in (0, last) else st
            for i, st in enumerate(body.stations)
        ),
    )


PENTAGON_TO_RECTANGLE = _flat_ended(_body((PENTAGON, _set(0.2)), (rectangle(0.01), _set(0.2))))
CIRCLE_TO_RECTANGLE = _flat_ended(_body((CIRCLE, _set(0.1)), (rectangle(0.01), _set(0.1))))
ROUNDED = _flat_ended(_body((rectangle(0.02), _set(0.3)), (rectangle(0.005, 0.07), _set(0.1))))
#: Four stations whose second carries no controls and whose first carries a different one each side.
CHAIN = _flat_ended(
    _body(
        (rectangle(0.02), DIFFERING),
        (rectangle(0.01, 0.08), BLANK),
        (rectangle(0.005, 0.07), _set(0.2)),
        (rectangle(0.005, 0.09), _set(0.0)),
    )
)


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _written(body: od.Segment, *counts: int) -> od.Segment:
    return ads.written(body, ads.ways(body), counts)


# --------------------------------------------------------------------------- what is written


def test_oml_export_ways_of_spans():
    """Today's bodies and a free-form span are written with edit curves; a span that OpenVSP lofts as
    the definition does is left alone; one of rounded rectangles throughout is told apart."""
    assert ads.ways(TAIL) == (W.EDIT_CURVE,)
    assert set(ads.ways(NOSE)) == {W.EDIT_CURVE}
    assert ads.ways(PENTAGON_TO_RECTANGLE) == (W.FREE_FORM,)
    assert ads.ways(ROUNDED) == (W.ROUNDED_RECTANGLE,)
    plain = _body((rectangle(0.02), _set(0.0)), (rectangle(0.01), _set(0.0)))
    assert ads.ways(plain) == (W.OWN,)
    assert ads.written(plain, ads.ways(plain), (0,)) == plain
    assert ads.ways(plain, frozenset({0})) == (W.ROUNDED_RECTANGLE,)


def test_oml_export_stack_keeps_its_own_stations():
    """A plane across the body's axis cuts no section of a bent body, so none is added until
    OQ-DES-OML92 says how, not even where a span is known to differ."""
    assert W.OWN not in ads.ways(PENTAGON_TO_RECTANGLE)
    stations = [
        replace(st, delta_m=(st.x_m, 0.0, 0.0), x_m=st.x_m) for st in PENTAGON_TO_RECTANGLE.stations
    ]
    bent = replace(PENTAGON_TO_RECTANGLE, stations=tuple(stations), stack=od.StackPolicy.FREE)
    assert ads.ways(bent) == (W.OWN,)
    assert ads.written(bent, ads.ways(bent), (0,)) == bent


def test_oml_export_span_ends_carry_no_control():
    """The added stations have no controls and are C2; the definition's own two have none on the
    side facing the span, and are C0."""
    stations = _written(TAIL, 4).stations
    assert len(stations) == 6
    for st in stations[1:-1]:
        assert st.continuity == 2
        assert all(c == od.UNSET for d in od.Direction for c in st.controls[d].values())
    for st, facing in ((stations[0], od.Direction.NEXT), (stations[-1], od.Direction.PREVIOUS)):
        assert st.continuity == 0
        assert all(c == od.UNSET for c in st.controls[facing].values())


def test_oml_export_far_side_of_a_joined_station_is_written():
    """A station written C0 loses what OpenVSP would have found across it, so a blank side there,
    joined by continuity in the definition, is written with the values the loft found."""
    out = _written(CHAIN, 0, 2, 0).stations
    joined = CHAIN.stations[1]
    assert joined.controls[od.Direction.PREVIOUS][od.Side.TOP] == od.UNSET
    place = next(st for st in out if st.name == joined.name)
    found = loft.found_controls(
        vsp_io.direction_written(CHAIN), 1, od.Direction.PREVIOUS, od.Side.TOP
    )
    got = place.controls[od.Direction.PREVIOUS][od.Side.TOP]
    assert got.angle_rad == pytest.approx(found.angle_rad, abs=1e-12)
    assert None not in (got.strength, got.curvature)


def test_oml_export_added_stations_are_evenly_spaced():
    xs = [st.x_m for st in _written(TAIL, 7).stations]
    assert np.diff(xs) == pytest.approx(np.full(8, (xs[-1] - xs[0]) / 8), rel=1e-12)


@pytest.mark.parametrize(
    "body, counts", [(TAIL, (9,)), (PENTAGON_TO_RECTANGLE, (6,)), (CHAIN, (4, 3, 2))]
)
def test_oml_export_knots_are_kept_apart(body, counts):
    """Every label is on the grid, and no two of a section are nearer than OpenVSP keeps them."""
    for st in _written(body, *counts).stations:
        t = np.array([*st.section.t, od.T_PERIOD])
        assert np.all(t * ads.LABEL_STEPS == np.round(t * ads.LABEL_STEPS))
        assert np.diff(t).min() >= ads.LEAST_STEP_T


def test_oml_export_points_along_are_shared_out():
    """The parts of a span that had 10 points along it, 9 facets, have at least as many together."""
    body = replace(TAIL, stations=tuple(replace(st, points_along=10) for st in TAIL.stations))
    added = _written(body, 3).stations[1:]
    assert [st.points_along for st in added] == [4, 4, 4, 4]


def test_oml_export_quarter_point_past_a_corner_refused():
    """A slew tips the flat top, whose highest point then lies past its corner's joint."""
    slewed = _both(od.SideControls(0.0, 1.0, math.radians(5), 0.0))
    for sides in slewed.values():
        for side in (od.Side.BOTTOM, od.Side.LEFT):
            sides[side] = replace(sides[side], slew_rad=-math.radians(5))
    body = _body((rectangle(0.01), _set(0.0)), (rectangle(0.01), slewed))
    with pytest.raises(plane_sections.SectionRefused, match="OQ-DES-OML91"):
        for x in np.linspace(0.0, 0.05, 8)[1:-1]:
            plane_sections.SpanSections(body, 0).at(float(x))


def test_oml_plane_section_lies_on_the_loft():
    """Each knot of a section cut across today's tail, at the station itself, is on that station's
    own section, whose points are exact."""
    cut = plane_sections.SpanSections(TAIL, 0)
    st = TAIL.stations[0]
    at = cut.at(st.x_m)
    mine = sec.build(replace(st, section=at.curve, y_m=at.y_m, z_m=at.z_m))
    theirs = np.concatenate(
        [[g.point(f) for f in np.linspace(0.0, 1.0, 400)] for g in sec.build(st).segments]
    ) + [st.y_m, st.z_m]
    for g in mine.segments:
        p = np.array(g.point(0.0)) + [at.y_m, at.z_m]
        # The nearest of samples up to 0.1 mm apart, on a side that curves little between them.
        assert np.linalg.norm(theirs - p, axis=1).min() < 1e-4


def test_oml_export_rounded_span_waits_for_its_question(vsp, monkeypatch):
    """How stations are added to a span of rounded rectangles is OQ-DES-OML88: one that OpenVSP lofts
    too far off is refused, naming it."""
    region = eq.Region(0, 0.0, 1.0)
    far = eq.Measured(np.array([0.7]), np.zeros((1, 3)), np.array([0]))
    turned = eq.Measured(np.array([0.2]), np.zeros((1, 3)), np.array([0]))
    monkeypatch.setattr(eq, "exact", lambda *_: None)
    monkeypatch.setattr(
        eq, "between", lambda *_a, **_k: eq.Between((region,), far, turned, far, turned)
    )
    with pytest.raises(ads.AddedStationsRefused, match="OQ-DES-OML88"):
        ads.choose(vsp, ROUNDED, None)


# --------------------------------------------------------------------------- in OpenVSP


def _off_its_sections_mm(vsp, segment: od.Segment) -> float:
    """The farthest OpenVSP's surface lies from the stations' own sections, at equal t."""
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, segment)
    ends = segment.stations[0], segment.stations[-1]
    caps = [st.closure.type is not od.ClosureType.OPEN for st in ends]
    parts = len(segment.stations) - 1 + sum(caps)
    worst = 0.0
    for k, st in enumerate(segment.stations):
        t = [*st.section.t, od.T_PERIOD]
        segments = sec.build(st).segments
        for w in np.linspace(0.0, 1.0, 81)[:-1]:
            i = max(j for j in range(len(segments)) if t[j] <= od.T_PERIOD * w)
            f = (od.T_PERIOD * w - t[i]) / (t[i + 1] - t[i])
            y, z = np.array(segments[i].point(f)) + [st.y_m, st.z_m]
            q = vsp.CompPnt01(geom, 0, (caps[0] + k) / parts, float(w))
            worst = max(worst, math.hypot(q.y() - y, q.z() - z))
    return MM * worst


@pytest.mark.parametrize("count", [0, 1, 4, 7])
def test_oml_openvsp_surface_passes_through_added_sections(vsp, count):
    """Labels as they are computed put OpenVSP's surface up to 47 mm off its own sections at 4 and 7
    stations added here, and labels rounded to 2^-30 crashed it (2026-12-18). 0.0029 mm measured."""
    assert _off_its_sections_mm(vsp, _written(PENTAGON_TO_RECTANGLE, count)) < 0.005


def test_oml_projection_reaches_past_a_cap_rim(vsp):
    """Points of today's nose's last station, where its flat cap starts, project to its surface:
    OpenVSP's local search alone stopped 0.37 mm away at four of them."""
    geom = vsp_io.build(vsp, _written(NOSE, 0, 0, 0))
    project = eq.Projection(vsp, geom, 5)
    for st in NOSE.stations:
        d, _, _ = project(eq._section_points(st))
        assert MM * d.max() < 0.01, st.name


def _measured(vsp, fc, body: od.Segment, *counts: int) -> list[tuple[float, float]]:
    """Each span's largest distance (mm) and angle (degrees), the body in its own frame."""
    body = replace(body, location_m=(0.0, 0.0, 0.0))
    segment = _written(body, *counts)
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, segment)
    found = eq.between(vsp, geom, eq.exact(body, fc), ads._station_us(segment, body, counts))
    largest = [found.largest(k) for k, r in enumerate(found.regions) if r.span is not None]
    return [(d, math.degrees(a)) for d, a in largest]


@requires_freecad
@pytest.mark.parametrize("count, mm, deg", [(8, 0.115, 2.5), (9, 0.1, 3.0), (12, 0.052, 2.1)])
def test_oml_export_tail_holds_with_added_stations(vsp, fc, count, mm, deg):
    """9 is the fewest within the tolerances, 0.1 mm and 3 degrees: 8 is over the distance."""
    ((distance, angle),) = _measured(vsp, fc, TAIL, count)
    assert distance < mm and angle < deg
    assert (distance <= 0.1) == (count >= 9)


@requires_freecad
def test_oml_export_pentagon_holds_with_added_stations(vsp, fc):
    """Its sharp corners fade out along the span. On one OpenVSP gives a normal between its two faces',
    and a point beside it may lie past the loft's: neither is an angle between the surfaces."""
    ((distance, angle),) = _measured(vsp, fc, PENTAGON_TO_RECTANGLE, 6)
    assert distance < 0.1 and angle < 3.0


@requires_freecad
def test_oml_export_nose_needs_no_station(vsp, fc):
    """Today's nose holds the tolerances with none added."""
    chosen = ads.choose(vsp, NOSE, fc)
    assert chosen.counts == (0, 0, 0)
    assert max(chosen.distance_mm) < 0.022 and math.degrees(max(chosen.angle_rad)) < 0.4


@requires_freecad
def test_oml_equivalence_skips_the_normal_at_a_point(vsp, fc):
    """A cone's point has no normal: every direction of the cone is one there. Counted, it read
    24.5 degrees however well the cone was written."""
    body = _flat_ended(_body((od.Point(), _set(0.5)), (CIRCLE, _set(0.2))))
    exact = eq.exact(body, fc)
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    found = eq.between(vsp, geom, exact, ads._station_us(body, body, (0,)))
    angle, at = found.theirs_rad.largest(0)
    assert math.degrees(angle) < 5.0
    assert not np.allclose(at, 0.0, atol=1e-9)


def test_oml_export_command_writes_a_file_that_passes(tmp_path, capsys):
    """Today's nose from its committed definition, by the command a designer runs."""
    path = tmp_path / "nose.vsp3"
    assert ads.main([str(oml_export.OML_DIR / "nose.toml"), str(path)]) == 0
    assert path.is_file() and '"verdict": "pass"' in path.with_suffix(".json").read_text("utf-8")
    assert "[0, 0, 0] stations added, pass" in capsys.readouterr().out


@requires_freecad
def test_oml_export_chooses_the_fewest(vsp, fc):
    """The count found holds the tolerances, and one fewer does not."""
    chosen = ads.choose(vsp, CIRCLE_TO_RECTANGLE, fc)
    (count,) = chosen.counts
    assert count > 0
    assert chosen.distance_mm[0] <= 0.1 and math.degrees(chosen.angle_rad[0]) <= 3.0
    ((distance, angle),) = _measured(vsp, fc, CIRCLE_TO_RECTANGLE, count - 1)
    assert distance > 0.1 or angle > 3.0


# --------------------------------------------------------------------- imported back (section 4)


@pytest.mark.parametrize("inserted", [False, True], ids=["as_written", "with_a_station_inserted"])
def test_oml_import_keeps_every_station(vsp, tmp_path, inserted):
    """An exported file is read as any other: each station it holds, the added ones included, as an
    edit curve with the controls it has there, and one a designer inserted beside them."""
    segment = _written(TAIL, 9)
    vsp_io.export(vsp, od.Definition(TAIL.name, (segment,), None), tmp_path / "tail.vsp3")
    if inserted:
        geom = vsp_io.find_geom(vsp, TAIL.name)
        vsp.InsertXSec(geom, 3, vsp.XS_ROUNDED_RECTANGLE)
        vsp.Update()
        section = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 4)
        vsp.SetParmVal(vsp.GetXSecParm(section, "RoundRectXSec_Radius"), 0.01)
        vsp.Update()
        vsp.WriteVSPFile(str(tmp_path / "tail.vsp3"))

    stations = list(
        od.only_segment(
            vsp_io.import_file(
                vsp,
                tmp_path / "tail.vsp3",
                TAIL.name,
                [(TAIL.name, TAIL.mirror_planes)],
                tmp_path / "tail.toml",
            )
        ).stations
    )
    assert len(stations) == 11 + inserted
    if inserted:
        extra = stations.pop(4)
        assert isinstance(extra.section, od.RoundedRectangle)
        assert stations[3].x_m < extra.x_m < stations[4].x_m
    for got, wrote in zip(stations, segment.stations, strict=True):
        assert isinstance(got.section, od.BezierSpline)
        assert got.x_m == pytest.approx(wrote.x_m, abs=1e-12)
        assert got.section.t == pytest.approx(wrote.section.t, abs=1e-12)
        assert np.array(got.section.points) == pytest.approx(
            np.array(wrote.section.points), abs=1e-12
        )
        assert (got.continuity, got.controls) == (wrote.continuity, wrote.controls)
