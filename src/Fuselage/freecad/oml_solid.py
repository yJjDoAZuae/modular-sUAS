"""The OML solid in FreeCAD, built from the control net `oml.net.control_net` writes (oml.md
section 3; IP-OML-12, IP-OML-23).

Runs in FreeCAD's interpreter, through the geometry bridge or `freecadcmd`, and takes only plain
data: lists of numbers in mm. Each patch of the symmetry cell becomes a rational B-spline surface
holding the patch exactly, its poles and weights as given; the cell is repeated by each mirror
plane in turn; the faces are sewn; and each end that is not a point or a protruding cap is closed by
the planar face its free edges bound in that end's plane (section 3.3 item 11). A degenerate edge,
where a span from a point collapses, is OpenCASCADE's own and needs nothing here. A round run of
circles is instead its outline on one side of the axis, closed down to the axis and revolved a full
turn (section 3.9). The body's copies are then made from it, exactly, and fused with it (section
3.2). Pieces that do not all meet are kept together as one compound of separate solids (section
3.2, OQ-DES-OML63).
"""

import math
import sys
from pathlib import Path

import FreeCAD as App
import Part

#: Where the `oml` package lives. Its control net is pure Python and numpy, so FreeCAD's own
#: interpreter computes it when the solid is built without the geometry bridge, as a cowl build is.
#: Appended, never prepended, so nothing in it can shadow a module of this directory.
TOOLS_DIR = str(Path(__file__).resolve().parent.parent / "tools")

#: Where the OML definition files live: `nose.toml`, `tail.toml`.
OML_DIR = Path(__file__).resolve().parent.parent / "oml"

#: How close a free edge must lie to an end's plane x = constant to belong to it, in mm: far above
#: the patches' rounding, far below any station spacing.
END_PLANE_TOL_MM = 1e-6

#: A whole turn, in FreeCAD's degrees: `Shape.rotate` takes its angle in degrees.
FULL_TURN_DEG = 360.0

#: The direction a round segment is revolved about: its axis runs along x (oml.md section 3.9).
REVOLUTION_AXIS = (1.0, 0.0, 0.0)

#: The radius of the sphere an ellipsoid is scaled from. It is 1, so that the scaling matrix's
#: diagonal is the ellipsoid's three radii as they stand.
UNIT_SPHERE_RADIUS = 1.0
#: Where along each parameter of each face a fused body is sampled to check that the result holds it,
#: off the middle, where faces meet least often, and how far outside the result is still on it, in
#: mm: far above the Boolean's own tolerance, far below any body.
UNION_SAMPLES = (0.13, 0.47, 0.81)
UNION_TOL_MM = 1e-2
#: A face's point is at a pole when the sine of the angle between its parameter derivatives is at
#: most this, or one of them vanishes; at a pole they are parallel to rounding.
POLE_SINE = 1e-9


def surface(poles, weights):
    """One patch as an exact rational B-spline surface: a single Bezier span in each direction."""
    nu = len(poles) - 1
    nv = len(poles[0]) - 1
    s = Part.BSplineSurface()
    s.buildFromPolesMultsKnots(
        [[App.Vector(*p) for p in row] for row in poles],
        [nu + 1, nu + 1],
        [nv + 1, nv + 1],
        [0.0, 1.0],
        [0.0, 1.0],
        False,
        False,
        nu,
        nv,
        weights,
    )
    return s


def spline(s):
    """A fitted surface (oml.md section 3.5): a B-spline surface of many pieces, as given."""
    (u, v), (mu, mv) = s["knots"], s["repeats"]
    out = Part.BSplineSurface()
    poles = [[App.Vector(*p) for p in row] for row in s["poles"]]
    out.buildFromPolesMultsKnots(
        poles, mu, mv, u, v, False, False, mu[0] - 1, mv[0] - 1, s["weights"]
    )
    return out


def face(p):
    """One of the net's patches as a face: a single Bezier span each way, or, where it has knots,
    the patches of one piece of a section joined."""
    return (spline(p) if "knots" in p else surface(p["poles"], p["weights"])).toShape()


def curve(c):
    """One curve of a round segment's outline as an exact rational B-spline: a single Bezier span,
    or, where it has knots, the spans of one fitted quarter joined."""
    n = len(c["poles"])
    knots, repeats = c.get("knots", [0.0, 1.0]), c.get("repeats", [n, n])
    out = Part.BSplineCurve()
    out.buildFromPolesMultsKnots(
        [App.Vector(*p) for p in c["poles"]], repeats, knots, False, repeats[0] - 1, c["weights"]
    )
    return out


def revolved(net):
    """A round segment's own solid (oml.md section 3.9): its outline, closed at each end by a line
    down to the axis where it does not already end there and by the axis between the ends, bounds a
    face in the plane through the axis, which is revolved a full turn about the axis. The surface
    is the loft's own; an end line sweeps out the planar face that closes that end. An end cap,
    not round about the axis in general, is built from its patches, closed by the disc at its rim
    and fused to the revolved loft (OQ-DES-OML65). Raises ValueError, naming the body, where the
    result is not one valid solid."""
    y, z = net["round"]["axis_mm"]
    edges = [curve(c).toShape() for c in net["round"]["outline"]]
    start = edges[0].valueAt(edges[0].FirstParameter)
    end = edges[-1].valueAt(edges[-1].LastParameter)
    first, last = App.Vector(start.x, y, z), App.Vector(end.x, y, z)
    # A flow-through section is closed on itself, off the axis, and sweeps out a ring.
    if not net["round"].get("ring", False):
        for a, b in ((first, start), (end, last), (last, first)):
            if (a - b).Length > END_PLANE_TOL_MM:
                edges.append(Part.makeLine(a, b))
    face = Part.Face(Part.Wire(Part.__sortEdges__(edges)))
    shape = face.revolve(App.Vector(0, y, z), App.Vector(*REVOLUTION_AXIS), FULL_TURN_DEG)
    solid = _one_solid(shape, net["name"], "revolving its outline")
    if solid.Volume < 0:
        solid.reverse()
    caps = [_cap_solid(cap, net) for cap in net["round"]["caps"]]
    if caps:
        solid = _one_solid(solid.fuse(caps).removeSplitter(), net["name"], "fusing its caps")
    return solid


def ellipsoid(net):
    """An ellipsoid's own solid (oml.md section 3.11): a unit sphere scaled by its three radii
    along x, y and z and moved so that it runs from x = 0 to twice its x radius, as OpenVSP's does.
    A sphere is a rational surface and an affine map keeps it rational with the same weights, so
    the result is exact: one rational B-spline face whose points meet the ellipsoid's equation to
    8.9e-16 of the radius (oml49_openvsp_components.csv). Raises ValueError, naming the body, where
    the result is not one valid solid."""
    a, b, c = net["ellipsoid"]["radii_mm"]
    m = App.Matrix()
    m.A11, m.A22, m.A33, m.A14 = a, b, c, a
    shape = Part.makeSphere(UNIT_SPHERE_RADIUS).transformGeometry(m)
    solid = _one_solid(shape, net["name"], "scaling a sphere by its radii")
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _cap_solid(cap, net):
    """One end cap of a round segment as a solid: its cell's patches repeated by the mirror planes,
    sewn, and closed by the planar face its free edges bound in the end's plane."""
    faces = [face(p) for p in cap["patches"]]
    shape = Part.Compound(faces)
    for n in net["mirror_normals"]:
        shape = Part.Compound([shape, shape.mirror(App.Vector(), App.Vector(*n))])
    shell = Part.Shell(shape.Faces)
    shell.sewShape()
    shell = Part.Shell(shell.Faces)
    rim = [e for e in _free_edges(shell) if _on_plane(e, cap["x_mm"])]
    if not rim:
        raise ValueError(f"{net['name']}: no rim at the cap's end x = {cap['x_mm']} mm to close")
    closed = Part.Shell(shell.Faces + [Part.Face(Part.Wire(Part.__sortEdges__(rim)))])
    closed.sewShape()
    solid = Part.Solid(Part.Shell(closed.Faces))
    if solid.Volume < 0:
        solid.reverse()
    if not solid.isValid():
        raise ValueError(f"{net['name']}: the cap at x = {cap['x_mm']} mm is not a valid solid")
    return solid


def _free_edges(shape):
    return [
        e
        for e in shape.Edges
        if not e.Degenerated and len(shape.ancestorsOfType(e, Part.Face)) == 1
    ]


def _on_plane(edge, x_mm):
    """Whether the edge lies in the plane across the body at `x_mm`."""
    return _in_plane(edge, App.Vector(x_mm, 0, 0), App.Vector(1, 0, 0))


def _in_plane(edge, point, normal):
    points = [v.Point for v in edge.Vertexes] + [
        edge.valueAt(edge.FirstParameter * 0.5 + edge.LastParameter * 0.5)
    ]
    return all(abs((p - point).dot(normal)) < END_PLANE_TOL_MM for p in points)


def _in(edges, point, normal):
    return [e for e in edges if _in_plane(e, point, normal)]


def _rim(edges, point):
    """The edges as one wire, with how far its middle lies from the point."""
    wire = Part.Wire(edges)
    return (wire.BoundBox.Center - point).Length, wire


def body_faces(net):
    """The cell's faces, repeated by each mirror plane in turn into the whole body's. A Cobra's
    fitted surfaces are the whole body's already."""
    if net["splines"]:
        return [spline(s).toShape() for s in net["splines"]]
    faces = [face(p) for p in net["patches"]]
    shape = Part.Compound(faces)
    for n in net["mirror_normals"]:
        shape = Part.Compound([shape, shape.mirror(App.Vector(), App.Vector(*n))])
    return shape.Faces


def _one_solid(shape, name, what):
    """The one valid solid a Boolean gave. Raises ValueError, naming the body, otherwise."""
    if len(shape.Solids) != 1:
        raise ValueError(f"{name}: {what} gave {len(shape.Solids)} solids, not one")
    solid = shape.Solids[0]
    if not solid.isValid():
        raise ValueError(f"{name}: {what} gave a solid that is not valid")
    return solid


def _fused(shape, name, what):
    """The valid solids a Boolean union gave: the one solid, or, where the pieces do not all meet,
    a compound of the separate solids, each fused from the pieces that overlap (oml.md section 3.2,
    OQ-DES-OML63). Raises ValueError, naming the body, where it gave no solid or one that is not
    valid."""
    solids = shape.Solids
    if not solids:
        raise ValueError(f"{name}: {what} gave no solid")
    for solid in solids:
        if not solid.isValid():
            raise ValueError(f"{name}: {what} gave a solid that is not valid")
    return solids[0] if len(solids) == 1 else Part.Compound(solids)


def _holds(shape, point):
    """Whether a point is inside one of the shape's solids or on its surface. FreeCAD's `isInside`
    alone calls some points of a surface outside at every tolerance: 4 of 432 on the fused duct and
    body of revolution, 4e-15 mm from it (measured 2026-12-18). So the distance decides there."""
    if any(s.isInside(point, UNION_TOL_MM, True) for s in shape.Solids):
        return True
    return Part.Vertex(point).distToShape(Part.Compound(shape.Shells))[0] <= UNION_TOL_MM


def _union(bodies, name, what):
    """The bodies fused, faces on one surface merged, and checked to hold every one of them.

    OpenCASCADE's Boolean can return a valid solid that has lost a body where two bodies' faces lie
    nearly on each other: a slewed duct 40 mm off a plane fused with its image across it came back
    as the one duct, with no error (measured 2026-12-18). So each body's own surface is sampled,
    and a point of it outside the result raises ValueError, naming the body."""
    if len(bodies) == 1:
        return bodies[0]
    out = _fused(bodies[0].fuse(bodies[1:]).removeSplitter(), name, what)
    for i, body in enumerate(bodies):
        for face in body.Faces:
            u0, u1, v0, v1 = face.ParameterRange
            for a in UNION_SAMPLES:
                for b in UNION_SAMPLES:
                    p = face.valueAt(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b)
                    # A planar face's parameter rectangle reaches past its edges.
                    if not body.isInside(p, UNION_TOL_MM, True):
                        continue
                    if not _holds(out, p):
                        raise ValueError(
                            f"{name}: {what} lost part of body {i + 1} of {len(bodies)}: its point "
                            f"({p.x:.3f}, {p.y:.3f}, {p.z:.3f}) mm is outside the result"
                        )
    return out


def _with_image(solid, normal, name):
    """The solid fused with its image in the plane through the origin with unit `normal`, one of the
    coordinate axes.

    The union's half on one side of the plane is the solid's half there with the image of its other
    half, and the whole is that half and its image, which share a planar face. Fusing the whole
    solid with its whole image gives the same body where it works, but their faces lie on nearly the
    same surface wherever the solid is nearly symmetric, and the Boolean then fails: on 5 of 18
    slewed ducts, once with no error, against 3 this way, which `_union` refuses (measured
    2026-12-18, oml84_copy_fusing.csv)."""
    n = App.Vector(*normal)
    reach = 2 * max(App.Vector(*c).Length for c in _corners(solid.BoundBox))
    corner = App.Vector(*(0.0 if abs(c) > 0.5 else -reach for c in normal))
    half_space = Part.makeBox(*(reach if abs(c) > 0.5 else 2 * reach for c in normal), corner)
    near, far = solid.common(half_space), solid.cut(half_space)
    image = far.mirror(App.Vector(), n)
    what = "fusing its copies"
    half = _union([s for side in (near, image) for s in side.Solids], name, what)
    return _union([*half.Solids, *half.mirror(App.Vector(), n).Solids], name, what)


def _corners(box):
    return [
        (x, y, z)
        for x in (box.XMin, box.XMax)
        for y in (box.YMin, box.YMax)
        for z in (box.ZMin, box.ZMax)
    ]


def _surface(solid):
    """The OML's whole surface as one shape: its shell, or a compound of its shells where it is a
    compound of separate solids."""
    shells = solid.Shells
    return shells[0] if len(shells) == 1 else Part.Compound(shells)


def with_copies(solid, copies, name):
    """The body fused with its copies (oml.md section 3.2): reflected in every combination of the
    planes, then each of those rotated about the axis to `axis_count` evenly spaced places, all
    about the model's origin. Each copy is the finished body moved exactly, never rebuilt; the
    fused surface meets a copy's plane along a crease where the body crosses it."""
    for n in copies["planes"]:
        solid = _with_image(solid, n, name)
    bodies = list(solid.Solids)
    if copies["axis"] is not None:
        axis = App.Vector(*copies["axis"])
        count = copies["axis_count"]
        turned = []
        for k in range(1, count):
            for b in bodies:
                c = b.copy()
                c.rotate(App.Vector(), axis, FULL_TURN_DEG * k / count)
                turned.append(c)
        return _union(bodies + turned, name, "fusing its copies")
    return solid


def placed(solid, placement):
    """The solid moved to where its segment sits in the model (oml.md section 2.1): turned by the
    placement's rotation matrix about the origin, then moved by its translation, in mm. A rigid
    motion, so the geometry stays exact and planes stay planes.

    **The geometry is moved, not the shape's location.** A shape moved by its location alone
    carries the move as its `Placement`, which a `Part::Feature` given the shape takes over as its
    own; the cowl's blank then sets that placement from its sheet and the move is lost, leaving
    today's tail 150 mm off the cutting tools with its size and volume unchanged (measured
    2026-12-16, every tail cowl test failing)."""
    if placement is None:
        return solid
    r, t = placement["matrix"], placement["translation_mm"]
    m = App.Matrix()
    for i in range(3):
        for j in range(3):
            setattr(m, f"A{i + 1}{j + 1}", r[i][j])
        setattr(m, f"A{i + 1}4", t[i])
    return solid.transformed(m, True)


def build(net):
    """The segment's solid, placed, with its copies, from its control net: a compound of separate solids
    where the copies do not all meet it. Raises ValueError, naming the body, where the faces do not
    close into a valid solid or the copies fuse into one that is not valid."""
    return with_copies(placed(body(net), net["placement"]), net["copies"], net["name"])


def build_definition(nets, name):
    """The whole OML from its segments' control nets: each segment built with its copies, then all
    fused, faces on one surface merged (oml.md section 3.2). Segments may overlap, and where they
    meet the surface has a crease; segments that do not all meet are kept as one compound of
    separate solids (OQ-DES-OML63). Raises ValueError, naming the definition, where a solid is not
    valid."""
    solids = [build(n) for n in nets]
    if len(solids) == 1:
        return solids[0]
    return _union([s for solid in solids for s in solid.Solids], name, "fusing its segments")


def body(net):
    """The segment's own solid, without its copies, from its control net: revolved for a round
    segment, else its faces sewn and closed. Raises ValueError, naming the body, where the faces do
    not close into a valid solid."""
    if net["ellipsoid"] is not None:
        return ellipsoid(net)
    if net["round"] is not None:
        return revolved(net)
    shell = Part.Shell(body_faces(net))
    shell.sewShape()
    shell = Part.Shell(shell.Faces)
    caps = []
    open_edges = _free_edges(shell)
    for end in net["flat_ends"]:
        point, normal = App.Vector(*end["point"]), App.Vector(*end["normal"])
        rims = [_rim(edges, point) for edges in Part.sortEdges(_in(open_edges, point, normal))]
        if not rims:
            at = ", ".join(f"{c:.6g}" for c in end["point"])
            raise ValueError(f"{net['name']}: no free edges at the end at ({at}) mm to close")
        # A stack can turn back so that both its ends lie in one plane.
        caps.append(Part.Face(min(rims, key=lambda r: r[0])[1]))
    closed = Part.Shell(shell.Faces + caps)
    closed.sewShape()
    closed = Part.Shell(closed.Faces)
    solid = Part.Solid(closed)
    if solid.Volume < 0:
        solid.reverse()
    if not closed.isClosed():
        raise ValueError(
            f"{net['name']}: the faces do not close; {len(_free_edges(closed))} free edges"
        )
    if not solid.isValid():
        raise ValueError(f"{net['name']}: the solid is not valid")
    return solid


def _read(name):
    if TOOLS_DIR not in sys.path:
        sys.path.append(TOOLS_DIR)
    from oml import definition

    return definition.read(OML_DIR / (name + ".toml"))


def from_definition(name, u=1.0):
    """The OML solid of definition file `oml/<name>.toml` at unit size `u`, in mm, its control net
    computed in this interpreter (oml.md section 3; IP-OML-18)."""
    from oml import net

    source = _read(name)
    return build_definition(net.definition_nets(source, u), source.name)


def unfused_from_definition(name, u=1.0):
    """As `from_definition`, for a definition of one segment without copies only, which is all the
    cowls are cut from (`oml.net.cowl_segment`; cowl.md OQ-DES-CW44)."""
    from oml import net, placement

    source = _read(name)
    segment = net.cowl_segment(source)
    return build(net.control_net(segment, u, placement.placement(source, segment)))


#: How many of Gauss's points each piece of a surface takes for its volume in a direction that has at
#: least MANY_PIECES of them, and in one that has fewer. A whole body's length or a quarter of its
#: section in one piece is a polynomial of degree 25 at most, whose volume four points miss by 7e-5.
FEW_POINTS, MANY_POINTS, MANY_PIECES = 4, 16, 40


def _gauss(n):
    """Gauss's points and weights over -1 to 1: the roots of Legendre's polynomial of degree n."""
    out = []
    for i in range(n):
        x = math.cos(math.pi * (i + 0.75) / (n + 0.5))
        for _ in range(20):
            low, value = 1.0, x
            for k in range(2, n + 1):
                low, value = value, ((2 * k - 1) * x * value - (k - 1) * low) / k
            slope = n * (x * value - low) / (x * x - 1.0)
            x -= value / slope
        out.append((x, 2.0 / ((1.0 - x * x) * slope * slope)))
    return out


GAUSS = {n: _gauss(n) for n in (FEW_POINTS, MANY_POINTS)}
#: How many knots along a surface there are past which FreeCAD's own volume is not used.
FEW_KNOTS = 10
#: The distance from a mesh to a solid's surface, over the solid's length, in the volume of a solid
#: whose fitted surfaces a cut or a union has trimmed. The volume comes out some 2e-4 of itself low.
#: At a tenth of this the mesh of one Cobra took more than 4 GB.
MESH_SHARE = 1e-4


def _fitted(face):
    """Whether FreeCAD's own volume takes too few points on this face."""
    surface = face.Surface
    if surface.TypeId == "Part::GeomSurfaceOfRevolution":
        # a joined outline's: up to 6e-4 off with two pieces or more
        curve = surface.BasisCurve
        return curve.TypeId == "Part::GeomBSplineCurve" and curve.NbKnots > 2
    if surface.TypeId != "Part::GeomBSplineSurface":
        return False
    return max(surface.NbUKnots, surface.NbVKnots) > FEW_KNOTS


def _knots(face):
    """Where a whole face's pieces end, each way, or None where the face is not one of those that are
    integrated piece by piece, or is trimmed."""
    surface, ends = face.Surface, face.ParameterRange
    if len(face.Edges) > 4:
        return None
    if surface.TypeId == "Part::GeomBSplineSurface":
        whole = tuple(ends) == tuple(surface.bounds())
        return (surface.getUKnots(), surface.getVKnots()) if whole else None
    if surface.TypeId != "Part::GeomSurfaceOfRevolution":
        return None
    curve = surface.BasisCurve
    if curve.TypeId != "Part::GeomBSplineCurve" or (curve.FirstParameter, curve.LastParameter) != (
        ends[2],
        ends[3],
    ):
        return None
    quarters = [ends[0] + (ends[1] - ends[0]) * k / 4.0 for k in range(5)]
    return quarters, curve.getKnots()


def _pieces(knots):
    """Gauss's points in each piece between two knots, with their weights."""
    points = GAUSS[FEW_POINTS if len(knots) > MANY_PIECES else MANY_POINTS]
    return [
        ((a + b + (b - a) * x) / 2.0, (b - a) / 2.0 * w)
        for a, b in zip(knots[:-1], knots[1:], strict=True)
        for x, w in points
    ]


def _swept(face):
    """A whole face's volume to the origin, in mm3, and its area, in mm2, by Gauss's points in each
    piece between two knots."""
    surface, volume, area = face.Surface, 0.0, 0.0
    u_knots, v_knots = _knots(face)
    across_body = _pieces(v_knots)
    for u, wu in _pieces(u_knots):
        for v, wv in across_body:
            normal = surface.getDN(u, v, 1, 0).cross(surface.getDN(u, v, 0, 1))
            volume += wu * wv * surface.value(u, v).dot(normal)
            area += wu * wv * normal.Length
    return (-volume if face.Orientation == "Reversed" else volume) / 3.0, area


def _flat(face):
    """The same two of a flat end from its rim: the area swept by the line from its center to each
    edge, which goes one way around it, as it does on a convex section and on a star."""
    inside, area = face.CenterOfMass, 0.0
    for edge in face.Edges:
        curve, swept = edge.Curve, App.Vector()
        ends = edge.ParameterRange
        inner = curve.getKnots() if curve.TypeId == "Part::GeomBSplineCurve" else []
        knots = [ends[0], *(k for k in inner if ends[0] < k < ends[1]), ends[1]]
        for at, weight in _pieces(knots):
            swept += (edge.valueAt(at) - inside).cross(edge.derivative1At(at)) * weight
        area += swept.Length / 2.0
    return inside.dot(face.normalAt(0, 0)) * area / 3.0, area


def volume_and_area(solid):
    """The solid's volume, in mm3, and area, in mm2. FreeCAD's own take too few points over a surface
    of many pieces: for a Cobra's, the volume is up to 1.3 % off and an area 0.03 %. So a body with
    fitted faces is integrated piece by piece here."""
    if not any(_fitted(f) for f in solid.Faces):
        return solid.Volume, solid.Area
    # a face of few pieces along, such as a straight aft body's, is integrated with the rest
    planes = [f for f in solid.Faces if f.Surface.TypeId == "Part::GeomPlane"]
    curved = [f for f in solid.Faces if f.Surface.TypeId != "Part::GeomPlane"]
    if any(_knots(f) is None for f in curved) or any(len(f.Wires) > 1 for f in planes):
        points, triangles = solid.tessellate(MESH_SHARE * solid.BoundBox.DiagonalLength)
        corners = [[points[i] for i in triangle] for triangle in triangles]
        return (
            sum(a.dot(b.cross(c)) for a, b, c in corners) / 6.0,
            sum((b - a).cross(c - a).Length for a, b, c in corners) / 2.0,
        )
    parts = [_swept(f) for f in curved] + [_flat(f) for f in planes]
    return sum(volume for volume, _area in parts), sum(area for _volume, area in parts)


def summary(solid):
    """What a test asks of the solid, as plain data."""
    # The default bounding box encloses each B-spline's poles, not the surface: the optimal one,
    # computed from the surface, is the body's own extent.
    box = solid.optimalBoundingBox(False, False)
    planar = [f for f in solid.Faces if f.Surface.TypeId == "Part::GeomPlane"]
    volume_mm3, area_mm2 = volume_and_area(solid)
    return {
        "valid": solid.isValid(),
        "closed": bool(solid.Shells) and all(shell.isClosed() for shell in solid.Shells),
        "solids": len(solid.Solids),
        "faces": len(solid.Faces),
        "planar_faces": len(planar),
        "planar_face_x_mm": sorted(f.CenterOfMass.x for f in planar),
        "volume_mm3": volume_mm3,
        "area_mm2": area_mm2,
        "bound_box_mm": [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax],
    }


def asymmetry_mm(solid, normal, samples=12):
    """The largest distance from a point of the solid's surface, mirrored in the plane through the
    origin with unit `normal`, back to the solid's surface, over a grid on every lofted face."""
    n = App.Vector(*normal)
    worst = 0.0
    for face in solid.Faces:
        # A planar end face's parameter range is a rectangle reaching past its rounded corners,
        # off the solid; its boundary is the B-spline faces' own edges, sampled with them.
        if face.Surface.TypeId == "Part::GeomPlane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(samples + 1):
            for j in range(samples + 1):
                p = face.valueAt(u0 + (u1 - u0) * i / samples, v0 + (v1 - v0) * j / samples)
                image = p - n * (2 * p.dot(n))
                worst = max(worst, _surface(solid).distToShape(Part.Vertex(image))[0])
    return worst


def seam_angles(solid, samples=9):
    """For every edge two faces share, the largest angle between their surface normals along it, in
    degrees, with the edge's midpoint: an edge of the solid is where this is not zero."""
    out = []
    shell = _surface(solid)
    for edge in shell.Edges:
        if edge.Degenerated:
            continue
        faces = shell.ancestorsOfType(edge, Part.Face)
        if len(faces) != 2:
            continue
        worst = 0.0
        for k in range(samples):
            t = (
                edge.FirstParameter
                + (edge.LastParameter - edge.FirstParameter) * (k + 0.5) / samples
            )
            p = edge.valueAt(t)
            normals = []
            for face in faces:
                u, v = face.Surface.parameter(p)
                n = face.normalAt(u, v)
                normals.append(n)
            c = max(-1.0, min(1.0, normals[0].dot(normals[1])))
            worst = max(worst, math.degrees(math.acos(abs(c))))
        mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        out.append({"x_mm": mid.x, "y_mm": mid.y, "z_mm": mid.z, "angle_deg": worst})
    return out


def station_edge_curvatures(solid, x_mm, samples=11):
    """The curvature of every edge of the solid lying in the plane x = x_mm, in 1/mm, sampled along
    each: a station's own section, held exactly by the patches' boundaries."""
    out = []
    for edge in solid.Edges:
        if edge.Degenerated or not _on_plane(edge, x_mm):
            continue
        out.append(
            [
                edge.curvatureAt(
                    edge.FirstParameter
                    + (edge.LastParameter - edge.FirstParameter) * k / (samples - 1)
                )
                for k in range(samples)
            ]
        )
    return out


def face_point(solid, face_index, u, v):
    face = solid.Faces[face_index]
    return list(face.Surface.value(u, v))


def section_curvature_max(solid, x_mm, samples=200):
    """The largest curvature, in 1/mm, of the solid's section by the plane x = x_mm, sampled along
    each of the section's edges, as OpenCASCADE computes the section."""
    worst = 0.0
    edges = [e for wire in solid.slice(App.Vector(1, 0, 0), x_mm) for e in wire.Edges]
    if not edges:
        raise ValueError(f"the plane x = {x_mm} mm does not cut the solid")
    for edge in edges:
        for k in range(samples + 1):
            t = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k / samples
            worst = max(worst, edge.curvatureAt(t))
    return worst


def distances_to_patches_mm(patches, points):
    """The distance from each point to the nearest of the patches' surfaces, in mm, by
    OpenCASCADE's exact point-to-shape distance."""
    shape = Part.Compound([face(p) for p in patches])
    return [shape.distToShape(Part.Vertex(App.Vector(*q)))[0] for q in points]


def nearest_normals(solid, points):
    """For each point (in mm), the solid's unit surface normals at the point of its surface nearest
    it, by OpenCASCADE's exact point-to-shape distance: one normal inside a face, and the normal of
    every face meeting there where the nearest point is on an edge or a vertex. A crease, such as
    the edge between a side and a flat end, has every normal between its faces', so the
    equivalence check takes the angle to the nearest of them."""
    shell = _surface(solid)
    out = []
    for q in points:
        _, pairs, infos = shell.distToShape(Part.Vertex(App.Vector(*q)))
        kind, index, param = infos[0][0], infos[0][1], infos[0][2]
        if kind == "Face":
            u, v = param
            out.append([list(shell.Faces[index].normalAt(u, v))])
            continue
        sub = shell.Edges[index] if kind == "Edge" else shell.Vertexes[index]
        normals = []
        for face in shell.ancestorsOfType(sub, Part.Face):
            u, v = face.Surface.parameter(pairs[0][0])
            normals.append(list(face.normalAt(u, v)))
        out.append(normals)
    return out


#: Two faces whose normals differ by more than this where they meet make a crease, in radians; those
#: of a smooth surface divided into patches agree far more closely.
CREASE_RAD = 0.01


def crease_normals(solid, points, near_mm):
    """For each point (in mm), the unit normals of the faces meeting at every crease of the solid
    within `near_mm` of it, taken at the crease's nearest point; none where no crease is so near.
    Another surface whose crease lies beside this one's has points past this crease that still face
    the way they did before it, so their normal has to be held against both faces'."""
    shell = _surface(solid)
    creases = []
    for edge in shell.Edges:
        faces = shell.ancestorsOfType(edge, Part.Face)
        if len(faces) != 2 or edge.Length == 0.0:
            continue
        lo, hi = edge.ParameterRange
        at = edge.valueAt((lo + hi) / 2)
        a, b = (f.normalAt(*f.Surface.parameter(at)) for f in faces)
        if abs(a.dot(b)) < math.cos(CREASE_RAD):
            creases.append((edge, faces))
    out = []
    for q in points:
        vertex, normals = Part.Vertex(App.Vector(*q)), []
        for edge, faces in creases:
            distance, pairs, _ = edge.distToShape(vertex)
            if distance <= near_mm:
                at = pairs[0][0]
                normals += [list(f.normalAt(*f.Surface.parameter(at))) for f in faces]
        out.append(normals)
    return out


def distances_to_solid_mm(solid, points):
    """The distance from each point to the solid's surface, in mm, by OpenCASCADE's exact
    point-to-shape distance."""
    shell = _surface(solid)
    return [shell.distToShape(Part.Vertex(App.Vector(*q)))[0] for q in points]


def turned_difference_mm3(solid, axis, angle_deg):
    """The volume of the symmetric difference between the solid and itself turned by `angle_deg`
    about `axis` through the origin, in mm^3: zero where the turn is a symmetry of the solid."""
    image = solid.copy()
    image.rotate(App.Vector(), App.Vector(*axis), angle_deg)
    return solid.cut(image).Volume + image.cut(solid).Volume


def mirrored_difference_mm3(solid, normal):
    """The volume of the symmetric difference between the solid and its image in the plane through
    the origin with unit `normal`, in mm^3: zero where the plane is a symmetry of the solid. Unlike
    `asymmetry_mm` it holds for a fused solid, whose faces are trimmed where bodies meet."""
    image = solid.mirror(App.Vector(), App.Vector(*normal))
    return solid.cut(image).Volume + image.cut(solid).Volume


def difference_mm3(solid, other):
    """The volume of the symmetric difference between two solids, in mm^3: zero where they are the
    same solid, however each is divided into faces."""
    return solid.cut(other).Volume + other.cut(solid).Volume


def surface_samples(solid, samples=12):
    """`surface_points`' points with the face's unit normal at each, in mm: what the equivalence
    check projects onto OpenVSP's surface for a segment without stations (oml.md section 6). The
    normal is zero, having no direction, at a pole, where the face closes to a point and one of
    its parameter derivatives vanishes: at a pointed tip every direction of the tip's cone is a
    normal."""
    points, normals = [], []
    for face in solid.Faces:
        if face.Surface.TypeId == "Part::GeomPlane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(samples + 1):
            for j in range(samples + 1):
                u, v = u0 + (u1 - u0) * i / samples, v0 + (v1 - v0) * j / samples
                p = face.valueAt(u, v)
                points.append([p.x, p.y, p.z])
                du, dv = face.derivative1At(u, v)
                pole = du.cross(dv).Length <= POLE_SINE * du.Length * dv.Length
                normals.append([0.0, 0.0, 0.0] if pole else list(face.normalAt(u, v)))
    return {"points": points, "normals": normals}


def surface_points(solid, samples=12):
    """Points of the solid's surface on a grid over every face that is not planar, in mm: a curved
    face's parameter range is its own, unlike a planar face's, which may reach past its edges."""
    out = []
    for face in solid.Faces:
        if face.Surface.TypeId == "Part::GeomPlane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(samples + 1):
            for j in range(samples + 1):
                p = face.valueAt(u0 + (u1 - u0) * i / samples, v0 + (v1 - v0) * j / samples)
                out.append([p.x, p.y, p.z])
    return out
