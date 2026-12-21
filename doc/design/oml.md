# OML — Design

The OML module produces the outer mold line of the nose and tail as exact FreeCAD solids, at
every unit size `U`, built from a parametric definition that OpenVSP can also read and write. It
is the surface every cowl is cut from ([cowl.md](cowl.md)), and it replaces the current import of
OpenVSP's STEP export.

---

## Use Case Decomposition

```mermaid
flowchart LR
    subgraph Actors
        designer["Airframe designer"]
        analyst["Aerodynamic analyst"]
        sweep["Sweep operator"]
    end
    designer --> uc1["UC-OML-1 Author a shape in OpenVSP<br/>and import it as an exact OML"]
    designer --> uc2["UC-OML-2 Export an OML<br/>to an equivalent .vsp3"]
    analyst --> uc2
    designer --> uc3["UC-OML-3 Verify a .vsp3 and an OML<br/>are equivalent"]
    analyst --> uc3
    sweep --> uc4["UC-OML-4 Build a cowl from<br/>the exact OML at any U"]
    designer --> uc5["UC-OML-5 Write or edit a shape<br/>in its definition file"]
    designer --> uc6["UC-OML-6 Render views of the OML<br/>to confirm it visually"]
    designer --> uc7["UC-OML-7 Edit an exported shape in OpenVSP<br/>and import the edit back"]
    designer --> uc8["UC-OML-8 Label a free-form station's t<br/>to match its neighbors"]
```

| ID | Use Case | Primary Actor | Mechanism |
| --- | --- | --- | --- |
| UC-OML-1 | Author a new nose or tail shape in OpenVSP, then import the `.vsp3` with its mirror planes to an exact FreeCAD OML solid | Airframe designer | Import (§4) |
| UC-OML-2 | Write a `.vsp3` equivalent to a FreeCAD OML, for aerodynamic analysis or further editing in OpenVSP | Airframe designer, aerodynamic analyst | Export (§5) |
| UC-OML-3 | Check that a `.vsp3` and a FreeCAD OML describe the same shape within tolerance, in either direction | Airframe designer, aerodynamic analyst | Equivalence check (§6) |
| UC-OML-4 | Supply the cowl construction with the OML solid at any `U` | Sweep operator | `cowl_tree`, through the OML builder (§3) |
| UC-OML-5 | Specify a new shape, or change one, by editing its definition file by hand | Airframe designer | Definition file (§2.3) |
| UC-OML-6 | Render views of the FreeCAD OML, with its stations, mirror planes and curvature shown, to confirm the shape is what was meant | Airframe designer | Render workflow (§7) |
| UC-OML-7 | Edit an exported shape in OpenVSP, then import the edited `.vsp3` so that the edit reaches the definition and the FreeCAD OML as it looked in OpenVSP | Airframe designer | Export (§5), then import (§4), which writes the definition from the file alone ([OQ-DES-OML29](#open-questions)) |
| UC-OML-8 | Write the `t` labels of a free-form station from its neighbors, with a weight between them where it has two, so that the loft joins like points | Airframe designer | The `t`-label tool (§3.3) |

These refine UC-9 of the [FreeCAD migration architecture](../architecture/freecad_migration.md),
whose "driven OpenVSP path" this makes two-way.

---

## Geometry Structure

**Status.** Written 2026-11-29. The definition file, the import and export of today's shapes,
the exact construction of today's section types and the cowl's use of the solid are implemented;
what is not is labeled **Not yet implemented** where it is described, with the plan item that
builds it ([the implementation plan](../implementation/oml.md)). The module it replaces is
[`oml_blank.py`](../../src/Fuselage/freecad/oml_blank.py), described in §1. The decided design is
stated as such, and what is not yet decided is an open question.

One OML definition, read from or written to a `.vsp3`, from which FreeCAD builds the exact solid
that the cowls are cut from. The equivalence check compares the solid with OpenVSP's own
evaluation of the same `.vsp3`. The path below is built for today's section types, with
controls set or left blank. Not yet built: a square corner whose two sides' second derivatives along the body differ
(IP-OML-73, open in OQ-DES-OML71); the table airfoils, the cambered 16-series, the Kármán–Trefftz airfoil and some 4-digit mean lines
(IP-OML-50 and IP-OML-88 to IP-OML-90); a Cobra whose section exponent leaves 1 or passes from 2 to above it
(IP-OML-113 and IP-OML-114, open in OQ-DES-OML101 and OQ-DES-OML102); and an export that holds
the equivalence tolerances in a span of rounded rectangles, in a span closing to a point, and at a round, edge or
sharp cap on an angled end, and one whose slew tips a section past its corner (IP-OML-92 to IP-OML-95, open in OQ-DES-OML88 to OQ-DES-OML91).

```mermaid
flowchart LR
    file["definition file §2.3<br/>(edited by hand)"] <-->|"read / write"| defn["OML definition<br/>stations, cross-sections,<br/>loft controls, mirror planes"]
    tool["t-label tool §3.3<br/>(free-form stations)"] -->|"writes t"| defn
    vsp3[".vsp3"] -->|"import §4"| defn
    planes["mirror planes<br/>(input to the import §4)"] --> defn
    defn -->|"export §5"| vsp3
    defn -->|"exact construction §3"| cell["one symmetry cell<br/>(FreeCAD, mm)"]
    cell -->|"mirror across each plane"| solid["OML solid"]
    solid --> cowl["cowl_tree<br/>(cowl.md)"]
    solid -->|"render §7"| views["rendered views<br/>for the designer"]
    vsp3 -->|"OpenVSP API evaluation"| check["equivalence check §6"]
    solid --> check
```

The path it replaced for `cowl_tree` (IP-OML-18). [`cowl.py`](../../src/Fuselage/freecad/cowl.py), the earlier direct port, still takes it:

```mermaid
flowchart LR
    vsp3["cad/modular_sUAS_nose_tail.vsp3"] -->|"tools/oml_export.py"| step["oml/vsp_nose.step<br/>oml/vsp_tail.step"]
    step -->|"oml_blank.surface:<br/>read, repair, symmetrize y = 0,<br/>condition knots"| blank["blank solid"]
    blank -->|"cowl_tree.blank: scale by U"| cowl["cowl_tree"]
```

---

## 1. Why the STEP import is replaced — §1

**Decided 2026-11-30: the OML is built outside OpenVSP, and the STEP export is no longer used.**
FreeCAD builds the OML from its definition (§2, §3). OpenVSP remains a design and analysis tool,
reached through the `.vsp3` in both directions (§4, §5), never through its exported surface. The
reasons are the measured defects of that surface in §1.

The cowl's outer surface reaches FreeCAD today as OpenVSP's STEP export of its own lofted
surface ([cowl.md §1](cowl.md#1-the-openvsp-shape-representation--where-the-surface-comes-from)).
That surface is OpenVSP's, faithfully transferred, and four of its properties cannot be fixed
downstream.

### 1.1 The loft overshoots where it blends two kinds of cross-section

OpenVSP lofts between cross-sections by joining points of equal curve parameter. The nose
blends a circle (its cross-section at 18 mm from the tip at `U` = 3) into a rounded rectangle
(at 150 mm). On the circle the parameter is spread evenly around the section; on the rounded
rectangle the corner-to-side junction is packed into a few spans, by OpenVSP's re-approximation of
the section (§2.4, step 1). Between the two, the
surface's curvature across the section overshoots at that junction. Measured 2026-11-29 on the
STEP surface as read, at `U` = 3, along the junction's knot line:

| Distance from the tip | Section | Curvature at the junction | Corner curvature |
| --- | --- | --- | --- |
| 18 mm | circle (a cross-section) | 0.0078 mm⁻¹, no overshoot | 0.0078 mm⁻¹ |
| 26 mm | blend | 0.14 mm⁻¹ | 0.0085 mm⁻¹ |
| 58 mm | blend | **0.83 mm⁻¹ (radius 1.2 mm)** | 0.020 mm⁻¹ |
| 90 mm | blend | 0.41 mm⁻¹ | 0.029 mm⁻¹ |
| 125 mm | blend | 0.060 mm⁻¹ | 0.033 mm⁻¹ |
| 150 mm and aft | rounded rectangle (a cross-section) | 0.038 mm⁻¹ | 0.033 mm⁻¹ |

The ridge is a property of the surface as designed in OpenVSP, not an export error: the section
edges FreeCAD slices from the conditioned blank and the STEP surface as read agree with each
other at every point measured. It scales with the part, so at `U` = 1 it reaches 2.5 mm⁻¹, a
radius of 0.4 mm, against a 0.6 mm wall. It is an edge of about 2° in the surface as designed,
which OpenVSP's surface squeezes into that radius (§3.8). An inward offset of a curve bent tighter than the
offset distance folds over itself, and this ridge is where the cowl interior's offsets are
refused ([OQ-DES-CW37](cowl.md#open-questions)).

### 1.2 The tail's surface narrows to radii far below its wall

The tail is a loft from a 100 × 100 mm rounded rectangle to a 60 × 30 mm one (at `U` = 1), both
with 10 mm corners, so no radius below 10 mm is intended anywhere in it. Its STEP surface has
narrow strips, on two of its faces, across which the curvature of a section rises far above
that. Measured 2026-11-29 at `U` = 1, every 2 mm along the cowl's 96 mm cell from the end nearest
the midbody. The tightest radius at each station was taken from the STEP surface's own section
curvature, which agreed with the FreeCAD section edge's to within 20 %:

| Distance aft of the cell's forward end | Tightest radius in the surface | Width of the strip in the section |
| --- | --- | --- |
| 0 to 8 mm | 8.7 to 8.9 mm | 0.19 to 0.25 mm |
| 10 mm | 8.3 mm | 0.50 mm |
| 32 mm | 1.0 mm | 0.43 mm |
| 40 mm | 0.61 mm | 0.40 mm |
| 72 mm | 0.17 mm | 0.26 mm |
| 80 mm | 0.14 mm | 0.054 mm |

The radius is below the 0.6 mm wall at 27 of the 49 stations, every one from 42 mm to 94 mm aft,
and falls to 1/70 of the intended corner. The curvature agrees between the STEP surface as read
and the surface `oml_blank` conditions, so the import neither adds nor removes it. Whether
OpenVSP's own evaluation of the loft has it was not measured. At these stations the raw section
offsets by the wall thickness in 2 to 5 pieces, at 20 of the 49 stations. A radius below the
offset distance makes a fold that no offset can resolve correctly, but it does not decide every
split on its own ([OQ-DES-CW37](cowl.md#open-questions) evidence).

A second defect sits beside it and belongs to the slicing, not the surface. At the ends of two
other section edges, the edge FreeCAD cuts from the surface with a plane hooks to radii of 0.03
to 2.3 mm where the surface itself is 6 to 12 mm. The section is the kernel's approximation of
the plane's intersection with the surface. Replacing the import does not remove this by itself:
any surface cut with a plane is subject to it.

### 1.3 Its arcs are not arcs

OpenVSP's cross-sections are polynomial. The rounded rectangle's 30 mm corner (at `U` = 3) has
curvature from 0.0068 to 0.038 mm⁻¹ where a true 30 mm arc is 0.0333 mm⁻¹ throughout. A
polynomial cannot represent a circle exactly, so no setting in OpenVSP changes this.

### 1.4 Nothing enforces its symmetry or its continuity at the mirror planes

The cowls are built in one symmetry cell and mirrored: the nose's eighth across its two cell
planes and y = 0, the tail's half across y = 0
([cowl_interior_surface.md §4.5](cowl_interior_surface.md#45-closing-the-solid)). `oml_blank` makes the
surface exactly symmetric about y = 0 by keeping one half and mirroring it, because OpenVSP's
two sides agree only to about 0.001 mm ([OQ-DES-CW20](cowl.md#open-questions)). Nothing makes
the surface meet the nose's diagonal and x = 0 planes square. At the stations measured on
2026-11-29 it happens to, to about 1e-12 rad, but that is a property of this one export, not a
guarantee, and a shape authored later need not have it.

### 1.5 What the import does to cope, and what goes with it

`oml_blank` reads the STEP with a foot-to-meter correction for a unit label OpenVSP's writer
cannot change ([cowl.md §2.1](cowl.md#21-three-consequences-each-of-which-is-a-trap)), repairs
the tail's folded aft closure ([OQ-DES-CW13](cowl.md#open-questions)), symmetrizes about
y = 0, and reparameterizes and subdivides the surface's knots so that OCC's booleans behave on
it ([OQ-DES-CW17](cowl.md#open-questions)). Every one of those steps exists because of the
import. An OML built in FreeCAD from the definition needs none of them; the boolean robustness
they bought is a requirement the new OML must meet on its own (§3.4).

---

## 2. The OML definition — §2

One definition describes a shape, and both tools are derived from it.

### 2.1 What it holds

Each segment of the definition holds exactly what an OpenVSP `FuselageGeom` holds, so that a
`.vsp3` reads into it and writes back from it without loss
([cowl.md §1.2](cowl.md#12-the-representation-sections-skinning-loft)):

- **Segments** (decided 2026-12-15, [OQ-DES-OML44](#open-questions)): one or more, each its own
  loft with everything listed below but the limits, and each one OpenVSP fuselage component.
  The segments are fused into one solid where they overlap along the body, as twin intake ducts
  that converge on one engine and the round body behind it are. A definition is always a list of
  segments; a shape of one loft is a list of one. The import is given the names of the components
  that are one OML's segments, and the export writes each segment as a component of its name
  (decided 2026-12-15, [OQ-DES-OML46](#open-questions)). The definition file is a list of
  segments, `[[segment]]` ([oml_definition.md](../schemas/oml_definition.md)) (IP-OML-41), which
  the import and export carry as components (IP-OML-43) and the builder fuses into one solid
  (§3.2; IP-OML-42). The rendered views take one segment and the cowls one segment without copies,
  each refusing more. A segment may be a body of revolution, of either of two kinds, a
  round run of circles or a revolved cross-section, each built the same way whether it is one
  segment or the whole body (decided 2026-12-15, [OQ-DES-OML45](#open-questions); §3.9).
  Segments that do not all meet are kept as one compound of separate solids (§3.2).
- **Placement** (decided 2026-12-16, [OQ-DES-OML64](#open-questions)): every segment, of every
  kind, holds a location `location_m` (three numbers, m) and a rotation `rotation_rad` (three
  numbers, rad), each zero when left out, and may name another segment of the definition as its
  parent. A point $\mathbf{p}$ of the segment, in its own frame, goes to
  $\mathbf{l} + \mathbf{R}_x \mathbf{R}_y \mathbf{R}_z \mathbf{p}$: turned about the segment's
  origin about the fixed $z$ axis, then $y$, then $x$, then moved by the location $\mathbf{l}$,
  as OpenVSP places a component with its `Origin` at 0. With a parent, the result is then placed
  by the parent's placement, and so on up the chain, which must end and never loop back. This is
  OpenVSP's parent and child with both attach flags set to the component. A segment's stations
  and mirror planes are in its own frame, so a turned or offset piece keeps its own symmetry, and
  copies are made about the model's origin after it is placed. The import reads OpenVSP's whole
  transform, folding a nonzero `Origin` $c$ along the axis exactly into the location
  ($\mathbf{l} + \mathbf{c} - \mathbf{R} \mathbf{c}$), and refuses OpenVSP's other attach
  modes; the export writes `Origin` 0, the rotations in degrees, the parent (created before its
  child) and both attach flags. Measured exact against OpenVSP
  ([oml64_placement.csv](../data/oml64_placement.csv)). The import reads a component's stations
  from its own origin, so a segment's stations always start at 0 on import and where the first
  one sat goes into the location: a definition whose first station is at $x_0 \ne 0$
  exports and
  imports back as the same body with its stations shifted by $-x_0$ and $x_0$ added along its
  turned $x$ axis to its location. Today's tail is such a body, at 0.15 m. The FreeCAD builder
  places each segment's solid by its composed placement, a rigid motion of exact geometry, before
  making its copies (IP-OML-69). The equivalence check places the solid and the definition's
  points the same way, so that it compares them with OpenVSP's surface in the model's frame and
  reports positions there (§6).
- **Stations**: the position of each cross-section along the segment's own $x$ axis, in model
  units, from its origin.
- **A cross-section per station**: its type and that type's parameters (for a rounded
  rectangle, width, height and corner radii; for an ellipse, its axes; and so on).
- **Loft controls per station and side**: angle, strength, curvature, slew and the continuity
  order (`ContinuityTop` and the like: C0, C1 or C2 along the body), with the flags that set them
  and tie sides together. What each means is in §2.4.
- **Mirror planes**: the planes the shape is symmetric about, which the FreeCAD construction
  enforces. They are a field of the definition file, each given by its unit normal; a `.vsp3`
  does not record them, so the import takes them as an input and writes them into the definition
  file it produces ([OQ-DES-OML4](#open-questions), resolved 2026-11-30).
- **Copies** (decided 2026-12-15, [OQ-DES-OML43](#open-questions)): OpenVSP's component symmetry,
  copies of the whole body reflected in a plane (`Sym_Planar_Flag`: XY, XZ, YZ) or rotated about
  an axis (`Sym_Axial_Flag`, with `Sym_Rot_N` copies), held per segment, apart from its mirror
  planes. A
  mirror plane states the body's own symmetry and constrains its stations; a copy adds another
  body, which need not be symmetric about the copy's plane and may overlap the first, as twin
  intake ducts that converge on one engine do. A `.vsp3` records copies, so the import reads them
  and the export writes them. Only copies in the model's own frame are held. The definition
  file holds them per segment as `[segment.copies]`, in the coordinate planes and about the
  coordinate axes that OpenVSP copies in and about
  ([oml_definition.md](../schemas/oml_definition.md)), refusing a copy plane that is a mirror
  plane (IP-OML-38). The import reads them and the export writes them (IP-OML-39), and the
  builder makes and fuses them (§3.2; IP-OML-40). The cowls refuse a body with copies until
  [OQ-DES-CW44](cowl.md#open-questions) is decided.
- **The analysis tessellation**: the number of points around the body (OpenVSP's `Tess_W`) and
  along each span (`SectTess_U`) that OpenVSP's analysis tools facet the surface with. It is not
  part of the shape and drives nothing here: the equivalence tolerances and the stations the export
  adds follow from the body's size (§5, §6), and the facet counts are the analyst's, adjusted in
  OpenVSP as part of the analysis (decided 2026-12-16, [OQ-DES-OML24](#open-questions), which
  superseded the station budget of [OQ-DES-OML26](#open-questions) and
  [OQ-DES-OML28](#open-questions)). The definition records it, the import reads the file's own
  values and the export writes them back, so an analyst's choice survives a round trip; today's
  bodies record the committed `.vsp3`'s. Specified in the schema (IP-OML-29); implemented in
  the reader, the import and the export (IP-OML-30).

### 2.2 The definition, not either tool's surface, is the shape

OpenVSP's surface is OpenVSP's evaluation of the definition; the FreeCAD solid is an exact
construction from it. Where the two differ, the FreeCAD solid is the one the parts are built
from, and the difference is OpenVSP's departure from exact, which the equivalence check (§6)
measures and reports rather than hides.

**Exactness matters in FreeCAD, not in OpenVSP.** The parts are cut from the FreeCAD solid, so
it must be exact. OpenVSP's representation needs only to be faithful to the accuracy of the
analysis tools run on it, and most of OpenVSP's analysis tools work on a discretized surface (a tessellation
or a panel mesh), whose own error is far larger than a cubic's approximation of an arc. Where the
two representations cannot both be exact, OpenVSP's is the one approximated, to a tolerance set
by its analysis tools rather than by the parts' tolerances ([OQ-DES-OML3](#open-questions)).

### 2.3 The definition file

**Implemented** (IP-OML-1 to IP-OML-3: [`tools/oml/definition.py`](../../src/Fuselage/tools/oml/definition.py) reads and writes it; schema
[oml_definition.md](../schemas/oml_definition.md)). The definition has a file encoding a designer reads and edits by hand,
and it is the primary way to specify a shape: a new nose or tail can be written in it directly,
without OpenVSP (UC-OML-5). Importing a `.vsp3` (§4) produces one, and exporting (§5) reads one.

The file:

- holds everything in §2.1, mirror planes included, and nothing that can be derived from it;
- states every dimensional value's unit in its key, by the project's suffix convention
  (`width_m`, `angle_rad`), in SI;
- allows comments, so that a designer can record why a value is what it is;
- is checked when it is read, against every constraint the construction relies on, and an error
  names the file, the station and the field, not a failure later in the geometry. The checks:
  - stations in order along the body, and positive dimensions;
  - a rounded rectangle's corner radius no more than half the side it sits on;
  - each mirror plane through the body axis, given by a unit normal;
- is written by the tools in the same layout a designer would write by hand, so that a file
  that went through an import or an export still reads as a designer's file.

**The file is TOML** ([OQ-DES-OML5](#open-questions), resolved 2026-11-30): one table per
station, with its cross-section and its loft controls as nested tables, and the mirror planes in a
table of their own. It is read with the standard library's `tomllib`. The tools never rewrite a
designer's file, so a designer's comments are never lost: an import writes a fresh definition
file, and the builder and the export only read. Its fields are specified in
[oml_definition.md](../schemas/oml_definition.md).

**Under mirror planes a station holds only its symmetry cell's values** (decided 2026-12-15,
[OQ-DES-OML41](#open-questions)). Where the body has mirror planes, every station is symmetric
about each of them, so a station gives only the values of its part of the symmetry cell (§3.2),
and the reader derives the rest by reflection. A value that belongs to one place around the
section is given only for the places in the cell: under the vertical and horizontal planes, a
rounded rectangle's one corner radius and the controls of the right and top sides; with the
diagonal plane as well, the right side's controls alone; a free-form section's points and `t`
along the cell's stretch, ending square to each plane, which where the diagonal plane cuts a
corner means half a corner. A value the planes fix from another is not written either: a square
under the diagonal plane gives its width alone. A file that gives a value outside the cell is
refused, naming the file, the station, the field and the plane, so a value can never be written
and then dropped by the build. A body without mirror planes states each station whole. The import
still refuses a `.vsp3` that is not symmetric about the planes it is given (§4), and writes the
cell's values; the export reflects them to the full set OpenVSP stores. Built in
[`oml/symmetry.py`](../../src/Fuselage/tools/oml/symmetry.py) and the reader (IP-OML-56). The
schema lists what each set of planes leaves
([oml_definition.md](../schemas/oml_definition.md#segmentmirror_plane)). Three consequences of the
rule:

- **A single value is every held place's.** `all_sides` and a corner radius given as a number stand
  for the sides and corners the cell holds, so today's nose still writes one radius and one set of
  controls. It no longer writes its squares' heights.
- **A Bezier section ends a segment on each plane.** The import cuts a segment that crosses one,
  which moves neither its curve nor its $t$. A polygon or a Hermite spline needs no point there: its
  last point joins its own image, square to the plane.
- **The planes must leave $1/2^k$ of the section for $k$ planes**, since the body is mirrored across
  each in turn (§3.2): one plane, two at right angles, or three 45° apart. Another set, which would
  overlap itself or leave gaps when built, is refused where it is read.

**A station may name its own symmetry** (decided 2026-12-15, [OQ-DES-OML54](#open-questions)):
left to right, top to bottom, or both, one to one with OpenVSP's per-station settings (a rounded
rectangle's radius symmetry, an edit curve's right-left symmetry, the side ties of the loft
controls). The station then holds only the values of the cell its own symmetry and the body's
mirror planes leave together, under the same rule: the reader derives the rest by reflection and
refuses a value outside the cell. For the slew a station's named symmetry is a tie on values, as
OpenVSP's ties are (decided 2026-12-16, [OQ-DES-OML20](#open-questions)): the slew of a side the
station's plane crosses, the right and left under top-to-bottom symmetry, is held as that side's own
value rather than derived by reflection, so the station's surface need not be symmetric about that
plane. A mirror plane of the body allows no such slew (§3.2). The diagonal plane cannot be named at
a station, since OpenVSP has no setting for it. The import reads OpenVSP's settings into the station's symmetry, keeping
those OpenVSP turns on for a new section; the export writes the station's named symmetry together
with the settings the body's planes imply, which on today's nose and tail moves OpenVSP's surface
by 0 m and keeps OpenVSP mirroring the designer's edits. The station's symmetry is about its own
center, so it places no limit on `y_m` and `z_m`. One setting is left off where OpenVSP's would
change the shape: an edit curve's left-to-right symmetry makes OpenVSP add points at the section's
top and bottom, which moves a Hermite spline 100 mm wide by 4 mm, so it is written only where the
section has points there. Because OpenVSP ties a new section's radii and sides whether or not its
shape is symmetric, the import names a symmetry only where the section's own values have it: a
skewed rectangle is imported whole. Today's tail names one, `top_bottom` on its 100 mm square.
Built by IP-OML-58 in [`oml/definition.py`](../../src/Fuselage/tools/oml/definition.py) and
[`oml/vsp_io.py`](../../src/Fuselage/tools/oml/vsp_io.py).

**Each end records its OpenVSP closure** (decided 2026-12-07, [OQ-DES-OML22](#open-questions)).
A first or last station that is not a point may carry a closure, one to one with OpenVSP's
fuselage end caps (§3.8, "OpenVSP's end caps"): a type, one of open, flat, point, edge, sharp and
round, and OpenVSP's length factor, offset, strength and sweep flag. Each left out takes
OpenVSP's default: open, 1, 0, 0.5 and off. The export writes the closure to `CapUMinOption` and
its parameters at the first station, `CapUMaxOption` and its parameters at the last, and the
import reads them back. Only the parameters a type uses are written, and a file that writes
another is refused: the length factor, offset and sweep flag for edge, sharp and round caps, and
the strength for the sharp cap alone, which is the only one whose construction uses it. OpenVSP
itself fixes a round cap's strength at 1 and an edge cap's at 0, and resets an open or flat end's
length, offset and strength (`Geom::UpdateEndCaps`); the definition holds the same values, so a
closure reads back equal after a trip through a `.vsp3`. OpenVSP's four round, extended options are
refused by name on import, since their construction was not characterized. In FreeCAD an open, flat or point end is closed by
the planar face of §3.3 item 11; edge, sharp and round caps are built by §3.3 item 12.

**A point station in its neighbor's plane is not a way to write a flat end.** A definition file
whose first or last station is a point lying in its neighbor's plane, with angles of ±90° and zero
curvature toward it on every side, is refused, naming the station and saying to write the
neighbor's closure instead. The import from OpenVSP, where a `.vsp3` may close an end that way, as
today's does, converts such a station into a flat closure on its neighbor and drops it.

Dropping the station shortens the list of neighbors that sets each station's length scale (§2.4,
step 4), and the span to a point in the end plane, the larger of the end station's half width and
half height, is often the shorter one. So the import multiplies every remaining station's strengths
and curvatures by its length scale before the drop over its length scale after, which leaves each
derivative, and so the surface, unchanged. On today's tail both stations' scales change: station 1's
from 50 mm, its half width to the forward point, to 107.8 mm, its span to station 2, so its strength
of 1.5 becomes 0.696; and station 2's from 30 mm to the same 107.8 mm, so its strengths of 3.0,
1.25 and 0.75 become 0.835, 0.348 and 0.209. Without the rescaling the tail's surface lies up to
9.1 mm from OpenVSP's, and its volume 3.4 % short. Today's nose keeps its scales, since each end
station's other span is no longer than the one to its point.

**How the controls change across a corner is not a field.** Every corner spreads its sides'
controls by the same quintic rule (§3.3, decided 2026-12-05), so the definition file carries no
per-corner rule and a round trip through a `.vsp3` loses nothing of it. OpenVSP itself splines the
side values around the section instead (§2.4), and the difference between the two surfaces is the
equivalence check's to report (§6).

### 2.4 How OpenVSP evaluates the definition

This is what the definition's cross-sections and loft controls mean in OpenVSP. It was read on
2026-12-01 from the source of OpenVSP 3.50.5 (tag `OpenVSP_3.50.5`) and of Code-Eli, the geometry
library it bundles (commit `709ed73`), and confirmed by reconstruction (end of this section). The
import and export (§4, §5) carry these controls, and the equivalence check (§6) compares against the
surface they produce. Lengths are in m (model units) and angles in rad; OpenVSP stores angles in
degrees.

**Parameters.** A body with stations $i = 0, \dots, n-1$ is a surface $\mathbf{S}(u, t)$. The
lengthwise parameter $u$ runs from 0 to $n - 1$ with station $i$ at $u = i$, so every span has unit
parameter length whatever its physical length. The section parameter $t$ runs from 0 to 4 around
every cross-section, from its right side through its bottom, left and top at $t$ = 1, 2 and 3.
$\mathbf{C}_i(t)$ is station $i$'s cross-section, placed in space.

The steps below run in this order. Steps 1 to 5 happen once per station, step 6 sets what each
station imposes, and steps 7 and 8 build the surface from all of them.

```mermaid
flowchart LR
    subgraph station["Per station i"]
        s1["1. build the named curve,<br/>then re-approximate it:<br/>C_i(t), junctions T_i"]
        s2["2. assumed-circle<br/>direction w(t)"]
        s3["3. spline the four side<br/>controls around t:<br/>θ, φ, S, K"]
        s4["4. length scale ℓ_i<br/>from the shorter<br/>neighboring span"]
        s5["5. sample d_k and e_k at T_i,<br/>spline them:<br/>fields D_i(t), E_i(t)"]
        s1 --> s5
        s2 --> s5
        s3 --> s5
        s4 --> s5
    end
    s6["6. continuity and flags:<br/>which D and E each<br/>station imposes"]
    s7["7. one polynomial per span<br/>for each t: quintic Hermite<br/>when both ends impose D and E"]
    s8["8. split every station at<br/>the union of junctions;<br/>carry control points lengthwise"]
    s5 --> s6 --> s7 --> s8
```

**1. Each cross-section is re-approximated before lofting.** OpenVSP first builds the curve the type
names.

- **Circle.** Four cubic Bézier quarter-arcs, one per unit of $t$.
- **Rounded rectangle.** A polygon through the side midpoints, at integer $t$, and the corners.
  - **Corner rounding.** Each corner is cut back along both sides by $r/\tan(\alpha/2)$, with
    $\alpha$ its interior angle. It is replaced by the tangent arc of radius $r$ (m), as two cubic
    Bézier halves with handle length $\tfrac{4}{3}\tan(\beta/4)\,r$, where $\beta$ is each half's
    turn. A corner is therefore a circular arc, to a cubic's accuracy, at any keystone or skew.
  - **Corner placement.** The corner vertex sits at $t = q + \tfrac{1}{2}$ in quarter
    $q = 0, \dots, 3$ when `RoundRectXSec_KeyCorner` is set. That is OpenVSP's default, and every
    rounded rectangle in today's model has it. Otherwise the corner sits at the fraction of the
    quarter's polygon length.
  - **Parameter speed.** The arc takes over the parameter interval of the straight lengths it
    replaces, so the parameter speed steps at every arc end. A 90° arc runs at $\pi/4 = 0.785$ of
    the speed of the sides it replaces; the nose's measured ratio is 0.82/1.045 = 0.785
    (§3.8).

Every cross-section except a point is then rebuilt as a piecewise cubic Hermite curve. Each half,
$t \in [0, 2]$ and $[2, 4]$, is split where its tangent direction turns by more than 0.01 rad. Each
piece is bisected at least twice and at most twelve times, until a cubic through the original's end
points and one-sided end derivatives lies within

$$
\epsilon = 10^{-6}\sqrt{w^2 + h^2}
$$

of the original. The cubic is checked at its midpoint and at the original's junctions and segment
midpoints; $w$ and $h$ are the section's width and height (m).

- **Junctions.** An arc's ends are tangent-continuous, so they are not split at. Since they seldom
  fall on a binary fraction of $t$, the bisection crowds segments of $\Delta t = 2^{-11}$ around each
  one. The junctions $T_i = \{t_{ik}\}$ that remain set the section's parameterization and, in step
  5, where its lengthwise data is sampled. There are 8 on a circle (every half unit of $t$), 88 on
  the nose's 100 mm square with 10 mm corners, and 122 on the tail's 30 × 60 mm rectangle.
- **The bridging segment.** Within the one segment that bridges each arc end, the section's radius
  dips to 7.5 to 8.8 mm against the 10 mm corner, over about 0.05 mm of its length. This was
  computed from a replica of the re-approximation, not measured on OpenVSP.

![the rounded rectangle's section parameter, its junctions and its parameter speed](img/oml_loft/parameter.svg)

The left view is the nose's 100 mm square, with a red tick at each of its 88 junctions after
re-approximation. They are sparse along the sides and crowd at the eight arc ends, where the
bisection keeps halving the segment that bridges the speed step. The right view is the first
quarter's parameter speed, the distance moved per unit of $t$. It is 100 mm on the sides and
falls to 78.5 mm on the corner arc, shaded, between $t$ = 0.4 and 0.6. The ticks under the axis
are the same junctions.

**2. Angles are measured in the frame of an assumed circle.** Each station's plane has unit normal
$\hat{\mathbf{p}}$, pointing toward increasing $u$, and in-plane unit vectors
$\hat{\mathbf{e}}_w$ toward its right side ($t = 0$) and $\hat{\mathbf{e}}_b$ toward its bottom
($t = 1$). The outward direction an angle is measured from is the one a circle evenly
parameterized in $t$ would have:

$$
\hat{\mathbf{w}}(t) = \cos\!\left(\frac{\pi t}{2}\right)\hat{\mathbf{e}}_w
 + \sin\!\left(\frac{\pi t}{2}\right)\hat{\mathbf{e}}_b .
$$

It depends on $t$ alone, not on the section's shape. On a rounded rectangle it is the outward
normal only at the side midpoints and, with key corners, at the arc midpoints; on the nose's square
at $t = 0.25$, a point on a side, it is 22.5° from the side's normal.

![the assumed-circle direction against the true normal on the 30 × 60 mm rounded rectangle](img/oml_loft/frame.svg)

The figure shows the tail's 30 × 60 mm section at four values of $t$. Red is
$\hat{\mathbf{w}}(t)$ and teal the section's true outward normal; δ is the angle between them.
δ is a property of the section and its parameter, and reaches 30° on this section. It
matters only where the angle θ is not zero (step 5), which [OQ-DES-OML10](#open-questions)
takes up.

**3. Controls are spread around the section by a spline.** Each station has two sides: L, toward
the previous station, and R, toward the next. Each side has four values of each control, at the
right, bottom, left and top ($q = 0, 1, 2, 3$):

- an angle $\theta_q$ (rad);
- a slew $\varphi_q$ (rad), entered negated at the bottom and left;
- a strength $S_q$, dimensionless: a multiple of the station's length scale (step 4), which sets
  the length of the first derivative along the body;
- a curvature $K_q$, dimensionless: a multiple of the same length scale, which sets the length of
  the second derivative along the body. It is not itself a curvature. The curvature along the body
  it gives is $\lvert K \rvert / (S^2 \ell_i)$ (m⁻¹), so it depends on $S$ and the scale as well
  (step 5, §2.5).

Each control becomes a function of $t$ by the periodic cubic spline (period 4) through its four
values at $t = 0, 1, 2, 3$. The functions are $\theta(t)$, $\varphi(t)$, $S(t)$ and $K(t)$. Four
equal values give a constant.

**4. Each station has a length scale.** Strength and curvature are made dimensional by

$$
\ell_i = \max\!\left(10^{-4},\;
 \min_{j \in \{i-1,\, i+1\}}
 \sqrt{\lVert \mathbf{x}_j - \mathbf{x}_i \rVert^2
 + \max\!\left(\left(\frac{w_j - w_i}{2}\right)^{2},\, \left(\frac{h_j - h_i}{2}\right)^{2}\right)}\;\right)
$$

(m). The symbols are:

- $\mathbf{x}_i$ is the station's position;
- $w_i$ and $h_i$ are its width and height, zero for a point;
- the minimum runs over the neighbors that exist;
- the larger change in size, in width or in height and whether it grows or shrinks, is the
  one counted;
- the floor is $10^{-4}$ model units.

The shorter of a station's two neighboring spans sets the scale on both its sides. On today's nose
at `U` = 1, station 2 (an 85 mm circle 6 mm from the tip) has $\ell_2 = 13.87$ mm, from its 6 mm
span to the 60 mm circle before it. That scale also applies on its 44 mm span forward to the
rounded rectangle.

**5. The lengthwise derivatives are fields around each station.** At each junction $t_k \in T_i$ of
the station's own re-approximated section, with the controls evaluated at $t_k$,

$$
\mathbf{d}_k = S\,\ell_i\,\hat{\boldsymbol{\tau}}_k, \qquad
\mathbf{e}_k = K\,\ell_i\,\hat{\boldsymbol{\nu}}_k,
$$

$$
\hat{\boldsymbol{\tau}}_k = \cos\theta\,\hat{\mathbf{p}} + \sin\theta\,\hat{\mathbf{w}}(t_k), \qquad
\hat{\boldsymbol{\nu}}_k = \cos\theta\,\hat{\mathbf{w}}(t_k) - \sin\theta\,\hat{\mathbf{p}}.
$$

Both vectors are then turned about $\hat{\mathbf{w}}(t_k)$ by the slew $\varphi(t_k)$. The
first-derivative field $\mathbf{D}_i(t)$ and the second-derivative field $\mathbf{E}_i(t)$ are the
periodic cubic splines through the $\mathbf{d}_k$ and the $\mathbf{e}_k$, with knots $T_i$, one pair
per side. At every junction

$$
\mathbf{D}_i = \frac{\partial \mathbf{S}}{\partial u}, \qquad
\mathbf{E}_i = \frac{\partial^2 \mathbf{S}}{\partial u^2}.
$$

The parameter $u$ advances by 1 across every span, whatever the span's length, so both derivatives
are lengths: $\mathbf{D}$ is in m per unit of $u$ and $\mathbf{E}$ in m per unit of $u$ squared.
$S$ and $K$ give those lengths as multiples of $\ell_i$, which is why they carry no unit.

An angle $\theta = 0$ leaves along the body axis, positive $\theta$ tilts the surface outward, and
$\theta = \pm\pi/2$ leaves radially, as at a flat end cap. Between junctions the splines are
neither unit nor perpendicular. Across a circle's half-unit gaps $\lvert\mathbf{D}\rvert$ sags 0.13 %
below $S\ell$; across a point station's unit gaps it sags 2.8 %.

![how sampling the field and interpolating it makes its magnitude sag between samples](img/oml_loft/sampling.svg)

The figure plots $\lvert\mathbf{D}\rvert / (S\ell)$ around a station whose controls are equal on
all four sides, so that the exact value is 1 everywhere (green). The dots are the samples. With
four of them, at a point station, the spline dips to 0.972 midway between; with a circle's eight,
to 0.9988. The FreeCAD construction evaluates the field exactly instead (§3.3).

At a junction, where $\hat{\boldsymbol{\tau}} \perp \hat{\boldsymbol{\nu}}$, the lengthwise curve
leaves along $\hat{\boldsymbol{\tau}}$ at speed $S\ell_i$, with curvature

$$
\kappa_{\parallel} = \frac{\lvert \mathbf{D} \times \mathbf{E} \rvert}{\lvert \mathbf{D} \rvert^{3}}
 = \frac{\lvert K \rvert}{S^{2}\,\ell_i}
$$

(m⁻¹). It bends toward $\hat{\boldsymbol{\nu}}$ for $K > 0$ and away for $K < 0$, so a convex body
has $K < 0$. Nose station 2 ($S = 1.25$, $K = -1$) has a lengthwise radius
$S^2 \ell_2 / \lvert K \rvert = 21.7$ mm at `U` = 1, convex.

**6. Each station imposes conditions.** These are the station's settings:

- **Continuity.** One value, $c \in \{0, 1, 2\}$ (`ContinuityTop`; OpenVSP copies the top side's
  to the others). It is parametric continuity, $C^c$ in $u$, along the body, not continuity around
  the section. $c \ge 1$ forces the L and R angles, strengths and slews equal; $c = 2$ forces the
  curvatures equal too.
- **Flags.** An angle flag (`TopLAngleSet` and the like) imposes $\mathbf{D}$ on that side and
  brings strength and slew with it. A curvature flag imposes $\mathbf{E}$.
- **End stations.** The first and last stations are forced to $c = 0$ and impose on their one span
  only; the first station uses its L values for it.
- **Unset controls.** A derivative not imposed is left to the solve in step 7. After building the
  surface, OpenVSP writes the angle, strength and curvature the surface actually has into every
  unset control. So a `.vsp3`'s value for an unset control is an output, not part of the
  definition, and the import must read the flags as well as the values.

**7. Each lengthwise curve is one polynomial per span.** For each $t$, the curve
$u \mapsto \mathbf{S}(u, t)$ on the span $[i, i+1]$ is a single polynomial, of degree one less than
the number of conditions on it. The conditions are:

- its two end points;
- each $\mathbf{D}$ or $\mathbf{E}$ imposed at its ends;
- one more at an end with $c \ge 1$ whose derivative is not imposed, where the continuity is
  solved together with the neighboring span.

Which of the two spans takes that one more condition is OpenVSP's choice, not the definition's.
Code-Eli, the library OpenVSP's skinning uses, starts each span at one degree less than its own
conditions, then goes through the stations in order and gives each blank continuous derivative to
the neighboring span of lower degree, the earlier span on a tie; a derivative set on one side of a
continuous station is copied to the other side, raising that span. Every span then has exactly as
many coefficients as conditions, and the run is one square linear system
([oml_loft.md §6.1](../algorithms/oml_loft.md#61-counting-conditions-against-coefficients)).
Transcribed, the rule reproduces OpenVSP 3.50.5 to 7 × 10⁻¹² m on five circles in every setting
tried but one, a curvature set where the direction is blank, where OpenVSP reads whatever angle is
stored in the blank field; the FreeCAD loft bends along the outward normal there (§3.3,
[OQ-DES-OML33](#open-questions)). At a tie the surface depends on which end of the body comes first,
by 4.06 mm on those circles. Where the conditions leave a choice the FreeCAD loft does not take
this rule but the least-jerk curve (§3.3, decided by [OQ-DES-OML56](#open-questions)); the
difference is OpenVSP's departure, which the equivalence check reports (§2.2).

Where both ends impose $\mathbf{D}$ and $\mathbf{E}$, as every station of today's nose and tail
does, the span is the quintic Hermite curve and depends on its two stations alone. With
$s = u - i \in [0, 1]$,

$$
\mathbf{S}(i + s, t) = H_0\,\mathbf{C}_i + H_1\,\mathbf{D}^{R}_i + H_2\,\mathbf{E}^{R}_i
 + H_3\,\mathbf{E}^{L}_{i+1} + H_4\,\mathbf{D}^{L}_{i+1} + H_5\,\mathbf{C}_{i+1},
$$

with every term evaluated at $t$ and

$$
\begin{aligned}
H_0 &= 1 - 10s^3 + 15s^4 - 6s^5, & H_5 &= 10s^3 - 15s^4 + 6s^5,\\
H_1 &= s - 6s^3 + 8s^4 - 3s^5, & H_4 &= -4s^3 + 7s^4 - 3s^5,\\
H_2 &= \tfrac{1}{2}\left(s^2 - 3s^3 + 3s^4 - s^5\right), & H_3 &= \tfrac{1}{2}\left(s^3 - 2s^4 + s^5\right).
\end{aligned}
$$

Equivalently, the span is the quintic Bézier curve with control points

$$
\mathbf{C}_i,\quad
\mathbf{C}_i + \tfrac{1}{5}\mathbf{D}^{R}_i,\quad
\mathbf{C}_i + \tfrac{2}{5}\mathbf{D}^{R}_i + \tfrac{1}{20}\mathbf{E}^{R}_i,\quad
\mathbf{C}_{i+1} - \tfrac{2}{5}\mathbf{D}^{L}_{i+1} + \tfrac{1}{20}\mathbf{E}^{L}_{i+1},\quad
\mathbf{C}_{i+1} - \tfrac{1}{5}\mathbf{D}^{L}_{i+1},\quad
\mathbf{C}_{i+1}.
$$

![one lengthwise span: the tangent at angle θ, D and E, and the quintic's control points](img/oml_loft/span.svg)

The figure shows one lengthwise curve of today's nose at `U` = 1: the right side ($t$ = 0) of the
span from station 2, an 85 mm circle, to station 3, the rounded rectangle 44 mm further aft. It
is drawn in the plane of the body axis $\hat{\mathbf{p}}$ and the outward direction
$\hat{\mathbf{r}}$. At station 2:

- $\theta$ = 30° tilts the tangent outward, and $\mathbf{D}$ has length $S\ell$ = 17.3 mm;
- $K$ = −1 makes $\mathbf{E}$ point inward, so the curve bends toward the axis.

At station 3, θ = 0 and K = 0, so the curve arrives parallel to the axis. The six dots are the
control points above: $b_1$ and $b_2$ come from station 2's $\mathbf{D}$ and $\mathbf{E}$, and
$b_3$ and $b_4$ from station 3's.

**8. The surface is built control point by control point.** Every station's section, with its
$\mathbf{D}$ and $\mathbf{E}$, is split at the union of all stations' junctions and raised to a
common degree. Each column of control points is then carried lengthwise by step 7. Because that
step is linear in its data, the result equals step 7 applied at each $t$. That is why a point of
one cross-section is joined to the point of equal $t$ on the next, whatever the two sections'
shapes (§1.1, §3.7). The surface is a tensor product, cubic around the body and, in today's shapes,
quintic along it, the degrees measured on the STEP surface.

![equal-parameter joining between an 85 mm circle and a 100 mm rounded rectangle](img/oml_loft/equal_t.svg)

The figure shows one quarter of the nose's 85 mm circle (purple) and its 100 mm rounded rectangle
(black), drawn at the same scale and centered together, with a line joining each pair of points
of equal $t$. The rectangle's whole 90° corner lies between $t$ = 0.4 and 0.6 (red), which on the
circle covers only 18°. Every section lofted between them blends the two point by point along
these lines. At $t$ = 0.4 the rectangle's parameter speed drops from its side's to its corner's,
while the circle's tangent there points 36° away from the rectangle's, so every section turns
abruptly at that line: an edge of up to 2.1° when the two curves are joined exactly. That is the
ridge of §1.1, which OpenVSP's surface carries as that turn squeezed into a fraction of a
millimeter. Away from these lines no section curves more tightly than the rectangle's corner; the
18° stretch does not by itself bend the sections (§3.8).

**Confirmed by reconstruction.** Steps 1 to 7 were evaluated at 800 points per span: 160 values of
$t$ off the junctions, at each of 5 values of $u$. Each $\mathbf{C}_i(t)$ was taken from OpenVSP at
its station. The result reproduces OpenVSP's own surface (`CompPnt01`, 3.50.5) within
2 × 10⁻¹² mm in every span of today's nose and tail at `U` = 1. That covers:

- stations whose L and R controls differ;
- controls that vary by side;
- a cross-section offset from the axis;
- point closures.

Two details came from the reconstruction rather than the first reading, because leaving them out
left measurable error:

| Detail left out | Largest surface error |
| --- | --- |
| The re-approximation's junctions: a circle's four Bézier junctions used instead of its eight | 0.05 mm |
| The key-corner placement | 0.014 mm, on the tail |

Read but not confirmed, because today's model does not exercise them:

- stations rotated out of the body's plane;
- cross-section types other than point, circle and rounded rectangle.

Confirmed later, on stations built through OpenVSP's API for the export study of
[OQ-DES-OML12](#open-questions) (2026-12-01):

- **Slew, on the right and left sides.** A positive right-side slew turns the tangent toward
  increasing $t$ (toward the bottom); a positive left-side slew turns it toward decreasing $t$. The
  two were tested as a pair, both flipped together, and the opposite pair doubled the
  export's error on the tail. Top and bottom were not exercised.
- **Derivatives that are not imposed.** OpenVSP solves for them over the whole run of stations. The
  solve diverges when a station at an end of the run sets both its direction and its curvature: the
  error then grows $2 + \sqrt{3} \approx 3.73$ times per station, to 10⁷ mm at 16 stations in one
  run, because each span is then fixed by the one before it
  ([oml_loft.md §6.2](../algorithms/oml_loft.md#62-one-way-propagation-in-the-fewest-coefficient-curve)). With the ends
  blank, or setting only one of the two, it is the ordinary cubic spline and stays sound. The
  condition was measured 2026-12-11 on circles ([OQ-DES-OML31](#open-questions)). On today's tail the
  solve diverged with the ends as defined, which set both, and converged at every count tried, 2 to 20
  added, with them blank ([OQ-DES-OML30](#open-questions)). The figure shows runs on today's nose
  whose ends set both.

  ![OpenVSP's distance from the target as stations are added, derivatives set and unset](img/oml_slew/unset.svg)
- **Two API traps for anyone building stations.** Each side's `LRAngleEq`-style ties default to
  on and copy the L values over the R ones, so they must be cleared side by side; except that a
  station of continuity 1 holds its angle, slew and strength ties on whatever is written, and one
  of continuity 2 its curvature tie too, so the export writes those on. A tie whose control is
  blank is the exception to that: OpenVSP holds it off, the slew and strength ties following the
  angle (measured 2026-12-18), and the export writes it off. A station's
  position is clamped between its neighbors' last-updated positions, so positions must be set in
  order with an update after each.

### 2.5 Units, scales and normalized parameters

**Units.** The OML definition is in OpenVSP model units, which this project fixes as **1 model
unit = 1 m** ([cowl.md §2.1](cowl.md#21-three-consequences-each-of-which-is-a-trap)). The
construction is SI: the sections, the loft and the end caps are computed in meters and radians.
Lengths cross to millimeters, FreeCAD's own unit, once, where the control net is handed to FreeCAD
([`net.py`](../../src/Fuselage/tools/oml/net.py)), which is where the project's unit rule puts that
conversion ([general.md](../guidelines/general.md#the-file-interface--where-conversion-is-allowed)).
The FreeCAD solid, and the cowls cut from it, are therefore in millimeters. Measurements in this
document are reported in millimeters, at the `U` stated, because that is how FreeCAD reports them.
Curvature is in mm⁻¹; its reciprocal is the radius in mm.

The definition mixes lengths, angles and numbers that carry no unit because each is written
relative to something else. This section lists every conversion and every such normalization that
defines the surface, and where each is set. A physical curvature always has a unit, m⁻¹ (mm⁻¹ in
FreeCAD). A quantity named "curvature" without a unit is a multiplier, not a curvature.

**Conversions between unit systems.** A length $x$ written in the definition (m; one OpenVSP model
unit is 1 m) stays in meters through the construction and is converted to millimeters once, where
the control net is handed to FreeCAD.
An angle written in the definition (rad) is stored by OpenVSP in degrees, converted by the import
(§4) and the export (§5). The unit size `U` (dimensionless) then multiplies every length of the
built OML, in `cowl_tree.blank` (Integration):

$$
x_{\mathrm{mm}} = 1000\,x_{\mathrm{m}}, \qquad
\theta_{\mathrm{rad}} = \frac{\pi}{180}\,\theta_{\mathrm{deg}}, \qquad
\mathbf{x}_{\mathrm{part}} = U\,\mathbf{x}_{\mathrm{OML}} .
$$

**Parameters, which have no unit.**

- **Along the body, $u$.** Station $i$ sits at $u = i$, and each span runs over a unit interval
  whatever its physical length (§2.4):

  $$
  s = u - i \in [0, 1] \quad \text{on the span from station } i \text{ to } i + 1 .
  $$

  A derivative with respect to $u$ is therefore a length: $\partial\mathbf{S}/\partial u$ is in m
  per unit of $u$ and $\partial^2\mathbf{S}/\partial u^2$ in m per unit of $u$ squared. The
  FreeCAD construction keeps this meaning (§3.3).
- **Around the section, $t$ and $v$.** OpenVSP's $t$ runs over $[0, 4)$, one unit per quarter, with
  the side midpoints at $t = 0, 1, 2, 3$ (§2.4). The parameter speed is a length,
  $\sigma(t) = \lVert \partial\mathbf{C}_i/\partial t \rVert$ (m per unit of $t$): 100 mm along
  the sides of the nose's square at `U` = 1, and $\tfrac{\pi}{4}$ of that on a key corner's 90°
  arc. FreeCAD lays out its own $v$ per span, each piece taking a share in proportion to its two
  stations' lengths averaged (§3.3).
- **Across a corner, $\psi \in [0, 1]$.** The corner's own parameter: the arc's rational parameter,
  or a circle's quarter (§3.3).
- **Added stations, $s_k \in (0, 1)$.** Each is placed at a fraction of its span's $u$ (§5).
- **Mirror planes.** Each is given by a unit normal, $\lVert\hat{\mathbf{n}}\rVert = 1$ (§2.1).

**The loft controls, made dimensional by the length scale.** Each station's length scale (m) is
set by the shorter of its two spans, counting the change in position and the larger change in half
width or half height, with a floor of $10^{-4}$ m, 0.1 mm (§2.4, step 4):

$$
\ell_i = \max\!\left(10^{-4},\;
 \min_{j \in \{i-1,\, i+1\}}
 \sqrt{\lVert \mathbf{x}_j - \mathbf{x}_i \rVert^2
 + \max\!\left(\left(\frac{w_j - w_i}{2}\right)^{2},\, \left(\frac{h_j - h_i}{2}\right)^{2}\right)}\;\right).
$$

The angle θ (rad) and slew φ (rad) set the directions $\hat{\boldsymbol{\tau}}$ and
$\hat{\boldsymbol{\nu}}$ (§2.4, step 5; §3.3). The strength $S$ and curvature $K$ have no unit and
set the lengths of the two derivatives:

$$
\mathbf{D} = \frac{\partial\mathbf{S}}{\partial u} = S\,\ell_i\,\hat{\boldsymbol{\tau}}, \qquad
\mathbf{E} = \frac{\partial^2\mathbf{S}}{\partial u^2} = K\,\ell_i\,\hat{\boldsymbol{\nu}} .
$$

The curvature along the body (m⁻¹), where $\hat{\boldsymbol{\nu}} \perp \hat{\boldsymbol{\tau}}$,
is then

$$
\kappa_{\parallel} = \frac{\lVert \mathbf{D} \times \mathbf{E} \rVert}{\lVert \mathbf{D} \rVert^{3}}
 = \frac{\lvert K \rvert\,\ell_i \cdot S\,\ell_i}{(S\,\ell_i)^{3}}
 = \frac{\lvert K \rvert}{S^{2}\,\ell_i} .
$$

What follows from this:

- **The controls do not depend on size.** Scaling every length of a definition by λ scales
  $\ell_i$ with it, and leaves θ, φ, $S$ and $K$ unchanged:

  $$
  \mathbf{x} \to \lambda\mathbf{x}: \qquad
  \ell_i \to \lambda\ell_i, \quad
  \mathbf{D} \to \lambda\mathbf{D}, \quad
  \mathbf{E} \to \lambda\mathbf{E}, \quad
  \kappa_{\parallel} \to \kappa_{\parallel}/\lambda .
  $$

  The shape is the same at every size. The floor on $\ell_i$ does not scale, but it acts only on a
  span of near-zero length.
- **$K$ is not a curvature.** By the formula above, the same $K$ bends the body more where $S$ is
  smaller, as $1/S^2$, and where the span is shorter, as $1/\ell_i$. Nose station 2 at `U` = 1 has
  $S = 1.25$, $K = -1$ and $\ell_2 = 13.87$ mm, so its lengthwise radius is
  $S^2\ell_2/\lvert K\rvert = 21.7$ mm.
- **A station's derivatives depend on its neighbors.** Moving a neighboring station, or changing
  its size, changes $\ell_i$ and so $\mathbf{D}$ and $\mathbf{E}$, with $S$ and $K$ unchanged. So
  where the export's added stations change a station's spans, the definition's controls are
  rescaled to the export's length scale to keep their derivatives (§5).

**Sizes written relative to the section.** A rounded rectangle's skew $k_s$ shifts its top side
along $y$ by $\Delta y$, and its vertical skew $k_v$ shifts its right side along $z$ by
$\Delta z$, as fractions of its width $w$ and height $h$ (m). Its keystone $k \in (0, 1)$ sets the
top and bottom widths, 0.5 for a rectangle (§3.8;
[oml_definition.md](../schemas/oml_definition.md)). A free-form section's points $(p_y, p_z)$ are
fractions of the station's width and height (§3.1), −0.5 to 0.5 on a section that fills them; a
spline's handles may lie outside, and OpenVSP sets no limit (its source allows ±10¹²). OpenVSP's re-approximation tolerance is
relative to the section's size (§2.4, step 1):

$$
\Delta y = k_s\,w, \qquad
\Delta z = k_v\,h, \qquad
(y, z) = (w\,p_y,\; h\,p_z), \qquad
\epsilon = 10^{-6}\sqrt{w^2 + h^2} .
$$

**The spiral corner, in units of R.** Every transition is one curve scaled by the arc radius R (m),
so its shape is set by the one number $L_t/R$, and its free numbers are tabulated per $L_t/R$
(§3.6). The coefficients of its hodograph's square root $w$ are in $\mathrm{m}^{1/2}$, since
$w^2$ is a derivative of position. Measurements of spiral corners (§3.8 and OQ-DES-OML13, OML14
and OML17) give a length $x$ and a curvature κ in units of R:

$$
\hat{x} = \frac{x}{R}, \qquad \hat{\kappa} = R\,\kappa .
$$

They give a transition's peak rate of change of curvature, and its total, as multiples of a linear
ramp's from 0 to 1/R over $L_t$, the least any monotone ramp can have:

$$
\frac{\max_s \lvert \mathrm{d}\kappa/\mathrm{d}s \rvert}{1/(R\,L_t)}, \qquad
\frac{\int_0^{L_t} (\mathrm{d}\kappa/\mathrm{d}s)^2\,\mathrm{d}s}{1/(R^2 L_t)} .
$$

---

## 3. Exact construction in FreeCAD — §3

**Implemented** (IP-OML-7 to IP-OML-12 and IP-OML-19 to IP-OML-25: the sections and loft in
[`tools/oml/`](../../src/Fuselage/tools/oml/), the solid in [`freecad/oml_solid.py`](../../src/Fuselage/freecad/oml_solid.py)).

### 3.1 Cross-sections are built from what they mean

Each cross-section type is built as the geometry it names, not as OpenVSP's approximation of
it. **Every OpenVSP cross-section type is supported at a station** (decided 2026-12-18 by the
project owner, replacing the deferral of the superellipse and the refusal of the types not yet read
in [OQ-DES-OML1](#open-questions)). OpenVSP 3.50.5 has twenty, and takes every one of them at a
fuselage station, its airfoils included. A type with an exact form is built exactly. One without is
built as the approximated class (§3.5), to a stated tolerance, and reported as approximated, never
silently. Until a type below is marked as held by the definition, the import and the definition
file's reader refuse it, naming the station and the type.

"Exact" means one of two things, and the table says which:

- **Exact to intent**: the type names a geometric object (a circle, an arc) that FreeCAD
  builds exactly and OpenVSP only approximates. The two tools differ by OpenVSP's
  approximation, and the equivalence check (§6) reports that difference at the station.
- **Exact to the curve**: the type *is* a polynomial curve, so FreeCAD builds the same curve
  OpenVSP holds, and the two agree to rounding.

| OpenVSP type | Definition type | What it defines | FreeCAD geometry | Exact |
| --- | --- | --- | --- | --- |
| `POINT` | `point` | A single point, closing the body at an apex | A vertex | To intent |
| `CIRCLE` | `circle` | A circle of the station's diameter | A circle | To intent |
| `ELLIPSE` | `ellipse` | An ellipse of the station's width and height | An ellipse | To intent |
| `ROUNDED_RECTANGLE` | `rounded_rectangle` | Straight sides joined by circular corner arcs tangent to them, with per-corner radii and the type's skew and keystone parameters | Lines and circular arcs | To intent |
| `EDIT_CURVE`, linear | `polygon` | A polygon through the designer's points | Lines | To the curve |
| `EDIT_CURVE`, PCHIP | `hermite_spline` | A piecewise cubic through the designer's points, its slopes central differences on the points (OpenVSP's rule) | A cubic B-spline | To the curve, given OpenVSP's slope rule |
| `EDIT_CURVE`, cubic Bézier | `bezier_spline` | Cubic Bézier segments from the designer's control points | A cubic B-spline | To the curve |
| None: this project's type | `spiral_rounded_rectangle` | Straight sides, each corner a monotone curvature transition, a constant-curvature arc and a mirrored transition (§3.6) | Lines, Pythagorean-hodograph quintic transitions, circular arcs | To intent in FreeCAD; exported as an `EDIT_CURVE` whose arcs and transitions are approximated (§3.6) |
| `SUPER_ELLIPSE` | `superellipse` | \|y/a\|ᵐ + \|z/b\|ⁿ = 1, with separate exponents for the two axes and for the bottom half, and a movable widest point | A fitted quintic B-spline (§3.5), or the exact curve where the exponents allow one; every exponent OpenVSP takes, 0.2 to 20 | No: approximated |
| `GENERAL_FUSE` | Not yet | Four cubic Bézier curves, set by the widest point's height, two angles, four strengths and a corner radius | Cubic Bézier curves | To the curve ([OQ-DES-OML72](#open-questions), [OQ-DES-OML73](#open-questions)) |
| `FILE_FUSE` | Not yet | A closed cubic through points read from a file, with OpenVSP's slope rule | A cubic B-spline | To the curve ([OQ-DES-OML72](#open-questions)) |
| `AC25_773` | Not yet | The pilot's view outline of FAA Advisory Circular 25.773, a polygon of fixed size | Lines | To the curve ([OQ-DES-OML72](#open-questions)) |
| The airfoils: `FOUR_SERIES`, `FOUR_DIGIT_MOD`, `FIVE_DIGIT`, `FIVE_DIGIT_MOD`, `ONE_SIX_SERIES`, `SIX_SERIES`, `BICONVEX`, `WEDGE`, `CST_AIRFOIL` | Each its own type (§3.10) | The NACA 4-digit, modified 4-digit, 5-digit, modified 5-digit, 16-series and 6-series, the biconvex, the wedge and the CST airfoil, the chord along $y$ | As §3.10, and a surface above degree 9 fitted (below) | As §3.10 |
| `VKT_AIRFOIL`, `FILE_AIRFOIL` | Held as `karman_trefftz`; not yet | The Kármán–Trefftz airfoil and one given by a file of coordinates | As §3.10 | As §3.10 |

`EDIT_CURVE` is OpenVSP's free-form type: the designer places points around the section, scaled
by the station's width and height, and OpenVSP joins them by straight lines, by a smooth
interpolating cubic, or by cubic Bézier segments whose handles the designer sets, with a sharp
or smooth join at each point. It serves sections the parametric types cannot express: a flat
bottom, a keel or chine line, a canopy bulge, a section that differs top to bottom, or one
traced from a drawing. It is also the encoding the export (§5) falls back on for a section that
has no native OpenVSP type.

The definition holds such a section as one of three types, each named for the curve it is:
`polygon`, `hermite_spline` and `bezier_spline` (decided 2026-12-14,
[OQ-DES-OML36](#open-questions)). They are not named after OpenVSP's type because they do not
carry its meaning: their loft controls are measured from the section's own outward direction
(§3.3), not from OpenVSP's assumed circle, so the same points and controls give a different
surface in each tool, and OpenVSP's rounding of edit-curve points has no counterpart. The import
reads an `EDIT_CURVE` as the type its curve type names, and the export writes each type back as
an `EDIT_CURVE` of that curve type.

**The types still to come** (read from OpenVSP 3.50.5's source and measured 2026-12-18;
[oml72_section_types.csv](../data/oml72_section_types.csv)). `GENERAL_FUSE`, `FILE_FUSE` and
`AC25_773` had been refused as unread or as having no exact form. All three have one: built from the
source's rules, they lie within 8 × 10⁻¹⁶ m, 7 × 10⁻⁶ m and 3 × 10⁻¹⁴ of OpenVSP's surface at the
station, on sections 3 m, 3 m and 140 across. Where a general fuselage section's two curves meet at
an angle and are rounded, OpenVSP's round is not an arc, and which is built is OQ-DES-OML73. The loft lays out each of these types, the ellipse and the superellipse by §3.3's item 13; a section with a cusp, which a superellipse with an exponent of 0.5 or less
and an airfoil with a cusped trailing edge have, is [OQ-DES-OML75](#open-questions).
**Not yet implemented** (IP-OML-74, IP-OML-75, IP-OML-78, IP-OML-79 and IP-OML-115).

**The superellipse is two halves** (read from OpenVSP 3.50.5's source and measured 2026-12-20; **implemented**, IP-OML-77). Each half is
$|y / a|^m + |z / b|^n = 1$ about the point midway between the section's two widest points, with $a$ half the width, $b$ the half's own height, and exponents of its own. The widest points may be
anywhere from 10 half-heights below the center to 10 above it: at the center the two halves are equally high, and at the top the upper half has no height
and the section is flat there. Each half is built by itself, as four exact straight lines or
elliptical arcs where its exponents allow, and fitted otherwise (§3.5). A `SUPER_ELLIPSE` whose halves OpenVSP ties (`Super_TopBotSym`) is
read with the exponents it copies, and the tie goes out on where the station is symmetric top to bottom.

**An airfoil at a station lies across the body, its chord along $y$** (placed as OpenVSP 3.50.5 places it, measured 2026-12-20; **implemented**,
IP-OML-116, for every type but those §3.10 says are not built). It is the section §3.10 describes, its chord centered on the station. Its trailing edge is at the right, where $t$ = 0, and
its leading edge at the left, where $t$ = 2, with the lower surface first. A blunt trailing edge is closed by a straight line, and $t$ = 0 is that line's
middle. Each half of the line takes exactly 0.004 of $t$, whatever its length, and the rest of each surface runs evenly in its length. OpenVSP's point at
each $t$ is within 2.2 × 10⁻⁴ of the chord of ours on every type built, which is how far its curves differ from the published ones.

![a NACA 4414 at a station: its four quarters and OpenVSP's t, its blunt trailing edge, and the points the loft joins beside a rounded rectangle](img/oml_layout/airfoil_station.svg)

- **A surface above degree 9 is fitted at a station.** The blend between two stations has the sum of their degrees, and 5 more where an angle is measured from a
  normal, and FreeCAD holds no more than 25, so two airfoils of degree 9 reach 23. The NACA forms are within it. A CST surface of degree $n$
  is of degree $2n + 3$, so one above degree 3 is fitted by the same quintic spline, within the same limits, as the approximated class (§3.5), and listed in the equivalence report.
  A revolved cross-section joins nothing and keeps it exact.
- **A wedge is drawn through points, so it is lofted as a polygon.** Its corners each carry the $t$ the designer gave them (`corner_t`), and the loft joins
  them by it, as it does a free-form section's points (§3.3). Turned upside down it runs around the other way, so $t$ becomes $4 - t$.
- **An airfoil takes only the mirror planes it is symmetric about**: the level one where its two surfaces are alike, and the upright one for a
  biconvex or a wedge whose front and rear are alike too. Any other is refused, naming the plane. Where the level plane is given, a CST airfoil and a wedge hold their upper surface's
  values alone.

### 3.2 One symmetry cell, mirrored

The solid is built in one symmetry cell, bounded by the mirror planes, and mirrored across each
plane in turn. Symmetry is then exact by construction, as `cowl_tree` already does for the
cowls. The cell's surface must meet each mirror plane **square** (its tangent across the
section perpendicular to the plane): reflecting a curve that meets a plane square continues it
with matching tangent and curvature, so tangency and curvature are continuous across every
mirror plane without further constraint. The rate of change of curvature is continuous there only
where it is zero at the plane ([oml_loft.md §5.1](../algorithms/oml_loft.md#51-meeting-a-mirror-plane-square)).

**Copies are made from the finished body and fused** (decided 2026-12-15,
[OQ-DES-OML43](#open-questions)). Each copy is the whole body, built from its cell as above,
reflected in its plane or rotated about its axis, which is exact; the body and its copies are
then fused into one solid by OpenCASCADE's Boolean. A copy's plane is a plane of symmetry of the
fused solid but not a mirror plane in the sense above: where the body meets its copy on the plane
the surface crosses it along a crease, not square (38.8° off square where two round ducts meet;
[cw44_fused_oml.csv](../data/cw44_fused_oml.csv)). So a copy's plane is never given as a mirror
plane, which the loft refuses since it does not hold the stations' centers. The builder
reflects the finished body in every combination of the copy planes, turns each result about the
copy axis to its evenly spaced places, all about the model's origin, and fuses them, merging the
faces that lie on one surface (IP-OML-40).

A body nearly symmetric about its copy's plane has faces that lie nearly on their images, and
OpenCASCADE's Boolean fails on such faces, sometimes returning a valid solid with one of the bodies
missing: a duct 40 mm off the plane, with a different slew on every side, came back as one duct of
740,289 mm³ in place of 1,407,107 mm³, with no error. So the copy across a plane is fused by halves
(IP-OML-84): the body is cut at the plane, the half on one side is fused with the image of the half
on the other, and the result is fused with its own image, which shares a planar face with it. It is
the same body, and exactly symmetric about the plane. And every fusing, of copies or segments, is
checked: 9 points of each face of each body must lie in the result, within 0.01 mm, or the
build is refused, naming the body and the point. Of 42 ducts with a copy, 18 of them slewed, fusing
the whole body with its whole image failed on 5, all slewed; by halves 3 failed, each refused: two
that lie on the plane itself, almost on their own images, and one 10 mm off it
([oml84_copy_fusing.csv](../data/oml84_copy_fusing.csv)).

Today's tail as a duct converging on the center plane, fused with its XZ copy, is one valid solid of 870,016.1 mm³, as measured before it was built. A
body whose copies do not all meet it gives several solids, which are kept together as one compound,
each solid fused from the pieces that overlap (decided 2026-12-16,
[OQ-DES-OML63](#open-questions)); today's tail moved 60 mm off the center plane and copied across
it is two valid solids of 1,186,335.1 mm³ in all (IP-OML-68). The cowls refuse a body with copies until how they take
the creases is decided ([OQ-DES-CW44](cowl.md#open-questions)).

**Under a mirror plane, no slew may break the body's symmetry about it** (decided 2026-12-16,
[OQ-DES-OML20](#open-questions)). A slew turns a lofting line along the section (§3.3, "The slew"),
and reflecting in a mirror plane turns it the other way. Where the plane crosses the section, at
the middle of a side or at a corner, a nonzero slew would move the lofting line that starts on the
plane off it, normal to the plane: 2.5 mm at 10° on a 100 mm span between 100 mm squares, so the
cell could not be reflected into a closed body. So the slew must be zero there. At a side's middle
that is the side's own value, which the reader refuses if it is nonzero, naming the file, the
station, the side and the plane; at a corner the values the cell holds give it by reflection.
Slews whose perturbation is parallel to the plane are built: equal right and left slews under the
plane y = 0 keep the body symmetric about it to within 10⁻¹³ mm
([oml20_slew_mirror.csv](../data/oml20_slew_mirror.csv)). A copy's plane (above) sets no such limit,
since a copy reflects the body as built. The reader makes this check (IP-OML-56).

**Segments are built each on its own and fused** (decided 2026-12-15,
[OQ-DES-OML44](#open-questions)). Each segment, with its copies, is built as one body is built
above, from its own cell and mirror planes; then all the segments are fused into one solid by
OpenCASCADE's Boolean. Segments may overlap, as OpenVSP's components do; where they meet, the
surface has creases along their lines of intersection, which no mirror plane may cross. Twin round
ducts converging on a body of revolution that starts inside their ends fused to one valid solid
of 55 faces and 1,480,059.5 mm³ ([oml44_segments.csv](../data/oml44_segments.csv)). The builder
builds each segment with its copies and fuses them, merging faces that lie on one surface
(`oml_solid.build_definition`; IP-OML-42), checking the result as it does copies', and reproduces that volume. Segments that do not meet
give several solids, which are kept as one compound, as copies that do not meet are (above;
[OQ-DES-OML63](#open-questions); IP-OML-68).

### 3.3 Curvature is continuous except where the definition says it steps

Within the cell, curvature across the section steps only where a cross-section's own geometry
steps it (a rounded rectangle's arc meeting its side), and nowhere does the construction add
curvature the definition does not contain: no overshoot of the kind in §1.1. What causes such
overshoot, and what a loft must do to avoid it, is in §3.7.

**The loft joins matched pieces, its corners in their own form and each station's parameter speed
continuous at its joints** (decided 2026-12-05, [OQ-DES-OML2](#open-questions)). A loft joins the
point at each value of the
section parameter $v$ on one station to the point at the same $v$ on the next, so what it joins is
set by how $v$ is laid out on each. Each span lays it out from its own two stations:

1. **Pieces.** Both stations are divided into the same list of pieces: in each quarter, a half
   side, the corner and the next half side, 12 in all, every straight side split at its midpoint.
   Piece $k$ of one station is joined to piece $k$ of the other, and each piece receives the same
   range of $v$ on both: a share in proportion to its two stations' lengths averaged, as in every
   measurement of §3.8 (decided 2026-12-05, [OQ-DES-OML15](#open-questions);
   [oml_loft.md §4.1](../algorithms/oml_loft.md#41-common-degree-common-knots-corresponding-features)).
   Pieces are defined for the point (all at the point), the circle (item 2), the rounded
   rectangle and the spiral-transition rounded rectangle (item 9). A point's derivatives are
   item 10's, and those of a span with an ellipse or another smooth section item 13's. A flat end closes the first or last station with a planar face, with no point
   station (item 11), and a point lying flat in its neighbor's plane is refused, naming the span. A rounded rectangle whose corner arc reaches past the midpoint of a side it
   joins is refused, naming the span. A span that touches a free-form section (`polygon`, `hermite_spline` or
   `bezier_spline`, §3.1) is laid out in OpenVSP's parameter instead (below).
2. **A circle takes its neighbor's proportions.** A circle has no sides of its own. In each span
   it is divided into arcs: in each quarter, each half side's arc turns a quarter turn times that
   half side's share of the other station's quarter length, and the corner's arc turns the rest.
   The quarter points, which are the side midpoints, are joints in every layout. A circle between
   two spans is divided for each separately, so its joints can differ on its two sides. No piece
   has zero length: a circle whose sides have zero length cannot be built, since speed continuity
   then forces a ridge that grows without bound toward it (§3.8).
3. **One layout in a span between circles.** In a span between two circles, both take one
   layout: that of the rounded rectangle nearest the span along the body, the forward one where two
   are equally near, or three equal arcs per quarter where the body has none. In a span from a
   point to a circle, the circle's layout is chosen the same way; a point's pieces all lie at the
   point, so it needs no layout of its own. Divided alike, two circles loft to the circle between them at
   every section, so the choice of layout does not change the surface. Divided differently, the
   span loses symmetry both circles have, which §3.4 item 7 forbids (§3.8).
4. **Within a piece.** Each piece is first its own exact form: a line spread evenly by length, an
   arc as its symmetric rational quadratic. Each corner keeps that form: a rounded rectangle's
   corner arc, and a circle's middle arc in each quarter. Each half side is reparameterized by a
   monotone polynomial $r(f)$ with $r(0) = 0$, $r(1) = 1$ and end slopes chosen so that the
   station's parameter speed is the same on both sides of every joint. At a corner joint the half
   side takes the corner's own speed; at a side midpoint the two half sides meet at the geometric
   mean of their speeds
   ([oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints)).
   A station's tangent then changes neither direction nor length across a joint, so no weighted
   sum of two stations' tangents turns there, and the span has no edge at its joints. The corners
   are left alone because the controls' field changes across them (below), and reshaping a piece
   multiplies the degree of the field on it.

   The polynomial is the cubic where both end slopes are at most 3. Above that the cubic would run
   backward. A straight half side then takes the least degree $j \ge$ the sum of its slopes whose
   Bernstein coefficients rise evenly: today's tail needs a slope of 4.05 on station 2's 5 mm
   bottom half side beside its 15.7 mm corner, and degree 6. A circle's half side is an arc, whose
   degree a polynomial multiplies, so a slope above 3 there is refused, naming the span and the
   piece. The proportional arcs of item 2 keep the slopes near 1 (0.82 to 1.10 measured over 14
   rectangle proportions).
5. **A station is parameterized per span.** The slopes depend on both stations, so a station
   shared by two spans is parameterized differently in each. Each span is therefore its own
   surface, one exact rational Bézier patch per piece. Only the pieces inside the symmetry cell
   (§3.2) are built. A mirror plane crosses a symmetric station at a side midpoint, which is a
   joint, or at the middle of a corner, where the corner's patch is cut exactly by Bézier
   subdivision. A patch carries the product of its two stations' weights
   ([oml_loft.md §4.2](../algorithms/oml_loft.md#42-the-surface-through-compatible-cross-sections)).
   Around the body it has degree 4 between two corner arcs, $4 + 5 = 9$ where one station spreads
   its controls across the corner, and 9 still where both do, since each spread shares its own arc's
   weight. Between straight half sides it is 3, or the
   polynomial's degree; beside a circle's half side, an arc composed with a cubic, it is 9, and 12
   between two circles' half sides. Along the body it has the span's lengthwise degree. The spans
   meet along each station's curve, which FreeCAD's sewing joins, splitting a circle's edges at both
   sides' joints by itself. FreeCAD refuses B-spline surfaces above degree 25, and every case
   above is within it; the one that is not is item 7's.

   The limit is OpenCASCADE's, not FreeCAD's. `Geom_BSplineSurface::MaxDegree` and
   `Geom_BezierSurface::MaxDegree` both return `BSplCLib::MaxDegree`, the constant 25, and
   FreeCAD's `Part.BSplineSurface.MaxDegree` and `Part.BezierSurface.MaxDegree` pass it through
   without adding a limit of their own. It applies to each direction separately and to curves
   as well as surfaces. It is the same in OpenCASCADE 7.8.1, which FreeCAD 1.1.3 here runs, in
   8.0.2, and on its development branch as of 2026-12-06. FreeCAD 26.3, released 2026-12-03,
   builds against OpenCASCADE 8 or 7 and so keeps it. On the development branch the constant
   sizes fixed buffers inside the B-spline evaluator, and several checks raise an error unless
   it is exactly 25. A later release is therefore unlikely to raise it. Measured in FreeCAD 1.1.3
   on 2026-12-06: both surface types report 25, and raising a Bézier surface to degree 26 is
   refused.
6. **Continuity across a station is the controls'.** The lengthwise controls act on a station's
   points and normals, not on $v$, so a station parameterized differently in its two spans still
   joins them with the continuity its controls set (§3.8). That holds for any derivative field
   defined on the station's points. A field defined on a span's $v$ would differ between the
   station's two spans and crease the surface along it; how the controls change across a corner,
   [OQ-DES-OML11](#open-questions), is therefore written on the station's own geometry (below).

   The same rule closes the surface around the section. Neighboring patches in a span meet along
   a lengthwise edge running from a joint of one station's section to the matching joint of the
   next. Each patch builds that edge from the two joint points and from the direction and
   curvature the controls give there, and since the controls are a single field over the station's
   points, both patches read the same values and build the same edge. No constraint is solved to
   join them: they share the edge by construction. A blank control keeps this, because it is
   found as a weighted sum of the run's whole sections, each continuous through the joint. The
   one place a field has two values is a sharp point: a rounded rectangle's corner of radius zero,
   a `polygon` vertex or a kinked `bezier_spline` point, where the normal a set angle or curvature
   is measured from jumps. There both sides take one shared direction (below, "A sharp point
   takes one direction its two sides share"), so that they share the edge as well.
7. **A circle whose sides' controls differ spreads them over each whole quarter,** from one side's
   midpoint to the next, by the quintic smoothstep in the quarter's own parameter ψ, the 90° arc's rational
   one. Each piece keeps its own arc form, in which ψ is a Möbius map of the piece's own
   parameter, so the spread brings a denominator, the map's to the fifth power, into every piece
   of the quarter. Beside a rounded rectangle's half side such a patch reaches degree 24
   (measured, beside a square, a 30 mm by 60 mm rectangle and a spiral corner). In a span between two
   such circles, both stations have the same denominator, since they are divided alike (item 3), and the patch
   takes it once. A span between circles, or between a point and a circle, whose sides differ takes three equal arcs per quarter
   whatever the rest of the body has, since the layout there does not change the surface (to 2 × 10⁻¹³ mm). Equal arcs already meet at
   one speed, so nothing is reparameterized. Two such circles then have degree 7 around the body, and a point and such a circle 9
   (**implemented**, IP-OML-100; measured 2026-12-19). In the proportions of a nearby rectangle, with the denominators multiplied, the first would have 42 and the
   second 33, over FreeCAD's limit. No circle today has controls that differ by side. Blank controls found differently by side are
   spread the same way for now, which exceeds the limit in more cases; how they are spread is
   [OQ-DES-OML77](#open-questions).
8. **A spiral corner's transitions are reweighted, not reshaped** (decided 2026-12-06,
   [OQ-DES-OML14](#open-questions)). A spiral corner's transitions and arc keep their own form, as
   a plain corner's arc does, so the field across the corner keeps its degree. At each inner joint,
   between a transition and its arc, the transition is composed per station and span with the
   rational-linear reparameterization $t = \mu f / \big((1 - f) + \mu f\big)$, $\mu > 0$, chosen so
   that the ratio of the station's parameter speeds across the joint is the same on both stations.
   That removes the edge the joint would otherwise trace between them. The map multiplies the
   transition's $i$-th homogeneous control point by $\mu^i$, so its shape and field are unchanged
   and it is monotone for every $\mu$
   ([oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints)).
   A transition whose numerator has degree 9 over its speed's 4 enters at 9 over 9: 16 beside an
   arc with the quintic spread, built, and 18 between two spiral corners with one station's
   transitions reweighted, derived (§3.8). Item 9 extends this to every joint of a spiral corner
   and to the pieces it is cut into.
9. **A spiral corner and its neighbor are cut at each other's joints, at equal fractions of
   length** (decided 2026-12-07, [OQ-DES-OML18](#open-questions)). A spiral-transition rounded
   rectangle's pieces are, in each quarter, half of one straight side, a transition, the corner's
   arc, the mirrored transition, and half of the next straight side. Its corner's two joints are
   the points where a transition meets the arc; a corner too shallow to have an arc has one joint,
   in its middle, where its two transitions meet. In a span where either station has a spiral
   corner, the two stations' corners at the same place in the section are made to have the same
   number of pieces like this:

   - Wherever one corner has a joint, the other corner is cut at the same fraction of its own
     length as that joint is of the first corner's length. Each corner is cut at the other's joints
     only, and where the two corners already have a joint at the same fraction, no cut is added.
   - A plain corner's arc beside a spiral corner is therefore cut twice. Beside the decided
     transition at $L_t$ = 1.132 R on a 90° corner, the cuts are at 42.0 % and 58.0 % of the arc's
     length. A circle's corner arc (item 2) is cut in the same way.
   - Two spiral corners whose transitions have the same proportion, $L_t/R$, have their joints at
     the same fractions and are not cut. Two whose transitions differ are each cut at the other's
     two joints, and have five pieces each.

   Piece $k$ of one corner is then connected to piece $k$ of the other, and each piece receives its
   share of $v$ by item 1's rule. Cutting a piece is Bézier subdivision of its own parameter: it
   keeps the piece's exact form and degree, so a patch stays at 16 beside an arc and 18 between
   transitions. The corner spread's parameter ψ is written on the station's uncut pieces, so a cut
   piece carries the part of it that lies on that piece, still linear in the piece's parameter.

   At every joint and every cut, the speed ratios are matched as in item 8, by the rational-linear
   reparameterization of the pieces on either side. A piece's factor multiplies its starting speed
   and divides its ending speed, so the factors follow from the corner's middle piece, which takes
   factor 1 by the corner's symmetry, outward to its ends. Only the ratio of the two stations'
   factors on a piece changes the surface: reparameterizing one station's piece by μ connects the
   same points as reparameterizing the other station's by 1/μ. By convention the forward station's
   pieces carry the factors, and the aft station's pieces keep their own parameterization. Measured,
   the factors stay within 1.08 of 1 (§3.8).
10. **A point station's derivatives are a differential ellipse made from its own side controls**
    (decided 2026-12-07, [OQ-DES-OML19](#open-questions)). A point has no curve, and so no outward
    normal to measure its controls from. In each span from a point, a unit circle stands in for
    it. The circle is laid out and parameterized exactly as a circle station in the same span
    would be: divided into the neighbor's pieces in the neighbor's proportions (items 2 and 3),
    each half side reparameterized so that its speed is continuous at the joints (item 4), and
    cut beside a spiral corner as item 9 cuts a circle. Its point
    $\mathbf{p}(v) = (p_y, p_z)$, with $p_y^2 + p_z^2 = 1$, is stretched by the point's controls
    on the two sides that bound its quarter: $y$, the side across (right or left), and $z$, the
    side up or down (top or bottom). With $\hat{\mathbf{e}}_y$ and $\hat{\mathbf{e}}_z$ the unit
    vectors across the body toward those sides,

    $$
    \mathbf{D} = \ell\Big[\big(S_y\cos\theta_y\,p_y^2 + S_z\cos\theta_z\,p_z^2\big)\,\hat{\mathbf{a}}
    + S_y\sin\theta_y\,p_y\,\hat{\mathbf{e}}_y + S_z\sin\theta_z\,p_z\,\hat{\mathbf{e}}_z\Big],
    $$

    $$
    \mathbf{E} = \ell\Big[-\big(K_y\sin\theta_y\,p_y^2 + K_z\sin\theta_z\,p_z^2\big)\,\hat{\mathbf{a}}
    + K_y\cos\theta_y\,p_y\,\hat{\mathbf{e}}_y + K_z\cos\theta_z\,p_z\,\hat{\mathbf{e}}_z\Big].
    $$

    The parts across the body trace an ellipse whose half axes are the two sides'
    $\ell S\sin\theta$. With the same controls on every side, $\mathbf{D} = \ell S(\cos\theta\,
    \hat{\mathbf{a}} + \sin\theta\,\mathbf{p})$, and $\mathbf{p}$ is a unit vector on a circle, so
    the surface leaves the point with the written strength in every direction. The parts along
    the axis are blended by $p_y^2$ and $p_z^2$, not by the corner's quintic. That blend is what
    gives a blunt tip (an angle of ±90°) one curvature in every direction, the Euler form
    $\kappa_1\cos^2\psi + \kappa_2\sin^2\psi$ with $\kappa_1 = K_y/(S_y^2\ell)$ and
    $\kappa_2 = K_z/(S_z^2\ell)$, for any side controls whose opposite sides are equal (§3.8).

    Nothing new is written: the point's side controls are those the definition already holds,
    and the export writes them to OpenVSP's point station, and the import reads them back,
    unchanged. OpenVSP reads the same four side vectors as a periodic cubic spline in its own
    section parameter (§2.4, steps 3 and 5), so its surface differs from this one by a measured
    0.4 mm to 0.6 mm on spans 50 mm to 100 mm long (§3.8).

    Each patch is exact, of degree 15 around the body on a half side and 6 on a corner, within
    FreeCAD's limit of 25 (measured, §3.8). The point has no length, so each piece's share of $v$
    is the neighbor's own proportion. The neighbor's half sides then take end slopes between
    $\sin h / h$ and 1, $h$ being half the corner's turn (0.900 at a 90° corner), and the point's
    circle's take slopes near 1 (1.015 beside today's square), so the cubic of item 4 always
    suffices beside a point and 15 is the most beside a rounded rectangle (derived). The
    reparameterization of the point's circle is what keeps the surface free of an edge at its
    joints next to the point. Left in its own parameter, the circle leaves an edge of up to 0.15°
    (measured, §3.8).
11. **Every end that is not a point is closed by a planar face** (decided 2026-12-07,
    [OQ-DES-OML21](#open-questions)). In FreeCAD, the body's first or last station, when it is
    not a point, is closed by the region of its own plane inside its section: FreeCAD's planar face
    on the section's wire, cut to the symmetry cell like every other face. No point station is
    needed for it, and none is lofted: the face is exact, has no parameterization to fold and no
    singular point, and joins the station's lofted surface along the section's own edges. This
    holds whether the OpenVSP model leaves that end open, as some analysis tasks need, or caps it flat:
    the FreeCAD OML must be a solid (§3.4 item 1), so an end open in OpenVSP is closed flat in
    FreeCAD. A point station remains the way to close the body at a tip, pointed or blunt, lofted by
    item 10. OpenVSP also closes an end with caps that stand out ahead of the station, round, edge
    and sharp (§3.8, "OpenVSP's end caps"). A definition records each end's OpenVSP closure, and a
    point station lying in its neighbor's plane is not a way to write a flat end (§2.3, decided
    2026-12-07, [OQ-DES-OML22](#open-questions)); FreeCAD builds the round, edge and sharp caps
    by item 12.
12. **Edge, sharp and round caps are OpenVSP's construction on the FreeCAD section's own control
    net** (decided 2026-12-07, [OQ-DES-OML23](#open-questions)). The end section's exact pieces are
    split where the bottom half's and the top half's joints fall at mirrored places along the
    section, as OpenVSP splits its own, and each pair of mirrored pieces is raised to a common
    degree; both are exact. Each column of paired control points is then joined by the cap's
    profile, built as OpenVSP builds it (§3.8, "OpenVSP's end caps"), from the pair's chord, the
    body's outward lengthwise direction at each, and the closure's length factor, offset, strength
    and sweep flag. The round cap's arc is an exact circular arc, a rational quadratic, rather than
    Code-Eli's two-cubic approximation of one. Every quantity in the recipe is then a number per
    column, so the cap is an exact rational B-spline surface of the section's degree around the
    body. Where a pair's two control points carry different weights, as on an arc paired with a
    line on a section not symmetric top to bottom, a rule for carrying the weights across the
    profile is not yet set, and such a cap is refused, naming the station, until it is; so is a
    pair whose top piece does not mirror its bottom one. Where the body leaves the end at an angle or a slew, the
    cap as decided has a crease where it meets the body and along its own joints. How such caps are built is
    [OQ-DES-OML96](#open-questions). A cap on a free-form section is refused until it is decided. A square corner takes no patch of its
    own: the cap's patches on its two sides meet along one edge, since both sides leave the corner in one direction (IP-OML-97). A cap joins top to bottom, so it is
    symmetric about the vertical mirror plane, and, with no offset, the horizontal one, and about
    no other: a cap on a body with a diagonal mirror plane, or with an offset on a body mirrored
    top to bottom, is refused, naming the station and the plane. Measured against OpenVSP's own
    caps (§3.8), the construction lies within 0.0005 mm of an edge or sharp cap and 0.010 mm of a
    round one on a rounded rectangle, and within 0.016 mm on a circle, where the body leaves the
    end straight along x. Where it leaves at an angle or a slew the two caps are 0.9 mm to 3.4 mm
    apart on a 100 mm section (angles of 10° and 20°, slews of 10°, measured 2026-12-18,
    [oml60_cap_directions.csv](../data/oml60_cap_directions.csv)): each cap starts along its own
    body's direction, and the loft holds that direction along a flat side and turns it at the corner,
    where OpenVSP turns it gradually all along the side, by up to 12° from the loft's where the side
    meets the corner. The directions agree at the middle of each side and of each corner.

13. **A smooth section keeps its own parameter** (decided 2026-12-20, [OQ-DES-OML74](#open-questions)). An ellipse, a superellipse, an airfoil
    and a general fuselage section have no straight sides and no corners of their own. Such a section has four quarters, which meet at the middles of
    its right, bottom, left and top sides, and a parameter of its own whose speed does not jump anywhere around it. An ellipse's is the exact rational
    parameter of its four quarters. A run of spans with such a section in it, and no free-form station, is laid out from that parameter:

    - Beside a rounded rectangle each quarter is cut in two places, where its length from each end is the fraction of the quarter that the
      rectangle's half side is of its own quarter (item 2's proportions). That gives it a piece for each half side and one for the corner.
    - Each piece's share of $v$ is the part of the section's own parameter it covers. The section is therefore not reshaped at all, and it has no jump in
      speed at the cuts. Beside a spiral corner the piece for the corner is cut again at the spiral's joints, as item 9 cuts an arc.
    - The rounded rectangle's corners keep their own form. Its straight half sides are reparameterized as in item 4, with those shares, so that its speed does not
      jump either. A spiral corner's pieces take item 8's factors, and the smooth section none.
    - A circle in such a run is laid out as an ellipse whose axes are equal, and so is the unit circle that stands in for a point (item 10).
      Where no station of the run is a rounded rectangle, nothing is cut: each station is its four whole quarters, so a span between two
      ellipses that leave straight is an ellipse at every section.
    - In a run of several spans, which blank controls make, the nearest rounded rectangle gives the proportions, as for a circle (`circle_layout`).
      Every smooth section is cut at the same values of its parameter, those found on the first one, so that none of them has a jump.

    An angle or a curvature is measured from the outward normal, which on these sections is not a ratio of polynomials. It is held as quintic
    polynomials in the section's parameter, equal to the true unit normal and to its first and second derivatives at the ends of each. Each
    piece is halved until the normal is within 10⁻⁶ of the true one everywhere, and the surface is cut there; halves nest, so the cuts of two such stations leave no sliver. With no angle, curvature or slew set, nothing is approximated
    on an ellipse.

    Beside a free-form station these sections are laid out in OpenVSP's $t$, as a circle is (below). An ellipse's $t$ runs evenly in the angle whose tangent is
    $(z / b) / (y / a)$, with $a$ half the width and $b$ half the height, as a circle's does in its own angle.

    Joined at equal $t$ to a rounded rectangle, these sections would leave an edge of 2.0° to 6.3° along the body; laid out this way they leave none,
    with angles of 0° to −30° ([oml74_section_layouts.csv](../data/oml74_section_layouts.csv),
    [oml74_own_parameter.csv](../data/oml74_own_parameter.csv)). **Implemented for the ellipse** (IP-OML-76, measured 2026-12-20): between an
    ellipse and every other type that has no sharp corner, the surface's direction turns by less than 2 × 10⁻⁴ degrees at every joint around the
    body. The patches have degree 4 to 12 around the body, and 16 beside a spiral corner. Exported with no added stations, a span from an ellipse to
    a rounded rectangle is 0.0021 mm and 0.09° from OpenVSP's surface of the file.

    **A superellipse's own parameter runs evenly along the length of each fitted quarter** (implemented, IP-OML-77). Where its upper and lower halves
    differ in height or shape their quarters differ in length, so their speeds would differ at the two widest points. Each quarter's speed there is
    changed to the geometric mean of the two, and goes smoothly back to its own toward the top or bottom. An
    exact elliptical quarter does the same through its weights, which leaves its shape alone. Where the halves are equal nothing is changed. Where they meet at a
    sharp point, with an exponent on $z$ of 1 or less, or where one has no height, there is no smooth joint to keep, and nothing is changed either.
    OpenVSP spaces a superellipse evenly along each quarter, so with unequal halves the points this loft joins are slightly
    different from those OpenVSP joins, and the export's check (§5) adds stations where that shows. Beside a free-form station the
    superellipse's $t$ is OpenVSP's, even along each quarter's length.

    A superellipse's exponent of 1 or less makes a sharp point of the section's middle of a side, which takes the one direction its two sides share, as a free-form section's sharp point
    does (below).

    **The patches of one piece are joined into one surface** ([`oml/joined.py`](../../src/Fuselage/tools/oml/joined.py)). A fitted quarter's knots are crowded toward the axes, down to a few micrometers apart, and a
    face that narrow is hard on FreeCAD's later operations. The pieces' curvature is continuous across those knots, so between two joints of the section
    the patches are one B-spline surface, with the cuts as its knots. The joined surface is compared with the patches and must agree within 10⁻¹¹ m;
    otherwise the patches are kept apart. The same is done where an ellipse's surface is cut for its normal, and for the curves that a body of revolution is made from (§3.9).

    **An airfoil's own parameter is that of its exact curves, with its speed evened at their joints** (implemented, IP-OML-116; [`oml/own_parameter.py`](../../src/Fuselage/tools/oml/own_parameter.py)). Its quarters
    meet at the trailing edge, at the leading edge and where $t$ is 1 and 3, near the middle of each surface. A surface is one or more polynomial curves, each in a parameter of its own
    (§3.10). In each quarter they are given parts of $v$ that make the speed the same on both sides of every joint between two of them. The speeds of two quarters still differ where they meet, so each quarter
    takes a changed pace: its parameter $u$ is replaced by $k u / (1 + (k - 1) u)$, with the number $k$ chosen for each quarter so that the speeds are equal at every joint where the
    outline is smooth, and the changes are the least that do that. The curve's shape and degree are unchanged and only its weights are, so the section stays exact. A blunt trailing edge's
    two halves take equal parts of their quarters and stay straight lines. At a corner, as at a sharp trailing edge, the speeds need not be equal.

    **A surface's weights are kept within a ratio of 100.** A changed pace multiplies a curve's weights by a power of $k$ that grows with its degree, so between two
    airfoils the largest weight of a patch reached 950 to 7000 times the smallest. FreeCAD builds such a body as a valid solid, and its fuller check passes it, yet every cut of it
    returns nothing, without an error. The cause is the weights alone: one body between two ellipses, given the same surfaces with different weights, was cut correctly
    at every ratio up to 300, and gave nothing at 1000 and above. Dividing the patch in two halves its parameter and brings the ratio to about 45 for the
    NACA 0012 and 73 for a CST airfoil, and both are then cut correctly
    ([oml_weight_ratio_cuts.csv](../data/oml_weight_ratio_cuts.csv)). So [`oml/net.py`](../../src/Fuselage/tools/oml/net.py) divides every surface whose ratio is above 100, as often as needed. The division is exact: the surface is the same and
    its parts meet smoothly. The neighboring span need not be divided at the same places.

    Between an airfoil that has no jump in curvature and any other section without a sharp corner, a body that leaves straight has an edge only at the trailing edge (and at a sharp leading one). The patches are of degree 5 to 11 around the
    body, and up to 24 beside a spiral corner or another airfoil. An airfoil drawn through points by OpenVSP's own curve, as a 6-series is, has 400 spans, and its patches are joined into as few surfaces as its curvature
    allows.

    An angle set at a sharp trailing edge leaves it by the rule for any sharp point (below): the two sides share one direction, which is the angle divided by the sine of half the edge's own
    angle. On a NACA 0012, whose edge is 16°, the edge moves 7 times as far as the sides do.

    A general fuselage section is **not yet implemented** (IP-OML-115).

**What remains.** In four places a crease the definition does not ask for is left between two
smooth stations, and whether each is removed is open: beside a rounded rectangle's angle or curvature
([OQ-DES-OML76](#open-questions), described here), beside any slewed corner ([OQ-DES-OML93](#open-questions)), beside a square corner opposite a
round one on sides that are not parallel ([OQ-DES-OML94](#open-questions)), and behind a tip whose opposite sides differ ([OQ-DES-OML98](#open-questions)).
§3.12 lists those that are accepted. Where a rounded
rectangle carries a nonzero angle or curvature beside a station whose
sides are not parallel to its own, an edge remains at its joints, reduced but not removed (3.7°
against 5.4° at keystone 0.3 with an angle of 10°). The controls move the surface along each
section's normal, whose rate of turn jumps at a joint with the curvature, and no layout of $v$
cancels that. The same happens at a free-form section's smooth points where its curvature jumps. A circle's curvature does not jump at its joints, so a circle's controls leave none.

**A sharp point takes one direction its two sides share** (decided 2026-12-16,
[OQ-DES-OML59](#open-questions)). A sharp point is where a section's outline turns abruptly: a
`rounded_rectangle` corner of radius zero, a `polygon` vertex, and a `bezier_spline` point whose two
handles do not lie on one line on opposite sides of it. There the outward normal has two values,
one from each side. If each side took the direction and curvature measured from its own normal,
the two sides' corner edges would part, by 0.90 mm on a 100 mm square tapering to an 80 mm one 50 mm
on at θ = −5°, and the sides would cross each other wherever the section shrinks or grows. Where
a square corner meets a rounded one, the corner patch would fold back over itself near the point.

![a tapering square span, the directions at its corner, and the two failures a direction per side gives](img/oml_layout/sharp_point.svg)

Instead both sides take, at the sharp point, the one $\mathbf{D}$ and the one $\mathbf{E}$ that lie in
both sides' surfaces. The part of $\mathbf{D}$ along the body stays $\ell S\cos\theta\cos\phi$, φ
the slew, and its part in the station's plane is the vector whose part along each side's normal is
that side's own $\ell S\sin\theta$; $\mathbf{E}$ is found the same way from $\ell K$, where the
sides' parts of $\mathbf{E}$ along the body agree (where they differ, see
[OQ-DES-OML71](#open-questions)). On a square
with the same controls on both sides, that vector runs along the corner's diagonal. A set angle
fixes only the part of $\mathbf{D}$ along the side's own normal, which is how steeply the side
leaves the station, so each side keeps its angle and curvature. The part each side gains along
its own direction is spread along the side linearly in its parameter, from its value at one end to
its value at the other, and is zero at a smooth end; on a cubic segment the side's direction is
the derivative over the quintic speed that stands in for the normal (above). Where the two
stations' sides are parallel that part only slides the lengthwise lines along the side, so the
side's surface does not move and the flat wraps of §3.4 item 6 are kept; the corner edge is where
the two sides meet, and a straight taper builds an exact frustum. A collapsed corner piece takes
the shared direction along its whole length
([oml_loft.md §4.5](../algorithms/oml_loft.md#45-a-direction-shared-at-a-sharp-point)).

The shared direction needs the two sides' speeds along the body, $\ell S\cos\theta\cos\phi$, to be
equal at the point. So every side of a station joined to another through a sharp point takes, at
that station, the mean of their speeds, by scaling its strength along its whole length, which
keeps its angle and its flat wrap; a blank side's solved direction at that station is scaled the
same way. The loft reports each strength it changed, naming the station and the side. For a top
and bottom at −2° beside sides at −5° the strengths become 0.9984 and 1.0016, and the sides move
0.0024 mm; at −3° and −15°, 0.9836 and 1.0169, and 0.022 mm.

**An inward angle that folds the surface is refused** (implemented 2026-12-20, `loft.refuse_folds`). Points moved inward along their normals pass one another where the section's radius is smaller than the distance they move, and the
surface folds over itself. FreeCAD calls such a solid valid and then cuts it wrongly without a message. So before a body goes to FreeCAD, each patch is looked at in 17 sections across it, and one whose outline
runs backward is refused, naming the two stations. One straight there is not: it covers the same line twice and folds nothing. How such a body is built instead is [OQ-DES-OML103](#open-questions) (IP-OML-117).

**A side the corners use up.** A corner radius of half the section's height or width leaves nothing straight of the side between two
corners. What rounding leaves of it, under 10⁻¹² of the section's size, is taken as no length. Where that half of the
side has no length at any station of the run, it gets no surface, as a corner that is square at every station gets none, and the two corners
meet at the side's middle (**implemented**, IP-OML-99). So a capsule-shaped section is built beside a circle, whose arcs then have no half
side there either, beside a free-form section and beside another one like it. Beside a section with a straight part on that side the span is refused, naming
the side, until [OQ-DES-OML100](#open-questions) is decided.

The rule applies however a sharp point gets a value from each side: a set angle or curvature, a
curvature with the direction blank, a slew, a station that sets some sides and leaves others blank,
and a blank station between a free-form span and an ordinary one, which is built as if set. A run
whose controls are all blank, and whose stations all have a sharp point there, already gives it
one direction. Across 32 cases,
convex, concave and with tips down to 0.5°, every corner edge closed and no slice crossed itself;
where the stations' sides are not parallel the sides moved by up to 0.17 mm
([oml59_sharp_point_cases.csv](../data/oml59_sharp_point_cases.csv)).

![four kinds of sharp point, a direction per side against the shared direction](img/oml_layout/sharp_point_cases.svg)

A square corner is laid out as a corner piece of zero length: opposite a rounded corner it is built
as a patch with one edge collapsed to the point, as at a point station, and opposite another square
corner it has no area and is dropped. Refused, naming the point: a cusp, until it is built, a point whose two handles
lie on one line on the same side, where the two normals point in opposite directions and no one
direction lies in both sides (every OpenVSP section is supported and some have cusps, so it will be
lofted; with what tip is [OQ-DES-OML75](#open-questions)); and a square corner that a mirror plane crosses, as the diagonal
plane crosses a square's corners, which cannot meet the plane square (§3.4 item 3), naming the
plane as well. A rounded rectangle's square corner is built with every side set (IP-OML-63). Its
corner piece is collapsed to the point, and beside it each half side keeps its own parameter speed,
since the section turns there and there is no speed to keep continuous. Where controls are blank
the two sides' derivatives at the corner are the ones their own solves find, any part along the
side included, and the rule is applied to those (IP-OML-64). It is needed at a fully blank station
too, wherever its run has a rounded corner there: the ends of the rounded corner lie apart, so the
solve gives the square corner's two sides different directions, and left so they cross beyond it.
Each station is corrected by itself, after the run is solved, so a square corner changes nothing at
the run's other stations. Square corners whose two sides' second derivatives along the body differ
are refused, naming the station and the sides, while [OQ-DES-OML71](#open-questions) is open
(IP-OML-73). That is the case where set sides have a curvature and different angles, and in nearly
every run where a station sets some sides and leaves others blank. At a free-form station, whose
controls are the same all the way around, a `polygon` vertex and a sharp spline point take the
shared direction from the same controls on both sides, so neither its speeds nor its second
derivatives can differ there. Straight segments that run on in one line count as one side, along
which the added part is linear in length. Two directions within $10^{-9}$ (the sine of the angle between them) are one,
and the point is smooth.

**A span touching a free-form station is laid out in OpenVSP's parameter $t$** (decided
2026-12-16, [OQ-DES-OML34](#open-questions)). A free-form station has no sides or corners for item
1's pieces. A span that touches one therefore lays out both its stations in OpenVSP's section
parameter $t$, which counts quarters of a turn: 0 at the middle of the right side, 1 at the bottom,
2 at the left, 3 at the top. A free-form station is laid out by its definition's field `t`, which
labels each knot, $t$ running evenly with each segment between its knots' labels. A rounded
rectangle or a circle is laid out as OpenVSP lays it out, measured in OpenVSP 3.50.5: each straight
half side runs evenly in length at the rate of the rectangle without its rounding, half a unit of
$t$ per half height or half width, and each corner takes the rest of its quarter in two halves that
meet at $t$ = 0.5, 1.5, 2.5 or 3.5, where the rectangle's sharp corner would be, each half turning
45° evenly in angle over its own side's remainder. A circle has no half sides, so its $t$ runs
evenly in angle
([oml_loft.md §4.3](../algorithms/oml_loft.md#43-joining-at-openvsps-section-parameter)). Both stations are cut at every boundary
either has, by exact subdivision, so that every boundary is a joint at the same $t$ on both; the
pieces between joints are joined in order, each keeping its own exact parameter, and each piece's
share of $v$ is its interval of $t$; nothing is reparameterized. So points of equal $t$ are joined
at the joints, and between them as each piece's own parameter runs, which on an arc is not evenly
in angle. Where the controls are set with no angle or curvature, the surface is the one
OpenVSP builds from the same stations, and between free-form stations each patch is cubic around
the body. A station's $t$ is its own, so it has the same layout in both its spans when both touch a
free-form station.

Every span that touches no free-form station keeps item 1's layout, even beside one: the project
owner requires that a span's loft not change because a station elsewhere is free-form. A station
that is not free-form, between a span touching a free-form station and an ordinary span, is
therefore laid out in $t$ on one side and by item 1 on the other. Its set controls are fields over
its own curve, so its two sides meet without a crease; its blank ones are found as "How blank
controls are found" says (below).

Which points are joined is then decided by the `t` the designer writes. Labels that do not mark the
neighbor's corresponding points twist the span: by 4.1° between two identical rounded squares when
the free-form one's segments are labeled evenly, a third of a quarter each, and not at all when
they are labeled with OpenVSP's layout above. Two stations' boundaries within $10^{-7}$ of each
other in $t$ are one boundary: a file holds labels to about eight digits, and two digits' rounding
must not cut a sliver of a patch. Such points are joined where each is, and nothing is moved. Two
points of one station that close are refused, naming the station.

A rounded rectangle that does not key its corners (`key_corner` false) has its corner's two halves
meet not at $t$ = 0.5 of the quarter but at the first half side's share of the quarter's two half
sides, kept between 0.001 and 0.999, as OpenVSP does.

A point next to a free-form station is laid out as a circle there is, its derivatives item 10's (**implemented**, IP-OML-101).
Spans from a pointed and a blunt tip to three free-form sections have degree 5 to 7
around the body, and are each one valid closed solid in FreeCAD (measured 2026-12-19). Two spans are refused, naming the span, while a question is open: a free-form
station whose four sides carry different controls, or are found different in a blank run ([OQ-DES-OML95](#open-questions)); and one next to a
spiral rounded rectangle ([OQ-DES-OML97](#open-questions)). A `polygon`'s vertex and a `bezier_spline`
point whose two handles do not lie on one line on opposite sides of it take the shared direction
of a sharp point (above). A free-form section with a cusp is refused whatever its controls until
[OQ-DES-OML75](#open-questions) decides its tip (IP-OML-79).

[`oml/free_form.py`](../../src/Fuselage/tools/oml/free_form.py) gives each section's segments their
stretches of $t$, cuts them, and finds the quintic speed and the sharp points;
[`oml/loft.py`](../../src/Fuselage/tools/oml/loft.py) builds the patches. On the bodies the export
writes of today's nose and tail, read back, the surface is within 0.0003 mm (nose) and 0.015 mm
(tail with 8 added stations) of OpenVSP's surface of the same stations, and within 0.0012 mm and
0.085 mm of today's exact bodies.

**A tool writes a free-form station's `t` from a neighbor** (decided 2026-12-16,
[OQ-DES-OML38](#open-questions)), so that the designer need not know OpenVSP's layouts. It moves no
point and changes only the labels. Each knot's `t` becomes the neighbor's $t$ at the point whose
outward normal points the same way (rule G); where both stations have a straight stretch with that
normal, the knot goes to the same fraction of the neighbor's stretch
([oml_loft.md §4.4](../algorithms/oml_loft.md#44-labels-by-normal-direction-and-a-weighted-mean-of-two-labelings)).
That joins side to side and
corner to corner whatever the two stations' proportions: on today's tail, its 100 mm × 100 mm
station written as a `bezier_spline` and labeled so lofts within 0.072 mm and 1.6° of the exact
loft to the 30 mm × 60 mm station, its corners labeled exactly where OpenVSP labels the neighbor's,
$t$ = 0.333 to 0.833 in the first quarter. Where the station has a straight stretch and the
neighbor has none with its normal, as against a circle, rule G cannot place the stretch's knots;
the whole station is then labeled by rule L instead, each knot at the neighbor's $t$ at the same
fraction of the same quarter's length, and the tool says so, naming the station. A
`hermite_spline`, whose curve moves with `t`, is first written as the `bezier_spline` of the same
cubics, each point's handles where its slopes put them and every point marked smooth, and the tool
says so, naming the station (decided 2026-12-15, [OQ-DES-OML40](#open-questions)). A sharp knot,
a `polygon`'s vertex or a `bezier_spline` point whose handles do not lie on one line on opposite
sides of it, has two normals, one for the segment before it and one for the segment after; it gets
the neighbor's $t$ at the point whose normal bisects them (decided 2026-12-16,
[OQ-DES-OML60](#open-questions)). That joins a vertex to the middle of the neighbor's corner
whatever the two stations' proportions, which is where OpenVSP's own layout puts a sharp
rectangle's corner: a 100 mm square `polygon`'s vertex goes to $t$ = 0.5 on the 30 mm × 60 mm
station, and where the two have the same proportions the point it joins is the corner's nearest,
4.14 mm from the vertex on a 10 mm corner. Where the neighbor's normal names no single point, the
tool joins middle to middle (decided 2026-12-16, [OQ-DES-OML61](#open-questions)). A knot whose
normal is that of one of the neighbor's straight stretches, where the station is not straight with
that normal, gets the $t$ of the stretch's middle: a 30 mm × 60 mm `polygon`'s vertex beside the
same rectangle with 10 mm chamfers goes to the chamfer's middle, 7.07 mm from it, its nearest point.
Where the neighbor has a sharp point, the station's point whose normal bisects the range of
directions the sharp point's normal turns through, a knot or not, is joined to it, and the knots
whose normals fall within that range are labeled by length fraction between that point and the
nearest knots rule G places on each side. A 100 mm square's rounded corner beside a 30 mm × 60 mm
`polygon` then straddles the polygon's vertex, its middle on it, where rule L would put the whole
corner on the side. The labels it
writes are a field of the definition, which the designer can edit. Where the station has a neighbor on
each side, the designer gives the tool a weight $w$ from 0 to 1, with no default, and each knot's
label is $t = w\,t_{\text{after}} + (1 - w)\,t_{\text{before}}$, from the labels each neighbor
calls for, the quarter points staying at 0, 1, 2 and 3 (decided 2026-12-16,
[OQ-DES-OML39](#open-questions)). A station has one set of labels and two spans, so where its two
neighbors are laid out differently no weight removes the twist; the weight places it. On today's
nose with its first square written by hand, between the 85 mm circle and an identical square,
$w$ = 0 leaves 0.95° in the span from the circle and 1.81° in the span to the square and $w$ = 1
leaves 2.20° and 0.07°; the second falls steadily between, and the first is least, 0.71°, near
$w$ = ¼ ([oml62_neighbor_weight.csv](../data/oml62_neighbor_weight.csv)). An end station takes no
weight; at $w$ = 0 or 1 the neighbor that has no say is not looked at; a weight outside 0 to 1, or a missing one where it is needed, is refused, naming the
station.

The tool is [`oml_t_labels.py`](../../src/Fuselage/tools/oml_t_labels.py), built on
[`oml/t_labels.py`](../../src/Fuselage/tools/oml/t_labels.py). It writes the labeled definition to a
new file, since a designer's comments live in the original (§2.3), and prints the labels for pasting.
It labels against whatever the loft lays out in $t$: a circle, a rounded rectangle or another
free-form station. Two directions within $10^{-6}$ rad are one to it, so that a side typed to eight
digits still matches its neighbor's. Rule L goes by quarters, which a section with no point labeled
$t$ = 1, 2 or 3 does not show; such a station is refused where rule L is needed, naming it
([OQ-DES-OML87](#open-questions)).

OpenVSP's lengthwise controls are applied along the body, with the meaning §2.4 gives them.

**Each station sets, or leaves blank, its direction, its curvature and its continuity** (decided
2026-12-11). As in OpenVSP, every station of a definition may set the direction (θ, with its
strength $S$) and the curvature $K$ on each of its four sides, toward each neighbor, or leave either
blank. A station between the ends also states its continuity: C0 (position only), C1 (direction
too) or C2 (curvature too). The definition file already holds all of this
([oml_definition.md](../schemas/oml_definition.md)). The FreeCAD loft must honor it: a blank control
is found from the neighboring stations so that the stated continuity holds, and a set one is used as
written. A definition that sets everything, as today's nose and tail do, lofts exactly as the rest of
this section says.

**Where the conditions leave a lengthwise curve free, the loft takes the least-jerk quintic, then
the least-bending one** (decided 2026-12-15, [OQ-DES-OML56](#open-questions)). The conditions on a
lengthwise curve are that it passes through every station, has every set slope and curvature, and
keeps every continuity the stations state. They are kept exactly; among the quintic curves that
meet them the loft takes the one of least integrated squared third derivative, and among those the
one of least integrated squared second derivative, which is unique. It adds no condition of its
own and does not depend on which end of the body comes first. Through blank stations the curve is
the natural quintic spline, and every condition's influence on the surface decays away from it, by
about 0.43 per span
([oml_loft.md §6.3](../algorithms/oml_loft.md#63-a-fixed-quintic-chosen-by-an-order-of-smoothness-measures),
[§6.4](../algorithms/oml_loft.md#64-how-far-a-conditions-value-moves-the-curve)). OpenVSP gives
each span only as many coefficients as conditions instead (§2.4 item 7), so where a control is
blank the two surfaces differ, by up to 3.02 mm on five circles 20 mm apart; that is OpenVSP's
departure (§2.2). With every control set there is no choice and the two agree.

**The loft reports where it chose** (decided 2026-12-15, [OQ-DES-OML57](#open-questions)). For
each run and side it reports the number of free parameters the conditions leave and, for each
span, how many of them touch it; a span with none is fixed by the conditions, and no measure could
change it. For each free span it also reports the largest distance, in mm, between the surface it
builds and the least-degree curve, the rule of §2.4 item 7 wherever that rule does not depend on
station order: how much of the span's shape is the loft's choice rather than the designer's
([oml_loft.md §6.6](../algorithms/oml_loft.md#66-which-spans-the-conditions-fix)). The report is
information; a free curve is built, never refused.

**How blank controls are found** (decided 2026-12-16, [OQ-DES-OML31](#open-questions)). Each
side's run is solved whole, for every point of the section, not at the four sides alone. Every
blank direction and curvature in the run is a fixed weighted sum of the run's own station sections
plus its set controls; the weights are found once per run and side by the lengthwise rule above, and
a weighted sum of exact sections is an exact section
([oml_loft.md §6.7](../algorithms/oml_loft.md#67-blank-derivatives-as-weighted-sums-of-the-stations-sections)). Where a station sets some sides and leaves
others blank, the run is solved with each side's settings and the two results are blended across
the corner between them by the rule set controls use. So that points of different stations can be
summed, the whole run shares one layout of pieces and parameter speeds; one layout per span would
crease the surface along the lengthwise joints wherever the run includes a circle (0.6° on the
nose). A run of spans that touch free-form stations shares OpenVSP's parameter $t$ (above), which is
each station's own.

A station that is not free-form, between a span touching a free-form station and an ordinary span,
has no one layout for the run through it (decided 2026-12-16, [OQ-DES-OML37](#open-questions)).
On each of its sides left blank, that run is solved along the lengthwise lines through the side
midpoints only, which need no layout. The direction and curvature found there at the station
become its angle, strength, slew and curvature on that side. A set curvature acts across the
direction, in its plane with the normal, so the other two parts of the curvature vector, along the
direction and out of that plane, are dropped. At a C2 station between spans of different lengths the
strength differs toward the two by the ratio of the lengths, and the curvature by its square, since
the derivatives there go as the spans' lengths. The station is then built as if they
were set, and the runs before and after it end there and are solved separately. The ordinary span
is then unchanged by the free-form station (0.0000 mm on today's nose with its first circle made
free-form), but one value per side does not follow a section that changes shape: on that nose the
surface is 3.18 mm and 16.1° from the whole-run solve of the same body with the circle exact. A run whose patches would exceed FreeCAD's degree limit of 25 is refused, naming the span:
four spiral-corner stations of different proportions would need degree 67. A blank C1 station
takes a step in curvature, since the least-jerk curve leaves it free on each side. Where every
control is set, or every station is C0, the surface is OpenVSP's; from a smooth body, 16 blank
stations bring it within 0.016 mm and 0.9°
([oml31_blank_controls.csv](../data/oml31_blank_controls.csv)).

In a run, each span counts by its length, not as one unit as OpenVSP counts it: the move of the
section's center combined with the larger change in half width or half height, the measure the
station's length scale uses (§2.4, step 4) (decided 2026-12-16, [OQ-DES-OML32](#open-questions)).
Counting every span as one unit makes the surface overshoot next to a short span and, from a span
about twice its neighbor's length, run backward along the body; by length it ran backward in no case
measured, and follows a smooth body within 0.9 mm and 5.1° at every ratio of spans up to 9. A span
whose surface still runs backward is refused, naming it. Behind a blunt tip that sets both its
controls the rule bulges the surface a little beyond the stations: 52.3 mm of half width where the
stations have 50 mm, on today's nose with its second station blank.

A side that sets a curvature $K$ and leaves its direction blank bends along the section's outward
normal, $\mathbf{E} = \ell K\,\hat{\mathbf{n}}$, the formula with θ = 0 (decided 2026-12-16,
[OQ-DES-OML33](#open-questions)). OpenVSP instead reads whatever angle is stored in the blank field and
overwrites it at each build, so it has no one surface there; the export writes such a side with the
direction the loft finds set (§5).

The loft solves blank controls in two steps. [`oml/lengthwise.py`](../../src/Fuselage/tools/oml/lengthwise.py)
takes each side's settings and the spans' lengths and returns the weights, with no geometry.
[`oml/loft.py`](../../src/Fuselage/tools/oml/loft.py) then forms the weighted sums of the run's
exact pieces. A run is every span joined through stations that leave some side's direction or
curvature to be shared. All its stations take one layout: each is cut wherever any of them has a
corner joint, and each piece's share of $v$ is its length averaged over the run's stations, points
left out. A sum of rational pieces has their common denominator, which is why a run's patches
have higher degrees than a set span's. A span with every control set is in no run and is built as
it would be without the blank ones. Where a circle's or a point's sides are found differently
they are blended over its quarter as item 7 and item 10 say
([OQ-DES-OML77](#open-questions)).

At a station that sets some sides and leaves others blank, the blank sides for now count the two
spans alike, as the set sides do, so that the corner between them has no crease; how they are to
be counted is [OQ-DES-OML78](#open-questions).

The loft refuses, naming the span or station: a run whose patches exceed degree 25, and a solved span
whose surface runs backward along the body. `loft.freedom_report` returns, for
each run and side, the free parameters, the spans each touches and each free span's largest
distance from the least-degree curve. Built in FreeCAD, every kind of blank station measured
gives one valid closed solid, its patches within 10⁻¹³ mm of the weighted sums evaluated
directly, with no crease above 2 × 10⁻⁶° except across a station stated C0 and along the joints
[OQ-DES-OML76](#open-questions) describes.

**The lengthwise derivative field is evaluated exactly, never sampled** (decided 2026-12-01).
At every joined point, $\mathbf{D}$ and $\mathbf{E}$ are computed from the formula in §2.4, step 5,
at that point's own section parameter. OpenVSP instead samples them at its re-approximated
section's junctions and interpolates with a spline; the construction does not reproduce that, nor
the re-approximation behind it. The project builds exact geometry in FreeCAD, and this departure
from OpenVSP is at most 0.0012 mm on today's nose and 0.0098 mm on its tail.

**Angles are measured from each section's true outward normal** (decided 2026-12-01,
[OQ-DES-OML10](#open-questions)), not from OpenVSP's assumed circle $\hat{\mathbf{w}}(t)$ (§2.4,
step 2). The surface therefore leaves every station in the plane of the body axis and the
section's own normal, with no sideways lean. Where θ or K is nonzero on a rounded rectangle, it
differs from OpenVSP's evaluation of the same definition (0.52 mm on today's tail as authored),
and the export closes that gap with added stations (§5).

**On a cubic free-form section the true normal is replaced by the turned derivative over a
quintic speed** (decided 2026-12-15, [OQ-DES-OML35](#open-questions)). A `hermite_spline` or
`bezier_spline` segment $\mathbf{C}(f)$ has the true unit normal $J\mathbf{C}'/\lvert\mathbf{C}'\rvert$,
where $J$ turns a vector a quarter turn outward; its length $\lvert\mathbf{C}'\rvert$ is the square
root of a polynomial, so no NURBS patch holds the surface it gives. At a station of those types that
sets a nonzero angle or curvature, $\hat{\mathbf{n}} = J\mathbf{C}'(f)/s(f)$ instead, where $s$ is,
on each segment, the quintic equal to $\lvert\mathbf{C}'\rvert$ and to its first and second
derivatives at both ends. Its direction is the true normal's everywhere and its length departs from
1 by under 0.0004% on the cases measured, so the surface adds no crease and no curvature step along
a knot line and lies within 0.00002 mm of the true-normal surface. A segment whose quintic is not
positive everywhere is refused, naming the station. Every other cubic free-form station keeps its
segments' polynomial form. Where both stations of a span use it the patch is degree 13 around the
body ([oml_loft.md §3.4](../algorithms/oml_loft.md#34-a-stand-in-for-the-unit-normal-on-a-cubic-segment)); above FreeCAD's limit of 25 the loft refuses the patch, naming it. A segment with a handle of zero
length has no speed at that end and is refused the same way. A slew's part runs along the segment's
own direction, the same derivative over the same quintic.

**Each control is constant along each straight side.** A station's four values of each control
apply along the whole straight run of their side, and change only across the corners. OpenVSP
instead splines the four values around the whole section, which carries a difference between sides
through the straight runs and curves them.

**Across a corner, the derivatives' components follow the quintic smoothstep** (decided
2026-12-05, [OQ-DES-OML11](#open-questions)). Write each side's derivatives in the local frame of
the body axis $\hat{\mathbf{p}}$ and the section's true outward normal $\hat{\mathbf{n}}$:
$\mathbf{d} = S(\cos\theta\,\hat{\mathbf{p}} + \sin\theta\,\hat{\mathbf{n}})$ and
$\mathbf{e} = K(\cos\theta\,\hat{\mathbf{n}} - \sin\theta\,\hat{\mathbf{p}})$. Across a corner
between sides $a$ and $b$,

$$
\mathbf{D} = \ell\,\big[(1 - g)\,\mathbf{d}_a + g\,\mathbf{d}_b\big], \qquad
\mathbf{E} = \ell\,\big[(1 - g)\,\mathbf{e}_a + g\,\mathbf{e}_b\big], \qquad
g = 10\psi^3 - 15\psi^4 + 6\psi^5 ,
$$

where ψ ∈ [0, 1] is the corner's own parameter: on a rounded rectangle the arc's own rational
parameter $t$, on a circle the quarter's own parameter, so that the field belongs to the station's
geometry and not to a span's $v$ (item 6 above). The four coefficients $S\cos\theta$, $S\sin\theta$,
$-K\sin\theta$ and $K\cos\theta$ are what is blended, each a polynomial of degree 5 in ψ, so the
field is rational on the arc's own weights and FreeCAD holds it exactly. Where a corner's two sides
agree the field is constant around it.

$g$ has zero first and second derivatives at both ends. So the controls add no crease and no step
in curvature around the section at a corner's ends; the only steps are the ones the section's own
geometry makes. It is the same rule at every corner: no simpler spread can be chosen.

What a blend of components gives mid-corner is not a blend of angle and strength. On today's tail,
at station 2 between its right and bottom sides, the surface leaves mid-corner at −17.6°, where
interpolating the angle would give −21.25°, with strength 1 % lower; two sides 90° apart in angle
would blend to a strength 29 % low mid-corner. A corner whose sides differ also bends the sections
near it tighter than the stations, by how far its sides' controls carry the corner's two ends
apart along the body (§3.8): 0.229 mm⁻¹ against the stations' 0.1 on today's tail. On a spiral
corner's transitions the field is exact, since each is a Pythagorean-hodograph quintic whose unit
normal is rational (§3.6; decided 2026-12-06, [OQ-DES-OML14](#open-questions)).

**Across a spiral corner, ψ is linear in each piece, with its rate matched at the inner joints**
(decided 2026-12-07, [OQ-DES-OML17](#open-questions)). A spiral corner's transition, arc and
mirrored transition each have their own parameter $\tau \in [0, 1]$, taken before any reweighting
(item 8), which changes neither shape nor field. ψ runs over the whole corner:

$$
\psi = a\,\tau \ \text{(transition)}, \qquad
\psi = a + b\,\tau \ \text{(arc)}, \qquad
\psi = 1 - a + a\,\tau \ \text{(mirrored transition)},
$$

$$
\frac{a}{\sigma_T} = \frac{b}{\sigma_A}, \quad 2a + b = 1
\quad\Longrightarrow\quad
a = \frac{1}{2 + \sigma_A/\sigma_T}, \qquad b = 1 - 2a ,
$$

where $\sigma_T$ is the transition's parameter speed at its arc end and $\sigma_A$ the arc's at its
ends (m per unit of τ; equal at both ends of the symmetric arc). Each piece's τ is taken in the
direction ψ runs, so the mirrored transition's runs from its arc end to its side. ψ's rate along the section, $\mathrm{d}\psi/\mathrm{d}s$, is then continuous
at both inner joints, so the controls' rate of change does not step there. At the outer joints
$g$'s zero first and second derivatives make ψ's rate irrelevant. A corner too shallow to have an
arc has $b = 0$ and $a = \tfrac{1}{2}$, its two transitions alike. ψ is linear in each piece's
parameter, so the spread keeps degree 5 there and a patch keeps the degrees of item 8: 16 beside an
arc, 18 between two spiral corners.

The sections' curvature still steps slightly along each inner joint's line between stations, by
about 3 % of 1/R in the case measured (§3.8, "The spread across a spiral corner"). Most of that is
the station's own step in dκ/ds where a transition meets its arc, carried into the sections
wherever the field's normal component changes; no rule for ψ that spreads over the transitions
removes it.

**What this gives: flat-wrap side panels.** Between two stations whose sides are joined side to
side, with the true-normal reference and controls constant along each side, the derivatives'
components off a side's own direction are the same at every point along it. So the side panel is
a general cylinder along that direction, curved only along the body, for any angle, strength and
curvature at either station. It needs the two sides to be parallel: no keystone, skew or rotation
between the stations. The measurement that established these conditions is in OQ-DES-OML10's
evidence.

The FreeCAD
surface therefore differs from OpenVSP's between stations wherever OpenVSP overshoots, by what the
equivalence check (§6) reports.

### 3.4 Requirements on the solid

The OML solid must:

1. be a closed, valid solid at every `U` the sweep covers. The loft solves no constraint for
   this: its patches share their edges because the controls are fields over the stations' points
   (§3.3 item 6), and at a sharp point, where a field would have two values, both sides take one
   shared direction (§3.3);
2. be exactly symmetric about every specified mirror plane;
3. meet every mirror plane square, to a tolerance fixed by the same measurement that sets the
   equivalence tolerances (§6);
4. survive the cowl construction's booleans at every `U` the sweep covers, the property
   `oml_blank`'s conditioning currently provides ([OQ-DES-CW17](cowl.md#open-questions));
5. carry no curvature, across the section or along it, beyond what the definition's
   cross-sections and loft controls imply (§3.3);
6. make every side panel between the straight sides of consecutive stations a flat wrap, curved
   only along the body, for any tangents set at the bulkheads, wherever the two sides are parallel
   (decided 2026-12-01, [OQ-DES-OML10](#open-questions); the conditions are in §3.3);
7. keep, in every span, every symmetry that all the stations shaping it share: a mirror plane
   through the body axis or a rotation about it that maps each of those stations to itself, its
   cross-section and its loft controls alike, maps the span's surface to itself. Where both of the
   span's stations set their controls, the stations shaping it are those two. Where a control is left
   blank, they are every station of that side's run, its end stations included (§3.3), since a blank
   value is worked out from all of them (decided 2026-12-16,
   [OQ-DES-OML42](#open-questions)). Reflection turns a slew the other way around
   the section, so a station whose slew is nonzero where a plane crosses it is not mapped to itself
   by that plane, whatever symmetry it names (§2.3, §3.3 "The slew"). A series of stations that all have a symmetry
   therefore gives a loft that has it, and a span between two circles is symmetric under every
   rotation about the axis and every mirror plane through it (set 2026-12-04). Item 2 makes the
   specified mirror planes exact by construction (§3.2); this item covers every other symmetry,
   such as a circle's, which no finite set of mirror planes builds. The loft's layout meets it
   through §3.3's rule that both circles of a span share one layout (§3.8). A symmetry only some of
   a run's stations have is not kept in general, and the loft adds no constraint to keep it: a blank
   control imposes none. So a span between two circles in a run that reaches a square comes out out
   of round, by up to 0.102 mm on today's nose with every control blank. A designer who needs it
   round sets the circle's controls, which ends the run there.

### 3.5 Approximated cross-sections — the superellipse

**Implemented for airfoils** (§3.10, IP-OML-52), **the Cobra** (§3.11, IP-OML-72) **and the superellipse**, at a station and in a body of
revolution (IP-OML-77). No FreeCAD curve type represents a superellipse exactly, but for a
few exponents: in general it is not a ratio of polynomials, so no NURBS reproduces it. These
sections form a second class, **approximated to a stated tolerance**, kept visibly separate from
the exact types of §3.1:

1. **Exponent range.** Every exponent OpenVSP takes is built: 0.2 to 20, separately for the two axes
   and for the bottom half, and 1 to 10 on its Cobra (§3.11). That follows from the decision of
   2026-12-18 that every OpenVSP cross-section type is supported (§3.1), and the project owner confirmed
   it for exponents below 2 on 2026-12-19. n = 2 is an ellipse and is built as one (§3.1). How the curve is
   built next to the axes, where its curvature may be infinite, is below (decided 2026-12-19,
   [OQ-DES-OML70](#open-questions)).
2. **Built in the symmetry cell.** The approximation is built in the section's own symmetry
   cell, a quadrant, or an octant when the two semi-axes are equal, and mirrored, so it is
   exactly symmetric. What its end does on an axis follows from the exponent there. Above 1 the
   superellipse meets the axis square, so the approximation's end is constrained square and the
   mirrored section is tangent- and curvature-continuous at the plane (§3.2). At 1 it meets the axis
   at a corner, and below 1 its two branches arrive along the axis, as a cusp; there the end takes the
   formula's own direction, and the mirrored halves meet at a sharp point. Where the formula's curvature is
   zero on the axis, as for every exponent above 2, the approximation's is zero there too, a defining feature of the
   superellipse (project owner, 2026-12-19).
3. **Fitted against arc length, not the angle.** The usual parameterization,
   x = a·sgn(cos θ)·|cos θ|^(2/n), has an infinite derivative at the axes for n > 2: the curve
   is smooth there but the parameter is not. The fit samples the curve by arc length, or by x
   and y in the two halves of the cell either side of the diagonal, so that the approximation
   is not distorted where the parameter is singular.
4. **A tolerance on shape and on curvature.** The approximation is a cubic or quintic B-spline,
   C2 throughout, with its knots placed by the fit; it must lie within a distance tolerance of
   the formula and match the formula's curvature, which is known in closed form, within a
   curvature tolerance (decided 2026-12-16, [OQ-DES-OML58](#open-questions)):
   - within 0.002 % of the body's size of the formula, a tenth of the equivalence check's limit at a
     station (§6), so that OpenVSP's own approximation keeps the rest;
   - curvature within 1 % of the section's largest curvature of the formula's;
   - the formula's curvature extrema and inflections, no more and no fewer, counted along the curve
     ignoring any rise or fall smaller than 0.01 % of the largest curvature. Bounds relative to the
     largest curvature alone let a fit wiggle where the section is flat: over 74 % of a NACA 2412's
     length the curvature is below 1 % of its largest;
   - across a step in the formula's curvature, the fit smooths the step, with no extremum the formula
     lacks there, in place of the second limit.

   The fit takes the fewest poles that pass, since more can add extrema; in practice it is quintic,
   since no cubic fit of a superellipse passed. For a surface fit, the Cobra, the checks apply to its
   sections across the body and to its outlines (§3.11, IP-OML-72).

   **How the fit is made** ([`oml/approximate.py`](../../src/Fuselage/tools/oml/approximate.py)).
   The formula is given with its first two derivatives, so the checks use its own curvature. The fit is
   a quintic, by least squares, holding the formula's point, direction and curvature at the nose,
   where the two surfaces meet, and its point at the other end. Its knots start at the places where the formula changes; each
   stretch between two knots that misses a check is halved, and so is any more than four times as long as its
   neighbor, beside which the fit would ripple. That stops at the first set of knots that passes.
   With a limit of 200 poles, an airfoil takes 9 to 40 in most cases and up to about 150 where its
   curvature steps hard near the nose.

   **At a step the fit is not drawn to the formula,** beside which any fit of few poles ripples, but to
   a curve whose curvature goes evenly from one side's to the other's over the widest window that
   keeps it within half of the distance allowed
   ([curvature_steps.md §1](../algorithms/curvature_steps.md#1-two-curves-and-one-transition)). Where
   half is too little it takes nine tenths.

   **Next to the axes of a superellipse** (decided 2026-12-19, [OQ-DES-OML70](#open-questions); implemented for the Cobra, IP-OML-72,
   and for a section, IP-OML-77). The exponent $m$ on $y$ shapes the top and bottom, and $n$ on $z$ the two widest
   points, in the same way; this describes the top. The formula's curvature there is finite or reaches zero gradually for $m$ of 1/3 or less, 1/2, 1,
   2, and 3 or more, and the fit follows it to the axis. Otherwise the last stretch is a **cap**, a polynomial that meets the rest of the
   curve with the same position, direction and curvature. With $y$ the distance from the axis, or for a cusp $d$ the distance
   down from the tip:

   | $m$ | Formula's curvature on the axis | Cap | Its length |
   | --- | --- | --- | --- |
   | Between 1/3 and 1/2 | Zero, at a cusp | The second derivative of $y(d)$ rises from 0 in two straight lines; $y(0) = 0$ | 0.01 of the half-height |
   | Between 1/2 and 1 | Infinite, at a cusp | $y = c_1 d + c_2 d^2 + c_3 d^3$; the tip has an angle | The longest within 0.001 % of the size |
   | Between 1 and 2 | Infinite | $z = c_0 + c_2 y^2 + c_4 y^4$ | The longest within 0.001 % of the size |
   | Between 2 and 3 | Zero | The second derivative of $z(y)$ rises from 0 in two straight lines; $z(0)$ is the formula's | 0.01 of the half-width |

   The place where the two straight lines meet, and their height there, follow from the position and direction at the
   cap's two ends. Inside a cap the distance limit and the count of extrema hold; outside it every limit does. Where the largest curvature is
   infinite, the curvature is held within 1 % of the formula's own at each point instead. The report gives each cap's
   length. The knots beside an axis are crowded toward it, each piece at most some four times as long as the one before, without which the fit ripples.

   Rounding and smoothness bound the caps near three exponents, so that every exponent is built:

   - *Just above 2* the place where the two straight lines meet would run into the axis. It is held at 0.02 of the cap's length or more, leveling off there from an exponent of about
     2.08. The curvature on the axis is still exactly zero. The height there is up to $3.4 \times 10^{-7}$ of the half-width below the formula's, a sixtieth of the distance limit.
   - *Between 2.99 and 3* the two lines are nearly one, and rounding would decide where they meet. The place goes evenly to a third of the cap instead.
   - *Just above 1* the sides are so nearly straight that double precision does not hold their curvature to 1 % of its own value. An error in curvature is judged there over
     no less than $1.6 \times 10^{-4}$ rad divided by the distance from the axis, the angle through which a side turns that bows by the distance limit.

   *At a tip* the cap is also halved until it takes no more than half of the distance limit, which the fixed length of 0.01 alone does not ensure on a thin section.

   **How a section's quarter is fitted** ([`oml/superellipse_fit.py`](../../src/Fuselage/tools/oml/superellipse_fit.py)). Each piece between two knots is a quintic polynomial that has the
   formula's point, direction and curvature at both ends. Its parameter runs evenly along the length. A piece that misses a check is cut in two, at
   the geometric mean of its distances from the axis while it is more than three times as far at one end as at the other. Then the curvature's
   turns are counted, and if they are more or fewer than the formula's the whole is fitted again within a smaller share of the limits.
   Where the largest curvature is infinite, rises and falls are counted over the formula's own curvature there. A quarter takes 5 to 39 pieces over the exponents measured.

   The distance limit is in proportion to the section's larger dimension at a station, and to the body's diameter in a body of revolution where that is smaller.

   ![a superellipse with the exponent that shapes each axis point, the top for six values of m, and the curvature beside the axis for two of them with and without a cap](img/oml_approximated/superellipse_axis.svg)

   *A: which exponent shapes which part of the curve. B: the top for six values of $m$, with $n = 2$; red marks those that need a
   cap. C and D: curvature close to the axis for two of those, with $m = n$: the formula's and the cap's.*
5. **Verified, and reported.** The section is checked against the formula by dense sampling of
   distance and curvature when it is built, and the equivalence report (§6) lists it as
   approximated, with the errors achieved and, at each step in the formula's curvature, the step's
   size and the length the fit smooths it over, which is the length over which the fit's curvature
   differs from the formula's by more than a quarter of the step.
6. **Round trip.** The definition file and the export keep the superellipse as its formula's
   parameters, never as the approximation, so OpenVSP receives its native `SUPER_ELLIPSE`.

An airfoil in this class (§3.10) follows items 4 to 6 as written, its definition and export
keeping the airfoil's own parameters. It has no symmetry cell, and is fitted in s, where
x = s² along the chord, in which its formula has no singularity at the nose.

### 3.6 The spiral-transition rounded rectangle

**Implemented** (IP-OML-9, IP-OML-10, IP-OML-20). A cross-section type of this project's own,
for fuselages that need flat or flat-wrap sides with corners whose curvature is controlled, to
reduce flow separation in crossflow. A rounded rectangle's corner jumps from zero curvature on
the side to 1/R on the arc; this type ramps it.

**The decided profile.** Going around a corner, the curvature across the section is:

1. **zero** along the straight side;
2. **rising** through a transition of finite length, smoothly and **monotonically**, from zero
   to exactly 1/R;
3. **constant at 1/R** along a circular arc;
4. **falling** monotonically back to zero through a mirrored transition;
5. **zero** along the next straight side.

Curvature is continuous at every joint (G2), never exceeds 1/R, and never falls back within a
transition. A linear ramp is not required: any smooth monotone ramp of finite length meets the
need. A corner too shallow to leave room for an arc is the one exception to items 2 and 3: it has
no arc, and its transitions meet at a curvature below 1/R (see the corner's parameters, below).

**The corner's parameters** (decided 2026-12-02, [OQ-DES-OML7](#open-questions)). Each corner is
written as two lengths:

- the arc radius R (m), refused below the floor R_min that the flow allows;
- the transition length $L_t$ (m), each transition's path length along the section.

Each transition is one fixed curve, the same at every corner of every station that shares R and
$L_t$. It leaves the side with zero curvature, ends at curvature 1/R, and has path length $L_t$.
Its turn φ (rad) follows from its shape (below). The arc takes the rest of the corner's turn Θ (rad): it turns
Θ − 2φ, with length (Θ − 2φ)R. So the transitions' length stays the same as Θ changes between
the corners of a keystoned or skewed section and from station to station, and only the arcs change.

The setback T (m) is the distance from the corner's virtual vertex, where the lines of its two
sides meet, back along a side to where the transition starts. Here it is an output of Θ, not a
written value. Take a frame with x along the side from where the transition starts and y toward
the inside of the corner, and let the transition end at $(X, Y)$ (m). The arc's center is then at
$x = X - R\sin\phi$, a distance $Y + R\cos\phi$ from the side's line. It lies on the corner's
bisector, so the vertex is a further $(Y + R\cos\phi)\tan(\Theta/2)$ along the side:

$$
T(\Theta) = X - R\sin\phi + \left(Y + R\cos\phi\right)\tan\frac{\Theta}{2},
\qquad \Theta \ge 2\phi .
$$

A plain arc ($X = Y = \phi = 0$) gives $R\tan(\Theta/2)$, as it must. T is checked against the
setback limit T_max (m), set by how far the structure lets the corner reach into the flat side,
and a corner over it is refused, naming the corner, its T and T_max. T grows with Θ, so a
section's sharpest corner is the one that can fail the check. For example, the decided transition
at $L_t$ = 1.132 R (below) turns φ = 32.65° and ends at $X$ = 1.096 R, $Y$ = 0.210 R:

| Corner turn Θ | Setback T | Arc length | Transition length |
| --- | --- | --- | --- |
| 65.31° | 1.230 R | 0 | 1.132 R |
| 90° | 1.608 R | 0.431 R | 1.132 R |
| 120° | 2.378 R | 0.955 R | 1.132 R |

**A corner with no room for an arc.** Where Θ < 2φ, each transition keeps its length $L_t$ and
turns Θ/2. Its end curvature then falls below 1/R, and the two transitions meet on the bisector
with no arc between them. Such a corner is gentler than the written radius, never tighter, so the
floor R_min cannot be broken by it, and the transition length stays the same at every turn.

**The transition's form: a Pythagorean-hodograph quintic** (decided 2026-12-06,
[OQ-DES-OML14](#open-questions)). Each transition is a planar Pythagorean-hodograph (PH) quintic.
In the frame above, written as complex numbers, its derivative is $w(t)^2$, with $w$ a quadratic
whose Bernstein coefficients are $w_0$, $w_1$ and $w_2$ ($\mathrm{m}^{1/2}$). Its speed $\lvert w \rvert^2$
is then a polynomial, so its unit normal is rational and the lengthwise field (§3.3) is exact on it,
whatever the angle and curvature written; a cubic's unit normal is not rational, which is why the
cubic decided 2026-12-02 was replaced. The transition leaves the side along it with zero curvature
when $w_0$ and $w_1$ are real, reaches the arc's tangent when $w_2 = \rho\,e^{i\phi/2}$, and reaches
curvature exactly 1/R when

$$
w_1 = \frac{\rho^3}{4R\sin(\phi/2)}
$$

([oml_loft.md §3.3](../algorithms/oml_loft.md#33-a-transition-whose-unit-normal-is-rational)). Of
ρ, φ and $w_0$, the path length $L_t$ fixes one, and two remain free, as many as the cubic had. The
whole transition scales with R, so they are computed once per $L_t/R$ and tabulated. They give the
gentlest steepest ramp: the least peak dκ/ds along the transition for its length, with curvature
rising monotonically and never above 1/R (decided 2026-12-06, [OQ-DES-OML13](#open-questions);
measured in §3.8, "A spiral transition's shape"). φ is an output of the rule, and with it the arc's
length (Θ − 2φ)R and the turn 2φ below which a corner has no arc. A corner with no arc takes the
same objective with its turn fixed at Θ/2 and its end curvature free below 1/R.

**Exact in FreeCAD.** Every piece has an exact form: the sides are lines, the arcs are circles,
and each transition is a polynomial curve of degree 5. Over its speed, of degree 4, the transition
with its field is rational of degree 9. Transitions of this form with monotone curvature were found
at every transition length measured, 0.25 R to 2 R (2026-12-06), as the literature on PH quintic
spirals leads one to expect.

**Approximated in OpenVSP.** The export writes the section as a cubic `EDIT_CURVE` (§3.1). OpenVSP
needs no exactness, since its analysis tools use a discretized surface; only the FreeCAD solid
does. Its sides are exact there. No polynomial curve has constant nonzero curvature, so each arc is
approximated by cubic segments, with an error that falls quickly with their number: on a 90° arc
of radius R, measured 2026-11-29, one cubic varies in curvature by −2.1 % to +0.8 % of 1/R, two by
−0.14 % to +0.05 %, four by −0.01 % to +0.003 %, and eight by under 0.001 %. A quintic is not a
cubic either, so each transition is approximated the same way: at $L_t$ = 1.132 R, measured
2026-12-06 with cubics through the quintic's points and tangents at equal steps of its parameter,
two per transition are within 2.82 × 10⁻⁴ R and 0.81 % of 1/R in curvature, four within
2.1 × 10⁻⁵ R and 0.16 %. The equivalence report (§6) states the arcs and transitions as
approximated, with their curvature error. Writing the curve into OpenVSP without it moving needs
its symmetry flags (`AllSym`, `TBSym`, `RLSym`) off and segment boundaries at its fixed quarter
points; otherwise OpenVSP inserts points of its own and moves the curve, by up to 0.2 % of the
section width in the test.

**Lost on a round trip through OpenVSP.** The exported `EDIT_CURVE` evaluates to the same curve
in OpenVSP, but a plain `.vsp3` does not say it was this type: imported without a record of its
parameters, it comes back as a generic `EDIT_CURVE`. And editing it in OpenVSP is limited:
changing the section's width or height there scales its control points and stretches the corners,
and dragging a point can break the curvature continuity. The shape is therefore edited in the
definition file, and OpenVSP receives it for analysis.

**Split for OpenVSP** (decided 2026-12-06, [OQ-DES-OML13](#open-questions)). The export splits
each arc and each transition into the fewest cubics that meet [OQ-DES-OML3](#open-questions)'s
tolerance, the distance at the stations, 0.02 % of the body's size (§6), at equal steps of its own
parameter (IP-OML-16). A straight half side is one cubic, which holds it exactly. An arc's cubics
are the standard cubic arc, and the distance from each to the circle is found exactly, at the
extremes of a polynomial; a transition's are the cubic Hermite interpolant of its ends, and the
distance is taken both ways, each point's nearest distance found exactly as a polynomial's least
value and the farthest point along the piece found on a grid of 33 and refined by golden section.
On the 0.1 m test section, with its 10 mm corners, that is one cubic per transition, 7.7 × 10⁻⁶ m
from it, and one per arc. The tolerance bounds distance only: one cubic per transition departs
from its curvature by 2.04 % of 1/R, where the interim two per transition held 0.80 %.

### 3.7 The mathematics of the loft

**Implemented** (IP-OML-11). The derivations are in [oml_loft.md](../algorithms/oml_loft.md); this
section states the results the construction relies on, in the order the construction uses them.
Lengths are in m and curvature in m⁻¹, as there.

**A lofted surface joins points of equal parameter.** A surface skinned through cross-sections
$\mathbf{C}_i(v)$, with lengthwise Hermite data at each (tangent fields $\mathbf{D}_i(v)$ and, for
curvature continuity, second-derivative fields $\mathbf{E}_i(v)$), has every section between two
cross-sections of the form

$$
\mathbf{S}(u, \cdot) = \sum_k \alpha_k(u)\,\mathbf{F}_k(\cdot),
\qquad \mathbf{F}_k \in \{\mathbf{C}_e, \mathbf{D}_e, \mathbf{E}_e\},
$$

a combination, with coefficients depending only on the lengthwise parameter $u$, of curves
evaluated at the **same** section parameter $v$. Which point of one cross-section is joined to
which point of the next is therefore set by how each cross-section is parameterized, not by its
shape ([oml_loft.md §1.1](../algorithms/oml_loft.md#11-a-skinned-surfaces-sections-are-linear-combinations-of-the-cross-sections)).
OpenVSP's loft and any tensor-product B-spline surface share this property.

**Mismatched parameterizations add curvature.** For the simplest such section, a blend
$\mathbf{B} = (1 - w)\mathbf{A} + w\mathbf{K}$ of two curves whose parameter speeds are $a$ and
$b$ and whose tangents at equal parameter differ by an angle $\varphi$, the curvature is

$$
\kappa_B = \frac{\Big\lvert G + w(1-w)\,(a\,b' - b\,a')\sin\varphi \Big\rvert}
 {\big\lvert (1 - w)\,a\,\hat{\mathbf{T}}_A + w\,b\,\hat{\mathbf{T}}_K \big\rvert^{3}},
$$

where $G$ is built from the two curves' own curvatures and the second term from their
parameterizations alone ([oml_loft.md §2.1](../algorithms/oml_loft.md#21-a-blend-of-two-curves)).
That second term is curvature neither cross-section contains. It needs both misaligned tangents
and speeds changing at different rates, and it peaks midway between cross-sections. Where one
curve's speed steps at a joint, the section has a sharp edge of angle $\gamma$ with

$$
\sin\gamma = \frac{w(1-w)\,a\,(b_+ - b_-)\,\lvert\sin\varphi\rvert}
 {\lvert \mathbf{B}'_- \rvert\,\lvert \mathbf{B}'_+ \rvert}.
$$

This accounts for the §1.1 ridge's measured form, where an evenly parameterized circle is joined
to a rounded rectangle whose corner-to-side junction is packed into a few spans: the ridge runs
along the junction's parameter line, vanishes at both cross-sections and is largest between them,
as the $w(1-w)$ factor requires. Measured 2026-11-30, OpenVSP's 100 mm rounded rectangle runs at
1.045 of its mean parameter speed on its sides and 0.82 to 0.84 on its corners, changing sharply at
the junctions, while the 85 mm circle varies smoothly within 0.978 to 1.054
(§3.8): the speed change and the misaligned tangent the formula
needs are both present at the ridge. In a worked
example, a 50 mm circle blended with a 100 mm rounded rectangle of 10 mm corners stays below the
corner's curvature at every blend weight when the rectangle's speed is constant, and has a sharp
edge (7.03° at the midway weight) when each of its segments is given an equal share of the
parameter. With constant speeds and aligned tangents the blend never exceeds the sharper
cross-section:

$$
\kappa_B \le \kappa_{\max}\,\frac{(1-w)\,a^2 + w\,b^2}{\big((1-w)\,a + w\,b\big)^2 \cos^2(\varphi/2)},
$$

whose factor is 1 for $a = b$ and $\varphi = 0$.

**What the exact construction must therefore do.** Four things, each derived in the algorithm
document:

1. **Build arcs exactly.** A circular arc is a rational quadratic, exact for weights
   $(1, \cos(\theta/2), 1)$ on a turn $\theta$. Its speed cannot be constant (a quarter circle's
   varies by a factor of 0.854 from end to middle)
   ([oml_loft.md §3.1](../algorithms/oml_loft.md#31-a-circular-arc-as-a-rational-quadratic)).
2. **Make each station's speed continuous at its joints.** Each corner keeps its own form, and each
   half side is composed with a monotone polynomial whose end slopes bring it to the corner's speed
   at a corner joint and to the geometric mean of the two half sides' speeds at a side midpoint.
   That keeps it exact, since a rational curve composed with a polynomial is rational, and keeps
   the corners, where the controls' field changes, at their own degree
   ([oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints)).
   With every station's speed continuous, $b_+ = b_-$ at every joint and no blend gets an edge.
3. **Put corresponding features at equal parameter.** The two stations of a span are divided into
   the same pieces, each given the same parameter interval on both, and a circle into arcs in its
   neighbor's proportions, so that $\varphi$ stays small wherever curvature changes and no piece
   has zero length
   ([oml_loft.md §4.1](../algorithms/oml_loft.md#41-common-degree-common-knots-corresponding-features)).
   This is the mathematical form of the decided loft (§3.3).
4. **Blend the two stations' pieces exactly.** Within a span, each piece's patch is the span's
   lengthwise Hermite combination of the two stations' pieces and their derivative fields, written
   over the product of the two stations' weights so that every section is exactly that
   combination ([oml_loft.md §4.2](../algorithms/oml_loft.md#42-the-surface-through-compatible-cross-sections)).
   One span is built at a time, since a station is parameterized differently in each of its spans.

**Mirror planes.** A section meeting a mirror plane with unit normal $\mathbf{n}$ is continued by
its reflection $\mathbf{M} = \mathbf{I} - 2\mathbf{n}\mathbf{n}^{\mathsf{T}}$ with continuous
tangent if and only if its tangent there is along $\mathbf{n}$, and then its curvature is
continuous too, with no further condition (§3.2). For a B-spline section this is a linear
condition on its first two control points, $\mathbf{P}_1 - \mathbf{P}_0 \parallel \mathbf{n}$
([oml_loft.md §5.1](../algorithms/oml_loft.md#51-meeting-a-mirror-plane-square)).

**The bound that matters downstream.** The cowl's wall of thickness $\eta$ is an inward offset of
this surface, which exists only where every section's convex curvature is below $1/\eta$, 1667 m⁻¹
for the 0.6 mm wall. A sharp edge violates that at every thickness, and a ridge like §1.1's or §1.2's
violates it wherever its radius falls below $\eta$.

### 3.8 Why the loft is laid out this way: what was measured

The construction of §3.3 rests on the measurements below, made for
[OQ-DES-OML2](#open-questions) and [OQ-DES-OML11](#open-questions), both decided 2026-12-05, and
the spiral corner's, made for [OQ-DES-OML13](#open-questions) and [OQ-DES-OML14](#open-questions),
decided 2026-12-06, and for [OQ-DES-OML17](#open-questions) and [OQ-DES-OML18](#open-questions),
decided 2026-12-07. Lengths are in mm
at `U` = 1, except on the spiral corner, whose geometry scales with its arc radius R and is given in
units of it (§2.5). Each was measured on the defining formula evaluated exactly. The constructions
that decided OQ-DES-OML2, OML11 and OML14 were also built in FreeCAD as exact patches and measured
there; the transition's shape (OQ-DES-OML13), the spread across a spiral corner (OQ-DES-OML17)
and the connection of a spiral corner to its neighbor (OQ-DES-OML18) were measured on their
formulas only. Every table is reproduced by a script
in [oml_station_study/](../../src/Fuselage/tools/oml_station_study/), with its data under
[doc/data/](../data/).

**The nose's ridge is an edge.** OpenVSP's surface on today's nose, from its 85 mm circle to its
100 mm square with 10 mm corners, reads 2.5 mm⁻¹ (a radius of 0.4 mm, against the 0.6 mm wall)
near the square's corner junctions (§1.1). OpenVSP spreads $v$ evenly around the circle and gives
each quarter of the square two fifths per half side and a fifth to the corner. Sampled at 4,001
points, its square runs at 1.045 of its mean parameter speed on the sides and 0.82 to 0.84 on the
corners, changing between $t$ = 0.32 and 0.40, while its circle varies smoothly within 0.978 to
1.054. So at the corner's start the square's speed drops to 0.79 of the side's while the circle's
tangent points 36° away.
Joined exactly, OpenVSP's own two curves give every section an edge there (2.1° at mid-span), and
inside every piece no section bends tighter than 0.098 mm⁻¹. Sampled ever more densely around one
section, OpenVSP's surface peaks at the junction at 0.35, 1.05 and 1.53 mm⁻¹ for 4,000, 16,000 and
64,000 samples while the tangent's turn across it stays near 2°: an edge squeezed into a fraction
of a millimeter, not a section bent into a short arc. Setting the controls to zero left it.
Writing the circles as rounded rectangles of corner radius half their width changed it by 2 %, since
OpenVSP gives such a rectangle's zero-length sides no share of $v$. Data:
[oml2_vsp_nose_edge.csv](../data/oml2_vsp_nose_edge.csv),
[oml2_circle_as_rounded_rectangle.csv](../data/oml2_circle_as_rounded_rectangle.csv).

**Matched pieces remove it on parallel sides only.** Joining matched pieces, each spread as its
exact form spreads it, removes the nose's edge (no section beyond the corner's 0.1 mm⁻¹), but
leaves one wherever the stations' sides are not parallel: 1.6° from the 100 mm square to a
100 × 80 mm keystone 0.4, 3.5° to keystone 0.3, and the keystone's whole 26.6° side tilt from the
nose's circle with zero-length sides. A straight ruled loft has the same edges, since with angle
and curvature zero its sections are the same family. The pieces' shares of $v$ cannot remove it:
they scale both stations' speeds alike and cancel, and four share rules gave the same edge to
10⁻⁴°. Spreading $v$ evenly by length within pieces, which FreeCAD cannot build exactly between
arcs of different turn, overshot more (+6.0 % against +4.3 % at keystone 0.3). Data:
[oml2_joining_curvature.csv](../data/oml2_joining_curvature.csv).

**Speed made continuous at the joints removes it.** Reparameterizing each piece by a cubic so
that each station's speed is continuous at its joints removed the edge from every ruled loft
measured; built in FreeCAD as exact patches, the normal from FreeCAD's own derivatives is
continuous across every seam to 2 × 10⁻¹³° where the plain matched pieces turn 3.4°. Overshoot
between rounded rectangles stayed close (+1.7 % and +4.8 % against +1.1 % and +4.3 %). Under a
nonzero angle the edge is reduced, not removed (5.4° to 3.8° at keystone 0.3 with 10°).

**A circle needs pieces of length.** With its sides of zero length, a circle's corners must slow
to zero speed at their ends, and the curvature grows without bound toward it: as $1/s$ on the
square and about $1/s^2$ on the keystones, $s$ the fraction of the span from the circle. Given arc
sides of a fixed turn it is bounded, but no one turn serves: the best ranged from 10° to 37.5° over
the rectangles measured, and 35° overshot by up to 199 % on a square with 40 mm corners; below
about 5° the cubic would run backward. Turned in the neighbor's proportions, the circle's arcs gave
no overshoot and no edge on any of twelve rectangle proportions from the nose's 85 mm circle,
largest +0.12 % at keystone 0.3, with end slopes 0.99 to 1.10. From a 60 mm circle, +3.0 % to the
square and +6.6 % to the keystone remain, against +2.2 % and +5.8 % for the same pieces without the
cubics: that comes from blending curves of different sizes, and stays far from the wall. Today's
nose span with its controls has no edge and bends no tighter than its 10 mm corners. Data:
[oml2_circle_joint_speed.csv](../data/oml2_circle_joint_speed.csv),
[oml2_nose_arc_sides.csv](../data/oml2_nose_arc_sides.csv),
[oml2_arc_angle_rule.csv](../data/oml2_arc_angle_rule.csv).

#### The slew

**The slew is built about the section's outward normal, with OpenVSP's signs** (decided
2026-12-16, [OQ-DES-OML20](#open-questions)). At each point $P$ of a station's section the slew
φ turns the first derivative $\mathbf{D}$, and the second derivative $\mathbf{E}$ with it, about
the outward normal $\hat{\mathbf{n}}$ at $P$:

$$
\mathbf{D} = \ell S\,\big(\cos\theta\,(\cos\varphi\,\hat{\mathbf{x}} + \sin\varphi\,\hat{\mathbf{t}})
+ \sin\theta\,\hat{\mathbf{n}}\big),
$$

where $\hat{\mathbf{x}}$ is the unit vector along the body axis, $\hat{\mathbf{t}}$ the unit
vector along the section's outline at $P$ in the direction the section parameter increases (on the
right side, −z), θ the angle, $S$ the strength and $\ell$ the station's length scale (m). φ is a
function around the section, spread from the four sides' values as the other controls are (§2.4,
step 3), and entered negated on the bottom and left, so equal right and left values turn both sides
toward the bottom.

![the slew turns each lofting line about the section's outward normal](img/oml_slew/frame.svg)

The figure shows two 100 mm squares, stations 1 and 2, in the planes x = 0 and x = 100 mm. At the
point $P$ on station 1's right side it shows $\hat{\mathbf{n}}$ (+y), $\hat{\mathbf{t}}$ (−z), and
the direction the lofting line leaves $P$ in, along x without a slew and turned 20° toward
$\hat{\mathbf{t}}$ with one.

It is exact: $\hat{\mathbf{t}}$ is $\hat{\mathbf{n}}$ turned a quarter turn, a ratio of polynomials
of the same degree on every line, arc and spiral transition, so it adds no degree to a patch. What
it does, measured on 100 mm spans ([oml20_slew.csv](../data/oml20_slew.csv)):

- the station does not move or tilt, and every lofting line still starts at its point;
- each line slides along the outline and back, by up to 2.5 mm at a fifth of the span for 10°;
- where the outline is straight the surface is unchanged, its points re-spaced, so side panels stay
  flat wraps (§3.4 item 6);
- where the outline curves with radius $R$ the surface moves outward by about $\delta^2/(2R)$ for a
  slide δ: 0.32 mm at 10° on 10 mm corners, 0.065 mm on a 100 mm circle;
- at a joint between a straight side and a round corner, a crease is left along the body between the stations, 18.9°
  at 10° on 10 mm corners (measured 2026-12-19). Whether it is removed is [OQ-DES-OML93](#open-questions);
- with θ ≠ 0 the surface leaves the station at θ′ from x, $\tan\theta' = \tan\theta/\cos\varphi$:
  10.15° for θ = φ = 10°.

![a slew's effect on the span between two 100 mm squares](img/oml_slew/curves.svg)

Left: the right side seen from +y, its lofting lines without a slew (gray) and with 20° at both
stations (red). Right: the section by x = 20 mm near the bottom right corner without the slew
(dashed) and with it (red), and the top right corner's, mirrored in z = 0 onto it (purple): a slew
on the right side breaks the symmetry about z = 0, which is why a mirror plane there allows none
(§3.2).

Built by IP-OML-60 in [`oml/loft.py`](../../src/Fuselage/tools/oml/loft.py). The derivative's part
along $\hat{\mathbf{t}}$ is spread around the section like its parts along the axis and the normal,
each by the corner's quintic. Along the middle of each side the surface is OpenVSP's, to
3 × 10⁻¹⁷ m on six bodies with a different slew on every side. Three places follow from rules
already decided:

- **A point station.** Each of a quarter's two sides adds $\ell S\cos\theta\sin\varphi\,p$ along the
  circle at that side's middle, with $p$ the circle's component toward that side, so the part
  across the body stays one linear map of $\mathbf{p}$ within the quarter, as item 10's ellipse is.
- **A square corner.** Both sides take the one derivative whose parts along their normals are each
  side's own (oml_loft.md §4.5), which fixes the part along each side, so a slew does not slide the
  corner. It lowers the side's speed along the body by $\cos\varphi$, which the sides the corner
  joins then share.
- **An end cap** rises from the station's field, the slew with it (item 12).

A section's way around counts in item 7: the same entered value on all four sides turns the right
and top one way and the bottom and left the other, so two circles with it in one span are
circles whose sides differ. Entered negated on the bottom and left, it is one turn all the way
around.

#### Stations inside a body

A body has stations between spans, and three cases arise there that a single span cannot show. Each
was built in FreeCAD as exact patches, sewn, and measured. **The trapezoid** below is OpenVSP's
rounded rectangle with keystone 0.3: OpenVSP's keystone $k$ sets the top edge to $2kw$ and the
bottom to $2(1-k)w$ for a section of width $w$, so with $w$ = 100 mm its top is 60 mm and its bottom
140 mm, 80 mm tall with 10 mm corners. It was chosen because its sides slant, so its joints do not
fall at a square's angles. Next to the 100 mm square a circle's quarters are divided 37.6°, 14.8°,
37.6°; next to the trapezoid they differ around the circle.

![an 85 mm circle divided in the proportions of the 100 mm square and of the trapezoid, corresponding joints joined, each arc's turn labeled](img/oml_stations/layouts.svg)

**A station between two spans.** Today's nose span, from its 85 mm circle at $x$ = 6 mm (today's
controls) to its 100 mm square at $x$ = 50 mm, continued to the trapezoid at $x$ = 100 mm, built as
24 patches each matching the span's formula to 10⁻¹⁶ m. The square's cubics differ in its two
spans (end slopes 0.95 to 1.05 against 0.82 to 1.22), so at equal $v$ its two faces are 0.6 mm and
2.4° apart. Compared at one point, at 21 points on each of its 12 pieces and under four settings of
its controls (none, angle 10°, curvature 0.5, both), the faces agree to rounding: gap at most
1.2 × 10⁻¹⁶ m, first and second derivatives across it within 1.5 × 10⁻¹⁵ and 6.3 × 10⁻¹⁵ of the
first's length, normals within 3.4 × 10⁻¹³°. Sewn at 10⁻⁷ mm, the 24 faces make a valid shell of 60
edges, the 24 at its ends free. The edges inside the spans (up to 3.1° with the square's angle at
10°) are those the controls leave beside sides that are not parallel, and with no controls every
seam is continuous. Data: [oml2_two_spans.csv](../data/oml2_two_spans.csv).

![orthographic views of the circle-square-trapezoid body, hidden lines removed, every piece seam drawn](img/oml_stations/two_spans_ortho.png)

![the circle-square-trapezoid body rendered, the first span blue and the second sand, neighboring pieces in alternating tones](img/oml_stations/two_spans_render.png)

The drawings show the square's controls at 10° and 0.5. Every line is a face edge: the piece seams
along the body, the square's curve where the spans meet, and the two open ends. The square has the
same 12 joints on both sides, so the seams of its two spans meet on it.

**A circle between two spans.** A 100 mm square at $x$ = 0, an 85 mm circle at 50 mm and the
trapezoid at 100 mm. The circle is divided as the square on its first side and as the trapezoid on
its second, so only its 4 quarter points are joints on both, and it carries 20 joints in all.

![the 85 mm circle between the square and the trapezoid: its joints facing each side, four in common](img/oml_stations/circle_two_sides.svg)

At equal $v$ its two faces are 9.3 mm and 12.6° apart. Compared at one point under the same four
settings of the circle's controls, they agree to rounding (gap 6 × 10⁻¹⁷ m, derivatives within
2.3 × 10⁻¹⁵ and 1.2 × 10⁻¹⁴, normals within 2.3 × 10⁻¹²°), and no seam inside either span has an
edge. Sewn at 10⁻⁷ mm without splitting anything first, the faces make a valid shell of 68 edges:
the circle's 20 arcs between joints are each shared, the sewing having split the faces' edges at
the other side's joints itself. Data:
[oml2_circle_between_spans.csv](../data/oml2_circle_between_spans.csv).

![orthographic views of the square-circle-trapezoid body, hidden lines removed, every piece seam drawn](img/oml_stations/circle_between_ortho.png)

![the square-circle-trapezoid body rendered, the first span blue and the second sand](img/oml_stations/circle_between_render.png)

Most seams of one span end on the circle where none of the other's continues them; only the 4 at
the quarter points cross it.

**A span between two circles.** Today's nose has circles of 60 mm and 85 mm. Joined by a ruled
loft, every section should be the circle between them. They were placed 50 mm apart, against about
4 mm on today's nose; the spacing changes the span's length, not its section at a given fraction
along it. The first two rows follow §3.3's rule; the last three break it on purpose, to show what
the rule prevents.

| 60 mm circle divided as | 85 mm circle divided as | Departure from the circle between | Overshoot |
| --- | --- | --- | --- |
| 100 mm square | 100 mm square | 3 × 10⁻¹⁴ mm | none |
| trapezoid | trapezoid | 3 × 10⁻¹⁴ mm | none |
| 100 mm square | trapezoid (rule broken) | 0.22 mm | +9.6 % |
| trapezoid | 100 mm square (rule broken) | 0.22 mm | +9.5 % |
| square with 40 mm corners | 100 × 40 mm (rule broken) | 2.6 mm | +232 % |

![three 60 to 85 mm circle spans: divided alike under the rule, and two with the rule broken, as the square and the trapezoid and as the two extreme layouts; end and top views](img/oml_stations/circle_spans_ortho.png)

![the same three circle spans rendered, pieces in alternating tones](img/oml_stations/circle_spans_render.png)

In the end view each seam runs from a joint on the 60 mm circle to the joint of the same number on
the 85 mm circle. Divided alike, every seam runs straight outward and every section is a circle.
With the rule broken, the seams lean, because they join points at different angles; in the extreme
pair they lean far, and the top view shows them curving along the span.

![departure from the circle around the section halfway along the span, for the two spans with the rule broken, against zero for circles divided alike](img/oml_stations/circle_span_departure.svg)

The chart is the section halfway along the span: it departs inward between the quarter points,
where the joints differ, and not at all at them. Its largest departures are 0.215 mm and 2.562 mm;
a finer search along the span finds the largest near $s$ = 0.45, about 1 % more. Data:
[oml2_span_between_circles.csv](../data/oml2_span_between_circles.csv).

**Symmetry.** Sections at a quarter, half and three quarters of each span were mapped by the
left/right mirror, the top/bottom mirror and a quarter turn about the axis, and the largest
distance of a mapped section from the section itself recorded. About 10⁻¹⁴ mm is rounding; about
2 × 10⁻⁵ mm is the sampling's own resolution.

| Span | Symmetries the stations share | Left/right | Top/bottom | Quarter turn |
| --- | --- | --- | --- | --- |
| circles, both divided as the square | all | kept | kept | kept |
| circles, both divided as the trapezoid | all | kept | kept | kept |
| nose circle (divided as the square) to the square | both mirrors, quarter turn | kept | kept | kept |
| square to trapezoid | left/right | kept | — | — |
| circle (divided as the trapezoid) to the trapezoid | left/right | kept | — | — |
| circles, square's layout / trapezoid's (rule broken) | all | kept | 0.15 mm | 0.15 mm |
| circles, 40 mm-corner square's / 100 × 40's (rule broken) | all | kept | kept | 1.6 mm |

Under the rule every span keeps what its stations share. A circle's layout has only its neighbor's
symmetries, and a span between two circles keeps only what both layouts have, so with the rule
broken it loses symmetry both circles have. That the rule holds for every pair of stations, beyond
those measured, follows from how a loft joins equal $v$ (a symmetry of both stations is kept
exactly when it moves $v$ alike on both) and is derived, not measured. Data:
[oml2_span_symmetry.csv](../data/oml2_span_symmetry.csv).

The drawings are made from the same bodies by
[draw_oml_stations.py](../../src/Fuselage/tools/draw_oml_stations.py): the diagrams and the chart
from the geometry, the line views by TechDraw from the sewn FreeCAD shell with hidden lines removed
and every face edge shown, and the renders by VTK from a tessellation of the same shell
([oml_station_figures.py](../../src/Fuselage/freecad/oml_station_figures.py)).

#### Corners left in their own form

The measurements above reparameterized every piece, corners included, by a cubic. That multiplies
the corner arc's degree by three, and with it the controls' field across the corner: a quintic
spread then needs degree 27, over FreeCAD's limit of 25 (measured: 25 accepted, 26 refused with
`Geom_BSplineSurface: invalid degree`, FreeCAD 1.1.3). The decided layout leaves the corners in their
own form and reparameterizes only the half sides (§3.3 item 4). It was built in FreeCAD 1.1.3 by
[corner_fixed.py](../../src/Fuselage/tools/oml_station_study/corner_fixed.py), in one symmetry cell
cut exactly by Bézier subdivision where the mirror planes cross, mirrored and sewn, beside the
every-piece layout.

| Case | Corners in own form: degree | Every piece reshaped: degree | Largest section curvature, own form against every piece (mm⁻¹) |
| --- | --- | --- | --- |
| Tail, today's controls | 9 (built) | 27, not buildable | 0.2288 against 0.2210 |
| Tail, flat controls | 6 | 12 | 0.1000 against 0.1295 |
| Nose, stations 1 to 4 | 12 (built) | 12 (built) | 0.1000 against 0.1000 |
| Square to keystone 0.3, 10° | 4 | 12 | 0.1183 against 0.1189 |

Both built shells sewed valid, with free edges only at their two end stations. Each patch lay within
1e-16 m of the span's defining formula evaluated point by point, and the largest turn across any
seam was 2e-12° on the tail and 4e-13° on the nose. Across the nose's two inner stations the first
and second derivatives matched to 1e-14, and the span between its circles was round to 5e-17 m.
The every-piece layout slows the tail's corners to an end slope of 0.50, which is where its 29.5 %
overshoot with flat controls comes from; leaving the corners alone, station 2 instead needed a
slope of 4.05 on its 5 mm bottom half side, met by a polynomial of degree 6. On the ruled lofts
from a circle to 14 rectangle proportions, the own-form layout's slopes were 0.82 to 1.10, no joint
turned more than 2e-6° (the rounding of the end tangents), and it overshot no more than the
every-piece layout to within 0.03 %, and less from a 60 mm circle (+2.25 % against +2.95 % to the
square, +5.80 % against +6.58 % to keystone 0.3). The edge a rounded rectangle's angle leaves beside
sides not parallel to its own stays: 3.74° against 3.68°. Data:
[oml2_corner_fixed_bodies.csv](../data/oml2_corner_fixed_bodies.csv),
[oml2_corner_fixed_proportions.csv](../data/oml2_corner_fixed_proportions.csv).

#### The controls' spread across a corner

Where a corner's two sides carry different controls, the sections near it bend tighter than the
stations. Today's tail span from station 1 to station 2 was built with station 2's corners spread
by three rules, and its sections' largest curvature measured from exact derivatives of the patches.
The stations' own is 0.1 mm⁻¹.

| Spread $g$ | Patch degree | Top-right corner (mm⁻¹) | Bottom-right corner (mm⁻¹) |
| --- | --- | --- | --- |
| linear | 5 | 0.1004 | 0.1000 |
| cubic smoothstep | 7 | 0.3876 | 0.1885 |
| quintic smoothstep | 9 | 0.2289 | 0.1349 |

With flat controls no section exceeds 0.1000 mm⁻¹, so the peaks come from the field. The bend is
almost all along the body. Across the top-right corner the strength changes from 3 at −12.5° to
0.75 at 0°, so the surface leaves the corner's two ends at different rates; mid-span ($s$ = 0.665)
the section rises 12.91 mm along the body across 19.2 mm of its projected length, while its
projection on the station plane bends at only 0.015 to 0.024 mm⁻¹. The section's run along the body
follows $g$, so it bends with $g''$.

The cubic bends more than the quintic for two reasons, both about where its bend falls. Its $g''$
is largest (6) at the corner's ends, where the section's projection moves slowest in $v$ (0.737 of
its mean), so its bend along the body reaches 0.3873 mm⁻¹ per unit of projected length; the
quintic's $g''$ is zero at the ends and peaks a sixth of the way in, where the section moves
faster, reaching 0.2656. And at the cubic's peak the section is level, so all of that bend is
curvature, while at the quintic's it already leans 0.27 to 0.42 mm along the body per mm across,
which curvature discounts, bringing its peak to 0.2289. The cubic's peak at the corner's ends is
also a step in curvature, since the half side beyond does not bend along the body. On a plain
curve $y = A\,g(x/L)$ the cubic's largest curvature is $6A/L^2$ at every rise, while the quintic's
falls behind as the rise grows: 0.572 against 0.600 (in units of $1/L$) at $A/L$ = 0.1, 4.108
against 6.000 at 1.0. Today's tail rises at about 0.7. The linear spread does not bend along the body
at all, at the cost of a crease (a step in slope) at the corner's ends, which was not measured.

#### A spiral corner's inner joints

A spiral corner's transitions, left in their own form, trace an edge from each inner joint between
stations wherever the two stations' ratios of parameter speed across it differ. Reweighting the
transition (§3.3 item 8) was checked on one inner joint on 2026-12-06 by
[spiral_joint.py](../../src/Fuselage/tools/oml_station_study/spiral_joint.py), in units of the
first station's arc radius R. That station is a PH quintic transition of length 1.132 R and its
arc. The other station, one R along the body, is an arc of radius 1.5 R turned 10° and cut at
30 % of its turn, so the stations' speed ratios across the joint differ. The span is the cubic
Hermite loft with a different angle and strength at each station, once with the controls constant
and once with the quintic spread across the transition.

| Measure | Own form | Reweighted ($\mu$ = 6.06) |
| --- | --- | --- |
| Edge: largest angle between the surface's derivatives in $v$ either side of the joint, at three positions along the span | 2.263° | 8.5 × 10⁻⁷° |
| Reweighted transition against the original, curve and field | — | 8 × 10⁻¹⁶ R |
| Patch beside the arc, built in FreeCAD 1.1.3 as one rational Bézier surface | — | 3 × 11 (constant controls), 3 × 16 (spread); valid faces within 6 × 10⁻¹⁶ R of the defining formula |

The test's μ is large because its cut was chosen to differ; cut instead in proportion to the first
station's pieces, the same stations need μ = 1.04. Its weights then span a factor of $\mu^9$, about 10⁷ at μ = 6.06,
which FreeCAD evaluated without loss. Between two spiral corners nothing was built; degree 18 is
derived.

#### A spiral transition's shape

The transition's rule (§3.6) was chosen on measurements made 2026-12-06 by
[spiral_transition.py](../../src/Fuselage/tools/oml_station_study/spiral_transition.py) and
[spiral_transition_rules.py](../../src/Fuselage/tools/oml_station_study/spiral_transition_rules.py),
in units of the arc radius R, at seven transition lengths from 0.25 R to 2 R. Each searched a
curve family's free numbers by multistart Nelder–Mead with monotone curvature enforced, and read
dκ/ds on 40 001 samples. A peak dκ/ds is given over a linear ramp's $1/(R L_t)$, the least any
monotone ramp from 0 to 1/R over $L_t$ can have; a total $\int (\mathrm{d}\kappa/\mathrm{d}s)^2\,
\mathrm{d}s$ over a linear ramp's $1/(R^2 L_t)$, likewise the least.

**The least peak, by curve family.**

| $L_t/R$ | Cubic (replaced) | PH quintic | PH septic |
| --- | --- | --- | --- |
| 0.25 | 1.0065 | 1.0022 | 1.0001 |
| 0.5 | 1.0267 | 1.0090 | 1.0002 |
| 0.75 | 1.0624 | 1.0205 | 1.0002 |
| 1.0 | 1.1168 | 1.0370 | 1.0005 |
| 1.132 | 1.1544 | 1.0479 | 1.0006 |
| 1.5 | 1.2967 | 1.0869 | 1.0008 |
| 2.0 | 1.5769 | 1.1633 | 1.0010 |

The quintic, with as many free numbers as the cubic it replaced, cuts the cubic's excess over a
linear ramp by two thirds or more at every length; the septic, declined under
[OQ-DES-OML14](#open-questions) for its degree, comes within 0.1 %. Up to 1.132 R the three turn
within 0.31° of each other; beyond that the cubic cannot reach the gentler shapes and turns less,
52.8° against the quintic's 57.7° at 2 R.

**The least peak against the least total.** Each rule's quintic, scored under both measures:

| $L_t/R$ | Least peak: peak | Least peak: total | Least total: peak | Least total: total |
| --- | --- | --- | --- | --- |
| 0.25 | 1.0022 | 1.0000 | 1.0037 | 1.0000 |
| 0.5 | 1.0090 | 1.0001 | 1.0147 | 1.0000 |
| 0.75 | 1.0205 | 1.0004 | 1.0332 | 1.0002 |
| 1.0 | 1.0370 | 1.0012 | 1.0591 | 1.0007 |
| 1.132 | 1.0479 | 1.0019 | 1.0757 | 1.0012 |
| 1.5 | 1.0869 | 1.0056 | 1.1320 | 1.0038 |
| 2.0 | 1.1633 | 1.0164 | 1.2281 | 1.0125 |

Both come close to a linear ramp's total, so the decided rule gives up at most 0.4 % on that
measure, while minimizing the total instead would steepen the peak by up to 6.5 points. The two
turn within 1.12° of each other.

**A written turn.** With the turn fixed at a multiple of the decided rule's φ, and the one free
number left chosen for the least peak:

| $L_t/R$ | 0.9 φ | 0.95 φ | φ | 1.05 φ | 1.1 φ |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 1.1918 | 1.0918 | 1.0022 | 1.0874 | 1.1790 |
| 0.5 | 1.1942 | 1.0947 | 1.0090 | 1.0847 | 1.1755 |
| 1.0 | 1.2057 | 1.1088 | 1.0370 | 1.0793 | 1.1596 |
| 1.132 | 1.2108 | 1.1148 | 1.0479 | 1.0843 | 1.1552 |
| 2.0 | 1.2848 | 1.1976 | 1.1633 | 1.1819 | 1.2406 |

The peak rises roughly in proportion to the turn's offset, not with its square: the least peak is a
corner of the objective, not a smooth minimum. At 0.8 φ and 1.2 φ it is 1.33 to 2.39. Each 1 % of
turn moves the arc's length by only 0.02 φR. A monotone transition exists up to 1.81 φ to 1.90 φ
at 1.132 R and below, 1.66 φ at 1.5 R and 1.49 φ at 2 R, and at every smaller turn scanned, down to
0.01 φ.

**A corner with no arc.** Its transitions each turn τ, half the corner's turn, with the end
curvature free. Since κ(0) = 0 and dκ/ds ≤ M bound the turn over $L_t$ by $M L_t^2/2$, no such
transition has a peak below $2\tau/L_t^2$. At τ from 0.25 φ to 0.9 φ, the quintic's least peak is
within 0.01 % to 6.0 % of that bound, the most at 2 R and 0.9 φ. A monotone transition was found in
every case, ending at 0.81 to 0.90 of 1/R at 0.9 φ, never above it.

**Held by cubics for OpenVSP.** Each cubic passes through the quintic's points and tangents at equal
steps of its parameter. At 1.132 R two per transition are within 2.82 × 10⁻⁴ R and 0.81 % of 1/R in
curvature, four within 2.1 × 10⁻⁵ R and 0.16 %. The error grows with the length: at 2 R two reach
2.7 % of 1/R and four 0.53 %.

Data: [oml14_spiral_transition_shapes.csv](../data/oml14_spiral_transition_shapes.csv),
[oml14_spiral_transition_vsp_cubics.csv](../data/oml14_spiral_transition_vsp_cubics.csv),
[oml13_spiral_transition_rules.csv](../data/oml13_spiral_transition_rules.csv),
[oml13_spiral_transition_written_turn.csv](../data/oml13_spiral_transition_written_turn.csv) and
[oml13_spiral_transition_no_arc.csv](../data/oml13_spiral_transition_no_arc.csv).

#### The spread across a spiral corner

How ψ runs across a spiral corner (§3.3) was chosen on a measurement made 2026-12-06 by
[spiral_spread.py](../../src/Fuselage/tools/oml_station_study/spiral_spread.py), in units of the
arc radius R. The corner turns 90° with the decided transition at $L_t$ = 1.132 R, so its arc turns
24.7° over 0.43 R of the corner's 2.69 R. Two stations with that section were joined along the body
by the cubic Hermite span with the field $L(A\,\mathbf{e}_x + N\,\mathbf{n})$, where
$A = S\cos\theta$, $N = S\sin\theta$, $L$ is the span and $\mathbf{n}$ the section's outward normal.
One station has $S$ = 1 and θ = 0 all around. The other carries the tail's top-right corner
controls, $S$ = 3 at θ = −12.5° on one side and $S$ = 0.75 at θ = 0 on the other, blended by
$g(\psi)$. The sections' curvature was evaluated from exact first and second derivatives in arc
length on 79 sections between the stations, 4 001 points per piece. The step at each inner joint
was taken from its two sides' limits. Three rules for ψ were compared: linear in each piece with
its rate matched (the decided rule), degree 2 in each piece with its rate and the rate of its rate
matched, and the spread on the arc alone.

| ψ | Span 7 R: largest curvature | Span 7 R: step at inner joints | Span 3.5 R: largest curvature | Span 3.5 R: step at inner joints |
| --- | --- | --- | --- | --- |
| Linear, matched rates (decided) | 1.310 | 3.1 × 10⁻² | 1.000 | 1.8 × 10⁻² |
| Degree 2 | 1.321 | 3.4 × 10⁻² | 1.000 | 2.1 × 10⁻² |
| Arc only | 26.84 | 0 | 17.85 | 0 |
| Plain 90° corner, for reference | 3.418 | — | 2.078 | — |

Curvatures are in units of 1/R. At 3.5 R the largest under the first two rules is the stations' own
1/R; the sections between them bend less. Spreading over the arc alone concentrates the change and
bends the sections about twenty times as much.

The step's source was isolated by changing one control at a time, at a span of 7 R:

| Station's controls across the corner | Linear, matched rates | Degree 2 | Arc only |
| --- | --- | --- | --- |
| No change; θ = −12.5°, $S$ = 3 on both sides | 0 | 0 | 0 |
| Strength alone, 3 to 0.75, θ = 0 | 2.0 × 10⁻³ | 0 | 0 |
| Angle alone, −12.5° to 0, $S$ = 1 | 7.7 × 10⁻³ | 1.0 × 10⁻² | 0 |

Under the degree-2 rule, ψ, the field and the station's position, tangent and curvature are all
continuous at the inner joint with their rates; only the station's dκ/ds steps. That step reaches
the sections' curvature where the field's normal component $N$ is changing, which turns the
sections out of the station's plane, and not where only the strength changes or nothing does. The
linear rule's step in ψ's second rate adds its own, the 2.0 × 10⁻³ of the strength-only row. On the
arc alone the field does not change on the transitions, so neither reaches the sections. The
measurement covers one corner and one set of controls, and the field's first derivative only: the
second derivative's field, from $K$, was not included.

Data: [oml17_spiral_spread.csv](../data/oml17_spiral_spread.csv).

#### Connecting a spiral corner to its neighbor

How a spiral corner is cut and connected to the neighboring station's corner (§3.3 item 9) was
chosen on a measurement made 2026-12-07 by
[spiral_pieces.py](../../src/Fuselage/tools/oml_station_study/spiral_pieces.py). The figures are
drawn from the same geometry by
[draw_oml_spiral_pieces.py](../../src/Fuselage/tools/draw_oml_spiral_pieces.py). Lengths are in
units of the spiral station's arc radius R.

![a spiral corner and a plain corner of the same turn](img/oml_spiral_pieces/corners.svg)

The figure shows a spiral corner (left) and a plain corner (right), both turning 90°. Each of the
spiral's transitions is 1.132 R long and turns 32.7°, and its arc turns the remaining 24.7°. The
plain corner is one arc with no joints, so it has no pieces of its own to connect to the spiral's
three, and a rule is needed for where to cut it. Three rules were compared:

1. cut each corner at the other's joints, at the point where it has turned as far as the other
   corner has at that joint (cut at equal turn);
2. cut each corner at the other's joints, at the same fraction of its own length (cut at equal
   fractions of length, the rule decided);
3. between two spiral corners only, connect transition to transition and arc to arc, with no cuts
   (piece to piece).

![the plain corner's arc cut at equal turn and at equal fractions of length](img/oml_spiral_pieces/rules.svg)

The figure shows where the first two rules cut a plain arc of radius R beside the spiral corner
above, with the plain station drawn shifted outward so that the connecting lines can be seen. Cut at
equal turn, each cut has the same tangent direction as the spiral joint it connects to. Cut at
equal fractions of length, each cut's tangent direction differs from the spiral joint's by 5.1°.

The two corners were cut by each rule and connected piece to piece, with each piece reparameterized
so that the surface has no crease at any joint. The lengthwise derivatives were along the body axis
at both stations, so each cross-section between the stations is $(1 - h)\,C_a + h\,C_b$: the two
corners $C_a$ and $C_b$ blended at connected points, with a weight $h$ that runs from 0 at the first
station to 1 at the second. Nineteen cross-sections were measured, at $h$ = 0.05 to 0.95. Curvature
and its rate of change along the cross-section, dκ/ds, were computed from exact first, second and
third derivatives at 2 001 points on each piece. A step is the difference between the curvature on
the two sides of a joint. No cross-section had a crease at any joint, under any rule.
Reparameterizing the other station's pieces instead gave the same cross-sections, to rounding, in
every case.

A spiral corner next to a plain corner of radius r, both turning 90°. On the spiral station the
steepest rise of curvature is 0.926/R² and the largest curvature 1/R. Each figure in the table is
the largest over all nineteen cross-sections between the stations.

| Plain corner's radius r | Steepest rise of curvature, cut at equal turn (1/R²) | Steepest rise of curvature, cut at equal fractions of length (1/R²) | Largest curvature, cut at equal turn (1/R) | Largest curvature, cut at equal fractions of length (1/R) | Largest step at a joint, cut at equal fractions of length (1/R) |
| --- | --- | --- | --- | --- | --- |
| 0.5 R | 14.32 | 2.49 | 1.905 | 1.979 | 2.9 × 10⁻³ |
| R | 4.09 | 1.01 | 1.000 | 1.075 | 1.7 × 10⁻³ |
| 1.608 R, so that both corners start the same distance from the vertex | 1.90 | 0.89 | 0.971 | 0.984 | 1.3 × 10⁻³ |
| 3 R | 0.96 | 0.80 | 0.909 | 0.930 | 9.7 × 10⁻⁴ |

When cut at equal turn there was no step at any joint. At corners turning 120° the steepest rises
followed the same pattern: 14.32, 4.09, 2.42 and 0.96 when cut at equal turn, and 2.31, 0.97, 0.91
and 0.79 when cut at equal fractions of length; the largest curvature with r = R was 1.049/R. The
plain arc was also cut at 24 places between 25 % and 48 % of its turn. The gentlest steepest rise
came from cutting at 42 % for r = 0.5 R, R and 3 R, and at 43 % for r = 1.608 R. Cutting at equal
fractions of length cuts at 42.0 %, and cutting at equal turn at 36.3 %.

![curvature along the corner of both stations and the section halfway](img/oml_spiral_pieces/curvature.svg)

The figure shows the curvature along the corner of the spiral station (red), of a plain station of
radius R (purple), and of the cross-section halfway between them (black), against distance along
the corner as a fraction of the corner's length. A steeper rise is a larger dκ/ds. Left: cut at
equal turn. The black curve has no steps at the joints, but near both ends it rises more steeply
than the red one. Right: cut at equal fractions of length. The black curve rises about as steeply
as the red one, but its middle lies 7 % above 1/R. Under both rules the black curve jumps at the
corner's two ends, because the plain corner's curvature jumps there from zero to 1/R.

Two spiral corners, both turning 90°. The first has radius R and transitions 1.132 R long; the
second has radius $R_b$ and transitions $L_b$ long.

| Second corner | Steepest rise, piece to piece (1/R²) | Largest step, piece to piece (1/R) | Steepest rise, cut at equal turn (1/R²) | Steepest rise, cut at equal fractions of length (1/R²) | Largest step, cut at equal fractions of length (1/R) |
| --- | --- | --- | --- | --- | --- |
| $R_b$ = R, $L_b$ = 0.6 R | 9.55 | 0.261 | 1.63 | 1.63 | 2.3 × 10⁻³ |
| $R_b$ = 0.6 R, $L_b$ = 0.3 R | 51.4 | 0.504 | 4.87 | 4.90 | 4.5 × 10⁻³ |
| $R_b$ = 1.5 R, $L_b$ = 1.125 R | 2.17 | 0.102 | 0.904 | 0.905 | 9.7 × 10⁻⁴ |
| $R_b$ = 2 R, $L_b$ = 2.264 R (the first corner at twice the size) | 0.840 | 0 | 0.840 | 0.840 | 0 |

![two spiral corners joined piece to piece and at equal fractions of length](img/oml_spiral_pieces/two_spirals.svg)

The figure shows the same for two spiral corners of the same radius, one with transitions 1.132 R
long (red) and one with transitions 0.6 R long (teal). Left: piece to piece. The black curve jumps
at both joints and wavers between them and the ends. Right: cut at equal fractions of length. The
black curve lies between the two stations'.

The reparameterization factors stayed within 1.08 of 1 when cut at equal fractions of length,
reached 1.89 when cut at equal turn, and 5.4 piece to piece. The measurement covers a lengthwise
field along the body axis only, one transition length on the spiral station, and corners turning
90° and 120°; nothing was built in FreeCAD.

Data: [oml18_spiral_pieces.csv](../data/oml18_spiral_pieces.csv).

#### A point station's derivatives

What a point station's derivatives are (§3.3 item 10) was chosen on measurements made 2026-12-07
by [point_tip.py](../../src/Fuselage/tools/oml_station_study/point_tip.py), on the span's defining
quintic evaluated directly from the controls, each piece in the loft's own parameter. Four exact
ways of standing in for the normal a point does not have were compared:

1. the neighbor's true normal at the joined point;
2. the neighbor's side normals, blended across each corner by the quintic;
3. the direction from the point toward the joined point, divided by the neighbor's half width and
   half height;
4. the differential ellipse of §3.3 item 10, the rule decided.

![the direction the surface leaves a point station toward each joined point](img/oml_point/normals.svg)

The figure shows the four on one quarter of today's 100 mm square with 10 mm corners, with the
point at its center. The red arrows are drawn at the point, each the direction the surface leaves
it toward one joined point, and the teal curve is traced by their tips. Along a straight side the
true normal is the same at every point, and it is the side normal that the second uses there, so
the first two agree along every side: all the side's arrows lie on top of each other, and the two
differ only across the corners. The third and fourth fan out along the sides as well.

The measurements were made on single spans from a point to that square and to a 100 mm by 60 mm
rectangle with 10 mm corners. A *pointed* tip leaves the point at 30° from the body axis, 100 mm
ahead of the square, which it reaches at 10°. A *blunt* tip leaves the point at 90°, with
curvature $K = -1$, 50 mm ahead, reaching the square along the axis. The *elliptical* tip is the
blunt tip on the rectangle, with strength 1 on the right and left and 0.6 on the top and bottom.
Four things were found:

- **A tangent plane exists only at a blunt tip.** Every curve from the point leaves along its own
  $\mathbf{D}(v)$, and the surface has a tangent plane at the point only if these all lie in one
  plane. With the same component along the axis for every $v$, that needs the component to be
  zero: an angle of ±90°. At any other angle the point is the tip of a cone, under every rule and
  in OpenVSP. Measured at $u = 10^{-3}$, the normal lies 60.0° from the axis around the whole
  pointed tip under the first and fourth rules, and within 0.06° of the axis on the blunt tip,
  falling in proportion to $u$.
- **The section close to a pointed tip.** Cut by a plane across the body close to the point, the
  surface's section is close to the curve the arrow tips trace. Under the first rule each side
  shrinks to one direction and each corner sweeps a quarter circle, so the section is a circle
  whatever the neighbor's shape. Under the second it is a diamond turned 45° from the square, and
  under the third the square's own shape. Under the fourth it is the differential ellipse, a
  circle when the sides are equal. The ratio of the section's radius toward a corner's middle to
  its radius toward a side's midpoint, at 0.1 %, 10 % and 50 % of the way to the square (the
  square's own is 1.331), was 1.000, 1.027 and 1.280 under the first and fourth rules, 0.707, 0.754
  and 1.205 under the second, and 1.331, 1.335 and 1.365 under the third.
- **What a shrinking station tends to.** A station's derivatives lie along its own unit normal,
  and a section's normals do not change as it shrinks about its center. A copy of the neighbor
  shrunk about the point tends to the first rule: 6.66, 0.666 and 0.0666 mm apart at 10 %, 1 % and
  0.1 % of full size. A circle divided like the neighbor and shrunk tends to the fourth: 5.00,
  0.500 and 0.0500 mm apart. That holds while the point's controls are equal on every side; where
  they differ, the circle station blends them by the quintic and the fourth rule by $p_y^2$ and
  $p_z^2$, and the two stay 0.47 mm apart. Nothing shrinking tends to the second or third rule.
- **The curvature of a blunt tip.** At a blunt tip the surface's normal at the point is the body
  axis, and each curve leaves with the curvature $\mathbf{E}\cdot\hat{\mathbf{a}}/|\mathbf{D}|^2$
  in its own direction. Under the first three rules every curve of the quintic is a straight line
  across each straight side, so close to the point the corners' parts of the surface are shaped
  like a sphere and the sides' like a cylinder, and the tip has no single curvature. Under the
  fourth the point's end of every curve turns along the sides too, and the curvature by direction
  is the Euler form of §3.3 item 10. Blending the parts along the axis by the quintic instead
  breaks the form: with the sides' curvature differing, the corner's curvatures reached −627 and
  +585 1/m.

Principal curvatures at $u = 10^{-4}$, in 1/m:

| Tip | Where | First rule | Second rule | Third rule | Fourth rule |
| --- | --- | --- | --- | --- | --- |
| Blunt (written −14.14) | across the corner | −14.16 and −14.15 | −28.4 to −28.3, and −0.08 to 0 | −113 to −53, and −8.2 to −8.0 | −14.16 and −14.15 |
| Blunt | across the sides | −14.16 and 0 | −14.16 and 0 | −14.16 and 0 | −14.16 and −14.15 |
| Elliptical (Euler: −39.28 and −14.14) | across the corner | −50.5 to −17.9, and −21.7 to 13.0 | −52.6 to −45.0, and −26.4 to −1.4 | −404 to −24, and −10.3 to 932 | −39.31 and −14.15 |
| Elliptical | across the sides | −39.3 to −14.2, and 0 | −39.3 to −14.2, and 0 | −39.3 to −14.2, and 0 | −39.32 to −39.30, and −14.16 to −14.15 |

On a blunt square whose curvature is −1 on the right and left and −2 on the top and bottom, the
fourth rule gives −28.29 and −14.15 1/m at every $v$.

![sections of a pointed nose close to the point, each scaled to the same size](img/oml_point/tip_sections.svg)

The figure shows the pointed tip's sections at 0.1 %, 10 % and 50 % of the way to the square under
each rule, each scaled to the same distance to a side's midpoint.

The fourth rule was then built in FreeCAD and compared with OpenVSP:

- **FreeCAD.** The exact patch of each piece, in each piece's own parameter, was written for four
  spans: pointed, blunt, elliptical, and blunt with the sides' curvature differing. Each patch
  equals the defining formula to within 6 × 10⁻¹⁷ m, at degree 5 around the body on a half side and
  6 on a corner. Built under `freecadcmd` (FreeCAD 1.1.3) as rational B-spline surfaces in mm, by
  [point_tip_freecad.py](../../src/Fuselage/tools/oml_station_study/point_tip_freecad.py):
  - every face was valid, with one degenerate edge, at the point;
  - every face was within 2 × 10⁻¹⁴ mm to 5 × 10⁻¹⁴ mm of the formula at 121 points;
  - its principal curvatures at $u = 10^{-3}$ agreed with the formula's to within 5 × 10⁻⁵ of
    their value;
  - its normal at the point was the body axis on the blunt tips, and on the pointed tip lay 60°
    from the axis along each curve, as at the tip of a cone;
  - each span's quarter, mirrored into twelve patches and sewn, had twelve free edges at the
    neighbor, which bound a planar face, and the two closed into a valid solid;
  - its volume agreed with the divergence-theorem integral of the formula to within 10⁻¹¹ of
    its value.

  Each piece was then built again on the loft's own layout of $v$, as §3.3 item 10 says, by
  [point_tip_layout.py](../../src/Fuselage/tools/oml_station_study/point_tip_layout.py). The
  point's pieces take the neighbor's own proportions as their shares, each station's half sides
  are reparameterized by item 4's cubic, and the neighbor's terms come from the loft's own
  `piece_terms`. On four spans (pointed, pointed with its neighbor leaving along the axis, blunt,
  and elliptical):
  - each patch had degree 15 around the body on a half side and 6 on a corner;
  - each equaled the defining formula, evaluated independently from each station's own parameter,
    to within 10⁻¹⁶ m;
  - in FreeCAD, every face was valid, with one degenerate edge, within 5 × 10⁻¹⁴ mm of the
    formula;
  - each span closed into a valid solid, whose volume agreed with the divergence-theorem integral
    of the exact patches to within 10⁻¹⁵ of its value.

  The surface's normals on either side of each joint inside the quarter, at $u$ from 10⁻³ to
  0.9, are summarized in the table below.

  | Span | Point's circle reparameterized (item 10) | Point's circle in its own parameter |
  | --- | --- | --- |
  | Blunt square | ≤ 10⁻⁶° | up to 0.079° |
  | Elliptical tip | ≤ 10⁻⁶° | up to 0.147° |
  | Pointed, neighbor along the axis | ≤ 10⁻⁶° | up to 0.085° |
  | Pointed, neighbor at 10° | up to 6.57° | up to 6.66° |

  10⁻⁶° is the precision of the evaluation. The edge on the pointed span whose neighbor leaves at
  10° comes from the neighbor's angle, not from the point: §3.3's "What remains" says a rounded
  rectangle with a nonzero angle keeps an edge at its joints beside a station whose sides are not
  parallel to its own. With the neighbor along the axis it disappears.
- **OpenVSP.** The pointed, blunt and elliptical spans were built through the export
  (`oml.vsp_io.build`) as a point station and a rounded rectangle, with the point's side controls
  as written, by [point_tip_vsp.py](../../src/Fuselage/tools/oml_station_study/point_tip_vsp.py).
  OpenVSP's surface was sampled at 40 × 64 parameter points, and its distance measured to the span
  under the first and fourth rules, in the plane across the body through each sample. The distance
  includes every other way OpenVSP's surface differs from the FreeCAD construction (§2.4).

  | Span | First rule, whole span | Fourth rule, whole span | First rule, first tenth | Fourth rule, first tenth |
  | --- | --- | --- | --- | --- |
  | Pointed square | 1.09 mm | 0.56 mm | 0.12 mm | 0.12 mm |
  | Blunt square | 1.49 mm | 0.39 mm | 0.90 mm | 0.38 mm |
  | Elliptical tip | 1.27 mm | 0.64 mm | 1.22 mm | 0.49 mm |

Data: [oml19_point_tip.csv](../data/oml19_point_tip.csv),
[oml19_point_tip_freecad.csv](../data/oml19_point_tip_freecad.csv),
[oml19_point_tip_vsp.csv](../data/oml19_point_tip_vsp.csv) and
[oml19_point_tip_layout.csv](../data/oml19_point_tip_layout.csv). The figures are drawn by
[draw_oml_point_normal.py](../../src/Fuselage/tools/draw_oml_point_normal.py).

#### OpenVSP's end caps

How OpenVSP closes the end of a fuselage was read from its source on 2026-12-07 and checked
against its own mesh. OpenVSP 3.50.5 builds its caps in the Code-Eli library's
`piecewise_multicap_surface_creator`, at the commit it builds against (709ed73905b8), called from
`VspSurf::CapUHandler`. Each end of a fuselage takes one of these options (`CapUMinOption` at the
nose, `CapUMaxOption` at the tail), with four parameters: a length factor $L$ (0 to 20, default 1),
an offset $O$ (−20 to 20, default 0), a strength $S$ (0 to 1, default 0.5) and a sweep flag.

![OpenVSP's end caps, in profile](img/oml_caps/profiles.svg)

Every cap is built the same way:

1. The end section's closed curve is split at the middle of its parameter. OpenVSP's parameter
   starts at the right side's midpoint and runs down, so the halves are the bottom half and the
   top half.
2. The top half is reversed, and each control point of the bottom half is paired with the
   top-half control point at the mirrored parameter. On a section symmetric top to bottom, each
   pair is a point and its mirror image across the horizontal mid-plane.
3. Each pair is joined by a profile, built from three things: the pair's chord $c$, the distance
   between the two; the body's outward lengthwise direction $\hat{\mathbf{t}}$ at each, the unit
   vector from the next control point of the body's surface to the end's; and $L$, $O$ and $S$.

The profiles are:

- **No cap** (`NO_END_CAP`, the default): the end is left open.
- **Flat** (`FLAT_END_CAP`): straight lines from each point of the pair to its midpoint, filling
  the section's plane.
- **Point** (`POINT_END_CAP`): straight lines from each point to the middle of the seam between
  the halves, in the section's plane for a fuselage, which passes no point offset. The region is
  the flat cap's; only its triangles differ.
- **Edge** (`EDGE_END_CAP`): straight lines to a tip. Each point is pushed out along its own
  $\hat{\mathbf{t}}$ by $L c / 2$; the tip is the midpoint of the two pushed points, moved by $O$
  times the vector between them. The cap meets the body at a crease, and closes in a ridge.
- **Sharp** (`SHARP_END_CAP`): quadratic Bézier curves to the edge cap's tip, each with its middle
  control point $S L c / 2$ out along $\hat{\mathbf{t}}$. It leaves the body along
  $\hat{\mathbf{t}}$, so without a crease, and closes in a ridge.
- **Round** (`ROUND_END_CAP`): a circular arc of chord $c$, tangent to $\hat{\mathbf{t}}$ at both
  ends, made of two cubic Béziers each spanning half of it, with Code-Eli's handle
  $k \tan(\vartheta/8)\,r$ for an arc of angle ϑ and radius $r$ ($k$ = 1.332441, which minimizes
  the cubic's largest error from the circle). Its handles along $\hat{\mathbf{t}}$, and the tip,
  are stretched by $L$; the tip is moved by $O$ as the edge cap's is. Where the body leaves the end
  along x, the profile is a half-ellipse of depth $L c / 2$, a semicircle at $L$ = 1. It leaves
  the body without a crease and closes without a ridge.
- **Round, extended** (`ROUND_EXT_END_CAP_NONE`, `_LE`, `_TE`, `_BOTH`): a round cap with a
  straight extension, sized by a search for the section's largest thickness; its options name a
  wing's leading and trailing edges. It was not characterized here.
- **The sweep flag** divides each profile's extent along $\hat{\mathbf{t}}$ by the sine of the
  angle between $\hat{\mathbf{t}}$ and the line across the section, which matters only where the
  body is swept, as a wing is.

Because the profiles are built control point by control point, the cap is a surface of the same
degree around the body as OpenVSP's re-approximated section, and of degree 1, 2 and 3 across the
gap for the edge, sharp and round caps.

**Checked against OpenVSP's mesh.** On a 100 mm by 60 mm rounded rectangle, the vertical slice
through the two side midpoints, where each pair is a pair of curve points, (0, −30) and (0, 30) mm,
and the body leaves along x, was compared with each recipe, by
[vsp_end_cap.py](../../src/Fuselage/tools/oml_station_study/vsp_end_cap.py). OpenVSP's mesh
vertices lay on the recipe's profile to within 10⁻¹⁴ mm for the flat, point and edge caps, and
7 × 10⁻⁷ mm for the sharp and round caps (the drawn profile's sampling), at $L$ = 0.5 and 1,
$S$ = 0.25 to 1 and $O$ = 0 and 0.2. The depths were $L$ × 30 mm, half the 60 mm gap, on every
protruding cap. Data: [oml22_vsp_cap_profiles.csv](../data/oml22_vsp_cap_profiles.csv).

**Where OpenVSP's flat end converges.** For an analysis run on OpenVSP's own mesh, such as CFD, how
a flat end is cut into triangles matters; FreeCAD's planar face says nothing about it. Measured on
OpenVSP 3.50.5's mesh at its default density, on today's 100 mm square and on that square with
keystone 0.3, by [vsp_end_cap.py](../../src/Fuselage/tools/oml_station_study/vsp_end_cap.py): its
flat end cap and a point station in the end station's plane both lie in that plane and cover the
same outline and area, and both fan their triangles in to one vertex, a hub.

- *The hub is the station's origin, not the section's centroid.* On the keystone section, whose
  centroid lies 6.35 mm below its origin (6.4 % of its height), both hubs stayed at the origin.
- *The end cap's fan is coarser and has slivers:* 52 triangles, 8 meeting at the hub, 4 of zero
  area, against the point station's 144, 16 at the hub, none of zero area.
- *No inverted triangles were seen* on a point station whose neighbor's strength toward it, 1.5,
  folds the FreeCAD-style loft of the cap (OQ-DES-OML21). Whether OpenVSP's surface folds where its
  mesh is too coarse to show it was not determined.

Data: [oml22_vsp_end_cap.csv](../data/oml22_vsp_end_cap.csv). An open end has no triangles on its
end face.

**The construction's caps against OpenVSP's own.** Each body is two stations 100 mm apart, the first
closed by an edge, sharp or round cap, exported so that OpenVSP builds its own cap from the same
closure. OpenVSP's mesh of the cap, its 897 vertices ahead of the first station, was measured
against the construction's cap patches (§3.3 item 12) by OpenCASCADE's exact point-to-shape
distance, by [cap_vs_openvsp.py](../../src/Fuselage/tools/oml_station_study/cap_vs_openvsp.py):

| Section | Edge | Sharp, S = 0.5 | Round | Round, L = 0.5 |
| --- | --- | --- | --- | --- |
| 100 mm by 60 mm rectangle | 0.00048 mm | 0.00051 mm | 0.0059 mm | 0.0051 mm |
| 100 mm square | 0.00012 mm | 0.00012 mm | 0.0098 mm | 0.0085 mm |
| 85 mm circle | 0.0082 mm | 0.0083 mm | 0.016 mm | 0.014 mm |

The largest distance is shown. On a rounded rectangle the edge and sharp caps differ only where the
two sections' control nets do, at the corners. The round caps differ by Code-Eli's two-cubic
approximation of a circle, about 2 × 10⁻⁴ of its radius, 0.006 mm on the rectangle's 30 mm and
0.010 mm on the square's 50 mm, which the construction's exact arc does not have. On the circle,
OpenVSP's re-approximation of the section adds to both. Data:
[oml23_cap_vs_openvsp.csv](../data/oml23_cap_vs_openvsp.csv).

### 3.9 Bodies of revolution

**Decided 2026-12-15 ([OQ-DES-OML45](#open-questions)).** The round run of circles is implemented
(IP-OML-45), and so is the revolved cross-section (IP-OML-46, IP-OML-47), with the airfoils §3.10
lists as exact (IP-OML-48). A segment may be a body of revolution,
round about its own axis, of either of two kinds. Each kind is built the same way whether it is one segment among several or the whole body,
which is a definition of one segment. The two kinds differ in what the designer writes to give
the body's outline along its axis (its *meridian*), and so in which outlines they can give:
neither builds every shape the other does.

**A round run of circles.** A lofted segment declares itself round. Each station is a circle
centered on the segment's axis, given by its position along the axis and its diameter, with the
loft controls every fuselage station has (§2.4): the slope at which the outline leaves the
station, the strength of that slope, the curvature, and the continuity through the station. The
reader requires every station to be such a circle with each control the same on all sides, and
refuses the file otherwise, naming the station. Between stations the loft draws the outline as for
any fuselage, one polynomial curve per span; the builder takes that outline on one side of the
axis and revolves it, which gives the same surface as lofting the circles all the way around, in
far fewer faces (4 against 34 measured). Blank controls are solved round, since every station of
the run is a circle. A point may stand at either end, a circle of no diameter, as a
rounded tip is written. An open, flat or point end is closed by the disc that revolving the
outline's end line down to the axis sweeps out. OpenVSP's edge, sharp and round caps join top to
bottom and are not round about the axis in general, so a round run takes them as decided
2026-12-16 ([OQ-DES-OML65](#open-questions)): the cap is built from its patches as on any segment,
closed by a disc at its rim, and fused to the revolved loft, one valid solid of 15 faces with no
symmetric difference from the loft and cap sewn (IP-OML-66). It is exported as an OpenVSP fuselage of circles, and an imported
fuselage whose stations are all circles on its axis with equal controls, each set, is read as round
whatever its caps. Being
polynomial, its outline only approximates a circular or elliptical arc: 0.245 mm from a 100 mm
sphere with 2 spans and 0.007 mm with 16. A station may not lie behind the one before it, and each
circle is filled, so it cannot make an outline that turns back along the axis or a ring with a
hole through it. Two circles at the same position make a step exactly.

![stations on the axis, each a circle, with the loft's outline between them](img/oml_layout/run_of_circles.svg)

**A revolved cross-section,** one to one with OpenVSP's body-of-revolution component. The segment
is one cross-section, a mode, and the position of the section's front point on the axis; it has no
stations and no loft controls. Its front point lies at the segment's origin, and it is placed as
every segment is (§2.1; [OQ-DES-OML64](#open-questions)). The section lies in a plane through the axis, its width along the
axis. In the upper mode its horizontal center line lies on the axis and its upper half, swept
around, is the body, so the section's height above its center line at each point along its width
is the body's radius there; the lower mode uses the lower half. In the flow-through mode the whole
section, its center half OpenVSP's `Diameter` off the axis and tilted about its front point by its
`Angle`, sweeps out a ring. FreeCAD revolves the section's exact outline, so spheres, spheroids,
rounded shoulders, outlines that turn back along the axis and rings are all exact. The section is
placed as OpenVSP places it: $x$ is the section's horizontal coordinate plus half its width, so the
left-hand edge of its box, not necessarily a point of a free-form outline, is at the origin; the
halves part at its parameter $t = 2$, inside a segment if no point is there; and a positive angle
turns the far end toward the axis, so a point at $(x, z)$ from the front edge's middle goes to
$x' = x\cos\alpha + z\sin\alpha$ and the radius $D/2 - x\sin\alpha + z\cos\alpha$. The outline is
[`oml/revolved.py`](../../src/Fuselage/tools/oml/revolved.py)'s, one rational Bézier span for each
of the section's pieces, and one B-spline curve for each fitted quarter of a superellipse (§3.5). OpenVSP's surface of five such bodies lies within 2.0 × 10⁻⁴ of the largest
radius of it (measured 2026-12-18), the error of the cubics it draws its circles with. A section that meets or
crosses the axis anywhere but at a half's two ends is refused until
[OQ-DES-OML80](#open-questions) decides what body it makes. It joins a
lofted segment only by being fused with it (§3.2), along a crease. Besides the definition's own
section types (§3.1) it takes airfoils (§3.10).

![one section through the axis: its upper half swept around, or all of it swept into a ring](img/oml_layout/revolved_section.svg)

Data: [oml45_revolution.csv](../data/oml45_revolution.csv),
[oml45_reach.csv](../data/oml45_reach.csv).

### 3.10 Airfoil sections

**Decided 2026-12-15 ([OQ-DES-OML47](#open-questions), [OQ-DES-OML48](#open-questions),
[OQ-DES-OML50](#open-questions), [OQ-DES-OML51](#open-questions),
[OQ-DES-OML52](#open-questions)).** Implemented for a revolved cross-section (IP-OML-48, IP-OML-51,
IP-OML-52), but for three cases that are read, carried to OpenVSP and back, and refused when they are
built, while open questions ask how: a cambered 16-series
([OQ-DES-OML84](#open-questions)), a 4-digit mean line whose corner is too sharp for §3.5's limits
([OQ-DES-OML85](#open-questions)) and the Kármán–Trefftz airfoil ([OQ-DES-OML86](#open-questions)).
The table airfoil is **not yet implemented** (IP-OML-50). A revolved
cross-section (§3.9) may be an airfoil, of any type OpenVSP has, cambered or not, and so may a
loft's station (§3.1, decided 2026-12-18; implemented for the types built here, IP-OML-116, and the rest with them, IP-OML-78):

- the NACA 4-digit, modified 4-digit, 5-digit, modified 5-digit, 16-series and 6-series;
- the biconvex, the wedge, the CST (class-shape transformation) airfoil and the Kármán–Trefftz
  (VKT) airfoil;
- an airfoil given as a table of coordinates, in the Selig or Lednicer layouts that airfoil
  databases publish.

The same sections will serve wings and tail surfaces when the roadmap adds them, so nothing in them
is particular to bodies of revolution.

**Built from the published definitions.** Each NACA airfoil is built from the NACA reports'
equations and tables (Abbott and von Doenhoff, *Theory of Wing Sections*, 1959), not from OpenVSP's
algorithm; OpenVSP's version is checked against them. Where they speak, OpenVSP agrees: its NACA
0012 and 2412 lie within 8.2 × 10⁻⁷ and 3.3 × 10⁻⁶ of the chord of the published shapes. The 5-digit mean line's
m and k₁ are solved exactly from the reports' equations for any position of maximum camber, as
OpenVSP solves them, not taken from the reports' rounded table (up to 3.0 × 10⁻⁴ apart). Where the
reports are silent the airfoil is OpenVSP's, and the definition records each such choice as
OpenVSP's extension, not NACA's (decided 2026-12-15, [OQ-DES-OML50](#open-questions)): a sharp
trailing edge by OpenVSP's re-solve of the five thickness coefficients (OpenVSP's default, 1.25 ×
10⁻³ of the chord from the published blunt edge); a modified 4-digit's d₁ by OpenVSP's fit
(Code-Eli's `four_digit_mod_thickness.hpp`) at any position of maximum thickness other than the
reports' m = 0.2, 0.3, 0.4, 0.5 and 0.6, where the reports' value is used (so d₁ steps there, by
up to 5.8 × 10⁻⁵); and a leading-edge index between whole numbers, its radius interpolated between
the two indices either side. The other types are built from their published formulas.

**Exact where the formula allows.** Writing x = s², where x is the position along the chord as a
fraction of it, turns √x into s, so a thickness form a₀√x + a₁x + a₂x² + … becomes a polynomial in
s, which FreeCAD holds exactly. That makes exact:

| Exact (polynomial in s) | Built as the approximated class (§3.5) |
| --- | --- |
| symmetric NACA 4-digit, modified 4-digit, 5-digit, modified 5-digit and 16-series; CST up to degree 11; biconvex; wedge | every cambered NACA airfoil; the VKT; CST above degree 11 |

Each surface is one Bézier span of degree 8 in s for the 4-digit form, and for the modified form one
of degree 6 ahead of the maximum thickness and one of degree 3 in x behind it, where its formula has
no square root. A part with no square root is always built in x: written in s the curve would stop at
the nose, with no tangent there, and FreeCAD refuses to revolve it, as it did the modified form of
index 0. A CST surface of degree n is of degree 2n + 3 in s, so FreeCAD's limit of degree 25 holds it
exactly up to n = 11, and a higher one belongs to the approximated class. The biconvex is a parabola
on each side and the wedge is lines. The coefficients are converted in exact arithmetic, so each
surface is its formula within 10⁻¹² of the chord
([`oml/airfoil.py`](../../src/Fuselage/tools/oml/airfoil.py)).

A blunt trailing edge, the NACA reports' own, leaves the two surfaces' ends apart. Swept into a ring,
they are joined by a straight line. The half of such a section used in the upper or lower mode ends
off the axis by half that edge's thickness, so it waits on [OQ-DES-OML80](#open-questions); a
sharp trailing edge does not.

OpenVSP's curve of each lies within 10⁻⁶ to 9 × 10⁻⁵ of the chord of it: the modified forms' slope at the
trailing edge is OpenVSP's fit there and the reports' value here, and OpenVSP joins 101 computed points. The
file marks each value the NACA reports do not cover with a comment, `# OpenVSP's, not NACA's: …`.
The fitted airfoils' curves lie within 6 × 10⁻⁵ of the chord of OpenVSP's.

**Two ends of OpenVSP's ranges draw no camber.** At a `Camber` of exactly 0.09, its largest, and at a
5-digit `CamberLoc` of 0, OpenVSP 3.50.5 draws the airfoil with no camber and says nothing. A 5-digit
mean line is highest ahead of 1 − √(1/3) = 0.42265 of the chord, and OpenVSP's range ends at 0.423. The
import refuses a model at these values, naming the parameter, and so does the reader.

A cambered NACA airfoil lays its thickness perpendicular to the mean line, which divides by
√(1 + y_c′²), where y_c′ is the mean line's slope, so it is not a polynomial and is fitted. The mean
lines are the reports' ([`oml/mean_line.py`](../../src/Fuselage/tools/oml/mean_line.py)), each two
polynomials that meet at one place.

**Where the two meet, the surfaces are not smooth.** A cambered 4-digit or modified 4-digit section's
curvature steps there, at maximum camber; the approximation, C2 throughout, smooths that step by
design, which the project owner prefers for aerodynamics because it keeps the boundary layer attached
better. A section that wanted the step would be built C1 to match it. The fit must smooth it with no
curvature extremum the formula lacks (§3.5, [OQ-DES-OML58](#open-questions)).

The published surfaces also have a small **corner** there, which the first study of this class did not
see. The mean line's second derivative steps, and the thickness is laid perpendicular to the line, so
wherever the thickness is not level the surface changes direction
([curvature_steps.md §2](../algorithms/curvature_steps.md#2-cambered-naca-airfoils)). It is 0.02° on a
NACA 2412, whose maximum camber is close to its greatest thickness, 0.4° on a 4212 and 2.1° on a 2112.
A smooth curve can take a corner in with no rise of curvature of its own by changing to the second
curvature early, but that moves it off the formula by an amount that grows with the square of the
angle. Within §3.5's distance, in a body as wide as the chord, that builds every 4-digit mean line
highest at 30 to 50 % of the chord, and at 12 % thickness every one highest at 20 % and behind. The
rest are refused, naming
[OQ-DES-OML85](#open-questions). A 5-digit line has no corner: its third derivative is the first to
step, which gives the surfaces a step in curvature alone, and every one tried is built.

| Airfoil, chord-sized body | Poles, lower and upper | Step, over the largest curvature | Smoothed over, of the chord |
| --- | --- | --- | --- |
| NACA 2412 | 17, 17 | 0.002 | 2.6 % |
| NACA 4412 | 19, 19 | 0.004 | 1.8 % |
| NACA 4212 | 29, 28 | 0.028, 0.022 | 0.5 %, 0.6 % |
| NACA 6212 | 29, 44 | 0.042, 0.029 | 0.6 %, 0.5 % |
| NACA 23012 | 17, 18 | 0.001 | 1.1 %, 1.5 % |
| CST of degree 30 | 37 | none | none |

In the upper and lower modes the body is about as wide as the section is thick, not as its chord is
long, so the distance allowed is about 8 times smaller for a 12 % section and fewer corners fit it.

**The 6-series** is defined by ordinates the NACA computed by conformal mapping, with no closed
form. A circle is mapped to a near-circle, described by two functions of the circle's angle,
$\psi(\varphi)$ and $\varepsilon(\varphi)$, and the near-circle to the airfoil by the Joukowski
transformation; a family's thicker or thinner members scale both functions by one factor
(Ladson, Brooks, Hill and Sproles, NASA TM-4741, 1996). The functions were never published, so
each family's are recomputed from its published ordinates (NACA Report 824) by the inverse
mapping, Theodorsen and Garrick's method, and any thickness is made by the forward mapping
(decided 2026-12-17, [OQ-DES-OML67](#open-questions)). The 1997 test release of TM-4741's program,
whose tables hold the functions to five decimals, is adapted only to check the result. Report 824
holds the 63- to 67- families; the 63A- to 65A- are from NACA Technical Note 1368 (Loftin, 1947),
where they were first published. The section joins the ordinates, 201 on each surface evenly spaced
around the circle, by the one of a table's four curves (below) that it names. OpenVSP has no
parameter for the curve and draws its own, so the import writes that one.

The ordinates are computed by `oml/naca6.py` from the published ones, held in
`naca_6series_ordinates.csv`
([naca_6series.md §1](../algorithms/naca_6series.md#1-the-thickness-form)). The recovered forms miss
the published ordinates by at most 1.1 × 10⁻³ of the thickness, which at 12 % thickness is at most
6.5 × 10⁻⁵ of the chord. The test release's forms miss them by up to 8.5 × 10⁻⁵ at that thickness
and 3.4 × 10⁻⁴ over all. For the 63- to 67- families the two lie within 1.1 × 10⁻⁴ of the chord of
each other at 12 %. The mean lines are the published ones: uniform load to a
stated fraction of the chord, and the 6A-series' modified a = 0.8 line
([naca_6series.md §2](../algorithms/naca_6series.md#2-the-mean-lines)), whose published parts do not
meet ([OQ-DES-OML81](#open-questions)); a cambered 6A airfoil is refused when it is built until that
is decided.

The NACA describes the 6A- sides as straight from about 80 % of the chord to a rounded trailing edge.
No ordinate between 0.95 and 1 says so to the recovered mapping, which bulged up to 1.1 × 10⁻³ of the
chord off the straight side there, as the test release's forms do by up to 1.0 × 10⁻³. Behind 0.85 the
form is therefore the straight side through the mapping's own points at 0.85 and 0.95, closed by the
circle that touches both sides
([naca_6series.md §1.3](../algorithms/naca_6series.md#13-the-6a-series-straight-sides-and-round-end)).
That lies within 3.4 × 10⁻⁵ of the published sides.

OpenVSP's 6-series airfoil lies within 5 × 10⁻⁵ of the chord of this one for a 64-012, within
1.2 × 10⁻⁴ for any of the 63- to 67- families at 12 %, and within 3.4 × 10⁻⁴ up to 21 %. For the 6A-
families it is 2.7 × 10⁻⁴ at 12 % and 3.7 × 10⁻⁴ at 15 %, at 98 % of the chord, where OpenVSP's surfaces are
not straight.

**A table** is built by the construction the section names, one of four. The constructions and the
reading of a coordinate file, in the Selig or the Lednicer layout, are implemented
([`oml/airfoil_table.py`](../../src/Fuselage/tools/oml/airfoil_table.py), IP-OML-87); the section
that names one is **not yet implemented** (IP-OML-50), since how the definition holds a table
([OQ-DES-OML82](#open-questions)) and OpenVSP's change of its thickness
([OQ-DES-OML83](#open-questions)) are open.

| Construction | NACA 0012 table: curvature extrema on each surface (exact shape: 1) | Nose curvature over the chord (exact shape: 63.0) | Largest distance from the points |
| --- | --- | --- | --- |
| OpenVSP's curve: a cubic between each two points, matching slope only (C1) | 115 | 70.6 | 0 |
| A C2 spline through every point | 10 | 64.8 | 0 |
| A fairing within a stated distance (10⁻⁵, 10⁻⁴, 10⁻³ of the chord) | 7, 3, 1 | 65.7, 65.4, 62.7 | up to the distance |
| A CST fit of a stated degree (6, 10) | 1, 3 | 67.4, 66.0 | 8.2 × 10⁻⁵, 3.0 × 10⁻⁵ |

A *curvature extremum* is a local maximum or minimum of the curve's curvature; each one beyond the
shape's own is a ripple that the boundary layer feels. OpenVSP's curve is the one OpenVSP draws,
and the CST fit is exported as OpenVSP's CST type; OpenVSP draws any other construction's points
with its own C1 curve. **Every table section names its construction, with no default**, and the
fairing its distance and the CST fit its degree; a definition file that omits one is refused,
naming the section (decided 2026-12-15, [OQ-DES-OML51](#open-questions)). The import writes
OpenVSP's C1 curve for a `.vsp3` file airfoil, since that is what OpenVSP draws.

**Each curve but the CST fit is one run around both surfaces**, from the trailing edge under the
section to the nose and back over it, so it is as smooth at the nose as everywhere else (§3.3). Its
parameter is the length of the straight lines that join the points.

- **OpenVSP's curve** takes its slope at each point from the parabola through that point and its two
  neighbors, and at the trailing edge from the parabola through the last three. Its parameter runs
  from 0 to 2 under the section and from 2 to 4 over it. It lies within 1.8 × 10⁻⁶ of the chord of
  OpenVSP's own on the three tables measured.
- **The C2 spline** has no curvature at the trailing edge.
- **The fairing is a cubic B-spline with a single knot at every point**, parameterized by chord
  length, minimizing the integral of its squared third derivative in that parameter while keeping
  every point within the stated distance (decided 2026-12-15, [OQ-DES-OML52](#open-questions)). It
  is linear, solved directly, and curvature-continuous; along the arc its measure is close to the
  integral of κ′² + κ⁴, the curvature's change plus a term that grows only where the curve bends
  hard. The leading edge and the trailing edge's points are held.
- **The CST fit** is one curve a surface, fitted to the points' heights by least squares. The two
  surfaces share the nose's radius, so its curvature is continuous there. A trailing edge with a
  thickness is reached by adding a straight line to each surface, as OpenVSP's own fit closes one.

The fairing keeps the nose: within 10⁻³ of the chord the NACA 0012's nose curvature is 0.5 % from
the exact shape's. The measurement it was decided on, which drew the upper surface alone and ended it
at the nose, had about doubled the nose's radius there. A sharply curved nose with few points near it
still loses some: the E205's falls from 165 to 134, with 10⁻³.

Data: [oml47_airfoil_sections.csv](../data/oml47_airfoil_sections.csv),
[oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv),
[oml49_naca_6series.csv](../data/oml49_naca_6series.csv),
[oml50_naca_published.csv](../data/oml50_naca_published.csv),
[oml51_naca_6series_openvsp.csv](../data/oml51_naca_6series_openvsp.csv),
[oml52_fairing_measures.csv](../data/oml52_fairing_measures.csv),
[oml87_table_constructions.csv](../data/oml87_table_constructions.csv).

### 3.11 Other OpenVSP bodies

**Decided 2026-12-15 ([OQ-DES-OML49](#open-questions)). The pod, the ellipsoid and the Cobra are
implemented** (IP-OML-53 to IP-OML-55, IP-OML-72), but for two kinds of blend of the Cobra's exponents, below. Besides the lofted segment and the body of revolution, a segment may be one of three
more of OpenVSP's body components, each holding OpenVSP's own parameters and read and written as
that component. Each is defined in its own frame from its own origin along $+x$, and placed in the
model as every segment is (§2.1; [OQ-DES-OML64](#open-questions)):

| Kind | Parameters | Built as | Exact? |
| --- | --- | --- | --- |
| Pod | length, fineness ratio | its outline, two cubic Bézier spans as OpenVSP defines them, revolved | yes |
| Ellipsoid | three radii | a sphere scaled by the three radii, a rational B-spline surface | yes (8.9 × 10⁻¹⁶ from its equation) |
| Cobra | OpenVSP's thirteen exponents and radii | its formula, approximated (§3.5) | no |

**How the file writes a kind** (decided 2026-12-17, [OQ-DES-OML66](#open-questions)). A segment
that is not a loft holds one table named after its kind, `[segment.pod]`, `[segment.ellipsoid]`,
`[segment.cobra]`, `[segment.revolved]` or `[segment.stack]`, with that kind's parameters, and no
stations; a segment with stations is a loft. Every kind takes the segment's `name`, copies,
placement and `[segment.tessellation]`, whose `points_round` is OpenVSP's `Tess_W` and, for a kind
without stations, `points_along` its `Tess_U` over the whole body. A mirror plane is checked
against the kind's own symmetry and refused where the kind does not have it. A segment holding
stations and a kind table, two kind tables, or neither is refused, naming the segment. Each kind's
keys are written into the schema as it is built.

**The pod** (implemented 2026-12-17, IP-OML-53). `[segment.pod]` holds `length_m` and
`fineness_ratio` ([oml_definition.md](../schemas/oml_definition.md)). Its outline, in the plane
through its axis, is the two cubic Bézier spans of OpenVSP 3.50.5's `PodGeom.cpp`, from its nose at
its origin to its tail at the length $L$. With the largest radius $r = L / f$ for the fineness ratio
$f$, the control points $(x, \rho)$, $\rho$ the distance from the axis, are

| Span | Control points |
| --- | --- |
| Nose | $(0, 0)$, $(0.05L, 0.95r)$, $(0.2L, r)$, $(0.5L, r)$ |
| Tail | $(0.5L, r)$, $(0.6L, r)$, $(0.95L, 0.3r)$, $(L, 0)$ |

**OpenVSP's fineness ratio is the length over the largest radius**, not over the diameter as the
term usually means: OpenVSP's default pod, 10 m long of fineness 15, is 1.333 m across. FreeCAD
builds the pod as a round segment is built (§3.9): the outline, closed by the axis between its two
ends, bounds a face that is revolved a full turn. Both ends are points on the axis, so it needs no
end face. The surface lies on the spans revolved within $2.2 \times 10^{-14}$ m, the rounding of the
check itself, and its volume is the spans' exact $\pi \int \rho^2 \, dx$ within $10^{-9}$ of it.
OpenVSP's own surface of a 4 m pod of fineness 5 lies within $1.6 \times 10^{-4}$ m of FreeCAD's,
both ways: OpenVSP draws each circle around the axis as cubics, whose radius departs most at 45°.
A pod is symmetric about every plane through its axis, and every mirror plane contains the axis,
so none is refused. OpenVSP takes only $4k + 1$ points around a pod, from 5 to 1001, where a
fuselage takes $8k + 1$, and rounds any other count up; the reader refuses another count. Its
points along the whole body are its `Tess_U`, from 2 to 1000. OpenVSP's end caps leave a pod's
surface where it is, since both its ends are points, so they are neither read nor written
(measured 2026-12-17).

**The ellipsoid** (implemented 2026-12-17, IP-OML-54). `[segment.ellipsoid]` holds `radii_m`, its
radii $a$, $b$, $c$ along $x$, $y$ and $z$. As OpenVSP 3.50.5 places it, it runs along $+x$ from
its origin to $2a$, centered at $(a, 0, 0)$. FreeCAD builds a unit sphere, scales it by $a$, $b$
and $c$ along the three axes and moves it by $a$ along $x$. A sphere is a rational surface and an
affine map keeps it rational with the same weights, so the result is one exact rational B-spline
face: its points meet the equation $\left((x-a)/a\right)^2 + (y/b)^2 + (z/c)^2 = 1$ within
$10^{-12}$ of the radius. OpenVSP's own surface of radii 1, 0.5 and 0.3 m lies within
$3.8 \times 10^{-4}$ of the radius of it, its peak on a 240 by 240 grid of its parameters. The
ellipsoid is symmetric about $y = 0$ and $z = 0$, and
about every plane through its axis only where $b = c$; the reader refuses another mirror plane,
naming it, and the import checks each against OpenVSP's surface as it does a fuselage's, since
the ellipsoid's parameter around a section runs as a fuselage's does, from $+y$ through $-z$.
Its points around are $4k + 1$, from 5 to 1001, as a pod's are, and its points along the whole
body its `Tess_U`. It has no `Length`: OpenVSP measures its rotation center `Origin` along its
whole length $2a$, so at `Origin` 0.5 it turns about its center, and the import folds the center
in by that length (measured 2026-12-17). Its end caps, at its two points, are neither read nor
written.

**The Cobra is defined by what it means.** No FreeCAD surface represents it exactly. OpenVSP
defines it as a formula: at each position along the body, a superellipse rib whose half-width and
half-heights follow superellipse outlines in plan and side view, each joined aft to a tangent
line, and whose exponent blends from the nose value to the aft value by a cosine; the ribs are
spaced along the body by a power law. OpenVSP itself only approximates that formula, with cubic patches to a
tolerance. So the definition holds the formula's parameters, the formula is written out below,
and FreeCAD builds an approximation of the formula, not of OpenVSP's patches, within the
approximated class's tolerances (§3.5).

**The Cobra's parameters** (implemented 2026-12-17, IP-OML-55). `[segment.cobra]` holds OpenVSP
3.50.5's thirteen parameters, each under a name for what it sets
([oml_definition.md](../schemas/oml_definition.md)):

| Key | OpenVSP | Symbol | Meaning |
| --- | --- | --- | --- |
| `nose_x_radius_m` | `XradN` | $a$ | the nose's length, from the tip to its top |
| `x_power` | `PowX` | $p$ | the outlines' nose exponent |
| `nose_y_radius_m` | `YradN` | $b_W$ | the half-width at the nose's top |
| `nose_upper_radius_m`, `nose_lower_radius_m` | `ZradNU`, `ZradNL` | $b_U$, $b_L$ | the half-heights there, above and below |
| `nose_upper_power`, `nose_lower_power` | `PowNU`, `PowNL` | $n_{U,N}$, $n_{L,N}$ | the nose sections' exponents, above and below |
| `aft_length_m` | `XlenA` | $L_A$ | the aft body's length, from the nose's top to the aft section |
| `aft_y_radius_m` | `YradA` | $r_W$ | the aft section's half-width |
| `aft_upper_radius_m`, `aft_lower_radius_m` | `ZradAU`, `ZradAL` | $r_U$, $r_L$ | its half-heights |
| `aft_upper_power`, `aft_lower_power` | `PowAU`, `PowAL` | $n_{U,A}$, $n_{L,A}$ | its exponents |

**The Cobra's formula**, from OpenVSP 3.50.5's `CobraGeom.cpp`. The segment runs along $+x$ from
its tip at its origin to its flat aft face at $x = a + L_A$; write $X = x - a$, measured from the
nose's top. Three outlines give the section's size along the body: its half-width $W(X)$ in plan
view, and its upper and lower half-heights $H_U(X)$ and $H_L(X)$ in side view. Each is the same
construction with its own nose radius $b$ and aft radius $r$ ($b_W$ and $r_W$ for the width, and so
on): the nose superellipse

$$
\left|\frac{X}{a}\right|^{p} + \left(\frac{\rho}{b}\right)^{p} = 1,
$$

with $\rho$ the distance from the axis, from the tip at $X = -a$ to the tangent point $X_0$, then
the straight line from $(X_0, \rho_0)$ to the aft point $(L_A, r)$. The tangent point is where the
line through the aft point touches the superellipse: behind the nose's top, $0 < X_0 < \min(a, L_A)$,
when the aft radius is smaller than the nose's; ahead of it, $-a < X_0 < 0$, when it is larger; and
the top itself when they are equal. Where the aft point lies inside the superellipse ($L_A < a$
and $r$ below the curve there) no tangent exists, and the line starts from the top, $(0, b)$, with
a crease, as OpenVSP takes it; FreeCAD keeps the crease. A nose radius of 0 makes that outline the
line from the tip to the aft point, and an aft radius of 0 a pointed end.

At each $X$ the section is a superellipse in each half, above and below $z = 0$:

$$
\left|\frac{y}{W}\right|^{n_U} + \left(\frac{z}{H_U}\right)^{n_U} = 1 \quad (z \ge 0), \qquad
\left|\frac{y}{W}\right|^{n_L} + \left(\frac{-z}{H_L}\right)^{n_L} = 1 \quad (z < 0).
$$

Each half's exponent $n$ is its nose value up to $X_s$, the last of $0$ and the tangent points of
the width's outline and that half's height outline, and blends by a cosine to its aft value at the
aft section:

$$
n(X) = n_N + \frac{n_A - n_N}{2}\left(1 - \cos\frac{\pi (X - X_s)}{L_A - X_s}\right),
\qquad X_s \le X \le L_A.
$$

OpenVSP spaces its ribs along the body by $X = -a + (a + L_A)\,u^{p}$ and places each point of a
section by keeping the ratio $y/z$ of the direction it is asked for; both are how OpenVSP samples
the surface, not part of its shape.

**What a Cobra may hold.** Every exponent is from 1 to 10, the range OpenVSP holds. At 1 an outline
or a section is straight lines that meet at a corner on each axis, so the nose's outline meets its aft
line at a corner at the top; where the aft point lies outside the nose's line carried on,
$R_A > b\,(1 + L_A/a)$ with $R_A$ the aft radius of that outline, the outline is one straight line
from the tip to the aft point. Both are the limits of the outlines of exponents just above 1. The two lengths must be above 0,
since OpenVSP crashes at a nose length of 0 and fails at an aft length of 0; a radius may be 0, as
OpenVSP takes it, but the body must have a width and a height somewhere (measured 2026-12-17).
A Cobra is symmetric about $y = 0$; about $z = 0$ where its upper and lower radii and exponents are
equal; about $y = \pm z$ where its half-widths equal those as well; and about every plane through
its axis where, besides, every exponent is 2, so that every section is a circle. The reader refuses
another mirror plane, naming it, and the import checks each against OpenVSP's surface, whose
parameter around a section runs as a fuselage's does. Its points around are $4k + 1$, from 5 to
1001, and its points along the whole body its `Tess_U`. It has no `Length`: OpenVSP measures its
rotation center `Origin` along its whole length $a + L_A$. It closes its own aft end with a flat
face, the second half of its parameter along the body, which no end-cap option moves, so its caps
are neither read nor written. The export clears OpenVSP's `NoseULSymm` and `AftULSymm`, which would
otherwise copy the upper values over the lower ones; the import reads the lower values OpenVSP
builds, which are the upper ones where a flag is set. The import refuses a Cobra the definition
cannot hold, naming OpenVSP's parameter (measured 2026-12-17).

OpenVSP's surface lies on the formula within twice its own fitting tolerance behind the nose
where the aft lines are tangent: within $1.4 \times 10^{-4}$ of the body's size on the default,
a tapered, a creased and a pointed-aft Cobra, and within $5 \times 10^{-5}$ on a tapered one with
every exponent 1.2 or 1.5 (measured 2026-12-19). It departs in three places, all OpenVSP's: its
first span behind the tip, which leaves the tip with no slope, by up to 0.9 % of the size where the nose's
exponent is 1, though a Cobra with every exponent 1 is on the formula to rounding behind that span; the aft line of a Cobra wider aft
than at its nose, where OpenVSP's tangent search stops short; and sections much taller than they
are wide, which its cubics around the section cannot hold, up to 3 % of the size on a nose of no
width, though they meet the formula's outlines. §6 judges all three as differences
([OQ-DES-OML69](#open-questions)).

**The Cobra's solid** (built 2026-12-19, IP-OML-72, [`oml/cobra_fit.py`](../../src/Fuselage/tools/oml/cobra_fit.py) and
[`oml/superellipse.py`](../../src/Fuselage/tools/oml/superellipse.py)). The formula is fitted as four B-spline surfaces, one for each quarter of the body between
$y = 0$ and $z = 0$. FreeCAD is given their poles and knots, and closes the aft end with a flat face.

- **The formula separates.** A point of the surface is $(x,\; W\,\eta,\; H\,\zeta)$, where $(\eta, \zeta)$ is a point of the superellipse of half-width and half-height 1 with the
  section's exponent. So the surface is made from curves: along the body $x$, $W$, $H_U$, $H_L$ and the two exponents, and around it the superellipse
  of each exponent. Each curve is a run of quintic pieces that take its own value and first two derivatives at their ends, so every surface is
  continuous in curvature both ways.
- **Around the body** the superellipse is built with the caps of §3.5. Where every section of a half is an ellipse the surface is a rational conic around
  the body, which is exact. A half whose exponent changes uses the same knots for every section, placed so that each section's cap ends at the same knot. Between 1 and 2
  a cap's length grows without limit as the exponent nears 2, and from 1.98 the knots stop following it.
  Below 2 a cap ends inside the formula's half-width, by at most 0.002 % of it, and from 2 up it does not. Each section is widened by that amount, so that an upper and
  a lower half of different exponents have the same edge along the side.
- **Along the body** the parameter is the length along the nose's curve at its largest radius, and then the distance. The nose's curve is blunt at the tip, where $x$ would not do as a parameter.
  The outlines have the same caps, at the tip and at the nose's top.
- **Where an outline's curvature steps,** from the nose's curve to the straight aft line, or at the start of a blend of exponents, the fit goes evenly from one side to the
  other over a window, as §3.5 does at any step. A window across the nose's top may be shorter than the cap there. It then starts from the cap, and the rest of the cap is kept before it.
- **At a crease** the surface is split into two that meet in an edge, and the crease is kept. An outline that is one line from the tip is built as one.
- **The limits** are §3.5's. An outline's cap or window takes at most two fifths of the distance, a section's cap a half, and a blend's window a quarter, so
  that they still fit where they meet. The pieces are halved where a section or an outline misses a limit, checked against the formula at 9 places along and 13 around each
  piece. One that needs more than eight rounds is refused. None did among 1140 random Cobras: 820 over the whole range of exponents, whose radii were 0 in many, and 320 whose aft radii were
  close to the nose's.

A fit takes 1 to 15 seconds and a quarter some 150 by 100 poles. Two kinds of blend are refused, naming the open question, because the section's curve changes kind on the way: a half whose
exponent is 2 or less at one end and above 2 at the other ([OQ-DES-OML101](#open-questions), IP-OML-113, **not yet implemented**), and one whose exponent is 1 at one end
only ([OQ-DES-OML102](#open-questions), IP-OML-114, **not yet implemented**).

**The stack is a kind of segment** (decided 2026-12-15, [OQ-DES-OML53](#open-questions)). It holds
a chain of sections, each placed from the one before by OpenVSP's three offsets (`XDelta`,
`YDelta`, `ZDelta`) and three rotations (`XRotate`, `YRotate`, `ZRotate`), applied in that order,
so that section $i$'s placement is $M_i = M_{i-1}\,T(\Delta_i)\,R_x R_y R_z$; each section carries
its loft controls, measured in its own frame as OpenVSP measures them; and the chain has OpenVSP's
free or loop policy, under which the last section is a copy of the first and the surface closes
into a ring, its seam joined in position only, as OpenVSP joins it.

It is built in two steps, each exact. First the loft (§3.7) is built for the same sections laid
along a straight axis, each the distance $\lvert\Delta_i\rvert$ from the one before, which is the
center distance OpenVSP's stack uses to scale its controls. Then each span's patches are moved
into place: a span is a quintic blend along the body, and of its six rows of control points the
three at its start are a point of the first station plus that station's own direction and
curvature vectors, and the three at its end the same for the second station. Each group of three
is moved by its own station's placement. A rigid motion moves points and vectors without
distortion and keeps every weight, so each patch is still a rational Bézier patch FreeCAD holds
exactly. Where controls are blank they are solved (§3.3) on the placed stations, since a stack's
blank directions depend on where its stations actually are; the solve is a weighted sum of station
positions, which a rigid motion keeps exact. A mirror plane applies only if every station's
placement maps it to itself, and is otherwise refused, naming the station. OpenVSP leaves each
section along its own axis, so a section stepped backward without a turn is still left forward
and the surface folds back past it, as OpenVSP's does.

![a span's six rows of control points: the straight loft's rows near each station moved by that station's own offset and turn](img/oml_layout/stack_construction.svg)

Measured against OpenVSP's stack on a bent duct, a twisted duct, a looped torus and a looped
nacelle with a section stepped back, the construction adds nothing to the difference the same
sections show as a fuselage, and every body builds as valid FreeCAD geometry
([oml53_stack_prototype.csv](../data/oml53_stack_prototype.csv)). **Implemented** (IP-OML-57):
the tests hold the same five bodies to the prototype's figures, 3 × 10⁻⁵ to 1.2 × 10⁻⁴ m.

A stack whose controls are blank differs from OpenVSP's by much more where its sections move
sideways from one another: 9 to 74 mm on bent ducts 2.8 m long, by which controls are blank and the
continuity ([oml57_stack_blank_controls.csv](../data/oml57_stack_blank_controls.csv)). This is the
difference §3.3's solve was already decided to have from OpenVSP's, not one the stack adds:
the same centers without turns are 4 to 29 mm apart as a fuselage, and OpenVSP's own stack and
fuselage through them are one surface to 2 × 10⁻¹⁵ m.

A loop gives neither its last station's section nor its place in the file, since both are the first's.
A stack is refused the `round` declaration, since it has no one straight axis. Its controls' angles may
be up to ±π, twice a fuselage's limit, since OpenVSP's own nacelles turn back with angles of −165° and −180°.

**A fuselage station may be rotated** (decided 2026-12-15, [OQ-DES-OML55](#open-questions)). It
carries three rotations, one to one with OpenVSP's `XRotate`, `YRotate` and `ZRotate`, applied
about its center after it is placed along the body, $M_i = T(x_i)\,R_x R_y R_z$, not chained from the
station before as a stack's placements are. It is built by the stack's move: the loft is built
unrotated and each span's three rows of control points at the station are rotated with it, and
blank controls are solved on the rotated stations. A mirror plane that a station's rotation does
not map to itself is refused, naming the station; a rotation about $y$ keeps the plane $y = 0$.
`Spin`, which re-parameterizes a section rather than moving it, stays refused. Each rotation is at
most half a turn either way, OpenVSP's own limit. A station that is turned ends the run of a `round`
segment, which is refused, since its stations all face along one axis. Measured, a tilted or
turned section adds nothing to the difference the same sections show unrotated, within
3 × 10⁻⁵ m ([oml55_fuselage_rotations.csv](../data/oml55_fuselage_rotations.csv)). **Implemented**
(IP-OML-59): the tests hold the same six bodies to the prototype's figures.

Data: [oml49_openvsp_components.csv](../data/oml49_openvsp_components.csv).

### 3.12 What each combination of features does

Reviewed and measured 2026-12-19, before building what is left: every cross-section type (§3.1) with every feature a body may have. A cell says
**built** (measured, with no defect found), what is open or not yet built about it, or **refused** with the reason. A
refusal here is a decision, not a gap.

"Rounded" is the rounded rectangle with any keystone, skew and uneven corners. "Smooth" is the ellipse, the superellipse, the general
fuselage section and the airfoils, laid out by §3.3's item 13. In its column, **built** is said of the ellipse, the superellipse and the airfoils §3.10 builds. The general fuselage section has no loft yet (IP-OML-115).
A wedge is drawn through points with a $t$ each, so it is as a free-form section, and beside spiral corners it waits on OQ-DES-OML97 with them. A superellipse's curvature jumps at its widest points where its halves differ, so a slew leaves a crease there, 1.7° on the sections tried.

| Feature | Rounded | Square corners | Circle | Spiral corners | Free-form | Point | Smooth |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Leaves straight, beside a rounded station or a circle | built; [OQ-DES-OML100](#open-questions) where the corners use up a side at one station only | built; [OQ-DES-OML94](#open-questions) where sides lean | built | built | built; creases accepted (below) | built | built; OQ-DES-OML100 as rounded |
| Beside a free-form station | built; creases accepted | built | built | [OQ-DES-OML97](#open-questions) | built | built; creases accepted | built |
| Angle or curvature | built; [OQ-DES-OML76](#open-questions) | built; [OQ-DES-OML71](#open-questions) with a curvature and unequal angles | built | built | built; OQ-DES-OML76 at a jump in curvature | built | built |
| Slew | built; [OQ-DES-OML93](#open-questions) | built | built | built | built; OQ-DES-OML93 at a jump in curvature | built | built; OQ-DES-OML93 at a jump in curvature |
| Four sides set differently | built | built; OQ-DES-OML71 | built | built | [OQ-DES-OML95](#open-questions) | built; [OQ-DES-OML98](#open-questions) | OQ-DES-OML95 |
| Controls blank | built | built | built; [OQ-DES-OML77](#open-questions) | built, to FreeCAD's degree limit | built; OQ-DES-OML95 where the sides are found different | built; OQ-DES-OML77 | built; OQ-DES-OML95 where the sides are found different |
| Some sides blank | built; [OQ-DES-OML78](#open-questions) | OQ-DES-OML71 | built; OQ-DES-OML77 | built; OQ-DES-OML78 | OQ-DES-OML95 | built; OQ-DES-OML77 | OQ-DES-OML95 |
| Cusp | has none | has none | has none | has none | [OQ-DES-OML75](#open-questions) | has none | OQ-DES-OML75 |
| Mirror plane | built; refused unless symmetric about the plane | refused where a plane crosses a corner | built | built | built; refused unless symmetric | built; refused where its sides are not symmetric | as free-form |
| Moved, turned, or in a stack | built | built | built | built | built | built; OQ-DES-OML98 beside a rolled station | as straight |
| Flat, open or point end | built | built | built | built | built | closes by itself | built |
| Round, edge or sharp end | [OQ-DES-OML96](#open-questions) | built; OQ-DES-OML96 | OQ-DES-OML96 | OQ-DES-OML96 | OQ-DES-OML96 | closes by itself | built; OQ-DES-OML96 |
| Export, own stations only | built; [OQ-DES-OML79](#open-questions) with some sides blank | as rounded | as rounded | built, as its edit curve | built | built | built, as its edit curve beside a rounded station |
| Export, stations added | built; [OQ-DES-OML88](#open-questions), [OQ-DES-OML91](#open-questions) | built; OQ-DES-OML91 | built; OQ-DES-OML91 | built; OQ-DES-OML91 | built | [OQ-DES-OML89](#open-questions) | as free-form |

A cap whose end also has an angle or a slew, or whose top and bottom corners differ in kind, is further from OpenVSP's than the limits allow
([OQ-DES-OML90](#open-questions)), and the stations added to a stack or a body with a turned station are
[OQ-DES-OML92](#open-questions).

The bodies that are not lofts take fewer features. None has stations, loft controls or end caps of its own:

| Kind | Mirror planes | Copies, placement, children | Export and import | Open |
| --- | --- | --- | --- | --- |
| Round run of circles (§3.9) | every plane through its axis | built | built, with stations added as for circles | caps on an angled end, OQ-DES-OML96 |
| Revolved cross-section (§3.9) | every plane through its axis | built | built | [OQ-DES-OML80](#open-questions), and the airfoils' own questions, OQ-DES-OML81 to 86 |
| Pod, ellipsoid (§3.11) | where the shape has them | built | built | nothing |
| Cobra (§3.11) | where the shape has them | built | built | exponents that leave 1, OQ-DES-OML102, or pass from 2 to above it, OQ-DES-OML101 |
| Stack (§3.11) | where every station's placement keeps the plane | built | built, with its own stations | OQ-DES-OML92 |

**Creases that are accepted.** Beside a free-form station points are joined at equal $t$, as OpenVSP joins them
([OQ-DES-OML34](#open-questions)). Where one of the two sections has a round corner, its speed in $t$ jumps at the
corner's joints, and that leaves a crease there between the stations: 0.3° to 15° over the sections measured,
depending on how the two stations' labels fit. Labels written by the tool above keep it small. A joint at a station stated C0, a vertex, and a
square corner between two parallel square corners are creases the definition asks for.

**How it was measured.** The loft was built for 1,716 bodies of three stations, 12 section types between 13 neighbors
with 11 settings of the controls ([oml_coverage_loft.csv](../data/oml_coverage_loft.csv)). Of them 1,242 build, none runs backward along the body, and none is wider or
higher than 1.16 times its largest station. The other 474 are each refused for a reason in the table. Besides: 2,275 bodies with one to three mirror planes, whose cut
edges all lie on the planes and cross them square, or which are refused; 440 bodies in FreeCAD, every one of the 325 buildable one valid closed solid; about 900
moved, turned, bent and twisted bodies; and about 480 exports to OpenVSP, each read back and compared. The sections did not include one whose corners use up a side,
which was found afterwards (§3.3).

---

## 4. Import from OpenVSP — §4

**Implemented** (IP-OML-5, IP-OML-6, IP-OML-30, which reads the analysis tessellation, and
IP-OML-15, a file that holds the export's added stations). The import reads a `.vsp3` through OpenVSP's Python API, not its XML:
the XML's section-type labels are stale and have already produced wrong answers
([cowl.md §1.1](cowl.md#11-what-the-model-actually-contains)). It fills the definition (§2) from
the model, takes the mirror planes as an input, since a `.vsp3` does not record them, and writes
both into a fresh definition file (§2.3). OpenVSP's component symmetry becomes the definition's
copies (§2.1): each `Sym_Planar_Flag` bit (XY, XZ, YZ) a plane by its normal, and
`Sym_Axial_Flag` (X, Y, Z) with `Sym_Rot_N` the axis and its count (IP-OML-39). Only copies in
the model's own frame are read: `Sym_Ancestor` 0, or 1 with `Sym_Ancestor_Origin_Flag` on for a
component with no parent. Otherwise the copy is made about another origin (with the flag off, about
the component's own, which moves a YZ copy by twice the component's $x$ position; measured
2026-12-16), and the import refuses it. It refuses too a copy in the plane of a mirror plane it is
given (§3.2). Each component of the OML becomes one segment, with the mirror planes given for it;
the import is given their names, each with its mirror planes, and names each segment after its
component (decided 2026-12-15, [OQ-DES-OML46](#open-questions); IP-OML-43). The definition's
own name is given too, since no component's is the shape's. A name that is not exactly one
component of the model, or one given twice, is refused. On the command line each component is
written `NAME=plane:ny,nz/plane:ny,nz`.

Each component's placement is read as its segment's (§2.1; IP-OML-69): its stations from its own
origin, its location and rotations from `XForm`, with a nonzero `Origin` folded into the location,
and its parent by name. The import refuses, naming the component and the flag, a child attached to
its parent in translation or rotation alone, and a child whose parent is not among the components
imported. Each segment's symmetry is checked against its mirror planes in its own frame.

The import reads a fuselage, a body of revolution (§3.9), and a pod, an ellipsoid and a Cobra
(§3.11). It refuses, naming the component and what it found, any other kind of component, a fuselage marked as a
void (`Negative_Volume_Flag`), and a station, or a body of revolution's section, that OpenVSP moves, turns or scales off its place
(`DeltaX`, `DeltaY`, `Theta`, `Scale`, `ShiftLE`) or gives a chevron, since the definition holds
none of these. It reads a fuselage station's three rotations (IP-OML-59) and refuses its `Spin`. **Implemented** (IP-OML-44). Each of the five moves OpenVSP's surface of today's nose
by 0.014 to 0.021 m when set at one station; OpenVSP 3.50.5's fuselage section has no `DeltaZ`.

The import reads a stack (§3.11; IP-OML-57) with its offsets, turns and policy. It refuses, naming
the station, what would move a section without the definition holding it: `Spin`, which renumbers the
points around a section, and a section's `VAlign`; and it refuses a loop that starts at a point. A stack's `Origin` is left out, since
OpenVSP 3.50.5 moves nothing by it.

Before building, it checks that OpenVSP's own surface is symmetric about each specified plane,
by evaluating it at mirrored points, and refuses the shape, naming the plane and the largest
asymmetry found, if it is not within tolerance. A mirror plane is a claim about the design, and
the import does not enforce a symmetry the authored shape does not have. A pod or a body of
revolution is not evaluated: it is symmetric about every plane through its axis, which every mirror plane contains, and the
search's starting guesses follow a fuselage's parameters around a section, so on a pod it reports
the far side, 1.6 m on a pod 0.8 m in radius. A slew that breaks a given
plane, nonzero on a side whose middle the plane crosses, is caught exactly from the station's
values before the surface is evaluated, and refused naming the station, the side and the plane
(§3.2); OpenVSP's own station ties do not prevent such a slew, so a model with its default ties can
carry one ([OQ-DES-OML20](#open-questions)). **Implemented** (IP-OML-60).

**The file is authoritative** (decided 2026-12-13, [OQ-DES-OML29](#open-questions)). The import
writes every station the file holds, as the file holds it, and makes no reference to any earlier
definition. A file the export wrote is read like any other: the stations the export added between
the definition's own (§5) become stations of the new definition, and a station written as an
`EDIT_CURVE` comes back as the free-form type its curve type names (§3.1), a `bezier_spline` for
every station the export writes. So an export followed by an import does not return the definition
that was exported wherever the export added stations or wrote `EDIT_CURVE`s. On today's tail, the
span between its two rounded rectangles comes back as 10 `bezier_spline` stations with blank
controls and C2, and today's nose comes back with its 4 stations as `bezier_spline`s. That is
intended: a file that was not edited in OpenVSP has no reason to be imported, and one that was comes
back as the designer saw it there. Such a definition's free-form spans are laid out in OpenVSP's
parameter $t$ ([OQ-DES-OML34](#open-questions)), with a set angle on a cubic section measured from
the direction [OQ-DES-OML35](#open-questions) decided (§3.3).

---

## 5. Export to OpenVSP — §5

**Implemented** (IP-OML-4, IP-OML-10, IP-OML-24, and IP-OML-13, the stations it adds), with the
definition's analysis tessellation written in place of OpenVSP's default of 17 points around
the circumference (IP-OML-30). **Not yet implemented:** the cases of the added stations named below.
`python -m oml.added_stations DEFINITION.toml OUT.vsp3`, run from `src/Fuselage/tools`, finds how many
stations each span needs, writes the file, runs the equivalence check (§6) on it and
writes the report beside it; `vsp_io.export` writes a definition's stations as they are. The export writes a `.vsp3` from the definition through the same API:
each station, cross-section type and parameter, and loft control, set to the definition's
values, with a side that sets a curvature and leaves its direction blank written with the
direction the loft finds at that side's middle set (§3.3, IP-OML-61): its angle, its strength and,
where the stations' centers move sideways, its slew, the part along the side. Measured in OpenVSP
3.50.5, its surface then leaves all four sides in the direction found and does not move when it is
rebuilt or reopened. The definition's copies are written
as the component's symmetry flags, leaving `Sym_Ancestor` and its origin flag at OpenVSP's
defaults, which copy a component with no parent about the model's origin (IP-OML-39), each segment as one fuselage component of its name (IP-OML-43), placed as §2.1 says: its parent's component created first, the child attached to it in translation and rotation, its location the segment's with its first station's position added along its turned axis, less the parent's first station's, so that the component's stations start at its origin, its rotations in degrees and `Origin` 0. A child with copies is written `Sym_Ancestor` 0, which copies it about the model's origin as the definition does (IP-OML-69). A shape that came in through §4 goes back out with the same values it came in with. The
exported file is then opened again through the API and checked against the definition, so that
a value the API silently clamps or ignores is caught.

**A revolved cross-section** goes out as OpenVSP's body of revolution (**implemented**, IP-OML-47):
its section's type and parameters, its `Mode`, and for a ring its `Diameter` and `Angle`, which act
in no other mode and are not written there. OpenVSP counts points along the section by `Tess_W` and
around the axis by `Tess_U`, the other way about from its other components. The component has no
cross-section id, so its section is reached by parameter name, and OpenVSP's functions for an edit
curve's points cannot be used on it. The points are parameters, whose values can be set but whose
number, 13 at first, no function changes. So the export writes the open model to a temporary file,
changes the number there, reads it back, and then sets each point's value; a parameter $t$ is held
between its neighbors' last values, so the values are set again until they hold. OpenVSP keeps two
points' $t$ at least 4 × 10⁻⁴ apart, and a section with closer ones is caught by the check on the
file written. A spiral-cornered section goes out as its edit curve, within the same tolerance as at
a station (§3.6).

**The export adds stations to hold a tolerance** (decided 2026-12-01). OpenVSP evaluates the same
definition differently from the FreeCAD construction in three ways:

- it measures angles from its assumed circle;
- it splines controls around the whole section;
- it joins points of equal parameter rather than corresponding features.

So its surface departs from the FreeCAD OML between stations wherever these matter. The export
therefore writes, between the definition's own stations, additional stations taken from the
FreeCAD OML, as many as keep OpenVSP's surface within the equivalence tolerance (§6). The
definition's own stations go out with their own values; the added ones are generated.

**How the added stations are made** (decided 2026-12-02, [OQ-DES-OML12](#open-questions)):

- **Which spans.** Only spans where OpenVSP departs from the FreeCAD OML: those where an angle,
  curvature or slew is nonzero on a non-circular section, or where a circle meets a rounded
  rectangle. A slew counts because OpenVSP turns it about its assumed circle's direction rather
  than the section's true normal (§2.4, step 2; §3.3 "The slew"), which differ on a non-circular
  section (derived; not yet measured). A span this rule leaves alone is measured all the same, and
  is written with edit curves if it is over a tolerance. Where one span has edit curves, so has
  every span that does not close to a point: the station two spans share has one section, whose
  parameter has to serve both.
  A span that closes to a point gets none, and is written with the definition's own controls,
  rescaled to the export's length scale. It is not exact: OpenVSP spreads a point's controls over
  only four samples around it, and the spread sags by 2.8 % between them (§2.4, step 5). How such a
  span is brought within tolerance is [OQ-DES-OML89](#open-questions).
- **Section.** Each added station is the FreeCAD OML's section by a plane across the body,
  $x = x_k$, since an OpenVSP station is planar. Where the loft's sections between the span's
  stations are rounded rectangles, it was decided to be an OpenVSP rounded rectangle, with the
  derivatives given below. Measured since, that misses the tolerance on direction at any count, so
  the export adds no station to such a span, and refuses one that needs them, until
  [OQ-DES-OML88](#open-questions) is decided. Where the sections are
  not rounded rectangles, the span is an edit-curve span (next bullet). That is so wherever a station's sides carry
  different controls, as on today's tail, where a rounded rectangle departs from the section by up to
  0.81 mm, and where a circle meets a rounded rectangle, as on today's nose, where it departs by
  1.5 mm (measured 2026-12-11, [oml30_nose_controls.csv](../data/oml30_nose_controls.csv)).
- **A stack, or a fuselage with a turned station, is written with its own stations only** (IP-OML-57,
  IP-OML-59). The planes across the body above need sections that all stand across one straight axis, which
  these do not have. Its export is still checked, and reports a span over a
  tolerance. How stations are added to one is [OQ-DES-OML92](#open-questions).
- **Edit-curve spans** (decided 2026-12-10, [OQ-DES-OML27](#open-questions)). Every station of
  the span, the added ones and the definition's own two at its ends, is written as a closed
  cubic-Bézier edit curve of the loft's plane section, so that OpenVSP joins every pair of
  neighbors by the loft's own correspondence:
  - *Frame.* The station's center is midway between the section's highest and lowest points, its
    height is the distance between them, and its width is twice the section's half width at the
    center's height. OpenVSP's four quarter points, $t$ = 0 to 3 (right side at the center's
    height, bottom, left, top), are then exact points of the loft. Where one of them has moved past a
    corner's joint, as a slew of 5° on a rounded rectangle moves it, the section cannot be numbered
    and the export refuses the span; what it does instead is [OQ-DES-OML91](#open-questions).
  - *Knots.* Knots sit at the loft's piece joints and at the quarter points, with four segments per
    piece, each the cubic Hermite interpolant of the exact section between its knots. A quarter
    point within half a segment of a knot replaces that knot: OpenVSP 3.50.5 keeps an edit curve's
    points 4 × 10⁻⁴ apart in $t$, and corrupts its heap when two knots come within about 10⁻⁵.
    A piece too short in $t$ for four segments 10⁻³ long has fewer. A superellipse's piece, which is cut at its fit's
    knots, is divided as one piece, with a knot at each of the cuts that the same spacing leaves room for. On a smooth section the quarter points
    are added to the knots and replace none, since its curvature changes everywhere. At the middle of a span the edit curves written for eleven superellipses are within 0.013 mm of
    the loft's own section, 100 mm wide (IP-OML-77).
  - *Parameter.* The piece joints take the same $t$ on every station of the span, and $t$ is linear
    in the loft's own parameter within each piece, and on each side of a quarter point that falls
    inside a piece. Where two edit-curve spans meet, the second takes the first's $t$ at the
    station they share, point for point. A corner that is square at that station and rounded farther along one of the
    spans has two joints there, at one point but at two values of $t$, and the station has one section. So the other span gets a piece of
    no length in that place, whose sections stay at their own point of the surface between the two values, and OpenVSP joins the
    corner to it as the loft does (IP-OML-99). A span touching a free-form station has that station's own
    $t$ (§2.1), and its neighbors take theirs from it. Where an end has an edge, sharp or round cap, OpenVSP
    joins $t$ on the section's bottom half to 4 − $t$ on its top, so the span there has its joints' $t$
    averaged with their mirror images': the cap then joins the points the solid's does, on a keystone or with uneven
    corners as on a symmetric section (IP-OML-102). With four stations added, a keystone's round cap is then 0.85 mm from the solid's in place
    of 1.76 mm, against 0.81 mm on a section without a keystone (measured 2026-12-19); what remains is OQ-DES-OML90's.
  - *Steps of $t$.* Each knot's $t$ is rounded to a multiple of 2⁻¹². This moves no point of the
    section, since $t$ is only a label, and the knots the stations share stay shared. It is needed because
    OpenVSP does not join the curve it is given. It first redraws each section (`VspCurve::ToBinaryCubic`,
    version 3.50.5) as cubics whose ends lie at the section's corners and at repeated halvings of $t$ between them, then
    joins the stations at all those values together. Corners at $t$ = 0.9 and 1.7 put a halving at 1.5
    give or take a rounding error, beside the exact 1.5 of a station without corners, and OpenVSP goes wrong where two
    values nearly coincide. With $t$ as computed its surface was up to 47 mm off its own sections on a
    pentagon joined to a rounded rectangle, and with $t$ in steps of 2⁻³⁰ or 2⁻²⁰ it
    crashed. In steps of 2⁻¹² the halvings of two stations are either the same or well apart, and
    the surface is within 0.004 mm of every section on all seven bodies
    tried, at 0 to 10 stations added (measured 2026-12-19,
    [oml13_label_steps.csv](../data/oml13_label_steps.csv)).
  - *Controls* (decided 2026-12-11, [OQ-DES-OML30](#open-questions)). Where stations are added, they
    carry none: every side's angle, slew, strength and curvature is left unset, with continuity C2, and
    OpenVSP solves for a surface whose direction and curvature are continuous through them. The
    definition's own two stations at the span's ends are written with continuity C0 and no controls on
    the side facing the span; on their other side they keep the definition's controls, rescaled to
    the export's length scale, and where the definition leaves one blank there for the loft to find by
    continuity, the value the loft found is written, since nothing crosses a C0 station. Leaving the ends unset is essential: with the definition's controls
    there, which set both a direction and a curvature, the solve diverges (15.7 mm off with 4
    stations added to today's tail, 704 mm with 8). Where no station is added, the definition's
    own controls are kept on both sides. The import keeps all of these stations as the file holds
    them ([OQ-DES-OML29](#open-questions)).

  On today's tail the curves hold the section within 0.011 mm, and OpenVSP's surface is within
  0.176, 0.105, 0.047 and 0.016 mm of the loft, and 2.8°, 2.2°, 1.9° and 1.1° of its direction, with
  6, 8, 12 and 20 stations added. Today's nose needs none: its own stations as edit curves hold
  0.020 mm and 0.33°.
- **Derivatives, in a rounded-rectangle span** (not built; OQ-DES-OML88). Every added station sets its angle, slew, strength
  and curvature on every side, equal on its L and R sides, from the FreeCAD OML's exact first and
  second derivatives at that side's midpoint, where OpenVSP's assumed circle and the true normal
  agree. Nothing is left to OpenVSP's continuity solve. An edit-curve span carries none of these
  (above): set at the four sides, they leave the corners' direction wrong at every added station, by
  up to 8.9° on today's tail and 24° on its nose, however many are added. Neither of today's bodies
  has a rounded-rectangle span that needs stations, so this rule rests on the station study's
  stand-ins. Measured on two spans of rounded rectangles, it leaves the surface's direction 9° to
  12° wrong with 4, 8 and 16 stations added (2026-12-18,
  [oml88_rounded_span.csv](../data/oml88_rounded_span.csv)).
- **Placement: mid-span spacing, or even spacing in an edit-curve span.** With $N$ stations added
  to a rounded-rectangle span, station $k = 1, \dots, N$ sits at the span's lengthwise parameter

  $$
  s_k = \frac{1}{2}\left(f_k + \frac{\arccos(1 - 2 f_k)}{\pi}\right), \qquad f_k = \frac{k}{N + 1},
  $$

  halfway between even spacing and its inverse-cosine map, which crowds stations toward the middle
  of the span. That is where the error is largest: at the definition's own stations a section's
  corners and sides move outward at the same rate, and four side values carry them exactly, but
  inside the span, as a circle squares up, the corners move faster, and the spline of four side
  values that OpenVSP spreads around an added station cannot follow. In an edit-curve span the
  stations are evenly spaced along the body, $x_k = x_a + k\,(x_b - x_a)/(N + 1)$ between the
  span's stations at $x_a$ and $x_b$: even spacing was
  chosen over mid-span spacing on today's tail, with the controls set (0.125 mm against 0.240 mm with
  20 added, OQ-DES-OML27); the two have not been compared with the controls unset.
- **Count.** Each span gets the smallest $N$, from zero, that brings OpenVSP's surface within both
  between-stations tolerances (§6): 0.1 % of the body's size in distance and 3° in direction
  (decided 2026-12-16, [OQ-DES-OML24](#open-questions)). On today's bodies that is 9 stations
  on the tail (0.083 mm, 1.7°; 8 give 0.108 mm) and none on the nose (0.002 mm, 0.1°). In an
  edit-curve span the error falls faster than $1/N^2$, and
  the count is found by building the span and measuring it (`added_stations.choose`), raising the count
  of each span over a tolerance by one. The error can rise at first, so the search gives up only
  when eight counts in a row have brought it no lower. It took 3 minutes on the tail and 50 s
  on the nose. In a rounded-rectangle span it falls as
  $1/N$, with a constant of about 2.7 mm on the station study's circle-to-square stand-in and 2.5 mm
  on its tail.
- **Zero is often enough where a circle meets a rounded rectangle.** Edit curves make OpenVSP join
  those two sections feature to feature. On today's nose that alone takes the span from 0.161 mm to
  0.020 mm, and to 0.002 mm with every station written as one.
- **An end cap on an angled end is not yet held.** OpenVSP's round, edge and sharp caps start in the
  direction of OpenVSP's surface at the end, so they depart from the solid's where the end station has an
  angle or a slew, and added stations close the gap only slowly
  ([OQ-DES-OML90](#open-questions)). Flat caps, as on today's bodies, do not depend on it.

The measurements behind these choices, and the measurement script that reproduces them, are in
[oml_export_stations.csv](../data/oml_export_stations.csv) and
[measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py).

**Building the export through OpenVSP's API is slow at high station counts.** Each station's
position must be set and the model updated in turn, since the API clamps a station between its
neighbors' last-updated positions: 78 s at 30 stations, about 2.3 h at 102. With edit curves and
unset controls on today's tail the prototype took 5 s with 6 stations added, 24 s with 12 and 108 s with 20;
the export takes 2, 4, 5 and 8 s with 6, 8, 9 and 12, and 0.5 s on the nose (measured 2026-12-18).

---

## 6. Equivalence check — §6

The check (`oml.equivalence.check`) compares a FreeCAD OML solid with OpenVSP's evaluation of a
`.vsp3`, in either direction, and writes a `.json` report of:

- the largest and root-mean-square distance between the two surfaces, measured both ways (each
  surface's points to the other surface), so that a missing or extra region is caught as well as
  a displaced one;
- the same at each station's cross-section, where the difference is OpenVSP's approximation of
  that cross-section, separately from between stations, where it is the two lofts differing;
- the largest angle between the two surfaces' normals at the points where the distance between
  the stations is measured, without the normals' sign, taking the nearest of the faces that
  meet where a point lies on a crease of the solid, and skipping a point where OpenVSP's normal
  has no direction, as at the pole of a flat end cap (IP-OML-31) or at an end station that is a
  point, and searched between the grid
  points for its peak as the distance is (decided 2026-12-16, [OQ-DES-OML62](#open-questions);
  IP-OML-67);
- the enclosed volume and the wetted area, FreeCAD's against OpenVSP's `CompGeom`, and the
  tessellation `CompGeom` ran on;
- each measure's tolerance (IP-OML-31), and pass or fail against it, a measure equal to its
  tolerance passing, with the report's verdict pass only when every judged measure passes
  (IP-OML-16). The caller states whether the file was exported from the definition or authored
  by a designer, which decides what is judged. The tolerances are below.

How each measure is taken:

- **At the stations, FreeCAD to OpenVSP.** Each station's exact section is sampled at 64 points
  and each point projected onto OpenVSP's surface. The search starts from the four places nearest the
  point among the samples of the body, and from four more on each of its two ends, and keeps the nearest result. Samples at the same place count
  as one, since a corner that is square at a station covers a whole stretch of OpenVSP's parameter there. Each step goes to the nearest
  point of the surface's tangent plane, or of one of its two directions, taken on each side of the point apart, because a crease has other directions on its two sides.
  A half and a quarter of each step are tried too. Where the two directions are almost parallel, as on the middle line of a flat end behind a rounded
  corner, the whole step overshoots, and the search crept to a stop 0.011 mm from a point on the surface.
  A point still farther than 10⁻⁴ of the body's length is looked for again by walking over the surface in halving steps. The walk also tries the nearest
  point of the surface's tangent planes and as far again as it has come, because steps in OpenVSP's two parameters alone creep along
  a cap's rim or a corner's crease: 3.6 million steps at one point, and 1.5 mm short of the nearest point
  after 400,000 at another. Compared with walking from three times as many starts, over five bodies and two distances, the result was at most 0.003 mm
  farther (measured 2026-12-19, IP-OML-109).

  OpenVSP's own searches are not used. Its global search takes 4 to 20 s for 150 points and settles in the wrong place beside
  sharp edges. Its local one was used until 2026-12-19. In OpenVSP 3.50.5 it reads outside its memory and ends the process from some starts, on a flat
  end cap and where a corner has narrowed to a few micrometers. Together with its starts it also missed the body for points just inside a flat
  end's rim, where every sample nearby is on the end: up to 0.8 mm was reported for points on the surface itself. The same search now checks an imported
  body's symmetry ([§4](#4-import-from-openvsp--4)).
- **At the stations, OpenVSP to FreeCAD.** OpenVSP's section is taken at the median of the
  parameters those projections landed on, sampled at 64 points around the circumference, and each point's distance
  to the solid measured by OpenCASCADE's exact point-to-shape distance.
- **Between the stations, OpenVSP to FreeCAD.** OpenVSP's surface on a grid of 41 values along by
  64 around, leaving out any within 0.02 of a station's parameter, measured to the solid the same
  way. In a file with added stations the grid has at least four values along each of its spans, and the
  band left out beside a station is at most a tenth of one. Where two neighbors around the body lie
  farther apart than a tenth of its size, as on a free-form section whose parameter covers a long
  side in a small part of a turn, points are added between them. Each of the definition's spans
  and each end cap is searched for its peak on its own, so that the export knows which span to add a
  station to.
- **Between the stations, FreeCAD to OpenVSP.** Every patch of the symmetry cell, the loft's and
  the end caps', at a 5 by 5 grid of interior points, projected onto OpenVSP's surface.
- **Volume and wetted area.** `CompGeom` is run on a set holding the checked fuselage alone,
  since a `.vsp3` may hold several bodies, as today's holds the nose and the tail. It measures
  OpenVSP's tessellation, not its surface: the same tail measured 2.9 % less volume at the
  export's default of 17 points around the circumference than at the committed file's 401, and 0.8 % less at 73.
  So the check runs it at 401 points around, whatever the file holds, and its verdict does not
  depend on the analyst's setting (decided 2026-12-16; IP-OML-31). The file's own value is
  restored afterward.

Today's nose and tail at `U` = 1, against the committed `.vsp3` (measured 2026-12-08):

| Measure | Nose | Tail |
| --- | --- | --- |
| At the stations, largest, FreeCAD to OpenVSP / OpenVSP to FreeCAD | 0.0072 / 0.0072 mm | 0.0005 / 0.0000 mm |
| Between the stations, largest, FreeCAD to OpenVSP / OpenVSP to FreeCAD | 0.113 / 0.117 mm (a finer search finds 0.161 mm) | 2.27 / 2.30 mm |
| Between the stations, root mean square, the same two ways | 0.018 / 0.014 mm | 0.65 / 0.36 mm |
| Volume, OpenVSP relative to FreeCAD | +0.010 % | +0.22 % |
| Wetted area, OpenVSP relative to FreeCAD | +0.006 % | −0.19 % |
| `CompGeom` tessellation, along by around the circumference | 16 by 201 | 16 by 401 |

**The check's grid can miss a narrow peak.** Measured again on 2026-12-11, the nose's largest
difference between stations is 0.161 mm, at x = 21.7 mm between its circle and its first rounded
square. The peak is only about 0.01 wide in OpenVSP's parameter around the body, and the check's 64
points around, 0.016 apart, fall on either side of it and read 0.117 mm
([oml24_loft_fit.csv](../data/oml24_loft_fit.csv)). The check has to search between its grid points
before it can give a verdict, and it does (IP-OML-33): from each of the five largest values on
OpenVSP's grid it searches a square of 9 by 9 points over one grid cell each way, then twice more
around the best found, each a quarter the size, keeping the grid's distance from the stations.
That is 1215 more points; on the nose it finds 0.1608 mm at x = 22.1 mm, and on the tail 2.335 mm
where the grid reads 2.301 mm (measured 2026-12-16). The report gives the grid's largest, the
searched largest and the point where it lies. A local search finds the largest value near the
grid's largest ones, which is what the grid misses, not provably the global largest. It searches
the distance from OpenVSP's surface to the solid. The angle between the normals is searched the
same way, from its own largest grid values, since the grid misses its peak on today's tail by
3.3°, more than its tolerance (decided 2026-12-16, [OQ-DES-OML62](#open-questions)); a verdict on
the angle is judged on the searched largest (IP-OML-67). On today's tail exported with no stations
added it finds 24.7° at x = 219 mm, where the grid reads 21.4°.

**Beside a crease the angle is taken to either face.** Two surfaces can each have a sharp edge, one
lying a little beside the other, well within the tolerance on distance. A point between them lies past
one edge and not the other, and the nearest normals there differ by the whole turn of the edge, up to
90° on a square corner. So where the solid has a crease of more than 0.01 rad within the between-stations
distance tolerance of a point, the angle is to the nearer of the normals on its two sides. And where
OpenVSP's surface has a crease at the point itself, its reported normal is a mixture of its two faces',
half the crease from either, so its normals 10⁻⁴ of a turn to each side are used and the larger angle
kept. On a pentagon joined to a rounded rectangle the first reading was 3.3°, level at any count; the
surfaces agree there to 0.003° on both sides (measured 2026-12-18).

The nose's difference at its stations is OpenVSP's circle, which it draws as four cubics whose
radius departs from the true one by up to 2.7 × 10⁻⁴ of it, 0.0116 mm on the 85 mm circle. The
tail's difference between its stations peaks at the bottom corners, at 45° below the horizontal
on each side, midway along the span: the bottom side's controls (an angle of −30° and a strength
of 0.35) differ from the right and left sides' (−12.5° and 0.83), and the decided loft spreads
them across each corner by its quintic rule where OpenVSP splines them around the section (§2.3,
§3.3). That is the difference §5's generated stations exist to close; its constant there, about
2.5 mm on this span, agrees with it.

**Each measure has its own tolerance** ([OQ-DES-OML3](#open-questions), resolved 2026-11-30): the
two-way distance at the stations, where it bounds OpenVSP's approximation of each cross-section type;
the same between the stations, where it bounds the two lofts' difference, with the direction there;
and the relative differences in volume and wetted area, which catch a gross error such as a missing
region that sampled distances could miss. They are set for the analysis OpenVSP's representation
serves, not against the parts' tolerances, because the parts are cut from the exact FreeCAD solid and
equivalence governs only how faithfully OpenVSP's representation stands for it.

**The tolerances are in proportion to the body's size**, its largest station width or height
(decided 2026-12-16, [OQ-DES-OML24](#open-questions)):

| Measure | Tolerance | On today's bodies, about 100 mm across |
| --- | --- | --- |
| Distance at the stations, both ways | 0.02 % of the size | 0.02 mm |
| Distance between the stations, both ways | 0.1 % of the size | 0.1 mm |
| Angle between the two surfaces' normals, where the distance between the stations is measured | 3° | 3° |
| Volume and wetted area, `CompGeom` at 401 points around | 0.5 % each | 0.5 % each |

The two between-stations limits also set how many stations the export adds (§5). They judge exported
files only: a `.vsp3` a designer drew has no added stations and differs from the loft between its
stations by design, so there they are reported without a verdict. The largest difference found at
the stations is 0.0116 mm, OpenVSP's cubic approximation of the nose's circle. Neither value has been
tested against an aerodynamic result. The check computes them for every report (IP-OML-31) and
judges against them (IP-OML-16): today's nose and tail pass against the committed `.vsp3` as
authored files, and today's tail exported with no stations added fails between its stations, at
2.3 mm and 24.7°, which the export's added stations exist to close (§5; IP-OML-13).

**A segment without stations is judged over its whole surface against the at-stations tolerance**
(decided 2026-12-17, [OQ-DES-OML68](#open-questions)). The pod, the ellipsoid and the Cobra
(§3.11) have no stations to sample at and no spans to sample between, and their whole surface is
OpenVSP's approximation of a defined shape, which is what the at-stations tolerance bounds. So
OpenVSP's surface is sampled on a grid of its parameters and measured to the solid, and the solid's
faces on a grid of theirs are projected onto OpenVSP's, both ways, as between the stations, and
every distance is judged against 0.02 % of the size. The size is the largest width or height the
kind reaches along its body. The angle, the volume and the wetted area are judged as for a loft.
Measured on one case of each, OpenVSP's surface lies from the defined shape at 9.8 × 10⁻⁵ of the
size for a pod, 1.87 × 10⁻⁴ for an ellipsoid and 1.0 × 10⁻⁵ to 6.7 × 10⁻⁵ for a Cobra away from
its nose ([oml68_kind_departures.csv](../data/oml68_kind_departures.csv)). An elongated ellipsoid
that fails would be a finding about OpenVSP's ellipsoid, as the nose circle's 0.0116 mm is. Such a
segment closes to a point at its ends, and there its normal has no direction: at a pointed tip,
such as the pod's tail, every direction of the tip's cone is a normal. So the angle skips a point
at a pole of either surface, as it skips the pole of a flat end cap: on OpenVSP's surface where the
points around the body at that u coincide, within 10⁻⁹ of the size, and on the solid where a face's
parameter derivatives are parallel or one vanishes. The solid's faces are sampled on a 25 by 25 grid
of each face's parameters, planar faces left out, and OpenVSP's surface on the 41 by 64 grid used
between the stations, searched between its points as there (IP-OML-70).
At a crease of the solid, such as a spindle's widest circle or a flat end's edge, or within the distance tolerance of one, the angle is to the
nearer of the two faces' normals, whichever surface the point is taken from, since OpenVSP's surface just
beside its own crease has one side's. A revolved cross-section's poles are at the ends of its section
(OpenVSP's w), not at the ends of u, and OpenVSP gives no normal along a section's front and rear edges,
where it bunches its parameter, so those points are skipped too.

**The Cobra is judged as any other difference** (decided 2026-12-17,
[OQ-DES-OML69](#open-questions)), including where OpenVSP's surface leaves its own formula. In its
first span behind the tip OpenVSP's patches leave the tip with no slope where the formula's nose is
round, up to 0.67 % of the size on the measured Cobras; and where the aft section is wider than the
nose, OpenVSP stops its search for the tangent point short of it, so its aft line lies
4.6 × 10⁻⁴ of the size from the formula. An exported Cobra therefore fails the check at its nose,
and a wider-aft Cobra along its aft body as well. The report states where the largest difference
lies, so that the failing verdict tells the analyst that OpenVSP's model of the Cobra differs from
its definition there (implemented 2026-12-19, IP-OML-71). On OpenVSP's default Cobra the difference is 6.9 mm on a body 2 m wide, within the first
span. The report also lists the Cobra as approximated, with the distance and curvature its fit reached, the length of each half's caps, and the stretches where
an outline's curvature is not the formula's.

**The volume and area of a fitted surface are integrated piece by piece** between its knots in `oml_solid.volume_and_area`. FreeCAD's own `Shape.Volume` takes too few points over a surface
of so many pieces, and was off by up to 1.3 % on the Cobras measured, more than the check's 0.5 %. Its `Shape.Area` was off by up to 0.03 %. On a body with a superellipse it
was off by up to 0.017 %, and on a superellipse revolved by up to 0.065 %, where this holds 0.001 % and 0.0001 %. Where a cut or a union has trimmed a fitted surface, both are
those of a mesh within $10^{-4}$ of the body's length instead, the volume about 0.02 % low.

The between-stations tolerance must admit the loft of §3.3
([OQ-DES-OML2](#open-questions)), since a loft without OpenVSP's ridge differs
from OpenVSP there by design.

The check's job is also diagnostic: run on today's nose, it would report the §1.1 ridge as a
measured difference at a known place, rather than as an offset refused five steps downstream.

---

## 7. Rendered views for the designer — §7

A designer who writes or edits a definition file confirms the result by looking at it
(UC-OML-6). The render workflow builds the FreeCAD OML from a definition file and writes a fixed
set of views of it, with one command and no GUI interaction, so that the check is the same every
time and costs nothing to repeat:

```
uv run python src/Fuselage/tools/oml_render.py src/Fuselage/oml/nose.toml OUT_DIR --u 1.0
```

It writes each view as a PNG into `OUT_DIR`, with `views.json` listing every file and its caption.
Today's nose renders in about 20 s.

### 7.1 The views

- **Shaded views of the solid** from the front, side, top and an isometric angle, with the
  stations drawn on it as section lines and the mirror planes drawn as traces, each labeled.
- **One section view per station**, the cross-section drawn in its own plane with its width,
  height and corner radii labeled from the definition file, so that a mistyped value shows as a
  wrong label beside the shape it produced.
- **One section view midway along each span**, where the loft rather than the definition sets
  the shape.
- **A curvature comb on each section view** and on sections between stations: lines drawn
  normal to the curve at short spacing, each as long as the curvature there times a stated
  scale. The scale is one for every view of a run, so that teeth compare across views: the
  tightest curvature drawn gets a tooth 0.35 of the body's larger half size. A comb shows a curvature step, an overshoot or a flat that should be curved at a
  glance; it is how the §1.1 ridge was first seen, as one tooth 25 mm long on a comb whose
  neighbors are 1.5 mm.

Every view states the file it came from, the `U` it was built at, and the comb scale. A section
view is drawn looking forward, along −x, so that y runs to the right and z up.

### 7.2 Where it runs

The workflow runs in `freecadcmd`, the same interpreter that builds the solid, with no GUI
([OQ-DES-OML6](#open-questions), resolved 2026-11-30). It draws the shaded views with **VTK**,
rendering offscreen from a tessellation of the solid, with the station section lines and
mirror-plane traces drawn on the surface; and the section views and curvature combs with
**Matplotlib**, from the section curves themselves. Both libraries come with FreeCAD's bundled
Python, so the workflow adds nothing to the project's environment; their versions follow the
FreeCAD install. VTK needs OpenGL. On a machine without it, the fallback is Matplotlib for every
view, whose 3-D views have no depth buffer and can show a surface through a nearer one, so they
are marked as such.

The workflow runs on the FreeCAD OML, never on OpenVSP's surface, because it is the FreeCAD solid
that the parts are built from (§2.2).

---

## Parameters

The definition's parameters are OpenVSP's own, read through its API. The cowl's parameters that
place the OML are unchanged.

| Parameter | Source | Unit | Role |
| --- | --- | --- | --- |
| Station positions | `.vsp3` (`FuselageGeom` cross-section placement) | model unit (m) | Where each cross-section sits along the body |
| Cross-section type and parameters | `.vsp3` (`XSecCurve`) | model unit (m), rad | Each station's shape (§3.1) |
| Loft controls | `.vsp3` (`XSec` angle, strength, curvature, slew, continuity per side) | rad, dimensionless | The loft between stations (§3.3) |
| Mirror planes | The definition file (§2.3); supplied to the import (§4) | unit normal, dimensionless | Planes enforced by construction (§3.2) |
| All of the above | The definition file (§2.3, [oml_definition.md](../schemas/oml_definition.md)), when the shape is specified there rather than imported | as above | The designer's encoding of the same definition |
| `U` | Sweep | dimensionless, multiplies every length | Scales the OML with the airframe |
| `oml.scale_m_per_mm`, `oml.length_m`, `oml.offset_x_m`, `oml.reversed` | Cowl JSON ([cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra)), carried in the cowl's sheet as `oml_scale_m_per_mm`, `oml_length_m`, `oml_offset_x_m`, `oml_reversed` | m per mm, m, m, flag | Place and orient the OML in the cowl's frame; unchanged |
| `oml.filename` | Cowl JSON | — | The OML mesh the OpenSCAD path imports; the FreeCAD path builds the OML from its definition instead |

---

## Integration

The OML solid has replaced `oml_blank.surface` as what `cowl_tree.blank` scales by `U` and
hands to the cowl construction (IP-OML-18). `oml_solid.from_definition` builds the solid in
FreeCAD's own interpreter from [`oml/nose.toml`](../../src/Fuselage/oml/nose.toml) or
[`oml/tail.toml`](../../src/Fuselage/oml/tail.toml): the control net is computed in meters and converted
to millimeters as it is handed to FreeCAD (§2.5), so the solid is in millimeters at `U` = 1, and
`cowl_tree.blank` scales it by `U` divided by the sheet's `oml_scale_m_per_mm` and 1000. Every
part `cowl_tree` builds stands on it, the shells with their wall built as below (decided 2026-12-10,
[OQ-DES-OML25](#open-questions)). Nothing downstream of the blank changed its interface; what changed is that the
surface it receives is exact and symmetric by construction. `oml_blank`'s STEP reader remains for
[`cowl.py`](../../src/Fuselage/freecad/cowl.py), the earlier direct port that
[`check_cowl_nose_parametric.py`](../../src/Fuselage/freecad/check_cowl_nose_parametric.py) compares the document tree
against, for `oml_blank`'s own check, and for the studies that compare against the STEP blank.

**The shells' wall on the exact blank.** A shell's wall is each section eroded in its own plane by
the wall thickness $\eta$ (0.6 mm at `U` = 1; `t` in [cowl.md §6.2](cowl.md#62-the-interior-surface-why-it-is-needed-and-what-it-must-be),
which defines it). On the exact blank it is built point by point, with no 2-D offset kernel
(`cowl_interior.eroded_arc_exact`):

1. Points are placed along each edge of the section, 20 per mm and at least 50 per edge, each
   moved onto its own exterior patch and into the section plane by Newton's method. From these,
   the points the surface is fitted through are taken evenly by arc length: twice as many as the
   construction's first fit uses, and at least 400. Each of those is again put on its patch and
   in the plane. All of them lie on the exact section, so no approximated slice curve enters.
2. Each point is moved inward by $\eta$ along the section's normal in the plane: the patch's own normal
   with its component along the body axis removed, then rescaled to unit length.
3. The interior surface is fitted through the moved points, as for every other section source.

The moved points are exactly the eroded section's boundary as long as no point of the section lies
nearer to a moved point than $\eta$. Three shapes break that: a stretch curving tighter than radius $\eta$,
whether hollow or convex; a corner; and a neck narrower than $2\eta$. The first, the third and a sharp
corner make the moved points fold back over each other. A blunt corner turning by an angle a
leaves the point moved in from one side $\eta(1 - \cos a)$ nearer the other side than the wall. A
station is refused, naming the cause, if its moved points fold, leave the section, or turn
between neighbors by enough to thin the wall by more than 0.005 mm (7.4° at $\eta$ = 0.6 mm). There is
no fallback construction: such a section is refused rather than built with a thin wall. The OML's
sections are curvature-continuous, so none of today's cowl sections is refused; neighboring
points turn about 0.6°.

This replaced the earlier construction, which fitted a smoothed cubic to each slice and offset it
with OpenCASCADE's `makeOffset2D`. That kernel refuses, or runs away on, some section curves
depending on how they are represented, which stopped the tail shell on the exact blank. The
earlier construction and its retry ladder were removed by IP-OML-28; [`offset_ladder.py`](../../src/Fuselage/freecad/offset_ladder.py) keeps a
copy of its refit for the studies behind cowl.md OQ-DES-CW36 and CW37.

```mermaid
flowchart LR
    defn["OML definition"] --> build["OML builder §3"]
    build --> solid["OML solid, mm"]
    solid --> blank["cowl_tree.blank<br/>scale by U, place"]
    blank --> cells["cowl cells<br/>(octant, half)"]
    cells --> parts["nose cowl, tail cowl"]
```

---

## Interface

The cowls reach the OML through these two functions. The import and export of §4 and §5 are
[`oml/vsp_io.py`](../../src/Fuselage/tools/oml/vsp_io.py)'s command line, and the equivalence check of §6 is
[`oml/equivalence.py`](../../src/Fuselage/tools/oml/equivalence.py).

```python
# src/Fuselage/freecad/oml_solid.py
def from_definition(name, u=1.0): ...      # the closed OML solid in mm, 'nose' or 'tail'

# src/Fuselage/freecad/cowl_tree.py
def blank(doc, name, oml_name): ...         # that solid as a document object, scaled by U
```

In `cowl_tree` they replaced `oml_blank.surface(name)`, which reads the STEP export;
`oml_blank.blank(name, U, scale_m_per_mm, offset_x_m, reversed_)` still serves [`cowl.py`](../../src/Fuselage/freecad/cowl.py).

---

## Printability

Not applicable: the OML is reference geometry that the cowls are cut from, never a printed part.
The cowls' printability is in [cowl.md §7](cowl.md#7-print-orientation).

---

## Output Artifacts

Every artifact below is written today; the equivalence report carries a verdict on each measure
judged (§6).

| Artifact | Extension | Purpose |
| --- | --- | --- |
| OML solid | in memory, `.FCStd` when saved | The surface the cowls are cut from |
| Exported OpenVSP model | `.vsp3` | UC-OML-2: the OML for OpenVSP analysis and editing |
| Equivalence report | `.json` | UC-OML-3: the measures of §6 and their verdicts |
| Definition file | `.toml` | UC-OML-5: the designer's encoding of a shape; written fresh by the import, read by the export and the builder, never rewritten |
| Rendered views | `.png` | UC-OML-6: the views of §7.1, one file per view |

---

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-DES-OML71 | Where two sides meet at a square corner and their second derivatives, set or found for blank controls, have different parts along the body, what one second derivative does the corner's edge take? | Blocking IP-OML-73, IP-OML-105 |
| OQ-DES-OML72 | Are OpenVSP's general fuselage, file and pilot-view sections held as types of their own or as the free-form types that are the same curves? | Blocking IP-OML-74 |
| OQ-DES-OML73 | Is a rounded joint between two curved segments the arc of its radius tangent to both, or OpenVSP's pair of cubics? | Blocking IP-OML-75 |
| OQ-DES-OML75 | With what tip is a section that has a cusp lofted: the cusp as drawn, one opened slightly, or one cut off? | Blocking IP-OML-79 |
| OQ-DES-OML76 | Is the crease an angle or a curvature leaves wherever an outline's curvature jumps, as at a rounded rectangle's corner joints, removed by a correction or accepted? | Blocking IP-OML-80 |
| OQ-DES-OML77 | How does a circle or point whose blank controls are found differently on different sides change from one side's values to the next, within FreeCAD's degree limit? | Blocking IP-OML-81 |
| OQ-DES-OML78 | At a station that sets some sides and leaves others blank, between spans of unequal length, how is the speed along the body shared between the spans around the corner from a set side to a blank one? | Blocking IP-OML-82 |
| OQ-DES-OML79 | How does the export write a station that sets some sides and leaves others blank, which OpenVSP cannot hold? | Blocking IP-OML-83 |
| OQ-DES-OML80 | What solid does a revolved cross-section make where its outline ends off the axis or crosses it? | Blocking IP-OML-85 |
| OQ-DES-OML81 | How are the two published parts of the 6A-series' mean line joined, which are 5.9 × 10⁻⁴ of the chord apart at a lift coefficient of 1? | Blocking IP-OML-86 |
| OQ-DES-OML82 | Does the definition file hold a table airfoil's coordinates, or name the coordinate file they come from? | Blocking IP-OML-50 |
| OQ-DES-OML83 | How is a table airfoil built that OpenVSP has made thicker or thinner than its table? | Blocking IP-OML-50 |
| OQ-DES-OML84 | How is a cambered 16-series airfoil built, whose mean line is infinitely steep at both ends? | Blocking IP-OML-88 |
| OQ-DES-OML85 | How is a cambered 4-digit airfoil built whose surfaces have a corner too sharp for the fit's limits? | Blocking IP-OML-89 |
| OQ-DES-OML86 | Which limits does the fit of a Kármán–Trefftz airfoil meet at its trailing edge, where the curvature is infinite? | Blocking IP-OML-90 |
| OQ-DES-OML87 | Where do the quarters of a free-form section start, when the tool labels it by length and it has no point labeled $t$ = 1, 2 or 3? | Blocking IP-OML-91 |
| OQ-DES-OML88 | How are stations written when the export adds them to a span whose every section is a rounded rectangle? | Blocking IP-OML-92 |
| OQ-DES-OML89 | Where does the export put the stations it adds to a span that closes to a point? | Blocking IP-OML-93 |
| OQ-DES-OML90 | How does the export hold a round, edge or sharp cap on an end whose span has added stations, or that the body leaves at an angle? | Blocking IP-OML-94 |
| OQ-DES-OML91 | Where does the export put a section's four quarter points when its highest point has moved past a corner's joint? | Blocking IP-OML-95 |
| OQ-DES-OML92 | How does the export add stations to a body whose sections do not stand across one straight axis: a stack, or a fuselage with a turned station? | Blocking IP-OML-96 |
| OQ-DES-OML93 | Is the crease a slew leaves along a corner's joints, or wherever an outline's curvature jumps, removed by a correction or accepted? | Blocking IP-OML-103 |
| OQ-DES-OML94 | Is the crease beside a square corner removed, where the next station's corner is round and its sides are not parallel? | Blocking IP-OML-104 |
| OQ-DES-OML95 | Around a section without corners, do the controls of four different sides change by position or by the direction the outline faces? | Blocking IP-OML-105 |
| OQ-DES-OML96 | How is a round, edge or sharp cap built without creases where the body leaves at an angle or a slew, or the section is not mirrored top to bottom? | Blocking IP-OML-106 |
| OQ-DES-OML97 | What value of OpenVSP's section parameter does each point of a spiral-cornered section get beside a free-form station? | Blocking IP-OML-107 |
| OQ-DES-OML98 | Is the crease behind a tip removed, where the tip's opposite sides differ and the next station is skewed, tapered or rolled? | Blocking IP-OML-108 |
| OQ-DES-OML99 | What does the equivalence check require of direction beside a corner that narrows to a square one, where its radius is smaller than the distance the surfaces may be apart? | Blocking IP-OML-110 |
| OQ-DES-OML100 | How is a side lofted that the corners use up at one station and not at the next? | Blocking IP-OML-111 |
| OQ-DES-OML101 | How is a Cobra built where its section exponent passes from 2 to above it, and the curvature on the axes drops to zero? | Blocking IP-OML-113 |
| OQ-DES-OML102 | How is a Cobra built where its section exponent leaves 1, and its sharp corners become rounded ones? | Blocking IP-OML-114 |
| OQ-DES-OML103 | How is a section lofted where an inward angle moves its points farther than the radius of its tightest curve, so that the surface would fold over itself? | Blocking IP-OML-117 |

### OQ-DES-OML1 — Which cross-section types the OML supports, and what each becomes — RESOLVED 2026-11-29

**Problem**

The FreeCAD OML builds each OpenVSP cross-section as the geometry it names, which is possible
exactly only where FreeCAD has an exact form for it. Points, circles, ellipses, rounded
rectangles (lines and arcs) and `EDIT_CURVE` sections (polygons and cubics) have one; a
superellipse with an even exponent above 2 is not a ratio of polynomials, so no NURBS holds it,
and `FILE_FUSE` is a set of points. Today's models use only points, circles and rounded
rectangles. The question was which types to support, and what to do with the rest.

**Alternatives**

1. **Only today's types** (point, circle, rounded rectangle), refusing the rest. Smallest, and
   exact, but limits authoring to three types until widened one at a time.
2. **Every type with an exact form** (point, circle, ellipse, rounded rectangle, `EDIT_CURVE`),
   refusing the rest. Exact throughout, at the cost of two types unused today.
3. **As 2, plus a tolerance class for types with no exact form**, starting with the superellipse:
   a B-spline approximation of the formula to a stated tolerance, symmetric and square at the
   mirror planes, verified against the formula. Opens the superellipse at the cost of a second
   class of geometry with its own tolerance and tests.

**Recommendation**

Alternative 2 now, written so that alternative 3's tolerance class can be added when a
superellipse is first needed.

**Decision**

Alternative 2, as recommended: every OpenVSP cross-section type with an exact form is supported,
and every other type is refused, naming the station and the type. The superellipse is deferred,
and the design for supporting it later as an approximated class (alternative 3) is carried in the
document now, so that adding it is implementation rather than design.

**Rationale**

The project owner wants every exactly representable type available for authoring shapes, and does
not need superellipses yet but may later. Carrying the superellipse's design now keeps that later
step from reopening the question of how exact and approximated geometry coexist (inferred).

**Caveats**

The `EDIT_CURVE` PCHIP mode is exact only if FreeCAD reproduces OpenVSP's slope rule, which is
to be read from OpenVSP's source; the rounded rectangle's skew and keystone parameters need the
same reading to confirm OpenVSP defines their corners as circular arcs. *Update 2026-12-01:* read.
Keystone and skew move only the polygon's vertices, and every corner is rounded the same way, by
the tangent arc of its radius at whatever angle the corner has (§2.4, step 1); this was read, not
reconstructed. `GENERAL_FUSE` and
OpenVSP's airfoil types are refused until their construction is read and classified. *Update
2026-12-18:* the project owner decided that every OpenVSP cross-section type is supported, which
replaces this decision's deferral of the superellipse and its refusal of the rest. Read the same day,
`GENERAL_FUSE`, `FILE_FUSE` and `AC25_773` have exact forms, so this question's premise that
`FILE_FUSE` is only a set of points was wrong, and its own decision already covered all three.

**Where it is recorded**

[§3.1](#31-cross-sections-are-built-from-what-they-mean), the supported types and what each
becomes; [§3.5](#35-approximated-cross-sections--the-superellipse), the design for the
superellipse.

### OQ-DES-OML2 — How the FreeCAD loft honors OpenVSP's loft controls without overshoot — RESOLVED 2026-12-05

**Problem**

A loft joins the point at each value of the section parameter $v$ on one cross-section to the
point at the same $v$ on the next, so its shape is set by how $v$ is laid out around each: which
pieces each is divided into and how $v$ is spread within each. OpenVSP's own layout gives today's
nose an edge, a crease along the body, at its square's corner junctions (2.1°), which its surface
carries as the 2.5 mm⁻¹ ridge that refuses the cowl wall's 0.6 mm offset. The layout had to carry
OpenVSP's controls with no edge and no overshoot, keep every symmetry its two stations share, and
be a surface FreeCAD holds exactly, with the controls' field across each corner included, within
FreeCAD's B-spline degree limit of 25.

*Re-posed 2026-12-02: reopened. It was resolved 2026-11-30 on matching pieces with $v$ spread evenly
by length within each, which cannot be built exactly where joined arcs differ in turn or a piece is
a cubic. That decision was measured on a closed form evaluated point by point, which hid it. Every
alternative now states the FreeCAD geometry that builds it and whether that is exact.*

*Re-posed 2026-12-02: the edge at the joints between pieces added to the problem, with a straight
ruled loft between bulkheads as a case that must be exact and free of edges, and alternative 5
added, which makes each station's parameter speed continuous at its joints.*

*Re-posed 2026-12-02: the nose's 2.5 mm⁻¹ ridge was found to be an edge at the square's corner
junction, not a section bent into an 18° stretch of circle (§3.8), so the problem now names
the edge as the defect and overshoot as a smaller second one; alternative 5 now gives a circle
pieces of nonzero length, since with zero-length sides it was found to force an unbounded ridge.*

*Re-posed 2026-12-02: alternative 5's arc turns set by a rule, the circle taking the other
station's proportions, after a fixed turn was measured to serve only one rectangle proportion.*

*Re-posed 2026-12-04: the loft must keep every symmetry its stations share, set as a requirement
after two circles divided at different angles were found to loft to a span with less symmetry than
either circle; every alternative is now assessed against it.*

*Re-posed 2026-12-04: reopened. It was resolved the same day on alternative 5, as recommended. The
recommendation called alternative 5 exact in FreeCAD having built it only with controls equal around
each station. With a corner field it is not: composing each corner arc with a cubic triples its
degree, and a quintic spread then needs degree 27, which FreeCAD refuses. Every alternative's degree
is now stated with the controls' field, and the recommendation is withheld until a variant that
keeps the corners' degree has been built (Recommendation).*

*Re-posed 2026-12-05: alternative 6 added, which leaves every corner arc in its own form, after it
was built in FreeCAD with a quintic corner field on today's tail and measured (§3.8).*

**Alternatives**

Degrees are around the body, with a corner spread of degree $q$ (5 for the quintic).

1. **OpenVSP's own layout,** with exact arcs. Exact, degree $4 + q$, and agrees with OpenVSP
   between stations, but keeps the nose's 2.1° edge and with it the refused offsets.
2. **Matched pieces, $v$ spread as each piece's exact form spreads it.** Exact, degree $4 + q$, and
   removes the nose's edge, but leaves one wherever the stations' sides are not parallel (3.5° at
   keystone 0.3, 26.6° from a circle), which no rule for the pieces' shares removes.
3. **Matched pieces, $v$ respread toward even by length.** Exact, but degree $12 + 3q$, so a
   quintic spread cannot be built; overshoots more than 2 and keeps its edges.
4. **Matched pieces, $v$ spread exactly evenly by length, and a surface fitted to it.**
   Approximate: a refit of sampled geometry, which the project rejects for exact geometry.
5. **Matched pieces, every piece composed with a cubic that makes each station's speed continuous
   at its joints,** a circle cut in its neighbor's proportions and both circles of a span in one
   layout. Removes the edges and keeps the shared symmetries, but at degree $12 + 3q$ a quintic
   spread (27) cannot be built, and it slows the tail's corners, overshooting by 29.5 % there with
   flat controls.
6. **As 5, with the corners in their own form and only the half sides reparameterized.** Degree
   $4 + q$ between corners (9, built on today's tail); removes every edge 5 removes and overshoots
   no more than 5 anywhere measured. A half side beside a much longer corner needs a steep end
   slope and a higher-degree polynomial (6 on today's tail), two circles in a span whose sides'
   controls differ cannot be built, and the edge a rounded rectangle's angle leaves beside sides
   not parallel to its own stays (3.74°).

**Recommendation**

Alternative 6: the only alternative exact within FreeCAD's degree limit with a quintic corner spread
on every rounded rectangle. It removes every edge alternative 5 removes and overshoots no more than
5 anywhere measured, much less on today's tail.

**Decision**

Alternative 6, as recommended. The loft joins matched pieces: per quarter a half side, the corner
and a half side, a circle cut in its neighbor's proportions, and both circles of a span in one
layout. Each corner keeps its own exact form; each half side is reparameterized by a monotone
polynomial that brings the station's parameter speed to the corner's at a corner joint and to the
geometric mean of the two half sides' at a side midpoint. The polynomial is the cubic up to an end
slope of 3; above that a straight half side takes a higher degree, and a circle's half side is
refused. Each span is built as one exact rational Bézier patch per piece in the symmetry cell, and
two circles in one span whose sides' controls differ are refused.

**Rationale**

The project owner chose it as recommended. Inferred: it is the only alternative FreeCAD can build
exactly with the corner field today's tail needs, which is what reopened the question.

**Caveats**

- Two circles in one span whose sides' controls differ are refused (degree 42, derived). A circle
  whose sides differ beside a rounded rectangle reaches degree 24, derived and not built. No circle
  today has controls that differ by side.
- A half side beside a much longer corner takes a polynomial of higher degree, 6 on today's tail.
  Its degree grows with the sum of its end slopes, which the pieces' shares set
  ([OQ-DES-OML15](#open-questions), since decided on shares in proportion to the averaged lengths,
  the only rule measured).
- The edge a rounded rectangle's nonzero angle or curvature leaves beside sides not parallel to its
  own remains (3.74° at keystone 0.3 with 10°).
- The shared symmetries are kept only under the rule that both circles of a span take one layout.
- Sections still bend tighter than the stations near a corner whose sides' controls differ, 0.229
  mm⁻¹ on today's tail against 0.1. That comes from the controls' spread
  ([OQ-DES-OML11](#open-questions)), not the layout.

**Where it is recorded**

- The layout: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), items
  1 to 7.
- Its mathematics:
  [oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints)
  and [§4.2](../algorithms/oml_loft.md#42-the-surface-through-compatible-cross-sections).
- The measurements: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), with the
  decided layout's under "Corners left in their own form", and their data under
  [doc/data/](../data/) (`oml2_*.csv`).
- The study code that built it:
  [corner_fixed.py](../../src/Fuselage/tools/oml_station_study/corner_fixed.py).

### OQ-DES-OML3 — What equivalence between a .vsp3 and a FreeCAD OML means, and its tolerance — RESOLVED 2026-11-30

**Problem**

The FreeCAD OML is exact and OpenVSP's surface is not, so the two are never identical, and the
equivalence check needed a definition of acceptable difference. The parts are cut from the exact
FreeCAD solid, so equivalence governs only how faithfully OpenVSP's representation stands for it,
which matters only to the accuracy of the analysis tools run in OpenVSP, most of which work on a
discretized surface.

*Re-posed 2026-11-29: the tolerance's reference changed from the parts' wall tolerance to the
accuracy of OpenVSP's analysis tools, once exactness was set as a requirement of the FreeCAD solid
only.*

**Alternatives**

1. **One distance tolerance for the whole surface.** Simple, but either too tight for OpenVSP's
   polynomial sections or too loose to catch a real error in the lofts.
2. **Separate distance tolerances at the stations and between them.** Each tolerance has a known
   cause (OpenVSP's approximation of a cross-section; the two lofts differing), and a failure says
   which; two numbers to set.
3. **As 2, plus volume and wetted area against `CompGeom`, each with a relative tolerance.**
   Catches a gross error, such as a missing region, that sampled distances could miss, and ties
   equivalence to what analysis reads; integral measures hide local errors, so they supplement the
   distances.

**Recommendation**

Alternative 3, with each tolerance set against the discretization OpenVSP's analysis tools use,
and the numbers fixed from a measurement of today's nose and tail against an exact construction
once one exists.

**Decision**

Alternative 3, as recommended. Equivalence is four measures, each with its own tolerance: the
largest two-way distance at the stations, the same between the stations, and the relative
differences in enclosed volume and in wetted area against OpenVSP's `CompGeom`. Every tolerance is
set against the discretization OpenVSP's analysis tools use, not against the parts' tolerances.

**Rationale**

The project owner accepted the recommendation. Its reasoning, inferred as the basis: each
tolerance then answers to one cause, so a failure says what differs, and the integral measures tie
the check to what an analysis in OpenVSP actually reads.

**Caveats**

No tolerance has a number yet. They are fixed from a measurement of today's nose and tail against
the exact construction, which does not exist yet, so until then the check reports its measures
without a verdict. The between-stations tolerance must also accommodate whatever loft
[OQ-DES-OML2](#open-questions) chooses, since an exact
loft that removes OpenVSP's ridge differs from OpenVSP there by design. The squareness tolerance of §3.4 is set with the same measurement.

**Where it is recorded**

[§6](#6-equivalence-check--6), the measures and how their tolerances are set.

### OQ-DES-OML4 — How a shape's mirror planes are specified — RESOLVED 2026-11-30

**Problem**

The OML is built in one symmetry cell and mirrored, so every shape needs its mirror planes, and a
`.vsp3` does not record them: OpenVSP's planar symmetry setting cannot express the nose's
eight-fold symmetry, and the cell was chosen per builder in `cowl_tree`. The planes belong to the
shape, not to whether it is a nose or a tail.

*Re-posed 2026-11-29: alternative 4 added, and the recommendation changed to it, once the
definition was given a human-editable file of its own.*

**Alternatives**

1. **A sidecar file beside each `.vsp3`.** Travels with the model, but is a second file to keep in
   step.
2. **Columns in the cowl parameter files.** One place for a cowl's parameters, but ties a property
   of the shape to the cowl.
3. **OpenVSP user parameters inside the `.vsp3`.** One file for shape and symmetry, but depends on
   user parameters surviving OpenVSP's GUI edits.
4. **A field of the definition file**, written into it by the import, which takes the planes as an
   input. The planes sit where the shape is defined; a `.vsp3` alone does not carry them, so
   importing one needs them supplied once.

**Recommendation**

Alternative 4; alternative 3 could be added later so that an exported `.vsp3` also records them.

**Decision**

Alternative 4, as recommended. The mirror planes are a field of the definition file. The import
takes them as an input and writes them into the definition file it produces; from then on they
travel with the shape.

**Rationale**

The project owner accepted the recommendation. Its reasoning, inferred as the basis: symmetry is a
property of the shape, and the definition file is where the shape is defined, so no second file
and no dependence on OpenVSP is needed.

**Caveats**

An exported `.vsp3` does not record the planes; alternative 3 remains available for that if it is
wanted later.

**Where it is recorded**

[§2.1](#21-what-it-holds) and [§2.3](#23-the-definition-file), the field and its checks;
[§4](#4-import-from-openvsp--4), the import's input.

### OQ-DES-OML5 — The file format that encodes the OML definition — RESOLVED 2026-11-30

**Problem**

The definition (stations, a cross-section of a declared type at each, loft controls per station
and side, mirror planes) needed a file a designer can read and edit by hand, with units stated and
comments allowed, that the tools can read and write without loss. The project's other parameter
files are CSV and JSON, and Python 3.13 reads TOML in its standard library but does not write it.

**Alternatives**

1. **TOML.** Written for hand editing, with comments and nested tables, read by the standard
   library; writing it needs a dependency or a small writer of the project's own.
2. **JSON.** Read and written by the standard library and consistent with the cowl files, but no
   comments, and error-prone by hand.
3. **YAML.** Comments and compact nesting, but needs a dependency, and its implicit typing is a
   known source of silent errors.
4. **CSV, one row per station.** Consistent with the sweep axes, but flattens nested data into
   sparse columns, with no place for mirror planes or comments.

**Recommendation**

Alternative 1, with the tools writing a fresh file rather than rewriting a designer's, so that a
designer's comments are never lost.

**Decision**

Alternative 1, as recommended. The definition file is TOML, read with the standard library's
`tomllib`. The tools never rewrite a designer's file: an import writes a fresh definition file,
and the builder and the export only read.

**Rationale**

The project owner accepted the recommendation. Its reasoning, inferred as the basis: TOML is the
only candidate built for hand editing that also reads without a dependency, and its tables match
the definition's shape.

**Caveats**

Writing TOML, which the import needs, takes either the `tomli-w` dependency or a writer of the
project's own; that choice is made when the import is implemented. The file's fields are specified
in a schema document under `doc/schemas/`, written with the `/schema` skill, which does not exist
yet.

**Where it is recorded**

[§2.3](#23-the-definition-file), the format and its rules; Output Artifacts, the `.toml`
definition file.

### OQ-DES-OML6 — How the designer's views are rendered without an interactive session — RESOLVED 2026-11-30

**Problem**

The render workflow had to turn a definition file into shaded views and section views with
curvature combs from one command, with no interactive FreeCAD session. `freecadcmd` builds the
geometry but has no 3-D view, and FreeCAD's shaded views come from its GUI's OpenGL view. FreeCAD's
own Python bundles Matplotlib, Pillow, VTK and pivy (Coin), usable from `freecadcmd` without a
project dependency.

*Re-posed 2026-11-30: alternatives rewritten from a test of each rendering path on this machine.
The windowless GUI, on which the earlier recommendation depended, does not render; VTK and Coin,
both bundled with FreeCAD, do, and were not listed.*

**Alternatives**

1. **The FreeCAD GUI without a window.** Would match FreeCAD's own views, but measured not to work:
   no OpenGL context under Qt's offscreen platforms, and the process deadlocked.
2. **Matplotlib for every view.** Fully headless with no OpenGL, but its 3-D views have no depth
   buffer and show hidden surfaces through nearer ones.
3. **Blender from a tessellation.** The best shaded views, but the heaviest path, a second
   program in the loop; not tested.
4. **Matplotlib for sections and combs, VTK for shaded views.** Both bundled; VTK rendered
   offscreen with correct occlusion in 0.03 to 0.1 s a view; depends on OpenGL, untested without
   a desktop session.
5. **Matplotlib for sections and combs, Coin for shaded views.** Coin rendered offscreen, but its
   camera, lights and overlays are built by hand and its image writer is missing; alternative 4
   with more code.

**Recommendation**

Alternative 4, the only tested path that draws both kinds of view correctly with nothing beyond
what FreeCAD ships, with alternative 2 as the fallback on a machine without OpenGL.

**Evidence**

*2026-11-30.* Each path was run on this machine, against a test solid of flat and curved faces (a
box with rounded vertical edges, fused with a cone), writing four shaded views (front, side, top,
isometric) and, where 2-D drawing applies, a section view with a curvature comb. Output went to a
local disk, since temporary files on the project's network share are known to fail.

| Path | Result | Time per view |
| --- | --- | --- |
| Matplotlib, `freecadcmd` | All views written; shaded views show surfaces through nearer ones (no depth buffer); section and comb correct | 0.2 to 0.4 s shaded, 0.7 s section with comb |
| VTK offscreen, `freecadcmd` | All views written, correct occlusion, smooth shading, section lines drawn on the surface; GPU OpenGL through a hidden window | 1 s first, then 0.03 to 0.1 s |
| Coin offscreen through pivy, `freecadcmd` | Rendered; its PNG writer reports "simage library not available", so the buffer was saved through Pillow; camera, lighting and normals set by hand | 0.8 s |
| FreeCAD GUI, Qt `offscreen` platform | Script started; "No valid GL context found"; deadlocked ("resource deadlock would occur") and was killed at 180 s; no image | none |
| FreeCAD GUI, Qt `minimal` platform | As `offscreen`; no image | none |
| Blender | Not tested | |

Each GUI instance also started the FreeCAD MCP add-on's RPC server on 127.0.0.1:9875, the port
the open interactive session serves; that session's connection was checked afterward and was
unaffected.

**Decision**

Alternative 4, as recommended. The render workflow runs in `freecadcmd`, in the interpreter that
builds the solid. It draws the shaded views with VTK, rendering offscreen, and the section views
and curvature combs with Matplotlib. Both are taken from FreeCAD's bundled Python, not added to the
project's environment.

**Rationale**

The project owner accepted the recommendation. Its reasoning, inferred as the basis: it is the only
path tested to draw both kinds of view correctly, and it needs nothing FreeCAD does not already
ship.

**Caveats**

VTK was tested only with the machine's GPU, through a hidden window. On a machine with no desktop
session, such as a service or a CI runner, it needs a software OpenGL, which is untested; there,
alternative 2, Matplotlib for every view, is the fallback, with shaded views that can show hidden
surfaces. The two libraries' versions are those of the FreeCAD install, not of the project's
lockfile, so a FreeCAD upgrade can change them.

**Where it is recorded**

[§7.2](#72-where-it-runs), the mechanism and its fallback.

### OQ-DES-OML7 — Parameters, transition form and OpenVSP arc splitting of the spiral-transition rounded rectangle — RESOLVED 2026-12-02

**Problem**

Each corner of the spiral-transition rounded rectangle (§3.6) has two free numbers once its
transition's shape rule is fixed: its arc radius R (m), and the share λ of its turn Θ (rad) taken by
the two transitions. The project owner required a setback T ≤ T_max from the corner's virtual
vertex, a radius R ≥ R_min, and, last, transitions of constant path length as Θ changes until the
arc's length reaches zero. A rule that holds T fixed cannot meet the last requirement, since T is
measured from a vertex that moves along the side as Θ changes. Under alternative 1, each transition
was 0.93 T long at a 60° turn, 0.73 T at 90° and 0.53 T at 120°. The question also carried the
transition's form and how finely OpenVSP's arcs are split.

*Re-posed 2026-11-29: rewritten around the constraints a corner must meet, a limit on how far the
transition reaches into the straight side and a maximum curvature, after it was found that the
parameterization decides which of them can bind and that a required radius can be unreachable.*

*Re-posed 2026-11-30: the setback limit restated as a limit, T ≤ T_max, rather than the point the
transition must start at, which leaves λ free within a range; whether a written radius is the
arc's radius or a floor written in, as the distinction between alternatives 2 and 3; and
alternative 3 restated as a radius, a limit and the gentlest ramp the two allow.*

*Re-posed 2026-12-01: rewritten around the requirement the project owner stated, T ≤ T_max with
R ≥ R_min as a floor, so the alternatives are now the ways of choosing a corner within those
bounds. Two objective-based alternatives were added with their solutions, the table was
recomputed under a stated shape rule, and the transition's free shape parameters corrected from
one to two.*

*Re-posed 2026-12-02: widened to the owner's requirement that transitions keep a constant path
length as the corner's turn changes, until the arc's length reaches zero. Alternatives 1 to 6 hold
the setback, the share of the turn or the arc fixed instead, so none of them meets it. Two
alternatives that hold the transition fixed were added (7 and 8), with the geometry that follows
from it and the choice it leaves where the arc runs out.*

**Alternatives**

1. **The bounds, and the gentlest steepest ramp.** T = T_max, λ chosen to minimize the peak rate
   of curvature change at that setback (0.80 at 90°), and R = T_max/h(λ, Θ), floored at R_min. It
   uses the whole setback and needs no solver, but its transitions change length with Θ.
2. **The bounds, and the least total ramp.** As 1, minimizing ∫(dκ/ds)² ds instead (λ = 0.77 at
   90°), with a peak rate 47 % steeper than 1's. Its transitions also change length with Θ.
3. **The radius at the floor.** R = R_min, with the largest λ that fits T_max. It gives the most
   compact corner, but always reaches the curvature floor even where the limit allows a gentler
   corner.
4. **The bounds and λ written.** A third number with no objective behind it; any λ above 1's is
   dominated.
5. **R and λ written, the bounds only checked.** The corner is fully determined by what was
   written, but the setback is found by trial, and the transitions' turn, and so their length,
   scales with Θ.
6. **The bounds and the arc's length written.** It states the arc's size directly, at the cost of
   two coupled equations per corner.
7. **R and the transition's length written; the transition fixed, the arc takes the turn.** Every
   transition with the same R and $L_t$ is one curve, the arc turns Θ − 2φ, and T(Θ) is an output
   checked against T_max. Below Θ = 2φ, one of: (a) refuse the corner; (b) keep the transitions'
   length, so they end below 1/R with no arc; (c) keep their end curvature 1/R and shorten them.
   It meets the constant-length requirement exactly with no solve, but T_max becomes a check, so a
   section's sharpest corner is the one that can fail it.
8. **T_max and the transition's length written; R and φ solved per corner.** It keeps the setback
   limit active, but its transitions differ in shape and peak curvature from corner to corner.

**Recommendation**

Alternative 7 with (b): the only alternative that meets the constant-length requirement exactly
and without a solve, and (b) keeps the length constant even where the arc runs out. One cubic per
transition, and OpenVSP's arcs split into the fewest cubics that meet
[OQ-DES-OML3](#open-questions)'s tolerance.

**Decision**

Alternative 7, with (b) below Θ = 2φ, as recommended. A corner is written as its arc radius R,
refused below R_min, and its transition length $L_t$. Every transition with those values is one
fixed curve, the arc turns Θ − 2φ, and the setback T(Θ) is an output, checked against T_max. Where
Θ < 2φ, each transition keeps its length and turns Θ/2, ending at a curvature below 1/R, and the
corner has no arc. The transition's shape rule, its form and the arc splitting were not part of
the decision; they are [OQ-DES-OML13](#open-questions).

**Rationale**

Transitions of constant path length as the corner's turn changes are the project owner's stated
requirement, and alternative 7 meets it exactly, by construction. Option (b) keeps that length
constant past the point where the arc runs out. Inferred: the constant length matters more than
using the whole setback, which alternatives 1 and 8 would keep.

**Caveats**

The setback limit is only checked. T grows with Θ, from 1.542 R at 90° to 2.305 R at 120° in
§3.6's example, so a sweep that sharpens a corner can push it over T_max, and the corner is then
refused. A corner with no arc peaks below the written curvature 1/R. The example values depend on
the transition's shape, which is still open.

**Where it is recorded**

- The parameterization, the setback formula, its example, and the corner with no arc:
  [§3.6](#36-the-spiral-transition-rounded-rectangle), under "The corner's parameters".
- The transition's shape rule, form and arc splitting, with the shape table this question
  computed: [OQ-DES-OML13](#open-questions).
- The tests that pin the decision: Test Strategy, unit tests.

### OQ-DES-OML10 — How the FreeCAD loft carries OpenVSP's lengthwise derivative field — RESOLVED 2026-12-01

**Problem**

The definition's loft controls set each lengthwise curve's first and second derivatives at its
stations, as an angle θ from the body axis toward an outward direction $\hat{\mathbf{r}}$, a strength
and a curvature (§2.4). OpenVSP takes $\hat{\mathbf{r}}$ from an assumed circle,
$\hat{\mathbf{w}}(t)$, not from the section's true outward normal. On a rounded rectangle the two
differ by up to 30° to 36°, so where θ ≠ 0 the tangent leans around the body: by up to 10° on
today's tail. The question was which direction the FreeCAD construction measures angles from.

*Re-posed 2026-12-01: narrowed to the angle reference after the project owner decided the field
is evaluated exactly rather than sampled as OpenVSP does (§3.3), which removed the alternative of
reproducing OpenVSP's sampled field.*

**Alternatives**

1. **OpenVSP's assumed-circle reference.** A shape authored in OpenVSP keeps, in FreeCAD, the
   surface its author saw (within 0.01 mm on today's model), but keeps the lean, and allows a
   flat-wrap side panel only where the side's angle and curvature are both zero.
2. **Each section's true normal.** An angle means the same thing on every cross-section, and a
   side panel stays a flat wrap for any controls that are constant along the side. It differs from
   OpenVSP wherever θ ≠ 0 or K ≠ 0 on a non-circular section, by 0.52 mm on today's tail, and no
   OpenVSP control setting can remove that difference, since OpenVSP's angle reference is fixed.

**Recommendation**

Alternative 1, to keep OpenVSP a faithful preview of authored shapes; alternative 2 if side
panels must be able to taper or bow lengthwise while staying flat across.

**Evidence**

*2026-12-01.* Whether the side panel between two rounded rectangles is curved only along the body:
the tail's span 1 → 2 at `U` = 1 (the 100 mm square, then the 30 × 60 mm rounded rectangle
100 mm aft and 20 mm up), built with equal-$t$ quintic spans and the exact field, with station 2's
controls varied. Measured on the right side where both sections are straight, as the surface's
curvature across the side:

| Station 2's controls | Assumed-circle reference | True-normal reference |
| --- | --- | --- |
| As authored: θ and S differ by side, K = 0 | radius 176 mm across | radius 186 mm across |
| θ = −12.5° and S = 3 on all four sides, K = 0 | radius 612 mm across | flat across |
| θ = 0 and K = 0, S differing by side as authored | radius 161 mm across | radius 161 mm across |
| θ = 0, K = 0 and S equal on all sides | flat across | flat across |
| θ = 0, S equal on all sides, K = −1 | radius 4.1 m across | flat across |

The conditions this establishes for a flat wrap are now part of the design (§3.3).

**Decision**

Alternative 2: angles are measured from each section's true outward normal. This differs from the
recommendation, for the reason below. The decision commits the design to:

- **A requirement.** Side panels between consecutive rounded-rectangle stations are flat wraps for
  any tangents set at the stations (§3.4, requirement 6). Because controls that differ between
  sides would otherwise be splined through the straight sides, each side's controls are held
  constant along it and change only across the corners. How they change across a corner was
  decided by [OQ-DES-OML11](#open-questions) (§3.3).
- **The export.** The export adds stations to OpenVSP as needed to keep its surface within the
  equivalence tolerance of the FreeCAD OML (§5). How those stations are constructed is being
  measured.
- **Today's shapes.** The nose and tail are to be redefined from the same bulkhead stations and
  controls under the true-normal rule. Their surfaces change wherever θ or K is nonzero on a
  rounded rectangle. The project owner then evaluates whether to adjust the tangents.

**Rationale**

The project owner prefers the ability to keep true flat-wrap side panels with arbitrary tangents
at the bulkheads over OpenVSP being an exact preview, and accepts that the existing shapes change.
OpenVSP stays usable for authoring and analysis through an export that approximates the FreeCAD
OML to a stated tolerance with additional stations.

**Caveats**

- OpenVSP is no longer a faithful preview of a shape with nonzero θ or K on a rounded rectangle.
  An angle edited in OpenVSP's editor gives a different surface there than in FreeCAD, and only
  the export's added stations bring OpenVSP's surface back within tolerance.
- A `.vsp3` exported with added stations no longer matches the definition station for station. An
  import of it must recognize the added stations, or it would turn the approximation into the
  definition.
- The section's true normal must be defined at every point of every supported cross-section type,
  including at arc ends and on a circle written as a rounded rectangle.

**Where it is recorded**

[§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), the angle reference
and the per-side controls; [§3.4](#34-requirements-on-the-solid), the flat-wrap requirement;
[§5](#5-export-to-openvsp--5), the added stations.

### OQ-DES-OML11 — How a station's loft controls change across a corner — RESOLVED 2026-12-05

**Problem**

Each station carries loft controls (an angle θ, a strength $S$ and a curvature $K$) on each of its
four sides, setting the surface's first and second lengthwise derivatives. They are constant along
each straight side so that side panels wrap flat, so they change only across the corners, and how
they change there had to be decided. The rule had to add no crease and no step in curvature at a
corner's ends, be written on the station's own geometry so that a station parameterized differently
in its two spans is not creased along it, and give a field FreeCAD holds exactly within its
B-spline degree limit of 25. An angle interpolated across the corner enters through $\cos\theta$
and $\sin\theta$, which are not rational. It affects every corner whose two sides' controls differ,
such as station 2 of today's tail.

*Re-posed 2026-12-02: reopened. It was resolved 2026-12-02 on each control following the quintic
smoothstep in the fraction of the corner's turn, with linear or cubic selectable per corner
(alternative 5 of six). Every one of the six alternatives interpolated the angle itself in the turn
fraction, which no NURBS surface holds exactly, and the turn fraction was defined on the
arc-length joining that [OQ-DES-OML2](#open-questions) was reopened over. The alternatives are
restated so that each is a field FreeCAD holds exactly, or says that it is not. This takes over
the part of [OQ-DES-OML14](#open-questions) that asked the same.*

*Re-posed 2026-12-04: [OQ-DES-OML2](#open-questions) was decided as its alternative 5, which
parameterizes a station per span and composes every piece with a cubic. The spread is now written
on the station's own geometry, and each alternative's degree restated against FreeCAD's limit of
25, which puts the quintic smoothstep beyond it everywhere and the cubic beyond it on a circle.*

*Re-posed 2026-12-04: OQ-DES-OML2 was reopened the same day over this degree. The degrees and the
recommendation here assume its alternative 5; under a layout that leaves corner arcs in their own
form, a quintic spread fits (degree 9, derived). This question follows OQ-DES-OML2's decision.*

**Alternatives**

1. **Blend the derivatives' components by the quintic smoothstep** in the corner's own parameter.
   No crease and no curvature step at the corner's ends. Degree 27 under OQ-DES-OML2's alternative
   5, over the limit, and 9 under its alternative 6. Mid-corner, a blend of components is not a
   blend of angle and strength (−17.6° against −21.25° on today's tail).
2. **As 1, with linear or cubic selectable per corner.** Lower degree under alternative 5 (15 and
   21). The linear spread creases the surface at the corner's ends and the cubic steps its
   curvature there; on today's tail the cubic bends the sections to 0.388 mm⁻¹ against the
   quintic's 0.229.
3. **Blend the angle and strength themselves, and fit a surface.** Any spread, to a tolerance, but a
   refit of sampled geometry, which the project rejects for exact geometry.
4. **Refuse corners whose sides differ.** Exact at the lowest degree, but refuses today's tail as
   authored.

**Recommendation**

Alternative 1, provided OQ-DES-OML2 takes its alternative 6. It is then buildable on every rounded
rectangle at degree 9, and of the spreads without a crease it bends the tail's sections least: the
cubic's larger peak falls at the corner's ends, where it is also a step in curvature.

**Decision**

Alternative 1, as recommended, under OQ-DES-OML2's alternative 6, decided the same day. Across every
corner, the first and second lengthwise derivatives blend the two sides' components on the body axis
and the true normal by the quintic smoothstep, in the corner's own parameter: the arc's rational
parameter on a rounded rectangle, the quarter's own parameter on a circle. The rule is the same at
every corner, and the definition file carries no per-corner rule.

**Rationale**

The project owner chose it as recommended. Inferred: of the spreads FreeCAD can build exactly under
the decided layout, it is the only one with no crease and no curvature step at a corner's ends, and
it overshoots least.

**Caveats**

- The definition file's per-corner rule (`corner_rule`), which its schema, reader, writer and
  import had carried, was removed on 2026-12-07 (IP-OML-19). A file that still writes it is refused.
- Mid-corner a blend of components is not a blend of angle and strength: on today's tail −17.6°
  where the angle blend gives −21.25°, and two sides 90° apart in angle would blend to a strength
  29 % low.
- The overshoot remains: sections near today's tail's top-right corner bend at 0.229 mm⁻¹ against
  the stations' 0.1, a radius of 4.4 mm against the 0.6 mm wall, measured around the section. It
  grows with how far the corner's sides' controls carry its two ends apart along the body.
- A circle whose sides' controls differ reaches degree 24 beside a rounded rectangle (derived, not
  built), and two such circles in one span are refused (OQ-DES-OML2).
- How a spiral corner's transitions carry the field is [OQ-DES-OML14](#open-questions)'s.

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "Across
  a corner, the derivatives' components follow the quintic smoothstep"; that it is not a field of the
  definition: [§2.3](#23-the-definition-file).
- The measurements and why the cubic bends more: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured),
  "The controls' spread across a corner", with data in
  [oml2_corner_fixed_bodies.csv](../data/oml2_corner_fixed_bodies.csv).

### OQ-DES-OML12 — How the export constructs the stations it adds to OpenVSP — RESOLVED 2026-12-02

**Problem**

OpenVSP evaluates the OML's definition differently from the FreeCAD construction: it measures
loft angles from an assumed circle, splines each control around the section from four side values,
and joins points of equal section parameter rather than corresponding features. It was decided on
2026-12-01 that the export adds stations until OpenVSP's surface holds the equivalence tolerance,
and the owner then directed a prescribed spacing rather than one solved by measuring OpenVSP's
surface. That left the spacing and count, the section type, and whether to set the added stations'
derivatives. Measured on the nose's circle-to-square span and the tail's span: with derivatives
set the error falls as 1/N in the stations added, limited by the corners, which inside a span move
outward faster than the sides while OpenVSP carries one value per side; the error is therefore
largest mid-span. Left unset, OpenVSP's continuity solve diverged. Edit curves with fixed arc-end
parameters cut the circle-to-square span's error with none added from 1.80 mm to 0.22 mm, by
joining sections by feature, but matched rounded rectangles once stations were added.

*Re-posed 2026-12-02: the project owner directed a prescribed spacing rather than one solved by
measuring OpenVSP's surface, and asked whether cosine spacing helps. Adaptive placement, the former
alternative 2, was dropped; the alternatives are now prescribed spacings, with the section type an
independent choice and the former edit-curve alternative folded into it. The edit curves' 0.23 mm
with no stations added was explained, and their 3.64 mm with 2 added found to be a measurement
error.*

**Alternatives**

1. **Even spacing.** Simplest, and measured furthest; about 3.3 mm/N on the nose span and
   3.2 mm/N on the tail.
2. **Cosine spacing.** Crowds stations toward the span's ends, where the error is smallest: 5 to
   7 % better than even with 2 added, 51 to 56 % worse from 8 on.
3. **Mid-span spacing,** halfway between even and inverse-cosine positions. 18 % below even from 8
   added on, on both spans; an empirical blend, measured on two spans. Fully inverse-cosine spacing
   overshoots and is worse than even.
4. **Spacing from the target's predicted error.** Equalizes each gap's width times the largest
   amount by which the target's outward speed around the section departs from four side values'
   spline, computed from the target alone.

Independently, the stations could be rounded rectangles, or edit curves with fixed arc-end
parameters where a circle meets a rounded rectangle. Leaving derivatives unset was not an
alternative.

**Recommendation**

Alternative 3 now, with alternative 4 worth building and measuring as its replacement. Rounded
rectangles for the added stations, with edit curves where a circle meets a rounded rectangle if the
equivalence tolerance is 0.25 mm or looser.

**Evidence**

*2026-12-02.* Alternative 4 was built (`target.predicted_positions`) and measured as the
recommendation asked. Its model held on the even profile: each gap's largest error was 0.10 to
0.16 times its predicted value on both spans, but it underestimates the gaps next to the
definition's stations by about 40 % relative to the middle ones. Placed by it, those end gaps
carried the nose's largest error (0.37 mm against 0.25 mm mid-span, with 8 added). It matched
mid-span spacing on the tail (0.30 mm with 8 added; 0.15 against 0.16 mm with 16) and lost to it
on the nose (0.39 against 0.33 mm with 8; 0.19 against 0.17 mm with 16), and with 2 added it was
worse than even on both spans. It therefore does not replace alternative 3. Rows in
[oml_export_stations.csv](../data/oml_export_stations.csv), spacing `predicted`.

**Decision**

As recommended, with alternative 4 measured and not adopted: added stations placed by mid-span
spacing (alternative 3), written as rounded rectangles with every derivative set from the FreeCAD
OML's exact derivatives at the side midpoints, counted per span from its measured constant and the
equivalence tolerance. Where a circle meets a rounded rectangle, the span goes out as edit curves
with no stations added if the tolerance is 0.25 mm or looser.

**Rationale**

The project owner directed a prescribed spacing and closing as recommended. Mid-span spacing
measured best of the prescribed spacings on both spans; the predicted spacing did not beat it.

**Caveats**

- The mid-span blend is empirical, measured on two spans; a shape whose error peaks elsewhere could
  do worse with it.
- The count needs each span's constant, measured today only for these two spans. For a new shape,
  the predicted-error model (0.10 to 0.16 times a gap's width times its largest mismatch) gives an
  estimate, not a guarantee; the equivalence check (§6) confirms the result.
- The edit-curve exception depends on the equivalence tolerance, [OQ-DES-OML3](#open-questions),
  not yet set.
- A predicted spacing that corrects the end-gap underestimate could still beat mid-span spacing.
- *Added 2026-12-02.* Its measurements were taken against the decided loft as a pointwise closed
  form, on today's nose and a tail with controls equal around each station, all of whose corners
  are 90° arcs. On those shapes [OQ-DES-OML2](#open-questions)'s alternative 2, reopened the same
  day, builds exactly that surface. If OQ-DES-OML2 or [OQ-DES-OML11](#open-questions) is decided
  otherwise, or the tail's controls that differ by side are measured, the constants and the spacing
  comparison are to be measured again on the built surface.
- *Added 2026-12-04.* OQ-DES-OML2 was decided as alternative 5 and reopened the same day.
  Alternative 5 (§3.3) divides the nose's circle into arcs in the square's proportions and
  reshapes its pieces, so its surface on today's nose differs from alternative 2's. Whatever layout
  is decided, the constants and the spacing comparison are to be measured again on its surface once
  it is built (IP-OML-13).
- *Added 2026-12-05.* OQ-DES-OML2 was decided as alternative 6 and OQ-DES-OML11 as alternative 1.
  Alternative 6 leaves the corners in their own form and reshapes only the half sides, so its
  surface differs from both alternative 2's and alternative 5's, and on today's tail the decided
  corner spread changes it again. The measurement again on the built surface (IP-OML-13) stands.
- *Added 2026-12-19.* Measured on the built surface (IP-OML-13), added rounded rectangles with every
  control set leave the direction 9° to 12° off at any count, over the 3° decided since. What
  replaces them is [OQ-DES-OML88](#open-questions).

**Where it is recorded**

- The construction of the added stations: [§5](#5-export-to-openvsp--5), "How the added stations
  are made".
- The measurements: [oml_export_stations.csv](../data/oml_export_stations.csv), reproduced by
  [measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py), with the
  spacings in [`target.py`](../../src/Fuselage/tools/oml_station_study/target.py).
- How OpenVSP evaluates the definition, including the slew signs and the diverging continuity
  solve, confirmed by this study: [§2.4](#24-how-openvsp-evaluates-the-definition).

### OQ-DES-OML13 — The spiral corner's transition shape for a given length, and OpenVSP arc splitting — RESOLVED 2026-12-06

**Problem**

A spiral corner is written as its arc radius R and transition length $L_t$, and every transition
with those values is one curve (OQ-DES-OML7). Once [OQ-DES-OML14](#open-questions) made the
transition a PH quintic, its length left two free numbers, and a rule had to choose them. The rule
also sets the transition's turn φ, and so the arc's length and the corner turn below which a corner
has no arc. The question also covered how finely the export splits the arcs and, now, the
transitions into cubics for OpenVSP's `EDIT_CURVE`. No flow analysis has said which measure of the
curvature's rate of change the flow responds to.

*Re-posed 2026-12-06: reopened. It was resolved 2026-12-02 on alternative 1, the gentlest steepest
ramp, for a transition made of one cubic, with OpenVSP's arcs split into the fewest cubics meeting
[OQ-DES-OML3](#open-questions)'s tolerance (inferred). [OQ-DES-OML14](#open-questions) replaced the
cubic by a PH quintic. Every alternative is restated for the quintic, the two-cubic alternative is
dropped with the cubic, and the splitting now covers the transitions, which are no longer exact in
OpenVSP.*

**Alternatives**

1. **The gentlest steepest ramp for the length.** Minimize the peak dκ/ds at the given $L_t/R$,
   subject to monotone curvature, tabulated once per value. It optimizes the quantity the section
   type exists to bound: 0.2 % to 16 % above a linear ramp over 0.25 R to 2 R, and within 0.4 % of
   alternative 2 on alternative 2's own measure. Peak dκ/ds is not validated against the flow, and
   φ is an output.
2. **The least total ramp for the length.** Minimize ∫(dκ/ds)² ds instead. Suits a cumulative flow
   response, but its peak is up to 6.5 points of a linear ramp's steeper, for a total at most 0.4 %
   lower.
3. **The turn written as well.** The designer controls the arc's length, at a third number per
   corner, a two-input table and a steep cost: a turn 5 % off alternative 1's raises the peak by 2
   to 9 points, for an arc 0.057 R longer or shorter at $L_t$ = 1.132 R.

Independently, the export splits each arc and each transition into the fewest cubics meeting
OQ-DES-OML3's tolerance, or into a fixed four per 90° of arc and two per transition.

**Recommendation**

Alternative 1, with the arcs and transitions split into the fewest cubics meeting OQ-DES-OML3's
tolerance, four per 90° and two per transition until it has numbers: it optimizes directly the
quantity the section type exists to bound, and gives up almost nothing under the other measure.

**Decision**

Alternative 1, as recommended. Each transition's two free numbers minimize its peak dκ/ds at the
given $L_t/R$, subject to curvature rising monotonically and never above 1/R, tabulated once per
$L_t/R$; φ is an output. A corner with no arc takes the same objective at its fixed turn Θ/2, with
its end curvature free below 1/R. The export splits each arc and each transition into the fewest
cubics that meet OQ-DES-OML3's tolerance, and into four per 90° of arc and two per transition until
that tolerance has numbers; this part was the recommendation's, adopted with it as recommended.

**Rationale**

The project owner chose it as recommended. Inferred: it optimizes directly the quantity the section
type exists to bound, alternative 2 gains at most 0.4 % on its own measure, and a written turn
costs the ramp steeply for little change in the arc.

**Caveats**

- Peak dκ/ds is a stand-in for what the flow responds to and has not been validated against it.
  Alternative 2 is the option if flow analysis favors a cumulative measure; the corner with no arc
  was not measured under its objective.
- Every optimum comes from a multistart local search, not a proven global optimum.
- Two cubics per transition reach 2.7 % of 1/R in curvature at $L_t$ = 2 R, against four's 0.53 %.
  The interim count stands until OQ-DES-OML3's tolerance has numbers (IP-OML-16).
- No shape today has a spiral corner, and spans touching one stay refused (OQ-DES-OML15) until the
  spiral section's pieces were decided. [OQ-DES-OML17](#open-questions) decided the spread across
  it and [OQ-DES-OML18](#open-questions) its pieces, both on 2026-12-07.

**Where it is recorded**

- The rule and the corner with no arc: [§3.6](#36-the-spiral-transition-rounded-rectangle), "The
  transition's form"; the splitting: §3.6, "Split for OpenVSP".
- The measurements: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), "A spiral
  transition's shape", with links to their data.
- The study code: [spiral_transition.py](../../src/Fuselage/tools/oml_station_study/spiral_transition.py)
  and
  [spiral_transition_rules.py](../../src/Fuselage/tools/oml_station_study/spiral_transition_rules.py).
- The test: Test Strategy, `test_oml_spiral_transition_gentlest_for_length`.

### OQ-DES-OML14 — How the lengthwise field is held exactly on a spiral corner's transitions — RESOLVED 2026-12-06

**Problem**

The loft's lengthwise field is set along the section's true unit normal, which on the decided cubic
transitions of a spiral corner is not rational. So a spiral corner with a nonzero angle or
curvature written had no exact NURBS form. A remedy also had to fit FreeCAD's degree limit of 25
under the decided loft. Left in their own form, the corner's inner joints, between a transition and
its arc, trace an edge between stations wherever the stations' speed ratios across them differ, so
how the transitions are carried across those joints was part of it, as was how the corner spread's
parameter runs across the corner's three pieces.

*Re-posed 2026-12-02: narrowed. As filed it also asked how the corner spread and the joining
could be held exactly; those are now [OQ-DES-OML11](#open-questions) and
[OQ-DES-OML2](#open-questions), both reopened for it, and this question keeps only the spiral
transition's normal.*

*Re-posed 2026-12-04: [OQ-DES-OML2](#open-questions) was decided as its alternative 5, which
triples every piece's degree around the body. Each alternative's degree is restated against
FreeCAD's limit, which puts alternative 2 beyond it, and the recommendation changed accordingly.*

*Re-posed 2026-12-04: OQ-DES-OML2 was reopened the same day over this degree. The degrees here
assume its alternative 5, which reshapes every piece; whether a transition is reshaped under the
layout it decides sets them again.*

*Re-posed 2026-12-05: OQ-DES-OML2 was decided as its alternative 6, which leaves corner arcs in their
own form, and OQ-DES-OML11 as the quintic spread. Each alternative's degree is restated for a
transition kept in its own form and for one reshaped by a cubic. Kept in its own form, alternative 2
fits FreeCAD's limit, and the recommendation changed accordingly.*

*Re-posed 2026-12-05: OQ-DES-OML15 was decided, refusing spans that touch a spiral section and
leaving the transitions' form to a later question; and OQ-DES-OML11's decided spread, written in a
corner's own parameter, left that parameter undefined across a spiral corner's three pieces, which
OQ-DES-OML11 had assigned to this question. That is added as an independent choice.*

*Re-posed 2026-12-06: the transitions' ramp was measured for the cubic, the PH quintic and the PH
septic, which showed alternative 2 improves on OQ-DES-OML13's objective rather than costing it;
reweighting was added as a third way to carry the transitions, after it was built in FreeCAD and
removed the inner joints' edge at far lower degree than reshaping; alternative 5, the PH septic,
was added; and alternative 2's OpenVSP drawback was removed, since exactness is required of the
FreeCAD solid only.*

**Alternatives**

1. **Refuse a nonzero angle or curvature on spiral corners.** Keeps the cubic at the lowest degree,
   but a spiral corner's side panels could only leave their stations along the body axis, and with
   every spiral span already refused (OQ-DES-OML15) it refused nothing more.
2. **Make each transition a Pythagorean-hodograph (PH) quintic,** whose speed is a polynomial and
   whose unit normal is therefore rational. Exact for every control; 16 beside an arc and 18 between
   two spiral corners with the spread, reweighted; and a gentler ramp than the cubic (4.8 % against
   15.4 % above linear at 1.132 R). It replaces OQ-DES-OML13's cubic, and reshaped by a cubic it
   would reach 29.
3. **Use the cubic's hodograph normal unnormalized.** Exact and low in degree, but a written
   strength varies along the transition with the cubic's speed, by up to a factor of 1.30.
4. **Fit the field on transitions to a tolerance.** A refit of sampled geometry, rejected for exact
   geometry.
5. **Make each transition a PH septic.** Its ramp is within 0.1 % of linear, but two reweighted
   septic corners in one span reach degree 26, over the limit.

Independently, the transitions were to be carried in their own form (an edge at the inner joints,
2.26° in the case measured), reweighted by a rational-linear reparameterization (exact, no edge,
the piece's denominator raised to its numerator's degree), or reshaped by a cubic (over the limit
for 2 and 5). And the spread's parameter ψ across the corner was to be linear in each piece with
matched rates, leaving a step in curvature at the inner joints, or a polynomial of degree 2 with no
step, which reaches 28 between two reweighted spiral corners.

**Recommendation**

Alternative 2 with the transitions reweighted: exact for every control, no edge, within the limit
everywhere, and a gentler ramp than the decided cubic, with OQ-DES-OML13 reopened for the quintic.
For ψ, linear in each piece with matched rates, but to be decided only after measuring whether the
curvature step it leaves defeats the section type's purpose.

**Decision**

Alternative 2, as recommended, with the transitions reweighted. Each transition of a
spiral-transition rounded rectangle is a planar PH quintic, so the lengthwise field is exact on it
for every angle, strength and curvature written. At each inner joint the transition keeps its own
form up to a rational-linear reparameterization, chosen per station and span so that the stations'
speed ratios across the joint agree; it is not reshaped. The quintic replaces OQ-DES-OML13's cubic,
and OQ-DES-OML13 was reopened the same day for the quintic's shape rule. How ψ runs across a spiral
corner was not decided, since the recommendation left it to a measurement; it is
[OQ-DES-OML17](#open-questions).

**Rationale**

The project owner chose it as recommended. Inferred: it is the only alternative exact for every
control that leaves no edge at the inner joints within FreeCAD's degree limit, and it improves on
the ramp OQ-DES-OML13 optimizes instead of costing it.

**Caveats**

- Spans touching a spiral section stayed refused (OQ-DES-OML15) until the section's pieces were
  decided, which [OQ-DES-OML18](#open-questions) did on 2026-12-07. OQ-DES-OML17 was decided 2026-12-07.
- Only the patch beside an arc was built (degree 16 with the spread); 18 between two spiral corners
  is derived.
- A degree-2 ψ would have taken two reweighted spiral corners in one span to 28, over the limit;
  OQ-DES-OML17 chose a linear ψ (2026-12-07), which keeps 18.
- Peak dκ/ds is an unvalidated stand-in for the flow. The PH septic (alternative 5) is the option if
  flow analysis shows the quintic's remaining 0.2 % to 16 % matters.
- The export approximates the transitions by cubics, as it does the arcs.

**Where it is recorded**

- The transition's form and why it is exact: [§3.6](#36-the-spiral-transition-rounded-rectangle),
  "The transition's form"; its mathematics:
  [oml_loft.md §3.3](../algorithms/oml_loft.md#33-a-transition-whose-unit-normal-is-rational).
- The reweighting: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps),
  item 8; its mathematics:
  [oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints).
- Its measurements: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), "A spiral
  corner's inner joints"; the ramp measurements, in §3.8, "A spiral transition's shape".
- The study code: [spiral_transition.py](../../src/Fuselage/tools/oml_station_study/spiral_transition.py)
  and [spiral_joint.py](../../src/Fuselage/tools/oml_station_study/spiral_joint.py).

### OQ-DES-OML15 — Which segments correspond between cross-sections of different types — RESOLVED 2026-12-05

**Problem**

The loft joins two stations piece by piece, each piece given the same range of the section
parameter $v$ on both, so it needs each type's pieces and a rule for each piece's share of $v$.
Pieces were defined only for the point, the circle and the rounded rectangle. The ellipse has no
joints of its own, an `EDIT_CURVE`'s segments are the designer's, and a spiral corner has
transitions a plain corner lacks. The shares do not change the edge at a joint, but they set how
fast a blend moves around each piece, and so its overshoot and the end slopes the half sides need.
Only shares in proportion to the two stations' lengths averaged had been measured. A piece one
station lacks cannot be given zero length, and every choice had to keep each span's shared
symmetry.

*Re-posed 2026-12-02: the arc-speed conflict added, and the question made to follow
[OQ-DES-OML2](#open-questions), reopened, since segments with shares of $v$ are its alternative 2.*

*Re-posed 2026-12-04: [OQ-DES-OML2](#open-questions) was decided as its alternative 5. Its per-station
cubics resolve the arc-speed conflict, since each station's speed is made continuous whatever the
shares; the circle is no longer written with zero-length sides; and a zero-length piece is now
excluded, so the alternatives' minimum share for one is replaced by cutting the missing piece from
the station that lacks it.*

*Re-posed 2026-12-04: OQ-DES-OML2 was reopened the same day. This posing assumes a layout that
makes each station's speed continuous at its joints, as alternative 5 and the variant its
recommendation names both do; it follows OQ-DES-OML2's decision.*

*Re-posed 2026-12-05: OQ-DES-OML2 was decided as its alternative 6, which leaves corners in their own
form and reshapes only the half sides. The problem now states that layout and its rule for steep
slopes, and that whether a spiral corner's transitions keep their own form belongs to this
question, since it sets which field OQ-DES-OML14 can build.*

**Alternatives**

1. **One rule for every type: pieces cut from whichever station lacks them,** shares by averaged
   length, an ellipse divided like a circle, a plain corner beside a spiral one cut into three arcs,
   an `EDIT_CURVE` required to have a point at each of its neighbor's joints. One rule and exact
   everywhere, but measured only for the circle.
2. **Correspondence written in the definition file,** span by span, with defaults for today's
   types. Handles any type, but is a field with no `.vsp3` counterpart and can break a shared
   symmetry when written by hand.
3. **Today's types only for now,** shares by averaged length for the point, circle and rounded
   rectangle, and a span touching any other type refused. Unblocks today's nose and tail with the
   measured rule, but leaves three of §3.1's supported types unbuildable for now.

Independently, a spiral corner's transitions could keep their own form, at the lowest field degree
but with an edge at its inner joints unless the shares happen to match, or be reshaped like half
sides, continuous in speed but beyond FreeCAD's limit for OQ-DES-OML14's exact field.

**Recommendation**

Alternative 3 now, then alternative 1 for each further type when first needed, after measuring it
as §3.8 measured the circle; for the spiral corner, that measurement decides whether its
transitions keep their own form.

**Decision**

Alternative 3, as recommended. Each piece's share of $v$ is in proportion to its two stations'
lengths averaged. Pieces are defined for the point, the circle and the rounded rectangle; a span
that touches an ellipse, an `EDIT_CURVE` or a spiral-transition rounded rectangle is refused, naming
the span and the type, as is a rounded rectangle whose corner arc reaches past a side's midpoint.

**Rationale**

The project owner chose it as recommended. Inferred: it lets today's nose and tail be built with the
one share rule every measurement used, without deciding the other types' pieces before any shape
needs them.

**Caveats**

- The ellipse, the `EDIT_CURVE` and the spiral-transition rounded rectangle are supported as
  sections (OQ-DES-OML1) but cannot be lofted until their pieces are decided. The recommendation's
  path for each is alternative 1 after a measurement; that is to be posed as a new question when a
  shape first needs one.
- Whether a spiral corner's transitions keep their own form is undecided, and with it which
  alternative of [OQ-DES-OML14](#open-questions) can be built.
- The averaged-length rule is the only one measured. It sets today's tail's steepest half-side
  slope (4.05, degree 6); another rule could lower it, unmeasured.

**Where it is recorded**

- The rule and the refusals: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps),
  item 1.
- The share formula:
  [oml_loft.md §4.1](../algorithms/oml_loft.md#41-common-degree-common-knots-corresponding-features).
- The measurements it rests on: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured).

### OQ-DES-OML16 — How an import tells the definition's stations from those the export added — SUPERSEDED 2026-12-13 BY OQ-DES-OML29

**Problem**

The export (§5) writes, between the definition's own stations, stations it generates, about 26 to
28 per span on today's shapes, each an ordinary OpenVSP rounded rectangle with every control set.
A `.vsp3` carried nothing saying a station was generated, so an import of an exported file would
read them as part of the definition, turning the approximation into the shape and multiplying the
station count on every round trip.

**Alternatives**

1. **Mark added stations in the `.vsp3`.** An identifying name or a parameter OpenVSP stores but
   does not use, and the import drops marked stations. The file explains itself to both tools, but
   a designer editing in OpenVSP can delete, copy or edit a marker. It needed OpenVSP to keep the
   marker through a save and reload.
2. **A sidecar file beside the `.vsp3`.** The export writes the definition next to it, and the
   import of an exported model reads that instead. Round-trips every field, but edits made in
   OpenVSP are lost and a stale sidecar has to be detected.
3. **Refuse to import an exported file with added stations.** Nothing to build, but OpenVSP stops
   being an authoring tool for any shape once exported, and recognizing such a file needs
   alternative 1's marker anyway.

**Recommendation**

Alternative 1 with a user-parameter marker, if OpenVSP keeps it through a save and reload, since
the file then explains itself to both tools; alternative 2 otherwise.

**Superseded by**

[OQ-DES-OML29](#open-questions), decided 2026-12-13 for its alternative 4: an imported `.vsp3` is
authoritative, and the import keeps every station it holds, the added ones included. The import
no longer needs to tell the definition's stations from the export's, so the question is moot.
It had been resolved on 2026-12-06 for alternative 1: the export marked each added station with
an OpenVSP attribute named `oml_generated` on its cross-section, chosen over a user parameter
because OpenVSP 3.50.5 keeps user parameters for the whole model, where a station can only be
named by an index that an inserted station shifts. OpenVSP was measured to keep the attribute
through a save and reload, through stations inserted before it, and onto a copied station. The
mark existed only so that the import could drop those stations, so the export no longer writes
it.

**Caveats**

None. Nothing implemented the mark.

---

### OQ-DES-OML17 — How the corner spread's parameter runs across a spiral corner — RESOLVED 2026-12-07

**Problem**

Across a corner whose two sides' loft controls differ, the controls' components blend by the
quintic smoothstep $g(\psi)$ in the corner's own parameter ψ ∈ [0, 1] (OQ-DES-OML11). A spiral
corner is three pieces, a PH quintic transition, an arc and a mirrored transition, each with its
own parameter, and nothing defined how ψ runs across them. ψ's rate had to be continuous at the
inner joints or the surface creases along them. The rule also had to keep the sections from
bending much tighter than the stations, avoid a step in their curvature at the inner joints, which
works against the section type's purpose, and keep every patch within FreeCAD's degree limit of 25.

*Re-posed 2026-12-06: measured. The step in the sections' curvature at the inner joints was assumed
to come from a step in ψ's second rate, which alternative 2 removes. Measured, it comes mostly from
the station's own step in dκ/ds there, from the transition's ramp to the arc's constant curvature,
so alternative 2 leaves it as alternative 1 does. Each alternative is restated with its
measurements, and a recommendation made.*

**Alternatives**

1. **ψ linear in each piece, with shares matched to its rate at the inner joints.** Spreads the
   change over the whole corner at no added degree (16 beside an arc, 18 between two spiral
   corners). Measured on the tail's controls at a 7 R span, the sections bend to 1.31/R against a
   plain corner's 3.42/R, and their curvature steps by 3.1 × 10⁻² of 1/R at the inner joints.
2. **ψ of degree 2 in each piece, matching its rate and the rate of its rate.** Removes ψ's own
   step, but the sections' curvature still steps, by 3.4 × 10⁻² of 1/R, since the step comes mostly
   from the station's dκ/ds. A patch reaches degree 28 between two spiral corners, over FreeCAD's
   limit.
3. **The spread on the arc only.** No step anywhere at no added degree, but the change is squeezed
   onto the arc, 0.43 R of the corner's 2.69 R, and the sections bend to 26.8/R, about twenty times
   alternative 1. A corner with no arc has nowhere to spread.

**Recommendation**

Alternative 1: it bends the sections least at no added degree, and the step it leaves comes mostly
from the station's own dκ/ds, which no rule spreading over the transitions removes.

**Decision**

Alternative 1, as recommended. ψ is linear in each piece's own parameter, taken before any
reweighting, with the arc's share and each transition's in the ratio of their parameter speeds at
the inner joints, so that ψ's rate along the section is continuous there. A corner with no arc
gives each transition half. The spread keeps degree 5 in each piece, and patches keep the degrees
OQ-DES-OML14 set: 16 beside an arc, 18 between two spiral corners.

**Rationale**

The project owner chose it as recommended. Inferred: it bends the sections least of the three at
no added degree, alternative 2 does not remove the step it was meant to remove and fails the degree
limit between two spiral corners, and alternative 3 bends the sections twenty times as much.

**Caveats**

- The sections' curvature steps by about 3 % of 1/R along each inner joint's line between stations
  in the case measured. The section type exists to bound the rate of change of curvature, and this
  step is left in place.
- Measured on one corner, one set of controls and two span lengths, with the field's first
  derivative only; the second derivative's field, from $K$, was not included, and nothing was built
  in FreeCAD.
- Spans touching a spiral section were refused until the section's pieces were decided, which
  [OQ-DES-OML18](#open-questions) did on 2026-12-07 (§3.3 item 9).

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "Across
  a spiral corner, ψ is linear in each piece".
- The measurement: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), "The spread
  across a spiral corner", with its data,
  [oml17_spiral_spread.csv](../data/oml17_spiral_spread.csv).
- The study code:
  [spiral_spread.py](../../src/Fuselage/tools/oml_station_study/spiral_spread.py).
- The test: Test Strategy, `test_oml_spiral_corner_spread_rate_matched`.

### OQ-DES-OML18 — Which points of a spiral corner connect to which points of the neighboring station's corner — RESOLVED 2026-12-07

**Problem**

The loft connects each point of one station's cross-section to a point of the next station's by
cutting both into the same number of pieces and connecting them in order. A spiral corner is three
pieces, a transition, an arc and a mirrored transition, where a plain corner is one arc, so a plain
corner has nothing to connect to the spiral's two joints. Two spiral corners whose transitions have
different proportions have their joints in different places. No rule said how to connect them, so
every span with a spiral section at either end was refused. A poor rule makes the cross-sections
between the stations bend more tightly than either station, or makes their curvature rise more
steeply than along the spiral's transition, which defeats the purpose of the spiral corner.

**Alternatives**

1. **Cut at equal turn.** Each corner is cut at the other's joints, where it has turned as far as
   the other has at that joint. It leaves no step in curvature at any joint, but beside a plain
   corner the cross-sections' curvature rises up to fifteen times as steeply as along the spiral's
   transition, more steeply the smaller the plain corner's radius.
2. **Cut at equal fractions of length.** Each corner is cut at the other's joints, at the same
   fraction of its own length. Beside a plain corner the cross-sections' curvature rises about as
   steeply as along the spiral's transition, and no other cut measured was gentler. It leaves steps
   of at most 0.45 % of 1/R at the joints, and where the two radii are equal the cross-sections bend
   up to 7.5 % more tightly than either station.
3. **Piece to piece.** Between two spiral corners, transition to transition and arc to arc. It needs
   the fewest patches, but where the transitions' proportions differ the cross-sections' curvature
   steps by 10 % to 50 % of 1/R at the joints. It cannot be used beside a plain corner.

**Recommendation**

Alternative 2: beside a plain corner, the common case, it keeps the cross-sections' curvature
rising about as gently as along the spiral's transition, and between two spiral corners it is as
good as alternative 1.

**Decision**

Alternative 2, as recommended. A spiral-transition rounded rectangle is cut, in each quarter, into
half of one straight side, a transition, the arc, the mirrored transition and half of the next
straight side. In a span where either station has a spiral corner, wherever one corner has a joint
the other corner is cut at the same fraction of its own length, and the pieces are then connected
in order. The reparameterization that matches the stations' speeds at each joint is carried by the
forward station's pieces, by convention; which station carries it does not change the surface.

**Rationale**

The project owner chose it as recommended. Inferred: a spiral section will most often sit next to an
ordinary rounded rectangle, where alternative 2 keeps the spiral corner's purpose and alternative 1
does not; its steps are an order smaller than the 3 % the corner spread already leaves at the same
joints (OQ-DES-OML17); and it is the rule a circle already follows.

**Caveats**

- Where the plain corner's radius equals the spiral's arc radius, the cross-sections between the
  stations bend up to 7.5 % more tightly than either station at a 90° corner (4.9 % at 120°).
- The measurement covers a lengthwise field along the body axis only, one transition length on the
  spiral station, and corners turning 90° and 120°. Nothing was built in FreeCAD; the patch degrees
  of 16 and 18 come from OQ-DES-OML14 (16 built, 18 derived).

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), item 9.
- The measurement and its figures: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured),
  "Connecting a spiral corner to its neighbor", with its data,
  [oml18_spiral_pieces.csv](../data/oml18_spiral_pieces.csv).
- The study code:
  [spiral_pieces.py](../../src/Fuselage/tools/oml_station_study/spiral_pieces.py) and
  [draw_oml_spiral_pieces.py](../../src/Fuselage/tools/draw_oml_spiral_pieces.py).
- The test: Test Strategy, `test_oml_loft_spiral_corner_cut_at_length_fractions`.

### OQ-DES-OML19 — Which direction a point station's loft controls are measured from — RESOLVED 2026-12-07

**Problem**

The loft builds each station's lengthwise derivatives from the section's true outward normal at
each joined point, and a point station has no curve and so no normal. Nothing said what stands in
its place. OpenVSP's own choice, an assumed circle evenly spread in its parameter, cannot be held
exactly in FreeCAD. The choice decides what the surface does close to the point: whether a blunt
tip has one curvature, what shape a pointed tip's section has, and what a shrinking station tends
to. Today's four points are flat end caps, where it decides only whether a lofted cap folds
([OQ-DES-OML21](#open-questions)).

*Re-posed 2026-12-07: added choice 3; explained why choices 1 and 2 agree along straight sides; and
added what each choice does at the point itself (its tangent plane, its section close to the
point, what a shrinking station tends to and the curvature of a blunt tip), which the first
posing did not consider.*

*Re-posed 2026-12-07: added choice 4, a differential ellipse built from the point's own side
controls, with what it does at the point, whether FreeCAD holds it exactly and how OpenVSP writes
it.*

**Alternatives**

1. **The neighbor's true normal.** Exact, with no added degree, and what a shrinking copy of the
   neighbor tends to. A pointed tip's section is round near the point, and a blunt tip is shaped
   like a sphere toward the corners and like a cylinder toward the sides, so it has no single
   curvature. The only choice that does not fold the nose's aft cap if caps are lofted. 1.1 mm to
   1.5 mm from OpenVSP's own surface.
2. **The side normals, blended across corners.** Exact, but a diamond near a pointed tip, 29 %
   short at a corner's middle, which doubles a blunt tip's curvature there. No shrinking station
   tends to it.
3. **Toward the joined point.** Exact, and square in section right to a pointed tip, but the
   strength leaving the point runs up to 33 % above the written value, by a scale that is one
   arbitrary choice among many. No shrinking station tends to it.
4. **A differential ellipse from the point's own side controls.** A unit circle divided like the
   neighbor, stretched by the point's side controls, the parts along the axis blended by $p_y^2$
   and $p_z^2$. The only choice under which a blunt tip has one curvature; round near a pointed
   tip, like choice 1; nothing new to write, OpenVSP writing and reading it unchanged, 0.4 mm to
   0.6 mm from OpenVSP's own surface; exact, degree 5 to 6 per piece, and built in FreeCAD into a
   valid closed solid. It folds the nose's aft cap if caps are lofted.

**Recommendation**

Alternative 4: the only choice that gives a blunt tip one curvature, the closest to OpenVSP's own
point station, with no new field, and verified exact in FreeCAD.

**Decision**

Alternative 4, a differential ellipse from the point's own side controls. A point's derivatives
are those of §3.3 item 10, made from the side controls the definition already holds, with no new
field. The point's circle is laid out and parameterized as a circle station in the same span would
be. The export writes the point station and its controls to OpenVSP unchanged, and the import
reads them back unchanged.

**Rationale**

The recommended alternative was chosen, without further reasons given; the recommendation's are
taken as the rationale (inferred). It is the only choice under which a blunt tip is a smooth dome.
It gives a pointed tip the same round section as OpenVSP. It is written in OpenVSP as the point
station already is, and its surface is the closest to OpenVSP's own. FreeCAD holds it exactly, as
far as a closed, valid solid.

**Caveats**

- Item 10's reparameterization of the point's circle was verified by a build after the decision,
  on the loft's own layout of $v$. It gives degree 15 on a half side and 6 on a corner, exact,
  valid in FreeCAD and closing into a solid, and it removes an edge of up to 0.15° that the
  circle would leave in its own parameter (§3.8). The degree of 18 first derived for it cannot
  arise beside a point, since the neighbor's half sides then never need more than the cubic.
- A neighbor that leaves the point's span at a nonzero angle keeps §3.3's remaining edge at its
  joints, under this decision as under any other: 6.57° midway along a pointed span whose
  neighbor leaves at 10°.
- Where opposite sides' controls differ, as a body mirrored only left to right allows, the
  curvature leaving upward and downward differ, and a blunt tip has no single curvature across
  that plane (derived, not measured).
- Close to a pointed tip the section is round, or elliptical, whatever the neighbor's shape.
- Lofted, today's flat caps fold under it, the nose's aft cap included. Flat caps are therefore
  not lofted: they are planar faces closing the end station (decided 2026-12-07,
  [OQ-DES-OML21](#open-questions)).

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 10.
- The measurements and figures: [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured),
  "A point station's derivatives".
- The data: [oml19_point_tip.csv](../data/oml19_point_tip.csv),
  [oml19_point_tip_freecad.csv](../data/oml19_point_tip_freecad.csv),
  [oml19_point_tip_vsp.csv](../data/oml19_point_tip_vsp.csv) and
  [oml19_point_tip_layout.csv](../data/oml19_point_tip_layout.csv).
- The tests: Test Strategy, `test_oml_loft_point_patches_are_the_defining_formula`,
  `test_oml_loft_blunt_tip_one_curvature` and `test_oml_point_span_solid_closes`.

### OQ-DES-OML20 — What the FreeCAD loft does with a slew — RESOLVED 2026-12-16

**Problem**

OpenVSP's slew turns each lofting line's direction, and its second derivative, about the section's
outward normal, so lines leave a station leaning along the section. It can be built exactly, keeps
side panels flat, and bulges the surface where the outline curves (0.32 mm at 10° on 10 mm
corners). OpenVSP never refuses a slew, and its station ties (`TBSym`, `RLSym`, `AllSym`) tie the
values entered, not the surface: with the default ties and a right-side slew, its body missed its
own mirror image in z = 0 by 6 % of the station's height. A slew on a side whose middle a plane
crosses breaks a station's symmetry about that plane, and a body built from such stations cannot be
made as one cell reflected across it. The question was what station symmetry means for a slew, and
what happens to a body mirror plane a slew breaks; a mirrored copy is never affected.

*Re-posed 2026-12-07: the first posing said a slew breaks the flat-wrap requirement. It does not:
measured, a slew constant along a side keeps the side's panel flat. What it does change is the
shape wherever the outline curves, and the symmetry wherever its curvature varies, now measured
and drawn. Building OpenVSP's solve for an
unset control was found not to be exactly possible, and was replaced by reading back OpenVSP's own
values.*

*Re-posed 2026-12-11: narrowed to the slew. The project owner decided that a station may leave its
direction and curvature blank (§3.3), so refusing that is no longer an option. It can also be built
exactly after all; how is OQ-DES-OML31.*

*Re-posed 2026-12-15: refusing the slew, the recommended alternative, was removed. The project
owner's decision of 2026-12-11 makes OpenVSP's lofting features the baseline requirement for the
loft, and the slew is one of them, so refusing it drops a requirement. How a slew meets a mirror
plane was measured, and it leaves one construction that meets the settled requirements.*

*Re-posed 2026-12-16: the 2026-12-15 posing refused a nonzero slew on a side that a body mirror
plane crosses. OpenVSP refuses no slew, and measured, its station ties do not stop a slew breaking
the station's symmetry. The Problem now separates station symmetry, body mirror planes and mirrored
copies, and asks what station symmetry means for a slew and what happens to a body mirror plane a
slew breaks.*

**Alternatives**

In every alternative the slew is built, and a slewed body can be mirrored into a copy.

1. **Station symmetry is exact; a body mirror plane is exact.** A station names a symmetry only if
   its values, slew included, have it. Every named symmetry is exact, but OpenVSP's default ties on
   a slewed station come back from a round trip turned off.
2. **Station symmetry is a tie, as in OpenVSP; a body mirror plane is exact.** Station symmetry ties
   values one to one with OpenVSP's ties, and the slew of a side the station's plane crosses is held
   as its own value. A body mirror plane still means the body is symmetric about it, so a slew that
   breaks it is not allowed under it.
3. **Station symmetry is a tie; a body mirror plane is used only where the body keeps it.** Nothing
   is refused, but a declared body mirror plane no longer guarantees symmetry, and the cowls' one-cell
   cut would have to check it segment by segment.

**Recommendation**

Alternative 2: it keeps OpenVSP's ties one to one and every body mirror plane exact, which the cell
construction, the squareness at the plane and the cowls' one-cell cut rest on.

**Evidence**

*2026-12-15.* A slew per side against body mirror planes, measured in scratch on the method of
[slew.py](../../src/Fuselage/tools/oml_station_study/slew.py), with OpenVSP's per-side signs
([oml20_slew_mirror.csv](../data/oml20_slew_mirror.csv)). Each cell is the largest distance from the
surface's section, mirrored in the plane, back to the section itself.

| Span, θ = 0 | Slew | Right and left alike: about y = 0 | Right alone: about z = 0 | Right alone: its midpoint's line off z = 0 |
| --- | --- | --- | --- | --- |
| Square to square | 5° | 0.0000 mm | 0.069 mm | 1.28 mm |
| | 10° | 0.0000 mm | 0.24 mm | 2.55 mm |
| | 20° | 0.0000 mm | 0.83 mm | 5.02 mm |
| Circle to circle | 10° | 0.0000 mm | 0.021 mm | 2.55 mm |
| Square to tail station | 10° | 0.0000 mm | not symmetric about z = 0 | — |

*2026-12-16.* What OpenVSP does with a slew under its station ties, measured through its API on the
default fuselage's station 2, 2.5 by 3.0 model units, every side's angle set and a slew of 10°
entered on both of a side's values ([oml20_vsp_ties.csv](../data/oml20_vsp_ties.csv)). Each
asymmetry is the largest distance from a section point mirrored in the plane back to the section,
on seven sections along the span; the resolution is about 0.002 units. OpenVSP built every case.

| Ties | Slew entered | Slews held (right, bottom, left, top) | About z = 0 | About y = 0 |
| --- | --- | --- | --- | --- |
| `TBSym` and `RLSym` (default) | right | 10°, 0, 10°, 0 | 0.185 | 0.002 |
| `TBSym` | right | 10°, 0, 0, 0 | 0.097 | 0.020 |
| `AllSym` | top | 10° on all four | 0.184 | 0.186 |
| `AllSym` | right | 0 on all four (the top's value wins) | 0.000 | 0.002 |
| `TBSym` | top | 0, 10°, 0, 10° | 0.000 | 0.187 |

With θ = 10° the asymmetry is up to 40% larger and the line's departure 2% smaller. The right side slewed alone is also 0.32 mm from
symmetric about y = 0 at 10° on the squares, since its mirror image, the left side, is not slewed.

**Decision**

Alternative 2, as recommended. The slew is built about the section's outward normal with
OpenVSP's signs (§3.3, "The slew"). A station's named symmetry is a tie on its values, one to one
with OpenVSP's ties, and the slew of a side its plane crosses is held as that side's own value
(§2.3). A body mirror plane remains an exact symmetry of the body: under it, a slew whose
perturbation is normal to the plane, which is any nonzero slew where the plane crosses the section,
is not allowed, and the reader refuses it, naming the file, the station, the side and the plane
(§3.2). Slews whose perturbation is parallel to a body mirror plane, such as equal right and left
slews under the plane y = 0, are built, and a mirrored copy is supported whatever the slew.

**Rationale**

The project owner's reasons: a construction that claims exact symmetry, as one built from a body
mirror plane's cell does, cannot have a slew that breaks the symmetry in the direction normal to
the plane, since the cell relies on that symmetry being kept. Mirrored copies, and slews whose
perturbation is parallel to the plane, do not break it, so both remain supported.

**Caveats**

OpenVSP's slew signs on the top and bottom sides are read from its source and have not been
confirmed by building in OpenVSP; only the right and left were. OpenVSP turns about its assumed
circle's normal rather than the true one (§2.4, step 2), so where the two differ the FreeCAD
surface departs from OpenVSP's, as a set angle does under OQ-DES-OML10's rule.

**Where it is recorded**

- The construction: §3.3, "The slew".
- The rule under body mirror planes: §3.2.
- Station symmetry as a tie for the slew: §2.3.
- The schema's constraint on `slew_rad`: [oml_definition.md](../schemas/oml_definition.md).
- Evidence retained: [oml20_slew.csv](../data/oml20_slew.csv),
  [oml20_slew_mirror.csv](../data/oml20_slew_mirror.csv),
  [oml20_vsp_ties.csv](../data/oml20_vsp_ties.csv).
- Implementation: IP-OML-60 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML21 — How a flat end cap is built — RESOLVED 2026-12-07

**Problem**

Today's nose and tail close each end with a point station lying in its neighbor's plane, with
angles of ±90° and no curvature: a flat end cap. Lofted like any other span, a cap's quintic poles
next to the neighbor lie on its section offset inward by $\ell S/5$ and $2\ell S/5$, and where that
offset passes a corner's center of curvature the cap's patch folds over itself. Today's tail caps
($\ell S/R$ = 7.5 and 9) fold under every way of making the point's derivatives, and the nose's aft
cap ($\ell S/R$ = 5) under all but one. A folded patch covers the same flat region, but its normal
flips inside the fold, so offsetting the surface into a wall, or meshing it, fails there.

**Alternatives**

1. **A planar face.** A cap recognized as flat is built as the plane region inside the neighbor's
   section, exactly, with nothing to fold. Its drawback is a second kind of face, and a sharp
   boundary between a flat cap and a nearly flat one that is lofted.
2. **Loft it, and refuse a cap that folds.** One construction, but it refuses today's tail.
3. **Loft it, with the strengths toward the cap replaced** by ones that cannot fold. Builds today's
   definitions, but with derivatives at the neighbor that are not the written ones.

**Recommendation**

Alternative 1: a flat region held exactly, with no fold and no singular point, and today's bodies
closed without the point's derivatives.

**Decision**

Alternative 1, extended. The FreeCAD construction builds both: point stations, lofted (§3.3
item 10), and flat end caps, each a planar face closing the first or last station's section in
its own plane. A flat cap is not a point station: closing an end flat does not need one, at least
in the FreeCAD construction. That goes beyond the recommendation, which recognized a point station
in its neighbor's plane and built it as a planar face.

**Rationale**

As decided: the construction and its parameterization should implement both point stations and
flat caps that are a planar closure of the first or last station, and a point station should not
be needed to close a flat cap.

**Caveats**

- An end that is open in OpenVSP, as some analysis tasks need, is also closed flat in FreeCAD, since the
  FreeCAD OML must be a solid (stated 2026-12-07, after the decision).
- How a definition records an end's OpenVSP closure, and what becomes of a point station lying
  in its neighbor's plane, were decided the same day ([OQ-DES-OML22](#open-questions)): a closure
  key on the end station, and such point stations refused in definition files and converted on
  import.
- A point station whose span is nearly flat is still lofted, and can fold.

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 11.
- The fold's measurement: [oml19_point_tip.csv](../data/oml19_point_tip.csv), its cap rows, from
  [point_tip.py](../../src/Fuselage/tools/oml_station_study/point_tip.py); the figure
  [cap_fold.svg](img/oml_point/cap_fold.svg).
- The test: Test Strategy, `test_oml_solid_flat_cap_planar`.

### OQ-DES-OML22 — How an end's OpenVSP closure is written, and what becomes of a point station in its neighbor's plane — RESOLVED 2026-12-07

**Problem**

FreeCAD closes every end that is not a point with a planar face (OQ-DES-OML21), but OpenVSP closes
a fuselage's end in several ways: open, which some analysis tasks need, or with one of its end caps,
flat, point, edge, sharp or round, each with a length factor, offset, strength and sweep flag. Only
the definition can record which the `.vsp3` should hold, and it had no way to. Today's definitions
close their four ends with point stations lying in their neighbor's plane, which fold if lofted.

*Re-posed 2026-12-07: OpenVSP's open ends are needed for some analysis tasks, so an end that is not
a point must record whether OpenVSP leaves it open or caps it flat. The first posing had an end
that is not a point always closed flat in OpenVSP too, which no longer holds.*

*Re-posed 2026-12-07: widened from open and flat to every closure OpenVSP offers, with its
parameters, since round and sharp caps are common on aerodynamic bodies and the design follows
OpenVSP's methods except where it chose otherwise. The alternative with nothing written, every
end open in OpenVSP, was dropped: it cannot write a round, edge or sharp cap.*

**Alternatives**

1. **An end-closure key mirroring OpenVSP's; a flat point station refused in a definition file and
   converted on import.** Every closure written one way, one to one with OpenVSP, open by default.
   It costs a rewrite of today's two definition files, and a round trip turns today's `.vsp3`
   point stations into `FLAT_END_CAP`, whose mesh is a coarser fan with zero-area slivers, its hub
   fixed at the station's origin.
2. **The same key; flat point stations kept and built as a flat end.** Today's files and `.vsp3`
   unchanged, and a point station's hub can be placed at the centroid; but two ways of writing a
   flat end, which round-trip differently, and a sharp boundary between a flat point station and a
   nearly flat one that is lofted.

**Recommendation**

Alternative 1: each of OpenVSP's closures written one way, one to one, with nothing written for
the open default.

**Decision**

Alternative 1. A first or last station that is not a point may carry a closure: a type (open,
flat, point, edge, sharp or round) and OpenVSP's length factor, offset, strength and sweep flag,
each defaulting to OpenVSP's. The export and import carry it to and from `CapUMinOption`,
`CapUMaxOption` and their parameters; OpenVSP's round, extended options are refused by name on
import. A definition file that closes an end with a point station in its neighbor's plane is
refused, and the import converts such a station into a flat closure on its neighbor.

**Rationale**

The recommended alternative was chosen, without further reasons given; the recommendation's are
taken as the rationale (inferred): one way to write each of OpenVSP's closures, one to one, with
nothing written for the open default.

**Caveats**

- Today's [`nose.toml`](../../src/Fuselage/oml/nose.toml) and [`tail.toml`](../../src/Fuselage/oml/tail.toml) are rewritten without their four point stations, with flat
  closures on their neighbors instead, and the test pinning them to today's model changes with
  them.
- A round trip of today's `.vsp3` turns its four flat point stations into `FLAT_END_CAP`. OpenVSP's
  mesh of those ends becomes the end cap's coarser fan, with zero-area slivers and its hub at the
  station's origin rather than the section's centroid, which matters to an analysis run on
  OpenVSP's mesh (§3.8).
- OpenVSP's four round, extended options are not supported until their construction is
  characterized.

**Where it is recorded**

- The rule: [§2.3](#23-the-definition-file) and
  [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 11.
- OpenVSP's end caps, and where its flat end converges, with their data:
  [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), "OpenVSP's end caps".
- The work: IP-OML-24 in the implementation plan.

### OQ-DES-OML23 — How FreeCAD builds OpenVSP's round, edge and sharp end caps — RESOLVED 2026-12-07

**Problem**

OpenVSP's edge, sharp and round caps stand out ahead of the end station, and FreeCAD must build
them exactly. OpenVSP builds each by pairing the control points of its own cubic re-approximation
of the section across the split between its bottom and top halves, and joining each pair by a
profile. The FreeCAD section is exact and laid out differently, so it has no such control points,
and applied to points of the curve instead, parts of the recipe (the chord, a distance, and a unit
direction blended across a corner) are not ratios of polynomials.

**Alternatives**

1. **OpenVSP's recipe on the FreeCAD section's own control net.** The section's exact pieces split
   at mirrored joints and raised to a common degree, the recipe applied column by column, the
   round cap's arc made exact. Exact for every section and OpenVSP's own method, but it differs
   from OpenVSP's cap where the two control nets differ, by an amount not yet measured, and needs
   a weight rule for pairs whose control points carry different weights.
2. **The recipe applied to points of the exact curve.** Defined by the section itself, and equal to
   OpenVSP's cap wherever OpenVSP's control points lie on the curve, but exact only on sections
   symmetric top to bottom with the same controls all around; others would be refused.

**Recommendation**

Alternative 1: OpenVSP's own construction, exact for every section, with its open points
measurable before it is built.

**Decision**

Alternative 1, as §3.3 item 12 states.

**Rationale**

The recommended alternative was chosen, without further reasons given; the recommendation's are
taken as the rationale (inferred): it is OpenVSP's own construction, exact for every section, and
the design follows OpenVSP's methods except where it has chosen otherwise.

**Caveats**

- The weight rule for a pair whose control points carry different weights is not set. Until it is,
  a cap on such a section is refused, naming the station; every section symmetric top to bottom,
  today's included, pairs equal weights.
- The cap's distance from OpenVSP's own cap, where the two sections' control nets differ, was
  measured after the decision (§3.8): within 0.0005 mm for edge and sharp caps and 0.010 mm for
  round ones on a rounded rectangle, and 0.016 mm on a circle. The equivalence check (§6) reports
  it on a body.
- The round cap's arc is exact, where Code-Eli's is two cubics within about 2 × 10⁻⁴ of the radius
  of a circle (derived), a difference of the same kind as the design's other exact constructions.

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 12.
- OpenVSP's construction, read from its source and checked against its mesh:
  [§3.8](#38-why-the-loft-is-laid-out-this-way-what-was-measured), "OpenVSP's end caps", with
  [oml22_vsp_cap_profiles.csv](../data/oml22_vsp_cap_profiles.csv).
- The work and its test: IP-OML-25, `test_oml_solid_end_caps_exact`.

### OQ-DES-OML24 — What tolerances make a .vsp3 equivalent to the exact loft, and so how many stations the export adds — RESOLVED 2026-12-16

**Problem**

OpenVSP builds its own surface from a definition's stations by a different rule from FreeCAD's exact
loft, so between stations the two differ: by up to 2.31 mm on today's tail and 0.161 mm on its nose,
both about 100 mm across. The export closes the gap by adding stations taken from the loft, and the
equivalence check compares the two surfaces, but none of its measures had a limit, so the export did
not know how many stations to add. The limits had first been set as the error of OpenVSP's facets at
the definition's recorded tessellation, which tied the station count (from about 12 to about 340 on
the tail) to a setting that has nothing to do with how well the loft fits. The project owner directed
that the two be separated. Every alternative shared these points: a tolerance on the loft sets each
span's count and judges exported files only; the distance at the stations is limited to 0.02 % of the
body's size (its largest station width or height); volume and area are compared with `CompGeom` at
401 points around, whatever the file holds, each within 0.5 %; and the facet setting drives nothing.
What remained was how the loft tolerance is defined, and its value.

*Re-posed 2026-12-11: reopened. It was resolved 2026-12-10 on its former alternative 1, the
definition's recorded tessellation setting every tolerance. The project owner observed that the
added stations should follow from how well the loft fits along the body, not from the facets around
it, and directed that the two be split.*

*Re-posed 2026-12-11: the values and station counts restated after OQ-DES-OML30's decision, which the
project owner put first. The proposed distance went from 0.2 to 0.1 mm, since the new stations reach
it cheaply and the nose no longer limits it.*

**Alternatives**

1. **A fixed distance, the same for every body: 0.1 mm.** The simplest to state and check; the nose
   needs no added stations and the tail about 9. The same number is strict on a large body and loose
   on a small one, and a surface whose direction is wrong can pass it.
2. **A distance in proportion to the body: 0.1 % of its size.** The same shape at another scale gets
   the same stations and verdict; today's counts are alternative 1's. A surface whose direction is
   wrong can still pass it.
3. **Alternative 2 and a limit on direction: 0.1 % of the body's size and 3°** between the two
   surfaces' normals at the points where the distance is measured. Limits both what an analysis
   reads, and adds no stations today (the tail within about 2.2° at the count the distance needs,
   the nose within 0.33°); a second number to set and measure.

**Recommendation**

Alternative 3: a limit in proportion to the body carries over to other sizes, and the limit on
direction costs nothing today while catching the ripples that distance alone once let through. At
0.1 % the tail gets about 9 added stations. Neither value had been tested against an aerodynamic
result.

**Evidence**

*2026-12-11.* OpenVSP's surface on today's tail at full size, against the exact loft, with the
stations evenly spaced edit curves as OQ-DES-OML27 decided
([oml24_loft_fit.csv](../data/oml24_loft_fit.csv)). "Free, smooth" is how OQ-DES-OML30 decided they
are written, and "set controls" is the earlier way it replaced. Distances were sampled at 8 points along each gap
and 96 around; a finer grid reads up to 5 % higher, so a count whose distance is close to a limit
may need one more station.

| Stations added | Set controls: distance | Set controls: direction | Free, smooth: distance | Free, smooth: direction |
| --- | --- | --- | --- | --- |
| 0, the definition as exported today | 2.31 mm | 22.7° | — | — |
| 4 | 0.664 mm | 9.0° | 0.347 mm | 4.3° |
| 6 | — | — | 0.176 mm | 2.8° |
| 8 | 0.297 mm | 8.9° | 0.105 mm | 2.2° |
| 10 | — | — | 0.064 mm | 2.1° |
| 12 | 0.194 mm | 8.9° | 0.047 mm | 1.9° |
| 16 | 0.149 mm | 8.9° | 0.027 mm | 1.4° |
| 20 | 0.122 mm | 8.9° | 0.016 mm | 1.1° |
| 40 | 0.066 mm | 8.9° | — | — |

*2026-12-11.* The nose with no stations added is within 0.161 mm and 1.8°, both between its circle
and its first rounded square. The equivalence check had reported 0.117 mm. The peak is narrow, and
the check's 64 points around the body fall on either side of it; sampled at those points the same
surface gives 0.117 mm again. A verdict needs a finer search for the largest distance
(IP-OML-33). With its own four stations written as edit curves, as they now will be, the nose is
within 0.020 mm and 0.33° ([oml30_nose_controls.csv](../data/oml30_nose_controls.csv)).

*2026-12-11.* Volume and area. OpenVSP's `CompGeom` measures its facets, not its surface, so at a
coarse setting both read low whatever the shape: by 2.2 % and 1.6 % at 17 points around,
OpenVSP's default, against 401. That is why the limits first followed the facet setting. Run at
401, the facets' own error is about 0.003 % of the volume, and what is left is the shape's:

| Tail, `CompGeom` at 401 points around | Volume against FreeCAD | Area against FreeCAD |
| --- | --- | --- |
| The committed `.vsp3`, no stations added | +0.22 % | −0.19 % |
| Set controls, 8 / 20 / 40 added | −0.009 / −0.006 / −0.006 % | +0.035 / +0.043 / +0.039 % |
| Free, smooth, 6 / 8 / 12 added | +0.008 / +0.006 / −0.001 % | +0.004 / +0.001 / −0.004 % |

A distance limit bounds the volume error, at about the distance times the area: 0.1 mm allows at
most 0.7 % on the tail, and in practice far less, because the surface lies outside the loft in some
places and inside in others. It does not bound the area error: the ripples left by the set controls
add area that does not shrink with more stations.

*2026-12-10.* What the station count costs, on today's tail
([oml24_station_cost.csv](../data/oml24_station_cost.csv)): opening a `.vsp3` takes roughly the cube
of its station count, 0.63 s at 11 stations, 2.1 s at 19 and 22 s at 43 with rounded rectangles.
`CompGeom` and `DegenGeom`, OpenVSP's analysis tools, do not slow with it.

*2026-12-08.* How far OpenVSP's facets miss its own surface, on which the earlier decision rested
([oml24_equivalence_today.csv](../data/oml24_equivalence_today.csv)): on the tail 1.45 mm at 17
points around, 0.22 mm at 73 and 0.0074 mm at 401.

**Decision**

Alternative 3, as recommended. The equivalence check's tolerances are in proportion to the body's
size, its largest station width or height:

- between the stations, OpenVSP's surface within 0.1 % of the size of the loft, both ways, and the
  angle between the two surfaces' normals within 3° at every point where that distance is measured;
- at the stations, the distance within 0.02 % of the size, both ways;
- volume and wetted area within 0.5 % each, `CompGeom` run at 401 points around whatever the file
  holds.

Each span the export writes gets the fewest added stations that bring it within both
between-stations limits: on today's bodies, about 9 on the tail and none on the nose. The
between-stations limits judge exported files only; on a `.vsp3` a designer drew they are reported
without a verdict. The analysis tessellation drives none of this: the definition carries the file's
own values from import to export.

**Rationale**

The project owner closed it as recommended. Inferred from the recommendation: a proportional limit
gives the same shape at another scale the same stations and verdict, and the limit on direction
holds what an aerodynamic analysis reads at no cost today.

**Caveats**

- Neither value has been tested against an aerodynamic result.
- The counts were measured on a grid that reads up to 5 % below the true largest distance, so a span
  close to the limit may need one more station. The export counts by the check's own measurement,
  which must first find the true largest distance (IP-OML-33).
- Measured only on today's tail and nose, with the stations written as OQ-DES-OML30 decided.
- [OQ-DES-OML26](#open-questions)'s decision, a station budget choosing each body's tessellation,
  no longer applies, and [OQ-DES-OML28](#open-questions), the budget's value, is superseded.
- The approximated class's tolerances (§3.5) were to be set against the same reference. The decision
  gives them a distance limit at the stations to share with OpenVSP but no curvature counterpart:
  [OQ-DES-OML58](#open-questions).

**Where it is recorded**

- The tolerances: [§6](#6-equivalence-check--6). The count: [§5](#5-export-to-openvsp--5). The
  tessellation: [§2.1](#21-what-it-holds).
- The work: IP-OML-31 (the tolerances and the direction measure), IP-OML-13 (the count), IP-OML-16
  (the verdicts) and IP-OML-30 (the tessellation carried through) in
  [the plan](../implementation/oml.md).
- The data: the files linked under Evidence.

### OQ-DES-OML25 — How the cowl's interior wall is built from the exact OML solid — RESOLVED 2026-12-10

**Problem**

Moving the cowls from the STEP blank to the exact FreeCAD OML solid (IP-OML-18) stopped the tail
shell: its interior wall was built by fitting a smoothed cubic to each plane section and offsetting
it inward with OpenCASCADE's 2-D offset (`makeOffset2D`), and on the exact blank that offset ran
away at the first station (9.7 GB in one run). The cause was the kernel, not the OML: every section
source lay within 7 × 10⁻⁸ mm of the exact section, yet `makeOffset2D` refused, or ran away on,
some curves depending on how they were represented, most within 0.75 mm of an end face and a few
mid-body. The wall itself, each layer's section eroded in its own plane, was already decided in
cowl.md §6.2; the question was only how to build it so that every shell builds at every `U` from
0.5 to 4.

*Re-posed 2026-12-08: alternative 2's premise was false. FreeCAD slices a face alone into a polyline,
which offsets at no station measured, so it is re-posed as each patch's own surface cut by the
plane. Alternatives 5 and 6 were added after measuring, and every alternative now carries its
measurements.*

*Re-posed 2026-12-08: alternative 5, sections of the exact solid's 3-D inward offset, was
withdrawn. It changes the wall's geometry, which cowl.md §6.2 has already decided, so it is not a
way of building the decided wall; its measurements are kept under Evidence. The source ladder,
alternative 6, is renumbered 5.*

*Re-posed 2026-12-08: the cause of the refusals was found (above). It showed that alternative 5
avoids the refusals but does not remove their cause. Alternative 6, which erodes each section
point by point with no offset kernel, was added with its measurements, and the recommendation was
revised to it.*

**Alternatives**

1. **Sample the exact surface, then smooth as today.** Points computed on the exact patches, the
   smoothed cubic and its offset unchanged. The smallest change, but it still ran away near both
   ends of the tail (all three retry rungs past 180 s at 0.5 mm from the forward end).
2. **Each patch's own surface cut by the plane, offset as it is.** Exact intersection curves,
   joined and offset with no smoothing. Refused least of the 2-D sources (1 of 447 tail and 16 of
   223 nose stations), quickly and without running away, but alone it cannot build the nose shell.
3. **Keep the STEP blank for the cowls.** No risk to today's cowls, but they keep the STEP blank and
   its closure repair, and today's construction is no sounder there, only luckier.
4. **The exact blank for the solid parts, the STEP blank for the shells.** A cowl and its shell
   would come from outer surfaces 0.2 % apart in volume on the tail, which the wall check would see
   as wall error.
5. **A ladder: alternative 2 first, today's construction where it is refused.** Built every shell
   tried, but both rungs hand curves to `makeOffset2D`; it worked because they were never refused at
   the same station, and its second rung keeps today's runaway.
6. **Erode each section point by point, with no offset kernel.** Points on the exact patches, each
   moved by the wall thickness along the section's in-plane normal. Eroded all 670 stations scanned
   and built every shell tried, in bounded time per station; slower erosion (about 2 minutes in a
   45-minute build at `U` = 4), and a section with a corner or curving tighter than the wall is
   refused, with no fallback.

**Recommendation**

Alternative 6, with IP-OML-26 and IP-OML-27 done first: it removes the cause of the refusals rather
than avoiding it, and deciding for it makes it the only erosion, removing today's smoothed offset and
the switch between the two.

**Evidence**

*2026-12-08.* Every section source was offset at dense stations on both cells at `U` = 1
([oml25_section_scans.csv](../data/oml25_section_scans.csv),
[oml25_section_sources.csv](../data/oml25_section_sources.csv),
[oml25_pointwise_scan.csv](../data/oml25_pointwise_scan.csv)). The 2-D sources were refused at some
stations each; alternative 6 at none, with the wall 0.59998 to 0.60008 mm in the plane and no
station slower than 1.6 s. The refusals follow representation, not shape: at the tail's first
station the slice returns one 10 mm corner arc as a degree-4 curve with 12 interior knots, which
`makeOffset2D` refuses, while the exact circle in its place offsets
([oml25_tail_shell_sections.csv](../data/oml25_tail_shell_sections.csv)). Sections through the
tail's two corner patches have no exact NURBS form at all, because the decided loft-strength blend
makes those patches' height vary across them by 22.2 mm and 26.1 mm.

![Where each source's inward offset is refused along the tail and nose cells](img/oml_offset/offset_failures.svg)

*Figure 1. Each row is one section source; a dot is a station offset, a cross one refused or
stopped. The axis is logarithmic up to 1 mm from the forward end face and linear after it.
Alternative 6 is refused at no station. The last row, the 3-D offset, is not an alternative.*

*2026-12-08.* A 3-D inward offset of the exact solid is exact and fast, but makes the wall 0.6 mm
along the surface normal, 0.6 / cos θ in the layer plane: up to 0.733 mm on the tail and 0.815 mm
on the nose, which the shells' wall check refuses. PrusaSlicer's and OrcaSlicer's source confirm
that walls are 2-D offsets of each layer's outline, so the decided wall, measured in the layer
plane, is the one a printer lays down
([oml25_inner_sections.csv](../data/oml25_inner_sections.csv)).

![The wall measured along the normal and in the section plane](img/oml_offset/wall_normal_vs_plane.svg)

*Figure 2. A wall 0.6 mm thick along the normal is 0.6 / cos θ thick in the layer plane; the
decided wall, 0.6 mm in the layer plane, is 0.6 · cos θ along the normal.*

*2026-12-08.* Whole shells on the exact blank
([oml25_shell_builds.csv](../data/oml25_shell_builds.csv)). Alternatives 5 and 6 built every
shell tried, the tail at `U` = 1, 1.5, 2 and 4 and the nose at 0.5, 1, 2 and 4, all valid single
solids with every finished wall within 0.05 mm; their volumes agree within 0.003 %. Two defects
independent of this question also stopped shells and are IP-OML-26 (`_chain` at `U` = 4) and
IP-OML-27 (the partition check measured by `Shape.Volume`, which misread a correct wall at
`U` = 1.5; [oml25_partition_check.csv](../data/oml25_partition_check.csv)).

*2026-12-09.* Alternative 6 written into `cowl_interior` (`eroded_arc_exact`, chosen by
`ErosionSource.EXACT_POINTWISE`) agrees with the measuring script within 3.4 × 10⁻⁵ mm at every
station checked, and built the nose at `U` = 1 and the tail at `U` = 1 and 4 valid, the tail at
`U` = 4 peaking at 1.84 GB against 3.6 GB in the measuring script
([oml25_shell_builds.csv](../data/oml25_shell_builds.csv), construction `alt6-prod`). Its tail at
`U` = 4 read 1,354 mm³ more than the measuring script's; the two walls are the same solid, and the
difference is the triangulated volume misreading one of them by 0.32 %
([oml25_u4_wall_compare.csv](../data/oml25_u4_wall_compare.csv)). The one section plane at `U` = 1.5
that had disagreed with its operands by 9.6 mm² was a misread of `Face.Area`; the wall matches at
all 399 planes. Measuring the partition check by tessellation costs 2 to 6 % of a build.

**Decision**

Alternative 6. Each shell's wall is built by eroding each section point by point on the exact
patches, with no 2-D offset kernel, as described in [Integration](#integration). It is the only
erosion: today's smoothed offset (`cowl_interior.eroded_arc`) and the `ErosionSource` switch are
removed, and `check_cowl_interior` moves to the exact erosion as its reference. This is the
recommendation.

**Rationale**

The user closed the question as recommended. Inferred from the recommendation: it is the only
alternative that removes the cause of the refusals, it eroded every station measured in bounded
time, and with one erosion every build and every rebuild of a saved document uses the same
construction.

**Caveats**

- There is no fallback. A section with a corner, curving tighter than the wall, or with a neck
  narrower than twice the wall is refused at that station. No cowl section has any of these today;
  a future shape that does needs its own rule.
- It has been measured on the exact blank only, so the smoothed offset is removed after the cowls
  move onto the exact blank (IP-OML-18), not before.
- Documents saved today rebuild differently once the change lands: by the change of erosion (within
  0.003 % of alternative 5's volume on the exact blank) and by the change of blank (0.2 % in volume
  on the tail).
- The partition check's tolerance is 0.2 % of the cell's body, about 20 % of the wall at `U` = 4;
  it catches a failed cut, and the wall's accuracy is left to the finished-wall check.

**Where it is recorded**

- The construction: [Integration](#integration), "The shells' wall on the exact blank".
- The implementation: `cowl_interior.eroded_arc_exact`, and IP-OML-18 and IP-OML-28 in
  [the plan](../implementation/oml.md).
- The measurements: the data files linked under Evidence, in [doc/data](../data/).

### OQ-DES-OML26 — Which analysis tessellation today's nose and tail record — RESOLVED 2026-12-10

**Problem**

Each definition records the analysis tessellation OpenVSP facets the body with: the points around
the circumference (`Tess_W`, accepted only as $8k + 1$ from 9 to 1001) and along each span. The
equivalence tolerances follow from it, and the between-stations tolerance sets how many stations
the export adds. A finer value gives tighter tolerances and a more accurate `CompGeom`, but more
added stations, and a `.vsp3` takes roughly the cube of its station count to open. Today's tail
bears the cost, since OpenVSP and FreeCAD loft its one span differently by up to 2.30 mm; the
nose differs by at most 0.117 mm and needs no added station at that tolerance or looser. Today's
nose and tail needed values before their definition files could record them.

**Alternatives**

1. **Today's committed values: 201 around the nose, 401 around the tail.** The tightest
   tolerances (0.031 mm and 0.0074 mm), but about 340 added stations on the tail and a file that
   would take hours to open.
2. **201 around both.** Tolerances of about 0.03 mm; the tail adds about 85 stations and its file
   takes minutes to open.
3. **97 around both.** Tolerances of 0.134 mm (nose) and 0.126 mm (tail), `CompGeom` 0.06 % below
   401; the nose adds no stations, the tail about 20, and the file opens in seconds.
4. **73 around both.** Tolerances of 0.24 mm and 0.22 mm, looser than the 0.117 mm the nose meets
   unaided; the tail adds about 12 stations.
5. **A station budget instead of a value.** Each body records the finest value whose export adds
   no more than a set number of stations, so the value follows the body. Computing it needs the
   export's station-adding step (IP-OML-13), and the value moves when that step's construction
   changes.

**Recommendation**

Alternative 3, as the finest value keeping both exports practical. Alternative 5 was set aside
because it could not be applied until the export's station-adding step was built.

**Evidence**

*2026-12-10.* Today's nose and tail at full size (`U` = 1), at 17, 73, 97, 201 and 401 points
around the circumference
([oml26_tessellation_choice.csv](../data/oml26_tessellation_choice.csv)). Chord sag was measured
on the bodies built from their definition files; `CompGeom` on the committed `.vsp3` with its own
points along; the tail's added stations from the span's constant of about 2.5 mm (§5, measured on
an earlier loft and to be measured again by IP-OML-13); the opening times from
[oml24_station_cost.csv](../data/oml24_station_cost.csv), measured up to 43 stations while
another process loaded the machine.

| Points around | Sag, nose | Sag, tail | `CompGeom` volume vs 401, nose / tail | Tail's added stations | Tail's `.vsp3` opens in |
| --- | --- | --- | --- | --- | --- |
| 17 | 1.46 mm | 1.45 mm | −2.2 % / −2.2 % | about 2 | under 0.1 s |
| 73 | 0.24 mm | 0.22 mm | −0.11 % / −0.11 % | about 12 | about 1 s |
| 97 | 0.134 mm | 0.126 mm | −0.06 % / −0.06 % | about 20 | about 3 s |
| 201 | 0.031 mm | 0.030 mm | −0.01 % / −0.01 % | about 85 | about 2.5 min, extrapolated |
| 401 | 0.0079 mm | 0.0074 mm | 0 / 0 | about 340 | about 2 h, extrapolated |

The sag along the body at the committed points along, from OpenVSP's own tessellation, is
0.0059 mm on the nose and 0.0024 mm on the tail. Measuring this also found that the sag recorded
on 2026-12-08 for 68 points around was computed on 68 points of the measuring script's own, while
OpenVSP had used 73; that record is corrected in OQ-DES-OML24's evidence.

*2026-12-10.* A prototype of the export's added stations, built on today's tail to make the counts
above real, is recorded in [OQ-DES-OML27](#open-questions)'s evidence. Written as the decided
rounded rectangles, no count of added stations meets any tolerance here: they depart from the
tail's sections by 0.71 to 0.81 mm at the stations themselves. Written as edit curves, by either
of OQ-DES-OML27's alternatives 2 and 3, the error falls as about 2.5 to 2.6 mm/(N + 1), which
confirms the table's counts to within a few stations: 0.125 mm with 20 added against
alternative 3's 0.126 mm, about 11 at 73 points around and about 88 at 201. The files open more
slowly than the table's estimates: alternative 3's opened in 5.4 s with 22 stations and 23.7 s
with 42, so the tail at 201 points around (about 90 stations) would take about 4 minutes to open,
extrapolated; alternative 2's opened in 33 s with 22 stations. The counts in the table therefore
hold only if OQ-DES-OML27 is decided for an edit-curve alternative.

**Decision**

Alternative 5, which differs from the recommendation. Each body's definition records, as its
points around the circumference, the finest value OpenVSP accepts ($8k + 1$) whose export adds no
more than a station budget to the body, the between-stations tolerance being that value's chord
sag. The points along each span keep the committed counts (nose spans 50, 50 and 2; tail span
100), whose sag along the body (0.0059 mm and 0.0024 mm) is below the sag around at every value
considered. What the budget is is [OQ-DES-OML28](#open-questions). The recommendation's reason
against this alternative, that the rule cannot be applied before the export's station-adding step
exists, concerns the order of implementation, not the choice: the plan computes each body's value
once that step is built (IP-OML-32).

**Rationale**

The project owner judged alternative 5 the right choice, and the recommendation's reasoning
against it to be about the implementation path rather than the choice. Inferred: a rule carries
to new bodies, ties each body's tolerance to what its own export can afford rather than to the
most expensive body, and lets the nose go as fine as its export allows.

**Caveats**

- **This decision no longer applies.** The link it rests on was reopened on 2026-12-11, and
  [OQ-DES-OML24](#open-questions) was decided on 2026-12-16 for its alternative 3: a tolerance on the
  loft, in proportion to the body, sets the added stations, and no rule computes the tessellation.
  The definition carries the file's own values instead (§2.1).
- The nose's 0.117 mm is the equivalence check's reading; a finer search finds 0.161 mm (§6).
- The budget's value was never set: [OQ-DES-OML28](#open-questions) was superseded by OQ-DES-OML24.
- The values depend on how the export writes and places its added stations, decided the same day
  ([OQ-DES-OML27](#open-questions)). A change to that construction changes the values, which must
  then be computed again.
- The nose's value is not known until it is computed: it needs no added station at 0.117 mm or
  looser, and its count below that has not been measured.
- Until the values are computed, today's definition files do not hold the tessellation, and the
  reader refuses its keys ([oml_definition.md](../schemas/oml_definition.md)).

**Where it is recorded**

- The rule is no longer in the design; [§2.1](#21-what-it-holds) records what replaced it.
- The data: [oml26_tessellation_choice.csv](../data/oml26_tessellation_choice.csv) and
  [oml24_station_cost.csv](../data/oml24_station_cost.csv); the budget's own measurements are in
  OQ-DES-OML28's evidence.
- The work: the implementation plan's IP-OML-32 (the rule), superseded on 2026-12-16, and IP-OML-30
  (recording the tessellation), which now records the file's own values.

### OQ-DES-OML27 — How the export writes, and where it places, the stations it adds where the loft's sections are not rounded rectangles — RESOLVED 2026-12-10

**Problem**

The export adds stations taken from the FreeCAD loft until OpenVSP's surface is within the
between-stations tolerance. OQ-DES-OML12 had decided they be rounded rectangles at mid-span
spacing, on measurements of a stand-in whose sections between stations were rounded rectangles.
On today's decided tail they are not: their sides curve outward, and an added station must be the
loft's section by a plane across the body. A prototype found three things. A rounded rectangle
misses that section by 0.71 to 0.81 mm, more than any tolerance under consideration. OpenVSP joins
points of equal section parameter $t$, placed on its own rounded rectangle by an undocumented
rule, so edit curves that place $t$ another way stall at 0.30 to 0.34 mm beside a definition
station. And mid-span spacing puts the longest gaps where today's loft departs most.

**Alternatives**

1. **Rounded rectangles at mid-span spacing, as decided by OQ-DES-OML12.** The simplest, but 0.71
   to 0.81 mm from the section at the added stations themselves, so no count meets any tolerance.
2. **Edit curves with $t$ by OpenVSP's rounded-rectangle rule; the definition's stations
   unchanged; even spacing.** 0.121 mm with 20 added, and the definition's section types stay in
   the file, but the file was slow to open (33 s at 22 stations) and the rule is undocumented.
3. **Edit curves throughout the span, $t$ by the loft's own parameter, the definition's own
   stations in the span written as edit curves too; even spacing.** 0.125 mm with 20 added and
   0.066 mm with 40, depending on nothing undocumented, but the import must restore the
   definition's stations.

**Recommendation**

Alternative 3: it reaches the error OQ-DES-OML26's counts assume, opens fastest (posed as 14 times
faster than alternative 2 at 22 stations; see Caveats), and depends only on the loft and on
OpenVSP's documented edit curve.

**Evidence**

*2026-12-10.* A prototype of the export, in scratch and not kept, built on today's tail at
`U` = 1 through the production builder `vsp_io.build`. Each added station lies on a plane
$x = x_k$. Its frame's four quarter points (the right side at the frame's center height, the
bottom, the left, the top) are exact points of the loft, and each side's controls toward each
neighbor reproduce the exact first and second derivatives, with respect to $x$ and scaled by the
step, of the curve its quarter point traces along the body. With no stations added, these
controls give the definition's own angles (−12.5° on the sides, −30° at the bottom, 0° at the
top). OpenVSP's surface was sampled at 12 points along each gap between stations and 128 around,
and each point's distance to the exact loft was measured in three dimensions. Rows are in
[oml13_added_station_export.csv](../data/oml13_added_station_export.csv), and the section fits
alone in [oml13_added_station_sections.csv](../data/oml13_added_station_sections.csv).

| Construction | Spacing | Added | Largest error | In the gap beside the last station | At the added stations | File opens in |
| --- | --- | --- | --- | --- | --- | --- |
| 1, rounded rectangles | mid-span | 8 | 1.15 mm | — | 0.81 mm | — |
| Edit curves, $t$ by the loft's parameter, definition stations unchanged | mid-span | 20 / 40 | 0.350 / 0.336 mm | 0.350 / 0.335 mm | 0.011 mm | — |
| the same | even | 20 | 0.337 mm | 0.337 mm | 0.011 mm | — |
| 2, $t$ by OpenVSP's rule | even | 20 | 0.121 mm | 0.117 mm | 0.019 mm | 33 s |
| 3, edit curves throughout | even | 8 / 20 / 40 | 0.311 / 0.125 / 0.066 mm | 0.311 / 0.102 / 0.047 mm | 0.011 mm | 5.4 s at 20, 23.7 s at 40 (re-measured; Caveats) |
| 3, edit curves throughout | mid-span | 20 | 0.240 mm | 0.240 mm | 0.011 mm | — |

At the tolerances in OQ-DES-OML26, alternative 3's error of about 2.6 mm/(N + 1) gives about 11
added stations at 73 points around, 20 at 97 and 88 at 201; opening the last, extrapolated from
23.7 s at 42 stations by the cube of the count, would take about 4 minutes.

Three further results. Leaving the added stations' controls to OpenVSP's continuity solve diverged
again (34 mm with 4 added), as OQ-DES-OML12 found. Edit curves that place $t$ with fixed arc ends
at 3/8 and 5/8 of each quarter, the station study's convention, also stall beside a definition
station (0.303 mm with 20 added). That is how OpenVSP's own rule was found: its rounded rectangle,
sampled at known $t$ on today's tail's last station (30 mm by 60 mm, corner radius 10 mm), ends
its arcs at $t$ = 1/3 and 5/6 of the quarter, not at fixed fractions. And the prototype's first
edit curves split a piece where the right quarter point fell just past a piece joint, which near
the tail's first station left knots within 3 × 10⁻⁶ to 2 × 10⁻⁵ of each other in $t$; OpenVSP 3.50.5
corrupted its heap in `SetEditXSecPnts` on the closest of them, with 30 and 40 added at even
spacing. Kept at least half a segment apart, the knots built at every count, and the errors at 8
and 20 added were unchanged.

**Decision**

Alternative 3, as recommended. In a span whose loft sections between stations are not rounded
rectangles, the export writes every station of the span, the stations it adds and the
definition's own two at the span's ends, as a cubic-Bézier edit curve of the loft's section by a
plane across the body. The parameter $t$ follows the loft's own parameter, and the added stations
are evenly spaced along the body. The construction is set out in §5. An import keeps these
stations as the file holds them ([OQ-DES-OML29](#open-questions)).

**Rationale**

The project owner chose it as recommended. Inferred: it meets the error the tessellation counts
assume at the lowest cost, and rests only on the loft and on OpenVSP's documented edit curve.

**Caveats**

- The posed opening times were wrong. The 2.4 s for alternative 3's 22-station file was measured on
  a build whose knots crowded together (next caveat). Rebuilt and opened alone, it took 5.4 s, so
  alternative 2 (33.1 s) is about 6 times slower to open, not 14. The 42-station file opened in
  23.7 s. The decision's other grounds are unchanged.
- An edit curve's knots must stay at least half a segment apart. OpenVSP 3.50.5 corrupted its heap
  in `SetEditXSecPnts` when two knots came within about 10⁻⁵ of each other in $t$.
- In such a span the export also replaces the definition's own stations' controls with the loft's
  derivatives along the body (the angles are the definition's; the strengths are not), so the
  import must restore the controls as well as the sections. Since 2026-12-13 it does not: it keeps
  the file's stations as they are (OQ-DES-OML29).
- **The controls part was replaced on 2026-12-11** by [OQ-DES-OML30](#open-questions)'s decision.
  With the loft's derivatives at the four sides, the surface's direction stays wrong by up to 8.9° at
  the corners at any count. The added stations now carry no controls, and OpenVSP's solve, which this
  question's evidence found diverging, converges once the definition's end stations are unset on the
  span's side too. The edit curves, the parameter $t$ and the even spacing stand.
- Measured only on today's tail, where the constant is about 2.6 mm. Building through the API is
  slow: 951 s for 42 stations.
- Spans whose sections are rounded rectangles keep OQ-DES-OML12's rule.

**Where it is recorded**

- The construction: [§5](#5-export-to-openvsp--5), "How the added stations are made".
- The data: [oml13_added_station_export.csv](../data/oml13_added_station_export.csv) and
  [oml13_added_station_sections.csv](../data/oml13_added_station_sections.csv).

### OQ-DES-OML28 — What station budget sets each body's analysis tessellation — SUPERSEDED 2026-12-16 BY OQ-DES-OML24

**Problem**

OQ-DES-OML26 decided on 2026-12-10 that each body records, as the number of points around its
sections that OpenVSP's analysis tools facet it with (`Tess_W`), the finest value whose export adds
no more than a station budget $B$, the equivalence check's distance tolerances being that value's
chord sag. $B$ was not set. A larger budget gave finer analysis and tighter tolerances, a smaller one
files that open and build quickly, and today's tail decided the trade.

*Re-posed 2026-12-11: the problem notes that the decision it rests on, OQ-DES-OML24, was reopened.
Every alternative now posed there lets a tolerance on the loft set the added stations, and has no
rule compute the number of points around; any of them makes this question moot. The nose's 0.117 mm
above is also the check's coarse reading; a finer search finds 0.161 mm. The station counts and
build times here are for the controls OQ-DES-OML30 replaced, and are now too high.*

**Alternatives**

1. **$B$ = 12.** The tail records 73 points around, a tolerance of 0.222 mm; a file that opens in
   about 1.4 s, but the coarsest analysis and a tolerance looser than the nose meets unaided.
2. **$B$ = 20.** 97 points around, 0.126 mm; the file opens in 5.4 s and builds in 35 to 95 s.
3. **$B$ = 40.** 129 points around, 0.071 mm; the file opens in 23.7 s but took 951 s to build.
4. **$B$ = 90.** 201 points around, 0.030 mm; about 4 minutes to open and 3 hours to build,
   extrapolated.

**Recommendation**

Alternative 2: practical to build and open, with a tolerance at the 0.117 mm the two lofts already
met on the nose.

**Evidence**

*2026-12-10.* The tail's error with $N$ stations added is from the export prototype in
OQ-DES-OML27's evidence ([oml13_added_station_export.csv](../data/oml13_added_station_export.csv)).
The chord sag and `CompGeom` at 81, 105, 129 and 137 points around were measured by the methods
of [oml26_tessellation_choice.csv](../data/oml26_tessellation_choice.csv), which holds 17, 73, 97,
201 and 401; the new rows are in [oml28_station_budget.csv](../data/oml28_station_budget.csv).
Opening times are of the files opened alone, three times each (spread under 2 %); build times
varied about twofold between runs.

| Budget | Tail's points around | Tail's tolerance (sag) | Tail's error with $B$ added | `CompGeom` volume vs 401, tail | File opens in | Export builds in |
| --- | --- | --- | --- | --- | --- | --- |
| 12 | 73 | 0.222 mm | about 0.20 mm, interpolated | −0.11 % | about 1.4 s, extrapolated | — |
| 20 | 97 | 0.126 mm | 0.125 mm | −0.06 % | 5.4 s | 35 to 95 s |
| 40 | 129 | 0.071 mm | 0.066 mm | −0.03 % | 23.7 s | 951 s |
| 90 | 201 | 0.030 mm | about 0.029 mm, extrapolated | −0.01 % | about 4 min, extrapolated | about 3 h, extrapolated |

The nose's sag at the same values is 0.192, 0.114, 0.076 and 0.067 mm at 81, 105, 129 and 137
points around, and its `CompGeom` changes match the tail's to within 0.01 %.

**Superseded by**

[OQ-DES-OML24](#open-questions), decided 2026-12-16 for its alternative 3: a tolerance on the loft's
fit, 0.1 % of the body's size and 3°, sets the stations the export adds, and no rule computes the
points around, so a budget has nothing left to choose. The project owner added that the facet counts
are not the export's to set in any case: an analyst using OpenVSP adjusts the facet distributions and
counts as part of that workflow, so they never come directly from these export tools. The definition
carries the file's own values from import to export (§2.1).

**Caveats**

Until IP-OML-30 is built, the definition holds no tessellation, and the export leaves OpenVSP's
defaults (17 points around).

### OQ-DES-OML29 — How an import brings back an exported file that was edited in OpenVSP — RESOLVED 2026-12-13

**Problem**

A designer may export a body, edit it in OpenVSP and import the edited file (UC-OML-7). Where the
loft's sections between two stations are not rounded rectangles, as on today's tail, the export
writes every station of the span as an edit curve (OpenVSP's free-form cross-section), adds
stations of its own between them (8 on the tail), and leaves the controls facing the span blank,
so the file alone does not give back the definition's own stations. Measured on the tail, an edit
in OpenVSP stays local because the added stations hold the body around it, while the same edit
carried into the definition alone spreads over the whole span: 2.51 mm and 17.8° from what the
designer saw, no closer than ignoring the edit (2.27 mm).

*Re-posed 2026-12-11: OQ-DES-OML30 decided that such stations go out with no controls on the side
facing the span, where the export had been going to write rescaled ones. The controls are now absent
rather than altered, which changes what alternative 2 can return.*

*Re-posed 2026-12-11: the loft is to accept blank controls (§3.3), so a station imported without its
controls builds a different shape instead of being refused.*

*Re-posed 2026-12-12: rewritten in plainer terms at the project owner's request. The alternatives and
the recommendation are unchanged.*

*Re-posed 2026-12-12: widened from restoring the definition's own stations to importing a file the
designer edited, which the project owner named as the use case: an unedited file has no reason to
be imported. Refusing an edited station, the earlier recommendation, defeats that use, and is
withdrawn as an alternative. Keeping an edited station with blank controls is folded into
alternative 2, which restores the controls from the saved copy instead, since the copy holds them.
A separate side file in place of the saved copy is not posed again, for the reasons OQ-DES-OML16
rejected it. Edits to added stations are now covered too.*

*Re-posed 2026-12-13: alternative 4 was added by the project owner on deciding. Alternatives 1 to 3
all assumed that the export saves a copy of each of the definition's stations, as an attribute on
its cross-section, for the import to restore from.*

**Alternatives**

1. **Keep an edited span as OpenVSP has it.** Spans with no edit are restored from the saved
   copies; in a span where anything changed, every station is kept as the file has it. It brought
   the edit back, within 0.80 mm and 13.8° with rounded rectangles standing in for the kept edit
   curves, most of it the stand-ins, but an edited span became 10 edit-curve stations in place of
   2 rounded rectangles. It needs the FreeCAD loft to loft edit curves.
2. **Restore every station, and take the edited station's changes into the definition.** The
   definition stays small and in its own terms, but the edit spreads over the span: 2.51 mm and
   17.8° after widening the front station, 2.12 mm and 20.5° after widening an added one.
3. **As 2, and also keep the added stations nearest the edit.** Closer in distance (0.78 to
   0.96 mm), but the unevenly spaced stations bent the surface by up to 69°, and 85° to 89° after
   widening the front station.
4. **The file is authoritative.** The import builds the definition from the file alone, every
   station as the file has it, the added ones included, whether or not anything was edited.
   Nothing is saved for the import, and nothing is compared with an earlier definition. One rule
   for every file, but an exported span always comes back in the export's terms. On an edited
   span it builds the same stations as alternative 1, so its measurements are alternative 1's.

**Recommendation**

Alternative 1: of the three then posed, the only one that brought the edit back as the designer saw
it, while untouched spans came back in the definition's own terms.

**Evidence**

*2026-12-10.* On the 22-station tail export of OQ-DES-OML27's prototype, written with every
station of its span as an edit curve. A string attribute holding a station's text in the
definition file's format, including quotes, `&` and angle brackets, was put on each end station's
cross-section; after a save and reload it read back exactly. The edit points read back from the
file matched the export's own, rebuilt from the definition, to within 1.7 × 10⁻¹³ m, which is
what lets the import tell an edited station from an untouched one. The recovery figures
in the Problem were measured on the same file. That OpenVSP keeps an attribute on the same
cross-section through stations inserted around it, and copies it with a copied station, was
measured for OQ-DES-OML16.

*2026-12-12.* Importing an edited file, on today's tail
([oml29_edited_import.csv](../data/oml29_edited_import.csv)). The export was the decided one, with
8 stations added. The file was then edited in one of two ways: the front station widened 5%, or the
middle added station widened 5%. Each candidate import was built as an exact FreeCAD loft, its blank
controls found by the whole-section solve with every span one unit, and compared with OpenVSP's
surface of the edited file at 8 points along each of its 9 gaps and 96 around. The FreeCAD loft
cannot yet loft an edit-curve station, so a kept section was written as a fitted rounded rectangle.

| Import | Front station widened | Added station widened |
| --- | --- | --- |
| No edit: every station restored, added stations dropped | 0.105 mm, 2.2° (unedited file) | — |
| Edit ignored: every station restored | 2.27 mm, 17.8° | 1.67 mm, 13.1° |
| Alternative 2 | 2.51 mm, 17.8° | 2.12 mm, 20.5° |
| Alternative 3, one kept on each side | 4.24 mm, 86.9° | 0.90 mm, 68.7° |
| Alternative 3, two kept on each side | 4.19 mm, 88.7° | 0.96 mm, 20.5° |
| Alternative 3, three kept on each side | 1.92 mm, 85.1° | 0.78 mm, 16.1° |
| Alternative 1 | not run | 0.80 mm, 13.8° |

Each cell gives the largest distance and the largest angle between the surfaces' normals. The first
row is the export's own error, the same as OQ-DES-OML30 recorded. For alternative 1 most of the
distance is the rounded rectangles standing in for the edit curves: the fitted one misses the middle
added station's section by 0.633 mm before it is widened. Building each imported definition in
OpenVSP instead of FreeCAD was tried and set aside: OpenVSP's own loft of the unedited two-station
definition is already 2.27 mm and 22° from the exported file, which is the bulge the added stations
exist to remove, so it measures OpenVSP's loft rather than the import.

**Decision**

Alternative 4, which the project owner added on deciding, in place of the recommended alternative
1. An imported `.vsp3` is authoritative. The import writes a fresh definition file from the file
and the mirror planes given with it alone, holding every station of the file as the file holds it.
It makes no reference to any earlier definition: the export saves no copy of the definition's
stations, and the import does not compare the file with what the export would have written.

**Rationale**

The project owner found it confusing for an edit in OpenVSP to decide which holds authority, the
earlier definition for untouched spans and the file for edited ones. A file that was not edited in
OpenVSP has no reason to be imported (stated 2026-12-12), so restoring untouched spans exactly
buys nothing. Inferred: one rule for every file is simpler to state, build and test, and needs no
saved copy and no detection of edits.

**Caveats**

- An exported span comes back in the export's terms. On today's tail that is 10 edit-curve
  stations with blank controls and C2 where the definition had 2 rounded rectangles; the
  designer's rounded rectangles and the controls facing the span are gone. Today's nose, whose
  stations the export writes as edit curves with none added, comes back as 4 edit-curve stations.
  Stations added in a rounded-rectangle span come back as rounded rectangles with their controls
  set (§5).
- The FreeCAD loft refuses any span that touches an edit curve (§3.3): OQ-DES-OML15 left those
  pieces undecided until a shape needed them. An import of an exported tail or nose now produces
  such spans, so building one waited on that decision, filed as OQ-DES-OML34 and OQ-DES-OML35
  on 2026-12-13 and decided on 2026-12-16 and 2026-12-15 (IP-OML-35). The exported
  curves have no straight half sides, which the loft's pieces assume.
- Accuracy was measured only with rounded rectangles standing in for the edit curves: 0.80 mm and
  13.8° after widening an added station, most of it the stand-ins (Evidence). The front-station
  edit was not run this way.
- How many stations a second export of an imported definition adds has not been measured.
- OQ-DES-OML16's mark is moot, since the import no longer drops marked stations, and the export
  no longer writes it ([OQ-DES-OML16](#open-questions), superseded).

**Where it is recorded**

- The import's rule: [§4](#4-import-from-openvsp--4).
- The export, which no longer marks or saves anything for the import:
  [§5](#5-export-to-openvsp--5).
- The use case: UC-OML-7, in the use-case table.
- The test: Test Strategy, `test_oml_import_keeps_every_station`.
- The measurements: Evidence above, and
  [oml29_edited_import.csv](../data/oml29_edited_import.csv).

---

### OQ-DES-OML30 — What lengthwise controls the export's edit-curve stations carry — RESOLVED 2026-12-11

**Problem**

OQ-DES-OML27 had decided that every station of an edit-curve span carry the loft's exact angle,
strength and curvature at its four sides. OpenVSP spreads those four values around the section by its
own rule, so at the corners the surface passed through every station in the wrong direction, by up to
8.9° on today's tail and 24° on today's nose. Adding stations brought the ripples closer together
without making them shallower, so the distance to the loft fell only as 1/N and the direction not at
all. Leaving the controls to OpenVSP had been set aside because its solve had diverged; measured
again, it diverges only when the stations at the ends of the run keep set controls.

*Re-posed 2026-12-11: widened from the tail to both bodies, with alternatives 1, 2 and 4 measured
on the nose, and placed ahead of OQ-DES-OML24 as the project owner directed.*

**Alternatives**

1. **The loft's values at the four sides, as OQ-DES-OML27 decided.** Each station's controls come
   from the loft alone, but the ripples stay at any count, and on the nose adding stations is worse
   than adding none. About 13 added stations for 0.2 mm on the tail.
2. **Straight joins.** No controls and C0 continuity. Nothing is solved, so nothing can diverge, and
   both errors fall with each station (0.074 mm and 3.1° with 20 added to the tail), but the surface
   has a crease at every station, whose effect on OpenVSP's analysis tools has not been measured.
3. **Free controls, continuous direction (C1).** OpenVSP solves for the controls, the ends of the
   span free. No creases, but worse than alternative 4 at both counts measured (0.070 mm and 3.3°
   with 20).
4. **Free controls, continuous direction and curvature (C2).** As alternative 3 with C2. The closest
   at every count on both bodies (0.105 mm and 2.2° with 8 added to the tail, 0.016 mm and 1.1° with
   20), without creases. It depends on OpenVSP's solve, which fails badly if an end carries set
   controls.

**Recommendation**

Alternative 4: about half the stations of alternatives 1 and 2 for the same distance, with a direction
error that falls with each station, so it removes the ripples' cause.

**Evidence**

*2026-12-11.* Today's tail at full size, every station an evenly spaced edit curve, built through
the production builder `vsp_io.build` in OpenVSP 3.50.5 and compared with the exact loft at 8 points
along each gap and 96 around ([oml24_loft_fit.csv](../data/oml24_loft_fit.csv)). Each cell is the
largest distance and the largest angle between the surfaces' normals.

| Stations added | 1, set | 2, straight | 3, free C1 | 4, free C2 |
| --- | --- | --- | --- | --- |
| 4 | 0.664 mm, 9.0° | 1.179 mm, 10.9° | — | 0.347 mm, 4.3° |
| 6 | — | — | — | 0.176 mm, 2.8° |
| 8 | 0.297 mm, 8.9° | 0.340 mm, 6.6° | 0.425 mm, 8.7° | 0.105 mm, 2.2° |
| 12 | 0.194 mm, 8.9° | 0.189 mm, 5.0° | — | 0.047 mm, 1.9° |
| 16 | 0.149 mm, 8.9° | 0.115 mm, 3.8° | — | 0.027 mm, 1.4° |
| 20 | 0.122 mm, 8.9° | 0.074 mm, 3.1° | 0.070 mm, 3.3° | 0.016 mm, 1.1° |

With alternative 1 the direction error is largest at the stations themselves, at the bottom corners,
and was confirmed from differences between neighboring points of OpenVSP's surface as well as from
the normals it reports.

Alternative 4 was built at 2, 3, 4, 6, 8, 10, 12, 16 and 20 added stations, and the distance fell at
every step. With the two end stations' controls set instead of free, the same solve was 15.7 mm off
with 4 added and 704 mm with 8. The earlier divergences were not all rerun: the 34 mm recorded for
OQ-DES-OML27 had set ends, and those of OQ-DES-OML12 were on other bodies.

*2026-12-11.* Today's nose, with stations added between its circle and its first rounded square, the
other two spans keeping the definition's controls
([oml30_nose_controls.csv](../data/oml30_nose_controls.csv)). Each cell is as above, for that span.

| Stations added | Own stations, definition's controls | 1, set | 2, straight | 4, free C2 |
| --- | --- | --- | --- | --- |
| 0, exported as today | 0.147 mm, 1.8° (0.161 mm on a finer grid) | — | — | — |
| 0, every station an edit curve | 0.020 mm, 0.33° | — | — | — |
| 4 | — | 0.756 mm, 24.5° | 0.346 mm, 9.1° | 0.265 mm, 7.4° |
| 8 | — | 0.382 mm, 24.3° | 0.187 mm, 6.6° | 0.075 mm, 2.8° |
| 12 | — | — | 0.103 mm, 4.7° | 0.025 mm, 1.7° |

The stations at the ends of that span were free on the side facing it and kept the definition's
controls on the other side. The neighboring spans stayed within 0.002 mm and 0.07° at every count.
Rounded rectangles do not serve for the added stations here either: the best one misses the loft's
section by 1.5 mm. With only the two stations bounding the span written as edit curves, the span is
as close as with all four, and the flat-sided span after it is within 0.028 mm and 0.8° rather than
0.002 mm and 0.07°.

**Decision**

Alternative 4, as recommended. Where the export adds stations to an edit-curve span, the added
stations go out with every control unset and continuity C2. The definition's own two stations at the
span's ends go out with continuity C0 and no controls on the side facing the span, and keep the
definition's controls on the other. Where no station is added, the definition's controls are kept.
This replaces the controls part of OQ-DES-OML27; its edit curves, parameter $t$ and even spacing
stand.

**Rationale**

The project owner chose it as recommended, having directed that the ripples be dealt with before any
tolerance was set. Inferred: it removes their cause instead of bounding their size, and needs the
fewest stations.

**Caveats**

- The solve diverges if either end of the run sets both a direction and a curvature, as the
  definition's end stations do (the exact condition was measured 2026-12-11, after the decision;
  §2.4). The export must unset both ends, and
  the equivalence check must judge every exported file, since nothing in OpenVSP reports the failure.
- With the ends free, the surface leaves the definition's own stations in the direction the solve
  gives: within 2.8° of the loft's with 6 stations added to the tail, and 1.1° with 20.
- Two neighboring spans that both have added stations would each be solved alone, so the surface
  could have a slight crease at the station between them. Neither of today's bodies has that, and it
  has not been measured.
- The exported stations no longer hold the definition's controls on the side facing the span, so an
  import of the file does not return them; it keeps the file's stations as they are
  ([OQ-DES-OML29](#open-questions)).
- Even spacing was chosen with the controls set and has not been compared again with them unset.
- Measured in OpenVSP 3.50.5 only.

**Where it is recorded**

- The construction: [§5](#5-export-to-openvsp--5), "How the added stations are made"; when the solve
  diverges: [§2.4](#24-how-openvsp-evaluates-the-definition).
- The data: [oml24_loft_fit.csv](../data/oml24_loft_fit.csv) (the tail) and
  [oml30_nose_controls.csv](../data/oml30_nose_controls.csv) (the nose).
- The work: the implementation plan's IP-OML-13.

### OQ-DES-OML31 — How the FreeCAD loft finds the direction and curvature a station leaves blank — RESOLVED 2026-12-16

**Problem**

The FreeCAD loft (this project's own code, which computes the surface as exact patches) refused a
station whose controls are blank, though the project owner decided on 2026-12-11 that it must build
any mix of set and blank controls. A blank value depends on its whole run, the stations between two
where the continuity leaves nothing to work out, and the lengthwise curve through them was decided
by OQ-DES-OML56 (least jerk, then least bending). What remained was where around the section the
solve is done: a station's controls are written at four sides, but the surface needs a direction at
every point, corners included.

*Re-posed 2026-12-15: which curve is taken where the conditions leave a choice is referred to
OQ-DES-OML56. Alternative 1's claim to match OpenVSP wherever OpenVSP's solve is sound was found
false for most settings, and OpenVSP's procedure, alternative 3's prerequisite, is now known.*

*Re-posed 2026-12-15: OQ-DES-OML56 decided the lengthwise curve, least jerk then least bending, and
every measurement was repeated with it. Alternative 3, OpenVSP's own procedure, is removed: it is
the lengthwise rule OQ-DES-OML56 rejected. The question is narrowed to where around the section the
solve is done.*

*Re-posed 2026-12-15: the conflict with §3.4 item 7 is stated, and referred to OQ-DES-OML42.*

*Re-posed 2026-12-16: OQ-DES-OML42 resolved it by restating item 7 to the run; the alternatives and
the recommendation are unchanged.*

**Alternatives**

1. **Solve for every point of the section, over the whole run at once.** Each blank direction and
   curvature a fixed weighted sum of the run's own sections plus its set controls. Exact, with
   corners that follow the sections (0.016 mm and 0.9° from a smooth body with 16 blank stations),
   and OpenVSP's surface where every control is set or every station is C0; but a run must share one
   layout, a run of very different sections can exceed FreeCAD's degree limit of 25 and be refused,
   and one station's change reaches the whole run.
2. **Solve at the middle of each side, and spread across the corners.** Each span built from its own
   two stations, within the degree limit, with solved values a designer could read as controls; but
   the corners do not follow the sections, and the direction stays 7° to 10° off however many
   stations are added.

**Recommendation**

Alternative 1: the only one whose corners follow the sections; its costs are a shared layout per run
and a degree limit that refuses only runs of very different sections.

**Evidence**

*2026-12-15.* Re-measured with the decided lengthwise rule; the first measurements, on 2026-12-11,
used the prototype's earlier rule. All data:
[oml31_blank_controls.csv](../data/oml31_blank_controls.csv).

Accuracy. Evenly spaced rounded rectangles were taken from two smooth bodies 100 mm long and lofted
with every control blank and C2; the result was compared with the body they came from. One body is
shaped like today's tail; on the other the width, height, center and corner radius all vary. Each
cell is the largest distance and the largest angle between the surfaces' normals.

| Body | Stations between the ends | 1, whole section | 2, four sides |
| --- | --- | --- | --- |
| Like the tail | 2 | 0.688 mm, 9.0° | 1.181 mm, 19.2° |
| | 4 | 0.362 mm, 6.5° | 0.706 mm, 12.6° |
| | 8 | 0.090 mm, 2.7° | 0.352 mm, 10.1° |
| | 16 | 0.016 mm, 0.9° | 0.181 mm, 10.1° |
| Everything varies | 2 | 0.172 mm, 1.5° | 0.597 mm, 8.0° |
| | 4 | 0.032 mm, 0.5° | 0.377 mm, 6.7° |
| | 8 | 0.005 mm, 0.2° | 0.211 mm, 6.9° |
| | 16 | 0.0008 mm, 0.05° | 0.112 mm, 7.0° |

![the top right corner of a section between stations, solved two ways](img/oml_blank/corner.svg)

The figure is the top right corner of the tail-like body with 2 stations between its ends, cut at
x = 77.5 mm, where alternative 2's corner is furthest off (1.20 mm, against 0.46 mm for
alternative 1).

Agreement with OpenVSP 3.50.5. On five circles 20 mm apart, alternative 1 gives OpenVSP's curve to
2 × 10⁻⁸ mm where every station is C0 and blank, and where every control is set. With blank C2
stations inside it is 0.30 mm to 0.45 mm away, whether the ends are blank or set a direction or a
curvature; with blank C1 stations, 2.38 mm. Where the middle station sets a direction, or both
values, and the rest are blank, it is 13.0 mm and 12.0 mm away, OpenVSP's rule there passing values
one way (OQ-DES-OML56). On a tail-shaped body with 3 blank stations and blank ends the surfaces
agree within 0.166 mm and 3.8°, and on today's nose with its second or third station blank within
0.847 mm and 0.724 mm; OpenVSP's approximation of each section is part of that. With the ends set as
today's tail sets them they differ by 1.74 mm and 48°, OpenVSP's solve being in its diverging case.

Buildable in FreeCAD. A prototype of alternative 1, in which the production loft's patches take
their derivatives from the solve, was built as closed solids in FreeCAD 1.1.3. Every one below is
valid, with no crease above 2 × 10⁻⁶ degrees along a joint or at a blank station that is C1 or C2.

| Body | Degree around the body |
| --- | --- |
| Today's tail with 2 blank stations added, its ends as defined: C2, C1, or C0 (which creases by 11.5°, as C0 allows) | 9 |
| The same with every control blank | 6 |
| The same with one side's direction set, or left and right set and top and bottom blank | 9 |
| Today's nose with its second, third, or second and third stations blank, so that the run includes a circle | 15 |
| Four spiral-corner stations of one proportion, all blank; or with the ends set | 13; 18 |
| One spiral-corner station among plain ones | 22 |
| A run starting at a blank point; with a circle next to it | 6; 17 |

The lengthwise rule does not change the degree around the body. With no blank control the prototype
reproduces today's nose and tail to 6 × 10⁻¹⁴ mm, as before: with every control set
nothing is left to choose. Alternative 2 was not
built as a solid; it uses today's construction unchanged.

**Decision**

Alternative 1, as recommended. The loft finds every blank direction and curvature for every point of
the section by solving each run and side whole: each is a fixed weighted sum of the run's own
station sections plus its set controls, the weights found once per run and side by the decided
lengthwise rule. Where a station sets some sides and not others, the run is solved with each side's
settings and the results blended across the corner between them by the rule for set controls. A run
shares one layout of pieces and parameter speeds, and a run whose patches would exceed FreeCAD's
degree limit is refused, naming the span. The construction is in §3.3.

**Rationale**

The project owner chose the recommendation. Inferred from it: the corners follow the sections, so
the surface approaches the smooth body as stations are added, and the result is exact.

**Caveats**

- A run of sections that differ much in kind can exceed degree 25 and is refused: four spiral-corner
  stations of different proportions need degree 67.
- One station's change moves the whole run, by about 0.43 per span away from it.
- A blank C1 station takes a step in curvature, since the least-jerk curve leaves the curvature on
  each side free.
- How unequal spans share the lengthwise parameter ([OQ-DES-OML32](#open-questions)) and what a
  curvature without a direction means ([OQ-DES-OML33](#open-questions)) were decided the same day, and so were the layout of a run through free-form stations
  ([OQ-DES-OML34](#open-questions), OpenVSP's $t$) and a blank station between a free-form span
  and an ordinary one ([OQ-DES-OML37](#open-questions), solved at its side midpoints and set).

**Where it is recorded**

- The construction: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps),
  "How blank controls are found".
- The work: IP-OML-34 in [the plan](../implementation/oml.md).
- The data: [oml31_blank_controls.csv](../data/oml31_blank_controls.csv).

### OQ-DES-OML32 — How the lengthwise parameter is shared between spans of unequal length where controls are blank — RESOLVED 2026-12-16

**Problem**

Where a station's controls are blank, the loft finds them so that direction and curvature run
smoothly through it, which needs a measure of how long each span is. OpenVSP counts every span as one
unit whatever its length; next to a short span a long one makes the surface overshoot, and from about
twice the neighbor's length it runs backward along the body and folds, which is not a solid. On
today's nose it folded whenever a station was blank. The rule matters only next to a blank control.

![the same five stations lofted with equal spans and with spans by distance](img/oml_blank/spacing.svg)

*Re-posed 2026-12-15: every measurement repeated with the lengthwise rule OQ-DES-OML56 decided.
Equal spans now fold from a span twice its neighbor, and on today's nose whenever a station is blank;
alternative 1's benefit of keeping an authored model's shape is gone, since the decided rule already
departs from OpenVSP; the recommendation moves to alternative 2.*

**Alternatives**

1. **Every span one unit, as OpenVSP.** Closest to OpenVSP on uneven stations (0.85 mm on today's
   nose with its second station blank), but distorts them, folds from a span twice its neighbor and
   on today's nose whenever a station is blank, so stations must be spaced evenly.
2. **By distance**, the measure the station's length scale already uses (§2.4, step 4). Never ran
   backward in any case measured and follows a smooth body within 0.9 mm and 5.1° at every ratio, but
   departs further from OpenVSP on uneven stations (3.7 mm on the same nose case) and bulges behind a
   blunt tip that sets its controls (52.3 mm half width against 50 mm).
3. **By the square root of distance.** Less bulge, but still up to 79° off and folding in one nose
   case.
4. **Recorded in the definition, equal spans or by distance.** Keeps imports near OpenVSP, but two
   rules to build, and imports with uneven blank stations fold and are refused under equal spans.

**Recommendation**

Alternative 2: the only rule that never ran backward, and it follows a smooth body within 0.9 mm and
5° where equal spans are off by up to 6.4 mm and 90°; equal spans' closeness to OpenVSP is a few
millimeters in a departure the decided lengthwise rule already makes.

**Evidence**

*2026-12-15.* Re-measured with the decided lengthwise rule; the first measurements, on 2026-12-11,
used the prototype's earlier rule, under which equal spans folded only from about 3 times. All data:
[oml32_lengthwise_spacing.csv](../data/oml32_lengthwise_spacing.csv).

Accuracy. Rounded rectangles were taken from the two smooth bodies of OQ-DES-OML31, with 4 spans
alternately short and long, every control blank and C2 (the data file also has 8 spans). Each cell is
the largest distance from the body and the largest angle between normals.

| Body | Long span over short | 1, equal | 2, distance | 3, square root |
| --- | --- | --- | --- | --- |
| Like the tail | 1 | 0.635 mm, 9.6° | 0.147 mm, 3.5° | 0.360 mm, 6.3° |
| | 1.25 | 1.702 mm, 28.6° | 0.191 mm, 4.2° | 0.811 mm, 12.9° |
| | 2 | 3.725 mm, folds | 0.357 mm, 4.9° | 1.624 mm, 30.0° |
| | 4 | 5.580 mm, folds | 0.682 mm, 4.3° | 3.500 mm, 61.7° |
| | 9 | 6.441 mm, folds | 0.885 mm, 4.2° | 4.981 mm, folds |
| Everything varies | 1 | 0.058 mm, 0.8° | 0.062 mm, 0.8° | 0.060 mm, 0.8° |
| | 1.25 | 0.389 mm, 5.1° | 0.049 mm, 0.7° | 0.205 mm, 2.4° |
| | 2 | 1.216 mm, folds | 0.051 mm, 0.6° | 0.770 mm, 7.3° |
| | 4 | 2.254 mm, folds | 0.068 mm, 0.7° | 1.706 mm, 27.7° |
| | 9 | 3.063 mm, folds | 0.080 mm, 0.8° | 2.665 mm, folds |

The length of a span includes its change of size, so alternatives 2 and 3 differ from 1 on the tail-like
body even where the stations are evenly spaced.

Today's nose, whose stations are at 0, 6, 50 and 100 mm, with different controls blanked. There is no
reference shape, so the measures are whether the surface runs backward and its largest half width,
the stations' own being 50 mm.

| Blank | 1, equal | 2, distance | 3, square root |
| --- | --- | --- | --- |
| Second station | folds slightly | 52.3 mm | 50.0 mm |
| Second and third | folds slightly | 55.2 mm | 50.8 mm |
| Every station | folds | 51.8 mm | folds |
| The tip's curvature, and the second station | folds slightly | 51.5 mm | 50.0 mm |
| The tip's curvature, and the second and third | folds slightly | 53.9 mm | 50.9 mm |

"Folds slightly" is a backward run of 1 % to 12 % of the span's mean rate; with every station blank it
is 3 times that rate under equal spans and 0.43 times under the square root.

Against OpenVSP 3.50.5's own surface of the same definition.

| Body | Ours with equal spans | Ours by distance |
| --- | --- | --- |
| Tail-shaped, 3 blank stations evenly spaced, ends blank | 0.166 mm, 3.8° | 0.148 mm, 3.2° |
| The same with spans of 10, 40, 10 and 40 mm | 0.872 mm, 87.8° | 4.204 mm, 85.7° |
| Today's nose, second station blank | 0.847 mm, 4.8° | 3.712 mm, 16.4° |
| Today's nose, third station blank | 0.724 mm, 3.1° | 1.405 mm, 5.6° |

On the uneven body neither rule's normals stay near OpenVSP's: 99 % of the points are within 63.5°
with equal spans and 81.6° by distance.

**Decision**

Alternative 2, as recommended. Where a control is blank, each span of the run counts by its length:
the move of the section's center combined with the larger change in half width or half height, the
measure the station's length scale uses (§2.4, step 4). A span whose surface runs backward along the
body is refused, naming it. Where a station sets its controls, both its sides use them as written.

**Rationale**

The project owner chose the recommendation. Inferred from it: the distance rule never folded, and the
equal-span rule would refuse today's nose with a single blank station.

**Caveats**

- An uneven model with blank controls departs further from OpenVSP's surface than under equal
  spans: 4.2 mm on a tail-shaped body with spans of 1 to 4. The equivalence check reports it as
  OpenVSP's departure (§2.2).
- Behind a blunt tip that sets both its controls the surface bulges beyond the stations: 52.3 mm of
  half width where they have 50 mm on today's nose with its second station blank.

**Where it is recorded**

- The rule: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "How blank
  controls are found".
- The work: IP-OML-34 in [the plan](../implementation/oml.md).
- The data: [oml32_lengthwise_spacing.csv](../data/oml32_lengthwise_spacing.csv).

### OQ-DES-OML33 — What a curvature means on a side whose direction is blank — RESOLVED 2026-12-16

**Problem**

A side may set a curvature $K$ and leave its direction θ blank, but the bend is applied square to the
direction, $\mathbf{E} = \ell K\,(\cos\theta\,\hat{\mathbf{n}} - \sin\theta\,\hat{\mathbf{x}})$, so with θ
blank it is incomplete. OpenVSP uses whatever number is stored in the blank angle's field and
overwrites it after each build, so the same definition has no one surface there (0.187 mm apart after
a save and reopen). Using the direction the loft finds would make the solve nonlinear and the
surface inexact.

*Re-posed 2026-12-15: refusing the combination is removed from the alternatives, since every mix of
set and blank controls must be built (decided 2026-12-11); and the comparisons with OpenVSP were
repeated with the lengthwise rule OQ-DES-OML56 decided, under which no meaning reproduces OpenVSP's
surface, since the lengthwise curve itself differs.*

**Alternatives**

1. **The bend is along the section's outward normal**: θ is 0 in the formula, so
   $\mathbf{E} = \ell K\,\hat{\mathbf{n}}$. Simple and exact, every combination builds; where the
   surface leaves steeply the bend also speeds or slows the line along itself.
2. **A separate reference angle in the definition**, taken from OpenVSP's stored number on import.
   OpenVSP's meaning of $\mathbf{E}$, but a key few would understand holding a number OpenVSP replaces
   at every build, and within 0.04 mm of alternative 1 under the decided lengthwise curve.

**Recommendation**

Alternative 1: one surface per definition with no extra key; alternative 2's closeness to OpenVSP is
at most 0.04 mm. Either way the export should write such a side with the found direction set, since
OpenVSP cannot hold the combination steadily.

**Evidence**

*2026-12-11.* Five circles of 60, 80, 85, 70 and 72 mm diameter, 20 mm apart, C2, in OpenVSP 3.50.5
([oml33_curvature_alone.csv](../data/oml33_curvature_alone.csv)). With the stored angle written as 0°,
30° or 45° before the build, the formula above with that θ gives OpenVSP's curve to 3 × 10⁻⁸ mm, and
alternative 1 differs by 0, 0.11 mm and 0.15 mm. The changes on rebuilding are in the Problem; with a
direction set in place of the curvature, the same steps changed nothing. The curve that matched was
the prototype's, whose lengthwise rule in this setting is OpenVSP's own, so the match identifies
OpenVSP's meaning of $\mathbf{E}$.

*2026-12-15.* The same five circles and stored angles, with the lengthwise curve the loft now takes
(OQ-DES-OML56): OpenVSP's surface against alternative 1 ($\theta$ = 0) and alternative 2
($\theta$ = the stored angle).

| Stored angle | 1 | 2 |
| --- | --- | --- |
| 0° | 0.244 mm | 0.244 mm |
| 30° | 0.269 mm | 0.250 mm |
| 45° | 0.298 mm | 0.256 mm |

**Decision**

Alternative 1, as recommended. On a side that sets a curvature and leaves its direction blank, the
bend is along the section's outward normal: $\mathbf{E} = \ell K\,\hat{\mathbf{n}}$. The export
writes such a side with the direction the loft finds set, so that OpenVSP holds it steadily.

**Rationale**

The project owner chose the recommendation. Inferred from it: each definition has one surface, with
no key holding a number OpenVSP overwrites.

**Caveats**

- Where the surface leaves at a steep angle the bend is not square to it.
- After the export writes the found direction, a re-import holds that direction as set, not blank:
  the file is authoritative (§4).

**Where it is recorded**

- The meaning: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "How
  blank controls are found"; the field: [oml_definition.md](../schemas/oml_definition.md).
- The work: IP-OML-34 (the loft) and IP-OML-61 (the export) in [the plan](../implementation/oml.md).
- The data: [oml33_curvature_alone.csv](../data/oml33_curvature_alone.csv).

### OQ-DES-OML34 — How the loft lays out a span that touches a free-form station — RESOLVED 2026-12-16

**Problem**

The loft refused every span that touches a free-form station (a `polygon`, `hermite_spline` or
`bezier_spline`, §3.1), because such a station has no sides or corners for §3.3's 12-piece layout
to match. No definition holding one could be built, including every import of today's own shapes,
which come back as `bezier_spline` stations. Every section carries OpenVSP's section parameter $t$,
and on a free-form station the definition's field `t` labels each knot with it. The question was
whether to join points of equal $t$, as OpenVSP does, which twists the span wherever the two
stations' $t$ do not mark corresponding points (figure), or to join the stations by segment or by
length, which ignores the labels. The project owner had settled that a span's loft must not change
because a station elsewhere is free-form, so the layout is decided from the span's own two
stations.

![one quarter of the hand-written square and its neighbor, unrolled, with lines joining points of equal t](img/oml_layout/t_twist.svg)

*Re-posed 2026-12-13: widened from spans between two edit curves to every span touching an edit
curve, at the project owner's request, since a span from an edit curve to a rounded rectangle or a
circle has the same question and had been left refused. Alternative 4 was added, and every
alternative was measured on mixed spans.*

*Re-posed 2026-12-14: narrowed to the layout of a span touching a free-form station, since the
project owner requires that a span's loft not change because of a free-form station elsewhere; the
prototype had laid out in $t$ every span of a run containing one. A run that joins such a span to
an ordinary one through a blank station moved to OQ-DES-OML37. The two-sided case was measured for
alternatives 1, 2 and 4.*

*Re-posed 2026-12-14: made independent of where a free-form station comes from, since a designer
can write one into the definition directly. The posing had argued from an imported file being
authoritative. The argument for equal $t$ is now that it builds the surface OpenVSP builds of the
same stations, whichever tool wrote them, and where that does not hold is stated. A hand-authored
station was measured for every alternative.*

*Re-posed 2026-12-16: OQ-DES-OML31 decided the whole-section solve this question had assumed as
recommended, and OQ-DES-OML32 the spacing by distance; nothing else changed.*

**Alternatives**

1. **OpenVSP's parameter.** Both stations are laid out in $t$, cut at every boundary either has,
   and joined at equal $t$, with nothing reparameterized. The surface is OpenVSP's where the
   controls are set with no angle or curvature (0.0000 mm) and the closest to OpenVSP elsewhere,
   cubic around the body, and a station has the same layout in both its spans. It twists wherever
   the two stations' $t$ disagree: 4.1° between two identical squares when the hand-written one is
   labeled evenly, 9.9° on the tail with its rounded-rectangle ends kept.
2. **OpenVSP's parameter, with each station's speed made continuous.** As alternative 1, with every
   piece but the arcs reparameterized. It removes the edges at the knots (0.52° along the body
   where alternative 1 has 5.8°) but keeps alternative 1's twist, raises the degree to 9 around the
   body (17 on the mixed tail), and gives a blank station a different layout in each span.
3. **Segment by segment.** Segment $k$ of one station is joined to segment $k$ of the next. Best
   where segments of the same index mark the same feature (0.002 mm), but the export's own files do
   not satisfy that (13.4° from OpenVSP on the imported tail), and it refuses any two stations whose
   segment counts differ, so every mixed span.
4. **Matched length within each quarter.** Both stations are cut at matching fractions of each
   quarter's length, whatever their `t`. It removes the hand-authoring twist (0.0027 mm whichever
   `t` is written), but joins unlike features where the corners take different fractions of their
   quarters (2.06 mm and 16.7° between the tail's end stations), which nothing the designer writes
   can correct, is never OpenVSP's surface, and has three times alternative 1's patches.

**Recommendation**

Alternative 1. The section's `t` is the only statement in the definition of which of its points
goes with which point of the next station, and only alternative 1 honors it; it is also the surface
OpenVSP builds, the cheapest, and the only one whose layout of a station is the same in both its
spans. Its cost falls on hand authoring, as a twist the designer can see and correct.

**Evidence**

*2026-12-13.* Each alternative was built by extending the production loft in scratch, not kept:
its Bézier pieces are the segments' exact forms, and blank controls are found by the
whole-section solve with every span one unit. The rows whose blank controls span three or more
stations (the imported tail, edited or not, and the mixed tail) were re-measured on 2026-12-15
under the decided lengthwise rule, and the table holds those values; under the prototype's rule
alternatives 1 and 2 had been within 0.0052 mm of OpenVSP on all three. The two-station rows are
the same under both rules, and the mixed nose keeps the definition's controls. Each loft was compared with OpenVSP 3.50.5's surface
of the same file and with the exact loft of the definition the stations came from, and its control
net was built by the production `oml_solid.build` in FreeCAD 1.1.3
([oml34_edit_curve_layout.csv](../data/oml34_edit_curve_layout.csv)). Each cell is the largest
distance and the largest angle between the surfaces' normals.

| Case | Against | 1, OpenVSP's $t$ | 2, $t$ with speed continuous | 3, segment by segment | 4, matched length |
| --- | --- | --- | --- | --- | --- |
| Today's tail exported (8 added) and imported | OpenVSP | 0.019 mm, 0.38° | 0.019 mm, 0.38° | 0.51 mm, 13.4° | 0.13 mm, 5.0° |
| | Today's exact loft | 0.086 mm, 1.7° | 0.086 mm, 1.6° | 0.43 mm, 6.5° | 0.22 mm, 5.4° |
| The same, an added station widened 5% | OpenVSP | 0.088 mm, 1.7° | 0.088 mm, 1.7° | 0.48 mm, 13.0° | not run |
| Its two end stations, knots spaced alike | OpenVSP | 0.0000 mm, 0.000° | 0.0001 mm, 0.01° | 0.0001 mm, 0.00° | 2.08 mm, 15.1° |
| | Exact loft | 0.002 mm, 0.08° | 0.002 mm, 0.08° | 0.002 mm, 0.08° | 2.06 mm, 16.7° |
| The same, front station's knots respaced | OpenVSP | 0.0000 mm, 0.000° | 0.003 mm, 0.04° | 0.030 mm, 2.7° | 2.04 mm, 14.6° |
| | Exact loft | 0.042 mm, 2.4° | 0.043 mm, 2.4° | 0.002 mm, 0.08° | 2.06 mm, 16.7° |
| Mixed tail: rounded-rectangle ends, 8 `bezier_spline`s | OpenVSP | 0.024 mm, 0.60° | 0.024 mm, 0.82° | refused | 0.37 mm, 10.7° |
| | Today's exact tail | 0.27 mm, 9.9° | 0.27 mm, 9.7° | refused | 0.22 mm, 5.4° |
| Mixed nose: circle and square ends, 2 `bezier_spline`s | OpenVSP | 0.020 mm, 0.32° | 0.019 mm, 0.33° | refused | 0.063 mm, 0.80° |
| | Today's exact nose | 0.027 mm, 1.5° | 0.027 mm, 1.5° | refused | 0.055 mm, 0.94° |

The mixed nose keeps the definition's controls on its `bezier_spline`s, with their angles measured
from the normal over a linear speed ([OQ-DES-OML35](#open-questions), within 0.0015 mm of the
true-normal surface there). Its OpenVSP difference, 0.020 mm in the span between
the two `bezier_spline`s, is the same with every station a `bezier_spline`, so it is OpenVSP's
construction of that span, not the layout. Its difference from today's exact nose is 0.002 mm with
every station a `bezier_spline` and 0.027 mm here, worst in the span from the second
`bezier_spline` to the square: the export spaces that station's knots in its own $t$, not
OpenVSP's layout of the square.

Built in FreeCAD with alternative 1, the imported tail, the mixed tail and the mixed nose each gave
one valid closed solid: 593,236.1 mm³, 593,201.2 mm³ and 897,585.3 mm³ (the first two under the
decided lengthwise rule). Alternative 2 gave the imported tail as the same valid closed solid under
the prototype's rule. Alternative 3's symmetry cell leaves 62 free edges,
and its whole body is valid. The layout of a rounded rectangle and a circle in $t$ was measured
from OpenVSP's own section points; the first layout tried, each corner evenly in angle over its
whole interval, was 0.34 mm and 10.8° from OpenVSP at the 30 mm × 60 mm station, whose sides
differ, and within 0.0016 mm and 0.11° once each half of the corner took its own side's
remainder (both under the prototype's lengthwise rule). A designer's own conversion of a rounded rectangle to an `EDIT_CURVE` in OpenVSP
(`ConvertXSecToEdit`) could not be used as a case: OpenVSP writes its points with corner radii, which the import refuses (§2.3).

*2026-12-14.* The two-sided case. Today's nose was lofted with its 85 mm circle at x = 6 mm
replaced by the export's 48-segment `bezier_spline` of it, so that its first 100 mm square, at
x = 50 mm, has a free-form span before it and an ordinary span after it. Every control was kept as
set, the free-form station's angles measured from the normal over a linear speed
([OQ-DES-OML35](#open-questions)). Each alternative's surface was sampled at 81 points per patch,
projected onto today's exact nose, and its control net built by the production `oml_solid.build`
in FreeCAD 1.1.3 ([oml34_two_sided.csv](../data/oml34_two_sided.csv)). The spans run 0 to 6 mm, 6
to 50 mm and 50 to 100 mm.

| From today's exact nose | 1, OpenVSP's $t$ | 2, $t$ with speed continuous | 4, matched length |
| --- | --- | --- | --- |
| Circle to free-form circle | 0.0077 mm, 0.16° | 0.0086 mm, 0.15° | 0.0012 mm, 0.04° |
| Free-form circle to square | 0.30 mm, 5.7° | 0.33 mm, 5.8° | 0.055 mm, 0.78° |
| Square to square | 0.0000 mm, 0.000° | 0.0000 mm, 0.000° | 0.0000 mm, 0.000° |
| Crease across the stations at 6 and 50 mm | 0.000° | 0.000° | not measured |
| Largest angle along the body | 4.2° | 0.37° | not measured |
| FreeCAD | valid closed solid, 896,701.3 mm³ | valid closed solid, 896,669.3 mm³ | cell: 44 free edges; whole body valid, 897,457.6 mm³ |

The square is laid out differently on its two sides: in $t$, cut at the free-form circle's knots,
toward the circle, and by §3.3 toward the other square. Its set direction and curvature are fields
over its own curve, so the faces meet with no crease, and sewing joins their differently divided
edges into a closed shell. The span ending on the free-form circle is within 0.0012 mm of today's
under alternative 4, so the free-form circle departs little from the circle it replaces, and the
0.30 mm of alternatives 1 and 2 in the span after it is their layout, not its section. The ordinary span is untouched.
The same body with the square's controls left blank is OQ-DES-OML37's case.

*2026-12-14.* A hand-authored free-form station. Today's nose was lofted with its first 100 mm
square, at x = 50 mm, written as a designer writes a `bezier_spline` by hand: 12 segments, each
half side a cubic with handles at its thirds, each 10 mm corner one quarter-circle cubic, within
0.0027 mm of the arc. Its shape is the square's, so today's exact nose is the reference, and the
span to the identical square at x = 100 mm should be a straight prism. A designer also writes
`t`, and three spacings were tried: even (each segment a third of its quarter), in proportion to
arc length, and OpenVSP's layout of the rounded rectangle. Every control was kept as set. The
method is the two-sided case's
([oml34_hand_authored.csv](../data/oml34_hand_authored.csv)).

| From today's exact nose | `t` written | 1, OpenVSP's $t$ | 2, $t$ with speed continuous | 4, matched length |
| --- | --- | --- | --- | --- |
| Circle to hand square | Even | 0.76 mm, 8.1° | 0.79 mm, 8.8° | 0.024 mm, 0.81° |
| | By length | 0.018 mm, 0.95° | 0.024 mm, 0.81° | 0.024 mm, 0.81° |
| | OpenVSP's layout | 0.18 mm, 2.2° | 0.18 mm, 2.3° | 0.024 mm, 0.81° |
| Hand square to square | Even | 0.15 mm, 4.1° | 0.14 mm, 4.3° | 0.0027 mm, 0.07° |
| | By length | 0.025 mm, 1.8° | 0.025 mm, 1.8° | 0.0027 mm, 0.07° |
| | OpenVSP's layout | 0.0027 mm, 0.07° | 0.0027 mm, 0.07° | 0.0027 mm, 0.07° |
| Largest angle along the body | Even | 5.8° | 0.52° | 0.51° |
| FreeCAD, valid closed solid | Even | 899,751.2 mm³ | 900,160.0 mm³ | 897,615.6 mm³ |

Today's exact nose is 897,621.5 mm³. Every net of every spacing built as one valid closed solid,
the symmetry cell closing under alternative 4 too, because the hand square's corners take the
same fractions of their quarters as its neighbor's. Alternative 4's surface is the same whichever
`t` is written. Alternative 3 refuses the body, whose circle-to-square span joins 8 pieces to 12.
The 0.0027 mm and 0.07° left in the square-to-square span is the hand-written corner's departure
from the arc. The span from the circle keeps 0.18 mm and 2.2° under alternative 1 even with
OpenVSP's layout written: that is the twist of joining a circle and a square at equal $t$
with both laid out as OpenVSP lays them out.

**Decision**

Alternative 1, OpenVSP's parameter. A span that touches a free-form station lays out both its
stations in $t$: a free-form station by the `t` of its knots, a rounded rectangle or a circle as
OpenVSP lays it out. Both are cut at every boundary either has, by exact subdivision; the point at
each $t$ on one station is joined to the point at the same $t$ on the other; each piece's share of
$v$ is its interval of $t$; and nothing is reparameterized. Every span that touches no free-form
station keeps §3.3's 12-piece layout. A free-form station whose four sides carry different
controls, and one next to a point, an ellipse or a spiral rounded rectangle, stay refused, naming
the span.

**Rationale**

The project owner chose the recommendation. Inferred from it: the designer, not the construction,
decides which points are joined, and a definition keeps its shape in OpenVSP.

**Caveats**

- A `t` written without regard to the neighbor twists the span: 4.1° between two identical squares
  labeled evenly, 1.8° labeled in proportion to length. Matching a rounded rectangle means writing
  OpenVSP's layout of it (§3.3). A tool writes `t` from the
  neighbor ([OQ-DES-OML38](#open-questions), decided the same day).
- Even with OpenVSP's layout written, a span from a circle to a square keeps OpenVSP's own twist of
  joining at equal $t$: 0.18 mm and 2.2° on today's nose.
- Where the spacing of the two stations' labels steps differently at a knot, the surface has an
  edge along the body, as in OpenVSP: up to 4.2° on the nose with its first circle made free-form,
  5.8° on the hand-written square labeled evenly.
- Cutting at every boundary multiplies the patches: 1,296 on the imported tail.
- A blank station that is not free-form, between a span touching a free-form station and an
  ordinary span, is built as [OQ-DES-OML37](#open-questions) decided the same day.

**Where it is recorded**

- The layout: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A
  span touching a free-form station is laid out in OpenVSP's parameter $t$", and item 1.
- The measurements, in Evidence above:
  [oml34_edit_curve_layout.csv](../data/oml34_edit_curve_layout.csv),
  [oml34_two_sided.csv](../data/oml34_two_sided.csv) and
  [oml34_hand_authored.csv](../data/oml34_hand_authored.csv).
- Tests: `test_oml_loft_free_form_span_joins_equal_t` and
  `test_oml_loft_free_form_refuses_unmeasured_neighbor` (Test Strategy).
- The work: IP-OML-35 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML35 — Which rule replaces the true normal for a set angle and curvature on a cubic free-form section — RESOLVED 2026-12-15

**Problem**

A station's loft controls set an angle θ and a curvature $K$ measured from the section's outward
direction, which [OQ-DES-OML10](#open-questions) decided is the true unit normal. On a
`hermite_spline` or `bezier_spline` that normal is each cubic segment's derivative divided by its
speed, the square root of a polynomial, so no NURBS patch holds the surface it gives, and the
project builds exactly or not at all. Today's nose, exported and imported, sets angles on two such
stations, so the rule decides whether it can come back from OpenVSP. Every buildable rule is the
turned derivative over a polynomial standing in for the speed, and how many of the speed's
derivatives the polynomial matches at each segment's ends decides whether the surface creases or
steps its curvature along the knot lines, which §3.3 forbids.

*Re-posed 2026-12-14: the problem restated as extending OQ-DES-OML10's rule to the cubic free-form
sections, so that the chosen direction defines the specified surface, at the project owner's
question. The earlier posing called it a limit of the FreeCAD construction, which read as if the
definition specified a surface FreeCAD cannot build. The sections are named as decided by
OQ-DES-OML36.*

*Re-posed 2026-12-14: restated as replacing OQ-DES-OML10's rule where it cannot be built, rather
than extending it, at the project owner's direction. Measurement then showed that the two speeds
posed, linear and quadratic, crease the surface along its knot lines, which §3.3 does not allow;
they are moved to the meanings not posed, and a speed matched in its first two derivatives is posed
in their place.*

**Alternatives**

1. **Refuse it.** A cubic free-form station may leave its controls blank or set θ = 0 and $K$ = 0,
   and nothing else. Nothing new is built, but today's nose and any OpenVSP model whose edit curves
   carry angles cannot be imported.
2. **The turned derivative over a quintic speed matched to the speed's first two derivatives** at
   both ends of each segment, written only where a nonzero angle or curvature is set. It adds no
   crease and no curvature step, and lies within 0.00002 mm of the true-normal surface. Its cost is
   degree: 13 around the body where both stations of a span set angles (the nose builds in 1.2 s
   instead of 0.5 s), and above FreeCAD's limit of 25, so refused, under a joining rule of
   OQ-DES-OML34 that makes the speed continuous.

The linear, quadratic and rate-matched cubic speeds, a fitted direction and three non-rational
meanings were measured and not posed: each creases the surface or steps its curvature along the
knot lines, or cannot be built.

**Recommendation**

Alternative 2: the only buildable rule that keeps §3.3, at about twice the build time and file
size of the lowest-degree rule; it builds today's nose only under OQ-DES-OML34's alternative 1.

**Evidence**

*2026-12-13 and 2026-12-14.* Today's nose exported and imported as four `bezier_spline`s, a rounded
square given the nose's angles, and a curvature-continuous section were lofted under every rule and
compared with the true-normal surface, and built by the production `oml_solid.build` in FreeCAD
1.1.3 ([oml35_edit_curve_normal.csv](../data/oml35_edit_curve_normal.csv),
[oml35_normal_degree.csv](../data/oml35_normal_degree.csv),
[oml35_normal_continuity.csv](../data/oml35_normal_continuity.csv),
[oml35_normal_cost.csv](../data/oml35_normal_cost.csv)).

| Speed | Crease added, nose / square / curvature-continuous | Curvature step added | Distance, square | Degree around, nose | Build |
| --- | --- | --- | --- | --- | --- |
| Linear | 0.062° / 3.07° / 7.70° | 1.2 per m | 0.049 mm | 5 | 0.54 s |
| Quadratic | 0.003° / 0.45° / 2.68° | 2.4 per m | 0.0039 mm | 7 | 0.63 s |
| Cubic, rate matched | none | 0.094 per m | 0.0021 mm | 9 | 0.76 s |
| Quintic, two derivatives matched | none | none | 0.00002 mm | 13 | 1.19 s |

**Decision**

Alternative 2, as recommended. On a `hermite_spline` or `bezier_spline` station that sets a
nonzero angle or curvature, the outward direction the controls are measured from is the turned
derivative over the quintic equal to the segment's speed and to its first and second derivatives
at both ends; a segment whose quintic is not positive everywhere is refused, naming the station.
Every other cubic free-form station keeps its segments' polynomial form. The definition means the
surface this gives, and FreeCAD builds it exactly.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- It depended on how [OQ-DES-OML34](#open-questions) joins free-form stations: under a joining
  rule that makes the speed continuous, a span whose two stations both set angles reaches degree 39
  on today's nose (30 with its end stations kept as a circle and a square) and is refused.
  OQ-DES-OML34 decided its alternative 1 on 2026-12-16, which leaves the speed as it is, so today's
  nose builds.
- The true-normal surface itself creases where an angle is set on a station whose curvature steps
  (21° in the stress case); that is OQ-DES-OML10's rule, which this one reproduces.

**Where it is recorded**

§3.3 (the outward direction); the four data files above; plan item IP-OML-35.

### OQ-DES-OML36 — What the definition calls its free-form section type — RESOLVED 2026-12-14

**Problem**

The definition's free-form section type was named `edit_curve`, after OpenVSP's `EDIT_CURVE`,
while the other five types are named for their geometry. The name claimed OpenVSP's meaning for a
section that is not OpenVSP's object: its loft controls are measured from its own normal rather
than from OpenVSP's assumed circle (0.020 mm and 0.32° apart on today's nose), its joining to a
neighbor is decided separately, and it cannot round its points. The one type also held three
different curves by a `mode` key, and this document used "edit curve" both for it and for the
`EDIT_CURVE` the export writes. No definition file used the name.

**Alternatives**

1. **Keep `edit_curve`**, documenting how it differs from OpenVSP's. No code changes, and the name
   maps one-to-one onto the file's, but the name keeps claiming OpenVSP's meaning.
2. **One type renamed for its geometry, `mode` kept.** A rename only, but one type still holds
   three curves, `smooth` is ignored in two modes, and a rule that depends on the kind of curve
   still reads the mode.
3. **Three types, one per curve, each named for its geometry:** `polygon`, `hermite_spline` and
   `bezier_spline`. Each name says what the curve is and each type has only its own fields; the
   import and export map them to and from OpenVSP's one type by its curve type.

**Recommendation**

Alternative 3: the three modes are different curves with different fields, and naming each for its
geometry matches the other types.

**Decision**

Alternative 3, as recommended. The definition's free-form section is one of three types, each
named for its geometry: `polygon`, `hermite_spline` and `bezier_spline`. The `edit_curve` type and
its `mode` key are withdrawn. OpenVSP's `EDIT_CURVE` is named only where the import and export map
the two files: each definition type to `EDIT_CURVE` with the matching curve type, and back.

**Rationale**

The project owner judged that naming a definition type after an OpenVSP object that has its own
specific meaning is misleading, since the definition's section does not carry that meaning. That
three types were chosen over one renamed type for the reasons the recommendation gives is inferred.

**Caveats**

- The rename was implemented on 2026-12-14 (IP-OML-36), in the reader, the import and export, the
  tests and the schema. The station study's `edit_curve` helper keeps its name: it builds
  OpenVSP's `EDIT_CURVE` directly.
- Questions filed before this decision keep their titles. Where an open question's text says "edit
  curve" for the definition's section, it means these three types.

**Where it is recorded**

[§3.1](#31-cross-sections-are-built-from-what-they-mean), the section types;
[IP-OML-36](../implementation/oml.md), the rename.

### OQ-DES-OML37 — How the loft builds a blank station whose two sides are laid out differently — RESOLVED 2026-12-16

**Problem**

A station that is not free-form, with a span touching a free-form station on one side and an
ordinary span on the other, is laid out in $t$ toward the first and by §3.3 toward the second (a
**two-sided station**). With its controls set that is harmless, since they are fields over its own
curve. With them blank, the whole-run solve ([OQ-DES-OML31](#open-questions)) needs one layout for
the whole run, which such a station does not have. Refusing it was ruled out, since every blank
control is built; laying out the whole run in $t$ changes the ordinary span because of a free-form
station two stations away (0.171 mm and 1.57° on today's nose), which the settled requirement
forbids; and mapping one layout onto the other is not rational, so it cannot be built exactly.

*Re-posed 2026-12-15: alternative 1, refusing the station, was removed, since blank controls are
always built (decided 2026-12-11); the remaining two were renumbered and every figure re-measured
under the decided lengthwise rule (least jerk, then least bending; OQ-DES-OML56). The recommendation
moved from refusing to the side-midpoint solve with set controls.*

*Re-posed 2026-12-16: OQ-DES-OML31 decided the whole-run solve, so the question no longer depends on
it; the alternatives and the recommendation are unchanged.*

**Alternatives**

1. **Solve it at the middle of each side and set the result.** The whole-run solve is applied to
   the lengthwise lines through the side midpoints only, which need no layout, and the station's
   direction and curvature there become its set controls, the part of the curvature along the
   direction dropped; the run ends at the station. Exactly local (0.0000 mm in the span beyond) and
   its result is ordinary controls, but one value per side does not follow a changing section:
   3.18 mm and 16.1° from the whole-run solve on the nose.
2. **Solve it at the middle of each side and keep the curvature whole.** As alternative 1, keeping
   the part along the direction. Equally local, a little further from the whole-run solve (3.38 mm
   and 16.7°), and it needs a control the definition does not have.

**Recommendation**

Alternative 1: as local as alternative 2 and closer to the whole-run solve, and its result is
ordinary set controls, which the definition and the export already hold.

**Evidence**

*2026-12-15.* Today's nose was lofted with its 85 mm circle at x = 6 mm replaced by the export's
48-segment `bezier_spline` of it and its 100 mm square at x = 50 mm left blank with continuity 2,
in scratch on the production loft under the decided lengthwise rule. The surfaces were sampled at
81 points per patch and projected onto the reference, and each control net was built by the
production `oml_solid.build` in FreeCAD 1.1.3
([oml34_two_sided.csv](../data/oml34_two_sided.csv)). The reference is the same body with the
circle exact, built by the whole-run solve through §3.3's layout. Each cell is the largest distance
and largest angle between the surfaces' normals, in the span from the circle to the square (6 to
50 mm) and from the square to the end (50 to 100 mm). The same cases were first measured on
2026-12-14 under the prototype's lengthwise rule; the decided rule changes the numbers by up to
0.4 mm but not their order.

| Construction | Span before the square | Span after the square | Span after, circle free-form against exact |
| --- | --- | --- | --- |
| Whole run in $t$ (not posed) | 0.32 mm, 6.2° | 0.171 mm, 1.57° | 0.171 mm, 1.57° |
| 1, side midpoints set, $E$ along $D$ dropped | 3.18 mm, 16.1° | 2.16 mm, 12.1° | 0.0000 mm, 0.000° |
| 2, side midpoints, $E$ whole | 3.38 mm, 16.7° | 2.18 mm, 12.2° | 0.0000 mm, 0.000° |

Every case built as one valid closed solid, with no crease across the square or the free-form
circle. The side-midpoint solve's direction at the square's side midpoint equals the whole-run
solve's to within 10⁻⁸ m, so the distance is the spreading of one value per side around a section
that turns from circle to square, not the solve. With the circle exact the side-midpoint bodies
also show a crease of up to 1.6° along the body. That crease comes from a set angle on a section
whose curvature steps, the set-control rule's own (§3.3), not from this question.

**Decision**

Alternative 1, solved at the middle of each side and set. Where a two-sided station leaves a side
blank, the whole-run solve is applied to the lengthwise lines through the side midpoints of the run
through it. The direction and curvature found there at the station become its angle, strength and
curvature on that side, with the part of the curvature vector along the direction dropped, and the
station is built as if they were set. The runs before and after it then end at the station and are
solved separately, each through its own layout.

**Rationale**

The project owner chose the recommendation. Inferred from it: the span beyond the station must not
change because of a free-form station, and no new control is worth adding for a closer fit.

**Caveats**

- A designer who leaves such a station blank gets a surface up to 3.2 mm and 16° from what the same
  station gives with no free-form station near (today's nose), different in kind from blank
  controls elsewhere. Setting the station's controls avoids it.
- The station stays blank in the definition and the export writes it blank, so OpenVSP solves it
  its own way; the equivalence check reports the difference as OpenVSP's departure (§2.2,
  [OQ-DES-OML56](#open-questions)). OpenVSP's surface of such a station was not measured.

**Where it is recorded**

- The construction: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps),
  "How blank controls are found".
- The measurements, in Evidence above: [oml34_two_sided.csv](../data/oml34_two_sided.csv).
- Test: `test_oml_loft_blank_two_sided_station_is_local` (Test Strategy).
- The work: IP-OML-35 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML38 — Whether a tool writes a free-form station's `t` from its neighbor, and by which rule — RESOLVED 2026-12-16

**Problem**

Since [OQ-DES-OML34](#open-questions) the loft joins a free-form station to its neighbor at equal
$t$, so the `t` labels written on the station's knots decide which points are joined, and labels
that do not mark the neighbor's corresponding points twist the span. Matching them by hand means
knowing OpenVSP's layout of the neighbor: written evenly, today's nose's hand-written 100 mm square
is 0.15 mm and 4.1° from the straight prism it should make with the identical square beyond it,
and 0.76 mm and 8.1° from today's nose in the span from the circle. The question was whether a
tool should write each knot's `t` as the neighbor's $t$ at the corresponding point, leaving the
section's points unchanged, and by which correspondence.

*Posed 2026-12-15, at the project owner's request to investigate the tool OQ-DES-OML34's
recommendation names as the answer to its cost for hand authoring.*

*Re-posed 2026-12-16: OQ-DES-OML34 decided its alternative 1, the layout in $t$, so the question no
longer lapses under its alternative 4; the alternatives and the recommendation are unchanged.*

**Alternatives**

1. **No tool.** The designer writes `t` from the documented layouts. Nothing to build, but the
   obvious choices twist the surface: 4.1° between identical squares written evenly, 9.6° on the
   tail written as OpenVSP lays out the station's own shape.
2. **Rule L, length fraction.** The neighbor's $t$ at the same fraction of the same quarter's
   length. Works against a circle (0.048 mm and 0.70°), but fails where the corners take different
   fractions of their quarters: 1.87 mm and 18.9° on the tail.
3. **Rule P, polar angle.** The neighbor's $t$ at the same angle about the center. Worst wherever
   the stations differ (3.31 mm and 29.3° on the tail), and undefined where a ray from the center
   crosses the section twice.
4. **Rule G, normal direction.** The neighbor's $t$ at the point whose outward normal points the
   same way, straight stretches matched by fraction. The only rule that joins side to side and
   corner to corner whatever the proportions (0.072 mm and 1.6° on the tail), but it refuses
   wherever the station is straight and the neighbor has no straight stretch with that normal,
   as against a circle.
5. **Rule G, with rule L where G refuses.** Always gives a `t`: rule G's wherever it applies,
   rule L's against a circle; but which correspondence the designer gets depends on the neighbor's
   shape.

**Recommendation**

Alternative 5. Rule G is the only correspondence that holds when the stations' proportions differ,
the ordinary case, by a factor of four in distance over the next best, and rule L is the best of
the rest where G cannot work. The `t` written is a starting point the designer can see and edit.

**Evidence**

*2026-12-15.* Each rule was prototyped in scratch, not kept. The free-form station is a rounded
rectangle written by hand as a 12-segment `bezier_spline`, its shape fixed and its `t` rewritten by
the rule, and the body lofted under OQ-DES-OML34's alternative 1 and compared with its exact loft:
today's nose with its x = 50 mm square written so, and today's tail with every control blank and
its 100 × 100 mm station written so. Each control net was built by the production
`oml_solid.build` in FreeCAD 1.1.3, and every one gave a valid closed solid
([oml38_t_tool.csv](../data/oml38_t_tool.csv)).

| `t` written | Tail, 100 × 100 to 30 × 60 mm | Nose, circle to square | Nose, square to square |
| --- | --- | --- | --- |
| Evenly | 0.30 mm, 6.6° | 0.76 mm, 8.1° | 0.15 mm, 4.1° |
| OpenVSP's layout of its own shape | 0.54 mm, 9.6° | 0.18 mm, 2.2° | 0.0027 mm, 0.07° |
| Rule L | 1.87 mm, 18.9° | against the circle: 0.048 mm, 0.70° | against the circle: 0.014 mm, 1.35° |
| Rule P | 3.31 mm, 29.3° | against the circle: 0.084 mm, 2.4° | against the circle: 0.052 mm, 2.6° |
| Rule G | 0.072 mm, 1.6° | against the circle: refused | against the circle: refused |
| OQ-DES-OML34 alternative 4, no `t` | 2.09 mm, 17.9° | 0.024 mm, 0.81° | 0.0027 mm, 0.07° |

Against the square after it, all three rules write OpenVSP's layout of the square, so the nose's
rows for that neighbor equal the second row. The 0.18 mm and 2.2° left in the span from the circle
is then the twist of joining a circle to a square at equal $t$, both laid out as OpenVSP lays them
out. Rule G's `t` on the tail puts the 100 mm station's corners exactly where OpenVSP puts the
30 × 60 mm station's, from $t$ = 0.333 to 0.833 in the first quarter, so the loft joins corner to
corner. Rules L and P spread the corner over 0.28 to 0.41 and 0.20 to 0.31, inside the neighbor's
side.

**Decision**

Alternative 5, rule G with rule L where G refuses. The project provides a tool that writes a
free-form station's `t` from a neighbor and moves no point. Each knot's `t` is the neighbor's $t$
at the point whose outward normal points the same way; where both stations have a straight stretch
with that normal, the knot goes to the same fraction of the neighbor's stretch. Where that fails,
because the station has a straight stretch and the neighbor has none with its normal, the whole
station's `t` is written by rule L instead, each knot at the same fraction of the same quarter's
length, and the tool says so, naming the station. A `hermite_spline` is first converted to a
`bezier_spline`, as [OQ-DES-OML40](#open-questions) decided. How the tool weighs the station's two
neighbors where they differ was decided by [OQ-DES-OML39](#open-questions) the same day: a weight
the designer sets.

**Rationale**

The project owner chose the recommendation. Inferred from it: the designer should not have to know
OpenVSP's layouts to get an untwisted span, and should always get a `t` to start from.

**Caveats**

- Against a circle the fallback carries rule L's failure on differing proportions; on today's nose
  it leaves 0.048 mm and 0.70° in the span from the circle.
- A section with a concave stretch, whose normal turns back, cannot be mapped one to one by rule G
  and falls back to rule L; not measured.
- Rule G keeps the speed steps of OQ-DES-OML34's layout: up to 2.5° along the body on the tail.
- The `t` written is a field of the definition, which the designer can still edit; the loft is
  unchanged.
- The prototype's rule L was inaccurate against the circle: it put the corner's first knot at
  $t$ = 0.4136, where the length fraction is 0.4179. Measured again with the tool on 2026-12-18, rule L
  leaves 0.018 mm and 0.95° in the span from the circle and 0.025 mm and 1.81° in the span to the square
  ([oml62_neighbor_weight.csv](../data/oml62_neighbor_weight.csv)), in place of the figures above.

**Where it is recorded**

- The tool: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A tool
  writes a free-form station's `t` from a neighbor".
- The measurements, in Evidence above: [oml38_t_tool.csv](../data/oml38_t_tool.csv).
- Tests: `test_oml_t_tool_rule_g_joins_corner_to_corner`, `test_oml_t_tool_falls_back_to_rule_l`
  and `test_oml_t_tool_converts_hermite_spline` (Test Strategy).
- The work: IP-OML-62 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML39 — How a tool weighs a free-form station's two neighbors when they differ — RESOLVED 2026-12-16

**Problem**

The tool decided by [OQ-DES-OML38](#open-questions) writes a free-form station's `t` labels to
match a neighbor, but a station has one set of labels and two spans, so where its two neighbors are
laid out differently, as a circle and a square are, labels that match one twist the other span.
On today's nose with its first square written by hand, matching the square after it leaves 0.18 mm
and 2.2° in the span from the circle, and matching the circle leaves 0.014 mm and 1.35° in the span
to the square. The question was how the tool weighs the two: one neighbor, the average, a weight
$w$ the designer sets, with $t = w\,t_{\text{after}} + (1 - w)\,t_{\text{before}}$, or that weight
combined with one the tool works out. The twist does not depend on the stations' spacing, and the
weight moves it from one span to the other at a nearly steady rate (figure).

```mermaid
xychart-beta
    title "Largest angle from today's nose against the weight w"
    x-axis "w (0 = match the circle before, 1 = match the square after)" [0, 0.25, 0.5, 0.75, 0.9, 1]
    y-axis "degrees" 0 --> 2.4
    line "circle to square" [0.70, 1.04, 1.39, 1.80, 2.04, 2.20]
    line "square to square" [1.35, 1.01, 0.67, 0.34, 0.13, 0.07]
```

*Posed 2026-12-15, with OQ-DES-OML38.*

*Re-posed 2026-12-15: the Problem now opens with the question, says that it concerns the labels a
tool writes and not the loft, and says how it arose, at the project owner's question; the
alternatives and the recommendation are unchanged.*

*Re-posed 2026-12-16: OQ-DES-OML34 decided the layout in $t$, so this question no longer lapses on
that account; nothing else changed.*

*Re-posed 2026-12-16: OQ-DES-OML38 decided for a tool, so the question no longer depends on it; the
alternatives and the recommendation are unchanged.*

*Re-posed 2026-12-16: widened from which neighbor to match to how the two are weighed, at the
project owner's question whether the designer should be able to set a weighting. Alternative 3,
the designer's weight, was added and measured at six weights; alternative 2's drawback that an
average can come out of order was removed, since a weighted mean of two increasing sequences cannot.
The recommendation moved from alternative 1 to alternative 3.*

*Re-posed 2026-12-16: widened again, at the project owner's question whether the weight should
follow the distances to the neighbors or their inverse. Alternatives 4 and 5, the weight from the
stations' spacing, and alternative 6, the weight that makes the two spans' largest angles equal,
were added and measured on three spacings; the recommendation is unchanged.*

*Re-posed 2026-12-16: alternatives 4 to 6 now combine the designer's weight with the weight they
work out, instead of replacing it, at the project owner's correction that the distance rules were
meant to adjust the designer's weighting, not take it away. Their figures at the designer's
weights ¼ and ¾ were computed from the measured grids; the recommendation is unchanged.*

**Alternatives**

1. **The designer names the neighbor.** Only the two extremes: one span matched, the other left
   at its worst.
2. **The average of both, with no argument.** No choice for the designer, but neither span
   matched (1.39° and 0.67°), and no way to favor one.
3. **The designer sets a weight**, from 0 to 1 with no default; alternatives 1 and 2 are its
   settings. Every trade is available and the effect is close to proportional; the cost is one
   number every time, and no weight removes the twist, it only places it.
4. **The designer's weight, combined with inverse distance.** The weight leans toward the nearer
   neighbor, but the twist does not depend on spacing, so the lean is arbitrary and the same
   designer's weight gives a surface up to 0.52° different when only a station moves.
5. **The designer's weight, combined with distance.** As alternative 4, leaning toward the
   farther neighbor, with no reason found for it.
6. **The designer's weight, combined with the weight that balances the two spans.** Its base
   aims at the twist itself (1.02° in each span on the nose) and keeps the designer's number
   meaningful at every spacing, but the tool must loft and measure, and the measure needs a
   reference shape a new body does not have.

**Recommendation**

Alternative 3: which span should be matched depends on what the designer is shaping, the weight
says so in full, and its effect is predictable. The distance bases add an arbitrary lean, and the
balanced base needs a reference shape.

**Evidence**

*2026-12-15.* Measured as OQ-DES-OML38's nose case, with the station's `t` written by rule L
against each neighbor, and by their average. Rules G and L write the same `t` against the square,
so the average is the same for either rule there
([oml38_t_tool.csv](../data/oml38_t_tool.csv)).

| `t` written against | Circle to square | Square to square | Largest angle along the body | FreeCAD |
| --- | --- | --- | --- | --- |
| The square after it | 0.18 mm, 2.2° | 0.0027 mm, 0.07° | 1.0° | valid closed solid, 898,164.3 mm³ |
| The circle before it | 0.048 mm, 0.70° | 0.014 mm, 1.35° | 0.44° | valid closed solid, 897,779.2 mm³ |
| The average of both | 0.11 mm, 1.39° | 0.0036 mm, 0.67° | 0.31° | valid closed solid, 897,975.5 mm³ |

Today's exact nose is 897,621.5 mm³.

*2026-12-16.* The same case with the labels written as the weighted mean, at six weights, by the
same prototype, which reproduces the 2026-12-15 rows at $w$ = 0, ½ and 1. Each control net was
built by the production `oml_solid.build` in FreeCAD 1.1.3
([oml39_neighbor_weight.csv](../data/oml39_neighbor_weight.csv)).

| $w$ | First corner's knots, $t$ | Circle to square | Square to square | Largest angle along the body | FreeCAD |
| --- | --- | --- | --- | --- | --- |
| 0 | 0.4136 to 0.5864 | 0.048 mm, 0.70° | 0.014 mm, 1.35° | 0.44° | valid closed solid, 897,779.2 mm³ |
| 0.25 | 0.4102 to 0.5898 | 0.081 mm, 1.04° | 0.0081 mm, 1.01° | 0.055° | valid closed solid, 897,878.3 mm³ |
| 0.5 | 0.4068 to 0.5932 | 0.11 mm, 1.39° | 0.0036 mm, 0.67° | 0.31° | valid closed solid, 897,975.5 mm³ |
| 0.75 | 0.4034 to 0.5966 | 0.15 mm, 1.80° | 0.0027 mm, 0.34° | 0.66° | valid closed solid, 898,070.9 mm³ |
| 0.9 | 0.4013 to 0.5987 | 0.17 mm, 2.04° | 0.0027 mm, 0.13° | 0.87° | valid closed solid, 898,127.3 mm³ |
| 1 | 0.4000 to 0.6000 | 0.18 mm, 2.20° | 0.0027 mm, 0.07° | 1.0° | valid closed solid, 898,164.5 mm³ |

The span from the circle's angle rises by 0.34° to 0.41° per quarter of $w$, and the span to the
square's falls by 0.26° to 0.34°; the distance in the span to the square stops at 0.0027 mm from
$w$ = 0.75, the hand-written corner's own departure from the arc. The angle along the body is
least at $w$ = ¼, where the speed steps of the two spans nearly cancel at the station; that is one
case, not a rule.

*2026-12-16.* The weights a rule could work out from the stations, measured on the same case with
the last station, the identical square, moved so that the span after the free-form square is
25 mm, 50 mm (today's nose) or 100 mm, the span before it staying 44 mm. Each is compared with the
exact loft of the same moved definition, and each control net was built by the production
`oml_solid.build` in FreeCAD 1.1.3, all valid closed solids
([oml39_distance_weight.csv](../data/oml39_distance_weight.csv)). Each cell gives $w$, then the
largest angle in the span from the circle and in the span to the moved square.

| Span after the square | Inverse distance | Inverse square | Proportional to distance | Equal angles |
| --- | --- | --- | --- | --- |
| 25 mm | 0.64: 1.68°, 0.49° | 0.76: 1.88°, 0.33° | 0.36: 1.25°, 0.86° | 0.225: 1.05°, 1.05° |
| 50 mm | 0.47: 1.34°, 0.72° | 0.44: 1.30°, 0.76° | 0.53: 1.44°, 0.63° | 0.242: 1.02°, 1.02° |
| 100 mm | 0.31: 1.11°, 0.94° | 0.16: 0.91°, 1.13° | 0.69: 1.71°, 0.41° | not run |

The grid of eleven weights from 0 to 1 gave the same angle in the span to the moved square at every
spacing, to within 0.002°, and the same in the span from the circle at 50 mm and 100 mm; at 25 mm
the span from the circle is up to 0.08° larger, through the lengthwise controls. The distance rules
therefore differ only in which weight they pick. The equal-angle weight was found by interpolating
the grid and then measured. The largest angle along the body was 0.036° to 0.59° at 50 mm and
100 mm; at 25 mm the script that measures it counts the end face's edges as edges along the body,
so it is not given.

*2026-12-16.* Alternatives 4 to 6 with the designer's weight $\lambda$ combined with their base
weight, $w = \lambda w_0 / (\lambda w_0 + (1 - \lambda)(1 - w_0))$. The angles at the resulting $w$
were interpolated linearly in the measured grid of eleven weights for each spacing, whose steps of
0.1 change either span's angle by at most 0.17°; at $\lambda$ = ½ the bases themselves were
measured, in the table above. The balanced base at 100 mm is taken as at 50 mm, the two grids
being equal to 0.001°
([oml39_distance_weight.csv](../data/oml39_distance_weight.csv)). Each cell gives $w$, then the
largest angle in the span from the circle and in the span to the moved square.

| Base | $\lambda$ | Span after 25 mm | Span after 50 mm | Span after 100 mm |
| --- | --- | --- | --- | --- |
| ½ (alternative 3) | ¼ | 0.25: 1.08°, 1.01° | 0.25: 1.04°, 1.01° | 0.25: 1.04°, 1.01° |
| | ¾ | 0.75: 1.87°, 0.34° | 0.75: 1.80°, 0.34° | 0.75: 1.80°, 0.34° |
| Inverse distance | ¼ | 0.37: 1.26°, 0.85° | 0.23: 1.00°, 1.04° | 0.13: 0.86°, 1.18° |
| | ¾ | 0.84: 2.02°, 0.21° | 0.73: 1.76°, 0.37° | 0.57: 1.50°, 0.58° |
| Proportional to distance | ¼ | 0.16: 0.95°, 1.14° | 0.28: 1.07°, 0.98° | 0.43: 1.29°, 0.77° |
| | ¾ | 0.63: 1.66°, 0.50° | 0.77: 1.84°, 0.30° | 0.87: 2.00°, 0.17° |
| Balanced | ¼ | 0.088: 0.85°, 1.24° | 0.096: 0.82°, 1.22° | 0.096: 0.82°, 1.22° |
| | ¾ | 0.47: 1.40°, 0.72° | 0.49: 1.37°, 0.69° | 0.49: 1.37°, 0.69° |

At one $\lambda$, alternative 3 and the balanced base give nearly the same surface at every
spacing; the two distance bases do not, by up to 0.52° in the span from the circle and 0.37° in the
span to the square at $\lambda$ = ¾.

**Decision**

Alternative 3, the designer sets a weight. Where a free-form station has a neighbor on each side,
the tool takes a weight $w$ from 0 to 1 as an argument, with no default, works out the labels each
neighbor calls for by [OQ-DES-OML38](#open-questions)'s rule, and writes each knot's label as
$t = w\,t_{\text{after}} + (1 - w)\,t_{\text{before}}$, the quarter points staying at 0, 1, 2 and
3. An end station has one neighbor and takes no weight. A weight outside 0 to 1, or a missing
weight at a station with two neighbors, is refused, naming the station. The weight is an argument
of the tool only; the definition holds the labels written.

**Rationale**

The project owner chose the recommendation. Inferred from it: the designer, who knows which span
matters, should state the trade, and a rule derived from spacing or a reference shape would decide
it without grounds or without the information.

**Caveats**

- No weight removes the twist; it only places it. On today's nose the two spans' largest angles
  add to between 2.05° and 2.76° at every weight.
- The balanced weight, where the two spans' largest angles are equal, is not offered; on today's
  nose it is about 0.42, which a designer can write.
- The figures above against the circle come from the prototype's inaccurate rule L (see
  [OQ-DES-OML38](#open-questions)'s caveats). With the tool, the two spans' angles at $w$ = 0, ¼, ½, ¾,
  0.9 and 1 are 0.95° and 1.81°, 0.71° and 1.35°, 1.16° and 0.90°, 1.67° and 0.45°, 1.99° and 0.18°, and
  2.20° and 0.07° ([oml62_neighbor_weight.csv](../data/oml62_neighbor_weight.csv)): the trade is the same,
  and no alternative's merits change.

**Where it is recorded**

- The tool: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A tool
  writes a free-form station's `t` from a neighbor".
- The measurements, in Evidence above:
  [oml39_neighbor_weight.csv](../data/oml39_neighbor_weight.csv) and
  [oml39_distance_weight.csv](../data/oml39_distance_weight.csv).
- Test: `test_oml_t_tool_weighs_two_neighbors` (Test Strategy).
- The work: IP-OML-62 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML40 — What a tool that writes `t` does with a `hermite_spline` — RESOLVED 2026-12-15

**Problem**

A tool that rewrites a free-form station's `t` to match a neighbor
([OQ-DES-OML38](#open-questions)) is meant to change only which points the loft joins. A
`hermite_spline`'s slope at each point is a central difference taken in `t`, so its curve moves
when `t` changes: by 1.17 mm and 3.87 mm on a 100 mm square rewritten as the tool would, more than
the twists the tool exists to remove.

**Alternatives**

1. **Refuse it.** Nothing changes unasked, but a designer who draws with the interpolating type
   gets no help with `t`.
2. **Convert it to a `bezier_spline` first.** A `hermite_spline`'s segments already are cubic Bézier
   segments, so the shape is kept exactly; the section changes type, and moving a point afterwards
   no longer moves its neighbors' slopes. The tool must say it did this.
3. **Rewrite `t` and let the shape move**, by 1.2 to 3.9 mm on the case measured, to save a twist of
   at most 0.8 mm.

**Recommendation**

Alternative 2: it changes the join without changing the shape, at the cost of a change of type the
tool reports.

**Evidence**

*2026-12-15.* A `hermite_spline` through 16 points of the 100 mm square with 10 mm corners, with
four spacings of `t`, compared on 6,400 points per curve
([oml40_hermite_t.csv](../data/oml40_hermite_t.csv)).

**Decision**

Alternative 2, as recommended. If a tool that writes `t` is provided, it first writes a
`hermite_spline` as the `bezier_spline` of the same cubics, each point's two handles where the
slopes put them and every point marked smooth, says so, naming the station, and then rewrites `t`.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- It applied only if [OQ-DES-OML38](#open-questions) decided for a tool, which it did on
  2026-12-16.

**Where it is recorded**

- The tool: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A tool
  writes a free-form station's `t` from a neighbor".
- The work: IP-OML-62 in [the implementation plan](../implementation/oml.md).

### OQ-DES-OML41 — Should a file whose values do not mirror across its own mirror planes be refused, or built? — RESOLVED 2026-12-15

**Problem**

A definition declares mirror planes, and FreeCAD builds only the symmetry cell between them and
repeats it by reflection. A file could still give the two sides of a plane different values (one
corner radius 15 mm, its mirror images 10 mm; one side's angle; lopsided free-form `t`), and the
build silently dropped the values outside the cell: on today's nose a 15 mm corner was built as
10 mm, 2.07 mm from the file, with no error. That broke the rule that the file is authoritative,
and the export then wrote a model the import refuses. A station's own symmetry, as OpenVSP's
per-station settings hold it, was written nowhere.

![the file's lopsided square beside the square FreeCAD builds from its cell](img/oml_layout/lopsided_corner.svg)

*Re-posed 2026-12-15: the title and the Problem's opening now state the question itself, with a
worked example and its figure; the alternatives and the recommendation are unchanged.*

*Re-posed 2026-12-15: the two levels of symmetry, the body's and each station's, are now set out,
and alternative 5, recording a station's own symmetry as OpenVSP does, is added; the
recommendation changes to it.*

**Alternatives**

1. **Refuse it when it is read**, by one general test: reflect every place a station names across
   every plane and require the paired values to agree. The file always says what is built, with no
   tolerance beyond rounding; the designer must write mirrored values consistently.
2. **Hold only the cell's part.** The file gives values only inside the symmetry cell and the reader
   derives the rest; a file that gives more is refused. A lopsided file cannot be written, but a
   field's meaning depends on the mirror planes, so adding or removing a plane rewrites the
   stations, and where the diagonal plane cuts a corner a free-form designer writes half a corner.
3. **Build the cell and report what was discarded.** Nothing is refused, but the solid differs from
   the file by up to 2.07 mm.
4. **Average each value with its mirror images.** No half is preferred, but the solid matches
   neither half (0.32 mm and 5.9° on the measured `t`).
5. **Record each station's own symmetry, as OpenVSP does, and check the rest as in alternative 1.**
   A station names its symmetry, gives only the values it leaves free, and the import and export
   carry OpenVSP's settings; a symmetric station could still be spelled out in full and checked.

**Recommendation**

Alternative 5: alternative 1's test keeps the file authoritative, and naming a station's symmetry
keeps OpenVSP's settings through a round trip. Alternative 2 was set against it because it ties
each station's fields to the body's planes.

**Evidence**

*2026-12-15.* Today's nose built with one field of its square made lopsided, compared with what the
file says, and OpenVSP 3.50.5's station symmetry settings read through its API
([oml41_asymmetric_definition.csv](../data/oml41_asymmetric_definition.csv)): 2.07 mm for a
lopsided corner, 1.10 mm for a lopsided angle, 0.60 mm and 7.0° for lopsided `t` built from either
half.

**Decision**

Alternative 2, hold only the cell's part. This differs from the recommendation, alternative 5. In
the project owner's words, a station that uses symmetry should only have parameters that specify
the shape of the symmetry cell, and there should be no dropped corners. Under mirror planes a
station holds only the values of its symmetry cell, the reader derives the rest by reflection, and
a file that gives a value outside the cell is refused, naming the file, the station, the field and
the plane. A value can then never be written and dropped. A body without mirror planes states each
station whole.

**Rationale**

The project owner's: a station's parameters should be exactly those that specify its symmetry
cell, so that the file cannot hold a value the build would discard. That rules out alternative 5's
second way of writing a symmetric station, spelled out in full and checked.

**Caveats**

- A field's meaning depends on the mirror planes: adding or removing a plane means rewriting the
  stations.
- Where a plane cuts a corner's middle, as the diagonal does, a free-form station's points and `t`
  end half-way round the corner, square to the plane.
- The import must still refuse a `.vsp3` that is not symmetric about the planes it is given (§4),
  as before.
- Whether a station may also state a symmetry of its own beyond the body's planes, and which of
  OpenVSP's per-station symmetry settings the import and the export carry, is
  [OQ-DES-OML54](#open-questions).

**Where it is recorded**

§2.3 (the definition file); plan item IP-OML-56, which IP-OML-35 now waits on.

### OQ-DES-OML42 — Must the surface between two circles stay exactly round when a blank control lets a square further on shape it? — RESOLVED 2026-12-16

**Problem**

§3.4 item 7 promised that every span keeps each symmetry its two stations share, so a span between
two circles is always exactly round. That was written when every control was set. A blank control
imposes no constraint: its values are worked out from every station of its run (the stations with
something to work out, plus the station at each end that stops it), so a square further along pulls
on a blank circle, and the span between it and the circle before it comes out out of round: by
0.0181 mm on today's nose with its 85 mm circle blank, and 0.102 mm with every control blank. Either
the promise was restated for blank controls or the loft had to add a constraint the designer did
not set.

![on today's nose with the 85 mm circle's controls blank, the line through a corner leaves that circle steeper than the line through a side's middle, and the solved slope around the circle leans outward more toward the square's corners](img/oml_layout/run_symmetry.svg)

*Posed 2026-12-15, from the project owner's observation that a sequence of stations can share a
derived symmetry that depends on their continuity.*

*Re-posed 2026-12-15: rewritten at the project owner's request because it was not clearly stated.
It now opens with the question in plain terms, defines its terms, and works through the nose's
example with a figure; the alternatives and the recommendation are unchanged in substance. The same
day, after the project owner asked what a run and its shared symmetries are, the terms were
tightened: a run includes the stations that end it, runs are found side by side and stop where the
continuity leaves nothing to work out, and a shared symmetry is one every station of the run has.*

*Re-posed 2026-12-15: every measurement repeated with the lengthwise rule OQ-DES-OML56 decided
(least jerk, then least bending), and alternative 1's claim to be OpenVSP's surface removed, since
that rule departs from OpenVSP wherever a control is blank.*

*Re-posed 2026-12-16: alternative 3 restated after OQ-DES-OML20 made a station's named symmetry a
tie on entered values, as in OpenVSP; forcing solved values to it is now a second meaning, which
the alternative says. The measurements and the recommendation are unchanged.*

*Re-posed 2026-12-16: the opening restated at the project owner's request, who asked why a blank
control would be assumed to enforce anything. It does not; the question is whether §3.4 item 7's
existing promise of roundness is withdrawn for blank controls or kept by adding a constraint. The
alternatives, measurements and recommendation are unchanged.*

**Alternatives**

1. **Accept it: a span keeps only the symmetries its whole run shares.** Item 7 restated to the
   stations shaping the span, its own two where their controls are set; the surface is the decided
   lengthwise rule's, with nothing added. A designer who wants a span exactly round sets that
   circle's controls.
2. **Force it: each blank circle's worked-out values made the same all the way round.** Item 7 stands
   as written, but the surface is no longer the decided rule's, moving the next span, toward the
   square, by up to 0.78 mm, 30 times the out-of-roundness removed.
3. **Accept it, except at a station that names its own symmetry**, whose worked-out values are forced
   to it. Lets a designer keep a symmetry through a blank run, but gives a named symmetry a second
   meaning beside OpenVSP's tie on entered values, and adds to the difference from OpenVSP.

**Recommendation**

Alternative 1: leaving a control blank asks for the smoothest surface the continuity allows, which is
not perfectly round short of the square, and a designer who needs a span round can set the circle's
controls.

**Evidence**

*2026-12-15.* Today's nose was lofted on the whole ring, with no symmetry cell, by OQ-DES-OML31's
prototype of its recommended solve (the production loft taking its derivatives from the solve) with
the decided lengthwise rule, with
the controls set or blank as in the table above
([oml42_run_symmetry.csv](../data/oml42_run_symmetry.csv)). The span between the two circles was
compared with a surface of revolution: each point's distance from the axis against the right side's
middle line at the same position along the body. The whole surface was compared with its own image
in each mirror plane. For alternative 2, each blank circle's derived lengthwise derivatives were
replaced by their average around the circle; since each span is a quintic Hermite in its own
lengthwise parameter, the surface's movement is exactly the Hermite basis times that change, and it
was evaluated on 101 points along each span and every sampled point around it. The first
measurement used the prototype's earlier lengthwise rule; the decided rule changes the sizes (the
every-blank case from 0.123 mm to 0.102 mm) but not whether the departure occurs, since it also
couples every station of a run
([oml_loft.md §6.5](../algorithms/oml_loft.md#65-which-conditions-reach-which-spans)). The solve
kept all three mirror planes exactly in every case.

| Controls | Out of round, alternative 1 | Movement for alternative 2, circle to circle | Circle to square |
| --- | --- | --- | --- |
| The 85 mm circle blank | 0.0181 mm | 0.011 mm | 0.55 mm |
| Every control blank | 0.102 mm | 0.060 mm | 0.78 mm |

*2026-12-18.* Re-measured on the loft built by IP-OML-34. The figures above counted a span's length
by the move of its center alone; the rule OQ-DES-OML32 decided combines that with the change in half
width, which on the nose's first span is the larger part. With center-only lengths the built loft
reproduces the figures above. With the decided rule the span is out of round by more, and forcing it
round would move the surface by more
([oml42_run_symmetry.csv](../data/oml42_run_symmetry.csv)):

| Controls | Out of round, alternative 1 | Movement for alternative 2, circle to circle | Circle to square |
| --- | --- | --- | --- |
| The 85 mm circle blank | 0.157 mm | 0.093 mm | 1.11 mm |
| Every control blank | 0.469 mm | 0.278 mm | 1.06 mm |

**Decision**

Alternative 1, as recommended. §3.4 item 7 is restated: a span keeps every symmetry that all the
stations shaping it share. Where both its stations set their controls, those are its own two
stations, as before; where a control is left blank, they are every station of that side's run, its
end stations included. A symmetry that only some of them have is not kept in general, and the
worked-out values are used as solved. A named station symmetry does not constrain the solve.

**Rationale**

The project owner's: leaving a control blank imposes no constraint, so nothing should be assumed to
be enforced through it; a designer who wants a constraint sets it.

**Caveats**

- A span between two circles in a run that reaches a square is not exactly round: up to 0.469 mm on
  today's nose with every control blank (0.102 mm when decided; re-measured 2026-12-18 under the
  decided span lengths, see Evidence). Setting a circle's controls ends the run there and makes
  the span round again.
- Measured on today's nose only, with the solve OQ-DES-OML31 decided the same day; the sizes depend
  on that solve, not on whether the departure occurs.

**Where it is recorded**

- The rule: [§3.4](#34-requirements-on-the-solid) item 7.
- The work: IP-OML-34 in [the plan](../implementation/oml.md).
- The data: [oml42_run_symmetry.csv](../data/oml42_run_symmetry.csv).

### OQ-DES-OML43 — How the definition holds OpenVSP's copies of a body across a plane or around an axis — RESOLVED 2026-12-15

**Problem**

OpenVSP's component symmetry (`Sym_Planar_Flag`; `Sym_Axial_Flag` with `Sym_Rot_N`) adds copies of a
whole component reflected in a plane or rotated about an axis, with no requirement that the
component be symmetric itself; it is how twin intake ducts converging on one engine are drawn. The
definition had no field for copies, unlike its mirror planes, which state the body's own symmetry,
and the import dropped them without a message, so a duct converging to the center plane with its
copy imported as one duct, against §2.1's lossless read.

![a duct off the center plane, its copy, and the two meeting at the engine face](img/oml_layout/copy_symmetry.svg)

**Alternatives**

1. **Hold the copies, and build and fuse them.** A field separate from the mirror planes, one to one
   with OpenVSP's flags; FreeCAD makes each copy exactly from the finished body and fuses them. The
   definition holds what OpenVSP holds and the solid is the whole shape; the OML is then no longer
   always one loft, so the cowls must take a fused solid.
2. **Hold the copies, build only the body.** Round-trips and keeps the OML one loft, but the solid
   is not the whole shape and a junction such as a shared engine face is not formed.
3. **Expand the copies into separate definitions on import.** Each file stays one body; the link
   between copies is lost and nothing fuses them.
4. **Do not hold copies.** The import refuses them, and twin bodies are drawn by hand.

**Recommendation**

Alternative 1: the only one in which the definition holds what OpenVSP holds and the solid is the
shape it describes, junction included; how the cowls take a fused OML to be decided in cowl.md.

**Evidence**

*2026-12-15.* OpenVSP 3.50.5's component symmetry was exercised through its API, the import was run
on models that set it, and fused bodies were built in FreeCAD 1.1.3
([oml43_copy_symmetry.csv](../data/oml43_copy_symmetry.csv),
[cw44_fused_oml.csv](../data/cw44_fused_oml.csv)).

| Case | Result |
| --- | --- |
| Fuselage with the XZ copy | Two surfaces in OpenVSP; the `.vsp3` records the flag |
| Centered fuselage, or a duct converging to the center plane, with the XZ copy | Imported with no message; the copy lost |
| Today's tail as a duct converging to the center plane, fused with its copy | Valid, 1 solid, 18 faces, 870,016 mm³; twice the duct less the overlap to $7 \times 10^{-4}$ mm³ |
| A round duct fused with its copy | Valid and exactly symmetric about the copy's plane, but crossing it 38.8° off square where the two meet |

**Decision**

Alternative 1, hold the copies, and build and fuse them, as recommended. The definition gains a
field for copies across planes and around an axis, separate from its mirror planes, which the
import and the export carry both ways; FreeCAD builds the body from its symmetry cell by its mirror
planes as before, makes each copy exactly from the finished body, and fuses them. Both
constructions are kept: mirror planes constrain the stations and let the body be built as a cell,
and copies are OpenVSP's mirror-and-union.

**Rationale**

The project owner: both are needed, OpenVSP's mirror-and-union construction and the mirroring that
enforces mirror constraints on the stations and builds symmetry cells. Their example: a duct side
symmetric up and down within itself (a mirror plane, built as a cell), copied across the center
plane to make the pair, the two converging on one engine, with a body of revolution from there to
the tailpipe.

**Caveats**

- A copy's plane is a plane of symmetry of the fused solid but not a mirror plane: the surface
  crosses it at a crease where body and copy meet (38.8° off square on two round ducts). Given as a
  mirror plane it is refused by the loft, though with a message that does not name the cause.
- The example's body of revolution is a separate component fused along the body. A definition
  holds several such segments, each with its own copies ([OQ-DES-OML44](#open-questions),
  decided 2026-12-15); a specific body-of-revolution constraint is
  [OQ-DES-OML45](#open-questions).
- How the cowls take a fused OML is [OQ-DES-CW44](cowl.md#open-questions).
- Only copies in the model's own frame are held; one in a parent component's frame
  (`Sym_Ancestor`) is refused.
- Until the copies are built, the import refuses a model that sets them (IP-OML-37).

**Where it is recorded**

§2.1 (what the definition holds), §3.2 (how copies are built), §4 and §5 (the import and the
export); [oml43_copy_symmetry.csv](../data/oml43_copy_symmetry.csv) and
[cw44_fused_oml.csv](../data/cw44_fused_oml.csv); plan items IP-OML-37 to IP-OML-40.

### OQ-DES-OML44 — Should a definition hold several segments, each its own loft, fused along the body? — RESOLVED 2026-12-15

**Problem**

A definition was one loft, a single sequence of stations, so it could not hold a shape whose
make-up changes along the body. The project owner's example is twin intake ducts, each symmetric
up and down and the pair made by copying one across the center plane, which converge on one
engine, with a body of revolution from there to the tailpipe. OpenVSP draws such a shape as
several components whose surfaces overlap. FreeCAD was measured to build the example, fused, as
one valid solid.

*Posed 2026-12-15, at the project owner's request, who expects yes but asked that it be
investigated before deciding.*

**Alternatives**

1. **One definition file holds several segments, fused where they overlap.** Each segment has its
   own stations, mirror planes and copies, and is one OpenVSP fuselage component. The whole shape
   is in one file, but the format grows a level, and the fused solid has creases where segments
   meet.
2. **One file per segment, and an assembly file that lists them.** The definition format does not
   change, but one shape is spread over files that must move together.
3. **Segments that meet end to end at a shared plane.** Each segment's extent is explicit, but
   wherever the outlines differ at the plane the joint is a flat step (5,936 mm² on the example),
   so two ducts cannot blend into one round body.
4. **No segments.** Nothing changes, and the example cannot be an OML.

**Recommendation**

Alternative 1: one shape in one file, one to one with an OpenVSP model of several components, each
segment keeping its own construction, and measured to build the example as one valid solid.

**Evidence**

*2026-12-15.* The round duct, its copy and the body of revolution, built by the production loft
and fused in FreeCAD 1.1.3, made one valid solid of 55 faces and 1,480,059.5 mm³, symmetric about
y = 0. Cut to abut at x = 40 mm instead, the joint was a 5,936 mm² step
([oml44_segments.csv](../data/oml44_segments.csv)).

**Decision**

Alternative 1, as recommended. A definition is a list of one or more segments. Each segment holds
what one OpenVSP fuselage component holds (stations, cross-sections, loft controls, analysis
tessellation and copies) and its own mirror planes; the definition's name and limits are the
whole shape's. The builder builds each segment with its copies, as one body is built today, and
fuses them all. The import reads each component of the OML as a segment, and the export writes
each segment as one.

**Rationale**

The project owner chose alternative 1 after the investigation, having expected yes before it. No
other reason was given; the recommendation's reasons are inferred to be theirs.

**Caveats**

- Which components of a `.vsp3` the import reads as one OML's segments is open
  ([OQ-DES-OML46](#open-questions)). Today's file holds four fuselages, which are separate shapes,
  not segments of one.
- Where segments meet, the surface has creases; how the cowls take them is
  [OQ-DES-CW44](cowl.md#open-questions).
- Whether a segment may declare itself a body of revolution is [OQ-DES-OML45](#open-questions).
- The definition file keeps no one-loft form: today's nose and tail become one segment each
  (IP-OML-41).

**Where it is recorded**

§2.1 (segments), §3.2 (how they are built), §4 and §5 (the import and the export);
[oml44_segments.csv](../data/oml44_segments.csv); plan items IP-OML-41 to IP-OML-43.

### OQ-DES-OML45 — Which construction builds a body of revolution, whether a segment or the whole body? — RESOLVED 2026-12-15

**Problem**

Rotational symmetry could not be stated: a round body was circles with equal controls, built from
the cell of its mirror planes, with nothing recording or checking that it was meant to be round,
and with roundness lost where its controls were blank. OpenVSP also has a body-of-revolution
component, which sweeps one cross-section around an axis. The project owner decided that a segment
may be a body of revolution, built the same way whether it is one segment or the whole body; the
question left was which construction. The two candidates differ in what the designer writes: a run
of circles gives the outline along the axis as radius values at stations with the loft's curve
between them, and a revolved cross-section gives it as one curve drawn whole. Neither builds every
shape the other does.

*Posed 2026-12-15, at the project owner's request, who expects yes but asked that it be
investigated before deciding.*

*Re-posed 2026-12-15: alternative 3 widened to all three of OpenVSP's modes, alternative 5 (both
kinds) added, and what each kind can build compared, on the project owner's question whether
alternative 1 builds every shape alternative 3 does. It does not.*

*Re-posed 2026-12-15: narrowed to the construction. The project owner decided that a segment may
be a body of revolution, built by the same construction whether it is a segment or the whole
body; the alternative of no declaration was removed, and the alternative of both kinds
renumbered from 5 to 4.*

**Alternatives**

1. **A declared run of circles, checked and built by revolving.** Stations of circles on the axis,
   each with its loft controls, declared round, refused if not, and the loft's outline revolved.
   It keeps the loft's controls and joins a lofted run smoothly, but only approximates circular and
   elliptical outlines and cannot make an overhanging outline or a ring.
2. **Declared and checked, but built as today**, from the cell of its mirror planes: no second
   build path, but 34 faces where 4 do, and the same shapes as alternative 1.
3. **A revolved cross-section**, one to one with OpenVSP's body-of-revolution component: one
   section, a mode and a position. Spheres, spheroids, overhangs and rings exactly, but a second
   kind of segment that joins a lofted one only along a crease.
4. **Both alternatives 1 and 3.** Every shape either builds, at the cost of both constructs.

**Recommendation**

Alternative 4, since neither kind covers the other.

**Evidence**

*2026-12-15.* Built in FreeCAD 1.1.3 and probed in OpenVSP 3.50.5
([oml45_revolution.csv](../data/oml45_revolution.csv), [oml45_reach.csv](../data/oml45_reach.csv)).
A body of three circles built from cells (34 faces) and by revolving its outline (4 faces) had the
same volume and no symmetric difference. Every shape OpenVSP's body-of-revolution component makes
was built exactly by revolving its section. A run of circles came within 0.245 mm of a 100 mm
sphere with 2 spans and 0.007 mm with 16, built a step exactly, and was refused for an outline that
turns back.

**Decision**

Alternative 4, as recommended: both kinds, as §3.9 describes. The project owner added a
requirement for alternative 3: besides the definition's own section types, the revolved
cross-section takes airfoils, at a minimum NACA airfoils and airfoils given as a table of
coordinates. A table must become a smooth curve that at least keeps the required continuity and
has no undulations that would be a problem for the boundary layer, so alternative 3 is a
substantial task, not a revolve of an existing section.

**Rationale**

The project owner agreed that both kinds are necessary. The airfoil requirement is theirs: the
bodies a revolved section suits (spinners, pods, nacelles, duct rings) are drawn as airfoils.

**Caveats**

- Which airfoil types the revolved cross-section takes, and how each is built, is
  [OQ-DES-OML47](#open-questions); how a table becomes a smooth curve is
  [OQ-DES-OML48](#open-questions).
- Blank controls in a round run of circles are built since IP-OML-34.
- OpenVSP's other body components (pod, ellipsoid, stack, Cobra) are not covered:
  [OQ-DES-OML49](#open-questions).

**Where it is recorded**

§2.1 (segments) and §3.9 (the two kinds, with their figures);
[oml45_revolution.csv](../data/oml45_revolution.csv), [oml45_reach.csv](../data/oml45_reach.csv);
plan items IP-OML-45 to IP-OML-48.

### OQ-DES-OML46 — Which components of an OpenVSP model the import reads as one OML's segments — RESOLVED 2026-12-15

**Problem**

An OML may be several segments, each one OpenVSP fuselage component, fused along the body. A
`.vsp3` can hold many components, not all of them one OML's: today's model holds four fuselages,
of which the nose and the tail are separate OMLs and the other two are not OMLs. The import needed
a way to know which components are one OML's segments, and the export a way to mark them. Today's
model groups nothing; OpenVSP's sets and parent links both survive a save and a reload.

*Posed 2026-12-15, found while closing OQ-DES-OML44.*

**Alternatives**

1. **Named at import.** The import takes a list of component names, each with its mirror planes,
   and writes one segment per component, named after it; the export writes each segment as a
   component of that name. The smallest change and works on any model, but a re-import needs the
   names again and OpenVSP shows no grouping.
2. **An OpenVSP set.** The components in one user set are the segments. The group is visible in
   OpenVSP, but there are only twenty sets, also used for analysis work.
3. **A parent and its children.** The link means attachment in OpenVSP and ties the segments'
   positions together.
4. **One OML per file.** Today's model would import as one body of four segments.

**Recommendation**

Alternative 1: the import's interface as it is, with one name becoming a list, and the grouping
recorded in the definition file beside the mirror planes, which are the same kind of fact.

**Evidence**

*2026-12-15.* Today's model was read through OpenVSP 3.50.5's API, and a model of three fuselages
in a renamed set and a parent link was written and read back
([oml46_component_grouping.csv](../data/oml46_component_grouping.csv)). Today's model groups
nothing; the set and the link both survived the file.

**Decision**

Alternative 1, as recommended. The import is given a list of component names, each with its mirror
planes, and writes one definition with a segment for each, named after its component; the export
writes each segment as a component of that name. Nothing in the `.vsp3` marks the group.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- Importing a model again after editing it in OpenVSP needs the names again, as it already needs
  the mirror planes.

**Where it is recorded**

§2.1 (segments) and §4 (the import); [oml46_component_grouping.csv](../data/oml46_component_grouping.csv);
plan item IP-OML-43.

### OQ-DES-OML47 — Which airfoil sections a revolved cross-section takes, and how each is built — RESOLVED 2026-12-15

**Problem**

A revolved cross-section must take airfoils, at a minimum NACA airfoils and coordinate tables. FreeCAD
builds exactly only polynomial and rational curves. Writing x = s², where x is the position along
the chord, makes the symmetric NACA thickness forms, CST, biconvex and wedge exact, while cambered
NACA airfoils and the VKT are not, and are built as the approximated class (§3.5). OpenVSP 3.50.5
has eleven airfoil types, some of which it builds from points rather than formulas.

*Posed 2026-12-15, at the project owner's request when deciding OQ-DES-OML45.*

**Alternatives**

1. **Every OpenVSP airfoil type.** Each of the eleven, exact where its formula allows, the
   approximated class where not, the 6-series from its coordinates as a table. Any OpenVSP airfoil
   imports, at the most work.
2. **Every type with a formula, plus tables.** All but the 6-series, which is given as a table and
   refused on import.
3. **The NACA 4-digit and tables.** The minimum; every other type refused on import.

**Recommendation**

Alternative 2, leaving out only the 6-series, which has no formula and for which a table can stand
in.

**Evidence**

*2026-12-15.* The eleven types were read from OpenVSP 3.50.5's source and Code-Eli, and measured
through OpenVSP's API and in numpy ([oml47_airfoil_sections.csv](../data/oml47_airfoil_sections.csv)).
The NACA 0012 thickness built in s was within 8 × 10⁻¹⁷ of the chord of its formula; a cubic
B-spline in s fits the NACA 2412 within 1.2 × 10⁻⁴ of the chord with 8 poles and 7.3 × 10⁻⁶ with
24.

**Decision**

Alternative 1, which differs from the recommendation in taking the 6-series. Every OpenVSP airfoil
type, cambered or not: the NACA 4-digit, modified 4-digit, 5-digit, modified 5-digit, 16-series and
6-series, the biconvex, the wedge, CST and VKT, and coordinate tables. Cambered NACA 4- and 5-digit
airfoils are required. Each airfoil is built from its published definition, not from OpenVSP's
algorithm; OpenVSP's version is checked against the publication. The 6-series, which the NACA
reports give only as ordinates computed by conformal mapping, comes from the published Fortran
routine (Ladson, Brooks, Hill and Sproles, NASA TM-4741, 1996), adapted, and is built in FreeCAD
from its points by the table construction (§3.10).

**Rationale**

The project owner's: a table route is decided anyway, so there was no reason to leave the
6-series out, and it is wanted. The NACA airfoils are standard published equations, which OpenVSP's
should match, so the project builds from those and need not copy OpenVSP's algorithm. When wings and
tail surfaces are added later in the roadmap they will need all of these airfoils, and coordinate
sets read from online airfoil databases, so the airfoil construction serves more than bodies of
revolution.

**Caveats**

- Where the publications leave a choice (a sharp trailing edge, a modified 4-digit's maximum
  thickness away from the tabulated positions) or OpenVSP departs from them, which shape is built
  is [OQ-DES-OML50](#open-questions).
- OpenVSP builds the biconvex from 21 points and the VKT from 101, not from their formulas; how far
  those are from the formulas was not measured.
- OpenVSP closes a 6-series trailing edge by averaging its upper and lower end points; the
  published routine does not.

**Where it is recorded**

§3.10 (airfoil sections); [oml47_airfoil_sections.csv](../data/oml47_airfoil_sections.csv),
[oml50_naca_published.csv](../data/oml50_naca_published.csv); plan items IP-OML-48 to IP-OML-51.

### OQ-DES-OML48 — How a table of airfoil coordinates becomes a smooth curve — RESOLVED 2026-12-15

**Problem**

A table's points carry rounding and digitizing noise, and a curve forced through every point
carries it as waviness: extra curvature extrema, where the pressure along the surface rises and
falls locally and can trip or separate the boundary layer. The construction had to keep the OML's
continuity and avoid such undulations. OpenVSP's own curve, C1 through every point, had 37 to 98
curvature extrema on three of its example tables where the exact NACA 0012 has 1.

*Posed 2026-12-15, at the project owner's request when deciding OQ-DES-OML45.*

**Alternatives**

1. **OpenVSP's curve**, C1 through every point: the same curve as OpenVSP's, but curvature jumps
   at every point.
2. **A C2 spline through every point**: keeps every point, 6 to 12 extrema on the examples, the
   table's waviness kept.
3. **Faired to a stated tolerance**: the curve that changes its curvature least within a stated
   distance of every point; within 10⁻³ of the chord the NACA 0012 table returned to one extremum.
   The tolerance must be chosen, and only a third-derivative penalty was tried.
4. **A CST fit** of a stated degree: exact in FreeCAD and in OpenVSP, few extrema, but the distance
   to the points is not controlled (1.5 × 10⁻³ of the chord on Clark Y at degree 6).
5. **Interpolate and report**: alternative 2, with the curvature extrema reported for the designer
   to correct.

**Recommendation**

Alternative 3 with alternative 5's report, provisionally, pending a curvature-based fairing and a
default tolerance measured on more tables.

**Evidence**

*2026-12-15.* Measured on the upper surfaces of OpenVSP 3.50.5's `n0012.dat`, `clarky_Lednicer.dat`
and `e205_Selig.dat` ([oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv)); §3.10 gives the
results.

**Decision**

Alternatives 1 to 4, all as options: a table section names its construction, OpenVSP's C1 curve, a
C2 spline through every point, a fairing within a stated tolerance, or a CST fit of a stated
degree. This differs from the recommendation, which chose one construction.

**Rationale**

The project owner's decision; no reason was given. Inferred: the constructions trade fidelity to
the points against smoothness differently, and which trade suits a table depends on the table and
its use.

**Caveats**

- Whether a table must name its construction or has a default, and the defaults of the fairing's
  tolerance and the CST fit's degree, are [OQ-DES-OML51](#open-questions).
- How the fairing is computed, a penalty on the third derivative as measured or one on the change
  of curvature itself, is [OQ-DES-OML52](#open-questions).
- Alternative 5's report was not chosen; nothing reports the curvature extrema of a built table.
- OpenVSP passes its own C1 curve through an exported table, so OpenVSP's surface has curvature
  jumps whatever construction FreeCAD uses, except a CST fit, which is exported as OpenVSP's CST
  type.

**Where it is recorded**

§3.10 (airfoil sections); [oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv); plan item
IP-OML-50.

### OQ-DES-OML49 — Which of OpenVSP's other body components the import and export handle — RESOLVED 2026-12-15

**Problem**

OpenVSP has body components besides the fuselage and the body of revolution: the pod (two cubic
Bézier spans revolved), the ellipsoid (a sphere scaled by three radii), the stack (a fuselage whose
sections are each placed relative to the one before) and the Cobra (superellipse ribs whose
exponents vary along the body, with no exact form). The import, written for fuselages, passed
several of them without a message or failed for the wrong reason.

*Posed 2026-12-15, found in the survey of OpenVSP's construction options made while deciding
OQ-DES-OML45.*

**Alternatives**

1. **Refuse them**, naming the component: no new work, but such models must be redrawn.
2. **Convert where exact**: a pod to a revolved cross-section, a two-radius ellipsoid to a revolved
   ellipse, an unrotated stack to a fuselage; the export then writes a different kind back.
3. **Native kinds**: each component its own kind of segment holding OpenVSP's parameters, built
   exactly (the Cobra as the approximated class) and exported as the same component; four more
   kinds to build and test.
4. **Convert where exact, and a native kind where no conversion exists**: alternative 2 plus a
   native three-radius ellipsoid.

**Recommendation**

Alternative 1 for now, since no model the project uses holds these components, with alternative 2
when one does.

**Evidence**

*2026-12-15.* OpenVSP 3.50.5's surfaces were compared with their exact forms: a pod within
1.6 × 10⁻⁴ m of its Béziers revolved, an ellipsoid within 3.5 × 10⁻⁴ of its equation, an unrotated
stack identical to a fuselage; FreeCAD 1.1.3 built a three-radius ellipsoid as a sphere scaled
unevenly within 8.9 × 10⁻¹⁶ of its equation; and the import was run on each
([oml49_openvsp_components.csv](../data/oml49_openvsp_components.csv)).

**Decision**

Alternative 3 for the pod, the ellipsoid and the Cobra, which differs from the recommendation: each
is a kind of segment of its own, holding OpenVSP's parameters, read and written as the same
component (§3.11). The pod and the ellipsoid are built exactly. The Cobra, which no FreeCAD curve
represents exactly, is defined in the definition by what it means, its formula, and built from that
formula as the approximated class (§3.5). The stack is not decided: the project owner asked what it
is, and it is re-posed, with that explained, as [OQ-DES-OML53](#open-questions).

**Rationale**

The project owner's: all of these shapes should be supported, and where FreeCAD cannot draw one
exactly, the definition must say what the shape actually means so that the path from the
definition file to FreeCAD builds that meaning. Inferred from "define what they actually mean in
our TOML": the definition holds each component as itself, which is alternative 3, rather than
converting it to another kind.

**Caveats**

- The stack is [OQ-DES-OML53](#open-questions).
- The Cobra's tolerances are the approximated class's (§3.5), decided 2026-12-16
  ([OQ-DES-OML58](#open-questions)).
- Until each kind is built, the import refuses it, naming it (IP-OML-44).

**Where it is recorded**

§3.11 (other OpenVSP bodies), §4 (what the import refuses meanwhile);
[oml49_openvsp_components.csv](../data/oml49_openvsp_components.csv); plan items IP-OML-44 and
IP-OML-53 to IP-OML-55.

### OQ-DES-OML50 — Which NACA shape is built where the published definitions leave a choice or OpenVSP departs from them — RESOLVED 2026-12-15

**Problem**

NACA airfoils are built from the NACA reports, but the reports do not define everything OpenVSP
offers, and OpenVSP fills the gaps with choices of its own: a sharp trailing edge (OpenVSP's
default, 1.25 × 10⁻³ of the chord from the published blunt edge), a modified 4-digit's d₁ (tabulated
only at five positions of maximum thickness; OpenVSP uses its own fit everywhere, 1.0 × 10⁻⁵ to
5.8 × 10⁻⁵ from the table at those five), a leading-edge index between whole numbers, and a 5-digit
mean line, which OpenVSP solves exactly from the reports' equations where the reports tabulate
rounded values (up to 3.0 × 10⁻⁴ apart). Where the reports speak, OpenVSP matches them within
3.3 × 10⁻⁶.

*Posed 2026-12-15, found while measuring OpenVSP's NACA airfoils against the published equations
for OQ-DES-OML47.*

**Alternatives**

1. **Published values only**, everything else refused: strictly published, but OpenVSP's default
   sharp edge is refused, and the table's rounded 5-digit values are 3.0 × 10⁻⁴ off their own
   equations.
2. **Published equations solved exactly, tables only where there is no equation**, the rest
   refused: the 5-digit agrees with OpenVSP for any p, but sharp edges and modified 4-digit
   sections off the five tabulated positions are refused.
3. **Alternative 2, with OpenVSP's choices where the reports are silent**, each recorded as
   OpenVSP's extension: every OpenVSP NACA section imports, but d₁ jumps at the five tabulated
   positions (0.31610 beside m = 0.4, 0.315 at it).
4. **Alternative 2, with published extensions from outside the NACA reports** (the −0.1036 closed
   edge, Riegels' d₁): every shape has a published source, but an imported OpenVSP sharp edge
   changes shape by 3.8 × 10⁻⁴, and Riegels' d₁ is 1.75 × 10⁻³ off the table at m = 0.6.

**Recommendation**

Alternative 3: the reports define the airfoil where they speak, and where they are silent the shape
the designer made in OpenVSP is kept and labeled as OpenVSP's.

**Evidence**

*2026-12-15.* OpenVSP 3.50.5's NACA curves were compared with the published equations, and
Riegels' d₁ with the table and OpenVSP's fit
([oml50_naca_published.csv](../data/oml50_naca_published.csv)).

**Decision**

Alternative 3, as recommended. A NACA airfoil follows the NACA reports wherever they define it:
the 4- and 5-digit forms with blunt trailing edges, the 5-digit mean line's m and k₁ solved exactly
from the reports' equations for any position p, and the modified 4-digit with the reports' d₁ at
m = 0.2, 0.3, 0.4, 0.5 and 0.6 and a whole leading-edge index. Where the reports are silent the
airfoil is OpenVSP's, and the definition records it as OpenVSP's extension, not NACA's: a sharp
trailing edge by OpenVSP's re-solve of the five thickness coefficients, d₁ by OpenVSP's fit at any
other m, and the leading-edge radius interpolated between indices 8 and 9.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- At the five tabulated positions the project's modified 4-digit and 16-series airfoils are the
  published ones, up to 5.8 × 10⁻⁵ of the chord (0.006 mm on a 100 mm chord) from OpenVSP's, which
  the equivalence check (§6) will report.
- OpenVSP's extensions are documented only in its source (Code-Eli's
  `four_digit_thickness.hpp` and `four_digit_mod_thickness.hpp`); §3.10 records them.

**Where it is recorded**

§3.10 (airfoil sections); [oml50_naca_published.csv](../data/oml50_naca_published.csv); plan items
IP-OML-48 and IP-OML-52.

### OQ-DES-OML51 — Whether a table section must name its construction, and the constructions' defaults — RESOLVED 2026-12-15

**Problem**

A table section is built by one of four constructions (OpenVSP's C1 curve, a C2 spline through every
point, a fairing within a stated distance, a CST fit of a stated degree), which give different shapes
from the same points: on the NACA 0012 table, 86, 10, 1 to 9 and 1 to 3 curvature extrema where the
exact shape has 1. A default would pick one of these trades silently. The import must write
OpenVSP's curve whatever the default, since that is what OpenVSP draws.

*Posed 2026-12-15, found while closing OQ-DES-OML48.*

**Alternatives**

1. **No default**: every table section names its construction, and the fairing its distance and
   the CST fit its degree; one more key or two per section.
2. **The C2 spline by default**: needs no parameter, but keeps the table's waviness.
3. **The fairing within 10⁻⁴ of the chord by default**: removes most waviness on a clean table, but
   moves the designer's points unasked.
4. **OpenVSP's curve by default**: the default would be the construction that fails the OML's
   continuity.

**Recommendation**

Alternative 1: each default gives up fidelity to the points or smoothness without saying so.

**Evidence**

*2026-12-15.* From OQ-DES-OML48's measurement
([oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv)).

**Decision**

Alternative 1, as recommended. A table section names its construction, and the fairing its
distance and the CST fit its degree; a definition file that omits one is refused, naming the
section. The import writes OpenVSP's C1 curve for a `.vsp3` file airfoil.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- How the fairing measures the change of curvature is [OQ-DES-OML52](#open-questions).

**Where it is recorded**

§3.10 (airfoil sections); plan item IP-OML-50.

### OQ-DES-OML52 — How a table section is faired — RESOLVED 2026-12-15

**Problem**

One construction for an airfoil table is a fairing: the curve that changes its curvature least
while staying within a stated distance of every point. "Changes its curvature least" can be
measured in more than one way, each giving a different curve, and the choice decides how many
ripples (curvature extrema beyond the shape's own) a faired section keeps, and at what cost.

*Re-posed 2026-12-15: the measure measured for OQ-DES-OML48, and posed as alternative 1, penalizes
the curve's third derivative in its chord-length parameter, not the third derivative y‴ of the
airfoil's ordinate in x as the earlier posing said; along the arc that is close to κ′² + κ⁴. The
earlier posing's drawback for it, that it measures the wrong quantity at the nose, does not
hold, and is removed. All three alternatives are now measured.*

**Alternatives**

1. **A third-derivative penalty**: a cubic B-spline with a single knot at every point, minimizing
   the integral of $\lvert\mathbf{P}'''(u)\rvert^2$ in the chord-length parameter $u$. Linear,
   solved directly in milliseconds, and curvature-continuous; κ′ steps at the knots. It left no more
   curvature extrema than alternative 2 in any case measured, and fewer in four of nine.
2. **A curvature-variation penalty**: a quintic B-spline minimizing the integral of κ′² along the
   arc, so κ′ is continuous. Nonlinear: 2 to 15 s per section, its iteration not always converging
   inside the search for the weight, and more extrema than alternative 1 in four of nine cases.
3. **The bending energy**: a cubic smoothing spline minimizing the integral of κ². Removes the least
   waviness (9 extrema on the NACA 0012 within 10⁻⁴ of the chord, against 3).

**Recommendation**

Alternative 1: as much waviness removed as alternative 2 or more on every table and tolerance, solved
directly and always giving an answer.

**Evidence**

*2026-12-15.* All three prototyped in scratch and run on OpenVSP 3.50.5's `n0012.dat`,
`clarky_Lednicer.dat` and `e205_Selig.dat` within 10⁻⁵, 10⁻⁴ and 10⁻³ of the chord
([oml52_fairing_measures.csv](../data/oml52_fairing_measures.csv),
[oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv)).

**Decision**

Alternative 1, as recommended. A table section that names the fairing is built as the cubic
B-spline with a single knot at every point, parameterized by chord length, that minimizes the
integral of the squared third derivative in that parameter while keeping every point within the
distance the section names; the weight is the largest that keeps every point within it.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- Every measure rounds the leading edge as the distance grows: on the NACA 0012 the faired curve's
  largest curvature is 0.96, 0.85 and 0.46 of the exact shape's within 10⁻⁵, 10⁻⁴ and 10⁻³ of the
  chord, so a fairing within 10⁻³ about doubles the leading-edge radius. Corrected 2026-12-18: that
  was of the upper surface drawn alone; drawn around both surfaces, as built, the nose's curvature is
  within 5 % of the exact shape's at all three (§3.10).
- The curvature's rate of change steps at every knot; only a quintic would make it continuous.

**Where it is recorded**

§3.10 (airfoil sections); [oml52_fairing_measures.csv](../data/oml52_fairing_measures.csv); plan
item IP-OML-50.

### OQ-DES-OML53 — Whether and how the definition holds OpenVSP's stack — RESOLVED 2026-12-15

**Problem**

OpenVSP's **stack** places each cross-section from the one before it, by three offsets (`XDelta`,
`YDelta`, `ZDelta`) and three rotations (`XRotate`, `YRotate`, `ZRotate`), and lofts between them
with the fuselage's loft controls. So a stack can bend (an S-shaped or turning duct), turn back (a
negative `XDelta`) and, under its loop policy, close on itself (OpenVSP's flow-through nacelle
presets). The definition held stations only in parallel planes along one straight axis, and the
import failed on a stack.

![a stack's sections each placed from the one before, bent into a duct; and looped into a nacelle and its duct](img/oml_layout/stack.svg)

*Posed 2026-12-15, split from OQ-DES-OML49 when the project owner decided that question for the pod,
the ellipsoid and the Cobra and asked what a stack is.*

**Alternatives**

1. **Refuse stacks.** No new work, but a bent duct or a non-round nacelle with its duct cannot be an
   OML.
2. **Convert the stacks that are fuselages** (unrotated, stepping forward, not looped) and refuse the
   rest. Exact, but every case a stack exists for is still refused.
3. **A native stack kind.** A segment holding the chain of sections with their offsets, rotations
   and policy, exported as a stack. It is built by lofting the sections along a straight axis at
   the distances between their centers and moving each span's three rows of control points at each
   station by that station's placement; a rigid motion keeps points, vectors and weights, so the
   patches stay exact. Measured, it reproduces OpenVSP's stack as closely as the same sections are
   reproduced as a fuselage. Its open work: blank controls solved on the placed stations, mirror
   planes kept only where every placement preserves them, and the cowls' handling of a bent axis.

![a span's six rows of control points: the straight loft's rows near each station moved by that station's own offset and turn](img/oml_layout/stack_construction.svg)

**Recommendation**

Alternative 3: exact and cheap, measured equal to the fuselage baseline on bent, twisted, turned-back
and looped bodies, every one valid in FreeCAD; its open work does not change what a stack means.

**Evidence**

*2026-12-15.* OpenVSP 3.50.5's `StackGeom.cpp` and `XSec.cpp` read, five unrotated sections compared
with a fuselage ([oml49_openvsp_components.csv](../data/oml49_openvsp_components.csv)), and
alternative 3 prototyped on the production loft against OpenVSP's stack and built in FreeCAD 1.1.3
([oml53_stack_prototype.csv](../data/oml53_stack_prototype.csv)).

| Body | Fuselage baseline | Moved loft and OpenVSP's stack, both ways | FreeCAD |
| --- | --- | --- | --- |
| Bent round duct | 3.92 × 10⁻⁵ m | 3.92 × 10⁻⁵ m | valid shell |
| Twisted round duct | 3.92 × 10⁻⁵ m | 3.92 × 10⁻⁵ m | (not built) |
| Rounded-rectangle duct, bent | 9.21 × 10⁻⁵ m | 9.0 × 10⁻⁵ m | valid shell |
| Rounded-rectangle duct, twisted | 9.21 × 10⁻⁵ m | 4.4 × 10⁻⁴ m | valid shell |
| Torus, looped | 2.94 × 10⁻⁵ m | 2.94 × 10⁻⁵ m | valid closed solid |
| Nacelle with a section stepped back, looped | 1.18 × 10⁻⁴ m | 1.18 × 10⁻⁴ m | valid closed solid |

**Decision**

Alternative 3, a native stack kind, as recommended. A segment may be a stack: a chain of sections,
each with its offsets and rotations from the one before and its loft controls, and the free or loop
policy, one to one with OpenVSP's stack, read from and written to a `.vsp3` as a stack. It is built
as §3.11 sets out.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- Blank controls are solved on the placed stations, not the straight axis. Built and compared with
  OpenVSP's since (IP-OML-57): they differ where sections move sideways, as a fuselage's do by the
  solve already decided in §3.3 (§3.11).
- Twist magnifies the difference between how the loft and OpenVSP pair the points of two different
  rounded rectangles (4.4 × 10⁻⁴ m on the measured duct, against 9.2 × 10⁻⁵ m untwisted); the
  equivalence check reports it (§6).
- The cowls need no change for a stack: the interior is sliced in the cowl's print orientation,
  whatever generated the OML ([OQ-DES-CW45](cowl.md#open-questions), withdrawn).
- A fuselage's own section rotations are held and built by the same move
  ([OQ-DES-OML55](#open-questions), decided the same day).

**Where it is recorded**

§3.11 (other OpenVSP bodies) and §4 (the import);
[oml53_stack_prototype.csv](../data/oml53_stack_prototype.csv); plan item IP-OML-57.

### OQ-DES-OML54 — Whether a station may state a symmetry of its own beyond the body's mirror planes — RESOLVED 2026-12-15

**Problem**

Under the body's mirror planes each station holds only its symmetry cell's values
([OQ-DES-OML41](#open-questions)). A station can be symmetric where the body is not, as a rounded
rectangle with equal corners is top to bottom in a tail whose only plane is $y = 0$, and had no way
to say so: it wrote the equal values out and nothing kept them equal. OpenVSP holds that symmetry
as per-station settings (a rounded rectangle's radius symmetry, an edit curve's right-left
symmetry, side ties of the loft controls), which the import dropped and the export wrote off, so
after one round trip OpenVSP no longer mirrored a designer's edits.

*Posed 2026-12-15, while closing OQ-DES-OML41: its decision makes the body's mirror planes decide
each station's cell, which leaves open whether a station can name a cell of its own.*

**Alternatives**

1. **The body's planes only; the export writes OpenVSP's settings off**, as before. Nothing to
   build, but a model edited in OpenVSP can come back lopsided.
2. **The body's planes only; the export turns on the settings the planes imply.** OpenVSP keeps
   mirroring edits, measured to move nothing; a station symmetric beyond the body still cannot say
   so.
3. **A station may also name its own symmetry**, left to right, top to bottom or both, one to one
   with OpenVSP's settings, and holds only the cell its symmetry and the body's planes leave; the
   import reads the settings and the export writes them, with those the planes imply. A format
   change, and OpenVSP's defaults turn the settings on for new sections.

**Recommendation**

Alternative 3: it applies OQ-DES-OML41's rule, that a station using symmetry holds only its cell,
at the station as well as the body, and keeps OpenVSP's settings through a round trip both ways.

**Evidence**

*2026-12-15.* Today's nose and tail exported to OpenVSP 3.50.5 and the settings their planes imply
turned on: OpenVSP's surface moved 0 m; an edit curve's right-left symmetry turned on over a lopsided
point rewrote the curve by 0.354 m
([oml54_station_symmetry.csv](../data/oml54_station_symmetry.csv)).

**Decision**

Alternative 3, as recommended. A station may name its own symmetry: left to right, top to bottom, or
both, mapped one to one to OpenVSP's per-station settings. Under it, and under the body's mirror
planes, the station holds only the values of the cell the two leave together, the reader derives
the rest by reflection, and a value outside that cell is refused, as for the body's planes. The
import reads OpenVSP's settings into the station's symmetry; the export writes the station's named
symmetry together with the settings the body's planes imply.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- OpenVSP turns its settings on for new sections (a rounded rectangle's four radii equal, an edit
  curve's right-left symmetry), so an imported station carries the named symmetry OpenVSP had,
  whether or not the designer chose it; the import keeps it, since the file is read losslessly.
- The diagonal plane cannot be named at a station, since OpenVSP has no setting for it; it remains
  a body mirror plane only.
- A named symmetry does not constrain the blank-control solve: [OQ-DES-OML42](#open-questions)
  was decided on 2026-12-16 for its alternative 1, not its alternative 3.

**Where it is recorded**

§2.3 (the definition file); [oml54_station_symmetry.csv](../data/oml54_station_symmetry.csv); plan
item IP-OML-58.

### OQ-DES-OML55 — Whether a fuselage's section rotations are held — RESOLVED 2026-12-15

**Problem**

OpenVSP lets each section of an ordinary fuselage be turned about its own center by `XRotate`,
`YRotate` and `ZRotate`, applied after it is placed along the body ($M_i = T(x_i)\,R_x R_y R_z$, not
chained as a stack's placements are), for example to tilt an end section to meet a sloping
bulkhead. The definition held no rotation, so the import refused such a fuselage. The stack's
construction (OQ-DES-OML53), which moves each station's rows of control points by its rigid
placement, would build it exactly.

*Posed 2026-12-15, while closing OQ-DES-OML53, whose construction would build it.*

*Re-posed 2026-12-15: the measurement against OpenVSP's fuselage, which the posing said was
missing, is done, and the recommendation is made.*

**Alternatives**

1. **Keep refusing them.** Nothing to build, but a fuselage with a tilted section cannot be
   imported, or must be redrawn as a stack.
2. **Hold them and build them by the stack's move.** Three rotations per station, one to one with
   OpenVSP's; measured to add nothing to the unrotated difference from OpenVSP (within 3 × 10⁻⁵ m)
   except where twist magnifies the rounded-rectangle pairing difference (4.4 × 10⁻⁴ m), and every
   body valid in FreeCAD.

**Recommendation**

Alternative 2: exact by a move the stack already needs, so it costs three fields per station and no
new construction.

**Evidence**

*2026-12-15.* Round, rounded-rectangle and today's tail fuselages with sections rotated in OpenVSP
3.50.5, compared both ways with the moved loft and built in FreeCAD 1.1.3
([oml55_fuselage_rotations.csv](../data/oml55_fuselage_rotations.csv)).

**Decision**

Alternative 2, as recommended. A fuselage station may carry three rotations, one to one with
OpenVSP's `XRotate`, `YRotate` and `ZRotate`, applied about its center after it is placed; its rows
of control points are moved by that rotation as a stack's are (§3.11), and blank controls are solved
on the rotated stations. A mirror plane that a station's rotation does not map to itself is
refused, naming the station. `Spin` stays refused.

**Rationale**

The project owner chose the recommended alternative and gave no other reason; the
recommendation's reasons are inferred to be theirs.

**Caveats**

- A twisted rounded-rectangle section magnifies the difference between how the loft and OpenVSP
  pair the points of two different rounded rectangles; the equivalence check reports it (§6).
- Blank controls on rotated stations rest on the stack's solve on placed stations, which IP-OML-57 built; a
  fuselage and a stack with the same places give one surface to 10⁻¹² m.

**Where it is recorded**

§3.11 (other OpenVSP bodies); [oml55_fuselage_rotations.csv](../data/oml55_fuselage_rotations.csv);
plan item IP-OML-59.

### OQ-DES-OML56 — Which lengthwise curve the loft takes where blank controls leave a choice — RESOLVED 2026-12-15

**Problem**

Where a station's controls are left blank, the conditions on a lengthwise curve (through each
station, each set slope and curvature, each stated continuity) are met by many curves, and the loft
must take one. OpenVSP gives each span exactly as many coefficients as conditions, breaking ties by
station order; the prototype of OQ-DES-OML31 took the least fourth derivative, then the least
bending, plus an unstated condition at blank C0 sides. The analysis found that OpenVSP's surface
depends on which end comes first (1,881 of 12,544 settings of a three-span run; 4.06 mm on five
circles), and that every rule that is cubic wherever it can be passes values one way and grows
3.73 times per span where a station inside a blank run sets a value: 9.39 mm of surface for a
change of 0.1 in one curvature on nine circles. Today's nose and tail, which set every control,
were not affected.

*Posed 2026-12-15, from the project owner's request for an analysis of how minimally the loft
constrains its lengthwise curves.*

*Re-posed 2026-12-15: sensitivity added at the project owner's request, both how far a condition's
value moves the curve and which spans it reaches; least jerk and least bending added as
alternatives 5 and 6; alternatives 1 and 4 found to pass values one way and grow where a station
inside a blank run sets a value, which the first posing missed.*

**Alternatives**

1. **A fixed quintic: least fourth derivative, then least bending.** The prototype's rule without
   its C0 condition. Adds no condition and is independent of order, but matches OpenVSP in only
   1,684 of 12,544 settings and grows where a station inside a blank run sets a value.
2. **The same, with the prototype's C0 rule.** Well conditioned in every setting measured, but only
   through a condition the definition does not state; matches OpenVSP in 2,212 settings.
3. **OpenVSP's rule: fewest coefficients.** OpenVSP's surface in every setting, but dependent on
   station order and growing both at a run's ends (an influence of 885) and inside it.
4. **A fixed quintic: least degree, then least bending.** Matches OpenVSP in 10,454 settings and is
   independent of order, but grows exactly as OpenVSP does where a station inside a blank run sets
   a value.
5. **A fixed quintic: least jerk, then least bending.** The natural quintic spline through blank
   stations. Every influence decays, by 0.43 per span, and it follows a smooth body most closely;
   it matches OpenVSP in only 565 settings, off by up to 3.02 mm on the circles.
6. **A fixed quintic: least bending only.** Decays fastest, 0.27 per span, but matches OpenVSP in
   81 settings and follows a smooth body less closely than alternative 5.

**Recommendation**

Alternative 5: the only rule that adds no condition and keeps every condition's influence decaying
in every setting, at the cost of agreement with OpenVSP where controls are blank, which §2.2 already
treats as OpenVSP's departure.

**Evidence**

*2026-12-15.* OpenVSP's rule (Code-Eli's `piecewise_general_creator::create`) was transcribed and
reproduced OpenVSP 3.50.5 to 7 × 10⁻¹² m on five circles, except for a curvature set where the
slope is blank ([OQ-DES-OML33](#open-questions)); every rule's distance from it is in
[oml56_rules_on_circles.csv](../data/oml56_rules_on_circles.csv). Every setting of a three-span
run was tried ([oml56_combinations.csv](../data/oml56_combinations.csv)); growth along a run of
blank stations ([oml56_run_growth.csv](../data/oml56_run_growth.csv)), every value's influence on
nine-station runs and on nine circles
([oml56_sensitivity.csv](../data/oml56_sensitivity.csv),
[oml56_sensitivity_on_circles.csv](../data/oml56_sensitivity_on_circles.csv)), and which conditions
reach which spans, predicted from the settings and confirmed in exact arithmetic in all 48 cases
([oml56_reach.csv](../data/oml56_reach.csv)), were measured for every rule.

| Measure | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- |
| Settings matching OpenVSP, of 12,544 | 1,684 | 2,212 | all | 10,454 | 565 | 81 |
| Depends on station order | no | no | 1,881 | no | no | no |
| Largest influence, middle station sets both, rest blank | 26.5 (×3.76) | 1.07 | 26.5 (×3.76) | 26.5 (×3.76) | 1.07 | 1.01 |
| Nine circles: curvature changed by 0.1 | 9.39 mm | 0.076 mm | 9.39 mm | 9.39 mm | 0.060 mm | 0.035 mm |
| Error from a smooth line, 12 blank stations | 1.5 × 10⁻⁶ | 1.5 × 10⁻⁶ | 0.18 | 1.6 × 10⁻⁶ | 1.1 × 10⁻⁹ | 1.1 × 10⁻⁶ |

**Decision**

Alternative 5, as recommended. Where the conditions leave a lengthwise curve free, the loft takes
the quintic of least jerk, then of least bending, among the curves that meet them, and adds no
condition of its own (§3.3). Where a definition leaves a control blank, the FreeCAD surface differs
from OpenVSP's, and the equivalence check reports the difference as OpenVSP's departure (§2.2).

**Rationale**

The project owner chose the recommendation. Inferred: a designer's setting should change the surface
near the station that carries it, and by about what it asks for, which only this rule guarantees
without an added condition.

**Caveats**

OQ-DES-OML31's and OQ-DES-OML42's measurements, first made with the prototype's rule
(alternative 2), were repeated with this one the same day. A definition with blank controls, authored in OpenVSP, imports
as a surface up to a few millimeters from what its designer saw there (3.02 mm on the five circles).

**Where it is recorded**

The rule: §3.3, and its mathematics in
[oml_loft.md §6.3](../algorithms/oml_loft.md#63-a-fixed-quintic-chosen-by-an-order-of-smoothness-measures)
and [§6.4](../algorithms/oml_loft.md#64-how-far-a-conditions-value-moves-the-curve). OpenVSP's own
rule: §2.4 item 7 and
[oml_loft.md §6.1](../algorithms/oml_loft.md#61-counting-conditions-against-coefficients) and
[§6.2](../algorithms/oml_loft.md#62-one-way-propagation-in-the-fewest-coefficient-curve). Which
conditions reach which spans:
[oml_loft.md §6.5](../algorithms/oml_loft.md#65-which-conditions-reach-which-spans). The data files
linked under Evidence. Plan item IP-OML-34 builds it.

### OQ-DES-OML57 — What the construction reports where the conditions leave a lengthwise curve free — RESOLVED 2026-12-15

**Problem**

Where controls are blank, the definition's conditions leave a lengthwise curve free and the loft
chooses among the curves that meet them by a measure (OQ-DES-OML56). That choice is constrained and
always unique, but nothing said where it was made. The number of free parameters, and which spans
they touch, follow exactly from the settings; how much a free span depends on the choice of measure
needs a second solve. The two differ: a run of blank C0 stations has 24 free parameters, yet every
measure gives the same straight lines.

*Posed 2026-12-15, from the project owner's requirement that the construction detect when a curve
is insufficiently constrained.*

**Alternatives**

1. **Report nothing.** No work, but a designer cannot tell which spans their settings fixed.
2. **Report the freedom.** Per run and side the free-parameter count, and per span whether it is
   fixed or free. Exact and cheap, but freedom is not dependence on the choice.
3. **Report the freedom and the measure dependence.** As 2, plus each free span's largest distance
   from the curve a second, stated measure takes; least degree, OpenVSP's rule wherever OpenVSP's is
   independent of order. One more linear solve per run.
4. **As 3, with a warning above a tolerance.** Directs attention where the choice matters, but needs
   OQ-DES-OML24's tolerance, and flickers near it.

**Recommendation**

Alternative 3: the freedom says where the settings did not decide the curve, the dependence says
whether that matters, and either alone misleads. A warning can follow once OQ-DES-OML24 sets a
tolerance.

**Evidence**

*2026-12-15.* Seven stations with six quintic spans, in eight settings: free parameters and free
spans in exact rational arithmetic, and the largest distance per span between the least-degree and
least-jerk curves on the line $1 + 0.3\sin(2.5x)$ of unit length
([oml57_freedom.csv](../data/oml57_freedom.csv)). Every control set: 0 free. Every control set but
one station's: 2, on its two spans only, moved 8.3 × 10⁻⁷. Blank C2 run with blank ends: 14, on
every span, moved up to 4.6 × 10⁻⁵. One station setting both values inside a blank run: 12, moved up
to 5.2 × 10⁻⁴. Every station C0 and blank: 24, moved 4 × 10⁻¹⁵. Fixed spans moved exactly zero.

**Decision**

Alternative 3, as recommended. For each run and side the loft reports the number of free parameters
and, for each span, how many touch it (zero: fixed by the conditions); and for each free span, the
largest distance in mm between the surface it builds and the least-degree curve (§3.3).

**Rationale**

The project owner chose the recommendation, having asked that the construction detect a curve its
conditions do not fix.

**Caveats**

The report is information, never a refusal: blank controls are built (decided 2026-12-11). A warning
threshold waited on OQ-DES-OML24, decided 2026-12-16, which gives a tolerance one could use (0.1 % of
the body's size); adding a warning is a new decision. The second measure is least degree; a zero
shows that two measures agree, not that every measure would.

**Where it is recorded**

The report: §3.3. How the free parameters and fixed spans follow from the settings:
[oml_loft.md §6.6](../algorithms/oml_loft.md#66-which-spans-the-conditions-fix). The data:
[oml57_freedom.csv](../data/oml57_freedom.csv). Plan item IP-OML-34 builds it.

### OQ-DES-OML58 — What distance and curvature tolerances an approximated section is fitted to — RESOLVED 2026-12-16

**Problem**

Sections with no exact NURBS form (the superellipse, the cambered NACA airfoils, the Kármán–Trefftz
airfoil, the Cobra) are built as C2 B-splines fitted to their formula within a distance and a
curvature tolerance, whose values were never set. OQ-DES-OML24 gave the reference, the body's size,
and a station limit of 0.02 % of it to share with OpenVSP, but no curvature counterpart. Three
properties of the formulas shaped the answer: a superellipse with $n > 2$ has zero curvature at its
axes, so a tolerance relative to the local curvature cannot be met there; a cambered 4-digit's
curvature steps at maximum camber, which the C2 fit smooths, as intended for aerodynamics; and an
airfoil bends hard only at its nose, so over 74 % of the NACA 2412's length its curvature is below
1 % of its largest.

*Re-posed 2026-12-16: the alternatives restated in plain terms at the project owner's request, with
the terms defined. Restating them found that alternative 1's curvature allowance is larger than the
curvature itself over 74 % of the NACA 2412, and that fits meeting alternatives 1 and 2 can carry
curvature wiggles the formula does not have. Alternative 4, which checks for those wiggles, was
added and measured, and the recommendation moved to it.*

*Re-posed 2026-12-16: the curvature step reframed. The project owner pointed out that the C2 fit's
smoothing of the step is wanted, for aerodynamics, not a miss to exempt; the alternatives now
require the fit to smooth a step without wiggles, and how the fits smooth it was measured.*

**Alternatives**

Every alternative required a step in the formula's curvature to be smoothed with no curvature
extremum the formula lacks there.

1. **The fit within a tenth of the station limit (0.002 % of the body's size); its curvature error
   within 1 % of the largest curvature.** Met by every section measured with 24 to 64 poles, but the
   allowance exceeds the curvature over 74 % of the 2412, and fits meeting it wiggled.
2. **10⁻⁶ of the size and 0.1 % of the largest curvature.** Tighter, but still larger than the
   curvature over 21 % of the 2412, still admitting wiggles, and not reached for $n = 2.5$.
3. **Alternative 1's distance; 1 % of the local curvature, with 1 % of the largest where the local is
   below that.** Holds the bending in proportion where it is noticeable, but on the 2412 the floor
   governs 74 % of the length, and it was not reached for $n = 2.5$ with 256 poles.
4. **Alternative 1, and the formula's curvature extrema and inflections, no more and no fewer.**
   Checks the wiggles a curvature tolerance exists to prevent, at zero curvature too; met by quintic
   fits of 24 to 48 poles, by no cubic fit of a superellipse, and adding poles past the fewest that
   pass can add extrema.

**Recommendation**

Alternative 4: alternatives 1 to 3 bound the curvature error by a share of the largest curvature,
which on an airfoil is larger than the curvature over most of its length, and fits that met them
wiggled; alternative 4 adds the check that catches a wiggle anywhere.

**Evidence**

![The NACA 2412's curvature stepping at maximum camber beside a C2 fit, and a superellipse's curvature from its axis](img/oml_approximated/curvature.svg)

*Figure 1. Left: the NACA 2412's upper-surface curvature near x = 0.4 of the chord, where the formula
steps, and a C2 cubic B-spline of 24 poles fitted to the surface, which smooths the step, as intended.
Right: a superellipse's curvature from where it crosses its axis, for n = 2.5 and 4, zero at the
axis. Drawn by
[draw_oml_approximated.py](../../src/Fuselage/tools/draw_oml_approximated.py).*

*2026-12-16.* Least-squares B-spline fits of a superellipse quarter, from $(1, 0)$ to $(0, 1)$ with
$n = 2.5$ and $4$ (size 2), and of the published NACA 2412 in $s$, where $x = s^2$ (size: the chord),
each with its end points fixed. Distance and curvature were measured at 20,001 points of each fit
against the formula's curve ([oml58_approximated_fit.csv](../data/oml58_approximated_fit.csv)). The
2412's curvature step was measured by one-sided differences either side of $x = 0.4$.

*2026-12-16.* Curvature extrema and inflections of the same fits, counted at 40,001 points along each
curve with rises and falls below 0.01 % of the largest curvature ignored, and the share of the 2412's
length below 1 % and 0.1 % of its largest curvature
([oml58_curvature_extrema.csv](../data/oml58_curvature_extrema.csv)). Alternative 3 for $n = 2.5$ was
measured again with 40,000 samples graded like the knots, to rule out an ill-conditioned fit, up to
256 poles.

| Poles needed | Alternative 1 | Alternative 2 | Alternative 3 | Alternative 4 |
| --- | --- | --- | --- | --- |
| Superellipse, $n = 4$, per quarter (cubic / quintic) | 32 / 24 | 96 / 32 | 96 / 24 | not met / 24 |
| Superellipse, $n = 2.5$, per quarter, graded knots | 64 / 48 | not met at 128 | not met at 256 | not met / 48 |
| NACA 2412, per surface | 24 / 24 | 96 / 64 | 32 / 48 | 24 to 48 / 24 |

For alternative 4 on the 2412, the counts were measured on both surfaces and the distance and
curvature on the upper. Two further results. The 2412 fitted as one curve through the nose converged
more slowly than each surface fitted alone (0.56 % of the largest curvature with 96 cubic poles,
against 0.12 %), because in $s$ the lower surface's height has a step in its second derivative at
the nose, though the curvature there is continuous; the per-surface figures agree with §3.10's
(1.2 × 10⁻⁴ of the chord with 8 cubic poles, 7.3 × 10⁻⁶ with 24). And moving a knot onto the 2412's
step did not help (the errors were the same or slightly larger), since a C2 curve cannot step at a
knot either.

*2026-12-16.* How the fits smooth the 2412's step, in a window of 0.12 in $s$ either side of it, on
each surface fitted alone ([oml58_step_smoothing.csv](../data/oml58_step_smoothing.csv)). Every fit's
curvature differs from the formula's by at most 0.51 to 0.60 of the step, a little past the half a
C2 curve cannot avoid. The length over which it differs by more than a quarter of the step is 1.8 to
11.3 % of the chord, shorter with more poles. No fit adds a curvature extremum near the step; the
16-pole fits of the lower surface lose the two the formula has there, and those fits miss alternative
1's distance anyway.

**Decision**

Alternative 4, as recommended. An approximated section's fit must meet all of these, checked by
dense sampling when it is built:

- it lies within 0.002 % of the body's size of the formula, a tenth of the station limit;
- its curvature differs from the formula's by at most 1 % of the section's largest curvature;
- its curvature has the formula's extrema and inflections, no more and no fewer, counted along the
  curve ignoring any rise or fall smaller than 0.01 % of the largest curvature;
- across a step in the formula's curvature, the second limit gives way: the fit smooths the step,
  with no curvature extremum the formula lacks there.

The fit takes the fewest poles that pass, since more can add extrema. The equivalence report lists
the section as approximated, with the distance and curvature errors achieved and, at each step, the
step's size and the length the fit smooths it over.

**Rationale**

The project owner chose the recommendation. Inferred from it: the extrema count checks directly
for the wiggles a curvature tolerance exists to prevent, wherever they are, which a bound relative to
the largest curvature does not on an airfoil's flat surfaces; and the project owner's own point that
a C2 smoothing of a curvature step is wanted for aerodynamics, so the step is checked for wiggles,
not counted as an error.

**Caveats**

- No cubic fit of a superellipse met the extrema count at any pole count tried, so the class is
  quintic in practice. §3.5 still allows a cubic that passes.
- The knots were uniform or simply graded; the implementation's own knot placement has not been
  measured, and the counts it needs may differ.
- Measured on curves only. The Cobra is a surface; §3.5 applies the checks to its sections across
  the body and its outlines, which has not been measured (IP-OML-55).
- The size is the body's largest station width or height, as §6 defines it. A lifting surface's
  size is not yet defined, and will be when the roadmap adds wings.
- Neither value has been tested against an aerodynamic result.

**Where it is recorded**

- The tolerances and the check: [§3.5](#35-approximated-cross-sections--the-superellipse) item 4;
  the smoothing of a cambered 4-digit's step: [§3.10](#310-airfoil-sections).
- The work: IP-OML-52 and IP-OML-55 in [the plan](../implementation/oml.md).
- The data: [oml58_approximated_fit.csv](../data/oml58_approximated_fit.csv),
  [oml58_curvature_extrema.csv](../data/oml58_curvature_extrema.csv) and
  [oml58_step_smoothing.csv](../data/oml58_step_smoothing.csv); the figure,
  [curvature.svg](img/oml_approximated/curvature.svg), drawn by
  [draw_oml_approximated.py](../../src/Fuselage/tools/draw_oml_approximated.py).

### OQ-DES-OML59 — How the loft builds a sharp point, a rectangle's square corner included — RESOLVED 2026-12-16

**Problem**

A section's sharp points, a rounded rectangle's corner of radius zero, a `polygon` vertex and a
`bezier_spline` point whose two handles do not lie on one line on opposite sides of it, have two
outward normals. Measuring a set angle or curvature from each side's own normal left the two
sides' corner edges up to 2.5 mm apart, crossing each other wherever the section shrinks or grows,
and folded the corner patch over the first 10 to 13 mm where a square corner meets a rounded one.
The loft refused square corners outright, with nothing in the design saying so, although the file
allows them and a box fuselage tapering at a set angle is a common body. Besides a set angle or
curvature, a curvature with the direction blank, a slew, a station setting some sides and leaving
others blank, and a blank station beside a free-form span all give a sharp point two values.

*Posed 2026-12-16, found while reviewing the design: OQ-DES-OML34 lays out spans touching every
free-form type, `polygon` included, and nothing said what a set angle does at a sharp point.*

*Re-posed 2026-12-16: widened from free-form sections to every sharp point, after the project owner
pointed out that a rectangle is a valid station. The re-posing adds that the loft refuses a square
corner today with nothing in the design saying so, that a square corner lofted to a rounded one
folds, and that the strip leaves the sides crossing each other. It adds the shared direction, which
the first posing set aside in error: that posing judged that a direction between the two normals
changes each side's decided angle, but the angle fixes only the part of $\mathbf{D}$ along the
side's own normal.*

*Re-posed 2026-12-16 again: the project owner asked for a fuller investigation of the cases that can
occur. The re-posing adds the 32 measured cases, the four routes other than a set angle by which a
sharp point gets two values, the refusal of a square corner on a mirror plane, which §3.4 item 3
already decides, and alternative 5, which equalizes the speeds along the body that alternative 3
refuses when they differ. It corrects how far alternative 3 moves a kinked `bezier_spline`'s surface,
from under 0.001 mm to 0.011 mm, measured now as a distance to the surface rather than to its
nearest tangent plane.*

*Re-posed 2026-12-16 a third time: the project owner chose alternative 5, asking that alternative 4
take over where alternative 5 fails. That combination had not been posed or measured, so it is
added as alternative 6 with the cases where alternative 5 fails: only a cusp, which the first
posings had counted as smooth because its handles are in line.*

**Alternatives**

1. **Refuse it.** Refuse any station whose controls give a sharp point two values. Nothing is added,
   but a rectangle or polygon could set no angle, curvature or slew at all, and the blank routes
   would be refused at every sharp point.
2. **Close the gap with a strip.** Each side keeps its own direction and a ruled face fills the gap.
   The sides cross in 23 of the 32 cases measured, which a strip cannot undo, so it refuses the
   tapering box as alternative 1 does and adds a face of 0.2 to 1.9 mm where it builds.
3. **One direction both sides share at the point.** Both sides take the one direction and
   curvature that lie in both sides' surfaces, the added part spread linearly along each side. It
   closes every case and keeps each side's angle and flat wrap, but refuses sides whose speeds
   along the body differ, which a differently tapered top and the two blank routes give.
4. **The shared direction where it applies, a strip elsewhere.** Alternative 3 with alternative 2's
   strip where the speeds differ and the sides do not cross. It builds a few rare cases at the cost
   of a second construction.
5. **The shared direction, with equal speeds along the body.** Alternative 3, with every side joined
   through a sharp point taking the station's mean speed along the body by a scaled strength,
   reported. It builds every case found; the sides move 0.002 to 0.022 mm for angles 3° to 12°
   apart, and the strength used differs from the one set at such a station.
6. **Alternative 5, with alternative 4's strip where it refuses.** A strip at a cusp, the one point
   alternative 5 refuses, where the branches move apart. It closed one of five cusp spans measured,
   with a 2.7 mm face nobody drew; turning a cusp's handles slightly builds it under alternative 5.

**Recommendation**

Alternative 5: the only construction that closes every sharp point measured with no added face,
keeping each side's angle and flat wrap, and it builds the differently tapered box and the blank
routes that alternative 3 refuses, at a change under 0.03 mm.

**Evidence**

*2026-12-16.* The gap was derived from the lengthwise curves' rows (§3.3) and one case built in
FreeCAD 1.1.3, with $\ell$ = 50 mm, $S$ = 1, the control set at one end of a 50 mm span and the
matching point at the other end smooth
([oml59_sharp_point.csv](../data/oml59_sharp_point.csv)). The two edges separate by
$\lvert\Delta\mathbf{D}\rvert\,(B_1 + 2B_2)/5 + \lvert\Delta\mathbf{E}\rvert\,B_2/20$, where
$B_k$ are the quintic Bernstein polynomials in the lengthwise parameter,
$\lvert\Delta\mathbf{D}\rvert = \ell S\sin\theta\cdot 2\sin(\varphi/2)$ and
$\lvert\Delta\mathbf{E}\rvert = \ell K\cdot 2\sin(\varphi/2)$; the first factor peaks at 0.198,
a third of the way along.

| Point's angle φ | θ = 2° | θ = 5° | θ = 10° | $K$ = 0.1, θ = 0 | $K$ = 0.3, θ = 0 |
| --- | --- | --- | --- | --- | --- |
| 90° | 0.49 mm | 1.22 mm | 2.43 mm | 0.12 mm | 0.37 mm |
| 60° | 0.34 mm | 0.86 mm | 1.72 mm | 0.086 mm | 0.26 mm |
| 30° | 0.18 mm | 0.45 mm | 0.89 mm | not derived | not derived |

Built in FreeCAD, the 90° case's two edge curves are 1.2173 mm apart at the widest, as derived;
the ruled strip between them is a valid face and a valid one-face shell.

*2026-12-16.* Square corners and kinked points were measured
([oml59_square_corner.csv](../data/oml59_square_corner.csv)). Each side's patch was built in
FreeCAD 1.1.3 exactly as a Bézier surface, of degree 5 along the body and 1 along the side; the
corner patch opposite a 10 mm corner was built as a rational surface with one collapsed edge.
All spans are 50 mm long, with $\ell$ = 50 mm, $S$ = 1 and the same θ at both stations unless the
table says otherwise. The kinked `bezier_spline` was evaluated in numpy.

| Case | Today: corner edges apart | Shared direction |
| --- | --- | --- |
| 100 mm to 80 mm square, θ = −11.31°, the straight taper | 2.04 mm | closed; sides flat to 10⁻¹⁴ mm |
| same, θ = −5° (with $K$ = 0.1 at the first station) | 0.90 mm (0.93 mm) | closed; sides unmoved, 10⁻¹⁴ mm |
| same, θ = −10° | 1.80 mm | closed; sides unmoved, 10⁻¹⁴ mm |
| 100 mm square to an 80 mm by 100 mm rectangle, flat top θ = 0, sides θ = −5° | 0.64 mm | closed; sides unmoved |
| 100 mm square to a trapezoid 64 mm wide on top, 96 mm below, 80 mm high, θ = −5° | 0.93 mm | closed; slanted side moved up to 0.055 mm over its middle half |
| 100 mm to 80 mm square, top θ = −2°, sides θ = −5° | 0.69 mm | not defined: refused |
| kinked `bezier_spline` to the same at 0.8 scale, normals 32° and 90° apart, θ = −5° | 0.35 mm, 0.90 mm | closed; middle half of each side moved 0.005 and 0.011 mm (corrected, entry below) |

From the 100 mm square to an 80 mm square with 10 mm corners, today's corner patch runs back over
itself for the first 10.2 mm at θ = −5° and 13.2 mm at θ = −10°, and not at θ = +5°. The shared
direction's patch does not fold at any of the three. Under today's rule, the top and right sides of
the square span cross each other along 26.1 mm of curve at θ = −5° and 26.8 mm at θ = +5°, and a
shell of the two sides and the ruled strip between their edges fails FreeCAD's check as
self-intersecting. The earlier entry's strip was checked only as a shell of one face.

*2026-12-16.* A catalog of 32 cases was built from the design's formulas in numpy, each span
50 mm long with $\ell$ = 50 mm and $S$ = 1 unless stated, and each sliced by 159 planes across the
body ([oml59_sharp_point_cases.csv](../data/oml59_sharp_point_cases.csv)). In every slice the
outline was checked for edges that should meet and do not, and for crossing itself. The shared
direction's sides were compared with today's over the middle half of each side, away from the
corner patches, as a distance to today's slice. Where the sides are parallel it reads 0.000 mm,
as the FreeCAD entry above found exactly. The cases:

| Group | Today: edges apart | Today: slices cross | Shared direction |
| --- | --- | --- | --- |
| Squares and rectangles shrinking, growing or changing shape, θ = ±5°: R1 to R5, R8 | 0.90 to 1.04 mm | over half the span | closed, no crossing; sides move 0 mm where parallel, 0.08 to 0.10 mm to a trapezoid or parallelogram |
| A square to 10 mm corners and back, θ = −5°, +5°, −10°: R6, R7 | 0 | inward from the square: the first 10 to 13 mm | no crossing |
| A square to a circle and back: R9, R10 | 1.22 mm | going to the circle: the whole span; coming from it: none, the gap open | closed; sides move 0.05 to 0.07 mm |
| Top and bottom at −2°, sides at −5°: R11 | 0.69 mm | half the span | refused; with the top's strength 0.99680, closed |
| Flat top and bottom, sides at −5°: R12 | 0.65 mm | 8.5 mm of the span | closed, the flat sides taking the others' speed |
| A slew of 10° alone; a curvature of 0.1 alone; a prism at +5° then −5°: R13 to R15 | 1.80, 0.22, 1.93 mm | none, the gap open | closed; the slew adds nothing to the surface |
| Regular polygons turning 20°, 60°, 120°: P1 to P3 | 0.22 to 1.11 mm | half the span | closed, sides unmoved |
| Diamonds with 30° and 10° tips, θ = −5° and −10°, to 0.8 and 0.5 scale: P4 | 1.24 to 2.46 mm | half the span | closed, sides unmoved |
| A cross with four concave corners, θ = ±5°, and to a thicker cross: P5 | 0.90 mm | the whole span | closed, sides unmoved |
| A square labeled against an octagon, each corner meeting the middle of a side: P6 | 1.22 mm | nearly the whole span | closed; sides move 0.17 mm |
| Kinked `bezier_spline` points with normals 32° and 90° apart: B1, B2 | 0.35, 0.90 mm | half the span | closed; sides move 0.005, 0.011 mm |

Alternative 5's equal speeds were measured on the square span with the top and bottom at one angle
and the sides at another, against today's surface with the strengths as set: −2° and −5° moved the
sides' middle halves 0.0024 mm with strengths 0.9984 and 1.0016; 0° and −10°, 0.014 mm with 0.9924
and 1.0077; −3° and −15°, 0.022 mm with 0.9836 and 1.0169. Each closed with no crossing.

*2026-12-16.* Where the shared direction fails was looked for at tips approaching a cusp and at a
cusp ([oml59_sharp_point_cases.csv](../data/oml59_sharp_point_cases.csv)). Diamonds 120 mm long
with tips of 10°, 5°, 2°, 1° and 0.5°, the last 0.52 mm wide, going to 0.8 scale at θ = −5°, −10°
and +5°, all closed with no crossing. The shared vector grows as the tip sharpens, but in each case
the corner edge stays where the two sides meet. A heart-shaped `bezier_spline` with a cusp at its
top, both handles of that point on one line on the same side, has normals there pointing in
opposite directions, and the shared rule is refused. Under today's rule, which is what a strip
would close, its branches part by 1.28 to 2.72 mm. They cross in half the span's slices going to
0.8 scale at θ = −5° and at +5°, in all of them on a span of one size tilted outward then inward,
and in half of them at +5° at both ends. Only the span tilted inward then outward leaves the gap
open, 2.72 mm wide, with no crossing.

**Decision**

Alternative 5, the shared direction with equal speeds along the body, as recommended. It commits
the design to:

- a square corner laid out as a corner piece of zero length, built as a patch with one collapsed
  edge opposite a rounded corner and dropped opposite another square corner;
- at every sharp point, both sides taking the one direction and curvature that lie in both sides'
  surfaces, the part this adds along each side spread linearly along it, by whichever route the
  sharp point gets its values;
- every side joined to another through a sharp point taking, at that station, the mean of their
  speeds along the body by scaling its strength along its whole length, a blank side's solved
  direction scaled the same way, and the loft reporting each strength it changed;
- refusing a cusp, whose two normals point in opposite directions, and a square corner that a
  mirror plane crosses, which cannot meet the plane square (§3.4 item 3).

Alternative 6's strip at a cusp was not adopted.

**Rationale**

The project owner chose it as recommended, having first asked that alternative 4 take over where
alternative 5 fails, which was posed and measured as alternative 6. Inferred: alternative 5 fails
only at a cusp, where the strip would have closed one span in five, and a cusp's handles can be
turned slightly to make it an ordinary sharp point.

**Caveats**

- At a station whose sides' speeds differ, the solid does not use the strength the definition
  sets: within 0.022 mm for angles up to 15° apart in the cases measured, more for angles further
  apart. The export writes the strength as set.
- Scaling a blank side is derived, not measured, since the blank solve is not built (IP-OML-34).
- The 32 cases were evaluated in numpy from the design's formulas; the square spans and the corner
  patch opposite a rounded corner were also built exactly in FreeCAD 1.1.3.
- Where the stations' sides are not parallel, the spread moves a side's middle by up to 0.17 mm in
  the cases measured (a square against an octagon).
- The shared vector grows as the point sharpens, as $1/\cos(\varphi/2)$; tips down to 0.5° closed.

**Where it is recorded**

- §3.3, "A sharp point takes one direction its two sides share", and its two figures.
- [oml_loft.md §4.5](../algorithms/oml_loft.md#45-a-direction-shared-at-a-sharp-point): the shared
  direction, why it leaves parallel sides unmoved, and the equal speeds.
- [oml59_square_corner.csv](../data/oml59_square_corner.csv) and
  [oml59_sharp_point_cases.csv](../data/oml59_sharp_point_cases.csv): the FreeCAD builds and the
  case survey; [oml59_sharp_point.csv](../data/oml59_sharp_point.csv): the gap's derivation.
- [oml_definition.md](../schemas/oml_definition.md): `corner_radius_m`, `smooth` and the mirror-plane
  refusal.
- Plan items IP-OML-63, IP-OML-64 and IP-OML-35.

### OQ-DES-OML60 — Which `t` rule G gives a sharp knot of a free-form section — RESOLVED 2026-12-16

**Problem**

The tool that writes a free-form station's `t` labels ([OQ-DES-OML38](#open-questions)) gives each
knot the neighbor's $t$ at the point whose outward normal points the same way (rule G). A sharp
knot, a `polygon`'s vertex or a `bezier_spline` point whose handles do not lie on one line on
opposite sides of it, has two normals and so names two points of the neighbor: against a
30 mm × 60 mm rounded rectangle with 10 mm corners, $t$ = 0.333 and 0.833, the two ends of its
corner. Either end joins the vertex to a point 10 mm away, slanting the loft's line from it by
11.3° over a 50 mm span, and nothing said which the tool writes for every `polygon`.

*Posed 2026-12-16, found while reviewing the design: deriving rule G for the algorithm document
showed that a sharp knot's two normals name two points.*

**Alternatives**

1. **The bisector.** The knot gets the neighbor's $t$ at the point whose normal bisects its two
   normals. It joins a vertex to the middle of the neighbor's corner whatever the proportions,
   which is where OpenVSP puts a sharp rectangle's corner, and with equal proportions to the
   corner's nearest point (4.14 mm on a 10 mm corner, 4.74° over 50 mm); on an uneven corner the
   label is not centered in the corner's interval of $t$.
2. **The middle of the interval.** The middle, in $t$, of the neighbor's points whose normals lie
   between the knot's two. Centered in $t$, but off the corner's middle on an uneven corner:
   $t$ = 0.583 on the 30 mm × 60 mm neighbor, 4.75 mm from the vertex.
3. **Treat it as rule G failing.** Every station with a sharp knot labeled by rule L. No new rule,
   but rule G would never apply to a `polygon`, and rule L joins a 100 mm square's vertex to the
   start of the 30 mm × 60 mm rectangle's corner ($t$ = 0.341) instead of its middle.

**Recommendation**

Alternative 1: it joins a vertex to the middle of the neighbor's corner in every case measured, as
rule G does a rounded knot and as OpenVSP's layout does a sharp corner.

**Evidence**

*2026-12-16.* Each label was computed for a polygon's vertex in the first quarter against a
rounded rectangle laid out in OpenVSP's $t$ (§3.3), and the distance from the vertex to the point
the label joins it to was measured in the section's plane; the slant is that distance over a 50 mm
span. Where the polygon and its neighbor differ in size the distance does not apply, and the
polar angle of each point about the section's center is given instead (vertex 45°).

| Polygon, neighbor | Bisector | Middle of interval | Rule L | End of first side | Start of next side |
| --- | --- | --- | --- | --- | --- |
| 100 mm square, the same with 10 mm corners | 0.500: 4.14 mm, 4.74° | 0.500: 4.14 mm, 4.74° | 0.500: 4.14 mm, 4.74° | 0.400: 10.0 mm, 11.3° | 0.600: 10.0 mm, 11.3° |
| 30 × 60 mm, the same with 10 mm corners | 0.500: 4.14 mm, 4.74° | 0.583: 4.75 mm, 5.43° | 0.485: 4.23 mm, 4.83° | 0.333: 10.0 mm, 11.3° | 0.833: 10.0 mm, 11.3° |
| 100 mm square, 30 × 60 mm with 10 mm corners | 0.500: polar 66.0° | 0.583: polar 69.6° | 0.341: polar 53.6° | 0.333: polar 53.1° | 0.833: polar 80.5° |

The loft was not built: the free-form loft is not implemented, and the distance between joined
points is what slants the lines it draws.

**Decision**

Alternative 1, the bisector, as recommended. The tool gives a sharp knot the neighbor's $t$ at the
point whose outward normal bisects the knot's two normals. A sharp knot needs no fallback of its
own; the station still falls back to rule L only where a straight stretch has no partner.

**Rationale**

As recommended; the project owner gave no further reasons. Inferred: it is the only alternative
that joins a vertex to the middle of the neighbor's corner whatever the two stations' proportions.

**Caveats**

Where the bisecting normal is that of one of the neighbor's straight stretches, as a square
`polygon`'s vertex facing an evenly chamfered corner or an octagon's diagonal side, rule G names a
whole stretch rather than a point. Checking that showed the mirror case, a run of knots facing one
of the neighbor's sharp points. Both are filed as [OQ-DES-OML61](#open-questions).

**Where it is recorded**

- [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A tool writes a
  free-form station's `t` from a neighbor".
- [oml_loft.md §4.4](../algorithms/oml_loft.md#44-labels-by-normal-direction-and-a-weighted-mean-of-two-labelings),
  the bisector in the Derivation and the "Sharp knots" bound.
- Test `test_oml_t_tool_sharp_knot_takes_bisector` (Test Strategy).
- Plan item IP-OML-62.

### OQ-DES-OML61 — What `t` rule G gives where the neighbor's normal names no single point — RESOLVED 2026-12-16

**Problem**

The tool that writes a free-form station's `t` labels gives each knot the neighbor's $t$ at the
point whose outward normal points the same way (rule G). In two cases that names no single point.
(a) A knot whose normal, or a sharp knot's bisector, is that of one of the neighbor's straight
stretches is named the whole stretch: a 30 mm × 60 mm `polygon`'s vertex beside the same rectangle
with 10 mm chamfers faces a chamfer whose ends lie 10 mm from it. (b) Every knot whose normal falls
within the range a sharp point of the neighbor's turns through is named that one point, so a
rounded corner's knots beside a square corner all get one $t$, which the schema refuses. Case (a)
arises with every even chamfer or regular polygon, case (b) wherever a rounded station is blended
into a sharp one.

*Posed 2026-12-16, found while closing OQ-DES-OML60: the bisector can face one of the neighbor's
straight stretches, and checking that showed the mirror case, a rounded corner facing a sharp
one.*

**Alternatives**

1. **The whole station by rule L.** Both cases treated as rule G failing. No new rule and close to
   the nearest points with equal proportions, but where the proportions differ it joins corner to
   side: a 100 mm square's rounded corner lands wholly on the 30 mm × 60 mm polygon's side, short
   of its vertex. One such knot relabels the whole station.
2. **Rule L for only the knots rule G cannot place,** between the nearest knots it places. Keeps
   the rest of the station's labels, but where those are the quarter points it is alternative 1,
   and the labels depend on where the designer put other knots.
3. **The middle of the stretch, and rule L against a sharp point.** Case (a) joins to the middle
   of the stretch, the nearest point with equal proportions (7.07 mm); case (b) keeps alternative
   1's corner-to-side joins.
4. **Middle to middle in both cases.** Case (a) as alternative 3; in case (b) the station's point
   whose normal bisects the sharp point's range is joined to the sharp point, and the knots facing
   it are labeled by length fraction on each side. Corner to corner whatever the proportions, at a
   cost against rule L of a fraction of a millimeter per knot with equal proportions; two new cases
   in the tool.
5. **Refuse, naming the knots,** for the designer to label by hand. Chooses no rule, but the
   commonest symmetric shapes and every blend to a sharp station would need hand labels.

**Recommendation**

Alternative 4: the only one that joins corner to corner in both cases whatever the proportions, and
the mirror of OQ-DES-OML60's bisector.

**Evidence**

*2026-12-16.* Each label was computed in the first quarter of the section, the stations centered on
one axis, by placing each knot on the neighbor as the alternative directs and measuring in the
section's plane. Where the two stations are the same size, the distance from the knot to the point
it is joined to is given, with its slant over a 50 mm span. Where they differ in size, the polar
angle about the center is given instead. Rows and every point are in
[oml61_neighbor_normal_cases.csv](../data/oml61_neighbor_normal_cases.csv).

| Case | Knot | Alt. 1 | Alt. 2 | Alt. 3 | Alt. 4 |
| --- | --- | --- | --- | --- | --- |
| (a) 30 × 60 mm `polygon`, the same with 10 mm chamfers | vertex | 7.14 mm, 8.12° | 7.14 mm, 8.12° | 7.07 mm, 8.05° | 7.07 mm, 8.05° |
| (a) the same, with a knot at each side's middle | vertex | 7.14 mm, 8.12° | 7.10 mm, 8.09° | 7.07 mm, 8.05° | 7.07 mm, 8.05° |
| (a) 100 mm square `polygon`, 30 × 60 mm with 10 mm chamfers | vertex (45°) | 52.5°, on the side | 52.5°, on the side | 68.2° | 68.2° |
| (a) 85 mm circle, 30 × 60 mm with 10 mm chamfers | knot at 45° | 52.5°, on the side | 52.5°, on the side | 68.2° | 68.2° |
| (b) 30 × 60 mm with 10 mm corners, 30 × 60 mm `polygon` | arc start, middle, end | 2.11, 3.63, 0.53 mm | the same | the same | 1.54, 4.14, 0.83 mm |
| (b) 100 mm square with 10 mm corners, 30 × 60 mm `polygon` | arc start, middle, end (38.7°, 45°, 51.3°) | 51.4°, 56.3°, 60.2° | the same | the same | 59.1°, 63.4°, 67.3° |

For comparison, either end of the 10 mm chamfer is 10.0 mm from the vertex (11.3°), and in case (b)
rule G names the polygon's vertex (63.4°) for all three knots. Alternative 5 writes no label. The
loft was not built: the free-form loft is not implemented, and the distance between joined points
is what slants the lines it draws.

**Decision**

Alternative 4, middle to middle, as recommended. A knot whose normal is that of one of the
neighbor's straight stretches, where the station is not straight with that normal, gets the $t$ of
the stretch's middle. Where the neighbor has a sharp point, the station's point whose normal
bisects the range of directions the sharp point's normal turns through, a knot or not, is joined
to the sharp point, and the knots whose normals fall within that range are labeled by length
fraction between that point and the nearest knots rule G places, on each side. Neither case falls
back to rule L.

**Rationale**

As recommended; the project owner gave no further reasons. Inferred: it joins corner to corner in
both cases whatever the two stations' proportions, and with OQ-DES-OML60 gives one principle, the
middle of what a point faces, in both directions.

**Caveats**

Where the station is itself straight with the bisecting normal and the neighbor is not, the station
still falls back to rule L, as a straight stretch without a partner always has.

**Where it is recorded**

- [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), "A tool writes a
  free-form station's `t` from a neighbor".
- [oml_loft.md §4.4](../algorithms/oml_loft.md#44-labels-by-normal-direction-and-a-weighted-mean-of-two-labelings),
  the Derivation and the bound on a straight stretch or a sharp point of $R$.
- The measurements, in [oml61_neighbor_normal_cases.csv](../data/oml61_neighbor_normal_cases.csv).
- Tests `test_oml_t_tool_knot_facing_stretch_takes_middle` and
  `test_oml_t_tool_corner_facing_sharp_point_straddles_it` (Test Strategy).
- Plan item IP-OML-62.

### OQ-DES-OML62 — Whether the angle between the normals is searched for its peak — RESOLVED 2026-12-16

**Problem**

The equivalence check measured the angle between the FreeCAD and OpenVSP surfaces' normals only on
its fixed grid of 41 by 64 of OpenVSP's parameters, while the distance is searched between grid
points for its peak. On today's tail the grid read 21.4° where the peak is 24.7°, a miss larger
than the angle's 3° tolerance, so a verdict judged on the grid could pass an export that fails.

**Alternatives**

1. **The grid alone.** Nothing to build, but it misses the tail's peak by 3.3°, more than the
   tolerance, by an amount that depends on where the grid falls.
2. **Search between the grid points, as for the distance.** IP-OML-33's search from the grid's
   largest values finds 24.7° for 1215 more points and 2.3 s; a local search, not provably the
   global largest, run once for each measure.
3. **A denser fixed grid.** Simple, but slow to converge: 81 by 128 still reads 2.4° short of the
   search, in 20.6 s.

**Recommendation**

Alternative 2: the only one that finds the tail's peak to within the tolerance's own size, cheaper
than the grid it refines, and the same method as the distance's.

**Evidence**

*2026-12-16.* Today's tail exported with no stations added (`vsp_io.export`), measured OpenVSP to
FreeCAD with the check's angle measure on three grids and by a local search: around each of the 5
largest values on the check's grid, a 9 by 9 grid over one grid cell each way, refined twice more
around the best found. Data: [oml62_angle_peak.csv](../data/oml62_angle_peak.csv).

| Method | Points | Largest angle | At x | Time |
| --- | --- | --- | --- | --- |
| The check's grid, 41 by 64 | 2368 | 21.43° | 212.9 mm | 5.2 s |
| Grid, 41 by 96 | 3552 | 21.86° | 213.2 mm | 7.7 s |
| Grid, 81 by 128 | 9600 | 22.31° | 218.0 mm | 20.6 s |
| Search from the check's grid | 1215 more | 24.71° | 219.0 mm | 2.3 s |

**Decision**

Alternative 2, as recommended. The check searches between its grid points for the largest angle
between the normals, from the grid's largest angles, by the search it uses for the distance
(IP-OML-33), and reports the grid's largest, the searched largest and the point where it lies. A
verdict on the angle is judged on the searched largest.

**Rationale**

As recommended; the project owner gave no further reasons. Inferred: it is the only alternative
that finds the peak within the tolerance, and it treats both measures a verdict rests on alike.

**Caveats**

A local search finds the largest value near the grid's largest ones, not provably the global
largest. The angle's peak and the distance's need not coincide, so each is searched on its own.

**Where it is recorded**

[§6](#6-equivalence-check--6), the measures and the search; the evidence in
[oml62_angle_peak.csv](../data/oml62_angle_peak.csv); plan item IP-OML-67.

### OQ-DES-OML63 — Bodies that do not meet: refused, or kept as separate solids — RESOLVED 2026-12-16

**Problem**

The builder fuses each segment with its copies, and the segments with each other, into one solid.
Where the pieces do not touch, as two pods either side of a fuselage do, the union is several
solids, and the builder refused the definition, so a model of separated pods could not be held or
round-tripped as one definition.

**Alternatives**

1. **Refuse.** An OML is always one connected solid, and every consumer may rely on that; an
   unintended gap is caught. But separated pods must be split into one definition each, losing
   OpenVSP's copy that makes them.
2. **Keep the separate solids together.** The pieces that do not meet are kept as separate solids
   of one compound, each fused from the pieces that overlap: exact and valid (two solids of
   1,186,335.1 mm³ on the tail at 60 mm). Consumers that take one solid must take several or refuse
   them, and an unintended gap is kept silently.

**Recommendation**

Alternative 1, since an OML was taken to be one airframe body; alternative 2 only if models of
separated pods are to be held as one file.

**Evidence**

*2026-12-16.* Today's tail with every station moved to an offset from y = 0, copied in the XZ plane
and built by the production builder (`oml_solid.build`); and, at 60 mm, the body and its copy kept
as a compound instead of fused. Data: [oml63_disjoint_bodies.csv](../data/oml63_disjoint_bodies.csv).

| Offset | Result | Solids | Volume |
| --- | --- | --- | --- |
| 30 mm | one solid | 1 | 1,047,278.2 mm³ |
| 45 mm | one solid | 1 | 1,169,537.7 mm³ |
| 60 mm | refused | 2 | — |
| 80 mm | refused | 2 | — |
| 60 mm, kept as a compound | valid compound | 2 | 1,186,335.1 mm³ |

**Decision**

Alternative 2, which differs from the recommendation. Where a body's copies, or a definition's
segments, do not all meet, the OML is a compound of solids, each fused from the pieces that
overlap. The builder no longer refuses a definition for it.

**Rationale**

The project owner chose alternative 2 and gave no reasons. Inferred: an airframe is assembled from
pieces placed relative to each other (decided the same day, [OQ-DES-OML64](#open-questions)), and
separated pods, nacelles and booms are such pieces, to be held and round-tripped as one file.

**Caveats**

A gap a designer did not intend is no longer refused. The rendered views and the equivalence check
build one segment with its copies and measure every face of what they are given, so they take a
compound as it is; the cowls still take one segment without copies
([OQ-DES-CW44](cowl.md#open-questions)). Both are to be confirmed when the compound is built.

**Where it is recorded**

[§3.2](#32-one-symmetry-cell-mirrored), copies and segments; the evidence in
[oml63_disjoint_bodies.csv](../data/oml63_disjoint_bodies.csv); plan item IP-OML-68.

### OQ-DES-OML64 — How a segment is placed in the model — RESOLVED 2026-12-16

**Problem**

Nothing placed a segment as a whole: a lofted segment was placed only by its stations, and the
import refused a component that OpenVSP's transform moved sideways or turned, while a pod, an
ellipsoid or a Cobra, which has no stations, could only sit at the model's origin. An airframe
assembled from pieces needs every segment placed by translation and rotation.

*Re-posed 2026-12-16: widened from the kinds without stations to every segment, and every
alternative now holds a rotation, since the project owner requires that airframes assembled from
pieces place each piece by translation and rotation. The earlier posing offered a position alone.*

**Alternatives**

1. **A placement per segment in the model's frame, turned about its own origin.** A location and
   three rotations in OpenVSP's order, about the segment's origin; stations and mirror planes in
   the segment's frame; OpenVSP's `Origin` folded exactly into the location on import. One exact
   rule for every kind, but a piece mounted on another is placed by hand in the model's frame.
2. **OpenVSP's `XForm` one to one, `Origin` included.** The same, holding `Origin` as a fraction of
   the length, which ties the center to the length and adds no shape.
3. **A placement relative to a parent segment.** Alternative 1, and a segment may name a parent,
   its placement given in the parent's frame and composed with it, as OpenVSP's parent and child
   with both attach flags set to the component. Pieces move with what they are mounted on; a
   hierarchy to check, and OpenVSP's other attach modes to hold or refuse.

**Recommendation**

Alternative 3, holding only OpenVSP's component attachment and refusing the other attach modes on
import until a design needs one.

**Evidence**

*2026-12-16.* A pod (4 m, fineness 5), an ellipsoid (radii 1, 0.5 and 0.3 m) and a Cobra at
OpenVSP's defaults, each at its origin, moved by `X_Rel_Location` 0.5 m and `Y_Rel_Location` 0.2 m,
then also turned 10° about $y$; the surface's extent over a 41 by 41 grid of its parameters. Data:
[oml64_body_frames.csv](../data/oml64_body_frames.csv).

| Kind | At its origin, $x$ | Moved 0.5 m in $x$, 0.2 m in $y$ | Also turned 10° about $y$ |
| --- | --- | --- | --- |
| Pod | 0 to 4 m | moved by exactly 0.5 m and 0.2 m | $x$ to 4.439 m, $z$ from −1.145 m |
| Ellipsoid | 0 to 2 m | moved by exactly 0.5 m and 0.2 m | $x$ to 2.471 m, $z$ from −0.516 m |
| Cobra | 0 to 2 m | moved by exactly 0.5 m and 0.2 m | $x$ to 2.643 m, $z$ from −1.332 m |

*2026-12-16.* OpenVSP's placement of a fuselage (length 30 m) and a pod (length 10 m) at location
(0.5, 0.2, −0.1) m and rotations of 20°, 30° and 40° about $x$, $y$ and $z$, with `Origin` 0 and
0.5. The rigid motion between the surface at rest and placed was fitted and compared with each
order of the three rotations. Then a pod was placed as the child of another pod under each setting
of its two attach flags. Data: [oml64_placement.csv](../data/oml64_placement.csv).

| Case | Result | Residual |
| --- | --- | --- |
| Own placement, `Origin` 0 | Turned about $z$, then $y$, then $x$ of the fixed axes, about the component's origin, then moved by the location | $6 \times 10^{-16}$ m |
| Own placement, `Origin` 0.5 | The same, turned about the point at half the length on its axis | $1.4 \times 10^{-14}$ m |
| Child, neither flag | Its own placement, in the model's frame | $2 \times 10^{-15}$ m |
| Child, translation attached | Its own placement, moved by the parent's location only | $2 \times 10^{-15}$ m |
| Child, rotation attached | No simple composition | 0.83 m off the nearest |
| Child, both attached | Its own placement, then the parent's | $4 \times 10^{-15}$ m |

**Decision**

Alternative 3, as recommended. Every segment, of every kind, holds a location and a rotation,
applied as OpenVSP applies them: turned about its own origin by the rotations about $z$, then $y$,
then $x$ of the fixed axes, then moved by the location. A segment may name another segment of the
definition as its parent; its placement is then in the parent's frame and composed with the
parent's. A segment's stations and mirror planes are in its own frame. Copies are made about the
model's origin after the segment is placed. A segment with no placement and no parent sits as
today's do.

**Rationale**

As recommended. The project owner set the requirement that pieces of an assembled airframe are
placed relative to each other by translation and rotation; alternative 3 is the alternative that
holds the relation itself.

**Caveats**

Only OpenVSP's component attachment, translation and rotation together, is held; the import
refuses the other attach modes (translation alone, rotation alone, and attachment to a point of
the parent's surface), naming the component. A copy made in a parent's frame (`Sym_Ancestor`
naming the parent) stays refused. The import folds a nonzero `Origin` into the location and the
export writes `Origin` 0.

**Where it is recorded**

[§2.1](#21-what-it-holds), placement; the evidence in
[oml64_body_frames.csv](../data/oml64_body_frames.csv) and
[oml64_placement.csv](../data/oml64_placement.csv); plan item IP-OML-69.

### OQ-DES-OML65 — Which end closures a round run of circles takes — RESOLVED 2026-12-16

**Problem**

A round run of circles is built by revolving its outline, which is exact only for a surface of
revolution. OpenVSP's edge, sharp and round caps join each point to its mirror image across the
horizontal plane, and on a run of circles they are round about the axis only for a round cap whose
controls point along the axis: 0.33 mm to 6.3 mm out of round otherwise. So a capped end has no
build by revolving, and IP-OML-45 refused one on a round segment.

**Alternatives**

1. **Open, flat and point ends only.** Every round segment is exactly a surface of revolution, but
   a fuselage of circles with a cap is not round on import.
2. **A cap where it is round.** A cap whose meridians on $z = 0$ and $y = 0$ agree within a
   tolerance is revolved with the loft (6 faces); others refused. The rule turns on the end
   controls and a tolerance.
3. **Every closure; the cap built as OpenVSP builds it.** The loft revolved, the cap built from its
   patches, closed by a disc at the rim and fused to it: one valid solid of 15 faces, no symmetric
   difference from the loft and cap sewn. `round` then describes the loft, not always the body.
4. **Every closure; a capped round segment built as a loft.** Nothing new to build, but such a
   segment is round in name only, 37 faces.

**Recommendation**

Alternative 3: every closure OpenVSP writes on a fuselage of circles is taken, the cap is exactly
OpenVSP's, and the loft stays revolved.

**Evidence**

*2026-12-16.* Circles of 130, 120 and 60 mm at $x$ = 40, 100 and 150 mm on the axis, flat ahead and
capped behind, under today's nose's circle controls and under a slope along the axis. The outline
comparison is in the (x, r) half-plane, between the surface's edge on $z = 0$ and its edge on
$y = 0$. Each build was made in FreeCAD 1.1.3. Data:
[oml65_round_caps.csv](../data/oml65_round_caps.csv).

| Cap | Meridians apart, slope 30° | Meridians apart, slope 0 |
| --- | --- | --- |
| None (the loft alone) | 0 | 0 |
| Round, length 1 | 0.332 mm | 0 |
| Round, length 0.5 | 0.711 mm | 0 |
| Sharp, length 1, strength 0.5 | 5.54 mm | 4.02 mm |
| Edge, length 0.5 | 6.33 mm | 5.56 mm |

| Build, round cap of length 1 | Faces | Volume, slope 30° | Volume, slope 0 |
| --- | --- | --- | --- |
| Loft and cap sewn (today's builder; alternative 4) | 37 | 1229743.268 mm³ | 1133514.552 mm³ |
| Revolved loft fused with the cap (alternative 3) | 15 | 1229743.266 mm³ | 1133514.552 mm³ |
| Loft and cap outlines revolved (alternative 2) | 6 | 1229724.027 mm³ | 1133514.552 mm³ |

Alternative 3's build has no symmetric difference from today's. Alternative 2's revolved cap is
19.2 mm³ short where the cap is not round, and exact in volume where it is. There its symmetric
difference reads as twice the volume, the Boolean failure on coincident surfaces already seen in
[oml45_reach.csv](../data/oml45_reach.csv), not a different shape.

**Decision**

Alternative 3, as recommended. A round segment takes every closure. Its loft is revolved; an edge,
sharp or round cap is built from the cap's patches as for any segment, closed by a disc at its rim,
and fused to the revolved loft. The import reads a fuselage of circles on its axis with the same
controls on all sides as round whatever its caps.

**Rationale**

As recommended; the project owner gave no further reasons. Inferred: it accepts whatever OpenVSP
writes and keeps the cap exactly OpenVSP's.

**Caveats**

A capped round segment is a surface of revolution only where its cap is round. The cap meets the
revolved surface along an edge of the solid.

**Where it is recorded**

[§3.9](#39-bodies-of-revolution), the round run; the evidence in
[oml65_round_caps.csv](../data/oml65_round_caps.csv); plan item IP-OML-66.

### OQ-DES-OML66 — How the definition file writes a segment that is not a loft of stations — RESOLVED 2026-12-17

**Problem**

Every segment of the definition file was a loft of stations. Four more kinds had been decided (the
pod, the ellipsoid, the Cobra and the revolved cross-section, with the stack to follow), none with
stations, and nothing said how the file names a segment's kind, where its parameters go, or which
of a loft's keys apply to it. The layout fixes the file format for every later kind, so the
readers for all four could not be written without it. What was settled already: every kind takes
`name`, the copies, the placement and `points_round`, plus one points-along count for the whole
body (OpenVSP's `Tess_U`), and a mirror plane is checked against the kind's own symmetry.

*Posed 2026-12-17, found preparing IP-OML-53: no section of this document or of the schema says
how a segment without stations is written.*

**Alternatives**

1. **A `kind` key, the parameters beside it.** `kind = "pod"` and the parameters as the segment's
   own keys. Shortest, but every kind's names share one namespace with the segment's keys.
2. **A table named after the kind.** `[segment.pod]` holding the pod's parameters; a segment holds
   either stations or exactly one kind table, and the table's name is the kind. Follows the
   file's existing `[segment.copies]` pattern; names cannot collide and the kind cannot disagree
   with its parameters.
3. **A `kind` key and a `[segment.shape]` table.** Keeps parameters apart, but states the kind
   twice in effect, so the two must be checked against each other.
4. **A top-level array per kind.** `[[pod]]` beside `[[segment]]`: shortest for one pod, but
   loses the order of segments across kinds and repeats every shared key under each array.

**Recommendation**

Alternative 2: the file's own pattern for groups of related keys, with no name collisions and no
second statement of the kind.

**Evidence**

*2026-12-17.* OpenVSP 3.50.5's fuselage, pod, ellipsoid, Cobra and body of revolution have the
same tessellation, symmetry, transform, attachment and end-cap parameter groups, and only the
fuselage has a cross-section surface; the pod's `FineRatio` is its length over its greatest radius
([oml66_segment_kinds.csv](../data/oml66_segment_kinds.csv)). Each alternative's pod parsed as
intended with Python's `tomllib`, in 9 to 11 lines.

**Decision**

Alternative 2, as recommended: a segment that is not a loft holds one table named after its kind
(`[segment.pod]`, `[segment.ellipsoid]`, `[segment.cobra]`, `[segment.revolved]`, `[segment.stack]`)
with that kind's parameters, and no stations; a segment with stations is a loft, as before. A
segment holding stations and a kind table, two kind tables, or neither is refused, naming the
segment.

**Rationale**

The project owner chose alternative 2 as recommended; no further reason was given.

**Caveats**

- Each kind's table keys are written into the schema as the kind is built (IP-OML-46, IP-OML-53 to
  IP-OML-55, IP-OML-57).
- The table names above for the revolved cross-section and the stack are this design's choice of
  name for those kinds, following the kinds' names in §3.9 and §3.11.

**Where it is recorded**

§3.11, "How the file writes a kind"; plan items IP-OML-46, IP-OML-53 to IP-OML-55 and IP-OML-57.

### OQ-DES-OML67 — Where the NACA 6-series ordinates come from, since NASA TM-4741 does not publish its routine — RESOLVED 2026-12-17

**Problem**

A NACA 6-series thickness form is made by a conformal mapping from a circle, exact once two
functions of the circle's angle, $\psi(\varphi)$ and $\varepsilon(\varphi)$, are given; each family
has its own. Those functions were never published, only the airfoils they produce, as about 25
ordinates to 4 or 5 decimals (NACA Report 824). The design had named "the published Fortran
routine" of NASA TM-4741 as the source, but the report describes its program without listing it,
its planned release never shipped, and the only readable copy, holding the functions as tables, is
a 1997 test release in single precision.

*Posed 2026-12-17, found preparing IP-OML-49.*

**Alternatives**

1. **The 1997 test release, adapted.** Its $\psi$ and $\varepsilon$ tables and routines in Python,
   checked against Report 824. The program TM-4741 describes, but unreleased code.
2. **$\psi$ and $\varepsilon$ recomputed from the published ordinates.** By the inverse mapping
   TM-4741 names (its reference 11, Theodorsen and Garrick); every input a publication, at the
   ordinates' precision.
3. **PDAS's 2001 rewrite (`naca456`), adapted.** Published in AIAA 2001-5235, but not the NASA
   program.
4. **The published ordinates as the table.** Exactly the publication, but only the tabulated
   thicknesses.

**Recommendation**

Alternative 1, checked against Report 824, with alternative 2 as the fallback; it rested on a
measurement not yet made.

**Evidence**

*2026-12-17.* TM-4741 was read from its 27-page scan, and the test release's `BROOKS.FOR` holds
`PHI(201)`, `EPS(201, 8)` and `PSI(201, 8)` as `DATA` statements, with routines `TD6S`, `ML6S` and
`CAL6SF`. No Fortran compiler is installed here.

**Decision**

Alternative 2, which differs from the recommendation: each family's $\psi$ and $\varepsilon$ are
recomputed from its NACA Report 824 ordinates by the inverse conformal mapping, and any thickness
is then made by the forward mapping (§3.10). Alternative 1 is kept as the check: the test release's
tables, adapted, are compared with the recomputed functions and the two sets of ordinates they
give.

**Rationale**

The project owner's choice, inferred: it keeps every input to the section a publication, in line
with building each airfoil from its published definition, and uses the unreleased program only to
test the result.

**Caveats**

- The recomputed functions carry the published ordinates' 4 or 5 decimals; how far they and the
  test release's tables differ is measured by IP-OML-49 and recorded.
- Theodorsen and Garrick's method (TM-4741's reference 11) and Report 824's ordinate tables have
  to be obtained and transcribed first.
- Report 824 does not hold the 6A-series, found 2026-12-18 in transcribing it; those ordinates are
  NACA Technical Note 1368's.

**Where it is recorded**

§3.10, "The 6-series"; plan items IP-OML-49 and IP-OML-51.

### OQ-DES-OML68 — How the equivalence check measures and judges a segment without stations — RESOLVED 2026-12-17

**Problem**

The equivalence check's two distance tolerances, 0.02 % of the body's size at the stations and
0.1 % between them, and its sampling are all defined by stations. The pod, the ellipsoid and the
Cobra have none, so nothing said how their distance is measured or judged, and an exported one got
no verdict. Their whole surface is OpenVSP's approximation of a defined shape, as a station's
section is.

*Posed 2026-12-17, found preparing IP-OML-55: §6 defines every distance measure by stations.*

**Alternatives**

1. **The whole surface against the at-stations tolerance.** Sampled both ways on parameter grids,
   every distance judged against 0.02 %. Judges a kind by the bound for OpenVSP's approximation of a
   defined shape; the ellipsoid measured passes by only 7 %.
2. **The whole surface against the between-stations tolerance.** The same sampling against 0.1 %.
   Every case passes widely, but it allows five times the difference a station's section is allowed,
   for a difference of the same nature.
3. **A tolerance for each kind.** Bounds set from each kind's measured approximation. Fits each
   kind, but makes the rule depend on the kind, with three numbers each set from one case.
4. **Reported, without a verdict.** Nothing to set, but nothing judges an exported kind.

**Recommendation**

Alternative 1: a kind differs from FreeCAD's solid only by OpenVSP's approximation of a defined
shape, which is what the at-stations bound exists for, and every measured case passed it.

**Evidence**

*2026-12-17.* OpenVSP 3.50.5's surface against the defined shape, over the body's size: a pod
9.8 × 10⁻⁵, an ellipsoid 1.87 × 10⁻⁴, four Cobras away from the nose 1.0 × 10⁻⁵ to 6.7 × 10⁻⁵
([oml68_kind_departures.csv](../data/oml68_kind_departures.csv)).

**Decision**

Alternative 1, the whole surface against the at-stations tolerance, as recommended. A pod, an
ellipsoid or a Cobra is sampled on grids of both surfaces' parameters and measured both ways, and
every distance is judged against 0.02 % of its size; the angle, volume and wetted area are judged as
for a loft.

**Rationale**

Given as recommended. Inferred: it judges the kinds by the bound that already measures OpenVSP's
approximation of a defined shape, without a rule that depends on the kind.

**Caveats**

Only one case of each kind has been measured. An elongated ellipsoid may fail, which would be a
finding about OpenVSP's ellipsoid rather than a reason to loosen the bound.

**Where it is recorded**

§6, "A segment without stations is judged over its whole surface against the at-stations
tolerance"; the data in [oml68_kind_departures.csv](../data/oml68_kind_departures.csv).

### OQ-DES-OML69 — How the check treats the Cobra where OpenVSP's surface leaves its own formula — RESOLVED 2026-12-17

**Problem**

FreeCAD builds the Cobra's formula (OQ-DES-OML49), and an exported file is expected to pass the
equivalence check, but OpenVSP's own surface leaves the formula in two places by more than the check
allows: its first span behind the tip has no slope where the formula's nose is round, up to 0.67 %
of the size; and where the aft section is wider than the nose, its tangent search stops short, so
its aft line lies 4.6 × 10⁻⁴ of the size from the formula.

*Posed 2026-12-17, found preparing IP-OML-55 while checking the formula against OpenVSP's surface.*

**Alternatives**

1. **Judged as any other difference.** The whole surface judged as OQ-DES-OML68 decides, with the
   largest difference located. The verdict is true, but an exported Cobra never passes.
2. **The known departures reported apart and left out of the verdict.** The verdict still catches
   errors elsewhere, but the region left out needs a rule, and its measured reach varied from 1.2 %
   to 3.2 % of the length.
3. **A looser tolerance for the Cobra,** about 1 % of the size. One rule that every case passes, but
   an error elsewhere up to 1 % would pass too.

**Recommendation**

Alternative 1: the departures are real differences between OpenVSP's model and the definition,
larger than any the check allows a loft, and the report saying where they lie makes the failing
verdict useful.

**Evidence**

*2026-12-17.* On four Cobras the nose departs by 2.7 × 10⁻³ to 6.7 × 10⁻³ of the size, beyond 0.1 %
for 1.2 % to 3.2 % of the length; the wider-aft Cobra's aft body by 4.6 × 10⁻⁴; the rest of each
body lies on the formula within 0.5 to 1.9 times OpenVSP's own fitting tolerance
([oml68_kind_departures.csv](../data/oml68_kind_departures.csv)).

**Decision**

Alternative 1, judged as any other difference, as recommended. The Cobra's whole surface is judged
as OQ-DES-OML68 decided, the departures included, and the report states where the largest
difference lies.

**Rationale**

Given as recommended. Inferred: leaving the departures out, or widening the bound for them, would
let an analyst trust a nose OpenVSP draws pointed.

**Caveats**

Every exported Cobra fails the check at its nose, and a wider-aft Cobra also along its aft body; for
the Cobra the verdict says that OpenVSP's model departs from the definition, and the report is
where the useful information is.

**Where it is recorded**

§6, "The Cobra is judged as any other difference"; the data in
[oml68_kind_departures.csv](../data/oml68_kind_departures.csv).

### OQ-DES-OML70 — How a superellipse is fitted next to its axes, where its curvature is infinite or climbs too fast — RESOLVED 2026-12-19

**Problem**

OpenVSP's superellipse $|y/a|^m + |z/b|^n = 1$, in its `SUPER_ELLIPSE` cross-section and its Cobra body, is fitted
by a polynomial curve (§3.5). The exponent $m$ shapes the top and bottom of the section and $n$ the two widest points, in the same way.
Where the exponent is between 1/2 and 2, other than 1, the formula's curvature on that axis is infinite, which a polynomial's
cannot be, so the built curve must differ from the formula over a last short stretch. What it does there, and which of §3.5's checks
hold there, was undecided. Where the formula's curvature is zero on the axis the built curve's is zero too, in every alternative.

*Posed 2026-12-17, found fitting the Cobra's surface for IP-OML-55.*

*Re-posed 2026-12-18: widened from exponents just above 2 to every exponent the Cobra takes, 1 to
10, since the project owner asked why exponents from 1 to 2 are refused when a section may have
corners. The refusal had never been decided.*

*Re-posed 2026-12-18 again: widened to OpenVSP's super-ellipse cross-section, with exponents from 0.2
to 20 that differ between the two axes and between top and bottom, since the project owner decided
that every OpenVSP cross-section type is supported.*

*Re-posed 2026-12-19: the range of exponents is no longer asked. Four of the six alternatives still
refused exponents the project owner had already decided to support, and the design still stated the
refusal as its rule. What remains is the fit next to the axes, for which a better construction was
found and measured.*

*Re-posed 2026-12-19 again: the alternatives built a curvature above zero on the axis for exponents between 2 and 3. The
project owner pointed out that zero curvature there is a defining feature of the superellipse. A cap that keeps it was found, and is now
common to every alternative; the question is left with the exponents whose curvature is infinite.*

**Alternatives**

A cap is a short stretch of simple polynomial next to the axis, which joins the rest of the curve with the same position, direction and
curvature. Every alternative builds every exponent within the distance limit.

1. **A cap that uses half of the distance allowed.** Inside it the distance and no-ripple checks hold, outside it all of
   them. All 52 exponent pairs measured pass, with 18 to 123 poles a quarter. The curvature inside is finite, not the formula's, and a
   cusp between 1/2 and 1 gets a small angle at its tip, so it lofts as an ordinary sharp point.
2. **A shorter cap, using one twentieth of the distance allowed.** Closer to the axis by 4 to 9 times, for up to 42 more
   poles and a sharper curvature on the axis, which no check asks for.
3. **As alternative 1, but the cusp is kept for exponents between 1/2 and 1.** The tip is as drawn, but the curve has 4
   curvature maxima and minima too many at every exponent measured.
4. **No cap; only the distance check applies next to the axis.** The simplest rule, but exponents from 1.05 to 1.5
   get 4 to 24 maxima and minima too many.

**Recommendation**

Alternative 1: it builds every exponent without ripple, and departs from the formula only by a distance the design already
allows everywhere on the curve.

**Decision**

Alternative 1, a cap that uses half of the distance allowed, as recommended.

**Rationale**

Given as recommended. That the curvature is zero on the axis wherever the formula's is, for every exponent above 2 among them, is the
project owner's own requirement: it is a defining feature of the superellipse.

**Caveats**

- The curves were measured as numerical pieces. Those for exponents from 1 to 10 are now built in FreeCAD, as the Cobra's sections (IP-OML-72).
- Where the exponent itself changes along a body, the caps change kind at 1 and at 2; OQ-DES-OML101 and OQ-DES-OML102 ask how that is built.
- A cusp between 1/3 and 1/2, or at 1/2 and at 1/3 and below, stays a cusp; how it is lofted is OQ-DES-OML75.
- For an exponent just above 1 the curve turns on its axis with a radius far below a printed wall's thickness, so the wall's inside
  has a corner there, as the formula's own offset does. The offset was not measured.

**Where it is recorded**

- The caps and the checks beside the axes: [§3.5](#35-approximated-cross-sections--the-superellipse), "Next to the axes".
- The data: [oml70_axis_cap.csv](../data/oml70_axis_cap.csv), with caps;
  [oml70_superellipse_axis.csv](../data/oml70_superellipse_axis.csv),
  [oml70_superellipse_below_two.csv](../data/oml70_superellipse_below_two.csv) and
  [oml70_superellipse_range.csv](../data/oml70_superellipse_range.csv), without.

### OQ-DES-OML71 — How the two sides at a sharp point share a second derivative whose parts along the body differ — OPEN

**Problem**

*What the loft builds.* The OML is lofted through stations: cross-sections, each lying in a plane
across the body, at set places along it. Between two stations the surface is made of lengthwise
curves, each running from a point of one station's outline to the matching point of the next. How a
lengthwise curve leaves a station is set by two vectors there:

- the first derivative $\mathbf{D}$ (m), the direction and speed with which the curve leaves the
  station;
- the second derivative $\mathbf{E}$ (m), how fast $\mathbf{D}$ changes as the curve goes on. The
  part of $\mathbf{E}$ at right angles to $\mathbf{D}$ bends the curve. The part along $\mathbf{D}$
  only speeds the curve up or slows it down, and so changes where along the body each of its points
  lies.

Both come from the controls the designer sets on each side of the station, as in OpenVSP:

- the angle θ (rad) at which the side leaves the station, measured from the body's direction,
  positive outward, so a body that narrows leaves its station at a negative angle;
- the strength $S$, a dimensionless multiple of the station's length scale ℓ that sets the speed;
- the curvature $K$, a dimensionless multiple of ℓ that sets how much the curve bends.

ℓ (m) is the station's length scale: the length of the shorter of its two spans, counting both how
far the station's center moves and the larger change in its half width or half height (§2.4).

Let $\hat{\mathbf{x}}$ be the unit vector along the body and $\hat{\mathbf{n}}$ the side's outward
normal: the unit vector in the station's plane at right angles to the outline, pointing out of the
body. Then

$$
\mathbf{D} = \ell S\,(\cos\theta\,\hat{\mathbf{x}} + \sin\theta\,\hat{\mathbf{n}}), \qquad
\mathbf{E} = \ell K\,(\cos\theta\,\hat{\mathbf{n}} - \sin\theta\,\hat{\mathbf{x}}).
$$

$\mathbf{E}$ is at right angles to $\mathbf{D}$, so it bends the curve and leaves its speed alone.
Since $\mathbf{D}$ is tipped from $\hat{\mathbf{x}}$ by θ, $\mathbf{E}$ is tipped from
$\hat{\mathbf{n}}$ by the same θ, and so it has a part along the body:

$$
\mathbf{E}\cdot\hat{\mathbf{x}} = -\ell K \sin\theta .
$$

It is zero only where the side leaves straight (θ = 0) or has no curvature ($K = 0$), and it grows
with the angle (figure, panel B).

*Sharp points.* A sharp point is where a section's outline turns abruptly, such as a rectangle's
square corner, the point C in panel A. The lengthwise curve that starts at C is the edge where the
two sides meet. It belongs to both sides, so it can have only one $\mathbf{D}$ and one $\mathbf{E}$,
and each must lie in both sides' surfaces as they leave the station. A vector lies in a side's
surface there when its part along the body and its part along that side's normal are the side's
own (the derivation is in
[oml_loft.md §4.5](../algorithms/oml_loft.md#45-a-direction-shared-at-a-sharp-point)). The parts
along the two normals can always both be met, since the two normals point in different directions.
The parts along the body must simply be equal.

For $\mathbf{D}$ that is settled (§3.3, OQ-DES-OML59). Each side joined to another through a sharp
point has its strength scaled so that its speed along the body, $\ell S\cos\theta$, is the mean of
the joined sides' speeds. The direction of $\mathbf{D}$, and so the angle, is unchanged.

For $\mathbf{E}$ nothing is decided. The design says $\mathbf{E}$ "is found the same way", but
oml_loft.md §4.5 takes $\mathbf{E}$ as lying along the normal alone, which is true only at θ = 0.
Where two joined sides leave at different angles and have a curvature, their parts of $\mathbf{E}$
along the body, $-\ell K\sin\theta$, differ, and no one $\mathbf{E}$ fits both sides as they are
set.

![a square corner seen along the body; each side's lengthwise curve side-on, with its first and second derivatives; and the part of the second derivative along the body under each alternative](img/oml_layout/sharp_point_second_derivative.svg)

*Worked example.* A span from a 100 mm square to an 80 mm square 50 mm further on, both with square
corners. ℓ = 50.99 mm: the 50 mm span combined with the 10 mm change in half width. The top and
bottom leave at θ = −2°, the two sides at θ = −5°, and every side has $K$ = 0.5. At each corner:

| | Top, θ = −2° | Side, θ = −5° |
| --- | --- | --- |
| Part of $\mathbf{E}$ along the normal, $\ell K\cos\theta$ | 25.48 mm | 25.40 mm |
| Part of $\mathbf{E}$ along the body, $-\ell K\sin\theta$ | 0.890 mm | 2.222 mm |

The corner's curve can have only one part along the body, so at least one side must give up the
value its controls set.

*Where it happens.* There are two ways to reach it:

1. *Set controls.* A section with a square corner whose sides leave at different angles with a
   curvature set, as in the example. A section whose sides have no curvature, or the same angle and
   curvature, has equal parts and is built today.
2. *Blank controls.* A control the designer leaves blank is found by the loft. It solves, side by
   side, for the smoothest lengthwise curves through the run of stations that share it. Where the
   top and the sides are set differently anywhere in the run, their solves find different second
   derivatives. Their parts along the body then differ at every square corner of the run, even with
   no curvature set anywhere. Example: three squares with square corners, the middle one with its
   top and bottom set to leave at −5° and everything else blank. Only a run whose sides are all set
   alike, or one like a straight taper whose second derivatives are all zero, avoids it. Below,
   $-\ell K\sin\theta$ stands for a found $\mathbf{E}$'s part along the body.

*What the loft does now.* It refuses both cases, naming the station and the two sides. So a
square-cornered rounded rectangle, or a polygon, cannot take a curvature with different angles on
its sides. Nor, in nearly every run, can it have controls set on some sides and blank on others.
OpenVSP builds both. Sections without sharp points are not affected, and neither are sharp points
whose sides' parts already agree.

*Why a rule must hold along the whole side.* A side that is straight and stays parallel between its
two stations should be a flat wrap: a surface swept by one profile, the side's shape in the plane of
$\hat{\mathbf{x}}$ and its normal, along the side's straight line (§3.4 item 6). That holds only if
every lengthwise curve along the side has the same parts along $\hat{\mathbf{x}}$ and along the
normal. So whatever is changed at the corner is applied to the side's whole length, as the strength
scaling is. The change moves the side's profile, and the alternatives are compared by how far: the
largest distance between the side's profile under the alternative and its profile with its
curvature as set.

*Posed 2026-12-18, found building IP-OML-63.*

*Re-posed 2026-12-18: widened to second derivatives found for blank controls, which building
IP-OML-64 showed have the same conflict, and far more often. The alternatives are unchanged.*

*Re-posed 2026-12-21: rewritten to stand alone, with the mathematics, a worked example and a figure.
The question, the alternatives and the measurements are unchanged.*

**Alternatives**

In each alternative, $m$ sides of the station are joined to one another through sharp points: four
on a rectangle with four square corners. $e_X = -\ell K_X\sin\theta_X$ is side X's part of
$\mathbf{E}$ along the body as set or found, and $\bar e$ is the mean of the $m$ values. The figure's
panel C shows each alternative on the worked example. The measured moves are in the Evidence.

1. **The mean part along the body.** Each joined side's $\mathbf{E}$ takes $\bar e$ as its part
   along the body and keeps its own part along its normal:
   $$
   \mathbf{E}_X = \bar e\,\hat{\mathbf{x}} + \ell K_X\cos\theta_X\,\hat{\mathbf{n}}_X .
   $$
   In the example both parts become 1.556 mm. The top's $\mathbf{E}$ tips from 2.00° to 3.49° off
   its normal, and the side's from 5.00° to 3.51°. How much each curve bends changes by 0.09 % on the
   top and 0.23 % on the side. What changes is mainly the part along $\mathbf{D}$, +0.67 mm on the
   top and −0.66 mm on the side, which shifts where along the body the curve's points lie.
   *Benefits.* The smallest moves in nearly every case measured: 0.006 to 0.007 mm in the example,
   and at most 0.059 mm with set controls and 0.14 mm with blank ones. It works at every angle,
   including a side at 0°, and with blank controls. It treats the part along the body as the speeds
   are already treated: the joined sides share their mean.
   *Drawbacks.* Each side's $\mathbf{E}$ is no longer at right angles to its $\mathbf{D}$, so the
   curve leaves the station speeding up or slowing down a little where its controls set neither.
   *Prerequisites.* None.
2. **Each curvature scaled.** Each joined side's curvature is scaled, $K'_X = K_X\,\bar e / e_X$, so
   that its part along the body becomes $\bar e$. The direction of its $\mathbf{E}$ is kept, as the
   strength scaling keeps the direction of $\mathbf{D}$. In the example the top's $K$ is multiplied
   by 1.75 and the sides' by 0.70: the top bends 75 % more than set and the sides 30 % less.
   *Benefits.* The same form as the rule for the strengths. Each $\mathbf{E}$ stays at right angles
   to its $\mathbf{D}$.
   *Drawbacks.* The largest moves, 0.23 to 3.0 mm, because a part along the body that is small
   (small $\sin\theta$) must be scaled by a large factor. It cannot be done where one side leaves at
   0° and another does not, since a part of zero cannot be scaled to a mean that is not. With blank
   controls that is common: 4 of the 6 bodies measured.
   *Prerequisites.* None.
3. **No part along the body.** Each joined side's $\mathbf{E}$ keeps only its part along its normal,
   as oml_loft.md §4.5 now models it:
   $$
   \mathbf{E}_X = \ell K_X\cos\theta_X\,\hat{\mathbf{n}}_X .
   $$
   In the example both parts along the body become 0. The bend changes by −0.12 % on the top and
   −0.76 % on the side, and the parts along $\mathbf{D}$ become −0.89 mm and −2.21 mm.
   *Benefits.* Matches the algorithm document as written, and leaves a side at 0° as it is.
   *Drawbacks.* It moves every side whose angle is not zero, even where the joined sides' parts
   already agreed and nothing needed to change: 0.02 to 0.08 mm on the sides in the cases measured,
   and up to 0.43 mm with blank controls.
   *Prerequisites.* None.
4. **Refused.** A station whose joined sides' parts along the body differ is refused, naming the
   station and the sides, as the loft does now.
   *Benefits.* No side ever departs from what its controls set.
   *Drawbacks.* A square-cornered section cannot take a curvature with different angles on its sides.
   Nor, in nearly every run, can it have some sides set and others blank. OpenVSP builds both, and
   it would leave sections of types the project supports (decided 2026-12-18) unbuildable with
   controls OpenVSP accepts.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. It moves the sides least in nearly every case measured, by hundredths of a
millimeter, and by 0.14 mm on the harshest blank body. It works at every angle and with blank
controls. It treats the part along the body as the speeds are treated: the joined sides share the
mean. Alternative 3 moves sides that need no change, alternative 2 moves them by millimeters and
cannot handle a side at 0°, and alternative 4 leaves bodies that OpenVSP builds unbuildable.

**Evidence**

*2026-12-18.* The worked example's span and three harsher ones, built with each alternative
([oml71_sharp_point_curvature.csv](../data/oml71_sharp_point_curvature.csv)). The strengths are
already scaled to equal speeds, and each side is a flat wrap, so its surface is one profile swept
along it. Each cell gives the largest move of the top's profile and of the sides', in mm:

| Top angle, side angle, $K$ | 1: mean | 2: scaled | 3: none along the body |
| --- | --- | --- | --- |
| −2°, −5°, 0.5 | 0.007, 0.006 | 0.57, 0.23 | 0.009, 0.020 |
| −2°, −5°, 1 | 0.014, 0.013 | 1.14, 0.47 | 0.019, 0.042 |
| −3°, −15°, 0.5 | 0.026, 0.013 | 1.52, 0.32 | 0.013, 0.033 |
| −3°, −15°, 1 | 0.053, 0.031 | 3.04, 0.63 | 0.027, 0.077 |
| 0°, −5°, 0.5 | 0.012, 0.010 | cannot | 0, 0.020 |
| 0°, −5°, 1 | 0.025, 0.021 | cannot | 0, 0.042 |
| +5°, −5°, 0.5 | 0.029, 0.020 | 0.69, 0.78 | 0.029, 0.020 |
| +5°, −5°, 1 | 0.059, 0.042 | 1.38, 1.56 | 0.059, 0.042 |

*2026-12-18.* Bodies with blank controls: squares with square corners, 50 mm apart unless stated,
the top and bottom of one station set and everything else blank, measured the same way
([oml71_blank_sides.csv](../data/oml71_blank_sides.csv)). Under each alternative that could be
built, no cross-section crossed itself, and neighboring patches met within 10⁻¹² mm. Largest
move of the top and of the sides, mm:

| Body | 1: mean | 2: scaled | 3: none along the body |
| --- | --- | --- | --- |
| Two squares, the first's top set at −5° | 0.005, 0.005 | cannot | 0.010, 0 |
| Three, a rounded one first with its top set at −5° | 0.0001, 0.0001 | cannot | 0.0002, 0 |
| Three, the middle's top set at −5° | 0.015, 0.015 | cannot | 0.047, 0.031 |
| The same with $K = 0.3$ | 0.018, 0.015 | 1.76, 0.015 | 0.048, 0.031 |
| The same with the curvature blank (curvature not required continuous) | 0.011, 0.011 | 1.21, 0.011 | 0.052, 0.033 |
| The middle's top set at −20°, spans 40 and 90 mm | 0.12, 0.14 | cannot | 0.43, 0.25 |

### OQ-DES-OML72 — Which definition types hold OpenVSP's general fuselage, file and pilot-view sections — OPEN

**Problem**

*Background.* Each station of the OML has a cross-section, and the definition file holds it as one of
a list of types (§3.1). Some types carry a shape's own parameters: a `rounded_rectangle` holds a width,
a height and corner radii. Three are free-form, holding only points and drawing a curve through them:

- a `polygon` joins its points by straight lines;
- a `hermite_spline` joins them by cubic curves, each point's slope found from its neighbors as
  OpenVSP finds it;
- a `bezier_spline` is a chain of cubic Bézier curves. A cubic Bézier curve runs from one end point to
  another and is shaped by two handle points between them: it leaves the first end toward the first
  handle and arrives at the second end from the direction of the second handle, and the longer a
  handle, the farther the curve follows it.

Each free-form type is exported to OpenVSP as its `EDIT_CURVE` type, OpenVSP's own editable curve of
points. A round trip, exporting a definition to OpenVSP's `.vsp3` file and importing it back, should
return every section unchanged.

The project decided on 2026-12-18 that every OpenVSP cross-section type is supported. Three of them
have no definition type yet (figure):

- **`GENERAL_FUSE`, the general fuselage section** (panel A). Four cubic Bézier curves, one in each
  quarter, mirrored left to right. With width $W$ (m), height $H$ (m) and the station's center at the
  origin, $y$ to the right and $z$ up, the right half's upper curve runs from the top
  $(0,\ H/2)$ to the widest point $(W/2,\ m H/2)$, and its lower curve from there to the bottom
  $(0,\ -H/2)$. $m$ is OpenVSP's `MaxWidthLoc`, the widest point's height as a fraction of the half
  height. From OpenVSP 3.50.5's source (`GeneralFuseXSec::UpdateCurve`), the handles are

  $$
  \begin{aligned}
  \text{upper:}\quad & (0,\ \tfrac{H}{2}) + (\tfrac{s_1 W}{3},\ 0), \qquad
  (\tfrac{W}{2},\ \tfrac{mH}{2}) + \tfrac{s_2 H}{3}\,(-\cos\alpha,\ \sin\alpha), \\
  \text{lower:}\quad & (\tfrac{W}{2},\ \tfrac{mH}{2}) + \tfrac{s_3 H}{3}\,(-\cos\beta,\ -\sin\beta), \qquad
  (0,\ -\tfrac{H}{2}) + (\tfrac{s_4 W}{3},\ 0),
  \end{aligned}
  $$

  where α (`TopTanAngle`) is the angle at which the upper curve arrives at the widest point and β
  (`BotTanAngle`) the angle at which the lower curve leaves it, both measured from the horizontal,
  and $s_1$ to $s_4$ are the strengths `TopStr`, `UpStr`, `LowStr` and `BotStr`, dimensionless. At
  α = β = 90° the two curves run straight down at the widest point and meet smoothly; otherwise they
  meet at a corner, which a tenth parameter, `CornerRad`, can round. How a rounded corner is built is
  a separate question, OQ-DES-OML73. That leaves nine parameters: $W$, $H$, $m$, α, β and four
  strengths. The default, with every strength 0.83, is nearly a circle. The section can reach past
  $W/2$: in panel A's second case it is 3.11 m wide with $W$ = 3 m.
- **`FILE_FUSE`, a section read from a file** (panel B). OpenVSP reads a file of points, stores them
  scaled to a width and height of 1, and draws a closed curve through them, cubic between each two
  points, scaled by the section's width and height. Each point's parameter $t$, the value that says
  where around the outline it lies (0 at the right, 1 at the bottom, 2 at the left, 3 at the top, 4
  back at the right), is recomputed from the scaled points whenever the width or height changes: it
  is the length along the points from the start of the point's quarter, over that quarter's length.
- **`AC25_773`, the pilot's view outline** of the FAA's Advisory Circular 25.773 (panel C). A polygon of
  10 corners in fixed numbers, 140 across and 62 high in whatever unit the model uses, with one
  choice: the pilot's left or right seat, each the mirror image of the other.

All three are curves FreeCAD holds exactly: cubic curves and straight lines. Each is also exactly a
curve one of the free-form types can hold: the general fuselage section a `bezier_spline` of 12
points (four curves, each with one end point and two handles of its own), the file section a
`hermite_spline` through the file's points, and the pilot's view a `polygon` of its corners. What is
undecided is whether each is held as a type of its own, with OpenVSP's parameters, or as the
free-form type that is the same curve.

![the three OpenVSP section types seen along the body: the general fuselage section with its Bézier handles at the default and with a lowered widest point and unequal angles; a file section's points and the curve through them; and the pilot's view polygon for each seat](img/oml_layout/general_section_types.svg)

*What it changes.* A section held as a free-form type has the same shape but not the same
parameters. The designer edits points instead of a width or an angle, and the export writes an
`EDIT_CURVE`, so the round trip does not return the type it began with. Nothing else depends on the
choice: the loft builds the same surface either way.

*Posed 2026-12-18, found reading the types the design had refused.*

*Re-posed 2026-12-21: rewritten to stand alone, with each type's construction, a figure and an
example. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Each has its own type,** `general_fuselage`, `file_fuselage` and `pilot_view`, holding
   OpenVSP's parameters.
   *Benefits.* Every section comes back from a round trip as the type it was, its parameters
   unchanged. A file section's $t$ is recomputed from its width and height as OpenVSP recomputes it.
   *Drawbacks.* Three types to add to the definition file, its schema and the import and export. Two
   of them hold nothing a free-form type cannot: a `hermite_spline` already holds the file's points,
   and the pilot's view has no dimension to edit, only the seat.
   *Prerequisites.* None.
2. **Each is read as the free-form type that is the same curve.**
   *Benefits.* Nothing is added to the definition file.
   *Drawbacks.* A general fuselage section loses its nine parameters, so making it wider means moving
   12 points consistently by hand. None of the three is exported as its own type.
   *Prerequisites.* None.
3. **`GENERAL_FUSE` has its own type; the other two are read as `hermite_spline` and `polygon`.**
   *Benefits.* Keeps the parameters of the one type that has any beyond its points, and adds one
   type.
   *Drawbacks.* A `FILE_FUSE` or `AC25_773` station comes back from a round trip as an `EDIT_CURVE`
   of the same shape. A `hermite_spline` keeps each point's $t$ as read, where OpenVSP recomputes a
   file section's whenever its width or height changes. So if the width is changed afterwards, the
   two tools place the points at different $t$, and the curve between the points, and which points
   the loft joins, differ. On the 20 points of panel B, doubling the width moves some points' $t$ by
   up to 0.11, a ninth of a quarter of the outline.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. A type of its own earns its place where it holds parameters a designer sets, and only
the general fuselage section has any. The file section's drift in $t$ arises only when its width is
changed after import, and the pilot's view has nothing to change.

**Evidence**

*2026-12-18.* Each type was set at a station of an OpenVSP 3.50.5 fuselage, its surface sampled
there at 8 001 points, and compared both ways with the curve built from the source's rule
([oml72_section_types.csv](../data/oml72_section_types.csv)). The general fuselage section's rule is
the one above. The file section's was taken as a closed cubic whose slope at each point is the
central difference of the points beside it, with $t$ even in length within each quarter.

| Type | Curve | Size | Largest distance |
| --- | --- | --- | --- |
| `GENERAL_FUSE`, default, and with angles of 60° and 110° | four cubic Béziers | 3 m | 8.0 × 10⁻¹⁶ m |
| `FILE_FUSE`, 20 and 40 points | a closed cubic, slopes the central differences | 3 m | 7.2 × 10⁻⁶ m |
| `AC25_773`, each seat | a polygon of 10 corners, 140 across | 140 | 2.6 × 10⁻¹⁴ |

The general fuselage section and the pilot's view agree to rounding. The file section's 7.2 × 10⁻⁶ m
is OpenVSP's own: its surface passes up to 10⁻⁶ m from the file's points. It is a hundredth of the
equivalence check's limit at a station, 0.02 % of the size (§6). OpenVSP gives the pilot's view in
fixed numbers whatever the model's unit, so the station is 140 of the model's units across.

*2026-12-21.* The figure's three panels were sampled from OpenVSP 3.50.5 at 400 to 2 000 points per
section. The pilot's view was counted as 10 corners, not the 12 first recorded, and its two seats
were confirmed to be mirror images. The seat is set by `CockpitSide` values 1 and 2. On the file
section of panel B, each point's $t$ was recomputed by OpenVSP's rule at widths of 3 m and 6 m.

### OQ-DES-OML73 — How a rounded joint between two curved segments is built — OPEN

**Problem**

*Where a joint is rounded.* A cross-section's outline is a chain of segments, curves or straight
lines. Where two meet at an angle, the joint is a corner. Two of OpenVSP's cross-section types can
round such a joint by a radius $r$ (m):

- the general fuselage section `GENERAL_FUSE`, whose upper and lower curves meet at its two widest
  points (OQ-DES-OML72 describes it). Unless both meet the widest point vertically, they meet at an
  angle, and its `CornerRad` rounds both widest points with $r$ = `CornerRad` × the section's height;
- the edit curve `EDIT_CURVE`, at any of its points.

The definition file has no field for such a radius, so the import refuses an edit curve that uses one.
The project decided on 2026-12-18 that every OpenVSP cross-section type is supported, which needs
one. What the field builds is undecided.

*The turn.* At the joint $\mathbf{J}$ let $\hat{\mathbf{u}}$ be the unit tangent of the segment that
arrives and $\hat{\mathbf{v}}$ that of the segment that leaves, both in the direction of travel
around the outline. The turn φ (rad) is the angle between them,
$\cos\varphi = \hat{\mathbf{u}}\cdot\hat{\mathbf{v}}$: 0 where the outline goes straight on, 90° at a
square corner.

*The round a designer would expect.* Between two straight segments, a round of radius $r$ is the
circular arc of that radius tangent to both, as a rounded rectangle's corner is. It touches each
segment at the distance

$$
\ell = r\tan\frac{\varphi}{2}
$$

from the joint, its center lies on the corner's bisector at $r/\cos(\varphi/2)$ from the joint, and
its curvature is $1/r$ throughout. The same definition extends to curved segments: the arc of
radius $r$ tangent to both curves, its center where the two curves' inward offsets by $r$ cross.

*What OpenVSP 3.50.5 builds.* Its rule, read from the Code-Eli library it is built with (the fork at
commit 709ed73, `piecewise::round`) and confirmed against its surface within 1.6 × 10⁻⁵ m
(Evidence), uses only the two tangents at the joint:

1. Each segment is cut at the point $\mathbf{A}$ (on the arriving segment) and $\mathbf{B}$ (on the
   leaving one) whose straight distance from the joint is $\ell = r\tan(\varphi/2)$.
2. A circle of radius $r$ is placed toward the joint: with $\hat{\mathbf{e}}$ the unit vector from the
   cuts' midpoint $(\mathbf{A}+\mathbf{B})/2$ to the joint, its center is
   $\mathbf{C} = \mathbf{J} - \hat{\mathbf{e}}\,r/\cos(\varphi/2)$, and its point nearest the joint is
   $\mathbf{Q} = \mathbf{C} + r\,\hat{\mathbf{e}}$.
3. Two cubic Bézier curves join $\mathbf{A}$ to $\mathbf{Q}$ and $\mathbf{Q}$ to $\mathbf{B}$. A cubic
   Bézier curve runs between two end points and is shaped by two handle points between them: it
   leaves the first end toward the first handle and arrives at the second end from the direction of
   the second. Each handle here has length $h = \tfrac{4}{3}\tan(\varphi/8)\,r$. At $\mathbf{A}$ and
   $\mathbf{B}$ the handles follow the segments' own tangents there, and at $\mathbf{Q}$ they follow
   the direction from $\mathbf{A}$ to $\mathbf{B}$.

Between straight segments this is the expected round: $\mathbf{A}$ and $\mathbf{B}$ are where the arc
touches the lines, $\mathbf{C}$ is its center, and each cubic is the usual cubic stand-in for a
circular arc of angle φ/2, which keeps within 4 × 10⁻⁶ $r$ of the arc at a 90° turn and
2.4 × 10⁻⁵ $r$ at 120°.

Between curved segments it is not. The curves bend away from their tangents before $\ell$ is reached,
so the cuts are not where an arc of radius $r$ would touch, the circle is not tangent to either curve,
and the cubics' curvature is not $1/r$ (figure).

![a general fuselage section rounded at its widest points; the joint enlarged, with OpenVSP's cuts, its circle and its round beside the circular arc of radius r tangent to both curves; and the curvature along OpenVSP's round](img/oml_layout/rounded_joint.svg)

*Worked example.* A general fuselage section 2.5 m wide and 3 m high whose curves meet the widest
point at 45° from the horizontal, a turn of 90°, rounded with $r$ = 0.45 m. OpenVSP cuts each curve
0.450 m from the joint and places its circle's center 0.636 m from it. The arc of radius 0.45 m tangent
to both curves touches them 0.328 m from the joint, with its center 0.580 m from it. The two rounds
are 57 mm apart at their middles, 1.9 % of the section's size, and OpenVSP's curvature runs from 0.53
to 1.01 times $1/r$, so it is nearly twice as gentle as the radius asked for over much of the round.

*Why it matters.* The design builds a section that names a geometric object as that object ("exact to
intent", §3.1) and one that is a set of polynomials as those polynomials ("exact to the curve"). A
radius names an arc, but OpenVSP's round is a pair of cubics. The two differ by far more than the
equivalence check allows at a station, 0.02 % of the section's size (§6), so whichever is built, a
section with a large round between curves fails that check against the other.

*Posed 2026-12-18, found reading OpenVSP's general fuselage section.*

*Re-posed 2026-12-21: rewritten to stand alone, with OpenVSP's rule written out from the Code-Eli
source it is built with, a worked example and a figure. The question, the alternatives and the
measurements are unchanged.*

**Alternatives**

1. **The circular arc of radius $r$ tangent to both curves.** Its center is where the two curves'
   inward offsets by $r$ cross, found numerically to rounding; the arc is then held exactly, as a
   rational curve.
   *Benefits.* The radius means what it says, and it is the least radius of curvature at the round,
   which a wall's inward offset depends on: an offset deeper than the least radius folds. One rule
   with the rounded rectangle's corners.
   *Drawbacks.* The section is not OpenVSP's: in the example its round lies 57 mm from OpenVSP's, and
   every case measured but the smallest round fails the equivalence check at the station. The
   curvature steps from the curves' to $1/r$ at the arc's two ends, as at a rounded rectangle's
   corner.
   *Prerequisites.* None.
2. **OpenVSP's two cubics,** built by the rule above.
   *Benefits.* The section OpenVSP draws, so an import and an export pass the check.
   *Drawbacks.* The radius is nominal. Its curvature runs from 0.53 to 1.13 times $1/r$ in the cases
   measured, so at its tightest the round bends 13 % more sharply than the radius asked for, and a
   wall offset can fold where the designer expected none.
   *Prerequisites.* None.
3. **An arc where both segments are straight, OpenVSP's cubics where either is curved.**
   *Benefits.* Between straight segments the true arc, which OpenVSP's cubics already approximate
   within 2.4 × 10⁻⁵ $r$, well inside the check; between curves, the curve OpenVSP draws.
   *Drawbacks.* One parameter builds two kinds of round depending on the segments beside it, so
   curving a straight segment even slightly changes how its round is built.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. Between straight segments, both tools mean the same arc, and holding it exactly
costs nothing. Between curved segments, OpenVSP's rule is the only definition the shape has, and an
arc in its place would move the section by up to 2 % of its size without the designer asking for it.

**Evidence**

*2026-12-18.* `GENERAL_FUSE` sections 2.5 m wide and 3 m high in OpenVSP 3.50.5, with the angles and
radii below. OpenVSP's rule, rebuilt from Code-Eli's `piecewise::round`, reproduces its surface
within 1.6 × 10⁻⁵ m, and was compared with the exact tangent arc
([oml73_rounded_joints.csv](../data/oml73_rounded_joints.csv)):

| Turn at the joint | Radius | OpenVSP from the arc | Of the 3 m size | Curvature times $r$ |
| --- | --- | --- | --- | --- |
| 20° | 0.30 m | 0.44 mm | 0.015 % | 1.08 to 1.09 |
| 60° | 0.15 m | 1.0 mm | 0.034 % | 0.95 to 0.98 |
| 60° | 0.45 m | 7.8 mm | 0.26 % | 0.86 to 0.96 |
| 60°, widest point low | 0.30 m | 2.8 mm | 0.094 % | 0.79 to 1.13 |
| 90° | 0.15 m | 8.4 mm | 0.28 % | 0.82 to 0.98 |
| 90° | 0.45 m | 57 mm | 1.9 % | 0.53 to 1.01 |

An edit curve's round uses the same routine and was not measured.

*2026-12-21.* The rule was rebuilt again from the source of the Code-Eli fork OpenVSP 3.50.5 is built
with, and written out above. On the six sections it lies within 1.6 × 10⁻⁵ m of OpenVSP's surface,
sampled at 8 001 points, and it gives every number in the table again. The master branch of Code-Eli
has a different `round`, which cuts each segment a length $r$ along it; it does not match OpenVSP
3.50.5, missing its surface by 3 to 9 cm. On two straight segments of length 2 m with $r$ = 1 m, the
rule's round lies within 4 × 10⁻⁶ $r$ of the arc of radius $r$ at a 90° turn, 4 × 10⁻⁷ $r$ at 60° and
2.4 × 10⁻⁵ $r$ at 120°.

### OQ-DES-OML74 — How the loft lays out an ellipse, a superellipse, an airfoil and a general fuselage section — RESOLVED 2026-12-20

**Problem**

The loft joins the points of two stations that have the same value of a section parameter, so each station needs a layout: how
that parameter runs around it. Layouts were decided for points, circles and rounded rectangles, which are cut into matched pieces,
and for spans that touch a free-form station, which are joined at equal values of OpenVSP's parameter $t$. Neither covered an
ellipse, a superellipse, an airfoil or a general fuselage section, so no body with one could be built. Joined at equal $t$ to a
rounded rectangle they leave an edge along the body, and an angle or a curvature on them, measured from a normal that is
not a ratio of polynomials, multiplies the surface's degree toward FreeCAD's limit of 25.

*Posed 2026-12-18, when every OpenVSP cross-section type was brought into scope.*

*Re-posed 2026-12-19: alternative 4 added. The alternatives had been measured only with the surface leaving straight, and with an
angle alternative 2 exceeds FreeCAD's degree limit in common cases.*

**Alternatives**

1. **At equal $t$, as a free-form station.** The points OpenVSP joins, by a rule already decided for free-form sections, but with
   edges of 2.0° to 6.3° along the body beside every rounded rectangle measured.
2. **In pieces, as a circle.** Cut at the neighbor's proportions, its half sides reshaped as a circle's are. No edges, but reshaping
   multiplies degrees: with an angle set a superellipse beside a rounded rectangle would need degree 30 to 45 and be refused.
3. **An ellipse and a superellipse in pieces; an airfoil and a general fuselage section at equal $t$.** No edges for the first two, but two
   rules, and the largest edges measured, 4.9° to 6.3°, on an airfoil.
4. **In pieces, each section keeping its own parameter.** Cut at the neighbor's proportions, but only the rounded rectangle's straight
   sides are reshaped. No edges, with or without an angle, at degree 12 or less (derived). It joins slightly different points from OpenVSP's, and holds the
   normal to 10⁻⁶ rad or so, not exactly.

**Recommendation**

Alternative 4. It has no edges, as alternative 2, and it alone stays within FreeCAD's degree limit when an angle or a curvature is set.

**Evidence**

*2026-12-18.* The section halfway between a 100 mm × 60 mm rounded rectangle and seven smooth sections had a kink of 2.8° to 6.3° joined at equal
$t$ and none in pieces, with the curvature within 5 % of the sharper station's or below it
([oml74_section_layouts.csv](../data/oml74_section_layouts.csv)). OpenVSP's spacing of $t$ on each type is in
[oml74_openvsp_spacing.csv](../data/oml74_openvsp_spacing.csv).

*2026-12-19.* With alternative 4, 23 spans had no kink above 0.001°, with angles of 0°, −10° and −30°, and every straight side needed
degree 3 ([oml74_own_parameter.csv](../data/oml74_own_parameter.csv)).

**Decision**

Alternative 4, in pieces, each section keeping its own parameter, as recommended.

**Rationale**

Given as recommended.

**Caveats**

- The surface differs from OpenVSP's between stations, as it does beside a circle, so an export adds stations.
- The measurements were made on the section halfway along, in numpy. The degrees and the solids are measured when each type is built.
- Four different sides on such a section are [OQ-DES-OML95](#open-questions), and a cusp is [OQ-DES-OML75](#open-questions).

**Where it is recorded**

- The layout: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), item 13.
- The data: [oml74_section_layouts.csv](../data/oml74_section_layouts.csv), [oml74_own_parameter.csv](../data/oml74_own_parameter.csv) and
  [oml74_openvsp_spacing.csv](../data/oml74_openvsp_spacing.csv).

### OQ-DES-OML75 — How a station with a cusp is lofted — OPEN

**Problem**

*What the loft builds.* The body is lofted through *stations*: cross-sections across the body at
set positions along it. Between two stations every point of a section is carried to the matching
point of the next along a *lengthwise curve*. How each lengthwise curve leaves a station is set by
its *first derivative* there, a vector $\mathbf{D}$ (m), which has a part along the body and a part
across it. On each side of a section the across part along the side's *outward normal* (the unit
vector at right angles to the outline, pointing out of the body) is

$$
s = \ell\,S\sin\theta ,
$$

where $\ell$ (m) is the station's length scale (the shorter of the two spans next to it, measured
with the section's change in size), $S$ the strength and θ (rad) the angle at which the surface
leaves the station, negative when it leans inward. Together with the part along the body,
$\ell S\cos\theta$, this keeps the side at its set angle.

*A sharp point, and a cusp.* A *sharp point* is a point of a section's outline where its direction
jumps, as at a square corner. There the two sides, A and B, must leave the station along one
lengthwise curve, so they share one $\mathbf{D}$. Its across part $\mathbf{p}$ must meet both
sides' requirements at once (§3.3, derived in
[oml_loft.md §4.5](../algorithms/oml_loft.md#45-a-direction-shared-at-a-sharp-point)):

$$
\mathbf{p}\cdot\hat{\mathbf{n}}_A = s_A, \qquad \mathbf{p}\cdot\hat{\mathbf{n}}_B = s_B .
$$

With φ the angle between the two normals and $c = \cos\varphi$, the solution is
$\mathbf{p} = \alpha\hat{\mathbf{n}}_A + \beta\hat{\mathbf{n}}_B$ with

$$
\alpha = \frac{s_A - c\,s_B}{1 - c^2}, \qquad \beta = \frac{s_B - c\,s_A}{1 - c^2},
$$

and for equal parts $s$ its length is $s/\cos(\varphi/2)$. The angle of the tip itself is
$180° - \varphi$. A *cusp* is a sharp point whose tip has no angle at all: the two sides arrive
along one line from the same side, so they touch there, the tip has no thickness, and their
outward normals point in opposite directions (φ = 180°, $c = -1$). Then $1 - c^2 = 0$ and the
equations above have no solution. Written out, the second requirement becomes
$\mathbf{p}\cdot\hat{\mathbf{n}}_A = -s_B$, which agrees with the first only when $s_A = -s_B$.
Two sides at the same angle ask for opposite things, unless that angle is zero.

*A worked example.* Panel A's star, 100 mm across, lofted 50 mm to the same star at 0.8 of its size,
with $\ell$ = 50 mm, $S$ = 1 and θ = −5° on every side, has $s$ = 50 sin(−5°) = −4.36 mm. At the
right-hand tip side A asks for $\mathbf{p}$ to be 4.36 mm downward and side B for 4.36 mm upward. If
each side takes its own, the two sides part along the span by up to 1.28 mm, a gap in the body. If
they share one, it can only be the direction straight along the body, $\mathbf{p} = 0$, and the
sides keep their −5° only away from the tip. Panel C shows the two normals and how the length of
$\mathbf{p}$ grows as a tip closes: 3.9 $s$ at a tip of 30°, 57.3 $s$ at 2°, and no finite value at
0°.

![sections with cusps: a star of exponent 0.5, one of exponent 0.3, and a crescent; the star's tip as drawn, opened to 2° and cut off; and the two opposite normals at a cusp, with the shared direction's length against the tip's angle](img/oml_layout/cusp_tips.svg)

*Which sections have a cusp* (panel A), among the values the definition allows:

- a superellipse with either exponent of either half 0.5 or less, at the two points that exponent
  shapes. OpenVSP allows exponents down to 0.2. Between 0.5 and 1 the outline also arrives along the
  axis, but the fit decided in OQ-DES-OML70 gives its tip a small angle, so it is an ordinary sharp
  point. At exactly 0.5 the curve is the star of four cubic Bézier curves the evidence below measures:
  one quarter, from (50, 0) mm to (0, 50) mm with handles a third of the way in, is
  $y = 50(1-w)^2$, $z = 50w^2$ for $w$ from 0 to 1, so $\sqrt{y} + \sqrt{z} = \sqrt{50}$;
- a superellipse whose widest points are set more than one half-height above its center or below
  it, which OpenVSP allows up to 10. The half on that side then has a negative height and folds back
  inside the other, and the outline is a crescent. Its two horns are cusps when the exponent at the
  widest points is above 1 or at most 0.5. At 1 they are sharp points with an angle. Between 0.5 and 1
  each half ends at the small angle OQ-DES-OML70's fit gives it, so a horn is a narrow sharp point
  where the two halves' angles differ and a cusp where they are equal;
- an airfoil whose two surfaces leave the trailing edge in one direction: a Kármán–Trefftz airfoil
  with an edge angle of 0, which the definition allows; a CST airfoil whose last upper and last lower
  coefficients are equal, since the slope of each surface at the trailing edge is minus its last
  coefficient; and an airfoil given by points whose curve ends so;
- a `bezier_spline`, a chain of cubic Bézier curves drawn by hand, wherever its designer puts both
  handles of a point on one line on the same side of it.

The NACA 6-series airfoils were listed here before as closing at no angle. Measured on 2026-12-21,
a built NACA 64-012 closes at 0.23° with OpenVSP's curve and at 0.30° with the spline, so it is a
narrow sharp point and not a cusp. A cambered 6-series or 16-series airfoil whose mean line is
infinitely steep at the trailing edge is the subject of OQ-DES-OML84 and OQ-DES-OML81.

*What the loft does today, and why it must change.* The loft refuses a cusp (§3.3, decided in
OQ-DES-OML59). That was decided when the only section that could have one was a hand-drawn
`bezier_spline`, whose handles can be turned slightly to avoid it. On 2026-12-18 the project
decided that every OpenVSP cross-section type and every exponent is supported, and OpenVSP lofts
all of the sections above, so the refusal goes. What remains open is the tip the loft builds.

*The second difficulty: FreeCAD's cuts.* Every later step cuts the body into printed parts by
*Booleans*: FreeCAD's operations that return the part of a solid inside a box (the common) or the
solid with the box removed (the cut). A cut is counted right here when both results pass FreeCAD's
validity check, neither is empty, and their volumes add to the whole within 10⁻⁵ of it. A solid with
a cusp along it passes the validity check, but 6 of the 14 cuts measured on two such bodies came out
wrong without an error, the common empty and the cut returning the whole volume.

*What is affected.* Only stations with a cusp. A body without one is unchanged by any alternative.
The *equivalence check* that compares the built body with OpenVSP's allows the two to differ at a
station by 0.02 % of the body's size; a fitted section is held to a tenth of that, 0.002 %.

*Posed 2026-12-18, when every OpenVSP cross-section type was brought into scope.*

*Re-posed 2026-12-19: refusing a cusp was dropped from the alternatives, since the project owner had
already decided that every section type, and every exponent of a superellipse, is supported.*

*Re-posed 2026-12-21: rewritten to stand alone, with the equations at a sharp point, a worked
example, a figure of the sections and tips, and every section the definition allows that has a
cusp. The NACA 6-series was removed from that list, since a 64-012 measured closes at 0.23°, and
the CST airfoil with equal last coefficients was added. The question, the alternatives and the
measurements are unchanged.*

**Alternatives**

In every alternative the lengthwise curve at the tip leaves straight along the body,
$\mathbf{p} = 0$, which is the only direction both sides can share at a cusp. On each side the
outward part fades in linearly with the side's parameter, from 0 at the tip to the full $s$ at the
side's other end, as the part the shared direction adds does at other sharp points (§3.3). So each
side reaches its set angle only away from the tip. Between the stations the tip follows the two
stations' own tips. In alternative 2 the opened tip is 2°, where §3.3's shared direction would be
57.3 $s$ long, 250 mm in the example; it keeps $\mathbf{p} = 0$ there as the cusp would.

1. **Lofted with the cusp as it is.** The section is built exactly as defined.
   *Benefits.* The section is exactly the one drawn, and nothing is reported as changed.
   *Drawbacks.* FreeCAD's cuts fail without an error: 3 of 7 cuts on each of the two bodies
   measured. Of the nine spans built with the shared direction, the one at +5° failed FreeCAD's
   self-intersection check.
   *Prerequisites.* None.
2. **Lofted with the tip opened slightly.** On each side the piece next to the cusp, the first 2 %
   of the side's parameter (on the star of exponent 0.5, the last 1.98 mm before the tip, where the
   star is 0.04 mm thick), is split
   off exactly, and its handle at the tip is turned outward by 1°. The rest of the side is unchanged,
   and the piece still joins it smoothly, since the handle at the joint is not moved. The tip then
   has an angle of 2° and is an ordinary sharp point (panel B). The station is reported as changed,
   with the distance it moved.
   *Benefits.* All 14 cuts measured come out right. The section moves by at most 0.0052 mm on a
   section 100 mm across, 0.005 % of its size, a quarter of the equivalence check's limit at a
   station.
   *Drawbacks.* The section is not exactly the one drawn, and it moves more than the 0.002 % a fit
   is held to, so that limit must make an exception at the tip. The 2 % and 1° come from two stars of
   one size: opening 0.5 % of the side, or by 0.1°, still left wrong cuts (table below).
   *Prerequisites.* The opening confirmed on a cusped airfoil's trailing edge and at the body sizes
   used.
3. **Lofted with the tip cut off** at a stated width, leaving a narrow flat across the tip, as a
   blunt trailing edge has (panel B).
   *Benefits.* Two ordinary corners in place of the cusp, and a tip of a width that can be printed.
   *Drawbacks.* A cusp stays thin for a long way back. On the star, the half-thickness $d$ mm from
   the tip is $d^2/200$ mm, so a flat 0.02 mm wide, 0.02 % of the size, lies $d = \sqrt{2}$ = 1.41 mm
   back: the tip loses 1.4 % of the size, 70 times the equivalence check's limit.
   *Prerequisites.* The width chosen. Not built or measured; the length above follows from the curve.

**Recommendation**

Alternative 2. It supports every section with a cusp, moves it by less than the equivalence check
can see, and gives a solid whose cuts can be trusted. The exact cusp of alternative 1 gives wrong
parts without a warning, and alternative 3 moves the section far more than the check allows.

**Evidence**

*2026-12-18.* Four-pointed stars 100 mm across, each side one cubic Bézier curve tangent to both
axes, lofted 50 mm to the same star at 0.8 scale, with a strength of 1 at both stations and angles of
−5°, 5° and −20°, for three depths of star (handles 0.1, 1/3 and 0.6 of the 50 mm half-width in
from each tip), built in FreeCAD 1.1.3
([oml75_cusps.csv](../data/oml75_cusps.csv)):

| Direction at the cusp | Sides apart at the cusp | Built as one valid closed solid |
| --- | --- | --- |
| Each side's own angle | 1.28 mm at ±5°, 5.02 mm at −20° | none of 9 |
| Straight along the body | 0 | all 9, of the volume found by slicing within 1.5 × 10⁻⁶ |

*2026-12-18.* Two of those stars at −5°, each cut by seven boxes, a cut counted right when both parts
are valid and not empty and their volumes add to the whole within 10⁻⁵
([oml75_opened_tips.csv](../data/oml75_opened_tips.csv)):

| Tip | Section moved by up to | Cuts right, of 14 |
| --- | --- | --- |
| The cusp as drawn | 0 | 8 |
| Opened 1° over 2 % of the side | 0.0052 mm | 14 |
| Opened 0.1° over 2 % | 0.0005 mm | 12 |
| Opened 1° over 0.5 % | 0.0013 mm | 8 |
| Opened 5° over 0.5 % | 0.0065 mm | 9 |

The wall of a printed part, an inward offset of such a body, was not built.

*2026-12-20.* Narrow trailing edges that are not cusps, now that airfoils are lofted. A CST airfoil 100 mm long was given eight trailing-edge angles, 30°, 12°, 5°, 2°, 1°, 0.5°, 0.23° and 0.1°, and
lofted straight to itself at 0.8 of its size and to a circle. Every body was one valid solid, and all seven cuts of each were right
([oml75_narrow_tips.csv](../data/oml75_narrow_tips.csv)). The same held for a NACA 64-012 and a 64A010. So an edge of 0.1° does not by itself spoil the cuts, and on these airfoils an opening
smaller than alternative 2's 2° would do. A star opened by 0.1° on each side still left 2 wrong cuts of 14, and why the two differ was not found.
The uneven weights that emptied other airfoils' cuts (§3.3 item 13) are not the cause there, since the stars' curves have equal weights.

*2026-12-21.* The trailing edge of the NACA 64-012 as built: its two surfaces leave the edge at
±0.116° with OpenVSP's curve and ±0.148° with the spline, so it is not a cusp. The star of the
evidence above, with handles a third of the way in, is exactly the superellipse of exponent 0.5, as
its formula shows; the half-thickness near its tip, $d^2/200$ mm, and the 1.28 mm gap at ±5° were
worked from the curves and agree with the table.

### OQ-DES-OML76 — Whether the crease an angle leaves where an outline's curvature jumps is removed — OPEN

**Problem**

*What the loft builds.* The body is lofted through *stations*, cross-sections across it at set
positions. Between two stations each point of one section is carried to its matching point on the
next along a *lengthwise curve*, a cubic in a parameter $u$ that runs from 0 at one station to 1 at
the other. How each lengthwise curve leaves a station is set by its *first derivative* there,

$$
\mathbf{D} = \ell S\,(\cos\theta\,\hat{\mathbf{x}} + \sin\theta\,\hat{\mathbf{n}}),
$$

where $\hat{\mathbf{x}}$ is the unit vector along the body, $\hat{\mathbf{n}}$ the outline's *outward
normal* (the unit vector at right angles to the outline, pointing out of the body), $\ell$ (m) the
station's length scale, $S$ the strength and θ the angle at which the surface leaves the station.
Write $s = \ell S\sin\theta$ for the part along the normal. A station may also set a curvature,
which enters the second derivative in the same way.

*Where the crease comes from.* A rounded rectangle's outline is straight sides joined by circular
corners of radius $R$; the point where a side meets a corner is a *joint*. Measure the outline by its
arc length σ, and let $\hat{\mathbf{t}}$ be the unit tangent and κ the curvature, 0 on a side and
$1/R$ on a corner. The normal turns at the rate $d\hat{\mathbf{n}}/d\sigma = -\kappa\,\hat{\mathbf{t}}$,
so

$$
\frac{d\mathbf{D}}{d\sigma} = -\frac{s}{R}\,\hat{\mathbf{t}} \ \text{on a corner}, \qquad
\frac{d\mathbf{D}}{d\sigma} = \mathbf{0} \ \text{on a side}.
$$

It jumps by $s/R$ at each joint. The surface's direction around the body at a point of a lengthwise
curve, $\mathbf{T} = \partial\mathbf{X}/\partial\sigma$, is built from both stations' outlines and
derivatives, each weighted by its cubic Hermite basis function. The station's $\mathbf{D}$ enters
with the weight $h(v) = v(1-v)^2$, $v$ the fraction of the span measured from that station, so
across the joint $\mathbf{T}$ changes by

$$
\Delta\mathbf{T} = h(v)\,\frac{s}{R}\,\hat{\mathbf{t}} .
$$

If the rest of $\mathbf{T}$ runs along $\hat{\mathbf{t}}$, as it does when the next station's side
is parallel to this one's, the change only lengthens or shortens $\mathbf{T}$, which slides points
along the side within the surface, and nothing creases. Otherwise $\mathbf{T}$ turns abruptly at
the joint, and the surface has a *crease*: a line along the body from the joint across which the
surface changes direction. The crease is zero at both stations, where $h = 0$, and largest between
them. It is the angle between the two surfaces' normals at the joint.

![the outward normals at a rounded rectangle's joint, and the surface's movement along the side there as built and as corrected](img/oml_layout/joint_crease.svg)

*A worked example* (second figure). An 85 mm circle, a 100 mm square with 10 mm corners 50 mm on,
set at θ = −10°, and the same square 50 mm further. Here $\ell$ = 50 mm and $S$ = 1, so
$s$ = 50 sin(−10°) = −8.68 mm and the jump $s/R$ = −0.868. The crease is largest 21 mm from the
circle, 29 mm from the square, where $v$ = 0.58 and $h$ = 0.102: $\mathbf{T}$ changes there by
0.089 along the side (T is a length of surface per length of outline, so it has no unit), and the
loft as built turns by 1.94° across the joint (1.95° in the table below, sampled more finely). At
θ = −30° it is 4.43°. Between the two squares, whose sides are parallel, it is zero.

![a body from a circle to a square set at −10° and on to the same square, with the creased joint lines marked, and the largest crease along the body at −10° and −30°](img/oml_layout/crease_along_span.svg)

*Why it is open.* The crease was known when the layout of the loft was decided (OQ-DES-OML2) and
accepted, because no way of matching the two stations' points removes it; §3.3 lists it under "What
remains". Building the blank controls (IP-OML-34) showed that it can be removed by another means, a
small part of $\mathbf{D}$ added along the side, which had not been considered.

*What is affected.* Any rounded rectangle or point beside a circle or rectangle whose sides are not
parallel to its own, where it sets a nonzero angle or curvature: 1.95° from an 85 mm circle to a
100 mm square at −10°, 4.44° at −30°, and 4.85° where the circle's own controls are left blank
(table below). A *free-form* section (`hermite_spline` or `bezier_spline`, an outline drawn through
points) has the same crease at each smooth point where its curvature jumps from one segment to the
next: 0.3° at −10° and 2.9° at −30° from a `hermite_spline` to a narrower copy of itself, and on a
`bezier_spline` at −30° the surface folded there. Today's nose and tail have none. Spiral corners,
whose curvature rises gradually from the side's, have no jump and are not affected. Square corners
are not affected by this; they have a crease of their own beside some neighbors (OQ-DES-OML94).

*Terms used below.* FreeCAD's surfaces are *patches*, each a polynomial in two parameters, and a
patch's *degree around the body* is the degree in the parameter around the outline: a higher degree
means more control points. A station *stated to be curvature continuous* is one whose two spans must
meet with the same curvature along the body.

*Re-posed 2026-12-19: widened from rounded rectangles to every outline whose curvature jumps, since free-form sections have the same crease.*

*Re-posed 2026-12-21: rewritten to stand alone, with the derivation of the crease, a worked example,
a second figure of the body and the crease along it, and each correction's formula. The question,
the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Accepted,** as now. The loft builds the crease.
   *Benefits.* Nothing changes. Each side's surface has straight cross-sections wherever the two
   stations' outlines give them.
   *Drawbacks.* The surface has a crease the definition does not ask for, up to several degrees, in
   common designs such as a round nose meeting an angled rectangle. A later inward offset for a
   printed wall meets that crease.
   *Prerequisites.* None.
2. **Corrected on the corners.** On each corner, a part $\tau\,\hat{\mathbf{t}}$ along the corner's
   own direction is added to the station's $\mathbf{D}$ (and the same form to its curvature term).
   With $L_c$ the corner's length and $x = \sigma/L_c$ the fraction along it, τ is the cubic that is
   zero at both ends and whose rate there cancels the corner's own, $+s/R$:

   $$
   \tau = \frac{s L_c}{R}\,x(1 - x)(1 - 2x) .
   $$

   On a 90° corner $L_c/R = \pi/2$; in the example τ reaches 1.31 mm at $x$ = 0.21.
   *Benefits.* The crease is gone, to 0.0000015°.
   *Drawbacks.* Every corner set at an angle moves, parallel neighbors included: today's tail moves
   by 0.084 mm. Cross-sections between stations bend tighter, 0.126 mm⁻¹ against 0.119 mm⁻¹ on the
   tail. A patch between two rounded rectangles rises from degree 4 to degree 7 around the body.
   *Prerequisites.* None.
3. **Corrected on the straight sides.** The part is added on each half side instead, along the side.
   With $h_s$ the half side's length and $v = \xi/h_s$ the fraction from the side's middle ($v$ = 0)
   to the joint ($v$ = 1), τ is the cubic that is zero with zero slope at the middle, zero at the
   joint, and has there the corner's rate, $-s/R$:

   $$
   \tau = \frac{s\,h_s}{R}\,v^2(1 - v) .
   $$

   In the example $h_s$ = 40 mm, and τ reaches $\tfrac{4}{27}\cdot 8.68 \cdot 40/10$ = 5.14 mm in
   size at $v = 2/3$. It slides the lengthwise curves along the side; the surface moves only where the
   next station's side is not parallel, by 0.080 mm in the example.
   *Benefits.* The crease is gone, to 0.0000015°. Where the neighbor's sides are parallel the
   movement only slides points within the surface, so nothing changes: today's tail moves by
   0.00000 mm. No patch has a higher degree, no cross-section bends tighter, and stations stated to
   be curvature continuous stay so. The same rule serves a free-form section, the movement going
   along the outline on the more sharply curved side of the joint: the crease is gone, and so is the
   fold.
   *Drawbacks.* Spans whose sides are not parallel move, by 0.025 mm to 0.22 mm in the cases
   measured, and free-form ones by up to 0.68 mm.
   *Prerequisites.* None.
4. **Refused.** A nonzero angle or curvature is refused where the neighbor's sides are not parallel
   to the station's.
   *Benefits.* No crease is ever built.
   *Drawbacks.* A rectangle beside a circle, or beside a rectangle of a different taper, could only
   leave straight along the body. OpenVSP has no such limit.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. It removes the crease completely, leaves today's bodies exactly as they are, and adds
neither degree nor tighter curvature. Alternative 2 also removes it but moves bodies that had no
crease.

**Evidence**

*2026-12-18.* Each alternative was built exactly on eight bodies. The crease is the largest angle
between the two patches' normals along any joint, read from the patches' own derivatives; the
distance is to the surface alternative 1 builds
([oml76_joint_creases.csv](../data/oml76_joint_creases.csv)):

| Body | Crease now (alternative 1) | Moved by alternative 2 | Moved by alternative 3 |
| --- | --- | --- | --- |
| 85 mm circle to 100 mm square set at −10° | 1.95° | 0.021 mm | 0.080 mm |
| The same, set at −30° | 4.44° | 0.048 mm | 0.218 mm |
| The same, angle 0 and curvature 0.5 | 0.66° | 0.007 mm | 0.025 mm |
| 100 mm square to a keystoned rectangle set at −10° | 1.54° | 0.024 mm | 0.130 mm |
| Square at −10°, blank circle, square | 4.85° | 0.053 mm | 0.139 mm |
| Today's tail | 0.000001° | 0.084 mm | 0.00000 mm |

Alternatives 2 and 3 each leave at most 0.0000015° on every body. Across a station between two spans
stated to be curvature continuous, the largest step in curvature was 2 × 10⁻⁷ mm⁻¹ or less with each
alternative, the precision of the measurement.

*2026-12-19.* Alternative 3 on a `hermite_spline` and a `bezier_spline`, 100 mm long, to a copy of 0.6 times the width
([oml76_free_form_knots.csv](../data/oml76_free_form_knots.csv)):

| Section and angle | Crease now | Corrected | Moved |
| --- | --- | --- | --- |
| `hermite_spline`, −10° | 0.33° | 0.0000° | 0.03 mm |
| `hermite_spline`, −30° | 2.91° | 0.0000° | 0.11 mm |
| `bezier_spline`, −30° | folded | 0.0000° | 0.27 mm |

On a side whose other end is a square corner, the movement must also cancel the slide that the corner's shared direction adds along the side (§3.3); with that the
crease is 0.0000° there too. Written in the patch's own parameter the movement raises no degree. The correction works together with
those of OQ-DES-OML93, OQ-DES-OML94 and OQ-DES-OML98: ten bodies, each one valid closed solid
([oml93_corrections_together.csv](../data/oml93_corrections_together.csv)).

### OQ-DES-OML77 — How a circle or point spreads side-by-side differences in its solved controls — OPEN

**Problem**

*Controls, and blank ones.* The body is lofted through *stations*, cross-sections across it at set
positions. At each station the designer may set, on each of the section's four sides (right, bottom,
left, top), the *loft controls*: the angle and strength with which the surface leaves the station,
and its curvature along the body. A control may instead be left *blank*; the loft then finds it from
the stations before and after (IP-OML-34, §3.3). Found values can differ from side to side: where
the neighbors set −8° on the top and bottom and −3° on the sides, the values found for the top
differ from those found for the right side.

*How a difference between sides is spread.* Between two sides the values change gradually around
the section. On a rounded rectangle they change across its corner. A circle has no corner, so the
design spreads the change over the whole quarter between two side middles (§3.3 item 7). With
$\mathbf{d}_a$ and $\mathbf{d}_b$ one side's and the next side's values of a control,

$$
\mathbf{d} = (1 - g)\,\mathbf{d}_a + g\,\mathbf{d}_b, \qquad g(\psi) = 10\psi^3 - 15\psi^4 + 6\psi^5 ,
$$

where ψ runs from 0 at one side's middle to 1 at the next. $g$ has zero slope and zero second
derivative at both ends, so the spread adds no crease. ψ is the quarter's own parameter: the
parameter of the 90° arc written as a rational quadratic, the exact form FreeCAD holds a circle in.
It is close to the angle but not equal to it (ψ = 0.341 at 30°, 0.5 at 45°).

*Why the degree rises.* FreeCAD's surfaces are *patches*, each a ratio of two polynomials in two
parameters. A patch's *degree around the body* is that of the polynomials in the parameter around
the outline, and FreeCAD builds no patch above degree 25. A circle beside a rectangle is cut into
pieces matched to the rectangle's half side, corner and half side (panel A), and each piece is
written in its own parameter $f$ from 0 to 1. The quarter's ψ is then a *Möbius map* of $f$, a ratio
of two first-degree polynomials:

$$
\psi = \psi_0 + (\psi_1 - \psi_0)\,\frac{\mu f}{(1 - f) + \mu f} ,
$$

with ψ₀ and ψ₁ its values at the piece's ends and μ a positive number fixed by the piece. Put into
$g$, it gives a fifth-degree polynomial in $f$ over $\big((1 - f) + \mu f\big)^5$, and that
denominator multiplies every other term of the patch to bring them to one denominator. A blank
circle's found controls are already sums over the stations on both sides, so the degree was high
before the spread. In three of the five bodies measured the result is degree 27 or 29, and the loft
refuses the body, naming the span. One is today's tail with a blank 70 mm circle added.

*A worked example* (figure). An 80 mm circle beside a 100 mm square with 10 mm corners. The square's
half sides are 40 mm long and its corners 15.7 mm, so the circle's quarter is cut into arcs of
37.6°, 14.8° and 37.6°, in the same proportions. On the first piece ψ₀ = 0, ψ₁ = 0.422 and
μ = 1.080; at $f$ = 0.5, ψ = 0.219, as the arc's own form gives. At the end of the first piece
the spread has gone $g$ = 0.356 of the way.

![one quarter of an 80 mm circle beside a 100 mm square, its three pieces matched to the square's half side, corner and half side; and how far the spread has gone around the quarter in each alternative](img/oml_layout/circle_spread.svg)

*What is affected.* Only a blank circle or point whose neighbors' controls differ from side to side.
Where the sides agree there is nothing to spread. A circle whose controls are set is not affected:
§3.3 item 7 already builds every such span within the limit.

*Re-posed 2026-12-21: rewritten to stand alone, with the spread's formula, why it raises the degree,
a worked example and a figure. The question, the alternatives and the measurements are
unchanged.*

**Alternatives**

1. **Over the whole quarter, in the quarter's own parameter ψ,** as built now.
   *Benefits.* One rule for a circle's set controls and its found ones.
   *Drawbacks.* Three of the five bodies measured are refused.
   *Prerequisites.* None.
2. **Over the piece of the circle matched to the neighbor's corner only,** in that piece's own
   parameter. The two pieces matched to the neighbor's straight sides each keep their own side's
   values.
   *Benefits.* The lowest degree: 9 to 17 in the five bodies.
   *Drawbacks.* The whole change happens within the corner's piece, 14.8° in the example instead
   of 90°, so the surface turns faster there. It moves by 0.18 mm to 0.37 mm from alternative 1,
   and at a point by 4.2 mm, with a tightest cross-section curvature of 3.3 mm⁻¹ against 2.2 mm⁻¹.
   *Prerequisites.* None.
3. **Over the whole quarter, in the parameter the loft already uses to match points around the
   section.** The same $g$, but of λ, the fraction of the quarter in the loft's own parameter, which
   every station of the run shares. Each piece takes a share of λ in proportion to its length
   averaged over the run's stations, and within a piece λ is linear in $f$:
   $\lambda = \lambda_0 + (\lambda_1 - \lambda_0) f$. Then $g(\lambda)$ is a plain fifth-degree
   polynomial in $f$ with no denominator. In the example the shares are 0.418, 0.164 and 0.418, so
   at the end of the first piece λ = 0.418 against ψ = 0.422, and $g$ = 0.349 against 0.356.
   *Benefits.* All five bodies build, at degree 14 to 22. The surface is within 0.14 mm of
   alternative 1 on every body with a circle. At a point it is the gentlest of the three, 0.70 mm⁻¹.
   *Drawbacks.* Set and found controls follow two slightly different rules. A circle whose direction
   is set, differing by side, and whose curvature alone is blank must keep the direction in ψ, so that
   the spans before and after it agree; such a body keeps alternative 1's degree.
   *Prerequisites.* None.

In the bodies measured, alternative 3's degree is alternative 2's plus 5, the quintic's own degree,
and alternative 1's is alternative 3's plus 10, except on the point, plus 7.

**Recommendation**

Alternative 3. It builds every body measured, stays close to the rule already decided, and bends the
surface least at a point.

**Evidence**

*2026-12-18.* Each alternative was built on five bodies with the correction of OQ-DES-OML76's
alternative 3 applied, so that only the spread differs. Each body alternative 1 builds, and all five
of alternatives 2 and 3, are valid closed solids in FreeCAD with no crease above 0.0000015°. The
distance is from alternative 1's surface, computed without FreeCAD where FreeCAD refuses it
([oml77_circle_blend.csv](../data/oml77_circle_blend.csv)):

| Body | Alternative 1: degree | Alternative 2: degree, distance | Alternative 3: degree, distance |
| --- | --- | --- | --- |
| Square at −8° top and bottom and −3° at the sides, blank 80 mm circle, blank square | 24 | 9, 0.302 mm | 14, 0.030 mm |
| Today's tail with a blank 70 mm circle added | 27, refused | 12, 0.368 mm | 17, 0.140 mm |
| The same, the circle's bottom direction set | 27, refused | 12, 0.299 mm | 17, 0.117 mm |
| A point with only its top set, then two rounded rectangles | 29, refused | 17, 4.20 mm | 22, 3.53 mm |
| Today's nose, its 85 mm circle blank and the square after it with only its top set | 24 | 9, 0.180 mm | 14, 0.004 mm |

*2026-12-19.* Where both stations of a span are circles, or one is a point, set controls that differ no longer exceed the limit: the shared denominator is taken once and the span
is divided into equal arcs, which is now built (§3.3 item 7, IP-OML-100): the degree is 7 and 9. The refusals here are of blank circles between rectangles, whose degrees
that does not change.

### OQ-DES-OML78 — How fast a partly set station's surface runs into spans of unequal length — OPEN

**Problem**

*Lengthwise curves and their speed.* The body is lofted through *stations*, cross-sections across it
at set positions. Between two stations a *span*'s surface is drawn along *lengthwise curves*, each a
cubic in a parameter $u$ that runs from 0 at one station to 1 at the next. At a station each curve
has a *first derivative* $\mathbf{D}$, a vector whose part along the body is how fast the curve
moves along the body per unit of $u$. For a span of length $L$, a curve that moves along the body at
a steady pace has that part equal to $L$. So a curve that crosses a station between spans of lengths
$L_1$ and $L_2$ at a steady pace needs

$$
\mathbf{D}_2 = \frac{L_2}{L_1}\,\mathbf{D}_1 ,
$$

the larger derivative in the longer span, in proportion to its length.

*Why counting the spans alike fails.* Along the body a span's curve is the cubic Hermite curve
$x(u) = L(3u^2 - 2u^3) + a(u - 2u^2 + u^3) + b(u^3 - u^2)$, with $a$ and $b$ its derivatives' parts
along the body at its two ends. Take a 20 mm span next to an 80 mm one, its far end at its own pace
($a$ = 20 mm) and the shared station at the long span's pace ($b$ = 80 mm). Then

$$
x'(u) = 180u^2 - 120u + 20 = 20\,(3u - 1)^2 ,
$$

which touches zero at $u = 1/3$: at 4 to 1 the surface stops along the body, and beyond it runs
backward over itself. This is the defect OQ-DES-OML32 removed.

*Two rules that meet at a corner.* A station's *controls* (the angle, strength and curvature with
which the surface leaves it) are set or left blank on each of its four sides. Two decided rules give
$\mathbf{D}$:

- a side the designer sets uses its controls as written: the same derivative toward both
  neighbors, whatever the spans' lengths;
- a side left blank is solved by the loft with each span counted by its length (OQ-DES-OML32).

A station may set some sides and leave others blank (figure, panel A). Around the corner between a
set side and a blank one, $\mathbf{D}$ changes gradually from one side's to the other's by the
quintic $g = 10\psi^3 - 15\psi^4 + 6\psi^5$, ψ running from 0 to 1 across the corner. The set side's
ratio between the spans is 1 and the blank side's is $L_2/L_1$, so the blend points different ways
in the two spans, and the surface has a *crease* across the station at the corner: a line across
which it changes direction.

*A worked example* (panel B). The middle of three squares, 20 mm after the first and 80 mm before the
last, sets its top at −5° and leaves its sides blank. Take the blank side's found direction as −10°
in both spans. At the corner's middle, $g$ = 0.5:

$$
\mathbf{D}_1 = 0.5 \cdot 20\,(\cos 5°, -\sin 5°) + 0.5 \cdot 20\,(\cos 10°, -\sin 10°)
\quad\text{points at } -7.50°,
$$

$$
\mathbf{D}_2 = 0.5 \cdot 20\,(\cos 5°, -\sin 5°) + 0.5 \cdot 80\,(\cos 10°, -\sin 10°)
\quad\text{points at } -9.00°,
$$

1.50° apart: that is the crease, in this illustration in the plane of the corner's normal. The
measured creases on real bodies are in the table below.

![the middle station with its top and bottom set and its sides blank; the direction leaving it at the corner's middle in the two spans, apart under alternative 2 and together under alternative 4; and alternative 4's ratio between the spans around the corner](img/oml_layout/partly_set_spans.svg)

*What the loft does today, and what is affected.* Nothing decides it. The loft built by IP-OML-34
avoids the crease by counting the two spans alike on every side of such a station, its blank sides
included, which brings back the defect above: with a middle station's top and bottom set and its
sides blank, a body with spans of 20 mm and 80 mm runs backward and is refused. Only a station that
sets some sides and leaves others blank, between spans of unequal length, is affected. Today's nose
and tail set everything. A fully set and a fully blank station each have one rule all around.

*Terms used below.* A *C2 station* is one stated curvature continuous, whose two spans must meet with
the same curvature along the body; a *C1 station* need only meet in direction. FreeCAD's surfaces are
patches, each a ratio of polynomials; a patch's *degree* is that of its polynomials, and FreeCAD
builds none above 25.

*Re-posed 2026-12-21: rewritten to stand alone, with the steady-pace rule, why counting the spans
alike runs backward, a worked example of the crease and a figure. The question, the alternatives
and the measurements are unchanged.*

**Alternatives**

1. **The spans counted alike on every side of such a station,** as built now.
   *Benefits.* No crease, and the lowest degree, 7 in the bodies measured.
   *Drawbacks.* Departs from OQ-DES-OML32 on the blank sides: 7 of the 11 bodies measured run backward
   and are refused, every one at 4 to 1 or more that is curvature continuous.
   *Prerequisites.* None.
2. **Each side by its own rule,** the difference left in the corner.
   *Benefits.* Both decided rules hold exactly on the sides.
   *Drawbacks.* A crease across the station at the corners: 1.8° with spans of 30 mm and 60 mm, 4.4°
   with 20 mm and 80 mm, 13° with 10 mm and 90 mm. The station is stated smooth.
   *Prerequisites.* None.
3. **The set values scaled by the span's length** at such a station: as written toward the shorter
   span, and the direction times the length ratio, the curvature times its square, toward the longer.
   In the example the top's derivative toward the 80 mm span becomes 4 × 20 = 80 mm long, and both
   spans then point at −7.50° at the corner's middle.
   *Benefits.* No crease, at degree 7. The angle set is kept.
   *Drawbacks.* A set strength and curvature are no longer used as written, and they change when a
   neighboring side is set or cleared. The set top moves by up to 3.6 mm with no curvature set, and
   by 9.4 mm with a curvature of 0.5.
   *Prerequisites.* None.
4. **Each side by its own rule, and the ratio between the two spans changed gradually around the
   corner.** At each point of the corner $\mathbf{D}_2 = r\,\mathbf{D}_1$, with the ratio
   $r = 1 + g\,(L_2/L_1 - 1)$ going from 1 at the set side to the lengths' ratio at the blank one by
   the same quintic $g$ (panel C). In the example $r$ = 2.5 at the corner's middle, and both spans
   point at −7.50°.
   *Benefits.* Both decided rules hold exactly on the sides, and there is no crease: the direction,
   and at a C2 station the curvature, match across the station at every point of the corner.
   *Drawbacks.* The corner patches have a higher degree, 17 instead of 7 at a C2 station and 12 at a C1
   one, which leaves less room below FreeCAD's limit of 25 in longer runs.
   *Prerequisites.* On a circle, the change must be spread as OQ-DES-OML77's alternative 2 or 3 says;
   its alternative 1 is already at the limit.

**Recommendation**

Alternative 4. It is the only one that keeps both decided rules and the stated continuity. It built
every body measured except the one where the blank sides' own curve runs backward, which alternatives 2
and 3 refuse too.

**Evidence**

*2026-12-18.* Three squares of 100, 90 and 60 mm with 10 mm corners, the middle one's top and bottom
set at −5° with curvature 0 and everything else blank, the middle station stated curvature continuous
([oml78_unequal_spans.csv](../data/oml78_unequal_spans.csv)). The crease is the largest angle
between the two spans' normals along the middle station:

| Spans | Alternative 1 | Alternative 2: crease | Alternative 3: the set top moves | Alternative 4: crease |
| --- | --- | --- | --- | --- |
| 50 mm, 50 mm | builds | 0.10° | 0.18 mm | 0.000001° |
| 30 mm, 60 mm | builds | 1.8° | 1.9 mm | 0.000001° |
| 60 mm, 30 mm | builds | 3.0° | 0.04 mm | 0.000001° |
| 20 mm, 80 mm | runs backward | 4.4° | 2.2 mm | 0.000001° |
| 80 mm, 20 mm | runs backward | 9.6° | 0.51 mm | 0.000001° |
| 10 mm, 90 mm | runs backward | 13° | 2.2 mm | 0.000001° |
| 90 mm, 10 mm | runs backward | runs backward | runs backward | runs backward |

Four of the bodies were built in FreeCAD under each alternative (30 and 60 mm, 20 and 80 mm, 10 and
90 mm, and 20 and 80 mm with a curvature of 0.5 set). Every one not refused above is one valid
closed solid, and alternative 4's are free of creases to 0.0000015°. In two runs of four stations on
today's tail with one station partly set, alternative 4's largest degree was again 17.

### OQ-DES-OML79 — How a station with some sides blank is written to OpenVSP — OPEN

**Problem**

*Set and blank sides.* The body is lofted through *stations*, cross-sections across it at set
positions. Each station has four sides: right, bottom, left and top. On each, toward each of its two
neighbors, the designer may set the *loft controls* (the angle, strength and slew of the direction
the surface leaves in, and its curvature along the body), or leave them blank, and the loft then
finds them from the neighboring stations. The definition takes any mix, so a station may set its top
and bottom and leave its right and left blank.

*What OpenVSP does with that.* OpenVSP holds the same controls per side and per neighbor
(`TopLAngle`, `TopRAngle`, `RightLAngle` and so on), each with a flag saying whether it is set
(`TopLAngleSet` and so on). But each time it rebuilds the body it copies the top side's flags onto
the other three, whatever they held (measured 2026-12-18, in version 3.50.5). So in OpenVSP a
station's four sides are all set or all blank:

- with the top set, the blank sides become set, to whatever numbers were stored for them, numbers
  nobody chose;
- with the top blank, the sides the designer set become blank and their values are dropped.

The export reads back every value it wrote, finds these changed, and stops with a list of them. So a
body with such a station cannot be exported today, and the message does not say why.

*A worked example* (figure). Squares of 100, 90 and 60 mm with 10 mm corners, 50 mm apart. The
middle station sets its top and bottom at −5° and leaves its sides blank; it allows a kink along the
body (continuity 0). The loft finds the right side's direction at its middle by the neighboring
stations: toward the 100 mm square it leaves at −5.71° with strength 1, the straight taper from a
45 mm half-width to 50 mm over 50 mm, $\arctan(5/50)$; toward the 60 mm square at −16.70° with
strength 1.039, $\arctan(15/50)$. Written as today, with the top set, OpenVSP sets the sides to
stored numbers, and its surface is 7.7 mm from the FreeCAD loft's at the farthest. With the whole
station blank (alternative 2) it is 3.6 mm off; with the sides written as found (alternative 3),
1.4 mm.

![the middle station's four sides as defined, and what OpenVSP holds after it rebuilds the body under the present export and alternatives 2 and 3; and the right side's half-width along the body with the directions the loft finds toward each neighbor](img/oml_layout/partly_set_export.svg)

*What is affected.* Only stations that set some sides and leave others blank. Today's nose and tail
set every side. An import never meets one, since no OpenVSP file can hold it. A station that sets
only a curvature on a side is already written with the direction the loft finds there
(OQ-DES-OML33); that stays as decided, and a station that does so on some sides and leaves others
wholly blank is part of this question.

*How it relates to added stations.* Where the two programs' surfaces differ by more than the
equivalence check allows, the export is also to add stations inside a span (IP-OML-13). It then
leaves the span's end stations blank toward the span, and the added stations carry the shape. This
question is about the station when a span beside it gets none.

*Re-posed 2026-12-21: rewritten to stand alone, with OpenVSP's parameters and flags named, a worked
example with the found values, and a figure. The question, the alternatives and the measurements are
unchanged.*

**Alternatives**

1. **Refused,** naming the station, its blank sides and the reason.
   *Benefits.* The file never holds a value the designer did not give, nor loses one.
   *Drawbacks.* A body that FreeCAD builds cannot be taken to OpenVSP for analysis.
   *Prerequisites.* None.
2. **The whole station written blank.** OpenVSP finds all four sides.
   *Benefits.* The sides the designer left blank stay blank in OpenVSP.
   *Drawbacks.* The values the designer set are not in the file. OpenVSP's surface is 1.5 mm to 4.0 mm
   from the loft's in the bodies measured.
   *Prerequisites.* None.
3. **The blank sides written with the values the loft finds at their middles,** toward each neighbor:
   the angle, the slew, the strength and the curvature, set. In the example the right side is written
   −5.71° with strength 1 toward the 100 mm square and −16.70° with strength 1.039 toward the 60 mm
   one.
   *Benefits.* Every value the designer set is in the file, and the surface is the closest of the
   three: 0.8 mm to 1.9 mm. It is what OQ-DES-OML33 decided for a side that sets only a curvature.
   *Drawbacks.* The sides left blank come back from OpenVSP set. One value per side does not follow
   how the found direction varies around a corner, which is what is left of the difference.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. It loses nothing the designer wrote, gives OpenVSP the closest surface, and extends a
rule already decided. The difference left is of the size of the one at a wholly blank station, 0.1 mm
to 1.9 mm, which the export's added stations are there to remove.

**Evidence**

*2026-12-18.* Three squares of 100, 90 and 60 mm with 10 mm corners, the middle one partly set, exported
each way and compared with the FreeCAD loft
([oml79_partly_set_export.csv](../data/oml79_partly_set_export.csv)). Each figure is the largest
distance from the loft's surface to OpenVSP's:

| Middle station sets | Written as now | Alternative 2 | Alternative 3 |
| --- | --- | --- | --- |
| top and bottom at −5°, the end stations blank | 18.9 mm | 3.0 mm | 1.9 mm |
| top and bottom at −5° | 7.7 mm | 3.6 mm | 1.4 mm |
| top and bottom at −5°, C1, no curvature | 2.3 mm | 4.0 mm | 1.3 mm |
| top and bottom at −20° | 7.7 mm | 1.5 mm | 0.8 mm |
| left and right at −5° | 3.6 mm | 3.6 mm | 1.4 mm |
| left and right at −20° | 1.5 mm | 1.5 mm | 0.8 mm |
| bottom alone at −5° | 3.6 mm | 3.6 mm | 1.6 mm |
| top and bottom at −5°, spans of 30 mm and 60 mm | 5.0 mm | 2.3 mm | 1.2 mm |
| top and bottom at −5°, on an 85 mm circle | 8.4 mm | 3.3 mm | 1.3 mm |

For scale, with the middle station wholly blank in both programs the surfaces are 0.1 mm to 1.9 mm
apart, and with every side set 0.2 mm to 1.1 mm, all of it at the corners' joints. Writing the found
values separately toward each neighbor, with the station's continuity given up, changes nothing:
every body is the same to 0.0001 mm.

### OQ-DES-OML80 — What body a revolved cross-section makes where it does not keep to one side of the axis — OPEN

**Problem**

*Revolved segments.* A segment of the body may be one cross-section swept around the body's axis,
as OpenVSP's body of revolution is. The *meridian* is the outline seen side-on, in a plane through
the axis. In the *upper* and *lower* modes, the upper or lower half of the section is the meridian:
its height above or below the section's horizontal center line, which lies on the axis, is the
body's radius there. In the *flow-through* mode the whole section is held half a stated diameter off
the axis and sweeps out a ring, such as a duct.

*What is built exactly today.* A half that starts and ends on the axis and stays on its own side of
it between, and a ring whose section keeps clear of the axis. Every circle, ellipse and rounded
rectangle without vertical skew does. The volume then follows from Pappus's theorem: a plane region
of area $A$ whose centroid lies $\bar{y}$ from the axis sweeps

$$
V = 2\pi\,\bar{y}\,A .
$$

*What the file allows that is not built* (figure):

- **A half that ends off the center line** (panel A). A rounded rectangle with vertical skew has its
  left and right middles at different heights, and a free-form section may put the point that
  divides its two halves anywhere. The meridian then stops at a radius above zero, or ends beyond
  the axis.
- **A half of an airfoil with a blunt trailing edge,** as every NACA airfoil is published. It ends off
  the axis by half that edge's thickness, 0.13 % of the chord for a NACA 0012.
- **A half that dips across the center line** (panel B), which only a free-form section, an airfoil
  or a wedge can do.
- **A ring too small for its section** (panel C), or tilted until the section reaches the axis.

*What OpenVSP does.* It sweeps the meridian as it stands, through the axis where it crosses it. It
leaves an end that stops off the axis open, so its volume lacks that end's disc, and it counts what
a part beyond the axis sweeps as negative volume: Pappus's theorem with $\bar{y}$ signed.

*A worked example* (panel C). A 100 mm circle held 40 mm off the axis, a ring of 80 mm diameter,
reaches 10 mm beyond the axis. OpenVSP's signed volume is

$$
V = 2\pi \times 40\ \text{mm} \times \pi\,(50\ \text{mm})^2 = 1{,}973{,}921\ \text{mm}^3 ,
$$

and OpenVSP reports 1,974,054 mm³. The part beyond the axis is a circular segment 10 mm deep, of area
$50^2\arccos(0.8) - 40 \times 30$ = 408.7 mm², whose centroid lies 4.03 mm beyond the axis. It sweeps
$2\pi \times 4.03 \times 408.7$ = 10,349 mm³, which OpenVSP subtracts. Swept with its radius taken
as positive, it lies inside the rest of the ring and adds nothing, so a solid is the sweep of the
part on the section's own side: 1,984,287 mm³, built in FreeCAD.

![a half ending off the axis closed by a disc, a half dipping across the axis with the part beyond it, and a ring whose circular section crosses the axis, with what each alternative sweeps](img/oml_layout/revolved_off_axis.svg)

*What must be decided.* FreeCAD must make a solid, and nothing decided says which. Until then such a
section is refused, naming the segment and how far off the axis it reaches.

*Re-posed 2026-12-21: rewritten to stand alone, with the meridian and Pappus's theorem defined, a
worked example of the ring and a figure of the three cases. The question, the alternatives and the
measurements are unchanged.*

**Alternatives**

1. **Refused,** as now.
   *Benefits.* No body is built that the designer may not have meant.
   *Drawbacks.* Vertical skew, and a NACA airfoil's published trailing edge, cannot be used in the
   upper and lower modes at all, and an OpenVSP
   file holding one of these sections cannot be built in FreeCAD.
   *Prerequisites.* None.
2. **Only the part on the section's own side** (green in the figure). The body is what the meridian
   and the axis enclose on that side. An end off the axis is closed by a flat disc, as an open end of
   a loft is, and what lies beyond the axis is left out.
   *Benefits.* One simple reading: the radius is the section's height, and zero where the height is
   negative.
   *Drawbacks.* OpenVSP's surface shows the part left out, so the two differ: a section pressed 10 mm
   below its center line loses more than half of the volume OpenVSP sweeps.
   *Prerequisites.* None.
3. **Everything the meridian sweeps** (green and orange). The meridian is cut where it crosses the
   axis, each part sweeps its own solid with its radius taken as positive, an end off the axis is
   closed by a flat disc, and the solids are fused. Parts that touch only at a point on the axis stay
   separate solids, as bodies that do not meet do (OQ-DES-OML63).
   *Benefits.* The outside of the body is OpenVSP's surface in every case, and every section the file
   allows is built.
   *Drawbacks.* A mistake in a section, such as a half that dips by accident, is built, not
   refused. Where a ring's section crosses the axis, OpenVSP also has the part that crossed as a
   surface inside the body, which the equivalence check would measure as a difference.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. The revolved cross-section is meant to be one to one with OpenVSP's, and this is the
only alternative whose outside is OpenVSP's surface in every case. For a rounded rectangle with
vertical skew and an airfoil with a blunt trailing edge, the likeliest cases, it gives the same body as
alternative 2.

**Evidence**

*2026-12-18.* Each body was built in FreeCAD both ways, from the exact outline cut where it crosses
the axis, and each part was one valid solid. Sections 200 mm long and 100 mm high, 100 mm
circles and an airfoil ([oml80_axis_crossing.csv](../data/oml80_axis_crossing.csv)):

| Section | Alternative 2 | Alternative 3 | OpenVSP's volume |
| --- | --- | --- | --- |
| Front end 10 mm above the center line, upper half | 1,066,151 mm³ | the same | 1,066,186 mm³ |
| The same, lower half: the end is 10 mm beyond the axis | 1,031,826 mm³ | 1,031,883 mm³ | 1,031,911 mm³ |
| Rounded rectangle, vertical skew 0.2, upper half | 1,539,294 mm³ | the same | 1,518,382 mm³, its open end's disc missing |
| NACA 0012, 200 mm chord, blunt trailing edge, upper half | 49,833 mm³ | the same | 49,835 mm³ |
| Top pressed 10 mm below the center line, upper half | 14,193 mm³, 2 solids | 31,684 mm³, 3 solids | 31,681 mm³ |
| 100 mm circle, ring of 80 mm diameter | 1,984,287 mm³ | the same | 1,974,054 mm³, the part beyond the axis subtracted |
| 100 mm circle, ring of 100 mm diameter, touching the axis | 2,467,401 mm³ | the same | 2,467,568 mm³ |

### OQ-DES-OML81 — How the two parts of the NACA 6A-series' mean line are joined — OPEN

**Problem**

*Mean lines.* A cambered airfoil is its thickness laid either side of a curve, its *mean line*. With
$x$ the distance behind the nose and $y_c$ the line's height, both over the chord, the line's height
is proportional to the lift coefficient $c$ the airfoil is designed for. The NACA 6A-series airfoils
(63A, 64A and 65A) are all cambered with one line, called a = 0.8 (modified), shown in panel A of the
figure. It is in two parts
([naca_6series.md §2.2](../algorithms/naca_6series.md#22-the-6a-series-modified-line)):

- from the nose to $x_s$, the earlier NACA line a = 0.8 (the line that carries an even load to 80 %
  of the chord, [§2.1](../algorithms/naca_6series.md#21-uniform-load-to-x--a)) multiplied by 0.97948;
- behind $x_s$, a straight line to the trailing edge, $y_c = 0.24521\,c\,(1 - x)$, so that the
  airfoil's sides, which are straight there, stay straight when cambered.

$x_s$ is where the front part's slope falls to the straight part's,
$0.97948\,y_c'(x_s) = -0.24521\,c$, which gives $x_s$ = 0.8744 whatever $c$ is.

*The defect.* NACA published the line as a table of 24 heights and slopes (Technical Note 1368,
figure 17), and both parts match that table to its last digit. But they do not meet: at $x_s$ the
slopes are equal and the straight part is higher by $5.9 \times 10^{-4}\,c$ of the chord (panel B).
The table hides it, since its stations there are 5 % of the chord apart.

*A worked example.* At the usual design lift coefficient of 0.2 the step is
$0.2 \times 5.9 \times 10^{-4}$ = $1.2 \times 10^{-4}$ of the chord: 0.06 mm on a chord of 0.5 m, and
0.12 mm at a lift coefficient of 0.4.

![the 6A-series' mean line over the chord at a lift coefficient of 1, and near the change-over each alternative's line less the published straight part, showing the published step](img/oml_layout/six_a_mean_line.svg)

*Why it matters.* A section cannot be built with the step: its outline would have a gap on each side.
If the points are simply joined by a smooth curve, the step becomes a bump in the curvature of both
surfaces, which the published airfoil was not meant to have. This affects every cambered 6A airfoil.
An uncambered 6A airfoil, and every airfoil of the 63- to 67-series, is not affected. Until this is
decided, a cambered 6A airfoil is refused when it is built.

*Re-posed 2026-12-21: rewritten to stand alone, with the line's two parts as formulas, each
alternative's construction written out, a worked example and a figure. The question, the
alternatives and the measurements are unchanged.*

**Alternatives**

All values below are at a lift coefficient of 1 and scale with it.

1. **As published, smoothed by the section's own curve.** The heights are the table's everywhere, and
   the curve through the points bridges the step.
   *Benefits.* Every height is the published one, and it is what NASA's airfoil program (Technical
   Memorandum 4741) does.
   *Drawbacks.* A ripple in curvature near 87 % of the chord on both surfaces, whose shape depends
   on how many points are taken there.
   *Prerequisites.* None.
2. **The straight part is the tangent from the trailing edge.** The front part $f(x)$ is kept as
   published, and the straight part is the one line through the trailing edge, $(1, 0)$, that touches
   it: the point $x_t$ where $f(x_t) + f'(x_t)(1 - x_t) = 0$. It touches at $x_t$ = 0.8627, with a slope
   of −0.24073, 1.8 % smaller than the published −0.24521.
   *Benefits.* No step and no ripple, and the sides stay straight to the trailing edge. Unique:
   nothing is chosen.
   *Drawbacks.* Two of the 24 published heights change, those at 90 % and 95 % of the chord, by
   $(0.24521 - 0.24073)(1 - x)$: $4.5 \times 10^{-4}$ and $2.2 \times 10^{-4}$ of the chord.
   *Prerequisites.* None.
3. **The straight part is as published, and the front is raised to meet it.** The height
   $5.9 \times 10^{-4}\,x/x_s$, growing evenly from 0 at the nose to the step at $x_s$, is added to
   the front part.
   *Benefits.* Height is continuous and the straight part is the published one.
   *Drawbacks.* All but the first two published heights ahead of 87 % change, by up to 5.7 × 10⁻⁴ of
   the chord, and the slope then steps by $5.9 \times 10^{-4}/x_s$ = 6.8 × 10⁻⁴ instead, which is a
   small crease.
   *Prerequisites.* None.
4. **OpenVSP's line.** The front part is followed to 82 % of the chord, and a straight line,
   $y_c = 0.2377\,(1 - x)$, runs from there to the trailing edge.
   *Benefits.* Height is continuous, and an airfoil exported to OpenVSP has the same mean line there.
   *Drawbacks.* The front part's slope at 82 % is −0.2106, so the slope steps by 0.027 there, a
   crease of 1.5° on both surfaces (0.3° at a lift coefficient of 0.2). The published heights at 85 %,
   90 % and 95 % change, by up to 7.5 × 10⁻⁴ of the chord.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It is the only one whose surfaces have neither a step, a ripple nor a crease, and it
moves only two published heights, each by less than the step itself. NACA's stated purpose for the line
was a straight rear part "without causing a sharp break in the mean line", which is what it gives.
OpenVSP's own line differs from the published one by more than any of the other three, so matching it
is no reason to choose differently.

**Evidence**

*2026-12-18.* Each line was evaluated at the 24 published stations, at a lift coefficient of 1:

| Line | Largest departure from the published heights, over the chord | At the change-over |
| --- | --- | --- |
| As published | 8.5 × 10⁻⁶, the table's rounding | A step of 5.9 × 10⁻⁴ in height |
| Tangent from the trailing edge | 4.5 × 10⁻⁴, at 90 % of the chord | Height and slope continuous |
| Front part raised | 5.7 × 10⁻⁴, at 85 % of the chord | A step of 6.8 × 10⁻⁴ in slope |
| OpenVSP's | 7.5 × 10⁻⁴, at 90 % of the chord | A step of 0.027 in slope, at 82 % of the chord |

OpenVSP's line was read from OpenVSP 3.50.5: the mean of the two surfaces of a 64A-section 1 % thick at
a lift coefficient of 1. It is the scaled a = 0.8 line to 82 % of the chord within 1 × 10⁻⁵, and behind
83 % its height is 0.2377 times the distance to the trailing edge at every point read. Its largest
distance from the published line is 9.4 × 10⁻⁴ of the chord, where that line steps at 87.4 %.

### OQ-DES-OML82 — Where a table airfoil's coordinates are held — OPEN

**Problem**

*Table airfoils.* An airfoil may be given as a *table*: a list of points on its two surfaces, as
fractions of the chord, published by airfoil databases as a small text file, a *coordinate file*.
Such files hold 60 to 130 points; the Clark Y that OpenVSP 3.50.5 ships has 61 on each surface
(figure, panel A), crowded toward the nose, where the curvature is largest. The section's outline is
then a curve drawn through those points. The other airfoils are given by a few numbers instead, such
as a NACA 2412's camber, its position and its thickness.

*The question.* The *definition file* is the designer's own text file that describes the whole body.
Nothing decided says whether it holds a table's points itself or names the coordinate file they are
in (panel B).

*Why it matters, in both directions.* A designer starts from a downloaded file. But a body read from
an OpenVSP model has no such file: OpenVSP copies the points into its model and keeps only the
airfoil's name. Later, a file that is named can be moved or edited, and the body then changes, or can
no longer be built, with no change to its definition.

*A worked example.* Holding the Clark Y in the definition adds its 122 points, one line each, about
122 lines. Naming the file adds one line, `clarky_Lednicer.dat`, and makes the body two files that
must be kept together. Neither changes the shape: OpenVSP reads a coordinate file in single
precision, which keeps 24 binary digits, so a coordinate below 1 moves by less than
$2^{-24} \approx 6 \times 10^{-8}$ of the chord (0.013735 is held as 0.013735000044); points set
through OpenVSP's programming interface keep every digit, so a definition's points round-trip
exactly under any alternative.

![the Clark Y airfoil's 61 upper and 61 lower points, and the same section held in the definition as a list of points or as the name of a coordinate file](img/oml_layout/table_airfoil.svg)

*What is affected.* Only airfoils given as tables. Until this is decided they are not read.

*Re-posed 2026-12-21: rewritten to stand alone, with a table airfoil drawn, a worked example of each
form and why the points round-trip, and a figure. The question, the alternatives and the measurements
are unchanged.*

**Alternatives**

1. **The definition holds the points** (panel B, left). The section has a list for each surface and
   the airfoil's name. A command reads a coordinate file and prints the section to paste in.
   *Benefits.* A definition is complete in itself, as it is for a free-form section, whose points it
   holds now. An OpenVSP model's table is imported like any other section.
   *Drawbacks.* A definition grows by a line for each point, about 122 for the Clark Y, and using a
   downloaded file takes a step.
   *Prerequisites.* None.
2. **The definition names a coordinate file** (panel B, right), found from the definition's own
   folder.
   *Benefits.* A downloaded file is used as it is, and the definition stays short.
   *Drawbacks.* A body is then several files that must be kept together, and changing one changes the
   body without any change to its definition. The import must write a coordinate file beside the
   definition for each table it finds.
   *Prerequisites.* None.
3. **Either,** one or the other in each section. The import writes the points.
   *Benefits.* Both starting points work directly.
   *Drawbacks.* Two ways to say one thing, and alternative 2's loose files wherever a file is named.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. The definition is the one record of a shape, and a free-form section already holds its
points this way. The added step for a downloaded file is one command.

**Evidence**

*2026-12-18.* OpenVSP 3.50.5's example tables have 62 points (E205), 122 (Clark Y) and 132 (NACA
0012), so at one point a line alternative 1 adds that many lines to a definition. OpenVSP reads a
coordinate file in single precision, which moves a point by up to 6 × 10⁻⁸ of the chord; points set
through its interface keep every digit, so a definition's points round-trip exactly under any
alternative.

### OQ-DES-OML83 — How a table airfoil made thicker or thinner than its table is built — OPEN

**Problem**

*Table airfoils and their curves.* An airfoil may be given as a *table*, a list of points on its two
surfaces (OQ-DES-OML82). A table section names the curve drawn through its points, one of four:
OpenVSP's own; a spline with continuous curvature; a smoothed curve within a stated distance of the
points; and a fitted CST formula, a smooth function of the chord position with a few coefficients.

*OpenVSP's thickness ratio.* OpenVSP lets a designer make a table airfoil thicker or thinner without
changing the table: the section has a thickness of its own beside the table's, and their ratio $r$
scales it. A model may therefore hold a table and a curve that does not pass through its points. The
definition has no way to say this, so such a model cannot be imported, and nothing decided says what
is built.

*The rule* (figure, panel A). Let $\mathbf{U}(s)$ and $\mathbf{L}(s)$ be the points of the upper and
lower surfaces at the same fraction $s$ of each surface's own length, from the nose ($s$ = 0) to the
trailing edge ($s$ = 1), and $\mathbf{M}(s) = \tfrac12(\mathbf{U} + \mathbf{L})$ their middle. OpenVSP
moves each point toward or away from the middle by the ratio:

$$
\mathbf{U}'(s) = \mathbf{M} + r\,(\mathbf{U} - \mathbf{M}), \qquad
\mathbf{L}'(s) = \mathbf{M} + r\,(\mathbf{L} - \mathbf{M}).
$$

Because $\mathbf{U}$ and $\mathbf{L}$ are not straight above each other, the points move along the
chord as well as across it. The rule can be followed exactly; applied to OpenVSP's own curve it lies
within 2.9 × 10⁻⁶ of the chord of what OpenVSP draws.

*A worked example.* The Clark Y's upper surface is 1.0323 chords long and its lower 1.0118. At
$s$ = 0.25, read along the table's straight segments, $\mathbf{U}$ = (0.2338, 0.0873) and
$\mathbf{L}$ = (0.2417, −0.0285), so $\mathbf{M}$ = (0.2377, 0.0294). At half the thickness,
$r$ = 0.5, they move to $\mathbf{U}'$ = (0.2358, 0.0584) and $\mathbf{L}'$ = (0.2397, 0.0005).

![the Clark Y made half as thick by OpenVSP's rule, with pairs of points at equal fractions of each surface's length moving toward their middle; and where the rule is applied in alternatives 2 and 3](img/oml_layout/table_thickness.svg)

*Why the choice arises.* Applied to a curve with continuous curvature, the rule leaves a step in
curvature at the nose. Near the nose $\mathbf{U}'$ is $\tfrac12(1 + r)\mathbf{U} + \tfrac12(1 - r)\mathbf{L}$
and $\mathbf{L}'$ the same with the weights swapped, and the two surfaces run at different speeds in
$s$, since their lengths differ; so the two moved surfaces leave the nose with different curvature.
On the Clark Y made half as thick the curvature is 393.7 per chord below the nose and 370.7 above it,
6 % apart. The OML's curvature is to be continuous except where the designer says otherwise.

*What is affected.* Only a table airfoil whose thickness OpenVSP has changed. Until this is decided
such a model is not read.

*Re-posed 2026-12-21: rewritten to stand alone, with OpenVSP's rule as an equation, a worked example,
why it leaves a step in curvature, and a figure. The question, the alternatives and the measurements
are unchanged.*

**Alternatives**

1. **Refused.** A model whose thickness differs from its table's is refused, naming both.
   *Benefits.* Nothing to hold or build.
   *Drawbacks.* An OpenVSP airfoil that is in ordinary use cannot be read.
   *Prerequisites.* None.
2. **The ratio is held, and OpenVSP's rule is applied to the finished curve,** whichever of the four
   it is (panel B).
   *Benefits.* One rule. With OpenVSP's own curve it is what OpenVSP draws.
   *Drawbacks.* The spline and the smoothed curve lose continuous curvature at the nose, by up to
   7 % at half or twice the thickness; a CST airfoil is no longer one.
   *Prerequisites.* None.
3. **The ratio is held. OpenVSP's rule is applied to the finished curve for OpenVSP's own, and to the
   table's points for the other three,** whose curve is then drawn through or fitted to the moved
   points (panel B). Where the rule needs the other surface between its points, it is read from the
   spline through the table.
   *Benefits.* The imported section is what OpenVSP draws, and every other keeps the property it was
   chosen for: continuous curvature, its stated distance, or an exact CST.
   *Drawbacks.* Two applications of one rule. Where the table has few points the moved points' spline
   lies up to 2.3 × 10⁻⁴ of the chord from the moved curve (E205, twice the thickness).
   *Prerequisites.* None.

**Recommendation**

Alternative 3. The ratio is needed to read OpenVSP's models, and only this alternative leaves the
curvature continuous in the constructions that were chosen for it.

**Evidence**

*2026-12-18.* Three of OpenVSP 3.50.5's example tables, each made 0.5, 0.8, 1.25 and 2 times as
thick ([oml83_table_thickness.csv](../data/oml83_table_thickness.csv)). The rule applied to
OpenVSP's curve lies within 2.9 × 10⁻⁶ of the chord of the curve OpenVSP draws. For the spline, the
curvature at the nose, over the chord:

| Table | Ratio | Alternative 2, below and above | Alternative 3 | Alternative 3 from 2 |
| --- | --- | --- | --- | --- |
| NACA 0012 | 0.5 | 259.1, 259.1 | 280.2 | 5.9 × 10⁻⁶ |
| Clark Y | 0.5 | 393.7, 370.7 | 403.9 | 6.6 × 10⁻⁶ |
| Clark Y | 1.25 | 60.5, 61.6 | 60.4 | 1.7 × 10⁻⁶ |
| E205 | 0.5 | 679.7, 644.4 | 687.0 | 2.0 × 10⁻⁴ |
| E205 | 2 | 40.2, 42.4 | 38.3 | 2.3 × 10⁻⁴ |

### OQ-DES-OML84 — How a cambered 16-series airfoil is built, whose mean line is infinitely steep at its ends — OPEN

**Problem**

*The mean line.* A cambered airfoil is its thickness laid either side of a curve, its *mean line*:
at each place along the chord, half the thickness is measured off each way perpendicular to the line.
With $x$ the distance behind the nose and $y_c$ the line's height, both over the chord, $t(x)$ half
the thickness over the chord and θ the line's angle, $\tan\theta = \mathrm{d}y_c/\mathrm{d}x$, the
upper surface is the point $\bigl(x - t\sin\theta,\; y_c + t\cos\theta\bigr)$ and the lower one
$\bigl(x + t\sin\theta,\; y_c - t\cos\theta\bigr)$.

The NACA 16-series airfoils use the mean line that carries the same load from the nose to the trailing
edge. With $c_l$ the lift coefficient it is designed for and $k = c_l/4\pi$, its height, slope and
second derivative are

$$
y_c = -k\,\bigl[(1 - x)\ln(1 - x) + x\ln x\bigr], \qquad
\frac{\mathrm{d}y_c}{\mathrm{d}x} = k\,\ln\frac{1 - x}{x}, \qquad
\frac{\mathrm{d}^2y_c}{\mathrm{d}x^2} = -\frac{k}{x\,(1 - x)} .
$$

The height is ordinary everywhere, and is zero at both ends. The slope grows without limit toward
both ends, though only as the logarithm of $1/x$, and the second derivative, which near the ends is
nearly the line's curvature, grows as $1/x$. The line is symmetric about mid-chord, so the trailing
edge is the nose's mirror image.

*A worked example* (figure, panels B and C). On a NACA 16-212 ($c_l$ = 0.2, 12 % thick), $k$ = 0.01592.

| $x$ | Slope | Angle θ | Curvature, per chord |
| --- | --- | --- | --- |
| 0.005 | 0.0842 | 4.8° | 3.2 |
| 0.001 | 0.1099 | 6.3° | 15.6 |
| 0.0001 | 0.1466 | 8.3° | 154 |
| 0.000001 | 0.2199 | 12.4° | 14,800 |

The angle grows slowly, but it never settles, so the line has no direction at the nose. Because the
thickness is laid perpendicular to a line that keeps turning, the surface's curvature at the nose
also goes to infinity, in the first 0.01 % of the chord. At the trailing edge the line's curvature
passes the nose's own only in the last 0.01 % of the chord.

![a NACA 16-212 at true scale with its mean line; the line's slope and curvature near the nose on logarithmic scales, as published and as alternative 1 holds them](img/oml_layout/sixteen_series_ends.svg)

*Why it cannot be built as it is.* A section with no exact form in FreeCAD is built as a smooth
fitted curve, a B-spline: a curve of polynomial pieces shaped by control points, called *poles*, of
which more are needed the harder the shape. The design holds the fit to three limits:
- its distance from the formula, at most 0.002 % of the body's size;
- its curvature, within 1 % of the largest curvature;
- the same number of rises and falls of curvature.

With an infinite curvature the second limit has no meaning, and no B-spline, whose curvature is
finite everywhere, can meet it.

*What others do.* The NACA met the same difficulty. Its reports take the line's slope at 0.5 % of the
chord as the direction of the nose, not the slope at the nose itself. They give no rule for the
trailing edge. OpenVSP takes the slope at 0.0001 % of the chord and joins computed points.

*What is affected.* Every cambered 16-series airfoil. The symmetric ones ($c_l$ = 0) have a straight
mean line and are built exactly. Until this is decided a cambered one is read, carried to OpenVSP and
back, and refused when it is built.

*Re-posed 2026-12-21: rewritten to stand alone, with the line's slope and curvature written out, a
worked example, the held line's formula, terms defined, and a figure. The question, the alternatives
and the measurements are unchanged.*

**Alternatives**

1. **The mean line is held near its ends.** Within a stated distance $x_h$ of each end, the published
   line is replaced by the simplest curve that ends at the same point and meets the line at $x_h$ with
   the same height, slope, second derivative and third derivative (change of curvature): a quartic
   with no constant term, $q(x) = a_1x + a_2x^2 + a_3x^3 + a_4x^4$, whose four coefficients those
   four conditions fix. The distance is 0.5 % of the chord, the NACA's own station at the nose. On
   the 16-212 it is $q(x) = 0.1294x - 9.557x^2 + 954.9x^3 - 42{,}441x^4$. That leaves the nose at
   7.37°, with a curvature of at most 18.6 per chord, and lies within 6.0 × 10⁻⁶ of the chord of the
   published line (panels B and C). The airfoil then has an ordinary formula, and meets all three
   limits against it.
   *Benefits.* The curvature is finite and checked everywhere, with nothing excepted. The nose is
   close to the symmetric airfoil's. Every case tried is built, with 26 to 87 poles.
   *Drawbacks.* The surface is not the published formula's in the last 0.5 % at each end. Turning the
   thickness with the held line moves the surface further than the line itself moves: up to
   2.4 × 10⁻⁵ of the chord on a 16-212 and 1 × 10⁻⁴ on a 21 % section at $c_l$ = 0.5. That is more
   than the fit's own limit and less than the limit at a station. Holding the line at the trailing
   edge is this project's choice, not the NACA's.
   *Prerequisites.* None.
2. **The limits on curvature are dropped near the ends.** The fit follows the published formula, and
   within a stated distance of each end only its distance from the formula is checked.
   *Benefits.* Within the distance limit of the published formula everywhere.
   *Drawbacks.* What the curvature does at the nose, where it matters most, is unchecked. It rose to
   between 3 and 80 times the largest outside the excepted ends. It does not build every case: with 1 % excepted at each
   end, a 16-612 in a chord-sized body was not reached with 200 poles, nor a 6 % section at $c_l$ = 1.
   *Prerequisites.* None.
3. **Points joined by a named curve,** as the 6-series is built: 201 points computed on each surface
   from the formula, and the section names which of the four curves a table section may name joins
   them (OpenVSP's own, a spline with continuous curvature, a smoothed curve within a stated
   distance of the points, or a fitted CST formula).
   *Benefits.* Already built for the 6-series, and one construction for both of the NACA's
   low-drag families.
   *Drawbacks.* The 16-series has a formula, so its points are a choice the reports do not make, and
   the curvature between them at the nose depends on how many are taken. The section file gains a key with no default.
   *Prerequisites.* None.

**Recommendation**

Alternative 1, with 0.5 % of the chord. The NACA itself did not use the slope at the nose, and took it
at this station. It is the only alternative in which the curvature is finite and checked at the
nose, and it builds every case tried. The distance it moves the surface is at most half of what the
equivalence check allows at a station.

**Evidence**

*2026-12-18.* Each construction on sections of 6 to 21 % thickness with a sharp trailing edge
([oml84_sixteen_series_ends.csv](../data/oml84_sixteen_series_ends.csv)). For alternative 1, in a
chord-sized body, the poles on the lower and upper surfaces and the largest distance from the
published formula, over the chord:

| Section | Held within 0.1 % | Held within 0.5 % | Held within 1 % |
| --- | --- | --- | --- |
| 12 %, $c_l$ = 0.2 | not built, 1.1 × 10⁻⁵ | 32, 32, 2.4 × 10⁻⁵ | 27, 30, 3.5 × 10⁻⁵ |
| 12 %, $c_l$ = 0.6 | not built, 2.7 × 10⁻⁵ | 63, 32, 6.5 × 10⁻⁵ | 32, 37, 9.6 × 10⁻⁵ |
| 6 %, $c_l$ = 1 | 51, not built, 1.8 × 10⁻⁵ | 43, 33, 5.0 × 10⁻⁵ | 43, 32, 8.1 × 10⁻⁵ |
| 21 %, $c_l$ = 0.5 | not built, 4.1 × 10⁻⁵ | 54, 87, 9.7 × 10⁻⁵ | 46, 52, 1.4 × 10⁻⁴ |

Held within 0.5 %, the largest curvature of the 16-212 is 148 per chord, where the symmetric
section's nose is 142. For alternative 3, a curvature-continuous spline through 201 points lies within 4.8 × 10⁻⁶ of
the chord of the 16-212's formula and 1.2 × 10⁻⁵ of the 16-612's, with the formula's rises and falls of
curvature between 0.5 and 99.5 % of the chord. Through 51 points it has one more on each surface.

### OQ-DES-OML85 — How a cambered 4-digit airfoil whose surfaces have a sharp corner is built — OPEN

**Problem**

*The mean line and the corner.* A cambered airfoil is its thickness laid either side of a curve, its
*mean line*: at each place along the chord, half the thickness is measured off each way
perpendicular to the line. With $x$ the distance behind the nose and $y_c$ the line's height, both
over the chord, $t(x)$ half the thickness over the chord and θ the line's angle,
$\tan\theta = \mathrm{d}y_c/\mathrm{d}x$, the upper surface is the point
$\bigl(x - t\sin\theta,\; y_c + t\cos\theta\bigr)$ and the lower one
$\bigl(x + t\sin\theta,\; y_c - t\cos\theta\bigr)$.

The mean line of a NACA 4-digit airfoil of camber $m$, highest at $x = p$, is two parabolas that meet
at its highest point:

$$
y_c = \frac{m}{p^2}\bigl(2px - x^2\bigr) \quad (x \le p), \qquad
y_c = \frac{m}{(1 - p)^2}\bigl(1 - 2p + 2px - x^2\bigr) \quad (x \ge p).
$$

Both have height $m$ and slope zero at $x = p$, but their second derivatives there differ:
$-2m/p^2$ ahead and $-2m/(1-p)^2$ behind. So the rate at which the line turns, $\theta'$, changes
abruptly at $x = p$. Differentiating the upper surface at $x = p$, where θ = 0, its direction per
unit of $x$ is $\bigl(1 - t\,\theta',\; t'\bigr)$, and the lower surface's is
$\bigl(1 + t\,\theta',\; -t'\bigr)$, with $t' = \mathrm{d}t/\mathrm{d}x$. Where θ′ jumps, each
surface's direction jumps with it: each surface has a *corner*, a sudden change of direction, which
no value of curvature describes. The only exception is where the thickness is greatest
($t' = 0$), which for the 4-digit thickness is $x = 0.3$.

*A worked example* (figure, panels A and B). A NACA 2112 has $m$ = 0.02, $p$ = 0.1 and is 12 % thick.
At $x$ = 0.1, $t$ = 0.04683 and $t'$ = 0.16875. The line's θ′ is −4.000 ahead and −0.0494 behind.

| Surface | Direction ahead | Direction behind | Corner |
| --- | --- | --- | --- |
| Upper | $\arctan\bigl(0.16875 / (1 + 0.04683 \times 4.000)\bigr)$ = 8.09° | $\arctan\bigl(0.16875 / 1.0023\bigr)$ = 9.56° | 1.46° |
| Lower | $\arctan\bigl(-0.16875 / (1 - 0.04683 \times 4.000)\bigr)$ = −11.73° | $\arctan\bigl(-0.16875 / 0.9977\bigr)$ = −9.60° | 2.13° |

The corner is small on the usual sections, and grows as the highest point moves away from 30 % of the
chord, and with camber and thickness. It is 0.02° on a NACA 2412, 0.65° on a 6212, 0.96° on a 1112
and 2.1° on a 2112.

![a NACA 2112 with the corners on its surfaces marked; each surface's direction jumping at 10 % of the chord; and how a fit with no rise of curvature takes a corner in](img/oml_layout/four_digit_corner.svg)

*What the design asks of the fit.* The design builds these airfoils as a smooth fitted curve, a
B-spline: a curve of polynomial pieces shaped by control points, called *poles*, whose curvature is
continuous everywhere. The fit must lie within 0.002 % of the body's size of the formula, and its
curvature may have no rise or fall that the formula's does not. Those limits were decided for a step
in curvature, before the corner was known.

*Why the corner breaks them* (panel C). Let φ (rad) be the corner's angle and $J$ the step in
curvature beside it, from the side ahead to the side behind, per chord. A fit with no rise of its own
has a curvature that stays between the two sides', so beyond what the side ahead already turns, it
can turn at most $J$ per unit length. To make up the corner's extra φ it must start turning
$\varphi/J$ before the corner. Over that length its angle runs ahead of the formula's by up to φ, and
it pulls away from the formula by the area between them:

$$
\int_0^{\varphi/J} J\,s\;\mathrm{d}s = \frac{\varphi^2}{2J} .
$$

Split equally either side of the formula, the fit then lies about $\varphi^2/(4J)$ from it. On the
2112's lower surface, φ = 2.13° = 0.0372 rad and $J$ = 4.09 per chord, so the estimate is
8.5 × 10⁻⁵ of the chord, against 9.0 × 10⁻⁵ measured.

*How many are affected.* A section is turned around a large ring when its body's size is at least
its chord. For such sections that distance is too large for 93 of the 288 sections tried, which cover
OpenVSP's range of camber, of its position, and 6 to 24 % thickness. They are highest at 10 or 20 %
of the chord, or behind 60 %. In the modes that turn half a section about its own chord, the body is
only as wide as the section is thick, and 163 of the 288 do not fit. They are refused when built.
The other 4-digit airfoils, and every 5-digit one, are not affected.

![The curvature of a NACA 1112's lower surface beside its corner: the formula's step, a smooth curve that takes the corner in, and one that rounds it](img/oml_approximated/corner.svg)

*The curvature of a NACA 1112's lower surface near its corner, at 10 % of the chord. Black:
the formula, which steps, with a corner of 0.96° at the step. Teal: a smooth curve that takes the corner in
with no rise of its own. Red: one that rounds it with a rise of its own. Drawn by
[draw_oml_approximated.py](../../src/Fuselage/tools/draw_oml_approximated.py).*

*Re-posed 2026-12-21: rewritten to stand alone, with the mean line's formula, how the corner arises,
a worked example, the derivation of the distance, terms defined, and a figure of the geometry. The
question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Refused,** as now.
   *Benefits.* Every section built meets the limits as they were decided.
   *Drawbacks.* A third of the 4-digit sections OpenVSP holds cannot be built, some of them ordinary,
   such as a 2112 or a 4218.
   *Prerequisites.* None.
2. **Rounded, with one rise of curvature at the corner.** Where a smooth curve cannot take the corner in, the limits allow
   the fit one rise or fall of its own there, since the formula turns faster there than any curvature says. All the other limits hold,
   the distance among them. The rounding is as long as the distance allows.
   *Benefits.* Smooth everywhere, and within the distance limit of the published shape. Every section
   is built but eight of the 288: six whose formula folds over itself, with no shape to build, and two that nearly do.
   *Drawbacks.* The rise is a real feature of the surface, which a boundary layer feels. It is below
   the nose's curvature for every corner under 2°, and above it for most sharper ones.
   The sharpest corners need more than 200 poles on a surface, the cap the fitting code was given.
   *Prerequisites.* None.
3. **Taken in at whatever distance it needs.** The distance limit gives way, and the curvature goes from one side's to the other's with no
   rise.
   *Benefits.* The smoothest surface.
   *Drawbacks.* Not the published airfoil: 9 × 10⁻⁵ of the chord away on a 2112, and 4.1 × 10⁻⁴ on
   a 6112. For 32 of the 288 it is past 2 × 10⁻⁴, the equivalence check's limit at a station, and it
   reaches 3 % of the chord.
   *Prerequisites.* None.
4. **The corner is kept.** Each surface is two smooth curves that meet at the corner, so the body has
   an edge there.
   *Benefits.* The published shape.
   *Drawbacks.* An edge of up to several degrees along the body, where the project wants curvature to be
   continuous except where the designer asks. A wing or a loft built from the section carries the edge along
   its whole length. A section just inside the limits would be smooth and one just outside would have an edge.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It is the only one that keeps both the published shape, within the distance already
decided, and a continuous curvature. The rise it allows is where the published surface itself turns
abruptly, so it is the formula's feature, spread over a short length, not a ripple of the fit. The airfoils
that are built today do not change. The cap of 200 poles is the code's, not the design's, and would be raised.

**Evidence**

*2026-12-18.* The corner of each surface and the least distance at which it can be taken in, for
thicknesses of 6, 12, 18 and 24 %, cambers of 1 to 9 % and eight positions
([oml85_mean_line_corners.csv](../data/oml85_mean_line_corners.csv)). At 12 % thickness, the lower
surface, over the chord:

| Airfoil | Corner | Least distance, alternative 3 |
| --- | --- | --- |
| NACA 2412 | 0.02° | 1.8 × 10⁻⁷ |
| NACA 4212 | 0.40° | 6.5 × 10⁻⁶ |
| NACA 6212 | 0.65° | 1.0 × 10⁻⁵ |
| NACA 1112 | 0.96° | 4.0 × 10⁻⁵ |
| NACA 2112 | 2.1° | 9.0 × 10⁻⁵ |
| NACA 6112 | 11.4° | 4.1 × 10⁻⁴ |

The 93 sections that do not fit, rounded as alternative 2 does, on both surfaces, with half of the
distance used by the rounding
([oml85_rounded_corners.csv](../data/oml85_rounded_corners.csv)). Curvatures are per chord:

| Airfoil, lower surface | Rise | The larger side | The nose | Rounded over | Poles |
| --- | --- | --- | --- | --- | --- |
| NACA 1112 | 3.75 | 1.6 | 65 | 0.8 % | 31 |
| NACA 2112 | 19.5 | 2.6 | 69 | 0.38 % | 77 |
| NACA 6112 | 593 | 22 | 98 | 0.073 % | 153 |
| NACA 4218 | 3.84 | 1 | 31 | 0.79 % | 50 |
| NACA 9918, camber 8.99 %, upper surface | 25.4 | 13 | 29 | 0.34 % | 83 |

Of the 186 surfaces, 156 were fitted with at most 200 poles, half of them with 79 or fewer. Of the
other 30, 22 were fitted with at most 800. In a body about as wide as the section is thick, where the distance is 2.4 × 10⁻⁶ of the
chord, the rise is about 8 times larger: 34 on the 1112.

### OQ-DES-OML86 — Which limits a Kármán–Trefftz airfoil's fit meets at its trailing edge — OPEN

**Problem**

*The airfoil.* A Kármán–Trefftz airfoil is the image of a circle under a formula, and OpenVSP offers
it as one of its airfoil types. Points of the plane the circle lies in are written as complex numbers
ζ, and points of the airfoil's plane as $w$. The circle passes through ζ = 1, and its center,
(−ε, κ), sets the thickness (ε) and the camber (κ). With τ (rad) the angle between the two surfaces
at the trailing edge, and $n = 2 - \tau/\pi$,

$$
w = n\,\frac{(\zeta + 1)^n + (\zeta - 1)^n}{(\zeta + 1)^n - (\zeta - 1)^n} .
$$

The point ζ = 1 becomes the trailing edge, $w = n$, and the rest of the circle the two surfaces
(figure, panels A and B). An edge angle of 180° gives $n = 1$, which maps the circle to a circle. An
angle of 0 gives $n = 2$, the Joukowski airfoil, whose surfaces meet in a cusp.

*Why the curvature is infinite at the edge.* Near ζ = 1 the second term is small, and the formula is
very nearly

$$
w - n \approx 2n\left(\frac{\zeta - 1}{2}\right)^{n} ,
$$

a power of the distance from the edge. Along the circle, a distance $s$ from ζ = 1, the circle is a
straight line that has bent aside by about $s^2/(2R)$, with $R$ its radius. Raising to the power $n$
puts the image's point a distance $\rho \propto s^n$ from the edge, and bends it aside from a straight
line by about $\rho\cdot n s/(2R)$, which is proportional to $\rho^{1 + 1/n}$. A curve that departs
from a straight line as $\rho^{1 + 1/n}$ has a curvature proportional to the second derivative,
$\rho^{1/n - 1}$. For an edge angle between 0 and 180°, $n$ is between 1 and 2, so the power is
negative, between −1/2 and 0, and the curvature grows without limit at the edge. The surface itself
is ordinary there, and ends in the stated direction.

*A worked example* (panel C). With the center at (−0.1, 0.1) and an edge of 10°, $n$ = 1.944 and
the power is −0.486, so each tenfold step closer to the edge multiplies the curvature by
$10^{0.486}$ = 3.07. Over the chord, the curvature of the upper surface is:

| Distance from the edge, over the chord | 10⁻³ | 10⁻⁴ | 10⁻⁵ | 5 × 10⁻⁶ | 10⁻⁶ | 10⁻⁷ |
| --- | --- | --- | --- | --- | --- | --- |
| Curvature, per chord | 3.4 | 11.6 | 36.4 | 51.2 | 113 | 346 |

The nose's curvature is 50.9, so the edge's passes it only within the last 0.0005 % of the chord.
The lower surface's is within 0.7 of these.

![the circle through 1 a Kármán–Trefftz airfoil is mapped from, its image, and the curvature of each surface rising without limit toward the trailing edge, with the part alternative 1 excepts shaded](img/oml_layout/karman_trefftz_edge.svg)

*Why it cannot be built as it is.* A section with no exact form in FreeCAD is built as a smooth
fitted curve, a B-spline: a curve of polynomial pieces shaped by control points, called *poles*, of
which more are needed the harder the shape. The design holds the fit to three limits:
- its distance from the formula, at most 0.002 % of the body's size;
- its curvature, within 1 % of the largest curvature;
- the same number of rises and falls of curvature.

Where the curvature is infinite the second limit has no meaning, and a fitted curve, whose curvature
is finite, cannot meet it.

*What is affected.* Every Kármán–Trefftz airfoil, except one whose edge angle is 180°, a circle.
Until this is decided they are read, carried to OpenVSP and back, and refused when they are built.

*Re-posed 2026-12-21: rewritten to stand alone, with the formula, why the curvature grows without
limit and how fast, a worked example, terms defined, and a figure. The question, the alternatives and
the measurements are unchanged.*

**Alternatives**

1. **The limits on curvature are dropped next to the edge.** Within a stated part of the chord of the
   trailing edge only the distance is checked, and that the curve runs on to the edge without
   turning back. Everywhere else all three limits hold, with the largest curvature taken outside that
   part. The part is 0.1 % of the chord, or 1 % where a fit does not pass with that.
   *Benefits.* The published formula, within the distance limit everywhere. Nearly every section of OpenVSP's
   range is built, most with 9 to 30 poles.
   *Drawbacks.* What the curvature does in the last thousandth of the chord is not checked.
   *Prerequisites.* None.
2. **The last part is straight.** Each surface ends in a straight line to the edge, from a stated
   distance ahead of it, joined with continuous curvature.
   *Benefits.* A finite curvature everywhere, checked everywhere.
   *Drawbacks.* Changes the formula, with a distance and a way of joining that nobody has published. The
   edge's angle becomes the straight parts' and not the one stated.
   *Prerequisites.* None.
3. **Points joined by a named curve,** as the 6-series is built: points evenly spaced around the
   circle, and the section names one of the four curves a table section may name.
   *Benefits.* Built already for the 6-series. A spline through 51 points has the formula's rises and falls up
   to the last 0.5 % of the chord, and OpenVSP's curve is OpenVSP's own.
   *Drawbacks.* The shape has a formula, so its points are a choice that nothing asks for. The section
   file gains a key with no default, and the curvature next to the edge is no better known.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. The infinite curvature belongs to the shape, lies in a part of the chord too short to
make, and is the only thing the limits cannot describe. Excepting that part leaves the published
formula untouched and every other limit in force.

**Evidence**

*2026-12-18.* Alternative 1 on 48 sections, whose circle's center ranges over OpenVSP's, with edge
angles of 0, 5, 10, 30, 90 and 180° ([oml86_karman_trefftz_tail.csv](../data/oml86_karman_trefftz_tail.csv)).
Of the 96 surfaces 84 were fitted with 0.1 % excepted and 7 more with 1 %, all within 1.7 × 10⁻⁵ of the
chord, with 9 to 112 poles. The five that 120 poles did not fit are far from airfoils: one 0.98 of its chord thick, and the lower
surface of three 2.4 times their chord thick. For alternative 3, a
curvature-continuous spline lies within 3.1 × 10⁻⁶ of the chord of the formula through 51 points and
through 201. For alternative 2, on three sections with edges of 5, 10 and 30°, a straight line over the last 1 %
of the chord lies up to 1.1° from the edge's stated direction on each surface, and 4.0 × 10⁻⁵ of the chord from the formula,
twice the limit. Over the last 0.1 % it is up to 0.3° and 8.6 × 10⁻⁷.

### OQ-DES-OML87 — Where a free-form section's quarters start when no point marks them — OPEN

**Problem**

*Labels, and how the loft uses them.* A free-form section is a closed outline through points a
designer writes, its *knots*. Each knot carries a label $t$ that counts quarters of a turn around the
section: 0 at the middle of the right side, 1 at the bottom, 2 at the left, 3 at the top, and 4 back
at the start. Between knots, $t$ runs evenly along each segment. The loft joins two neighboring
stations at equal $t$: the point labeled 1.5 on one is joined to the point labeled 1.5 on the next.
So the labels decide which points are joined, and badly chosen labels twist the surface between the
stations.

*The labeling tool's two rules.* A tool writes a station's labels so that they mark the neighbor's
corresponding points.
- Its first rule gives each knot the $t$ of the neighbor's point whose *outward normal*, the
  direction straight out of the outline, points the same way.
- That fails where a whole side has one normal: beside a circle, every knot on a flat side would be
  sent to the same point of the circle. The tool then uses its second rule, the *rule by length*.
  Each knot gets the neighbor's $t$ at the same fraction of the same quarter's length. A knot 40 % of
  the way along the outline's second quarter is joined to the point 40 % of the way along the
  neighbor's second quarter, which has $t$ = 1.4.

*The gap.* The rule by length needs to know where each quarter of the section starts and ends. Where
the section has knots labeled exactly 1, 2 and 3, those are the ends. The definition file does not
require such knots: only the first knot's label is fixed, at 0. An octagon with a knot at the middle
of its right side and otherwise only its eight corners is a valid section, and so is a pentagon.
Nothing says where their quarters start. The tool refuses these sections when it needs the rule by
length, so beside a circle the designer must label them by hand or add knots. Sections the first rule
labels, such as a polygon beside a rectangle or any smooth curve beside a circle, are not affected,
and neither is any section with knots at its four quarters.

*A worked example* (figure). A pentagon 100 mm wide and 60 mm high has the knots K0 = (50, 0),
K1 = (50, −30), K2 = (−20, −30), K3 = (−50, 10), K4 = (10, 30) and K5 = (50, 25), in mm, clockwise
from the middle of its right side. Its sides are 30.0, 70.0, 50.0, 63.2, 40.3 and 25.0 mm long, 278.6 mm
in all. It is joined to an 80 mm circle, whose quarters are its four quadrants. The alternatives below
put the starts of quarters 1, 2 and 3 at:

| Alternative | Quarter 1 starts | Quarter 2 starts | Quarter 3 starts | Labels of K0 to K5 |
| --- | --- | --- | --- | --- |
| 2, from labels in equal steps | (15, −30) | (−50, 10) | (30, 27.5) | 0, 0.462, 1.412, 2, 2.758, 3.446 |
| 3, center lines | (0, −30) | (−42.5, 0) | (0, 26.7) | 0, 0.375, 1.348, 2.192, 3.139, 3.670 |
| 4, farthest points | (15, −30) | (−50, 10) | (10, 30) | 0, 0.462, 1.412, 2, 3, 3.617 |
| 5, no quarters | — | — | — | 0, 0.431, 1.436, 2.154, 3.062, 3.641 |

For alternative 3, for example, quarter 0 runs from K0 down the right side to K1 (30 mm), then along
the bottom to (0, −30) (50 mm), 80 mm in all. K1 is 30/80 of the way along it, so it takes
$t$ = 0.375 and is joined to the circle 0.375 of a quarter, 33.75°, below its right-hand point. The
labels differ by up to 0.38 of a quarter between alternatives, which is 24 mm around the 80 mm
circle.

![the pentagon of the worked example beside an 80 mm circle, under alternatives 2 to 5: where each puts the starts of the quarters, and the point of the circle each knot is joined to](img/oml_layout/free_form_quarters.svg)

*How much it matters.* The choice moves the joined points by up to 32 mm on a 100 mm × 60 mm section,
a slant of 32° over a 50 mm span.

*Re-posed 2026-12-21: rewritten to stand alone, with the labels and the tool's rules defined, a worked
example and a figure. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Refuse.** The designer adds a point at the middle of each side, or labels the section by hand.
   *Benefits.* Nothing is guessed. Adding a point to a straight side does not move the outline.
   *Drawbacks.* The tool gives no labels for a plain octagon or pentagon beside a circle, the case in
   which a designer is least likely to know the right ones. On a curved side a point cannot be added
   without splitting the curve by hand.
   *Prerequisites.* None; this is what the tool does now.
2. **At the present labels.** A quarter starts at the place on the outline where the labels already
   there, run evenly along each segment, reach 1, 2 and 3.
   *Benefits.* Follows the section's own layout, which is what the loft uses today.
   *Drawbacks.* The result depends on the labels the tool is asked to replace: an octagon labeled in equal
   steps is joined 8.7 mm off, where every other rule joins it exactly. Running the tool twice can give two
   answers.
   *Prerequisites.* None.
3. **Where the outline crosses the center lines.** The quarters start where the outline crosses the
   section's vertical and horizontal center lines: straight below, left of and above the point the
   section's coordinates are measured from.
   *Benefits.* Does not depend on the old labels. Exact on every section that is symmetric
   about both center lines, and within 4.1 mm on the two lopsided sections measured. Agrees with points at
   the middles of the sides wherever the designer would put them.
   *Drawbacks.* An outline that does not enclose its center, or crosses a center line more than once, has no
   one such point and must still be refused.
   *Prerequisites.* None.
4. **Where the outline reaches farthest.** The quarters start at the lowest, leftmost and highest points,
   a flat side counting by its middle.
   *Benefits.* Does not depend on the old labels; agrees with matching normals.
   *Drawbacks.* On a lopsided section the lowest point can be far to one side: 31.5 mm off on the egg, 22.0 mm on
   the pentagon.
   *Prerequisites.* None.
5. **No quarters.** Each point takes the neighbor's $t$ at the same fraction of the whole outline's length,
   counted from the first point.
   *Benefits.* Always defined, whatever the outline's shape; about as close as alternative 3 on the sections measured.
   *Drawbacks.* Length missing in one quarter shifts every point after it, so one long side moves the labels of the side
   opposite. A section with points at its quarters is labeled by a different rule from one without.
   *Prerequisites.* None.

**Recommendation**

Alternative 3, refusing only an outline that crosses a center line more than once on one side or does not
enclose its center. It is exact on symmetric sections whatever their old labels, close on lopsided ones, and is what
the labels 1, 2 and 3 already mean.

**Evidence**

*2026-12-18.* Three sections were labeled by each rule against a circle, an octagon 100 mm across its
flats, and a six-sided egg and a pentagon of no symmetry, each 100 mm × 60 mm. Each was given two sets of starting labels: one
that roughly follows each point's angle, and one in equal steps. The table gives the largest distance around the body from a point to the point it
is joined to ([oml87_quarter_points.csv](../data/oml87_quarter_points.csv)).

| Section, starting labels | 2, present labels | 3, center lines | 4, farthest points | 5, whole length |
| --- | --- | --- | --- | --- |
| Octagon, by angle | 0.0 mm | 0.0 mm | 0.0 mm | 0.0 mm |
| Octagon, even | 8.7 mm | 0.0 mm | 0.0 mm | 0.0 mm |
| Egg, by angle | 5.7 mm | 4.1 mm | 31.5 mm | 3.8 mm |
| Egg, even | 8.0 mm | 4.1 mm | 31.5 mm | 3.8 mm |
| Pentagon, by angle | 7.8 mm | 3.2 mm | 22.0 mm | 3.9 mm |
| Pentagon, even | 7.3 mm | 3.2 mm | 22.0 mm | 3.9 mm |

### OQ-DES-OML88 — How the export writes the stations it adds to a span of rounded rectangles — OPEN

**Problem**

*Why the export adds stations.* The OML is defined by *stations*, cross-sections at places along the
body, and a *loft*, the surface through them. FreeCAD builds the loft exactly. When the OML is
exported to OpenVSP, OpenVSP lofts the same stations by its own method, and its surface comes out
slightly different. To keep OpenVSP's surface close to FreeCAD's, the export adds stations between
the designer's own, each a section cut across the FreeCAD surface. The two surfaces must agree within
0.1 % of the body's size (0.1 mm on today's bodies) and within 3° in direction, the angle between
their surfaces at corresponding points. The *equivalence check* measures both.

*Controls.* Each of the four sides of a station can carry *controls* that shape how the surface
leaves it: an *angle*, at which the surface leaves the station, measured from the body's axis; a
*slew*, the sideways turn of that direction; a *strength*, how far the surface keeps that angle before it turns toward the next station; and a
*curvature*, how fast it then bends. They are given only at the middles of the four sides. Between
them, around the corners, OpenVSP spreads the four values by its own rule.

*Two ways of writing a station.* OpenVSP offers a *rounded rectangle*, set by a width, a height and
four corner radii, and an *edit curve*, a closed curve through many points.

*What was decided, and what fails.* Where every section along a span is a rounded rectangle,
OQ-DES-OML12 decided that the added stations are written as rounded rectangles with all their
controls set from the loft, and crowded toward the middle of the span. That was chosen on distance
alone. The direction had not been measured, and the 3° limit was decided later.

Measured now, the direction never comes within the limit. On two such spans it is 9° to 12° off with
4, 8 or 16 stations added, although the distance falls to 0.07 to 0.08 mm. The cause is that an
added station's controls exist only at the middles of its four sides, while inside a span the
corners can move at a different rate from the sides. OpenVSP's spread of the four side values then
turns the surface the wrong way at the corners, at every added station. Spans of other shapes are
written with no controls at the added stations, and do not have this fault.

*A worked example* (figure, panels A and B). A span runs 50 mm from a 100 mm square with corners of
40 mm radius to a 100 mm square with corners of 10 mm radius. The middles of the sides stay 50 mm from
the axis all along, so their angle is 0°. The corners do not: where a corner of radius $r$ crosses
the diagonal, it is

$$
d(r) = \sqrt{2}\,\Bigl(50 - r\bigl(1 - 1/\sqrt{2}\bigr)\Bigr)\ \text{mm}
$$

from the axis: 54.1 mm at the first end and 66.6 mm at the last. If the radius changes evenly, the
corner moves out 12.4 mm over 50 mm and the surface there leans out at
$\arctan(12.4/50)$ = 14.0°. An added station halfway, with its corners of 25 mm radius, is given
the sides' angle of 0° at all four sides. Spread around it, that is 0° at its corners too, 14° from
the surface it was cut from.

![a span between two rounded squares seen along the body, with an added station halfway; the distance from the axis of a side middle and of a corner along the span; and six added stations spaced evenly and toward the middle](img/oml_layout/rounded_span_stations.svg)

*Spacing* (panel C). With $N$ stations added, even spacing puts station $k$ at the fraction
$f_k = k/(N+1)$ of the span. The spacing OQ-DES-OML12 chose puts it at
$s_k = \tfrac12\bigl(f_k + \arccos(1 - 2f_k)/\pi\bigr)$, halfway between even spacing and a spacing
that crowds stations toward the middle. With six stations on a 50 mm span, even spacing puts them
7.1 mm apart, and the crowded spacing 5.9 to 6.4 mm apart in the middle and 9.7 mm from each end.

*What is affected.* Every span between two rounded rectangles that OpenVSP lofts differently: those
with a nonzero angle, curvature or slew at either end. Today's nose and tail have none that needs
stations added. Until this is decided the export refuses such a span, naming this question.

A second case depends on the answer. A station belongs to two spans but has one section. Where a
neighboring span needs its stations written as edit curves, the shared station is one too, so the
rounded-rectangle span beside it cannot keep a rounded rectangle at that end.

*Re-posed 2026-12-21: rewritten to stand alone, with the export, the controls and the two ways of
writing a station defined, why the corners go wrong worked through on an example, the spacings as
formulas, and a figure. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Rounded rectangles, no controls, evenly spaced.** Each added station stays a rounded rectangle, but
   leaves every control unset, so that OpenVSP runs a smooth surface through them.
   *Benefits.* Meets both limits with 3 to 7 stations on the five spans measured. A designer who opens the file
   sees rounded rectangles with a width, height and corner radii.
   *Drawbacks.* Cannot be used in a body where another span needs edit curves, so two rules are needed, and which
   one a span gets depends on its neighbors.
   *Prerequisites.* None.
2. **Rounded rectangles, no controls, crowded toward the middle of the span.** As alternative 1, with the spacing
   OQ-DES-OML12 chose.
   *Benefits.* The least change to what was decided.
   *Drawbacks.* Needs 3 to 9 stations, up to 3 more than even spacing and never fewer. At 8 and 16
   stations its error is 2 and 4 times alternative 3's. The other drawbacks of alternative 1 apply.
   *Prerequisites.* None.
3. **Edit curves, as every other span.** Every station of the span, the designer's two included, is written as a
   closed curve through the exact section, with no controls at the added stations, evenly spaced.
   *Benefits.* One rule for every span, and it works beside any neighbor. Meets both limits with 3 to 7
   stations, and its error falls to 0.009 mm and 0.4° at 16, against 0.040 mm and 1.4° for alternative 2.
   *Drawbacks.* In OpenVSP the stations are curves of many points, not rounded rectangles with a radius to
   change. That already holds for today's tail.
   *Prerequisites.* None; the export already does this for other spans.

**Recommendation**

Alternative 3. It needs no more stations than the others, gives the closest surface, and replaces a rule that
depends on the kind of section, and on the neighboring spans, with one rule for every span. Alternative 1 is the better choice
only if designers will edit the exported stations by hand in OpenVSP.

**Evidence**

*2026-12-18.* Five spans of rounded rectangles, each 50 mm long and about 100 mm × 80 mm, were exported each way, built in
OpenVSP 3.50.5 and measured with the equivalence check. The table gives the fewest stations that meet both
limits, with the distance and angle there
([oml88_rounded_span.csv](../data/oml88_rounded_span.csv)).

| Span | 1, rounded, even | 2, rounded, mid-span | 3, edit curves |
| --- | --- | --- | --- |
| Width and corner radii both change | 6 (0.093 mm, 2.8°) | 9 (0.096 mm, 2.3°) | 6 (0.096 mm, 2.9°) |
| Square corners, width changes | 6 (0.096 mm, 2.8°) | 8 (0.083 mm, 2.1°) | 7 (0.070 mm, 1.3°) |
| Tapers to a narrower end | 5 (0.065 mm, 2.3°) | 5 (0.071 mm, 1.3°) | 4 (0.092 mm, 1.6°) |
| Bulges between equal ends | 3 (0.100 mm, 1.3°) | 3 (0.058 mm, 1.5°) | 3 (0.072 mm, 1.3°) |
| Rises as it goes | 7 (0.077 mm, 1.4°) | 8 (0.091 mm, 2.2°) | 7 (0.066 mm, 1.3°) |

With every control set, as decided, the first span was 0.348, 0.161 and 0.083 mm and 9.5°, 11.3° and 11.6° off with 4,
8 and 16 stations, and the third 0.289, 0.142 and 0.070 mm and 8.8°, 10.3° and 10.3°.

*2026-12-19.* The corrections recommended in OQ-DES-OML76, OQ-DES-OML93 and OQ-DES-OML94 change the sections between two rounded stations slightly, by up to 0.7 mm on slewed
bodies, so that they are no longer exactly rounded rectangles. If those are chosen, alternatives 1 and 2 hold such spans only as closely as
a rounded rectangle fits the corrected corner, and alternative 3 is unaffected.

### OQ-DES-OML89 — Where the export puts the stations it adds to a span that closes to a point — OPEN

**Problem**

OpenVSP and FreeCAD build slightly different surfaces from the same stations. To keep OpenVSP's surface
close to the FreeCAD one, the export adds stations between the designer's own, each a section cut from the
FreeCAD surface, and it spaces them evenly along the body. The two surfaces must agree within 0.1 % of the body's
size (0.1 mm on today's bodies) and within 3° in direction.

A body may end in a point: a station with no section, where the surface closes. No station is added to such a span
today. It goes out as the designer wrote it, and the check reports it if it is too far off.
On four such spans it is: 0.11 mm to 0.30 mm, and up to 7° where the span runs to a rounded rectangle.

Even spacing, the rule for every other span, makes a blunt tip worse: 1.1 mm to 1.2 mm and 12° to 14° with 8
stations added. A blunt tip is round like the end of an egg, and most of its change in width happens in the first few
millimeters, where even spacing puts no station. A pointed tip, like a cone's, widens steadily, and even
spacing suits it.

A second choice goes with the spacing. The designer gives the tip *controls*: the angle, slew, strength and curvature with which
the surface leaves it. OQ-DES-OML30 decided that a span with added stations is written with no controls at its two ends, so
that OpenVSP finds the direction itself. At a tip it has to find it from stations that are far apart beside how quickly the surface turns there.

Any body whose end is a point and whose sections are not all circles on one axis is affected. Today's nose and tail are not: both end in flat faces.

*Re-posed 2026-12-19: alternatives 5 and 6, which keep the tip's angle, were added. The trial that had ruled them out scaled the tip's strength wrongly.*

**Alternatives**

In each, the added stations are closed curves through the exact section with no controls, as on other spans. In 1 to 3 the tip has
none either.

1. **Evenly spaced, as other spans.**
   *Benefits.* One rule for every span. It holds a pointed tip with 6 stations (0.059 mm, 2.0°).
   *Drawbacks.* It does not hold any of the three blunt tips, with 12 stations either (0.74 mm to 0.80 mm).
   *Prerequisites.* None.
2. **Crowded toward the tip.** Station $j$ of $N$ stands at the fraction $(j/(N+1))^2$ of the span from the tip.
   *Benefits.* It holds all three blunt tips with 6 stations, at 0.063 mm to 0.069 mm.
   *Drawbacks.* A pointed tip needs 12 stations; with 8 it is 0.116 mm off, no better than with none added.
   *Prerequisites.* None.
3. **Equal steps along the surface.** The stations stand at equal lengths along the body's outline, measured from the tip. On a blunt
   tip these crowd toward the tip, since the outline there runs mostly outward. On a pointed one they are even.
   *Benefits.* One rule that follows the shape. It holds three of the four spans with 6 stations.
   *Drawbacks.* The fourth, a blunt tip to a circle with an angle, needs 12: it is 3.5° off at 6 and 3.8° at 8. The outline's length has to be computed from the surface.
   *Prerequisites.* None.
4. **No stations, and the check reports it,** as now.
   *Benefits.* The file holds the designer's own stations and nothing else.
   *Drawbacks.* None of the four spans meets the limits.
   *Prerequisites.* None.
5. **Equal steps along the surface, and the tip keeps its angle.** The stations stand as in alternative 3. The tip is written with the
   definition's angle, slew and strength, the strength rescaled to the spacing, and with its curvature left blank.
   *Benefits.* The only one to hold all four spans with 6 stations (at most 0.092 mm and 2.4°), and its error falls with every station added: at most 0.031 mm with 12.
   *Drawbacks.* An exception to OQ-DES-OML30's rule. The outline's length, and its rate of change at the tip, have to be computed from the surface.
   *Prerequisites.* None.
6. **Equal steps of the loft's parameter, and the tip keeps its angle.** The loft's own parameter runs evenly from 0 at the tip to 1 at the other station,
   and the stations stand where it has equal steps.
   *Benefits.* Nothing has to be measured along the outline, and the strength is simply divided by the number of pieces. It is the closest of all on a blunt tip to a circle with an angle
   (0.010 mm with 6 stations), and holds all four spans with 8 (at most 0.068 mm and 2.3°).
   *Drawbacks.* A blunt tip to a rounded rectangle needs 8 stations (0.114 mm with 6). It is the same exception to OQ-DES-OML30's rule.
   *Prerequisites.* None.

**Recommendation**

Alternative 5. It holds every span measured with the fewest stations, by one rule decided by the shape, with no need to tell a blunt
tip from a pointed one. Alternative 6 is nearly as good and simpler, at two more stations on one span. If no exception to OQ-DES-OML30's rule is wanted, alternative 3.

**Evidence**

*2026-12-19.* Four spans, each 50 mm long from a point to a section about 100 mm × 80 mm, were exported each
way, built in OpenVSP 3.50.5 and measured with the equivalence check's projection
([oml89_point_spans.csv](../data/oml89_point_spans.csv)). With 6 stations added:

| Span | None added | 1, even | 2, crowded | 3, along the surface | 5, and the angle kept | 6, by parameter, angle kept |
| --- | --- | --- | --- | --- | --- | --- |
| Blunt tip to a circle | 0.172 mm, 1.0° | 1.438 mm, 14.7° | 0.063 mm, 1.0° | 0.056 mm, 2.1° | 0.075 mm, 1.2° | 0.074 mm, 1.1° |
| Blunt tip to a circle with an angle | 0.193 mm, 1.3° | 1.571 mm, 16.6° | 0.066 mm, 1.1° | 0.097 mm, 3.5° | 0.077 mm, 1.2° | 0.010 mm, 0.3° |
| Blunt tip to a rounded rectangle | 0.297 mm, 6.8° | 1.574 mm, 13.8° | 0.069 mm, 1.1° | 0.092 mm, 1.8° | 0.092 mm, 1.3° | 0.114 mm, 1.5° |
| Pointed tip to a circle | 0.111 mm, 2.8° | 0.059 mm, 2.0° | 0.307 mm, 4.3° | 0.089 mm, 1.9° | 0.090 mm, 2.4° | 0.072 mm, 2.4° |

With the tip's curvature written as well, the surface is 1.2 mm to 16.6 mm off, and it gets worse as stations are added: 1.2 mm with 4 and 12.6 mm with 12
on a blunt tip to a circle. The likely reason is that a direction and a curvature at one end fix the whole curve from that end, so that a
small difference grows from station to station. This is why alternatives 5 and 6 leave the curvature blank.

### OQ-DES-OML90 — How the export holds a cap on an end the body leaves at an angle — OPEN

**Problem**

A body's end can be closed by a *cap*: a round, edge or sharp surface that joins the top of the end section to the
bottom, beyond the last station. The definition names the cap, FreeCAD builds it by OpenVSP's own recipe, and the export writes
its name, so that OpenVSP builds its own. The two must agree within 0.1 % of the body's size (0.1 mm on today's
bodies) and within 3° in direction.

A cap starts off in the direction in which the surface leaves the end station. OpenVSP takes that direction from its own
surface, so any difference there is carried outward along the whole cap.

The export often has to add stations along the last span, for the span's own sake. OQ-DES-OML30 decided that a span with
added stations is written with no controls at its two ends (a *control* sets the angle, slew, strength and curvature with which the surface
leaves a station). OpenVSP then chooses the end direction itself, so that the surface bends smoothly through the added stations. It comes close to the right one
only as the stations get closer together. With 8 stations added, a round cap on a rounded rectangle is 0.39 mm off where the body leaves the end straight, and 1.6 mm where it
leaves at 20°.

Every round, edge or sharp cap is affected where the span beside it needs added stations, and also where it needs none but the
section's top and bottom differ: on a keystone section or one with uneven corners OpenVSP joins other points than the
solid does, and the cap is 0.2 mm to 1.3 mm off, until the span is written as cut sections whose labels are alike top and bottom (IP-OML-102).
Flat ends are not affected, and today's nose and tail have flat ends.

*Re-posed 2026-12-19: widened from ends at an angle to every capped end. Caps on straight ends had been taken to agree, which had been measured only with no
station added. Alternatives 5 and 6 were added.*

**Alternatives**

1. **Even spacing, more stations.**
   *Benefits.* No new rule.
   *Drawbacks.* A round cap on a straight end is still 0.10 mm to 0.46 mm off with 16 stations, and one at 20° is not held with 24.
   *Prerequisites.* None.
2. **Stations gently crowded toward the capped end.** The last gap is about a third of the average one.
   *Benefits.* With 16 stations it holds the caps on a straight end (0.007 mm to 0.093 mm; a round or sharp cap on uneven corners 0.120 mm and 0.102 mm) and
   on a circle at 10° (at most 0.081 mm). On an angled rounded rectangle it is the closest of those that keep the cap, or within 0.1 mm of it: 0.14 mm to 0.29 mm at 10° and 0.23 mm to 0.38 mm at 20°.
   *Drawbacks.* It needs about 16 stations where the span may need 4. At 20° it holds no cap. It cannot be crowded much further: OpenVSP
   spaces stations equally in its own parameter, so a very short last gap makes its surface run past the end and back, and the cap then
   starts backward, 28 mm off.
   *Prerequisites.* None.
3. **The cap written as stations.** The cap itself is cut by planes and written as one more span, closing to an edge.
   *Benefits.* The closest on an angled circle's round cap: 0.010 mm and 0.7° with 8 stations in the cap.
   *Drawbacks.* The file no longer says the body has a cap, so a designer cannot change it and an import reads a longer
   body. On an angled rounded rectangle it is 0.54 mm off with 16 stations, since the cap's outline changes
   abruptly where its side walls end.
   *Prerequisites.* A way to cut a cap by a plane. The one used for the measurement is approximate.
4. **Leave the cap as it is, and let the check report it,** as now. The stations are those the span needs without its cap.
   *Benefits.* No more stations than the body needs.
   *Drawbacks.* Few capped ends whose span needs added stations pass the check.
   *Prerequisites.* None.
5. **The capped end keeps its direction.** The end station is written with the definition's own angle, slew and strength, and
   with its curvature left blank. The strength is divided by the number of pieces the added stations cut the span into, since it says how far the surface runs
   per piece. The added stations still have no controls.
   *Benefits.* The cap no longer depends on the number or spacing of the stations. It holds every cap measured on a
   straight end, at most 0.093 mm and 2.3°, and every cap on a circle at 10°, at most 0.080 mm. On a circle at 20° a round cap is within 0.048 mm, and an edge and a sharp cap are just over the limit, at 0.102 mm and 0.107 mm. With a slew of 10° an edge or sharp cap is within 0.077 mm. On all of these the span is
   as close as with blank ends, or closer.
   *Drawbacks.* One exception to OQ-DES-OML30's rule. On an angled rounded rectangle it is worse than alternative 2: 0.5 mm to 1.5 mm at 10° and 1.6 mm to 2.0 mm at 20°, since
   the direction OpenVSP spreads around the corners from the four sides is not the solid's there. The span suffers too, up to 6.6° at 20°.
   *Prerequisites.* None.
6. **Alternative 5 where the body leaves the end straight or the section is a circle, alternative 2 elsewhere.**
   *Benefits.* On every end measured it is the closest of those that keep the cap in the file, or within 0.1 mm of it.
   *Drawbacks.* Two rules. No cap on an angled rounded rectangle is held either way, nor is a round cap on a circle that the body leaves with a slew of 10°, 0.70 mm.
   *Prerequisites.* None.

**Recommendation**

Alternative 6. Its first half removes the error on straight ends at no cost in stations, and they are the usual case. For the second half the answer is less certain:
no alternative holds a cap on a rounded rectangle that the body leaves at an angle, and those figures should be measured again
once OQ-DES-OML96 has decided how such a cap is built. If only one rule is wanted, alternative 5.

**Evidence**

*2026-12-19.* One-span bodies 50 mm long and about 100 mm × 80 mm, capped at an end whose four sides have an angle of
−20°, were exported each way, built in OpenVSP 3.50.5 and measured with the equivalence check
([oml90_angled_caps.csv](../data/oml90_angled_caps.csv)). Distance and angle on the cap:

| Cap and end section | 1, even, 8 | 2, gently crowded, 16 | 3, as stations, 8 |
| --- | --- | --- | --- |
| Round, circle | 0.767 mm, 1.5° | 0.055 mm, 0.7° | 0.010 mm, 0.7° |
| Round, rounded rectangle | 0.767 mm, 84° | 0.185 mm, 90° | 0.596 mm, 90° |
| Sharp, circle | not measured | 0.153 mm, 41° | 0.084 mm, 30° |
| Edge, circle | not measured | 0.142 mm, 65° | not measured |
| Sharp and edge, rounded rectangle | not measured | 0.726 mm, 71° and 90° | not measured |

Tripling the points on each section left the rounded rectangle's 0.185 mm unchanged, so it does not come
from how the sections are written.

*2026-12-19.* Every alternative that keeps the cap was then measured on straight ends and, with a body that tapers more, on angled ones
([oml90_capped_end_direction.csv](../data/oml90_capped_end_direction.csv)). The span is 60 mm long on the straight ends and 50 mm on the angled ones. Largest distance on a round cap, in mm:

| End section, direction | None added | 1, even, 8 | 1, even, 16 | 2, gently crowded, 16 | 5, direction kept, 8 and 16 |
| --- | --- | --- | --- | --- | --- |
| Circle, straight | 0.012 | 0.302 | 0.102 | 0.021 | 0.004 |
| Rounded rectangle, straight | 0.005 | 0.387 | 0.131 | 0.026 | 0.006 |
| Keystone, straight | 0.225 | 0.407 | 0.148 | 0.066 | 0.045 |
| Uneven corners, straight | 1.280 | 0.496 | 0.230 | 0.120 | 0.093 |
| Rounded rectangle to a circle, straight | 0.005 | 1.391 | 0.465 | 0.093 | 0.006 |
| Circle, 10° | 0.018 | 0.109 | 0.053 | 0.030 | 0.024 |
| Circle, −20° | 0.035 | 1.609 | 0.585 | 0.111 | 0.048 |
| Circle, slew of 10° | 0.666 | 1.358 | 2.293 | 0.744 | 0.701 |
| Rounded rectangle, 10° | 1.001 | 0.365 | 0.207 | 0.142 | 1.469 |
| Rounded rectangle, −20° | 1.147 | 1.614 | 0.590 | 0.231 | 1.600 |

Edge and sharp caps on straight ends show the same order, at most 0.090 mm and 2.0° with the direction kept.

The curvature is left blank because writing it gains nothing. The cap is the same to 0.0001 mm in every case, since it starts from the direction alone, and on a rounded
rectangle at −20° the span beside it becomes 0.25 mm and 7.9° off with 8 stations, against 0.067 mm and 2.7° with the curvature blank.

Where the body leaves a circle with a slew of 10°, a round cap is not held either way, and
even stations with blank ends get worse with their number. It is 0.67 mm off with no station added, so the difference is in the cap itself. Edge and sharp caps are held with the direction
kept, 0.077 mm and 0.062 mm, against 0.32 mm and 0.34 mm gently crowded. A rounded rectangle with that slew could not be
measured, since its cut sections are refused by OQ-DES-OML91.

*2026-12-19.* Two things bear on these figures. The cap on an angled end is measured as now built, with creases of its own along its joints beside the corners, where the largest
angles in the first table are; OQ-DES-OML96 asks whether it is built without them, and both tables are to be measured again if it is. And a cap on a section whose top corner is square where its bottom
one is round, or the other way about, is 2.7 mm to 3.6 mm from OpenVSP's even where the body leaves straight, since OpenVSP pairs the two halves at equal $t$ and
a square corner takes none. No alternative changes that; it stays reported by the check.

### OQ-DES-OML91 — Where the export puts a section's quarter points when its highest point passes a corner — OPEN

**Problem**

When the export adds a station, it writes the section as a closed curve. OpenVSP numbers the places around it from 0 to 4,
and joins equal numbers on neighboring stations. The numbers 0, 1, 2 and 3 are the *quarter points*. OQ-DES-OML27 decided
that they go at the section's right side, lowest point, left side and highest point. The joints where a straight side
meets a rounded corner also get numbers, the same ones on every station of the span.

A *slew* turns the direction in which the surface leaves a side, and makes the sections along the span twist slightly. The flat
top of a rounded rectangle then tilts, and its highest point is no longer near the middle of the top but at one end of
it, past the joint with the corner. The quarter point would have to come after a joint whose number is
larger. The section then cannot be numbered, and the export stops with an error naming the span.

It happens in three situations:

- between two rounded rectangles with a slew of 5° or more at one end; 2° is written;
- between a rounded rectangle (with or without a keystone or uneven corners) or a spiral one and a circle, where the controls are left blank and the body is stated
  smooth, C1 or C2;
- beside every skewed section, next to a circle or a rounded rectangle, even where the surface leaves straight.

It matters wherever a span between rounded rectangles is written as closed curves: beside a span that needs
them now, and everywhere if OQ-DES-OML88 is decided for alternative 3. Today's nose and tail have none of these.

*Re-posed 2026-12-19: widened from slewed spans to blank controls and skewed sections, which the coverage review found refused for the same reason.*

**Alternatives**

1. **Refuse such a span,** as now.
   *Benefits.* Nothing changes.
   *Drawbacks.* Slews, blank controls and skews that the definition allows and FreeCAD builds cannot be exported.
   *Prerequisites.* None.
2. **Put the quarter points at the middles of the four sides, always.** These are the loft's own side middles, where the designer's controls act.
   They are always between the same two joints, so the order never changes.
   *Benefits.* Every section can be numbered, by one rule. On the slewed spans that were refused, 6 stations hold 0.003 mm and 0.1°. Today's tail is
   unchanged: 9 stations, 0.083 mm and 1.7°.
   *Drawbacks.* A quarter point is no longer exactly the highest or lowest point of the section, so that $t$ = 3 in the OpenVSP file is not the
   top on a tilted section.
   *Prerequisites.* None.
3. **Put them at the side middles only on a span where an extreme point passes a joint.**
   *Benefits.* Files exported today do not change at all.
   *Drawbacks.* Two rules, and a small change of slew switches a span from one to the other. Two spans that share a station have
   to agree on one.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It removes the failure with one simpler rule, and costs nothing on the bodies measured.

**Evidence**

*2026-12-19.* Bodies of one 50 mm span about 100 mm × 80 mm, and today's tail, were exported both ways, built in OpenVSP 3.50.5 and
measured with the equivalence check ([oml91_quarter_points.csv](../data/oml91_quarter_points.csv)).

| Body | Stations added | At the extremes (1) | At the side middles (2, 3) |
| --- | --- | --- | --- |
| Rounded rectangles, slew 5° | 6 | refused | 0.002 mm, 0.1° |
| Rounded rectangles, slew 10° | 6 | refused | 0.003 mm, 0.1° |
| Pentagon to rounded rectangle, slew 10° | 6 | 0.108 mm, 3.5° | 0.108 mm, 3.5° |
| Circle to rounded rectangle, slew 10° | 6 | 0.076 mm, 2.5° | 0.076 mm, 2.5° |
| Today's tail | 9 | 0.083 mm, 1.7° | 0.083 mm, 1.7° |

*2026-12-19.* Which spans are refused was measured on bodies of three stations, a middle one between two equal neighbors, with up to 13 settings of the controls
([oml91_refused_spans.csv](../data/oml91_refused_spans.csv)). Of 270 such bodies 42 are refused. With alternative 2
39 of them hold the between-stations tolerances, 0.1 % of the size and 3°, with 12 stations added to each span: 0.061 mm and 1.3° at most, on bodies 115 mm wide. The
other three failed for other reasons, since corrected, and were measured again the same day. Two set a curvature and leave its direction blank, and were cut from the wrong surface
(IP-OML-98): with alternative 2 they now hold 0.091 mm and 1.0°. One, between rounded rectangles with a slew, mixes square and round corners, and had two joints at one point (IP-OML-99): it is now
0.025 mm off with alternative 2, and its direction is over the limit only where a corner narrows to a square one, which is
OQ-DES-OML99.

### OQ-DES-OML92 — How the export adds stations to a body whose sections do not stand across one axis — OPEN

**Problem**

OpenVSP and this tool draw slightly different surfaces between the same cross-sections. The export therefore adds
cross-sections (*stations*) inside a span, cut from the FreeCAD solid, until OpenVSP's surface is within the tolerances:
0.1 % of the body's width or height, whichever is larger, and 3° between the surfaces' directions. It cuts them with planes square to the body's one
straight axis.

Two kinds of body have no such axis. A *stack* places and turns each section from the one before, so a duct can bend. A fuselage can also have
a station turned about its center, for example to meet a sloping bulkhead. A plane square to a fixed axis then cuts
such a body askew, crosses the neighboring stations, or misses it.

The export therefore writes these bodies with the definition's own stations and no others. On five bent or twisted ducts 2.8 m long and 0.3
to 0.5 m wide, whose distance tolerances are 0.4 and 0.5 mm, OpenVSP's surface is then 0.7 to 27 mm and 2.8° to 26° off. The check
reports it, but nothing brings the file within tolerance. Bodies whose stations are all unturned are not
affected, and today's nose and tail are among them.

**Alternatives**

1. **Write the body's own stations and let the check report,** as now.
   *Benefits.* Nothing changes, and the file has only the stations the designer drew.
   *Drawbacks.* None of the bodies measured is within its tolerances.
   *Prerequisites.* None.
2. **Write the loft's own controls as values, where the definition leaves them blank.** A blank control means "find a smooth
   value", and the two tools find different ones.
   *Benefits.* No station is added. On blank bent ducts the distance falls from 9.4 to 2.1 mm and from 27 to 5.1 mm.
   *Drawbacks.* It still misses the distance tolerance, and it does nothing where the controls are already set. Blank controls no longer come back blank on import.
   *Prerequisites.* None.
3. **Cut the added stations with planes that turn gradually along the span.** A plane part way along the span stands through the middle of the surface
   there, and its frame is turned from the first station's to the second's in the same proportion. The planes at the span's two ends are then the
   stations' own. Each section, the two ends included, is written as a closed curve, and placed in OpenVSP by its
   own offset and turns, which both kinds of body already hold. Stations are added until the check passes, as on other bodies.
   *Benefits.* Every body measured comes within its tolerances: with 1 to 2 stations added to each span where the controls are blank, 8 to 12
   where they are set.
   *Drawbacks.* The file has many stations the designer did not draw. A span that turns sharply enough for neighboring
   planes to meet inside the body cannot be cut, and would have to be refused.
   *Prerequisites.* OQ-DES-OML91 decided for its alternative 2, the quarter points always at the middles of the sides. With the rule
   in force, a twisted rounded rectangle is refused, or comes out 15 mm off.

**Recommendation**

Alternative 3. It is the only one that brings these bodies within tolerance, and it extends the method other bodies already use.

**Evidence**

*2026-12-19.* Five ducts of four sections each were exported as stacks, built in OpenVSP 3.50.5 and measured
against the FreeCAD solid with the equivalence check ([oml92_stack_stations.csv](../data/oml92_stack_stations.csv)). Alternative 3 has the
quarter points at the side middles. Stations are the number added to each span.

| Body | Controls | Own stations (1) | Controls written (2) | Turning planes (3) |
| --- | --- | --- | --- | --- |
| Circles, bent | blank | 9.39 mm, 3.2° | 2.14 mm, 1.0° | 2 stations: 0.24 mm, 0.1° |
| Rounded rectangles, bent | blank | 27.5 mm, 26° | 5.15 mm, 7.8° | 2 stations: 0.05 mm, 0.1° |
| Rounded rectangles, twisted | square to the section | 0.75 mm, 2.8° | the same | 8 stations: 0.24 mm, 0.5° |
| Rounded rectangles, bent | at an angle | 4.08 mm, 10.8° | the same | 8 stations: 0.72 mm, 0.8°; 12: 0.28 mm, 0.4° |
| Circle to rounded rectangles to circle, bent | square to the section | 6.81 mm, 9.6° | the same | 8 stations: 0.43 mm, 0.5° |

On the twisted duct 4 stations are worse than 2, 0.82 mm against 0.61 mm, so the count has to be found by
measuring and not by halving an estimate.

### OQ-DES-OML93 — Whether the crease a slew leaves beside a corner is removed — OPEN

**Problem**

The loft draws a body's surface from one station (cross-section) to the next. A station can be given a *slew*: an
angle that makes the surface leave it sliding sideways along each side of the outline, so that the body
seems to twist around its axis. Each point slides along the outline's own direction at that point.

Along a straight side that direction is constant. Around a round corner it turns, and it starts turning abruptly at the
*joint*, where the side ends and the corner begins. So the points just past the joint slide partly inward, and the
surface between the stations has a crease: a line along the body, at the joint, across which it turns abruptly. Both
stations are smooth there.

![the sliding direction around a slewed corner, and the corner between the stations as built and as corrected](img/oml_layout/slew_crease.svg)

On a 100 mm square with 10 mm corners, 100 mm long, the crease is 18.9° where one end has a slew of 10° and 26.6°
where both have 20°. With 3 mm corners it is 40.3°, with 30 mm corners 4.8°. It appears beside every kind of
neighbor. The same happens at any smooth point of a free-form section (`hermite_spline` or `bezier_spline`) where the
outline's curvature jumps: up to 5.5° and 18.0° with a slew of 15° on the two sections measured. Spiral corners and circles, whose
curvature does not jump, have no such crease, nor do bodies without slew. Today's nose and tail have no slew.

The slew was decided in OQ-DES-OML20 and built in IP-OML-60. Its crease was not noticed then.

**Alternatives**

1. **Accepted,** as now.
   *Benefits.* Nothing changes.
   *Drawbacks.* Every slewed rounded rectangle has eight creases, large enough to see and to disturb the flow. An inward
   offset for a printed wall meets them.
   *Prerequisites.* None.
2. **A movement along the normal, on the sharper side of the joint.** On the corner, a small movement straight out of the outline is
   added to the station's direction and curvature. It is zero at both ends of the corner, and its rate there cancels the abrupt
   turn. At a free-form section's joint it is added on whichever side is the more sharply curved, by the difference.
   *Benefits.* The crease is gone in all 29 slewed bodies measured. The straight sides do not move, so flat sides stay flat. Degree 7 around a
   corner, 9 where the sides' controls differ.
   *Drawbacks.* The corner moves by up to 0.70 mm on a 100 mm body, up to 1.6 mm on a free-form one. Its tightest bend between the stations rises, from a radius of
   10 mm to 3.9 mm at 10° on the body above, since the turn the crease made is now spread over the corner.
   *Prerequisites.* None.
3. **The slide directions blended across the corner.** Each side's one slide direction is carried onto the corner and changed
   gradually into the next side's, instead of following the outline.
   *Benefits.* The crease is gone, and the corner bends slightly less than in alternative 2 (a radius of 4.1 mm).
   *Drawbacks.* The corner moves twice as far, by up to 1.39 mm, and the degree is 9 everywhere. It needs a corner between two
   straight sides, so it does not serve a free-form section.
   *Prerequisites.* None.
4. **Refused.** A slew is refused on a section whose curvature jumps.
   *Benefits.* No such crease is built.
   *Drawbacks.* Only circles, spiral-cornered rectangles and some free-form sections could be slewed. OpenVSP has no such limit.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It removes the crease for every kind of section by one rule, and moves the surface least. It is the same
kind of correction as OQ-DES-OML76's alternative 3, which serves angles and curvature, and the two work together: ten bodies with
both, and with OQ-DES-OML94's and OQ-DES-OML98's corrections, have no crease and are valid solids.

**Evidence**

*2026-12-19.* Each alternative was built exactly, and its creases read from the patches' own derivatives. "Moved" is the
largest distance from the surface alternative 1 builds
([oml93_slew_creases.csv](../data/oml93_slew_creases.csv)):

| Body | Crease now | 2: moved, tightest radius | 3: moved, tightest radius |
| --- | --- | --- | --- |
| 100 mm square, 10 mm corners, slew 10° at one end | 18.9° | 0.44 mm, 3.9 mm | 0.91 mm, 4.1 mm |
| The same, 20° at both ends | 26.6° | 0.60 mm, 3.0 mm | 1.39 mm, 3.2 mm |
| The same, to an 80 mm circle | 21.4° | 0.42 mm, 3.6 mm | 0.86 mm, 3.9 mm |
| 30 mm corners, 10° at both ends | 4.8° | 0.34 mm, 22 mm | 0.59 mm, 23 mm |
| 3 mm corners, 10° at both ends | 40.3° | 0.26 mm, 0.61 mm | 0.73 mm, 0.62 mm |
| `hermite_spline` to itself, 15° at one end | 5.5° | 0.75 mm, no tighter | not possible |
| `bezier_spline` to itself, 15° at one end | 18.0° | 1.60 mm, gentler | not possible |

Alternatives 2 and 3 left at most 0.0001° in every body. Ten bodies with the recommended corrections of
this question, OQ-DES-OML76, OQ-DES-OML94 and OQ-DES-OML98 together were built in FreeCAD, each one valid closed solid
([oml93_corrections_together.csv](../data/oml93_corrections_together.csv)). Together they leave today's nose and tail exactly as they
are (0.000000 mm).

### OQ-DES-OML94 — Whether the crease beside a square corner is removed where the next station's sides lean — OPEN

**Problem**

A rounded rectangle's corner radius may be zero, a square corner. Where the next station along the body has a round
corner in the same place, the corner's surface starts from a point and opens out into the round corner. It is bounded
by two lines along the body, the *joints*, where it meets the sides.

At the round corner's end the corner and the side are in line, and nothing is creased. At the square end the sides
genuinely meet at an angle. In between, the surface should open out smoothly from the point. It does where the two stations'
sides are parallel. Where they are not, because one section is tapered sideways (*keystone*) or sheared (*skew*), the corner's surface
always leaves the joint in the round corner's direction, while the side's surface turns gradually from one station's direction to the
other's. The two disagree, so there is a crease along each joint. It is largest beside the square corner and fades to nothing at the round one.

![a square-cornered station and a leaning, round-cornered one, and a corner near the square end as built and as corrected](img/oml_layout/square_corner_crease.svg)

It measures 14.0° to a keystone of 0.4, 26.6° to 0.3, and 10.6° to a skew of 0.15. Beside a circle, a
spiral corner or a rounded rectangle with parallel sides there is none. Today's nose and tail have no square corners.

**Alternatives**

1. **Accepted,** as now.
   *Benefits.* Nothing changes.
   *Drawbacks.* Two creases at each such corner, up to 27°, that the definition does not ask for.
   *Prerequisites.* None.
2. **A polynomial correction of the corner.** The corner's surface is bent near each joint toward the side's direction, by an amount that
   changes along the body as a fixed polynomial.
   *Benefits.* The crease is gone.
   *Drawbacks.* It moves every such corner, by 0.45 to 0.81 mm, and by 0.41 mm even where the sides are parallel and
   there was no crease.
   *Prerequisites.* None.
3. **A rational correction of the corner.** As alternative 2, but the amount is the exact part of the side's direction that the corner lacks, which is a ratio
   of polynomials.
   *Benefits.* The crease is gone. Where the sides are parallel nothing moves (0.0000 mm). It moves less than alternative 2, 0.14 to 0.35 mm.
   The degree around the corner stays 3.
   *Drawbacks.* The corner's degree along the body rises from 5 to 10, or 15 where its two joints need different ratios. FreeCAD's
   limit is 25.
   *Prerequisites.* None.
4. **Refused.** A square corner beside a round one is refused where the sides are not parallel.
   *Benefits.* No such crease is built.
   *Drawbacks.* OpenVSP builds such bodies.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. It removes the crease, changes nothing where there was none, and moves the surface least.

**Evidence**

*2026-12-19.* A 100 mm × 80 mm rectangle with square corners, 60 mm from a 110 mm × 88 mm rounded one with 15 mm corners (100 mm × 80 mm and 10 mm
for the larger skew), with each correction built exactly ([oml94_square_corner_creases.csv](../data/oml94_square_corner_creases.csv)):

| The rounded station | Crease now | With alternative 3 | Moved by alternative 3 | Degree along the body |
| --- | --- | --- | --- | --- |
| Skew 0.15 and vertical skew 0.1 | 10.6° | 0.0001° | 0.14 mm | 15 |
| Skew 0.3 | 20.6° | 0.0002° | 0.18 mm | 10 |
| Keystone 0.4 | 14.0° | 0.0001° | 0.17 mm | 10 |
| Keystone 0.3 | 26.6° | 0.0001° | 0.35 mm | 10 |
| Parallel sides | 0° | 0° | 0.0000 mm | 5 |

The 0.0002° that remains is the precision of the measurement. Bodies with square corners, with one station mixing square and round
corners, and with angles and slews besides, were each built in FreeCAD as one valid closed solid (OQ-DES-OML93's evidence).

### OQ-DES-OML95 — How four different sides' controls are spread around a section without corners — OPEN

**Problem**

A station sets how the surface leaves it on each of four sides, right, bottom, left and top: an angle, a slew, a
strength and a curvature. Where the four differ, they have to change from one to the next
somewhere around the section. On a rounded rectangle they change across each corner. On a circle the change is spread
over each quarter turn (§3.3 item 7).

The other sections have neither straight sides nor corners in the same places: the free-form types (`polygon`, `hermite_spline`, `bezier_spline`), the
ellipse, the superellipse, the airfoils and the general fuselage section. No rule is decided for them. The free-form types are refused when their sides differ,
which includes every station that leaves its controls blank beside neighbors that differ from side to side; the rest are not built yet.

OpenVSP spreads the values by position around the section, so that a flat panel of a polygon, whose
angle then changes along it, is twisted.

![the angle around a pentagon by each rule](img/oml_layout/side_spread.svg)

**Alternatives**

1. **By position.** Between two sides' middles the value changes gradually with OpenVSP's parameter $t$, which counts quarters around
   the section.
   *Benefits.* The closest to OpenVSP, 0.43 to 0.94 mm on 100 mm bodies before any stations are added to the export. Works on every section.
   *Drawbacks.* A polygon's flat panels are twisted, by 14° across one panel in the case measured. Smooth sections get creases of 0.06° to
   0.36° where their curvature jumps.
   *Prerequisites.* None.
2. **By the direction the outline faces.** A point that faces straight right takes the right side's values, one that faces straight down the bottom's,
   and one in between a gradual mix by its outward direction. A straight stretch faces one way, so it has one value.
   *Benefits.* Flat panels stay flat (0.000° across a panel). No crease on smooth sections between like stations. On a circle it is exactly the decided rule, and on a
   rounded rectangle it agrees with the decided one that each straight side has one value.
   *Drawbacks.* Further from OpenVSP, 0.67 to 1.69 mm, so an export needs more added stations. Where a section turns sharply the change is abrupt: one body
   bent to a radius of 0.7 mm between its stations, against 13 mm by alternative 1. On an airfoil nearly all the change falls at the nose.
   *Prerequisites.* A polygon's panels then have different curvatures at a vertex, so OQ-DES-OML71.
3. **Refused.** The four sides must agree on such a section.
   *Benefits.* Nothing to decide.
   *Drawbacks.* OpenVSP allows it, and blank controls beside a tapering neighbor could not be built.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It is the rule the circle and the rounded rectangle already follow, and it keeps flat panels flat.
If closeness to OpenVSP or gentle bending matters more on sections that turn sharply, alternative 1 is the better choice.

**Evidence**

*2026-12-19.* A pentagon, a `hermite_spline` and a `bezier_spline`, 100 mm × 80 mm, with angles of 5.7°, −5.7°, 11.5° and 2.9° and
strengths of 0.9 to 1.2, each to a smaller copy of itself and to a rounded rectangle, 60 mm on
([oml95_side_spread.csv](../data/oml95_side_spread.csv)):

| Body | 1: crease, distance from OpenVSP | 2: crease, distance from OpenVSP |
| --- | --- | --- |
| Pentagon to itself | panels twist 14.4°, 0.52 mm | panels flat, 1.47 mm |
| `hermite_spline` to itself | 0.06°, 0.67 mm | 0.0000°, 1.54 mm |
| `bezier_spline` to itself | 0.33°, 0.43 mm | 0.0000°, 0.67 mm |
| `hermite_spline` to a rounded rectangle | 4.9°, 0.62 mm | 4.1°, 1.47 mm, radius 0.7 mm |
| `bezier_spline` to a rounded rectangle | 3.5°, 0.49 mm | 3.3°, 0.86 mm |

The creases to a rounded rectangle are those the decided layout in $t$ leaves there (§3.3). The degree around the body is at most 12 by either rule.

### OQ-DES-OML96 — How a round, edge or sharp cap is built where the body does not leave straight or the section is not mirrored — OPEN

**Problem**

A body's end can be closed by a *cap*: a round, edge or sharp surface that joins the top of the end section to its
bottom. A round or sharp cap is meant to continue the body without a crease. The construction decided in OQ-DES-OML23 takes the end section's control
points in pairs, one of the bottom and the mirrored one of the top, and joins each pair by a curve that starts along the body's direction
there. It was measured on sections mirrored top to bottom, on bodies that leave the end straight along the axis. Outside those it has three faults.

On the rounded rectangle measured:

- **Where the cap meets the body.** Each control point's curve follows the body's direction, but the points between
  them do not exactly, so a crease is left: up to 0.4° at an angle of 30°, and 2.3° at a slew of 20°.
- **Within the cap.** Control points on the two sides of a *joint*, where a side meets a corner, are treated separately, so the cap has a crease along
  each joint: 1.9° at an angle of 10°, 14.7° at 30°, and 26° at a slew of 20°, and 42° there with uneven corners.
- **On a section not mirrored top to bottom** (a keystone, a skew, uneven corners, most free-form sections, a cambered airfoil), no rule is set for pairing
  control points of different weight. Such a cap is refused.

![lines around a round cap, as decided and with handles that vary smoothly](img/oml_layout/cap_joints.svg)

Flat ends are not affected, nor are caps on mirrored sections whose body leaves straight. Today's nose and tail have flat ends.

**Alternatives**

1. **As decided, column by column, with the pair's weights multiplied together** so that unmirrored sections build.
   *Benefits.* The least change. The degree is low, 1 to 18, except on a circle whose four sides differ: 42, over FreeCAD's limit of 25.
   *Drawbacks.* All the creases above remain, and an unmirrored section has some of 0.4° to 1.7° even where the body leaves straight.
   *Prerequisites.* None.
2. **Handles that vary smoothly around the section.** At every point, not only at control points, the cap starts exactly along the body's
   direction, and the length of its *handle* (how far it follows that direction) is the distance across the section there times a factor that changes smoothly from
   joint to joint. The bottom and top halves are matched to each other as the loft matches two stations (§3.3 items 1 and 4).
   *Benefits.* No crease where the cap meets the body and none along its joints, 0.003° at most, in eight of the nine sections measured. A `bezier_spline` keeps 0.5° to 1.0° (below). One rule for mirrored and unmirrored
   sections. Where the body leaves straight and the section is mirrored, it is the decided cap to 0.000 mm.
   *Drawbacks.* Degree 2 to 19 around the body, against a limit of 25. Where the end is angled or slewed the cap moves, by up to 1.3 mm on a 100 mm body. The corrections do not apply to a spiral corner, whose outline has no jump in curvature to correct.
   *Prerequisites.* The body's own direction must not have creases at the joints: OQ-DES-OML93's correction for a
   slew, OQ-DES-OML76's for an angle. Without them the cap continues the body's creases.
3. **Refused** outside mirrored sections on bodies that leave straight.
   *Benefits.* No creased cap is built.
   *Drawbacks.* OpenVSP builds them all.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. A round cap is chosen for having no crease, and only this construction gives that on every kind of section but one, where it leaves 1° at most.
Its distance from OpenVSP's cap is about the same as alternative 1's.

**Evidence**

*2026-12-19.* Round and sharp caps on nine sections at angles of −10° and −30°, slews of 10° and 20°, and sides that differ, with the body's corrections of OQ-DES-OML76 and OQ-DES-OML93 in alternative 2
([oml96_cap_construction.csv](../data/oml96_cap_construction.csv)). Round caps on a 100 mm × 80 mm end:

| End section, and how the body leaves | 1: crease at the rim, along joints; OpenVSP | 2: crease at the rim, along joints; OpenVSP |
| --- | --- | --- |
| Rounded rectangle, straight | 0°, 0°; 0.01 mm | 0°, 0°; 0.01 mm |
| The same, −10° | 0.22°, 1.9°; 0.72 mm | 0°, 0.000°; 0.72 mm |
| The same, slew 10° | 1.16°, 13.9°; 1.31 mm | 0°, 0.000°; 1.77 mm |
| Keystone 0.4, straight | 0°, 0.5°; 0.15 mm | 0°, 0.000°; 0.15 mm |
| Skew, straight | 0°, 1.7°; 0.73 mm | 0°, 0.000°; 0.77 mm |
| 80 mm circle, slew 10° | 0.77°, 1.2°; 0.67 mm | 0°, 0.000°; 0.67 mm |

On a `hermite_spline` the joints have 0.001° at most with alternative 2, against up to 2.9° with alternative 1. On the `bezier_spline` measured they keep 0.5° to 1.0°,
against up to 25°: its two halves' points do not correspond, as between two free-form stations (§3.3). On a `polygon` the only creases are its own vertices.
Round, sharp and edge caps on five sections, 57 bodies in all, were built in FreeCAD, each one valid closed solid.

### OQ-DES-OML97 — How a spiral corner is laid out beside a free-form station — OPEN

**Problem**

Next to a free-form station (`polygon`, `hermite_spline` or `bezier_spline`) the loft joins the points of two stations that have the same value of
OpenVSP's section parameter $t$, which counts quarters of a turn around the section (OQ-DES-OML34). Each section type needs a rule that gives
each of its points a $t$. A rounded rectangle and a circle take OpenVSP's own. The spiral-transition rounded rectangle (§3.6), whose corners ease into and out
of their arcs, is this project's own type, which OpenVSP does not have. It has no rule, so a spiral station
next to a free-form one is refused. So is one next to a `wedge` airfoil, whose corners carry a $t$ too.

A wrong rule joins points that do not correspond, which twists the span slightly and leaves creases at its joints.

**Alternatives**

1. **By length.** Within each quarter $t$ runs evenly with the distance along the outline.
   *Benefits.* The smaller creases, 0.22° to 0.24° on smooth neighbors. It is the $t$ the export already writes for a spiral section, so the two programs join the same points, within 0.012 mm
   where no angle is set.
   *Drawbacks.* Beside a rounded rectangle drawn as a spline, corners of different size are not joined exactly end to end.
   *Prerequisites.* None.
2. **As a rounded rectangle.** The straight sides take the share of $t$ that OpenVSP gives a rounded rectangle's, and the corner the rest, by its
   turn.
   *Benefits.* Matches how the neighboring rounded rectangles are laid out.
   *Drawbacks.* Creases of 0.9° to 4.3°, and 0.23 to 0.78 mm from OpenVSP's surface of the exported file.
   *Prerequisites.* The export's labels changed to match, or stations added to it.
3. **Refused,** as now.
   *Benefits.* Nothing to build.
   *Drawbacks.* A spiral station cannot stand next to a free-form one.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. Its creases are smaller in every case, and it agrees with the file the export writes.

**Evidence**

*2026-12-19.* A 100 mm × 80 mm spiral section (arc radius 15 mm, transitions 17 mm) 60 mm from each neighbor, leaving straight
([oml97_spiral_labels.csv](../data/oml97_spiral_labels.csv)):

| Neighbor | 1, by length: crease, OpenVSP | 2, as a rounded rectangle: crease, OpenVSP |
| --- | --- | --- |
| Rounded rectangle drawn as a `bezier_spline` | 0.22°, 0.012 mm | 0.88°, 0.232 mm |
| `hermite_spline` | 0.24°, 0.012 mm | 4.32°, 0.783 mm |
| Square `polygon` | vertices only, 0.005 mm | vertices only, 0.667 mm |

Both have degree 9 around the body. By length, beside a `polygon`, a `hermite_spline` and a `bezier_spline`, each body is one valid closed solid in FreeCAD.

### OQ-DES-OML98 — Whether the crease behind a tip whose opposite sides differ is removed — OPEN

**Problem**

A body can close to a point, a *tip*. The tip sets how the surface leaves it on each of four sides: an angle and a
strength, say steeper on top than at the bottom. The surface in between is given by an ellipse-like rule built from the
two sides bounding each quarter (§3.3 item 10). Where the top and the bottom differ, the rule changes from the one to the other at the right and left
sides' middles. The surface's direction there is the same from both quarters, but how fast it changes is not.

Where the next station's outline crosses those middles squarely, as an upright rounded rectangle or a circle does, this makes no crease. Where it does not,
because the station is sheared (*skew*), tapered (*keystone*) or turned about the axis (*rolled*), a crease runs along the body from the tip: 0.6° to 0.7° to a skewed or keystoned
station, 0.8° to 1.6° where the station is rolled by 15°, and up to 3.6° at 45°. Tips whose opposite sides agree have none. Today's nose and tail do not close to a point.

**Alternatives**

1. **Accepted,** as now.
   *Benefits.* Nothing changes, and the creases are small.
   *Drawbacks.* A crease the definition does not ask for, on an off-center nose next to a leaning or rolled station.
   *Prerequisites.* None.
2. **The opposite sides' values blended.** At a side's middle the rule uses the mean of the two opposite sides' rates, and reaches each side's own value
   at that side.
   *Benefits.* No crease in any case measured. Each side leaves the tip exactly as set. Where opposite sides agree nothing changes.
   *Drawbacks.* Every tip whose opposite sides differ moves, by 0.47 to 0.53 mm on an 80 mm body if pointed and 0.13 to 0.17 mm if blunt, whether or not it had a
   crease. The degree around the body rises from 15 to 21.
   *Prerequisites.* None.
3. **Refused** beside a station whose outline does not cross the middles squarely.
   *Benefits.* No such crease is built.
   *Drawbacks.* OpenVSP allows it.
   *Prerequisites.* None.

**Recommendation**

Alternative 2. It removes the crease and still gives each side the value set. The creases are small enough that alternative 1 is also
reasonable if a degree of 21 is unwelcome.

**Evidence**

*2026-12-19.* A pointed and a blunt tip, each with four sides of which two opposite ones differ, 60 mm ahead of five sections at rolls of 0°, 15° and 45°
([oml98_tip_sides.csv](../data/oml98_tip_sides.csv)). Creases of the pointed tip:

| Next station | Upright: now | Rolled 15°: now | Rolled 45°: now | With alternative 2 |
| --- | --- | --- | --- | --- |
| Rounded rectangle | 0° | 0.80° | 2.72° | 0.0° |
| 80 mm circle | 0° | 1.03° | 3.27° | 0.0° |
| Skewed | 0.57° | 0.25° | 2.18° | 0.0° |
| Keystone 0.4 | 0.75° | 1.56° | 3.58° | 0.0° |

A pointed tip with differing sides ahead of a keystone at an angle of −10° was built in FreeCAD with alternative 2, one valid closed solid.

### OQ-DES-OML99 — What the check requires of direction beside a corner that narrows to a square one — OPEN

**Problem**

The equivalence check compares the FreeCAD solid with the body OpenVSP builds from the exported file. At points all over both
surfaces it measures two things: how far the other surface is, which may be at most 0.1 % of the body's size (0.1 mm on a 100 mm body), and the angle
between the two surfaces' directions there, which may be at most 3°. The export adds stations to the file until both hold.

A rounded rectangle may have square corners at one station and round ones at the next. Between the two the corner's radius grows from nothing. Just
past the square end it is smaller than 0.1 mm, and the surface turns through 90° within that distance. Two surfaces that lie 0.01 mm apart then face up to
90° apart at their nearest points, because one point is on the corner and the other is already past it.

More stations do not help, since the radius passes through zero however many there are. With 12 stations added the surfaces are within 0.012 mm,
an eighth of what is allowed, and the check still reads 89°. So the export of every body that joins a square corner to a round one fails the
direction check, whatever its stations. Bodies whose corners are round at every station, or square at every station, are not affected. Today's nose and tail are
not.

The check already makes one allowance of this kind. Where the solid has a crease, a sharp edge, within 0.1 mm of a point, the angle is taken to
the nearer of the directions on its two sides. A corner with a radius of 0.01 mm is not a crease, so the allowance does not cover it.

**Alternatives**

1. **As now.** The direction is judged everywhere, and such a body fails.
   *Benefits.* Nothing changes.
   *Drawbacks.* A body that agrees as closely as any other is reported as not equivalent, and the export adds stations up to its limit without
   effect. It is refused for a reason the designer cannot act on.
   *Prerequisites.* None.
2. **Direction is not judged where the corner's radius is small.** The radius below which it is skipped is set as a multiple of the distance tolerance.
   *Benefits.* Simple to state. The distance is still judged there.
   *Drawbacks.* With 6 stations the multiple has to be about 4, a radius of 0.4 mm on a 100 mm body, to leave the rest within 3°. A corner that a designer
   has given such a radius all along the body is then never judged on direction, and neither is a real error there.
   *Prerequisites.* The check has to find the radius of the solid's surface at each point.
3. **The angle is to any direction the other surface takes within the distance tolerance.** At each point the check looks at the other surface as far as
   0.1 % of the body's size around, and takes the closest direction it finds there. This is the present allowance for a crease, with
   a narrow corner counted as one.
   *Benefits.* One rule for creases and narrow corners, with no new tolerance. On a surface that is flat or gently curved it changes nothing that matters: a radius of
   10 mm turns 0.6° in 0.1 mm. It holds with 6 stations.
   *Drawbacks.* It is slower, since every point over the limit needs a search around it. It is more lenient on small round corners: at a radius of 2 mm a true difference
   of 5.8° would read 3°.
   *Prerequisites.* Both ways have to be searched, the solid's surface through FreeCAD's faces and OpenVSP's through its own parameters.
4. **Direction is not judged on a corner's surface in a span where it narrows to nothing.**
   *Benefits.* The simplest to build.
   *Drawbacks.* The whole length of that corner goes unjudged, not only the part beside its square end.
   *Prerequisites.* None.

**Recommendation**

Alternative 3. It asks of a narrow corner what the check already asks of a sharp one, needs no new number, and leaves every other surface judged as it is.

**Evidence**

*2026-12-19.* The equivalence check itself, with FreeCAD's solid, on a 100 mm × 80 mm section with square corners joined to one of the same size with 12 mm corners,
50 mm on, with an angle of 0.12 rad at both ends. Largest between the stations:

| Stations added | Distance | Angle |
| --- | --- | --- |
| 4 | 0.107 mm | 89.2° |
| 6 | 0.056 mm | 89.3° |
| 8 | 0.031 mm | 89.2° |
| 12 | 0.012 mm | 89.2° |
| 16 | 0.006 mm | 89.2° |

*2026-12-19.* Points on the corners' surfaces alone, at set places along a 50 mm span from square corners to corners of 12 mm, projected onto
OpenVSP's surface ([oml99_narrowing_corner.csv](../data/oml99_narrowing_corner.csv)). The last column of each pair is alternative 3: the least angle
to OpenVSP's surface within 0.1 mm of the point, looked for around the body. The body leaves both stations straight.

| Radius there | 6 stations: distance | nearest point | alternative 3 | 12 stations: distance | nearest point | alternative 3 |
| --- | --- | --- | --- | --- | --- | --- |
| under 0.0001 mm | 0.008 mm | 81.67° | 2.88° | 0.003 mm | 81.67° | 0.94° |
| 0.0009 mm | 0.026 mm | 81.67° | 1.71° | 0.006 mm | 81.67° | 0.27° |
| 0.014 mm | 0.037 mm | 63.81° | 0.1° | 0.008 mm | 44.99° | 0.39° |
| 0.054 mm | 0.040 mm | 44.97° | 0.82° | 0.001 mm | 1.33° | 0.27° |
| 0.17 mm | 0.018 mm | 7.17° | 1.05° | 0.003 mm | 1.18° | 0.1° |
| 0.38 mm | 0.012 mm | 2.02° | 0.56° | 0.001 mm | 0.08° | 0.04° |
| 1.2 mm | 0.010 mm | 0.5° | 0.38° | 0.001 mm | 0.1° | 0.02° |

With the body leaving at 0.12 rad the figures are of the same order, and alternative 3 reads at most 1.61°. With 24 stations the nearest point still reads
45° where the radius is 0.0009 mm.

### OQ-DES-OML100 — How a side the corners use up at one station is lofted to one with a straight part — OPEN

**Problem**

A rounded rectangle has four corners and four sides, and the loft gives each corner and each half of a side its own surface along
the body. The two meet at a line along the body, a *joint*. A corner radius may be as large as half the section's height. The two corners on
that side then meet, and nothing is left of the straight side between them: a capsule-shaped section, which is a common one for a fuselage.

Beside a circle, a free-form section or another section without that side, this is built: the side has no length at either station and
gets no surface. Beside a section that has a straight part there, the side's surface starts from a point and opens out. No rule is
decided for that. Along a joint the loft matches how fast the two surfaces' own parameters run, so that they join without a crease, and a
side without length has no speed to match.

![a capsule-shaped station and one with straight, leaning sides, and the side opening out between them](img/oml_layout/side_opening.svg)

A side that is very short but not absent has the same trouble. Its speed must be raised so much to match the corner's that its surface exceeds FreeCAD's degree limit of 25:
beside a rounded rectangle when its straight part is less than about 2 % of the height, and beside a section with square corners, less than about 5 %. Both
cases are refused. Today's nose and tail have neither.

**Alternatives**

1. **Refused,** as now, naming the span and the side.
   *Benefits.* Nothing changes.
   *Drawbacks.* A capsule-shaped section cannot be joined to an ordinary rounded rectangle, which OpenVSP allows. A designer has to use a
   radius a few percent smaller.
   *Prerequisites.* None.
2. **The side keeps its own speed.** A side that has no length at a station, or too little for the degree limit, is not matched there, as a half side beside a square corner
   is not.
   *Benefits.* Every such span builds, at degree 5 or 6 around the body. Where the two stations' sides are parallel there is no crease.
   *Drawbacks.* Where they lean differently, by a keystone or a skew, a crease runs along each joint, largest near the capsule: 14.5° to a keystone
   of 0.4, 28° to 0.3, 11° to a skew of 0.15. This is the crease OQ-DES-OML94 asks about, with the side and the corner exchanged.
   *Prerequisites.* None.
3. **As alternative 2, with the side corrected.** The side's surface is bent near each joint into the corner's direction. With $h$ the loft's
   blend from one station to the next, 0 to 1, the bend is $h(1 - h)$ times the difference between the two stations' directions at the joint where the body leaves both
   straight, and follows from the same condition otherwise.
   *Benefits.* No crease. The bend is a polynomial and vanishes at both stations, so both keep their sections exactly. Where the sides are parallel nothing moves.
   *Drawbacks.* The surface moves where the sides lean, by 0.11 to 0.35 mm on a 100 mm body. A straight side's sections are slightly curved between the stations. The
   degree along the body rises from 5 to 10, or more where the corner's derivatives are rational.
   *Prerequisites.* None. OQ-DES-OML93 asks about the further crease a slew leaves.

**Recommendation**

Alternative 3. It builds every such span, changes nothing where the sides are parallel, and gives the same kind of answer as the one recommended in OQ-DES-OML94. The two
questions are best decided alike: if creases at square corners are accepted there, alternative 2 is the consistent choice here.

**Evidence**

*2026-12-19.* A 100 mm × 80 mm section with 40 mm corners, 60 mm from an 80 mm × 64 mm one with 12 mm corners
([oml100_side_opening.csv](../data/oml100_side_opening.csv)), the body leaving both straight:

| The next station | Crease, alternative 2 | Crease, alternative 3 | Moved by alternative 3 |
| --- | --- | --- | --- |
| Parallel sides | 0° | 0° | 0.000 mm |
| Keystone 0.4 | 14.5° | 0° | 0.146 mm |
| Keystone 0.3 | 28.4° | 0° | 0.336 mm |
| Skew 0.15 and vertical skew 0.1 | 10.7° | 0° | 0.109 mm |
| Skew 0.3 | 22.7° | 0° | 0.279 mm |
| Square corners | 0° | not needed | 0.000 mm |

An angle of −7° changes these by at most 0.5°. A slew of 7° adds up to 2.5°, and leaves 4.5° with parallel sides, which is the crease of OQ-DES-OML93.
With a straight part of 5 %, 2 % and 1 % of the height, left unmatched as in alternative 2, the degree is 5 in place of 9, 19 and over the limit; the
crease is 0° with parallel sides and 7.8° to 11.7° to a keystone of 0.4.

The spans of alternative 2 were built in FreeCAD: from the capsule-shaped section to an ordinary rounded rectangle, a keystone and one with square
corners, each leaving straight, at an angle, with a slew and with the controls left blank. All 12 are one valid closed solid. Alternative 3 was not
built in FreeCAD. Its patches are of the same kind as alternative 2's, with a higher degree along the body.

### OQ-DES-OML101 — How a Cobra is built where its section exponent passes from 2 to above it — OPEN

**Problem**

Every section of OpenVSP's Cobra is a superellipse, whose exponent sets how square it is: at 2 it is an ellipse, and above 2 its top and sides grow
flatter. The exponent may change along the body, from the nose's value to the aft end's. FreeCAD builds the body as one smooth surface along its length, fitted to the
formula within 0.002 % of the body's size.

At an exponent of exactly 2 the section's curvature at its top, and at its other three axis points, is an ellipse's. Just above 2 it is zero there: that is a defining
feature of the superellipse, and is kept (§3.5, decided in OQ-DES-OML70). So at the station where the exponent leaves 2 the curvature at those four points steps from the ellipse's to zero,
within a width of at most 0.01 of the half-width. One surface that is continuous in curvature cannot hold both. Panel A of the figure shows the curvature beside the top for exponents of 2, 2.01 and 2.1.

![curvature beside the axis for exponents at and above 2, the top of the section at and just above an exponent of 1, and the two ways to join the surfaces at the station](img/oml_approximated/kind_change.svg)

Every Cobra is affected whose exponent is 2 or less at one end and above 2 at the other, above or below: a round nose that becomes a squarish body is a
common one. They are refused until this is decided. A Cobra whose exponent stays above 2, or at 2 or below, is built. The sections on
either side of the station stay as decided in both alternatives: an ellipse at 2, and zero curvature on the axes above it.

**Alternatives**

1. **Two surfaces joined along one edge.** The body is split at the station. Each side is fitted on its own, and the two meet along an edge whose tolerance covers the small
   distance between them.
   *Benefits.* One face more for each quarter of the body, and each meets every limit of §3.5. All four blends measured are one valid closed solid that can be cut and meshed.
   *Drawbacks.* The two sides differ beside the four axis points by up to $3.4 \times 10^{-7}$ of the half-width, a sixtieth of the distance the design allows. FreeCAD's edge there
   has a tolerance of 0.001 to 0.007 mm on a body 1.2 m wide, in place of 0.0000001 mm.
   *Prerequisites.* None.
2. **Strips that close to a point.** The stretch beside each axis point where the curvature falls to zero becomes a face of its own, a strip that narrows
   to a point at the station. The surfaces on either side then meet exactly.
   *Benefits.* No step at the station; the edges agree within 0.00002 mm.
   *Drawbacks.* The body has 17 faces in place of 9, eight of them strips at most 0.6 to 1.0 mm wide on a body 0.6 m wide at its aft end, which an offset or a Boolean operation is most likely to
   fail on. Beside its point a strip's curvature is wrong by nearly all of the largest, however many pieces it is given, since the strip
   has no width there to hold it.
   *Prerequisites.* §3.5's curvature limit would have to be lifted beside each point.

**Recommendation**

Alternative 1. The step it leaves is far below the distance the design allows everywhere, its faces are ordinary ones that meet every limit, and
the strips of alternative 2 are the kind of sliver that later modeling fails on.

**Evidence**

*2026-12-19.* Each alternative was fitted, and then built in FreeCAD, on a Cobra 4 m long and 1.2 m wide, and on OpenVSP's default Cobra for the blend to 3
([oml101_kind_change.csv](../data/oml101_kind_change.csv)):

| Exponent | Alternative | Faces | Distance over size (limit $2 \times 10^{-5}$) | Curvature miss (limit 1 %) | Edge tolerance | Solid |
| --- | --- | --- | --- | --- | --- | --- |
| 2 to 2.5 | 1 | 9 | $1.8 \times 10^{-5}$ | 0.9 % | 0.0013 mm | valid, closed |
| 2 to 3 | 1 | 9 | $1.8 \times 10^{-5}$ | 0.8 % | 0.001 mm | valid, closed |
| 2 to 4 | 1 | 9 | $1.7 \times 10^{-5}$ | 0.9 % | 0.001 mm | valid, closed |
| 1.5 to 3 | 1 | 9 | $1.9 \times 10^{-5}$ | 0.9 % | 0.0069 mm | valid, closed |
| 2 to 2.5 | 2 | 17 | $1.7 \times 10^{-5}$ | 0.1 %, and 99 % in the strips | 0.00002 mm | valid, closed |
| 2 to 4 | 2 | 17 | $1.7 \times 10^{-5}$ | 0.2 %, and 97 % in the strips | 0.00002 mm | valid, closed |

FreeCAD's sewing does not close alternative 1's edge by a larger sewing tolerance alone; the faces' own tolerance has to be raised to the step first. Every
solid was cut in half and meshed. Offsets were not measured for either. A blend from above 2 that reaches exactly 2 at the aft
end, where there is no surface beyond, was not measured.

### OQ-DES-OML102 — How a Cobra is built where its section exponent leaves 1 — OPEN

**Problem**

Every section of OpenVSP's Cobra is a superellipse, and its exponent may change along the body, from the nose's value to the aft end's. At an exponent of exactly 1 the section is four straight
lines that meet at a corner on each axis, and the corner is kept (§3.5). Just above 1 the sides are still nearly straight, but the formula's
curvature at each corner is infinite, which no polynomial surface can hold. There the section is rounded over a short *cap*, the longest that
stays within half of the distance the design allows, as decided in OQ-DES-OML70.

So where the exponent leaves 1 the section steps from a sharp corner to one rounded over $5 \times 10^{-5}$ of the half-width to either side: 0.03 mm on a body 1.2 m
wide. The corner's top is then $2 \times 10^{-5}$ of the half-width lower, 0.012 mm. One smooth surface cannot change from one to the other. Panel B of the figure in OQ-DES-OML101 shows the two.

Every Cobra is affected whose exponent is 1 at one end and more at the other, above or below. They are refused until this is decided. A Cobra whose exponent is 1 throughout, or above 1
throughout, is built. In both alternatives the section at 1 keeps its sharp corners. A blend from 1 to above 2 passes 2 as well, where
OQ-DES-OML101 decides.

**Alternatives**

1. **Two surfaces joined along one edge.** The body is split at the station where the exponent leaves 1. The rounded corners start there at their full size,
   and the edge's tolerance covers the distance between the two sides.
   *Benefits.* One face more for each quarter of the body, each meeting every limit of §3.5. Both blends measured are one valid closed solid that can be cut and meshed.
   *Drawbacks.* The two sides differ at the corners by up to $2 \times 10^{-5}$ of the half-width, which is within the distance the design allows but sixty times the step of
   OQ-DES-OML101. FreeCAD's edge there has a tolerance of 0.0085 mm on a body 1.2 m wide.
   *Prerequisites.* None.
2. **Rounding that grows from nothing.** The caps become strips of their own that narrow to a point at the station, so that the corner opens into a
   rounding gradually.
   *Benefits.* No step at the station; the edges agree within 0.0000001 mm.
   *Drawbacks.* The caps are shorter than decided beside the station, with a curvature that grows without limit toward it. No number of pieces holds the curvature beside
   them: the surfaces miss it by up to 160 times the formula's own, and the strips by up to 3,300 times. The distance misses its limit as well, at $3.2 \times 10^{-5}$ of the size with the pieces
   measured. The body has 17 faces in place of 9, eight of them strips up to about 1 mm wide.
   *Prerequisites.* §3.5's limits would have to be lifted over a stretch behind the station.

**Recommendation**

Alternative 1, as recommended for OQ-DES-OML101, and for the same reasons. The step is larger here, but it is the distance by which
the decided caps already round every corner of an exponent just above 1.

**Evidence**

*2026-12-19.* Each alternative was fitted, and then built in FreeCAD, on a Cobra 4 m long and 1.2 m wide
([oml101_kind_change.csv](../data/oml101_kind_change.csv)):

| Exponent | Alternative | Faces | Distance over size (limit $2 \times 10^{-5}$) | Curvature miss (limit 1 %) | Edge tolerance | Solid |
| --- | --- | --- | --- | --- | --- | --- |
| 1 to 1.5 | 1 | 9 | $1.9 \times 10^{-5}$ | 0.7 % | 0.0085 mm | valid, closed |
| 1 to 2 | 1 | 9 | $1.9 \times 10^{-5}$ | 0.7 % | 0.0085 mm | valid, closed |
| 1 to 1.5 | 2 | 17 | $3.2 \times 10^{-5}$ | 160 times, and 3,300 times in the strips | 0.0000001 mm | valid, closed |

Halving alternative 2's pieces along the body, from 54 to 216, changed neither of its curvature misses. A blend that reaches exactly 1 at the aft end, where
there is no surface beyond, was not measured.

### OQ-DES-OML103 — How a section is lofted where an inward angle is more than its tightest curve has room for — OPEN

**Problem**

At a loft's station the designer may set the angle at which the surface leaves, and an inward angle narrows the body. The loft moves each point of the section
inward along its own normal, so that the surface leaves at exactly the angle set. Where the section curves tightly, its normals converge at the center of
its curvature. Once the points have moved farther than the radius there, they have passed one another: the outline runs backward for a short way, and the surface folds over itself, as in the
first panel below.

![a corner of 0.5 mm radius with an angle of 20 degrees inward: folded as the angle is set, eased, moved in one direction, and turned evenly as OpenVSP does](img/oml_layout/inward_fold.svg)

On bodies 100 mm wide and 50 mm long at a strength of 1, the surface folds at 2° for a superellipse of exponent 1.05 or 1.2 and a NACA 0012, whose blunt
trailing edge has two corners; at 5° for an ellipse 100 mm by 10 mm; at 10° for a superellipse of exponent 1.5 and a rounded rectangle with 0.5 mm corners; and at 20° with 2 mm corners, for an ellipse 100 mm by 20 mm and for
a NACA 2412. The outline runs backward over 0.1 to 18 mm. The farther the points move, the larger it is: they move in proportion to the span's length, the strength and the sine of the angle. No body of today's folds, and neither
does an outward angle on a section without hollows.

A pointed tip folds too, where its sides leave at slews and angles so different that their directions pass one another: one with slews of 4° to 15°, one of them the other way, and angles from −5° to 10° did, over the fifth of the span next to
the tip. FreeCAD called it valid, and cutting off its front returned nothing.

A folded solid is dangerous because FreeCAD calls it valid. Of eight such solids, each cut by seven boxes, six gave 2 to 7 wrong cuts with no message, one stopped FreeCAD altogether, and one came out
right. The same four bodies without the angle came out right every time. The loft therefore refuses a body that folds, naming the two stations, until this is decided.
OpenVSP does not fold on any of them.

It is different at a true corner, whose radius is zero. There the two sides share one direction (§3.3, decided in OQ-DES-OML59), so a rounded
rectangle with square corners leaves at any angle where one with corners of 0.5 mm does not.

**Alternatives**

1. **The inward part eased where the section is tight.** Each point still moves along its normal, by no more than its radius leaves room for, and the reduction fades out along the outline on both sides.
   *Benefits.* Nothing folds: none of the 24 folding bodies tried did. One rule for every section.
   *Drawbacks.* The angle set is lost where the section is tightest, by 5° to all of it, over 1.5 % to 35 % of the outline. On a rounded rectangle the corners are left standing out as ears,
   which neither a larger radius nor a square corner has.
   *Prerequisites.* The fitted form of the eased part, within FreeCAD's degree limit. It is of the same kind as the normal's own fit (§3.3, item 13), and has not been built.
2. **One direction over the tight stretch.** All of the stretch moves in the one direction that gives both its ends the angle set, as the two sides of a true corner do, and the part added to do that fades out beyond its ends.
   *Benefits.* The rule for a true corner, reached without a step as the radius goes to zero. On rounded rectangles nothing folds, the sides keep the angle set, and the corner keeps its shape.
   *Drawbacks.* The middle of the stretch leaves at up to 16° more than the angle set. On the thin tips of ellipses and airfoils, where the normal turns by more than 90°, it moves up to 2.4 times as fast. In
   the trial 14 of the 24 bodies still folded, none of them a rounded rectangle: beside the stretch on the other sections, and at an airfoil's blunt trailing edge.
   *Prerequisites.* Where a tight stretch starts and ends, for a section whose curvature changes gradually.
3. **The direction turned evenly, as OpenVSP does,** on a side that would fold. The direction turns in proportion to OpenVSP's section parameter $t$, from one side's middle to the next, instead of following the normal.
   *Benefits.* Nothing folds, and the body is OpenVSP's, so it exports without added stations.
   *Drawbacks.* The angle set holds only at the sides' middles. Between them it is off by up to 0.6° to 21°, on flat sides as well as at the corners. Two bodies either side of the limit differ all the way around.
   *Prerequisites.* None.
4. **Alternative 2 where it does not fold, and alternative 1 elsewhere.** The result decides, not the kind of section.
   *Benefits.* Rounded corners keep their shape and their sides' angle, and nothing folds.
   *Drawbacks.* Two rules to build, and a section whose shape is changed a little at a time steps from one to the other.
   *Prerequisites.* Those of both.
5. **Refused,** as now, naming the stations.
   *Benefits.* Nothing to build, and no angle other than the one set.
   *Drawbacks.* A thin ellipse, a NACA 0012 or a small corner cannot narrow at an ordinary angle, as they can in OpenVSP.
   *Prerequisites.* None.

**Recommendation**

Alternative 4. Rounded rectangles are this project's usual section, and alternative 2 alone treats their corners as a square corner is already treated. Alternative 1 is the only one that keeps the angle set
everywhere else on the sections alternative 2 leaves folded.

**Evidence**

*2026-12-20.* Nine sections were each given inward angles of 5°, 10°, 20° and 30° in front of a 100 mm by 60 mm rounded rectangle, and 28 of the 36 bodies folded
([oml103_folds.csv](../data/oml103_folds.csv)). Alternatives 1 and 2 were tried on the rates at which the stations' points move, in the plane of the section, not as FreeCAD surfaces. That trial leaves out the loft's weights, and
it does not see the fold on four bodies that only just fold, so it covers 24. Alternative 3 is OpenVSP 3.50.5's own surface of each body. At 20°:

| Section | Outline run backward, as set | Alternative 1: most angle lost, and outline changed | Alternative 2: outline run backward, and most angle added | Alternative 3: angle off by up to |
| --- | --- | --- | --- | --- |
| Superellipse, exponent 1.05 | 12.5 mm | 20°, 19 % | 3.1 mm, 10° | 7° |
| Superellipse, exponent 1.5 | 0.6 mm | 15°, 7 % | none, 0.2° | 2° |
| Ellipse, 100 mm by 10 mm | 5.8 mm | 16°, 10 % | 0.4 mm, 17° | 8° |
| Rounded rectangle, 0.5 mm corners | 4.9 mm | 12°, 10 % | none, 7° | 5° |
| NACA 0012 | 5.3 mm | 26°, 10 % | 4.6 mm, 8° | 14° |

*2026-12-20.* Four of the sections, at 0°, 10° and 20°, were built in FreeCAD 1.1.3 and cut by seven boxes ([oml103_folded_cuts.csv](../data/oml103_folded_cuts.csv)). `isValid` passed all twelve. FreeCAD's fuller check, `check(True)`,
reported a surface crossing itself on each of the eight that fold and on none of the other four. The alternatives have not been tried on the slewed tip, where the directions and not a radius are the cause.

## Test Strategy

### Unit Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_import_definition_round_trips` | A `.vsp3` read to a definition and written back | Every station, cross-section parameter and loft control read back equal |
| `test_oml_import_components_as_segments` | A definition of a duct with its XZ copy and a body placed 0.08 m behind it, exported and imported by its two components' names | Two components of the segments' names; imported as two segments equal to the definition, and the file written reads back equal |
| `test_oml_placement_rotation_order_is_openvsp` | Quarter turns about z, about y, and about x then y | The x axis goes to +y, to −z, and to +y: z first, then y, then x of the fixed axes, as OpenVSP |
| `test_oml_placement_composes_up_the_parents` | Three segments, each the child of the one before, each moved and turned | A point of the last's frame lands where placing it by each in turn puts it, within 10⁻¹⁵ m |
| `test_oml_placement_of_unplaced_segment_is_identity` | A segment with no location, rotation or parent | The identity |
| `test_oml_definition_placement_read_and_round_trips` | Two segments, the second moved, turned and the child of the first | Read as written, the first at its defaults; written back once each and read back equal |
| `test_oml_definition_bad_placement_refused` | A location of two numbers, a rotation with a string, a segment its own parent, a parent not in the definition | Each refused, naming the segment and the key |
| `test_oml_definition_parent_loop_refused` | Two segments each the other's parent | Refused, naming the chain `nose -> duct -> nose` |
| `test_oml_definition_pod_reads_and_round_trips` | A pod 0.4 m long of fineness 5, placed in the nose's frame, 13 points around and 25 along | Read as a pod with no stations and those values; written back to an equal definition |
| `test_oml_definition_pod_refused` | The pod with stations too; with neither stations nor a kind; with `round`; 11 or 1 points around; no points along; fineness 0.5; length 0; an unknown key | Each refused, naming the segment and the field |
| `test_oml_definition_loft_refuses_points_along_whole_body` | A loft whose tessellation holds `points_along` | Refused, naming `tessellation.points_along` |
| `test_oml_naca6_matches_published_ordinates` | Every published thickness of the eight NACA 6-series families | Within 1.1 × 10⁻³ of the thickness of every published ordinate |
| `test_oml_naca6_twelve_percent_matches_report_824` | The NACA 63-, 64- and 65-012 | Within 7 × 10⁻⁵ of the chord of Report 824's ordinates |
| `test_oml_naca6_form_is_as_thick_as_asked` | The 65A- family at 3, 12, 13.7 and 24 % thickness | Exactly that thickness, from a leading edge at 0 to a trailing edge at 1 |
| `test_oml_naca6_functions_are_conjugate`, `test_oml_naca6_blunt_trailing_edge_radius` | The 66- family's mapping; the 64A012's trailing edge | Its two functions conjugate; the published radius |
| `test_oml_naca6_modified_mean_line_is_published_table` | The 6A-series' mean line at the 24 published stations | The published heights to their last digit, the slopes within 1.5 × 10⁻⁵ |
| `test_oml_naca6_six_a_sides_straight_to_a_round_end` | Every published thickness of the 63A-, 64A- and 65A- families, behind 0.85 of the chord | Within 5 × 10⁻⁵ of the published straight sides; the end a circle, its radius within 10 % of the published one at 12 %; no step in slope above 10⁻³ |
| `test_oml_airfoil_six_series_is_its_points_joined` | A 6-series section as a spline, a fairing and a CST fit, the first two cambered | The spline passes through its computed points and the fairing within its distance of them; all three hold the two ends, and read back from the file equal |
| `test_oml_airfoil_six_series_comes_back_with_openvsps_curve` | A cambered 6-series section drawn by a spline, exported and imported | The same parameters, with OpenVSP's curve |
| `test_oml_airfoil_six_a_cambered_refused_when_built` | A 65A- section with a lift coefficient | Refused when built, naming OQ-DES-OML81 |
| `test_oml_naca6_mean_line_slope_is_its_derivative`, `test_oml_naca6_uniform_load_line_height` | The mean line for a load uniform to 0, 0.3, 0.5, 0.8 and 1 of the chord | Its slope is its height's derivative, its ends at 0; the uniform line's height at mid-chord is c ln 2 / 4π |
| `test_oml_naca6_cambered_surfaces_straddle_mean_line` | A cambered 65- section | Its surfaces are the thickness form's height either side of the mean line |
| `test_oml_naca6_unknown_family_refused`, `test_oml_naca6_mean_line_load_outside_chord_refused` | A 62- family; a load ending behind the trailing edge | Refused, naming the families there are; refused |
| `test_oml_revolved_reads_and_round_trips` | A file holding a revolved table, and each mode of an uneven section | Read as one section and its mode with no stations; written and read back the same |
| `test_oml_revolved_refused` | An unknown mode or key, a diameter in the upper mode, none in the flow-through mode, a point section, 40 points along | Refused, naming the key |
| `test_oml_revolved_circle_half_is_a_circle` | Either half of a 200 mm circle | Its outline runs from the axis to the axis, at the circle's radius from its center throughout |
| `test_oml_revolved_half_of_spline_split_between_its_points` | A Bézier section with its second point at t = 2, and at t = 1.5 | Built; refused, since its half at t = 2 ends off the axis |
| `test_oml_revolved_size_and_scale` | A tilted ring | Its size is its largest diameter; a unit size scales its lengths and not its angle |
| `test_oml_revolved_across_the_axis_refused` | A half ending off the axis, one dipping across it, a ring on the axis and one tilted across it | Refused, naming OQ-DES-OML80 |
| `test_oml_revolved_outline_is_openvsp_surface` | Each mode, and a ring tilted both ways, of a section whose corners and halves all differ | Every point of OpenVSP's surface within 2.1 × 10⁻⁴ of the largest radius of the outline |
| `test_oml_revolved_export_import_round_trip` | Each mode, and each type of section, with more and with fewer points than OpenVSP's 13, placed in a pod's frame | Imported back with the same mode, section, diameter, tilt, tessellation, placement and parent |
| `test_oml_revolved_exported_points_are_the_surface` | A polygon, a Hermite spline of 24 uneven points and a Bézier spline of 18, exported | OpenVSP's surface within 2.1 × 10⁻⁴ of the largest radius of the outline |
| `test_oml_revolved_spiral_exports_as_its_edit_curve` | A ring of a spiral-cornered section | Imported as a Bézier spline within the at-stations tolerance of the section |
| `test_oml_revolved_import_moved_section_refused`, `test_oml_revolved_import_point_refused` | OpenVSP's body with its section moved, turned or scaled in each way it can be; with a point | Refused, naming the section and the parameter; refused |
| `test_oml_revolved_import_folds_rotation_center` | OpenVSP's ring 3 m long, tilted 30°, turned half a turn about $z$ at `Origin` 0.5 | Imported at $x$ = 3 m, turned the same |
| `test_oml_revolved_import_absolute_display_is_the_same` | An edit curve with OpenVSP's `AbsoluteFlag` off and on | The same section and the same surface |
| `test_oml_airfoil_four_digit_is_published_form`, `test_oml_airfoil_modified_form_meets_the_reports_conditions`, `test_oml_airfoil_sixteen_series_is_modified_form`, `test_oml_airfoil_cst_is_its_formula`, `test_oml_airfoil_biconvex_and_wedge_are_their_formulas` | Each exact airfoil | Every point of its spans within 10⁻¹² of the chord of its published formula; the 0012 within Report 824's ordinates' last digit; the modified form's nose radius, maximum, shared curvature and trailing edge the reports' |
| `test_oml_airfoil_is_openvsp_curve_and_round_trips` | Each exact airfoil exported, at tabulated and other positions, whole and fractional indices, 0 and 9 among them | OpenVSP's curve within the distance stated for each, 1 × 10⁻⁴ of the chord at most; imported with the same parameters |
| `test_oml_airfoil_infinite_curvature_refused_when_built`, `test_oml_airfoil_infinite_curvature_still_round_trips` | A NACA 16-212 and a Kármán–Trefftz airfoil | Refused when built, naming the open question; read, written and carried to OpenVSP and back unchanged |
| `test_oml_airfoil_import_mean_line_at_its_limit_refused` | OpenVSP's 4- and 5-digit forms at the ends of the ranges where it draws no camber | Refused, naming the parameter |
| `test_oml_approximated_section_is_its_formula` | The NACA 2412 and 23012 | Within 0.002 % of the chord of the reports' equations, evaluated apart from the code's |
| `test_oml_approximated_section_keeps_curvature_shape` | The NACA 2412, 23012 and a modified 2412, fitted as §3.5 decides | One curvature either side of every join and both sides of the nose, which has the published radius; the formula's curvature extrema and inflections, but for the pair the step itself makes |
| `test_oml_approximated_curvature_is_the_derivatives` | The formulas of the same sections and of a CST of degree 30 | Their first and second derivatives are those of their points |
| `test_oml_approximated_mean_lines_are_the_reports` | The 4- and 5-digit mean lines | The reports' constants for the 5-digit's; every derivative but the last shared where the two parts meet |
| `test_oml_approximated_high_degree_cst` | A CST of degree 12 and one of 30 | Within 0.002 % of the chord of the formula; a side within degree 11 stays exact |
| `test_oml_approximated_limit_follows_the_body` | One section in a thin body and in a wide ring | Fitted closer in the thin one, each within 0.002 % of the body's size |
| `test_oml_approximated_corner_refused` | 4-digit mean lines highest at a tenth of the chord, and a thick one at two tenths | Refused, naming OQ-DES-OML85 |
| `test_oml_approximated_turns` | A wave with a ripple smaller than the limit | The ripple is not counted |
| `test_oml_airfoil_reads_and_round_trips`, `test_oml_airfoil_refused`, `test_oml_airfoil_file_says_what_is_openvsps` | The file's keys, each out of its range, missing or unknown | Read and written back equal; refused naming the key; a comment for each value the reports do not cover |
| `test_oml_airfoil_half_on_the_axis_refused` | Half a CST whose coefficients are all 0 | Refused, naming OQ-DES-OML80 |
| `test_oml_airfoil_table_reads_both_layouts`, `test_oml_airfoil_table_refused` | One airfoil in a Selig and a Lednicer file; files with no points, a word, a wrong count, too few points, a point too far out, one given twice, two leading edges | The same table; each refused naming the file and what is wrong |
| `test_oml_airfoil_table_openvsp_curve_is_openvsps` | OpenVSP's `n0012.dat`, `clarky_Lednicer.dat` and `e205_Selig.dat` in OpenVSP | OpenVSP's curve within 3 × 10⁻⁶ of the chord of ours |
| `test_oml_airfoil_table_spline_passes_with_one_curvature`, `test_oml_airfoil_table_fairing_keeps_its_distance` | The same tables; distances of 10⁻⁵, 10⁻⁴ and 10⁻³ | Through every point, or within the distance and using all of it, the ends held; curvature continuous at every point, the nose among them |
| `test_oml_airfoil_table_waviness` | The NACA 0012's table | The curvature extrema and nose curvature of §3.10's table |
| `test_oml_airfoil_table_cst_fit`, `test_oml_airfoil_table_cst_fit_needs_points` | The same tables at degrees 6 and 10; a table made from a CST airfoil; too few points | One curve a surface, its ends the table's and its nose's curvature continuous; the same airfoil again; refused |
| `test_oml_pod_outline_is_openvsp_spans` | A pod 4 m long of fineness 5 | Its outline's control points are `PodGeom.cpp`'s, scaled by 4 m along and 0.8 m out |
| `test_oml_pod_export_import_round_trip` | A pod and a pod placed in its frame, turned and copied | Exported as OpenVSP pods; imported back with the same length, fineness, tessellation, placement, parent and copies |
| `test_oml_ellipsoid_reads_and_round_trips` | An ellipsoid of radii 1, 0.5 and 0.3 m | Read with no stations and those radii; written back to an equal definition |
| `test_oml_ellipsoid_refused` | Two radii; a radius of 0; a mirror plane neither $y = 0$ nor $z = 0$ with $b \ne c$ | Each refused, naming the segment and the field |
| `test_oml_ellipsoid_round_takes_any_axial_plane` | Equal $y$ and $z$ radii, a plane at an angle | Read |
| `test_oml_ellipsoid_openvsp_on_equation` | The ellipsoid exported to OpenVSP | OpenVSP's surface within $3.8 \times 10^{-4}$ of the radius of the equation |
| `test_oml_ellipsoid_export_import_round_trip` | The ellipsoid moved and turned | Exported as OpenVSP's ellipsoid; imported back with the same radii, tessellation and placement |
| `test_oml_ellipsoid_import_refuses_broken_plane` | OpenVSP's ellipsoid with $b \ne c$ given a plane at an angle | The import's search refuses it, naming the plane |
| `test_oml_ellipsoid_import_folds_rotation_center` | OpenVSP's ellipsoid turned half a turn about $z$ at `Origin` 0.5 | Imported at $x$ = 2 m, turned the same |
| `test_oml_cobra_formula_on_openvsp_surface` | The default, a tapered, a creased and a pointed-aft Cobra exported | OpenVSP's surface behind the first 4 % of the length within $1.4 \times 10^{-4}$ of the body's size of `oml.cobra`'s formula |
| `test_oml_cobra_zero_nose_radius_outlines_on_openvsp` | A Cobra with a nose radius of 0 | OpenVSP's half-width and half-height on the formula's within the same bound: the plan outline a line from the tip |
| `test_oml_cobra_wide_aft_departure_is_openvsp` | A Cobra wider aft than at its nose | OpenVSP's aft line $4.6 \times 10^{-4}$ of the size from the formula, within 10 % |
| `test_oml_cobra_outline_tangent_or_creased` | A tapered and a creased Cobra | The tapered outline's line tangent to its nose curve; the creased one's line starting at the top, $(0, b)$ |
| `test_oml_cobra_reads_and_round_trips` | A tapered Cobra with the plane $y = 0$ | Read with no stations and its thirteen parameters; written back to an equal definition |
| `test_oml_cobra_refused` | An exponent of 0.9 or 11; a nose or aft length of 0; a negative radius; no width; no height; an unknown key; 11 points around; the plane $z = 0$ with upper and lower unequal | Each refused, naming the segment and the field |
| `test_oml_cobra_symmetry` | Cobras with upper and lower unequal, equal, square and round | Symmetric about $y = 0$ always, $z = 0$ where upper equals lower, $y = \pm z$ where square, any axial plane where round |
| `test_oml_cobra_scales_lengths_not_exponents` | A Cobra at unit size 2 | Every length and radius doubled, every exponent kept |
| `test_oml_superellipse_curvature_zero_on_axis` | Superellipses with exponents from just above 2 to 10 | Curvature and slope exactly 0 on the axis; the height there within $4 \times 10^{-7}$ of the formula's |
| `test_oml_superellipse_cap_meets_formula` | Exponents from 1.001 to 2.9999 | The cap continuous with the formula in height, slope and second derivative at its end, and at its bend; within half the distance limit |
| `test_oml_superellipse_kinds_without_cap` | Exponents of 1, 2 and 3 | No cap: straight, a circle, and the formula itself |
| `test_oml_superellipse_bend_is_continuous_in_exponent` | Exponents from 2 to 3, 0.001 apart | The place where the cap's two lines meet moves by less than 0.002 of the cap each time |
| `test_oml_cobra_fit_within_distance` | Sixteen Cobras: every exponent 1, 1.5 and 10, two blends, a crease, a pointed aft end, a nose without width, wider aft, two whose straight line starts inside the cap at the nose's top, and three whose halves have different exponents, one of them creased | Every point sampled on the poles FreeCAD is given within 0.002 % of the size of the formula |
| `test_oml_cobra_fit_halves_meet_at_side` | The same Cobras | The upper and lower surfaces have one edge along the side |
| `test_oml_cobra_fit_beside_special_exponents` | Every exponent $10^{-9}$ from 1, 2 or 3 | Fitted within both limits |
| `test_oml_cobra_fit_blends` | Exponents from 1.001 to 1.99, 2.001 to 3, 3 to 2.01 and 2.5 to 10 | One surface a quarter, within both limits |
| `test_oml_cobra_fit_sections_flat_on_axes` | Cobras with exponents above 2 | Every section's last three poles level at both axes: zero curvature there |
| `test_oml_cobra_fit_exponent_2_is_exact` | The default Cobra | Rational conics around the body |
| `test_oml_cobra_fit_keeps_crease` | The creased Cobra with round sections | Two surfaces a quarter meeting in one edge at the nose's top, with the two outlines' slopes |
| `test_oml_cobra_fit_open_blends_name_question` | Exponents that leave 1 or pass from 2 to above it | Refused, naming OQ-DES-OML102, OQ-DES-OML101 or both |
| `test_oml_cobra_net_closes_aft_end_with_area_only` | The default and the pointed-aft Cobra | A flat end on the first only |
| `test_oml_cobra_export_import_round_trip` | A tapered Cobra placed, turned, with the plane $y = 0$ | Exported as OpenVSP's Cobra with `NoseULSymm` cleared; imported back with the same parameters, tessellation and placement |
| `test_oml_cobra_import_reads_symmetry_flags` | OpenVSP's Cobra with its symmetry flags set and different lower values given | The lower values read are the upper ones, as OpenVSP builds them |
| `test_oml_cobra_import_reads_exponents_below_2` | OpenVSP's Cobra with exponents of 1.5, 1 and 1.2 | Read as they are, and written to the definition file and back unchanged |
| `test_oml_cobra_formula_below_2_on_openvsp_surface` | A tapered Cobra with every exponent 1.2, then 1.5 | Within $1.4 \times 10^{-4}$ of the size, as above 2 |
| `test_oml_cobra_exponent_1_on_openvsp_surface` | A tapered Cobra with every exponent 1 | The same, behind OpenVSP's first span |
| `test_oml_cobra_outline_at_exponent_1` | Outlines with a nose exponent of 1 and aft points narrower, level, wider, and wider than the nose's line reaches | A corner at the top, or one line from the tip for the last; each within $10^{-3}$ m of the outline of exponent 1.0005 |
| `test_oml_cobra_import_refuses_broken_plane` | OpenVSP's Cobra with upper and lower unequal, given $z = 0$ | The import's search refuses it, naming the plane |
| `test_oml_cobra_import_folds_rotation_center` | OpenVSP's default Cobra turned half a turn about $z$ at `Origin` 0.5 | Imported at $x$ = 2 m, turned the same |
| `test_oml_import_placed_child_round_trips` | A body moved and turned about all three axes and a pod placed in its frame, exported and imported | The pod is the body's child in OpenVSP; imported equal to the definition but for rounding through degrees (10⁻¹⁵); every station's exact section, placed, as far from OpenVSP's surface as unplaced, within 10⁻¹² m |
| `test_oml_import_station_offset_becomes_location` | Today's nose with its stations shifted 0.08 m | Imported with its stations from 0 and location (0.08, 0, 0), otherwise equal; drawn where OpenVSP draws it |
| `test_oml_import_rotation_center_folded_into_location` | A turned nose with OpenVSP's `Origin` set to 0.4 | Imported with the center folded into its location; drawn where OpenVSP draws it, within 10⁻¹² m |
| `test_oml_import_parent_rotation_center_carries_child` | The placed pair with the body's `Origin` set to 0.4 | The pod, placed through its parent's folded location, drawn where OpenVSP draws it (measured 2×10⁻¹⁷ m) |
| `test_oml_import_child_not_in_parent_frame_refused` | The placed pair with the pod's `Trans_Attach_Flag` or `Rots_Attach_Flag` 0 | Refused, naming the component and the flag |
| `test_oml_import_child_without_its_parent_refused` | The placed pair, the pod alone imported | Refused, naming the parent |
| `test_oml_import_component_not_in_model_refused` | A component name the model does not hold | Refused, naming it |
| `test_oml_import_component_given_twice_refused` | One component named twice | Refused, naming it |
| `test_oml_import_segment_checks_its_own_planes` | The duct given the body's plane y = 0 | Refused, naming the duct and the plane |
| `test_oml_import_round_run_round_trips` | A round run of circles exported and imported | Read back equal, round |
| `test_oml_import_capped_round_run_round_trips` | The round run with a round cap behind, exported and imported | Read back equal, round, with its cap |
| `test_oml_import_keeps_every_station` | Today's tail exported with 9 stations added, saved, reloaded and imported, once as written and once after a rounded rectangle was inserted in OpenVSP | The imported definition holds every station of the file, the added and inserted ones included, each section and loft control equal to the file's |
| `test_oml_committed_definitions_are_today_model` | Today's [`cad/modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3), imported with the mirror planes written in [`oml/nose.toml`](../../src/Fuselage/oml/nose.toml) and [`oml/tail.toml`](../../src/Fuselage/oml/tail.toml) | The import equals each committed definition file in every station, cross-section parameter, loft control and mirror plane, so the committed files are what importing today's model writes |
| `test_oml_export_of_today_shape_is_the_committed_surface` | Each committed definition, nose and tail, exported and compared with today's `.vsp3` | Each surface's points lie on the other's within 10⁻⁹ m both ways, though the export closes each end with OpenVSP's flat cap where the model has a point station; on the tail this holds only because the import rescales the strengths of the stations whose length scale the dropped points changed (§2.3) |
| `test_oml_import_unsupported_type_refused` | A `.vsp3` with an unsupported cross-section type | Import refuses, naming the station and type |
| `test_oml_import_converging_copy_round_trips` | A duct whose stations converge on the center plane, with the XZ copy and the mirror plane z = 0 | Exports to OpenVSP's XZ flag and imports with its copy, equal to the definition |
| `test_oml_import_axial_copy_round_trips` | Today's test nose with the YZ copy and three copies about $x$ | Exports to the YZ flag, the $x$ axis flag and a count of 3, and imports equal |
| `test_oml_import_copy_in_component_frame_refused` | A copy with `Sym_Ancestor_Origin_Flag` off | Import refuses, naming the component and the frame |
| `test_oml_import_copy_in_mirror_plane_refused` | A model copied in the XZ plane, imported with the mirror plane y = 0 | Import refuses, naming the plane |
| `test_oml_import_other_kind_refused` | A component of a kind the definition does not hold | Import refuses it, naming its kind |
| `test_oml_turned_stations_are_openvsps` | The six bodies of OQ-DES-OML55: round and rounded-rectangle ducts and today's tail with stations turned | Each loft lies on OpenVSP's turned fuselage within the prototype's figures |
| `test_oml_turned_stack_free_fuselage_is_the_stack` | A fuselage's stations placed and turned where a stack's are, controls blank | One surface within 10⁻¹² m |
| `test_oml_turned_stations_round_trip` | The six bodies, through the file and through OpenVSP | The file's equal; OpenVSP's turns and places within 10⁻¹² |
| `test_oml_turned_station_off_its_mirror_plane_refused`, `test_oml_turned_station_past_half_a_turn_refused`, `test_oml_turned_station_is_not_a_round_run` | A turn about $x$ under the plane $y = 0$; a turn of 181°; a turned end on a round duct | Each refused, naming the station and `rotation_rad` |
| `test_oml_turned_stations_build`, `test_oml_turned_station_passes_the_check` | The six bodies in FreeCAD; a rounded-rectangle duct with a tilted end | One valid closed solid each with two flat ends; the equivalence check passes |
| `test_oml_stack_is_openvsp_stack` | The five bodies of OQ-DES-OML53: bent and twisted round ducts, a bent rounded-rectangle duct, a torus and a nacelle | Each moved loft lies on OpenVSP's stack, and its sections laid straight on OpenVSP's fuselage, within 1 % over the prototype's distance |
| `test_oml_stack_without_turns_is_the_fuselage` | Sections offset and not turned, with set and with blank controls | The stack's surface is the fuselage's within 10⁻¹² m |
| `test_oml_stack_blank_controls_do_not_depend_on_the_frame` | Circles in the same planes, each frame turned about its own axis | The same surface |
| `test_oml_stack_joins_smoothly_at_its_sections`, `test_oml_stack_loop_closes_in_position` | The bent duct; the torus | One direction on both sides of each section; the last section's points are the first's, and no end is left to close |
| `test_oml_stack_scales` | The bent duct at twice the unit size | Every point twice as far |
| `test_oml_stack_definition_file_round_trips`, `test_oml_stack_export_and_import_keep_every_value` | The five bodies, through the file and through OpenVSP | Read back equal; every section and control equal and every offset and turn within 10⁻¹² |
| `test_oml_stack_off_its_mirror_plane_refused`, `test_oml_stack_invalid_value_named` | A station stepped off a mirror plane; an unknown policy; a place given to the first station or a loop's last; `x_m` in a stack | Refused, naming the station and the key |
| `test_oml_stack_import_moved_section_refused`, `test_oml_stack_import_capped_loop_refused`, `test_oml_stack_import_off_its_mirror_plane_refused` | A stack's section with `Spin` or `VAlign` set; a looped stack with an end cap; the torus with the plane y = 0 given | Import refuses, naming the section |
| `test_oml_stack_round_cap_stands_on_a_bent_end` | The bent round duct, its last station closed by a round cap | The equivalence check passes, the caps within 0.1 mm |
| `test_oml_stack_builds_and_passes_the_check` | The five bodies in FreeCAD | One valid closed solid each, the loops with no planar face, and the equivalence check passes |
| `test_oml_import_void_refused` | A fuselage with `Negative_Volume_Flag` set | Import refuses, naming the component and the flag |
| `test_oml_import_moved_station_refused` | A station with `DeltaX`, `DeltaY`, `Theta`, `Scale` or `ShiftLE` off OpenVSP's default, no mirror plane given | Import refuses, naming the station and the parameter |
| `test_oml_import_chevron_refused` | A chevron on the last station | Import refuses, naming the station |
| `test_oml_import_slew_across_a_plane_refused` | A fuselage whose last station's top carries a slew, with the plane y = 0 given | Import refuses, naming the station, the side and the plane |
| `test_oml_import_asymmetric_plane_refused` | A `.vsp3` not symmetric about a specified plane | Import refuses, naming the plane and the largest asymmetry |
| `test_oml_definition_file_round_trips` | A definition file read and written back | Every value reads back equal |
| `test_oml_definition_tessellation_reads` | A file with `points_round` and each span's `points_along` | Read as written; the first station has none |
| `test_oml_definition_tessellation_required` | A segment without `[segment.tessellation]` | Refused, naming the segment and `tessellation` |
| `test_oml_definition_points_round_not_openvsp_value_refused` | `points_round` of 72, 1, 1009, 73.0 or `true` | Refused, naming `tessellation.points_round` |
| `test_oml_definition_points_along_on_first_station_refused` | `points_along` on the first station | Refused, naming the station and the field |
| `test_oml_definition_points_along_required` | A station after the first without `points_along` | Refused, naming the station and the field |
| `test_oml_definition_points_along_out_of_range_refused` | `points_along` of 1, 1001 or 2.5 | Refused, naming the station and the field |
| `test_oml_definition_two_segments_read_and_round_trip` | A definition of two segments | Both read in file order, each with its own stations and tessellation, and write back equal |
| `test_oml_definition_station_outside_segment_refused` | A station written at the top of the file, outside every segment | Refused, naming the key `station`; no one-loft form is read |
| `test_oml_definition_no_segment_refused` | A file with no `[[segment]]` | Refused, naming `segment` |
| `test_oml_definition_segment_name_repeated_refused` | Two segments of one name | Refused, naming the segment and the field `name` |
| `test_oml_definition_refusal_names_the_segment` | An invalid value in the second segment | Refused, naming the segment, the station and the field |
| `test_oml_definition_only_segment_refuses_several` | A definition of one segment, and one of two, given to a consumer of one segment | The one is taken; the two are refused |
| `test_oml_definition_xz_copy_round_trips` | A segment copied in the XZ plane | Reads with that plane's normal and writes back equal |
| `test_oml_definition_axial_copy_round_trips` | A segment copied three times about the $x$ axis | Reads with the axis and count and writes back equal |
| `test_oml_definition_no_copies_by_default` | A segment with no `copies` table | Holds no copies; none are written |
| `test_oml_definition_copy_plane_that_is_mirror_plane_refused` | A copy in the plane of the segment's mirror plane y = 0 | Refused, naming the segment, `copies.planes` and the plane |
| `test_oml_definition_copies_invalid_value_named` | A copy plane or axis off the coordinate axes, a plane twice, an axis without its count or a count without its axis, a count of 1 or 1001, an empty table, an unknown key | Each refused, naming the field |
| `test_oml_net_cowl_segment_refuses_fused_body` | A definition of two segments, and one with a copy, given to the cowls | Each refused, naming OQ-DES-CW44; one segment without copies is taken |
| `test_oml_definition_copy_planes_held_in_axis_order` | Copy planes written z before x | Held x before z, the order the import produces |
| `test_oml_definition_round_run_reads_and_round_trips` | A segment with `round = true`: a point and circles on its axis, each control the same on all sides | Read as round, written back with `round = true`, equal after the trip |
| `test_oml_definition_not_round_by_default` | A segment with no `round` key | Not round; nothing written |
| `test_oml_definition_round_run_refusal_named` | A round segment with a rounded rectangle, a circle off the axis, or controls that differ by side | Each refused, naming the station and the field |
| `test_oml_definition_round_run_takes_a_cap` | A round segment ending in an edge, a sharp and a round cap | Each read, round, with its cap |
| `test_oml_definition_round_not_boolean_refused` | `round = 1` | Refused, naming `round` |
| `test_oml_export_writes_tessellation` | A definition of 201 points around and 50, 50 and 2 along, exported | OpenVSP's `Tess_W` and each span's `SectTess_U` read back as the definition's |
| `test_oml_approximated_superellipse_keeps_curvature_shape` | Quarters with each of the 52 pairs of exponents of [oml70_axis_cap.csv](../data/oml70_axis_cap.csv), 0.2 to 20 | Within 0.002 % of the size and 1 % of the curvature; the formula's curvature extrema and inflections, no more and no fewer |
| `test_oml_superellipse_section_is_the_formula`, `test_oml_superellipse_curvature_is_zero_on_the_axes` | Eleven superellipses, with equal and unequal halves, exponents 0.7 to 20 and the widest points up to the top; six exponents above 2 | Closed, within 0.002 % of the size of the formula; curvature zero at all four axis points |
| `test_oml_superellipse_exact_where_its_exponents_allow`, `test_oml_superellipse_halves_meet_at_one_speed` | Exponents of 2, of 1, and a half with no height; sections with unequal halves | Exact elliptical arcs and straight lines, each half by itself; one speed on both sides of every smooth joint |
| `test_oml_definition_superellipse_round_trips`, `test_oml_definition_superellipse_refused` | A superellipse with no mirror plane, an upright, a level and a diagonal one; exponents and a widest height out of range, and values a plane gives | Read and written back equal; refused, naming the station and the field |
| `test_oml_superellipse_span_is_the_definition`, `test_oml_superellipse_run_is_the_definition`, `test_oml_superellipse_beside_a_spline_runs_evenly_in_length` | The eleven superellipses beside four rectangles at an angle of 60° with a curvature and a slew; eight runs with blank stations, points and free-form stations | Each patch is the surface the stations define, within 2 × 10⁻⁷ m, or 10⁻⁶ m with a sharp point; OpenVSP's even $t$ beside a free-form station |
| `test_oml_superellipse_span_is_smooth`, `test_oml_superellipse_patches_join_into_one_surface` | The superellipses with no sharp point, at an angle beside four sections; every superellipse beside a rounded rectangle | No edge along the body above 2 × 10⁻⁴ degrees; one B-spline surface for each of the twelve pieces, curvature continuous at its knots |
| `test_oml_superellipse_cusp_refused` | Exponents of 0.5 and 0.2, and widest points above the top | Refused, naming OQ-DES-OML75 |
| `test_oml_superellipse_body_is_one_valid_solid`, `test_oml_superellipse_cap` | Eleven bodies with a superellipse; one with a round, an edge and a sharp cap | Each is one valid closed solid, of the volume its patches bound |
| `test_oml_revolved_superellipse_solids`, `test_oml_revolved_superellipse_fit_follows_the_body` | Six superellipses revolved, in every mode, one of them cusped; a section twenty times as long as high | Each one valid solid of its outline's volume, one face to a quarter; fitted to the body's diameter, not its length |
| `test_oml_superellipse_round_trips_and_is_openvsps`, `test_oml_superellipse_tied_halves`, `test_oml_revolved_superellipse_round_trips_and_is_openvsps` | Twelve superellipses at a station, one with its halves tied, and six revolved, exported | Imported equal; OpenVSP's curve within 0.02 mm of the formula, and 0.05 mm beside the cusps of an exponent of 0.2 |
| `test_oml_superellipse_plane_section_is_the_loft`, `test_oml_superellipse_export_holds_the_tolerances` | The eleven beside a rectangle with four different corners, cut across; six spans exported | The edit curve within 0.01 mm of the loft's section, its knots as far apart as OpenVSP needs; the differences within §6's tolerances |
| `test_oml_airfoil_station_is_the_airfoil`, `test_oml_airfoil_station_within_freecads_degree` | Every airfoil type built, upright and inverted, sharp and blunt, at a station | Closed, from the trailing edge at the right and under first, within 2.1 × 10⁻⁶ m of the airfoil's own curves on a 0.1 m chord; no curve above degree 9, and one fitted to it reported |
| `test_oml_airfoil_own_parameter_has_no_jump_in_speed` | Each of them but the wedge | One speed on both sides of every smooth joint |
| `test_oml_definition_airfoil_station_round_trips`, `test_oml_definition_airfoil_in_its_cell`, `test_oml_definition_airfoil_off_its_plane_refused` | Every type at a station; symmetric ones with a mirror plane given; planes an airfoil is not symmetric about, and values a plane gives | Read and written back equal; the lower surface the upper one's image; refused, naming the station and the field |
| `test_oml_airfoil_station_round_trips_openvsp` | Every type at a station, exported | Imported equal; OpenVSP's point at each $t$ within 3 × 10⁻⁴ of the chord of ours |
| `test_oml_airfoil_span_is_the_definition`, `test_oml_airfoil_span_of_every_type`, `test_oml_airfoil_run_is_the_definition`, `test_oml_airfoil_highest_degrees_fit` | Airfoils beside every other kind of section, straight and with an angle, a curvature and a slew set; runs with blank stations and points; two CST airfoils of degree 9 | Each patch is the surface the stations define, within 10⁻¹⁴ m straight and 10⁻⁶ m otherwise, of degree 25 at most; leaving straight, an edge only at a section's own corners |
| `test_oml_wedge_is_joined_at_its_corners_t`, `test_oml_wedge_with_a_corner_on_an_edge` | A wedge beside a pentagon, and turned over; a corner at the leading or trailing edge | Joined at the $t$ its corners carry; the side of no length left out |
| `test_oml_airfoil_body_is_one_valid_solid`, `test_oml_airfoil_cap` | Bodies with an airfoil beside a rounded rectangle, an ellipse, another airfoil, a pentagon, a point and a spiral rectangle; a round cap on two | Each is one valid closed solid, the bodies of the volume their patches bound |
| `test_oml_airfoil_surfaces_have_even_weights`, `test_oml_airfoil_body_cuts_into_two_parts` | Five airfoils, each lofted to a smaller one of its kind | Every surface's largest weight at most 100 times its smallest, the divided surfaces the same to 10⁻⁹ mm; in FreeCAD, the two parts a box cuts the body into are not empty and add to the whole within 0.1 % |
| `test_oml_airfoil_export_holds_the_tolerances` | A sharp NACA 0012 beside a rounded rectangle, exported | The differences within §6's tolerances |
| `test_oml_folded_loft_refused`, `test_oml_loft_that_does_not_fold_goes_on` | Six sections with an inward angle past their tightest radius; the same at a smaller angle, straight, or outward | Refused, naming the stations and OQ-DES-OML103; the net is made |
| `test_oml_unsupported_types_refused` | A station of each type §3.1's table marks as not yet held | Refused, naming the station and the type |
| `test_oml_free_form_matches_openvsp` | A `polygon`, a `hermite_spline` and a `bezier_spline` station | The FreeCAD section and OpenVSP's agree to rounding for the polygon, and within OpenVSP's re-approximation tolerance for the two splines |
| `test_oml_definition_free_form_reads_and_round_trips` | A `polygon` and a `hermite_spline` station, read and written back | Each reads as its own type and writes back equal; a decreasing `t` is refused, naming the field |
| `test_oml_definition_smooth_only_on_bezier_spline` | A `polygon` and a `hermite_spline` with a `smooth` key | Refused, naming the station and the key |
| `test_oml_symmetry_cell_covers_the_section_once` | Each set of planes the schema lists | The cell's range of $t$ is the schema's, and its $2^k$ images cover the section once |
| `test_oml_symmetry_planes_that_do_not_tile_refused` | Two planes 45° apart, one plane twice, and three 60° apart | Each refused, naming `mirror_plane` |
| `test_oml_symmetry_corners_reflect` | A rounded and a spiral rounded rectangle under each set of planes, giving its cell's corners only | The section built is symmetric about every plane within 10⁻¹² m; written back as the cell's values and read back equal |
| `test_oml_symmetry_diagonal_plane_makes_vskew_the_skew` | A square with `skew` alone under the diagonal planes | Built symmetric about them; a file giving `vskew` too is refused |
| `test_oml_symmetry_value_outside_the_cell_refused` | A corner, height, side, `skew`, `keystone`, center or nonzero slew that a plane gives or forbids, and a rectangle under an inclined plane | Each refused, naming the file, the station, the field and the plane |
| `test_oml_symmetry_missing_held_corner_refused` | A corner table without one of the cell's corners | Refused, naming the corner |
| `test_oml_symmetry_body_without_planes_reads_whole` | Four different radii, a skew, a keystone, one side's controls and an offset center, with no plane | Each read as written, and none derived |
| `test_oml_symmetry_slew_reflects` | A slewed side under each single plane | The derived side's turned tangent is the held side's reflection |
| `test_oml_symmetry_inclined_plane_leaves_one_side_and_one_center` | An ellipse under a plane 60° from the vertical one | A circle, every side with the right side's controls, its center on the plane |
| `test_oml_symmetry_free_form_reflects` | Polygons, Hermite and Bezier splines along the cell | The whole section is symmetric about every plane, starts at $t$ = 0, and is written back as the stretch it was read from |
| `test_oml_symmetry_free_form_breaking_a_rule_refused` | A $t$ outside the cell, no $t$ = 4, a plane's point off it or left other than square, a Bezier stretch that stops short or has a point too many | Each refused, naming the station and the field |
| `test_oml_symmetry_bezier_cut_at_a_plane_keeps_its_curve` | A whole Bezier section with a segment across y = 0, as an import reads it | Cut on the plane, its curve unchanged to 10⁻¹⁵ m, and written as the cell's |
| `test_oml_symmetry_cell_exports_whole_and_imports_as_its_cell` | The nose with a rounded rectangle, a polygon, a Hermite and a Bezier spline under y = 0 | Exported whole, imported as the cell's values, OpenVSP's surface unchanged within 10⁻⁹ m |
| `test_oml_definition_nose_outside_its_cell_refused` | Today's nose file with a second corner radius, a height, or the top side's controls | Each refused, naming the field and the plane |
| `test_oml_definition_named_symmetry_holds_crossed_slew` | A station naming both symmetries with a right-side slew, no mirror planes | The slew is the right side's own value and the left side's too; the station equals the same one written whole |
| `test_oml_definition_mirror_plane_allows_no_crossed_slew` | The same slew under the plane z = 0 | Refused, naming the field |
| `test_oml_station_symmetry_holds_its_cell_and_is_written_back` | Rectangles, circles, polygons, Hermite and Bezier splines naming a symmetry | Each section is symmetric about its own lines and is written back as it was read |
| `test_oml_definition_todays_tail_square_holds_one_radius` | Today's tail with its square's one radius written as a table, and with a second one | Read the same, and built as the station written whole; the second refused, naming the field and the symmetry |
| `test_oml_definition_bad_station_symmetry_refused` | A diagonal, a boolean, a symmetry the planes already give, one that leaves no cell with an inclined plane | Each refused, naming the station and `symmetry` |
| `test_oml_export_ways_of_spans` | Today's nose and tail, a pentagon joined to a rectangle, two rounded rectangles with and without set angles | Each span's way of being written: edit curves, free form, rounded rectangle or its own stations |
| `test_oml_export_span_ends_carry_no_control` | Today's tail with 4 stations added | The added stations carry no control and continuity 2; the two at the ends none on the span's side, and continuity 0 |
| `test_oml_export_far_side_of_a_joined_station_is_written` | A four-station body with a blank station beside a span with stations added | The blank side facing away is written with the direction, strength and curvature the loft found |
| `test_oml_export_added_stations_are_evenly_spaced` | Today's tail with 7 stations added | Equal steps in $x$, within 10⁻¹² of the step |
| `test_oml_export_knots_are_kept_apart` | Each body, with several counts | Every knot's $t$ a multiple of 2⁻¹², none nearer than OpenVSP allows |
| `test_oml_export_capped_end_labels_mirror` | A keystone end with a round cap and with a flat one | With the round cap the knots' $t$ are alike top and bottom; with the flat one they are not |
| `test_oml_export_square_corner_beside_a_round_one` | A square-cornered station between a circle or a pentagon and a rounded rectangle | At the station each corner covers a stretch of $t$, and every section of the span before it stays at one point for the same four stretches |
| `test_oml_export_points_along_are_shared_out` | Today's tail with 10 points along its span and 3 stations added | 4 points on each of the four parts, 12 facets for the 9 the span had |
| `test_oml_plane_section_lies_on_the_loft` | The section cut from today's tail at its first station | Each of its knots lies on that station's own section, within the 0.1 mm the check can resolve |
| `test_oml_export_quarter_point_past_a_corner_refused` | A span of rounded rectangles with a slew of 5° at one end, cut as edit curves | Refused, naming the span and OQ-DES-OML91 |
| `test_oml_export_stack_keeps_its_own_stations` | A bent stack measured over a tolerance | Written with its own stations and no others, and the report still names the span |
| `test_oml_equivalence_skips_the_normal_at_a_point` | A pointed tip run to a circle, exported with no station added | The largest angle between the normals is under 5°, and not at the point, where it read 24.5° |
| `test_oml_export_rounded_span_waits_for_its_question` | A span of rounded rectangles measured over a tolerance | Refused, naming the span and OQ-DES-OML88 |
| `test_oml_openvsp_surface_passes_through_added_sections` | The pentagon span at several counts, built in OpenVSP | Its surface within 0.005 mm of every section written |
| `test_oml_projection_reaches_past_a_cap_rim` | The points of today's nose's own stations, projected onto OpenVSP's surface of it | Each found within 0.01 mm, the last station's included, where OpenVSP's own search stopped 0.37 mm away at the flat cap's rim |
| `test_oml_projection_beside_a_corner_narrowed_to_a_point` | Points of OpenVSP's own surface beside a station with square corners and a rounded one after it | Each found to 10⁻⁷ m; the search starts from four different places beside the corner |
| `test_oml_projection_just_inside_a_flat_end` | Points of OpenVSP's own surface beside the rims of a flat-ended rounded rectangle | Each found to 10⁻⁷ m |
| `test_oml_projection_walks_along_a_crease` | A keystone section between two rounded rectangles, 8 stations added to each span, points beside its caps' rims and corners | Each found within 0.1 mm, in under 10,000 evaluations of OpenVSP's surface a point |
| `test_oml_export_named_symmetry_moves_nothing_and_imports` | Each station above exported | OpenVSP's surface within 10⁻¹² m of the station written without its settings; imported with the same symmetry |
| `test_oml_export_implied_settings_leave_todays_surface` | Today's nose and tail with the settings their planes imply, and without | OpenVSP's surface moves 0 m |
| `test_oml_export_edit_curve_without_points_at_its_halves_is_not_tied` | A Hermite spline with no point at its top | Its edit-curve symmetry is left off, its side ties on |
| `test_oml_import_settings_that_no_symmetry_matches_are_not_named` | A skewed rectangle with every OpenVSP tie on | Imported whole, naming no symmetry |
| `test_oml_loft_slewed_patches_are_the_defining_formula` | Squares, circles, a pointed tip, square corners and stations left blank, with a different slew on every side | Each patch is the span's definition evaluated point by point, within 10⁻¹⁴ m |
| `test_oml_loft_slew_is_openvsp_at_the_middle_of_each_side` | The bodies above that set every control, exported | Along the middle of each side, OpenVSP's surface within 10⁻¹² m |
| `test_oml_loft_slew_keeps_panels_flat_and_moves_corners_out` | A 10° slew all around between two 100 mm squares | The panels stay flat; the corners move outward by 0.32 mm |
| `test_oml_loft_equal_right_and_left_slews_are_symmetric` | Equal right and left slews, whole and under the plane y = 0 | The body is its own image in y = 0 within 10⁻¹² m, and the cell is half of it |
| `test_oml_loft_named_symmetry_slew_builds_as_the_station_whole` | A station naming both symmetries with a right-side slew | The same patches as the station written whole |
| `test_oml_solid_slewed_bodies` | Every body of the first slew test | Each one valid closed solid |
| `test_oml_solid_slewed_body_and_its_copy` | The unevenly slewed duct 40 mm off y = 0, which the Boolean loses a body of when fused whole, with its copy | One valid closed solid of 1,407,107 mm³ within 1 mm³, symmetric about the plane |
| `test_oml_solid_lost_body_refused` | An unevenly slewed circle-to-square duct 10 mm off y = 0, with its copy | Refused, naming the body the result has lost part of |
| `test_oml_import_slew_breaking_plane_refused` | A `.vsp3` with OpenVSP's default ties and a right-side slew, imported with the plane z = 0 | Import refuses, naming the station, the side and the plane |
| `test_oml_free_form_exports_as_edit_curve_and_imports_as_itself` | Each free-form type exported to a `.vsp3` and imported | Written as an `EDIT_CURVE` of its curve type; read back as the same type with its points, parameters and smooth flags unchanged |
| `test_oml_spiral_corner_curvature_profile` | A spiral-transition rounded rectangle at several radii and transition sizes | Curvature zero on the sides, monotone in each transition, exactly 1/R on the arc, never above 1/R, continuous at every joint |
| `test_oml_spiral_transition_gentlest_for_length` | Transitions tabulated at several $L_t/R$, and the arc-less case at several turns | Each is a PH quintic with path length $L_t$, monotone curvature and the stated end curvature; no nearby shape of the same length has a lower peak dκ/ds (§3.6) |
| `test_oml_spiral_transition_normal_rational` | Tabulated transitions with a nonzero angle and curvature written | The transition's speed is a polynomial; the field built from its rational normal equals the field from the true unit normal, evaluated point by point, to rounding |
| `test_oml_spiral_corner_spread_rate_matched` | Spiral corners whose two sides' controls differ, at several $L_t/R$ and turns, one too shallow for an arc | ψ runs from 0 to 1, linear in each piece's own parameter; its rate in arc length is equal on both sides of each inner joint to rounding; with no arc each transition takes half; the field has degree 5 in each piece's parameter (§3.3) |
| `test_oml_loft_spiral_corner_cut_at_length_fractions` | Spans from a spiral section with $L_t$ = 1.132 R to a rounded rectangle, to a circle, to a spiral section with $L_t$ = 0.6 R, and to the same spiral section at twice the size | In each span both corners have the same number of pieces; every cut lies at the fraction of its corner's length at which the other corner has a joint, to rounding; corners of the same $L_t/R$ are not cut; the surface has no edge at any joint; the forward station's pieces carry the reparameterization (§3.3 item 9) |
| `test_oml_spiral_corner_transition_length_constant` | Corners of one R and $L_t$ at turns from 2φ to 150° | Every transition is the same curve, of path length $L_t$; each arc turns Θ − 2φ |
| `test_oml_spiral_corner_without_arc` | A corner of turn below 2φ | No arc; each transition has path length $L_t$, turns Θ/2, rises monotonically and ends below 1/R |
| `test_oml_spiral_corner_setback_matches_formula` | Corners at several turns | The setback measured from the virtual vertex equals T(Θ) of §3.6 |
| `test_oml_spiral_corner_over_setback_refused` | A corner whose T(Θ) exceeds T_max | Refused, naming the corner, its T and T_max |
| `test_oml_spiral_corner_under_min_radius_refused` | A corner written with R below R_min | Refused, naming the corner, R and R_min |
| `test_oml_spiral_corner_export_error_stated` | The same sections exported to OpenVSP | Each arc and transition split into the fewest cubics that hold it within the distance tolerance at the stations, 2×10⁻⁵ m on this 0.1 m body: one each; OpenVSP's curve matches FreeCAD's on the sides to rounding, and on the arcs and transitions within that tolerance, the curvature within 2.04 % of 1/R on a transition and 0.0134 % on an arc |
| `test_oml_corner_controls_quintic` | A rounded-rectangle station whose sides' controls differ | Across every corner, each of the derivatives' components on the axis and the true normal equals the quintic smoothstep between its sides' values in the arc's own parameter, and every component is constant along every side |
| `test_oml_closure_reads_with_openvsp_defaults` | An end station with a sharp closure writing two of its parameters | The closure holds those two and OpenVSP's defaults for the rest; a station without one is open |
| `test_oml_closure_round_trips` | A definition with a closure, written and read back | Reads back equal; a definition with every end open writes no closure table |
| `test_oml_closure_invalid_value_named` | Closures with a length or strength outside OpenVSP's range, an unknown type, a non-boolean sweep, and a parameter the type does not use | Refused, naming the station and the field |
| `test_oml_closure_on_wrong_station_refused` | A closure on a station between the ends, and on a point | Refused, naming the station |
| `test_oml_closure_holds_only_what_its_type_uses` | Closures built with parameters their type does not use | They hold OpenVSP's fixed values: a round cap's strength 1, an edge cap's 0, a flat end's defaults |
| `test_oml_flat_point_end_refused` | A file closing an end with a point in its neighbor's plane at ±90° with zero curvature | Refused, naming the point and pointing to a flat closure |
| `test_oml_closure_round_trips_openvsp` | Today's nose with its last station open and closed by each of flat, point, edge, sharp and round, with parameters | Exported and imported back, the definition is equal |
| `test_oml_round_ext_cap_refused` | A model whose end uses OpenVSP's round, extended cap | The import refuses it, naming the station |
| `test_oml_cap_profile_is_the_recipe` | Edge, sharp and round caps at several lengths and strengths on a 100 mm by 60 mm rounded rectangle | On the slice through the side midpoints, each cap's profile is the closure's own (§3.8) to rounding |
| `test_oml_cap_meets_the_section` | A round cap | Each cap patch's edge at the station is the section's own pieces, control point for control point |
| `test_oml_cap_none_for_planar_ends` | Open, flat and point closures | No cap patches |
| `test_oml_cap_on_square_corners_is_closed` | A round cap on a rectangle with four and with two square corners | 8 and 10 patches, the two beside a square corner meeting along one edge |
| `test_oml_cap_on_a_free_form_section_names_its_question` | A round cap on a `polygon` | Refused, naming the station and OQ-DES-OML96 |
| `test_oml_solid_cap_on_square_corners` | Each cap on both sections, in FreeCAD | One valid closed solid |
| `test_oml_cap_refused_about_a_diagonal_plane` | A cap on a body with a diagonal mirror plane | Refused, naming the plane |
| `test_oml_cap_offset_refused_about_the_horizontal_plane` | An edge cap with an offset on a body mirrored top to bottom | Refused |
| `test_oml_cap_asymmetric_section_refused` | A cap on a keystoned section | Refused, naming the station |
| `test_oml_cap_cell_holds_the_quarter` | A round cap on a body with the vertical and horizontal planes | The cell's cap patches all lie in the upper right quarter |
| `test_oml_corner_rule_field_refused` | A definition file that writes a corner rule | Reading refuses it, naming the file, station and field |
| `test_oml_definition_file_invalid_value_named` | A definition file with each constraint of §2.3 broken in turn | Reading refuses, naming the file, station and field |
| `test_oml_loft_circle_arcs_in_neighbor_proportions` | The 85 mm circle beside the 100 mm square and beside the trapezoid of §3.8 | Each arc turns a quarter turn times its piece's share of the neighbor's quarter length; the quarter points are joints in both layouts |
| `test_oml_loft_circles_share_one_layout` | Bodies with circle-to-circle and point-to-circle spans, with and without a rounded rectangle | Both circles of each such span carry the layout of the nearest rounded rectangle, the forward one on a tie, or three equal arcs per quarter where there is none |
| `test_oml_loft_corners_keep_own_form` | Today's tail span and a circle-to-square span | Every corner patch is its arc's own rational quadratic, unreparameterized; each half side meets its corner at the corner's speed and the other half side at the geometric mean of theirs |
| `test_oml_loft_steep_half_side_degree` | Today's tail span, whose station 2 needs an end slope of 4.05 | The straight half side takes the least degree at or above its slopes' sum (6), and its reparameterization is monotone |
| `test_oml_loft_backward_arc_refused` | A span whose speed matching needs an end slope above 3 on a circle's half side | Refused, naming the span and the piece |
| `test_oml_loft_differing_circles_within_the_degree_limit` | A circle whose four sides differ, beside another such circle, a tip and a tip whose sides differ, with a rectangle or a circle after it | Degree 7, 9 and 9 at most; the same surface whichever follows; the defined surface within 10⁻¹⁴ m |
| `test_oml_loft_side_middles_with_mixed_corners` | A rectangle with two square and two round corners | Each side's middle is found at the side |
| `test_oml_loft_differing_circle_spread_within_limit` | A circle whose sides' controls differ, beside a rounded rectangle | The controls spread across each quarter in the quarter's own parameter; every patch is within FreeCAD's degree limit, at most 24 (§3.3 item 7) |
| `test_oml_loft_spiral_inner_joint_reweighted` | A span between a spiral-transition rounded rectangle and a plain one whose speed ratios across the inner joints differ, with the controls constant and with the spread | Each transition's weights are its own times $\mu^i$; its shape and field are unchanged to rounding; no edge at the inner joints; every patch within FreeCAD's degree limit |
| `test_oml_loft_corners_past_the_middle_refused` | A rounded rectangle whose corner arc passes a side's midpoint | Refused, naming the span |
| `test_oml_ellipse_span_is_the_definition`, `test_oml_ellipse_run_is_the_definition` | An ellipse ahead of and behind eleven sections, leaving straight and at angles of 60° and −30° with curvatures; eleven runs of spans, with blank stations, points, spiral corners and free-form stations | Every patch within 10⁻¹⁴ m of the surface its stations define where the body leaves straight, and within 2 × 10⁻⁷ m otherwise; no edge along the body but at a square corner |
| `test_oml_ellipses_loft_to_ellipses`, `test_oml_ellipse_keeps_its_own_parameter` | Two ellipses that leave straight; an ellipse beside a rectangle with four different corners | Every section an ellipse within 10⁻¹²; the ellipse cut at the rectangle's proportions by length and not reshaped |
| `test_oml_ellipse_normal_within_its_limit` | Three ellipses, the thinnest ten to one, with an angle and a curvature set | The polynomial normal within 10⁻⁶ of the true one between cuts |
| `test_oml_ellipse_differing_sides_refused`, `test_oml_ellipse_beside_a_side_the_corners_use_up` | An ellipse with four different sides; one beside rectangles with no straight part on a side | Refused, naming OQ-DES-OML95; built beside one such rectangle, and refused, naming OQ-DES-OML100, between one and a rectangle that has the straight part |
| `test_oml_ellipse_body_is_one_valid_solid`, `test_oml_ellipse_cap` | Ten bodies with an ellipse; an ellipse with a round, an edge and a sharp cap | Each is one valid closed solid, of the volume its patches bound; a cap where the body leaves at an angle is refused, naming OQ-DES-OML96 |
| `test_oml_ellipse_between_round_stations_is_openvsps`, `test_oml_ellipse_export_holds_the_tolerances` | Spans from an ellipse to an ellipse, a circle, a rounded rectangle and a polygon, exported | Between round sections the stations go out as they are; every body within the tolerances of §3.8 |
| `test_oml_loft_shares_by_averaged_length` | Today's nose and tail spans | Each piece's range of $v$ is its two stations' lengths averaged, over the sum, and equal on both stations |
| `test_oml_loft_point_patches_are_the_defining_formula` | Spans from a point station to a rounded rectangle and to a circle, pointed and blunt, with the point's sides equal and differing | Every patch equals the span's defining formula of §3.3 item 10, evaluated independently, to rounding, at a degree within FreeCAD's limit |
| `test_oml_loft_blunt_tip_one_curvature` | Blunt tips (angle ±90°) with the point's sides equal, with their strengths differing, and with their curvatures differing, opposite sides equal | Close to the point the two principal curvatures tend, at every $v$, to $K_y/(S_y^2\ell)$ and $K_z/(S_z^2\ell)$ |
| `test_oml_loft_patch_degree_within_limit` | Every span of today's nose and tail | Every patch's degree around the body and along it is at most FreeCAD's `MaxDegree`, 25 |
| `test_oml_render_writes_every_view` | Today's nose definition | One non-empty image per view of §7.1, each labeled with its file, `U` and comb scale |
| `test_oml_definition_valid_file_reads` | A valid three-station nose definition | Reads with its name, stations in order, each section's values and its mirror plane |
| `test_oml_definition_controls_both_and_all_sides_expand` | Controls written once under `both` and `all_sides` | Each direction's and side's control holds the written value |
| `test_oml_definition_strength_and_slew_default_where_angle_set` | A side that writes `angle_rad` only | Strength 1 and slew 0 are filled in |
| `test_oml_definition_absent_controls_are_unset` | A station with no control written on a side | That side's control is blank |
| `test_oml_definition_side_table_overrides_all_sides_key_by_key` | An `all_sides` table and a side table setting one key | The side table's key overrides; the other keys keep the `all_sides` values |
| `test_oml_definition_corner_values_per_corner` | A rounded rectangle with a different radius at each corner | Each corner holds its own radius |
| `test_oml_definition_angles_in_radians_not_degrees` | An angle written as π/2 | Read as π/2 rad, not converted |
| `test_oml_definition_read_names_the_file` | An invalid file on disk | Refused, the error naming the file |
| `test_oml_definition_file_level_invalid_value_named` | Each file-level field with an invalid value | Refused, naming the field and no station |
| `test_oml_definition_duplicate_station_name_refused` | Two stations with the same name | Refused, naming the field `name` and the station |
| `test_oml_definition_spiral_needs_limits` | A spiral section without its limits, then with them; and one with an invalid corner radius | The first refused naming `limits`; the second reads as a spiral rounded rectangle; the third refused naming the station and `section.corner_radius_m` |
| `test_oml_definition_written_compactly` | A definition written back | Controls shared by every side are written once; defaults (continuity 0, no keystone) and removed fields are not written |
| `test_oml_definition_write_never_overwrites` | Writing to a new path, then to the same path | The file reads back equal; the second write is refused |
| `test_oml_corner_spread_spans_zero_to_one` | The quintic corner spread at 0, ½ and 1 | 0, ½ and 1 |
| `test_oml_corner_spread_flat_to_second_order_at_ends` | The spread near each end and at the middle | Rises as 10h³ from each end; slope 1.875 at the middle |
| `test_oml_corner_spread_outside_unit_interval_refused` | The spread outside [0, 1] | Refused |
| `test_oml_rounded_rectangle_closed_and_tangent_continuous` | A rounded rectangle's segments | Each ends where the next starts, with the same tangent |
| `test_oml_rounded_rectangle_starts_at_right_midpoint_and_runs_down` | A 100 mm rounded rectangle | The first segment starts at the right side's middle, running down, its normal outward |
| `test_oml_arc_rational_quadratic_is_the_arc` | A corner arc's rational quadratic, sampled | Every point at the arc's radius from its center, to 10⁻¹⁴ |
| `test_oml_circle_is_a_rounded_rectangle_with_zero_sides` | A circle built as a section | Eight straight half sides of zero length; every point at the radius |
| `test_oml_ellipse_exact` | A 100 mm × 60 mm ellipse | Every point on the ellipse, the end curvatures exact, the perimeter equal to Ramanujan's to 10⁻⁹ |
| `test_oml_skewed_section_not_square_at_its_plane` | A rounded rectangle with skew 0.2 | Not square to its mirror plane, by more than 0.01 rad |
| `test_oml_corner_past_side_midpoint_refused` | A corner radius reaching past a side's midpoint | Refused, naming the station and the corner |
| `test_oml_spiral_setback_past_midpoint_refused` | A spiral section whose corners' setbacks overlap along a side | Refused, naming the station, the corner and the midpoint |
| `test_oml_bezier_spline_smooth_point_with_kinked_handles_refused` | A `bezier_spline` point marked smooth whose handles are not in line, and one whose handles are in line on the same side (a cusp) | Each refused, naming the station and the point |
| `test_oml_spiral_transition_gentlest_without_arc` | Spiral corners too shallow for an arc, at several turns | Each transition has its length and turn, is monotone in curvature and reaches its peak |
| `test_oml_spiral_section_setback_from_vertex` | A built spiral section | Each transition starts its setback back from its corner's vertex |
| `test_oml_circle_joints_exact_curvature_reproduces_known_values` | The ruled section's curvature between a circle and a square | 1/42.5 mm and 1/10 mm at the ends; the peak 104.78 m⁻¹ |
| `test_oml_circle_joints_proportional_turns_give_the_rectangles_proportions` | A circle divided in its neighbor's proportions (§3.3 item 2) | Its arcs' turns are in the rectangle's pieces' proportions, and join end to end |
| `test_oml_circle_joints_arc_sided_circle_is_the_circle` | The circle divided into arc pieces | As many pieces as the circle's own; joined end to end, tangent-continuous and on the radius |
| `test_oml_circle_joints_short_arc_sides_are_refused_not_monotone` | A circle's half side needing an end slope above 3 | Refused as not monotone |
| `test_oml_joining_rational_spread_is_symmetric_and_uneven` | The fraction of a 90° arc's angle at its rational parameter | 0, ½ and 1 at the ends and middle; 0.23998 at a quarter |
| `test_oml_joining_arcs_of_different_turn_spread_differently` | Two arcs of different turn spread by their own parameters | Their points part by 0.00575 of the arc |
| `test_oml_joining_equal_turns_join_alike_under_both_spreads` | The nose's circle and square, every corner 90° | Both spreads join the same points |
| `test_oml_joining_ruled_loft_edge_does_not_depend_on_shares` | A ruled loft between stations whose sides are not parallel, under several shares | The same edge at its joints whatever the shares |
| `test_oml_joining_ruled_loft_nose_has_no_edge` | The nose's circle-to-square ruled loft | No edge at any joint, to 10⁻⁶ rad |
| `test_oml_joining_section_is_exactly_its_nurbs_form` | A section and its NURBS form | Equal to 10⁻¹⁵ m |
| `test_oml_export_first_station_lofts_from_its_l_controls` | The first station exported | Its controls are written to OpenVSP's left (L) fields, the right flags off |
| `test_oml_export_last_station_lofts_from_its_l_controls` | The last station exported | As the first |
| `test_oml_export_positions_are_fractions_of_the_length` | Today's nose exported | Station positions written as fractions of the body's length, 0, 0.06, 0.5 and 1 |
| `test_oml_export_curvature_alone_holds_when_rebuilt` | Five circles 20 mm apart, a curvature of 0.2 set and the direction blank at both ends, exported, rebuilt twice in OpenVSP and reopened | The same surface each time within 10⁻⁹ m |
| `test_oml_export_curvature_alone_writes_the_found_direction` | The same circles, and four rounded rectangles whose centers move across and up the body | OpenVSP's surface leaves the middle of each side of both ends within 0.05° of the direction the loft finds |
| `test_oml_export_unset_controls_carry_only_their_flags` | A station with blank controls exported | Only the flags are written, no value |
| `test_oml_export_spiral_as_cubic_edit_curve` | A spiral section exported | A cubic `EDIT_CURVE`, symmetry off, every point smooth, its segment ends at the side midpoints |
| `test_oml_export_holds_every_value` | Today's nose exported to a file | The file is written; the export reads it back and checks every value before returning |
| `test_oml_export_rounded_rectangle_corners_land_where_named` | Corner radii differing by corner, exported | Each radius lands on the corner it names |
| `test_oml_export_clamped_value_refused` | A station offset larger than the body is long | Refused on reading the file back, naming the station and the field OpenVSP clamped |
| `test_oml_import_reads_flags_not_unset_values` | A `.vsp3` with an unset control holding OpenVSP's solved value | The control imports blank |
| `test_oml_import_ellipse_round_trips` | An ellipse station exported and imported | The definition comes back equal |
| `test_oml_import_today_model_symmetric_about_its_planes` | Today's `.vsp3` with its mirror planes | The nose imports with 4 stations and three planes, the tail with 2 and one |
| `test_oml_render_refuses_nonpositive_u` | A render at `U` ≤ 0 | Refused, naming the unit size |

### Geometry Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_solid_valid_at_each_U` | Today's nose and tail, at the sweep's `U` values | A closed, valid solid at each |
| `test_oml_solid_mirror_symmetric` | Today's nose and tail | Each mirrored point lies on the solid's surface, at every specified plane |
| `test_oml_solid_converging_duct_with_copy_fused` | Today's tail as a duct converging on the center plane, with its XZ copy | One closed, valid solid of 870,016.1 mm³ within 0.1 mm³, between the duct's volume and twice it, its symmetric difference with its image in y = 0 below 10⁻⁶ of its volume |
| `test_oml_solid_segments_fused` | `oml44_segments.csv`'s round duct with its XZ copy and the body of revolution starting inside its end | One closed, valid solid of 1,480,059.5 mm³ within 0.1 mm³, symmetric about y = 0 as above |
| `test_oml_solid_segments_fused_without_copy` | The same without the duct's copy | One closed, valid solid, larger than the body of revolution alone and smaller than with the copy |
| `test_oml_solid_segments_that_do_not_meet_kept_apart` | The body of revolution moved 100 mm aft, clear of the duct | One compound of 2 valid, closed solids whose volume is the two segments' built alone |
| `test_oml_solid_copies_that_do_not_meet_kept_apart` | Today's tail 60 mm off the center plane with its XZ copy | 2 valid, closed solids of 1,186,335.1 mm³, symmetric about y = 0 ([oml63_disjoint_bodies.csv](../data/oml63_disjoint_bodies.csv)) |
| `test_oml_solid_placed_segments_move_rigidly` | Today's nose as a body moved and turned about all three axes and a pod placed in its frame | Each solid of the nose's volume (10⁻¹²), and every point of the unplaced solid, moved by the segment's composed placement, on it within 10⁻⁹ mm |
| `test_oml_solid_round_run_same_as_loft` | The body of revolution built round and lofted | Valid; volume 1083833.8 mm³; fewer faces; no symmetric difference |
| `test_oml_solid_round_run_reaches_sphere` | A 100 mm sphere as a round run of 16 spans, points at the ends | Valid; every sampled surface point within 0.0075 mm of the sphere |
| `test_oml_revolved_solids_exact` | A circle's half, an ellipse's, and a circle swept into a ring, level and tilted | A sphere, a spheroid and two rings: each one valid solid of the exact volume within 10⁻⁹ of it, with no planar face |
| `test_oml_revolved_solid_on_openvsp_surface` | Each body of the outline test, in FreeCAD and in OpenVSP | Every point of OpenVSP's surface within 2.1 × 10⁻⁴ of the largest radius of the solid |
| `test_oml_airfoil_solids_exact` | Each exact airfoil's half, and swept into a tilted ring | One valid closed solid of the volume its outline sweeps within 10⁻⁹ of it; a half with a blunt trailing edge refused |
| `test_oml_pod_solid_is_spans_revolved` | A pod 4 m long of fineness 5 | One valid closed solid; every sampled surface point on the spans revolved within 10⁻¹² m; volume the spans' exact one within 10⁻⁹ of it |
| `test_oml_pod_solid_on_openvsp_surface` | The same pod in FreeCAD and in OpenVSP | Each surface within 1.6 × 10⁻⁴ m of the other, both ways |
| `test_oml_ellipsoid_solid_on_equation` | An ellipsoid of radii 1, 0.5 and 0.3 m | One valid closed solid; every sampled surface point on the equation within 10⁻¹² of the radius; from $x$ = 0 to 2 m |
| `test_oml_solid_capped_round_run_same_as_loft` | The body of revolution with an edge, a sharp and a round cap behind, built round and lofted | Each one valid solid with the lofted volume within 10⁻⁸, fewer faces and no symmetric difference ([oml65_round_caps.csv](../data/oml65_round_caps.csv)) |
| `test_oml_solid_axial_copies_fused` | The tail 20 mm off the axis with three copies about $x$ | One closed, valid solid that a turn of 120° maps onto itself, to 10⁻⁶ of its volume |
| `test_oml_solid_copies_scale_about_origin` | The duct pair at U = 2 | Eight times the volume at U = 1, within 10⁻⁶ |
| `test_oml_section_square_at_mirror_planes` | Sections at stations along the body | The section's tangent meets each mirror plane square, to the tolerance |
| `test_oml_rounded_rectangle_corner_exact` | A rounded-rectangle station | Corner curvature equals the reciprocal of the corner radius along the arc; sides have zero curvature |
| `test_oml_no_curvature_overshoot` | Today's nose, sections every 1 mm along its length | No section curvature exceeds the largest its two neighboring cross-sections contain |
| `test_oml_loft_no_edge_at_joints` | Ruled lofts from the 100 mm square to keystones 0.4 and 0.3, and from the 85 mm circle to each, built in FreeCAD | The normal from FreeCAD's own first derivatives is continuous across every seam to rounding |
| `test_oml_loft_station_continuous_across_spans` | A rounded rectangle and a circle each between two spans, under each setting of their controls, built in FreeCAD | At one point the two faces agree in point, first and second derivative and normal to rounding, though they differ at equal $v$; the sewn shell is valid with only its end edges free |
| `test_oml_loft_keeps_shared_symmetry` | Spans between stations sharing mirror planes or rotations, two circles among them, every control set | Each section, mapped by every symmetry both stations share, lies on itself; between two circles, every section is round (§3.4 item 7) |
| `test_oml_loft_blank_run_keeps_run_symmetry` | Today's nose with its 85 mm circle's controls blank, at C2 | The body keeps its three mirror planes exactly; the span between the two circles is out of round by 0.157 mm within 5 %, not forced round ([oml42_run_symmetry.csv](../data/oml42_run_symmetry.csv)) |
| `test_oml_lengthwise_freedom_counts` | The settings of [oml57_freedom.csv](../data/oml57_freedom.csv) | The free parameters and the spans they touch are the file's |
| `test_oml_lengthwise_meets_conditions_at_unequal_spans` | Runs of very unequal spans | Every station, set value and stated continuity met to rounding |
| `test_oml_lengthwise_reversed_run_is_the_same_curve` | A run and the same run from the other end | The same curve |
| `test_oml_lengthwise_moves_with_the_body` | A run moved as a whole, spans up to 1000:1 | The curve moves with it; the weights on the points sum to zero |
| `test_oml_loft_blank_controls_exact` | Bodies with each kind of blank station | Every patch equals the weighted sums evaluated directly, to rounding |
| `test_oml_loft_set_controls_need_no_solve` | Today's nose and tail | No run is solved |
| `test_oml_loft_blank_run_no_edge_at_joints` | Bodies with blank stations at C1 and C2 | No crease along a joint or across a station |
| `test_oml_loft_circles_agree_with_openvsp_where_nothing_is_free` | Circles with every control set, or every station C0, built in OpenVSP | The two surfaces agree within OpenVSP's own approximation of a circle |
| `test_oml_loft_freedom_report_names_run_and_side` | A body with free spans | Each record names its side and stations, its free parameters, the spans they touch and the distances |
| `test_oml_loft_blank_run_above_degree_limit_refused` | A blank run above degree 25 | Refused, naming the span |
| `test_oml_loft_blank_span_running_backward_refused` | A solved span whose surface runs backward | Refused, naming the span |
| `test_oml_loft_square_corner_beside_blank_side_closes` | A 100 mm square to an 80 mm square, square corners, the top and bottom of both at −5° and the sides blank | The sides meet at each corner all along the span; no section crosses itself; the blank sides' scaling reported |
| `test_oml_loft_square_corner_in_blank_run_no_fold` | Blank runs whose middle station has square corners and others rounded ones | No gap at a corner and no section crossing itself |
| `test_oml_loft_square_corner_found_second_derivatives_differ_refused` | Three squares with square corners, the middle one's top and bottom set, the rest blank | Refused, naming the station, the sides and OQ-DES-OML71 |
| `test_oml_loft_square_taper_blank_is_a_frustum`, `test_oml_solid_square_taper_blank` | A 100 mm square to an 80 mm square, square corners, every control blank | An exact frustum; one valid closed solid of 813,333.3 mm³ |
| `test_oml_solid_blank_controls_valid` | Bodies with each kind of blank station, built in FreeCAD | Each one valid closed solid |
| `test_oml_solid_round_run_with_blank_controls` | A round run with blank controls, open and capped | One valid closed solid of the lofted body's volume |
| `test_oml_loft_free_form_span_joins_equal_t` | Today's tail's two end stations written as `bezier_spline`s with every control set, angle and curvature zero; today's nose with its first 100 mm square written by hand as a 12-segment `bezier_spline` whose `t` is OpenVSP's layout of the rounded square | The tail span is within 0.001 mm of OpenVSP's surface of the same stations (measured 0.0000 mm); the hand square's span to the identical square is within 0.003 mm and 0.1° of today's exact nose (measured 0.0027 mm and 0.07°) ([oml34_edit_curve_layout.csv](../data/oml34_edit_curve_layout.csv), [oml34_hand_authored.csv](../data/oml34_hand_authored.csv)) |
| `test_oml_loft_free_form_refuses_unmeasured_neighbor` | A `bezier_spline` station next to a spiral rounded rectangle, and one whose four sides carry different controls | Each is refused, naming the span |
| `test_oml_loft_blank_two_sided_station_is_local` | Today's nose with its 85 mm circle replaced by the export's 48-segment `bezier_spline` of it and its first 100 mm square blank at C2 | One valid closed solid with no crease across the square; the square's solved controls are those recorded (angle 4.292°, and toward the circle strength 1.2998 and curvature −0.2684; toward the end the strength times the ratio of the two spans' lengths and the curvature times its square); the span beyond the square is unchanged within 0.0001 mm ([oml34_two_sided.csv](../data/oml34_two_sided.csv)) |
| `test_oml_loft_blank_two_sided_station_builds` | The same body, built in FreeCAD | One valid closed solid with no edge across the square |
| `test_oml_loft_control_set_toward_one_neighbor_no_crease`, `test_oml_lengthwise_control_set_toward_one_neighbor_carries` | Today's nose with its 85 mm circle at C2 and set toward one neighbor only; the weights of such a station | The value holds toward the other neighbor too, and the surface does not turn at the station (it creased by 24° before 2026-12-18) |
| `test_oml_free_form_rectangle_laid_out_as_openvsp`, `test_oml_free_form_circle_even_in_angle` | A rounded rectangle without keyed corners; a circle beside a `polygon` | Each joint is at the $t$ OpenVSP's surface has it at; the circle's joints are even in angle |
| `test_oml_free_form_patches_meet_and_equal_the_definition` | Polygons, splines, square corners and circles in nine bodies, with every control set, blank, or differing by side on the neighbor | Neighboring patches share their edge, and every patch is its definition's surface, within 10⁻¹⁴ m |
| `test_oml_loft_tip_beside_free_form`, `test_oml_solid_tip_beside_free_form` | A pointed, a blunt and a blank tip to each free-form type | Degree 7 around at most, the defined surface within 10⁻¹⁴ m, and one valid closed solid |
| `test_oml_loft_flat_tip_beside_free_form_refused` | A blunt tip and a `polygon` on one plane, the body leaving both along it | Refused, naming the span as flat |
| `test_oml_free_form_quintic_speed_matches_to_second_order`, `test_oml_free_form_steep_quintic_refused`, `test_oml_free_form_zero_handle_refused_only_where_normal_needed` | Cubic segments, one doubling back and one with a handle of zero length | The quintic matches the speed to second order at both ends; the one not positive is refused, naming the station; a zero handle is refused only with an angle, slew or curvature set |
| `test_oml_free_form_sharp_point_shares_direction`, `test_oml_free_form_cusp_refused_naming_point` | A square `polygon` with its sides at an angle; a `polygon` with a spike of no width | Both sides leave the vertex along the shared direction; the cusp is refused, naming the station and the point |
| `test_oml_free_form_export_near_openvsp_and_exact`, `test_oml_free_form_export_one_valid_solid` | Today's tail with 8 stations added and today's nose, as the export writes them, each also with its own end stations kept | Each is within 0.025 mm (tail) or 0.03 mm (the others) of OpenVSP's surface of the stations; the tail is within 0.09 mm and the nose within 0.005 mm of today's exact body; each builds as one valid closed solid |
| `test_oml_plane_section_lies_on_the_loft` | A plane's section of today's nose and tail inside their last spans, as the export draws it | 48 cubics whose ends are on the loft, and whose middles are within 0.01 mm of it |
| `test_oml_t_tool_rule_g_joins_corner_to_corner` | Today's tail with its 100 mm × 100 mm station written as a 12-segment `bezier_spline`, labeled by the tool against the 30 mm × 60 mm station, every control blank | No point moves; the corner's knots are labeled 0.333 to 0.833 in the first quarter, within 0.001; the loft is within 0.08 mm and 1.7° of the exact loft (measured 0.072 mm and 1.6°) ([oml38_t_tool.csv](../data/oml38_t_tool.csv)) |
| `test_oml_t_tool_sharp_knot_takes_bisector` | A 30 mm × 60 mm rectangle and a 100 mm square, each written as a `polygon`, labeled by the tool against the 30 mm × 60 mm rounded rectangle with 10 mm corners | Each vertex labeled $t = q + 0.5$ in its quarter $q$, the middle of the neighbor's corner, to 1e-9 |
| `test_oml_t_tool_knot_facing_stretch_takes_middle` | A 30 mm × 60 mm rectangle written as a `polygon`, labeled by the tool against the same rectangle with each corner cut by a 10 mm chamfer | Each vertex labeled the $t$ of its chamfer's middle, to 1e-9; no fallback to rule L reported |
| `test_oml_t_tool_corner_facing_sharp_point_straddles_it` | A 100 mm square with 10 mm corners written as a `bezier_spline` with knots at each arc's ends and middle, labeled by the tool against a 30 mm × 60 mm `polygon` | Labels strictly increasing; each arc's middle labeled the vertex's $t$, its ends on either side of it by length fraction to the quarter points (polar angles 59.1° and 67.3° to 0.1°); no fallback to rule L reported |
| `test_oml_t_tool_falls_back_to_rule_l` | Today's nose with its first 100 mm square written as a 12-segment `bezier_spline`, labeled by the tool against the 85 mm circle | The tool says it used rule L, naming the station; no point moves; the first corner starts at its length fraction, $t$ = 0.4179; the span from the circle is within 0.03 mm of today's exact nose (measured 0.018 mm) ([oml62_neighbor_weight.csv](../data/oml62_neighbor_weight.csv)) |
| `test_oml_t_tool_converts_hermite_spline` | A `hermite_spline` through 16 points of a 100 mm square with 10 mm corners, labeled by the tool | Written back as a `bezier_spline` whose curve equals the original's to rounding, every point smooth, and the tool says so, naming the station ([oml40_hermite_t.csv](../data/oml40_hermite_t.csv)) |
| `test_oml_t_tool_weighs_two_neighbors` | The same station labeled at weights 0, ¼, ½ and 1; with no weight, 1.5, −0.1 and not a number; an end station given a weight | Each label is the weighted mean of the two neighbors' to rounding and the quarter points stay; each wrong or missing weight is refused, naming the station |
| `test_oml_t_tool_unmeasured_and_unlabeled_refused`, `test_oml_t_tool_round_neighbor_by_normal`, `test_oml_t_tool_ellipse_neighbor_by_normal`, `test_oml_t_tool_ellipse_neighbor_by_length`, `test_oml_t_tool_superellipse_neighbor_by_normal`, `test_oml_t_tool_concave_superellipse_by_length` | A circle to be labeled; a point as the neighbor; a `polygon` with no point at $t$ = 1 beside a circle; a smooth spline beside a circle and beside an ellipse; a rectangle beside an ellipse | Each of the first three refused, naming the station; the spline's knots go to the points of the circle and of the ellipse with their normals, and the rectangle's corners to the ellipse's points at the same fraction of the quarter's length |
| `test_oml_t_tool_command_writes_a_new_file` | The command run on a definition file | A new file holds the labels, which are also printed; an existing file is never written over |
| `test_oml_free_form_handle_outside_its_box_as_openvsp` | A `bezier_spline` with handles outside its width and height | Read and written back equal, and the same curve as OpenVSP's |
| `test_oml_loft_square_corner_patches_exact_and_closed` | The same square span, square corners, θ = −5° and −11.31°, measured on its patches | Eight patches, the corner pieces dropped; every patch within 10⁻¹⁵ m of the definition and of its neighbors; every side within 10⁻⁹ m of its own flat wrap |
| `test_oml_loft_square_corner_shared_direction_closes` | A 100 mm square to an 80 mm square 50 mm on, square corners, θ = −5° at both stations, and the same at the straight taper, −11.31°, built in FreeCAD | One valid closed solid each; every side within 10⁻⁹ m of its own flat wrap; at −11.31° the exact frustum, its volume within 10⁻⁹ of 406 666.7 mm³ ([oml59_square_corner.csv](../data/oml59_square_corner.csv)) |
| `test_oml_loft_square_to_rounded_corner_no_fold` | A 100 mm square with square corners to an 80 mm square with 10 mm corners, θ = −5° and −10° | One valid closed solid each, no section across the body crossing itself |
| `test_oml_loft_square_corner_equal_speeds` | The same square span with the top and bottom at −2° and the sides at −5° | Builds, with strengths 0.9984 and 1.0016 used and each change reported naming the station and the side; the sides within 0.003 mm of the surface with the strengths as set ([oml59_sharp_point_cases.csv](../data/oml59_sharp_point_cases.csv)) |
| `test_oml_loft_square_corner_on_mirror_plane_refused` | A square station with square corners under the diagonal plane | Refused, naming the station and the plane |
| `test_oml_loft_square_corner_differing_second_derivatives_refused` | The square span with the top and bottom at −2°, the sides at −5° and every curvature 0.5 | Refused, naming the station and the two sides and OQ-DES-OML71 |
| `test_oml_loft_cusp_refused` | A `bezier_spline` station with a cusp, a point whose handles lie on one line on the same side, and a set angle | Refused, naming the station and the point |
| `test_oml_loft_sides_the_corners_use_up` | A 100 mm × 80 mm section with 40 mm corners, joined to a circle and to one like itself | Eight patches, none narrower than 5 mm, meeting without a crease; the middles of the right and left sides are where the corners meet |
| `test_oml_loft_side_at_one_station_only_refused` | The same section joined to a rounded rectangle with straight sides, in either order | Refused, naming the side and OQ-DES-OML100 |
| `test_oml_loft_slew_flat_sides_and_corner_move` | A 10° slew at both stations of a span between two 100 mm squares with 10 mm corners, built in FreeCAD | Side panels flat (curvature across them zero); corners moved outward by 0.32 mm within 0.01 mm ([oml20_slew.csv](../data/oml20_slew.csv)) |
| `test_oml_loft_slew_parallel_to_plane_keeps_it` | Equal right and left slews of 10° under the mirror plane y = 0, built as one cell and reflected | A closed, valid solid, symmetric about y = 0 to 10⁻¹² m |
| `test_oml_loft_slewed_body_copy_builds` | A body slewed on its right side only, no mirror planes, its axis 0.2 m from y = 0, with a mirrored copy in y = 0 | The body and its copy build and fuse to one valid solid |
| `test_oml_solid_end_caps_exact` | A body closed at each end by OpenVSP's edge, sharp and round caps, built in FreeCAD | Each cap's face equals its construction (§3.3 item 12) to rounding at sampled points, meets the body along the end section, and the solid is closed and valid |
| `test_oml_solid_flat_cap_planar` | A body whose first and last stations are rounded rectangles closed flat, built in FreeCAD | Each end is one planar face per symmetry cell, in its station's plane, bounded by the station's section; the solid is closed and valid |
| `test_oml_point_span_solid_closes` | Spans from a point, pointed and blunt, built in FreeCAD and closed by a planar face at the neighbor | A valid closed solid, its volume equal to the divergence-theorem integral of the defining formula to within 10⁻⁹ of its value |
| `test_oml_equivalence_compgeom_measures_one_body` | Today's `.vsp3`, which holds the nose and the tail | `CompGeom` on each body alone gives that body's own volume |
| `test_oml_equivalence_today_nose_tail` | Today's `.vsp3`, an authored file, and the OML built from each committed definition, nose and tail | The §6 report is written with every measure finite; OpenVSP lies within 0.012 mm of each station's exact section both ways, the cubic circle's own error; volume and wetted area agree within 1 %; the verdict is pass, each body within the tolerances at the stations (0.02 % of its size) and in volume and wetted area (0.5 %), the between-stations distance and angle not judged, since the file is authored |
| `test_oml_equivalence_tolerances_scale_with_body` | Today's tail at `U` = 1 and 2 | Every distance tolerance doubles; the angle and the relative tolerances are unchanged |
| `test_oml_equivalence_reports_normal_angle` | Today's tail definition exported with no stations added | The largest angle between the normals on the check's grid is 21.4° within 0.5°, and the pole of the flat end cap is skipped ([oml62_angle_peak.csv](../data/oml62_angle_peak.csv); the denser grid of [oml24_loft_fit.csv](../data/oml24_loft_fit.csv) reads 22.7°, and the peak search of [OQ-DES-OML62](#open-questions) 24.7°) |
| `test_oml_equivalence_finds_angle_peak_between_samples` | Today's tail definition exported with no stations added | The searched largest angle exceeds the grid's, is 24.71° within 0.3°, at x = 219 mm within 3 mm, from searched points ([oml62_angle_peak.csv](../data/oml62_angle_peak.csv)); the verdict is fail, the between-stations distance and the angle failing, since the file is exported with no stations added |
| `test_oml_export_tail_holds_with_added_stations` | Today's tail with 8, 9 and 12 stations added | Within 0.115, 0.1 and 0.052 mm and 2.5°, 3° and 2.1° of the solid; 8 is over the 0.1 mm tolerance and 9 is not |
| `test_oml_export_pentagon_holds_with_added_stations` | A pentagon joined to a rounded rectangle, 6 stations added | Within 0.1 mm and 1.5° |
| `test_oml_export_holds_where_the_coverage_review_found_it_did_not` | Between circles, a circle and a pentagon with a curvature and a blank direction, and a section of two square and two round corners | Each held to both tolerances by the stations chosen, 10 or fewer a span |
| `test_oml_export_nose_needs_no_station` | Today's nose, its counts chosen | None added; within 0.022 mm and 0.4° |
| `test_oml_export_command_writes_a_file_that_passes` | Today's nose definition, exported by the command | The file and its report are written; the verdict is pass |
| `test_oml_export_chooses_the_fewest` | A circle joined to a rounded rectangle, its count chosen | It holds both tolerances, and one station fewer does not |
| `test_oml_equivalence_authored_file_no_between_verdict` | One report of today's tail, every measure at its tolerance but the between-stations distance (2.3 mm) and angle (24.7°), judged as authored and as exported; the same with those two at their tolerances | Authored passes; exported fails, naming exactly the two measures both ways; at the tolerances, exported passes |
| `test_oml_loft_patch_normal_is_exact` | Interior points of every patch of today's nose | `loft.patch_normal` is the unit cross product of the patch's exact first derivatives |
| `test_oml_equivalence_compgeom_ignores_file_tessellation` | Today's `.vsp3` with the tail's points around set to 17, and as committed | The check's volume and wetted area are the same for both, `CompGeom` having run at 401 points around |
| `test_oml_equivalence_kind_whole_surface` | A pod 4 m long of fineness 5, an ellipsoid of radii 1, 0.5 and 0.3 m, and a tilted ring of a 2 m by 0.4 m ellipse, 4 m across, and a spindle of two cones 1 m across, each exported | The report names the kind, has no at-stations or between-stations measures, and gives the whole surface both ways with where its largest distance lies; OpenVSP's surface lies 0.157 mm from the pod's solid, 0.187 mm from the ellipsoid's 0.485 mm from the ring's and 0.098 mm from the spindle's, within 2 %; the poles, and the ring's front and rear edges, are skipped by the angle; the verdict is pass, against tolerances of 0.32, 0.2, 0.9 and 0.2 mm, the spindle's crease included |
| `test_oml_equivalence_kind_sizes` | The same pod at `U` = 1, the ellipsoid at `U` = 2, and the tapered Cobra of `test_oml_cobra.py` | Sizes of 1.6 m, 2.0 m and 1.2 m; the Cobra's at-stations tolerance is 0.02 % of its size |
| `test_oml_equivalence_kind_surface_judged_at_stations_tolerance` | A pod's report with the surface distance at its at-stations tolerance, and at 1.5 times it, judged as exported and as authored | At the tolerance, pass for both; over it, fail for both, naming the surface both ways; no at-stations verdict is given |
| `test_oml_cobra_solid_is_formula` | The sixteen Cobras above, built in FreeCAD | One valid closed solid each; points, extent and volume the formula's |
| `test_oml_cobra_trimmed_volume` | A creased Cobra cut in half at its mirror plane | Half the whole's volume within 0.04 % |
| `test_oml_equivalence_cobra_fails_at_its_nose` | OpenVSP's default Cobra, exported | Fails, the largest difference both ways in OpenVSP's first span; listed as approximated with its fit's errors; volume and area of half a sphere and a cylinder |
| `test_oml_equivalence_wider_aft_cobra_fails_along_its_aft_body` | A Cobra wider aft than at its nose | Fails along its aft body as well, by $4.6 \times 10^{-4}$ of the size within 15 % |
| `test_oml_loft_patches_are_the_defining_formula` | Today's spans | Each patch equals the span's formula, evaluated independently with the controls spread by the quintic, to rounding |
| `test_oml_two_spans_square_is_parameterized_differently_in_each_span` | A square between two spans | Its half sides' end slopes differ between the spans (§3.3 item 5) |
| `test_oml_two_spans_patches_are_the_span` | The two spans' patches built in FreeCAD | Equal to the spans' formula, to 10⁻¹⁵ m |
| `test_oml_two_spans_faces_agree_across_the_station_at_one_point` | The two faces meeting at the square | Same point, first and second derivative and normal there |
| `test_oml_two_spans_sew_into_a_shell_open_only_at_its_ends` | The two spans sewn in FreeCAD | A valid shell of 24 faces, open only at its two ends |
| `test_oml_two_spans_without_square_controls_have_no_seam_edge` | The two spans with the square's angle and curvature set to zero | No edge across any seam, to 10⁻¹⁰° |
| `test_oml_circle_stations_circles_in_one_layout_loft_to_circles` | Two circles divided alike | Every section between them round to 10⁻¹⁵ m, with no overshoot |
| `test_oml_circle_stations_circles_in_two_layouts_go_out_of_round` | Two circles divided differently | Out of round by 0.2154 mm, overshooting by 0.096 (why §3.3 item 3 gives them one layout) |
| `test_oml_circle_stations_circle_has_different_joints_on_its_two_sides` | A circle between two spans | Its joints differ on its two sides, sharing only the four side midpoints |
| `test_oml_circle_stations_faces_agree_across_the_circle_at_one_point` | The two faces meeting at that circle | Same point, first and second derivative and normal |
| `test_oml_circle_stations_spans_under_the_rule_keep_shared_symmetry` | Spans between circles under §3.3 item 3 | Every symmetry the stations share is kept |
| `test_oml_circle_stations_circles_in_two_layouts_break_shared_symmetry` | Two circles in two layouts | Left-to-right symmetry kept, top-to-bottom and the quarter turn broken |
| `test_oml_circle_stations_sew_without_splitting_into_a_shell_open_at_its_ends` | Spans through a circle sewn in FreeCAD | A valid shell, the circle's edges split at both sides' joints by sewing alone |
| `test_oml_circle_joints_zero_length_sides_matched_ridge_is_unbounded` | A circle whose half sides have zero length, speed made continuous | The ruled loft's curvature grows without bound toward it (why item 2 gives no piece zero length) |
| `test_oml_circle_joints_arc_sides_matched_has_no_edge_or_ridge` | A circle in its neighbor's proportions, speed continuous | No ridge beyond the rectangle's corner and no edge at its joints |
| `test_oml_joining_matched_ruled_loft_built_in_freecad_has_no_edge` | The matched and own-form ruled lofts built in FreeCAD as exact patches | The matched one has no edge across any seam; the own-form one has one above 1° |
| `test_oml_joining_section_built_in_freecad` | A section built in FreeCAD as rational Bézier curves | FreeCAD's points and curvature equal the section's |
| `test_oml_skewed_section_matches_openvsp` | A skewed rounded rectangle against OpenVSP's | OpenVSP's lies on it: exactly on the sides, within its cubic arc approximation on the corners |
| `test_oml_vsp_nose_edge_replica_turns_at_the_corner_junction` | A replica of OpenVSP's nose loft | It turns at the corner's junction, at $t$ = 0.4, by the edge measured in §1.1 |
| `test_oml_vsp_nose_edge_replica_has_no_ridge_inside_pieces` | The same replica | No ridge inside a piece beyond the square's corner |

### Sweep Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_cowl_builds_at_each_U` | One cowl of each kind at each swept `U`, built on the new OML | The cowl builds and passes its existing checks ([cowl.md](cowl.md)) |
| `test_oml_cowl_offsets_not_refused` | Each kind of cowl at each swept `U`, its cell body sectioned at its first, middle and last stations | Each section is one loop, and its exact erosion by the wall thickness (Integration) is not refused and gives at least 400 points |

---

## References

| Reference | Relevance |
| --- | --- |
| [oml_loft.md](../algorithms/oml_loft.md) | The loft's mathematics: equal-parameter joining, the curvature of a blended section, exact arcs, compatible cross-sections, mirror planes (§3.7) |
| [cowl.md §1](cowl.md#1-the-openvsp-shape-representation--where-the-surface-comes-from) | OpenVSP's representation: sections, loft controls, the loft's mathematics |
| [OpenVSP 3.50.5 source](https://github.com/OpenVSP/OpenVSP/tree/OpenVSP_3.50.5), `src/geom_core/XSec.cpp` (`SkinXSec::GetRib`, `XSec::GetTanNormCrv`, `XSec::GetBasis`, `FuseXSec::GetScale`, `SkinXSec::ValidateParms`), `src/geom_core/XSecCurve.cpp` (`XSecCurve::Update`), `src/util/VspCurve.cpp` (`CreateRoundedRectangle`, `ToBinaryCubic`) | How OpenVSP evaluates the definition (§2.4) |
| Code-Eli, commit `709ed73`, bundled in OpenVSP's `Libraries/`: `piecewise_general_skinning_surface_creator.hpp`, `piecewise_general_creator.hpp`, `piecewise_binary_cubic_creator.hpp`, `piecewise_cubic_spline_creator.hpp`, `piecewise.hpp` (`round`) | The skinning, the per-span degree rule, the re-approximation and the periodic splines (§2.4) |
| [OpenCASCADE source](https://github.com/Open-Cascade-SAS/OCCT), tags `V7_8_1` and `V8_0_2` and `master` as of 2026-12-06: `BSplCLib.lxx` (`BSplCLib::MaxDegree`), `BSplCLib.cxx` (`FlatBezierKnots`), `Geom_BSplineSurface_1.cxx`, `Geom_BezierSurface.cxx`; [FreeCAD source](https://github.com/FreeCAD/FreeCAD/tree/26.3), tag `26.3`: `src/Mod/Part/App/BSplineSurfacePyImp.cpp`, `BezierSurfacePyImp.cpp`; [FreeCAD 26.3 release notes](https://www.freecad.org/releases/26-3/) | The B-spline degree limit of 25 and where it comes from (§3.3 item 5) |
| [cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra) | The OML's placement in the cowl frame, and the unit convention |
| [cowl.md, OQ-DES-CW37](cowl.md#open-questions) | The offset refusals traced to the §1.1 ridge |
| [freecad_migration.md, UC-9](../architecture/freecad_migration.md) | The use case this module serves |
| [`oml_blank.py`](../../src/Fuselage/freecad/oml_blank.py) | The import this module replaces |
| [`oml_export.py`](../../src/Fuselage/tools/oml_export.py) | Today's OpenVSP API driver, which writes the STEP |
| [`modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3) | Today's OpenVSP model |
