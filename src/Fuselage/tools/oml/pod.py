"""OpenVSP's pod (oml.md section 3.11): its outline, exactly as OpenVSP defines it.

OpenVSP 3.50.5's `PodGeom.cpp` draws the outline in the plane through the axis as two cubic Bezier
spans from the nose at the origin to the tail at the length L, with the largest radius
r = L / fineness at the middle, and revolves it about the x axis. Each control point is a fraction
of L along the axis and a fraction of r out from it; this module holds those fractions and nothing
else, so the pod is OpenVSP's own and not a fit to it.
"""

from __future__ import annotations

import numpy as np

from oml import definition as od

#: The control points of the outline's two spans as (fraction of the length, fraction of the
#: largest radius), from `PodGeom.cpp`: the nose span, then the tail span, sharing the middle.
NOSE_SPAN = ((0.0, 0.0), (0.05, 0.95), (0.2, 1.0), (0.5, 1.0))
TAIL_SPAN = ((0.5, 1.0), (0.6, 1.0), (0.95, 0.3), (1.0, 0.0))


def radius_m(pod: od.Pod) -> float:
    """The pod's largest radius: OpenVSP's fineness ratio is the length over it."""
    return pod.length_m / pod.fineness_ratio


def outline_m(pod: od.Pod) -> list[np.ndarray]:
    """The outline's two spans, each its four control points as rows (x, radius), in m."""
    scale = np.array([pod.length_m, radius_m(pod)])
    return [np.array(span) * scale for span in (NOSE_SPAN, TAIL_SPAN)]
