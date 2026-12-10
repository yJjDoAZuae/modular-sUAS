"""`cowl_interior._chain`: a cell section's arc edges joined into one open run (oml.md IP-OML-26).

The earlier version grew its run at its tail only and read the tail from the last edge's
`Vertexes[-1]`. Two defects followed, and both stopped shells on the exact OML blank:

- `Edge.reversed()` keeps its vertices in their original order, so after appending a reversed edge
  the tail read back was the end already joined, and the chain stalled. This refused the tail
  shell's first station at `U` = 4.
- A run grown only at its tail never reaches the edges before its first edge, which is the case
  whenever a slice's wire starts mid-arc.

The arc used here is a "D"'s top: four straight edges, one of them 0.0057 mm long, as the corner
edge at `U` = 4 is. Lengths are the kernel's millimeters.
"""

import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "Fuselage" / "tools"))

from conftest import requires_freecad  # noqa: E402

pytestmark = requires_freecad

#: The arc's length in millimeters: 8 + 0.0057 + 19.9943 + 8.
ARC_LENGTH_MM = 36.0

#: How far the chained wire's length may sit from the arc's, in millimeters: rounding.
LENGTH_TOL_MM = 1.0e-9


def _arc(App, Part):
    """The four edges along the run, and the same four built against it."""
    pts = [
        App.Vector(10, 0, 0),
        App.Vector(10, 8, 0),
        App.Vector(9.9943, 8, 0),
        App.Vector(-10, 8, 0),
        App.Vector(-10, 0, 0),
    ]
    along = [Part.makeLine(pts[i], pts[i + 1]) for i in range(4)]
    against = [Part.makeLine(pts[i + 1], pts[i]) for i in range(4)]
    return pts, along, against


def _assert_one_open_run(Part, run, pts):
    wire = Part.Wire(run)
    assert len(run) == 4
    assert not wire.isClosed()
    assert abs(wire.Length - ARC_LENGTH_MM) < LENGTH_TOL_MM
    ends = {
        tuple(round(c, 9) for c in v.Point)
        for v in (wire.OrderedVertexes[0], wire.OrderedVertexes[-1])
    }
    assert ends == {tuple(pts[0]), tuple(pts[-1])}


def test_cowl_chain_follows_a_reversed_edge(ci, App, Part):
    """An edge running against the run, built backward or as a `reversed()` copy, is joined."""
    pts, along, against = _arc(App, Part)
    _assert_one_open_run(Part, ci._chain([along[0], against[1], along[2], along[3]]), pts)
    _assert_one_open_run(Part, ci._chain([along[0], along[1].reversed(), along[2], along[3]]), pts)


def test_cowl_chain_starts_mid_run(ci, App, Part):
    """A first edge from the middle of the arc: the run grows at its head as well as its tail."""
    pts, along, against = _arc(App, Part)
    _assert_one_open_run(Part, ci._chain([along[2], along[3], along[0], along[1]]), pts)
    _assert_one_open_run(Part, ci._chain([along[2], against[3], against[0], along[1]]), pts)


def test_cowl_chain_every_order_and_orientation(ci, App, Part):
    """All 384 orders and orientations of the four edges chain into the one open run."""
    pts, along, against = _arc(App, Part)
    failed = []
    for order in itertools.permutations(range(4)):
        for backward in itertools.product((False, True), repeat=4):
            edges = [against[i] if b else along[i] for i, b in zip(order, backward, strict=True)]
            wire = Part.Wire(ci._chain(edges))
            if wire.isClosed() or abs(wire.Length - ARC_LENGTH_MM) > LENGTH_TOL_MM:
                failed.append((order, backward))
    assert not failed, f"{len(failed)} of 384 failed, first {failed[0]}"
