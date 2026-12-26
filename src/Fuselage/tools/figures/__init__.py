"""The drawing library every document figure is made with.

**Why a library.** The design documents carry many computed figures, one script per topic
(`tools/draw_*.py`). Each script used to bring its own page plumbing: a copy of the style sheet,
a closure placing model coordinates on the page, its own chart axes, and a `main`. Those copies
drifted -- three scripts rewrote the shared style sheet as a side effect of being imported, so
the font size of one script's figures depended on which other scripts the same process had
loaded. Here each piece exists once:

  * `svg` -- the page: the house style sheet (light and dark), lines, paths, arrows, text, dots,
    markers, boxes and blocks of notes.
  * `frame` -- placing model coordinates on the page: a scaled plane frame and an oblique
    projection for a three-dimensional sketch.
  * `chart` -- an x-y plot area with linear or logarithmic axes, ticks, grid lines and series.
  * `geometry` -- sampling the shapes figures draw: Bezier spans and chains, section outlines,
    rounded rectangles and corners, offsets and normals.
  * `figure_set` -- a script's `draw_all` and command line, and the check that the committed
    images are the ones the script draws.

A figure script keeps only what is particular to its figures: the data, and where each label
goes. Page coordinates are in SVG user units (pixels at 100 %), the page being a presentation
boundary; model geometry stays in meters until a `Frame` places it.
"""
