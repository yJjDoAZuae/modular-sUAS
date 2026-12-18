"""The NACA 6-series airfoils recovered from their published ordinates (oml.md section 3.10)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from oml import naca6

#: Enough points around the circle that straight lines between them are within 1e-7 of the chord
#: of the curve.
DENSE = 20001

#: The mean line a = 0.8 (modified) at a design lift coefficient of 1, at the positions of the
#: thickness tables: its height in percent of the chord and its slope (NACA Technical Note 1368,
#: figure 17).
MODIFIED_LINE = {
    0.005: (0.281, 0.47539),
    0.0075: (0.396, 0.44004),
    0.0125: (0.603, 0.39531),
    0.025: (1.055, 0.33404),
    0.05: (1.803, 0.27149),
    0.075: (2.432, 0.23378),
    0.10: (2.981, 0.20618),
    0.15: (3.903, 0.16546),
    0.20: (4.651, 0.13452),
    0.25: (5.257, 0.10873),
    0.30: (5.742, 0.08595),
    0.35: (6.120, 0.06498),
    0.40: (6.394, 0.04507),
    0.45: (6.571, 0.02559),
    0.50: (6.651, 0.00607),
    0.55: (6.631, -0.01404),
    0.60: (6.508, -0.03537),
    0.65: (6.274, -0.05887),
    0.70: (5.913, -0.08610),
    0.75: (5.401, -0.12058),
    0.80: (4.673, -0.18034),
    0.85: (3.607, -0.23430),
    0.90: (2.452, -0.24521),
    0.95: (1.226, -0.24521),
    1.00: (0.0, -0.24521),
}

#: How far each family's forms lie from its published ordinates, over the thickness: the largest
#: of every station and thickness (measured 2026-12-18, oml49_naca_6series.csv: 5.7e-4 to 1.06e-3).
MISFIT_OVER_THICKNESS = 1.1e-3


def height(family: str, thickness: float, x: np.ndarray) -> np.ndarray:
    form = naca6.thickness_form(family, thickness, DENSE)
    # y is level in x at neither end but straight in sqrt(x) at the nose.
    return np.interp(np.sqrt(x), np.sqrt(form[:, 0]), form[:, 1])


def test_oml_naca6_families_published():
    assert naca6.families() == ("63", "64", "65", "66", "67", "63A", "64A", "65A")
    assert tuple(naca6.published("64")) == (6, 8, 9, 10, 12, 15, 18, 21)
    assert tuple(naca6.published("67")) == (15,)


@pytest.mark.parametrize("family", naca6.families())
def test_oml_naca6_matches_published_ordinates(family):
    """Every published thickness of every family, at every station between the ends."""
    for percent, form in naca6.published(family).items():
        x, y = form[1:-1].T
        misfit = np.abs(height(family, percent / 100.0, x) - y).max()
        assert misfit < MISFIT_OVER_THICKNESS * percent / 100.0


@pytest.mark.parametrize("family", ["63", "64", "65"])
def test_oml_naca6_twelve_percent_matches_report_824(family):
    """The 63-, 64- and 65-012, within 7e-5 of the chord of Report 824's ordinates."""
    x, y = naca6.published(family)[12][1:-1].T
    assert np.abs(height(family, 0.12, x) - y).max() < 7e-5


@pytest.mark.parametrize("thickness", [0.03, 0.12, 0.137, 0.24])
def test_oml_naca6_form_is_as_thick_as_asked(thickness):
    """The forms between and beyond the published thicknesses have exactly the thickness asked."""
    form = naca6.thickness_form("65A", thickness, DENSE)
    assert 2.0 * form[:, 1].max() == pytest.approx(thickness, abs=1e-8)
    assert tuple(form[0]) == (0.0, 0.0) and tuple(form[-1]) == (1.0, 0.0)
    assert (np.diff(form[:, 0]) > 0.0).all() and (form[1:-1, 1] > 0.0).all()


def test_oml_naca6_functions_are_conjugate():
    """epsilon is psi's conjugate: psi + i epsilon is a power series in exp(i phi), so its real
    part determines its imaginary part, checked by the discrete Fourier transform."""
    n = 512
    phi = 2.0 * math.pi * np.arange(n) / n
    psi, epsilon = naca6.mapping("66").functions(phi)
    harmonics = np.fft.fft(psi) / n
    harmonics[1 : n // 2] *= 2.0
    harmonics[n // 2 :] = 0.0
    assert np.abs(np.fft.ifft(harmonics).imag * n - epsilon).max() < 1e-12


def test_oml_naca6_blunt_trailing_edge_radius():
    """A 6A- form ends round: its sides meet x = 1 square, with the published radius, 0.028
    percent of the chord on the 64A012."""
    form = naca6.mapping("64A").outline(0.12, np.array([math.pi - 1e-3, math.pi]))
    (x, y), _tail = form
    assert y * y / (2.0 * (1.0 - x)) == pytest.approx(2.8e-4, rel=2e-3)


def test_oml_naca6_modified_mean_line_is_published_table():
    """The 6A- series' mean line against Technical Note 1368's table, to its last digit."""
    x = np.array(list(MODIFIED_LINE))
    table = np.array(list(MODIFIED_LINE.values()))
    y, slope = naca6.modified_mean_line(x, 1.0)
    assert np.abs(100.0 * y - table[:, 0]).max() < 1e-3
    assert np.abs(slope - table[:, 1]).max() < 1.5e-5


@pytest.mark.parametrize("a", [0.0, 0.3, 0.5, 0.8, 1.0])
def test_oml_naca6_mean_line_slope_is_its_derivative(a):
    x = np.linspace(0.01, 0.97, 49)
    step = 1e-6
    ahead, behind = naca6.mean_line(x + step, a, 0.6)[0], naca6.mean_line(x - step, a, 0.6)[0]
    assert (ahead - behind) / (2.0 * step) == pytest.approx(naca6.mean_line(x, a, 0.6)[1], abs=1e-7)
    ends = naca6.mean_line(np.array([0.0, 1.0]), a, 0.6)[0]
    assert np.abs(ends).max() < 1e-15


def test_oml_naca6_uniform_load_line_height():
    """The a = 1 line is highest at mid-chord, c_l ln 2 / (4 pi): 5.515 percent of the chord at a
    design lift coefficient of 1."""
    y, slope = naca6.mean_line(np.array([0.5]), 1.0, 1.0)
    assert y[0] == pytest.approx(math.log(2.0) / (4.0 * math.pi), rel=1e-12)
    assert slope[0] == pytest.approx(0.0, abs=1e-12)


def test_oml_naca6_cambered_surfaces_straddle_mean_line():
    """The thickness is laid perpendicular to the mean line: the surfaces' midpoints are on the
    line and they are one thickness form's height apart each side of it."""
    form = naca6.thickness_form("65", 0.15, 101)
    upper, lower = naca6.ordinates("65", 0.15, 0.5, 0.4, 101)
    line, _slope = naca6.mean_line(form[:, 0], 0.5, 0.4)
    middle = (upper + lower) / 2.0
    assert middle == pytest.approx(np.column_stack([form[:, 0], line]), abs=1e-15)
    apart = np.hypot(*(upper - lower).T)
    assert apart == pytest.approx(2.0 * form[:, 1], abs=1e-15)


def test_oml_naca6_unknown_family_refused():
    with pytest.raises(ValueError, match="no NACA 6-series family '62'; there are 63, 64"):
        naca6.thickness_form("62", 0.12, 11)


def test_oml_naca6_mean_line_load_outside_chord_refused():
    with pytest.raises(ValueError, match="not at a = 1.2"):
        naca6.mean_line(np.array([0.5]), 1.2, 0.2)


@pytest.mark.parametrize("family", ["63A", "64A", "65A"])
def test_oml_naca6_six_a_sides_straight_to_a_round_end(family):
    """Behind x = 0.85 a 6A form is NACA's: straight to the height the note gives
    at x = 1, within the published ordinates' scatter, and closed there by a circle of about the
    radius the note gives at 12 percent, touching the sides."""
    for percent, form in naca6.published(family).items():
        x, y = naca6.thickness_form(family, percent / 100.0, DENSE).T
        at = np.array([0.96, 0.97, 0.98, 0.99, 0.999])
        assert np.interp(at, x, y) == pytest.approx(np.interp(at, *form[-2:].T), abs=5e-5)
        assert (x[-1], y[-1]) == (1.0, 0.0)
        # three points on the end's circle, which is centered on the chord
        behind = 1.0 - x[-40:-1]
        radii = (behind**2 + y[-40:-1] ** 2) / (2.0 * behind)
        assert np.ptp(radii) < 1e-9
        if percent == 12:
            assert radii[0] == pytest.approx(naca6.TRAILING_EDGE_RADIUS[family], rel=0.1)
        # all but one direction where the side takes over from the mapping
        slope = np.diff(y) / np.diff(x)
        side = slope[(x[1:] > 0.84) & (x[1:] < 0.998)]
        assert np.abs(np.diff(side)).max() < 1e-3
