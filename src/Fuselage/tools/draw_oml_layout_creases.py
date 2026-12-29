"""The crease figures of `doc/design/oml.md`'s open questions on corrections between stations.

  * `slew_crease.svg` (OQ-DES-OML93) -- a slewed corner's sliding direction; the section a third
    of the way along, as built and corrected; and how far each alternative moves the surface along
    the normal, around the outline.
  * `square_corner_crease.svg` (OQ-DES-OML94) -- a square-cornered station and a keystoned
    round-cornered one; the crease along the body as built; and the distance each alternative
    moves the surface and the tightest cut it leaves, against how far the sides lean.
  * `tip_blend.svg` (OQ-DES-OML98) -- the rate at which a tip's derivative rises around it, across
    a side's middle, as built and under each alternative; and the distance each moves the surface.

The OML93 panels are computed from the formulas the question gives, on its worked example; the
half side's tracing polynomial is the one the loft builds for that body. The OML94 crease is read
from the loft as built, and the distances and cut curvatures in the last two figures are drawn from
`doc/data/oml94_square_corner_corrections.csv` and `doc/data/oml98_tip_blends.csv`. Lengths are
millimeters on the page; the bodies are defined in meters.

    uv run python src/Fuselage/tools/draw_oml_layout_creases.py [--out DIR]

Writes these figures into `doc/design/img/oml_layout/` by default.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402
from figures import bodies, data, figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.frame import Frame  # noqa: E402
from figures.svg import Svg  # noqa: E402
from oml import loft  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_layout"
DATA_DIR = _HERE.parents[2] / "doc" / "data"

#: Text sizes (page units) for these figures, shown about 900 units wide.
LABEL_PX, TITLE_PX = 11, 12


def _page(w: float, h: float, title: str) -> Svg:
    return Svg(w, h, title, label_px=LABEL_PX, title_px=TITLE_PX)


def smoothstep(x: float) -> float:
    """The loft's quintic spread, 10x^3 - 15x^4 + 6x^5, from its Bernstein coefficients."""
    return float(loft.bernstein_eval(loft.QUINTIC_SPREAD, min(max(x, 0.0), 1.0)))


def arc_parameter(phi: float, turn: float) -> float:
    """The parameter of a symmetric rational quadratic arc of `turn` at angle `phi` from its
    start: tan((phi - h)/2) = tan(h/2)(2 tau - 1), h half the turn."""
    h = turn / 2
    return 0.5 * (math.tan((phi - h) / 2) / math.tan(h / 2) + 1.0)


def arc_angle(t: float, turn: float) -> float:
    """The inverse of `arc_parameter`: the angle from the arc's start at its parameter `t`."""
    h = turn / 2
    return h + 2 * math.atan(math.tan(h / 2) * (2 * t - 1))


def h_weight(u: float) -> float:
    """The weight the quintic lengthwise curve gives a station's first derivative at the
    fraction `u` of the span from it: u (1 - u)^3 (1 + 3u)."""
    return u * (1 - u) ** 3 * (1 + 3 * u)


# ---------------------------------------------------------------- OML93
#: The worked example: 100 mm squares with 10 mm corners, 100 mm apart, a slew of 10° at the
#: first; the section is read a third of the way along, where h is largest.
SLEW_SQUARE_M, SLEW_CORNER_M, SLEW_SPAN_M, SLEW_DEG, SLEW_AT = 0.1, 0.01, 0.1, 10.0, 1 / 3
#: The share of the step moved to the side by alternative 4 drawn, and the share alternative 5
#: finds on this body (doc/data/oml93_slew_corrections.csv).
SLEW_SPLIT, SLEW_LEAST = 0.5, 0.257
#: The powers of alternatives 2 and 3.
SLEW_SPREAD_K, SLEW_CLOSE_K = 3, 8


def slew_body() -> loft.od.Segment:
    sq = bodies.rounded_rectangle(SLEW_SQUARE_M, SLEW_SQUARE_M, SLEW_CORNER_M)
    return bodies.body(sq, sq, spacing_m=SLEW_SPAN_M)


def slew_half_side() -> tuple[float, np.ndarray]:
    """The half side's length (mm) and the polynomial r(u) the loft traces it by, from its middle
    (u = 0) to the joint (u = 1), on the worked example. Its slope at the joint, r'(1), sets how
    large the side's correction must be there."""
    a = loft.layout(slew_body(), 0).a
    assert isinstance(a.pieces[0].segment, loft.sec.Line)
    assert isinstance(a.pieces[1].segment, loft.sec.Arc)
    slopes = a.end_slopes[0] if a.end_slopes else (1.0, 1.0)
    half_mm = (SLEW_SQUARE_M / 2 - SLEW_CORNER_M) * 1000
    return half_mm, loft.reparameterization(*slopes, a.side_degree)


def slide_mm() -> float:
    """h(1/3) times the slide's size l S cos(theta) sin(phi): how far the section has slid
    along the outline a third of the way along (mm)."""
    return h_weight(SLEW_AT) * SLEW_SPAN_M * 1000 * math.sin(math.radians(SLEW_DEG))


def _spread_weight(t: float) -> float:
    """Alternative 6's share of the next side's slide direction across the corner."""
    return smoothstep(t)


def slew_shape(alternative: str, sigma_mm: np.ndarray) -> np.ndarray:
    """The movement along the outline's normal per unit of slide, m(sigma), at each distance
    `sigma_mm` round the outline from the top side's middle (0) through the top half side, the
    corner and the right half side. Each correction makes the normal part's rate continuous at
    the joints; "as built" is zero. Alternative names: "1" corner, "2" side spread, "3" side
    close, "4" split by SLEW_SPLIT, "5" split by SLEW_LEAST, "6" slide blended."""
    half, r = slew_half_side()
    radius = SLEW_CORNER_M * 1000
    corner = math.pi / 2 * radius
    slope = float(loft.bernstein_eval((len(r) - 1) * np.diff(r), 1.0))
    share, k = {"1": (0.0, 0), "2": (1.0, SLEW_SPREAD_K), "3": (1.0, SLEW_CLOSE_K),
                "4": (SLEW_SPLIT, SLEW_SPREAD_K), "5": (SLEW_LEAST, SLEW_SPREAD_K)}.get(
                    alternative, (0.0, 0))  # fmt: skip
    grid = np.linspace(0.0, 1.0, 2001)
    r_grid = np.array([float(loft.bernstein_eval(r, g)) for g in grid])
    side_size = share * half * slope / radius
    # The corner's cubic in its own rational parameter t has slope 1/R per length at both joints:
    # its coefficient is the arc's speed at its ends, 2 R cos(45°) tan(45°), over R.
    corner_size = (1 - share) * 2 * math.cos(math.pi / 4)
    out = np.zeros_like(sigma_mm)
    for i, s in enumerate(sigma_mm):
        if alternative == "as built":
            continue
        if s <= half:  # the top half side, u from its middle
            u = float(np.interp(s / half, r_grid, grid))
            out[i] = side_size * u**k * (1 - u) if alternative != "6" else 0.0
        elif s <= half + corner:
            t = arc_parameter((s - half) / radius, math.pi / 2)
            if alternative == "6":
                psi = (s - half) / radius
                w = _spread_weight(t)
                out[i] = (1 - w) * math.sin(psi) - w * math.cos(psi)
            else:
                out[i] = corner_size * t * (1 - t) * (1 - 2 * t)
        else:  # the right half side, u from its middle
            u = float(np.interp((2 * half + corner - s) / half, r_grid, grid))
            out[i] = -side_size * u**k * (1 - u) if alternative != "6" else 0.0
    return out


def slew_section_mm(alternative: str, n: int = 240) -> np.ndarray:
    """The section a third of the way along, around the top-right corner, from 25 mm before the
    first joint to 25 mm past the second: P + h c (t + m n), with the station's corner centered at
    (40, 40) mm and the top side at y = 50 mm."""
    half = (SLEW_SQUARE_M / 2 - SLEW_CORNER_M) * 1000
    radius = SLEW_CORNER_M * 1000
    corner = math.pi / 2 * radius
    sigma = np.linspace(half - 25, half + corner + 25, n)
    m = slew_shape(alternative, sigma)
    c = slide_mm()
    out = []
    for s, mm in zip(sigma, m, strict=True):
        if s <= half:
            p, t, nn = np.array([s, 50.0]), np.array([1.0, 0.0]), np.array([0.0, 1.0])
        elif s <= half + corner:
            psi = (s - half) / radius
            nn = np.array([math.sin(psi), math.cos(psi)])
            t = np.array([math.cos(psi), -math.sin(psi)])
            p = np.array([40.0, 40.0]) + radius * nn
        else:
            p = np.array([50.0, 40.0 - (s - half - corner)])
            t, nn = np.array([0.0, -1.0]), np.array([1.0, 0.0])
        if alternative == "6" and half < s <= half + corner:
            w = _spread_weight(arc_parameter((s - half) / radius, math.pi / 2))
            t = (1 - w) * np.array([1.0, 0.0]) + w * np.array([0.0, -1.0])
            mm = 0.0
        out.append(p + c * (t + mm * nn))
    return np.array(out)


def slew_crease_deg() -> float:
    """The crease the loft as built leaves a third of the way along: arctan(h c / R)."""
    return math.degrees(math.atan(slide_mm() / (SLEW_CORNER_M * 1000)))


def peak_mm(alternative: str) -> float:
    """The largest movement along the normal a third of the way along, around the quarter."""
    half = (SLEW_SQUARE_M / 2 - SLEW_CORNER_M) * 1000
    total = 2 * half + math.pi / 2 * SLEW_CORNER_M * 1000
    sigma = np.linspace(0.0, total, 3001)
    return float(np.max(np.abs(slew_shape(alternative, sigma)))) * slide_mm()


def fig_slew_crease(out: Path) -> Path:
    svg = _page(900, 1150, "The crease a slew leaves beside a corner, and each correction")
    half = (SLEW_SQUARE_M / 2 - SLEW_CORNER_M) * 1000
    radius = SLEW_CORNER_M * 1000
    corner = math.pi / 2 * radius
    svg.notes((20, 26), ("A. The top right of the slewed station, seen along",
                         "the body: the direction in which each point slides"), "klbl",
              step=16)  # fmt: skip
    f = Frame(-10, 420, 6.5)
    svg.path([f(10, 50), f(40, 50)], "ink thick")
    psis = np.linspace(0, math.pi / 2, 40)
    svg.path([f(40 + radius * math.sin(p), 40 + radius * math.cos(p)) for p in psis], "ink thick")
    svg.path([f(50, 40), f(50, 10)], "ink thick")
    for x in (16, 24, 32):
        svg.arrow(f(x, 50), f(x + 5, 50), "teal", 7)
    for y in (32, 24, 16):
        svg.arrow(f(50, y), f(50, y - 5), "teal", 7)
    for p in np.linspace(0.15, math.pi / 2 - 0.15, 4):
        a = np.array([40 + radius * math.sin(p), 40 + radius * math.cos(p)])
        svg.arrow(f(*a), f(*(a + 5 * np.array([math.cos(p), -math.sin(p)]))), "red", 7)
    for joint_mm in ((40, 50), (50, 40)):
        svg.dot(f(*joint_mm), "dotk", 4)
    svg.text((f(40, 50)[0] - 20, f(40, 50)[1] - 12), "joint", "klbl")
    svg.text((f(50, 40)[0] + 10, f(50, 40)[1] + 4), "joint", "klbl")
    svg.notes((f(10, 50)[0], f(10, 50)[1] - 34), ("side: one sliding direction,", "no turning"),
              "plbl", step=15)  # fmt: skip
    svg.notes((f(53, 30)[0], f(53, 30)[1]), ("corner: the direction",
                                            "turns, starting",
                                            "abruptly at each joint"), "gclbl",
              step=15)  # fmt: skip
    svg.notes((20, 450), (
        f"A {SLEW_SQUARE_M * 1000:g} mm square with {radius:g} mm corners, slewed {SLEW_DEG:g}° "
        "at the first station.",
        "Each point leaves the station sliding along the",
        "outline, by l S cos θ sin φ.",
    ), step=15)  # fmt: skip

    c = slide_mm()
    svg.notes((470, 26), ("B. The section a third of the way along, near",
                          "that corner, enlarged"), "klbl", step=16)  # fmt: skip
    g = Frame(60, 840, 14.0)
    builds = {
        "as built": "red thick",
        "1": "teal",
        "2": "purple dash",
    }
    sections = {k: slew_section_mm(k) for k in builds}
    # The station's own outline, unslid, for reference.
    own = slew_section_mm_station()
    with svg.clip((470, 60), 410, 370):
        svg.path([g(*p) for p in own], "ghost")
        for k, cls in builds.items():
            svg.path([g(*p) for p in sections[k]], cls)
    j = int(np.argmin([abs(s - half) for s in np.linspace(half - 25, half + corner + 25, 240)]))
    joint = sections["as built"][j]
    svg.dot(g(*joint), "dotk", 3.5)
    svg.callout(g(*joint), (480, 470),
                (f"as built: the section turns by {slew_crease_deg():.1f}°",
                 "here, at the joint (the crease)"), "gclbl", anchor="start")  # fmt: skip
    svg.legend(
        (480, 520),
        (
            ("fred", "red", "as built"),
            ("fteal", "teal", "1, the correction on the corner"),
            ("fpurple", "purple", "2, the correction on the side, spread (dashed)"),
        ),
    )
    svg.notes((480, 586), (
        "Gray dashes: the station's own outline. A third of",
        f"the way along, every point has slid {c:.2f} mm along it.",
    ), step=15)  # fmt: skip

    # C: the movement along the normal, around the quarter, by each alternative
    total = 2 * half + corner
    sigma = np.linspace(0.0, total, 1200)
    for title, series, top in (
        (
            "C. How far each one-sided correction moves the section along the normal, a third of "
            "the way along",
            (
                ("1", "teal", "1, corner"),
                ("2", "purple", "2, side, spread (k = 3)"),
                ("3", "green", f"3, side, close (k = {SLEW_CLOSE_K})"),
            ),
            640,
        ),
        (
            "D. The same for the shares and the blend",
            (
                ("4", "purple", f"4, side share {SLEW_SPLIT:g}"),
                ("5", "teal", f"5, share {SLEW_LEAST:g}, least"),
                ("6", "red", "6, slide blended"),
            ),
            885,
        ),
    ):
        svg.text((20, top), title, "klbl")
        ax = Axes(svg, (90, top + 26, 560, 150), (0.0, total), (-1.6, 1.6))
        ax.y_ticks((-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5), "{:g}".format, grid=True)
        ax.frame()
        for edge in (half, half + corner):
            ax.line((edge, -1.6), (edge, 1.6), "red dash thin")
        ax.x_ticks((0.0, half, half + corner, total), lambda x: f"{x:.1f}")
        svg.text((ax.x(half / 2), ax.y(1.6) - 6), "top half side", "lbl", "middle")
        svg.text((ax.x(half + corner / 2), ax.y(1.6) - 6), "corner", "lbl", "middle")
        svg.text((ax.x(half + corner + half / 2), ax.y(1.6) - 6), "right half side", "lbl",
                 "middle")  # fmt: skip
        svg.text((20, top + 20), "mm", "lbl")
        for i, (alt, cls, name) in enumerate(series):
            ys = slew_shape(alt, sigma) * c
            ax.series(sigma, ys, cls)
            css = {"teal": "plbl", "purple": "nclbl", "green": "xlbl", "red": "gclbl"}[cls]
            svg.text((670, top + 50 + 22 * i), f"{name}: {np.max(np.abs(ys)):.2f} mm", css)
        svg.text((670, top + 50 + 22 * len(series)), "largest movement", "lbl")
        ax.x_title("distance around the outline from the top side's middle, mm")
    svg.notes((20, 1120), (
        "Positive is outward. Every correction leaves both stations as set; these are a third of "
        "the way along, where the crease",
        "is largest. A refusal (alternative 7) builds no such body.",
    ), step=15)  # fmt: skip
    return svg.save(out, "slew_crease.svg")


def slew_section_mm_station(n: int = 240) -> np.ndarray:
    """The station's own outline over the same stretch as `slew_section_mm`."""
    half = (SLEW_SQUARE_M / 2 - SLEW_CORNER_M) * 1000
    radius = SLEW_CORNER_M * 1000
    corner = math.pi / 2 * radius
    out: list[tuple[float, float]] = []
    for s in np.linspace(half - 25, half + corner + 25, n):
        if s <= half:
            out.append((float(s), 50.0))
        elif s <= half + corner:
            psi = (s - half) / radius
            out.append((40 + radius * math.sin(psi), 40 + radius * math.cos(psi)))
        else:
            out.append((50.0, float(40.0 - (s - half - corner))))
    return np.array(out)


# ---------------------------------------------------------------- OML94
#: The worked example: a 100 mm x 80 mm rectangle with square corners, 60 mm from a 110 mm x
#: 88 mm one with 15 mm corners and a keystone of 0.4.
SQ_A_M, SQ_B_M, SQ_SPAN_M, SQ_CORNER_M, SQ_KEYSTONE = (0.1, 0.08), (0.11, 0.088), 0.06, 0.015, 0.4
#: The bodies of the evidence drawn in panels C and D, in order of how far the sides lean, and the
#: label each is drawn with.
LEAN_BODIES = (
    ("to parallel sides", "parallel"),
    ("to keystone 0.499 (sides lean 0.06 deg)", "0.06°"),
    ("to keystone 0.4", "14.0°"),
    ("to skew 0.3 (100 x 80 mm, 10 mm corners)", "20.6°"),
    ("to keystone 0.3", "26.6°"),
)
#: The alternatives drawn there, with their classes.
LEAN_SERIES = (
    ("1, polynomial ratio", "red", "1, polynomial", "square"),
    ("2, exact ratio", "teal", "2, exact", "dot"),
    (
        "3, polynomial ratio, only where the sides lean",
        "purple",
        "3, polynomial where leaning",
        "triangle",
    ),
    ("4, exact ratio, close to the joint (k = 8)", "green", "4, exact, k = 8", "diamond"),
)


def square_corner_body(keystone: float = SQ_KEYSTONE, skew: float = 0.0) -> loft.od.Segment:
    a = bodies.rounded_rectangle(*SQ_A_M, 0.0)
    b = bodies.rounded_rectangle(*SQ_B_M, SQ_CORNER_M) + f"keystone = {keystone!r}\n"
    if skew:
        b += f"skew = {skew!r}\n"
    return bodies.body(a, b, spacing_m=SQ_SPAN_M)


def lean_deg(keystone: float = SQ_KEYSTONE, skew: float = 0.0) -> float:
    """How far the round-cornered station's sides lean: arctan((1 - 2k) w / h), or arctan(k_s w/h)."""
    w, h = SQ_B_M
    return math.degrees(math.atan(((1 - 2 * keystone) + skew) * w / h))


def _crease(patches: list[loft.Patch], q: int, s: float) -> float:
    a = loft.patch_normal(patches[q], s, 1.0)
    b = loft.patch_normal(patches[(q + 1) % len(patches)], s, 0.0)
    return math.degrees(math.acos(min(1.0, abs(float(a @ b)))))


def square_crease_along(
    keystone: float = SQ_KEYSTONE, skew: float = 0.0, n: int = 41
) -> list[tuple[float, float]]:
    """The largest crease at any joint along the span as built: (mm from the square station, deg).
    At the square station itself the corner is a point and its normal is not defined, so the first
    reading is a fiftieth of the way along."""
    patches = loft.span_patches(square_corner_body(keystone, skew), 0)
    out = []
    for s in np.linspace(0.02, 1.0, n):
        out.append((float(s) * SQ_SPAN_M * 1000,
                    max(_crease(patches, q, float(s)) for q in range(len(patches)))))  # fmt: skip
    return out


def outline_mm(st: loft.SpanStation, n: int = 30) -> np.ndarray:
    pts = []
    for p in st.pieces:
        for t in np.linspace(p.t0, p.t1, n):
            pts.append(np.asarray(p.segment.point(float(t)))[:2] * 1000)
    return np.array(pts + pts[:1])


def lean_table() -> dict[str, dict[str, dict[str, str]]]:
    """The evidence's rows by body, then alternative."""
    out: dict[str, dict[str, dict[str, str]]] = {}
    for rec in data.rows(DATA_DIR / "oml94_square_corner_corrections.csv"):
        out.setdefault(rec["body"], {})[rec["alternative"]] = rec
    return out


def fig_square_corner_crease(out: Path) -> Path:
    svg = _page(900, 1000, "The crease beside a square corner, and each correction")
    span = loft.layout(square_corner_body(), 0)
    svg.text((20, 26), "A. The two stations, seen along the body", "klbl")
    f = Frame(210, 210, 2.6)
    svg.path([f(*p) for p in outline_mm(span.a)], "ink thick")
    svg.path([f(*p) for p in outline_mm(span.b)], "purple thick")
    corner = (SQ_A_M[0] * 500, SQ_A_M[1] * 500)
    svg.dot(f(*corner), "dotk", 4)
    svg.callout(f(*corner), (f(*corner)[0] - 30, 56), ("a square corner, which",
                                                         "opens into the round one"), "klbl",
                anchor="end")  # fmt: skip
    svg.notes((20, 380), (
        f"black: {SQ_A_M[0] * 1000:g} mm × {SQ_A_M[1] * 1000:g} mm, square corners",
    ), "klbl")  # fmt: skip
    svg.notes((20, 396), (
        f"purple, {SQ_SPAN_M * 1000:g} mm on: {SQ_B_M[0] * 1000:g} mm × {SQ_B_M[1] * 1000:g} mm, "
        f"{SQ_CORNER_M * 1000:g} mm corners,",
        f"keystone {SQ_KEYSTONE:g}: its sides lean by {lean_deg():.1f}°",
    ), "nclbl", step=15)  # fmt: skip

    svg.text((470, 26), "B. The largest crease along the body, as built", "klbl")
    ax = Axes(svg, (520, 60, 340, 240), (0.0, SQ_SPAN_M * 1000), (0.0, 30.0))
    ax.y_ticks((0, 10, 20, 30), lambda y: f"{y:g}°", grid=True)
    ax.x_ticks((0, 20, 40, 60), "{:g}".format)
    ax.frame()
    ax.x_title("mm from the square-cornered station")
    for (k, sk), cls, name in (((0.3, 0.0), "red", "keystone 0.3"),
                               ((0.4, 0.0), "purple", "keystone 0.4"),
                               ((0.5, 0.0), "teal", "parallel sides")):  # fmt: skip
        pts = square_crease_along(k, sk)
        ax.series([p[0] for p in pts], [p[1] for p in pts], cls)
        css = {"red": "gclbl", "purple": "nclbl", "teal": "plbl"}[cls]
        y = pts[0][1]
        svg.text((ax.x(pts[0][0]) + 6, ax.y(y) - 6 if y > 1 else ax.y(y) - 6),
                 f"{name}: {lean_deg(k, sk):.1f}°" if y > 1 else name, css)  # fmt: skip
    svg.notes((470, 360), (
        "The crease equals the lean beside the square corner and fades",
        "to nothing at the round one. Every correction leaves 0.0000°.",
    ), step=15)  # fmt: skip

    table = lean_table()
    xs = list(range(len(LEAN_BODIES)))
    for top, title, col, yr, ticks, unit in (
        (
            440,
            "C. How far each correction moves the surface, by how far the round station's "
            "sides lean",
            "distance moved, mm",
            (0.0, 1.0),
            (0, 0.25, 0.5, 0.75, 1.0),
            "mm",
        ),
        (
            720,
            "D. The tightest curve of a cut across the body a quarter of the way along",
            "tightest curvature of a cut a quarter along, 1/mm",
            (0.0, 7.0),
            (0, 1, 2, 3, 4, 5, 6, 7),
            "mm⁻¹",
        ),
    ):
        svg.text((20, top), title, "klbl")
        ax = Axes(svg, (90, top + 30, 520, 190), (-0.3, len(xs) - 0.7), yr)
        ax.y_ticks(ticks, "{:g}".format, grid=True)
        ax.frame()
        ax.x_ticks(xs, lambda x: LEAN_BODIES[int(round(x))][1])
        svg.text((20, top + 24), unit, "lbl")
        built = [float(table[b]["as built"][col]) for b, _ in LEAN_BODIES]
        if top == 720:
            ax.series(xs, built, "ink dash")
            svg.text((ax.x(xs[-1]) + 8, ax.y(built[-1]) + 4), "as built", "klbl")
        for i, (alt, cls, name, shape) in enumerate(LEAN_SERIES):
            ys = [float(table[b][alt][col]) for b, _ in LEAN_BODIES]
            ax.series(xs, ys, cls)
            ax.markers(xs, ys, shape, "h" + cls, 3.5)
            css = {"teal": "plbl", "purple": "nclbl", "green": "xlbl", "red": "gclbl"}[cls]
            svg.marker((646, top + 56 + 22 * i), shape, "h" + cls, 3.5)
            svg.text((658, top + 60 + 22 * i), name, css)
        ax.x_title("how far the round-cornered station's sides lean")
    svg.notes((640, 600), ("At 0.06°, alternative 3 moves", "the surface by "
                           f"{float(table[LEAN_BODIES[1][0]][LEAN_SERIES[2][0]]['distance moved, mm']):.3f} mm, "
                           "and", "at 0° by 0."), step=15)  # fmt: skip
    svg.notes((640, 880), ("The 20.6° body's round station", "is 100 mm × 80 mm with 10 mm",
                           "corners, skewed 0.3."), step=15)  # fmt: skip
    return svg.save(out, "square_corner_crease.svg")


# ---------------------------------------------------------------- OML98
#: The pointed tip of the evidence: angles on the right and left, top and bottom (deg), strength
#: 1, and its length scale (mm) ahead of the 80 mm rounded square 60 mm on.
TIP_SIDE_DEG, TIP_TOP_DEG, TIP_BOTTOM_DEG, TIP_SCALE_MM = 20.0, 30.0, 10.0, 72.111
#: The neighbor whose layout the tip's circle follows: an 80 mm square with 10 mm corners.
TIP_NEIGHBOR_M, TIP_NEIGHBOR_CORNER_M, TIP_SPAN_M = 0.08, 0.01, 0.06


def tip_pieces() -> tuple[float, float]:
    """The turns (rad) of the tip circle's pieces in its first quarter, beside the square: the one
    matched to the square's half side, and the one matched to its corner."""
    sq = bodies.rounded_rectangle(TIP_NEIGHBOR_M, TIP_NEIGHBOR_M, TIP_NEIGHBOR_CORNER_M)
    d = bodies.body(sq, bodies.circle(TIP_NEIGHBOR_M), spacing_m=TIP_SPAN_M)
    pieces = loft.layout(d, 0).b.pieces
    return abs(_arc(pieces[0]).turn_rad), abs(_arc(pieces[1]).turn_rad)


def _arc(piece: loft.Piece) -> loft.sec.Arc:
    """The arc a piece of a circle lies on; any other kind is a mistake in the caller."""
    if not isinstance(piece.segment, loft.sec.Arc):
        raise TypeError(f"expected an arc, got {type(piece.segment).__name__}")
    return piece.segment


def tip_weight(psi: float, close: bool) -> float:
    """The blend's weight at the angle `psi` from the side's middle, in each piece's own parameter:
    1 on the half side's piece and falling to 0 by the quintic smoothstep across the corner's piece
    (alternatives 1 to 3), or falling across the half side's piece by the quartic
    (1 - t)^3 (1 + 3t) (alternative 4). The quartic is enough there: at the middle the quarter's
    coordinate toward its other side is 0, so the weight's curvature there does not reach the
    surface, and a quintic would raise the patch's degree to 27, above FreeCAD's 25."""
    half, corner = tip_pieces()
    if close:
        if psi > half:
            return 0.0
        t = arc_parameter(psi, half)
        return (1 - t) ** 3 * (1 + 3 * t)
    if psi <= half:
        return 1.0
    if psi <= half + corner:
        return 1 - smoothstep(arc_parameter(psi - half, corner))
    return 0.0


def tip_up_mm(psi: float, share: float, close: bool = False) -> float:
    """The part of the tip's derivative toward the top, at the angle `psi` around the tip from the
    right side's middle, positive above it: sin(psi) times the quarter's vertical rate, changed at
    the middle by the share of the difference its quarter takes. `share` is the steeper (top)
    quarter's; the bottom quarter takes the rest."""
    top = TIP_SCALE_MM * math.sin(math.radians(TIP_TOP_DEG))
    bottom = TIP_SCALE_MM * math.sin(math.radians(TIP_BOTTOM_DEG))
    if psi >= 0:
        return math.sin(psi) * (top + share * (bottom - top) * tip_weight(psi, close))
    return math.sin(psi) * (bottom + (1 - share) * (top - bottom) * tip_weight(-psi, close))


def tip_rate(share: float | None, close: bool = False, n: int = 721) -> tuple[np.ndarray, ...]:
    """The rate (mm per radian) at which the upward part rises around the tip, from the bottom
    side's middle to the top's, as built when `share` is None."""
    psis = np.linspace(-math.pi / 2, math.pi / 2, n)
    if share is None:
        top = TIP_SCALE_MM * math.sin(math.radians(TIP_TOP_DEG))
        bottom = TIP_SCALE_MM * math.sin(math.radians(TIP_BOTTOM_DEG))
        rates = np.where(psis >= 0, top, bottom) * np.cos(psis)
        return psis, rates
    e = 1e-6
    rates = np.array([(tip_up_mm(p + e, share, close) - tip_up_mm(p - e, share, close)) / (2 * e)
                      if abs(p) > 2 * e else
                      (tip_up_mm(e, share, close) - tip_up_mm(0.0, share, close)) / e
                      for p in psis])  # fmt: skip
    return psis, rates


def tip_table() -> dict[str, dict[str, dict[str, str]]]:
    out: dict[str, dict[str, dict[str, str]]] = {}
    for rec in data.rows(DATA_DIR / "oml98_tip_blends.csv"):
        out.setdefault(rec["body"], {})[rec["alternative"]] = rec
    return out


#: The pointed tip's bodies drawn in panel B, and their labels.
TIP_BODIES = tuple(
    (f"pointed tip, {n}, rolled {r} deg", f"{label} {r}°")
    for n, label in (
        ("80 mm rounded square", "square"),
        ("80 mm circle", "circle"),
        ("skewed 0.3", "skew"),
        ("keystone 0.4", "keystone"),
    )  # fmt: skip
    for r in (0, 15, 45)
)
#: The alternatives drawn in panels B and C: data label, color, legend name, marker shape, and the
#: offset of its markers across each body, so that equal values stay visible.
TIP_SERIES = (
    ("as built", "ink", "as built", "dot", -0.3),
    ("1, mean, falling across the corner's piece", "teal", "1, mean", "dot", -0.18),
    (
        "2, in the quarter beside the steeper side",
        "purple",
        "2, steeper quarter only",
        "triangle",
        -0.06,
    ),
    (
        "2, in the quarter beside the shallower side",
        "purple",
        "2, shallower quarter only",
        "square",
        0.06,
    ),
    ("3, split by the share that moves least", "green", "3, least-moving share", "diamond", 0.18),
    ("4, mean, close to the middle", "red", "4, close to the middle", "dot", 0.3),
)
_TIP_LABEL = {"ink": "klbl", "teal": "plbl", "purple": "nclbl", "green": "xlbl", "red": "gclbl"}


def _tip_panel(
    svg: Svg,
    top: float,
    title: str,
    unit: str,
    column: str,
    y_max: float,
    ticks: tuple[float, ...],
    names: tuple[str, ...],
) -> Axes:
    """One panel of the pointed tip's bodies: a value per alternative, ahead of each neighbor at
    each roll, with a cross over each body the loft refuses as folding."""
    table = tip_table()
    xs = list(range(len(TIP_BODIES)))
    svg.text((20, top), title, "klbl")
    bx = Axes(svg, (90, top + 52, 560, 200), (-0.5, len(xs) - 0.5), (-y_max / 18, y_max))
    bx.y_ticks(ticks, "{:g}".format, grid=True)
    bx.frame()
    bx.x_ticks(xs, lambda x: TIP_BODIES[int(round(x))][1].split()[1], gap=1.2)
    for g, name in enumerate(("square", "circle", "skew", "keystone")):
        svg.text((bx.x(3 * g + 1), bx.bottom + 38), name, "lbl", "middle")
    svg.text((20, top + 34), unit, "lbl")
    row = 0
    for alt, cls, name, shape, dx in TIP_SERIES:
        if alt not in names:
            continue
        for x, (body, _) in zip(xs, TIP_BODIES, strict=True):
            rec = table[body][alt]
            if not rec[column]:
                continue
            at = (x + dx, min(float(rec[column]), y_max))
            bx.markers([at[0]], [at[1]], shape, "h" + cls, 3.2)
            if rec["the loft"] == "refused: folds":
                svg.marker(bx.at(*at), "cross", "ink", 5.5)
        svg.marker((676, top + 78 + 20 * row), shape, "h" + cls, 3.2)
        svg.text((688, top + 82 + 20 * row), name, _TIP_LABEL[cls])
        row += 1
    svg.marker((676, top + 78 + 20 * row), "cross", "ink", 5.5)
    svg.text((688, top + 82 + 20 * row), "the loft refuses it: folds", "klbl")
    return bx


def fig_tip_blend(out: Path) -> Path:
    svg = _page(900, 1200, "The rate a tip leaves at, across a side's middle, by each alternative")
    svg.text((20, 26), "A. How fast the tip's derivative rises toward the top, going around the "
             "tip, from the bottom side's middle to the top's", "klbl")  # fmt: skip
    ax = Axes(svg, (90, 70, 560, 320), (-90.0, 90.0), (-90.0, 120.0))
    ax.y_ticks((-90, -60, -30, 0, 30, 60, 90, 120), "{:g}".format, grid=True)
    ax.x_ticks((-90, -45, 0, 45, 90), lambda x: f"{x:g}°")
    ax.frame()
    ax.x_title("angle around the tip from the right side's middle (bottom below 0, top above)")
    svg.text((20, 62), "mm per radian", "lbl")
    half, corner = tip_pieces()
    for edge in (half, half + corner):
        for sgn in (1, -1):
            ax.line((sgn * math.degrees(edge), -90), (sgn * math.degrees(edge), 120), "rule")
    ax.level(0.0, "axis")
    svg.text((ax.x(math.degrees(half + corner / 2)), ax.y(120) - 6), "corner's piece", "lbl",
             "middle")  # fmt: skip
    series = (
        (None, False, "ink thick", "as built: jumps at the middle", "klbl"),
        (0.5, False, "teal", "1, mean, across the corner", "plbl"),
        (1.0, False, "purple", "2, steeper quarter only", "nclbl"),
        (0.0, False, "purple dash", "2, shallower quarter (dashed)", "nclbl"),
        (0.5, True, "red", "4, mean, close to the middle", "gclbl"),
    )
    for i, (share, close, cls, name, css) in enumerate(series):
        psis, rates = tip_rate(share, close)
        ax.series(np.degrees(psis), rates, cls)
        svg.text((670, 96 + 22 * i), name, css)
    top = TIP_SCALE_MM * math.sin(math.radians(TIP_TOP_DEG))
    bottom = TIP_SCALE_MM * math.sin(math.radians(TIP_BOTTOM_DEG))
    svg.notes((670, 230), (
        f"As built the rate is {bottom:.1f}",
        f"below the middle and {top:.1f}",
        "above it. Each alternative makes",
        "it one value at the middle and",
        "keeps each side's own value at",
        "that side's middle. Across the",
        "short corner piece the rate",
        "swings; below 0 the section runs",
        "backward.",
        "Alternative 3 is 2's share moved",
        "toward the mean.",
    ), step=15)  # fmt: skip

    everything = tuple(alt for alt, *_ in TIP_SERIES)
    _tip_panel(
        svg, 470,
        "B. How far a cross-section near the tip turns back against the way it goes around "
        "(pointed tip)",
        "degrees", "largest turn back of a section near the tip, deg", 180.0,
        (0, 45, 90, 135, 180), everything,
    )  # fmt: skip
    _tip_panel(
        svg, 800,
        "C. How far each alternative moves the surface, ahead of each neighbor at each roll "
        "(pointed tip)",
        "mm", "distance moved, mm", 2.0, (0, 0.5, 1.0, 1.5, 2.0), everything[1:],
    )  # fmt: skip
    svg.notes((20, 1110), (
        "Rolls of 0°, 15° and 45° beside each neighbor. A section's turn back is 0 where it is "
        "convex; none crosses itself. The loft",
        "refuses a body whose sections it finds running backward; FreeCAD built every body here, "
        "refused or not, as one valid closed solid.",
        "Beside a station with square corners alternatives 1 to 3 open the surface at the corner, "
        "and alternative 4 does not (data file).",
    ), step=15)  # fmt: skip
    return svg.save(out, "tip_blend.svg")


FIGURES: tuple[Callable[[Path], Path], ...] = (
    fig_slew_crease,
    fig_square_corner_crease,
    fig_tip_blend,
)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
