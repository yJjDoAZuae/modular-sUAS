"""The revolved cross-section (oml.md section 3.9; IP-OML-46): one section revolved about the
segment's axis, one to one with OpenVSP's body of revolution.

FreeCAD revolves the section's exact outline, so its solids are measured against the shapes they
are by definition, a sphere and rings, and against OpenVSP's surface of the same section, which
only approximates the turn: OpenVSP draws each circle around the axis as cubics.
"""

import math
from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import definition as od
from oml import equivalence, net, revolved, vsp_io

#: How closely FreeCAD's integrated volume matches a shape's exact volume, relative.
VOLUME_RELATIVE = 1e-9
#: How far, as a fraction of the radius, OpenVSP's circles around the axis, drawn as cubics, lie
#: from round (oml.md section 3.9, measured 2026-12-18: 2.0e-4).
OPENVSP_ROUND = 2.1e-4
#: The points sampled along the section and around the axis.
SAMPLES = 24
#: The points along each span of the outline that its chords join: 256 hold a 0.2 m corner to 1e-6 m.
CHAIN = 256
#: Rounding, as a fraction of a length.
ROUNDING = 1e-12

RECTANGLE = {
    "width_m": 2.0,
    "height_m": 1.0,
    "corner_radius_m": {
        od.Corner.TOP_RIGHT: 0.2,
        od.Corner.BOTTOM_RIGHT: 0.15,
        od.Corner.BOTTOM_LEFT: 0.1,
        od.Corner.TOP_LEFT: 0.05,
    },
    "skew": 0.2,
    "vskew": 0.0,
    "keystone": 0.4,
    "key_corner": True,
}
CIRCLE = od.Circle(0.2)
ELLIPSE = od.Ellipse(0.4, 0.1)
ROUNDED = od.RoundedRectangle(**RECTANGLE)
FILE = """format = 1
name = "spinner"

[[segment]]
name = "S"

[segment.tessellation]
points_round = 33
points_along = 41

[segment.revolved]
mode = "flow_through"
diameter_m = 1.0
angle_rad = 0.1

[segment.revolved.section]
type = "circle"
diameter_m = 0.2
"""


def _segment(
    mode: od.RevolvedMode,
    section: od.Section,
    diameter_m: float | None = None,
    angle_rad: float | None = None,
) -> od.Segment:
    kind = od.Revolved(mode, section, diameter_m, angle_rad)
    planes = (od.MirrorPlane("oblique", (0.0, 0.6, 0.8)),)
    return od.Segment("S", (), planes, None, 33, kind=kind, points_along=41)


def _ring(section: od.Section, diameter_m: float, angle_rad: float = 0.0) -> od.Segment:
    return _segment(od.RevolvedMode.FLOW_THROUGH, section, diameter_m, angle_rad)


UPPER, LOWER = od.RevolvedMode.UPPER, od.RevolvedMode.LOWER
#: Each mode, of a section whose four corners and two halves all differ.
BODIES = {
    "upper": _segment(UPPER, ROUNDED),
    "lower": _segment(LOWER, ROUNDED),
    "ring": _ring(ROUNDED, 4.0),
    "tilted_ring": _ring(ROUNDED, 4.0, 0.3),
    "ring_tilted_out": _ring(ROUNDED, 4.0, -0.5),
}


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _points_m(segment: od.Segment, samples: int = SAMPLES) -> np.ndarray:
    """Points along the outline, as (x, radius)."""
    out = []
    for span in revolved.outline(segment.kind, segment.name):
        n = len(span.weights) - 1
        for t in np.linspace(0.0, 1.0, samples):
            basis = [math.comb(n, i) * t**i * (1 - t) ** (n - i) for i in range(n + 1)]
            w = np.array(basis) * span.weights
            out.append(w @ span.poles / w.sum())
    return np.array(out)


def _openvsp(vsp, kind: od.Revolved) -> str:
    """OpenVSP's body of revolution of the same rounded rectangle."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("BODYOFREVOLUTION")
    vsp.Update()
    vsp.ChangeBORXSecShape(geom, vsp.XS_ROUNDED_RECTANGLE)
    vsp.Update()
    s = kind.section
    r = s.corner_radius_m
    modes = {
        od.RevolvedMode.UPPER: vsp.BOR_UPPER,
        od.RevolvedMode.LOWER: vsp.BOR_LOWER,
        od.RevolvedMode.FLOW_THROUGH: vsp.BOR_FLOWTHROUGH,
    }
    for group, values in (
        (
            "XSecCurve",
            {
                "RoundedRect_RadiusSymmetryType": vsp.SYM_NONE,
                "RoundedRect_Width": s.width_m,
                "RoundedRect_Height": s.height_m,
                "RoundRectXSec_Radius": r[od.Corner.TOP_RIGHT],
                "RoundRectXSec_RadiusBR": r[od.Corner.BOTTOM_RIGHT],
                "RoundRectXSec_RadiusBL": r[od.Corner.BOTTOM_LEFT],
                "RoundRectXSec_RadiusTL": r[od.Corner.TOP_LEFT],
                "RoundRect_Skew": s.skew,
                "RoundRect_VSkew": s.vskew,
                "RoundRect_Keystone": s.keystone,
            },
        ),
        (
            "Design",
            {
                "Mode": modes[kind.mode],
                "Diameter": kind.diameter_m or 0.0,
                "Angle": math.degrees(kind.angle_rad or 0.0),
            },
        ),
    ):
        for name, value in values.items():
            vsp.SetParmVal(vsp.FindParm(geom, name, group), float(value))
    vsp.Update()
    return str(geom)


def test_oml_revolved_reads_and_round_trips():
    """A segment holding a revolved table is that kind: no stations, one section and its mode, and
    the file written from it reads back the same (oml_definition.md)."""
    d = od.parse(FILE, "spinner.toml")
    segment = d.segments[0]
    assert segment.kind == od.Revolved(od.RevolvedMode.FLOW_THROUGH, od.Circle(0.2), 1.0, 0.1)
    assert segment.stations == ()
    assert (segment.points_round, segment.points_along) == (33, 41)
    assert od.parse(od.dumps(d), "again.toml") == d
    for body in BODIES.values():
        whole = od.Definition("w", (body,), None)
        assert od.parse(od.dumps(whole), "again.toml") == whole


@pytest.mark.parametrize(
    "change, field, why",
    [
        (('mode = "flow_through"', 'mode = "middle"'), "revolved.mode", "must be one of"),
        (('mode = "flow_through"', 'mode = "upper"'), "revolved.diameter_m", "flow_through"),
        (("diameter_m = 1.0\n", ""), "revolved.diameter_m", "is required"),
        (("diameter_m = 1.0", "diameter_m = -1.0"), "revolved.diameter_m", "must be >= 0"),
        (("angle_rad = 0.1", "angle_rad = 4.0"), "revolved.angle_rad", "from -pi to pi"),
        (("angle_rad = 0.1", "tilt_rad = 0.1"), "revolved.tilt_rad", "is not a key here"),
        (
            ('type = "circle"\ndiameter_m = 0.2', 'type = "point"'),
            "section.type",
            "no outline to revolve",
        ),
        (("points_along = 41", "points_along = 40"), "tessellation.points_along", "4k + 1"),
    ],
)
def test_oml_revolved_refused(change, field, why):
    """Each key is held to what its mode takes, and a refusal names the key."""
    old, new = change
    assert old in FILE
    with pytest.raises(od.DefinitionError) as e:
        od.parse(FILE.replace(old, new), "spinner.toml")
    assert field in str(e.value) and why in str(e.value)


def test_oml_revolved_circle_half_is_a_circle():
    """Either half of a circle runs from the axis at the origin to the axis a diameter behind, at
    the circle's radius from its center throughout."""
    for mode in (UPPER, LOWER):
        points = _points_m(_segment(mode, CIRCLE))
        assert points[0] == pytest.approx([0.0, 0.0], abs=ROUNDING)
        assert points[-1] == pytest.approx([0.2, 0.0], abs=ROUNDING)
        assert np.hypot(points[:, 0] - 0.1, points[:, 1]) == pytest.approx(0.1, rel=ROUNDING)


def test_oml_revolved_half_of_spline_split_between_its_points():
    """A free-form section whose points leave out t = 2 is split there inside a segment, and the
    two parts are the segment itself: here a Bezier curve that is a level-ended loop."""
    k = 0.5
    curve = od.BezierSpline(
        1.0,
        0.5,
        ((k, 0.0), (k, -k), (-k, -k), (-k, 0.0), (-k, k), (k, k)),
        (0.0, 2.0),
        (True, True),
    )
    cut = od.BezierSpline(1.0, 0.5, curve.points, (0.0, 1.5), (True, True))
    assert len(revolved.outline(od.Revolved(UPPER, curve), "S")) == 1
    with pytest.raises(ValueError, match="OQ-DES-OML80"):
        revolved.outline(od.Revolved(UPPER, cut), "S")


def test_oml_revolved_size_and_scale():
    """The body's size for the tolerances is its largest diameter, and a unit size multiplies every
    length of it and no angle."""
    ring = _ring(CIRCLE, 1.0, 0.2)
    radius = 0.5 - 0.1 * math.sin(0.2) + 0.1
    assert equivalence.body_size_m(ring, 1.0) == pytest.approx(2 * radius, rel=ROUNDING)
    doubled = net.scaled(ring, 2.0).kind
    assert doubled == od.Revolved(od.RevolvedMode.FLOW_THROUGH, od.Circle(0.4), 2.0, 0.2)


@pytest.mark.parametrize(
    "segment",
    [
        _segment(UPPER, od.RoundedRectangle(**{**RECTANGLE, "vskew": 0.2})),
        _ring(CIRCLE, 0.1),
        _ring(CIRCLE, 0.3, 1.5),
        _segment(
            LOWER,
            od.Polygon(
                1.0,
                0.5,
                ((0.5, 0.0), (0.2, -0.5), (0.0, 0.2), (-0.2, -0.5), (-0.5, 0.0), (0.0, 0.5)),
                (0.0, 0.5, 1.0, 1.5, 2.0, 3.0),
            ),
        ),
    ],
    ids=["ends_off_axis", "ring_on_axis", "ring_tilted_across", "half_dips_across"],
)
def test_oml_revolved_across_the_axis_refused(segment):
    """A section that does not keep to one side of the axis is refused, naming the open question of
    what body it makes."""
    with pytest.raises(ValueError, match="OQ-DES-OML80"):
        net.control_net(segment)


@pytest.mark.parametrize("name", BODIES)
def test_oml_revolved_outline_is_openvsp_surface(vsp, name):
    """OpenVSP's surface of the same body lies on the outline, at the radii its cubics draw."""
    kind = BODIES[name].kind
    geom = _openvsp(vsp, kind)
    ours = _points_m(BODIES[name], CHAIN)
    # Dense enough that the chord between two neighbors stands for the outline between them.
    worst = 0.0
    for w in np.linspace(0.0, 1.0, SAMPLES + 1):
        for u in np.linspace(0.0, 1.0, SAMPLES + 1):
            p = vsp.CompPnt01(geom, 0, float(u), float(w))
            q = np.array([p.x(), math.hypot(p.y(), p.z())])
            worst = max(worst, _to_chain_m(q, ours))
    assert worst < OPENVSP_ROUND * equivalence.body_size_m(BODIES[name], 1.0) / 2


def _to_chain_m(q: np.ndarray, chain: np.ndarray) -> float:
    a, b = chain[:-1], chain[1:]
    d = b - a
    squared = np.maximum((d**2).sum(axis=1), np.finfo(float).tiny)
    t = np.clip(((q - a) * d).sum(axis=1) / squared, 0.0, 1.0)
    return float(np.hypot(*(a + t[:, None] * d - q).T).min())


@requires_freecad
def test_oml_revolved_solids_exact(fc):
    """A circle's half gives a sphere, an ellipse's a spheroid, and a flow-through circle a ring, a
    torus, whose volumes are the exact ones; each is one valid solid with no end face."""
    solid = fc.module("oml_solid")
    tilt = 0.2
    center = 0.5 - 0.1 * math.sin(tilt)
    for segment, exact_m3 in (
        (_segment(UPPER, CIRCLE), 4 / 3 * math.pi * 0.1**3),
        (_segment(LOWER, ELLIPSE), 4 / 3 * math.pi * 0.2 * 0.05**2),
        (_ring(CIRCLE, 1.0), 2 * math.pi * 0.5 * math.pi * 0.1**2),
        (_ring(CIRCLE, 1.0, tilt), 2 * math.pi * center * math.pi * 0.1**2),
    ):
        s = solid.summary(solid.build(net.control_net(segment)))
        assert s["valid"] and s["closed"] and s["solids"] == 1 and s["planar_faces"] == 0
        assert s["volume_mm3"] == pytest.approx(exact_m3 * net.MM_PER_M**3, rel=VOLUME_RELATIVE)


@requires_freecad
def test_oml_revolved_solid_on_openvsp_surface(fc, vsp):
    """FreeCAD's solid of each mode against OpenVSP's surface of the same section: every OpenVSP
    point within the distance its cubic circles stand from round."""
    solid = fc.module("oml_solid")
    for name, segment in BODIES.items():
        built = solid.build(net.control_net(segment))
        assert solid.summary(built)["valid"], name
        geom = _openvsp(vsp, segment.kind)
        theirs = [
            vsp.CompPnt01(geom, 0, i / SAMPLES, j / SAMPLES)
            for i in range(SAMPLES + 1)
            for j in range(SAMPLES + 1)
        ]
        theirs_mm = [[p.x() * 1e3, p.y() * 1e3, p.z() * 1e3] for p in theirs]
        allowed = OPENVSP_ROUND * equivalence.body_size_m(segment, 1.0) / 2
        assert max(solid.distances_to_solid_mm(built, theirs_mm)) / net.MM_PER_M < allowed, name


def _on_ellipse(angle: float) -> tuple[float, float]:
    return 0.5 * math.cos(angle), -0.5 * math.sin(angle)


def _handles(i: int, count: int) -> list[tuple[float, float]]:
    """Segment `i` of `count` around an ellipse as a Bezier's first three points, its handles along
    the tangents at its ends."""
    a, b = (2.0 * math.pi * k / count for k in (i, i + 1))
    k = 4.0 / 3.0 * math.tan((b - a) / 4.0)
    (ax, ay), (bx, by) = _on_ellipse(a), _on_ellipse(b)
    (dax, day), (dbx, dby) = _on_ellipse(a + math.pi / 2), _on_ellipse(b + math.pi / 2)
    return [(ax, ay), (ax + k * dax, ay + k * day), (bx - k * dbx, by - k * dby)]


#: More points than the 13 OpenVSP starts an edit curve with, unevenly spread, and fewer.
MANY = 24
MANY_T = tuple(4.0 * (i / MANY) ** 1.3 for i in range(MANY))
#: A Bezier section of six segments, 18 points, every other one free to be made a corner.
SEGMENTS = 6
EXPORTED = {
    "upper": BODIES["upper"],
    "lower": BODIES["lower"],
    "tilted_ring": BODIES["tilted_ring"],
    "circle": _segment(UPPER, CIRCLE),
    "ellipse_ring": _ring(ELLIPSE, 1.0, -0.2),
    "polygon": _segment(
        UPPER,
        od.Polygon(2.0, 1.0, ((0.5, 0.0), (-0.1, -0.5), (-0.5, 0.0), (0.2, 0.5)), (0, 1, 2, 3)),
    ),
    "hermite_ring": _ring(
        od.HermiteSpline(2.0, 1.0, tuple(_on_ellipse(math.pi / 2 * t) for t in MANY_T), MANY_T), 4.0
    ),
    "bezier": _segment(
        LOWER,
        od.BezierSpline(
            2.0,
            1.0,
            tuple(p for i in range(SEGMENTS) for p in _handles(i, SEGMENTS)),
            tuple(4.0 * i / SEGMENTS for i in range(SEGMENTS)),
            tuple(i % 2 == 0 for i in range(SEGMENTS)),
        ),
    ),
}


def _numbers(section: od.Section) -> list[float]:
    """Every number the section holds, in order."""
    out: list[float] = []
    for name in type(section).__dataclass_fields__:
        value = getattr(section, name)
        if isinstance(value, dict):
            value = [value[c] for c in od.Corner]
        out += np.ravel(np.array(value, dtype=float)).tolist()
    return out


@pytest.mark.parametrize("name", EXPORTED)
def test_oml_revolved_export_import_round_trip(vsp, tmp_path: Path, name):
    """Each mode and each type of section exports as OpenVSP's body of revolution and imports back
    the same, its tessellation, placement and parent with it (oml.md sections 4 and 5)."""
    segment = EXPORTED[name]
    parent = od.Segment("Pod", (), (), None, 9, kind=od.Pod(1.5, 7.5), points_along=12)
    child = od.Segment(
        "S",
        (),
        segment.mirror_planes,
        None,
        33,
        location_m=(0.5, 0.3, -0.1),
        rotation_rad=(0.1, -0.2, 0.3),
        parent="Pod",
        kind=segment.kind,
        points_along=41,
    )
    path = tmp_path / "s.vsp3"
    vsp_io.export(vsp, od.Definition("S", (parent, child), None), path)
    geom = vsp_io.find_geom(vsp, "S")
    assert vsp.GetGeomTypeName(geom) == "BodyOfRevolution"
    got = vsp_io.import_model(vsp, "S", [("Pod", ()), ("S", child.mirror_planes)]).segments[1]
    assert (got.points_round, got.points_along) == (33, 41)
    assert (got.parent, got.stations, got.mirror_planes) == ("Pod", (), child.mirror_planes)
    assert got.location_m == pytest.approx(child.location_m, abs=1e-15)
    assert got.rotation_rad == pytest.approx(child.rotation_rad, abs=1e-15)
    assert got.kind.mode is segment.kind.mode
    assert got.kind.diameter_m == segment.kind.diameter_m
    assert got.kind.angle_rad == pytest.approx(segment.kind.angle_rad, rel=ROUNDING)
    assert type(got.kind.section) is type(segment.kind.section)
    assert _numbers(got.kind.section) == pytest.approx(_numbers(segment.kind.section), abs=ROUNDING)


@pytest.mark.parametrize("name", ["polygon", "hermite_ring", "bezier"])
def test_oml_revolved_exported_points_are_the_surface(vsp, tmp_path: Path, name):
    """A free-form section's body in OpenVSP is the definition's outline swept around, so the
    points written by parameter are the curve OpenVSP draws."""
    segment = EXPORTED[name]
    vsp_io.export(vsp, od.Definition("S", (segment,), None), tmp_path / "s.vsp3")
    geom = vsp_io.find_geom(vsp, "S")
    ours = _points_m(segment, CHAIN)
    allowed = OPENVSP_ROUND * equivalence.body_size_m(segment, 1.0) / 2
    for w in np.linspace(0.0, 1.0, 4 * SAMPLES + 1):
        p = vsp.CompPnt01(geom, 0, 0.1, float(w))
        assert _to_chain_m(np.array([p.x(), math.hypot(p.y(), p.z())]), ours) < allowed


def test_oml_revolved_spiral_exports_as_its_edit_curve(vsp, tmp_path: Path):
    """A spiral-cornered section goes to OpenVSP as the edit curve that stands for it at a station
    (oml.md section 5), within the same tolerance of the true section."""
    spiral = od.SpiralRoundedRectangle(
        width_m=2.0,
        height_m=1.0,
        corner_radius_m=dict.fromkeys(od.Corner, 0.2),
        transition_length_m=dict.fromkeys(od.Corner, 0.1),
    )
    segment = _ring(spiral, 4.0)
    vsp_io.export(vsp, od.Definition("S", (segment,), None), tmp_path / "s.vsp3")
    got = vsp_io.import_segment(vsp, vsp_io.find_geom(vsp, "S"), ())
    assert isinstance(got.kind.section, od.BezierSpline)
    ours = _points_m(segment, CHAIN)
    allowed = equivalence.AT_STATIONS_FRACTION * equivalence.body_size_m(segment, 1.0)
    for q in _points_m(got, SAMPLES):
        assert _to_chain_m(q, ours) < allowed


def _imported(vsp, change) -> od.Segment:
    """OpenVSP's own body of revolution, changed by `change`, imported."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("BODYOFREVOLUTION")
    vsp.Update()
    change(geom)
    vsp.Update()
    return vsp_io.import_segment(vsp, geom, ())


@pytest.mark.parametrize("parm", vsp_io.STATION_CURVE_DEFAULTS)
def test_oml_revolved_import_moved_section_refused(vsp, parm):
    """A section OpenVSP moves, turns or scales is refused, as a station's is."""

    def move(geom: str) -> None:
        vsp.ChangeBORXSecShape(geom, vsp.XS_ELLIPSE)
        moved = vsp_io.STATION_CURVE_DEFAULTS[parm] + 0.2
        vsp.SetParmVal(vsp.FindParm(geom, parm, vsp_io.XSEC_CURVE), moved)

    with pytest.raises(vsp_io.ModelRefused, match=f"section: {parm} is"):
        _imported(vsp, move)


def test_oml_revolved_import_point_refused(vsp):
    """A point has no outline to revolve."""
    with pytest.raises(vsp_io.ModelRefused, match="no outline to revolve"):
        _imported(vsp, lambda geom: vsp.ChangeBORXSecShape(geom, vsp.XS_POINT))


def test_oml_revolved_import_folds_rotation_center(vsp):
    """OpenVSP measures the rotation center along the section's width, tilted or not: turned half a
    turn about z at `Origin` 0.5, a ring 3 m long turns about x = 1.5 m, so its segment sits at
    x = 3 m, turned the same (measured 2026-12-18)."""

    def turn(geom: str) -> None:
        vsp.ChangeBORXSecShape(geom, vsp.XS_ELLIPSE)
        vsp.SetParmVal(vsp.FindParm(geom, "Ellipse_Width", vsp_io.XSEC_CURVE), 3.0)
        for name, group, value in (
            ("Diameter", "Design", 6.0),
            ("Angle", "Design", 30.0),
            ("Origin", "XForm", 0.5),
            ("Z_Rel_Rotation", "XForm", 180.0),
        ):
            vsp.SetParmVal(geom, name, group, value)

    got = _imported(vsp, turn)
    assert got.location_m == pytest.approx((3.0, 0.0, 0.0), abs=ROUNDING)
    assert got.kind.angle_rad == pytest.approx(math.radians(30.0))


def test_oml_revolved_import_absolute_display_is_the_same(vsp):
    """OpenVSP's switch to show an edit curve's points as lengths leaves the points it stores, and
    so the section read, as they were."""

    def section(flag: float) -> list[float]:
        def change(geom: str) -> None:
            vsp.ChangeBORXSecShape(geom, vsp.XS_EDIT_CURVE)
            vsp.Update()
            for parm, value in (("Width", 2.0), ("Height", 3.0), ("AbsoluteFlag", flag)):
                vsp.SetParmVal(vsp.FindParm(geom, parm, vsp_io.XSEC_CURVE), value)

        got = _imported(vsp, change)
        surface = [vsp.CompPnt01(vsp.FindGeoms()[0], 0, 0.1, i / SAMPLES) for i in range(SAMPLES)]
        return [*_numbers(got.kind.section), *(c for p in surface for c in (p.x(), p.y()))]

    assert section(1.0) == pytest.approx(section(0.0), abs=ROUNDING)
