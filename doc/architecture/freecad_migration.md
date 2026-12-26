# FreeCAD Migration — Architecture

**Scope.** The target architecture for roadmap [Phase 3](../roadmap.md): generating parts
through FreeCAD's Python API instead of by emitting OpenSCAD source. This document covers
what changes, what does not, and what the change costs — particularly in verification,
where the migration starts by losing a capability.

**Status.** Written 2026-08-06, before any port work. The measurements in it were taken on
this machine; the design arguments follow from decisions already made and recorded in
[corner.md](../design/corner.md) and [bulkhead.md](../design/bulkhead.md).

**Relationship to `overview.md`.** The `/arch` skill defines `doc/architecture/overview.md`
as the primary system architecture document, with a module registry, the MAUS unit
standard, and interface conventions. **It does not exist yet.** This document is scoped to
the migration only and deliberately does not duplicate what belongs there. When
`overview.md` is written, the toolchain diagram below belongs in its *Generator toolchain*
section and the open questions here become system-level OQs.

**The interface conventions are the one part of it that now exists elsewhere.** OQ-ARCH-7
named *"agreement on what belongs to the interface"* as a prerequisite and assigned it to this
document's interface-conventions section. That agreement was written on 2026-08-28 under
IP-FC-87 as [doc/design/design_basis.md](../design/design_basis.md), which derives all ten joints
from nine stated principles and checks them against the sweep and the built solids. It is filed
in `doc/design/` because it is design intent rather than system structure; if `overview.md` is
written and wants it, that is a move, not a rewrite.

Dimensions are stated in SI unless marked. Where a quantity is millimeters — the FreeCAD
API, the OpenSCAD path, exported meshes — that is called out, because the unit boundary is
the single easiest place in this project to be silently wrong by a factor of 1000.

---

## Use cases

Six anticipated uses of the FreeCAD generation tools. They are listed first because they
set the scope of everything below, and because **three of them are not achievable in
OpenSCAD at any effort** — which is the actual justification for the migration.

### Actors

| Actor | Wants |
| --- | --- |
| Airframe designer | To change a parameter and see the consequence, interactively |
| Build engineer | Printable meshes and cut templates for a specific airframe size |
| Analyst | Mass properties, FEM on load-bearing structure |
| Downstream CAD consumer | Neutral solid geometry that opens in other CAD systems |
| Documentation / visualization | Assembly views, exploded views, animation |

### The use cases

| ID | Use case | Terminal artifact | Kind | Possible today? |
| --- | --- | --- | --- | --- |
| **UC-1** | Headless parameter sweep producing printable meshes | `*.stl` (mm) | mesh | **Yes** — this is the current system |
| **UC-2** | Headless sweep producing native FreeCAD solid models | `*.FCStd` | B-rep | **No** |
| **UC-3** | Headless sweep producing STEP solid models | `*.step` | B-rep | **No** |
| **UC-4** | Solid assemblies with defined joints — fuselage unit, nose, tail, full fuselage | `*.FCStd` assembly | B-rep | **No** |
| **UC-5** | Blender mesh assemblies: full fuselage, units, exploded, exploded with animation paths | `*.blend` | mesh | Partly — `blender/splode.blend` exists |
| **UC-6** | New components: printable panels, panel cutting templates, wing joiners, boom collet and clamp, landing-gear bulkheads and structural blocks | solid + 2D vector | mixed | No — new design work |
| **UC-7** | High-quality dimensioned engineering drawings, of both individual parts and assemblies | `*.pdf` / `*.svg` drawing | drawing | **No** |
| **UC-8** | Structural analysis — mass properties, deformation, stress, yield margin — including the components the model does not yet contain | analysis results | analysis | **No** |
| **UC-9** | Aerodynamic analysis via OpenVSP — parametric nose and tail generation, fuselage force and moment, building toward full-configuration analysis | OML surfaces + aero coefficients | analysis | Partly — OpenVSP is already the OML source, driven by hand |

**UC-2, UC-3, UC-4 and UC-7 are blocked by OpenSCAD's representation, not by its
interface.** OpenSCAD has no boundary representation. Its solid model is a polyhedral
mesh — a `cylinder()` *is* a prism of `$fa`/`$fs` facets, not a cylindrical surface — so
there is no curved geometry to write into a STEP file, nothing for an assembly constraint
to attach to, and **no circle for a drawing to dimension**. **No amount of work on the
OpenSCAD path reaches these four.** That is a stronger argument for the port than
convenience, and it bounds the argument too: UC-1 alone would not justify the migration.

UC-7 is worth spelling out because it is the least obvious of the four. A dimensioned
drawing needs to attach a diameter callout to a *cylindrical face* and a radius to an
*arc*. Projecting OpenSCAD's output gives a 360-sided polygon: every "circle" is a chain
of short line segments, so there is no arc to select, no center to reference, and a
diameter callout has nothing to bind to. The drawing would have to be dimensioned by hand
against coordinates, which is exactly the manual step the generator exists to remove.

**Mesh is not acceptable as an intermediate for UC-2, UC-3 or UC-4.** Tessellating and
re-fitting a surface would produce a nominally-solid model whose faces are approximations
of approximations. The solid must stay a B-rep from construction to export.

### Consequence: the solid is the hub, not the mesh

Today the pipeline is linear and terminates in a mesh. It has to become a hub with
several leaves, and the mesh becomes one leaf among four artifact kinds:

```mermaid
flowchart LR
    params["Parameters<br/>(dataclasses)"] --> build["geometry construction"]
    build --> solid["solid — B-rep<br/><b>the hub</b>"]

    solid --> fcstd["*.FCStd<br/>UC-2"]
    solid --> step["*.step<br/>UC-3"]
    solid --> asm["assembly + joints<br/>UC-4"]
    solid --> tess["tessellate"]
    solid --> draw["TechDraw<br/>UC-7 drawings"]
    solid --> flat["2D vector<br/>UC-6 templates"]
    asm --> draw

    tess --> stl["*.stl (mm)<br/>UC-1"]
    tess --> blend["Blender<br/>UC-5"]

    style solid fill:#d24b38,color:#fff
    style tess fill:#a6c6e6,color:#000
```

Two rules follow, and both are architectural:

- **Tessellation happens once, at the leaf.** Nothing downstream of it feeds back into a
  solid path.
- **The four artifact kinds — B-rep, mesh, 2D vector, drawing — are exports of one solid,
  never conversions of each other.**

### New geometry capability: cowl interior surfaces (UC-4)

The nose and tail cowls are currently modeled as an outer surface only. Present practice
is to let the slicer create the interior by slicing with zero infill. A CAD assembly needs
the interior as real geometry, so the cowl generator gains an interior surface.

**It is a per-layer 2D inset, not a 3D shell offset.** The interior surface is produced
the way a slicer produces it: within each extrusion layer, offset the exterior cross
section inward by a fixed multiple of the extrusion width. That is deliberately *not*
`Part::Offset` or `makeThickness`, which offset perpendicular to the surface.

The two differ on every sloped surface, and the difference is not small. For a surface
tilted by angle α from vertical, a horizontal inset `t` leaves a wall whose perpendicular
thickness is `t·cos α`. So a per-layer inset **thins toward horizontal surfaces** — the
nose tip and the tail cap get progressively thinner walls, reaching zero at a horizontal
face.

That is correct and intended: it reproduces what the printer actually lays down, which is
the whole point of modeling the interior rather than assuming a uniform shell. It will
nonetheless look like a defect to anyone who expects constant wall thickness, so it is
recorded here as designed behavior.

**The thinning never reaches the degenerate end, because the cowl has no near-horizontal
surfaces to reach it at.** They are avoided deliberately — the nose closure is split off as
its own parts so the body never turns over, the tail is open at both ends, and every internal
relief is cut at `overhang_angle_from_bed`. The shallowest surface the design permits is 35°
from the bed, or 55° from vertical, which still leaves `0.6 × cos 55° = 0.344 mm` of wall.
Nor is there a top or bottom skin to supply material the way a slicer would: only the
perimeters are printed. [OQ-ARCH-17](#open-questions) settles this; IP-FC-16 states it as a
precondition and asserts it rather than relying on it silently.

**The parameter already exists — it was misnamed.** `PrinterSettings` carried a field
called `nozzle_diameter`, but every use of it in the codebase was extrusion-width
semantics: a wall *N* beads thick, or *N* beads of margin. Not one referred to the
nozzle's bore.

| Use | What it means |
| --- | --- |
| `greeble_thickness = max(2·√U·w, 2·w)` | a wall *N* beads thick, floored at two |
| `flange_thickness = max(⌈3U⌉·w, 3·w)` | a whole number of beads |
| `longeron_chamfer = w` | one bead |
| `corner_radius − w − cowl_flange_tolerance` | one bead of setback |
| `panel_clearance_radius + 2·w` | two beads of margin |

Renamed to `extrusion_width` throughout (IP-GEO-24). The rename was worth doing in code
that Phase 3 replaces precisely *because* Phase 3 replaces it: the port will be written by
reading this code, and a field named `nozzle_diameter` gets ported as nozzle diameter —
after which this use case adds a *second* `extrusion_width` field and the model carries two
parameters, differing by 10–20 %, where the design has one.

The method belongs in an algorithm document (`doc/algorithms/`, per the `/arch` skill)
rather than here; this section states the requirement and the trap. Tracked as
[OQ-ARCH-5](#open-questions).

### UC-8: analysis needs a second class of model object

Every part the generator produces today is a **printed** part. Structural analysis needs
the whole load path, and most of it is missing:

| Component | In the model today | Needed for analysis |
| --- | --- | --- |
| Longeron | only its bore | the tube — the primary bending member |
| Panel | only its capture slot | the sheet, as a structural skin |
| Threaded insert | only the bore, and a dimension table | the insert as a stiff body |
| Bolt | only the hole | preload and shear path |
| Glue bond | nothing at all | the bonded interface |

The architectural point is that these are **not new designs**. The model already knows
their dimensions, because it cuts the clearances that receive them: `longeron_radius`,
`panel_thickness`, `bolt_hole_radius`, and the anchor diameter looked up from
[`threaded_insert_dimensions.csv`](../../src/Fuselage/tools/threaded_insert_dimensions.csv).

**So the non-printed components should be derived from the same parameters that create
their clearances, never specified separately.** That is the same argument the greeble
already settles for the joint: a bore and the thing that fills it are two views of one
dimension, and two independent statements of one dimension eventually disagree. A longeron
modeled at 16 mm against a bore cut for a 15.9 mm tube is a bug that no test would catch,
because both parts would be individually correct.

**Glue bonds are different in kind.** They are not solids; they are interfaces between
solids, and in analysis they are contact or tie conditions rather than geometry. They
therefore belong to the *assembly*, not to any part, which makes this part of UC-8 depend
on UC-4.

### UC-8 is a ladder, not a single capability

The four tiers differ by orders of magnitude in cost, and only the last is uncertain:

| Tier | Capability | Needs | Status |
| --- | --- | --- | --- |
| 1 | **Mass properties** — mass, center of gravity, inertia tensor | densities per component; the non-printed solids | Available immediately once the solids exist; FreeCAD computes these exactly from the B-rep, no solver involved |
| 2 | **Isotropic FEM** — deformation, stress, yield margin | tier 1, plus an assembly with loads, restraints and bonded interfaces | Reachable with the existing stack |
| 3 | **Orthotropic FEM** — printed parts as layered material, weak through the layer axis | tier 2, plus print orientation **stated** per part | Solver-side capability exists; the orientation is already designed in, it is simply not written down |
| 4 | **Mesostructure / toolpath-level** — bead geometry, infill pattern, layer adhesion as modeled features | tier 3, plus tooling that may not exist permissively | **Unverified** — see below |

Separating tier 1 matters. Mass properties are exact from a B-rep, need no solver, and
answer a question the project asks constantly — what does this airframe weigh, and where
is its CG. That is available as soon as the non-printed components are modeled, which is
work UC-8 needs anyway.

**Tier 3 is closer than it looks.** Treating a printed part as orthotropic — stiff along
the beads, weak across the layer interface — requires knowing which way the layers run.

**Every printable component in this system already has a print orientation by design.**
The parts are not shapes that might be printed any way up; each one was drawn for a
specific orientation, and the features that show it are already in the geometry — chamfers
sized to be self-supporting, the 45° ramp on the interconnect's depth change, the greeble's
lead-in. So the layer normal is a *known* property of every part.

What is missing is that it is nowhere **stated**. Nothing in the model or the design
documents says, for each part, which axis the layers stack along and whether the modeled
frame is the print frame or a rotation of it. That distinction matters — the `/arch`
convention already notes that assembly orientation and print orientation are not the same
thing — and an orthotropic material assignment needs the answer per part.

So tier 3's prerequisite is a **recording** task, not a design decision: write down what
was already decided, one line per part, in each part's design document. That is much
cheaper than adding a parameter someone has to choose.

**On licensing**, the project's policy already answers most of the question:

> GPL (any) — Avoid for libraries. Note that OpenSCAD and FreeCAD are themselves GPL/LGPL
> applications invoked as **separate processes**, which does not propagate to this
> project's code.

FreeCAD's FEM workbench drives **CalculiX**, a GPL solver, as a separate process — exactly
the pattern the policy already sanctions. Orthotropic elasticity is standard CalculiX
capability, so tier 3 does not require a new solver; what is unverified is whether
FreeCAD's material editor exposes it or whether the input deck must be written directly.

**Tier 4 is where I cannot give an answer.** Whether a mature, permissively-licensed tool
exists for bead-level or layer-adhesion modeling of FDM parts is a survey question, and it
should be answered by looking rather than by assuming in either direction. The commercially
established tools in this space are proprietary. Recorded as [OQ-ARCH-8](#open-questions)
rather than guessed at.

### UC-9: OpenVSP is already in the pipeline, one-way and by hand

This use case does not introduce OpenVSP — it closes a loop that already exists and is
currently manual. Today:

```mermaid
flowchart LR
    vsp3["cad/modular_sUAS_nose_tail.vsp3"] -. "opened by hand" .-> gui["OpenVSP GUI"]
    gui -. "exported by hand" .-> mesh["oml/vsp_nose.stl (12 MB)<br/>oml/vsp_tail.stl (24 MB)"]
    mesh --> cowl["cowl_geometry.scad<br/>import()"]
    cowl --> parts["cowl parts"]

    style gui stroke-dasharray: 4 4
```

The source model **is** version-controlled — `src/Fuselage/cad/modular_sUAS_nose_tail.vsp3`
— so the provenance exists. What does not exist is any automation between it and the
meshes, and no check that the committed meshes were exported from the committed model.

**The OML import is a third unit boundary, and the only meter-to-millimeter conversion in
the OpenSCAD path.** `body_blank_full()` applies `scale([U/oml_scale_m_per_mm, …])` with
`oml_scale_m_per_mm = 1e-3`, so the factor is `1000·U`: the exported mesh is in **meters** and the
model is in millimeters. The companion values in the cowl JSON are meters too —
`oml_length_m = 0.050` for the nose, `0.1` for the tail. Worth stating plainly, because it
is the one place the existing millimeter-throughout rule already meets SI data, and the
port has to keep the conversion rather than discover it.

### UC-9 has a hard dependency on UC-2 and UC-3

This is the interaction most likely to be missed, and it runs the opposite way to
intuition.

**A cowl built from an imported mesh cannot be a clean B-rep.** The cowls are currently
built by importing a tessellated STL and cutting it. Whatever comes out is a polyhedron —
so for the cowls specifically, UC-2 and UC-3 do not deliver true solid models even after
the port, and UC-7 cannot dimension a cowl's curvature, for the same reason it cannot
dimension OpenSCAD's faceted cylinders.

**OpenVSP can export STEP and IGES**, i.e. real surfaces rather than a tessellation. So
the fix is available and it belongs to UC-9: the OML should arrive as a *surface*, not a
mesh. That single change is what makes the cowls first-class in UC-2, UC-3, UC-4 and UC-7,
and it also removes 36 MB of committed mesh from the repository.

The corollary is a sequencing constraint: **the OML-as-surface part of UC-9 should land
before or with UC-2**, not after it. Otherwise the B-rep export ships with the cowls
quietly excluded, which is exactly the kind of partial capability that gets forgotten.

### What UC-9 needs

| Piece | Notes |
| --- | --- |
| Driven OpenVSP | The Python API drives the `.vsp3` model headlessly, so nose and tail shapes become generated artifacts with parameters rather than hand-exported files |
| OML as surface | STEP or IGES export instead of STL — see above |
| Configuration export | The fuselage geometry, and later the whole aircraft, presented to the aero solver |
| Force and moment | VSPAERO. Note that its vortex-lattice method models lifting surfaces; body force and moment want the panel solver, and fuselage-alone results should be treated as a step toward configuration analysis rather than an answer in themselves |

**Licensing: checked, and it is fine.** OpenVSP 3.50.5 is under the **NASA Open Source
Agreement v1.3**, whose obligations attach to *distribution* rather than to linkage — so
using it, in either pattern, imposes nothing on this project's code, and importing its
Python API is no different from spawning the binary. Details and the clause references are
in [OQ-ARCH-9](#open-questions), including the one clause that does deserve attention
(§4.B, an indemnity term about products built with the software, not about code).

### What each use case adds

| Use case | Beyond the port itself |
| --- | --- |
| UC-1 | Nothing — this *is* the port |
| UC-2 | An export step; the solid already exists |
| UC-3 | An export step |
| UC-4 | Cowl interior surfaces; joint/mate definitions; an assembly structure |
| UC-5 | A mesh export path to Blender; explode transforms and animation paths |
| UC-6 | Several new generators, and a 2D vector output kind that nothing currently produces. **Its landing-gear bulkheads and structural blocks are members of an existing family** — the interstitial plate bulkheads, of which the tail-boom bulkhead is the first. See [bulkhead.md](../design/bulkhead.md) |
| UC-7 | TechDraw pages, a dimensioning scheme, and a drawing template — and it consumes UC-4's assemblies, not just parts |
| UC-8 | **A second class of model object**: the non-printed components — longerons, panels, inserts, bolts — plus material data, bonded-interface definitions, and each part's print orientation written down |
| UC-9 | A driven OpenVSP path — parametric nose and tail generation, and configuration export for aero solving. The OML becomes a generated input rather than a committed mesh |

**UC-1 is the port. UC-2 through UC-6 are capabilities the port enables.** Keeping that
line sharp is what protects the migration from becoming an open-ended redesign: the
migration is done when UC-1 produces geometry verifiably equivalent to what it replaces,
and everything else is new work scheduled after it.

---

## The port is one layer, not the toolchain

This section is about **UC-1**, the port proper. The most important architectural fact
about it is how little of the system it touches. The generator is already layered, and
only two layers are OpenSCAD-specific:

| Layer | Today | After the port |
| --- | --- | --- |
| Parameter axes — `variant_param/*.csv`, `*.json` | pandas rows | **unchanged** |
| Derivation — `derived_parameters()` → `Parameters` dataclass | Python | **unchanged** |
| Validity — `corner_validity_check()`, `bulkhead_validity_check()` | Python | **unchanged** |
| Geometry construction | `solid2` → generated `.scad` text | **replaced** — FreeCAD Python API → in-memory `Shape` |
| Solid evaluation + export | `openscad.exe`, CGAL → `.stl` | **replaced** — OCC kernel → B-rep, tessellated to `.stl` at the leaf |
| Sweep driver — queue, workers, resume, atomic writes, previews, naming | Python | **unchanged in structure**, one call swapped |
| Verification | three tiers | **one tier is lost**, see below |

That the parameter layer survives untouched is not luck. It is the result of
[OQ-GEO-1](../implementation/geometry_refactor.md#open-questions), which rejected grouping
parameters inside OpenSCAD precisely because that work would be discarded here, and built
the typed dataclasses in Python instead. The same reasoning applies to anything still
tempting in the OpenSCAD path: it has one phase left to live.

```mermaid
flowchart LR
    csv["variant_param/*.csv"] --> flatten["flatten_param_space()"]
    json["cowl JSON"] --> derive
    flatten --> derive["derived_parameters()"]
    derive --> params["Parameters / NoseParameters<br/>(dataclasses)"]
    params --> valid{"validity_check()"}
    valid -- reject --> skip["skipped"]
    valid -- accept --> build["geometry construction"]
    build --> solid["solid (B-rep)"]
    solid --> stl["*.stl (mm)"]
    solid --> png["*.png preview"]

    style build fill:#d24b38,color:#fff
    style solid fill:#d24b38,color:#fff
```

Only the two red nodes are rewritten. Everything to their left is already in its final
form; everything to their right keeps its current contract.

---

## Verified: the headless path works

The roadmap requires the sweep to run headless, because the FreeCAD MCP drives a live GUI
session and a batch of thousands of parts must not. Confirmed on this machine, 2026-08-06:

```text
C:\Users\<user>\AppData\Local\Programs\FreeCAD 1.1\bin\freecadcmd.exe
    FreeCAD 1.1.1
    GuiUp = 0
```

A box with a cylindrical cut, built and measured entirely headless:

| Measurement | Result |
| --- | --- |
| `Shape.Volume` | 2230.353997 mm³ |
| Analytic volume, `20·20·6 − π·3²·6` | 2230.353997 mm³ |
| `Shape.BoundBox` | 20.000 × 20.000 × 6.000 mm |
| `Shape.isValid()` | `True` |
| `tessellate(0.1)` | 520 triangles |
| `tessellate(0.01)` | 932 triangles |
| Exported STL, mesh volume | 2230.375282 mm³ |

Three architectural consequences follow from that table, and they matter more than the
fact that it ran.

**`Volume` is exact, not sampled.** It agrees with the closed-form answer to all printed
digits, because it is integrated over the B-rep rather than summed over triangles. The
OpenSCAD path has no equivalent — there, volume is only ever a property of a mesh.

**Triangle count is a setting, not a property.** The same solid gives 520 or 932 triangles
depending on a deviation argument. In the OpenSCAD path triangle count is likewise set by
`$fa`/`$fs`/`$fn`, but it has been usable as a change-detector because those values are
held constant. **Across the two toolchains it is meaningless** — see the verification
section.

**Tessellation error is small but real.** The exported mesh measures 0.021 mm³ larger than
the exact solid, +0.001 % at deviation 0.01. The sign is right: the cut cylinder is
approximated by an inscribed prism, which removes slightly less material than the true
cylinder. Any equivalence test between the two toolchains inherits an error of this
character, so it needs a *relative* tolerance justified by tessellation — not an
arbitrary epsilon.

---

## The unit boundary

The project standard is SI (m, s, kg, rad). **FreeCAD's Python API is millimeters**, its
FEM stack is N/mm², and exported STL and 3MF must be millimeters because those formats
carry no unit metadata and a slicer will read them as mm regardless.

So the port has a real unit boundary, and it needs exactly one named conversion layer
rather than factors scattered through the geometry code:

```mermaid
flowchart LR
    subgraph si["SI — meters"]
        p["Parameters<br/>and geometry modules"]
    end
    subgraph conv["conversion layer"]
        c["units.py<br/>+ kernel adapter"]
    end
    subgraph mm["millimeters"]
        fc["FreeCAD API"]
        ex["STL / 3MF export"]
    end
    p --> c --> fc --> ex
```

The roadmap already names the test that catches a mistake here: a ported part's bounding
box in meters must equal the OpenSCAD part's bounding box in millimeters divided by 1000.
It is worth restating why this deserves a dedicated check — a 1000× error still renders,
still exports, and still passes `isValid()`. It fails only at the printer.

**The OpenSCAD artifacts stay in millimeters and are never converted** — the `.scad`
sources, the parameter axis CSVs as populated, the JSON shape definitions as authored, and the
exported meshes. The reason is traceability: the `.scad` sources are the record of the original
design and stay checkable against it, which does not expire when the sweep does. **The Python
around them is not exempt**; `derived_parameters()` operates in meters and converts at the
emission boundary, decided as [OQ-ARCH-25](#open-questions).

### Where the port stands against this, measured

**The diagram above is the design. The port does not implement it, and the gap is wide.**
Measured on 2026-10-31:

The first audit of this reported "46 of 79 modules holding 173 millimeter constants", which was
roughly right and individually wrong, because it classified by name. `tools/unit_regime.py`
classifies by reading each use site, and the real inventory is:

| Classification | Count | What it means |
| --- | --- | --- |
| Dimensional, must become SI | **90** | 63 lengths, 3 areas, 20 volumes, 4 angles |
| Dimensionless | **89** | a count, a ratio, a dot product, an enum member, a font design unit |
| Millimeters at a declared boundary or in a view | **32** | legitimate, each with a recorded reason |
| Seconds | **2** | already SI |
| **Total module-level constants, in 80 modules** | **213** | |

Name-guessing gets these wrong in both directions. `TAU` = 0.05 is a length; `CHEEK_DOT` = 0.9
is a dot product; `RIB_FACETS` = 48 is a count; `UNITS_PER_EM` = 2048 is a font design unit; and
**`FLAT_TOL` = 1e-9 reads like a length tolerance and is the hypot of a unit normal.** Reading
the use sites also corrected four: `SLOPE_SLACK` and `ANGLE_WINDOW` are degrees rather than
lengths, `FACE_IMAGE_TOL` is a fraction of `t`, and `PARTITION_TOL` is a relative volume slip.

**It is not only the constants.** The parameters arrive from
`fuselage_variants.derived_parameters()`, which is the OpenSCAD sweep's and whose
`scaled_standard_values` returns `unit_width` = 100 — so millimeters propagate through every
argument and return value in the port's geometry pipeline, which is exactly what the guidelines'
*"never propagate inward"* forbids.

**Inline literals are measured and ratcheted, not estimated.** The first write-up of this said "a few hundred", from one example and no count. Measured 2026-10-31 by `tools/unit_regime.py`: **3089** numeric literals sit inside the port's function bodies and **2527 cannot be a length at all** -- an index, a `range` bound, a format width, or a factor. The rule that separates the last of those is syntactic and is what makes `2.0` readable: a dimension is assigned, added or passed, while a factor is what you divide or scale *by*, so `abs(a) / 2.0` and `unit_width * 0.30` are factors and `0.010 * U` -- ten millimeters scaled by `U` -- is not. Of the rest, 202 are an epsilon, 53 a named default argument, 50 a proportion, 26 a relative tolerance and 10 an angle, leaving **208 bare dimensional literals in 33 modules** -- of which **107 are page geometry in a human-facing view** (`clearance_sheet` 44, `sheet_annotations` 38, `drawing` 8, `clearance_figure` 8, `drawing_standard` 6, `sheet_table` 3), which are millimeters legitimately. **Roughly a hundred remain in library code**, the largest holdings being `cowl` and `cowl_interior` at 13 each, `boom_web` 10, `corner_tree` 9 and `oml_blank` 9.

**`corner_tree`'s nine are not dimensions**, and the distinction matters because it is
the `PartDesign::` target state OQ-ARCH-11 decided. `gnr, eps, gr, gnt, lr, gt = 3.7,
0.01, 2.9, 0.8, 2.0, 0.8` seeds a sketch, and `_sketch` then binds every dimension to a
parameter-sheet expression through `setExpression` and asserts full constraint, because
"an under-constrained sketch deforms silently and still extrudes to a valid solid". Its own
docstring says it: *"`pts` seeds the geometry; the constraints are what actually place it."*
The numbers have to be realistic so the solver converges to the right branch.

**Why any of them exist is recorded in `parameters.py`**, and it is a staging decision
rather than neglect: *"the ported modules each carry literal values, which was the right
thing while they were only compared against isolated references at matching inputs, and it
becomes wrong the moment a generator feeds the sweep."* Each module carries its own
reference configuration so it can be run standalone against one isolated OpenSCAD render,
which is how the port was validated. IP-FC-41 retires it, and the net is already under it:
`check_literals` compares every literal against the authority, `check_unseeded` refuses a
literal row the authority does not supply, and `build_sheet` raises rather than silently
substituting a module's reference value for a variant's. The unit of conversion work is
therefore a module rather than a constant.

**This is not covered by the OpenSCAD exemption, and the difference is structural.** There the
geometry layer is a separate language in a generated file, so the emission step is a real file
interface and the guidelines name it as one: *"the sweep layer's emission step is the file
interface… Everything above that line is SI."* The port has no such line. Its geometry layer
**is** project Python — there is no file between `cowl_interior.py` and the kernel — so nothing
in it qualifies as *"the narrow layer that reads a parameter file or writes a geometry file."*
By the standard's own words, every one of those 173 constants is a stored value and should be SI.

**Where the conversion goes, since it does not go inside geometry code.** The guidelines forbid
that directly — *"Never call a conversion function inside geometry or analysis code — if you need
one there, the boundary is in the wrong place"* — and in doing so they say what to do instead:
give the boundary a shape. **That shape is `freecad/si.py`, delivered under IP-FC-158.** It owns
the kernel calls that carry a number, takes SI in and gives SI back; geometry modules compose it,
hold meters, and never see the factor. `units.py` remains the factor and the ÷1000 check, and
`si.py` is the layer that calls it. Scattering `m_to_mm` through `cowl_interior` would satisfy
the letter of the standard and violate its point.

Its surface was derived from what the port calls, not guessed: **138 `App.Vector` constructions,
about 190 numeric `Part.*` constructors, and about 450 measurement reads** — `.Volume` 206,
`.BoundBox` 80, `.Length` 38, `.Area` 26. It deliberately does not wrap calls that carry no
number, since `Part.Face(wire)` and `shape.cut(tool)` pass no dimensioned value and wrapping them
would add indirection without moving a unit. So the rule for a caller is narrow and checkable:
**if you are writing a number into the kernel or reading one out, it goes through `si`.**

**A shape is a foreign object, like an open file.** `si.box_m(...)` returns a real `Part.Shape`
whose own coordinates are millimeters, because that is what the kernel stores. That is not a
leak — the shape belongs to the kernel and every *number* crossing in or out is converted — and
it is why `volume_m3`, `area_m2` and `bbox_m` exist rather than letting a caller read
`shape.Volume`, which is mm³.

**Kernel-domain tolerances are the one category that belongs on the millimeter side**, and the
guidelines already set the precedent with the FEM stack: mm/N/MPa is internally self-consistent,
so it is treated as file interface — *"convert to SI on the way out of it, and never let mm/MPa
values into project code."* A fuzz value, a `Z_TOL`, or OCC's `Precision::Confusion()` at 1e-7 mm
is a parameter of the kernel rather than a dimension of the part, so it lives inside the adapter;
project code that needs a tolerance states it in meters and the adapter converts. Drawing sheet
geometry is the same case through the display boundary: A-series paper and font design units are
presentation, not part dimensions.

**How conformance is enforced rather than remembered.** `tools/unit_regime.py` with
`tools/unit_regime.json` is the gate, delivered under IP-FC-161 and built *before* the conversion
on purpose, because the check and the worklist are the same artifact. Every module-level constant
in the port must be classified with the unit it carries; an unclassified one fails, which makes
classification a step in adding a constant rather than archaeology afterwards. A dimensional SI
constant must also name its unit — `_M`, `_M2`, `_M3`, `_RAD` — because the reader needs the unit
at the use site. Millimeters are legitimate only in a module declared `boundary`, `presentation`
or `external`, and each exemption must give a reason, since an exemption without one is drift with
a manifest entry on top of it. Only a module that must *hold* a millimeter value is declared a
boundary: `build_part`, `mesh_to_brep`, `preview` and `input_screen` cross the boundary but stay
SI, so an unconverted constant in one is still a finding.

**The instrument's limits are recorded in its own docstring**, because a passing check reads as
"the port is SI" and means something narrower: it cannot see a value's unit at run time,
and it records a classification without being able to verify one. Inline literals it now
*does* see, through a per-module ceiling that may fall and may not rise -- a count rather
than a per-site verdict, because a line number moves with every edit and because the
classifier is a heuristic.

**The conversion is done for the port's construction and reference tier, 2026-11-01**, and
`unit_regime.py` reports **0 constants stored in millimeters outside a declared boundary** across
all 80 modules. It ran callee-first by import layer with `cowl_interior` last, because that is
where the kernel's reproducibility floor makes a passing comparison weakest evidence.

**The acceptance test was that the geometry did not move, checked against a pristine export of
HEAD rather than against recollection.** **24 of the 25 reference modules reproduce every
printed figure exactly** — they build through the parameter sheet, so the conversion touches
only the measurement arithmetic and the geometry provably cannot move. The 25th is `cowl.py`,
and `check_cowl_interior` is a separate case again; the two subsections below are about those,
because the first version of this entry drew the wrong conclusion from both.

**The two questions are not the same question**, which is why they are answered separately.
`cowl.py` marshals parameters into cutting tools: its arithmetic is a dozen sums and the
conversion cannot do more than move their last bits. `cowl_interior` *computes* a surface — it
fits one, offsets it, and iterates — so the conversion moves the last bits of thousands of
intermediate results, and whether that matters depends entirely on how the construction responds
to them. It turned out to respond very differently in the two cases.

**That first version used the wrong instrument, and this corrects it.** The test compared each
reference module's printed output, and `cowl.py` prints the nose and tail volumes from
`oml_blank.volume_m3`, which tessellates the solid and sums its facets. Those two figures moved
— 372507.974 to 372507.966 and 594055.793 to 594055.791 — and were recorded here as a geometry
change that meter arithmetic had caused. **They are not a geometry change.** An absolute mesh
volume carries a discretization error of order 1e-4 that does not settle, which
`solid_measure.converged_volume` states in its own docstring, so a figure printed to 1e-9
relative is reporting the mesher's choices and not the part.

**Measured 2026-11-01, on the solids instead of their meshes.** Each cowl was built from the
pristine revision and from the converted one, exported as a BREP, and compared by the properties
of the solid itself:

| Property | nose | tail |
| --- | --- | --- |
| solids, faces, edges, vertexes | 1, 88, 212, 126 — identical | 1, 286, 743, 399 — identical |
| bounding box | bit-identical, all six components | bit-identical, all six components |
| `Shape.Volume` | agrees to 1 ulp, 3e-16 relative | **bit-identical** |
| vertex coordinates | 94 of 126 bit-identical, worst 9.8e-15 mm | 387 of 399 bit-identical, worst 1.0e-13 mm |
| tessellation at 0.002, 0.001, 0.0005 mm | 104 triangles fewer, of 156 228 | **bit-identical at all three** |

So the kernel's solution did not change. What changed on the nose is that the mesher cut the same
surface into a slightly different triangle set, and the volume disagreement that follows from it
**shrinks as the mesh refines** — 1.97e-8, then 5.51e-9, then 1.85e-9 — which is what a
discretization artifact does and a real difference does not. For scale, the printed figure sits
7.57 mm3 from the solid's own analytic volume, a thousand times the 0.007 mm3 that was treated as
significant. The tail's wobble is smaller still and does not survive a BREP round trip, so it came
from triangulation cached on the live shape rather than from the geometry.

**What the conversion does change is the last bit of five kernel arguments, and nothing beyond
that.** At the nose's reference configuration, 5 of the 20 numbers reaching `si.prism_m`,
`si.vec_m` and `si.box_m` differ by exactly 1 ulp, because a sum or difference of two stored
dimensions is taken in meters and converted afterward: `50.0 - 6.0` is exactly 44 while
`(0.05 - 0.006) * 1000` is 44.000000000000007. The other 15 are bit-identical, including every
parameter that crosses on its own — a single value round trips exactly, and only arithmetic
between two of them does not. A 1-ulp argument moves the forward cut plane by 7e-15 mm and the
solid's volume by 3e-16 relative, which is linear propagation with no amplification anywhere in
the boolean tree.

**Bit-identical kernel arguments are not reachable while the parameters are authored in
millimeters**, and that is worth stating rather than leaving as an aspiration. Two of the five
could be removed by having the boundary difference two stated plane positions in millimeters
instead of converting a span computed in meters. The other three are coordinate sums inside
`buttress_shape`, which is a pure geometry function, and making those exact would require
millimeter arithmetic in geometry code — the thing the standard forbids and this item removed. A
partial fix would not establish the property, so none was made. The question stops arising once
IP-FC-159 gives the port SI parameters of its own: `0.0066` becomes the authored value and the
millimeter table becomes the derived one, leaving no millimeter arithmetic for a conversion to
disagree with.

**The lesson is an instrument, not a tolerance.** The project had already decided what "the
geometry did not change" means — OQ-ARCH-19 screens on `mesh_stats.canonical_hash` and
adjudicates what that flags against two nondimensional thresholds — and `solid_measure` had
already recorded that an absolute mesh volume is unfit for the job. Diffing printed output
bypassed both. `solid_measure.solid_identity` now returns the invariants the table above
compares, and `same_solid` judges two of them, so a conversion can be checked on the solid in one
call instead of on whatever its module happens to print.

**`cowl_interior`'s wall did move, and the answer there is the opposite one.** Corrected
2026-11-01, having first been recorded as "every wall-thickness reading identical". It is not:
against a pristine export, the nose's fitted interior reads 47347.4763 mm3 against 47347.4847,
its cell wall 1215.6365 against 1215.6298, and its wall **9722.4455 against 9722.4078** — a
relative 3.9e-6. The tail's wall moves 23617.3047 against 23617.2932. These are
`si.volume_m3`, the kernel's own analytic volume, not a tessellation, and **each revision
reproduces itself bit-for-bit across two runs**, so this is a real and deterministic difference
rather than noise.

**The nose and the tail do not share a cause, and that was asserted here before it was checked.**
Measured 2026-11-02: on the tail the fitted interior (294462.4022 mm3), the closed cavity
(290850.6976 mm3) and the notched blank are all **bit-identical** across the two revisions, and
only the cell-wall step differs. The offset ladder described below runs *before* the cavity, so it
explains the nose and cannot explain the tail. The tail's 5e-7 remains **unexplained**: identical
operands into `notched.cut(inside)`, `_extend_across_cell`, `_strip_seam` and the cell `common`
should give an identical result. It is recorded as a limit in
[cowl_interior_surface.md §10.0](../design/cowl_interior_surface.md) rather than attributed.

**What is unchanged is everything the check is for**: all ten station positions, the 120 fit and
480 check points, the 43 + 20 → 63 scan grid, the worst fit residual at 0.0129 mm, the worst
finished-wall error at 0.0037 mm, the notched blank's volume exactly, all three rib gaps, every
within-tolerance count, every THIN flag and its magnitude, and the verdict count. What moves with
the wall is one station's `selected` figure in its fourth decimal, one station's `max` from 0.6404
to 0.6403, and the count of samples agreeing with the selected value at six stations.

**The cause is a kernel failure boundary, not a converted number.** Traced through: the station
positions are computed, so they differ by 0 to 7 ulp; a 1-ulp station moves its slice plane by
7e-15 mm; the sliced arc then differs in its last bits; and at 2 of the nose's 10 stations
`makeOffset2D` sits exactly on its own success boundary, raising *result of offsetting is null*
on one side of that last bit and succeeding on the other. `eroded_arc` answers a failure by
doubling its sample count and trying again, so the two runs come out on different rungs of that
ladder — and the rungs are not interchangeable. The offset argument itself is bit-identical
(−0.59999999999999998 in both), the arcs going in have bit-identical lengths, and the sample
count is pinned at its floor of 400 in every call.

| run | z = −41.199 | z = −32.400 | wall, mm3 |
| --- | --- | --- | --- |
| pristine | n = 800 (400 raised) | n = 1600 (400, 800 raised) | 9722.4078 |
| converted | n = 400 succeeded | n = 800 (400 raised) | 9722.4455 |
| converted, pristine stations | n = 400 succeeded | n = 1600 (400, 800 raised) | 9722.2935 |

The third row is the converse test and it is the one that settles it: substituting the pristine
revision's own station positions, a shift of 7.1e-15 mm, gives a **third** answer, further from
pristine than the conversion was. So the station positions are not "the cause" either — a single
ulp anywhere upstream of this ladder is worth about 1e-5 of the wall volume, and the units change
is simply one way to supply one. A FreeCAD point release or a different processor would be
another.

**Three hypotheses were measured and refuted before that one, and the refutations are the useful
part.** A mis-scaled constant: all 19 renamed figures divide by exactly the right power, checked
mechanically by pairing them against the pristine revision's. A unit-dependent sample count: `n0`
is identical at all 14 calls. Diffuse last-bit accumulation through the fit: eight of the ten
stations' contours agree to 1e-14 mm, so the difference is localized at two stations rather than
spread, and 119 of 120 points move at each of those.

**Nothing in the units layer can fix this, and the construction's own dependence on an offset
failure was raised as [OQ-DES-CW36](../design/cowl.md), resolved 2026-11-02 to state the
reproducibility floor and log which rung of the ladder each station used.** The resulting contour
difference is 2.0e-4 mm, which is 25 times inside `REFIT_TOL_M` and 50 times inside the 0.010 mm
the wall is accepted to, so no stated requirement is violated and the part is the same part to
every criterion the design states. What is not acceptable is that the figure is reproducible only
by accident, and choosing between the alternatives there is a design decision rather than a
conversion one. **Two questions that resolution left open are filed in their own right** rather
than carried inside a closed item: [OQ-DES-CW37](../design/cowl.md), whether the refit's sample
density should come down given that the coarsest density measured was the only one that never
failed, and [OQ-DES-CW38](../design/cowl.md), a `tail_shell` wall volume that moves while every
operand the instrument can see is identical. CW37 was re-posed on 2026-11-26 as the choice of retry
ladder, after the ladder ran out on a nose at `U` = 3, and its sample/fit question was split out as
[OQ-DES-CW43](../design/cowl.md#open-questions). CW37 was superseded on 2026-11-30 by the
decision to build the OML exactly in FreeCAD and stop using OpenVSP's STEP export
([oml.md](../design/oml.md)), after its refusals were traced to the imported surface and to the
refit.

**One more thing did move, and it is a latent defect the conversion exposed rather than one it
introduced.** `int(span / step)` is **not unit-invariant**: a scan window of exactly two margins
is `2.0 / 0.5 = 4` in millimeters and 3.9999999999999964 in meters, which truncates to 3. It is
fixed where it lives, in a `_steps` helper with a slack of one part in a billion. Four further
counts of the same shape were routed through it afterward and **the change moved no geometry,
which was verified rather than assumed.** On the nose all four sit on their clamp floor — 400,
400, 120 and 480 — so the truncation cannot be reached there. On the tail two of them clear their
floors, at 191 fit and 957 check points, and 957 is the case worth checking: a 191.4 mm perimeter
over a 0.2 mm spacing puts the ratio on an integer boundary, which is exactly where a slack term
could move a count. It does not — `tail_shell` returned 191 and 957 unchanged, with its wall
unmoved at 23617.3047 mm3. `unit_regime.py --counts` now finds this class with an expression tree,
because the regex first used for it missed two of the four sites:
`int(si.length_m(arc) / SAMPLE_SPACING_M)` closes a parenthesis before the divide.

**Three defects the conversion created, each caught by a check that exists for that class.**
`SLOPE_SLACK` became radians while `_check_slope` still computed degrees, which stopped the P1
precondition firing at all — caught by the check script's own deliberately-shallow negative
control, which is the only thing that can catch an assertion that silently stops asserting. A
FreeCAD document property bound to a sheet expression fed millimeters into a meters offset —
caught by the build, and **invisible to any name sweep, because nothing was renamed**: only the
unit of an existing parameter changed. And a check script handed millimeter literals to a
converted function — caught by the kernel refusing a 6 000 mm box.

**A rename sweep was added for the fourth class**, `unit_regime.py --undefined`: a rename leaves
a dangling reference that raises only on the branch that reaches it, and an attribute read
through an import alias (`ci.WALL_TOL`) is invisible to any scope check. It found 7 bare names
and 58 attribute references, one of them inside a refusal message no passing build executes.

**That decision is made**, [OQ-ARCH-24](#open-questions), resolved 2026-11-02 to alternative 1:
`tools/wall_measure` could not import the conversion layer, because a committed test asserts it
depends on nothing outside numpy and the standard library so that it stays loadable under
FreeCAD's embedded interpreter, and `si.py` imports FreeCAD. But `units.py` is not `si.py` — it
imports only `math`, which IP-FC-8 made deliberate — so admitting `units` to the allowlist costs
the allowlist's purpose nothing. IP-FC-159, the port's own SI parameter layer, is a separate item
and still open.

**And the figure above was measured over too small a tree.** Until 2026-11-02 `unit_regime.py`
enumerated with `os.listdir`, not `os.walk`, so `tools/wall_measure/` was never opened by any
sweep — every earlier "0 still stored in millimeters" excluded 19 modules and 8 022 lines. The
sweep is recursive now and the figures below are taken over the whole tree.

**A number printed in a document, a log or a drawing dimension is not a unit-regime statement.**
The guidelines place display at its own boundary — *"Display, reports, drawings | out | m →
whatever the reader needs"* — so a wall recorded as 0.600 mm in a design document, or a part
dimensioned in millimeters because that is how a printed part is dimensioned, carries its unit
with it and is correct as written. The standard governs what a value is *stored* in. Changing the
stored regime of some future SI parameter layer would not oblige anyone to restate a recorded
measurement, because a measurement with its unit attached is already unambiguous.

---

## What must be preserved

The sweep driver is not incidental scaffolding. Most of its behavior was built in response
to a specific failure, and each of those failures will recur if the port reimplements the
driver rather than reusing it:

| Capability | Why it exists |
| --- | --- |
| Bounded parallel workers | A worker count set from cores alone exhausted memory and crashed a sweep mid-run |
| Atomic writes — render to `*.partial.stl`, `os.replace` on success | An interrupted run left a convincing truncated part that a resume then skipped |
| `--resume` with staleness detection | Skipping on "the file exists" silently keeps stale parts after the geometry changes |
| Preview from the finished mesh | Previews used to cost a second full solid evaluation — the dominant cost of the sweep |
| Validity checks before construction | Roughly half of the Cartesian product is geometrically invalid and must never reach the kernel |
| Deterministic naming and directory scheme | The output tree is the reference corpus that equivalence testing compares against |

**Keep "render is a subprocess".** Today the driver shells out to `openscad.exe`, which is
why a thread pool works — the subprocess releases the GIL. Driving FreeCAD in-process
would hold it, and the whole `RenderQueue` design would need replacing with multiprocessing.
Spawning `freecadcmd.exe` per part instead preserves the queue, the memory budget, the
atomic writes, and the retry path exactly as they are, and swaps one command string.

The cost of that choice is process startup per part, which is higher for FreeCAD than for
OpenSCAD. **That was a measurement, not a design question** — and it has now been taken.

> **MEASURED 2026-08-07 (IP-FC-1): startup is 0.24 s. Subprocess-per-part it is.**
>
> `freecadcmd` on this machine — wall time minus in-script time, stable across runs:
>
> | Workload | In-script | Wall | Startup |
> | --- | --- | --- | --- |
> | Import only | 0.032 s | 0.27 s | **0.24 s** |
> | Box minus cylinder | 0.044 s | 0.40 s | ~0.24 s |
> | Boolean-heavy — 16 cuts, a fuse, 4-way mirror, `removeSplitter` | 0.60 s | 0.84 s | ~0.24 s |
>
> The decisive figure is not the per-part ratio but the **total**: 576 parts × 0.24 s is
> **about 2.3 minutes of startup across an entire sweep**, against a sweep that currently
> runs for hours. Negligible regardless of what a real ported part costs to build — which
> makes the conclusion robust to the one quantity still unknown.
>
> A caveat kept deliberately: the boolean-heavy case is a *synthetic* analog at 7,776
> triangles, while real bulkheads run 25,000–37,000. A true part will build more slowly,
> which only strengthens the conclusion by raising the denominator.

The decision tree that measurement resolves, kept for the record:

| Measurement | Choose | Consequence |
| --- | --- | --- |
| Startup small next to a part's build time | **One `freecadcmd` per part** | Queue, worker budget, atomic writes, retry and resume all survive unchanged; crash isolation per part; threads keep working |
| Startup dominates | **One long-lived worker per thread** | Startup paid once per worker, but crash isolation is lost — a bad part takes its worker's whole batch — and document state leaks between parts unless each is closed explicitly |
| Neither acceptable | **In-process, multiprocessing** | Rewrites the queue; parameter objects must be picklable; the memory-budget logic changes shape |

These parts take seconds to minutes of kernel work each, so the first row is the likely
outcome. It costs one measurement to know, and rows two and three are progressively larger
rewrites that should not be entered speculatively.

**`--resume` needs a new staleness key.** It currently compares the freshly generated
`.scad` text against what is on disk, byte for byte. There is no generated text after the
port. The replacement has to key on the inputs instead: the parameter object plus a version
of the geometry code that produced it.

---

## Verification across the port

This is where the migration is most exposed, and the exposure is not obvious.

### The cheap exact tier does not survive

Verification today is three tiers, each covering what the others cannot:

| Tier | Mechanism | Survives the port? |
| --- | --- | --- |
| [`scad_snapshot.py`](../../src/Fuselage/tools/scad_snapshot.py) | Byte-compare the generated `.scad` for all 576 variants | **No** |
| [`sweep_check.py`](../../src/Fuselage/tools/sweep_check.py) / [`verify_sweep_change.py`](../../src/Fuselage/tools/verify_sweep_change.py) | Measured geometry against a reference tree | Yes, with changes |
| [`verify_drivers.py`](../../src/Fuselage/tools/verify_drivers.py) | Render every GUI driver, treat warnings as failures | Different shape |

The first tier is exact, runs in seconds, and proved most of the Phase 2 work outright —
including the parameter dataclass conversion, where all 576 parts came out byte-identical.
It works *because* the generated `.scad` is a complete written statement of the geometry.
**The port removes that artifact**: FreeCAD builds objects in memory and there is nothing
textual to diff.

Losing it means every Python-side change costs a full render to verify instead of a few
seconds of text comparison. Plan for the replacement rather than discovering the gap
mid-port.

### The replacement: snapshot the parameters, not the source

The cheap tier can be recovered one layer up. The `Parameters` and `NoseParameters`
dataclasses are the complete input to geometry construction and are shared by both
toolchains. Snapshot those for every variant and diff them, exactly as `scad_snapshot.py`
diffs generated text today.

That covers every layer above geometry construction — axes, derivation, validity, naming —
which is where most changes actually land. It does not cover the geometry code itself,
which is what the geometric tier is for. The division of labor is the same as today; only
the boundary moves.

### Equivalence between toolchains

The 576-part output tree is the golden reference. Comparing a ported part against it needs
care about which properties are portable:

| Property | Portable across toolchains? |
| --- | --- |
| Enclosed volume | **Yes — but not as a fraction of itself.** See below |
| Bounding box | **Yes** |
| Hole positions and count | **Yes** |
| The triangle set itself | **No across toolchains, exact within one.** See below |
| Triangle count | **No** — a tessellation setting, measured above at 520 vs 932 for one solid |

`sweep_check.py` compares all four today, and triangle count is currently its *strictest*
signal. That signal has to be dropped for cross-toolchain comparison and kept for
within-toolchain regression. Conflating the two would either mask real differences or
report false ones on every part.

**Volume is portable; a volume *ratio* is not.** [OQ-ARCH-20](#open-questions), decided
2026-09-06, replaces the relative criterion `|Va − Vb| / V` with `|Va − Vb| / (A · 100U)`.
The difference between two meshes of one surface is a **surface** quantity — it is the area
times the distance the surface moved — so dividing it by volume divides a surface quantity by
a bulk one, and the answer then depends on how thick the part happens to be. Measured: under
the old form a shelled cowl was judged **39 times more harshly** than the solid it was
hollowed out of, for no reason except that hollowing it removed most of the denominator.
Dividing by area instead recovers the distance the surface would have to move to account for
the difference, and dividing that by `100U` — the project's own length scale — makes it a pure
number, comparable between parts of different sizes and between a solid and its shell. The
shelled kinds are judged at **6.6e-5**, a figure transferred from what the *solid* cowls
achieve, which only means anything because the metric is comparable across kinds. Every other
kind keeps its own relative figure and is marked in the code as unconverted, because
converting one mechanically gives `k = tol_rel · V/(A · 100U)` — algebraically the same test,
with the volume denominator back inside the threshold.

**Neither `Shape.Volume` nor a mesh volume can be trusted on its own here.** `Shape.Volume`
was measured 0.16 to 0.24 % wrong on two `tail_shell` builds, and merging 535 faces into 449
on the nose moved it by **0.94 % without changing the solid** — so the error is a property of
the face partition and not of the geometry, and it is not predictable from the partition
either: elsewhere two differing partitions agreed to 3.3e-6 (IP-FC-119, IP-FC-120). A mesh
volume is no safer alone. A `tail_shell` wall meshed closed, consistently wound, inside its
build deflection, carrying the right area and with its vertices on the true surface enclosed
**112.5 mm³ less** than the same solid meshed another way, at every deflection tried. The rule
that leaves: a volume that matters is measured twice by instruments that fail differently, or
it is not measured. `solid_measure` exists for that, and refuses rather than returning a
number that is still moving.

**Within one toolchain the exact tier comes back, in a form the port did not lose.** This
section's premise is that byte comparison dies with the generated `.scad`, and for *source*
it does. For geometry it does not: `mesh_stats.canonical_hash` rotates each triangle so its
lowest vertex leads — preserving winding, where sorting the three vertices would flip half of
them — then sorts the triangles and hashes. **Equal hashes mean the same set of triangles, so
the same geometry, exactly**, and its errors run one way only: it can call agreeing parts
different, which costs a closer look, and never differing parts the same. The order-invariance
is what makes it usable rather than a nicety — OpenSCAD writes the same mesh in a different
facet order every run, and one bulkhead rendered into four trees has four different *file*
hashes and one canonical hash. It does not cross the toolchain boundary, because the two
engines do not place vertices in the same places at all. See [OQ-ARCH-19](#open-questions).

### The reference corpus is faceted, and that is a real geometric difference

This is the subtlety most likely to be mistaken for a bug, and the use cases above are
what make it unavoidable.

OpenSCAD has no curved surfaces. Its `cylinder()` is an inscribed prism of `$fa`/`$fs`
facets, so the reference corpus is not an approximation *of* the intended solid — **it is
a different solid**, one whose round features are systematically smaller than round. The
ported part, built on true cylindrical surfaces, will not match it exactly no matter how
finely either side is tessellated.

The difference is not noise. It is **systematic, one-sided, and computable**: an inscribed
regular *n*-gon has area `(n / 2π)·sin(2π / n)` times the circle it approximates, so every
convex round feature in the reference is slightly undersized and every round hole slightly
oversized. At `$fa = 1` — 360 facets — that is about 0.005 % of area per feature, with the
sign depending on whether the feature adds or removes material.

Three consequences:

- **The equivalence tolerance has two components,** not one: tessellation error on the
  measurement (measured above at 0.001 %) *plus* the faceting bias of the reference. Only
  the first shrinks if you tessellate more finely.
- **The sign is predictable per feature,** so a difference in the unexpected direction is
  a genuine finding rather than a tolerance problem. That is worth more than a tighter
  bound.
- **This applies only to comparisons against the OpenSCAD corpus.** UC-2, UC-3 and UC-4
  compare B-rep against B-rep, where the faceting bias is absent. *The claim that stood here —
  that volume is then exact on both sides and the tolerance collapses to floating point — is
  withdrawn, measured 2026-09-05.* B-rep volume is not exact on a B-spline solid, for the
  reasons above, and two independent builds of one `tail_shell` differ by a symmetric
  difference of **2.08 mm³**: 8.8e-5 of the part, a 19 nm mean surface offset, with 65.5 % of
  the surface bit-identical. Small enough that nothing downstream can see it, and far too
  large to call floating point. B-rep against B-rep needs a stated tolerance like everything
  else, and [OQ-ARCH-19](#open-questions) states it.

So the equivalence test is a one-time migration instrument, not a permanent fixture. What
replaces it measures the geometry rather than proxies for it — a symmetric difference and a
surface distance, in millimeters — and in that sense is more precise than anything available
today. **But not uniformly so, and the exception is worth stating plainly:** an OpenSCAD part
built twice is bit-identical and can be proved so by hash, and a FreeCAD part built twice
cannot. The exact tier survives on the far side of the port and not on the near one.

---

## What the design documents constrain

Two findings from Phase 2 bear directly on how the port should be structured, and both
would be easy to lose.

**The joint is one description, not two.** The bulkhead's greeble is formed by subtracting
`corner_end()` — the corner's own end section — from the bulkhead. What survives is the
positive post that fills the corner's bore, with a rib filling the corner's groove. The two
mating halves are complements of a single shape and therefore *cannot* disagree. See
[bulkhead.md](../design/bulkhead.md).

Preserving that property is an architectural requirement, not a stylistic preference. If
the port models the corner's bore and the bulkhead's post as two independent features, a
constraint is needed to hold them together — and constraints can be violated, while
complements cannot.

**Corner and bulkhead share the cross-section, not the length.** They are not independent
designs; they are two halves of one joint. But bay length is *not* part of that coupling:
`FX` scales `unit_length`, which reaches the corner alone, which is why one bulkhead design
serves bays of every length and why the bulkhead sweep carries no `FX` axis. See
[OQ-DES-C3](../design/corner.md#open-questions).

The port should therefore share cross-section and joint parameters between the two parts by
construction, and keep bay length a parameter of the corner only.

---

## Migration sequence

Ordered so that each step's failure is cheap and legible:

1. **Measure `freecadcmd` startup and one part's build time.** Decides whether
   subprocess-per-part is viable, which decides whether the sweep driver survives intact.
   Everything else is easier to change than this.
2. **Port one part end to end** — the corner, which is the simpler of the two joint halves
   and has a design document. Compare against its OpenSCAD reference by volume and
   bounding box.
3. **Port the bulkhead, forming the greeble by cutting with the corner's end section.**
   This is the step that proves the paradigm can express the joint; if it cannot, that is
   the point to find out.
4. **Build the parameter snapshot tool** before porting anything further, so the remaining
   work has a cheap regression check.
5. **Swap the render call in the sweep driver**, keeping the queue, resume, atomic writes,
   and previews.
6. **Run the full sweep and compare against the reference tree** by portable properties.
   **UC-1 is complete here**, and the migration proper is done.
7. **Then, and only then, the capabilities the port existed to enable.** UC-2 and UC-3
   first — `.FCStd` and `.step` exports, both of them export steps on a solid that already
   exists, and the two use cases OpenSCAD could never reach.
8. **UC-4** — cowl interior surfaces first (the new geometry), then assemblies and joints.
9. **UC-5** — the Blender export path, explode transforms, animation.
10. **UC-6** — new components, in whatever order the airframe needs them. The 2D vector
    output kind for cutting templates has no precedent in the toolchain and should be
    prototyped on one panel before the others are designed around it.
11. **UC-7** — drawings. Part drawings can follow UC-2 directly; assembly drawings depend
    on UC-4, so the two halves of this use case land at different times and should be
    planned as such.
12. **UC-8** — analysis, in tiers. The non-printed components and mass properties (tier 1)
    are worth doing early and independently: they need no solver, they answer the weight
    and CG question the project asks constantly, and modeling the longerons and panels is
    prerequisite work for every later tier anyway. Stress analysis follows UC-4, because
    bonded interfaces are a property of the assembly.
13. **UC-9** — but **its first half belongs at step 7, not here.** Getting the OML as a
    STEP surface instead of a 36 MB mesh is what makes the cowls first-class in UC-2, UC-3,
    UC-4 and UC-7; deferred to the end, those four ship with the cowls quietly excluded.
    The aero half — driven generation, VSPAERO force and moment — has no such constraint
    and can follow at leisure.

Two orderings are deliberate. **Step 3 before step 4:** the greeble is the highest-risk
geometry in the project, and finding out it does not map cleanly is worth more than having
a faster test suite while porting parts that were never in doubt. **Steps 7–8 after step
6:** UC-2 and UC-3 cost almost nothing once UC-1 lands, so they should not be entangled
with it — but UC-4 pulls in new geometry and a new failure mode, and starting it before
the port is verified would make it impossible to tell which layer a discrepancy came from.

---

## The bulkhead flange's chamfer and rounded corners

Recorded while deciding [OQ-ARCH-13](#open-questions) and [OQ-ARCH-14](#open-questions).

### What the feature is

The bulkhead is a flat plate with a wall — the flange — standing up around its outer edge. Where
the inside of that wall meets the flat material inboard of it there is a sharp internal corner,
and the flange chamfer fills it with a 45 degree face. It is extra material, not a cut: it is one
of eight pieces union'd together to make the flange.

**What it is for, stated 2026-08-16:** it runs the full interior perimeter of the flange and
continues around the bolt or anchor, and its job is **strain relief** at that interior corner
between the flange and the web. That is a structural purpose, not a cosmetic break of a sharp
edge, and it is not recoverable from the code — the geometry says where the material is and
nothing says why.

Two things follow that matter here. The feature is **defined by the corner it follows**, so
wherever that corner goes the chamfer must go. And its **size is a structural quantity**, so it
is not free to be changed for modeling convenience.

The run, traced from the assembled part — along the inside of the flange, then turning in to the
bolt:

![Where the flange chamfer runs on the bulkhead](img/flange_chamfer/where.svg)

Sawn through square, at the place marked above, the flange is 1.2 mm thick and stands 6 mm up
from a plate 0.8 mm thick. The chamfer is the shaded wedge in the corner between them — 1.0 mm
along the flat and 1.0 mm up the wall, at 45 degrees:

![The flange sawn through, with the chamfer picked out](img/flange_chamfer/section.svg)

### What the four rounded corners are

The same job — filling an internal corner between two surfaces — but with a circular arc instead
of a straight face. This one fills the corner between a wall that runs diagonally across the
bulkhead and the raised boss around a bolt hole:

![A rounded corner and the two surfaces it touches](img/flange_chamfer/rounded_corner.svg)

### Why the chamfer sits awkwardly in this work

Both kinds of feature are defined against two surfaces, so the difference is not that one has a
relationship and the other does not. The difference is what has to happen before you can say
where it goes.

For a rounded corner of a given radius there is exactly one position where the circle touches
both surfaces, and finding it takes algebra. In the model as it stands that algebra was done by
hand and the answer stored as a pair of coordinates in a spreadsheet, so what survives is a
number and the reason for it is gone. That is what the work in progress is for: put the
requirement in a sketch, let FreeCAD find the position, and the reason is in the model again.

For the chamfer there is nothing to find. Its two ends are 1.0 mm from the corner along each
surface, which is a measurement, not a solution.

That is why the work these five features belong to describes what it covers in two ways that
disagree here, in a single sentence:

- **by what the feature is like** — the features whose position is worked out from where another
  feature ended up
- **by where the code lives** — the five fillets and chamfers in `freecad/fillets.py`

The four rounded corners match both. The chamfer matches the second and not the first.

### What was measured

On 2026-08-16 each of the four rounded corners was checked, on all 148 buildable bulkheads,
against the claim that its position is exactly where the two surfaces it touches put it. All four
hold to within 3.6e-15 mm — so the coordinates in the spreadsheet today really are those contacts
worked out by hand, and replacing them with stated requirements will not move the part.
`tools/fillet_intent.py` is that check. The chamfer is absent from it because there is no
equivalent claim to test.

### How the chamfer is built today, and why

Two prisms, one running along the flange and one turning in toward the bolt. Each is a
rectangular box with a second box, rotated 45 degrees, subtracted from it to take one corner off
— so a flat 45 degree face is expressed as the leftover of one box minus another. Nine
spreadsheet rows size and place those boxes, and it is the only feature in the file built in a
rotated frame of its own rather than in the part's coordinates.

The figures are generated by `tools/draw_flange_chamfer.py`. The two that show the part are
traced from the assembled bulkhead for U = 1.0, bolt end, 3/16 in panel, from a snapshot written
by `chamfer_analysis/measure_chamfer_context.py`; re-run that if the geometry moves.

### Where this comes from

OQ-ARCH-13 asked whether the flange chamfer belonged in the work that replaces hand-worked-out
positions with stated geometric requirements. It was decided that it does not, on this test:

> a feature whose position has to be **worked out** from where another feature ended up belongs
> in the work; one whose position is simply **measured** from flat faces does not

That test was applied to the chamfer and it excluded it. It has not been applied to the four
rounded corners, because when it was written they were all assumed to be on the other side of
it. Two of them are not.

### Where the four are

All four are small rounded corners inside the standing flange, repeated once per octant, so
there are thirty-two of them on a bulkhead. One sits where the flange wall turns the outer
corner; the other three are clustered around each bolt. At the scale of the whole part they are
marks rather than shapes, which is why the two details below are needed:

![The four flange fillets located on the bulkhead](img/fillet_scope/bulkhead.svg)

### What the two already converted had to remove

The bolt-flange fillet's height was `sqrt(max(r_bolt_fillet^2 - dx^2; 0)) + bolt_c`, and the
web-to-bolt fillet's pair came out of the same shape of expression. Both are the leg of a right
triangle whose hypotenuse is the tangency distance: you cannot write the answer down without
solving for it, and both carried a `max(...; 0)` that returned a plausible wrong position
instead of reporting an impossible requirement. That defect is what started this work.

Nothing of that kind is left. After the two conversions, **no clamped square root remains
anywhere in `fillets.py`**. The `sqrt(2)`s that survive are the constant for a 45 degree line,
and the two surviving `max(...)` calls select between two candidate faces rather than clamping a
discriminant.

### The outer corner fillet: measured, and doing real work

Its center is `flange_inner_x - flange_fillet_radius` and `flange_y - flange_fillet_radius`. The
two faces are at right angles, so each coordinate is one face minus the radius, and there is
nothing to solve:

![The outer corner fillet in the notch between two perpendicular flange faces](img/fillet_scope/outer_corner.svg)

It is also unambiguously a real feature. Fusing it into the flange adds between **0.75 and 163.9
mm³** that no other body supplies, across all 44 measured variants, growing with `U` as a
1.5 mm fillet on a 75 mm part should.

So by the test as written it belongs on the chamfer's side of the line: measured, not solved —
but it is genuinely part of the shape.

### What the two web fillets are for

Recorded 2026-08-17, because it is not recoverable from the code and the first two attempts at
these figures were drawn without it.

A 45 degree web runs from the bolt boss to the greeble — the corner block the bulkhead's corner
socket is cut into. Where that web meets something at each end, there is a fillet:

- **the web-to-bolt fillet** rounds the **bolt end**, where the web meets the boss around the
  bolt hole;
- **the greeble-to-web fillet** rounds the **greeble end**, where the web runs into the corner
  block.

They are a pair, one per end of the same web, and the names say so. The web-to-bolt fillet is
frequently **hidden entirely by the bolt-flange fillet** — that is what its 7% net share at
U = 3.0 above means, and it is expected rather than a defect: at that flange thickness and
fillet radius the bolt-flange fillet already covers the web's bolt end.

### The greeble-to-web fillet: the conditional is a clamp, and it fires into the bolt hole

Its x reference is

    gtw_start = max(flange_inner_x; -bolt_offset)

`flange_inner_x` is the corner block's side face, which is the surface the greeble end of the
web runs into — the junction this fillet exists to round. The `max` stops that reference running
*past the start of the web*, since the web begins at the bolt center and there is nothing to
fillet beyond it.

**When the clamp fires, there is little or no junction left.** If the corner block's face lies
outboard of the bolt, the block reaches past the bolt and swallows the web, so the web has no
greeble end to round. Measured across the 44 variants as the volume of web lying outside the
flange base:

| branch | variants | web outside the flange base |
| --- | --- | --- |
| flange face | 35 | 1.84 to 1199.7 mm³ — **always some** |
| bolt center, clamp fires by ≥ 2 mm | 5 | **0.00000** — the block has swallowed all of it |
| bolt center, clamp barely fires (≤ 0.56 mm) | 4 | 0.35 to 1.33 mm³ — a sliver survives |

In the flange-face branch the web emerges everywhere and the fillet lands on the junction. In the
bolt-center branch — 27 of the 148 valid variants — the clamp moves the reference onto the bolt
centerline and the fillet body goes with it, into the bolt hole. Where the clamp fires by a clear
margin there is genuinely nothing left to round. Where it barely fires a sliver of web still
emerges, and the fillet is *still* parked on the bolt centerline rather than on that sliver's
junction — so in neither case does it end up on the surface it exists for.

**This is the defect that started this work, in a different disguise.** A `max(...)` returning a
plausible position rather than reporting that the requirement cannot be met is exactly what the
clamped square roots did in the two fillets already converted. The difference is only that this
one clamps a *reference* rather than a discriminant.

![The greeble-to-web fillet in both branches of its conditional](img/fillet_scope/greeble_buried.svg)

Consistent with there being nothing for it to do, it contributes almost nothing anywhere. Over
the 44 variants measured by `fillet_scope_analysis/sweep_fillet_share.py`:

| variants | net material it contributes to the **positive** |
| --- | --- |
| 33 of 44 variants | **exactly nothing** — the fuse is identical without it |
| the other 11 | at most **0.042 mm³** |

For scale, the outer corner fillet's smallest contribution anywhere is 0.75 mm³, eighteen times
the greeble-to-web fillet's largest.

**That table is about the positive, not about the part, and the difference turned out to matter.**
The fillets are fused before the bolt hole and the corner socket are cut, so a body can be net
new material in the fuse and still be gone from the finished octant. Measured at the finished
stage after the decision was implemented, the clamped body's contribution is **zero in all 27
variants that have it** — it lies inside the bolt hole, which is cut afterwards. See the
correction at the head of this section.

**Two thirds of the body is not a fillet.** The shape in the figure is not a drawing error and
not a porting error — `fillets.py` reproduces the OpenSCAD polygon exactly, and that polygon is
squared off. The arc is correctly tangent to `x = gtw_start` at one end and to the greeble web's
45 degree face at the other, but the straight edges do not stop at the corner where those two
surfaces meet: one runs *past* it down the vertical face, and the other returns horizontally at
`y_corner_fillet_end`. Everything below the web face is inside the web already. Both areas are
exact multiples of the radius squared, with no dependence on `flange_thickness`, so the ratio is
the same in every variant:

| region | section area | share |
| --- | --- | --- |
| the body as built | `r²(1/√2 − 1/4 − π/8)` = 0.06441 `r²` | 100% |
| the fillet proper | `r²(√2 − 1 − π/8)` = 0.02151 `r²` | 33% |
| inside the greeble web | 0.04289 `r²` | 67% |

In a union that is harmless, and it is a reasonable CSG shortcut — the web supplies the excess,
so the extra material costs nothing to carry. It does mean the body cannot be read as a fillet
on its own, and that a conversion would be constraining a shape whose outline is two thirds
scaffolding.

**None of the four are shaped like fillets, and that is worth knowing before reading the
figures.** Each is a covering block clipped by a half-plane and a relief stack, anchored at the
bolt center or the flange corner, whose only functional part is the arc at the far end. Measured
as the share of each body that is material no other body already supplies, at U = 3.0, 1/8 in
panel:

| fillet | own volume, mm³ | net new | share |
| --- | --- | --- | --- |
| outer corner | 178.9 | 69.1 | 39% |
| bolt-flange *(converted)* | 1300.7 | 244.2 | 19% |
| web-to-bolt *(converted)* | 1182.9 | 87.6 | 7% |
| greeble-to-web | 70.9 | 0.0 | 0% |

The two already converted are on the same spectrum as the one in question — the web-to-bolt
fillet's body is 93% overlap. What separates the greeble-to-web fillet is that its share reaches
zero, not that it is the only wedge.

**What is *not* general: being cut away by the bolt hole.** In the two variants drawn above the
body lies inside the bolt hole and is removed wholesale when the hole is cut, leaving nothing at
all in the finished part. That is a small-`U` effect, not the rule — it happens in 5 of the 44,
all at `U ≤ 1.0`, and from `U = 1.5` up the entire body sits inside the part, reaching 168 mm³ at
`U = 4.0`. The corpus-wide fact is the one in the table above: whatever the fillet occupies, the
bodies around it already supply it.

**One bulkhead type was measured, not all five.** Both sides of the conditional are functions of
`U` and the panel only, so `end_bolt` visits every distinct corner geometry; the other four types
would re-measure the same corner. That is an assumption, stated here because it is the one thing
that would widen the result if it were wrong.

### What it would cost to convert either

Each conversion is roughly what the last one was: a construction sketch, two `Tangent`
constraints, an entry in `check_tangency.py`, and verification that nothing moved. The
verification is the bulk of it.

Against that, the outer corner fillet has **no unsatisfiable configuration at all** — a circle of
any radius is tangent to two perpendicular lines — so one of the four permanent checks, that an
impossible setup is refused, has nothing to assert for it. A check table entry that silently
asserts less than it appears to is its own small liability.

And the greeble-to-web fillet needs a sketch that can express a reference which is sometimes not
there at all, and **refuse** rather than substitute one — which is more than either completed
conversion had to do, and is also the point of doing it.

The figures are generated by `tools/draw_fillet_scope.py`, traced from the assembled bulkhead by
`fillet_scope_analysis/measure_fillet_context.py` for U = 3.0 and U = 0.75, bolt end, 1/8 in
panel — one variant of each branch, same panel, so only the size flips the branch.

**The variants are chosen for separation, not convenience.** The first pair drawn here were
U = 0.75 and U = 0.5 at a 0 mm panel, where `flange_inner_x` is −5.95 against a bolt center at
−6.00. At 0.05 mm apart the two candidate references cannot be told from one another on the
page, and at that size the fillet vanishes into the bolt hole as well, so the figure showed a
degenerate case and read as an error in the geometry rather than as the geometry. These two
separate by 8.80 mm and 2.30 mm.

Two further conventions, both learned by getting them wrong:

- **The plan view shows each fillet intersected with the finished octant**, not the body as
  built. A fillet is a positive, fused before the bolt hole and the corner socket are cut, so
  drawing the body itself paints over holes the part has and reads as a placement error. The
  detail views show the body as built, because what the body overlaps is the question.
- **All four fillets carry their own color.** Drawn in one color the two already converted
  read as a single pinwheel around the bolt, and there is no way to check either against where
  it is supposed to be.

The volumes come from `fillet_scope_analysis/sweep_fillet_share.py`. Re-run both if the geometry
moves.

## Open questions

| ID | Summary | Blocking |
| --- | --- | --- |
| OQ-ARCH-21 | How is the reproducibility criterion sampled: what sample count, seed and combination rule? | Not blocking |
| OQ-ARCH-26 | What is the gate on a change that moves the emitted `.scad`'s digits but not its geometry? | Blocking IP-FC-159 |

### OQ-ARCH-1 — `Part::` or `PartDesign::`? — RESOLVED 2026-08-07

**Problem**

The roadmap calls this the decision that shapes the whole phase. The geometry today is
CSG: unions and differences of primitives and extrusions, with masks trimming an octant and
mirrors tiling it.

**Alternatives**

1. **`Part::` primitives with booleans.** Benefit: maps directly onto the existing code, so the
   port is a translation rather than a redesign. Drawback: less idiomatic FreeCAD.
2. **`PartDesign::` bodies with sketches.** Benefit: idiomatic. Drawback: a body is a single
   contiguous solid, and reusing one body as a cutter for another is awkward — which is a direct
   problem for the greeble, whose whole safety property is that both halves are complements of one
   shape.
3. **`Part::` for the joint, `PartDesign::` for the rest.** Benefit: keeps the risky part in the
   paradigm that suits it. Drawback: two paradigms in one codebase, and the boundary between them is
   another thing to get wrong.

**Recommendation**

**Alternative 1.** The single-description property of the greeble is the strongest constraint in
the geometry and `Part::` preserves it for free. The fillet fragility is real but confined to the
flange and web features, which are the least load-bearing geometry in the project.

**Decision**

**Build the parts *both* ways, then choose.** Neither alternative is
selected on paper. IP-FC-5 produces a `Part::` corner **and** a `PartDesign::` corner, and
the paradigm decision follows from comparing them.

**What the comparison must produce**, so it decides something rather than becoming two
prototypes nobody chooses between:

1. Identical measured geometry from both — volume and bounding box against the OpenSCAD
   reference, to prove both are correct before either is preferred.
2. A statement of whether the greeble can be formed in `PartDesign::` by reusing the
   corner's end section, and what it costs if not.
3. Line counts and, more importantly, how each behaves when a parameter changes — a
   regenerate across several `U` values, checking whether fillet references survive.

**Rationale**

This is a deliberate deferral, and it is bought rather than free — it costs a second
prototype. It is worth that because the roadmap calls this "the decision that shapes the
whole phase", and the arguments on each side are of a kind that prototypes settle and
reasoning does not:

- Whether `PartDesign::` can express the greeble's single-description property at all, or
  needs a constraint where `Part::` has an identity, is a question about how the workbench
  behaves — not about the geometry.
- Whether programmatic edge selection for fillets is as fragile as feared is a question
  about topological naming stability across a parameter sweep, which only a sweep answers.
- Whether sketch-based construction is genuinely a "bigger rewrite" is a question about how
  much of the octant-and-mirror structure survives, which is visible once one part exists
  in both forms.

**Caveats**

Until IP-FC-5 reports, no other part is ported. That is the point of the deferral.

**Where it is recorded**

[IP-FC-5](../implementation/freecad_migration.md) builds the corner both ways.

### OQ-ARCH-2 — What replaces the exact verification tier? — RESOLVED 2026-08-07

**Problem**

`scad_snapshot.py` is exact, runs in seconds, and disappears with the generated `.scad`.

**Alternatives**

1. **Snapshot the parameter dataclasses instead.** Benefit: same cost and exactness. Drawback:
   covers nothing below geometry construction, so geometry changes still cost a render.
2. **Serialize each `Shape` to BREP and byte-compare.** Benefit: covers the geometry layer exactly.
   Drawback: BREP is not obviously stable across kernel versions or construction order, so a false
   difference is likely.
3. **Accept the loss and rely on measured geometry alone.** Benefit: no work. Drawback: every
   Python-side change costs a full sweep.

**Recommendation**

**Alternative 1 now, alternative 2 opportunistically.** They compose — parameters above, BREP below
— and 1 is cheap enough to build before it is needed.

**Decision**

**Do both, and pursue every shape-comparison method available.**
Alternative 3 — accepting the loss — is rejected outright. The governing statement:

> **At this point we cannot afford to operate without verification coverage.**

**What this commits to building:**

| Method | Layer it covers | Item |
| --- | --- | --- |
| Parameter snapshot | everything above geometry construction — axes, derivation, validity, naming | IP-FC-2 |
| BREP serialization compare | the geometry layer, exactly, within FreeCAD | IP-FC-32 |
| Measured geometry | cross-toolchain and within-toolchain | survives as `sweep_check.py` |
| Generator-script render | that every part still builds at all | successor to `verify_drivers.py` |

**Rationale**

That is a stronger position than any single alternative above, and it reframes the
question. The default is **not** "pick the cheapest adequate check". It is **try every
method, keep everything that works, and deprecate a method only after demonstrating it
cannot be made to work** — a failed attempt is evidence; an untried idea is not.

These are complements, not competitors. A parameter snapshot cannot see a geometry change; a
BREP compare cannot see a naming change; measured geometry sees both but costs a render.
**Layered coverage is the goal and redundancy between layers is a feature** — Phase 2 found
defects that only one of its three tiers could have caught, more than once, and the two dead
parameters (OQ-DES-B6, OQ-DES-C3) were invisible to *all* of them.

**Why this matters more after the port than before.** Phase 2's cheapest tier was exact,
ran in seconds, and carried most of the verification load. The port deletes it. Replacing
one strong check with one weaker check would quietly reduce coverage at exactly the moment
the codebase is least trustworthy — a newly ported geometry engine with no track record.
Several partial checks is the right response, even though it is more work than the
arrangement it replaces.

**Caveats**

**Grounds for deprecating a method:** demonstrate that it produces false results or cannot
be made to work, and record the finding. "It seemed redundant" is not sufficient, because
redundancy is the property being bought.

**Where it is recorded**

The table under the decision names the work item for each method.

### OQ-ARCH-3 — Is subprocess-per-part viable? — WITHDRAWN 2026-08-07

**Problem**

Keeping "render is a subprocess" preserves the entire sweep driver. It costs a FreeCAD process
start per part, and FreeCAD starts far more slowly than OpenSCAD.

**Alternatives**

1. **One `freecadcmd` process per part.** Benefit: the queue, worker budget, atomic writes, retry,
   and resume all survive unchanged. Drawback: startup cost multiplied by part count.
2. **One long-lived worker process handling many parts.** Benefit: startup paid once per worker.
   Drawback: loses crash isolation — one bad part can take a worker's whole batch.
3. **In-process, multiprocessing instead of threads.** Benefit: no process-per-part startup.
   Drawback: rewrites the queue.

**Recommendation**

**Measure before choosing**, and this is step 1 of the sequence above. If startup is a small
fraction of a part's build time — plausible, since these parts take seconds to minutes of kernel
work — alternative 1 wins on every other axis.

**Why withdrawn**

**This was miscategorized.** An open question is a decision requiring judgment between
alternatives whose merits cannot be settled by looking. This is a **measurement** — take the
`freecadcmd` startup time and a single part's build time, and the answer follows
mechanically from the ratio. There is no design judgment in it.

Nothing is lost by withdrawing it; the ID is retained rather than renumbered so that
references elsewhere stay valid.

**Worth noting as a pattern**, since this document raised nine questions and one of them
was not a question: *"we do not know X"* is not sufficient grounds for an OQ. The test is
whether knowing X requires a **decision** or merely an **observation**. If an afternoon of
measurement settles it, it is a work item.

**Where it is recorded**

The substance has moved to where it belongs:

- **The measurement** is [IP-FC-1](../implementation/freecad_migration.md), already an
  unblocked work item and the first thing in the plan.
- **The decision tree** — which architecture each outcome implies, and what each costs — is
  in [§What must be preserved](#what-must-be-preserved), beside the discussion of why the
  driver keeps its subprocess model.

### OQ-ARCH-4 — What becomes of the OpenSCAD implementation? — RESOLVED 2026-08-07

**Problem**

The roadmap says do not delete it before the FreeCAD path is proven across the full
parameter range, which settles the near term but not the end state.

**Alternatives**

1. **Retire it once equivalence is demonstrated.** Benefit: one implementation to maintain.
   Drawback: loses the only independent check on the new geometry.
2. **Keep it as a cross-check, run on demand.** Benefit: two independent implementations of the
   same geometry is a strong check — the current design documents were written partly by reading it.
   Drawback: every geometry change must be made twice or the check rots into a source of false alarms.
3. **Freeze it as a reference corpus, not as code.** Benefit: keeps the 576-part output tree as the
   golden reference forever, at no maintenance cost. Drawback: the reference goes stale the moment the
   geometry legitimately changes.

**Recommendation**

**Alternative 3.** A frozen corpus captures nearly all the value of alternative 2 — an independent
statement of what the geometry was — without the standing cost of maintaining two implementations,
which alternative 2 will lose to entropy.

**Decision**

**Alternative 1 — retire it.** No new geometry will be developed in
OpenSCAD, and two implementations will not be maintained in parallel. **Once verified, the
FreeCAD implementation becomes the definition of correctness.**

**The corpus is therefore a migration instrument with a defined end of life, not an asset:**

| Phase | Role of the OpenSCAD output |
| --- | --- |
| Until IP-FC-13 | **The datum** — every ported part is checked against it |
| At IP-FC-13 | Equivalence demonstrated across the full parameter range |
| After IP-FC-13 | **Superseded** — FreeCAD defines correctness; the OpenSCAD implementation is removed |

**Rationale**

That last clause settles it, and it is what my recommendation missed. Alternative 3 proposed
keeping the OpenSCAD output as a frozen reference corpus — but a corpus is only useful as a
*datum*, and there cannot be two definitions of correctness. The moment IP-FC-13 signs off
equivalence, the OpenSCAD tree stops being an independent check and becomes a second,
unmaintained answer to a question that now has an authoritative one. Keeping it invites
someone to read a disagreement as ambiguous when it is not.

**Deleting it is safer than it feels**, which is worth stating because working code is hard
to throw away: the implementation lives in git history and stays recoverable indefinitely.
Removing it from the working tree destroys nothing — it stops it being read, maintained, or
mistaken for authoritative. And the part that *would* genuinely have been lost, the design
intent the code was the only record of, is now in [corner.md](../design/corner.md),
[bulkhead.md](../design/bulkhead.md) and [cowl.md](../design/cowl.md).

**Caveats**

**Two conditions on the removal**, both still binding:

1. **Not before the full parameter range is proven** — IP-FC-13, not the first part that
   matches.
2. **Not before the design documents are checked against it one last time.** They were
   reconstructed *from* this code; once it is gone, an error in them is no longer
   falsifiable against the original. This session found several such errors, so the risk is
   demonstrated rather than theoretical.

**Where it is recorded**

Tracked as IP-FC-34.

---

### OQ-ARCH-5 — How is the cowl interior surface generated? — RESOLVED 2026-08-07

**Problem**

Required by UC-4. The interior must be a per-layer 2D inset matching slicer behavior, not
a perpendicular shell offset — see the use-case section for why the two differ and why the
difference is intended.

**The parameter question is settled.** Extrusion width already exists; it was stored under
the name `nozzle_diameter` and has been renamed (IP-GEO-24). No new field is needed, and —
more to the point — no new field should be *added*, because doing so would produce two
nearly-equal parameters where the design has one.

The offset should still be expressed as an explicit multiple, `n_perimeters ×
extrusion_width`, so the count and the width stay separately visible. That matches the
existing convention for `flange_thickness` and `plate_thickness`, which are already whole
multiples of extrusion width and layer height respectively.

**What remains open is the method** — how layers are sliced, how the inset is computed per
layer, how the sections are joined into a solid, and what supplies material at
near-horizontal surfaces where a horizontal inset leaves none.

**Alternatives**

1. **Slice-and-loft** — section the solid at `layer_height` intervals, offset each 2D contour
   inward by `n_perimeters × extrusion_width`, and loft the resulting contours. Benefit: directly
   mirrors what the slicer does, so the model matches the print by construction. Drawback: produces
   one contour per layer — thousands for a large cowl — so the loft is heavy and the resulting B-rep
   is large.
2. **Coarse slice-and-loft** — the same, at a spacing much larger than `layer_height`, chosen so
   the offset error stays within tolerance. Benefit: far cheaper. Drawback: no longer exactly what the
   printer produces.
3. **3D shell offset with local correction** — use `Part::Offset`/`makeThickness` for the bulk, and
   correct where the surface approaches horizontal. Benefit: one kernel operation for most of the
   surface. Drawback: offsets normal to the surface, which is *not* what the slicer does, so it is
   wrong by `1/cos α` everywhere the surface is not vertical — precisely the error this use case
   exists to avoid.
4. **Two surfaces, explicitly** — model a nominal interior independent of slicer behavior, and
   record that it is an idealisation. Benefit: simplest to build and to reason about. Drawback:
   diverges from the printed part in a way that matters for UC-8.

**Recommendation**

**Alternative 2.** It keeps the mechanism that makes the result correct — horizontal insets,
matching the slicer — while avoiding a per-layer loft that no downstream consumer needs at full
resolution. Alternative 3 is the tempting one and should be resisted: a normal offset is the exact
error mode this use case was raised to prevent.

**Decision**

**Alternative 2, with four requirements on the surface it produces.**

1. **Curvature-aware, adaptive section spacing.** Not a fixed interval. Section density
   follows local curvature — close where the OML turns hard, sparse where it is nearly
   straight. Uniform spacing wastes sections on the parallel midbody and under-samples the
   nose radius, which is the one place accuracy matters.
2. **Bidirectional curvature.** The interior must be doubly curved — circumferentially
   *and* axially. Not developable, not ruled.
3. **Axial continuity: G1 tangency is the threshold, G2 curvature is the objective.**
   Tangency across every section join is the minimum acceptable result; curvature
   continuity is the goal to design toward.
4. **Explicitly not a ruled surface with tangency discontinuity.** A loft that
   straight-lines between adjacent contours and meets only C0 at each section is precisely
   the failure this requirement excludes.

**Rationale**

**Why the continuity requirement is not cosmetic.** Wall thickness is the *difference*
between exterior and interior surfaces. The exterior is a piecewise cubic Bézier carrying
G2 across several stations by design (§1.2). If the interior is only C0 at its section
joins, then **wall thickness is discontinuous at every join** — a thickness step at a seam
the exterior does not have — even though each surface is individually acceptable. That is a
stress raiser for UC-8 and a visible artifact in UC-4 and UC-7.

Matching the interior's continuity class to the exterior's is the real requirement; G1
threshold / G2 objective is how it is stated.

**What this rules out in implementation.** A `ruled=True` loft is excluded by (4). So is a
`ruled=False` loft that merely interpolates the section curves without tangency
constraints, since that satisfies neither (3) nor generally (2). The method wants a surface
**fit** through the offset contours with continuity conditions imposed — the same class of
construction OpenVSP uses for the exterior, applied to the interior.

**Adaptive spacing has a natural termination test:** refine the interval until the deviation
between the fitted surface and the true per-layer offset falls below tolerance. That makes
spacing a derived quantity rather than a tuning knob, and gives the algorithm document a
convergence criterion to state.

The near-horizontal material rule — the equivalent of a slicer's top and bottom solid
layers — remains the main undecided item inside IP-FC-16. **Settled 2026-08-21 by
[OQ-ARCH-17](#open-questions): there is no such rule, because the design has no
near-horizontal geometry and the cowl has no top or bottom skin.** It had stood here as the
main undecided item since 2026-08-07 without ever being filed as a question, so it blocked
IP-FC-16 while reading as prose. What IP-FC-16 carries instead is the precondition, asserted
rather than assumed.

**Caveats**

**Amended 2026-08-09 by OQ-DES-CW6: this surface is not what gets printed.** Cowls are
printable in **spiral vase mode**, which permits one contour per layer and no interior
geometry at all, so a cowl carrying this interior surface is no longer vase-printable. The
interior therefore serves UC-2, UC-3, UC-4, UC-7 and UC-8, and the UC-1 export continues to
come from the un-shelled notched blank — two representations from one parametric source, as
[cowl.md §6.4](../design/cowl.md) records. Two consequences here. First, alternative 4's
"diverges from the printed part" drawback is no longer a drawback to be weighed: divergence
is the *design*, and the thing to guard is that the two paths stay separate. Second, the
interior's fidelity requirements above are unchanged but their justification narrows — they
matter because analysis and assembly need them, not because a printer will follow them.

**Where it is recorded**

**The full method belongs in an algorithm document**, not here — see IP-FC-16.

### OQ-ARCH-6 — How are assembly joints defined and stored? — RESOLVED 2026-08-07

**Problem**

Required by UC-4: fuselage unit, nose, tail, and full fuselage assemblies with real joints.

The unresolved part is where the mating information lives. The geometry already knows how
the parts mate — the greeble post and its bore are complements of one shape, and the bolt
pattern is a shared parameter — so an assembly could in principle place parts by
construction rather than by constraint. That is the same argument that appears in
[OQ-DES-C3](../design/corner.md#open-questions) for the joint itself.

**Alternatives**

1. **Place parts by construction, from the parameters that already position them.** Benefit: cannot
   be inconsistent, for the same reason the greeble cannot. Drawback: not a FreeCAD Assembly document,
   so it does not interoperate with the Assembly workbench's tooling.
2. **Use FreeCAD's Assembly workbench with real joints.** Benefit: idiomatic. Drawback: constraints
   can be violated or fail to solve, which is a new failure mode in a batch context.
3. **Both — construction for placement, joints added for downstream use.** Benefit: placement stays
   deterministic while the assembly still carries joint semantics for consumers. Drawback: two
   representations of the same relationship, which is exactly the class of duplication this project
   has spent Phase 2 removing.

**Recommendation**

**To measure alternative 2's headless behavior first**, because it decides whether the choice is
real. If the Assembly workbench does not script cleanly under `freecadcmd`, alternative 1 is the
only option that runs in a sweep.

**Decision**

**Alternative 2 — FreeCAD Assembly with real joints.**

This buys what UC-4 and UC-7 actually need: interference checking, kinematics, and an
assembly that exports to STEP as an assembly rather than as a bag of solids.

**Rationale**

**The headless question becomes a work item, not a decision gate.** Confirming that the
Assembly workbench scripts under `freecadcmd` is now a prerequisite task inside IP-FC-19
rather than a condition on the choice. If it turns out not to script, that is a problem to
solve — not a reason to revisit the decision.

**The one real objection to this option has a cheap mitigation, and it should be built in
from the start.** The drawback of joints over construction is that a constraint can fail to
solve, or solve to something unintended, and in a batch context nothing would notice.

But **the constructed placement remains computable from the parameters** — that is what
alternative 1 would have used, and those parameters do not go away. So:

> **Solve with joints; verify against the constructed placement.**
> For every assembly, compute where each part *should* sit from `unit_width`,
> `bulkhead_thickness`, `unit_length` and the rest, and assert the solver put it there
> within tolerance.

That converts the failure mode from silent into loud, at the cost of arithmetic that is
already available. It preserves the property [OQ-DES-C3](../design/corner.md#open-questions)
established — that parts sharing parameters cannot drift — while still producing a real
assembly with real joints.

**Caveats**

**Note what this does and does not change about the geometry.** Parts still share their
cross-section and joint parameters by construction; the greeble is still formed by cutting
with `corner_end()`. Joints are an additional layer describing how parts relate, for the
benefit of downstream consumers. They are not a substitute for the parametric consistency
that makes the parts fit in the first place, and nothing here should be read as license to
let the two representations diverge.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-ARCH-7 — What decides which dimensions a generated drawing carries? — RESOLVED 2026-08-07

**Problem**

Required by UC-7. Projecting a view is the easy part; TechDraw does it from any shape.
The hard part is *which* dimensions to place, and that is a question about design intent,
not geometry. A part has hundreds of dimensionable edges and a useful drawing carries a
dozen.

The observation that shapes this: **the parameter set already is the design intent.**
`corner_radius`, `bolt_offset`, `panel_thickness`, `bulkhead_thickness` are exactly the
quantities a reader of the drawing needs, and they are exactly what the geometry was
built from.

**Alternatives**

1. **Generate the dimension scheme from the `Parameters` object.** Benefit: a drawing is guaranteed
   to dimension the things that are actually parametric, and it cannot drift from the model — both
   come from one source. Drawback: needs a mapping from each parameter to the edges or faces that
   express it, which is per-part work and brittle if the topology changes.
2. **Hand-author a drawing template per part type** , reused across variants. Benefit: full control
   over layout and standards compliance. Drawback: the template references specific edges, so it
   breaks when the geometry changes.
3. **Dimension only the interfaces** — bolt pattern, mating diameters, overall envelope — and treat
   internal structure as non-dimensioned reference geometry. Benefit: small, stable set. Drawback: not
   a manufacturing drawing in the full sense.

**Recommendation**

**Alternative 3 first, then 1.** The interface dimensions are the ones that matter and the ones
that are already named as shared conventions, so they are both the most valuable and the most
stable. Growing that into a full parameter-driven scheme is a natural second step; starting there
risks spending the effort on internal dimensions nobody reads.

**Decision**

**None of the three as posed.** The alternatives framed this as a choice
between dimensioning *interfaces* and dimensioning *parameters*. That framing is wrong twice
over.

**First: a dimension is an expression over parameters, not a parameter.** Some are a
parameter directly — `corner_radius`, `bolt_offset`. Many are *combinations*: the bulkhead's
flange inner edge sits at `corner_radius − panel_thickness − panel_tolerance`, its outer
flange face a further `flange_thickness` in. Neither is a parameter anyone set; both are
what a machinist or inspector needs.

The dimension scheme is therefore a set of **named expressions**, each bound to two
topological references. Alternative 1's "generate from the `Parameters` object" was too
literal — the object supplies the *inputs*, not the dimensions.

**Second: interfaces are a floor, not the scope.** The physical interface must be documented
with dimensioning — that part of alternative 3 stands — but the drawing must also be
**complete**, and complete and **readable** pull against one another. That tension is the
real design problem and neither side is negotiable.

**Rationale**

**A useful consequence:** the design documents already contain many of these expressions,
because documenting the geometry required deriving them.
`corner_radius − panel_thickness − panel_tolerance` appears in
[bulkhead.md](../design/bulkhead.md); the buttress profile vertices in
[cowl.md §4.1](../design/cowl.md) are expressions of exactly this kind. The scheme starts
from the design authority rather than blank.

**Completeness has a testable definition** and should be stated as one: every dimension
needed to manufacture and inspect the part is present, and none is redundant.
Over-dimensioning — the same distance implied twice through different chains — is a genuine
defect rather than mere clutter, because the two chains can disagree once tolerances apply.

**The sweep makes readability easier, not harder.** 576 variants share one *scheme* and
differ only in *values*. That is exactly what classical drafting solves with a **family
drawing**: lettered callouts (A, B, C …) on the views and a table of values per variant. One
readable sheet replaces 576 crowded ones, completeness is checked once against the scheme
rather than per part, and a new variant adds a table row rather than a drawing.

That form also inverts the earlier worry about which dimensions to include: with values in a
table rather than on the view, an extra dimension costs a column instead of a crowded leader
line — so **completeness becomes affordable in a way it is not on a one-off drawing.**

**Caveats**

**Still to settle**, and belonging to the drawing scheme's own design work:

1. Which expressions constitute the interface set — the floor, and something
   `overview.md`'s interface-conventions section should own once it exists.
2. What "complete" means for this family: fully defining every part, or fully defining
   every mating and inspected feature.
3. Whether internal structure — webs, fillets, chamfers — is dimensioned at all, or shown
   as reference geometry governed by the model.
4. How topological references survive a parameter change. This is the same edge-naming
   stability question IP-FC-5's two prototypes will answer, so it need not be solved twice.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-ARCH-8 — Can printed parts be analyzed as non-uniform material? — WITHDRAWN 2026-08-07

**Problem**

Required by UC-8 tier 4. An FDM part is not the isotropic solid an FEM solver assumes by default:
it is stiff along the deposited beads and weak across the layer interface, and its properties
depend on toolpath and orientation rather than on shape alone.

**Alternatives**

1. **Stop at tier 3 — orthotropic per part, from recorded print orientation.** Benefit: reachable
   with the stack already in use. Drawback: treats each part as a uniform orthotropic continuum, so it
   cannot see infill pattern, perimeter count, or a weak seam.
2. **Adopt a permissively-licensed additive-manufacturing analysis tool, if one exists.** Benefit:
   the stated ideal — properties that follow the actual deposition. Drawback: unknown whether such a
   tool exists at usable maturity.
3. **Calibrate tier 3 against test articles** rather than seeking a finer model. Benefit: a coupon
   test gives real orthotropic constants for *this* printer, material and profile, which is more
   trustworthy than a finer model fed generic data. Drawback: physical test work.

**Recommendation**

**1, then 3, and treat 2 as a survey to run before committing to either.** The largest single error
in analyzing a printed part is assuming isotropy, and tier 3 removes it. Going from measured
orthotropic constants to bead-level modeling is a much smaller refinement than the one before it,
and it is not obviously worth a heavy dependency — but that judgment should follow the survey
rather than precede it.

**Why withdrawn**

**Miscategorized, in the same way as [OQ-ARCH-3](#open-questions).** The question was
"does a permissively-licensed tool exist for bead-level FDM analysis" — and I said in the
original text that it "should be answered by looking". That is the admission that it is a
**work item**: an observation, not a decision between alternatives.

**The decision that *would* have been an open question is a different one:** whether to
stop at tier 3 or pursue tier 4 at the cost of a heavy dependency. That question cannot be
posed usefully until the survey reports, because its alternatives depend on what the survey
finds. If IP-FC-6 turns up a viable tool, raise it then.

**Two of the nine questions in this document were work items** — this and OQ-ARCH-3. Both
had the same shape: *"we do not know the value of X"*, where X is discoverable by looking.
The test that separates them is whether resolution requires a **judgment** or an
**observation**. Recorded here because it is a cheap mistake to repeat.

**Where it is recorded**

It is [IP-FC-6](../implementation/freecad_migration.md), already an unblocked survey task.

The substance that was worth keeping is not the question but the **ladder it sat at the top
of**, and that is recorded in [§UC-8 is a ladder](#uc-8-is-a-ladder-not-a-single-capability):

- Tier 3 — orthotropic per part — is reachable with the stack already in use. CalculiX
  supports orthotropic elasticity, FreeCAD invokes it as a separate process, and the layer
  axis per part is now recorded (IP-FC-3).
- Tier 4 — bead-level or toolpath-resolved — depends on tooling whose existence is unknown.

### OQ-ARCH-9 — Is OpenVSP's license compatible, and in which usage pattern? — RESOLVED 2026-08-07

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**It is compatible, and the usage pattern does not matter.** NOSA's obligations key on
*distribution*, not on linkage:

| Clause | Says | Effect here |
| --- | --- | --- |
| §3.A | Obligations attach to "Distribution or Redistribution of the Subject Software" | We use OpenVSP; we do not ship it. **§3 does not bite.** |
| §3.I | A Recipient may combine Subject Software with software not governed by the Agreement and distribute the result as a single product, provided the OpenVSP portions remain under NOSA | Component-level, **not viral**. Our code keeps its own license even if OpenVSP were bundled. |
| §1.F | "the act of including Subject Software as part of a Larger Work does not in and of itself constitute a Modification" | Using it does not make us a Contributor with §3.C change-log duties. |
| §3.F | Registration "is requested" | A courtesy, not a condition. |

**Rationale**

**Read from the installed copy:** `C:\Program Files\OpenVSP-3.50.5-win64\LICENSE` —
**NASA Open Source Agreement version 1.3** (3.47.0 is also installed, same terms).

**So the distinction I drew between driving it as a process and importing its Python API
was wrong.** That distinction is the GPL/LGPL mental model, where linkage is what triggers
copyleft. NOSA has no such trigger — both patterns are equally fine, and the choice should
be made on engineering grounds alone. Importing the Python API is the better option for
UC-9's parametric generation, and there is no license reason to avoid it.

**Caveats**

Two notes worth carrying forward:

- **§4.B is the clause that actually deserves thought**, and it is a liability term rather
  than a copyleft one: the Recipient waives all claims against the US Government and
  agrees to indemnify it for damages "from products based on, or resulting from,
  Recipient's use of the Subject Software", with the sole remedy being termination of the
  agreement. That is the commonly-cited objection to NOSA. It bears on shipping an
  *aircraft* designed with these tools, not on the code, and it is not a code-licensing
  question at all.
- **The Python tree is mixed-license, and OpenVSP states the split explicitly.**
  `python/openvsp/openvsp/LICENSE` opens: *"The base openvsp vsp api files (`_vsp.so`,
  `_vsp.pyd`, `vsp.py`) are distributed under the NOSA license listed below."* Everything
  else in `python/` — `utilities.py`, `parasite_drag.py`, `degen_geom_parse.py`,
  `surface_patches.py`, `facade.py`, and the sibling packages `AvlPy`, `CHARM`,
  `degen_geom`, `utilities` — is **MIT, Copyright 2018–2020 Uber Technologies**, and
  `python/openvsp/setup.py` declares `license='MIT', author='Uber Technologies'`.

  So the file you `import` for the API itself (`vsp.py`, wrapping the 30 MB `_vsp.pyd`) is
  **NOSA** — which is why the import-versus-subprocess question genuinely was a NOSA
  question, and why the answer above settles it. The higher-level helpers layered on top
  are MIT and unconditionally fine.

- **VSPAERO ships inside the Python package.** `vspaero.exe`, `vspaero_opt.exe`,
  `vsploads.exe` and `vspviewer.exe` sit in `python/openvsp/openvsp/`, so UC-9's aero half
  needs no separate install — and those are executables invoked as processes, the least
  encumbered pattern of all.

**Where it is recorded**

**The project's license table should gain a NOSA row**, since it now has a real dependency
under a license the table does not mention. Suggested wording: *acceptable as a separate
tool or an imported module; obligations attach only on redistribution; note the §4.B
indemnity.*

### OQ-ARCH-10 — What replaces the absolute `eps` when the part gets big? — WITHDRAWN 2026-08-09

**Problem**

`geometry_eps()` is `0.01` mm, a constant of the OpenSCAD source, carried into the port
verbatim. Two jobs rest on it: making cuts overshoot the material they pass through, and
making the octant overlap its own mirror so the tiling fuse has something to work with.
`bulkhead_full`'s own docstring records the second — *"`octant_mask` is shifted by `eps`, so
adjacent octants overlap by a sliver and the union reclaims it"*.

That works in OpenSCAD, whose CGAL kernel is exact. It does not work in OCCT, whose booleans
work to a tolerance that scales with the shape. At U=2.5 the bulkhead is 250 mm across and
the sliver is 4 × 10⁻⁵ of it:

| U | Octant | Mirror | **Their fuse** |
| --- | --- | --- | --- |
| ≤ 2.0 | valid | valid | valid |
| ≥ 2.5 | valid | valid | **invalid** |

Only the fuse fails, and it fails for every panel — so it is a threshold in U and nothing
else. Raising `eps` at U=2.5 makes it valid again at 0.05 and every value above. The corner
is unaffected at every U up to 4.0, because the octant-and-mirror tiling is `bulkhead_full`'s
construction alone.

**`eps` is not free, which is what makes this a decision rather than a constant to raise.**
It changes the finished volume, because it is not purely internal — it also sets how far
cuts overshoot:

| U=2.0, `eps` | 0.01 | 0.05 | 0.1 | 0.25 | 0.5 |
| --- | --- | --- | --- | --- | --- |
| Volume mm³ | 39413.1119 | 39416.2807 | 39420.1978 | 39431.6900 | 39450.1504 |

**Alternatives**

1. **Scale `eps` with U.** One line, and it matches what the value is *for* — a sliver that has to
   stay resolvable relative to the part. Drawback: the port stops agreeing with `geometry_eps()`, so
   FreeCAD and OpenSCAD produce different volumes at every U ≠ 1, by roughly 0.01% at the sizes
   measured.
2. **Give the boolean a fuzzy tolerance instead of moving geometry.** Tells OCCT to treat the faces
   as coincident, leaving the model dimensionally identical to OpenSCAD's. Drawback:
   `Part::Cut`/`Part::Fuse` document objects expose no fuzzy value — `Shape.fuse(other, tolerance)`
   does, but that returns a computed shape, not a feature, so the tiling would stop being a live
   parametric tree.
3. **Do not create the coincident seam.** Build the full section directly rather than an octant
   plus seven mirrors, so no boolean is ever asked about two faces on the same plane. Drawback:
   discards the construction the port is transcribing, and with it the check that makes the tiling
   verifiable — the eps overlap is why the full part is *not* eight times the octant, which is what
   proves the mirrors are about the right planes.

**Recommendation**

None was recorded with the question.

**Why withdrawn**

**Miscategorized, in the same way as [OQ-ARCH-3](#open-questions) and
[OQ-ARCH-8](#open-questions), and for a more interesting reason than either.** Those two were
*"we do not know the value of X"*. This one was *"we know X must exist, so how big should it
be"* — and the premise was false. The overlap does not need to exist.

The question as posed asked what should *replace* the 0.01 mm sliver, taking for granted that
a union of two solids meeting on a shared plane needs help. That is true of OpenSCAD, which
is why the overlap was added. It is not true of OCCT, and one measurement settles it:

| Fuse of a solid with its own mirror about the touching plane | 10 mm | 100 mm | 250 mm | 400 mm |
| --- | --- | --- | --- | --- |
| No overlap at all | valid, exact | valid, exact | valid, exact | valid, exact |

So the answer is not a scaled `eps`, a fuzzy tolerance, or a redesigned tiling — the three
alternatives this section originally weighed. It is `mask_eps = 0`. Every U from 0.5 to 4.0
tiles into one valid solid, the part is dimensionally unchanged (the sliver was being
reclaimed, so the full volume is identical to seven figures either way), OpenSCAD parity is
preserved at +0.00023%, and the `8 × octant` check gets stronger rather than weaker. Recorded
in [IP-FC-49](../implementation/freecad_migration.md).

**The generalizable mistake.** The earlier two work items failed the judgment-versus-
observation test outright. This one *looked* like a judgment because it presented as a
trade-off with three costed alternatives, and every one of those alternatives was real —
they were just all answers to the wrong question. A constant inherited from a port is a claim
about the *source* toolchain, and it needs re-measuring against the target before its size is
debated. The question that should have been asked first is not "how big" but "at all".

**Three of the ten questions in this document were not questions.** The test that separates
them still holds; what this adds is that it has to be applied to the premise as well as to
the question.

**None of the three was needed.** Each trades against something recorded as intent —
OpenSCAD parity, the live parametric tree, fidelity to the construction being ported — and
all three are answers to a question whose premise did not hold. Alternative 3's stated
drawback is the one to reread: it says the eps overlap *is* what proves the mirrors are about
the right planes. That was the assumption doing the damage. Removing the overlap makes the
full part exactly eight times the octant, which proves the same thing more directly.

**Where it is recorded**

[IP-FC-49](../implementation/freecad_migration.md), which sets `mask_eps = 0`.

---

### OQ-ARCH-11 — Should geometric relationships be expressed as constraints, or stay solved into coordinates? — RESOLVED 2026-08-15

**Problem**

A part in this port is a CSG tree of primitives whose positions and sizes are bound by
expression to a spreadsheet. One built frame bulkhead is 158 objects:

**No geometric constraint is expressed anywhere in the port.** The complete constraint
vocabulary across every module is `Coincident`, `Horizontal`, `Vertical`, `PointOnObject`,
`DistanceX` and `DistanceY` — all of them on that single sketch. There is no `Tangent`, no
`Equal`, no `Symmetric`, no `Perpendicular`, no `Parallel`, no `Angle`, and no `Radius`
constraint in the project. Relationships that a CAD model would normally *state* are instead
*solved* in the spreadsheet and stored as coordinates.

**The cost is that FreeCAD does not know what the geometry means.** The document records
where every face is and never why. Concretely:

**Alternatives**

1. **Keep coordinates everywhere.** Status quo. Benefit: fastest to build (~1.3 s/part), trivially
   diffable, and it is what made the port verifiable — every part could be compared numerically
   against the OpenSCAD original because both are pure functions of parameters. Drawback: every point
   above.
2. **Express relationships as constraints only where a relationship exists.** Keep CSG for bulk
   material. Benefit: the solver reports what the arithmetic clamps. Drawback: sketches are slower to
   solve, and a solver can pick the wrong branch of a relationship that has two solutions — the other
   intersection of a line and a circle — which is a real risk and a detectable one.
3. **Keep coordinates, add assertions.** Compute as now, but check the relationship the arithmetic
   is supposed to satisfy — assert tangency to a tolerance, assert discriminants are positive by a
   margin, assert no two construction planes are closer than some distance. Benefit: catches every
   failure mode listed above at build time, costs no solver time, changes no geometry, and is
   verifiable as a no-op. Drawback: does nothing for the downstream topology problem — drawings and
   assemblies still have nothing to bind to — and the assertions restate the intent in a third place
   rather than recording it once.
4. **Move the whole port to `PartDesign::` with sketch-driven features.** Revisits OQ-ARCH-1, which
   chose `Part::` on the evidence of IP-FC-5. Benefit: the fullest expression of intent, and the
   native path for drawings and assemblies — **this is what a FreeCAD model of this part would look
   like if it had been authored in FreeCAD rather than translated into it.**. Drawback: a rewrite of
   every ported module, and PartDesign's single-solid-per-body rule fits the octant-and-mirror
   construction badly — that constraint needs a real answer, not a workaround.

**Recommendation**

Alternative 3 now, alternative 2 only where IP-FC-21 and IP-FC-19 force it, and not
alternative 4. That rested on constraints costing the numeric verification chain, a premise
found false before the decision.

**Decision**

**Direction — decided 2026-08-15: stage toward Alternative 4, starting with Alternative 2**

**Stage 1 — express the relationships (Alternative 2), OpenSCAD reference intact.**
Keep CSG for bulk material. Convert the features whose position is *derived* from another
feature — the five fillets and chamfers in `fillets.py` first, since that is where IP-FC-58
came from — to fully constrained sketches carrying the real relationship. Each conversion is
verified with the existing comparison, which continues to work unchanged. Each also forces the
intent question for that feature to be answered and written down, which is the part that has
no shortcut: OQ-DES-B14 is that question for the bolt-flange fillet and nothing equivalent is
recorded for the others. Exit criterion: every derived feature states its relationship, and
the whole corpus still agrees with OpenSCAD.

**Stage 2 — bind the downstream work to it.** With features carrying stable, meaningful
references, IP-FC-21's family drawings and IP-FC-19's assembly joints attach to geometry
rather than to positions in a 158-node boolean history. These are the features that make the
constraint work pay, and they should pull stage 1 forward for whatever they need first rather
than waiting for it to complete.

**Stage 3 — Alternative 4, gated on OQ-ARCH-4 firing.** When IP-FC-12 completes the cowls and
IP-FC-13 closes whole-corpus equivalence, OpenSCAD retires and a frozen FreeCAD corpus becomes
the reference — `compare_backends` compares meshes, so it retargets to that corpus with no
change to what it does. At that point PartDesign conversion is verifiable body by body against
frozen geometry, which is the safe way to do it, and stage 1 will already have produced the
constrained sketches PartDesign features need. The open item to resolve before stage 3 is the
single-solid-per-body rule against the octant-and-mirror construction — that is a real
architectural question and it should be raised on its own once stage 1 is under way.

**Rationale**

**Alternative 4 is the target state, not a rejected option.** It is the true native FreeCAD
implementation, and the intent is to get there rather than to settle permanently for a
translated CSG tree. What follows is the route, and the first step is Alternative 2 —
relationships expressed as constraints FreeCAD can act on, not merely computed and stored.

Two facts make the staging principled rather than arbitrary:

- **Constraints do not cost the OpenSCAD verification.** `compare_backends` measures the built
  solid's volume and bounding box. Nothing in it requires geometry to be a closed-form
  function of the parameters, so a constrained feature is checked exactly as a computed one
  is. The first draft of this question claimed otherwise and was wrong; that error was the
  main reason it recommended deferring.
- **The OpenSCAD reference already has a planned retirement.** OQ-ARCH-4 decided on 2026-08-07
  to retire it once IP-FC-13 demonstrates equivalence across the parameter range, at which
  point FreeCAD becomes the definition of correctness. So the strongest objection to
  Alternative 4 — that a rewrite discards the verification chain — expires on a date the
  architecture has already chosen, rather than standing forever.

**Superseded recommendation, kept because it was wrong in an instructive way.** The first
draft of this question recommended *Alternative 3 now, Alternative 2 only where IP-FC-21 and
IP-FC-19 force it, and not Alternative 4*, on the reasoning that constraints would cost the
numeric verification chain and that the chain is the only reason the port is trustworthy. **The
premise was false**: `compare_backends` compares built meshes, not coordinates, so constraints
cost it nothing. The conclusion inherited the error — it deferred the architecturally correct
move to protect something that was never at risk, and it treated as permanent an objection that
OQ-ARCH-4 had already scheduled to expire. Worth rereading whenever "we cannot do that, it
would break verification" is offered as an argument: check what the verification actually
measures first.

**Caveats**

**What is still genuinely open**, and should not be read as settled by the above: whether
stage 3 converts the whole corpus or only the parts that benefit; how a solver branch
ambiguity is guarded against in stage 1 (a constraint with two solutions can converge on the
wrong one, which the mesh comparison detects but does not prevent); and whether Alternative 3's
assertions are still worth adding as an interim measure for features not yet converted. The
first stage-1 conversion should be treated as answering those empirically.

**Where it is recorded**

No separate record; this subsection holds the decision.

---

### OQ-ARCH-12 — What carries the interface verification tier above 100 mm? — RESOLVED 2026-08-16

**Problem**

**The setup, in full.** The port is verified by rendering the same variant with both geometry
engines and comparing the two solids. `compare_backends.py` applies two independent tolerances per
part: a **volume** tolerance, relative, 6e-5 for kinds that reproduce exactly and 1e-4 for kinds
carrying fillets; and a **bounding-box** tolerance, `BBOX_TOL`, **absolute at 5e-4 mm** (0.5 µm).
**The problem is that the reference cannot express 5e-4 mm at the sizes involved.** OpenSCAD emits
an **ASCII STL**, which writes each coordinate at **six significant figures**. That is a
quantization whose absolute size grows with the coordinate:

**Alternatives**

1. **Export the OpenSCAD reference as binary STL.** OpenSCAD emits binary STL with `--export-format
   binstl`. Benefit: removes the limit rather than describing it, at every swept size. Drawback:
   changes the authority's output format, so every stored reference mesh is invalidated and
   `--reference` trees must be re-rendered.
2. **Give `BBOX_TOL` a relative component sized to the reference's precision.** Replace the
   absolute 5e-4 mm with something like `max(5e-4, k · |coordinate|)`, where `k` is set from the
   six-significant-figure quantum. Benefit: keeps the strict absolute limit on the small parts, where
   it bites hardest and where interfaces are tightest. Drawback: explicitly weakens the interface tier
   on the largest parts — at 120 mm the tolerance would have to reach about 1e-3 mm, twice its current
   value, to cover the quantum, and a real 1e-3 mm face displacement there would then pass.
3. **Compare each extent against its derived design value instead of mesh against mesh.** Express
   the expected bounding box as a function of the parameters — for the frame bulkhead, `unit_width / 2
   − (panel_thickness + panel_tolerance)` and its counterparts — and check each mesh against that
   rather than against the other mesh. Benefit: the only option that inherits neither mesh's
   precision, so it is exact for both engines at every size. Drawback: by far the most work, and the
   work is per kind — each part's extents must be derived and kept correct as geometry changes, which
   is a second implementation of the geometry that can itself be wrong.
4. **Accept the limit and let it expire with the OpenSCAD reference.** Record the limit, leave the
   check as it is, and let it lapse when OQ-ARCH-4 fires and the OpenSCAD implementation is retired
   after IP-FC-13 — at which point there is no reference mesh and no cross-kernel bounding-box
   comparison at all. Benefit: costs nothing. Drawback: IP-FC-13 is the item this check exists to
   *serve*, so the weakened tier is in force for exactly the period it matters most — every remaining
   verdict on the largest parts is taken with a check that cannot resolve its own tolerance.

**Recommendation**

**Alternative 1, binary STL for the reference, with Alternative 4's reasoning as the reason not to
do more than that.**

**Decision**

**Resolution.** **Alternative 2** for the mechanism — `BBOX_TOL` becomes `5e-4 mm × U`, floored
at its historical value for `U` < 1 — together with **Alternative 4** for the disposition: the
underlying limit is accepted and allowed to lapse when OQ-ARCH-4 retires the OpenSCAD reference
after IP-FC-13. **Alternative 1 was explicitly declined**: the reference is *not* to be
re-rendered as binary STL, even though the measurement showed it would drive the difference to
exactly zero, because it invalidates every stored reference tree to improve a check that already
has a scheduled end. Alternative 3 was not taken up.

Implemented the same day in `compare_backends.py` as `bbox_tol(u)`, with `u_of(name)` reading
the size off the part filename the way `kind_of` already reads the kind — the comparison is
handed nothing but names and two rendered trees. A name whose `U` cannot be read raises rather
than defaulting, since assuming `U` = 1 would apply a threshold too tight for a large part and
report a failure that is not real.

**Extended 2026-08-18 to the FreeCAD-side checks, which had the same defect and had not been
covered by this decision.** The rule here is about *any* tolerance on a length, not only the one
in `compare_backends`: a part's coordinates are proportional to `U`, so a fixed millimeter figure
means something four times stricter at `U` = 4 than at `U` = 1. Three had been left absolute —
`check_tangency.TOL` and `SWEEP_TOL`, which measure how far a solved fillet center is from where
its tangencies put it, and the branch guard inside `fillets._fillet_tangency_sketch()`. All three
now scale linearly and are floored at `U` = 1, as `bbox_tol()` is, and `check_tangency.u_of()`
refuses a seed carrying no `U` for the reason `compare_backends.u_of()` does. `fillets.py` reads
the size as `unit_width / 100` because the octant's sheet carries only the rows it builds from and
`U` is not among them. The same pass made `check_unread_rows` scale its bounding-box tolerance and
made its *volume* tolerance relative to the part's own volume — which is this rule as `U`³, the
form that reads correctly for a volume, a threshold linear in `U` being wrong for a cubic
quantity. That one was not cosmetic: the absolute figure it replaced sat below the solid kernel's
own reproducibility and made every bulkhead run refuse, which IP-FC-56 records in full.

**Rationale**

**`BBOX_TOL` is a numerical agreement threshold, not a manufacturing tolerance, and reading it
as the latter leads to wrong conclusions.** It is worth being explicit, because the mistake is
easy: 5e-4 mm is **200 times tighter than a printed bolt clearance**, which is on the order of
0.1 mm, and **400 times finer than the 0.2 mm layer height**. No joint on this airframe is toleranced
anywhere near 5e-4 mm and none could be — the process cannot hold it. What OQ-DES-B9 actually
says is that parts built before and after the port are interchangeable *at every interface*,
"since no interface dimension is set by a fillet": fillets are the only thing the port changes,
so the **expected difference at an interface is exactly zero**. `BBOX_TOL` is therefore a noise
floor around that zero — set as low as the two meshes allow, to catch a modeling divergence
whose signature happens to be small — and not a statement about what a joint may be out by.

**That reframing sets the real severity, which is lower than a bounding-box failure suggests.**
The worst discrepancy this question concerns is the 1e-3 mm ASCII quantum, which is 100 times
under a bolt clearance and 200 times under one printed layer. **Nothing unfittable or unprintable
is hiding here.** What is at stake is evidence, not airworthiness: the check exists to notice
that a face moved at all, because on a part whose interfaces should reproduce exactly, a
sub-micron displacement can be the visible tip of a modeling difference that matters elsewhere.
Losing resolution costs detection, not fit.

**Caveats**

**Caveats attached to the choice, each of which is a thing this deliberately gives up.**

- **The interface tier is now size-dependent**, which is the drawback recorded under
  Alternative 2 and is accepted, not solved: at large `U` the threshold is a fraction of the
  part rather than a fixed distance, which is closer to what the volume tier already measures.
- **The relative component is set from the reference's file format, not from any design
  requirement.** `5e-4 × U` was chosen because it clears the six-significant-figure quantum at
  every swept size — 5.0× headroom at `U` ≤ 1, 10× at `U` = 2.0, and a thinnest 1.2× at
  `U` = 2.5, immediately after the quantum's decade step. It carries no other meaning.
- **The change can only loosen, never tighten**, which is why no corpus re-run was required to
  adopt it safely: with the floor at `U` = 1 the new threshold is greater than or equal to the
  old one at every swept size, so no part that passed before can fail now. The converse is the
  cost — parts whose bounding boxes differ by between 5e-4 mm and `5e-4 × U` will now pass
  silently. From the last full run only IP-FC-71's two bulkheads were anywhere near the old
  threshold, and both are explained.
- **Nothing physical is at stake in either direction**, which is what makes accepting the limit
  reasonable: the worst discrepancy involved is 1e-3 mm, 100× under a printed bolt clearance and
  200× under one layer.

**Where it is recorded**

`bbox_tol(u)` in `compare_backends.py`, named in the decision.

---

### OQ-ARCH-13 — Should the flange chamfer become a real chamfer feature? — RESOLVED 2026-08-16

**Problem**

**What it is for, stated 2026-08-16:** it runs the full interior perimeter of the flange and
continues around the bolt or anchor, and its job is **strain relief** at that interior corner
between the flange and the web. That is a structural purpose, not a cosmetic break of a sharp edge,
and it is not recoverable from the code — the geometry says where the material is and nothing says
why. **That construction is not a design decision — it is a workaround for OpenSCAD** (stated
2026-08-16). OpenSCAD has no way to point at an edge and chamfer it, the way a CAD package does, so
a chamfer has to be built as explicit geometry, in as many pieces as the corner has runs.

**Alternatives**

1. **Leave the construction as it is, and write down why.** Record that this feature's position
   needs no solving and that its build is an OpenSCAD workaround, and leave it alone. Benefit: no
   work, and no risk to a part that is currently correct. Drawback: keeps a hand-built stand-in for an
   operation FreeCAD can perform directly, and keeps nine spreadsheet rows that must stay mutually
   consistent to produce one 45 degree face.
2. **Draw its outline as a sketch.** Replace the box-minus-rotated-box with a five-corner sketch of
   the profile, dimensioned against the same spreadsheet rows and extruded to the same lengths.
   Benefit: the profile becomes a shape a reader can see rather than the residue of a subtraction.
   Drawback: states nothing that was not already stated, and it is still a hand-built shape standing
   in for an operation.
3. **Use a real chamfer feature.** Build the flange with a sharp internal corner, then apply
   FreeCAD's chamfer operation to that edge, sized by the one parameter that means "how much relief".
   Benefit: the only option where the model says what the feature is and does what it is for.
   Drawback: it has to identify an edge of a shape produced by a boolean, and those names are not
   stable across a rebuild — the same instability already blocking that later work.
4. **Decide it later.** Leave it alone and revisit when the parts move to FreeCAD's `PartDesign`
   workbench, where the choice comes up anyway. Benefit: avoids doing the work twice. Drawback: the
   question stays open until then, and that move is itself blocked behind a whole-corpus comparison.

**Recommendation**

**Alternative 3 — a real chamfer feature — is the right end state, and alternative 1 is what to do
until it can be done safely.** So: leave the construction alone for now, write next to it in
`fillets.py` that it is an OpenSCAD workaround rather than a design, and do alternative 3 as part
of the work that makes edge references stable.

**Decision**

**Resolution.** **Alternative 1 now, alternative 3 later**, as recommended. The two-prism
construction stays for the present and `fillets.py` records beside it that the shape is a
workaround for OpenSCAD rather than a design, so the next reader does not mistake it for
intent the way the first draft of this question did. Converting it to a real chamfer
feature is scheduled as **IP-FC-78**, to be done with the move to `PartDesign` (IP-FC-75),
which is where edge references become stable enough to name one and where a chamfer
operation is the natural way to express the feature.

**Rationale**

**That construction is not a design decision — it is a workaround for OpenSCAD** (stated
2026-08-16). OpenSCAD has no way to point at an edge and chamfer it, the way a CAD package does,
so a chamfer has to be built as explicit geometry, in as many pieces as the corner has runs. The
FreeCAD port then transcribed that workaround faithfully, which was the right thing to do while
OpenSCAD was the authority.

**That reframes the question.** Two different things were lost getting these features into the
model, with different causes and different fixes:

| what was lost | how | which features |
| --- | --- | --- |
| the *reason* a position is what it is | a tangency solved by hand, the answer stored as coordinates | the four rounded corners |
| the *operation* the feature is | a tool that cannot chamfer an edge, so the shape is built by hand | the chamfer |

The work in progress addresses the first. The chamfer suffers the second. Both amount to "the
model no longer says what was meant", which is why grouping all five together looked reasonable —
but the fix for one is not the fix for the other, and only the chamfer's fix is blocked on
something outside itself.

**Caveats**

**Caveats carried by the choice.** The chamfer keeps its nine spreadsheet rows and its
rotated construction frame in the meantime, so a change to the flange outline still has to
be carried into those rows by hand and nothing will report it if it is not. The conversion
is also the one piece of this work that can move the flown part, so when IP-FC-78 is done
it needs a whole-corpus comparison rather than the bit-identical check the rounded corners
get, and the behavior where two runs meet at a corner has to be measured rather than
assumed. **The question and its alternatives are kept below**, in this document's usual
practice: the reasoning about why the construction is not evidence of intent is the part
worth having when IP-FC-78 comes up.

**What holds it back is real and unchanged**: it needs to name an edge of a shape produced by a
boolean, those names are not stable across a rebuild, it is the only option here that can move
the flown part, and the behavior where two runs meet has to be measured rather than assumed. None
of that argues for never doing it. It argues for doing it with the work that solves edge naming,
and not before.

**Where it is recorded**

[The bulkhead flange's chamfer and rounded corners](#the-bulkhead-flanges-chamfer-and-rounded-corners), above, holds the description and the measurements.

---

### OQ-ARCH-14 — Do the last two fillets need converting, by the test just adopted? — RESOLVED 2026-08-17

**Problem**

OQ-ARCH-13 asked whether the flange chamfer belonged in the work that replaces hand-worked-out
positions with stated geometric requirements. It was decided that it does not, on this test: That
test was applied to the chamfer and it excluded it. It has not been applied to the four rounded
corners, because when it was written they were all assumed to be on the other side of it.

**Alternatives**

1. **Convert both, finishing the list of four.** Benefit: all four rounded corners state their
   relationship. Drawback: the outer corner fillet has nothing to gain — no discriminant, no branch,
   no configuration that can fail — so this spends the expensive part, the verification, on a feature
   the adopted test already excludes.
2. **Convert neither, and close the item at two of four.** Benefit: consistent with the decision
   made about the chamfer. Drawback: leaves a clamp that silently produces a meaningless body in 27 of
   148 variants — the same class of defect this work exists to remove, left in place because it is
   small.
3. **Convert the greeble-to-web fillet only, and have it refuse where the junction does not
   exist.** Replace `max(flange_inner_x. Benefit: removes a clamp that returns a plausible wrong
   answer, which is the defect the whole item is about. Drawback: three of four converted is a harder
   rule to state than all or none.
4. **Convert neither, and raise the clamp as a design question instead.** Close this item at two of
   four, and ask separately, in the bulkhead design document, what the greeble-to-web fillet should do
   when there is no greeble end to fillet. Benefit: puts the question where it belongs if the answer
   is a change to the part rather than to how the part is expressed. Drawback: opens a second question
   rather than closing one, and the answer feeds straight back into this one.

**Recommendation**

The recommendation moved three times, and the reason each time was evidence rather than argument.
It first read *convert the greeble-to-web fillet only*, on the strength of its conditional
reference.

**Decision**

**Alternative 1, with an addition that changes what the work is.** All four rounded corners are
converted. Rather than four sketches whose inactive elements are overlaid on variants that do
not use them, the four tangencies live in **one cohesive sketch, which carries only the fillets
active for the parameter set being built**.

That addition is what makes converting all four coherent rather than a list being finished. The
question spent three recommendations arguing whether each feature individually earned a
conversion — and the answer that settles it is not about any one of them. It is that "which
fillets exist here" is itself a property of the variant, currently expressed nowhere: the
greeble-to-web fillet's `max(...)` clamp is that question answered badly, by relocating a body
instead of omitting it. One sketch that contains what is active states it once, in the place a
reader would look.

**What this commits to, stated plainly because it looked like it changed the flown part.**
Omitting an inactive fillet means the 27 variants where the greeble-to-web clamp fires lose that
body. This section originally recorded that cost as *at most 0.042 mm³ per variant, a real
difference from the OpenSCAD reference that `compare_backends` would report*, and accepted it.
**Implementing it measured the figure properly and it is zero** — every one of the 27, to below
1e-6 mm³, on 2026-08-17 (`fillet_scope_analysis/sweep_clamped_gtw.py`).

The 0.042 mm³ was measured at the wrong stage, and the mistake is worth keeping because it is
easy to repeat. A fillet is a *positive*, fused into the flange **before** the bolt hole, the
corner socket and the octant mask are cut. 0.042 mm³ was this fillet's net share of the
**positive** — material no other positive supplied. But the clamp parks the body on the bolt
centerline, *inside the bolt hole*, so the hole cut then removes all of it. The material was
never in the finished part to lose. Measuring by fusing the body into the finished octant
instead makes the opposite error and reads 1.374 mm³, because at that stage the fuse fills the
hole back in. The only measurement that answers the question is building the octant both ways.

So the decision keeps its meaning and loses its cost: the port still agrees with OpenSCAD
everywhere, and the omission removes a body that had no effect on any part that was ever built.

**Rationale**

**What decides "active" must not be the clamp wearing a different hat.** Deciding activity from
the same `max` comparison would move the defect rather than remove it. The predicate is a stated
geometric condition and the sketch refusing to solve stays a *check* that the predicate was
right, never the mechanism that produces it — the same branch-guard discipline IP-FC-76
established, applied to existence instead of position.

Implementation settled what that condition is, and it is **not** "whether the web emerges from
the corner block", which is what this section first guessed. `greeble_web.py` builds the web as
a 45° strip along the segment from the corner at the origin to the bolt center, and it stops
there. The flange's inner face is the plane `x = flange_inner_x`. The corner the fillet rounds
is where the two meet, so it exists exactly while that plane falls inside the segment's span —
**the flange face is inboard of the bolt center**. That is the same inequality the `max` tested,
and the honest description says so; what differs is what is done with it. The `max` used it to
pick a different face to measure from, putting the fillet somewhere it is tangent to nothing.
The predicate uses it to decide whether the corner is there.

**One more thing implementation found, which the question never thought to ask.** This section
argued at length about *which* of the four corners a variant has. It did not ask how often the
swept corpus actually visits the configurations where that answer changes, and the answer is:
almost never. Three switches decide what the sketch and the bodies look like —

| switch | what it decides | how close the corpus gets |
| --- | --- | --- |
| `flange_inner_x` vs `bolt_c` | greeble-to-web corner exists; bolt-flange profile is a quad or a triangle | **crosses it**, 27 of 148 variants, and comes within 0.05 mm |
| `bolt_boss_r` vs `flange_thickness / 2` | web-to-bolt fillet is placeable | never within a factor of **4.33** |
| bolt-flange reach vs its offset | bolt-flange fillet is placeable | within 0.45 mm, never crosses |

— so two of the three refusal paths were only ever reached by one synthetic edit, made from
whichever seed a check happened to be handed. Walking them deliberately, with deliberately thin
bolt bosses against thick greeble webs, found a band where the web-to-bolt tangency is
satisfiable and the body still cannot be built, failing several features downstream with a
message naming nothing. IP-FC-73 has the detail and the fix. The general lesson is worth
stating here rather than there: **a swept corpus is not a test suite**, and "every variant we
build works" says nothing about the configurations the sweep does not visit.

The one argument in them that survives is against converting the outer corner fillet on its own
merits: its position is two perpendicular faces each minus a radius, with no discriminant, no
branch and no configuration that can fail, so a `Tangent` constraint states something already
obvious and one of the four permanent checks — that an impossible setup is refused — has nothing
to assert for it. It is converted anyway, because a single sketch that holds three of the four
and omits the fourth would need a reason a reader could not find in the geometry.

**Caveats**

- **A single sketch fails as a unit.** `solve()` and `FullyConstrained` are per sketch, so four
  tangency sub-systems in one object means one unsatisfiable sub-system reports as one failed
  sketch, losing which fillet caused it. `check_tangency.py` and the generator's own guard must
  identify the sub-system, or the refusal check gets weaker exactly as the number of things it
  covers goes up.
- **Reference-dimension names share one namespace.** `Constraints.<name>` is flat within a
  sketch. The existing prefixes (`bbf_`, `wtb_`) already keep them apart and must stay.
- **The two completed conversions are restructured, not left beside the new one.** `BffTangency`
  and `WtbTangency` merge into the cohesive sketch; both are bit-identical today and must stay
  so, which is the cheapest possible regression test for the merge itself.

**Where it is recorded**

Carried to IP-FC-73, which is unblocked and rescoped by this. The evidence that produced the
decision follows.

[The bulkhead flange's chamfer and rounded corners](#the-bulkhead-flanges-chamfer-and-rounded-corners), above, holds the description and the measurements.

---

### OQ-ARCH-15 — What is the reference corpus a reference *to*, and what keeps it current? — RESOLVED 2026-08-18

**Problem**

`verify_sweep_change.py` compares a freshly built sample against
`variant_output_baseline` (rendered 2026-08-02) and, run at HEAD on 2026-08-18 with no local
changes, reported three of five sampled parts differing. All three were investigated and all
three are intentional:

**Alternatives**

1. **Regenerate the trees now, and again after every intentional geometry change.** Benefit:
   smallest change. Drawback: a full sweep is expensive and this project deliberately samples rather
   than running one.
2. **Stamp the corpus with a manifest and refuse to compare across drift.** Write a file beside
   each tree recording the commit, the date and the tool versions that produced it. Benefit: turns a
   silent wrong answer into a clear refusal, which is the failure mode this project has repeatedly
   chosen elsewhere. Drawback: does not by itself make the comparison possible again — it converts an
   uninterpretable failure into a blocked run.
3. **Derive the reference on demand from a named commit.** Drop the stored trees. Benefit: the
   comparison becomes the question actually being asked — "does my change move geometry against a
   stated baseline?" — and it is current by construction, because the baseline is named at run time
   rather than stored. Drawback: doubles render cost per run, since the reference side is rendered
   too.
4. **Keep the corpus and redefine the tool as a change detector rather than a gate.** Report
   differences, never claim pass or fail, and require a human to triage each one. Benefit: honest
   about what a stale reference can support. Drawback: gives up automated verification for the exact
   class of change it was built for.

**Recommendation**

**Alternative 3, with alternative 2's manifest as the interim step.** The corpus did not fail
because it is old. It failed because "reference" was never defined against anything: a stored tree
cannot answer "compared to what?", and this one demonstrably cannot even be identified with a
commit in this repository.

**Decision**

**Decision: the baseline does not move.** `variant_output_baseline` stays the authority for
the whole of the port, and differences against it are *reasoned about* rather than absorbed.

**Rationale**

| Part | Difference | Bisected to | Cause |
| --- | --- | --- | --- |
| `corner_FX_0.5` | bbox −6.15 → −6.25 mm in *x* and *y*; volume +0.021%; 8 fewer triangles | `299633c` 2026-08-14 | `- panel_tolerance` removed from the panel rectangular extension so it reaches `flat_x`; the tolerance had been leaking into a mating face, leaving the corner cut off and the bulkhead standing over it (OQ-DES-C5, OQ-DES-B13) |
| `bulkhead_end_anchor` | volume −0.014%; 96 fewer triangles | `299633c` 2026-08-14 | the bulkhead eps notch fix the commit is named for |
| `boom_bulkhead_center_single` | 2,208 fewer triangles; volume differs by 9×10⁻⁴ mm³ on 1092 mm³, or 8×10⁻⁷ relative | `e11d04a` 2026-08-10 | fillet refactor; **no geometry change at all**, only retessellation — reported by the criterion rather than by the corpus, see [OQ-ARCH-16](#open-questions) |

The corner was bisected by extracting `src/Fuselage/scad/` at each candidate commit read-only
and rendering the same generated call against it. `9bc386b` reproduces the baseline exactly —
1202.6214 mm³, 17,324 triangles, bbox −6.15 — and `299633c`, the next commit to touch that
file, gives 1202.8714 mm³, 17,316 triangles, bbox −6.25.

**The reason is cumulative drift, and it rules out re-baselining outright.** Every alternative
that re-establishes the reference as work proceeds — regenerating the trees, or deriving the
reference on demand from the previous commit — compares each change against the state
immediately before it. Every individual step then passes, because every individual step is
small, while the total wanders arbitrarily far from the parts that were designed and flown.
The drift is undetectable precisely because no single comparison ever sees it. A frozen
reference is the only arrangement in which the accumulated distance from the original is
visible at all, and it is the accumulated distance that matters: the question is never "did
this commit move geometry" but "how far is the part now from the one that was reviewed".

This overrides the recommendation the question carried, which was to derive the reference on
demand from a named commit. That recommendation optimized for the comparison always being
runnable and was wrong about what the comparison is *for*.

**The baseline's known errors do not disqualify it.** It carries defects that have since been
corrected — the corner's `panel_tolerance` leak above is one — and that is not a reason to
replace it. A reference does not have to be right to be useful; it has to be *fixed*, so that
every departure from it is a departure someone chose. The corrections are recorded as
departures rather than folded silently into a new baseline.

**Caveats**

**What this requires, and it is the real cost.** Differences against the baseline must be
enumerated and justified, not discovered one at a time by whoever next runs the tool. That
means:

- **A complete inventory, not a sample.** The three differences above come from a five-part
  sample. There are 576 parts, and nothing yet says how many of them differ or by how much.
  The inventory needs one full comparison run against the baseline.
- **A ledger of accepted departures**, each carrying the part, the measured difference, the
  commit that caused it, and why it is correct. Anything not in the ledger is a failure.
- **The comparison tools reading that ledger**, so a run is green when the only differences
  are accepted ones and red the moment a new one appears. Without this the tool stays unusable
  as a gate, which is the state that raised this question.

**When the baseline is retired.** Once the FreeCAD implementation is complete and the
`PartDesign::` end state is reached ([OQ-ARCH-11](#open-questions)), the full sweep gets
reviewed in detail — part by part, against the ledger — and only then is
`variant_output_baseline` declared no longer the authority. Retirement is a reviewed event with
a person signing off on the accumulated difference, not a side effect of a convenient moment.

**One thing to fix regardless.** `variant_output_baseline` is not a render of this repository:
its stored `.stl.scad` files name their library under a personal, machine-local
pre-migration directory that no longer resolves, and no tree in the corpus records the
commit that produced it. Freezing a reference makes recording its provenance more important
rather than less, since the ledger's entries are meaningless without knowing what they are
departures *from*. The manifest proposed as alternative 2 is therefore still wanted — not to
gate on drift, which is now the ledger's job, but to state what the frozen baseline is.

**Where it is recorded**

*Recorded as IP-FC-80 (inventory and ledger) and IP-FC-81 (baseline manifest).*

### OQ-ARCH-16 — Is `same_geometry` the right test for "the same solid"? — RESOLVED 2026-08-18

**Problem**

Every geometric comparison routes through `mesh_stats.same_geometry`, which
requires exact triangle-count equality, an **absolute** 1e-6 mm³ volume tolerance, and exact
float equality of the bounding box. Three criteria, three separate defects: the triangle count
rejects retessellation that moves no geometry — measured on 2026-08-18, the boom bulkhead at
22,680 against 20,472 triangles with volumes agreeing to 8×10⁻⁷ relative; the volume tolerance
does not scale with `U`, contradicting [OQ-ARCH-12](#open-questions) and amounting to bitwise
equality on a 1092 mm³ part; and the bounding box admits no tolerance at all on numbers from a
kernel that is not bit-reproducible.

**Alternatives**

1. **Bring it in line with the rest of the project.** Volume compared relatively. Benefit: one rule
   for tolerances across the whole project rather than two. Drawback: a pathological change that
   preserves volume and bounding box while moving material internally would pass — an unlikely shape
   but not an impossible one.
2. **Keep triangle count as a hard criterion and add an opt-out flag.** Benefit: preserves the
   strictest possible default. Drawback: the flag will be passed every time, because retessellation is
   expected on most refactors, and a check that is always overridden is not a check.
3. **Compare by geometric distance instead of by proxies.** Replace count/volume/bbox with a
   Hausdorff or mean surface distance between the two meshes, thresholded in millimeters and scaled
   with `U`. Benefit: measures what the question actually is — did any surface move, and by how much —
   rather than three proxies for it. Drawback: substantially more work and a new dependency for mesh
   distance.
4. **Leave it alone and treat all three criteria as advisory** , triaging every report by hand.
   Benefit: no code change. Drawback: same as alternative 4 of OQ-ARCH-15 — abandons automated
   verification, and the triage cost is measured in bisects.

**Recommendation**

**Alternative 1.** The project already decided how tolerances work — relative on volume, scaled
with `U` on lengths, per OQ-ARCH-12 — and applied that decision everywhere except here. This is not
a new judgment so much as finishing an old one, and the constants to use already exist in
`compare_backends.bbox_tol()` and `check_unread_rows.VOLUME_TOL`.

**Decision**

**Decision: take both alternative 1 and alternative 3.** They answer different halves of the
question and neither is sufficient alone.

**Alternative 1 — bring the tolerances in line with the rest of the project.** Volume compared
relatively, bounding box compared against the `U`-scaled tolerance OQ-ARCH-12 already defines,
triangle count reported but not disqualifying. The constants exist already in
`compare_backends.bbox_tol()` and `check_unread_rows.VOLUME_TOL`; this finishes a decision
rather than making a new one, and it stops the tool rejecting the exact class of change —
fillet, chamfer and mask refactors — that it exists to bless.

**Alternative 3 — add a surface distance, computed on a sampled subset.** Volume and bounding
box are proxies: they can agree while a surface has moved, which is the hole alternative 1
leaves open. A distance in millimeters is the only measure on this list that can be compared
against what a printer can hold. **It is not computed over every vertex.** A sample is taken
from each mesh and each sampled point measured against the other surface, reporting the
maximum and the mean. The cost is then set by the sample size rather than by the mesh, which
matters directly here: cowls carry around 90,000 triangles and the full-sweep corpus is 576
parts.

**Rationale**

**Why both.** Alternative 1 makes the existing criteria honest but leaves them proxies.
Alternative 3 measures the real quantity but is the expensive one, and on its own it discards
the cheap checks that catch gross errors instantly. Run together, the cheap criteria screen and
the distance adjudicates: volume and bounding box within their scaled tolerances and no sampled
point further than the distance threshold means the same solid; anything else is reported with
the number that failed.

**Left to implementation, then measured 2026-08-18.** How points are drawn was calibrated
against **0.05 mm, the smallest linear dimension this project cares about**, and the
measurement overturned the first implementation's default rather than confirming it.

*Uniform area sampling cannot find a small feature, by three to four orders of magnitude.* A
0.05 × 0.05 mm patch is 2.5×10⁻³ mm² against these measured surface areas, and a 95% chance
of landing on it needs:

| Part | Surface area | Samples for a 95% hit on a 0.05 mm patch |
| --- | --- | --- |
| corner, U = 0.5 | 1,174 mm² | 1.4 million |
| bulkhead end anchor, U = 0.5 | 3,354 mm² | 4.0 million |
| tail cowl, U = 0.5 | 13,541 mm² | 16.2 million |
| corner, U = 4.0 | 47,551 mm² | 57.0 million |

Uniform sampling scales with the **area a change affects, not its magnitude**. That is why it
caught the corner's `panel_tolerance` fix at 400 samples — that moved an entire face — and
why it would sail past an isolated feature. An elongated 0.05 × 20 mm slot is easier at
3,500–142,000, but the worst case is the one that governs.

*Vertices are where features are.* Tessellation places vertices on feature boundaries, so a
displaced 0.05 mm feature has vertices on it, and sampling them spends the budget where detail
lives instead of spreading it evenly over large flat faces. The sampler is therefore
vertex-biased, with a minority of area samples retained to cover the one case vertices miss:
two meshes whose vertices coincide but whose triangle interiors do not.

*What a subset buys is exactly its coverage, and the tool now says so.* Choosing k of V
vertices without replacement includes any particular one with probability k/V — arithmetic,
not an estimate. A U = 0.5 corner has 8,664 unique vertices, so a 2,000-point sample covers
17% and has a 17% chance of catching a single displaced vertex. Measured: with one vertex
displaced by 0.05 mm, both a 2,000-point area sample and a 2,000-point vertex subset **missed
it**, which is what 17% predicts. Full vertex coverage on the same mesh **found it**, at 67×
the threshold. The tool reports coverage alongside the distance and states that a clean result
means nothing was *found* to have moved, and offers `--all-vertices` to make the probability 1
for a vertex displacement.

*One number in that result is worth keeping, because it will otherwise be misread.* The 0.05 mm
displacement registered as **0.0337 mm** of surface distance, not 0.05. Surface distance is the
perpendicular distance to the nearest point of the other surface, so any part of a displacement
that runs *along* the surface does not appear in it — the vertex slid as much as it lifted. A
surface distance is therefore a lower bound on the displacement in two independent senses: the
sample may miss the feature, and even when it hits, a tangential component reads as nothing.
A threshold set from a physical dimension should allow for that gap rather than assume the two
numbers are the same quantity.

**The threshold was not changed and should not be.** At `5e-4 · max(u, 1)` mm it sits two
orders of magnitude below the 0.05 mm that matters, which is the right relationship: it
measures engine agreement rather than a fit, in the same sense `BBOX_TOL` does under
[OQ-ARCH-12](#open-questions). Printed clearances on this airframe are around 0.1 mm; a
verification tolerance is not one of them.

**What follows for the review this baseline is frozen for.** Screening runs use the subset and
report their coverage. The `PartDesign::` end-state sign-off in [OQ-ARCH-15](#open-questions)
is the one that has to be conclusive, and at ~1 minute per part for full vertex coverage it is
a run to schedule rather than one to take casually across 576 parts.

The retirement argument raised against alternative 3 — that the OpenSCAD mesh path ends with
IP-FC-34 — does not survive [OQ-ARCH-15](#open-questions)'s decision. A baseline frozen until
the `PartDesign::` end state means mesh comparison against `variant_output_baseline` is needed
for the whole remaining life of the port, and it is the measure that review will rest on.

**Caveats**

**Amended 2026-09-06 by [OQ-ARCH-19](#open-questions): the two roles are right, and they were
assigned the wrong way round.** This note has the cheap criteria screening and the distance
adjudicating. Volume and bounding box cannot screen, because a screen is only sound if it has
**no false negatives**, and those two have one: move material from one side of a part to the
other and the volume difference is exactly zero while the bounding box never moves. That
loophole was live in `baseline_manifest.verify`. `same_geometry` now screens on
`mesh_stats.canonical_hash` — exact, and one-sided in its errors — and the tolerances fixed
here adjudicate the differences the hash finds, which is the question they are actually good
at. Everything measured above about sampling, coverage and the tangential component stands
unchanged; only the order of the two tiers changed.

**Where it is recorded**

*Recorded as IP-FC-82 (tolerances) and IP-FC-83 (sampled surface distance).*

### OQ-ARCH-17 — What supplies material where a horizontal inset leaves none? — RESOLVED 2026-08-21

**Problem**

**Problem.** The cowl's interior surface is built by taking horizontal cross-sections of the outer
mould line and insetting each one inward by `cowl_n_perimeters × extrusion_width` (OQ-ARCH-5,
alternative 2). That mirrors what a slicer does per layer, which is the whole reason the interior
is modeled at all rather than assumed to be a uniform shell.

**Alternatives**

1. **Boolean of two offsets — the slicer's own rule, stated as geometry.** The interior is the
   horizontal inset region **minus** everything within `n_solid_layers × layer_height` measured
   *vertically* of the exterior skin. Benefit: * it is exactly what a slicer lays down, so it inherits
   the justification the whole method rests on. Drawback: * the two offsets meet on a real seam curve,
   and G1 across that seam has to be demonstrated rather than assumed — it is a genuine crease in the
   general case, and the fit must either absorb it or the requirement must be relaxed there
   deliberately.
2. **Clamp the perpendicular wall to a floor.** Keep the horizontal inset, but where `t·cos α`
   would fall below a minimum, offset along the surface normal by that minimum instead. Benefit: * one
   parameter, a guaranteed manufacturable and analyzable wall everywhere, no degenerate contours
   anywhere. Drawback: * it is a normal offset, applied exactly where OQ-ARCH-5 says a normal offset
   is wrong — and the region it applies to is the turnover, where a curved normal offset diverges from
   a layered process most, not least.
3. **Terminate the cavity and leave the turnover solid.** Stop the interior surface on a closed
   boundary where the wall would thin past a threshold. Benefit: * no offset rule, no blend, no
   tangency question — the interior surface simply ends, and a closed boundary is easy to build and
   easy to verify. Drawback: * it overestimates mass at both ends, and by an amount nobody has bounded
   — for UC-8 that is a CG error at the extreme ends of the airframe, which is the worst place for
   one.
4. **Leave it — let the wall thin to zero.** *. Benefit: * no parameter and no rule. Drawback: * it
   does not produce a valid solid at the turnover, so it is not really an alternative for a model
   whose entire purpose is to be one.

**Recommendation**

**Alternative 1.** It is the only one that answers the question the same way the rest of the method
does — by reproducing what the process actually lays down — and stating it as a Boolean of a
horizontal and a vertical offset, rather than as a rule that switches on surface angle, is what
makes that practical: the transition is wherever the binding constraint changes, so the threshold
angle and the blend that alternatives 2 and 3 both need do not exist to be tuned or got wrong. It
also puts the new parameter somewhere the project already has a category for.

**Decision**

**Answer: the rule is not needed.** Not deferred — not needed. The question assumed the cowl
has near-horizontal surfaces that a horizontal inset would fail to give material to, and that
a slicer would fill them with top and bottom solid layers. **Both halves are false for this
part.**

**Rationale**

**1. The cowl design takes great pains to avoid near-horizontal geometry.** That is what
`overhang_angle_from_bed` is *for*, and it is enforced structurally rather than by convention:

- **The nose never turns over, because the closure is split off as its own parts.** The nose
  assembly is **three** separately rendered kinds, not one: `nose_cowl` (the body),
  **`nose_nose`** (the closure that caps it) and **`nose_plate`**. The cowl body is cut where
  the OML would start turning over, and the closure is the part that carries the rest — which
  is why `nose()` is cut *to the plate* rather than to a length, and why it cuts a cylinder of
  `plate_diam/2 + plate_tol` clean through and relieves the resulting pocket with a cone at
  `tan(overhang_angle_from_bed)`. Each of the three is a shape that prints without needing
  material at a near-horizontal surface.
- **The tail is open at both ends.** `tail_high_open` carries `plate.active = false`,
  `nose.active = false` and `cut_len = 0`.
- **Every internal relief is cut at the overhang angle**, including all three buttress ramp
  families via `r_inset * tan(overhang_angle_from_bed)` in `buttress_shape()`.

So the OML turnover — the only place a cowl section could go horizontal — is designed out of
both cowls rather than being a case the interior algorithm has to survive.

**2. The cowl has no top or bottom skin to find an equivalent for.** Only the perimeters are
printed, as is usual in spiral vase mode, and that holds at more than one perimeter too: the
part is an open shell at both ends. A rule modeled on "the equivalent of a slicer's top and
bottom solid layers" was modeling a feature this part does not have.

**The worst case is bounded, and it is comfortable.** The thinning is real and stays real —
a horizontal inset `t` still leaves `t·cos α` of perpendicular wall — but α never reaches the
degenerate end. The design's shallowest permitted surface is `overhang_angle_from_bed = 35°`
from the bed, which is **55° from vertical**, so at the sweep's `extrusion_width = 0.6 mm` and
one perimeter the thinnest wall the design admits is

    0.6 × cos 55° = 0.344 mm

— 57 % of nominal, and about seven times this project's 0.05 mm floor. The table in the
original question ran to 80°, 85° and 90° from vertical, which are 10°, 5° and 0° from the
bed: the exact overhangs the design forbids. **The degenerate rows were outside the domain,
which is why they looked so alarming.**

**Caveats**

**What IP-FC-16 must carry instead of a material rule.** The absence of a rule is only safe
while the premise holds, so the algorithm document states it as a **precondition on its input**
rather than leaving it as a property nobody wrote down:

> Every section presented to the inset is steeper than `overhang_angle_from_bed`. The
> algorithm does not supply material at near-horizontal surfaces, and does not need to,
> because the design does not produce them.

and the implementation **checks it** rather than assuming it. If a section ever appears whose
local slope is shallower than `overhang_angle_from_bed`, that is a design violation upstream,
and the right behavior is to say so and stop — not to emit a knife edge that renders, exports,
passes `isValid()`, and turns up later as a stress singularity in an FEM result nobody
questions. A precondition that is asserted is a decision; one that is merely true today is an
accident waiting to be inherited.

That check has a second use: it is what would catch the design drifting. `overhang_angle_from_bed`
has to agree with where the nose/cowl break line falls and with the buttress ramps, and
**nothing enforces those couplings** (OQ-DES-CW11). An assertion inside the interior algorithm
is one of the few places a violation would actually surface.

**Where it is recorded**

*Implementation: IP-FC-16, unblocked.*

### OQ-ARCH-18 — What measures a dimension's annotation extent, when nothing headless renders it? — WITHDRAWN 2026-08-22

**Problem**

[dimension_scheme.md §5](../design/dimension_scheme.md) states five hard constraints on where a
generated drawing puts its dimensions, and a build that violates one fails rather than emitting the
drawing. Three of the five — **H1 containment**, **H2 text against text**, and **H3 text against
geometry** — are statements about a rectangle: the space the annotation occupies on the page.
Deciding whether two rectangles overlap is trivial.

**Alternatives**

1. **A conservative box from character count and a width factor.** Model the text block as
   `len(text) × k × height` with `k` chosen high enough to bound every candidate font, and inflate the
   arrow allowance to a fixed multiple of the text height. Benefit: no new dependency. Drawback: to
   bound DejaVu Sans, `k` must be set for a font the drawing does not use, so every annotation is
   modeled ~35 % wider than it renders.
2. **Exact advance widths read from the font file, via `fontTools`.** Sum the `hmtx` advance for
   each character through the font's `cmap`, scale by `unitsPerEm` and the text height. Benefit: exact
   for the font actually used, to the font's own precision. Drawback: it ignores kerning and any
   shaping, which for digits and a space is a rounding error but is not nothing.
3. **Parse the exported DXF's `TEXT` entities.** Let the placer place, export the page, then read
   the insertion points, heights and strings back out of the artifact. Benefit: measures the delivered
   file rather than an intention, which is the strongest form of §5.6's independence. Drawback: **it
   does not solve the problem** — a DXF `TEXT` entity carries the string, the insertion point and the
   height, but not the rendered width, so the width still has to be modeled or measured by one of the
   other alternatives.
4. **Certify in a GUI pass.** Build headless, then open the page once in a real FreeCAD session
   where the view provider exists, ask it for the laid-out annotation rectangles, and record the
   verdict. Benefit: measures what will actually be drawn, arrowheads included, with no model at all.
   Drawback: puts a window in the middle of a batch sweep, which is the thing
   [`spike_assembly.py`](../../src/Fuselage/freecad/spike_assembly.py) and this spike were both
   written to avoid.
5. **Rasterize the page and check pixels.** Render the exported page and test for ink overlap
   directly. Benefit: catches every collision including ones no box model anticipates — hatch, center
   marks, the template's own title block. Drawback: needs a renderer and a font stack, which
   reintroduces exactly the environment dependence being avoided.

**Recommendation**

**Alternative 2 for the extent, alternative 3 for the check, and pin the font as project data.**

**Why withdrawn**

**The question was posed against per-variant value text, and this project decided in 2026-08-07
not to put value text on the view.** OQ-ARCH-7's decision is a **family drawing** — *"lettered
callouts (A, B, C …) on the views and a table of values per variant"*, and explicitly *"with
values in a table rather than on the view."* The annotation on a view is therefore a **single
letter**, not `20.00 mm`.

The measurement that made the question look serious was taken on the wrong strings. Redone on
the strings the view actually carries, at a 3.5 mm text height:

| | `20.00 mm` (as posed) | one capital letter (as decided) |
| --- | --- | --- |
| osifont | 13.263 mm | 0.772 mm (`I`) – 2.664 mm (`W`) |
| Y14.5-2018 | 11.812 mm | 0.875 mm – 2.188 mm |
| DejaVu Sans | 17.951 mm | 1.032 mm – 3.461 mm |
| **worst spread across fonts** | **6.139 mm** | **1.270 mm** (`M`) |

Against §5.4's lane spacing near 8 mm, the uncertainty falls from about half a lane to about a
sixth of one — but the size is the smaller half of the correction. **The character of the
problem changes.** Every callout is now the same string length, so the conservative bound the
question dismissed becomes nearly free: model every letter as the widest one in the widest
candidate font — `W` at 3.461 mm — and the bound is uniform across every annotation on the
sheet. A uniform over-estimate shifts a layout; it does not distort it. That is the whole
objection to alternative 1, and it applied only to variable-length value strings.

**What was actually right in the question, and where it went instead of here.**

- **The font and the template are not project data.** TechDraw's `Labels`, `Dimensions` and
  `General` preference groups are empty on this machine, and the template resolves through
  `App.getResourceDir()` into the FreeCAD installation. Both still have to be pinned before the
  first drawing is generated. That is not a decision between alternatives — it is work, and it
  belongs to IP-FC-21, which now carries it.
- **`getArrowPositions()` returns the origin for both arrowheads headless.** True and unchanged,
  and the question itself already set it aside: arrowhead extent is the same on every annotation
  and a fixed multiple of the text height, which is more obviously the right treatment now that
  the text is one character.
- **The measurement method.** `fontTools 4.61.1` imports inside `freecadcmd` and TechDraw ships
  `osifont-lgpl3fe.ttf`, `osifont-italic.ttf`, `Y14.5-2018.ttf` and `Y14.5-FreeCAD.ttf`, so
  exact advance widths are reachable if they are ever wanted. Recorded because it took a probe
  to establish, not because it is needed.

**What this leaves genuinely open is smaller and is not this question.** The value table has to
be laid out, and its column widths do depend on the rendered width of variant values. That is a
grid-sizing problem — size each column to its widest cell, which is computable — not the
collision-avoidance problem §5.2 is about, and it is recorded as scope in
[dimension_scheme.md §5](../design/dimension_scheme.md) rather than as an open question.

**Withdrawn rather than resolved, because there was never a decision to make.** The premise was
checkable against a decision this document already carried, and checking it was the whole of the
work. Recorded in full rather than deleted: the same failure produced
[OQ-ARCH-17](#open-questions) the day before, and the pattern — a well-argued question resting
on a premise nobody verified — is worth being able to point at twice.

**Where it is recorded**

*Implementation: IP-FC-21, unblocked.*

### OQ-ARCH-19 — What reproducibility is required of a generated solid? — RESOLVED 2026-09-06

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Two thresholds, and a screen that cannot give a false negative.**

**Scope: screen on a canonical hash, adjudicate with the criteria above.** The screening pattern
was adopted **on the condition that the screen has no possible false negative**, and the obvious
screen fails that condition: volume and bounding box can both agree while the shape has changed —
move material from one side of a part to the other and the volume difference is exactly zero.
That loophole is live in `baseline_manifest.verify` today.

`mesh_stats.canonical_hash` meets the condition. It rotates each triangle so its lowest vertex
comes first — preserving winding, where sorting the three vertices would flip half of them — then
sorts the triangles and hashes. **Equal hashes mean the same set of triangles, so the same
geometry, exactly.** Its errors run one way only: a last-bit coordinate difference makes it say
"different" about parts that agree, which costs a closer look, and it can never say "same" about
parts that differ.

**Adopted alternatives: 1, 3 and 6**, together rather than chosen between — a per-class
tolerance, surface distance as the adjudicator, and the symmetric difference as the metric — with
**6 amended by measurement**: the boolean XOR is exact between solids that share surfaces
(a planted 0.001 mm³ recovered exactly in 2 s) and unusable between independently built ones
(invalid halves, a planted difference in the wrong half with the wrong sign), so the metric is
computed by `solid_measure.surface_difference` and the boolean is kept for pairs that share
surfaces. `isValid()` on both halves tells the cases apart. **Alternative 5 rejected.**
**Alternatives 2 and 4 withdrawn** — each existed because the parts were believed not to
reproduce, one to sidestep that and one to repair it, and there is nothing left to sidestep or
repair. Alternative 2's residue, that a shell costs ten minutes to build, is a performance
argument and belongs to its own item.

**Rationale**

**What the question turned out to be about.** It was filed on a measured 5.8e-3 run-to-run spread
in a shelled cowl's wall volume, which looked like a kernel that could not reproduce its own
output. That spread was not real: `Shape.Volume` misreports these B-spline solids by 0.16 to
0.94 %, and its error moves with the face partition (IP-FC-119, IP-FC-120). The parts reproduce.
What the question then became, and what it answers, is how to *measure* that they do.

**The thresholds.** Both measured, both set about four times above what reproduction actually
costs:

| criterion | threshold | measured between two builds |
|---|---|---|
| symmetric difference, `XOR / (A · 100U)` | ≤ **1.0e-6** | 2.45e-7 — 2.0829 mm³ |
| surface distance, `max gap / (100U)` | ≤ **5.0e-5** | 1.28e-5 — 1.28 µm |

Stated in the same nondimensional form OQ-ARCH-20 decided, so the reproducibility check and the
cross-backend check are read on one scale. The surface distance is kept as a separate criterion
because the volume metric is an integral and averages away a local excursion — and here that
matters, since **5 % of the surface carries 83 % of the difference**.

**What two builds actually differ by.** 2.08 mm³, 8.8e-5 of the part, a **19 nm mean surface
offset** with a 1.28 µm worst sample; **65.5 % of the surface is bit-identical**. The
disagreement sits at the **corners of the section**, radius 62–66 mm, spread along the whole
length rather than at the ends or any one rib — an adaptive fit diverging where curvature is
highest, while agreeing exactly on the flats. That is noise to be bounded, not a defect with an
address; had it clustered at a feature the answer would have been to fix it instead.

**The symmetric difference is 260× the difference of volumes** — 2.08 mm³ against 0.006186. A
signed volume difference lets a surface that wanders out and back cancel itself; the symmetric
difference adds both excursions. Subtraction was understating build-to-build disagreement by two
orders of magnitude, which is what this question suspected when it called a difference of totals
a lower bound. The ratio decided nothing and the magnitude decided everything: 260 × a very small
number is still very small.

**It fires on real data, which was not obvious.** The same bulkhead rendered into four
independent trees has four completely different *file* hashes — `24eef96b`, `c52009f0`,
`f9eb383a`, `d5558215` — and one canonical hash. OpenSCAD writes the same geometry in a different
facet order every run, so a plain file hash would report four false differences and
order-invariance is what makes the screen usable at all.

So: the hash answers *are these identical*, and where it does not fire, the two criteria above
answer *does the difference matter*. The volume-and-bbox tolerances stop being an identity test,
which they were never sound as, and remain what they are good at — judging a difference that is
already known to exist. Implemented under IP-FC-124.

**Caveats**

**What is not settled by this.** The thresholds are set from **one pair of builds at `U` = 1**.
Whether the corner divergence stays noise at other scales — or becomes systematic, the same
corners moving the same way — is IP-FC-117's soak, which has not run. And a sampled maximum is a
lower bound that cannot be made an upper one by sampling harder; the surface-distance threshold
inherits that limit.

**Where it is recorded**

No separate record; this subsection holds the decision.

### OQ-ARCH-20 — Is a volume tolerance relative to volume, or to surface area? — RESOLVED 2026-09-06

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**To surface area and part scale: the criterion is `|Va − Vb| / (A · 100U)`, dimensionless.**
Alternative 1. Dividing by area turns the number into the surface offset the error physically is;
dividing again by `100U` — the unit width, the length scale the rest of the metric set already
uses — makes it a pure number, so one figure speaks for a part at any size.

**The threshold is 6.6e-5, for the cowl and shell kinds.** That is what the present tolerance
already grants the solid cowls — 6.578e-5 tail, 6.809e-5 nose, taking the smaller so nothing
loosens. The worst shell mesh anomaly yet measured, 112.5 mm³ on a correct wall (IP-FC-120),
is 1.324e-5 and sits five times inside it.

**Per-kind thresholds are right, and carry one trap.** Geometries genuinely differ, so one
number for every kind is not wanted. But a per-kind threshold obtained by *converting* that
kind's old relative tolerance — `k = tol_rel · V/(A·100U)` — makes `ΔV/(A·100U) ≤ k`
algebraically identical to `ΔV/V ≤ tol_rel`: the volume denominator returns through the
threshold and nothing has changed but the spelling. **So a per-kind number has to come from what
that geometry achieves, not from arithmetic on the old one.** The shells' 6.6e-5 qualifies
because it was not converted from their own tolerance (6.0e-4 relative, which is 1.68e-6 in this
metric) but taken from what the solid cowls achieve — a transfer between kinds that is only
meaningful because the metric is comparable across them, and the payoff of the change.
The prismatic kinds have no such measurement yet; they stay on their existing rule, marked in
the code as unconverted rather than re-expressed, so the remaining work stays visible.

**Also decided, and already built: the cowl export deflection scales with `U`** (IP-FC-121).
`COWL_LINEAR_DEFLECTION` is the figure at `U` = 1 and `export_deflection` multiplies it by the
part's own `U`. This is what makes the criterion `U`-invariant rather than merely dimensionless,
and it removes the drift `compare_backends` recorded across `U` — the tail's volume error falling
2.1e-04 to 1.5e-05 from `U` = 0.5 to 4 — which was measuring the export setting as much as the
geometry. Scaled by `U` rather than by `MeshPart`'s `Relative=True`, which divides by the shape's
own bounding box and would export a nose and a tail at one `U` at two different deflections. At
`U` = 1 nothing changes; `LINEAR_DEFLECTION` for the prismatic kinds is untouched, having a
float32 STL floor and a deliberate facet-count match with the OpenSCAD reference.

**Rationale**

**Why the denominator was the defect.** A tessellated mesh's volume error goes as offset × area,
so dividing it by the part's own volume charges a hollow part for being hollow. Measured
2026-09-06 at deflection 0.001 mm, the same 6.0e-4 asks a solid cowl for 0.006578 mm of surface
agreement and its shell for 0.000168 mm — 39 times tighter, and 1 % of the 0.02 mm the part is
exported at, so the shell was required to agree sixty times more closely than either mesh is
built to. The same table disposes of a distinction that had been carried without examining it:
the nose and tail shells have A/V ratios of 3.58 and 3.57 and identical implied offsets, so the
class that bears on this is solid against shell, not which end of the airframe a part sits on.

**And the classification defect goes with it.** `compare_backends.kind_of` finds a kind by
looking for a known kind name inside the filename, and no shelled kind was in its table, so
`..._tail_shell.stl` would have been compared as `tail` — a shell judged against the solid it was
hollowed out of. Wrong under every alternative and needing no decision.

**Why not simply take the symmetric difference.** Where both sides are solids, the XOR *is* the
right volume metric and it works: validated 2026-09-06 on the tail wall, it returns a planted
0.008 mm³ and 0.001 mm³ exactly, in seconds, for a difference wholly interior to the material —
4.2e-08 of the part. But `compare_backends` compares two *meshes*: the OpenSCAD side is an STL
and there is no B-rep to boolean. The two are not competing. The XOR is the instrument where
both sides are solids — which is OQ-ARCH-19's case, and IP-FC-115's — and this criterion is for
where one side is only ever a mesh.

**Caveats**

None.

**Where it is recorded**

**Implemented under IP-FC-122.** What is not yet shown is that the comparison still passes at
`U` ≠ 1, since every FreeCAD cowl STL there now changes; that needs a `compare_backends` run over
the cowl kinds at several `U`.

### OQ-ARCH-21 — How is the reproducibility criterion sampled? — OPEN

**Problem**

This question is about how two builds of the same part are compared, and specifically about
the random sampling inside that comparison. Some terms first.

- A **build** is one run of the FreeCAD generator producing a solid. Two builds from
  identical inputs ought to be the same part, but the kernel's surface fitting can make them
  differ very slightly.
- The **soak** (plan item IP-FC-117) builds each part several times and asks whether the
  builds reproduce. `freecad/soak_compare.py` judges each pair of builds.
- The **gap** at a point on one build's surface is its distance to the other build's
  surface, written $d$ and measured in millimeters.
- The **symmetric difference** of two solids is the material in one and not in the other.
  For two nearly identical solids it is a thin band over their shared surface, and its
  volume, $V_{\mathrm{XOR}}$, is the gap integrated over that surface.
- $A$ is the surface area of the first build, in square millimeters. $L = 100U$ millimeters
  is the unit width of the part, where $U$ is the size multiplier, so $L$ = 50 mm at
  $U$ = 0.5.
- A **seed** is the number that starts a pseudo-random number generator. The same seed
  always produces the same sequence of random numbers.

**The criterion.** [OQ-ARCH-19](#open-questions) decided that two builds are the same part
when both of these ratios are within their limits:

$$
r_{\mathrm{mean}} = \frac{V_{\mathrm{XOR}}}{A\,L} \le 1.0\times10^{-6},
\qquad
r_{\mathrm{max}} = \frac{\max |d|}{L} \le 5.0\times10^{-5}
$$

Since $V_{\mathrm{XOR}} = \int |d|\,\mathrm{d}A$, the first ratio is the mean gap over the
surface divided by $L$; the second is the largest gap divided by $L$.

**How they are measured.** `solid_measure.surface_difference()` cannot integrate the gap
exactly, so it samples it. It draws $N$ points scattered at random over the first build's
surface, evenly by area, and measures the gap $d_i$ at each. Then

$$
V_{\mathrm{XOR}} \approx A\cdot\frac{1}{N}\sum_{i=1}^{N}|d_i|,
\qquad
\text{standard error} = \frac{A\,\sigma}{\sqrt{N}},
\qquad
\max|d| \approx \max_i |d_i|
$$

where $\sigma$ is the spread (standard deviation) of the $|d_i|$. The mean has a standard
error that shrinks as more points are drawn. The maximum does not: it is only the largest
gap among the points drawn, so it can only be **at or below** the true largest gap. A
sampled maximum over the limit proves that a gap over the limit exists; a sampled maximum
under the limit proves nothing about the points not drawn.

![how sampling measures the gap, and six measured runs](img/arch_oq/reproducibility_sampling.svg)

**What OQ-ARCH-19 did not fix.** It fixed the two limits. It did not fix the sampling: how
many points, which seeds, and how the results of several seeds combine into one verdict.
`surface_difference()` itself defaults to $N$ = 800 (`SURFACE_SAMPLES`) and seed 99, chosen
for convenience. `soak_compare.py` already goes further, without a decision behind it: it
runs 800 points at each of three seeds (99, 7 and 1234), and reports **SAME PART** if every
seed passes both limits, **DIFFERS** if none does, and **MARGINAL** otherwise.

**Worked example: the pair that exposed this.** Measured 2026-09-12 on the first pair the
soak judged, two independent builds of `nose_cowl_shell` at $U$ = 0.5. Here $L$ = 50 mm,
so the limits are a mean gap of $1.0\times10^{-6}\times 50$ = 5.0e-5 mm (0.05 µm) and a
largest gap of $5.0\times10^{-5}\times 50$ = 2.5e-3 mm (2.5 µm).

| samples | seed | $r_{\mathrm{mean}}$ | mean gap (µm) | $r_{\mathrm{max}}$ | largest gap found (µm) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 400 | 99 | 7.369e-07 | 0.0368 | 5.002e-05 | 2.501 |
| 800 | 99 | 6.889e-07 | 0.0344 | 5.002e-05 | 2.501 |
| 1200 | 99 | 7.434e-07 | 0.0372 | 5.002e-05 | 2.501 |
| 2400 | 99 | 7.027e-07 | 0.0351 | 5.002e-05 | 2.501 |
| 800 | 7 | **1.087e-06** | 0.0544 | **5.284e-05** | 2.642 |
| 800 | 1234 | 7.010e-07 | 0.0351 | 4.940e-05 | 2.470 |

Under `soak_compare.py`'s rule this pair is MARGINAL: seed 1234 passes both limits, seed 99
fails the largest-gap limit by 0.001 µm, and seed 7 fails both. One run with one seed would
have said "same part" or "differs" depending only on which seed it was given.

Two readings of the table need care.

- **The largest gap does not change from 400 to 2,400 points at seed 99, but that is not
  convergence.** Each point uses a fixed count of three random numbers, so with one seed the
  first 400 points of a 2,400-point run are the same 400 points as the 400-point run. The
  largest gap stayed at 2.501 µm only because the 2,000 extra points found nothing larger.
  Seed 7 found 2.642 µm in 800 points, so larger gaps exist and occupy a small part of the
  surface. (The comment beside `SEEDS` in `soak_compare.py`, and the earlier posing of this
  question, read the unchanging maximum as a large feature already found; the seed 7 run
  shows otherwise.)
- **By the lower-bound argument above, this pair's largest gap is at least 2.642 µm**, over
  the 2.5 µm limit. Two of the three seeds prove a real exceedance, so on the largest-gap
  half the pair differs; MARGINAL describes the seeds' disagreement, not a doubt about the
  part. Only the mean half can honestly straddle its limit, because only it is an estimate
  with error on both sides.

This only matters near the limits. The tail pair at $U$ = 1 that calibrated them measured
$r_{\mathrm{mean}}$ = 2.45e-7 and $r_{\mathrm{max}}$ = 1.28e-5, about four times inside,
and no seed is likely to move that.

**A related hypothesis, not a finding, because it rests on one pair.** The largest-gap limit
scales with the part: $5.0\times10^{-5}\cdot L$ is 2.5 µm at $U$ = 0.5, 5 µm at $U$ = 1 and
20 µm at $U$ = 4. If the disagreement between builds is set by the surface fit's own fixed
tolerance, τ = 0.05 mm, rather than by the size of the part, then it is roughly constant in
millimeters and the smallest parts have the least room. The one pair measured fits that: the
$U$ = 0.5 nose uses about 106 % of its budget (2.642 of 2.5 µm) where the $U$ = 1 tail used
26 %. IP-FC-117's full soak, not yet run, is the evidence that would settle it, and it should
not be decided ahead of that run.

Nothing is blocked on this question. It decides how the soak's verdicts are read, and so
whether a pair near the limits counts as reproducing.

*Re-posed 2026-12-25: rewritten to define its terms, write out the estimates, convert the
measurements to micrometers, and draw the method. It corrects the earlier reading that the
unchanging seed 99 maximum showed a large feature already found: the runs share their first
400 points, and seed 7 found a larger gap. Because a sampled maximum is a lower bound,
alternative 6 was added, and the recommendation moved to it. It also records that
`soak_compare.py` already applies alternatives 1 and 5.*

**Alternatives**

1. **State a sampling protocol; keep the thresholds.** Name the sample count, a fixed list of
   seeds, and the rule for combining them — for instance 800 samples at seeds 99, 7 and 1234,
   with a pair passing only if every seed passes.
   *Benefits.* makes the criterion reproducible, which is the one thing it is currently not;
   costs nothing but writing the numbers down; the thresholds keep the meaning they were
   calibrated with. *Drawbacks.* three seeds cost three times one; and "every seed must pass"
   is marginally stricter than the single-seed run the thresholds were set against, so a pair
   near the bar that used to pass may now fail. *Prerequisites.* none.

2. **Judge against a confidence bound rather than a point estimate.** `surface_difference`
   already returns a standard error for the XOR half; require its upper bound to sit inside the
   threshold. *Benefits.* statistically honest, and no arbitrary seed list. *Drawbacks.* does
   nothing for the gap half, which is a maximum and has no standard error — the half that
   actually failed here; and it needs a confidence level, which is one more number to decide.
   *Prerequisites.* a way to put an interval on a maximum, which this method does not offer.

3. **Replace the maximum gap with a high quantile** — a 99th percentile, say, which converges
   with sample count where a maximum does not. *Benefits.* makes the second half behave like
   the first, with error bars, and removes the main source of seed sensitivity. *Drawbacks.*
   changes what the criterion means. OQ-ARCH-19 kept a surface distance precisely because the
   volume metric "averages away a local excursion", and a quantile puts some of that averaging
   back. The 5.0e-5 threshold was calibrated against a maximum and would have to be re-derived.
   *Prerequisites.* re-measure the calibration pair under the new statistic.

4. **Raise the thresholds until nothing sits near them.** *Benefits.* trivial to do.
   *Drawbacks.* picks the answer instead of measuring it. The thresholds were deliberately set
   at about four times what reproduction costs; widening them to clear a marginal case throws
   away the sensitivity the soak exists to have. Listed for completeness.
   *Prerequisites.* None stated.

5. **Change nothing; treat `MARGINAL` as a real third verdict.** Report the spread across seeds
   and call a straddling pair neither same nor different. *Benefits.* no change to a decided
   criterion, and it is honest — the implementation does this today. *Drawbacks.* a soak that
   returns `MARGINAL` for many pairs has not answered its question, and it hands the same
   decision to every future reader of the report.
   *Prerequisites.* None stated.

6. **Judge each half by what it can prove.** For the largest gap, a pair fails if any seed
   finds a gap over the limit, because a sampled maximum is a lower bound on the true one;
   it passes only if no seed does, and that pass means "no exceedance among the points
   drawn". For the mean gap, pool every seed's points into one mean (with equal $N$ and the
   same $A$, the average of the seeds' ratios) and compare that with its limit. On the
   worked example: seeds 99 and 7 both find gaps over 2.5 µm, so the pair DIFFERS; the
   pooled mean ratio is $(6.889 + 10.87 + 7.010)	imes10^{-7}/3$ = 8.26e-7, inside its limit.
   *Benefits.* each verdict says only what its statistic can support: a failure of the
   largest-gap half is a proven gap, not a seed's opinion, and the mean is estimated from
   all 2,400 points rather than judged three times on 800. It removes MARGINAL from the
   largest-gap half, where it was never a real doubt.
   *Drawbacks.* stricter than the single-seed run the 5.0e-5 limit was calibrated against,
   so pairs near that limit that passed before will now fail, and if the $U$ hypothesis above
   holds those will mostly be the smallest parts. A pass of the largest-gap half remains a
   weaker statement than a failure.
   *Prerequisites.* None.

**Recommendation**

**Alternative 6, with alternative 1's fixed sample count and seeds written into the
criterion.** The earlier recommendation (alternatives 1 and 5, which `soak_compare.py`
already applies) rested on reading the largest gap as a seed-dependent estimate that can err
either way. It cannot: a sampled maximum only ever underestimates, so a seed that finds a gap
over the limit has found a real one, and calling that pair MARGINAL reports a known failure
as a doubt. Alternative 6 keeps the three seeds of 800 points, judges the mean on all of them
together, and lets any proven exceedance fail the pair. If the soak then fails the small
parts systematically, that is evidence about the limit's scaling with $U$, the hypothesis
above, and belongs to a revisit of OQ-ARCH-19 rather than to a looser sampling rule.

### OQ-ARCH-22 — How does the pytest tier reach FreeCAD? — RESOLVED 2026-10-06

**Problem**

The project's automated checks run in two separate places. `pytest`, in `tests/`, runs under the
project's virtual environment (its "venv" — a private Python installation with the project's
dependencies in it) and covers pure-Python logic: parameter handling, CSV and JSON reading,
drawing-family lookups. Geometry code — everything under `src/Fuselage/freecad/`, including
`cowl_interior.py` — is instead checked by standalone `check_*.py` scripts run under
`freecadcmd`, FreeCAD's own bundled interpreter. In those scripts a check is a printed line and
an increment of a `bad` counter, not a named assertion: there are no fixtures, no
`pytest.approx`, no `pytest.raises`, no parametrization, and a single uncaught exception ends the
whole report. `freecadcmd` also exits 0 on a script exception, so a crashed run can read as a
pass to anything inspecting only the exit code.

Two guidelines documents state that this split is permanent and that the geometry tier is
unreachable from pytest as a matter of fact:
[general.md](../guidelines/general.md#two-test-tiers-because-two-python-interpreters-are-involved)
— "`pytest` cannot reach the `freecadcmd` tier at all — this is an environment limit, not a
choice to defer. A FreeCAD geometry function's test *is* a `check_*.py` entry; it is never a TODO
waiting on that function becoming importable under pytest, **because it never will be**" — and
[python.md](../guidelines/python.md#testing-python), which repeats that `FreeCAD`/`Part` "are not
importable from the venv". Neither names a mechanism.

**Measured 2026-10-05, the claim is false as stated.** The obstacle is a Python version mismatch,
and nothing else:

**Alternatives**

1. **Change nothing.** Keep the two tiers and keep testing geometry only through `check_*.py`.
   Benefit: no work. Drawback: fails a stated requirement — pytest cases that call FreeCAD.
2. **Add a second pytest tier under FreeCAD's bundled interpreter.** A new test directory, a
   `conftest.py` that puts `bin`, `lib` and `Mod` on `sys.path` and registers the DLL directories, and
   pytest plus any test-only dependencies installed by `pip install --target` into a directory outside
   the FreeCAD tree, reached by `PYTHONPATH`. Benefit: proven working, 6 cases in 0.84 s. Drawback:
   two commands rather than one, which needs a documented runner and a CI entry.
3. **Move the whole project to Python 3.11 and run one pytest.** Change `.python-version` and
   `requires-python`, re-lock, and add the FreeCAD paths in the root `conftest.py`. Benefit: one
   interpreter, one command, one dependency set. Drawback: breaks the OpenVSP export tier, which is a
   committed capability and not a test-only dependency.
4. **Have pytest drive `freecadcmd` as a subprocess.** Keep the venv at 3.13 and write pytest cases
   that run a `check_*.py` script, or a small purpose-built script, and assert on its parsed output or
   on an exported artifact. Benefit: works today with no new environment. Drawback: the assertions are
   on text or on files, not on live `Shape` objects, so a test cannot build geometry in a fixture,
   pass it around, and measure it.
5. **Install pytest into the FreeCAD installation itself** , using the `pip` 25.3 already present
   in its bundled interpreter, and run `freecadcmd -m pytest` or `bin/python.exe -m pytest` directly.
   Benefit: the simplest possible invocation, no `PYTHONPATH` and no `--target` directory. Drawback:
   modifies a third-party installation that the project does not own and cannot reproduce.
6. **Run FreeCAD as a persistent worker behind a process boundary.** pytest stays in the project's
   own venv, on whatever Python the project chooses, and never imports FreeCAD. Benefit: the only
   alternative that satisfies the 2026-10-05 constraint — the project's pin is independent of both
   vendors, and a FreeCAD that moves to 3.12 or an OpenVSP that moves to 3.14 changes nothing on the
   project's side. Drawback: **the loss is expressiveness, not efficiency, and the two should not be
   confused.** A `Shape` cannot be serialized across the boundary, but nothing forces it to be
   rebuilt: it stays in the worker and is addressed by name, so one expensive build serves any number
   of assertions.
7. **An adaptation library over both FreeCAD and OpenVSP, with remote object references.** The
   boundary of alternative 6, but passing *handles* instead of source: a worker-side registry holds
   the live objects, the client holds proxy objects, and attribute and method access become round
   trips. Benefit: satisfies the 2026-10-05 constraint for both vendors at once and keeps satisfying
   it when either moves, because switching a backend is one line and no test changes. Drawback:
   materially more code than alternative 6 — an encoder, a handle registry, a proxy type, a
   synthesized-exception module and two backends — and it is infrastructure the project must own, test
   and debug.

**Recommendation**

**Alternative 7**, built in the shape of alternative 6 so that 6 is the fallback if the library
proves more than the project wants to own. **Chosen 2026-10-06; see the decision note at the head
of this question, and [geometry_bridge.md](geometry_bridge.md) for the design.** The 2026-10-05
constraint eliminates most of the field: alternatives 2 and 5 run the project's tests under
FreeCAD's interpreter, and 3 moves the project's own pin to match it, so all three hand the choice
of Python to a CAD vendor.

**Decision**

Alternative 7: an adaptation library over both FreeCAD and OpenVSP, passing remote
object references across a process boundary. The rationale is the 2026-10-05 constraint recorded
below — the project chooses its own Python version on its own merits, and neither vendor's build
choice may dictate it — which eliminates alternatives 2, 3 and 5 outright, and the measurement
that 7 is both more expressive *and* faster than 6, at 0.9 ms per handle operation against 8.8 ms
per evaluated snippet.

**The design is [geometry_bridge.md](geometry_bridge.md)**, which is the authority for it. Twelve
probes were run against the prototype after this question was written, specifically to find
problems it had not raised; five were real gaps, and the design rules follow from those
measurements. The problem statement and the rejected alternatives are kept below as the record of
why, and are not the design.

**Rationale**

**Constraint, set 2026-10-05: the project chooses its own interpreter.** The project's Python
version is to be selected on the project's own merits — support lifetime, language features,
the ecosystem it needs — and not dictated by which CPython a CAD tool's binaries happen to have
been compiled against. FreeCAD's 3.11 and OpenVSP's 3.13 are both vendor build choices, each
revisable by its vendor at any release, and neither is a reason for the project to move. This is
a requirement on the answer, not one of the alternatives: it eliminates every option that runs
the project's own test suite under a vendor's interpreter, or that moves the project's pin to
match one.

**Caveats**

The library is infrastructure the project owns, and its own
failure mode is that a defect in the proxy presents as the vendor API appearing not to exist. Two
such defects were found while prototyping — one of them freed a live object, which is worse than a
leak — and both were caught only by tests written for the converse case. The design's verification
section exists because of that, and alternative 6 remains the documented fallback if the library
proves more than the project wants to maintain.

Whichever is chosen, the two guidelines passages quoted above should be corrected: the mechanism
is an ABI version lock, not an impossibility, and the two-tier split should be justified by its
real cost — OpenVSP's opposite pin, two dependency sets, and the expressiveness of a process
boundary — rather than by a claim that measurement contradicts.

**Where it is recorded**

[geometry_bridge.md](geometry_bridge.md), the design of the library.

### OQ-ARCH-23 — The port's unit regime — WITHDRAWN 2026-10-31

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Why withdrawn**

**Withdrawn as never open.** This question asked which unit regime the port should work in. That
was decided at the start of the project, and [general.md](../guidelines/general.md) records it:
the SI standard's own scope list names *the FreeCAD port (roadmap Phase 3)* as the place "the
standard actually lands across the geometry pipeline", and its conversion table lists
`m ↔ mm` at FreeCAD scripting as one of five boundaries. There was nothing left to choose.

**The measurement in the question was right, and the port is non-conforming.** `units.py`'s
single importer is a symptom: **46 of 79 port modules hold 173 module-level millimeter
constants**, and the parameters arrive from the OpenSCAD sweep's `derived_parameters()` in
millimeters, so the mm regime propagates through every argument and return value in the geometry
pipeline. What the question got wrong was its conclusion — that this is a regime to ratify rather
than a gap to close. [The unit boundary](#the-unit-boundary) now records the measurement, why the
OpenSCAD exemption does not reach the port (there the geometry layer is a separate language in a
generated file; here it is project Python with no file between it and the kernel), and where the
conversion belongs. Scheduled as IP-FC-158.

**A second error, and it is the one worth remembering.** The justification offered for calling
millimeters conforming was `units.py`'s own docstring, which asserts that "everything from the
FreeCAD API inward is millimeters and stays that way." That docstring is this project's code, not
its standard. **A module cannot grant itself an exemption from a guideline**, and a design
document that cites one as authority launders it into the authority. The standard is
[general.md](../guidelines/general.md); where a docstring disagrees with it, the docstring is the
thing to fix.

**Two things the question also ran together**, since conflating them is part of what produced it:

- *What unit a value is stored in.* This is what the standard governs — every variable, field,
  parameter, argument and return value, inward of the boundaries listed above.
- *What unit a number is written in.* This is presentation, and the guidelines already place it
  at a boundary of its own: *"Display, reports, drawings | out | m → whatever the reader needs."*
  A wall recorded as 0.600 mm in a design document, a station as `z` = -283.9951 mm, or a drawing
  dimensioned in millimeters because that is how a printed part is dimensioned, carries its unit
  with it and is complete and correct as written. None of those is a stored value and none of
  them states a regime. This question's suggestion that such figures might need "restating"
  described work that does not exist.

**One thing was left open and this question did not see it, which is OQ-ARCH-24.** The regime is
SI, the boundary is the kernel adapter, kernel-domain tolerances sit inside it by the same
reasoning the guidelines already apply to the FEM stack, and display is its own boundary — all of
that stands. What the withdrawal note originally said, that "what remains open about units is
nothing", was wrong: `tools/wall_measure` cannot import the conversion layer, because a committed
test asserts it depends on nothing outside numpy and the standard library, and converting it
therefore needs a decision about that property rather than a conversion. Found 2026-11-01 while
converting the port's consumers of it.

### OQ-ARCH-24 — How does `wall_measure` reach the unit standard, when it may not import the conversion layer? — RESOLVED 2026-11-02

**Problem**

**The subsystem.** `src/Fuselage/tools/wall_measure/` is the wall-thickness measurement
subsystem: 19 modules, 8 022 lines, 61 module-level numeric constants and 41 bare inline
dimensional literals (measured 2026-11-01). It holds the candidate wall measures, the five
pre-committed gates they were selected against, the corpus sweep, the ring-break scan, the
normal-distance measure and the synthetic truth fixtures. Thirty-eight of its 61 constants are
lengths, areas or angles in millimeters and degrees — `WALL_TOL = 0.01`, `SAMPLE_ARC = 0.20`,
`NOMINAL = 0.6`, `ALIGN_DEG = 30.0`, `truth.R_OUTER = 10.0` and so on.

**Why it cannot simply be converted.** `tests/test_wall_measure_sweep.py` asserts, as a committed
property with its reason recorded, that no module in the package imports anything outside
`numpy, json, os, re, sys, time, math, collections, itertools, functools`:

**Alternatives**

1. **Admit `freecad/units.py` to the allowlist.** `units.py` holds `MM_PER_M`, `M_PER_MM`,
   `MM2_PER_M2`, `MM3_PER_M3` and the four conversion functions, and imports only `math` — it has no
   FreeCAD import at all, which IP-FC-8 recorded as deliberate ("any interpreter can read it").
   Benefit: one import, no duplicated factor, and the allowlist's actual purpose — nothing that
   FreeCAD's embedded interpreter cannot load — is preserved, since `units.py` is pure Python.
   Drawback: it couples `tools/wall_measure` to a module under `freecad/`, which is a direction of
   dependency the tree does not otherwise have, and the allowlist stops being "numpy and the standard
   library" and becomes "numpy, the standard library, and one named project module", which is a weaker
   and more easily eroded statement.
2. **Move the conversion factors to a module both trees may import.** A new `src/Fuselage/units.py`
   (or `tools/units.py`) holding the factors, with `freecad/units.py` re-exporting them. Benefit: no
   cross-tree dependency and no duplicated literal. Drawback: a third file in the units story, and the
   project already has one conversion module whose docstring argues at length that there should be
   exactly one.
3. **Give `wall_measure` its own factor.** `MM_PER_M = 1000.0` declared locally, with a comment
   pointing at `freecad/units.py`. Benefit: no import, no allowlist change, no new file. Drawback: it
   is the duplication `units.py`'s own docstring singles out as the thing to avoid — it carefully
   explains why `tools/oml_export.MODEL_UNIT_MM` is *not* a duplicate, which this plainly would be.
4. **Declare the package's interface a boundary and convert at it.** Keep `wall_measure`
   millimeters throughout, and convert in each caller — one crossing per call, named. Benefit: no
   change to the package, its tests, its corpus or its published figures, all of which are millimeter
   figures today. Drawback: it leaves 8 022 lines of library code storing millimeters, which is what
   the standard forbids, and the 38 constants include design tolerances (`WALL_TOL`, the gate
   thresholds) that are project figures rather than kernel ones.
5. **Convert the package and relax the allowlist test to a narrower assertion.** Replace "nothing
   outside numpy and the stdlib" with the property it is actually protecting — "importable under
   FreeCAD's embedded interpreter" — asserted by importing the package under `freecadcmd` in `check_*`
   rather than by inspecting import statements. Benefit: the test then checks the real requirement
   instead of a proxy for it, and the conversion needs no exemption at all. Drawback: the proxy is
   cheap and runs in the pytest tier.

**Recommendation**

**Alternative 1, and if the cross-tree direction is unwanted, alternative 2.** The allowlist exists
to keep the package loadable under FreeCAD's embedded Python, and `freecad/units.py` is loadable
under any Python — admitting it costs the allowlist's purpose nothing while removing the whole
obstacle. Alternative 3 duplicates the project's only length factor, which `units.py` argues
against by name.

**Decision**

**Resolution: alternative 1 — `freecad/units.py` is admitted to the allowlist.** The project owner authorized
completing the unit repair on 2026-11-02. `tools/wall_measure` now imports `units`, which holds
`MM_PER_M`, `M_PER_MM`, `MM2_PER_M2`, `MM3_PER_M3` and the four conversion functions and imports
only `math`. There is no new file, no duplicated factor, and exactly one definition of the
project's only length factor.

**Both of this alternative's premises were checked before acting, and both moved.**

- Its stated drawback — that a `tools/` to `freecad/` dependency is "a direction of dependency the
  tree does not otherwise have" — is **false**. 13 modules under `tools/` already reach into
  `freecad/`, among them `freecad_render.py`, which computes a `FREECAD_DIR` for exactly that
  purpose. The objection was overstated and decides nothing.
- Its stated prerequisite — that `freecad/` be on `sys.path` wherever `wall_measure` is imported
  — **was not met**, and in two places rather than the one the question guessed.
  `pyproject.toml` set `pythonpath = ["src/Fuselage/tools"]` and no test added `freecad/`, which
  covers about twenty `test_wall_measure_*` files; and `run_input_screen.py` inserts only
  `tools/`. Both are now fixed, one line each.

**Widening the test path is safe, and that is measured rather than assumed.** The two directories
share **no module name at all** — 124 modules in `freecad/`, 46 in `tools/`, zero collisions — so
adding `freecad/` to `pythonpath` shadows nothing in either direction. Being on `sys.path` is not
importing: the `freecad/` modules that import FreeCAD at module level are no more reachable by
accident than any other module in the tree.

**Rationale**

**Alternative 2 was adopted first and then withdrawn, on the same day, which is worth recording.**
Moving the factors to a `tools/units.py` with `freecad/units.py` re-exporting them was chosen on an
unmeasured assumption that widening the test path was expensive. It is not, and alternative 2 turns
out to carry a real defect the question did not see: `si.py` is imported by nearly every module in
`freecad/`, so a `units` that re-exported from `tools/` would require `tools/` on `sys.path` in
every one of those contexts — strictly more path surface than alternative 1 needs, in the opposite
direction. The collision count is what settled it.

Alternative 4 remains the one to avoid, for the reason recorded below: declaring the package's
interface a boundary would decide the question by renaming it.

**Caveats**

**One thing this question did not see, found 2026-11-02 while answering it.** `unit_regime.py`
enumerated with `os.listdir` rather than `os.walk` at all three sweep sites, so
`tools/wall_measure/` — a subdirectory — was never opened by any sweep. Its 19 modules were not
reported clean; they were not reported. Every "0 still stored in millimeters" reading taken before
that fix excluded the largest body of unconverted code in the project. The sweep is recursive now,
and IP-FC-167 carries the fix.

**Where it is recorded**

`freecad/units.py`, admitted to the allowlist.

### OQ-ARCH-25 — Where does the port's SI parameter layer sit? — RESOLVED 2026-11-07

**Posing not recovered**

The problem, alternatives and recommendation as decided were not recovered. Only the parts
below record this question.

**Decision**

**Resolution: alternative 3 — convert at the derivation.** `derived_parameters()` returns
meters; the parameter CSV read converts in; the `.scad` emission converts out; the exported JSON
is meters. Chosen on direct instruction, 2026-11-07, as the only one of the five alternatives satisfying the
three requirements he set the same day.

**The question was: where does the single millimeter-to-meter conversion sit?** Five
alternatives differed on that one axis and nothing else — none changed any geometry. Traced
on one real value, `panel_thickness` for the `3/16in` panel variant, 4.7625 mm = 0.0047625 m:

| | CSV column | `derived_parameters()` | exported JSON | sheet cell | geometry module |
| --- | --- | --- | --- | --- | --- |
| *Before* | mm | mm | mm | mm | mixed — `Params` is SI, sheet readers are mm |
| 1 at the port's reader | mm | mm | mm | mm | m |
| 2 at the file | mm | mm | m | mm | m |
| **3 at the derivation — CHOSEN** | mm | **m** | **m** | mm | m |
| 4 a second derivation in SI | mm | mm and a second one in m | mm | mm | m |
| 5 declare the inflow exempt | mm | mm | mm | mm | mm |

*(An earlier revision of this table omitted row 5 while the list below numbered five
alternatives. The row is restored here; alternative 5 is the one in which nothing converts
anywhere.)*

**Rationale**

**The requirements, and what each eliminated.**

- **R1** — *"The derivation of parameters should be implemented only once whether they come
  from millimeters, imperial, or some other source."* Eliminates **4** only: two
  implementations of one derivation, distinguished solely by their inputs' unit. It does not
  constrain which unit the single derivation computes in, so 1, 2, 3 and 5 all survived it.
- **R2** — *"`derived_parameters()` should operate in the project's standard units."*
  Eliminates **1, 2 and 5**, which all leave the derivation computing in millimeters.
- **R3** — *"`derived_parameters()` should operate in meters and the exported JSON should be
  in meters."* Confirms **3** rather than narrowing further, since its row already has the
  export in meters: once the derivation is SI the export writes what it is handed.

**This carries no reversal of the OpenSCAD exemption, and an earlier draft of this question was
wrong to say it did.** On direct instruction, 2026-11-07: *"I did not tell you that all code that was associated
with the OpenSCAD had to operate internally in mm. I meant the OpenSCAD files themselves needed
to remain in mm so that the implementation remained traceable back to my original design."* The
exempt artifacts are therefore the **`.scad` sources, the parameter axis CSVs as populated, and
the exported meshes** — all unchanged by this decision. Alternative 3 is what the standard's
own file-interface table already prescribes: *"Reading a parameter CSV or shape JSON | in |
Declared unit to m, rad"* and *"Emitting `.scad` source | out | m to mm, rad to deg"*.

**What general.md needs is a wording fix, not an amendment.** Its rules are written wider than
that intent — *"Never convert existing sweep code to SI"* and *"New code that consumes the
sweep's output converts mm to m at its own boundary … rather than reaching in and changing
the source"* — which read as covering `derived_parameters()`, Python rather than a `.scad`
file. The fix names the protected artifacts instead of "sweep code". **It also closes a standing
contradiction rather than opening one:** `unit_regime.json` declares 13 modules `presentation`
and 16 `external`, and `fuselage_variants` is neither, so it falls to the default `si` regime
with an inline ceiling reading *"not yet converted (IP-FC-160)"*. The audit has classified this
module as SI-with-a-backlog since 2026-11-01; only the guideline's prose disagreed.

**The gate is byte-identity, not a tolerance.** Because the exemption's purpose is that the
`.scad` implementation stays checkable against the original design, the test is that the emitted
`.scad` is unchanged byte for byte. The sweep's `--resume` staleness key hashes the definition
file, so anything less marks all 576 parts stale.

**Measured 2026-11-07 — and the conclusion drawn here was wrong. Byte-identity is not
reachable. See OQ-ARCH-26.** The survey itself stands and its result is unchanged: every variant
of both bulkhead families was resolved through `export_parameters.resolve` and every numeric
field of every table round-tripped, **576 variants resolved (1 408 combinations refused), 20 520
numeric fields checked, 0 failed an exact round trip.** A hand-picked sample was run first and
passed, which is not a survey; that was the survey.

What it measured was the *inflow*: whether an input value survives millimeters → meters →
millimeters unchanged. It does. What it did not measure is the *derivation* — the arithmetic
between the input and the emitted number — and that is where the emitted digits are decided.
`2 · √U · 0.0006 · 1000` and `2 · √U · 0.6` are not the same expression in floating point.
Measured the second way on 2026-11-07, 523 of the 544 parts change text. The reasoning error was
treating a round trip of the inputs as a round trip of the output, which is the same shape of
mistake as the hand-picked sample: a real measurement answering a narrower question than the
claim it was used for. The field-by-field comparison through `mm_to_m` and the first ported part measured
against its baseline remain as cross-checks, and they are what finally feed
`units.bbox_m_matches_mm`, dead code today because `check_si.py` exercises it only on a
constructed box.

**Caveats**

**Two constraints attach to the choice.**

1. **The `units` guard lands before the exported JSON's unit changes.** `export_parameters.py`
   already writes `'units': 'mm and degrees, as the OpenSCAD path uses them'` into every
   document and **nothing reads it** — advisory text, not a checked field. Four readers
   bypass `freecad/parameters.py` and `json.load` the document themselves (`build_part.py`,
   `build_sheet.py` twice, `check_bay_interchange.py`), as does
   `tests/test_export_parameters.py`. Done in the other order, the first stale millimeter file
   left in a scratch tree seeds a sheet 1000x wrong with no error.
2. **The sheet cell stays millimeters.** FreeCAD evaluates a `Spreadsheet::Sheet` cell as a
   millimeter quantity, so the seed converts m to mm on the way in, exactly as
   `cowl_tree._CowlShell.execute` already converts `si.m(obj.Inset)` on the way out.

**One question this does not decide.** Whether the sheet itself should carry SI, by storing
parameters as `App::PropertyLength` or quantity-typed cells, which would remove the sheet
boundary rather than relocating the conversion. It is not an alternative to anything above —
one derivation sits behind it either way — and its prerequisite is a measurement nobody has
taken: whether a quantity-typed cell drives an expression identically to a float cell, under a
fresh build and under an edit-in-place recompute. Cheap on one real document. File it as its own
question if it is wanted as a decision.

**Where it is recorded**

**Unblocks IP-FC-159.**

### OQ-ARCH-26 — What is the gate on a change that moves the emitted `.scad`'s digits but not its geometry? — OPEN

**Problem**

This question is about a test, not about geometry: what check a change has to pass when it
changes the *text* of the generated OpenSCAD files without changing the parts they describe.
Some terms first.

- **The sweep** is `src/Fuselage/tools/fuselage_variants.py`. For each of the 544 parts it
  builds, it writes an OpenSCAD source file (`.scad`) that calls a geometry module with that
  part's numbers, for example `fuselage_corner(U = 0.5, bulkhead_thickness = 4, …)`.
- **`solid2`** is the Python library that writes those files. It writes every number with
  Python's `str()`: full precision, no rounding.
- A **double** is the 64-bit binary floating-point number Python uses for every non-integer.
  Most decimals, such as 0.6, have no exact binary form, so the stored double is the nearest
  one. Neighboring doubles near 1.8 are $2^{-52}\approx 2.22\times10^{-16}$ apart; that spacing
  is one **ULP** (unit in the last place) and it grows in proportion to the number's size.
- The **byte-identity gate** is the rule, written into
  [general.md](../guidelines/general.md) and [openscad.md](../guidelines/openscad.md) on
  2026-11-07, that a change upstream of the emitted files must leave every `.scad` file
  byte-for-byte unchanged, not merely equivalent.
- **IP-FC-159** is the plan item that moves `derived_parameters()`, the function that turns the
  CSV inputs into each part's numbers, from millimeters to meters (SI), so that the FreeCAD
  port receives SI values. [OQ-ARCH-25](#open-questions) decided how, and named byte-identity
  as its gate, believing it reachable.
- **R1** is a requirement set by direct instruction on 2026-11-08 and quoted in the Evidence
  below: values that are meant to be whole millimeters or simple fractions must not enter
  the verification records carrying tiny floating-point errors.
- The **staleness key** is the hash of each definition file that the sweep's `--resume`
  option uses to decide which parts must be rebuilt.

**The finding.** Byte-identity is not reachable for IP-FC-159. Measured 2026-11-07 over every
variant of the three non-cowl sweeps, by running the real `derived_parameters()` twice, once as
it stands and once with every length constant, length CSV column and printer setting at its
meter value: **523 of 544 parts, 96.1 %, would have their file text change.** The earlier
survey that called it reachable checked something else: that each *input* survives
millimeters → meters → millimeters, which all 20,520 fields do. It did not check the
*derivation*, which is what decides the written digits. The figure shows the two mechanisms.

![the two ways a unit change moves the written digits](img/arch_oq/scad_digits.svg)

**Mechanism 1: a whole number of millimeters is not a whole number of meters.**
`bulkhead_size_variants.csv` holds `bulkhead_thickness` as `4`, `5`, `6`, `8`, `10`, `12` and
`16`, which pandas reads as integers, and `str(4)` is `4`. In meters the value is 0.004, a
double, and `str(0.004 * 1000)` is `4.0`. The integer type is lost in the conversion whatever
the arithmetic does. `fuselage_variants.py` already warns of this beside `load_constants`:
*"an int that becomes 100.0 changes the generated .scad text."* This accounts for
`bulkhead_thickness` in 412 parts, `panel_overlap` in 352, `cowl_flange_height` in 132,
`bolt_thickness` in 31, `boom_key_width` and `boom_key_height` in 27 each, and `panel_offset`
in 16. For the first valid corner the sweep reaches, this is the whole difference:

```
today   fuselage_corner(U = 0.5, bulkhead_thickness = 4,   … panel_overlap = 0,   …);
meters  fuselage_corner(U = 0.5, bulkhead_thickness = 4.0, … panel_overlap = 0.0, …);
```

**Mechanism 2: floating-point rounding depends on the order of operations.** Every arithmetic
step rounds its exact result to the nearest double. A worked example from the files on disk
today: `flange_thickness` is $3 \times 0.6$ mm (three extrusion widths of 0.6 mm). The
stored 0.6 is

$$
0.6 \rightarrow 0.59999999999999997780\ldots
\qquad
3 \times 0.59999999999999997780\ldots = 1.79999999999999993339\ldots
$$

The two nearest doubles are 1.79999999999999982236 (written `1.7999999999999998`) and
1.80000000000000004441 (written `1.8`). The exact product lies exactly halfway between them,
$2^{-53} \approx$ 1.1102230246251565e-16 from each. Binary floating point breaks such a tie
toward the double whose last bit is even, which here is the lower one, so the product rounds
down and the file says `flange_thickness = 1.7999999999999998`. Computing the same quantity through meters takes a
different path through the arithmetic and can land one ULP away. Over the whole corpus the
largest relative change is **2.368e-16, about 1.1 ULP**, and the largest absolute change is
**2.274e-13 mm**, on `corner.length` at $U$ = 4, where 1200.0 becomes 1200.0000000000002 (the
ULP at 1200 is $2^{10-52}$ = 2.27e-13). For scale, the tightest tolerance anywhere in the
project, `check_unread_rows.GEOMETRY_TOL_PER_U` at 1e-9 mm at $U$ = 1, is **4,400 times
larger**, and the 0.01 mm wall-thickness tolerance is **4.4e10 times larger**. The affected
names are `unit_length` in 152 parts, `unit_width` in 120, `web_width` in 120,
`flange_thickness` in 69, `greeble_thickness` and `greeble_nub_thickness` in 65 each,
`panel_offset` in 60, `boom_z_position`, `boom_diameter`, `boom_collet_thickness` and
`boom_key_web_width` in 57 each, `bolt_thickness` in 43, and `boom_y_position` in 38.

**No conversion formula avoids mechanism 2.** Six were measured over all 14,188 length
field-variant pairs. `m × 1000.0` and `float(Decimal(m) × 1000)` each mismatch 1,638;
`m ÷ 0.001` mismatches 904. The three rounding formulas, `round(m × 1000, 9)`,
`round(m × 1000, 12)` and `'%.12g'`, each mismatch 1,018, and in the opposite direction: they
write a cleaner number than today's file, `1.8` where the file says `1.7999999999999998`. The
digits on disk are a product of the order of operations, so nothing applied at the boundary
reproduces them.

**What R1 changed.** Under R1 those 1,018 "mismatches" are corrections, not failures. The
Evidence below shows 114 values in today's corpus are such rounding residue (all
`flange_thickness` and `plate_thickness`), that rounding every written value to 12
significant figures repairs all 114 and changes none of the exact values, and that this is
needed whether or not the units change. So alternative 3 is now required. **The decision left
open is only the gate**: rounding still changes the text of the parts that carry those 114
values, so the one-time change to the corpus has to be checked and recorded somehow, by
alternative 1 (a tolerance) or alternative 2 (a new frozen corpus with a reviewed list of
every change).

**What is at stake, and what is not.** No part changes shape: 1.1 ULP is far below every
stated tolerance, and OpenSCAD reads `4` and `4.0` as the same number. What changes is the
`.scad` text and with it the staleness key, so 523 parts are re-rendered and the comparison
against `variant_output_baseline` (the frozen OpenSCAD reference corpus) has to account for
them. IP-FC-159 is blocked until this is decided, because the byte-identity rule was written as
settled on 2026-11-07 and either it admits a stated exception or IP-FC-159 cannot proceed as
OQ-ARCH-25 decided.

*Re-posed 2026-12-25: rewritten to define its terms (double, ULP, the gate, IP-FC-159, R1, the
staleness key), draw both mechanisms, and work the 3 × 0.6 example through the binary values.
It also brings R1 and what it decided into the Problem, where the earlier text left it to the
Evidence. The alternatives, the recommendation and the measurements are unchanged.*

**Alternatives**

1. **Gate on geometric equivalence instead of byte-identity, for this change only.** Replace the
   test with: every emitted parameter agrees with its millimeter value to a relative 10⁻¹²
   (about 4 500 times the measured residue), and an integer rendered as a float is accepted.
   *Benefits.* IP-FC-159 lands as OQ-ARCH-25 decided it, and the gate still catches any real
   error, since a genuine mistake in this change is a factor of 1000 and not 10⁻¹⁶. *Drawbacks.*
   the exempt-artifact guarantee weakens from "did not move" to "moved within a bound", and the
   bound then needs maintaining; 523 definition files change with no ledger saying which or why.
   *Prerequisites.* none beyond what is already measured.

2. **Freeze a new emitted corpus, record the change as a reviewed ledger entry, and keep
   byte-identity as the standing rule against it.** Re-render the 523 parts once, enumerate them
   with the per-alias mechanism and magnitude, and gate every later change on byte-identity
   against the new corpus. *Benefits.* the rule keeps its strength for all future work and the
   one exception is written down rather than absorbed, which is the mechanism OQ-ARCH-15 already
   established for `variant_output_baseline` — *"differences are enumerated in a ledger and
   justified, not absorbed"*. *Drawbacks.* needs one full sweep, and a reviewed sign-off on the
   ledger before the corpus is adopted. *Prerequisites.* a full sweep, which is expensive and is
   the project owner's call to schedule.

3. **Round at the emission boundary and accept the one-time change.** **Required by R1, and
   the rule is 12 significant figures — `float('%.12g' % value_mm)` — not a decimal count.**
   *Benefits.* it is what R1 asks for; it repairs the 114 residue values the corpus carries
   today; and the emitted text stops being sensitive to the order of operations at all, so this
   class of churn cannot recur on any later refactor, including the `PartDesign::` move.
   *Drawbacks.* it does not meet byte-identity against the **current** corpus — it was measured
   missing 1 018 of 14 188, every one of them a residue value it corrects — so it still needs
   whichever of 1 or 2 is chosen for how that one-time change is recorded; and it puts a
   precision decision inside the emission path, where a reader has to know the rule to predict
   the file. *Prerequisites.* none remaining. An earlier revision of this alternative proposed
   `round(value_m × 1000, 9)` and called the precision "a new free parameter"; both are
   corrected below, and the decimal form was wrong rather than merely unchosen.

4. **Derive twice, so the OpenSCAD emission keeps millimeter arithmetic.** This is OQ-ARCH-25's
   alternative 4, eliminated there by R1 — *"the derivation of parameters should be implemented
   only once"*. *Benefits.* the only alternative under which the emitted `.scad` genuinely cannot
   move, since the arithmetic producing it is untouched. *Drawbacks.* it is the alternative a
   stated requirement already excluded, and it duplicates 149 lines whose two copies would have
   to be kept in agreement by hand. *Prerequisites.* reversing R1.

5. **Retire the generated `.scad` first, then convert.** OQ-ARCH-4 already decided the OpenSCAD
   path retires after IP-FC-13; bringing that forward removes the artifact the gate is about.
   *Benefits.* the conflict dissolves rather than being adjudicated, and no gate is needed.
   *Drawbacks.* the OpenSCAD path is still the comparison backend for the kinds that have no
   FreeCAD generator, and `compare_backends.py` and the `variant_output_baseline` ledger both
   rest on it, so retiring it early removes the port's own reference while the port is
   unfinished. *Prerequisites.* an inventory of which kinds still have no FreeCAD generator, and
   of what loses its reference.

6. **Hold IP-FC-159 until the OpenSCAD path retires on its own schedule.** Change nothing; leave
   `derived_parameters()` in millimeters and let the conversion happen when there is no `.scad`
   to keep identical. *Benefits.* no rule is weakened and no corpus is re-rendered. *Drawbacks.*
   the port's parameter inflow stays millimeters for the duration, which is the conformance gap
   OQ-ARCH-23 recorded and IP-FC-158 was scheduled to close; every module downstream keeps
   converting at its own edge in the meantime, which is the arrangement `si.py`'s own docstring
   argues against. *Prerequisites.* a date for the OpenSCAD retirement, which does not exist
   today.

**Recommendation**

**Alternative 3 is now required, so the live question is 2 against 1 for the gate — and the
recommendation stays 2.** It is alternative 1 with the project's own ledger discipline attached, and the
discipline is what makes the difference: the reason to prefer it is not that the numbers are
smaller but that 523 changed files become a reviewed, enumerated, explained event instead of a
quiet weakening of a rule that was written three days earlier. OQ-ARCH-15 settled this exact
trade for `variant_output_baseline` and settled it that way.

The measurements support it on substance as well. Both mechanisms are understood, both are
bounded, and both are inherent rather than incidental — mechanism 1 is a fact about integers and
mechanism 2 a fact about floating-point ordering, so neither can be engineered away by a better
implementation. A gate that cannot be met by any correct implementation is not protecting
anything; it is only deferring the change.

**Alternative 3 is taken alongside it, and is no longer a separate call** — R1 requires it. An
earlier revision of this recommendation called it "worth taking in addition to 2 … and that is a
separate call", costing "one new free parameter, the decimal count". Both are superseded: the
choice is made, the rule is 12 significant figures, and the decimal form it proposed was wrong
for a mixed-unit corpus rather than merely unchosen.

Its value beyond R1 is still forward-looking, and that part stands: the same churn arrives again
at the `PartDesign::` move and at any later refactor that reorders this arithmetic, and a rounded
emission is the only option here that makes the `.scad` text stable under reordering rather than
re-baselined once.

**Taking 2 and 3 together also settles what the new baseline should contain**, which neither
settles alone. The corpus is re-rendered once, and the ledger entry records two separate things
rather than one: the parts whose text moved because the derivation changed unit, and the 114
values that were repaired from residue to the decimal the design intends. The second group is a
correction the project would want recorded even on its own, and merging it into "the unit change
churned everything" would hide it.

Alternative 6 is the one to take if the OpenSCAD retirement is nearer than it looks, since it
spends nothing. That depends on a date this document does not have. **R1 weakens it, though, and
did not before:** holding IP-FC-159 leaves the 114 residue values as reference values for however
long the hold lasts, and they are not a consequence of the conversion.

**Evidence**

*2026-11-08.* **R1, and what it eliminates, set on direct instruction.**

> *"Most if not all of the parameter values are intentionally either whole number millimeter
> values or are some small denominator fraction of an integer value. I would prefer that values
> that have small epsilon offsets not become reference values in the verification."*

**The premise is correct, and checking it found that the defect it describes is already in the
corpus.** Every value the sweep emits was classified across all seven part kinds — the three
bulkhead families and the four cowl kinds — 9 800 non-zero lengths in all:

| class | instances | distinct | what it is |
| --- | --- | --- | --- |
| exact short decimal | 9 320 | 250 | the design intent R1 describes |
| **epsilon residue over a short decimal** | **114** | **7** | **already reference values on disk** |
| genuinely irrational | 466 | 16 | `greeble_thickness`, `greeble_nub_thickness` |

The exact values need at most **five decimal places**, and the value that needs all five is
`panel_thickness = 0.79375` mm — 1/32 inch exactly, which is precisely the "small denominator
fraction of an integer value" R1 names. 4 645 of them are whole millimeters.

**The 114 residue values have nothing to do with units, and that is the finding.** They are
`flange_thickness` and `plate_thickness`, both computed as an exact integer count times a
printer dimension: `ceil(n·U) · extrusion_width` and `ceil(plate_layers·U) · layer_height`.
Neither 0.6 nor 0.2 is representable in binary, so `3 × 0.6` is `1.7999999999999998` and
`3 × 0.2` is `0.6000000000000001`. All seven:

| alias | on disk today | the design means | parts |
| --- | --- | --- | --- |
| `flange_thickness` | 1.7999999999999998 | 1.8 | 27 |
| `plate_thickness` | 1.2000000000000002 | 1.2 | 23 |
| `plate_thickness` | 0.6000000000000001 | 0.6 | 20 |
| `plate_thickness` | 2.4000000000000004 | 2.4 | 20 |
| `flange_thickness` | 3.5999999999999996 | 3.6 | 20 |
| `flange_thickness` | 5.3999999999999995 | 5.4 | 2 |
| `flange_thickness` | 7.199999999999999 | 7.2 | 2 |

So R1 is not a constraint on how IP-FC-159 is done. **It is a defect report against the corpus as
it stands**, and it would be worth acting on if IP-FC-159 never happened.

**One family is genuinely irrational, so "emit a clean value" cannot mean "emit the exact
value".** `greeble_thickness` is `max(2·√U·w, 2·w)` — the greeble wall scales in extrusions
rather than as a fraction of the airframe (`derived_parameters`'s own note) — and a square root
has no decimal form at any precision. 466 instances, 16 distinct values, two aliases. For these
the rule is a statement about displayed precision, not about recovering an intended number.

**The rule is 12 significant figures, and it has to be significant figures rather than decimal
places.** Both were measured over every emitted value:

| rule | exact values changed | residue repaired | largest shift to an irrational value |
| --- | --- | --- | --- |
| 5 decimal places | 0 | 114 of 114 | 3.846 × 10⁻⁶ mm |
| **12 significant figures** | **0** | **114 of 114** | **2.653 × 10⁻¹² mm** |

Both satisfy R1. Significant figures are preferred on two counts. The shift it costs the
irrational family is six orders smaller, 2.7 picometers against 3.8 nanometers. And **a decimal
count means different physical resolution in different units, and this corpus is mixed**: the
cowl kinds emit `oml_length_m`, `oml_offset_x_m` and `oml_scale_m_per_mm` in *meters* beside
millimeter lengths and dimensionless fractions of `unit_width`. Five decimals is 10 nm on a
millimeter field and 0.01 mm on a meter one — exactly `WALL_TOL`. Today's meter-valued fields
(0.05, 0.1, −0.25, 0.0, 0.001) are all short enough that a 5-decimal grid happens to be exact for
them, which is luck and not design. Significant figures have no such dependence.

**What R1 eliminates, and what it does not.**

- **Eliminates 4 and 6 outright.** Both leave the derivation in millimeters, which is where the
  114 residue values are produced. Alternative 4 was already excluded by OQ-ARCH-25's R1; this is
  a second, independent reason.
- **Eliminates 1 and 2 as *complete* answers.** Each decides what the gate is and neither cleans
  a value, so on its own either one freezes `1.7999999999999998` into the corpus as a reference —
  1 by accepting it within a tolerance, 2 by re-rendering it unchanged into a new frozen baseline.
- **Makes 3 necessary**, as the only alternative that acts on the values themselves.
- **Leaves the gate open, between 1 and 2.** Rounding changes the emitted text of the parts
  carrying those 114 values whether or not the units move, so there is still a one-time corpus
  change to account for, and R1 does not say how to record it. That is the remaining decision.
- **Alternative 5 is untouched by R1** and remains independent: if the generated `.scad` retires,
  there is no verification corpus to keep clean.

**A reversal worth recording.** The six-operator measurement of 2026-11-07 included `'%.12g'` and
scored it a failure, "missing 1 018 of 14 188 **in the opposite direction** … producing a cleaner
number than the millimeter path's own". That is the same measurement, and under R1 those 1 018 are
not misses. They are the corrections R1 asks for. Nothing about the arithmetic changed; the gate
it was being judged against did.

## References

- [roadmap.md](../roadmap.md) — Phase 3 objectives and exit criteria
- [corner.md](../design/corner.md) — corner design authority; OQ-DES-C3 on the coupling
- [bulkhead.md](../design/bulkhead.md) — bulkhead design authority; the greeble as a
  positive post formed by cutting with `corner_end()`
- [geometry_refactor.md](../implementation/geometry_refactor.md) — Phase 2 plan; OQ-GEO-1
  on why the parameter groups were built in Python
- [general.md](../guidelines/general.md) — units standard and the OpenSCAD exemption
- [python.md](../guidelines/python.md) — dataclass conventions the ported code follows
- [fuselage_folder_summary.md](../../src/Fuselage/docs/fuselage_folder_summary.md) — how
  the current sweep is driven
