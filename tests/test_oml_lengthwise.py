"""The lengthwise curve through a run with blank controls (oml.md section 3.3; IP-OML-34), by itself:
no section, one coordinate at a time."""

import csv

import numpy as np
import oml_export
import pytest
from oml import lengthwise as lw

BLANK, SET = (False, False), (True, True)
FREEDOM = oml_export.OML_DIR.parents[2] / "doc" / "data" / "oml57_freedom.csv"


def _station(continuity, direction, curvature):
    return lw.Setting(continuity, direction, curvature, any(direction + curvature))


def _seven(end, rest, middle=None):
    """Seven stations: the two ends C0, the five between C2, the fourth as `middle` where given.
    Each is stated as what it sets, its direction and its curvature."""
    between = [_station(2, *rest) for _ in range(5)]
    if middle is not None:
        between[2] = _station(2, *middle)
    return [_station(0, *end), *between, _station(0, *end)]


ALL, NONE = (SET, SET), (BLANK, BLANK)
#: The settings of oml57_freedom.csv, by the name the file gives them.
SETTINGS = {
    "every control set": _seven(ALL, ALL),
    "every control set but station 3's": _seven(ALL, ALL, NONE),
    "every control set but station 3's curvature": _seven(ALL, ALL, (SET, BLANK)),
    "blank C2 run, ends set slope and curvature": _seven(ALL, NONE),
    "blank C2 run, ends set slope only": _seven((SET, BLANK), NONE),
    "blank C2 run, ends blank": _seven(NONE, NONE),
    "middle station sets slope and curvature, the rest blank": _seven(NONE, NONE, ALL),
    "every station C0, every control blank": [_station(0, *NONE)] * 7,
}


def _recorded():
    with FREEDOM.open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))[1:]


def _smooth_line():
    """The line 1 + 0.3 sin(2.5 x) at seven stations from 0 to 1: its points, and its derivatives as
    the weights take set values."""
    x = np.linspace(0.0, 1.0, 7)
    h = x[1]
    d, e = h * 0.75 * np.cos(2.5 * x), -h * h * 1.875 * np.sin(2.5 * x)
    return np.concatenate([1 + 0.3 * np.sin(2.5 * x), np.column_stack([d, d, e, e]).ravel()])


def _spans(values):
    """Each span's six Hermite values in HERMITE's order, from the points and the solved rows."""
    points, rows = values
    n = len(points)
    return [
        np.array(
            [
                points[j],
                rows[4 * j + lw.D_NEXT],
                rows[4 * j + lw.E_NEXT],
                rows[4 * (j + 1) + lw.E_PREVIOUS],
                rows[4 * (j + 1) + lw.D_PREVIOUS],
                points[j + 1],
            ]
        )
        for j in range(n - 1)
    ]


@pytest.mark.parametrize("row", _recorded(), ids=lambda r: r[0])
def test_oml_lengthwise_freedom_counts(row):
    """The free parameters each setting leaves and the spans they touch, and how far the curve built
    is from the least-degree one in each span, are those oml57_freedom.csv records."""
    settings = SETTINGS[row[0]]
    count, touching = lw.freedom(settings)
    assert count == int(row[3])
    assert touching == tuple(int(n) for n in row[4].split())
    data = _smooth_line()
    s = np.power.outer(np.linspace(0.0, 1.0, 41), np.arange(6)) @ lw.HERMITE.T
    built, least = (
        _spans((data[:7], lw.weights(settings, [1.0] * 6, m) @ data))
        for m in (lw.LEAST_JERK, lw.LEAST_DEGREE)
    )
    for j, recorded in enumerate(row[5].split()):
        found = float(np.max(np.abs(s @ (built[j] - least[j]))))
        assert found == pytest.approx(float(recorded), rel=0.06, abs=1e-13)
        if not touching[j]:
            assert found == 0.0


def test_oml_lengthwise_meets_conditions_at_unequal_spans():
    """Set values are returned as given, and a blank C2 station carries one slope and one curvature
    across spans of 1, 9 and 2, in a parameter of their length."""
    lengths = np.array([1.0, 9.0, 2.0])
    settings = [
        _station(0, SET, BLANK),
        _station(2, BLANK, BLANK),
        _station(2, BLANK, BLANK),
        _station(0, BLANK, BLANK),
    ]
    data = np.zeros(20)
    data[:4] = [0.0, 1.0, -0.5, 2.0]
    data[4 + lw.D_NEXT] = 0.7
    rows = lw.weights(settings, lengths) @ data
    assert rows[lw.D_NEXT] == 0.7
    for i in (1, 2):
        before, after = lengths[i - 1], lengths[i]
        assert rows[4 * i] / before == pytest.approx(rows[4 * i + 1] / after, rel=1e-12)
        assert rows[4 * i + 2] / before**2 == pytest.approx(rows[4 * i + 3] / after**2, rel=1e-12)


def test_oml_lengthwise_reversed_run_is_the_same_curve():
    settings = [
        _station(0, BLANK, SET),
        _station(1, BLANK, BLANK),
        _station(2, SET, BLANK),
        _station(2, BLANK, BLANK),
        _station(0, SET, BLANK),
    ]
    lengths = [1.0, 3.0, 0.5, 2.0]
    n = 5
    rng = np.random.default_rng(34)
    data = rng.normal(size=5 * n)
    for i in range(n):  # what a C1 or C2 station sets is equal toward both
        data[n + 4 * i + 1], data[n + 4 * i + 3] = data[n + 4 * i], data[n + 4 * i + 2]
    rows = lw.weights(settings, lengths) @ data
    back = data.copy()
    back[:n] = data[n - 1 :: -1]
    swapped = data[n:].reshape(n, 4)[::-1][:, [1, 0, 3, 2]] * [-1, -1, 1, 1]
    back[n:] = swapped.ravel()
    reverse = lw.weights(settings[::-1], lengths[::-1]) @ back
    expected = (rows.reshape(n, 4)[::-1][:, [1, 0, 3, 2]] * [-1, -1, 1, 1]).ravel()
    assert reverse == pytest.approx(expected, abs=1e-11)


@pytest.mark.parametrize("lengths", [[1, 1, 1], [1, 30, 1], [1, 1000, 1]])
def test_oml_lengthwise_moves_with_the_body(lengths):
    """Moving every station by one amount changes no derivative: each row's point weights sum to
    zero, to rounding, whatever the spans' lengths."""
    settings = [
        _station(0, BLANK, BLANK),
        *[_station(2, BLANK, BLANK)] * 2,
        _station(0, BLANK, BLANK),
    ]
    w = lw.weights(settings, lengths)[:, :4]
    assert np.max(np.abs(w.sum(axis=1))) < 1e-15 * np.max(np.abs(w)) * 10


def test_oml_lengthwise_runs_end_where_nothing_is_shared():
    """A run ends at a C0 station and at one that fixes both derivatives, and a station of one run
    has exactly no weight in another."""
    settings = [
        _station(0, BLANK, BLANK),
        _station(2, BLANK, BLANK),
        _station(0, BLANK, BLANK),
        _station(1, SET, BLANK),
        _station(2, SET, BLANK),
        _station(2, SET, SET),
        _station(0, BLANK, BLANK),
    ]
    assert lw.runs(settings) == [(0, 2), (2, 3), (3, 5), (5, 6)]
    w = lw.weights(settings, [1.0] * 6)
    assert np.all(w[4 * 1 : 4 * 2, 3:7] == 0.0)
    assert np.all(w[4 * 4 : 4 * 5, [0, 1, 2, 6]] == 0.0)


@pytest.mark.parametrize("toward", [(True, False), (False, True)], ids=["previous", "next"])
def test_oml_lengthwise_control_set_toward_one_neighbor_carries(toward):
    """At a C2 station a derivative set toward one neighbor holds toward the other too, so the run
    goes on through it (regression: the run ended there and the other side was solved by itself)."""
    settings = [_station(0, *ALL), _station(2, toward, toward), _station(0, *ALL)]
    assert lw.joins(settings[1])
    given = 0 if toward[0] else 1
    values = np.zeros((3 + lw.VALUES * 3, 1))
    values[:3, 0] = 1.0, 1.2, 1.1
    values[3 + lw.VALUES + given] = 0.7
    values[3 + lw.VALUES + 2 + given] = -0.4
    rows = (lw.weights(settings, [1.0, 1.0], lw.LEAST_JERK) @ values).ravel()
    assert rows[lw.VALUES : 2 * lw.VALUES] == pytest.approx([0.7, 0.7, -0.4, -0.4], abs=1e-12)
