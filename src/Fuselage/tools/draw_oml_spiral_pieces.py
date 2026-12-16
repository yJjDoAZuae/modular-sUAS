"""The figures of OQ-DES-OML18 in `doc/design/oml.md`: which points of a spiral corner are joined
to which points of the neighboring station's corner, drawn from the study's own geometry.

  * `corners.svg` -- a spiral corner and a plain corner of the same turn, drawn on the same two
    sides: the spiral's three pieces, the joints between them, and the turn of each piece.
  * `rules.svg` -- the two ways of placing the spiral's joints on the plain corner's arc, at equal
    turn and at equal fractions of length, with lines joining the points the loft joins.
  * `curvature.svg` -- the curvature along the corner of both stations and of the section halfway
    between them, under each of the two ways.
  * `two_spirals.svg` -- the same for two spiral corners with different transitions, joined piece
    to piece and at equal fractions of length.

The geometry comes from `oml_station_study/spiral_pieces.py`, which measures the alternatives, so
a figure cannot drift from the numbers in the question. Lengths are in units of the forward
station's arc radius R; the page is in page units.

    uv run python src/Fuselage/tools/draw_oml_spiral_pieces.py [--out DIR]

Writes `doc/design/img/oml_spiral_pieces/*.svg` by default.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
for p in (_HERE, _HERE / "oml_station_study"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import draw_oml_loft as dl  # noqa: E402
import spiral_pieces as sp  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_spiral_pieces"
#: The corner drawn: 90 degrees, the decided transition at R = 1, a plain arc of the same radius.
TURN_RAD = math.radians(90.0)
PLAIN_R = 1.0
#: The second spiral of `two_spirals.svg`: same radius, shorter transition.
SECOND = (1.0, 0.6)
#: Blend weight of the section drawn between the stations: halfway.
HALF = 0.5
#: Joining lines drawn per piece.
JOINS = 6
PIECE_CLASSES = ("red", "purple", "teal")


def _pts(c: sp.Curve, n: int = 200) -> np.ndarray:
    return c(np.linspace(0.0, 1.0, n))[0]


def _matched(a: sp.Corner, b: sp.Corner, rule: str) -> tuple[list[sp.Curve], list[sp.Curve]]:
    """Both corners' pieces as the loft joins them: split by `rule`, a reweighted."""
    am, bm = sp.correspond(a, b, rule)
    mu = sp.factors(am, bm)
    return [sp.moebius(p, m) for p, m in zip(am.pieces, mu, strict=True)], bm.pieces


def _profile(pieces: list[sp.Curve]) -> tuple[np.ndarray, np.ndarray]:
    """Curvature (1/R) against the fraction of the curve's length, joints kept as steps."""
    x = np.linspace(0.0, 1.0, 801)
    s_all, k_all, base = [], [], 0.0
    for p in pieces:
        _, p1, p2, _ = p(x)
        speed = np.linalg.norm(p1, axis=1)
        ds = np.concatenate([[0.0], np.cumsum(0.5 * (speed[1:] + speed[:-1]) * np.diff(x))])
        s_all.append(base + ds)
        k_all.append(sp._cross(p1, p2) / speed**3)
        base += ds[-1]
    return np.concatenate(s_all) / base, np.concatenate(k_all)


def _blend(pa: list[sp.Curve], pb: list[sp.Curve], h: float) -> list[sp.Curve]:
    def one(ca: sp.Curve, cb: sp.Curve) -> sp.Curve:
        def f(x: np.ndarray):  # noqa: ANN202
            qa, qb = ca(x), cb(x)
            return tuple((1.0 - h) * u + h * v for u, v in zip(qa, qb, strict=True))

        return f

    return [one(ca, cb) for ca, cb in zip(pa, pb, strict=True)]


class Frame:
    """Corner coordinates (units of R, vertex at the origin) placed on the page."""

    def __init__(self, ox: float, oy: float, scale: float) -> None:
        self.ox, self.oy, self.scale = ox, oy, scale

    def __call__(self, p: np.ndarray) -> tuple[float, float]:
        return (self.ox + p[0] * self.scale, self.oy - p[1] * self.scale)


def _sides(svg: dl.Svg, to: Frame, reach: float) -> None:
    svg.path([to(np.array([-reach, 0.0])), to(np.array([0.0, 0.0]))], "ghost")
    svg.path([to(np.array([0.0, 0.0])), to(np.array([0.0, reach]))], "ghost")


def _label_lines(svg: dl.Svg, x: float, y: float, lines: list[str]) -> None:
    for i, t in enumerate(lines):
        svg.text((x, y + 14 * i), t, "lbl")


def fig_corners(out: Path) -> Path:
    W, H = 780, 470
    svg = dl.Svg(W, H, "a spiral corner and a plain corner of the same turn")
    a = sp.spiral(1.0, sp.L_T, TURN_RAD)
    b = sp.plain(PLAIN_R, TURN_RAD)
    left, right = Frame(330, 300, 130), Frame(700, 300, 130)
    svg.text((40, 28), "a spiral corner (left) and a plain corner (right), both turning 90°", "ttl")
    _sides(svg, left, 2.2)
    for piece, cls in zip(a.pieces, PIECE_CLASSES, strict=True):
        svg.path([left(q) for q in _pts(piece)], cls)
    ends = [_pts(piece, 2)[0] for piece in a.pieces] + [_pts(a.pieces[-1], 2)[-1]]
    for q in ends:
        svg.dot(left(q), "dotk", 3.4)
    t0 = left(_pts(a.pieces[0], 3)[1])
    svg.text((t0[0], t0[1] + 18), "transition", "gclbl", "middle")
    m = left(_pts(a.pieces[1], 3)[1])
    svg.text((m[0] - 10, m[1] - 6), "arc", "nclbl", "end")
    t2 = left(_pts(a.pieces[2], 3)[1])
    svg.text((t2[0] - 10, t2[1]), "transition", "plbl", "end")
    j1, j2 = left(ends[1]), left(ends[2])
    svg.text((j1[0] + 6, j1[1] - 6), "joint", "klbl")
    svg.text((j2[0] + 6, j2[1] + 2), "joint", "klbl")
    _sides(svg, right, 2.2)
    svg.path([right(q) for q in _pts(b.pieces[0])], "ink")
    for q in (_pts(b.pieces[0], 2)[0], _pts(b.pieces[0], 2)[-1]):
        svg.dot(right(q), "dotk", 3.4)
    c = right(_pts(b.pieces[0], 3)[1])
    svg.text((c[0] - 10, c[1] - 6), "arc of radius R", "klbl", "end")
    _label_lines(
        svg,
        40,
        345,
        [
            "The spiral corner has three pieces: a",
            "transition, along which the curvature",
            "rises from 0 to 1/R; an arc of radius R;",
            "and a mirrored transition. Here each",
            "transition is 1.132 R long and turns 32.7°,",
            "and the arc turns the remaining 24.7°.",
            "The two points where the pieces meet are",
            "the corner's joints.",
        ],
    )
    _label_lines(
        svg,
        420,
        345,
        [
            "The plain corner is a single arc. It turns",
            "the whole 90° and has no joints, so it has",
            "no pieces of its own that could be joined",
            "to the spiral corner's three.",
            "",
            "Dashed lines are each section's two",
            "straight sides, which the corner joins.",
        ],
    )
    return svg.save(out, "corners.svg")


#: Where the plain station's corner is drawn in `rules.svg`: shifted outward along the corner's
#: bisector, so the lines joining it to the spiral station can be seen.
SHIFT = np.array([0.45, -0.45])


def _rule_panel(svg: dl.Svg, to: Frame, rule: str) -> None:
    a = sp.spiral(1.0, sp.L_T, TURN_RAD)
    b = sp.plain(PLAIN_R, TURN_RAD)
    pa, pb = _matched(a, b, rule)
    _sides(svg, to, 2.0)
    svg.path([to(np.array([-2.0, 0.0]) + SHIFT), to(SHIFT)], "ghost")
    svg.path([to(SHIFT), to(np.array([0.0, 2.0]) + SHIFT)], "ghost")
    f = np.linspace(0.0, 1.0, JOINS + 1)
    for ca, cb in zip(pa, pb, strict=True):
        qa, qb = ca(f)[0], cb(f)[0] + SHIFT
        for u, v in zip(qa[1:-1], qb[1:-1], strict=True):
            svg.line(to(u), to(v), "join")
    for k in range(1, len(pa)):
        svg.line(to(_pts(pa[k], 2)[0]), to(_pts(pb[k], 2)[0] + SHIFT), "joinh")
    for piece, cls in zip(a.pieces, PIECE_CLASSES, strict=True):
        svg.path([to(q) for q in _pts(piece)], cls)
    svg.path([to(q + SHIFT) for q in _pts(b.pieces[0])], "ink")
    for k in range(1, len(pb)):
        svg.dot(to(_pts(pb[k], 2)[0] + SHIFT), "dotk", 3.4)
        svg.dot(to(_pts(pa[k], 2)[0]), "dotk", 3.4)


def fig_rules(out: Path) -> Path:
    W, H = 780, 560
    svg = dl.Svg(W, H, "the plain corner's arc cut at equal turn and at equal fractions of length")
    sp_corner = sp.spiral(1.0, sp.L_T, TURN_RAD)
    fr_turn = sp.joints(sp_corner, "turn")[0]
    fr_len = sp.joints(sp_corner, "length")[0]
    _rule_panel(svg, Frame(320, 300, 110), "turn")
    _rule_panel(svg, Frame(710, 300, 110), "length")
    svg.text((40, 28), "1. cut at equal turn", "ttl")
    svg.text((430, 28), "2. cut at equal fractions of length", "ttl")
    _label_lines(
        svg,
        40,
        410,
        [
            f"The plain arc is cut where it has turned {fr_turn * 90:.1f}°",
            f"and {90 - fr_turn * 90:.1f}°, the turns at which the spiral",
            "corner has its joints. Each cut therefore has",
            "the same tangent direction as the spiral",
            "joint it is joined to.",
            f"The cuts fall at {fr_turn:.1%} and {1 - fr_turn:.1%} of the",
            "arc's length.",
        ],
    )
    _label_lines(
        svg,
        430,
        410,
        [
            "The plain arc is cut at the same fractions of",
            "its length as the spiral corner's joints are",
            f"of its length: {fr_len:.1%} and {1 - fr_len:.1%}. Each cut",
            "has a tangent direction 5.1° different from the",
            "spiral joint it is joined to.",
        ],
    )
    _label_lines(
        svg,
        40,
        H - 24,
        [
            "The plain station (black) is drawn shifted outward so that the joining lines can be "
            "seen.",
            "Red lines join each spiral joint to the cut it is joined to; gray lines join other "
            "points.",
        ],
    )
    return svg.save(out, "rules.svg")


def _plot(svg: dl.Svg, box: tuple[float, float, float, float], curves, title, kmax) -> None:  # noqa: ANN001
    x0, y0, w, h = box
    svg.line((x0, y0 + h), (x0 + w, y0 + h), "axis")
    svg.line((x0, y0), (x0, y0 + h), "axis")
    for k in np.arange(0.0, kmax + 1e-9, 0.5):
        y = y0 + h - k / kmax * h
        svg.line((x0 - 3, y), (x0, y), "axis")
        svg.text((x0 - 6, y + 3), f"{k:.1f}", "lbl", "end")
    one = y0 + h - 1.0 / kmax * h
    svg.line((x0, one), (x0 + w, one), "rule")
    svg.text((x0 + w + 4, one + 3), "1/R", "lbl")
    for s, k, cls in curves:
        pts = [(x0 + si * w, y0 + h - ki / kmax * h) for si, ki in zip(s, k, strict=True)]
        svg.path(pts, cls)
    svg.text((x0, y0 - 8), title, "ttl")
    svg.text(
        (x0 + w / 2, y0 + h + 16),
        "distance along the corner, as a fraction of its length",
        "lbl",
        "middle",
    )


def _with_sides(s: np.ndarray, k: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The profile with the straight sides' zero curvature at both ends, so a step shows."""
    return np.concatenate([[0.0], s, [1.0]]), np.concatenate([[0.0], k, [0.0]])


def fig_curvature(out: Path) -> Path:
    W, H = 780, 380
    svg = dl.Svg(W, H, "curvature along the corner of both stations and the section halfway")
    a = sp.spiral(1.0, sp.L_T, TURN_RAD)
    b = sp.plain(PLAIN_R, TURN_RAD)
    sa, ka = _with_sides(*_profile(a.pieces))
    sb, kb = _with_sides(*_profile(b.pieces))
    for i, (rule, title) in enumerate(
        (("turn", "1. cut at equal turn"), ("length", "2. cut at equal fractions of length"))
    ):
        pa, pb = _matched(a, b, rule)
        sh, kh = _with_sides(*_profile(_blend(pa, pb, HALF)))
        _plot(
            svg,
            (60 + 380 * i, 50, 300, 220),
            [(sb, kb, "purple"), (sa, ka, "red"), (sh, kh, "ink")],
            title,
            1.5,
        )
    _label_lines(
        svg,
        60,
        H - 62,
        [
            "red: the spiral station's corner",
            "purple: the plain station's corner, an arc of radius R (curvature 1/R throughout)",
            "black: the section halfway between the two stations",
            "Curvature is in 1/R. How steeply a curve rises is its rate of change of curvature, "
            "dκ/ds.",
        ],
    )
    return svg.save(out, "curvature.svg")


def fig_two_spirals(out: Path) -> Path:
    W, H = 780, 380
    svg = dl.Svg(W, H, "two spiral corners joined piece to piece and at equal fractions of length")
    a = sp.spiral(1.0, sp.L_T, TURN_RAD)
    b = sp.spiral(*SECOND, TURN_RAD)
    sa, ka = _with_sides(*_profile(a.pieces))
    sb, kb = _with_sides(*_profile(b.pieces))
    for i, (rule, title) in enumerate(
        (("piece", "3. piece to piece"), ("length", "2. cut at equal fractions of length"))
    ):
        pa, pb = _matched(a, b, rule)
        sh, kh = _with_sides(*_profile(_blend(pa, pb, HALF)))
        _plot(
            svg,
            (60 + 380 * i, 50, 300, 220),
            [(sa, ka, "red"), (sb, kb, "teal"), (sh, kh, "ink")],
            title,
            1.5,
        )
    _label_lines(
        svg,
        60,
        H - 62,
        [
            f"red: a spiral corner with transitions {sp.L_T} R long",
            f"teal: a spiral corner of the same radius with transitions {SECOND[1]} R long",
            "black: the section halfway between the two stations",
            "Curvature is in 1/R. A vertical jump in the black curve is a step in curvature at a "
            "joint.",
        ],
    )
    return svg.save(out, "two_spirals.svg")


FIGURES = (fig_corners, fig_rules, fig_curvature, fig_two_spirals)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=IMG_DIR)
    args = ap.parse_args(argv)
    for fig in FIGURES:
        print(fig(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
