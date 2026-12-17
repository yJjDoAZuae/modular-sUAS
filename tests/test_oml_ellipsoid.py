"""The ellipsoid (oml.md section 3.11; IP-OML-54): OpenVSP's ellipsoid built exactly in FreeCAD,
and read and written as OpenVSP's own component.

OpenVSP's ellipsoid runs along +x from its origin to twice its x radius, centered on the axis, its
y and z radii across. FreeCAD builds a unit sphere scaled by the three radii, a rational surface an
affine map keeps rational, so its points satisfy the ellipsoid's equation to rounding. OpenVSP's
surface only approximates it, drawing each section as cubics.
"""

from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od
from oml import net, vsp_io
from oml import placement as pl

#: The ellipsoid oml49_openvsp_components.csv measured: radii 1, 0.5 and 0.3 m.
RADII_M = (1.0, 0.5, 0.3)
ELLIPSOID = od.Segment(
    "Ellipsoid",
    (),
    (od.MirrorPlane("y0", (0.0, 1.0, 0.0)), od.MirrorPlane("z0", (0.0, 0.0, 1.0))),
    None,
    33,
    kind=od.Ellipsoid(RADII_M),
    points_along=25,
)
#: How far FreeCAD's points may depart from the ellipsoid's equation, as a fraction of the radius:
#: rounding (oml49_openvsp_components.csv: 8.9e-16).
ON_EQUATION = 1e-12
#: oml49_openvsp_components.csv: OpenVSP's surface lies within 3.76e-4 of the radius of the
#: equation, its sections drawn as cubics; the peak found on a 240 by 240 grid of its parameters
#: (2026-12-17), where 3.45e-4 was recorded first from fewer samples.
OPENVSP_EQUATION = 3.8e-4
SAMPLES = 24


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _equation_error(points_m: np.ndarray, radii_m: tuple[float, float, float]) -> float:
    """The largest |sqrt(sum of (coordinate from the center / radius)^2) - 1|: how far each point
    lies off the ellipsoid, as a fraction of its radius there."""
    a, b, c = radii_m
    centered = (points_m - [a, 0.0, 0.0]) / [a, b, c]
    return float(np.max(np.abs(np.linalg.norm(centered, axis=1) - 1.0)))


def _text(planes: str, radii: str = "[1.0, 0.5, 0.3]") -> str:
    return (
        'format = 1\nname = "E"\n[[segment]]\nname = "E"\n'
        "[segment.tessellation]\npoints_round = 9\npoints_along = 10\n"
        f"[segment.ellipsoid]\nradii_m = {radii}\n{planes}"
    )


def _plane(ny: float, nz: float) -> str:
    return f'[[segment.mirror_plane]]\nname = "p"\nnormal = [0.0, {ny!r}, {nz!r}]\n'


def test_oml_ellipsoid_reads_and_round_trips():
    """A segment holding an ellipsoid table is an ellipsoid: no stations, its three radii along x,
    y and z; written back to an equal definition (oml.md section 3.11)."""
    d = od.parse(_text(_plane(1.0, 0.0)), "e.toml")
    assert d.segments[0].kind == od.Ellipsoid(RADII_M)
    assert d.segments[0].stations == ()
    assert od.parse(od.dumps(d), "e.toml") == d


@pytest.mark.parametrize(
    ("text", "field", "message"),
    [
        (_text("", "[1.0, 0.5]"), "ellipsoid.radii_m", "three numbers"),
        (_text("", "[1.0, 0.0, 0.3]"), "ellipsoid.radii_m", "must be > 0"),
        (_text(_plane(0.6, 0.8)), "mirror_plane.normal", "not symmetric"),
    ],
    ids=["two radii", "zero radius", "plane off its symmetry"],
)
def test_oml_ellipsoid_refused(text, field, message):
    """An ellipsoid is refused, naming the field, where a radius is missing or not positive, or
    where a mirror plane is not one of its own: with its y and z radii different it is symmetric
    about y = 0 and z = 0 only (oml.md section 3.11)."""
    with pytest.raises(od.DefinitionError) as caught:
        od.parse(text, "e.toml")
    assert (caught.value.segment, caught.value.field) == ("E", field)
    assert message in str(caught.value)


def test_oml_ellipsoid_round_takes_any_axial_plane():
    """With equal y and z radii the ellipsoid is round about its axis, and takes any plane through
    it."""
    d = od.parse(_text(_plane(0.6, 0.8), "[1.0, 0.5, 0.5]"), "e.toml")
    assert d.segments[0].mirror_planes[0].normal == (0.0, 0.6, 0.8)


@requires_freecad
def test_oml_ellipsoid_solid_on_equation(fc):
    """FreeCAD's ellipsoid is one valid solid whose every surface point satisfies the ellipsoid's
    equation within rounding, from x = 0 to twice its x radius (oml.md section 3.11)."""
    solid = fc.module("oml_solid")
    built = solid.build(net.control_net(ELLIPSOID))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    points_m = np.array(solid.surface_points(built, SAMPLES)) / net.MM_PER_M
    assert _equation_error(points_m, RADII_M) < ON_EQUATION
    assert points_m[:, 0].min() == pytest.approx(0.0, abs=1e-12)
    assert points_m[:, 0].max() == pytest.approx(2 * RADII_M[0], abs=1e-12)


def test_oml_ellipsoid_openvsp_on_equation(vsp):
    """OpenVSP's surface of the same ellipsoid, exported, lies within the 3.8e-4 of the radius
    measured of the equation FreeCAD meets exactly."""
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, ELLIPSOID)
    points = [
        vsp.CompPnt01(geom, 0, i / SAMPLES, j / SAMPLES)
        for i in range(SAMPLES + 1)
        for j in range(SAMPLES)
    ]
    points_m = np.array([[p.x(), p.y(), p.z()] for p in points])
    assert _equation_error(points_m, RADII_M) < OPENVSP_EQUATION


def test_oml_ellipsoid_export_import_round_trip(vsp, tmp_path: Path):
    """An ellipsoid, placed and turned, exports as OpenVSP's ellipsoid holding its radii and
    tessellation and imports back to the same segment, its mirror planes checked against
    OpenVSP's surface (oml.md sections 4 and 5)."""
    placed = od.Segment(
        "Ellipsoid",
        (),
        ELLIPSOID.mirror_planes,
        None,
        13,
        location_m=(0.5, 0.3, -0.1),
        rotation_rad=(0.1, -0.2, 0.3),
        kind=od.Ellipsoid(RADII_M),
        points_along=12,
    )
    definition = od.Definition("E", (placed,), None)
    path = tmp_path / "ellipsoid.vsp3"
    vsp_io.export(vsp, definition, path)
    assert vsp.GetGeomTypeName(vsp_io.find_geom(vsp, "Ellipsoid")) == "Ellipsoid"
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(path))
    vsp.Update()
    got = vsp_io.import_model(vsp, "E", [("Ellipsoid", placed.mirror_planes)]).segments[0]
    assert got.kind == placed.kind
    assert (got.points_round, got.points_along, got.stations) == (13, 12, ())
    assert got.location_m == pytest.approx(placed.location_m, abs=1e-15)
    assert got.rotation_rad == pytest.approx(placed.rotation_rad, abs=1e-15)
    assert pl.placement(od.Definition("E", (got,), None), got)[1] == pytest.approx(
        pl.placement(definition, placed)[1], abs=1e-15
    )


def test_oml_ellipsoid_import_refuses_broken_plane(vsp):
    """An ellipsoid given a plane its OpenVSP surface is not symmetric about is refused by the
    import's search, as a fuselage is."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("ELLIPSOID")
    vsp.SetParmVal(geom, "B_Radius", "Design", 0.5)
    vsp.Update()
    plane = od.MirrorPlane("tilted", (0.0, 0.6, 0.8))
    with pytest.raises(vsp_io.ModelRefused, match="mirror plane 'tilted'"):
        vsp_io.import_segment(vsp, geom, (plane,))


def test_oml_ellipsoid_import_folds_rotation_center(vsp):
    """OpenVSP measures an ellipsoid's rotation center along its whole length, twice its x radius,
    as it has no `Length`: turned half a turn about z at `Origin` 0.5, a 1 m radius ellipsoid turns
    about its center, so its segment sits 2 m along x, turned the same (oml.md section 4)."""
    vsp.ClearVSPModel()
    geom = vsp.AddGeom("ELLIPSOID")
    vsp.SetParmVal(geom, "Origin", "XForm", 0.5)
    vsp.SetParmVal(geom, "Z_Rel_Rotation", "XForm", 180.0)
    vsp.Update()
    got = vsp_io.import_segment(vsp, geom, ())
    assert got.location_m == pytest.approx((2.0, 0.0, 0.0), abs=1e-12)
    assert got.rotation_rad == pytest.approx((0.0, 0.0, np.pi), abs=1e-15)
