"""The spiral corner's transition and section (oml.md section 3.6; IP-OML-9).

Lengths in the transition tests are in units of the arc radius R, as the transition is computed;
the section tests are in meters, as a definition is written.
"""

import math

import numpy as np
import oml_export
import pytest
from oml import definition as od
from oml import equivalence, spiral, vsp_io
from oml import sections as sec

#: Transition lengths L_t / R checked: short, the decided example, and long.
LENGTHS = (0.5, 1.132, 2.0)
#: Relative tolerance on a sampled peak when comparing nearby shapes: the sample, not the shape.
PEAK_SAMPLE_TOL = 1e-3


def _rotate(v: np.ndarray, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])


def _peak(w: np.ndarray) -> tuple[float, bool, float]:
    """Peak dkappa/ds, whether curvature is monotone, and the end curvature, on a fine sample."""
    prof = spiral.ph_profile(w, spiral.T_REPORT)
    monotone = bool(np.all(prof.dkappa_ds >= spiral.MONOTONE_TOL)) and abs(prof.kappa[0]) < 1e-9
    return float(np.max(prof.dkappa_ds)), monotone, float(prof.kappa[-1])


# ------------------------------------------------------------------------------ transitions


@pytest.mark.parametrize("length", LENGTHS)
def test_oml_spiral_transition_gentlest_for_length(length):
    tr = spiral.transition(length)
    assert len(tr.w) == 3 and len(tr.poles) == 6  # a quintic: w quadratic, six poles
    assert spiral.ph_length(tr.w) == pytest.approx(length, rel=1e-12)
    peak, monotone, end = _peak(tr.w)
    assert monotone
    assert end == pytest.approx(1.0, abs=spiral.END_CURVATURE_TOL)
    assert tr.peak_ratio == pytest.approx(peak * length, rel=1e-12)
    # No nearby shape of the same length, still monotone and ending at 1/R, has a lower peak.
    rho = abs(tr.w[-1])
    for d_turn in (-0.01, 0.0, 0.01):
        for d_rho in (-0.01, 0.0, 0.01):
            if d_turn == d_rho == 0.0:
                continue
            w = spiral.ph_quintic(tr.turn * (1 + d_turn), rho * (1 + d_rho), 1.0, length)
            if w is None:
                continue
            p, mono, e = _peak(w)
            if mono and abs(e - 1.0) < spiral.END_CURVATURE_TOL:
                assert p >= peak * (1 - PEAK_SAMPLE_TOL)


@pytest.mark.parametrize("fraction", (0.25, 0.6, 0.9))
def test_oml_spiral_transition_gentlest_without_arc(fraction):
    """The arc-less case at several turns: a fraction of the turn the arc's transition makes."""
    length = 1.132
    turn = fraction * spiral.transition(length).turn
    tr = spiral.no_arc_transition(length, turn)
    assert spiral.ph_length(tr.w) == pytest.approx(length, rel=1e-12)
    assert 2.0 * float(np.angle(tr.w[-1])) == pytest.approx(turn, rel=1e-12)
    peak, monotone, end = _peak(tr.w)
    assert monotone and 0.0 < end <= 1.0 + 1e-9
    rho, k_end = abs(tr.w[-1]), tr.end_curvature
    for d_rho in (-0.01, 0.01):
        for d_k in (-0.01, 0.01):
            w = spiral.ph_quintic(turn, rho * (1 + d_rho), min(1.0, k_end * (1 + d_k)), length)
            if w is None:
                continue
            p, mono, e = _peak(w)
            if mono and e <= 1.0 + 1e-9:
                assert p >= peak * (1 - PEAK_SAMPLE_TOL)


@pytest.mark.parametrize("length", LENGTHS)
def test_oml_spiral_transition_normal_rational(length):
    """The speed is the polynomial |w|^2, and the normal i w^2 / |w|^2 built from it is the true
    unit normal, so the lengthwise field built from it is the field from the true normal."""
    tr = spiral.transition(length)
    t = np.linspace(0.0, 1.0, 401)
    deriv = spiral.bezier_eval(spiral.bezier_derivative(tr.poles), t)
    wv = spiral.bezier_eval(tr.w, t)
    sigma = np.abs(wv) ** 2
    assert np.allclose(np.linalg.norm(deriv, axis=1), sigma, rtol=1e-12, atol=0)
    rational = (1j * wv**2) / sigma
    rational = np.column_stack([rational.real, rational.imag])
    true = np.column_stack([-deriv[:, 1], deriv[:, 0]]) / np.linalg.norm(deriv, axis=1)[:, None]
    assert np.max(np.linalg.norm(rational - true, axis=1)) < 1e-13
    # The field's components in the frame of the body axis p and the normal, for a written angle,
    # strength and curvature: identical whichever normal builds them.
    theta, strength, curvature = math.radians(12.5), 1.7, -0.6
    axis = np.array([1.0, 0.0, 0.0])

    def field(n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        n3 = np.column_stack([np.zeros(len(n)), n])
        d = strength * (math.cos(theta) * axis + math.sin(theta) * n3)
        e = curvature * (math.cos(theta) * n3 - math.sin(theta) * axis)
        return d, e

    (d_r, e_r), (d_t, e_t) = field(rational), field(true)
    assert np.max(np.abs(d_r - d_t)) < 1e-13 and np.max(np.abs(e_r - e_t)) < 1e-13


# ------------------------------------------------------------------------------------ corners


@pytest.mark.parametrize("turn_deg", (70.0, 90.0, 120.0, 150.0))
def test_oml_spiral_corner_transition_length_constant(turn_deg):
    length = 1.132
    tr = spiral.transition(length)
    shape = spiral.corner(length, math.radians(turn_deg))
    assert shape.transition is tr  # the same curve at every turn with room for an arc
    assert spiral.ph_length(shape.transition.w) == pytest.approx(length, rel=1e-12)
    assert shape.arc_turn == pytest.approx(math.radians(turn_deg) - 2.0 * tr.turn, abs=1e-15)


def test_oml_spiral_corner_without_arc():
    length = 1.132
    corner_turn = 1.5 * spiral.transition(length).turn  # below 2 phi
    shape = spiral.corner(length, corner_turn)
    assert shape.arc_turn == 0.0
    tr = shape.transition
    assert spiral.ph_length(tr.w) == pytest.approx(length, rel=1e-12)
    assert tr.turn == pytest.approx(corner_turn / 2, rel=1e-12)
    _, monotone, end = _peak(tr.w)
    assert monotone and end < 1.0


def _corner_end(shape: spiral.CornerShape) -> tuple[np.ndarray, float]:
    """Where the corner ends, and its turn, from its pieces: the transition, the arc, and the
    transition reflected across the bisector (so displaced by Rot(Theta) (X, -Y) from the arc's
    end), in the transition's frame, units of R."""
    tr = shape.transition
    x, y = tr.end
    if shape.arc_turn > 0.0:
        center = tr.end + np.array([-math.sin(tr.turn), math.cos(tr.turn)])
        a = tr.turn - math.pi / 2 + shape.arc_turn
        arc_end = center + np.array([math.cos(a), math.sin(a)])
    else:
        arc_end = tr.end
    theta = 2.0 * tr.turn + shape.arc_turn
    return arc_end + _rotate(np.array([x, -y]), theta), theta


@pytest.mark.parametrize("turn_deg", (40.0, 66.0, 90.0, 120.0))
def test_oml_spiral_corner_setback_matches_formula(turn_deg):
    shape = spiral.corner(1.132, math.radians(turn_deg))
    end, theta = _corner_end(shape)
    assert theta == pytest.approx(math.radians(turn_deg), rel=1e-12)
    # The virtual vertex is where the first side's line (y = 0) meets the last side's.
    vertex_x = end[0] - end[1] * math.cos(theta) / math.sin(theta)
    assert vertex_x == pytest.approx(shape.setback, rel=1e-12)


SPIRAL = """format = 1
name = "spiral"
limits = { min_corner_radius_m = 0.004, max_setback_m = 0.03 }

[[segment]]
name = "spiral"

[segment.tessellation]
points_round = 17

[[segment.station]]
name = "tip"
x_m = 0.0
section = { type = "point" }

[[segment.station]]
name = "body"
x_m = 0.05
points_along = 10
[segment.station.section]
type = "spiral_rounded_rectangle"
width_m = 0.1
height_m = 0.08
corner_radius_m = 0.01
transition_length_m = 0.01132

[[segment.station]]
name = "aft"
x_m = 0.1
points_along = 10
section = { type = "point" }
"""


def _section(radius: float, length: float) -> sec.Section:
    text = SPIRAL.replace("corner_radius_m = 0.01\n", f"corner_radius_m = {radius!r}\n").replace(
        "transition_length_m = 0.01132", f"transition_length_m = {length!r}"
    )
    return sec.build(od.only_segment(od.parse(text, "spiral.toml")).stations[1])


@pytest.mark.parametrize(("radius", "length"), [(0.01, 0.01132), (0.006, 0.003), (0.012, 0.024)])
def test_oml_spiral_corner_curvature_profile(radius, length):
    section = _section(radius, length)
    fractions = np.linspace(0.0, 1.0, 801)
    segments = section.segments
    for k, seg in enumerate(segments):
        kappa = np.array([seg.curvature(f) for f in fractions])
        if isinstance(seg, sec.Line):
            assert np.all(kappa == 0.0)
        elif isinstance(seg, sec.Arc):
            assert seg.curvature(0.5) == 1.0 / radius
        else:
            rising = isinstance(segments[k - 1], sec.Line)
            steps = np.diff(kappa) if rising else -np.diff(kappa)
            assert np.all(steps >= -1e-9 / radius), "curvature must rise toward the arc"
        assert np.all(kappa <= (1.0 + 1e-9) / radius)
    # At every joint the curvature, the point and the tangent are continuous.
    for a, b in zip(segments, segments[1:] + segments[:1], strict=True):
        assert np.linalg.norm(a.point(1.0) - b.point(0.0)) < 1e-12
        assert np.linalg.norm(a.tangent(1.0) - b.tangent(0.0)) < 1e-9
        assert a.curvature(1.0) == pytest.approx(b.curvature(0.0), abs=1e-6 / radius)


def test_oml_spiral_corner_over_setback_refused():
    text = SPIRAL.replace("max_setback_m = 0.03", "max_setback_m = 0.01")
    with pytest.raises(od.DefinitionError) as e:
        od.only_segment(od.parse(text, "spiral.toml"))
    message = str(e.value)
    assert e.value.station == "body"
    assert "bottom_right" in message and "T = " in message and "T_max = 0.01" in message


def test_oml_spiral_corner_under_min_radius_refused():
    text = SPIRAL.replace("corner_radius_m = 0.01\n", "corner_radius_m = 0.003\n")
    with pytest.raises(od.DefinitionError) as e:
        od.only_segment(od.parse(text, "spiral.toml"))
    message = str(e.value)
    assert e.value.field == "section.corner_radius_m"
    assert "bottom_right" in message and "R = 0.003" in message and "R_min = 0.004" in message


#: The export's cubics on this section at its tolerance, 2e-5 m (0.02 % of its 0.1 m size): one per
#: transition and one per arc, the fewest that hold each within it (oml.md section 3.6). Measured
#: 2026-12-17: a transition's one cubic lies 7.7e-6 m from it at most and departs from its
#: curvature by 2.04 % of 1/R; an arc's by 0.0134 % of 1/R.
TRANSITION_CURVATURE = 0.021
ARC_CURVATURE = 1.4e-4
#: The spacing of the exact curve's samples bounds what a nearest sample can say, in m.
SAMPLE_SPACING_M = 0.1 / 20000


def test_oml_spiral_corner_export_error_stated():
    """The export's cubic edit curve holds the sides exactly and each transition and arc within the
    distance tolerance at the stations, with the fewest cubics that do, its curvature within the
    stated errors; OpenVSP's own surface adds only its re-approximation tolerance, 1e-6 of the
    section's diagonal (oml.md sections 2.4, 3.6 and 6)."""
    radius = 0.01
    definition = od.only_segment(od.parse(SPIRAL, "spiral.toml"))
    tol_m = equivalence.AT_STATIONS_FRACTION * equivalence.body_size_m(definition, 1.0)
    station = definition.stations[1]
    exact = [g for g in sec.build(station).segments if g.length_m > 0.0]
    ec = vsp_io.spiral_edit_curve(station.section, station.name, tol_m)
    cubics = list(sec.free_form(ec, station.name).segments)
    f = np.linspace(0.0, 1.0, 201)
    worst = {sec.Line: [0.0, 0.0], sec.Arc: [0.0, 0.0], sec.PHQuintic: [0.0, 0.0]}
    for g in exact:
        n = vsp_io._cubic_count(g, tol_m)
        if not isinstance(g, sec.Line):
            assert n == 1 or any(
                vsp_io._cubic_error_m(g, k / (n - 1), (k + 1) / (n - 1)) > tol_m
                for k in range(n - 1)
            ), "not the fewest cubics"
        dense = np.array([g.point(x) for x in np.linspace(0.0, 1.0, 20001)])
        for k in range(n):
            cubic = cubics.pop(0)
            for x in f:
                y = (k + x) / n
                d = float(np.min(np.linalg.norm(dense - cubic.point(x), axis=1)))
                dk = abs(cubic.curvature(x) - g.curvature(y))
                worst[type(g)][0] = max(worst[type(g)][0], d)
                worst[type(g)][1] = max(worst[type(g)][1], dk)
    assert not cubics
    assert worst[sec.Line][0] < SAMPLE_SPACING_M and worst[sec.Line][1] < 1e-9 / radius
    assert worst[sec.PHQuintic][0] < tol_m + SAMPLE_SPACING_M
    assert worst[sec.Arc][0] < tol_m + SAMPLE_SPACING_M
    assert worst[sec.PHQuintic][1] < TRANSITION_CURVATURE / radius
    assert worst[sec.Arc][1] < ARC_CURVATURE / radius

    vsp, _ = oml_export.import_vsp()
    vsp.ClearVSPModel()
    geom = vsp_io.build(vsp, definition)
    assert not vsp_io.readback_errors(vsp, geom, definition)
    dense = [(g, np.array([g.point(x) for x in np.linspace(0, 1, 2001)])) for g in exact]
    tol = 1e-6 * math.hypot(0.1, 0.08)
    off_side = off_curve = 0.0
    for w in np.linspace(0.0, 1.0, 400, endpoint=False):
        p = vsp.CompPnt01(geom, 0, 0.5, float(w))
        q = np.array([p.y(), p.z()])
        g, d = min(
            ((g, float(np.min(np.linalg.norm(pts - q, axis=1)))) for g, pts in dense),
            key=lambda r: r[1],
        )
        if isinstance(g, sec.Line):
            off_side = max(off_side, d)
        else:
            off_curve = max(off_curve, d)
    vsp.ClearVSPModel()
    sample = 0.1 / 2000  # the exact curve's sample spacing bounds what a nearest sample can say
    assert off_side < tol + sample
    assert off_curve < tol_m + tol + sample


def test_oml_spiral_section_setback_from_vertex():
    """In the built section, each transition starts T = R T(90°)/R back from its corner's vertex."""
    section = _section(0.01, 0.01132)
    first_transition = next(s for s in section.segments if isinstance(s, sec.PHQuintic))
    vertex = np.array([0.05, -0.04])  # the bottom right corner, reached first from t = 0
    setback = 0.01 * spiral.corner(1.132, math.pi / 2).setback
    assert np.linalg.norm(first_transition.point(0.0) - vertex) == pytest.approx(setback, rel=1e-12)
