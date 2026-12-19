"""The lengthwise curve through a run of stations where some controls are blank (oml.md section 3.3,
"How blank controls are found"; oml_loft.md sections 6.3 and 6.6).

Every span is a quintic in Hermite form, fixed by its two stations' points and by each station's
first and second derivative toward it, D and E. A station sets some of these and leaves others
blank. The set values and the continuity each station states never conflict, and the blank values
they leave free are chosen by least jerk, then least bending, over the whole run at once, each span
counted by its length.

The result is linear in the points and the set values, so it is returned as weights: every D and E
of the run as a fixed combination of the run's points and set derivatives. The same weights hold at
every point of the section, which is what lets the loft build a blank derivative as an exact curve
(oml_loft.md section 6.7). Nothing here knows what a section is.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

#: The quintic Hermite basis, each row one basis function's coefficients on 1, s, ..., s^5, in the
#: order C0, D0, E0, E1, D1, C1 (oml_loft.md section 6.3).
HERMITE = np.array(
    [
        [1.0, 0.0, 0.0, -10.0, 15.0, -6.0],
        [0.0, 1.0, 0.0, -6.0, 8.0, -3.0],
        [0.0, 0.0, 0.5, -1.5, 1.5, -0.5],
        [0.0, 0.0, 0.0, 0.5, -1.0, 0.5],
        [0.0, 0.0, 0.0, -4.0, 7.0, -3.0],
        [0.0, 0.0, 0.0, 10.0, -15.0, 6.0],
    ]
)
#: The measures the loft minimizes, by the order of the derivative each integrates the square of:
#: least jerk, then least bending (OQ-DES-OML56).
LEAST_JERK = (3, 2)
#: The least-degree order the freedom report compares with (OQ-DES-OML57).
LEAST_DEGREE = (5, 4, 3, 2)
#: A measure's eigenvalue this far below its largest, once each free parameter is scaled to unit
#: measure, is zero: the parameters it belongs to are left to the next measure.
ZERO_MEASURE = 1e-12
#: Each station's derivatives, in the order the weights' rows hold them.
D_PREVIOUS, D_NEXT, E_PREVIOUS, E_NEXT = range(4)
VALUES = 4


@dataclass(frozen=True, slots=True)
class Setting:
    """What one station states on one lengthwise line: its continuity (0, 1 or 2), and whether its
    direction and its curvature are set toward its previous and its next neighbor. `as_written`
    says the station sets some control on some side of its section: both its spans then run at one
    speed there, the speed its controls are written in, on its blank sides too, so that no corner
    between a set side and a blank one creases (how the two are shared is OQ-DES-OML78)."""

    continuity: int
    direction: tuple[bool, bool]
    curvature: tuple[bool, bool]
    as_written: bool


def joins(setting: Setting) -> bool:
    """Whether an interior station has a derivative its two spans share: continuous there, and not
    set toward both, so that they are solved together, and one set toward a single neighbor holds
    toward the other too. Where there is none, a run ends (oml_loft.md section 6.5, cuts)."""
    return (setting.continuity >= 1 and not all(setting.direction)) or (
        setting.continuity >= 2 and not all(setting.curvature)
    )


def runs(settings: Sequence[Setting]) -> list[tuple[int, int]]:
    """The first and last station of each run along the line, in order."""
    last = len(settings) - 1
    ends = [0, *(i for i in range(1, last) if not joins(settings[i])), last]
    return list(zip(ends, ends[1:], strict=False))


def _unknowns(
    settings: Sequence[Setting], lengths: np.ndarray
) -> tuple[np.ndarray, list[dict[int, float]]]:
    """The derivatives the settings fix, as weights on the data, and the free classes: for each, the
    derivatives it holds with the factor each takes (oml_loft.md section 6.6)."""
    n = len(settings)
    fixed = np.zeros((VALUES * n, n + VALUES * n))
    free: list[dict[int, float]] = []
    for i, st in enumerate(settings):
        sides = [s for s, has in ((0, i > 0), (1, i < n - 1)) if has]
        speed = (1.0, 1.0)
        if len(sides) == 2 and not st.as_written:
            speed = (float(lengths[i - 1]), float(lengths[i]))
        for order, flags in ((1, st.direction), (2, st.curvature)):
            row = VALUES * i + 2 * (order - 1)
            shared = len(sides) == 2 and st.continuity >= order
            for s in sides:
                if flags[s]:
                    fixed[row + s, n + row + s] = 1.0
                elif shared and flags[1 - s]:
                    fixed[row + s, n + row + 1 - s] = (speed[s] / speed[1 - s]) ** order
                elif not shared:
                    free.append({row + s: 1.0})
            if shared and not any(flags):
                free.append({row: speed[0] ** order, row + 1: speed[1] ** order})
    return fixed, free


def _gram(order: int) -> np.ndarray:
    """The integral over [0, 1] of the products of the Hermite basis functions' derivatives."""
    g = np.zeros((6, 6))
    for i in range(order, 6):
        for j in range(order, 6):
            a = np.prod([i - m for m in range(order)])
            b = np.prod([j - m for m in range(order)])
            g[i, j] = a * b / (i + j - 2 * order + 1)
    return HERMITE @ g @ HERMITE.T


def _solve_run(
    settings: Sequence[Setting], lengths: np.ndarray, measures: Sequence[int]
) -> np.ndarray:
    n = len(settings)
    fixed, free = _unknowns(settings, lengths)
    if not free:
        return fixed
    shape = np.zeros((VALUES * n, len(free)))
    for q, members in enumerate(free):
        for row, factor in members.items():
            shape[row, q] = factor

    def local(j: int, values: np.ndarray, points: bool) -> np.ndarray:
        """Span j's six Hermite values, in HERMITE's order, as rows of weights."""
        out = np.zeros((6, values.shape[1]))
        out[1:5] = values[
            [VALUES * j + D_NEXT, VALUES * j + E_NEXT]
            + [VALUES * (j + 1) + E_PREVIOUS, VALUES * (j + 1) + D_PREVIOUS]
        ]
        if points:
            out[5, j] = 1.0
        return out

    # Solved on the moves between stations, in place of their points, so that moving the whole
    # body changes nothing, to the last digit: every measure is blind to a constant, so a span's
    # first point may be taken as zero. `moves` turns the points into them.
    moves = np.diff(np.eye(n), axis=0)
    solved = np.hstack([np.zeros((VALUES * n, n - 1)), fixed[:, n:]])
    for order in measures:
        gram = _gram(order)
        normal = np.zeros((shape.shape[1],) * 2)
        load = np.zeros((shape.shape[1], solved.shape[1]))
        for j in range(n - 1):
            g = gram * lengths[j] ** (1 - 2 * order)
            move = local(j, shape, False)
            normal += move.T @ g @ move
            load += move.T @ g @ local(j, solved, True)
        # Scaled to unit measure first, so that a run of very unequal spans loses no digits.
        size = np.sqrt(np.maximum(np.diag(normal), np.finfo(float).tiny))
        values, vectors = np.linalg.eigh(normal / np.outer(size, size))
        kept = values > ZERO_MEASURE * max(float(values[-1]), np.finfo(float).tiny)
        steps = vectors / size[:, None]
        solved = solved - shape @ steps[:, kept] @ (
            (steps[:, kept].T @ load) / values[kept][:, None]
        )
        shape = shape @ steps[:, ~kept]
        if not shape.shape[1]:
            return np.hstack([solved[:, : n - 1] @ moves, solved[:, n - 1 :]])
    raise ArithmeticError(f"the measures {tuple(measures)} leave the curve free")


def weights(
    settings: Sequence[Setting], lengths: Sequence[float], measures: Sequence[int] = LEAST_JERK
) -> np.ndarray:
    """Every derivative along the line as a combination of its points and set values.

    `lengths` holds each span's length, in any one unit. The result has a row per station and
    derivative (`D_PREVIOUS`, `D_NEXT`, `E_PREVIOUS`, `E_NEXT` in turn), in units of each span's own
    parameter from 0 to 1, and a column per point, then one per station and derivative for the set
    values, which count only where set. Each run is solved by itself, so a station in one run has a
    weight of exactly zero in another."""
    n = len(settings)
    h = np.asarray(lengths, float)
    if len(h) != n - 1 or not (h > 0.0).all():
        raise ValueError(f"{n} stations need {n - 1} positive span lengths, not {list(lengths)}")
    out = np.zeros((VALUES * n, (1 + VALUES) * n))
    for first, last in runs(settings):
        own = h[first:last] / h[first:last].mean()
        block = _solve_run(settings[first : last + 1], own, measures)
        columns = np.r_[first : last + 1, n + VALUES * first : n + VALUES * (last + 1)]
        # A station where two runs meet takes its previous side's rows from one and its next
        # side's from the other; the rows of a side a run does not have are zero.
        out[np.ix_(range(VALUES * first, VALUES * (last + 1)), columns)] += block
    return out


def freedom(settings: Sequence[Setting]) -> tuple[int, tuple[int, ...]]:
    """How many free parameters the settings leave along the line, and how many touch each span
    (oml_loft.md section 6.6): exact, from the settings alone. A span none touches is fixed."""
    n = len(settings)
    _, free = _unknowns(settings, np.ones(n - 1))
    touching = []
    for j in range(n - 1):
        own = {VALUES * j + D_NEXT, VALUES * j + E_NEXT}
        own |= {VALUES * (j + 1) + D_PREVIOUS, VALUES * (j + 1) + E_PREVIOUS}
        touching.append(sum(1 for members in free if own & members.keys()))
    return len(free), tuple(touching)
