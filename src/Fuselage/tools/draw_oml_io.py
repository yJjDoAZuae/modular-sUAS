"""The figures of `doc/design/oml.md` sections 4 to 6: the import from OpenVSP, the export to it,
and the check that the two agree.

These sections describe methods more than shapes, so most figures here draw a rule from its
formula or from the construction's own section code, and a few are schematics with the method's
true counts. Each says which in its caption:

  * `copy_origin.svg` (4) -- a component's copy across the YZ plane about the model's origin and
    about its own, which OpenVSP's `Sym_Ancestor_Origin_Flag` chooses between (a schematic).
  * `added_spacing.svg` (5) -- where the export puts the stations it adds, by the mid-span formula
    and by even spacing, for three counts.
  * `edit_curve_frame.svg` (5) -- the edit curve the export writes on a keystone rounded
    rectangle, drawn from `oml.plane_sections`: its frame, quarter points and knots.
  * `check_sampling.svg` (6) -- where the equivalence check samples, in the surface's parameters,
    and its search around the largest values (a schematic with the check's counts).
  * `crease_angle.svg` (6) -- why the angle beside a crease is taken to the nearer face (a
    schematic).

    uv run python src/Fuselage/tools/draw_oml_io.py [--out DIR]

Writes `doc/design/img/oml_io/*.svg` by default.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import oml_export  # noqa: E402
from draw_oml_loft import Svg  # noqa: E402
from oml import definition as od  # noqa: E402
from oml import plane_sections as ps  # noqa: E402
from oml import sections as sc  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_io"


# ---------------------------------------------------------------- 4, copies
COPY_X_M = 0.3  # the component's position along x in the schematic


def body_outline(x0: float, length: float = 0.4, radius: float = 0.06) -> np.ndarray:
    """A plan-view body for the schematic: a rounded nose and a tapered tail, from x0 along +x."""
    s = np.linspace(0.0, 1.0, 120)
    half = radius * np.where(
        s < 0.3,
        np.sqrt(np.clip(1.0 - ((0.3 - s) / 0.3) ** 2, 0.0, None)),
        1.0 - 0.6 * (s - 0.3) / 0.7,
    )
    top = np.column_stack([x0 + length * s, half])
    return np.vstack([top, (top * [1, -1])[::-1]])


def copied(points: np.ndarray, about_x: float) -> np.ndarray:
    """The points reflected across the plane x = about_x, as a YZ copy is."""
    return points * [-1, 1] + [2.0 * about_x, 0.0]


def fig_copy_origin(out: Path) -> Path:
    W, H = 900, 300
    svg = Svg(
        W,
        H,
        "a component's copy across the YZ plane about the model's origin, which the import reads, "
        "and about the component's own origin, which it refuses",
    )
    k = 560.0
    ox, oy = 450, 150

    def to(q):
        return (ox + q[0] * k, oy - q[1] * k)

    svg.line(to((-0.6, 0)), to((0.6, 0)), "axis")
    svg.line(to((0, -0.15)), to((0, 0.15)), "rule")
    svg.text((to((0, 0.15))[0] + 4, to((0, 0.15))[1] + 4), "x = 0: the model's YZ plane", "lbl")
    body = body_outline(COPY_X_M)
    svg.path([to(q) for q in body], "sec", close=True)
    svg.path([to(q) for q in copied(body, 0.0)], "teal", close=True)
    svg.path([to(q) for q in copied(body, COPY_X_M)], "red", close=True)
    svg.line(to((COPY_X_M, -0.13)), to((COPY_X_M, 0.13)), "rule")
    svg.dot(to((COPY_X_M, 0)), "dotk", 3.0)
    svg.dot(to((0, 0)), "dotk", 3.0)
    svg.text(
        (to((COPY_X_M, -0.13))[0] + 4, to((COPY_X_M, -0.13))[1] + 12),
        "the component's origin",
        "lbl",
    )
    svg.text(to((COPY_X_M + 0.12, 0.09)), "the component", "klbl")
    svg.text(to((-0.72, 0.09)), "copy about the model's origin: read", "plbl")
    svg.text(to((-0.1, -0.11)), "copy about its own origin: refused", "gclbl")
    svg.dot(to((-COPY_X_M, 0)), "dotk", 3.0)
    svg.arrow(to((-COPY_X_M, -0.135)), to((COPY_X_M, -0.135)), "purple", head=5)
    svg.text(
        (to((0.0, -0.135))[0], to((0.0, -0.135))[1] + 14),
        f"moved by twice the component's x, 2 × {COPY_X_M:g} m",
        "nclbl",
        "middle",
    )
    return svg.save(out, "copy_origin.svg")


# ---------------------------------------------------------------- 5, added stations
SPACING_COUNTS = (3, 6, 9)


def mid_span_spacing(n: int) -> np.ndarray:
    """The rounded-rectangle span's stations, in its lengthwise parameter: halfway between even
    spacing and its inverse-cosine map (oml.md section 5)."""
    f = np.arange(1, n + 1) / (n + 1)
    return 0.5 * (f + np.arccos(1.0 - 2.0 * f) / np.pi)


def even_spacing(n: int) -> np.ndarray:
    """The edit-curve span's stations: evenly spaced along the body."""
    return np.arange(1, n + 1) / (n + 1)


def fig_added_spacing(out: Path) -> Path:
    W, H = 900, 300
    svg = Svg(
        W,
        H,
        "where the export puts the stations it adds: mid-span spacing crowds them toward the "
        "middle of a rounded-rectangle span, and an edit-curve span spaces them evenly",
    )
    x0, w = 150, 700
    for j, n in enumerate(SPACING_COUNTS):
        for i, (rule, cls, label) in enumerate(
            [(mid_span_spacing, "hred", "mid-span"), (even_spacing, "hteal", "even")]
        ):
            y = 70 + 75 * j + 22 * i
            svg.line((x0, y), (x0 + w, y), "axis")
            for end in (0.0, 1.0):
                svg.line((x0 + w * end, y - 8), (x0 + w * end, y + 8), "ink")
            for s in rule(n):
                svg.dot((x0 + w * s, y), cls, 4.0)
            svg.text((x0 - 10, y + 4), f"N = {n}, {label}", "lbl", "end")
    svg.text(
        (x0, 36),
        "the span from the definition's station a (left) to station b (right), in its lengthwise parameter",
        "lbl",
    )
    svg.text(
        (x0, H - 14),
        "red: mid-span spacing, s_k = (f_k + arccos(1 - 2 f_k) / π) / 2 with f_k = k / (N + 1); teal: even spacing, f_k",
        "lbl",
    )
    return svg.save(out, "added_spacing.svg")


#: The section the edit-curve figure cuts: a keystone rounded rectangle 100 by 80 mm with 10 mm
#: corners. Its own joints at the sides' middles are at the center's height, so the quarter points
#: fall on them.
KEYSTONE_SECTION = od.RoundedRectangle(
    0.1, 0.08, dict.fromkeys(od.Corner, 0.01), 0.0, 0.0, 0.3, True
)
SPAN_LENGTH_M = 0.05


def edit_curve() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The edit curve the export writes halfway along a span between two such stations, from its own
    code: its knots (m), their t, and its Bezier poles (m), three to a segment."""
    nose = od.only_segment(od.read(oml_export.OML_DIR / "nose.toml"))
    level = {d: dict.fromkeys(od.Side, od.SideControls(0.0, 1.0, 0.0, 0.0)) for d in od.Direction}
    stations = tuple(
        replace(
            nose.stations[2],
            name=f"s{i}",
            x_m=SPAN_LENGTH_M * i,
            section=KEYSTONE_SECTION,
            controls=level,
            continuity=0,
            closure=od.closure(od.ClosureType.FLAT),
        )
        for i in range(2)
    )
    cut = ps.SpanSections(replace(nose, stations=stations), 0).at(SPAN_LENGTH_M / 2)
    curve = cut.curve
    poles = np.array(curve.points) * [curve.width_m, curve.height_m] + [cut.y_m, cut.z_m]
    return poles[::3], np.array(curve.t), poles


def edit_curve_points(poles: np.ndarray, per: int = 12) -> np.ndarray:
    """Points along the closed cubic Bezier curve the poles describe."""
    n = len(poles) // 3
    f = np.linspace(0.0, 1.0, per)[:, None]
    out = []
    for k in range(n):
        p0, p1, p2 = poles[3 * k : 3 * k + 3]
        p3 = poles[(3 * k + 3) % len(poles)]
        out.append(
            (1 - f) ** 3 * p0 + 3 * (1 - f) ** 2 * f * p1 + 3 * (1 - f) * f**2 * p2 + f**3 * p3
        )
    return np.vstack(out)


def joints(section: sc.Section) -> np.ndarray:
    """The section's piece joints: where one line or arc ends and the next begins."""
    return np.array([g.point(0.0) for g in section.segments])


def fig_edit_curve_frame(out: Path) -> Path:
    W, H = 900, 420
    svg = Svg(
        W,
        H,
        "the edit curve the export writes halfway along a span of keystone rounded rectangles: its "
        "frame, its four quarter points at t = 0 to 3, its piece joints, and four segments to each "
        "piece",
    )
    knots, t, poles = edit_curve()
    k = 3000.0
    ox, oy = 300, 210

    def to(q):
        return (ox + q[0] * k, oy - q[1] * k)

    svg.path([to(q) for q in edit_curve_points(poles)], "sec", close=True)
    top, bottom = knots[:, 1].max(), knots[:, 1].min()
    z_mid = (top + bottom) / 2
    svg.line(to((-0.075, z_mid)), to((0.075, z_mid)), "rule")
    svg.line(to((0, bottom - 0.006)), to((0, top + 0.006)), "rule")
    svg.dot(to((0.0, z_mid)), "dotk", 3.0)
    quarter = np.isclose(t, np.round(t), atol=1e-12)
    at_joint = [
        bool(
            np.min(np.linalg.norm(joints(sc.rounded_rectangle(KEYSTONE_SECTION, "s")) - q, axis=1))
            < 1e-6
        )
        for q in knots
    ]
    for q, is_q, is_j in zip(knots, quarter, at_joint, strict=True):
        if is_q:
            continue
        svg.dot(to(q), "hink" if is_j else "dot", 3.2 if is_j else 2.2)
    places = [(10, 4, "start"), (8, 18, "start"), (-10, 4, "end"), (8, -8, "start")]
    for q, tv in zip(knots[quarter], t[quarter], strict=True):
        svg.dot(to(q), "hred", 4.5)
        dx, dy, anchor = places[int(round(tv))]
        svg.text((to(q)[0] + dx, to(q)[1] + dy), f"t = {tv:.0f}", "gclbl", anchor)
    width = 2 * knots[0, 0]
    x1 = 0.068
    svg.line(to((x1, bottom)), to((x1, top)), "purple")
    svg.text((to((x1, z_mid))[0] + 6, to((x1, z_mid))[1] - 8), "height", "nclbl")
    svg.text(
        (to((x1, z_mid))[0] + 6, to((x1, z_mid))[1] + 8), f"{(top - bottom) * 1000:.0f} mm", "nclbl"
    )
    y1 = bottom - 0.012
    svg.arrow(to((0.0, y1)), to((-width / 2, y1)), "purple", head=5)
    svg.arrow(to((0.0, y1)), to((width / 2, y1)), "purple", head=5)
    svg.text(
        (to((0, y1))[0], to((0, y1))[1] + 14),
        f"width {width * 1000:.0f} mm, at the center's height",
        "nclbl",
        "middle",
    )
    notes = [
        "Keystone 0.3, 100 × 80 mm, 10 mm corners. Drawn",
        "from the curve the export writes, halfway along",
        "a span of two such stations.",
        "",
        "Center (black dot): midway between the highest",
        "and lowest points; width at its height.",
        "Red: OpenVSP's quarter points, t = 0 to 3, here",
        "at the joints in the sides' middles.",
        "Black: piece joints, where a corner meets a side.",
        "Purple: the other knots, four segments to a piece.",
        f"{len(knots)} segments in all.",
    ]
    for j, line in enumerate(notes):
        svg.text((585, 90 + 16 * j), line, "lbl")
    return svg.save(out, "edit_curve_frame.svg")


# ---------------------------------------------------------------- 6, the check
GRID_ALONG, GRID_AROUND = 41, 64
STATION_BAND = 0.02
SEARCH_STARTS = 5
SEARCH_POINTS = 9


def between_grid(stations: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
    """The check's grid between the stations, in OpenVSP's parameters scaled to [0, 1]: 41 values
    along by 64 around, leaving out any within 0.02 of a station's parameter."""
    u = np.linspace(0.0, 1.0, GRID_ALONG)
    keep = np.min(np.abs(u[:, None] - np.array(stations)[None, :]), axis=1) > STATION_BAND
    return u[keep], np.arange(GRID_AROUND) / GRID_AROUND


def fig_check_sampling(out: Path) -> Path:
    W, H = 900, 420
    svg = Svg(
        W,
        H,
        "where the equivalence check samples a body of two spans, in the surface's parameters: the "
        "stations' sections, the grid between them with a band left out, and the search around the "
        "largest values",
    )
    stations = (0.0, 0.5, 1.0)
    x0, y0, w, h = 120, 60, 520, 300
    u, v = between_grid(stations)

    def tp(a, b):
        return (x0 + w * a, y0 + h * b)

    for s in stations:
        svg.add(
            f'<rect class="band" x="{x0 + w * max(s - STATION_BAND, 0):.1f}" y="{y0}" '
            f'width="{w * (min(s + STATION_BAND, 1) - max(s - STATION_BAND, 0)):.1f}" height="{h}"/>'
        )
        svg.line(tp(s, 0), tp(s, 1), "red")
    for a in u:
        for b in v:
            svg.dot(tp(a, b), "dotk", 0.9)
    # the search: around each of five large grid values, 9 by 9 points over one cell each way,
    # then twice more, each a quarter the size (illustrative places)
    starts = [(u[6], v[20]), (u[13], v[44]), (u[27], v[10]), (u[31], v[52]), (u[22], v[33])]
    du, dv = u[1] - u[0], v[1] - v[0]
    for a, b in starts[:SEARCH_STARTS]:
        for scale, cls in ((1.0, "purple"), (0.25, "teal")):
            half_u, half_v = du * scale, dv * scale
            svg.add(
                f'<rect class="{cls}" x="{x0 + w * (a - half_u):.1f}" y="{y0 + h * (b - half_v):.1f}" '
                f'width="{2 * w * half_u:.1f}" height="{2 * h * half_v:.1f}"/>'
            )
        svg.dot(tp(a, b), "hpurple", 2.6)
    svg.text((x0, y0 - 24), "u, along the body (stations red, band left out shaded)", "lbl")
    svg.text((x0 - 10, y0 + h / 2), "v, around", "lbl", "end")
    notes = [
        f"Grid between stations: {GRID_ALONG} values along",
        f"by {GRID_AROUND} around, less those within",
        f"{STATION_BAND} of a station (shaded).",
        "",
        "At each station: its exact section",
        "at 64 points, both ways.",
        "",
        f"Search: from the {SEARCH_STARTS} largest grid",
        f"values, {SEARCH_POINTS} by {SEARCH_POINTS} points over one",
        "cell each way (purple), then twice",
        "more, each a quarter the size (teal):",
        "1215 more points.",
        "",
        "Schematic: grid and counts are the",
        "check's; the five places are not.",
    ]
    for j, line in enumerate(notes):
        svg.text((x0 + w + 24, y0 + 10 + 15 * j), line, "lbl")
    return svg.save(out, "check_sampling.svg")


CREASE_GAP_M = 0.012  # drawn far larger than the distance tolerance, to be seen


def fig_crease_angle(out: Path) -> Path:
    W, H = 900, 320
    svg = Svg(
        W,
        H,
        "two square corners, OpenVSP's a little beside the solid's: a point on OpenVSP's right face "
        "has the solid's corner as its nearest point, where the solid's bottom face's normal is 90 "
        "degrees off and its right face's agrees, so the nearer is used",
    )
    k = 2600.0
    ox, oy = 250, 150
    gap = CREASE_GAP_M

    def to(q):
        return (ox + q[0] * k, oy - q[1] * k)

    solid = np.array([[-0.08, 0.0], [0.0, 0.0], [0.0, 0.04]])
    vsp = solid + [gap, -gap]
    inside = [to(q) for q in (*solid, (-0.08, 0.04))]
    svg.add(
        '<path class="band" d="M ' + " L ".join(f"{x:.1f},{y:.1f}" for x, y in inside) + ' Z"/>'
    )
    svg.path([to(q) for q in solid], "sec")
    svg.path([to(q) for q in vsp], "red")
    p = np.array([gap, -gap / 2])
    corner = np.array([0.0, 0.0])
    svg.line(to(p), to(corner), "rule")
    svg.arrow(to(p), to(p + [0.03, 0.0]), "red", head=5)
    svg.text((to(p + [0.03, 0])[0] + 6, to(p + [0.03, 0])[1] + 4), "OpenVSP's normal", "gclbl")
    svg.arrow(to(corner), to(corner + [0.0, -0.035]), "ink", head=5)
    svg.text(
        (to(corner + [0, -0.035])[0] + 8, to(corner + [0, -0.035])[1] + 4),
        "the solid's bottom face's normal: 90° off",
        "lbl",
    )
    svg.arrow(to(corner), to(corner + [0.03, 0.0]), "ink", head=5)
    svg.text(
        (to(corner + [0.03, 0])[0] + 6, to(corner + [0.03, 0])[1] - 18),
        "its right face's normal:",
        "lbl",
    )
    svg.text(
        (to(corner + [0.03, 0])[0] + 6, to(corner + [0.03, 0])[1] - 4),
        "0°, the nearer, used",
        "lbl",
    )
    svg.dot(to(p), "hpurple", 3.5)
    svg.dot(to(corner), "dotk", 3.0)
    svg.text((to(p)[0] + 8, to(p)[1] + 22), "point on OpenVSP's surface", "nclbl")
    svg.text((to(corner)[0] - 8, to(corner)[1] - 8), "nearest point of the solid", "lbl", "end")
    svg.text(to((-0.078, 0.032)), "the solid (shaded)", "klbl")
    svg.text((to((-0.08, 0))[0], to((-0.08, 0))[1] + 48), "red: OpenVSP's surface", "gclbl")
    notes = [
        "The point lies past the solid's edge but on",
        "OpenVSP's right face. Its nearest point of the",
        "solid is the corner, where two normals meet,",
        "90° apart, though the surfaces are within the",
        "distance tolerance of each other.",
        "",
        "So within that distance of a crease of the",
        "solid (over 0.01 rad), the angle is taken to",
        "the nearer of the normals on its two sides.",
        "At a crease of OpenVSP's own, its normals",
        "10⁻⁴ of a turn to each side are used, and the",
        "larger angle kept.",
        "",
        "Schematic: the gap is drawn far wider than",
        "the tolerance.",
    ]
    for j, line in enumerate(notes):
        svg.text((585, 40 + 16 * j), line, "lbl")
    return svg.save(out, "crease_angle.svg")


FIGURES = (
    fig_copy_origin,
    fig_added_spacing,
    fig_edit_curve_frame,
    fig_check_sampling,
    fig_crease_angle,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md sections 4 to 6 into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    return [figure(out) for figure in FIGURES]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=IMG_DIR, help="directory to write the SVGs to")
    args = parser.parse_args(argv)
    for path in draw_all(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
