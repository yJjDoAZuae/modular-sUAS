"""Find labels that collide or are cut off, in a written SVG figure.

A figure can pass every other check and still be unreadable: its labels can sit well inside
the page and still be piled on one another, or cut in half by the clip of the view they belong
to. An earlier set of design figures shipped like that, so a figure script's tests run these
checks on what it wrote.

The text boxes are estimated, not measured: every house label is monospace, so a label's width
is its character count times the face's advance. That is accurate to a fraction of a character,
which is what telling two labels apart needs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# A monospace face's advance, and how far its glyphs reach above and below the baseline, each
# as a fraction of the font size.
ADVANCE = 0.6
ASCENT = 0.8
DESCENT = 0.25
# No clip: a region larger than any page.
UNBOUNDED = 1e9

_TOKEN = re.compile(r"<g\b[^>]*>|</g>|<text\b[^>]*>[^<]*</text>")
_TRANSLATE = re.compile(r"translate\(\s*(-?[\d.]+)[\s,]+(-?[\d.]+)\s*\)")
_CLIP_DEF = re.compile(r'<clipPath\s+id="([^"]+)"\s*>\s*<rect\b([^>]*)/>', re.S)
_CLIP_USE = re.compile(r'clip-path="url\(#([^)]+)\)"')
_FONT = re.compile(r"text\.(\w+)\s*\{[^}]*font-size:\s*([\d.]+)px")
_VIEWBOX = re.compile(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"')

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Label:
    """One label's estimated box on the page, and the region it may occupy: the page cut by
    every clip that encloses it."""

    text: str
    box: Box
    clip: Box


def _attr(tag: str, name: str) -> float | None:
    m = re.search(rf'\b{name}="(-?[\d.]+)"', tag)
    return float(m.group(1)) if m else None


def _clips(svg_text: str) -> dict[str, Box]:
    """Each clipPath's rectangle, by id, as (x0, y0, x1, y1)."""
    out = {}
    for m in _CLIP_DEF.finditer(svg_text):
        x, y = _attr(m.group(2), "x") or 0.0, _attr(m.group(2), "y") or 0.0
        w, h = _attr(m.group(2), "width") or 0.0, _attr(m.group(2), "height") or 0.0
        out[m.group(1)] = (x, y, x + w, y + h)
    return out


def labels(svg_text: str, default_px: float = 10.0) -> list[Label]:
    """Every non-empty `<text>` in the figure, with its box and the region available to it.

    Two things a naive read gets wrong. A multi-panel figure puts each panel in a translated
    group, so the same local coordinates in two panels are far apart on the page; and a panel
    is usually clipped to its own rectangle, so a label inside the page can still be cut by its
    panel's edge. Both are followed here through the nesting of groups.
    """
    sizes = {name: float(px) for name, px in _FONT.findall(svg_text)}
    clips = _clips(svg_text)
    unbounded = (-UNBOUNDED, -UNBOUNDED, UNBOUNDED, UNBOUNDED)
    stack: list[tuple[float, float, Box]] = [(0.0, 0.0, unbounded)]
    out = []
    for m in _TOKEN.finditer(svg_text):
        tag = m.group(0)
        if tag == "</g>":
            if len(stack) > 1:
                stack.pop()
            continue
        ox, oy, clip = stack[-1]
        if tag.startswith("<g"):
            t = _TRANSLATE.search(tag)
            if t:
                ox, oy = ox + float(t.group(1)), oy + float(t.group(2))
            u = _CLIP_USE.search(tag)
            if u and u.group(1) in clips:
                c = clips[u.group(1)]
                clip = (
                    max(clip[0], c[0] + ox),
                    max(clip[1], c[1] + oy),
                    min(clip[2], c[2] + ox),
                    min(clip[3], c[3] + oy),
                )
            stack.append((ox, oy, clip))
            continue
        x, y = _attr(tag, "x"), _attr(tag, "y")
        s = tag[tag.index(">") + 1 : tag.rindex("<")]
        if x is None or y is None or not s.strip():
            continue
        cls = re.search(r'class="([^"]*)"', tag)
        px = max(
            (sizes.get(c, 0.0) for c in (cls.group(1).split() if cls else ())),
            default=0.0,
        )
        px = px or default_px
        anchor = re.search(r'text-anchor="(\w+)"', tag)
        a = anchor.group(1) if anchor else "start"
        w = len(_unescape(s)) * ADVANCE * px
        x0 = x + ox - {"start": 0.0, "middle": w / 2, "end": w}.get(a, 0.0)
        y0 = y + oy
        out.append(Label(s, (x0, y0 - ASCENT * px, x0 + w, y0 + DESCENT * px), clip))
    return out


def _unescape(s: str) -> str:
    return re.sub(r"&(#\d+|\w+);", "_", s)


def overlaps(svg_text: str) -> list[tuple[str, str]]:
    """Pairs of labels whose boxes intersect."""
    found = labels(svg_text)
    bad = []
    for i, a in enumerate(found):
        for b in found[i + 1 :]:
            if (
                a.box[0] < b.box[2]
                and b.box[0] < a.box[2]
                and a.box[1] < b.box[3]
                and b.box[1] < a.box[3]
            ):
                bad.append((a.text, b.text))
    return bad


def off_frame(svg_text: str) -> list[str]:
    """Labels cut off in the rendered figure, by the page's edge or by their own view's clip."""
    m = _VIEWBOX.search(svg_text)
    if not m:
        return []
    w, h = float(m.group(1)), float(m.group(2))
    bad = []
    for label in labels(svg_text):
        x0, y0, x1, y1 = label.box
        c = label.clip
        if x0 < max(0.0, c[0]) or y0 < max(0.0, c[1]) or x1 > min(w, c[2]) or y1 > min(h, c[3]):
            bad.append(label.text)
    return bad
