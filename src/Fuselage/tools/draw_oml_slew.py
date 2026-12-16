"""The figures of OQ-DES-OML20 in `doc/design/oml.md`: what a slew does to the lofting lines
between two stations, and what leaving a derivative unset does in OpenVSP.

Coordinates are the fuselage's: x along it, the direction the stations are spaced in (each
station's section lies in a plane x = constant), y to the right and z up.

  * `frame.svg` -- a 3D view of two of today's 100 mm squares 100 mm apart, the lofting lines
    between them, and at one point P of the first station's right side: the section's outward
    normal n, about which the slew turns; the section's tangent t; and the direction the lofting
    line leaves P in, without a slew and slewed.
  * `curves.svg` -- the right side seen face on, with its lofting lines without and with a slew;
    and the section near the bottom right corner 20 mm along, with and without a slew, beside the
    top right corner's mirrored onto it.
  * `unset.svg` -- OpenVSP's distance from the target over two spans as stations are added, with
    their derivatives set and left to OpenVSP's continuity solve, from
    `doc/data/oml_export_stations.csv`.

The geometry is `oml_station_study/slew.py`'s. Text is set larger than the shared stylesheet's.

    uv run python src/Fuselage/tools/draw_oml_slew.py [--out DIR]

Writes `doc/design/img/oml_slew/` by default.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
for p in (_HERE, _HERE / "oml_station_study"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import draw_oml_loft as dl  # noqa: E402
import slew as sl  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_slew"
EXPORT_DATA = _HERE.parents[2] / "doc" / "data" / "oml_export_stations.csv"
#: The shared stylesheet's 10 and 11 px text is too small to read in these figures.
dl.CSS = dl.CSS.replace("font-size:10px", "font-size:15px").replace(
    "font-size:11px", "font-size:16px"
)
SLEW_RAD = math.radians(20.0)
LINE = 21  # px between lines of text


def _caption(svg: dl.Svg, y: float, lines: list[str]) -> None:
    for i, txt in enumerate(lines):
        svg.text((30, y + LINE * i), txt, "lbl")


def fig_frame(out: Path) -> Path:
    W, H = 1280, 720
    svg = dl.Svg(W, H, "the slew turns each lofting line about the section's outward normal")
    a, b = sl.SPANS["square to square"]
    plain, slewed = sl.SlewSpan(a, b, 0.0, 0.0), sl.SlewSpan(a, b, 0.0, SLEW_RAD)
    s, ox, oy = 3.3, 600, 290
    ex, ey, ez = np.array([0.95, 0.26]), np.array([-0.62, 0.42]), np.array([0.0, -1.0])

    def to(p: np.ndarray) -> tuple[float, float]:
        x, y, z = p  # mm
        v = s * (x * ex + y * ey + z * ez)
        return (ox + v[0], oy + v[1])

    def mm(p: np.ndarray) -> np.ndarray:
        return 1000 * p

    # The right side's panel, lightly filled, so that the face P lies on reads as a face.
    face = [np.array(c) for c in ((0, 50, 40), (100, 50, 40), (100, 50, -40), (0, 50, -40))]
    svg.path([to(c) for c in face], "secf", True)
    ring = sl.section_at(plain.columns(), 1e-9)
    for x in (0.0, 100.0):
        svg.path([to(np.array([x, 1000 * y, 1000 * z])) for y, z in ring], "sec", True)
    for x, label, anchor, dx in (
        (0.0, "station 1, in the plane x = 0", "end", -12),
        (100.0, "station 2, in the plane x = 100 mm", "start", 12),
    ):
        top = to(np.array([x, 0.0, 58.0 if x == 0.0 else -66.0]))
        svg.text((top[0] + dx, top[1]), label, "klbl", anchor)
    us = np.linspace(0, 1, 50)
    for k, f in ((11, 0.0), (11, 0.5), (0, 1.0), (1, 0.5), (2, 0.5), (8, 0.5), (10, 0.5)):
        svg.path([to(mm(plain.point(k, f, float(u)))) for u in us], "join")
    svg.path([to(mm(plain.point(0, 0.5, float(u)))) for u in us], "join")
    svg.path([to(mm(slewed.point(0, 0.5, float(u)))) for u in us], "red")
    P = mm(plain.point(0, 0.5, 0.0))
    n, t, xa = np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), np.array([1.0, 0, 0])
    phi = SLEW_RAD
    d1 = math.cos(phi) * xa + math.sin(phi) * t
    svg.arrow(to(P), to(P + 45 * n), "teal", head=11)
    tip = to(P + 45 * n)
    svg.text((tip[0] - 10, tip[1] + 22), "n, the section's outward normal at P:", "plbl", "end")
    svg.text((tip[0] - 10, tip[1] + 22 + LINE), "the axis the slew turns about", "plbl", "end")
    svg.arrow(to(P), to(P + 32 * t), "green", head=11)
    tt = to(P + 34 * t)
    svg.text((tt[0] + 10, tt[1] + 14), "t, along the section", "xlbl")
    svg.arrow(to(P), to(P + 60 * xa), "purple", head=11)
    svg.arrow(to(P), to(P + 60 * d1), "red", head=11)
    arc = [to(P + 42 * (math.cos(g) * xa + math.sin(g) * t)) for g in np.linspace(0, phi, 20)]
    svg.path(arc, "ink")
    svg.text((arc[-1][0] - 4, arc[-1][1] + 24), "slew", "klbl", "end")
    pd = to(P + 62 * xa)
    svg.text((pd[0] - 60, pd[1] - 46), "where the line leaves P without a slew", "nclbl")
    pr = to(P + 62 * d1)
    svg.text((pr[0] + 10, pr[1] + 16), "with the slew", "gclbl")
    svg.dot(to(P), "dotk", 4.5)
    pp = to(P)
    svg.text((pp[0] + 4, pp[1] - 12), "P", "klbl")
    # The coordinate axes, drawn apart from the body.
    o = (200.0, 170.0)
    for vec, label, at in (
        (ex, "x, along the fuselage", (14, 6)),
        (ey, "y, to the right", (-10, 26)),
        (ez, "z, up", (10, -4)),
    ):
        e = (o[0] + 60 * vec[0], o[1] + 60 * vec[1])
        svg.arrow(o, e, "ink", head=10)
        svg.text((e[0] + at[0], e[1] + at[1]), label, "klbl", "start" if at[0] > 0 else "middle")
    _caption(
        svg,
        H - 2 * LINE - 10,
        [
            f"Gray: lofting lines without a slew. Red: the lofting line from P with a slew of {math.degrees(SLEW_RAD):.0f} degrees at both",
            "stations. The stations do not move; only the direction each lofting line leaves them in turns.",
        ],
    )
    return svg.save(out, "frame.svg")


def fig_curves(out: Path) -> Path:
    W, H = 1100, 720
    svg = dl.Svg(W, H, "a slew's effect on the span between two 100 mm squares")
    a, b = sl.SPANS["square to square"]
    plain, slewed = sl.SlewSpan(a, b, 0.0, 0.0), sl.SlewSpan(a, b, 0.0, SLEW_RAD)

    # Left: the right side, face on: x to the right, z up.
    ox, oy, s = 80, 300, 3.6

    def side(p: np.ndarray) -> tuple[float, float]:
        return (ox + s * 1000 * p[0], oy - s * 1000 * p[2])

    svg.text((ox, 40), "the right side, face on (looking along -y)", "ttl")
    for x, label in ((0.0, "station 1"), (0.1, "station 2")):
        svg.line(side(np.array([x, 0, 0.05])), side(np.array([x, 0, -0.05])), "sec")
        top = side(np.array([x, 0, 0.055]))
        svg.text(top, label, "klbl", "middle")
    us = np.linspace(0, 1, 60)
    for k, fs in ((11, np.linspace(0, 1, 5)[:-1]), (0, np.linspace(0, 1, 5))):
        for f in fs:
            svg.path([side(plain.point(k, float(f), float(u))) for u in us], "join")
            svg.path([side(slewed.point(k, float(f), float(u))) for u in us], "red")
    o = (ox - 50, oy + s * 66)
    svg.arrow(o, (o[0] + 60, o[1]), "ink", head=9)
    svg.text((o[0] + 66, o[1] + 5), "x, along the fuselage", "klbl")
    svg.arrow(o, (o[0], o[1] - 50), "ink", head=9)
    svg.text((o[0] + 6, o[1] - 52), "z, up", "klbl")
    p0 = side(plain.point(0, 0.5, 0.0))
    arc = []
    for g in np.linspace(0, SLEW_RAD, 12):
        arc.append((p0[0] + 70 * math.cos(g), p0[1] + 70 * math.sin(g)))
    svg.path(arc, "ink")
    svg.text((arc[-1][0] + 6, arc[-1][1] + 14), "slew", "klbl")

    # Right: the section near the bottom right corner, 20 mm along: y to the right, z up.
    cols0, cols1 = plain.columns(), slewed.columns()
    s0, s1 = sl.section_at(cols0, 0.02), sl.section_at(cols1, 0.02)
    mirrored = s1 * np.array([1.0, -1.0])
    cx, cy, zs = 700, 110, 11.0  # page point of y = 24 mm, z = -24 mm; px per mm

    def corner(p: np.ndarray) -> tuple[float, float]:
        return (cx + zs * (1000 * p[0] - 24), cy - zs * (1000 * p[1] + 24))

    def window(poly: np.ndarray) -> list[tuple[float, float]]:
        keep = (poly[:, 0] > 0.024) & (poly[:, 1] < -0.024)
        return [corner(p) for p in poly[keep]]

    svg.text((cx - 40, 40), "section at x = 20 mm, bottom right corner", "ttl")
    svg.path(window(s0), "ghost")
    svg.path(window(s1), "red")
    svg.path(window(mirrored), "purple")
    svg.dot(corner(np.array([0.04, -0.04])), "dotk", 3.0)
    o = (cx - 30, cy + zs * 36)
    svg.arrow(o, (o[0] + 50, o[1]), "ink", head=9)
    svg.text((o[0] + 56, o[1] + 5), "y, to the right", "klbl")
    svg.arrow(o, (o[0], o[1] - 50), "ink", head=9)
    svg.text((o[0] + 6, o[1] - 52), "z, up", "klbl")

    legend = (
        ("join", "without a slew"),
        ("red", f"with a slew of {math.degrees(SLEW_RAD):.0f} degrees at both stations"),
        ("ghost", "the section without a slew"),
        ("purple", "the top right corner's section with the slew, mirrored in z = 0"),
        ("dot", "the center of the corner's arc"),
    )
    y = H - 5 * LINE - 10
    for i, (cls, label) in enumerate(legend):
        if cls == "dot":
            svg.dot((46, y + LINE * i - 5), "dotk", 3.0)
        else:
            svg.line((30, y + LINE * i - 5), (62, y + LINE * i - 5), cls)
        svg.text((70, y + LINE * i), label, "lbl")
    return svg.save(out, "curves.svg")


def fig_unset(out: Path) -> Path:
    W, H = 1100, 500
    svg = dl.Svg(
        W, H, "OpenVSP's distance from the target as stations are added, derivatives set and unset"
    )
    series: dict[tuple[str, str], list[tuple[int, float]]] = {}
    with EXPORT_DATA.open() as fh:
        rows = csv.reader(line for line in fh if not line.startswith("#"))
        for r in rows:
            wanted = (r[0], r[1]) in (("nose", "2"), ("tail", "1"))
            if (
                wanted
                and r[2] == "rr"
                and r[3] in ("set", "unset")
                and r[4:6] == ["confirmed", "even"]
            ):
                series.setdefault((r[0], r[3]), []).append((int(r[6]), float(r[8])))
    xs = [0, 2, 4, 8, 16, 32]
    x0, x1, y0, y1 = 130, 640, 380, 50
    lo, hi = -2, 8

    def px(n: int) -> float:
        return x0 + (x1 - x0) * xs.index(n) / (len(xs) - 1)

    def py(v: float) -> float:
        return y0 - (y0 - y1) * (math.log10(v) - lo) / (hi - lo)

    svg.line((x0, y0), (x1, y0), "axis")
    svg.line((x0, y0), (x0, y1), "axis")
    for e in range(lo, hi + 1, 2):
        svg.line((x0 - 4, py(10.0**e)), (x1, py(10.0**e)), "rule")
        svg.text((x0 - 8, py(10.0**e) + 5), f"10^{e} mm", "lbl", "end")
    for n in xs:
        svg.text((px(n), y0 + 22), str(n), "lbl", "middle")
    svg.text(((x0 + x1) / 2, y0 + 46), "stations added to the span", "lbl", "middle")
    styles = {
        ("nose", "set"): "teal",
        ("tail", "set"): "green",
        ("nose", "unset"): "red",
        ("tail", "unset"): "purple",
    }
    for key, cls in styles.items():
        pts = sorted(series[key])
        svg.path([(px(n), py(v)) for n, v in pts], cls)
        for n, v in pts:
            svg.dot((px(n), py(v)), "dotk", 2.4)
    labels = (
        ("teal", "nose span, derivatives set"),
        ("green", "tail span, derivatives set"),
        ("red", "nose span, derivatives left unset"),
        ("purple", "tail span, derivatives left unset"),
    )
    for i, (cls, label) in enumerate(labels):
        svg.line((680, 80 + LINE * i - 5), (712, 80 + LINE * i - 5), cls)
        svg.text((720, 80 + LINE * i), label, "lbl")
    _caption(
        svg, H - 20, ["Largest distance from OpenVSP's surface to the intended one (log scale)."]
    )
    return svg.save(out, "unset.svg")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=IMG_DIR)
    out = ap.parse_args(argv).out
    for fig in (fig_frame, fig_curves, fig_unset):
        print(fig(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
