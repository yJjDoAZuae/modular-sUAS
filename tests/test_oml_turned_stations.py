"""A fuselage's stations turned about their centers (oml.md section 3.11; IP-OML-59), held against the
same fuselage unturned and against OpenVSP's."""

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
from test_oml_free_form import TAIL
from test_oml_stack import CIRCLES, RECTANGLES, _closed, _fuselage, _stack, _turns

XS = [((dx, 0.0, 0.0), (0.0, 0.0, 0.0)) for dx in (1.0, 1.0, 0.8)]
Y0 = od.MirrorPlane("y0", (0.0, 1.0, 0.0))


def _turned(body: od.Segment, **turns: tuple[float, float, float]) -> od.Segment:
    """The body with its stations s0, s1... turned as given."""
    return replace(
        body,
        stations=tuple(
            replace(st, rotation_rad=turns.get(f"s{i}", st.rotation_rad))
            for i, st in enumerate(body.stations)
        ),
    )


ROUND = _fuselage(_stack(CIRCLES, XS))
BOXY = _fuselage(_stack(RECTANGLES, XS))
BODIES = {
    "round, end tilted": _turned(ROUND, s3=_turns(y=20)),
    "round, middle tilted": _turned(ROUND, s1=_turns(y=10), s2=_turns(y=-10, z=8)),
    "rounded rectangles, end tilted": _turned(BOXY, s3=_turns(y=15)),
    "rounded rectangles, middle twisted": _turned(BOXY, s2=_turns(x=10)),
    "today's tail, start tilted": _turned(TAIL, s0=_turns(y=10)),
    "today's tail, end tilted": _turned(TAIL, s1=_turns(y=10)),
}


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _points(segment: od.Segment) -> np.ndarray:
    """Points of every patch, in m, in the segment's frame."""
    grid = [(s, f) for s in (0.0, 0.3, 0.5, 0.7, 1.0) for f in (0.0, 0.35, 0.8, 1.0)]
    patches = st_.placed(segment, loft.loft(segment))
    return np.array([loft.patch_point(p, s, f) for p in patches for s, f in grid])


@pytest.mark.parametrize(
    "name, off_m",
    [
        ("round, end tilted", 3.92e-5),
        ("round, middle tilted", 3.92e-5),
        ("rounded rectangles, end tilted", 9.21e-5),
        # Twist magnifies how differently the two pair the points of two rounded rectangles.
        ("rounded rectangles, middle twisted", 4.4e-4),
        ("today's tail, start tilted", 2.25e-3),
        ("today's tail, end tilted", 2.28e-3),
    ],
)
def test_oml_turned_stations_are_openvsps(vsp, name, off_m):
    """The moved loft lies on OpenVSP's turned fuselage as closely as the prototype's did
    (oml55_fuselage_rotations.csv), no further than the same body unturned but where it twists."""
    body = replace(BODIES[name], location_m=(0.0, 0.0, 0.0))
    geom = vsp_io.build(vsp, body)
    project = eq.Projection(vsp, geom, len(body.stations) + 1)
    assert project(_points(body))[0].max() < 1.01 * off_m


def test_oml_turned_stack_free_fuselage_is_the_stack(vsp):
    """A fuselage's stations placed and turned where a stack's sections are give the stack's surface,
    blank controls and all."""
    bends = [((1, 0, 0), _turns(y=-15)), ((1, 0, 0.1), _turns(y=-20)), ((0.8, 0, 0), _turns(y=-10))]
    stack = _stack(RECTANGLES, bends, control=od.UNSET, continuity=2)
    places = pl.stations(stack)
    body = replace(
        _fuselage(stack),
        stations=tuple(
            replace(st, x_m=c[0], y_m=c[1], z_m=c[2], rotation_rad=pl.rotation_angles(r))
            for st, (r, c) in zip(_fuselage(stack).stations, places, strict=True)
        ),
    )
    assert _points(body) == pytest.approx(_points(stack), abs=1e-12)


@pytest.mark.parametrize("name", BODIES)
def test_oml_turned_stations_round_trip(vsp, tmp_path, name):
    """Through the definition file exactly, and through OpenVSP to rounding."""
    body = BODIES[name]
    definition = od.Definition("Duct", (body,), None)
    assert od.parse(od.dumps(definition), "duct.toml") == definition
    vsp_io.export(vsp, definition, tmp_path / "duct.vsp3")
    got = od.only_segment(
        vsp_io.import_file(
            vsp,
            tmp_path / "duct.vsp3",
            "Duct",
            [(body.name, body.mirror_planes)],
            tmp_path / "duct.toml",
        )
    )
    for a, b in zip(got.stations, body.stations, strict=True):
        assert a.rotation_rad == pytest.approx(b.rotation_rad, abs=1e-12)
        assert (a.x_m, a.y_m, a.z_m) == pytest.approx((b.x_m, b.y_m, b.z_m), abs=1e-12)


def test_oml_turned_station_off_its_mirror_plane_refused(vsp):
    """A turn about x carries the plane y = 0 off itself; one about y does not."""
    body = replace(ROUND, mirror_planes=(Y0,))
    text = od.dumps(od.Definition("Duct", (_turned(body, s2=_turns(y=10)),), None))
    assert od.parse(text, "duct.toml").segments[0].stations[2].rotation_rad == _turns(y=10)
    bad = od.dumps(od.Definition("Duct", (_turned(body, s2=_turns(x=10)),), None))
    with pytest.raises(od.DefinitionError, match="'s2'.*rotation_rad.*mirror plane 'y0'"):
        od.parse(bad, "duct.toml")
    geom = vsp_io.build(vsp, _turned(ROUND, s2=_turns(x=10)))
    with pytest.raises(vsp_io.ModelRefused, match="'station_2'.*rotation_rad.*'y0'"):
        vsp_io.import_segment(vsp, geom, (Y0,))


def test_oml_turned_station_past_half_a_turn_refused(vsp):
    """OpenVSP holds a fuselage's section's turns to 180 degrees either way."""
    surf = vsp.GetXSecSurf(vsp_io.build(vsp, ROUND), 0)
    for parm in ("XRotate", "YRotate", "ZRotate"):
        found = vsp.GetXSecParm(vsp.GetXSec(surf, 1), parm)
        assert (vsp.GetParmLowerLimit(found), vsp.GetParmUpperLimit(found)) == (-180.0, 180.0)
    text = od.dumps(od.Definition("Duct", (_turned(ROUND, s2=_turns(y=181)),), None))
    with pytest.raises(od.DefinitionError, match="'s2'.*rotation_rad.*pi"):
        od.parse(text, "duct.toml")


def test_oml_turned_station_is_not_a_round_run():
    assert od.round_refusal(ROUND.stations) is None
    station, field, _ = od.round_refusal(BODIES["round, end tilted"].stations)
    assert (station, field) == ("s3", "rotation_rad")


@requires_freecad
@pytest.mark.parametrize("name", BODIES)
def test_oml_turned_stations_build(fc, name):
    """One valid closed solid, its turned end closed in the station's own plane."""
    body = _closed(BODIES[name])
    solid_module = fc.module("oml_solid")
    info = solid_module.summary(solid_module.build(net.control_net(body)))
    assert info["valid"] and info["closed"] and info["solids"] == 1
    assert info["planar_faces"] == 2


@requires_freecad
def test_oml_turned_station_passes_the_check(vsp, fc):
    body = _closed(BODIES["rounded rectangles, end tilted"])
    vsp.ClearVSPModel()
    report = eq.check(vsp, vsp_io.build(vsp, body), body, fc, eq.Source.AUTHORED)
    assert report["verdict"] == "pass", report["verdicts"]
