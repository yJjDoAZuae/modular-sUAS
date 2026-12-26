"""Tests for draw_oml_io.py: the figures of doc/design/oml.md sections 4 to 6.

These check what the captions say the figures show (`test_figure_scripts.py` checks that each
figure is written and matches the committed copy): that a copy about the component's own origin
lies twice its position from one about the model's, the two spacing rules, the edit curve's frame,
segment count and quarter points, and the equivalence check's sample counts.
"""

import draw_oml_io as di
import numpy as np
from figures import geometry


def test_copy_about_own_origin_is_moved_by_twice_the_position():
    body = di.body_outline(di.COPY_X_M)
    moved = di.copied(body, di.COPY_X_M) - di.copied(body, 0.0)
    assert np.allclose(moved, [2 * di.COPY_X_M, 0.0])


def test_mid_span_spacing_crowds_the_middle_and_even_does_not():
    for n in di.SPACING_COUNTS:
        mid, even = di.mid_span_spacing(n), di.even_spacing(n)
        assert np.allclose(mid + mid[::-1], 1.0) and np.allclose(even + even[::-1], 1.0)
        assert np.all(np.diff(mid) > 0)
        # Closer together in the middle than at the ends, unlike even spacing.
        assert np.diff(mid)[len(mid) // 2 - 1] < np.diff(np.concatenate([[0], mid]))[0]
    assert np.allclose(di.mid_span_spacing(1), [0.5])


def test_edit_curve_frame_matches_its_labels():
    knots, t, poles = di.edit_curve()
    assert len(poles) == 3 * len(knots) == 3 * 48
    quarter = np.isclose(t, np.round(t), atol=1e-12)
    assert sorted(np.round(t[quarter]).astype(int)) == [0, 1, 2, 3]
    # The frame: 80 mm high about the center, 100 mm wide at the center's height.
    assert np.isclose(knots[:, 1].max() - knots[:, 1].min(), 0.08)
    assert np.isclose(knots[0, 0] - knots[t == 2.0][0, 0], 0.1)
    # Every quarter point is one of the section's piece joints, at the sides' middles.
    joints = geometry.section_joints(di.sc.rounded_rectangle(di.KEYSTONE_SECTION, "s"))
    for q in knots[quarter]:
        assert np.min(np.linalg.norm(joints - q, axis=1)) < 1e-9


def test_check_grid_leaves_out_the_band_beside_each_station():
    u, v = di.between_grid((0.0, 0.5, 1.0))
    assert len(v) == di.GRID_AROUND == 64
    assert len(u) == di.GRID_ALONG - 3
    assert np.all(np.abs(u - 0.5) > di.STATION_BAND)
    # Three rounds of 9 by 9 from each of the five largest values: 1215 more points.
    assert di.SEARCH_STARTS * di.SEARCH_POINTS**2 * 3 == 1215
