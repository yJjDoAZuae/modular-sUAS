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

import numpy as np
from numpy.typing import NDArray

from oml import definition as od

Matrix = NDArray[np.float64]
Vector = NDArray[np.float64]

#: The body axis, along which a fuselage's stations and OpenVSP's rotation center lie.
X_AXIS = np.array((1.0, 0.0, 0.0))

#: The placement that leaves a segment where it is.
IDENTITY: tuple[Matrix, Vector] = (np.eye(3), np.zeros(3))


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


def is_identity(m: tuple[Matrix, Vector]) -> bool:
    """Whether the placement leaves a segment exactly where it is."""
    r, t = m
    return bool(np.array_equal(r, np.eye(3)) and not np.any(t))
