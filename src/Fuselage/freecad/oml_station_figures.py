"""The FreeCAD half of `tools/draw_oml_stations.py`: the OQ-DES-OML2 station bodies, built as the
studies build them, drawn as orthographic line views and rendered shaded.

Run by `draw_oml_stations.py`, never by hand:

    freecadcmd oml_station_figures.py          # job in $OML_FIGURE_JOB

The job names a scene file written by the drawing script: per body, its faces as exact rational
Bezier patches (poles in mm, weights, and a color group per face). This script only builds and
draws them; every number in the geometry comes from the study modules on the other side, so a
figure cannot show a surface other than the one the tests measure.

For each figure it writes two things:

  * `<stem>.FCStd`, a document holding the sewn shell and a TechDraw page of orthographic views
    with hidden lines removed. `tools/render_sheets.py` paints that page to a PNG in a second
    process, because `freecadcmd` has no TechDraw renderer (see `render_pages.py`).
  * `<stem>_render.png`, a shaded view from VTK offscreen, the renderer oml.md section 7.2 chose,
    with the faces colored by piece and span and the face edges drawn on them.

**The piece seams are drawn although they are smooth.** TechDraw hides edges between faces that
meet tangentially by default, and every seam and station edge here is such an edge where the
loft is continuous. They are the subject of the figures, so `SmoothVisible` is set on every view.
"""

import json
import os
import sys
from pathlib import Path

import FreeCAD
import Part

V = FreeCAD.Vector

#: OCCT's Precision::Confusion in FreeCAD's model unit, the mm: the sewing tolerance the studies use.
SEW_TOLERANCE_MM = 1e-7
#: Tessellation tolerance for the shaded view, mm, and the edge discretization deflection.
MESH_TOLERANCE_MM = 0.02
EDGE_DEFLECTION_MM = 0.01
#: Shaded image size, pixels.
RENDER_SIZE_PX = (1600, 1000)

#: Face colors by group: (span, piece parity). Two tones per span so neighboring pieces differ.
GROUP_RGB = {
    "0/0": (0.62, 0.71, 0.78),
    "0/1": (0.40, 0.52, 0.62),
    "1/0": (0.86, 0.76, 0.58),
    "1/1": (0.70, 0.57, 0.38),
}
EDGE_RGB = (0.08, 0.10, 0.11)
BACKGROUND_RGB = (1.0, 1.0, 1.0)

#: The blank figure template: a page must have one, and a figure has no frame (render_pages).
BLANK_TEMPLATE = "\n".join(
    [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',
        '     width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">',
        "  <!-- deliberately empty: a documentation figure has no frame, no title block -->",
        "</svg>",
        "",
    ]
)


def build_face(face):
    """One patch as a FreeCAD face: u round the body, v along it, as `two_spans.build_patch`."""
    poles, weights = face["poles"], face["weights"]
    nv, nu = len(poles) - 1, len(poles[0]) - 1
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        [[V(*poles[j][i]) for j in range(nv + 1)] for i in range(nu + 1)],
        [nu + 1, nu + 1],
        [nv + 1, nv + 1],
        [0.0, 1.0],
        [0.0, 1.0],
        False,
        False,
        nu,
        nv,
        [[weights[j][i] for j in range(nv + 1)] for i in range(nu + 1)],
    )
    u0, u1 = face.get("u", (0.0, 1.0))
    return surface.toShape(u0, u1, 0.0, 1.0)


def build_body(body):
    """The body's faces, sewn into one shell as the studies sew them, moved by its offset."""
    faces = [build_face(f) for f in body["faces"]]
    shell = Part.Shell(faces)
    shell.sewShape(SEW_TOLERANCE_MM)
    offset = body.get("offset_mm", (0.0, 0.0, 0.0))
    shell.translate(V(*offset))
    groups = [f["group"] for f in body["faces"]]
    return shell, groups


def _blank_template(out_dir, sheet_mm):
    width, height = sheet_mm
    path = Path(out_dir) / f"figure_blank_{width}x{height}.svg"
    path.write_text(BLANK_TEMPLATE.format(w=width, h=height), encoding="utf-8", newline="\n")
    return str(path)


def ortho_page(figure, shapes, out_dir, say):
    """A document with the shells and a page of the figure's views; saved as `<stem>.FCStd`."""
    stem = figure["stem"]
    name = Path(stem).name.replace("-", "_")
    doc = FreeCAD.newDocument(name)
    try:
        compound = Part.makeCompound(shapes)
        source = doc.addObject("Part::Feature", "Body")
        source.Shape = compound
        sheet = tuple(int(v) for v in figure["sheet_mm"])
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Blank")
        template.Template = _blank_template(out_dir, sheet)
        page.Template = template
        for k, view in enumerate(figure["views"]):
            v = doc.addObject("TechDraw::DrawViewPart", f"View{k}")
            page.addView(v)
            v.Source = [source]
            v.Direction = V(*view["direction"])
            v.XDirection = V(*view["x_direction"])
            v.Scale = figure["scale"]
            v.X, v.Y = view["at_mm"]
            # A seam where the faces are curvature-continuous is HLR's RgN class, not its Rg1
            # (smooth) class, and is hidden unless SeamVisible is set as well.
            v.SmoothVisible = True
            v.SeamVisible = True
            v.HardHidden = False
        for k, text in enumerate(figure["labels"]):
            label = doc.addObject("TechDraw::DrawViewAnnotation", f"Label{k}")
            page.addView(label)
            label.Text = [text["text"]]
            label.TextSize = 5.0
            label.X, label.Y = text["at_mm"]
        doc.recompute()
        path = stem + ".FCStd"
        doc.saveAs(path)
        say(f"  {name}: {len(figure['views'])} view(s), saved {Path(path).name}")
    finally:
        FreeCAD.closeDocument(doc.Name)


def shaded(figure, bodies, say):
    """The shells tessellated and rendered offscreen with VTK, faces colored by group."""
    import vtk

    points = vtk.vtkPoints()
    triangles = vtk.vtkCellArray()
    colors = vtk.vtkUnsignedCharArray()
    colors.SetNumberOfComponents(3)
    lines_points = vtk.vtkPoints()
    lines = vtk.vtkCellArray()
    for shell, groups in bodies:
        if len(groups) != len(shell.Faces):
            raise RuntimeError("sewing changed the face count: groups no longer match faces")
        for face, group in zip(shell.Faces, groups, strict=True):
            rgb = tuple(int(round(255 * c)) for c in GROUP_RGB[group])
            verts, tris = face.tessellate(MESH_TOLERANCE_MM)
            base = points.GetNumberOfPoints()
            for p in verts:
                points.InsertNextPoint(p.x, p.y, p.z)
            for a, b, c in tris:
                triangles.InsertNextCell(3)
                for i in (a, b, c):
                    triangles.InsertCellPoint(base + i)
                colors.InsertNextTuple3(*rgb)
        for edge in shell.Edges:
            pts = edge.discretize(Deflection=EDGE_DEFLECTION_MM)
            line = vtk.vtkPolyLine()
            line.GetPointIds().SetNumberOfIds(len(pts))
            for i, p in enumerate(pts):
                line.GetPointIds().SetId(i, lines_points.InsertNextPoint(p.x, p.y, p.z))
            lines.InsertNextCell(line)

    mesh = vtk.vtkPolyData()
    mesh.SetPoints(points)
    mesh.SetPolys(triangles)
    mesh.GetCellData().SetScalars(colors)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(mesh)
    normals.ComputePointNormalsOn()
    normals.ComputeCellNormalsOff()
    normals.SplittingOff()
    normals.ConsistencyOn()
    surface_mapper = vtk.vtkPolyDataMapper()
    surface_mapper.SetInputConnection(normals.GetOutputPort())
    surface_mapper.SetScalarModeToUseCellData()
    surface_mapper.SetColorModeToDirectScalars()
    surface_mapper.SetResolveCoincidentTopologyToPolygonOffset()
    surface = vtk.vtkActor()
    surface.SetMapper(surface_mapper)
    prop = surface.GetProperty()
    prop.SetInterpolationToPhong()
    prop.SetAmbient(0.25)
    prop.SetDiffuse(0.75)
    prop.SetSpecular(0.15)
    prop.SetSpecularPower(30.0)
    prop.BackfaceCullingOff()

    wire = vtk.vtkPolyData()
    wire.SetPoints(lines_points)
    wire.SetLines(lines)
    wire_mapper = vtk.vtkPolyDataMapper()
    wire_mapper.SetInputData(wire)
    edges = vtk.vtkActor()
    edges.SetMapper(wire_mapper)
    edges.GetProperty().SetColor(*EDGE_RGB)
    edges.GetProperty().SetLineWidth(2.0)
    edges.GetProperty().LightingOff()

    renderer = vtk.vtkRenderer()
    renderer.AddActor(surface)
    renderer.AddActor(edges)
    renderer.SetBackground(*BACKGROUND_RGB)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.AddRenderer(renderer)
    window.SetSize(*RENDER_SIZE_PX)
    window.SetMultiSamples(8)

    camera = renderer.GetActiveCamera()
    camera.SetFocalPoint(0.0, 0.0, 0.0)
    camera.SetPosition(*figure["render_eye"])
    camera.SetViewUp(0.0, 0.0, 1.0)
    renderer.ResetCamera()
    camera.Zoom(figure.get("render_zoom", 1.0))
    window.Render()

    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.SetInputBufferTypeToRGB()
    grab.ReadFrontBufferOff()
    grab.Update()
    writer = vtk.vtkPNGWriter()
    path = figure["stem"] + "_render.png"
    writer.SetFileName(path)
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()
    say(f"  rendered {Path(path).name}")


def main():
    job = json.loads(Path(os.environ["OML_FIGURE_JOB"]).read_text(encoding="utf-8"))
    with Path(job["log"]).open("w", encoding="utf-8", newline="\n") as log:

        def say(text):
            log.write(text + "\n")
            log.flush()

        for figure in job["figures"]:
            bodies = [build_body(b) for b in figure["bodies"]]
            for (shell, _), b in zip(bodies, figure["bodies"], strict=True):
                free = sum(1 for e in shell.Edges if len(shell.ancestorsOfType(e, Part.Face)) == 1)
                say(
                    f"  {b['name']}: {len(shell.Faces)} faces, {len(shell.Edges)} edges, "
                    f"{free} free, valid {shell.isValid()}"
                )
            ortho_page(figure, [s for s, _ in bodies], job["out_dir"], say)
            shaded(figure, bodies, say)
        say("done")


main()
sys.stdout.flush()
