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
file, and the builder and the export only read. Its fields are specified in a schema document,
written with the `/schema` skill under `doc/schemas/`, which does not exist yet.

**Some fields have no counterpart in a `.vsp3`.** A corner's rule for spreading the loft controls
(§3.3) is one of them. It defaults to the quintic smoothstep, so a definition file that omits it,
and every definition an import writes, uses the quintic. An export cannot carry a simpler rule
into OpenVSP, and it does not survive a round trip through a `.vsp3`.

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
    ([OQ-DES-OML2](#open-questions) evidence).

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
these lines, so the corner's turn is forced into a fifth of the angle it has on the rectangle.
That is the ridge of §1.1, and joining corresponding features instead (§3.3) is what removes it.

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
mirror plane without further constraint. The rate of change of curvature is continuous there only
where it is zero at the plane ([oml_loft.md §5.1](../algorithms/oml_loft.md#51-meeting-a-mirror-plane-square)).

### 3.3 Curvature is continuous except where the definition says it steps

Within the cell, curvature across the section steps only where a cross-section's own geometry
steps it (a rounded rectangle's arc meeting its side), and nowhere does the construction add
curvature the definition does not contain: no overshoot of the kind in §1.1. What causes such
overshoot, and what a loft must do to avoid it, is in §3.7.

**The loft joins corresponding features, not equal parameters** ([OQ-DES-OML2](#open-questions),
resolved 2026-11-30). Every pair of neighboring cross-sections is divided into the same sequence
of segments, side to side and corner to corner, and points are joined by arc-length fraction within
each segment, so that a junction on one cross-section lofts to the junction on the next. A circle
is written as the rounded rectangle with corner radius half its width, with its zero-length sides
keeping a share of the parameter, so that it has the corners its neighbor's corners join. OpenVSP's
lengthwise controls are applied along the body, with the meaning §2.4 gives them.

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

**Across a corner, each control follows the quintic smoothstep by default** (decided 2026-12-02,
[OQ-DES-OML11](#open-questions)). With ψ ∈ [0, 1] the fraction of the corner's turn from where
its curvature leaves the first side to where it returns to the second, and $c_a$, $c_b$ the two
sides' values of a control,

$$
c = c_a + (c_b - c_a)\,g(\psi), \qquad g(\psi) = 10\psi^3 - 15\psi^4 + 6\psi^5 .
$$

$g$ has zero first and second derivatives at both ends. So the controls add no crease and no
step in curvature round the section between stations; the only steps are the ones the section's
own geometry makes. The cost is the steepest mid-corner rate of change, 1.875 times a linear
spread's. A corner is the arc of a rounded rectangle, a whole quarter of a circle written as one,
or a spiral-transition corner's arc with both its transitions (§3.6).

**A simpler spread can be chosen per corner.** The definition file (§2.3) may set a corner's rule
to linear, $g = \psi$, or the cubic smoothstep, $g = 3\psi^2 - 2\psi^3$, for all its controls.
These are for corners where a gentler mid-corner rate matters more than smoothness at the corner's
ends, such as a tight corner whose sides differ widely, or a circle's quarter, where the gentler
spread is closer to OpenVSP's. A linear spread creases the surface along the lines its corner's
ends trace between stations; a cubic one steps the surface's curvature round the section there.
Choosing either accepts that at that corner.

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
   (decided 2026-12-01, [OQ-DES-OML10](#open-questions); the conditions are in §3.3).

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

**The transition's shape: the gentlest steepest ramp for its length** (decided 2026-12-02,
[OQ-DES-OML13](#open-questions)). Each transition is one planar cubic with poles $(0,0)$,
$(a,0)$, $(a+b,0)$ and $(a+b,0) + c(\cos\phi, \sin\phi)$ (m), in the frame above. The first three
poles on the side's line give zero curvature where it leaves the side, and

$$
b = \frac{3c^2}{2R\sin\phi}
$$

gives curvature exactly 1/R at its end. Of $a$, $c$ and φ, the path length $L_t$ fixes one; the
other two are chosen to minimize the peak rate of curvature change dκ/ds (m⁻²) along the
transition, subject to its curvature rising monotonically. The whole transition scales with R,
so the result depends only on $L_t/R$: it is computed once per value and tabulated. A corner with
no arc uses the same objective with its turn fixed at Θ/2, its length $L_t$, and its end
curvature free below 1/R.

What one cubic achieves was measured 2026-12-01 at turns φ of 9° to 45°, with shapes optimized
for their setback rather than their length: a peak dκ/ds 1 % to 32 % above a linear ramp's
1/(R L_t) at the same length, the gap rising with the turn. Each of those shapes is feasible for
its own length, so the rule here does at least as well.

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

The arcs are split for OpenVSP into the fewest cubics that meet
[OQ-DES-OML3](#open-questions)'s tolerance, four per 90° until that tolerance is set
([OQ-DES-OML13](#open-questions)).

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
([OQ-DES-OML2](#open-questions) evidence): the speed change and the misaligned tangent the formula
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

**What the exact construction must therefore do.** Three things, each derived in the algorithm
document:

1. **Build arcs exactly, with their speed controlled.** A circular arc is a rational quadratic,
   exact for weights $(1, \cos(\theta/2), 1)$ on a turn $\theta$. Its speed cannot be constant (a
   quarter circle's varies by a factor of 0.854 from end to middle), but its two end speeds can be
   set to match the sides it joins, by a reparameterization that keeps it rational and exact, so
   that every cross-section's speed is continuous at every joint and no blend gets an edge
   ([oml_loft.md §3.1](../algorithms/oml_loft.md#31-a-circular-arc-as-a-rational-quadratic)).
2. **Put corresponding features at equal parameter.** Every cross-section is divided into the same
   sequence of segments, each given the same parameter interval on every cross-section, before
   their degrees and knot vectors are made common. That keeps $\varphi$ small wherever curvature
   changes. A circle becomes the rounded rectangle whose corner radius is half its width, its sides
   of zero length, so that it has the same four corners as the rectangle it lofts into
   ([oml_loft.md §4.1](../algorithms/oml_loft.md#41-common-degree-common-knots-corresponding-features)).
   This is the mathematical form of the decided loft (§3.3); the
   zero-length sides it introduces have zero speed and must be handled as §4.1 there states.
3. **Interpolate control points, not surfaces.** With compatible cross-sections, each control
   point is carried lengthwise by its own Hermite curve, cubic where tangent continuity is required
   and quintic where curvature continuity is, in homogeneous coordinates so that the surface stays
   rational ([oml_loft.md §4.2](../algorithms/oml_loft.md#42-the-surface-through-compatible-cross-sections)).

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
definition's own stations go out with their own values; the added ones are generated. How the
added stations are constructed, counted and placed is [OQ-DES-OML12](#open-questions).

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
without a verdict. The between-stations tolerance must admit whatever loft
[OQ-DES-OML2](#open-questions) chooses, since a loft without OpenVSP's ridge differs from OpenVSP
there by design.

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
| Loft controls | `.vsp3` (`XSec` angle, strength, curvature, slew, continuity per side) | rad, dimensionless | The loft between stations (§3.3, [OQ-DES-OML2](#open-questions)) |
| Mirror planes | The definition file (§2.3); supplied to the import (§4) | unit normal, dimensionless | Planes enforced by construction (§3.2) |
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
| Definition file | `.toml` | UC-OML-5: the designer's encoding of a shape; written fresh by the import, read by the export and the builder, never rewritten |
| Rendered views | `.png` | UC-OML-6: the views of §7.1, one file per view |

---

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-DES-OML12 | How does the export construct, count and place the stations it adds to OpenVSP to hold the equivalence tolerance? | Not blocking |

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

### OQ-DES-OML2 — How the FreeCAD loft honors OpenVSP's loft controls without overshoot — RESOLVED 2026-11-30

**Problem**

OpenVSP lofts between cross-sections under per-station controls (angle, strength, curvature, slew
and continuity order on each of four sides) and joins points of equal curve parameter on
neighboring cross-sections. Where the two are parameterized differently, as with an evenly spread
circle lofted into a rounded rectangle whose corner junctions are packed into a few spans, the
sections between them overshoot in curvature: on the nose, a ridge of radius 0.4 mm at `U` = 1
against a 0.6 mm wall (§1.1). The FreeCAD loft had to describe what OpenVSP's controls describe,
so that the two can be equivalent, without the overshoot, so that the cowl can be offset from it.

**Alternatives**

1. **Reproduce OpenVSP's loft exactly in FreeCAD.** Closest to OpenVSP, but inherits the
   overshoot, which comes from the loft's equal-parameter joining rather than from the
   cross-sections, so it fails §3.3.
2. **Loft by matching geometry, not parameter.** Join corresponding segments (side to side, corner
   to corner) by arc-length fraction within each, and apply OpenVSP's lengthwise controls. Removes
   the cause of the overshoot, but differs from OpenVSP between stations wherever OpenVSP
   overshoots, and needs a rule for cross-sections without corresponding segments.
3. **Make the cross-sections compatible before lofting**, writing a circle as the rounded
   rectangle with corner radius half its width. Expected to remove the overshoot in both tools;
   measured not to in OpenVSP, which parameterizes such a section exactly as the circle.

**Recommendation**

Alternative 2, once the prerequisite measurement showed that alternative 3 leaves OpenVSP's
overshoot unchanged: the overshoot comes from which points the loft joins, so the FreeCAD loft must
join corresponding features.

**Evidence**

*2026-11-30.* The prerequisite measurement. Through OpenVSP's API (3.50.5), the nose was exported
to STEP twice: as committed, and with its two circle cross-sections (60 mm and 85 mm diameter at
`U` = 1) rewritten as rounded rectangles of the same width and height with corner radius half the
width. OpenVSP accepted that radius, the rewritten sections matched the circles to 2.2 µm, and the
stations' loft controls (angle, strength, curvature, slew, continuity) read back unchanged. Each
export was read into FreeCAD, and at 1,912 positions along the nose the curvature round the body
was sampled at 3,001 points on the surface's own cross-section curve. Lengths are in mm at
`U` = 1.

| Distance from the tip | Largest curvature, as committed | With circles as rounded rectangles |
| --- | --- | --- |
| 2 to 6 mm (between the circles) | 0.026 mm⁻¹ | 0.026 mm⁻¹ |
| 8 to 10 mm | 0.82 mm⁻¹ | 0.78 mm⁻¹ |
| 18 to 20 mm | **2.51 mm⁻¹ (radius 0.40 mm)** | **2.46 mm⁻¹ (radius 0.41 mm)** |
| 30 to 35 mm | 1.09 mm⁻¹ | 1.09 mm⁻¹ |
| 45 mm and aft (rounded rectangles) | 0.114 mm⁻¹ | 0.114 mm⁻¹ |

The committed export reproduces the §1.1 ridge, 2.5 mm⁻¹ at `U` = 1. The rewrite lowered it by
2 %. Aft of 45 mm both read 0.114 mm⁻¹ where the true 10 mm corner is 0.100 mm⁻¹, the §1.3
corner error.

Why it did not help: OpenVSP's parameter speed round each section, sampled at 4,001 points and
normalized so that 1 is constant speed, is

| Section | Speed, relative to its mean |
| --- | --- |
| 85 mm circle | 0.978 to 1.054, smoothly varying |
| 85 mm rounded rectangle with corner radius 42.5 mm | 0.994 to 1.012, smoothly varying |
| 100 mm rounded rectangle with 10 mm corners | 1.045 on the sides; 0.82 to 0.84 on each corner, centered at u = 0.125; the change between u = 0.08 and 0.10 |

OpenVSP gives the zero-length sides of a rounded rectangle with corner radius half its width no
share of the parameter, so it parameterizes it as the circle, and the loft joins the same points as
before. The rectangle it lofts into changes speed sharply at its corner junctions, where the
circle's tangent at equal parameter points another way: the conditions under which a blend of the
two has excess curvature ([oml_loft.md §2.1](../algorithms/oml_loft.md#21-a-blend-of-two-curves)).
Data: [oml2_circle_as_rounded_rectangle.csv](../data/oml2_circle_as_rounded_rectangle.csv).

**Decision**

Alternative 2, as recommended. The FreeCAD loft joins corresponding features: every pair of
neighboring cross-sections is divided into the same sequence of segments, side to side and corner
to corner, and points are joined by arc-length fraction within each segment, so that a junction on
one cross-section lofts to the junction on the next. OpenVSP's lengthwise controls are applied
along the body. A circle is given the four corners it needs to match by writing it as the rounded
rectangle with corner radius half its width, with its zero-length sides keeping a share of the
parameter.

**Rationale**

The project owner accepted the recommendation, with the reservation below. Its reasoning, inferred
as the basis: the measurement showed the overshoot comes from which points the loft joins, not from
the cross-sections, and only a loft that chooses those points itself can remove it.

**Caveats**

- **The account of OpenVSP's loft is not verified, and the project owner is not convinced it is
  correct.** What is measured: OpenVSP's exported nose is a tensor-product surface whose
  cross-section curves are iso-parameter curves, so it joins points of equal parameter; it is
  cubic round the body and quintic along it; its rounded rectangle's parameter speed steps at the
  corner junctions; and the ridge sits on that junction's parameter line, vanishing at the
  cross-sections. What is not: how OpenVSP turns its angle, strength, curvature and slew controls
  into the lengthwise curves, which has not been read from its source, and that the mechanism of
  [oml_loft.md §2.1](../algorithms/oml_loft.md#21-a-blend-of-two-curves) accounts for the ridge's
  size, which has not been reproduced. Before the FreeCAD loft is implemented, OpenVSP's loft is to
  be reconstructed from the `.vsp3` definition, compared with OpenVSP's own surface at stations and
  between them, and rendered with curvature combs, so that both the controls' meaning and the
  ridge's cause are confirmed rather than inferred. Applying "OpenVSP's lengthwise controls" in
  the decided loft depends on that reconstruction.
  *Update 2026-12-01:* the controls' meaning is now read from OpenVSP's source and confirmed. The
  equations in §2.4 reproduce OpenVSP's surface between stations to 2 × 10⁻¹² mm on today's nose
  and tail, and they confirm the equal-parameter joining as part of the loft's definition. Still
  open from this caveat:
  - that joining corresponding features removes the ridge, shown by building the same definition
    both ways and comparing the curvature;
  - the renders with curvature combs.
- The FreeCAD surface differs from OpenVSP's between stations wherever OpenVSP overshoots; the
  equivalence check (§6) reports the difference, and its between-stations tolerance must admit it.
- A zero-length side has zero speed, which [oml_loft.md §4.1](../algorithms/oml_loft.md#41-common-degree-common-knots-corresponding-features)
  shows can make an edge in a blend; the share of parameter it keeps must be chosen with that.
- A segment correspondence is needed for every pair of supported cross-section types (§3.1), and
  for `EDIT_CURVE` sections, whose segments are the designer's, it is not yet defined.

**Where it is recorded**

[§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps), the decided loft;
[§3.7](#37-the-mathematics-of-the-loft), its mathematics;
[§2.4](#24-how-openvsp-evaluates-the-definition), OpenVSP's loft equations, which the caveat's
reconstruction confirmed.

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
[OQ-DES-OML2](#open-questions) chooses, since an exact loft that removes OpenVSP's ridge differs
from OpenVSP there by design. The squareness tolerance of §3.4 is set with the same measurement.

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

### OQ-DES-OML11 — How a station's loft controls change across a corner — RESOLVED 2026-12-02

**Problem**

A station's loft controls (angle, slew, strength, curvature) have one value per side. Flat-wrap side
panels require each control to be constant along each straight side, so it must change from one
side's value to the next across the corner between them, and how was not decided. It matters
because the surface's derivative round the section between stations contains the controls' rate of
change: a jump in that rate at a corner's end creases the surface along the line the end traces
between stations, and a jump in its second rate steps the surface's curvature there. A smoother
rule removes both, at the price of a steeper rate mid-corner, which could matter at a tight corner
or on a circle's quarter, where a gentler spread is closer to OpenVSP's.

*Re-posed 2026-12-02: the project owner judged the quintic smoothstep needed, and a choice of
simpler rules possibly useful where there is reason for one. Alternatives 5 and 6, a selectable rule
with the quintic as default, were added, with the cases that could call for a simpler rule.*

**Alternatives**

1. **Linear in the turn.** The lowest rate of change, but it creases the surface at both corner
   ends wherever the sides differ.
2. **Cubic smoothstep.** No crease, a peak rate 1.5 times linear, but a step in curvature round the
   section at the corner ends.
3. **Quintic smoothstep.** Adds no discontinuity up to curvature, at a peak rate 1.875 times
   linear; the same quintic form as the lengthwise curves.
4. **A fixed rule per control.** Each control's smoothness matched to its effect, with no
   measurement yet showing the controls need it.
5. **Quintic by default, the rule selectable per corner.** Linear or cubic available at any corner
   through the definition file, at the cost of one field that a `.vsp3` cannot carry.
6. **Quintic by default, the rule selectable per corner and per control.** The finest control, at
   four fields per corner and with no measurement yet to justify it.

**Recommendation**

Alternative 5: the quintic everywhere by default, since only it adds nothing at the corner ends,
with a simpler rule per corner for the cases that could favor one; alternative 6 to wait for a
measurement.

**Decision**

Alternative 5, as recommended. Across every corner each control follows the quintic smoothstep in
the fraction of the corner's turn, unless the definition file sets linear or cubic for that corner,
which then applies to all its controls. An import from OpenVSP gets the quintic everywhere.

**Rationale**

The project owner judged the quintic smoothstep needed, with the ability to choose a simpler rule
useful where there is reason for one.

**Caveats**

The project owner expects that testing may show the controls need different rules at the same
corner, which would move the design to alternative 6: a rule per corner and per control. Until that
testing, which needs the FreeCAD loft built with corners whose sides differ, as on the tail, it is
not known whether the move is needed. A simpler rule creases the surface (linear) or steps its
curvature (cubic) at that corner's ends, and the choice does not survive a round trip through a
`.vsp3`.

**Where it is recorded**

- The rule, its default and the per-corner choice: [§3.3](#33-curvature-is-continuous-except-where-the-definition-says-it-steps).
- The field and its default in the definition file: [§2.3](#23-the-definition-file).
- The tests: Test Strategy, unit tests.

### OQ-DES-OML12 — How the export constructs the stations it adds to OpenVSP — OPEN

**Problem**

The FreeCAD OML is built from a definition of cross-sections at fuselage stations along the body,
lofted between them. OpenVSP evaluates the same definition differently, in three ways:

- it measures loft angles from the outward direction of an assumed circle rather than the
  section's true normal;
- it splines each loft control round the section from four side values;
- it joins points of equal section parameter rather than corresponding features.

So its surface departs from the FreeCAD OML between stations. It was decided on 2026-12-01 that
the export to OpenVSP adds stations, taken from the FreeCAD OML, until OpenVSP's surface is within
the equivalence tolerance (§6). On 2026-12-02 the project owner directed that the added stations be
placed by a **prescribed spacing**, a rule applied before export, rather than one solved by
measuring OpenVSP's surface and adding stations where it fails. For each added station the export
must still choose:

- **The spacing.** Where in each span the added stations sit, and how many there are.
- **The section type.** OpenVSP's native rounded rectangle, or an edit curve whose arc ends sit at
  the same parameter on every station.
- **The lengthwise derivatives.** Set from the FreeCAD OML's exact derivatives (angle, slew,
  strength and curvature on each side), or left for OpenVSP to solve from continuity.

Measured 2026-12-02 at `U` = 1 on two spans: the nose's 85 mm circle to its 100 mm square, and
the tail's 100 mm square to its 30 × 60 mm rounded rectangle with uniform controls. The tables give
the largest distance from OpenVSP's surface to the FreeCAD target, over 12 sections between each
pair of the export's stations and 128 points round each ([data](../data/oml_export_stations.csv),
measured by
[measure_export.py](../../src/Fuselage/tools/oml_station_study/measure_export.py), which
reproduces every row). With even spacing:

| Stations added per span | 0 | 2 | 4 | 8 | 16 | 32 |
| --- | --- | --- | --- | --- | --- | --- |
| Nose, rounded rectangles, derivatives set | 1.80 mm | 1.37 mm | 0.79 mm | 0.40 mm | 0.21 mm | — |
| Nose, edit curves, derivatives set | 0.22 mm | 1.35 mm | 0.78 mm | 0.40 mm | 0.21 mm | — |
| Tail, rounded rectangles, derivatives set | 0.83 mm | 1.10 mm | 0.70 mm | 0.37 mm | 0.19 mm | 0.10 mm |
| Tail, as above, slew signs reversed | 0.83 mm | — | 1.39 mm | — | 0.37 mm | — |
| Nose, rounded rectangles, derivatives unset | — | 1.09 mm | 3.5 mm | 681 mm | 3 × 10⁷ mm | — |
| Nose, edit curves, derivatives unset | — | 0.65 mm | 3.3 mm | 878 mm | — | — |
| Tail, rounded rectangles, derivatives unset | — | 1.48 mm | 3.5 mm | 75 mm | — | — |

By spacing, rounded rectangles with derivatives set. Cosine spacing crowds the added stations
toward the span's ends; inverse-cosine crowds them toward its middle; mid-span is halfway between
even and inverse-cosine.

| Span, stations added | Even | Cosine | Mid-span | Inverse-cosine |
| --- | --- | --- | --- | --- |
| Nose, 2 | 1.37 mm | 1.28 mm | — | — |
| Nose, 4 | 0.79 mm | 0.99 mm | 0.71 mm | 1.06 mm |
| Nose, 8 | 0.40 mm | 0.62 mm | 0.33 mm | 0.52 mm |
| Nose, 16 | 0.21 mm | 0.32 mm | 0.17 mm | — |
| Tail, 2 | 1.10 mm | 1.04 mm | — | — |
| Tail, 4 | 0.70 mm | 0.85 mm | 0.59 mm | 0.83 mm |
| Tail, 8 | 0.37 mm | 0.56 mm | 0.30 mm | 0.39 mm |
| Tail, 16 | 0.19 mm | 0.30 mm | 0.16 mm | — |

*Corrected 2026-12-02:* earlier versions of these tables projected target points onto OpenVSP's
surface, seeded from the target's parameters, and the projection stopped at farther local feet in
places. The nose with 2 edit-curve stations added was recorded as 3.64 mm and is 1.35 mm, and the
earlier reading of edit curves as erratic was wrong. The other rows with derivatives set moved by up
to 5 %. An earlier correction, on 2026-12-01, found that the tail had been measured on one quarter
of each section only.

On every other span of today's nose, the definition's own stations already agree to within
0.006 mm, so the added stations are needed only where θ or K is nonzero on a non-circular
section, or where a circle meets a rounded rectangle.

What the measurements show:

- **With no stations added, the circle-to-square span's error is how OpenVSP joins the two
  sections.** OpenVSP's circle is evenly parameterized round its section, and its rounded rectangle
  puts each corner arc between t = q + 0.4 and q + 0.6 of each quarter q. Joined at equal t, part
  of the circle is lofted to the square's straight sides rather than its corners, which costs
  1.80 mm. Edit curves with their arc ends at the same t on both stations join by feature. What
  remains is the assumed circle at the circle station: there the 30° angle is applied along a
  direction up to 34° from the reparameterized circle's true normal, which costs 0.22 mm.
  Confirmed two ways. With the circle station's angle and curvature set to zero, so that the
  assumed direction drops out, the edit curves come to 0.0001 mm and the rounded rectangles stay at
  1.70 mm. And a replica of OpenVSP's loft (§2.4) with matched arc ends matched OpenVSP's surface
  to 0.04 mm and predicted the 0.22 mm.
- **Once stations are added, both section types converge to one error, set at the corners.** At the
  definition's own stations a section's corners and sides move outward at the same rate, because
  the lengthwise blending functions' slopes vanish there. At a station added inside the span they
  do not. At a third of the nose span the corner midpoint moves outward at 35 mm per unit of the
  span's parameter against the side's 11 mm, as the circle squares up. OpenVSP carries one value
  per side, splined round the section, and cannot follow the difference. So the error is near zero
  next to the definition's stations and largest mid-span: with 8 added evenly, 0.08 mm in the
  end gaps against 0.38 mm in the middle ones.
- **Derivatives set: the error halves each time the station count doubles.** With even spacing it
  is about 3.3 mm divided by the stations added on the nose span and 3.2 mm on the tail, at the
  highest counts measured. Rounded rectangles and edit curves give the same largest error once
  stations are added, and the edit curves a lower rms at every count. So on a span where a circle
  meets a rounded rectangle, edit curves with none added (0.22 mm) beat any count below about 16.
- **Spacing.** Because the error is largest mid-span, crowding stations toward the ends is wrong.
  Cosine spacing is 5 to 7 % better with 2 added, then worse by 22 to 25 % with 4, 51 to 55 % with
  8 and 54 to 56 % with 16. Mid-span spacing is better than even by 10 % to 16 % with 4 and by 18 %
  with 8 and 16, on both spans; for the same error that is about a fifth fewer stations. Crowding
  all the way to inverse-cosine overshoots and is worse than even. The even profile's mean over
  its peak, 0.69, bounds what a spacing matched to the error could gain at about 30 %.
- **Derivatives unset: OpenVSP's continuity solve diverges** over a run of free stations, by seven
  orders of magnitude at 16 added. §2.4 lists this solve as read but not confirmed; it is now
  confirmed to be unusable for this purpose.
- **Slew is needed** wherever a section's center moves vertically between stations, as on the
  tail, and its sign is confirmed on the right and left sides (§2.4). The reversed signs
  doubled the tail's error, at 4 added and at 16.
- **Building the export through OpenVSP's API is slow at high station counts.** Each station's
  position has to be set and the model updated in turn, since the API clamps a station between its
  neighbors' last-updated positions. That took 78 s at 30 stations and about 2.3 h at 102.
  Evaluating OpenVSP's surface is cheap by comparison: 3,200 points in 0.1 s. Any export written
  through the API this way pays the same cost.

*Re-posed 2026-12-02: the project owner directed a prescribed spacing rather than one solved by
measuring OpenVSP's surface, and asked whether cosine spacing helps. Adaptive placement, the former
alternative 2, was dropped; the alternatives are now prescribed spacings, with the section type an
independent choice and the former edit-curve alternative folded into it. The edit curves' 0.23 mm
with no stations added was explained, and their 3.64 mm with 2 added found to be a measurement
error.*

**Alternatives**

Each is a prescribed spacing of the stations added to a span, with rounded rectangles and every
derivative set unless said otherwise. The count per span follows from the spacing's measured
constant and the equivalence tolerance.

1. **Even spacing.**
   *Benefits.* The simplest rule, and the one measured furthest, to 32 added.
   *Drawbacks.* Puts as many stations next to the definition's stations, where the error is near
   zero, as in the middle of the span. About 33 stations per span for 0.1 mm on today's shapes.
   *Prerequisites.* The equivalence tolerance (§6), and the constant for each span.
2. **Cosine spacing.**
   *Benefits.* A standard rule, and slightly better than even with 2 added.
   *Drawbacks.* Crowds stations where the error is smallest: 51 to 56 % worse than even from 8
   added on.
   *Prerequisites.* As 1.
3. **Mid-span spacing,** halfway between even and inverse-cosine positions.
   *Benefits.* 18 % below even from 8 added on, on both spans, so about 28 stations on the nose
   span and 26 on the tail for 0.1 mm. A fixed rule, computed without the target.
   *Drawbacks.* Its blend is an empirical choice: it was measured against inverse-cosine and even
   on two spans, not derived, and a shape whose error peaks elsewhere could do worse with it.
   *Prerequisites.* As 1.
4. **Spacing from the target's predicted error.** Place stations with density proportional to the
   error the target predicts between them: how far the corners' lengthwise motion departs from what
   one value per side can carry, which the target gives in closed form. Prescribed from the
   target, with no measurement of OpenVSP's surface.
   *Benefits.* Puts stations where each shape needs them, wherever its error peaks, and gives the
   count from the same density. Up to about 30 % below even on today's spans, by the even profile.
   *Drawbacks.* Not yet built or measured. The predicted density is a model of the error, not the
   error, and must be shown to track it on shapes other than these two.
   *Prerequisites.* The density defined from the target, and measured against alternatives 1 and 3.

Independently of the spacing, the section type of the added stations and of the stations they sit
between:

- **Rounded rectangles.** Native OpenVSP sections, editable in its GUI as such.
- **Edit curves with their arc ends at a fixed parameter.** OpenVSP then joins sections by
  feature. Where a circle meets a rounded rectangle this cuts the error with no stations added from
  1.80 mm to 0.22 mm, and gives a lower rms at every count, but the same largest error once
  stations are added. A circle drawn as an edit curve has zero-length sides, which made OpenVSP's
  own local projection crash on it when the station's angle was zero.

Leaving the added stations' derivatives unset is not an alternative: OpenVSP's continuity solve
diverges.

**Recommendation**

Alternative 3, mid-span spacing, now, with alternative 4 worth building and measuring as its
replacement, since it addresses the reason mid-span spacing works rather than approximating it.
Cosine spacing does not help: it crowds stations where the error is already smallest. Use rounded
rectangles for the added stations. Where a circle meets a rounded rectangle, edit curves are the
better export if the equivalence tolerance turns out to be 0.25 mm or looser, since that span then
needs no added stations at all; at a tighter tolerance they gain nothing at the largest error. The
tolerance is [OQ-DES-OML3](#open-questions), which decides that choice and every count.

### OQ-DES-OML13 — The spiral corner's transition shape for a given length, and OpenVSP arc splitting — RESOLVED 2026-12-02

**Problem**

A spiral corner is written as its arc radius R and transition length $L_t$, and every transition
with those values is one curve (OQ-DES-OML7). As one cubic, that curve has two free numbers once its
length is fixed, and a rule had to choose them. The rule also sets the transition's turn φ, and so
the arc's length and the corner turn below which a corner has no arc. The question also carried the
transition's form (one cubic or two) and how finely OpenVSP's arcs are split. Measured with shapes
optimized for their setback, one cubic peaked 1 % to 32 % above a linear ramp of the same length.

**Alternatives**

1. **The gentlest steepest ramp for the length.** Minimize the peak dκ/ds at the given $L_t/R$,
   tabulated once per value. Optimizes the quantity the section type exists for; peak dκ/ds is not
   validated against the flow, and φ is an output.
2. **The least total ramp for the length.** Minimize ∫(dκ/ds)² ds instead. Suits a cumulative flow
   response, at a steeper peak.
3. **The turn written as well.** The designer controls the arc's length, at a third number per
   corner and a two-input table.
4. **Two cubics per transition.** Closer to a linear ramp, at more poles, more free numbers and more
   exported segments.

Independently, OpenVSP's arcs were to be split into the fewest cubics meeting
[OQ-DES-OML3](#open-questions)'s tolerance, or a fixed four per 90°.

**Recommendation**

Alternative 1, one cubic per transition, with arcs split into the fewest cubics that meet
OQ-DES-OML3's tolerance, four per 90° until it is set: it optimizes the quantity the section type
exists for.

**Decision**

Alternative 1: each transition is one cubic whose free numbers minimize its peak dκ/ds at the given
$L_t/R$, subject to monotone curvature, and the arc-less transition takes the same objective at its
fixed turn. The decision named alternative 1 only. The arc splitting, an independent part of the
question, is recorded as recommended: inferred, not stated.

**Rationale**

Inferred: it optimizes directly the quantity the section type exists to control, as the
recommendation argued.

**Caveats**

Peak dκ/ds is a stand-in for what the flow responds to and has not been validated against it;
alternative 2 remains the option if flow analysis favors a cumulative measure. The table of shapes
over $L_t/R$ is not yet computed. The arc splitting, as noted, was inferred.

**Where it is recorded**

- The rule, the cubic's form and the arc-less case: [§3.6](#36-the-spiral-transition-rounded-rectangle),
  under "The transition's shape".
- The arc splitting: §3.6, under "Approximated in OpenVSP".
- The test: Test Strategy, unit tests.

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
| `test_oml_spiral_transition_gentlest_for_length` | Transitions tabulated at several $L_t/R$, and the arc-less case at several turns | Each has path length $L_t$, monotone curvature and the stated end curvature; no nearby shape of the same length has a lower peak dκ/ds |
| `test_oml_spiral_corner_transition_length_constant` | Corners of one R and $L_t$ at turns from 2φ to 150° | Every transition is the same curve, of path length $L_t$; each arc turns Θ − 2φ |
| `test_oml_spiral_corner_without_arc` | A corner of turn below 2φ | No arc; each transition has path length $L_t$, turns Θ/2, rises monotonically and ends below 1/R |
| `test_oml_spiral_corner_setback_matches_formula` | Corners at several turns | The setback measured from the virtual vertex equals T(Θ) of §3.6 |
| `test_oml_spiral_corner_over_setback_refused` | A corner whose T(Θ) exceeds T_max | Refused, naming the corner, its T and T_max |
| `test_oml_spiral_corner_under_min_radius_refused` | A corner written with R below R_min | Refused, naming the corner, R and R_min |
| `test_oml_spiral_corner_export_error_stated` | The same sections exported to OpenVSP | OpenVSP's curve matches FreeCAD's on the sides and transitions to rounding, and on the arcs within the stated curvature error |
| `test_oml_corner_controls_quintic_by_default` | A rounded-rectangle station whose sides' controls differ, with no corner rule written | Each control equals the quintic smoothstep between its sides' values across every corner, and is constant along every side |
| `test_oml_corner_rule_selected_per_corner` | The same station with one corner set to linear and one to cubic | Those corners follow their rule; the others stay quintic |
| `test_oml_corner_rule_defaults_on_import` | A `.vsp3` imported to a definition file | Every corner's rule is the quintic |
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
| [oml_loft.md](../algorithms/oml_loft.md) | The loft's mathematics: equal-parameter joining, the curvature of a blended section, exact arcs, compatible cross-sections, mirror planes (§3.7) |
| [cowl.md §1](cowl.md#1-the-openvsp-shape-representation--where-the-surface-comes-from) | OpenVSP's representation: sections, loft controls, the loft's mathematics |
| [OpenVSP 3.50.5 source](https://github.com/OpenVSP/OpenVSP/tree/OpenVSP_3.50.5), `src/geom_core/XSec.cpp` (`SkinXSec::GetRib`, `XSec::GetTanNormCrv`, `XSec::GetBasis`, `FuseXSec::GetScale`, `SkinXSec::ValidateParms`), `src/geom_core/XSecCurve.cpp` (`XSecCurve::Update`), `src/util/VspCurve.cpp` (`CreateRoundedRectangle`, `ToBinaryCubic`) | How OpenVSP evaluates the definition (§2.4) |
| Code-Eli, commit `709ed73`, bundled in OpenVSP's `Libraries/`: `piecewise_general_skinning_surface_creator.hpp`, `piecewise_general_creator.hpp`, `piecewise_binary_cubic_creator.hpp`, `piecewise_cubic_spline_creator.hpp`, `piecewise.hpp` (`round`) | The skinning, the per-span degree rule, the re-approximation and the periodic splines (§2.4) |
| [cowl.md §2](cowl.md#2-the-oml-transform--exact-algebra) | The OML's placement in the cowl frame, and the unit convention |
| [cowl.md, OQ-DES-CW37](cowl.md#open-questions) | The offset refusals traced to the §1.1 ridge |
| [freecad_migration.md, UC-9](../architecture/freecad_migration.md) | The use case this module serves |
| [`oml_blank.py`](../../src/Fuselage/freecad/oml_blank.py) | The import this module replaces |
| [`oml_export.py`](../../src/Fuselage/tools/oml_export.py) | Today's OpenVSP API driver, which writes the STEP |
| [`modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3) | Today's OpenVSP model |
