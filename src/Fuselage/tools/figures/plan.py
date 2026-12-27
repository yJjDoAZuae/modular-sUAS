"""A plan view of a part on a page: the window, the page around it, and the outlines in it.

Several figure scripts draw sections of a built part -- outlines traced from the solid, or
computed from the parameter derivation -- as one plan view with a heading above and notes
below. Each used to size its own page and clip its own view; this module does it once.

The model window is in whatever unit the outlines are in (the bulkhead snapshots are in the
OpenSCAD path's millimeters); a `Frame` maps it onto the page at one scale for both axes, so
a tall thin region is drawn tall and thin.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from contextlib import AbstractContextManager

from .frame import Frame
from .geometry import arc_points
from .svg import Svg

#: A model-space rectangle, (x0, y0, x1, y1).
Window = tuple[float, float, float, float]
#: A label on a leader: its target in page units, its lines, and its text class.
Callout = tuple[Sequence[float], Sequence[str], str]

#: The heading's first baseline, the step between heading and note lines, and the gap between
#: the view and its notes, all in page units.
HEAD_TOP = 14.0
LINE_STEP = 15.0
FOOT_GAP = 12.0
#: Page units from the top of the page to the title's baseline.
TITLE_BASELINE = 16.0
#: Default side margins, in page units, wide enough for a column of labels on each side.
MARGIN = (110.0, 110.0)
#: Points round a full circle.
CIRCLE_POINTS = 180
#: The step between legend rows, and the gap between a view and a column of labels beside
#: it, in page units.
LEGEND_STEP = 17.0
LABEL_GAP = 14.0


def bbox(pts: Iterable[Sequence[float]]) -> Window:
    """The smallest window holding every point."""
    xs, ys = zip(*((p[0], p[1]) for p in pts), strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def sheet(
    window: Window,
    width: float,
    title: str,
    head: Sequence[str],
    foot: Sequence[str] = (),
    margin: tuple[float, float] = MARGIN,
    legend: Sequence[tuple[str, str, str]] = (),
) -> tuple[Svg, Frame]:
    """A page for one plan view of `window`: `head` lines above (the first is the heading),
    the view `width` page units wide between the side margins, then a `legend` of
    `(fill class, stroke class, caption)` rows and `foot` lines of notes under it. Returns the
    page and the frame that places the window on it."""
    left, right = margin
    top = HEAD_TOP + LINE_STEP * len(head)
    to = Frame.fitted(window, width, left, top)
    view_h = to.height(window)
    key_h = LEGEND_STEP * len(legend)
    svg = Svg(left + width + right, top + view_h + FOOT_GAP + key_h + LINE_STEP * len(foot), title)
    if head:
        svg.text((8, TITLE_BASELINE), head[0], "ttl")
        svg.notes((8, TITLE_BASELINE + LINE_STEP), head[1:], step=LINE_STEP)
    if legend:
        svg.legend((left, top + view_h + FOOT_GAP), legend, step=LEGEND_STEP)
    svg.notes((8, top + view_h + FOOT_GAP + key_h + 10), foot, step=LINE_STEP)
    return svg, to


def annotate(
    svg: Svg,
    to: Frame,
    window: Window,
    items: Iterable[Callout],
    gap: float = LABEL_GAP,
) -> None:
    """Label a view too crowded to label inside: each `(target, lines, class)` goes in a column
    on its target's side of the view, on a leader, so no leader crosses the drawing to reach
    the far margin. Give `target` in page units."""
    x0, _, x1, _ = window
    left, right = to.ox, to.ox + to.length(x1 - x0)
    middle = (left + right) / 2
    items = list(items)
    svg.column(left - gap, [i for i in items if i[0][0] < middle], "end")
    svg.column(right + gap, [i for i in items if i[0][0] >= middle], "start")


def view(svg: Svg, to: Frame, window: Window) -> AbstractContextManager[None]:
    """Clip what is drawn inside the `with` block to the view's window, so geometry larger
    than the window -- a ring round a hole, a wall running the part's length -- stops at its
    edge instead of running across the labels and off the page."""
    x0, _, x1, _ = window
    return svg.clip((to.ox, to.oy), to.length(x1 - x0), to.height(window))


def circle(
    to: Frame, center: Sequence[float], r: float, n: int = CIRCLE_POINTS
) -> list[tuple[float, float]]:
    """A full circle's outline, placed on the page."""
    return to.all(arc_points(center, r, 0.0, 2 * math.pi, n)[:-1])


def rect(to: Frame, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    """A model-space rectangle's outline, placed on the page."""
    return to.all([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def octant_copy(
    pts: Iterable[Sequence[float]], offset: float, swap: bool, sy: float, sx: float
) -> list[tuple[float, float]]:
    """One copy of an octant's outline, in the whole part's frame.

    A part with eightfold symmetry is built as one octant, translated to `(offset, offset)`
    and then doubled three times: about x = y, then about y = 0, then about x = 0. So the swap
    comes first and the two sign flips after it. Getting the order backwards puts the copies
    in the right places as a set and the wrong ones individually, which is why the
    `(swap, sy, sx)` patterns are read from the measured snapshot rather than re-derived.
    """
    out = []
    for p in pts:
        x, y = p[0] + offset, p[1] + offset
        if swap:
            x, y = y, x
        out.append((sx * x, sy * y))
    return out
