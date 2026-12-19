"""Where each segment sits in the model: its location and rotation, composed up its chain of
parents (oml.md section 2.1, OQ-DES-OML64).

A point p of a segment, in its own frame, goes to l + Rx Ry Rz p: turned about the segment's origin
about the fixed z axis, then y, then x, then moved by the location l. That is OpenVSP's placement of
a component with its `Origin` at 0 (measured exact, oml64_placement.csv). A segment with a parent is
then placed by the parent's placement, and so on up the chain. Everything here is SI: meters and
radians.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from oml import definition as od

Matrix = NDArray[np.float64]
Vector = NDArray[np.float64]
#: A rotation and the translation that follows it.
Placement = tuple[Matrix, Vector]

#: The body axis, along which a fuselage's stations and OpenVSP's rotation center lie.
X_AXIS = np.array((1.0, 0.0, 0.0))

#: The placement that leaves a segment where it is.
IDENTITY: tuple[Matrix, Vector] = (np.eye(3), np.zeros(3))
#: Below this cosine of the angle about y, the turns about x and z are about one line.
SAME_LINE = 1e-12


def _axis_rotation(axis: int, angle_rad: float) -> Matrix:
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    i, j = ((1, 2), (2, 0), (0, 1))[axis]
    r = np.eye(3)
    r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
    return r


def rotation_matrix(rotation_rad: Sequence[float]) -> Matrix:
    """The rotation of angles (about x, about y, about z), applied about z first, then y, then x
    of the fixed axes, as OpenVSP applies `Z_Rel_Rotation`, `Y_Rel_Rotation`, `X_Rel_Rotation`."""
    rx, ry, rz = rotation_rad
    return _axis_rotation(0, rx) @ _axis_rotation(1, ry) @ _axis_rotation(2, rz)


def rotation_angles(r: Matrix) -> tuple[float, float, float]:
    """The angles about x, y and z whose `rotation_matrix` is `r`: the one about y within a quarter
    turn, and where it is a quarter turn exactly, so that the other two turn about one line, all of
    their turn about x."""
    across = math.hypot(r[0, 0], r[0, 1])
    ry = math.atan2(r[0, 2], across)
    if across <= SAME_LINE:
        return math.atan2(r[2, 1], r[1, 1]), ry, 0.0
    return math.atan2(-r[1, 2], r[2, 2]), ry, math.atan2(-r[0, 1], r[0, 0])


def inverse(m: tuple[Matrix, Vector]) -> tuple[Matrix, Vector]:
    """The placement that undoes `m`."""
    r, t = m
    return r.T, -r.T @ t


def stations(segment: od.Segment) -> list[tuple[Matrix, Vector]]:
    """Where each of a segment's sections sits in its frame (oml.md section 3.11). A fuselage's is
    moved to its center and then turned about x, y and z in its own frame, M_i = T(c_i) Rx Ry Rz;
    a stack's is so moved from the one before by its offset, M_i = M_(i-1) T(delta) Rx Ry Rz, the
    first at the origin."""
    if segment.stack is None:
        return [
            (rotation_matrix(st.rotation_rad), np.array([st.x_m, st.y_m, st.z_m]))
            for st in segment.stations
        ]
    out = [IDENTITY]
    for st in segment.stations[1:]:
        out.append(compose(out[-1], step(st.delta_m, st.rotation_rad)))
    return out


def step(delta_m: Sequence[float] | None, rotation_rad: Sequence[float]) -> tuple[Matrix, Vector]:
    """One section of a stack's place in the frame of the section before it."""
    if delta_m is None:
        raise ValueError("a station without an offset is not a stack's")
    return rotation_matrix(rotation_rad), np.array(delta_m, dtype=float)


def own(segment: od.Segment) -> tuple[Matrix, Vector]:
    """The segment's own placement in its parent's frame, or the model's without a parent."""
    return rotation_matrix(segment.rotation_rad), np.array(segment.location_m, dtype=float)


def compose(outer: tuple[Matrix, Vector], inner: tuple[Matrix, Vector]) -> tuple[Matrix, Vector]:
    """The placement `inner`, then `outer`: p -> l_o + R_o (l_i + R_i p)."""
    ro, lo = outer
    ri, li = inner
    return ro @ ri, lo + ro @ li


def placement(definition: od.Definition, segment: od.Segment) -> tuple[Matrix, Vector]:
    """Where the segment sits in the model: its own placement, then each parent's in turn. The
    reader has refused a parent that is not a segment of the definition and a chain that loops."""
    by_name = {sg.name: sg for sg in definition.segments}
    out = own(segment)
    parent = segment.parent
    while parent is not None:
        above = by_name[parent]
        out = compose(own(above), out)
        parent = above.parent
    return out


def carried(m: Placement, points: NDArray[np.float64]) -> NDArray[np.float64]:
    """Points, one a row, moved by the placement."""
    r, t = m
    return points @ r.T + t


def is_identity(m: tuple[Matrix, Vector]) -> bool:
    """Whether the placement leaves a segment exactly where it is."""
    r, t = m
    return bool(np.array_equal(r, np.eye(3)) and not np.any(t))
