"""The figures of `doc/design/oml.md` section 2.4, OpenVSP's loft, drawn from the real geometry.

Section 2.4 states how OpenVSP turns a fuselage definition into a surface, in eight steps that
are hard to follow as equations alone. Each figure shows one step on today's nose or tail, at
`U` = 1, computed rather than sketched, so a figure cannot drift from the equations it
illustrates:

  * `parameter.svg` -- step 1: the 100 mm square's junctions after OpenVSP re-approximates it,
    crowding at the arc ends, and its parameter speed stepping from 100 to 78.5 mm per unit t.
  * `frame.svg` -- step 2: the assumed-circle direction against the true normal on the tail's
    30 x 60 mm section, and the gap between them.
  * `sampling.svg` -- step 5: how sampling the derivative field and splining it makes its
    magnitude sag between samples, which the FreeCAD construction does not reproduce.
  * `span.svg` -- step 7: one real lengthwise span of the nose, with the tangent, both
    derivatives and the quintic's control points in true geometry.
  * `equal_t.svg` -- step 8: equal-parameter joining between the nose's 85 mm circle and its
    square, which squeezes the square's 90 degree corner into 18 degrees of the circle.

The section geometry and junctions come from `vsp_loft_replica`, which transcribes OpenVSP's
source and was confirmed against its surface. The page is a presentation boundary: geometry is
in meters until it is placed on the page, where lengths are in page units and labels in
millimeters, the unit a reader of the part works in.

    uv run python src/Fuselage/tools/draw_oml_loft.py [--out DIR]

Writes `doc/design/img/oml_loft/*.svg` by default.
"""

from __future__ import annotations

import argparse
import sys
from math import comb
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import vsp_loft_replica as rp  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_loft"

CSS = """<style>
.sec    { fill:none; stroke:#101619; stroke-width:1.6; }
.sec2   { fill:none; stroke:#7a5ea8; stroke-width:1.6; }
.secf   { fill:#101619; fill-opacity:.06; stroke:#101619; stroke-width:1.6; }
.ghost  { fill:none; stroke:#9fb0ba; stroke-width:1; stroke-dasharray:4 3; }
.join   { stroke:#9fb0ba; stroke-width:.8; }
.joinh  { stroke:#b8372a; stroke-width:1.6; }
.joinm  { stroke:#0b6e80; stroke-width:1.6; }
.tick   { stroke:#b8372a; stroke-width:.9; }
.tickm  { stroke:#0b6e80; stroke-width:1.4; }
.axis   { stroke:#9fb0ba; stroke-width:1; }
.rule   { stroke:#9fb0ba; stroke-width:1; stroke-dasharray:3 4; }
.band   { fill:#7a5ea8; fill-opacity:.12; stroke:none; }
.red    { stroke:#b8372a; stroke-width:1.8; fill:none; }
.teal   { stroke:#0b6e80; stroke-width:1.8; fill:none; }
.green  { stroke:#1c7a54; stroke-width:1.8; fill:none; }
.purple { stroke:#7a5ea8; stroke-width:1.6; fill:none; }
.ink    { stroke:#101619; stroke-width:1.4; fill:none; }
.poly   { stroke:#7a5ea8; stroke-width:1; stroke-dasharray:4 3; fill:none; }
.hred   { fill:#b8372a; } .hteal { fill:#0b6e80; } .hgreen { fill:#1c7a54; }
.hpurple{ fill:#7a5ea8; } .hink  { fill:#101619; }
.dot    { fill:#7a5ea8; stroke:none; }
.dotk   { fill:#101619; stroke:none; }
text.lbl   { font-family:monospace; font-size:10px; fill:#5d6f79; }
text.klbl  { font-family:monospace; font-size:10px; fill:#101619; font-weight:600; }
text.plbl  { font-family:monospace; font-size:10px; fill:#0b6e80; font-weight:600; }
text.nclbl { font-family:monospace; font-size:10px; fill:#7a5ea8; font-weight:600; }
text.gclbl { font-family:monospace; font-size:10px; fill:#b8372a; font-weight:600; }
text.xlbl  { font-family:monospace; font-size:10px; fill:#1c7a54; font-weight:600; }
text.ttl   { font-family:monospace; font-size:11px; fill:#5d6f79; font-weight:600; }
@media (prefers-color-scheme: dark) {
  .sec, .ink { stroke:#dce6ea; }
  .secf   { fill:#dce6ea; fill-opacity:.08; stroke:#dce6ea; }
  .sec2, .purple, .poly { stroke:#b39ae0; }
  .ghost, .join, .axis, .rule { stroke:#5b6f79; }
  .joinh, .tick, .red { stroke:#ff6f5e; }
  .joinm, .tickm, .teal { stroke:#45c2d6; }
  .green  { stroke:#4fd39b; }
  .band   { fill:#b39ae0; fill-opacity:.14; }
  .hred { fill:#ff6f5e; } .hteal { fill:#45c2d6; } .hgreen { fill:#4fd39b; }
  .hpurple, .dot { fill:#b39ae0; } .hink, .dotk { fill:#dce6ea; }
  text.lbl { fill:#9fb0ba; } text.klbl { fill:#dce6ea; } text.plbl { fill:#45c2d6; }
  text.nclbl { fill:#b39ae0; } text.gclbl { fill:#ff6f5e; } text.xlbl { fill:#4fd39b; }
  text.ttl { fill:#9fb0ba; }
}
</style>"""


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.items = w, h, title, []

    def add(self, s):
        self.items.append(s)

    def path(self, pts, cls, close=False):
        d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + (" Z" if close else "")
        self.add(f'<path class="{cls}" d="{d}"/>')

    def line(self, a, b, cls):
        self.add(
            f'<line class="{cls}" x1="{a[0]:.2f}" y1="{a[1]:.2f}" x2="{b[0]:.2f}" y2="{b[1]:.2f}"/>'
        )

    def arrow(self, a, b, color, head=7):
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = b - a
        L = np.linalg.norm(d)
        if L < 1e-9:
            return
        u = d / L
        n = np.array([-u[1], u[0]])
        base = b - u * head
        self.line(a, base + u * 0.5, color)
        tri = [b, base + n * head * 0.42, base - n * head * 0.42]
        self.add(
            '<path class="h{}" d="M{:.2f},{:.2f} L{:.2f},{:.2f} L{:.2f},{:.2f} Z"/>'.format(
                color, *tri[0], *tri[1], *tri[2]
            )
        )

    def text(self, p, s, cls="lbl", anchor="start"):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.add(
            f'<text class="{cls}" x="{p[0]:.1f}" y="{p[1]:.1f}" text-anchor="{anchor}">{s}</text>'
        )

    def dot(self, p, cls="dot", r=2.6):
        self.add(f'<circle class="{cls}" cx="{p[0]:.2f}" cy="{p[1]:.2f}" r="{r:.1f}"/>')

    def save(self, out: Path, name: str) -> Path:
        body = "\n".join(self.items)
        s = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" role="img" '
            f'preserveAspectRatio="xMidYMid meet"><title>{self.title}</title>{CSS}\n{body}\n</svg>\n'
        )
        out.mkdir(parents=True, exist_ok=True)
        # The project stores text with Unix endings (.gitattributes); write them on any OS.
        (out / name).write_text(s, encoding="utf-8", newline="\n")
        return out / name


# ---------------------------------------------------------------- 1. parameter and junctions
def fig_parameter(out: Path) -> Path:
    W, H = 760, 360
    svg = Svg(
        W,
        H,
        "a rounded rectangle's section parameter, its re-approximation junctions and its parameter speed",
    )
    w = h = 0.1
    r = 0.01
    par = rp.rounded_rectangle(w, h, r, True)
    jt = rp.reapproximated_junctions(par, 1e-6 * np.hypot(w, h))
    sc = 2400.0  # px per m (2.4 px/mm)
    cx, cy = 175, 185

    def to(p):
        return (cx + (p[0] - w / 2) * sc, cy - p[1] * sc)

    ts = np.linspace(0, 4, 1601)
    svg.path([to(par.point(t if t < 4 else 0)) for t in ts], "secf", close=True)
    for t in jt[:-1]:
        p = par.point(t)
        d = par.derivative(t)
        d = d / np.linalg.norm(d)
        n = np.array([d[1], -d[0]])
        a = to(p)
        b = to(p + n * 0.006)
        svg.line(a, b, "tick")
    for q, lab, off in [
        (0, "t = 0  right", (8, 4)),
        (1, "t = 1  bottom", (0, 22)),
        (2, "t = 2  left", (-8, 4)),
        (3, "t = 3  top", (0, -16)),
    ]:
        p = to(par.point(float(q)))
        svg.dot(p, "dotk")
        svg.text(
            (p[0] + off[0], p[1] + off[1]),
            lab,
            "klbl",
            "start" if off[0] > 0 else ("end" if off[0] < 0 else "middle"),
        )
    # annotate the cluster at t = 0.4 and the corner midpoint, inside the section
    p = to(par.point(0.4))
    n04 = sum(1 for t in jt if abs(t - 0.4) < 0.02)
    note = (cx + 10, cy + 40)
    svg.line((note[0] + 70, note[1] + 4), (p[0] - 14, p[1]), "rule")
    svg.text(note, "arc start, t = 0.4:", "gclbl", "middle")
    svg.text((note[0], note[1] + 12), f"{n04} junctions within 0.02", "gclbl", "middle")
    pm = to(par.point(0.5))
    note2 = (cx + 10, cy + 80)
    svg.line((note2[0] + 60, note2[1] - 3), (pm[0] - 10, pm[1] - 10), "rule")
    svg.text(note2, "corner midpoint, t = 0.5", "plbl", "middle")
    svg.text((cx, 22), f"100 mm square, 10 mm corners: {len(jt) - 1} junctions", "ttl", "middle")
    svg.text((cx, H - 10), "red ticks: junctions after re-approximation", "lbl", "middle")

    # speed plot over the first quarter
    x0, x1, y0, y1 = 410, 735, 300, 70

    def tx(t):
        return x0 + (x1 - x0) * t

    def vy(v):
        return y0 - (y0 - y1) * v / 120.0

    svg.add(
        f'<rect class="band" x="{tx(0.4):.1f}" y="{y1:.1f}" width="{tx(0.6) - tx(0.4):.1f}" height="{y0 - y1:.1f}"/>'
    )
    svg.line((x0, y0), (x1, y0), "axis")
    svg.line((x0, y0), (x0, y1), "axis")
    tt = np.linspace(0, 1, 2001)
    sp = [np.linalg.norm(par.derivative(t)) * 1000 for t in tt]
    svg.path([(tx(t), vy(v)) for t, v in zip(tt, sp, strict=True)], "purple")
    for t in jt:
        if t <= 1.0:
            svg.line((tx(t), y0), (tx(t), y0 + 7), "tick")
    for v in (0, 50, 100):
        svg.line((x0 - 4, vy(v)), (x0, vy(v)), "axis")
        svg.text((x0 - 7, vy(v) + 3), str(v), "lbl", "end")
    for t in (0, 0.4, 0.5, 0.6, 1.0):
        svg.text((tx(t), y0 + 20), f"{t:g}", "lbl", "middle")
    svg.text((x0 + 4, y1 - 8), "parameter speed |dC/dt| (mm per unit t), first quarter", "ttl")
    svg.text((tx(0.2), vy(100) - 6), "side: 100", "nclbl", "middle")
    svg.text((tx(0.5), vy(78.5) - 8), "arc: 78.5", "nclbl", "middle")
    svg.text((tx(0.8), vy(100) - 6), "side: 100", "nclbl", "middle")
    svg.text(((x0 + x1) / 2, y0 + 36), "t", "lbl", "middle")
    return svg.save(out, "parameter.svg")


# ---------------------------------------------------------------- 2. equal-t joining
def fig_equal_t(out: Path) -> Path:
    W, H = 760, 380
    svg = Svg(
        W, H, "equal-parameter joining between an 85 mm circle and a 100 mm rounded rectangle"
    )
    par = rp.rounded_rectangle(0.1, 0.1, 0.01, True)
    sc = 5200.0
    cx, cy = 60, 40

    def to(p):
        return (cx + p[0] * sc, cy - p[1] * sc)  # centered section coords, quarter t in [0,1]

    def sq(t):
        return par.point(t) - np.array([0.05, 0.0])

    def ci(t):
        return rp.circle_point(0.0425, t)

    tt = np.linspace(0, 1, 401)
    for t in np.linspace(0, 1, 41):
        cls = (
            "joinh"
            if abs(t - 0.4) < 1e-9 or abs(t - 0.6) < 1e-9
            else ("joinm" if abs(t - 0.5) < 1e-9 else "join")
        )
        svg.line(to(ci(t)), to(sq(t)), cls)
    svg.path([to(sq(t)) for t in tt], "sec")
    svg.path([to(ci(t)) for t in tt], "sec2")
    a, b = to(sq(0.4)), to(sq(0.6))
    svg.text((a[0] + 8, a[1] - 2), "t = 0.4 arc start", "gclbl")
    svg.text((b[0] - 4, b[1] + 16), "t = 0.6 arc end", "gclbl", "end")
    m = to(sq(0.5))
    svg.text((m[0] + 8, m[1] + 10), "t = 0.5", "plbl")
    c4, c6 = to(ci(0.4)), to(ci(0.6))
    svg.text((c4[0] - 6, c4[1] - 4), "circle t = 0.4", "nclbl", "end")
    svg.text((c6[0] - 6, c6[1] - 8), "circle t = 0.6", "nclbl", "end")
    svg.text((to(ci(0.0))[0] - 4, to(ci(0.0))[1] - 6), "85 mm circle", "nclbl", "end")
    svg.text((to(sq(0.05))[0] + 8, to(sq(0.05))[1]), "100 mm rounded rectangle", "klbl")
    tx = 480
    for i, s in enumerate(
        [
            "Lines join points of equal t,",
            "every 1/40 of the quarter.",
            "",
            "Between t = 0.4 and 0.6 the circle",
            "turns 18°; the rectangle turns",
            "its whole 90° corner.",
            "",
            "Every section between them blends",
            "the two at equal t, so the corner",
            "is squeezed into the circle's 18°:",
            "the ridge of §1.1.",
        ]
    ):
        svg.text((tx, 70 + 14 * i), s, "lbl")
    svg.text((tx, 52), "one quarter, t from 0 (right) to 1 (bottom)", "ttl")
    return svg.save(out, "equal_t.svg")


# ---------------------------------------------------------------- 3. assumed circle vs true normal
def fig_frame(out: Path) -> Path:
    W, H = 760, 440
    svg = Svg(
        W,
        H,
        "the assumed-circle direction against the true normal on the 30 x 60 mm rounded rectangle",
    )
    par = rp.rounded_rectangle(0.03, 0.06, 0.01, True)
    sc = 4400.0
    cx, cy = 250, 215

    def to(p):
        return (cx + (p[0] - 0.015) * sc, cy - p[1] * sc)

    ts = np.linspace(0, 4, 1601)
    svg.path([to(par.point(t if t < 4 else 0)) for t in ts], "secf", close=True)
    svg.dot(to(np.array([0.015, 0.0])), "dotk", 2)
    L = 0.012
    for t, side in ((0.25, 1), (0.6, 1), (1.3, -1), (1.667, -1)):
        p = par.point(t)
        d = par.derivative(t)
        d = d / np.linalg.norm(d)
        n = np.array([d[1], -d[0]])
        wv = np.array([np.cos(np.pi * t / 2), -np.sin(np.pi * t / 2)])
        if n @ wv < 0:
            n = -n
        delta = np.degrees(np.arccos(np.clip(n @ wv, -1, 1)))
        svg.arrow(to(p), to(p + n * L), "teal")
        svg.arrow(to(p), to(p + wv * L), "red")
        tip = np.array(to(p + (n + wv) / np.linalg.norm(n + wv) * L))
        q = (tip[0] + 8 * side, tip[1] + 14)
        svg.text(q, f"t = {t:g}", "klbl", "start" if side > 0 else "end")
        svg.text((q[0], q[1] + 12), f"δ = {delta:.0f}°", "klbl", "start" if side > 0 else "end")
    svg.text((cx, 26), "30 × 60 mm, 10 mm corners, key corners", "ttl", "middle")
    tx = 300
    svg.arrow((tx, 70), (tx + 30, 70), "red")
    svg.text((tx + 38, 74), "ŵ(t): where an evenly parameterized", "gclbl")
    svg.text((tx + 38, 88), "circle points at the same t", "gclbl")
    svg.arrow((tx, 112), (tx + 30, 112), "teal")
    svg.text((tx + 38, 116), "the section's true outward normal", "plbl")
    lines = [
        "δ, the gap between the two, is set by",
        "the shape and its parameter alone.",
        "",
        "OpenVSP tilts the tangent by θ toward",
        "ŵ(t). Where θ is not zero, the tangent",
        "leans out of the plane of the body",
        "axis and the true normal by",
        "    arcsin(|sin θ| sin δ):",
        "10° at t = 1.667 on the tail, where",
        "δ = 30° and θ = −20.4°.",
    ]
    for i, s in enumerate(lines):
        svg.text((tx, 150 + 14 * i), s, "lbl")
    return svg.save(out, "frame.svg")


# ---------------------------------------------------------------- 4. one span
def fig_span(out: Path) -> Path:
    W, H = 760, 400
    svg = Svg(
        W,
        H,
        "one lengthwise span: the tangent at angle theta, D and E, and the quintic control points",
    )
    # nose span 2 -> 3 at t = 0 (the right side), coordinates (x along body, r radial), mm at U = 1
    th = np.radians(30.0)
    l2, l3 = 13.87, 44.63
    C2, C3 = np.array([6.0, 42.5]), np.array([50.0, 50.0])
    tau = np.array([np.cos(th), np.sin(th)])
    nu = np.array([-np.sin(th), np.cos(th)])
    D2 = 1.25 * l2 * tau
    E2 = -1.0 * l2 * nu
    D3 = 1.25 * l3 * np.array([1.0, 0.0])
    E3 = np.zeros(2)
    b = [C2, C2 + D2 / 5, C2 + 2 * D2 / 5 + E2 / 20, C3 - 2 * D3 / 5 + E3 / 20, C3 - D3 / 5, C3]
    sc = 11.0
    ox, oy = 40, 300

    def to(p):
        return (ox + p[0] * sc, oy - (p[1] - 30.0) * sc)

    s = np.linspace(0, 1, 200)
    curve = [sum(comb(5, i) * (1 - u) ** (5 - i) * u**i * b[i] for i in range(6)) for u in s]
    svg.line(to((C2[0], 30.5)), to((C2[0], 53)), "rule")
    svg.line(to((C3[0], 30.5)), to((C3[0], 53)), "rule")
    svg.text(
        (to((C2[0], 53))[0], to((C2[0], 53))[1] - 6), "station 2: 85 mm circle", "klbl", "middle"
    )
    svg.text(
        (to((C3[0], 53))[0], to((C3[0], 53))[1] - 6),
        "station 3: rounded rectangle",
        "klbl",
        "middle",
    )
    svg.path([to(p) for p in b], "poly")
    svg.path([to(p) for p in curve], "ink")
    for i, p in enumerate(b):
        svg.dot(to(p))
        off = {0: (0, 16), 1: (-12, -6), 2: (8, 14)}.get(i, (0, -9))
        svg.text((to(p)[0] + off[0], to(p)[1] + off[1]), f"b{i}", "nclbl", "middle")
    # vectors at station 2, drawn at full length
    p0 = to(C2)
    svg.arrow(p0, to(C2 + np.array([12.0, 0.0])), "axisarrow" if False else "ink")
    svg.text(to(C2 + np.array([12.5, -0.4])), "p̂", "klbl")
    svg.arrow(p0, to(C2 + np.array([0.0, 6.0])), "ink")
    svg.text(to(C2 + np.array([0.4, 6.0])), "r̂ (outward)", "klbl")
    svg.arrow(p0, to(C2 + D2), "green")
    svg.text(to(C2 + D2 + np.array([0.5, 0.3])), "D = S ℓ τ̂", "xlbl")
    svg.arrow(p0, to(C2 + E2 * 0.5), "red")
    q = to(C2 + E2 * 0.5)
    svg.text((q[0], q[1] + 16), "E = K ℓ ν̂", "gclbl", "middle")
    svg.text(to(C2 + np.array([4.4, 0.4])), "θ = 30°", "xlbl")
    arc = [to(C2 + 3.6 * np.array([np.cos(a), np.sin(a)])) for a in np.linspace(0, th, 20)]
    svg.path(arc, "green")
    tx = 300
    for i, note_line in enumerate(
        [
            "Nose, U = 1, at t = 0 (the right side).",
            "Station 2: S = 1.25, K = −1, ℓ = 13.87 mm.",
            "Station 3: S = 1.25, K = 0, ℓ = 44.63 mm,",
            "  θ = 0.",
            "",
            "b1 = b0 + D/5",
            "b2 = b0 + 2D/5 + E/20",
            "b3, b4 from station 3 the same way",
            "",
            "D at station 2 is in true scale, E at half;",
            "K < 0 bends the curve inward (convex).",
        ]
    ):
        svg.text((tx, 205 + 14 * i), note_line, "lbl")
    return svg.save(out, "span.svg")


# ---------------------------------------------------------------- 5. sampling sag
def fig_sampling(out: Path) -> Path:
    W, H = 760, 280
    svg = Svg(
        W,
        H,
        "how sampling the tangent field and interpolating it makes its magnitude sag between samples",
    )
    x0, x1, y0, y1 = 70, 600, 230, 50
    tt = np.linspace(0, 4, 801)
    vmin = 0.965

    def tx(t):
        return x0 + (x1 - x0) * t / 4

    def vy(v):
        return y0 - (y0 - y1) * (v - vmin) / (1.002 - vmin)

    svg.line((x0, y0), (x1, y0), "axis")
    svg.line((x0, y0), (x0, y1), "axis")
    for v in (0.97, 0.98, 0.99, 1.0):
        svg.line((x0 - 4, vy(v)), (x0, vy(v)), "axis")
        svg.text((x0 - 7, vy(v) + 3), f"{v:.2f}", "lbl", "end")
        svg.line((x0, vy(v)), (x1, vy(v)), "rule")
    for t in range(5):
        svg.text((tx(t), y0 + 16), str(t), "lbl", "middle")
    svg.text(((x0 + x1) / 2, y0 + 32), "t", "lbl", "middle")
    for nk, cls, tcls, name in (
        (4, "red", "gclbl", "point station: 4 samples"),
        (8, "teal", "plbl", "circle: 8 samples"),
    ):
        kn = np.linspace(0, 4, nk + 1)
        vals = np.array([[np.cos(np.pi * k / 2), np.sin(np.pi * k / 2)] for k in kn])
        f = rp.periodic_spline(kn, vals)
        mags = [np.linalg.norm(f(t)) for t in tt]
        svg.path([(tx(t), vy(m)) for t, m in zip(tt, mags, strict=True)], cls)
        for k in kn:
            svg.dot((tx(k), vy(1.0)), "dotk", 2.2)
        svg.text((x1 + 10, vy(min(mags)) + 4), f"{name}, min {min(mags):.4f}", tcls)
    svg.line((x0, vy(1.0)), (x1, vy(1.0)), "green")
    svg.text((x1 + 10, vy(1.0) - 6), "exact: 1", "xlbl")
    svg.text((x0, 30), "|D| / (S ℓ) round a station with constant controls", "ttl")
    return svg.save(out, "sampling.svg")


FIGURES = (fig_parameter, fig_frame, fig_sampling, fig_span, fig_equal_t)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of oml.md section 2.4 into `out`."""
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
