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
    planes["mirror planes<br/>(input to the import §4)"] --> defn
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

The definition holds exactly what an OpenVSP `FuselageGeom` holds, so that a `.vsp3` reads into
it and writes back from it without loss
([cowl.md §1.2](cowl.md#12-the-representation-sections-skinning-loft)):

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

**How the controls change across a corner is not a field.** Every corner spreads its sides'
controls by the same quintic rule (§3.3, decided 2026-12-05), so the definition file carries no
per-corner rule and a round trip through a `.vsp3` loses nothing of it. OpenVSP itself splines the
side values round the section instead (§2.4), and the difference between the two surfaces is the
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
parameter length whatever its physical length. The section parameter $t$ runs from 0 to 4 round
every cross-section, from its right side through its bottom, left and top at $t$ = 1, 2 and 3.
$\mathbf{C}_i(t)$ is station $i$'s cross-section, placed in space.

The steps below run in this order. Steps 1 to 5 happen once per station, step 6 sets what each
station imposes, and steps 7 and 8 build the surface from all of them.

```mermaid
flowchart LR
    subgraph station["Per station i"]
        s1["1. build the named curve,<br/>then re-approximate it:<br/>C_i(t), junctions T_i"]
        s2["2. assumed-circle<br/>direction w(t)"]
        s3["3. spline the four side<br/>controls round t:<br/>θ, φ, S, K"]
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
  fall on a binary fraction of $t$, the bisection crowds segments of $\Delta t = 2^{-11}$ round each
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

**3. Controls are spread round the section by a spline.** Each station has two sides: L, toward
the previous station, and R, toward the next. Each side has four values of each control, at the
right, bottom, left and top ($q = 0, 1, 2, 3$):

- an angle $\theta_q$ (rad);
- a slew $\varphi_q$ (rad), entered negated at the bottom and left;
- a strength $S_q$, dimensionless;
- a curvature $K_q$, dimensionless.

Each control becomes a function of $t$ by the periodic cubic spline (period 4) through its four
values at $t = 0, 1, 2, 3$. The functions are $\theta(t)$, $\varphi(t)$, $S(t)$ and $K(t)$. Four
equal values give a constant.

**4. Each station has a length scale.** Strength and curvature are made dimensional by

$$
\ell_i = \max\!\left(10^{-4},\;
 \min_{j \in \{i-1,\, i+1\}}
 \sqrt{\lVert \mathbf{x}_j - \mathbf{x}_i \rVert^2
 + \max\!\left(\frac{w_j - w_i}{2},\, \frac{h_j - h_i}{2}\right)^{2}}\;\right)
$$

(m). The symbols are:

- $\mathbf{x}_i$ is the station's position;
- $w_i$ and $h_i$ are its width and height, zero for a point;
- the minimum runs over the neighbors that exist;
- the larger change, in width or in height, is the one counted;
- the floor is $10^{-4}$ model units.

The shorter of a station's two neighboring spans sets the scale on both its sides. On today's nose
at `U` = 1, station 2 (an 85 mm circle 6 mm from the tip) has $\ell_2 = 13.87$ mm, from its 6 mm
span to the 60 mm circle before it. That scale also applies on its 44 mm span forward to the
rounded rectangle.

**5. The lengthwise derivatives are fields round each station.** At each junction $t_k \in T_i$ of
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

So $\theta = 0$ leaves along the body axis, positive $\theta$ tilts the surface outward, and
$\theta = \pm\pi/2$ leaves radially, as at a flat end cap. Between junctions the splines are
neither unit nor perpendicular. Across a circle's half-unit gaps $\lvert\mathbf{D}\rvert$ sags 0.13 %
below $S\ell$; across a point station's unit gaps it sags 2.8 %.

![how sampling the field and interpolating it makes its magnitude sag between samples](img/oml_loft/sampling.svg)

The figure plots $\lvert\mathbf{D}\rvert / (S\ell)$ round a station whose controls are equal on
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
  to the others). It is parametric continuity, $C^c$ in $u$, along the body, not continuity round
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
shapes (§1.1, §3.7). The surface is a tensor product, cubic round the body and, in today's shapes,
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
- **Derivatives that are not imposed.** OpenVSP's continuity solve is not a smooth spline: over a
  run of stations with free derivatives it diverges, growing to 10⁷ mm of error at 16 stations.
- **Two API traps for anyone building stations.** Each side's `LRAngleEq`-style ties default to
  on and copy the L values over the R ones, so they must be cleared side by side. A station's
  position is clamped between its neighbors' last-updated positions, so positions must be set in
  order with an update after each.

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
| Spiral-transition rounded rectangle (this project's type, not OpenVSP's) | Straight sides, each corner a monotone curvature transition, a constant-curvature arc and a mirrored transition (§3.6) | Lines, Pythagorean-hodograph quintic transitions, circular arcs | To intent in FreeCAD; exported as an `EDIT_CURVE` whose arcs and transitions are approximated (§3.6) |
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
mirror plane without further constraint. The rate of change of curvature is continuous there only
where it is zero at the plane ([oml_loft.md §5.1](../algorithms/oml_loft.md#51-meeting-a-mirror-plane-square)).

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
   Pieces are defined for the point (all at the point), the circle (item 2) and the rounded
   rectangle. A span that touches an ellipse, an `EDIT_CURVE` or a spiral-transition rounded
   rectangle is refused, naming the span and the type, until those types' pieces are decided, and
   so is a rounded rectangle whose corner arc reaches past the midpoint of a side it joins.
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
   Round the body it has degree 4 between two corner arcs, $4 + 5 = 9$ where one station spreads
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
   carry different controls spreads them across each quarter, in the quarter's own parameter,
   which brings a denominator of its own into every piece of the quarter. Beside a rounded
   rectangle's half side such a patch reaches degree 24, and between two such circles 42, over
   FreeCAD's limit (derived, not built). The second is refused, naming the span. No circle today
   has controls that differ by side.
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
   transitions reweighted, derived (§3.8). Which station's transitions are reweighted where both
   have spiral corners is set with the spiral section's pieces, still to be decided (item 1); until
   then such spans are refused.

What remains: where a rounded rectangle carries a nonzero angle or curvature beside a station whose
sides are not parallel to its own, an edge remains at its joints, reduced but not removed (3.7°
against 5.4° at keystone 0.3 with an angle of 10°). The controls move the surface along each
section's normal, whose rate of turn jumps at a joint with the curvature, and no layout of $v$
cancels that. A circle's curvature does not jump at its joints, so a circle's controls leave none.

OpenVSP's lengthwise controls are applied along the body, with the meaning §2.4 gives them.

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

**Each control is constant along each straight side.** A station's four values of each control
apply along the whole straight run of their side, and change only across the corners. OpenVSP
instead splines the four values round the whole section, which carries a difference between sides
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
agree the field is constant round it.

$g$ has zero first and second derivatives at both ends. So the controls add no crease and no step
in curvature round the section at a corner's ends; the only steps are the ones the section's own
geometry makes. It is the same rule at every corner: no simpler spread can be chosen.

What a blend of components gives mid-corner is not a blend of angle and strength. On today's tail,
at station 2 between its right and bottom sides, the surface leaves mid-corner at −17.6°, where
interpolating the angle would give −21.25°, with strength 1 % lower; two sides 90° apart in angle
would blend to a strength 29 % low mid-corner. A corner whose sides differ also bends the sections
near it tighter than the stations, by how far its sides' controls carry the corner's two ends
apart along the body (§3.8): 0.229 mm⁻¹ against the stations' 0.1 on today's tail. On a spiral
corner's transitions the field is exact, since each is a Pythagorean-hodograph quintic whose unit
normal is rational (§3.6; decided 2026-12-06, [OQ-DES-OML14](#open-questions)). How ψ runs across
a spiral corner's three pieces is [OQ-DES-OML17](#open-questions).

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
   controls alike, maps the span's surface to itself. A series of stations that all have a symmetry
   therefore gives a loft that has it, and a span between two circles is symmetric under every
   rotation about the axis and every mirror plane through it (set 2026-12-04). Item 2 makes the
   specified mirror planes exact by construction (§3.2); this item covers every other symmetry,
   such as a circle's, which no finite set of mirror planes builds. The loft's layout meets it
   through §3.3's rule that both circles of a span share one layout (§3.8).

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
   relative tolerance. Both are set when the superellipse is implemented, against the same
   reference as the equivalence tolerances (§6), OpenVSP's analysis discretization.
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
section's sharpest corner is the one that can fail the check. For example, take a transition
that turns φ = 36° with $L_t$ = 1.132 R and ends at $X$ = 1.087 R, $Y$ = 0.233 R:

| Corner turn Θ | Setback T | Arc length | Transition length |
| --- | --- | --- | --- |
| 72° | 1.257 R | 0 | 1.132 R |
| 90° | 1.542 R | 0.314 R | 1.132 R |
| 120° | 2.305 R | 0.838 R | 1.132 R |

**A corner with no room for an arc.** Where Θ < 2φ, each transition keeps its length $L_t$ and
turns Θ/2. Its end curvature then falls below 1/R, and the two transitions meet on the bisector
with no arc between them. Such a corner is gentler than the written radius, never tighter, so the
floor R_min cannot be broken by it, and the transition length stays the same at every turn.

**The transition's form: a Pythagorean-hodograph quintic** (decided 2026-12-06,
[OQ-DES-OML14](#open-questions)). Each transition is a planar Pythagorean-hodograph (PH) quintic.
In the frame above, written as complex numbers, its derivative is $w(t)^2$, with $w$ a quadratic
whose Bernstein coefficients are $w_0$, $w_1$ and $w_2$ (m$^{1/2}$). Its speed $\lvert w \rvert^2$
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
whole transition scales with R, so whatever rule chooses them is computed once per $L_t/R$ and
tabulated. Which rule is [OQ-DES-OML13](#open-questions), reopened 2026-12-06; its evidence is
there. A corner with no arc uses the same rule with its turn fixed at Θ/2 and its end curvature
free below 1/R.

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
two per transition are within 2.8 × 10⁻⁴ R and 0.8 % of 1/R in curvature, four within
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

How finely the arcs and transitions are split for OpenVSP is part of
[OQ-DES-OML13](#open-questions), reopened 2026-12-06.

### 3.7 The mathematics of the loft

**Not yet implemented.** The derivations are in [oml_loft.md](../algorithms/oml_loft.md); this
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

**The bound that matters downstream.** The cowl's wall of thickness $t$ is an inward offset of
this surface, which exists only where every section's convex curvature is below $1/t$, 1667 m⁻¹
for the 0.6 mm wall. A sharp edge violates that at every thickness, and a ridge like §1.1's or §1.2's
violates it wherever its radius falls below $t$.

### 3.8 Why the loft is laid out this way: what was measured

The construction of §3.3 rests on the measurements below, made for
[OQ-DES-OML2](#open-questions) and [OQ-DES-OML11](#open-questions), both decided 2026-12-05.
Lengths are in mm at `U` = 1. Each was measured on the
loft's defining formula evaluated exactly, and the constructions that decided the question were
also built in FreeCAD as exact patches and measured there. Every table is reproduced by a script
in [oml_station_study/](../../src/Fuselage/tools/oml_station_study/), with its data under
[doc/data/](../data/).

**The nose's ridge is an edge.** OpenVSP's surface on today's nose, from its 85 mm circle to its
100 mm square with 10 mm corners, reads 2.5 mm⁻¹ (a radius of 0.4 mm, against the 0.6 mm wall)
near the square's corner junctions (§1.1). OpenVSP spreads $v$ evenly round the circle and gives
each quarter of the square two fifths per half side and a fifth to the corner. Sampled at 4,001
points, its square runs at 1.045 of its mean parameter speed on the sides and 0.82 to 0.84 on the
corners, changing between $u$ = 0.08 and 0.10, while its circle varies smoothly within 0.978 to
1.054. So at the corner's start the square's speed drops to 0.79 of the side's while the circle's
tangent points 36° away.
Joined exactly, OpenVSP's own two curves give every section an edge there (2.1° at mid-span), and
inside every piece no section bends tighter than 0.098 mm⁻¹. Sampled ever more densely round one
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

#### Stations inside a body

A body has stations between spans, and three cases arise there that a single span cannot show. Each
was built in FreeCAD as exact patches, sewn, and measured. **The trapezoid** below is OpenVSP's
rounded rectangle with keystone 0.3: OpenVSP's keystone $k$ sets the top edge to $2kw$ and the
bottom to $2(1-k)w$ for a section of width $w$, so with $w$ = 100 mm its top is 60 mm and its bottom
140 mm, 80 mm tall with 10 mm corners. It was chosen because its sides slant, so its joints do not
fall at a square's angles. Next to the 100 mm square a circle's quarters are divided 37.6°, 14.8°,
37.6°; next to the trapezoid they differ round the circle.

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

![departure from the circle round the section halfway along the span, for the two spans with the rule broken, against zero for circles divided alike](img/oml_stations/circle_span_departure.svg)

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

---

## 4. Import from OpenVSP — §4

**Not yet implemented.** The import reads a `.vsp3` through OpenVSP's Python API, not its XML:
the XML's section-type labels are stale and have already produced wrong answers
([cowl.md §1.1](cowl.md#11-what-the-model-actually-contains)). It fills the definition (§2) from
the model, takes the mirror planes as an input, since a `.vsp3` does not record them, and writes
both into a fresh definition file (§2.3).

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

**The export adds stations to hold a tolerance** (decided 2026-12-01). OpenVSP evaluates the same
definition differently from the FreeCAD construction in three ways:

- it measures angles from its assumed circle;
- it splines controls round the whole section;
- it joins points of equal parameter rather than corresponding features.

So its surface departs from the FreeCAD OML between stations wherever these matter. The export
therefore writes, between the definition's own stations, additional stations taken from the
FreeCAD OML, as many as keep OpenVSP's surface within the equivalence tolerance (§6). The
definition's own stations go out with their own values; the added ones are generated.

**How the added stations are made** (decided 2026-12-02, [OQ-DES-OML12](#open-questions)):

- **Which spans.** Only spans where OpenVSP departs from the FreeCAD OML: those where an angle or
  curvature is nonzero on a non-circular section, or where a circle meets a rounded rectangle.
  Spans that close to a point get none; they are exact with the definition's own controls,
  rescaled to the export's length scale. On today's nose, every other span already agrees to
  within 0.006 mm.
- **Section.** Each added station is the FreeCAD OML's section at its place in the span, written
  as an OpenVSP rounded rectangle.
- **Derivatives.** Every added station sets its angle, slew, strength and curvature on every
  side, equal on its L and R sides, from the FreeCAD OML's exact first and second derivatives at
  that side's midpoint, where OpenVSP's assumed circle and the true normal agree. Nothing is left
  to OpenVSP's continuity solve, which diverges over a run of free stations.
- **Placement: mid-span spacing.** With $N$ stations added to a span, station $k = 1, \dots, N$
  sits at the span's lengthwise parameter

  $$
  s_k = \frac{1}{2}\left(f_k + \frac{\arccos(1 - 2 f_k)}{\pi}\right), \qquad f_k = \frac{k}{N + 1},
  $$

  halfway between even spacing and its inverse-cosine map, which crowds stations toward the middle
  of the span. That is where the error is largest: at the definition's own stations a section's
  corners and sides move outward at the same rate, and four side values carry them exactly, but
  inside the span, as a circle squares up, the corners move faster, and the spline of four side
  values that OpenVSP spreads round an added station cannot follow.
- **Count.** The error falls as $1/N$. Each span's count is the smallest $N$ whose measured
  constant meets the equivalence tolerance (§6, [OQ-DES-OML3](#open-questions)). On today's shapes
  the constants are about 2.7 mm on the nose's circle-to-square span and 2.5 mm on the tail's
  span, so a 0.1 mm tolerance needs about 28 and 26 stations.
- **Edit curves where a circle meets a rounded rectangle, if the tolerance allows.** With their
  arc ends at the same parameter on both stations, edit curves make OpenVSP join those sections by
  feature, which cuts that span's error with no stations added from 1.80 mm to 0.22 mm. If the
  equivalence tolerance is 0.25 mm or looser, such spans go out as edit curves with no stations
  added; at a tighter one they gain nothing at the largest error, and the span is exported as
  above.

The measurements behind these choices, and the measurement script that reproduces them, are in
[oml_export_stations.csv](../data/oml_export_stations.csv) and
[measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py).

**Building the export through OpenVSP's API is slow at high station counts.** Each station's
position must be set and the model updated in turn, since the API clamps a station between its
neighbors' last-updated positions: 78 s at 30 stations, about 2.3 h at 102.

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

**Each of the four measures has its own tolerance** ([OQ-DES-OML3](#open-questions), resolved
2026-11-30): the two-way distance at the stations, where it bounds OpenVSP's approximation of each
cross-section type; the same between the stations, where it bounds the two lofts' difference; and
the relative differences in volume and wetted area, which catch a gross error such as a missing
region that sampled distances could miss. Every tolerance is set against the discretization
OpenVSP's analysis tools use, a tessellation or a panel mesh, not against the parts' tolerances,
because the parts are cut from the exact FreeCAD solid and equivalence governs only how faithfully
OpenVSP's representation stands for it. The numbers are fixed from a measurement of today's nose
and tail against the exact construction once it exists; until then the check reports its measures
without a verdict. The between-stations tolerance must admit the loft of §3.3
([OQ-DES-OML2](#open-questions)), since a loft without OpenVSP's ridge differs
from OpenVSP there by design.

The check's job is also diagnostic: run on today's nose, it would report the §1.1 ridge as a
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
| Definition file | `.toml` | UC-OML-5: the designer's encoding of a shape; written fresh by the import, read by the export and the builder, never rewritten |
| Rendered views | `.png` | UC-OML-6: the views of §7.1, one file per view |

---

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-DES-OML13 | Which rule chooses a spiral corner's PH quintic transition for its length, and how finely the export splits arcs and transitions for OpenVSP. | Blocking IP-OML-9 |
| OQ-DES-OML16 | How an import recognizes the stations an export added, so a round trip does not make them part of the definition. | Blocking IP-OML-15 |
| OQ-DES-OML17 | How the corner spread's parameter runs across a spiral corner's transition, arc and transition. | Not blocking |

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
point at the same $v$ on the next, so its shape is set by how $v$ is laid out round each: which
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
recommendation called alternative 5 exact in FreeCAD having built it only with controls equal round
each station. With a corner field it is not: composing each corner arc with a cubic triples its
degree, and a quintic spread then needs degree 27, which FreeCAD refuses. Every alternative's degree
is now stated with the controls' field, and the recommendation is withheld until a variant that
keeps the corners' degree has been built (Recommendation).*

*Re-posed 2026-12-05: alternative 6 added, which leaves every corner arc in its own form, after it
was built in FreeCAD with a quintic corner field on today's tail and measured (§3.8).*

**Alternatives**

Degrees are round the body, with a corner spread of degree $q$ (5 for the quintic).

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
differ by up to 30° to 36°, so where θ ≠ 0 the tangent leans round the body: by up to 10° on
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

- The definition file's per-corner rule, already in its schema, reader, writer and import
  (`corner_rule`), is to be removed (IP-OML-19).
- Mid-corner a blend of components is not a blend of angle and strength: on today's tail −17.6°
  where the angle blend gives −21.25°, and two sides 90° apart in angle would blend to a strength
  29 % low.
- The overshoot remains: sections near today's tail's top-right corner bend at 0.229 mm⁻¹ against
  the stations' 0.1, a radius of 4.4 mm against the 0.6 mm wall, measured round the section. It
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
loft angles from an assumed circle, splines each control round the section from four side values,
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
   amount by which the target's outward speed round the section departs from four side values'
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
  form, on today's nose and a tail with controls equal round each station, all of whose corners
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

### OQ-DES-OML13 — The spiral corner's transition shape for a given length, and OpenVSP arc splitting — OPEN

**Problem**

A spiral-transition rounded rectangle is this project's own cross-section type: straight sides
joined at each corner by a transition whose curvature rises monotonically from zero to 1/R, a
circular arc of radius R (m), and a mirrored transition. It exists to bound how fast curvature
changes round the section, to reduce flow separation in crossflow. Each corner is written as R and
the transition's path length $L_t$ (m), and every transition with those values is one curve
(OQ-DES-OML7).

Each transition is a planar Pythagorean-hodograph (PH) quintic, decided 2026-12-06 by
[OQ-DES-OML14](#open-questions) because its unit normal, unlike a cubic's, is rational, so the loft's
lengthwise field is exact on it. Written as complex numbers in a frame along the side, its
derivative is $w(t)^2$ with $w$ a quadratic of Bernstein coefficients $w_0$, $w_1$, $w_2$. Leaving
the side with zero curvature and meeting the arc with its tangent and curvature 1/R leave three
real numbers, $w_0$, the end parameter ρ and the turn φ (rad), and the length fixes one. A rule must
choose the other two. It also sets φ, and with it the arc's length (Θ − 2φ)R for a corner turning
Θ, the corner's setback from its vertex, and the turn 2φ below which a corner has no arc. The whole
transition scales with R, so the rule is tabulated once per $L_t/R$, and it must keep curvature
rising monotonically, never above 1/R. A corner with no arc needs the same rule at a fixed turn
Θ/2 with its end curvature free below 1/R. No flow analysis has yet said which measure of the
curvature's rate of change the flow responds to.

The question also covers how finely the export splits the section for OpenVSP's cubic
`EDIT_CURVE`. OpenVSP needs no exactness; the FreeCAD solid does. Its arcs were always approximated
there, and now its transitions are too. No shape today has a spiral corner.

*Re-posed 2026-12-06: reopened. It was resolved 2026-12-02 on alternative 1, the gentlest steepest
ramp, for a transition made of one cubic, with OpenVSP's arcs split into the fewest cubics meeting
[OQ-DES-OML3](#open-questions)'s tolerance (inferred). [OQ-DES-OML14](#open-questions) replaced the
cubic by a PH quintic. Every alternative is restated for the quintic, the two-cubic alternative is
dropped with the cubic, and the splitting now covers the transitions, which are no longer exact in
OpenVSP.*

**Alternatives**

1. **The gentlest steepest ramp for the length.** Minimize the peak rate of curvature change
   dκ/ds (m⁻²) along the transition at the given $L_t/R$, subject to monotone curvature, and
   tabulate it.
   *Benefits.* Optimizes directly the quantity the section type exists to bound. Measured: the
   quintic's peak is 0.2 % to 16 % above a linear ramp's over $L_t$ = 0.25 R to 2 R, against the
   replaced cubic's 0.65 % to 58 % (Evidence), and the optimizer exists as study code. Measured
   by alternative 2's objective as well, it is within 0.4 % of alternative 2's optimum at every
   length.
   *Drawbacks.* Peak dκ/ds is not validated against the flow. φ is an output, not chosen.
   *Prerequisites.* None.
2. **The least total ramp for the length.** Minimize $\int (\mathrm{d}\kappa/\mathrm{d}s)^2\,
   \mathrm{d}s$ instead.
   *Benefits.* Suits a flow response that accumulates along the section, and is a smooth objective.
   *Drawbacks.* A steeper peak, for little gain on its own measure. Measured: its peak is 0.4 % to
   23 % above a linear ramp's, against alternative 1's 0.2 % to 16 %, and its total is at most
   0.4 % below alternative 1's (Evidence). Not validated against the flow either.
   *Prerequisites.* None; the study code computes it.
3. **The turn written as well.** The designer writes φ per corner, and alternative 1's objective
   chooses the one free number left.
   *Benefits.* The designer controls the arc's length directly.
   *Drawbacks.* A third number per corner and a table over two inputs. A written turn away from
   alternative 1's steepens the ramp quickly for a small change in the arc. Measured: a turn 5 %
   off raises the peak by 2 to 9 points of a linear ramp's, and 20 % off by 29 to 122, while 5 %
   moves the arc's length by only 0.057 R at $L_t$ = 1.132 R (Evidence). A monotone transition
   exists only up to 1.49 to 1.90 times alternative 1's turn, depending on the length.
   *Prerequisites.* The two-input table, which the study code computes.

Independently, the export splits each arc and each transition into the fewest cubics that meet
OQ-DES-OML3's tolerance, or into a fixed number: four per 90° of arc and two per transition.
OQ-DES-OML3 set its tolerances against OpenVSP's discretization without yet giving numbers.

**Recommendation**

Alternative 1: it optimizes directly the quantity the section type exists to bound, and gives up
almost nothing under the other measure. Alternative 2 steepens the peak by up to 6.5 points of a
linear ramp's to lower its own total by at most 0.4 %. Alternative 3's written turn steepens the
peak quickly for a small change in the arc's length. Split the arcs and transitions
into the fewest cubics meeting OQ-DES-OML3's tolerance, four per 90° and two per transition until
that tolerance has numbers. Alternative 2 is the option if flow analysis shows a cumulative measure
matters more than the peak.

**Evidence**

*2026-12-06.* Alternative 1's rule was computed for the cubic, the PH quintic and the PH septic
(the next PH degree, declined under OQ-DES-OML14) at seven transition lengths by
[spiral_transition.py](../../src/Fuselage/tools/oml_station_study/spiral_transition.py). It ran a
multistart Nelder–Mead search over each family's free numbers with monotone curvature enforced, and
read the peak dκ/ds on 40 001 samples. The table gives each peak over a linear ramp's
$1/(R L_t)$, the least any monotone ramp of that length can have:

| $L_t/R$ | Cubic | PH quintic | PH septic |
| --- | --- | --- | --- |
| 0.25 | 1.0065 | 1.0022 | 1.0001 |
| 0.5 | 1.0267 | 1.0090 | 1.0002 |
| 0.75 | 1.0624 | 1.0205 | 1.0002 |
| 1.0 | 1.1168 | 1.0370 | 1.0005 |
| 1.132 | 1.1544 | 1.0479 | 1.0006 |
| 1.5 | 1.2967 | 1.0869 | 1.0008 |
| 2.0 | 1.5769 | 1.1633 | 1.0010 |

The quintic, with as many free numbers as the cubic, cuts its excess over a linear ramp by about two
thirds or more at every length. Up to 1.132 R the three turn within 0.31° of each other; beyond
that the cubic cannot reach the gentler shapes and turns less, 52.8° against the quintic's 57.7° at
2 R. Held for OpenVSP by cubics through the quintic's points and tangents at equal steps of its
parameter, a transition at 1.132 R is within 2.8 × 10⁻⁴ R and 0.8 % of 1/R in curvature with two
cubics, and within 2.1 × 10⁻⁵ R and 0.16 % with four. Data:
[oml14_spiral_transition_shapes.csv](../data/oml14_spiral_transition_shapes.csv) and
[oml14_spiral_transition_vsp_cubics.csv](../data/oml14_spiral_transition_vsp_cubics.csv).
With two cubics per transition the curvature error grows with the length, to 2.7 % of 1/R at 2 R;
four keep it at or below 0.53 % at every length measured.

*2026-12-06.* Alternatives 2 and 3, and the corner with no arc, were measured for the PH quintic at
the same seven lengths by
[spiral_transition_rules.py](../../src/Fuselage/tools/oml_station_study/spiral_transition_rules.py),
with the same search.

Alternative 2's objective, the total $J = \int (\mathrm{d}\kappa/\mathrm{d}s)^2\,\mathrm{d}s$, is
given over a linear ramp's $1/(R^2 L_t)$, the least any ramp of that length can have. Each rule's
optimum is scored under both measures:

| $L_t/R$ | Alt. 1: peak | Alt. 1: total | Alt. 2: peak | Alt. 2: total |
| --- | --- | --- | --- | --- |
| 0.25 | 1.0022 | 1.0000 | 1.0037 | 1.0000 |
| 0.5 | 1.0090 | 1.0001 | 1.0147 | 1.0000 |
| 0.75 | 1.0205 | 1.0004 | 1.0332 | 1.0002 |
| 1.0 | 1.0370 | 1.0012 | 1.0591 | 1.0007 |
| 1.132 | 1.0479 | 1.0019 | 1.0757 | 1.0012 |
| 1.5 | 1.0869 | 1.0056 | 1.1320 | 1.0038 |
| 2.0 | 1.1633 | 1.0164 | 1.2281 | 1.0125 |

Both rules come close to the linear ramp's total, so alternative 2 has little to gain on its own
measure: at most 0.4 %, for a peak up to 6.5 points steeper. The two turn within 1.12° of each
other.

For alternative 3, the turn was fixed at multiples of alternative 1's and the one free number left
chosen by alternative 1's objective. The peak over a linear ramp's:

| $L_t/R$ | 0.9 φ | 0.95 φ | φ | 1.05 φ | 1.1 φ |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 1.1918 | 1.0918 | 1.0022 | 1.0874 | 1.1790 |
| 0.5 | 1.1942 | 1.0947 | 1.0090 | 1.0847 | 1.1755 |
| 1.0 | 1.2057 | 1.1088 | 1.0370 | 1.0793 | 1.1596 |
| 1.132 | 1.2108 | 1.1148 | 1.0479 | 1.0843 | 1.1552 |
| 2.0 | 1.2848 | 1.1976 | 1.1633 | 1.1819 | 1.2406 |

The peak rises roughly in proportion to the turn's offset, not with its square: the least peak
is a corner of the objective, not a smooth minimum. At 0.8 φ and 1.2 φ it is 1.33 to 2.39. Each
1 % of turn moves the arc's length by 0.02 φR. A monotone transition exists up to 1.81 φ to 1.90 φ
at 1.132 R and below, 1.66 φ at 1.5 R and 1.49 φ at 2 R, and at every smaller turn scanned, down
to 0.01 φ.

A corner with no arc has transitions each turning τ, half the corner's turn, with the end curvature
free. Since κ(0) = 0 and dκ/ds ≤ M bound the turn over $L_t$ by $M L_t^2/2$, no such transition
has a peak below $2\tau/L_t^2$. At τ from 0.25 φ to 0.9 φ, the quintic's least peak is within
0.01 % to 6.0 % of that bound, the largest at 2 R and 0.9 φ. A monotone transition was found in
every case, ending at 0.81 to 0.90 of 1/R at 0.9 φ, never above it. This case was not measured
under alternative 2's objective.

Data: [oml13_spiral_transition_rules.csv](../data/oml13_spiral_transition_rules.csv),
[oml13_spiral_transition_written_turn.csv](../data/oml13_spiral_transition_written_turn.csv) and
[oml13_spiral_transition_no_arc.csv](../data/oml13_spiral_transition_no_arc.csv).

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
triples every piece's degree round the body. Each alternative's degree is restated against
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

- Spans touching a spiral section stay refused (OQ-DES-OML15) until the section's pieces and
  OQ-DES-OML17 are decided.
- Only the patch beside an arc was built (degree 16 with the spread); 18 between two spiral corners
  is derived.
- If OQ-DES-OML17 takes a degree-2 ψ, two reweighted spiral corners in one span reach 28, over the
  limit.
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
  corner's inner joints"; the ramp measurements, in [OQ-DES-OML13](#open-questions)'s evidence.
- The study code: [spiral_transition.py](../../src/Fuselage/tools/oml_station_study/spiral_transition.py)
  and [spiral_joint.py](../../src/Fuselage/tools/oml_station_study/spiral_joint.py).

### OQ-DES-OML15 — Which segments correspond between cross-sections of different types — RESOLVED 2026-12-05

**Problem**

The loft joins two stations piece by piece, each piece given the same range of the section
parameter $v$ on both, so it needs each type's pieces and a rule for each piece's share of $v$.
Pieces were defined only for the point, the circle and the rounded rectangle. The ellipse has no
joints of its own, an `EDIT_CURVE`'s segments are the designer's, and a spiral corner has
transitions a plain corner lacks. The shares do not change the edge at a joint, but they set how
fast a blend moves round each piece, and so its overshoot and the end slopes the half sides need.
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

### OQ-DES-OML16 — How an import tells the definition's stations from those the export added — OPEN

**Problem**

The export (§5) writes the definition's own stations, and between them, where OpenVSP's surface
would otherwise depart from the FreeCAD OML, stations it generates. About 26 to 28 are added per
span at a 0.1 mm tolerance on today's shapes. Each added station is written as an ordinary OpenVSP
rounded rectangle with every control set. A `.vsp3` carries no field saying a station was
generated. An import of an exported file (§4) would therefore read the added stations as part of
the definition, and turn the approximation into the shape, so that a round trip multiplies the
station count and changes the definition. [OQ-DES-OML10](#open-questions)'s caveats record that
the import must recognize them, but not how. The import and export round-trip test
(`test_oml_import_definition_round_trips`) cannot be passed by a `.vsp3` with added stations until
this is decided.

**Alternatives**

1. **Mark added stations in the `.vsp3`.** Write an identifying name on each added cross-section,
   or a parameter in a user parameter group that OpenVSP stores in the file but does not use, and
   have the import drop marked stations.
   *Benefits.* The file alone says what was generated, and a designer sees it in OpenVSP.
   *Drawbacks.* A designer editing in OpenVSP can delete or copy a marker, or insert a station
   between marked ones, and the import must decide what an edited marked station means.
   *Prerequisites.* Confirming that OpenVSP keeps cross-section names or user parameters through a
   save and a reload.
2. **A sidecar file beside the `.vsp3`.** The export writes the definition file next to the `.vsp3`,
   and an import of an exported model is pointed at it, rather than reconstructing the definition
   from the stations.
   *Benefits.* No marker in OpenVSP, and the definition round-trips exactly, every field included.
   *Drawbacks.* Edits made in OpenVSP are not carried into the definition; the import has to detect
   that the `.vsp3` was changed after export (for example by its stations no longer matching), and
   then refuse or fall back.
   *Prerequisites.* A rule for detecting a stale sidecar.
3. **Refuse to import an exported file with added stations.** A designer edits the definition, not
   the exported model.
   *Benefits.* Nothing to build.
   *Drawbacks.* OpenVSP stops being an authoring tool for any shape that once went through an
   export, which UC-OML-1 and UC-OML-2 together assume it is.
   *Prerequisites.* A way to recognize such a file, which is alternative 1's marker anyway.

**Recommendation**

Alternative 1 with a user-parameter marker, if OpenVSP keeps it through a save and reload, since
the file then explains itself to both tools; alternative 2 otherwise.

---

### OQ-DES-OML17 — How the corner spread's parameter runs across a spiral corner — OPEN

**Problem**

The loft sets the surface's first and second derivatives along the body at each station from loft
controls written per side: an angle θ (rad), a strength $S$ and a curvature $K$ (dimensionless).
They are constant along each straight side. Across a corner whose two sides' controls differ, the
four components $S\cos\theta$, $S\sin\theta$, $-K\sin\theta$ and $K\cos\theta$ blend from one side's
values to the other's by the quintic smoothstep $g(\psi) = 10\psi^3 - 15\psi^4 + 6\psi^5$, where
ψ ∈ [0, 1] is the corner's own parameter (OQ-DES-OML11). $g$ has zero first and second derivatives
at both ends, so the blend adds no crease and no step in curvature at the corner's ends. On a plain
corner ψ is the arc's own rational parameter, and the field is exact in FreeCAD at degree 9.

A spiral corner (§3.6) is three pieces: a PH quintic transition, a circular arc and a mirrored
transition, each with its own parameter. ψ must be pieced together from them, and nothing defines
how. The field is written on the station's geometry, not on the loft's section parameter, so ψ is
a function of position round the corner. Its rate along the section must be continuous at the two
inner joints, or the controls' rate of change steps there and creases the surface along the line
each joint traces between stations. The section type exists to bound how fast curvature changes,
so a step in the surface's curvature at the inner joints, which a step in ψ's second rate makes,
works against it. The degree of every patch must stay within FreeCAD's limit of 25. No shape today
has a spiral corner, and spans touching one are refused until this and the section's pieces are
decided.

**Alternatives**

1. **ψ linear in each piece, with shares matched to its rate at the inner joints.** The arc's
   share and a transition's stand in the ratio of their parameter speeds at the joint, which one
   ratio does for a symmetric corner. FreeCAD geometry: exact; the spread keeps degree 5 in each
   piece, so a patch has degree 16 beside an arc and 18 between two spiral corners, the transitions
   reweighted (OQ-DES-OML14).
   *Benefits.* Spreads the controls' change over the whole corner, at no added degree.
   *Drawbacks.* ψ's own rate steps at the inner joints, so the surface's curvature round the
   section steps along each joint's line between stations. Not measured.
   *Prerequisites.* None.
2. **ψ a polynomial of degree 2 in each piece, matching its rate and the rate of its rate.**
   FreeCAD geometry: exact; the spread has degree 10, so a patch has degree 21 beside an arc and 28
   between two reweighted spiral corners, over the limit.
   *Benefits.* No step at the inner joints.
   *Drawbacks.* Two spiral corners whose controls differ cannot share a span.
   *Prerequisites.* None.
3. **The spread on the arc only.** Each transition holds its own side's controls, and ψ runs over
   the arc alone as on a plain corner. Since $g$ has zero first and second derivatives at its ends,
   the field is continuous with its first two rates at the inner joints. FreeCAD geometry: exact; a
   transition's field is then that of constant controls, so a patch has degree 16 beside an arc and
   18 between two spiral corners, as in 1.
   *Benefits.* No crease and no step anywhere, at no added degree.
   *Drawbacks.* The change is concentrated on the arc, shorter than the whole corner, so the
   sections bend more there; how much was not measured. A corner too shallow to have an arc has
   nowhere to spread and must fall back to 1 or be refused when its sides' controls differ.
   *Prerequisites.* None.

**Recommendation**

Not yet: it depends on a measurement that does not exist. Between 1 and 3, the choice is between a
curvature step at the inner joints and a tighter bend on the arc. Both are to be measured on one
tabulated spiral corner whose sides' controls differ, in the manner of §3.8's spread measurements,
and compared with what the section type is meant to bound. Alternative 2 is not recommended, since
it forbids two such spiral corners in one span.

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
| `test_oml_spiral_transition_gentlest_for_length` | Transitions tabulated at several $L_t/R$, and the arc-less case at several turns | Each is a PH quintic with path length $L_t$, monotone curvature and the stated end curvature; no nearby shape of the same length scores better under the rule [OQ-DES-OML13](#open-questions) decides |
| `test_oml_spiral_transition_normal_rational` | Tabulated transitions with a nonzero angle and curvature written | The transition's speed is a polynomial; the field built from its rational normal equals the field from the true unit normal, evaluated point by point, to rounding |
| `test_oml_spiral_corner_transition_length_constant` | Corners of one R and $L_t$ at turns from 2φ to 150° | Every transition is the same curve, of path length $L_t$; each arc turns Θ − 2φ |
| `test_oml_spiral_corner_without_arc` | A corner of turn below 2φ | No arc; each transition has path length $L_t$, turns Θ/2, rises monotonically and ends below 1/R |
| `test_oml_spiral_corner_setback_matches_formula` | Corners at several turns | The setback measured from the virtual vertex equals T(Θ) of §3.6 |
| `test_oml_spiral_corner_over_setback_refused` | A corner whose T(Θ) exceeds T_max | Refused, naming the corner, its T and T_max |
| `test_oml_spiral_corner_under_min_radius_refused` | A corner written with R below R_min | Refused, naming the corner, R and R_min |
| `test_oml_spiral_corner_export_error_stated` | The same sections exported to OpenVSP | OpenVSP's curve matches FreeCAD's on the sides to rounding, and on the arcs and transitions within the stated distance and curvature error |
| `test_oml_corner_controls_quintic` | A rounded-rectangle station whose sides' controls differ | Across every corner, each of the derivatives' components on the axis and the true normal equals the quintic smoothstep between its sides' values in the arc's own parameter, and every component is constant along every side |
| `test_oml_corner_rule_field_refused` | A definition file that writes a corner rule | Reading refuses it, naming the file, station and field |
| `test_oml_definition_file_invalid_value_named` | A definition file with each constraint of §2.3 broken in turn | Reading refuses, naming the file, station and field |
| `test_oml_loft_circle_arcs_in_neighbor_proportions` | The 85 mm circle beside the 100 mm square and beside the trapezoid of §3.8 | Each arc turns a quarter turn times its piece's share of the neighbor's quarter length; the quarter points are joints in both layouts |
| `test_oml_loft_circles_share_one_layout` | Bodies with circle-to-circle and point-to-circle spans, with and without a rounded rectangle | Both circles of each such span carry the layout of the nearest rounded rectangle, the forward one on a tie, or three equal arcs per quarter where there is none |
| `test_oml_loft_corners_keep_own_form` | Today's tail span and a circle-to-square span | Every corner patch is its arc's own rational quadratic, unreparameterized; each half side meets its corner at the corner's speed and the other half side at the geometric mean of theirs |
| `test_oml_loft_steep_half_side_degree` | Today's tail span, whose station 2 needs an end slope of 4.05 | The straight half side takes the least degree at or above its slopes' sum (6), and its reparameterization is monotone |
| `test_oml_loft_backward_arc_refused` | A span whose speed matching needs an end slope above 3 on a circle's half side | Refused, naming the span and the piece |
| `test_oml_loft_two_differing_circles_refused` | A span between two circles whose sides' controls differ | Refused, naming the span |
| `test_oml_loft_spiral_inner_joint_reweighted` | A span between a spiral-transition rounded rectangle and a plain one whose speed ratios across the inner joints differ, with the controls constant and with the spread | Each transition's weights are its own times $\mu^i$; its shape and field are unchanged to rounding; no edge at the inner joints; every patch within FreeCAD's degree limit |
| `test_oml_loft_undecided_type_refused` | Spans touching an ellipse, an `EDIT_CURVE`, a spiral-transition rounded rectangle, and a rounded rectangle whose corner arc passes a side's midpoint | Each refused, naming the span and the type |
| `test_oml_loft_shares_by_averaged_length` | Today's nose and tail spans | Each piece's range of $v$ is its two stations' lengths averaged, over the sum, and equal on both stations |
| `test_oml_loft_patch_degree_within_limit` | Every span of today's nose and tail | Every patch's degree round the body and along it is at most FreeCAD's `MaxDegree`, 25 |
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
