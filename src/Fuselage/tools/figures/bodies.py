"""Small OML bodies for figures, built through the definition reader.

A figure that shows what the loft does to a body builds that body the way a designer would: as
a definition file's text, read by `oml.definition`. The figure then draws what `oml.loft`
evaluates, not a re-derivation of it. These are the section tables and the body text the
figures share, in the definition's own units (meters and radians).
"""

from __future__ import annotations

from collections.abc import Mapping

from oml import definition as od

#: The stations' spacing along the body (m), and the tessellation the definitions carry.
SPACING_M = 0.05
POINTS_ROUND, POINTS_ALONG = 17, 10

#: The strength every set control is given: OpenVSP's default, the derivative unscaled.
STRENGTH = 1.0

#: Every control set to leave along the axis: angle 0, strength 1, no curvature.
ALONG_AXIS = (
    "[segment.station.controls.both.all_sides]\nangle_rad = 0.0\nstrength = 1.0\ncurvature = 0.0\n"
)


def rounded_rectangle(width_m: float, height_m: float, corner_radius_m: float) -> str:
    """A rounded rectangle's section table."""
    return (
        f'type = "rounded_rectangle"\nwidth_m = {width_m!r}\nheight_m = {height_m!r}\n'
        f"corner_radius_m = {corner_radius_m!r}\n"
    )


def circle(diameter_m: float) -> str:
    """A circle's section table."""
    return f'type = "circle"\ndiameter_m = {diameter_m!r}\n'


def body(*sections: str, spacing_m: float = SPACING_M) -> od.Segment:
    """A one-segment body of the given section tables, `spacing_m` apart, every control set to
    leave along the axis."""
    text = (
        'format = 1\nname = "Body"\n[[segment]]\nname = "Body"\n\n[segment.tessellation]\n'
        f"points_round = {POINTS_ROUND}\n"
    )
    for i, s in enumerate(sections):
        along = f"points_along = {POINTS_ALONG}\n" if i else ""
        text += (
            f'\n[[segment.station]]\nname = "s{i}"\nx_m = {spacing_m * i!r}\n{along}'
            f"[segment.station.section]\n{s}{ALONG_AXIS}"
        )
    return od.only_segment(od.parse(text, "body.toml"))


def controls(sides: Mapping[od.Side, od.SideControls]) -> od.Controls:
    """The same controls toward both neighbors, side by side; a side left out is blank."""
    return {d: {s: sides.get(s, od.UNSET) for s in od.Side} for d in od.Direction}


def every_side(angle_rad: float, curvature: float = 0.0) -> od.Controls:
    """Every side set to leave at `angle_rad`, strength 1, no slew, toward both neighbors."""
    return controls(dict.fromkeys(od.Side, od.SideControls(angle_rad, STRENGTH, 0.0, curvature)))
