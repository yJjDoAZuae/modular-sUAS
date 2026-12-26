"""The figures of `doc/design/bulkhead.md`'s section on the bulkhead web.

  * `web_sections.svg` -- sections through one side of the `U` = 1 bulkhead wall: the standard
    bulkhead with its web, the same wall with the web removed, and the interconnect's two
    stacked halves near a corner. The dimensions are read from `scad/fuselage_bulkhead.scad`,
    so the drawing follows the module.
  * `corner_renders.png` -- OpenSCAD renders of one corner of the same three, labeled. The
    webless one is a patched copy of the geometry module, since no parameter turns the web off.

    uv run python src/Fuselage/tools/draw_bulkhead_web.py [--out DIR] [--no-renders] [--work DIR]

Writes `doc/design/img/bulkhead_web/` by default. The renders need OpenSCAD and Inkscape and
take a few minutes; `--no-renders` draws only the SVG.
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.render import Camera, Render, rasterize, scad_constants  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "bulkhead_web"
SCAD_DIR = _HERE.parent / "scad"
DRIVER = SCAD_DIR / "fuselage_bulkhead.scad"

#: Text sizes (page units) for these full-width figures.
LABEL_PX, TITLE_PX = 13, 15
#: Page units per millimeter in the sections.
SECTION_SCALE = 26.0
#: Width (px) the composite of renders is rasterized to.
SHEET_PX = 1350


def wall_dimensions(text: str) -> dict[str, float]:
    """The five dimensions the sections draw, in mm, from the driver's source."""
    c = scad_constants(text)
    keys = ("bulkhead_thickness", "flange_thickness", "plate_thickness", "web_width")
    return {k: float(c[k]) for k in (*keys, "flange_chamfer")}


def section_outlines(d: dict[str, float]) -> dict[str, list[tuple[float, float]]]:
    """The wall, the web and the chamfer under the web's top, as closed outlines in mm: x
    outward to the skin at 0, z up from the print bed."""
    t, w, p = d["bulkhead_thickness"], d["flange_thickness"], d["plate_thickness"]
    ww, c = d["web_width"], d["flange_chamfer"]
    return {
        "wall": [(-w, 0), (0, 0), (0, t), (-w, t)],
        "web": [(-w - ww, 0), (-w, 0), (-w, p), (-w - ww, p)],
        "chamfer": [(-w, p), (-w, p + c), (-w - c, p)],
    }


def _ground(svg: Svg, f: Frame) -> None:
    svg.line(f(-7.6, 0), f(2.2, 0), "axis")
    svg.text((f(-7.6, 0)[0], f(0, 0)[1] + 20), "print bed")
    svg.arrow((f(0.6, 0)[0], f(0, 0)[1] + 16), (f(1.8, 0)[0], f(0, 0)[1] + 16), "ink", 6)
    svg.text((f(0.6, 0)[0], f(0, 0)[1] + 38), "outside (skin)")


def _section(svg: Svg, f: Frame, shapes: dict, z0: float = 0.0, web: bool = True) -> None:
    def placed(name: str) -> list[tuple[float, float]]:
        return [f(x, z + z0) for x, z in shapes[name]]

    svg.polygon(placed("wall"), "face2")
    if web:
        for name in ("web", "chamfer"):
            svg.polygon(placed(name), "fpurple")
            svg.polygon(placed(name), "purple")


def fig_web_sections(out: Path) -> Path:
    d = wall_dimensions(DRIVER.read_text(encoding="utf-8"))
    shapes = section_outlines(d)
    t, w, p = d["bulkhead_thickness"], d["flange_thickness"], d["plate_thickness"]
    ww, c = d["web_width"], d["flange_chamfer"]
    svg = Svg(1180, 460, "Sections through the bulkhead wall", label_px=LABEL_PX, title_px=TITLE_PX)
    base, k = 390.0, SECTION_SCALE

    def header(f: Frame, title: str, sub: str) -> None:
        svg.text((f(-1.6, 0)[0], 40), title, "klbl", "middle")
        svg.text((f(-1.6, 0)[0], 62), sub, "lbl", "middle")

    a = Frame(250, base, k)
    _ground(svg, a)
    _section(svg, a, shapes)
    svg.dimension(a(0.55, t), a(0.55, 0), f"{t:g} mm tall", gap=8)
    svg.dimension(a(-w, t + 0.45), a(0, t + 0.45), f"{w:g} mm wall", gap=10)
    svg.dimension(a(-w - ww, -0.55), a(-w, -0.55), f"web {ww:g} mm wide", gap=-16)
    svg.dimension(a(-w - ww - 0.46, 0), a(-w - ww - 0.46, p), f"{p:g} mm", gap=-8)
    svg.line(a(-w - c / 2, p + c / 2), a(-3.0, 3.4), "purple thin")
    svg.text(a(-3.1, 3.6), f"{c:g} mm chamfer", "nclbl", "end")
    header(a, "A. Standard bulkhead", "make_web = true")

    b = Frame(560, base, k)
    _ground(svg, b)
    _section(svg, b, shapes, web=False)
    svg.path([b(-w - ww, 0), b(-w - ww, p), b(-w, p)], "ghost")
    svg.text(b(-2.6, 1.6), "no web", "lbl", "middle")
    header(b, "B. The same wall, web removed", "make_web = false (alternative 2)")

    cf = Frame(880, base, k)
    _ground(svg, cf)
    _section(svg, cf, shapes)
    _section(svg, cf, shapes, z0=t, web=False)
    svg.line(cf(-1.6, t), cf(0.4, t), "ink dash thin")
    svg.dimension(cf(0.55, t), cf(0.55, 0), "lower half, with web", gap=8)
    svg.dimension(cf(0.55, 2 * t), cf(0.55, t), "upper half, no web", gap=8)
    header(cf, "C. Interconnect, near a corner", f"make_web on the lower half; {2 * t:g} mm in all")
    return svg.save(out, "web_sections.svg")


# ---------------------------------------------------------------- renders
#: The corner close-up: looking down into the +x +y corner from inside.
CORNER_CAMERA = Camera((30, 30, 2), (50, 0, 210), 95)
#: The text the webless render patches: the non-interconnect branch's web flag.
WEBLESS_PATCH = (
    "fuselage_bulkhead_geometry.scad",
    "    } else {\n        translate([unit_width/2-corner_radius,unit_width/2-corner_radius,0]) {\n"
    "            bulkhead_section(true,",
    "    } else {\n        translate([unit_width/2-corner_radius,unit_width/2-corner_radius,0]) {\n"
    "            bulkhead_section(false,",
)
CORNER_RENDERS = (
    Render("standard", DRIVER.name, CORNER_CAMERA, (900, 800), (("is_interconnect", False),)),
    Render("webless", DRIVER.name, CORNER_CAMERA, (900, 800), patch=WEBLESS_PATCH),
    Render("interconnect", DRIVER.name, CORNER_CAMERA, (900, 800), (("is_interconnect", True),)),
)
#: Each panel's title, subtitle, and labels: a point on the render (render pixels), where the
#: label sits (panel units) and its text.
CORNER_PANELS = (
    (
        "A. Standard bulkhead",
        "make_web = true",
        (
            ((440, 150), (410, 25), "web along the wall"),
            ((390, 340), (410, 190), "bolt boss"),
            ((545, 445), (410, 300), "ring around the boss"),
            ((330, 640), (30, 330), "wall (flange), 6 mm tall"),
        ),
    ),
    (
        "B. Standard, web turned off",
        "make_web = false: 17 % less material",
        (
            ((440, 150), (410, 25), "wall alone, no web"),
            ((270, 330), (20, 25), "corner pad gone"),
            ((545, 445), (410, 300), "ring stays: bolt_web()"),
        ),
    ),
    (
        "C. Interconnect",
        "make_web = true on the lower half only",
        (
            ((170, 180), (20, 25), "upper half, no web"),
            ((440, 150), (410, 25), "web along the wall"),
            ((300, 440), (410, 190), "web around the corner"),
            ((330, 520), (20, 300), "45° ramp to one half"),
            ((600, 680), (410, 330), "lower half only"),
        ),
    ),
)


def corner_sheet(renders: list[Path]) -> Svg:
    """The three corner renders side by side, each labeled with leaders to its features."""
    shrink, top, step = 0.47, 60.0, 450.0
    w, h = 900 * shrink, 800 * shrink
    svg = Svg(1350, 450, "Corner renders", label_px=LABEL_PX, title_px=TITLE_PX)
    svg.paper()
    for i, (png, (title, sub, labels)) in enumerate(zip(renders, CORNER_PANELS, strict=True)):
        ox = 15 + i * step
        svg.image(png.resolve().as_uri(), (ox, top), w, h)
        svg.text((ox + w / 2, 24), title, "klbl", "middle")
        svg.text((ox + w / 2, 44), sub, "lbl", "middle")
        for (px, py), (tx, ty), s in labels:
            at, label = (ox + px * shrink, top + py * shrink), (ox + tx, top + ty)
            svg.line(label, at, "red thin")
            svg.dot(at, "hred", 3.2)
            y = label[1] - 6 if label[1] < at[1] else label[1] + 15
            svg.text((label[0], y), s, "klbl halo", "start" if tx < 300 else "end")
    return svg


def fig_corner_renders(out: Path, work: Path) -> Path:
    renders = [r.make(SCAD_DIR, work) for r in CORNER_RENDERS]
    sheet = corner_sheet(renders).save(work, "corner_renders.svg")
    return rasterize(sheet, out / "corner_renders.png", SHEET_PX)


FIGURES = (fig_web_sections,)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write the SVG; the rendered figure comes from `draw_rendered`."""
    return figure_set.draw(FIGURES, out)


def draw_rendered(out: Path, work: Path) -> list[Path]:
    return [fig_corner_renders(out, work)]


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv, rendered=draw_rendered)


if __name__ == "__main__":
    raise SystemExit(main())
