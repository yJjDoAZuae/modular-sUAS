"""OpenVSP's edge, sharp and round end caps on the FreeCAD section (oml.md section 3.3 item 12;
IP-OML-25), measured on their exact patches. FreeCAD is not needed: test_oml_solid builds them.
"""

import math

import numpy as np
import pytest
from oml import caps, loft
from oml import definition as od

Y0Z0 = (
    '[[segment.mirror_plane]]\nname = "y0"\nnormal = [0.0, 1.0, 0.0]\n'
    '[[segment.mirror_plane]]\nname = "z0"\nnormal = [0.0, 0.0, 1.0]\n'
)
RECT = 'type = "rounded_rectangle", width_m = 0.1, height_m = 0.06, corner_radius_m = 0.01'


def _capped(closure: str, section: str = RECT, planes: str = Y0Z0) -> od.Segment:
    text = f'format = 1\nname = "Capped"\n[[segment]]\nname = "Capped"\n\n[segment.tessellation]\npoints_round = 17\n{planes}'
    for i, x in enumerate((0.0, 0.1)):
        text += f'[[segment.station]]\nname = "s{i}"\nx_m = {x}\nsection = {{ {section} }}\n'
        if i:
            text += "points_along = 10\n"
        if i == 0:
            text += f"closure = {{ {closure} }}\n"
        text += (
            f"[segment.station.controls.{'next' if i == 0 else 'previous'}.all_sides]\n"
            "angle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
        )
    return od.only_segment(od.parse(text, "capped.toml"))


def _recipe_x(kind: str, z: float, length: float, strength: float, half: float = 0.03) -> float:
    """x of the decided profile at height z, on the slice through the side midpoints, for a body
    leaving its first station along +x across a gap of 2 `half` (oml.md section 3.8)."""
    a = abs(z) / half
    if kind == "round":
        return -length * half * math.sqrt(max(0.0, 1 - a * a))
    if kind == "edge":
        return -length * half * (1 - a)
    s = math.sqrt(max(0.0, 1 - a))  # the quadratic's |z| / half = 1 - s^2
    return -(2 * s * (1 - s) * strength * length * half + s * s * length * half)


@pytest.mark.parametrize(
    "closure",
    [
        'type = "edge"',
        'type = "edge", length = 0.5',
        'type = "sharp", strength = 0.25',
        'type = "sharp", length = 1.5, strength = 1.0',
        'type = "round"',
        'type = "round", length = 0.5',
    ],
)
def test_oml_cap_profile_is_the_recipe(closure):
    """Where a pair is two points of the curve, the side midpoints, the cap's profile is the
    closure's own: a half-ellipse of depth L times half the gap for a round cap, straight lines to
    that depth for an edge cap, quadratics for a sharp one."""
    body = _capped(closure)
    c = body.stations[0].closure
    checked = 0
    for patch in caps.cap_patches(body, caps.FIRST_END):
        m = patch.poles.shape[1] - 1
        for j in (0, m):
            column = patch.poles[:, j, :]
            if np.max(np.abs(column[:, 1])) > 1e-15:
                continue
            for s in np.linspace(0, 1, 21):
                q = loft.patch_point(patch, s, j / m)
                want = _recipe_x(c.type.value, q[2], c.length, c.strength)
                assert abs(q[0] - want) < 1e-15
                checked += 1
    assert checked


def test_oml_cap_meets_the_section():
    """Each cap patch's edge at the station is the section's own pieces, control point for control
    point, so the cap joins the body exactly."""
    body = _capped('type = "round"')
    _, terms, _ = caps._end_station_terms(body, caps.FIRST_END)
    patches = caps.cap_patches(body, caps.FIRST_END)
    n = len(terms)
    for patch in patches:
        k = patch.piece if patch.piece < n else patch.piece - n
        top = patch.piece < n
        t = terms[n - 1 - k] if top else terms[k]
        c = t.c[::-1] if top else t.c
        w = t.w[::-1] if top else t.w
        row = patch.poles[0] if top else patch.poles[-1]
        assert np.max(np.abs(row - c / w[:, None])) < 1e-15


@pytest.mark.parametrize("closure", ['type = "open"', 'type = "flat"', 'type = "point"'])
def test_oml_cap_none_for_planar_ends(closure):
    """An open, flat or point end has no cap patches: FreeCAD closes it with a planar face."""
    assert caps.cap_patches(_capped(closure), caps.FIRST_END) == []


def test_oml_cap_refused_about_a_diagonal_plane():
    planes = '[[segment.mirror_plane]]\nname = "diagonal"\nnormal = [0.0, 0.7071067811865475, -0.7071067811865475]\n'
    with pytest.raises(caps.CapRefused, match="diagonal"):
        caps.cap_patches(
            _capped('type = "round"', RECT.replace("height_m = 0.06, ", ""), planes),
            caps.FIRST_END,
        )


def test_oml_cap_offset_refused_about_the_horizontal_plane():
    with pytest.raises(caps.CapRefused, match="offset"):
        caps.cap_patches(_capped('type = "edge", offset = 0.2'), caps.FIRST_END)


def test_oml_cap_asymmetric_section_refused():
    """A keystoned section is not mirrored top to bottom: its top and bottom sides differ in
    length and its corners turn by different angles, so their arcs carry different weights. A cap
    on it has no rule yet (section 3.3 item 12) and is refused, naming the station."""
    keystone = RECT + ", keystone = 0.3"
    with pytest.raises(caps.CapRefused, match="s0.*(mirrored|weights)"):
        caps.cap_patches(_capped('type = "round"', keystone, planes=""), caps.FIRST_END)


def test_oml_cap_cell_holds_the_quarter():
    """Cut to the symmetry cell of the vertical and horizontal planes, the cap keeps the patches of
    its upper right quarter."""
    body = _capped('type = "round"')
    cell = caps.cell_cap_patches(body, caps.FIRST_END)
    assert cell
    for patch in cell:
        center = loft.patch_point(patch, 0.5, 0.5)
        assert center[1] > 0 and center[2] > 0
