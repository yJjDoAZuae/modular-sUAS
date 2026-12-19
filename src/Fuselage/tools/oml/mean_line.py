"""The NACA mean lines that camber an airfoil (oml.md section 3.10), from the reports' equations
(Abbott and von Doenhoff, Theory of Wing Sections, 1959, chapter 6).

A mean line is two polynomials in x, the distance behind the leading edge over the chord, that meet
at one place. The 4-digit line's second derivative steps there and the 5-digit line's third does. The
airfoil's thickness is laid perpendicular to the line, so the surfaces turn with it: the first step
makes a small corner in each where the thickness is not level, and the second a step in its
curvature.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.polynomial import Polynomial
from numpy.typing import NDArray

Vec = NDArray[np.float64]
#: A line's height and its first three derivatives at a run of x.
Heights = tuple[Vec, Vec, Vec, Vec]

#: The steps of a search by halving, past what a double can tell apart.
HALVINGS = 60


@dataclass(frozen=True, slots=True)
class MeanLine:
    """Two polynomials in x, meeting at `joint`. `order` is the first derivative that differs
    there."""

    ahead: Polynomial
    behind: Polynomial
    joint: float
    order: int

    def step(self) -> float:
        """How far the derivative of `order` steps at the joint."""
        before, after = (p.deriv(self.order)(self.joint) for p in (self.ahead, self.behind))
        return float(after - before)


def heights(line: Polynomial, x: Vec) -> Heights:
    y, y1, y2, y3 = (np.asarray(line.deriv(k)(x)) if k else line(x) for k in range(4))
    return y, y1, y2, y3


def four_digit(camber: float, position: float) -> MeanLine:
    """The 4-digit line: a parabola on each side of its highest point, `camber` at `position`."""
    m = position
    rise = Polynomial([0.0, 2.0 * m, -1.0])
    fall = Polynomial([1.0 - 2.0 * m, 2.0 * m, -1.0])
    return MeanLine(rise * (camber / m**2), fall * (camber / (1.0 - m) ** 2), m, 2)


def five_digit_joint(position: float) -> float:
    """Where a 5-digit line becomes straight, the reports' m, for its highest point at `position`:
    the root of m (1 - sqrt(m / 3)) = position that the reports' table rounds."""
    low, high = 0.0, 1.0
    for _ in range(HALVINGS):
        m = (low + high) / 2.0
        low, high = (m, high) if m * (1.0 - math.sqrt(m / 3.0)) < position else (low, m)
    return (low + high) / 2.0


def five_digit(lift: float, position: float) -> MeanLine:
    """The 5-digit line, not reflexed, for a design lift coefficient `lift`: a cubic as far as m,
    whose curvature falls evenly to 0 there, and a straight line behind."""
    m = five_digit_joint(position)
    root = math.sqrt(m * (1.0 - m))
    q = (3.0 * m - 7.0 * m**2 + 8.0 * m**3 - 4.0 * m**4) / root
    q -= 1.5 * (1.0 - 2.0 * m) * (math.pi / 2.0 - math.asin(1.0 - 2.0 * m))
    k1 = 6.0 * lift / q
    cubic = Polynomial([0.0, m**2 * (3.0 - m), -3.0 * m, 1.0])
    line = Polynomial([m**3, -(m**3)])
    return MeanLine(cubic * (k1 / 6.0), line * (k1 / 6.0), m, 3)
