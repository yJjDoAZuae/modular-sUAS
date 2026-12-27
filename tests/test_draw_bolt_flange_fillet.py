"""The bolt-flange fillet construction the OQ-DES-B14 figures draw, against `bulkhead.md`."""

import math

import draw_bolt_flange_fillet as dbf
import pytest

NOMINAL = dbf.geometry(2.0, "end_anchor", "0mm")
NEAR = dbf.geometry(1.5, "end_anchor", "0mm")


def test_the_nominal_case_has_a_clear_ray_angle():
    assert NOMINAL["bbf_dx"] == pytest.approx(1.100, abs=5e-4)
    assert math.degrees(NOMINAL["theta"]) == pytest.approx(4.798, abs=5e-4)


def test_the_near_case_brings_the_ray_within_a_degree_of_the_block_edge():
    assert NEAR["bbf_dx"] == pytest.approx(0.200, abs=5e-4)
    assert math.degrees(NEAR["theta"]) == pytest.approx(1.118, abs=5e-4)


def test_the_fillet_center_is_tangent_to_the_flange_face_and_the_boss_everywhere():
    """Both tangencies are algebraic identities, so the residual is rounding noise."""
    n, worst_flange, worst_boss = dbf.tangency_residuals()
    assert n == 88
    assert worst_flange < 1e-12
    assert worst_boss < 1e-12


def test_the_scan_counts_the_variants_near_the_singularity():
    rows = dbf.scan()
    assert len(rows) == 88
    assert sum(abs(dx) < 1.0 for dx, _ in rows) == 28
    assert sum(abs(dx) < 0.5 for dx, _ in rows) == 14
    assert [dx for dx, _ in rows] == sorted(dx for dx, _ in rows)


def test_the_quad_runs_from_the_fillet_center_to_the_bolt_center():
    q = dbf.quad(NEAR)
    assert q[0] == (NEAR["bbf_cx"], NEAR["bbf_cy"])
    assert q[-1] == (NEAR["bolt_c"], NEAR["bolt_c"])


def test_an_unknown_variant_is_refused():
    with pytest.raises(ValueError, match="no such variant"):
        dbf.geometry(9.0, "end_anchor", "0mm")
