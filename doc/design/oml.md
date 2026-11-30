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
that is how FreeCAD reports them. Curvature is in mm⁻¹; its reciprocal is the radius in mm.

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
```

| ID | Use Case | Primary Actor | Mechanism |
| --- | --- | --- | --- |
| UC-OML-1 | Author a new nose or tail shape in OpenVSP, then import the `.vsp3` with its mirror planes to an exact FreeCAD OML solid | Airframe designer | Import (§4) |
| UC-OML-2 | Write a `.vsp3` equivalent to a FreeCAD OML, for aerodynamic analysis or further editing in OpenVSP | Airframe designer, aerodynamic analyst | Export (§5) |
| UC-OML-3 | Check that a `.vsp3` and a FreeCAD OML describe the same shape within tolerance, in either direction | Airframe designer, aerodynamic analyst | Equivalence check (§6) |
| UC-OML-4 | Supply the cowl construction with the OML solid at any `U` | Sweep operator | `cowl_tree`, through the OML builder (§3) |
| UC-OML-5 | Specify a new shape, or change one, by editing its definition file by hand | Airframe designer | Definition file (§2.3) |
| UC-OML-6 | Render views of the FreeCAD OML, with its stations, mirror planes and curvature shown, to confirm the shape is what was meant | Airframe designer | Render workflow (§7) |

These refine UC-9 of the [FreeCAD migration architecture](../architecture/freecad_migration.md),
whose "driven OpenVSP path" this makes two-way.

---

## Geometry Structure

**Not yet implemented.** The decided structure: one OML definition, read from or written to a
`.vsp3`, from which FreeCAD builds the exact solid. The equivalence check compares the solid
with OpenVSP's own evaluation of the same `.vsp3`.

```mermaid
flowchart LR
    file["definition file §2.3<br/>(edited by hand)"] <-->|"read / write"| defn["OML definition<br/>stations, cross-sections,<br/>loft controls, mirror planes"]
    vsp3[".vsp3"] -->|"import §4"| defn
    planes["mirror-plane specification<br/>(OQ-DES-OML4)"] --> defn
    defn -->|"export §5"| vsp3
    defn -->|"exact construction §3"| cell["one symmetry cell<br/>(FreeCAD, mm)"]
    cell -->|"mirror across each plane"| solid["OML solid"]
    solid --> cowl["cowl_tree<br/>(cowl.md)"]
    solid -->|"render §7"| views["rendered views<br/>for the designer"]
    vsp3 -->|"OpenVSP API evaluation"| check["equivalence check §6"]
    solid --> check
```

Today's path, which this replaces:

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
(at 150 mm). On the circle the parameter is spread evenly round the section; on the rounded
rectangle the corner-to-side junction is packed into a few spans. Between the two, the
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
radius of 0.4 mm, against a 0.6 mm wall. An inward offset of a curve bent tighter than the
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

The definition holds exactly what an OpenVSP `FuselageGeom` holds, so that a `.vsp3` reads into
it and writes back from it without loss
([cowl.md §1.2](cowl.md#12-the-representation-sections-skinning-loft)):

- **Stations**: the position of each cross-section along the body axis, in model units.
- **A cross-section per station**: its type and that type's parameters (for a rounded
  rectangle, width, height and corner radii; for an ellipse, its axes; and so on).
- **Loft controls per station and side**: angle, strength, curvature, slew and the continuity
  order (`ContinuityTop` and the like, G0, G1 or G2), with the flags that tie sides together.
- **Mirror planes**: the planes the shape is symmetric about, which the FreeCAD construction
  enforces. How they are specified is [OQ-DES-OML4](#open-questions).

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

**Not yet implemented.** The definition has a file encoding a designer reads and edits by hand,
and it is the primary way to specify a shape: a new nose or tail can be written in it directly,
without OpenVSP (UC-OML-5). Importing a `.vsp3` (§4) produces one, and exporting (§5) reads one.

The file:

- holds everything in §2.1, mirror planes included, and nothing that can be derived from it;
- states every dimensional value's unit in its key, by the project's suffix convention
  (`width_m`, `angle_rad`), in SI;
- allows comments, so that a designer can record why a value is what it is;
- is checked when it is read, against every constraint the construction relies on (stations in
  order along the body, positive dimensions, a corner radius no more than half the side it sits
  on, each mirror plane through the body axis), and an error names the file, the station and
  the field, not a failure later in the geometry;
- is written by the tools in the same layout a designer would write by hand, so that a file
  that went through an import or an export still reads as a designer's file.

Its format is [OQ-DES-OML5](#open-questions). Once decided, its fields are specified in a
schema document, written with the `/schema` skill under `doc/schemas/`, which does not exist
yet.

---

## 3. Exact construction in FreeCAD — §3

**Not yet implemented.**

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

| OpenVSP type | What it defines | FreeCAD geometry | Exact |
| --- | --- | --- | --- |
| `POINT` | A single point, closing the body at an apex | A vertex | To intent |
| `CIRCLE` | A circle of the station's diameter | A circle | To intent |
| `ELLIPSE` | An ellipse of the station's width and height | An ellipse | To intent |
| `ROUNDED_RECTANGLE` | Straight sides joined by circular corner arcs tangent to them, with per-corner radii and the type's skew and keystone parameters | Lines and circular arcs | To intent |
| `EDIT_CURVE`, linear | A polygon through the designer's points | Lines | To the curve |
| `EDIT_CURVE`, PCHIP | A piecewise cubic through the designer's points, with OpenVSP's slope rule | A cubic B-spline | To the curve, given OpenVSP's slope rule |
| `EDIT_CURVE`, cubic Bézier | Cubic Bézier segments from the designer's control points | A cubic B-spline | To the curve |
| Spiral-transition rounded rectangle (this project's type, not OpenVSP's) | Straight sides, each corner a monotone curvature transition, a constant-curvature arc and a mirrored transition (§3.6) | Lines, cubic B-spline transitions, circular arcs | To intent in FreeCAD; exported as an `EDIT_CURVE` whose arcs are approximated (§3.6) |
| `SUPER_ELLIPSE` | \|x/a\|ⁿ + \|y/b\|ⁿ = 1 and OpenVSP's generalizations of it | None exact; deferred (§3.5) | No exact form: refused until §3.5 is implemented |
| `FILE_FUSE` | A list of points read from a file | None | No exact form: refused |

`EDIT_CURVE` is the free-form type: the designer places points round the section, scaled by
the station's width and height, and OpenVSP joins them by straight lines, by a smooth
interpolating cubic, or by cubic Bézier segments whose handles the designer sets, with a sharp
or smooth join at each point. It serves sections the parametric types cannot express: a flat
bottom, a keel or chine line, a canopy bulge, a section that differs top to bottom, or one
traced from a drawing. It is also the encoding the export (§5) falls back on for a section that
has no native OpenVSP type.

Every type not in the table, such as `GENERAL_FUSE` and OpenVSP's airfoil types, is refused
until its construction is read from OpenVSP's source and classified here.

### 3.2 One symmetry cell, mirrored

The solid is built in one symmetry cell, bounded by the mirror planes, and mirrored across each
plane in turn. Symmetry is then exact by construction, as `cowl_tree` already does for the
cowls. The cell's surface must meet each mirror plane **square** (its tangent across the
section perpendicular to the plane): reflecting a curve that meets a plane square continues it
with matching tangent and curvature, so tangency and curvature are continuous across every
mirror plane without further constraint.

### 3.3 Curvature is continuous except where the definition says it steps

Within the cell, curvature across the section steps only where a cross-section's own geometry
steps it (a rounded rectangle's arc meeting its side), and nowhere does the construction add
curvature the definition does not contain: no overshoot of the kind in §1.1. How the loft
between cross-sections achieves this while honoring OpenVSP's loft controls is
[OQ-DES-OML2](#open-questions).

### 3.4 Requirements on the solid

The OML solid must:

1. be a closed, valid solid at every `U` the sweep covers;
2. be exactly symmetric about every specified mirror plane;
3. meet every mirror plane square, to a tolerance set with [OQ-DES-OML3](#open-questions);
4. survive the cowl construction's booleans at every `U` the sweep covers, the property
   `oml_blank`'s conditioning currently provides ([OQ-DES-CW17](cowl.md#open-questions));
5. carry no curvature, across the section or along it, beyond what the definition's
   cross-sections and loft controls imply (§3.3).

### 3.5 Approximated cross-sections — the superellipse

**Deferred; not supported and not implemented.** No FreeCAD curve type represents a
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
   relative tolerance. Both are set with [OQ-DES-OML3](#open-questions).
5. **Verified, and reported.** The section is checked against the formula by dense sampling of
   distance and curvature when it is built, and the equivalence report (§6) lists it as
   approximated, with the error achieved.
6. **Round trip.** The definition file and the export keep the superellipse as its formula's
   parameters, never as the approximation, so OpenVSP receives its native `SUPER_ELLIPSE`.

### 3.6 The spiral-transition rounded rectangle

**Not yet implemented.** A cross-section type of this project's own, for fuselages that need flat
or flat-wrap sides with corners whose curvature is controlled, to reduce flow separation in
crossflow. A rounded rectangle's corner jumps from zero curvature on the side to 1/R on the arc;
this type ramps it.

**The decided profile.** Going round a corner, the curvature across the section is:

1. **zero** along the straight side;
2. **rising** through a transition of finite length, smoothly and **monotonically**, from zero
   to exactly 1/R;
3. **constant at 1/R** along a circular arc;
4. **falling** monotonically back to zero through a mirrored transition;
5. **zero** along the next straight side.

Curvature is continuous at every joint (G2), never exceeds 1/R, and never falls back within a
transition. A linear ramp is not required: any smooth monotone ramp of finite length meets the
need.

**Exact in FreeCAD.** Every piece has an exact form: the sides are lines, the arcs are circles,
and each transition is a polynomial spiral, a cubic leaving the side with zero curvature and
reaching the arc with its tangent and exactly its curvature. That such cubics exist with monotone
curvature was confirmed 2026-11-29 by a scan, at a corner radius R and transition turns of 10°,
20°, 30° and 45° (the last leaving no arc): each reached exactly 1/R with monotone curvature and
none exceeded it. Their peak rate of curvature change was 7 % to 40 % above a linear ramp of the
same length, at transition lengths of 0.36 R to 1.69 R; the scan was coarse, so the best cubic
may do better.

**Approximated in OpenVSP.** The export writes the section as a cubic `EDIT_CURVE` (§3.1). Its
sides and transitions are exact there, but no polynomial curve has constant nonzero curvature,
so each arc is approximated by cubic segments, with an error that falls quickly with their number:
on a 90° arc of radius R, measured 2026-11-29, one cubic varies in curvature by −2.1 % to +0.8 %
of 1/R, two by −0.14 % to +0.05 %, four by −0.01 % to +0.003 %, and eight by under 0.001 %. The
equivalence report (§6) states the arcs as approximated, with their curvature error. Writing the
curve exactly into OpenVSP needs its symmetry flags (`AllSym`, `TBSym`, `RLSym`) off and segment
boundaries at its fixed quarter points; otherwise OpenVSP inserts points of its own and moves the
curve, by up to 0.2 % of the section width in the test.

**Lost on a round trip through OpenVSP.** The exported `EDIT_CURVE` evaluates to the same curve
in OpenVSP, but a plain `.vsp3` does not say it was this type: imported without a record of its
parameters, it comes back as a generic `EDIT_CURVE`. And editing it in OpenVSP is limited:
changing the section's width or height there scales its control points and stretches the corners,
and dragging a point can break the curvature continuity. The shape is therefore edited in the
definition file, and OpenVSP receives it for analysis.

Its parameters, the form of the spiral, and how finely the arcs are split for OpenVSP are
[OQ-DES-OML7](#open-questions).

---

## 4. Import from OpenVSP — §4

**Not yet implemented.** The import reads a `.vsp3` through OpenVSP's Python API, not its XML:
the XML's section-type labels are stale and have already produced wrong answers
([cowl.md §1.1](cowl.md#11-what-the-model-actually-contains)). It fills the definition (§2) from
the model and the mirror planes from their specification.

Before building, it checks that OpenVSP's own surface is symmetric about each specified plane,
by evaluating it at mirrored points, and refuses the shape, naming the plane and the largest
asymmetry found, if it is not within tolerance. A mirror plane is a claim about the design, and
the import does not enforce a symmetry the authored shape does not have.

---

## 5. Export to OpenVSP — §5

**Not yet implemented.** The export writes a `.vsp3` from the definition through the same API:
each station, cross-section type and parameter, and loft control, set to the definition's
values. A shape that came in through §4 goes back out with the same values it came in with. The
exported file is then opened again through the API and checked against the definition, so that
a value the API silently clamps or ignores is caught.

---

## 6. Equivalence check — §6

**Not yet implemented.** The check compares a FreeCAD OML solid with OpenVSP's evaluation of a
`.vsp3`, in either direction, and reports:

- the largest distance between the two surfaces, measured both ways (each surface's points to
  the other surface), so that a missing or extra region is caught as well as a displaced one;
- the same at each station's cross-section, where the difference is OpenVSP's approximation of
  that cross-section, separately from between stations, where it is the two lofts differing;
- the enclosed volume and the wetted area, FreeCAD's against OpenVSP's `CompGeom`;
- for each, pass or fail against the tolerance.

What "equivalent" requires, and to what tolerance, is [OQ-DES-OML3](#open-questions). The
check's job is also diagnostic: run on today's nose, it would report the §1.1 ridge as a
measured difference at a known place, rather than as an offset refused five steps downstream.

---

## 7. Rendered views for the designer — §7

**Not yet implemented.** A designer who writes or edits a definition file confirms the result
by looking at it (UC-OML-6). The render workflow builds the FreeCAD OML from a definition file
and writes a fixed set of views of it, with one command and no GUI interaction, so that the
check is the same every time and costs nothing to repeat.

### 7.1 The views

- **Shaded views of the solid** from the front, side, top and an isometric angle, with the
  stations drawn on it as section lines and the mirror planes drawn as traces, each labeled.
- **One section view per station**, the cross-section drawn in its own plane with its width,
  height and corner radii labeled from the definition file, so that a mistyped value shows as a
  wrong label beside the shape it produced.
- **A curvature comb on each section view** and on sections between stations: lines drawn
  normal to the curve at short spacing, each as long as the curvature there times a stated
  scale. A comb shows a curvature step, an overshoot or a flat that should be curved at a
  glance; it is how the §1.1 ridge was first seen, as one tooth 25 mm long on a comb whose
  neighbors are 1.5 mm.

Every view states the file it came from, the `U` it was built at, and the comb scale.

### 7.2 Where it runs

How the views are rendered without an interactive session is
[OQ-DES-OML6](#open-questions). The workflow runs on the FreeCAD OML, never on OpenVSP's
surface, because it is the FreeCAD solid that the parts are built from (§2.2).

---

## Parameters

The definition's parameters are OpenVSP's own, read through its API. The cowl's parameters that
place the OML are unchanged.

| Parameter | Source | Unit | Role |
| --- | --- | --- | --- |
| Station positions | `.vsp3` (`FuselageGeom` cross-section placement) | model unit (m) | Where each cross-section sits along the body |
| Cross-section type and parameters | `.vsp3` (`XSecCurve`) | model unit (m), rad | Each station's shape (§3.1) |
| Loft controls | `.vsp3` (`XSec` angle, strength, curvature, slew, continuity per side) | rad, dimensionless | The loft between stations (§3.3, [OQ-DES-OML2](#open-questions)) |
| Mirror planes | Not yet decided ([OQ-DES-OML4](#open-questions)) | unit normal, dimensionless | Planes enforced by construction (§3.2) |
| All of the above | The definition file (§2.3), when the shape is specified there rather than imported | as above | The designer's encoding of the same definition |
| `U` | Sweep | dimensionless, multiplies every length | Scales the OML with the airframe |
| `oml_scale_m_per_mm`, `oml_length_m`, `oml_offset_x_m`, `oml_reversed` | Cowl JSON ([cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra)) | m per mm, m, m, flag | Place and orient the OML in the cowl's frame; unchanged |

---

## Integration

**Not yet implemented.** The OML solid replaces `oml_blank.surface` as what `cowl_tree.blank`
scales by `U` and hands to the cowl construction. Nothing downstream of the blank changes its
interface; what changes is that the surface it receives is exact and symmetric by construction.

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

**Not yet implemented.** No public signature is decided. The interface being replaced:

```python
# src/Fuselage/freecad/oml_blank.py
def surface(name): ...
def blank(name, U, scale_m_per_mm, offset_x_m, reversed_): ...
```

---

## Printability

Not applicable: the OML is reference geometry that the cowls are cut from, never a printed part.
The cowls' printability is in [cowl.md §7](cowl.md#7-print-orientation).

---

## Output Artifacts

**Not yet implemented.**

| Artifact | Extension | Purpose |
| --- | --- | --- |
| OML solid | in memory, `.FCStd` when saved | The surface the cowls are cut from |
| Exported OpenVSP model | `.vsp3` | UC-OML-2: the OML for OpenVSP analysis and editing |
| Equivalence report | `.json` | UC-OML-3: the measures of §6 and their verdicts |
| Definition file | format per [OQ-DES-OML5](#open-questions) | UC-OML-5: the designer's encoding of a shape; written by import, read by export and the builder |
| Rendered views | `.png` | UC-OML-6: the views of §7.1, one file per view |

---

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-DES-OML2 | How does the FreeCAD loft between cross-sections honor OpenVSP's loft controls without adding curvature the definition does not contain? | Not blocking |
| OQ-DES-OML3 | What does it mean for a `.vsp3` and a FreeCAD OML to be equivalent, and to what tolerance? | Not blocking |
| OQ-DES-OML4 | How are a shape's mirror planes specified? | Not blocking |
| OQ-DES-OML5 | What file format encodes the OML definition for a designer to read and edit? | Not blocking |
| OQ-DES-OML6 | How are the designer's views rendered without an interactive FreeCAD session? | Not blocking |
| OQ-DES-OML7 | What does a designer specify for each corner of a spiral-transition rounded rectangle, given a limit on how far its transition reaches into the side and a maximum curvature, and what form are its transitions? | Not blocking |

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
same reading to confirm OpenVSP defines their corners as circular arcs. `GENERAL_FUSE` and
OpenVSP's airfoil types are refused until their construction is read and classified.

**Where it is recorded**

[§3.1](#31-cross-sections-are-built-from-what-they-mean), the supported types and what each
becomes; [§3.5](#35-approximated-cross-sections--the-superellipse), the deferred design for the
superellipse.

### OQ-DES-OML2 — How the FreeCAD loft honors OpenVSP's loft controls without overshoot — OPEN

**Problem**

Between two cross-sections, OpenVSP lofts a surface whose shape along the body is set by
per-station controls on each of four sides: an angle and a strength (a Hermite tangent
condition in Bézier form), a curvature, a slew, and a continuity order (G0, G1 or G2)
([cowl.md §1.3](cowl.md#13-the-mathematics-of-the-loft)). Across the body, it joins points of
equal curve parameter on the two cross-sections. Where the two parameterizations differ (an
evenly spread circle against a rounded rectangle whose corner junction is packed into a few
spans) the blended sections overshoot in curvature at the junction: measured 2026-11-29 on the
nose, up to 0.83 mm⁻¹ at `U` = 3 between a circle and a rounded rectangle, 25 times the corner
curvature, and a radius of 0.4 mm at `U` = 1 against a 0.6 mm wall (§1.1). The FreeCAD loft must
produce a surface OpenVSP's controls describe, so that the two can be equivalent, without the
overshoot, so that the cowl construction can offset it.

**Alternatives**

1. **Reproduce OpenVSP's loft exactly in FreeCAD.** Build the same piecewise Bézier surface
   OpenVSP builds, from exact cross-sections.
   *Benefits.* Equivalence with OpenVSP is closest, differing only by the cross-sections'
   exactness.
   *Drawbacks.* Inherits the overshoot, since it comes from the loft rather than from the
   cross-sections; does not meet §3.3.
   *Prerequisites.* OpenVSP's skinning algorithm, read from its source.
2. **Loft by matching geometry, not parameter.** Match the two cross-sections by arc-length
   fraction within each corresponding segment (side to side, corner to corner), so that a
   junction on one cross-section lofts to the junction on the other, and apply OpenVSP's angle,
   strength and continuity controls along the body.
   *Benefits.* Removes the cause of the overshoot while keeping OpenVSP's controls meaningful.
   *Drawbacks.* Differs from OpenVSP's surface between stations wherever OpenVSP overshoots,
   so equivalence there holds only to the tolerance OQ-DES-OML3 sets; needs a rule for
   cross-sections without corresponding segments (a circle has no corners).
   *Prerequisites.* A segment correspondence between every pair of supported cross-section
   types (§3.1).
3. **Make the cross-sections compatible before lofting.** Express every cross-section in the
   most general supported type, so that a circle becomes the rounded rectangle whose corner
   radius is half its width, and every pair of stations then has the same segments.
   *Benefits.* The same change applied to the OpenVSP model removes the overshoot in
   OpenVSP too, which makes the two closest to equivalent; one segment structure throughout.
   *Drawbacks.* Constrains how shapes are authored, or rewrites them on import; the rounded
   rectangle's degenerate cases (a circle, a point) must still build cleanly.
   *Prerequisites.* A check, in OpenVSP, that a circle written as a rounded rectangle lofts
   without the overshoot.

**Recommendation**

Not yet: it needs one measurement. Alternative 3 is the most promising, because it fixes the
cause in both tools at once, and whether it works is a single test: rewrite the nose's circle
cross-sections as rounded rectangles in OpenVSP and measure the junction's curvature again. If
the overshoot goes, recommend 3, with 2's geometric matching as the rule for any pair it cannot
make compatible; if it does not, recommend 2. Alternative 1 is listed for completeness and fails
§3.3.

### OQ-DES-OML3 — What equivalence between a .vsp3 and a FreeCAD OML means, and its tolerance — OPEN

**Problem**

The FreeCAD OML is exact and OpenVSP's surface is not (§1.1 to §1.3), so the two are never
identical: the question is what difference is acceptable, measured how. The equivalence check
(§6) can measure the largest distance between the surfaces both ways, the same at each station's
cross-section, the enclosed volume and the wetted area. What it compares against decides what
it can catch. The parts are cut from the FreeCAD solid, which is exact, so the printed cowls'
0.01 mm wall tolerance does not bear on equivalence at all: equivalence governs only how
faithfully OpenVSP's representation stands for the FreeCAD solid, and that matters only to the
accuracy of the analysis tools run in OpenVSP. Most of those work on a discretized surface, a
tessellation or a panel mesh, whose own error is far larger than a cubic's approximation of an
arc. Today's nose differs from an exact construction by at least the §1.1 ridge and the §1.3
corner error, which are of order 0.1 mm.

*Re-posed 2026-11-29: the tolerance's reference changed from the parts' wall tolerance to the
accuracy of OpenVSP's analysis tools, once exactness was set as a requirement of the FreeCAD solid
only.*

**Alternatives**

1. **One distance tolerance for the whole surface.**
   *Benefits.* Simple to state and check.
   *Drawbacks.* Either too tight for OpenVSP's polynomial sections, failing every model, or too
   loose to catch a real error in the lofts.
   *Prerequisites.* The distance between OpenVSP's surface and an exact construction, measured
   on today's nose and tail.
2. **Separate tolerances at the stations and between them.** At each station, the difference is
   OpenVSP's approximation of the cross-section, bounded by the type; between stations, it is
   the two lofts differing, bounded by what OQ-DES-OML2 decides.
   *Benefits.* Each tolerance is set by a known cause, and a failure says which cause.
   *Drawbacks.* Two numbers to set and justify.
   *Prerequisites.* As 1, split by station and between stations.
3. **As 2, plus volume and wetted area against `CompGeom`**, each with a relative tolerance.
   *Benefits.* Catches a gross error, such as a missing region, that a sampled distance check
   could miss, and ties equivalence to what aerodynamic analysis reads.
   *Drawbacks.* Volume and area are integral measures and hide local errors; they supplement
   the distances rather than replace them.
   *Prerequisites.* As 2.

**Recommendation**

Alternative 3, with each tolerance set against the discretization OpenVSP's analysis tools use (a
fraction of the tessellation's chord error, for instance), not against the parts' tolerances, and
the numbers fixed from a measurement of today's nose and tail against an exact construction once
one exists. Until then no tolerance can be stated honestly.

### OQ-DES-OML4 — How a shape's mirror planes are specified — OPEN

**Problem**

The FreeCAD OML is built in one symmetry cell and mirrored across each mirror plane (§3.2), so
the planes must be given for every shape. A `.vsp3` does not state its symmetry: OpenVSP has a
per-component planar symmetry setting, but the nose's eight-fold symmetry (two diagonal planes
and two axis planes) is not something its components record, and a shape that is symmetric in
OpenVSP is so only to its own evaluation, about 0.001 mm on today's tail. Today the cell is
chosen per builder in `cowl_tree` (`octant_mask`, `half_mask`). A future nose may be
asymmetric top to bottom and built as a half, so the planes belong to the shape, not to whether
it is a nose or a tail. A shape is specified either in its definition file (§2.3) or in a
`.vsp3` that is imported to one.

*Re-posed 2026-11-29: alternative 4 added, and the recommendation changed to it, once the
definition was given a human-editable file of its own.*

**Alternatives**

1. **A sidecar file beside each `.vsp3`**, listing each component's mirror planes.
   *Benefits.* Travels with the model; OpenVSP is untouched.
   *Drawbacks.* A second file to keep in step with the first.
   *Prerequisites.* A schema for the file.
2. **Columns in the existing parameter files** (the cowl JSONs).
   *Benefits.* One place for the parameters a cowl is built from.
   *Drawbacks.* Ties a property of the shape to a property of the cowl; a shape used by
   something other than a cowl has nowhere to keep it.
   *Prerequisites.* A change to the cowl parameter schema.
3. **OpenVSP user parameters inside the `.vsp3`.** OpenVSP lets a model carry named user
   parameters, which the API reads and writes.
   *Benefits.* One file holds the shape and its symmetry, and export writes them back.
   *Drawbacks.* Depends on user parameters surviving OpenVSP's GUI edits; a model authored
   without them needs them added.
   *Prerequisites.* A check that user parameters survive a GUI save, and a naming convention.
4. **In the definition file**, as a field beside the stations and cross-sections. Importing a
   `.vsp3` takes the planes as an input and writes them into the definition file it produces.
   *Benefits.* The planes sit in the file that defines the shape, which a designer already edits
   and the builder already reads; no second file and no dependence on OpenVSP.
   *Drawbacks.* A `.vsp3` alone does not carry them, so importing one needs them supplied, once.
   *Prerequisites.* The definition file's format ([OQ-DES-OML5](#open-questions)).

**Recommendation**

Alternative 4. The symmetry is a property of the shape, and the definition file is where the
shape is defined; the import asks for the planes once, and from then on they travel with the
shape. Alternative 3 can be added later so that an exported `.vsp3` also records them, but it is
not needed for the FreeCAD construction.

### OQ-DES-OML5 — The file format that encodes the OML definition — OPEN

**Problem**

The OML definition (stations along the body, a cross-section of a declared type at each, loft
controls per station and side, mirror planes) needs a file encoding that a designer can read and
edit by hand to specify a new shape, and that the tools can read and write without losing
anything (§2.3). The structure is nested (a list of stations, each with a cross-section and four
sides of loft controls), every dimensional value needs its unit stated, and a designer needs to
be able to write comments explaining a value. The project's existing parameter files are CSV
(the sweep axes) and JSON (the cowl parameters), and its Python is 3.13, which reads TOML in the
standard library (`tomllib`) but cannot write it without a dependency.

**Alternatives**

1. **TOML.** One table per station, keys with unit suffixes, comments allowed.
   *Benefits.* Written for hand editing; comments; nested tables read naturally; read by the
   standard library.
   *Drawbacks.* Writing it (for an import) needs a dependency (`tomli-w`) or a small writer of
   the project's own, and neither keeps comments a designer added if the tools rewrite the file.
   *Prerequisites.* A decision on writing: the dependency, or a project writer.
2. **JSON**, as the cowl parameter files are.
   *Benefits.* Read and written by the standard library; consistent with the cowl files.
   *Drawbacks.* No comments; braces, quotes and trailing-comma errors make hand editing
   error-prone.
   *Prerequisites.* None.
3. **YAML.**
   *Benefits.* Comments; compact for nested data.
   *Drawbacks.* Needs a dependency to read and write; significant whitespace and implicit typing
   (a value read as a date or a boolean) are a known source of silent errors.
   *Prerequisites.* A dependency.
4. **CSV, one row per station**, as the sweep axes are.
   *Benefits.* Consistent with the sweep axes; edits in a spreadsheet.
   *Drawbacks.* Flattens four sides of loft controls and type-dependent cross-section parameters
   into many sparse columns; no place for mirror planes or comments.
   *Prerequisites.* A column scheme for every cross-section type.

**Recommendation**

Alternative 1. It is the only one built for hand editing that also reads with no dependency, and
its tables match the definition's shape. The tools write a new file rather than rewrite a
designer's, so a designer's comments are never lost: an import writes a fresh definition file,
and the builder and the export only read.

### OQ-DES-OML6 — How the designer's views are rendered without an interactive session — OPEN

**Problem**

The render workflow (§7) must turn a definition file into a fixed set of images, shaded views of
the solid and section views with curvature combs, from one command, with no interactive FreeCAD
session. FreeCAD's headless interpreter (`freecadcmd`) builds the geometry but has no 3-D view
to render from; shaded views come from the GUI's renderer. The project already uses the headless
interpreter for builds, and a FreeCAD GUI session is usually open on this machine, but a workflow
cannot depend on one. Section views and combs are 2-D and need no 3-D renderer.

**Alternatives**

1. **The FreeCAD GUI, started without a window**, running a script that builds the solid, sets
   each view and saves its image.
   *Benefits.* FreeCAD's own renderer, so the views match what a designer sees in FreeCAD.
   *Drawbacks.* Starting the GUI without a window is not something this project has done, and
   may not work reliably on this machine.
   *Prerequisites.* A test that it starts, renders and exits cleanly here.
2. **Tessellate in `freecadcmd` and draw with a plotting library** (Matplotlib), shaded views
   and section views alike.
   *Benefits.* Fully headless and reliable; section views and combs are drawn exactly as
   measured.
   *Drawbacks.* A new dependency; its shaded 3-D views are plain beside a real renderer.
   *Prerequisites.* Adding the dependency with `uv add`.
3. **Blender**, which the project already uses for assembly views, from a tessellation.
   *Benefits.* The best shaded views.
   *Drawbacks.* The heaviest path, and a second program in the loop for what is a check.
   *Prerequisites.* A tessellation export and a Blender script.
4. **2 for section views and combs, 1 for the shaded views.**
   *Benefits.* Each view from the tool that draws it best: exact 2-D plots, FreeCAD's own
   shading.
   *Drawbacks.* Two mechanisms to maintain.
   *Prerequisites.* As 1 and 2.

**Recommendation**

Not yet: it needs alternative 1's test. If the windowless GUI renders reliably here, alternative
4; if not, alternative 2 for everything. The section views and combs carry most of the check's
value, and alternative 2 draws them in either case.

### OQ-DES-OML7 — Parameters, transition form and OpenVSP arc splitting of the spiral-transition rounded rectangle — OPEN

**Problem**

The spiral-transition rounded rectangle (§3.6) is a cross-section with straight sides and corners
whose curvature across the section rises from zero, smoothly and monotonically over a finite
length, to a constant peak 1/R on a circular arc, then falls back the same way. It exists to
control the curvature profile round a fuselage's corners, which governs flow separation in
crossflow. Its profile requirements are decided (§3.6). What a designer specifies for each corner
is not, and it decides which constraints are active.

Two constraints come from the design. **The transition must not reach further into the straight
side than a given point**: if T is the setback, the distance from the corner's virtual sharp
vertex back along a side to where the transition starts, then T ≤ T_max. And the **curvature must
not exceed a maximum** κ_max = 1/R_min. Within those, a symmetric corner has two degrees of
freedom once the transition's own shape is fixed by a rule: its peak curvature 1/R, and the share
λ of the corner's turn taken by the two transitions (0 for a plain arc, 1 for a corner that is all
transition with no arc). The whole corner scales with R, so T = R·h(λ), with h set by λ and the
corner's angle. Measured 2026-11-29 for a 90° corner with cubic transitions:

| λ | Each transition turns | Arc turns | T | Transition length | Arc length |
| --- | --- | --- | --- | --- | --- |
| 0 | 0° | 90° | 1.00 R | 0 | 1.57 R |
| 0.2 | 9° | 72° | 1.21 R | 0.36 R | 1.26 R |
| 0.4 | 18° | 54° | 1.39 R | 0.69 R | 0.94 R |
| 0.6 | 27° | 36° | 1.56 R | 0.99 R | 0.63 R |
| 0.8 | 36° | 18° | 1.76 R | 1.32 R | 0.31 R |
| 1 | 45° | 0° | 2.00 R | 1.69 R | 0 |

**For a fixed setback, a gentler ramp needs a tighter corner.** At T = T_max the peak curvature is
h(λ)/T_max, which rises with λ: lengthening the transitions to soften the ramp raises the peak
curvature the arc must reach, by up to a factor of two at 90°. The lowest peak curvature for a
given setback is a plain arc, which has no transition at all. So the two constraints cannot both
be honored by optimizing alone: something must state where on that trade the corner sits.

Which constraints bind depends on what is specified as a value and what as a bound:

- **R and λ as values.** The corner is fully determined, T included. T_max and κ_max are checks:
  the corner is refused if T exceeds T_max.
- **R as a value, with the transition starting exactly at T_max.** λ is then solved from
  h(λ) = T_max/R, which has a solution only for R ≤ T_max ≤ h(1)·R, that is 1 R to 2.0 R at 90°.
  Below that range even a plain arc of radius R reaches past the limit, so the corner is
  infeasible. Above it, even an all-transition corner of peak 1/R starts short of the limit, so
  the limit is inactive and λ is undetermined: a required radius the geometry cannot use.
- **T_max as a value (the transition starts exactly there) and λ as a value.** The peak curvature
  h(λ)/T_max is an output, and κ_max is a bound that is either met or not.
- **Only bounds**, T ≤ T_max and κ ≤ κ_max, with a solver choosing. The solver needs an objective
  weighing peak curvature against ramp steepness, which is the λ choice made indirectly.

Separately, the transition's form and OpenVSP's arc splitting are open. A single cubic per
transition meets every profile requirement and is exact in FreeCAD and in OpenVSP's cubic
`EDIT_CURVE`; measured at turns of 10° to 45°, its peak rate of curvature change was 7 % to 40 %
above a linear ramp of the same length (§3.6). The cubic has one free shape parameter beyond its
end conditions, fixed by a rule. OpenVSP cannot hold an arc exactly; four cubics per 90° hold its
curvature within −0.01 % to +0.003 % of 1/R.

*Re-posed 2026-11-29: rewritten around the constraints a corner must meet, a limit on how far the
transition reaches into the straight side and a maximum curvature, after it was found that the
parameterization decides which of them can bind and that a required radius can be unreachable.*

**Alternatives**

1. **R and λ per corner, T_max and κ_max as checks.**
   *Benefits.* Every corner is fully determined by two numbers; the profile is exactly what was
   written.
   *Drawbacks.* The start limit, which is what the structure constrains, is only checked, so the
   designer finds a usable R by trial; a sweep that changes the sides' lengths can push a corner
   over its limit.
   *Prerequisites.* The rule fixing the cubic's free parameter (below).
2. **T_max and λ per corner: the transition starts exactly at the limit; κ_max as a bound.** The
   peak curvature follows, h(λ)/T_max, and the corner is refused, naming it, if that exceeds
   κ_max.
   *Benefits.* Specifies the two things the design controls: where the corner may begin, set by
   the structure, and how gentle its ramp is. Always uses the whole allowed setback, which gives
   the lowest peak curvature available for that ramp. λ is dimensionless and the corner scales
   with T_max, so a corner defined at one `U` holds its shape across the sweep when T_max scales
   with `U`.
   *Drawbacks.* The radius is an output; a designer who thinks in radii reads it from the
   rendered views (§7) rather than writing it.
   *Prerequisites.* As 1, and h(λ) for each corner angle the sections use (keystone and skew make
   it other than 90°).
3. **R and T_max per corner: the transition starts exactly at the limit; λ solved.**
   *Benefits.* Both the radius and the limit are written directly.
   *Drawbacks.* Feasible only within a window (1 R to 2.0 R at 90°); outside it the corner is
   infeasible or the limit goes inactive and λ is undetermined, so it needs a further rule there.
   *Prerequisites.* As 2, and a rule for the cases outside the window.
4. **T_max and the arc's length per corner; R and λ solved.**
   *Benefits.* States the constant-curvature section's size directly.
   *Drawbacks.* Two coupled equations per corner; an arc length does not scale with `U` unless
   written to.
   *Prerequisites.* As 2, and the solve made robust.
5. **Bounds only (T_max, κ_max), with an objective.**
   *Benefits.* The designer writes only the limits.
   *Drawbacks.* Needs a weighting of peak curvature against ramp steepness, which is λ chosen by
   another name, and makes the result depend on a solver.
   *Prerequisites.* The objective and a solver.

For the transition and the export, independent of the choice above: one cubic per transition,
its free parameter set by a stated rule (minimizing the peak rate of curvature change), or two
cubics per transition to come closer to a linear ramp; and OpenVSP's arcs split into the fewest
cubics that meet [OQ-DES-OML3](#open-questions)'s tolerance.

**Recommendation**

Alternative 2, with one cubic per transition set by the stated rule, and OpenVSP's arcs split into
the fewest cubics that meet [OQ-DES-OML3](#open-questions)'s tolerance, four per 90° until that is
set. It specifies what the design actually controls: the structure fixes where a corner may begin,
and the designer chooses the ramp's gentleness, knowing that a gentler ramp costs a tighter peak.
Every constraint is then either a value or a checked bound, none can silently go inactive, and
the maximum curvature is reported as met or refused rather than left unreachable. Corners need
not be symmetric: a corner whose two sides have different limits needs a T_max per side, and
the transitions then differ; that case is for the schema to carry.

---

## Test Strategy

### Unit Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_import_definition_round_trips` | A `.vsp3` read to a definition and written back | Every station, cross-section parameter and loft control read back equal |
| `test_oml_import_unsupported_type_refused` | A `.vsp3` with an unsupported cross-section type | Import refuses, naming the station and type |
| `test_oml_import_asymmetric_plane_refused` | A `.vsp3` not symmetric about a specified plane | Import refuses, naming the plane and the largest asymmetry |
| `test_oml_definition_file_round_trips` | A definition file read and written back | Every value reads back equal |
| `test_oml_unsupported_types_refused` | A station of each type outside §3.1's table, `SUPER_ELLIPSE` among them | Refused, naming the station and the type |
| `test_oml_edit_curve_matches_openvsp` | An `EDIT_CURVE` station in each of its three modes | The FreeCAD section and OpenVSP's agree to rounding |
| `test_oml_spiral_corner_curvature_profile` | A spiral-transition rounded rectangle at several radii and transition sizes | Curvature zero on the sides, monotone in each transition, exactly 1/R on the arc, never above 1/R, continuous at every joint |
| `test_oml_spiral_corner_starts_within_limit` | Corners at several transition shares λ and limits T_max | Each transition starts no further from the corner's vertex than T_max |
| `test_oml_spiral_corner_over_max_curvature_refused` | A corner whose limit and λ need a peak curvature above κ_max | Refused, naming the corner, the curvature needed and κ_max |
| `test_oml_spiral_corner_export_error_stated` | The same sections exported to OpenVSP | OpenVSP's curve matches FreeCAD's on the sides and transitions to rounding, and on the arcs within the stated curvature error |
| `test_oml_definition_file_invalid_value_named` | A definition file with each constraint of §2.3 broken in turn | Reading refuses, naming the file, station and field |
| `test_oml_render_writes_every_view` | Today's nose definition | One non-empty image per view of §7.1, each labeled with its file, `U` and comb scale |

### Geometry Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_solid_valid_at_each_U` | Today's nose and tail, at the sweep's `U` values | A closed, valid solid at each |
| `test_oml_solid_mirror_symmetric` | Today's nose and tail | Each mirrored point lies on the solid's surface, at every specified plane |
| `test_oml_section_square_at_mirror_planes` | Sections at stations along the body | The section's tangent meets each mirror plane square, to the tolerance |
| `test_oml_rounded_rectangle_corner_exact` | A rounded-rectangle station | Corner curvature equals the reciprocal of the corner radius along the arc; sides have zero curvature |
| `test_oml_no_curvature_overshoot` | Today's nose, sections every 1 mm along its length | No section curvature exceeds the largest its two neighboring cross-sections contain |
| `test_oml_equivalence_today_nose_tail` | Today's `.vsp3` and the OML built from it | The §6 report passes the tolerance of OQ-DES-OML3 |

### Sweep Tests

| Test name | Input | Pass criterion |
| --- | --- | --- |
| `test_oml_cowl_builds_at_each_U` | One cowl of each kind at each swept `U`, built on the new OML | The cowl builds and passes its existing checks ([cowl.md](cowl.md)) |
| `test_oml_cowl_offsets_not_refused` | The nose cell's sections at the stations OQ-DES-CW37 records as refused | The raw section's offset by the wall thickness succeeds and passes the offset check |

---

## References

| Reference | Relevance |
| --- | --- |
| [cowl.md §1](cowl.md#1-the-openvsp-shape-representation--where-the-surface-comes-from) | OpenVSP's representation: sections, loft controls, the loft's mathematics |
| [cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra) | The OML's placement in the cowl frame, and the unit convention |
| [cowl.md, OQ-DES-CW37](cowl.md#open-questions) | The offset refusals traced to the §1.1 ridge |
| [freecad_migration.md, UC-9](../architecture/freecad_migration.md) | The use case this module serves |
| [`oml_blank.py`](../../src/Fuselage/freecad/oml_blank.py) | The import this module replaces |
| [`oml_export.py`](../../src/Fuselage/tools/oml_export.py) | Today's OpenVSP API driver, which writes the STEP |
| [`modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3) | Today's OpenVSP model |
