"""The corner/bulkhead joint drawn from the built solids, four views per case.

Regenerates `doc/design/corner_bulkhead_joint.md` and the 24 SVGs beside it. The drawings
are traced from geometry FreeCAD actually built -- `joint_analysis/measure_corner_joint.py`
sections the corner and the bulkhead at the same height in the same frame and writes what it
finds to `joint_analysis/case_*.json`. Nothing here evaluates the design equations, which is
the point: an equation and the solid it is supposed to produce disagreeing is exactly the
class of defect this was built to find, and it found one (OQ-DES-B13). Millimeters
throughout, the OpenSCAD path's unit, in which the snapshots record the built solids.

    uv run python src/Fuselage/tools/draw_corner_joint.py [--out DIR]

writes the SVGs into doc/design/img/corner_joint/ (or DIR) and the document beside them; the
tests check that the committed document is the one this writes.

**Regenerate the measured data first if the geometry moved.** The JSON under
`joint_analysis/` is a snapshot of built solids, not a live query, so a change to the corner
or the bulkhead leaves these drawings showing the old shape while still looking
authoritative.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from doc_check import slug  # noqa: E402
from figures import figure_set, plan  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.svg import Svg  # noqa: E402

DATA_DIR = _HERE / "joint_analysis"
CASES = DATA_DIR / "cases.json"
DOC_PATH = _HERE.parents[2] / "doc" / "design" / "corner_bulkhead_joint.md"
IMG_DIR = DOC_PATH.parent / "img" / "corner_joint"
#: The images' path as the document links them.
IMG_LINK = "img/corner_joint"
VIEW_TITLES = (
    "the joint in section",
    "the junction as built",
    "flat face, close up",
    "diagonal face, close up",
)
#: The view's width and the label columns' margins either side, in page units.
VIEW_PX = 380.0
MARGIN = (200.0, 200.0)
#: Points along the mold line's arc.
ARC_POINTS = 240


# --------------------------------------------------------------------------- the joint


def crossing(D: dict) -> float:
    """Where the mold line meets the flange face, as an x in the corner-local frame."""
    cr, r = D["params"]["corner_radius"], D["flange_r"]
    return -math.sqrt(max(cr * cr - r * r, 0.0))


def panel(D: dict) -> dict:
    """The panel envelope. There is no panel solid anywhere in the project, so where the panel
    sits inside the corner's rebate is a design statement, not something the geometry fixes.

    The panel is spaced off the flange face by panel_tolerance, so:

        inner  = flange_r + panel_tolerance   = corner_radius - panel_thickness
        outer  = inner + panel_thickness      = corner_radius, flush with the mold line
        edge   = -panel_offset                rebate ends one panel_tolerance inboard of it

    An earlier version of this drawing rested the panel on the flange face and put its outer
    surface one panel_tolerance BELOW the mold line. That was an assumption, and it was wrong:
    the skin finishes flush, and the tolerance is the gap underneath it."""
    p = D["params"]
    inner = D["flange_r"] + p["panel_tolerance"]
    return {
        "edge": -p["panel_offset"],
        "pocket_end": -p["panel_offset"] + p["panel_tolerance"],
        "seat": D["flange_r"],
        "inner": inner,
        "outer": inner + p["panel_thickness"],
    }


def corner_edge(D: dict) -> float:
    """Where the corner's material actually ends along the flange face -- whichever of the
    circle and the rectangular extension reaches further out, never past the mask at flat_x.
    Checked against the built corner on cases A, D, E and B."""
    return max(D["flat_x"], min(crossing(D), D["rect_edge"]))


def binds(D: dict) -> str:
    """Which of the corner's three features is outermost at the flange face."""
    ce = corner_edge(D)
    if abs(ce - D["flat_x"]) < 1e-9:
        return "mask, at flat_x"
    if abs(ce - D["rect_edge"]) < 1e-9:
        return "rectangular extension"
    return "circle"


def greeble_r(D: dict) -> float:
    p = D["params"]
    return (
        p["longeron_radius"]
        + p["longeron_tolerance"]
        + p["greeble_thickness"]
        + p["greeble_tolerance"]
    )


def flats(D: dict) -> tuple[float, float]:
    """flat_offset and flat_y, the corner's diagonal face."""
    p = D["params"]
    t_long = p["longeron_radius"] + p["longeron_tolerance"] + p["extrusion_width"]
    t_panel = (p["panel_overlap"] + p["panel_offset"]) - D["flange_r"]
    fo = -max(t_long, t_panel)
    return fo, fo - D["flat_x"]


def load_cases(path: Path = CASES) -> list[tuple[dict, str, str, str, str]]:
    """Each case's snapshot with its tag, title, subtitle and note, from the case index."""
    index = json.loads(path.read_text(encoding="utf-8"))
    return [
        (json.loads((path.parent / f).read_text(encoding="utf-8")), tag, title, sub, note)
        for f, tag, title, sub, note in index
    ]


# --------------------------------------------------------------------------- drawing


def _legend(D: dict, *keys: str) -> list[tuple[str, str, str]]:
    t = D.get("test_tol", 0.0)
    rows = {
        "corner": ("fpurple", "purple", f"the corner, its faces pulled back by {t:.3f}"),
        "as_built": ("paper", "red dash", "the corner as built at 0, outline"),
        "bulkhead": ("face2", "ink thin", "the bulkhead, cut at 0"),
        "panel": ("fgreen", "green thin", "the panel envelope (no panel solid exists)"),
        "mold": ("paper", "green", "the mold line, at corner_radius"),
        "tool": ("paper", "teal dash", "the outline of the tool that cuts the bulkhead"),
    }
    return [rows[k] for k in keys]


def _panel_key(pn: dict) -> tuple[str, ...]:
    """The panel's legend row, for a case that has a panel."""
    return ("panel",) if pn["outer"] > pn["inner"] else ()


def _faces(svg: Svg, to: Frame, faces: list, fill: str, stroke: str) -> None:
    """Faces, each `[outer, hole, ...]`, filled with their holes left open."""
    for f in faces:
        outline = [to.all(w) for w in f]
        svg.region(outline, fill, holes=True)
        svg.region(outline, stroke, holes=True)


def _outline(svg: Svg, to: Frame, faces: list, cls: str) -> None:
    for f in faces:
        for w in f:
            svg.path(to.all(w), cls, close=True)


def _mold(svg: Svg, to: Frame, window: plan.Window, cr: float) -> None:
    """The mold line, the circle of radius `corner_radius`, over the window's height."""
    _, y0, _, y1 = window
    ys = [y0 + (y1 - y0) * i / ARC_POINTS for i in range(ARC_POINTS + 1)]
    pts = [(-math.sqrt(cr * cr - y * y), y) for y in ys if abs(y) < cr]
    if len(pts) > 1:
        svg.path(to.all(pts), "green")


def _mid(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def _common(svg: Svg, to: Frame, window: plan.Window, D: dict, body: str) -> None:
    """What every close view draws first: the corner at the test value, its outline as built
    at 0 over it, and the bulkhead (`body`, the section as built)."""
    _faces(svg, to, D.get("corner_fixed", D["corner"]), "fpurple", "purple")
    _faces(svg, to, D[body], "face2", "ink thin")
    _outline(svg, to, D["corner"], "red dash")


def joint_view(D: dict, title: str) -> Svg:
    """The joint in section: corner, bulkhead, panel envelope and mold line, every clearance
    marked."""
    p = D["params"]
    cr, fr = p["corner_radius"], D["flange_r"]
    fx, re_ = D["flat_x"], D["rect_edge"]
    pn = panel(D)
    fo, fy = flats(D)
    fxt, fot = D.get("flat_x_t", fx), D.get("flat_offset_t", fo)
    t = D.get("test_tol", 0.0)
    xc = crossing(D)
    window = (min(fx, xc) - 1.5, -1.5, cr * 1.08, cr * 1.08)
    x0, y0, x1, y1 = window
    svg, to = plan.sheet(
        window,
        VIEW_PX,
        title,
        (),
        (f"corner_tolerance {t:.3f} mm is a test value, to make it visible; the sweep uses 0",),
        MARGIN,
        _legend(D, "corner", "as_built", "bulkhead", *_panel_key(pn), "mold"),
    )
    has_panel = pn["outer"] > pn["inner"]
    with plan.view(svg, to, window):
        _common(svg, to, window, D, "built")
        if has_panel:
            svg.filled(
                plan.rect(to, x0 - 1, pn["inner"], pn["edge"], pn["outer"]), "fgreen", "green thin"
            )
        _mold(svg, to, window, cr)
        svg.line(to(x0, fr), to(x1, fr), "ghost dash")
        svg.line(to(fx, y0), to(fx, y1), "rule")
        svg.line(to(re_, y0), to(re_, y1), "purple thin dash")
        svg.line(to(fx, fy), to(fo, 0.0), "purple thick")
        svg.line(to(fxt, fot - fxt), to(fot, 0.0), "teal thin dash")
    gr = to(0, greeble_r(D))
    svg.ring(gr, "red", 4.5)
    items: list[plan.Callout] = [
        (to(x1 - (x1 - x0) * 0.02, fr), ("flange face",), "lbl"),
        (to(fx, y0 + (y1 - y0) * 0.04), ("flat_x",), "lbl"),
        (to(re_, y0 + (y1 - y0) * 0.08), ("rect_edge",), "nclbl"),
        (gr, (f"greeble clearance {p['greeble_tolerance']:.3f}",), "gclbl"),
        (to(*_mid((fx, fy), (fo, 0.0))), (f"diagonal face, clear by {t:.3f}",), "nclbl"),
    ]
    if has_panel:
        pt = p["panel_tolerance"]
        items += [
            (to((x0 + pn["edge"]) / 2, (pn["inner"] + pn["outer"]) / 2), ("panel",), "plbl"),
            (
                to(pn["edge"], (pn["seat"] + pn["inner"]) / 2),
                ("panel stands off by", f"panel_tolerance {pt:.3f}"),
                "lbl",
            ),
            (
                to((pn["edge"] + pn["pocket_end"]) / 2, pn["outer"]),
                ("rebate ends", f"panel_tolerance {pt:.3f}", "past the panel's edge"),
                "lbl",
            ),
        ]
    if x0 < xc < x1:
        svg.dot(to(xc, fr), "hgreen", 4.5)
        items.append((to(xc, fr), ("the mold line meets", "the flange face"), "xlbl"))
    plan.annotate(svg, to, window, items)
    return svg


def junction(D: dict, title: str) -> Svg:
    """The junction as built, at the scale of the step in the interface."""
    p = D["params"]
    cr, fr = p["corner_radius"], D["flange_r"]
    fx, re_ = D["flat_x"], D["rect_edge"]
    fxt = D.get("flat_x_t", fx)
    tx0, rr = D["built_x0"], D["built_r"]
    ce = corner_edge(D)
    pn = panel(D)
    # Size the window so the mold line is actually in it. The arc can sit half a millimeter
    # below the flange face at this x, which a window scaled to the 0.01 mm step cannot reach,
    # so take the arc's depth over the x span and grow the window to match.
    w = 0.42
    lo = min(fx, tx0) - w * 0.22
    y0 = y1 = fr
    for _ in range(2):
        arc_lo = math.sqrt(max(cr * cr - lo * lo, 0.0)) if abs(lo) < cr else fr
        y0 = min(arc_lo, fr) - 0.05
        y1 = fr + 0.12
        w = max(0.42, y1 - y0)
        lo = min(fx, tx0) - w * 0.22
    window = (lo, y0, lo + w, y1)
    x1 = lo + w
    svg, to = plan.sheet(
        window,
        VIEW_PX,
        title,
        (),
        (),
        MARGIN,
        _legend(D, "corner", "as_built", "bulkhead", *_panel_key(pn), "tool", "mold"),
    )
    has_panel = pn["outer"] > pn["inner"]
    with plan.view(svg, to, window):
        _common(svg, to, window, D, "built")
        # The panel's edge is far inboard of this window, so the panel covers all of it.
        if has_panel:
            svg.filled(plan.rect(to, lo - 1, pn["inner"], x1 + 1, y1 + 1), "fgreen", "green thin")
        _outline(svg, to, D["tool_built"], "teal dash")
        _mold(svg, to, window, cr)
        svg.line(to(lo, fr), to(x1, fr), "ghost dash")
        svg.line(to(fx, y0), to(fx, y1), "rule")
        svg.line(to(re_, y0), to(re_, y1), "purple thin dash")
        svg.line(to(tx0, y0), to(tx0, y1), "teal thin dash")
        svg.line(to(fxt, y0), to(fxt, y1), "teal thin dash")
    # Each dimension is drawn unlabeled at its own height and labeled from the columns.
    d_tol = (to(fx, fr - (fr - y0) * 0.30), to(fxt, fr - (fr - y0) * 0.30))
    d_panel = (to(fx, fr + (y1 - fr) * 0.72), to(re_, fr + (y1 - fr) * 0.72))
    d_eps = (to(fx + (x1 - fx) * 0.45, fr), to(fx + (x1 - fx) * 0.45, rr))
    svg.dimension(*d_tol, "", "red thin")
    svg.dimension(*d_panel, "", "ghost")
    svg.dimension(*d_eps, "", "red thin")
    items: list[plan.Callout] = [
        (_mid(*d_tol), (f"corner_tolerance {D.get('test_tol', 0.0):.3f}",), "gclbl"),
        (_mid(*d_panel), (f"panel_tolerance {p['panel_tolerance']:.3f}",), "lbl"),
        (_mid(*d_eps), (f"eps {p['eps']:.3f}",), "gclbl"),
        (to(x1 - (x1 - lo) * 0.03, fr), ("flange face",), "lbl"),
        (to(fx, y0 + (y1 - y0) * 0.04), ("flat_x",), "lbl"),
        (to(re_, y0 + (y1 - y0) * 0.08), ("rect_edge",), "nclbl"),
    ]
    step_y = fr + (y1 - fr) * 0.38
    if ce - fx > 1e-9:
        d_step = (to(fx, step_y), to(ce, step_y))
        svg.dimension(*d_step, "", "red thin")
        items.append((_mid(*d_step), (f"step {ce - fx:.4f}",), "gclbl"))
    else:
        items.append((to(fx, step_y), ("no step: the corner", "reaches flat_x"), "xlbl"))
    if has_panel:
        items.append(
            (
                to(lo + (x1 - lo) * 0.05, (fr + y1) / 2 + (y1 - fr) * 0.2),
                ("the panel sits here",),
                "plbl",
            )
        )
    plan.annotate(svg, to, window, items)
    return svg


def tol_view(D: dict, title: str) -> Svg:
    """The corner pulled back by corner_tolerance on its flat face, against the bulkhead cut
    at zero. The gap between them IS the tolerance, carried once."""
    cr, fr = D["params"]["corner_radius"], D["flange_r"]
    fx, fxt, t = D["flat_x"], D["flat_x_t"], D["test_tol"]
    w = max(14.0 * t, 0.30)
    window = (fx - w * 0.30, fr - w * 0.62, fx - w * 0.30 + w, fr + w * 0.38)
    x0, y0, x1, y1 = window
    svg, to = plan.sheet(
        window, VIEW_PX, title, (), (), MARGIN, _legend(D, "corner", "as_built", "bulkhead", "mold")
    )
    with plan.view(svg, to, window):
        _common(svg, to, window, D, "built")
        _mold(svg, to, window, cr)
        svg.line(to(x0, fr), to(x1, fr), "ghost dash")
        svg.line(to(fx, y0), to(fx, y1), "rule")
        svg.line(to(fxt, y0), to(fxt, y1), "teal thin dash")
    d_tol = (to(fx, fr - w * 0.22), to(fxt, fr - w * 0.22))
    svg.dimension(*d_tol, "", "red thin")
    plan.annotate(
        svg,
        to,
        window,
        [
            (_mid(*d_tol), (f"corner_tolerance {t:.3f}",), "gclbl"),
            (to(fx, y0 + w * 0.04), ("flat_x, nominal",), "lbl"),
            (to(fxt, y1 - w * 0.04), ("the corner's face",), "nclbl"),
            (to(x0 + w * 0.1, fr - w * 0.45), ("the bulkhead, cut at 0",), "klbl"),
        ],
    )
    return svg


def _no_gap(title: str, text: str) -> Svg:
    svg = Svg(430, 200, title)
    svg.text((215, 100), text, "lbl", "middle")
    return svg


def tol_zoom(D: dict, title: str) -> Svg:
    """The same clearance on the DIAGONAL face, zoomed so 0.05 mm is legible. This is the face
    that carries no clearance today and the reason OQ-DES-C5 was raised."""
    fo, fot, t = D["flat_offset"], D["flat_offset_t"], D["test_tol"]
    if t <= 0:
        return _no_gap(title, "corner_tolerance is 0 — no gap")
    # Mid-point of the face SEGMENT, from (flat_x, flat_y) to (flat_offset, 0). Not
    # (flat_offset/2, flat_offset/2): that is on the same infinite line but inside the longeron
    # bore, where neither part has material and the view showed nothing.
    fx, fy = D["flat_x"], D["flat_offset"] - D["flat_x"]
    mx, my = (fx + fo) / 2.0, fy / 2.0
    w = max(10.0 * t, 0.25)
    window = (mx - w / 2, my - w / 2, mx + w / 2, my + w / 2)
    x0, _, x1, _ = window
    svg, to = plan.sheet(
        window, VIEW_PX, title, (), (), MARGIN, _legend(D, "corner", "as_built", "bulkhead")
    )
    with plan.view(svg, to, window):
        _common(svg, to, window, D, "built")
        svg.line(to(x0, fo - x0), to(x1, fo - x1), "rule")
        svg.line(to(x0, fot - x0), to(x1, fot - x1), "teal thin dash")
    # Square to the face: from the nominal diagonal along (1, 1)/sqrt(2) by t, which lands on
    # x + y = flat_offset + t sqrt(2) -- the shifted face.
    s = t / math.sqrt(2)
    d_tol = (to(mx, my), to(mx + s, my + s))
    svg.dimension(*d_tol, "", "red thin")
    along = w * 0.3
    plan.annotate(
        svg,
        to,
        window,
        [
            (_mid(*d_tol), (f"corner_tolerance {t:.3f},", "square to the face"), "gclbl"),
            (to(mx - along, fo - mx + along), ("the diagonal, nominal",), "lbl"),
            (to(mx + along, fot - mx - along), ("the corner's face",), "nclbl"),
        ],
    )
    return svg


VIEWS = (joint_view, junction, tol_view, tol_zoom)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write the four views of every case into `out`."""
    paths = []
    for D, tag, *_ in load_cases():
        for n, (view, vtitle) in enumerate(zip(VIEWS, VIEW_TITLES, strict=True), start=1):
            svg = view(D, f"Case {tag} view {n} — {vtitle}")
            paths.append(svg.save(out, f"case{tag}.{n}.svg"))
    return paths


# --------------------------------------------------------------------------- the document


def _entities(s: str) -> str:
    for a, b in (
        ("&middot;", "·"),
        ("&minus;", "−"),
        ("&sup3;", "³"),
        ("&mdash;", "—"),
        ("&deg;", "°"),
        ("&half;", "½"),
        ("<code>", "`"),
        ("</code>", "`"),
    ):
        s = s.replace(a, b)
    return s


def document() -> str:
    """The text of `corner_bulkhead_joint.md`: the fixed head and tail round one section per
    case, with its views and its measured table."""
    toc, body = [], []
    for D, tag, title, sub, note in load_cases():
        p = D["params"]
        heading = f"Case {tag} — {title}"
        toc.append(f"- [{heading}](#{slug(heading)})")
        body.append(f"\n## {heading}\n")
        body.append(f"*{_entities(sub)}*\n")
        body.append(f"{_entities(note)}\n")
        for n, vtitle in enumerate(VIEW_TITLES, start=1):
            body.append(f"**{tag}.{n} — {vtitle}**\n")
            body.append(f"![Case {tag}, {vtitle}]({IMG_LINK}/case{tag}.{n}.svg)\n")
        ce = corner_edge(D)
        body.append(
            "| | mm | | mm | | mm |\n"
            "| --- | ---: | --- | ---: | --- | ---: |\n"
            f"| flange face | {D['flange_r']:.4f} | corner_radius | {p['corner_radius']:.3f} "
            f"| panel_thickness | {p['panel_thickness']:.4f} |\n"
            f"| flat_x | {D['flat_x']:.4f} | rect_edge | {D['rect_edge']:.4f} "
            f"| mold line crossing | {crossing(D):.4f} |\n"
            f"| corner's edge at flange face | {ce:.4f} | step in the interface "
            f"| {ce - D['flat_x']:.4f} | which feature binds | {binds(D)} |\n"
            f"| corner volume change | {D.get('cvol_fixed', 0) - D.get('cvol_built', 0):+.4f} "
            f"| bulkhead volume change | {D['vol_fixed'] - D['vol_built']:+.4f} "
            f"| one solid, valid | {'yes' if D['ok'] else 'NO'} |\n"
        )
    return "\n".join([MD_HEAD, "\n".join(toc) + "\n", *body, MD_TAIL])


MD_HEAD = """# The corner/bulkhead joint

**Drawn from the built solids, not from the equations.** Each view is traced from geometry
FreeCAD produced, sectioned at mid-bulkhead height in the corner-local frame by
[`measure_corner_joint.py`](../../src/Fuselage/tools/joint_analysis/measure_corner_joint.py)
and drawn by [`draw_corner_joint.py`](../../src/Fuselage/tools/draw_corner_joint.py). That
separation is the whole value of the document: an equation and the solid it is supposed to
produce disagreeing is exactly the defect these drawings were made to find, and they found
one — see [OQ-DES-B13](bulkhead.md) and [OQ-DES-C5](corner.md).

`corner_tolerance` is drawn at a **0.05 mm test value** so the clearance is visible. The
swept value is 0; at 0 the two outlines are coincident and there is nothing to see, which is
the open question C5 records rather than a drafting choice.

## What the six cases are

Six variants chosen to span what the joint does, not six arbitrary samples: the two extremes
of corner size, the no-panel case, the case whose interface carried the defect, and the
family where the `max()` in `flat_offset` is decided by the panel term rather than the
longeron term.

## How to read the views

| View | Shows |
| --- | --- |
| `n.1` | the joint in section — corner, bulkhead, panel envelope, mold line |
| `n.2` | the junction as built, at the same scale |
| `n.3` | the flat face at `flat_x`, close up, with the clearance dimensioned |
| `n.4` | the diagonal face, close up, with the clearance dimensioned **normal to the face** |

The panel is drawn as an envelope, not a solid — **there is no panel solid anywhere in the
project**. Its inner surface stands off the flange face by `panel_tolerance` and its outer
surface lands flush with the mold line at `corner_radius`.

In `n.4` the clearance is measured perpendicular to the 45° face, which is why the parameter
carries a `sqrt(2)` on `flat_offset` and not on `flat_x`: dimension both the same way and
they get different gaps.

"""

MD_TAIL = """
## Regenerating this

The measured data under
[`joint_analysis/`](../../src/Fuselage/tools/joint_analysis/) is a **snapshot of built
solids**, not a live query. A change to the corner or the bulkhead leaves these drawings
showing the old shape while still looking authoritative, so re-measure before redrawing:

```
uv run python src/Fuselage/tools/draw_corner_joint.py
```

## See also

- [corner.md](corner.md) — OQ-DES-C5, the clearance these drawings dimension.
- [bulkhead.md](bulkhead.md) — OQ-DES-B13, the defect they found.
"""


def main(argv: list[str] | None = None) -> int:
    rc = figure_set.main(draw_all, IMG_DIR, __doc__, argv)
    DOC_PATH.write_bytes(document().encode())
    print(DOC_PATH)
    return rc


if __name__ == "__main__":
    sys.exit(main())
