"""Render an OML definition file's views for the designer, with one command and no GUI (oml.md
section 7; IP-OML-17).

    uv run python src/Fuselage/tools/oml_render.py src/Fuselage/oml/nose.toml OUT_DIR [--u 1.0]

The views are drawn in `freecadcmd` by `freecad/oml_views.py`, from the FreeCAD OML the parts are
built from, never from OpenVSP's surface (section 7.2). This side only writes the job, runs it and
reads back the manifest it leaves in OUT_DIR as `views.json`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import freecad_render

HERE = Path(__file__).resolve().parent
RENDER_SCRIPT = HERE.parent / "freecad" / "oml_views.py"
#: The nose at U = 1 renders in about 20 s; a large U or a long body takes longer.
TIMEOUT_S = 900


class RenderFailed(RuntimeError):
    """`freecadcmd` ran but left no manifest: its output says why."""


def render(definition: Path, out_dir: Path, u: float = 1.0) -> dict:
    """Write every view of `definition` at unit size `u` into `out_dir` and return the manifest."""
    if u <= 0.0:
        raise ValueError(f"a unit size must be > 0, not {u!r}")
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "views.json"
    manifest_path.unlink(missing_ok=True)
    job = {"definition": str(Path(definition).resolve()), "out_dir": str(out_dir), "U": u}
    job_path = out_dir / "render.job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8", newline="\n")
    result = subprocess.run(
        [freecad_render.freecadcmd_path(), str(RENDER_SCRIPT)],
        env=dict(os.environ, OML_RENDER_JOB=str(job_path)),
        timeout=TIMEOUT_S,
        capture_output=True,
        text=True,
        check=False,
    )
    if not manifest_path.exists():
        raise RenderFailed(
            f"{definition}: no views written; freecadcmd said:\n{result.stdout}\n{result.stderr}"
        )
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("definition", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--u", type=float, default=1.0, help="the unit size U")
    args = ap.parse_args(argv)
    manifest = render(args.definition, args.out_dir, args.u)
    for view in manifest["views"]:
        print(view["file"])


if __name__ == "__main__":
    main()
