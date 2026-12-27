"""The offset figures' data, against what `oml.md` says beside Figures 67 and 69."""

import math

import draw_oml_offset as do
import pytest

KERNEL_SOURCES = ("slice", "patch_plane", "slice_smoothed", "exact_smoothed")


def _scans(source):
    kind = next(k for s, k, _ in do.SOURCES if s == source)
    return {part: do._scans(part, source, kind) for part in do.CELL_MM}


@pytest.mark.parametrize("source", [s for s, _, _ in do.SOURCES])
def test_every_source_has_measurements_in_both_cells_within_their_length(source):
    for part, pts in _scans(source).items():
        assert pts, (source, part)
        assert all(0.0 <= d <= do.CELL_MM[part] + 1e-6 for d, _ in pts), (source, part)


def test_every_kernel_source_is_refused_somewhere_mostly_within_1_mm():
    refusals = []
    for source in KERNEL_SOURCES:
        refused = [d for pts in _scans(source).values() for d, ok in pts if not ok]
        assert refused, source
        refusals += refused
    near = sum(1 for d in refusals if d < do.SPLIT_MM)
    assert near > len(refusals) / 2


def test_eroding_point_by_point_is_refused_nowhere():
    for part, pts in _scans("pointwise").items():
        assert all(ok for _, ok in pts), part


def test_widest_in_plane_wall_is_the_documented_one():
    assert do._widest_wall_mm("tail") == pytest.approx(0.733, abs=5e-4)
    assert do._widest_wall_mm("nose") == pytest.approx(0.815, abs=5e-4)
    # The tail's 35 degree flanks: 0.6 / cos 35 degrees, which the widest reaches.
    assert do.WALL_MM / math.cos(do.LEAN_RAD) == pytest.approx(0.7325, abs=5e-4)
    assert do.WALL_MM * math.cos(do.LEAN_RAD) == pytest.approx(0.49, abs=5e-3)
