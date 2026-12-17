"""The pod (oml.md section 3.11; IP-OML-53): OpenVSP's pod built exactly in FreeCAD, and read and
written as OpenVSP's own component.

The outline is OpenVSP's two cubic Bezier spans (`PodGeom.cpp`), revolved. FreeCAD's solid is
measured against those spans, which it holds exactly, and against OpenVSP's surface, which only
approximates their revolution: OpenVSP draws each circle around the axis as cubics.
"""

import math
from pathlib import Path

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od
from oml import net, pod, vsp_io
from oml import placement as pl

#: The pod oml49_openvsp_components.csv measured: 4 m long, fineness 5.
POD = od.Segment(
    "Pod",
    (),
    (od.MirrorPlane("y0", (0.0, 1.0, 0.0)), od.MirrorPlane("z0", (0.0, 0.0, 1.0))),
    None,
    33,
    kind=od.Pod(4.0, 5.0),
    points_along=25,
)
#: How far, in m, FreeCAD's surface may lie from the spans revolved: rounding.
ON_SPANS_M = 1e-12
#: oml49_openvsp_components.csv: OpenVSP's surface of this pod lies within 1.57e-4 m of the spans
#: revolved, its circles drawn as cubics, largest at 45 degrees around the middle.
OPENVSP_SURFACE_M = 1.6e-4
#: How closely FreeCAD's integrated volume matches the spans' exact volume, relative.
VOLUME_RELATIVE = 1e-9
SAMPLES = 24
#: A root of the squared distance's slope with an imaginary part below this is taken as real, so
#: that rounding cannot hide a real root. A spurious one is still a point on the span, whose
#: distance is never below the nearest, so it cannot understate the distance.
NEAR_REAL = 1e-6


@pytest.fixture
def vsp():
    module, _ = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def _span_polynomials(span: np.ndarray) -> tuple[np.polynomial.Polynomial, ...]:
    """The cubic Bezier span's x and radius as polynomials in its parameter t."""
    t = np.polynomial.Polynomial([0.0, 1.0])
    s = 1.0 - t
    basis = (s**3, 3 * s**2 * t, 3 * s * t**2, t**3)
    return tuple(sum((b * p[k] for b, p in zip(basis, span, strict=True)), 0 * t) for k in (0, 1))


def _distance_to_outline_m(points_m: np.ndarray, p: od.Pod) -> float:
    """The largest distance from a point, in the plane through the axis that holds it, to the
    outline: each span's nearest point found from the roots of the squared distance's derivative
    and the span's ends. The distance is measured directly, since the square root of a squared
    distance rounded near 1e-15 m^2 is 6e-8 m; so measured, points taken on the spans lie within
    2.2e-14 m of them (2026-12-17)."""
    worst = 0.0
    polys = [_span_polynomials(span) for span in pod.outline_m(p)]
    for q in points_m:
        x, r = q[0], math.hypot(q[1], q[2])
        best = math.inf
        for px, pr in polys:
            d2 = (px - x) ** 2 + (pr - r) ** 2
            roots = d2.deriv().roots()
            ts = [0.0, 1.0, *(min(max(c.real, 0.0), 1.0) for c in roots if abs(c.imag) < NEAR_REAL)]
            best = min(best, min(math.hypot(px(t) - x, pr(t) - r) for t in ts))
        worst = max(worst, best)
    return worst


def _volume_m3(p: od.Pod) -> float:
    """The exact volume of the spans revolved: pi times the integral of r^2 dx."""
    total = 0.0
    for px, pr in (_span_polynomials(span) for span in pod.outline_m(p)):
        integral = (pr**2 * px.deriv()).integ()
        total += math.pi * (integral(1.0) - integral(0.0))
    return total


def test_oml_pod_outline_is_openvsp_spans():
    """The outline is PodGeom.cpp's two spans, scaled by the length along the axis and by the
    largest radius, length over fineness, out from it."""
    nose, tail = pod.outline_m(od.Pod(4.0, 5.0))
    assert nose == pytest.approx(np.array([[0.0, 0.0], [0.2, 0.76], [0.8, 0.8], [2.0, 0.8]]))
    assert tail == pytest.approx(np.array([[2.0, 0.8], [2.4, 0.8], [3.8, 0.24], [4.0, 0.0]]))


@requires_freecad
def test_oml_pod_solid_is_spans_revolved(fc):
    """FreeCAD's pod is one valid solid whose every surface point lies on the spans revolved within
    rounding, and whose volume is theirs (oml.md section 3.11)."""
    solid = fc.module("oml_solid")
    built = solid.build(net.control_net(POD))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    points_m = np.array(solid.surface_points(built, SAMPLES)) / net.MM_PER_M
    assert _distance_to_outline_m(points_m, POD.kind) < ON_SPANS_M
    exact_mm3 = _volume_m3(POD.kind) * net.MM_PER_M**3
    assert s["volume_mm3"] == pytest.approx(exact_mm3, rel=VOLUME_RELATIVE)


@requires_freecad
def test_oml_pod_solid_on_openvsp_surface(fc, vsp):
    """OpenVSP's surface of the same pod lies within the 1.6e-4 m measured of FreeCAD's, both
    ways: OpenVSP's points against FreeCAD's solid, and FreeCAD's projected onto OpenVSP's."""
    solid = fc.module("oml_solid")
    built = solid.build(net.control_net(POD))
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, POD)
    theirs = [
        vsp.CompPnt01(geom, 0, i / SAMPLES, j / SAMPLES)
        for i in range(SAMPLES + 1)
        for j in range(SAMPLES)
    ]
    theirs_mm = [[p.x() * 1e3, p.y() * 1e3, p.z() * 1e3] for p in theirs]
    assert max(solid.distances_to_solid_mm(built, theirs_mm)) / net.MM_PER_M < OPENVSP_SURFACE_M
    ours_m = np.array(solid.surface_points(built, SAMPLES)) / net.MM_PER_M
    worst = max(vsp.ProjPnt01(geom, 0, vsp.vec3d(*map(float, q)))[0] for q in ours_m)
    assert worst < OPENVSP_SURFACE_M


def test_oml_pod_export_import_round_trip(vsp, tmp_path: Path):
    """A pod, and a pod placed in its frame, turned and copied, export as OpenVSP pods holding
    their length, fineness ratio and tessellation, and import back to the same segments (oml.md
    sections 4 and 5)."""
    child = od.Segment(
        "Child",
        (),
        (),
        None,
        9,
        od.Copies(((0.0, 1.0, 0.0),)),
        location_m=(0.5, 0.3, -0.1),
        rotation_rad=(0.1, -0.2, 0.3),
        parent="Pod",
        kind=od.Pod(1.5, 7.5),
        points_along=12,
    )
    definition = od.Definition("Pods", (POD, child), None)
    path = tmp_path / "pods.vsp3"
    vsp_io.export(vsp, definition, path)
    assert vsp.GetGeomTypeName(vsp_io.find_geom(vsp, "Child")) == "Pod"
    vsp.ClearVSPModel()
    vsp.ReadVSPFile(str(path))
    vsp.Update()
    got = vsp_io.import_model(
        vsp, "Pods", [("Pod", POD.mirror_planes), ("Child", child.mirror_planes)]
    )
    for want, have in zip(definition.segments, got.segments, strict=True):
        assert have.kind == want.kind
        assert (have.points_round, have.points_along) == (want.points_round, want.points_along)
        assert (have.parent, have.copies, have.stations) == (want.parent, want.copies, ())
        assert have.location_m == pytest.approx(want.location_m, abs=1e-15)
        assert have.rotation_rad == pytest.approx(want.rotation_rad, abs=1e-15)
    assert pl.placement(got, got.segments[1])[1] == pytest.approx(
        pl.placement(definition, child)[1], abs=1e-15
    )
