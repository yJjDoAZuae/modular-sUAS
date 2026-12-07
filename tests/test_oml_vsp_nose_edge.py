"""Tests for oml_station_study.vsp_nose_edge: that the nose's ridge is an edge (OQ-DES-OML2).

OpenVSP's own two curves, joined exactly at equal t as a ruled loft, turn abruptly at the square's
corner junction and nowhere else; inside every piece no section curves more tightly than the
square's corner. Pinned without OpenVSP, from the replica that matched its surface.
"""

import math

import numpy as np
import pytest
import vsp_loft_replica as rp
from oml_station_study import vsp_nose_edge as ve


@pytest.mark.parametrize(("s", "edge_deg"), [(0.3, 1.979), (0.5, 2.085)])
def test_oml_vsp_nose_edge_replica_turns_at_the_corner_junction(s, edge_deg):
    turn, t = ve.replica_edges(s)
    assert math.degrees(turn) == pytest.approx(edge_deg, abs=2e-3)
    assert t % 1 == pytest.approx(0.4, abs=1e-12)


def test_oml_vsp_nose_edge_replica_has_no_ridge_inside_pieces():
    rect = rp.rounded_rectangle(ve.SQUARE_SIDE_M, ve.SQUARE_SIDE_M, ve.SQUARE_CORNER_M, True)
    shift = np.array([ve.SQUARE_SIDE_M / 2, 0.0])
    juncs = sorted(set(rect.junctions()) | set(np.arange(0.0, 4.01, 0.25)))
    s, h, worst = 0.5, 1e-6, 0.0
    for t0, t1 in zip(juncs[:-1], juncs[1:], strict=True):
        for t in np.linspace(t0, t1, 60)[1:-1]:
            p = [
                (1 - s) * rp.circle_point(ve.CIRCLE_RADIUS_M, t + d)
                + s * (rect.point(t + d) - shift)
                for d in (-h, 0.0, h)
            ]
            d1, d2 = (p[2] - p[0]) / (2 * h), (p[2] - 2 * p[1] + p[0]) / h**2
            worst = max(worst, abs(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) ** 3)
    assert worst < 1 / ve.SQUARE_CORNER_M
