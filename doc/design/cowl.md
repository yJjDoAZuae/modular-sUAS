# Cowl — Design

**Status:** Reconstructed from the implementation, 2026-08-07 (IP-FC-7). The cowls had no
design authority; this document creates one by reading
[`cowl_geometry.scad`](../../src/Fuselage/scad/cowl_geometry.scad),
[`derived_cowl_parameters()`](../../src/Fuselage/tools/fuselage_variants.py), and the two
committed parameter files.

**How to read it.** Statements about *what the geometry does* are derived from the code and
are reliable — the transform algebra below was worked out from the source rather than
described from memory. Statements about *why* are marked as inference where they are
inference. Where intent could not be recovered there is an open question rather than a
guess.

**Updated 2026-08-09.** Five of the seven open questions were answered by the designer —
CW1, CW2, CW3, CW4 and CW6 — and the answers are marked as resolutions rather than folded
silently into the text, because four of them are *intent* that no reading of the code could
have recovered. Two of those four inverted a conclusion this document had drawn from the
code alone: `cone_angle` was not a violated printability limit but a deliberately aggressive
one, and the notched rib was not a modeling shortfall but the mechanism that makes spiral
vase printing possible. Where a resolution contradicts an earlier inference, the inference
is left in place with the correction beside it, so the failure mode stays visible.

**Millimeters and meters both appear here, deliberately.** The cowl is the one part of the
system where the existing millimeter-throughout rule meets meter-valued data, and getting
that boundary wrong is silent. Every quantity below is marked.

---

## What a cowl is

A cowl closes one end of the fuselage against the outer mould line. There are two, and they
are the same construction with different parameters:

- The **nose** assembly — a tip (`nose`), a removable **nose plate**, and the **nose cowl**
  that carries the tip back to the cowling bulkhead.
- The **tail** assembly — a single **tail cowl** from the aft OML to the cowling bulkhead.

**Only the cowl of each assembly is the vase-printed part, and the tip and plate exist so that
it can stay one.** A spiral-vase cowl is a single contour per layer, so it cannot cap itself:
closing the nose in the cowl would mean carrying that thin shell round the tip, where the
surface turns over and the wall would have to lean shallower than
`overhang_angle_from_bed`. The tip and the plate are separate printed pieces precisely so the
shell never has to violate the overhang limit to close the shape. **They are therefore not
shelled and not vase-printed**, and DES-12 does not reach them.

**The tail has no such pieces today and may later.** Its aft end is the OML's own closure
(OQ-DES-CW13), so one cowl suffices. A future tail design that needs an end piece to cap off
without an overhang violation would add one on the same footing as the nose's — a cap piece,
outside DES-12, for the same reason.

Unlike every other part in the system, a cowl's outer surface is **not** parametric
geometry. It is a fixed aerodynamic shape authored in OpenVSP, imported, and then cut. All
the parameters do is decide *where to cut it* and *what to hollow out of it*.

That single fact drives everything else in this document, including the two things that are
currently wrong with it.

---

## 1. The OpenVSP shape representation — where the surface comes from

The cowl's outer surface is authored in OpenVSP and lives in
[`cad/modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3).
**That file, not the exported mesh, is the definition of the shape.** Everything in §2
onward operates on a tessellation of it.

### 1.1 What the model actually contains

Read from the committed `.vsp3` (41 MB, of which nearly all is one embedded `MeshGeom` —
the parametric definition is tiny):

| `FuselageGeom` | Stations | `Length` [m] | Section types |
| --- | --- | --- | --- |
| `Nose` | 6 | 0.1 | POINT · CIRCLE · CIRCLE · **RR** · **RR** · POINT |
| `Midbody` | 2 | 0.1 | **RR** · **RR** |
| `Tail` | 4 | 0.1 | POINT · **RR** · **RR** · POINT |
| `FuselageGeom` | 4 | 0.5 | CIRCLE · **RR** · **RR** · **RR** |

**RR** = `ROUNDED_RECTANGLE`. The Vehicle also holds two `MeshGeom` components, `Nose Mesh`
and `Tail Mesh`, which are imported tessellations rather than parametric geometry.

The rounded-rectangle dimensions, in meters:

| Where | `RoundedRect_Width` | `RoundedRect_Height` |
| --- | --- | --- |
| `Nose` stations 3–4, `Midbody` both, `Tail` station 1 | 0.100 | 0.100 |
| `Tail` station 2 — the open aft end | **0.030** | **0.060** |
| `FuselageGeom` station 3 | 0.035 | 0.050 |

**A 0.1 × 0.1 m section is exactly `unit_width` at U = 1.** The OML is square where it meets
the structure, by construction — the rounded rectangle is not an approximation of the
fuselage cross-section, it *is* the fuselage cross-section. `Tail` station 2 is where the
section collapses to 30 × 60 mm on the way to the tail point, which is the open end of the
tail cowl.

> **Reading these out of the XML has a trap that cost two wrong answers.** Each `XSec`
> carries two `<Type>` elements whose values are in **element text**, not in a `Value`
> attribute — `<Type>4</Type>`, not `<Type Value="4"/>` — unlike every Parm in the file. The
> first is the XSec type, the second the XSecCurve shape enum.
>
> Worse, the `XSecCurve`'s `ParmContainer` `<Name>` is a **stale label that does not track
> the active type**: nine `ROUNDED_RECTANGLE` stations are labeled `Ellipse`, and one is
> labeled `Point`. Trusting that name reports the wrong section type on 10 of 16 stations.
> Read `<Type>`; never the label. Better still, read it through the API — see IP-FC-30.

So the whole outer mould line is defined by **four lofted fuselage components with four to
six cross-sections each** — a handful of numbers. The 12 MB and 24 MB STL files in `oml/`
are a *sampling* of that, at a density nobody chose deliberately.

### 1.2 The representation: sections, skinning, loft

An OpenVSP `FuselageGeom` is a **skinned loft**. Its shape is determined by three things:

**(a) A sequence of cross-section curves** $C_i$, each placed at a station along the spine
and each of a declared type. This model uses **POINT**, **CIRCLE** and
**ROUNDED_RECTANGLE**; the available set also includes `ELLIPSE`, `SUPER_ELLIPSE`,
`GENERAL_FUSE`, `FILE_FUSE` and `EDIT_CURVE`. Types per station are in §1.1.

The rounded rectangle is the load-bearing choice. It is what lets the OML meet a square
fuselage *exactly* rather than approximately — at 0.1 × 0.1 m it is `unit_width` at U = 1 —
and it means the cowl's section and the bulkhead's outer profile are the same shape by
construction, not by tolerance. The circles appear only in the nose forebody, where the
section is still round.

**(b) Per-station tangent controls, on each of four sides** (top, bottom, left, right). For
each side the model stores an **angle**, a **strength**, a **curvature** and a **slew**,
each with a `*Set` flag, plus `*LRAngleEq`-style flags tying the left and right halves
together. These are the boundary conditions of the loft, not decoration.

**(c) A continuity order per side**: `ContinuityTop`, `ContinuityBottom` and so on, where `0`,
`1` and `2` request $C^0$, $C^1$ and $C^2$ in the lengthwise parameter, along the body at the
station. OpenVSP copies the top side's value to the others. This was corrected 2026-12-01 from an
earlier reading as $G^0$ to $G^2$ across the section; the source is quoted in
[oml.md §2.4](oml.md#24-how-openvsp-evaluates-the-definition).

The actual values in this model, which are the design:

| Component | Station | Section | Top angle | Top strength | Continuity |
| --- | --- | --- | --- | --- | --- |
| Nose | 0 | POINT | 90° | 1.00 | $C^0$ |
| Nose | 1 | CIRCLE | 90° | 0.75 | $C^2$ |
| Nose | 2 | CIRCLE | 30° | 1.25 | $C^2$ |
| Nose | 3 | ROUNDED_RECTANGLE | 0° | 1.25 | $C^2$ |
| Nose | 4 | ROUNDED_RECTANGLE | 0° | 1.00 | $C^0$ |
| Nose | 5 | POINT | −90° | 1.00 | $C^0$ |
| Tail | 0 | POINT | 90° | 0.75 | $C^0$ |
| Tail | 1 | ROUNDED_RECTANGLE | 90° | 1.50 | $C^0$ |
| Tail | 2 | ROUNDED_RECTANGLE | 0° (top), **−30° (bottom)** | 0.75 / 1.25 | $C^0$ |
| Tail | 3 | POINT | −90° | 0.75 | $C^0$ |

The section types and continuity were corrected 2026-12-01 from OpenVSP 3.50.5's API. The
types had been taken from the XML's stale labels (§1.1). The angles and strengths are the
incoming (L) side's. Station 4 of the nose and stations 1 and 2 of the tail leave at a different
angle from the one they arrive at (−90°, 0° and −90°), and every station also sets a curvature.

Two things are legible from that table. The nose's **90° tangent at the apex** is what makes
it close with a rounded rather than a conical tip, and the $G^2$ run through stations 1–3 is
what keeps the forebody fair. On the tail, **station 2 breaks top/bottom symmetry** — 0° on
top against −30° on the bottom — which is the upsweep, and it is the reason the tail
parameter file is named `tail_high_open`.

### 1.3 The mathematics of the loft

Angle, strength and curvature are Hermite boundary conditions on each lengthwise curve:

- **Angle** sets the direction in which the curve leaves the station.
- **Strength** sets its speed, $S\ell$, against a length scale $\ell$ taken from the shorter
  neighboring span.
- **Curvature** sets its second derivative, $K\ell$, perpendicular to that direction.

Where a span's two ends impose all three, as every station of this model does, the span is a
quintic Hermite curve. The surface is a tensor product, cubic round the body and quintic along
it, $C^2$ where the continuity flags demand it and $C^0$ where they do not.

This section first described the span as a cubic Bézier curve set by angle and strength alone.
The full equations were read from OpenVSP's source and confirmed by reconstruction on 2026-12-01.
They are in [oml.md §2.4](oml.md#24-how-openvsp-evaluates-the-definition), including two steps
that decide the shape:

- the cross-sections are re-approximated before lofting;
- the angles are measured from the radial direction of an assumed circle, not from the section's
  normal.

**One caveat worth stating rather than assuming.** Polynomial Bézier cannot represent a
true ellipse exactly — that needs a *rational* form (NURBS with non-unit weights). If
OpenVSP's `ELLIPSE` section is a non-rational cubic approximation, the sections are
accurate to roughly $10^{-4}$ of radius rather than exact. This does not matter for
printing and does matter if the STEP file is ever used as a datum for inspection. Verify
before relying on it either way.

### 1.4 Why this matters for every downstream use case

- **STEP export is lossless with respect to this model.** Bézier is a special case of
  NURBS, so writing STEP transfers the control net rather than approximating it. The
  36 MB of STL in `oml/` is a lossy sampling of a definition that would serialize in
  kilobytes.
- **The shape is editable.** A different nose is four to six numbers, not a re-mesh. UC-9's
  "generate new nose and tail shapes" is exactly this: drive the station parameters through
  the OpenVSP Python API rather than by hand in the GUI.
- **The sections are the natural place to enforce the airframe's own constraints.** The
  fuselage is square in cross-section; the OML is elliptical. Whether the OML should adopt
  `ROUNDED_RECTANGLE` sections to match is a design question nobody has recorded — see
  [OQ-DES-CW5](#open-questions).

---

## 2. The OML transform — exact algebra

`body_blank_full()` is the whole of the cowl's outer surface. It is four operations, and
OpenSCAD applies them innermost-first:

```scad
rotate([0, pitch_angle, 0])
  scale([s, s, s])
    translate([x₀, 0, 0])
      import(oml_filename);
```

So a mesh vertex **p** in file coordinates lands at

$$\mathbf{p}' = R_y(\theta)\,\big(s\,(\mathbf{p} + \mathbf{t})\big),
\qquad \mathbf{t} = [x_0,\;0,\;0]^{\mathsf T}$$

with

$$s = \frac{U}{\texttt{oml\_scale\_m\_per\_mm}}, \qquad
\theta = 90^\circ - 180^\circ\cdot[\![\texttt{oml\_reversed}]\!]
\;\in\;\{+90^\circ,\,-90^\circ\}$$

$$R_y(\theta) = \begin{bmatrix}\cos\theta & 0 & \sin\theta\\ 0 & 1 & 0\\ -\sin\theta & 0 & \cos\theta\end{bmatrix}
\;\Longrightarrow\;
R_y(90^\circ):\;(x,y,z)\mapsto(z,\,y,\,-x)
\quad
R_y(-90^\circ):\;(x,y,z)\mapsto(-z,\,y,\,x)$$

### 2.1 Three consequences, each of which is a trap

**(a) `oml_scale_m_per_mm` is a divisor, and it encodes a convention rather than a fact.** With
`oml_scale_m_per_mm = 1e-3`, $s = 1000\,U$. This is the only meter→millimeter conversion anywhere in
the OpenSCAD path, and it is written as a division by a small number rather than a
multiplication by 1000 — so it does not look like a unit conversion at the call site.

> **OpenVSP is dimensionless, so "the OML is in meters" is a project decision, not a
> property of the file.** Confirmed 2026-08-08 while implementing IP-FC-4. An OpenVSP model
> holds bare numbers: no unit travels with the geometry, which is why the API offers
> `LEN_UNITLESS` beside the real units and why several unrelated settings containers each
> carry an independent `*LenUnit` parm — every consumer declares its own interpretation.
>
> The convention this project uses is **1 model unit = 1 meter**, and the airframe is what
> fixes it: the OML's rounded-rectangle sections are 0.1 × 0.1 model units and must equal
> `unit_width` = 100 mm at U = 1 (§1.1). `oml_scale_m_per_mm = 1e-3` *is* that convention, written
> as a reciprocal.
>
> **Consequence for the STEP path.** The exporter must write some unit into the file
> header, and it writes `CONVERSION_BASED_UNIT('FOOT')` — verified by reading the exported
> file. That label is an artifact, and it is not adjustable through `CADLenUnit`: setting
> it to `LEN_M` produces a **byte-identical** file. So a consumer reading the STEP
> naïvely gets 0.1 ft = 30.48 mm where the convention means 100 mm, and must apply
>
> $$\texttt{STEP\_IMPORT\_SCALE} = \frac{1000}{304.8} = 3.28084$$
>
> which is stated and applied in
> [`oml_export.py`](../../src/Fuselage/tools/oml_export.py). The number is exact:
> $30.48 \times 3.28084 = 100.0$.
>
> This is the same hazard as everything else in this section, one layer out — geometry
> that loads cleanly, carries valid surfaces, passes every structural check, and is
> silently wrong by a constant factor.

**(b) `oml_offset_x_m` is applied _before_ scaling, so it is in _mesh_ units — meters.** The
tail's `offset_x = -0.25` is **−0.25 m**, i.e. −250 mm at U = 1. It selects which OML
station lands on the model origin. Reading it as millimeters understates it by a factor of
1000, and the result still renders.

**(c) `oml_reversed` is a 180° flip about the transverse axis, not a mirror.** It changes
which end of the imported body points along −z. Because it is a rotation, chirality is
preserved — an asymmetric OML stays correctly handed. A mirror would not.

### 2.2 The model frame

After the transform, **+z is the cowl axis and z = 0 is the tip**, with the body extending
toward −z and meeting the cowling bulkhead at the far end. Every cutting mask in the file
sits at negative z, which is the corroborating evidence.

The axial extent of interest is

$$\texttt{body\_len} = \frac{U\cdot\texttt{oml\_length\_m}}{\texttt{oml\_scale\_m\_per\_mm}} = s\cdot\texttt{oml\_length\_m}\ \ \text{[mm]}$$

— the same scale factor applied to a length expressed in mesh units. `oml_length_m` is
therefore **meters** as well: 0.050 m for the nose (→ 50·U mm), 0.1 m for the tail
(→ 100·U mm).

*Inference:* naming these `oml_length_m` and `oml_offset_x_m` without a unit suffix, in a
codebase whose convention is millimeters, is the single most likely place for a 1000×
error in the FreeCAD port. See [OQ-DES-CW1](#open-questions).

**Fixed 2026-08-09.** The three are now `oml_length_m_m`, `oml_offset_x_m_m` and
`oml_scale_m_per_mm_m_per_mm`, in the SCAD signatures, the `OmlParameters` dataclass and both cowl
JSON files. Verified geometry-identical by `verify_sweep_change.py`.

---

## 3. Axial decomposition

Two half-space intersections split the blank. Both use a square prism of half-width
`unit_width` in x and y — deliberately oversized, so the prism only ever cuts in z:

| Module | Retains | Used by |
| --- | --- | --- |
| `body_blank_full_upper` | $-\texttt{cut\_len} \le z \le 0$ | `nose()` — the tip |
| `body_blank_full_lower` | $-\texttt{body\_len} \le z \le -\texttt{cut\_len}$ | `nose_cowl()`, `tail_cowl()` |

So `cut_len` is the axial length of the tip section, and "upper"/"lower" refer to **z, not
to the aircraft's vertical**. That naming has misled at least one reader — this one — and is
worth renaming at the port.

Lateral masks then reduce the blank by symmetry:

$$\texttt{right\_half\_mask}:\; y \ge 0
\qquad
\texttt{octant\_mask}:\; 0 \le y,\; y \ge x \ \text{(the wedge about the diagonal)}$$

The nose cowl is built from **one octant** and tiled by `octant_to_full()` (8 copies); the
tail cowl from **one half** and tiled by `mirror_y()` (2 copies). The difference is not
stylistic: the tail's buttress pattern is not 8-fold symmetric, so it cannot be built from
an octant.

---

## 4. The buttresses are cutting tools, not ribs

This is the most misread part of the file, and the name is the reason.

```scad
difference() {
    body_blank_half_lower(…);          // the solid blank
    difference() {
        union() { …all buttresses… }   // the cutting set
        union() { pyramid; cube; }     // regions protected from cutting
    }
}
```

A "buttress" is **subtracted**, and it is subtracted from the **outer** surface — it cuts a
groove into the outside of the cowl.

**The rib is produced by the slicer, not by the CAD.** This is the mechanism, and it is the
single most important thing to understand about the cowl:

1. The buttress cuts a channel into the outer surface, so the cowl's cross-section at that
   station is no longer a smooth closed curve — it has a re-entrant notch.
2. The part is printed with **perimeters and zero infill** — and in **spiral vase mode**,
   which is a mode these cowls support and which is to be preserved, that number is one.
   The slicer walks a fixed number of perimeters around whatever contour it is given.
3. Following the notch inward and back out, those perimeters lay down a **double wall
   projecting into the interior** — a structural rib — where a smooth contour would have
   produced a single wall.

So a groove on the outside becomes a stiffener on the inside, for no added CAD complexity
and no support material. **More buttress ⇒ more rib, not less material.** The naming is
right after all; it was my reading of it that was wrong.

**And in vase mode it is the only mechanism available** (OQ-DES-CW6, 2026-08-09). Vase mode
spirals a single continuous contour up the part and admits no interior geometry whatsoever,
so a modeled rib is not merely unnecessary there — it is impossible, and a cowl given one
stops being vase-printable. Notching the exterior is how you get a rib inside a single-wall
print. That reframes everything below: the rib's absence from the CAD is not a shortfall to
be corrected, it is the consequence of a design choice worth keeping.

Two consequences follow, and both matter for the port:

- **The rib does not exist in the CAD model.** It is an emergent property of slicing a
  notched contour with a perimeter count. Any solid-model interior surface (§6.2) must
  reproduce it deliberately, because a naive inward offset of the *outer* surface will
  reproduce the notch but not the double wall that fills it. Its thickness is
  `2·w·n_perimeters + t_cut` (§4.1, OQ-DES-CW3) — **0.85 mm in vase mode** at a 0.4 mm
  extrusion width.
- **That interior surface must not become the printing export** (§6.4). Adding it destroys
  vase-mode printability, so the two representations stay separate.
- **UC-8 structural analysis cannot use the outer surface alone.** The ribs are the
  stiffening structure, and they are invisible to any analysis that meshes the CAD solid as
  drawn.

The inner `difference()` removes a **pyramid ∪ cube** region from the *cutting set*, which
protects a core near the aft end from being grooved — that is the cowling-bulkhead
interface, and it must stay a clean surface.

### 4.1 `buttress_shape` — the cutting profile

Every buttress is a prism: a 2D profile extruded to `buttress_cut_thickness`, centered —
0.1 mm. Until IP-FC-43 this read `2·buttress_thickness` with the parameter at 0.05, which cut
the same 0.1 mm by a route the parameter's name did not state; the factor was folded into the
value on 2026-08-18 and no geometry moved ([OQ-DES-CW8](#open-questions)). The
profile, in a plane whose axes are radius $r$ and axial station $\zeta$:

$$P = \Big\{
(-W,\; z_0),\;
(r_s,\; z_0),\;
(r_s + \rho,\; z_0 + \rho\tan\phi),\;
(r_e + \rho,\; L - z_e - \rho\tan\phi),\;
(r_e,\; L - z_e),\;
(-W,\; L - z_e)
\Big\}$$

where $W = \texttt{unit\_width}$, $L = \texttt{body\_len}$, $z_0 = \texttt{z\_offset}$,
$z_e = \texttt{z\_end}$, $r_s = \texttt{r\_start}$, $r_e = \texttt{r\_end}$,
$\rho = \texttt{r\_inset}$, $\phi = \texttt{cone\_angle}$.

Read structurally, this is a trapezoid spanning $\zeta \in [z_0,\; L - z_e]$ whose outer
boundary runs from $r_s$ to $r_e$, with the two corners **chamfered by $\rho$ radially and
$\rho\tan\phi$ axially**. The inner boundary at $r = -W$ is far outside the part, so the
profile behaves as a half-plane there — the cut always reaches the axis.

The chamfer edges therefore have slope

$$\frac{\mathrm{d}\zeta}{\mathrm{d}r} = \tan\phi
\quad\Longrightarrow\quad
\text{the chamfer makes angle } \phi \text{ with the radial direction.}$$

At $\phi = 35°$ the chamfer face sits 55° from the build axis and **35° above the bed**. With the
build direction known to be axial (§7), that is the whole meaning of `cone_angle` — the overhang
angle measured from the bed — and the value is a deliberately aggressive one that modern printers
hold in PLA, not a violated 45° limit. §7.1 supplied the missing half and settled
[OQ-DES-CW2](#open-questions); this paragraph previously left it open as "either the print
orientation is not along $z$, or these chamfers are not printability relief", which §7.1 answers.

**The purpose of the chamfer follows from that.** It is what takes the cut from full depth back
out to the outer surface at each end of the slot, so the slot ends in a 35° ramp the printer can
bridge rather than in a vertical wall it cannot.

**Confirmed against the built solid.** Read off the real `Top2Safe` tool's own vertices at
`U` = 3.0: reach 150 mm — the outer surface, at zero cut depth — at $\zeta$ = -294.0000, and reach
135 mm — the cut floor — at $\zeta$ = -283.4969. That is $\rho$ = 15.0 mm radially against
$\rho\tan\phi$ = 10.5031 mm axially, giving $\tan\phi$ = 0.70021 and $\phi$ = **35.00°**, matching
the profile algebra above exactly.

![The ramp at the end of Top2Safe, square on the mirror plane](img/cowl_rib_cut/cw24_ramp_detail.png)

*`Top2Safe`'s slot (blue) in the real blank (gray), square on the `y` = 0 mirror plane at the
$\zeta$ = -294 end. $r$ runs across, $\zeta$ up; white is outside the part, and the vertical edge
at the left is the part's own outer surface.*

### 4.2 `cone_angle` appears twice, with reciprocal meanings

The same parameter also sets the plate-relief cone in `nose()`:

```scad
cylinder(h = L_c, r1 = R + L_c/tan(cone_angle), r2 = R, center = false);
```

with $R = \texttt{plate\_diam}/2 + \texttt{plate\_tol}$ and
$L_c = \texttt{cut\_len} - \texttt{plate\_thickness} + \texttt{nose\_flange\_height} + \varepsilon$.
The cone's half-angle measured from the axis is

$$\alpha = \arctan\!\left(\frac{r_1 - r_2}{L_c}\right) = \arctan(\cot\phi) = 90^\circ - \phi$$

So in the buttress profile $\phi$ is measured **from the radial direction**, and in the
plate cone it appears as $\cot\phi$, i.e. measured **from the axis**. Same number, same
name, complementary angles.

**Both are right, and the complementarity is the point** (resolved 2026-08-09,
[OQ-DES-CW2](#open-questions)). The radius lies in the bed plane and
the axis is normal to it, so `35° from the radius` and `90° − 35° = 55° from the axis` are
one face: **35° above the print bed**. `cone_angle` is the overhang angle, and the two call
sites reach the same physical slope from perpendicular references.

### 4.3 Buttress placement

Placement is hard-coded in `tail_cowl_half()`, *not* parametric — the JSON carries a
`top_diag1`/`top_diag2` group whose `angle` and `y_offset` fields are read into the
parameter tree and then never used, because the SCAD uses literals:

| Family | Angles (deg) | Offsets |
| --- | --- | --- |
| side | 5, 12.5, 20 | $x = -0.30\,W,\; 0,\; +0.30\,W$ |
| top | 15, 0 | $y = 0.07\,W$ on the first |
| bottom | 15, 0 | $y = 0.07\,W$ on the first |
| top diagonal | ±30, at two stations | $\Delta\zeta = W\sin 30° $ apart |

The nose cowl uses exactly one side buttress at 0°, cut into the octant before tiling.

That pattern, rendered in place on the real `tail_shell` blank at `U` = 3.0 — each colored volume
is one named tool intersected with the blank, so what is drawn is the material that tool removes:

![The eleven buttress slots rendered in place in the real blank](img/cowl_rib_cut/cw24_where_ribs.png)

**Every literal in that table is either an angle or a fraction of `W = unit_width`**, so the
buttress pattern already scales with the cowl, which is what was intended
([OQ-DES-CW4](#open-questions)). The one deliberate
exception is `buttress.cut_thickness`, which is a slicer tolerance rather than part geometry and
is scale-independent for that reason. What is wrong here is not the scaling — it is that the
numbers live in SCAD rather than in the JSON fields that already exist to hold them.

---

## 5. Parameter schema and the scaling rule

A cowl is defined by a JSON file — [`nose_round_plate.json`](../../src/Fuselage/tools/nose_round_plate.json),
[`tail_high_open.json`](../../src/Fuselage/tools/tail_high_open.json) — named by the
variation table's `parameter_filename` column. `derived_cowl_parameters()` expands it.

**The scaling rule is the thing to know:** every numeric field is a **fraction of
`unit_width`** and is multiplied by it, *except* the names in `NOSE_UNSCALED`:

```python
NOSE_UNSCALED = ("cone_angle", "tolerance", "flange_inset", "thickness",
                 "active", "angle", "filename", "scale_m_per_mm", "length_m",
                 "offset_x_m", "reversed")
```

So three different unit conventions coexist in one JSON file:

| Class | Fields | Units |
| --- | --- | --- |
| Scaled | `cut_len`, `z_offset`, `r_inset`, `r_start`, `r_end`, `z_end`, `z_start`, `depth`, `diameter` | fraction of `unit_width` (dimensionless) |
| Unscaled, angular | `cone_angle`, `angle` | degrees — and `cone_angle` is degrees **from the print bed** (§4.2) |
| Unscaled, absolute | `cut_thickness`, `tolerance`, `flange_inset` | **millimeters** |
| Unscaled, OML | `length_m`, `offset_x_m`, `scale_m_per_mm` | **meters** (§1) — now stated in the names |

`buttress.cut_thickness = 0.1` is therefore 0.1 **mm** — an absolute value that does not
scale with the airframe — while `buttress.r_inset = 0.05` in the same object is 0.05 ×
`unit_width`, which is 5 mm at U = 1. Two small decimals of the same order, two different
meanings, one file. Before IP-FC-43 the two were *literally* the same number, 0.05 against
0.05 in `tail_high_open.json`, which is how close this trap sits to the surface.

*Inference:* the unscaled-absolute group are printer-process quantities and correctly do not
scale, consistent with the greeble tolerance and `longeron_tolerance` elsewhere.

`buttress.cut_thickness` is **the thickness of the cut into the OML**, not a wall — the cut is
what produces the buttress, through slicing. The printed rib is far thicker than the cut,
because the slicer walls both faces of it:

$$t_{\text{rib}} = 2 \cdot w_{\text{extrusion}} \cdot n_{\text{perimeters}}
                 + \frac{t_{\text{cut}}}{\sin\theta}$$

where $\theta$ is the angle between the cut plane and the layer plane. In spiral vase mode, which
is the mode these cowls are printed in, `n_perimeters = 1`, so at the sweep's
`extrusion_width = 0.6` and `cut_thickness = 0.1` a **vertical** cut ($\theta = 90°$) gives
$2(0.6)(1) + 0.1 = $ **1.3 mm**, and the tail's 30° diagonals give $1.2 + 0.1/\sin 30° =$
**1.4 mm**. This is the expectation `check_cowl_interior.py`'s rib-gap check asserts against the
real geometry, and it passes at 1.3000 mm exactly on both cowl kinds.

**The $\sin\theta$ term is not optional.** Writing a flat 1.3 mm into the expectation reports
correct geometry as an error at every inclined buttress, which it did —
[OQ-DES-CW19](#open-questions), resolved 2026-09-04. The $2 w n_p$ term is the slicer walling
*both* faces of the cut, which is why the printed rib is far thicker than the cut that produces
it.

Resolved 2026-08-09, [OQ-DES-CW3](#open-questions) and [OQ-DES-CW6](#open-questions); the
numbers above are stated at the current `cut_thickness` = 0.1 mm, after IP-FC-43 folded the
factor of two into the parameter value.

---

## 6. Shape representation: what is wrong today, and what has to change

### 6.1 The cowl is not a solid model

Every other part in this system is constructed from primitives and is a genuine solid. The
cowl is **an imported triangle mesh, cut by primitives**. Consequences:

- `oml/vsp_nose.stl` is **12 MB**; `oml/vsp_tail.stl` is **24 MB**. 36 MB of committed
  tessellation is the *authoritative definition* of the outer surface.
- Every curved surface on a cowl is faceted at whatever density OpenVSP happened to export.
  The tessellation is frozen in the repository, not a render setting.
- **UC-2, UC-3, UC-4 and UC-7 cannot be satisfied for cowls** while this holds: a mesh has
  no cylindrical face to STEP-export, no surface for an assembly constraint, and no arc for
  a drawing to dimension.

**OpenVSP exports STEP and IGES.** The fix is to import a *surface*, which makes the cowl a
B-rep like everything else — and removes 36 MB from the repository. That is IP-FC-4, it
depends on nothing, and it is on the critical path for four use cases.

> **The surface and the mesh are not the same geometry, and the difference is not negligible
> where it matters.** Measured 2026-08-31. Over the whole nose they agree to 0.005% by
> enclosed volume — but over the *nose cowl's own extent*, the 44 mm slice the cowl is cut
> from, they differ by **0.253%**. The nose cowl built on the surface encloses 371569 mm³
> where the same cowl built on the mesh encloses 372511 mm³. The tail's equivalent figure is
> 0.039%.
>
> The reason the whole-part figure hides it is that the difference reverses along the length:
> a station-by-station comparison puts the two surfaces within 0.14 mm of each other
> everywhere, with the sign changing, so the errors cancel end to end and concentrate in any
> slice taken from one part of the body. The STEP is a NURBS *fit* of the same loft the STL
> tessellates, and 0.14 mm is the fit residual.
>
> **Neither is wrong** — both are exports of the model in §1, which is the definition. What
> matters is that a ported cowl cannot be checked against an OpenSCAD-rendered cowl by
> comparing volumes, because the two are cut from different source geometry and will disagree
> by two to twenty-five times the migration's 0.010% tolerance while both are correct.
> Verified by holding the OML constant: built on the *same* mesh the OpenSCAD path uses, the
> ported nose and tail cowls agree with their references to **−0.0000%** each. That is what
> establishes the port; the volume difference above is a change of input, not an error.

### 6.2 The interior surface: why it is needed, and what it must be

**Status: built.** This section states the requirement and the constraints on it; the interior
surface itself is now constructed by `cowl_interior.cavity()`/`shell_solid()`, and
[cowl_interior_surface.md](cowl_interior_surface.md) is the authoritative description of the
algorithm, its preconditions, its refinement criterion and its verification. `tail_shell` and
`nose_cowl_shell` build and pass the external wall-thickness and rib-gap checks. What follows is
why the surface has to exist and what shape it has to be — not a description of missing work.

**The vase-mode representation is unchanged, and that is deliberate.** The cowl *as printed* is
still a **solid blank with channels cut into it**: it has no modeled wall, and the printed part
gets its interior from the slicer as a zero-infill operation with a perimeter count, which for
spiral vase mode is one. That is sufficient for printing and insufficient for everything else —
an open or solid blob has no meaningful mass, no wall to analyze, and cannot be assembled. The two
representations coexist on purpose; §6.4 is why they cannot be merged.

> **Constraint on everything in this section.** Cowls are printable in **spiral vase mode**,
> and that capability is to be kept ([OQ-DES-CW6](#open-questions)). Vase mode requires one
> closed contour per layer and no interior geometry whatsoever, so a cowl that has been given
> a modeled wall **is no longer vase-mode printable**. The interior surface described below
> therefore serves UC-2, UC-3, UC-4 and UC-8; it must not become what UC-1 exports. See §6.4.
>
> **This is `DES-12` in
> [system_requirements.md](system_requirements.md#4-design-requirements)** as of 2026-08-29 —
> this paragraph is its source, and the requirement restates it rather than deciding anything
> new. It went into the register because **nothing verifies it**: a modeling change that gives
> the cowl a wall destroys the capability, and the part still builds, still exports, and still
> measures correctly. That is [OQ-DES-SR2](system_requirements.md#open-questions).

**The interior must be generated as a per-layer 2D inset, not a 3D shell offset.** Those are
different surfaces, and the difference is not small.

Let the exterior be $S$, and let $C(\zeta) = S \cap \{z = \zeta\}$ be its cross-section at
station $\zeta$. The slicer-equivalent interior is

$$C_{\text{in}}(\zeta) \;=\; \text{erode}\big(C(\zeta),\; n_p \cdot w\big)$$

— a **2-D erosion of each layer's cross-section** by the perimeter count times the extrusion
width — and the interior surface is the union of those eroded contours stacked over
$\zeta$. A 3-D offset instead computes $\{ \mathbf{x} : \mathrm{dist}(\mathbf{x}, S) = t \}$,
measuring **normal** to the surface.

For a surface whose normal makes angle $\alpha$ with the horizontal plane, a horizontal
erosion of $t$ leaves a perpendicular wall of

$$t_\perp = t\cos\alpha$$

so the per-layer inset **thins toward horizontal surfaces**, reaching zero at a horizontal
face.

**That is correct**, because it is what the printer actually produces, and **the cowl never
reaches the degenerate end of it** — the design avoids near-horizontal geometry rather than
accommodating it. The nose closure is split off as its own parts, `nose_nose` and
`nose_plate`, so the body never turns over; the tail is open at both ends; and every internal
relief is cut at `overhang_angle_from_bed`. The shallowest surface the design permits is 55°
from vertical, which still leaves `0.6 × cos 55° = 0.344 mm` of wall — about seven times the
0.05 mm floor. Nor is there a top or bottom skin here for a solid-layer rule to be the
equivalent of: only the perimeters are printed.
[OQ-ARCH-17](../architecture/freecad_migration.md#open-questions) settles this, and the
algorithm carries it as a **precondition it asserts** rather than as a material rule.

**The method is [cowl_interior_surface.md](cowl_interior_surface.md)** (IP-FC-16); this
section states the requirement and the trap.

### 6.3 What the port should preserve

- The **transform algebra of §1** is the interface to the OML and must survive verbatim,
  including the fact that `offset_x_m` precedes the scale -- it is meters in the mesh's
  own frame, which is what the suffix is there to say.
- The **hollowing-by-subtraction** structure of §3 maps cleanly onto `Part::` booleans. It
  does not map onto `PartDesign::` bodies, which is another data point for
  [OQ-ARCH-1](../architecture/freecad_migration.md#open-questions).
- The **protected core** (pyramid ∪ cube) is the bulkhead interface and is load-bearing.
- The **notched blank must remain exportable as it stands** — see §6.4.

### 6.4 Two representations of one cowl, and why they cannot be merged

*Added 2026-08-09, resolving [OQ-DES-CW6](#open-questions).*

A cowl has to be two things at once, and the port cannot collapse them:

| | **Print representation** | **Solid representation** |
| --- | --- | --- |
| What it is | The notched blank exactly as generated today — no wall, no modeled rib | The blank shelled by the §6.2 per-layer inset, with the rib modeled where each notch is |
| Serves | UC-1 | UC-2, UC-3, UC-4, UC-7, UC-8 |
| Wall comes from | The slicer, one contour per layer in vase mode | Geometry |
| The rib | Emerges, as the wall follows the notch in and back out | Present in the geometry, `2·w·n + t_cut / sin θ` thick measured in the layer plane — 1.3 mm at a vertical cut, 1.4 mm at the tail's 30° diagonals ([OQ-DES-CW19](#open-questions)) |

**They cannot be merged, and the direction of the incompatibility is the important part.**
Adding a wall to the print representation destroys vase-mode printability outright: vase mode
spirals a single contour and admits no interior geometry, so the moment the cowl has a
modeled inner surface the mode is unavailable. Meanwhile the print representation is useless
for analysis, because the structure that carries the load is not in it.

So the port produces **both from one parametric source**, and the invariant to hold is:
**the UC-1 export path continues to come from the un-shelled notched blank.** Shelling is a
downstream operation for the other use cases, never a replacement for the blank. A port that
"improves" the cowl by giving it a proper wall and exports that for printing has silently
removed a printing capability, and nothing in the geometry would flag it — the STL would look
better and slice worse.

**This also fixes the direction of the modeling work.** The rib is not something to be
reverse-engineered from a slicer's output as a curiosity; it is the structure, and the notch
is the *mechanism* that produces it under a mode that permits no other mechanism. The notch
is not a workaround for the model's shortcomings. It is a design choice that buys ribs inside
a single-wall print, and it is the reason the interior is worth modeling at all.

**Status: both representations exist as of 2026-09-04** (IP-FC-17). The solid representation is
built by [`cowl_interior.py`](../../src/Fuselage/freecad/cowl_interior.py) and delivered as two
**additional** part kinds, `nose_cowl_shell` and `tail_shell`, beside the unchanged `nose_cowl`
and `tail`. The invariant above is held by construction rather than by care: the shelled kinds
are separate parts, the print kinds' output is unchanged, and the shelled kinds are FreeCAD-only
— asking for one on the OpenSCAD backend raises rather than quietly rendering the blank. Two
things the table above have turned out to be more specific in the built version. The rib is **not
modeled** as a feature: eroding the notched section reproduces it, which the acceptance tests
measure rather than assume — so that row reads *"present in the geometry"* rather than
*"constructed separately"*. And its thickness carries the cut angle, `2·w·n + t_cut / sin θ`
([OQ-DES-CW19](#open-questions)): 1.3 mm at every vertical cut and 1.4 mm at the tail's 30°
diagonals, because the cut is a fixed thickness normal to its own plane while the perimeters are
measured parallel to the build plate. And the wall
is a **horizontal** inset, not a normal offset, which is what makes the rib come out at that
thickness at all. At `U` = 1 the nose wall measures 9714.2617 mm³ and the tail 23685.2264 mm³,
each one valid solid. What is not yet established — the construction alternative that was never
compared, the cost of the dilation, and verification at any `U` but 1 — is
[cowl_interior_surface.md §10](cowl_interior_surface.md), as IP-FC-115, IP-FC-116 and IP-FC-117.

**Standing construction discipline** (design authority:
[cowl_interior_surface.md §4.5](cowl_interior_surface.md#45-closing-the-solid); decided by
[OQ-DES-CW20](#open-questions)): every operation that builds either representation — masking,
the interior surface fit, the notch cuts, the wall — runs on the un-mirrored symmetry cell only
(the octant for the nose, the half for the tail); no full-part intermediate is ever constructed;
mirroring happens exactly once, as the final operation, on the finished result; and the same
functions do this for both parts, differing only in cell shape and mirror count. This is not
optional hardening — a full-part intermediate constructed before the end was tried twice and
measured to reintroduce the defect it was meant to prevent, since it is a fresh boolean
operation OCC's kernel is free to get wrong independent of whether its inputs were symmetric.

---

## 7. Print orientation

**Confirmed 2026-08-07 (IP-FC-3).** The modeled frame is the print frame — the STLs the
sweep writes are already oriented for the bed, with no rotation applied between model and
slicer. System-wide, model `+z` is the build direction and corresponds to the **aircraft
body `x` axis**.

For the cowl family the **`z` sign is the whole story**, because none of these parts is
symmetric:

| Part | What goes on the bed (`z = 0`) |
| --- | --- |
| **Nose cowl** | The **large end** — the cowling-bulkhead end |
| **Tail cowl** | The **large end**, likewise — which is *forward* on the aircraft, so the tail cowl is built along the opposite body direction from the nose cowl |
| **`nose`** (the tip section) | Its **large end** down |
| **Nose plate** | **Flipped** — its flat side, which faces *forward* in body orientation, goes down |

**Every cowl prints large-end-down, tapering upward.** That is the orientation in which the
outer surface leans inward as it rises, so the OML is self-supporting over its whole length
— no support material inside a cosmetic aerodynamic surface, which is the point.

**The nose and tail cowls therefore print in opposite body directions.** Both put their
cowling-bulkhead face on the bed; on the nose that face is aft, on the tail it is forward.
This is the physical counterpart of `oml_reversed` in §2: the same 180° flip, appearing
once in the CAD transform and once on the print bed.

**The nose plate is the exception that proves the rule** — it is flipped relative to its
assembled orientation, so its forward-facing flat side is down. It is the one part in the
family whose print orientation is not its body orientation.

### 7.1 What this settles, and what it does not

**Settles:** the layer normal is the cowl axis, for every part in the family. An orthotropic
model (UC-8 tier 3) treats a cowl as weakest across planes normal to its axis — which is the
direction the cowl is loaded when the airframe is in tension, and the direction the buttress
ribs of §4 do nothing to help, since they stiffen the section rather than the joint.

**Settled [OQ-DES-CW2](#open-questions) — this section supplied the
missing half.** With the build direction known to be axial, the buttress chamfer's overhang is
computable rather than speculative. The chamfer runs `dζ/dr = tan φ`, so at `φ = 35°` its face
sits 55° from the build axis and **35° above the bed** — and that is the whole meaning of
`cone_angle`: the overhang angle, measured from the bed. The nose plate's cone reaches the
same 35° by the complementary spelling. What looked like an inconsistency was one face
described against two perpendicular references, and what looked like a violated 45° limit was
a deliberately aggressive value that modern printers hold comfortably in PLA.

---

## 8. Building the tail cowl across `U`

Recorded while deciding [OQ-DES-CW17](#open-questions).

**Measured 2026-09-01 on FreeCAD 1.1.3, the tail is correct only at `U` = 1.** Everything
feeding the cut scales exactly: `Half` tracks `U`³ to four decimals, and the cutter's volume
tracks `U`² to four figures — 10464.28, 16353.48 and 23551.93 at `U` = 1, 1.25 and 1.5, which
is what fixed-thickness plates must do. It is the cut itself that degrades.

**This must be measured tessellated, not with `Shape.Volume`** (OQ-DES-CW12). The slots remove
231 mm³ from a 297 243 mm³ half — 0.078% — while `Shape.Volume` overstates that half by 5.5%,
so the raw-volume version of this test reports the removal as 5923.93 and is measuring its own
error. A first version of this question carried those raw figures and read the damage as
"+16.7% at `U` = 1.1"; **they are withdrawn**, and the tessellated measure shows the failure is
far larger than they suggested.

| `U` | faces | valid | half (tess) | cut (tess) | removed | should be | over |
|---|---|---|---|---|---|---|---|
| 1.0 | 39 | yes | 297242.57 | 297011.11 | 231.46 | 231.46 | — |
| 1.1 | 38 | yes | 395630.09 | 310740.07 | **84890.02** | 280.07 | **303×** |
| 1.25 | 68 | **no** | 580552.73 | 574666.06 | 5886.66 | 361.66 | 16× |
| 1.3 | 69 | **no** | 653042.97 | 648758.29 | 4284.68 | 391.17 | 11× |
| 1.5 | 68 | **no** | 1003196.03 | 993190.66 | 10005.37 | 520.79 | 19× |
| 1.6 | 7 | yes | — | — | cut volume **−11.05** | | |
| 1.75 | — | — | — | — | **empty** | | |
| 2.0 | — | — | — | — | **empty** | | |
| 3.0 | 7 | yes | — | — | cut volume **−339.51** | | |

`Half` tessellates to exactly `U`³ at every row (580552.73 is 297242.57 × 1.25³), so the input
is right and the cut is what fails. It removes between 11 and 303 times too much material at
every `U` above 1, is invalid from 1.25 to 1.5, and returns nothing or a negative volume above
that. The part is not slightly wrong above `U` = 1; it is destroyed at the first step above it.

**It is also not repeatable.** The same computation at `U` = 1.25 reported `valid = True` in one
run and `valid = False` in another, the only difference being which values of `U` the document
had been recomputed through first. Whatever the cause, the result depends on history.

**The failures are silent.** At `U` = 1.6 and 3.0 the result is a negative-volume solid that
`Shape.isValid()` accepts, which is the worst possible behavior inside a sweep. A fresh build
fails identically to editing the sheet (`U` = 2.0 empty by either route, `U` = 1.25 agreeing to
three decimals), so this is not a recompute-order defect and the sweep is affected exactly as
the interactive path is. Fusing only the crossing group and cutting the rest singly gives
byte-identical results at every `U`, so it is not a construction-order defect either.

**The controlling quantity is the slot width relative to the body**, not `U` as such. Holding
`U` at 1 and thinning the slot instead reproduces the same collapse: at 0.1 mm the part is
correct; at 0.08 mm it returns a 40-face solid of 59.11 mm³ where 308 777 is right; at 0.05,
0.04 and 0.0125 mm it returns nothing. The ratios agree across both knobs — 0.08 mm at `U` = 1
and 0.1 mm at `U` = 1.25 are both slot/body = 0.0008 and both wrong; 0.05 mm at `U` = 1 and
0.1 mm at `U` = 1.75 are both about 0.0005 and both empty. The cliff sits near 0.0006–0.0008
and **the design sits at 0.001**, so the working configuration is only 25–40% clear of it, with
failure in both directions: a thinner slot or a larger body.

**The OpenSCAD path builds both cowls correctly at `U` = 4.0** (confirmed against the
pre-migration sweep output, 2026-09-01). The design is buildable at every scale in the swept
range; it is this port that is not. CGAL meshes have no curve-intersection tolerance, so none
of what follows arises there.

**One fault is confirmed to be in this port's construction, and it is not sufficient.** The
blank is built by *scaling* an imported NURBS solid, and `Shape.scale()` multiplies the recorded
tolerance along with the coordinates — so the body is stamped 3.3e-07 at `U` = 1 rising to
1.3e-06 at `U` = 4, while the cutter that has to meet it stays at 1.5e-07 at every scale. That
is bookkeeping, not geometry: scaling a NURBS surface moves its control points exactly.
Resetting it with `fixTolerance(1e-07)` measurably helps — `U` = 2.0 goes from **empty** to a
38-face valid solid, and `U` = 1.5 from 68 faces invalid to 40 faces valid — but the removal
stays an order of magnitude too high at every `U` above 1, and `U` = 4.0 is still empty. So it
is a real defect and not the root cause.

**It also shows the `U` = 1 configuration is not robust.** Resetting that tolerance, which
cannot change the geometry, changes the material removed at `U` = 1 from 231.46 to 457.66 mm³.
The one configuration that agrees with OpenSCAD is sitting on a knife edge rather than
comfortably correct, which is the more troubling result of the two.

**One construction explanation has been tested and ruled out.** The cutting tools extend well
past the body — at `U` = 2 a slab is 0.1 mm thick and 268 mm long, an aspect ratio of 2676:1 —
which costs nothing in CSG and is not free in a B-rep. Trimming every tool to the body's
bounding box, at 2% and at 20% padding, changes nothing: `U` = 1.25 and 1.5 still give 68 faces
and `U` = 2.0 is still empty. Whatever is wrong, it is not the tools' reach.

This is a property of the B-rep port, not of the design. The OpenSCAD path meshes with CGAL and
has no curve-intersection tolerance, so it builds the whole swept range. The nose cowl is
unaffected — 10 faces on its cut and 64 on the part at every `U` from 0.5 to 3.0, always valid,
with removal per `U`² holding to ±1.3%.

**A real finding that turned out *not* to be the cause: the blank is not a legal boolean
argument.** It is recorded here because it is true, because it cost a day to establish, and
because the experiment that disproved it as the cause is below and is worth keeping. OCC's own
argument analyser says so directly. `Shape.check(True)` runs `BOPAlgo_ArgumentAnalyzer`, which
asks whether a shape is fit to be handed to a boolean, and on every OML-derived shape it
raises:

```
BOP check found the following errors:
Error in Edge: BOPAlgo GeomAbs_C0
Error in Face: BOPAlgo GeomAbs_C0
```

`BOPAlgo_GeomAbs_C0` is the status OCC reports when an argument contains C0 geometry. Its
boolean algorithm requires arguments to be at least C1. Every shape on the OML side fails the
check and every cutting tool passes it:

| shape | `check(True)` at `U` = 1 | at `U` = 2 |
|---|---|---|
| `Blank`, `Lower`, `Half` | C0 errors | C0 errors |
| `Core`, `Cutter`, `Safe` | clean | clean |

**The blank has never been a legal argument, at any scale** — the condition is present at
`U` = 1 too, where the part comes out right.

**And legality is not what matters.** Two experiments settle it, and they point the same way.
First, the C0 condition can be removed *exactly*: reparameterizing the V knot intervals so the
Bézier segments join at matching parametric speed makes the surface genuinely C1 (measured
below), after which the interior multiplicity drops from 3 to 2 at **all 45 joints** and
`check(True)` returns **CLEAN** on a 9-face blank. The cut still fails — `U` = 4 returns a
removal of **−3573.933 mm³**. Second, and conversely, splitting each face into three-knot-span
pieces gives a 129-face blank that OCC flags with **256 C0 errors**, and it produces the correct
part to +0.0036%. A legal blank that fails and an illegal blank that succeeds, in the same
harness: **subdivision is what the cut needs; continuity is neither sufficient nor necessary.**

**Continuity is not irrelevant, though — it buys margin**, and an earlier version of this
section overstated the case by saying it was not what the cut needs at all. Measured in one
harness with controls, the C1 conversion moves the subdivision cliff by a factor of two:

| blank | `k` | faces | removed | vs correct |
|---|---|---|---|---|
| C1 | 23 | 17 | −2438.945 | −0.500 |
| C1 | 12 | 33 | 4498.708 | 0.922 |
| **C1** | **6** | **65** | **4874.110** | **0.999** |
| plain | 6 | 65 | −46674.487 | −9.569 |
| C1 | 3 | 129 | 4873.375 | 0.999 |
| plain | 3 | 129 | 4877.857 | 1.000 |

Plain, the cliff sits between `k` = 3 and 6; converted, between 6 and 12. So both contribute to
conditioning, and the cheapest way to sit well clear of the edge is to do both.

The depth required is sharp and was measured at `U` = 4 by splitting at every `k`-th knot:

| `k` | faces | `check(True)` | removed | vs correct | whole part vs OpenSCAD |
|---|---|---|---|---|---|
| 46 | 9 | 16 C0 | 3979478.761 | 815× | −20.86% |
| 23 | 17 | 32 C0 | 2315319.183 | 474× | −12.14% |
| 12 | 33 | 64 C0 | −40644.893 | −8.3× | +0.2475% |
| 6 | 65 | 128 C0 | −46674.487 | −9.6× | +0.1506% |
| **3** | **129** | **256 C0** | **4877.857** | **1.000** | **+0.0036%** |
| 1 | 369 | — | 4879.645 | 1.000 | +0.0034% |

Three knot spans per face is enough and six is not, with nothing in between: the failure at
`k` = 6 is not a near miss but a negative-volume result. Going finer than `k` = 3 buys nothing.

**The exact C1 conversion, for the record**, since it is a usable technique even though it does
not solve this. The joints are G1 but not C1 — tangent directions agree to 0.000029° while the
parametric speeds do not — and the speed ratio at each V joint is **u-independent to 3.5e-07**,
with the ratios exact powers of two (0.125, 0.25, 0.5, 1, 2, 4; OpenVSP subdivides its domain
dyadically). So propagating `Δv[i+1] = Δv[i] · r[i]` along the chain makes it C1 with **no
control point moved**: measured deviation **2.9e-14 mm**, knot-interval dynamic range 512×.
Multiplicity then reduces 3 → 2 at all 45 joints at a further 3.1e-10 mm. Multiplicity 2 at
degree 3 is exactly C1, so the ten corner curvature breaks survive — unlike every refit. A
corroboration worth keeping: before reparameterization `removeVKnot` succeeded at exactly 6 of
45 joints, which are exactly the 6 whose speed ratio was already 1.0.

**Where the C0 comes from.** The blank is imported from `vsp_tail.step`, and OpenVSP's internal
surface representation *is* a grid of Bézier patches. Its STEP writer joins them into one NURBS
by setting the interior knot multiplicity equal to the degree, which is C0 by definition. Each
of the blank's eight B-spline faces is degree 5 × 3 with **45 interior V knots at multiplicity
3** — 360 C0 seams on the blank. The V direction is circumferential; U is axial and is a single
quintic span.

**The surface is not creased, only written that way.** Measured across all 45 interior knots of
face 0, the worst normal break is **0.000029°**. The multiplicity permits a crease; the control
points line up and there is none. This matters because it is what makes the condition fixable
without touching the geometry — and it is also why the condition went unnoticed: nothing about
the surface looks wrong.

**Boolean fuzz is not the cause and does not help.** `Part.Shape.cut()` takes an explicit fuzz.
Scanned at the failing scales:

| fuzz | `U` = 1 | `U` = 1.5 | `U` = 2 |
|---|---|---|---|
| 0 | 39 faces, valid, 231.46 removed | 68 faces, invalid, 10004.97 | empty |
| 1e-07 | 39 faces, valid, 231.46 | 68 faces, invalid, 10004.97 | empty |
| 1e-06 | 68 faces, invalid, 1267.15 | 68 faces, invalid, 10004.97 | empty |
| 1e-04 | 69 faces, invalid, 64649.90 | 74 faces, invalid, 214667.23 | empty |

At `U` = 1.5 it is already wrong with **zero** fuzz, and there is nothing below zero. Setting
the `BooleanFuzzy` preference to 0 changes nothing either, and for a second reason: this port
builds through `Part.Shape` rather than document objects, and that path does not read the
preference. The `U` = 1 row does show how narrow the working margin is — the part is correct
only while the fuzz stays at or below 1e-07 mm, which is OCC's own `Precision::Confusion`.

**Refitting the surface is ruled out by the airframe, not by the kernel.** The obvious repair is
to re-approximate the faces at C1 or better. It cannot be used: the fuselage section is a
rounded rectangle, whose straight runs meet the corner arcs tangentially, so the section is C1
but emphatically **not C2** — curvature jumps from 0 to 1/r at every corner tangency, and the
bulkhead mates to that profile. Measured on face 0, **10 of the 45 interior knots carry real
curvature discontinuities**, up to a 99.3% jump (κ = 0.0687 → 9.4528 at knot 15, a corner radius
of 0.106 mm — the same order as the 0.1 mm cut itself). A C1 smoothing approximation was tried
and flattened all ten: curvature breaks over 5% went from 10 to 0, the maximum jump from 99.3%
to 0.1%, deviation reached 4.2e-03 mm against a 1e-04 mm budget, and the result would not sew
into a closed solid. Any free re-parameterization smooths the corners, because the fit has no
reason to keep knots where the curvature breaks are.

**Splitting at the C0 seams changes no geometry and removes the scale dependence.** A B-rep is
entitled to tangent discontinuities *between* faces; the C0 seams are only illegal because they
sit inside a face. Splitting each face along its 45 C0 knot lines gives 46 strips per face, each
a single Bézier patch and so C∞ internally, at 369 faces for the blank. A first spike gives:

| `U` | solids | valid | removed | per `U`² from `U` = 1 |
|---|---|---|---|---|
| 1.0 | 1 | yes | 213.05 | 1.00 |
| 1.5 | 1 | yes | 685.35 | 1.43 |
| 2.0 | 1 | yes | 1218.36 | 1.43 |
| 4.0 | 1 | yes | 4873.08 | 1.43 |

Against 19× at `U` = 1.5 and nothing at all at 2.0 and 4.0, every scale now returns one valid
solid and the error is **constant** rather than growing — which is what scale-invariance looks
like.

**The split is geometrically exact and its costs are now measured** (2026-09-01). Tessellated,
the split blank is 16833.772147 mm³ against the original's 16833.911873 — a difference of
**−8.3e-04%**, eight parts per million. An earlier note here reported a 6.35% volume loss and
withdrew the split on it; that figure came from `Shape.Volume`, which reports 17975.091439 for
the same blank against the true 16833.911873, a 6.8% overstatement matching the +6.79% already
recorded for this shape. **It is withdrawn.** Sewing is not the cost either: `Part.Shell`,
`sewShape` and `makeSolid` together take 1.0 s for 369 faces. The 24-minute stall that first
made the split look unaffordable was `Shape.check(True)` — `BOPAlgo_ArgumentAnalyzer` scaling
badly with face count — and not the construction. What the split does cost is recompute: about
75 s per `U` against about 12 s for the whole document build with the 9-face blank, roughly 6×.

**The C0 condition is one of two defects, and the second is the fuse.** With the split blank the
error localises completely: cutting with each of the six disjoint `Safe` solids alone, five of
them scale as `U`² to **0.07%** (213.290 mm³ at `U` = 1 against 3410.144 at `U` = 4, where
213.290 × 16 = 3412.64). All of the remaining error sits in the sixth, which is the fused group
of six overlapping tools — `Top1`, `Top2` and the four diagonals — and it is not a tool defect:
cut individually, all six behave, and their removals sum to 91.320 mm³ at `U` = 1 and 1486.304
at `U` = 4.

| tool | `U` = 1 | `U` = 4 | per `U`² | factor |
|---|---|---|---|---|
| `Top1Slab` | 44.345 | 709.818 | 709.526 | 1.000 |
| `Top2Slab` | 22.875 | 365.962 | 365.998 | 1.000 |
| `Diag11Slab` | 7.686 | 138.407 | 122.978 | 1.125 |
| `Diag12Slab` | 6.999 | 111.864 | 111.992 | 0.999 |
| `Diag21Slab` | 3.459 | 54.814 | 55.346 | 0.990 |
| `Diag22Slab` | 5.956 | 105.439 | 95.296 | 1.106 |

**Fused, that group removes −0.252 mm³ at `U` = 1 and 1461.713 at `U` = 4.** At `U` = 4 that is
98.3% of the sum of the singles, which is what modest overlap should give; at `U` = 1 it is
zero. The fuse does not fail at large `U` — **it fails at `U` = 1**, which is the reverse of what
every earlier note here assumed, and it is why the `U` = 1 configuration looked like a knife
edge: the part that agreed with OpenSCAD was agreeing while silently omitting a cut.

**All three fixed, the tail is correct across the whole swept range.** Measured 2026-09-01, and
this is the shipping configuration: the blank converted to C1 (alternative 3), subdivided at
every third knot into 129 faces (alternative 6), and the eleven tools cut individually
(alternative 7), with the whole mirrored part measured against the pre-migration OpenSCAD sweep.

| `U` | recompute | removed | per `U`² | whole part | OpenSCAD reference | difference |
|---|---|---|---|---|---|---|
| 0.5 | 10.2 s | 76.106 | 1.0000 | 74158.400 | 74155.416 | **+0.0040%** |
| 1.0 | 10.4 s | 304.517 | 1.0003 | 593874.323 | 593851.961 | **+0.0038%** |
| 1.5 | 11.0 s | 685.318 | 1.0005 | 2005006.818 | 2004935.411 | **+0.0036%** |
| 2.0 | 12.3 s | 1218.285 | 1.0005 | 4753419.174 | 4753250.616 | **+0.0035%** |
| 3.0 | 12.1 s | 2741.312 | 1.0005 | 16045530.354 | 16044964.051 | **+0.0035%** |
| 4.0 | 11.5 s | 4873.375 | 1.0005 | 38037098.226 | 38035749.164 | **+0.0035%** |

One valid solid at every scale, **154 faces at every scale** — the topology is stable, not just
the volume — and the difference is **flat across an 8× range in `U` and 512× in volume**. It is
the mesh-OML against surface-OML difference (§6.1) and carries no scale term at all. Removal
tracks `U`² to **0.05%**.

**And it is not expensive.** Recompute runs 10.2 to 12.3 s against about 12 s for the original
9-face blank — no penalty at all, and slightly faster than the same subdivision without the C1
conversion (12.2–15.6 s), which is the reverse of what a heavier blank would suggest. The
conversion itself is a one-time 0.5 s at import. An earlier note here costed this fix at 6× on
recompute; that came from splitting to 369 faces, which the `k` table above shows is 2.9× more
subdivision than the cut needs. **It is withdrawn.**

**The nose runs the same conditioning, and it improves there too.** Both cowls import through
`oml_blank.surface()`, so whatever conditions one conditions the other; two cowls conditioned by
two different mechanisms would be the same trap `nose_cowl()` already avoids for its booleans.
The nose blank is not shaped like the tail's, and exercises a case the tail never does: its
faces 0–3 carry interior **U** multiplicities of 5 at degree 5, so it is C0 in *both* parametric
directions where the tail is C0 only in V. The conditioning handles both — 8 faces in, 96 out,
180 multiplicity reductions, deviation 9.5e-10 mm, 0.2 s — and the speed-ratio precondition
holds in both directions (spread 2.7e-11 in U, 5.7e-08 in V, against a 1e-04 tolerance).

The nose was never broken, but it was **drifting**, which had not been measured before:

| `U` | unconditioned | conditioned |
|---|---|---|
| 0.5 | +0.0110% | +0.0136% |
| 1.0 | +0.0111% | +0.0136% |
| 2.0 | **−0.0046%** | +0.0134% |
| 4.0 | **−0.0156%** | +0.0134% |

Unconditioned it moves 0.027% across the swept range and crosses zero, which is a scale term,
small but real. Conditioned it is flat, one valid solid and 88 faces at every scale, at 1.3 s
per recompute. This supersedes the note above that the nose "is unaffected": it does not fail,
and it was not clean either.

Neither fix alone suffices: without subdivision the cut fails at scale whatever the blank's
continuity, and without unfusing, `U` = 1 silently loses 91.491 mm³ — the fused tree removes
213.044 where 304.564 is right.

## 9. Restoring the cowl documents in stock FreeCAD

Recorded while deciding [OQ-DES-CW16](#open-questions).

A FreeCAD document is made of *document objects* — a `Part::Cut`, a `PartDesign::Pocket` — and
those are what make a saved file editable: change a number and the objects recompute. FreeCAD
also exposes the same operations directly on geometry, as `Part.Shape` methods, which are not
document objects and do not recompute on their own.

**Measured 2026-09-01 on FreeCAD 1.1.1, the two do not agree, and the document objects are the
ones that are wrong.** With byte-identical inputs — the same half-body, the same cutter:

| route | faces | valid | `Shape.Volume` | tessellated volume |
|---|---|---|---|---|
| `Part.Shape.cut` (not a document object) | 39 | yes | 308777.93 | 297004.19 |
| `Part::Cut` (document object) | 69 | no | 310563.18 | 232547.58 |
| `PartDesign::Boolean` | 69 | no | — | — |
| `PartDesign::Pocket`, slots cut in sequence | — | no | — | — |

The document result is not the right solid with a pedantic flag on it. It loses 68 mm³ of
material that the correct result has, it carries six invalid faces including one whose
boundary does not close, and it tessellates 22% smaller — so it would print wrong, not merely
report oddly. All three document routes give the same wrong answer because in FreeCAD 1.1 they
share one `TopoShape` layer, which emits `TopoShapeExpansion.cpp: hasher mismatch` throughout.
The same layer inflates tolerances generally: two plain 10 mm boxes fused by `Part::MultiFuse`
come out at 1.3e-05 where `Shape.fuse` gives 1.5e-07.

**What the document layer is doing is reproducible from the geometry API.** `Part.Shape.cut`
takes an optional fuzzy tolerance, and sweeping it reproduces the document's answer:

| fuzzy | faces | valid | volume |
|---|---|---|---|
| 0, 1e-09, 1e-07 | 39 | yes | 308777.93 |
| 1e-06 | 68 | yes | 310343.13 |
| 1e-05 | 68 | yes | 310367.26 |
| *the document* | 69 | no | 310563.18 |

So the document booleans behave as though a fuzzy value of about 1e-06 or larger were applied,
where the correct answer needs 1e-07 or tighter. **Nothing exposed changes it**, each of these
measured 2026-09-01 and each leaving the result at 69 faces and invalid: tightening both
operands with `fixTolerance` to 1e-07 and 1e-08 (the operands are already 3.8e-07 and 1.5e-07);
`Document.UseHasher = False`; clearing `_ElementMapVersion`, which the object rewrites;
`Refine`; a cutter cleaned to 1.5e-07. On 1.1.1 the boolean features' entire property list is
`Base`, `Tool`, `Refine`, `Placement`; on 1.1.3 `Part::Cut`'s list is unchanged and only
PartDesign gained a `FuzzyTolerance`. An earlier version of this paragraph also said there was
no fuzzy or tolerance preference anywhere in the parameter tree. **That was wrong** — there is
one, `Mod/Part/Boolean/BooleanFuzzy`, and setting it to 0 resolves this outright. See *What
1.1.3 changed* below, which carries the correction and the measurements.

**Rearranging the model does not avoid it either**, all measured: eleven separate cuts, the six
connected groups, a single `Part::Compound` tool, chained pairwise `Part::Fuse`, diagonals first
or last, the crossing pair pre-fused into one tool, `PartDesign::Pocket` per slot,
`PartDesign::Boolean` with the whole cutter, re-expressing the cut as an intersection with the
cutter's complement, and building the model 10× and 100× oversize so the 0.1 mm feature sits
further above OCC's absolute 1e-07 confusion. Cutting the full body before masking rather than
after — which is free set algebra, `(blank ∩ mask) − cutter` being `(blank − cutter) ∩ mask` —
returns an *empty* solid. The geometry API gets the right answer in every one of these
arrangements, including plain sequential cuts.

**What 1.1.3 changed, and what it did not.** Everything above was measured on FreeCAD 1.1.1.
FreeCAD 1.1.3 (rev 20260725) adds a `FuzzyTolerance` property to `PartDesign::Boolean`, and it
does exactly what it says — but it reaches one of the cowl's operations and not the other two.
All of the following measured 2026-09-01 on 1.1.3, against the same tail half and cutter.

*The cut is fixed.* With one clean tool and `FuzzyTolerance = 0`, `PartDesign::Boolean`
reproduces the reference solid with **zero** symmetric difference:

| route | faces | valid | `Shape.Volume` | symmetric difference |
|---|---|---|---|---|
| `Part.Shape.cut` (the reference) | 39 | yes | 308777.9299 | — |
| `Part::Cut` | 69 | no | 310563.1768 | 6.84e+01 |
| `PartDesign::Boolean`, `FuzzyTolerance = −1` (auto) | 69 | no | 310563.1768 | 6.84e+01 |
| `PartDesign::Boolean`, `FuzzyTolerance = 0` | 39 | yes | 308777.9299 | **0** |

`FuzzyTolerance` is an ordinary stored property, so it survives a save. Values of 1e-12, 1e-09
and 1e-07 give the same exact result; `Part::Cut` still has no such property.

*The fuse and the intersection are not.* A cowl is not one cut. The tail fuses its eleven
tools into a cutter, and both cowls intersect the blank with masks. Both come out wrong:

* **Fuse.** `PartDesign::Boolean` of type `Fuse` returns a *compound* rather than a union, at
  every fuzzy value tried (−1, 0, 1e-09, 1e-08, 1e-07, 1e-06). Fusing `Top1` with `Diag11`,
  which overlap by about 1.1 mm³, returned two solids totaling 2015.7495 — exactly the sum of
  the two inputs, with none of the overlap removed. Over the six overlapping tools it gives
  6065.3155 where the correct union is 6061.7611.
* **Common.** The nose's first mask intersection — a box against the NURBS blank — comes back
  with 5 faces where the reference has many, +4067.96 mm³, and a tolerance of 19.7 mm. Carried
  through, a fully stock nose ends as 4 solids with a symmetric difference of 1.84e+05. Retested
  with the *global* fuzz off as well (below), it is worse, not better: it returns an **empty
  shape** for the tail's lower mask, which covers the whole blank and should be a no-op.

Both of those were first measured with the global fuzz still at its default, relying on the
per-feature property alone; they were re-measured at `BooleanFuzzy = 0` and are unchanged for
`Fuse` (still a two-solid compound, +3.554461 mm³) and worse for `Common`. So these are real
defects in those operations, not fuzz.

**`PartDesign::Pocket` does work, and an earlier note here saying otherwise was wrong.** The
1.1.1 table above records it as going invalid at the second diagonal. Re-rigged properly on
1.1.3 — eleven pockets, each the buttress sketch carried on the slab's placement, `Midplane`
with `Length = buttress_cut_thickness`, `FuzzyTolerance = 0` — **all eleven succeed and every
one is a single valid solid.** It is still not the right part: the chain ends at 66 faces and
+561.60 mm³ against the reference's 39, because a pocket subtracts one profile at a time and
subtracting the crossing tools in sequence is not the same as subtracting their union. That is
the same 0.18% error the geometry API gives for sequential cuts, and it is 18× the project's
0.010% tolerance. The obstacle is the missing union, not PartDesign's ability to cut.

*Why no arrangement of stock `Part::` objects can supply the clean tool the cut needs.* The
tolerance a stock boolean records is proportional to the size of its operands — measured at
**7.0e-07 per mm of bounding-box diagonal**, from two independent cases: the six overlapping
tools (diagonal 170.3 mm) record 1.20e-04, and all eleven (diagonal 371.2 mm) record 2.63e-04.
The cut's requirement, by contrast, is *absolute*: 1.5e-07 gives the exact answer and 1.0e-06
already gives 68 faces and +1565 mm³, with nothing working in between. A stock-built tool is
therefore clean enough only if it fits inside a box about **0.2 mm** across, which no part does.

The geometry is not what is wrong. `Part::MultiFuse` followed by `Part::Cut` reproduces the
reference cutter to **±0.000000 mm³**. Forcing that stock cutter's tolerance down with
`fixTolerance` restores a 39-face valid result; forcing the clean cutter's tolerance *up* to
the stock value reproduces the 69-face invalid one. The recorded tolerance is the entire
defect — and nothing stock re-records it: `Part::Refine`, `Part::Mirroring` applied twice about
the same plane, and `Draft::Clone` at scale 1 each return the identical shape at the identical
2.63e-04.

**But the fuzz is a preference, and turning it off fixes everything.** This corrects an earlier
claim in this document, which said no such preference existed. It does. From PR #17119's own
diff, the value is read once at startup in `AppPart.cpp`

    hGrp = ...GetGroup("Mod/Part/Boolean");
    Part::FuzzyHelper::setBooleanFuzzy(hGrp->GetFloat("BooleanFuzzy", 10.0));

and applied in `FCBRepAlgoAPIHelper::setAutoFuzzy()` as

    op->SetFuzzyValue(getBooleanFuzzy() * sqrt(bounds.SquareExtent()) * Precision::Confusion());

`sqrt(SquareExtent)` is the bounding-box diagonal, so at the default of **10.0** the applied
fuzz is 1.0e-06 per mm of diagonal — which is the measured 7.0e-07 per mm of *recorded*
tolerance above, and explains it exactly. Two things had hidden it: the earlier search looked
only for 7-bit ASCII in the binaries, where a Windows build may hold the string otherwise; and
the value is read **once at module load**, so setting the parameter from a running session —
which is how it was first tested — cannot change anything.

Set `BooleanFuzzy = 0` before FreeCAD starts and the stock objects become correct. Measured
2026-09-01 on 1.1.3, against the same reference:

| | recorded tolerance | result |
|---|---|---|
| `Part::MultiFuse`, default fuzz | 2.63e-04 | — |
| `Part::MultiFuse`, `BooleanFuzzy = 0` | **2.12e-07** | geometry unchanged, ±0.000000 mm³ |
| `Part::Cut`, default fuzz | — | 69 faces, invalid |
| `Part::Cut`, `BooleanFuzzy = 0` | — | **39 faces, valid, symmetric difference 0** |

Carried through the whole part, with every boolean a stock `Part::MultiCommon`, `Part::MultiFuse`,
`Part::Cut` and `Part::Mirroring`, and nothing scripted in the chain:

    tail  stock solids=1 faces=74  valid=True  | scripted faces=74  | symmetric difference 0
    nose  stock solids=1 faces=64  valid=True  | scripted faces=64  | symmetric difference 0

So the three things that could not previously hold at once — correct geometry, a document that
re-solves in stock FreeCAD, and nothing of this project's installed — **all hold**, at the cost
of one preference set on each machine that opens the file. That is alternative 6.

**Stale, checked 2026-09-21: those face counts no longer describe the current construction,
and this comparison needs re-measuring before alternative 6 is acted on.** `74 faces tail, 64
nose` was measured against the OML blank as it stood on 2026-09-01 — nine raw faces per
surface. [OQ-DES-CW17](#open-questions), resolved 2026-09-09, landed
`oml_blank.condition()` afterward, reparameterizing and subdividing that same blank into 129
faces (measured directly, `condition()`'s own report: `faces_in=9, faces_out=129`) as part of
fixing the tail's off-`U`=1 correctness. Building the current `tail_cowl()`/`nose_cowl()` at
the reference configuration today gives **306 faces (tail), 88 faces (nose)** — both valid,
single-solid, matching this session's own direct measurement — not 74 and 64. The `Part.Shape`
vs. stock-object comparison this alternative rests on was never re-run against that
now-standard 129-face input; it still describes construction from before the fix that made the
tail correct off `U` = 1. Whether stock objects plus `BooleanFuzzy = 0` still reproduce the
current construction exactly is unverified, not simply a stale number to correct in place —
the file count more than quadrupling on the tail is exactly the kind of change that a boolean
kernel's tolerance handling can be sensitive to, so this needs a fresh measurement against
today's blank, not an inference from one taken against yesterday's.

*Further arrangements ruled out on 1.1.3*, adding to the list above: cutting by the eleven
tools separately rather than by their union (69 faces, +1496 mm³, tolerance 0.266); cutting by
a `BooleanFragments` decomposition of the overlapping group into 32 disjoint pieces, which is
itself exact and clean (±0.000000 mm³ at tolerance 2.12e-07, via FreeCAD's own `BOPTools`
scripted features, which take an explicit tolerance) but gives 52 faces and +1149 mm³ when cut
with; and cutting slot by slot in sequence (70 faces, invalid). One of these does not merely
return the wrong solid — `PartDesign::Boolean` handed all eleven tools at the stock tolerance
of 1.4e-04 ran for 24 minutes and then died of `Not enough memory available`, the same
pathology as the 4.4 GB build recorded in IP-FC-12. A tool at stock tolerance is not a
degraded input to these operations; it is one they cannot complete.

*One thing worth keeping from this.* Only **one** fuse in the tail is load-bearing. The eleven
tools form six disjoint solids, and only one group of six actually overlaps — `Top1`, `Top2`
and the four diagonals. Cutting by that group's union and then by the five remaining slabs
separately reproduces the reference exactly. So the scripted surface could in principle shrink
from seven nodes to one. It is not worth doing on its own: a single blocked module import
stops a document restoring just as completely as seven do, so it buys no deployment and costs
a construction the two cowls would no longer share.

The port therefore builds the cowls through a small scripted document object (`_ShapeBoolean`
in `cowl_tree.py`) that performs the operation with `Part.Shape` and stores the result. It is a
real document object — it links its operands, recomputes when the spreadsheet changes, and is
saved and reloaded — and with it both cowls come out geometrically identical to the reference
implementation, exactly zero difference in both directions.

**The cost is deployment.** FreeCAD 1.1 refuses to restore a scripted object whose defining
module is not FreeCAD's own or an installed addon:

    PropertyPythonObject::Restore: blocked import of module 'cowl_tree' during document
    restore. Only modules from FreeCAD or installed addons are permitted.

There is no preference anywhere in FreeCAD's parameter tree that grants trust; the decision is
made purely from where the module sits on disk. So opening `tail_U1.FCStd` on a machine that
has only FreeCAD gives a document that *displays the correct part* — the geometry is saved, and
the spreadsheet, sketches, extrusions, wedge and datum placements all restore — but the seven
boolean nodes come back inert, so changing a parameter rebuilds nothing. The document is
correct and readable; it is not re-solvable.

This affects nobody in the project's own toolchain: the sweep and `build_part.py` import
`cowl_tree` before opening anything, so they rebuild normally. It affects a person handed a
`.FCStd`.

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-DES-CW27 | A shape's triangulation is cached, so a repeated convergence run converges on nothing. | Blocking IP-GB-23 |
| OQ-DES-CW28 | The fit converges to five times looser than the tolerance the wall must meet. | Blocking IP-WTM-39 |
| OQ-DES-CW29 | Two wall-thickness measures now disagree about whether a nose cowl complies; which one gates? | Blocking IP-WTM-42, IP-WTM-52 |
| OQ-DES-CW30 | The cavity's shell is open at one edge and every validity check passes it. | Blocking IP-WTM-43 |
| OQ-DES-CW31 | The fit's axial seed is a fixed count, and it is why a large nose cowl fails its wall tolerance. | Blocking IP-WTM-46 |
| OQ-DES-CW33 | Every measure the gate has is in-plane, and the wall is inclined to the layer plane. | Blocking IP-WTM-48, IP-WTM-52 |
| OQ-DES-CW35 | Should the interior-surface construction carry a test-only seam at all? | Blocking IP-FC-156 |
| OQ-DES-CW38 | A tail wall's volume moves while every operand the instrument can see is identical. | Not blocking |
| OQ-DES-CW43 | Should the interior refit stop using its samples as its control points, so the observation count and the fit's freedom are set separately? | Not blocking |
| OQ-DES-CW44 | How should the cowls take an OML fused from a body and its copies (and, if adopted, from several segments), which is symmetric about each copy's plane but crosses it along a crease? | Not blocking |

### OQ-DES-CW1 — Unit suffixes on the OML fields — RESOLVED 2026-08-09

**Problem**

The cowl geometry imports an outer-mould-line mesh produced by OpenVSP. Three
parameters control that import: `oml_scale_m_per_mm`, `oml_length_m` and `oml_offset_x_m`. All three are
expressed in **meters**, while every other length in the OpenSCAD generator is in
**millimeters**, and none of the three carries a unit suffix.

Two of them are actively misleading. `oml_scale_m_per_mm = 1e-3` is used as a *divisor* —
`scale = U/oml_scale_m_per_mm` — so it multiplies by 1000 while looking like it divides. And
`oml_offset_x_m` is applied *before* the scale, so the tail's `-0.25` means −0.25 m (−250 mm
at U = 1), not −0.25 mm; reading it as millimeters understates it a thousandfold, and the
part still renders.

The project guideline is to encode units in a name when they are not obvious from context.
Here the context points the wrong way. This affects anyone editing a cowl parameter file
and, more seriously, the FreeCAD port (IP-FC-12), which will read these values and
reproduce whatever convention it infers.

**Alternatives**

1. **Rename with unit suffixes** — `oml_scale_m_per_mm_m_per_unit`, `oml_length_m_m`,
   `oml_offset_x_m_m`. Benefit: the trap disappears at the point of reading. Drawback: touches the
   SCAD modules, both cowl JSON files, and `derived_cowl_parameters()`.
2. **Rename only on the Python side, leave the SCAD and JSON alone.** Benefit: the surviving layer
   is correct. Drawback: the JSON files — which a human edits — keep the misleading names, and they
   are the most likely place for the error.
3. **Leave the names, document the convention here, and fix it at the port.** Benefit: no churn in
   retiring code. Drawback: the port is exactly when the misreading is most costly, and documentation
   is a weaker guard than a name.

**Recommendation**

**Alternative 1.** This is the same argument that justified renaming `nozzle_diameter` to
`extrusion_width` in IP-GEO-24 and it applies more strongly here, because the failure mode is a
factor of 1000 rather than 20 %. The "do not rename retiring code" rule exists to avoid churn for
cosmetic gain; a name that states the wrong unit is not cosmetic.

**Decision**

**RESOLVED 2026-08-09 — alternative 1, done.**

| Was | Now | Why the suffix reads that way |
| --- | --- | --- |
| `oml_length` | `oml_length_m` | Meters, in a codebase whose every other length is millimeters |
| `oml_offset_x` | `oml_offset_x_m` | Meters, and applied *before* the scale, so it is meters in the mesh's own frame — the tail's −0.25 is −250 mm at U = 1 |
| `oml_scale` | `oml_scale_m_per_mm` | A **divisor**: `scale = U/oml_scale_m_per_mm`. At 1e-3 it multiplies by 1000 while the bare name suggests it divides. The suffix names the ratio in the order the division takes it |

Renamed in all four places the value passes through: the SCAD module signatures
(`cowl_geometry.scad`, `nose_cowl.scad`, `tail_cowl.scad`), the `OmlParameters` dataclass,
and — because `derived_cowl_parameters()` copies OML fields by `fields()`, so the dataclass
field names *are* the schema — the JSON keys in both cowl parameter files.

**Rationale**

**`_m_per_mm` rather than the `_m_per_unit` originally proposed.** "Unit" is the most
overloaded word in this project — `U`, `unit_width`, `unit_length` — and spending it here on
"model unit" would have planted a fresh ambiguity in the middle of a rename whose whole
purpose was removing one. `_m_per_mm` names both ends of the ratio and borrows nothing.

**Verified geometry-identical**, which was the stated requirement. This change alters SCAD
module signatures, so the generated `.scad` text necessarily differs and `scad_snapshot.py`
would report DIFF by construction — the case `verify_sweep_change.py` exists for. It re-ran
the real sweeps and compared the resulting solids: nose cowl, tail, and non-cowl parts as
controls, all identical.

**Caveats**

None.

**Where it is recorded**

The table under the decision lists each renamed field.

### OQ-DES-CW2 — What `cone_angle` measures — RESOLVED 2026-08-09

**Problem**

**Problem.** `cone_angle` is a single parameter, set to 35° in both committed cowl files, used at
two places that measure it against **different axes**.

**Alternatives**

1. **Measure a rendered part and infer the intent.** Benefit: cheap. Drawback: tells you what the
   code does, not what was intended — if the two differ, you still have a decision.
2. **Split into two parameters** — a `buttress_chamfer_angle` and a `plate_cone_angle` — each
   documented against a stated axis. Benefit: removes the ambiguity permanently. Drawback: two numbers
   to keep in step if they *are* meant to be equal.
3. **Keep one parameter, define its axis once, and correct whichever call site disagrees.**
   Benefit: one number. Drawback: changes geometry at one of the two sites, so it is not
   behavior-preserving and needs a print to confirm the change is an improvement.

**Recommendation**

**Alternative 1 first — this question cannot be answered from the code alone.** Measure the
as-built chamfer against the bed and establish whether the upper buttress chamfer is
self-supporting in practice. If it is, the parameter is being used correctly at both sites and only
the documentation is missing; if it is not, prefer alternative 3.

**Decision**

**`cone_angle` is the overhang angle for printing, measured from the print bed. Both call
sites are correct, and the apparent inconsistency was an artifact of how this document posed
the question.**

**Rationale**

The two expressions are complementary because they are written against **perpendicular
reference directions**, and the physical face they produce is the same. Working each through
to the bed plane:

| Call site | As written | Face relative to the axis | **Face relative to the bed** |
| --- | --- | --- | --- |
| `buttress_shape()` | `dζ/dr = tan φ` — angle φ from the *radius* | 55° | **35°** |
| `nose()` | `r₁ = r₂ + L/tan φ` — half-angle `90° − φ` from the *axis* | 55° | **35°** |

The radius lies in the bed plane and the axis is normal to it (the part prints axially, large
end down, §7), so "35° from the radius" and "55° from the axis" are two spellings of one
face. `tan 35° = 0.700`, and a cone whose radius grows by `L/0.700 = 1.428·L` over height `L`
stands at `atan(1.428) = 55°` from the axis — 35° above the bed. The parameter is used
against its natural sense at both sites; only the documentation was missing.

**Why 35° and not 45°.** The 45° figure this document measured against is a rule of thumb,
and a conservative one: modern printers do considerably better than 45° in PLA, and 35° from
the bed is readily achievable. It is an aggressive value chosen deliberately, not a value
that drifted past a limit. The earlier reading — "a 55°-from-vertical face, steeper than the
usual 45° self-supporting limit, so something must be wrong" — inverted the conclusion: 55°
from vertical *is* the achievable direction, and the design is spending the margin the rule
of thumb leaves on the table. **Other materials may not hold 35°**, which makes this a
material-dependent process limit rather than a shape parameter.

**Caveats**

**Consequences for the port.**

- **Do not split it.** Alternative 2 of the original question is wrong: the two sites are one
  quantity, and forcing them apart would let them drift out of step for no reason. Nothing
  needs correcting under alternative 3 either — there is no disagreeing call site.
- **The name states a shape and hides a constraint.** `cone_angle` describes what the geometry
  looks like at one of the two sites and nothing at all at the other; what it *is* is a
  minimum printable angle. `overhang_angle_from_bed` names both the quantity and the reference
  the ambiguity turned on — and the reference is exactly what OQ-DES-CW1 argues belongs in the
  name. Note that it is a **floor, not a target**: shallower fails, steeper is free.
- **It is a printer setting, not a cowl setting.** It is already in `NOSE_UNSCALED` and does
  not scale, correctly — but it sits in the cowl JSON, where it reads as a property of the
  shape. Being material-dependent, it belongs in `PrinterSettings` with `extrusion_width`,
  `layer_height` and the `n_perimeters` that OQ-DES-CW6 needs (IP-FC-42): the four together
  are the process, and a cowl designed for one material should not have to be re-authored for
  another. Recorded as IP-FC-28.
- **It is the only printability constraint expressed anywhere in this project's geometry**,
  but that does not make it a single project-wide number. Every other self-supporting
  decision — the greeble chamfers, the bulkhead flange chamfer, the corner's snap groove
  cones — is a literal angle chosen to be printable, with nothing recording that printability
  is what set it. The tempting fix is to derive them all from one value; it is the wrong fix,
  because **the achievable angle depends on what is overhanging**:

  | What varies | Why it changes the achievable angle |
  | --- | --- |
  | Span | A 2 mm chamfer sags negligibly at an angle that would ruin a 40 mm one. Droop accumulates over the unsupported run, not per layer |
  | Surface type | A cone is self-supporting in a way a flat ceiling is not — each layer is a closed loop laid on the one below, with no free end |
  | Function | A cosmetic face tolerates droop; a mating surface — the plate relief, the snap groove — does not, and wants margin the cowl's exterior does not need |
  | Cooling and orientation | The same face on the same printer behaves differently depending on what is around it |

  So the process value is a **baseline**, and individual features are entitled to be more
  conservative where the span is long or the surface mates, or more aggressive where the span
  is short. What is worth capturing is not one angle but the *fact* that a given chamfer is
  set by printability and against which reference — so that changing material prompts a
  review of each rather than a silent global substitution. Whether the baseline should
  additionally carry per-feature overrides, and on what rule, is left open here; the cowl
  needs one value and this question is about the cowl.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW3 — Is `buttress.thickness` a wall or a cut clearance? — RESOLVED 2026-08-09

**Problem**

**Problem.** `buttress.thickness` is `0.05` in both cowl parameter files. It is in `NOSE_UNSCALED`,
so it is **not** multiplied by `unit_width` — it is an absolute 0.05 mm at every airframe size.

**Alternatives**

1. **Rename to reflect that it is a cut dimension** — `buttress_cut_width` or similar. Benefit: the
   name states what the value does. Drawback: touches the JSON schema and the SCAD signatures.
2. **Leave it, and document the meaning here.** Benefit: zero churn. Drawback: the misleading name
   survives into the port.
3. **Reconsider whether it should scale.** If it is a kerf it is process-driven and correctly
   unscaled. Benefit: settles the scaling question at the same time. Drawback: changes geometry at
   every size but U = 1 if the answer is "should scale".

**Recommendation**

**Establish which it is, then alternative 1.** The evidence strongly favors "cut clearance" — 0.05
mm is unprintable as a wall, and it is applied to a subtracted prism — but that inference has not
been confirmed by whoever chose the value. If it is a clearance, the unscaled treatment is already
correct and only the name needs fixing.

**Decision**

**Neither, and the question was posed on a false dichotomy.** `buttress.thickness` is the
thickness of **the cut into the OML that produces the buttress through slicing**. It is not
a clearance around some other feature, and it is not the rib's thickness — it is the notch
whose walls, once the slicer has laid perimeters down both faces of it, *are* the rib.

The thickness of the buttress measured on the interior of the cowl is therefore

$$t_{\text{rib}} = 2 \cdot w_{\text{extrusion}} \cdot n_{\text{perimeters}} + t_{\text{cut}}$$

These cowls print in **spiral vase mode** ([OQ-DES-CW6](#open-questions)), so `n_perimeters`
is **1**: a 0.05 mm parameter yields a **0.85 mm** rib at `extrusion_width = 0.4`, 1.25 mm at
the sweep's 0.6. The value looked implausible because it was being read as the whole rib when
it is the smallest of the three terms that make it — and because a single-wall print was not
in view, which is the case where a 0.85 mm rib is a substantial fraction of the structure.

**What the name should be.** `thickness` is defensible now that its referent is known, but it
reads as the rib's thickness at every call site, and a reader sizing a rib would take it and
be wrong by a factor of thirty. `buttress_cut_thickness` states which of the two thicknesses
it is. That is a rename across the JSON schema, `ButtressSet` and eight SCAD signatures, so
it is deferred to the port rather than done twice — recorded as IP-FC-29.

**Rationale**

**This settles the scaling question too, and the current treatment is right.**
`buttress.thickness` **is a slicer tolerance, not a part geometry parameter**, and a slicer
tolerance has no business tracking the airframe — so it does not scale, and `thickness`
belongs in `NOSE_UNSCALED` exactly where it is. Alternative 3 of the original question is
answered: it should not scale. The consequence follows and is intended
([OQ-DES-CW4](#open-questions)): the buttress *pattern* — angles, offsets, extents — scales
with the cowl, while the rib's thickness does not, because the first is design and the second
is process.

**Caveats**

**One discrepancy to settle, flagged rather than fixed.** Every call site extrudes the cutting
prism as

```openscad
linear_extrude(height=2*buttress_thickness, center=true, ...)
```

so the cut actually taken out of the blank is **0.1 mm, twice the parameter**, and the rib
built on it is `2·w·n + 2·t`. Under the definition above the factor of two is either a
half-thickness-per-side convention that the parameter name does not state, or an error. It
is not resolvable by measurement — the two readings differ by 0.05 mm of rib thickness,
whatever the extrusion width — so it is a question of intent for whoever set the value.
*Split out as its own question and settled 2026-08-18 — see [OQ-DES-CW8](#open-questions).
The doubling is kept and folded into the value: the parameter becomes
`buttress_cut_thickness = 0.1` and the `2*` comes out of the four extrudes, so the cut stays
0.1 mm and no geometry moves. `t` in the rib formula is therefore the stored number, and the
printed parts remain reproducible from the files.*

**The perimeter count is not a parameter anywhere in this project.** `PrinterSettings` carries
`extrusion_width` and `layer_height` and nothing else; `n_perimeters` lives only in the slicer
profile, which is not in the repository. The formula above therefore cannot be evaluated by
the generator as it stands. That matters directly to OQ-DES-CW6 — a nominal rib cannot be
modeled without it — and it is the same class of gap as the OML/`.vsp3` link that OQ-DES-CW7
closed: a value the geometry depends on, held outside the system that depends on it.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW4 — Should buttress placement become parametric? — RESOLVED 2026-08-09

**Problem**

`tail_cowl_half()` hard-codes every buttress angle and offset as a literal:
side buttresses at 5°, 12.5° and 20°, top and bottom at 15° and 0°, diagonals at ±30°, with
offsets written as fractions of `unit_width` inline.

Meanwhile the cowl JSON carries `angle`, `y_offset`, `z_start` and `depth` fields for each
buttress group, `derived_cowl_parameters()` faithfully scales them into the parameter tree,
and the geometry **ignores all of them for placement**. This is the same defect class as
OQ-DES-B6 and OQ-DES-C3: a parameter threaded through the whole pipeline and discarded at
the point of use.

The practical consequence is that a new cowl shape cannot be given a different buttress
pattern without editing SCAD, which defeats the purpose of the JSON parameter files.

**Alternatives**

1. **Make placement parametric** — drive the angles and offsets from the fields that already exist.
   Benefit: the JSON becomes a complete description of a cowl. Drawback: the buttress *count* is also
   hard-coded (three side, two top, two bottom, two diagonal pairs), so a full solution needs a list
   rather than a fixed group set.
2. **Delete the unused fields.** Benefit: removes the misleading appearance of configurability.
   Drawback: gives up the capability.
3. **Defer to the port** , and design the buttress set as a list of placements in the FreeCAD
   generator. Benefit: the port is rewriting this layer anyway. Drawback: the dead fields persist
   until then, and any cowl designed meanwhile is hard-coded.

**Recommendation**

**Alternative 3, with alternative 2's honesty in the interim** — mark the unused fields as unused
in the JSON schema documentation so nobody sets them expecting an effect. The full fix wants a list
of buttress placements rather than a fixed set of named groups, and that is a natural thing to
build in the port and an unnatural one to retrofit into the current SCAD.

**Decision**

**Resolved 2026-08-09 — with the question split in two, because it was conflating them.**

**Scaling: intended, and already correct.** The existing buttress design is meant to scale
with the cowl, and it does — every hard-coded placement in §4.3 is either an angle
(dimensionless) or a fraction of `unit_width`, and the `z` stations are taken from `tail_len`,
which scales. Nothing here needs changing and **the port must preserve it**: a placement
re-expressed in absolute millimeters would reproduce U = 1 exactly and be wrong everywhere
else, which is the failure mode this project has hit before and the reason the sweep is
checked at four values of U rather than one.

The single exception is `buttress.cut_thickness`, which is scale-independent **because it is a
slicer tolerance rather than a part geometry parameter** — the same reasoning that resolved
[OQ-DES-CW3](#open-questions). That also settles
the question CW3 left hanging: the rib's thickness being constant across airframe sizes while
its placement and extent scale is *deliberate*, not an oversight. A slicer tolerance has no
business tracking the airframe.

**Parametric placement: alternative 2 is rejected outright, alternative 3 stands, and its
scope shrinks.** The unused fields stay — they are wanted, not dead. But note what the port
is and is not being asked to do:

- **In scope: making today's chosen placements data.** The angles and offsets of the existing
  pattern move from SCAD literals into the buttress list, each entry scaled by `unit_width`
  exactly as the literals are now. This is a transcription, verifiable against the current
  geometry, and it makes the existing JSON fields live.
- **Out of scope: choosing placements for a new OML.** There is no generalized algorithm for
  siting buttresses on an arbitrary nose or tail, and none is claimed. That is a design
  problem worth exploring later, and it is not a prerequisite for the port — a list of
  placements is exactly the representation such an algorithm would eventually *write into*,
  so building the list now is a step towards it rather than a detour around it.

**Rationale**

Given with the decision.

**Caveats**

None.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW5 — Elliptical or rounded-rectangle sections? — RESOLVED 2026-08-07

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Rounded rectangles**, on 10 of the 16 stations — including every station where a cowl
meets structure. The question was posed on a misreading of the `.vsp3` (see §1.1), and the
answer is better than the question: the OML is not an ellipse being reconciled to a square
fuselage, it is **square by construction**, 0.1 × 0.1 m, exactly `unit_width` at U = 1.

**Rationale**

That carries into the port. The cowl's section and the cowling bulkhead's outer profile are
the same shape derived from the same number, so they cannot drift — the same class of
guarantee the greeble gets from being cut with `corner_end()`. A port that re-derives the
cowl section independently of `unit_width` would silently break it.

**Caveats**

None.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW6 — Representing the slicer-generated rib in a solid model — RESOLVED 2026-08-09

**Problem**

The cowl's stiffening ribs do not exist in the CAD model. §4 establishes the
mechanism: a buttress cuts a groove into the **outer** surface, and the slicer — walking a
fixed perimeter count with zero infill — follows that notch inward and back out, laying
down a **double wall projecting into the interior**. The rib is an emergent property of
slicing a notched contour, not modeled geometry.

Every solid-model use case therefore has a problem. An interior surface generated by
offsetting the outer surface inward (§6.2) reproduces the notch but *not* the double wall
that fills it. The resulting solid understates both the part's stiffness and its mass, and
a structural analysis meshed from it would miss the entire stiffening structure — which is
the reason the buttresses exist.

Affects UC-4 (assemblies), UC-8 (analysis) and any mass estimate. Does **not** affect UC-1,
because the printed part is produced from the outer surface and is correct as it stands.

**Alternatives**

1. **Model the rib explicitly** — generate the double wall as geometry where the notch is. Benefit:
   the solid matches the printed part. Drawback: the rib's exact form depends on slicer settings —
   perimeter count, extrusion width, the slicer's own corner handling — so the CAD would encode a
   process-specific result.
2. **Model a nominal rib** of stated thickness, not tied to a specific slicer. Benefit: captures
   the structure for analysis without pretending to slicer fidelity. Drawback: the model is then
   neither the CAD intent nor the printed reality.
3. **Model the interior without ribs and record the omission.** Benefit: simplest. Drawback:
   analysis is conservative in stiffness by an unknown margin, which is not the same as safe — a
   conservative stiffness can be unconservative for buckling and for resonance.
4. **Stop generating ribs by notching, and model them directly** — change the design so the rib is
   real geometry and the slicer is not doing structural work. Benefit: removes the CAD/print
   divergence at its source. Drawback: discards a mechanism that gets ribs for free with no support
   material.

**Recommendation**

**Alternative 2, and treat alternative 4 as out of scope unless analysis shows the current design
is marginal.** The notching mechanism is elegant and works; the problem is representational, not
structural. A nominal rib gives UC-8 something to analyze and UC-4 something to assemble, and the
honest thing is to state in the model where it diverges from the print.

**Decision**

**RESOLVED 2026-08-09 — alternative 2, and alternative 4 is ruled out on a ground the
question did not know about.**

**The notched rib implementation is to be kept, because it is what makes cowls printable in
spiral vase mode.** That is the fact this question was missing, and it inverts the framing.
Vase mode spirals a single continuous contour up the part: one wall per layer, no infill, no
top or bottom, and **no interior geometry permitted at all**. Under that constraint a
modeled rib is not merely unnecessary, it is *impossible* — any interior feature makes the
part un-vase-printable. Notching the exterior is therefore not a workaround for the model
lacking ribs. It is **the only mechanism that can put a rib inside a single-wall print**, and
the design gets its stiffening for free, with no support material, no second wall, and no
loss of the fastest and strongest-per-gram mode the printer has.

So:

- **Alternative 4 is rejected, not deferred.** "Stop generating ribs by notching and model
  them directly" would trade the vase-mode capability for representational tidiness. The
  drawback listed against it — "discards a mechanism that gets ribs for free" — turns out to
  understate the cost by a long way, because what is discarded is a whole printing mode.
- **Alternative 3 is rejected.** Recording the omission is not enough now that the rib's
  thickness has a closed form (OQ-DES-CW3) and the rib is known to be the primary stiffening
  structure of a single-wall part.
- **Alternative 2 is adopted**, with alternative 1 available where fidelity is later shown to
  matter. The rib is modeled at `2·w·n_perimeters + t_cut`, with `n_perimeters = 1` in vase
  mode — refined 2026-09-04 by [OQ-DES-CW19](#open-questions) to `2·w·n_perimeters + t_cut / sin θ`,
  measured in the layer plane, θ being the cut's angle to it and 90° for every vertical cut — which is the case that matters, and conveniently the case where the formula is least
  ambiguous.
- **The representational split is now a stated invariant, not a compromise.** §6.4 records it:
  the print export stays the un-shelled notched blank, and the shelled-and-ribbed solid is a
  downstream product for the other use cases. Two representations, one parametric source.

**Rationale**

**OQ-DES-CW3's resolution supplies the number this question was missing.** The rib's
thickness is `2·w·n_perimeters + t_cut`, which is a closed form in two printer settings and
one existing parameter — so alternative 2's "nominal thickness" no longer has to be invented,
and alternative 1's slicer-specific geometry is a much smaller step than it looked. Its
*depth* into the interior is still open: that is set by how far the slicer's contour walks
into the notch before turning back, and it does not follow from the cut width alone.

The catch is that `n_perimeters` **is not a parameter in this project** — `PrinterSettings`
has only `extrusion_width` and `layer_height`, and the perimeter count lives in a slicer
profile that is not in the repository. Modeling any rib at all therefore requires adopting
it as a parameter first, which is the honest version of alternative 1's "the CAD would encode
a process-specific result": the process value has to enter the model *somewhere*, and the
choice is whether it does so explicitly or by a number written into the geometry code.

*Amended 2026-08-09.* With OQ-DES-CW3 resolved, alternatives 1 and 2 have largely converged
on the thickness axis — the "nominal" thickness and the slicer-faithful one are the same
formula, and both need `n_perimeters` in the model. What still separates them is the rib's
**depth** and its end conditions, where alternative 1 would have to model what the slicer's
contour actually does at the ends of a notch and alternative 2 would state a depth and move
on. The recommendation stands, on the narrower grounds that depth is where slicer fidelity
gets expensive and stiffness is least sensitive to it.

**Caveats**

**This unblocks IP-FC-17 and IP-FC-23**, with a constraint attached that neither had: the
interior-surface work must be additive to the existing blank rather than a replacement for
it, and the sweep's printing output must be verifiable as unchanged by it.

**What is still open, and it is small.** `n_perimeters` is not a parameter anywhere in the
project (IP-FC-42), and the rib's *depth* into the interior — how far the contour walks into
a notch before turning back — does not follow from the cut width. Neither blocks the port;
both want one sliced cowl inspected in the slicer's preview to settle by observation.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW7 — Keeping the `.vsp3` and the exported OML in step — RESOLVED 2026-08-08

**Problem**

The cowl's outer surface is defined in
[`cad/modular_sUAS_nose_tail.vsp3`](../../src/Fuselage/cad/modular_sUAS_nose_tail.vsp3) and
consumed as `oml/vsp_nose.stl` (12 MB) and `oml/vsp_tail.stl` (24 MB). **Nothing connects
them.** No check asserts that the committed meshes were exported from the committed model,
no process re-exports when either changes, and the export is performed by hand in the GUI.

The committed `.vsp3` is dated 2025-07-13 and the meshes 2025-07-12 and -13. Whether the
model has been edited since is not determinable from the repository.

The failure mode is silent and was nearly demonstrated during this document's own writing:
a design document derived from the committed model can disagree with the designer's actual
design, and there is no signal distinguishing "the document is wrong" from "the committed
model is stale". Affects IP-FC-4 directly — exporting a STEP surface from a stale model
would propagate the staleness into every downstream use case.

**Alternatives**

1. **Automate the export** — drive OpenVSP headlessly to regenerate the OML from the committed
   `.vsp3` as part of the build. Benefit: the two cannot drift. Drawback: adds OpenVSP as a build-time
   dependency.
2. **Check rather than automate** — store a hash of the `.vsp3` alongside the exported OML and fail
   a verification run when they disagree. Benefit: much smaller. Drawback: detects the problem rather
   than preventing it.
3. **Stop committing the meshes** , and treat the `.vsp3` as the only source. Benefit: removes 36
   MB and the possibility of disagreement by construction. Drawback: nobody can build a cowl without
   OpenVSP installed.

**Recommendation**

**Alternative 2 now, alternative 1 with IP-FC-4.** The hash check is small enough to do immediately
and converts a silent failure into a loud one; automating the export is the real fix.

**Decision**

**RESOLVED 2026-08-08 — both delivered, in [`oml_export.py`](../../src/Fuselage/tools/oml_export.py).**

- **Alternative 1, automation:** the tool drives the committed `.vsp3` headlessly through
  the OpenVSP Python API. The OML is now *derived* from the model rather than hand-exported
  from a GUI session, so the two cannot silently diverge in the first place.
- **Alternative 2, detection:** `--check` compares a SHA-256 of the committed `.vsp3`
  against the hash recorded in `oml/oml_provenance.json` at export time, and exits
  non-zero when they disagree.

**Rationale**

Two properties of the check worth keeping:

- **It does not import the OpenVSP API.** A provenance check has to be runnable in CI, or
  by anyone, without OpenVSP installed — otherwise only the people who could already
  regenerate the file are able to detect that it is stale.
- **It was tested in both directions and on its exit code.** Current → `OK`, exit 0;
  perturbed hash → `STALE` naming both hashes, exit 1. The first attempt reported the
  failure but exited 0, because a `grep` in the test pipeline masked the status — a check
  that prints a failure and exits clean is useless to CI.

**Caveats**

**One thing this does not yet close.** The 36 MB of `.stl` remains, because OpenSCAD cannot
import STEP and the OpenSCAD path still consumes it. The meshes disappear at IP-FC-34, when
that path is retired — not before.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW8 — The factor of two in the buttress extrude — RESOLVED 2026-08-18

**Problem**

*Raised and resolved 2026-08-18, split out of [OQ-DES-CW3](#open-questions), which flagged the
discrepancy rather than settling it.*

`buttress.thickness` is `0.05` in both parameter files and as the literal
default in both drivers, but all four modules that build a cutting prism extrude it as
`linear_extrude(height=2*buttress_thickness, center=true, ...)` — `top_buttress` at
`scad/cowl_geometry.scad:310`, `top_diag_buttress` at `:324`, `side_buttress` at `:338` and
`bottom_buttress` at `:354`. No call site omits the doubling. So the groove cut into every
cowl this repository has produced is **0.1 mm wide, twice what the parameter says**, and the
rib the slicer builds on it is $2wn + 2t$ rather than $2wn + t$ — a difference of exactly
0.05 mm of rib thickness, independent of extrusion width and perimeter count, because the cut
and the perimeters are additive terms rather than factors. All lengths here are millimeters:
the cowl generator is the OpenSCAD path, to which the project's SI convention does not apply.

**Alternatives**

1. **Declare the doubling intentional and fold it into the value.** Set the parameter to `0.1` and
   change the four extrudes to `height=buttress_cut_thickness`. Benefit: geometry is bit-identical to
   what is printed today, so no existing part is invalidated and the port's OpenSCAD-versus-FreeCAD
   equivalence checks stay green. Drawback: the stored value changes, so any external note or slicer
   profile that records "0.05" as the buttress setting no longer matches the file.
2. **Declare the doubling intentional and name the parameter for what it is.** Keep the value at
   `0.05` and the `2*` in the extrudes, and rename to `buttress_cut_half_thickness`. Benefit: geometry
   bit-identical. Drawback: keeps a bare factor of two in four places, which is the thing that made
   this hard to read in the first place.
3. **Declare it an error and remove it.** Change the four extrudes to
   `height=buttress_cut_thickness`, leaving the value at `0.05`. Benefit: the parameter and the
   geometry agree at the value that was actually written, which is the reading a fresh eye takes.
   Drawback: changes the geometry of every cowl.
4. **Carry both readings through the port behind a switch, and decide from parts.** Reproduce the
   doubling by default, expose the alternative, print a cowl each way and compare rib thickness and
   stiffness. Benefit: replaces an argument about intent with a measurement of consequence, which is
   the only way the *right* value — as opposed to the *original* value — gets established. Drawback:
   the most work by a wide margin, for a 0.05 mm difference that is under half a single 0.4 mm
   extrusion bead.

**Recommendation**

**Alternative 1.** It is the only option that changes no geometry while removing the actual defect,
which is that a parameter's name and its effect disagree by a factor of two. It does not require
the original intent to be recovered, because it does not claim to know whether `0.05` or `0.1` was
meant — it records what the tool has always cut, which is the one thing that is not in doubt.

**Decision**

**Resolved: fold the doubling into the value.** The parameter becomes `0.1` and the four
extrudes become `height=buttress_cut_thickness`. The extruded height is unchanged at 0.1 mm,
so **no geometry moves** — every cowl the repository has ever produced still comes out
identical, and the parts that were flown remain reproducible from the files.

**Rationale**

**Why this rather than keeping `0.05` with a `2*` and a `_half_thickness` name.** That
alternative is equally geometry-preserving and equally honest about what the parameter denotes,
so the choice does not turn on either. It turns on two narrower points. First, the rib formula
is $t_{\text{rib}} = 2 w_{\text{extrusion}} n_{\text{perimeters}} + t_{\text{cut}}$, and
`buttress_cut_thickness` at `0.1` **is** $t_{\text{cut}}$ — the formula can be evaluated
straight from the parameter file, where a half-thickness cannot without knowing to double
first. Second, it removes the factor of two from the code entirely rather than leaving it
alive at four sites that must stay in step. The cost accepted in exchange is that the stored
number changes, so any external note or slicer profile recording "0.05" as the buttress
setting no longer matches the file.

**Caveats**

**What this does not decide.** It does not recover what the person who wrote `0.05` intended,
and it does not claim the 0.1 mm cut is the *right* cut. It records what the tool has always
cut, which is the one part that was never in doubt. Whether 0.1 mm is the correct groove width
is a separate question, answerable only by printing a cowl each way and measuring rib
stiffness, and worth reopening only if the rib turns out to govern a structural margin — which
would also require `n_perimeters` to become a real parameter, since it currently lives only in
the slicer profile, outside the repository.

*A textual check cannot verify this, and the reason is worth recording.* `scad_snapshot.py`
compares generated `.scad` text, which names the library by path and contains none of its
text — so the removal of the `2*` inside `cowl_geometry.scad` is invisible to it, while the
rename changes the module signature and makes it report DIFF by construction. It is wrong in
both directions at once. `verify_scad_change.py` is no better here: it re-renders the
`.stl.scad` files already in the output tree, and those pin the *old* signature. Only
`verify_sweep_change.py` reaches this class of change, because it runs the real sweep and
compares measured geometry, letting signatures and generated text move freely while the solid
must not. It reported both cowls identical against `variant_output_baseline`, and a control
run with the change stashed reproduced its output exactly. `verify_drivers.py` covers the
remaining gap — the hand drivers, which no other tool renders — and passed warning-free, a
warning being the only signal a missed rename gives, since a bare identifier with no matching
variable evaluates to `undef` rather than failing.

**Where it is recorded**

**Implementation.** Folded into **IP-FC-29**, which is already renaming `buttress.thickness` to
`buttress_cut_thickness` across the JSON schema, `ButtressSet` and the SCAD signatures; the
rename and this change are one edit to the same call sites. **Done 2026-08-18.**

### OQ-DES-CW9 — Where does `n_perimeters` belong, and what is it for a part that is not vase-printed? — RESOLVED 2026-08-18

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Decision: a `slicing` group, holding a perimeter count per part.** Not one figure for the
airframe — that would assert a constraint between independently sliced parts that does not
exist. The group names a count for each part kind, and the couplings are expressed where they
actually are and in the direction they actually run.

**`cowl_n_perimeters` has three consumers, and it is the *cowl's* count in all three** — the
bulkhead's own perimeter count is irrelevant to any of them, because each of these dimensions
is sized around the wall of the cowl:

1. **The cowl's rib thickness**, $2 w n + t_{\text{cut}}$ (OQ-DES-CW3), for whenever the rib is
   modeled (IP-FC-17, IP-FC-23). Until a count is fixed the rib has no single thickness: 1.3 mm
   at one perimeter against 3.7 mm at three, on the only stiffening structure the part has.
2. **The cowling bulkhead's flange radius**, which becomes
   `corner_radius - cowl_n_perimeters * extrusion_width - cowl_flange_tolerance`. Named for
   whose count it is, so nobody later reads it as the bulkhead's own.
3. **The nose cowl's base offset** — the `offset(r = -nose_flange_inset)` that insets the
   projected OML outline to form the base flange in `nose()`.

**One sub-choice was left open, and it was the only thing blocking consumer 3. Settled
2026-08-21, and the geometry did not move.** `nose_flange_inset` is **0.5 mm** and one
extrusion width in the sweep is **0.6 mm**, so unlike the flange radius — where substituting
`cowl_n_perimeters = 1` is byte-identical — the base offset had to be shown to be a function
of the perimeter count before it could be written as one. It is: the nose shape seats on top
of the cowl's perimeter shell and is bonded there, and the inset is what gives that joint its
alignment and its bonding surface. The offset is therefore
`cowl_n_perimeters * extrusion_width + nose_flange_tolerance` with
**`nose_flange_tolerance = -0.1`**, which at the sweep's 0.6 returns exactly the 0.5 mm every
nose cowl has been built with. The literal is gone, the parameterization now says what the
number depends on, and **no face moved** — verified across all 576 variants with no existing
parameter changing value. `design_constants.json`'s blanket refusal of negative tolerances was
removed to allow it, on the grounds that the assumption behind the rule had never been checked.
Recorded in full as [OQ-DES-CW10](#open-questions).

**Rationale**

**The problem.** `n_perimeters` sets how many loops a slicer walks around a contour, and this
project's geometry depends on it in three places. It could not go into `PrinterSettings`, which
declares itself *"properties of the machine, not of the design"* — a perimeter count is neither.
Nor is it a property of a part: **spiral vase is a mode these cowls support, not the only way
they are printed**, so the same cowl is 1 perimeter on one build and 3 on another. And parts are
sliced independently, so a corner's count has nothing to do with a cowl's.

**It also already had a consumer, unnamed.** The cowling bulkhead's flange radius is written

```openscad
circle(r = corner_radius - extrusion_width - cowl_flange_tolerance)
```

in `fuselage_bulkhead_geometry.scad`. That lone `extrusion_width` is the radial room left for
the cowl's wall so the cowl's outer surface lands on the mold line — so the bulkhead hard-codes
**the cowl's** count at 1, with the `1` written nowhere. At 0.6 mm extrusion width a cowl
printed at three perimeters puts an 1.8 mm wall into a 0.6 mm gap: **1.2 mm of interference**,
six times the `cowl_flange_tolerance` that exists to absorb print variation.

**A wrong turn is recorded here because it was convincing and it was wrong.** This note
originally argued that `0.5 = 0.4 + 0.1` — one perimeter at the hand drivers'
`extrusion_width = 0.4`, plus the 0.1 mm `panel_tolerance` uses — and concluded from that
apparent provenance that the sweep's offset "should" be `1 × 0.6 + 0.1 = 0.7 mm`, leaving the
flown parts 0.2 mm tight. **The 0.4 is a development test value.** It was never a tuned
parameterization, so an expression that lands exactly on it carries no information at all, and
the whole inference was arithmetic dressed as evidence. The sweep's parameterization is the
correct one and the only one any dimension here should be reasoned about through.

The related temptation, equally wrong, was to reach for `cowl_flange_tolerance = 0.2` on the
grounds that the cowl-to-bulkhead joint is the same kind of bonded lap. It is the same kind of
joint and **not the same fit** — which is exactly why the two are separate parameters, and why
neither one's value may be inferred from the other's.

**Caveats**

**What does not change.** The perimeter count for any solid part remains unrecorded and must
not be invented — there is still no slicer profile in the repository. The `slicing` group gets
a cowl entry because the cowl's count has consumers; other kinds get entries when theirs do.

**Where it is recorded**

*Implementation: IP-FC-42.*

### OQ-DES-CW10 — Is the nose cowl's base offset a function of the nozzle? — RESOLVED 2026-08-21

**Problem**

**Problem.** The nose cowl is a thin shell that caps the front of the fuselage. Its aft end
finishes in a **base flange**: the outer-mould-line outline at that station is projected flat and
then inset by a fixed distance, and that inset ring is extruded to make a lip that seats inside the
mating cowling bulkhead. The inset distance is `nose_flange_inset`, applied as `offset(r =
-nose_flange_inset)` in `nose()` in `cowl_geometry.scad`.

**Alternatives**

1. **Keep the interference reading — tolerance = −0.1, offset stays 0.5.** *(Implemented.)* Every
   part keeps the geometry it has flown with, and the value is at least now written as a function of
   the things it depends on rather than as a bare literal. Drawback: * it asserts, in
   `design_constants.json`, that this joint is a deliberate interference fit, and nobody has
   established that — it was chosen because it reproduced the existing number, which is the same
   reasoning that produced the un-provenanced literal in the first place.
2. **Adopt the clearance reading — tolerance = +0.1, sweep offset becomes 0.7.** Matches the 0.4 +
   0.1 provenance, reproduces the hand drivers' 0.5 at their own nozzle by construction rather than by
   coincidence, and puts the joint on the same 0.1 mm clearance every other printed fit in the project
   uses. Drawback: * it moves a face by 0.2 mm on a part that has flown, so every nose cowl must be
   re-rendered and the departure recorded in the baseline ledger.
3. **Decouple it — keep 0.5 as an independent fit dimension.** The third reading from OQ-DES-CW9,
   never excluded: the base flange seats against a bulkhead face, and how far it is inset may have
   nothing to do with how thick the cowl wall is. Drawback: * it returns the number to having no
   derivation at all, which is the exact failure OQ-DES-CW8 cost a bisect and a measurement to undo.
4. **Measure it.** Print a nose cowl and its mating cowling bulkhead and check the fit at both 0.5
   and 0.7 mm. Benefit: * the only alternative that produces evidence instead of rereading the same
   arithmetic. Drawback: * needs machine time and a mating bulkhead, and the nose cowl is a large slow
   print.

**Recommendation**

**Alternative 1 stands as the interim** — it is implemented, it is the only option that does not
move a flown face, and reversing it later costs a re-render rather than a redesign. But it should
be understood as *deferring* the question, not answering it: the `why` text in
`design_constants.json` currently states the interference reading as settled fact, and that
overstates what is known.

**Decision**

**Answer: yes.** The nose shape seats on top of the cowl's perimeter shell and is bonded
there — the same kind of lap joint the cowl makes when it slides onto the cowling bulkhead's
flange. The inset is what gives that joint both its **alignment** and its **bonding surface**,
so it is a function of the shell it lands on, and therefore of the perimeter count and the
extrusion width. `cowl_n_perimeters * extrusion_width + nose_flange_tolerance` is the right
form, which is what IP-FC-42 implemented.

**The value is `nose_flange_tolerance = -0.1`, and the geometry does not move.** At the
sweep's `extrusion_width = 0.6` and one perimeter that gives 0.5 mm, which is what every nose
cowl has been built with and what it should be built with. **The sweep's parameterization is
the correct one**; expressing the offset through it was the whole point, not a step toward
changing it.

**Rationale**

**A negative fit and a bonded joint are not in conflict**, which is where this question went
wrong. The alignment fit and the bond are not the same surface: the inset locates the parts,
and the joint is glued on the face it seats against. Reading the sign of the fit as though it
decided whether the joint could be bonded is the error, and it is recorded here because it is
easy to make again.

**Caveats**

**Two things must not be carried forward from the analysis that produced this question.**

1. **`0.5 = 0.4 + 0.1` is not provenance.** The hand drivers' `extrusion_width = 0.4` is a
   **development test value**. It was never an official tuning, so a decomposition that lands
   exactly on it is a coincidence of leftover test numbers. That arithmetic was treated here
   as the strongest evidence available and it was worth nothing — it is the reason this
   question twice concluded the sweep's offset should be 0.7 mm, which is wrong. No dimension
   in this project should be reasoned about through the 0.4 figure.
2. **`cowl_flange_tolerance` does not set this value.** The cowl-to-bulkhead joint and the
   nose base joint are both glued, and their **fits are different**. That is precisely why
   they are two parameters rather than one, and the 0.2 mm on the other joint says nothing
   about this one.

**Where it is recorded**

*Implementation: IP-FC-42, complete — no re-render, no baseline departure.*

### OQ-DES-CW11 — Which group does the overhang angle belong in? — RESOLVED 2026-08-21

**Problem**

**Problem.** `cone_angle` is **35**, in degrees.
[OQ-DES-CW2](#open-questions) resolved what it measures: the **overhang angle
from the print bed** — the shallowest a face may lean and still print without support. It shapes
three things in `cowl_geometry.scad`, and all three are the same instruction to the slicer:

**Alternatives**

1. **`printer`, as IP-FC-28 states.** It is the existing plan of record and no schema work is
   needed beyond the move. Drawback: * it contradicts the group's own stated membership rule, which
   then has to be either rewritten or quietly broken — and rewriting it to admit process would give up
   the distinction that makes `printer` useful, since `extrusion_width` and `layer_height` really are
   nozzle-and-machine facts.
2. **`slicing`, beside `cowl_n_perimeters`.** It is honestly process rather than machine, and the
   group was created for exactly that gap. Drawback: * `slicing._about` says *"How a part is SLICED...
3. **A new group — `process`, or `material`.** Follows OQ-DES-CW9's precedent exactly: a quantity
   that is neither machine nor design nor per-part slicing gets named for what it is. Drawback: * a
   third group for one value, and the boundary between "process" and "slicing" will need stating
   clearly enough that the next parameter does not have to ask this question again.
4. **Leave it in the two cowl parameter files.** No work, and no risk of putting it in the wrong
   group. Drawback: * it stays written twice with nothing tying the copies together, which is the
   defect the constants file exists to remove — and it fails the membership test the file states, so
   the file stops being trustworthy about its own contents.

**Recommendation**

**Alternative 3, a new group named for the process.** `printer` excludes it by its own words, and
alternative 1 can only be taken by weakening the one rule that makes that group meaningful.
`slicing` is closer but its stated scope is per-part slicer choices and its validator is built for
counts, so alternative 2 costs a schema exception on the first key that follows the precedent it
would be bending.

**Decision**

**Decision: alternative 2, the `slicing` group.** Choosing an overhang angle is a slicing
concern. It is not a property of the machine, so `printer` was wrong for it — that group's
own rule is *"the same airframe printed on a different nozzle wants different numbers here and
no other change"*, and this number does not move with the nozzle. `slicing` already exists for
quantities that are neither machine nor design, which is what OQ-DES-CW9 created it for.

**Two consequences for the schema, both landed.**

1. **`slicing` is no longer one kind of quantity, so the validator is per key.** A perimeter
   count is a whole number of loops; an overhang angle is continuous. One rule cannot serve
   both — "positive number" would admit half a perimeter, "whole number" would refuse 35.5° —
   so `_check_slicing` dispatches on the name, and a name with no rule is **refused** rather
   than passed through unchecked. The angle is required to lie strictly between 0 and 90:
   0 is a flat ceiling with no slope to print, the geometry divides by its tangent, and 90 is
   a vertical wall needing no relief.
2. **`slicing` is not uniformly per part.** A perimeter count is, because parts are sliced
   independently. An overhang angle is a limit of the process and applies to whatever is being
   printed. The group's `_about` says so rather than leaving the CW9 wording to be read as a
   rule it was never meant to be.

**Rationale**

**And it is not a free parameter, which matters more than the group does.** Being categorically
a slicing setting does not make this one safe to re-tune whenever the material or the perimeter
count changes:

- **It has to agree with where the break line between the nose and the cowl falls.** The angle
  and the split location are two halves of one decision about how the part comes off the bed.
- **Changing it means adjusting the buttresses to match**, since `buttress_shape()` builds
  every leading and trailing ramp from `r_inset * tan(angle)`.
- **As the nose is currently designed, the angle is baked into the part.**

**Nothing in the code enforces either coupling.** Both are geometry a person would have to
move by hand, so editing this value alone yields a part that builds, renders, passes every
check this project has, and is wrong. That is why the constant carries the warning rather than
just the number — the group tells a reader what kind of thing it is, and only the entry can
tell them what else has to move with it.

**Caveats**

None.

**Where it is recorded**

**Renamed, and moved from four places to one.** `cone_angle` said what it happened to build
rather than what it means; it is now `overhang_angle_from_bed`, which states the reference
frame OQ-DES-CW2 had to establish. It was written out four times — twice in the cowl parameter
files and twice in the hand drivers — and is now a single entry in `design_constants.json`.

**Verified geometry-neutral**, as a rename must be: all seven GUI drivers render the same
131,506 triangles before and after, compared as sorted facet sets rather than bytes, and the
sampled sweep agrees on every cowl. `audit_call_args.py` reports no positional mismatch across
the renamed signatures.

*Implementation: IP-FC-28, complete.*

### OQ-DES-CW12 — What measures whether a ported part is correct, now that volume cannot — RESOLVED 2026-09-09

**Problem**

**Problem.** The FreeCAD port checks each part it builds by comparing the volume of material it
encloses against the volume of the same part built by the existing OpenSCAD generator, and accepts
the part when the two agree to within 0.010%. IP-FC-12 records the boom bulkhead passing at
0.00110%.

**Alternatives**

1. **Measure the volume enclosed by the triangles instead.** Convert the finished solid to a
   triangle mesh at the tessellation setting the export already uses, and sum the volume those
   triangles enclose. Benefit: it is the same quantity the OpenSCAD side reports, since that side is
   triangles all the way down, so the comparison becomes like-for-like rather than
   surface-against-triangles. Drawback: the answer depends on the tessellation setting, so the
   tolerance has to be stated against a fixed one.
2. **Compare the surfaces directly, with `tools/surface_distance.py`.** Ask how far the ported
   surface lies from the reference surface at its worst point. Benefit: it answers the question the
   tolerance is really asking — has the shape moved — in millimeters, which is inspectable against a
   print tolerance. Drawback: it needs a reference mesh for every part, which only the cowls currently
   have.
3. **Keep `Shape.Volume` but loosen the tolerance for freeform parts.** Benefit: no new code.
   Drawback: the loosened tolerance would have to be about 10%, which is wide enough to admit a badly
   wrong part.
4. **Compare cross-sectional areas at stations along the part.** Benefit: localizes a disagreement
   instead of reporting one number, which would have shortened this investigation considerably.
   Drawback: substantially more code.

**Recommendation**

Alternative 1, because it makes the two sides of the comparison the same kind of measurement, and
it is the smallest change. Alternative 2 is worth adding afterwards for the cowls specifically,
since a cowl is a shape rather than an assembly of features and "the surface has not moved by more
than *x* mm" is the statement that actually matters for one.

**Decision**

**Both recommended alternatives are in the codebase, not just the recommendation.** Alternative
1 — tessellated volume in place of `Shape.Volume` — is what every cowl comparison in IP-FC-12
and IP-FC-13 has run on since 2026-08-31: the nose cowl and tail agreements quoted there
(**−0.0000%**, **+0.0136%** and the rest) are all tessellated figures, and the 0.02 mm export
deflection this item measures convergence against is the same value `build_part.py` exports
the cowls at.

**Rationale**

Alternative 2 — comparing surfaces directly rather than volumes — was also built and promoted,
under IP-FC-33: [`mesh_to_brep.py`](../../src/Fuselage/freecad/mesh_to_brep.py) samples the
mesh against the B-rep surface and reports **max 0.000158 mm, mean 0.000025 mm** over 300
points on a matching part against 57.310369 mm on a mismatched one — five orders of magnitude
of separation, and it is now the tier IP-FC-33 records as strongest for exactly the reason this
item gives: it never tessellates the B-rep side, so FreeCAD's own mesher never enters the
comparison as a third variable.

Alternative 3 was not adopted, for the reason already given: a tolerance loose enough to
absorb `Shape.Volume`'s error is loose enough to miss a real defect.

**Caveats**

None.

**Where it is recorded**

*Implementation: [`freecad/mesh_to_brep.py`](../../src/Fuselage/freecad/mesh_to_brep.py) (surface
distance) and the tessellated-volume checks throughout [IP-FC-12](../implementation/freecad_migration.md), [IP-FC-13](../implementation/freecad_migration.md) and [IP-FC-33](../implementation/freecad_migration.md).*

### OQ-DES-CW13 — Where the tail's folded aft closure gets fixed — RESOLVED 2026-09-10

**Problem**

**Problem.** The tail's outer surface is exported from OpenVSP as twelve freeform patches.
Four of them — the flat closure across the aft opening — are malformed. All four lie in a
single plane, as a flat closure should, but the mathematical description **doubles back on
itself**, covering part of that plane twice, facing opposite ways.

Measured 2026-08-31. On those four patches the surface's facing direction reverses across a
contiguous band covering a quarter to a third of the patch. The reversals are real rather than
numerical noise: they occur where the surface is well-conditioned (a well-behaved region
scores about 0.89 on the relevant measure; the reversed samples score 0.43, and only 9 of
roughly 120 lie on the patch edge, which is the one place a reversal would be meaningless).
Every other patch on the tail, and every patch on the nose — **including the nose's own aft
closure, the same kind of feature** — shows zero reversals.

The consequence is that cutting operations fail near the tail's aft end. Cutting the tail
blank with a cylinder passing through it returns *nothing* at 9 of 20 tested positions, all in
the upper half; the general-purpose splitting operation returns 3 pieces where a sound solid
gives 4; and relaxing the tolerance to 0.001 mm and 0.01 mm changes neither. The tail cowl is
built by cutting buttress tools out of this blank, so as it stands this blocks the tail cowl.

**No export setting avoids it.** Of the STEP options the model carries, only surface splitting
changes what `ExportFile` writes — merge-points, representation and tolerance produce a
byte-identical file, matching the behavior already recorded for `CADLenUnit` in
`tools/oml_export.py`. Splitting is what creates the closure patches at all: with it off, each
part exports as a single uncapped surface that cannot be closed into a solid. So there is no
setting that yields a closed tail without yielding these four patches.

**Alternatives**

1. **Rebuild the closure when the surface is imported.** Discard the four patches and close the
   opening with one flat face built from the boundary the remaining eight leave behind. Benefit:
   measured 2026-08-31 to fix the cutting failures completely — 0 of 20 positions fail, against 9
   before — and to be shape-preserving: the repaired solid encloses 594449.974 mm³, identical to the
   original. Drawback: the repository's surface no longer matches what OpenVSP wrote, so a reader
   comparing them finds a difference that only the importer explains.
2. **Fix the closure in the `.vsp3` model.** Change how the tail's aft end is built so the exporter
   produces a sound closure. Benefit: fixes it at the source, so every consumer benefits and no
   importer carries a special case. Drawback: it is not yet known what in the model provokes it, so
   the work is open-ended.
3. **Trim the aft end away before use.** The tail cowl is open at both ends (§6.2), so the closure
   may be cut off by the part's own trimming before any buttress is cut. Benefit: no repair code at
   all, if it holds. Drawback: it has not been shown to hold — it depends on where `cut_len` falls,
   and it would silently stop holding if that changed.
4. **Export IGES instead of STEP.** `oml_export.py` already supports it. Benefit: a different
   exporter path might not produce the fold. Drawback: entirely unknown whether it helps.

**Recommendation**

Alternative 1, and it is what the port uses, because it is measured, small, reversible, and
provably does not change the shape. Alternative 2 is the durable fix and should follow once the
port is running, at which point there is a working comparison to verify a model change against —
which there is not today.

**Decision**

Alternative 1, as recommended and already implemented.

**Rationale**

Given with the recommendation.

**Caveats**

**Alternative 2 update (2026-09-09).** The provoking feature this alternative's own prerequisite asked for has been found and confirmed causally, not just correlated. `Tail`'s `XSecSurf` has 4 stations: `XS_POINT`, `XS_ROUNDED_RECTANGLE`, `XS_ROUNDED_RECTANGLE`, `XS_POINT` -- the aft closure sits at the last, a point. Surveying every station's skinning-continuity group (OpenVSP container `SkinXSec`, holding `AllSym`/`TBSym`/`RLSym` and the four sides' tangent angle and strength) across **both** `Nose` and `Tail` finds exactly one asymmetric station in either component: **`Tail` station 2**, the rounded-rectangle immediately before the aft point --

    Top(angle=0.0deg, strength=0.75)   Bottom(angle=-30.0deg, strength=1.25)
    Left(angle=-12.5deg, strength=3.00) Right(angle=-12.5deg, strength=3.00)

Left and Right agree with each other; Top and Bottom do not, by 30 degrees and a factor of 1.67
in strength. Every other station in both components -- including `Nose`'s own point-terminated
aft end, the "same kind of feature" that exports clean -- has Top = Bottom = Left = Right
exactly, angle and strength both.

**A name collision in OpenVSP's own parm set nearly hid this.** `GetXSecParmIDs` returns two
unrelated parms both named `AllSym` (and `TBSym`, `RLSym`) on every station: the skinning
group above (container `SkinXSec`) and an always-inert Chevron group (container `Ellipse`,
`Chevron_Type = 0` on every station checked). A name-keyed dict over the returned parm IDs
silently keeps whichever comes last, which is the Chevron one -- so a first attempt to test
this by setting "`AllSym`" to 1 and re-exporting changed nothing, because it was toggling a
flag with no effect on the geometry. Disambiguating by `GetParmContainer`/`GetContainerName`
rather than by name alone is what finds the real parm.

**Confirmed causal, not merely correlated.** Two exports of `Tail` alone, otherwise identical:
setting the real `SkinXSec.AllSym` parm to 1 on station 2 (which propagates Bottom, Left and
Right to Top's values -- 0.0deg, strength 0.75, all four sides) and re-exporting removes the
fold entirely.

| export | faces | folded faces | volume |
| --- | --- | --- | --- |
| unmodified | 12 | **4** (`[8, 9, 10, 11]`, exactly the closure `repair_closure` already targets) | -17970.614 |
| station 2 symmetrized | 12 | **0** | -18100.276 |

The volume moves 0.72% -- this is a real model change, not a repair confined to the importer,
which is exactly alternative 2's own tradeoff as originally stated: it fixes the export at the
source but changes the airframe definition, invalidating the recorded provenance hash and every
already-exported artifact.

**This does not change the recommendation, and is not itself an instruction to make the change.**
Alternative 1 remains adopted and is unaffected -- it is shape-preserving and already shipped.
What this finding does is remove alternative 2's own prerequisite ("finding the provoking
feature, which needs an experiment") and its stated blocker ("not yet known what in the model
provokes it, so the work is open-ended"). The recommendation's original condition for revisiting
alternative 2 -- "once the port is running, at which point there is a working comparison to
verify a model change against" -- is now met, since [OQ-DES-CW17](#open-questions) closed with
the tail correct across the full swept range. Whether to actually flatten station 2's tangent
asymmetry in the `.vsp3` is a decision about the airframe definition, not a drawing or port
question, and is not made here.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW14 — Should the buttress positions be editable values? — WITHDRAWN 2026-08-31

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Why withdrawn**

**Withdrawn: already decided, and the framing was wrong.**
[OQ-DES-CW4](#open-questions) resolved this on 2026-08-09 — *"the full fix wants a list of
buttress placements rather than a fixed set of named groups"*. Placement becomes data at the
port. There was nothing left to ask.

Two things were wrong with asking it again. It re-opened a settled decision, which costs a
reader the work of re-deciding something the document already answers. And by offering "keep
them in the code" as an alternative and questioning whether the present angles are "deliberate
or incidental", it put the rib layout itself up for negotiation. **The ribs are designed
structure.** They are the cowl's only internal load path, and the mechanism that produces them
under a print mode that admits no other (§4, §6.4). Nothing about the port removes, moves or
reconsiders them.

**Where it is recorded**

*Implementation: the eleven tail placements and the nose's one become sheet rows under
IP-FC-12, per CW4.*

### OQ-DES-CW15 — How much of a cowl document should survive changing the outer shape? — WITHDRAWN 2026-08-31

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Why withdrawn**

**Withdrawn: speculative.** It asked what a cowl document should do if the aircraft's outer
shape were replaced. No such shape exists or is planned; the question invented a scenario and
asked for a decision about it, which is design effort spent on something that may never happen
and a decision made without the case that would inform it.

The nose tip's lip is derived from the outer surface the model actually has, which is what §1
establishes as the definition. If the airframe is ever reshaped, cowls are regenerated — the
OML provenance record ([OQ-DES-CW7](#open-questions)) already exists to make that change
visible, and it is the point at which a real question could be asked with a real case behind
it.

### OQ-DES-CW16 — Should the cowl construction move off scripted booleans, onto stock objects plus `BooleanFuzzy = 0` (alternative 6), so a `.FCStd` re-solves in stock FreeCAD? — RESOLVED 2026-09-21

**Problem**

A cowl is made by cutting slots into the aircraft's outer surface. The outer surface arrives as a
NURBS solid (the tail's is nine faces of degree 5×3 with 139 control points along the body). The
slots are 0.1 mm wide and do not scale with the aircraft — they are fold lines for vase-mode
printing, not gaps, and two of the tail's eleven slots cross each other inside the solid at ±30°.

**Alternatives**

1. **Keep the scripted object; ship documents that display but do not re-solve.** The geometry is
   right, the parameter sheet and the whole feature tree are visible and inspectable, and anyone
   regenerating a variant does it through the sweep, which works. Benefit: nothing to install, no
   geometry compromise, no further work. Drawback: a recipient cannot change `U` in the GUI and get a
   new part.
2. **Ship the cowl modules as a FreeCAD addon.** Place them under a FreeCAD `Mod` path so the
   restore is permitted. Benefit: fully live documents — open, change `U`, recompute. Drawback: makes
   the project a FreeCAD extension, which is a deployment posture the project has not chosen.
3. **Widen the slots until the document booleans cope.** The failure is specific to 0.1 mm
   features. Benefit: a fully stock document with no scripted objects at all. Drawback: changes the
   printed part.
4. **Build against a FreeCAD that does not apply automatic fuzz.** **This is a known upstream
   regression, identified 2026-09-01.** FreeCAD [PR
   #17119](https://github.com/FreeCAD/FreeCAD/pull/17119), merged October 2024 and shipped in 1.1,
   made every boolean in every core workbench apply an automatic fuzzy value computed as `BooleanFuzzy
   × Precision::Confusion() × size of the part in mm`. Benefit: the only alternative that gives up
   nothing — correct geometry, a document that re-solves in stock FreeCAD, no addon, no design change,
   and nothing of this project's placed inside FreeCAD. Drawback: 26.3 is not released — it is planned
   for Q4 2026 under the new CalVer scheme and its release-notes page still carries a placeholder date
   — so this is a wait unless a weekly development build is used.
5. **Flatten the boolean nodes when the document is saved** , replacing each with a plain
   `Part::Feature` holding its computed shape, and keep the sketches, spreadsheet and expressions.
   Benefit: opens anywhere with no errors and no install. Drawback: gives up re-solving deliberately
   rather than accidentally — the same capability as alternative 1, presented honestly instead of as a
   broken node.
6. **Build the cowls from stock objects, and set `BooleanFuzzy = 0`.** Add the key `BooleanFuzzy`
   with value `0` under `BaseApp/Preferences/Mod/Part/Boolean` — in the GUI, Preferences → Part →
   Boolean — which restores pre-1.1 boolean behavior for that FreeCAD install. Benefit: correct
   geometry, a fully live document in stock FreeCAD, no addon, no design change, and it works on the
   FreeCAD already installed rather than on a version that does not exist yet. Drawback: it is a
   per-install setting, so a recipient must apply it too, and a document that silently depends on a
   preference is a trap if it travels without that instruction — the failure would be a wrong part
   rather than an error.
7. **Added 2026-09-21, raised in conversation. Ship a small, purpose-built addon that supplies only
   the scripted Proxy classes needed to recompute, not the project's build pipeline.** FreeCAD's
   restore restriction is on which *module* a scripted object's class comes from, not how much code
   that module contains — so instead of placing `cowl_tree.py` and its sweep/CSV/ parameter machinery
   under a `Mod` path (alternative 2's actual drawback), package only what `execute()` needs to
   recompute: `_ShapeBoolean`, and everything `_CowlShell.execute()` calls. Benefit: reaches **both**
   representations — unlike alternative 6, a `tail_shell.FCStd` becomes fully re-solvable too — with
   no design change, no global preference, and a visible rather than silent failure mode when the
   addon is missing or stale. Drawback: still an addon a recipient must install (alternative 2's core
   cost, just narrower).

**Recommendation**

**(revised 2026-09-21, withdrawing the 2026-09-01 choice of alternative 6 — not just re-measuring
it; revised again the same day once script access was clarified).** **Alternative 7, in its
path-registration form, for both representations — pending the one prerequisite above.** The split
first drafted the same day (alternative 7 for the outer solid, alternative 1 for the interior shell
until `cowl_interior.py` stabilizes) rested on a vendoring cost that assumed a deployment scenario
— a document reaching someone without the project checkout — that does not describe how this
project is actually used. Once the addon is understood as registering the existing checkout rather
than shipping a second copy of it, there is no asymmetry left between the two Proxy classes to
justify treating them differently: neither needs vendoring, so neither needs release discipline.

**Decision**

**Resolution note (2026-09-21).** Alternative 7 is adopted, in the path-registration form
described in that alternative's 2026-09-21 revisions below — not a vendored copy of
`cowl_tree.py`/`cowl_interior.py`, but the project's own checkout registered as a location
FreeCAD's document-restore permission check recognizes. The rationale: anyone who needs to
change a shape's parameters and regenerate it already has the checkout (design decision, 2026-09-21),
and exposing these construction functions from inside the FreeCAD GUI is itself a standing
roadmap item, not a use case invented to justify this addon — so there is no scenario this
project needs to serve where the scripts are shipped separately from a document that depends
on them, and therefore nothing to vendor or keep in version-sync.

The open prerequisite this alternative's write-up flagged — whether FreeCAD's restore check
recognizes a directory registered by path rather than one holding a physically-placed copy —
is now confirmed, not assumed. Checked directly 2026-09-21 against `App/PropertyPythonObject.cpp`
on FreeCAD's `main`: `PropertyPythonObject::isAllowedModule()` resolves an unloaded module with
`importlib.util.find_spec()` (without importing it) and permits it if that spec's origin path
falls under any entry of `FreeCAD.__ModDirs__`/`__MacroDirs__` — and `Application.cpp` populates
`__ModDirs__` from `AdditionalModulePaths`, which is set verbatim from the `-M`/`--module-path`
command-line option, scanned "flat" (the named directory itself is registered, with no `Init.py`
or package structure required). Verified empirically the same day on FreeCAD 1.1.3
(`freecadcmd.exe`): a document with a scripted `Part::FeaturePython` object, whose Proxy class
lives in a plain module in an arbitrary scratch directory (no `Mod` placement, no symlink, no
copy), fails to restore with exactly the `blocked import of module` error when opened by a
fresh `freecadcmd` with no flags, and restores correctly — Proxy attached, `execute()` runs, a
changed property recomputes a new shape — when the same `freecadcmd` is given
`-M "<that same directory>"` and nothing else. So a bare, unmodified checkout directory named
on the command line is sufficient by itself; the "or a stub package that extends `sys.path`"
and "symlink under a real `Mod` directory" fallbacks that alternative 7's write-up hedged with
are not needed.

**Rationale**

Alternative 6 is withdrawn, for three independent reasons, each sufficient alone. Its own
comparison ("matching this construction exactly, 74 faces tail, 64 nose") was measured
against the OML blank as it stood on 2026-09-01; [OQ-DES-CW17](#open-questions), resolved
2026-09-09, subdivided that same blank to 129 faces as part of fixing the tail's off-`U`=1
correctness, and the current reference build measures 306 faces tail, 88 nose — the
comparison has not been re-run against the construction that actually ships. Independent of
that: `_CowlShell` did not exist on 2026-09-01, and both `tail_shell()` and
`nose_cowl_shell()` build it *on top of* the full `_ShapeBoolean` outer-solid tree, so
alternative 6 — even re-verified and fully implemented — can only ever make the print/blank
kinds (`tail`, `nose_cowl`, serving mainly UC-1 export, normally regenerated from the sweep
rather than hand-edited) stock-restorable. `tail_shell.FCStd`/`nose_cowl_shell.FCStd` — the
kinds UC-2, UC-3, UC-4, UC-7 and UC-8 actually use (§6.4's table) — stay exactly as scripted
as they are today regardless, because `_CowlShell` has no stock equivalent to convert to
(B-spline surface fitting through eroded contour rows, structuring-element dilation, sewing).
And it would leave the outer solid and the interior shell, built into the same document
seconds apart, correct by two different mechanisms — stock objects plus a global preference
for one, the `Part.Shape` API directly for the other — which is the special-casing this
project avoids elsewhere on principle (one mechanism for both cowls, one construction path
for both representations, §6.4). None of this is new evidence against `Part.Shape` as the
correct-geometry mechanism; it is evidence that *stock objects*, alternative 6's specific
proposal, buy less than believed and cost a silent-wrong-part failure mode alternative 1
never had.

**Alternative 7 supersedes it for both representations.** FreeCAD's restore restriction is on
which *module* a scripted object's class comes from, not how much code that module contains —
and, per the 2026-09-21 clarification above, the module does not need to be a second, vendored
copy either; it can be the project's own `cowl_tree.py`/`cowl_interior.py`, made visible to
FreeCAD's restore check by registering the checkout itself as an installed location.
`_ShapeBoolean` is about thirty lines, unchanged this entire engagement, and depends on
nothing but `Part.Shape.cut`/`fuse`/`common`; `cowl_interior.py`, which `_CowlShell.execute()`
calls, is 2082 lines and the single most actively rewritten file in this engagement
(IP-FC-137/139/140/141, this session's own `RIB_CUT_FUZZ`) — but that churn is a reason a
*vendored copy* would need release discipline, not a reason the *original file*, registered in
place, would drift from itself. With no copy involved, both classes reach the same outcome the
same way: a missing or unregistered addon fails *visibly* (a missing-module error, like
alternative 1 already accepts) rather than silently producing a wrong solid, and there is no
version to fall out of step because there is only the one file, wherever it is imported from.

**Confirming this isn't a case the interior-shell work's own newer techniques already solve
differently.** Neither of the two fixes those newer investigations found bears on this item's
crossing-slot problem. `RIB_CUT_FUZZ` (`cowl_interior.py`) adds a small *positive* tolerance
for a genuine near-zero-volume sliver at one tool's own near-tangency — a real geometric
degeneracy a fuzz-free cut can legitimately stumble on. This item's cut has no such
degeneracy: `Part.Shape.cut` with *no* fuzz argument already returns the exact, 39-face valid
answer (what `_ShapeBoolean` runs today); the defect here is the opposite shape, a
*document-object* layer applying unwanted automatic fuzz on top of an operation that needed
none. And "sew the open shells instead of fusing" (`mirror_across_cell`/`_strip_seam`) fixes
two mirror-image solids meeting at exactly one shared face, a different topology from eleven
buttress slabs genuinely overlapping in 3-D — a volumetric union to compute, not a seam to
zip. Both confirm rather than reopen this item's own finding that the `Part.Shape` API is
what gets this part's geometry right.

**Ranking kept for the case alternative 7 does not pan out either**, unchanged from the
2026-09-01 analysis except that alternative 6 no longer sits above it: pursue
alternative 4 first if revisited (an unfuzzed FreeCAD build) — it is the only remaining
alternative that gives up nothing — but it is already closed as of 2026-09-01: 1.1.3 does not
compute this correctly, and FreeCAD `main` (the future 26.3) was checked at source and keeps
the automatic fuzz with no override for `Part::` booleans, so waiting for a release changes
nothing. Failing that, alternative 1 or 5 (keep the part right, give up live re-solving) rank
above alternative 2 (ship the whole build pipeline as an addon, only worth it if editable
files turn out to be a hard requirement), and alternative 3 (widen the slots) ranks last —
adopting it on convenience grounds trades a correct part for a convenient toolchain, the
wrong way round, and the measurements throughout this item show the failure is not simply a
matter of the slot being too narrow.

**Caveats**

**Not yet done:** this closes the design question — which alternative, and why — not the
implementation. Wiring `-M`/`AdditionalModulePaths` (or a small addon that sets it, per
alternative 7's original framing) into the actual toolchain — the sweep, `build_part.py`,
and whatever mechanism hands a `.FCStd` to someone who is not running the sweep — is
unstarted follow-up work, not implied by this resolution.

**Two things this recommendation does not reach, worth stating plainly rather than
discovering by surprise if alternative 6 is ever picked up.**

*"Fuzzy" means two unrelated things here, and only one of them is what alternative 6 turns
off.* `BooleanFuzzy` is a global preference (`Mod/Part/Boolean`), read once at FreeCAD
startup, that makes *document-object* booleans (`Part::Cut`, `Part::MultiFuse`,
`PartDesign::Boolean`) silently apply an automatic tolerance scaled to the part's
bounding-box size — that is the mechanism this whole investigation measures as wrong for
this part, and alternative 6 sets it to `0` to disable it. `cowl_interior.py`'s
`RIB_CUT_FUZZ = 1.0e-5` (added this session, fixing the `Diag12Safe` near-tangency sliver in
`cavity()`'s rib cut) is a different thing entirely: an explicit tolerance this project's own
code passes as an argument to `Part.Shape.cut((tool,), fuzz)`, the bare geometry API, never
through a document object. This item's own measurements show why the two do not interact —
sweeping `Part.Shape.cut`'s fuzzy argument reproduces the document layer's automatic
behavior, meaning the automatic fuzz is applied *by the document-object feature*, on top of
an otherwise-unfuzzed shape call, not by `Part.Shape.cut` itself. So `BooleanFuzzy = 0` would
not touch `RIB_CUT_FUZZ`'s call in either direction: that call never goes through a document
object's automatic-fuzz code path to begin with.

*Alternative 6 could not reach `_CowlShell` even if adopted in full.* Everything this item
measures is about `cowl_tree.py`'s outer-solid buttress cuts (`_ShapeBoolean`, building
`tip` — the print/blank kinds, `nose_cowl` and `tail`). The shelled kinds (`nose_cowl_shell`,
`tail_shell`) are a separate scripted `Part::FeaturePython` object, `_CowlShell`
(`cowl_tree.py`), which did not exist when this item was written and calls
`cowl_interior.shell_solid()` — B-spline surface fitting, structuring-element dilation, and
sewing, none of which has a stock `Part::` equivalent to convert to. No setting or
document-object substitution makes that construction stock-restorable; `_CowlShell` would
stay a scripted, non-re-solving node regardless of what happens to `_ShapeBoolean`. So even a
fully successful alternative 6 delivers stock-restorable `.FCStd` files for the print/blank
kinds only, not for the shelled ones — a narrower win than "cowls re-solve in stock FreeCAD"
suggests on its own.

**Where it is recorded**

[§9](#9-restoring-the-cowl-documents-in-stock-freecad) holds the investigation this decision rests on.

### OQ-DES-CW17 — The tail cowl only builds correctly near `U` = 1 — RESOLVED 2026-09-09

**Problem**

`U` is the airframe's size multiplier: every dimension of the aircraft is written
as a multiple of it, and the project sweeps `U` from 0.5 to 4.0. The tail cowl is made by
cutting eleven slots into the aircraft's outer surface, a NURBS solid. Those slots are 0.1 mm
wide and **do not scale with `U`** — they are fold lines for vase-mode printing, not gaps, and
that is deliberate (§6.3). So as `U` grows the body grows and the slots do not, and the slot
becomes ever finer relative to the part.

**Alternatives**

1. **Declare the FreeCAD backend's tail valid only for `U` ≤ 1.2 and enforce it.** Add a domain
   check that refuses to build outside the range, the way `boom_key_validity_check()` does for the
   boom key. Benefit: honest, immediate, and converts a silent wrong answer into a loud refusal, which
   is the single most valuable change available. Drawback: leaves the tail unported over most of the
   swept range, so `compare_backends.py` cannot cover it there.
2. **Keep OpenSCAD as the production path for the tail cowl** and treat the FreeCAD tail as a
   single-point reference. Benefit: the swept range keeps working today, and nothing has to be solved.
   Drawback: abandons the port's purpose for this one part, and the migration's value comes from
   covering the whole space.
3. **Convert the blank to C1 after import.** Reparameterize the V knot intervals so the Bézier
   segments join at matching parametric speed, then reduce interior multiplicity 3 → 2. Benefit: it
   does not fix the cut on its own, but it **doubles the subdivision margin**: with it, `k` = 6 works
   where plain `k` = 6 fails at −9.57×, moving the cliff from between `k` = 3 and 6 to between 6 and
   12. Drawback: it depends on a property of this export — the speed ratio at each V joint is
   u-independent to 3.5e-07, with the ratios exact powers of two — which holds for OpenVSP's dyadic
   subdivision but is not guaranteed for a surface from another source, so the conversion needs to
   verify its own precondition rather than assume it.
4. **Cut the slots by splitting the surface rather than by a solid boolean** , building the cowl
   from the split surface. Benefit: avoids the solid-solid intersection that is failing. Drawback: a
   substantial rewrite of both cowls, and it must still produce a solid for vase-mode slicing, so the
   closure problem returns.
5. **Scale the slot width with `U` after all.** Benefit: removes the problem completely. Drawback:
   changes the printed part at every `U` except 1, turning a fold line into a gap, which §6.3 and the
   source both reject.
6. **Subdivide the blank's faces on import** , at every third knot line — 129 faces for the blank.
   Benefit: it changes the geometry by **nothing** — a trimmed view on the original surface, no
   approximation, no tolerance budget, no argument about whether a deviation is small enough against
   the bulkhead fit — and it is what actually fixes the cut, across the whole swept range. Drawback:
   the blank goes from 9 faces to 129, and it affects every other consumer of the OML, not just the
   cowls.
7. **Cut with the eleven tools individually instead of fusing the overlapping group.** The six
   tools that overlap are fused into one solid before cutting, and that solid removes nothing at `U` =
   1 (see *Cause* above). Benefit: with alternative 6 it makes the tail correct across the sweep —
   +0.0037% at `U` = 1 and +0.0034% at `U` = 4 against the OpenSCAD reference, the same offset at
   both, with removal tracking `U`² to 0.15%. Drawback: eleven cuts instead of one, so more boolean
   calls per rebuild, and the scripted-boolean node count rises — which cuts against the direction
   OQ-DES-CW16 wants for restorability.

**Recommendation**

Alternative 1 immediately and unconditionally, because the current state ships a *silent* wrong
answer — a negative-volume solid that passes `isValid()` — and that must stop regardless of what
else is decided. Then **alternatives 3, 6 and 7 together**, which are the cure, are measured rather
than proposed, and cost nothing.

**Decision**

**Resolution note (2026-09-09).** The measured cure below — the blank reparameterized to C1,
subdivided at every third knot into 129 faces, and the eleven tail tools cut individually
rather than fused — is not just recommended, it is in the shipped code:
[`oml_blank.condition()`](../../src/Fuselage/freecad/oml_blank.py) carries the reparameterization
and the subdivision and is called from `surface()`, and
[`cowl_tree.tail_cowl()`](../../src/Fuselage/freecad/cowl_tree.py) builds one `Safe` cut per
tool rather than cutting by a fused group. The domain check in alternative 1 was never added as
a separate guard and is not needed — it was a stopgap for before the cure landed, superseded by
alternatives 3, 6 and 7 actually fixing the whole swept range rather than merely fencing off the
broken part of it. The investigation below is kept in full because it is what the fix rests on;
read the header only for current status.

**Rationale**

**6 and 7 are each load-bearing and neither works alone**: 6 without 7 silently omits 91.5 mm³
at `U` = 1, and 7 without 6 fails at scale. **3 is the one that is optional** — and it should
still be taken, because it is the difference between sitting two-fold clear of the subdivision
cliff and four-fold clear, and it makes the result more accurate and slightly faster for half a
second at import. Adopt all three as one change.

The only real cost is eleven booleans in place of one, which raises the scripted-node count and
so pulls against OQ-DES-CW16's restorability concern — that tension is worth stating, but it is
a small price against a part that is otherwise wrong by a factor of 20 above `U` = 1.

**Caveats**

Do **not** repoint the alternative-1 domain check at `check(True)`, which an earlier version of
this recommendation proposed: a blank carrying 256 C0 errors builds the part correctly, so that
test would refuse a good configuration. If a guard is wanted, test the invariant that actually
holds — removal per `U`² against its value at `U` = 1, which is constant to 0.14% when the
construction is right and off by factors of 8 to 800 when it is not.

Check **alternative 3** first, since it is strictly cheaper if it works — a blank that arrives
C1 costs no faces and needs no code — but do not wait on it, because the piecewise-Bézier form
is OpenVSP's internal representation and an exporter option to change it may not exist.

Alternative 2 is the fallback if both fail, and should be stated openly rather than arrived at by
default. Alternative 5 should not be adopted: it trades the printed part for a convenient
toolchain, which is the wrong way round. The refit route once carried under alternative 3 is
closed — the section is C1-but-not-C2 by design and no free re-parameterization preserves that.

**Where it is recorded**

[§8](#8-building-the-tail-cowl-across-u) holds the investigation this decision rests on.

### OQ-DES-CW18 — Should the plate and flange thicknesses scale with `U`? — RESOLVED 2026-09-21

**Problem**

`U` is the airframe's size multiplier: every dimension is written as a multiple of it, and the
project sweeps `U` from 0.5 to 4.0. Four values in `nose_size_variants.csv` are given a separate
column per `U` and increase linearly with it:

**Alternatives**

1. **Hold all four fixed at their `U` = 1 values** , as the archive does. Benefit: consistent with
   §6.3's rule for every other manufacturing dimension, and with the last physically printed
   configuration. Drawback: a 240 mm plate 0.8 mm thick may be too floppy to handle or to print flat,
   so the rule that suits a tolerance may not suit a structural member.
2. **Scale all four with `U`** , as the current derivation does. Benefit: the part stays
   self-similar, so its stiffness keeps up with its span, and nothing has to change. Drawback: it
   silently contradicts the reasoning §6.3 gives for `cut_thickness`, and it makes a printed wall a
   function of the airframe rather than of the printer.
3. **Split them by what they are.** Scale `plate_thickness` because it is structural, and hold the
   three flange dimensions fixed because they are a joint fit — `flange_inset` is already unscaled by
   §6.3, so a flange whose inset is absolute and whose height scales is inconsistent. Benefit: answers
   each on its own merits rather than by category. Drawback: four values with three rules is harder to
   state and to check.
4. **Derive the thicknesses from the printer instead of from `U`** — `plate_thickness = n_layers ×
   layer_height`, the flanges from `extrusion_width`, the way `nose_flange_inset` is already
   `cowl_n_perimeters × extrusion_width + tolerance`. Benefit: puts a manufacturing dimension under
   the manufacturing parameters, where the existing precedent already sits, and it stops being a swept
   axis at all. Drawback: the largest change of the four, and it removes the ability to sweep them.

**Recommendation**

**Alternative 4**, and the reason is that the values are untuned. A derivation removes the need to
tune them: `plate_thickness = n_layers × layer_height` and the flange section from
`extrusion_width` are numbers that follow from the printer rather than numbers somebody has to pick
eight times and keep consistent.

**Decision**

**Resolution note (2026-09-21).** Alternative 2 — all four values stay in the per-`U` table
and scale with `U`, as the current derivation already does. The reasoning: `plate_thickness`,
`plate_flange_width`, `plate_flange_height` and `nose_flange_height` are ordinary swept
dimensions, the same class as every other geometric quantity `nose_size_variants.csv` varies by
`U` (e.g. `plate_diam`) — not manufacturing tolerances in the sense §6.3 uses for
`cut_thickness`/`tolerance`/`flange_inset`, which stay fixed regardless of `U` because they are
properties of the slicer rather than the airframe. That rejects alternative 1 (hold all four
fixed, treating them as tolerances) and alternative 3 (split them, treating the flange
dimensions as a fixed joint fit while only `plate_thickness` scales) on the same grounds — all
four are being decided together, as the same kind of thing. Alternative 4 (derive them from
`n_layers`/`extrusion_width`, removing them from the sweep table entirely) is rejected because
that is the opposite of what "table values like other sweep parameters" asks for.

**Rationale**

| `U` | `plate_thickness` | `plate_flange_width` | `plate_flange_height` | `nose_flange_height` |
|---|---|---|---|---|
| 0.5 | 0.4 | 1.2 | 0.6 | 0.6 |
| 1 | 0.8 | 2.0 | 1.0 | 1.0 |
| 2 | 1.6 | 4.0 | 2.0 | 2.0 |
| 4 | **3.2** | **8.0** | **4.0** | **4.0** |

All four are millimeters. `plate_thickness` is the nose plate's thickness — the plate is a flat
printed disc that closes the nose and carries the flange the tip plugs into. `plate_flange_width`
and `plate_flange_height` are that flange's section; `nose_flange_height` is the matching flange
on the tip.

**These are placeholders.** Recorded 2026-09-01: the per-`U` values were generated by plain
linear scaling when the sweep was set up, and were never tuned against a print or a load case.
The file has carried them unchanged since it was first committed on 2026-08-04. They are not a
decision that these dimensions scale, and the archive's fixed values are not a decision that
they do not — the question below is open on its merits.

**These read as manufacturing dimensions, not airframe dimensions.** At a 0.2 mm layer height,
0.8 mm is four layers and 3.2 mm is sixteen. §6.3 already establishes that
`buttress.cut_thickness` is deliberately absolute and does **not** scale, on the grounds that it
is a slicer tolerance and *a tolerance has no business tracking the airframe*; the same section
lists `tolerance` and `flange_inset` as unscaled for the same reason. It does not mention these
four, so the existing documentation neither confirms nor contradicts scaling them.

**The pre-migration sweep held all four fixed.** Read from the generated drivers it rendered
from, `variant_output_original/U_4.0/nose/U_4.0__nose_plate.stl.scad` calls
`nose_plate(plate_diam = 240.0, plate_flange_height = 1.0, plate_flange_width = 2,
plate_thickness = 0.8)` — `plate_diam` scaled from 60 to 240 while the other three stayed at
their `U` = 1 values. The tip driver does the same with `nose_flange_height = 1.0`. So the
archive and the current derivation disagree, and one of them is wrong.

**What the two readings give at `U` = 4:**

| | scaled (sweep) | fixed (archive) |
|---|---|---|
| plate volume | 184 542 mm³ | 38 669 mm³ |
| plate z-extent | 11.200 mm | 2.800 mm |
| tip z-extent | 28.000 mm | 25.000 mm |

A factor of 4.8 in the plate's material.

**No backend comparison can detect this.** `compare_backends.py` renders both engines from the
same `derived_cowl_parameters()` result, so a parameter that scales when it should not produces
two engines agreeing exactly on the wrong part. Measured 2026-09-01, FreeCAD and OpenSCAD agree
on the `U` = 4 plate to **2.0e-05** — inside `TOL_EXACT` — while building the 3.2 mm version.
The comparison validates the port; it never validates the parameters. That is why this question
survived a backend compare and needs answering separately.

**Caveats**

**What this does not settle.** The four values already in the table are still the untuned
linear placeholders this item's own investigation found — generated by plain scaling when the
sweep was set up in 2026-08, never checked against a print or a load case. Deciding that they
*should* scale as ordinary table values is not the same as deciding the rate they scale at;
tuning the actual numbers against a print or a load case is separate, unstarted work.

**Withdrawn 2026-09-21: this did not settle anything that needed settling.** An earlier version
of this note claimed the committed archive (`variant_output_original/...`, which holds all four
fixed at their `U` = 1 values) needed regenerating against the scaling table before it could be
used to check the nose plate or the nose tip at any `U` other than 1. That claim was never
checked against what actually verifies the port: `compare_backends.py` (IP-FC-13) renders both
engines fresh, at the same current parameters, every time it runs — measured 2026-09-01, and
nothing in this codebase reads `variant_output_original` at all. It is a one-time, hand-inspected
snapshot from 2025-09-22 with no role in any live check, so nothing about this resolution
requires it to change, and it should not be touched — it also predates the current sweep's
filename convention entirely (a separate fact, unrelated to this OQ, discovered and reverted
2026-09-21 after `variant_output_original` was briefly and wrongly modified).

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW19 — The rib at an inclined buttress cut is thicker than the rib everywhere else — RESOLVED 2026-09-04

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Alternative 1**, and for a better reason than the one recommended. The recommendation rested
on the cost of re-rendering the tail. The actual reason is that the two terms are measured in
different frames because they are two different kinds of dimension:

- **The thickness of the OML cut is fixed regardless of orientation.** `buttress_cut_thickness`
  is a property of the cut — 0.1 mm normal to the cut's own plane, whichever way that plane
  faces. It is not a function of the cut's angle, and there is nothing in the model to change.
- **The thickness of the perimeters is evaluated parallel to the build plate.** A perimeter is
  laid down by a nozzle travelling within a layer, so its width is an in-plane measurement by
  definition. That is the same fact that makes the interior a horizontal inset rather than a
  normal offset (§6.2, and [cowl_interior_surface.md](cowl_interior_surface.md) §9.2).

The rib is the two together, measured where the printer measures them — in the layer plane — so
its thickness is

    2 · n_p · w + t_cut / sin θ

with θ the angle between the cut plane and the layer plane. Every vertical cut has θ = 90°,
which returns the familiar 1.3 mm; the tail's 30° diagonals give 1.4 mm. **θ is bounded away
from 0, where the expression diverges, by the design and not by the arithmetic:** a rib forms
because the perimeter walks into the notch and back out within a layer, a notch lying in the
layer plane offers no such path, and a horizontal rib would therefore come out malformed under
thin-wall perimeter slicing — so horizontal ribs are not used. Stated 2026-09-04 and recorded as
P4 in [cowl_interior_surface.md](cowl_interior_surface.md) §2, where it sits beside P1 for the same
reason: a horizontal surface leaves no wall, and a horizontal notch leaves no rib. **Nothing in the
geometry changes, and nothing was ever wrong with it.** OQ-DES-CW3's `2·w·n + t_cut` is the
θ = 90° case of this expression, not a rule the diagonals break.

**Rationale**

Alternatives 2, 3 and 4 are all rejected by the first clause: each of them scales the cut's
thickness by its orientation, which is precisely what a fixed cut thickness means not doing.

**Caveats**

**One thing this does not settle, kept here rather than reopened.** The diagonal rib's thickness
is a function of `top_diag_angle` — 1.4 mm at 30°, 1.59 mm at 15° — and nothing couples the two.
Under this resolution that is correct behavior rather than a defect, since the cut stays 0.1 mm
and a shallower layer plane simply cuts it wider. It does mean a shape parameter moves a
structural dimension with no note anywhere that it does, which is the same class of unenforced
coupling [OQ-DES-CW11](#open-questions) records for `overhang_angle_from_bed`.

**Where it is recorded**

**Nothing to implement.** `check_cowl_interior.in_plane_width` already derives the width from
the cut face's own normal as `t_cut / hypot(n_x, n_y)`, which is this expression and holds for a
cut at any orientation rather than only for rotation about one axis. The measured 1.3000 mm at
every axial notch and 1.4000 mm at every diagonal is the design being met, not tolerated.

### OQ-DES-CW20 — Where should the tail body's bilateral symmetry actually be enforced? — RESOLVED 2026-09-20

**Problem**

**Problem.** `cowl_tree.py`'s `_CowlShell.execute()` builds the tail's 11 buttress-cutting tools
(the notches that form the interior slicer rib) against the real body surface on one side of the
part's centerline plane, then obtains the other 11 by calling `Shape.mirror()` on that tool
geometry directly (`cowl_tree.py:263-267`), rather than re-deriving each cut against the body
surface on both sides independently. Mirroring a tool this way is only correct if the body it was
built against is exactly symmetric about that plane — if it is not, the mirrored copy is built
against a geometrically incorrect stand-in for the real far-side surface.

**Alternatives**

1. **Fix only at the exact source, once IP-FC-138 identifies it.** Apply the half-fused-with-
   its-own-mirror pattern at that one specific step and nowhere else. Benefit: the smallest possible
   change. Drawback: depends entirely on IP-FC-138 finding one identifiable step.
2. **Add a defensive re-symmetrization of `body` itself inside `cowl_tree.py`, immediately before
   it is used to build the first-side buttress tools, regardless of where upstream asymmetry
   originates.** Benefit: works even if IP-FC-138 cannot localize a single source. Drawback: an extra
   half-fused-with-its-own-mirror boolean on every build, cost not yet measured (though the existing
   `_symmetrize_y()` step is already known to be cheap relative to the interior surface fit).
3. **Both:** fix the identified source (once IP-FC-138 finds it) and keep a defensive
   re-symmetrization at the point of use. Benefit: most robust against a second silent source of the
   same kind — `repair_closure()` was suspected and cleared once already, so a next candidate is
   plausible. Drawback: does the work of both alternatives 1 and 2.

**Recommendation**

Alternative 3. The first attempt to enforce symmetry by construction here (`_symmetrize_y()`)
already proved insufficient once, and a boolean-kernel threshold effect — which IP-FC-137's own
investigation found governs whether this construction's rib cut succeeds at all — is exactly the
kind of thing that can be tipped by a vanishingly small geometric difference.

**Decision**

**Resolution: every cowl is built as one symmetry cell — the `y >= 0` half for the tail, one
octant for the nose — with every operation (the mask, the interior surface fit, the notch cuts,
the wall) performed entirely inside that cell, and mirroring applied exactly once, as the last
operation of the entire construction, to the finished wall. No full, mirrored body or other
full-part intermediate is ever constructed at any earlier step, for either cowl, by the same
shared mechanism.** See
[cowl_interior_surface.md §4.5](cowl_interior_surface.md#45-closing-the-solid) for the
construction itself, including why the finished wall's own mirror step has to sew rather than
fuse; this note records the decision and why weaker alternatives do not hold.

**Rationale**

Two weaker alternatives were tried first and rejected by measurement, not by argument. Making the
tail's un-notched body exactly symmetric before fitting anything (`lower_sym`, fused with its own
mirror — the same pattern `_symmetrize_y()` already uses elsewhere) left the `U` = 0.7 rib-cut
residue completely unchanged and made `U` = 0.5's worse, because the surface fit itself was still
computed as one continuous 360° loop through a body that is only a cell topologically. Cutting the
cell's own notches and then mirror-fusing the resulting *cavity* fixed `U` = 0.7 completely, but
at `U` = 0.5 the fuse of the two mirrored cavity halves failed outright on a near-tangency sliver
at the seam, and a different boolean API (`generalFuse`) only moved the same failure one step
further downstream, to the final wall cut. Both alternatives are a boolean between two shapes that
had each already been carried out to a full or reconstructed part — exactly the class of operation
the resolution above forbids, whether or not the inputs were themselves exactly symmetric.

**The raw body's own measured asymmetry, once independent of this resolution, is now confirmed
not to exist.** `body_symmetry_check.py` had measured the tail's un-notched, axially-masked body
(`lower`) as asymmetric by 0.4485/1.236/3.621 mm³ at `U` = 0.5/0.7/1.0, even though it descends
from `_symmetrize_y()`'s exactly-symmetric output — tracking that to ground was
[IP-FC-138](../implementation/freecad_migration.md). Rebuilding `lower` through the current
pipeline at those same three `U` and re-measuring, both by the original whole-solid method and by
a face-level check sampling every OML-derived face's interior against its mirror, found it
exactly symmetric (`0.000000` mm) by both methods at all three points — the original figures do
not reproduce against the code as it stands, most likely fixed as a side effect of the
`oml_blank.py` work done since. The construction above never depended on `lower`'s symmetry
either way, so this was always independent of the resolution here, not a prerequisite for it.

Only the tail was ever affected by the residue defect the two weaker alternatives were tried
against. The nose builds its OML by mirroring one octant three times and was audited directly
(`nose_symmetry_check.py`, `nose_diagonal_check.py`) at exactly 0.000000 mm about all three planes
it uses; it gets the same construction discipline for its interior-shell pass regardless, because
sharing one mechanism between both cowls — never a special case for the tail alone — is itself
part of this resolution.

**Caveats**

None.

**Where it is recorded**

**Implementation status, verification numbers, and the defects found while building this are
tracked in the implementation plan, not here** — see
[freecad_migration.md IP-FC-139](../implementation/freecad_migration.md) (the construction itself,
including a wrong-order mistake found and corrected on 2026-09-21 after the first implementation
mirrored the cavity rather than the wall), [IP-FC-140](../implementation/freecad_migration.md) (the
partition-slip measurement question, resolved) and
[IP-FC-141](../implementation/freecad_migration.md) (the disconnected-cavity defects, resolved).
This note records the decision; it is not the place to look for whether a given build currently
passes.

### OQ-DES-CW21 — The finished wall reads thinner than tolerance near the tail's diagonal buttresses at large `U` — RESOLVED 2026-09-25

**Problem**

**Direction chosen, 2026-09-24: alternative 2 — investigate the mechanism directly, then fix the
construction, per the recommendation's own scoping.** Not yet resolved: choosing this direction
settles which path to pursue, not the underlying technical question. This entry stays open until
the investigation actually determines whether the thinning is a genuine, physical consequence of
the construction method or a fixable artifact, and either fixes it or settles on a fallback (the
investigation itself is tracked in [IP-FC-143](../implementation/freecad_migration.md), which
carries the concrete steps and will record what they find).

**Alternatives**

1.  ~~**Bound the affected `U` range per cowl kind, the same way IP-FC-137's now-retired `MIN_U`
   bounded the tail's low end.**~~ **Rejected, 2026-09-25, on standing project policy**: a `U` range
   restriction is acceptable only for an actual geometric constraint, and that can only occur at the
   minimum `U` -- already verified feasible at `U` = 0.5, so no further restriction at the low end is
   warranted either. A wall thinning that only crosses tolerance at large `U` is a construction
   failure to fix, not evidence the part's valid domain should shrink; bounding `U` to work around it
   is not an acceptable substitute for fixing it.
2. **Investigate the mechanism directly, then fix the construction.** *Investigation done,
   2026-09-25 -- see the Progress note above.* The "numerical artifact" branch this alternative
   originally considered (a tolerance or algorithm change to `RIB_CUT_FUZZ`/`RIB_FACETS`) is ruled
   out: neither constant moves the thinning. Benefit: addresses the actual defect rather than working
   around its symptom. Drawback: real implementation cost -- likely a second refinement pass added to
   `cavity()` after the rib cut, on a construction that already takes minutes per build at large `U`.
3. **Widen the wall tolerance specifically for stations inside a shallow-angle notch's span,
   leaving it absolute everywhere else.** Accepts the thinning as a known, bounded property of the
   shallow-angle case rather than either bounding `U` or fixing the construction. Benefit: no
   construction change. Drawback: directly contradicts this project's own stated reasoning for why the
   wall tolerance is absolute rather than scaled ([cowl_interior_surface.md §5](
   cowl_interior_surface.md#the-tolerance-and-why-it-is-absolute)) — a wall this much thinner than
   nominal is still physically thinner, regardless of where it sits.

**Recommendation**

**, updated 2026-09-25.** The distinguishing step this recommendation originally called for is done
(see the Progress note above): the thinning is a genuine geometric consequence, not a numerical
artifact, and alternative 1 is rejected outright on standing project policy (a `U` restriction is
only for an actual geometric constraint at the minimum `U`, already verified feasible, not a
stand-in for fixing a construction failure at the high end). Alternative 3 carries a version of the
same objection in its own drawback -- accepting the thinning by scoping the tolerance around it is
not fixing the construction failure either, only exempting one symptom of it from the check that
would otherwise catch it.

**Decision**

**Resolved, 2026-09-25: alternative 2.** The cowl's interior wall (nominal `t` =
`cowl_n_perimeters * extrusion_width`, 0.6 mm at the sheet's current values, held to an absolute
0.05 mm tolerance — [cowl_interior_surface.md §5](cowl_interior_surface.md#5-the-refinement-criterion))
was found reading thinner than tolerance at
the largest swept sizes: `tail_shell` `U` = 3.0 (0.053 mm thin) and `U` = 4.0 (0.150 mm thin), and
`nose_cowl_shell` `U` = 4.0 (0.052 mm thin), all at stations inside the tail's shallow-angle
(30°) diagonal buttress notches. Five direct measurements (full evidence and build-by-build
numbers in [IP-FC-143](../implementation/freecad_migration.md)) ruled out every numerical-artifact
candidate in turn — `RIB_CUT_FUZZ`, `RIB_FACETS`'s polygon approximation, a `_refine()` coverage
gap in the pre-rib surface fit, and cross-mirror rib-tool overlap at the tail's seam (a different
symptom on a different pair of tools, from the already-closed IP-FC-137) — and instead pinned the
effect precisely: at every flagged station, the wall's own worst point sits at the diagonal
buttress's own angular placement (`top_diag_angle` = 30°), where the smooth pre-rib surface
already measures clean (within 0.001–0.038 mm of nominal) but the rib cut removes measurably more
material than that offset predicts (0.015–0.053 mm short). **The mechanism is a real, bounded,
deterministic consequence of the dilated rib tool's own geometry meeting the smooth interior
surface at a shallow angle** — present, in miniature and under tolerance, at every `U` this
construction has ever built, not a defect introduced at large sizes.

**Chosen fix**: add a second convergence loop that measures the *finished*, rib-cut wall near a
notch boundary — not only the smooth pre-rib surface `cavity()` checks today — and refine against
that measurement until it also converges inside tolerance, closing the coverage gap this item
found. **Correction, 2026-09-26: this loop cannot live inside `cavity()` itself.** `cavity()` is
only ever given the un-notched cell (`body`), the correct reference for the pre-rib fit, but not
the finished wall's real exterior — that is the *notched* cell (`cowl_tree.pieces()`'s `cell_cut`),
which only `shell_solid()` holds, and only once it has already cut the cavity out of it. The second
loop belongs there, measured directly on `shell_solid()`'s own finished, cell-sized wall, not on a
`body`-derived exterior reference `cavity()` has no way to keep current with the rib cut. This is a
real algorithm change, not a constant retune, and is not yet designed or implemented; tracked
through to completion in [IP-FC-143](../implementation/freecad_migration.md).

**Rationale**

Bounding `U` (alternative 1) was rejected outright on standing project policy: a `U`-range
restriction is only acceptable for an actual geometric constraint, which can only occur at the
minimum `U` (already verified feasible at `U` = 0.5); a defect that only crosses tolerance at the
high end is a construction failure to fix, not grounds to shrink the part's declared valid domain.
Scoping the tolerance (alternative 3) carries the same objection in its own drawback — exempting
the symptom from the check is not fixing the failure either.

**Caveats**

**Second correction, 2026-10-05: the chosen fix stands, but this item's scope statement and the
quality of its evidence do not.** Three things were found while answering
[OQ-DES-CW26](#open-questions), and none of them changes the decision — alternative 2, investigate
the mechanism and fix the construction, is still the right direction and still the work
IP-FC-143 tracks. What they change is what this item claims.

*The title and framing are wrong about `U`.* This item is recorded as the wall reading thin "at the
high end of the swept `U` range", resolved on the basis that `U` = 0.5 through 2.5 read clean. They
read clean against a 0.05 mm acceptance tolerance, and the acceptance tolerance on a wall *thickness*
is **0.01 mm** — `cowl_interior.WALL_TOL`, split out from `TAU` under IP-FC-149, because the slicer's
decision to lay a single spiral-vase perimeter at all is near-binary in the measured thickness. At
0.01 mm the same construction reads thin at **22 of 24 stations on `tail_shell` at `U` = 1** and at 2
of 24 on `nose_cowl_shell` at `U` = 1. The condition is not confined to large `U`; it was below the
threshold everywhere else.

*The twelve-station sample was hiding failures at this item's own tolerance.* Re-run at 24 stations,
`tail_shell` at `U` = 1 fails **three** stations against `TAU` = 0.05 mm — the figure this item was
resolved against — while the 12-station default reports the same build `OK`.

*But the magnitudes this item quotes come from a measure that does not converge, so they are lower
bounds and not settled deviations.* `wall_thickness`'s nearest-point minimum was still falling at
3840 samples at 17 of 24 stations on both kinds
([cowl_interior_surface.md §6.1](cowl_interior_surface.md)).

*Settled 2026-10-10, and the thinning is real and larger than this item recorded.* An instrument was
screened against closed-form ground truth and shown to converge, and all 28 saved soak walls were
re-measured with it
([cowl_interior_surface.md §6.4](cowl_interior_surface.md#64-which-measure-reads-the-wall-and-what-it-says-the-wall-is)).
Of the six `tail_shell` walls measurable at every station, **none meets `WALL_TOL`**: they read
0.0135 to 0.0469 mm, three to five times over. An interim reading in this paragraph — that the
converged area-based mean gave 0.0033 mm at this build's worst station, *inside* `WALL_TOL` — is
superseded, because a mean cannot see a local thin spot.

**This paragraph also briefly carried figures of 0.1514 and 0.2136 mm, and those are withdrawn.**
They came from discretizing each section at a fixed 1 440 samples, which scales to 1.45 mm between
samples at `U` = 4 on a 0.6 mm wall; at a fixed 0.125 mm spacing the same walls read 0.0469 and
0.0347 mm ([§6.6](cowl_interior_surface.md#66-sampling-density-a-fixed-sample-count-on-a-part-that-scales)).
So this item's own 0.053 mm and 0.150 mm figures were of the right order after all, and the
`U` = 3.0 figure in particular is close to the 0.0469 mm now measured.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW22 — The post-cut refinement loop's per-round re-scan makes real convergence unaffordably slow — RESOLVED 2026-09-27

**Problem**

[OQ-DES-CW21](#open-questions)
decided that `cavity()` (or, per that item's later correction, `shell_solid()`) needs a second
refinement pass: after the rib cut, measure the *finished* wall's own thickness near every notch
(buttress-tool) boundary and, wherever it reads thinner than the tolerance τ = 0.05 mm, insert an
extra station into the smooth-surface fit and redo the cut, repeating up to a bounded number of
rounds (`POST_CUT_ROUNDS` = 6) before giving up. A first working implementation of this pass exists
in [cowl_interior.py](../../src/Fuselage/freecad/cowl_interior.py), and it is correct: on
`tail_shell` at `U` = 1.0 — a build every earlier step of the IP-FC-143 investigation had treated
as clean — it found a genuine 0.0621 mm deficit and converged it to 0.0493 mm over six rounds; on
`U` = 3.0 (the item's original target) it was still converging when the build that was measuring it
had to be killed after 9.5 hours.

**Alternatives**

1. **Restrict each round's re-scan to a local window around that round's own insertions.** Round 0
   still scans the full patch (uniform baseline plus edge-focused points). Benefit: directly targets
   the measured cost driver (re-scanning unchanged regions). Drawback: measured on one station, one
   build (`tail_shell` `U` = 1.0) — not yet confirmed to generalize to a station nearer a patch
   boundary (where `_lid`/`_side_caps` interact with the fit differently) or to the nose's octant cell
   (two construction planes rather than one).
2. **Reduce `POST_CUT_ROUNDS` and/or the scan's density, accepting coarser convergence.** Keep the
   existing full-patch re-scan, but cap the rounds lower (e.g. 2–3) or coarsen the scan spacing, so a
   slow-converging case raises `Unconverged` sooner rather than running for hours. Benefit: minimal
   code change. Drawback: does not establish that the real target cases (`U` = 3.0, 4.0 on both cowl
   kinds) actually converge inside a lower round budget — IP-FC-143's own uniformly-tightened-`tau`
   test found the worst station barely moved even under much finer sampling, so a lower round cap
   could simply make every target case raise `Unconverged` instead of shipping a thin wall, which is
   safe but does not close the coverage gap OQ-DES-CW21 exists to close.
3. **Front-load station placement using the notch topology already read for the edge-focused
   scan.** Instead of discovering needed stations one bisection at a time, insert every station the
   notch topology suggests will be needed directly into round 0's fit, trading a bigger round-0 scan
   for fewer total rounds. Benefit: could converge in one or two rounds instead of six, if the
   up-front guess is good. Drawback: the amount of up-front insertion actually needed is not yet known
   — guessing too many stations pays the cost anyway.
4. **Decouple this check from every routine build; run it as a separate, offline verification or
   soak step.** `cavity()`/`shell_solid()` would build without the second pass. Benefit: removes the
   cost from every routine build entirely. Drawback: reopens, at the mechanism level, the same
   build-time-cost question
   [OQ-DES-CW21](#open-questions)'s
   own alternative 1 raised and this project rejected outright as standing policy — not because
   bounding `U` is at issue here, but because it moves a known, fixable construction defect from
   "caught before the part ships" back to "caught later, if someone remembers to run the separate
   check," which is the same shape of deferral regardless of what triggers it.

**Recommendation**

Alternative 1, at a ±15–20 mm window. It addresses the actual, measured cost driver — re-scanning
regions nothing changed in — directly, rather than trading away the convergence quality alternative
2 would give up, or relying on an unmeasured prediction the way alternative 3 would; and unlike
when this question was first raised, the window width is no longer a guess — it is sized from a
direct measurement of how far one bisected insertion's effect on the finished wall actually reaches
(see alternative 1's own entry above).

**Decision**

**Resolved, 2026-09-27: alternatives 1 and 3, combined.** IP-FC-143's post-cut refinement pass
(decided by [OQ-DES-CW21](#open-questions))
re-scans the entire patch on every one of up to six rounds, which was invisible while every case
tested converged in round 0 but cost 9.5 hours without finishing once real convergence (`tail_shell`
`U` = 1.0 and `U` = 3.0) was actually exercised. Round 1 onward will instead only re-check a
±15–20 mm window around that round's own insertions — sized from a direct measurement of how far
one properly-bisected insertion's effect on the finished wall actually reaches (decaying from
−0.023 to −0.024 mm within a millimeter of the insertion to at most ±0.0012 mm, 2.4 % of τ, beyond
20 mm) rather than assumed — combined with front-loading round 0 itself using the notch topology
already read for the edge-focused scan, to insert as many of the likely-needed stations as
possible before the bisection loop starts, trading a larger round-0 scan for fewer total rounds.

**Rationale**

**The combination was chosen over alternative 1 alone because the two are complementary, not
redundant**: windowing (alternative 1) cuts the cost of whatever rounds still run; front-loading
(alternative 3) aims to cut the number of rounds needed in the first place, and alternative 3's own
listed drawback — guessing too few stations still falls back on the existing bisection loop, and
that loop still needs to be cheap — is exactly what alternative 1 supplies. Alternative 2 (reduce
`POST_CUT_ROUNDS`/density) and alternative 4 (defer the check out of the build) remain rejected for
the reasons already recorded against them above.

**Caveats**

**Not yet implemented, and one open measurement remains from before this was decided**: alternative
1's window was measured on a single station on `tail_shell` `U` = 1.0 only, not yet confirmed to
generalize to a station near a patch boundary or to the nose's octant cell (two construction planes
rather than one); alternative 3's own up-front prediction accuracy (how well notch-edge proximity
alone predicts which stations end up needed) is likewise still unmeasured. Both remain open
implementation questions for IP-FC-143 to resolve with evidence as it proceeds, not blocking
conditions on starting the work.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW23 — `cavity()`'s post-cut check predicts the finished wall's thickness rather than measuring the real cut — WITHDRAWN 2026-10-10

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Why withdrawn**

**Withdrawn rather than resolved, because it was never a design question.** This item asked how to
handle "the resulting small residual gap" between pass 2's prediction and the real cut, and offered
four alternatives. It was flagging missing information and presenting it as a choice: no instrument
available could say how large the gap was, so none of the four alternatives could be scored, and
nothing about the item turned on preference. The information has since been gathered. It is recorded
in [cowl_interior_surface.md §6.4 and §6.5](cowl_interior_surface.md#64-which-measure-reads-the-wall-and-what-it-says-the-wall-is),
which is the design authority for both the instrument and what it reads, and the evidence trail this
item accumulated about the mechanism at `tail_shell` `U` = 3.0 is preserved there in full.

**The gap has now been measured, and it is small — so this item's own description of it was
accurate.** An intermediate version of this note, written earlier the same day, claimed the premise
was false and that the gap was a regime change of 0.11 to 0.17 mm above `U` = 2. **That was itself a
measurement artifact and is withdrawn**: it discretized each section at a fixed 1 440 samples, and a
cowl's perimeter scales with `U` while its wall stays an absolute 0.6 mm, so the spacing that bought
was 0.30 mm at `U` = 1 and 1.45 mm at `U` = 4. Re-measured at a fixed 0.125 mm circumferential
spacing, refined until the reading settled
([cowl_interior_surface.md §6.6](cowl_interior_surface.md#66-sampling-density-a-fixed-sample-count-on-a-part-that-scales)):

| build | pass 2's predicted thinness | the real wall, refined | shortfall |
| --- | --- | --- | --- |
| `tail_shell` `U` = 1.0 | 0.0481 mm | 0.0286 mm | none — the prediction is conservative |
| `tail_shell` `U` = 3.0 | 0.0430 mm | 0.0469 mm | **0.0039 mm** |
| `tail_shell` `U` = 4.0 | 0.0393 mm | 0.0347 mm | none — the prediction is conservative |

**So the residual is at most about half of `WALL_TOL`, and pass 2's prediction tracks the part
closely.** This item's original characterization — a gap "present everywhere at a roughly
±0.01-0.04 mm scale", not a rare defect a smarter check could target — is consistent with that, and
its mean absolute 0.0121 mm was the right order even though the instrument behind it was unsound.
What was never available until now is the *size* of the gap measured by something trustworthy, which
is exactly why the item could not be scored and why it was missing information rather than a choice.

**The four alternatives, as they now stand.** None is adopted, because the finding is not a menu.

1. *Rely on the external `wall_thickness()` check as the authoritative gate.* **This is what the
   evidence supports, with one repair owed first.** The gap it would be accepting is at most
   0.0039 mm, and alternatives 3 and 4 are measured ineffective against it. But the check as written
   is not yet trustworthy at large `U`: `AROUND` is a fixed 240 inner samples, which on a
   `tail_shell` section at `U` = 4 is 8.7 mm apart — fourteen times the 0.6 mm wall — so its readings
   above `U` = 2 are unsound in either direction. Replacing that count with an arc-length spacing,
   the way `cowl_interior.check_samples` already does at `CHECK_ARC` = 0.20 mm, is the prerequisite.
   The separate concern that its nearest-point minimum cuts across concave corners is real and is
   what selected the corner-excluded measure in
   [§6.4](cowl_interior_surface.md#64-which-measure-reads-the-wall-and-what-it-says-the-wall-is);
   on a `nose_cowl_shell` wall the two differ by about 0.03 mm even at fine sampling.
2. *Characterize the gap further.* Done, and it is what closed this item.
3. *Perform the real boolean cut inside the post-cut loop.* Measured and ineffective: one insertion
   at the most favourable station closed 3 % of the deficit, at roughly 45 % more cost per round.
   Now plainly not worth it, since the gap being chased is 0.0039 mm.
4. *Tighten the candidate surface's own resolution.* Relies on the same station-insertion mechanism
   as 3 and inherits the same weak coupling — insertion moves the real wall by about 1/14 of what it
   moves the prediction.

The measurements that ruled out 3 and 4 are unaffected by any change of instrument, since both work
by station insertion and that coupling is weak whichever measure reads the result.

**What is now known.** Pass 2's prediction tracks the real wall to within 0.0039 mm at every `U`
measured, so the quantity it converges is very nearly the quantity that matters. An intermediate
version of this note claimed pass 2 "breaks above `U` = 2" and that no tightening of τ could help;
both statements came from the withdrawn fixed-count readings and neither holds.

**The one real finding left is about τ, not about this item's gap.** Properly sampled, every
`tail_shell` wall's worst station reads 0.028 to 0.048 mm thin — three to five times `WALL_TOL`,
consistently across `U` — while pass 2 stops at τ = 0.05 mm and the walls come out just inside it.
The wall is about as thin as the criterion permits, which is a binding criterion rather than a
construction defect, and exactly what τ's own note says it is by design.

**Whether tightening τ yields a compliant wall was a measurement, and it has been taken — with
opposite answers on the two kinds.** `freecad/tau_study.py` builds one part at several τ and
measures each resulting wall. A `nose_cowl_shell` at `U` = 4 becomes compliant at τ = 0.02 for 14 %
more build time. A `tail_shell` at `U` = 0.5 does not improve at all — pass 2's worst gap reads
0.0601 mm at τ = 0.05, 0.02 and 0.01 alike — and then raises `Unconverged` at both tightened values,
against `cavity`'s 64-station patch budget rather than `POST_CUT_ROUNDS`. **So on a tail the
criterion is not what binds**, and the sentence above is a nose statement. What binds a tail is the
residual's own mechanism (IP-WTM-26), which station insertion is now measured not to reach. The
decision this leaves is OQ-DES-CW28; it is in any case not this item's subject, which was how to
handle the prediction-versus-real gap.

**One earlier worry is retired.** This note previously flagged that the `U` = 4 readings sat at or
above the 0.19 mm a severed section ring was once misreported as a thickness at, so the walls might
be broken rather than thin. Measured directly: every station of every tail wall examined is a
healthy annulus, and the readings are 0.028 to 0.048 mm rather than 0.19 mm. They are thin walls.

Nothing here is bounded by a `U` limit, and per the standing rule it must not be — the floor once
retired from `cowl_tail_shell` was `MIN_U` = 0.8, at the opposite end, and a `U` limit is justified
only at a geometric floor and never to dodge a construction defect. The defect that remains is not
`U`-specific in any case: it is present at `U` = 1 at the same magnitude.

### OQ-DES-CW24 — `shell_solid()`'s cut can sever the cell wall, and neither metric built to predict it does so — RESOLVED 2026-10-04

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Closed as recommended: alternatives 2 and 3 adopted now, alternative 4 scheduled behind them,
alternative 1 not adopted on its own.**

**2 — the fit's station seeding is fixed.** `MIN_INTERVAL` is tied to `t` rather than fixed at
0.20 mm; the per-patch union of seed stations and notch edges gains the separation filter it has
never had; and the "do not subdivide a short interval" guard is separated from the "do not measure
it" behavior the same condition currently produces. Rationale: this is the only change backed by a
controlled before/after test, it costs no accuracy (worst wall error 0.0496 mm either way, 30 rows
against 36, 416.9 s against 539.8 s), and it has a mechanism behind it rather than a correlation —
a displacement δ at a station whose neighbor is `h` away enters the C² system as δ/h, which is 11
at the real `h` = 0.0009 mm. Design:
[cowl_interior_surface.md §4.1 and §5](cowl_interior_surface.md). Work item: IP-FC-144.

**3 — Metric B is retired; Metric A is re-scoped.** Metric B compares each tool's distance to the
*surface* and never the tools' positions, so it cannot represent crowding at all: at the station
the crowding argument was built on, the three tools it ranks as crowded have their nearest points
87.7-176.9 mm apart on a 300 mm part, and the real dilated tools' largest pairwise overlap is 0.59 %
of the smaller tool against the ~40 % that produced IP-FC-137's synthetic pathology. It is removed
rather than given a cutoff, because no cutoff on a quantity with no geometric meaning is sound.
Metric A stays opt-in and flag-only at 0.01 mm as a rib-cut clearance diagnostic, with its
wall-thickness description withdrawn — it spans a factor of 2.5 where the real wall spans 4.9 %, and
the orderings disagree. Work item: IP-FC-147.

**4 — the remaining mechanism is to be characterized before any further check is designed.**
`z` = -294.1530 is still unexplained. This item proposed three predictors — absolute clearance,
crowding ratio, row spacing — and testing refuted all three, which is why no fourth is to be
designed before the mechanism is known. Work item: IP-FC-146.

**Rationale**

**1 was not adopted on its own** because the 0.03 mm sign-reversed "silent result" from an earlier
round has never been retested, and it is the only claim of a failure the existing checks would not
catch. Reproducing or withdrawing it is IP-FC-145.

**Caveats**

- Both reproduced failures *are* caught by `shell_solid()`'s existing solid-count and partition
  checks, and no variation of a real design parameter has ever produced one. This closure assumes
  that remains true; it is not a finding that the construction is robust.
- Whether the row-nudge probe corresponds to anything a real build can do is **not established**
  ([cowl_interior_surface.md §6.2](cowl_interior_surface.md)). If it does not, the severity of this
  whole item drops substantially.
- Metric A's final disposition was not settled here. It became
  [OQ-DES-CW25](#open-questions),
  closed 2026-10-25: Metric A is retired, because the clearance it reports is zero at every station
  by construction.

**Where it is recorded**

**Where this item's design content now lives.** It had been carrying construction and verification
design inline, which is not where authoritative design belongs:
[§4.1](cowl_interior_surface.md) station spacing and the floor;
[§4.4](cowl_interior_surface.md) the continuity the fit imposes as built, and what displacing one
row actually does; [§5](cowl_interior_surface.md) the refinement blind spot;
[§6](cowl_interior_surface.md) the construction-integrity checks;
[§6.1](cowl_interior_surface.md) measurement cautions;
[§6.2](cowl_interior_surface.md) the row-nudge probe and its validity domain;
[§7](cowl_interior_surface.md) the failure itself, with the rendered evidence.

### OQ-DES-CW25 — Metric A measures a clearance that does not exist — RESOLVED 2026-10-25

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Resolved as recommended: alternative 3. Metric A is retired and the `clearance_check` path is
removed.** The code change is scheduled as IP-FC-155 and is not done yet; this entry records the
decision, not its implementation.

**Rationale**

**What the question was.** Metric A is the in-plane clearance, at a sampled station, between the
fitted interior surface's cross-section and the nearest *dilated* buttress tool's cross-section.
`clearance_margin_scan` reported it and flagged any station under `CLEARANCE_MARGIN_MM` = 0.01 mm.
The item originally asked a narrower question — whether the reported minimum lands on the tool's
cut floor, the only face that bounds the finished wall, or on a flank, which bounds nothing.

**What settled it.** The narrow question was measured by IP-FC-148: on both kinds, zero of the
fifteen flagged minima land on a cut floor. But the decisive measurement is simpler and came last.
§4.2 forms a rib by cutting `dilate(B, t)` out of the cavity, so a tool that does any work must
overlap the cavity; overlapping regions have crossing boundaries; crossing boundaries have no
clearance between them. Censused 2026-10-24 over the whole 40 mm axial run of `nose_cowl_shell`'s
tool at `U` = 1, in 0.25 mm steps: of the 160 stations where both have a section, **160 cross and
0 are apart**.

So the quantity is identically zero wherever it can be evaluated. Every non-zero figure Metric A
has reported is error, and because the true value is zero at every station, every station is under
the threshold — the fifteen the scan names are simply the fifteen where its own arithmetic error
was smallest. A second measurement shows those figures are also arbitrary: the scan samples 200
points on one outline against a 400-chord approximation of the other, so it cannot return zero, and
varying only that sampling moves one station's figure from 0.000081 to 0.216 mm, crossing the
0.01 mm line in both directions. [cowl_interior_surface.md §6.3](cowl_interior_surface.md#63-rib-cut-clearance-what-the-scan-measures-and-what-it-does-not)
is the authority on both, and `clearance_sheet.py`'s `_run_census` reproduces the census.

**Rationale for retiring rather than repairing or replacing.** Repairing the sampling is not an
option: a correctly sampled Metric A would report 0.000000 mm at every station, which is true and
useless. Retiring it costs no coverage — `clearance_check` is opt-in and off by default, while
every build gates the wall on `worst_finished` against `WALL_TOL` = 0.01 mm, which this does not
touch. This is the same ground [OQ-DES-CW24](#open-questions) retired Metric B on — *no cutoff on
a quantity with no geometric meaning is sound* — now with a census behind it rather than an
argument.

**Caveats**

- **Alternative 4 is not foreclosed, but it is a separate question.** A direct cut-floor-to-outer-
  surface measurement is the quantity the metric was reaching for, and §6.3.2 identifies the cut
  floor as the only face that bounds the wall. It is not adopted here because it has to answer
  what it would add over the `WALL_TOL` gate that already runs on every build, and because its
  original wording — measure `wall_thickness()` "at the same stations" — is no longer available:
  those stations are where Metric A's error was smallest, so inheriting them inherits the defect.
  [OQ-DES-CW26](#open-questions) is where the case for such a measurement belongs, since a wall
  0.19 mm thin passes every check the construction has.
- **The census is complete for `nose_cowl_shell`, which has one tool.** `tail_shell`'s eleven have
  not been censused station-by-station; its fifteen flagged stations are all `crossing` or
  `engulfed`, which is consistent, but that is a sample rather than a census.
- **The §6.3 figures and text are kept**, and now document a retired metric. They are the record of
  why it went.
- **IP-FC-154 is superseded by this**, since it repaired the engagement sampling inside the scan
  being removed.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW26 — The rib cut can break the wall's section ring; which checks catch it — RESOLVED 2026-10-28

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Resolved 2026-10-28, on alternative 2: run the annulus identity on the finished wall's own
sections at build time.** At each checked station, slice the mirrored wall and hand the wires to
`Part.makeFace(wires, 'Part::FaceMakerBullseye')` — one face with two wires is a continuous ring,
several one-wire faces mean it is broken into that many arcs.

**Rationale**

**The rationale, and it is narrower than it was when this question was opened.** This item was
built on a wall with a 93 mm hole in it passing all five construction checks with no exception
raised — measured on `tail_shell` at `U` = 3.0 on 2026-10-04. **That premise no longer holds.**
Re-run on 2026-10-28 at the same station, on the same unfiltered 32-station set, δ = 0.030 mm makes
section 5's post-cut pass report the wall closed to 0.0001 mm and the build **raises**. So the
failure is reproducible and the silence is not, and alternative 2 is no longer the only thing that
would notice. It is adopted on what survives that:

- **It names the failure.** The existing catcher raises `Unconverged` — a convergence criterion
  reporting that more stations did not help. A reader gets "section 5's second pass wanted more
  than 64 stations", not "the wall has a hole in it", and a build that fails unintelligibly is one
  somebody will try to force through.
- **It does not depend on the gap being large.** The existing catcher fired because a hole drives
  the finished-wall gap to `t` itself, 0.5999 of 0.600, far above `TAU` = 0.05 mm. A break leaving
  that minimum inside `TAU` would pass it. One closed loop or two is a topological fact, whatever
  the break's width.
- **It is cheap and uncalibrated**: 0.6 s on a slice already being paid for, an identity with no
  threshold to tune per `U`, and it tests the property that makes the part a shell, so it catches
  any break rather than this one.

**Caveats**

**Caveats attached to the choice.** It does not measure thickness, so it would not catch a uniform
thinning — that is `_finished_wall_gap`'s job and is
[OQ-DES-CW29](#open-questions)'s and [OQ-DES-CW33](#open-questions)'s question, not this one. A
slot's end cap may legitimately break the annulus at some stations, so the false-positive rate
across both kinds and the swept `U` range must be surveyed before it can refuse a build. And this
is cheap insurance against a specific gap in a catcher that already works, not the difference
between catching and shipping a broken part — it should be funded as the former.

**What remains open, and is not this question.** Whether an unperturbed build can reach the severed
state is still unproven rather than disproven — every occurrence comes from the row-nudge probe, and
the dose series displaces one notch edge of 27 per configuration. The tail's 242 interaction *walls*
are unbuilt, at about 42 hours. Large-`U` interactions are untested. And *where* along `z` the
finished wall closes is unrecorded, which `worst_finished_z` now carries. Those are
[IP-FC-146](../implementation/freecad_migration.md#work-items), and the build-time check itself is
[IP-FC-152](../implementation/freecad_migration.md#work-items).

**Where it is recorded**

**What was established while answering it**, all of which lives in the body rather than here:

- The failure's own characterization, the dose series and the 93 mm ring-length shortfall:
  [cowl_interior_surface.md §7.1](cowl_interior_surface.md#71-the-cut-can-break-the-walls-section-ring-and-nothing-catches-it).
- **The mechanism, identified 2026-10-28: the rib cut, not the fit.** At δ = 0.030 the fit leaves
  0.367073 mm of wall while the finished rib-cut wall closes to 0.0001 mm, so the cut removes what
  the fit left, and the step is inside `cavity` rather than among `shell_solid`'s three booleans.
  [§4.4](cowl_interior_surface.md#44-the-surface).
- **How the displacement travels**: the fit is an interpolation, so a one-row nudge is amplified by
  1 / an adjacent station pair's gap, verified against the kernel to 0.997–0.999 and corroborated
  on real geometry at a gain of 7.62 mm per mm against the floored set's 1.4719. [§4.4].
- **Reachability, searched on four axes and empty on all of them**: 1 704 dense stations across the
  twelve `U`-varying corpus walls, 1 638 across 36 single-input walls, 3 612 across 86 two-input
  walls on the nose, and 336 acceptance-grid readings — every station a healthy annulus. The
  per-wall table is
  [wall_thickness_measure.md](../implementation/wall_thickness_measure.md#the-whole-corpus-at-1-mm-and-what-it-took-to-be-worth-running-ip-wtm-40).
- **The seeding axis, closed across 266 tail configurations**: all 242 two-row combinations plus 23
  single-row cases seed the same single station pair, 0.0003433 mm between the same two stations,
  so no design input moves the crowding the amplification needs.
  [§4.1](cowl_interior_surface.md#41-stations).
- The annulus identity's own measured separation, 7 of 7 against 5 of 7, and its two limits:
  [§4.4](cowl_interior_surface.md#44-the-surface).

### OQ-DES-CW27 — A shape's triangulation is cached, so a repeated convergence run converges on nothing — OPEN

**Problem**

**Why volume is measured from a mesh.** The cowl solids are bounded by *B-spline surfaces*, smooth
curved surfaces defined by polynomials over a grid of control points. FreeCAD's geometry engine
(OpenCASCADE, the *kernel*) can report a solid's volume directly, but `Shape.Volume` is wrong by
0.16 to 0.24 % on this project's cowl solids, the same order as the differences the reproducibility
work exists to detect. So volume is measured by *tessellating* the solid, approximating its surface
with flat triangles (*facets*), and summing the volume they enclose.

**The deflection.** How finely the solid is tessellated is set by a *deflection* δ (mm): the largest
distance between the true curved surface and the flat facet standing in for it (figure, panel A).
For a facet of chord $c$ across a surface of radius $R$, spanning an angle φ,

$$
\delta = R\left(1 - \cos\frac{\varphi}{2}\right) \approx \frac{c^2}{8R},
$$

so halving the deflection shortens each facet by a factor of about $\sqrt{2}$ and adds facets. A
smaller deflection gives a more accurate volume.

**The convergence run.** No single deflection is known in advance to be fine enough, so
`solid_measure.converged_volume` tessellates the same solid at successively smaller deflections,
`DEFLECTIONS_M`: 0.02, 0.005, 0.001 and 0.00025 mm. It stops when two successive volumes agree to
within a tolerance. That agreement is the evidence that the answer no longer depends on the
deflection. It returns the volume, the deflection it stopped at, and the facet count.

**The cache.** FreeCAD keeps a shape's tessellation on the shape object. `tessellate(d)` does not
re-mesh a shape that has already been meshed; it returns the mesh it already has, whatever `d` is
asked for. Measured 2026-10-06 on a cylinder of radius 5 mm and height 10 mm:

| Deflection requested | Facets, fresh shape | Facets, same shape asked again |
| --- | --- | --- |
| 0.02 mm | 500 | 5 024 |
| 0.005 mm | 1 672 | 5 024 |
| 0.001 mm | 5 024 | 5 024 |

**What goes wrong** (figure, panel B). The first run of `converged_volume` on a shape is sound. It
walks from coarse to fine, so each request is finer than what is cached, and the mesh really does
refine. **A second run on the same shape object is not sound.** Every deflection returns the same
cached mesh, so the first two volumes compared are identical to the last digit. Convergence is
declared at once, and the function reports `DEFLECTIONS_M[1]`, 0.005 mm, the coarsest comparison
it made, as the deflection at which the measurement converged. The mesh it actually measured is the
0.001 mm one left by the earlier run.

![the deflection of one flat facet, and two convergence runs on the same shape: the first refining at each rung, the second returning the cached mesh and stopping at once](img/cowl_oq/cached_mesh.svg)

**A worked example.** The cylinder's exact volume is $\pi \times 5^2 \times 10$ = 785.398163 mm³.
Call one returns 785.394893 mm³, 0.0033 mm³ ($4.2 \times 10^{-6}$) low, at a reported deflection of
0.001 mm and 5 024 facets. Call two returns the same 785.394893 mm³ and 5 024 facets, but at a
reported 0.005 mm. The sharpest form is with a tolerance of 0, which no mesh can ever satisfy: the
first call raises `NotConverged` and the identical second call succeeds.

**What is and is not wrong.** The volume returned is the finest mesh's and is therefore the right
number. The error is in the reported deflection and in the *claim* that a convergence was observed.
Nothing shipped is affected. `soak_cowl_shell.py`, the only production caller that measures volume,
uses `mesh_volume` at one fixed deflection on a freshly built shape, and `converged_volume` was
measured and rejected for that soak in September on cost grounds (787 s for the cheapest case). The
exposure is to any future caller that measures the same shape twice; to `converged_difference`,
which walks the deflections over two shapes the same way; and to `check_solid_measure.py`, whose
convergence assertions are only valid in the order they happen to run.

**How it was found.** Porting `check_solid_measure.py` to pytest under IP-GB-20. The ported test
asserted the refusal at a tolerance of 0 twice in a loop on one cylinder, to check that a remote
exception is the same class each time, and the second call did not raise.

*Re-posed 2026-12-25: rewritten to stand alone, with B-spline surfaces, the kernel and the
deflection defined, a figure of a facet's deflection and of the two runs, a worked example against
the cylinder's exact volume, and the ladder's name corrected to `DEFLECTIONS_M`, as the code now has
it. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Document it and require a fresh shape.** Add the caution to the measurement-cautions list,
   state in `converged_volume`'s docstring that it must be given a shape that has not been
   tessellated, and have the tests build a fresh shape per convergence run. *Benefits.* no code
   change, no cost on any build, and the constraint is honest about what the kernel does.
   *Drawbacks.* a silent wrong answer remains one mistake away, and the mistake is invisible —
   nothing raises, and the returned volume looks right. *Prerequisites.* none.
2. **Copy the shape before each deflection.** `Shape.copy()` yields an untessellated shape, so each
   deflection would mesh from scratch. *Benefits.* `converged_volume` becomes correct for any
   caller with no constraint to remember. *Drawbacks.* a copy of a real cowl wall is not free, and
   this would add one copy per deflection rung to a measurement already rejected for the soak on
   cost; the copy cost on a 2 464-face wall has not been measured. *Prerequisites.* measure
   `Shape.copy()` on a real `tail_shell` wall at `U` = 1 and 4.
3. **Detect the cache instead of defeating it.** Compare the triangle count against the previous
   rung and raise if it did not change when a finer deflection was requested. *Benefits.* cheap —
   one integer comparison — and turns a silent wrong claim into a named failure; it also catches
   the genuine case where a shape is already as fine as the kernel will make it. *Drawbacks.* makes
   `converged_volume` refuse a reused shape rather than measure it, so a caller still has to supply
   a fresh one; it reports the problem without solving it. *Prerequisites.* none.
4. **Ask FreeCAD to drop the cached mesh.** If a supported call clears a shape's triangulation,
   calling it per rung would be cheaper than a copy. *Benefits.* correctness without the copy cost.
   *Drawbacks.* no such call is known to be exposed in FreeCAD's Python API; it may not exist.
   *Prerequisites.* establish whether one exists in 1.1.3.

**Recommendation**

**Alternative 3, with alternative 1's documentation alongside it.** The cheapest change that
removes the silent failure is to make the function refuse what it cannot measure: a triangle count
that does not rise when the deflection falls is exactly the signature of the cache, costs one
comparison to detect, and converts a wrong convergence claim into a named error. Pairing it with
the documented constraint means a caller is told what to do, not only that something is wrong.

Alternative 2 is the only one that makes the function correct for any caller, and it is the right
answer if `Shape.copy()` turns out to be cheap on a real wall — but that is unmeasured, and this
function was already rejected for the soak on cost, so adding per-rung copies without measuring
them first would be the wrong order. Alternative 4 would dominate 2 if the call exists; nobody has
checked. Alternative 1 alone is not enough, because the failure is silent and the returned volume
looks correct.

### OQ-DES-CW28 — The fit converges to five times looser than the tolerance the wall must meet — OPEN

**Problem**

**What is built.** A cowl is printed upright, one horizontal layer at a time, as a single wall one
extrusion wide: $t$ = 0.6 mm, one perimeter of a 0.6 mm extrusion, in *spiral-vase* mode. Its outer
surface is the *OML* (outer mold line), with *notches* cut into it where the buttress ribs go. Both
cowl cells get their inside by the same construction
([cowl_interior_surface.md](cowl_interior_surface.md) §4), drawn in panel A of the figure:

1. At a set of heights up the part, the *stations*, the OML's cross-section is *eroded*: shrunk
   inward by $t$ in the layer plane.
2. A smooth interior surface is fitted through the eroded sections.
3. The *ribs*, each notch grown by $t$, are taken out of the cavity the smooth surface encloses.
   What is left between the notched exterior and the cavity is the finished wall.

Every size scales with the unit size $U$ except the wall, which is $t$ at every $U$, since extrusion
width is a property of the printer, not of the airframe.

**The wall error, and the three checks** (figure, panel B). At sample points $p$ on the inside of the
wall, taken every `CHECK_ARC` along each section, the *wall error* is

$$
e(p) = \bigl|\,\text{distance from } p \text{ to the exterior} - t\,\bigr|,
$$

absolute because a wall too thick is a cavity that did not reach and a wall too thin will not print.
Three checks read the largest $e$ in turn:

- **Pass 1** measures the smooth interior against the OML. Wherever the error between two stations
  is over the *convergence criterion* `TAU` (τ) = 0.05 mm, it inserts a station midway and refits.
- **Pass 2** predicts the finished wall's error, measuring the candidate against the *notched*
  exterior, and inserts stations the same way until its prediction is within τ.
- **Acceptance** measures the real finished wall, after the ribs are cut, against the *acceptance
  tolerance* `WALL_TOL` = 0.01 mm. That tolerance is set by the slicer: a single perimeter that reads
  thin enough can be dropped altogether, which is a hole in the part rather than a thin spot.

![one layer of the wall beside a rib, with the OML, the notched exterior, the smooth fitted interior and the rib, and the three checks in order](img/cowl_oq/wall_checks.svg)

`TAU` being the looser of the two is deliberate: `cowl_interior.TAU`'s own note argues that a
convergence criterion "may be as loose as the construction's own budget allows", while the
acceptance tolerance is set by the part. **The measurement now shows what that costs.** A
construction that stops as soon as it is within 0.05 mm lands just within 0.05 mm, so the finished
walls (largest error, in millimeters) sit well outside 0.01 mm:

| Wall | `U` = 0.5 | 1.0 | 1.5 | 2.0 | 3.0 | 4.0 |
| --- | --- | --- | --- | --- | --- | --- |
| `nose_cowl_shell` | 0.00115 | 0.00310 | 0.00376 | 0.00504 | 0.00829 | **0.01403** |
| `tail_shell` | **0.01345** | **0.02862** | **0.04208** | **0.03449** | **0.04689** | **0.03468** |

Seven of the twelve walls are over `WALL_TOL` (bold): **every `tail_shell` at every `U`**, and the
nose at `U` = 4. The readings were taken every 0.125 mm around each section, on stations placed from
each wall's real height ([cowl_interior_surface.md](cowl_interior_surface.md) §6.4, §6.6, §6.7).
Pass 2's own prediction tracks them to within 0.0039 mm, so the construction is not mis-measuring its
own output: it is converging to the wrong number.

**On a nose, tightening `TAU` works** (a worked example). `freecad/tau_study.py` builds a part once
and then re-cuts its wall at each `TAU` ([cowl_interior_surface.md](cowl_interior_surface.md) §6.8).
On `nose_cowl_shell` at `U` = 4, the cheapest configuration that fails the tolerance:

| `TAU` | Fit rows | Real wall error | Stations over `WALL_TOL` | Build |
| --- | --- | --- | --- | --- |
| 0.05 (current) | 11 | 0.01403 mm | 2 of 12 | 117 s |
| 0.02 | 15 | 0.00378 mm | 0 of 12 | 133 s |
| 0.01 | 17 | 0.00187 mm | 0 of 12 | 138 s |

At `TAU` = 0.02 the wall complies, for four more station rows and 14 % more time, with five times
the margin at 0.01. Neither tightening raised `Unconverged` (the construction's refusal when it runs
out of rounds or stations), and neither used up the six rounds allowed.

**Re-measured 2026-10-14, further down: the nose has a limit too.** At `U` = 4, with `SEED_MAX`, the
most stations the fit may start from, raised to 24 so that it is not the limit:

| `TAU` | Stations | Pass 1's largest error | Real wall error |
| --- | --- | --- | --- |
| 0.02 | 28 | 0.00428 | 0.00268 mm |
| 0.01 | 28 | 0.00428 | 0.00268 mm |
| 0.004 | **63** | 0.00512 | 0.00268 mm |
| 0.002 | — | — | **`Unconverged`**, at 64 stations in one surface patch |

Three readings follow. **On a nose `TAU` is a two-position switch, not a dial.** 0.02 and 0.01 give
the identical build, and 0.004 gives 63 stations against 28 and the identical wall, so there is a
floor at 0.00268 mm that tightening does not pass. **Pass 1 cannot reach 0.004**: it stalls at 0.00512
with 63 stations, so neither pass converges to zero as stations are inserted. And **the limit of 64
stations in one surface patch stops a nose as well**, which matters for alternative 7 below: that
limit was recorded as the thing that refuses tails, and it is the construction's limit on both kinds.
(The 0.00378 mm in the table before was taken before this re-measurement, which reads 0.00393 mm for
the same configuration, 4 % more, and reads its 0.01403 mm baseline as 0.01530. The two sets are not
differenced anywhere, and each table is consistent within itself.)

**On a `tail_shell` it does not work at all, measured 2026-10-12 (IP-WTM-28).** `tail_shell` at
`U` = 0.5, the cheapest tail, one build and then one re-cut per criterion:

| `TAU` | Pass 1 stations | Pass 2's first-round error | Outcome | Real wall error | Over `WALL_TOL` | Re-cut |
| --- | --- | --- | --- | --- | --- | --- |
| 0.05 (current) | 19 | 0.0601 | converged | 0.01346 mm | 3 of 12 | 711 s |
| 0.02 | 20 | 0.0601 | **`Unconverged`** | — | — | 3 827 s |
| 0.01 | 23 | 0.0601 | **`Unconverged`** | — | — | 2 154 s |

Three things in that table matter more than the failure itself.

**Pass 2's error is the same at all three criteria**, 0.0601 mm to the four decimals the log prints,
while pass 1's own largest error falls from 0.0286 to 0.0122 to 0.0081 mm. Tightening the criterion
fivefold moved the smooth surface and left the finished wall where it was. So on a tail `TAU` is
**not the lever**, which is the reading this whole question was built on, now refuted for the kind
that actually fails.

**The failure is not the limit on rounds.** `POST_CUT_ROUNDS` = 6 is never reached. Both runs stop at
the construction's other limit, 64 stations in one surface patch, while applying round 3's and round
2's insertions: 20, 36, 62, then 94 stations at `TAU` = 0.02, and 23, 43, then 77 at 0.01. And where
the refiner wants to insert stations it increasingly cannot: 77 stations over the criterion at
`TAU` = 0.02 lie in intervals already at the 0.400 mm floor below which no interval is split, with
errors in the same 0.020 to 0.055 mm band as the residual itself.

**`TAU` and `WALL_TOL` are not thresholds on the same measure.** Pass 2 converges a plain minimum
distance, sampled every 0.20 mm (`CHECK_ARC`). Acceptance, in the "real wall error" columns above and
the table of twelve walls, uses `corner_excluded_min`, sampled every 0.125 mm: the same minimum but
leaving out samples beside a concave corner, where the nearest-point distance cuts across the corner
instead of through the wall. Those are the incumbent and the selected measure of OQ-DES-CW29, which is
itself open. On this wall they read **0.03794 and 0.01346 mm**, a factor of 2.81, so `TAU` =
`WALL_TOL` does not ask for a wall within 0.01 mm: it asks pass 2's measure to reach 0.01 mm. The
factor varies across the walls (2.81, 1.68, 1.15, 1.06, 0.92 and 1.13 at `U` = 0.5 to 4.0), and
**`U` = 0.5 is its worst case**, an unlucky coincidence rather than a choice: that `U` was picked for
costing 727 s.

**That confound has since been removed, and the conclusion survives it (IP-WTM-44).** The same study
on `tail_shell` at `U` = 2.0, where the two measures read 1.10 times apart, so that `TAU` = 0.01
there asks for about 0.0091 mm by acceptance's measure rather than `U` = 0.5's 0.0036 mm. Both
tightened values raise `Unconverged` again, at the same 64-station limit, after 5 656 s and 1 799 s,
and pass 2's first-round error is again flat, 0.0481 mm at both against 0.0508 mm at `TAU` = 0.05.
**Pass 1 meanwhile converges to 0.0073 mm, within `WALL_TOL`, and the finished wall it hands over is
unchanged.** There is a structural reason, drawn in panel A: the two passes measure to *different
exteriors* by necessity. Pass 1 measures to the un-notched OML, since no notch exists when the
surface is fitted; pass 2 measures to the real notched exterior, which at one real thin station
diverges from the OML by 26.5 mm. Tightening `TAU` tightens a quantity measured from the OML, which is
not the quantity the part is held to ([cowl_interior_surface.md](cowl_interior_surface.md) §6.8,
§6.8.1).

**Measured station by station, that is more specific, and it is the strongest single datum here.**
Both exteriors were measured on one tail build with the same call and only the exterior swapped
(§6.8.2). At `tail_shell` `U` = 0.5's worst station, at height $z$ = −15.27863, the error measured
to the notched exterior is **0.06005 mm**, the figure that does not change with `TAU` and refuses the
build at 0.02 and 0.01. Measured to the OML at that same station it is **0.00175 mm**. *The fit is
accurate to under two thousandths of a millimeter exactly where pass 2 refuses to converge.* `TAU`
governs the fit, so there is nothing for it to improve there. Across that wall the choice of exterior
accounts for 106 of 114 stations over the tolerance; 8 remain over it with either, at 0.0103 to
0.0185 mm. On a `nose_cowl_shell` at `U` = 4.0 it accounts for **none** of 20, the two readings
agreeing to 0.00003 mm, so the two kinds' residuals are different things, measured rather than
inferred.

**`TAU` is not reachable from the document.** `cowl_tree._CowlShell.execute` calls `shell_solid`
without a `tau` argument, and the shell object has no `Tau` property, so every production build uses
the module's constant. Changing it is a one-line edit that applies to every part; making it per part
is a new property, a new column in the parameter sheets, and a migration for the existing ones.

**What this question is not.** It is not whether `WALL_TOL` is the right acceptance tolerance; that
is settled, and is a property of the slicer. It is not whether the residual has a cause worth
removing; it may, and that is [wall_thickness_measure.md](../implementation/wall_thickness_measure.md)
IP-WTM-26 and IP-WTM-36, on which alternative 5 below depends.

*Re-posed 2026-12-25: rewritten to stand alone, with the construction, the wall error, the three
checks, the stations, `Unconverged`, the patch limit and the corner-excluded measure defined, and a
figure of the wall beside a rib and of the checks in order. The question, the alternatives and the
measurements are unchanged.*

**Alternatives**

1. **Tie `TAU` to `WALL_TOL`** — set `TAU` = `WALL_TOL` = 0.01 mm, and keep them equal by
   construction so the fit converges to the tolerance the part must meet.
   *Benefits.* the only setting under which the construction can guarantee its own acceptance
   criterion rather than meeting it by luck; removes the standing inconsistency between the two
   thresholds; measured to give five times the margin on `nose_cowl_shell` at `U` = 4; one
   constant, no new plumbing.
   *Drawbacks.* **measured not to build, at two configurations.** On `tail_shell` at `U` = 0.5 it
   raises `Unconverged` after 2 154 s and at `U` = 2.0 after 1 799 s, both against the 64-station
   patch budget rather than the round budget, having moved pass 2's gap not at all either time.
   Adopting it as written would refuse every tail, which is a worse outcome than the thin wall it is
   meant to fix. It also equates thresholds on two different measures referenced to two different
   exteriors (see the problem statement), so even the compliance it appears to guarantee is not the
   compliance the gate tests.
   *Prerequisites.* to become viable again it needs whatever makes a tail converge — alternative 5
   or alternative 7 — not a further measurement of itself.

2. **Set `TAU` = 0.02 mm** — the loosest value measured to produce a compliant wall.
   *Benefits.* compliant on `nose_cowl_shell` at `U` = 4 at 14 % more build time.
   *Drawbacks.* **also measured not to build**, and it fails *more* expensively than alternative 1:
   `Unconverged` after 3 827 s on `tail_shell` at `U` = 0.5 and 5 656 s at `U` = 2.0, reaching round
   3 and round 2 respectively before exhausting the station budget. At `U` = 2.0 its worst gap also
   *rose* between those rounds, 0.0481 to 0.0514 mm, after 27 insertions. It is additionally still
   looser than the tolerance, so on the kinds where it does build it is a measured coincidence
   rather than a guarantee.
   *Prerequisites.* the same as alternative 1.

3. **Keep `TAU` = 0.05 mm and accept the walls as built** — record that the finished wall is within
   0.047 mm of nominal rather than 0.01 mm, and state the compliance claim at that figure.
   *Benefits.* no build-time cost; no risk to any configuration that currently converges; honest
   about what the construction delivers.
   *Drawbacks.* `WALL_TOL` exists because a single-perimeter spiral-vase wall can have its
   perimeter dropped, so accepting 0.047 mm is accepting that risk on every tail at every `U`,
   which is a print-reliability decision and not a documentation one. It would also leave the
   subsystem with an acceptance tolerance nothing is held to.
   *Prerequisites.* none to adopt; it would need a statement of what wall error the print
   actually tolerates, which no measurement in this project supplies.

4. **Make `TAU` adaptive** — keep the loose criterion for the bulk of the fit and tighten only
   where pass 2 measures a station over `WALL_TOL`.
   *Benefits.* pays the extra rows only where the wall needs them, which is the pattern pass 2
   already follows; it inserts stations selectively and re-scans a window around each insertion
   rather than re-scanning the patch. Potentially the cheapest route to full compliance on a tail.
   *Drawbacks.* a genuine code change to the refinement loop rather than a constant; the loop's
   bisection discipline is load-bearing (forcing a station at an arbitrary `z` was measured to make
   the finished wall 0.10–0.35 mm *worse* everywhere in the patch), so a second criterion
   interacting with it needs its own measurement; harder to reason about than one number.
   *Prerequisites.* none outstanding. Its prerequisite was alternative 1's or 2's measurement, to
   know whether a uniform tightening was affordable; that measurement is done and a uniform
   tightening does not build on a tail, so this alternative's complexity is no longer competing
   against a simpler setting that works. One caution the measurement adds: pass 2 already inserts
   selectively and that is precisely what failed, so "tighten only where pass 2 measures a station
   over `WALL_TOL`" has to mean something other than more insertion at the same places.

5. **Fix the mechanism instead of converging harder** — leave `TAU` alone and find what produces
   the residual, on the evidence that the nose's thinning is strictly monotonic in `U` (0.00115 to
   0.01403 mm over `U` = 0.5 to 4.0, a factor of 12.2 across a factor of 8) while the tail's is not
   monotonic at all and is twelve times the nose at `U` = 0.5. Two terms, one scaling and one not.
   *Benefits.* if the residual has a removable cause, every build gets compliant at no extra time
   cost, which no other alternative offers; the `U`-linear nose term is a specific, cheap lead and
   the nose is forty times cheaper to build than the tail.
   *Drawbacks.* the mechanism is not identified and five candidates are already refuted (chord sag,
   envelope merging, lateral-versus-normal offset, local curvature, rib proximity), as is a
   boundary-value error at the rib creases — so there is no estimate of how long this takes or
   whether it ends in a fix. It is not an alternative to choosing a `TAU` in the meantime.
   *Prerequisites.* IP-WTM-26 and IP-WTM-36.

6. **Expose `TAU` as a per-part property** — orthogonal to the value question: add `Tau` to the
   shell object and a column to the parameter sheets, so a configuration that needs a tighter
   criterion can have one without every part paying for it.
   *Benefits.* lets the expensive kinds and the cheap kinds differ; makes the criterion visible in
   the saved document rather than implicit in the module.
   *Drawbacks.* a new property, a new sheet column and a migration of the existing sheets, which
   the project's own sequencing rule keeps as a separate work item from the generator change that
   reads it; a per-part criterion is one more thing that can be set wrong silently, and the current
   single constant is at least uniform.
   *Prerequisites.* a decided value for the default, from one of 1–4.

7. **Raise the refiner's own limits** — `cavity`'s `budget` = 64 stations a patch and
   `MIN_INTERVAL` = 0.20 mm (a 0.400 mm subdivision floor) are what the tail actually hit, not
   `TAU`. Raise one or both, and a tighter `TAU` may simply converge.
   *Benefits.* the only alternative that attacks the measured failure rather than the symptom that
   led to it; both are constants; it would tell us whether a tight criterion is unreachable in
   principle on a tail or merely disallowed by two numbers chosen for a different situation.
   *Drawbacks.* the evidence that it would be enough is weak and points the other way, and `U` = 2.0
   strengthened that. 77 of the over-tolerance stations at `TAU` = 0.02 on the `U` = 0.5 build are
   already at the 0.400 mm floor and cannot be split at any budget; pass 2's worst gap did not move
   across a fivefold range of `TAU` at either configuration; and at `U` = 2.0 the gap **rose** from
   0.0481 to 0.0514 mm across a round that inserted 27 stations, which is the opposite of what a
   raised budget is supposed to buy. The station counts also diverge rather than settle — 30 → 57 →
   106 at `U` = 2.0 — so there is no visible ceiling to raise the budget to. Cost rises steeply:
   3 827 s and 5 656 s to reach the budget at `TAU` = 0.02 on the two tails, each round re-fitting
   and re-cutting. `MIN_INTERVAL` also has a geometric reason behind it rather than being a
   performance knob.
   **One addition, 2026-10-14, and it cuts both ways.** The 64-station budget is now measured to
   stop a **nose** as well — `TAU` = 0.002 at `U` = 4 raises `Unconverged` against it — so this is
   the construction's limit on both kinds rather than a tail pathology, which is the strongest thing
   yet said for attacking it. But the same run shows there would be nothing to collect: between
   `TAU` = 0.02 and 0.004 the nose's station count goes 28 to 63, a 2.25x increase well inside the
   budget, and the finished wall does not move at all. A budget raise buys stations, and on the kind
   where stations are affordable they are already measured not to help.
   *Prerequisites.* one run of `tau_study.py` on a tail with a raised budget, which is hours and
   may not terminate; bound it before starting it.

**Measured 2026-11-07: the nose's deficit is the fit's own error, almost one for one, across the
whole swept range — and that is not what the tail does.**

The nose shell was built and measured at all eight swept sizes, 24 stations each, 192 stations in
all, 21 minutes for the batch. Until now this check had only ever run at `U` = 1: it had no size
argument, and one was added (`check_cowl_interior.py --u=`) because neither this question nor
IP-FC-143 is about `U` = 1. Both figures below are in-plane and read at the same station set.

| `U` | fit's own worst wall error | finished wall deficit, selected measure | deficit / fit error | wall mm³ |
| --- | --- | --- | --- | --- |
| 0.5 | 0.0019 | 0.0011 (0.1× `WALL_TOL`) | 0.58 | 2 406.52 |
| 0.75 | 0.0032 | 0.0025 (0.2×) | 0.78 | 5 446.63 |
| 1.0 | 0.0037 | 0.0031 (0.3×) | 0.84 | 9 722.45 |
| 1.5 | 0.0051 | 0.0038 (0.4×) | 0.75 | 21 924.36 |
| 2.0 | 0.0067 | 0.0050 (0.5×) | 0.75 | 39 000.28 |
| 2.5 | 0.0086 | 0.0065 (0.7×) | 0.76 | 60 943.23 |
| 3.0 | 0.0100 | 0.0083 (0.8×) | 0.83 | 87 717.60 |
| 4.0 | 0.0153 | 0.0140 (1.4×) | 0.92 | 155 600.57 |

Three things in it are new.

**The deficit is monotone in `U` and crosses `WALL_TOL` between 3.0 and 4.0.** It was two isolated
points before — the nose at `U` = 4 and the tail at `U` = 0.5 — and a trend cannot be read from
two points at different kinds. Every size between is now measured, and the nose is compliant at
six of eight and non-compliant at `U` = 4 only, by the selected measure.

**The deficit is 0.58 to 0.92 of the error the fit itself reports, at every one of the eight
sizes.** That ratio does not drift and does not depend on `U`. On a nose, the finished wall is
essentially as thin as the fit was allowed to be and no thinner, so the mechanism downstream of
the fit — the erosion, the rib cut, the mirror — adds little or nothing to the deficit.

**That is the opposite of what IP-WTM-44 found on a tail**, and the disagreement is the useful
part. There, pass 1 converges to 0.0073 mm against the un-notched OML while the finished wall
stays at 0.0481 mm referenced to the notched one, which is why the recommendation above concludes
the tail's residual "lives in that difference and not in the fit". On the nose the residual *is*
the fit. **The two kinds have different dominant mechanisms**, which is the first mechanical
explanation for something this question already recorded as a bare fact: that tightening `TAU`
takes the nose at `U` = 4 from 0.01403 to 0.00378 mm while doing nothing measurable on a tail.
Alternatives 1 and 5 are therefore not competing accounts of one defect; each may be the right
answer for one kind.

**What this does not establish.** The magnitudes are in-plane and so understate the real deficit,
by a measured 2.9–7.0× on the fitted surface — see OQ-DES-CW33, which is open and blocks any claim
that an in-plane pass means a wall meets `WALL_TOL`. The ratio and the trend are between two
in-plane figures read at one station set, so they are self-consistent and are what this evidence
is for; the absolute column is not a compliance verdict. Nor is the nose's ratio shown to hold on
a tail — the tail is 20 to 80 minutes a build against the nose's 75 to 376 seconds, and that batch
has not been run.

**Recommendation**

**Alternative 5 is now the critical path, with alternative 3 as the honest interim and alternative 6
decidable independently. Alternative 1 is what should be adopted the moment a tail can reach it,
and today it cannot.**

The previous version of this recommendation chose alternative 1 outright and said it was not
decidable until IP-WTM-28 reported. It has reported, and it changed the answer. The structural
argument for alternative 1 is untouched — a convergence criterion looser than the acceptance
tolerance cannot guarantee the tolerance, it can only happen to meet it, and the corpus shows it
does not. But a setting that refuses to build every tail does not deliver that guarantee either; it
converts seven non-compliant walls into six absent ones. Alternative 1 remains the right
*destination* and is not currently a reachable setting.

What the measurement moved, and why:

- **Alternatives 1 and 2 are not adoptable as settings.** Both raise `Unconverged` on the cheapest
  tail. This is not a cost objection, which is what the question anticipated; it is a refusal.
- **Alternative 5 moves from an aspiration to the critical path**, which is exactly the branch the
  previous recommendation named for this outcome. Station insertion is now measured not to be a
  lever on the tail's residual — pass 2's gap is unchanged across a fivefold range of `TAU` at two
  separate configurations, and most of its thin stations are at the subdivision floor where it
  cannot split further. A mechanism that insertion cannot reach has to be removed rather than
  converged away. That is IP-WTM-26 and IP-WTM-36, and neither has a schedule. IP-WTM-44 also hands
  it a starting point it did not have: pass 1 converges to 0.0073 mm against the **un-notched OML**
  while the finished wall, referenced to the **notched** exterior, stays at 0.0481 mm, so the
  residual lives in that difference and not in the fit.
- **Alternative 3 is the honest description of the interim**, not a decision to stop. While 5 is
  open the project is shipping `TAU` = 0.05 and walls at 0.013–0.047 mm, and it should say so at
  that figure rather than imply a 0.01 mm wall. What it still lacks is a statement of what wall
  error the print actually tolerates; `WALL_TOL` is a slicer-risk threshold and nothing in this
  project has measured 0.047 mm to be safe. That is the part of alternative 3 that is a real
  decision and it is unchanged.
- **Alternative 7 is new and is cheap to rule out, not cheap to adopt.** The tail failed against
  `budget` and `MIN_INTERVAL`, not against `TAU` or the round count, so those two constants are
  worth naming; but the evidence that raising them would help is weak and points the other way.
- **Alternative 4 no longer competes against a simpler setting that works**, so its complexity is
  easier to justify than it was. Its own caution is that pass 2 is already selective, and being
  selective is what failed.

**One thing should be settled before this question is, and it is not a matter of taste.**
OQ-DES-CW29 decides which measure reads a wall. `TAU` is compared against one of them and
`WALL_TOL` against the other, and on `tail_shell` at `U` = 0.5 they differ by a factor of 2.81. Any
numeric relationship adopted between the two thresholds — and alternative 1 is exactly such a
relationship — means something different depending on how CW29 is answered. Answering CW29 first
costs nothing here, because none of the alternatives above becomes harder for having waited.

### OQ-DES-CW29 — Two wall-thickness measures now disagree about whether a nose cowl complies; which one gates? — OPEN

**Problem**

The cowl's printed wall is a fixed real-world dimension, `cowl_n_perimeters * extrusion_width`:
one perimeter of 0.600 mm at the parameter sheet's current values, at every unit size `U` (the
multiplier that scales the rest of the airframe). It is held to **`WALL_TOL` = 0.01 mm**. A cowl
prints in *spiral-vase* mode, one continuous perimeter per layer with no second wall behind it, so a
wall materially under that does not print thin, it prints open. The acceptance check
`check_cowl_interior.py` decides whether a finished build meets it, one horizontal *section* (the
cut through the part at one height, $z$) at a time, on twelve *stations* (heights) per wall. Each
section has an *outer contour*, the exterior, and an *inner contour*, the boundary of the cavity
(figure, panel A).

**Measuring that thickness turned out to be the hard part, and the project now has two answers.**

- The **incumbent** is a nearest-point minimum: discretize the section's inner and outer contours,
  and for each inner sample take the distance to the nearest point on the outer contour. It is what
  every figure this project has published was measured with. **It does not converge.** Measured on
  `nose_cowl_shell` at `U` = 1, it was still falling at 3 840 samples at 17 of 24 stations, drifting
  up to 0.0079 mm per doubling, because a nearest-point distance taken at a **concave corner**
  crosses the corner rather than the wall — and these sections have such a corner at every slot
  mouth.
- The **selected measure** is `wall_measure.candidates.corner_excluded_min`: the same nearest-point
  minimum, with every sample within 0.30 mm of a concave turn of the inner contour dropped. It was
  chosen against five pass/fail gates fixed in advance of any candidate being run
  ([wall_thickness_measure.md](../implementation/wall_thickness_measure.md)), and it passes all
  five where the incumbent fails the convergence gate.

A *concave turn* of the inner contour is a corner where the wall's material wraps around more than
half a turn: on these sections, where each rib's cheek meets the interior. Each rib is a buttress
slot 0.1 mm wide grown by the wall's 0.6 mm on each side, 1.3 mm wide in all. The *corner term* at a
station is how much thinner the incumbent reads there than the selected measure, the part of the
incumbent's reading that comes from the dropped samples.

![one layer at a rib, with the two concave turns of the inner contour and the 0.30 mm exclusion around each, and a wall seen from the side inclined to the layer plane, where the in-plane width is the normal thickness over the cosine of the incline](img/cowl_oq/wall_measures.svg)

As of IP-WTM-10 the gate computes **both, from one section, at one sampling** and prints them side
by side; the incumbent still decides pass or fail. **On a real `nose_cowl_shell` build, 2026-10-12,
they disagree about the verdict:**

| | worst reading under nominal | stations over `WALL_TOL` | verdict |
| --- | --- | --- | --- |
| incumbent | **0.0376 mm**, 3.8× tolerance | 9 of 12 | **fails** |
| selected | **0.0031 mm**, 0.3× tolerance | 0 of 12 | **passes** |

The two are not independent: the selected measure minimizes over a *subset* of the incumbent's own
samples, so it can never report more thinness, and the gate now checks that identity on every run.
The disagreement is therefore entirely accounted for by the excluded samples — 100 to 230 of about
3 000 per station, 3 to 7 % — which is to say **the incumbent's minimum on a nose sits at a concave
corner at nearly every station**, exactly where its own known defect lives. The corpus sweep found
the same split: on the nose the incumbent reads 0.027 to 0.039 mm where the selected measure reads
0.001 to 0.012, and at `tail_shell` `U` = 1.5 and 3.0 the two agree **exactly**.

**One generalization that used to sit here is withdrawn.** It said that on the tail the two measures
agree closely, so the tail's thin spot is not at a corner and no corner-based exclusion reaches it.
Measured directly on the saved `tail_shell` `U` = 0.5 wall on 2026-10-12, that is false for that
configuration: the incumbent reads 0.03663 mm against the selected measure's 0.01345, a factor of
2.7, with a corner term of 0.019 to 0.033 mm at nine of the twelve stations. The exact agreement at
`U` = 1.5 and 3.0 stands; what does not stand is treating it as a fact about the kind. The two
measures also do not have their worst stations in the same place on that wall — the incumbent's
worst is 89 % corner term, while the selected measure's worst has a corner term of 0.0002 mm and is
a genuine thin wall 6.7 mm from the nearest rib
([cowl_interior_surface.md](cowl_interior_surface.md) §6.8.1).

**So the decision changes a verdict only on the nose**, and there it changes it completely: a nose
cowl is either three to four times outside its wall tolerance or comfortably inside it, depending
on which measure is believed. Every tail exceeds `WALL_TOL` under both measures and is unaffected by
the choice, even where the two differ by a factor of 2.7.

**What makes this a decision rather than a measurement.** Both measures are now implemented,
tested, and run on real builds, so no further data settles them — the question is what the gate
should be *for*. Excluding corner samples is either removing an artifact of the measure or removing
the places a wall is genuinely thinnest, and the geometry cannot say which without a definition of
what "the wall thickness" means at a concave corner of a 0.6 mm wall. That is a design judgment
about the requirement, not a property of the part.

**There is now some direct evidence, and it runs one way.** `locate.criterion_split` reports, per
station, what each measure reads on one section at one sampling, which separates the corner
disagreement from the sampling difference. On the two `tail_shell` walls measured so far:

| | `U` = 0.5 | `U` = 2.0 |
| --- | --- | --- |
| corner term at the **selected** measure's own worst station | 0.0002 mm | **0.00000 mm** |
| corner term at the **incumbent's** own worst station | 0.0326 of 0.0366 (89 %) | 0.0221 of 0.0383 |

Where the selected measure reports the wall at its thinnest, both measures agree about that place.
Where the incumbent reports its own worst, it is usually reporting a corner. That does not answer
the definitional question — a corner reading could still be the thing the slicer cares about — but
it does mean the incumbent's *magnitude* is, at those stations, a measurement of a corner rather
than of a wall, which is the defect it was already known to have.

**An independent measure now reaches the selected measure's own figure, which bears on this
question's central worry.** The standing objection to alternative 2 is that the 0.30 mm exclusion
margin was chosen by screening rather than derived, so it might be discarding the places a wall is
genuinely thinnest. `candidates.outer_corner_excluded_min` approaches the same wall from the
opposite direction: it never looks at the inner contour, and instead drops samples whose nearest
point on the **outer** contour sits at a crease — which is what a notch face meeting the OML is. On
the saved `tail_shell` `U` = 0.5 wall, with 546 creases found and 2 852 samples dropped, so the test
demonstrably engaged:

| | worst reading | station |
| --- | --- | --- |
| incumbent | 0.03663 mm | `z` = -31.545 |
| selected (inner concave turns excluded) | **0.01345 mm** | `z` = -5.364 |
| outer creases excluded | **0.01345 mm** | `z` = -5.364 |

The two exclusions agree to 1e-5 mm at 7 of 12 stations, differ nowhere by more than 0.00065 mm, and
agree exactly on the worst reading and on which station it sits at. They are excluding the same
samples, and those samples are at notch junctions
([cowl_interior_surface.md](cowl_interior_surface.md) §6.8.2.1). That does not prove the material is
there — both measures are in-plane and the surfaces at a junction are inclined to the layer plane —
but it does mean the selected measure's exclusions are not arbitrary, which was the specific doubt
against them.

**That 3-D measurement now exists, and it changes the premise of this question: both measures are
optimistic where it matters.** `wall_measure.normal_distance` leaves the wall's inner boundary along
its own normal and bisects `Shape.isInside` for the depth of material
([cowl_interior_surface.md §6.8.2.2](cowl_interior_surface.md#6822-the-wall-measured-perpendicular-to-itself-and-the-two-populations-it-separates)).
On `tail_shell` at `U` = 0.5 it separates the 372 under-tolerance readings into two populations with
**opposite** biases:

* **348 of 372 sit on planar cut faces** — rib-slot cheeks — where the in-plane path runs across a
  slot mouth at 15–73° to the surface's own normal. Along their normals these read 0.68–3.0 mm and
  **none is confirmed thin**. The incumbent's worst figure on this wall, 0.56337 mm, is one of these,
  so it is an artifact — which supports this question's case against the incumbent.
* **24 of 372 sit on the fitted interior surface**, the only readings that are wall thicknesses, and
  **all 24 are confirmed thin and thinner than the plane said** — 0.50570 mm at the worst, against
  the in-plane 0.58655. Across four walls, 66 such readings were measured and **none** was
  exonerated. The surface is inclined 21.5–30.8° there, and the in-plane width $w$ and the normal
  thickness $n$ of a wall inclined by θ from upright satisfy

  $$
  w = \frac{n}{\cos\theta}
  $$

  (figure, panel B). That reproduces each in-plane figure to **0.0037 mm or better**: a
  trigonometric identity holding between a 2-D polyline minimum and a 3-D kernel bisection, so it is
  a cross-check and not one instrument agreeing with itself. At the worst reading, $n$ = 0.50570 mm
  and $w$ = 0.58655 mm give $\cos\theta$ = 0.862, θ = 30.4°, within the measured range of
  inclines.

So the real worst deficit on that wall is **0.0943 mm, 9.4× `WALL_TOL`**, where the incumbent reads
0.0135 mm at the same sample and the selected measure puts the wall's worst at 0.01345 mm. On a
`tail_shell` at `U` = 1.0 it is 0.0645 mm across 46 % of one station's circumference. **Both
candidates in this question understate the one defect that is real, by 2.9–7.0× and for the same
reason: they are in-plane and the wall is not.** Choosing between them remains a decision —
alternative 1's "no verdict changes" and alternative 2's "a nose becomes shippable" are unaffected —
but neither choice makes the gate able to see this. What the gate should do about it is OQ-DES-CW33.

**A caution about the agreement figures above.** The "two measures agree closely on the tail"
comparisons, including the 1.06x and 0.92x that made `U` = 2.0 and 3.0 look like clean tests, are
ratios of each measure's *maximum over the wall*. At `U` = 2.0 the three maxima fall at three
different stations, and underneath a 1.10x ratio the per-station corner term still runs 0.019 to
0.036 mm at eight of twelve stations. A ratio of maxima is not an instrument comparison; the
per-station split is.

**The convergence claim this question leans on is now measured on comparable evidence, 2026-10-25.**
Alternative 1's drawback and alternative 2's benefit both turn on one assertion — that the incumbent
does not converge and the selected measure does — and until now the two halves of that assertion came
from different experiments. The incumbent was rejected on a 24-station survey; the selected measure
passed its convergence gate at **one** station, `z` = -44.8421. A measure that settles at one station
is not thereby a converged instrument, so the comparison was not like for like.
`freecad/wall_convergence.py` puts both over the same 24 stations on `nose_cowl_shell` at `U` = 1, at
the same six sample spacings from 2.0 mm down to 0.0625 mm, counting a station settled when the
reading moves by 0.001 mm or less across the finest halving:

| measure | settles / stations |
| --- | --- |
| incumbent nearest-point minimum | **6 / 24** |
| selected corner-excluded minimum | **24 / 24** |

So the assertion holds, and it now holds within one experiment instead of across two. The worst
thinness the selected measure reports over those 24 stations is 0.003407 mm, a third of `WALL_TOL`,
so this wall would not be refused on its reading.

**This does not decide the question, and it is worth being exact about why.** Alternative 1 keeps the
incumbent gating on the ground that turning a failing verdict into a passing one cannot be undone
once a part is built, which is an argument about irreversibility rather than about convergence — so
closing the convergence gap does not touch it. The 0.30 mm exclusion margin is still a screened
constant, which is alternative 2's own stated drawback and what alternative 4 exists to measure. What
changes is narrower: the convergence argument for alternative 2 is no longer the weaker-evidenced
half of the comparison. The method and its own limits are in
[cowl_interior_surface.md §6.4](cowl_interior_surface.md#64-which-measure-reads-the-wall-and-what-it-says-the-wall-is);
the work is [wall_thickness_measure.md](../implementation/wall_thickness_measure.md) IP-WTM-50.

*Re-posed 2026-12-25: given the terms it uses (section, station, inner and outer contour, concave
turn, corner term, spiral-vase), a figure of the rib's section with the exclusion zones and of an
inclined wall, and the in-plane identity written out with a worked example. The question, the
alternatives and the measurements are unchanged.*

**Alternatives**

1. **Keep the incumbent gating and go on reporting both.** *Benefits.* no verdict changes, so
   nothing shipped today becomes acceptable by a change of instrument; preserves comparability with
   every figure recorded so far; the conservative reading, since the incumbent can only report more
   thinness. *Drawbacks.* the gate's verdict rests on a measure known not to converge, so a nose
   failure means "compliance is not demonstrated" rather than "the wall is this thin", and the gate
   cannot ever return a clean pass on a nose. It also leaves the project in the position of having
   selected a measure against pre-committed gates and then not used it. *Prerequisites.* none.
2. **Switch the gate to the selected measure, keeping the incumbent printed.** *Benefits.* the gate
   decides with the measure the screening selected, which is the only one of the two that
   converges; a nose build gets a verdict that means something. *Drawbacks.* it changes a failing
   nose into a passing one, which is a decision to ship on the strength of a 0.30 mm exclusion
   margin that was itself chosen by screening rather than derived from the slicer's behavior. If a
   genuine 0.03 mm thin spot does sit within 0.30 mm of a slot mouth, this gate will not see it.
   *Prerequisites.* none technically; in judgment, a reason to believe 0.30 mm is right.
3. **Gate on both: fail if either is over tolerance.** *Benefits.* no verdict loosens, and the gate
   gains the convergent measure's evidence without discarding the incumbent's. *Drawbacks.* given
   the subset identity, failing if *either* fails is arithmetically identical to alternative 1 —
   the incumbent is always the larger reading — so this is alternative 1 under a name that suggests
   more. Recorded because it is the obvious proposal and it is empty. *Prerequisites.* none.
4. **Gate on the selected measure but tighten the exclusion margin until the two agree, and report
   the margin at which they do.** *Benefits.* turns the 0.30 mm constant into a measured quantity
   rather than a screened one, and the margin at which a nose's verdict flips is itself a
   diagnostic — it says how far from a corner the thinning actually extends. *Drawbacks.* more work
   before any verdict changes, and it may find no margin that both excludes the artifact and keeps
   the thin spot, in which case the question returns unchanged. *Prerequisites.* a sweep of
   `reflex_margin_mm`, and it is cheaper than this entry first recorded — **no build at all.** The
   nose walls are already saved in the corpus and `freecad/criterion_check.py` reads them, at about
   24 s a station on a tail and less on a nose, so the sweep is minutes of machine time rather than
   a build.
5. **Resolve the definition first: measure what the wall actually is at a concave corner, and gate
   on that.** The in-plane nearest-point distance is one definition; the perpendicular distance to
   the outer contour along the inner contour's own normal is another, and the eroded-section
   construction defines a third — the wall *should* be the 2-D inset distance `t` by construction,
   which is the quantity §6 of the algorithm document is written around. *Benefits.* the only
   alternative that answers the question rather than choosing between two proxies for it; would
   also settle `WALL_TOL` compliance for the tail, which neither measure currently does.
   *Drawbacks.* the largest piece of work of the five, and the local-normal variant was already
   measured to oscillate by up to 0.0139 mm, so the third definition is the one with any promise
   and it is unbuilt. *Prerequisites.* a converged local thickness measure, which
   [cowl_interior_surface.md](cowl_interior_surface.md) §6.4 records as the standing open problem.
   **The measure selected on 2026-10-25 is converged and still does not meet this prerequisite**,
   which is worth stating because the two look like the same thing. It converges *by dropping the
   samples within 0.30 mm of a concave corner*, and this alternative is the question of what the
   wall is at that corner. A measure that declines to look there cannot answer it.
6. **Remove the cause instead and let the question lapse.** If the fit's convergence criterion is
   tightened (OQ-DES-CW28) and the residual's mechanism found (IP-WTM-26, IP-WTM-36), the wall may
   come out well inside tolerance on both measures, at which point which one gates stops mattering.
   *Benefits.* the only alternative that makes the disagreement irrelevant rather than adjudicated.
   *Drawbacks.* it is a bet on two unfinished investigations, and it does nothing for a build run
   today. **Half of its prerequisite has now reported, negatively:** IP-WTM-28 measured that
   tightening `TAU` does not improve a tail's wall at all and raises `Unconverged` at both 0.02 and
   0.01, so the cheap half of this bet is gone and what remains rests entirely on the two mechanism
   investigations. *Prerequisites.* OQ-DES-CW28 decided, and IP-WTM-26 or IP-WTM-36 delivering a
   mechanism — no longer IP-WTM-28, which has reported.

**Recommendation**

**Recommendation: alternative 1 for now, with alternative 4 as the work that makes alternative 2
decidable.**

Keep the incumbent gating, because changing a failing verdict to a passing one is the one move here
that cannot be undone by later evidence — a part built and printed on the strength of it is built.
The incumbent's non-convergence argues for distrusting its *magnitude*, not for preferring the
measure that reads smaller: a measure that cannot settle still establishes that *something* at those
stations reads 0.0376 mm under nominal, and the selected measure's answer to that is to stop looking
there. That may well be right, and alternative 4 is how it would be shown rather than assumed — the
margin at which the two verdicts meet is a number this project can measure in one build, and it
turns a screened constant into evidence.

Alternative 3 should be struck rather than considered: it is arithmetically identical to
alternative 1. Alternative 5 is the right long answer and remains the standing open problem;
nothing here should wait for it. Alternative 6 is worth preferring to all of this if OQ-DES-CW28's
decision happens to make the wall compliant on both measures, which would be the cleanest outcome
available and is not in this question's gift.

### OQ-DES-CW30 — The cavity's shell is open at one edge and every validity check passes it — OPEN

**Problem**

**Terms.** A solid in FreeCAD is bounded by a *shell*: a set of *faces*, the pieces of surface, joined
along *edges*, the curves where two faces meet. A shell encloses a volume only if it is *closed*: every
edge has a face on each side, so it borders exactly two faces (figure, panel A). An edge that borders
one face is an *open edge*, a place where the boundary has a gap, however narrow (panel B). A
*boolean* is a cut, union or intersection of two solids.

**What is checked.** Both cowl cells are built by cutting a fitted interior solid out of a blank whose
exterior carries the buttress notches. The intermediate result of that cut, the **cavity**, is
checked four ways by the construction. One of them is `Shape.isValid()`, FreeCAD's wrapper over the
geometry engine's (the *kernel's*) own shape checker. Every `tail_shell` build reports
`cavity closed: 1 solids, valid=True`.

**Measured 2026-10-12 on `tail_shell` at `U` = 0.5 (the unit size, the multiplier that scales the
airframe): that cavity has an open edge.** Counting, for each distinct edge, the faces it borders:
3 163 of its 3 164 edges border two faces, and exactly one borders a single face. It is 1.05867 mm long
and lies on a `SurfaceOfExtrusion` face, a surface swept by moving a curve along a straight line:
a wall of one of the *end overruns*, the fitted interior's two end faces extruded 1 mm outward
along the part's axis.

![a closed shell in which every edge borders two faces, and a shell in which a stretch of one edge borders only one face](img/cowl_oq/open_edge.svg)
 Four alternative explanations were tested and
all four are excluded: it is not a parameterization pole (it has length), not an artifact of the
measurement's own edge matching (the kernel's own query for the faces around an edge,
`ancestorsOfType`, independently reports one face), not
a stray face left beside the solid by a boolean (1 060 of 1 060 faces belong to a solid), and not a
periodic surface's closing seam (the surface is periodic in neither direction). The full evidence,
including two errors in the first version of the diagnosis, is
[cowl_interior_surface.md §6.9.1](cowl_interior_surface.md).

**So `isValid()` does not establish that a shape's shell is closed**, and the construction's
`valid=True` reads as a stronger guarantee than it is. That is the same class as §7.1's invalid
five-face sliver passing a volume check: a check that returns a reassuring answer about a question
it does not ask.

**What is not affected, and this is most of the practical weight.** The finished walls are clean.
All twelve distinct saved walls — both kinds at `U` = 0.5 through 4.0 — carry **zero** edge groups
not shared by exactly two faces, so whatever leaves this edge open is resolved by one of the steps
that follow (`_extend_across_cell`, `notched.cut(inside)`, `_strip_seam`, `mirror_across_cell`). No
shipped part is known to carry it, and the 1 704-station dense ring scan found no severed section
anywhere (OQ-DES-CW26).

**Why this is a decision and not simply a missing check.** Adding a closed-shell test to `cavity`
would **fail every `tail_shell` build today**, on configurations whose finished walls are sound by
every other measure. So the choice is not "should the construction be correct" but "what should it
refuse", and refusing a build that produces a good part has a real cost.

*Re-posed 2026-12-25: given its terms (shell, face, edge, closed, open edge, boolean, kernel, unit
size, extruded surface, end overrun), the closed-shell rule as a count with the measured numbers, and
a figure. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Record it and check nothing.** Document that `valid=True` on the cavity does not mean the shell
   is closed, and that one open edge is known and tolerated on the tail. *Benefits.* no build
   changes; honest about what the existing check establishes. *Drawbacks.* the open shell is then an
   accepted property with nothing watching it, so a *second* one — or one that does not get resolved
   downstream — would arrive unannounced. *Prerequisites.* none.
2. **Check the finished wall's shell instead of the cavity's.** Assert on the mirrored result, where
   the measurement says every wall is already clean. *Benefits.* tests the thing that matters, the
   part that gets printed, and passes on all twelve corpus walls today, so it can be added without
   failing anything. It would have caught the severed ring of OQ-DES-CW26 as well, since a break
   leaves free edges. *Drawbacks.* it does not localize the fault — a failure says the wall is open
   somewhere, with four candidate steps upstream and no indication which. *Prerequisites.* none;
   `boolean_edges.anomalous_edges` already does it on a saved wall and could run on a built one.
3. **Check the cavity's shell and fix whatever leaves the edge open.** *Benefits.* the only
   alternative that removes the defect rather than deciding how to live with it, and it would make
   `cavity`'s own diagnosis trustworthy at the step where the geometry is still simple enough to
   debug. *Drawbacks.* the cause is unknown and sits in the end-overrun extension, which is the part
   of the construction with the least test coverage; the work is open-ended, and until it lands the
   check cannot be enabled. *Prerequisites.* find the cause, starting from the one
   `SurfaceOfExtrusion` face and the 1.0587 mm edge.
4. **Check the cavity's shell but report rather than refuse.** Print the open-edge count in the
   build's own progress output, as `cavity` already does for rib residue and partition slip.
   *Benefits.* the fault becomes visible on every build, at the step where it arises, for the cost
   of a few seconds; nothing fails, so no sound part is rejected. *Drawbacks.* a reported-only check
   is one nobody is obliged to read, which is the drawback OQ-DES-CW26's alternative 4 carries too.
   *Prerequisites.* none.

**Recommendation**

**Recommendation: alternatives 4 and 2 together, and treat 3 as the real fix when someone has the
time for it.**

Report it at the cavity, where it arises and where it can be localized, and assert it on the finished
wall, where the property actually has to hold and where asserting it costs nothing today because
every corpus wall already passes. That pairing gives a check that can fail — on the artifact that
matters — and a diagnostic that says where to look when it does, without rejecting a single build
that currently produces a good part. Alternative 1 is too weak now that the open edge is known to
exist rather than suspected; alternative 3 is correct and should not block the other two, since
nothing about adding a report and a finished-wall assertion depends on knowing the cause.

A caveat on alternative 2 worth stating plainly: it passes on all twelve corpus walls, which vary in
`U` alone. That is the same coverage bound OQ-DES-CW26's dense scan has, and it means "passes today"
is a statement about one axis of the input space.

### OQ-DES-CW31 — The fit's axial seed is a fixed count, and it is why a large nose cowl fails its wall tolerance — OPEN

**Problem**

The cowl's interior surface is built by fitting a smooth surface through a stack of cross-sections
of the exterior, each *eroded* (shrunk inward by the wall's 0.6 mm), taken at heights along the
part's axis called **stations**, and then subtracting the buttress ribs from it. The fit is made
over one *patch*, a stretch of the part between two of its features; every current build has one.
How many stations a stretch starts with, its *seed*, is decided by `cowl_interior`'s `_seed`:

```
n = SEED_MAX if (z_hi_m - z_lo_m) >= SEED_LONG_M else SEED_MIN
```

with `SEED_MAX` = 6, `SEED_MIN` = 2 and `SEED_LONG_M` = 3.0 mm, spread evenly over the stretch from
$z_\text{lo}$ to $z_\text{hi}$. **That is a count, not a spacing.**
Any stretch longer than 3 mm gets six stations whether it is 22 mm long or 176 mm. A refinement pass
(*pass 1*) then bisects between them and stops as soon as the surface it predicts is within
`TAU` = 0.05 mm of the erosion, so a coarser start is accepted at a coarser resolution rather than
refined back to a fixed quality. A second pass (*pass 2*) checks the wall predicted after the ribs
are cut, against the notched exterior.

The cowls are generated across a unit size `U`, the multiplier that scales the airframe, and a
`nose_cowl_shell`'s single stretch runs
22 mm at `U` = 0.5 and 176 mm at `U` = 4.0 — eightfold. The printed wall is an absolute 0.600 mm at
every size, because it is `cowl_n_perimeters * extrusion_width` and extrusion width is a property of
the machine. So nothing here is supposed to scale with `U`, and the wall's error does
([cowl_interior_surface.md](cowl_interior_surface.md) §6.8.3):

| `U` | stretch | stations | axial spacing | finished wall error |
| --- | --- | --- | --- | --- |
| 0.5 | 22.00 mm | 10 | 2.44 mm | 0.00189 mm |
| 1.0 | 44.00 mm | 10 | 4.89 mm | 0.00370 mm |
| 2.0 | 88.00 mm | 11 | 8.80 mm | 0.00666 mm |
| 3.0 | 132.00 mm | 10 | 14.67 mm | 0.00997 mm |
| 4.0 | 176.00 mm | 11 | 17.60 mm | **0.01530 mm** |

The station count is 10 or 11 throughout while the spacing grows sevenfold. With $L$ the stretch's
length and $n$ its stations, the spacing is $s = L/(n - 1)$, and the error tracks it as

$$
e \approx 7.7 \times 10^{-4}\, s
$$

to within ±13 %, the mean of the five ratios $e/s$. As a worked example, at `U` = 4,
$s$ = 176/10 = 17.6 mm, and the rule gives 0.0135 mm against 0.0153 mm measured. It reaches
`WALL_TOL` at a spacing of about 13 mm.

![stations along a nose cowl's stretch at U = 0.5 and U = 4, the same count at seven times the spacing, and the finished wall error rising in proportion to the spacing, crossing the tolerance near 13 mm](img/cowl_oq/seed_spacing.svg)
 The acceptance tolerance on the finished wall is **`WALL_TOL` = 0.01 mm**,
set by what a slicer does with a too-thin perimeter: a cowl prints in spiral-vase mode as a single
0.6 mm perimeter with nothing behind it, so a wall materially under tolerance does not print thin,
it prints open. **`U` = 4.0 is the only `nose_cowl_shell` configuration that fails that tolerance,
and this is why.**

**The cause is confirmed by its converse, and the converse also bounds what fixing it buys.**
Holding `U` = 4.0 and raising `SEED_MAX` alone, with nothing else changed:

| `SEED_MAX` | stations | axial spacing | finished wall error | build |
| --- | --- | --- | --- | --- |
| 6 (current) | 11 | 17.60 mm | **0.01530 mm**, fails | 236 s |
| 12 | 15 | 12.57 mm | **0.00733 mm**, passes | 233 s |
| 24 | 26 | 7.04 mm | **0.00710 mm**, passes | 299 s |

So this is a real cause rather than a correlate: the failing configuration becomes compliant. But
the gain **saturates** — halving the spacing again from 12.57 to 7.04 mm buys 3 % — leaving the wall
near 0.0071 mm at `U` = 4 however much it is seeded.

**CORRECTION, 2026-10-14: that saturation is not a floor in the construction, it is `TAU`, and this
changes what the question is deciding.** `_refine` stops at the first subdivision inside `TAU`, so
once the seed is dense enough that the *as-seeded* fit already passes, bisection does nothing at all
and the accepted error stays wherever `TAU` permits. The `SEED_MAX` = 24 row above is that case: 26
seeded stations become 26 stations, with pass 1 pinned at 0.04991 immediately under `TAU` = 0.05.
Measured at `U` = 4 with both levers moved
([cowl_interior_surface.md §6.8.3](cowl_interior_surface.md#683-the-noses-u-trend-is-the-axial-seed-being-a-count-and-it-has-a-floor-underneath)):

| | `TAU` = 0.05 | `TAU` = 0.02 |
| --- | --- | --- |
| `SEED_MAX` = 6 (current) | 0.01530 mm, **fails** | **0.00393 mm**, 245 s |
| `SEED_MAX` = 24 | 0.00710 mm, 279 s | **0.00268 mm**, 319 s |

**Either lever alone makes the nose compliant**, and `TAU` = 0.02 does it without touching the seed
at all, for 19 s more build. `TAU` = 0.01 and 0.004 give the identical wall — `TAU` is a two-position
switch here, not a dial — and under it there is a genuine floor at **0.00268 mm**, 3.7x inside
`WALL_TOL`, which 63 stations reach no better than 28 do. `TAU` = 0.002 raises `Unconverged` against
the same 64-station budget that stops the tails. So the nose has no unexplained residual above
tolerance left, and IP-WTM-26 keeps only the `tail_shell`.

**CORRECTION, 2026-10-14: the cost objection below describes a construction that no longer exists.**
The 23-minute figure comes from `SEED_MAX`'s own note, which prices "a tail whose 59 feature stations
make 60 patches". `cavity` no longer patches that way: it computes its features from
`feature_stations(**body**, …)` — the un-notched blank, which carries no rib edges — where the
60-patch regime came from reading the *notches*. The code's comment at that line says so in the past
tense, "splitting at every rib end is what made the tail 60 patches", and **every current build of
both kinds reports `patch 1/1`**, confirmed on a real `tail_shell` and a real `nose_cowl_shell` log.
Generous seeding therefore costs one patch's seeding, not sixty.

**The tail figure this question named as its prerequisite is now measured, at `U` = 0.5 with nothing
else changed — and it answers both halves of the trade:**

| `SEED_MAX` | stations | pass 1's worst | finished wall | build |
| --- | --- | --- | --- | --- |
| 6 (current) | 19 | 0.02855 | **0.03794 mm** | 732 s |
| 24 | 33 | **0.00579 mm** | **0.03346 mm** | 970 s |

**The cost is 33 %** — 732 s to 970 s, against the 23 minutes a part this question was written
expecting. **The benefit is 12 %**, which leaves the tail 3.3x over `WALL_TOL` where the identical
change takes the nose from failing to passing. The nose figure for comparison is 23 %.

**The divergence between the two columns is the real result.** Pass 1 improves by a factor of 4.9 and
lands *inside* `WALL_TOL` at 0.00579 mm, while the finished wall moves by 1.13. The fitted surface
becomes five times more accurate and the wall does not follow — because the two passes measure out to
different exteriors, and 63 % of what pass 2 reads on a tail is taken at a notch junction
(OQ-DES-CW29, IP-WTM-45). So **generous seeding is affordable on both kinds and only fixes one**, and
the decision this question asks is no longer a build-time trade: it is whether to adopt a correct
seeding rule that makes the nose compliant while knowing it does nothing for the tail.

**Why this was thought to be a decision and not just a fix, and what is left of that.** `SEED_MAX`'s
own note records the cost of being generous as **23 minutes a part** on a tail whose 59 feature
stations make 60 patches, and a seed expressed as a spacing would give a 176 mm nose stretch about 25
stations and a 0.5 mm tail patch two — the behavior wanted — so the worry was the interaction of a
per-patch spacing with 60 short patches. **Both halves of that worry are now gone:** there are no
longer 60 patches (every build is `patch 1/1`, the note being stale), and the tail cost is measured
at 33 %. What is left is not a build-time trade at all. It is that adopting any of these changes
every build of both kinds, so **every recorded wall figure in this subsystem is superseded and the
corpus needs re-measuring** — which is IP-WTM-46, and is the real price. The numbers above remain
**one kind at one `U`** on the nose plus one tail configuration.

**One addition since this question was written: the lever is not nose-only.** IP-WTM-30 measured the
same direction on a `tail_shell` at `U` = 0.5: Spearman's rho (a rank correlation, +1 when one
quantity always rises with the other, 0 when they are unrelated) of +0.556 on the incumbent measure
and +0.599 on the crease-excluded one, against the spacing between fit rows, so the tail also reads thinner where its rows are
further apart, and every interval under 1.7 mm reads under 0.0031 mm. That makes alternative 1
relevant to both kinds rather than a nose fix, and it also means the tail's build-time cost is the
real unknown rather than an incidental one.

*Re-posed 2026-12-25: given its terms (erosion, patch, seed, pass 1 and 2, unit size, Spearman's
rho), the spacing rule and the error's proportion to it written out with a worked example, a figure
of the stations and of the error against spacing, and the constant's name corrected to `SEED_LONG_M`,
as the code now has it. The question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Express the seed as an axial spacing** — replace `SEED_MAX` with a `SEED_ARC` in millimeters
   and derive the count, clamped to `SEED_MIN` and a new ceiling, exactly as `FIT_ARC` and
   `CHECK_ARC` already do for the circumferential directions.
   *Benefits.* removes the `U` dependence at its source, so the construction's accuracy stops being
   a function of part size; makes the nose compliant at every `U` measured; consistent with the two
   constants beside it, which are already spacings, so it removes an inconsistency rather than
   adding a special case. *Drawbacks.* changes every build of both kinds, so every recorded wall
   figure in this subsystem is superseded and the corpus needs re-measuring (IP-WTM-46) — which is
   now the only real cost, since the 60-patch warning is stale and the tail price is measured at
   33 %; the right spacing is a new constant needing its own derivation; and it buys the tail 12 %
   without making it compliant. *Prerequisites.* none remaining — the tail build this listed has
   been run.
2. **Raise `SEED_MAX` to a larger count** — leave the parameterization alone and set it to, say, 12,
   which is measured sufficient at `U` = 4.
   *Benefits.* a one-constant change, measured to fix the only failing nose configuration, at **no
   measurable build-time cost** (233 s against 236 s at `U` = 4); cannot make a short patch
   expensive, because a short patch still falls to `SEED_MIN`. *Drawbacks.* still a count, so the
   `U` dependence is reduced rather than removed and returns at some larger `U`; 12 is fitted to one
   configuration of one kind; leaves the construction inconsistent with `FIT_ARC`/`CHECK_ARC`.
   *Prerequisites.* none to adopt; the tail build has been run and costs 33 %.
3. **Tighten `TAU` instead and let the refinement do the work** — the seed only sets where
   refinement starts, and a tighter criterion would refine further from any seed.
   *Benefits.* no change to the seeding; **measured 2026-10-14 to fix the nose on its own**, `TAU` =
   0.02 at the seed as it stands taking `U` = 4 to 0.00393 mm for 19 s more build, so this is a
   complete alternative to 1 and 2 rather than a partial one; `TAU` = 0.01 and 0.004 give the
   identical wall, so the setting is not delicate. *Drawbacks.* **measured not to build a
   `tail_shell`** at either 0.02 or 0.01, at two separate `U` (OQ-DES-CW28), so it cannot be adopted
   globally — it would have to be per-kind, which is a worse kind of special case than the one
   alternative 1 removes; and it leaves the seed a count, so the `U` dependence is still there in
   the fit even where the criterion hides it. *Prerequisites.* OQ-DES-CW28, which this would
   pre-empt.
4. **Accept it and bound `U` for the nose** — declare `U` = 4.0 out of range for a
   `nose_cowl_shell`.
   *Benefits.* no code change, no re-measurement. *Drawbacks.* this is a construction defect with
   an identified cause and a measured fix, so bounding the input range to avoid it is the thing
   this project has a standing rule against — `U` limits belong at the geometric floor, not in front
   of a fixable defect. It also leaves the `U` = 3.0 nose at 0.00997 mm, inside tolerance by
   0.00003 mm, which is not a margin. *Prerequisites.* none.
5. **Do nothing yet and fix the floor first** — if the floor's cause were the same mechanism, one
   change might address both.
   *Benefits.* avoids changing the construction twice and re-measuring the corpus twice.
   *Drawbacks.* **the premise is gone.** The 0.0071 mm figure is not a floor, it is `TAU`; the floor
   under it is 0.00268 mm, 3.7x inside tolerance, and is not what makes any configuration fail. There
   is nothing here to wait for. *Prerequisites.* none; this alternative is retired.

**Recommendation**

**Alternative 1 directly, with alternative 2 only if the re-measurement has to be deferred.**

The recommendation has changed, and the measurements of 2026-10-14 are why. Alternative 1 was
previously held back for a tail price that `SEED_MAX`'s note warned about; that price is now measured
at **33 %**, the warning itself prices a 60-patch construction that no longer exists, and the tail
build this question listed as a prerequisite has been run. So the reason to stage it through
alternative 2 is gone, and alternative 2's own selling point — "no measurable build cost" — was
always an artifact of the nose being cheap. What remains is the corpus re-measurement (IP-WTM-46),
which both alternatives incur equally, so taking the correct form once is strictly better than
taking a count now and the spacing later.

**Alternative 3 is now a genuine competitor and should be rejected on a stated ground rather than on
cost.** `TAU` = 0.02 fixes the nose by itself, for 19 s, and is insensitive to the exact value. It is
rejected because it cannot be adopted globally — it does not build a tail at all — so it would have
to be set per kind, and a per-kind convergence criterion is a worse special case than the
count-versus-spacing inconsistency alternative 1 removes. It also leaves the seed a count, so the
`U` dependence stays in the fit and is merely hidden by a tighter criterion.

**Alternative 4 should be ruled out explicitly** rather than left as the default: the cause is
identified, the fix is measured, and bounding `U` to avoid it would be shrinking the design space to
hide a construction defect.

Two things this recommendation does **not** claim. It does not make the wall exact: the nose's
irreducible residual is 0.00268 mm, and what sets *that* is unexplained — though it is 3.7x inside
tolerance and fails nothing. And it does not help the `tail_shell`, which gains 12 % and stays 3.3x
over tolerance; the tail's residual resists this lever and `TAU` both, and is IP-WTM-26's remaining
subject.

### OQ-DES-CW32 — The rib dilation's facet count is fixed, and it is what bounds the design inputs — RESOLVED 2026-11-23

**Problem**

Each buttress cutting tool is a thin slab. Before the interior cavity is cut, `cowl_interior`
**dilates** every slab by the wall thickness `t`, so that the cavity it carves out stops `t` short
of the rib and the finished wall keeps its full thickness where a rib passes through it. The
dilation is not an exact offset — `Part.makeOffsetShape` returns a null shape on the first tail
tool — but a union of `RIB_FACETS` = 48 translated copies of the slab, placed at equal angles on a
circle of radius `t` lying in the layer plane.

**Alternatives**

1. **Derive `N` per tool from its own `in_plane` and `t`.** `N = ceil(π / asin(in_plane / 2t)) +
   1`, clamped below by the 38 the gap-accuracy measurement already requires and above by a stated
   ceiling. Benefit: the construction builds every configuration whose geometry is sound instead of
   refusing it. Drawback: build time becomes a function of the design inputs, and `N` would differ per
   tool on a tail, where the 30° diagonals have twice the in-plane thickness of an axial slab.
2. **Raise `RIB_FACETS` to a single larger fixed count.** 80 would cover `cowl_n_perimeters` = 2 at
   the sheet's cut thickness. Benefit: one constant, no per-tool variation, no new arithmetic, and the
   dilation accuracy only improves. Drawback: **every** build pays for the worst case, and the
   measured cost is steep — at 96 facets, 23.6 s a tool against 4.0 s at 48, which on a tail's eleven
   tools is minutes a build spent for configurations nobody is using.
3. **Leave the count and document the buildable region.** Put the inequality and the two numeric
   bounds in this document and in `RIB_FACETS`' note, so a configuration that will be refused is known
   before a build is started. Benefit: free. Drawback: leaves `cowl_n_perimeters` = 2 unbuildable and
   leaves the construction refusing configurations whose geometry is sound.
4. **Hoist the precondition above pass 1.** Independent of 1–3 and compatible with all of them:
   move the per-tool check to before the interior fit, where its two inputs already exist. Benefit: a
   refused configuration stops before paying for a fit it will discard. Drawback: **the saving is
   small, and that is measured rather than assumed** — about 26 s on a `tail_shell` at `U` = 0.5 and
   less on a nose, because a refusal already costs only 83–99 s on a tail and 36–38 s on a nose, and
   most of that is the OML import and the body and notch construction, which the check consumes as
   inputs.

**Recommendation**

**Alternative 1, with alternative 4 taken alongside it, and alternative 3's documentation written
either way.** Deriving the count is the same correction this subsystem has now made five times for
a fixed count standing against a quantity that varies, the expression needed is already in the code
— in the error message that currently refuses the build — and a clamp bounds the cost at both ends.
What it needs first is one tail build at a derived `N`, because the count drives the boolean cost
and 77 facets on eleven tools is unpriced; that is 727 s and nothing blocks it.

**Decision**

**Resolved by removing the facet count.** The question was what to do about the rib dilation's
solidity floor. Each rib tool is the union of `RIB_FACETS` = 48 copies of its slab on a circle of
radius `t`, and that union is one solid only while `in_plane / t > 2·sin(π/48)` = 0.130806. Here
`in_plane` is the slab's thickness in the layer plane, and `t` is
`cowl_n_perimeters × extrusion_width`. The parameter sheet's values left 27 % margin. Three
single-row excursions crossed the floor and were refused: `buttress_cut_thickness` 0.07 mm,
`extrusion_width` 0.8 mm and `cowl_n_perimeters` 2. Those refusals also put 43 of the nose's 128
two-input pairs out of reach.

**The written recommendation is not what was adopted.** It was Alternative 1, deriving the count
per tool, with Alternative 4, checking the floor before the interior fit, alongside it and
Alternative 3's documentation either way. All three concern the 48-gon construction that planar
ribs replace, so none of them is to be implemented.

**Rationale**

OQ-DES-CW40 then adopted planar ribs, on 2026-11-23. Each convex part of a slab is grown by
intersecting half-spaces, so it is one solid for any `in_plane` and `t`. There is no facet count
left to derive, raise or document. The user closed this question on that basis.

**Caveats**

- *Until planar ribs are built in production, the floor still applies.* `dilated_notches` still
  builds the 48-gon and still refuses configurations below the floor. That refusal stays correct
  for the construction as built: below the floor the tool is a comb, and the wall would ship with
  material missing ([cowl_interior_surface.md §9.2](cowl_interior_surface.md)).
- *The refused inputs have not been built with planar ribs.* That a two-perimeter cowl, or one at
  `buttress_cut_thickness` 0.07 mm, builds with a correct wall is expected from the construction
  but not measured.

**Where it is recorded**

[cowl_interior_surface.md §9.2](cowl_interior_surface.md) describes the 48-gon construction
that stays in production until planar ribs are built.

### OQ-DES-CW33 — Every measure the gate has is in-plane, and the wall is inclined to the layer plane — OPEN

**Problem**

The acceptance gate decides whether a finished cowl wall is at least $t$ = 0.6 mm thick. It cuts
the wall with horizontal planes at twelve heights, the *stations*; each cut is a *section*, with an
*inner loop* (the cavity's outline) and an *outer loop* (the exterior's). It then measures **within
each section plane**, from the inner loop to the outer loop. Both candidate measures in OQ-DES-CW29
work that way, and so does `cavity`'s own convergence criterion. The cowl prints one horizontal
layer at a time, so these planes are also the *layer planes*.

A plane cutting a slab that is inclined to it does not measure the slab's thickness (figure,
panel A). With $n$ the thickness measured along the wall's *normal* (the direction straight out of
its surface) and θ the wall's inclination from upright, the width in the plane is

$$
w = \frac{n}{\cos\theta},
$$

always **larger** than $n$. So wherever the wall's inner surface is not upright, every in-plane
measure in this subsystem reads the wall as thicker than it is, and reads it as compliant sooner than
it should. The *deficit* of a reading is how far it falls short of $t$, $t - w$ or $t - n$.

**This is measured, not inferred**
([cowl_interior_surface.md §6.8.2.2](cowl_interior_surface.md#6822-the-wall-measured-perpendicular-to-itself-and-the-two-populations-it-separates)).
`wall_measure.normal_distance` leaves the inner boundary along its own outward normal and finds the
depth of material by *bisection*: it asks FreeCAD whether points along the normal are inside the
solid (`Shape.isInside`), halving the interval between the last point inside and the first outside
until the exit is found (figure, panel B). It is checked against shapes whose answer is known first,
reading 0.6 mm on a uniform tube, 0.45 inside a patch cut into the outer surface and 1.0 mm on a rib
raised off the inner one. The *obliquity* below is θ, and the *ratio* is the normal deficit over the
in-plane one. On three walls (`U` is the unit size, the multiplier that scales the airframe), at
the samples that sit on the fitted interior surface rather than on a cut face:

![a vertical cut through an inclined wall, where the horizontal width is the normal thickness over the cosine of the incline, and the bisection along the normal that finds the normal thickness](img/cowl_oq/inclined_wall.svg)

| wall | station | samples | worst in-plane | **worst normal, 3-D** | obliquity | ratio |
| --- | --- | --- | --- | --- | --- | --- |
| `tail_shell` `U` = 0.5 | -5.3636 | 5 | 0.58655 | **0.50570** | 30.1–30.8° | **7.0×** |
| `nose_cowl_shell` `U` = 4.0 | -104.0907 | 14 | 0.58597 | **0.52098** | 27.2–27.3° | **5.6×** |
| `tail_shell` `U` = 1.0 | -72.2723 | 14 | 0.57742 | **0.53554** | 21.5–21.9° | **2.9×** |

**66 readings on the fitted surface were measured across three walls and every one is confirmed thin
and thinner than the plane said. None was exonerated.** Two independent checks say the figures are
sound: the identity `normal / cos θ` reproduces each in-plane figure to **0.0037 mm or better**,
between a 2-D polyline minimum in `numpy` and a 3-D kernel bisection — two unrelated instruments
agreeing through trigonometry rather than one agreeing with itself — and the **in-plane** column
reproduces figures already in the record from separate work: 0.01345 mm is exactly IP-WTM-45's
crease-excluded worst for that wall, and 0.01403 mm is exactly the nose figure this document records
at `U` = 4 under OQ-DES-CW28.

**The consequence, quantified.** The real worst deficits are **0.0943, 0.0790 and 0.0645 mm — six to
nine times `WALL_TOL`** — where the in-plane figures at those same samples read 0.0135, 0.0140 and
0.0226. As a worked example on the first wall: $t - n$ = 0.6 − 0.50570 = 0.0943 mm against
$t - w$ = 0.6 − 0.58655 = 0.01345 mm, a ratio of 7.0; and $\cos\theta$ = 0.50570/0.58655 = 0.862
gives θ = 30.4°, within the measured obliquity. **No measure the gate has or is choosing between can see any of it.**

**And it is not localized.** How much of a wall's thin population is real varies enormously with
configuration — 0 of 109 readings on a compliant `nose_cowl_shell` at `U` = 1.0, 24 of 372 on a
`tail_shell` at `U` = 0.5, 94 of 251 on the nose at `U` = 4.0, and **2 018 of 2 456** on the tail at
`U` = 1.0. At one station there, `z` = -72.2723, **1 954 of 4 267 samples are thin on the fitted
surface: 46 % of the section's circumference.**

**A census tolerance was biasing those proportions and had to be corrected first.** The census
assigns each sample to the face it lies on by its distance to each face, `distToShape`. To a planar
face that distance is exact; to a trimmed B-spline surface it is an iterative solve. A 1e-6 mm "on this face"
threshold therefore placed cheek samples and rejected fitted-surface ones — and of the samples no
face claimed at 1e-6, **every one** lands on a B-spline at 1e-4 (20 of 20, 86 of 86, 336 of 336).
That moved the nose at `U` = 4.0 from 3 % real to **37 %** real.

**What a 3-D pass costs, measured.** The 3-D measure is about 2 s a sample — a `distToShape` per
candidate face to find the sample's own face, eight more for a parameter-free normal, and about
fifteen `isInside` calls to bisect — against a vectorized in-plane measure that does two thousand
samples a station in well under a second. Twelve stations at twelve samples each is **770 s** on a
`tail_shell`, measured. A tail builds in 525–856 s, so a full confirmation pass roughly doubles the
cost of producing and checking one.

*Re-posed 2026-12-25: given its terms (station, section, inner and outer loop, layer plane,
normal, deficit, obliquity, ratio, bisection, unit size, census), the in-plane identity written out
with a worked example, and a figure of the inclined wall and of the bisection. The table's lead-in
said it covered four samples on one wall; it covers three walls, as it now says. The question, the
alternatives and the measurements are unchanged.*

**Alternatives**

1. **Leave the gate in-plane and record the bias.** State in the design document and in the gate's
   own output that a reading is `thickness / cos θ` and therefore optimistic wherever the surface is
   inclined, with the measured factor of 1.08–1.16 at the thin stations as the known case.
   *Benefits.* free; changes no verdict; the bias has a sign, so an in-plane pass is not evidence of
   compliance while an in-plane *failure* is still evidence of a defect. *Drawbacks.* leaves a
   measured 0.0943 mm deficit invisible to every check, on the kind that already fails; "we know the
   number is wrong and by roughly how much" is not a gate. *Prerequisites.* none.
2. **Add a 3-D confirmation pass over the worst in-plane samples.** Keep the in-plane measure as the
   cheap search, then re-measure the worst N samples a station along their normals, and gate on that.
   *Benefits.* the gate measures the quantity it is supposed to; the machinery exists and is verified
   against closed form. *Drawbacks.* **its prerequisite has now been measured and it refutes the
   alternative.** In-plane severity ranks the readings that are wall thicknesses at the *bottom* of
   the ordering, on every wall that has any — ranks 38–52 of 55, 48–58 of 62, 14–35 of 36, 12–87 of
   88, and 19–2 016 of 2 017 — so on three of five measured stations `N` would have to be every thin
   sample at the station. The cause is structural: an artifact's path cuts clean across a slot mouth,
   an error of up to 0.73 mm, while a real reading is wrong only by the inclination factor of
   1.08–1.16 and so sits *just* under tolerance. Sorting by severity sorts artifacts first by
   construction. The first run of the measure demonstrated it accidentally: at `N` = 12 a station it
   re-measured 111 samples on a `tail_shell` and found **none** of the 24 that were wall thicknesses.
   *Prerequisites.* none remaining; the prerequisite was run and the answer is that this selector
   does not work.
3. **Gate on the face class first, then measure.** Discard readings taken on cut faces outright —
   they are not wall thicknesses — and apply the 3-D measure to every remaining sample.
   *Benefits.* selects **correctly**, which alternative 2 is now measured not to; removes the
   artifact population at the root rather than excluding it by a geometric heuristic as
   `corner_excluded_min` does; on three of the four walls measured it cuts the set hard — 372 to 24,
   251 to 94, 109 to nothing at all. *Drawbacks.* **it is not cheap where it matters.** On the
   `tail_shell` at `U` = 1.0 the filter still leaves 2 018 samples, about 67 minutes at the measured
   ~2 s a sample, so on the wall with the worst defect this is a re-measurement and not a
   confirmation pass. It also makes the gate depend on the kernel's face classification, a
   construction detail rather than a design quantity, and `Part::GeomBSplineSurface` identifies both
   the fitted interior surface **and** the OML, so the class alone is not a complete discriminator.
   *Prerequisites.* a reliable way to name the fitted interior surface specifically, which the
   surface type does not give; and a way to bound the cost on a wall where most readings are real.
4. **Make the fit's own criterion the gate and stop measuring the finished wall.** Pass 1 measures
   the eroded section against the interior candidate directly and reaches 0.00579 mm on this wall.
   *Benefits.* cheap, already computed, and converges. *Drawbacks.* measures the wrong object — pass 1
   and the finished wall measure out to **different exteriors**, diverging by up to 26.5 mm at one
   station (§6.8.2), which is why pass 1 reads 0.00579 mm on a wall whose real worst is 0.0943;
   it would be gating on a prediction rather than on the part. *Prerequisites.* none; this is listed
   to be rejected.

**Recommendation**

**Alternative 3, with alternative 1's documentation written immediately and regardless.**

This was alternative 2 when the question was filed. The prerequisite that alternative named has
since been run and it refutes it: in-plane severity does not merely rank the real readings low, it
ranks them last, and a small-`N` pass selects almost purely against the defect. That is not a
tunable shortcoming, because the mechanism producing it — artifacts being wrong by a slot width and
real readings only by an inclination factor — guarantees the ordering. So the cheap search cannot be
the selector, and the face class is the selector that works.

**Adopt it knowing it is not cheap on the wall that matters.** Filtering by face class costs almost
nothing and is decisive on three of the four walls measured, but on the `tail_shell` at `U` = 1.0 it
still leaves 2 018 samples and about 67 minutes. Either that is accepted as the price of a gate that
measures the right quantity, or the gate measures a bounded sample of the fitted-surface readings
and reports a bound rather than a worst — which is a weaker claim but an honest one, and a choice
worth making deliberately rather than by letting `N` do it silently.

Alternative 1's documentation is owed in any case rather than being an alternative to the others:
the bias has a known sign, a measured magnitude of 1.08–1.16, and a measured consequence of 2.9–7.0×
on the deficit. **An in-plane pass must not be read as evidence of compliance** until one of the
others is in place. An in-plane *failure* remains evidence of a defect.

Alternative 4 should be rejected explicitly rather than left as the cheap option — it would gate on
a figure already measured to be nine times smaller than the real deficit, for the recorded reason
that it measures to a different exterior.

**One thing this recommendation does not claim.** None of these alternatives makes the wall thicker.
They decide whether the gate can see a defect that is now measured at 0.065–0.094 mm on both kinds;
what to do about the defect itself is not this question, and nothing in this plan has yet explained
why the interior surface is inclined 21–31° where the wall is thin.

### OQ-DES-CW34 — Nothing outside `cavity` could drive the booleans after the fit — RESOLVED 2026-10-25

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**This question is closed and nothing about it is pending.** It asked how the booleans after the
fit could be driven from outside, since they could not be. They can be now, and they have been — at
`U` = 0.5 and again at `U` = 3.0, with the results in
[cowl_interior_surface.md §4.4](cowl_interior_surface.md#44-the-surface). What the closure leaves
behind is a *different* question about how `cowl_interior` is structured, filed as
[OQ-DES-CW35](#open-questions) rather than left open here; the last paragraph of this note says why
the two are not the same decision.

**Revised 2026-10-28: the probe is no longer a parameter.** The decision below was taken on a cost
approval and recorded as reversible "if the production parameter is judged unacceptable". It was —
measurement-only features should live in a measurement interface, not in the signature of the
subsystem's production entry point. `cavity` and `shell_solid` take no measurement arguments at all
now. What replaced them is **one private module-level seam**, `cowl_interior._probe`, inert when
`None` and read through two one-line accessors, with the whole measurement vocabulary moved to
`tools/wall_measure/probe.py`: what a probe is, what it may change, and a context manager that
installs one and removes it whether the build returns or raises. It refuses to nest, because two
probes installed at once would mean one is silently ignored, and this subsystem has already
produced two convincing null results from measurements that were quietly not happening.

A reader of `cavity` now sees the construction and nothing else, and
`tests/test_wall_measure_probe.py` pins what that rests on: that the seam is inert, that it is
always removed, that it cannot nest, and that neither entry point's signature mentions measurement.

**Rationale**

**The basis for the decision, recorded because it was not a formal closure.** The cost of the dose
series was approved at about two hours, and this alternative was the recommendation; the choice was
taken on that approval rather than on a separate instruction, so it is reversible if the production
parameter is judged unacceptable. Alternative 2, promoting `cavity`'s closures to module level, was
judged the better end state and was not done first because refactoring the subsystem's most
delicate code to enable one measurement inverts the cost, and the kernel's reproducibility floor
makes a passing test weak evidence there. Alternative 3 was refused on the evidence this subsystem
already carries about duplicate implementations. **That judgment now belongs to
[OQ-DES-CW35](#open-questions), and its scope was understated here**: the note called it "the three
closures", and `cavity` holds eight named nested functions capturing 21 names from its scope.

**What was built.** `cowl_interior.cavity` and `shell_solid` took `contour_probe=None` until the
revision above removed it, and `freecad/sever_doses.py` was then and remains now its only caller.
**The hook is on the eroded contour, not on the
converged rows**, and that placement is the whole of what made it work: section 5's second pass
rebuilds its rows from `fit_at` after the rib cut, so a perturbation applied downstream of
`_refine` is discarded on the first post-cut round. Both placements were tried and the wrong one
produced a convincing null result — §4.4 records the numbers that exposed it, along with a second
fault in which the target station was selected by an absolute height belonging to a different `U`
and landed on a pinned boundary row.

**The measurement it enabled, and its limit.** At `U` = 0.5, displacing an interior notch-edge row
by 0.03 mm leaves every check passing and all 24 sampled stations continuous annuli, with the
perturbation verified to have taken effect by a 9.584 mm³ change in wall volume. That is a negative
result at that configuration and not a general one. The series was later run at `U` = 3.0 as well,
and the severance was then reproduced through this seam at the station the production floor drops,
by declining to drop it rather than by forcing it in — all of it in §4.4, and all of it work this
question made possible.

**Caveats**

**What this closure does not settle is a separate question, not a loose end in this one.** A
test-only seam still exists *in* the production module, just not in its interface — about eight
lines, inert in every build. Whether the module should carry one at all, against decomposing
`cavity` so that a harness composes the pipeline and no seam is needed, is
[OQ-DES-CW35](#open-questions). It is filed separately because the decision is of a different kind
and has a different cost: this question was whether the post-fit booleans can be measured, which
is answered and built; CW35 is how `cowl_interior` is laid out, which is a refactor of the
subsystem's most delicate code that no measurement forces and that nobody has priced.

**The superseded decision, kept because the reasoning behind the hook's placement still holds:
alternative 1, an optional probe parameter on `cavity`, forwarded by `shell_solid`.**
The wall is produced in two stages, and the severance [OQ-DES-CW26](#open-questions) reproduced is
in the second one: `cavity` fits the interior surface and cuts the ribs, then `shell_solid` extends
the cavity across each cell plane, cuts it out of the notched blank and mirrors the result. The fit
alone is measured not to produce the severance
([cowl_interior_surface.md §4.4](cowl_interior_surface.md#44-the-surface)), and those three
booleans had never been measured under a perturbation because there was no way to feed one in —
`cavity` derives its own stations and returns only a finished solid, and the functions that
assemble that solid are closures inside it.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW35 — Should the interior-surface construction carry a test-only seam at all? — OPEN

**Problem**

`src/Fuselage/freecad/cowl_interior.py` builds a cowl's interior cavity and its finished wall. A
cowl is built as one *cell*, a wedge of it (45° on a nose cowl), and mirrored into the whole part
across the cell's *boundary
planes*. The *notched blank* is the solid cowl with the buttress notches cut into its exterior. The
module has two entry points: `cavity`, which fits the interior surface and cuts the
printed ribs out of it, and `shell_solid`, which extends that cavity across the cell's boundary
planes, cuts it from the notched blank and mirrors the result. Neither takes any measurement argument, and no build
configures either of them.

Measuring what the construction does to a deliberately perturbed interior surface requires reaching
two decisions `cavity` makes for itself and returns no handle on. The interior surface is fitted
through cross-sections of the exterior taken at heights along the axis, the *stations*, each
*eroded* (shrunk inward by the wall thickness $t$); a *fit row* is one station's eroded section. The
first decision is the **eroded cross-section** each fit row is built from — the curve the
interpolating surface passes through,
which is what a perturbation has to be applied to if every row the construction later builds is to
carry it. The second is the **station floor**, `station_floor(t)` = `max(t, MIN_INTERVAL_M)`: with
$t$ = 0.600 mm and `MIN_INTERVAL_M` = 0.20 mm, max(0.600, 0.20) = 0.600 mm. It is the minimum axial
separation two fit stations may have; overriding it
to 0.0 restores the unfiltered station union a build seeded before that filter existed. `cavity`
derives both internally and returns only a finished solid.

**What exists today is a seam.** A module-level `_probe` is `None` in every build and is read at
exactly two call sites through two one-line accessors, `_probe_contour(z, pts)` and
`_probe_floor(default)`, each the identity when `_probe is None`. All the measurement vocabulary —
what a probe is, what it may change, and the context manager that installs one and removes it
whether the build returns or raises — is in `src/Fuselage/tools/wall_measure/probe.py`, which
`cowl_interior` never imports. That is about **eight lines of production code in a 3 613-line
module**, and `_probe is None` is the only state any build has ever had, so **no shipped geometry,
recorded figure or acceptance verdict depends on how this question is answered.** The seam's own
design, and the measurements it has carried, are
[cowl_interior_surface.md §4.4](cowl_interior_surface.md#44-the-surface). The figure shows where the
two seams sit.

```mermaid
flowchart LR
    subgraph prod["cowl_interior.py (every build)"]
        cav["cavity"] --> fit["fit_at: builds each fit row"]
        cav --> loop["patch loop: places the stations"]
        fit --> pc["_probe_contour(z, pts)<br/>identity when _probe is None"]
        loop --> pf["_probe_floor(default)<br/>identity when _probe is None"]
        pc --> var["_probe = None"]
        pf --> var
    end
    subgraph meas["wall_measure/probe.py (measurement only)"]
        ctx["context manager: installs a probe,<br/>removes it on return or raise"]
    end
    ctx -. "sets _probe for one build" .-> var
```


**The cost of leaving it is not the eight lines.** It is three things. *First*, a reader of the
construction meets two calls that do nothing, in the one function every wall figure in this
subsystem comes from. *Second*, the seam reaches exactly two decisions, so measuring a third would
add a third accessor: it grows one hook per question asked, and four accessors would be an
interface nobody designed. *Third*, and the one that matters, a later edit to the fit or the floor
can route *around* an accessor and silently stop a measurement rather than fail it. That is not a
hypothetical fault in this subsystem — it has produced two convincing null results already, one
from a hook placed on the rows `_refine` returns (discarded when section 5's second pass rebuilds
them from `fit_at` after the rib cut) and one from a target station chosen as "nearest to" a height
that did not exist at that `U` (it collapsed onto a pinned patch boundary row and moved the wall by
0.006 mm³ out of 5 851). `tests/test_wall_measure_probe.py` pins that the seam is inert, that it is
always removed, that it cannot nest and that neither signature mentions measurement; no test can
pin that a future call site still reads through it.

**The structural alternative is larger than it has been described.**
[OQ-DES-CW34](#open-questions) called it "promoting the three closures to module level". Measured
on the compiled module rather than estimated: `cavity` is **about 845 lines** and holds **eight named
nested functions** — `key`, `body_arc`, `fit_at`, `outer_at`, `finished_outer_at`,
`assemble_patch`, `fuse_smooth` and `cut_and_check` — capturing **21 distinct names** from its
scope between them, including `body`, `notched`, `planes`, `t`, `tool`, `report` and three separate
position caches. The contour seam sits inside `fit_at` and the floor seam inside the patch loop, so
a decomposition that removes the seam has to lift the fit sources as well as the assembly trio, and
all 21 captured names have to become explicit arguments or a context object.

*Re-posed 2026-12-25: given its terms (cell, boundary planes, notched blank, station, erosion, fit
row), the station floor worked out, a diagram of where the two seams sit, and the module's and
`cavity`'s sizes re-measured on the current code (3 613 and about 845 lines, from 3 541 and 847). The
question, the alternatives and the measurements are unchanged.*

**Alternatives**

1. **Keep the seam as it is.** Change nothing; the eight lines stay, inert, with their tests.
   *Benefits.* no cost and no risk, and the seam is greppable — two accessors with one name
   between them, so a reader asking "where can a measurement reach in" has a complete answer in one
   search. *Drawbacks.* all three costs above stand. *Prerequisites.* none.

2. **Decompose `cavity` so the pipeline can be composed from outside, and delete the seam.** Lift
   the eight nested functions to module level, passing the 21 captured names explicitly or through
   a context object, so a harness builds the fit, the rib cut and the assembly in sequence itself
   and substitutes its own contour source and station set without the production module knowing a
   measurement exists. *Benefits.* removes the seam entirely rather than hiding it; makes each
   stage independently testable, which today it is not; and any future measurement needs no
   production change at all, which is what stops the hook count growing. *Drawbacks.* it refactors
   the most delicate code in the subsystem to serve a measurement, which inverts the cost; and the
   kernel's reproducibility floor means a passing before/after regression is weak evidence that
   nothing moved, because the same source already gives different bytes near a degenerate
   configuration. *Prerequisites.* a bit-comparison of built walls before and after on both kinds
   across the swept `U` range, with the reproducibility floor accounted for in how its result is
   read.

3. **Delete the seam and let a harness substitute the production functions by name.** No seam is
   needed to reach either decision: `station_floor` is already a module-level function, and the
   contour the seam intercepts is `_resample_open(eroded_arc_exact(...))`, both also module level. A
   harness could replace either by name for the duration of a build. *Benefits.* removes every
   inert line from the production module today, at no risk to `cavity`, and the vocabulary stays
   where it already is in `wall_measure.probe`. *Drawbacks.* those functions have callers outside
   `cavity` — `check_cowl_interior` calls `eroded_arc_exact` three times and `station_floor` once, and
   `wall_vanish`, `station_gaps` and `fit_amplification` each call `station_floor` — so a
   substitution applies to every caller in the process, and a measurement meaning "one row"
   becomes "every row through this function" unless the replacement filters by `z` itself. Worse,
   it pins the harness to internal names *and* to where they are called, with nothing left to
   grep for: if `fit_at` stopped going through `eroded_arc_exact`, the measurement would silently stop
   happening, which is cost three above with the seam's one advantage removed.
   *Prerequisites.* none.

4. **Promote the seam to a designed production extension point.** Make supplying a contour source
   and a station floor a supported feature of the subsystem rather than test apparatus, documented
   and specified. *Benefits.* the inert code stops being inert, and the floor override becomes
   reachable without a measurement module at all. *Drawbacks.* nothing in the design calls for
   either to be configurable. The station floor is a property of the wall being built, not an
   input to it, and a configurable contour source has no design purpose whatsoever — so this
   dignifies test apparatus as a specification, which this project has an explicit rule against.
   *Prerequisites.* a design purpose for the configurability, which does not exist.

**Recommendation**

**Alternative 1: keep the seam, and revisit when a third hook is wanted.** Two accessors is a seam;
four would be an interface nobody designed, and that is the trigger to come back to this.

Three reasons. The trade is eight inert lines against an 847-line refactor of the function every
wall figure in this subsystem comes from, and the refactor serves no build. The refactor also
cannot be cheaply verified: the kernel's reproducibility floor means a passing before/after
comparison is weak evidence a decomposition changed nothing, so alternative 2's prerequisite is
real work and not a formality. And alternative 3, which looks like the cheap version of removing
the seam, is a regression on the property that makes the current seam tolerable — it trades one
named, greppable, tested interception point for an implicit one that a refactor of `fit_at` would
silently break, which is the failure mode this subsystem is worst at detecting.

Alternative 2 remains the better end state on structural grounds and should ride along the next
time `cavity` is opened for a reason of its own, rather than being the reason for opening it.

**Recorded on instruction, 2026-10-29: alternative 2 is written into the plan as IP-FC-156
([freecad_migration.md](../implementation/freecad_migration.md)), deferred rather than queued.** An
earlier version of this recommendation said it should not be scheduled at all, reasoning that
scheduling it would amount to deciding this question. That is overruled, and the arrangement now in
place is the better one: the work is written down with its measured scope and its verification
prerequisite so it cannot be lost or re-derived, the item's status is `blocked (OQ-DES-CW35)` so
nobody reads it as ready work, and **the conditions that bring it back are stated rather than left
to judgment** — any one of a third hook being wanted, `cavity` being opened for a reason of its
own, a measurement needing a whole stage rather than a value, or the seam being found bypassed.
Two are named as explicitly *not* conditions: a passing test suite, and tidiness. A deferral with
named triggers is a decision; one that depends on nobody writing it down is drift.

**Why this question stays open rather than closing on that instruction.** What is settled is the
disposition — keep the seam now, decompose later, on these triggers — and that is recorded here and
in IP-FC-156. What is not settled is the question itself: no trigger has fired, the before/after
comparison that would make alternative 2 safe has not been done, and nobody has committed to doing
it. Closing this and leaving the plan item blocked on a resolved question would be the same fault
[OQ-DES-CW34](#open-questions) carried until 2026-10-29, where a live decision sat inside a closed
note. It closes when a trigger fires and the decomposition is either done or declined on its own
evidence.

### OQ-DES-CW36 — The interior contour is selected by whether a kernel offset happens to fail — RESOLVED 2026-11-02

**Problem**

`src/Fuselage/freecad/cowl_interior.py` builds a cowl's interior surface by taking a cross-section
of the body at each of a number of axial stations, eroding that section inward by the wall
thickness `t` = 0.600 mm, and fitting one B-spline surface through the resulting contours. The
erosion is `eroded_arc`, and it works by refitting the section's open arc as a cubic B-spline
through `n` sampled points and then calling OpenCASCADE's `makeOffset2D` on that curve.

**Alternatives**

1. **Always use the finest rung.** Drop the ladder and refit every section at `4n` — 1600 points at
   the current floor — so the sampling no longer depends on whether a coarser attempt failed. Benefit:
   the result becomes a function of the geometry alone, and the reproducibility question disappears
   rather than being bounded. Drawback: cost.
2. **Choose `n` from the geometry and refuse a failure.** Pick the sampling density from a property
   of the section — its arc length, its curvature extremes, or the ratio `in_plane / t` the facet
   count already uses — and treat a `makeOffset2D` failure as a precondition failure rather than a
   retry. Benefit: the density becomes a stated design rule instead of an accident, and a failure
   becomes visible rather than absorbed. Drawback: it will refuse builds that currently succeed, and
   how many is unmeasured.
3. **Keep the ladder and pin the result.** Leave the construction alone, but record the
   reproducibility floor as a stated property of the interior surface — about 1e-5 of the wall volume,
   from this mechanism — and have the acceptance check print which rung each station used, so a
   changed figure can be attributed instead of investigated from scratch. Benefit: no geometry
   changes, no build cost, and the next person who sees a wall volume move has the evidence in the
   log. Drawback: it documents the fragility rather than removing it, and the wall volume remains
   unusable as a regression signal at better than 1e-5.
4. **Find out why the offset fails and remove the cause.** `makeOffset2D` returning null on a refit
   cubic through 400 points of a smooth section is itself the thing to explain. Benefit: if the offset
   can be made to succeed at the first rung always, the ladder stops mattering and alternative 1's
   cost disappears with it. Drawback: open-ended, and it is an investigation into OpenCASCADE's offset
   algorithm rather than into this project's geometry.
5. **Accept it and stop reporting the figure.** Treat the wall volume as a diagnostic rather than a
   recorded result, and judge a build only on the quantities that are stable — the station set, the
   wall-thickness statistics and the verdict, all of which reproduce exactly. Benefit: honest about
   what the construction can and cannot promise, and costs nothing. Drawback: the volume is genuinely
   useful for catching gross errors, and removing it to avoid a 1e-5 wobble gives up a signal that
   catches much larger faults.

**Recommendation**

**Alternative 3 now, and alternative 4 as the investigation that would make 1 affordable.** The
parts are correct to every stated tolerance, so nothing here justifies changing geometry or
multiplying a build's cost before the mechanism is understood — and alternative 1 pays four times
the inner-loop cost at every station to fix two. What is not acceptable is leaving the floor
unrecorded, because the next last-bit change will produce the same investigation from the same
standing start; this entry is that record, and printing the rung per station makes it self-evident
in a log.

**Decision**

**Chosen: alternative 3, record the floor and print the rung, with alternative 4's investigation
run first to find out what the mechanism is not.** Alternatives 1, 2 and 5 were declined.

**The decision.** The construction keeps `eroded_arc`'s retry ladder. The reproducibility floor it
implies is now a stated property of the interior surface rather than a surprise —
[cowl_interior_surface.md §10.0](cowl_interior_surface.md) — and `cavity` logs which rung each
station landed on whenever any station needed a retry:

    offset ladder: 1 of 10 station(s) retried -- z -32.3996 to n=800 (from 400)

So a wall volume that moves by a few parts in a million is attributable from the log instead of
being investigated from a standing start, which is what it cost the first time. The floor is about
**1e-5 relative on a wall volume**, from contours up to 2.0e-4 mm apart — 25 times inside
`REFIT_TOL_M` and 50 times inside `WALL_TOL`, so no stated tolerance is involved. A wall volume is
therefore not a regression signal below 1e-5, and the station set, the wall-thickness statistics
and the verdict, all of which reproduce bit-for-bit, carry that job instead.

**Rationale**

**What the investigation found, and why it changes the shape of the remaining question.**
`offset_ladder.py` walks the ladder at five rungs per station and records the refit curve's own
properties. Full figures are in §10.0.1; the result in brief is that **three mechanisms are
refuted and the one the question itself named as most likely is among them**:

* Not near-duplicate sample points — distinct positions equal `n` at all fifty rungs measured.
* Not the refit's accuracy — every rung reproduced its arc inside `REFIT_TOL_M`, including every
  rung whose offset was refused.
* **Not the curve bending tighter than the wall.** The offset was refused at `radius / t` of 8.59,
  6.72, 4.67 and 2.26, and succeeded at the two tightest readings in the study, 1.16 and 1.23.
  Refuted in its own predicted direction.

Two findings stand. **Refining makes the curve worse**: the refit's minimum radius of curvature
falls monotonically as `n` rises — 5.35, 2.80, 1.74, 1.35, 0.70 mm at one station — because
interpolating through more densely sampled points injects tighter oscillation. **And failure is
not monotonic in `n`**: one station succeeds at 200, is refused at 400, succeeds at 800, is
refused at 1600 and succeeds at 3200. Together those say the ladder is a sequence of independent
attempts whose direction is wrong, not a refinement that converges.

**That is why alternative 1 was declined** rather than deferred on cost. Always using the finest
rung would adopt the *worst* curve available, and the investigation is what established it; before
the measurement, alternative 1 looked like the safe expensive option.

**Alternative 2 was declined for the same reason**: a sampling rule derived now would be derived
from the belief that denser is better, which is measured to be false.

**Alternative 5 was declined** because a volume still catches gross faults, and giving up a signal
that works at 1e-2 to avoid a wobble at 1e-5 is the wrong trade.

**Caveats**

**A measured lead is left open rather than taken.** The coarsest rung tried, `n` = 200, is half the
construction's `SAMPLE_MIN` floor and **offset successfully at all ten stations**, with a refit
deviation of 1.2e-3 to 1.7e-3 mm against the 5.0e-3 mm allowed. A coarser refit is both reliable
here and still verified-accurate. Lowering the floor would change every wall figure in the corpus
at once, so it is a separate decision and needs the same evidence on a `tail_shell` and across the
`U` range first, which this run did not gather.

**What stays unknown, stated so it is not mistaken for settled.** What inside OpenCASCADE's offset
decides the outcome is not identified. It tracks the small-scale oscillation the refit develops but
neither monotonically nor through the curvature extremum, and chasing it further is work on the
offset algorithm rather than on this project's geometry. This item is closed because the
consequence is bounded, logged and stated — not because the cause is known.

**And this explains the nose only.** A `tail_shell` wall moves by the same order, 23617.2932 to
23617.3047 mm3, and it is **not** this mechanism: measured 2026-11-02, the tail's fitted interior
(294462.4022 mm3), closed cavity (290850.6976 mm3) and notched blank are all bit-identical across
the two revisions, and only the cell-wall step differs — which is downstream of the ladder. That
second effect, about 5e-7 on a tail wall, is unexplained and is recorded as a limit in
[cowl_interior_surface.md §10.0](cowl_interior_surface.md) rather than attributed to this one. It
was written up as sharing this cause before it was checked, which is the slip this paragraph
exists to correct.

**Not merged with IP-FC-137's notch-edge thread**, which concerns the rib boolean rather than this
offset, and nothing measured here shows they share a cause.

**Two questions this one left open are filed separately** rather than carried inside a resolved
item: OQ-DES-CW37 (whether the sample density should come down) and OQ-DES-CW38 (the tail's
unexplained 5e-7).

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-DES-CW37 — Which retry ladder the interior refit uses when the kernel refuses its offset — SUPERSEDED 2026-11-30 BY OQ-DES-OML1

**Problem**

The cowl's interior surface is built by slicing the outer surface into open arcs, one per station,
and offsetting each inward by the wall thickness `t` with OpenCASCADE's `makeOffset2D`. Before
offsetting, `eroded_arc` replaces each arc with a refit, a cubic B-spline whose poles are `n₀`
evenly spaced samples of it. When the kernel refuses a refit's offset, the construction retries at
`2n₀`, then `4n₀`, and raises if all three rungs are refused. On 2026-11-26 that ladder ran out on a
nose at `U` = 3, so a large nose could fail to build or check by chance. The refusals are
deterministic, but chaotic in the station's position and not monotonic in the count, and nothing
checked that an accepted offset was one piece, inside the arc and `t` from it, which defines the
**offset check** every alternative needed. The question was which ladder to use.

*Re-posed 2026-11-26: narrowed from "should the sample density come down" to the choice of retry
ladder, after the ladder ran out on a nose at `U` = 3; the sample/fit question it also carried was
split out as OQ-DES-CW43. Rewritten the same day for a reader new to the construction.*

*Re-posed 2026-11-27: the reason for the rebuild corrected per kind (the short-edge chain it was
introduced for is the tail's; a nose cell's arc has four edges), and alternative 4 restated from a
measurement of offsetting the raw nose arc.*

*Re-posed 2026-11-28: alternative 4 made generic. It had been written as a rule for the nose
alone, but which arcs offset as they are depends on each shape's patches, not on its kind, so the
rule now decides at each station on a check of the offset it gets back. The same day, that offset
check was added as a prerequisite of every alternative, after `eroded_arc` was found not to check
what it accepts.*

*Re-posed 2026-11-29: alternative 7 added, after offsetting parts of refused curves traced the
refusals to one end of the arc and a smooth extension past the cell planes cleared nearly all of
them; the recommendation changed to try it before any change of count.*

**Alternatives**

1. **Keep the ladder, `n₀`, `2n₀`, `4n₀`.** Moved no recorded figure, but left four nose `U` = 3
   stations exhausted.
2. **Start from fewer points everywhere**, lowering the 400-point floor to about 200. Coarse counts
   measured most reliable on the nose, but it moved every nose figure, and at half the count the
   refit missed its 0.005 mm tolerance at 31 of 49 tail stations.
3. **Try half the points second, `n₀`, `n₀/2`, `2n₀`, `4n₀`.** Cleared every exhausted station in
   three scans and moved only stations that already retried, by at most 0.0002 mm; still a draw on
   which count the kernel accepts.
4. **Offset the raw arc first, checked, and rebuild only where the check fails.** More accurate
   and faster where the raw arc passed, but mixed two constructions along a part: on the tail, steps
   up to 41 % of the wall tolerance between neighboring contours.
5. **A fourth rung at `8n₀`.** Cleared the exhausted stations without moving any figure, but went
   further toward the counts that measured least reliable, up to about 11 000 points on a large
   tail.
6. **Retry at neighboring counts, `n₀ + 1`, `n₀ + 2`.** Measured not to work, because neighboring
   counts fail together.
7. **Before changing the count, extend the refit smoothly past each cell plane, offset, and cut
   back.** Cleared 28 of 29 refused refits at 5 mm, but why some extension lengths worked and
   others did not was not understood, so a chosen length was a tuned rung.

**Recommendation**

Alternative 7 with alternative 3's ladder behind it, once the extension's length was understood,
and alternative 3 alone if it could not be: resolve a refusal at the end it was traced to before
changing the count.

**Evidence**

*2026-11-02.* A first study of the ladder, before it had ever run out. `offset_ladder.py` rebuilt
and offset the arc at five counts at each of ten build stations of a `nose_cowl_shell` at `U` = 1,
once with the shipped refit and once with a curve that passes through its points, so that the
effect of the count could be separated from the effect of how the curve is built. Offsets that
succeeded, out of 10 stations:

| Points | Shipped refit | Curve through its points |
| --- | --- | --- |
| 200 | 10 | 10 |
| 400 — the floor | 8 | 9 |
| 800 | 9 | 9 |
| 1600 | 9 | 10 |
| 3200 | 10 | 9 |

Half the floor never failed; the floor itself did worst; how the curve is built made no difference
(46 and 47 of 50). At z = −23.6001 mm the offset succeeded at 200 points, failed at 400, succeeded
at 800, failed at 1600 and succeeded at 3200 — the non-monotonic pattern. The curve's tightest
radius fell from 5.35 to 0.70 mm as the count rose, below the 0.6 mm wall at the top. The doubling
does not reuse sample positions in any way that would make the rungs alike.

*2026-11-26.* The ladder ran out, and three measurements followed. The IP-FC-152 survey (16 builds,
both kinds, every swept `U`) had stopped once: in the wall check of a nose at `U` = 3, at
z = −83.9998 mm, 524, 1048 and 2096 points were all refused on a 131.097 mm arc.

*A scan.* Every 0.5 mm along three cell bodies, the arc was rebuilt and offset at eight counts.
Offsets that succeeded, out of the stations where the rebuilt curve was within the 0.005 mm
tolerance:

| Points | Nose `U` = 1, 168 stations | Nose `U` = 3, 264 stations | Tail `U` = 1, 49 stations (every 2 mm) |
| --- | --- | --- | --- |
| `n₀/2` | 164 | 255 of 257; 7 outside tolerance | 18 of 18; 31 outside tolerance |
| `n₀` | 127 | 241 | 49 |
| `n₀ + 1` | 153 | 238 | 49 |
| `2n₀` | 167 | 225 | 48 |
| `4n₀` | 154 | 227 | 49 |
| `8n₀` | 155 | 237 | not run |

Replaying each alternative's sequence over those outcomes gives the "stations left exhausted"
column of the comparison table above.

*Repeatability and sensitivity.* Four stations at four counts, each repeated four times in one
process and again in a second process, gave the same 128 answers. Moving the slice height by
1e-12 mm at two stations changed the answer at `n₀`, `2n₀` and `4n₀`, while `n₀/2` succeeded in all
12 of those trials — matching a 7.1e-15 mm change recorded under OQ-DES-CW36.

*The survey's build logs.* None of 202 tail build stations, across seven `U`, needed a retry. Of 82
nose build stations, 10 retried, and both retries at `U` = 4 succeeded only on `4n₀`.

*Alternative 3, tried.* The nose `U` = 3 wall check was rerun with alternative 3 patched in memory.
It no longer stopped; the wall came out at 87 790.1477 mm³, identical to today's build; and its
only failed check was the rung cross-check, which expects the count to double at every rung.
`tests/test_geometry_bridge_eroded_arc.py` pins the four exhausted stations and is marked as an
expected failure until a ladder is chosen.

*2026-11-27.* Whether a raw arc can be offset without the rebuild, measured on today's two shapes
because the reason recorded for the rebuild, a chain of up to 64 edges some under 0.05 mm, turned
out to describe only the tail's patches. At every
station of four cell bodies (every 0.5 mm on the noses, every 2 mm on the tail), the raw arc and
the shipped refit at `n₀` were each offset with the call `eroded_arc` makes. Each result was then
checked both ways: every point of the offset must lie `t` from the arc, and every point of the arc
must lie `t` from the offset. The second check catches an offset that comes back short or in
pieces.

| | Nose `U` = 1 | Nose `U` = 3 | Nose `U` = 4 | Tail `U` = 1 |
| --- | --- | --- | --- | --- |
| Stations | 84 | 264 | 348 | 49 |
| Edges in the arc (shortest) | 4 (0.42 mm) | 4 (1.25 mm) | 4 (1.67 mm) | 32 (0.045 mm) |
| Raw arc: refused | 3 | 1 | 10 | 0 |
| Raw arc: returned in pieces | 2 | 0 | 0 | 20 |
| Raw arc: usable, worst error | 79, 0.00016 mm | 263, 0.00001 mm | 338, 0.00001 mm | 29, 0.0017 mm |
| Refit at `n₀`: refused | 21 | 24 | 51 | 0 |
| Refit: worst error | 0.00098 mm | 0.0024 mm | 0.0023 mm | 0.0041 mm |
| Neither usable | 1 | 1 | 0 | 0 |
| Mean time per offset, raw / refit | 0.03 / 0.24 s | 0.02 / 0.18 s | 0.03 / 0.57 s | 0.19 / 0.29 s |

At the four nose `U` = 3 stations that exhaust today's ladder, the raw arc offset correctly to
0.000006 mm. At the two stations where neither offset was usable, today's ladder succeeded on its
second rung (`2n₀`) in the 2026-11-26 scan. Every raw nose offset that succeeded lay inside the arc
and in one piece, except two at `U` = 1 that came back in two pieces. About half the raw nose
offsets (141 at `U` = 3, 137 at `U` = 4) contain one degenerate edge, a circular join about 1e-8 mm
long that the kernel cannot discretize on its own. The wire is still valid, and discretizing the
whole wire, as `eroded_arc` does, succeeded at all five such stations tried, including the four
exhausted ones. On the tail, the pieces miss up to 1.15 mm of the arc. (One tail offset was first
recorded here as lying on the wrong side of the arc; corrected 2026-11-29: the test compared mean
radii, and a point-by-point check found every one of its points inward of the arc.) One refit offset at `U` = 4 took 102 s, against under 2 s for every other.

The same measurement corrects the reading of OQ-DES-CW43's bias. A refit that lies inside the true
surface puts the interior deeper, so it makes the modeled wall thicker, not thinner.

*2026-11-29.* Where along the curve a refusal comes from, found by offsetting parts of it. Every
measurement used the call `eroded_arc` makes and judged the result by the offset check, with a
tolerance of 0.005 mm. The curves were today's nose cell arcs, raw and refit at `n₀`, `2n₀` and
`4n₀`, at stations the 2026-11-27 scan found refused. A part of a B-spline was cut out as a
B-spline segment of the same curve, not as a trimmed reference to it.

*At one station, short pieces never fail.* At `U` = 3, z = -83.9998 mm, the refit at all three
rungs was refused, yet every 2 mm window along the 131 mm arc passed. Bisecting found no failing
half shorter than 32.8 mm, because the halves of the failing pieces passed. Windows that start at
the end on the 45° cell plane (x = y) fail or pass by where they stop: at `n₀`, 5.25 to 9.75 mm
long fails, 10 to 22.5 mm passes, and from 22.75 mm on it fails again. The failure did not depend on
the wall: every `t` from 0.3 to 1.2 mm was refused.

*Trimming the 45° end clears it.* At 34 refused offsets on the nose at `U` = 1, 3 and 4 (7 raw,
27 refit), the curve was trimmed by 0.0001 to 8 mm at each end in turn. Every one of these arcs
starts on the 45° plane and ends on the x = 0 plane.

| Trim off the 45° end that first clears the offset | Cases |
| --- | --- |
| 0.0001 mm, the smallest tried | 10 |
| Over 0.0001 mm, up to 0.01 mm | 6 |
| Over 0.01 mm, up to 0.25 mm | 12 |
| Over 0.25 mm, up to 1 mm | 5 |
| None up to 8 mm | 1 |

Trimming the x = 0 end cleared 10 of the 34, never one that the 45° end did not also clear. The
half of the curve holding the 45° end was refused in 27 cases, and the other half in none; in the
other 7, both halves passed. At the refits, the trim that clears is at most about one knot span
(0.03 to 0.25 mm, by rung). The curve's smallest radius on the offset side was 14 mm at the station
above, against a 0.6 mm wall. A trim of 0.0001 mm leaves the geometry practically unchanged, so
whatever makes that end fail, the kernel is sensitive to it at the scale of rounding. The one
exception is the raw arc at `U` = 4, z = -40.9994 mm, which no trim of either end cleared. A 35th
case, a refit at `U` = 4, z = -171.4994 mm at `4n₀`, first read as an offset on the wrong side of
the arc; a point-by-point check found all 645 of its points inward, so it was usable and is not
counted. The first side test compared mean positions, which an offset that loses most of its
length at one end can shift outward. Data:
[cw37_offset_end_trim.csv](../data/cw37_offset_end_trim.csv).

*Extending past the plane and cutting after.* At `U` = 3, each curve was lengthened by 0.5, 2 or
5 mm beyond both cell planes, offset, and the offset cut back at the planes. Two extensions were
tried, each joined to the curve as a separate edge: the curve's own mirror image across each plane;
and a straight line along the end tangent.

| `U` = 3 | Mirror, 0.5 / 2 / 5 mm | Tangent line, 0.5 / 2 / 5 mm |
| --- | --- | --- |
| 15 refused today: usable after | 9 / 9 / 12 | 2 / 2 / 1 |
| 15 refused today: usable at some length | 14 | 2 |
| 17 usable today: refused after | 0 / 1 / 0 | 0 / 0 / 0 |

Every usable result was within 0.0018 mm of `t` both ways, no worse than the unextended offsets.
The mirror helped most of the time, but not at every length, and once it broke a curve that passes
today; the tangent line almost never helped. Neither joint is smooth, as the next paragraph
measures. The same builder failed at `U` = 1, on curves that pass today as well, so that run
measured the builder and is not reported. Data:
[cw37_offset_extension_u3.csv](../data/cw37_offset_extension_u3.csv).

*The refit's end is tilted, and mostly at the 45° end.* The refit's poles are the samples, and a
clamped cubic leaves its end along the first chord rather than the arc's tangent. Measured at 54
refits on the nose at `U` = 1, 3 and 4, the end tangent is off square to the 45° plane by
0.00024 to 0.0052 rad, halving with each rung as the pole spacing halves. At the x = 0 end it is
off by at most 0.00096 rad; the median ratio between the two ends is 14 at `U` = 1, 20 at `U` = 3
and 41 at `U` = 4. A chord's tilt grows with the curvature it spans, so the section bends more where
it meets the 45° plane than at the x = 0 plane. Reflecting a curve that meets a plane square
continues it with matching tangent and curvature, but one tilted by an angle θ reflects with a kink
of 2θ: measured, 0.0017 to 0.0084 rad at the mirror joints at `U` = 3 and 4, with equal curvature
on both sides. The tangent line joins with no kink, but drops the curvature from that of the curve
(0.0026 to 0.030 per mm) to zero.

*A smooth extension clears nearly all of it.* The samples were continued past each plane by their
own mirror images, and one cubic B-spline was built over the extended set as the refit is, so the
curve runs through the plane with no joint and no end there. It was offset, cut back at the planes,
and judged as before, at the refits of the stations above and of several that pass today.

| Smooth extension | 0.5 mm | 2 mm | 5 mm |
| --- | --- | --- | --- |
| 29 refits refused today: usable after | 16 | 21 | 28 |
| 25 refits usable today: refused after | 5 | 1 | 0 |

At 5 mm, the one refit still refused was at `U` = 3, z = -19.9995 mm at `n₀`, whose `2n₀` passes
today. Every usable result was within 0.0018 mm of `t` both ways. Data:
[cw37_offset_smooth_extension.csv](../data/cw37_offset_smooth_extension.csv).

*Rotation changes nothing.* All 92 constructions at the stations above, refused or not, were also
offset after rotating them about z by 1°, 10°, 22.5°, ±45° and 90°. 91 gave the same result at every
angle; the raw arc at `U` = 4, z = -86.9994 mm passed at 1° only. Which way the end tangent points
in the coordinate frame is therefore not the cause; what fails is decided by the curve's own shape.

Not established: what at the 45° end the kernel fails on. The end's tilt and the section's bend
there both separate it from the x = 0 end, and the smooth extension removes both, so these
measurements do not tell them apart. The raw arc, which has no clamped end, also fails there,
although it meets each plane square to within 1.5e-11 rad on the nose (measured below), so at the
raw arc the end tilt is not the cause.

*How the smooth extension depends on its length (partial).* The extension is a whole number `m` of
mirrored samples, so its length is `m` times the sample spacing `h`: about 0.11 mm at `U` = 1, set
by the 400-point floor, and 0.25 mm at `U` = 3 and 4 at `n₀`. The lengths 0.5, 2 and 5 mm above were
therefore 2, 8 and 20 samples at `U` = 3. A scan steps `m` from 1 upward at refused stations, and at
each `m` extends both ends, the 45° end only, and the x = 0 end only. Where extending both ends
still fails, it trims the new outer ends by 0.0001 to 0.1 mm to find which end now fails. The
wall is 0.6 mm at every `U`, and the sample spacing does not follow `U`, so neither scales with the
part. At the time of writing the scan had covered the first station of each of four runs, and a
second at `U` = 1; the rest are to follow.

| Station | `h` | Lengths scanned | Both ends extended: failed | Longest that failed | 45° end only: failed | x = 0 end only: failed |
| --- | --- | --- | --- | --- | --- | --- |
| `U` = 1, z = -33.4994 mm, `n₀` | 0.115 mm | 40, to 4.6 mm | 12 | 4.12 mm | 6 | 20 |
| `U` = 1, z = -25.4994 mm, `n₀` | 0.107 mm | 12, to 1.3 mm | 4 | 0.85 mm | 2 | 3 |
| `U` = 3, z = -83.9998 mm, `n₀` | 0.251 mm | 26, to 6.5 mm | 6 | 2.76 mm | 4 | 14 |
| `U` = 3, z = -83.9998 mm, `2n₀` | 0.125 mm | 25, to 3.1 mm | 3 | 0.75 mm | 5 | 5 |
| `U` = 4, z = -130.4994 mm, `n₀` | 0.251 mm | 12, to 3.0 mm | 3 | 3.01 mm | 4 | 7 |

What it shows so far:

- *Short extensions move the failure outward.* Of the 28 lengths that failed with both ends
  extended, 23 were cleared by trimming the new end beyond the 45° plane, and 4 by trimming the new
  end beyond the x = 0 plane. A mirror extension continues the section's bend past the 45° plane,
  so a short one puts a new clamped end in the same bend.
- *Extending only the x = 0 end fails most*, because it leaves the 45° end as it is, and it fails
  at lengths up to the longest scanned. Extending only the 45° end does about as well as extending
  both.
- *Failure does not stop at a threshold.* Past the first few samples, failures thin out but recur
  scattered along the scan: at `U` = 1, z = -33.4994 mm, 7 of the 12 failures are beyond 1 mm, the
  last at 4.12 mm. At the `U` = 3 station at `n₀`, every length beyond 2.76 mm, up to 6.5 mm, passed.
- *Not yet a test of linear scaling with `U`.* That would make the needed length at `U` = 4 four
  times that at `U` = 1, following the radius of the bend at the 45° end. So far the
  `U` = 1 station needs the longest extension of any, which runs the other way, but with one or
  two stations per `U` and the scan unfinished this does not decide it. The radius at each
  station's 45° end has not yet been measured, and it is needed to tell scaling with `U` from
  scaling with the local bend, which also varies with z within one part.

Data so far: [cw37_offset_extension_length.csv](../data/cw37_offset_extension_length.csv).

*The raw arc, extended exactly.* Every extension above was built from the refit. This one uses
only the raw arc. At every station of the four cell bodies of the 2026-11-27 scan, the raw arc was
continued past each cell plane by its own edges, cut out as B-spline segments of the same curves and
mirrored across that plane, 0.5, 1, 2 or 5 mm of them, or the whole arc. The extended wire was
offset, cut back at the planes, and judged as before: one piece, within 0.005 mm of `t` both ways,
every point inward of the arc. Nothing was sampled or refit. The mirrored edges meet the arc's ends
with gaps of a few µm, which the builder closes with a vertex tolerance of 2e-5 mm.

The raw arc meets the planes square. At every station of all four bodies, each end lies within
4.4e-14 mm of its plane, and its tangent is off square by at most 1.5e-11 rad on the nose and
3.2e-10 rad on the tail. Mirroring it across a plane therefore continues it with no kink and with
matching curvature, which the refit could not do.

| | Nose `U` = 1 | Nose `U` = 3 | Nose `U` = 4 | Tail `U` = 1 |
| --- | --- | --- | --- | --- |
| Stations | 84 | 260 | 348 | 49 |
| Raw arc unextended: refused / in pieces / kernel error | 3 / 2 / 0 | 1 / 0 / 1 | 10 / 0 / 0 | 0 / 20 / 0 |
| Of those, usable with a 0.5 to 2 mm extension | 3 of 5 | 1 of 2 | 9 of 10 | 0 of 20 |
| Usable unextended, failed with a 0.5 to 5 mm extension | 4 | 0 | 3 | 1 |
| Whole-arc mirror | 23 refused, 3 errors | could not be built | could not be built | 4 usable |

The unextended results repeat the 2026-11-27 scan's. Where an extension made a refused raw nose
arc usable, 0.5 mm was enough at 10 of the 13, 1 mm at one, and 2 mm at two. Longer was not better: at
`U` = 4, 5 mm left 6 refused, against 3 at 1 and 2 mm. On the nose, the arcs still not usable at any
length are `U` = 3, z = -49.9995 mm, a kernel error in the cut back at the planes, and `U` = 4,
z = -29.4994 mm. The two `U` = 1 arcs in pieces stayed in pieces. No extension changed any tail
arc in pieces. Every usable result was within 0.00016 mm of `t` both ways on the nose, and
0.0017 mm on the tail. An exact extension clears most of the raw nose arc's few refusals, but it
also breaks some arcs that were usable, so it is not a cure. Data:
[cw37_offset_raw_mirror.csv](../data/cw37_offset_raw_mirror.csv).

*The tail's section has radii far below its wall.* At the 20 tail stations where the raw arc's
offset comes back in pieces, the pieces are separated by 0.03 to 0.9 mm, measured at five of them,
and they leave out whole edges of the arc. These are missing lengths of offset, not ends a few µm
apart that failed to chain. The tail's arc is a chain of 32 edges. At every station, the curvature
along each edge was sampled every 0.005 mm, and the tangent angle measured at every joint. At each
station's three sharpest edges, the curvature was compared with that of the plane section of the
STEP surface as OpenVSP wrote it, at the same point, from the surface's second fundamental form.

The OpenVSP model's tail is a loft from a 100 × 100 mm rounded rectangle to a 60 × 30 mm one, both
with 10 mm corner radii, so no radius smaller than 10 mm is intended anywhere in it. What was
measured at `U` = 1, every 2 mm from z = -99 mm, the end of the cell nearest the midbody, to
z = -3 mm:

| z (mm) | Smallest radius in the STEP surface | On edge | Edge length | Offset |
| --- | --- | --- | --- | --- |
| -99 to -91 | 8.7 to 8.9 mm | 10, 20, 26 | 0.19 to 0.25 mm | one piece |
| -89 | 8.3 mm | 5 | 0.50 mm | one piece |
| -77 | 2.4 mm | 5 | 0.47 mm | one piece |
| -67 | 1.0 mm | 5 | 0.43 mm | one piece |
| -59 | 0.61 mm | 5 | 0.40 mm | three pieces |
| -45 | 0.30 mm | 5 | 0.34 mm | one piece |
| -27 | 0.17 mm | 5 | 0.26 mm | two pieces |
| -19 | 0.14 mm | 26 | 0.054 mm | two pieces |
| -3 | 1.1 mm | 1 | 0.093 mm | two pieces |

- *The small radii are in the surface as exported.* Each sits on a short edge, 0.05 to 0.5 mm long,
  that crosses a narrow strip of the STEP surface: edges 5 and 10 on STEP face 4, edges 20 and 26 on
  face 7. At 113 of the measured peaks, the STEP surface's section curvature matched the edge's
  within 20 %. It also matched the surface after `oml_blank`'s conditioning, to three figures at
  the three stations where that was checked. So the conditioning neither causes them nor removes
  them.
- *They tighten steadily toward the aft end.* Edge 5's radius falls from 8.3 mm at z = -89 mm to
  0.17 mm at z = -27 mm, and edge 26's from 1.9 mm at -65 to 0.14 mm at -19. A radius below the
  0.6 mm wall occurs at 27 of the 49 stations, every one from z = -57 mm to z = -5 mm. The smallest is
  0.14 mm, 1/70 of the intended 10 mm. Where the radius of the convex side falls below `t`, the
  inward offset of that stretch folds over itself, so a correct offset there is not even defined.
- *The joints are smooth.* No joint has a tangent angle above 5e-6 rad, and the gaps between edge
  ends are at most 2.2 µm.
- *Some peaks are in the section edge only.* At 34 peaks, the section edge was tighter than the
  STEP surface's section by more than 20 %. At the end of edge 6, it reaches 0.18 to 2.3 mm where the
  surface is 10 to 12 mm. At edge 22, it reaches 0.03 to 0.41 mm where the surface is 0.11 to
  8.5 mm. The section edge is the kernel's approximation of the plane's intersection with the
  surface, and it hooks at these ends. At 6 other stations the surface matched edge 22's peak, at
  0.15 to 0.33 mm.
- *What decides the split is not established.* A radius below `t` is neither necessary nor
  sufficient: z = -63 mm splits with its smallest surface radius at 0.78 mm, and 11 stations with
  radii of 0.18 to 0.36 mm offset in one piece. At z = -63 mm, the missing length is the whole of
  edge 18, an edge whose curvature stays under 0.02 /mm and whose joints are smooth. At z = -15 mm,
  the missing lengths are edges 6, 21 and 26 and the joint between 22 and 23, all at or beside a
  peak of one kind or the other.

Both kinds of feature are defects for this design's purposes, whatever their share in the split.
The radii in the surface fall to 1/70 of the model's 10 mm corners. The hooks in the section edges
are features of the slicing, not of the surface. The tail's offsets cannot be made right by any
treatment of the offset alone: the OML they are taken from is wrong first. Data:
[cw37_tail_section_curvature.csv](../data/cw37_tail_section_curvature.csv).

**Superseded by**

The decision of 2026-11-30 to build the OML in FreeCAD, exactly, from its definition, and to stop
using OpenVSP's STEP export ([oml.md](oml.md), Status). That decision was taken directly rather
than through a question of its own; the heading names
[OQ-DES-OML1](oml.md#open-questions) because the format requires a question, and OML1's decision
is the one that commits the OML to exact construction. A ladder is a rule for retrying the offset
of a refit of a slice of the imported surface, and the evidence above traced the refusals to that
surface and to the refit. On the nose, the imported surface has a curvature ridge where OpenVSP's
loft blends a circle into a rounded rectangle ([oml.md §1.1](oml.md#11-the-loft-overshoots-where-it-blends-two-kinds-of-cross-section)).
On the tail, it narrows to radii of 0.14 mm against a 0.6 mm wall ([oml.md §1.2](oml.md#12-the-tails-surface-narrows-to-radii-far-below-its-wall)).
The refit tilts the arc's ends off the cell planes, which the raw arc meets square. Exact geometry
is not refit, so with the new OML there is no refit whose ladder this question could choose.

**Caveats**

- Until the new OML replaces `oml_blank`, the construction keeps today's ladder, and a large nose
  can still exhaust it by chance. The strict-xfail regression that pins the four exhausted nose
  `U` = 3 stations stays in place.
- That the exact OML removes every refusal is expected, not measured. Unextended, the raw nose arc
  was refused or came back in pieces at 17 of 692 stations, which were not each traced to the
  ridge. [oml.md](oml.md)'s test `test_oml_cowl_offsets_not_refused` pins the stations this
  question recorded.
- The offset check defined in the Problem (one piece, inside the arc, every point within a
  tolerance of `t` from the arc both ways) is retained: the cowl construction on the new OML still
  offsets sections, and the same test applies it. Its tolerance is still not set.
- OQ-DES-CW43, how the refit is built from its samples, loses its subject with this decision and
  is left for its own closing.

### OQ-DES-CW38 — A tail wall's volume moves while every operand the instrument can see is identical — OPEN

**Problem**

Between the revision before the *units conversion* (the change that restated the module's stored
constants in meters instead of millimeters) and the revision after it, a `tail_shell`'s finished
wall volume moved from 23 617.2932 to 23 617.3047 mm³: a change of 0.0115 mm³, or
0.0115/23 617.2932 = $4.9 \times 10^{-7}$ relative. The conversion changed no geometry, so a moved
figure is a defect in the conversion, an effect of the geometry engine (the *kernel*, OpenCASCADE),
or an artifact of the measurement, and it has to be one of the three.

Measured 2026-11-02, it is none of the ones already understood. The nose's equivalent movement has
a known cause, resolved as OQ-DES-CW36. The construction fits a curve through points sampled on each
station's section and offsets it inward by the wall thickness (`makeOffset2D`); when the kernel's
offset fails, it refits through more points and tries again, a ladder of *rungs*. On the nose one offset sits on its own failure boundary, so a difference in the last bit of a
station's height flips which rung builds the part. **That mechanism
is excluded here from both sides.** Going forward through the construction, the tail's fitted
interior surface (294462.4022 mm3), its closed cavity (290850.6976 mm3) and its notched blank are
**bit-identical** across the two revisions; the divergence appears only at the cell-wall step —
`notched.cut(inside)`, `_extend_across_cell`, `_strip_seam` and the `common` with the cell — which
is downstream of the offset entirely. Going backward from the mechanism, a tail build prints **no
offset-ladder line at all**, meaning every one of its 23 stations offset at the first rung, so
there is no rung difference available to explain anything.

Each revision also reproduces *itself* bit-for-bit on repeated builds, so this is not run-to-run
noise. It is a deterministic difference between two revisions, arising at a step whose inputs
compare as identical:

```mermaid
flowchart LR
    fit["fitted interior surface<br/>294 462.4022 mm³<br/>identical"] --> cav["closed cavity<br/>290 850.6976 mm³<br/>identical"]
    blank["notched blank<br/>identical"] --> step
    cav --> step["cell-wall step:<br/>notched.cut(inside),<br/>_extend_across_cell,<br/>_strip_seam,<br/>common with the cell"]
    step --> wall["finished wall<br/>23 617.2932 → 23 617.3047 mm³<br/>differs by 4.9e-7"]
```

**The instrument is the part of this that is least established.** "Bit-identical" above means
identical under `solid_measure.solid_identity`, which compares solid, face, edge and vertex counts,
the validity flag, the analytic volume and area, the bounding box, and every vertex coordinate.
It does **not** compare the underlying surfaces. A B-spline face is defined by a grid of control
points (its *poles*) and by *knots*, the parameter values where its polynomial pieces join, each with
a *multiplicity* that sets how smoothly they join; none of these is compared. Two faces can therefore agree on every quantity that function records while
differing in the last bits of their control points, and a boolean cut is computed from the surfaces,
not from the vertices. This subsystem has produced four instruments that each gave a plausible
wrong answer about a distance, and the whole of OQ-DES-CW36 began with a volume comparison made on
a tessellation instead of a solid, so an unexamined instrument is the first thing to doubt here
rather than the last.

**Impact.** Small and bounded, which is why this is a question about what the documentation may
claim rather than about a part. 4.9e-7 on a volume approaches no tolerance; `WALL_TOL` is 0.010 mm
and the wall-thickness statistics, station set, THIN flags and verdicts for this part are all
bit-identical across the two revisions. The practical consequence is that
[cowl_interior_surface.md §10.0](cowl_interior_surface.md) states a 1e-5 reproducibility floor whose
stated mechanism covers the nose only, and tells a tail reader to apply the same floor for a reason
that is explicitly not the stated one.

*Re-posed 2026-12-25: given its terms (units conversion, kernel, offset rungs, poles, knots,
multiplicity), the relative change worked out, and a diagram of the construction marking where the
two revisions agree and where they first differ. The question, the alternatives and the measurements
are unchanged.*

**Alternatives**

1. **Accept it as covered by the stated floor.** Leave §10.0 as it is: the floor is 1e-5, this
   effect is 5e-7, and the document already says the cause is unidentified. *Benefits.* costs
   nothing, and the statement is honest as written. *Drawbacks.* an unattributed deterministic
   difference is the shape of a real defect that happens to be small today, and nothing would
   notice if a later change made it large. It also leaves the project asserting a floor it has
   explained for one cowl kind out of two. *Prerequisites.* none.

2. **Sharpen the instrument, then re-compare.** Extend `solid_identity` to compare the surfaces
   themselves — poles, knots and multiplicities per face, under a canonical face ordering — and
   re-run the comparison on the two revisions' saved cell-wall operands. *Benefits.* settles
   whether the premise of this question is even true. If the operands differ, the question becomes
   an ordinary one about where in the conversion they diverged; if they genuinely do not, the
   question becomes a real one about the kernel and is worth the cost of alternative 3. It also
   leaves a better instrument behind for every future comparison of this kind. *Drawbacks.* face
   ordering is not stable between builds, so the comparison needs a canonical ordering before it
   can mean anything, which is the bulk of the work. *Prerequisites.* a `tail_shell` build at each
   revision — roughly 20 minutes each — unless the shapes from the 2026-11-02 runs are still saved.

3. **Bisect the cell-wall step.** Capture and compare each intermediate solid through
   `notched.cut(inside)`, `_extend_across_cell`, `_strip_seam` and the `common`, to find the first
   one that differs. *Benefits.* localizes the effect to a single kernel call, which is what any
   real explanation has to start from. *Drawbacks.* without alternative 2 it compares those
   intermediates with the same instrument that produced the puzzle, so a null result at every step
   would be uninformative in exactly the way this question is about. *Prerequisites.* alternative 2,
   or an explicit decision to accept the weaker instrument.

4. **Treat it as kernel non-determinism and check for it.** Add a repeated-build check that fails
   when two builds of one part at one revision disagree. *Benefits.* catches the general class
   rather than this instance. *Drawbacks.* measured not to apply — each revision already reproduces
   itself exactly, so this check would pass today and say nothing about the difference actually
   seen. *Prerequisites.* none, but the evidence currently contradicts the premise.

**Recommendation**

**Recommendation.** Alternative 2, before deciding anything else. The question as written rests on
"identical operands, different result", and that claim is only as strong as a function that does not
look at the surfaces the boolean actually consumes. It is cheap relative to the others, it is the
only one that can make the question go away rather than grow, and whichever way it comes out the
project is left with an instrument that can tell two solids apart properly. If it shows the
operands truly are identical, alternative 3 becomes worth its cost; if it shows they are not, this
stops being a kernel question at all.

### OQ-DES-CW39 — The rib-cut residue check cannot tell a failed cut from a clean one — RESOLVED 2026-11-19

**Problem**

**Problem.** The cowl's interior cavity is built by fitting a smooth surface inside the outer skin,
then cutting a *rib tool* out of it. The rib tool is the union of eleven solids, each a notch shape
grown by the wall thickness `t` = 0.6 mm (6.0e-4 m); where it is cut out of the cavity, wall
material remains, and those ribs are what bridge the buttress slots so the wall stays one piece.
After the cut, `cowl_interior.cavity`'s `cut_and_check` verifies it with one boolean: the
*residue*, `cut.common((tool,), RIB_CUT_FUZZ_MM)`, the part of the rib tool still inside the cut
cavity.

**Alternatives**

1. **Keep the volume residue as it is.** Benefit: no cost. Drawback: measured blind to a complete
   failure on real operands.
2. **Residue per rib.** Run the same `common` against each of the eleven rib solids separately.
   Benefit: smaller operands, and measured to find five of the six failed ribs on this cavity at 16-28
   s each. Drawback: it missed the sixth, so it is still a boolean checking a boolean and can share
   the failure.
3. **Point containment, with no boolean.** Sample points strictly inside each rib where it lies
   inside the smooth surface (inside both by `isInside`), at a fixed spacing, and require that the cut
   cavity contains none of them. Benefit: independent of the boolean that failed, so it cannot fail
   the same way. Drawback: a sample spacing bounds what it can see -- a residue thinner than the
   spacing can be missed -- so it complements alternative 1 rather than replacing it.
4. **Section comparison at the existing scan stations.** At each post-cut scan station, intersect
   the cavity's section with the rib tool's section in 2D and require no area. Benefit: reuses the
   stations the post-cut pass already scans. Drawback: still booleans.
5. **Volume accounting.** Require the cut to have removed what the rib tool overlaps: smooth volume
   minus cut volume against the overlap volume. Benefit: one comparison. Drawback: the volume
   instrument is wrong by 0.16-0.24 % on these B-spline solids (IP-FC-119), about 13 000-19 000 mm3 on
   an 8.0e6 mm3 cavity, larger than the 8641.5 mm3 signal.
6. **Rely on the downstream refusals and fix the message.** Leave detection to the finished-wall
   gap and the solid count, and make the post-cut refusal say that a gap near `t` everywhere can be an
   uncut rib. Benefit: cheapest. Drawback: detects only failures that sever the wall or thin a
   measured section, and late, after the re-cut rounds.

**Recommendation**

Alternative 3, kept beside alternative 1, with alternative 6's message change made regardless. The
defect is that the only check on the rib cut is the same kind of operation on the same operands as
the cut it checks, so it fails with it; a point test is the one option here that does not share
that failure, and the failure it must catch -- a whole rib left uncut -- is the easiest thing for a
point test to see.

**Decision**

**Resolved by requirement, not by choice.** The question was filed as a menu of six detection
methods with a recommendation. The maintainer's direction: the answer follows from the requirement
-- detect a failed rib cut with no false negatives and no false positives -- with the method
selected on evidence of suitability for the failure mode and proven reliability. Applied in
[cowl_interior_surface.md §7.2](cowl_interior_surface.md): every method measured so far is
eliminated by its own evidence (three booleans each produced a measured false negative; volume
accounting cannot resolve the threshold; the sampled methods cannot see a residue smaller than their
spacing at the 0.01 mm threshold), so the requirement calls for an exact detector, and finding and
qualifying one is IP-FC-169 against the criteria in §7.2.

**Rationale**

Given with the decision.

**Caveats**

**One premise of the question as filed was wrong.** It said the post-cut refusal "pointed this
investigation at station density". The refusal's message already says that a gap approaching `t` is
material absent and that more stations will not close it. The diagnosis went astray for other
reasons, chiefly the dose harness's unit defects (IP-FC-146).

**Where it is recorded**

[cowl_interior_surface.md §7.2](cowl_interior_surface.md) sets out the requirement and the
methods it eliminated.

### OQ-DES-CW40 — An exact rib-cut detector needs an inner offset the kernel cannot build — RESOLVED 2026-11-23

**Problem**

Before the interior cavity is cut, each buttress cutting tool is dilated by the wall thickness `t`
into a rib tool, and the fused rib tools are cut from the cavity. When that cut fails, rib material
is left in the cavity, and the finished wall is missing it. A detector for that failure must flag
every residue deeper than `WALL_TOL_M` (ε = 0.01 mm) past the tool's boundary, and nothing
shallower.

**Alternatives**

1. **Dilate each rib as an exact Minkowski sum.** Build each rib as the convex hull of its 48
   copies, after splitting the five non-convex slabs into convex parts. Benefit: Every face of the
   tool is a plane, so its inner offset can be built exactly from planes, cylinders and balls, with no
   kernel offset. Drawback: It changes production geometry, so the wall changes by up to the valley
   depth and the cut needs requalifying.
2. **Keep the tool and build its inner offset in project code.** That means the tool minus the
   union of every face's ε-neighborhood: a prism for each face, a cylinder for each edge and a sphere
   for each vertex. Benefit: No production change. Drawback: 2,740 faces means thousands of
   boolean operands, on the tool whose booleans are the failures this question started from.
3. **Restate the requirement as a band.** Keep "no false positive below ε" and allow false
   negatives up to `ε + β`. Benefit: No construction work beyond what exists. Drawback: `β` is not
   bounded today.

**Recommendation**

**Alternative 1, but the evidence it needs comes first.** It is the only route whose detector rests
on geometry that can be built exactly, rather than on a kernel operation already measured failing
on this tool: the tool minus a prism ε deep under every face, a cylinder of radius ε along every
concave edge, and a ball of radius ε at each end of one. (This was first written as each convex
part's planes moved in by ε plus cylinders at the creases, which misses a slab 2ε thick wherever
two parts abut.)

**Decision**

**Alternative 1, with planar ribs.** The user adopted planar ribs on 2026-11-23. Each rib
tool is to be built as `rib_hull.dilate_planar` builds it, in place of today's union of 48 copies
of its slab moved around a circle of radius `t`:
- each slab is split at its bends into convex parts;
- each part is an intersection of half-spaces: every face plane moved out by `t` times the
  horizontal length of its unit normal, plus a bevel plane along the bisector of any convex edge
  whose face normals differ by more than 90 degrees.

The result contains the round dilation in the layer plane, so no wall is thinner than `t`. Some
corners are thicker: a right-angle corner stays square and reaches at most `t·√2` from the slab.
This takes the place of the exact Minkowski sum with the 48-gon that Alternative 1 first proposed.

The failed-cut detector is the one Alternative 1 called for. It measures the cavity's distance to
the tool's inner offset by ε (`WALL_TOL_M`, 0.01 mm), built exactly from the tool's own planes,
cylinders and balls (`rib_hull.inner_offset`). A distance within 1e-7 mm flags a failed cut
(`rib_hull.reaches`).

**Rationale**

- The user's design input: a rib's inner corners need not be round. A chamfer or a square corner
  is acceptable, so long as no wall of the U-shaped rib gets thinner than the extrusion width,
  because the slicer renders the wall correctly as long as that holds. The 48-gon existed only to
  approximate a round corner.
- The user sliced planar shells of the `U` = 1.0 nose and tail, and judged the geometry correct
  and compatible with the slicer when the wall thickness matches the slicer's extrusion width.
- On the `U` = 3.0 tail, planar ribs cut the dose that fails the shipped ribs in 5 of 5 runs. The
  tool has 125 faces against 2,122 for the hull tool. Its inner offset is built and qualified, and
  the detector gave no wrong verdict in 41 cases with a known answer. The tail shell built in
  21 minutes, against 91 to 102 with the shipped ribs.

**Caveats**

- *The wall must match the slicer's line width.* The shell's wall is
  `cowl_n_perimeters × extrusion_width`, 0.6 mm by default. OrcaSlicer lays a 0.62 mm line for a
  0.6 mm nozzle, and with that nozzle the 0.6 mm walls did not survive slicing. The user is
  bringing the model's setting into line with the slicer's.
- *The detector must use the inner offset of the tool that cut the cavity.* Against a larger
  tool's offset, a correct cut is flagged.
- *It has not been shown on a real failed cut.* With planar ribs no failure has been produced. It
  was qualified on synthetic residues, the 30-degree apex and three real clean cavities.
- *A kernel cut can hang while the inner offset is built.* None did with planar ribs, but only a
  time limit set by a separate process can stop one.
- *Production is unchanged by this decision.* `cowl_interior.dilated_notches` still builds the
  48-gon union, and `cut_and_check` still checks the volume residue. Implementing the decision is
  separate work.
- *OQ-DES-CW32 was closed on this decision.* Planar ribs have no facet count, so once they are built
  in production the 48-gon's solidity floor no longer applies.

**Where it is recorded**

The construction, the measurements behind the decision, and the qualification are in
[cowl_interior_surface.md §7.2.1](cowl_interior_surface.md). The raw data for the inner offset
and the detector is in [planar_rib_inner_offset.csv](../data/planar_rib_inner_offset.csv) and
[planar_rib_detector_cases.csv](../data/planar_rib_detector_cases.csv).

### OQ-DES-CW41 — A kernel cut that never returns would stall a build that checks its rib cut exactly — RESOLVED 2026-11-23

**Problem**

An implementation-planning question, raised by `/impl update` on 2026-11-23. OQ-DES-CW40 decided
that the rib cut is checked against the rib tool's inner offset by ε = `WALL_TOL_M` (0.01 mm),
which `rib_hull.inner_offset` builds from thousands of kernel cuts, one 20 mm cube of the tool at
a time. A kernel cut can fail to return, and only a separate process can stop one. The build checks
the rib cut in-process, and no build runner has a time limit on a build. On the `U` = 3.0 tail,
the 48-gon tool's largest solid had 4 of 3,584 cells never return. Planar ribs had 0 of 12,600,
but that excludes nothing. A hang in production would stall a build, and a sweep, with no message.
The offset costs about 5.5 minutes of cutting on that tail, against a 21-minute build.

**Alternatives**

1. **Build the inner offset in a separate process with a time limit**, refusing the part when the
   limit runs out. Benefit: a hang becomes a refusal with a message. Drawback: a process boundary
   and a BREP round trip in the build, and a limit to choose.
2. **Give each cell its own time limit, in a pool of worker processes.** Benefit: a hang costs one
   cell, which the existing retries may then finish. Drawback: the most machinery, a persistent
   pool, and a restructured `inner_offset`.
3. **Put the time limit on the whole build.** Benefit: covers every hang in any stage. Drawback:
   builds run from under a minute to about 100 minutes, so one limit is loose or wrong, and the
   report names the build, not the cut.
4. **No limit.** Benefit: no work. Drawback: a hang is a silent stall of a batch job.

**Recommendation**

Alternative 1: the least machinery that turns the one known unbounded wait into a refusal, with a
generous limit, since a healthy offset of the largest tail measured takes under 6 minutes.

**Decision**

Alternative 1. The build builds the rib tool's inner offset in a separate process, and refuses the
part if that process runs past its time limit. A refusal names the cause: the inner offset did not
finish within the limit.

**Rationale**

The user chose the recommended alternative without stating further reasons. Inferred from the
recommendation: it bounds the one known unbounded wait with the least machinery, and turns a
silent stall into a refusal with a message.

**Caveats**

- *The limit is not chosen yet.* It is to be set from the measured cost of the offset, with a
  stated margin, and recorded in [cowl_interior_surface.md §7.2.1](cowl_interior_surface.md)
  when IP-FC-171 sets it. Too tight a limit refuses a slow but healthy build.
- *Only the inner offset is bounded.* A hang in any other stage of the build is still unbounded;
  alternative 3 would cover those, and was not chosen.

**Where it is recorded**

The bound is in [cowl_interior_surface.md §7.2.1](cowl_interior_surface.md), "How it is cut".
IP-FC-171 in [freecad_migration.md](../implementation/freecad_migration.md) implements it.

### OQ-DES-CW42 — The rib-cut detector's first qualification criterion needs a cavity that planar ribs cannot produce — RESOLVED 2026-11-23

**Problem**

An implementation-planning question, raised by `/impl update` on 2026-11-23. The first of the four
qualification criteria in [cowl_interior_surface.md §7.2](cowl_interior_surface.md) required the
rib-cut detector to flag the saved dosed cavity, a real failed cut of the `U` = 3.0 tail with ribs
3, 5, 7, 8, 9 and 10 uncut. The planar detector must be given the inner offset of the tool that made
the cut, and that cavity was cut by the shipped 48-gon ribs, whose inner offset has not been built
(the simpler exact-hull version left 6 of 3,584 cells unbuilt). Planar ribs have produced no failed
cut. So the criterion could not be met, and IP-FC-169 could not finish. The other three criteria
are met.

**Alternatives**

1. **Replace the criterion with a failure made on purpose in a real cavity**: cut a real planar
   cavity with chosen ribs left out, or grown by `t − δ`, and judge it against the full tool's
   offset. Benefit: real geometry with a known answer, at the threshold. Drawback: the residue is
   left by a clean cut of a smaller tool, not shaped like a kernel failure.
2. **Search for a real failure with planar ribs.** Benefit: the failure the detector exists for.
   Drawback: unbounded cost, and it may never find one.
3. **Build the shipped ribs' inner offset, and judge the saved cavity.** Benefit: the criterion as
   written. Drawback: measured to fail on a simpler version of that tool, for ribs being replaced.
4. **Drop the criterion.** Benefit: no work. Drawback: the detector is never shown on a whole real
   cavity.

**Recommendation**

Alternative 1, and judge any real planar failure that alternative 2's work, or production, ever
produces.

**Decision**

As recommended. §7.2's first criterion becomes a failure made on purpose in a real planar cavity,
judged against the full planar tool's inner offset:
- the cavity cut with chosen ribs left out, where the left-out ribs must be flagged and no other;
- the cavity cut with chosen ribs grown by `t − δ` instead of `t`, at δ either side of ε, where
  the verdict must match the residue's depth.

Any real failed cut that planar ribs produce, in the harness or in production, is also to be
judged against the inner offset of the tool that made it.

**Rationale**

The user chose the recommended alternative without stating further reasons. Inferred from the
recommendation: it is cheap, it shows the detector on a whole real cavity with a known answer, and
it tests the threshold on a real rib rather than a synthetic ball.

**Caveats**

- *A residue left by a thinner rib is not δ deep everywhere.* `dilate_planar` moves each face
  plane by `t` times the horizontal length of its unit normal, so a rib grown by `t − δ` leaves a
  layer `δ·|n_h|` thick on a face whose normal is inclined, thinner than δ. The expected verdict
  is set from the residue's true depth past the full tool's boundary, not from δ.
- *It is not a kernel failure.* A real failed cut may have a shape these residues do not, which
  is why any real planar failure is still to be judged.

**Where it is recorded**

The criterion is restated in [cowl_interior_surface.md §7.2](cowl_interior_surface.md), "What any
detector must show before it is used". IP-FC-169 in
[freecad_migration.md](../implementation/freecad_migration.md) carries it out.

### OQ-DES-CW43 — The interior refit uses its samples as its control points, so one count sets both where the arc is observed and how freely the curve may follow it — OPEN

**Problem**

Each cowl's interior surface is built station by station along the part's axis, at a constant wall
thickness `t` (0.6 mm on the shipped parts) inside the outer mold line. At each station the slice of
the outer surface comes back from OpenCASCADE as a chain of B-spline edges, one per surface patch.
How long and fragmented that chain is depends on how each shape's surface is divided into patches.
On today's tail it is up to 64 edges, some under 0.05 mm, and the kernel's 2-D offset refuses it
or returns it in pieces (19 of 81 full sections, 2026-09-02; 20 of 49 cell arcs, 2026-11-27). On
today's nose a cell's arc has 4 edges and mostly offsets as it is (OQ-DES-CW37's alternative 4).
So that one construction serves every shape, it rebuilds the arc everywhere, replacing the chain
with one smooth curve — the *refit* — and offsets that curve inward by `t` to get the interior
contour. The refit stands in for the outer
surface, so any distance between the refit and the true surface carries straight into the wall.

Two different things go into building such a curve:

- A **sample** is an *observation* of the arc: a point on it. The construction takes `n` of them,
  evenly spaced, where `n` is the arc's length over 0.25 mm, clamped to [400, 3000].
- A **fit** is a *description* of the arc: a cubic B-spline with its own set of **control points**
  (poles), which pull the curve toward them without the curve generally passing through them.

They are independent in principle — a curve can be observed at a thousand points and described by
eight poles, or the reverse. The construction does not separate them. `_smoothed_open` and
`smoothed` pass the `n` samples to `Part.BSplineCurve(pts, None, None, ...)`, whose first argument
is the **poles**, so the samples *become* the control points. The result is a *smoother*, not an
*interpolant* (a curve made to pass through its samples): the curve does not pass through its own
samples, and one integer `n` sets both how densely the arc is observed and how many *degrees of
freedom* (independently adjustable control points) the description has.

**Why a smoother cuts inside a bend.** With no knots given, FreeCAD spaces the knots evenly (checked
2026-12-25 on FreeCAD 1.1.3). A cubic B-spline with evenly spaced knots passes, opposite each control
point $\mathbf{P}_i$, through

$$
\mathbf{C}_i = \frac{\mathbf{P}_{i-1} + 4\,\mathbf{P}_i + \mathbf{P}_{i+1}}{6}
= \mathbf{P}_i + \frac{1}{6}\bigl(\mathbf{P}_{i-1} - 2\,\mathbf{P}_i + \mathbf{P}_{i+1}\bigr).
$$

When the control points are samples a distance $h$ apart on an arc of radius $R$, the bracket points
toward the arc's center with length close to $h^2/R$, so the curve passes inside the arc by

$$
\delta \approx \frac{h^2}{6R}.
$$

At the construction's spacing of $h$ = 0.25 mm, a bend of radius 3 mm puts the curve 0.0035 mm
inside, and one of 20 mm, 0.0005 mm. A bend tighter than about 2 mm would exceed `REFIT_TOL_M`
(figure). Twelve control points on a unit circle give $(4 + 2\cos 30°)/6$ = 0.9553 opposite each
point, which FreeCAD's own curve reproduces.

![twelve samples on an arc used as control points, with the curve passing inside the arc, and the inward distance h squared over six R falling with the radius of the bend](img/cowl_oq/smoother_inside.svg)

This was not a considered choice. It came in on 2026-09-04 to replace the fragment chain, and its
author's notes said the curve went "through the same points"; a code comment said it "interpolates
the `n` samples exactly". Both were measured false on 2026-11-02 and corrected. No recorded figure
was wrong as a result, because the guard after the fit was already measuring the right quantity:
the curve must lie within `REFIT_TOL_M` = 0.005 mm of the *arc* — half of `WALL_TOL` = 0.010 mm,
the tolerance the finished wall must meet — not of the samples.

What the conflation costs, measured (see Evidence):

- **Accuracy.** Interpolating the same samples tracks the arc 2.9 to 28 times more closely.
- **A one-sided error.** A smoother cuts inside every convex bend, so its error points toward the
  part's axis. The interior is offset from the refit, so it sits correspondingly deeper, and the
  modeled wall comes out thicker than `t` by that amount. An interpolant errs both ways and
  averages to zero. The smoother's bias was inward at every one of 135 stations on three parts. It
  is small on average, at most 0.000233 mm mean per part, but reaches 0.003534 mm locally on the
  tail at `U` = 1 (the unit size, the multiplier that scales the airframe), 35 % of `WALL_TOL`; by
  the formula above, the bias of a bend of about 3 mm radius at 0.25 mm spacing. Because the wall check measures the modeled wall, that
  error makes the wall read thicker than the construction otherwise would, so it could hide a real
  thin spot by up to that much. Whether those points coincide with thin readings has not been
  checked.
- **No separate control.** The sample count cannot be raised without adding degrees of freedom,
  nor lowered without removing them, so no density study can tell an observation effect from a
  parameterization effect.

What it does not cost: reliability. The kernel's refusal to offset a refit — the subject of
OQ-DES-CW37 — is the same under both constructions (46 and 47 of 50 attempts succeeded).

Affected: the wall of every `nose_cowl_shell` and `tail_shell`, and every recorded wall figure,
since changing the construction moves all of them. Not affected: any other part, or the printed
blank, which is exported without the interior.

*Re-posed 2026-11-27: the reason for the refit corrected per kind (the short-edge chain is the
tail's), the bias's effect corrected from thinning the wall to thickening it, and alternative 5
restated from a measurement of offsetting the raw nose arc.*

*Re-posed 2026-11-28: alternative 5 made generic, matching OQ-DES-CW37's alternative 4, since
which arcs offset as they are depends on each shape's patches, not on its kind.*

*Re-posed 2026-12-25: why a smoother cuts inside a bend derived, with FreeCAD's even knot spacing
checked, a worked example tied to the largest measured bias, a figure, and the terms interpolant,
degrees of freedom and unit size defined. The question, the alternatives and the measurements are
unchanged.*

**Alternatives**

1. **Keep the smoother, and record its bias.** Leave the construction as it is and state the
   one-sided error beside the wall figures it enters.
   *Benefits.* No recorded figure moves, and the construction that has built every part so far is
   kept, including any smoothing of fragment-junction kinks it may be doing that an interpolant
   would not.
   *Drawbacks.* The conceptual defect stays: an observation count keeps standing in for a model's
   complexity. Up to 35 % of `WALL_TOL` stays spent, locally, on an error with a known sign.
   *Prerequisites.* None.

2. **Interpolate the samples.** Build a curve that passes through every sample, with its poles
   computed to make it do so (`interpolate`).
   *Benefits.* Removes the one-sided error — measured unbiased on all three parts — and halves the
   worst local deviation or better.
   *Drawbacks.* Moves every wall figure in the corpus. An interpolant honors every observation,
   including any kink where two fragments of the raw arc meet, and can oscillate where a smoother
   would not; it was measured erring outward by up to 0.001589 mm on the tail. `makeOffset2D` on an
   interpolated synthetic quarter-circle did not return in several minutes where the poles curve
   offset in 0.261 s — not seen on any real section, and unexplained.
   *Prerequisites.* A build-time measurement on both kinds, and a check of the interpolant's
   behavior at fragment junctions.

3. **Approximate the samples with a pole count chosen for the tolerance.** Observe the arc at `n`
   points as now, but fit a curve whose pole count is chosen to meet a stated deviation (a
   least-squares `approximate` with a tolerance), independent of `n`.
   *Benefits.* Separates the two knobs, which is the actual defect, so every later density question
   becomes answerable. Its error is unbiased, like an interpolant's, and its smoothness is
   controlled rather than inherited.
   *Drawbacks.* Moves every wall figure in the corpus. Adds a parameter — the fit tolerance — that
   has to be chosen and justified against `WALL_TOL`. Not yet measured on a real section, for
   accuracy, offset reliability or cost.
   *Prerequisites.* The same per-station comparison the other two constructions have had, on both
   kinds, and a build-time measurement.

4. **Keep the smoother and tighten `REFIT_TOL_M`.** Reject smoothed curves whose deviation from the
   arc exceeds a smaller tolerance.
   *Benefits.* Bounds the one-sided error without changing the construction.
   *Drawbacks.* A rejected refit climbs the retry ladder to a denser count, so this couples the
   accuracy bound to the retry behavior of OQ-DES-CW37, and the denser counts measured less
   reliable. It moves the figures at every station it forces up.
   *Prerequisites.* OQ-DES-CW37 decided, and the share of stations a tighter tolerance would force
   up, on each shape in use.

5. **Build a curve only where the raw arc fails.** Offset the raw arc first at every station,
   check the result, and refit only where the check fails. This is OQ-DES-CW37's alternative 4,
   which would settle this question wherever the raw arc passes.
   *Benefits.* No refit, and so no refit error of either kind, wherever the raw arc passes. On
   today's shapes the raw offset was within 0.00016 mm of the exact wall where it passed, which
   was at 94 % or more of nose stations and 29 of 49 tail stations (2026-11-27).
   *Drawbacks.* Wherever the raw arc fails, a refit is still needed, so one of alternatives 1 to 4
   is still needed with it. Mixes two constructions along any shape that passes at only some
   stations (see OQ-DES-CW37's alternative 4). Moves every figure where the raw arc is used.
   *Prerequisites.* OQ-DES-CW37's decision on its alternative 4.

**Recommendation**

Alternative 3, adopted together with the next re-measurement of the wall corpus rather than on its
own; until then, alternative 1.

Alternative 3 is the one that fixes the defect instead of trading one construction's error for
another's: it lets the observation count and the description's freedom be set separately, and its
error has no preferred sign. But the bias it removes is small on average, the change moves every
recorded wall figure, and it has not yet been measured on a real section. The wall-compliance
questions — OQ-DES-CW28, OQ-DES-CW29, OQ-DES-CW31 and OQ-DES-CW33 — will force a full re-measurement
of the corpus anyway; folding this change into that pass re-states the figures once instead of
twice. Alternative 2 is the fallback if alternative 3's measurement disappoints, with its
fragment-junction behavior checked first. If OQ-DES-CW37's alternative 4 is chosen, the refit
becomes a fallback, and this question narrows to the stations where it is taken.

**Evidence**

*2026-11-02.* On a 10 mm circle observed at 12 points, the smallest case that shows the difference
cleanly:

| construction over the same 12 samples | poles | curve to its samples | curve to the circle |
| --- | --- | --- | --- |
| samples as poles, as shipped | 12 | 0.177923 mm | 0.178070 mm |
| `interpolate` | 14 | 0.000000 mm | 0.002571 mm |

On real sections, `offset_ladder.py` refit ten fit stations of a `nose_cowl_shell` at `U` = 1 at
five counts each, both ways over identical samples: the worst deviation from the arc was
1.710e-3 mm with samples as poles against 5.985e-4 mm interpolated — 2.9 times closer at the worst
count and 28 times at the best — and the offset succeeded at 46 and 47 of 50 attempts respectively.
While building that study's regression, `makeOffset2D` on an interpolated quarter-circle of radius
10 mm sampled at 150 points did not return in several minutes; the poles curve over the same
samples offset in 0.261 s.

*2026-11-26.* Signed deviation of each construction from the arc, every 2 mm along three cell
bodies at the shipped count `n₀`, measured at 398 interior points per station; positive means the
curve lies inside the arc, toward the part's axis, which puts the interior deeper and so thickens
the modeled wall:

| part | stations | samples as poles: worst inward / worst outward / mean | stations biased inward | `interpolate`: worst inward / worst outward / mean | stations biased inward |
| --- | --- | --- | --- | --- | --- |
| nose `U` = 1 | 21 | 0.000602 / 0.000000 / +0.000035 mm | 21 | 0.000000 / 0.000000 / 0.000000 mm | 0 |
| nose `U` = 3 | 65 | 0.002119 / 0.000000 / +0.000065 mm | 65 | 0.000986 / 0.000626 / 0.000000 mm | 28 |
| tail `U` = 1 | 49 | 0.003534 / 0.002255 / +0.000233 mm | 49 | 0.001553 / 0.001589 / 0.000000 mm | 20 |

The smoother's error is one-sided on the noses and inward on average at every station of all three
parts; the interpolant's is unbiased. The means are two orders below the worst values, so the error
is concentrated at the tightest bends — consistent with a smoother cutting corners — and the
tail's outward excursions show it is not purely one-sided where the section is complex.


### OQ-DES-CW44 — How the cowls take an OML fused from a body and its copies — OPEN

**Problem**

**The question:** the OML (the *outer mold line*, the aircraft's outer surface) may now be a body
fused with copies of itself across planes, as twin
intake ducts converging on one engine are ([OQ-DES-OML43](oml.md#open-questions), decided
2026-12-15), and several such segments fused along the body
([OQ-DES-OML44](oml.md#open-questions), decided the same day). How should the cowls be built from such an OML?

**How the cowls are built today.** `cowl_tree` builds each cowl in one **symmetry cell**, the part
of the body between the OML's mirror planes (an eighth of the nose, a half of the tail), cuts its
buttress notches and its cavity there, and reflects the finished cell across the mirror planes to
make the whole part ([cowl_interior_surface.md §4.5](cowl_interior_surface.md#45-closing-the-solid)). That relies on two
properties of a mirror plane: the body is its own mirror image in it, and the surface meets it
square (its normal, the direction straight out of it, lies in the plane), so the reflected wall
continues the cell's smoothly. A shell's wall is each section moved inward by the wall thickness $t$
point by point, square to the surface, which refuses a section with a corner: at a corner the moved
points cross where the material's angle is less than half a turn, and separate where it is more.

**What a fused OML is.** A body fused with its copy across a plane is exactly symmetric about that
plane, and its half on one side is a valid solid, so a cell can be cut from it. But where the body
meets its copy on the plane, the surface crosses it along a *crease* (a sharp edge), not square, and
a section through the junction has a corner on the plane (figure, panel A). For a round duct of
radius $r$ running parallel to the plane with its center a distance $d$ from it, the surface meets
the plane with its normal tilted out of the plane by

$$
\theta = \arcsin\frac{d}{r},
$$

the angle *off square*, and the two ducts' surfaces turn by $2\theta$ across the crease. With
$r$ = 42.5 mm, $d$ = 20 mm gives 28.1° and $d$ = 30 mm gives 44.9°. The round duct measured below,
whose center runs from 30 mm to 20 mm off the plane, meets it at up to 38.8°, between the two.

*What it does to the wall* (panel B). At the top and bottom of the crease the material wraps more
than half a turn, so each half's inner surface, moved $t$ square to its own side, ends $t \sin\theta$
short of the plane. Reflected, the two halves leave a gap of $2t\sin\theta$ between their inner
surfaces instead of meeting. At the measured 38.8° and $t$ = 0.6 mm the gap is 0.75 mm, more than
the wall is thick.

![a section through two fused round ducts, where each meets the copy's plane off square by arcsin of d over r, and the top of the crease enlarged, where each half's wall moved inward stops short of the plane and leaves a gap](img/cowl_oq/fused_ducts.svg)

Measured on two fused ducts
([cw44_fused_oml.csv](../data/cw44_fused_oml.csv)):

| Duct | Symmetric about the copy's plane | Half is a valid solid | Off square at the plane |
| --- | --- | --- | --- |
| Today's tail, converging to the center plane | Exactly | Yes, half the volume | 0° (the plane crosses only its flat top and bottom) |
| An 85 mm round duct, converging | Exactly | Yes, half the volume | 38.8° where the two ducts meet |

It affects only an OML with copies or segments; today's nose and tail have neither, so no part
changes.

*Posed 2026-12-15, a consequence of OQ-DES-OML43's decision.*

*Re-posed 2026-12-25: the off-square angle derived for a duct parallel to the plane, what it does
to a wall moved inward worked out as a gap of 2t sin θ, a figure of the section and of the crease,
and the terms OML, normal, crease and off square defined. The question, the alternatives and the
measurements are unchanged.*

**Alternatives**

1. **Cut the cells from the fused solid, each copy's plane a further cell boundary.** The cowl is
   built as today on the fused solid, with the copies' planes added to the mirror planes the cell
   is cut by and the finished part reflected across.
   *Benefits.* One pipeline for every OML; the fused solid's symmetry about each copy's plane is
   exact, so the cell is a valid solid (measured).
   *Drawbacks.* Where body and copy meet on the plane, the wall's sections have a corner, which the
   shell's erosion refuses today, naming the station; a cowl across such a junction is refused
   rather than built until erosion at a crease is designed. Where the plane crosses square, as on
   the tail-shaped duct, nothing changes.
   *Prerequisites.* `cowl_tree` taking the copies' planes as cell boundaries.
2. **Cowl the body before fusing, and copy the finished cowl parts.** Each cowl is built on the
   single body, as today, and its copies are made from the finished part.
   *Benefits.* The cowl never sees the junction's crease.
   *Drawbacks.* Where body and copy overlap, so do their cowl parts (the two converging ducts
   overlap by 320,041 mm³ of OML), and the shared region, such as a common engine face, has no part
   of its own; the parts must then be cut against each other, which is a junction design of its
   own.
   *Prerequisites.* A rule for cutting overlapping parts against each other.
3. **Refuse an OML with copies or segments in `cowl_tree`.** The cowls are built only for a single
   body, and refuse a fused OML, naming it, until a junction design is chosen.
   *Benefits.* Nothing is built wrong in the meantime.
   *Drawbacks.* A twin-duct design gets an OML but no cowls.
   *Prerequisites.* None.

**Recommendation**

Alternative 1. The fused solid has exactly the symmetry the cell pipeline needs about each copy's
plane, so the cowls come from the same construction as every other OML; where a junction puts a
corner in the wall, the shell's erosion already refuses it with the station named, so a cowl is
either built correctly or refused, never built wrong. Alternative 2 moves the junction problem into
overlapping parts, which is harder, and alternative 3 is alternative 1's behavior at a junction
applied to the whole OML.

**Evidence**

*2026-12-15.* Today's tail moved to converge on the center plane, and an 85 mm round duct, were each
built by the production loft and fused with their copies across y = 0 in FreeCAD 1.1.3; each fused
solid was compared with its own mirror image, cut to its half y ≥ 0, and its faces' normals sampled
along its section by the plane ([cw44_fused_oml.csv](../data/cw44_fused_oml.csv)).

### OQ-DES-CW45 — How the cowls are cut from a segment whose axis is not straight — WITHDRAWN 2026-12-15

**Problem**

An OML segment may now be an OpenVSP stack, which can bend or close on itself
([OQ-DES-OML53](oml.md#open-questions)). The question assumed that the cowl interior is built from
sections cut square to the body's own straight axis, so that a bent body would be cut obliquely.

**Alternatives**

1. **Refuse cowls on a stack segment.**
2. **Cut along the stack's own sections.**
3. **Cut at heights along one axis anyway, for stacks bent less than a limit.**

**Recommendation**

None was made; alternatives 2 and 3 awaited measurements on a bent duct.

**Why withdrawn**

Its premise was false. The interior's slices are layers in the cowl's print orientation, not cuts
square to the axis of the body the OML was generated from; the project owner: "the interior slices
are aligned with print orientation of the cowl. The interior does not care how the cowl OML was
generated." A stack segment is sliced like any other OML, so there is no question to decide.

## See also

- [cowl_interior_surface.md](cowl_interior_surface.md) — the interior-surface algorithm §6.2
  calls for, in full
- [freecad_migration.md](../architecture/freecad_migration.md) — UC-9 (OML as a surface),
  OQ-ARCH-5 (the interior-surface method), OQ-ARCH-17 (the precondition)
- [bulkhead.md](bulkhead.md) — the cowling bulkhead the cowl mates to
- [corner.md](corner.md) — the other half of the fuselage joint
- [freecad_migration.md](../implementation/freecad_migration.md) — IP-FC-4, IP-FC-7,
  IP-FC-16, IP-FC-17
