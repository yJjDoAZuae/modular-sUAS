"""An x-y plot area: linear or logarithmic axes, ticks, grid lines, series and end labels.

The documents' charts follow one form: one y axis, recessive gray axes and grid, series drawn
as lines with a second encoding (a marker shape or a dash) and named by a label at the line's
end rather than by a legend. Three scripts each wrote that form for themselves, with a
logarithmic variant in one; `Axes` is the one copy. The defaults below are the spacing those
figures used, so a chart drawn with them matches the rest.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from figures.svg import Svg

#: A tick mark's length, in page units.
TICK = 5.0
#: The gaps from an axis to its tick labels and its title, in label sizes: a page set in
#: larger labels needs proportionally more room, or the first x tick label and the lowest y
#: tick label collide at the corner. At the default size they are 19, 8, 40 and 14 page units.
X_LABEL_GAP = 1.9
Y_LABEL_GAP = 0.8
X_TITLE_GAP = 4.0
Y_TITLE_GAP = 1.4


_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def power_label(value: float) -> str:
    """A tick label for a power of ten on a logarithmic axis, "10⁻⁶"; other values as `g`."""
    exponent = math.log10(value) if value > 0 else math.nan
    if math.isfinite(exponent) and abs(exponent - round(exponent)) < 1e-9:
        return "10" + str(round(exponent)).translate(_SUPERSCRIPT)
    return f"{value:g}"


def nice_step(limit: float, count: float = 2.0) -> float:
    """A round tick spacing -- 1, 2, 2.5 or 5 times a power of ten -- that puts about `count`
    ticks between zero and `limit`."""
    raw = limit / count
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


@dataclass(frozen=True)
class Scale:
    """One axis: model range `lo` to `hi` onto page range `p0` to `p1`, optionally log10.

    With `split`, the axis is logarithmic from `lo` to `split` over the first `split_share` of
    the page range and linear from `split` to `hi` over the rest. That shows what happens close
    to an end face and along the whole length on one axis. Values at or below zero are drawn at
    `lo`, since a logarithmic axis has no place for them.
    """

    lo: float
    hi: float
    p0: float
    p1: float
    log: bool = False
    split: float | None = None
    split_share: float = 0.5

    def __call__(self, v: float) -> float:
        if self.split is not None:
            v = max(v, self.lo)
            if v < self.split:
                f = self.split_share * _log_fraction(v, self.lo, self.split)
            else:
                f = self.split_share + (1 - self.split_share) * (v - self.split) / (
                    self.hi - self.split
                )
        elif self.log:
            f = _log_fraction(v, self.lo, self.hi)
        else:
            f = (v - self.lo) / (self.hi - self.lo)
        return self.p0 + f * (self.p1 - self.p0)


def _log_fraction(v: float, lo: float, hi: float) -> float:
    return (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))


class Axes:
    """A plot area in `box` = (left, top, width, height), page units, showing `x_range` by
    `y_range` in model units."""

    def __init__(
        self,
        svg: Svg,
        box: tuple[float, float, float, float],
        x_range: tuple[float, float],
        y_range: tuple[float, float],
        *,
        x_log: bool = False,
        y_log: bool = False,
        x_split: tuple[float, float] | None = None,
    ) -> None:
        """`x_split` = (value, share) makes the x axis logarithmic up to `value`, over that
        share of the width, and linear after it (`Scale`)."""
        self.svg = svg
        self.left, self.top, self.width, self.height = box
        split, share = x_split if x_split is not None else (None, 0.5)
        self.x = Scale(
            x_range[0], x_range[1], self.left, self.left + self.width, x_log, split, share
        )
        self.y = Scale(y_range[0], y_range[1], self.top + self.height, self.top, y_log)

    @property
    def bottom(self) -> float:
        return self.top + self.height

    @property
    def right(self) -> float:
        return self.left + self.width

    def at(self, x: float, y: float) -> tuple[float, float]:
        """The page point of model point (x, y)."""
        return (self.x(x), self.y(y))

    # ------------------------------------------------------------------ frame, ticks and grid
    def frame(self, left: bool = True) -> None:
        """The x axis along the bottom and, unless `left` is False, the y axis up the left."""
        self.svg.line((self.left, self.bottom), (self.right, self.bottom), "axis")
        if left:
            self.svg.line((self.left, self.bottom), (self.left, self.top), "axis")

    def x_ticks(
        self,
        ticks: Iterable[float],
        fmt: Callable[[float], str] = "{:g}".format,
        gap: float | None = None,
        labeled: bool = True,
    ) -> None:
        """Tick marks below the x axis, each labeled underneath unless `labeled` is False;
        `gap` defaults to X_LABEL_GAP label sizes."""
        gap = X_LABEL_GAP * self.svg.label_px if gap is None else gap
        for t in ticks:
            px = self.x(t)
            self.svg.line((px, self.bottom), (px, self.bottom + TICK), "axis")
            if labeled:
                self.svg.text((px, self.bottom + gap), fmt(t), "lbl", "middle")

    def y_ticks(
        self,
        ticks: Iterable[float],
        fmt: Callable[[float], str] = "{:g}".format,
        gap: float | None = None,
        grid: bool = False,
        grid_cls: str = "rule",
    ) -> None:
        """Tick marks left of the y axis, labeled to their left; with `grid`, a line across the
        plot at each (dotted, unless `grid_cls` says otherwise) instead of a tick mark; `gap`
        defaults to Y_LABEL_GAP label sizes."""
        gap = Y_LABEL_GAP * self.svg.label_px if gap is None else gap
        for t in ticks:
            py = self.y(t)
            if grid:
                self.svg.line((self.left, py), (self.right, py), grid_cls)
            else:
                self.svg.line((self.left - TICK, py), (self.left, py), "axis")
            self.svg.text((self.left - gap, py + 0.4 * self.svg.label_px), fmt(t), "lbl", "end")

    def x_grid(self, ticks: Iterable[float], cls: str = "rule") -> None:
        """A line up the plot at each x, unlabeled; label them with `x_ticks` or by hand."""
        for t in ticks:
            self.svg.line((self.x(t), self.bottom), (self.x(t), self.top), cls)

    def x_title(self, s: str, gap: float | None = None) -> None:
        """The x axis's name, centered under it, X_TITLE_GAP label sizes down by default."""
        gap = X_TITLE_GAP * self.svg.label_px if gap is None else gap
        self.svg.text((self.left + self.width / 2, self.bottom + gap), s, "lbl", "middle")

    def y_title(self, s: str, gap: float | None = None) -> None:
        """The y axis's name, above its top end, read horizontally, Y_TITLE_GAP label sizes up
        by default."""
        gap = Y_TITLE_GAP * self.svg.label_px if gap is None else gap
        self.svg.text((self.left, self.top - gap), s, "lbl")

    def axes(
        self,
        x_ticks: Iterable[float],
        y_ticks: Iterable[float],
        x_title: str,
        y_title: str,
        *,
        grid: bool = False,
        x_fmt: Callable[[float], str] = "{:g}".format,
        y_fmt: Callable[[float], str] = "{:g}".format,
    ) -> None:
        """The whole frame in the house form. Plain: both axes with ticks. With `grid`: a dotted
        rule across the plot at each y tick and no y axis line, for a logarithmic scale whose
        decades the reader reads across to. `power_label` writes a decade as "10⁻⁶"."""
        if grid:
            self.y_ticks(y_ticks, y_fmt, grid=True)
            self.x_ticks(x_ticks, x_fmt)
            self.frame(left=False)
        else:
            self.frame()
            self.x_ticks(x_ticks, x_fmt)
            self.y_ticks(y_ticks, y_fmt)
        self.x_title(x_title)
        self.y_title(y_title)

    # ------------------------------------------------------------------ data
    def series(self, xs: Iterable[float], ys: Iterable[float], cls: str) -> None:
        """A line through the points, broken at any NaN y."""
        self.svg.runs([self.at(x, y) for x, y in zip(xs, ys, strict=True)], cls)

    def line(self, a: tuple[float, float], b: tuple[float, float], cls: str) -> None:
        """A straight line between two model points, such as a reference level."""
        self.svg.line(self.at(*a), self.at(*b), cls)

    def level(self, y: float, cls: str) -> None:
        """A horizontal reference line across the whole plot at model `y`."""
        self.svg.line((self.left, self.y(y)), (self.right, self.y(y)), cls)

    def markers(
        self, xs: Sequence[float], ys: Sequence[float], shape: str, cls: str, size: float = 4.0
    ) -> None:
        """A marker at each point; `shape` as `Svg.marker`, `size` its half width."""
        for x, y in zip(xs, ys, strict=True):
            self.svg.marker(self.at(x, y), shape, cls, size)

    def end_label(
        self, x: float, y: float, s: str, cls: str = "klbl", dx: float = 10.0, dy: float = 4.0
    ) -> None:
        """A series' name beside its last point, in place of a legend entry."""
        px, py = self.at(x, y)
        self.svg.text((px + dx, py + dy), s, cls)
