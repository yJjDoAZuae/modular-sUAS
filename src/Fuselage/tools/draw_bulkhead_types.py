"""The figure of `doc/design/bulkhead.md`'s section on the bulkhead types.

  * `families.png` -- OpenSCAD renders of the four bulkhead types at `U` = 1: the three frame
    bulkheads (end, interconnect, cowling), which share one geometry module and one parameter
    table, beside the plate bulkhead for a tail boom, which has its own.

    uv run python src/Fuselage/tools/draw_bulkhead_types.py [--out DIR] [--work DIR]

Writes `doc/design/img/bulkhead_types/families.png` by default. It needs OpenSCAD and Inkscape
and takes a few minutes.
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.render import Camera, Render, rasterize  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "bulkhead_types"
SCAD_DIR = _HERE.parent / "scad"

#: Text sizes (page units) for this full-width figure.
LABEL_PX, TITLE_PX = 13, 15
#: Width (px) the sheet is rasterized to.
SHEET_PX = 1350

#: The whole bulkhead, seen from above and to one side.
WHOLE_CAMERA = Camera((0, 0, 0), (55, 0, 30), 330)
#: Each type: its render, its `BulkheadType` value, the table rows that use it, and its role.
TYPES = (
    (
        Render(
            "end", "fuselage_bulkhead.scad", WHOLE_CAMERA, defines=(("is_interconnect", False),)
        ),
        "END",
        "end_bolt, end_anchor",
        "closes a bay; bolt bosses",
    ),
    (
        Render(
            "interconnect",
            "fuselage_bulkhead.scad",
            WHOLE_CAMERA,
            defines=(("is_interconnect", True),),
        ),
        "INTERCONNECT",
        "interconnect",
        "joins two bays; no bosses",
    ),
    (
        Render(
            "cowling",
            "fuselage_bulkhead.scad",
            WHOLE_CAMERA,
            defines=(("is_cowling", True), ("panel_thickness", 0)),
        ),
        "COWLING",
        "cowling_bolt, cowling_anchor",
        "carries a cowl; no skin panel",
    ),
    (
        Render("boom", "fuselage_boom_bulkhead.scad", WHOLE_CAMERA),
        "TAIL_BOOM",
        "offset_single, center_single, dual",
        "flat plate between bays",
    ),
)
#: The part of each 1000 x 800 render the panels show: corner and size in render pixels.
CROP = ((80, 170), 840, 525)


def families_sheet(renders: list[Path]) -> Svg:
    """The four renders in a row, cropped to the part, with the two families bracketed."""
    pw, ph, gap, left, top = 320.0, 200.0, 14.0, 15.0, 95.0
    (cx0, cy0), cw, ch = CROP
    svg = Svg(1350, 420, "The bulkhead types", label_px=LABEL_PX, title_px=TITLE_PX)
    svg.paper()
    for i, (png, (_render, enum, rows, role)) in enumerate(zip(renders, TYPES, strict=True)):
        x = left + i * (pw + gap)
        sc = min(pw / cw, ph / ch)
        ix, iy = x + (pw - cw * sc) / 2 - cx0 * sc, top + (ph - ch * sc) / 2 - cy0 * sc
        svg.image(png.resolve().as_uri(), (ix, iy), 1000 * sc, 800 * sc, ((x, top), pw, ph))
        svg.rect((x, top), pw, ph, "frame")
        mid = x + pw / 2
        svg.text((mid, top + ph + 24), enum, "klbl", "middle")
        svg.notes((mid, top + ph + 44), ("table rows:", rows, role), step=20, anchor="middle")

    def bracket(x1: float, x2: float, label: str, sub: str, stroke: str, text: str) -> None:
        y = top - 14
        svg.path([(x1, y + 8), (x1, y), (x2, y), (x2, y + 8)], stroke)
        svg.text(((x1 + x2) / 2, y - 28), label, text, "middle")
        svg.text(((x1 + x2) / 2, y - 9), sub, "lbl", "middle")

    bracket(
        left,
        left + 3 * pw + 2 * gap,
        "Frame bulkheads",
        "a rim inside the fuselage; fuselage_bulkhead_geometry.scad and bulkhead_type_variants.csv",
        "teal",
        "plbl",
    )
    bracket(
        left + 3 * (pw + gap),
        left + 4 * pw + 3 * gap,
        "Plate bulkhead",
        "its own geometry file and table",
        "red",
        "gclbl",
    )
    svg.text(
        (675, 410),
        "All four are values of one enum, BulkheadType, beside NULL (unset). "
        "Renders: OpenSCAD, U = 1, from the current geometry modules.",
        "lbl",
        "middle",
    )
    return svg


def fig_families(out: Path, work: Path) -> Path:
    renders = [render.make(SCAD_DIR, work) for render, *_ in TYPES]
    sheet = families_sheet(renders).save(work, "families.svg")
    return rasterize(sheet, out / "families.png", SHEET_PX)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """No figure here is drawn without a render; see `draw_rendered`."""
    return []


def draw_rendered(out: Path, work: Path) -> list[Path]:
    return [fig_families(out, work)]


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv, rendered=draw_rendered)


if __name__ == "__main__":
    raise SystemExit(main())
