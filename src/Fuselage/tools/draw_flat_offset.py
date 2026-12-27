"""What `flat_offset` is, and what `longeron_chamfer` measures, drawn from the booleans.

`longeron_chamfer` is the hardest quantity in the corner to picture, because it is one term
inside `flat_offset`'s `max` and `flat_offset` is an intercept rather than a face, so a reader
following the expressions gets two indirections before reaching anything visible. The name,
however, is exactly right, and this module took three readings to see it.

**The corner snaps onto the longeron.** It wraps 270 degrees of the bore and opens toward the
fuselage interior through a mouth that is narrower than the longeron -- 2.8991 mm of clear
opening against a 4 mm rod at U=1. The two walls of that mouth are flat cuts at 90 degrees to
each other, so each stands at 45 degrees to the direction the rod is pressed in: they are the
lead-in that spreads the arms. That is a chamfer in shape and in function, and
`longeron_chamfer` is the floor on how wide each face is. It is drawn here as a heavy
black line.

**The material is rasterized from `corner_middle_shape`'s own boolean expression, not traced by
hand.** The first version of this module drew the outline from a reading of the source and got it
wrong in the one place that mattered: it drew a full 0-90 degree quarter, where the module also
subtracts a **mirror mask** (`[[-far,-far],[far,far],[far,-far]]`, keeping `y >= x`) and the
**third-quadrant mask that the source labels `// longeron chamfer`**. The real profile is a
wedge, and the face that mask leaves at `y = 0` -- between the bore and the diagonal -- is the
chamfer itself. Drawing solid material there hid the feature the figure existed to show. So
`solid()` below transcribes the source term for term and the fill is a scan of it; only the
annotation is drawn from the definition.

Two panels per case:

  * **as the module builds it** -- the wedge, where the chamfer is a single face lying on the
    x axis and looks like an artifact of where the cut falls;
  * **mirrored about y = x**, the first step of `octant_to_full()`, where the two halves join
    and the mouth appears: two chamfer faces at 90 degrees, and a clear opening narrower than
    the longeron they close around.

Two cases, because the `max` has two branches and the geometry differs in kind between them:

  * **U=1, 3/16 in panel** -- the bore branch governs, the chamfer is 0.6000 mm wide, exactly
    `longeron_chamfer`, and the flat face is 0.5250 mm tall.
  * **U=0.5, 1 mm panel** -- the panel branch governs, the chamfer is pushed out to 1.8000 mm
    against the same 0.60 minimum, and the flat face is *gone*, not small.

The split across the sweep is 240 corner variants to 24.

**These are diagrams of the definition, not tracings of a built solid**, which is the opposite of
`draw_corner_joint.py`. That the definition and the solid agree is established by
`freecad/check_derived_geometry.py` measuring faces on the part, and is not what these show.

    uv run python src/Fuselage/tools/draw_flat_offset.py [--out DIR]

Writes `doc/design/img/flat_offset/` by default. Millimeters throughout: these draw the OpenSCAD
corner's definition, which is in millimeters.
"""

from __future__ import annotations

import math
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points, point_in_polygon, raster_runs  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "flat_offset"
LABEL_PX, TITLE_PX = 10.5, 12.5

#: A page distance standing in for "off the sheet" in the source's masking polygons, mm.
FAR = 1000.0
#: The margin drawn round each panel's geometry, mm, and the page width of a panel's model range.
MARGIN_MM = 1.4
PANEL_PX = 430.0
#: The raster the material is filled from, in rows and columns per panel.
FILL_ROWS, FILL_COLS = 420, 900
#: Points along the mold line's and the bore's arcs.
ARC_POINTS = 120


def geometry(p: dict[str, float]) -> dict:
    """Everything `corner_middle_shape` computes, transcribed rather than simplified."""
    bore_branch = p["longeron_radius"] + p["longeron_tolerance"] + p["longeron_chamfer"]
    panel_branch = (p["panel_overlap"] + p["panel_offset"]) - (
        p["corner_radius"] - p["panel_thickness"] - p["panel_tolerance"]
    )
    nominal = -max(bore_branch, panel_branch)

    g: dict = dict(p)
    g["bore_branch"] = bore_branch
    g["panel_branch"] = panel_branch
    g["flat_offset"] = nominal + p["corner_tolerance"] * math.sqrt(2)
    g["flat_x"] = -(p["panel_overlap"] + p["panel_offset"]) + p["corner_tolerance"]
    g["flat_y"] = g["flat_offset"] - g["flat_x"]
    g["bore_r"] = p["longeron_radius"] + p["longeron_tolerance"]
    g["seat_y"] = p["corner_radius"] - p["panel_thickness"] - p["panel_tolerance"]
    g["governs"] = "bore" if bore_branch >= panel_branch else "panel"
    g["flat_height"] = g["seat_y"] - g["flat_y"]
    return g


def predicate(g: dict) -> Callable[[float, float], bool]:
    """`solid(x, y)`, term for term from `corner_middle_shape`.

    difference(union(circle, extension), union(bore, panel cutout, boundary, mirror, quadrant)).
    """
    cr = g["corner_radius"]
    arm = g["panel_overlap"] + g["panel_offset"]
    bore = g["bore_r"]
    fx, fy, fo = g["flat_x"], g["flat_y"], g["flat_offset"]

    cut_x0 = -2 * g["panel_overlap"] - g["panel_offset"] + g["panel_tolerance"]
    cut_x1 = cut_x0 + 2 * g["panel_overlap"]
    cut_y0 = cr - g["panel_thickness"] - g["panel_tolerance"]
    cut_y1 = cut_y0 + 2 * g["panel_thickness"] + 2 * g["panel_tolerance"]

    boundary = [
        (fx, cr),
        (fx, fy),
        (fo, 0.0),
        (0.0, fo),
        (fy, fx),
        (0.0, -FAR),
        (-FAR, -FAR),
        (-FAR, FAR),
    ]
    mirror = [(-FAR, -FAR), (FAR, FAR), (FAR, -FAR)]
    quadrant = [(0.0, 0.0), (-FAR, 0.0), (-FAR, -FAR), (0.0, -FAR)]

    def solid(x: float, y: float) -> bool:
        if not ((x * x + y * y <= cr * cr) or (-arm <= x <= 0.0 and 0.0 <= y <= cr)):
            return False
        if x * x + y * y <= bore * bore:
            return False
        if cut_x0 <= x <= cut_x1 and cut_y0 <= y <= cut_y1:
            return False
        return not any(point_in_polygon(x, y, poly) for poly in (boundary, mirror, quadrant))

    return solid


def chamfer_width(g: dict, step: float = 0.002) -> float:
    """The chamfer face's width, measured off the predicate just above y = 0 rather than taken
    from the definition: the run of material along the axis."""
    solid = predicate(g)
    xs = [i * step for i in range(round(-8.0 / step), 20)]
    run = [x for x in xs if solid(x, 1e-4)]
    return max(run) - min(run)


def _panel(svg: Svg, g: dict, left: float, top: float, mirrored: bool, title: str) -> None:
    """One view. `mirrored` unions the octant with its reflection about y = x."""
    cr, br = g["corner_radius"], g["bore_r"]
    fo, fx, fy = g["flat_offset"], g["flat_x"], g["flat_y"]
    base = predicate(g)
    solid = (lambda x, y: base(x, y) or base(y, x)) if mirrored else base

    lo, hi = fx - MARGIN_MM, cr + MARGIN_MM
    bottom = fx - MARGIN_MM
    to = Frame(left, top + 24, PANEL_PX / (hi - lo), lo, hi)
    svg.text((left - 100, top + 4), title, "lbl")

    runs = raster_runs(solid, (lo, hi), (bottom, hi), FILL_ROWS, FILL_COLS)
    svg.region(
        ([to(xa, yb), to(xb, yb), to(xb, ya), to(xa, ya)] for xa, xb, ya, yb in runs), "fpurple"
    )
    svg.path(to.all(arc_points((0, 0), cr, 0, math.pi / 2, ARC_POINTS)), "green thick")
    sweep = 2 * math.pi if mirrored else math.pi / 2
    svg.path(to.all(arc_points((0, 0), br, 0, sweep, ARC_POINTS)), "teal")
    svg.line(to(lo, 0), to(hi, 0), "axis")
    svg.line(to(0, bottom), to(0, cr + 1.2), "axis")
    svg.line(to(lo, g["seat_y"]), to(cr, g["seat_y"]), "rule")

    # The 45 degree line x + y = flat_offset, the bulkhead seating face.
    svg.line(to(fx, fy), to(fo, 0.0), "red thick")
    if mirrored:
        svg.line(to(fo, 0.0), to(0.0, fo), "red thick")
        svg.line(to(0.0, fo), to(fy, fx), "red thick")
        end = min(hi, cr + 1.2)
        svg.line(to(bottom, bottom), to(end, end), "ghost")
        mirror_at = to(bottom + 1.0, bottom + 1.0)
        svg.text((mirror_at[0] + 10, mirror_at[1]), "y = x, the mirror", "lbl")
    svg.dot(to(fo, 0.0), "hred", 3.0)
    if g["flat_height"] > 1e-9:
        svg.line(to(fx, fy), to(fx, g["seat_y"]), "red thick")
        flat = f"flat face {g['flat_height']:.4f}"
        svg.text((to(fx, 0)[0] - 8, to(0, (fy + g["seat_y"]) / 2)[1] + 4), flat, "gclbl", "end")
    else:
        svg.text((to(fx, 0)[0] - 8, to(0, g["seat_y"])[1] + 4), "flat face GONE", "gclbl", "end")

    # THE CHAMFER: the face the `// longeron chamfer` mask leaves at y = 0, from the bore out to
    # the tip corner at flat_offset. Mirrored, the second face appears at x = 0 and the two form
    # the mouth the corner snaps onto the longeron through. It is drawn as its own line because
    # three readings of this geometry mistook it for a boundary of the fill.
    svg.line(to(-br, 0), to(fo, 0), "ink thick")
    svg.text((to(0, cr)[0] + 6, to(0, cr)[1] - 7), f"mold line {cr:g}", "xlbl")
    svg.text((to(0, 0)[0] + 8, to(0, br)[1] + 15), f"bore {br:.2f}", "plbl")
    if mirrored:
        svg.line(to(0, -br), to(0, fo), "ink thick")
        # The mouth's clear opening is the straight run between the two chamfer faces' inner
        # ends, both on the bore: bore_r * sqrt(2), narrower than the longeron.
        svg.offset_dimension(
            to(-br, 0), to(0, -br), f"mouth {br * math.sqrt(2):.4f}", 22, "ink thin", "klbl halo"
        )
        return
    # longeron_chamfer is the FLOOR on the chamfer's width, which the source says in as many
    # words -- "use longeron_chamfer as a minimum". The two are equal only when the bore branch
    # governs. Labeling this longeron_chamfer unconditionally was an error in an earlier
    # version of this drawing.
    chamfer = -fo - br
    if g["governs"] == "bore":
        label = f"chamfer {chamfer:.2f} = longeron_chamfer"
    else:
        label = f"chamfer {chamfer:.2f}, minimum was {g['longeron_chamfer']:.2f}"
    svg.offset_dimension(to(-br, 0), to(fo, 0), label, 30, "red thin", "gclbl")
    svg.offset_dimension(to(0, 0), to(fo, 0), f"flat_offset {fo:.4f}", 62, "red thin", "gclbl")


def _figure(out: Path, name: str, title: str, sub: str, params: dict[str, float]) -> Path:
    g = geometry(params)
    width = 2 * (PANEL_PX + 150) + 20
    model_h = (g["corner_radius"] + MARGIN_MM) - (g["flat_x"] - MARGIN_MM)
    panel_h = model_h * PANEL_PX / (g["corner_radius"] - g["flat_x"] + 2 * MARGIN_MM)
    # Measured, not asserted: the mouth's clear opening against the rod it closes round.
    sub += (
        f" Mouth opens {g['bore_r'] * math.sqrt(2):.4f} clear against a "
        f"{2 * g['longeron_radius']:.4f} longeron, so the corner snaps on."
    )
    lines = textwrap.wrap(sub, 170)
    top = 50 + 15 * len(lines)
    svg = Svg(width, top + panel_h + 50, title, label_px=LABEL_PX, title_px=TITLE_PX)
    svg.text((18, 24), title, "ttl")
    svg.notes((18, 44), lines, step=15)
    for i, (mirrored, panel_title) in enumerate(
        (
            (False, "as the module builds it: one chamfer face, on the axis"),
            (True, "mirrored about y = x: the mouth the corner snaps on through"),
        )
    ):
        _panel(svg, g, 130 + i * (PANEL_PX + 150), top, mirrored, panel_title)
    return svg.save(out, name + ".svg")


CASES = (
    (
        "bore_branch",
        "U=1, 3/16 in panel: the bore branch governs",
        "flat_offset = -2.6500, and each chamfer face is 0.6000 wide, exactly longeron_chamfer. "
        "240 of 264 corner variants land here.",
        dict(
            corner_radius=10.0,
            longeron_radius=2.0,
            longeron_tolerance=0.05,
            panel_thickness=4.7625,
            panel_tolerance=0.1,
            panel_overlap=4.7625,
            panel_offset=2.5,
            corner_tolerance=0.0,
            longeron_chamfer=0.6,
        ),
    ),
    (
        "panel_branch",
        "U=0.5, 1 mm panel: the panel branch governs",
        "flat_offset = -2.8500, pushed out past what the bore needs: each chamfer face measures "
        "1.80 where longeron_chamfer is only 0.60, because the parameter is a minimum and not the "
        "width. The flat face is gone rather than small. 24 variants.",
        dict(
            corner_radius=5.0,
            longeron_radius=1.0,
            longeron_tolerance=0.05,
            panel_thickness=1.0,
            panel_tolerance=0.1,
            panel_overlap=4.0,
            panel_offset=2.75,
            corner_tolerance=0.0,
            longeron_chamfer=0.6,
        ),
    ),
)


def fig_bore_branch(out: Path) -> Path:
    return _figure(out, *CASES[0])


def fig_panel_branch(out: Path) -> Path:
    return _figure(out, *CASES[1])


FIGURES = (fig_bore_branch, fig_panel_branch)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write both cases' figures into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
