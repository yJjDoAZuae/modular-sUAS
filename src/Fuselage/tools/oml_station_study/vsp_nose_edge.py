"""What OpenVSP's 2.5 per mm "ridge" on today's nose is: a turn of the surface at a junction.

The measurement behind OQ-DES-OML2's corrected problem (doc/design/oml.md). The 2026-11-30 evidence
read a curvature of 2.5 per mm (radius 0.4 mm) between the nose's 85 mm circle and its 100 mm
square, and took it for a section bent too sharply by joining the square's corner to an 18 degree
stretch of the circle. Two measurements here say otherwise:

- `replica_edges`: OpenVSP's own two curves (`vsp_loft_replica`), joined at equal t, as a ruled
  loft. Inside every piece the section's curvature stays below the square's; at the square's
  corner junctions, where its parameter speed drops from the side's to the corner's while the
  circle's tangent points 36 degrees away, the section has an edge of up to 2.1 degrees.
- `vsp_peak_by_density`: OpenVSP's own surface, sampled round a section near the peak at rising
  density. A smooth ridge reads the same at every density; this one grows, and sits exactly at the
  junction, while the tangent's turn across it stays near 1.5 to 2 degrees: the same turn, squeezed
  by OpenVSP's surface into a fraction of a millimeter.

Lengths are meters, t runs 0 to 4 round a section as OpenVSP's does.
"""

from __future__ import annotations

import argparse
import math
import pathlib
from types import ModuleType

import numpy as np
import vsp_loft_replica as rp

Vec = np.ndarray

#: The nose span measured: today's 85 mm circle and 100 mm square with 10 mm corners.
CIRCLE_RADIUS_M = 0.0425
SQUARE_SIDE_M = 0.1
SQUARE_CORNER_M = 0.01
#: One-sided difference step in t for the circle's tangent at a junction.
TANGENT_STEP = 1e-7
#: Samples either side of the peak over which the tangent's turn is read.
TURN_WINDOW = 20

NOSE = pathlib.Path(__file__).resolve().parents[2] / "oml" / "nose.toml"


def replica_edges(s: float) -> tuple[float, float]:
    """The largest turn of the ruled section's tangent at any of the square's junctions, and t
    there, for the section (1 - s) circle(t) + s square(t)."""
    rect = rp.rounded_rectangle(SQUARE_SIDE_M, SQUARE_SIDE_M, SQUARE_CORNER_M, True)

    def tangent(t: float, from_right: bool) -> Vec:
        h = TANGENT_STEP if from_right else -TANGENT_STEP
        dc = (rp.circle_point(CIRCLE_RADIUS_M, t + h) - rp.circle_point(CIRCLE_RADIUS_M, t)) / h
        return (1 - s) * dc + s * rect.derivative(t, from_right)

    worst = (0.0, 0.0)
    for t in rect.junctions():
        if not 0.0 < t < rp.T_PERIOD:
            continue
        a, b = tangent(t, False), tangent(t, True)
        turn = math.acos(min(1.0, float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b))))
        worst = max(worst, (turn, t))
    return worst


def vsp_peak_by_density(vsp: ModuleType, s: float, densities: list[int]) -> list[tuple]:
    """OpenVSP's nose built from nose.toml, sampled round the section at span fraction `s` of the
    circle-to-square span: per density, the peak curvature, its t, and the tangent's turn across
    it."""
    from oml import definition as od
    from oml import vsp_io

    definition = od.only_segment(od.read(NOSE))
    vsp.VSPRenew()
    geom = vsp_io.build(vsp, definition)
    vsp.Update()
    u = (2 + s) / (len(definition.stations) - 1)
    out = []
    for n in densities:
        ws = np.arange(n) / n
        p = np.array(
            [(q.x(), q.y(), q.z()) for q in (vsp.CompPnt01(geom, 0, u, float(w)) for w in ws)]
        )
        d1 = (np.roll(p, -1, 0) - np.roll(p, 1, 0)) / 2
        d2 = np.roll(p, -1, 0) - 2 * p + np.roll(p, 1, 0)
        k = np.linalg.norm(np.cross(d1, d2), axis=1) / np.linalg.norm(d1, axis=1) ** 3
        i = int(np.argmax(k))
        a, b = p[i] - p[i - TURN_WINDOW], p[(i + TURN_WINDOW) % n] - p[i]
        turn = math.acos(min(1.0, float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b))))
        out.append((n, float(k[i]), rp.T_PERIOD * float(ws[i]), turn))
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vsp", action="store_true", help="also sample OpenVSP's own surface")
    args = parser.parse_args(argv)
    print("source,s,samples,peak_curvature_per_mm,at_t,turn_deg")
    for s in (0.1, 0.3, 0.5, 0.7, 0.9):
        turn, t = replica_edges(s)
        print(f"replica ruled,{s},exact,edge,{t:.4f},{math.degrees(turn):.4f}")
    if args.vsp:
        import oml_export

        vsp, _ = oml_export.import_vsp()
        for n, k, t, turn in vsp_peak_by_density(vsp, 0.3, [4000, 16000, 64000]):
            print(f"openvsp,0.3,{n},{k / 1000:.4f},{t:.4f},{math.degrees(turn):.4f}")


if __name__ == "__main__":
    main()
