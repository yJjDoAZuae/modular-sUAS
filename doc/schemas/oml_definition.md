# OML definition file — Schema

**Owning module:** [OML](../design/oml.md)
**File on disk:** one per shape, `src/Fuselage/oml/<shape>.toml`. The nose and tail are written by
importing today's model ([oml.md §4](../design/oml.md#4-import-from-openvsp--4)).
**Read by:** `read()` in [`oml/definition.py`](../../src/Fuselage/tools/oml/definition.py)

One file defines one shape as a list of segments, each one loft: its stations, each station's
cross-section and loft controls, and the planes it is symmetric about; or one of OpenVSP's other
bodies, which has no stations, by its own parameters. A shape of one loft, as
today's nose and tail are, is a list of one. It is the shape's primary encoding, written by hand or by an
import, and read by the FreeCAD builder and the export
([oml.md §2.3](../design/oml.md#23-the-definition-file)). It is TOML, read with the standard
library's `tomllib`.

**Units.** SI throughout, in the file as in the code: every dimensional key names its unit by
suffix (`_m`, `_rad`), and no conversion happens on reading. Keys with no suffix are
dimensionless. OpenVSP's model unit is fixed at 1 m, so lengths carry over unchanged; OpenVSP's
angles are in degrees, and the import and export convert them.

**Frame.** The body axis is $x$, increasing from the first station to the last. A section's
`right` side faces $+y$ and its `top` side $+z$, as OpenVSP places a `FuselageGeom`'s sections.
A section's four sides are named as OpenVSP names them: `right` (its $t$ = 0 side), `bottom`
($t$ = 1), `left` ($t$ = 2) and `top` ($t$ = 3). The four corners between them are `bottom_right`,
`bottom_left`, `top_left` and `top_right`.

---

## Keys

### The file

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `format` | integer | — | `= 1` | Version of this layout; a reader refuses one it does not know |
| `name` | string | — | Non-empty | The shape's name |
| `limits` | table | — | Optional | Shape-wide limits on spiral corners, below |
| `segment` | array of tables | — | At least 1 | The segments, below |

No other key is read at the top of the file: a station, a mirror plane or a tessellation belongs to
a segment, and one written outside a segment is refused, naming the key. There is no one-loft form
without a `[[segment]]`.

### `[[segment]]`

One loft, and one OpenVSP fuselage component
([oml.md §2.1](../design/oml.md#21-what-it-holds)); or, where it holds a table named after a kind,
that kind of OpenVSP body, which has no stations
([oml.md §3.11](../design/oml.md#311-other-openvsp-bodies)). A segment holds exactly one of
`station` and a kind table: holding both, or neither, is refused, naming the segment. The kinds
so far are the pod, `[segment.pod]`, the ellipsoid, `[segment.ellipsoid]`, the Cobra,
`[segment.cobra]`, and the revolved cross-section, `[segment.revolved]`. A stack keeps its stations and adds the table
`[segment.stack]`, which says how each is placed. Several segments are fused into one solid
where they overlap along the body ([oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored)),
and the import and export carry each as a component of its name. Segments that do not meet are
kept as one compound of separate solids (oml.md §3.2); the rendered views take one segment, and the cowls one
segment without copies (cowl.md OQ-DES-CW44).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `name` | string | — | Non-empty; unique among segments | How errors refer to the segment; the export names the OpenVSP component after it |
| `location_m` | array of 3 floats | m | Optional, default `[0.0, 0.0, 0.0]`; written only when not the default | Where the segment's origin sits, in its parent's frame or, without a parent, the model's ([oml.md §2.1](../design/oml.md#21-what-it-holds)). OpenVSP's `X_Rel_Location`, `Y_Rel_Location`, `Z_Rel_Location` |
| `rotation_rad` | array of 3 floats | rad | Optional, default `[0.0, 0.0, 0.0]`; written only when not the default | The segment's turn about its own origin, before it is moved: about the fixed $z$ axis by the third angle first, then $y$ by the second, then $x$ by the first, each right-handed. OpenVSP's `X_Rel_Rotation`, `Y_Rel_Rotation`, `Z_Rel_Rotation`, which are in degrees and converted at the file boundary |
| `parent` | string | — | Optional; the `name` of another segment of this definition; no chain of parents loops | The segment whose frame `location_m` and `rotation_rad` are given in. The segment moves with its parent, as an OpenVSP child component attached to its parent in translation and rotation both |
| `round` | boolean | — | Optional, default `false`; `true` only where the stations are a round run, below; refused in a segment of a kind | A round run of circles ([oml.md §3.9](../design/oml.md#39-bodies-of-revolution)): the same surface as the loft, built by revolving its outline on one side of the axis. Not written to OpenVSP, which takes the stations as a fuselage; the import sets it wherever the stations qualify |
| `tessellation` | table | — | Required | The analysis tessellation OpenVSP facets the segment with, below |
| `mirror_plane` | array of tables | — | At least 0 | The planes the segment is symmetric about, below |
| `copies` | table | — | Optional; left out for no copies | OpenVSP's copies of the segment in planes and about an axis, below |
| `station` | array of tables | — | At least 2; not with a kind table | The stations, in order along the segment, below |
| `pod` | table | — | Not with `station` or another kind | The segment is OpenVSP's pod, below |
| `ellipsoid` | table | — | Not with `station` or another kind | The segment is OpenVSP's ellipsoid, below |
| `cobra` | table | — | Not with `station` or another kind | The segment is OpenVSP's Cobra, below |
| `revolved` | table | — | Not with `station` or another kind | The segment is one cross-section swept around its axis, below |
| `stack` | table | — | Optional; only with `station`; not with `round` or a kind table | The segment is OpenVSP's stack: each station is placed from the one before, below |

### `limits`

Read only when a station has a spiral-transition section ([oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle)).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `min_corner_radius_m` | float | m | > 0 | R_min: a spiral corner with a smaller arc radius is refused |
| `max_setback_m` | float | m | > 0 | T_max: a spiral corner whose setback T(Θ) exceeds it is refused |

### `[segment.pod]`

OpenVSP's pod ([oml.md §3.11](../design/oml.md#311-other-openvsp-bodies)): a body of revolution
along $+x$ from the segment's origin, its outline the two cubic Bézier spans OpenVSP's
`PodGeom.cpp` defines, both ends points on the axis. It is placed as every segment is, takes mirror
planes and copies, and is read and written as OpenVSP's `POD` component. A pod is symmetric about
every plane through its axis, so no mirror plane is refused for its symmetry.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `length_m` | float | m | > 0 | The pod's length, along $+x$ from its origin (OpenVSP's `Length`) |
| `fineness_ratio` | float | — | ∈ [1, 1000], OpenVSP's range | The length over the largest **radius**, as OpenVSP defines it, not over the diameter as the term usually means: a pod 4 m long of fineness 5 is 1.6 m across (OpenVSP's `FineRatio`) |

### `[segment.ellipsoid]`

OpenVSP's ellipsoid ([oml.md §3.11](../design/oml.md#311-other-openvsp-bodies)): along $+x$
from the segment's origin to twice its $x$ radius, centered on the axis, built exactly as a
sphere scaled by its three radii and read and written as OpenVSP's `ELLIPSOID` component. It is
symmetric about $y = 0$ and $z = 0$, and about every plane through its axis only where its $y$
and $z$ radii are equal; a mirror plane it is not symmetric about is refused, naming the plane.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `radii_m` | array of 3 floats | m | Each > 0 | The radii along $x$, $y$ and $z$ (OpenVSP's `A_Radius`, `B_Radius`, `C_Radius`) |

### `[segment.cobra]`

OpenVSP's Cobra ([oml.md §3.11](../design/oml.md#311-other-openvsp-bodies)): along $+x$ from its
tip at the segment's origin to its flat aft face at the nose length plus the aft length. Its
sections are superellipses above and below $z = 0$ whose half-width and half-heights follow three
outlines, each a superellipse nose joined to a straight line to the aft section; the formula is
oml.md §3.11's. It is read and written as OpenVSP's `COBRA` component, its `NoseULSymm` and
`AftULSymm` cleared so that the lower values hold. Every key is required. It is symmetric about
$y = 0$; about $z = 0$ only where its upper and lower radii and exponents are equal; about
$y = \pm z$ only where its half-widths equal those; and about another plane through its axis only
where, besides, every exponent is 2. A mirror plane it is not symmetric about is refused, naming
the plane. Its FreeCAD solid is not built yet (oml.md §3.11).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `nose_x_radius_m` | float | m | > 0 | The nose's length, from the tip to its top (`XradN`) |
| `x_power` | float | — | ∈ [1, 10] | The outlines' nose exponent (`PowX`) |
| `nose_y_radius_m` | float | m | ≥ 0 | The half-width at the nose's top (`YradN`); 0 makes the plan outline a line from the tip |
| `nose_upper_radius_m` | float | m | ≥ 0 | The upper half-height there (`ZradNU`) |
| `nose_lower_radius_m` | float | m | ≥ 0 | The lower half-height there (`ZradNL`) |
| `nose_upper_power` | float | — | ∈ [1, 10] | The nose sections' exponent above $z = 0$ (`PowNU`) |
| `nose_lower_power` | float | — | ∈ [1, 10] | Their exponent below $z = 0$ (`PowNL`) |
| `aft_length_m` | float | m | > 0 | The aft body's length, from the nose's top to the aft section (`XlenA`) |
| `aft_y_radius_m` | float | m | ≥ 0 | The aft section's half-width (`YradA`) |
| `aft_upper_radius_m` | float | m | ≥ 0 | Its upper half-height (`ZradAU`) |
| `aft_lower_radius_m` | float | m | ≥ 0 | Its lower half-height (`ZradAL`) |
| `aft_upper_power` | float | — | ∈ [1, 10] | Its exponent above $z = 0$ (`PowAU`) |
| `aft_lower_power` | float | — | ∈ [1, 10] | Its exponent below $z = 0$ (`PowAL`) |

Every bound is OpenVSP's: it holds no exponent below 1 or above 10, crashes at a nose length of 0
and fails at an aft length of 0. An exponent of 1 makes a section or an outline straight lines that
meet at a corner on each axis.

### `[segment.revolved]`

A revolved cross-section, OpenVSP's body of revolution
([oml.md §3.9](../design/oml.md#39-bodies-of-revolution)): one section in a plane through the axis,
its width along $+x$ with the left-hand edge of its box at the segment's origin, swept around the
axis. It is round about its axis, so no mirror plane is refused for its symmetry. A section that
meets or crosses the axis anywhere but at a half's two ends is refused when the body is built, not
when the file is read (oml.md OQ-DES-OML80).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `mode` | string | — | `"upper"`, `"lower"` or `"flow_through"` | Which part of the section is swept: the half above its horizontal center line, which lies on the axis, the half below it, or all of it, held off the axis (OpenVSP's `Mode`) |
| `diameter_m` | float | m | ≥ 0; required in the `flow_through` mode, refused in the others | The ring's diameter, across the axis between the middles of the section's left-hand edge (OpenVSP's `Diameter`) |
| `angle_rad` | float | rad | ∈ [−π, π]; optional, default 0; refused outside the `flow_through` mode | The section's tilt about the middle of its left-hand edge, positive turning its far end toward the axis (OpenVSP's `Angle`, in degrees) |
| `section` | table | — | Required | The section, with the keys of a station's section below, all of them held: no mirror plane or symmetry leaves any out. A `point` is refused, and an airfoil is taken, with the keys below |

### `[segment.revolved.section]` and `[segment.station.section]`: the airfoils

A revolved cross-section takes every type of `[segment.station.section]` below but the `point`, and
the airfoils listed here ([oml.md §3.10](../design/oml.md#310-airfoil-sections)), each written to
and read from OpenVSP's type of the same name. There an airfoil lies along its chord with its leading
edge at the segment's origin. A loft's station takes the same airfoils with the same keys. There the chord lies along $y$, centered on the
station, with the trailing edge at the right ([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean)).

At a station, a mirror plane or the station's own symmetry is refused unless the airfoil is symmetric about it: $z = 0$ where its two surfaces are alike, $y = 0$ for a `biconvex`, or
for a `wedge` whose front and rear are alike, and no other. With $z = 0$ given, the lower surface is the upper one's image, so a `cst_airfoil` leaves out `lower`, and a `wedge` leaves out
`lower_position` and `lower_flat` and lists only its upper corners in `corner_t`.

Every airfoil holds these two keys:

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `chord_m` | float | m | > 0 | The chord (OpenVSP's `Chord`) |
| `inverted` | boolean | — | Optional, default `false` | The airfoil turned upside down (OpenVSP's `Invert`) |

Every position, thickness and height below is a fraction of the chord.

**`naca_4_digit`, `naca_5_digit`, `naca_16_series`.** The 4-digit and 5-digit forms have the same
thickness; they differ in their mean lines.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `thickness` | float | — | ∈ (0, 1] | The greatest thickness (OpenVSP's `ThickChord`) |
| `sharp_trailing_edge` | boolean | — | Required | `false` is the NACA reports' trailing edge, which has a thickness; `true` is OpenVSP's form closed to a point there (OpenVSP's `SharpTE`) |

**`naca_4_digit_modified`, `naca_5_digit_modified`** hold the two keys above and:

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `thickness_position` | float | — | ∈ [0.2, 0.6] | Where the greatest thickness is (OpenVSP's `ThickLoc`). At 0.2, 0.3, 0.4, 0.5 and 0.6 the form is the reports'; elsewhere the slope at its trailing edge is OpenVSP's fit |
| `leading_edge_index` | float | — | ∈ [0, 9] | The reports' index of the nose radius, 6 for the 4-digit form's own and 0 for a sharp nose (OpenVSP's `LERadIndx`). Between whole numbers the radius is OpenVSP's |

**The mean line** that cambers each of these is set by keys that depend on the form. All are
optional, and left out the section is symmetric:

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `camber` | float | — | ∈ [0, 0.09); the two 4-digit forms only | The mean line's greatest height (OpenVSP's `Camber`). OpenVSP draws no camber at 0.09 itself |
| `lift_coefficient` | float | — | ∈ [0, 1]; the two 5-digit forms and the 16-series only | The lift coefficient the mean line is designed for, 0.3 for a 230 line (OpenVSP's `IdealCl`) |
| `camber_position` | float | — | Required where `camber`, or a 5-digit form's `lift_coefficient`, is above 0, and refused elsewhere. ∈ [0.1, 0.9] for a 4-digit form; ∈ (0, 0.42265), up to $1 - \sqrt{1/3}$, for a 5-digit one | Where the mean line is highest, 0.15 for a 230 line (OpenVSP's `CamberLoc`) |

A cambered section is fitted to its formula within the limits of
[oml.md §3.5](../design/oml.md#35-approximated-cross-sections--the-superellipse). Two kinds are read and
carried to and from OpenVSP, and refused when the body is built: a cambered `naca_16_series`
([OQ-DES-OML84](../design/oml.md#open-questions)), and a 4-digit form whose mean line turns too
sharply where it is highest ([OQ-DES-OML85](../design/oml.md#open-questions)).

A NACA section whose values the NACA reports do not cover, a sharp trailing edge among them, is
written with a comment above it for each such value, beginning `# OpenVSP's, not NACA's:`.

**`naca_6_series`.** Its ordinates are computed and then joined by the curve named here.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `series` | string | — | `"63"`, `"64"`, `"65"`, `"66"`, `"67"`, `"63A"`, `"64A"` or `"65A"` | The family (OpenVSP's `Series`) |
| `thickness` | float | — | ∈ (0, 0.5] | The greatest thickness (OpenVSP's `ThickChord`) |
| `lift_coefficient` | float | — | ∈ [0, 2] | The design lift coefficient, which sets the camber; 0 is symmetric (OpenVSP's `IdealCl`) |
| `uniform_load_to` | float | — | ∈ [0, 1]; required, and refused in a 6A series | How far behind the leading edge the mean line's load stays uniform, the NACA's $a$ (OpenVSP's `A`). A 6A series has one mean line, the NACA's own |
| `curve` | string | — | `"openvsp"`, `"spline"`, `"fairing"` or `"cst"`; required | The curve through the computed points ([oml.md §3.10](../design/oml.md#310-airfoil-sections)) |
| `distance` | float | — | ∈ (0, 1]; required with the `fairing`, refused with any other curve | How far the fairing may pass from a point |
| `degree` | integer | — | ∈ [2, 11]; required with the `cst` curve, refused with any other | The degree of the CST fit |

OpenVSP draws its 6-series with its own curve and has no parameter for another, so an airfoil read
from OpenVSP has `curve = "openvsp"` whatever it was exported with. A cambered 6A series is read and
carried to and from OpenVSP, and refused when the body is built
([OQ-DES-OML81](../design/oml.md#open-questions)).

**`cst_airfoil`.** Each surface's height is $\sqrt{x}\,(1 - x)$ times the sum of its coefficients, each with
its Bernstein polynomial in $x$, the distance behind the leading edge.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `upper` | array of floats | — | 3 to 31 numbers | The upper surface's coefficients, one more than its degree (OpenVSP's `Au_0` and on) |
| `lower` | array of floats | — | 3 to 31 numbers | The lower surface's, negative where it lies below the chord (OpenVSP's `Al_0` and on) |

A surface of degree above 11, or at a loft's station above 3, is past the degree FreeCAD holds exactly, and is fitted to its
formula within the limits of [oml.md §3.5](../design/oml.md#35-approximated-cross-sections--the-superellipse).

**`karman_trefftz`.** The image of a circle that passes through 1 in the plane it is mapped from. It
is read and carried to and from OpenVSP, and refused when the body is built
([OQ-DES-OML86](../design/oml.md#open-questions)).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `epsilon` | float | — | ∈ [0, 10] | The circle's center lies at minus this along the chord's direction, in units of the distance from the origin to 1; it sets the thickness (OpenVSP's `Epsilon`) |
| `kappa` | float | — | ∈ [−5, 5] | The center's height, in the same units; it sets the camber (OpenVSP's `Kappa`) |
| `trailing_edge_angle_rad` | float | rad | ∈ [0, π] | The angle between the two surfaces at the trailing edge (OpenVSP's `Tau`, in degrees) |

**`biconvex`**, two parabolic arcs, holds `thickness`, ∈ (0, 1].

**`wedge`**, straight lines between sharp edges:

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `thickness` | float | — | ∈ (0, 1] | The distance between the two surfaces' greatest heights (OpenVSP's `ThickChord`) |
| `upper_position`, `lower_position` | float | — | ∈ [0, 1] | Where each surface first reaches its full height (`ThickLoc`, `ThickLocLow`) |
| `upper_flat`, `lower_flat` | float | — | Optional, default 0; > 0.001, and ending within the chord | How far each surface stays level from there (`FlatUp`, `FlatLow`). OpenVSP draws none of 0.001 or less |
| `mean_height` | float | — | ∈ [0, 1]; optional, default 0 | The height of the middle between the two surfaces' full heights (`Camber`) |
| `corner_t` | array of floats | — | Optional; one for each corner, rising from 0 to 4, the lower surface's below 2 and the upper's above | OpenVSP's parameter $t$ at each corner, around from the trailing edge under to the leading edge and back over. Not part of the shape. Left out, it is OpenVSP's own |

### `[segment.stack]`

OpenVSP's stack ([oml.md §3.11](../design/oml.md#311-other-openvsp-bodies)): a loft whose stations
are each placed from the one before by an offset and three turns, instead of by a position along
one straight axis. It is read and written as OpenVSP's `STACK` component. Its stations give
`delta_m` in place of `x_m`, `y_m` and `z_m`, and hold everything else a
station holds.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `policy` | string | — | ∈ {`free`, `loop`}; optional, default `free` | `free`: the stack ends at its last station, as a fuselage does. `loop`: it returns to its first station and closes into a ring (OpenVSP's `OrderPolicy`) |

### `[segment.tessellation]`

The number of points OpenVSP's analysis tools facet the body with around it
([oml.md §2.1](../design/oml.md#21-what-it-holds)). It is not part of the shape: the FreeCAD
builder ignores it, and it sets nothing else: the equivalence check's tolerances, and so how many
stations an export adds, are in proportion to the body's size
([oml.md §6](../design/oml.md#6-equivalence-check--6)). The facet counts are the analyst's,
adjusted in OpenVSP as part of the analysis; the import reads the file's own values and the export
writes them back, so that choice survives a round trip. A loft's points along the body are set span
by span, by each station's `points_along`; a kind without stations holds them here, over its whole
body.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `points_round` | integer | — | A loft: $8k + 1$ for an integer $k$, from 9 to 1001. A pod, an ellipsoid or a Cobra: $4k + 1$, from 5 to 1001. A revolved cross-section: from 2 to 1000 | Points around each section (OpenVSP's `Tess_W`; a body of revolution's `Tess_U`). OpenVSP takes only these values, a fuselage's and the other kinds' differing, and rounds any other up, so another value is refused rather than changed. Today's bodies record the committed `.vsp3`'s values, 201 for the nose and 401 for the tail ([oml.md §2.1](../design/oml.md#21-what-it-holds)) |
| `points_along` | integer | — | ∈ [2, 1000]; a revolved cross-section: $4k + 1$, from 5 to 1001; required in a segment of a kind, refused in a loft | Points along the whole body of a kind without stations (OpenVSP's `Tess_U`), or along a revolved cross-section's section (a body of revolution's `Tess_W`) |

The value sets how far OpenVSP's facets miss its own surface (their chord sag). On today's tail
that is 1.45 mm at 17 points around the circumference, 0.22 mm at 73 and 0.0074 mm at 401.
OpenVSP's points along an end cap (`CapUMinTess`, `CapUMaxTess`) are not held; the export leaves
them at OpenVSP's default.

### `[[segment.mirror_plane]]`

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `name` | string | — | Unique among the segment's planes | How errors and rendered views refer to the plane |
| `normal` | array of 3 floats | — | Unit length within 10⁻⁹; $x$ component 0 within 10⁻⁹ | The plane's unit normal, in the segment's own frame. The plane passes through the segment's $x$ axis, so its normal is perpendicular to $x$ |

**A station holds only its symmetry cell's values**
([oml.md §2.3](../design/oml.md#23-the-definition-file)). A loft's planes divide each section into
equal wedges, and its cell is the wedge just above $+y$. A station gives only the values that
belong to the cell, the reader derives every other by reflection, and a value outside the cell is
refused, naming the plane that gives it. Nothing the file says can then be dropped by the build.
Adding or removing a plane changes which values the stations hold. A segment with no mirror plane
states every station whole.

The cells, with $t$ running past 4 where the cell holds the right side's middle inside it:

| Planes | Sides held | Corners held | $t$ along the cell |
| --- | --- | --- | --- |
| none | all four | all four | 0 to 4, around the section |
| $y = 0$ | right, bottom, top | `bottom_right`, `top_right` | 3 to 5 |
| $z = 0$ | right, left, top | `top_left`, `top_right` | 2 to 4 |
| $y = 0$ and $z = 0$ | right, top | `top_right` | 3 to 4 |
| $y = z$ | right, bottom | `bottom_right`, `bottom_left`, `top_right` | 3.5 to 5.5 |
| $y = 0$, $z = 0$ and $y = z$ | right | `top_right` | 3.5 to 4 |

What follows for each field:

- **`corner_radius_m` and `transition_length_m`** as a table hold the held corners only; as a
  number, the value of every held corner.
- **`controls`** hold the held sides' tables only; `all_sides` gives every held side's values.
- **`height_m`** is not given under a plane that exchanges width and height, $y = z$ or $y = -z$,
  where it is the width. Nor is an `ellipse`'s under any plane but $y = 0$ and $z = 0$.
- **A `superellipse`'s** `lower_y_power`, `lower_z_power` and `widest_height` are not given under a plane that exchanges top and
  bottom, $z = 0$, $y = z$ or $y = -z$, nor `z_power` under $y = z$ or $y = -z$, where it is `y_power`. No other inclined plane can be given with one.
- **`vskew`** is not given under $y = z$ or $y = -z$, where it is `skew`. Under $y = 0$ or $z = 0$
  both must be 0. `keystone` must be 0.5 under every plane but $y = 0$.
- **`y_m` and `z_m`** keep the section's center on every plane: `y_m` is 0 under $y = 0$, `z_m` is 0
  under $z = 0$, and both are 0 under two planes or more. Under one inclined plane alone `z_m` is not
  given, being fixed by `y_m`.
- **`points`, `t` and `smooth`** run along the cell, below.
- **`slew_rad`** is 0 on a side whose middle a plane crosses.

A plane other than these, inclined at another angle, carries a side onto neither a side nor itself.
A rounded rectangle is not symmetric about it and is refused; another section holds the right
side's controls alone, which every side takes.

The body is built in the cell and mirrored across each plane in turn
([oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored)), which covers the section once only
where $k$ planes leave $1/2^k$ of it. A loft's planes are therefore one, two at right angles, or
three 45° apart such as $y = 0$, $z = 0$ and $y = z$; another set is refused, naming its planes.

**A station may name its own symmetry**, `symmetry`, about the vertical and level lines through its
own center: `left_right`, `top_bottom` or `both`. The station then holds only the values of the
cell its symmetry and the segment's planes leave together, under the table and rules above, with
two differences. The symmetry says nothing about the center, so `y_m` and `z_m` are given. And it
sets no limit on a slew: the `slew_rad` of a side it crosses is that side's own value, as
OpenVSP's ties leave it, so the surface need not be symmetric there. A symmetry the segment's planes
already give every station is refused, as is one that with an inclined plane leaves no cell.

It is OpenVSP's own settings: the ties of the loft controls (`RLSym`, `TBSym`), a rounded
rectangle's radius symmetry and an edit curve's left-to-right symmetry. The import names what
every setting OpenVSP has for the section agrees on and the section's own values have; OpenVSP
turns them on for a new section, so an imported station may name a symmetry nobody chose. A
diagonal has no setting in OpenVSP and cannot be named.

### `[segment.copies]`

OpenVSP's component symmetry: copies of the whole segment reflected in planes (`Sym_Planar_Flag`)
or rotated about an axis (`Sym_Axial_Flag` with `Sym_Rot_N`), held apart from its mirror planes
([oml.md §2.1](../design/oml.md#21-what-it-holds)). A mirror plane states the segment's own
symmetry and constrains its stations; a copy adds another body, which need not be symmetric about
the copy's plane and may overlap the first. The bodies are the segment reflected in every
combination of the planes, $2^k$ of them for $k$ planes, and each of those rotated about the axis
to `axis_count` evenly spaced places; OpenVSP shows that count of surfaces ($2^k$ times
`axis_count`). A coordinate plane either holds a coordinate axis or is normal to it, so the bodies
do not depend on which is applied first. Only copies in the model's own frame are held: the planes
and the axis pass through the model's origin, and the copies are made of the segment after it is
placed (`location_m`, `rotation_rad`, `parent`), as OpenVSP makes them.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `planes` | array of arrays of 3 floats | — | Each one of `[1.0, 0.0, 0.0]`, `[0.0, 1.0, 0.0]`, `[0.0, 0.0, 1.0]` within 10⁻⁹; no plane twice; none the plane of a mirror plane; optional | The unit normals of the planes the segment is copied in, each through the model's origin: the YZ, XZ and XY planes |
| `axis` | array of 3 floats | — | One of `[1.0, 0.0, 0.0]`, `[0.0, 1.0, 0.0]`, `[0.0, 0.0, 1.0]` within 10⁻⁹; given with `axis_count` | The axis through the model's origin the segment is copied about |
| `axis_count` | integer | — | ∈ [2, 1000]; given with `axis` | The bodies about the axis, the original among them (OpenVSP's `Sym_Rot_N`) |

The table holds at least a plane or the axis. OpenVSP copies only in the coordinate planes and about
the coordinate axes, so another normal is refused rather than held unexportable. A copy's plane is
never a mirror plane: the segment meets its copy there along a crease, not square
([oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored)). The planes are held in the
order $x$, $y$, $z$ of their normals whatever order the file gives, since the order carries no
meaning; the writer writes them in that order. The import reads copies from OpenVSP's flags and the
export writes them back ([oml.md §4](../design/oml.md#4-import-from-openvsp--4), §5), and the
FreeCAD builder makes them from the finished body and fuses them (oml.md §3.2). A segment whose
copies do not all meet it is kept with them as one compound of separate solids (oml.md §3.2), and
the cowls refuse a segment with copies (cowl.md OQ-DES-CW44).

### `[[segment.station]]`

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `name` | string | — | Unique among the segment's stations | How errors refer to the station |
| `x_m` | float | m | Required, and not in a stack; not less than the previous station's | Position along the segment's own $x$ axis, from its origin. Two stations may share it. The import starts a segment's stations at 0 and carries where the first one sits in `location_m` |
| `y_m` | float | m | Optional, default 0; not in a stack | Section center's offset toward $+y$ |
| `z_m` | float | m | Optional, default 0; not in a stack | Section center's offset upward |
| `delta_m` | array of 3 floats | m | Only in a stack, and required there, but for the first station and a loop's last, where it is refused; keeps the station on every mirror plane | Where this section's center is from the previous station's, in the previous station's own frame (OpenVSP's `XDelta`, `YDelta`, `ZDelta`) |
| `rotation_rad` | array of 3 floats | rad | Optional, default `[0.0, 0.0, 0.0]`; each ∈ [−π, π]; in a stack, refused where `delta_m` is; maps every mirror plane to itself; not in a `round` segment | This section's turns about its own center, after it is placed: about its own $x$, then its own $y$, then its own $z$. A fuselage's section is turned from standing straight across the body, a stack's from the previous station's frame (OpenVSP's `XRotate`, `YRotate`, `ZRotate`, which are in degrees and converted at the file boundary) |
| `symmetry` | string | — | ∈ {`left_right`, `top_bottom`, `both`}; optional, default none; not what the segment's mirror planes already give | The section's own symmetry, whose values the reader derives (`[[segment.mirror_plane]]`, above) |
| `continuity` | integer | — | ∈ {0, 1, 2}; 0 at the first and last station; optional, default 0 | Parametric continuity along the body at this station (OpenVSP's `ContinuityTop`) |
| `points_along` | integer | — | ∈ [2, 1000]; required on every station but the first, refused on the first | Points along the span from the previous station to this one (OpenVSP's `SectTess_U` on this station's cross-section). Where an export adds stations inside the span, it divides these among the span's segments ([oml.md §5](../design/oml.md#5-export-to-openvsp--5)) |
| `section` | table | — | Required | The cross-section, below |
| `controls` | table | — | Optional | The loft controls, below |
| `closure` | table | — | Optional; only on the first or last station, and not on a `point` | How OpenVSP closes the body at this end, below |
| `tip_thickness_m` | float | m | ≥ 0; optional, default 0 | The least thickness $w$ of the tip at every cusp of this station's section. Not in the `.vsp3`: OpenVSP has no such parameter |
| `tip_angle_rad` | float | rad | ∈ [0, π); optional, default 0 | The least angle α between the two sides at every cusp of this station's section. Not in the `.vsp3` |
| `tip_transition_m` | float | m | > 0; required when `tip_thickness_m` or `tip_angle_rad` is above 0; at each cusp no more than $2(d^* - w/2)$, checked when the section is built | The length $L$ over which the outline returns to the section as drawn, centered on the distance $d^*$ back from the tip where the section grows thicker than the least thickness and angle allow. Not in the `.vsp3` |

The three tip values apply to every cusp of the station's section, a point where the two sides
arrive along one line from the same side, such as a superellipse's tip at an exponent of 0.5 or
less. With `tip_thickness_m` and `tip_angle_rad` both 0, the default, the cusp is built as drawn;
otherwise the tip becomes a wedge of that least thickness and angle, rounded by a cap where the
thickness is above 0, and blended back into the section over `tip_transition_m`. The tip's extent
never changes ([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps),
"A cusp leaves straight along the body, and its tip may be given a least thickness and angle"). On a
section with no cusp the values change nothing. The export writes the station as it is defined, with
its cusp and without the values, so an import of that `.vsp3` gives them their defaults. Neither the
reader nor the loft holds them yet (oml.md plan IP-OML-79).

A loop's last station is the first one again, so its section, symmetry, place and closure are the
first's and the file may not give them; it keeps its own `name`, `points_along` and `controls`. No station
of a loop has a `closure` or is a `point`.

### `[segment.station.section]`

`type` selects the cross-section, and the other keys are that type's. A key that does not belong
to the type is refused.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `type` | string | — | One of the types below | The cross-section type ([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean)) |

**`point`.** No other keys. Allowed at the first and last station only.

**`circle`**

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `diameter_m` | float | m | > 0 | Diameter |

**`ellipse`**

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Extent along $y$ |
| `height_m` | float | m | > 0 | Extent along $z$ |

**`superellipse`** — OpenVSP's `SUPER_ELLIPSE`. The section is two halves, above and below its two widest points. Each is half of the curve
$|y / a|^m + |z / b|^n = 1$ about the point midway between those two points, with $a$ half the width and $b$ the half's own height. The exponents run from pointed
(below 1) through a diamond (1) and an ellipse (2) toward a rectangle.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Extent along $y$ (OpenVSP's `Super_Width`) |
| `height_m` | float | m | > 0 | Extent along $z$ (OpenVSP's `Super_Height`) |
| `y_power` | float | — | ∈ [0.2, 20] | The upper half's exponent on $y$, which shapes the top (OpenVSP's `Super_M`) |
| `z_power` | float | — | ∈ [0.2, 20] | The upper half's exponent on $z$, which shapes the widest points (OpenVSP's `Super_N`) |
| `lower_y_power` | float | — | ∈ [0.2, 20]; optional, default `y_power` | The lower half's exponent on $y$ (OpenVSP's `Super_M_bot`) |
| `lower_z_power` | float | — | ∈ [0.2, 20]; optional, default `z_power` | The lower half's exponent on $z$ (OpenVSP's `Super_N_bot`) |
| `widest_height` | float | — | ∈ [−10, 10]; optional, default 0 | The height of the widest points above the section's center, as a fraction of half the height (OpenVSP's `Super_MaxWidthLoc`). At 1 they are at the top |

With an exponent of 0.5 or less, or with the widest points more than one half-height above or below
the center, the section has a cusp. The FreeCAD loft builds it straight along the body, with the
station's tip values (`[[segment.station]]`, above), as
[oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)
decides; until that is built (oml.md plan IP-OML-79) it refuses the cusp.

**`general_fuselage`** — OpenVSP's `GENERAL_FUSE`. The section is four cubic Bézier curves, one in
each quarter, mirrored left to right. On the right, an upper curve runs from the top to the widest
point and a lower curve runs from there to the bottom. Each curve is shaped by two handles, whose
lengths are the strengths below times a third of the width or the height
([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean) writes the handles
out). This type is not yet implemented, and until it is, the reader refuses it.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Twice the widest point's distance from the center, along $y$ (OpenVSP's `Width`). The curves may bulge past it |
| `height_m` | float | m | > 0 | Extent along $z$, from the bottom to the top (OpenVSP's `Height`) |
| `widest_height` | float | — | Finite; optional, default 0 | The height of the widest points above the section's center, as a fraction of half the height (OpenVSP's `MaxWidthLoc`) |
| `upper_angle_rad` | float | rad | ∈ [−π, π]; optional, default π/2 | The angle below the horizontal at which the upper curve arrives at the widest point (OpenVSP's `TopTanAngle`, in degrees) |
| `lower_angle_rad` | float | rad | ∈ [−π, π]; optional, default π/2 | The angle below the horizontal at which the lower curve leaves the widest point, traveling back inward (OpenVSP's `BotTanAngle`, in degrees) |
| `top_strength` | float | — | ∈ [0, 5]; optional, default 0.83 | The upper curve's handle at the top, as a fraction of a third of the width (OpenVSP's `TopStr`) |
| `upper_strength` | float | — | ∈ [0, 5]; optional, default 0.83 | The upper curve's handle at the widest point, as a fraction of a third of the height (OpenVSP's `UpStr`) |
| `lower_strength` | float | — | ∈ [0, 5]; optional, default 0.83 | The lower curve's handle at the widest point, as a fraction of a third of the height (OpenVSP's `LowStr`) |
| `bottom_strength` | float | — | ∈ [0, 5]; optional, default 0.83 | The lower curve's handle at the bottom, as a fraction of a third of the width (OpenVSP's `BotStr`) |
| `corner_radius_m` | float | m | ≥ 0; optional, default 0; the arc must touch each curve within it | The radius of the circular arc that rounds both widest points where the curves meet at a corner ([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean), "Rounded joints"). OpenVSP's `CornerRad` is the same radius as a fraction of the height. No effect where the curves meet smoothly |

The two curves meet smoothly at the widest points when the two angles add to π, and meet at a
corner otherwise. A top or bottom strength of 0 also leaves a corner at that point, which
`corner_radius_m` does not round. A rounded section is exported as an `EDIT_CURVE` of cubic Bézier
segments, not as a `GENERAL_FUSE`, and an imported `GENERAL_FUSE` with a `CornerRad` is read as a
`bezier_spline`, without the radius. The section is symmetric about $y = 0$, and about
$z = 0$ only where `widest_height` is 0, the angles are equal, `top_strength` equals
`bottom_strength` and `upper_strength` equals `lower_strength`; a mirror plane it is not symmetric
about is refused, naming the plane.

**`rounded_rectangle`**

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Extent along $y$ |
| `height_m` | float | m | > 0 | Extent along $z$ |
| `corner_radius_m` | float or table | m | ≥ 0; each no more than half the shorter side it sits on | One radius for all four corners, or a table keyed by corner name giving each. A radius of zero is a square corner ([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)). Two radii that together use up a side leave it no length, which the loft builds where no neighboring station has a straight part there ([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)) |
| `skew` | float | — | Optional, default 0 | OpenVSP's `RoundRect_Skew`: the top side's shift along $y$, as a fraction of the width |
| `vskew` | float | — | Optional, default 0 | OpenVSP's `RoundRect_VSkew`: the right side's shift along $z$, as a fraction of the height |
| `keystone` | float | — | ∈ (0, 1); optional, default 0.5 | OpenVSP's `RoundRect_Keystone`: how the top's width compares with the bottom's; 0.5 is a rectangle |
| `key_corner` | boolean | — | Optional, default true | OpenVSP's `RoundRectXSec_KeyCorner`: each corner at $t = q + \tfrac{1}{2}$ |

**`spiral_rounded_rectangle`** — this project's type
([oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle)); it has no OpenVSP
counterpart and is exported as a `bezier_spline`, written as OpenVSP's `EDIT_CURVE`.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Extent along $y$ |
| `height_m` | float | m | > 0 | Extent along $z$ |
| `corner_radius_m` | float or table | m | ≥ `limits.min_corner_radius_m` | The arc radius R, for all corners or per corner |
| `transition_length_m` | float or table | m | > 0 | Each transition's path length $L_t$, for all corners or per corner |

**`polygon`, `hermite_spline` and `bezier_spline`** — the free-form sections, each named for the
curve it is ([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean)). Each is
exported as OpenVSP's `EDIT_CURVE` with the matching curve type (`LINEAR`, `PCHIP`, `CEDIT`), and an
imported `EDIT_CURVE` comes back as the type its curve type names. They are not OpenVSP's edit
curve: their loft controls are measured from the section's own outward direction, not from the
circle OpenVSP assumes.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `width_m` | float | m | > 0 | Width the points are scaled by |
| `height_m` | float | m | > 0 | Height the points are scaled by |
| `points` | array of [float, float] | — | At least 3; for `bezier_spline` a multiple of 3 | Points as fractions of width ($y$) and height ($z$), in the order of increasing `t`. A section that fills its width and height runs from −0.5 to 0.5; a point may lie outside that, as a spline's handles often do, and OpenVSP sets no limit either |
| `t` | array of floats | — | One per point, or for `bezier_spline` one per segment end; from 0, strictly increasing, below 4 | Each point's section parameter $t$ |
| `smooth` | array of booleans | — | `bezier_spline` only, where it is optional, default all true; same length as `t` | Whether the curve is tangent-continuous at each segment end (OpenVSP's G1 flag), in which case its two handles must lie on one line with it, on opposite sides; handles on the same side make a cusp, which is not smooth |
| `radius_m` | array of floats | m | `polygon` and `bezier_spline` only, where it is optional, default all 0; same length as `t`; each ≥ 0; nonzero only at a `bezier_spline` segment end that is not smooth; each arc must touch both segments within them | The radius of the circular arc that rounds the corner at each point ([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean), "Rounded joints"). OpenVSP's `R` values, which it stores as lengths in the model's unit |

A `polygon` joins consecutive points by straight lines. A `hermite_spline` joins them by cubics
whose slope at each point is the central difference on the points about it, as OpenVSP builds its
`PCHIP` edit curve; it is not the monotone PCHIP. A `bezier_spline`'s `points` holds every control
point, three per segment, and its `t` and `smooth` apply to the segment ends only, every third
point. Each curve closes back to its first point, which is not repeated. A section with a nonzero
`radius_m` is exported as an `EDIT_CURVE` of cubic Bézier segments, in which each arc is written as
cubics, and an imported edit curve with a point radius is read as a `bezier_spline` of the cubics OpenVSP draws,
without the radius. A `hermite_spline` holds no radius: its curve is smooth at every point, and
OpenVSP does not round a `PCHIP` edit curve.

Under mirror planes the lists, `radius_m` among them, run along the symmetry cell instead (`[[segment.mirror_plane]]`,
above), from the $t$ where it starts to the $t$ where it ends. `t` increases, passing 4 where the
cell does, and holds 4, the right side's middle, where OpenVSP starts a section. A point whose $t$
is a plane's lies on the plane, and there a `polygon` or `bezier_spline` leaves it square to the
plane. A `bezier_spline` ends a segment on each plane, so it holds three points per segment and one
more; a `polygon` or `hermite_spline` may stop short of a plane, its last point then joined to that
point's own image. Today's square under $y = 0$ as a `polygon`, its corners at $t$ = 3.5 and 4.5, is
`points = [[0.5, 0.5], [0.5, 0.0], [0.5, -0.5]]` with `t = [3.5, 4.0, 4.5]`.

`t` moves no point. It decides which points the loft joins: a span touching a free-form station is
laid out in OpenVSP's parameter $t$ and joined at equal $t$, so labels that do not mark the
neighbor's corresponding points twist the span
([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)).
A tool, [`oml_t_labels.py`](../../src/Fuselage/tools/oml_t_labels.py), writes `t` from the
neighbors into a new definition file, with a weight between them that the designer gives; the field
stays the designer's to edit. The FreeCAD loft refuses a free-form station whose four sides carry
different controls, one next to a spiral rounded rectangle, and, until it builds them as the
station's tip values set (oml.md plan IP-OML-79), one with a cusp.

Every OpenVSP cross-section type is to be supported at a station. OpenVSP's file section
(`FILE_FUSE`) is read as a `hermite_spline` through its points, scaled by the station's width and
height, and its pilot's view (`AC25_773`) as a `polygon` of its 10 corners; neither has a type of its
own. Until the reader supports them,
these types and any others not yet read are refused, and the refusal names the station and the type
([oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean)).

**No spread rule.** A section has no key choosing how its loft controls change across a corner.
Every corner spreads its sides' controls by the same quintic rule
([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)).
A file written for the earlier layout, which had a per-corner `corner_rule` key, is refused where
it is read, naming the file, the station and the field `section.corner_rule`, even when the rule it
names is the quintic.

### `[segment.station.closure]`

How OpenVSP closes the body at a first or last station that is not a point: one to one with
OpenVSP's fuselage end caps (`CapUMinOption` at the first station, `CapUMaxOption` at the last, and
their parameters; [oml.md §2.3](../design/oml.md#23-the-definition-file) and §3.8). Left out, the
end is open, OpenVSP's default. In FreeCAD an open, flat or point end is closed by a planar face,
and edge, sharp and round caps are built
([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)
items 11 and 12).

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `type` | string | — | One of `open`, `flat`, `point`, `edge`, `sharp`, `round`; optional, default `open` | The end cap. `point` closes the same flat region as `flat`, its triangles meeting at the section's center in OpenVSP's mesh |
| `length` | float | — | ∈ [0, 20]; optional, default 1; only for `edge`, `sharp`, `round` | OpenVSP's length factor: how far the cap stands out, as a multiple of half the chord between each pair of joined points |
| `offset` | float | — | ∈ [−20, 20]; optional, default 0; only for `edge`, `sharp`, `round` | OpenVSP's offset: moves the cap's tip across the gap, as a multiple of it |
| `strength` | float | — | ∈ [0, 1]; optional, default 0.5; only for `sharp` | OpenVSP's strength: how far the sharp cap's curves run along the body before turning to the tip |
| `sweep` | boolean | — | Optional, default false; only for `edge`, `sharp`, `round` | OpenVSP's sweep flag: corrects the cap's extent for a swept body |

A key the closure's type does not use is refused. OpenVSP itself fixes the strength of a round cap
at 1 and of an edge cap at 0, and resets an open or flat end's length, offset and strength to their
defaults; the definition holds those values, so a closure reads back equal after a trip through a
`.vsp3`. OpenVSP's four round, extended end caps are not held, and the import refuses a model that
uses one.

A point station is not a way to write a flat end. A file whose first or last station is a `point`
lying in its neighbor's plane (the same `x_m`), with `angle_rad` ±π/2 and `curvature` 0 toward each
other on every side at both stations, is refused, naming the point and saying to write the
neighbor's `closure` with `type = "flat"` instead. The import from OpenVSP converts such a station,
as today's `.vsp3` writes its ends, into that closure.

### `[segment.station.controls]`

The loft controls ([oml.md §2.4](../design/oml.md#24-how-openvsp-evaluates-the-definition)).
`previous` holds the controls toward the previous station and `next` those toward the next
(OpenVSP's L and R). `both` sets the two together and excludes them. Within each, `all_sides`
gives every side's values, and a side's own table (`right`, `bottom`, `left`, `top`) overrides
them key by key.

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `both` | table | — | Excludes `previous` and `next` | One set of controls for both directions |
| `previous` | table | — | Optional | Controls toward the previous station; dropped on reading at the first station |
| `next` | table | — | Optional | Controls toward the next station; dropped on reading at the last station |

Each of `both`, `previous` and `next` holds `all_sides` and the four side tables, each with these
keys:

| Key | Type | Unit | Constraint | Description |
| --- | --- | --- | --- | --- |
| `angle_rad` | float | rad | ∈ [−π/2, π/2]; in a stack, ∈ [−π, π] | Angle of the lengthwise tangent from the body axis toward the section's outward normal. Present means set (OpenVSP's `AngleSet`) |
| `strength` | float | — | > 0; requires `angle_rad` | Speed of the lengthwise curve, as a multiple of the station's length scale |
| `slew_rad` | float | rad | ∈ [−π/2, π/2], in a stack ∈ [−π, π]; requires `angle_rad`; 0 on a side whose middle a mirror plane crosses | Turn of the tangent around the outward normal |
| `curvature` | float | — | Any | Second lengthwise derivative, as a multiple of the length scale. Present means set (OpenVSP's `CurveSet`). Without `angle_rad`, the bend is along the section's outward normal ([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)) |

`strength` defaults to 1 and `slew_rad` to 0 where `angle_rad` is present. A side with no
`angle_rad` leaves its first derivative blank, and one with no `curvature` its second, to be found
from the neighboring stations so that `continuity` holds
([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)).
OpenVSP's values for such controls are outputs of its own solve, and an import does not write them.
The FreeCAD loft builds blank controls and the slew
([oml.md §3.3](../design/oml.md#the-slew)). A positive `slew_rad` turns the tangent toward the bottom
on the right and left sides and toward the right on the top and bottom. Under a mirror plane a nonzero `slew_rad` on a side whose middle the plane crosses is not allowed, since the slew would
break the body's symmetry about the plane; a station's own named symmetry sets no such limit
([oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored)). With `continuity` ≥ 1 the two directions' angle, strength and slew must be equal, and
with `continuity` = 2 their curvature too.

---

## Cross-file references

| From | Field | To | Breaks if |
| --- | --- | --- | --- |
| A cowl's shape JSON | the OML it is cut from | `oml/<shape>.toml` | The file is renamed without the JSON |

None within the file: a definition names no other file.

---

## Constraints and Validation

`read()` checks every constraint above when the file is read, and refuses the file on the first
violation with a message naming the file, the segment and the station (each by `name`, or by
index if the name is the problem) and the field. Beyond the per-field constraints:

- the stations' `x_m` never decrease;
- a `point` station is first or last;
- a `closure` is on the first or last station, not on a `point`, and holds only keys its type uses;
- no first or last `point` lies in its neighbor's plane at ±π/2 with zero curvature: a flat end is
  written as the neighbor's `closure`;
- the first and last stations have `continuity` = 0;
- a station that sets `tip_thickness_m` or `tip_angle_rad` above 0 sets `tip_transition_m` (once
  the reader holds them, IP-OML-79);
- a `rounded_rectangle`'s two corner radii on each side sum to no more than that side's length,
  taken from `width_m` and `height_m`. With `skew`, `vskew` or `keystone` the sides' lengths
  differ from those, and the check against the actual sides is made when the section is built;
- a `spiral_rounded_rectangle` needs `limits`;
- a loft's mirror planes are one, two at right angles, or three 45° apart, and its stations hold
  only the values of the cell between them, as set out under `[[segment.mirror_plane]]`;
- a segment holds `station` or one kind table, never both and never neither; a segment of a kind
  takes no `round`;
- in a loft, `tessellation.points_round` is $8k + 1$ between 9 and 1001, and every station but the
  first has `points_along` between 2 and 1000; in a pod, an ellipsoid or a Cobra,
  `tessellation.points_round` is $4k + 1$ between 5 and 1001 and `tessellation.points_along` is
  between 2 and 1000;
- an ellipsoid's mirror planes are $y = 0$ or $z = 0$, unless its $y$ and $z$ radii are equal;
- a Cobra's mirror planes are those its symmetry allows, above; its nose and aft half-widths are
  not both 0, nor its four half-heights all 0, so that it has a width and a height;
- segment names are unique; within a segment, mirror plane names are unique, as are station
  names;
- a station, mirror plane or tessellation is inside a segment, never at the top of the file;
- a copy's plane and axis are coordinate axes, no copy plane is a mirror plane, and `axis` and
  `axis_count` come together;
- `location_m` and `rotation_rad` are three numbers each; a `parent` names another segment of the
  definition, never the segment itself, and no chain of parents comes back to where it started,
  so that every segment's placement composes up a chain that ends;
- in a segment with `round = true`: every station is a `circle`, or a `point` at an end; every
  station has the first station's `y_m` and `z_m` and no turn, so that all are centered on the segment's
  axis and stand across it;
  toward each neighbor every side's controls are the same, set or blank. Any `closure`
  is taken; an edge, sharp or round cap is built from its patches and fused to the revolved loft
  (oml.md §3.9).

The loft refuses a `rounded_rectangle` corner of radius zero that a mirror plane crosses, naming the
station and the plane, since a square corner cannot meet the plane square
([oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps)). It builds other square
corners, except where the two sides' second derivatives along the body differ: those are to be built side by
side (oml.md §3.3, IP-OML-73), and beside a rounded corner they wait on [OQ-DES-OML106](../design/oml.md#open-questions).

`read()` enforces the `tessellation` and `points_along` constraints above, naming the file, the
station and the field (oml.md plan IP-OML-30).

What the reader does not check, because it needs the construction: a spiral corner's setback
against `max_setback_m`, which the builder refuses. A body read from a file is symmetric about its
mirror planes by construction; the import checks OpenVSP's surface against them, then keeps the
cell's values.

---

## Example

```toml
format = 1
name = "nose"

[[segment]]
name = "nose"  # a shape of one loft: one segment

[segment.tessellation]
points_round = 73  # 8k + 1; OpenVSP's analysis facets around the body

[[segment.mirror_plane]]
name = "y0"
normal = [0.0, 1.0, 0.0]

[[segment.station]]
name = "tip"
x_m = 0.0
section = { type = "point" }
[segment.station.controls.next.all_sides]
angle_rad = 1.5707963267948966  # leaves radially: a rounded tip
strength = 0.75
curvature = 0.0

[[segment.station]]
name = "bulkhead"
x_m = 0.05
continuity = 2
points_along = 20  # along the span from "tip"
[segment.station.section]
type = "rounded_rectangle"
width_m = 0.1
height_m = 0.1
corner_radius_m = 0.01
[segment.station.controls.both.all_sides]
angle_rad = 0.0
strength = 1.0
curvature = 0.0

[[segment.station]]
name = "aft"
x_m = 0.08
points_along = 12
section = { type = "circle", diameter_m = 0.085 }
closure = { type = "round", length = 0.5 }  # OpenVSP's round end cap, half as long as wide
[segment.station.controls.previous.all_sides]
angle_rad = 0.0
curvature = 0.0
```

A pod placed in the nose's frame, a second segment of the same file:

```toml
[[segment]]
name = "pod"
location_m = [0.02, 0.0, 0.05]
parent = "nose"

[segment.tessellation]
points_round = 13  # 4k + 1 around a pod
points_along = 25  # along the whole pod

[segment.pod]
length_m = 0.4
fineness_ratio = 5.0  # length over the largest radius: 0.16 m across
```

---

## References

| Reference | Relevance |
| --- | --- |
| [oml.md](../design/oml.md) | Owning module: what the definition holds (§2.1), the file's requirements (§2.3), and what every field means in OpenVSP (§2.4) |
| [TOML v1.0.0](https://toml.io/en/v1.0.0) | The file syntax |
