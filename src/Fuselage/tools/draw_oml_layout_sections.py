"""The section-type figures of `doc/design/oml.md`'s layout of sharp points and open questions.

  * `sharp_point_second_derivative.svg` (§3.3, decided under OQ-DES-OML71) -- a square corner,
    each side's lengthwise curve side-on with its first and second derivatives, and the corner
    where the two sides' profiles cross.
  * `sharp_point_stress.svg` (§3.3) -- the shapes the construction was measured on, and why a
    shallow or sharp corner magnifies a change in either face.
  * `direct_corner_edge.svg` (§3.3) -- a corner edge built directly: the corner solved exactly at
    places along the body, each side's patch bounded by the curve through those points, and how
    far the edge lies from both faces against the number of points, from
    `doc/data/oml71_edge_tolerance.csv`.
  * `collapsed_corner.svg` (OQ-DES-OML106) -- a corner patch collapsed at a square corner facing a
    rounded one: what its curves take at the point under each alternative, and its section near the
    point, from `doc/data/oml106_fold_section.csv`.
  * `corner_dent.svg` (OQ-DES-OML107) -- a small rounded corner between sides that move
    differently: today's corner standing proud of the side, the carried corner, the curvature
    around both, and the body's true cut from `doc/data/oml107_dent_section.csv`.
  * `general_section_types.svg` (§3.1, decided under OQ-DES-OML72) -- OpenVSP's general
    fuselage, file and pilot-view sections, sampled from OpenVSP.
  * `rounded_joint.svg` (§3.1, decided under OQ-DES-OML73) -- a rounded joint between two
    curved segments: the arc FreeCAD builds and the cubics OpenVSP draws for the same radius,
    each one's construction, and the curvature along the outline through both.
  * `rounded_joint_alternatives.svg` (OQ-DES-OML73, kept as its record) -- what each of the three alternatives builds
    between curves and between straight segments, the least radius of curvature over the six
    measured sections, and how far alternative 3's round moves when a straight side is bowed.
  * `cusp_tips.svg` (§3.3, decided under OQ-DES-OML75) -- sections with cusps, the star's tip
    built with no tip values, with a minimum angle, and with a minimum thickness and angle, why one
    direction along the body cannot keep both sides' angles at a cusp, why a linear fade makes the
    sides cross near the tip, and the curvature along each outline.
  * `free_form_quarters.svg` (OQ-DES-OML87) -- where a polygon's quarters start under each
    alternative, and the circle points each knot is joined to.

The quoted numbers are computed here. OML72's sections are sampled from OpenVSP itself (the
figure is about what OpenVSP builds), so this script needs an OpenVSP install; OML73's round is
OpenVSP's rule, written out from Code-Eli's source, which the document quotes as confirmed
against OpenVSP's surface. Lengths are millimeters except in OML72 and OML73, which the
document gives in meters.

    uv run python src/Fuselage/tools/draw_oml_layout_sections.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
from figures import data, figure_set, vsp  # noqa: E402
from figures.chart import Axes, power_label  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.geometry import (  # noqa: E402
    arc_points,
    bezier_curvature,
    bezier_derivative,
    bezier_points,
    bezier_split,
    bezier_tangent,
)
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_layout"
DATA_DIR = _HERE.parents[2] / "doc" / "data"

#: Text sizes (page units) for these figures, shown about 900 units wide.
LABEL_PX, TITLE_PX = 11, 12


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


# ---------------------------------------------------------------- OML71
#: The worked example: a 50 mm span from a 100 mm square to an 80 mm one; the top and bottom
#: leave at -2 deg, the sides at -5 deg, and every side has curvature strength K = 0.5.
SHARP_SPAN_MM, SHARP_HALF_CHANGE_MM = 50.0, 10.0
SHARP_TOP_DEG, SHARP_SIDE_DEG, SHARP_K = -2.0, -5.0, 0.5
#: Where along the span panel C reads the two profiles (mm from the 100 mm station).
SHARP_AT_MM = 15.0


def sharp_length_mm() -> float:
    """The length scale: the span combined with the change in half width."""
    return math.hypot(SHARP_SPAN_MM, SHARP_HALF_CHANGE_MM)


def e_along_mm(theta_deg: float, k: float = SHARP_K) -> float:
    """The part of the second derivative E along the body: -l K sin(theta)."""
    return -sharp_length_mm() * k * math.sin(math.radians(theta_deg))


def e_normal_mm(theta_deg: float, k: float = SHARP_K) -> float:
    """The part of E along the side's normal: l K cos(theta)."""
    return sharp_length_mm() * k * math.cos(math.radians(theta_deg))


def _hermite5(s: np.ndarray) -> np.ndarray:
    """The quintic Hermite basis: start point, start D, start E, end E, end D, end point."""
    return np.array([
        1 - 10 * s**3 + 15 * s**4 - 6 * s**5, s - 6 * s**3 + 8 * s**4 - 3 * s**5,
        0.5 * (s**2 - 3 * s**3 + 3 * s**4 - s**5), 0.5 * (s**3 - 2 * s**4 + s**5),
        -4 * s**3 + 7 * s**4 - 3 * s**5, 10 * s**3 - 15 * s**4 + 6 * s**5,
    ])  # fmt: skip


def side_profile_mm(theta_deg: float, count: int = 201) -> np.ndarray:
    """A side's profile (x, nu) in the plane of x and its normal: the quintic Hermite of the
    worked example's span, the same controls at both stations, its strength scaled so that the
    joined sides' speeds along the body are their mean (OQ-DES-OML59) and its E as set. Rows run
    from the 100 mm station to the 80 mm one."""
    ell = sharp_length_mm()
    speeds = [math.cos(math.radians(d)) for d in (SHARP_TOP_DEG, SHARP_SIDE_DEG)]
    th = math.radians(theta_deg)
    d = ell * (sum(speeds) / 2 / math.cos(th)) * np.array([math.cos(th), math.sin(th)])
    e = ell * SHARP_K * np.array([-math.sin(th), math.cos(th)])
    start = np.array([0.0, 50.0])
    end = np.array([SHARP_SPAN_MM, 50.0 - SHARP_HALF_CHANGE_MM])
    h = _hermite5(np.linspace(0.0, 1.0, count))
    return (np.outer(h[0], start) + np.outer(h[1] + h[4], d) + np.outer(h[2] + h[3], e)
            + np.outer(h[5], end))  # fmt: skip


def nu_at_mm(theta_deg: float, x_mm: float) -> float:
    """Where a side is, across the body, at the place x along it: its profile read at x. The
    corner lies at the top's height and the side's width read so."""
    prof = side_profile_mm(theta_deg, 4001)
    return float(np.interp(x_mm, prof[:, 0], prof[:, 1]))


def station_speed_mm() -> float:
    """The joined sides' common speed along the body, the mean of l S cos(theta) with S = 1."""
    speeds = [math.cos(math.radians(d)) for d in (SHARP_TOP_DEG, SHARP_SIDE_DEG)]
    return sharp_length_mm() * sum(speeds) / 2


def profile_bend_per_mm(theta_deg: float, k: float = SHARP_K) -> float:
    """How fast a side's slope across the body changes along it as it leaves the station,
    d2 nu / dx2 = l K / (a^2 cos theta): its profile's second derivative by x, from D and E. At a
    square corner it is also the corner's, along that side's normal."""
    a = station_speed_mm()
    return sharp_length_mm() * k / (a * a * math.cos(math.radians(theta_deg)))


def fig_sharp_point_second_derivative(out: Path) -> Path:
    svg = _page(900, 980, "The second derivative at a sharp point")
    svg.text((20, 26), "A. A station with square corners, seen looking along the body", "klbl")
    x0, y0, a = 60.0, 80.0, 140.0
    svg.path([(x0, y0), (x0 + a, y0), (x0 + a, y0 + a), (x0, y0 + a)], "ink thick", close=True)
    c = (x0 + a, y0)
    svg.dot(c, "dotk", 4)
    svg.text((c[0] + 8, c[1] - 6), "C: a sharp point, where the top meets the right side", "klbl")
    svg.arrow((x0 + a / 2, y0), (x0 + a / 2, y0 - 34), "green", 8)
    svg.text((x0 + a / 2 + 6, y0 - 22), "n_top", "xlbl")
    svg.arrow((x0 + a, y0 + a / 2), (x0 + a + 38, y0 + a / 2), "red", 8)
    svg.text((x0 + a + 42, y0 + a / 2 + 4), "n_side", "gclbl")
    svg.text((x0 + a / 2, y0 + 18), "top", "lbl", "middle")
    svg.text((x0 + a - 8, y0 + a / 2 + 4), "side", "lbl", "end")
    svg.ring((x0 + a / 2, y0 + a / 2 + 30), "ink", 7)
    svg.dot((x0 + a / 2, y0 + a / 2 + 30), "dotk", 2)
    svg.text((x0 + a / 2, y0 + a / 2 + 52), "x, out of the page", "lbl", "middle")
    svg.notes(
        (330, 110),
        ("n_top and n_side: the sides' outward normals, unit vectors in the",
         "station's plane, square to the outline. x: the unit vector along the body.",
         "Each side leaves the station in its own plane: the top in the plane of",
         "x and n_top, the right side in the plane of x and n_side. The lengthwise",
         "curve that starts at C is the edge where the two sides meet, so it",
         "belongs to both of them."),
        step=17,
    )  # fmt: skip

    svg.text((20, 262), "B. Each side's lengthwise curve, seen side-on in its own plane (angles "
             "exaggerated)", "klbl")  # fmt: skip
    for ox, deg, cls, text, name, normal in (
        (70.0, -10.0, "teal", "plbl", "The top: a small angle, so a small part of E along x",
         "n_top"),
        (500.0, -30.0, "red", "gclbl", "The side: a larger angle, so a larger part of E along x",
         "n_side"),
    ):  # fmt: skip
        oy, th = 400.0, math.radians(deg)
        svg.line((ox, oy), (ox + 300, oy), "ghost")
        svg.text((ox + 304, oy + 4), "x", "lbl")
        svg.line((ox, oy + 70), (ox, oy - 120), "ghost")
        svg.text((ox + 5, oy - 112), normal, "lbl")
        u = np.linspace(0, 230, 41)
        bend = 0.0016 * u * u
        curve = np.c_[
            ox + u * math.cos(th) - bend * math.sin(th), oy - u * math.sin(th) - bend * math.cos(th)
        ]
        svg.path(curve, f"{cls} thick")
        svg.dot((ox, oy), "dotk", 4)
        svg.text((ox - 8, oy - 4), "C", "klbl", "end")
        d = (ox + 95 * math.cos(th), oy - 95 * math.sin(th))
        svg.arrow((ox, oy), d, "ink", 8)
        svg.text((d[0] + 6, d[1] + 4), "D", "klbl")
        svg.text((ox + 140, oy - 40), f"leaves at θ = {deg:g}°", text)
        e = (ox - 85 * math.sin(th), oy - 85 * math.cos(th))
        svg.arrow((ox, oy), e, "purple", 9)
        svg.text((e[0] + 6, e[1]), "E", "nclbl")
        svg.line(e, (e[0], oy), "purple dash thin")
        svg.line((ox, oy + 3), (e[0], oy + 3), "purple thick")
        svg.text((e[0] + 6, oy - 8), "part of E along x", "nclbl")
        svg.text((ox - 30, oy + 92), name, text)
    svg.notes(
        (20, 522),
        ("D: the direction and speed the curve leaves the station with. E: how fast that changes, "
         "which bends the curve.",
         "A curvature bends the curve square to D, so E is tipped off the normal by the same "
         "angle θ. With an inward",
         "angle (θ below zero) E leans forward along x; the steeper the side, the larger that "
         "part."),
        step=16,
    )  # fmt: skip

    svg.text((20, 596), "C. Each side keeps its own profile, and the corner is where the two "
             "sides cross", "klbl")  # fmt: skip
    at = SHARP_AT_MM
    plot = Axes(svg, (90, 646, 380, 190), (0.0, SHARP_SPAN_MM), (39.0, 51.0))
    plot.axes((0, 10, 20, 30, 40, 50), (40, 42, 44, 46, 48, 50),
              "x, along the body (mm)", "ν, across the body from the axis (mm)")  # fmt: skip
    plot.line((at, 39.0), (at, 51.0), "ghost")
    nt, ns = nu_at_mm(SHARP_TOP_DEG, at), nu_at_mm(SHARP_SIDE_DEG, at)
    for deg, cls, text, name, nu, label_nu in (
        (SHARP_TOP_DEG, "teal", "plbl", "top", nt, 50.4),
        (SHARP_SIDE_DEG, "red", "gclbl", "side", ns, 48.9),
    ):  # fmt: skip
        prof = side_profile_mm(deg)
        plot.series(prof[:, 0], prof[:, 1], f"{cls} thick")
        svg.dot(plot.at(at, nu), f"h{cls}", 5)
        svg.callout(plot.at(at, nu), plot.at(27.0, label_nu),
                    (f"{name}, θ = {deg:g}°: {nu:.2f} mm",), text,
                    anchor="start")  # fmt: skip

    lo, hi = 47.4, 49.6
    sec = Axes(svg, (610, 646, 190, 190), (lo, hi), (lo, hi))
    sec.axes((47.5, 48.5, 49.5), (47.5, 48.5, 49.5), "across, toward the side (mm)",
             f"up, toward the top (mm), at x = {at:g} mm")  # fmt: skip
    sec.line((lo, nt), (ns, nt), "teal thick")
    sec.line((ns, lo), (ns, nt), "red thick")
    sec.line((ns, nt), (hi, nt), "teal dash thin")
    sec.line((ns, nt), (ns, hi), "red dash thin")
    svg.dot(sec.at(ns, nt), "dotk", 4)
    svg.text((sec.x(ns) + 8, sec.y(nt) - 8), "corner", "klbl")
    svg.notes(
        (20, 902),
        ("Left: the top's and the side's profiles, each as its own controls set it. Right: the "
         "section at x = 15 mm, near its corner:",
         "the top is the teal line at the top's height, the side the red line at the side's "
         "width, and the corner is where they cross.",
         "One lengthwise curve shared by both sides could have only one part of E along x; the "
         "sides as set have two, so the edge is not one."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "sharp_point_second_derivative.svg")


def _turned(
    points: list[tuple[float, float]], scale: float = 1.0, turn_deg: float = 0.0
) -> list[tuple[float, float]]:
    """The outline scaled about its origin and turned by `turn_deg` in its own plane."""
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    return [(scale * (c * y - s * z), scale * (s * y + c * z)) for y, z in points]


def _lens(chord: float, thickness: float, count: int = 24) -> list[tuple[float, float]]:
    """A biconvex section: two circular arcs of the given chord and total thickness (mm)."""
    sag = thickness / 2
    r = (chord**2 / 4 + sag**2) / (2 * sag)
    half = math.asin(chord / 2 / r)
    up = [(r * math.sin(a), r * math.cos(a) - (r - sag)) for a in np.linspace(half, -half, count)]
    return up + [(-y, -z) for y, z in up[1:-1]]


def stress_outlines() -> list[tuple[str, list, list]]:
    """The outlines of OQ-DES-OML71's stress study, (y, z) in mm at the first and second station,
    one per shape (several spans share a shape and differ only in their controls)."""
    sq = [(50.0, -50.0), (50.0, 50.0), (-50.0, 50.0), (-50.0, -50.0)]
    rect = [(100.0, -20.0), (100.0, 20.0), (-100.0, 20.0), (-100.0, -20.0)]
    top = 70 - 80 / math.tan(math.radians(60))
    trap = [(70.0, -40.0), (top, 40.0), (-top, 40.0), (-70.0, -40.0)]
    tip = 100 * math.tan(math.radians(10))
    wedge = [(80.0, 0.0), (-20.0, tip), (-20.0, -tip)]
    ridge = 30 + 50 * math.tan(math.radians(5))
    house = [(50.0, -30.0), (50.0, 30.0), (0.0, ridge), (-50.0, 30.0), (-50.0, -30.0)]
    octagon = [
        (50 * math.cos(math.radians(22.5 + 45 * k)), 50 * math.sin(math.radians(22.5 + 45 * k)))
        for k in range(8)
    ]
    keystone = [(40.0, -40.0), (20.0, 40.0), (-20.0, 40.0), (-40.0, -40.0)]
    return [
        ("squares: eight spans", sq, _turned(sq, 0.8)),
        ("200 × 40 to 160 × 30", rect, _turned(rect, 0.8)),
        ("trapezoid: 60° and 120°", trap, _turned(trap, 0.8)),
        ("wedge: a 20° point", wedge, _turned(wedge, 0.7)),
        ("ridges of 170° and 160°", house, _turned(house, 0.8)),
        ("octagon: 135°", octagon, _turned(octagon, 0.8)),
        ("square to trapezoid: sides turn", sq, keystone),
        ("square turned 20°", sq, _turned(sq, 0.8, 20.0)),
        ("lens: 30° and 19° points", _lens(120, 16), _turned(_lens(120, 16), 0.7)),
    ]


#: Panel B's corner: the angle between the two faces' normals, exaggerated to be seen.
STRESS_TURN_DEG = 15.0


def meeting_shift(delta: float, turn_deg: float) -> float:
    """How far the corner where two faces meet moves along the unmoved face when the other moves
    out by `delta`, the faces' normals `turn_deg` apart: delta / sin(turn)."""
    return delta / math.sin(math.radians(turn_deg))


def fig_sharp_point_stress(out: Path) -> Path:
    svg = _page(900, 720, "Sharp points over a range of shapes")
    svg.text((20, 26), "A. The shapes studied, seen looking along the body: the first station "
             "solid, the second dashed (mm, not to one scale)", "klbl")  # fmt: skip
    for k, (name, first, second) in enumerate(stress_outlines()):
        col, row = k % 5, k // 5
        cx, cy = 100 + 175 * col, 115 + 170 * row
        size = max(max(abs(v) for p in first for v in p), 1.0)
        f = 62 / size
        for pts, cls in ((first, "ink thick"), (second, "ink dash")):
            svg.path([(cx + f * y, cy - f * z) for y, z in pts], cls, close=True)
        svg.text((cx, cy + 82), name, "lbl", "middle")

    svg.text((20, 418), "B. Why a shallow or a sharp corner magnifies a change in either face "
             "(the body lies below both faces)", "klbl")  # fmt: skip
    tau, delta = STRESS_TURN_DEG, 14.0
    t = math.radians(tau)
    ox, oy, run, far = 60.0, 500.0, 300.0, 330.0
    c = (ox + run, oy)
    d = (math.cos(t), math.sin(t))  # face 2 runs down to the right, page coordinates (y down)
    n = (math.sin(t), -math.cos(t))  # its outward normal
    shift = meeting_shift(delta, tau)
    svg.line((ox, oy), c, "teal thick")
    svg.text((ox, oy + 18), "face 1", "plbl")
    svg.line(c, (c[0] + far * d[0], c[1] + far * d[1]), "red thick")
    svg.text((c[0] + 200 * d[0] - 6, c[1] + 200 * d[1] + 20), "face 2", "gclbl", "end")
    moved = (c[0] + shift, oy)
    end = (c[0] + delta * n[0] + far * d[0], c[1] + delta * n[1] + far * d[1])
    svg.line((moved[0] - 40 * d[0], moved[1] - 40 * d[1]), end, "red dash")
    svg.text((end[0] + 6, end[1] - 4), "face 2 moved out by δ", "gclbl")
    tip = (c[0] + far * d[0], c[1] + far * d[1])
    svg.line(tip, (tip[0] + delta * n[0], tip[1] + delta * n[1]), "ink")
    svg.text((tip[0] - 6, tip[1] - 4), "δ", "klbl", "end")
    svg.dot(c, "dotk", 4)
    svg.dot(moved, "dotk", 4)
    svg.line((c[0], oy - 30), (moved[0], oy - 30), "ink")
    for xx in (c[0], moved[0]):
        svg.line((xx, oy - 36), (xx, oy - 4), "ink thin")
    svg.text(((c[0] + moved[0]) / 2, oy - 40), "the corner moves δ / sin τ", "klbl", "middle")
    svg.line(c, (c[0] + 230, oy), "ghost")
    svg.text((c[0] + 234, oy + 4), "face 1 extended", "lbl")
    svg.text((c[0] + 122, oy + 13), f"τ = {tau:g}°", "klbl")
    svg.notes(
        (20, 610),
        ("τ: the angle between the two faces' normals, which is how far the outline turns at the "
         "corner: 90° at a square corner,",
         "10° at a 170° ridge, and 160° at a 20° point. Where two faces meet, moving either face "
         "by δ moves their meeting line",
         f"by δ / sin τ along the other face: by δ at a square corner, by {meeting_shift(1, 10):.1f} "
         f"δ at the 170° ridge and by {meeting_shift(1, 160):.1f} δ at the 20° point.",
         "So at a shallow or a sharp corner, the corner edge follows a change in either side's "
         "controls further. That is",
         "where the two sides as set meet, not an error of the construction."),
        step=17,
    )  # fmt: skip

    return svg.save(out, "sharp_point_stress.svg")


def edge_deviations(
    recs: list[dict[str, str]],
) -> tuple[list[tuple[int, float]], list[tuple[int, float]], float, float]:
    """From oml71_edge_tolerance.csv: the L section's edge deviation (mm) for each point count of
    the direct construction, the worst over every span built for each count, and the general
    fuse's largest deviation and largest declared tolerance (mm)."""
    ok = [r for r in recs if not r["failed"]]
    counts: dict[int, list[tuple[str, float]]] = {}
    for r in ok:
        word, _, rest = r["method"].partition(" ")
        if word == "curve3d" and rest.isdigit():
            counts.setdefault(int(rest), []).append((r["case"], float(r["max_deviation_mm"])))
    l_section = sorted(
        (n, d) for n, rs in counts.items() for c, d in rs if c.startswith("L section")
    )
    worst = sorted((n, max(d for _, d in rs)) for n, rs in counts.items() if len(rs) > 1)
    fuse = [r for r in ok if r["method"] == "fuse"]
    return (
        l_section,
        worst,
        max(float(r["max_deviation_mm"]) for r in fuse),
        max(float(r["max_edge_tol_mm"]) for r in fuse),
    )


def fig_direct_corner_edge(out: Path) -> Path:
    svg = _page(900, 800, "A corner edge built directly through exact points")

    svg.text((20, 26), "A. Looking along the body at one place x: where the corner is", "klbl")
    c = (230.0, 130.0)
    t = math.radians(58.0)
    d2 = (math.cos(t), math.sin(t))
    svg.line((50, c[1]), c, "ink thick")
    svg.line(c, (400, c[1]), "ink dash")
    svg.text((60, c[1] - 10), "side 1", "klbl")
    svg.text((300, c[1] - 10), "side 1 extended", "lbl")
    svg.line(c, (c[0] + 110 * d2[0], c[1] + 110 * d2[1]), "teal thick")
    svg.line(c, (c[0] - 100 * d2[0], c[1] - 100 * d2[1]), "teal dash")
    svg.text((c[0] + 100 * d2[0] + 10, c[1] + 100 * d2[1]), "side 2", "plbl")
    svg.text((c[0] - 100 * d2[0] + 8, c[1] - 100 * d2[1] + 4), "side 2 extended", "lbl")
    svg.dot(c, "dotk", 5)
    svg.text((c[0] - 12, c[1] + 22), "the corner at x", "klbl", "end")
    svg.notes(
        (20, 262),
        ("Each side's patch is exact, and extends past the",
         "corner by evaluating its polynomial further. At each",
         "of n places x along the body, Newton's method finds",
         "the point both sides pass through, to 10⁻¹⁴ in",
         "their parameters."),
        step=16,
    )  # fmt: skip

    svg.text((470, 26), "B. Seen from outside: the corner along the body", "klbl")
    x0, x1 = 500.0, 860.0
    ts = np.linspace(0.0, 1.0, 41)
    edge = [(x0 + (x1 - x0) * u, 160.0 - 22.0 * u + 26.0 * math.sin(math.pi * u)) for u in ts]
    svg.polygon([*edge, (x1, 62.0), (x0, 72.0)], "face1")
    svg.polygon([*edge, (x1, 250.0), (x0, 256.0)], "face2")
    svg.path([(x, y + 34.0) for x, y in edge], "ink dash")
    svg.path(edge, "teal thick")
    for u in np.linspace(0.0, 1.0, 11):
        svg.dot((x0 + (x1 - x0) * u, 160.0 - 22.0 * u + 26.0 * math.sin(math.pi * u)), "dotk", 3.2)
    for x, name, anchor in ((x0, "station", "start"), (x1, "next station", "end")):
        svg.line((x, 56.0), (x, 262.0), "ink thin")
        svg.text((x, 50.0), name, "lbl", anchor)
    svg.text((680, 100), "side 1: its exact patch, bounded by the edge", "klbl", "middle")
    svg.text((680, 236), "side 2: its exact patch, bounded by the edge", "klbl", "middle")
    svg.notes(
        (470, 290),
        ("The corner edge (teal) is a curve through the n",
         "corner points (dots). Each side keeps its exact patch,",
         "bounded by the edge at each corner and by its straight",
         "sides at the stations; the faces are sewn with the",
         "end faces. Dashed: side 1's patch extended past the",
         "corner, not kept. No general fuse is needed."),
        step=16,
    )  # fmt: skip

    l_section, worst, fuse_dev, fuse_tol = edge_deviations(
        data.rows(DATA_DIR / "oml71_edge_tolerance.csv")
    )
    svg.text((20, 420), "C. How far the edge lies from both faces, against the number of points "
             "along each corner (mm)", "klbl")  # fmt: skip
    chart = Axes(svg, (90, 462, 420, 240), (20.0, 500.0), (1e-12, 1e-1), x_log=True, y_log=True)
    decades = [10.0**k for k in range(-12, 0, 2)]
    chart.axes((25, 50, 100, 200, 400), decades, "points along each corner", "mm", grid=True,
               y_fmt=power_label)  # fmt: skip
    for series, line, mark, shape, name in (
        (l_section, "teal", "hteal", "dot", "L section"),
        (worst, "purple", "hpurple", "square", "worst of every span"),
    ):
        xs, ys = [n for n, _ in series], [dv for _, dv in series]
        chart.series(xs, ys, line)
        chart.markers(xs, ys, shape, mark)
        chart.end_label(xs[-1], ys[-1], name, "plbl" if line == "teal" else "nclbl")
    for y, cls, name, lcls, dy in (
        (fuse_tol, "red dash", f"general fuse, declared: {fuse_tol:g}", "gclbl", 4),
        (fuse_dev, "red", f"general fuse, reached: {fuse_dev:.2g}", "gclbl", -4),
        (1e-4, "ink dash", "kernel tolerance: 0.0001", "klbl", 12),
    ):
        chart.level(y, cls)
        svg.text((chart.right + 8, chart.y(y) + dy), name, lcls)
    svg.notes(
        (20, 770),
        ("The kernel's tolerance, 0.0001 mm, is what an exact edge shared by two faces is held at. "
         "Below it the edge is held at it too,",
         "and FreeCAD's full check is clean. The deviation falls fastest from 100 to 200 points."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "direct_corner_edge.svg")


# ---------------------------------------------------------------- OML106
#: Where OQ-DES-OML106's section is cut: 1 mm along the body from the sharp point.
COLLAPSED_CUT_MM = 1.0
#: Its worked example: the square station's half width, the round station's, and its corner radius.
COLLAPSED_HALF_MM = (50.0, 40.0, 10.0)
#: The window of its section plots, (y, z) ranges in micrometers from the point.
FOLD_WINDOW_UM = ((-96.0, -86.0), (-44.0, -34.0))


def smoothstep(f: float) -> float:
    """The corner spread's quintic, 0 at 0 and 1 at 1 with no slope or bend at either end."""
    return f * f * f * (10.0 - 15.0 * f + 6.0 * f * f)


def collapsed_e_along_mm(alternative: int, f: float) -> float:
    """The part along the body of the second derivative that the corner patch's curve at `f`
    takes at the sharp point, under OQ-DES-OML106's alternative 1, 2 or 3, for the worked example;
    f runs across the patch from the top's edge (0) to the side's (1)."""
    top, side = e_along_mm(SHARP_TOP_DEG), e_along_mm(SHARP_SIDE_DEG)
    if alternative == 3:
        return (top + side) / 2
    return top + (side - top) * smoothstep(f)


def collapsed_e_plane_mm(alternative: int, f: float) -> float:
    """The length of the part in the station's plane of that second derivative at a square corner,
    whose two normals are square to each other: spread from each side's own under alternative 1,
    the one in both sides' surfaces under 2 and 3."""
    top, side = e_normal_mm(SHARP_TOP_DEG), e_normal_mm(SHARP_SIDE_DEG)
    if alternative == 1:
        s = smoothstep(f)
        return math.hypot((1 - s) * top, s * side)
    return math.hypot(top, side)


def fold_section(recs: list[dict[str, str]]) -> dict[str, list[tuple[float, float]]]:
    """From oml106_fold_section.csv: each alternative's section (y, z) in micrometers from the
    point, and the top's and the side's lines as one-value lists under their names."""
    out: dict[str, list[tuple[float, float]]] = {}
    for r in recs:
        y = 1000 * float(r["y_mm"]) if r["y_mm"] else math.nan
        z = 1000 * float(r["z_mm"]) if r["z_mm"] else math.nan
        out.setdefault(r["alternative"], []).append((y, z))
    return out


def fig_collapsed_corner(out: Path) -> Path:
    svg = _page(900, 1050, "A corner patch that collapses at a square corner")

    svg.text((20, 26), "A. A square corner at one station facing a rounded one at the next, seen "
             "looking along the body", "klbl")  # fmt: skip
    k = 2.2  # page units per mm
    cx, cy = 150.0, 165.0

    def page(y: float, z: float) -> tuple[float, float]:
        return (cx + k * y, cy - k * z)

    h, rh, r = COLLAPSED_HALF_MM
    c = rh - r  # the round corner's center, on the diagonal
    svg.path([page(a * h, b * h) for a, b in ((1, -1), (1, 1), (-1, 1), (-1, -1))], "ink thick",
             close=True)  # fmt: skip
    quarter = math.pi / 2
    rounded = [
        p
        for a, b, start in ((1, 1, quarter), (1, -1, 0.0), (-1, -1, -quarter), (-1, 1, 2 * quarter))
        for p in arc_points((a * c, b * c), r, start, start - quarter, 16)
    ]
    svg.path([page(*p) for p in rounded], "ink dash", close=True)
    arc = arc_points((c, c), r, quarter, 0.0, 16)
    svg.polygon([page(*p) for p in [(h, h), (c, rh), *map(tuple, arc), (rh, c)]], "face1")
    for edge in ((c, rh), (rh, c)):
        svg.line(page(h, h), page(*edge), "ink thin")
    corner = page(h, h)
    svg.dot(corner, "dotk", 4)
    svg.text((corner[0] + 8, corner[1] - 6), "C", "klbl")
    svg.text((page(0.0, h)[0], corner[1] - 6), "top", "plbl", "middle")
    svg.text((corner[0] + 8, page(h, 0.0)[1]), "side", "gclbl")
    svg.notes(
        (400, 70),
        ("Solid: a 100 mm square with square corners. Dashed: the next station, an",
         "80 mm square with corners of 10 mm, 50 mm further on. Shaded: the corner",
         "patch, the surface between the top and the side over the span. At the",
         "square station it collapses to the point C: every one of its lengthwise",
         "curves starts at C. Its two edges are the top's and the side's own",
         "lengthwise curves at the corner, so the top and the side never meet along",
         "the span. All the patch's curves leave C with one first derivative D,",
         "shared by both sides (decided). Today they share one second derivative E",
         "too, which needs both sides' parts of E along the body to be equal."),
        step=17,
    )  # fmt: skip

    svg.text((20, 330), "B. What the patch's curves take at C, across the patch from the top's "
             "edge to the side's (worked example, mm)", "klbl")  # fmt: skip
    fs = np.linspace(0.0, 1.0, 101)
    styles = {1: ("teal", "plbl"), 2: ("purple", "nclbl"), 3: ("red", "gclbl")}
    left = Axes(svg, (90, 372, 300, 170), (0.0, 1.0), (0.6, 2.4))
    left.axes((0, 0.5, 1), (0.8, 1.2, 1.6, 2.0, 2.4), "across the patch, f",
              "part of E along the body (mm)")  # fmt: skip
    for alt, label, at_f, dx, dy in (
        (1, "1 and 2: spread", 0.7, 10, 18),
        (3, "3: the mean", 0.12, 0, -10),
    ):
        cls, lcls = styles[alt]
        left.series(fs, [collapsed_e_along_mm(alt, f) for f in fs], f"{cls} thick")
        svg.text((left.x(at_f) + dx, left.y(collapsed_e_along_mm(alt, at_f)) + dy), label, lcls)
    for f, name in ((0.0, "the top's own"), (1.0, "the side's own")):
        v = collapsed_e_along_mm(1, f)
        svg.dot(left.at(f, v), "dotk", 3.5)
        svg.text((left.x(f) + (8 if f == 0 else -8), left.y(v) + (16 if f == 0 else -10)),
                 f"{name}: {v:.3f}", "klbl", "start" if f == 0 else "end")  # fmt: skip
    right = Axes(svg, (530, 372, 300, 170), (0.0, 1.0), (10.0, 40.0))
    right.axes((0, 0.5, 1), (10, 20, 30, 40), "across the patch, f",
               "part of E in the station's plane, length (mm)")  # fmt: skip
    for alt, label, at in (
        (1, "1: spread from each side's own", 13.0),
        (2, "2 and 3: one shared", 37.0),
    ):
        cls, lcls = styles[alt]
        right.series(fs, [collapsed_e_plane_mm(alt, f) for f in fs], f"{cls} thick")
        svg.text((right.x(0.05), right.y(at)), label, lcls)

    recs = fold_section(data.rows(DATA_DIR / "oml106_fold_section.csv"))
    top_z, side_y = recs["top line"][0][1], recs["side line"][0][0]
    svg.text((20, 616), f"C. The patch cut {COLLAPSED_CUT_MM:g} mm along the body from C, with "
             "every curvature −0.5 (micrometers from C)", "klbl")  # fmt: skip
    for k_alt, (name, title) in enumerate(
        (("A1", "Alternative 1: the outline crosses itself"),
         ("A2", "Alternative 2: the patch joins the two sides"))
    ):  # fmt: skip
        ox = 90 + 440 * k_alt
        (y0, y1), (z0, z1) = FOLD_WINDOW_UM
        plot = Axes(svg, (ox, 684, 300, 230), (y0, y1), (z0, z1))
        plot.axes(np.arange(y0, y1, 4), np.arange(z0, z1, 4), "y, toward the side",
                  "z, toward the top")  # fmt: skip
        svg.text((ox, 642), title, "klbl")
        plot.line((y0, top_z), (side_y, top_z), "teal thick")
        plot.line((side_y, top_z), (y1, top_z), "teal dash thin")
        plot.line((side_y, z0), (side_y, top_z), "red thick")
        plot.line((side_y, top_z), (side_y, z1), "red dash thin")
        pts = recs[name]
        plot.series([p[0] for p in pts], [p[1] for p in pts], "purple thick")
        for y, z in (pts[0], pts[-1]):
            svg.dot(plot.at(y, z), "dotk", 3)
        left_x, bottom_y = plot.x(y0) + 12, plot.y(z0)
        svg.text((left_x, plot.y(top_z) - 6), "the top", "plbl")
        svg.text((plot.x(side_y) + 5, bottom_y - 12), "the side", "gclbl")
        svg.text((left_x, bottom_y - 36), "inside", "lbl")
        svg.text((left_x, bottom_y - 18), "the body", "lbl")
    svg.notes(
        (20, 985),
        ("Solid lines: the top and the side as set, where the outline runs; dashed: their lines",
         "carried past the corner. Purple: the patch's section, its ends (dots) on the top and on",
         "the side. Under alternative 1 the patch's ends lie past the other side's line, so the",
         "outline crosses itself; under alternative 2 the patch rounds the corner inside it."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "collapsed_corner.svg")


# ---------------------------------------------------------------- OML107
#: OQ-DES-OML107's worked example: a 50 mm span from a 100 mm square with 2 mm corners to an 80 mm
#: square with 10 mm corners; the top and bottom leave level, the sides at -15 deg, curvature 0.
DENT_HALF_MM = (50.0, 40.0)
DENT_RADIUS_MM = (2.0, 10.0)
DENT_TOP_DEG = 0.0
DENT_SIDE_DEG = -15.0
#: Where along the span panels A to C are drawn, in the loft's own parameter (about 10 mm on).
DENT_AT = 0.2
#: Panel C's curvature range (1/mm).
DENT_CURVATURE_RANGE = (-6.0, 2.0)
#: The window of panel D, the measured cut 10 mm along the body: (y, z) ranges in mm.
DENT_WINDOW_MM = ((43.0, 50.0), (43.0, 50.0))


def dent_motion_mm(theta_deg: float, at: float = DENT_AT) -> float:
    """How far a straight side has moved along its outward normal at `at` of the way along the
    worked example's span, beyond where the stations' blend puts it: l sin(theta) times the quintic
    Hermite's two first-derivative weights (the same angle at both stations, curvature 0)."""
    h = _hermite5(np.array(at))
    return sharp_length_mm() * math.sin(math.radians(theta_deg)) * float(h[1] + h[4])


def dent_base(at: float = DENT_AT) -> tuple[float, float]:
    """The stations' blend at `at` without the controls: the corner's radius and its center's
    distance from the axis along each side's normal (mm)."""
    h = _hermite5(np.array(at))
    r = float(h[0] * DENT_RADIUS_MM[0] + h[5] * DENT_RADIUS_MM[1])
    c = float(
        sum(
            w * (half - rad)
            for w, half, rad in zip((h[0], h[5]), DENT_HALF_MM, DENT_RADIUS_MM, strict=True)
        )
    )
    return r, c


def corner_arc_param(psi: np.ndarray) -> np.ndarray:
    """The unit directions (side normal, top normal) of a quarter circle's rational quadratic at its
    own parameter psi, from the side's normal (psi 0) to the top's (psi 1)."""
    w1 = math.sqrt(0.5)
    b0, b1, b2 = (1 - psi) ** 2, 2 * psi * (1 - psi) * w1, psi**2
    den = b0 + b1 + b2
    return np.column_stack([(b0 + b1) / den, (b1 + b2) / den])


def dent_corner(carried: bool, count: int = 401, at: float = DENT_AT) -> np.ndarray:
    """The corner of the worked example's section at `at`, relative to the blended corner's center,
    in (along the side's normal, along the top's): today, each point moved along its own normal by
    the sides' motions spread by the quintic in psi; carried, the mean along the normal and half the
    difference as a move of the whole corner, so it stays a circle."""
    r, _ = dent_base(at)
    side, top = dent_motion_mm(DENT_SIDE_DEG, at), dent_motion_mm(DENT_TOP_DEG, at)
    psi = np.linspace(0.0, 1.0, count)
    n = corner_arc_param(psi)
    if carried:
        half = (top - side) / 2
        return np.array([-half, half]) + (r + (side + top) / 2) * n
    g = np.array([smoothstep(p) for p in psi])
    return (r + side + (top - side) * g)[:, None] * n


def signed_curvature_per_mm(pts: np.ndarray) -> np.ndarray:
    """The curvature of a polyline, positive where it turns the way a convex outline does going from
    the side to the top (counterclockwise in (side normal, top normal)), negative where it is hollow."""
    d1 = np.gradient(pts, axis=0)
    d2 = np.gradient(d1, axis=0)
    return (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.hypot(d1[:, 0], d1[:, 1]) ** 3


def corner_angle_deg(pts: np.ndarray, center: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    return np.degrees(np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0]))


def dent_section(recs: list[dict[str, str]]) -> dict[str, list[tuple[float, float]]]:
    """From oml107_dent_section.csv: each construction's quadrant section (y, z) in mm."""
    out: dict[str, list[tuple[float, float]]] = {}
    for r in recs:
        out.setdefault(r["series"], []).append((float(r["y_mm"]), float(r["z_mm"])))
    return out


def fig_corner_dent(out: Path) -> Path:
    svg = _page(900, 1030, "A small corner between sides that move differently")
    r, _ = dent_base()
    side, top = dent_motion_mm(DENT_SIDE_DEG), dent_motion_mm(DENT_TOP_DEG)
    k = 46.0  # page units per mm
    lim = (-3.2, 3.6)

    def corner_panel(ox: float, title: str, carried: bool) -> None:
        cx, cy = ox + k * -lim[0], 96 + k * lim[1]

        def page(y: float, z: float) -> tuple[float, float]:
            return (cx + k * y, cy - k * z)

        svg.text((ox, 72), title, "klbl")
        # the stations' blend alone: its corner and its two sides, dashed
        svg.path([page(*p) for p in r * corner_arc_param(np.linspace(0, 1, 60))], "ink dash")
        svg.line(page(r, 0.0), page(r, lim[0]), "ink dash")
        svg.line(page(0.0, r), page(lim[0], r), "ink dash")
        # the sides as moved: the right side in by its motion, the top by its own
        # where the straight sides end: at the corner's ends, slid along by the move under B
        reach = (top - side) / 2 if carried else 0.0
        svg.line(page(r + side, reach), page(r + side, lim[0]), "red thick")
        svg.line(page(-reach, r + top), page(lim[0], r + top), "teal thick")
        pts = dent_corner(carried)
        svg.path([page(*p) for p in pts], ("teal" if carried else "purple") + " thick")
        svg.dot(page(0.0, 0.0), "dotk", 3)
        svg.text((page(0.0, 0.0)[0] - 8, page(0.0, 0.0)[1] + 16), "C", "klbl", "end")
        if carried:
            half = (top - side) / 2
            moved = page(-half, half)
            svg.arrow(page(0.0, 0.0), moved, "teal", 6)
            svg.dot(moved, "dotk", 3)
            svg.text((moved[0] - 6, moved[1] - 8), "C moved", "plbl", "end")
        else:
            for psi in (0.0, 0.25, 0.5, 0.75):
                n = corner_arc_param(np.array([psi]))[0]
                a = page(*(r * n))
                b = page(*((r + side + (top - side) * smoothstep(psi)) * n))
                if math.dist(a, b) > 6:
                    svg.arrow(a, b, "purple", 6)
        svg.text((page(r + side, 0.0)[0] + 6, page(0, lim[0])[1] - 10), "side", "gclbl")
        svg.text((page(lim[0], 0)[0] + 4, page(0.0, r + top)[1] - 6), "top", "plbl")

    corner_panel(40, "A. Today: each point moves along its own normal", False)
    corner_panel(480, "B. Carried: the mean along the normal, the corner moved", True)
    svg.notes(
        (40, 440),
        ("The worked example's corner a fifth of the way along the span, about 10 mm on, in mm from the",
         "blended corner's center C. Dashed: where the stations' blend alone puts the outline, a corner of",
         f"radius {r:.2f} mm. The side has moved in by {-side:.2f} mm, the top not at all (red, teal). A: today",
         "each point of the corner moves along its own normal (arrows) by the sides' motions spread by the",
         "quintic, too fast for the small corner: it stands proud of the side and leaves a hollow. B: the",
         f"mean, {(side + top) / 2:.2f} mm, along the normal and the rest as a move of the whole corner: a circle of",
         f"radius {r + (side + top) / 2:.2f} mm meeting both sides."),
        step=16,
    )  # fmt: skip

    svg.text((40, 586), "C. Curvature around the corner; below zero the outline is hollow", "klbl")
    plot = Axes(svg, (90, 616, 300, 230), (0.0, 90.0), DENT_CURVATURE_RANGE)
    plot.axes((0, 30, 60, 90), np.arange(DENT_CURVATURE_RANGE[0], DENT_CURVATURE_RANGE[1] + 1, 1),
              "angle around the corner from the side (deg)", "curvature (1/mm)")  # fmt: skip
    plot.level(0.0, "rule")
    for carried, cls, lcls, at_deg, dy in (
        (False, "purple", "nclbl", 36, 22),
        (True, "teal", "plbl", 60, -10),
    ):
        pts = dent_corner(carried, 2001)
        center = (-(top - side) / 2, (top - side) / 2) if carried else (0.0, 0.0)
        ang, kap = corner_angle_deg(pts, center), signed_curvature_per_mm(pts)
        inside = (ang > 0.2) & (ang < 89.8)
        plot.series(ang[inside], kap[inside], f"{cls} thick")
        at = int(np.argmin(abs(ang - at_deg)))
        svg.text((plot.x(at_deg), plot.y(float(kap[at])) + dy),
                 "carried" if carried else "today", lcls)  # fmt: skip

    recs = dent_section(data.rows(DATA_DIR / "oml107_dent_section.csv"))
    svg.text((500, 586), "D. The body cut 10 mm along the span (mm)", "klbl")
    (y0, y1), (z0, z1) = DENT_WINDOW_MM
    cut = Axes(svg, (530, 616, 230, 230), (y0, y1), (z0, z1))
    cut.axes(np.arange(y0, y1 + 0.5, 1), np.arange(z0, z1 + 0.5, 1), "y, toward the side",
             "z, toward the top")  # fmt: skip
    for name, cls in (
        ("openvsp", "ink dash"),
        ("today", "purple thick"),
        ("carried", "teal thick"),
    ):
        shown = [p for p in recs[name] if y0 <= p[0] <= y1 and z0 <= p[1] <= z1]
        cut.series([p[0] for p in shown], [p[1] for p in shown], cls)
    for i, (cls, caption) in enumerate(
        (("purple thick", "today"), ("teal thick", "carried"), ("ink dash", "OpenVSP"))
    ):
        y = 640 + 22 * i
        svg.line((780, y), (806, y), cls)
        svg.text((812, y + 4), caption, "lbl")
    svg.notes(
        (40, 926),
        ("C: today's curvature turns negative from 1 to 20 degrees round from the side, where the corner",
         "stands proud, down to -5.6 per mm; the carried corner keeps one curvature, 1/radius. D: the true",
         "cut through the built surfaces, read from oml107_dent_section.csv: today's hollow is 0.53 mm deep,",
         "the carried corner has none, and OpenVSP's top and side bow (0.17 mm), since it splines the",
         "sides' angles around the whole section."),
        step=16,
    )  # fmt: skip
    return svg.save(out, "corner_dent.svg")


# ---------------------------------------------------------------- OML72, OML73
#: OpenVSP's general fuselage defaults: each handle's strength.
GENERAL_STRENGTH = 0.83


@dataclass(frozen=True)
class GeneralFuse:
    """OpenVSP's GeneralFuseXSec settings (meters and degrees, as its parameters are)."""

    width: float
    height: float
    max_width_loc: float = 0.0
    top_angle_deg: float = 90.0
    bottom_angle_deg: float = 90.0
    top_strength: float = GENERAL_STRENGTH
    upper_strength: float = GENERAL_STRENGTH
    lower_strength: float = GENERAL_STRENGTH
    bottom_strength: float = GENERAL_STRENGTH

    def params(self) -> dict[str, float]:
        """The settings by OpenVSP's parameter names."""
        return {"Width": self.width, "Height": self.height, "MaxWidthLoc": self.max_width_loc,
                "TopTanAngle": self.top_angle_deg, "BotTanAngle": self.bottom_angle_deg,
                "TopStr": self.top_strength, "UpStr": self.upper_strength,
                "LowStr": self.lower_strength, "BotStr": self.bottom_strength}  # fmt: skip

    def halves(self) -> tuple[np.ndarray, np.ndarray]:
        """The right half's two cubic Beziers (y, z): top to widest point, widest point to
        bottom. Each handle is its strength times a third of the width or height."""
        w, h = self.width, self.height
        t0 = np.array([0.0, h / 2])
        t3 = np.array([w / 2, self.max_width_loc * h / 2])
        a, b = math.radians(self.top_angle_deg), math.radians(self.bottom_angle_deg)
        t1 = t0 + [self.top_strength * w / 3, 0]
        t2 = t3 - self.upper_strength * h / 3 * np.array([math.cos(a), -math.sin(a)])
        b1 = t3 - self.lower_strength * h / 3 * np.array([math.cos(b), math.sin(b)])
        b3 = np.array([0.0, -h / 2])
        b2 = b3 + [self.bottom_strength * w / 3, 0]
        return np.array([t0, t1, t2, t3]), np.array([t3, b1, b2, b3])


#: OML72's two general sections, and the file section's points (y, z).
GENERAL_DEFAULT = GeneralFuse(3.0, 3.0)
GENERAL_LOWERED = GeneralFuse(3.0, 3.0, -0.3, 60.0, 110.0, 0.5, 1.2, 0.8, 1.0)
FILE_POINT_COUNT, FILE_EXPONENT, FILE_LIFT_M = 20, 0.6, 0.25


def file_points() -> list[tuple[float, float]]:
    """The file section's points: a rounded box with a raised top, clockwise from the right."""
    pts = []
    for i in range(FILE_POINT_COUNT):
        a = -2 * math.pi * i / FILE_POINT_COUNT
        c, s = math.cos(a), math.sin(a)
        y = 1.5 * math.copysign(abs(c) ** FILE_EXPONENT, c)
        z = math.copysign(abs(s) ** FILE_EXPONENT, s) + FILE_LIFT_M * c * c
        pts.append((y, z))
    return pts


def fig_general_section_types(out: Path) -> Path:
    svg = _page(900, 1010, "OpenVSP's general fuselage, file and pilot-view sections")
    svg.text((20, 26), "A. GENERAL_FUSE, the general fuselage section: four cubic Bézier curves, "
             "mirrored left to right", "klbl")  # fmt: skip
    cases = (
        (GENERAL_DEFAULT, ("Every setting at OpenVSP's default",), 230.0),
        (GENERAL_LOWERED, ("Widest point 0.3 of the half height down, arriving at 60°",
                           "and leaving at 110°; strengths 0.5, 1.2, 0.8 and 1.0"), 670.0),
    )  # fmt: skip
    reach = 0.0
    for section, label, cx in cases:
        f = Frame(cx, 215, 95)
        pts = vsp.section_points("GENERAL_FUSE", section.params())
        reach = max(reach, float(pts[:, 0].max()))
        svg.path(f.all(pts), "ink thick")
        svg.line(f(-1.84, 0), f(2.0, 0), "ghost")
        svg.line(f(0, -1.74), f(0, 1.74), "ghost")
        up, lo = section.halves()
        for half, cls, ring in ((up, "red dash thin", "red"), (lo, "green dash thin", "green")):
            svg.path(f.all(half), cls)
            for q in half[1:3]:
                svg.ring(f(q), ring, 3.5)
        for q in (up[0], up[3], lo[3]):
            svg.dot(f(q), "dotk", 4)
        svg.text((f(up[0])[0] + 6, f(up[0])[1] - 8), "top", "klbl")
        svg.text((f(up[3])[0] + 8, f(up[3])[1] - 6), "widest point", "klbl")
        svg.text((f(lo[3])[0] + 6, f(lo[3])[1] + 16), "bottom", "klbl")
        svg.notes((cx - 175, 405), label, step=16)
    svg.notes(
        (20, 445),
        ("Width W and Height H: the section's size (m). The widest point lies at y = W/2 and",
         "z = MaxWidthLoc × H/2; 0 puts it at mid height.",
         "Upper curve (red handles), top to widest point: leaves the top level, handle TopStr × W/3;",
         "arrives at angle TopTanAngle, handle UpStr × H/3. Lower curve (green handles), widest",
         "point to bottom: leaves at angle BotTanAngle, handle LowStr × H/3; arrives level, handle",
         "BotStr × W/3. The angles are from the horizontal. Where they add to 180°, as both 90° do,",
         "the curves meet smoothly; otherwise they meet at a corner, which CornerRad rounds",
         f"(OQ-DES-OML73). The section can bulge past y = W/2: on the right it reaches {reach:.3f} m",
         "with W = 3 m. Rings: handle ends."),
        step=17,
    )  # fmt: skip

    svg.text((20, 620), "B. FILE_FUSE, a section read from a file of points", "klbl")
    f = Frame(230, 760, 95)
    pts = file_points()
    svg.path(f.all(vsp.section_points("FILE_FUSE", file_points=pts)), "ink thick")
    for p in pts:
        svg.dot(f(p), "hred", 3.5)
    svg.line(f(-1.84, 0), f(1.84, 0), "ghost")
    svg.line(f(0, -1.26), f(0, 1.26), "ghost")
    svg.notes((20, 905), (f"Red: the {FILE_POINT_COUNT} points as read, scaled to the width and",
                          "height set (here 3 m by 2 m). Black: OpenVSP's closed curve",
                          "through them, cubic between each two points."), step=16)  # fmt: skip

    svg.text((470, 620), "C. AC25_773, the pilot's view of FAA AC 25.773", "klbl")
    f = Frame(680, 760, 1.7)
    for side, cls in (("XSEC_LEFT_SIDE", "teal thick"), ("XSEC_RIGHT_SIDE", "red thick")):
        seat = {"CockpitSide": vsp.constant(side)}
        svg.path(f.all(vsp.section_points("AC25_773", seat, n=2000)), cls)
    svg.line(f(-126, 0), f(126, 0), "ghost")
    svg.line(f(0, -47), f(0, 47), "ghost")
    svg.text((f.ox - 120, f.oy + 70), "left seat", "plbl", "middle")
    svg.text((f.ox + 120, f.oy + 70), "right seat", "gclbl", "middle")
    svg.notes((470, 905), ("Fixed numbers, 140 across and 62 high, in whatever unit the",
                           "model uses; the only choice is the seat. Each seat's outline is",
                           "a polygon of 10 corners, the other seat's mirror image."),
              step=16)  # fmt: skip
    svg.text((20, 990), "Every view looks along the body, y to the right and z up, with the "
             "station's center at the crossing of the dashed axes.")  # fmt: skip
    return svg.save(out, "general_section_types.svg")


# ---------------------------------------------------------------- OML73
#: The worked example: a section 2.5 m wide and 3 m high whose curves meet the widest point at
#: 45 deg (a turn of 90 deg), rounded with r = 0.45 m.
ROUND_SECTION = GeneralFuse(2.5, 3.0, 0.0, 45.0, 45.0)
ROUND_R_M = 0.45
#: Code-Eli's handle factor for each half of its round.
ELI_HANDLE = 4.0 / 3.0


def _at_distance(poles: np.ndarray, corner: np.ndarray, d: float, lo: float, hi: float) -> float:
    """The parameter between `lo` and `hi` whose point lies a straight distance `d` from
    `corner`, by bisection (the distance falls monotonically from one end to the other)."""

    def g(t: float) -> float:
        return float(np.linalg.norm(bezier_points(poles, np.array([t]))[0] - corner)) - d

    a, b = lo, hi
    for _ in range(200):
        m = (a + b) / 2
        a, b = (m, b) if (g(a) > 0) == (g(m) > 0) else (a, m)
    return (a + b) / 2


@dataclass(frozen=True)
class EliRound:
    """Code-Eli's `piecewise::round` at the joint where curve `a` ends and `b` starts."""

    a: np.ndarray  # the first curve, trimmed
    halves: tuple[np.ndarray, np.ndarray]  # the round's two cubics
    b: np.ndarray  # the second curve, trimmed
    center: np.ndarray  # the center of the circle the round is aimed at
    trim: float  # the straight distance from the joint to each cut


def eli_round(a: np.ndarray, b: np.ndarray, r: float) -> EliRound:
    """Code-Eli 709ed73's round, as OpenVSP builds a CornerRad: cut each curve a straight
    distance r / tan(theta/2) from the joint (theta the corner's inside angle, taken from the
    tangents at the joint), aim at the circle of radius r tangent to those tangents, and run a
    cubic from each cut to the circle's nearest point with handles of (4/3) tan(beta/4) r."""
    corner = a[-1]
    u, v = bezier_tangent(a, 1.0), bezier_tangent(b, 0.0)
    theta = math.acos(float(np.clip(-v @ u, -1, 1)))
    trim = r / math.tan(theta / 2)
    ta = _at_distance(a, corner, trim, 1.0, 0.0)
    tb = _at_distance(b, corner, trim, 0.0, 1.0)
    fa, fb = bezier_points(a, np.array([ta]))[0], bezier_points(b, np.array([tb]))[0]
    da, db = bezier_tangent(a, ta), bezier_tangent(b, tb)
    to_corner = corner - (fa + fb) / 2
    to_corner /= np.linalg.norm(to_corner)
    center = corner - to_corner * (r / math.sin(theta / 2))
    near = center + to_corner * r
    chord = (fb - fa) / np.linalg.norm(fb - fa)
    handle = ELI_HANDLE * math.tan((math.pi - theta) / 2 / 4) * r
    first = np.array([fa, fa + da * handle, near - chord * handle, near])
    second = np.array([near, near + chord * handle, fb - db * handle, fb])
    return EliRound(bezier_split(a, ta)[0], (first, second), bezier_split(b, tb)[1], center, trim)


def _offset_point(poles: np.ndarray, t: float, r: float, side: int) -> np.ndarray:
    d = bezier_points(bezier_derivative(poles), np.array([t]))[0]
    n = side * np.array([-d[1], d[0]]) / np.linalg.norm(d)
    return bezier_points(poles, np.array([t]))[0] + r * n


def tangent_circle(a: np.ndarray, b: np.ndarray, r: float) -> tuple[np.ndarray, float, float]:
    """The circle of radius r tangent to both curves inside the turn: its center, where the
    curves' offsets by r cross, and the parameter on each curve where it touches. Newton's
    method from the nearest pair on a grid; the inside is the side nearer the section's center."""
    best: tuple[np.ndarray, float, float] | None = None
    for side in (1, -1):
        ta, tb = np.linspace(0.3, 1, 701), np.linspace(0, 0.7, 701)
        oa = np.array([_offset_point(a, t, r, side) for t in ta])
        ob = np.array([_offset_point(b, t, r, side) for t in tb])
        gap = np.linalg.norm(oa[:, None] - ob[None], axis=2)
        i, j = np.unravel_index(np.argmin(gap), gap.shape)
        x = np.array([ta[i], tb[j]])
        for _ in range(50):
            f = _offset_point(a, x[0], r, side) - _offset_point(b, x[1], r, side)
            h = 1e-7
            jac = np.c_[
                (_offset_point(a, x[0] + h, r, side) - _offset_point(a, x[0] - h, r, side))
                / (2 * h),
                -(_offset_point(b, x[1] + h, r, side) - _offset_point(b, x[1] - h, r, side))
                / (2 * h),
            ]
            x = x - np.linalg.solve(jac, f)
        center = _offset_point(a, x[0], r, side)
        if best is None or np.linalg.norm(center) < np.linalg.norm(best[0]):
            best = (center, float(x[0]), float(x[1]))
    assert best is not None
    return best


def round_curvature_ratio() -> np.ndarray:
    """OpenVSP's round's curvature times r, from one cut to the other."""
    up, lo = ROUND_SECTION.halves()
    t = np.linspace(0, 1, 400)
    halves = eli_round(up, lo, ROUND_R_M).halves
    return np.abs(np.r_[bezier_curvature(halves[0], t), bezier_curvature(halves[1], t)]) * ROUND_R_M


def rounds_apart_m() -> float:
    """How far apart the two rounds are at their middles: OpenVSP's circle point and the arc's
    middle, both on the line from the joint to the centers."""
    up, lo = ROUND_SECTION.halves()
    eli = eli_round(up, lo, ROUND_R_M)
    center, _, _ = tangent_circle(up, lo, ROUND_R_M)
    corner = up[-1]
    arc_mid = center + ROUND_R_M * (corner - center) / np.linalg.norm(corner - center)
    return float(np.linalg.norm(eli.halves[0][-1] - arc_mid))


def _inward_side(a: np.ndarray, center: np.ndarray, t: float, r: float) -> int:
    """Which side (+1 or -1) of curve `a` its offset by r toward `center` lies on."""
    return min((1, -1), key=lambda s: float(np.linalg.norm(_offset_point(a, t, r, s) - center)))


def outline_curvature(alternative: int, count: int = 600) -> tuple[np.ndarray, np.ndarray]:
    """Curvature times r along the right half of the worked example's outline, top to bottom,
    against the distance along it (m) from the middle of the round, for alternative 1 (the arc)
    or 2 (OpenVSP's cubics). The pieces are separated by NaN so that each jump in curvature
    shows as a break, not as a drawn line; the round bends positive."""
    up, lo = ROUND_SECTION.halves()
    r = ROUND_R_M
    t = np.linspace(0, 1, count)
    if alternative == 1:
        center, sa, sb = tangent_circle(up, lo, r)
        pieces = [bezier_split(up, sa)[0], None, bezier_split(lo, sb)[1]]
        pa, pb = bezier_points(up, np.array([sa]))[0], bezier_points(lo, np.array([sb]))[0]
        a0 = math.atan2(*(pa - center)[::-1])
        a1 = math.atan2(*(pb - center)[::-1])
        a1 -= 2 * math.pi if a1 > a0 else 0
        arc = arc_points((float(center[0]), float(center[1])), r, a0, a1, count - 1)
    else:
        eli = eli_round(up, lo, r)
        pieces = [eli.a, *eli.halves, eli.b]
    s_all: list[np.ndarray] = []
    k_all: list[np.ndarray] = []
    start = 0.0
    for piece in pieces:
        if piece is None:
            pts, k = arc, np.full(count, 1.0)
        else:
            pts, k = bezier_points(piece, t), -bezier_curvature(piece, t) * r
        s = start + np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        s_all += [s, np.array([s[-1]])]
        k_all += [k, np.array([np.nan])]
        start = float(s[-1])
    s_cat = np.concatenate(s_all) - start / 2  # the example is symmetric about its middle
    return s_cat, np.concatenate(k_all)


def fig_rounded_joint(out: Path) -> Path:
    svg = _page(
        960,
        1300,
        "A rounded joint between two curves: the arc FreeCAD builds, and OpenVSP's cubics",
    )
    up, lo = ROUND_SECTION.halves()
    corner = up[-1]
    r = ROUND_R_M
    eli = eli_round(up, lo, r)
    center, sa, sb = tangent_circle(up, lo, r)
    pa, pb = bezier_points(up, np.array([sa]))[0], bezier_points(lo, np.array([sb]))[0]
    a0 = math.atan2(*(pa - center)[::-1])
    a1 = math.atan2(*(pb - center)[::-1])
    a1 -= 2 * math.pi if a1 > a0 else 0
    arc = arc_points((float(center[0]), float(center[1])), r, a0, a1, 200)
    t = np.linspace(0, 1, 400)
    cubics = np.vstack([bezier_points(h, t) for h in eli.halves])
    kept = [bezier_points(eli.a, t), bezier_points(eli.b, t)]  # the parts both keep
    # alternative 1's own stretch of curve, from OpenVSP's cut to the arc's touch point
    ta = _at_distance(up, corner, eli.trim, 1.0, 0.0)
    tb = _at_distance(lo, corner, eli.trim, 0.0, 1.0)
    own1 = [bezier_points(up, np.linspace(ta, sa, 60)), bezier_points(lo, np.linspace(sb, tb, 60))]

    # ---- A: the section
    svg.text((20, 26), f"A. The worked example: a general fuselage section {ROUND_SECTION.width:g} m "
             f"wide and {ROUND_SECTION.height:g} m high, its curves meeting at a 90° turn, rounded "
             f"with r = {r:g} m", "klbl")  # fmt: skip
    f = Frame(190, 225, 62)
    for sgn in (1, -1):
        m = np.array([sgn, 1.0])
        for c in (up, lo):
            svg.path(f.all(bezier_points(c, t) * m), "ghost")
        for piece in kept:
            svg.path(f.all(piece * m), "ink")
        svg.path(f.all(cubics * m), "ink thick")
        for piece in (*own1, arc):
            svg.path(f.all(piece * m), "red thick")
    svg.line(f(-1.7, 0), f(1.7, 0), "ghost")
    svg.line(f(0, -1.7), f(0, 1.7), "ghost")
    box0, box1 = f(corner + [-0.75, 0.62]), f(corner + [0.12, -0.62])
    svg.rect(box0, box1[0] - box0[0], box1[1] - box0[1], "frame")
    svg.text((box1[0] + 6, box0[1] + 12), "B, C", "klbl")
    svg.notes((370, 80), (
        "Red: the circular arc of radius r tangent to both curves,",
        "as FreeCAD builds it.",
    ), "gclbl", step=16)  # fmt: skip
    svg.notes((370, 128), (
        "Black, thick: OpenVSP's two cubics, as OpenVSP draws the",
        "same radius. An import holds this shape as Bézier points,",
        "without the radius.",
    ), "klbl", step=16)  # fmt: skip
    svg.notes((370, 208), ("Black, thin: the parts of the curves that both shapes keep.",),
              "klbl")  # fmt: skip
    svg.notes((370, 232), ("Gray, dashed: the section before rounding.",), "lbl")
    svg.notes((370, 268), (
        "At this scale the two rounds are hard to tell apart: they are",
        f"{rounds_apart_m() * 1000:.0f} mm apart at their middles. B and C enlarge the joint.",
    ), "lbl", step=16)  # fmt: skip

    def clip(pts: np.ndarray) -> np.ndarray:
        keep = (corner[0] - pts[:, 0] < 0.75) & (np.abs(pts[:, 1] - corner[1]) < 0.62)
        return pts[keep]

    fine = np.linspace(0, 1, 2000)

    def joint_panel(z: Frame) -> None:
        for c in (up, lo):
            svg.path(z.all(clip(bezier_points(c, fine))), "ghost")
        svg.dot(z(corner), "dotk", 4)
        svg.text((z(corner)[0] + 8, z(corner)[1] + 4), "joint", "klbl")

    # ---- B: alternative 1
    top = 370
    svg.text((20, top), "B. The arc: how FreeCAD builds it", "klbl")
    z = Frame(400, top + 215, 300, corner[0], corner[1])
    joint_panel(z)
    side = _inward_side(up, center, sa, r)
    for c, ts in ((up, np.linspace(0.55, 1, 300)), (lo, np.linspace(0, 0.45, 300))):
        offs = np.array([_offset_point(c, ti, r, side) for ti in ts])
        svg.path(z.all(clip(offs)), "red dash")
    svg.text(
        (z(center)[0] - 6, z(center)[1] - 100), "each curve offset inward by r", "gclbl", "end"
    )
    for p in (pa, pb):
        svg.line(z(center), z(p), "axis")
        svg.ring(z(p), "red", 4)
    svg.text((z(pa)[0] + 8, z(pa)[1] - 6), "touch point", "gclbl")
    svg.text((z(pb)[0] + 8, z(pb)[1] + 14), "touch point", "gclbl")
    for piece in kept:
        svg.path(z.all(clip(piece)), "ink")
    for piece in own1:
        svg.path(z.all(piece), "red thick")
    svg.path(z.all(arc), "red thick")
    svg.dot(z(center), "hred", 3.5)
    svg.text((z(center)[0] - 150, z(center)[1] + 150), "center, where the offsets cross", "gclbl")
    svg.line((z(center)[0] - 100, z(center)[1] + 138), (z(center)[0] - 3, z(center)[1] + 5), "axis")
    svg.notes((20, top + 445), (
        "Each curve is offset inward by r. The offsets cross at",
        f"the arc's center, {np.linalg.norm(center - corner):.2f} m from the joint. The arc",
        "touches each curve at the foot of the perpendicular from",
        f"the center, {np.linalg.norm(pa - corner):.2f} m from the joint, and each curve is cut",
        "there. The arc's curvature is 1/r throughout.",
    ), step=16)  # fmt: skip

    # ---- C: alternative 2
    svg.text((490, top), "C. OpenVSP's cubics: how OpenVSP draws a radius", "klbl")
    z = Frame(870, top + 215, 300, corner[0], corner[1])
    joint_panel(z)
    tu, tl = bezier_tangent(up, 1.0), bezier_tangent(lo, 0.0)
    svg.line(z(corner - tu * 0.75), z(corner), "axis")
    svg.line(z(corner), z(corner + tl * 0.75), "axis")
    svg.text((z(corner - tu * 0.75)[0] - 4, z(corner - tu * 0.75)[1] - 4), "tangent at the joint",
             "lbl", "end")  # fmt: skip
    eli_c = (float(eli.center[0]), float(eli.center[1]))
    svg.path(z.all(arc_points(eli_c, r, 0, 2 * math.pi, 120)), "ghost")
    svg.path(z.all(arc), "red")
    for piece in kept:
        svg.path(z.all(clip(piece)), "ink")
    svg.path(z.all(clip(cubics)), "ink thick")
    svg.dot(z(eli.center), "dotk", 3.5)
    svg.text((z(eli.center)[0] - 8, z(eli.center)[1] + 16), "center of OpenVSP's circle", "klbl",
             "end")  # fmt: skip
    near = eli.halves[0][-1]
    svg.dot(z(near), "dotk", 3)
    svg.text((z(near)[0] - 12, z(near)[1] - 40), "circle's nearest point", "klbl", "end")
    svg.line((z(near)[0] - 10, z(near)[1] - 36), (z(near)[0] - 2, z(near)[1] - 4), "axis")
    for p, dy in ((eli.halves[0][0], -6), (eli.halves[1][-1], 14)):
        svg.ring(z(p), "ink", 4)
        svg.text((z(p)[0] + 8, z(p)[1] + dy), "cut", "klbl")
    svg.notes((490, top + 445), (
        "Each curve is cut where it lies the straight distance",
        f"r·tan(turn/2) = {eli.trim:.2f} m from the joint. A circle of radius r",
        "is placed between the tangents at the joint, and two cubics",
        "run from the cuts to its nearest point. The curves have bent",
        "away from their tangents before the cuts, so the cubics lie",
        "on neither that circle nor an arc of radius r.",
        "Red, thin: the arc, for comparison.",
    ), step=16)  # fmt: skip

    # ---- D: curvature along the outline
    top = 940
    svg.text((20, top), "D. Curvature × r along the outline, through the round (1 is the curvature "
             "of a circle of radius r)", "klbl")  # fmt: skip
    span = 0.55
    b = Axes(svg, (80, top + 30, 800, 190), (-span, span), (-0.4, 1.2))
    b.y_ticks((-0.4, -0.2, 0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2), fmt="{:.1f}".format, grid=True)
    b.x_ticks((-0.5, -0.25, 0, 0.25, 0.5), fmt="{:g}".format)
    b.x_title("distance along the outline from the middle of the round (m)")
    for alt, cls in ((1, "red thick"), (2, "ink thick")):
        s, k = outline_curvature(alt)
        keep = np.abs(s) <= span
        b.series(s[keep], np.where(keep, k, np.nan)[keep], cls)
    s1, k1 = outline_curvature(1)
    s2, k2 = outline_curvature(2)
    svg.text((b.x(0), b.y(1) - 8), "the arc: 1 throughout", "gclbl", "middle")
    mid2 = float(np.nanmin(k2[np.abs(s2) < 0.1]))
    svg.text((b.x(0), b.y(mid2) + 18), f"OpenVSP's cubics: {mid2:.2f} at the middle",
             "klbl", "middle")  # fmt: skip
    svg.text((b.x(-span) + 6, b.y(0.08)), "the upper curve", "lbl")
    svg.text((b.x(span) - 6, b.y(0.08)), "the lower curve", "lbl", "end")
    svg.notes((20, top + 290), (
        "Each round starts where its curve is cut: the arc at the touch points, "
        f"{float(np.nanmax(s1[np.isnan(k1)][:2])):.2f} m along the outline from the middle,",
        f"OpenVSP's cubics at the cuts, {float(np.nanmax(s2[np.isnan(k2)][:3])):.2f} m from it. "
        "Each gap marks a jump in curvature. Below 0 the curves bend the other way:",
        "they are slightly concave near the joint.",
    ), step=16)  # fmt: skip
    return svg.save(out, "rounded_joint.svg")


def straight_pair(r_scale: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """The worked example's joint with each curve replaced by its tangent at the joint, as
    cubic Bezier lines 1.5 m long, so the straight row shares the curved row's framing."""
    up, lo = ROUND_SECTION.halves()
    corner = up[-1]
    tu, tl = bezier_tangent(up, 1.0), bezier_tangent(lo, 0.0)
    a0, b1 = corner - tu * 1.5, corner + tl * 1.5
    a = np.array([a0 + (corner - a0) * k / 3 for k in range(4)])
    b = np.array([corner + (b1 - corner) * k / 3 for k in range(4)])
    return a, b


def alt3_shift_m(bow_m: float) -> float:
    """How far OpenVSP's round lies from the arc of radius 1 m at a 90 deg joint between two
    3 m sides, one bowed by `bow_m` at its middle: the size of alternative 3's switch from the
    arc to OpenVSP's cubics when a straight side is curved by that much."""
    r = 1.0
    joint = np.array([1.0, 1.0])  # puts the arc's center at the origin, as tangent_circle needs
    p0, p1 = np.array([-2.0, 1.0]), joint
    n = np.array([0.0, 1.0])
    a = np.array([p0, p0 + (p1 - p0) / 3 + n * bow_m * 4 / 3, p0 + 2 * (p1 - p0) / 3
                  + n * bow_m * 4 / 3, p1])  # fmt: skip
    b = np.array([joint + np.array([0.0, -3.0]) * k / 3 for k in range(4)])
    eli = eli_round(a, b, r)
    center, _, _ = tangent_circle(a, b, r)
    t = np.linspace(0, 1, 2001)
    pts = np.vstack([bezier_points(h, t) for h in eli.halves])
    return float(np.max(np.abs(np.linalg.norm(pts - center, axis=1) - r)))


def least_radius_ratios() -> list[tuple[str, float]]:
    """Alternative 2's least radius of curvature over r for each measured section, from the
    largest curvature in oml73_rounded_joints.csv; alternative 1's is 1 by construction."""
    out = []
    for rec in data.rows(DATA_DIR / "oml73_rounded_joints.csv"):
        low = " low" if float(rec["width_location"]) != 0 else ""
        name = f"{float(rec['corner_turn_deg']):.0f}°{low}, r {float(rec['radius_m']):.2f} m"
        out.append((name, 1.0 / float(rec["largest_curvature_times_radius"])))
    return out


def fig_rounded_joint_alternatives(out: Path) -> Path:
    svg = _page(960, 1150, "What each alternative builds, and how they compare")
    r = ROUND_R_M
    up, lo = ROUND_SECTION.halves()
    corner = up[-1]
    t = np.linspace(0, 1, 400)
    cols = ((1, "red thick", "gclbl", "Alternative 1: the arc"),
            (2, "ink thick", "klbl", "Alternative 2: OpenVSP's cubics"),
            (3, "teal thick", "plbl", "Alternative 3: arc only between lines"))  # fmt: skip
    rows = (("Between two curves (the worked example)", up, lo),
            ("Between two straight segments, along the same tangents", *straight_pair()))  # fmt: skip

    def built(a: np.ndarray, b: np.ndarray, alt: int, straight: bool) -> list[np.ndarray]:
        """The pieces alternative `alt` builds at the joint of `a` and `b`."""
        use_arc = alt == 1 or (alt == 3 and straight)
        if use_arc:
            c, sa, sb = tangent_circle(a, b, r)
            pa, pb = bezier_points(a, np.array([sa]))[0], bezier_points(b, np.array([sb]))[0]
            a0 = math.atan2(*(pa - c)[::-1])
            a1 = math.atan2(*(pb - c)[::-1])
            a1 -= 2 * math.pi if a1 > a0 else 0
            cc = (float(c[0]), float(c[1]))
            return [bezier_points(bezier_split(a, sa)[0], t), arc_points(cc, r, a0, a1, 200),
                    bezier_points(bezier_split(b, sb)[1], t)]  # fmt: skip
        e = eli_round(a, b, r)
        return [bezier_points(e.a, t), *(bezier_points(h, t) for h in e.halves),
                bezier_points(e.b, t)]  # fmt: skip

    def least_radius(a: np.ndarray, b: np.ndarray, alt: int, straight: bool) -> float:
        """From the exact curves: 1/r on an arc, the cubics' largest curvature otherwise."""
        if alt == 1 or (alt == 3 and straight):
            return r
        fine = np.linspace(0, 1, 4001)
        halves = eli_round(a, b, r).halves
        return 1.0 / max(float(np.max(np.abs(bezier_curvature(h, fine)))) for h in halves)

    def clip(pts: np.ndarray) -> np.ndarray:
        keep = (corner[0] - pts[:, 0] < 0.62) & (np.abs(pts[:, 1] - corner[1]) < 0.5)
        return pts[keep]

    arcs = {}
    for ri, (_title, a, b) in enumerate(rows):
        arcs[ri] = built(a, b, 1, ri == 1)
    for ri, (title, a, b) in enumerate(rows):
        top = 40 + ri * 360
        svg.text((20, top), f"{'AB'[ri]}. {title}", "klbl")
        for ci, (alt, cls, lcls, name) in enumerate(cols):
            ox = 20 + ci * 310
            svg.text((ox, top + 24), name, lcls)
            z = Frame(ox + 230, top + 160, 220, corner[0], corner[1])
            for c in (a, b):
                svg.path(z.all(clip(bezier_points(c, np.linspace(0, 1, 800)))), "ghost")
            pieces = built(a, b, alt, ri == 1)
            if alt != 1:
                svg.path(z.all(arcs[ri][1]), "red")
            for k, p in enumerate(pieces):
                is_round = 0 < k < len(pieces) - 1
                svg.path(z.all(clip(p)), cls if is_round else "ink")
            svg.dot(z(corner), "dotk", 3)
            rho = least_radius(a, b, alt, ri == 1)
            arc_mid = arcs[ri][1][len(arcs[ri][1]) // 2]
            rnd = np.vstack(pieces[1:-1])
            apart = float(np.min(np.linalg.norm(rnd - arc_mid, axis=1)))
            same = {
                (1, 3): "the same arc as alternative 1",
                (0, 3): "the same cubics as alternative 2",
            }
            lines = [f"least radius of curvature {rho:.3f} m",
                     f"{rho / r:.3f} r" + (" (exactly r)" if alt == 1 or (alt == 3 and ri == 1) else ""),
                     f"middle of the round {apart * 1000:.1f} mm from the arc's"]  # fmt: skip
            if (ri, alt) in same:
                lines.append(same[(ri, alt)])
            svg.notes((ox, top + 280), tuple(lines), step=15)
    svg.notes((20, 770), (
        "Red, thin: alternative 1's arc of radius r, drawn in the other columns for comparison. "
        "Gray, dashed: the segments before rounding.",), "lbl")  # fmt: skip

    # ---- C: least radius in every measured section
    top = 820
    svg.text((20, top), "C. Least radius of curvature ÷ r, six measured sections", "klbl")
    ratios = least_radius_ratios()
    g = Axes(svg, (190, top + 20, 260, 6 * 26), (0.85, 1.07), (len(ratios) - 0.5, -0.5))
    for x in (0.9, 1.0, 1.05):
        g.line((x, -0.5), (x, len(ratios) - 0.5), "rule")
    g.x_ticks((0.85, 0.9, 0.95, 1.0, 1.05), fmt="{:.2f}".format)
    for i, (name, v) in enumerate(ratios):
        svg.text((g.left - 8, g.y(i) + 4), name, "lbl", "end")
        svg.marker(g.at(1.0, i), "square", "hred", 4)
        svg.dot(g.at(v, i), "dotk", 4)
    svg.notes((20, top + 220), (
        "Red squares: alternative 1, exactly 1 in every",
        "section. Black dots: alternative 2, and alternative 3,",
        "which builds the same cubics between curves. Below 1,",
        "the wall's inward offset folds at a shallower depth",
        "than r.",
    ), step=15)  # fmt: skip

    # ---- D: alternative 3's switch
    svg.text((500, top), "D. Alternative 3's switch: how far the round moves", "klbl")
    bows = np.array([1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1])
    shifts = np.array([alt3_shift_m(float(b_)) for b_ in bows])
    h = Axes(svg, (580, top + 20, 340, 156), (1e-4, 1e-1), (1e-6, 1e-1), x_log=True, y_log=True)
    h.frame()
    h.x_ticks((1e-4, 1e-3, 1e-2, 1e-1), fmt=power_label)
    h.y_ticks((1e-6, 1e-4, 1e-2), fmt=power_label)
    h.level(6e-4, "rule")
    svg.text((h.right - 4, h.y(6e-4) + 14), "the check's limit, 6 × 10⁻⁴ m", "lbl", "end")
    h.series(bows, shifts, "teal thick")
    h.markers(bows.tolist(), shifts.tolist(), "dot", "hteal", 3)
    svg.text((h.left + (h.right - h.left) / 2, h.bottom + 44), "bow of one 3 m side at its middle (m)",
             "lbl", "middle")  # fmt: skip
    svg.text((h.left - 6, h.top - 8), "round moved (m)", "lbl")
    svg.notes((500, top + 244), (
        "A 90° joint with r = 1 m and one side bowed. Any bow",
        "switches alternative 3 from the arc to OpenVSP's cubics,",
        f"but a {bows[2] * 1000:g} mm bow moves the round only {shifts[2] * 1000:.2f} mm: the",
        "shape changes in proportion to the bow, without a jump.",
    ), step=15)  # fmt: skip
    return svg.save(out, "rounded_joint_alternatives.svg")


# ---------------------------------------------------------------- OML75
#: The star's half size (mm) and exponent, and the other two sections drawn.
CUSP_HALF_MM, STAR_EXPONENT, STAR_SHARPER_EXPONENT = 50.0, 0.5, 0.3
CRESCENT_HALF_HEIGHT_MM, CRESCENT_RISE = 30.0, 2.0
#: The star of exponent 0.5: one quarter as a cubic Bézier from its tip at (50, 0) mm to (0, 50) mm.
STAR_SIDE_MM = np.array([[50.0, 0.0], [50 / 3, 0.0], [0.0, 50 / 3], [0.0, 50.0]])
#: Panel B's tips, made larger than a printed tip needs so that they can be seen: the minimum
#: thickness (mm), the minimum angle (deg) and the transition's length (mm).
TIP_W_MM, TIP_ALPHA_DEG, TIP_L_MM = 0.4, 4.0, 2.0
#: The example of panels C and D: length scale (mm) and the angle every side leaves at (deg).
CUSP_ELL_MM, CUSP_ANGLE_DEG = 50.0, -5.0


def superellipse_half(a: float, b: float, n: float, side: int) -> np.ndarray:
    """The upper (`side` 1) or lower (-1) half of |y/a|^n + |z/b|^n = 1, left to right."""
    y = np.linspace(-a, a, 2001)
    return np.c_[y, side * b * np.maximum(0.0, 1 - np.abs(y / a) ** n) ** (1 / n)]


def star_half_thickness_mm(d: np.ndarray) -> np.ndarray:
    """The star's half thickness d mm back from its right-hand tip: 50 (1 - sqrt(1 - d/50))^2,
    close to d^2/200 near the tip."""
    return CUSP_HALF_MM * (1 - np.sqrt(1 - d / CUSP_HALF_MM)) ** 2


def cusp_side_part_mm() -> float:
    """The part s each side asks along its normal: l sin(theta)."""
    return CUSP_ELL_MM * math.sin(math.radians(CUSP_ANGLE_DEG))


def _bisect(f: Callable[[float], float], lo: float, hi: float) -> float:
    """A root of `f` between `lo` and `hi`, where it changes sign, to the last bit."""
    flo = f(lo)
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm < 0) == (flo < 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def _at(poles: np.ndarray, u: float) -> np.ndarray:
    return bezier_points(poles, np.array([u]))[0]


def wedge_tip_mm(
    side: np.ndarray, w_mm: float, alpha_deg: float, l_mm: float
) -> tuple[list[tuple[str, np.ndarray]], float, float]:
    """The tip next to `side`'s first pole as the smooth union of the cusp with a wedge: w thick at
    the tip, its faces opening at alpha. Returns the pieces from the tip back, as (name, poles): the
    cap (when w > 0), closing the wedge's end at the tip's own extent and leaving it square to the
    axis; the wedge's face, straight; and the quintic blend, over the transition length centered
    where the side's own half thickness overtakes the wedge's, matching the side's position and first
    two derivatives where it rejoins it. Also the distance back at which the side overtakes the
    wedge, and the side's parameter where it resumes. The side's tip is on the y axis, its
    thickness along z. Every step is exact: two roots, a split, and poles placed by formula."""
    x0 = side[0, 0]
    slope = math.tan(math.radians(alpha_deg) / 2)
    d1p = bezier_derivative(side)
    d2p = bezier_derivative(d1p)

    def back(u: float) -> float:
        return float(x0 - _at(side, u)[0])

    def wedge(d: float) -> np.ndarray:
        return np.array([x0 - d, w_mm / 2 + d * slope])

    def gap(u: float) -> float:
        return float(_at(side, u)[1] - (w_mm / 2 + back(u) * slope))

    us = np.linspace(1e-9, 0.5, 5001)
    above = np.array([gap(u) > 0 for u in us])
    if not above.any():
        raise ValueError("the side never grows thicker than the wedge")
    i = int(np.argmax(above))
    u_star = _bisect(gap, float(us[i - 1]), float(us[i]))
    d_star = back(u_star)
    d1, d2, dc = d_star - l_mm / 2, d_star + l_mm / 2, w_mm / 2
    if d1 < dc:
        raise ValueError(f"the transition is longer than the {2 * (d_star - dc):.3g} mm that fits")
    u1 = _bisect(lambda u: back(u) - d1, 0.0, u_star)
    u2 = _bisect(lambda u: back(u) - d2, u_star, 0.5)
    pieces = []
    if w_mm > 0:
        tip = np.array([x0, 0.0])
        cap = [tip, tip + [0, w_mm / 6], tip + [0, w_mm / 3], wedge(0), wedge(dc / 2), wedge(dc)]
        pieces.append(("cap", np.array(cap)))
    start = dc if w_mm > 0 else 0.0
    pieces.append(("face", np.array([wedge(start + (d1 - start) * k / 3) for k in range(4)])))
    run = u2 - u1
    b5 = _at(side, u2)
    b4 = b5 - run / 5 * _at(d1p, u2)
    b3 = 2 * b4 - b5 + run**2 / 20 * _at(d2p, u2)
    blend = [wedge(d1), wedge(d1 + l_mm / 5), wedge(d1 + 2 * l_mm / 5), b3, b4, b5]
    pieces.append(("blend", np.array(blend)))
    return pieces, d_star, u2


def fade(t: np.ndarray, order: int = 3) -> np.ndarray:
    """The lowest-degree polynomial t^q (a + b t + c t^2) that is 1 at t = 1 with its first two
    derivatives zero there, so it reaches the full value smoothly; it vanishes to order q at 0.
    q = 3 gives 10 t^3 - 15 t^4 + 6 t^5."""
    q = order
    m = np.array(
        [[1, 1, 1], [q, q + 1, q + 2], [q * (q - 1), (q + 1) * q, (q + 2) * (q + 1)]], float
    )
    a, b, c = np.linalg.solve(m, [1.0, 0.0, 0.0])
    t = np.clip(np.asarray(t, float), 0.0, 1.0)
    return np.asarray(t**q * (a + b * t + c * t * t))


def side_normal(side: np.ndarray, u: np.ndarray) -> np.ndarray:
    """The outward unit normal of a side running counterclockwise around the center."""
    d = bezier_points(bezier_derivative(side), u)
    n = np.c_[d[:, 1], -d[:, 0]]
    return np.asarray(n / np.linalg.norm(n, axis=1)[:, None])


def cusp_push_mm(u: np.ndarray, rule: str) -> np.ndarray:
    """The across part of a lengthwise curve's first derivative on the star, at side parameter u,
    along the thickness direction at the tip on the y axis, for panel D's controls. "linear": the
    rule a sharp point uses today, the side's own s n(u) less its values at the two tips spread
    linearly along the side; "smoothstep": s n(u) times the fade from each tip to the middle."""
    s = cusp_side_part_mm()
    n = side_normal(STAR_SIDE_MM, u)
    if rule == "linear":
        n0, n1 = side_normal(STAR_SIDE_MM, np.array([0.0, 1.0]))
        return np.asarray(s * (n[:, 1] - (1 - u) * n0[1] - u * n1[1]))
    return np.asarray(s * n[:, 1] * fade(2 * u) * fade(2 * (1 - u)))


def tip_outline_mm(
    w_mm: float, alpha_deg: float, l_mm: float, per: int = 200
) -> tuple[np.ndarray, np.ndarray]:
    """One side of the star's tip, from the tip back past the transition, as points (d back from
    the tip, half thickness) and the signed curvature (1/mm) at each, for one alternative; w = alpha
    = 0 is the cusp as drawn."""
    t = np.linspace(0.0, 1.0, per)
    if w_mm == 0 and alpha_deg == 0:
        rest, u2 = STAR_SIDE_MM, 0.0
        pieces: list[tuple[str, np.ndarray]] = []
    else:
        pieces, _, u2 = wedge_tip_mm(STAR_SIDE_MM, w_mm, alpha_deg, l_mm)
        rest = bezier_split(STAR_SIDE_MM, u2)[1]
    rest = bezier_split(rest, (0.15 - u2) / (1 - u2))[0]
    pts, kap = [], []
    for _, poles in [*pieces, ("side", rest)]:
        pts.append(bezier_points(poles, t))
        kap.append(bezier_curvature(poles, t))
    xy = np.vstack(pts)
    return np.c_[CUSP_HALF_MM - xy[:, 0], xy[:, 1]], np.concatenate(kap)


def fig_cusp_tips(out: Path) -> Path:
    svg = _page(900, 1570, "Sections with cusps, the tip values, and the loft at a cusp")
    svg.text((20, 26), f"A. Sections with cusps, seen along the body (all "
             f"{2 * CUSP_HALF_MM:g} mm across)", "klbl")  # fmt: skip
    a = CUSP_HALF_MM

    def star(n: float) -> np.ndarray:
        return np.vstack([superellipse_half(a, a, n, 1), superellipse_half(a, a, n, -1)[::-1]])

    rise = CRESCENT_RISE * CRESCENT_HALF_HEIGHT_MM
    upper = superellipse_half(a, CRESCENT_HALF_HEIGHT_MM - rise, 2.0, 1) + [0, rise]
    lower = (superellipse_half(a, CRESCENT_HALF_HEIGHT_MM + rise, 2.0, -1) + [0, rise])[::-1]
    crescent = np.vstack([upper, lower]) - [0, CRESCENT_HALF_HEIGHT_MM / 2]
    tips = [(a, 0), (-a, 0), (0, a), (0, -a)]
    panels = (
        (130.0, star(STAR_EXPONENT), tips, (f"exponent {STAR_EXPONENT:g}: the star of four",
                                            "cubic Béziers measured in §3.3")),
        (430.0, star(STAR_SHARPER_EXPONENT), tips, (f"exponent {STAR_SHARPER_EXPONENT:g}",
                                                    "(OpenVSP allows 0.2 and up)")),
        (735.0, crescent, [(a, rise - 15), (-a, rise - 15)],
         (f"exponent 2, height {2 * CRESCENT_HALF_HEIGHT_MM:g} mm, widest points",
          f"{CRESCENT_RISE:g} half-heights above the center: a crescent")),
    )  # fmt: skip
    for cx, pts, cusps, label in panels:
        f = Frame(cx, 165, 1.6)
        svg.path(f.all(pts), "ink thick")
        for p in cusps:
            svg.dot(f(p), "hred", 3.5)
        svg.notes((cx, 272), label, step=16, anchor="middle")
    svg.text((20, 318), "Red dots: the cusps. At each, the two sides arrive along one line, so the "
             "tip has no angle and no thickness.", "gclbl")  # fmt: skip

    # ------------------------------------------------------------ B: the tip three ways
    svg.text((20, 362), f"B. The star's right-hand tip three ways, the same extent "
             f"in each (heights drawn {5:g} times lengths)", "klbl")  # fmt: skip
    view_mm, sx, sy, cy = 13.0, 19.0, 95.0, 500.0
    cases = (
        (30.0, 0.0, 0.0, "ink", "1. The cusp as drawn", ("no tip values; the tip",
                                                         "has no thickness and no angle")),
        (330.0, 0.0, TIP_ALPHA_DEG, "green", "2. A minimum angle α only",
         (f"α = {TIP_ALPHA_DEG:g}°, transition L = {TIP_L_MM:g} mm;", "the tip is a point of angle α")),
        (630.0, TIP_W_MM, TIP_ALPHA_DEG, "purple", "3. Minimum thickness w and angle α",
         (f"w = {TIP_W_MM:g} mm, α = {TIP_ALPHA_DEG:g}°, L = {TIP_L_MM:g} mm;",
          "a cap closes the tip, square to the axis")),
    )  # fmt: skip
    for cx, w_mm, alpha, cls, title, lines in cases:

        def at_b(d: float, y: float, cx: float = cx) -> tuple[float, float]:
            return cx + sx * (view_mm - d), cy - sy * y

        dd = np.linspace(0, view_mm, 400)
        hh = star_half_thickness_mm(dd)
        if w_mm or alpha:
            for sgn in (1, -1):
                svg.path([at_b(u, sgn * v) for u, v in zip(dd, hh, strict=True)], "ghost")
        pts, _ = tip_outline_mm(w_mm, alpha, TIP_L_MM)
        keep = pts[:, 0] <= view_mm
        for sgn in (1, -1):
            svg.path([at_b(u, sgn * v) for u, v in pts[keep]], f"{cls} thick")
        svg.line(at_b(view_mm, 0), at_b(-0.3, 0), "axis")
        svg.line(at_b(0, 0.95), at_b(0, -1.05), "rule")
        svg.text((at_b(0, 0)[0] - 4, at_b(0, 0.95)[1] + 4), "extent", "lbl", "end")
        if w_mm or alpha:
            _, d_star, _ = wedge_tip_mm(STAR_SIDE_MM, w_mm, alpha, TIP_L_MM)
            y_dim = -0.95
            svg.line(at_b(d_star + TIP_L_MM / 2, y_dim), at_b(d_star - TIP_L_MM / 2, y_dim), "axis")
            for e in (d_star - TIP_L_MM / 2, d_star + TIP_L_MM / 2):
                svg.line(at_b(e, y_dim + 0.06), at_b(e, y_dim - 0.06), "axis")
            svg.text((at_b(d_star, y_dim)[0], at_b(0, y_dim)[1] + 16), "L", "lbl", "middle")
            h_star = float(star_half_thickness_mm(np.array([d_star]))[0])
            svg.dot(at_b(d_star, h_star), "dotk", 3)
            svg.text((at_b(d_star, h_star)[0] + 6, at_b(d_star, h_star)[1] - 8), "d*", "klbl")
        if alpha:
            svg.text(at_b(3.2, 0.5), f"faces at α/2 = {alpha / 2:g}°", "xlbl" if cls == "green"
                     else "nclbl", "middle")  # fmt: skip
        if w_mm:
            svg.line(at_b(-0.15, w_mm / 2), at_b(-0.15, -w_mm / 2), "red")
            svg.text(
                (at_b(0, 0)[0] - 6, at_b(0, -w_mm / 2)[1] + 34), f"w = {w_mm:g} mm", "gclbl", "end"
            )
        svg.text((cx, cy + 128), title, "klbl")
        svg.notes((cx, cy + 144), lines, step=16)
    svg.notes((20, 692), (
        "Gray dashes: the section as drawn. Each outline leaves the tip at the drawn "
        "extent and rejoins",
        "the section where the transition L ends; d* is where the section grows thicker than the "
        "wedge. In 2 and 3",
        "the thickness never falls below w and the angle between the sides never below α behind "
        "the tip.",
    ), step=16)  # fmt: skip

    # ------------------------------------------------------------ C: one direction at a cusp
    s = cusp_side_part_mm()
    top = 760.0
    svg.text((20, top), "C. Why one direction along the body cannot keep both sides' angles at a "
             "cusp", "klbl")  # fmt: skip
    cx, cy = 150.0, top + 124
    svg.line((cx - 120, cy), (cx + 40, cy), "ghost")
    u = np.linspace(0, 120, 60)
    svg.path(np.c_[cx - 120 + u, cy - 0.004 * (120 - u) ** 2], "ink thick")
    svg.path(np.c_[cx - 120 + u, cy + 0.004 * (120 - u) ** 2], "ink thick")
    svg.dot((cx, cy), "hred", 4)
    svg.arrow((cx, cy), (cx, cy - 55), "green", 8)
    svg.text((cx + 8, cy - 45), "n̂_A: side A's normal", "xlbl")
    svg.arrow((cx, cy), (cx, cy + 55), "green", 8)
    svg.text((cx + 8, cy + 52), "n̂_B = −n̂_A", "xlbl")
    svg.text((cx - 125, cy - 72), "side A", "klbl")
    svg.text((cx - 125, cy + 66), "side B", "klbl")
    svg.notes(
        (340, top + 42),
        ("Each side asks the across-body part p of the direction",
         "the tip leaves along to have its own part s along its normal:",
         "    p·n̂_A = s_A   and   p·n̂_B = s_B .",
         "With n̂_B = −n̂_A the second reads p·n̂_A = −s_B, so both",
         "hold only if s_A = −s_B. Equal angles give s_A = s_B = s,",
         "and no p exists unless s = 0, the direction straight along",
         f"the body. Example: ℓ = {CUSP_ELL_MM:g} mm, angle {CUSP_ANGLE_DEG:g}°, s = {s:.2f} mm;",
         f"side A asks {s:.2f} mm, side B {-s:+.2f} mm, {2 * abs(s):.2f} mm apart."),
        step=18,
    )  # fmt: skip

    # ------------------------------------------------------------ D: the cause of the wrong cuts
    top = 990.0
    svg.text((20, top), "D. The across part near the tip, against the section's half thickness "
             f"(the star, ℓ = {CUSP_ELL_MM:g} mm, {CUSP_ANGLE_DEG:g}°)", "klbl")  # fmt: skip
    g = Axes(svg, (110, top + 30, 330, 200), (0.01, 10.0), (1e-10, 1.0), x_log=True, y_log=True)
    g.axes((0.01, 0.1, 1, 10), (1e-10, 1e-8, 1e-6, 1e-4, 1e-2, 1.0), "distance back from the tip (mm)",
           "mm", grid=True, x_fmt=power_label, y_fmt=power_label)  # fmt: skip
    uu = np.geomspace(1e-4, 0.1055, 400)  # to 10 mm back
    dd = CUSP_HALF_MM - bezier_points(STAR_SIDE_MM, uu)[:, 0]
    g.series(dd, star_half_thickness_mm(dd), "ink thick")
    g.series(dd, np.abs(cusp_push_mm(uu, "linear")), "red thick")
    g.series(dd, np.abs(cusp_push_mm(uu, "smoothstep")), "green thick")
    g.end_label(10.0, float(star_half_thickness_mm(np.array([10.0]))[0]), "half thickness", "klbl",
                8, 4)  # fmt: skip
    g.end_label(0.012, float(np.abs(cusp_push_mm(np.array([1.2e-4]), "linear"))[0]),
                "linear fade", "gclbl", 4, -32)  # fmt: skip
    g.end_label(0.4, float(np.abs(cusp_push_mm(np.array([4e-3]), "smoothstep"))[0]), "smoothstep",
                "xlbl", 6, 14)  # fmt: skip
    svg.notes((585, top + 40), (
        "Near a cusp the section's half",
        "thickness grows as the square of the",
        "distance back, d²/200 mm. A linear",
        "fade, the rule at other sharp points,",
        "makes the across part near the tip",
        "larger than the section is thick: at",
        "0.1 mm back, 87 times. The two sides,",
        "pushed toward each other, cross in the",
        "span, and FreeCAD cuts the solid wrongly",
        "without a message. The smoothstep fade",
        "vanishes as the cube of the distance, so",
        "it stays below the half thickness: at",
        "0.1 mm back, 0.007 times.",
    ), step=17)  # fmt: skip

    # ------------------------------------------------------------ E: curvature along the outline
    top = 1300.0
    svg.text((20, top), "E. Curvature along each of panel B's outlines, from the tip back",
             "klbl")  # fmt: skip
    g = Axes(svg, (110, top + 30, 560, 170), (0.0, 13.0), (-0.08, 0.02))
    g.axes((0, 2, 4, 6, 8, 10, 12), (-0.08, -0.06, -0.04, -0.02, 0, 0.02),
           "distance back from the tip (mm)", "curvature (1/mm)")  # fmt: skip
    g.line((0, 0), (13, 0), "rule")
    for w_mm, alpha, cls, name in ((0.0, 0.0, "ink", "1"), (0.0, TIP_ALPHA_DEG, "green", "2"),
                                   (TIP_W_MM, TIP_ALPHA_DEG, "purple", "3")):  # fmt: skip
        pts, kap = tip_outline_mm(w_mm, alpha, TIP_L_MM, per=400)
        shown = (pts[:, 0] <= 13.0) & (kap <= 0.02)
        g.series(pts[shown, 0], np.where(kap[shown] >= -0.08, kap[shown], np.nan), f"{cls} thick")
        i = int(np.argmin(np.where(pts[:, 0] <= 13.0, kap, np.inf))) if name != "1" else 40
        g.end_label(float(pts[i, 0]), float(kap[i]), name, "klbl", -4, 18 if name != "1" else 16)
    cap_peak = float(tip_outline_mm(TIP_W_MM, TIP_ALPHA_DEG, TIP_L_MM, per=400)[1].max())
    svg.notes((700, top + 50), (
        "Every curve is continuous:",
        "no step where a piece ends.",
        "2 and 3 are straight (zero,",
        "drawn over each other) along",
        "the wedge's face, then bend",
        "into the section.",
        f"3's cap reaches {cap_peak:.1f} /mm",
        f"within {TIP_W_MM / 2:g} mm of the tip,",
        "off this scale.",
    ), step=17)  # fmt: skip
    return svg.save(out, "cusp_tips.svg")


# ---------------------------------------------------------------- OML87
#: The free-form polygon's knots, clockwise from the middle of its right side (mm), and the
#: radius of the circle it is lofted to.
QUARTER_KNOTS_MM = ((50, 0), (50, -30), (-20, -30), (-50, 10), (10, 30), (50, 25))
QUARTER_CIRCLE_R_MM = 40.0


class Polygon:
    """A closed polygon measured by length from its first knot."""

    def __init__(self, knots: tuple[tuple[float, float], ...]) -> None:
        self.knots = np.array(knots, float)
        ends = np.roll(self.knots, -1, axis=0)
        self.sides = np.linalg.norm(ends - self.knots, axis=1)
        self.starts = np.concatenate([[0.0], np.cumsum(self.sides)])
        self.perimeter = float(self.starts[-1])

    def at(self, s: float) -> np.ndarray:
        """The point a length `s` round from the first knot."""
        s %= self.perimeter
        i = min(int(np.searchsorted(self.starts, s, side="right")) - 1, len(self.sides) - 1)
        f = (s - self.starts[i]) / self.sides[i]
        return self.knots[i] + f * (self.knots[(i + 1) % len(self.knots)] - self.knots[i])

    def length_to(self, p: tuple[float, float]) -> float:
        """The length round to a point that lies on the outline."""
        q = np.array(p, float)
        for i, a in enumerate(self.knots):
            d = self.knots[(i + 1) % len(self.knots)] - a
            f = float(np.dot(q - a, d) / np.dot(d, d))
            if -1e-9 <= f <= 1 + 1e-9 and np.linalg.norm(a + f * d - q) < 1e-6:
                return float(self.starts[i] + f * self.sides[i])
        raise ValueError(f"{p} is not on the outline")


def quarter_starts() -> dict[str, list[float]]:
    """Where quarters 0 to 3 start, by length round the polygon, under alternatives 2 to 4."""
    pg = Polygon(QUARTER_KNOTS_MM)
    st = pg.starts
    return {
        "2": [0.0, st[1] + 0.5 * pg.sides[1], st[3], st[4] + 0.5 * pg.sides[4]],
        "3": [
            0.0,
            pg.length_to((0, -30)),
            pg.length_to((-42.5, 0)),
            pg.length_to((0, 50 / 3 + 10)),
        ],
        "4": [0.0, pg.length_to((15, -30)), st[3], st[4]],
    }


def quarter_labels(starts: list[float] | None) -> list[float]:
    """Each knot's label t: the quarter it lies in plus its share of that quarter's length, or,
    with no quarters (alternative 5), four times its share of the whole outline."""
    pg = Polygon(QUARTER_KNOTS_MM)
    if starts is None:
        return [4 * float(s) / pg.perimeter for s in pg.starts[:-1]]
    labels = []
    for s in pg.starts[:-1]:
        q = max(i for i in range(4) if starts[i] <= s + 1e-9)
        end = starts[q + 1] if q < 3 else pg.perimeter
        labels.append(q + (s - starts[q]) / (end - starts[q]))
    return labels


def fig_free_form_quarters(out: Path) -> Path:
    svg = _page(900, 650, "Where a free-form section's quarters start")
    pg = Polygon(QUARTER_KNOTS_MM)
    r = QUARTER_CIRCLE_R_MM
    starts = quarter_starts()
    panels = (
        ("2. At the present labels (here equal steps)", starts["2"], "purple", "nclbl"),
        ("3. Where the outline crosses the center lines", starts["3"], "green", "xlbl"),
        ("4. Where the outline reaches farthest", starts["4"], "teal", "plbl"),
        ("5. No quarters: the whole outline's length", None, "red", "gclbl"),
    )
    for i, (title, st, cls, text) in enumerate(panels):
        f = Frame(225 + 450 * (i % 2), 175 + 290 * (i // 2), 2.3)
        svg.text((f.ox - 205, f.oy - 125), title, "klbl")
        svg.line(f(-62, 0), f(62, 0), "ghost")
        svg.line(f(0, -40), f(0, 40), "ghost")
        svg.path(f.all(np.vstack([pg.knots, pg.knots[:1]])), "ink thick")
        svg.path(f.all(arc_points((0, 0), r, 0, 2 * math.pi, 120)), "ghost")
        labels = quarter_labels(st)
        for k, t in enumerate(labels):
            angle = -t * math.pi / 2
            on_circle = (r * math.cos(angle), r * math.sin(angle))
            svg.line(f(pg.knots[k]), f(on_circle), cls)
            svg.dot(f(pg.knots[k]), "dotk", 3.2)
            svg.dot(f(on_circle), f"h{cls}", 2.6)
            if i == 0:
                kx, ky = pg.knots[k]
                svg.text((f(kx, ky)[0] + (8 if kx > 0 else -8), f(kx, ky)[1] + (14 if ky < 0 else -6)),
                         f"K{k}", "klbl", "start" if kx > 0 else "end")  # fmt: skip
        if st is not None:
            for q in (1, 2, 3):
                svg.marker(f(pg.at(st[q])), "diamond", cls, 6)
        svg.text((f.ox - 205, f.oy + 118), "labels: " + ", ".join(f"{t:.3f}" for t in labels), text)
    svg.notes((20, 612), ("Black: a pentagon 100 mm × 60 mm, knots K0 to K5 from the middle of its "
                          "right side, clockwise.",
                          f"Gray, dashed: a circle of {2 * r:g} mm. Diamonds: where quarters 1, 2 "
                          "and 3 start."), step=16)  # fmt: skip
    return svg.save(out, "free_form_quarters.svg")


FIGURES = (
    fig_sharp_point_second_derivative,
    fig_sharp_point_stress,
    fig_collapsed_corner,
    fig_corner_dent,
    fig_direct_corner_edge,
    fig_general_section_types,
    fig_rounded_joint,
    fig_rounded_joint_alternatives,
    fig_cusp_tips,
    fig_free_form_quarters,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
