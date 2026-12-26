"""The figures of `doc/design/cowl.md`'s open questions on the cowl's fitted interior.

  * `cached_mesh.svg` (OQ-DES-CW27) -- the deflection of one flat facet, and two convergence
    runs on one shape: the first refines at each rung, the second is handed back the cached mesh.
  * `wall_checks.svg` (OQ-DES-CW28) -- one layer of the wall beside a rib, schematic, and the
    three checks of the wall in order.
  * `wall_measures.svg` (OQ-DES-CW29) -- one layer at a rib with the 0.30 mm exclusions round
    its concave turns, to scale across the wall; and a wall inclined to the layer plane.
  * `open_edge.svg` (OQ-DES-CW30) -- a closed shell beside one with an edge bordering one face.
  * `seed_spacing.svg` (OQ-DES-CW31) -- stations along a nose cowl's stretch at two sizes, to
    one scale, and the finished wall error against the station spacing.
  * `inclined_wall.svg` (OQ-DES-CW33) -- what a horizontal section measures through an
    inclined wall, and the bisection along the normal that finds its true thickness.
  * `smoother_inside.svg` (OQ-DES-CW43) -- samples on an arc used as control points, and how
    far inside the arc the curve falls, h^2 / (6R), against the bend's radius.
  * `fused_ducts.svg` (OQ-DES-CW44) -- two round ducts fused at a mirror plane, and the gap a
    wall moved square to each half leaves at their crease.

The measured values are the document's; the test reads the seed-spacing table back from it.
Everything that follows from them (the incline, the gap, the inward distance, the B-spline) is
computed here.

    uv run python src/Fuselage/tools/draw_cowl_oq.py [--out DIR]

Writes `doc/design/img/cowl_oq/*.svg` by default. Lengths are millimeters: the cowl's wall is
an OpenSCAD-path and printing quantity, and the document states it in mm.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
from figures import figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.frame import Frame, Isometric  # noqa: E402
from figures.geometry import arc_points  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "cowl_oq"

#: Text sizes (page units) for these figures, which are shown about 940 units wide.
LABEL_PX, TITLE_PX = 11, 12
#: The printed wall and the acceptance tolerance on it (mm).
WALL_MM, WALL_TOL_MM = 0.6, 0.01


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


# ---------------------------------------------------------------- CW27
#: Facets meshed (run 1) and handed back (run 2) at each deflection asked for (mm); None where
#: the run stopped first. A cylinder of radius 5 mm and height 10 mm, measured 2026-10-06.
CACHED_RUNS = (
    ("0.02", 500, 5024),
    ("0.005", 1672, 5024),
    ("0.001", 5024, None),
    ("0.00025", None, None),
)


def fig_cached_mesh(out: Path) -> Path:
    svg = _page(940, 420, "A cached mesh stops a convergence run")
    svg.text((20, 26), "A. The deflection δ of one flat facet", "klbl")
    f, half = Frame(200, 330, 230), math.radians(25)
    span = np.linspace(-half - 0.12, half + 0.12, 61)
    svg.path(f.all(np.c_[np.sin(span), np.cos(span)]), "ink thick")
    p1, p2 = f(-math.sin(half), math.cos(half)), f(math.sin(half), math.cos(half))
    svg.line(p1, p2, "purple thick")
    svg.line(f(0, 1), (f(0, 0)[0], p1[1]), "red")
    svg.text((206, (f(0, 1)[1] + p1[1]) / 2 + 4), "δ", "gclbl")
    for p in (p1, p2):
        svg.line(f(0, 0), p, "ghost")
    svg.text((130, 270), "R", "lbl")
    svg.text((208, 334), "center", "lbl")
    svg.text((200, p1[1] + 18), "facet (chord c)", "nclbl", "middle")
    svg.text((260, f(0, 1)[1] - 4), "true surface", "klbl")
    svg.notes(
        (20, 366),
        (
            "δ = R (1 − cos(φ/2)) ≈ c² / (8R): the largest gap",
            "between the curved surface and the facet standing in",
            "for it; φ is the angle the facet spans.",
        ),
        step=15,
    )

    svg.text((450, 26), "B. Two runs on the same shape object", "klbl")
    svg.text((450, 56), "deflection (mm)", "lbl")
    svg.text((580, 56), "run 1: meshed", "klbl")
    svg.text((750, 56), "run 2: handed back", "gclbl")
    for i, (asked, first, second) in enumerate(CACHED_RUNS):
        y = 72 + 46 * i
        svg.text((475, y + 21), asked, "klbl")
        if first:
            svg.block((580, y), 130, 32, f"{first}")
        else:
            svg.text((645, y + 21), "(not reached)", "lbl", "middle")
        if second:
            svg.block((750, y), 170, 32, f"{second} (cached)", cls="boxr", title_cls="gclbl")
        elif first:
            svg.text((835, y + 21), "(not reached)", "lbl", "middle")
    svg.notes(
        (580, 266), ("Refines at each rung;", "0.005 and 0.001 agree:", "reports 0.001 mm."), "klbl"
    )
    svg.notes(
        (750, 266), ("The same mesh twice;", "the first two agree:", "reports 0.005 mm."), "gclbl"
    )
    svg.notes(
        (450, 340),
        (
            "Run 2 measured the 0.001 mm mesh run 1 left behind, but reports",
            "0.005 mm and a convergence it never observed. Cylinder of radius",
            "5 mm and height 10 mm, measured 2026-10-06.",
        ),
    )
    return svg.save(out, "cached_mesh.svg")


# ---------------------------------------------------------------- CW28
def fig_wall_checks(out: Path) -> Path:
    svg = _page(940, 480, "The three checks of the cowl wall")
    svg.text((20, 26), "A. One layer of the wall beside a rib (schematic, not to scale)", "klbl")
    y_out, t, x0, x1 = 120.0, 34.0, 30.0, 450.0
    n0, n1, depth = 210.0, 260.0, 120.0
    y_in = y_out + t
    wall = [
        (x0, y_out), (n0, y_out), (n0, y_out + depth), (n1, y_out + depth), (n1, y_out),
        (x1, y_out), (x1, y_in), (n1 + t, y_in), (n1 + t, y_out + depth + t),
        (n0 - t, y_out + depth + t), (n0 - t, y_in), (x0, y_in),
    ]  # fmt: skip
    svg.polygon(wall, "fteal")
    svg.line((x0, y_out), (x1, y_out), "ghost")
    notched = [(x0, y_out), (n0, y_out), (n0, y_out + depth), (n1, y_out + depth), (n1, y_out)]
    svg.path([*notched, (x1, y_out)], "ink thick")
    svg.line((x0, y_in), (x1, y_in), "green dash")
    rib = [(n0 - t, y_in), (n0 - t, y_out + depth + t), (n1 + t, y_out + depth + t), (n1 + t, y_in)]
    svg.path(rib, "purple")
    svg.text((x0, y_out - 30), "outside", "lbl")
    svg.text((x0, 300), "inside (the cavity)", "lbl")
    svg.text((x1, y_out - 8), "OML (the outer mold line), dashed gray", "lbl", "end")
    svg.text(((n0 + n1) / 2, y_out + 70), "notch", "klbl", "middle")
    svg.notes((x0, y_in + 18), ("smooth fitted", "interior, t inside", "the OML"), "xlbl", step=14)
    svg.notes(
        (n1 + t + 8, y_out + depth + t - 8),
        ("rib: the notch grown by t,", "taken out of the cavity"),
        "nclbl",
        step=16,
    )
    svg.dimension((80, y_in), (80, y_out), "", "red")
    svg.text((88, (y_out + y_in) / 2 + 4), f"t = {WALL_MM} mm", "gclbl")
    svg.notes(
        (20, 330),
        (
            "Shaded: the finished wall, bounded outside by the notched exterior",
            "(black). Away from a notch the OML and the notched exterior coincide,",
            "so a point on the interior is t from both. Near a notch they differ,",
            "and so do the two readings.",
        ),
    )

    svg.text((500, 26), "B. Three checks, in order", "klbl")
    checks = (
        ("Pass 1: fitting the smooth interior", "the OML", "stops at τ = 0.05 mm", "box"),
        ("Pass 2: predicting the finished wall", "the notched exterior", "stops at τ = 0.05 mm",
         "box"),
        ("Acceptance: the real finished wall", "the notched exterior",
         f"must be within {WALL_TOL_MM} mm", "boxr"),
    )  # fmt: skip
    for i, (title, against, limit, cls) in enumerate(checks):
        y = 50 + 88 * i
        svg.block(
            (500, y), 420, 66, title, (f"measures its distance to {against}, less t", limit), cls,
            "gclbl" if cls == "boxr" else "klbl",
        )  # fmt: skip
        if i < 2:
            svg.arrow((710, y + 66), (710, y + 88), "ink", 6)
    svg.notes(
        (500, 330),
        (
            "Each check reads the wall error e at sample points p on",
            "the interior, e(p) = | distance from p to the exterior − t |,",
            "and takes the largest e over the samples. Passes 1 and 2",
            "insert stations until it is at most τ; acceptance requires",
            f"it to be at most WALL_TOL = {WALL_TOL_MM} mm.",
            "",
            "Pass 2 and acceptance read the same exterior by different",
            "measures (a plain minimum against one that leaves out",
            "concave corners); see the Problem.",
        ),
    )
    return svg.save(out, "wall_checks.svg")


# ---------------------------------------------------------------- CW29 and CW33
#: The worst reading on `tail_shell` at U = 0.5: the thickness along the normal and the width
#: in the layer plane (mm).
NORMAL_MM, IN_PLANE_MM = 0.50570, 0.58655
#: The rib's slot width, the exclusion radius round each concave turn, and the depth drawn (mm).
SLOT_MM, EXCLUSION_MM, RIB_DEPTH_MM = 0.1, 0.30, 1.5


def incline_rad() -> float:
    """The wall's incline from upright, from the two readings: w = n / cos θ."""
    return math.acos(NORMAL_MM / IN_PLANE_MM)


def _inclined_slab(svg: Svg, ox: float, oy: float, top: float, scale: float):  # noqa: ANN202
    """A wall inclined by the measured incline between two horizontal lines; returns its inner
    face as a function of page y, and the normal and in-plane widths in page units."""
    theta = incline_rad()
    normal = scale * NORMAL_MM
    width = normal / math.cos(theta)

    def inner(y: float) -> float:
        return ox + (oy - y) * math.tan(theta)

    pts = [(inner(oy), oy), (inner(top), top), (inner(top) + width, top), (inner(oy) + width, oy)]
    svg.polygon(pts, "fteal")
    svg.polygon(pts, "ink")
    return inner, normal, width


def fig_wall_measures(out: Path) -> Path:
    svg = _page(940, 510, "Measuring the wall at a rib and on an incline")
    svg.text((20, 26), "A. One layer at a rib: widths to scale, depth illustrative", "klbl")
    f = Frame(240, 110, 125)
    t, hs, d, edge = WALL_MM, SLOT_MM / 2, RIB_DEPTH_MM, 1.65

    def m(x: float, y: float) -> tuple[float, float]:  # y down into the part
        return f(x, -y)

    wall = [
        m(-edge, 0), m(-hs, 0), m(-hs, d), m(hs, d), m(hs, 0), m(edge, 0), m(edge, t),
        m(hs + t, t), m(hs + t, d + t), m(-hs - t, d + t), m(-hs - t, t), m(-edge, t),
    ]  # fmt: skip
    svg.polygon(wall, "fteal")
    svg.polygon(wall, "ink")
    for side in (-1, 1):
        turn = m(side * (hs + t), t)
        svg.dot(turn, "fred", f.length(EXCLUSION_MM))
        svg.dot(turn, "ring red dash", f.length(EXCLUSION_MM))
        svg.dot(turn, "hred", 3.5)
    svg.arrow(m(-0.95, t), m(-0.95, 0), "green", 6)
    svg.text((m(-0.95, 0.3)[0] - 6, m(-0.95, 0.3)[1] + 4), f"{t:.2f} mm", "xlbl", "end")
    svg.arrow(m(hs + t, 1.2), m(hs, 1.2), "green", 6)
    svg.text((m(hs + t, 1.2)[0] + 6, m(hs + t, 1.2)[1] + 4), f"{t:.2f} mm, cheek to slot", "xlbl")
    svg.text(m(0, -0.25), f"slot, {SLOT_MM} mm wide", "klbl", "middle")
    svg.text(m(-edge, -0.15), "exterior", "klbl")
    svg.notes(m(-edge, t + 0.5), ("inner contour", "(the cavity below)"), "klbl", step=16)
    svg.text(m(hs + t + 0.08, d + t - 0.1), f"rib, {SLOT_MM + 2 * t:.1f} mm wide", "klbl")
    svg.notes(
        (20, 412),
        (
            "Red dots: the two concave turns of the inner contour,",
            "where a rib cheek meets the interior. Dashed circles:",
            f"the {EXCLUSION_MM:.2f} mm within which the selected measure drops",
            "samples. The slot's mouth, where its faces meet the",
            "exterior, is the crease the outer-contour exclusion",
            "drops samples beside.",
        ),
        "gclbl",
        step=16,
    )

    svg.text((500, 26), "B. The wall seen from the side, inclined to the layer plane", "klbl")
    ox, oy = 540.0, 350.0
    inner, normal, width = _inclined_slab(svg, ox, oy, 90, 260)
    theta = incline_rad()
    p = (inner(250), 250.0)
    tip = (p[0] + normal * math.cos(theta), p[1] + normal * math.sin(theta))
    svg.arrow(p, tip, "red", 7)
    svg.text((tip[0] + 6, tip[1] + 16), "normal thickness n", "gclbl")
    svg.arrow(p, (p[0] + width, p[1]), "purple", 7)
    svg.notes((p[0] + width + 8, p[1] + 4), ("in-plane width w", "(in the layer plane)"), "nclbl")
    svg.line((inner(oy), oy), (inner(oy), oy - 150), "ghost")
    svg.text((inner(oy) + 12, oy - 110), "θ", "lbl")
    svg.text((inner(oy) - 8, oy + 16), "inside", "lbl", "end")
    svg.text((inner(oy) + width + 8, oy + 16), "outside", "lbl")
    svg.notes(
        (500, 400),
        (
            "w = n / cos θ: a measure taken in the layer plane reads a",
            "wall inclined by θ from upright as thicker than it is. At",
            f"θ = {math.degrees(theta):.1f}°, a normal thickness of {NORMAL_MM:.5f} mm reads",
            f"{IN_PLANE_MM:.5f} mm in the plane.",
        ),
        step=16,
    )
    return svg.save(out, "wall_measures.svg")


def fig_inclined_wall(out: Path) -> Path:
    svg = _page(940, 470, "What a section measures through an inclined wall")
    theta = incline_rad()
    svg.text((20, 26), "A. A vertical cut through the wall: what a section measures", "klbl")
    inner, normal, width = _inclined_slab(svg, 60, 330, 70, 300)
    for y in (120, 230, 300):
        svg.line((30, y), (420, y), "ghost")
    svg.text((30, 114), "section planes", "lbl")
    p = (inner(230), 230.0)
    svg.arrow(p, (p[0] + width, p[1]), "purple", 7)
    svg.notes(
        (p[0] + width + 30, p[1] + 22), (f"w = {IN_PLANE_MM:.5f} mm,", "in the plane"), "nclbl"
    )
    q = (inner(120), 120.0)
    tip = (q[0] + normal * math.cos(theta), q[1] + normal * math.sin(theta))
    svg.arrow(q, tip, "red", 7)
    svg.notes((tip[0] + 16, tip[1] - 14), (f"n = {NORMAL_MM:.5f} mm,", "along the normal"), "gclbl")
    svg.line((inner(330), 330), (inner(330), 230), "ghost")
    svg.text((inner(330) + 10, 296), "θ", "lbl")
    plane, true = WALL_MM - IN_PLANE_MM, WALL_MM - NORMAL_MM
    svg.notes(
        (20, 380),
        (
            f"w = n / cos θ, with θ = {math.degrees(theta):.1f}°. Against t = {WALL_MM} mm the",
            f"plane sees a deficit of {plane:.5f} mm, the normal one of",
            f"{true:.4f} mm: {true / plane:.1f} times as much, and {true / WALL_TOL_MM:.1f} times WALL_TOL.",
        ),
        step=16,
    )

    svg.text((500, 26), "B. How the 3-D measure finds n", "klbl")
    inner2, normal2, _ = _inclined_slab(svg, 560, 330, 70, 300)
    u = (math.cos(theta), math.sin(theta))
    p2 = (inner2(240), 240.0)
    end = (p2[0] + 1.6 * normal2 * u[0], p2[1] + 1.6 * normal2 * u[1])
    svg.line(p2, end, "red dash thin")
    svg.dot(p2, "dotk", 4)
    svg.text((p2[0] - 10, p2[1] + 4), "p", "klbl", "end")
    # Bisection along the normal: each probe inside the material (filled) or outside (open).
    for step, inside in ((1.6, False), (0.8, True), (1.2, False), (1.0, False), (0.9, True),
                         (0.95, True)):  # fmt: skip
        probe = (p2[0] + step * normal2 * u[0], p2[1] + step * normal2 * u[1])
        svg.dot(probe, "hred" if inside else "ring red", 3.5)
    svg.text((end[0] + 6, end[1] + 4), "start: outside", "gclbl")
    svg.notes(
        (500, 380),
        (
            "From p, on the inner surface, it steps along the normal",
            "and halves the interval, asking FreeCAD at each probe",
            "whether it is inside the material (filled) or outside",
            "(open), until the exit is found: about fifteen probes,",
            "some 2 s a sample.",
        ),
        step=16,
    )
    return svg.save(out, "inclined_wall.svg")


# ---------------------------------------------------------------- CW30
#: The open stretch's length (mm), and the cavity's edge counts.
OPEN_EDGE_MM, CAVITY_EDGES = 1.05867, 3164


def fig_open_edge(out: Path) -> Path:
    svg = _page(940, 420, "A closed shell and an open edge")
    for j, (title, opened) in enumerate(
        (
            ("A. A closed shell: every edge borders two faces", False),
            ("B. One open edge: it borders one face only", True),
        )
    ):
        ox = 150 + 440 * j
        iso = Isometric(ox, 200, 105)
        svg.text((20 + 440 * j, 26), title, "klbl")
        top = [iso(0, 0, 1), iso(1, 0, 1), iso(1, 1, 1), iso(0, 1, 1)]
        left = [iso(0, 1, 0), iso(1, 1, 0), iso(1, 1, 1), iso(0, 1, 1)]
        right = [iso(1, 0, 0), iso(1, 1, 0), iso(1, 1, 1), iso(1, 0, 1)]
        for face, cls in ((top, "face1"), (left, "face2"), (right, "face3")):
            svg.polygon(face, cls)
        a = iso(1, 0.5, 1)
        callout = (ox + 125, a[1] - 40)
        if not opened:
            svg.line(iso(1, 0, 1), iso(1, 1, 1), "green thick")
            svg.line(a, callout, "green thin")
            svg.notes(
                (ox + 130, a[1] - 44), ("this edge is shared by", "the top and the side face"),
                "xlbl", step=14,
            )  # fmt: skip
        else:
            svg.line(iso(1, 0.38, 1), iso(1, 0.62, 1), "red thick")
            svg.line(a, callout, "red thin")
            svg.notes(
                (ox + 130, a[1] - 58),
                ("along this stretch only the", "top face is attached: an edge",
                 f"with one face, {OPEN_EDGE_MM} mm long"),
                "gclbl", step=14,
            )  # fmt: skip
            b = iso(1, 0.5, 0.45)
            svg.line(b, (ox + 125, b[1] + 30), "ink thin")
            svg.notes(
                (ox + 130, b[1] + 34), ("the side face, an", "extruded wall"), "klbl", step=14
            )
    svg.notes(
        (20, 350),
        (
            "Schematic. Faces are the pieces of surface; edges are the curves where they meet. A",
            "shell encloses volume only if every edge has a face on each side. In B the stretch",
            f"is drawn far longer than it is. Of the cavity's {CAVITY_EDGES:,} edges, "
            f"{CAVITY_EDGES - 1:,} border two faces and one",
            "borders a single face, on an extruded wall at one end of the fitted interior.",
            "FreeCAD's isValid() passes the shape all the same.",
        ),
        step=15,
    )
    return svg.save(out, "open_edge.svg")


# ---------------------------------------------------------------- CW31
#: `nose_cowl_shell` at each size: U, the stretch (mm), its stations, and the finished wall
#: error (mm), as built (cowl.md, OQ-DES-CW31's table).
SEED_ROWS = (
    (0.5, 22.0, 10, 0.00189),
    (1.0, 44.0, 10, 0.00370),
    (2.0, 88.0, 11, 0.00666),
    (3.0, 132.0, 10, 0.00997),
    (4.0, 176.0, 11, 0.01530),
)
#: U = 4 seeded more densely (SEED_MAX raised to 12 and 24): spacing and error (mm).
DENSER_U4 = ((12.57, 0.00733), (7.04, 0.00710))


def spacing_mm(stretch: float, stations: int) -> float:
    return stretch / (stations - 1)


def error_per_spacing() -> float:
    """The mean of the five ratios e / s: the slope of the line the errors follow."""
    return float(np.mean([e / spacing_mm(length, n) for _u, length, n, e in SEED_ROWS]))


def fig_seed_spacing(out: Path) -> Path:
    svg = _page(940, 430, "Station spacing and the finished wall error")
    svg.text((20, 26), "A. Stations along a nose cowl's stretch, to one scale", "klbl")
    k, x0 = 2.2, 30.0
    for (u, length, n, _e), y in zip((SEED_ROWS[0], SEED_ROWS[-1]), (80, 160), strict=True):
        svg.line((x0, y), (x0 + k * length, y), "axis thick")
        for j in range(n):
            x = x0 + k * length * j / (n - 1)
            svg.line((x, y - 12), (x, y + 12), "ink")
        s = spacing_mm(length, n)
        svg.text((x0, y - 20), f"U = {u}: {length:g} mm, {n} stations, {s:.2f} mm apart", "klbl")
    svg.notes(
        (20, 220),
        (
            "The seed gives any stretch longer than 3 mm the same six stations,",
            "and refinement adds a few. The count stays at 10 or 11 while the",
            "stretch grows eightfold, so the spacing between stations,",
            "s = stretch / (stations − 1), grows sevenfold.",
        ),
        step=16,
    )

    svg.text((500, 26), "B. Finished wall error against station spacing", "klbl")
    chart = Axes(svg, (560, 60, 350, 280), (0.0, 20.0), (0.0, 0.018))
    chart.axes(
        (0, 5, 10, 15, 20),
        (0, 0.005, 0.01, 0.015),
        "spacing between stations s (mm)",
        "error (mm)",
    )
    chart.level(WALL_TOL_MM, "red dash")
    svg.text((chart.left + 6, chart.y(WALL_TOL_MM) - 6), f"WALL_TOL = {WALL_TOL_MM} mm", "gclbl")
    slope = error_per_spacing()
    chart.line((0, 0), (20, 20 * slope), "ghost")
    svg.text(chart.at(19.5, 20 * slope - 0.002), f"{slope:.1e} s".replace("e-04", " × 10⁻⁴"),
             "lbl", "end")  # fmt: skip
    for u, length, n, e in SEED_ROWS:
        p = chart.at(spacing_mm(length, n), e)
        svg.marker(p, "dot", "dotk", 4)
        svg.text((p[0] + 6, p[1] + 14), f"U {u:g}" if u == 0.5 else f"{u:g}", "klbl")
    for s, e in DENSER_U4:
        svg.marker(chart.at(s, e), "square", "hpurple", 4)
    svg.notes(chart.at(11.2, 0.0046), ("U = 4 seeded more densely", "levels off near 0.0071 mm"),
              "nclbl", step=16)  # fmt: skip
    svg.notes(
        (500, 404),
        (
            "Dots: the five sizes as built. Squares: U = 4 with SEED_MAX raised",
            "to 12 and 24, at TAU = 0.05.",
        ),
        step=16,
    )
    return svg.save(out, "seed_spacing.svg")


# ---------------------------------------------------------------- CW43
#: Samples drawn on the circle in panel A, and the sample spacing panel B assumes (mm).
SMOOTHER_SAMPLES, SAMPLE_SPACING_MM = 12, 0.25
#: The refit tolerance drawn beside WALL_TOL (mm).
REFIT_TOL_MM = 0.005


def periodic_cubic(poles: np.ndarray, per: int = 40) -> np.ndarray:
    """A uniform periodic cubic B-spline with `poles` as its control points, sampled."""
    n = len(poles)
    t = np.linspace(0, 1, per, endpoint=False)
    basis = np.c_[(1 - t) ** 3, 3 * t**3 - 6 * t**2 + 4, -3 * t**3 + 3 * t**2 + 3 * t + 1, t**3] / 6
    pieces = [basis @ poles[[(i + j) % n for j in range(4)]] for i in range(n)]
    return np.vstack([*pieces, pieces[0][:1]])


def inward_mm(radius_mm: float, spacing: float = SAMPLE_SPACING_MM) -> float:
    """How far inside an arc of radius R the curve on its samples falls: h^2 / (6R)."""
    return spacing**2 / (6 * radius_mm)


def fig_smoother_inside(out: Path) -> Path:
    svg = _page(940, 450, "A smoother through samples falls inside the arc")
    svg.text((20, 26), "A. Twelve samples on an arc, used as control points", "klbl")
    f = Frame(230, 225, 160)
    angles = 2 * np.pi * np.arange(SMOOTHER_SAMPLES) / SMOOTHER_SAMPLES
    poles = np.c_[np.cos(angles), np.sin(angles)]
    svg.path(f.all(arc_points((0, 0), 1, 0, 2 * math.pi, 200)), "ink thick")
    svg.path(f.all(periodic_cubic(poles)), "red thick")
    for p in poles:
        svg.dot(f(p), "dotk", 4)
    svg.line(f(poles[0]), f(poles[1]), "ghost")
    mid = f((poles[0] + poles[1]) / 2)
    svg.text((mid[0] + 10, mid[1] + 4), "h", "lbl")
    svg.dot(f(0, 0), "dotk", 2.5)
    svg.text((230, 243), "center", "lbl", "middle")
    svg.text(f(0, 0.55), "red: the smoother, inside the arc", "gclbl", "middle")
    svg.text((f(poles[2])[0] + 8, f(poles[2])[1] - 10), "samples, on the arc", "klbl")
    svg.notes(
        (20, 418),
        (
            "Black: the arc and its samples. Red: the cubic B-spline that takes the",
            "samples as its control points. Drawn with 12 samples so the gap shows.",
        ),
        step=16,
    )

    h = SAMPLE_SPACING_MM
    svg.text((500, 26), f"B. How far inside: h² / (6R), at a spacing of h = {h} mm", "klbl")
    chart = Axes(svg, (560, 70, 350, 290), (0.5, 100.0), (0.0, 0.022), x_log=True)
    chart.axes(
        (0.5, 1, 2, 5, 10, 20, 50, 100),
        (0, 0.005, 0.01, 0.015, 0.02),
        "radius of the bend R (mm), logarithmic",
        "inward (mm)",
    )
    radii = np.geomspace(0.5, 100, 201)
    chart.series(radii, [inward_mm(r) for r in radii], "red thick")
    for level, name, cls, text in (
        (REFIT_TOL_MM, "REFIT_TOL_M", "purple dash", "nclbl"),
        (WALL_TOL_MM, "WALL_TOL", "ghost", "lbl"),
    ):
        chart.level(level, cls)
        svg.text((chart.right, chart.y(level) - 6), f"{name} = {level} mm", text, "end")
    for r in (3, 20):
        p = chart.at(r, inward_mm(r))
        svg.dot(p, "dotk", 4)
        svg.text((p[0] + 8, p[1] - 8) if r < 10 else (p[0] - 40, p[1] - 22),
                 f"R = {r} mm: {inward_mm(r):.4f} mm", "klbl")  # fmt: skip
    return svg.save(out, "smoother_inside.svg")


# ---------------------------------------------------------------- CW44
#: The ducts drawn: radius, and each center's distance from the copy's plane (mm).
DUCT_R_MM, DUCT_OFFSET_MM = 42.5, 20.0
#: The crease angle measured on the real part, each side of the plane (degrees, as quoted).
CREASE_DEG = 38.8


def crease_gap_mm(theta_rad: float, wall: float = WALL_MM) -> float:
    """The gap at the plane between the two halves' inner surfaces, each moved `wall` square
    to its own side: each ends wall sin θ short of the plane."""
    return 2 * wall * math.sin(theta_rad)


def fig_fused_ducts(out: Path) -> Path:
    svg = _page(940, 470, "Two ducts fused at a mirror plane")
    r, d = DUCT_R_MM, DUCT_OFFSET_MM
    theta = math.asin(d / r)
    z0 = math.sqrt(r * r - d * d)
    svg.text((20, 26), "A. A section through two fused round ducts", "klbl")
    f = Frame(240, 225, 3.4)
    a0 = math.atan2(z0, -d)
    right = arc_points((d, 0), r, a0, -a0, 161)
    a1 = math.atan2(z0, d)
    left = arc_points((-d, 0), r, -a1, -2 * math.pi + a1, 161)
    outline = f.all(np.vstack([right, left]))
    svg.polygon(outline, "fteal")
    svg.polygon(outline, "ink thick")
    svg.path(f.all(arc_points((-d, 0), r, -a1, a1, 81)), "ghost")
    svg.path(f.all(arc_points((d, 0), r, a0, 2 * math.pi - a0, 121)), "ghost")
    svg.line(f(0, -r - 2), f(0, r + 6), "red dash")
    svg.text((248, 60), "the copy's plane", "gclbl")
    for s in (1, -1):
        svg.dot(f(s * d, 0), "dotk", 2.5)
    p = f(0, z0)
    svg.arrow(p, (p[0] - 70 * d / r, p[1] - 70 * z0 / r), "purple", 7)
    svg.line(p, (p[0], p[1] - 72), "ghost")
    svg.text((p[0] - 14, p[1] - 30), "θ", "nclbl")
    svg.text((f(d, 0)[0] + 8, f(d, 0)[1] + 18), "center, d from the plane", "lbl")
    svg.notes(
        (20, 400),
        (
            "The right duct's surface meets the plane with its normal",
            f"(purple) tilted θ = arcsin(d / r) out of the plane: {math.degrees(theta):.1f}°",
            f"here, with r = {r:g} mm and d = {d:g} mm. The two surfaces turn",
            "by 2θ at the crease where they meet.",
        ),
        step=16,
    )

    svg.text((500, 26), "B. The top of the crease, enlarged: each half's wall moved inward", "klbl")
    crease = math.radians(CREASE_DEG)
    t, length = 0.5, 1.4  # t drawn enlarged
    v = Frame(710, 200, 120)
    c, s = math.cos(crease), math.sin(crease)
    for side in (1, -1):
        svg.line(v(0, 0), v(side * length * c, length * s), "ink thick")
        start = (side * t * s, -t * c)
        svg.line(v(start), v(start[0] + side * length * c, start[1] + length * s), "green thick")
    svg.line(v(0, 1.05), v(0, -1.2), "red dash")
    svg.text(v(0, 1.1), "the plane", "gclbl", "middle")
    svg.arrow(v(0, 0), v(t * s, -t * c), "purple", 6)
    svg.text((v(t * s, -t * c)[0] + 10, v(t * s, -t * c)[1] + 16), "t, square to the side", "nclbl")
    gy = -t * c - 0.12
    svg.line(v(-t * s, gy), v(t * s, gy), "red")
    svg.text(v(-0.08, gy - 0.25), "gap 2t sin θ", "gclbl", "end")
    svg.text(v(-1.6, 1.0), "outer surface", "klbl")
    svg.text(v(0.75, -0.25), "inner surface", "xlbl")
    svg.notes(
        (500, 400),
        (
            "Each half's inner surface, moved t square to its own side,",
            "ends t sin θ short of the plane, so the two reflected halves",
            f"do not meet. At the measured {CREASE_DEG}° and t = {WALL_MM} mm the gap",
            f"is {crease_gap_mm(crease):.2f} mm. Drawn with t enlarged.",
        ),
        step=16,
    )
    return svg.save(out, "fused_ducts.svg")


FIGURES = (
    fig_cached_mesh,
    fig_wall_checks,
    fig_wall_measures,
    fig_open_edge,
    fig_seed_spacing,
    fig_inclined_wall,
    fig_smoother_inside,
    fig_fused_ducts,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
