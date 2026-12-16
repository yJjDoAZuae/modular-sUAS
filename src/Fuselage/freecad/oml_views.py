"""The FreeCAD half of `tools/oml_render.py`: the rendered views a designer checks a definition file
by (oml.md section 7; IP-OML-17).

Run by `tools/oml_render.py`, never by hand:

    freecadcmd oml_views.py           # job in $OML_RENDER_JOB

The job names a definition file, a unit size `U` and an output directory. This script builds the
FreeCAD OML from the file, as the cowl build does (`oml_solid.from_definition`'s path), and writes:

  * four shaded views of the solid, from the front, the right side, the top and an isometric angle,
    rendered offscreen with VTK, with every station drawn on it as its section line and every
    mirror plane as its trace, each labeled;
  * one section view per station, drawn with Matplotlib in the station's own plane, with its width,
    height and corner radii labeled from the definition file, and a curvature comb;
  * one section view at the middle of each span, with its comb, where the loft rather than the
    definition sets the shape;
  * `views.json`, listing every file written and the caption it carries.

Every view's caption states the file, `U` and the comb scale. A section view is drawn looking
forward, along -x, so that y runs to the right and z up as the project's axes do.

VTK needs OpenGL. Where it fails, each shaded view is drawn by Matplotlib's 3-D axes instead, which
have no depth buffer and can show a surface through a nearer one, and its caption says so.
"""

import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import FreeCAD as App
import oml_solid
import Part

#: Tessellation tolerance for the shaded views, mm, and the line discretization deflection.
MESH_TOLERANCE_MM = 0.05
LINE_DEFLECTION_MM = 0.02
SHADED_SIZE_PX = (1600, 1100)
#: The largest comb tooth, as a fraction of the largest section's half size.
COMB_FRACTION = 0.35
#: Comb teeth round a whole section, spread by arc length so that they are evenly spaced.
COMB_TEETH = 240
#: Where the shading of two faces is not blended across their shared edge: a planar end face meets
#: the loft at a right angle, and blending across it smears the end into the sides.
FEATURE_ANGLE_DEG = 30.0
#: Type sizes, points at the saved resolution: large enough to read at a glance.
CAPTION_PT = 15
LABEL_PT = 14
SECTION_DPI = 150

SURFACE_RGB = (0.70, 0.76, 0.82)
STATION_RGB = (0.80, 0.20, 0.10)
MIRROR_RGB = (0.10, 0.35, 0.75)
COMB_RGB = "#2e7d32"
BACKGROUND_RGB = (1.0, 1.0, 1.0)

#: The shaded views: name, where the camera sits relative to the body's center, which way is up,
#: and how the caption names the direction.
SHADED_VIEWS = (
    ("front", (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), "from the front, looking aft along +x"),
    ("side", (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "from the right side, looking along -y"),
    ("top", (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "from above, looking down along -z"),
    ("isometric", (-1.0, 1.0, 0.8), (0.0, 0.0, 1.0), "isometric, from front right and above"),
)


# ------------------------------------------------------------------ geometry from the solid
def _section_edges(solid, x_mm):
    """The section of the solid at x = x_mm: the patches' own boundary edges where a station lies
    (exact, and present even at an end), else OpenCASCADE's slice."""
    edges = [e for e in solid.Edges if not e.Degenerated and oml_solid._on_plane(e, x_mm)]
    if edges:
        return edges
    return [e for wire in solid.slice(App.Vector(1, 0, 0), x_mm) for e in wire.Edges]


def _edge_parameters(edge, total_length):
    """Parameters along the edge at even arc-length spacing, COMB_TEETH round the whole section."""
    count = max(2, int(round(COMB_TEETH * edge.Length / total_length)) + 1)
    inner = [edge.getParameterByLength(edge.Length * k / (count - 1)) for k in range(1, count - 1)]
    return [edge.FirstParameter] + inner + [edge.LastParameter]


def _comb(edges, scale):
    """Each edge's comb, as a list of (point, tip) pairs in (y, z) per edge, each tooth along the
    outward normal as long as the curvature there times `scale`."""
    total = sum(e.Length for e in edges)
    combs = []
    for edge in edges:
        teeth = []
        combs.append(teeth)
        for t in _edge_parameters(edge, total):
            p = edge.valueAt(t)
            kappa = edge.curvatureAt(t)
            if kappa < 1e-12:
                teeth.append(((p.y, p.z), (p.y, p.z)))
                continue
            c = edge.centerOfCurvatureAt(t)
            out = p - c
            out.normalize()
            tip = p + out * (kappa * scale)
            teeth.append(((p.y, p.z), (tip.y, tip.z)))
    return combs


def _max_curvature(edges):
    total = sum(e.Length for e in edges)
    return max(edge.curvatureAt(t) for edge in edges for t in _edge_parameters(edge, total))


def _polyline(edge):
    return [(p.y, p.z) for p in edge.discretize(Deflection=LINE_DEFLECTION_MM)]


# ------------------------------------------------------------------ labels from the definition
def _mm(v_m):
    return "%.4g mm" % (1000.0 * v_m)


def section_labels(section, od):
    """What the definition file says of a section, as labeled lines, in mm."""
    if isinstance(section, od.Point):
        return ["point"]
    if isinstance(section, od.Circle):
        return ["circle", "diameter " + _mm(section.diameter_m)]
    lines = [type(section).__name__.replace("RoundedRectangle", "rounded rectangle")]
    lines += ["width " + _mm(section.width_m), "height " + _mm(section.height_m)]
    radii = getattr(section, "corner_radius_m", None)
    if radii:
        values = {round(r, 12) for r in radii.values()}
        if len(values) == 1:
            lines.append("corner radius " + _mm(next(iter(radii.values()))))
        else:
            lines += [
                "{} radius {}".format(c.value.replace("_", " "), _mm(r)) for c, r in radii.items()
            ]
    for name in ("skew", "vskew", "keystone"):
        value = getattr(section, name, 0.0)
        if value:
            lines.append(f"{name} {value:.4g}")
    lengths = getattr(section, "transition_length_m", None)
    if lengths:
        lines += [
            "{} transition {}".format(c.value.replace("_", " "), _mm(t)) for c, t in lengths.items()
        ]
    return lines


# ------------------------------------------------------------------ section views (Matplotlib)
def section_view(path, title, caption, edges, scale, labels, center):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.5, 8.5))
    if edges:
        for edge in edges:
            pts = _polyline(edge)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color="black", linewidth=2.0)
        for teeth in _comb(edges, scale):
            for base, tip in teeth:
                ax.plot([base[0], tip[0]], [base[1], tip[1]], color=COMB_RGB, linewidth=0.8)
            ax.plot([t[0] for _, t in teeth], [t[1] for _, t in teeth], color=COMB_RGB, lw=1.2)
    else:
        ax.plot([center[0]], [center[1]], "o", color="black", markersize=8)
    ax.set_aspect("equal")
    ax.set_xlabel("y (right), mm", fontsize=LABEL_PT)
    ax.set_ylabel("z (up), mm", fontsize=LABEL_PT)
    ax.tick_params(labelsize=LABEL_PT - 2)
    ax.grid(True, color="#dddddd", linewidth=0.6)
    ax.set_title(title, fontsize=CAPTION_PT + 2)
    if labels:
        ax.text(
            0.02,
            0.98,
            "\n".join(labels),
            transform=ax.transAxes,
            fontsize=LABEL_PT,
            va="top",
            bbox={"facecolor": "white", "edgecolor": "#999999", "alpha": 0.9},
        )
    fig.text(0.5, 0.01, caption, ha="center", fontsize=CAPTION_PT - 3, wrap=True)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(path, dpi=SECTION_DPI)
    plt.close(fig)


# ------------------------------------------------------------------ shaded views
def _lines_of(shapes):
    out = []
    for shape in shapes:
        for edge in shape.Edges:
            if edge.Degenerated:
                continue
            out.append([(p.x, p.y, p.z) for p in edge.discretize(Deflection=LINE_DEFLECTION_MM)])
    return out


def _vtk_shaded(path, solid, overlays, labels, view, caption):
    import vtk

    _name, eye, up, _words = view
    verts, tris = solid.tessellate(MESH_TOLERANCE_MM)
    points = vtk.vtkPoints()
    for p in verts:
        points.InsertNextPoint(p.x, p.y, p.z)
    cells = vtk.vtkCellArray()
    for a, b, c in tris:
        cells.InsertNextCell(3)
        for i in (a, b, c):
            cells.InsertCellPoint(i)
    mesh = vtk.vtkPolyData()
    mesh.SetPoints(points)
    mesh.SetPolys(cells)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(mesh)
    normals.SplittingOn()
    normals.SetFeatureAngle(FEATURE_ANGLE_DEG)
    normals.ConsistencyOn()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    mapper.SetResolveCoincidentTopologyToPolygonOffset()
    surface = vtk.vtkActor()
    surface.SetMapper(mapper)
    prop = surface.GetProperty()
    prop.SetColor(*SURFACE_RGB)
    prop.SetInterpolationToPhong()
    prop.SetAmbient(0.25)
    prop.SetDiffuse(0.75)
    prop.SetSpecular(0.15)

    renderer = vtk.vtkRenderer()
    renderer.AddActor(surface)
    renderer.SetBackground(*BACKGROUND_RGB)
    for polylines, rgb in overlays:
        lp = vtk.vtkPoints()
        lc = vtk.vtkCellArray()
        for line in polylines:
            pl = vtk.vtkPolyLine()
            pl.GetPointIds().SetNumberOfIds(len(line))
            for i, p in enumerate(line):
                pl.GetPointIds().SetId(i, lp.InsertNextPoint(*p))
            lc.InsertNextCell(pl)
        data = vtk.vtkPolyData()
        data.SetPoints(lp)
        data.SetLines(lc)
        m = vtk.vtkPolyDataMapper()
        m.SetInputData(data)
        actor = vtk.vtkActor()
        actor.SetMapper(m)
        actor.GetProperty().SetColor(*rgb)
        actor.GetProperty().SetLineWidth(3.0)
        actor.GetProperty().LightingOff()
        renderer.AddActor(actor)
    # Labels are anchored at a point of the body but drawn over the image, so that the surface
    # never hides one.
    for text, where, rgb in labels:
        label = vtk.vtkTextActor()
        label.SetInput(text)
        label.GetPositionCoordinate().SetCoordinateSystemToWorld()
        label.GetPositionCoordinate().SetValue(*where)
        label.GetTextProperty().SetFontSize(2 * LABEL_PT)
        label.GetTextProperty().SetColor(*rgb)
        label.GetTextProperty().BoldOn()
        label.GetTextProperty().SetBackgroundColor(1.0, 1.0, 1.0)
        label.GetTextProperty().SetBackgroundOpacity(0.75)
        renderer.AddActor2D(label)
    title = vtk.vtkTextActor()
    title.SetInput(caption)
    title.GetTextProperty().SetFontSize(2 * CAPTION_PT - 6)
    title.GetTextProperty().SetColor(0.1, 0.1, 0.1)
    title.SetDisplayPosition(16, 16)
    renderer.AddActor2D(title)

    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.AddRenderer(renderer)
    window.SetSize(*SHADED_SIZE_PX)
    window.SetMultiSamples(8)
    box = solid.BoundBox
    center = (box.Center.x, box.Center.y, box.Center.z)
    camera = renderer.GetActiveCamera()
    camera.SetFocalPoint(*center)
    camera.SetPosition(*(c + e for c, e in zip(center, eye, strict=False)))
    camera.SetViewUp(*up)
    camera.ParallelProjectionOn()
    renderer.ResetCamera()
    camera.Zoom(0.85)
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.SetInputBufferTypeToRGB()
    grab.ReadFrontBufferOff()
    grab.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(path))
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()


def _matplotlib_shaded(path, solid, overlays, labels, view, caption):
    """The fallback where VTK has no OpenGL: Matplotlib's 3-D axes, with no depth buffer."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _name, eye, _up, _words = view
    verts, tris = solid.tessellate(MESH_TOLERANCE_MM * 4)
    fig = plt.figure(figsize=(11, 7.5))
    ax = fig.add_subplot(projection="3d")
    ax.plot_trisurf(
        [p.x for p in verts],
        [p.y for p in verts],
        [p.z for p in verts],
        triangles=tris,
        color=SURFACE_RGB,
        linewidth=0,
        alpha=0.6,
    )
    for polylines, rgb in overlays:
        for line in polylines:
            ax.plot(*zip(*line, strict=False), color=rgb, linewidth=2)
    for text, where, rgb in labels:
        ax.text(*where, text, color=rgb, fontsize=LABEL_PT)
    elevation = math.degrees(math.atan2(eye[2], math.hypot(eye[0], eye[1])))
    azimuth = math.degrees(math.atan2(eye[1], eye[0]))
    ax.view_init(elev=elevation, azim=azimuth)
    ax.set_aspect("equal")
    fig.text(0.5, 0.02, caption, ha="center", fontsize=CAPTION_PT - 3, wrap=True)
    fig.savefig(path, dpi=SECTION_DPI)
    plt.close(fig)


# ------------------------------------------------------------------ the job
def render(definition_path, out_dir, u):
    """Every view of section 7.1 for the definition at unit size `u`, written into `out_dir`;
    returns the manifest."""
    if oml_solid.TOOLS_DIR not in sys.path:
        sys.path.append(oml_solid.TOOLS_DIR)
    from oml import definition as od
    from oml import net

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    source = od.only_segment(od.read(Path(definition_path)))
    body = net.scaled(source, u)
    solid = oml_solid.build(net.control_net(source, u))
    stem = source.name.lower()
    stations = body.stations
    x_mm = [1000.0 * st.x_m for st in stations]

    # The sections drawn: every station's, then the middle of every span.
    sections = []
    for st, x in zip(stations, x_mm, strict=False):
        edges = [] if isinstance(st.section, od.Point) else _section_edges(solid, x)
        sections.append(
            {
                "name": "station " + st.name,
                "file": f"{stem}_section_{st.name}.png",
                "x_mm": x,
                "edges": edges,
                "labels": [f"x = {x:.4g} mm"] + section_labels(st.section, od),
                "center": (1000.0 * st.y_m, 1000.0 * st.z_m),
            }
        )
    for a, b, xa, xb in zip(stations, stations[1:], x_mm, x_mm[1:], strict=False):
        x = 0.5 * (xa + xb)
        sections.append(
            {
                "name": f"between {a.name} and {b.name}",
                "file": f"{stem}_section_between_{a.name}_{b.name}.png",
                "x_mm": x,
                "edges": _section_edges(solid, x),
                "labels": [f"x = {x:.4g} mm", "the loft's section, midway along the span"],
                "center": (500.0 * (a.y_m + b.y_m), 500.0 * (a.z_m + b.z_m)),
            }
        )

    # One comb scale for every view, so that teeth compare across them: the tightest curvature
    # drawn gets a tooth COMB_FRACTION of the largest half size.
    box = solid.BoundBox
    half = 0.5 * max(box.YLength, box.ZLength)
    kappa = max((_max_curvature(s["edges"]) for s in sections if s["edges"]), default=0.0)
    scale = COMB_FRACTION * half / kappa if kappa > 0 else 0.0
    comb_words = f"comb: tooth = curvature x {scale:.4g} mm^2"
    source_words = f"{Path(definition_path).name} at U = {u:g}"

    manifest = {"definition": str(definition_path), "U": u, "comb_scale_mm2": scale, "views": []}
    for s in sections:
        caption = f"{source_words}; {comb_words}; viewed from behind, looking forward along -x"
        section_view(
            out_dir / s["file"], s["name"], caption, s["edges"], scale, s["labels"], s["center"]
        )
        manifest["views"].append({"file": s["file"], "kind": "section", "caption": caption})

    # Station lines and mirror-plane traces, labeled, on the shaded views.
    station_lines = [
        _section_edges(solid, x)
        for st, x in zip(stations, x_mm, strict=False)
        if not isinstance(st.section, od.Point)
    ]
    traces = []
    for plane in body.mirror_planes:
        traces.append((plane.name, solid.slice(App.Vector(*plane.normal), 0.0)))
    overlays = [
        (_lines_of([Part.Compound(edges) for edges in station_lines]), STATION_RGB),
        (_lines_of([Part.Compound(wires) for _, wires in traces]), MIRROR_RGB),
    ]
    labels = []
    for st, x in zip(stations, x_mm, strict=False):
        top = 1000.0 * st.z_m + 0.5 * 1000.0 * getattr(st.section, "height_m", 0.0)
        if isinstance(st.section, od.Circle):
            top = 1000.0 * st.z_m + 500.0 * st.section.diameter_m
        labels.append((st.name, (x, 1000.0 * st.y_m, top + 0.06 * half), STATION_RGB))
    # A plane's label sits where its trace reaches farthest from the axis, aft of the middle, away
    # from the stations' labels above each section.
    mid_x = 0.5 * (x_mm[0] + x_mm[-1])
    for name, wires in traces:
        pts = [
            v
            for w in wires
            for e in w.Edges
            for v in e.discretize(20)
            if v.x >= mid_x and v.z <= 1000.0 * stations[-1].z_m + 1e-6
        ]
        if pts:
            p = max(pts, key=lambda v: (v.y**2 + v.z**2, v.x))
            labels.append(("plane " + name, (p.x, p.y, p.z), MIRROR_RGB))

    for view in SHADED_VIEWS:
        name, _eye, _up, words = view
        path = out_dir / (f"{stem}_shaded_{name}.png")
        caption = f"{source_words}, {words}; red: stations; blue: mirror planes; {comb_words}"
        try:
            _vtk_shaded(path, solid, overlays, labels, view, caption)
        except (ImportError, RuntimeError, AttributeError):
            caption += "; drawn without a depth buffer (no OpenGL): a far surface may show through"
            _matplotlib_shaded(path, solid, overlays, labels, view, caption)
        manifest["views"].append({"file": path.name, "kind": "shaded", "caption": caption})

    (out_dir / "views.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest


def main():
    job = json.loads(Path(os.environ["OML_RENDER_JOB"]).read_text(encoding="utf-8"))
    render(job["definition"], job["out_dir"], float(job["U"]))


if os.environ.get("OML_RENDER_JOB"):
    main()
    sys.stdout.flush()
