"""The figures of `doc/architecture/freecad_migration.md`'s open questions on reproducibility.

  * `reproducibility_sampling.svg` (OQ-ARCH-21) -- left, a schematic of how a sampled
    surface comparison measures the gap between two builds: each seed scatters its own points
    and reports the largest gap among them, which can only be at or below the true largest;
    right, the six measured runs of the worked example, one nose pair at `U` = 0.5, against the
    two limits.
  * `scad_digits.svg` (OQ-ARCH-26) -- the two ways a change of internal units moves
    the digits a generated `.scad` file is written with: a whole number of millimeters becomes
    a float when it passes through meters, and 3 x 0.6 is not the double nearest 1.8.

The runs are the worked example's table, which the test reads back from the document. The
double-precision values are computed here, not typed in.

    uv run python src/Fuselage/tools/draw_arch_oq.py [--out DIR]

Writes `doc/architecture/img/arch_oq/*.svg` by default.
"""

from __future__ import annotations

import math
import random
import sys
from fractions import Fraction
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from figures import figure_set  # noqa: E402
from figures.chart import Axes  # noqa: E402
from figures.svg import Svg  # noqa: E402

IMG_DIR = _HERE.parents[2] / "doc" / "architecture" / "img" / "arch_oq"

#: Text sizes (page units) for these full-width figures.
LABEL_PX, TITLE_PX = 13, 15

# ---------------------------------------------------------------- sampling
#: The worked example's runs (freecad_migration.md, OQ-ARCH-21): samples, seed, the mean-gap
#: ratio and the largest-gap ratio, both dimensionless.
RUNS = (
    (400, 99, 7.369e-07, 5.002e-05),
    (800, 99, 6.889e-07, 5.002e-05),
    (1200, 99, 7.434e-07, 5.002e-05),
    (2400, 99, 7.027e-07, 5.002e-05),
    (800, 7, 1.087e-06, 5.284e-05),
    (800, 1234, 7.010e-07, 4.940e-05),
)
#: OQ-ARCH-19's limits on the two ratios.
MEAN_LIMIT, MAX_LIMIT = 1.0e-6, 5.0e-5
#: How each seed is drawn: a color and a marker shape, so the seeds read without color too.
SEED_STYLE = {99: ("teal", "dot"), 7: ("purple", "square"), 1234: ("green", "triangle")}
_FILL = {"teal": "hteal", "purple": "hpurple", "green": "hgreen", "red": "hred"}
#: The schematic's two seeds and how many points each scatters.
SCHEMATIC_SEEDS, SCHEMATIC_POINTS = (5, 11), 14


def schematic_gap(s: float) -> float:
    """An illustrative gap field along the surface, in page units: small excursions either
    side of zero and one tall feature most points miss."""
    return (
        9 * math.sin(2 * math.pi * s * 2.3)
        + 5 * math.sin(2 * math.pi * s * 5.1 + 1)
        + 30 * math.exp(-(((s - 0.62) / 0.035) ** 2))
    )


def seed_points(seed: int, n: int = SCHEMATIC_POINTS) -> list[float]:
    """Where one seed samples, as fractions along the surface."""
    rng = random.Random(seed)
    return sorted(rng.random() for _ in range(n))


def fig_sampling(out: Path) -> Path:
    W, H = 1350, 460
    svg = Svg(
        W,
        H,
        "how a sampled comparison measures the gap between two builds, and six measured runs",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    # A: the method, schematic.
    x0, x1, base = 70, 640, 250
    n = 300
    along = [i / n for i in range(n + 1)]
    a_pts = [(x0 + (x1 - x0) * s, base) for s in along]
    b_pts = [(x0 + (x1 - x0) * s, base - schematic_gap(s)) for s in along]
    svg.polygon(a_pts + b_pts[::-1], "fred")
    svg.path(a_pts, "ink")
    svg.path(b_pts, "red dash")
    svg.text((x1 + 8, base + 5), "build A", "klbl")
    svg.text((x1 + 8, base - schematic_gap(1.0) - 14), "build B", "gclbl")
    svg.text((x0, 40), "A. What the sampling measures (schematic, gap enlarged)", "ttl")
    svg.notes(
        (x0 + 10, 140),
        ["shaded: material in one build and", "not the other, the symmetric difference"],
    )
    peak = max(schematic_gap(i / 2000) for i in range(2001))
    svg.line((x0, base - peak), (x1, base - peak), "ghost")
    svg.text((x0 + 4, base - peak - 6), "true largest gap", "lbl")
    for row, seed in enumerate(SCHEMATIC_SEEDS):
        color, shape = ("teal", "dot") if row == 0 else ("purple", "square")
        y = base + 24 + 20 * row
        samples = seed_points(seed)
        best = max(samples, key=lambda s: abs(schematic_gap(s)))
        for s in samples:
            x = x0 + (x1 - x0) * s
            svg.line((x, base), (x, base - schematic_gap(s)), color)
            svg.marker((x, y), shape, _FILL[color], 3.6)
        svg.ring((x0 + (x1 - x0) * best, y), color, 7.5)
        svg.text((x0 - 8, y + 5), f"seed {row + 1}", "lbl", "end")
    svg.notes(
        (x0, base + 90),
        [
            "Each seed scatters its own points (marks) and measures the gap at each (ticks).",
            "The ringed point is the largest gap that seed found: at or below the true largest.",
            "A seed that finds a gap over the limit proves one exists; one that does not proves",
            "nothing about the points it did not draw.",
        ],
        step=18,
    )
    # B: the measured runs, one strip per ratio.
    svg.text((790, 40), "B. Measured: one nose pair at U = 0.5, six runs", "ttl")
    for top, index, limit, lo, hi, ticks, title in (
        (130, 2, MEAN_LIMIT, 6.0e-7, 1.15e-6, (6e-7, 8e-7, 1.0e-6), "mean-gap ratio, limit 1.0e-6"),
        (
            270,
            3,
            MAX_LIMIT,
            4.9e-5,
            5.35e-5,
            (4.9e-5, 5.0e-5, 5.1e-5, 5.2e-5, 5.3e-5),
            "largest-gap ratio, limit 5.0e-5",
        ),
    ):
        chart = Axes(svg, (800, top, 500, 56), (lo, hi), (0.0, 1.0))
        svg.rect((chart.x(limit), chart.top), chart.right - chart.x(limit), chart.height, "fred")
        chart.line((limit, 0.0), (limit, 1.0), "red")
        chart.frame(left=False)
        chart.x_ticks(ticks, "{:.1e}".format)
        svg.text((chart.left, chart.top - 12), title, "klbl")
        svg.text((chart.x(limit) + 6, chart.top + 16), "fails", "gclbl")
        svg.text((chart.x(limit) - 6, chart.top + 16), "passes", "xlbl", "end")
        lanes: dict[int, int] = {}
        for run in RUNS:
            x = chart.x(run[index])
            lane = lanes[round(x / 6)] = lanes.get(round(x / 6), 0) + 1
            color, shape = SEED_STYLE[run[1]]
            svg.marker((x, chart.bottom - 8 - 10 * (lane - 1)), shape, _FILL[color], 4.2)
    for i, (seed, words) in enumerate(
        (
            (99, "seed 99, at 400, 800, 1200 and 2400 samples (stacked)"),
            (7, "seed 7, at 800 samples"),
            (1234, "seed 1234, at 800 samples"),
        )
    ):
        color, shape = SEED_STYLE[seed]
        svg.marker((806, 388 + 20 * i), shape, _FILL[color], 4.2)
        svg.text((820, 393 + 20 * i), words, "lbl")
    return svg.save(out, "reproducibility_sampling.svg")


# ---------------------------------------------------------------- digits
def product_offset() -> tuple[float, float, float, Fraction]:
    """The doubles either side of 1.8, and how much nearer the lower one the exact product of 3
    and the stored 0.6 lies: (lower, nearest to 1.8, upper, nearer-by).

    Nearer-by is exactly zero: the product is a tie, which rounds to the lower double because
    its last bit is even. An earlier hand-drawn version said 9.8e-28, from an exact value cut
    off at 28 digits.
    """
    mid = 1.8
    lo, hi = math.nextafter(mid, 0.0), math.nextafter(mid, 2.0)
    exact = 3 * Fraction(0.6)
    nearer = (Fraction(mid) - exact) - (exact - Fraction(lo))
    return lo, mid, hi, nearer


def fig_digits(out: Path) -> Path:
    W, H = 1350, 320
    svg = Svg(
        W,
        H,
        "the two ways a unit change moves the written digits",
        label_px=LABEL_PX,
        title_px=TITLE_PX,
    )
    # A: the same 4 mm, two routes to the file.
    svg.text((20, 30), "A. Mechanism 1: the same 4 mm, written two ways", "ttl")
    for top, cls, title_cls, stages, tag in (
        (
            60,
            "box",
            "klbl",
            (
                ("CSV cell", ["4", "(read as an integer)"]),
                ("derived_parameters()", ["4", "millimeters, as today"]),
                ("solid2 writes str(x)", ['"4"']),
            ),
            ("today", "klbl"),
        ),
        (
            175,
            "boxr",
            "gclbl",
            (
                ("CSV cell", ["4"]),
                ("derived in meters", ["0.004", "then × 1000 = 4.0"]),
                ("solid2 writes str(x)", ['"4.0"']),
            ),
            ("after IP-FC-159", "gclbl"),
        ),
    ):
        lefts, widths = (20, 250, 510), (170, 200, 170)
        for (title, lines), left, width in zip(stages, lefts, widths, strict=True):
            svg.block((left, top), width, 70, title, lines, cls, title_cls)
        color = "ink" if cls == "box" else "red"
        for a, b in ((190, 250), (450, 510)):
            svg.arrow((a, top + 35), (b, top + 35), color)
        svg.text((700, top + 40), tag[0], tag[1])
    svg.notes(
        (20, 272),
        [
            'OpenSCAD reads "4" and "4.0" as the same number, so the part is identical,',
            "but the file's text differs by two characters, and a byte-identity check fails.",
        ],
        step=18,
    )
    # B: the doubles near 1.8.
    lo, mid, hi, nearer = product_offset()
    svg.text((840, 30), "B. Mechanism 2: 3 × 0.6 is not 1.8 in binary", "ttl")
    ulp = mid - lo
    chart = Axes(svg, (900, 110, 340, 40), (lo - ulp / 2, hi + ulp / 2), (0.0, 1.0))
    axis_y = chart.bottom
    svg.line((chart.left, axis_y), (chart.right, axis_y), "axis")
    for v, text, note in (
        (lo, repr(lo), "a double"),
        (mid, repr(mid), "the double nearest 1.8"),
        (hi, repr(hi), "a double"),
    ):
        svg.line((chart.x(v), axis_y - 12), (chart.x(v), axis_y + 12), "ink")
        svg.text((chart.x(v), axis_y + 32), text, "klbl", "middle")
        svg.text((chart.x(v), axis_y + 50), note, "lbl", "middle")
    # Placed in exact arithmetic: as a double, the product is the lower double itself.
    share = (Fraction(lo) + Fraction(mid)) / 2 - nearer / 2 - Fraction(lo)
    xe = chart.x(lo) + (chart.x(mid) - chart.x(lo)) * float(share / (Fraction(mid) - Fraction(lo)))
    svg.dot((xe, axis_y), "hred", 5)
    svg.text((xe, axis_y - 58), "exact product of 3 and the stored 0.6:", "gclbl", "middle")
    svg.text(
        (xe, axis_y - 40), "exactly halfway; the tie goes to the even double", "gclbl", "middle"
    )
    svg.arrow((xe, axis_y - 32), (xe, axis_y - 8), "red")
    svg.dimension((chart.x(lo), axis_y + 75), (chart.x(mid), axis_y + 75), f"1 ULP = {ulp:.2e}")
    svg.notes(
        (840, 254),
        [
            f"Doubles near 1.8 are {ulp:.2e} apart. The product rounds to",
            "the lower one, which is what the file says today. Rounding",
            "to 12 significant figures writes 1.8.",
        ],
        step=18,
    )
    return svg.save(out, "scad_digits.svg")


FIGURES = (fig_sampling, fig_digits)


def draw_all(out: Path = IMG_DIR) -> list[Path]:
    """Write every figure of freecad_migration.md's reproducibility questions into `out`."""
    return figure_set.draw(FIGURES, out)


def main(argv: list[str] | None = None) -> int:
    return figure_set.main(draw_all, IMG_DIR, __doc__, argv)


if __name__ == "__main__":
    sys.exit(main())
