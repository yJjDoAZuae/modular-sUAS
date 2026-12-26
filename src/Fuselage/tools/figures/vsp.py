"""Sampling OpenVSP's own cross-section types, for figures that show what OpenVSP builds.

The design builds sections from their published definitions, and OpenVSP is the program it is
checked against. Where a figure's subject is OpenVSP's behavior itself -- a section type the
definition must hold, or how OpenVSP joins two curves -- the honest source is OpenVSP, so these
functions ask its API rather than re-deriving its curves. They need an OpenVSP install, found
the way the export finds it (`oml_export.import_vsp`), so the figures that use them need one
too, as the airfoil figures already do for OpenVSP's airfoil files.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

#: The cross-section the samples are taken from: OpenVSP's default fuselage has five, and the
#: middle one is a free station, away from the nose and tail points.
_XSEC = 2


def _vsp():  # noqa: ANN202 -- the OpenVSP module has no type information
    import oml_export  # the tools directory, where every figure script runs from

    vsp, _root = oml_export.import_vsp()
    return vsp


def section_points(
    shape: str,
    params: Mapping[str, float] | None = None,
    n: int = 400,
    file_points: Sequence[tuple[float, float]] | None = None,
) -> np.ndarray:
    """Points (y, z) around one OpenVSP cross-section, at `n` + 1 equal steps of its parameter.

    `shape` names the section type as the API does without its prefix (`"GENERAL_FUSE"`,
    `"FILE_FUSE"`, `"AC25_773"`); `params` sets the section's parameters by their API names;
    `file_points` gives a file section its points (y, z), as OpenVSP would read them from a file.
    The model is cleared first, so one call cannot change what the next one samples.
    """
    vsp = _vsp()
    vsp.ClearVSPModel()
    fid = vsp.AddGeom("FUSELAGE")
    surf = vsp.GetXSecSurf(fid, 0)
    vsp.ChangeXSecShape(surf, _XSEC, getattr(vsp, f"XS_{shape}"))
    xs = vsp.GetXSec(surf, _XSEC)
    for name, value in (params or {}).items():
        vsp.SetParmVal(vsp.GetXSecParm(xs, name), value)
    if file_points is not None:
        vsp.SetXSecPnts(xs, [vsp.vec3d(y, z, 0.0) for y, z in file_points])
    vsp.Update()
    pts = (vsp.ComputeXSecPnt(xs, i / n) for i in range(n + 1))
    return np.array([[p.y(), p.z()] for p in pts])


def constant(name: str) -> int:
    """One of OpenVSP's enumerated constants by its API name (`"XSEC_LEFT_SIDE"`), so a figure
    names the choice it means rather than a bare number whose meaning OpenVSP owns."""
    return int(getattr(_vsp(), name))
