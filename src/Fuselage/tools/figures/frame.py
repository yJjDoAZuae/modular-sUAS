"""Placing model coordinates on the page.

A figure's geometry is in model units -- meters, or a normalized unit such as a corner's radius
-- with y up. The page is in SVG user units with y down. Every figure used to write that
mapping as a closure of its own (`ox + q[0] * k, oy - q[1] * k`), some forty times over, and
every one is the same transform: a scale, an origin on the page, and the model point that sits
at that origin. `Frame` is that transform, once. `Oblique` and `Isometric` are the two
three-dimensional sketches the documents use.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

Point = Sequence[float] | np.ndarray


@dataclass(frozen=True)
class Frame:
    """A plane view: model point (`x0`, `y0`) at page point (`ox`, `oy`), `scale` page units
    per model unit, model y up the page.

    Call it with a point, `to(p)`, or with its coordinates, `to(x, y)`.
    """

    ox: float
    oy: float
    scale: float
    x0: float = 0.0
    y0: float = 0.0

    @classmethod
    def fitted(
        cls,
        window: tuple[float, float, float, float],
        width: float,
        left: float = 0.0,
        top: float = 0.0,
    ) -> Frame:
        """The frame that shows the model `window` = (x0, y0, x1, y1) `width` page units wide,
        its top-left corner at page (`left`, `top`); one scale for both axes, so a drawing of
        geometry is never stretched. Its page height is `height(window)`."""
        x0, _, x1, y1 = window
        return cls(left, top, width / (x1 - x0), x0, y1)

    def height(self, window: tuple[float, float, float, float]) -> float:
        """The page height of a model window at this frame's scale."""
        return (window[3] - window[1]) * self.scale

    def __call__(self, x: float | Point, y: float | None = None) -> tuple[float, float]:
        if y is None:
            p = np.asarray(x, dtype=float)
            xv, yv = float(p[0]), float(p[1])
        else:
            xv, yv = float(np.asarray(x)), float(y)
        return (self.ox + (xv - self.x0) * self.scale, self.oy - (yv - self.y0) * self.scale)

    def all(self, pts: Iterable[Point]) -> list[tuple[float, float]]:
        """Every point of a polyline, placed."""
        return [self(p) for p in pts]

    def length(self, d: float) -> float:
        """A model length as a page length."""
        return d * self.scale

    def model(self, px: float, py: float) -> tuple[float, float]:
        """The model point under a page point: the inverse, for placing a label by the page."""
        return (self.x0 + (px - self.ox) / self.scale, self.y0 - (py - self.oy) / self.scale)


@dataclass(frozen=True)
class Oblique:
    """A cabinet-style oblique sketch: x across, z up, y receding at `angle_rad` above the x
    axis and foreshortened by `depth`. Model origin at page point (`ox`, `oy`)."""

    ox: float
    oy: float
    scale: float
    depth: float = 0.42
    angle_rad: float = math.radians(35.0)

    def __call__(self, x: float, y: float, z: float) -> tuple[float, float]:
        ca, sa = self.depth * math.cos(self.angle_rad), self.depth * math.sin(self.angle_rad)
        return (self.ox + self.scale * (x - ca * y), self.oy - self.scale * (z - sa * y))


@dataclass(frozen=True)
class Isometric:
    """An isometric sketch: x and y at 30 degrees below the horizontal either side, z up.
    Model origin at page point (`ox`, `oy`)."""

    ox: float
    oy: float
    scale: float

    def __call__(self, x: float, y: float, z: float) -> tuple[float, float]:
        c = math.cos(math.radians(30.0))
        return (self.ox + self.scale * (x - y) * c, self.oy + self.scale * ((x + y) * 0.5 - z))
