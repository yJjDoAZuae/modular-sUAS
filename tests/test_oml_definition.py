"""Tests for oml.definition: the OML definition file (doc/schemas/oml_definition.md).

Reading checks every constraint the schema states, and refuses a file naming the file, the station
and the field, so that a mistyped value fails at the line that holds it rather than in the
geometry. Writing produces the layout a designer writes, and reads back to an equal definition.
"""

import math
from pathlib import Path

import pytest
from oml import definition as od

VALID = """
format = 1
name = "nose"

[tessellation]
points_round = 73

[[mirror_plane]]
name = "y0"
normal = [0.0, 1.0, 0.0]

[[station]]
name = "tip"
x_m = 0.0
section = { type = "point" }
[station.controls.next.all_sides]
angle_rad = 1.5707963267948966
strength = 0.75
curvature = 0.0

[[station]]
name = "bulkhead"
x_m = 0.05
continuity = 2
points_along = 20
[station.section]
type = "rounded_rectangle"
width_m = 0.1
height_m = 0.1
corner_radius_m = 0.01
[station.controls.both.all_sides]
angle_rad = 0.0
strength = 1.0
curvature = 0.0

[[station]]
name = "aft"
x_m = 0.08
points_along = 12
section = { type = "circle", diameter_m = 0.085 }
[station.controls.previous.all_sides]
angle_rad = 0.0
curvature = 0.0
"""


def _parse(text: str) -> od.Definition:
    return od.parse(text, "shape.toml")


def _refused(text: str) -> od.DefinitionError:
    with pytest.raises(od.DefinitionError) as caught:
        _parse(text)
    return caught.value


# ---------------------------------------------------------------------------------- reading


def test_oml_definition_valid_file_reads():
    d = _parse(VALID)
    assert d.name == "nose"
    assert [s.name for s in d.stations] == ["tip", "bulkhead", "aft"]
    assert d.stations[1].section == od.RoundedRectangle(
        width_m=0.1,
        height_m=0.1,
        corner_radius_m=dict.fromkeys(od.Corner, 0.01),
        skew=0.0,
        vskew=0.0,
        keystone=0.5,
        key_corner=True,
    )
    assert d.mirror_planes == (od.MirrorPlane("y0", (0.0, 1.0, 0.0)),)


def test_oml_definition_controls_both_and_all_sides_expand():
    bulkhead = _parse(VALID).stations[1]
    expected = od.SideControls(angle_rad=0.0, strength=1.0, slew_rad=0.0, curvature=0.0)
    for direction in od.Direction:
        for side in od.Side:
            assert bulkhead.controls[direction][side] == expected


def test_oml_definition_strength_and_slew_default_where_angle_set():
    aft = _parse(VALID).stations[2]
    assert aft.controls[od.Direction.PREVIOUS][od.Side.TOP] == od.SideControls(
        angle_rad=0.0, strength=1.0, slew_rad=0.0, curvature=0.0
    )


def test_oml_definition_absent_controls_are_unset():
    tip = _parse(VALID).stations[0]
    assert tip.controls[od.Direction.PREVIOUS][od.Side.RIGHT] == od.UNSET


def test_oml_definition_side_table_overrides_all_sides_key_by_key():
    text = VALID.replace(
        "[station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n",
        "[station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
        "[station.controls.both.top]\nstrength = 2.0\n",
    )
    bulkhead = _parse(text).stations[1]
    assert bulkhead.controls[od.Direction.NEXT][od.Side.TOP].strength == 2.0
    assert bulkhead.controls[od.Direction.NEXT][od.Side.TOP].angle_rad == 0.0
    assert bulkhead.controls[od.Direction.NEXT][od.Side.RIGHT].strength == 1.0


def test_oml_definition_corner_values_per_corner():
    text = VALID.replace(
        "corner_radius_m = 0.01",
        "corner_radius_m = { bottom_right = 0.01, bottom_left = 0.02, top_left = 0.03, "
        "top_right = 0.04 }",
    )
    rr = _parse(text).stations[1].section
    assert rr.corner_radius_m[od.Corner.TOP_RIGHT] == 0.04
    assert rr.corner_radius_m[od.Corner.BOTTOM_LEFT] == 0.02


def test_oml_definition_read_names_the_file(tmp_path: Path):
    path = tmp_path / "bad.toml"
    path.write_text(VALID.replace("width_m = 0.1", "width_m = -0.1"), encoding="utf-8")
    with pytest.raises(od.DefinitionError) as caught:
        od.read(path)
    assert str(path) in str(caught.value)


# ------------------------------------------------- every constraint refused, naming its place


@pytest.mark.parametrize(
    ("old", "new", "station", "field"),
    [
        ("x_m = 0.08", "x_m = 0.04", "aft", "x_m"),
        ("width_m = 0.1", "width_m = 0.0", "bulkhead", "section.width_m"),
        ("diameter_m = 0.085", "diameter_m = -0.085", "aft", "section.diameter_m"),
        ("corner_radius_m = 0.01", "corner_radius_m = 0.06", "bulkhead", "section.corner_radius_m"),
        (
            "corner_radius_m = 0.01",
            "corner_radius_m = -0.01",
            "bulkhead",
            "section.corner_radius_m",
        ),
        ("continuity = 2", "continuity = 3", "bulkhead", "continuity"),
        (
            'name = "aft"\nx_m = 0.08',
            'name = "aft"\ncontinuity = 1\nx_m = 0.08',
            "aft",
            "continuity",
        ),
        ("strength = 1.0", "strength = 0.0", "bulkhead", "controls.both.all_sides.strength"),
        (
            "angle_rad = 0.0\nstrength = 1.0",
            "angle_rad = 2.0\nstrength = 1.0",
            "bulkhead",
            "controls.both.all_sides.angle_rad",
        ),
        (
            "[station.controls.previous.all_sides]\nangle_rad = 0.0\n",
            "[station.controls.previous.all_sides]\nstrength = 2.0\n",
            "aft",
            "controls.previous.all_sides.strength",
        ),
        ("height_m = 0.1", "height_m = 0.1\nunknown_key = 1", "bulkhead", "section.unknown_key"),
        ('type = "rounded_rectangle"', 'type = "super_ellipse"', "bulkhead", "section.type"),
        ('type = "rounded_rectangle"', 'type = "file_fuse"', "bulkhead", "section.type"),
        (
            'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\ncorner_radius_m = 0.01',
            'type = "point"',
            "bulkhead",
            "section.type",
        ),
        (
            "corner_radius_m = 0.01",
            "corner_radius_m = { top_left = 0.01 }",
            "bulkhead",
            "section.corner_radius_m",
        ),
        (
            "[station.controls.both.all_sides]",
            "[station.controls.next.all_sides]\nangle_rad = 0.0\n[station.controls.both.all_sides]",
            "bulkhead",
            "controls.both",
        ),
    ],
)
def test_oml_definition_file_invalid_value_named(old, new, station, field):
    assert old in VALID
    error = _refused(VALID.replace(old, new, 1))
    assert error.source == "shape.toml"
    assert error.station == station
    assert error.field == field
    assert "shape.toml" in str(error) and station in str(error) and field in str(error)


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ("normal = [0.0, 1.0, 0.0]", "normal = [0.0, 0.9, 0.0]", "mirror_plane.normal"),
        ("normal = [0.0, 1.0, 0.0]", "normal = [0.6, 0.8, 0.0]", "mirror_plane.normal"),
        ("format = 1", "format = 2", "format"),
        ('name = "nose"', "", "name"),
    ],
)
def test_oml_definition_file_level_invalid_value_named(old, new, field):
    error = _refused(VALID.replace(old, new, 1))
    assert error.field == field
    assert error.station is None


def test_oml_definition_duplicate_station_name_refused():
    error = _refused(VALID.replace('name = "aft"', 'name = "bulkhead"'))
    assert error.field == "name" and error.station == "bulkhead"


def test_oml_definition_spiral_needs_limits():
    text = VALID.replace(
        'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\ncorner_radius_m = 0.01',
        'type = "spiral_rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\n'
        "corner_radius_m = 0.01\ntransition_length_m = 0.01",
    )
    assert _refused(text).field == "limits"
    with_limits = text.replace(
        'name = "nose"\n',
        'name = "nose"\nlimits = { min_corner_radius_m = 0.005, max_setback_m = 0.03 }\n',
    )
    assert isinstance(_parse(with_limits).stations[1].section, od.SpiralRoundedRectangle)
    under = with_limits.replace("min_corner_radius_m = 0.005", "min_corner_radius_m = 0.02")
    error = _refused(under)
    assert (error.station, error.field) == ("bulkhead", "section.corner_radius_m")


@pytest.mark.parametrize("type_name", ["super_ellipse", "file_fuse", "general_fuse", "airfoil"])
def test_oml_unsupported_types_refused(type_name):
    error = _refused(VALID.replace('type = "rounded_rectangle"', f'type = "{type_name}"'))
    assert (error.station, error.field) == ("bulkhead", "section.type")
    assert type_name in str(error)


def _free_form(type_name: str, extra: str = "") -> str:
    return VALID.replace(
        'section = { type = "circle", diameter_m = 0.085 }',
        f'section = {{ type = "{type_name}", width_m = 0.1, height_m = 0.08, '
        "points = [[0.5, 0.0], [0.0, -0.5], [-0.5, 0.0], [0.0, 0.5]], "
        f"t = [0.0, 1.0, 2.0, 3.0]{extra} }}",
    )


@pytest.mark.parametrize(
    ("type_name", "cls"), [("polygon", od.Polygon), ("hermite_spline", od.HermiteSpline)]
)
def test_oml_definition_free_form_reads_and_round_trips(type_name, cls):
    d = _parse(_free_form(type_name))
    section = d.stations[2].section
    assert type(section) is cls
    assert section.t == (0.0, 1.0, 2.0, 3.0)
    assert _parse(od.dumps(d)) == d
    bad = _free_form(type_name).replace("t = [0.0, 1.0, 2.0, 3.0]", "t = [0.0, 2.0, 1.0, 3.0]")
    assert _refused(bad).field == "section.t"


@pytest.mark.parametrize("type_name", ["polygon", "hermite_spline"])
def test_oml_definition_smooth_only_on_bezier_spline(type_name):
    """`smooth` belongs to the Bezier spline alone; on the other two it is an unknown key."""
    error = _refused(_free_form(type_name, ", smooth = [true, true, true, true]"))
    assert (error.station, error.field) == ("aft", "section.smooth")


# ------------------------------------------------------------------------------------ writing

RICH = """
format = 1
name = "everything"
limits = { min_corner_radius_m = 0.002, max_setback_m = 0.04 }

[tessellation]
points_round = 1001

[[mirror_plane]]
name = "y0"
normal = [0.0, 1.0, 0.0]

[[mirror_plane]]
name = "z0"
normal = [0.0, 0.0, 1.0]

[[station]]
name = "a"
x_m = -0.01
y_m = 0.001
z_m = -0.002
section = { type = "ellipse", width_m = 0.03, height_m = 0.02 }
[station.controls.next.right]
angle_rad = 0.1
strength = 1.5
slew_rad = -0.05
[station.controls.next.top]
curvature = -0.5

[[station]]
name = "b"
x_m = 0.02
points_along = 2
continuity = 1
[station.section]
type = "rounded_rectangle"
width_m = 0.1
height_m = 0.06
corner_radius_m = { bottom_right = 0.01, bottom_left = 0.02, top_left = 0.01, top_right = 0.005 }
skew = 0.1
vskew = -0.05
keystone = 0.4
key_corner = false
[station.controls.previous.all_sides]
angle_rad = -0.2
strength = 2.0
curvature = 0.3
[station.controls.next.all_sides]
angle_rad = -0.2
strength = 2.0
curvature = -0.3

[[station]]
name = "c"
x_m = 0.05
points_along = 1000
[station.section]
type = "spiral_rounded_rectangle"
width_m = 0.08
height_m = 0.05
corner_radius_m = 0.006
transition_length_m = { bottom_right = 0.004, bottom_left = 0.005, top_left = 0.004, top_right = 0.004 }

[[station]]
name = "d"
x_m = 0.07
points_along = 7
[station.section]
type = "bezier_spline"
width_m = 0.04
height_m = 0.03
points = [[0.5, 0.0], [0.5, -0.2], [0.2, -0.5], [0.0, -0.5], [-0.2, -0.5], [-0.5, -0.2],
          [-0.5, 0.0], [-0.5, 0.3], [0.0, 0.5], [0.0, 0.5], [0.5, 0.3], [0.5, 0.1]]
t = [0.0, 1.0, 2.0, 3.0]
smooth = [true, false, true, true]

[[station]]
name = "e"
x_m = 0.1
points_along = 3
section = { type = "point" }
"""


@pytest.mark.parametrize("text", [VALID, RICH], ids=["valid", "rich"])
def test_oml_definition_file_round_trips(text):
    d = _parse(text)
    assert _parse(od.dumps(d)) == d


def test_oml_definition_written_compactly():
    written = od.dumps(_parse(VALID))
    # Equal directions collapse to `both`, equal sides to `all_sides`, and defaults are omitted.
    assert "[station.controls.both.all_sides]" in written
    assert "continuity = 0" not in written
    assert "keystone" not in written
    assert "corner_rule" not in written
    assert "corner_radius_m = 0.01\n" in written


def test_oml_definition_write_never_overwrites(tmp_path: Path):
    path = tmp_path / "shape.toml"
    od.write(_parse(VALID), path)
    assert od.read(path) == _parse(VALID)
    with pytest.raises(FileExistsError):
        od.write(_parse(VALID), path)


# ----------------------------------------------------------------------- the corner spread


@pytest.mark.parametrize(
    "text",
    [
        'corner_radius_m = 0.01\ncorner_rule = "cubic"',
        'corner_radius_m = 0.01\ncorner_rule = "quintic"',
        'corner_radius_m = 0.01\ncorner_rule = { top_left = "linear" }',
    ],
    ids=["cubic", "quintic", "per-corner"],
)
def test_oml_corner_rule_field_refused(text):
    """A file that still writes the retired per-corner rule is refused, even when it names the
    quintic, since the field no longer exists (IP-OML-19)."""
    with pytest.raises(od.DefinitionError) as e:
        _parse(VALID.replace("corner_radius_m = 0.01", text))
    assert e.value.station == "bulkhead"
    assert e.value.field == "section.corner_rule"


def test_oml_corner_spread_spans_zero_to_one():
    assert od.corner_spread(0.0) == 0.0
    assert od.corner_spread(1.0) == pytest.approx(1.0)
    assert od.corner_spread(0.5) == 0.5


def test_oml_corner_spread_flat_to_second_order_at_ends():
    h = 1e-4
    g = od.corner_spread
    # g(h) ~ 10 h^3 at both ends, so its first and second derivatives vanish there.
    assert g(h) == pytest.approx(10 * h**3, rel=1e-3)
    assert 1 - g(1 - h) == pytest.approx(10 * h**3, rel=1e-3)
    slope_mid = (g(0.5 + h) - g(0.5 - h)) / (2 * h)
    assert slope_mid == pytest.approx(1.875, rel=1e-6)


def test_oml_corner_spread_outside_unit_interval_refused():
    with pytest.raises(ValueError):
        od.corner_spread(1.5)


def test_oml_definition_angles_in_radians_not_degrees():
    # The nose tip leaves radially: pi/2 rad, which in degrees (90) would be refused.
    tip = _parse(VALID).stations[0]
    assert tip.controls[od.Direction.NEXT][od.Side.RIGHT].angle_rad == pytest.approx(math.pi / 2)


# ---------------------------------------------------------------------------------- closures

CLOSED = VALID.replace(
    'section = { type = "circle", diameter_m = 0.085 }',
    'section = { type = "circle", diameter_m = 0.085 }\n'
    'closure = { type = "sharp", length = 0.5, strength = 0.25 }',
)


def test_oml_closure_reads_with_openvsp_defaults():
    """An end's closure takes OpenVSP's defaults for what it leaves out (oml.md section 2.3)."""
    d = _parse(CLOSED)
    assert d.stations[-1].closure == od.Closure(od.ClosureType.SHARP, 0.5, 0.0, 0.25, False)
    assert d.stations[1].closure == od.OPEN


def test_oml_closure_round_trips():
    d = _parse(CLOSED)
    assert _parse(od.dumps(d)) == d
    assert "[station.closure]" in od.dumps(d)
    assert "[station.closure]" not in od.dumps(_parse(VALID))


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ("length = 0.5", "length = 21.0", "closure.length"),
        ("strength = 0.25", "strength = 1.5", "closure.strength"),
        ('type = "sharp"', 'type = "round_ext"', "closure.type"),
        ('type = "sharp"', 'type = "round"', "closure.strength"),
        ('type = "sharp"', 'type = "flat"', "closure.length"),
        ("strength = 0.25", "sweep = 1", "closure.sweep"),
    ],
)
def test_oml_closure_invalid_value_named(old, new, field):
    error = _refused(CLOSED.replace(old, new))
    assert error.station == "aft" and error.field == field


def test_oml_closure_on_wrong_station_refused():
    """A closure belongs to a first or last station that is not a point."""
    between = VALID.replace(
        "corner_radius_m = 0.01\n", 'corner_radius_m = 0.01\n[station.closure]\ntype = "flat"\n'
    )
    assert _refused(between).station == "bulkhead"
    on_point = VALID.replace(
        'section = { type = "point" }', 'section = { type = "point" }\nclosure = { type = "flat" }'
    )
    assert _refused(on_point).station == "tip"


def test_oml_flat_point_end_refused():
    """A point in its neighbor's plane at +-90 degrees with no curvature is a flat end written the
    old way, and is refused, naming the point and saying to write a flat closure (section 2.3)."""
    flat = (
        VALID.replace("x_m = 0.05\ncontinuity = 2", "x_m = 0.0\ncontinuity = 2")
        .replace(
            "[station.controls.both.all_sides]\nangle_rad = 0.0",
            "[station.controls.previous.all_sides]\nangle_rad = 1.5707963267948966\nstrength = 1.0\n"
            "curvature = 0.0\n[station.controls.next.all_sides]\nangle_rad = 0.0",
        )
        .replace("continuity = 2", "continuity = 0")
    )
    error = _refused(flat)
    assert error.station == "tip" and "flat" in str(error)


def test_oml_closure_holds_only_what_its_type_uses():
    """OpenVSP fixes a round cap's strength at 1 and an edge cap's at 0, and the definition holds
    those values, so that a closure equals itself after a trip through a `.vsp3`."""
    assert od.closure(od.ClosureType.ROUND, strength=0.3).strength == 1.0
    assert od.closure(od.ClosureType.EDGE, strength=0.3).strength == 0.0
    assert od.closure(od.ClosureType.FLAT, length=3.0) == od.Closure(od.ClosureType.FLAT)


# ----------------------------------------------------------------- the analysis tessellation


def test_oml_definition_tessellation_reads():
    """The points around and along are read as written; the first station ends no span (IP-OML-30)."""
    d = _parse(VALID)
    assert d.points_round == 73
    assert [s.points_along for s in d.stations] == [None, 20, 12]


def test_oml_definition_tessellation_required():
    error = _refused(VALID.replace("[tessellation]\npoints_round = 73\n", ""))
    assert error.field == "tessellation"


@pytest.mark.parametrize("value", ["72", "1", "1009", "73.0", "true"])
def test_oml_definition_points_round_not_openvsp_value_refused(value):
    """OpenVSP takes only 8k + 1 from 9 to 1001 and rounds any other value up, so the reader
    refuses it rather than let the round trip change it."""
    error = _refused(VALID.replace("points_round = 73", f"points_round = {value}"))
    assert error.field == "tessellation.points_round" and error.station is None


def test_oml_definition_points_along_on_first_station_refused():
    error = _refused(
        VALID.replace('name = "tip"\nx_m = 0.0\n', 'name = "tip"\nx_m = 0.0\npoints_along = 5\n')
    )
    assert (error.station, error.field) == ("tip", "points_along")


def test_oml_definition_points_along_required():
    error = _refused(VALID.replace("points_along = 12\n", ""))
    assert (error.station, error.field) == ("aft", "points_along")


@pytest.mark.parametrize("value", ["1", "1001", "2.5"])
def test_oml_definition_points_along_out_of_range_refused(value):
    error = _refused(VALID.replace("points_along = 12", f"points_along = {value}"))
    assert (error.station, error.field) == ("aft", "points_along")
