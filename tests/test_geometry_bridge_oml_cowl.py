"""oml.md IP-OML-18: the cowls build on the exact OML solid, and their walls erode on it.

`cowl_tree.blank` takes the solid `oml_solid.from_definition` builds from `oml/nose.toml` or
`oml/tail.toml`, in millimeters at `U` = 1, and scales it by `U` (the sheet's
`oml_scale_m_per_mm` is 1e-3 in every configuration). These tests pin three things at each size
the cowl construction is exercised at:

- the blank in the document is the definition's solid scaled by `U`, and nothing else;
- the outer cowl built on it is one valid solid;
- the exact erosion (`eroded_arc_exact`) is not refused at the cell body's first, middle and last
  stations. The first station of the tail at `U` = 4, 0.0028 mm from the end face, is the one
  `_chain` stalled on before IP-OML-26, and the tail's first station at `U` = 1 is the one
  `makeOffset2D` refused (OQ-DES-OML25).

The shells themselves, minutes to most of an hour each, are built by `check_cowl_u_sweep.py`, the
whole-part report; the parts here take seconds.
"""

import contextlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "Fuselage" / "tools"))

from conftest import requires_freecad  # noqa: E402

pytestmark = requires_freecad

#: The sizes built: the reference, the size at which the partition check misread (IP-OML-27), and
#: the largest swept size, at which `_chain` stalled (IP-OML-26).
SIZES = (1.0, 1.5, 4.0)

#: Each cowl, its parameter list, its builder and its definition file.
KINDS = {
    "nose": ("PARAMS_NOSE_COWL", "nose_cowl"),
    "tail": ("PARAMS_TAIL", "tail_cowl"),
}

#: The wall thickness at `U` = 1, in meters. The erosion is tried at the wall each size is built
#: with, which scales with `U`.
WALL_M = 0.6e-3

#: How far the blank's extent may sit from the definition's scaled, in millimeters per unit of
#: `U`: the optimal bounding box is computed to about 1e-7 mm, so this is rounding with margin.
EXTENT_TOL_MM = 1.0e-5

#: How far the blank's tessellated volume may sit from `U` cubed times the definition's, relative.
#: Both are meshed at the same absolute deflection, so the larger solid's error is relatively
#: smaller; 1e-4 is above either at these sizes.
VOLUME_TOL = 1.0e-4


def _literal_rows(params):
    """The plain-number rows of a `PARAMS` list, as `test_geometry_bridge_eroded_arc` reads them."""
    out = {}
    for alias, value in params:
        text = str(value).strip()
        if text.startswith("="):
            continue
        with contextlib.suppress(ValueError):
            out[alias] = float(text)
    return out


def _build(fc, kind, u):
    """`(doc, tip)`: a document holding `kind`'s outer cowl at `u`, and the finished part.

    Built per test, not cached: the bridge closes every document after each test. A build is
    about 2 s.
    """
    App = fc.module("FreeCAD")
    cowl_tree = fc.module("cowl_tree")
    params_name, builder = KINDS[kind]
    params = getattr(cowl_tree, params_name)
    doc = App.newDocument(f"oml_cowl_{kind}_{str(u).replace('.', '_')}")
    # `cowl_tree.emit`'s steps written out: a function does not cross the bridge as an argument.
    cowl_tree.C._SEEN.clear()
    fc.module("corner_common").build_sheet(doc, params, dict(_literal_rows(params), U=u))
    tip = getattr(cowl_tree, builder)(doc)
    doc.recompute()
    return doc, tip


def _extent(box):
    return (box.XLength, box.YLength, box.ZLength)


@pytest.mark.parametrize("u", SIZES)
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_oml_cowl_builds_at_each_U(fc, ci, kind, u):
    """The blank is the definition's solid scaled by `U`, and the outer cowl is one valid solid."""
    doc, tip = _build(fc, kind, u)
    # `oml_blank` is reached through `cowl_interior`, which imports it, rather than by widening
    # the worker's module allow-list for a test.
    oml_solid, oml_blank = fc.module("oml_solid"), ci.oml_blank
    blank = doc.getObject("Blank").Shape
    exact = oml_solid.from_definition(kind)
    got, want = _extent(blank.optimalBoundingBox()), _extent(exact.optimalBoundingBox())
    worst = max(abs(g - u * w) for g, w in zip(got, want, strict=True))
    assert worst < EXTENT_TOL_MM * u, f"blank extent {got} against {u} x {want}"
    ratio = oml_blank.volume_m3(blank) / (u**3 * oml_blank.volume_m3(exact))
    assert abs(ratio - 1.0) < VOLUME_TOL, (
        f"blank volume is {ratio:.6f} of U^3 times the definition's"
    )
    assert tip.Shape.isValid()
    assert len(tip.Shape.Solids) == 1


@pytest.mark.parametrize("u", SIZES)
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_oml_cowl_offsets_not_refused(fc, ci, kind, u):
    """The exact erosion is not refused at the cell body's first, middle and last stations."""
    body = fc.module("cowl_tree").pieces(_build(fc, kind, u)[0])[0].Shape
    planes = ci.cell_boundary_planes(body)
    lo_m, hi_m = ci.z_extent(body)
    for z_m in (lo_m + ci.END_INSET_M, 0.5 * (lo_m + hi_m), hi_m - ci.END_INSET_M):
        wires = ci._slice_wires(body, z_m)
        assert len(wires) == 1, f"z = {z_m * 1e3:.4f} mm sections into {len(wires)} loops"
        arc, p_start, p_end, flip = ci.open_arc(wires[0], planes)
        xy_m = ci.eroded_arc_exact(body, arc, WALL_M * u, z_m, p_start, p_end, flip)
        assert len(xy_m) >= 400
