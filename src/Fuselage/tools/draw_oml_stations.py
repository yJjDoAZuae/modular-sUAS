"""The figures of OQ-DES-OML2's station studies in `doc/design/oml.md`, drawn from the bodies the
tests measure.

The studies `oml_station_study.two_spans` and `oml_station_study.circle_stations` measure three
constructions under alternative 5. Their results are numbers; these figures show what was built:

  * `layouts.svg` -- how a circle is divided into a neighbor's pieces: the 100 mm square and the
    100 x 80 mm trapezoid (keystone 0.3), each with the 85 mm circle divided in its proportions,
    corresponding joints joined, and each arc's turn labeled.
  * `circle_two_sides.svg` -- the 85 mm circle between the square and the trapezoid, with the
    joints it has on each side: four in common, eight on each side the other lacks.
  * `circle_span_departure.svg` -- how far the section halfway along a span between two circles
    departs from the true circle there, round the circle, for circles divided alike and unlike.
  * `<body>_ortho.png` -- orthographic line views of each body with hidden lines removed, drawn
    by TechDraw from the sewn FreeCAD shell, with every face edge (the piece seams) shown.
  * `<body>_render.png` -- the same shell rendered shaded by VTK, pieces in alternating tones and
    the two spans in different colors.

The bodies are `two_spans` (85 mm circle -> 100 mm square -> trapezoid), `circle_between`
(square -> 85 mm circle -> trapezoid), both with the middle station's controls at a 10 degree
angle and 0.5 curvature as the tests build them, and `circle_spans` (60 -> 85 mm circles three
times: divided alike, divided as the square and the trapezoid, and as the two extreme layouts).

Geometry is in meters until it leaves this module: the SVG page is in page units with labels in
millimeters, and the FreeCAD scene is in millimeters, FreeCAD's model unit.

    uv run python src/Fuselage/tools/draw_oml_stations.py [--out DIR] [--no-freecad]

Writes `doc/design/img/oml_stations/` by default. `--no-freecad` draws only the SVGs.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import draw_oml_loft as dl  # noqa: E402
import freecad_render  # noqa: E402
import render_sheets  # noqa: E402
import vsp_loft_replica as rp  # noqa: E402
from oml import sections as sec  # noqa: E402
from oml_station_study import circle_joints as cj  # noqa: E402
from oml_station_study import circle_stations as cs  # noqa: E402
from oml_station_study import measure_joining as mj  # noqa: E402
from oml_station_study import two_spans as ts  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_stations"
WORK_DIR = _HERE.parent / "freecad" / "out" / "oml_station_figures"
FIGURE_SCRIPT = _HERE.parent / "freecad" / "oml_station_figures.py"

#: The middle station's controls in the drawn bodies: the tests' fixture.
MIDDLE_CONTROLS = (math.radians(10.0), 0.5)
#: The circle-to-circle pairs drawn: (label, small circle's layout, large circle's layout).
CIRCLE_SPAN_PAIRS = (
    ("divided alike (both as the square)", "square", "square"),
    ("square / trapezoid", "square", "keystone 0.3"),
    ("r40 square / 100 x 40", "square r40", "100 x 40"),
)
#: Spacing of the circle-to-circle bodies side by side, m.
CIRCLE_SPAN_PITCH_M = 0.11
#: The span fraction whose section the departure figure draws: halfway, one of the study's own
#: fractions (`circle_joints.SPAN_FRACTIONS`), so the figure and the study's table agree. The
#: largest departure over a finer search is near s = 0.45 and about 1 % more.
DEPARTURE_S = 0.5
#: Seconds to allow `freecadcmd` to build, draw and render every body.
FREECAD_TIMEOUT_S = 600.0
M_TO_MM = 1000.0
#: Points drawn along each departure curve.
PLOT_POINTS = 1500
#: Polls of 0.05 s with an unchanged page scene before `render_pages` takes it as finished.
SETTLE_POLLS = 160


# ---------------------------------------------------------------- geometry
def trapezoid() -> sec.Section:
    return ts.stations(0.0, 0.0)[2].section


def square() -> sec.Section:
    return sec.rounded_rectangle(mj._rr(*cs.LAYOUT_SOURCES_M["square"]), "square")


def layout_section(name: str) -> sec.Section:
    return sec.rounded_rectangle(mj._rr(*cs.LAYOUT_SOURCES_M[name]), name)


def divided_circle(diameter_m: float, neighbor: sec.Section) -> sec.Section:
    return cj.circle_with_arc_sides(diameter_m, cj.proportional_side_turns(neighbor))


def circle_span_stations(small: str, large: str) -> tuple[mj.Station, mj.Station, tuple]:
    """A 60 -> 85 mm span as `circle_stations.circle_span` builds it, matched, with its scales."""
    a = cj._station(cj.circle_with_arc_sides(cs.SMALL_CIRCLE_DIAMETER_M, cs._layout(small)), 0.0)
    b = cj._station(
        cj.circle_with_arc_sides(cs.LARGE_CIRCLE_DIAMETER_M, cs._layout(large)), cs.CIRCLE_X_M
    )
    am, bm = mj.matched(a, b)
    ext = [
        rp.StationExtent(np.array([st.x_m, 0.0, 0.0]), st.half_width_m, st.half_height_m)
        for st in (a, b)
    ]
    scales = (rp.loft_scale_m(ext[0], [ext[1]]), rp.loft_scale_m(ext[1], [ext[0]]))
    return am, bm, scales


def departure(small: str, large: str) -> tuple[float, np.ndarray, np.ndarray]:
    """The section at `DEPARTURE_S` of the span: that fraction, and the section's departure from
    the circle there (m) against angle (rad, 0 to 2 pi from +y toward +z), sorted by angle."""
    am, bm, _ = circle_span_stations(small, large)
    fs = cj._fractions()
    s = DEPARTURE_S
    r_s = ((1 - s) * cs.SMALL_CIRCLE_DIAMETER_M + s * cs.LARGE_CIRCLE_DIAMETER_M) / 2
    pts = []
    for k in range(len(am.section.segments)):
        pa, _, _ = cj.piece_derivatives(am, k, fs)
        pb, _, _ = cj.piece_derivatives(bm, k, fs)
        pts.append((1 - s) * pa + s * pb)
    p = np.vstack(pts)
    ang = np.arctan2(p[:, 1], p[:, 0]) % math.tau
    order = np.argsort(ang)
    return s, ang[order], (np.linalg.norm(p, axis=1) - r_s)[order]


def _faces(spans, group_of_span=(0, 1)) -> list[dict]:  # noqa: ANN001
    out = []
    for span, patches in zip(group_of_span, spans, strict=False):
        for k, (poles, weights) in enumerate(patches):
            out.append(
                {
                    "poles": (poles * M_TO_MM).tolist(),
                    "weights": weights.tolist(),
                    "group": f"{span}/{k % 2}",
                }
            )
    return out


def scene() -> list[dict]:
    """Every FreeCAD figure: its bodies as faces, its TechDraw views and its render camera."""
    two = ts.body(*MIDDLE_CONTROLS)
    between = cs.circle_body(*MIDDLE_CONTROLS).body
    long_views = _long_body_views()
    figures = [
        {
            "name": "two_spans",
            "bodies": [{"name": "circle-square-trapezoid", "faces": _faces(two.spans)}],
            **long_views,
            "render_eye": (-0.55, -1.5, 0.75),
            "render_zoom": 1.25,
        },
        {
            "name": "circle_between",
            "bodies": [{"name": "square-circle-trapezoid", "faces": _faces(between.spans)}],
            **long_views,
            "render_eye": (-0.55, -1.5, 0.75),
            "render_zoom": 1.25,
        },
    ]
    bodies, labels = [], []
    pitch_mm = CIRCLE_SPAN_PITCH_M * M_TO_MM
    end_at, top_at = (190.0, 250.0), (190.0, 95.0)
    for i, (label, small, large) in enumerate(CIRCLE_SPAN_PAIRS):
        am, bm, scales = circle_span_stations(small, large)
        patches = [ts.span_patch(am, bm, k, *scales) for k in range(len(am.section.segments))]
        # Looking along +x with z up, screen right is -y: placed at -y so they read left to right.
        y_mm = -(i - 1) * pitch_mm
        bodies.append({"name": label, "faces": _faces([patches]), "offset_mm": (0.0, y_mm, 0.0)})
        labels.append({"text": label, "at_mm": (end_at[0] - y_mm, end_at[1] - 56.0)})
    labels += [
        {"text": "end, from the 60 mm circle (z up)", "at_mm": (end_at[0], 305.0)},
        {"text": "top, the 60 mm circle at the bottom (x up)", "at_mm": (top_at[0], 45.0)},
    ]
    figures.append(
        {
            "name": "circle_spans",
            "bodies": bodies,
            "sheet_mm": (380, 320),
            "scale": 1.0,
            "views": [
                {"direction": (0.0, 0.0, 1.0), "x_direction": (0.0, -1.0, 0.0), "at_mm": top_at},
                {"direction": (-1.0, 0.0, 0.0), "x_direction": (0.0, -1.0, 0.0), "at_mm": end_at},
            ],
            "labels": labels,
            "render_eye": (-1.3, -0.15, 0.9),
            "render_zoom": 1.15,
        }
    )
    for f in figures:
        f["stem"] = str(WORK_DIR / f["name"])
    return figures


def _long_body_views() -> dict:
    """Four views of a body 100 mm long along x, up to 140 mm wide and 100 mm tall."""
    return {
        "sheet_mm": (440, 310),
        "scale": 1.0,
        "views": [
            {"direction": (0.0, -1.0, 0.0), "x_direction": (1.0, 0.0, 0.0), "at_mm": (80, 225)},
            {"direction": (0.0, 0.0, 1.0), "x_direction": (1.0, 0.0, 0.0), "at_mm": (80, 85)},
            {"direction": (-1.0, 0.0, 0.0), "x_direction": (0.0, -1.0, 0.0), "at_mm": (230, 225)},
            {
                "direction": (-1.0, -1.0, 1.0),
                "x_direction": (1.0, -1.0, 0.0),
                "at_mm": (355, 110),
            },
        ],
        "labels": [
            {"text": "side (x right, z up)", "at_mm": (80, 290)},
            {"text": "top (x right, y up)", "at_mm": (80, 165)},
            {"text": "end, from the nose (y left, z up)", "at_mm": (230, 290)},
            {"text": "isometric", "at_mm": (355, 210)},
        ],
    }


# ---------------------------------------------------------------- SVG figures
def _section_path(section: sec.Section, to) -> list[tuple[float, float]]:  # noqa: ANN001
    pts = []
    for seg in section.segments:
        for f in np.linspace(0.0, 1.0, 60):
            pts.append(to(seg.point(float(f))))
    return pts


def _joints(section: sec.Section) -> list[np.ndarray]:
    return [seg.point(0.0) for seg in section.segments]


def _arcs(section: sec.Section) -> list[sec.Arc]:
    """A divided circle's pieces, which are all arcs."""
    out = []
    for seg in section.segments:
        if not isinstance(seg, sec.Arc):
            raise TypeError("a divided circle's pieces are arcs")
        out.append(seg)
    return out


def fig_layouts(out: Path) -> Path:
    W, H = 820, 420
    svg = dl.Svg(W, H, "an 85 mm circle divided in the proportions of a square and of a trapezoid")
    sc = 2.3e3  # px per m
    for panel, (title, section) in enumerate(
        (
            ("100 mm square, 10 mm corners", square()),
            ("100 x 80 mm trapezoid (keystone 0.3), 10 mm corners", trapezoid()),
        )
    ):
        cx, cy = 205 + 410 * panel, 215

        def to(p, cx=cx, cy=cy):
            return (cx + p[0] * sc, cy - p[1] * sc)

        circle = divided_circle(cj.CIRCLE_DIAMETER_M, section)
        svg.path(_section_path(section, to), "secf", close=True)
        svg.path(_section_path(circle, to), "sec2", close=True)
        for q, (p, c) in enumerate(zip(_joints(section), _joints(circle), strict=True)):
            quarter = q % 3 == 0
            svg.line(to(p), to(c), "joinm" if quarter else "joinh")
            svg.dot(to(p), "dotk", 2.4)
            svg.dot(to(c), "dot", 2.4)
        r = cj.CIRCLE_DIAMETER_M / 2
        for k, seg in enumerate(_arcs(circle)):
            mid = seg.start_angle_rad + seg.turn_rad / 2
            # Both sections are mirror-symmetric left to right: label the right half only.
            if math.cos(mid) < 0.0:
                continue
            radius = r * (0.84 if k % 3 == 1 else 0.7)
            p = to(radius * np.array([math.cos(mid), math.sin(mid)]))
            svg.text(
                (p[0], p[1] + 3.5), f"{abs(math.degrees(seg.turn_rad)):.1f}°", "nclbl", "middle"
            )
        svg.text((cx, 26), title, "ttl", "middle")
    svg.text(
        (W / 2, H - 14),
        "black: the section's joints · purple: the circle's, each arc's turn on the right half "
        "(the left mirrors it) · teal: quarter points, fixed · red: joints that move",
        "lbl",
        "middle",
    )
    return svg.save(out, "layouts.svg")


def fig_circle_two_sides(out: Path) -> Path:
    W, H = 620, 440
    svg = dl.Svg(
        W, H, "the 85 mm circle between the square and the trapezoid: its joints on each side"
    )
    sc = 4.2e3
    cx, cy = 230, 225

    def to(p):
        return (cx + p[0] * sc, cy - p[1] * sc)

    r = cj.CIRCLE_DIAMETER_M / 2
    left = divided_circle(cj.CIRCLE_DIAMETER_M, square())
    right = divided_circle(cj.CIRCLE_DIAMETER_M, trapezoid())
    svg.path(_section_path(left, to), "sec", close=True)
    a_left = [seg.start_angle_rad % math.tau for seg in _arcs(left)]
    a_right = [seg.start_angle_rad % math.tau for seg in _arcs(right)]
    common = [a for a in a_left if any(abs(a - b) < 1e-9 for b in a_right)]
    for a in a_left:
        u = np.array([math.cos(a), math.sin(a)])
        svg.line(to(r * u), to((r + 0.009) * u), "joinm")
    for a in a_right:
        u = np.array([math.cos(a), math.sin(a)])
        svg.line(to(r * u), to((r - 0.009) * u), "purple")
    for a in common:
        svg.dot(to(r * np.array([math.cos(a), math.sin(a)])), "dotk", 4.0)
    tx = 455
    notes = [
        ("teal, outside:", "plbl"),
        ("joints facing the square", "lbl"),
        ("(span 1)", "lbl"),
        ("", "lbl"),
        ("purple, inside:", "nclbl"),
        ("joints facing the trapezoid", "lbl"),
        ("(span 2)", "lbl"),
        ("", "lbl"),
        ("black dots:", "klbl"),
        (f"the {len(common)} joints both have", "lbl"),
        ("", "lbl"),
        ("12 joints each side,", "lbl"),
        ("20 different points in all", "lbl"),
    ]
    for i, (line, cls) in enumerate(notes):
        svg.text((tx, 120 + 15 * i), line, cls)
    svg.text((cx, 26), "85 mm circle, seen along the body", "ttl", "middle")
    return svg.save(out, "circle_two_sides.svg")


def fig_circle_span_departure(out: Path) -> Path:
    W, H = 780, 470
    svg = dl.Svg(
        W, H, "how far the section halfway along a circle-to-circle span departs from a circle"
    )
    x0, x1 = 90, 600
    panels = [
        ("square / trapezoid", "square", "keystone 0.3", 60, 200, "red", "gclbl"),
        ("r40 square / 100 x 40", "square r40", "100 x 40", 260, 400, "purple", "nclbl"),
    ]

    def tx(a):
        return x0 + (x1 - x0) * a / math.tau

    alike = departure("square", "square")
    for title, small, large, top, bottom, cls, tcls in panels:
        s, ang, dev = departure(small, large)
        lim = float(np.max(np.abs(dev))) * M_TO_MM
        step = _nice_step(lim)
        span = step * math.ceil(lim / step)

        def vy(d_mm, top=top, bottom=bottom, span=span):
            return (top + bottom) / 2 - (bottom - top) / 2 * d_mm / span

        for t in np.arange(-span, span + step / 2, step):
            svg.line((x0, vy(t)), (x1, vy(t)), "rule")
            svg.text((x0 - 7, vy(t) + 3), f"{t:+.2f}" if abs(t) > 1e-12 else "0", "lbl", "end")
        for deg in range(0, 361, 45):
            a = math.radians(deg)
            svg.line((tx(a), bottom), (tx(a), bottom + 4), "axis")
        svg.line((x0, vy(0.0)), (x1, vy(0.0)), "axis")
        for a_s, d_s, line in ((alike[1], alike[2], "green"), (ang, dev, cls)):
            # Plotted thinned; the largest departure labeled is read from every sample.
            keep = np.unique(np.linspace(0, len(a_s) - 1, PLOT_POINTS).astype(int))
            svg.path([(tx(a_s[i]), vy(d_s[i] * M_TO_MM)) for i in keep], line)
        svg.text((x0, top - 10), f"{title}: section at s = {s:.3f}", "ttl")
        svg.text((x1 + 12, vy(lim) + 4), f"largest {lim:.3f} mm", tcls)
        svg.text((x1 + 12, vy(0.0) + 4), "divided alike: 0", "xlbl")
    for deg in range(0, 361, 45):
        svg.text((tx(math.radians(deg)), 420), f"{deg}°", "lbl", "middle")
    svg.text(
        ((x0 + x1) / 2, 440), "angle round the circle, from the right side (+y)", "lbl", "middle"
    )
    svg.text((x0 - 60, 30), "departure from the circle, mm (+ outside)", "lbl")
    return svg.save(out, "circle_span_departure.svg")


def _nice_step(limit: float) -> float:
    raw = limit / 2
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


SVG_FIGURES = (fig_layouts, fig_circle_two_sides, fig_circle_span_departure)


# ---------------------------------------------------------------- FreeCAD figures
def freecad_figures(out: Path, echo=print) -> list[Path]:  # noqa: ANN001
    """Build, draw and render every body in FreeCAD, then copy the PNGs into `out`."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    figures = scene()
    job = {"figures": figures, "out_dir": str(WORK_DIR), "log": str(WORK_DIR / "figures.log")}
    job_path = WORK_DIR / "figures.job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8", newline="\n")
    env = dict(os.environ, OML_FIGURE_JOB=str(job_path))
    subprocess.run(
        [freecad_render.freecadcmd_path(), str(FIGURE_SCRIPT)],
        env=env,
        timeout=FREECAD_TIMEOUT_S,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    echo((WORK_DIR / "figures.log").read_text(encoding="utf-8"))
    jobs = [{"fcstd": f["stem"] + ".FCStd", "stem": f["stem"], "figure": True} for f in figures]
    # A view's hidden-line removal adds nothing to the page scene until it is done, and the
    # circle spans' end view takes about 3 s: wait 8 s of no change, not the default 0.6 s.
    os.environ["RENDER_SETTLE_POLLS"] = str(SETTLE_POLLS)
    render_sheets.render(jobs, str(WORK_DIR), echo=echo)
    written = []
    out.mkdir(parents=True, exist_ok=True)
    for f in figures:
        for src, name in (
            (Path(f["stem"] + ".png"), f"{f['name']}_ortho.png"),
            (Path(f["stem"] + "_render.png"), f"{f['name']}_render.png"),
        ):
            if not src.is_file():
                raise FileNotFoundError(f"FreeCAD wrote no {src.name}; see {WORK_DIR}")
            shutil.copyfile(src, out / name)
            written.append(out / name)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=IMG_DIR, help="directory to write figures to")
    parser.add_argument("--no-freecad", action="store_true", help="draw only the SVG figures")
    args = parser.parse_args(argv)
    for figure in SVG_FIGURES:
        print(figure(args.out))
    if not args.no_freecad:
        for path in freecad_figures(args.out):
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
