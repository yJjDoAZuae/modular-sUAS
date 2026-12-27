"""Diagrams for OQ-ARCH-13 -- the flange chamfer, shown on the bulkhead it belongs to.

OQ-ARCH-13 asks whether the flange chamfer belongs in the same piece of work as the bulkhead's
four rounded corners. A reader cannot judge that without seeing what the feature is and where it
sits, so both are drawn, traced from the assembled part rather than sketched.

    where           the whole bulkhead in plan, with the chamfer's run marked on it and the
                    cutting plane of the next figure shown
    section         the flange sawn through square, with the chamfer picked out in the profile
    rounded_corner  one of the four rounded corners, and the two surfaces it has to touch

The first two read a snapshot written by `chamfer_analysis/measure_chamfer_context.py`; re-run
that if the bulkhead moves, or these will keep showing the old shape while still looking
authoritative. The third is drawn from the parameter derivation, which is right for it: that
feature's position *is* arithmetic. Millimeters throughout, the OpenSCAD path's unit, in which
the snapshot records the built solid.

    uv run python src/Fuselage/tools/draw_flange_chamfer.py [--out DIR]

writes SVGs into doc/architecture/img/flange_chamfer/. The tests check every figure for
labels that overlap or run off the page (`figures.labels`): an earlier version of these
drawings shipped with its text piled on top of itself.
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

IMG_DIR = _HERE.parents[2] / "doc" / "architecture" / "img" / "flange_chamfer"
SNAPSHOT = _HERE / "chamfer_analysis" / "context_U1.0_end_bolt_3_16in.json"
#: The variant the snapshot was measured on, which the rounded-corner figure also draws.
VARIANT = (1.0, "end_bolt", "3/16in")
SQ2 = math.sqrt(2.0)


def load_snapshot(path: Path = SNAPSHOT) -> dict:
    """The measured snapshot written by `chamfer_analysis/measure_chamfer_context.py`."""
    return json.loads(path.read_text(encoding="utf-8"))


def geometry(U: float = VARIANT[0], type_name: str = VARIANT[1], panel_name: str = VARIANT[2]):
    """The quantities the rounded corner is placed from, by the real parameter derivation."""
    printer = fv.null_printer_settings()
    axes = fv.axes("panel_variants.csv", "bulkhead_type_variants.csv", "bulkhead_size_variants.csv")
    for params in fv.flatten_param_space(fv.read_all_param_axes(axes)):
        if (
            params["U"] != U
            or params["bulkhead_type_name"] != type_name
            or params["panel_name"] != panel_name
        ):
            continue
        dp = fv.derived_parameters(U, 1.0, params, printer, True)
        return {
            "wall": dp.bulkhead_flange.thickness,
            "radius": dp.bulkhead_flange.fillet_radius,
            "bolt_offset": dp.bolt.offset,
            "boss": dp.bolt.radius + dp.bolt.thickness,
        }
    raise ValueError(f"no such variant: U={U} {type_name} {panel_name}")


def rounded_corner(g: dict) -> dict:
    """Where the rounded corner sits: tangent to the bolt boss and to one face of the wall.

    The wall runs along the diagonal through the bolt center, `wall` thick, and the corner of
    radius `r` touches the boss (radius `boss`) and the wall face half a wall out. Its center is
    then `r + boss` from the bolt and `r + wall / 2` from the diagonal, which fixes it.
    """
    r, boss, wall = g["radius"], g["boss"], g["wall"]
    bolt = -g["bolt_offset"]
    a = r + wall / 2
    along = math.sqrt((r + boss) ** 2 - a**2)
    cx, cy = bolt + (along - a) / SQ2, bolt + (along + a) / SQ2
    k = r + boss
    return {
        "bolt": bolt,
        "center": (cx, cy),
        "on_boss": (bolt + (cx - bolt) * boss / k, bolt + (cy - bolt) * boss / k),
        "on_wall": (cx + r / SQ2, cy - r / SQ2),
    }


def _variant() -> str:
    U, type_name, panel_name = VARIANT
    return f"U={U:g} {type_name} {panel_name}"


def fig_where(out: Path) -> Path:
    """The whole bulkhead in plan, with the chamfer's run marked and the saw cut shown."""
    ctx = load_snapshot()
    x0, y0, x1, y1 = plan.bbox(p for w in ctx["plan"] for p in w)
    pad = (x1 - x0) * 0.08
    window = (x0 - pad, y0 - pad, x1 + pad, y1 + pad * 2.4)
    svg, to = plan.sheet(
        window,
        440,
        "where the flange chamfer runs on the bulkhead",
        (f"where the flange chamfer runs, {_variant()}",),
        ("the whole bulkhead from above",),
        (40.0, 40.0),
    )
    outline = [to.all(w) for w in ctx["plan"]]
    svg.region(outline, "face2", holes=True)
    svg.region(outline, "ink thin", holes=True)
    for w in ctx["run"]:
        svg.filled(to.all(w), "fpurple", "purple")
    # The turn toward the bolt is the part of the run a reader is least likely to expect, so it
    # is marked rather than left to be inferred from the shaded L.
    prm = ctx["params"]
    bolt = prm["corner_offset"] + prm["bolt_c"]
    svg.dot(to(bolt, bolt), "hgreen", 3.0)
    xc = ctx["section_x"]
    svg.line(to(xc, y0 - pad * 0.5), to(xc, y1 + pad * 0.6), "red dash")
    svg.text((to(xc, 0)[0], to(0, y0 - pad * 0.5)[1] + 13), "sawn through here,", "gclbl", "middle")
    svg.text(
        (to(xc, 0)[0], to(0, y0 - pad * 0.5)[1] + 26), "for the next figure", "gclbl", "middle"
    )
    rx0, ry0, rx1, ry1 = plan.bbox(p for w in ctx["run"] for p in w)
    run_top = to(rx0 + (rx1 - rx0) * 0.3, ry1)
    svg.callout(
        run_top,
        (to(x0, 0)[0] + 30, to(0, y1 + pad * 1.6)[1]),
        (
            "the chamfer follows the inside of the flange",
            "right around the part, and turns in to the bolt",
        ),
        "nclbl",
        "start",
    )
    svg.callout(
        to(bolt, bolt),
        (to(xc, 0)[0] + 10, to(bolt, bolt)[1] + 40),
        ("to the bolt",),
        "xlbl",
        "start",
    )
    svg.offset_dimension(
        to(x0, y0),
        to(x1, y0),
        f"{x1 - x0:.0f} mm across",
        -pad * 0.4 * to.scale,
        "red thin",
        "gclbl",
    )
    return svg.save(out, "where.svg")


def fig_section(out: Path) -> Path:
    """The flange sawn through square, with the chamfer picked out."""
    ctx = load_snapshot()
    prm = ctx["params"]
    wires = [w for w in ctx["section"] if max(p[0] for p in w) > 0]
    x0, y0, x1, y1 = plan.bbox(p for w in wires for p in w)
    w, h = x1 - x0, y1 - y0
    window = (x0 - w * 0.45, y0 - h * 0.22, x1 + w * 0.25, y1 + h * 0.08)
    svg, to = plan.sheet(
        window,
        300,
        "the flange sawn through, with the chamfer picked out",
        (f"the flange sawn through square, {_variant()}",),
        (),
        (200.0, 60.0),
    )
    for wire in wires:
        svg.filled(to.all(wire), "face2", "ink thin")
    for wire in ctx["piece"]:
        svg.filled(to.all(wire), "fpurple", "purple")
    face, plate = x1, prm["plate_thickness"]
    bev, wall = prm["flange_chamfer"], prm["flange_thickness"]
    top, inner = plate + bev, face - wall
    svg.line(to(inner - bev, plate), to(inner, top), "red")
    for p in ((inner, top), (inner - bev, plate)):
        svg.dot(to(*p), "hpurple", 2.6)
    left = to(x0, 0)[0] - 12
    svg.callout(
        to(x0 + (inner - bev - x0) * 0.4, plate * 0.5),
        (left, to(0, plate * 0.5)[1] + 4),
        (f"the plate, {plate:.1f} mm thick",),
        "lbl",
    )
    svg.callout(
        to(face - wall * 0.5, y1 - h * 0.15),
        (left, to(0, y1 - h * 0.15)[1] + 4),
        (f"the flange, {wall:.1f} mm thick,", f"standing {h:.0f} mm up"),
        "lbl",
    )
    svg.callout(
        to(inner - bev * 0.35, plate + bev * 0.4),
        (left, to(0, top + h * 0.22)[1]),
        ("the chamfer fills this inside corner,", f"at 45°, {bev:.1f} mm each way"),
        "nclbl",
    )
    svg.offset_dimension(to(face, top), to(face, y0), f"{top:.1f} mm up", 24, "red thin", "gclbl")
    svg.offset_dimension(
        to(face, y0), to(inner - bev, y0), f"{wall + bev:.1f} mm in", 22, "red thin", "gclbl"
    )
    return svg.save(out, "section.svg")


def fig_rounded_corner(out: Path) -> Path:
    """One rounded corner, and the two surfaces it has to touch."""
    g = geometry()
    c = rounded_corner(g)
    r, boss, wall, bolt = g["radius"], g["boss"], g["wall"], c["bolt"]
    cx, cy = c["center"]
    pad = boss + 2 * r + 3.4
    window = (bolt - pad, bolt - pad * 0.68, bolt + pad, bolt + pad * 1.12)
    svg, to = plan.sheet(
        window,
        380,
        "a rounded corner and the two surfaces it touches",
        (f"a rounded corner and what fixes it, {_variant()}",),
        ("its center is the one point that is r from both surfaces",),
        (40.0, 230.0),
    )
    off = wall / 2 / SQ2
    reach = pad * 1.2
    with plan.view(svg, to, window):
        for s in (-1, 1):
            svg.line(
                to(bolt + s * off - reach / SQ2, bolt - s * off - reach / SQ2),
                to(bolt + s * off + reach / SQ2, bolt - s * off + reach / SQ2),
                "teal",
            )
        svg.path(plan.circle(to, (bolt, bolt), boss), "green", close=True)
        svg.filled(plan.circle(to, (cx, cy), r), "fpurple", "purple")
    svg.dot(to(bolt, bolt), "hgreen", 2.6)
    svg.dot(to(cx, cy), "hpurple", 2.8)
    for p in (c["on_boss"], c["on_wall"]):
        svg.dot(to(*p), "hred", 3.2)
    right = to(window[2], 0)[0] + 12
    svg.callout(
        to(cx + r * 0.5, cy + r * 0.5),
        (right, to(0, cy + r)[1]),
        (f"a rounded corner, radius {r:.1f} mm",),
        "nclbl",
        "start",
    )
    svg.callout(
        to(*c["on_wall"]),
        (right, to(*c["on_wall"])[1] + 18),
        ("it must touch both;", "that is what fixes it"),
        "gclbl",
        "start",
    )
    boss_at = to(bolt + boss * math.cos(-0.6), bolt + boss * math.sin(-0.6))
    below = svg.callout(
        boss_at,
        (right, boss_at[1] + 20),
        ("the raised boss", "around a bolt hole"),
        "xlbl",
        "start",
    )
    # The last label in the column, under the boss's, with its leader to the outer wall face.
    wall_at = to(bolt + off - pad * 0.5 / SQ2, bolt - off - pad * 0.5 / SQ2)
    svg.callout(wall_at, (right, below + 12), (f"a wall {wall:.1f} mm thick",), "plbl", "start")
    return svg.save(out, "rounded_corner.svg")


FIGURES = (fig_where, fig_section, fig_rounded_corner)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of OQ-ARCH-13 into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
