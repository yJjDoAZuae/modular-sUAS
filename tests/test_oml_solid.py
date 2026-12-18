"""The OML solid in FreeCAD (oml.md section 3; IP-OML-12, IP-OML-23, IP-OML-25), through the geometry
bridge.

The control net is computed in this interpreter (`oml.net`, SI, then mm at its boundary) and the
solid built in FreeCAD's (`freecad/oml_solid.py`). Fixtures are kernel geometry, so millimeters.
"""

import csv
import math
from dataclasses import replace

import numpy as np
import oml_export
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import caps, loft, net
from oml import definition as od
from test_oml_loft import (  # noqa: E402
    BLANK_BODIES,
    STRAIGHT_TAPER_RAD,
    _derivatives,
    _tip_body,
    blanked,
    square_corner_body,
    square_corner_checks,
)

pytestmark = requires_freecad

NOSE = od.only_segment(od.read(oml_export.OML_DIR / "nose.toml"))
TAIL = od.only_segment(od.read(oml_export.OML_DIR / "tail.toml"))
U_VALUES = sorted(
    {
        float(row["U"])
        for row in csv.DictReader(
            (oml_export.OML_DIR.parent / "variant_param" / "nose_size_variants.csv").open()
        )
    }
)
#: The surface evaluates to about 1e-6 degrees; an edge is a larger turn of the normal than this.
NO_EDGE_DEG = 1e-4


@pytest.fixture
def solid(fc):
    return fc.module("oml_solid")


def _body(stations: str, planes: str = "y0") -> od.Segment:
    plane_text = {
        "y0": '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n',
        "y0z0": '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n'
        '[[segment.mirror_plane]]\nname = "z0"\nnormal = [0.0, 0.0, 1.0]\n',
    }[planes]
    return od.only_segment(
        od.parse(
            f'format = 1\nname = "Body"\n[[segment]]\nname = "Body"\n\n[segment.tessellation]\npoints_round = 17\n{plane_text}{stations}',
            "body.toml",
        )
    )


def _station(name: str, x: float, section: str, controls: str, closure: str = "") -> str:
    closure_line = f"closure = {{ {closure} }}\n" if closure else ""
    # every body here starts at x = 0, and its first station ends no span
    along = "" if x == 0.0 else "points_along = 10\n"
    return (
        f'[[segment.station]]\nname = "{name}"\nx_m = {x!r}\n{along}section = {{ {section} }}\n{closure_line}'
        f"{controls}\n"
    )


def _controls(direction: str, angle_rad: float = 0.0, strength: float = 1.0) -> str:
    return (
        f"[segment.station.controls.{direction}.all_sides]\nangle_rad = {angle_rad!r}\n"
        f"strength = {strength!r}\ncurvature = 0.0\n"
    )


SQUARE = 'type = "rounded_rectangle", width_m = 0.1, height_m = 0.1, corner_radius_m = 0.01'
CIRCLE = 'type = "circle", diameter_m = 0.085'


def _keystone(k: float) -> str:
    return SQUARE + f", keystone = {k}"


@pytest.mark.parametrize("u", U_VALUES)
@pytest.mark.parametrize("body", [NOSE, TAIL], ids=["nose", "tail"])
def test_oml_solid_valid_at_each_U(solid, body, u):
    """Today's nose and tail are closed, valid solids at every unit size the sweep uses, and a
    body at size U is the body at size 1 scaled exactly: its volume is U^3 times."""
    at_u = solid.summary(solid.build(net.control_net(body, u)))
    at_1 = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert at_u["valid"] and at_u["closed"]
    assert at_u["volume_mm3"] == pytest.approx(at_1["volume_mm3"] * u**3, rel=1e-9)


@pytest.mark.parametrize("body", [NOSE, TAIL], ids=["nose", "tail"])
def test_oml_solid_mirror_symmetric(solid, body):
    """Each point of the solid's surface, mirrored in each of its planes, lies on the surface."""
    built = solid.build(net.control_net(body, 1.0))
    for plane in body.mirror_planes:
        assert solid.asymmetry_mm(built, list(plane.normal), 3) < 1e-6


@pytest.mark.parametrize("body", [NOSE, TAIL], ids=["nose", "tail"])
def test_oml_section_square_at_mirror_planes(solid, body):
    """Where the surface crosses a mirror plane its normal lies in the plane, so the section meets
    the plane square: the seam between the cell and its mirror image has no edge."""
    built = solid.build(net.control_net(body, 1.0))
    seams = solid.seam_angles(built)
    for plane in body.mirror_planes:
        n = np.array(plane.normal)
        on_plane = [s for s in seams if abs(n @ [s["x_mm"], s["y_mm"], s["z_mm"]]) < 1e-6]
        assert on_plane
        assert max(s["angle_deg"] for s in on_plane) < NO_EDGE_DEG


def test_oml_solid_flat_cap_planar(solid):
    """Today's nose and tail close each end with one planar face in that end station's plane."""
    for body in (NOSE, TAIL):
        s = solid.summary(solid.build(net.control_net(body, 1.0)))
        ends = [1000 * body.stations[0].x_m, 1000 * body.stations[-1].x_m]
        assert s["planar_faces"] == 2
        assert s["planar_face_x_mm"] == pytest.approx(ends, abs=1e-9)
        assert s["valid"] and s["closed"]


def test_oml_rounded_rectangle_corner_exact(solid):
    """The nose's aft station, a 100 mm square with 10 mm corners, is held exactly by the edges
    in its plane: every edge's curvature is 1 / 10 mm on a corner and 0 on a side."""
    built = solid.build(net.control_net(NOSE, 1.0))
    edges = solid.station_edge_curvatures(built, 1000 * NOSE.stations[-1].x_m)
    assert edges
    for curvatures in edges:
        k = curvatures[0]
        assert k == pytest.approx(0.0, abs=1e-9) or k == pytest.approx(0.1, rel=1e-9)
        assert max(curvatures) - min(curvatures) < 1e-9


def _volume_from_patches(body: od.Segment, copies: int) -> float:
    """The solid's volume in mm^3 from the divergence theorem on the exact patches, independent of
    FreeCAD: (1/3) times the flux of the position through the patches and the planar end faces."""
    nodes, weights = np.polynomial.legendre.leggauss(16)
    nodes, weights = (nodes + 1) / 2, weights / 2
    flux = 0.0
    for patch in loft.loft(body):
        for s, ws in zip(nodes, weights, strict=True):
            for f, wf in zip(nodes, weights, strict=True):
                ps, pf, *_ = _derivatives(patch, float(s), float(f))
                flux += ws * wf * float(loft.patch_point(patch, s, f) @ np.cross(ps, pf))
    end = body.stations[-1]
    area = end.section.width_m * end.section.height_m - (4 - math.pi) * 0.01**2
    return (abs(copies * flux) + end.x_m * area) / 3 * 1e9


def test_oml_point_span_solid_closes(solid):
    """A pointed nose and a blunt one, each a span from a point to a 100 mm square closed flat
    behind, close into valid solids whose volume is the exact patches' own."""
    for body in (_tip_body(30.0, 0.0, 0.1, 10.0), _tip_body(90.0, -1.0, 0.05, 0.0)):
        s = solid.summary(solid.build(net.control_net(body, 1.0)))
        assert s["valid"] and s["closed"]
        assert s["volume_mm3"] == pytest.approx(_volume_from_patches(body, 4), rel=1e-9)


def test_oml_solid_end_caps_exact(solid):
    """A body closed by a round cap ahead and a sharp one behind: each cap patch, built as a
    FreeCAD surface, is the construction's own (section 3.3 item 12), and the solid closes."""
    body = _body(
        _station(
            "s0",
            0.0,
            'type = "rounded_rectangle", width_m = 0.1, height_m = 0.06, corner_radius_m = 0.01',
            _controls("next"),
            'type = "round", length = 0.8',
        )
        + _station(
            "s1",
            0.1,
            'type = "rounded_rectangle", width_m = 0.1, height_m = 0.06, corner_radius_m = 0.01',
            _controls("previous"),
            'type = "sharp", strength = 0.3',
        ),
        "y0z0",
    )
    cn = net.control_net(body, 1.0)
    for end in (caps.FIRST_END, caps.LAST_END):
        for patch in caps.cell_cap_patches(body, end):
            surface_proxy = solid.surface((patch.poles * 1000).tolist(), patch.weights.tolist())
            for s in (0.0, 0.3, 0.7, 1.0):
                for f in (0.0, 0.5, 1.0):
                    got = np.array(list(surface_proxy.value(s, f)))
                    want = 1000 * loft.patch_point(patch, s, f)
                    assert np.linalg.norm(got - want) < 1e-9
    s = solid.summary(solid.build(cn))
    assert s["valid"] and s["closed"] and s["planar_faces"] == 0
    assert s["bound_box_mm"][0] == pytest.approx(-0.8 * 30.0, abs=1e-6)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (SQUARE, _keystone(0.4)),
        (SQUARE, _keystone(0.3)),
        (CIRCLE, _keystone(0.4)),
        (CIRCLE, _keystone(0.3)),
    ],
    ids=["square-k0.4", "square-k0.3", "circle-k0.4", "circle-k0.3"],
)
def test_oml_loft_no_edge_at_joints(solid, first, second):
    """Lofts with their controls along the axis, from the 100 mm square and from the 85 mm circle to
    keystoned rounded rectangles, built in FreeCAD: no edge anywhere between the ends (section 3.3
    item 4)."""
    body = _body(
        _station("a", 0.0, first, _controls("next"), 'type = "flat"')
        + _station("b", 0.1, second, _controls("previous"), 'type = "flat"')
    )
    built = solid.build(net.control_net(body, 1.0))
    inner = [s for s in solid.seam_angles(built) if 1e-6 < s["x_mm"] < 100.0 - 1e-6]
    assert inner
    assert max(s["angle_deg"] for s in inner) < NO_EDGE_DEG


@pytest.mark.parametrize("middle", [SQUARE, CIRCLE], ids=["rounded rectangle", "circle"])
@pytest.mark.parametrize("angle", [0.0, 0.2, -0.3])
def test_oml_loft_station_continuous_across_spans(solid, middle, angle):
    """A station between two spans with the same controls toward both is crossed without an edge
    (section 3.3 item 6), under each setting of its angle."""
    body = _body(
        _station("a", 0.0, SQUARE, _controls("next"), 'type = "flat"')
        + _station("m", 0.06, middle, "continuity = 1\n" + _controls("both", angle))
        + _station("b", 0.12, SQUARE, _controls("previous"), 'type = "flat"')
    )
    built = solid.build(net.control_net(body, 1.0))
    at_station = [s for s in solid.seam_angles(built) if abs(s["x_mm"] - 60.0) < 1e-6]
    assert at_station
    assert max(s["angle_deg"] for s in at_station) < NO_EDGE_DEG


def _station_curvature_per_mm(st: od.Station) -> float:
    """A station's section's largest curvature: a circle's, or a rounded rectangle's tightest
    corner's."""
    s = st.section
    if isinstance(s, od.Circle):
        return 2.0 / (1000 * s.diameter_m)
    return 1.0 / (1000 * min(s.corner_radius_m.values()))


def test_oml_no_curvature_overshoot(solid):
    """Today's nose, cut every 1 mm along its length: no section curves more tightly than the
    tighter of the two stations it lies between (oml.md section 3.4 item 5), within the 1e-4 of its
    value OpenCASCADE's section approximation allows (measured 1.8e-5)."""
    built = solid.build(net.control_net(NOSE, 1.0))
    stations = NOSE.stations
    for a, b in zip(stations, stations[1:], strict=False):
        limit = max(_station_curvature_per_mm(a), _station_curvature_per_mm(b))
        for x in np.arange(math.floor(1000 * a.x_m) + 1, 1000 * b.x_m, 1.0):
            assert solid.section_curvature_max(built, float(x)) <= limit * (1 + 1e-4)


# -------------------------------------------------------------------------------------- copies

#: Measured 2026-12-15 (cw44_fused_oml.csv): today's tail as a duct converging to the center
#: plane, fused with its XZ copy.
TAIL_DUCT_PAIR_MM3 = 870016.1


def _tail_duct(copies: od.Copies) -> od.Segment:
    """Today's tail with its first station 30 mm off the center plane and its last on it, no mirror
    planes, since the duct is not symmetric about y = 0 (cw44_fused_oml.csv)."""
    last = len(TAIL.stations) - 1
    stations = tuple(replace(s, y_m=0.030 * (1 - k / last)) for k, s in enumerate(TAIL.stations))
    return replace(TAIL, mirror_planes=(), stations=stations, copies=copies)


def test_oml_solid_converging_duct_with_copy_fused(solid):
    """The duct and its copy across y = 0 fuse into one valid solid, of twice the duct's volume
    less their overlap, exactly symmetric about the copy's plane (oml.md section 3.2; IP-OML-40)."""
    alone = solid.summary(solid.build(net.control_net(_tail_duct(od.NO_COPIES))))
    built = solid.build(net.control_net(_tail_duct(od.Copies(planes=((0.0, 1.0, 0.0),)))))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert s["volume_mm3"] == pytest.approx(TAIL_DUCT_PAIR_MM3, abs=0.1)
    assert alone["volume_mm3"] < s["volume_mm3"] < 2 * alone["volume_mm3"]
    assert solid.mirrored_difference_mm3(built, [0.0, 1.0, 0.0]) < 1e-6 * s["volume_mm3"]


def test_oml_solid_axial_copies_fused(solid):
    """Three copies about the x axis of a duct 20 mm off it fuse into one valid solid that each
    turn of 120 degrees maps onto itself."""
    duct = _tail_duct(od.Copies(axis=(1.0, 0.0, 0.0), axis_count=3))
    duct = replace(duct, stations=tuple(replace(s, y_m=0.020) for s in duct.stations))
    built = solid.build(net.control_net(duct))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert solid.turned_difference_mm3(built, [1.0, 0.0, 0.0], 120.0) < 1e-6 * s["volume_mm3"]


def test_oml_solid_copies_scale_about_origin(solid):
    """At U = 2 the duct pair is the pair at U = 1 scaled by 2 about the model's origin: eight times
    the volume."""
    duct = _tail_duct(od.Copies(planes=((0.0, 1.0, 0.0),)))
    two = solid.summary(solid.build(net.control_net(duct, 2.0)))
    assert two["volume_mm3"] == pytest.approx(8 * TAIL_DUCT_PAIR_MM3, rel=1e-6)


# ------------------------------------------------------------------------------------- segments

#: Measured 2026-12-15 (oml44_segments.csv): the round duct and its copy fused with the body of
#: revolution, and the body of revolution alone.
DUCTS_AND_BODY_MM3 = 1480059.5
BODY_OF_REVOLUTION_MM3 = 1083833.8


def _segments(copied: bool) -> od.Definition:
    """oml44_segments.csv's shape: a round duct, today's nose's 85 mm circle with its controls as a
    tube from x = 0 to 50 mm, its center from y = 30 mm to 20 mm, copied across y = 0 when
    `copied`; and a body of revolution, circles of 130, 120 and 60 mm at x = 40, 100 and 150 mm on
    the axis with the same controls and today's nose's three mirror planes, starting inside the
    duct's end."""
    circle, end = NOSE.stations[1], NOSE.stations[-1]
    a = replace(
        circle, name="a", x_m=0.0, y_m=0.030, continuity=0, closure=end.closure, points_along=None
    )
    b = replace(circle, name="b", x_m=0.050, y_m=0.020, continuity=0, closure=end.closure)
    copies = od.Copies(planes=((0.0, 1.0, 0.0),)) if copied else od.NO_COPIES
    duct = replace(NOSE, name="duct", mirror_planes=(), stations=(a, b), copies=copies)
    stations = []
    for k, (x, diameter) in enumerate(((0.040, 0.130), (0.100, 0.120), (0.150, 0.060))):
        last = k in (0, 2)
        stations.append(
            replace(
                circle,
                name=f"r{k}",
                x_m=x,
                section=od.Circle(diameter),
                continuity=0 if last else 2,
                closure=end.closure if last else od.OPEN,
                points_along=None if k == 0 else circle.points_along,
            )
        )
    body = replace(NOSE, name="body", stations=tuple(stations))
    return od.Definition("ducts", (duct, body), None)


def test_oml_solid_segments_fused(solid):
    """The duct, with its copy, and the body of revolution fuse into one valid solid of the measured
    volume (oml.md section 3.2; IP-OML-42)."""
    built = solid.build_definition(net.definition_nets(_segments(True)), "ducts")
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert s["volume_mm3"] == pytest.approx(DUCTS_AND_BODY_MM3, abs=0.1)
    assert solid.mirrored_difference_mm3(built, [0.0, 1.0, 0.0]) < 1e-6 * s["volume_mm3"]


def test_oml_solid_segments_fused_without_copy(solid):
    """Without the duct's copy the two segments still fuse into one valid solid, larger than the
    body of revolution and smaller than the pair with the copy."""
    s = solid.summary(solid.build_definition(net.definition_nets(_segments(False)), "ducts"))
    assert s["valid"] and s["closed"]
    assert BODY_OF_REVOLUTION_MM3 < s["volume_mm3"] < DUCTS_AND_BODY_MM3


def test_oml_solid_segments_that_do_not_meet_kept_apart(solid):
    """Segments with a gap between them are kept as one compound of two valid solids, each the
    segment built alone (oml.md section 3.2, OQ-DES-OML63; IP-OML-68)."""
    shape = _segments(False)
    duct, body = shape.segments
    apart = replace(body, stations=tuple(replace(s, x_m=s.x_m + 0.1) for s in body.stations))
    built = solid.build_definition(
        net.definition_nets(replace(shape, segments=(duct, apart))), "ducts"
    )
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 2
    alone = [solid.summary(solid.build(net.control_net(sg)))["volume_mm3"] for sg in (duct, apart)]
    assert s["volume_mm3"] == pytest.approx(sum(alone), rel=1e-9)


#: Measured 2026-12-16 (oml63_disjoint_bodies.csv): today's tail 60 mm off the center plane and its
#: XZ copy, which do not meet, kept as two solids.
TAIL_APART_PAIR_MM3 = 1186335.1


def test_oml_solid_copies_that_do_not_meet_kept_apart(solid):
    """Today's tail moved 60 mm off the center plane, clear of its copy across it, is kept with its
    copy as one compound of two valid solids, twice the body's volume (OQ-DES-OML63)."""
    stations = tuple(replace(st, y_m=0.060) for st in TAIL.stations)
    tail = replace(
        TAIL, mirror_planes=(), stations=stations, copies=od.Copies(planes=((0.0, 1.0, 0.0),))
    )
    built = solid.build(net.control_net(tail))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 2
    assert s["volume_mm3"] == pytest.approx(TAIL_APART_PAIR_MM3, abs=0.1)
    assert solid.mirrored_difference_mm3(built, [0.0, 1.0, 0.0]) < 1e-6 * s["volume_mm3"]


# ------------------------------------------------------------------------- round run of circles


def test_oml_solid_round_run_same_as_loft(solid):
    """The body of revolution built round, its outline revolved, is the solid its circles lofted all
    the way around make: the same volume, no symmetric difference, in far fewer faces (oml.md
    section 3.9; IP-OML-45; oml45_revolution.csv: 4 faces against 34)."""
    (_, body) = _segments(False).segments
    lofted = solid.build(net.control_net(body))
    built = solid.build(net.control_net(replace(body, round=True)))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert s["volume_mm3"] == pytest.approx(BODY_OF_REVOLUTION_MM3, abs=0.1)
    assert s["faces"] < solid.summary(lofted)["faces"]
    assert solid.difference_mm3(built, lofted) < 1e-6 * s["volume_mm3"]


#: oml45_reach.csv: a 100 mm sphere as a round run of 16 spans lies within this of the sphere.
SPHERE_REACH_MM = 0.0075


def _sphere(spans: int, inner: float, end: float) -> od.Segment:
    """A 50 mm radius sphere from x = 0 as a round run: points at the ends, circles between at
    equal steps of the angle about the center, each with the sphere's own slope, the strength
    `inner` at the circles and `end` at the points, no curvature (oml45_reach.csv)."""
    radius = 0.05
    stations = []
    for i in range(spans + 1):
        theta = math.pi * i / spans
        tip = i in (0, spans)
        c = od.SideControls(math.pi / 2 - theta, end if tip else inner, 0.0, 0.0)
        controls = {d: dict.fromkeys(od.Side, c) for d in od.Direction}
        if i == 0:
            controls[od.Direction.PREVIOUS] = dict.fromkeys(od.Side, od.UNSET)
        if i == spans:
            controls[od.Direction.NEXT] = dict.fromkeys(od.Side, od.UNSET)
        stations.append(
            od.Station(
                f"s{i}",
                radius * (1 - math.cos(theta)),
                0.0,
                0.0,
                0 if tip else 2,
                od.Point() if tip else od.Circle(2 * radius * math.sin(theta)),
                controls,
            )
        )
    return replace(NOSE, name="sphere", stations=tuple(stations), round=True)


def test_oml_solid_round_run_reaches_sphere(solid):
    """A 100 mm sphere's round run of 16 spans builds a valid solid whose surface lies within
    0.0075 mm of the sphere (oml45_reach.csv: 0.0074 mm)."""
    sphere = _sphere(16, 0.8125, 0.75)
    assert od.round_refusal(sphere.stations) is None
    built = solid.build(net.control_net(sphere))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    points = np.array(solid.surface_points(built, 24))
    distance = np.abs(np.linalg.norm(points - [50.0, 0.0, 0.0], axis=1) - 50.0)
    assert distance.max() < SPHERE_REACH_MM


@pytest.mark.parametrize("cap", [od.ClosureType.EDGE, od.ClosureType.SHARP, od.ClosureType.ROUND])
def test_oml_solid_capped_round_run_same_as_loft(solid, cap):
    """The body of revolution with a cap behind, built round, its loft revolved and its cap built
    from the cap's patches and fused to it, is the solid of the loft and cap sewn: the same volume
    and no symmetric difference (oml.md section 3.9, OQ-DES-OML65; IP-OML-66; oml65_round_caps.csv).
    The caps keep only the planes y = 0 and z = 0, so the body is given those."""
    (_, body) = _segments(False).segments
    planes = tuple(p for p in body.mirror_planes if p.normal in ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))
    closure = od.closure(cap, 1.0, 0.0, 0.5, False)
    stations = (*body.stations[:-1], replace(body.stations[-1], closure=closure))
    body = replace(body, stations=stations, mirror_planes=planes)
    lofted = solid.build(net.control_net(body))
    built = solid.build(net.control_net(replace(body, round=True)))
    s = solid.summary(built)
    assert s["valid"] and s["closed"] and s["solids"] == 1
    assert s["volume_mm3"] == pytest.approx(solid.summary(lofted)["volume_mm3"], rel=1e-8)
    assert s["faces"] < solid.summary(lofted)["faces"]
    assert solid.difference_mm3(built, lofted) < 1e-6 * s["volume_mm3"]


#: How far a point of a segment's solid, moved by its placement, may lie from the solid built
#: placed: a rigid motion of exact geometry, so rounding, in mm.
PLACED_SURFACE_MM = 1e-9


def test_oml_solid_placed_segments_move_rigidly(solid):
    """Each segment's solid is built where its placement puts it, its parent's composed with its
    own: the same volume, and every point of the unplaced solid, moved by the placement, on the
    placed one. The geometry moves, not the shape's location, which a `Part::Feature` would take
    over as its own placement (oml.md section 2.1, OQ-DES-OML64; IP-OML-69)."""
    from oml import placement as pl

    body = replace(NOSE, name="Body", location_m=(0.1, 0.02, -0.01), rotation_rad=(0.1, -0.2, 0.3))
    pod = replace(
        NOSE, name="Pod", location_m=(0.05, 0.03, 0.0), rotation_rad=(0.0, 0.0, 0.25), parent="Body"
    )
    definition = od.Definition("Pair", (body, pod), None)
    bare = solid.build(net.control_net(NOSE))
    bare_volume = solid.summary(bare)["volume_mm3"]
    points = np.array(solid.surface_points(bare, 4))
    for segment, n in zip(definition.segments, net.definition_nets(definition), strict=True):
        built = solid.build(n)
        assert built.Placement.isIdentity()
        assert solid.summary(built)["volume_mm3"] == pytest.approx(bare_volume, rel=1e-12)
        r, t = pl.placement(definition, segment)
        moved = points @ r.T + t * net.MM_PER_M
        assert max(solid.distances_to_solid_mm(built, moved.tolist())) < PLACED_SURFACE_MM


#: The frustum between the 100 mm and 80 mm squares 50 mm apart, in mm^3: h (A0 + A1 + sqrt(A0 A1)) / 3.
FRUSTUM_MM3 = 50.0 * (100.0**2 + 80.0**2 + 100.0 * 80.0) / 3.0


@pytest.mark.parametrize("angle", [math.radians(-5.0), STRAIGHT_TAPER_RAD], ids=["-5", "taper"])
def test_oml_loft_square_corner_shared_direction_closes(solid, angle):
    """A 100 mm square to an 80 mm square 50 mm on, both with square corners, every side at the
    same angle: one valid closed solid, every side its own flat wrap, and at the straight taper
    the exact frustum (oml.md section 3.3; oml59_square_corner.csv)."""
    body = square_corner_body((0.0, 0.0), angle, closed=True)
    assert square_corner_checks(body)["spread"] < 1e-9
    got = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert got["valid"] and got["closed"] and got["solids"] == 1
    if angle == STRAIGHT_TAPER_RAD:
        assert got["volume_mm3"] == pytest.approx(FRUSTUM_MM3, rel=1e-9)


@pytest.mark.parametrize("angle_deg", [-5.0, -10.0])
def test_oml_loft_square_to_rounded_corner_no_fold(solid, angle_deg):
    """A 100 mm square with square corners to an 80 mm square with 10 mm corners: one valid closed
    solid, and no corner patch runs back over itself, its direction around the body agreeing at
    every point along it with the rounded corner's (oml59_square_corner.csv)."""
    body = square_corner_body((0.0, 0.01), math.radians(angle_deg), closed=True)
    got = square_corner_checks(body)
    assert got["definition"] < 1e-15 and got["gap"] < 1e-15
    corners = [p for p in got["patches"] if got["span"].a.pieces[p.piece].is_corner]
    assert corners
    for p in corners:
        for s in np.linspace(0.01, 1.0, 50):
            for f in np.linspace(0.05, 0.95, 19):
                here = _derivatives(p, s, f)[1]
                far = _derivatives(p, 1.0, f)[1]
                assert here @ far > 0.0
    summary = solid.summary(solid.build(net.control_net(body, 1.0)))
    assert summary["valid"] and summary["closed"] and summary["solids"] == 1


#: A C0 station may crease; every other blank one is crossed without an edge.
CREASED_BLANK_BODIES = {"C0"}
#: How many of a body's spans, from its first, have square corners at both ends, where the sides
#: meet at an edge.
SQUARE_SPANS = {"square corners, one rounded end": 2, "square corners, top and bottom set": 1}
#: A square corner's edge turns about 90 degrees; anything above this is one.
SQUARE_EDGE_DEG = 60.0


@pytest.mark.parametrize("name", BLANK_BODIES)
def test_oml_solid_blank_controls_valid(solid, name):
    """Each kind of blank station builds as one valid closed solid, with no crease at a C1 or C2
    station nor along a joint (oml.md section 3.3; IP-OML-34)."""
    body = BLANK_BODIES[name]
    built = solid.build(net.control_net(body, 1.0))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    ends = [1e3 * body.stations[k].x_m for k in (0, -1)]
    inside = [1e3 * st.x_m for st in body.stations[1:-1]]
    squares = SQUARE_SPANS.get(name, 0)
    edges = 0
    for seam in solid.seam_angles(built):
        if min(abs(seam["x_mm"] - x) for x in ends) < 1e-3:
            continue
        if seam["angle_deg"] > SQUARE_EDGE_DEG and seam["x_mm"] < 1e3 * body.stations[squares].x_m:
            edges += 1
            continue
        if name in CREASED_BLANK_BODIES and min(abs(seam["x_mm"] - x) for x in inside) < 1e-3:
            continue
        assert seam["angle_deg"] < NO_EDGE_DEG
    assert edges == 4 * squares


def test_oml_solid_square_taper_blank(solid):
    """A 100 mm square to an 80 mm one 100 mm on, with square corners and every control blank, is
    the frustum: 100 (100^2 + 100 x 80 + 80^2) / 3 mm^3."""
    a, b = TAIL.stations
    section = replace(a.section, corner_radius_m=dict.fromkeys(od.Corner, 0.0))
    first = replace(blanked(a), section=replace(section, width_m=0.1, height_m=0.1))
    last = replace(blanked(b), z_m=a.z_m, section=replace(section, width_m=0.08, height_m=0.08))
    last = replace(last, x_m=a.x_m + 0.1)
    built = solid.build(net.control_net(replace(TAIL, stations=(first, last)), 1.0))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert s["volume_mm3"] == pytest.approx(100 * (100**2 + 100 * 80 + 80**2) / 3, rel=1e-12)


@pytest.mark.parametrize("cap", [od.ClosureType.FLAT, od.ClosureType.ROUND])
def test_oml_solid_round_run_with_blank_controls(solid, cap):
    """A round run whose controls are blank is solved round, every station of its run a circle: its
    outline revolved is the solid its circles lofted make, closed flat or capped (section 3.9)."""
    (_, body) = _segments(False).segments
    stations = [blanked(st) for st in body.stations]
    stations[-1] = replace(stations[-1], closure=od.closure(cap))
    # A cap joins top to bottom, so it is not symmetric about a diagonal plane (item 12).
    planes = tuple(p for p in body.mirror_planes if 0.0 in p.normal[1:])
    body = replace(body, stations=tuple(stations), mirror_planes=planes)
    assert od.round_refusal(body.stations) is None
    lofted = solid.build(net.control_net(body))
    built = solid.build(net.control_net(replace(body, round=True)))
    s = solid.summary(built)
    assert s["valid"] and s["closed"]
    assert solid.difference_mm3(built, lofted) < 1e-6 * s["volume_mm3"]
