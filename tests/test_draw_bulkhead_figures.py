"""The bulkhead figures follow the geometry modules, and their render sheets lay out.

`web_sections.svg` reads its dimensions from `fuselage_bulkhead.scad`; the test pins that the
read gives the module's values. The rendered figures need OpenSCAD and minutes, so they are
not redrawn here: the sheets are laid out from stand-in pictures instead, and the webless
render's patch is checked to still apply to the current module, since a patch that no longer
matches would otherwise only fail on the next redraw.
"""

import xml.etree.ElementTree as ET

import draw_bulkhead_types as dt
import draw_bulkhead_web as dw
import pytest
from figures.render import patch_text

SVG_NS = "{http://www.w3.org/2000/svg}"


def test_section_dimensions_are_the_drivers():
    d = dw.wall_dimensions(dw.DRIVER.read_text(encoding="utf-8"))
    assert d == {
        "bulkhead_thickness": 6.0,
        "flange_thickness": 0.8,
        "plate_thickness": pytest.approx(0.8),
        "web_width": 3.0,
        "flange_chamfer": 1.0,
    }


def test_web_sits_inside_the_wall_and_under_its_top():
    d = dw.wall_dimensions(dw.DRIVER.read_text(encoding="utf-8"))
    shapes = dw.section_outlines(d)
    assert max(x for x, _ in shapes["web"]) == min(x for x, _ in shapes["wall"])
    assert max(z for _, z in shapes["chamfer"]) < max(z for _, z in shapes["wall"])


def test_webless_patch_still_applies_to_the_geometry_module():
    name, old, new = dw.WEBLESS_PATCH
    text = (dw.SCAD_DIR / name).read_text(encoding="utf-8")
    assert patch_text(text, old, new).count("bulkhead_section(false,") == 2


def _images(svg):
    return ET.fromstring(svg.markup()).findall(SVG_NS + "image")


def test_corner_sheet_places_one_picture_per_panel(tmp_path):
    pngs = [tmp_path / f"{r.name}.png" for r in dw.CORNER_RENDERS]
    assert len(_images(dw.corner_sheet(pngs))) == len(dw.CORNER_PANELS) == 3


def test_families_sheet_crops_each_picture(tmp_path):
    pngs = [tmp_path / f"{r.name}.png" for r, *_ in dt.TYPES]
    images = _images(dt.families_sheet(pngs))
    assert len(images) == 4 and all(i.get("clip-path") for i in images)


def test_rendered_figures_are_committed():
    assert (dw.IMG_DIR / "corner_renders.png").is_file()
    assert (dt.IMG_DIR / "families.png").is_file()
