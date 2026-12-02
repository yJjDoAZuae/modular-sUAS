"""Tests for oml_station_study: the export study behind OQ-DES-OML12 (doc/design/oml.md).

The target and the layouts are pure and tested directly. The OpenVSP half is exercised for real,
as test_oml_export does: OpenVSP is installed on this machine and `oml_export.import_vsp` finds
it. Those tests pin what makes the measured numbers trustworthy -- that an export with nothing
added is the committed nose itself, and that added stations sit on the target -- not the numbers,
which are evidence in doc/data/oml_export_stations.csv and move when OpenVSP does.
"""

import math

import numpy as np
import oml_export
import pytest
import vsp_loft_replica as rp
from oml_station_study import measure_export as me
from oml_station_study import target as tg

# ------------------------------------------------------------ the replica's lengthwise steps


@pytest.mark.parametrize(
    ("s", "order", "expected"),
    [
        (0.0, 0, [1, 0, 0, 0, 0, 0]),
        (1.0, 0, [0, 0, 0, 0, 0, 1]),
        (0.0, 1, [0, 1, 0, 0, 0, 0]),
        (1.0, 1, [0, 0, 0, 0, 1, 0]),
        (0.0, 2, [0, 0, 1, 0, 0, 0]),
        (1.0, 2, [0, 0, 0, 1, 0, 0]),
    ],
)
def test_quintic_hermite_basis_carries_one_end_condition_each(s, order, expected):
    assert rp.quintic_hermite_basis(s, order) == pytest.approx(expected, abs=1e-12)


def test_quintic_hermite_basis_derivatives_match_finite_differences():
    h = 1e-6
    for s in (0.2, 0.5, 0.9):
        slope = (rp.quintic_hermite_basis(s + h) - rp.quintic_hermite_basis(s - h)) / (2 * h)
        assert rp.quintic_hermite_basis(s, 1) == pytest.approx(slope, abs=1e-6)


def test_quintic_hermite_basis_rejects_a_third_derivative():
    with pytest.raises(ValueError, match="order"):
        rp.quintic_hermite_basis(0.5, 3)


def test_loft_scale_takes_the_nearer_neighbor_and_the_larger_size_change():
    here = rp.StationExtent(np.zeros(3), 0.05, 0.05)
    far = rp.StationExtent(np.array([0.1, 0.0, 0.0]), 0.05, 0.05)
    near = rp.StationExtent(np.array([0.03, 0.0, 0.0]), 0.01, 0.05)  # half-width 0.04 smaller
    assert rp.loft_scale_m(here, [far, near]) == pytest.approx(0.05)


def test_loft_scale_has_a_floor_for_coincident_stations():
    here = rp.StationExtent(np.zeros(3), 0.0, 0.0)
    assert rp.loft_scale_m(here, [here]) == rp.LOFT_SCALE_MIN_M


# ------------------------------------------------------------ target


@pytest.mark.parametrize("shape", [tg.NOSE, tg.TAIL_UNIFORM])
def test_target_span_meets_its_stations(shape):
    for i in range(len(shape) - 1):
        span = tg.TargetSpan(shape, i)
        for s, st in ((0.0, shape[i]), (1.0, shape[i + 1])):
            sec = span.section(s)
            assert (sec.x_m, sec.z_m, sec.half_width_m, sec.radius_m) == pytest.approx(
                (st.x_m, st.z_m, st.half_width_m, st.radius_m), abs=1e-15
            )


def test_point_at_t_follows_openvsps_parameter_round_the_section():
    sec = tg.Section(0.0, 0.02, 0.05, 0.03, 0.01)
    right, on_corner = tg.point_at_t(sec, 0.0)
    assert right == pytest.approx([0.0, 0.05, 0.02]) and not on_corner
    bottom, _ = tg.point_at_t(sec, 1.0)
    assert bottom == pytest.approx([0.0, 0.0, -0.01])
    top, _ = tg.point_at_t(sec, 3.0)
    assert top == pytest.approx([0.0, 0.0, 0.05])
    mid_arc, on_corner = tg.point_at_t(sec, 0.5)
    corner_center = np.array([0.0, 0.04, 0.0])
    assert on_corner
    assert np.linalg.norm(mid_arc - corner_center) == pytest.approx(0.01)
    assert mid_arc[1] > 0.04 and mid_arc[2] < 0.0


def test_edit_curve_is_closed_and_puts_its_arc_ends_at_the_fixed_fractions():
    u, points = tg.edit_curve(0.05, 0.03, 0.01)
    assert u[0] == 0.0 and u[-1] == 1.0
    assert points[0] == points[-1] == pytest.approx((0.05, 0.0))
    arc_start = u.index((0 + tg.ARC_START_FRACTION) / rp.T_PERIOD)
    assert points[arc_start] == pytest.approx((0.05, -0.02))


# ------------------------------------------------------------ layout


@pytest.mark.parametrize(("shape", "open_spans"), [(tg.NOSE, 3), (tg.TAIL_UNIFORM, 1)])
@pytest.mark.parametrize("added", [0, 2, 16])
def test_layout_adds_stations_only_to_spans_that_do_not_close_to_a_point(shape, open_spans, added):
    lay = tg.layout(shape, added, tg.Derivatives.SET)
    assert len(lay.stations) == len(shape) + open_spans * added


def test_layout_with_nothing_added_gives_back_the_definitions_controls():
    """At a side midpoint the target's derivatives are the definition's, so the round trip
    through `side_controls` must return the controls the nose was authored with."""
    lay = tg.layout(tg.NOSE, 0, tg.Derivatives.SET)
    for k in (2, 3):
        st, out = tg.NOSE[k], lay.stations[k]
        for authored, exported in ((st.left, out.left), (st.right, out.right)):
            assert exported is not None
            for side in tg.Side:
                c = exported[side]
                assert c.angle_rad == pytest.approx(authored.angle_rad, abs=1e-12)
                assert c.strength == pytest.approx(authored.strength, rel=1e-12)
                assert c.curvature == pytest.approx(authored.curvature, abs=1e-12)
                assert c.slew_rad == pytest.approx(0.0, abs=1e-12)


def test_layout_leaves_added_stations_free_when_derivatives_are_unset():
    lay = tg.layout(tg.NOSE, 2, tg.Derivatives.UNSET)
    added = [st for st in lay.stations if st.continuity == 2]
    assert len(added) == 6
    assert all(st.left is None and st.right is None for st in added)


def test_layout_gives_the_rising_tail_a_slew_on_its_sides_only():
    """The section rises, so both sides' tangents turn upward: toward decreasing t on the right
    and increasing t on the left, which OpenVSP's opposite slew signs on those sides make one
    value. Top and bottom move straight up and need none."""
    lay = tg.layout(tg.TAIL_UNIFORM, 2, tg.Derivatives.SET)
    added = lay.stations[2]
    assert added.right is not None
    assert added.right[tg.Side.RIGHT].slew_rad < -1e-3
    assert added.right[tg.Side.RIGHT].slew_rad == pytest.approx(added.right[tg.Side.LEFT].slew_rad)
    assert added.right[tg.Side.TOP].slew_rad == pytest.approx(0.0, abs=1e-12)
    assert added.right[tg.Side.BOTTOM].slew_rad == pytest.approx(0.0, abs=1e-12)


def test_layout_refuses_a_section_kind_it_cannot_add():
    with pytest.raises(ValueError, match="rounded rectangle or an edit curve"):
        tg.layout(tg.NOSE, 2, tg.Derivatives.SET, tg.SectionKind.CIRCLE)


# ------------------------------------------------------------ OpenVSP, for real


@pytest.fixture(scope="module")
def vsp():
    module, _root = oml_export.import_vsp()
    yield module
    module.ClearVSPModel()


def test_export_with_nothing_added_is_the_committed_nose(vsp):
    assert me.validate(vsp) < 1e-12


def test_added_stations_lie_on_the_target(vsp):
    """The error measured is between stations; at them OpenVSP must sit on the target."""
    vsp.ClearVSPModel()
    lay = tg.layout(tg.NOSE, 2, tg.Derivatives.SET)
    geom = me.build(vsp, lay.stations, "on_target")
    last = len(lay.stations) - 1
    for k in (3, 4):  # the two stations added to span 1
        st = lay.stations[k]
        sec = tg.Section(st.x_m, st.z_m, st.half_width_m, st.half_height_m, st.radius_m)
        for t in (0.0, 1.0, 2.0, 3.0):
            point, _ = tg.point_at_t(sec, t)
            d = vsp.ProjPnt01Guess(geom, 0, vsp.vec3d(*point), k / last, t / rp.T_PERIOD)[0]
            assert d < 1e-9
    vsp.ClearVSPModel()


def test_measure_reports_zero_for_a_span_that_is_already_exact(vsp):
    """Span 3 of the nose joins two equal squares with equal controls: OpenVSP's imagined
    circle and the true normal agree everywhere on it, so the error must vanish."""
    vsp.ClearVSPModel()
    lay = tg.layout(tg.NOSE, 0, tg.Derivatives.SET)
    geom = me.build(vsp, lay.stations, "exact_span")
    m = me.measure(vsp, geom, lay, 3, edit_curves=False)
    vsp.ClearVSPModel()
    assert m.max_m < 1e-5
    assert math.isfinite(m.rms_m)
