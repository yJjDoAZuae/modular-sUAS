"""The values the crease figures compute, against the numbers `oml.md` quotes beside them.

OML93's panels are computed from the question's formulas on its worked example, so these tests
also check that every correction does what the question says: it makes the rate along the normal
continuous at each joint. OML94's crease is read from the loft as built.
"""

import math

import draw_oml_layout_creases as dc
import numpy as np
import pytest


def test_slew_worked_example():
    # h(1/3) = 16/81 of the slide l S cos(theta) sin(phi) = 100 sin 10° mm
    assert dc.h_weight(1 / 3) == pytest.approx(16 / 81)
    assert dc.slide_mm() == pytest.approx(3.43, abs=0.005)
    assert dc.slew_crease_deg() == pytest.approx(18.9, abs=0.05)
    half, r = dc.slew_half_side()
    assert half == pytest.approx(40.0)
    slope = float(dc.loft.bernstein_eval((len(r) - 1) * np.diff(r), 1.0))
    assert slope == pytest.approx(0.90, abs=0.005)


@pytest.mark.parametrize(
    ("alternative", "peak"),
    [("1", 0.47), ("2", 1.30), ("3", 0.53), ("4", 0.65), ("5", 0.35), ("6", 0.80)],
)
def test_slew_largest_movement(alternative, peak):
    assert dc.peak_mm(alternative) == pytest.approx(peak, abs=0.005)


@pytest.mark.parametrize("alternative", ["1", "2", "3", "4", "5"])
def test_slew_corrections_make_the_normal_rate_continuous(alternative):
    """The slide's normal part changes at -1/R per length on the corner and not at all on a side;
    each correction's own rate makes up that jump at both joints, and is zero at both joints."""
    half = 40.0
    radius = 10.0
    corner = math.pi / 2 * radius
    e = 1e-4
    for joint, side_first in ((half, True), (half + corner, False)):
        m = dc.slew_shape(alternative, np.array([joint - e, joint, joint + e]))
        assert abs(m[1]) < 1e-6
        before, after = (m[1] - m[0]) / e, (m[2] - m[1]) / e
        slide_before = 0.0 if side_first else -1 / radius
        slide_after = -1 / radius if side_first else 0.0
        assert before + slide_before == pytest.approx(after + slide_after, abs=2e-3)


def test_slew_as_built_turns_at_the_joint_and_corrections_do_not():
    n = 20001  # samples 0.003 mm apart, so the corner's own turn over a few is below 0.1°
    sigma = np.linspace(40.0 - 25, 40.0 + math.pi * 5 + 25, n)
    j = int(np.searchsorted(sigma, 40.0))  # the first sample past the joint

    def turn(pts: np.ndarray) -> float:
        a, b = pts[j - 1] - pts[j - 2], pts[j + 1] - pts[j]
        return math.degrees(math.acos(float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b))))

    assert turn(dc.slew_section_mm("as built", n)) == pytest.approx(dc.slew_crease_deg(), abs=0.1)
    for alt in ("1", "2"):
        assert turn(dc.slew_section_mm(alt, n)) < 0.1


def test_square_corner_lean_and_crease():
    assert dc.lean_deg() == pytest.approx(14.0, abs=0.05)
    assert dc.lean_deg(0.3) == pytest.approx(26.6, abs=0.05)
    pts = dc.square_crease_along()
    assert pts[0][1] == pytest.approx(14.0, abs=0.05)
    assert pts[-1][1] < 1e-3  # degrees: none at the round station
    assert max(c for _, c in dc.square_crease_along(0.5)) < 1e-4  # parallel sides: none


def test_square_corner_data_quoted():
    t = dc.lean_table()
    where = t["to keystone 0.499 (sides lean 0.06 deg)"]
    assert float(where["3, polynomial ratio, only where the sides lean"]["distance moved, mm"]) == (
        pytest.approx(0.193, abs=0.0005)
    )
    assert float(t["to parallel sides"]["3, polynomial ratio, only where the sides lean"][
        "distance moved, mm"]) == 0.0  # fmt: skip


def test_tip_pieces_and_rates():
    half, corner = dc.tip_pieces()
    assert math.degrees(half) == pytest.approx(35.7, abs=0.05)
    assert math.degrees(corner) == pytest.approx(18.7, abs=0.05)
    top = dc.TIP_SCALE_MM * math.sin(math.radians(dc.TIP_TOP_DEG))
    bottom = dc.TIP_SCALE_MM * math.sin(math.radians(dc.TIP_BOTTOM_DEG))
    assert (top, bottom) == (pytest.approx(36.1, abs=0.05), pytest.approx(12.5, abs=0.05))
    psis, rates = dc.tip_rate(None)
    mid = len(psis) // 2
    assert rates[mid - 1] == pytest.approx(bottom, abs=0.01)
    assert rates[mid] == pytest.approx(top, abs=0.01)


@pytest.mark.parametrize(
    ("share", "close"), [(0.5, False), (1.0, False), (0.0, False), (0.5, True)]
)
def test_tip_blends_are_continuous_and_keep_each_side(share, close):
    e = 1e-5
    up = dc.tip_up_mm
    above = (up(2 * e, share, close) - up(e, share, close)) / e
    below = (up(-e, share, close) - up(-2 * e, share, close)) / e
    assert above == pytest.approx(below, abs=1e-3)
    top = dc.TIP_SCALE_MM * math.sin(math.radians(dc.TIP_TOP_DEG))
    bottom = dc.TIP_SCALE_MM * math.sin(math.radians(dc.TIP_BOTTOM_DEG))
    assert up(math.pi / 2, share, close) == pytest.approx(top)
    assert up(-math.pi / 2, share, close) == pytest.approx(-bottom)


def test_tip_table_holds_every_drawn_body_and_the_folds_oml_md_quotes():
    t = dc.tip_table()
    for body, _ in dc.TIP_BODIES:
        for alt, *_ in dc.TIP_SERIES:
            assert alt in t[body]
    # oml.md: taking the change in the steeper quarter is the only alternative the loft builds on
    # every pointed body; the mean falling across the corner's piece folds beside every rounded
    # neighbor and builds beside the circle.
    steeper = "2, in the quarter beside the steeper side"
    mean = "1, mean, falling across the corner's piece"
    assert all(t[b][steeper]["the loft"] == "builds" for b, _ in dc.TIP_BODIES)
    for b, _ in dc.TIP_BODIES:
        assert t[b][mean]["the loft"] == ("builds" if "circle" in b else "refused: folds")
