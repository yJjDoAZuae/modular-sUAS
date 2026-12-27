"""Diagrams for OQ-DES-B14 -- the bolt-flange fillet and its singularity.

The bolt-flange fillet (`bbf` in `freecad/fillets.py`) is a quadrilateral of material clipped
by a stepped relief stack. Its shape is governed by one quantity,

    bbf_dx = (flange_inner_x - flange_fillet_radius) - (-bolt_offset)

the gap between the fillet's vertical construction line and the bolt centerline. Nothing in
the parameter derivation constrains it, and it passes through zero as U varies. These figures
show what the construction is, what happens as `bbf_dx` shrinks, and why the near-degenerate
case is worse behaved than the exactly degenerate one.

Every number is computed from `derived_parameters()` for a real swept variant -- these are
measured drawings, not schematics. Run:

    uv run python src/Fuselage/tools/draw_bolt_flange_fillet.py [--out DIR]

which writes SVGs into doc/design/img/bolt_flange_fillet/. Millimeters throughout: the derivation
is the OpenSCAD path's, and the snapshots record the built solid in its millimeters.

The two context figures are traced from the built solid rather than from the derivation,
because "where in the bulkhead does this sit" cannot be answered from the fillet's own
arithmetic without re-deriving the whole outer profile. Their input is a snapshot written
by `bbf_analysis/measure_bbf_context.py` -- re-run that if the bulkhead moves, or these
two will keep showing the old shape while still looking authoritative.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import fuselage_variants as fv  # noqa: E402
from figures import figure_set, plan  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "bolt_flange_fillet"
#: The measured snapshots: the near case, U = 1.5 end_anchor 0mm, and the nominal, U = 2.0.
CONTEXT = _HERE / "bbf_analysis" / "context_U1.5_end_anchor_0mm.json"
CONTEXT_NOMINAL = _HERE / "bbf_analysis" / "context_U2.0_end_anchor_0mm.json"
#: How many times the true angle the residue figure draws it.
EXAGGERATION = 7.0
#: The length of the fold-back edge OCCT emits at the tangential contact, mm (measured).
FOLD_BACK_MM = 0.000334608
#: |bbf_dx| below this, mm, is the band where the construction misbehaves.
UNSTABLE_MM = 1.0


# --------------------------------------------------------------------------- geometry


def _end_variants():
    """Every swept bulkhead variant's parameters with its derived parameters."""
    axes = fv.axes("panel_variants.csv", "bulkhead_type_variants.csv", "bulkhead_size_variants.csv")
    printer = fv.null_printer_settings()
    for params in fv.flatten_param_space(fv.read_all_param_axes(axes)):
        yield params, fv.derived_parameters(params["U"], 1.0, params, printer, True)


def geometry(U: float, type_name: str, panel_name: str) -> dict:
    """Every quantity the bbf construction uses, from the real derivation."""
    for params, dp in _end_variants():
        if (
            params["U"] != U
            or params["bulkhead_type_name"] != type_name
            or params["panel_name"] != panel_name
        ):
            continue
        ffr = dp.bulkhead_flange.fillet_radius
        g: dict = {
            "U": U,
            "type": type_name,
            "panel": panel_name,
            "bolt_c": -dp.bolt.offset,
            "bolt_r": dp.bolt.radius,
            "bolt_t": dp.bolt.thickness,
            "ffr": ffr,
            "chamfer": dp.bulkhead_flange.chamfer,
            "flange_t": dp.bulkhead_flange.thickness,
        }
        g["flange_inner_x"] = -(
            dp.panel.tolerance + dp.panel.offset + dp.panel.overlap + dp.bulkhead_flange.thickness
        )
        g["bbf_cx"] = g["flange_inner_x"] - ffr
        g["bbf_dx"] = g["bbf_cx"] - g["bolt_c"]
        g["r_bolt_fillet"] = ffr + g["bolt_r"] + g["bolt_t"]
        g["bbf_cy"] = math.sqrt(max(g["r_bolt_fillet"] ** 2 - g["bbf_dx"] ** 2, 0.0)) + g["bolt_c"]
        g["bbf_dy"] = g["bbf_cy"] - g["bolt_c"]
        g["bbf_sx"] = max(g["flange_inner_x"], g["bolt_c"])
        g["bbf_bx"] = min(g["bbf_cx"], g["bolt_c"])
        g["relief_r_low"] = ffr - g["chamfer"]
        g["theta"] = math.atan2(g["bbf_dx"], g["bbf_dy"])  # ray tilt from vertical
        g["sliver"] = g["relief_r_low"] * (1 - math.cos(g["theta"]))
        return g
    raise ValueError(f"no such variant: {U} {type_name} {panel_name}")


def quad(g: dict) -> list[tuple[float, float]]:
    """The four vertices the construction is trying to produce."""
    return [
        (g["bbf_cx"], g["bbf_cy"]),
        (g["bbf_sx"], g["bbf_cy"]),
        (g["bbf_sx"], g["bolt_c"]),
        (g["bolt_c"], g["bolt_c"]),
    ]


def scan() -> list[tuple[float, float]]:
    """(bbf_dx, U) for every valid end-type variant, sorted by bbf_dx."""
    rows = []
    for params, dp in _end_variants():
        if not fv.family_is_valid("bulkhead", dp) or dp.bulkhead.type != fv.BulkheadType.END:
            continue
        ffr = dp.bulkhead_flange.fillet_radius
        face_x = -(
            dp.panel.tolerance + dp.panel.offset + dp.panel.overlap + dp.bulkhead_flange.thickness
        )
        rows.append(((face_x - ffr) - (-dp.bolt.offset), params["U"]))
    return sorted(rows)


def tangency_residuals() -> tuple[int, float, float]:
    """How exactly the fillet center satisfies the two tangencies it is placed by.

    Both are algebraic identities -- distance to the flange face is `flange_fillet_radius` by
    the definition of `bbf_cx`, and distance to the bolt center is `r_bolt_fillet` because
    `bbf_dx² + bbf_dy² = r_bolt_fillet²` -- so the residuals should be rounding and nothing
    else. Checked rather than assumed because the `max(...; 0)` in `bbf_cy` would break the
    second one silently if it ever fired, and this is what would show it.
    """
    n = 0
    worst_flange = worst_boss = 0.0
    for _, dp in _end_variants():
        if not fv.family_is_valid("bulkhead", dp) or dp.bulkhead.type != fv.BulkheadType.END:
            continue
        n += 1
        ffr = dp.bulkhead_flange.fillet_radius
        bolt_c = -dp.bolt.offset
        boss_r = dp.bolt.radius + dp.bolt.thickness
        face_x = -(
            dp.panel.tolerance + dp.panel.offset + dp.panel.overlap + dp.bulkhead_flange.thickness
        )
        cx = face_x - ffr
        dx = cx - bolt_c
        cy = math.sqrt(max((ffr + boss_r) ** 2 - dx**2, 0.0)) + bolt_c
        worst_flange = max(worst_flange, abs((face_x - cx) - ffr))
        worst_boss = max(worst_boss, abs(math.hypot(cx - bolt_c, cy - bolt_c) - (ffr + boss_r)))
    return n, worst_flange, worst_boss


# --------------------------------------------------------------------------- context


def load_context(path: Path) -> dict:
    """The measured snapshot written by `bbf_analysis/measure_bbf_context.py`."""
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- drawing


def _variant(g: dict) -> str:
    return f"U={g['U']:g} {g['type']} {g['panel']}"


def fig_terms(out: Path) -> Path:
    """Every noun the rest of this question uses, drawn once.

    Four panels, left to right, in the order `bolt_flange_fillet()` builds them. The last is the
    measured section of the solid FreeCAD produced, so the first three are checked by it: if
    the block or the wedge were drawn wrong, panel 4 would not match panel 3.
    """
    g = geometry(2.0, "end_anchor", "0mm")
    ctx = load_context(CONTEXT_NOMINAL)
    bc, cx, cy = g["bolt_c"], g["bbf_cx"], g["bbf_cy"]
    sx, bx, ffr, r = g["bbf_sx"], g["bbf_bx"], g["ffr"], g["relief_r_low"]
    # The PLATE level, where the stepped relief is still at its low radius. One step up the
    # chamfer the same solid sections at flange_fillet_radius instead, and panel 4 would then
    # not match panel 3 -- the difference would be the chamfer, not an error.
    built = ctx["levels"]["plate"]["BoltFlangeFillet"][0][0]
    block = [(bx, bc), (sx, bc), (sx, cy), (bx, cy)]
    wedge = [(bx, bc), (bx, cy), (cx, cy)]  # left of the block edge, right of the ray
    region = quad(g)  # what is left after the ray cut
    # The relief cylinder eats the interior angle at (cx, cy), between the edge running to
    # (sx, cy) and the edge running back down the ray to the bolt center.
    a1 = math.atan2(bc - cy, bc - cx)
    sector = [(cx, cy), *map(tuple, arc_points((cx, cy), r, 0.0, a1, 48))]

    pad = 1.6
    window = (min(bx, cx) - pad, bc - pad, sx + pad, cy + pad * 2.4)
    panel_w, gap, left = 150.0, 110.0, 30.0
    tops = 60.0
    first = Frame.fitted(window, panel_w, left, tops)
    svg = Svg(
        left + 4 * panel_w + 3 * gap + 60,
        tops + first.height(window) + 40,
        "the block, the wedge, the quad and the fillet",
    )
    svg.text((8, 16), f"the four nouns, {_variant(g)}, after the fix", "ttl")
    svg.text((8, 31), "plan view, one scale for both axes; dimensions in mm")
    captions = (
        "1. BffBlock, the covering box",
        "2. minus the ray half-plane",
        "3. minus the relief stack",
        "4. the result, as built",
    )
    for i, caption in enumerate(captions):
        to = Frame.fitted(window, panel_w, left + i * (panel_w + gap), tops)
        svg.text((to.ox - 10, tops + to.height(window) + 22), caption)
        if i == 0:
            svg.filled(to.all(block), "fteal", "teal thin")
            svg.offset_dimension(to(bx, cy), to(sx, cy), f"{sx - bx:.3f}", 10, "red thin", "gclbl")
            svg.offset_dimension(to(sx, cy), to(sx, bc), f"{cy - bc:.3f}", 10, "red thin", "gclbl")
            svg.text((to(bx, bc)[0] + 3, to(bx, bc)[1] - 5), "the block", "plbl")
        elif i == 1:
            svg.path(to.all(block), "teal dash", close=True)
            svg.filled(to.all(region), "fpurple", "purple")
            svg.polygon(to.all(wedge), "hred")
            svg.line(to(bc, bc), to(cx, cy), "red")
            svg.text((to(cx, cy)[0] - 3, to(cx, cy)[1] - 7), "the wedge", "gclbl", "end")
            svg.text((to(sx, 0)[0] - 4, to(0, (bc + cy) / 2)[1]), "the quad", "nclbl", "end")
        elif i == 2:
            svg.filled(to.all(region), "fpurple", "purple")
            svg.polygon(to.all(sector), "hred")
            svg.path(to.all(arc_points((cx, cy), ffr, a1, 0.0, 60)), "teal dash")
            svg.dot(to(cx, cy), "hpurple", 2.4)
            svg.text((to(cx, cy)[0] - 3, to(cx, cy)[1] - 6), "fillet center", "nclbl", "end")
            # Both labels beside the panel, on leaders: inside it they cross the dashed arc.
            beside = to(sx, 0)[0] + 12
            cut = to(cx + r * 0.35, cy - r * 0.35)
            svg.callout(cut, (beside, cut[1] + 4), ("the relief cut",), "gclbl", "start")
            arc = to(cx + ffr * math.cos(a1 * 0.5), cy + ffr * math.sin(a1 * 0.5))
            svg.callout(
                arc,
                (beside, arc[1] + 24),
                (f"relief_r_low {r:.2f},", f"then {ffr:.2f} up", "the chamfer"),
                "plbl",
                "start",
            )
        else:
            svg.filled(to.all(built), "fpurple", "purple")
            svg.text((to(sx, 0)[0] - 4, to(0, (bc + cy) / 2)[1]), "the fillet", "nclbl", "end")
    return svg.save(out, "terms.svg")


def fig_context_bulkhead(out: Path) -> Path:
    """The whole bulkhead in plan, with all eight bolt-flange fillets marked.

    Two sections at once: the plate, which is the part's silhouette, and a cut above the plate
    through the standing flange wall and the four corner bosses. The fillet lives in the second,
    in the notch between a boss and the wall.
    """
    g = geometry(1.5, "end_anchor", "0mm")
    ctx = load_context(CONTEXT)
    prm = ctx["params"]
    co, half = prm["corner_offset"], prm["unit_width"] / 2
    plate = ctx["levels"]["plate"]["BulkheadFull"][0]
    stand = ctx["levels"]["flange"]["BulkheadFull"][0]
    fillet = ctx["levels"]["flange"]["BoltFlangeFillet"][0][0]
    window = (-half * 1.05, -half * 1.08, half * 1.05, half * 1.25)
    svg, to = plan.sheet(
        window,
        470,
        "the bolt-flange fillet located in the whole bulkhead",
        (f"where the bolt-flange fillet is, {_variant(g)}",),
        ("two sections of the built solid; the fillets straddle the four bolt holes",),
        (30.0, 30.0),
    )
    svg.region([to.all(w) for w in plate], "face1", holes=True)
    svg.region([to.all(w) for w in plate], "ink thin", holes=True)
    svg.region([to.all(w) for w in stand], "fteal", holes=True)
    svg.region([to.all(w) for w in stand], "teal thin", holes=True)
    copies = [plan.octant_copy(fillet, co, *t) for t in ctx["tiling"]]
    for c in copies:
        svg.filled(to.all(c), "fpurple", "purple")
    # The pair in the +x +y corner, which the next figure zooms into.
    pair = [
        p for t, c in zip(ctx["tiling"], copies, strict=True) if t[1] > 0 and t[2] > 0 for p in c
    ]
    x0, y0, x1, y1 = plan.bbox(pair)
    pad = half * 0.075
    svg.path(plan.rect(to, x0 - pad, y0 - pad, x1 + pad, y1 + pad), "red dash", close=True)
    # Above the outline, between the wall and the width dimension: beside the box it sits on a
    # boss.
    box_top = to((x0 + x1) / 2, y1 + pad)
    svg.callout(box_top, (box_top[0] - 30, to(0, half * 1.05)[1]), ("next figure",), "gclbl")
    svg.offset_dimension(
        to(-half, half * 1.12),
        to(half, half * 1.12),
        f"unit_width {prm['unit_width']:.0f} mm",
        0,
        "red thin",
        "gclbl",
    )
    svg.legend(
        (to.ox + 100, to(0, half * 0.35)[1]),
        (
            ("face1", "ink thin", f"the plate, z = {ctx['levels']['plate']['z']:.2f} mm"),
            (
                "fteal",
                "teal thin",
                f"standing flange and corner bosses, z = {ctx['levels']['flange']['z']:.2f} mm",
            ),
            ("fpurple", "purple", "bolt-flange fillet, two per corner"),
        ),
    )
    return svg.save(out, "context_bulkhead.svg")


def fig_context_octant(out: Path) -> Path:
    """One octant, in the frame every other figure here uses.

    The bulkhead is eight copies of this, so the fillet is built once, here, and the octant mask
    along y = x cuts whatever of it falls on the other side. The dashed box is what the
    construction figures show.
    """
    g = geometry(1.5, "end_anchor", "0mm")
    ctx = load_context(CONTEXT)
    prm = ctx["params"]
    co = prm["corner_offset"]

    def local(w):
        return [(x - co, y - co) for x, y in w]

    plate = [local(w) for w in ctx["levels"]["plate"]["BulkheadSection"][0]]
    stand = [local(w) for w in ctx["levels"]["flange"]["BulkheadSection"][0]]
    fillet = ctx["levels"]["flange"]["BoltFlangeFillet"][0][0]
    block = ctx["levels"]["flange"]["BffBlock"][0][0]
    ox0, oy0, ox1, oy1 = plan.bbox(plate[0] + stand[0])
    window = (ox0 - 3, oy0 - 6, ox1 + 3, oy1 + 4)
    svg, to = plan.sheet(
        window,
        560,
        "the octant the bolt-flange fillet is built in",
        (
            f"the octant the fillet is built in, {_variant(g)}",
            "the bulkhead is eight mirrored copies of this; every figure below uses this frame",
        ),
        ("one solid crossing y = x: the mask keeps this side, its mirror supplies the rest",),
        (40.0, 40.0),
    )
    svg.region([to.all(w) for w in plate], "face1", holes=True)
    svg.region([to.all(w) for w in plate], "ink thin", holes=True)
    svg.region([to.all(w) for w in stand], "fteal", holes=True)
    svg.region([to.all(w) for w in stand], "teal thin", holes=True)
    # The diagonal the octant mask cuts on, which passes through the bolt center.
    svg.line(to(oy0 - 5, oy0 - 5), to(2, 2), "rule")
    svg.text((to(oy0 - 4, 0)[0] + 10, to(0, oy0 - 4)[1] + 4), "octant mask, y = x", "lbl")
    svg.path(to.all(block), "teal dash", close=True)
    svg.filled(to.all(fillet), "fpurple", "purple")
    bc = g["bolt_c"]
    svg.filled(plan.circle(to, (bc, bc), prm["bolt_hole_radius"]), "paper", "ink thin")
    svg.dot(to(bc, bc), "hgreen", 2.4)
    # The construction figures' window.
    zx0, zy0 = min(g["bbf_bx"], bc) - 6.0, bc - 2.6
    zx1, zy1 = g["bbf_sx"] + 3.2, g["bbf_cy"] + 4.6
    svg.path(plan.rect(to, zx0, zy0, zx1, zy1), "red dash", close=True)
    # The labels stand in the open center, clear of the section, on leaders to what they name.
    col = to(ox0, 0)[0] + 0.42 * (to(zx0, 0)[0] - to(ox0, 0)[0])
    svg.callout(to(zx0, zy1), (col, to(0, zy1)[1] - 8), ("the construction figures",), "gclbl")
    fil = to(g["bbf_bx"], g["bbf_cy"] - 1.0)
    svg.callout(fil, (col, fil[1] + 4), ("BoltFlangeFillet",), "nclbl")
    svg.text((col, fil[1] + 17), "and the BffBlock it starts from", "plbl", "end")
    hole = to(bc - prm["bolt_hole_radius"], bc)
    svg.callout(hole, (col, hole[1] + 4), ("bolt hole",), "xlbl")
    svg.text((to(ox1, 0)[0] - 8, to(0, oy1)[1] - 6), "flange wall", "plbl", "end")
    return svg.save(out, "context_octant.svg")


def _construction(out: Path, name: str, g: dict, fixed: bool) -> Path:
    """The whole construction in plan: block, ray, relief stack, resulting quad.

    Drawn at one scale for both axes -- the region really is this tall and thin.
    """
    bc, cx, cy = g["bolt_c"], g["bbf_cx"], g["bbf_cy"]
    sx, rbf, ffr = g["bbf_sx"], g["r_bolt_fillet"], g["ffr"]
    blk_x = g["bbf_bx"] if fixed else cx
    window = (min(blk_x, bc) - 6.0, bc - 3.4, sx + 3.2, cy + 4.0)
    head = [
        f"U={g['U']:g} {g['type']}, {g['panel']} panel",
        f"bbf_dx {g['bbf_dx']:.3f} mm, ray {math.degrees(g['theta']):.3f}° off vertical",
    ]
    if fixed:
        head.append("block starts at min(bbf_cx; bolt_c)")
    svg, to = plan.sheet(
        window,
        460,
        f"bolt-flange fillet construction, {_variant(g)}",
        tuple(head),
        margin=(60.0, 110.0),
    )
    top = window[3]
    with plan.view(svg, to, window):
        _construction_geometry(svg, to, g, blk_x, window)
    # Labels, outside the clip so none is cut at the window's edge.
    # The ring's own bottom is far below the view, so its label goes where the arc enters it.
    ring_r = g["bolt_r"] + g["bolt_t"]
    ring_x = window[0] + 0.12 * (window[2] - window[0])
    ring_y = bc + math.sqrt(max(ring_r**2 - (ring_x - bc) ** 2, 0.0))
    svg.text((to(ring_x, 0)[0] + 4, to(0, ring_y)[1] + 18), "bolt ring", "xlbl")
    a1 = math.radians(104)
    end = to(bc + rbf * math.cos(a1), bc + rbf * math.sin(a1))
    column = (to(cx - ffr, 0)[0] - 8, to(0, cy)[1] + 40)
    svg.callout(end, column, (f"r_bolt_fillet {rbf:.2f}",), "xlbl")
    svg.text((to(sx, 0)[0] + 5, to(0, cy)[1] - 6), "BffBlock", "plbl")
    fx = g["flange_inner_x"]
    svg.text((to(fx, 0)[0] + 4, to(0, top)[1] + 12), "flange_inner_x", "lbl")
    svg.text((to(cx, 0)[0] - 4, to(0, top)[1] + 12), "bbf_cx", "nclbl", "end")
    mid = to(bc + (cx - bc) * 0.55, bc + (cy - bc) * 0.55)
    svg.text((mid[0] - 7, mid[1]), "ray edge", "gclbl", "end")
    svg.text((to(bc, 0)[0] - 9, to(0, bc)[1] + 4), "bolt center", "xlbl", "end")
    clear = to(cx - ffr, 0)[0] - 8
    svg.text((clear, to(0, cy)[1] - 3), "fillet center", "nclbl", "end")
    svg.text(
        (clear, to(0, cy)[1] + 11), f"relief r {ffr:.2f} / {g['relief_r_low']:.2f}", "plbl", "end"
    )
    svg.offset_dimension(
        to(sx, cy), to(sx, bc), f"bbf_dy {g['bbf_dy']:.3f}", 40, "red thin", "gclbl"
    )
    svg.offset_dimension(
        to(cx, bc), to(bc, bc), f"bbf_dx {g['bbf_dx']:.3f}", 30, "red thin", "gclbl"
    )
    return svg.save(out, name)


def _construction_geometry(svg: Svg, to: Frame, g: dict, blk_x: float, window: plan.Window) -> None:
    """The construction's shapes, unlabeled."""
    bc, cx, cy = g["bolt_c"], g["bbf_cx"], g["bbf_cy"]
    sx, rbf, ffr = g["bbf_sx"], g["r_bolt_fillet"], g["ffr"]
    bot, top = window[1], window[3]
    # Context: the bolt hole and the ring of material around it.
    svg.filled(plan.circle(to, (bc, bc), g["bolt_r"]), "face2", "ink thin")
    svg.path(plan.circle(to, (bc, bc), g["bolt_r"] + g["bolt_t"]), "green", close=True)
    # The arc the fillet center is required to lie on.
    a0, a1 = math.radians(72), math.radians(104)
    svg.path(to.all(arc_points((bc, bc), rbf, a0, a1, 40)), "ghost")
    # The block the construction starts from -- this is what the fix moves -- and the region the
    # construction is meant to produce.
    svg.path(plan.rect(to, blk_x, bc, sx, cy), "teal dash", close=True)
    svg.filled(to.all(quad(g)), "fpurple", "purple")
    # The flange face, and the fillet's construction line one radius outboard of it.
    fx = g["flange_inner_x"]
    svg.line(to(fx, bot), to(fx, top), "rule")
    svg.line(to(cx, bot), to(cx, top), "rule")
    # The ray: bolt center through fillet center, extended as the half-plane's near edge.
    svg.line(to(bc, bc), to(bc + (cx - bc) * 1.26, bc + (cy - bc) * 1.26), "red")
    # The relief stack, centered on the fillet center.
    svg.filled(plan.circle(to, (cx, cy), ffr), "fteal", "teal thin")
    svg.path(plan.circle(to, (cx, cy), g["relief_r_low"]), "teal dash", close=True)
    # The two centers.
    svg.dot(to(bc, bc), "hgreen", 2.8)
    svg.dot(to(cx, cy), "hpurple", 2.8)


def fig_construction_nominal(out: Path) -> Path:
    return _construction(out, "construction_nominal.svg", geometry(2.0, "end_anchor", "0mm"), False)


def fig_construction_near(out: Path) -> Path:
    return _construction(out, "construction_near.svg", geometry(1.5, "end_anchor", "0mm"), False)


def _sliver(out: Path, name: str, fixed: bool) -> Path:
    """True scale at the fillet center. The defect is not visible here, and that is the point.

    At 1.118 degrees against a 1.5 mm circle, no honest drawing can show the residue. This figure
    shows the *concurrency* -- three constructions meeting at one vertex -- which is what is
    wrong and which is perfectly visible. `fig_residue_detail` exaggerates the angle to show the
    consequence, and says so.
    """
    g = geometry(1.5, "end_anchor", "0mm")
    cx, cy = g["bbf_cx"], g["bbf_cy"]
    r, ffr, th = g["relief_r_low"], g["ffr"], g["theta"]
    blk_x = g["bbf_bx"] if fixed else cx
    half = ffr * 1.5
    window = (min(blk_x, cx) - half, cy - half * 1.25, cx + half, cy + half * 0.72)
    title = "after the fix" if fixed else "the concurrency"
    note = (
        "the cut is transversal: it removes a real triangle"
        if fixed
        else "the ray only touches the block here, it does not cross it"
    )
    svg, to = plan.sheet(
        window,
        460,
        f"{title} at the fillet center",
        (f"{title}, true scale, {_variant(g)}",),
        (note,),
        (170.0, 190.0),
    )
    ex, ey = cx - r * math.sin(th), cy - r * math.cos(th)
    with plan.view(svg, to, window):
        # The block, whose left edge is what the fix moves.
        svg.path(plan.rect(to, blk_x, cy - half * 2, cx + half * 2, cy), "teal dash", close=True)
        svg.filled(plan.circle(to, (cx, cy), ffr), "fteal", "teal thin")
        svg.path(plan.circle(to, (cx, cy), r), "teal dash", close=True)
        length = half * 2.6
        svg.line(
            to(cx + length * math.sin(th), cy + length * math.cos(th)),
            to(cx - length * math.sin(th), cy - length * math.cos(th)),
            "red",
        )
        # Where the ray leaves the low relief cylinder -- the vertex the section really has.
        svg.dot(to(ex, ey), "hred", 2.4)
        svg.dot(to(cx, cy), "hpurple", 3.0)
    # Every label stands clear of the outer relief circle, on a leader to what it names.
    left = to(cx - ffr, 0)[0] - 14
    right = to(cx + ffr, 0)[0] + 14
    svg.callout(
        to(ex, ey), (left, to(ex, ey)[1] + 22), (f"ray exits at ({ex:.4f}, {ey:.4f})",), "gclbl"
    )
    center = to(cx, cy)
    if fixed:
        edge = to(blk_x, cy - ffr * 1.15)
        svg.callout(
            edge, (left, edge[1] + 4), (f"block edge, now {abs(cx - blk_x):.3f} mm clear",), "plbl"
        )
        svg.callout(
            center, (right, center[1] - 34), ("fillet center:", "on the ray only"), "nclbl", "start"
        )
        # The gap is far narrower than its label, so the dimension carries none and the value
        # is written beside it.
        y = cy - ffr * 1.3
        svg.offset_dimension(to(cx, y), to(blk_x, y), "", 0, "red thin", "gclbl")
        svg.callout(
            to((cx + blk_x) / 2, y),
            (right, to(0, y)[1] + 4),
            (f"bbf_dx {g['bbf_dx']:.3f}",),
            "gclbl",
            "start",
        )
    else:
        svg.callout(
            center,
            (right, center[1] - 34),
            ("block corner, ray and relief", "center: all three at one point"),
            "nclbl",
            "start",
        )
    return svg.save(out, name)


def fig_concurrency(out: Path) -> Path:
    return _sliver(out, "concurrency.svg", False)


def fig_concurrency_fixed(out: Path) -> Path:
    return _sliver(out, "concurrency_fixed.svg", True)


def fig_residue_detail(out: Path) -> Path:
    """Why the cut is tangential: the wedge it removes lies entirely outside the block.

    **There is no sliver in exact arithmetic, and saying otherwise would be wrong.** With the
    block starting at `bbf_cx`, every point of the ray below the fillet center is to the left of
    the block, so the half-plane removes nothing at all -- it touches the block along a single
    point, its corner, which is also where the relief cylinder is centered. The 0.000335 mm
    fold-back edge and the negative-area face are OCCT's artifacts of that tangential contact,
    not geometry anyone modeled.

    The angle is exaggerated, and captioned as such, because at 1.118 degrees the wedge and the
    block edge are one line on any page.
    """
    g = geometry(1.5, "end_anchor", "0mm")
    r, th = g["relief_r_low"], g["theta"]
    ta = th * EXAGGERATION
    span = r * 1.9
    window = (-span * 0.62, -span * 1.2, span * 0.62, span * 0.30)
    svg, to = plan.sheet(
        window,
        420,
        "the tangential contact at the fillet center",
        (
            f"the cut only touches: angle exaggerated {EXAGGERATION:.0f}×",
            f"true angle {math.degrees(th):.3f}°. The wedge is real but lies outside the block,",
            "so the half-plane removes nothing and contact is a single point.",
        ),
        (f"OCCT emits a {FOLD_BACK_MM:.6f} mm fold-back edge and a negative-area face there.",),
        (60.0, 60.0),
    )
    with plan.view(svg, to, window):
        block = [(0, 0), (span, 0), (span, -span * 1.2), (0, -span * 1.2)]
        svg.path(to.all(block), "teal dash", close=True)
        wedge = [(0, 0), (0, -span * 1.2), (-span * 1.2 * math.tan(ta), -span * 1.2)]
        svg.polygon(to.all(wedge), "hred")
        arc = arc_points((0, 0), r, math.radians(-150), math.radians(-30), 60)
        svg.path(to.all(arc), "teal")
        svg.dot(to(0, 0), "hpurple", 3.4)
    svg.text(to(span * 0.32, -span * 0.95), "BffBlock", "plbl", "middle")
    svg.notes(
        to(-span * 0.32, -span * 0.95),
        ("where the wedge", "would be: entirely", "outside the block"),
        "gclbl",
        anchor="middle",
    )
    svg.text((to(0, -r)[0] + 8, to(0, -r)[1] + 14), f"relief_r_low {r:.2f}", "plbl")
    svg.text(
        (to(0, 0)[0], to(0, 0)[1] - 10),
        "block corner = fillet center = relief center",
        "nclbl",
        "middle",
    )
    return svg.save(out, "residue_detail.svg")


def fig_scan(out: Path) -> Path:
    """bbf_dx for every valid end-type variant, sorted, with the unstable band marked."""
    rows = scan()
    near = sum(1 for dx, _ in rows if abs(dx) < UNSTABLE_MM)
    lo = math.floor(min(dx for dx, _ in rows)) - 0.5
    hi = math.ceil(max(dx for dx, _ in rows)) + 0.5
    svg = Svg(620, 420, f"bbf_dx across all {len(rows)} valid end-type variants")
    svg.text(
        (8, 16),
        f"bbf_dx across all {len(rows)} valid end-type variants: {near} within "
        f"{UNSTABLE_MM:.1f} mm of zero",
        "ttl",
    )
    chart = Axes(svg, (60, 50, 540, 300), (0, len(rows)), (lo, hi))
    svg.rect(
        (chart.left, chart.y(UNSTABLE_MM)),
        chart.width,
        chart.y(-UNSTABLE_MM) - chart.y(UNSTABLE_MM),
        "fred",
    )
    for i, (dx, _) in enumerate(rows):
        y0, y1 = sorted((0.0, dx))
        bad = abs(dx) < UNSTABLE_MM
        svg.filled(
            [
                chart.at(i + 0.12, y0),
                chart.at(i + 0.88, y0),
                chart.at(i + 0.88, y1),
                chart.at(i + 0.12, y1),
            ],
            "fred" if bad else "fpurple",
            "red thin" if bad else "purple thin",
        )
    chart.level(0.0, "axis")
    chart.y_ticks(range(math.ceil(lo), math.floor(hi) + 1), "{:+d}".format)
    chart.frame()
    chart.y_title("bbf_dx, mm")
    chart.x_title("one bar per swept variant, sorted", 20)
    svg.text(chart.at(len(rows) * 0.30, UNSTABLE_MM), f"  |bbf_dx| < {UNSTABLE_MM:g} mm", "gclbl")
    return svg.save(out, "scan.svg")


FIGURES = (
    fig_construction_nominal,
    fig_construction_near,
    fig_concurrency,
    fig_concurrency_fixed,
    fig_residue_detail,
    fig_scan,
    fig_context_bulkhead,
    fig_context_octant,
    fig_terms,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of OQ-DES-B14 into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
