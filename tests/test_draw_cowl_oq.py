"""The values `draw_cowl_oq` draws, checked against the document and the geometry they quote.

The seed-spacing chart plots OQ-DES-CW31's table, so the table is read back from `cowl.md`; the
other figures compute what their captions state (the incline from the two thickness readings,
the crease gap, the inward distance of a smoother) and the tests pin those to the numbers the
document quotes.
"""

import math
import re
from pathlib import Path

import draw_cowl_oq as dc
import numpy as np
import pytest

DOC = Path(__file__).resolve().parents[1] / "doc" / "design" / "cowl.md"
ROW = re.compile(
    r"^\| ([\d.]+) \| ([\d.]+) mm \| (\d+) \| [\d.]+ mm \| \**([\d.]+) mm\** \|$", re.M
)


def test_seed_rows_are_the_documents_table():
    rows = [
        (float(u), float(length), int(n), float(e))
        for u, length, n, e in ROW.findall(DOC.read_text(encoding="utf-8"))
    ]
    assert tuple(rows) == dc.SEED_ROWS


def test_error_per_spacing_is_the_quoted_slope():
    assert dc.error_per_spacing() == pytest.approx(7.7e-4, abs=0.05e-4)
    assert dc.spacing_mm(176.0, 11) == pytest.approx(17.6)


def test_incline_follows_from_the_two_readings():
    """cowl.md quotes cos θ = 0.862, θ = 30.4°, and a 7.0 times larger true deficit."""
    theta = dc.incline_rad()
    assert math.degrees(theta) == pytest.approx(30.4, abs=0.05)
    deficit_ratio = (dc.WALL_MM - dc.NORMAL_MM) / (dc.WALL_MM - dc.IN_PLANE_MM)
    assert deficit_ratio == pytest.approx(7.0, abs=0.05)


def test_crease_gap_at_the_measured_angle():
    assert dc.crease_gap_mm(math.radians(dc.CREASE_DEG)) == pytest.approx(0.75, abs=0.005)
    assert math.degrees(math.asin(dc.DUCT_OFFSET_MM / dc.DUCT_R_MM)) == pytest.approx(
        28.1, abs=0.05
    )


def test_smoother_falls_inside_the_arc_by_about_h_squared_over_six_r():
    n = 48
    a = 2 * np.pi * np.arange(n) / n
    curve = dc.periodic_cubic(np.c_[np.cos(a), np.sin(a)])
    h = 2 * math.sin(math.pi / n)
    inward = 1 - np.hypot(curve[:, 0], curve[:, 1])
    assert inward.min() > 0
    assert inward.max() == pytest.approx(h**2 / 6, rel=0.02)
    assert dc.inward_mm(3) == pytest.approx(0.0035, abs=0.00005)
