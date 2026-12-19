"""Label a free-form station's points in OpenVSP's section parameter t from its neighbors, so that
the loft joins like points (oml.md section 3.3; IP-OML-62).

    uv run python src/Fuselage/tools/oml_t_labels.py IN.toml OUT.toml STATION [--weight W]

Writes the whole definition, with the station's new labels, to OUT.toml, which must not exist: a
designer's comments live in IN.toml, and the tools never rewrite a designer's file. The station's
section is also printed as the file holds it, so that it can be pasted into the original instead. A station between two neighbors
needs a weight, 0 to match the one before it and 1 to match the one after.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from oml import definition as od
from oml import t_labels


def label(
    definition: od.Definition, station: str, weight: float | None = None, segment: str | None = None
) -> tuple[od.Definition, t_labels.Labeled]:
    """The definition with the station labeled. `segment` names the segment it is in, which is
    needed only where more than one segment has a station of that name."""
    found = [
        k
        for k, s in enumerate(definition.segments)
        if (segment is None or s.name == segment) and any(st.name == station for st in s.stations)
    ]
    if len(found) != 1:
        where = "" if segment is None else f" in segment {segment!r}"
        many = [definition.segments[k].name for k in found]
        raise t_labels.LabelsRefused(
            f"no station is named {station!r}{where}"
            if not found
            else f"a station named {station!r} is in each of segments {many}; name the segment"
        )
    done = t_labels.write_labels(definition.segments[found[0]], station, weight)
    segments = list(definition.segments)
    segments[found[0]] = done.segment
    return replace(definition, segments=tuple(segments)), done


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("definition", type=Path)
    ap.add_argument("out", type=Path, help="the new definition file, which must not exist")
    ap.add_argument("station", help="the free-form station's name")
    ap.add_argument("--segment", help="the station's segment, where the name is in several")
    ap.add_argument("--weight", type=float, help="0 matches the neighbor before, 1 the one after")
    args = ap.parse_args(argv)
    labeled, done = label(od.read(args.definition), args.station, args.weight, args.segment)
    od.write(labeled, args.out)
    for note in done.notes:
        print(note)
    print(od.section_text(done.station, done.segment.mirror_planes))


if __name__ == "__main__":
    main()
