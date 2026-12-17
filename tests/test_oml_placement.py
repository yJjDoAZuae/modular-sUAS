"""A segment's placement in the model (oml.md section 2.1; IP-OML-69): its own location and
rotations, composed up its chain of parents."""

import math

import numpy as np
import pytest
from oml import definition as od
from oml import placement as pl

#: A quarter turn, about which each axis's rotation is checked by where it sends another axis.
QUARTER_RAD = math.pi / 2


@pytest.mark.parametrize(
    ("rotation_rad", "x_to"),
    [
        ((0.0, 0.0, QUARTER_RAD), (0.0, 1.0, 0.0)),
        ((0.0, QUARTER_RAD, 0.0), (0.0, 0.0, -1.0)),
        ((QUARTER_RAD, QUARTER_RAD, 0.0), (0.0, 1.0, 0.0)),
    ],
)
def test_oml_placement_rotation_order_is_openvsp(rotation_rad, x_to):
    """The rotations turn about z first, then y, then x, of the fixed axes, right-handed, as
    OpenVSP's do (measured exact to 1e-14 m, oml64_placement.csv)."""
    assert pl.rotation_matrix(rotation_rad) @ pl.X_AXIS == pytest.approx(x_to, abs=1e-15)


def _segment(name: str, location_m, rotation_rad, parent=None) -> od.Segment:
    return od.Segment(
        name=name,
        stations=(),
        mirror_planes=(),
        limits=None,
        points_round=17,
        location_m=location_m,
        rotation_rad=rotation_rad,
        parent=parent,
    )


def test_oml_placement_composes_up_the_parents():
    """A grandchild's placement is its grandparent's, then its parent's, then its own: a point of
    the grandchild's frame lands where placing it three times over puts it."""
    a = _segment("a", (0.1, 0.2, 0.3), (0.3, -0.1, 0.2))
    b = _segment("b", (0.05, 0.0, -0.02), (0.0, 0.4, 0.0), parent="a")
    c = _segment("c", (0.0, 0.01, 0.0), (-0.2, 0.0, 0.5), parent="b")
    definition = od.Definition("abc", (a, b, c), None)
    r, t = pl.placement(definition, c)
    p = np.array((0.02, -0.03, 0.04))
    by_hand = p
    for sg in (c, b, a):
        by_hand = pl.rotation_matrix(sg.rotation_rad) @ by_hand + np.array(sg.location_m)
    assert r @ p + t == pytest.approx(by_hand, abs=1e-15)


def test_oml_placement_of_unplaced_segment_is_identity():
    """A segment with no location, rotation or parent stays where its stations put it."""
    sg = _segment("o", (0.0,) * 3, (0.0,) * 3)
    assert pl.is_identity(pl.placement(od.Definition("one", (sg,), None), sg))
