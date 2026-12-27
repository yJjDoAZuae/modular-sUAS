"""The drawing library every document figure is made with.

**Why a library.** The design documents carry many computed figures, one script per topic
(`tools/draw_*.py`). Each script used to bring its own page plumbing: a copy of the style sheet,
a closure placing model coordinates on the page, its own chart axes, and a `main`. Those copies
drifted -- three scripts rewrote the shared style sheet as a side effect of being imported, so
the font size of one script's figures depended on which other scripts the same process had
loaded. Here each piece exists once:

  * `svg` -- the page: the house style sheet (light and dark), lines, paths, arrows, text, dots,
    markers, boxes, blocks of notes, legends, clipped views, and labels on leaders.
  * `frame` -- placing model coordinates on the page: a scaled plane frame and an oblique
    projection for a three-dimensional sketch.
  * `chart` -- an x-y plot area with linear, logarithmic or log-then-linear axes, ticks, grid
    lines and series.
  * `plan` -- a plan view of a part's outlines: the page sized round its window, the clipped
    view, circles and rectangles, and one octant's copy into the whole part's frame.
  * `labels` -- finding labels that collide or are cut off by their view, in a written figure.
  * `geometry` -- sampling the shapes figures draw: Bezier spans and chains (with their
    tangents, curvature, length and splitting), section outlines, rounded rectangles and
    corners, offsets and normals.
  * `data` -- reading the commented measurement files under `doc/data/`.
  * `vsp` -- a cross-section as OpenVSP draws it, for figures that set the two side by side.
  * `bodies` -- small OML bodies built through the definition reader, for figures of the loft.
  * `render` -- renders of the real geometry: OpenSCAD into a local work directory, patched
    copies of `scad/`, and Inkscape for the labeled page.
  * `figure_set` -- a script's `draw_all` and command line, and the check that the committed
    images are the ones the script draws.

A figure script keeps only what is particular to its figures: the data, and where each label
goes. Page coordinates are in SVG user units (pixels at 100 %), the page being a presentation
boundary; model geometry stays in meters until a `Frame` places it.
"""
