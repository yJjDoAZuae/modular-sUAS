"""What OQ-DES-D7's three prose rows would have to say, drawn.

The question was decided on 2026-08-30: every row states the whole size. These figures draw
that whole size for the two rows whose geometry is least obvious, and they illustrate the
register in section 2 of `dimension_scheme.md`.

`dimension_scheme.md` section 2's *Governing expression* column does two jobs. Rows 1, 4, 6 and 7
give the whole nominal; rows 2, 3 and 5 give only the clearance, with the nominal it applies to
described in prose. Section 3's completeness test scrapes parameter names out of that column, so
the prose rows demand less than the geometry consumes.

The question is whether to require the whole nominal everywhere. **Answering it means seeing what
"the whole nominal" is**, which is what this draws: one figure per prose row, dimensioning every
term the full expression names, with the terms the register already names distinguished from the
ones it omits.

  * **Row 2**, greeble post to corner socket -- a radial stack-up of four terms, of which the
    register names one.
  * **Row 5**, panel to bulkhead flange -- a face whose POSITION is set by `unit_width` while
    the register's prose names `corner_radius`. That name is owed, but by the face's EXTENT:
    the exposed span consumes it. The row is right by accident.

**Row 3 needs no new drawing.** Its geometry is `flat_offset`, already drawn by
`draw_flat_offset.py`, and its full expression would add no parameter name that
rows 1 and 4 do not already name -- which is the finding, not an omission.

**Diagrams of the definition, not tracings of a built solid**, like `draw_flat_offset.py` and
unlike `draw_corner_joint.py`. Values are at 1U with a 3/16 in panel.

A term the register already names is drawn thin and gray; a term it omits is drawn heavy and
red, so the figure answers "what would this row gain" at a glance rather than by reading labels.

    uv run python src/Fuselage/tools/draw_register_rows.py [--out DIR]

Writes `doc/design/img/register_rows/` by default. Millimeters throughout: these draw the OpenSCAD
definition, which is in millimeters.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "register_rows"
LABEL_PX, TITLE_PX = 10.5, 12.5

#: The parameters at 1U with a 3/16 in panel, mm.
P = dict(
    longeron_radius=2.0,
    longeron_tolerance=0.05,
    greeble_thickness=1.2,
    greeble_tolerance=0.05,
    unit_width=100.0,
    corner_radius=10.0,
    panel_thickness=4.7625,
    panel_tolerance=0.1,
    panel_overlap=4.7625,
    panel_offset=2.5,
)
#: Points along each quarter arc.
ARC_POINTS = 90


def socket_radii() -> tuple[float, float, float, float]:
    """Row 2's four radii, each the last plus one term: the rod, the bore, the post, the socket."""
    r1 = P["longeron_radius"]
    r2 = r1 + P["longeron_tolerance"]
    r3 = r2 + P["greeble_thickness"]
    return r1, r2, r3, r3 + P["greeble_tolerance"]


def bulkhead_face() -> dict[str, float]:
    """Row 5's datums: the mold line, the panel's inner face, the bulkhead's outer face, and the
    exposed span that `corner_radius` sets."""
    half = P["unit_width"] / 2.0
    pocket = P["panel_thickness"] + P["panel_tolerance"]
    return dict(
        half=half,
        pocket=pocket,
        face=half - pocket,
        inner=half - P["panel_thickness"],
        arc_center=half - P["corner_radius"],
        span=half - (P["corner_radius"] + P["panel_offset"]) - P["panel_overlap"],
    )


def _heading(svg: Svg, title: str, sub: str) -> None:
    svg.text((10, 20), title, "ttl")
    svg.text((10, 37), sub, "lbl")


def _quarter(r: float) -> list[tuple[float, float]]:
    """A quarter disc of radius `r` about the origin, as a closed outline."""
    return [(0.0, 0.0), *map(tuple, arc_points((0, 0), r, 0, math.pi / 2, ARC_POINTS))]


def fig_row2(out: Path) -> Path:
    """The socket the corner is bored to, as four radial terms."""
    r1, r2, r3, r4 = socket_radii()
    svg = Svg(
        600,
        560,
        "row 2: the greeble socket radius as the sum of four radial terms",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    _heading(
        svg,
        "Row 2: greeble post → corner socket",
        "the socket radius the register states: the sum of four radial terms",
    )
    to = Frame(180, 58, 380 / 4.8, -0.4, 4.4)
    # The radii as quarter discs, largest first so the smaller draw over it.
    svg.polygon(to.all(_quarter(r4)), "fpurple")
    svg.path(to.all(arc_points((0, 0), r4, 0, math.pi / 2, ARC_POINTS)), "purple")
    svg.polygon(to.all(_quarter(r3)), "fgreen")
    svg.path(to.all(arc_points((0, 0), r3, 0, math.pi / 2, ARC_POINTS)), "green thin")
    svg.polygon(to.all(_quarter(r2)), "paper")
    svg.path(to.all(arc_points((0, 0), r2, 0, math.pi / 2, ARC_POINTS)), "teal thin")
    svg.path(to.all(arc_points((0, 0), r1, 0, math.pi / 2, ARC_POINTS)), "ghost")
    svg.line(to(0, 0), to(4.3, 0), "axis")
    svg.line(to(0, 0), to(0, 4.3), "axis")

    # The stack-up along the x axis, each term below the last.
    terms = (
        (0.0, r1, f"longeron_radius {P['longeron_radius']:.2f}"),
        (r1, r2, f"longeron_tolerance {P['longeron_tolerance']:.2f}"),
        (r2, r3, f"greeble_thickness {P['greeble_thickness']:.2f}"),
        (r3, r4, f"greeble_tolerance {P['greeble_tolerance']:.2f}"),
    )
    for i, (a, b, label) in enumerate(terms):
        svg.offset_dimension(to(b, 0), to(a, 0), label, 30 + 24 * i, "red thin", "gclbl")

    # Labels stand left of the axis, level with the radius each names, clear of the arcs.
    x = to(0, 0)[0] - 8
    svg.text((x, to(0, r4)[1] - 6), f"socket radius {r4:.4f}", "gclbl", "end")
    svg.text((x, to(0, r3)[1] + 12), f"post, nominal {r3:.2f}", "plbl", "end")
    svg.text((x, to(0, r2)[1] + 4), f"bore {r2:.2f}", "lbl", "end")
    return svg.save(out, "row2_greeble_socket.svg")


def fig_row5(out: Path) -> Path:
    """The bulkhead's outer face, set back from the flat mold line by the panel pocket."""
    d = bulkhead_face()
    half, face, inner, cx, span = d["half"], d["face"], d["inner"], d["arc_center"], d["span"]
    r = P["corner_radius"]
    svg = Svg(
        1000,
        300,
        "row 5: the bulkhead outer face against the flat mold line",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    _heading(
        svg,
        "Row 5: panel → bulkhead flange",
        "position uses unit_width, not corner_radius; the span uses corner_radius",
    )
    to = Frame(104, 58, 840 / 87.0, -2.0, 54.0)
    # The panel, lying with its outer face ON the mold line, and the bulkhead below its face.
    panel = [(0, half), (cx + 2.0, half), (cx + 2.0, inner), (0, inner)]
    svg.polygon(to.all(panel), "fgreen")
    svg.path(to.all(panel), "green thin", close=True)
    body = [(0, face), (span, face), (span, 37.0), (0, 37.0)]
    svg.polygon(to.all(body), "fpurple")
    svg.path(to.all(body), "purple thin", close=True)

    # The mold line: flat, then the corner arc.
    svg.line(to(-1.5, half), to(cx, half), "green thick")
    svg.path(to.all(arc_points((cx, cx), r, 0, math.pi / 2, ARC_POINTS)), "green thick")
    svg.dot(to(cx, half), "hred", 2.6)

    # The datums: the face the register omits heavy and red, the one it names thin and gray.
    svg.line(to(-1.5, face), to(58.0, face), "red thick")
    svg.line(to(-1.5, inner), to(cx, inner), "axis")
    svg.line(to(0, 36.5), to(0, 53.0), "axis")
    svg.text((to(0, 0)[0] + 4, to(0, 36.5)[1] + 12), "fuselage centerline", "lbl")

    # The depths stand in their own columns right of the arc, so no label crosses another; the
    # 0.10 mm tolerance is too thin to dimension and is labeled with a leader.
    svg.offset_dimension(
        to(53.0, half), to(53.0, face), f"pocket {d['pocket']:.4f}", 0, "red thin", "gclbl"
    )
    svg.offset_dimension(
        to(66.0, half),
        to(66.0, inner),
        f"panel_thickness {P['panel_thickness']:.4f}",
        0,
        "red thin",
        "gclbl",
    )
    svg.line(to(cx + 2.0, half), to(66.0, half), "rule")
    svg.line(to(cx + 2.0, inner), to(66.0, inner), "rule")
    svg.line(to(56.0, face), to(57.5, 43.9), "rule")
    svg.text(to(57.5, 43.6), "panel_tolerance 0.10: outer face to panel", "gclbl")
    svg.offset_dimension(
        to(span, face), to(0, face), f"exposed span {span:.4f} (half)", 34, "red thin", "gclbl"
    )

    svg.text((to(0, 0)[0] + 6, to(0, half)[1] - 9), "mold line at unit_width/2 = 50", "gclbl")
    svg.text((to(8, 0)[0], to(0, face)[1] - 7), f"bulkhead outer face {face:.4f}", "gclbl")
    svg.text(to(cx + r + 1.0, 38.4), "corner_radius 10: sets the span, not this face", "lbl")
    svg.text((to(cx, 0)[0] + 6, to(0, half)[1] - 9), "tangent: the arc starts here", "lbl")
    return svg.save(out, "row5_bulkhead_face.svg")


FIGURES = (fig_row2, fig_row5)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write both rows' figures into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
