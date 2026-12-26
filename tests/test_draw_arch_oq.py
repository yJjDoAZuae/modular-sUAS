"""The values `draw_arch_oq` draws, checked against the document and against exact arithmetic.

The sampling figure plots the OQ-ARCH-21 worked example, so its runs are read back from the
document's table; the digits figure claims 3 x 0.6 lands exactly halfway between two doubles,
which `Fraction` checks without any floating-point rounding.
"""

import re
from fractions import Fraction
from pathlib import Path

import draw_arch_oq as da

DOC = Path(__file__).resolve().parents[1] / "doc" / "architecture" / "freecad_migration.md"
ROW = re.compile(r"^\| (\d+) \| (\d+) \| \**([\d.e+-]+)\** \| [\d.]+ \| \**([\d.e+-]+)\** \|", re.M)


def test_runs_are_the_worked_example_table():
    rows = [
        (int(n), int(seed), float(mean), float(peak))
        for n, seed, mean, peak in ROW.findall(DOC.read_text(encoding="utf-8"))
    ]
    assert tuple(rows) == da.RUNS


def test_three_times_point_six_is_a_tie_that_rounds_to_the_even_lower_double():
    lo, mid, hi, nearer = da.product_offset()
    assert nearer == 0
    assert lo < mid < hi and lo == 3 * 0.6
    assert 3 * Fraction(0.6) == (Fraction(lo) + Fraction(mid)) / 2


def test_schematic_points_are_reproducible():
    assert da.seed_points(5) == da.seed_points(5) and da.seed_points(5) != da.seed_points(11)
