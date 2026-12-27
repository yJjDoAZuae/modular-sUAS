"""The figures of the cowl wall's inward offset in `doc/design/oml.md` (OQ-DES-OML25).

  * `offset_failures.svg` -- for the tail and the nose cowl cells at U = 1, where along the cell
    each way of making the section succeeds in offsetting it inward by the 0.6 mm wall and where
    OpenCASCADE refuses, from the measurements in `doc/data/oml25_*.csv`. The distance axis is
    logarithmic to 1 mm from the forward end face, where the refusals gather, and linear beyond.
  * `wall_normal_vs_plane.svg` -- one wall seen edge on, its thickness measured along the surface
    normal and in the layer (section) plane, which differ by 1 / cos θ where the surface leans at
    θ to the body axis.

The data files are millimeters, as measured on the exported cowl; nothing here converts them.

    uv run python src/Fuselage/tools/draw_oml_offset.py [--out DIR]

Writes `doc/design/img/oml_offset/` by default.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import data, figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "design" / "img" / "oml_offset"
DATA_DIR = _HERE.parents[2] / "doc" / "data"
LABEL_PX, TITLE_PX = 11, 12

#: The decided wall, mm in the layer plane (cowl.md section 6.2).
WALL_MM = 0.6
#: Each cell's length at U = 1, mm, and the distance ticks along it.
CELL_MM = {"tail": 100.0, "nose": 44.0}
CELL_TICKS = {"tail": (1, 25, 50, 75, 100), "nose": (1, 10, 20, 30, 44)}
#: The distance axis: logarithmic from the first to the second value, over this share of the width.
NEAREST_MM, SPLIT_MM, LOG_SHARE = 0.001, 1.0, 0.4
#: The ways of making the section, as each is named in the data and in the figure.
SOURCES = (
    ("slice", "scan", "today's slice, as sliced"),
    ("patch_plane", "scan", "alt. 2: patch cut by plane"),
    ("slice_smoothed", "ladder", "today's construction"),
    ("exact_smoothed", "ladder", "alt. 1: exact, smoothed"),
    ("pointwise", "pointwise", "alt. 6: point by point"),
    ("inner", "inner", "3-D offset (not an alt.)"),
)
#: The stations the ladder measurements name rather than number: their distance is on other rows.
NAMED_STATIONS = ("first", "mid", "aft")
#: The surface's lean in the edge-on figure: the tail flanks'.
LEAN_RAD = math.radians(35.0)


def _scans(part: str, source: str, kind: str) -> list[tuple[float, bool]]:
    """(distance mm, succeeded) for each section measured of one source along one cell.

    A smoothed source tries a ladder of settings at each station; the station succeeds if any rung
    did. A station all of whose rungs were stopped by the watchdog has no distance recorded on its
    rows, and takes it from the station's name. Within 0.6 mm of the tail's end faces the 3-D
    offset solid has no section at all, since its end faces moved in by the wall too: those are
    not offset refusals and are left out.
    """
    if kind == "pointwise":
        recs = data.rows(DATA_DIR / "oml25_pointwise_scan.csv")
        return [
            (float(r["d_mm"]), r["status"] == "ok") for r in recs if r["part"] == part + "_cell"
        ]
    if kind == "inner":
        recs = data.rows(DATA_DIR / "oml25_inner_sections.csv")
        return [
            (float(r["d_mm"]), r["status"] == "ok")
            for r in recs
            if r["part"] == part and r["status"] != "FAIL 0 loops"
        ]
    if kind == "scan":
        recs = data.rows(DATA_DIR / "oml25_section_scans.csv")
        return [
            (float(r["d_mm"]), r["status"] == "ok")
            for r in recs
            if r["part"] == part and r["source"] == source
        ]
    stations: dict[str, list] = {}
    for r in data.rows(DATA_DIR / "oml25_section_sources.csv"):
        if r["part"] != part or r["source"] != source:
            continue
        entry = stations.setdefault(r["station"], [None, False])
        if r["d_mm"]:
            entry[0] = float(r["d_mm"])
        elif entry[0] is None and r["station"] not in NAMED_STATIONS:
            entry[0] = float(r["station"])
        entry[1] |= r["status"].startswith("ok")
    return [(d, ok) for d, ok in stations.values() if d is not None]


def _widest_wall_mm(part: str) -> float:
    """The widest the 3-D offset's wall measured in the section plane along one cell, mm."""
    recs = data.rows(DATA_DIR / "oml25_inner_sections.csv")
    return max(float(r["wall_max_mm"]) for r in recs if r["part"] == part and r["status"] == "ok")


def fig_offset_failures(out: Path) -> Path:
    W, LEFT, RIGHT, ROW = 780, 210, 755, 22
    rows_per_part = len(SOURCES)
    part_h = 30 + ROW * rows_per_part + 62
    H = 48 + 2 * part_h
    svg = Svg(
        W,
        H,
        "where each section source's inward offset succeeds or is refused, along the tail and "
        "nose cells",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    svg.text(
        (16, 24),
        f"Where the inward {WALL_MM:g} mm offset of each section succeeds (dot) or is refused "
        "(cross), U = 1",
        "ttl",
    )
    top = 48.0
    for part in ("tail", "nose"):
        svg.text((16, top + 12), f"{part.capitalize()} cell", "klbl")
        first = top + 30
        last = first + ROW * (rows_per_part - 1)
        chart = Axes(
            svg,
            (LEFT, first - 8, RIGHT - LEFT, last - first + 16),
            (NEAREST_MM, CELL_MM[part]),
            (0.0, 1.0),
            x_split=(SPLIT_MM, LOG_SHARE),
        )
        ticks = (0.001, 0.01, 0.1, *CELL_TICKS[part])
        chart.x_grid(ticks)
        chart.x_ticks(ticks, labeled=True)
        chart.x_title("distance from the forward end face, mm (log scale to 1 mm, then linear)", 36)
        y = first
        for source, kind, label in SOURCES:
            pts = _scans(part, source, kind)
            svg.text((16, y + 4), label, "lbl")
            svg.line((LEFT, y), (RIGHT, y), "axis")
            for d, ok in pts:
                if ok:
                    svg.marker((chart.x(d), y), "dot", "hteal", 2.2)
            for d, ok in pts:  # drawn last, so a refusal is never hidden under a success
                if not ok:
                    svg.marker((chart.x(d), y), "cross", "red", 4.0)
            y += ROW
        top += part_h
    return svg.save(out, "offset_failures.svg")


def fig_wall_normal_vs_plane(out: Path) -> Path:
    W, H = 760, 470
    svg = Svg(
        W,
        H,
        "the wall thickness along the surface normal against the thickness in the section plane",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    svg.text(
        (16, 24),
        f"One wall, two thicknesses: {WALL_MM:g} mm along the normal is {WALL_MM:g} / cos θ in "
        "the layer plane",
        "ttl",
    )
    px_per_mm = 180.0  # the wall is drawn exaggerated, at this many page units per mm
    base = np.array([190.0, 320.0])  # foot of the outer surface's line
    along = np.array([math.sin(LEAN_RAD), -math.cos(LEAN_RAD)])  # up the surface
    inward = np.array([math.cos(LEAN_RAD), math.sin(LEAN_RAD)])  # the inward normal
    length, wall = 290.0, WALL_MM * px_per_mm
    outer = (base, base + along * length)
    inner = (base + inward * wall, base + inward * wall + along * length)
    svg.polygon([outer[0], outer[1], inner[1], inner[0]], "face2")
    svg.line(*outer, "ink")
    svg.line(*inner, "ink")

    # The lean: the body axis's direction through the outer line's foot, and an arc to the surface.
    svg.line(base, base - (0, 130), "ghost")
    svg.text((base[0] - 12, base[1] - 70), "body axis", "lbl", "end")
    r = 64.0
    arc = [base + r * np.array([math.sin(t), -math.cos(t)]) for t in np.linspace(0, LEAN_RAD, 24)]
    svg.path(arc, "ink thin")
    mid = base + 1.25 * r * np.array([math.sin(LEAN_RAD / 2), -math.cos(LEAN_RAD / 2)])
    svg.text((mid[0] - 3, mid[1] + 4), "θ", "klbl", "middle")

    # A point on the outer surface, its foot along the normal and its foot in the layer plane.
    p = base + along * 160
    on_normal = p + inward * wall
    in_plane = np.array([p[0] + wall / math.cos(LEAN_RAD), p[1]])
    svg.line(p - (170, 0), in_plane + (16, 0), "ghost")
    svg.text((p[0] - 170, p[1] - 8), "layer (section) plane", "lbl")
    svg.line(p, on_normal, "teal")
    svg.line(p, in_plane, "red")
    svg.dot(on_normal, "hteal", 3.5)
    svg.dot(in_plane, "hred", 3.5)
    notes_x = max(in_plane[0], inner[1][0]) + 24
    svg.text((notes_x, in_plane[1] - 8), f"{WALL_MM:g} / cos θ in the layer plane", "gclbl")
    svg.notes(
        (notes_x, in_plane[1] + 18),
        (
            "measured on the 3-D offset:",
            f"tail, flanks at 35°: up to {_widest_wall_mm('tail'):.3f} mm",
            f"nose: up to {_widest_wall_mm('nose'):.3f} mm",
        ),
    )
    svg.notes(
        (on_normal[0] + 16, on_normal[1] + 22),
        (f"{WALL_MM:g} mm along the normal:", "a 3-D offset"),
        "plbl",
    )
    svg.text((outer[1][0] - 12, outer[1][1] + 4), "outer surface", "klbl", "end")
    svg.text((inner[0][0] + 14, inner[0][1] + 4), "inner surface", "klbl")
    normal_mm = WALL_MM * math.cos(LEAN_RAD)
    svg.notes(
        (16, H - 46),
        (
            f"The decided wall (cowl.md §6.2) is {WALL_MM:g} mm in the layer plane, so along the",
            f"normal it is {WALL_MM:g} · cos θ: {normal_mm:.2f} mm at 35°.",
            f"The wall is exaggerated: drawn at {px_per_mm:g} page units per mm.",
        ),
    )
    return svg.save(out, "wall_normal_vs_plane.svg")


FIGURES = (fig_offset_failures, fig_wall_normal_vs_plane)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of the inward offset's discussion into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
