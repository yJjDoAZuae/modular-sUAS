"""Figures made from renders of the real geometry: OpenSCAD pictures, and a page rasterized.

Some figures show a part as it is built rather than a drawing of it, so they are made from
OpenSCAD renders of the `scad/` modules, laid out and labeled on an `Svg` page, and rasterized
to the PNG the document links. This module is the boundary with the two outside programs; the
command lines are pure functions so a test can check them without running either program.

**Renders go to a local directory.** OpenSCAD 2021.01 cannot write temporary files under a UNC
working directory (see CLAUDE.md, "MCP tools"), so every render here is written into a
directory the caller gives, normally a local temporary one, and only the finished PNG is copied
beside the document.

**A variant the parameters cannot reach is a patched copy, never an edit.** A figure sometimes
shows a part with one feature turned off where no parameter turns it off (the webless
bulkhead). `patched_copy` copies the module directory and changes one exact, unique piece of
text in the copy; it refuses when the text is missing or repeated, so a change to the module
fails loudly instead of rendering the unpatched part under the patched caption.

OpenSCAD's interface is millimeters and degrees, and so are the camera and `-D` values here.
"""

from __future__ import annotations

import ast
import operator
import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Where Inkscape is looked for when the `INKSCAPE` environment variable is unset.
INKSCAPE_DEFAULT = Path(r"C:\Program Files\Inkscape\inkscape.com")


@dataclass(frozen=True)
class Camera:
    """OpenSCAD's gimbal camera: the point looked at, the view rotation and the distance.

    The fields are `--camera`'s seven numbers in its own order: translation in mm, rotation
    about x, y and z in degrees, and distance in mm.
    """

    target_mm: tuple[float, float, float]
    rotation_deg: tuple[float, float, float]
    distance_mm: float

    def argument(self) -> str:
        values = (*self.target_mm, *self.rotation_deg, self.distance_mm)
        return "--camera=" + ",".join(f"{v:g}" for v in values)


@dataclass(frozen=True)
class Render:
    """One OpenSCAD picture a figure is made from: the driver file, the view, the `-D`
    overrides, and an optional `(old, new)` patch for a variant no parameter reaches."""

    name: str
    scad: str
    camera: Camera
    size_px: tuple[int, int] = (1000, 800)
    defines: tuple[tuple[str, bool | float | str], ...] = ()
    patch: tuple[str, str, str] | None = None  # (file, old, new)

    def make(self, scad_dir: Path, work: Path) -> Path:
        """Render into `work` and return the PNG; a patched render uses its own copy of
        `scad_dir`, so the module directory itself is never written."""
        source = scad_dir
        if self.patch is not None:
            source = work / f"{self.name}_scad"
            patched_copy(scad_dir, source, *self.patch)
        return render_openscad(
            source / self.scad,
            work / f"{self.name}.png",
            self.camera,
            self.size_px,
            dict(self.defines),
        )


def scad_value(value: bool | float | str) -> str:
    """A Python value as OpenSCAD source for `-D`: booleans lower case, strings quoted."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return f"{value:g}"


def openscad_binary() -> Path:
    """The OpenSCAD executable. `OPENSCADPATH` holds its *directory* on this project, a
    non-standard use that `solid_render` depends on (CLAUDE.md, "Geometry and sweeps")."""
    root = os.environ.get("OPENSCADPATH")
    if not root:
        raise RuntimeError(
            "OPENSCADPATH is not set; it must name the OpenSCAD install directory, "
            r"e.g. C:\Program Files\OpenSCAD"
        )
    return Path(root) / "openscad"


def inkscape_binary() -> Path:
    """Inkscape, from `INKSCAPE` or its default install path."""
    path = Path(os.environ.get("INKSCAPE", INKSCAPE_DEFAULT))
    if not path.exists() and shutil.which(str(path)) is None:
        raise RuntimeError(f"Inkscape not found at {path}; set INKSCAPE to its executable")
    return path


def openscad_command(
    binary: Path,
    scad: Path,
    png: Path,
    camera: Camera,
    size_px: tuple[int, int],
    defines: Mapping[str, bool | float | str] | None = None,
) -> list[str]:
    """The command line that renders `scad` to `png`: a full CGAL render, perspective, in the
    Tomorrow color scheme the bulkhead figures were made with."""
    cmd = [
        str(binary),
        "-o",
        str(png),
        f"--imgsize={size_px[0]},{size_px[1]}",
        "--render",
        "--colorscheme=Tomorrow",
        camera.argument(),
        "--projection=p",
    ]
    for name, value in (defines or {}).items():
        cmd += ["-D", f"{name}={scad_value(value)}"]
    return [*cmd, str(scad)]


def inkscape_command(binary: Path, svg: Path, png: Path, width_px: int) -> list[str]:
    """The command line that rasterizes `svg` to `png`, `width_px` wide (Inkscape 0.92)."""
    return [str(binary), "-z", str(svg), "-e", str(png), "-w", str(width_px)]


def render_openscad(
    scad: Path,
    png: Path,
    camera: Camera,
    size_px: tuple[int, int] = (1000, 800),
    defines: Mapping[str, bool | float | str] | None = None,
    timeout_s: float = 900.0,
) -> Path:
    """Render `scad` to `png` and return `png`. OpenSCAD reports a failed render on stderr
    but can still exit 0, so a missing or empty picture is an error too."""
    png.parent.mkdir(parents=True, exist_ok=True)
    cmd = openscad_command(openscad_binary(), scad, png, camera, size_px, defines)
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
    if done.returncode != 0 or not png.exists() or png.stat().st_size == 0:
        raise RuntimeError(f"OpenSCAD failed on {scad.name} ({done.returncode}):\n{done.stderr}")
    return png


def rasterize(svg: Path, png: Path, width_px: int, timeout_s: float = 120.0) -> Path:
    """Rasterize `svg` to `png` with Inkscape and return `png`."""
    png.parent.mkdir(parents=True, exist_ok=True)
    cmd = inkscape_command(inkscape_binary(), svg, png, width_px)
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
    if done.returncode != 0 or not png.exists():
        raise RuntimeError(f"Inkscape failed on {svg.name} ({done.returncode}):\n{done.stderr}")
    return png


def patch_text(text: str, old: str, new: str) -> str:
    """`text` with the single occurrence of `old` replaced by `new`; an error when `old` is
    missing or appears more than once."""
    count = text.count(old)
    if count != 1:
        raise ValueError(f"expected the patched text exactly once, found it {count} times")
    return text.replace(old, new)


def patched_copy(src_dir: Path, dst_dir: Path, name: str, old: str, new: str) -> Path:
    """Copy the `.scad` files of `src_dir` into `dst_dir`, patch `name` there, and return the
    patched file. The copy keeps the directory's own `include`/`use` resolution, which is
    relative to each including file."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    for path in src_dir.glob("*.scad"):
        shutil.copyfile(path, dst_dir / path.name)
    target = dst_dir / name
    text = target.read_text(encoding="utf-8")
    target.write_text(patch_text(text, old, new), encoding="utf-8", newline="\n")
    return target


_ASSIGNMENT = re.compile(r"^([A-Za-z_]\w*)\s*=\s*([^;]+);", re.MULTILINE)
_OPERATORS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def _evaluate(node: ast.AST, known: Mapping[str, float | bool]) -> float | bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in ("true", "false"):
            return node.id == "true"
        return known[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_evaluate(node.left, known), _evaluate(node.right, known))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_evaluate(node.operand, known))
    raise ValueError(f"not a constant expression: {ast.dump(node)}")


def scad_constants(text: str) -> dict[str, float | bool]:
    """The top-level assignments of a `.scad` file whose values are arithmetic on numbers,
    booleans and earlier assignments, evaluated; other assignments are skipped.

    A figure that draws a part's dimensions reads them here, from the module that builds the
    part, so the drawing follows the module instead of a copy of its numbers. Only assignments
    starting at the beginning of a line count, so commented-out and nested ones do not.
    """
    known: dict[str, float | bool] = {}
    for name, expr in _ASSIGNMENT.findall(text):
        try:
            known[name] = _evaluate(ast.parse(expr.strip(), mode="eval").body, known)
        except (KeyError, ValueError, SyntaxError):
            continue
    return known
