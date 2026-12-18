"""How the recovered NACA 6-series mappings compare with the published ordinates and with the 1997
test release of NASA TM-4741's program, and how the smoothing weight was chosen (oml.md section
3.10, IP-OML-49). Writes doc/data/oml49_naca_6series.csv.

    uv run python -m oml_station_study.naca6_release BROOKS.FOR
    (run from src/Fuselage/tools)

The test release's source is not in the repository: it is unreleased code, adapted here as a check
only. Its PHI, PSI and EPS tables are read from its DATA statements.
"""

from __future__ import annotations

import csv
import math
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

import numpy as np
from numpy.typing import NDArray
from oml import naca6

Vec = NDArray[np.float64]

OUT_CSV = Path(__file__).resolve().parents[4] / "doc" / "data" / "oml49_naca_6series.csv"

#: The order of the release's eight columns.
RELEASE_FAMILIES = ("63", "64", "65", "66", "67", "63A", "64A", "65A")
WEIGHTS = (1e-3, 1e-4, 1e-5, 1e-6, 1e-7)
DENSE = 20001


def release_tables(source: str) -> tuple[Vec, Vec, Vec]:
    """phi, and psi and epsilon with a column for each family."""
    phi = np.full(201, np.nan)
    functions = {"PSI": np.full((201, 8), np.nan), "EPS": np.full((201, 8), np.nan)}
    spans = re.finditer(r"DATA \((PHI|EPS|PSI)\(I(?:,(\d+))?\),I=(\d+),(\d+)\)\s*/([^/]*)/", source)
    for m in spans:
        name, column, first, last, text = m.groups()
        values = [float(v) for v in text.split(",")]
        rows = slice(int(first) - 1, int(last))
        if name == "PHI":
            phi[rows] = values
        else:
            functions[name][rows, int(column) - 1] = values
    for m in re.finditer(r"DATA\s+(EPS|PSI)\(201,(\d+)\)\s*/([^/]*)/", source):
        functions[m[1]][200, int(m[2]) - 1] = float(m[3])
    phi[200] = math.pi
    if any(np.isnan(t).any() for t in (phi, *functions.values())):
        raise ValueError("the release's tables were not all found")
    return phi, functions["PSI"], functions["EPS"]


def release_form(phi: Vec, psi: Vec, epsilon: Vec, thickness: float) -> Vec:
    """The release's form, by its own forward mapping, its scale found by repetition."""
    scale = 1.0
    for _ in range(naca6.MAX_STEPS):
        x = -2.0 * np.cosh(scale * psi) * np.cos(phi - scale * epsilon)
        y = 2.0 * np.sinh(scale * psi) * np.sin(phi - scale * epsilon)
        i = int(y.argmax())
        top = np.polynomial.Polynomial.fit(phi[i - 2 : i + 3], y[i - 2 : i + 3], 2)
        got = 2.0 * float(top(top.deriv().roots()[0])) / (x[-1] - x[0])
        scale *= thickness / got
        if abs(thickness / got - 1.0) < naca6.CONVERGED:
            break
    return np.column_stack([x - x[0], y]) / (x[-1] - x[0])


def cubic(points: Vec, x: Vec) -> Vec:
    """y at x on the cubic through the four nearest of the points, in sqrt(x)."""
    s, at = np.sqrt(points[:, 0]), np.sqrt(x)
    out = []
    for v in at:
        i = min(max(int(np.searchsorted(s, v)) - 2, 0), len(s) - 4)
        near = np.polynomial.Polynomial.fit(s[i : i + 4], points[i : i + 4, 1], 3)
        out.append(float(near(v)))
    return np.array(out)


def recovered(family: str, thickness: float, x: Vec) -> Vec:
    form = naca6.thickness_form(family, thickness, DENSE)
    return np.interp(np.sqrt(x), np.sqrt(form[:, 0]), form[:, 1])


def left_out_misfit(family: str) -> float:
    """The root mean square, over the thickness, of the misfits at ordinates left out of the fit,
    one station at a time."""
    forms = naca6.published(family)
    squares = []
    for i in range(1, len(next(iter(forms.values()))) - 1):
        kept = {p: np.delete(f, i, axis=0) for p, f in forms.items()}
        naca6.mapping.cache_clear()
        with mock.patch.object(naca6, "published", return_value=kept):
            naca6.mapping(family)
        for percent, form in forms.items():
            misfit = recovered(family, percent / 100.0, form[i : i + 1, 0])[0] - form[i, 1]
            squares.append((misfit * 100.0 / percent) ** 2)
    naca6.mapping.cache_clear()
    return math.sqrt(sum(squares) / len(squares))


def main(argv: Sequence[str] | None = None) -> None:
    (path,) = sys.argv[1:] if argv is None else argv
    phi, psi, epsilon = release_tables(Path(path).read_text(encoding="latin-1"))
    rows: list[list[object]] = []
    for family in naca6.families():
        column = RELEASE_FAMILIES.index(family)
        functions = psi[:, column], epsilon[:, column]
        for percent, form in naca6.published(family).items():
            x, y = form[1:-1].T
            t = percent / 100.0
            ours = np.abs(recovered(family, t, x) - y)
            other = release_form(phi, *functions, t)
            theirs = np.abs(cubic(other, x) - y)
            apart = np.abs(recovered(family, t, other[1:-1, 0]) - other[1:-1, 1])
            for what, misfit, at in (
                ("recovered from published", ours, x),
                ("release from published", theirs, x),
                ("recovered from release", apart, other[1:-1, 0]),
            ):
                i = int(misfit.argmax())
                rows.append([family, percent, what, "", f"{misfit[i]:.2e}", f"{at[i]:.4f}"])
    for weight in WEIGHTS:
        with mock.patch.object(naca6, "SMOOTHING", weight):
            for family in naca6.families():
                rms = left_out_misfit(family)
                rows.append(
                    [family, "", "left-out rms over thickness", f"{weight:g}", f"{rms:.2e}", ""]
                )
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["family", "thickness_percent", "measure", "smoothing", "value_over_chord", "at_x"]
        )
        writer.writerows(rows)


if __name__ == "__main__":
    main()
