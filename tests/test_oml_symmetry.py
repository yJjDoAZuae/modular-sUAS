"""Tests for oml.symmetry and the definition's symmetry cell (oml.md section 2.3; IP-OML-56).

Under mirror planes a station's file holds only its cell's values, the reader derives the rest by
reflection, and a value outside the cell is refused, naming the plane. Every section read that way
is checked against the planes by its own geometry, built by oml.sections, rather than by the rule
that filled it in.
"""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from oml import definition as od
from oml import sections as sec
from oml import symmetry

R = math.sqrt(0.5)
PLANES = {
    "y0": ((0.0, 1.0, 0.0),),
    "z0": ((0.0, 0.0, 1.0),),
    "both": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    "diagonal": ((0.0, R, -R),),
    "other diagonal": ((0.0, R, R),),
    "diagonals": ((0.0, R, -R), (0.0, R, R)),
    "nose": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, R, -R)),
    "inclined": ((0.0, 0.5, math.sqrt(0.75)),),
}
#: The cell's range of t under each set of planes: t = 4 is +y and t = 3 is +z.
STRETCH = {
    "y0": (3.0, 5.0),
    "z0": (2.0, 4.0),
    "both": (3.0, 4.0),
    "diagonal": (3.5, 5.5),
    "other diagonal": (2.5, 4.5),
    "diagonals": (3.5, 4.5),
    "nose": (3.5, 4.0),
}
#: How far a section's reflection may lie from it, in meters: rounding.
MIRROR_M = 1e-12


def _text(planes: str, section: str, controls: str = "", place: str = "") -> str:
    tables = "".join(
        f'\n[[segment.mirror_plane]]\nname = "p{i}"\nnormal = {list(n)}\n'
        for i, n in enumerate(PLANES[planes] if planes else ())
    )
    return (
        'format = 1\nname = "b"\nlimits = { min_corner_radius_m = 0.001, max_setback_m = 0.05 }\n'
        '\n[[segment]]\nname = "b"\n\n[segment.tessellation]\npoints_round = 9\n' + tables + "\n"
        '[[segment.station]]\nname = "a"\nx_m = 0.0\n' + place + "\n"
        "[segment.station.section]\n" + section + "\n" + controls + "\n"
        '[[segment.station]]\nname = "tip"\nx_m = 0.1\npoints_along = 2\n'
        'section = { type = "point" }\n'
    )


def _read(text: str) -> od.Definition:
    return od.parse(text, "b.toml")


def _station(text: str) -> od.Station:
    return od.only_segment(_read(text)).stations[0]


def _refused(text: str) -> od.DefinitionError:
    with pytest.raises(od.DefinitionError) as caught:
        _read(text)
    assert caught.value.source == "b.toml"
    return caught.value


def _mirror_gap_m(st: od.Station, normal) -> float:
    """The largest distance from a point of the section, reflected in the plane, to the section,
    both as fine chains of points joined straight."""
    f = np.linspace(0.0, 1.0, 400)
    pts = np.array([s.point(float(v)) for s in sec.build(st).segments for v in f])
    n = np.array(normal[1:])
    image = pts - 2 * np.outer(pts @ n, n)
    a, b = pts, np.roll(pts, -1, axis=0)
    d = b - a
    size = np.maximum((d * d).sum(axis=1), 1e-300)
    worst = 0.0
    for p in image[::7]:
        s = np.clip(((p - a) * d).sum(axis=1) / size, 0.0, 1.0)
        worst = max(worst, float(np.hypot(*(a + s[:, None] * d - p).T).min()))
    return worst


# ------------------------------------------------------------------------------- the cell


@pytest.mark.parametrize("planes", list(STRETCH))
def test_oml_symmetry_cell_covers_the_section_once(planes):
    """Repeated across its planes the cell covers the section once: 2^k parts for k planes."""
    cell = od.cell_of(tuple(od.MirrorPlane(str(i), n) for i, n in enumerate(PLANES[planes])))
    assert (cell.t_start, cell.t_end) == STRETCH[planes]
    assert (cell.t_end - cell.t_start) * 2 ** len(PLANES[planes]) == 4.0
    assert len(cell.motions) == 2 ** len(PLANES[planes])


@pytest.mark.parametrize(
    "normals",
    [
        ((0.0, 1.0, 0.0), (0.0, R, -R)),  # implies z = 0 and y = -z, which are not given
        ((0.0, 1.0, 0.0), (0.0, 1.0, 0.0)),  # one plane twice
        tuple((0.0, math.cos(a), math.sin(a)) for a in (0.0, math.pi / 3, 2 * math.pi / 3)),
    ],
    ids=["implied planes missing", "twice", "sixfold"],
)
def test_oml_symmetry_planes_that_do_not_tile_refused(normals):
    """The cell is mirrored across each plane in turn, which covers the section once only for 2^k
    equal parts."""
    text = _text("y0", 'type = "circle"\ndiameter_m = 0.1').replace(
        '[[segment.mirror_plane]]\nname = "p0"\nnormal = [0.0, 1.0, 0.0]\n',
        "".join(
            f'[[segment.mirror_plane]]\nname = "p{i}"\nnormal = {list(n)}\n'
            for i, n in enumerate(normals)
        ),
    )
    error = _refused(text)
    assert error.field == "mirror_plane" and "cover it once" in str(error)


# ------------------------------------------------------------------------ rectangles and sides

RECT = 'type = "rounded_rectangle"\nwidth_m = 0.1\n'
HEIGHT = "height_m = 0.06\n"
SQUARE = {"diagonal", "other diagonal", "diagonals", "nose"}


@pytest.mark.parametrize(
    ("planes", "radii"),
    [
        ("y0", "{ bottom_right = 0.01, top_right = 0.02 }"),
        ("z0", "{ top_left = 0.01, top_right = 0.02 }"),
        ("both", "{ top_right = 0.02 }"),
        ("diagonal", "{ bottom_right = 0.005, bottom_left = 0.01, top_right = 0.02 }"),
        ("other diagonal", "{ bottom_right = 0.005, top_left = 0.01, top_right = 0.02 }"),
        ("diagonals", "{ bottom_right = 0.005, top_right = 0.02 }"),
        ("nose", "{ top_right = 0.02 }"),
    ],
)
@pytest.mark.parametrize("spiral", [False, True], ids=["arc", "spiral"])
def test_oml_symmetry_corners_reflect(planes, radii, spiral):
    section = RECT + ("" if planes in SQUARE else HEIGHT) + f"corner_radius_m = {radii}\n"
    if spiral:
        section = section.replace("rounded", "spiral_rounded") + "transition_length_m = 0.004\n"
    text = _text(planes, section)
    st = _station(text)
    for n in PLANES[planes]:
        assert _mirror_gap_m(st, n) < MIRROR_M
    assert len(set(st.section.corner_radius_m.values())) == radii.count("=")
    assert _read(od.dumps(_read(text))) == _read(text)


@pytest.mark.parametrize("planes", ["diagonal", "other diagonal", "diagonals"])
def test_oml_symmetry_diagonal_plane_makes_vskew_the_skew(planes):
    """A square skewed alike both ways is a rhombus, symmetric about both its diagonals."""
    text = _text(planes, RECT + "corner_radius_m = 0.01\nskew = 0.1\n")
    st = _station(text)
    assert st.section.vskew == 0.1
    for n in PLANES[planes]:
        assert _mirror_gap_m(st, n) < MIRROR_M
    assert "vskew" not in od.dumps(_read(text))
    assert _read(od.dumps(_read(text))) == _read(text)
    error = _refused(text.replace("skew = 0.1\n", "skew = 0.1\nvskew = 0.1\n"))
    assert error.field == "section.vskew"


@pytest.mark.parametrize(
    ("planes", "section", "controls", "place", "field", "plane"),
    [
        ("both", RECT + HEIGHT + "corner_radius_m = { top_right = 0.01, top_left = 0.01 }", "", "",
         "section.corner_radius_m.top_left", "p0"),
        ("nose", RECT + "height_m = 0.1\ncorner_radius_m = 0.01", "", "", "section.height_m", "p2"),
        ("nose", 'type = "ellipse"\nwidth_m = 0.1\nheight_m = 0.1', "", "",
         "section.height_m", "p2"),
        ("inclined", 'type = "ellipse"\nwidth_m = 0.1\nheight_m = 0.1', "", "",
         "section.height_m", "p0"),
        ("nose", RECT + "corner_radius_m = 0.01",
         "[segment.station.controls.next.top]\nangle_rad = 0.0\n", "",
         "controls.next.top", "p2"),
        ("y0", RECT + HEIGHT + "corner_radius_m = 0.01",
         "[segment.station.controls.next.left]\nangle_rad = 0.0\n", "",
         "controls.next.left", "p0"),
        ("y0", RECT + HEIGHT + "corner_radius_m = 0.01\nskew = 0.1", "", "", "section.skew", "p0"),
        ("z0", RECT + HEIGHT + "corner_radius_m = 0.01\nkeystone = 0.4", "", "",
         "section.keystone", "p0"),
        ("inclined", RECT + HEIGHT + "corner_radius_m = 0.01", "", "", "section.type", "p0"),
        ("y0", 'type = "circle"\ndiameter_m = 0.1', "", "y_m = 0.01\n", "y_m", "p0"),
        ("both", 'type = "circle"\ndiameter_m = 0.1', "", "z_m = 0.01\n", "z_m", "p1"),
        ("diagonal", 'type = "circle"\ndiameter_m = 0.1', "", "y_m = 0.01\nz_m = 0.01\n",
         "z_m", "p0"),
        ("y0", 'type = "circle"\ndiameter_m = 0.1',
         "[segment.station.controls.next.top]\nangle_rad = 0.0\nslew_rad = 0.1\n", "",
         "controls.next.top.slew_rad", "p0"),
        ("inclined", 'type = "circle"\ndiameter_m = 0.1',
         "[segment.station.controls.next.all_sides]\nangle_rad = 0.0\nslew_rad = 0.1\n", "",
         "controls.next.all_sides.slew_rad", "p0"),
    ],
)  # fmt: skip
def test_oml_symmetry_value_outside_the_cell_refused(
    planes, section, controls, place, field, plane
):
    """A value a plane gives, or forbids, is refused naming the station, the field and the plane."""
    error = _refused(_text(planes, section, controls, place))
    assert (error.station, error.field) == ("a", field)
    assert repr(plane) in str(error)


def test_oml_symmetry_missing_held_corner_refused():
    error = _refused(
        _text("y0", RECT + HEIGHT + "corner_radius_m = { top_right = 0.01 }"),
    )
    assert error.field == "section.corner_radius_m" and "bottom_right" in str(error)


def test_oml_symmetry_body_without_planes_reads_whole():
    """Every value is the station's own, and none is derived."""
    st = _station(
        _text(
            "",
            RECT + HEIGHT + "corner_radius_m = { bottom_right = 0.005, bottom_left = 0.01, "
            "top_left = 0.015, top_right = 0.02 }\nskew = 0.1\nkeystone = 0.4\n",
            "[segment.station.controls.next.left]\nangle_rad = 0.2\nslew_rad = 0.1\n",
            "y_m = 0.01\nz_m = 0.02\n",
        )
    )
    assert sorted(st.section.corner_radius_m.values()) == [0.005, 0.01, 0.015, 0.02]
    assert (st.y_m, st.z_m) == (0.01, 0.02)
    sides = st.controls[od.Direction.NEXT]
    assert sides[od.Side.LEFT] == od.SideControls(0.2, 1.0, 0.1, None)
    assert sides[od.Side.RIGHT] == od.UNSET


@pytest.mark.parametrize(
    ("planes", "held", "derived", "sign"),
    [
        ("y0", "right", "left", 1),
        ("z0", "top", "bottom", 1),
        ("diagonal", "right", "top", -1),
        ("diagonal", "bottom", "left", -1),
        ("other diagonal", "right", "bottom", 1),
        ("other diagonal", "top", "left", 1),
    ],
)
def test_oml_symmetry_slew_reflects(planes, held, derived, sign):
    """A reflection reverses the turn of the tangent about the outward normal, and the slew is
    entered negated on the bottom and left (oml.md section 3.3): equal on two sides entered
    oppositely, and opposite on two entered alike."""
    table = f"[segment.station.controls.next.{held}]\nangle_rad = 0.3\nslew_rad = 0.1\n"
    sides = _station(_text(planes, 'type = "circle"\ndiameter_m = 0.1', table)).controls[
        od.Direction.NEXT
    ]
    assert sides[od.Side(derived)] == replace(sides[od.Side(held)], slew_rad=sign * 0.1)
    # The turned tangent itself, from the rule of section 3.3, is its mirror's reflection.
    (n,) = (np.array(p[1:]) for p in PLANES[planes])

    def across(side: od.Side) -> np.ndarray:
        k = list(od.Side).index(side)
        normal = np.array(symmetry.SIDES[k])
        along = np.array([-normal[1], normal[0]])
        slew = symmetry.SLEW_SIGN[k] * sides[side].slew_rad
        return math.sin(0.3) * normal + math.sin(slew) * along

    a = across(od.Side(held))
    assert np.allclose(a - 2 * (a @ n) * n, across(od.Side(derived)), atol=1e-12)


def test_oml_symmetry_inclined_plane_leaves_one_side_and_one_center():
    """A plane that turns a side into neither a side nor itself needs every side alike."""
    st = _station(
        _text(
            "inclined",
            'type = "ellipse"\nwidth_m = 0.1',
            "[segment.station.controls.next.right]\nangle_rad = 0.2\n",
            "y_m = 0.01\n",
        )
    )
    assert st.section == od.Ellipse(0.1, 0.1)
    assert set(st.controls[od.Direction.NEXT].values()) == {od.SideControls(0.2, 1.0, 0.0, None)}
    (n,) = PLANES["inclined"]
    assert st.z_m != 0.0 and abs(n[1] * st.y_m + n[2] * st.z_m) < 1e-15


# ------------------------------------------------------------------------- free-form sections

FREE = "width_m = 0.1\nheight_m = 0.08\npoints = {points}\nt = {t}\n{more}"
STRETCHES = {
    "polygon y0": ("polygon", "y0", "[[0.2, 0.5], [0.5, 0.0], [0.3, -0.4]]", "[3.4, 4.0, 4.8]"),
    "polygon on both": ("polygon", "both", "[[0.0, 0.5], [0.3, 0.5], [0.5, 0.2], [0.5, 0.0]]",
                        "[3.0, 3.3, 3.7, 4.0]"),
    "hermite z0": ("hermite_spline", "z0", "[[-0.5, 0.0], [-0.1, 0.5], [0.4, 0.3], [0.5, 0.0]]",
                   "[2.0, 2.9, 3.6, 4.0]"),
    "hermite y0": ("hermite_spline", "y0", "[[0.2, 0.5], [0.5, 0.0], [0.0, -0.5]]",
                   "[3.3, 4.0, 5.0]"),
    "bezier both": ("bezier_spline", "both", "[[0.0, 0.5], [0.3, 0.5], [0.5, 0.3], [0.5, 0.0]]",
                    "[3.0, 4.0]"),
    "bezier nose": ("bezier_spline", "nose",
                    "[[0.35, 0.35], [0.4, 0.3], [0.5, 0.2], [0.5, 0.0]]", "[3.5, 4.0]"),
    "bezier y0": ("bezier_spline", "y0",
                  "[[0.0, 0.5], [0.3, 0.5], [0.5, 0.3], [0.5, 0.0], [0.5, -0.1], [0.2, -0.4], "
                  "[0.0, -0.4]]", "[3.0, 4.0, 5.0]"),
}  # fmt: skip


def _free(case: str) -> str:
    kind, planes, points, t = STRETCHES[case]
    section = f'type = "{kind}"\n' + FREE.format(points=points, t=t, more="")
    if planes in SQUARE:
        section = section.replace("height_m = 0.08\n", "")
    return _text(planes, section)


@pytest.mark.parametrize("case", list(STRETCHES))
def test_oml_symmetry_free_form_reflects(case):
    """The whole ring is symmetric about its planes, starts at t = 0, and is written back as the
    stretch it was read from."""
    text = _free(case)
    st = _station(text)
    planes = PLANES[STRETCHES[case][1]]
    for n in planes:
        # A chain of chords cuts a curve's corner by their sag, far below a point out of place.
        assert _mirror_gap_m(st, n) < (MIRROR_M if "polygon" in case else 1e-7)
    assert st.section.t[0] == 0.0 and list(st.section.t) == sorted(st.section.t)
    assert _read(od.dumps(_read(text))) == _read(text)
    line = next(x for x in text.splitlines() if x.startswith("t = "))
    assert line in od.dumps(_read(text))


@pytest.mark.parametrize(
    ("case", "old", "new", "field", "said"),
    [
        ("polygon y0", "[3.4, 4.0, 4.8]", "[0.4, 4.0, 4.8]", "section.t", "outside the symmetry"),
        ("polygon on both", "[3.0, 3.3, 3.7, 4.0]", "[3.0, 3.3, 3.7, 3.9]", "section.t", "4.0"),
        ("polygon on both", "[0.0, 0.5]", "[0.1, 0.5]", "section.points", "off it"),
        ("polygon on both", "[0.3, 0.5]", "[0.3, 0.4]", "section.points", "square"),
        ("bezier both", "[0.3, 0.5]", "[0.3, 0.45]", "section.points", "square"),
        ("bezier both", "[3.0, 4.0]", "[3.1, 4.0]", "section.t", "short of mirror plane 'p0'"),
        ("bezier both", "[[0.0, 0.5], ", "[[0.0, 0.5], [0.1, 0.5], ", "section.points", "one more"),
    ],
)
def test_oml_symmetry_free_form_breaking_a_rule_refused(case, old, new, field, said):
    text = _free(case)
    assert old in text
    error = _refused(text.replace(old, new, 1))
    assert (error.station, error.field) == ("a", field)
    assert said in str(error)


def test_oml_symmetry_bezier_cut_at_a_plane_keeps_its_curve():
    """An imported Bezier section whose segment crosses a plane is cut there: the same curve at
    the same t, now with an end on the plane, which a definition can hold."""
    k = 0.1
    ring = od.BezierSpline(
        0.1,
        0.08,
        # Segment ends at t = 0, 1.5 and 2.5, so one segment crosses the plane y = 0 at t = 1 ...
        ((0.5, 0.0), (0.5, -k), (0.4, -0.5), (0.2, -0.5), (0.1, -0.5), (-0.1, -0.5),
         (-0.2, -0.5), (-0.4, -0.5), (-0.5, -k), (-0.5, 0.0), (-0.5, 0.3), (-0.3, 0.5),
         (0.0, 0.5), (0.3, 0.5), (0.5, 0.3)),
        (0.0, 0.7, 1.3, 2.0, 3.0),
        (True,) * 5,
    )  # fmt: skip
    whole = od.only_segment(_read(_text("", 'type = "circle"\ndiameter_m = 0.1')))
    st = replace(whole.stations[0], section=ring)
    body = replace(
        whole,
        stations=(st, whole.stations[1]),
        mirror_planes=(od.MirrorPlane("y0", (0.0, 1.0, 0.0)),),
    )
    with pytest.raises(ValueError, match="does not mirror"):
        od.dumps(od.Definition("b", (body,), None))
    cut = od.mirrored(body)
    assert 1.0 in cut.stations[0].section.t
    old, new = (sec.build(s).segments for s in (st, cut.stations[0]))
    f = np.linspace(0.0, 1.0, 21)
    for v in f:
        assert np.allclose(old[1].point(v / 2), new[1].point(v), atol=1e-15)
        assert np.allclose(old[1].point(0.5 + v / 2), new[2].point(v), atol=1e-15)
    definition = od.Definition("b", (cut,), cut.limits)
    assert _read(od.dumps(definition)) == definition


# --------------------------------------------------------------------------- today's bodies


@pytest.mark.parametrize(
    ("old", "new", "field", "plane"),
    [
        ("width_m = 0.1\n", "width_m = 0.1\nheight_m = 0.1\n", "section.height_m", "diagonal"),
        (
            "corner_radius_m = 0.01",
            "corner_radius_m = { top_right = 0.01, bottom_right = 0.01 }",
            "section.corner_radius_m.bottom_right",
            "z0",
        ),
        (
            "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\n",
            "[segment.station.controls.both.top]\nangle_rad = 0.0\n",
            "controls.both.top",
            "diagonal",
        ),
    ],
)
def test_oml_definition_nose_outside_its_cell_refused(old, new, field, plane):
    """Today's nose, whose three planes leave a square its width and one corner radius, and the
    right side's controls."""
    text = (oml_export.OML_DIR / "nose.toml").read_text(encoding="utf-8")
    assert old in text
    error = _refused(text.replace(old, new, 1))
    assert (error.station, error.field) == ("station_3", field)
    assert repr(plane) in str(error)
