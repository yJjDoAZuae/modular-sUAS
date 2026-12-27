"""Diagrams for OQ-ARCH-14 -- the two flange fillets that are still expressed as arithmetic.

OQ-ARCH-13 settled that a feature whose position is *measured* from flat faces does not belong
in the constraint work, while one whose position has to be *worked out* does. Applying that
test to the two fillets still unconverted gives an answer nobody has ruled on, so the evidence
is drawn here.

An earlier version of this file drew each fillet as a circle on an empty page. That was
rejected, correctly: a circle tangent to two lines tells the reader nothing about whether the
feature matters, and one of the two was not drawn at all. So every shape below is traced out
of the assembled bulkhead by `fillet_scope_analysis/measure_fillet_context.py`, and the plan
view exists so a detail can be pointed at the place it came from. Millimeters throughout, the
OpenSCAD path's unit, in which the snapshots record the built solid.

    bulkhead        the whole part, with all four fillets marked and the details located
    outer_corner    the outer corner fillet, in the notch it fills
    greeble_buried  the greeble-to-web fillet, in both branches of its conditional, against
                    the bodies that already occupy the same space

    uv run python src/Fuselage/tools/draw_fillet_scope.py [--out DIR]

writes SVGs into doc/architecture/img/fillet_scope/. The tests check every figure for labels
that overlap or run off the page (`figures.labels`): a figure whose text sits on top of itself
is worse than no figure, which these drawings have already had to learn once.

The net volumes quoted in the captions come from `fillet_scope_analysis/sweep_fillet_share.py`
and are restated here as constants rather than recomputed: recomputing them would mean 44
FreeCAD builds every time a label moves.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set, plan  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "architecture" / "img" / "fillet_scope"
ANALYSIS = _HERE / "fillet_scope_analysis"

# One variant per branch of `gtw_start = max(flange_inner_x; -bolt_offset)`, chosen for the
# widest separation between the two candidates rather than for convenience. The first pair
# drawn here were U=0.75/0mm and U=0.5/0mm, where `flange_inner_x` is -5.95 against a bolt at
# -6.00 -- a 0.05 mm tie. At that spacing the two candidate references are indistinguishable
# on the page and the fillet is small enough to vanish into the bolt hole, so the figure showed
# a degenerate case and read as an error in the geometry. These two differ by 8.8 mm and
# 2.3 mm, and share a panel, so only `U` flips the branch.
FLANGE_BRANCH = (ANALYSIS / "context_U3.0_end_bolt_1_8in.json", "U=3.0 end_bolt 1/8in")
BOLT_BRANCH = (ANALYSIS / "context_U0.75_end_bolt_1_8in.json", "U=0.75 end_bolt 1/8in")

# From sweep_fillet_share.py over the 44 end_bolt variants, which visit every distinct corner
# geometry. `net` is what the fuse gains by including the fillet at all, in mm^3.
SHARE = {
    "gtw_max_net": 0.04185,
    "gtw_inert": 33,
    "gtw_n": 44,
    "ocf_min_net": 0.74932,
    "ocf_max_net": 163.89858,
    # Absent from the finished part -- cut away wholesale by the bolt hole. This is NOT the
    # general case and the captions must not imply it is: it happens in 5 of the 44, all at
    # U <= 1.0, which happens to include the bolt-branch variant drawn below. From U = 1.5 up
    # the whole body sits inside the part. What holds corpus-wide is `net`, above.
    "gtw_absent": 5,
    "gtw_absent_max_u": 1.0,
}

# The section areas of the greeble-to-web fillet, in closed form. Both are multiples of the
# radius squared with no dependence on `flange_thickness`, because the center's y is defined
# relative to the web face, so the ratio below is the same in every variant.
#
#     as built    r^2 (1/sqrt(2) - 1/4 - pi/8)   = 0.064408 r^2
#     the fillet  r^2 (sqrt(2) - 1 - pi/8)       = 0.021514 r^2
#
# The remainder lies below the web face, inside the greeble web.
BUILT_OVER_R2 = 1 / math.sqrt(2) - 0.25 - math.pi / 8
FILLET_OVER_R2 = math.sqrt(2) - 1 - math.pi / 8
FILLET_FRACTION = FILLET_OVER_R2 / BUILT_OVER_R2

# The four fillets, each in its own house color: drawn in one, the pair already converted reads
# as a single pinwheel round the bolt and there is no way to check which blade is which.
# (body, fill class, stroke class, legend caption)
FILLETS = (
    ("OuterCornerFillet", "fgreen", "green", "outer corner fillet — still arithmetic"),
    ("BoltFlangeFillet", "fpurple", "purple", "bolt-flange fillet — converted"),
    ("WebToBoltFillet", "face3", "ink thin", "web-to-bolt fillet — converted"),
    ("GreebleToWebFillet", "fred", "red", "greeble-to-web fillet — still arithmetic"),
)
STYLE = {name: (fill, stroke) for name, fill, stroke, _ in FILLETS}

# Everything `flange_positive()` fuses except the greeble-to-web fillet itself. The plain
# material is one mass in one class -- which particular body covers the fillet is not the
# question -- but the two converted fillets keep their own colors, so the reader can check
# each against the place it is supposed to be rather than against a single blur.
PLAIN = ("FlangeTip", "FlangeChamfer", "FlangeBoss", "OuterCornerFillet", "GreebleBoltWebTip")
CONVERTED = ("WebToBoltFillet", "BoltFlangeFillet")


def load(path: Path) -> dict:
    """A snapshot written by `fillet_scope_analysis/measure_fillet_context.py`."""
    return json.loads(path.read_text(encoding="utf-8"))


def faces(ctx: dict, level: str, name: str) -> list:
    """One body's traced faces, each a list of wires, in the octant's own frame."""
    return ctx["levels"][level][name]


def section_local(ctx: dict, level: str) -> list:
    """`BulkheadSection` moved back into the octant frame the generator writes in."""
    co = ctx["params"]["corner_offset"]
    return [
        [[(x - co, y - co) for x, y in w] for w in f]
        for f in ctx["levels"][level]["BulkheadSection"]
    ]


def _face(svg: Svg, to: Frame, face: list, fill: str, stroke: str) -> None:
    outline = [to.all(w) for w in face]
    svg.region(outline, fill, holes=True)
    svg.region(outline, stroke, holes=True)


def fig_bulkhead(out: Path) -> Path:
    """All four fillets, on the part, with the two detail windows marked.

    Two sections at once: the plate, which is the silhouette, and a cut through the standing
    flange, where the four fillets are separate bodies. Eight copies of each, because the
    bulkhead is eight mirrored copies of one octant.
    """
    path, label = FLANGE_BRANCH
    ctx = load(path)
    prm = ctx["params"]
    half, co = prm["unit_width"] / 2, prm["corner_offset"]
    window = (-half * 1.06, -half * 1.08, half * 1.06, half * 1.22)
    svg, to = plan.sheet(
        window,
        520,
        "the four flange fillets located on the bulkhead",
        (
            f"the four flange fillets — {label}",
            "what each one leaves in the finished part; eight copies of each, one per octant",
        ),
        (
            f"{prm['flange_fillet_radius']:.1f} mm fillets on a {prm['unit_width']:.0f} mm part; "
            f"the two details are at about "
            f"{prm['unit_width'] / (prm['flange_fillet_radius'] * 4.2):.0f}×",
        ),
        (30.0, 30.0),
    )
    _face(svg, to, ctx["levels"]["plate"]["BulkheadFull"][0], "face1", "ink thin")
    _face(svg, to, ctx["levels"]["flange"]["BulkheadFull"][0], "fteal", "teal thin")

    # `...InPart`, not the fillet as built. A fillet is a positive, fused before the bolt hole
    # and the corner socket are cut, so drawing the body itself paints over the finished
    # part's holes and reads as a placement error. What belongs on a plan of the part is what
    # is left in the part.
    copies: dict[str, list] = {}
    for name, fill, stroke, _ in FILLETS:
        found = faces(ctx, "flange", name + "InPart")
        copies[name] = (
            [plan.octant_copy(found[0][0], co, *t) for t in ctx["tiling"]] if found else []
        )
        for c in copies[name]:
            svg.filled(to.all(c), fill, stroke)

    # The +x +y corner, which is where both details are cut from.
    def detail(names: tuple[str, ...]) -> plan.Window:
        pts = [
            p
            for n in names
            for t, c in zip(ctx["tiling"], copies[n], strict=True)
            if t[1] > 0 and t[2] > 0
            for p in c
        ]
        x0, y0, x1, y1 = plan.bbox(pts)
        pad = half * 0.045
        return x0 - pad, y0 - pad, x1 + pad, y1 + pad

    d1 = detail(("OuterCornerFillet",))
    d2 = detail(("GreebleToWebFillet", "WebToBoltFillet", "BoltFlangeFillet"))
    for w in (d1, d2):
        svg.path(plan.rect(to, *w), "red dash", close=True)
    top = to(0, half * 1.13)[1]
    svg.callout(to(d1[0], d1[3]), (to(d1[0], 0)[0] - 40, top), ("detail 1",), "gclbl")
    svg.callout(
        to(d2[0], (d2[1] + d2[3]) / 2),
        (to(d2[0], 0)[0] - 60, to(0, d2[1])[1] + 30),
        ("detail 2",),
        "gclbl",
    )
    svg.offset_dimension(
        to(-half, half * 1.17),
        to(half, half * 1.17),
        f"unit_width {prm['unit_width']:.0f} mm",
        0,
        "red thin",
        "gclbl",
    )
    rows = [
        ("face1", "ink thin", f"the plate, z = {ctx['levels']['plate']['z']:.2f} mm"),
        (
            "fteal",
            "teal thin",
            f"standing flange and corner bosses, z = {ctx['levels']['flange']['z']:.2f} mm",
        ),
    ]
    for name, fill, stroke, caption in FILLETS:
        # Only true at the smallest sizes, so it is phrased as a fact about this variant.
        if not copies[name]:
            caption = caption.split(" — ")[0] + " — at this size, cut away by the bolt hole"
        rows.append((fill, stroke, caption))
    svg.legend((to(-half * 0.62, 0)[0], to(0, half * 0.45)[1]), rows)
    return svg.save(out, "bulkhead.svg")


def fig_outer_corner(out: Path) -> Path:
    """Detail 1: the notch the outer corner fillet fills, and why its center is a subtraction.

    The two faces meeting here are at right angles, so each coordinate of the center is one
    face minus the radius. There is nothing to solve, and no configuration in which no such
    circle exists.

    The material is the octant as finally built, not the flange positive: the positive still
    has the corner block that the negatives hollow out, and drawing that would show the fillet
    buried in material the finished part does not have.
    """
    path, label = FLANGE_BRANCH
    ctx = load(path)
    prm = ctx["params"]
    r = prm["flange_fillet_radius"]
    fx, fy = prm["flange_inner_x"], prm["flange_y"]
    cx, cy = prm["ocf_cx"], prm["ocf_cy"]
    span = r * 4.2
    lo_x, lo_y = cx - span * 0.33, cy - span * 0.40
    window = (lo_x, lo_y, lo_x + span, lo_y + span)
    svg, to = plan.sheet(
        window,
        420,
        "the outer corner fillet in the notch between two perpendicular flange faces",
        (
            f"detail 1 — the outer corner fillet, {label}",
            "two faces at right angles: each coordinate is one face minus the radius",
        ),
        (
            f"it fills a real notch — {SHARE['ocf_min_net']:.2f} to "
            f"{SHARE['ocf_max_net']:.1f} mm³ no other body supplies",
        ),
        (40.0, 170.0),
    )
    with plan.view(svg, to, window):
        for f in section_local(ctx, "flange"):
            _face(svg, to, f, "face2", "ink thin")
        svg.filled(to.all(faces(ctx, "flange", "OuterCornerFillet")[0][0]), "fgreen", "green")
        # Only as far as the faces actually run, so the lines read as edges and not as axes.
        svg.line(to(fx, cy - r * 1.2), to(fx, fy + r * 0.8), "teal")
        svg.line(to(cx - r * 1.3, fy), to(fx + r * 0.8, fy), "teal")
    svg.dot(to(cx, cy), "hpurple", 3.0)
    svg.offset_dimension(to(fx, cy), to(cx, cy), f"r {r:.1f}", 0, "red thin", "gclbl")
    svg.offset_dimension(to(cx, cy), to(cx, fy), f"r {r:.1f}", 0, "red thin", "gclbl")
    right = to(window[2], 0)[0] + 12
    svg.callout(
        to(window[2], fy), (right, to(0, fy)[1] + 4), (f"flange_y {fy:.2f}",), "plbl", "start"
    )
    svg.callout(
        to(fx, cy - r * 1.1),
        (right, to(0, cy - r * 1.1)[1] + 4),
        (f"flange_inner_x {fx:.2f}",),
        "plbl",
        "start",
    )
    svg.callout(
        to(cx, cy),
        (to(cx, 0)[0] - 14, to(0, cy - r * 0.6)[1]),
        (f"center ({cx:.2f}, {cy:.2f})",),
        "nclbl",
    )
    # The fillet is a thin sliver in the corner; its label stands in the empty notch below the
    # wall, on a leader.
    sliver = to(fx - r * (1 - 1 / math.sqrt(2)) * 0.5, fy - r * (1 - 1 / math.sqrt(2)) * 0.5)
    svg.callout(sliver, (right, to(0, fy - r * 0.5)[1] + 4), ("the fillet",), "xlbl", "start")
    return svg.save(out, "outer_corner.svg")


def _buried_panel(svg: Svg, ctx: dict, left: float, top: float, size: float, caption: str) -> None:
    """One variant's view of the greeble-to-web fillet, against everything already there.

    Clipped to its own window: the neighboring bodies run the whole length of the flange, and
    unclipped they draw straight across the next panel.
    """
    prm = ctx["params"]
    gs, fx, bc = prm["gtw_start"], prm["flange_inner_x"], prm["bolt_c"]
    r, hole = prm["flange_fillet_radius"], prm["bolt_hole_radius"]
    fillet = faces(ctx, "flange", "GreebleToWebFillet")[0][0]
    # The greeble web's outer face, which the fillet's arc is tangent to at its far end: the
    # 45 degree line y = x + c with web material below it. `gtw_ey - gtw_ex` is that offset,
    # read back rather than recomputed.
    web_c = prm["gtw_ey"] - prm["gtw_ex"]

    # Tight on the fillet, but still holding both candidate references and the whole bolt hole.
    xs = [p[0] for p in fillet] + [gs, fx, bc - hole, bc + hole]
    ys = [p[1] for p in fillet] + [bc - hole, bc + hole]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) + r * 1.3
    lo_x = (min(xs) + max(xs) - span) / 2
    lo_y = (min(ys) + max(ys) - span) / 2
    window = (lo_x, lo_y, lo_x + span, lo_y + span)
    to = Frame.fitted(window, size, left, top)

    with plan.view(svg, to, window):
        for f in section_local(ctx, "flange"):
            _face(svg, to, f, "face1", "ink thin")
        for name in PLAIN:
            for f in faces(ctx, "flange", name):
                _face(svg, to, f, "fteal", "teal thin")
        for name in CONVERTED:
            for f in faces(ctx, "flange", name):
                _face(svg, to, f, *STYLE[name])
        svg.filled(to.all(fillet), *STYLE["GreebleToWebFillet"])
        # The bolt hole decides this: the fillet is a positive, fused before the hole is
        # drilled, and in the smallest sizes it lies inside it.
        svg.path(plan.circle(to, (bc, bc), hole), "red dash", close=True)
        # Only the arc the fillet is a piece of: tangent to x = gtw_start at one end and to the
        # web face at the other. The whole circle would dwarf the sliver it belongs to.
        arc = arc_points((prm["gtw_cx"], prm["gtw_cy"]), r, -math.pi / 4, 0.0, 30)
        svg.path(to.all(arc), "ghost")
        svg.line(to(lo_x, lo_x + web_c), to(lo_x + span, lo_x + span + web_c), "teal")
        # The two candidates the conditional picks between, and which one won.
        svg.line(to(gs, lo_y), to(gs, lo_y + span), "teal")
        if abs(fx - gs) > 1e-9:
            svg.line(to(fx, lo_y), to(fx, lo_y + span), "rule dash")
    svg.dot(to(bc, bc), "hgreen", 3.0)
    svg.rect((left, top), size, size, "frame")

    # The geometry is too crowded to label inside, so the labels stand in a column beside
    # the panel, each on a leader to what it names.
    items = [(to(gs, lo_y + span * 0.12), (f"x = gtw_start {gs:.2f}",), "plbl")]
    if abs(fx - gs) > 1e-9:
        items.append((to(fx, lo_y + span * 0.06), ("flange_inner_x",), "lbl"))
    web_at = lo_x + span * 0.92
    fx0 = min(p[0] for p in fillet)
    fym = sum(p[1] for p in fillet) / len(fillet)
    items += [
        (to(bc + hole * 0.7, bc - hole * 0.7), ("bolt hole",), "gclbl"),
        (to(web_at, web_at + web_c), ("the web face, 45°",), "plbl"),
        (to(fx0 + (gs - fx0) * 0.5, fym), ("the fillet",), "gclbl"),
    ]
    svg.column(left + size + 16, items)
    svg.text((left, top + size + 18), caption)


def fig_greeble_buried(out: Path) -> Path:
    """Detail 2: the greeble-to-web fillet, in both branches, against the bodies around it.

    Above, the conditional picks the flange's inner face; below, it picks a plane through the
    bolt center. The pair is the whole argument: the reference does switch, and it changes
    almost nothing, because the bodies around it close the same gap either way.
    """
    (fpath, flabel), (bpath, blabel) = FLANGE_BRANCH, BOLT_BRANCH
    a, c = load(fpath), load(bpath)
    size, gap, head, side = 360.0, 44.0, 76.0, 170.0
    foot = (
        "the reference switches and it changes nothing: in both, the bodies around",
        "the fillet already supply everything it would add — net zero in "
        f"{SHARE['gtw_inert']} of the {SHARE['gtw_n']}",
        f"variants measured, at most {SHARE['gtw_max_net']:.3f} mm³ in the rest.",
        "its lower edge is not the web face: the body is squared off below the",
        f"tangent point, so {100 * (1 - FILLET_FRACTION):.0f}% of it lies inside the web — the "
        "same fraction in",
        "every variant. In the lower panel the bolt hole then removes what is left,",
        f"which happens in {SHARE['gtw_absent']} of the {SHARE['gtw_n']}, all at "
        f"U ≤ {SHARE['gtw_absent_max_u']:.1f}; above that the body stays.",
    )
    width = 8 + size + side
    svg = Svg(
        width,
        head + 10 + 2 * size + 2 * gap + 15 * len(foot) + 20,
        "the greeble-to-web fillet among the bodies around it",
    )
    svg.text((8, 16), "detail 2 — the greeble-to-web fillet, both branches", "ttl")
    svg.notes(
        (8, 31),
        (
            f"top {flabel}, bottom {blabel} — same panel,",
            "so only the size flips the branch. gray is the finished octant, teal the",
            "plain flange material, purple the bolt-flange fillet, dark gray the",
            "web-to-bolt, red this one; each panel scaled to its own fillet",
        ),
        step=13,
    )
    pa, pc = a["params"], c["params"]
    _buried_panel(
        svg,
        a,
        8,
        head + 10,
        size,
        f"top: gtw_start = flange_inner_x ({pa['flange_inner_x']:.2f} > "
        f"{-pa['bolt_offset']:.2f}, by {abs(pa['flange_inner_x'] + pa['bolt_offset']):.2f} mm)",
    )
    _buried_panel(
        svg,
        c,
        8,
        head + 10 + size + gap,
        size,
        f"bottom: gtw_start = -bolt_offset ({-pc['bolt_offset']:.2f} > "
        f"{pc['flange_inner_x']:.2f}, by {abs(pc['flange_inner_x'] + pc['bolt_offset']):.2f} mm)",
    )
    svg.notes((8, head + 10 + 2 * size + 2 * gap + 10), foot, step=15)
    return svg.save(out, "greeble_buried.svg")


FIGURES = (fig_bulkhead, fig_outer_corner, fig_greeble_buried)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of OQ-ARCH-14 into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
