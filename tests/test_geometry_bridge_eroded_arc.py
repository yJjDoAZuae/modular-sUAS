"""The exact erosion must erode the real nose sections the retired `eroded_arc` ladder ran out on.

Found 2026-11-26 by the IP-FC-152 survey. On a `nose_cowl_shell` at `U` = 3, the wall check's
rib-gap measurement raised P3 at z = -83.9998 mm: `makeOffset2D` refused the refit at all three
rungs of the then-shipped ladder (524, 1048 and 2096 points on a 131.097 mm arc). A scan of the
same cell found three more such stations within 0.1 mm of it. Those four are pinned here.

The refusal was deterministic but chaotic in the station's position (a 1e-12 mm move of the slice
flipped it), so a synthetic section would be a different draw; the real cell body is built
instead. It takes about 4 s, against minutes for the shelled part, and the body is all the
erosion is ever handed.

**Since oml.md IP-OML-28 the erosion is `eroded_arc_exact`** (OQ-DES-OML25, alternative 6), which
moves points on the exact patches instead of offsetting a fitted curve, and the `makeOffset2D`
ladder these stations defeated is gone. Until then this test was a strict xfail waiting on
OQ-DES-CW37's choice of ladder. It now pins that the construction which replaced the ladder
erodes every one of them.

See doc/design/oml.md OQ-DES-OML25 and doc/design/cowl.md OQ-DES-CW37.
"""

import contextlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "Fuselage" / "tools"))

from conftest import requires_freecad  # noqa: E402
from geometry_bridge.remote_errors import PreconditionFailed  # noqa: E402

pytestmark = requires_freecad

#: The swept size at which the retired ladder ran out.
U = 3.0

#: The nose's wall thickness at that `U`, in meters -- the `Inset` the shelled build reports
#: (0.6000 mm in the survey log), so the erosion here is the one the check performed.
WALL_M = 0.6e-3

#: The stations, in millimeters, at which every rung of the retired ladder was refused. Millimeters
#: because they are kernel slice heights copied from the scan; converted at the call.
EXHAUSTED_Z_MM = (-83.9998, -83.9997, -83.9995, -83.8998)


def _literal_rows(params):
    """The plain-number rows of a `PARAMS` list -- `parameters._literals`, applied this side.

    `parameters` is not on the worker's module allow-list and does not need to be: the rows cross
    the bridge by value, and the filter is a pure one, so widening the worker for it would trade a
    production boundary for a test's convenience.
    """
    out = {}
    for alias, value in params:
        text = str(value).strip()
        if text.startswith("="):
            continue
        with contextlib.suppress(ValueError):
            out[alias] = float(text)
    return out


@pytest.fixture
def nose_body(fc):
    """The un-mirrored `nose_cowl` cell body at `U` = 3, as the build's own tree emits it.

    `cowl_tree.emit`'s three steps, written out, because `emit` takes the builder as a function
    and a function does not cross the bridge as an argument.
    """
    App = fc.module("FreeCAD")
    cowl_tree = fc.module("cowl_tree")
    corner_common = fc.module("corner_common")
    params = cowl_tree.PARAMS_NOSE_COWL_SHELL
    doc = App.newDocument("cw37_nose_u3")
    cowl_tree.C._SEEN.clear()
    corner_common.build_sheet(doc, params, dict(_literal_rows(params), U=U))
    cowl_tree.nose_cowl(doc)
    doc.recompute()
    return cowl_tree.pieces(doc)[0].Shape


def test_the_nose_at_u3_erodes_where_the_retired_ladder_ran_out(nose_body, ci):
    planes = ci.cell_boundary_planes(nose_body)
    refused = []
    for z_mm in EXHAUSTED_Z_MM:
        z_m = z_mm / 1000.0
        wires = ci._slice_wires(nose_body, z_m)
        assert len(wires) == 1, f"z = {z_mm:.4f} mm sections into {len(wires)} loops"
        arc, p_start, p_end, flip = ci.open_arc(wires[0], planes)
        try:
            xy_m = ci.eroded_arc_exact(nose_body, arc, WALL_M, z_m, p_start, p_end, flip)
        except PreconditionFailed:
            refused.append(z_mm)
            continue
        assert len(xy_m) >= 2
    assert refused == [], f"eroded_arc_exact refused at z = {refused} mm"
