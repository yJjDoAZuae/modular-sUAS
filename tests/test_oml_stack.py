"""A stack: sections each placed from the one before (oml.md section 3.11; IP-OML-57), held against
the same sections as a fuselage and against OpenVSP's own stack."""

import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad
from oml import definition as od
from oml import equivalence as eq
from oml import loft, net, vsp_io
from oml import placement as pl
from oml import stack as st_

SET = od.SideControls(0.0, 1.0, 0.0, 0.0)
ZERO = (0.0, 0.0, 0.0)


def _turns(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> tuple[float, float, float]:
    return math.radians(x), math.radians(y), math.radians(z)


def _rounded(width: float, height: float, radius: float = 0.06) -> od.RoundedRectangle:
    return od.RoundedRectangle(
        width, height, dict.fromkeys(od.Corner, radius), 0.0, 0.0, od.DEFAULT_KEYSTONE, True
    )


def _stack(sections, steps, policy=od.StackPolicy.FREE, control=SET, continuity=1, planes=()):
    """A stack of the sections, each after the first moved by its step (offset, turns)."""
    out, x, at = [], 0.0, pl.IDENTITY
    for i, section in enumerate(sections):
        closing = policy is od.StackPolicy.LOOP and i == len(sections) - 1
        delta, turn = od.back_to_first(at) if closing else steps[i - 1] if i else (ZERO, ZERO)
        x += math.hypot(*delta)
        at = pl.compose(at, pl.step(delta, turn))
        end = i in (0, len(sections) - 1)
        sides = {d: dict.fromkeys(od.Side, control) for d in od.Direction}
        if i == 0:
            sides[od.Direction.PREVIOUS] = dict.fromkeys(od.Side, od.UNSET)
        if i == len(sections) - 1:
            sides[od.Direction.NEXT] = dict.fromkeys(od.Side, od.UNSET)
        out.append(
            od.Station(
                f"s{i}",
                x,
                0.0,
                0.0,
                0 if end else continuity,
                section,
                sides,
                points_along=6 if i else None,
                delta_m=delta,
                rotation_rad=turn,
            )
        )
    return od.Segment("Duct", tuple(out), planes, None, 17, stack=policy)


def _torus(count: int = 8) -> od.Segment:
    a = 2 * math.pi / count
    step = ((math.sin(a), 1 - math.cos(a), 0.0), (0.0, 0.0, a))
    circle = od.Circle(0.3)
    return _stack(
        [circle] * (count + 1),
        [step] * (count - 1),
        od.StackPolicy.LOOP,
        planes=(od.MirrorPlane("z0", (0.0, 0.0, 1.0)),),
    )


CIRCLES = [od.Circle(d) for d in (0.4, 0.4, 0.35, 0.3)]
RECTANGLES = [_rounded(*s) for s in ((0.5, 0.3), (0.5, 0.3), (0.45, 0.28), (0.4, 0.25))]
BENDS = [((1, 0, 0), _turns(y=-15)), ((1, 0, 0.1), _turns(y=-20)), ((0.8, 0, 0), _turns(y=-10))]
TWISTS = [
    ((1, 0, 0), _turns(x=10)),
    ((1, 0.05, 0), _turns(x=10)),
    ((0.8, 0, 0), _turns(x=10)),
]
NACELLE = _stack(
    [od.Circle(d) for d in (1.0, 1.2, 1.1, 0.9, 0.8, 1.0)],
    [((dx, 0.0, 0.0), ZERO) for dx in (0.2, 1.5, 0.2, -1.7)],
    od.StackPolicy.LOOP,
)
BODIES = {
    "bent round duct": _stack(CIRCLES, BENDS),
    "twisted round duct": _stack(CIRCLES, TWISTS),
    "bent rounded-rectangle duct": _stack(RECTANGLES, BENDS),
    "torus": _torus(),
    "nacelle": NACELLE,
}


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _points(segment: od.Segment, placed: bool = True) -> np.ndarray:
    """Points of every patch, in m."""
    patches = loft.loft(segment)
    grid = [(s, f) for s in (0.0, 0.3, 0.5, 0.7, 1.0) for f in (0.0, 0.35, 0.8, 1.0)]
    return np.array(
        [
            loft.patch_point(p, s, f)
            for p in (st_.placed(segment, patches) if placed else patches)
            for s, f in grid
        ]
    )


def _fuselage(stack: od.Segment) -> od.Segment:
    """The stack's sections along the straight axis the loft lays them out on."""
    return replace(
        stack,
        stack=None,
        stations=tuple(replace(st, delta_m=None, rotation_rad=ZERO) for st in stack.stations),
    )


# --------------------------------------------------------------------------- the construction


@pytest.mark.parametrize("control", [SET, od.UNSET], ids=["set", "blank"])
def test_oml_stack_without_turns_is_the_fuselage(control):
    """Offsets alone put the sections where a fuselage's stations could be, and the two are one
    surface: the blank controls are solved on the placed stations, not on the straight axis."""
    steps = [((1.0, 0.1, 0.0), ZERO), ((0.8, -0.2, 0.15), ZERO), ((1.2, 0.0, -0.1), ZERO)]
    stack = _stack(RECTANGLES, steps, control=control, continuity=2)
    centers = [at[1] for at in pl.stations(stack)]
    fuselage = replace(
        _fuselage(stack),
        stations=tuple(
            replace(st, x_m=c[0], y_m=c[1], z_m=c[2])
            for st, c in zip(_fuselage(stack).stations, centers, strict=True)
        ),
    )
    assert _points(stack) == pytest.approx(_points(fuselage, placed=False), abs=1e-12)


def test_oml_stack_blank_controls_do_not_depend_on_the_frame():
    """The same sections in space, each named by a turn about its own axis more than the last, are
    circles in the same planes, so a blank chain through them is the same surface."""
    plain = _stack(CIRCLES, BENDS, control=od.UNSET, continuity=2)
    frames = pl.stations(plain)
    spun = [pl.compose(at, pl.step(ZERO, _turns(x=90.0 * k))) for k, at in enumerate(frames)]
    steps = [pl.compose(pl.inverse(a), b) for a, b in zip(spun, spun[1:], strict=False)]
    turned = _stack(
        CIRCLES,
        [(tuple(t), pl.rotation_angles(r)) for r, t in steps],
        control=od.UNSET,
        continuity=2,
    )
    middles = [
        [
            st_.placed(body, loft.span_patches(body, i))[0].poles[:, 0] @ np.zeros(3)
            for i in range(3)
        ]
        for body in (plain, turned)
    ]
    assert np.allclose(*middles)
    for i in range(3):
        a, b = (
            np.array(
                [
                    np.mean(
                        [
                            loft.patch_point(p, s, f)
                            for p in st_.placed(body, loft.span_patches(body, i))
                            for f in (0.0, 1.0)
                        ],
                        axis=0,
                    )
                    for s in (0.0, 1.0)
                ]
            )
            for body in (plain, turned)
        )
        assert a == pytest.approx(b, abs=1e-12)


def test_oml_stack_joins_smoothly_at_its_sections():
    """Both spans meeting at a section leave it in one direction, whatever the bend there."""
    body = BODIES["bent round duct"]
    before, after = (st_.placed(body, loft.span_patches(body, i)) for i in (0, 1))
    for p, q in zip(before, after, strict=True):
        assert p.poles[-1] == pytest.approx(q.poles[0], abs=1e-12)
        for a, b in zip(p.poles[-1] - p.poles[-2], q.poles[1] - q.poles[0], strict=True):
            assert np.linalg.norm(np.cross(a, b)) <= 1e-12 * np.linalg.norm(a) * np.linalg.norm(b)


def test_oml_stack_loop_closes_in_position():
    body = BODIES["torus"]
    first = st_.placed(body, loft.span_patches(body, 0))
    last = st_.placed(body, loft.span_patches(body, len(body.stations) - 2))
    for p, q in zip(last, first, strict=True):
        assert p.poles[-1] == pytest.approx(q.poles[0], abs=1e-12)
    assert net.flat_ends(body) == []


def test_oml_stack_scales(tmp_path):
    body = BODIES["bent round duct"]
    assert _points(net.scaled(body, 2.0)) == pytest.approx(2.0 * _points(body), abs=1e-12)


# --------------------------------------------------------------------------- the definition file


@pytest.mark.parametrize("name", BODIES)
def test_oml_stack_definition_file_round_trips(name):
    definition = od.Definition("Duct", (BODIES[name],), None)
    assert od.parse(od.dumps(definition), "duct.toml") == definition


def test_oml_stack_off_its_mirror_plane_refused():
    text = od.dumps(od.Definition("Duct", (BODIES["torus"],), None))
    with pytest.raises(od.DefinitionError, match=r"'s1'.*delta_m.*mirror plane 'y0'"):
        od.parse(
            text.replace('"z0"', '"y0"').replace("[0.0, 0.0, 1.0]", "[0.0, 1.0, 0.0]"), "duct.toml"
        )


@pytest.mark.parametrize(
    "old, new, match",
    [
        ('policy = "loop"', 'policy = "ring"', r"stack\.policy"),
        ('name = "s0"', 'name = "s0"\ndelta_m = [1.0, 0.0, 0.0]', "delta_m.*first station"),
        ('name = "s8"', 'name = "s8"\ndelta_m = [1.0, 0.0, 0.0]', "delta_m.*loop's last"),
        ('name = "s1"', 'name = "s1"\nx_m = 1.0', "x_m"),
    ],
)
def test_oml_stack_invalid_value_named(old, new, match):
    text = od.dumps(od.Definition("Duct", (BODIES["torus"],), None))
    assert old in text
    with pytest.raises(od.DefinitionError, match=match):
        od.parse(text.replace(old, new, 1), "duct.toml")


# --------------------------------------------------------------------------- in OpenVSP


@pytest.mark.parametrize(
    "name, off_m",
    [
        ("bent round duct", 3.92e-5),
        ("twisted round duct", 3.92e-5),
        ("bent rounded-rectangle duct", 9.21e-5),
        ("torus", 2.94e-5),
        ("nacelle", 1.18e-4),
    ],
)
def test_oml_stack_is_openvsp_stack(vsp, name, off_m):
    """The moved loft lies on OpenVSP's stack as closely as the same sections, straight, lie on its
    fuselage, the baseline of oml53_stack_prototype.csv: the move adds nothing."""
    body = BODIES[name]
    for segment in (_fuselage(body), body):
        vsp.ClearVSPModel()
        geom = vsp_io.build(vsp, segment)
        project = eq.Projection(vsp, geom, len(segment.stations) - 1)
        assert project(_points(segment))[0].max() < 1.01 * off_m


@pytest.mark.parametrize("name", BODIES)
def test_oml_stack_export_and_import_keep_every_value(vsp, tmp_path, name):
    body = BODIES[name]
    definition = od.Definition("Duct", (body,), None)
    vsp_io.export(vsp, definition, tmp_path / "duct.vsp3")
    got = od.only_segment(
        vsp_io.import_file(
            vsp,
            tmp_path / "duct.vsp3",
            "Duct",
            [("Duct", body.mirror_planes)],
            tmp_path / "duct.toml",
        )
    )
    assert got.stack is body.stack
    for a, b in zip(got.stations, body.stations, strict=True):
        assert a.section == b.section
        assert (a.controls, a.continuity) == (b.controls, b.continuity)
        assert a.delta_m == pytest.approx(b.delta_m, abs=1e-12)
        assert a.rotation_rad == pytest.approx(b.rotation_rad, abs=1e-12)


def _refused(vsp, geom, match: str, planes=()) -> None:
    vsp.Update()
    with pytest.raises(vsp_io.ModelRefused, match=match):
        vsp_io.import_segment(vsp, geom, planes)


@pytest.mark.parametrize("parm", vsp_io.STACK_UNSUPPORTED)
def test_oml_stack_import_moved_section_refused(vsp, parm):
    geom = vsp_io.build(vsp, BODIES["bent round duct"])
    xs = vsp.GetXSec(vsp.GetXSecSurf(geom, 0), 2)
    vsp.SetParmVal(vsp.GetXSecParm(xs, parm), 0.2)
    _refused(vsp, geom, f"'station_2'.*{parm}")


def test_oml_stack_import_capped_loop_refused(vsp):
    geom = vsp_io.build(vsp, BODIES["torus"])
    vsp.SetParmVal(vsp.FindParm(geom, "CapUMaxOption", "EndCap"), float(vsp.FLAT_END_CAP))
    _refused(vsp, geom, "'station_8'.*looped stack has an end cap")


def test_oml_stack_import_off_its_mirror_plane_refused(vsp):
    geom = vsp_io.build(vsp, BODIES["torus"])
    _refused(vsp, geom, r"'station_1'.*delta_m.*'y0'", (od.MirrorPlane("y0", (0.0, 1.0, 0.0)),))


# --------------------------------------------------------------------------- in FreeCAD


def _closed(body: od.Segment) -> od.Segment:
    """The body with flat ends, without which OpenVSP has no volume to compare, and with points
    enough along it that its facets' area is the surface's."""
    ends = () if body.stack is od.StackPolicy.LOOP else (0, len(body.stations) - 1)
    flat = od.closure(od.ClosureType.FLAT)
    return replace(
        body,
        stations=tuple(
            replace(
                st,
                closure=flat if i in ends else st.closure,
                points_along=30 if i else None,
            )
            for i, st in enumerate(body.stations)
        ),
    )


@requires_freecad
def test_oml_stack_round_cap_stands_on_a_bent_end(vsp, fc):
    """The cap is built where the loft lays its station out, and goes where the station goes."""
    body = _closed(BODIES["bent round duct"])
    last = replace(body.stations[-1], closure=od.closure(od.ClosureType.ROUND))
    body = replace(body, stations=(*body.stations[:-1], last))
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    report = eq.check(vsp, geom, body, fc, eq.Source.AUTHORED)
    assert report["verdict"] == "pass", report["verdicts"]
    # Every side leaves this end straight, so OpenVSP's cap and the solid's are one.
    assert report["between_stations"]["openvsp_to_freecad"]["max_mm"] < 0.1


@requires_freecad
@pytest.mark.parametrize("name", BODIES)
def test_oml_stack_builds_and_passes_the_check(vsp, fc, name):
    """Each is one valid closed solid, a loop a ring with no end, and OpenVSP's surface and volume
    agree with it."""
    body = _closed(BODIES[name])
    solid_module = fc.module("oml_solid")
    info = solid_module.summary(solid_module.build(net.control_net(body)))
    assert info["valid"] and info["closed"] and info["solids"] == 1
    assert info["planar_faces"] == (0 if body.stack is od.StackPolicy.LOOP else 2)
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, body)
    report = eq.check(vsp, geom, body, fc, eq.Source.AUTHORED)
    assert report["verdict"] == "pass", report["verdicts"]
