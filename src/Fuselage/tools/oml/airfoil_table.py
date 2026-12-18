"""An airfoil given as a table of coordinates: reading one, and the curves through it (oml.md
section 3.10).

A table lists points on the two surfaces, as airfoil databases publish them, and says nothing of
the curve between them. A section names which curve is built: OpenVSP's own, matching slope only; a
cubic spline through every point, matching curvature; a fairing, the curve within a stated distance
of every point that changes its curvature least; or a CST airfoil fitted to the points.

Each curve but the CST is one run from the trailing edge under the section to the leading edge and
back over it, so it is as smooth at the nose as everywhere else. Its parameter is the length along
the straight lines that join the points. Coordinates are as the table gives them, fractions of the
chord, (x, z), with each surface held from the leading edge back.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray

from oml import airfoil

Vec = NDArray[np.float64]
#: A table's lower and upper surfaces, each from the leading edge back, sharing their first point.
Table = tuple[Vec, Vec]
#: The two surfaces as Bezier spans, each surface's from the leading edge back.
Surfaces = tuple[list[Vec], list[Vec]]

#: No point of an airfoil has a coordinate past this, in chords. OpenVSP's limit.
MAX_COORDINATE = 3.0
#: The fewest points a surface may have, OpenVSP's limit. No point of an airfoil is this many chords
#: along and up, so a first line of two such numbers gives the counts of a Lednicer file.
MIN_POINTS = 3
#: The fairing's weight, over the spacing of the points cubed, is looked for between these by
#: halving their ratio's logarithm this many times, which settles it to a part in a million.
WEIGHT_RANGE = (1e-24, 1e12)
WEIGHT_STEPS = 48


def read(text: str, name: str) -> Table:
    """The table a coordinate file holds, in either layout databases publish. A Selig file runs from
    the trailing edge over the section to the leading edge and back under; a Lednicer file gives
    the number of points on each surface and then the upper and the lower surface from the leading
    edge back. The first line is the airfoil's name. `name` is the file's, for a refusal."""
    rows: list[tuple[float, float]] = []
    for number, line in enumerate(text.splitlines()[1:], start=2):
        words = line.split()
        if not words:
            continue
        try:
            x, z = (float(w) for w in words)
        except ValueError:
            raise ValueError(
                f"{name}: line {number} is not two numbers: {line.strip()!r}"
            ) from None
        if not (math.isfinite(x) and math.isfinite(z)):
            raise ValueError(f"{name}: line {number} is not two numbers: {line.strip()!r}")
        rows.append((x, z))
    if not rows:
        raise ValueError(f"{name}: holds no points")
    points = np.array(rows)
    if min(rows[0]) >= MIN_POINTS:
        counts = [int(n) for n in rows[0]]
        if list(rows[0]) != counts or len(rows) - 1 != sum(counts):
            raise ValueError(
                f"{name}: gives {rows[0][0]!r} and {rows[0][1]!r} points and holds {len(rows) - 1}"
            )
        upper, lower = points[1 : 1 + counts[0]], points[1 + counts[0] :]
    else:
        nose = int(np.argmin(points[:, 0]))
        upper, lower = points[nose::-1], points[nose:]
    return check((lower, upper), name)


def check(table: Table, name: str) -> Table:
    """The table, refused where no curve can be drawn through it."""
    for side, points in zip(("lower", "upper"), table, strict=True):
        if len(points) < MIN_POINTS:
            raise ValueError(
                f"{name}: its {side} surface has {len(points)} points, fewer than {MIN_POINTS}"
            )
        if np.abs(points).max() > MAX_COORDINATE:
            raise ValueError(f"{name}: its {side} surface has a point past {MAX_COORDINATE} chords")
        same = np.flatnonzero((np.diff(points, axis=0) == 0).all(axis=1))
        if len(same):
            raise ValueError(f"{name}: its {side} surface gives {tuple(points[same[0]])} twice")
    if not np.array_equal(table[0][0], table[1][0]):
        raise ValueError(
            f"{name}: its surfaces start from {tuple(table[0][0])} and {tuple(table[1][0])}, not "
            "from one leading edge"
        )
    return table


def _loop(table: Table) -> tuple[Vec, int]:
    """Every point from the trailing edge under to the leading edge and back over, and which of them
    is the leading edge."""
    lower, upper = table
    return np.concatenate([lower[::-1], upper[1:]]), len(lower) - 1


def _lengths(points: Vec) -> Vec:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])


def _surfaces(spans: list[Vec], nose: int) -> Surfaces:
    return [s[::-1] for s in spans[:nose][::-1]], spans[nose:]


def _hermite(points: Vec, slopes: Vec, t: Vec) -> list[Vec]:
    """The cubic Bezier spans through the points with those slopes in the parameter t."""
    step = np.diff(t)[:, None] / 3
    inner = points[:-1] + step * slopes[:-1], points[1:] - step * slopes[1:]
    return [np.array(p) for p in zip(points[:-1], *inner, points[1:], strict=True)]


def openvsp_curve(table: Table) -> Surfaces:
    """OpenVSP's own curve: a cubic between each two points, its slope at each point that of the
    parabola through it and its neighbors. Its parameter runs from 0 to 2 under the section and from
    2 to 4 over it, whatever the lengths of the two. Its curvature steps at every point."""
    points, nose = _loop(table)
    t = _lengths(points)
    t = np.where(t < t[nose], 2 * t / t[nose], 2 + 2 * (t - t[nose]) / (t[-1] - t[nose]))
    h = np.diff(t)[:, None]
    chord = np.diff(points, axis=0) / h
    bend = np.diff(chord, axis=0) / (h[:-1] + h[1:])
    slopes = np.concatenate(
        [chord[:1] - h[:1] * bend[:1], chord[:-1] + h[:-1] * bend, chord[-1:] + h[-1:] * bend[-1:]]
    )
    return _surfaces(_hermite(points, slopes, t), nose)


def _c2_slopes(t: Vec) -> Vec:
    """The slopes at the points of every cubic that matches curvature at each of them, as a matrix
    on its values there followed by its slopes at the two ends."""
    n, h = len(t), np.diff(t)
    a, b = np.eye(n), np.zeros((n, n + 2))
    b[0, n] = b[-1, n + 1] = 1
    for i in range(1, n - 1):
        before, after = h[i - 1], h[i]
        a[i, i - 1 : i + 2] = 1 / before, 2 / before + 2 / after, 1 / after
        b[i, i - 1 : i + 2] = (
            -3 / before**2,
            3 / before**2 - 3 / after**2,
            3 / after**2,
        )
    return np.asarray(np.linalg.solve(a, b))


def spline(table: Table) -> Surfaces:
    """The cubic through every point whose curvature is continuous, and 0 at the trailing edge."""
    points, nose = _loop(table)
    t = _lengths(points)
    h, n = np.diff(t), len(points)
    slopes = _c2_slopes(t)
    # no curvature at an end: 2 m0 + m1 = 3 (p1 - p0) / h, and the same at the other
    ends = np.array([2 * slopes[0] + slopes[1], 2 * slopes[-1] + slopes[-2]])
    wanted = 3 * np.array([(points[1] - points[0]) / h[0], (points[-1] - points[-2]) / h[-1]])
    free = np.linalg.solve(ends[:, n:], wanted - ends[:, :n] @ points)
    return _surfaces(_hermite(points, slopes @ np.concatenate([points, free]), t), nose)


def fairing(table: Table, distance: float) -> Surfaces:
    """The cubic with a knot at every point that, of all that keep each point within `distance`,
    changes its curvature least: it minimizes the integral of its squared third derivative plus
    the squared distances over a weight, at the largest weight that keeps them all within it. The
    leading edge and the trailing edge's points are held."""
    points, nose = _loop(table)
    t = _lengths(points)
    t = t / t[-1]
    h, n = np.diff(t)[:, None], len(points)
    slopes = _c2_slopes(t)
    values = np.eye(n, n + 2)
    third = -12 * np.diff(values, axis=0) / h**3 + 6 * (slopes[:-1] + slopes[1:]) / h**2
    third *= np.sqrt(h)
    held = [0, nose, n - 1]
    free = [i for i in range(n + 2) if i not in held]
    target = np.delete(points, held, axis=0)
    pull = third[:, held] @ points[held]

    def fitted(weight: float) -> Vec:
        root = math.sqrt(weight)
        a = np.concatenate([np.eye(n - 3, n - 1), root * third[:, free]])
        b = np.concatenate([target, -root * pull])
        out = np.empty((n + 2, 2))
        out[held] = points[held]
        out[free] = np.linalg.lstsq(a, b, rcond=None)[0]
        return out

    low, high = WEIGHT_RANGE
    best = np.concatenate([points, np.zeros((2, 2))])
    for _ in range(WEIGHT_STEPS):
        weight = math.sqrt(low * high)
        tried = fitted(weight)
        if np.hypot(*(tried[:n] - points).T).max() <= distance:
            low, best = weight, tried
        else:
            high = weight
    if low == WEIGHT_RANGE[0]:
        raise ValueError(f"no fairing keeps every point within {distance!r} of the chord")
    return _surfaces(_hermite(best[:n], slopes @ best, t), nose)


def cst_coefficients(table: Table, degree: int) -> tuple[Vec, Vec]:
    """The lower and upper coefficients of the CST airfoil of that degree nearest the points in
    height, by least squares. The chord runs from the leading edge to the trailing edge; a trailing
    edge with a thickness is reached by adding a straight line to each surface, as OpenVSP closes
    one. The two surfaces share the radius of the nose, which their first coefficients set."""
    count = degree + 1
    rows, heights = [], []
    spans = [points[-1, 0] - points[0, 0] for points in table]
    for side, (points, span) in enumerate(zip(table, spans, strict=True)):
        if len(points) < count + 1:
            raise ValueError(
                f"a CST fit of degree {degree} needs {count + 1} points on each surface, and one "
                f"has {len(points)}"
            )
        x = (points[:, 0] - points[0, 0]) / span
        shape = np.sqrt(x) * (1 - x)
        basis = np.array(
            [shape * math.comb(degree, i) * x**i * (1 - x) ** (degree - i) for i in range(count)]
        ).T
        row = np.zeros((len(x), 2 * count - 1))
        # unknowns: the first coefficient, shared, then the rest of the lower's and the upper's
        row[:, 0] = basis[:, 0] if side else -basis[:, 0] * math.sqrt(spans[1] / spans[0])
        at = 1 + side * degree
        row[:, at : at + degree] = basis[:, 1:]
        rows.append(span * row)
        heights.append(points[:, 1] - points[0, 1] - x * (points[-1, 1] - points[0, 1]))
    c = np.linalg.lstsq(np.concatenate(rows), np.concatenate(heights), rcond=None)[0]
    first = -c[0] * math.sqrt(spans[1] / spans[0])
    return np.array([first, *c[1:count]]), np.array([c[0], *c[count:]])


def cst_fit(table: Table, degree: int) -> Surfaces:
    """The CST airfoil of `cst_coefficients`, between the table's own leading and trailing edges."""
    out = []
    for points, coefficients in zip(table, cst_coefficients(table, degree), strict=True):
        (x0, z0), (x1, z1) = points[0], points[-1]
        (unit,) = airfoil.cst_surface([float(c) for c in coefficients])
        x, z = unit.T
        out.append([np.array([x0 + (x1 - x0) * x, z0 + (x1 - x0) * z + (z1 - z0) * x]).T])
        out[-1][0][-1] = points[-1]
    return out[0], out[1]
