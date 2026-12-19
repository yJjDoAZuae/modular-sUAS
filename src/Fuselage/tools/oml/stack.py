"""Where a stack's sections, or a fuselage's turned ones, carry its loft (oml.md section 3.11;
IP-OML-57, IP-OML-59).

A stack is lofted as if its sections stood along one straight axis, each as far from the one before
as their centers are apart, and a fuselage as if none of its stations were turned. Each span is then
moved into place: of the six rows of control
points a span has along the body, the three at a station are a point of its section and that
station's own directions and curvatures, so they go where the station goes. A rigid motion keeps
points, vectors and weights, so the patches stay exact.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from oml import definition as od
from oml import loft
from oml import placement as pl

#: The rows of a span's patch, along the body, that belong to its first station.
ROWS_OF_A_STATION = 3


def placed(segment: od.Segment, patches: list[loft.Patch]) -> list[loft.Patch]:
    """A loft's patches, or its end caps', where the segment's stations put them."""
    if not segment.moved:
        return patches
    at = loft.station_places(segment)
    last = len(at) - 1
    out = []
    for patch in patches:
        # A cap is at one station, whatever its rows; a span's far three rows are the next one's.
        near, far = patch.span, min(patch.span + 1, last)
        cap = patch.poles.shape[0] != 2 * ROWS_OF_A_STATION or near == last
        rows = [near if cap or k < ROWS_OF_A_STATION else far for k in range(len(patch.poles))]
        poles = [pl.carried(at[k], row) for k, row in zip(rows, patch.poles, strict=True)]
        out.append(replace(patch, poles=np.array(poles)))
    return out
