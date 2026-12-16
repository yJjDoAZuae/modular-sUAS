# OML — Design

The OML module produces the outer mold line of the nose and tail as exact FreeCAD solids, at
every unit size `U`, built from a parametric definition that OpenVSP can also read and write. It
is the surface every cowl is cut from ([cowl.md](cowl.md)), and it replaces the current import of
OpenVSP's STEP export.

**Status.** Written 2026-11-29. **Nothing in this document is implemented yet**; the module it
replaces is [`oml_blank.py`](../../src/Fuselage/freecad/oml_blank.py), described in §1. The
decided design is stated as such, and what is not yet decided is an open question.

**Decided 2026-11-30: the OML is built outside OpenVSP, and the STEP export is no longer used.**
FreeCAD builds the OML from its definition (§2, §3). OpenVSP remains a design and analysis tool,
reached through the `.vsp3` in both directions (§4, §5), never through its exported surface. The
reasons are the measured defects of that surface in §1.

**Units.** The OML definition is in OpenVSP model units, which this project fixes as **1 model
unit = 1 m** ([cowl.md §2.1](cowl.md#21-three-consequences-each-of-which-is-a-trap)). The FreeCAD
construction works in **millimeters**, the FreeCAD API's unit, and the conversion happens once,
where the definition is read. Measurements below are in millimeters, at the `U` stated, because
that is how FreeCAD reports them. Curvature is in mm⁻¹; its reciprocal is the radius in mm. Every
conversion and every quantity made dimensionless by writing it relative to something else, such
as the loft's strength and curvature, is listed in §2.5.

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

These refine UC-9 of the [FreeCAD migration architecture](../architecture/freecad_migration.md),
whose "driven OpenVSP path" this makes two-way.

---

## Geometry Structure

One OML definition, read from or written to a `.vsp3`, from which FreeCAD builds the exact solid
that the cowls are cut from. The equivalence check compares the solid with OpenVSP's own
evaluation of the same `.vsp3`. All of it is built except the recorded analysis tessellation
(IP-OML-30; its schema, IP-OML-29, is done), the equivalence check's tolerances and verdicts
(IP-OML-31, IP-OML-16) and the export's generated stations (IP-OML-13, IP-OML-15); until the
tolerances exist the check reports its measures without a verdict. The tolerances are decided, in
proportion to the body (§6, [OQ-DES-OML24](#open-questions)).

```mermaid
flowchart LR
    file["definition file §2.3<br/>(edited by hand)"] <-->|"read / write"| defn["OML definition<br/>stations, cross-sections,<br/>loft controls, mirror planes"]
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

The path it replaced for `cowl_tree` (IP-OML-18). `cowl.py`, the earlier direct port, still takes it:

```mermaid
flowchart LR
    vsp3["cad/modular_sUAS_nose_tail.vsp3"] -->|"tools/oml_export.py"| step["oml/vsp_nose.step<br/>oml/vsp_tail.step"]
    step -->|"oml_blank.surface:<br/>read, repair, symmetrize y = 0,<br/>condition knots"| blank["blank solid"]
    blank -->|"cowl_tree.blank: scale by U"| cowl["cowl_tree"]
```

---

## 1. Why the STEP import is replaced — §1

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
  (decided 2026-12-15, [OQ-DES-OML46](#open-questions)). **Not yet implemented**
  (IP-OML-41 to IP-OML-43). A segment may be a body of revolution, of either of two kinds, a
  round run of circles or a revolved cross-section, each built the same way whether it is one
  segment or the whole body (decided 2026-12-15, [OQ-DES-OML45](#open-questions); §3.9).
- **Stations**: the position of each cross-section along the body axis, in model units.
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
  and the export writes them. Only copies in the model's own frame are held. **Not yet
  implemented** (IP-OML-38 to IP-OML-40); until then the import refuses a model that sets them
  (IP-OML-37).
- **The analysis tessellation**: the number of points around the body (OpenVSP's `Tess_W`) and
  along each span (`SectTess_U`) that OpenVSP's analysis tools facet the surface with. It is not
  part of the shape and drives nothing here: the equivalence tolerances and the stations the export
  adds follow from the body's size (§5, §6), and the facet counts are the analyst's, adjusted in
  OpenVSP as part of the analysis (decided 2026-12-16, [OQ-DES-OML24](#open-questions), which
  superseded the station budget of [OQ-DES-OML26](#open-questions) and
  [OQ-DES-OML28](#open-questions)). The definition records it, the import reads the file's own
  values and the export writes them back, so an analyst's choice survives a round trip; today's
  bodies record the committed `.vsp3`'s. Specified in the schema (IP-OML-29); **not yet
  implemented** in the reader, the import or the export (IP-OML-30).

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

**Implemented** (IP-OML-1 to IP-OML-3: `tools/oml/definition.py` reads and writes it; schema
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
cell's values; the export reflects them to the full set OpenVSP stores. **Not yet implemented**
(IP-OML-56).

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
by 0 m and keeps OpenVSP mirroring the designer's edits. **Not yet implemented** (IP-OML-58).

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
tried but one, a curvature set where the direction is blank, whose meaning is
[OQ-DES-OML33](#open-questions). At a tie the surface depends on which end of the body comes first,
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
  of continuity 2 its curvature tie too, so the export writes those on. A station's
  position is clamped between its neighbors' last-updated positions, so positions must be set in
  order with an update after each.

### 2.5 Units, scales and normalized parameters

The definition mixes lengths, angles and numbers that carry no unit because each is written
relative to something else. This section lists every conversion and every such normalization that
defines the surface, and where each is set. A physical curvature always has a unit, m⁻¹ (mm⁻¹ in
FreeCAD). A quantity named "curvature" without a unit is a multiplier, not a curvature.

**Conversions between unit systems.** A length $x$ written in the definition (m; one OpenVSP model
unit is 1 m) is built in FreeCAD in millimeters, converted once where FreeCAD reads the definition.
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
fractions of the station's width and height (§3.1). OpenVSP's re-approximation tolerance is
relative to the section's size (§2.4, step 1):

$$
\Delta y = k_s\,w, \qquad
\Delta z = k_v\,h, \qquad
(y, z) = (w\,p_y,\; h\,p_z),\ \ p_y, p_z \in [-0.5, 0.5], \qquad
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
`tools/oml/`, the solid in `freecad/oml_solid.py`).

### 3.1 Cross-sections are built from what they mean

Each cross-section type is built as the geometry it names, not as OpenVSP's approximation of
it. **Every type with an exact form is supported; every other type is refused**, by the import
and by the definition file's reader alike, naming the station and the type, rather than
approximated silently ([OQ-DES-OML1](#open-questions), resolved 2026-11-29).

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
| `SUPER_ELLIPSE` | None | \|x/a\|ⁿ + \|y/b\|ⁿ = 1 and OpenVSP's generalizations of it | None exact; deferred (§3.5) | No exact form: refused until §3.5 is implemented |
| `FILE_FUSE` | None | A list of points read from a file | None | No exact form: refused |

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

Every type not in the table, such as `GENERAL_FUSE` and OpenVSP's airfoil types, is refused
until its construction is read from OpenVSP's source and classified here.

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
plane, which the loft refuses since it does not hold the stations' centers. **Not yet
implemented** (IP-OML-40).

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
since a copy reflects the body as built. **Not yet implemented** (IP-OML-60).

**Segments are built each on its own and fused** (decided 2026-12-15,
[OQ-DES-OML44](#open-questions)). Each segment, with its copies, is built as one body is built
above, from its own cell and mirror planes; then all the segments are fused into one solid by
OpenCASCADE's Boolean. Segments may overlap, as OpenVSP's components do; where they meet, the
surface has creases along their lines of intersection, which no mirror plane may cross. Twin round
ducts converging on a body of revolution that starts inside their ends fused to one valid solid
of 55 faces and 1,480,059.5 mm³ ([oml44_segments.csv](../data/oml44_segments.csv)). **Not yet
implemented** (IP-OML-42).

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
   item 10's. A flat end closes the first or last station with a planar face, with no point
   station (item 11), and a point lying flat in its neighbor's plane is refused, naming the span. A span
   that touches an ellipse
   or a free-form section (`polygon`, `hermite_spline` or `bezier_spline`, §3.1) is refused,
   naming the span and the type, until those types' pieces are
   decided (for the free-form sections, how a span is laid out is open,
   [OQ-DES-OML34](#open-questions); the outward direction on a cubic one is decided,
   [OQ-DES-OML35](#open-questions)), and so is a rounded rectangle whose corner arc reaches
   past the midpoint of a side it joins.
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
7. **Two circles in one span whose sides' controls differ are refused.** A circle whose sides
   carry different controls spreads them across each whole quarter, from one side's midpoint to
   the next, by the quintic smoothstep in the quarter's own parameter ψ, the 90° arc's rational
   one. Each piece keeps its own arc form, in which ψ is a Möbius map of the piece's own
   parameter, so the spread brings a denominator, the map's to the fifth power, into every piece
   of the quarter. Beside a rounded rectangle's half side such a patch reaches degree 24
   (measured, beside a square, a 30 mm by 60 mm rectangle and a spiral corner), and between two
   such circles 42, over FreeCAD's limit (derived). The second is refused, naming the span. No
   circle today has controls that differ by side.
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
    pair whose top piece does not mirror its bottom one. A cap joins top to bottom, so it is
    symmetric about the vertical mirror plane, and, with no offset, the horizontal one, and about
    no other: a cap on a body with a diagonal mirror plane, or with an offset on a body mirrored
    top to bottom, is refused, naming the station and the plane. Measured against OpenVSP's own
    caps (§3.8), the construction lies within 0.0005 mm of an edge or sharp cap and 0.010 mm of a
    round one on a rounded rectangle, and within 0.016 mm on a circle.

What remains: where a rounded rectangle carries a nonzero angle or curvature beside a station whose
sides are not parallel to its own, an edge remains at its joints, reduced but not removed (3.7°
against 5.4° at keystone 0.3 with an angle of 10°). The controls move the surface along each
section's normal, whose rate of turn jumps at a joint with the curvature, and no layout of $v$
cancels that. A circle's curvature does not jump at its joints, so a circle's controls leave none.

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

**Not yet implemented:** the loft still refuses a blank control, and so neither takes the
least-jerk curve nor reports freedom. How blanks are found is
[OQ-DES-OML31](#open-questions); how the lengthwise parameter is shared between unequal spans,
[OQ-DES-OML32](#open-questions); and what a curvature set without a direction means,
[OQ-DES-OML33](#open-questions).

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
body; above FreeCAD's limit of 25 the loft refuses the patch, naming it. **Not yet implemented**
(IP-OML-35).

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

1. be a closed, valid solid at every `U` the sweep covers;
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
7. keep, in every span, every symmetry its two stations share: a mirror plane through the body
   axis or a rotation about it that maps each station to itself, its cross-section and its loft
   controls alike, maps the span's surface to itself. Reflection turns a slew the other way around
   the section, so a station whose slew is nonzero where a plane crosses it is not mapped to itself
   by that plane, whatever symmetry it names (§2.3, §3.3 "The slew"). A series of stations that all have a symmetry
   therefore gives a loft that has it, and a span between two circles is symmetric under every
   rotation about the axis and every mirror plane through it (set 2026-12-04). Item 2 makes the
   specified mirror planes exact by construction (§3.2); this item covers every other symmetry,
   such as a circle's, which no finite set of mirror planes builds. The loft's layout meets it
   through §3.3's rule that both circles of a span share one layout (§3.8).

### 3.5 Approximated cross-sections — the superellipse

**Not implemented.** Required for cambered airfoils and the VKT (§3.10) and for the Cobra
(§3.11), decided 2026-12-15 (IP-OML-52, IP-OML-55); the superellipse as a fuselage section stays
deferred. No FreeCAD curve type represents a
superellipse exactly: for an even exponent above 2 it is not a ratio of polynomials, so no
NURBS reproduces it. It is carried here so that adding it later is implementation, not design.
When it is added, it is the first member of a second class of cross-section, **approximated to
a stated tolerance**, kept visibly separate from the exact types of §3.1:

1. **Exponent range.** n = 2 is an ellipse and is built as one (§3.1). For 1 < n < 2 the curve's
   curvature is infinite where it crosses its axes, so no B-spline matches it and no inward
   offset of it exists; such a section is refused. The supported range is n > 2, including
   OpenVSP's separate exponents for the two axes, each above 2.
2. **Built in the symmetry cell.** The approximation is built in the section's own symmetry
   cell, a quadrant, or an octant when the two semi-axes are equal, and mirrored, so it is
   exactly symmetric. A superellipse meets its axes square, so the approximation's ends are
   constrained square and the mirrored section is tangent- and curvature-continuous at the
   planes (§3.2).
3. **Fitted against arc length, not the angle.** The usual parameterization,
   x = a·sgn(cos θ)·|cos θ|^(2/n), has an infinite derivative at the axes for n > 2: the curve
   is smooth there but the parameter is not. The fit samples the curve by arc length, or by x
   and y in the two halves of the cell either side of the diagonal, so that the approximation
   is not distorted where the parameter is singular.
4. **A tolerance on shape and on curvature.** The approximation is a cubic or quintic B-spline,
   C2 throughout, with its knots placed by the fit; it must lie within a distance tolerance of
   the formula and match the formula's curvature, which is known in closed form, within a
   curvature tolerance. Both are in proportion to the body, as the equivalence tolerances are (§6,
   decided 2026-12-16). Their values, and how the curvature tolerance applies where the formula's
   curvature is zero or steps, are open ([OQ-DES-OML58](#open-questions)).
5. **Verified, and reported.** The section is checked against the formula by dense sampling of
   distance and curvature when it is built, and the equivalence report (§6) lists it as
   approximated, with the error achieved.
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
tolerance. Until that tolerance has numbers it uses four per 90° of arc and two per transition;
two per transition reach 2.7 % of 1/R in curvature at $L_t$ = 2 R, against four's 0.53 %.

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
- with θ ≠ 0 the surface leaves the station at θ′ from x, $\tan\theta' = \tan\theta/\cos\varphi$:
  10.15° for θ = φ = 10°.

![a slew's effect on the span between two 100 mm squares](img/oml_slew/curves.svg)

Left: the right side seen from +y, its lofting lines without a slew (gray) and with 20° at both
stations (red). Right: the section by x = 20 mm near the bottom right corner without the slew
(dashed) and with it (red), and the top right corner's, mirrored in z = 0 onto it (purple): a slew
on the right side breaks the symmetry about z = 0, which is why a mirror plane there allows none
(§3.2). **Not yet implemented** (IP-OML-60); until then the loft refuses a slew, naming the span,
the station and the side.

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

**Decided 2026-12-15 ([OQ-DES-OML45](#open-questions)); not yet implemented** (IP-OML-45 to
IP-OML-48). A segment may be a body of revolution, round about its own axis, of either of two
kinds. Each kind is built the same way whether it is one segment among several or the whole body,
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
the run is a circle (IP-OML-34). It is exported as an OpenVSP fuselage of circles, and an imported
fuselage whose stations are all circles on its axis with equal controls is read as round. Being
polynomial, its outline only approximates a circular or elliptical arc: 0.245 mm from a 100 mm
sphere with 2 spans and 0.007 mm with 16. A station may not lie behind the one before it, and each
circle is filled, so it cannot make an outline that turns back along the axis or a ring with a
hole through it. Two circles at the same position make a step exactly.

![stations on the axis, each a circle, with the loft's outline between them](img/oml_layout/run_of_circles.svg)

**A revolved cross-section,** one to one with OpenVSP's body-of-revolution component. The segment
is one cross-section, a mode, and the position of the section's front point on the axis; it has no
stations and no loft controls. The section lies in a plane through the axis, its width along the
axis. In the upper mode its horizontal center line lies on the axis and its upper half, swept
around, is the body, so the section's height above its center line at each point along its width
is the body's radius there; the lower mode uses the lower half. In the flow-through mode the whole
section, its center half OpenVSP's `Diameter` off the axis and tilted about its front point by its
`Angle`, sweeps out a ring. FreeCAD revolves the section's exact outline, so spheres, spheroids,
rounded shoulders, outlines that turn back along the axis and rings are all exact. It joins a
lofted segment only by being fused with it (§3.2), along a crease. Besides the definition's own
section types (§3.1) it takes airfoils (§3.10).

![one section through the axis: its upper half swept around, or all of it swept into a ring](img/oml_layout/revolved_section.svg)

Data: [oml45_revolution.csv](../data/oml45_revolution.csv),
[oml45_reach.csv](../data/oml45_reach.csv).

### 3.10 Airfoil sections

**Decided 2026-12-15 ([OQ-DES-OML47](#open-questions), [OQ-DES-OML48](#open-questions),
[OQ-DES-OML50](#open-questions), [OQ-DES-OML51](#open-questions),
[OQ-DES-OML52](#open-questions)); not yet implemented** (IP-OML-48 to IP-OML-51). A revolved cross-section (§3.9) may be an airfoil, of any
type OpenVSP has, cambered or not:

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
| symmetric NACA 4-digit, modified 4-digit and 16-series; CST; biconvex; wedge | every cambered NACA airfoil; the VKT |

A cambered NACA airfoil lays its thickness perpendicular to the mean line, which divides by
√(1 + y_c′²), where y_c′ is the mean line's slope, so it is not a polynomial; a cubic B-spline in s
fits the NACA 2412 within 1.2 × 10⁻⁴ of the chord with 8 poles and 7.3 × 10⁻⁶ with 24.

**The 6-series** is defined by ordinates the NACA computed by conformal mapping, with no closed
form. Its ordinates come from the published Fortran routine (Ladson, Brooks, Hill and Sproles,
*Computer Program to Obtain Ordinates for NACA Airfoils*, NASA TM-4741, 1996), adapted, and it is
built from them as a table.

**A table** is built by the construction the section names, one of four:

| Construction | NACA 0012 table: curvature extrema (exact shape: 1) | Distance from the points |
| --- | --- | --- |
| OpenVSP's curve: a cubic through every point matching slope only (C1) | 86 | 0 |
| A C2 spline through every point | 10 | 0 |
| A fairing within a stated distance (10⁻⁵, 10⁻⁴, 10⁻³ of the chord) | 9, 3, 1 | up to the distance |
| A CST fit of a stated degree (6, 10) | 1, 3 | 1.4 × 10⁻⁴, 5.9 × 10⁻⁵ |

A *curvature extremum* is a local maximum or minimum of the curve's curvature; each one beyond the
shape's own is a ripple that the boundary layer feels. OpenVSP's curve is the one OpenVSP draws,
and the CST fit is exported as OpenVSP's CST type; OpenVSP draws any other construction's points
with its own C1 curve. **Every table section names its construction, with no default**, and the
fairing its distance and the CST fit its degree; a definition file that omits one is refused,
naming the section (decided 2026-12-15, [OQ-DES-OML51](#open-questions)). The import writes
OpenVSP's C1 curve for a `.vsp3` file airfoil, since that is what OpenVSP draws. **The fairing is
a cubic B-spline with a single knot at every point**, parameterized by chord length, minimizing
the integral of its squared third derivative in that parameter while keeping every point within
the stated distance (decided 2026-12-15, [OQ-DES-OML52](#open-questions)). It is linear, solved
directly, and curvature-continuous; along the arc its measure is close to the integral of
κ′² + κ⁴, the curvature's change plus a term that grows only where the curve bends hard. Every
fairing rounds the leading edge as the distance grows: within 10⁻³ of the chord the NACA 0012's
leading-edge radius about doubles.

Data: [oml47_airfoil_sections.csv](../data/oml47_airfoil_sections.csv),
[oml48_table_airfoils.csv](../data/oml48_table_airfoils.csv),
[oml50_naca_published.csv](../data/oml50_naca_published.csv),
[oml52_fairing_measures.csv](../data/oml52_fairing_measures.csv).

### 3.11 Other OpenVSP bodies

**Decided 2026-12-15 ([OQ-DES-OML49](#open-questions)); not yet implemented** (IP-OML-53 to
IP-OML-55). Besides the lofted segment and the body of revolution, a segment may be one of three
more of OpenVSP's body components, each holding OpenVSP's own parameters and read and written as
that component:

| Kind | Parameters | Built as | Exact? |
| --- | --- | --- | --- |
| Pod | length, fineness ratio | its outline, two cubic Bézier spans as OpenVSP defines them, revolved | yes |
| Ellipsoid | three radii | a sphere scaled by the three radii, a rational B-spline surface | yes (8.9 × 10⁻¹⁶ from its equation) |
| Cobra | OpenVSP's thirteen exponents and radii | its formula, approximated (§3.5) | no |

**The Cobra is defined by what it means.** No FreeCAD surface represents it exactly. OpenVSP
defines it as a formula: at each position along the body, a superellipse rib whose half-width and
half-heights follow superellipse outlines in plan and side view, each joined aft to a tangent
line, and whose exponent blends from the nose value to the aft value by a cosine; the ribs are
spaced along the body by a power law. OpenVSP itself only approximates that formula, with cubic patches to a
tolerance. So the definition holds the formula's parameters, the formula is written out in this
document when the Cobra is built, and FreeCAD builds an approximation of the formula, not of
OpenVSP's patches, within the approximated class's tolerances (§3.5).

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
([oml53_stack_prototype.csv](../data/oml53_stack_prototype.csv)). **Not yet implemented**
(IP-OML-57).

**A fuselage station may be rotated** (decided 2026-12-15, [OQ-DES-OML55](#open-questions)). It
carries three rotations, one to one with OpenVSP's `XRotate`, `YRotate` and `ZRotate`, applied
about its center after it is placed along the body, $M_i = T(x_i)\,R_x R_y R_z$, not chained from the
station before as a stack's placements are. It is built by the stack's move: the loft is built
unrotated and each span's three rows of control points at the station are rotated with it, and
blank controls are solved on the rotated stations. A mirror plane that a station's rotation does
not map to itself is refused, naming the station; a rotation about $y$ keeps the plane $y = 0$.
`Spin`, which re-parameterizes a section rather than moving it, stays refused. Measured, a tilted or
turned section adds nothing to the difference the same sections show unrotated, within
3 × 10⁻⁵ m ([oml55_fuselage_rotations.csv](../data/oml55_fuselage_rotations.csv)). **Not yet
implemented** (IP-OML-59).

Data: [oml49_openvsp_components.csv](../data/oml49_openvsp_components.csv).

---

## 4. Import from OpenVSP — §4

**Implemented** (IP-OML-5, IP-OML-6), except reading the analysis tessellation into the
definition (IP-OML-30) and importing a file that holds the export's added stations, which waits
on the export adding them (IP-OML-15). The import reads a `.vsp3` through OpenVSP's Python API, not its XML:
the XML's section-type labels are stale and have already produced wrong answers
([cowl.md §1.1](cowl.md#11-what-the-model-actually-contains)). It fills the definition (§2) from
the model, takes the mirror planes as an input, since a `.vsp3` does not record them, and writes
both into a fresh definition file (§2.3). OpenVSP's component symmetry becomes the definition's
copies (§2.1); **not yet implemented** (IP-OML-39), and until then a model that sets it is refused
(IP-OML-37). Each component of the OML becomes one segment, with the mirror planes given for it;
the import is given their names, each with its mirror planes, and names each segment after its
component (decided 2026-12-15, [OQ-DES-OML46](#open-questions)); today it reads the one
component it is given (IP-OML-43).

The import reads a fuselage, and a body of revolution once §3.9 is built (IP-OML-47). It refuses,
naming the component and what it found, any other kind of component, a fuselage marked as a
void (`Negative_Volume_Flag`), and a station that OpenVSP moves, turns or scales off its place
(`DeltaX`, `DeltaY`, `DeltaZ`, `Theta`, `Scale`) or gives a chevron, since the definition holds
none of these. **Not yet implemented** (IP-OML-44): today an ellipsoid or a Cobra imports as a
definition of no stations, a stack fails, a station's `DeltaZ` is dropped, a void imports as a
solid, and the rest are refused only when they break a mirror plane. The pod, the
ellipsoid and the Cobra are read once §3.11 is built (IP-OML-53 to IP-OML-55); the stack is read
once its kind is built (IP-OML-57, [OQ-DES-OML53](#open-questions)).

Before building, it checks that OpenVSP's own surface is symmetric about each specified plane,
by evaluating it at mirrored points, and refuses the shape, naming the plane and the largest
asymmetry found, if it is not within tolerance. A mirror plane is a claim about the design, and
the import does not enforce a symmetry the authored shape does not have. A slew that breaks a given
plane, nonzero on a side whose middle the plane crosses, is caught exactly from the station's
values before the surface is evaluated, and refused naming the station, the side and the plane
(§3.2); OpenVSP's own station ties do not prevent such a slew, so a model with its default ties can
carry one ([OQ-DES-OML20](#open-questions)). **Not yet implemented** (IP-OML-60).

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
back as the designer saw it there. Lofting the free-form spans such a definition holds is refused
today
(§3.3); how it is laid out is open ([OQ-DES-OML34](#open-questions)), and the outward direction
on a cubic one is decided ([OQ-DES-OML35](#open-questions), §3.3).

---

## 5. Export to OpenVSP — §5

**Implemented for the definition's own stations** (IP-OML-4, IP-OML-10, IP-OML-24). **Not yet
implemented:** writing the definition's analysis tessellation (IP-OML-30), which replaces
OpenVSP's default of 17 points around the circumference, and the added stations
(IP-OML-13), whose count follows from the between-stations tolerance (§6). The export writes a `.vsp3` from the definition through the same API:
each station, cross-section type and parameter, and loft control, set to the definition's
values, and the definition's copies as the component's symmetry flags (**not yet implemented**,
IP-OML-39), each segment as one fuselage component (**not yet implemented**, IP-OML-43). A shape that came in through §4 goes back out with the same values it came in with. The
exported file is then opened again through the API and checked against the definition, so that
a value the API silently clamps or ignores is caught.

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
  section (derived; not yet measured).
  Spans that close to a point get none; they are exact with the definition's own controls,
  rescaled to the export's length scale. On today's nose, every other span already agrees to
  within 0.006 mm.
- **Section.** Each added station is the FreeCAD OML's section by a plane across the body,
  $x = x_k$, since an OpenVSP station is planar. Where the loft's sections between the span's
  stations are rounded rectangles, it is written as an OpenVSP rounded rectangle. Where they are
  not, the span is an edit-curve span (next bullet). That is so wherever a station's sides carry
  different controls, as on today's tail, where a rounded rectangle departs from the section by up to
  0.81 mm, and where a circle meets a rounded rectangle, as on today's nose, where it departs by
  1.5 mm (measured 2026-12-11, [oml30_nose_controls.csv](../data/oml30_nose_controls.csv)).
- **Edit-curve spans** (decided 2026-12-10, [OQ-DES-OML27](#open-questions)). Every station of
  the span, the added ones and the definition's own two at its ends, is written as a closed
  cubic-Bézier edit curve of the loft's plane section, so that OpenVSP joins every pair of
  neighbors by the loft's own correspondence:
  - *Frame.* The station's center is midway between the section's highest and lowest points, its
    height is the distance between them, and its width is twice the section's half width at the
    center's height. OpenVSP's four quarter points, $t$ = 0 to 3 (right side at the center's
    height, bottom, left, top), are then exact points of the loft.
  - *Knots.* Knots sit at the loft's piece joints and at the quarter points, with four segments per
    piece, each the cubic Hermite interpolant of the exact section between its knots. A quarter
    point within half a segment of a knot replaces that knot: OpenVSP 3.50.5 corrupts its heap
    when two knots come within about 10⁻⁵ of each other in $t$.
  - *Parameter.* The piece joints take the same $t$ on every station of the span, and $t$ is linear
    in the loft's own parameter within each piece, and on each side of a quarter point that falls
    inside a piece.
  - *Controls* (decided 2026-12-11, [OQ-DES-OML30](#open-questions)). Where stations are added, they
    carry none: every side's angle, slew, strength and curvature is left unset, with continuity C2, and
    OpenVSP solves for a surface whose direction and curvature are continuous through them. The
    definition's own two stations at the span's ends are written with continuity C0 and no controls on
    the side facing the span; on their other side they keep the definition's controls, rescaled to
    the export's length scale. Leaving the ends unset is essential: with the definition's controls
    there, which set both a direction and a curvature, the solve diverges (15.7 mm off with 4
    stations added to today's tail, 704 mm with 8). Where no station is added, the definition's
    own controls are kept on both sides. The import keeps all of these stations as the file holds
    them ([OQ-DES-OML29](#open-questions)).

  On today's tail the curves hold the section within 0.011 mm, and OpenVSP's surface is within
  0.176, 0.105, 0.047 and 0.016 mm of the loft, and 2.8°, 2.2°, 1.9° and 1.1° of its direction, with
  6, 8, 12 and 20 stations added. Today's nose needs none: its own stations as edit curves hold
  0.020 mm and 0.33°.
- **Derivatives, in a rounded-rectangle span.** Every added station sets its angle, slew, strength
  and curvature on every side, equal on its L and R sides, from the FreeCAD OML's exact first and
  second derivatives at that side's midpoint, where OpenVSP's assumed circle and the true normal
  agree. Nothing is left to OpenVSP's continuity solve. An edit-curve span carries none of these
  (above): set at the four sides, they leave the corners' direction wrong at every added station, by
  up to 8.9° on today's tail and 24° on its nose, however many are added. Neither of today's bodies
  has a rounded-rectangle span that needs stations, so this rule rests on the station study's
  stand-ins, and its surface direction has not been measured.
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
  (decided 2026-12-16, [OQ-DES-OML24](#open-questions)). On today's bodies that is about 9 stations
  on the tail and none on the nose. In an edit-curve span the error falls faster than $1/N^2$, and
  the count is found by building the span and measuring it. In a rounded-rectangle span it falls as
  $1/N$, with a constant of about 2.7 mm on the station study's circle-to-square stand-in and 2.5 mm
  on its tail.
- **Zero is often enough where a circle meets a rounded rectangle.** Edit curves make OpenVSP join
  those two sections feature to feature. On today's nose that alone takes the span from 0.161 mm to
  0.020 mm.

The measurements behind these choices, and the measurement script that reproduces them, are in
[oml_export_stations.csv](../data/oml_export_stations.csv) and
[measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py).

**Building the export through OpenVSP's API is slow at high station counts.** Each station's
position must be set and the model updated in turn, since the API clamps a station between its
neighbors' last-updated positions: 78 s at 30 stations, about 2.3 h at 102. With edit curves and
unset controls on today's tail it took 5 s with 6 stations added, 24 s with 12 and 108 s with 20.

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
  the stations is measured; **not yet implemented** (IP-OML-31);
- the enclosed volume and the wetted area, FreeCAD's against OpenVSP's `CompGeom`, and the
  tessellation `CompGeom` ran on;
- for each, pass or fail against the tolerance. **Not yet implemented:** until IP-OML-31 computes
  the tolerances and IP-OML-16 judges against them, the report's verdict is empty. The tolerances
  are below.

How each measure is taken:

- **At the stations, FreeCAD to OpenVSP.** Each station's exact section is sampled at 64 points
  and each point projected onto OpenVSP's surface by OpenVSP's own exact projection.
- **At the stations, OpenVSP to FreeCAD.** OpenVSP's section is taken at the median of the
  parameters those projections landed on, sampled at 64 points around the circumference, and each point's distance
  to the solid measured by OpenCASCADE's exact point-to-shape distance.
- **Between the stations, OpenVSP to FreeCAD.** OpenVSP's surface on a grid of 41 values along by
  64 around, leaving out any within 0.02 of a station's parameter, measured to the solid the same
  way.
- **Between the stations, FreeCAD to OpenVSP.** Every patch of the symmetry cell, the loft's and
  the end caps', at a 5 by 5 grid of interior points, projected onto OpenVSP's surface.
- **Volume and wetted area.** `CompGeom` is run on a set holding the checked fuselage alone,
  since a `.vsp3` may hold several bodies, as today's holds the nose and the tail. It measures
  OpenVSP's tessellation, not its surface: the same tail measured 2.9 % less volume at the
  export's default of 17 points around the circumference than at the committed file's 401, and 0.8 % less at 73.
  So the check runs it at 401 points around, whatever the file holds, and its verdict does not
  depend on the analyst's setting (decided 2026-12-16); **not yet implemented** (IP-OML-31).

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
before it can give a verdict (IP-OML-33); **not yet implemented**.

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
tested against an aerodynamic result. **Not yet implemented** (IP-OML-31, IP-OML-16).

Until IP-OML-16 builds this, the check reports its measures without a verdict. The between-stations tolerance must admit the loft of §3.3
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
| `oml_scale_m_per_mm`, `oml_length_m`, `oml_offset_x_m`, `oml_reversed` | Cowl JSON ([cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra)) | m per mm, m, m, flag | Place and orient the OML in the cowl's frame; unchanged |

---

## Integration

The OML solid has replaced `oml_blank.surface` as what `cowl_tree.blank` scales by `U` and
hands to the cowl construction (IP-OML-18). `oml_solid.from_definition` builds the solid, in
millimeters at `U` = 1, in FreeCAD's own interpreter from `oml/nose.toml` or `oml/tail.toml`, and
`cowl_tree.blank` scales it by `U` divided by the sheet's `oml_scale_m_per_mm` and 1000. Every
part `cowl_tree` builds stands on it, the shells with their wall built as below (decided in
OQ-DES-OML25). Nothing downstream of the blank changed its interface; what changed is that the
surface it receives is exact and symmetric by construction. `oml_blank`'s STEP reader remains for
`cowl.py`, the earlier direct port that `check_cowl_nose_parametric.py` compares the document tree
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
earlier construction and its retry ladder were removed by IP-OML-28; `offset_ladder.py` keeps a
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
`oml/vsp_io.py`'s command line, and the equivalence check of §6 is `oml/equivalence.py`.

```python
# src/Fuselage/freecad/oml_solid.py
def from_definition(name, u=1.0): ...      # the closed OML solid in mm, 'nose' or 'tail'

# src/Fuselage/freecad/cowl_tree.py
def blank(doc, name, oml_name): ...         # that solid as a document object, scaled by U
```

In `cowl_tree` they replaced `oml_blank.surface(name)`, which reads the STEP export;
`oml_blank.blank(name, U, scale_m_per_mm, offset_x_m, reversed_)` still serves `cowl.py`.

---

## Printability

Not applicable: the OML is reference geometry that the cowls are cut from, never a printed part.
The cowls' printability is in [cowl.md §7](cowl.md#7-print-orientation).

---

## Output Artifacts

Every artifact below is written today; the equivalence report carries no verdict until the
tolerances of §6 are set (IP-OML-16).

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
| OQ-DES-OML31 | How the FreeCAD loft finds the direction and curvature a station leaves blank. | Blocking IP-OML-34 |
| OQ-DES-OML32 | How the lengthwise parameter is shared between spans of unequal length where controls are blank. | Blocking IP-OML-34 |
| OQ-DES-OML33 | What a curvature means on a side whose direction is blank. | Blocking IP-OML-34 |
| OQ-DES-OML34 | How the loft lays out a span that touches a free-form station, from that span's own two stations, whether the other station is free-form, a rounded rectangle or a circle. | Blocking IP-OML-35 |
| OQ-DES-OML37 | How the loft builds a station with blank controls whose two sides are laid out differently, a span touching a free-form station on one side and an ordinary span on the other. | Blocking IP-OML-35 |
| OQ-DES-OML38 | Whether a tool writes a free-form station's `t` from its neighbor's layout, and by which correspondence. | Not blocking |
| OQ-DES-OML39 | Which neighbor such a tool reads when a free-form station's two neighbors are laid out differently. | Not blocking |
| OQ-DES-OML42 | When a circle's controls are left blank and a square further along the run shapes them, must the span between that circle and the circle before it still be exactly round? | Blocking IP-OML-34 |
| OQ-DES-OML58 | What distance and curvature tolerances an approximated section is fitted to, and how the curvature tolerance applies where the formula's curvature is zero or steps. | Blocking IP-OML-52, IP-OML-55 |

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
OpenVSP's airfoil types are refused until their construction is read and classified.

**Where it is recorded**

[§3.1](#31-cross-sections-are-built-from-what-they-mean), the supported types and what each
becomes; [§3.5](#35-approximated-cross-sections--the-superellipse), the deferred design for the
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

**Where it is recorded**

- The construction of the added stations: [§5](#5-export-to-openvsp--5), "How the added stations
  are made".
- The measurements: [oml_export_stations.csv](../data/oml_export_stations.csv), reproduced by
  [measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py), with the
  spacings in `oml_station_study/target.py`.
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

- Today's `nose.toml` and `tail.toml` are rewritten without their four point stations, with flat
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
  such spans, so building one waits on that decision, filed as OQ-DES-OML34 and OQ-DES-OML35
  on 2026-12-13. The exported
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

### OQ-DES-OML31 — How the FreeCAD loft finds the direction and curvature a station leaves blank — OPEN

**Problem**

The fuselage's outer surface is lofted through a series of cross-sections, the stations. Lengthwise
lines run from each point of one station to the matching point of the next. The direction a line has
at a station, and how fast it bends there, are the station's controls, and a definition may set them
or leave them blank on each of the station's four sides (right, bottom, left, top). Each station
between the ends also states how smoothly the surface passes through it: C0 (position only), C1
(direction too) or C2 (curvature too).

The project owner decided on 2026-12-11 that the FreeCAD loft must build a definition with any mix of
set and blank controls, as OpenVSP does. "The FreeCAD loft" is this project's own Python code
([`loft.py`](../../src/Fuselage/tools/oml/loft.py)): it computes the surface as exact patches and
hands them to FreeCAD, which never sees a control. Today that code refuses a blank one. This question
is how it finds the missing values.

A blank control is not a local choice. For direction and curvature to be continuous through a blank
station, its values depend on both neighbors, theirs on the stations beyond, and so on until a
station where the continuity leaves nothing to work out on that side: one that is C0, C1 and sets
the side's direction, or C2 and sets its direction and curvature both. Such a group of stations is
called a run here; each side has its own.

Along each lengthwise line the curve is already decided ([OQ-DES-OML56](#open-questions), decided
2026-12-15): among the quintic curves that meet the definition's conditions, the one of least jerk,
then of least bending. That rule stays sound where OpenVSP's own solve diverges, both where a station
at the end of a run sets its direction and curvature (on ten circles whose radius should stay
between 15 mm and 44 mm, OpenVSP built radii from −6470 mm to 15,593 mm) and where a station inside a
blank run sets a value. It departs from OpenVSP's surface wherever a control is blank, and that
departure is OpenVSP's (§2.2).

What remains is **where around the section the values are found**. A station's controls are written
at four sides, but the surface needs a direction at every point, corners included. Either the
lengthwise solve is done at the middle of each side and spread across the corners by the rule set
controls use, or it is done for every point of the section.

It affects any definition with a blank control. Today's nose and tail have none, so no part changes.

Because a blank value depends on its whole run, the surface keeps only the symmetries the whole run
shares, not every symmetry a span's own two stations share, which §3.4 item 7 requires; a span
between two circles is then not exactly round when its run carries a square (0.102 mm on the nose
with every control blank). Every alternative below does this. Whether item 7 is restated to the
run, or the solve constrained to keep it, is [OQ-DES-OML42](#open-questions).

*Re-posed 2026-12-15: the conflict with §3.4 item 7 is stated, and referred to OQ-DES-OML42.*

*Re-posed 2026-12-15: which curve is taken where the conditions leave a choice is referred to
OQ-DES-OML56. Alternative 1's claim to match OpenVSP wherever OpenVSP's solve is sound was found
false for most settings, and OpenVSP's procedure, alternative 3's prerequisite, is now known.*

*Re-posed 2026-12-15: OQ-DES-OML56 decided the lengthwise curve, least jerk then least bending, and
every measurement was repeated with it. Alternative 3, OpenVSP's own procedure, is removed: it is
the lengthwise rule OQ-DES-OML56 rejected. The question is narrowed to where around the section the
solve is done.*

**Alternatives**

1. **Solve for every point of the section, over the whole run at once.** Each blank direction and
   curvature becomes a fixed weighted sum of the run's own sections, plus its set controls. The
   weights are found once per run and side by the decided lengthwise rule. Where a station sets some
   sides and not others, the run is solved with each side's settings and the two results are blended
   across the corner between them by the rule already decided for set controls (§3.3).
   *Benefits.* The surface is exact: a weighted sum of exact sections is an exact section. It
   approaches a smooth body quickly as stations are added, in position and in direction: on a
   tail-like body from 0.69 mm and 9.0° with 2 blank stations to 0.016 mm and 0.9° with 16. Where
   every control is set, or every station is C0, it is OpenVSP's surface.
   *Drawbacks.* A change to one station changes the surface through its whole run, though by less
   with each span (0.43 per span). All of a run's sections must share one layout of pieces and
   parameter speeds, rather than one per span, or a crease appears along the lengthwise joints where
   the run includes a circle (0.6° on the nose). A run whose sections differ much in kind can exceed
   FreeCAD's degree limit of 25 and has to be refused: four stations with four different
   spiral-corner proportions need degree 67. A blank C1 station takes a step in curvature, since the
   least-jerk curve leaves the curvature on each side free.
   *Prerequisites.* None.
2. **Solve at the middle of each side, and spread across the corners.** The same lengthwise solve, on
   four lines only. The results are then treated as if the designer had set them.
   *Benefits.* Each span is built from its own two stations, with its own layout and degree, so
   a run whose sections differ much in kind stays within FreeCAD's degree limit. The solved values
   can be shown to the designer as ordinary controls.
   *Drawbacks.* The corners do not follow the sections. Between stations whose corners move
   differently from their sides, the surface is up to 1.2 mm off with 2 blank stations between the
   ends, and its direction stays 7° to 10° off however many are added. OpenVSP solves for the whole
   section, so the two programs differ at the corners as well as by the lengthwise rule.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. It is the only one of the two whose corners follow the sections: its error falls to
0.016 mm and 0.9° with 16 blank stations, where alternative 2's direction stays 10° off. Its costs
are a shared layout per run and a degree limit, which refuses only runs of very different sections.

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

### OQ-DES-OML32 — How the lengthwise parameter is shared between spans of unequal length where controls are blank — OPEN

**Problem**

The fuselage's outer surface is lofted through a series of cross-sections, the stations; the part
between two neighbors is a span. A station may leave its direction and curvature blank, and the loft
then finds them so that direction and curvature run smoothly through it, taking along each
lengthwise line the curve of least jerk, then of least bending ([OQ-DES-OML56](#open-questions)).
That calls for comparing how fast the surface changes on the station's two sides, and so for a
measure of how long each span is.

OpenVSP counts every span as one unit, whatever its length. Where spans are equal that is harmless.
Where a short span is next to a long one, the surface is asked to cover both at the same rate, and
overshoots in the short one. Once one span is about twice its neighbor, the surface can run backward
along the body and fold, which is not a solid.

![the same five stations lofted with equal spans and with spans by distance](img/oml_blank/spacing.svg)

The figure shows the half width of one body at stations 0, 5, 50, 55 and 100 mm, every control blank.
With equal spans the surface runs ahead of the first station, and folds again between 50 mm and 55 mm.

The rule matters only next to a blank control. Where a station sets its own, both its sides use them as
written, as today, so today's nose and tail are unaffected. It also changes how far a definition with
blank controls departs from OpenVSP's surface. That departure already exists wherever a control is
blank, because the decided lengthwise curve is not OpenVSP's (OQ-DES-OML56), and the equivalence
check reports it as OpenVSP's (§2.2). Whichever rule is chosen, the loft must refuse a span whose
surface runs backward, naming it.

*Re-posed 2026-12-15: every measurement repeated with the lengthwise rule OQ-DES-OML56 decided.
Equal spans now fold from a span twice its neighbor, and on today's nose whenever a station is blank;
alternative 1's benefit of keeping an authored model's shape is gone, since the decided rule already
departs from OpenVSP; the recommendation moves to alternative 2.*

**Alternatives**

1. **Every span one unit, as OpenVSP.**
   *Benefits.* Closest to OpenVSP's surface where stations are uneven: 0.87 mm on a tail-shaped body
   with spans of 1 to 4, where alternative 2 is 4.2 mm away, and 0.85 mm on today's nose with its
   second station blank, where alternative 2 is 3.7 mm away.
   *Drawbacks.* Uneven stations distort the surface. On the tail-like body with 4 spans, its direction
   is 9.6° off with even stations, 28.6° where one span is 1.25 times the next, and 80.6° at 2 times,
   where it already runs backward and would be refused. On today's nose it runs backward, slightly,
   whenever a station is blank (by 1 % to 12 % of the span's mean rate with one or two stations
   blank, and by 3 times it with every station blank). The designer has to space stations evenly,
   or set their directions.
   *Prerequisites.* None.
2. **By distance.** Each span counts by its length: the move of the section's center combined with the
   larger change in half width or half height, the measure the station's length scale already uses
   (§2.4, step 4).
   *Benefits.* Never runs backward in any case measured, and follows a smooth body far more closely
   when stations are uneven: within 0.89 mm and 5.1° on the tail-like body at every ratio up to 9.
   On evenly spaced stations it is as close to OpenVSP as alternative 1 (0.148 mm against 0.166 mm on
   a tail-shaped body).
   *Drawbacks.* An uneven model departs further from OpenVSP: 4.2 mm on a tail-shaped body with spans
   of 1 to 4, and 3.7 mm on today's nose with its second station blank. Behind a blunt tip that sets
   both its controls it bulges, to 52.3 mm of half width where the stations have 50 mm, and 55.2 mm
   with two blank stations.
   *Prerequisites.* None.
3. **By the square root of distance.** A common compromise for curves through uneven points.
   *Benefits.* Less distortion than alternative 1, and less bulge behind a blunt tip than
   alternative 2 (50.0 mm and 50.8 mm).
   *Drawbacks.* Still up to 79° off on uneven stations, runs backward in one nose case, and agrees
   with neither OpenVSP nor the distance rule.
   *Prerequisites.* None.
4. **Recorded in the definition: equal spans, or by distance.** A key on the body names the rule. An
   import from OpenVSP writes equal spans; a definition written for FreeCAD may choose distance.
   *Benefits.* An imported model stays as close to OpenVSP's shape as the decided lengthwise rule
   allows, and a designer who needs uneven stations has a rule that handles them.
   *Drawbacks.* Two rules to build, test and explain, and an imported model with uneven blank
   stations, or today's nose with a station blank, runs backward and is refused under equal spans.
   *Prerequisites.* A new key in the definition file's schema.

**Recommendation**

Alternative 2. It is the only rule that never ran backward, on smooth bodies at every ratio and on
every nose case, and it follows a smooth body within 0.9 mm and 5° where equal spans are off by up to
6.4 mm and 90°. Equal spans' one advantage, closeness to OpenVSP on uneven stations, is a difference
of a few millimeters in a departure the decided lengthwise rule already makes; and under equal spans
today's nose with a single blank station would be refused. Alternative 4 adds equal spans back for
imports, at the cost of refusing those same imports.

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

### OQ-DES-OML33 — What a curvature means on a side whose direction is blank — OPEN

**Problem**

A station of the fuselage's loft may set, on each of its four sides, the direction the surface leaves
it in (an angle θ from the body axis) and how fast the surface bends there (a curvature $K$), or leave
either blank. Each can be set without the other. A direction without a curvature is clear. A curvature
without a direction is not, because the bend is applied square to the direction:

$$
\mathbf{E} = \ell K\,(\cos\theta\,\hat{\mathbf{n}} - \sin\theta\,\hat{\mathbf{x}}),
$$

where $\mathbf{E}$ is the second derivative along the body, $\ell$ the station's length scale (m),
$\hat{\mathbf{x}}$ the unit vector along the body and $\hat{\mathbf{n}}$ the section's outward normal.
With θ blank the formula is incomplete.

OpenVSP fills the gap with whatever number is stored in the blank angle's field, and after each build
overwrites that field with the angle its surface came out at. So the next build starts from a
different number. On five circles 20 mm apart with $K$ = 0.2 at both ends, changing the middle circle
and changing it back moved the surface by 0.256 mm, and saving and reopening the file left it 0.187 mm
from the first build. The same definition has no one surface in OpenVSP, so there is nothing to match.

Using the direction the loft itself finds is not offered below: $\mathbf{E}$ would then depend on the
answer, the equations would no longer be linear, and the surface could not be built as exact patches.

It affects only a side that sets a curvature and leaves its direction blank. Today's nose and tail have
none.

*Re-posed 2026-12-15: refusing the combination is removed from the alternatives, since every mix of
set and blank controls must be built (decided 2026-12-11); and the comparisons with OpenVSP were
repeated with the lengthwise rule OQ-DES-OML56 decided, under which no meaning reproduces OpenVSP's
surface, since the lengthwise curve itself differs.*

**Alternatives**

1. **The bend is along the section's outward normal.** With no direction set, θ in the formula is 0, so
   $\mathbf{E} = \ell K\,\hat{\mathbf{n}}$.
   *Benefits.* Any combination of set and blank builds, as asked. The meaning is simple, and exact.
   *Drawbacks.* Where the surface leaves at a steep angle, the bend is not square to it, so it also
   speeds or slows the line along itself. Differs from OpenVSP's surface by an amount that depends on
   the OpenVSP file's history: 0.24 mm to 0.30 mm on the five circles as first built, of which
   0.24 mm is the decided lengthwise curve's own departure.
   *Prerequisites.* None.
2. **A separate reference angle in the definition.** The side writes the angle the bend is measured
   from, without setting the direction. An import takes OpenVSP's stored number.
   *Benefits.* Gives the bend OpenVSP gives for the same stored angle, so the meaning of $\mathbf{E}$
   is OpenVSP's.
   *Drawbacks.* The surface is still not OpenVSP's, since the decided lengthwise curve differs:
   0.24 mm to 0.26 mm on the five circles, against alternative 1's 0.24 mm to 0.30 mm. A key few
   would understand, holding a number OpenVSP replaces at every build. After an export, OpenVSP's
   surface still changes on the next rebuild.
   *Prerequisites.* A new key in the definition file's schema.

**Recommendation**

Alternative 1. It gives each definition one surface with no extra key, and alternative 2's closeness to
OpenVSP is now at most 0.04 mm, inside the departure the lengthwise curve already makes. Whichever is
chosen, the export should write such a side with the found direction set, since OpenVSP cannot hold the
combination steadily.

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

### OQ-DES-OML34 — How the loft lays out a span that touches a free-form station — OPEN

**Problem**

Terms used here:

- A **free-form station** is one whose section is a `polygon`, `hermite_spline` or
  `bezier_spline` (§3.1): a closed chain of segments, straight or cubic, through points the
  designer places. Such a station comes into a definition in one of two ways: written into the
  definition file directly, or read by the import from an `EDIT_CURVE` in a `.vsp3` file, whether
  a designer drew that curve in OpenVSP or the export wrote it for a station with no OpenVSP type.
  The loft sees the same type either way.
- Every section has a **section parameter** $t$, a number that says how far around the section a
  point is, counted in quarters of a turn: 0 at the middle of the right side, 1 at the middle of
  the bottom, 2 at the left, 3 at the top, back to 4 at the start. It is OpenVSP's $t$, with the
  same meaning on every type.
- On a free-form section, each segment end is a **knot**, and the definition's field `t` gives
  each knot its $t$. Between two knots $t$ runs evenly with the segment. The field moves no point;
  it only labels the points, and whoever writes the section writes the labels. The export writes
  them as the `EDIT_CURVE`'s parameters and the import reads them back.
- On the other section types the definition holds no $t$: OpenVSP lays it out. On a **rounded
  rectangle**, measured in OpenVSP 3.50.5, $t$ runs evenly in length along each straight half side at the rate
  of the rectangle without its rounding (a quarter of $t$ per half width or half height). Each
  corner takes the rest of its quarter, in two halves that meet at the rectangle's own corner
  ($t$ = 0.5, 1.5, 2.5, 3.5), each half turning 45° evenly in angle over its own side's remainder.
  On the tail's 30 mm × 60 mm station with 10 mm corners, the right half side runs from $t$ = 0
  to 0.333, the corner from 0.333 to 0.833 with its middle at 0.5, and the bottom half side from
  0.833 to 1. A **circle** is a rounded rectangle whose half sides have no length, so $t$ runs
  evenly in angle, to within the ±4% by which OpenVSP's own circle departs from a true one.
- The **loft** is the exact FreeCAD surface built from the definition file (§3.3). Between two
  stations it joins the point at each value of a common section parameter $v$ on one station to
  the point at the same $v$ on the next, so which points it joins is set by how $v$ is laid out on
  each station. For today's other types that layout is §3.3 item 1: both stations are divided into
  the same 12 **pieces** (in each quarter a half side, the corner and the next half side), each
  piece gets a **share** of $v$ in proportion to its two stations' lengths averaged, and each
  station's half sides are reparameterized so that its **speed** (distance moved per unit of $v$)
  is continuous at every joint, while corners keep their own parameter.
- A **mixed span** joins a free-form station to a station of another type.

The loft refuses every span that touches a free-form station, naming it, because
[OQ-DES-OML15](#open-questions) left the free-form sections' pieces undecided until a shape needed
one. Until this is decided, no definition with a free-form station can be built in FreeCAD,
whichever way the station came in. A definition written directly cannot use a free-form section
for a flat bottom, a keel or a canopy bulge, and no `.vsp3` file holding an `EDIT_CURVE` can be
imported and built. That includes every round trip of today's own shapes: since
[OQ-DES-OML29](#open-questions) an import keeps every station as the file holds it, and the export
writes `EDIT_CURVE`s wherever the loft's sections are not rounded rectangles (§5), so today's
tail comes back as 10 `bezier_spline` stations of 48 segments each with every control blank, and
today's nose as 4 `bezier_spline` stations. Mixed spans arise as soon as one station is free-form
and its neighbor is not: a designer who writes one free-form section between two rounded
rectangles in the definition, or converts one station to an `EDIT_CURVE` in OpenVSP.

A free-form station has no sides or corners for the 12-piece layout to find: its knots are wherever the
designer, or the export, put them. And the two obvious ways to join it to its neighbor pull in
different directions:

- **Join points of equal $t$.** The section's $t$ is the only statement in the definition of
  which of its points goes with which point of the next station, and whoever wrote the section
  chose it. OpenVSP joins at equal $t$ whatever the two stations' types, so a FreeCAD loft that
  does the same is the surface OpenVSP builds from the same stations. That holds whichever tool
  the stations came from: a definition written in FreeCAD is exported to OpenVSP (§5) and lofted
  there at equal $t$. It holds where the free-form station's controls are set with zero angle
  and curvature. Where they are blank the joins are still OpenVSP's, but the decided lengthwise
  rule ([OQ-DES-OML56](#open-questions)) finds the blank directions differently from OpenVSP's
  own solve: by 0.019 mm and 0.38° on today's tail exported and imported, and 0.088 mm and 1.7°
  after an added station is widened 5% in OpenVSP. Where they set an angle or curvature, the two tools already build
  different surfaces, since the definition measures a free-form section's controls from the
  section's own outward direction, not from OpenVSP's (§3.1).
- **Joining at equal parameter is what the loft's own layout exists to avoid.** Where two stations'
  parameters run at different speeds against their shapes, it adds curvature and twist neither
  station has (§3.7). On a free-form station the speed in $t$ is set by whoever wrote `t`, and in a
  mixed span the other station's is OpenVSP's layout of its type (above). A designer writing `t`
  by hand will not match that layout unless they know it, so the two need not agree.

What a mismatch does to the surface is easiest to see between two stations of the same shape,
where the right surface is a straight prism. The figure takes today's nose with its 100 mm square
at x = 50 mm written by hand as a `bezier_spline`, and the identical rounded square 50 mm behind
it. One quarter of each section is unrolled into a straight line, the front station at the bottom
and the back station at the top, and each line joins the points with the same $t$, the points the
loft joins.

![one quarter of the hand-written square and its neighbor, unrolled, with lines joining points of equal t](img/oml_layout/t_twist.svg)

On the right, the designer has labeled the hand square's corner from $t$ = 0.4 to 0.6, as OpenVSP
labels the rounded square's. Every line runs straight along the body, corner to corner and side to
side, and the loft is the prism. On the left, the designer has spaced the labels evenly, so the
hand square's corner runs from $t$ = 1/3 to 2/3 and is labeled differently from its neighbor's.
The lines then slant. The hand square's corner starts at $t$ = 1/3, which on the rounded square is
still on the flat side, 6.7 mm before its corner begins. The point 18° into the hand square's corner
is at $t$ = 0.4, which is where the rounded square's corner begins. So the lines from the corner
cross the corner diagonally instead of running along it, and the rounded edge of the body is
wound around the body's axis, like a towel wrung slightly. Between the stations each such line
cuts across the curve of the corner like a chord, so the surface falls inside the prism there,
by up to 0.15 mm measured (a chord between two points 18° apart on a 10 mm radius sits 0.13 mm
inside the arc). Its surface leans by up to 4.1° from the prism's. The flat sides stay flat,
and their lines lean only within the side's own plane, by up to 7.6° (6.7 mm across in 50 mm
along), which does not change its shape. Where the label spacing changes at a knot, the surface
turns by up to 5.8° across a line along the body.

```mermaid
flowchart LR
    A["Free-form station<br/>knots at t = 0, 0.08, 0.17, ..."]
    B["Rounded rectangle<br/>corner from t = 0.33 to 0.83"]
    T["Equal t<br/>joins the points the labels pair,<br/>as OpenVSP does"]
    F["Matched features or lengths<br/>joins like shape to like shape"]
    A --> T --> B
    A --> F --> B
```

The question is how the loft divides the stations of a span that touches a free-form station
into pieces and joins them, both when both stations are free-form and when one is a rounded
rectangle or a circle.

A requirement is settled by the project owner: the loft of a span must not change because a
station elsewhere in the body is free-form. A span between two rounded rectangles or circles keeps
§3.3's layout wherever it is, and a span touching a free-form station is laid out from its own two
stations. A station that is not free-form can therefore be **two-sided**: laid out by this
question's rule on the side of a free-form neighbor and by §3.3 on the other side, as the nose's
first square is when its circle before it is made free-form. Where that station's controls are
set, its direction and curvature are fields over the station's own curve, the same on both sides
whatever the layout, so the two sides meet without a crease. Where they are blank, the whole-run
solve recommended by [OQ-DES-OML31](#open-questions) combines the points of every station of the run
through one layout of the whole run, which a two-sided station does not have. How such a run is
built is [OQ-DES-OML37](#open-questions); this question decides the layout of a span touching a
free-form station.

It covers spans in which each station's four sides carry the same controls or none, which is
every span of today's imports and of the hand-authored case measured below. A free-form station whose four sides carry different controls
stays refused, naming the span, until a shape needs it. So does a free-form station next to a
point, an ellipse or a spiral rounded rectangle, whose layouts in $t$ have not been measured. Which
outward direction a set angle or curvature is measured from on a `hermite_spline` or
`bezier_spline` is decided by [OQ-DES-OML35](#open-questions): the turned derivative over a quintic
speed. Nothing printed depends on this today; it decides whether an
imported file can be built at all (UC-OML-7). Blank controls are found by the whole-section solve
that OQ-DES-OML31 recommends, under the decided lengthwise rule; the measured cases' stations are
evenly spaced, so every span one unit and spacing by distance, which OQ-DES-OML32 recommends, give
the same result.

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

**Alternatives**

1. **OpenVSP's parameter.** Both stations of the span are laid out in OpenVSP's $t$: a free-form
   station by its knots' `t`, a rounded rectangle or circle as OpenVSP lays it out (above), each
   exact piece mapped evenly in length or angle onto its interval of $t$. Both are cut at every
   boundary either has, by exact subdivision, pieces are joined at equal $t$, each piece's share of
   $v$ is its interval of $t$, and nothing is reparameterized.
   *Benefits.* Whoever writes a free-form station decides through its `t` which points are joined,
   and can change it. Written to match its neighbor, the hand-authored square is within 0.0027 mm
   and 0.07° of today's exact nose in the span to the identical square beyond it. That is the
   error of the hand-written cubic corners. It joins the points OpenVSP joins, whichever tool wrote
   the stations, so where the controls are set with no angle or curvature the FreeCAD loft is
   OpenVSP's surface of the same stations: within 0.0000 mm and 0.000° between the tail's two end
   stations written as free-form. Where controls are blank, the decided lengthwise rule departs
   from OpenVSP's own solve (OQ-DES-OML56), the same under every alternative here: today's tail as
   exported and imported is 0.019 mm and 0.38° from OpenVSP and 0.086 mm and 1.7° from today's
   exact loft, closer to that loft than OpenVSP's own surface (0.103 mm and 1.9°, the export's
   error); after an added station is widened 5% in OpenVSP it is 0.088 mm and 1.7° from OpenVSP.
   In mixed spans it is within 0.024 mm and 0.60° of OpenVSP on the tail with its rounded-rectangle
   ends kept and 8 free-form stations between, all blank, and 0.020 mm and 0.32° on the nose with
   its circle and square ends kept, whose controls are set. Patches are cubic around the body between free-form
   stations (degree
   5 × 3), and 5 × 11 at most in the mixed tail. Every case built in FreeCAD as one valid closed
   solid: the imported tail 593,236.1 mm³, the mixed tail 593,201.2 mm³ (today's exact tail is
   593,167.6 mm³), the mixed nose 897,585.3 mm³. A station's $t$ is its own, so cutting it at
   another span's boundaries does not move its points: a blank station between two spans laid out
   this way has the same layout on both sides, and a run of them can be solved together with no
   layout beyond its spans' own. With the nose's 85 mm circle made free-form and every control set,
   the span beyond its square is unchanged (0.0000 mm), the square is two-sided with no crease
   across it (0.000°), and the body builds as one valid closed solid.
   *Drawbacks.* It joins what OpenVSP joins, including the twist where the two stations' $t$ does
   not agree, so a designer who writes `t` must write it to match the neighbor. The hand-authored
   square written evenly, each segment a third of its quarter, is 0.15 mm and 4.1° from the
   straight prism it should make with the identical square beyond it, and 0.76 mm and 8.1° from
   today's nose in the span from the circle, with up to 5.8° along the body. Written in proportion
   to length, the usual default, it is 0.025 mm and 1.8°, and 0.018 mm and 0.95°. Matching a
   rounded rectangle means writing OpenVSP's layout of it (above), which a designer has to know or
   be given. Even then the span from the circle is 0.18 mm and 2.2° from today's nose, OpenVSP's own
   twist between a circle and a square at equal $t$. Between two free-form stations whose knots are spaced differently (the front station's
   respaced evenly, the back station's as exported, up to 0.042 apart in $t$), it is 0.042 mm and
   2.4° from the exact loft of the same shapes. In mixed spans the export's stations are spaced
   in the export's own $t$, which is not OpenVSP's layout of the neighboring rounded rectangle: the
   mixed tail is 0.27 mm and 9.9° from today's exact tail, against 0.086 mm and 1.7° with every
   station free-form, and the mixed nose 0.027 mm and 1.5° from today's exact nose, worst in
   the span from a free-form station to its square. A speed step at a joint gives the surface an edge
   where the two stations' steps differ, as in OpenVSP: up to 4.2° along the body in the two-sided
   nose's span from the free-form circle to the square, which is itself 0.30 mm and 5.7° from
   today's exact nose there. Cutting at every boundary multiplies the patches: 1,296 on the
   imported tail where alternative 3 has 432, with every station of the run cut alike.
   *Prerequisites.* The blank-control loft (IP-OML-34) for spans whose controls are blank;
   OQ-DES-OML35's quintic speed (decided) for a station that sets a nonzero angle or curvature.
2. **OpenVSP's parameter, with each station's speed made continuous.** As alternative 1, then
   every piece other than a circular arc is composed with the loft's monotone polynomial (§3.3 item
   4, as a half side is), so that its station's speed is continuous at every joint. Arcs keep their
   own parameter, as the loft's corners do; reparameterizing them too reached degree 33 around the
   mixed tail, above FreeCAD's 25, and was refused.
   *Benefits.* No edge from a speed step at a free-form station's knot or a half side's end.
   Between free-form stations it is as close to OpenVSP as alternative 1, 0.019 mm and 0.38°
   unedited and 0.088 mm and 1.7° edited, that being the lengthwise rule's departure, and under the
   prototype's lengthwise rule it built as the same valid closed solid. In mixed spans it is within
   0.024 mm and 0.82° of OpenVSP on the tail and 0.019 mm and 0.33° on the nose. On the two-sided nose with every control set, as alternative
   1: the span beyond the square unchanged, no crease across the square, one valid closed solid, and
   at most 0.37° along the body where alternative 1 has 4.2°. On the hand-authored square, at most
   0.52° along the body where alternative 1 has up to 5.8°.
   *Drawbacks.* Degree 9 around the body between free-form stations instead of 3, and 17 in the mixed
   tail, 8 below FreeCAD's limit instead of 14. It departs from OpenVSP wherever the speed does
   step, by 0.003 mm on the mismatched pair. Its joins are still OpenVSP's, so it keeps
   alternative 1's twist: 0.043 mm and 2.4° on the mismatched pair, 0.27 mm and 9.7° on the mixed
   tail and 0.027 mm and 1.5° on the mixed nose from the exact shapes. It keeps alternative 1's
   dependence on the `t` a designer writes: at each spacing the hand-authored square's departures
   from today's nose are within 0.03 mm and 0.7° of alternative 1's, 0.14 mm and 4.3° from the
   straight prism when written evenly. A speed step can remain at
   an arc's ends, where the arc keeps its own parameter. A station's speed is set from its span's
   shares, so laid out from its own two stations, a blank station between two free-form spans has
   a different layout on each side, the case of OQ-DES-OML37; the cases above were measured with
   every station of a run laid out alike.
   *Prerequisites.* As alternative 1.
3. **Segment by segment.** Segment $k$ of one station is joined to segment $k$ of the next, whatever
   their $t$, with shares by averaged length and each station's speed made continuous, as the loft
   does for today's types with the segments as its pieces. Stations with different numbers of
   segments are refused, naming the span.
   *Benefits.* Joins the designer's points to each other: the mismatched pair is 0.002 mm and
   0.08° from the exact loft, where alternatives 1 and 2 are 0.042 mm and 2.4°. Fewest patches.
   *Drawbacks.* It is not what OpenVSP shows: 0.030 mm and 2.7° from OpenVSP on the mismatched pair.
   Where knots of the same index mark different features, it joins different features. On the
   imported tail the export's quarter points replace a different knot at each station, so it is
   0.51 mm and 13.4° from OpenVSP and 0.43 mm and 6.5° from today's exact loft. The tail's mirror
   plane then crosses its stations at different $v$, so the symmetry cell does not close (62 free
   edges), though the whole body built as a valid solid of 593,133.5 mm³ under the prototype's
   lengthwise rule. It refuses every mixed
   span measured, since a rounded rectangle has 12 segments, a circle 4 and the export's
   `bezier_spline`s 48, and it refuses any two free-form stations whose segment counts differ,
   which an edit in OpenVSP or by hand that adds a point produces, so it was not measured on the
   two-sided nose. It refuses the hand-authored square's body too, whose circle-to-square span
   joins 8 pieces to 12. Its shares are averaged over the span's stations, so a blank station between two such
   spans has a different layout on each side (OQ-DES-OML37). Degree 9 around.
   *Prerequisites.* As alternative 1.
4. **Matched length within each quarter.** Each station is divided at its quarter points ($t$ = 0,
   1, 2, 3). Within each quarter, both stations are cut at every fraction of the quarter's length at
   which either has a joint (a knot, or a half side's end), by exact subdivision at
   the parameter where that length is reached. Pieces are joined in order, shares are by averaged
   length, and each station's speed is made continuous as in alternative 2. This carries the loft's
   own rule, shares by length rather than by parameter, to stations with no sides or corners to
   match.
   *Benefits.* It does not depend on how either station spaces its $t$: respacing a station's knots
   changes nothing (2.0601 mm from the exact loft whether the two end stations' knots are spaced
   alike, evenly or mismatched). On the mixed tail it is the closest to today's exact tail, 0.22 mm
   and 5.4° where alternatives 1 and 2 are 0.27 mm and 9.9° and 9.7°, because it does not follow the
   mismatch between the export's $t$ and OpenVSP's layout of the rounded rectangles. On the
   two-sided nose it is the closest to today's exact nose in the span from the free-form circle to
   the square, 0.055 mm and 0.78° where alternatives 1 and 2 are 0.30 and 0.33 mm and 5.7° and
   5.8°, and with every control set it leaves the span beyond the square unchanged. A designer
   writing a free-form section by hand need not know any layout: the hand-authored square gives
   the same surface whichever `t` is written, within 0.0027 mm and 0.07° of today's exact nose in
   the span to the identical square (the cubic corners' own error) and 0.024 mm and 0.81° in the
   span from the circle. Its symmetry cell closes and builds as a valid solid of 897,615.6 mm³,
   with at most 0.51° along the body.
   *Drawbacks.* Length fractions are not features. Where two stations' corners take different
   fractions of their quarters, it joins one station's corner to the other's side, so the surface
   twists: 2.06 mm and 16.7° from the exact loft between the tail's two end stations written as
   `bezier_spline`s, where every other alternative is 0.002 mm and 0.08°. The designer has no way to
   correct that within the span, since nothing they write changes which points it joins. The
   hand-authored square does not show it: its corners take the same fraction of each quarter as
   its neighbor's. On the imported tail it is
   0.13 mm and 5.0° from OpenVSP and 0.22 mm and 5.4° from today's exact loft, where alternative 1
   is 0.086 mm and 1.7°. It is never what OpenVSP shows: 0.37 mm and 10.7° from OpenVSP on the
   mixed tail, and 0.063 mm and 0.80° on the mixed nose, which is 0.055 mm and 0.94° from today's
   exact nose (alternative 1: 0.027 mm and 1.5°). It cuts at every fraction
   any station has: 3,996 patches on the imported tail, three times alternative 1's. Degree 9
   around between free-form stations, 17 in the mixed tail with arcs kept in their own parameter (33,
   refused, without). On the two-sided nose the mirror planes cross its stations at different $v$,
   so the symmetry cell does not close (44 free edges), though the whole body builds as a valid
   solid of 897,457.6 mm³. As alternative 2, a blank station between two such spans has a different
   layout on each side (OQ-DES-OML37).
   *Prerequisites.* As alternative 1.

**Recommendation**

Alternative 1, though a designer who writes free-form sections by hand pays for it, as the
hand-authored square shows. Its case does not depend on where a station came from. The section's
`t` is the one thing in the definition that says which of its points goes with which point of the
next station, and alternative 1 is the only one that honors it. So whoever writes the section,
in the definition or in OpenVSP, can see and correct which points are joined. The
same choice joins the points OpenVSP joins, so where the controls are set with no angle or
curvature the FreeCAD loft is the surface OpenVSP builds from the same stations, and a definition
written in FreeCAD keeps its shape when exported. Where controls are blank the decided lengthwise
rule departs from OpenVSP's solve whatever the layout, by 0.019 mm and 0.38° on the imported tail
and 0.088 mm and 1.7° once it is edited (OQ-DES-OML56 accepted that departure), and alternative 1
is still the closest to OpenVSP of the four. Alternative 1 is also
the cheapest construction, cubic around the body between free-form stations.

The cost falls on hand authoring. A `t` written without regard to the neighbor twists the span,
by 4.1° between two identical squares when written evenly, and matching a rounded rectangle means
writing OpenVSP's layout of it. The twist is a fault of the definition the designer can see and
fix, in OpenVSP or in FreeCAD, not a fault of the construction. Alternative 4 removes it on the
hand-authored square, and that is its real case, but it takes the correction out of the
designer's hands. Where two stations' corners take different fractions of their quarters it
joins unlike parts of the shape, by 2.06 mm and 16.7° between the tail's end stations, and
nothing the designer writes changes that. On every all-free-form case that costs more than the twist
it removes, by a factor of 2.5 to 1,000 in distance, and it is never what OpenVSP builds. A tool
that writes a free-form section's `t` to match a neighbor's layout would answer alternative 1's
cost without changing the construction ([OQ-DES-OML38](#open-questions)): matching normal
directions, it brings the tail's hand-written station to within 0.072 mm and 1.6° of the exact
loft, against 2.09 mm and 17.9° under alternative 4. Alternative 3 joins features better only where knots of
the same index mark the same feature, which the export's own files do not satisfy, and it cannot
join a free-form station to any other type, so it refuses the hand-authored square's body. The mixed cases also
show why the export writes every station of a span as an `EDIT_CURVE` (§5): kept as rounded
rectangles, the tail's end stations meet the export's `EDIT_CURVE`s at a twist of 10° in OpenVSP
itself.

The requirement that a span's loft not depend on a free-form station elsewhere favors it further.
Every alternative meets it where controls are set: on the two-sided nose the span beyond the
square is unchanged under each. Where controls are blank, alternative 1 is the only one whose
layout of a station is the same on both of its sides between free-form spans, because $t$ is the
station's own, so the whole-run solve works on a run of free-form spans without any layout wider
than a span. Alternatives 2 to 4 set a station's speed or shares from its span, so every blank
station between free-form spans would meet OQ-DES-OML37's question, not only a two-sided one.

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

- It depends on how [OQ-DES-OML34](#open-questions) joins free-form stations: under a joining rule
  that makes the speed continuous, a span whose two stations both set angles reaches degree 39 on
  today's nose (30 with its end stations kept as a circle and a square) and is refused, so today's
  nose builds only under OQ-DES-OML34's alternative 1.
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

### OQ-DES-OML37 — How the loft builds a blank station whose two sides are laid out differently — OPEN

**Problem**

Terms used here:

- A **station** is one cross-section of the body at a position along it. A **span** is the
  surface between two neighboring stations. At each station the designer may set, per side
  (right, bottom, left, top) and toward each neighbor, a lengthwise **direction** (an angle from
  the body axis and a strength) and a **curvature**, or leave them **blank**. A station's
  **continuity** (0, 1 or 2) says whether the surface's direction and curvature must match across
  it.
- In a span the loft is a quintic in the lengthwise parameter $s$ with rows $C$, $C + D/5$ and
  $C + 2D/5 + E/20$ at each end, where $C$ is the station's curve, $D$ its lengthwise direction
  vector and $E$ its lengthwise curvature vector, each a field over the station's curve.
- A **run** is a maximal group of spans joined at stations where the continuity still has something
  to work out on that side: C1 with the side's direction blank, or C2 with its direction or
  curvature blank. Each side has its own run. The **whole-run solve** ([OQ-DES-OML31](#open-questions), recommended alternative) finds every
  blank $D$ and $E$ in a run as a fixed weighted sum of the run's own station curves plus its set
  controls. A weighted sum of curves is a curve only once it is known which point of each station
  is added to which: the solve needs one **layout** for the whole run, a matching of the points of
  every station of the run.
- A **free-form station** is one whose section is a `polygon`, `hermite_spline` or `bezier_spline`
  (§3.1). A span touching one is laid out by the rule [OQ-DES-OML34](#open-questions) decides, from
  its own two stations; every other span keeps §3.3's layout (12 pieces, shares by averaged length,
  speed continuous at the joints). The project owner requires that a span's loft not change because
  a station elsewhere in the body is free-form.
- A **two-sided station** is a station that is not free-form, with a span touching a free-form
  station on one side and an ordinary span on the other. It is laid out in OpenVSP's parameter $t$
  on the first side and by §3.3 on the second, and the two layouts match its points to its
  neighbors' differently.

Where a two-sided station's controls are set, its $D$ and $E$ are given directly as fields over its
own curve, the same on both sides, and nothing more is needed. On today's nose with its 85 mm circle
made free-form, the first 100 mm square is two-sided: with its controls set, the body builds as one
valid closed solid with no crease across the square, and the span beyond it is unchanged
([OQ-DES-OML34](#open-questions)). Where its controls are blank, the whole-run solve has no single
layout to combine the run through, and the loft cannot be built as decided. Nothing printed depends
on this: today's nose and tail have no free-form station, and their exports import with every
station free-form. It arises when a designer makes one station free-form beside a run of blank
rounded rectangles or circles, in OpenVSP or in the definition. The question is how the loft
builds such a station.

Three ways were considered and are not posed. Refusing such a station, which the first posing
recommended, is ruled out: the project owner decided on 2026-12-11 that every mix of set and blank
controls is built, never refused. Laying out the whole run in $t$ (as the prototype did) builds a
valid closed solid, but the ordinary span then changes because of the free-form station two
stations away, which the settled requirement forbids. On the nose with the square blank it moves
the span from the square to the end by 0.171 mm and 1.57°, against the same body with the circle
exact. Carrying the solve through both layouts, by mapping one layout's parameter onto the other's,
cannot be built exactly under OQ-DES-OML34's alternative 1: on a corner, $t$ runs evenly in angle,
and no rational parameter of a circular arc does, so the map is not rational.

*Re-posed 2026-12-15: alternative 1, refusing the station, was removed, since blank controls are
always built (decided 2026-12-11); the remaining two were renumbered and every figure re-measured
under the decided lengthwise rule (least jerk, then least bending; OQ-DES-OML56). The recommendation
moved from refusing to the side-midpoint solve with set controls.*

**Alternatives**

1. **Solve it at the middle of each side and set the result.** The whole-run solve is applied to
   the four lengthwise lines through the stations' side midpoints only, which need no layout, and
   the two-sided station's $D$ and $E$ there become its set angle, strength and curvature on each
   side. The part of $E$ along $D$, which a set curvature cannot express, is dropped. The run then
   ends at the station, and the stations on each side are solved as their own runs.
   *Benefits.* Locality holds exactly: on the nose the square receives the same controls (angle
   3.853°, strength 1.3305, curvature −0.3069) whether the circle before it is free-form or exact,
   and the span beyond is unchanged (0.0000 mm). It builds as one valid closed solid with no crease
   across the square. The solved values are ordinary controls that the export can write.
   *Drawbacks.* One value per side cannot follow a section that changes shape: the square's corners
   then do not follow the run. On the nose it is 3.18 mm and 16.1° from the whole-run solve in the
   span before the square and 2.16 mm and 12.1° in the span after it, with or without the free-form
   station. The dropped part of $E$ is 0.59 per length scale against 0.35 across $D$. A designer who
   leaves the square blank gets this surface, different in kind from blank controls elsewhere.
   *Prerequisites.* None.
2. **Solve it at the middle of each side and keep $E$ whole.** As alternative 1, with $E$'s part
   along $D$ carried as well, spread across the corners as set controls are.
   *Benefits.* As alternative 1: exact, local (0.0000 mm in the span beyond), one valid closed solid.
   *Drawbacks.* Further from the whole-run solve than alternative 1: 3.38 mm and 16.7° in the span
   before the square, 2.18 mm and 12.2° after it. The definition has no control for $E$'s part along
   $D$, so the solved station cannot be written as set controls.
   *Prerequisites.* A control for curvature along the direction, in the definition and the export.

**Recommendation**

Alternative 1. Both alternatives meet the locality requirement in the same way, and both depart
from the whole-run solve by about the same amount, because one value per side is spread around a
section that turns from circle to square. Alternative 1 is the closer of the two (3.18 mm against
3.38 mm), and its result is ordinary set controls, which the definition and the export already
hold, so the station the designer left blank can be written out and read back. Alternative 2 would
need a new control for no gain in accuracy. The departure from the whole-run solve is real: a
designer who leaves such a station blank gets a surface up to 3.2 mm and 16° from what the same
station gives when no free-form station is near. If OQ-DES-OML31 decides its alternative 2, the side-midpoint solve for every
blank station, this question is moot, since that solve needs no layout.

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

### OQ-DES-OML38 — Whether a tool writes a free-form station's `t` from its neighbor, and by which rule — OPEN

**Problem**

Terms used here:

- A **free-form station** is one whose section is a `polygon`, `hermite_spline` or
  `bezier_spline` (§3.1): a closed chain of straight or cubic segments through points the
  designer places. Each segment end is a **knot**.
- Every section has a **section parameter** $t$, a number that says how far around the section a
  point is, counted in quarters of a turn: 0 at the middle of the right side, 1 at the middle of
  the bottom, 2 at the left, 3 at the top. It is OpenVSP's $t$. A free-form section's field `t`
  gives each knot its $t$; it moves no point, it only labels the points, and whoever writes the
  section writes it.
- OpenVSP gives its other section types a $t$ of its own. On a **rounded rectangle** each straight
  half side runs at the rate of the rectangle without its rounding, and each corner takes the rest
  of its quarter, its middle at $t$ = 0.5, 1.5, 2.5 or 3.5. On a circle $t$ runs evenly in angle.
- [OQ-DES-OML34](#open-questions) recommends that the loft join a free-form station to its
  neighbor at **equal $t$**: the point at each $t$ on one station is joined to the point at the
  same $t$ on the next. Where the two stations' $t$ do not mark corresponding points, the surface
  twists: the lines the loft draws from one station to the next, which should run along the body,
  slant across it, so a rounded corner on one station is joined partly to a flat side on the next
  and the body's rounded edge winds around its axis. OQ-DES-OML34 draws this.

So under that recommendation a designer who writes a free-form section must also write `t` to
match the neighbor, and the twist is the price of getting it wrong. Measured on today's nose with
its 100 mm square at x = 50 mm written by hand as a `bezier_spline` with `t` spaced evenly (each
segment a third of its quarter), the span to the identical square beyond it is 0.15 mm and 4.1°
from the straight prism it should be, and the span from the 85 mm circle before it is 0.76 mm
and 8.1° from today's exact nose. Matching means knowing OpenVSP's layout of the neighbor.

A **tool** could write `t` instead. Given a free-form station and a neighbor, it would set each
knot's `t` to the neighbor's $t$ at the point that corresponds to that knot, leaving the
section's points, and so its shape, unchanged. This question is whether to provide one and which
correspondence it uses. Which neighbor it reads where the two differ is
[OQ-DES-OML39](#open-questions), and what it does with a `hermite_spline`, whose shape moves
with `t`, is decided ([OQ-DES-OML40](#open-questions): it converts the section to a `bezier_spline`
first). The loft itself is unchanged: the tool only writes a
field of the definition, which the designer can still edit, so every alternative is buildable as
OQ-DES-OML34's alternative 1 is.

The question matters only if OQ-DES-OML34 lays spans out in $t$ (its alternatives 1 and 2); its
alternative 4 does not use `t`. Nothing printed depends on it today.

```mermaid
flowchart LR
    K["Knot of the free-form station"]
    L["Rule L: same fraction<br/>of the quarter's length"]
    P["Rule P: same polar angle<br/>about the center"]
    G["Rule G: same outward<br/>normal direction"]
    R["Neighbor's t there<br/>becomes the knot's t"]
    K --> L --> R
    K --> P --> R
    K --> G --> R
```

*Posed 2026-12-15, at the project owner's request to investigate the tool OQ-DES-OML34's
recommendation names as the answer to its cost for hand authoring.*

**Alternatives**

1. **No tool.** The designer writes `t`, with OpenVSP's layout of each section type documented
   here (§3.1, OQ-DES-OML34) so that it can be matched by hand.
   *Benefits.* Nothing to build or maintain. The designer keeps full control of `t`.
   *Drawbacks.* Matching is arithmetic the designer must do, and the obvious choices twist the
   surface. Written evenly, the hand square is 0.15 mm and 4.1° from the prism and 0.76 mm and 8.1°
   from the circle. Written as OpenVSP lays out the station's own shape, it is right against an
   identical neighbor but not against a different one: on today's tail, its 100 × 100 mm station
   written that way is 0.54 mm and 9.6° from the exact loft to the 30 × 60 mm station, where
   written evenly it is 0.30 mm and 6.6°.
   *Prerequisites.* None.
2. **Rule L, length fraction.** Each knot's `t` is the neighbor's $t$ at the same fraction of the
   same quarter's length, the quarters taken from the station's own knots at `t` = 0, 1, 2 and 3.
   It writes OQ-DES-OML34's alternative 4 correspondence into `t`.
   *Benefits.* Defined against every neighbor type, the circle included. Against the identical
   square it writes OpenVSP's layout exactly (0.0027 mm and 0.07°, the cubic corners' own error).
   Against the circle, 0.048 mm and 0.70° in the span from it.
   *Drawbacks.* It fails as alternative 4 does wherever the stations' corners take different
   fractions of their quarters: on the tail, 1.87 mm and 18.9° from the exact loft, with a crease
   of 11.5° along the body.
   *Prerequisites.* OQ-DES-OML34 deciding a layout in $t$.
3. **Rule P, polar angle.** Each knot's `t` is the neighbor's $t$ at the same angle about the
   section's center.
   *Benefits.* Simple, and defined against every neighbor that every ray from the center crosses
   once. Against the identical square it writes OpenVSP's layout exactly.
   *Drawbacks.* Worst on every case where the stations differ: 3.31 mm and 29.3° on the tail, and
   against the circle 0.084 mm and 2.4°, then 0.052 mm and 2.6° in the span beyond. It is undefined
   for a section a ray from the center crosses twice, such as a deep keel; that case was not
   measured.
   *Prerequisites.* As alternative 2.
4. **Rule G, normal direction.** Each knot's `t` is the neighbor's $t$ at the point whose outward
   normal points the same way. Where both stations have a straight stretch with that normal, the
   knot goes to the same fraction of the neighbor's stretch. Where the free-form station has a
   straight stretch and the neighbor has none with its normal, every knot on it would get one
   $t$, and the rule refuses, naming the station.
   *Benefits.* It joins side to side and corner to corner whatever the stations' proportions,
   which no other rule does: on the tail, 0.072 mm and 1.6° from the exact loft and within 117 mm³
   (0.02%) of its volume, where every other choice is 0.30 mm and 6.6° or worse. Against the
   identical square it writes OpenVSP's layout exactly.
   *Drawbacks.* It refuses against a circle wherever the free-form station is straight, which the
   hand square is. The normal of a section with a concave stretch turns back, so the rule cannot
   map it one to one and would refuse; not measured. Up to 2.5° along the body on the tail, from
   the speed steps alternative 1 keeps.
   *Prerequisites.* As alternative 2.
5. **Rule G, with rule L where G refuses.** As alternative 4, and where it refuses, rule L for the
   whole station.
   *Benefits.* Always gives a `t`. Rule G's result wherever G applies (0.072 mm and 1.6° on the
   tail), and rule L's against a circle (0.048 mm and 0.70°).
   *Drawbacks.* Which correspondence the designer gets depends on the neighbor's shape, and the
   fallback carries rule L's failure on differing proportions to every case where G refuses.
   *Prerequisites.* As alternative 2.

**Recommendation**

Alternative 5. Rule G is the only correspondence that holds when the two stations' proportions
differ, by a factor of four in distance over the next best on the tail, and differing proportions
are the ordinary case between stations of a body. Rule L is the best of the rest against a circle,
where G cannot work, so falling back to it gives the designer a `t` in every case. The `t` the tool
writes is a starting point the designer can see and edit, so the fallback's weakness is visible,
not hidden in the construction. Alternative 1 leaves the designer the arithmetic that produced
the 4.1° and 9.6° twists measured. If OQ-DES-OML34 chooses its alternative 4, this question
lapses.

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

### OQ-DES-OML39 — Which neighbor a tool reads when a free-form station's two neighbors differ — OPEN

**Problem**

**The question:** if the project provides a tool that writes a free-form station's `t` labels for
the designer ([OQ-DES-OML38](#open-questions), still open), and the station's two neighbors are
laid out differently, which neighbor should the tool match? This is about the labels a tool
writes into the definition, not about how the loft is built: the loft always joins the station to
both of its neighbors, by the same rule.

**Why there is a choice.** A free-form station (`polygon`, `hermite_spline` or `bezier_spline`,
§3.1) is a chain of segments the designer draws. Each segment end, a knot, carries a number `t`
saying how far around the section it is: 0 at the middle of the right side, 1 at the bottom, 2 at
the left, 3 at the top, 4 back at the start. `t` moves no point. If the loft joins stations at
equal $t$ (the recommendation of [OQ-DES-OML34](#open-questions), still open), the labels decide
which point of the station is joined to which point of each neighbor, and where they do not mark
corresponding points the surface twists. A station has one set of labels, and both spans it
touches use them: the span from the station before it and the span to the station after it. When
the two neighbors lay out their own $t$ differently, as a circle and a square do, labels that match
one neighbor do not match the other, and the other span twists slightly. The tool has to pick.

**How it arose.** OQ-DES-OML34's recommendation leaves the designer to write `t` to match the
neighbor. OQ-DES-OML38 asks whether a tool should write it instead, and by which rule. This
question and [OQ-DES-OML40](#open-questions) are details of that tool. This one lapses if
OQ-DES-OML38 decides for no tool, or if OQ-DES-OML34 decides a layout that does not use `t`.

Measured on today's nose with its 100 mm square at x = 50 mm written by hand as a `bezier_spline`,
between the 85 mm circle before it and an identical square after it, no choice is best in both
spans. Matching the square leaves 0.18 mm and 2.2° in the span from the circle. Matching the
circle (rule L, since rule G refuses there) leaves 0.014 mm and 1.35° in the span to the square.
Nothing printed depends on this today.

*Posed 2026-12-15, with OQ-DES-OML38.*

*Re-posed 2026-12-15: the Problem now opens with the question, says that it concerns the labels a
tool writes and not the loft, and says how it arose, at the project owner's question; the
alternatives and the recommendation are unchanged.*

**Alternatives**

1. **The designer names the neighbor.** The tool takes the neighbor as an argument, with no
   default.
   *Benefits.* The designer decides which span matters: against the square, 0.0027 mm and 0.07° in
   the span to it and 0.18 mm and 2.2° in the span from the circle; against the circle, 0.048 mm
   and 0.70° and 0.014 mm and 1.35°.
   *Drawbacks.* The designer must understand the trade to choose, and must choose every time.
   *Prerequisites.* OQ-DES-OML38 deciding for a tool.
2. **The average of both.** Each knot's `t` is the mean of what the rule writes against each
   neighbor (against an end station, its one neighbor).
   *Benefits.* No choice for the designer, and neither span is left at its worst: 0.11 mm and 1.39°
   in the span from the circle and 0.0036 mm and 0.67° in the span to the square, with at most 0.31°
   along the body.
   *Drawbacks.* Neither span is matched: the span to the square is nine times its best angle, the
   span from the circle twice its best. The mean of two `t` sequences can come out of order when
   the neighbors differ greatly, which the tool would then refuse; not seen on this case.
   *Prerequisites.* As alternative 1.

**Recommendation**

Alternative 1. Which span should be matched depends on what the designer is shaping, and the
average serves neither: it leaves 1.39° and 0.67° where naming a neighbor gets one span to 0.07°.
Requiring the argument keeps the trade visible. Alternative 2 would suit a designer who wants no
decision, and could be added later as an explicit choice.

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

- It applies only if [OQ-DES-OML38](#open-questions) decides for a tool.

**Where it is recorded**

This question, and OQ-DES-OML38's description of the tool; no plan item until OQ-DES-OML38 is
decided.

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

### OQ-DES-OML42 — Must the surface between two circles stay exactly round when a blank control lets a square further on shape it? — OPEN

**Problem**

**The question:** a designer may leave a circle's loft controls blank, so that the loft works out
how the surface leaves that circle from the stations around it. If a station further along is a
square, the result is not the same all the way round the circle, and the surface between that
circle and the circle before it, which one would expect to be perfectly round, comes out slightly
out of round. Should the loft accept that, or force the worked-out values to be the same all the
way round the circle so that the span stays round?

**Terms.**

- A **station** is one cross-section of the body; the surface between two neighboring stations is a
  **span**.
- A station's **controls** say how the surface leaves it along the body: the direction of the
  lengthwise lines there (their slope) and how sharply they bend (their curvature). A designer may
  set them, or leave them blank (decided 2026-12-11).
- Each station also states its **continuity**: C0, the surface only meets there; C1, its slope
  carries across smoothly; C2, its curvature carries across too.
- A **blank control is worked out** so that the stated continuity holds. That is not a calculation
  at one station: a blank station's values depend on both its neighbors, and theirs on the stations
  beyond, until a station where the continuity leaves nothing to work out. That group of stations is
  a **run**: the stations with something to work out, plus the station at each end that stops it.
  Every blank value in a run is a weighted sum over every station of the run, its two end stations
  included ([OQ-DES-OML31](#open-questions)), so every station of the run shapes every span in it.
- **Runs are found side by side.** Controls are set per side (right, bottom, left, top), and each
  side has its own run. On one side, a station stops the run when it is C0; when it is C1 and sets
  that side's direction; or when it is C2 and sets that side's direction and curvature both. A C2
  station that sets its direction but leaves its curvature blank does not stop the run, because
  the curvature must still carry across it. A station that sets the top side and leaves the right
  side blank stops the top side's run but not the right side's.
- A **symmetry the run shares** is one that every station of the run has, counting both its section
  and its settings (which controls are set, and to what). A symmetry that only some of its stations
  have is not shared.

**An example.** Today's nose has a small circle at its tip, an 85 mm circle 6 mm behind it, then a
100 mm square with 10 mm corners at 50 mm and again at 100 mm. Leave the 85 mm circle's controls
blank, at C2. Its slope is then worked out from its neighbors, and the square pulls on it: the
lengthwise line that will end at a corner of the square, 66.6 mm from the axis, has further to go
outward than the line that ends at the middle of a side, 50 mm from the axis. So the worked-out
slope at the circle leans outward more toward the corners than toward the sides (panel B). In the
span from the tip circle to the 85 mm circle, both stations are circles, but the surface leaving the
85 mm circle is not the same all the way round, so that span is no longer exactly a surface of
revolution (panel A).

![on today's nose with the 85 mm circle's controls blank, the line through a corner leaves that circle steeper than the line through a side's middle, and the solved slope around the circle leans outward more toward the square's corners](img/oml_layout/run_symmetry.svg)

How far out of round the span between the two circles is, measured on the nose lofted whole:

| Controls | Span between the two circles, out of round |
| --- | --- |
| All set (today) | 0 |
| The 85 mm circle blank, C2 | 0.0181 mm |
| The 85 mm circle and the first square blank, C2 | 0.0082 mm |
| The 85 mm circle blank, the first square blank but C0, which ends the run | 0.0032 mm |
| Every control blank | 0.102 mm |

**Why it has to be decided.** §3.4 item 7 requires every span to keep each symmetry its two
stations share; a span between two circles must be a surface of revolution. It was written when
every control was set, and then a span depends on its two stations alone, so the rule always held.
With blank controls a span depends on its whole run, and the smoothest surface the continuity
allows breaks the rule wherever a run mixes circles with stations that are not round. Either the
rule is restated or the solve is constrained to keep it.

**What is not affected.** The body's mirror planes: every station is symmetric about each of them,
since a slew that would break one is not allowed ([OQ-DES-OML20](#open-questions)), so every run
is, and the solve kept all three planes exactly in every case measured. Set controls:
a station whose controls are set ends the run, and a span between two such circles is exactly
round. Today's nose and tail set every control, so no part changes; the question applies to every
definition with blank controls.

*Posed 2026-12-15, from the project owner's observation that a sequence of stations can share a
derived symmetry that depends on their continuity.*

*Re-posed 2026-12-16: alternative 3 restated after OQ-DES-OML20 made a station's named symmetry a
tie on entered values, as in OpenVSP; forcing solved values to it is now a second meaning, which
the alternative says. The measurements and the recommendation are unchanged.*

*Re-posed 2026-12-15: rewritten at the project owner's request because it was not clearly stated.
It now opens with the question in plain terms, defines its terms, and works through the nose's
example with a figure; the alternatives and the recommendation are unchanged in substance. The same
day, after the project owner asked what a run and its shared symmetries are, the terms were
tightened: a run includes the stations that end it, runs are found side by side and stop where the
continuity leaves nothing to work out, and a shared symmetry is one every station of the run has.*

*Re-posed 2026-12-15: every measurement repeated with the lengthwise rule OQ-DES-OML56 decided
(least jerk, then least bending), and alternative 1's claim to be OpenVSP's surface removed, since
that rule departs from OpenVSP wherever a control is blank.*

**Alternatives**

1. **Accept it: a span keeps only the symmetries its whole run shares.** Item 7 is restated: a span
   is guaranteed every symmetry that all the stations shaping it have in common. Where its two
   stations set their controls, those are its own two stations, as today. Where a control is blank,
   they are every station of its sides' runs, their end stations included. A symmetry that only some of
   them have is not kept in general. In the example the run is the tip circle, the 85 mm circle and
   the first square; what all three have in common is the square's symmetry (its four mirror lines,
   through the sides' middles and through the corners, and quarter turns), so the span between the
   circles keeps that but is not exactly round. The worked-out values are used as solved.
   *Benefits.* The surface is the one the decided lengthwise rule gives, with nothing added to it.
   A designer who wants the span exactly round sets that circle's controls, which ends the run
   there.
   *Drawbacks.* A span between two circles is not exactly round when its run reaches a square:
   0.0181 mm with one blank circle on the nose, 0.102 mm with every control blank.
   *Prerequisites.* None.
2. **Force it: each blank circle's worked-out values are made the same all the way round.** The
   solve is constrained so that a blank station's worked-out slope and curvature keep every symmetry
   it shares with either neighbor. For a circle beside a circle that is every rotation, so the
   values are made uniform round the circle, which is the form a set control has on a circle.
   *Benefits.* Item 7 stands as written, and a span between two circles is always exactly round.
   *Drawbacks.* The surface is no longer the one the decided lengthwise rule gives. Making the
   circle's values uniform moves the surface by 0.011 mm in the span between the circles but by
   0.55 mm in the next span, from the circle to the square, with one blank circle, and by 0.060 mm
   and 0.78 mm with every control blank: up to 30 times the out-of-roundness it removes, in the
   span the designer did not ask to be round.
   *Prerequisites.* The constraint added to OQ-DES-OML31's solve.
3. **Accept it, except at a station that names its own symmetry.** As alternative 1, but a station
   that names its own symmetry (decided 2026-12-15, [OQ-DES-OML54](#open-questions)) has its
   worked-out values forced to that symmetry, as in alternative 2, at that station only. A named
   symmetry is otherwise a tie on the values entered, as OpenVSP's ties are, and does not make a
   set slew symmetric (decided 2026-12-16, [OQ-DES-OML20](#open-questions)); this alternative gives
   it a second meaning for the values the solve works out. A blank direction carries no slew, so
   the two meanings never apply to the same value.
   *Benefits.* By default the surface is alternative 1's; a designer can still ask for a station's
   symmetry to be kept through a blank run without setting its controls.
   *Drawbacks.* OpenVSP's own symmetry settings do not constrain its solve, so such a station adds
   up to alternative 2's movement to the difference between the two programs. A named symmetry
   would then constrain the solved values exactly but not a set slew, so a designer reading
   "top-to-bottom symmetry" on a station cannot tell from the name alone whether its surface is
   symmetric.
   *Prerequisites.* Named station symmetry (IP-OML-58), and alternative 2's constraint.

**Recommendation**

Alternative 1. Leaving a control blank asks for the smoothest surface the continuity allows, and
when a run changes from round to square that surface is not perfectly round anywhere short of the
square; alternative 1 builds it, and the departure from round is at most 0.102 mm on the case
measured. Alternative 2 keeps item 7's wording by moving the next span up to 0.78 mm.
A designer who needs a span exactly round already has the means: set that circle's controls.
Alternative 3 is worth having as an option, since stations can now name their own symmetry.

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
- Blank controls in a round run of circles wait for the blank-control loft (IP-OML-34).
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
- The Cobra's tolerances are the approximated class's (§3.5), whose values are open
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
  chord, so a fairing within 10⁻³ about doubles the leading-edge radius.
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

- Blank controls are solved on the placed stations, not the straight axis; the solve keeps its
  exactness under the move, but it has not been prototyped or compared with OpenVSP's (IP-OML-57).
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
- Whether a named symmetry also constrains the blank-control solve is
  [OQ-DES-OML42](#open-questions)'s alternative 3.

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
- Blank controls on rotated stations rest on the stack's solve on placed stations, not yet
  prototyped (IP-OML-57).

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

### OQ-DES-OML58 — What distance and curvature tolerances an approximated section is fitted to — OPEN

**Problem**

Some cross-sections OpenVSP offers have no exact form FreeCAD can hold. A superellipse,
$|x/a|^n + |y/b|^n = 1$, is not a ratio of polynomials for most exponents $n$. A cambered NACA
airfoil lays its thickness perpendicular to a curved mean line (the line midway between its upper
and lower surfaces), which divides by $\sqrt{1 + y_c'^2}$, where $y_c'$ is the mean line's slope.
The Kármán–Trefftz airfoil and OpenVSP's Cobra body are likewise defined by formulas no NURBS
reproduces. The design builds each of these as an approximation: a cubic or quintic B-spline,
curvature-continuous (C2) throughout, with knots placed by the fit, which must lie within a distance
tolerance of the formula and match the formula's curvature within a curvature tolerance. The
definition and the export keep the formula's parameters, so OpenVSP receives its own type, and the
equivalence report lists the section as approximated, with the error achieved. The values of the
two tolerances were never set.

They were to be set against the same reference as the equivalence check's tolerances, which compare
OpenVSP's surface with FreeCAD's. That was decided on 2026-12-16 (OQ-DES-OML24): in proportion to
the body's size, its largest station width or height. The decision limits the distance at a station
to 0.02 % of the size, and that limit covers OpenVSP's section and FreeCAD's together, so an
approximation spends part of it. OpenVSP's own circle already spends 0.0116 % on today's nose; its
error on a superellipse has not been measured. The decision has no curvature limit; its nearest is
the 3° limit on the surfaces' direction between stations.

Two properties of the formulas limit how a curvature tolerance can be written:

- **Zero curvature.** A superellipse with $n > 2$ is flat where it crosses its axes: near an axis its
  curvature grows as $y^{n-2}$, with $y$ the distance from the axis. A tolerance relative to the local
  curvature cannot be met at a point where that curvature is zero. For $2 < n < 3$ the curvature also
  rises from that point with infinite slope, which a C2 B-spline follows only with many knots.
- **A step in curvature.** The cambered NACA 4-digit mean line, which the modified 4-digit also
  uses, is two parabolas joined at the point of maximum camber with a step in their second
  derivative, so the airfoil's curvature steps there. On the NACA 2412 it steps by 0.131 per chord on
  the upper surface and 0.137 on the lower: 0.2 % of the section's largest curvature (64 per chord,
  at the nose), and 24 % and 70 % of the curvature beside the step. A C2 curve cannot step, so near
  the step it misses the formula's curvature by at least half the step, whatever its knots. The step
  grows with the camber $m$ and as its position $p$ moves forward, about
  $2m\,(1/p^2 - 1/(1 - p)^2)$ per chord; that estimate is within 6 % of the 2412's measured step, and
  gives about 2.5 % of the largest curvature for 9 % camber at 30 % of the chord at 12 % thickness.
  The 5-digit mean lines, standard and reflexed, have continuous curvature at their joint.

![The NACA 2412's curvature stepping at maximum camber beside a C2 fit, and a superellipse's curvature from its axis](img/oml_approximated/curvature.svg)

*Figure 1. Left: the NACA 2412's upper-surface curvature near x = 0.4 of the chord, where the formula
steps, and a C2 cubic B-spline of 24 poles fitted to the surface, which crosses the step on a slant.
Right: a superellipse's curvature from where it crosses its axis, for n = 2.5 and 4, zero at the
axis. Drawn by
[draw_oml_approximated.py](../../src/Fuselage/tools/draw_oml_approximated.py).*

None of today's sections is approximated, so today's nose and tail are not affected. The cambered
airfoils (IP-OML-52) and the Cobra (IP-OML-55) cannot be built without the values, and the
superellipse, when it is added, needs them too. The cost of a tighter tolerance is the number of
poles in each section, which multiplies the size of every surface lofted through it.

**Alternatives**

The pole counts are from fits with uniform knots, or knots graded toward the superellipse's axes
where uniform knots did not reach the tolerance; the implementation places its knots by the fit and
should need fewer. "The largest curvature" is the formula's largest anywhere on the section.

1. **A tenth of the station limit, and 1 % of the largest curvature.** The fit lies within 0.002 % of
   the body's size of the formula, a tenth of the 0.02 % the equivalence check allows at a station.
   Its curvature is within 1 % of the section's largest curvature of the formula's, everywhere except
   within the knot span either side of a step in the formula's curvature, where the step's size is
   reported instead.
   *Benefits.* Met by every section measured: a superellipse with $n = 4$ by 32 cubic or 24 quintic
   poles per quarter; with $n = 2.5$ by 64 cubic or 48 quintic with graded knots; the NACA 2412 by
   24 poles per surface, cubic or quintic, where the distance governs. It leaves nine tenths of the
   station limit to OpenVSP's own approximation. Measured against the largest curvature, it is
   defined where the curvature is zero. Half the 2412's step, 0.1 % of the largest curvature, is
   within it, so the exemption is needed only for strongly cambered sections.
   *Drawbacks.* Where the curvature is small, 1 % of the largest is a large part of it, so near a
   superellipse's axes and along an airfoil's flatter aft surfaces the curvature's shape is held only
   loosely. Uniform knots do not reach it for $n = 2.5$ (3.0 % with 256 cubic poles).
   *Prerequisites.* None.
2. **10⁻⁶ of the body's size, and 0.1 % of the largest curvature**, with the step exempted as in
   alternative 1.
   *Benefits.* Ten times closer in curvature and twenty in distance. A superellipse with $n = 4$ by
   96 cubic or 32 quintic poles per quarter; the NACA 2412 by 96 cubic or 64 quintic per surface.
   *Drawbacks.* Not reached for $n = 2.5$ with 128 poles even with graded knots (0.33 % cubic, 0.21 %
   quintic). Half the 2412's step already exceeds it, so every cambered 4-digit relies on the
   exemption. Sections up to four times heavier than alternative 1's.
   *Prerequisites.* A knot placement that reaches it for $n$ near 2.5, not yet found.
3. **Distance as alternative 1, and 1 % of the local curvature** where the local curvature is at
   least 1 % of the largest, and 1 % of the largest elsewhere, with the step exempted as in
   alternative 1.
   *Benefits.* Holds the curvature's shape in proportion wherever it is not near zero, including along
   flatter surfaces. A superellipse with $n = 4$ by 96 cubic or 24 quintic poles per quarter; the
   NACA 2412 by 32 cubic or 48 quintic per surface.
   *Drawbacks.* Not reached for $n = 2.5$ with 128 poles even with graded knots (6.6 % cubic, 1.3 %
   quintic): just off the axis, where the curvature rises steeply from zero, it asks for the most
   knots. Two thresholds to state and check.
   *Prerequisites.* As alternative 2.

**Recommendation**

Alternative 1. It is the only one met by every section measured, at 24 to 64 poles, and it leaves most
of the station limit to OpenVSP. Measuring curvature against the section's largest is defined where
the curvature is zero, which a local measure is not without a second threshold, and it lets the
2412's step pass without the exemption. Alternatives 2 and 3 are not reached for $n = 2.5$ by any
knot placement tried. Neither value has been tested against an aerodynamic result.

**Evidence**

*2026-12-16.* Least-squares B-spline fits of a superellipse quarter, from $(1, 0)$ to $(0, 1)$ with
$n = 2.5$ and $4$ (size 2), and of the published NACA 2412 in $s$, where $x = s^2$ (size: the chord),
each with its end points fixed. Distance and curvature were measured at 20,001 points of each fit
against the formula's curve ([oml58_approximated_fit.csv](../data/oml58_approximated_fit.csv)). The
2412's curvature step was measured by one-sided differences either side of $x = 0.4$.

| Poles needed | Alternative 1 | Alternative 2 | Alternative 3 |
| --- | --- | --- | --- |
| Superellipse, $n = 4$, per quarter (cubic / quintic) | 32 / 24 | 96 / 32 | 96 / 24 |
| Superellipse, $n = 2.5$, per quarter, graded knots | 64 / 48 | not reached at 128 | not reached at 128 |
| NACA 2412, per surface | 24 / 24 | 96 / 64 | 32 / 48 |

Two further results. The 2412 fitted as one curve through the nose converged more slowly than each
surface fitted alone (0.56 % of the largest curvature with 96 cubic poles, against 0.12 %), because in
$s$ the lower surface's height has a step in its second derivative at the nose, though the curvature
there is continuous; the per-surface figures agree with §3.10's (1.2 × 10⁻⁴ of the chord with 8
cubic poles, 7.3 × 10⁻⁶ with 24). And moving a knot onto the 2412's step did not help (the errors were the
same or slightly larger), since a C2 curve cannot step at a knot either.

## Test Strategy

### Unit Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_import_definition_round_trips` | A `.vsp3` read to a definition and written back | Every station, cross-section parameter and loft control read back equal |
| `test_oml_import_keeps_every_station` | A definition exported with added stations in an edit-curve span, saved, reloaded and imported, once as written and once after a station was inserted in OpenVSP | The imported definition holds every station of the file, the added and inserted ones included, each section and loft control equal to the file's |
| `test_oml_committed_definitions_are_today_model` | Today's `cad/modular_sUAS_nose_tail.vsp3`, imported with the mirror planes written in `oml/nose.toml` and `oml/tail.toml` | The import equals each committed definition file in every station, cross-section parameter, loft control and mirror plane, so the committed files are what importing today's model writes |
| `test_oml_export_of_today_shape_is_the_committed_surface` | Each committed definition, nose and tail, exported and compared with today's `.vsp3` | Each surface's points lie on the other's within 10⁻⁹ m both ways, though the export closes each end with OpenVSP's flat cap where the model has a point station; on the tail this holds only because the import rescales the strengths of the stations whose length scale the dropped points changed (§2.3) |
| `test_oml_import_unsupported_type_refused` | A `.vsp3` with an unsupported cross-section type | Import refuses, naming the station and type |
| `test_oml_import_asymmetric_plane_refused` | A `.vsp3` not symmetric about a specified plane | Import refuses, naming the plane and the largest asymmetry |
| `test_oml_definition_file_round_trips` | A definition file read and written back | Every value reads back equal |
| `test_oml_unsupported_types_refused` | A station of each type outside §3.1's table, `SUPER_ELLIPSE` among them | Refused, naming the station and the type |
| `test_oml_free_form_matches_openvsp` | A `polygon`, a `hermite_spline` and a `bezier_spline` station | The FreeCAD section and OpenVSP's agree to rounding for the polygon, and within OpenVSP's re-approximation tolerance for the two splines |
| `test_oml_definition_free_form_reads_and_round_trips` | A `polygon` and a `hermite_spline` station, read and written back | Each reads as its own type and writes back equal; a decreasing `t` is refused, naming the field |
| `test_oml_definition_smooth_only_on_bezier_spline` | A `polygon` and a `hermite_spline` with a `smooth` key | Refused, naming the station and the key |
| `test_oml_definition_slew_breaking_mirror_plane_refused` | A station with a nonzero right-side `slew_rad` under the mirror plane z = 0, and one with a nonzero top-side slew under y = 0 | Each refused, naming the file, the station, the side and the plane |
| `test_oml_definition_named_symmetry_holds_crossed_slew` | A station naming top-to-bottom symmetry with a right-side slew, no mirror planes | The slew is held as the right side's own value, and the station builds as the same station written whole |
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
| `test_oml_spiral_corner_export_error_stated` | The same sections exported to OpenVSP | OpenVSP's curve matches FreeCAD's on the sides to rounding, and on the arcs and transitions within the stated distance and curvature error |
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
| `test_oml_loft_two_differing_circles_refused` | A span between two circles whose sides' controls differ | Refused, naming the span |
| `test_oml_loft_differing_circle_spread_within_limit` | A circle whose sides' controls differ, beside a rounded rectangle | The controls spread across each quarter in the quarter's own parameter; every patch is within FreeCAD's degree limit, at most 24 (§3.3 item 7) |
| `test_oml_loft_spiral_inner_joint_reweighted` | A span between a spiral-transition rounded rectangle and a plain one whose speed ratios across the inner joints differ, with the controls constant and with the spread | Each transition's weights are its own times $\mu^i$; its shape and field are unchanged to rounding; no edge at the inner joints; every patch within FreeCAD's degree limit |
| `test_oml_loft_undecided_type_refused` | Spans touching an ellipse, a `polygon`, and a rounded rectangle whose corner arc passes a side's midpoint | Each refused, naming the span and the type |
| `test_oml_loft_shares_by_averaged_length` | Today's nose and tail spans | Each piece's range of $v$ is its two stations' lengths averaged, over the sum, and equal on both stations |
| `test_oml_loft_point_patches_are_the_defining_formula` | Spans from a point station to a rounded rectangle and to a circle, pointed and blunt, with the point's sides equal and differing | Every patch equals the span's defining formula of §3.3 item 10, evaluated independently, to rounding, at a degree within FreeCAD's limit |
| `test_oml_loft_blunt_tip_one_curvature` | Blunt tips (angle ±90°) with the point's sides equal, with their strengths differing, and with their curvatures differing, opposite sides equal | Close to the point the two principal curvatures tend, at every $v$, to $K_y/(S_y^2\ell)$ and $K_z/(S_z^2\ell)$ |
| `test_oml_loft_patch_degree_within_limit` | Every span of today's nose and tail | Every patch's degree around the body and along it is at most FreeCAD's `MaxDegree`, 25 |
| `test_oml_render_writes_every_view` | Today's nose definition | One non-empty image per view of §7.1, each labeled with its file, `U` and comb scale |

### Geometry Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_solid_valid_at_each_U` | Today's nose and tail, at the sweep's `U` values | A closed, valid solid at each |
| `test_oml_solid_mirror_symmetric` | Today's nose and tail | Each mirrored point lies on the solid's surface, at every specified plane |
| `test_oml_section_square_at_mirror_planes` | Sections at stations along the body | The section's tangent meets each mirror plane square, to the tolerance |
| `test_oml_rounded_rectangle_corner_exact` | A rounded-rectangle station | Corner curvature equals the reciprocal of the corner radius along the arc; sides have zero curvature |
| `test_oml_no_curvature_overshoot` | Today's nose, sections every 1 mm along its length | No section curvature exceeds the largest its two neighboring cross-sections contain |
| `test_oml_loft_no_edge_at_joints` | Ruled lofts from the 100 mm square to keystones 0.4 and 0.3, and from the 85 mm circle to each, built in FreeCAD | The normal from FreeCAD's own first derivatives is continuous across every seam to rounding |
| `test_oml_loft_station_continuous_across_spans` | A rounded rectangle and a circle each between two spans, under each setting of their controls, built in FreeCAD | At one point the two faces agree in point, first and second derivative and normal to rounding, though they differ at equal $v$; the sewn shell is valid with only its end edges free |
| `test_oml_loft_keeps_shared_symmetry` | Spans between stations sharing mirror planes or rotations, two circles among them | Each section, mapped by every symmetry both stations share, lies on itself; between two circles, every section is round (§3.4 item 7) |
| `test_oml_loft_slew_flat_sides_and_corner_move` | A 10° slew at both stations of a span between two 100 mm squares with 10 mm corners, built in FreeCAD | Side panels flat (curvature across them zero); corners moved outward by 0.32 mm within 0.01 mm ([oml20_slew.csv](../data/oml20_slew.csv)) |
| `test_oml_loft_slew_parallel_to_plane_keeps_it` | Equal right and left slews of 10° under the mirror plane y = 0, built as one cell and reflected | A closed, valid solid, symmetric about y = 0 to 10⁻¹² m |
| `test_oml_loft_slewed_body_copy_builds` | A body slewed on its right side only, no mirror planes, its axis 0.2 m from y = 0, with a mirrored copy in y = 0 | The body and its copy build and fuse to one valid solid |
| `test_oml_solid_end_caps_exact` | A body closed at each end by OpenVSP's edge, sharp and round caps, built in FreeCAD | Each cap's face equals its construction (§3.3 item 12) to rounding at sampled points, meets the body along the end section, and the solid is closed and valid |
| `test_oml_solid_flat_cap_planar` | A body whose first and last stations are rounded rectangles closed flat, built in FreeCAD | Each end is one planar face per symmetry cell, in its station's plane, bounded by the station's section; the solid is closed and valid |
| `test_oml_point_span_solid_closes` | Spans from a point, pointed and blunt, built in FreeCAD and closed by a planar face at the neighbor | A valid closed solid, its volume equal to the divergence-theorem integral of the defining formula to within 10⁻⁹ of its value |
| `test_oml_equivalence_today_report_complete` | Today's `.vsp3` and the OML built from each committed definition, nose and tail | The §6 report is written with every measure finite; OpenVSP lies within 0.012 mm of each station's exact section both ways, the cubic circle's own error; volume and wetted area agree to within 1 %, a floor under the 3.4 % the tail's length-scale bug showed, not a tolerance |
| `test_oml_equivalence_compgeom_measures_one_body` | Today's `.vsp3`, which holds the nose and the tail | `CompGeom` on each body alone gives that body's own volume |
| `test_oml_equivalence_today_nose_tail` | Today's `.vsp3` and the OML built from it | Each body passes the §6 tolerances at the stations (0.02 % of its size) and in volume and wetted area (0.5 %); the between-stations distance and angle are reported without a verdict, since the file is authored |
| `test_oml_equivalence_tolerances_scale_with_body` | Today's tail at `U` = 1 and 2 | Every distance tolerance doubles; the angle and the relative tolerances are unchanged |
| `test_oml_equivalence_reports_normal_angle` | Today's tail definition exported with no stations added | The largest angle between the normals is 22.7° within 0.5° ([oml24_loft_fit.csv](../data/oml24_loft_fit.csv)) |
| `test_oml_equivalence_compgeom_ignores_file_tessellation` | Today's `.vsp3` with the tail's points around set to 17, and as committed | The check's volume and wetted area are the same for both, `CompGeom` having run at 401 points around |

### Sweep Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_cowl_builds_at_each_U` | One cowl of each kind at each swept `U`, built on the new OML | The cowl builds and passes its existing checks ([cowl.md](cowl.md)) |
| `test_oml_cowl_offsets_not_refused` | The nose cell's sections at the stations OQ-DES-CW37 records as refused | The raw section's offset by the wall thickness succeeds and passes the offset check |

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
