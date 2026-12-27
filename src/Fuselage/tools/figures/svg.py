"""The page every figure is drawn on, and the house style it is drawn in.

**One style sheet, with its sizes as arguments.** The style is written once, here, and embedded
in every SVG so a figure renders the same on GitHub, in an editor and in a browser, in light and
dark mode alike (`prefers-color-scheme`). The text sizes are arguments of `style_sheet` and of
`Svg`, because figures shown at different widths need different sizes. They used to be changed
by rewriting a module-level string on import, which changed every other figure drawn later in
the same process.

**Classes, not colors.** Drawing calls name a class (`"red"`, `"ghost"`, `"klbl"`), never a
color, so dark mode is one block of overrides rather than a choice made at every call. The
classes:

  * strokes: `sec`, `sec2`, `ink`, `red`, `teal`, `green`, `purple`, `ghost` (gray, dashed),
    `poly` (purple, dashed), `axis`, `rule` (gray, dotted), `join`, `joinh`, `joinm`, `tick`,
    `tickm`;
  * modifiers, written after a stroke class (`"red dash"`): `dash`, `thick`, `thin`;
  * fills: `secf`, `band`, `dot`, `dotk`, the arrowhead fills `h<color>`, the faces
    `face1` to `face3` (ink at three strengths, for the sides of a solid), the translucent
    areas `fred`, `fteal`, `fgreen` and `fpurple`, and the blocks `box` and `boxr`;
  * `ring`, written with a stroke class (`"ring teal"`), for an open circle;
  * `paper`, the page's own color, and `frame`, a light border round a picture;
  * text: `lbl` (gray), `klbl` (ink, bold), `plbl` (teal), `nclbl` (purple), `gclbl` (red),
    `xlbl` (green), `ttl` (a title); `halo`, written after a text class (`"klbl halo"`),
    outlines the letters in the page color so a label reads over a render.

Text is in ink or gray rather than a series color wherever it can be, and a colored label sits
beside the mark it names.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import numpy as np

#: The default text sizes, in page units: labels, and titles.
LABEL_PX = 10
TITLE_PX = 11
#: A drafting dimension's extension lines: the gap they leave at the part, and how far they run
#: past the dimension line, in page units.
EXTENSION_GAP = 2.0
EXTENSION_PAST = 4.0

_STYLE = """<style>
.sec    { fill:none; stroke:#101619; stroke-width:1.6; }
.sec2   { fill:none; stroke:#7a5ea8; stroke-width:1.6; }
.secf   { fill:#101619; fill-opacity:.06; stroke:#101619; stroke-width:1.6; }
.ghost  { fill:none; stroke:#9fb0ba; stroke-width:1; stroke-dasharray:4 3; }
.join   { stroke:#9fb0ba; stroke-width:.8; }
.joinh  { stroke:#b8372a; stroke-width:1.6; }
.joinm  { stroke:#0b6e80; stroke-width:1.6; }
.tick   { stroke:#b8372a; stroke-width:.9; }
.tickm  { stroke:#0b6e80; stroke-width:1.4; }
.axis   { stroke:#9fb0ba; stroke-width:1; }
.rule   { stroke:#9fb0ba; stroke-width:1; stroke-dasharray:3 4; }
.band   { fill:#7a5ea8; fill-opacity:.12; stroke:none; }
.red    { stroke:#b8372a; stroke-width:1.8; fill:none; }
.teal   { stroke:#0b6e80; stroke-width:1.8; fill:none; }
.green  { stroke:#1c7a54; stroke-width:1.8; fill:none; }
.purple { stroke:#7a5ea8; stroke-width:1.6; fill:none; }
.ink    { stroke:#101619; stroke-width:1.4; fill:none; }
.poly   { stroke:#7a5ea8; stroke-width:1; stroke-dasharray:4 3; fill:none; }
.hred   { fill:#b8372a; } .hteal { fill:#0b6e80; } .hgreen { fill:#1c7a54; }
.hpurple{ fill:#7a5ea8; } .hink  { fill:#101619; }
.dot    { fill:#7a5ea8; stroke:none; }
.dotk   { fill:#101619; stroke:none; }
.face1  { fill:#101619; fill-opacity:.05; stroke:#101619; stroke-width:1.4; }
.face2  { fill:#101619; fill-opacity:.11; stroke:#101619; stroke-width:1.4; }
.face3  { fill:#101619; fill-opacity:.18; stroke:#101619; stroke-width:1.4; }
.fred   { fill:#b8372a; fill-opacity:.14; stroke:none; }
.fteal  { fill:#0b6e80; fill-opacity:.14; stroke:none; }
.fgreen { fill:#1c7a54; fill-opacity:.14; stroke:none; }
.fpurple{ fill:#7a5ea8; fill-opacity:.14; stroke:none; }
.box    { fill:#101619; fill-opacity:.04; stroke:#101619; stroke-width:1.2; }
.boxr   { fill:#b8372a; fill-opacity:.06; stroke:#b8372a; stroke-width:1.2; }
.ring   { fill:none; stroke-width:1.6; }
.dash   { stroke-dasharray:6 4; }
.thick  { stroke-width:3.2; }
.thin   { stroke-width:.8; }
.paper  { fill:#ffffff; stroke:none; }
.frame  { fill:none; stroke:#c9d3d8; stroke-width:1; }
text.halo  { stroke:#ffffff; stroke-width:4px; paint-order:stroke; stroke-linejoin:round; }
text.lbl   { font-family:monospace; font-size:{label}px; fill:#5d6f79; }
text.klbl  { font-family:monospace; font-size:{label}px; fill:#101619; font-weight:600; }
text.plbl  { font-family:monospace; font-size:{label}px; fill:#0b6e80; font-weight:600; }
text.nclbl { font-family:monospace; font-size:{label}px; fill:#7a5ea8; font-weight:600; }
text.gclbl { font-family:monospace; font-size:{label}px; fill:#b8372a; font-weight:600; }
text.xlbl  { font-family:monospace; font-size:{label}px; fill:#1c7a54; font-weight:600; }
text.ttl   { font-family:monospace; font-size:{title}px; fill:#5d6f79; font-weight:600; }
@media (prefers-color-scheme: dark) {
  .sec, .ink { stroke:#dce6ea; }
  .secf   { fill:#dce6ea; fill-opacity:.08; stroke:#dce6ea; }
  .face1, .face2, .face3 { fill:#dce6ea; stroke:#dce6ea; }
  .fred { fill:#ff6f5e; } .fteal { fill:#45c2d6; } .fgreen { fill:#4fd39b; }
  .fpurple { fill:#b39ae0; } .box { fill:#dce6ea; stroke:#dce6ea; }
  .boxr { fill:#ff6f5e; stroke:#ff6f5e; }
  .sec2, .purple, .poly { stroke:#b39ae0; }
  .ghost, .join, .axis, .rule { stroke:#5b6f79; }
  .joinh, .tick, .red { stroke:#ff6f5e; }
  .joinm, .tickm, .teal { stroke:#45c2d6; }
  .green  { stroke:#4fd39b; }
  .band   { fill:#b39ae0; fill-opacity:.14; }
  .hred { fill:#ff6f5e; } .hteal { fill:#45c2d6; } .hgreen { fill:#4fd39b; }
  .hpurple, .dot { fill:#b39ae0; } .hink, .dotk { fill:#dce6ea; }
  text.lbl { fill:#9fb0ba; } text.klbl { fill:#dce6ea; } text.plbl { fill:#45c2d6; }
  text.nclbl { fill:#b39ae0; } text.gclbl { fill:#ff6f5e; } text.xlbl { fill:#4fd39b; }
  text.ttl { fill:#9fb0ba; }
  .paper { fill:#101619; } .frame { stroke:#5b6f79; }
  text.halo { stroke:#101619; }
}
</style>"""

Point = Sequence[float] | np.ndarray


def style_sheet(label_px: float = LABEL_PX, title_px: float = TITLE_PX) -> str:
    """The house style sheet with its text sizes filled in."""
    return _STYLE.replace("{label}", f"{label_px:g}").replace("{title}", f"{title_px:g}")


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Svg:
    """One figure: a page `w` by `h` in page units, built up by drawing calls and then saved.

    The calls take page coordinates. Place model coordinates with a `figures.frame.Frame` first.
    """

    def __init__(
        self,
        w: float,
        h: float,
        title: str,
        *,
        label_px: float = LABEL_PX,
        title_px: float = TITLE_PX,
    ) -> None:
        self.w, self.h, self.title = w, h, title
        self.items: list[str] = []
        self.label_px, self.title_px = label_px, title_px

    def add(self, s: str) -> None:
        """Append raw SVG markup, for an element no method covers."""
        self.items.append(s)

    def path(self, pts: Iterable[Point], cls: str, close: bool = False) -> None:
        d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + (" Z" if close else "")
        self.add(f'<path class="{cls}" d="{d}"/>')

    def polygon(self, pts: Iterable[Point], cls: str) -> None:
        """A closed outline; give it a fill class such as `secf` or `face1` to shade it."""
        self.path(pts, cls, close=True)

    def region(self, outlines: Iterable[Iterable[Point]], cls: str, holes: bool = False) -> None:
        """One filled region made of several closed outlines, as a single path. A translucent
        fill is painted once over the whole region, so outlines that overlap -- the abutting
        runs of a rasterized area -- do not show darker where they meet. With `holes`, the
        even-odd rule applies instead: an outline inside another is a hole, as the inner wires
        of a section's face are."""
        d = " ".join("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z" for pts in outlines)
        if d:
            rule = ' fill-rule="evenodd"' if holes else ""
            self.add(f'<path class="{cls}"{rule} d="{d}"/>')

    def filled(self, pts: Iterable[Point], fill: str, stroke: str) -> None:
        """A closed shape with a translucent fill and its outline: `fill` a fill class
        (`fpurple`), `stroke` a stroke class (`"purple"`), so the area reads and so does its edge."""
        pts = list(pts)
        self.polygon(pts, fill)
        self.path(pts, stroke, close=True)

    def legend(
        self, origin: Point, rows: Iterable[tuple[str, str, str]], step: float | None = None
    ) -> None:
        """A swatch and caption per row, `(fill class, stroke class, caption)`, one under another
        from `origin`. For the hole a drawing leaves, where labels on the parts would crowd."""
        step = 1.7 * self.label_px if step is None else step
        w, h = 2.0 * self.label_px, 1.1 * self.label_px
        for i, (fill, stroke, caption) in enumerate(rows):
            x, y = origin[0], origin[1] + i * step
            self.filled([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, stroke)
            self.text((x + w + 0.7 * self.label_px, y + h - 1), caption)

    def runs(self, pts: Iterable[Point], cls: str) -> None:
        """A polyline broken wherever a point is NaN, as a plotted series with gaps is."""
        run: list[Point] = []
        for p in pts:
            if np.isnan(p[0]) or np.isnan(p[1]):
                if run:
                    self.path(run, cls)
                run = []
                continue
            run.append(p)
        if run:
            self.path(run, cls)

    def line(self, a: Point, b: Point, cls: str) -> None:
        self.add(
            f'<line class="{cls}" x1="{a[0]:.2f}" y1="{a[1]:.2f}" x2="{b[0]:.2f}" y2="{b[1]:.2f}"/>'
        )

    def arrow(self, a: Point, b: Point, color: str, head: float = 7) -> None:
        """A shaft from `a` to `b` with a filled head at `b`; `color` names a stroke class that
        has an `h<color>` fill (red, teal, green, purple, ink)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = b - a
        length = np.linalg.norm(d)
        if length < 1e-9:
            return
        u = d / length
        n = np.array([-u[1], u[0]])
        base = b - u * head
        self.line(a, base + u * 0.5, color)
        tri = [b, base + n * head * 0.42, base - n * head * 0.42]
        self.add(
            '<path class="h{}" d="M{:.2f},{:.2f} L{:.2f},{:.2f} L{:.2f},{:.2f} Z"/>'.format(
                color, *tri[0], *tri[1], *tri[2]
            )
        )

    def text(self, p: Point, s: str, cls: str = "lbl", anchor: str = "start") -> None:
        self.add(
            f'<text class="{cls}" x="{p[0]:.1f}" y="{p[1]:.1f}" text-anchor="{anchor}">'
            f"{_escape(s)}</text>"
        )

    def notes(
        self,
        origin: Point,
        lines: Iterable[str],
        cls: str = "lbl",
        step: float | None = None,
        anchor: str = "start",
    ) -> float:
        """Lines of text one under another from `origin`; returns the y below the last line.

        `step` defaults to 1.4 times the label size, the spacing the house figures use.
        """
        step = 1.4 * self.label_px if step is None else step
        i = 0
        for i, s in enumerate(lines, start=1):
            self.text((origin[0], origin[1] + step * (i - 1)), s, cls, anchor)
        return origin[1] + step * i

    def callout(
        self,
        target: Point,
        origin: Point,
        lines: Iterable[str],
        cls: str = "lbl",
        anchor: str = "end",
        leader: str = "rule",
    ) -> float:
        """Lines of text at `origin` with a leader line from `target` to the first line's near
        end, for a label that would sit on the geometry if placed beside its feature.

        The leader stops one label size short of the text on the anchored side, so it never
        runs into the letters; returns the y below the last line, as `notes` does.
        """
        side = {"end": 1.0, "start": -1.0}.get(anchor, 0.0)
        end = (origin[0] + side * 0.4 * self.label_px, origin[1] - 0.35 * self.label_px)
        self.line(target, end, leader)
        return self.notes(origin, lines, cls, anchor=anchor)

    def column(
        self,
        x: float,
        items: Iterable[tuple[Point, Sequence[str], str]],
        anchor: str = "start",
        leader: str = "rule",
    ) -> float:
        """Callouts `(target, lines, class)` stacked in one column at page `x`, beside a view
        too crowded to label inside.

        Each label sits level with its target unless the one above pushes it down, and they are
        placed in the order of their targets' heights, so no two leaders cross. Returns the y
        below the last label.
        """
        free = -math.inf
        for target, lines, cls in sorted(items, key=lambda item: item[0][1]):
            y = max(target[1] + 0.35 * self.label_px, free)
            free = self.callout(target, (x, y), lines, cls, anchor, leader) + 0.4 * self.label_px
        return free

    def dot(self, p: Point, cls: str = "dot", r: float = 2.6) -> None:
        self.add(f'<circle class="{cls}" cx="{p[0]:.2f}" cy="{p[1]:.2f}" r="{r:.1f}"/>')

    def ring(self, p: Point, color: str, r: float = 7.0) -> None:
        """An open circle round a point, to pick one mark out of several; `color` is a stroke
        class."""
        self.dot(p, f"ring {color}", r)

    def block(
        self,
        corner: Point,
        w: float,
        h: float,
        title: str,
        lines: Sequence[str] = (),
        cls: str = "box",
        title_cls: str = "klbl",
    ) -> None:
        """A box with a title and lines of text centered in it: a stage of a pipeline, a
        file's contents."""
        self.add(
            f'<rect class="{cls}" x="{corner[0]:.1f}" y="{corner[1]:.1f}" width="{w:.1f}" '
            f'height="{h:.1f}" rx="4"/>'
        )
        mid, step = corner[0] + w / 2, 1.4 * self.label_px
        self.text((mid, corner[1] + 1.6 * self.label_px), title, title_cls, "middle")
        self.notes((mid, corner[1] + 1.6 * self.label_px + 1.3 * step), lines, anchor="middle")

    def square(self, p: Point, cls: str, half: float = 4.0) -> None:
        """A square marker centered on `p`, the second marker shape after `dot`."""
        self.rect((p[0] - half, p[1] - half), 2 * half, 2 * half, cls)

    def marker(self, p: Point, shape: str, cls: str, size: float = 4.0) -> None:
        """A marker of one of five shapes -- "dot", "square", "triangle", "diamond", "cross" --
        centered on `p`, `size` its half width. Shape is the second encoding beside color, so a
        series reads in gray print and to a color-blind reader. A cross is two strokes, so give
        it a stroke class ("red"), where the others take a fill class."""
        x, y = p[0], p[1]
        if shape == "dot":
            self.dot(p, cls, size)
        elif shape == "square":
            self.square(p, cls, size)
        elif shape == "triangle":
            h = size * 1.15
            self.polygon(
                [(x, y - h), (x + size * 1.1, y + h * 0.75), (x - size * 1.1, y + h * 0.75)], cls
            )
        elif shape == "diamond":
            d = size * 1.3
            self.polygon([(x, y - d), (x + d, y), (x, y + d), (x - d, y)], cls)
        elif shape == "cross":
            self.line((x - size, y - size), (x + size, y + size), cls)
            self.line((x + size, y - size), (x - size, y + size), cls)
        else:
            raise ValueError(f"no marker shape {shape!r}")

    def paper(self) -> None:
        """Fill the page with its own color. A figure rasterized to PNG needs it: an SVG with
        no background is transparent, and a PNG viewer shows that as black or checkered."""
        self.add(f'<rect class="paper" width="{self.w}" height="{self.h}"/>')

    def image(
        self,
        href: str,
        corner: Point,
        w: float,
        h: float,
        clip: tuple[Point, float, float] | None = None,
    ) -> None:
        """A raster picture `w` by `h` at `corner`, shown only inside `clip` (a corner, width
        and height) when one is given, to crop a render without editing it."""
        attrs = ""
        if clip is not None:
            cid = f"clip{sum(1 for i in self.items if i.startswith('<clipPath'))}"
            (cx, cy), cw, ch = clip
            self.add(
                f'<clipPath id="{cid}"><rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" '
                f'height="{ch:.1f}"/></clipPath>'
            )
            attrs = f' clip-path="url(#{cid})"'
        self.add(
            f'<image{attrs} x="{corner[0]:.1f}" y="{corner[1]:.1f}" width="{w:.1f}" '
            f'height="{h:.1f}" xlink:href="{_escape(href)}"/>'
        )

    @contextmanager
    def clip(self, corner: Point, w: float, h: float) -> Iterator[None]:
        """Draw inside the box `w` by `h` at `corner` only, for the calls made in the `with`
        block: a view of geometry larger than its window, such as a circle round a hole, is cut
        at the window's edge rather than drawn across the labels and the page."""
        cid = f"clip{sum(1 for i in self.items if i.startswith('<clipPath'))}"
        self.add(
            f'<clipPath id="{cid}"><rect x="{corner[0]:.1f}" y="{corner[1]:.1f}" '
            f'width="{w:.1f}" height="{h:.1f}"/></clipPath>'
        )
        self.add(f'<g clip-path="url(#{cid})">')
        try:
            yield
        finally:
            self.add("</g>")

    def rect(self, corner: Point, w: float, h: float, cls: str) -> None:
        """An axis-aligned rectangle from its top-left `corner`."""
        self.add(
            f'<rect class="{cls}" x="{corner[0]:.1f}" y="{corner[1]:.1f}" '
            f'width="{w:.1f}" height="{h:.1f}"/>'
        )

    def dimension(
        self,
        a: Point,
        b: Point,
        label: str,
        cls: str = "axis",
        text_cls: str = "lbl",
        tick: float = 5.0,
        gap: float = 8.0,
    ) -> None:
        """A dimension line from `a` to `b` with end ticks across it and `label` beside its
        middle, `gap` to the left of travel. An empty `label` draws none, for a dimension
        labeled from a column beside a crowded view."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        n = np.array([u[1], -u[0]])
        self.line(a, b, cls)
        for p in (a, b):
            self.line(p - n * tick, p + n * tick, cls)
        if not label:
            return
        mid = (a + b) / 2 + n * gap
        anchor = "middle" if abs(u[0]) > abs(u[1]) else ("end" if n[0] < 0 else "start")
        self.text((mid[0], mid[1] + 0.4 * self.label_px), label, text_cls, anchor)

    def offset_dimension(
        self,
        a: Point,
        b: Point,
        label: str,
        offset: float,
        cls: str = "axis",
        text_cls: str = "lbl",
        extension_cls: str = "rule",
        gap: float = 8.0,
    ) -> None:
        """A drafting dimension of the distance from `a` to `b`: an extension line from each out
        to a dimension line `offset` page units to the left of travel, and the label beyond it.
        Give the points in the order that puts the left of travel away from the part."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        n = np.array([u[1], -u[0]])
        for p in (a, b):
            self.line(p + n * EXTENSION_GAP, p + n * (offset + EXTENSION_PAST), extension_cls)
        self.dimension(a + n * offset, b + n * offset, label, cls, text_cls, gap=gap)

    def markup(self) -> str:
        body = "\n".join(self.items)
        # Only a page with a picture names the xlink namespace, which `image` needs for
        # Inkscape 0.92; the rest stay as they were written.
        xlink = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if "xlink:" in body else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg"{xlink} viewBox="0 0 {self.w} {self.h}" role="img" '
            f'preserveAspectRatio="xMidYMid meet"><title>{_escape(self.title)}</title>'
            f"{style_sheet(self.label_px, self.title_px)}\n{body}\n</svg>\n"
        )

    def save(self, out: Path, name: str) -> Path:
        out.mkdir(parents=True, exist_ok=True)
        # The project stores text with Unix endings (.gitattributes); write them on any OS.
        (out / name).write_text(self.markup(), encoding="utf-8", newline="\n")
        return out / name
