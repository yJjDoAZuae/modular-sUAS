"""`cowl_interior.eroded_arc_exact`: a cell arc eroded point by point on its exact patches.

oml.md OQ-DES-OML25, alternative 6. `eroded_arc` hands a curve to OpenCASCADE's 2-D offset, which
refuses some curves depending on how they are represented: on the exact OML blank at `U` = 1 it
refuses the tail's first station, 0.0018 mm inside the forward end face, where the slice returns
one 10 mm corner arc as a degree-4 curve with 12 interior knots. This construction runs no offset
kernel. These tests pin what it must do:

- erode a section whose erosion is known in closed form to that closed form;
- refuse, by name, the two kinds of section it cannot erode exactly -- a hollow tighter than the
  wall and a corner -- rather than return a wrong wall;
- erode the tail's first station on the exact blank, with the wall in the plane equal to `t`.

Lengths cross the bridge in meters, as `eroded_arc_exact` takes and returns them; the synthetic
bodies are built in the kernel's millimeters, as every FreeCAD shape is.
"""

import contextlib
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "Fuselage" / "tools"))

from conftest import requires_freecad  # noqa: E402
from geometry_bridge.remote_errors import PreconditionFailed  # noqa: E402

pytestmark = requires_freecad

#: The wall thickness every cowl shell is built with, in meters.
WALL_M = 0.6e-3

#: How far a closed-form erosion may sit from the computed one, in meters: the Newton solve's own
#: tolerance is 1e-15 m, so this is rounding with a wide margin.
CLOSED_FORM_TOL_M = 1.0e-12

#: How far the wall measured in the plane may sit from `t` on the exact blank, in meters: the
#: scan of 670 stations measured 0.59998 to 0.60008 mm, the spread of its distance sampling.
WALL_SPREAD_M = 1.0e-7


def _literal_rows(params):
    """The plain-number rows of a `PARAMS` list, as `test_geometry_bridge_eroded_arc` reads them."""
    out = {}
    for alias, value in params:
        text = str(value).strip()
        if text.startswith("="):
            continue
        with contextlib.suppress(ValueError):
            out[alias] = float(text)
    return out


def _erode(ci, body, z_m):
    """The arc at `z_m` and its eroded points, through the construction's own route."""
    planes = ci.cell_boundary_planes(body)
    wires = ci._slice_wires(body, z_m)
    assert len(wires) == 1, f"z = {z_m * 1e3:.4f} mm sections into {len(wires)} loops"
    arc, p_start, p_end, flip = ci.open_arc(wires[0], planes)
    return arc, ci.eroded_arc_exact(body, arc, WALL_M, z_m, p_start, p_end, flip)


def _profile_prism(App, Part, radius_mm, dip_mm, dip_width_mm):
    """A "D" cell 10 mm long: a smooth arc over the cell plane y = 0, with a smooth dip at its top.

    The arc is x = R cos(phi), y = 0.8 R sin(phi) - d exp(-(x / w)^2), interpolated as one B-spline
    so the section has no corner; the dip's hollow has radius w^2 / (2 d) at its bottom.
    """
    pts = []
    for k in range(241):
        phi = math.pi * k / 240.0
        x = radius_mm * math.cos(phi)
        y = 0.8 * radius_mm * math.sin(phi) - dip_mm * math.exp(-((x / dip_width_mm) ** 2))
        pts.append(App.Vector(x, max(y, 0.0) if k in (0, 240) else y, -10.0))
    curve = Part.BSplineCurve()
    curve.interpolate(pts)
    wire = Part.Wire([curve.toShape(), Part.makeLine(pts[-1], pts[0])])
    return Part.Face(wire).extrude(App.Vector(0, 0, 10))


def test_cowl_exact_erosion_of_a_half_disc_is_the_concentric_arc(ci, App, Part):
    """A half disc of radius 20 mm erodes to the concentric arc of radius 19.4 mm, ends on y = 0."""
    disc = Part.makeCylinder(20.0, 10.0, App.Vector(0, 0, -10))
    body = disc.common(Part.makeBox(40.0, 20.0, 10.0, App.Vector(-20, 0, -10)))
    _arc, xy_m = _erode(ci, body, -5.0e-3)
    worst = max(abs(math.hypot(x, y) - (20.0e-3 - WALL_M)) for x, y in xy_m)
    assert worst < CLOSED_FORM_TOL_M, f"farthest point is {worst:.3e} m off the 19.4 mm arc"
    assert abs(xy_m[0][1]) < CLOSED_FORM_TOL_M and abs(xy_m[-1][1]) < CLOSED_FORM_TOL_M


def test_cowl_exact_erosion_of_a_gentle_hollow_is_accepted(ci, App, Part):
    """A smooth section whose hollow is far wider than the wall erodes without refusal."""
    body = _profile_prism(App, Part, radius_mm=10.0, dip_mm=0.05, dip_width_mm=3.0)  # radius 90 mm
    _arc, xy_m = _erode(ci, body, -5.0e-3)
    assert len(xy_m) >= 400


def test_cowl_exact_erosion_refuses_a_hollow_tighter_than_the_wall(ci, App, Part):
    """A smooth hollow of radius 0.1 mm, under the 0.6 mm wall, folds and is refused."""
    body = _profile_prism(App, Part, radius_mm=10.0, dip_mm=2.0, dip_width_mm=0.63)  # 0.0992 mm
    with pytest.raises(PreconditionFailed, match="folds back over itself"):
        _erode(ci, body, -5.0e-3)


def test_cowl_exact_erosion_refuses_a_corner(ci, App, Part):
    """A section with a 90-degree corner is refused: a point moved in from one side would lie
    nearer the other than the wall. A corner this sharp is caught as a fold, being the limit of a
    convex stretch tighter than the wall; a blunter one by the turn between neighbors."""
    body = Part.makeBox(20.0, 10.0, 10.0, App.Vector(-10, 0, -10))
    # The arc is handed over directly, in order, because `open_arc` cannot yet chain this section:
    # its slice starts mid-arc, which `_chain` does not handle until IP-OML-26.
    corners = [
        App.Vector(10, 0, -5),
        App.Vector(10, 10, -5),
        App.Vector(-10, 10, -5),
        App.Vector(-10, 0, -5),
    ]
    arc = Part.Wire([Part.makeLine(a, b) for a, b in zip(corners, corners[1:], strict=False)])
    plane = App.Vector(0, 1, 0)
    with pytest.raises(PreconditionFailed, match="folds back over itself|has a corner"):
        ci.eroded_arc_exact(body, arc, WALL_M, -5.0e-3, plane, plane, False)


def test_cowl_exact_erosion_refuses_a_blunt_corner(ci, App, Part):
    """A crease turning 10 degrees, too blunt to fold, is refused by its turn: the wall beside it
    would thin by 0.6 (1 - cos 10 deg) = 0.0091 mm, over the 0.005 mm allowed.

    A pointed arch: two arcs of radius 40 mm, each leaving the cell plane square and meeting the
    other at the top 5 degrees off level. The arc is 118.7 mm long, so the points are about
    0.125 mm apart, and a fold would need them nearer than 0.6 sin 10 deg = 0.104 mm.
    """
    r, half = 40.0, math.radians(5.0)
    c = r * math.sin(half)
    top = math.degrees(math.acos(c / r))
    right = Part.makeCircle(r, App.Vector(-c, 0, -10), App.Vector(0, 0, 1), 0.0, top)
    left = Part.makeCircle(r, App.Vector(c, 0, -10), App.Vector(0, 0, 1), 180.0 - top, 180.0)
    base = Part.makeLine(App.Vector(c - r, 0, -10), App.Vector(r - c, 0, -10))
    body = Part.Face(Part.Wire([base, right, left])).extrude(App.Vector(0, 0, 10))
    with pytest.raises(PreconditionFailed, match="has a corner"):
        _erode(ci, body, -5.0e-3)


@pytest.fixture
def exact_tail_body(fc):
    """The un-mirrored `tail` cell body at `U` = 1 on the exact OML blank.

    The exact solid is seeded as `OmlSurface`, which `cowl_tree.blank` then scales and pitches as it
    does the STEP blank; seeding it is all IP-OML-18 changes about the blank.
    """
    App = fc.module("FreeCAD")
    cowl_tree = fc.module("cowl_tree")
    oml_solid = fc.module("oml_solid")
    doc = App.newDocument("exact_tail_u1")
    solid = oml_solid.from_definition("tail")
    solid.scale(1.0 / cowl_tree.oml_blank.STEP_IMPORT_SCALE)
    doc.addObject("Part::Feature", "OmlSurface").Shape = solid
    # `cowl_tree.emit`'s steps written out: a function does not cross the bridge as an argument.
    params = cowl_tree.PARAMS_TAIL
    cowl_tree.C._SEEN.clear()
    fc.module("corner_common").build_sheet(doc, params, dict(_literal_rows(params), U=1.0))
    cowl_tree.tail_cowl(doc)
    doc.recompute()
    return cowl_tree.pieces(doc)[0].Shape


def test_cowl_exact_erosion_where_the_2d_offset_is_refused(exact_tail_body, ci, Part, App):
    """The tail's first station on the exact blank, which `makeOffset2D` refuses, erodes; the wall
    in the plane, from every tenth eroded point to the exterior arc, is `t`."""
    lo_m, _hi_m = ci.z_extent(exact_tail_body)
    z_m = lo_m + ci.END_INSET_M
    arc, xy_m = _erode(ci, exact_tail_body, z_m)
    walls = [
        arc.distToShape(Part.Vertex(App.Vector(x * 1e3, y * 1e3, z_m * 1e3)))[0] * 1e-3
        for x, y in xy_m[1:-1:10]
    ]
    assert min(walls) > WALL_M - WALL_SPREAD_M, f"wall {min(walls) * 1e3:.6f} mm"
    assert max(walls) < WALL_M + WALL_SPREAD_M, f"wall {max(walls) * 1e3:.6f} mm"
