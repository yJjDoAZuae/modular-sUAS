"""The symmetry cell of a body's mirror planes (oml.md sections 2.3 and 3.2).

Under mirror planes a station holds only the values of its symmetry cell, the wedge between the
planes just above +y, and every other value is the reflection of one of those. This module is the
arithmetic of that: which sides, corners and section parameters t lie in the cell, what each of the
others is the reflection of, and a free-form section's whole ring of points from its stretch.

It knows sides and corners by number, 0 to 3 in the order of OpenVSP's t (right, bottom, left, top;
bottom right, bottom left, top left, top right), so that `oml.definition` can build on it. Planes
pass through the body axis, so everything is in a section's own (y, z) about its center.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Pair = tuple[float, float]
Matrix = tuple[Pair, Pair]

#: The sides' and corners' directions in (y, z), in the order of t.
SIDES: tuple[Pair, ...] = ((1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0))
CORNERS: tuple[Pair, ...] = ((1.0, -1.0), (-1.0, -1.0), (-1.0, 1.0), (1.0, 1.0))
#: Whether a positive slew turns the tangent the same way about the outward normal on each side:
#: it is entered negated on the bottom and left (oml.md section 3.3).
SLEW_SIGN = (1, -1, -1, 1)
#: The angle of the direction whose cell is held, just above +y: the loft builds the same one.
REFERENCE_RAD = 1e-3
#: Directions and normals agree within this. Normals are typed as decimals of about 16 digits, and
#: the reader allows them 1e-9.
SAME = 1e-8
#: Two section parameters t this close are one point's: far above rounding, far below any two
#: points a designer sets apart.
SAME_T = 1e-9
#: A point this far from a mirror plane, as a fraction of the section's size, is on it; and a
#: curve leaves the plane square within this angle in radians.
ON_PLANE = 1e-9
T_ROUND = 4.0


class CellError(ValueError):
    """A set of planes with no cell, or a free-form stretch that breaks a rule, with the field at
    fault (`t` or `points`)."""

    def __init__(self, message: str, field: str = ""):
        self.field = field
        super().__init__(message)


def _snap(x: float) -> float:
    """Exactly 0, 1 or -1 where within rounding of it, so that reflections in the coordinate and
    diagonal planes are exact."""
    r = round(x)
    return float(r) if abs(x - r) < SAME else x


def _apply(m: Matrix, p: Pair) -> Pair:
    return (m[0][0] * p[0] + m[0][1] * p[1], m[1][0] * p[0] + m[1][1] * p[1])


def _scaled(m: Matrix, p: Pair, width: float, height: float) -> Pair:
    """The image of a point given as fractions of the width and height. A plane that exchanges the
    two requires them equal, and its images are then exact."""
    (a, b), (c, d) = m
    b, c = (b * height / width if b else 0.0), (c * width / height if c else 0.0)
    return (a * p[0] + b * p[1] + 0.0, c * p[0] + d * p[1] + 0.0)


@dataclass(frozen=True, slots=True)
class Motion:
    """One reflection or turn the planes generate: what it does to (y, z), and to t, which becomes
    `turn * t + shift`, `turn` being -1 for a reflection."""

    matrix: Matrix
    turn: int
    shift: float

    def then(self, after: Motion) -> Motion:
        a, b = after.matrix, self.matrix
        rows = [[_snap(a[i][0] * b[0][j] + a[i][1] * b[1][j]) for j in range(2)] for i in range(2)]
        return Motion(
            ((rows[0][0], rows[0][1]), (rows[1][0], rows[1][1])),
            self.turn * after.turn,
            (after.turn * self.shift + after.shift) % T_ROUND,
        )

    def t(self, t: float) -> float:
        out = (self.turn * t + self.shift) % T_ROUND
        return 0.0 if T_ROUND - out < SAME_T else out


NO_PLANE = ("", (0.0, 0.0))
IDENTITY = Motion(((1.0, 0.0), (0.0, 1.0)), 1, 0.0)


def _reflection(normal: Pair) -> Motion:
    ny, nz = normal
    m = (
        (_snap(1 - 2 * ny * ny), _snap(-2 * ny * nz)),
        (_snap(-2 * ny * nz), _snap(1 - 2 * nz * nz)),
    )
    # The plane lies along (nz, -ny), and t falls as the angle from +y rises, 1 a quarter turn.
    t = -math.atan2(-ny, nz) / (math.pi / 2)
    near = round(2 * t) / 2
    return Motion(m, -1, (2 * (near if abs(t - near) < SAME else t)) % T_ROUND)


def _same_matrix(a: Matrix, b: Matrix) -> bool:
    return all(abs(a[i][j] - b[i][j]) < SAME for i in range(2) for j in range(2))


def _index(directions: Sequence[Pair], d: Pair) -> int | None:
    for i, want in enumerate(directions):
        if abs(want[0] - d[0]) < SAME and abs(want[1] - d[1]) < SAME:
            return i
    return None


@dataclass(frozen=True, slots=True)
class Stretch:
    """A free-form section's points along the cell, in increasing t. `smooth` is None except for a
    Bezier spline, whose `points` then run three to a segment and one more, and whose `t` and
    `smooth` are its segment ends'."""

    points: tuple[Pair, ...]
    t: tuple[float, ...]
    smooth: tuple[bool, ...] | None = None


@dataclass(frozen=True, slots=True)
class Cell:
    """The cell of a set of planes, each by the words a refusal names it with and its normal's
    (y, z), turned to face it."""

    planes: tuple[tuple[str, Pair], ...]
    motions: tuple[Motion, ...]
    #: The cell's range of t, increasing, past 4 where it holds the right side's middle inside it;
    #: and the planes bounding it, empty for a body with none.
    t_start: float
    t_end: float
    start_plane: tuple[str, Pair]
    end_plane: tuple[str, Pair]
    #: A plane that turns sides into neither sides nor themselves, so that every side's controls
    #: must be the same and no rectangle is symmetric about it.
    oblique: str | None
    #: A plane that exchanges width and height.
    diagonal: str | None
    #: For each side, the held side whose controls it takes and the sign its slew takes from it.
    side_sources: tuple[tuple[int, int], ...]
    #: For each side, the plane that allows it no slew, or None.
    no_slew: tuple[str | None, ...]

    @property
    def whole(self) -> bool:
        return not self.planes

    @property
    def inclined(self) -> str | None:
        """The body's one plane where it is neither vertical nor level, which fixes a section
        center's z from its y."""
        if len(self.planes) != 1 or min(abs(c) for c in self.planes[0][1]) < SAME:
            return None
        return self.planes[0][0]

    def reflects(self, normal: Pair) -> bool:
        """Whether the planes make every section symmetric about the one with this normal."""
        want = _reflection(normal).matrix
        return any(_same_matrix(m.matrix, want) for m in self.motions)

    @property
    def exchanges(self) -> bool:
        """Whether the planes make every side a reflection of every other."""
        return len({held for held, _ in self.side_sources}) == 1

    def plane_outside(self, direction: Pair) -> str | None:
        """The first plane `direction` lies beyond, or None where it is in the cell."""
        for name, n in self.planes:
            if n[0] * direction[0] + n[1] * direction[1] < -SAME:
                return name
        return None

    def side_outside(self, side: int) -> str | None:
        """The plane that gives this side's controls from another's, or None where it holds them."""
        if self.oblique is not None:
            return None if side == 0 else self.oblique
        return self.plane_outside(SIDES[side])

    def corner_outside(self, corner: int) -> str | None:
        return self.plane_outside(CORNERS[corner])

    def corner_source(self, corner: int) -> int:
        for m in self.motions:
            for held in range(4):
                if self.corner_outside(held) is None and (
                    _index(CORNERS, _apply(m.matrix, CORNERS[held])) == corner
                ):
                    return held
        raise CellError(f"no corner of the cell gives corner {corner}")

    def center(self, y: float, z: float) -> tuple[Pair, dict[int, str]]:
        """The section center the planes leave of (y, z), and the plane that fixes each coordinate
        that does not stay as given, by its index: at 0 except a z that an inclined plane fixes
        from y."""
        fixed: dict[int, str] = {}
        if not self.planes:
            return (y, z), fixed
        for name, n in self.planes:
            if abs(n[1]) < SAME:
                fixed.setdefault(0, name)
            elif abs(n[0]) < SAME:
                fixed.setdefault(1, name)
        if len(self.planes) > 1:
            for k in (0, 1):
                fixed.setdefault(k, self.planes[0][0])
            return (0.0, 0.0), fixed
        if fixed:
            return (0.0 if 0 in fixed else y, 0.0 if 1 in fixed else z), fixed
        name, n = self.planes[0]
        return (y, y * _snap(-n[0] / n[1])), {1: name}

    # ------------------------------------------------------------------- a free-form section

    def check(self, stretch: Stretch, width: float, height: float, handles: bool) -> None:
        """Refuse a stretch whose t leave the cell, that does not name the right side's middle,
        t = 4, or that meets a plane other than square. `handles` says whether the curve leaves a
        point toward the next one, as a polygon and a Bezier spline do; a Hermite spline's slope on
        a plane is the difference of two mirrored points, square to it whatever they are."""
        for t in stretch.t:
            if t < self.t_start - SAME_T:
                raise CellError(self._beyond(t, self.start_plane[0]), "t")
            if t > self.t_end + SAME_T:
                raise CellError(self._beyond(t, self.end_plane[0]), "t")
        if T_ROUND not in stretch.t:
            raise CellError(
                f"must hold {T_ROUND}, the right side's middle, where OpenVSP starts a section",
                "t",
            )
        for at_start, (name, n), limit in (
            (True, self.start_plane, self.t_start),
            (False, self.end_plane, self.t_end),
        ):
            points = stretch.points if at_start else stretch.points[::-1]
            t = stretch.t[0] if at_start else stretch.t[-1]
            if abs(t - limit) > SAME_T:
                if stretch.smooth is not None:
                    raise CellError(
                        f"must run from {self.t_start!r} to {self.t_end!r}, the cell's, with a "
                        f"segment end on each plane; it stops at {t!r} short of {name}",
                        "t",
                    )
                continue
            p = (points[0][0] * width, points[0][1] * height)
            if abs(n[0] * p[0] + n[1] * p[1]) > ON_PLANE * max(width, height):
                raise CellError(
                    f"puts t = {limit!r}, which lies on {name}, at {list(points[0])}, off it",
                    "points",
                )
            for q in points[1:] if handles else ():
                v = (q[0] * width - p[0], q[1] * height - p[1])
                size = math.hypot(*v)
                if size > ON_PLANE * max(width, height):
                    if abs(n[0] * v[1] - n[1] * v[0]) > ON_PLANE * size:
                        raise CellError(
                            f"leave {list(points[0])} on {name} other than square "
                            "to it, which would make an edge there (oml.md section 3.4 item 3)",
                            "points",
                        )
                    break

    def _beyond(self, t: float, plane: str) -> str:
        return (
            f"holds {t!r}, outside the symmetry cell's {self.t_start!r} to {self.t_end!r}: "
            f"{plane} gives the points beyond it; remove them"
        )

    def unfold(self, stretch: Stretch, width: float, height: float) -> Stretch:
        """The whole ring from the cell's stretch, from t = 0 and not repeating its first point."""
        held = self._on_planes(stretch, width, height)
        pieces = []
        for m in self.motions:
            points = [_scaled(m.matrix, p, width, height) for p in held]
            t = [m.t(v) for v in stretch.t]
            smooth = list(stretch.smooth or ())
            if m.turn < 0:
                points, t, smooth = points[::-1], t[::-1], smooth[::-1]
            pieces.append((t, points, smooth))
        bezier = stretch.smooth is not None
        step = 3 if bezier else 1
        ring: list[tuple[float, list[Pair], bool]] = []
        for t, points, smooth in pieces:
            ends = len(t) - 1 if bezier else len(t)
            for k in range(ends):
                if any(abs(t[k] - other) < SAME_T for other, _, _ in ring):
                    continue
                ring.append((t[k], points[step * k : step * (k + 1)], bezier and smooth[k]))
        ring.sort(key=lambda r: r[0])
        return Stretch(
            tuple(p for _, points, _ in ring for p in points),
            tuple(t for t, _, _ in ring),
            tuple(s for _, _, s in ring) if bezier else None,
        )

    def _on_planes(self, stretch: Stretch, width: float, height: float) -> list[Pair]:
        """The stretch's points with those that end it on a plane put exactly there, so that each
        is its own image and the ring does not depend on which of the two is kept."""
        points = list(stretch.points)
        for k, t in ((0, stretch.t[0]), (-1, stretch.t[-1])):
            for m in self.motions:
                if m.turn < 0 and abs(t % T_ROUND - m.t(t)) < SAME_T:
                    y, z = points[k]
                    image = _scaled(m.matrix, (y, z), width, height)
                    points[k] = ((y + image[0]) / 2, (z + image[1]) / 2)
        return points

    def fold(self, ring: Stretch) -> Stretch:
        """The cell's stretch of a whole ring. A Bezier segment that crosses a plane is cut there,
        which moves nothing."""
        bezier = ring.smooth is not None
        if bezier:
            for limit in (self.t_start, self.t_end):
                ring = _cut_at(ring, limit % T_ROUND)
        step = 3 if bezier else 1
        count = len(ring.t)
        ends: list[tuple[float, int]] = []
        for k, t in enumerate(ring.t):
            for turn in (0.0, T_ROUND, 2 * T_ROUND):
                if self.t_start - SAME_T <= t + turn <= self.t_end + SAME_T:
                    ends.append((self._settled(t + turn), k))
        ends.sort()
        points: list[Pair] = []
        for j, (_, k) in enumerate(ends):
            last = bezier and j == len(ends) - 1
            points += ring.points[step * k : step * k + (1 if last else step)]
        smooth = tuple(ring.smooth[k % count] for _, k in ends) if ring.smooth else None
        return Stretch(tuple(points), tuple(t for t, _ in ends), smooth)

    def _settled(self, t: float) -> float:
        for at in (self.t_start, self.t_end, T_ROUND):
            if abs(t - at) < SAME_T:
                return at
        return t


def _cut_at(ring: Stretch, t: float) -> Stretch:
    """A whole Bezier ring with a segment end at `t`, its curve and its t along it unchanged."""
    assert ring.smooth is not None
    if any(min(abs(v - t), T_ROUND - abs(v - t)) < SAME_T for v in ring.t):
        return ring
    count = len(ring.t)
    k = max(i for i in range(count) if ring.t[i] < t)
    end = ring.t[k + 1] if k + 1 < count else T_ROUND
    u = (t - ring.t[k]) / (end - ring.t[k])
    row = [ring.points[(3 * k + i) % len(ring.points)] for i in range(4)]
    left, right = [row[0]], [row[3]]
    while len(row) > 1:
        row = [
            (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
            for a, b in zip(row, row[1:], strict=False)
        ]
        left.append(row[0])
        right.insert(0, row[-1])
    points = ring.points[: 3 * k] + (*left, *right[1:3]) + ring.points[3 * k + 3 :]
    return Stretch(
        points,
        (*ring.t[: k + 1], t, *ring.t[k + 1 :]),
        (*ring.smooth[: k + 1], True, *ring.smooth[k + 1 :]),
    )


def _side_rules(
    facing: Sequence[tuple[str, Pair]], ties: int, held: Sequence[int]
) -> tuple[tuple[tuple[int, int], ...], tuple[str | None, ...]]:
    """Each side's source among those held with its slew's sign, and the plane that allows it no
    slew. The last `ties` planes are a station's own symmetry, which ties values as OpenVSP's side
    ties do: a side such a plane crosses keeps its own slew (oml.md section 2.3). A mirror plane
    allows a side it crosses none, nor a side whose slew it and the others would make its own
    opposite."""
    sources: dict[int, tuple[int, int]] = {}
    still: dict[int, str] = {}
    for first in held:
        sources.setdefault(first, (first, 1))
        group = [first]
        for i in group:  # grows as it is read
            for k, (name, n) in enumerate(facing):
                j = _index(SIDES, _apply(_reflection(n).matrix, SIDES[i]))
                assert j is not None
                tied = k >= len(facing) - ties
                sign = sources[i][1] * (1 if i == j and tied else -SLEW_SIGN[i] * SLEW_SIGN[j])
                if j not in sources:
                    sources[j] = (first, sign)
                    group.append(j)
                elif sources[j] != (first, sign):
                    still.setdefault(first, name)
        for i in group:
            if first in still:
                still[i] = still[first]
    return tuple(sources[i] for i in range(4)), tuple(still.get(i) for i in range(4))


def cell(planes: Sequence[tuple[str, Pair]], ties: Sequence[tuple[str, Pair]] = ()) -> Cell:
    """The cell of a body's mirror planes and of a station's own symmetry, `ties`, each given by the
    words a refusal names it with and by its normal's (y, z).

    The body is built in the cell and repeated across each plane in turn (oml.md section 3.2), so
    each plane doubles what there is. That covers the section exactly once only where the planes
    leave 1/2^k of it, k being their count: one plane, two at right angles, or three 45 degrees
    apart. Other sets are refused here rather than built as overlapping or open bodies."""
    reference = (math.cos(REFERENCE_RAD), math.sin(REFERENCE_RAD))
    facing = []
    for name, n in (*planes, *ties):
        sign = math.copysign(1.0, n[0] * reference[0] + n[1] * reference[1])
        facing.append((name, (sign * n[0] + 0.0, sign * n[1] + 0.0)))
    if not facing:
        whole = tuple((i, 1) for i in range(4))
        return Cell(
            (), (IDENTITY,), 0.0, T_ROUND, NO_PLANE, NO_PLANE, None, None, whole, (None,) * 4
        )
    reflections = [_reflection(n) for _, n in facing]
    motions = [IDENTITY]
    wanted = 2 ** len(facing)
    for m in motions:  # grows as it is read, until no reflection gives a new one
        for r in reflections:
            new = m.then(r)
            if not any(_same_matrix(new.matrix, old.matrix) for old in motions):
                motions.append(new)
        if len(motions) > wanted:
            break
    bounds = []
    for name, n in facing:
        for d in ((n[1], -n[0]), (-n[1], n[0])):
            if all(m[0] * d[0] + m[1] * d[1] > -SAME for _, m in facing):
                bounds.append((math.atan2(d[1], d[0]), (name, n)))
    # The cell holds the reference, just above +y, so its lower edge is at or below +y.
    below = max(((a, p) for a, p in bounds if a <= SAME), default=None)
    above = min(((a, p) for a, p in bounds if a > SAME), default=None)
    if len(facing) == 1:
        assert below is not None
        above = (below[0] + math.pi, below[1])
    if (
        len(motions) != wanted
        or below is None
        or above is None
        or abs((above[0] - below[0]) * wanted - 2 * math.pi) > SAME * wanted
    ):
        raise CellError(
            f"{', '.join(name for name, _ in facing)}: these do not divide the section into 2^k equal parts for "
            f"k = {wanted.bit_length() - 1} planes, so mirroring the part between them across each "
            "in turn would not cover it once: give one plane, two at right angles, or three 45 "
            "degrees apart such as y = 0, z = 0 and y = z (oml.md section 3.2)"
        )

    def t_of(angle: float) -> float:
        t = T_ROUND - angle / (math.pi / 2)
        near = round(2 * t) / 2
        return near if abs(t - near) < SAME else t

    oblique = diagonal = None
    for name, (ny, nz) in facing:
        if abs(abs(ny) - abs(nz)) < SAME:
            diagonal = diagonal or name
        elif min(abs(ny), abs(nz)) > SAME:
            oblique = oblique or name
    if oblique is None:
        held = [
            i
            for i, d in enumerate(SIDES)
            if all(n[0] * d[0] + n[1] * d[1] >= -SAME for _, n in facing)
        ]
        sources, no_slew = _side_rules(facing, len(ties), held)
    else:
        # Every side's controls are the right side's, and a slew would have to be its own opposite.
        sources, no_slew = ((0, 1),) * 4, (oblique,) * 4
    return Cell(
        tuple(facing),
        tuple(motions),
        t_of(above[0]),
        t_of(below[0]),
        above[1],
        below[1],
        oblique,
        diagonal,
        sources,
        no_slew,
    )
