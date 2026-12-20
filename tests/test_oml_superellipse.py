"""The superellipse as a section: its quarters, at a station and in a body of revolution (oml.md
sections 3.1, 3.3 item 13, 3.5 and 3.9; IP-OML-77)."""

import csv
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import added_stations as ads
from oml import approximate as ap
from oml import definition as od
from oml import joined, loft, net, plane_sections, revolved, vsp_io
from oml import sections as sec
from oml import superellipse_fit as sf
from oml import t_labels as tl
from test_oml_ellipse import (
    NEIGHBORS,
    NO_EDGE_DEG,
    POINT_CONTROLS,
    SPIRAL,
    _angled,
    _capped,
    _meets_definition_m,
    _rounded,
    _volume_mm3,
    _worst_edge_deg,
)
from test_oml_free_form import (
    BEZIER,
    BLANK,
    CIRCLE,
    HERMITE,
    PENTAGON,
    SET,
    SQUARE_POLYGON,
    ZERO,
    _body,
)

STUDIED = Path(__file__).parents[1] / "doc" / "data" / "oml70_axis_cap.csv"


def _even(power: float, z_power: float | None = None) -> od.SuperEllipse:
    z = power if z_power is None else z_power
    return od.SuperEllipse(0.1, 0.06, power, z, power, z)


SHAPES = {
    "4": _even(4.0),
    "2.5": _even(2.5),
    "20": _even(20.0),
    "1.5": _even(1.5),
    "1": _even(1.0),
    "0.7": _even(0.7),
    "1.5 and 6": _even(1.5, 6.0),
    "four exponents": od.SuperEllipse(0.1, 0.06, 2.5, 3.0, 4.0, 2.0, 0.3),
    "straight over four": od.SuperEllipse(0.1, 0.06, 1.0, 1.0, 4.0, 4.0),
    "two ellipses": od.SuperEllipse(0.1, 0.06, 2.0, 2.0, 2.0, 2.0, 0.4),
    "flat top": od.SuperEllipse(0.1, 0.06, 3.0, 3.0, 3.0, 3.0, 1.0),
}
#: Those whose outline has a sharp point.
SHARP = ("1", "0.7", "straight over four", "flat top")


def _quarter_points(section: od.SuperEllipse, count: int = 33) -> list[np.ndarray]:
    at = np.linspace(0.0, 1.0, count)
    return [np.array([g.point(float(f)) for f in at]) for g in sec.superellipse(section).segments]


def _drawn(high: float, width: float, y_power: float, z_power: float) -> np.ndarray:
    """One quarter of the formula as many short chords, even in the logarithm of the distance from
    each axis, since an exponent far from 2 holds most of the curve beside one."""
    x = np.linspace(-40.0, 40.0, 60001) * max(y_power, z_power, 1.0)
    share = 1.0 / (1.0 + np.exp(-x))
    inner = np.column_stack(
        [width / 2 * share ** (1.0 / y_power), high * share[::-1] ** (1.0 / z_power)]
    )
    return np.vstack([[0.0, high], inner, [width / 2, 0.0]])


def _from_formula_m(s: od.SuperEllipse, p: np.ndarray) -> float:
    """How far points are from OpenVSP's formula, measured to its curve drawn finely."""
    middle, half = s.widest_height * s.height_m / 2, s.height_m / 2
    halves = (
        (1.0, _drawn(half - middle, s.width_m, s.y_power, s.z_power)),
        (-1.0, _drawn(half + middle, s.width_m, s.lower_y_power, s.lower_z_power)),
    )
    worst = 0.0
    for y, z in p:
        apart = []
        for side, curve in halves:
            q = np.array([abs(y), side * (z - middle)])
            a, b = curve[:-1], curve[1:]
            long = np.maximum(((b - a) ** 2).sum(axis=1), 1e-300)
            along = np.clip(((q - a) * (b - a)).sum(axis=1) / long, 0.0, 1.0)
            apart.append(np.hypot(*(a + along[:, None] * (b - a) - q).T).min())
        worst = max(worst, float(min(apart)))
    return worst


# ------------------------------------------------------------------------------------ the fit


def test_oml_approximated_superellipse_keeps_curvature_shape():
    """Every pair of exponents studied for OQ-DES-OML70 is fitted within the limits; the fit itself
    refuses a curvature that turns more or fewer times than the formula's."""
    rows = list(csv.DictReader(STUDIED.open(encoding="utf-8")))
    pairs = sorted({(float(r["exponent_m"]), float(r["exponent_n"])) for r in rows})
    assert pairs[0][0] == 0.2 and max(m for m, _ in pairs) == 20.0
    for m, n in pairs:
        found = sf.quarter(m, n, 1.0, 0.6)
        assert found.distance <= ap.DISTANCE_LIMIT, (m, n)
        assert found.curvature <= ap.CURVATURE_LIMIT, (m, n)


@pytest.mark.parametrize("name", SHAPES)
def test_oml_superellipse_section_is_the_formula(name):
    s = SHAPES[name]
    quarters = _quarter_points(s)
    for q, following in zip(quarters, quarters[1:] + quarters[:1], strict=True):
        assert np.abs(q[-1] - following[0]).max() < 1e-17
    assert _from_formula_m(s, np.vstack(quarters)) < ap.DISTANCE_LIMIT * s.width_m
    middle = s.widest_height * s.height_m / 2
    ends = [(0.05, middle), (0.0, -0.03), (-0.05, middle), (0.0, 0.03)]
    # With an exponent between 1 and 2 the cap on an axis takes up to half the limit.
    assert np.abs(np.array([q[0] for q in quarters]) - ends).max() < 0.51 * 2e-6


@pytest.mark.parametrize("power", [2.001, 2.3, 2.995, 3.0, 4.0, 20.0])
def test_oml_superellipse_curvature_is_zero_on_the_axes(power):
    for g in sec.superellipse(_even(power)).segments:
        assert abs(g.curvature(0.0)) * 0.05 < 1e-9
        assert abs(g.curvature(1.0)) * 0.05 < 1e-9


def test_oml_superellipse_exact_where_its_exponents_allow():
    """An exponent of 2 both ways is the ellipse, of 1 the straight lines of a diamond, and a half
    of no height a straight line; each half is judged by itself."""
    assert [type(g) for g in sec.superellipse(_even(2.0)).segments] == [sec.EllipseArc] * 4
    ellipse = sec.build(_station(od.Ellipse(0.1, 0.06)))
    for g, e in zip(sec.superellipse(_even(2.0)).segments, ellipse.segments, strict=True):
        assert g.pace == 1.0
        assert np.abs(g.point(0.3) - e.point(0.3)).max() < 1e-16
    assert [type(g) for g in sec.superellipse(_even(1.0)).segments] == [sec.Line] * 4
    for name, upper, lower in (
        ("straight over four", sec.Line, sec.Spline),
        ("flat top", sec.Line, sec.Spline),
        ("two ellipses", sec.EllipseArc, sec.EllipseArc),
    ):
        kinds = [type(g) for g in sec.superellipse(SHAPES[name]).segments]
        assert kinds == [lower, lower, upper, upper]


def _station(section: od.Section) -> od.Station:
    return _body((section, ZERO), (CIRCLE, ZERO)).stations[0]


@pytest.mark.parametrize("name", ["4", "four exponents", "two ellipses", "1.5 and 6"])
def test_oml_superellipse_halves_meet_at_one_speed(name):
    """Where the halves are of different heights their own parameters would run at different speeds
    at the widest points; each is paced to the geometric mean, so the loft joins them smoothly."""
    quarters = sec.superellipse(SHAPES[name]).segments
    for g, following in zip(quarters, quarters[1:] + quarters[:1], strict=True):
        assert np.abs(_end_rates(g)[1] - _end_rates(following)[0]).max() < 1e-12


def _end_rates(g: sec.Segment) -> tuple[np.ndarray, np.ndarray]:
    """The derivative of a quarter's point in its own parameter at each end."""
    if isinstance(g, sec.Spline):
        return g.jet(0.0)[1], g.jet(1.0)[1]
    poles, w = g.rational_quadratic()
    return 2 * w[1] / w[0] * (poles[1] - poles[0]), 2 * w[1] / w[2] * (poles[2] - poles[1])


# ---------------------------------------------------------------------------- the definition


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
{symmetry}
[segment.station.section]
type = "superellipse"
width_m = 0.1
{section}

[[segment.station]]
name = "back"
x_m = 0.1
points_along = 11
section = {{ type = "circle", diameter_m = 0.08 }}
"""
UPRIGHT = '[[segment.mirror_plane]]\nname = "center"\nnormal = [0.0, 1.0, 0.0]\n'
LEVEL = '[[segment.mirror_plane]]\nname = "level"\nnormal = [0.0, 0.0, 1.0]\n'
DIAGONAL = (
    '[[segment.mirror_plane]]\nname = "diagonal"\n'
    "normal = [0.0, 0.7071067811865476, 0.7071067811865476]\n"
)


def _file(section: str, planes: str = "") -> str:
    return FILE.format(section=section, planes=planes, symmetry="")


@pytest.mark.parametrize(
    ("planes", "text", "want"),
    [
        ("", "height_m = 0.06\ny_power = 4.0\nz_power = 3.0", (0.06, 4.0, 3.0, 4.0, 3.0, 0.0)),
        (
            UPRIGHT,
            "height_m = 0.06\ny_power = 4.0\nz_power = 3.0\nlower_y_power = 0.2\n"
            "lower_z_power = 20.0\nwidest_height = -1.5",
            (0.06, 4.0, 3.0, 0.2, 20.0, -1.5),
        ),
        (LEVEL, "height_m = 0.06\ny_power = 1.0\nz_power = 2.0", (0.06, 1.0, 2.0, 1.0, 2.0, 0.0)),
        (DIAGONAL, "y_power = 2.5", (0.1, 2.5, 2.5, 2.5, 2.5, 0.0)),
    ],
    ids=["no plane", "upright", "level", "diagonal"],
)
def test_oml_definition_superellipse_round_trips(planes, text, want):
    found = od.parse(_file(text, planes), "body.toml")
    section = od.only_segment(found).stations[0].section
    assert section == od.SuperEllipse(0.1, *want)
    assert od.parse(od.dumps(found), "body.toml") == found


@pytest.mark.parametrize(
    ("planes", "text", "field"),
    [
        ("", "height_m = 0.06\ny_power = 0.1\nz_power = 3.0", "section.y_power"),
        ("", "height_m = 0.06\ny_power = 4.0\nz_power = 20.5", "section.z_power"),
        ("", "height_m = 0.06\ny_power = 4.0", "section.z_power"),
        (
            "",
            "height_m = 0.06\ny_power = 4.0\nz_power = 3.0\nwidest_height = 11.0",
            "section.widest_height",
        ),
        (
            LEVEL,
            "height_m = 0.06\ny_power = 4.0\nz_power = 3.0\nlower_y_power = 3.0",
            "section.lower_y_power",
        ),
        (DIAGONAL, "y_power = 2.5\nz_power = 2.5", "section.z_power"),
    ],
)
def test_oml_definition_superellipse_refused(planes, text, field):
    with pytest.raises(od.DefinitionError) as e:
        od.parse(_file(text, planes), "body.toml")
    assert (e.value.station, e.value.field) == ("front", field)


# ----------------------------------------------------------------------------------- the loft


@pytest.mark.parametrize("neighbor", ["rounded", "uneven corners", "square corners", "spiral"])
@pytest.mark.parametrize("name", SHAPES)
def test_oml_superellipse_span_is_the_definition(name, neighbor):
    """Every patch is the surface the two stations define. With a part measured from the normal it
    is within the quintic's 1e-6 of the length scale, which a sharp point multiplies."""
    body = _body((SHAPES[name], SET), (NEIGHBORS[neighbor], ZERO))
    limit = 1e-6 if name in SHARP else 2e-7
    assert _meets_definition_m(body, loft.loft(body)) < limit


@pytest.mark.parametrize("neighbor", ["rounded", "uneven corners", "circle", "ellipse"])
@pytest.mark.parametrize("name", [n for n in SHAPES if n not in SHARP])
def test_oml_superellipse_span_is_smooth(name, neighbor):
    """No edge runs along the body where neither section has a sharp point. A slew is left out: it
    leaves a crease where a section's curvature jumps (OQ-DES-OML93)."""
    body = _body((SHAPES[name], _angled(0.5)), (NEIGHBORS[neighbor], ZERO))
    assert _worst_edge_deg(loft.loft(body)) < NO_EDGE_DEG


RUNS = {
    "blank between": ((_rounded(0.1, 0.06, 0.01), ZERO), (SHAPES["4"], BLANK), (CIRCLE, ZERO)),
    "two blank": (
        (SHAPES["2.5"], SET),
        (SHAPES["four exponents"], BLANK),
        (_rounded(0.1, 0.08, 0.01), BLANK),
        (CIRCLE, ZERO),
    ),
    "sharp and blank": ((SPIRAL, ZERO), (SHAPES["1"], BLANK), (CIRCLE, ZERO)),
    "point": ((od.Point(), POINT_CONTROLS), (SHAPES["1.5"], SET)),
    "polygon": ((SQUARE_POLYGON, SET), (SHAPES["4"], SET)),
    "pentagon": ((SHAPES["0.7"], SET), (PENTAGON, ZERO)),
    "hermite": ((HERMITE, SET), (SHAPES["two ellipses"], SET)),
    "blank by a spline": ((BEZIER, SET), (SHAPES["1.5"], BLANK), (PENTAGON, SET)),
}


@pytest.mark.parametrize("name", RUNS)
def test_oml_superellipse_run_is_the_definition(name):
    body = _body(*RUNS[name])
    assert _meets_definition_m(body, loft.loft(body)) < 1e-6


def test_oml_superellipse_beside_a_spline_runs_evenly_in_length():
    """Beside a free-form station its t is OpenVSP's, even along each quarter's length."""
    section = SHAPES["2.5"]
    span = loft.layout(_body((section, ZERO), (PENTAGON, ZERO)), 0)
    quarter = sec.superellipse(section).segments[0]
    for t in (x for x in span.a.t if 0.0 < x < 1.0):
        k = span.a.t.index(t)
        there = loft.defining_point(span, k, 0.0, 0.0)[1:]
        place = min(np.linspace(0, 1, 20001), key=lambda f: np.hypot(*(quarter.point(f) - there)))
        assert quarter.length_to(float(place)) / quarter.length_m == pytest.approx(t, abs=1e-3)


@pytest.mark.parametrize(
    "section", [_even(0.5), _even(0.2), od.SuperEllipse(0.1, 0.06, 3.0, 3.0, 3.0, 3.0, 1.5)]
)
def test_oml_superellipse_cusp_refused(section):
    with pytest.raises(loft.LoftRefused, match="cusp.*OQ-DES-OML75"):
        loft.loft(_body((section, ZERO), (CIRCLE, ZERO)))


@pytest.mark.parametrize("name", SHAPES)
def test_oml_superellipse_patches_join_into_one_surface(name):
    """A fitted quarter's many patches are one B-spline surface, its curvature continuous across
    every knot, so that FreeCAD has no face a few micrometers wide."""
    patches = loft.loft(_body((SHAPES[name], SET), (NEIGHBORS["rounded"], ZERO)))
    runs = joined.runs(patches)
    assert len(runs) == 12
    for run in (r for r in runs if len(r) > 1):
        surface = joined.join(run)
        assert surface is not None
        degree = surface.repeats[0] - 1
        assert set(surface.repeats[1:-1]) == {degree - 2}
        assert len(surface.knots) == len(run) + 1


# ---------------------------------------------------------------------------- labels in t


def test_oml_t_tool_superellipse_neighbor_by_normal():
    """Each knot goes to the point with its normal, whose t is its share of the quarter's length."""
    section = SHAPES["4"]
    done = tl.write_labels(_body((HERMITE, ZERO), (section, ZERO)), "s0")
    assert not any("rule L" in note for note in done.notes)
    quarters = sec.superellipse(section).segments
    knots = sec.build(done.segment.stations[0]).segments
    for v, knot in list(zip(done.t, knots, strict=True))[1:]:
        g, share = quarters[int(v)], v % 1.0
        low, high = 0.0, 1.0
        for _ in range(60):
            f = (low + high) / 2
            low, high = (f, high) if g.length_to(f) < share * g.length_m else (low, f)
        assert np.abs(g.normal(low) - knot.normal(0.0)).max() < 1e-6


def test_oml_t_tool_concave_superellipse_by_length():
    """Below an exponent of 1 the section is concave, so its normal names no one point."""
    given = od.Polygon(0.1, 0.06, SQUARE_POLYGON.points, SQUARE_POLYGON.t)
    done = tl.write_labels(_body((given, ZERO), (SHAPES["0.7"], ZERO)), "s0")
    assert "rule L" in done.notes[-1] and "concave" in done.notes[-1]
    assert done.t[1] == pytest.approx(0.375, abs=1e-12)  # 30 mm of a quarter's 80


# ------------------------------------------------------------------------ bodies of revolution

MODES = {
    "upper": (od.RevolvedMode.UPPER, None, None),
    "lower": (od.RevolvedMode.LOWER, None, None),
    "ring": (od.RevolvedMode.FLOW_THROUGH, 0.5, 0.2),
}


def _turned(section: od.SuperEllipse, mode: str) -> od.Segment:
    way, diameter, angle = MODES[mode]
    kind = od.Revolved(way, section, diameter, angle)
    return od.Segment("S", (), (), None, 33, kind=kind, points_along=41)


TURNED = {
    "upper": _turned(SHAPES["4"], "upper"),
    "lower": _turned(od.SuperEllipse(0.1, 0.06, 2.0, 2.0, 2.5, 1.5), "lower"),
    "diamond": _turned(SHAPES["1"], "upper"),
    "concave": _turned(SHAPES["0.7"], "lower"),
    "cusped": _turned(_even(0.3), "ring"),
    "ring": _turned(SHAPES["four exponents"], "ring"),
}


def _turned_volume_mm3(segment: od.Segment) -> float:
    """Pappus's volume from the outline, pi r^2 dx, by quadrature that is exact for a polynomial."""
    nodes, weights = np.polynomial.legendre.leggauss(12)
    nodes, weights = (nodes + 1) / 2, weights / 2
    total = 0.0
    for span in revolved.outline(segment.kind, segment.name):
        n = len(span.weights) - 1
        fine = 1 if np.ptp(span.weights) == 0.0 else 64
        t = ((np.arange(fine)[:, None] + nodes) / fine).ravel()
        basis = loft.bernstein_basis(n, t)
        w = basis @ span.weights
        p = (basis @ (span.poles * span.weights[:, None])) / w[:, None]
        low = loft.bernstein_basis(n - 1, t)
        rows = np.column_stack([span.poles * span.weights[:, None], span.weights])
        d = low @ (n * np.diff(rows, axis=0))
        dx = (d[:, 0] - p[:, 0] * d[:, 2]) / w
        total += float((np.pi * p[:, 1] ** 2 * dx * np.tile(weights, fine) / fine).sum())
    return abs(total) * 1e9


def test_oml_revolved_superellipse_fit_follows_the_body():
    """A long thin section's half is fitted to the body's diameter, not to its own length."""
    thin = od.SuperEllipse(1.0, 0.05, 3.0, 3.0, 3.0, 3.0)
    [found] = revolved.approximations(_turned(thin, "upper").kind)
    assert found["distance_mm"] <= ap.DISTANCE_LIMIT * 50.0
    assert revolved.approximations(TURNED["diamond"].kind) == []


@requires_freecad
def test_oml_revolved_superellipse_solids(fc):
    """One valid solid each, its outline's volume, and one face to a quarter."""
    solid = fc.module("oml_solid")
    faces = {"upper": 2, "lower": 2, "diamond": 2, "concave": 2, "cusped": 4, "ring": 4}
    for name, segment in TURNED.items():
        found = solid.summary(solid.build(net.control_net(segment, 1.0)))
        assert found["valid"] and found["closed"], name
        assert found["volume_mm3"] == pytest.approx(_turned_volume_mm3(segment), rel=1e-6), name
        assert found["faces"] == faces[name], name


# ------------------------------------------------------------------------------- whole bodies


SOLIDS = {
    "rounded": ((SHAPES["4"], SET), (NEIGHBORS["rounded"], ZERO)),
    "four exponents": ((SHAPES["four exponents"], _angled(-0.17)), (NEIGHBORS["square"], ZERO)),
    "below 2": ((CIRCLE, ZERO), (SHAPES["1.5"], SET)),
    "diamond": ((SHAPES["1"], ZERO), (NEIGHBORS["ellipse"], ZERO)),
    "0.7": ((SHAPES["0.7"], ZERO), (NEIGHBORS["rounded"], ZERO)),
    "20": ((SHAPES["20"], ZERO), (NEIGHBORS["square corners"], ZERO)),
    "flat top": ((SHAPES["flat top"], ZERO), (CIRCLE, ZERO)),
    "two": ((SHAPES["4"], ZERO), (SHAPES["1.5 and 6"], ZERO)),
    "two blank": RUNS["two blank"],
    "point": RUNS["point"],
    "polygon": RUNS["polygon"],
}


@requires_freecad
@pytest.mark.parametrize("name", SOLIDS)
def test_oml_superellipse_body_is_one_valid_solid(fc, name):
    body = _body(*SOLIDS[name])
    solid = fc.module("oml_solid")
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]
    assert found["volume_mm3"] == pytest.approx(_volume_mm3(body), rel=1e-5)


@requires_freecad
@pytest.mark.parametrize("kind", [od.ClosureType.ROUND, od.ClosureType.EDGE, od.ClosureType.SHARP])
def test_oml_superellipse_cap(fc, kind):
    """Each cap closes a superellipse the body leaves straight, half its height ahead."""
    solid = fc.module("oml_solid")
    body = _capped(ZERO, kind)
    body = replace(
        body, stations=(replace(body.stations[0], section=SHAPES["4"]), *body.stations[1:])
    )
    found = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert found["valid"] and found["closed"]
    assert found["bound_box_mm"][0] == pytest.approx(-30.0, abs=0.1)


# ------------------------------------------------------------------------------------- OpenVSP


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


@pytest.mark.parametrize("name", [*SHAPES, "0.2"])
def test_oml_superellipse_round_trips_and_is_openvsps(vsp, tmp_path, name):
    """The section goes out as OpenVSP's own type and comes back the same, and OpenVSP's curve is
    ours within its own approximation of it."""
    section = _even(0.2) if name == "0.2" else SHAPES[name]
    body = _body((CIRCLE, ZERO), (section, ZERO), (CIRCLE, ZERO))
    geom = vsp_io.build(vsp, body)
    assert vsp_io.readback_errors(vsp, geom, body) == []
    assert vsp_io.import_segment(vsp, geom, ()).stations[1].section == section
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 1)
    at = [vsp.ComputeXSecPnt(xs, float(u)) for u in np.linspace(0.0, 1.0, 101)]
    # Beside the cusps of an exponent of 0.2 OpenVSP leaves the formula by 0.05 % of the size.
    allowed = 5e-5 if name == "0.2" else 2e-5
    assert _from_formula_m(section, np.array([[p.y(), p.z()] for p in at])) < allowed


def test_oml_superellipse_tied_halves(vsp):
    """Named top-to-bottom symmetry turns on OpenVSP's tie of the two halves' exponents, and comes
    back as that symmetry; exponents OpenVSP is told to copy are read as it copies them."""
    body = od.only_segment(
        od.parse(_file("height_m = 0.06\ny_power = 4.0\nz_power = 3.0", LEVEL), "body.toml")
    )
    geom = vsp_io.build(vsp, body)
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 0)
    assert vsp.GetParmVal(vsp.GetXSecParm(xs, "Super_TopBotSym")) == 1.0
    vsp.SetParmVal(vsp.GetXSecParm(xs, "Super_M"), 5.0)
    vsp.Update()
    section = vsp_io.import_segment(vsp, geom, ()).stations[0].section
    assert section == od.SuperEllipse(0.1, 0.06, 5.0, 3.0, 5.0, 3.0)


@pytest.mark.parametrize("name", TURNED)
def test_oml_revolved_superellipse_round_trips_and_is_openvsps(vsp, tmp_path, name):
    segment = TURNED[name]
    vsp_io.export(vsp, od.Definition("S", (segment,), None), tmp_path / "s.vsp3")
    geom = vsp_io.find_geom(vsp, "S")
    got = vsp_io.import_segment(vsp, geom, ())
    assert got.kind.section == segment.kind.section
    curve = []
    for span in revolved.outline(segment.kind, "S"):
        basis = loft.bernstein_basis(len(span.weights) - 1, np.linspace(0.0, 1.0, 200))
        w = basis @ span.weights
        curve.append((basis @ (span.poles * span.weights[:, None])) / w[:, None])
    ours = np.vstack(curve)
    for u in np.linspace(0.0, 1.0, 101):
        p = vsp.CompPnt01(geom, 0, 0.1, float(u))
        q = np.array([p.x(), math.hypot(p.y(), p.z())])
        assert np.hypot(*(ours - q).T).min() < 1e-4


@pytest.mark.parametrize("name", SHAPES)
def test_oml_superellipse_plane_section_is_the_loft(name):
    """The edit curve the export writes for a plane across the body is the loft's section there,
    its knots far enough apart for OpenVSP."""
    cut = plane_sections.SpanSections(
        _body((SHAPES[name], ZERO), (NEIGHBORS["uneven corners"], ZERO)), 0
    )
    x = 0.4 * cut.ends[1]
    found = cut.at(x)
    t = np.array([*found.curve.t, found.curve.t[0] + od.T_PERIOD])
    assert np.diff(t).min() > plane_sections.LEAST_KNOT_T / 2
    drawn = sec.free_form(found.curve, "cut").segments
    places = np.linspace(0.0, cut.pieces, 30 * cut.pieces, endpoint=False)
    ours = np.array([cut._point(x, float(g))[0] for g in places])
    ours = np.vstack([ours, ours[:1]]) - [found.y_m, found.z_m]
    a, b = ours[:-1], ours[1:]
    long = np.maximum(((b - a) ** 2).sum(axis=1), 1e-300)
    for g in drawn:
        for f in (0.2, 0.5, 0.8):
            q = g.point(f)
            along = np.clip(((q - a) * (b - a)).sum(axis=1) / long, 0.0, 1.0)
            assert np.hypot(*(a + along[:, None] * (b - a) - q).T).min() < 1e-5


EXPORTED = {
    "two": ((SHAPES["4"], ZERO), (SHAPES["2.5"], ZERO)),
    "ellipse": ((SHAPES["four exponents"], ZERO), (NEIGHBORS["ellipse"], ZERO)),
    "rounded": ((SHAPES["4"], ZERO), (NEIGHBORS["rounded"], ZERO)),
    "below 2": ((SHAPES["1.5"], _angled(0.17)), (NEIGHBORS["square"], ZERO)),
    "diamond": ((SHAPES["1"], ZERO), (NEIGHBORS["rounded"], ZERO)),
    "polygon": ((SQUARE_POLYGON, ZERO), (SHAPES["4"], ZERO)),
}


@requires_freecad
@pytest.mark.parametrize("name", EXPORTED)
def test_oml_superellipse_export_holds_the_tolerances(vsp, fc, name):
    body = _body(*EXPORTED[name])
    chosen = ads.choose(vsp, body, fc)
    tolerance = ads.eq.tolerances(body, 1.0)
    assert max(chosen.distance_mm) <= tolerance["between_stations_mm"]
    assert max(chosen.angle_rad) <= tolerance["normal_angle_rad"]


# ------------------------------------------------------------------- an inward angle that folds

FOLDING = {
    "superellipse": (od.SuperEllipse(0.1, 0.06, 1.2, 1.2, 1.2, 1.2), -5, 0),
    "superellipse 1.5": (od.SuperEllipse(0.1, 0.06, 1.5, 1.5, 1.5, 1.5), -20, -2),
    "ellipse": (od.Ellipse(0.1, 0.01), -10, -2),
    "small corners": (_rounded(0.1, 0.06, 0.0005), -20, -5),
    "ellipse outward": (od.Ellipse(0.1, 0.01), -10, 20),
    "corners outward": (_rounded(0.1, 0.06, 0.0005), -20, 20),
}


@pytest.mark.parametrize("name", FOLDING)
def test_oml_folded_loft_refused(name):
    """FreeCAD calls a solid that folds over itself valid and cuts it wrongly, so none is made."""
    section, angle_deg, _ = FOLDING[name]
    body = _body((section, _angled(math.radians(angle_deg))), (NEIGHBORS["rounded"], ZERO))
    with pytest.raises(loft.LoftRefused, match="'s0' and 's1'.*OQ-DES-OML103"):
        net.control_net(body, 1.0)


@pytest.mark.parametrize("name", FOLDING)
def test_oml_loft_that_does_not_fold_goes_on(name):
    section, _, angle_deg = FOLDING[name]
    body = _body((section, _angled(math.radians(angle_deg))), (NEIGHBORS["rounded"], ZERO))
    assert net.control_net(body, 1.0)["patches"]
