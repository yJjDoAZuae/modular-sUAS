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

[[segment]]
name = "nose"

[segment.tessellation]
points_round = 73

[[segment.mirror_plane]]
name = "y0"
normal = [0.0, 1.0, 0.0]

[[segment.station]]
name = "tip"
x_m = 0.0
section = { type = "point" }
[segment.station.controls.next.all_sides]
angle_rad = 1.5707963267948966
strength = 0.75
curvature = 0.0

[[segment.station]]
name = "bulkhead"
x_m = 0.05
continuity = 2
points_along = 20
[segment.station.section]
type = "rounded_rectangle"
width_m = 0.1
height_m = 0.1
corner_radius_m = 0.01
[segment.station.controls.both.all_sides]
angle_rad = 0.0
strength = 1.0
curvature = 0.0

[[segment.station]]
name = "aft"
x_m = 0.08
points_along = 12
section = { type = "circle", diameter_m = 0.085 }
[segment.station.controls.previous.all_sides]
angle_rad = 0.0
curvature = 0.0
"""


def _parse(text: str) -> od.Definition:
    return od.parse(text, "shape.toml")


def _seg(text: str) -> od.Segment:
    return od.only_segment(_parse(text))


def _refused(text: str) -> od.DefinitionError:
    with pytest.raises(od.DefinitionError) as caught:
        _parse(text)
    return caught.value


# ---------------------------------------------------------------------------------- reading


def test_oml_definition_valid_file_reads():
    d = _parse(VALID)
    assert d.name == "nose"
    assert [s.name for s in od.only_segment(d).stations] == ["tip", "bulkhead", "aft"]
    assert od.only_segment(d).stations[1].section == od.RoundedRectangle(
        width_m=0.1,
        height_m=0.1,
        corner_radius_m=dict.fromkeys(od.Corner, 0.01),
        skew=0.0,
        vskew=0.0,
        keystone=0.5,
        key_corner=True,
    )
    assert od.only_segment(d).mirror_planes == (od.MirrorPlane("y0", (0.0, 1.0, 0.0)),)


def test_oml_definition_controls_both_and_all_sides_expand():
    bulkhead = _seg(VALID).stations[1]
    expected = od.SideControls(angle_rad=0.0, strength=1.0, slew_rad=0.0, curvature=0.0)
    for direction in od.Direction:
        for side in od.Side:
            assert bulkhead.controls[direction][side] == expected


def test_oml_definition_strength_and_slew_default_where_angle_set():
    aft = _seg(VALID).stations[2]
    assert aft.controls[od.Direction.PREVIOUS][od.Side.TOP] == od.SideControls(
        angle_rad=0.0, strength=1.0, slew_rad=0.0, curvature=0.0
    )


def test_oml_definition_absent_controls_are_unset():
    tip = _seg(VALID).stations[0]
    assert tip.controls[od.Direction.PREVIOUS][od.Side.RIGHT] == od.UNSET


def test_oml_definition_side_table_overrides_all_sides_key_by_key():
    text = VALID.replace(
        "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n",
        "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
        "[segment.station.controls.both.top]\nstrength = 2.0\n",
    )
    bulkhead = _seg(text).stations[1]
    assert bulkhead.controls[od.Direction.NEXT][od.Side.TOP].strength == 2.0
    assert bulkhead.controls[od.Direction.NEXT][od.Side.TOP].angle_rad == 0.0
    assert bulkhead.controls[od.Direction.NEXT][od.Side.RIGHT].strength == 1.0


def test_oml_definition_corner_values_per_corner():
    text = VALID.replace(
        "corner_radius_m = 0.01",
        "corner_radius_m = { bottom_right = 0.01, bottom_left = 0.02, top_left = 0.03, "
        "top_right = 0.04 }",
    )
    rr = _seg(text).stations[1].section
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
            "[segment.station.controls.previous.all_sides]\nangle_rad = 0.0\n",
            "[segment.station.controls.previous.all_sides]\nstrength = 2.0\n",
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
            "[segment.station.controls.both.all_sides]",
            "[segment.station.controls.next.all_sides]\nangle_rad = 0.0\n[segment.station.controls.both.all_sides]",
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
        1,
    )
    assert isinstance(_seg(with_limits).stations[1].section, od.SpiralRoundedRectangle)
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
    section = od.only_segment(d).stations[2].section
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

[[segment]]
name = "everything"

[segment.tessellation]
points_round = 1001

[[segment.mirror_plane]]
name = "y0"
normal = [0.0, 1.0, 0.0]

[[segment.mirror_plane]]
name = "z0"
normal = [0.0, 0.0, 1.0]

[[segment.station]]
name = "a"
x_m = -0.01
y_m = 0.001
z_m = -0.002
section = { type = "ellipse", width_m = 0.03, height_m = 0.02 }
[segment.station.controls.next.right]
angle_rad = 0.1
strength = 1.5
slew_rad = -0.05
[segment.station.controls.next.top]
curvature = -0.5

[[segment.station]]
name = "b"
x_m = 0.02
points_along = 2
continuity = 1
[segment.station.section]
type = "rounded_rectangle"
width_m = 0.1
height_m = 0.06
corner_radius_m = { bottom_right = 0.01, bottom_left = 0.02, top_left = 0.01, top_right = 0.005 }
skew = 0.1
vskew = -0.05
keystone = 0.4
key_corner = false
[segment.station.controls.previous.all_sides]
angle_rad = -0.2
strength = 2.0
curvature = 0.3
[segment.station.controls.next.all_sides]
angle_rad = -0.2
strength = 2.0
curvature = -0.3

[[segment.station]]
name = "c"
x_m = 0.05
points_along = 1000
[segment.station.section]
type = "spiral_rounded_rectangle"
width_m = 0.08
height_m = 0.05
corner_radius_m = 0.006
transition_length_m = { bottom_right = 0.004, bottom_left = 0.005, top_left = 0.004, top_right = 0.004 }

[[segment.station]]
name = "d"
x_m = 0.07
points_along = 7
[segment.station.section]
type = "bezier_spline"
width_m = 0.04
height_m = 0.03
points = [[0.5, 0.0], [0.5, -0.2], [0.2, -0.5], [0.0, -0.5], [-0.2, -0.5], [-0.5, -0.2],
          [-0.5, 0.0], [-0.5, 0.3], [0.0, 0.5], [0.0, 0.5], [0.5, 0.3], [0.5, 0.1]]
t = [0.0, 1.0, 2.0, 3.0]
smooth = [true, false, true, true]

[[segment.station]]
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
    assert "[segment.station.controls.both.all_sides]" in written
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
    tip = _seg(VALID).stations[0]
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
    assert od.only_segment(d).stations[-1].closure == od.Closure(
        od.ClosureType.SHARP, 0.5, 0.0, 0.25, False
    )
    assert od.only_segment(d).stations[1].closure == od.OPEN


def test_oml_closure_round_trips():
    d = _parse(CLOSED)
    assert _parse(od.dumps(d)) == d
    assert "[segment.station.closure]" in od.dumps(d)
    assert "[segment.station.closure]" not in od.dumps(_parse(VALID))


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
        "corner_radius_m = 0.01\n",
        'corner_radius_m = 0.01\n[segment.station.closure]\ntype = "flat"\n',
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
            "[segment.station.controls.both.all_sides]\nangle_rad = 0.0",
            "[segment.station.controls.previous.all_sides]\nangle_rad = 1.5707963267948966\nstrength = 1.0\n"
            "curvature = 0.0\n[segment.station.controls.next.all_sides]\nangle_rad = 0.0",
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
    assert od.only_segment(d).points_round == 73
    assert [s.points_along for s in od.only_segment(d).stations] == [None, 20, 12]


def test_oml_definition_tessellation_required():
    error = _refused(VALID.replace("[segment.tessellation]\npoints_round = 73\n", ""))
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


# ------------------------------------------------------------------------------------ segments

#: VALID with a second segment, a copy of the first under another name (IP-OML-41).
TWO = VALID + VALID[VALID.index("[[segment]]") :].replace('name = "nose"', 'name = "duct"', 1)


def test_oml_definition_two_segments_read_and_round_trip():
    """A definition is a list of segments, each with its own stations, mirror planes and
    tessellation, read in file order and written back to an equal definition (oml.md 2.1)."""
    d = _parse(TWO)
    assert [sg.name for sg in d.segments] == ["nose", "duct"]
    assert d.segments[0].stations == d.segments[1].stations
    assert d.segments[1].points_round == 73
    assert _parse(od.dumps(d)) == d


def test_oml_definition_station_outside_segment_refused():
    """A station belongs to a segment: one written at the top of the file is refused, naming
    the key, with no one-loft form read in its place."""
    text = VALID.replace("[[segment]]", '[[station]]\nname = "loose"\nx_m = 0.0\n\n[[segment]]', 1)
    error = _refused(text)
    assert error.field == "station" and error.segment is None


def test_oml_definition_no_segment_refused():
    head = VALID[: VALID.index("[[segment]]")]
    assert _refused(head).field == "segment"


def test_oml_definition_segment_name_repeated_refused():
    error = _refused(TWO.replace('name = "duct"', 'name = "nose"'))
    assert (error.segment, error.field) == ("nose", "name")


def _placed(text: str, segment: str, keys: str) -> str:
    """`text` with `keys` written into the segment named `segment`."""
    head = f'[[segment]]\nname = "{segment}"\n'
    assert text.count(head) == 1
    return text.replace(head, head + keys, 1)


#: TWO with the duct moved, turned and placed in the nose's frame (oml.md section 2.1).
PLACED = _placed(
    TWO,
    "duct",
    'location_m = [0.1, 0.02, -0.01]\nrotation_rad = [0.1, -0.2, 0.3]\nparent = "nose"\n',
)


def test_oml_definition_placement_read_and_round_trips():
    """A segment's location, rotations and parent are read, default to none, and are written back
    only when set (oml.md section 2.1)."""
    nose, duct = _parse(PLACED).segments
    assert (nose.location_m, nose.rotation_rad, nose.parent) == ((0.0,) * 3, (0.0,) * 3, None)
    assert duct.location_m == (0.1, 0.02, -0.01)
    assert duct.rotation_rad == (0.1, -0.2, 0.3)
    assert duct.parent == "nose"
    text = od.dumps(_parse(PLACED))
    assert _parse(text) == _parse(PLACED)
    assert text.count("location_m") == text.count("rotation_rad") == text.count("parent =") == 1


@pytest.mark.parametrize(
    ("keys", "field"),
    [
        ("location_m = [0.1, 0.0]\n", "location_m"),
        ('rotation_rad = [0.1, 0.0, "x"]\n', "rotation_rad"),
        ('parent = "duct"\n', "parent"),
        ('parent = "wing"\n', "parent"),
    ],
)
def test_oml_definition_bad_placement_refused(keys, field):
    """A location or rotation that is not three numbers, a segment its own parent, and a parent
    that is not a segment of the definition are refused, naming the segment and the key."""
    error = _refused(_placed(TWO, "duct", keys))
    assert (error.segment, error.field) == ("duct", field)


def test_oml_definition_parent_loop_refused():
    """A chain of parents that comes back to where it started has no placement to compose, and is
    refused, naming the chain."""
    text = _placed(_placed(TWO, "duct", 'parent = "nose"\n'), "nose", 'parent = "duct"\n')
    error = _refused(text)
    assert error.field == "parent"
    assert "loops: nose -> duct -> nose" in str(error)


def test_oml_definition_refusal_names_the_segment():
    error = _refused(
        TWO.replace("width_m = 0.1", "width_m = -0.1").replace("width_m = -0.1", "width_m = 0.1", 1)
    )
    assert (error.segment, error.station, error.field) == ("duct", "bulkhead", "section.width_m")
    assert "segment 'duct'" in str(error)


#: A pod, placed in the nose's frame (oml.md section 3.11).
POD = (
    VALID
    + """
[[segment]]
name = "pod"
location_m = [0.02, 0.0, 0.05]
parent = "nose"

[segment.tessellation]
points_round = 13
points_along = 25

[segment.pod]
length_m = 0.4
fineness_ratio = 5.0

[[segment.mirror_plane]]
name = "z0"
normal = [0.0, 0.0, 1.0]
"""
)


def test_oml_definition_pod_reads_and_round_trips():
    """A segment holding a pod table is a pod: no stations, its length and fineness ratio, and its
    points along the whole body; written back to an equal definition (oml.md section 3.11)."""
    d = _parse(POD)
    pod = d.segments[1]
    assert pod.kind == od.Pod(0.4, 5.0)
    assert pod.stations == ()
    assert (pod.points_round, pod.points_along) == (13, 25)
    assert pod.parent == "nose"
    assert d.segments[0].kind is None and d.segments[0].points_along is None
    assert _parse(od.dumps(d)) == d


@pytest.mark.parametrize(
    ("change", "field", "message"),
    [
        (
            (
                "[segment.pod]",
                '[[segment.station]]\nname = "s"\nx_m = 0.0\nsection = { type = "point" }\n[segment.pod]',
            ),
            "station",
            "with no stations",
        ),
        (("[segment.pod]\nlength_m = 0.4\nfineness_ratio = 5.0\n", ""), "station", "is required"),
        (('parent = "nose"\n', 'parent = "nose"\nround = true\n'), "round", "a pod has none"),
        (("points_round = 13", "points_round = 11"), "tessellation.points_round", "4k + 1"),
        (("points_round = 13", "points_round = 1"), "tessellation.points_round", "from 5 to 1001"),
        (("points_along = 25\n", ""), "tessellation.points_along", "is required"),
        (("fineness_ratio = 5.0", "fineness_ratio = 0.5"), "pod.fineness_ratio", "OpenVSP's range"),
        (("length_m = 0.4", "length_m = 0.0"), "pod.length_m", "must be > 0"),
        (("length_m = 0.4", "length_m = 0.4\nradius_m = 0.1"), "pod.radius_m", "is not a key here"),
    ],
    ids=[
        "stations and a pod",
        "neither",
        "round",
        "points round not 4k+1",
        "points round below range",
        "no points along",
        "fineness below OpenVSP's",
        "no length",
        "unknown key",
    ],
)
def test_oml_definition_pod_refused(change, field, message):
    """A pod is refused, naming the segment and the field, where it also holds stations, where a
    segment holds neither stations nor a kind, where it claims a round run, or where a value is one
    OpenVSP would not hold: its points around must be 4k + 1, as OpenVSP rounds any other count up
    for a pod (oml.md section 3.11)."""
    old, new = change
    pod_part = POD[len(VALID) :]
    assert pod_part.count(old) == 1
    error = _refused(VALID + pod_part.replace(old, new))
    assert (error.segment, error.field) == ("pod", field)
    assert message in str(error)


def test_oml_definition_loft_refuses_points_along_whole_body():
    """A loft holds its points along on each span's last station; a whole-body count is a kind's."""
    error = _refused(VALID.replace("points_round = 73", "points_round = 73\npoints_along = 10"))
    assert error.field == "tessellation.points_along"


def test_oml_definition_only_segment_refuses_several():
    """A consumer of one segment, as the rendered views are, refuses a definition of two rather
    than using part of it."""
    assert od.only_segment(_parse(VALID)).name == "nose"
    with pytest.raises(ValueError, match="holds 2 segments"):
        od.only_segment(_parse(TWO))


# -------------------------------------------------------------------------------------- copies

#: Where a segment's copies go: after its mirror planes, before its stations.
FIRST_STATION = '[[segment.station]]\nname = "tip"'


def _with_copies(table: str, text: str = VALID) -> str:
    assert text.count(FIRST_STATION) == 1
    return text.replace(FIRST_STATION, f"[segment.copies]\n{table}\n\n{FIRST_STATION}")


def test_oml_definition_xz_copy_round_trips():
    """A copy in the XZ plane, OpenVSP's `Sym_Planar_Flag` XZ, reads and writes back (oml.md 2.1)."""
    d = _parse(
        _with_copies(
            "planes = [[0.0, 1.0, 0.0]]",
            VALID.replace("normal = [0.0, 1.0, 0.0]", "normal = [0.0, 0.0, 1.0]"),
        )
    )
    assert d.segments[0].copies == od.Copies(planes=((0.0, 1.0, 0.0),))
    assert "[segment.copies]" in od.dumps(d)
    assert _parse(od.dumps(d)) == d


def test_oml_definition_axial_copy_round_trips():
    """Three bodies about the x axis, OpenVSP's `Sym_Axial_Flag` X with `Sym_Rot_N` 3."""
    d = _parse(_with_copies("axis = [1.0, 0.0, 0.0]\naxis_count = 3"))
    assert d.segments[0].copies == od.Copies(axis=(1.0, 0.0, 0.0), axis_count=3)
    assert _parse(od.dumps(d)) == d


def test_oml_definition_no_copies_by_default():
    assert _parse(VALID).segments[0].copies == od.NO_COPIES
    assert "copies" not in od.dumps(_parse(VALID))


def test_oml_definition_copy_plane_that_is_mirror_plane_refused():
    """The body meets its copy along a crease, so a copy's plane is never a mirror plane."""
    error = _refused(_with_copies("planes = [[0.0, 1.0, 0.0]]"))
    assert (error.segment, error.field) == ("nose", "copies.planes")
    assert "'y0'" in str(error)


@pytest.mark.parametrize(
    ("table", "field"),
    [
        ("planes = [[0.0, 0.6, 0.8]]", "copies.planes"),
        ("planes = [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]]", "copies.planes"),
        ("axis = [0.0, 0.0, -1.0]\naxis_count = 2", "copies.axis"),
        ("axis = [1.0, 0.0, 0.0]", "copies.axis_count"),
        ("axis_count = 4", "copies.axis"),
        ("axis = [1.0, 0.0, 0.0]\naxis_count = 1", "copies.axis_count"),
        ("axis = [1.0, 0.0, 0.0]\naxis_count = 1001", "copies.axis_count"),
        ("planes = []", "copies"),
        ("plane = [[1.0, 0.0, 0.0]]", "copies.plane"),
    ],
)
def test_oml_definition_copies_invalid_value_named(table, field):
    """Only OpenVSP's copies are held: planes and an axis along the coordinate axes, with
    2 to 1000 bodies about the axis."""
    assert _refused(_with_copies(table)).field == field


def test_oml_definition_copy_planes_held_in_axis_order():
    """The planes' order carries no meaning, so they are held x, y, z whatever the file's order,
    as the import produces them."""
    d = _parse(_with_copies("planes = [[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]"))
    assert d.segments[0].copies.planes == ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def test_oml_net_cowl_segment_refuses_fused_body():
    """The cowls are cut from one segment without copies until cowl.md OQ-DES-CW44 decides how
    they take the creases where segments or copies meet."""
    from oml import net

    assert net.cowl_segment(_parse(VALID)).name == "nose"
    for text in (TWO, _with_copies("planes = [[1.0, 0.0, 0.0]]")):
        with pytest.raises(ValueError, match="OQ-DES-CW44"):
            net.cowl_segment(_parse(text))


# ------------------------------------------------------------------------- round run of circles

ROUND = VALID.replace(
    '[[segment]]\nname = "nose"\n', '[[segment]]\nname = "nose"\nround = true\n'
).replace(
    'type = "rounded_rectangle"\nwidth_m = 0.1\nheight_m = 0.1\ncorner_radius_m = 0.01',
    'type = "circle"\ndiameter_m = 0.1',
)
AFT_CONTROLS = "[segment.station.controls.previous.all_sides]\nangle_rad = 0.0\ncurvature = 0.0\n"


def test_oml_definition_round_run_reads_and_round_trips():
    """A segment declared round, its stations a point and circles on its axis with each control the
    same on all sides, reads and writes back (oml.md section 3.9; IP-OML-45)."""
    d = _parse(ROUND)
    assert d.segments[0].round
    assert "round = true" in od.dumps(d)
    assert _parse(od.dumps(d)) == d


def test_oml_definition_not_round_by_default():
    assert not _parse(VALID).segments[0].round
    assert "\nround =" not in od.dumps(_parse(VALID))


@pytest.mark.parametrize(
    ("text", "station", "field"),
    [
        (
            VALID.replace(
                'name = "nose"\n\n[segment.tess', 'name = "nose"\nround = true\n\n[segment.tess'
            ),
            "bulkhead",
            "section.type",
        ),
        (ROUND.replace("x_m = 0.08\n", "x_m = 0.08\nz_m = 0.01\n"), "aft", "z_m"),
        (
            ROUND.replace(
                AFT_CONTROLS,
                AFT_CONTROLS + "[segment.station.controls.previous.top]\nangle_rad = 0.1\n",
            ),
            "aft",
            "controls.previous",
        ),
        (
            ROUND.replace(AFT_CONTROLS, AFT_CONTROLS.replace("curvature = 0.0\n", "")),
            "aft",
            "controls.previous",
        ),
    ],
    ids=["not a circle", "off the axis", "controls differ by side", "blank control"],
)
def test_oml_definition_round_run_refusal_named(text, station, field):
    """A round segment whose stations are not circles on its axis with the same, set controls on
    all sides is refused naming the station and field (oml.md section 3.9)."""
    assert text != ROUND
    error = _refused(text)
    assert (error.segment, error.station, error.field) == ("nose", station, field)


def test_oml_definition_round_run_takes_a_cap():
    """A round segment may end in an edge, sharp or round cap (oml.md section 3.9, OQ-DES-OML65)."""
    for cap in ("edge", "sharp", "round"):
        text = ROUND.replace(
            'section = { type = "circle", diameter_m = 0.085 }',
            f'section = {{ type = "circle", diameter_m = 0.085 }}\nclosure = {{ type = "{cap}" }}',
        )
        (segment,) = _parse(text).segments
        assert segment.round and segment.stations[-1].closure.type.value == cap


def test_oml_definition_round_not_boolean_refused():
    error = _refused(ROUND.replace("round = true", "round = 1"))
    assert (error.station, error.field) == (None, "round")
