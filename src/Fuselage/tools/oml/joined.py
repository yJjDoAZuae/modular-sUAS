"""The loft's patches on one piece of a section, joined into one B-spline surface (oml.md section 3.3,
item 13).

A smooth section's piece is cut wherever its fitted curve has a knot and wherever its normal's stand-in
changes, which can leave a patch microns wide. The surface is smooth across every such cut, so the
patches between two joints of the section are the pieces of one B-spline surface, and FreeCAD is given
that: one face, with the cuts as its knots. Its curvature is continuous across a knot, so a surface of
degree n around the body repeats each inner knot n - 2 times; where rounding does not let the patches'
second derivatives be taken for equal, n - 1 times. Either way the joined surface is checked against
the patches, and stays in separate patches where it is not the same surface.

Everything is SI. Nothing here imports FreeCAD.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from oml import loft

Vec = NDArray[np.float64]

#: How far, in m, a joined surface may be from the patches it is made of: rounding only.
SAME_SURFACE_M = 1e-11
#: Where each patch is compared with the joined surface, in fractions of it around the body.
COMPARED = np.linspace(0.0, 1.0, 7)
#: How many derivatives are tried as continuous across the cuts, the most first.
SMOOTHNESS = (2, 1)


@dataclass(frozen=True, slots=True)
class Surface:
    """A rational B-spline surface: one Bezier span along the body and a run of them around it.
    Poles (along x around x 3, m), weights, the knots around the body and how often each repeats."""

    poles: Vec
    weights: Vec
    knots: tuple[float, ...]
    repeats: tuple[int, ...]


def _rows(poles: Vec, weights: Vec) -> Vec:
    return np.concatenate([poles * weights[..., None], weights[..., None]], axis=-1)


def _homogeneous(patches: Sequence[loft.Patch]) -> list[Vec]:
    """Each patch's columns of homogeneous poles, at one degree, scaled so that the weight goes on
    from one patch to the next."""
    out: list[Vec] = []
    degree = max(p.poles.shape[1] for p in patches) - 1
    for p in patches:
        columns = loft.elevate(np.moveaxis(_rows(p.poles, p.weights), 1, 0), degree)
        if out:
            columns = columns * (out[-1][-1, 0, 3] / columns[0, 0, 3])
        out.append(columns)
    return out


def _polar(columns: Vec, low: float, high: float, at: Sequence[float]) -> Vec:
    """The polar form of one Bezier span at as many arguments as its degree."""
    for t in at:
        f = (t - low) / (high - low)
        columns = (1.0 - f) * columns[:-1] + f * columns[1:]
    return columns[0]


def _poles(spans: Sequence[Vec], knots: Sequence[float], repeats: Sequence[int]) -> Vec:
    """The B-spline's poles from its Bezier spans: each is the polar form, at the knots it lies
    between, of the widest span among them."""
    degree = len(spans[0]) - 1
    whole = np.repeat(np.array(knots), repeats)
    out = []
    for i in range(len(whole) - degree - 1):
        at = whole[i + 1 : i + degree + 1]
        first = min(int(np.searchsorted(knots, at[0])), len(spans) - 1)
        last = max(int(np.searchsorted(knots, at[-1])), first + 1)
        k = max(range(first, last), key=lambda j: knots[j + 1] - knots[j])
        out.append(_polar(spans[k], knots[k], knots[k + 1], [float(t) for t in at]))
    return np.array(out)


def _spans(poles: Vec, knots: Sequence[float], repeats: Sequence[int]) -> list[Vec]:
    """The Bezier spans of a B-spline, by de Boor's algorithm for the polar form."""
    whole = np.repeat(np.array(knots), repeats)
    degree = repeats[0] - 1
    out = []
    for lo, hi in zip(knots, knots[1:], strict=False):
        top = int(np.searchsorted(whole, lo, side="right")) - 1
        columns = []
        for j in range(degree + 1):
            at = [hi] * j + [lo] * (degree - j)
            d = list(poles[top - degree : top + 1])
            for r, t in enumerate(at, start=1):
                for i in range(degree, r - 1, -1):
                    a, b = whole[top - degree + i], whole[top + 1 + i - r]
                    d[i] = ((b - t) * d[i - 1] + (t - a) * d[i]) / (b - a)
            columns.append(d[degree])
        out.append(np.array(columns))
    return out


def _apart_m(a: Vec, b: Vec) -> float:
    """The farthest two Bezier spans' surfaces are apart, along every row of poles."""
    n = len(a) - 1
    basis = loft.bernstein_basis(n, COMPARED)
    one, other = (np.einsum("ij,jkl->ikl", basis, x) for x in (a, b))
    off = one[..., :-1] / one[..., -1:] - other[..., :-1] / other[..., -1:]
    return float(np.linalg.norm(off, axis=2).max())


def join(patches: Sequence[loft.Patch]) -> Surface | None:
    """The patches that follow one another around one piece, as one surface; None where no B-spline
    with continuous tangents is the same surface."""
    knots = [p.v_range[0] for p in patches] + [patches[-1].v_range[1]]
    found = _join(_homogeneous(patches), knots)
    if found is None:
        return None
    poles, repeats = np.moveaxis(found[0], 1, 0), found[1]
    return Surface(poles[..., :-1] / poles[..., -1:], poles[..., -1], tuple(knots), tuple(repeats))


def curve(poles: Sequence[Vec], weights: Sequence[Vec], knots: Sequence[float]) -> Surface | None:
    """The Bezier spans of one curve, their poles rows of coordinates (m), as one B-spline, a
    surface of one row; None where none with a continuous tangent is the same curve."""
    spans = [_rows(p, w)[:, None, :] for p, w in zip(poles, weights, strict=True)]
    found = _join(spans, knots)
    if found is None:
        return None
    row = np.moveaxis(found[0], 1, 0)
    return Surface(row[..., :-1] / row[..., -1:], row[..., -1], tuple(knots), tuple(found[1]))


def _join(spans: Sequence[Vec], knots: Sequence[float]) -> tuple[Vec, list[int]] | None:
    """The homogeneous poles of the B-spline these Bezier spans are, and its knots' repeats."""
    degree = len(spans[0]) - 1
    for smooth in SMOOTHNESS:
        inner = degree - smooth
        if inner < 1:
            continue
        repeats = [degree + 1, *[inner] * (len(spans) - 1), degree + 1]
        poles = _poles(spans, knots, repeats)
        if float(poles[..., -1].min()) <= 0.0:
            continue
        made = _spans(poles, knots, repeats)
        if max(_apart_m(a, b) for a, b in zip(made, spans, strict=True)) <= SAME_SURFACE_M:
            return poles, repeats
    return None


def runs(patches: Sequence[loft.Patch]) -> list[list[loft.Patch]]:
    """The patches in order, those that follow one another on one piece together."""
    out: list[list[loft.Patch]] = []
    for p in patches:
        last = out[-1][-1] if out else None
        follows = last is not None and (last.span, last.piece) == (p.span, p.piece)
        if follows and last is not None and last.v_range[1] == p.v_range[0]:
            out[-1].append(p)
        else:
            out.append([p])
    return out
