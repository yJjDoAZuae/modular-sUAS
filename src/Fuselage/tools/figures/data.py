"""Reading the measurement files under `doc/data/` that figures are drawn from.

Those files are CSV with a header row, preceded by `#` comment lines that record how and when
each was measured. Several scripts each skipped the comments for themselves; `rows` is the one
copy.
"""

from __future__ import annotations

import csv
from pathlib import Path


def rows(path: Path) -> list[dict[str, str]]:
    """The records of a commented CSV file, each a mapping from column name to its text."""
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))
