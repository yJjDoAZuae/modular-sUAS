"""An airfoil as the section of a loft's station: its place and its quarters, its file and OpenVSP
forms, and the loft from it to every other section (oml.md sections 3.1, 3.3 item 13 and 3.10;
IP-OML-116)."""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import added_stations as ads
from oml import airfoil, loft, net, vsp_io
from oml import definition as od
from oml import free_form as ff
from oml import sections as sec
from test_oml_airfoil import INFINITE, SECTIONS
from test_oml_ellipse import (
    NEIGHBORS,
    POINT_CONTROLS,
    SPIRAL,
    _capped,
    _meets_definition_m,
    _normal,
    _rounded,
    _volume_mm3,
)
from test_oml_free_form import (
    BEZIER,
    BLANK,
    CIRCLE,
    HERMITE,
    PENTAGON,
    SET,
    ZERO,
    _body,
)

#: Each airfoil of `test_oml_airfoil.py` at a chord of 0.1 m.
AIRFOILS = {name: replace(section, chord_m=0.1) for name, (section, _) in SECTIONS.items()}
WEDGES = ("wedge",)
OWN = [name for name in AIRFOILS if name not in WEDGES]
#: One of each construction: exact, blunt, fitted for its camber, with corners, joined through
#: points, and of a degree too high for a station.
KINDS = ("sharp_0012", "naca_0012", "naca_2412", "biconvex", "six_65a", "cst_11")
#: A turn of the normal above this, in degrees, is an edge.
NO_EDGE_DEG = 2e-4


def _station(section: od.Section) -> od.Station:
    return _body((section, ZERO), (CIRCLE, ZERO)).stations[0]


def _speed(g: sec.Segment, end: int) -> float:
    """How fast a segment's point moves in its own parameter at an end."""
    rate = g.jet(float(end))[1] if isinstance(g, sec.Spline) else g.end - g.start
    return float(np.linalg.norm(rate))


# ----------------------------------------------------------------------------------- the section


@pytest.mark.parametrize("name", AIRFOILS)
def test_oml_airfoil_station_is_the_airfoil(name):
    """The section is closed, starts at its trailing edge on the right and runs under it first."""
    section = AIRFOILS[name]
    segments = sec.build(_station(section)).segments
    for g, following in zip(segments, segments[1:] + segments[:1], strict=True):
        assert np.abs(g.point(1.0) - following.point(0.0)).max() < 1e-16
    points = np.vstack([[g.point(f) for f in np.linspace(0.0, 1.0, 9)] for g in segments])
    assert points[0] == pytest.approx([0.05, 0.0], abs=1e-9)
    assert points[:, 0].min() == pytest.approx(-0.05, abs=1e-4)
    shifted = points + [0.05, 0.0]
    lower, upper = airfoil.surfaces(section)
    for p in shifted[:: max(1, len(shifted) // 40)]:
        assert _distance_m(p, [*lower, *upper], section) < 2.1e-6


def _distance_m(p: np.ndarray, spans: list[np.ndarray], section: od.Airfoil) -> float:
    """How far a point is from the airfoil's own spans, or from a blunt edge between their ends."""
    lines = [_drawn(s) for s in spans]
    ends = np.array([s[-1] for s in spans if s[-1][0] > 0.9999 * section.chord_m])
    lines.append(ends)
    worst = math.inf
    for line in (x for x in lines if len(x) > 1):
        a, d = line[:-1], np.diff(line, axis=0)
        t = np.clip(((p - a) * d).sum(axis=1) / np.maximum((d**2).sum(axis=1), 1e-300), 0, 1)
        worst = min(worst, float(np.hypot(*(a + t[:, None] * d - p).T).min()))
    return worst


def _drawn(poles: np.ndarray) -> np.ndarray:
    u, n = np.linspace(0.0, 1.0, 400), len(poles) - 1
    basis = np.array([math.comb(n, i) * u**i * (1 - u) ** (n - i) for i in range(n + 1)])
    return basis.T @ poles


@pytest.mark.parametrize("name", OWN)
def test_oml_airfoil_own_parameter_has_no_jump_in_speed(name):
    """Wherever the outline has no corner, its speed in v is the same on both sides, so the loft
    beside it has no crease; and no quarter is faster than another by more than OQ-DES-OML74's
    study allowed for."""
    section = sec.build(_station(AIRFOILS[name]))
    ends = []
    for g, (_, start, end) in zip(section.segments, section.parts, strict=True):
        ends.append([_speed(g, e) / (end - start) for e in (0, 1)])
    pairs = list(zip(section.segments, section.segments[1:] + section.segments[:1], strict=True))
    smooth = 0
    for k, (a, b) in enumerate(pairs):
        if ff.end_direction(a, 1) @ ff.end_direction(b, 0) > 1.0 - 1e-14:
            assert ends[k][1] == pytest.approx(ends[(k + 1) % len(ends)][0], rel=1e-9)
            smooth += 1
    assert smooth >= (2 if name in ("biconvex", "index_0", "cst_level_nose") else 3)


@pytest.mark.parametrize("name", AIRFOILS)
def test_oml_airfoil_station_within_freecads_degree(name):
    """No airfoil's curve is above degree 9 at a station, and one brought down to it is reported."""
    section = AIRFOILS[name]
    built = sec.build(_station(section))
    degrees = [g.poles.shape[1] - 1 for g in built.segments if isinstance(g, sec.Spline)]
    assert max(degrees, default=1) <= airfoil.STATION_DEGREE
    if name == "cst_11":
        assert max(len(s) for s in airfoil.surfaces(section)[0]) - 1 > airfoil.STATION_DEGREE
        said = sec.approximations(section)
        assert [x["surface"] for x in said] == ["lower", "upper"]
        for x in said:
            assert x["distance_mm"] <= 2e-5 * 100.0
            assert x["curvature"] <= 0.01


# ---------------------------------------------------------------------------------- definitions


FILE = """format = 1
name = "body"

[[segment]]
name = "Body"

[segment.tessellation]
points_round = 33
{planes}
[[segment.station]]
name = "front"
x_m = 0.0

[segment.station.section]
chord_m = 0.1
{section}

[[segment.station]]
name = "back"
x_m = 0.1
points_along = 11
section = {{ type = "circle", diameter_m = 0.08 }}
"""


def _plane(y: float, z: float) -> str:
    return f'[[segment.mirror_plane]]\nname = "p"\nnormal = [0.0, {y}, {z}]\n'


LEVEL, UPRIGHT = _plane(0.0, 1.0), _plane(1.0, 0.0)
DIAGONAL = _plane(math.sqrt(0.5), math.sqrt(0.5))
FOUR = 'type = "naca_4_digit"\nthickness = 0.12\nsharp_trailing_edge = true'
CST = 'type = "cst_airfoil"\nupper = [0.17, 0.16, 0.2]'
WEDGE = 'type = "wedge"\nthickness = 0.1\nupper_position = 0.3\nupper_flat = 0.4'
BICONVEX = 'type = "biconvex"\nthickness = 0.1'


@pytest.mark.parametrize("name", [*AIRFOILS, *INFINITE])
def test_oml_definition_airfoil_station_round_trips(name):
    section = AIRFOILS[name] if name in AIRFOILS else INFINITE[name][0]
    definition = od.Definition("S", (_body((section, SET), (CIRCLE, ZERO)),), None)
    assert od.parse(od.dumps(definition), "s.toml").segments[0].stations[0].section == section


@pytest.mark.parametrize(
    ("planes", "text", "want"),
    [
        (LEVEL, FOUR, od.Naca4Digit(0.1, 0.12, True)),
        (LEVEL, CST, od.Cst(0.1, (0.17, 0.16, 0.2), (-0.17, -0.16, -0.2))),
        (LEVEL, WEDGE, od.Wedge(0.1, 0.1, 0.3, 0.3, 0.4, 0.4, 0.0, (0.6, 1.0, 3.0, 3.4))),
        (
            LEVEL,
            WEDGE + "\ncorner_t = [2.75, 3.25]",
            od.Wedge(0.1, 0.1, 0.3, 0.3, 0.4, 0.4, 0.0, (0.75, 1.25, 2.75, 3.25)),
        ),
        (LEVEL + UPRIGHT.replace('"p"', '"q"'), BICONVEX, od.Biconvex(0.1, 0.1)),
        (
            UPRIGHT,
            WEDGE + "\nlower_position = 0.5\ncorner_t = [1.0, 2.75, 3.25]",
            od.Wedge(0.1, 0.1, 0.3, 0.5, 0.4, 0.0, 0.0, (1.0, 2.75, 3.25)),
        ),
    ],
    ids=["4-digit", "cst", "wedge", "wedge labeled", "biconvex", "wedge upright"],
)
def test_oml_definition_airfoil_in_its_cell(planes, text, want):
    """In a level plane's cell only the upper surface is given, and the file is written so."""
    found = od.parse(FILE.format(planes=planes, section=text), "body.toml")
    assert od.only_segment(found).stations[0].section == want
    written = od.dumps(found)
    assert od.parse(written, "body.toml") == found
    assert ("lower" in written) == ("lower" in text)


@pytest.mark.parametrize(
    ("planes", "text", "field", "match"),
    [
        (LEVEL, FOUR + "\ncamber = 0.02\ncamber_position = 0.4", "section.type", "differ"),
        (LEVEL, CST + "\nlower = [-0.17, -0.16, -0.2]", "section.lower", "image"),
        (LEVEL, WEDGE + "\nlower_position = 0.3", "section.lower_position", "image"),
        (LEVEL, WEDGE + "\nmean_height = 0.01", "section.type", "differ"),
        (UPRIGHT, FOUR, "section.type", "front and rear"),
        (UPRIGHT, WEDGE + "\nlower_position = 0.5", "section.type", "front and rear"),
        (DIAGONAL, BICONVEX, "section.type", "not symmetric"),
    ],
)
def test_oml_definition_airfoil_off_its_plane_refused(planes, text, field, match):
    with pytest.raises(od.DefinitionError, match=match) as e:
        od.parse(FILE.format(planes=planes, section=text), "body.toml")
    assert (e.value.station, e.value.field) == ("front", field)


# ------------------------------------------------------------------------------------- OpenVSP


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _at_t(own: list[ff.Stretch], t: float) -> np.ndarray:
    """The section's point at OpenVSP's t."""
    x = next(x for x in own if t <= x.t1)
    f = (t - x.t0) / (x.t1 - x.t0)
    if not x.by_length or isinstance(x.segment, sec.Line):
        return x.segment.point(f)
    low, high = 0.0, 1.0
    for _ in range(50):
        mid = (low + high) / 2
        low, high = (mid, high) if x.segment.length_to(mid) < f * x.segment.length_m else (low, mid)
    return x.segment.point((low + high) / 2)


@pytest.mark.parametrize("name", [*AIRFOILS, *INFINITE])
def test_oml_airfoil_station_round_trips_openvsp(vsp, name):
    """The station goes out as OpenVSP's own type and comes back the same, and OpenVSP's point at
    each t is ours, so a free-form neighbor is joined to the points OpenVSP joins it to."""
    section = AIRFOILS[name] if name in AIRFOILS else INFINITE[name][0]
    body = _body((CIRCLE, ZERO), (section, ZERO), (CIRCLE, ZERO))
    geom = vsp_io.build(vsp, body)
    assert vsp_io.readback_errors(vsp, geom, body) == []
    assert vsp_io.import_segment(vsp, geom, ()).stations[1].section == section
    if name in INFINITE:
        return
    own = ff.stretches(_station(section), sec.build(_station(section)))
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 1)
    worst = 0.0
    for u in np.linspace(0.0, 1.0, 81):
        p = vsp.ComputeXSecPnt(xs, float(u))
        worst = max(worst, float(np.hypot(*(_at_t(own, 4 * float(u)) - [p.y(), p.z()]))))
    assert worst / section.chord_m < 3e-4


# ---------------------------------------------------------------------------------------- the loft


def _edges_deg(patches: list[loft.Patch]) -> list[float]:
    """The turn of the normal at each joint around a span that is an edge."""
    out = []
    for p, following in zip(patches, patches[1:] + patches[:1], strict=True):
        turn = 0.0
        for s in (0.1, 0.5, 0.9):
            a, b = _normal(p, s, 1.0), _normal(following, s, 0.0)
            turn = max(turn, math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), a @ b)))
        if turn > NO_EDGE_DEG:
            out.append(turn)
    return out


BESIDE = NEIGHBORS | {"pentagon": PENTAGON, "bezier": BEZIER, "hermite": HERMITE}


@pytest.mark.parametrize("neighbor", BESIDE)
@pytest.mark.parametrize("name", KINDS)
def test_oml_airfoil_span_is_the_definition(name, neighbor):
    """The loft is the surface the two stations define, and leaving straight it has an edge only
    where a section has a corner."""
    for controls, limit in ((ZERO, 1e-14), (SET, 1e-6)):
        body = _body((AIRFOILS[name], controls), (BESIDE[neighbor], ZERO))
        patches = loft.loft(body)
        assert _meets_definition_m(body, patches) < limit
        assert max(max(p.poles.shape[:2]) for p in patches) - 1 <= 25
        if controls is ZERO and neighbor in NEIGHBORS and "square corners" not in neighbor:
            corners = {"naca_0012": 2, "biconvex": 2}.get(name, 1)
            assert len(_edges_deg(patches)) == corners


@pytest.mark.parametrize("name", AIRFOILS)
def test_oml_airfoil_span_of_every_type(name):
    """Every type lofts to a rounded rectangle, ahead of it and behind."""
    ends = ((AIRFOILS[name], ZERO), (NEIGHBORS["rounded"], ZERO))
    for body in (_body(*ends), _body(*ends[::-1])):
        assert _meets_definition_m(body, loft.loft(body)) < 1e-14


def test_oml_airfoil_highest_degrees_fit():
    """Two airfoils of the highest degree, one left at an angle, stay within FreeCAD's 25."""
    high = od.Cst(0.1, (0.17, 0.15, 0.16, 0.14), (-0.17, -0.15, -0.16, -0.1))
    assert max(g.poles.shape[1] for g in sec.build(_station(high)).segments) - 1 == 9
    body = _body((high, SET), (replace(high, upper=(0.2, 0.2, 0.2, 0.2)), SET))
    patches = loft.loft(body)
    assert max(max(p.poles.shape[:2]) for p in patches) - 1 <= 25
    assert _meets_definition_m(body, patches) < 1e-6


RUNS = {
    "blank between": (
        (_rounded(0.1, 0.06, 0.01), ZERO),
        (AIRFOILS["naca_2412"], BLANK),
        (CIRCLE, ZERO),
    ),
    "two airfoils blank": (
        (CIRCLE, ZERO),
        (AIRFOILS["naca_0012"], BLANK),
        (AIRFOILS["sharp_0012"], BLANK),
        (_rounded(0.1, 0.08, 0.01), ZERO),
    ),
    "point": ((od.Point(), POINT_CONTROLS), (AIRFOILS["sharp_0012"], SET)),
    "pentagon": ((AIRFOILS["naca_2412"], SET), (PENTAGON, ZERO)),
    "wedge": ((AIRFOILS["wedge"], SET), (AIRFOILS["naca_0012"], ZERO)),
    "wedge blank": ((CIRCLE, ZERO), (AIRFOILS["wedge"], BLANK), (PENTAGON, ZERO)),
    "ellipse": ((od.Ellipse(0.1, 0.03), SET), (AIRFOILS["biconvex"], ZERO)),
    "superellipse": (
        (od.SuperEllipse(0.1, 0.06, 4.0, 4.0, 4.0, 4.0), ZERO),
        (AIRFOILS["five_digit"], ZERO),
    ),
    "spiral blank": ((SPIRAL, ZERO), (AIRFOILS["sharp_0012"], BLANK), (CIRCLE, ZERO)),
}


@pytest.mark.parametrize("name", RUNS)
def test_oml_airfoil_run_is_the_definition(name):
    body = _body(*RUNS[name])
    assert _meets_definition_m(body, loft.loft(body)) < 1e-6


def test_oml_wedge_is_joined_at_its_corners_t():
    """A wedge is lofted as the polygon of its corners at the t they carry, which the designer sets,
    and turned over it runs the other way around."""
    wedge = od.Wedge(0.1, 0.1, 0.4, 0.3, 0.2, 0.0, 0.0, (0.8, 2.7, 3.3))
    span = loft.layout(_body((wedge, ZERO), (PENTAGON, ZERO)), 0)
    assert {0.8, 2.0, 2.7, 3.3} <= set(span.a.t)
    turned = sec.labels(replace(wedge, inverted=True))
    assert turned == pytest.approx((0.0, 0.7, 1.3, 2.0, 3.2))


@pytest.mark.parametrize(
    "wedge",
    [
        od.Wedge(0.1, 0.1, 0.4, 0.0, 0.0, 1.0, 0.05, (0.8, 1.2, 3.0)),
        od.Wedge(0.1, 0.1, 0.4, 0.0, 0.0, 1.0, 0.05, (0.8, 1.2, 3.0), True),
    ],
    ids=["upright", "inverted"],
)
def test_oml_wedge_with_a_corner_on_an_edge(wedge):
    """Where a corner lies on the leading or trailing edge the line between has no length, and the
    section closes without it."""
    section = sec.build(_station(wedge))
    assert len(section.segments) == len(sec.labels(wedge)) == 3
    assert sec.labels(wedge) == (0.0, 1.0, 2.0) if wedge.inverted else (0.0, 2.0, 3.0)
    body = _body((wedge, ZERO), (CIRCLE, ZERO))
    assert _meets_definition_m(body, loft.loft(body)) < 1e-14


# ------------------------------------------------------------------------------- whole bodies


SOLIDS = {name: ((AIRFOILS[name], ZERO), (NEIGHBORS["rounded"], ZERO)) for name in KINDS} | {
    "wedge": RUNS["wedge"],
    "set": ((AIRFOILS["naca_2412"], SET), (NEIGHBORS["ellipse"], ZERO)),
    "two airfoils": ((AIRFOILS["naca_2412"], ZERO), (AIRFOILS["naca_0012"], ZERO)),
    "two airfoils blank": RUNS["two airfoils blank"],
    "pentagon": RUNS["pentagon"],
    "point": RUNS["point"],
    "spiral blank": RUNS["spiral blank"],
}


@requires_freecad
@pytest.mark.parametrize("name", SOLIDS)
def test_oml_airfoil_body_is_one_valid_solid(fc, name):
    body = _body(*SOLIDS[name])
    solid = fc.module("oml_solid")
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]
    assert found["volume_mm3"] == pytest.approx(_volume_mm3(body), rel=1e-5)


@requires_freecad
@pytest.mark.parametrize("name", ["sharp_0012", "naca_0012"])
def test_oml_airfoil_cap(fc, name):
    """A round cap closes a symmetric airfoil the body leaves straight."""
    solid = fc.module("oml_solid")
    body = _capped(ZERO, od.ClosureType.ROUND)
    body = replace(
        body, stations=(replace(body.stations[0], section=AIRFOILS[name]), *body.stations[1:])
    )
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]


#: Airfoils lofted to a smaller one of their kind, whose surfaces' weights are the least even, and
#: what each one's exact surfaces' weights reach.
CUT = {"sharp_0012": 900.0, "naca_0012": 900.0, "cst": 100.0, "naca_2412": 1.0, "six_64_012": 1.0}


def _with_smaller(name):
    section = AIRFOILS[name]
    return _body((section, ZERO), (replace(section, chord_m=0.8 * section.chord_m), ZERO))


def _ratio(weights):
    return float(np.max(weights) / np.min(weights))


@pytest.mark.parametrize("name", CUT)
def test_oml_airfoil_surfaces_have_even_weights(name):
    """FreeCAD's cut of a body whose weights are uneven is empty, so the net divides its surfaces,
    and each part is the same surface."""
    patches = net.cell_patches(_with_smaller(name))
    assert max(_ratio(p.weights) for p in patches) >= CUT[name]
    found = net.surfaces(patches)
    assert max(_ratio(s["weights"]) for s in found) <= net.MAX_WEIGHT_RATIO
    if not any("knots" in s for s in found) and len(found) == 2 * len(patches):
        at = np.linspace(0.0, 1.0, 5)
        for p, first, second in zip(patches, found[::2], found[1::2], strict=True):
            for part, shift in ((first, 0.0), (second, 0.5)):
                assert _points_mm(np.array(part["poles"]), np.array(part["weights"]), at) == (
                    pytest.approx(_points_mm(p.poles * 1e3, p.weights, shift + at / 2), abs=1e-9)
                )


def _points_mm(poles, weights, at):
    """A patch's points at the same fractions each way."""
    rows = np.concatenate([poles * weights[..., None], weights[..., None]], axis=-1)
    along = loft.bernstein_basis(rows.shape[0] - 1, np.linspace(0.0, 1.0, 4))
    around = loft.bernstein_basis(rows.shape[1] - 1, at)
    points = np.einsum("ai,bj,ijk->abk", along, around, rows)
    return points[..., :3] / points[..., 3:]


@requires_freecad
@pytest.mark.parametrize("name", CUT)
def test_oml_airfoil_body_cuts_into_two_parts(fc, name):
    """A box across the body and the rest of it add to the body: the cut neither comes back empty
    nor loses a part."""
    solid, part = fc.module("oml_solid"), fc.module("Part")
    whole = solid.build(net.control_net(_with_smaller(name), 1.0))
    box = whole.BoundBox
    corner = fc.module("FreeCAD").Vector(box.XMin + 0.3 * box.XLength, -200.0, -200.0)
    tool = part.makeBox(400.0, 400.0, 400.0, corner)
    volumes = [solid.volume_and_area(s)[0] for s in (whole.common(tool), whole.cut(tool), whole)]
    assert min(volumes[:2]) > 0.2 * volumes[2]
    assert sum(volumes[:2]) == pytest.approx(volumes[2], rel=1e-3)


@requires_freecad
def test_oml_airfoil_export_holds_the_tolerances(vsp, fc):
    body = _body((AIRFOILS["sharp_0012"], ZERO), (NEIGHBORS["rounded"], ZERO))
    chosen = ads.choose(vsp, body, fc)
    tolerance = ads.eq.tolerances(body, 1.0)
    assert max(chosen.distance_mm) <= tolerance["between_stations_mm"]
    assert max(chosen.angle_rad) <= tolerance["normal_angle_rad"]
