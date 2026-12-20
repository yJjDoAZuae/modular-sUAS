"""Tests for the slew in the loft (oml.md section 3.3, "The slew"; IP-OML-60).

A slew turns a station's lengthwise derivatives about the section's outward normal. Each patch is
checked against the span's definition evaluated point by point, and the whole against OpenVSP's own
surface along the middle of each side, where the two lofts are the same curve.
"""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import definition as od
from oml import loft, net, vsp_io

TAIL = od.only_segment(od.read(oml_export.OML_DIR / "tail.toml"))


def _rectangle(width_m, height_m, radius_m) -> od.RoundedRectangle:
    return replace(
        TAIL.stations[0].section,
        width_m=width_m,
        height_m=height_m,
        corner_radius_m=dict.fromkeys(od.Corner, radius_m),
    )


SQUARE = _rectangle(0.1, 0.1, 0.01)
SMALL = _rectangle(0.06, 0.08, 0.01)
SHARP = _rectangle(0.1, 0.06, 0.0)
CIRCLE = od.Circle(0.085)
SPAN_M = 0.1
#: The largest outward move oml20_slew.csv measured for 10 degrees on 10 mm corners, in m.
CORNER_MOVED_M = 0.32e-3
#: oml84_copy_fusing.csv: the unevenly slewed duct 40 mm off y = 0 and its copy, in mm^3.
SLEWED_PAIR_MM3 = 1407106.9
Y0 = od.MirrorPlane("y0", (0.0, 1.0, 0.0))


def _set(angle_deg=0.0, slew_deg=0.0, curvature=0.0) -> od.SideControls:
    return od.SideControls(math.radians(angle_deg), 1.0, math.radians(slew_deg), curvature)


def _sides(right, bottom, left, top) -> dict:
    sides = dict(zip(od.Side, (right, bottom, left, top), strict=True))
    return {d: dict(sides) for d in od.Direction}


def _round_the_body(slew_deg, angle_deg=0.0, curvature=0.0) -> dict:
    """A slew turning toward increasing v on every side: entered negated on the bottom and left."""
    plus, minus = (_set(angle_deg, s * slew_deg, curvature) for s in (1.0, -1.0))
    return _sides(plus, minus, minus, plus)


def _station(name, x_m, section, controls, continuity=0) -> od.Station:
    return od.Station(name, x_m, 0.0, 0.0, continuity, section, controls, od.OPEN, 10)


def _body(*stations, planes=()) -> od.Segment:
    return replace(TAIL, stations=stations, mirror_planes=planes, location_m=(0.0, 0.0, 0.0))


UNEVEN = _sides(_set(10, 10, 0.3), _set(-5, 4, 0.3), _set(3, -8, 0.3), _set(0, 15, 0.3))
BLANK = _sides(*(od.UNSET,) * 4)
PLAIN = _sides(*(_set(),) * 4)
#: Every control set, so the sides' middles are OpenVSP's curves.
SET = {
    "two squares": (_station("a", 0.0, SQUARE, _round_the_body(10)), _round_the_body(10), SQUARE),
    "uneven": (_station("a", 0.0, SQUARE, UNEVEN), UNEVEN, SMALL),
    "uneven circle": (_station("a", 0.0, CIRCLE, UNEVEN), UNEVEN, SQUARE),
    "two circles": (
        _station("a", 0.0, CIRCLE, _round_the_body(10, 5, 0.2)),
        _round_the_body(-20),
        od.Circle(0.1),
    ),
    "pointed tip": (_station("a", 0.0, od.Point(), UNEVEN), UNEVEN, SQUARE),
    "pointed tip and circle": (
        _station("a", 0.0, od.Point(), _round_the_body(10, 30)),
        _round_the_body(10),
        CIRCLE,
    ),
}
SET_BODIES = {
    name: _body(a, _station("b", SPAN_M, section, controls))
    for name, (a, controls, section) in SET.items()
}
BODIES = SET_BODIES | {
    "square corners": _body(
        _station("a", 0.0, SHARP, _sides(_set(10, 10), _set(-5, 4), _set(3, -8), _set(0, 15))),
        _station("b", SPAN_M, SQUARE, UNEVEN),
    ),
    "a blank station between": _body(
        _station("a", 0.0, SQUARE, UNEVEN),
        _station("m", SPAN_M / 2, SMALL, BLANK, 2),
        _station("b", SPAN_M, SQUARE, UNEVEN),
    ),
    "two sides slewed, two blank": _body(
        _station("a", 0.0, SQUARE, PLAIN),
        _station(
            "m",
            SPAN_M / 2,
            SQUARE,
            _sides(_set(0, 10), od.UNSET, _set(0, 10), od.UNSET),
            2,
        ),
        _station("b", SPAN_M, SQUARE, PLAIN),
    ),
    "a blank tip": _body(
        _station("a", 0.0, od.Point(), BLANK),
        _station("b", SPAN_M, SQUARE, _sides(_set(0, 10), _set(), _set(0, 10), _set())),
    ),
}


@pytest.mark.parametrize("case", list(BODIES))
def test_oml_loft_slewed_patches_are_the_defining_formula(case):
    body = BODIES[case]
    spans = [loft.layout(body, i) for i in range(len(body.stations) - 1)]
    for p in loft.loft(body):
        lo, hi = p.v_range
        for s in np.linspace(0.0, 1.0, 5):
            for f in np.linspace(0.0, 1.0, 4):
                expected = loft.defining_point(spans[p.span], p.piece, s, lo + (hi - lo) * f)
                assert np.linalg.norm(loft.patch_point(p, s, f) - expected) < 1e-14


@pytest.fixture(scope="module")
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


@pytest.mark.parametrize("case", list(SET_BODIES))
def test_oml_loft_slew_is_openvsp_at_the_middle_of_each_side(vsp, case):
    """The sign on each of the four sides, and a point's slew, are OpenVSP's."""
    body = SET_BODIES[case]
    span = loft.layout(body, 0)
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    per_quarter = len(span.a.pieces) // 4
    for quarter in range(4):
        for s in np.linspace(0.0, 1.0, 9):
            mine = loft.defining_point(span, per_quarter * quarter, float(s), 0.0)
            p = vsp.CompPnt01(geom, 0, float(s), quarter / 4)
            assert np.linalg.norm(mine - (p.x(), p.y(), p.z())) < 1e-12


def _points(body: od.Segment, samples=17) -> np.ndarray:
    grid = np.linspace(0.0, 1.0, samples)
    return np.array(
        [loft.patch_point(p, s, f) for p in loft.loft(body) for s in grid for f in grid]
    )


def test_oml_loft_slew_keeps_panels_flat_and_moves_corners_out():
    half, radius = 0.05, 0.01
    pts = _points(SET_BODIES["two squares"], 33)
    y, z = np.abs(pts[:, 1]), np.abs(pts[:, 2])
    corner = (y > half - radius) & (z > half - radius)
    out = np.hypot(y[corner] - (half - radius), z[corner] - (half - radius)) - radius
    assert out.max() == pytest.approx(CORNER_MOVED_M, abs=0.02e-3)
    assert out.min() > -1e-12
    # A panel's middle part, whose lines no corner's slide reaches, stays in its plane.
    panel = z < half - radius - 0.005
    assert np.max(np.abs(y[panel & (y > half - radius)] - half)) < 1e-12


@pytest.mark.parametrize("planes", [(), (Y0,)], ids=["whole", "one cell"])
def test_oml_loft_equal_right_and_left_slews_are_symmetric(planes):
    """Equal right and left slews turn both sides toward the bottom, so the body is its own image
    in y = 0, and the cell is the half of the body built whole."""
    controls = _sides(_set(0, 10), _set(5), _set(0, 10), _set(-3))
    stations = [_station("a", 0.0, SQUARE, controls), _station("b", SPAN_M, SMALL, controls)]
    whole = _body(*stations)
    span = loft.layout(whole, 0)
    n = len(span.a.pieces)
    for k in range(n):
        image = (n // 2 - 1 - k) % n
        for s, f in ((0.2, 0.0), (0.5, 0.3), (0.8, 0.9)):
            p = loft.defining_point(span, k, s, f) * (1.0, -1.0, 1.0)
            assert np.linalg.norm(p - loft.defining_point(span, image, s, 1.0 - f)) < 1e-12
    for p in loft.loft(replace(whole, mirror_planes=planes)):
        assert not planes or p.poles[..., 1].min() > -1e-15
        lo, hi = p.v_range
        for s, f in ((0.0, 0.5), (0.4, 0.0), (0.7, 1.0)):
            expected = loft.defining_point(span, p.piece, s, lo + (hi - lo) * f)
            assert np.linalg.norm(loft.patch_point(p, s, f) - expected) < 1e-12


def test_oml_loft_named_symmetry_slew_builds_as_the_station_whole():
    """A station's own symmetry is how its values are held, and changes nothing that is built: a
    side its plane crosses keeps its slew."""
    controls = _sides(_set(0, 10), _set(5), _set(0, 10), _set(5))
    held = _station("a", 0.0, SQUARE, controls)
    end = _station("b", SPAN_M, SMALL, PLAIN)
    named = _body(replace(held, symmetry=od.StationSymmetry.BOTH), end)
    for a, b in zip(loft.loft(named), loft.loft(_body(held, end)), strict=True):
        assert np.array_equal(a.poles, b.poles) and np.array_equal(a.weights, b.weights)


def test_oml_slewed_tip_that_folds_refused():
    """Its sides' directions pass one another beside the tip. FreeCAD called the solid valid, and
    cutting off its front returned nothing."""
    with pytest.raises(loft.LoftRefused, match="OQ-DES-OML103"):
        net.control_net(BODIES["pointed tip"])


@requires_freecad
def test_oml_solid_slewed_bodies(fc):
    """Every slewed body that does not fold is one valid closed solid."""
    solid = fc.module("oml_solid")
    for name, body in ((n, b) for n, b in BODIES.items() if n != "pointed tip"):
        s = solid.summary(solid.build(net.control_net(body)))
        assert s["valid"] and s["closed"] and s["solids"] == 1, name


def _with_copy(name: str, offset_m: float) -> od.Segment:
    """The body moved off y = 0, with a copy across it."""
    body = replace(SET_BODIES[name], copies=od.Copies(planes=((0.0, 1.0, 0.0),)))
    return replace(body, stations=tuple(replace(s, y_m=offset_m) for s in body.stations))


@requires_freecad
def test_oml_solid_slewed_body_and_its_copy(fc):
    """A slew that breaks the body's own symmetry does not touch a mirrored copy of it. Fused whole,
    this duct and its copy came back as the one duct, with no error (oml84_copy_fusing.csv)."""
    solid = fc.module("oml_solid")
    built = solid.build(net.control_net(_with_copy("uneven", 0.04)))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    assert s["volume_mm3"] == pytest.approx(SLEWED_PAIR_MM3, abs=1.0)
    assert solid.mirrored_difference_mm3(built, [0.0, 1.0, 0.0]) < 1e-6 * s["volume_mm3"]


@requires_freecad
def test_oml_solid_lost_body_refused(fc):
    """Where the Boolean gives a valid solid without part of a body, the build is refused."""
    solid = fc.module("oml_solid")
    with pytest.raises(Exception, match="lost part of body"):
        solid.build(net.control_net(_with_copy("uneven circle", 0.01)))
