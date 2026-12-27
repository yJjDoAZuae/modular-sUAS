"""Sampling the shapes figures draw, in model units.

A figure draws geometry as polylines, so every shape it shows has to be sampled into points.
These are the samplers more than one figure needs. They take the real construction objects
where one exists -- a section from `oml.sections` is sampled through its own segments' `point`,
so a figure shows what the construction evaluates -- and plain arrays otherwise.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from math import comb
from typing import Protocol

import numpy as np


class Segment(Protocol):
    """A piece of a section outline: a line or an arc, parameterized from 0 to 1."""

    def point(self, f: float) -> Sequence[float]: ...


class Outline(Protocol):
    """A section outline: its pieces in order around it."""

    @property
    def segments(self) -> Sequence[Segment]: ...


def bezier_points(poles: np.ndarray, t: np.ndarray) -> np.ndarray:
    """A polynomial Bezier span's points at each parameter in `t`, by the Bernstein basis."""
    deg = len(poles) - 1
    basis = np.column_stack([comb(deg, i) * t**i * (1 - t) ** (deg - i) for i in range(deg + 1)])
    return basis @ np.asarray(poles, float)


def bezier_derivative(poles: np.ndarray) -> np.ndarray:
    """The poles of a Bezier span's derivative: a span one degree lower."""
    poles = np.asarray(poles, float)
    return (len(poles) - 1) * (poles[1:] - poles[:-1])


def bezier_tangent(poles: np.ndarray, t: float) -> np.ndarray:
    """The unit tangent of a Bezier span at `t`, in the direction of rising parameter."""
    d = bezier_points(bezier_derivative(poles), np.array([t]))[0]
    return d / np.linalg.norm(d)


def bezier_split(poles: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray]:
    """The two spans a Bezier span divides into at `t`, by de Casteljau's construction: the
    pieces trace exactly the curve's two parts, which is how a trimmed curve is drawn."""
    rows = [np.asarray(poles, float)]
    while len(rows[-1]) > 1:
        r = rows[-1]
        rows.append((1 - t) * r[:-1] + t * r[1:])
    return np.array([r[0] for r in rows]), np.array([r[-1] for r in reversed(rows)])


_GAUSS_T, _GAUSS_W = np.polynomial.legendre.leggauss(40)


def bezier_length(poles: np.ndarray, t0: float = 0.0, t1: float = 1.0) -> float:
    """The arc length of a Bezier span between two parameters, by 40-point Gauss-Legendre
    quadrature, which is exact to rounding for the low-degree spans figures draw."""
    t = t0 + (t1 - t0) * (_GAUSS_T + 1) / 2
    speed = np.linalg.norm(bezier_points(bezier_derivative(poles), t), axis=1)
    return float((t1 - t0) / 2 * np.sum(_GAUSS_W * speed))


def bezier_curvature(poles: np.ndarray, t: np.ndarray) -> np.ndarray:
    """The signed curvature of a planar Bezier span at each parameter: positive turning left."""
    d1_poles = bezier_derivative(poles)
    d1 = bezier_points(d1_poles, t)
    d2 = bezier_points(bezier_derivative(d1_poles), t)
    return (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.linalg.norm(d1, axis=1) ** 3


def cubic_chain_points(poles: np.ndarray, per: int = 12, closed: bool = True) -> np.ndarray:
    """Points along a chain of cubic Bezier spans that share end poles: poles 0 to 3 are the
    first span, 3 to 6 the second, and so on; `closed` takes the last span back to pole 0.
    Each span contributes `per` points, its end included."""
    poles = np.asarray(poles, float)
    spans = len(poles) // 3 if closed else (len(poles) - 1) // 3
    t = np.linspace(0.0, 1.0, per)
    out = []
    for k in range(spans):
        span = [poles[(3 * k + i) % len(poles)] for i in range(4)]
        out.append(bezier_points(np.array(span), t))
    return np.vstack(out)


def section_points(section: Outline, per: int = 40, endpoint: bool = False) -> np.ndarray:
    """Points around a section, `per` to a segment, evaluated by each segment itself.

    Without `endpoint` each segment gives its start and not its end, which the next segment
    starts at, so a closed outline has no repeated point. A point section (one with a true
    `is_point`) is its single point at the origin.
    """
    if getattr(section, "is_point", False):
        return np.zeros((1, 2))
    f = np.linspace(0.0, 1.0, per, endpoint=endpoint)
    return np.array([seg.point(float(u)) for seg in section.segments for u in f])


def section_joints(section: Outline) -> np.ndarray:
    """The section's joints: the start of every segment, where one line or arc meets the last."""
    return np.array([seg.point(0.0) for seg in section.segments])


def rounded_rectangle(
    half_w: float, half_h: float, radius: float, n: int = 24
) -> list[tuple[float, float]]:
    """A rectangle centered on the origin with every corner a quarter circle of `radius`,
    counterclockwise from the right side's top; `n` + 1 points to a corner."""
    pts = []
    for q, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        cx, cy = sx * (half_w - radius), sy * (half_h - radius)
        for k in range(n + 1):
            a = math.pi / 2 * (q + k / n)
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def arc_points(
    center: Sequence[float], radius: float, a0_rad: float, a1_rad: float, n: int = 32
) -> np.ndarray:
    """`n` + 1 points along a circular arc from angle `a0_rad` to `a1_rad`."""
    a = np.linspace(a0_rad, a1_rad, n + 1)
    return np.column_stack([center[0] + radius * np.cos(a), center[1] + radius * np.sin(a)])


def unit_normals(pts: np.ndarray, closed: bool = False) -> np.ndarray:
    """Each point's unit normal, to the left of travel, from the central difference of its
    neighbors (one-sided at the ends of an open polyline)."""
    pts = np.asarray(pts, float)
    d = np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0) if closed else np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    return np.column_stack([-d[:, 1], d[:, 0]])


def offset(pts: np.ndarray, distance: float, closed: bool = False) -> np.ndarray:
    """The polyline moved `distance` along its left normals: a drawn offset, not an exact one,
    for showing where a wall's other face lies."""
    return np.asarray(pts, float) + distance * unit_normals(pts, closed)


def point_in_polygon(x: float, y: float, polygon: Sequence[Sequence[float]]) -> bool:
    """Whether (x, y) is inside a closed polygon, by the even-odd rule: a ray to the right
    crosses its edges an odd number of times."""
    inside = False
    for i in range(len(polygon)):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % len(polygon)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def raster_runs(
    inside: Callable[[float, float], bool],
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    rows: int,
    cols: int,
) -> list[tuple[float, float, float, float]]:
    """The area where `inside(x, y)` holds, as horizontal runs (x_start, x_end, y_low, y_high):
    a `rows` by `cols` grid sampled at cell centers, each row's consecutive inside cells merged.

    A figure that fills a solid this way draws the solid's own boolean definition, so it cannot
    disagree with it the way an outline traced by hand can.
    """
    (x0, x1), (y0, y1) = x_range, y_range
    dx, dy = (x1 - x0) / cols, (y1 - y0) / rows
    runs = []
    for j in range(rows):
        ya = y0 + j * dy
        yc = ya + dy / 2
        start = None
        for i in range(cols + 1):
            on = i < cols and inside(x0 + (i + 0.5) * dx, yc)
            if on and start is None:
                start = x0 + i * dx
            elif not on and start is not None:
                runs.append((start, x0 + i * dx, ya, ya + dy))
                start = None
    return runs
