"""The OML's control net, ready for FreeCAD: every exact patch of the symmetry cell, in mm.

This is the one place lengths cross from the construction's SI to FreeCAD's millimeters (oml.md
section 2.5). Everything the FreeCAD side needs is plain data, lists of numbers, so that it crosses
the geometry bridge without any object of this side's: the cell's patches (the loft's and the
edge, sharp and round end caps'), the mirror planes to repeat the cell by, where an end that is
not a point is closed by a planar face (oml.md section 3.3 items 5, 11 and 12), and the copies to
make of the finished body (section 3.2), after it is placed by its location and rotation, composed
up its chain of parents (section 2.1). A round run of circles carries, in place of its loft's patches,
its outline on one side of its axis, which FreeCAD revolves, and the patches of any end cap, which
FreeCAD closes and fuses to it (section 3.9); a pod and a revolved cross-section carry their outline
the same way, with no caps (sections 3.11 and 3.9). A Cobra carries its fitted surfaces, whole, with
their knots (section 3.11). The FreeCAD side is
`src/Fuselage/freecad/oml_solid.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from oml import approximate as ap
from oml import caps, cobra_fit, joined, loft, pod, revolved, stack
from oml import definition as od
from oml import placement as pl

MM_PER_M = 1000.0
#: How close, in m, a patch edge's poles must lie to the plane through the axis to be the outline:
#: far above the patches' rounding, far below any shape.
OUTLINE_PLANE_TOL_M = 1e-12

#: The most a surface's largest weight may be of its smallest. FreeCAD's Booleans return nothing,
#: without an error, for a valid solid whose faces' weights are too uneven: one body cut correctly at
#: a ratio of 300 and gave an empty result at 1000 (oml.md section 3.3 item 13).
MAX_WEIGHT_RATIO = 100.0
#: The two halves a surface that is too uneven is divided into, as fractions of its parameter.
HALVES = ((0.0, 0.5), (0.5, 1.0))

#: A fitted surface's inner knots are repeated three times, so it is continuous in curvature there.
INNER_REPEATS = 3

#: The closures FreeCAD closes with a planar face in the end station's own plane (section 3.3
#: item 11): an end OpenVSP leaves open is closed too, since the FreeCAD OML must be a solid.
PLANAR_CLOSURES = (od.ClosureType.OPEN, od.ClosureType.FLAT, od.ClosureType.POINT)


def _scaled_section(s: od.Section, u: float) -> od.Section:
    if isinstance(s, od.Point):
        return s
    if isinstance(s, od.Circle):
        return od.Circle(s.diameter_m * u)
    if isinstance(s, od.RoundedRectangle):
        return replace(
            s,
            width_m=s.width_m * u,
            height_m=s.height_m * u,
            corner_radius_m={c: r * u for c, r in s.corner_radius_m.items()},
        )
    if isinstance(s, od.Airfoil):
        return replace(s, chord_m=s.chord_m * u)  # the rest are fractions of the chord
    if isinstance(s, od.SpiralRoundedRectangle):
        return od.SpiralRoundedRectangle(
            s.width_m * u,
            s.height_m * u,
            {c: r * u for c, r in s.corner_radius_m.items()},
            {c: t * u for c, t in s.transition_length_m.items()},
        )
    return replace(s, width_m=s.width_m * u, height_m=s.height_m * u)


def _times(v: tuple[float, float, float], u: float) -> tuple[float, float, float]:
    return v[0] * u, v[1] * u, v[2] * u


def scaled(definition: od.Segment, u: float) -> od.Segment:
    """The segment at unit size `u`: every length times `u`. Angles, and strengths and
    curvatures, which are multiples of each station's length scale (section 2.5), are unchanged, so
    the scaled body is the original scaled exactly."""
    if u <= 0.0:
        raise ValueError(f"a unit size must be > 0, not {u!r}")
    if isinstance(definition.kind, od.Ellipsoid):
        radii = tuple(r * u for r in definition.kind.radii_m)
        return replace(definition, kind=od.Ellipsoid((radii[0], radii[1], radii[2])))
    if isinstance(definition.kind, od.Pod):
        return replace(
            definition, kind=replace(definition.kind, length_m=definition.kind.length_m * u)
        )
    if isinstance(definition.kind, od.Cobra):
        c = definition.kind
        lengths = {f: getattr(c, f) * u for f in od.COBRA_FIELDS if f not in od.COBRA_POWERS}
        return replace(definition, kind=replace(c, **lengths))
    limits = definition.limits
    if limits is not None:
        limits = od.Limits(limits.min_corner_radius_m * u, limits.max_setback_m * u)
    if isinstance(definition.kind, od.Revolved):
        k = definition.kind
        diameter = None if k.diameter_m is None else k.diameter_m * u
        k = replace(k, section=_scaled_section(k.section, u), diameter_m=diameter)
        return replace(definition, kind=k, limits=limits)
    stations = tuple(
        replace(
            st,
            x_m=st.x_m * u,
            y_m=st.y_m * u,
            z_m=st.z_m * u,
            section=_scaled_section(st.section, u),
            delta_m=None if st.delta_m is None else _times(st.delta_m, u),
        )
        for st in definition.stations
    )
    return replace(definition, stations=stations, limits=limits)


def _plain(patch: loft.Patch) -> dict:
    return {
        "span": patch.span,
        "piece": patch.piece,
        "poles": (patch.poles * MM_PER_M).tolist(),
        "weights": patch.weights.tolist(),
    }


def _halves(patch: loft.Patch) -> tuple[loft.Patch, loft.Patch]:
    """The patch cut in two at the middle of its parameter around the body: the same surface."""
    rows = np.concatenate([patch.poles * patch.weights[..., None], patch.weights[..., None]], -1)
    (lo, hi), middle = patch.v_range, sum(patch.v_range) / 2
    made = []
    for part, v_range in zip(HALVES, ((lo, middle), (middle, hi)), strict=True):
        cut = np.moveaxis(loft.subdivide(np.moveaxis(rows, 1, 0), *part), 0, 1)
        weights = cut[..., 3]
        made.append(
            replace(
                patch,
                v_range=v_range,
                poles=cut[..., :3] / weights[..., None],
                weights=weights / weights.max(),
            )
        )
    return made[0], made[1]


def _even(weights: np.ndarray) -> bool:
    return float(weights.max() / weights.min()) <= MAX_WEIGHT_RATIO


def _surfaces(run: Sequence[loft.Patch]) -> list[dict]:
    """The patches on one piece, as few surfaces as hold them exactly with even weights."""
    if len(run) == 1:
        if _even(run[0].weights):
            return [_plain(run[0])]
        first, second = _halves(run[0])
        return _surfaces([first]) + _surfaces([second])
    one = joined.join(run)
    if one is None:
        return [s for p in run for s in _surfaces([p])]
    if not _even(one.weights):
        middle = (run[0].v_range[0] + run[-1].v_range[1]) / 2
        k = min(range(1, len(run)), key=lambda j: abs(run[j].v_range[0] - middle))
        return _surfaces(run[:k]) + _surfaces(run[k:])
    rows = one.poles.shape[0]
    return [
        {
            "poles": (one.poles * MM_PER_M).tolist(),
            "weights": one.weights.tolist(),
            "knots": [[0.0, 1.0], list(one.knots)],
            "repeats": [[rows, rows], list(one.repeats)],
        }
    ]


def surfaces(patches: Sequence[loft.Patch]) -> list[dict]:
    """The patches as plain data, in mm, those on one piece of a section joined into one surface
    (`joined`), which carries its knots and how often each repeats, along the body and around it.
    A surface whose weights are too uneven for FreeCAD to cut is divided (`MAX_WEIGHT_RATIO`)."""
    return [s for run in joined.runs(patches) for s in _surfaces(run)]


def cell_patches(definition: od.Segment) -> list[loft.Patch]:
    """Every patch of the symmetry cell, in m, in the segment's frame: the loft's, then the end
    caps'. A loop has no ends, so none. Refused where the loft folds over itself."""
    out = loft.loft(definition)
    loft.refuse_folds(definition, out)
    for end in (caps.FIRST_END, caps.LAST_END):
        out += caps.cell_cap_patches(definition, end)
    return stack.placed(definition, out)


def outline(definition: od.Segment) -> list[dict]:
    """A round segment's outline (oml.md section 3.9): for each span, the exact rational edge of
    the loft that lies in the plane through the axis parallel to z = 0, on the side of +y, in mm.

    Every circle is laid out from that direction, so each span has a patch edge there; with no
    mirror plane through it, the span's first and last pieces both end on it, and either serves.
    Revolved about the axis, the outline is the loft's whole surface, since a round segment's loft
    is the same in every direction about its axis (`od.round_refusal`)."""
    y0, z0 = definition.stations[0].y_m, definition.stations[0].z_m
    found: dict[int, dict] = {}
    for patch in loft.loft(definition):
        if patch.span in found:
            continue
        for column in (0, patch.poles.shape[1] - 1):
            poles = patch.poles[:, column, :]
            on_plane = np.all(np.abs(poles[:, 2] - z0) <= OUTLINE_PLANE_TOL_M)
            if on_plane and np.all(poles[:, 1] - y0 >= -OUTLINE_PLANE_TOL_M):
                found[patch.span] = {
                    "poles": (poles * MM_PER_M).tolist(),
                    "weights": patch.weights[:, column].tolist(),
                }
                break
    spans = len(definition.stations) - 1
    if sorted(found) != list(range(spans)):
        raise ValueError(
            f"{definition.name!r}: no outline edge found in spans "
            f"{sorted(set(range(spans)) - set(found))}"
        )
    return [found[i] for i in range(spans)]


def round_caps(definition: od.Segment) -> list[dict]:
    """A round segment's end caps (oml.md section 3.9, OQ-DES-OML65): for each end with an edge,
    sharp or round cap, its patches inside the symmetry cell and the x of the end station it
    closes, in mm. The cap is not round about the axis in general, so FreeCAD builds it from its
    patches rather than revolving it."""
    out = []
    for end in (caps.FIRST_END, caps.LAST_END):
        patches = caps.cell_cap_patches(definition, end)
        if patches:
            x_mm = definition.stations[end].x_m * MM_PER_M
            out.append({"x_mm": x_mm, "patches": surfaces(patches)})
    return out


def flat_ends(definition: od.Segment) -> list[dict]:
    """The plane of each end that is not a point and not a protruding cap, which a planar face
    closes: a point of it, in mm, and its normal. A loop has none."""
    out: list[dict] = []
    if definition.stack is od.StackPolicy.LOOP:
        return out
    places = pl.stations(definition)
    for end in (caps.FIRST_END, caps.LAST_END):
        st = definition.stations[end]
        if not isinstance(st.section, od.Point) and st.closure.type in PLANAR_CLOSURES:
            turn, at = places[end]
            out.append({"point": (at * MM_PER_M).tolist(), "normal": turn[:, 0].tolist()})
    return out


def control_net(definition: od.Segment, u: float = 1.0, placement: tuple | None = None) -> dict:
    """The segment at unit size `u` as plain data for `oml_solid.build`, in mm. Its copies are
    reflections and rotations about the model's origin, so they need no scaling. A round segment
    carries its outline and axis and, for each capped end, the cap's patches and the end's x; and
    no loft patches. `placement` is where the segment sits in the model (`placement.placement`),
    its translation scaled by `u` with every other length; None leaves it where its stations are."""
    body = scaled(definition, u)
    copies = body.copies
    if isinstance(body.kind, od.Pod):
        turned = {"outline": pod_outline(body.kind), "axis_mm": [0.0, 0.0], "caps": []}
    elif isinstance(body.kind, od.Revolved):
        turned = {
            "outline": revolved_outline(body.kind, body.name),
            "axis_mm": [0.0, 0.0],
            "caps": [],
            "ring": body.kind.mode is od.RevolvedMode.FLOW_THROUGH,
        }
    elif body.round:
        first = body.stations[0]
        turned = {
            "outline": outline(body),
            "axis_mm": [first.y_m * MM_PER_M, first.z_m * MM_PER_M],
            "caps": round_caps(body),
        }
    else:
        turned = None
    return {
        "name": body.name,
        "round": turned,
        "ellipsoid": (
            {"radii_mm": [r * MM_PER_M for r in body.kind.radii_m]}
            if isinstance(body.kind, od.Ellipsoid)
            else None
        ),
        "placement": _placement(placement, u),
        "splines": cobra_splines(body.kind) if isinstance(body.kind, od.Cobra) else [],
        "patches": []
        if body.kind is not None or turned is not None
        else surfaces(cell_patches(body)),
        "mirror_normals": [list(p.normal) for p in body.mirror_planes],
        "flat_ends": _ends_to_close(body),
        "copies": {
            "planes": [list(n) for n in copies.planes],
            "axis": None if copies.axis is None else list(copies.axis),
            "axis_count": copies.axis_count,
        },
    }


def _ends_to_close(body: od.Segment) -> list[dict]:
    if isinstance(body.kind, od.Cobra):
        return cobra_flat_end(body.kind)
    return [] if body.kind is not None else flat_ends(body)


def cobra_splines(c: od.Cobra) -> list[dict]:
    """A Cobra's whole surface (oml.md section 3.11), in mm: the quarters on the side of +y that
    `cobra_fit` gives and their images in y = 0, each a B-spline surface with the knots and the
    times each is repeated along the body and across it. The knots are lengths, in mm."""
    out = []
    for q in cobra_fit.fit(c).quarters:
        knots, repeats = [], []
        for values, degree in ((q.along, ap.DEGREE), (q.across, q.degree_across)):
            knots.append((values * MM_PER_M).tolist())
            inner = [INNER_REPEATS] * (len(values) - 2)
            repeats.append([degree + 1, *inner, degree + 1])
        for side in (1.0, -1.0):
            out.append(
                {
                    "poles": (q.poles * MM_PER_M * np.array([1.0, side, 1.0])).tolist(),
                    "weights": [q.weights.tolist()] * len(q.poles),
                    "knots": knots,
                    "repeats": repeats,
                }
            )
    return out


def cobra_flat_end(c: od.Cobra) -> list[dict]:
    """The plane of a Cobra's aft face, which closes it where the aft end is neither a point nor an
    edge."""
    height = c.aft_upper_radius_m + c.aft_lower_radius_m
    if c.aft_y_radius_m == 0.0 or height == 0.0:
        return []
    x_mm = (c.nose_x_radius_m + c.aft_length_m) * MM_PER_M
    return [{"point": [x_mm, 0.0, 0.0], "normal": [1.0, 0.0, 0.0]}]


def pod_outline(p: od.Pod) -> list[dict]:
    """A pod's outline (oml.md section 3.11) as the round segment's is carried: its two cubic
    Bezier spans in the plane z = 0 on the side of +y, in mm, each weight 1. Both ends lie on the
    axis, so FreeCAD closes the outline by the axis alone."""
    return [
        {
            "poles": [[x * MM_PER_M, r * MM_PER_M, 0.0] for x, r in span],
            "weights": [1.0] * len(span),
        }
        for span in pod.outline_m(p)
    ]


def revolved_outline(kind: od.Revolved, name: str) -> list[dict]:
    """A revolved cross-section's outline (oml.md section 3.9) as the round segment's is carried:
    its spans in the plane z = 0 on the side of +y, in mm, exact. Those of a superellipse's fitted
    quarter are one curve, which carries its knots and how often each repeats."""
    out = []
    for run in revolved.runs(revolved.outline(kind, name)):
        one = None
        if len(run) > 1:
            knots = [s.stretch[0] for s in run if s.stretch] + [1.0]
            one = joined.curve([s.poles for s in run], [s.weights for s in run], knots)
        if one is None:
            out += [_outline_curve(s.poles, s.weights) for s in run]
        else:
            out.append(
                _outline_curve(one.poles[0], one.weights[0])
                | {"knots": list(one.knots), "repeats": list(one.repeats)}
            )
    return out


def _outline_curve(poles: np.ndarray, weights: np.ndarray) -> dict:
    return {
        "poles": [[x * MM_PER_M, r * MM_PER_M, 0.0] for x, r in poles],
        "weights": weights.tolist(),
    }


def _placement(placement: tuple | None, u: float) -> dict | None:
    """The placement as plain data: its rotation matrix and its translation in mm at unit size
    `u`; None where it leaves the segment where it is."""
    if placement is None or pl.is_identity(placement):
        return None
    rotation, translation = placement
    return {
        "matrix": rotation.tolist(),
        "translation_mm": (translation * u * MM_PER_M).tolist(),
    }


def definition_nets(definition: od.Definition, u: float = 1.0) -> list[dict]:
    """A control net for each segment, at unit size `u`, each placed where it sits in the model,
    for `oml_solid.build_definition`, which builds each with its copies and fuses them (oml.md
    sections 2.1 and 3.2)."""
    return [
        control_net(segment, u, pl.placement(definition, segment))
        for segment in definition.segments
    ]


def cowl_segment(definition: od.Definition) -> od.Segment:
    """The one segment, without copies, that the cowls are cut from. Where segments or copies meet,
    the fused surface has creases, and how the cowls take them is open (cowl.md OQ-DES-CW44), so a
    definition of several segments or with copies is refused, naming it."""
    if len(definition.segments) != 1 or definition.segments[0].copies != od.NO_COPIES:
        raise ValueError(
            f"{definition.name!r} holds {len(definition.segments)} segments or has copies; the "
            "cowls are cut from a body of one segment without copies until cowl.md OQ-DES-CW44 "
            "is decided"
        )
    return definition.segments[0]
