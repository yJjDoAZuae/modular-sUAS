"""IP-FC-17: the cowl's interior surface, and the shelled solid it closes.

Implements [doc/design/cowl_interior_surface.md](../../../doc/design/cowl_interior_surface.md),
which is IP-FC-16 and states the method. This module is the construction; that document is
the specification, and where the two disagree the document is right and this is a defect.

**What this produces is the solid representation, never the print export.** Cowls print in
spiral vase mode, which spirals one contour per layer and admits no interior geometry at all,
so a cowl given a modeled inner surface is no longer vase-printable (OQ-DES-CW6,
[cowl.md](../../../doc/design/cowl.md) section 6.4). The un-shelled notched blank stays what
UC-1 exports. That is why the shelled cowls are separate *kinds* -- `nose_cowl_shell` and
`tail_shell` -- rather than an improvement applied to `nose_cowl` and `tail`: two kinds cannot
be mistaken for one another by a downstream consumer, where a flag on one kind can.

The construction, all of it in section 4 of the algorithm document:

    exterior A, notches B
      -> stations z0 ... zn          4.1  feature stations, then refined by 5
      -> sections A(z), B(z)
      -> eroded contours Cin(z)      4.2  by the morphological identity, in the layer plane
      -> consistent parameterization 4.3  arc-length from a geometric anchor
      -> fitted interior surface     4.4  C2 approximation, one patch per feature interval
      -> closed cavity, and the wall 4.5

**A is the un-notched masked body, and it is already in the tree.** Both cowls are built by
masking the scaled OML and then cutting a symmetry cell, so `Lower` -- the blank met with
`lower_mask` -- is the whole body before any notch reaches it, for the nose and the tail
alike. The mirrors that take the cut cell out to the whole part put the notches back over
exactly the region `Lower` already covers, so nothing has to be mirrored a second time to
recover A.

**The OCC entry point is chosen here because the algorithm document deliberately does not
choose one** (its section 8): it states the requirement and the acceptance test, and says an
API named without being measured would read as decided. Measured 2026-09-02 on FreeCAD 1.1.3,
fitting a 24-station superelliptic stack:

    Continuity  DegMax   result
    C1          3        GeomAPI_PointsToBSplineSurface: Surface not done
    C2          3        Surface not done
    C1          5        ok, degree 3, worst point deviation 0.00052 mm
    C2          5        ok, degree 5, worst point deviation 0.00049 mm   <- here
    C2          8        ok, degree 8, worst 0.00077 mm

So `Part.BSplineSurface.approximate` is the entry point, and **C2 is only reachable at
DegMax >= 5** -- the API says so and the measurement agrees, which means a *cubic* C2 fit is
not available through it at all. The interior therefore carries a higher degree than the
cubic exterior it is offset from, and the wall-thickness check is what establishes that this
does not matter in the one place it could.

`ParamType` is left unset deliberately. Naming any of the three -- Uniform, Centripetal,
ChordLength -- made the same fit sixteen times worse (0.0082 against 0.00049), because the
keyword selects a different overload of the underlying algorithm rather than a parameter of
the one above.
"""
import enum
import itertools
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

import FreeCAD as App
import Part

import rib_geometry
import rib_offset_worker
import si


#: Section 5: the tolerance on the **wall**, in millimeters, and **absolute at every `U`**.
#: The wall is `n_p * w` thick at every scale because extrusion width is a property of the
#: machine, so a tolerance that scaled with `U` would be 2% of the wall at U=0.5 and 67% of it
#: at U=4. The algorithm document states the reasoning and IP-FC-56 is the precedent for
#: getting it backwards.
#:
#: **What this bounds is the perimeter width, not the distance between two curves.** It used
#: to be the Hausdorff distance from the fitted contour to an ideal eroded contour, which is a
#: proxy: it bounds the wall only indirectly, and it made the acceptance test in
#: `check_cowl_interior` measure a different quantity from the one refinement converged on.
#: Section 5 measures the wall itself -- in the layer plane, from the fitted interior out to the
#: exterior -- so the criterion and the acceptance test measure the same *quantity*.
#:
#: **They are not the same number, and an earlier version of this note said they were.**
#: Corrected 2026-10-05: this is the *convergence criterion* for the fit -- how close the
#: construction has to get before `_refine` stops subdividing -- and `WALL_TOL_M` below is the
#: *acceptance tolerance* on the finished wall. Measuring one quantity does not make one
#: threshold serve both purposes: a convergence criterion may be as loose as the construction's
#: own budget allows, but the acceptance tolerance is set by what the slicer does with a thin
#: perimeter, and that is five times tighter. Keeping them equal meant the acceptance test
#: inherited the construction's budget instead of the part's requirement, which is backwards.
#:
#: **Measured 2026-10-12, this value cannot simply be tightened, and the two thresholds are not
#: even read by the same instrument** (IP-WTM-27, IP-WTM-28; `cowl.md` OQ-DES-CW28). On a
#: `nose_cowl_shell` at `U` = 4, tightening to 0.02 makes the wall compliant for 14% more build
#: time. On a `tail_shell` at `U` = 0.5 it does nothing and then fails: `cavity`'s second pass
#: reads the same 0.0601 mm worst gap at 0.05, 0.02 and 0.01, and raises `Unconverged` at both
#: tightened values against its 64-station patch budget. And what this criterion is compared
#: against -- `_finished_wall_gap`, a plain minimum with no corner exclusion -- read 0.03763 mm on
#: the wall where the acceptance gate's own measure read 0.01345 mm, so `TAU_M` = `WALL_TOL_M` would
#: not request a `WALL_TOL_M` wall (OQ-DES-CW29). Do not change this constant to close the gap to
#: `WALL_TOL_M` without reading those two questions first.
TAU_M = 5.0e-5                               # 0.05 mm

#: Section 6: the acceptance tolerance on the **finished wall's own thickness**, in millimeters.
#:
#: **One-sided, and five times tighter than `TAU_M`.** The failure mode this bounds is the slicer
#: declining to lay a perimeter down at all: that decision is near-binary in the wall's measured
#: thickness, and a cowl prints in spiral-vase mode with a single perimeter and no second wall to
#: fall back on (cowl.md section 7), so a wall that comes out materially under `n_p * w` does not
#: print thin -- it prints with a hole. A 25% reduction, 0.6 mm to 0.45 mm, is enough to flip it.
#: That is why this is 0.01 mm and not the 0.1 mm that governs *positional* tolerance on these
#: parts, where bolt clearances are about 0.1 mm and the layer height is 0.2 mm. Position and
#: thickness are different questions with different answers.
#:
#: **One-sided because only the thin side is a defect.** A sample over a rib legitimately reads
#: more than `n_p * w`, because the wall follows the notch in and back out again and the inner
#: contour dips with it -- `check_cowl_interior.wall_thickness` says so, and the real sections
#: read up to 0.69 mm against a 0.6 mm wall for exactly that reason. Only `measured < t - WALL_TOL_M`
#: is a failure.
#:
#: **This tolerance is unmet on every `tail_shell` configuration measured, by three to five times,
#: and consistently at every `U`.** Measured 2026-10-10 with an instrument screened against
#: closed-form ground truth and at a sampling density refined until the reading settled: the worst
#: station of a tail wall reads 0.0286 mm thin at `U` = 1, 0.0469 mm at `U` = 3 and 0.0347 mm at
#: `U` = 4, with three or four of twelve stations over this tolerance on each. Every station is a
#: healthy annulus, so these are thin walls and not severed ones.
#:
#: **The wall is about as thin as section 5's second pass permits, which is a binding criterion
#: rather than a construction defect.** That pass stops at `TAU_M` = 0.05 mm and its own predicted
#: figures -- 0.0481, 0.0430, 0.0393 mm for those three builds -- agree with the refined real
#: readings to within 0.0039 mm. So the prediction tracks the part closely and the walls come out
#: just inside the criterion they were converged to. Whether tightening `TAU_M` toward this tolerance
#: produces a compliant wall is unmeasured, and it is not free: `TAU_M` is what both passes stop at,
#: so tightening it adds fit rows and re-cut rounds to every build.
#:
#: **An earlier version of this note reported 0.1514 and 0.2136 mm at `U` = 3 and 4, and a
#: "regime change" above `U` = 2. Both are withdrawn: they were the measuring instrument.** Those
#: figures came from discretizing each section at a fixed 1 440 samples, which on a part whose
#: perimeter scales with `U` is 0.30 mm apart at `U` = 1 and 1.45 mm at `U` = 4. At the worst
#: station of the `U` = 4 wall the reading falls from 0.2136 mm to 0.00264 mm when the spacing is
#: fixed instead of the count. cowl_interior_surface.md section 6.6 is the measurement.
#:
#: **`check_cowl_interior.wall_thickness` had the same defect and it is fixed as of IP-WTM-25.**
#: `AROUND` was a fixed 240 inner samples, which is 8.7 mm apart on a tail section at `U` = 4 --
#: fourteen times this wall -- so its readings above `U` = 2 were not sound in either direction. It
#: now samples at `WALL_ARC` = 0.125 mm, derived per station from that station's own perimeter, the
#: way `check_samples` in this module already did for the construction's own scan. **The gate's
#: figures move accordingly**: at the mid station of the saved `tail_shell` at `U` = 4 it read
#: 0.4454 mm at the old density and reads 0.5675 mm at the new one, so the thinning it reports
#: there falls from 0.1546 to 0.0325 mm -- the same correction section 6.6 measured on the corpus,
#: now in the gate that judges a build.
#:
#: Every figure in the soak corpus (cowl_interior_surface.md section 9.9) is `worst_wall_error`,
#: which is `max(0, t - worst_low)`, and `worst_low` is `check_cowl_interior.wall_thickness`'s
#: nearest-point minimum -- **a quantity that does not converge on these sections** (IP-FC-151).
#: Measured 2026-10-05, it was still falling at 3840 inner samples at 17 of 24 stations, drifting
#: 0.0015 to 0.0079 mm per doubling, because a nearest-point distance at a concave corner crosses
#: the corner rather than the wall and this section has such a corner at every slot mouth. The
#: acceptance check samples `AROUND` = 240, sixteen times coarser than that. So each recorded
#: figure is a lower bound on its own measure's drift, in both directions: a reading over this
#: tolerance does not show the wall is that thin, and a reading under it does not show the wall
#: complies -- the nose's 0.0067 mm would be expected to rise past 0.01 mm under finer sampling,
#: as every other station's did. **The sampling half of that is now fixed and the measure half is
#: not**: since IP-WTM-25 the gate samples at a spacing, so a reading at `U` = 4 means what one at
#: `U` = 1 means, but `worst_low` is still a nearest-point minimum and still does not converge.
#: Adopting the converged measure beside it is IP-WTM-10.
#:
#: **Measured 2026-10-10 with a converging measure, at a refined sampling density.**
#: `wall_measure.candidates.corner_excluded_min` was selected against five pre-committed gates
#: (doc/implementation/wall_thickness_measure.md) and run over every distinct saved soak wall beside
#: the incumbent, on identical stations, at a fixed 0.125 mm circumferential spacing. **Of the six
#: `tail_shell` walls where all 12 stations yielded a section, not one meets this tolerance under
#: either measure**: they read 0.0135, 0.0286, 0.0421, 0.0345, 0.0469 and 0.0347 mm at `U` = 0.5
#: through 4.0, with three or four stations over tolerance on each. The six `nose_cowl_shell` walls
#: section at only 5 to 9 of 12 stations on the grid a saved wall permits and are **not judged**; on
#: the stations that do section they read 0.0011 to 0.0115 mm, five of six inside this tolerance.
#:
#: **Where the corner artifact lives is a clean split between the kinds.** The corner-excluded
#: measure takes its minimum over a subset of the incumbent's samples, so it can never report more
#: thinness. On the nose the incumbent reads 0.027 to 0.039 mm where it reads 0.001 to 0.012, so the
#: incumbent's reading there is dominated by distances cutting across concave corners. On the tail
#: the two agree closely and at `U` = 1.5 and `U` = 3.0 **exactly** -- which, given the subset
#: relationship, means the incumbent's own worst sample survived the exclusion. The tail's thin spot
#: is not at a corner and no corner-based fix reaches it.
#:
#: **Three earlier versions of this note were wrong, and the third was the worst.** The first said
#: the tolerance was unmet "at every `U` measured", overstating what the instrument could show. The
#: second (2026-10-06) pointed at the soak's 0.0067 mm reading for the nose at `U` = 3.0 as evidence
#: the construction can reach this tolerance; it is a station-placement artifact of the body-based
#: grid, and on stations that reach the thin region both instruments read **0.0519 mm** there. The
#: third (2026-10-10) reported 0.1514 and 0.2136 mm at `U` = 3 and 4 and a defect worsening with
#: `U`; those came from a fixed sample count and are withdrawn, as the paragraph above records.
#:
#: The area-based mean still reads 0.0033 mm from nominal at its one reference station and still
#: cannot be a gate, because a mean cannot see a local thin spot and a local thin spot is what the
#: slicer responds to.
#:
#: This constant is the requirement, not a description of what the construction achieves; see
#: cowl_interior_surface.md sections 6 and 6.1 and [OQ-DES-CW21]. It is deliberately recorded as
#: the requirement anyway: a tolerance loosened until the part passes is not a tolerance, and
#: IP-FC-56 is this project's own precedent for that mistake.
WALL_TOL_M = 1.0e-5                          # 0.01 mm

#: The hard floor on interval length, below which `_refine` will not subdivide. **Reaching it is
#: a failure to report, not a result to accept** -- section 5 -- because it means the fitted
#: surface does not represent the erosion there and nothing downstream would know. Since
#: IP-FC-144 both refinement passes *measure* such an interval and report it, where they
#: previously skipped it before measuring; only the subdivision is refused.
#:
#: **This is not the station-seeding floor.** That one is tied to the wall thickness -- see
#: `station_floor()` -- because two stations closer together than the wall they are building
#: make the axial pole track near-degenerate (OQ-DES-CW24, cowl_interior_surface.md section 4.1).
MIN_INTERVAL_M = 2.0e-4                      # 0.20 mm

#: Circumferential spacing, in millimeters, for the grid the surface is **fitted through**,
#: and the range the resulting count is clamped to.
#:
#: **This is set by the shape being fitted, and that shape is smooth.** The surface follows the
#: eroded *body* only; the ribs are applied afterwards, as a solid, so no rib corner is ever
#: fitted through. What is left is a rounded rectangle, and interpolating one needs the points
#: a rounded rectangle needs.
#:
#: It used to be 0.075 mm, derived from the 1.3 mm rib gap the erosion leaves at a notch --
#: an argument about how finely the result must be *checked*, applied to how finely it is
#: *built*. That conflation is what made the construction unaffordable. Every comparison in
#: section 5 is a product of two sample counts, so the cost is quadratic in this number:
#: measured 2026-09-03 on the nose at U = 1, dropping it 32x took the cavity from 5266 s to
#: 30 s.
FIT_ARC_M = 1.0e-3                           # 1.0 mm
FIT_MIN = 120
FIT_MAX = 1200

#: Circumferential spacing, in millimeters, for **evaluating** the fitted surface against the
#: wall tolerance, and the range that count is clamped to.
#:
#: **This is the one the rib sets.** A check that steps over a rib cannot see a wall violation
#: inside it, and the gap the erosion leaves at a notch is `t_cut + 2*n_p*w` = 1.3 mm, so the
#: spacing has to resolve that. 0.20 mm puts six or seven evaluation points across the
#: narrowest feature that can carry a violation.
#:
#: Evaluating is not fitting, and it is far cheaper: a point-to-curve distance against a
#: polyline, not an interpolation through a grid. Spending the samples here rather than in
#: `FIT_ARC_M` is the whole point of keeping the two apart.
CHECK_ARC_M = 2.0e-4                         # 0.20 mm
CHECK_MIN = 480
CHECK_MAX = 6000

#: Below this, a cutting slab's plane is horizontal and P4 is violated.
#:
#: **A numerical guard, not a design threshold.** The value is the sine of the angle between
#: the cut plane and the layer plane, so 1 is a vertical cut and 0 is a horizontal one; this
#: only separates "horizontal" from "not horizontal" through floating-point noise, and it is
#: deliberately not a limit on how shallow a cut may be. P4 says no notch *lies in* the layer
#: plane, because a rib forms only where the perimeter can walk into the notch and back out
#: within a layer -- a horizontal notch offers no such path and comes out malformed under
#: thin-wall perimeter slicing. It does not say a 5-degree cut is acceptable and a 4-degree one
#: is not. Nothing in the design is shallower than the tail's 30-degree diagonal, no minimum
#: angle is stated anywhere, and picking one here would be inventing a design decision in a
#: constant. If a floor is ever wanted it is an open question, not a number in this file.
#: Meanwhile `dilated_notches` reports the shallowest cut it saw, so a shallow one is visible
#: rather than silent.
FLAT_TOL = 1.0e-9

#: How much dilated rib may remain inside the finished cavity, in cubic millimeters.
#:
#: **Zero is the right answer and the measured one.** `cavity` subtracts the dilated ribs from
#: the smooth interior, so afterwards the two must not intersect at all: on a correct build,
#: measured 2026-09-04 on the tail at U = 1, `cavity.common(ribs)` is 0.000000 mm3 in 0 solids.
#:
#: **And this is the check that catches the failure the others miss.** The rib cut fails
#: *partially*, which nothing downstream notices. Measured on the same part: the wall is
#: 23745.5810 mm3 in one solid when every rib forms, 17041.8581 mm3 in five when the ribs are
#: not cut at all, and the bad builds came out around 22000 in five -- about a quarter of the
#: 6703.7229 mm3 of rib material missing. The ribs are what bridge the buttress slots, so
#: losing some of them is what separates the wall into pieces, and the partition identity in
#: `shell_solid` cannot see it because the result is still self-consistent: the cavity is
#: simply larger, and it eats the wall.
#:
#: The floor is five orders below that failure and three above the kernel's own reproducibility
#: on these operands.
RIB_RESIDUE_M3 = 1.0e-11                     # 0.01 mm3

#: A small fuzzy-boolean tolerance for the rib cut (`smooth.cut`) and its retry, and for the
#: residue check (`common`) that reads them. **Not a design dimension -- a numerical-robustness
#: setting for one specific, reproduced boolean-kernel failure.**
#:
#: Found 2026-09-21 at the tail's `U` = 0.75: `cavity()` refuses a cavity split into more than
#: one solid (there is no scale at which that is legitimate -- a rib is what bridges a buttress
#: slot, so a split cavity means one did not), and this `U` split. Traced to a single tool,
#: `Diag12Safe`, in isolation from the other ten: cutting `smooth` by its dilation alone
#: reproduces the identical split, a genuine zero-volume sliver (`0.000000` mm3, bounding box
#: 0.17 mm wide) pinched off where the dilated diagonal grazes the interior surface at a shallow
#: near-tangent angle. This is not rib crowding -- the same mechanism IP-FC-137's synthetic H3
#: test found and then ruled out against real geometry -- it is one tool's own boundary nearly
#: touching the cavity's, the same class of near-coincident-geometry degeneracy this module
#: already works around for the mirror step (`_strip_seam`) and the cell-level cut
#: (`_extend_across_cell`), here inside the ordinary rib cut instead.
#:
#: **The value itself lives in `si.RIB_CUT_FUZZ_MM`, and this note stays here** because it is
#: the finding that explains it, which belongs beside the cut it was found in. A fuzz is an
#: OpenCASCADE argument in millimeters, calibrated against the kernel's own
#: `Precision::Confusion` of 1e-7 mm, so it is not a dimension of the part and a geometry module
#: holding it is indistinguishable -- to a reader, or to `tools/unit_regime.py` -- from a module
#: that was never converted to SI (IP-FC-158).
#:
#: **Chosen empirically, and it is not free of side effects at any size.** `1.0e-6` left the
#: split in place; `1.0e-5` closed it into one valid solid with the real piece's volume moved by
#: 0.0006 mm3 in 122902.77 (4.9e-9 relative) -- a snap of the near-tangent geometry together, not
#: a bulk change; `1.0e-4` and above moved the volume by tens of mm3, well past what a tangency
#: snap should cost. `1.0e-5` is three orders below `RIB_RESIDUE_M3` and four below `TAU_M`, so
#: it cannot be mistaken for tolerating a real gap.

#: How many times `cavity` will re-cut the finished wall against section 5's second pass
#: (IP-FC-143, OQ-DES-CW21) before giving up and raising `Unconverged`.
#:
#: **A round count, not a station count, because the expensive step it bounds is the cut, not
#: the fit.** The smooth-surface pass already has its own station budget (`budget`, the
#: parameter); this loop can insert well inside that budget and still be expensive, because
#: every round re-runs the rib cut and its residue/connectivity checks -- the ~150-350 s step
#: IP-FC-116 measured, not the cheaper surface fit.
#:
#: **The gap this pass exists for does not close quickly.** Tested directly before this was
#: written (IP-FC-143, 2026-09-25): uniformly tightening `tau` 5x moved most flagged stations
#: toward `t` but left the single worst one barely changed (+0.0012 mm of a 0.0531 mm deficit).
#: A handful of rounds is enough to see whether targeted insertion is converging at all without
#: paying for an open-ended retry loop on a build that will not close the gap regardless.
POST_CUT_ROUNDS = 6

#: How close (mm) a discretized section point may sit to a cell construction plane before
#: section 5's second pass drops it, on both sides of every comparison it makes.
#:
#: **Shared by `_finished_wall_gap`'s own default and `cavity`'s `finished_outer_at`, and it
#: must stay shared.** Both slice a cell-shaped solid and discretize the whole closed loop
#: rather than `open_arc`'s stripped one -- `_finished_wall_gap` for the cavity's own boundary,
#: `finished_outer_at` for the buttress-cut cell's exterior -- so the same zone has to be
#: excluded from each side of the same comparison, or the surviving points on one side would be
#: measured against a polyline whose closing chord, on the other side, still crosses it.
FINISHED_PLANE_TOL_M = 5.0e-4                # 0.5 mm

#: How far (mm) each side of a notch tool's own edge (ramp start/end, cut plane -- read via
#: `feature_stations`) section 5's second pass samples extra finely, and how far apart (mm)
#: those extra samples sit.
#:
#: **Additive, not a replacement for the uniform scan.** The uniform ~1 mm grid still runs
#: everywhere, so a defect at some other, not-yet-seen location is still caught; this only adds
#: density exactly where the mechanism this item's own investigation found (IP-FC-143) says the
#: sharp local peak actually lives -- a notch tool's own boundary, not its interior. Measured
#: 2026-09-25/26: even a 1 mm-spaced uniform scan alone landed 0.0453-0.0471 mm against the
#: acceptance check's own 0.0531 mm at the one real flagged station measured this closely --
#: consistently short by about the same amount a scan missing a sharp peak by a millimeter or
#: two would be, not a difference in what is being measured (that question is settled: section 5
#: now measures against `notched`'s real exterior, not `body`'s). Getting closer requires finer
#: sampling exactly at the peak, not everywhere -- a uniform grid fine enough to guarantee that
#: unaided (sub-millimeter, over a whole 300 mm patch) would multiply this pass's own cost by an
#: order of magnitude for resolution almost none of the patch needs.
#: **The edge, not the notch's interior.** `feature_stations` already returns exactly the
#: axial positions a rib's own ramp starts, ends, or meets the cut plane. The reason those are
#: the points this scan has to watch is that the fitted surface does not know they exist: it
#: follows the un-notched blank (section 4.2's three-dimensional identity), so a rib edge is not
#: a crease in it and is not a patch boundary for it -- `_patches` is fed `body`'s creases, not
#: these. The finished wall at a rib edge is therefore a boolean between a smooth surface and a
#: dilated tool, and a rib edge is exactly where those two have the least in common. The window
#: is centered on each one.
#: **Coarsened, 2026-09-27 (OQ-DES-CW22), now that the fit itself is front-loaded with these same
#: edges.** At 2.0/0.25 this scan alone measured 373-442 points a patch -- more than the rib cut
#: it was meant to be cheap next to -- and that was before OQ-DES-CW22 found the *uniform* scan
#: dominates the real cost anyway. Once `_refine`'s own seed already carries every notch edge
#: (added the same day, above), the fitted surface is already well-resolved there before the
#: first cut ever happens, so this scan's own job shrinks from "find the peak" to "confirm it",
#: which does not need the same density.
EDGE_SCAN_MARGIN_M = 1.0e-3                  # 1.0 mm

#: How far apart the *uniform* half of section 5's second-pass scan samples.
#:
#: **1 mm, measured rather than tied to the row count.** A 76-point scan (4x the patch's own 19
#: rows) missed the defect at `z` = -217.7270 by 2 mm and read 0.0430 mm there against the
#: acceptance check's 0.0531 mm at the exact station -- under-sampling a real, fairly sharp local
#: peak rather than measuring something different. It was a bare literal inside `cavity` until
#: IP-FC-160; it is a spacing, so it belongs here with the other spacings.
POST_CUT_SCAN_STEP_M = 1.0e-3                # 1.0 mm
EDGE_SCAN_STEP_M = 5.0e-4                    # 0.5 mm

#: How far (mm) each side of an inserted station section 5's second pass re-scans on the round
#: that follows, instead of the whole patch.
#:
#: **Measured, not assumed (OQ-DES-CW22, 2026-09-26).** One properly-bisected insertion's effect
#: on the finished wall's own thickness, on `tail_shell` `U` = 1.0: -0.023 to -0.024 mm within a
#: millimeter of it, -0.005 to -0.01 mm by 9 mm, under +-0.005 mm by 14 mm, and at most
#: +-0.0012 mm (2.4% of `TAU_M`) anywhere past 20 mm -- consistent with numerical noise at that
#: range, not a continuing effect. 20 mm keeps a margin over the 14-15 mm the effect actually
#: reached in that measurement.
#: **Why re-scanning at all is safe to skip beyond this window.** Patches are independent: a
#: change to one patch's own fit and cut cannot move another patch's cavity boundary, since each
#: contributes its own closed solid to the fuse and the fuse cannot alter geometry outside the
#: piece that changed. Within one patch, the same locality this margin measures is what makes it
#: safe to stop looking past it.
POST_CUT_RESCAN_MARGIN_M = 2.0e-2            # 20 mm

#: How many times finer the polyline a distance is *measured against* is than the sample set.
#:
#: **Three, not eight, because the sample set now carries the resolution.** When `CHECK_ARC_M`
#: was 0.3 mm this factor had to make up the difference on its own; at 0.075 mm a factor of 3
#: already puts 0.025 mm between the chords being measured against, which is a fiftieth of
#: `TAU_M`. Eight cost 40,832 points per contour on the tail -- one `discretize` and one polyline
#: build of that size for every station -- and measured 463 s a contour for accuracy nothing
#: needed.
#: **The measurement is curve-to-curve and the discretization error has to sit well below
#: `TAU_M`.** Measured 2026-09-02: comparing 160 sampled points against a 160-point
#: parameter-spaced polyline of the same contour reported 0.076 mm where the true deviation
#: was 0.003 mm -- twenty-five times over, and over `TAU_M`, so the refinement chased its own
#: chord error down to the interval floor and reported a part that does not converge.
#: `discretize` spaces by *parameter*, not arc length, so its chords cut the corners wherever
#: the curve's speed varies, which on a rounded-rectangle section is everywhere.
DENSE_FACTOR = 3

#: Stations seeded in a patch before section 5 refines it, per millimeter of patch length,
#: and the range that is clamped to. **The seed is deliberately thin and the criterion is the
#: arbiter**, which is what "spacing is derived, not tuned" means: a patch seeded with two
#: stations and left there is one where the midpoint check found the surface already within
#: `TAU_M` of the erosion. Seeding six everywhere instead cost 23 minutes a part on a tail whose
#: 59 feature stations make 60 patches, most of them a fraction of a millimeter long, and
#: bought nothing the criterion did not already guarantee.
#:
#: **That cost figure is stale and must not be quoted again: it prices a construction this module
#: no longer performs.** The 60 patches came from splitting at every rib end, and `cavity` now
#: takes its features from `feature_stations(body, ...)` -- the un-notched blank, which carries no
#: rib edges -- so **every build of both kinds reports `patch 1/1`**. Re-measured 2026-10-14 with
#: `SEED_MAX` raised from 6 to 24, one patch each: a `nose_cowl_shell` at `U` = 4 costs **23 %**
#: more and a `tail_shell` at `U` = 0.5 **33 %** more, not minutes. The second half of the note
#: above is also wrong as a general claim -- generous seeding does buy something the criterion
#: does not guarantee, because `_refine` stops at the *first* subdivision inside `TAU_M` and so
#: accepts a coarse fit that happens to pass: at `U` = 4 the nose goes 0.01530 -> 0.00710 mm on
#: seeding alone. What the criterion guarantees is `TAU_M`, and `TAU_M` = 0.05 is five times
#: `WALL_TOL_M`. Section 6.8.3 has both measurements; what to do is OQ-DES-CW31.
#: A patch at least this long is seeded with the six stations a C2 fit needs; a shorter one is
#: seeded with its two ends and left for section 5 to subdivide if the erosion turns out not to
#: be straight across it. Below six rows `approximate` cannot produce C2 at all -- it raises
#: `NCollection_Array1::Value`, measured 2026-09-02 -- so this is where the continuity ladder
#: in `_fit` gets its rows from.
SEED_LONG_M = 3.0e-3                         # 3.0 mm
SEED_MIN = 2
SEED_MAX = 6

#: Target spacing, in millimeters, for the uniform samples a section is refit through, and the
#: range the resulting count is clamped to. See `eroded_body` for why the spacing has to be
#: uniform and why there is a ladder above it.
SAMPLE_SPACING_M = 2.5e-4                    # 0.25 mm
SAMPLE_MIN = 400
SAMPLE_MAX = 3000

#: How far a section may move when it is refit as one B-spline, in millimeters. A tenth of
#: `TAU_M`, because the refit is of the *exterior* the wall is measured from: an error here is
#: not a fitting error to be refined away but a changed part, and it would show up in the
#: wall-thickness check as a bias no station disagrees with.
REFIT_TOL_M = 5.0e-6                         # 0.005 mm

#: The fuzzy-tolerance ladder for the one boolean that needs one is `si.CUT_FUZZ_LADDER_MM`,
#: for the same reason as the fuzz above: it is an OpenCASCADE argument in millimeters, not a
#: dimension of the part. Its ceiling is a fifth of `TAU_M`, which bounds the whole mechanism --
#: whichever rung answers, the section cannot have moved by more than that, and `TAU_M` is itself
#: a twelfth of the wall.

#: Below this area, in square millimeters, a clipped notch section is a tangency artifact and
#: not a notch. The narrowest notch the design has is `buttress_cut_thickness` = 0.1 mm wide,
#: so even a 0.1 mm long one encloses 0.01 mm2 -- four orders above this.
SLIVER_AREA_M2 = 1.0e-12                     # 1.0e-6 mm2

#: Below this perimeter, in millimeters, a loop left by the notch subtraction is boolean debris
#: rather than a hole. See `_one_region`, which records why the floor sits where it does and
#: what it is checked against.
SLIVER_LENGTH_M = 1.0e-5                     # 0.01 mm

#: How far inside its own end a station may sit. Sectioning exactly at a planar end returns the
#: end face's boundary rather than the body's, which is the same curve for a prismatic part and
#: not for this one.
END_INSET_M = 1.0e-6                         # 0.001 mm

#: How far past each open end the cavity is carried, so the ends are actually open. Any value
#: clear of `END_INSET_M` does; 1 mm is far enough to be unambiguous and short enough to stay
#: inside the blank's own bounding box arithmetic.
END_OVERRUN_M = 1.0e-3                       # 1.0 mm

#: Two stations closer than this are one station.
Z_TOL_M = 1.0e-9                             # 1e-6 mm

#: Slack on the P1 slope assertion, in degrees, for the discretization the check runs on.
SLOPE_SLACK_RAD = 8.726646259971648e-3       # 0.5 deg

#: Angular half-window, in bins of one degree, searched when measuring a point against a
#: polyline. Both contours are star-shaped about the section centroid -- a 1.3 mm slot in a
#: body tens of millimeters across leaves them so -- which makes the nearest segment a local
#: one and turns an O(n*m) scan into an O(n) one. 25 degrees is far wider than any nearest
#: point observed and is what makes the pruning safe rather than merely fast.
ANGLE_WINDOW_RAD = 0.4363323129985824        # 25 deg

# **Do not test a section for emptiness with `Face.Area`.** A planar face built on a single
# closed periodic B-spline -- which is exactly what `smoothed()` produces and what every
# section here is -- reports an area that is simply wrong, while its geometry is right.
# Measured 2026-09-02 at three stations on the tail:
#
#     station     wire signed area   Face.Area    offset(-0.6) area
#     -97.9004         9912.153       7588.258         9683.637
#     -60.0000         7048.147       5800.412         6856.579
#     -42.5001         5045.318       5029.483         4883.383
#
# The signed area of the wire matches the un-refit section to 1e-5 relative, the perimeter
# matches to 1e-5, and the offsets match the un-refit section's offsets to 1e-5 -- so nothing
# about the curve is wrong. Only `Face.Area` is, and it is wrong by up to 23% and by a
# different amount at every station, which makes it read as a real geometric signal. This is
# `Shape.Volume` on a NURBS solid one dimension down (OQ-DES-CW12). Count faces, or take the
# signed area of the discretized wire.


def note(text):
    """One progress line, to stderr, flushed.

    **A build that says nothing for twenty minutes is indistinguishable from a hung one**, and
    this one legitimately takes that long: every station is three kernel booleans on a NURBS
    section, and a cowl has scores of them. Without this the only way to tell work from a hang
    is to watch the process's CPU time from outside, which is not a thing anyone should have to
    do to find out whether their machine is busy on purpose.
    """
    sys.stderr.write('    %s\n' % text)
    sys.stderr.flush()


class PreconditionFailed(Exception):
    """A property section 2 relies on does not hold of this input.

    Raised rather than worked around. Each of the three is a statement about the *design*,
    not about the kernel, so one failing means a part is outside the domain the method was
    written for and the answer is to say which station and stop -- not to emit the knife edge,
    which renders, exports, passes `isValid()` and resurfaces as a stress singularity in a
    UC-8 result nobody re-derives by hand.
    """


class Unconverged(Exception):
    """Section 5's floor was reached with the deviation still above `TAU_M`.

    **A refusal carries the shape its own measurement was taken on.** Measured 2026-10-29: the
    post-cut pass refused a `tail_shell` at `U` = 3.0 reporting the finished wall closed to
    0.0001 mm at `z` = -73.1818, and the cut cavity that reading came from was destroyed as the
    exception propagated -- so the one question the refusal raises, what the geometry actually
    looks like there, needed another 1.94 hour build to ask. `shape` is that shape and `z` is the
    station the worst reading was at, both `None` where a refusal has neither to offer.

    **Nothing is written to disk from inside the construction.** A reference costs nothing and a
    caller that wants the evidence kept exports it -- the same division `shell_solid`'s `stages`
    already uses, and the reason this is not a parameter: a refusal has the shape whether or not
    anyone asked in advance, which is the whole point, since nobody predicts which build refuses.
    `wall_measure.refusals` is the writing side.

    The shape is the one the message is about, never a copy and never rebuilt for the occasion:
    the cut cavity for the rib-cut and post-cut refusals, the sewn compound for a mirror or
    extension that would not close, the finished wall for `shell_solid`'s own two checks, and the
    fitted surface for the pre-cut station budget.
    """

    def __init__(self, message, shape=None, z_m=None, rounds=()):
        Exception.__init__(self, message)
        #: The shape the refusal's measurement was taken on, or `None`. A reference, not a copy.
        self.shape = shape
        #: The station the worst reading was at **in meters**, or `None` when the refusal is not
        #: about one.
        self.z_m = z_m
        #: Per round of the post-cut pass, which intervals were flagged and how badly -- empty for
        #: a refusal that is not the post-cut pass's.
        #:
        #: **Why the list and not just its length.** The message reports a count, and a count
        #: cannot distinguish the two readings this item is stuck between: round 1 flags 19 of 38
        #: intervals and round 2 flags 46 of 57, and that is either the same deficit seen at finer
        #: spacing or a *different* surface, because round 1's own insertions re-fit the patch
        #: before round 2 measures it. Those predict different things about where the flags sit --
        #: the same `z` regions, or moved -- and the counts are identical under both. Each entry is
        #: `{'round', 'worst_m', 'worst_z_m', 'intervals'}` with `intervals` a tuple of
        #: `(patch_index, interval_index, z_lo_m, z_hi_m, gap_m)`, all lengths in meters.
        self.rounds = tuple(rounds)


# --------------------------------------------------------------------------------
# Plane geometry, in the layer plane
# --------------------------------------------------------------------------------

#: Slack, in steps, when counting how many whole steps fit across a span. One part in a
#: billion: fifteen thousand times larger than the float noise it absorbs and nine orders
#: smaller than one step, so it can never turn a genuinely fractional count into a whole one.
STEP_SLACK = 1.0e-9


def _parallel_to(axis, normal, tol=None):
    """Is `axis` parallel or antiparallel to `normal`, both unit vectors?

    Dimensionless on both sides: a dot product of two unit vectors against unity. Factored out
    because `_extend_across_cell` and `_strip_seam` ask it identically, and because written
    inline it reads as a bare `1.0` that an audit has to classify twice.
    """
    return abs(abs(axis.dot(normal)) - 1.0) < (CELL_DIRECTION_TOL if tol is None else tol)


def _steps(span, step, minimum, maximum=None):
    """How many whole steps of `step` fit across `span`, **independently of the unit both are
    measured in**, clamped to `minimum` and optionally to `maximum`.

    `int(span / step)` is not unit-invariant, and this conversion is how that was found rather
    than something it introduced. The post-cut scan takes a window of `EDGE_SCAN_MARGIN_M`
    either side of a notch edge, so the span is exactly two margins -- in millimeters, an edge
    at -10.1006 gives `-9.1006 - -11.1006 = 2.0` exactly and `2.0 / 0.5 = 4`; in meters the
    same subtraction gives a ratio of 3.9999999999999964, which truncates to **3**. Measured:
    one of the nose's four notch edges flipped that way, taking the edge-focused scan from 20
    points to 19.

    **Four further counts came through here on 2026-11-01, and the change moved no geometry.**
    `eroded_arc`'s sample count, the superseded `eroded_body`'s, `fit_samples` and
    `check_samples` all read `int(length / spacing)` with both operands in meters. They were
    routed through this helper because a count that depends on the unit its inputs are written in
    is a defect on its own terms, and the result was verified rather than assumed:

    * On the nose all four sit on their clamp floor -- 400, 400, 120 and 480 -- so the truncation
      is unreachable there, and `nose_cowl_shell` reproduced every figure exactly.
    * On the tail `fit_samples` and `check_samples` clear their floors, at 191 and 957, so the
      truncation *is* live. 957 is the interesting one: the perimeter is 191.4 mm and the spacing
      0.2 mm, which puts the ratio on an integer boundary, exactly where a slack term could move
      a count. It does not -- `tail_shell` came back with 191 and 957 unchanged and its wall
      unmoved at 23617.3047 mm3.
    * `eroded_body` is superseded and has no live caller, so its site is inert either way.

    **A regex is not enough to find this class, which is why `unit_regime.py --counts` exists.**
    The sweep that found these three was written as `int\\([^)]*/[^)]*` and silently missed the
    two `eroded_arc` sites, because `int(si.length_m(arc) / SAMPLE_SPACING_M)` has a closing
    parenthesis before the divide. Both were found by reading, which does not scale.

    The floor is taken with `STEP_SLACK` of slack rather than the arithmetic being left to land
    where it falls. Truncation is kept, not replaced by rounding: a span of three and a half
    steps still yields three, which is what every caller here means. The two clamps commute,
    every `minimum` here being at or below its `maximum`, so this returns what
    `max(minimum, min(maximum, int(...)))` did at the call sites it replaced.
    """
    count = max(int(span / step + STEP_SLACK), minimum)
    return count if maximum is None else min(count, maximum)


def _signed_area(pts):
    """Twice the signed area of a closed polyline, positive counter-clockwise about +z.

    Unit-homogeneous: the return carries `pts`'s unit squared. Everything here works in meters,
    so it is square meters.
    """
    total = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        total += x1 * y2 - x2 * y1
    return total


def _wire_area_m2(wire, n=200):
    """The area a closed wire encloses in square meters, from its own points rather than from
    `Face.Area` -- see the note above on why `Face.Area` is not usable here.

    `discretize` hands back kernel points, so millimeters; they cross into SI here.
    """
    pts = [(si.m(p.x), si.m(p.y)) for p in wire.discretize(Number=n)]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return abs(_signed_area(pts)) / 2.0


def _seg_distance(px, py, ax, ay, bx, by):
    """Distance from a point to a segment. Point-to-segment rather than point-to-point
    because section 5 measures against `TAU_M` = 0.05 mm and the sampling interval is 1 mm."""
    dx, dy = bx - ax, by - ay
    den = dx * dx + dy * dy
    if den <= 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / den
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class _Polyline(object):
    """A polyline you can measure many points against at once, closed by default.

    **Vectorised because the measurement, not the geometry, was the cost.** Section 5 compares
    every sample of a contour against a dense polyline of another, both sides, at every
    midpoint of every patch -- and the sampling has to resolve a 1.3 mm rib, which puts
    thousands of points on each side. In pure Python that measured 70 s per contour and made
    the whole construction unaffordable at the resolution it actually needs. The arithmetic is
    a point-to-segment distance, which is the same three lines for every pair, so it belongs in
    numpy rather than in a loop.

    **`closed=False` for an open cell arc, and that is not optional.** The default wraps the
    last point back to the first with `np.roll`, which is right for a full loop and wrong for
    an open one: it silently adds a chord straight across the two cut-plane ends, and a point
    near that end -- which is exactly where an eroded interior arc's own ends sit, by
    construction -- then measures as a few nanometers from the *chord* rather than from the
    true exterior, reporting a wall gap of zero instead of `t`. Measured on the tail at
    `U` = 0.5: the worst wall error read exactly 0.6000 mm, unmoving across four refinement
    passes, because the check was seeing the chord, not the surface.

    Queries run in chunks: the full (points x segments) matrix would be hundreds of megabytes
    at the resolutions this now uses, and nothing is gained by materialising it at once.
    """

    CHUNK = 256

    def __init__(self, pts, closed=True):
        self.pts = pts
        a = np.asarray(pts, dtype=float)
        b = np.roll(a, -1, axis=0)
        if not closed:
            a = a[:-1]
            b = b[:-1]
        self.ax, self.ay = a[:, 0], a[:, 1]
        self.dx, self.dy = b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]
        self.den = self.dx * self.dx + self.dy * self.dy
        self.den[self.den <= 0.0] = 1.0e-300

    def distances(self, points):
        """Distance from each of `points` to this polyline, as an array."""
        q = np.asarray(points, dtype=float)
        out = np.empty(len(q))
        for lo in range(0, len(q), self.CHUNK):
            hi = min(lo + self.CHUNK, len(q))
            px = q[lo:hi, 0][:, None]
            py = q[lo:hi, 1][:, None]
            t = ((px - self.ax) * self.dx + (py - self.ay) * self.dy) / self.den
            np.clip(t, 0.0, 1.0, out=t)
            ex = px - (self.ax + t * self.dx)
            ey = py - (self.ay + t * self.dy)
            out[lo:hi] = np.sqrt(np.min(ex * ex + ey * ey, axis=1))
        return out

    def distance(self, px, py):
        return float(self.distances([(px, py)])[0])


# --------------------------------------------------------------------------------
# Sections and the erosion
# --------------------------------------------------------------------------------

def _slice_wires(shape, z_m):
    """The shape's section at `z_m` meters, as kernel wires.

    The normal is a direction and carries no unit; the offset is a position and so converts.
    """
    return shape.slice(App.Vector(0, 0, 1), si.mm(z_m))


def smoothed(wire, n, tol_m=REFIT_TOL_M):
    """One closed cubic B-spline whose poles are `n` samples of a section, replacing the fragment
    chain OCC returns.

    **A sample is not a pole, and this function hands the samples in as the poles.** The `n`
    points are *observations* of `wire` -- `discretize(Number=n)` positions along it -- and they
    are passed to `Part.BSplineCurve(pts, ...)` as that curve's own *control points*, so the
    curve does **not** pass through them. Measured 2026-11-02 on a 10 mm circle sampled at 12
    points: the curve misses its own samples by 0.177923 mm and sits 0.178070 mm off the circle,
    while `interpolate()` on those same 12 samples honors every one exactly and holds the circle
    to 0.002571 mm -- 69x closer from identical observations. That is why this is named
    *smoothed* and why the deviation returned below has to be measured rather than assumed zero.
    It also means `n` is one knob driving two separate things -- where the arc is observed, and
    how many degrees of freedom the fit gets -- which is OQ-DES-CW43's subject.

    **This is what makes the erosion possible at all, and it is not a nudge.** Sectioning the
    conditioned blank returns the section as one edge per surface patch: each edge is a
    `BSplineCurve` approximating that patch's plane intersection. How many edges, and how short,
    is set by how each imported shape is divided into patches -- a property of that shape and
    its export, not of the part kind, and it will change as shapes do. **The figures that follow
    are today's tail and do not carry to any other shape.** Measured 2026-11-27: a full tail
    section has 64 such edges, the shortest 0.046 mm at z = -10; a tail cell's arc (what
    `eroded_arc` offsets) has 32. Today's nose, for contrast: 32 around a full section, the
    shortest 0.40 mm at `U` = 3, and 4 in a cell's arc. (OQ-DES-CW37 weighs offsetting the raw
    arc first, with its result checked, on every shape.) On the tail, the smaller
    forward sections bring the shortest under 0.05 mm, and OCC's 2-D offset refuses that input:
    measured 2026-09-02 on the tail over 81 stations, 19 returned
    `makeOffset2D: result of offsetting is null!`, every one of them forward of z = -42.5 where
    the section has shrunk enough to bring the fragments below a tenth of a millimeter. Neither
    join style, nor `intersection`, nor `removeSplitter`, nor a 1600-point polygon changed any
    of them; a single B-spline built from the same points as its poles offset correctly on the
    first try. (That 2026-09-02 note said "through the same points", which the paragraph above
    corrects: the curve was never made to pass through them, and no reading of that measurement
    depends on it having done so -- what mattered was replacing 64 fragments with one curve.)

    That is IP-FC-54's failure exactly -- the algorithm document's section 7 predicts it and
    warns that hunting for an offset distance that works leaves the defect in place. The defect
    here is the fragmentation, so the fragmentation is what is fixed.

    **Every station is smoothed, not only the ones that fail.** Two constructions across a stack
    of contours would put a systematic step between a station offset directly and its neighbor
    offset from a refit, and the path that runs on 62 stations of 81 is not the path that gets
    exercised when something breaks.

    The refit is *verified*, which is the whole difference between substituting a curve and
    assuming one: the original wire is sampled densely and every sample must lie within `tol_m`
    of the new curve, or the build stops. Without that this would be a silent change to the
    exterior the wall is measured from.
    """
    pts = wire.discretize(Number=n)
    # Kernel points on both sides of the comparison, so the threshold crosses to millimeters
    # rather than the points crossing to meters: these points go straight into
    # `Part.BSplineCurve` without any arithmetic on them, and converting out and back would
    # only add rounding to the curve the wall is measured from.
    if pts[0].distanceToPoint(pts[-1]) < si.mm(Z_TOL_M):
        pts = pts[:-1]
    curve = Part.BSplineCurve(pts, None, None, True, 3, None, False)
    shape = curve.toShape()

    # Measured against a dense polyline of the new curve rather than by `distToShape` per
    # point, and measured from `wire`'s own samples rather than from `pts`: the curve does not
    # pass through `pts` at all (they are its poles, see above), so the quantity that matters is
    # how far the curve sits from the *arc*, everywhere -- not how far it sits from the points
    # it was built out of. 4n `distToShape` calls on a B-spline also cost more than the erosion
    # they are guarding. An earlier version of this comment said the curve "interpolates the `n`
    # samples exactly", which is false and was measured so on 2026-11-02; the check below was
    # already measuring the right thing, so only the stated reason was wrong.
    dense = _Polyline([(si.m(p.x), si.m(p.y))
                       for p in shape.discretize(Number=4 * n)])
    worst_m = float(dense.distances(
        [(si.m(p.x), si.m(p.y)) for p in wire.discretize(Number=2 * n)]).max())
    return Part.Wire(shape), worst_m


def eroded_body(wire, t_m, z_m, tol_m=REFIT_TOL_M):
    """The refit section, its face, and the face eroded by `t_m` -- refining until all three work.

    **Superseded 2026-09-21 by the cell/arc method (`cell_boundary_planes`, `open_arc`,
    `eroded_arc`) and not safe to call on a symmetry-cell section.** `cavity()` no longer calls
    this: `wire` here is fit as one periodic B-spline through every point of the raw loop, which
    is only correct for a genuinely closed, construction-boundary-free exterior. A cell's own
    section (`half`/`octant`, `tip.Body`) is a closed loop only topologically -- part of it is
    the cell's own straight construction edge -- and fitting a single periodic curve through
    that is exactly the anti-pattern `cell_boundary_planes`'s own comment names: it cannot hold
    the straight edge straight and the curved OML edge curved at the same point, so it rounds
    the corner. `check_cowl_interior.rib_gap()` called this on cell input until that was found
    to be the cause of a P3 failure on essentially every real station (0.016-0.026 mm, not
    converging with more samples, because the corner it was rounding is a fixed feature of the
    section rather than a sampling shortfall) -- fixed by moving `rib_gap()` to `open_arc` /
    `eroded_arc`, the same route `cavity()` takes. Kept here, unused, only because it remains a
    correct implementation of the different problem it was written for: a wire with no
    construction boundary at all.

    **Uniform sampling, and a ladder rather than one attempt.** Measured 2026-09-02 on the nose
    at z = -29.79, a 355 mm section, every refit verified against the original wire:

        413 points spaced by deflection    moved 0.0027 mm   offset FAILED
        300 points spaced uniformly        moved 0.0219 mm   offset ok
        600 points spaced uniformly        moved 0.0065 mm   offset ok
       1200 points spaced uniformly        moved 0.0019 mm   offset ok

    Deflection sampling puts points where the curvature is, which is the right instinct and the
    wrong result: the uneven spacing leaves the interpolant with local wiggles, and a 0.6 mm
    offset of a wiggle self-intersects and returns null. The count is not what decides it --
    413 uneven points fail where 300 even ones succeed -- so the fix is the spacing, and the
    ladder is there because the *deviation* still needs enough points to come inside `tol`.

    Both conditions are checked on every rung, and reaching the end of the ladder is a failure
    to report rather than a coarser answer to accept.
    """
    n0 = _steps(si.length_m(wire), SAMPLE_SPACING_M, SAMPLE_MIN, SAMPLE_MAX)
    why = None
    for n in (n0, 2 * n0, 4 * n0):
        refit, moved_m = smoothed(wire, n, tol_m)
        if moved_m > tol_m:
            why = ('refitting at %d points moved the section %.6f mm, over the %.6f mm '
                   'allowed' % (n, si.mm(moved_m), si.mm(tol_m)))
            continue
        face = Part.Face(refit)
        try:
            inner = face.makeOffset2D(-si.mm(t_m), 0, False, False, True)
        except Exception as exc:                       # noqa: BLE001 -- reported below
            why = ('the refit at %d points (%.6f mm) would not offset: %s'
                   % (n, si.mm(moved_m), exc))
            continue
        if inner is None or not inner.Faces:
            why = 'the refit at %d points offset to nothing' % n
            continue
        return refit, face, inner
    raise PreconditionFailed(
        'P3: no refit of the %.3f mm section at z = %.4f mm both reproduced it and eroded by '
        '%.4f mm. Last: %s. The wall is measured from this curve, so a refit that does not '
        'reproduce the section is a changed exterior, and one that will not offset is the '
        'IP-FC-54 failure.' % (si.mm(si.length_m(wire)), si.mm(z_m), si.mm(t_m), why))


# --------------------------------------------------------------------------------
# The symmetry cell -- design authority is cowl_interior_surface.md section 4.5
# --------------------------------------------------------------------------------
#
# **Every operation below runs on the un-mirrored cell body, never on a full or reconstructed
# part.** `body` is `half` for the tail and `octant` for the nose -- a real solid, cut from the
# blank by the same masks that bound the cutting tools, so its section at any station is a
# closed loop only because it carries the cell's own flat construction faces alongside the true
# OML arc. Two prior attempts (`lower_sym`, and mirroring the finished cavity after fitting one
# periodic surface through the whole loop) both treated that loop as if it were the true
# exterior and fitted a closed, periodic surface through it -- which cannot hold a straight
# construction edge straight and a curved OML edge curved at the same point, so it rounds the
# corner, and the two halves' surfaces then meet only approximately once mirrored back
# together. That approximate meeting is what `removeSplitter` could not clean up: a near-zero
# area sliver face at the seam, and a `fuse`/cut that failed on it with `ValueError: Null shape`
# even though each half was individually valid.
#
# The fix removes the corner from the problem rather than refining against it: the cell's own
# flat faces are found directly from its geometry (`cell_boundary_planes`), the construction
# edges they contribute to each section are stripped out before anything is fitted
# (`open_arc`), and the surface fitted through what remains is genuinely open -- no periodic
# flag, no seam. The flat boundary is restored afterwards as its own exact flat face
# (`_lid`, `_side_caps`), which is what makes the later mirror-fuse exact rather than
# approximate: a mirror of an exact flat face is that same face, not a near-duplicate of it.


#: How far a face's own plane may sit from the origin and still count as passing through it.
#: A nanometer. **This was `1.0e-6` sharing one `tol` argument with two dimensionless tests** --
#: whether a normal has a z component, and whether two normals are the same direction -- and the
#: conversion is what separated them: a position-to-plane distance is a length and the other two
#: are components of a unit vector, so one number could not carry both after the units moved.
CELL_ORIGIN_TOL_M = 1.0e-9

#: How far a unit normal's component may stray from zero, and how far two unit normals may
#: differ, and still count as equal. Dimensionless, and unchanged by the conversion.
CELL_DIRECTION_TOL = 1.0e-6

#: How close a point must lie to a cell plane to count as on it. A nanometer, from the
#: `1.0e-6` mm the edge-classification tests used.
CELL_PLANE_TOL_M = 1.0e-9

#: How close two edge ends must be to count as joined when a section's arc is chained back
#: together. A nanometer, from `_chain`'s own `1.0e-6` mm.
CHAIN_TOL_M = 1.0e-9

#: How close a cell arc's own end must lie to one of the cell's planes. Looser than
#: `CELL_PLANE_TOL_M` by six orders deliberately -- this one classifies an end that the offset
#: has already moved, where the others test an edge of the exact section. 1e-3 mm as before.
ARC_END_TOL_M = 1.0e-6


def cell_boundary_planes(cell, tol_m=CELL_ORIGIN_TOL_M, direction_tol=CELL_DIRECTION_TOL):
    """The symmetry cell's own flat construction faces, as unit normals through the origin.

    **Found from the cell's own geometry, not from the mirror chain that reassembles it.** The
    nose's octant is bounded by two of its three eventual mirrors -- the diagonal and the `x`
    plane -- and not by the third, `y = 0`, which only becomes a boundary once the diagonal
    mirror has already produced a quadrant. Reading the planes off `cell` directly is what makes
    this correct for both cowls without having to say, in code, which mirrors are cell walls and
    which are reassembly steps.

    A cell wall is planar, perpendicular to the layer plane (its normal has no `z` component --
    every wall here contains the part's own axis), and passes through the origin, which is what
    tells it apart from the two z-end mask faces (planar but normal along `z`) and from the OML
    itself (never planar). `octant_mask`'s own size limit contributes a fourth planar face on
    some builds; it survives the `common` only where the mask happens to reach past the real
    body, and even then it fails the origin test, so it is excluded without having to be named.
    """
    planes = []
    for f in cell.Faces:
        if not isinstance(f.Surface, Part.Plane):
            continue
        normal = f.Surface.Axis
        normal.normalize()
        if abs(normal.z) > direction_tol:
            continue
        # A position dotted with a unit normal is the plane's distance from the origin, so it
        # is a length and crosses into SI; the two normal tests above and below are on a unit
        # vector and carry no unit at all.
        if abs(si.m(f.Surface.Position.dot(normal))) > tol_m:
            continue
        if not any((normal - p).Length < direction_tol
                   or (normal + p).Length < direction_tol for p in planes):
            planes.append(normal)
    if not planes:
        raise PreconditionFailed(
            'the body has no flat face through its own axis and perpendicular to the layer '
            'plane -- it was not reduced to a symmetry cell before this ran '
            '(cowl_interior_surface.md section 4.5)')
    return planes


def _on_plane(edge, planes, tol_m):
    """True when every one of seven samples along `edge` lies within `tol_m` of some plane.

    A point dotted with a unit normal is a distance, so the comparison is a length one and the
    sample crosses into SI where it is taken. The curve parameters are not lengths.
    """
    lo, hi = edge.FirstParameter, edge.LastParameter
    for i in range(7):
        p = si.point_m(edge.valueAt(lo + (hi - lo) * i / 6.0))
        if not any(abs(p[0] * n.x + p[1] * n.y + p[2] * n.z) < tol_m for n in planes):
            return False
    return True


def _chain(edges, tol_m=CHAIN_TOL_M):
    """`edges` reordered tail to head into one open run, or a failure if they do not chain.

    Not assumed of `wire.Edges` order, because what is being reordered here is *the edges left
    after removing some of a closed wire's edges* -- a subset the wire's own traversal order
    was never a promise about once part of it is gone.
    """
    remaining = list(edges)
    chain = [remaining.pop(0)]
    tol_mm = si.mm(tol_m)
    while remaining:
        # Kernel points on both sides, so the threshold crosses to millimeters rather than
        # every vertex crossing to meters -- the points themselves are never stored or
        # computed with, only compared.
        tail = chain[-1].Vertexes[-1].Point
        for i, e in enumerate(remaining):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if tail.distanceToPoint(a) < tol_mm:
                chain.append(remaining.pop(i))
                break
            if tail.distanceToPoint(b) < tol_mm:
                chain.append(e.reversed())
                remaining.pop(i)
                break
        else:
            raise PreconditionFailed(
                'a cell section\'s arc edges do not chain into one open run once its '
                'construction boundaries are removed')
    return chain


def open_arc(wire, planes, tol_m=CELL_PLANE_TOL_M):
    """The true-exterior portion of a cell section: `wire` with its construction edges removed.

    Returns `(arc, plane_at_start, plane_at_end, flip)`. For the tail's one plane the two ends
    are the same plane, by construction -- the half's section is a "D", cut once. For the
    nose's two planes the ends differ, and `plane_at_start` is always `planes[0]` -- but which
    physical end of `arc` that actually is depends on wherever OCC happened to start it, which
    is not a promise this function relies on.

    **`flip` says whether a caller's own discretization of `arc` needs reversing to reach that
    order, and every caller must apply it themselves rather than trust `arc`'s own vertex order
    or a `reversed()` copy of it.** Measured on the nose's octant: `Part.Wire`, both as built
    here and after calling its own `.reversed()`, can report `Vertexes[0]` at the same physical
    point regardless of the edge order or orientation handed to the constructor -- so neither
    the edge list going in nor the wire's topological orientation coming out is a reliable
    handle on which end its own `Vertexes`/`discretize` will call first. A plain Python list of
    points has no such ambiguity, which is why every consumer here (`_smoothed_open`,
    `open_contour`, `eroded_arc`) discretizes `arc` itself and then reverses the *list*, once,
    using `flip`, rather than asking a wire to have been built facing the other way.
    """
    keep = [e for e in wire.Edges if not _on_plane(e, planes, tol_m)]
    if not keep:
        raise PreconditionFailed(
            'a cell section has no arc left once its %d construction boundary(ies) are '
            'removed -- every edge of this section lies in a cell plane' % len(planes))
    arc = Part.Wire(_chain(keep, tol_m))
    if arc.isClosed():
        raise PreconditionFailed(
            'a cell section\'s arc came back closed once its construction boundaries were '
            'removed -- the body was not actually reduced to a cell')
    if len(planes) == 1:
        return arc, planes[0], planes[0], False

    def which(point):
        p = si.point_m(point)
        for i, n in enumerate(planes):
            if abs(p[0] * n.x + p[1] * n.y + p[2] * n.z) < ARC_END_TOL_M:
                return i
        raise PreconditionFailed(
            'a cell arc\'s end at (%.4f, %.4f, %.4f) mm is not on any of its %d construction '
            'planes to %g mm'
            % (si.mm(p[0]), si.mm(p[1]), si.mm(p[2]), len(planes), si.mm(ARC_END_TOL_M)))

    probe = arc.discretize(Number=10)
    i0, i1 = which(probe[0]), which(probe[-1])
    if i0 == i1:
        raise PreconditionFailed(
            'a cell arc\'s two ends are both on the same construction plane, but the cell has '
            '%d of them -- each end should sit on a different one' % len(planes))
    return arc, planes[0], planes[1], i0 != 0


def _resample_open(dense, n):
    """`n` points along the open polyline `dense`, evenly spaced by arc length, ends preserved
    exactly -- the open-arc counterpart of `contour`'s arc-length resampling."""
    cum = [0.0]
    for i in range(len(dense) - 1):
        x1, y1 = dense[i]
        x2, y2 = dense[i + 1]
        cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))
    total = cum[-1]
    if total <= 0.0:
        raise PreconditionFailed('a cell arc has zero length')
    out = []
    j = 0
    for k in range(n):
        target = total * k / float(n - 1)
        while j + 2 < len(dense) and cum[j + 1] < target:
            j += 1
        span = cum[j + 1] - cum[j]
        f = 0.0 if span <= 0.0 else (target - cum[j]) / span
        x1, y1 = dense[j]
        x2, y2 = dense[j + 1]
        out.append((x1 + f * (x2 - x1), y1 + f * (y2 - y1)))
    return out


def _disc(wire, n, flip):
    """`wire.discretize(Number=n)`, reversed if `flip` -- see `open_arc`."""
    pts = wire.discretize(Number=n)
    return list(reversed(pts)) if flip else pts


def open_contour(wire, n, flip=False):
    """`n` points along an open arc, evenly spaced by arc length, and the dense polyline they
    were taken from -- the open-arc counterpart of `contour`, with no anchor or wraparound
    needed, since the two ends are already the cell's own construction boundary."""
    dense = [(si.m(p.x), si.m(p.y))
             for p in _disc(wire, max(DENSE_FACTOR * n, 400), flip)]
    return _resample_open(dense, n), _Polyline(dense, closed=False)


def _smoothed_open(wire, n, flip, tol_m=REFIT_TOL_M):
    """`smoothed`'s open counterpart: one open cubic B-spline whose poles are `n` samples of
    `wire`, verified the same way. The deviation it returns is in meters.

    See `smoothed` on why the samples are not points the curve passes through, and on `n` being
    a single knob over both the sampling and the fit.
    """
    pts = _disc(wire, n, flip)
    curve = Part.BSplineCurve(pts, None, None, False, 3, None, False)
    shape = curve.toShape()
    dense = _Polyline([(si.m(p.x), si.m(p.y))
                       for p in shape.discretize(Number=4 * n)], closed=False)
    worst_m = float(dense.distances(
        [(si.m(p.x), si.m(p.y)) for p in _disc(wire, 2 * n, flip)]).max())
    return Part.Wire(shape), worst_m


def eroded_arc(arc, t_m, z_m, p_start, p_end, flip, tol_m=REFIT_TOL_M, record=None):
    """The open arc, refit and offset inward by `t_m`, its two ends snapped exactly onto the
    cell's own planes. Returns `(x_m, y_m)` pairs.

    **"Refit" here means smoothed, not interpolated.** `_smoothed_open` samples `arc` at `n`
    points and uses those samples as a cubic B-spline's poles, so the curve approximates the arc
    rather than passing through the observations -- and `REFIT_TOL_M` bounds how far it may sit
    from the arc, which is the only sense in which it is a fit. `n` therefore sets the sampling
    and the fit's degrees of freedom at once; see `smoothed` and OQ-DES-CW43.

    **`record`, when given a dict, is filled with which rung of the ladder below succeeded**, and
    that is not diagnostic decoration -- it is the one thing that makes a changed wall volume
    attributable (OQ-DES-CW36). The rung is selected by whether `makeOffset2D` happens to refuse
    the one before it, so two builds of the same part can come out on different rungs and the
    rungs produce contours up to 2.0e-4 mm apart. Measured 2026-11-01: a station position
    differing by one unit in the last place, 7.1e-15 mm, is enough to flip one. Without the rung
    in the log, a wall volume that moves by 4e-6 looks like a mystery; with it, it is one line.

    **Snapped, not trusted.** An inward 2-D offset moves each point along the curve's own local
    normal, which for a genuinely symmetric exterior crossing its own cell plane head-on is
    already that plane's direction -- but `body` is not guaranteed exactly symmetric (IP-FC-138
    is the separate, still-open investigation into why), and the offset has no way to know the
    plane exists at all. Projecting the two ends onto it exactly is what makes the eventual
    mirror-fuse exact rather than approximate: both halves' surfaces then meet at bit-identical
    points, not merely close ones.

    **The refit curve is built by `_smoothed_open` from `arc` in the already-canonical order**
    (`flip` applied there), so its own start and end need no further reordering here -- only the
    offset's own start/end get snapped, to `p_start`/`p_end` respectively.
    """
    n0 = _steps(si.length_m(arc), SAMPLE_SPACING_M, SAMPLE_MIN, SAMPLE_MAX)
    why = None
    for rung, n in enumerate((n0, 2 * n0, 4 * n0)):
        refit, moved_m = _smoothed_open(arc, n, flip, tol_m)
        if moved_m > tol_m:
            why = ('refitting the arc at %d points moved it %.6f mm, over the %.6f mm '
                   'allowed' % (n, si.mm(moved_m), si.mm(tol_m)))
            continue
        try:
            offset = refit.makeOffset2D(-si.mm(t_m), 0, False, True, True)
        except Exception as exc:                        # noqa: BLE001 -- reported below
            why = ('the arc refit at %d points (%.6f mm) would not offset: %s'
                   % (n, si.mm(moved_m), exc))
            continue
        if offset is None or not offset.Edges:
            why = 'the arc refit at %d points offset to nothing' % n
            continue
        # `refit` was built directly from the canonically-ordered points above, so its own
        # offset's discretization needs no `flip` -- it already starts at the `p_start` end.
        #
        # The snap stays in kernel units: `plane` is a unit normal, so subtracting the
        # projection is exact arithmetic in whatever unit the point carries, and these points
        # are only ever handed back as the eroded contour. The conversion to meters is the
        # single pass at the return.
        pts = [App.Vector(p.x, p.y, si.mm(z_m))
               for p in offset.discretize(Number=max(2 * n, 400))]
        for i, plane in ((0, p_start), (-1, p_end)):
            d = pts[i].dot(plane)
            pts[i] = pts[i] - plane * d
        if record is not None:
            record.update({'z_m': z_m, 'rung': rung, 'n': n, 'n0': n0,
                           'moved_m': moved_m})
        return [(si.m(p.x), si.m(p.y)) for p in pts]
    raise PreconditionFailed(
        'P3: no refit of the %.3f mm cell arc at z = %.4f mm both reproduced it and eroded by '
        '%.4f mm. Last: %s.'
        % (si.mm(si.length_m(arc)), si.mm(z_m), si.mm(t_m), why))


class ErosionSource(enum.Enum):
    """How `cavity` erodes a station's arc: which of two constructions builds the same wall.

    Both erode the section in its own plane by the wall thickness, the wall cowl.md §6.2
    decided. They differ in how, and so in what can stop them. Which one the cowls use on the
    exact OML blank is oml.md OQ-DES-OML25; the default stays today's until that is decided.
    """

    #: `eroded_arc`: the arc sampled, smoothed into a cubic and offset by `makeOffset2D`, on a
    #: ladder of three sample counts.
    SMOOTHED_OFFSET = 'smoothed_offset'
    #: `eroded_arc_exact`: points on the exact patches, each moved inward in the plane. No 2-D
    #: offset kernel. Needs a body whose faces are the exterior's own surfaces.
    EXACT_POINTWISE = 'exact_pointwise'


#: How densely `eroded_arc_exact` places exact section points before resampling them, per meter
#: of arc: 20 per millimeter, the density OQ-DES-OML25's scan of 670 stations measured with.
EXACT_DENSE_PER_M = 2.0e4

#: The fewest dense points taken on one edge of the arc, however short the edge.
EXACT_DENSE_MIN = 50

#: How far from the section plane a point may be left by the Newton solve that puts it on a
#: patch: 1e-15 m, a picometer's thousandth. The scan measured every point inside it.
EXACT_SECTION_TOL_M = 1.0e-15

#: Newton steps allowed per point. The scan's points converged in two to four.
EXACT_NEWTON_STEPS = 50

#: How many of the eroded points, evenly spaced, are tested to lie inside the section.
EXACT_INSIDE_PROBES = 40

#: How nearly horizontal a patch may be where the section crosses it before the in-plane normal
#: is refused as undefined: the sine of 1e-6 rad. A section never crosses a horizontal patch on
#: these cowls, whose walls are never in the layer plane (P4 says the same of the notches).
EXACT_LEVEL_TOL = 1.0e-6

_EZ = App.Vector(0.0, 0.0, 1.0)


def _patch_of(body, edge):
    """The face of `body` that a section edge lies on: the one nearest the edge's midpoint.

    A plane section's edge is the plane meeting one face, so its interior points lie on that
    face and at a positive distance from every other face that does not share the edge.
    """
    mid = Part.Vertex(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
    return min(body.Faces, key=lambda f: f.distToShape(mid)[0])


def _onto_section(face, p, z_mm, uv, tol_mm):
    """`p` moved onto `face`'s own surface and the plane `z = z_mm`, with its (u, v).

    Newton's method on the patch's own parameters: each step is the least move in the tangent
    plane that cancels the height error, so the point stays on the surface exactly (it is
    evaluated there) and only its height is solved for. Kernel millimeters throughout, since
    every value is a kernel evaluation handed back to the kernel; `tol_mm` is converted by the
    caller.
    """
    u, v = uv
    for _ in range(EXACT_NEWTON_STEPS):
        q = face.valueAt(u, v)
        height = q.z - z_mm
        if abs(height) < tol_mm:
            return q, (u, v)
        su, sv = face.derivative1At(u, v)
        n = su.cross(sv)
        n.normalize()
        slope = 1.0 - n.z * n.z
        if slope < EXACT_LEVEL_TOL:
            break
        move = (_EZ - n * n.z) * (-height / slope)
        a11, a12, a22 = su.dot(su), su.dot(sv), sv.dot(sv)
        b1, b2 = su.dot(move), sv.dot(move)
        det = a11 * a22 - a12 * a12
        u += (a22 * b1 - a12 * b2) / det
        v += (a11 * b2 - a12 * b1) / det
    raise PreconditionFailed(
        'P3: a point of the section at z = %.4f mm could not be put on its patch and plane: '
        'near (%.4f, %.4f) mm the patch is level with the plane or the solve did not converge '
        'in %d steps' % (z_mm, p.x, p.y, EXACT_NEWTON_STEPS))


def _exact_rows(body, arc, z_mm, flip, tol_mm):
    """Dense exact section points along `arc`, each with its face and (u, v), starting at the
    end `_disc(arc, 2, flip)` starts at.

    One run of points per edge, each put on the edge's own patch; the runs are then joined end
    to end, each turned whichever way meets the run before it, because an edge of a wire may
    run against the wire. `OrderedEdges` gives the edges in the order they connect.
    """
    runs = []
    for e in arc.OrderedEdges:
        face = _patch_of(body, e)
        k = max(EXACT_DENSE_MIN, int(si.length_m(e) * EXACT_DENSE_PER_M))
        run = []
        for p in e.discretize(Number=k):
            run.append((*_onto_section(face, p, z_mm, face.Surface.parameter(p), tol_mm), face))
        runs.append(run)
    rows = list(runs[0])
    for run in runs[1:]:
        gaps = [(rows[-1][0] - run[0][0]).Length, (rows[-1][0] - run[-1][0]).Length,
                (rows[0][0] - run[0][0]).Length, (rows[0][0] - run[-1][0]).Length]
        k = gaps.index(min(gaps))
        if k in (1, 3):
            run = run[::-1]
        if k in (2, 3):
            rows = rows[::-1]
        rows.extend(run[1:])
    start = _disc(arc, 2, flip)[0]
    if (rows[0][0] - start).Length > (rows[-1][0] - start).Length:
        rows.reverse()
    return rows


def _exact_resample(rows, n, z_mm, tol_mm):
    """`n` exact section points evenly spaced by arc length along `rows`, ends kept, each with
    its face and (u, v): a point between two dense rows is put back on the patch, starting the
    solve from the two rows' parameters interpolated."""
    cum = [0.0]
    for (a, _uva, _fa), (b, _uvb, _fb) in itertools.pairwise(rows):
        cum.append(cum[-1] + (b - a).Length)
    total = cum[-1]
    out = []
    j = 0
    for k in range(n):
        target = total * k / float(n - 1)
        while j + 2 < len(rows) and cum[j + 1] < target:
            j += 1
        span = cum[j + 1] - cum[j]
        f = 0.0 if span <= 0.0 else (target - cum[j]) / span
        (p0, uv0, face0), (p1, uv1, face1) = rows[j], rows[j + 1]
        if face1 is not face0:
            # The two rows come from different edges, and so perhaps from different patches,
            # whose parameters do not interpolate: the nearer row's patch and parameters.
            p0, uv0, face0 = (p1, uv1, face1) if f > 0.5 else (p0, uv0, face0)
            uv1, f = uv0, 0.0
        guess = (uv0[0] + f * (uv1[0] - uv0[0]), uv0[1] + f * (uv1[1] - uv0[1]))
        q, uv = _onto_section(face0, p0 + (rows[j + 1][0] - rows[j][0]) * f, z_mm, guess, tol_mm)
        out.append((q, uv, face0))
    return out


def eroded_arc_exact(body, arc, t_m, z_m, p_start, p_end, flip, record=None):
    """The open arc eroded by `t_m` in its own plane, point by point on the exact patches, its
    two ends snapped onto the cell's planes. Returns `(x_m, y_m)` pairs, as `eroded_arc` does.

    **No 2-D offset kernel, which is the point (oml.md OQ-DES-OML25, alternative 6).**
    `eroded_arc` hands a curve to `makeOffset2D`, and that kernel refuses, or runs away on, some
    curves depending on how they are represented, not on their shape: on the exact OML blank it
    refused an approximated 10 mm corner arc that the exact circle in its place offsets. Here
    each point is placed on its own patch and in the section plane by Newton's method, then
    moved `t_m` inward along the patch's normal with its component along the body axis removed
    and rescaled to unit length -- the section's own normal in the plane. The work per station
    is a fixed number of solves, so it cannot run away.

    **Exactly the decided wall, with two stated exceptions, each refused.** The moved points are
    the boundary of the section eroded by a disc of radius `t_m` (cowl.md §6.2) provided no
    section point lies nearer a moved point than `t_m`. Three things break that. A hollow
    curving tighter than radius `t_m`, a convex stretch curving tighter than `t_m`, and a neck
    narrower than `2 t_m` make the moved points fold back over each other. A corner, where the
    normal turns by an angle `a` at one point, puts the point moved in from one side
    `t_m (1 - cos a)` nearer the other side than `t_m`; a sharp corner also folds, being the
    limit of a convex stretch tighter than the wall. A station with either is refused here
    rather than built wrong: a fold always, and a turn between neighbors whenever that thinning
    exceeds `REFIT_TOL_M`, the bound the other construction puts on moving the section (a turn
    of 7.4 degrees at `t` = 0.6 mm; the OML's sections, curvature-continuous, turn about 0.6
    degrees between neighbors). No cowl section has either; the scan measured every section
    point at least 0.59998 mm from the moved points at `t` = 0.6 mm.

    **`body` must be the exterior's own faces**, since the normal is read from them: the exact
    OML cell. The same number of points as `eroded_arc` returns at twice its first rung, or 400,
    whichever is more -- the count the measured builds used.
    """
    z_mm = si.mm(z_m)
    t_mm = si.mm(t_m)
    tol_mm = si.mm(EXACT_SECTION_TOL_M)
    n0 = _steps(si.length_m(arc), SAMPLE_SPACING_M, SAMPLE_MIN, SAMPLE_MAX)
    n = max(2 * n0, 400)
    rows = _exact_resample(_exact_rows(body, arc, z_mm, flip, tol_mm), n, z_mm, tol_mm)

    # The in-plane normal at each point, and its inward sense, decided once against the cell's
    # whole closed section -- which is what "inside" means for a wall.
    section = Part.Face(_slice_wires(body, z_m)[0])
    normals = []
    for q, (u, v), face in rows:
        m = face.normalAt(u, v)
        m = App.Vector(m.x, m.y, 0.0)
        if m.Length < EXACT_LEVEL_TOL:
            raise PreconditionFailed(
                'P3: the patch is level with the section plane at (%.4f, %.4f, %.4f) mm, so the '
                'section has no normal in the plane there' % (q.x, q.y, q.z))
        m.normalize()
        normals.append(m)
    q_mid, m_mid = rows[n // 2][0], normals[n // 2]
    sense = -1.0 if section.isInside(q_mid - m_mid * t_mm, 1e-7, True) else 1.0
    pts = [q + m * (sense * t_mm) for (q, _uv, _f), m in zip(rows, normals, strict=True)]

    folds = [k for k in range(n - 1)
             if (pts[k + 1] - pts[k]).dot(rows[k + 1][0] - rows[k][0]) <= 0.0]
    if folds:
        raise PreconditionFailed(
            'P3: eroding the %.3f mm cell arc at z = %.4f mm by %.4f mm folds back over itself '
            'at %d of %d segments, first near (%.4f, %.4f) mm: the section curves tighter than '
            'radius %.4f mm, has a corner, or has a neck narrower than %.4f mm there, where '
            'moving each point inward is no longer the erosion'
            % (si.mm(si.length_m(arc)), z_mm, t_mm, len(folds), n - 1,
               rows[folds[0]][0].x, rows[folds[0]][0].y, t_mm, 2.0 * t_mm))
    step = max(1, n // EXACT_INSIDE_PROBES)
    outside = [k for k in range(1, n - 1, step) if not section.isInside(pts[k], 1e-7, False)]
    if outside:
        raise PreconditionFailed(
            'P3: eroding the %.3f mm cell arc at z = %.4f mm by %.4f mm put %d of %d probed '
            'points outside the section' % (si.mm(si.length_m(arc)), z_mm, t_mm, len(outside),
                                             len(range(1, n - 1, step))))
    # A corner too blunt to fold: the largest turn of the normal between neighbors, as the
    # thinning it would leave.
    turn = max(math.acos(max(-1.0, min(1.0, a.dot(b)))) for a, b in itertools.pairwise(normals))
    thinning_m = t_m * (1.0 - math.cos(turn))
    if thinning_m > REFIT_TOL_M:
        raise PreconditionFailed(
            'P3: the %.3f mm cell arc at z = %.4f mm has a corner: its normal turns %.2f degrees '
            'between neighboring points, so a point eroded from one side would lie %.4f mm '
            'nearer the other than the %.4f mm wall, over the %.4f mm allowed'
            % (si.mm(si.length_m(arc)), z_mm, math.degrees(turn), si.mm(thinning_m), t_mm,
               si.mm(REFIT_TOL_M)))

    for i, plane in ((0, p_start), (-1, p_end)):
        pts[i] = pts[i] - plane * pts[i].dot(plane)
    if record is not None:
        # Rung 0: the construction has no ladder, so no station is ever a retry.
        record.update({'z_m': z_m, 'rung': 0, 'n': n, 'n0': n0, 'moved_m': 0.0,
                       'source': ErosionSource.EXACT_POINTWISE.value})
    return [(si.m(p.x), si.m(p.y)) for p in pts]


def _side_caps(surf, planes):
    """The flat face(s) that close a patch across the cell's construction boundary(ies), along
    its whole axial run -- the long edges `_lid` does not reach.

    One plane (the tail's half): both long edges already sit on it, so one face bounded by both
    of them, plus a straight closer at each end, closes the whole run at once.

    Two planes (the nose's octant): the long edges sit on two different planes that meet only
    at the part's own axis, so a single face across both would cut the near-axis corner off.
    Each edge instead gets its own face, closed at each end by a line to the axis point there --
    the two faces then share that axis line, which is ordinary shell topology, not a defect.

    **No number crosses the boundary here.** Every value is a kernel vertex handed straight to
    another kernel call, with no arithmetic, no comparison against a project figure, and
    nothing stored -- so converting out to meters and back would be a no-op that only added
    rounding to the faces the mirror-fuse has to match exactly. See the module docstring.
    """
    u0, u1, v0, v1 = surf.bounds()
    edge_lo = surf.vIso(v0).toShape()
    edge_hi = surf.vIso(v1).toShape()
    p_lo, p_hi = edge_lo.Vertexes[0].Point, edge_lo.Vertexes[-1].Point
    q_lo, q_hi = edge_hi.Vertexes[0].Point, edge_hi.Vertexes[-1].Point
    if len(planes) <= 1:
        wire = Part.Wire([edge_lo, Part.makeLine(p_hi, q_hi), edge_hi.reversed(),
                          Part.makeLine(q_lo, p_lo)])
        return [Part.Face(wire)]
    axis_lo, axis_hi = App.Vector(0, 0, p_lo.z), App.Vector(0, 0, p_hi.z)
    wire_a = Part.Wire([edge_lo, Part.makeLine(p_hi, axis_hi),
                       Part.makeLine(axis_hi, axis_lo), Part.makeLine(axis_lo, p_lo)])
    wire_b = Part.Wire([edge_hi, Part.makeLine(q_hi, axis_hi),
                       Part.makeLine(axis_hi, axis_lo), Part.makeLine(axis_lo, q_lo)])
    return [Part.Face(wire_a), Part.Face(wire_b)]


def slab_normal(tool):
    """The unit normal of a cutting slab's own plane, or `None` if it has no planar face.

    A slab's two largest faces are the pair that give it its thickness, so their normal is the
    direction the slab is thin in, and `hypot(n.x, n.y)` is the sine of the angle between the
    slab's plane and the layer plane -- 1 for a vertical cut, 0 for a horizontal one.
    """
    planar = [f for f in tool.Faces if isinstance(f.Surface, Part.Plane)]
    if not planar:
        return None
    n = max(planar, key=lambda f: f.Area).Surface.Axis
    n.normalize()
    return n


def dilated_notches(notches, t_m, report=None):
    """`dilate(B, t_m)` as a list of solids, built once for the part: section 4.2's right-hand
    term.

    **The ribs are applied to the cavity, not fitted into its surface, and that is the whole
    change.** The identity is exact --

        erode(A - B, t) == erode(A, t) - dilate(B, t)

    -- and it was previously evaluated station by station in 2-D: erode the body section,
    dilate the notch sections, subtract, and fit a smooth surface through the creased contour
    that came out. A single periodic B-spline cannot represent a crease. It overshoots at every
    rib corner, and the overshoot is what produced self-intersecting wires, unorientable faces,
    and a final fuse that landed 9x off its own volume from identical inputs (measured
    2026-09-03 on the nose at U = 1: 323372, 326795 and 35828 mm3 from the same 14 stations).

    Evaluating the same identity in 3-D removes the cause rather than refining against it. The
    surface is fitted through `erode(A, t)` alone, which on these cowls is a rounded rectangle
    with no crease anywhere in it, and `dilate(B, t)` is subtracted afterwards as a solid. The
    creases then arrive as the edges of a boolean between two well-formed solids, which is
    where a crease belongs.

    It also removes a correction the 2-D form needed and the 3-D form does not. A tool that
    does not reach the body at a station still has a section there, and dilating that section
    in-plane reached back across the boundary and bit material the part has -- so the 2-D code
    clipped each tool against the body and used the clip as a predicate. In 3-D no clip is
    needed: a tool outside the body is at least `t` from `erode(A, t)`, so its dilation meets
    the cavity in nothing.

    **The structuring element is a horizontal disc, not a ball.** Perimeter width is what one
    layer lays down, so the wall is measured in the layer plane and the erosion that defines it
    is a 2-D one -- which is what `eroded_body` already computes with `makeOffset2D`. Dilating
    by the same element keeps the identity's two halves consistent.

    **Each rib is grown with flat faces, convex part by convex part (IP-FC-170, OQ-DES-CW40).**
    The slab is split at its bends into convex parts, and each part's face planes move out by
    `t` times the horizontal length of their unit normals, with a bevel plane on any convex edge
    sharper than 90 degrees (`rib_geometry.dilate_planar`). That is exactly as far as the disc
    moves each face, so the result contains the disc dilation and no wall is thinner than `t`;
    a corner comes out square or beveled, up to `t * sqrt(2)` from the slab, instead of round.
    The design allows that: a rib's corners need not be round, provided the wall is never
    thinner than the extrusion width (algorithm document section 7.2.1).

    It replaced a union of 48 translated copies of each slab. That union approximated a round
    end with a 48-gon, needed a facet count that a thin slab could defeat -- below
    `pi / asin(w / 2t)` facets the copies stopped touching and the tool was a comb -- and gave
    a tool of 2,740 faces whose inner offset the kernel could not build. The planar tool has
    125 faces on the tail at `U` = 3.0, has no facet count to defeat, and its inner offset is
    built exactly (`rib_geometry.inner_offset`). The 48-gon's own record is in `rib_hull.py`.

    **Not a loft through offset sections**, which reproduces the geometry but introduces
    features that break the boolean afterwards. Lofting needs the sections taken a hair inside
    each end -- slicing a polyhedron on one of its own vertex planes returns that face's edges
    rather than a section, measured on the tail as zero closed loops at z = -98.0120 and again
    at z = -94.8136 -- and the slivers that have to be extruded back on to close the gap leave
    edges 1e-4 mm long. Measured 2026-09-03 on the tail's two congruent side slabs, one cut came
    back invalid ("Bad orientation of sub-shape"), and no fuzzy tolerance rescues it honestly:
    at fuzz 1e-3 the cut returns *valid* and the cavity comes out 588610 mm3 from a 588454 mm3
    interior -- larger after a cut than before it.

    `Part.makeOffsetShape`, the obvious alternative, is not usable either: it dilates the
    nose's slab correctly (424.570 -> 5702.021 mm3) and returns a null shape on the first tail
    tool.

    Returned as a list, one solid per convex part, which `cavity` then fuses into a single tool
    before cutting with it.
    An earlier version of this note said fusing "bought nothing" because it cost 260 s and the
    cut looked the same; that was wrong, and `cavity`'s own comment records what it buys --
    cutting with twenty-two separate tools succeeds on some and fails on others, silently, and
    the wall comes out in pieces because the ribs are what bridge the buttress slots.
    """
    grown = []
    angles_rad = []
    for tool in notches.Solids:
        # **P4: no notch lies in the layer plane.** A rib forms because the slicer's single
        # perimeter walks into the notch and back out again *within* a layer; a notch lying in
        # the layer plane offers no such path, so the feature would have to be formed between
        # layers instead, which thin-wall perimeter slicing cannot do, and it comes out
        # malformed. Horizontal ribs are therefore not used, which is also what keeps the rib
        # thickness `2*n_p*w + t_cut / sin(theta)` away from its singularity
        # (cowl.md section 6.4).
        #
        # Asserted here rather than left true: this is the one place that sees every cutting
        # tool. It used to be visible only to `check_cowl_interior.in_plane_width`, which
        # returned `None` for a horizontal cut and whose caller answered with `continue` -- so
        # a design-domain violation was dropped from the rib check without comment and the
        # build reported OK.
        normal = slab_normal(tool)
        if normal is None:
            raise PreconditionFailed(
                'a cutting tool spanning z %.4f..%.4f has %d faces and not one of them is '
                'planar, so it is not a slab and its thickness has no direction. P4 cannot be '
                'evaluated on it and neither can the rib it is supposed to leave.'
                % (si.mm(si.bbox_m(tool).ZMin), si.mm(si.bbox_m(tool).ZMax),
                   len(tool.Faces)))
        flat = math.hypot(normal.x, normal.y)
        if flat < FLAT_TOL:
            raise PreconditionFailed(
                'P4: a cutting tool spanning z %.4f..%.4f lies in the layer plane -- its own '
                'plane is %.3e from horizontal. A rib forms where the perimeter walks into the '
                'notch and back out within a layer, and a horizontal notch offers no such '
                'path, so this one would come out malformed rather than as a rib. Horizontal '
                'ribs are outside the design.'
                % (si.mm(si.bbox_m(tool).ZMin), si.mm(si.bbox_m(tool).ZMax), flat))
        angles_rad.append(math.asin(min(1.0, flat)))

        # No facet-count floor any more: a planar rib has no copies to fall apart, so a slab of
        # any in-plane thickness dilates to a solid. The 48-gon's floor refused three design
        # inputs for that reason alone (OQ-DES-CW32), and it goes with the construction.
        box = si.bbox_m(tool)
        for part in rib_geometry.convex_parts(tool):
            rib, _hull_mm3 = rib_geometry.dilate_planar(part, t_m)
            if not rib.isValid() or len(rib.Solids) != 1:
                raise PreconditionFailed(
                    'dilating a convex part of a cutting tool by %.4f mm produced %d solids, '
                    'valid=%s. The tool spans z %.4f..%.4f mm with %d faces.'
                    % (si.mm(t_m), len(rib.Solids), rib.isValid(),
                       si.mm(box.ZMin), si.mm(box.ZMax), len(tool.Faces)))
            grown.append(rib)

    if report is not None:
        report.update(dilated_tools=len(grown),
                      dilated_volume_m3=sum(si.volume_m3(g) for g in grown),
                      shallowest_cut_rad=min(angles_rad) if angles_rad else None)
    # The shallowest angle is reported, not bounded -- see `FLAT_TOL`. A cut at theta leaves a
    # rib of `2*n_p*w + t_cut / sin(theta)`, so this number is the one to look at if a rib ever
    # measures wider than expected.
    note('ribs: %d tools dilated by %.4f mm as %d planar parts, square or beveled corners; '
         'shallowest cut plane %.2f deg from the layer plane'
         % (len(notches.Solids), si.mm(t_m), len(grown),
            math.degrees(min(angles_rad)) if angles_rad else float('nan')))
    return grown


def _one_region(shape, z_m, fuzz_mm):
    """P2: the eroded section is a single closed loop. Returns its face.

    **Asserted against the loops that are geometry, not against the ones that are boolean
    debris.** Cutting the dilated notches out of the eroded section leaves micro wires at the
    dent tips -- measured on the nose at z = -10.10, three of them beside a correct 284.92 mm
    outer boundary, and so degenerate that `Wire.discretize` on one brings the kernel down with
    an access violation rather than returning points. They are not holes and the cavity does not
    have them.

    The floor is two orders below the narrowest feature the design has -- a notch is
    `buttress_cut_thickness` = 0.1 mm wide -- and two orders above the debris, so it cannot
    swallow a real loop. It would not have swallowed the ones that mattered either: when
    unclipped tools were biting spurious pinholes into the tail, those loops measured 0.603 and
    0.522 mm, and this floor reports both.
    """
    where = ('z = %.4f mm' % si.mm(z_m)
             + ('' if fuzz_mm is None else ' (fuzz %g mm)' % fuzz_mm))
    faces = [f for f in shape.Faces if si.length_m(f.OuterWire) > SLIVER_LENGTH_M]
    if len(faces) != 1:
        raise PreconditionFailed(
            'P2: the eroded section is %d regions at %s, not one -- the erosion pinched it '
            'apart' % (len(faces), where))
    loops = [w for w in faces[0].Wires if si.length_m(w) > SLIVER_LENGTH_M]
    if len(loops) != 1:
        raise PreconditionFailed(
            'P2: the eroded section at %s has %d loops, not one (lengths %s mm)'
            % (where, len(loops),
               ', '.join('%.4f' % si.mm(si.length_m(w)) for w in loops)))
    return faces[0]


def fit_samples(perimeter_m):
    """How many points of this contour go into the fit grid. See `FIT_ARC_M`."""
    return _steps(perimeter_m, FIT_ARC_M, FIT_MIN, FIT_MAX)


def check_samples(perimeter_m):
    """How many points of this contour the wall is evaluated at. See `CHECK_ARC_M`."""
    return _steps(perimeter_m, CHECK_ARC_M, CHECK_MIN, CHECK_MAX)


def contour(face_or_wire, n, anchor=0.0):
    """Section 4.3: `n` points around a closed contour, in consistent correspondence, and the
    dense polyline they were taken from.

    **Anchored to a geometric feature and traversed in a fixed direction**, then distributed
    by arc-length fraction, so a station with a notch and a station without still correspond.
    Without this the surface twists between stations, and the result is a valid, closed,
    plausible solid -- the classic loft failure, which announces itself nowhere.

    The anchor is the contour's crossing of the +x ray from its own centroid. The algorithm
    document suggests one of the four corner arcs of the rounded-rectangle section; those are
    not usable here because the 2-D offset and the notch subtraction rebuild the contour's
    edge list, so the arc that was a corner on the exterior is not identifiable as one on the
    eroded contour. The ray is a feature of the section rather than of its edge list, which is
    the property the document is asking for, and it is stable across stations because the
    cowl's axis is the z axis by construction.
    """
    wire = face_or_wire if isinstance(face_or_wire, Part.Wire) else face_or_wire.OuterWire
    dense = [(si.m(p.x), si.m(p.y))
             for p in wire.discretize(Number=max(DENSE_FACTOR * n, 400))]
    if len(dense) > 1 and dense[0] == dense[-1]:
        dense.pop()
    if _signed_area(dense) < 0.0:
        dense.reverse()

    m = len(dense)
    # **Weighted by arc length, because the plain mean of the samples is a property of the
    # sampling and not of the curve.** `makeOffset2D` hands back a wire whose edge list starts
    # wherever the kernel left it, and `Wire.discretize` allocates its points per edge, so a
    # rotated edge list slides every sample along the curve -- measured 2026-09-04 on the tail,
    # up to 0.068 mm on a contour identical to 65 nanometers. An unweighted centroid moves with
    # that, the anchor ray swings with the centroid, and the parameter origin slides. It showed
    # up as the two end rows of a patch differing between processes by 0.0570 and 0.0169 mm
    # with the mean equal to the maximum -- every point shifted by the same amount, which is a
    # rigid twist of the correspondence rather than a change of shape. Weighting by segment
    # length makes the centroid the curve's, so redistributing the samples leaves it alone.
    seg = [math.hypot(dense[(i + 1) % m][0] - dense[i][0],
                      dense[(i + 1) % m][1] - dense[i][1]) for i in range(m)]
    total_len = sum(seg)
    if total_len <= 0.0:
        raise PreconditionFailed('a section at has zero perimeter')
    cx = sum(0.5 * (dense[i][0] + dense[(i + 1) % m][0]) * seg[i]
             for i in range(m)) / total_len
    cy = sum(0.5 * (dense[i][1] + dense[(i + 1) % m][1]) * seg[i]
             for i in range(m)) / total_len

    # The crossing of the ray at `anchor` radians from the centroid: a fixed direction, so the
    # same place on the section at every station.
    #
    # **The direction is chosen away from every notch, and that is not a detail.** The nose's
    # eight buttresses sit exactly on the +-x and +-y axes -- measured, their sections span
    # x = -0.050..0.050 and y = -0.050..0.050 -- so anchoring on +x put the parameter origin
    # inside a dent. As the dent's depth ramps between stations the crossing jumps from one
    # side of it to the other, the arc-length parameterization rotates by that much between
    # neighboring rows, and the fitted surface twists so badly that a z plane no longer cuts
    # it in one closed loop. The refinement then subdivides forever at a *measured gap of
    # zero*, because the intervals never reach the deviation test.
    #
    # The tail never showed it: its notches sit at 5, 12.5, 20 and 30 degrees, so +x happened
    # to land on clean surface. A default that works on one part and silently destroys the
    # other is the kind of thing section 4.3 is warning about when it says to anchor to a
    # feature rather than to whatever the sectioning returned.
    # **The origin is the crossing itself, not the sample before it, and that is what makes
    # the build reproducible.** `makeOffset2D` returns the eroded contour as a wire whose edge
    # list starts wherever the kernel left it: measured 2026-09-04 on the tail at z = -59.9996,
    # two processes produced the same ten edges with the same lengths and the same start points
    # to nine decimals, rotated by one position. The curve is identical -- 65 nanometers between
    # the two point sets -- but `Wire.discretize` allocates its points per edge, and this wire's
    # edges run from 0.0417 mm to 151.9 mm, so the rotation slides every sample along the curve
    # by up to 0.068 mm.
    #
    # Snapping the origin to the nearest sample turned that slide into a parameter shift of up
    # to one dense spacing, *different at every station*, which is a twist in the correspondence
    # rather than a shift of it: the rows no longer line up, the fitted surface moves, and the
    # measured wall error came out 0.5974, 0.6096 or 0.6439 mm from six identical seeded
    # stations depending on the run. Downstream that decided whether the tail's wall closed as
    # one solid or five.
    #
    # Interpolating the crossing removes the quantization outright. The anchor is a geometric
    # feature of the section, so the origin it defines is exact, and what remains is the dense
    # polyline's chord error -- 1e-4 mm at this spacing, three orders under `TAU_M`.
    ux, uy = math.cos(anchor), math.sin(anchor)
    start = 0
    cross = None
    for i in range(m):
        c1 = (dense[i][0] - cx) * -uy + (dense[i][1] - cy) * ux
        j = (i + 1) % m
        c2 = (dense[j][0] - cx) * -uy + (dense[j][1] - cy) * ux
        if c1 <= 0.0 < c2 and ((dense[i][0] - cx) * ux + (dense[i][1] - cy) * uy) > 0.0:
            start = i
            span = c2 - c1
            f = 0.0 if span <= 0.0 else -c1 / span
            cross = (dense[i][0] + f * (dense[j][0] - dense[i][0]),
                     dense[i][1] + f * (dense[j][1] - dense[i][1]))
            break
    if cross is None:
        raise PreconditionFailed(
            'the contour at this station never crosses the anchor ray at %.4f rad. The '
            'correspondence has no origin, and every row would be parameterized from wherever '
            'the sectioning happened to start.' % anchor)
    # The crossing replaces the sample it fell between, so the list still has `m` points and
    # begins exactly on the ray.
    dense = [cross] + dense[start + 1:] + dense[:start + 1]
    m = len(dense)

    cum = [0.0]
    for i in range(m):
        x1, y1 = dense[i]
        x2, y2 = dense[(i + 1) % m]
        cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))
    total = cum[-1]
    if total <= 0.0:
        raise PreconditionFailed('a section at has zero perimeter')

    samples = []
    j = 0
    for k in range(n):
        target = total * k / float(n)
        while j + 1 < len(cum) and cum[j + 1] < target:
            j += 1
        span = cum[j + 1] - cum[j]
        f = 0.0 if span <= 0.0 else (target - cum[j]) / span
        x1, y1 = dense[j % m]
        x2, y2 = dense[(j + 1) % m]
        samples.append((x1 + f * (x2 - x1), y1 + f * (y2 - y1)))
    return samples, _Polyline(dense)


def _check_slope(lower, upper, z_lo_m, z_hi_m, limit_rad):
    """P1: every section steeper than `overhang_angle_from_bed`.

    Checked on the **un-notched** body, which is where section 4.2's `erode(A, t)` applies and
    where the `t*cos(alpha)` reasoning holds. The notch ramps are cut at this same angle by
    design and are handled by the dilation of B, so including them here would fire the
    assertion on the feature the design intends.

    **The comparison is in radians, and the printed figures are degrees.** The angle and the
    slack have to be in the same unit as the limit: this function computed `worst` in degrees
    while `SLOPE_SLACK` became radians, which left `11.31 < 0.60` and silently stopped the
    assertion firing at all -- caught by the check script's own "P1 fires on a deliberately
    shallow section" case, which exists for exactly this.
    """
    dz_m = abs(z_hi_m - z_lo_m)
    if dz_m <= 0.0:
        return
    worst_rad = None
    at_rad = 0.0
    for (x1, y1), (x2, y2) in zip(lower, upper):
        dr_m = math.hypot(x2 - x1, y2 - y1)
        ang_rad = math.atan2(dz_m, dr_m)
        if worst_rad is None or ang_rad < worst_rad:
            worst_rad = ang_rad
            at_rad = math.atan2(y1, x1)
    if worst_rad is not None and worst_rad < limit_rad - SLOPE_SLACK_RAD:
        raise PreconditionFailed(
            'P1: the body is %.2f deg from the bed between z = %.4f and %.4f mm, at %.1f deg '
            'around the section -- shallower than overhang_angle_from_bed = %.2f. The inset '
            'leaves t*cos(alpha) of perpendicular wall, so this station would emit a knife '
            'edge.' % (math.degrees(worst_rad), si.mm(z_lo_m), si.mm(z_hi_m),
                       math.degrees(at_rad), math.degrees(limit_rad)))


# --------------------------------------------------------------------------------
# Stations
# --------------------------------------------------------------------------------

def _tessellated_interior(body, sections, deflection_m=1.0e-4):
    """A z the body really does section at, found from a mesh rather than from a box.

    Only called when `z_extent`'s probes of the bounding box have all missed, which happens
    when that box is much larger than the part. A tessellation is bounded by the part itself,
    so its z range cannot be an over-estimate the way the box can, and the middle of that
    range is interior for any body whose material is z-connected -- which every part here is.
    The fractions are tried in the same order as above for the same reason: if the middle is
    somehow not interior, near-middle is the next most likely place.

    Returns `None` if even that finds nothing, so the caller can say so rather than guess.
    The deflection is 0.1 mm, as before; it is a length and so is stored in meters.
    """
    lo_m = hi_m = None
    for face in body.Faces:
        points, _facets = face.tessellate(si.mm(deflection_m))
        for point in points:
            z_m = si.m(point.z)
            lo_m = z_m if lo_m is None else min(lo_m, z_m)
            hi_m = z_m if hi_m is None else max(hi_m, z_m)
    if lo_m is None or hi_m <= lo_m:
        return None
    for f in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8):
        z_m = lo_m + (hi_m - lo_m) * f
        if sections(z_m):
            return z_m
    return None


def z_extent(body, tol_m=END_INSET_M):
    """The body's real axial extent, found by asking it where it sections.

    **`Shape.BoundBox` is not tight on these solids, and taking it at its word puts stations
    outside the part.** Measured 2026-09-02 on the nose at U = 1: `Lower` is the scaled OML met
    with a mask running z = -50 to -6, and it reports a bounding box of -100 to 0 -- the whole
    un-masked blank. Sectioning at -61.16, which that box calls interior, returns no loops at
    all. The box is computed from the B-spline geometry rather than from the trimmed result, so
    it is an outer bound and nothing more. The tail survived it only because its mask happens to
    span the whole OML.

    An earlier version read the extent off the faces perpendicular to z, which is exact and
    free -- and wrong, because only the nose has two of them. The tail's forward end is the mask
    cut but its aft end is the OML's own closure (OQ-DES-CW13), so that version found one plane
    and refused. Bisection makes no assumption about how either end is bounded, and it is the
    same path for both cowls, which is the property that matters more than the cost: an outer
    bound plus a predicate is all this needs, and both are reliable.

    **The probe has to be able to find the part, and on one kind it could not.** The seven
    fractions below are of the *bounding box*, so how well they work depends on how loose it
    is. Measured 2026-09-06: the nose cowl's box is 139 % of the part and every fraction still
    lands inside it, but the nose tip is 7.000 mm tall inside a box of 61.159 -- **874 %** --
    and all seven miss, whereupon this raised `the body does not section anywhere in its own
    bounding box`, which is a false statement about the body. Nothing calls it on the tip
    today, since only cowls are shelled; it would have been inherited by the next caller. A
    tessellation cannot miss, so it is the fallback, and it is only reached when the cheap
    probes have all failed. **The returned extent is unchanged either way** -- the bisection
    below converges on the real boundary from any interior point, and the fallback supplies
    only a starting point.

    About 34 sections at roughly 0.7 s each, once per part.
    """
    def sections(z_m):
        try:
            return len(_slice_wires(body, z_m)) >= 1
        except Exception:                              # noqa: BLE001 -- a miss is a miss
            return False

    box = si.bbox_m(body)
    lo_m, hi_m = box.ZMin, box.ZMax
    inside_m = None
    for f in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8):
        z_m = lo_m + (hi_m - lo_m) * f
        if sections(z_m):
            inside_m = z_m
            break
    if inside_m is None:
        inside_m = _tessellated_interior(body, sections)
    if inside_m is None:
        raise PreconditionFailed(
            'the body does not section anywhere in its own bounding box, %.4f to %.4f mm, nor '
            'anywhere in the z range of its own tessellation'
            % (si.mm(lo_m), si.mm(hi_m)))

    def edge(outside_m, within_m):
        while abs(within_m - outside_m) > tol_m:
            mid_m = 0.5 * (outside_m + within_m)
            if sections(mid_m):
                within_m = mid_m
            else:
                outside_m = mid_m
        return within_m

    return edge(lo_m, inside_m), edge(hi_m, inside_m)


def feature_stations(notches, z_lo_m, z_hi_m):
    """Section 4.1: the axial positions where the exterior itself has an edge.

    **Derived from the geometry rather than restated from the parameters.** Every buttress
    ramp start and end, and the cut plane, appear as vertices of the notch solids, so reading
    them off the tools gets all of them and cannot fall out of step with the tools that made
    them. A list rebuilt from the sheet would be a second statement of one design, and the one
    that moved would win silently.

    **What the result is used for depends on which solid it is read off, and the two uses are
    opposites.** Called against `body` -- the un-notched blank -- it returns that blank's own
    creases, and `cavity` passes those to `_patches` as patch boundaries. Called against
    `notches` it returns the rib edges, and those are *interpolation rows*, not boundaries: the
    fit's own seed is front-loaded with every one of them (OQ-DES-CW22) and section 5's second
    pass scans finely around each.

    **That is the reverse of this function's original purpose, and the reversal is deliberate**
    (section 4.2's three-dimensional identity). While the surface was fitted through *notched*
    contours, a rib edge was a crease in the thing being fitted, so splitting there was the only
    way to avoid smoothing away a feature the part really had. The surface now follows the
    un-notched blank and the ribs are subtracted from the finished cavity as solids, so there is
    no crease in the fitted surface to split at -- demanding C2 across a rib edge smooths away
    nothing, because the blank genuinely is smooth there. Splitting at every rib end is instead
    what made the tail 60 patches.

    **Measured 2026-10-11: `body` has no interior crease in any configuration built so far.**
    All twelve walls in the soak corpus -- both kinds, `U` = 0.5 through 4.0 -- report
    `patch 1/1`, so `_patches` returns a single span every time and the multi-patch machinery
    below it is currently dormant. The notch-edge count over the same twelve runs 4 for the nose
    and 19-26 for the tail.
    """
    seen = sorted(p[2] for p in si.vertexes_m(notches)
                  if z_lo_m + MIN_INTERVAL_M < p[2] < z_hi_m - MIN_INTERVAL_M)
    out = []
    for z_m in seen:
        if not out or abs(z_m - out[-1]) > max(Z_TOL_M, MIN_INTERVAL_M):
            out.append(z_m)
    return out


def _patches(z_lo_m, z_hi_m, features_m):
    edges = [z_lo_m] + list(features_m) + [z_hi_m]
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)
            if edges[i + 1] - edges[i] > MIN_INTERVAL_M]


def _seed(z_lo_m, z_hi_m, inset_lo, inset_hi):
    n = SEED_MAX if (z_hi_m - z_lo_m) >= SEED_LONG_M else SEED_MIN
    zs = [z_lo_m + (z_hi_m - z_lo_m) * i / float(n - 1) for i in range(n)]
    # Only the part's own ends are inset. An internal patch boundary is a station the patches
    # on both sides must sample at *exactly* the same z, or their two approximations of it are
    # separated by the inset.
    if inset_lo:
        zs[0] += END_INSET_M
    if inset_hi:
        zs[-1] -= END_INSET_M
    return zs


def station_floor(t_m):
    """Section 4.1: the minimum separation two fit stations may have.

    **Tied to the wall, not to a fixed number** (IP-FC-144, OQ-DES-CW24 alternative 2). Two
    stations closer together than the wall they are building carry very nearly the same eroded
    contour, so the fit is asked to interpolate a near-duplicate and the axial pole track through
    them is near-degenerate. `MIN_INTERVAL_M` remains a hard geometric floor underneath, for a wall
    thinner than it.
    """
    return max(t_m, MIN_INTERVAL_M)


def _thin_stations(zs_m, floor_m):
    """Drop stations that sit closer than `floor_m` to the one before them.

    **This is the filter the per-patch union never had.** `feature_stations()` already
    deduplicates its own output, and `_patches()` already refuses a patch shorter than
    `MIN_INTERVAL_M`, but both of those guards are set at `MIN_INTERVAL_M` = 0.20 mm while the floor
    applied here is `station_floor(t)` = 0.60 mm at the current wall. So a pair between 0.20 and
    0.60 mm is legitimate to every upstream guard and still too close to fit through, and the
    seed stations and the notch edges are independent sets besides, so their union can be closer
    than either.

    **Measured 2026-10-25 on the real seed union, by `station_gaps.py`, which needs no cavity.**
    `tail_shell` at `U` = 3.0 puts 32 stations in the union and keeps 27: **seven gaps fall under
    the 0.60 mm floor**, and they are not one phenomenon. Six are notch-edge to notch-edge at
    0.22 to 0.51 mm -- legal under `MIN_INTERVAL_M`, under the floor -- and one is the union case
    proper, a seed station at -60.0003433 against a notch edge at exactly -60.0000000, **0.0003433
    mm apart, 1748 times finer than the wall**. `U` = 1.0 and `U` = 4.0 read 0.0004578 mm, 1311
    times the wall. An earlier version of this note said "neither contains a close pair on its
    own", which the six notch-edge pairs refute, and quoted the union pair as 0.0009 mm and 670
    times the wall. **That was a misrecording, not a change in the geometry**: every other figure
    around it reproduces bit-exactly, 32 stations to 27 and a tightest remaining gap of 0.6516115
    mm, so nothing has moved.

    **The nose has none of this**, which is the converse and is worth stating: at `U` = 1.0 it
    puts 10 stations in the union, keeps all 10, and its tightest gap is 1.9983671 mm -- three
    times *wider* than the wall. Four notch edges against the tail's 22 to 26 is why.

    **Both end stations are preserved exactly.** A patch boundary is a station the patches on
    both sides must sample at the same `z`, or their two approximations of it are separated by
    this filter rather than meeting (see `_seed`'s own note on `END_INSET_M`). The last station is
    therefore restored even when the greedy pass would have dropped it, displacing its neighbor
    instead.
    """
    if len(zs_m) < 2:
        return list(zs_m)
    out = [zs_m[0]]
    for z_m in zs_m[1:]:
        if z_m - out[-1] >= floor_m:
            out.append(z_m)
    if out[-1] != zs_m[-1]:
        # keep the end; drop whatever the greedy pass kept too close in front of it
        while len(out) > 1 and zs_m[-1] - out[-1] < floor_m:
            out.pop()
        out.append(zs_m[-1])
    return out


# --------------------------------------------------------------------------------
# The fit
# --------------------------------------------------------------------------------

def _fit(rows):
    """Section 4.4: a C2 approximation through the eroded contours of one patch.

    Not a loft. A `ruled=True` loft is excluded by requirement (4), and a `ruled=False` loft
    that interpolates the section curves without tangency constraints satisfies neither (3)
    nor generally (2). What the requirement asks for is an approximation with continuity
    constraints, which is the class of construction OpenVSP uses for the exterior.

    **The surface is open in the circumferential direction, not periodic** (section 4.5). Each
    row is the cell's own open arc, bounded at both ends by a construction plane rather than
    wrapping onto itself, so there is no seam to hold continuous and no anchor needed: the two
    ends are already fixed, at the cell's own boundary, the same one at every station. This
    replaced a genuinely periodic fit through the *whole* body (`cowl_interior_surface.md`
    section 9.5, now superseded): that surface had no way to keep a construction edge straight
    and an OML edge curved at the same point, and the two halves it produced met only
    approximately once mirrored back together -- an approximation `removeSplitter` could not
    clean up, surfacing as a near-zero-area seam face and a `fuse`/cut that failed on it. An open
    fit has nothing to round, because the boundary it is asked to hold is a real edge of the
    thing being fitted, not an artifact of how the loop was closed.

    The periodicity comes from curves that really have it, and is carried into the surface by
    `buildFromPolesMultsKnots`. Every row carries the same number of points and is given the
    same explicit parameterization, so every row curve comes out with the same knot vector and
    the same pole count -- which is what makes a pole track something it is meaningful to
    interpolate along.

    A patch seeded with two stations comes out degree 1 in the axial direction. That is not a
    violation of requirement (4): a patch is bounded by two genuine creases in the exterior,
    continuity is required *within* one, and a two-station patch has no interior join to be
    continuous across. It survives only because section 5's midpoint check found it already
    within `TAU_M` of the erosion.
    """
    zs_m = [z_m for z_m, _pts in rows]
    n = len(rows[0][1])

    # V: one open curve per row, its two ends the cell's own construction plane. The
    # parameterization is given explicitly rather than left to chord length so that every row
    # lands on the same knot vector -- rows differ in perimeter, and chord length would give
    # each its own.
    vparams = [i / float(n - 1) for i in range(n)]
    curves = []
    for z_m, pts in rows:
        curve = Part.BSplineCurve()
        # `rows` carries meters -- `eroded_arc` returns them -- so this is the crossing into
        # the kernel, and the poles, tracks and grid below never leave it.
        curve.interpolate(Points=[si.vec_m(x, y, z_m) for x, y in pts],
                          PeriodicFlag=False, Parameters=vparams)
        curves.append(curve)

    # U: interpolate each pole track through the stations. Same argument for giving the
    # parameters explicitly -- every track must share a knot vector for the poles to assemble
    # into a grid.
    lo_m, hi_m = zs_m[0], zs_m[-1]
    span_m = hi_m - lo_m
    uparams = [(z_m - lo_m) / span_m for z_m in zs_m]
    poles = [curve.getPoles() for curve in curves]
    tracks = []
    for j in range(len(poles[0])):
        track = Part.BSplineCurve()
        track.interpolate(Points=[poles[i][j] for i in range(len(rows))], Parameters=uparams)
        tracks.append(track)

    grid = [[track.getPoles()[i] for track in tracks] for i in range(tracks[0].NbPoles)]
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots(
        grid,
        tracks[0].getMultiplicities(), curves[0].getMultiplicities(),
        tracks[0].getKnots(), curves[0].getKnots(),
        False, False,
        tracks[0].Degree, curves[0].Degree)
    return surf


def _lid(surf, u, z_m, planes):
    """A patch's cap at one of its two axial ends, taken from the surface's own iso curve and
    closed across the cell's construction boundary(ies) (section 4.5).

    From the surface rather than from the sample polygon, so the cap edge *is* the surface edge
    and the piece closes without a tolerance argument. `surf.uIso(u)` is now open, not closed --
    its two ends are the cell's own construction plane(s), not a wrap of the same point -- so
    closing it is never optional the way the old wire's own occasional non-closure was.

    One plane (the tail's half): both ends already sit on it, so a single straight chord between
    them closes the loop, in the plane, exactly. Two planes (the nose's octant): the ends sit on
    two different planes that share only the part's own axis, so a chord would cut that corner
    off; the wedge closes correctly by routing through the axis point at this station instead,
    one straight segment in each plane.
    """
    # Kernel vertices handed straight to kernel line constructors, so nothing crosses the
    # boundary here but `z_m`, which is a stored position. See the module docstring.
    wire = Part.Wire([surf.uIso(u).toShape()])
    a, b = wire.Vertexes[0].Point, wire.Vertexes[-1].Point
    if len(planes) <= 1:
        closers = [Part.makeLine(b, a)]
    else:
        axis = si.vec_m(0.0, 0.0, z_m)
        closers = [Part.makeLine(b, axis), Part.makeLine(axis, a)]
    wire = Part.Wire(wire.Edges + closers)
    try:
        return Part.Face(wire)
    except Exception:                                  # noqa: BLE001 -- non-planar boundary
        return Part.makeFilledFace(wire.Edges)


def _refine(fit_at, outer_at, zs_m, t_m, tau_m, budget, n_check):
    """Section 5: refine until the fitted interior holds the wall, then stop.

    **The criterion is the wall, measured in the layer plane.** At each candidate station the
    fitted surface is sectioned, the section is sampled at `CHECK_ARC_M`, and every sample's
    distance to the exterior is compared with `t`. What is reported is the worst departure of
    the perimeter width from the width it is supposed to be.

    It used to be the two-sided Hausdorff distance between the fitted contour and an ideal
    eroded contour. That is a proxy for the wall rather than the wall: it bounds the width only
    indirectly, it made section 5 converge on a different quantity from the one
    `check_cowl_interior` accepts the part on, and because both of its sides scaled with the
    sample count it made the whole construction quadratic in a number the rib had set. A
    distance from points to one polyline is linear in the same number, which is what makes it
    affordable to check at the resolution a 1.3 mm rib actually needs.

    Spacing is still derived, not tuned. The tolerance is now the physical one.

    Every length here is meters: the stations, the wall, the tolerance and the gap it reports.
    The figures the progress lines print are millimeters, because a reader comparing one
    against a drawing of a printed part wants the units the drawing carries.
    """
    rows = [(z_m, fit_at(z_m)) for z_m in zs_m]

    while True:
        surf = _fit(rows)
        face = surf.toShape()
        wanted = []
        worst_m = 0.0
        unsliceable = 0
        shapes = []
        at_floor = 0
        worst_at_floor_m = 0.0
        for i in range(len(rows) - 1):
            z_a_m, z_b_m = rows[i][0], rows[i + 1][0]
            # **Measuring an interval and subdividing it are separate decisions** (IP-FC-144,
            # OQ-DES-CW24). A short interval must not be split -- bisecting it drives the fit
            # further into the near-degenerate condition it is already in -- but it must still
            # be measured, or the worst-conditioned interval in the patch is the one place no
            # number is ever taken. This guard used to `continue` before measuring, which is
            # how a near-duplicate pair could sit in the station set unmeasured at every stage.
            divisible = (z_b_m - z_a_m) > 2 * MIN_INTERVAL_M
            z_mid_m = 0.5 * (z_a_m + z_b_m)
            # **An insertion has two possible causes and they are not the same failure.**
            # Either the wall is measurably wrong -- which more stations fix -- or the surface
            # would not section into one open arc at all, which more stations do not fix and
            # which subdividing turns into a silent loop that runs to the budget. They are
            # counted apart so the progress line can say which is happening. The surface is open
            # now, not periodic, so the wanted section is the one open wire, not a closed one.
            sliced = _slice_wires(face, z_mid_m)
            cut = [w for w in sliced if not w.isClosed()]
            if len(cut) != 1:
                unsliceable += 1
                shapes.append('%d wire(s), %d open' % (len(sliced), len(cut)))
                if divisible:
                    wanted.append((i, z_mid_m))
                else:
                    at_floor += 1
                continue
            here, _dense = open_contour(cut[0], n_check)
            gap_m = float(np.abs(outer_at(z_mid_m).distances(here) - t_m).max())
            worst_m = max(worst_m, gap_m)
            if gap_m > tau_m:
                if divisible:
                    wanted.append((i, z_mid_m))
                else:
                    # Section 5: reaching the floor is a failure to *report*, not a result to
                    # accept. It is reported rather than raised because promoting it to a
                    # refusal is a separate decision nobody has made.
                    at_floor += 1
                    worst_at_floor_m = max(worst_at_floor_m, gap_m)
        if at_floor:
            note('    %d interval(s) at the %.3f mm subdivision floor could not be split; '
                 'worst wall error measured across them %.4f mm against %.3f'
                 % (at_floor, si.mm(2 * MIN_INTERVAL_M), si.mm(worst_at_floor_m),
                    si.mm(tau_m)))
        if not wanted:
            return rows, surf, worst_m
        note('    refining: %d stations -> %d, worst wall error %.4f mm over %.3f%s'
             % (len(rows), len(rows) + len(wanted), si.mm(worst_m), si.mm(tau_m),
                '' if not unsliceable else
                '   [%d of %d from a surface that would not section: %s]'
                % (unsliceable, len(wanted), '; '.join(sorted(set(shapes))))))
        if len(rows) + len(wanted) > budget:
            raise Unconverged(
                'section 5 wanted more than %d stations between z = %.4f and %.4f mm. Worst '
                'measured wall error %.4f mm against %.3f; %d of the %d insertions were not '
                'from a measured wall at all but from a fitted surface that would not section '
                'into one closed loop (%s). Subdividing does not fix that second kind, so if '
                'it dominates here the station count is a symptom and not the problem.'
                % (budget, si.mm(rows[0][0]), si.mm(rows[-1][0]), si.mm(worst_m),
                   si.mm(tau_m), unsliceable, len(wanted),
                   '; '.join(sorted(set(shapes))) or 'none'), shape=surf)
        for offset, (i, z_mid_m) in enumerate(wanted):
            rows.insert(i + 1 + offset, (z_mid_m, fit_at(z_mid_m)))


def _finished_wall_gap(solid, z_m, t_m, outer_at, planes, n_check,
                       plane_tol_m=FINISHED_PLANE_TOL_M):
    """Section 5's second pass (IP-FC-143, OQ-DES-CW21): how much *thinner* than `t_m` the
    finished, rib-cut wall gets at `z`, measured directly against the cut solid instead of the
    smooth pre-rib surface `_refine` checks above.

    **The minimum distance, not the worst absolute deviation -- the same asymmetry
    `check_cowl_interior.wall_thickness` already has, and for the same reason.** Wherever a rib
    bridges, `solid` (the cavity) retreats well inward, and a point on that retreat legitimately
    reads *farther* from the exterior than `t` -- that is the rib doing its job, not a defect.
    Measured 2026-09-25: an early version of this function used the worst *absolute* deviation
    and reported 5-9 mm 'gaps' at essentially every station inside every notch's z-span, because
    it was scoring the rib's own retreat as a failure. Only a point that reads *closer* to the
    exterior than `t` -- the wall thinner than it should be -- is the failure this pass exists
    to catch, exactly as the finished-wall acceptance check itself already treats it.

    **Whole loop, filtered, not `open_arc`.** `solid` here is the multi-patch fused-and-capped
    cavity (the same topology `smooth` has, since cutting the rib tool leaves everything outside
    its own footprint unchanged) -- and `open_arc`'s chain assembly is built for a single raw cut
    body's section, not this shape's. Measured 2026-09-25: calling it here raises
    `PreconditionFailed` (the section's arc edges do not chain into one open run) at the first
    station tried, on a shape that plainly does have a well-formed interior boundary. The whole
    closed loop is discretized instead, and points within `plane_tol` of a construction plane --
    the straight edge `open_arc` would otherwise have stripped -- are dropped before measuring.
    Confirmed against `distToShape` and raw coordinates on the same shape before being trusted
    for this measurement.

    Returns `None` when the section is not exactly one closed loop, or when every discretized
    point falls within `plane_tol_m` of a construction plane. Both are rare and left unconverted
    rather than raised: this is an additional safety measurement layered on top of section 5's
    existing one, and a station it cannot evaluate is not evidence the wall there is wrong.

    The gap it returns is in meters.
    """
    wires = [w for w in _slice_wires(solid, z_m) if w.isClosed()]
    if len(wires) != 1:
        return None
    pts = [(si.m(p.x), si.m(p.y)) for p in wires[0].discretize(Number=n_check)]
    inner = [(x, y) for x, y in pts
             if all(abs(x * n.x + y * n.y) > plane_tol_m for n in planes)]
    if not inner:
        return None
    thinnest_m = float(np.min(outer_at(z_m).distances(inner)))
    return max(0.0, t_m - thinnest_m)


# --------------------------------------------------------------------------------
# The wall
# --------------------------------------------------------------------------------

#: **The one measurement seam in this module, inert in every build.** `None` means the
#: construction behaves exactly as it ships. A measurement installs a probe here through
#: `wall_measure.probe.installed`, which is where the whole vocabulary of what a probe is and what
#: it may change lives -- deliberately not here, and deliberately not in `cavity`'s signature.
#:
#: It replaced `contour_probe` and `station_floor_mm` parameters on `cavity` and `shell_solid`
#: (OQ-DES-CW34, revised 2026-10-28): those worked, but they advertised measurement-only features
#: in the signature of this subsystem's production entry point. A reader of `cavity` should see the
#: construction and nothing else.
#:
#: Read through `_probe_contour`, `_probe_floor` and `_probe_ribs` rather than directly, so the
#: three places the construction consults it are short and greppable.
_probe = None


def _probe_contour(z_m, pts):
    """The eroded contour at `z_m`, as the construction should use it. Identity in every build.

    `z_m` and `pts` are meters, like everything else the construction carries.
    """
    return pts if _probe is None else _probe.contour(z_m, pts)


def _probe_floor(default):
    """The floor to thin a per-patch union with. `default` in every build."""
    return default if _probe is None else _probe.station_floor(default)


def refuse_uncut_ribs(cut, cores, report=None):
    """`rib_geometry.judge_cut(cut, cores)`, or `Unconverged` naming the tool solids it reaches.

    IP-FC-171, section 7.2.1. The residue check in `cut_and_check` reads a boolean, and measured
    2026-11-15 that boolean returned an empty shape on a cavity holding at least 8641.5 mm3 of
    uncut rib (section 7.2). This reads the cavity's distance to the inner offset of the tool that
    cut it, which is zero exactly when rib material at least `WALL_TOL_M` deep was left behind; it
    has no sample and no clearance in it. It catches a cut the kernel failed to carry out, not a
    tool built wrong: against its own tool's offset, a too-thin tool's cut is clean."""
    judged = rib_geometry.judge_cut(cut, cores)
    reached = [k for k, d in judged if d is not None and d <= rib_geometry.TOUCH_TOL_M]
    if report is not None:
        report.update(rib_cut_distances_m=[d for _k, d in judged])
    if reached:
        raise Unconverged(
            'rib material at least %.4f mm deep is left inside the cavity, in tool solid(s) %s '
            'of %d: the cavity reaches those solids\' inner offset. The cut failed there, and '
            'the wall would be missing material where the rib should be.'
            % (si.mm(WALL_TOL_M), ', '.join(str(k) for k in reached), len(judged)),
            shape=cut)
    return judged


#: The face maker that resolves a section's closed wires into faces, nesting and all.
#: **Bullseye, because it is the one that handles a hole.** Given the two wires of a wall section,
#: `Part::FaceMakerBullseye` returns one face with two wires -- an outer boundary and one hole --
#: and `Part::FaceMakerCheese` agrees with it exactly (958.819 mm2 on the reference station, both).
#: `Part::FaceMakerSimple` does not resolve nesting at all: it returns two separate faces totaling
#: 150914 mm2, the sum of the two enclosed areas rather than the material between them.
RING_FACE_MAKER = 'Part::FaceMakerBullseye'

#: Whether `shell_solid` refuses a wall whose section ring is broken at one of its stations, or
#: only reports it (IP-FC-152, cowl.md OQ-DES-CW26). **On since 2026-11-24, after the survey.**
#: Both kinds at all eight swept `U`, 16 builds and 357 stations, reported no break once a station
#: on a horizontal face was sliced off its plane (`RING_OFF_PLANE_M`); before that, every build
#: had exactly one false positive, all of them on-plane slices. Kept as a switch so a future
#: survey that finds a legitimate break can turn the refusal back into a report.
REFUSE_BROKEN_RING = True

#: How far off a horizontal face's plane `broken_ring_stations` slices when a station lies on
#: one. **A section exactly on a face of the wall is not a section of the ring.** The fit places
#: stations on feature planes, and the nose's rib floor has 16 small faces (0.561 mm2 in all) at
#: such a plane: the slice there returned 10 loops and read as broken at every swept U, while one
#: micrometer either side returned a clean two-loop annulus (measured 2026-11-24, nose at U = 1,
#: z = -8.0000 mm). A micrometer is three orders above the kernel's own tolerances on these
#: solids and two below the smallest feature height.
RING_OFF_PLANE_M = 1.0e-6


def section_regions(wires):
    """Classify a section's closed wires into material regions, letting the kernel do the nesting.

    `Part.makeFace` resolves the whole set at once in about 0.6 s and reports the structure:

        one face with two wires        the ring is continuous
        several faces with one wire    the ring is broken into that many arcs

    It replaced a pairwise containment vote, which answered the same question for two wires
    (200 of 200 points inside on a healthy section, 0 of 200 on a broken one) but could not
    describe more. `Face.Area` on the result is the material area directly, rather than a
    difference of two wire areas near 75000 mm2 that carries both their discretization errors.

    Returns `(faces, wire_counts, area_m2)`, or `None` if the maker will not build. Failing to
    build is reported as unclassifiable rather than as an annulus, so a caller declines to
    measure something it cannot interpret. Moved here from `check_cowl_interior` by IP-FC-152 so
    the build can run it.
    """
    if not wires:
        return None
    try:
        built = Part.makeFace(wires, RING_FACE_MAKER)
    except Part.OCCError:
        return None
    if not built.Faces:
        return None
    return (len(built.Faces), sorted(len(f.Wires) for f in built.Faces),
            sum(si.area_m2(f) for f in built.Faces))


def is_annulus(wires):
    """Is this section one closed ring of material, as a wall section must be?

    True only for a single region with a single hole. **Not a defect test on its own:** a ring
    broken into a single C-shaped arc is also not an annulus, and that arc's wall is sound. The
    defect is two or more loops that do not nest, which is what `broken_ring_stations` asks."""
    got = section_regions(wires)
    if got is None:
        return False
    faces, counts, _area = got
    return faces == 1 and counts == [2]


def broken_ring_stations(wall, zs_m):
    """The stations of `zs_m` where a solid of `wall` has two or more closed section loops that
    are not one annulus: the ring has come apart into arcs (cowl.md OQ-DES-CW26).

    Returns `[(z_m, faces, wire_counts)]`, empty for a sound wall. One slice and one face build
    per solid per station. A station with fewer than two loops is not counted here: it misses
    the part, or the ring is one C-shaped arc whose wall is sound (`is_annulus`).

    A station on the plane of a horizontal face is sliced `RING_OFF_PLANE_M` above and below that
    plane instead, and is broken if either side is: a hole that ends at the plane still shows on
    its own side. A face is horizontal when it is planar and its box is thinner than the offset,
    which a tilted face of any printable size is not."""
    off_mm = si.mm(RING_OFF_PLANE_M)
    broken = []
    for solid in wall.Solids:
        planes_mm = [f.BoundBox.Center.z for f in solid.Faces
                     if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < off_mm]
        for z_m in zs_m:
            z_mm = si.mm(z_m)
            on = [p for p in planes_mm if abs(p - z_mm) < off_mm]
            for at_mm in ((on[0] - off_mm, on[0] + off_mm) if on else (z_mm,)):
                loops = [w for w in solid.slice(App.Vector(0, 0, 1), at_mm) if w.isClosed()]
                if len(loops) >= 2 and not is_annulus(loops):
                    got = section_regions(loops)
                    broken.append((z_m,) + ((None, None) if got is None else (got[0], got[1])))
                    break
    # A station is counted once however many solids or sides break it, and in station order.
    seen = {}
    for entry in broken:
        seen.setdefault(entry[0], entry)
    return [seen[z_m] for z_m in zs_m if z_m in seen]


def refuse_broken_ring(wall, zs_m, breaks):
    """Raise `Unconverged` on the first of `breaks`, as `broken_ring_stations` returns them for
    `zs_m`, when `REFUSE_BROKEN_RING` is set. Separate from `shell_solid` so the refusal can be
    tested on a small solid rather than only on a build of several hundred seconds."""
    if breaks and REFUSE_BROKEN_RING:
        raise Unconverged(
            'the wall\'s section ring is broken into arcs at %d of %d stations, first at '
            'z = %.4f mm: the wall has a hole through it there.'
            % (len(breaks), len(zs_m), si.mm(breaks[0][0])),
            shape=wall, z_m=breaks[0][0])


def _probe_ribs(notches, t_m, report):
    """The dilated rib tools to cut with. `dilated_notches(notches, t_m, report)` in every build."""
    if _probe is None:
        return dilated_notches(notches, t_m, report)
    return _probe.dilate(dilated_notches, notches, t_m, report)


def cavity(body, notched, notches, t_m, overhang_rad, tau_m=TAU_M, budget=64, report=None,
           exterior_split=None, erosion=ErosionSource.SMOOTHED_OFFSET):
    """The solid the wall encloses, entirely within the symmetry cell: sections 4 and 4.5.

    `body` is the un-mirrored symmetry cell before any notch reached it (`half` for the tail,
    `octant` for the nose), and `notches` the cutting tools that were built in
    that same cell, never mirrored. The tools are taken as given rather than recovered as
    `body - notched`, where `notched` is the cell's own buttress-cut body (`cut`/`OctantCut`
    in `cowl_tree`, `shell_solid`'s own first argument): that difference is the same set inside
    the body, and measured 2026-09-02 it costs 47 s a part to compute and leaves a 202-face
    solid that is slower to section than the tools are.

    **`notched` is also taken directly, since 2026-09-26, for one purpose only: the finished
    wall's true exterior for section 5's second pass, below.** `body`'s own exterior is correct
    for the *first* pass -- the smooth surface must be a valid offset of the un-notched OML,
    since no buttress cut exists yet when it is fitted -- but it is the wrong reference for the
    *second*: wherever a buttress tool has already removed exterior material, `body`'s exterior
    and the finished part's no longer agree. Found by direct measurement (IP-FC-143): at the
    worst point of a real thin station, `body`'s own section was 26.5 mm from the point the real,
    finished wall's exterior passed only 0.56 mm from -- two different surfaces, not a sampling
    or tolerance difference. **Read by slicing `notched` directly, never by cutting it against
    the cavity here.** A second, slightly different boolean between `notched` and this
    function's own cavity would be exactly the "two shapes each independently ... then a
    boolean between them" trap `shell_solid`'s own docstring already recounts three instances
    of -- the one authoritative cut stays `shell_solid`'s `notched.cut(inside)`, and this
    function only ever compares two already-sliced contours, the same way `outer_at` below
    already does against `body`.

    **Every station's section is a cell, not a full loop, and it is treated as one.** `body` is
    a real solid with a flat construction face wherever it was cut to make the cell, so its
    section is a closed loop only in the topological sense; the loop's straight portion is that
    construction cut, not part of the OML. `open_arc` removes it before anything is fitted, and
    the flat cap that restores it (`_lid`, `_side_caps`) is added back afterwards as its own
    exact planar face, so the fitted surface itself is genuinely open with two ends, never
    periodic. `shell_solid` cuts this cavity out of the cell's own buttress-cut body first, and
    mirrors the finished cell wall -- not this cavity, and not the cell's un-notched body --
    across the same planes exactly once; an exact flat face mirrors onto itself, which is what
    makes that mirror-sew exact instead of the near-miss the two superseded attempts left at the
    seam.

    **Two steps, not one, within the cell.** The surface is fitted through the eroded cell body
    -- an open rounded-rectangle arc, smooth everywhere but at its own two known ends -- and the
    ribs (the cell's own tools only) are then subtracted from the closed result as a solid.
    `dilated_notches` records what fitting a surface through the creased contour instead cost,
    and why the identity is evaluated in 3-D here rather than station by station in 2-D.

    **Section 5 runs twice, against two different shapes (IP-FC-143, OQ-DES-CW21).** The first
    pass, `_refine`, converges the smooth surface above against the true erosion before any rib
    reaches it, seeded with every notch edge up front so its own bisection has less to find later
    (OQ-DES-CW22) -- but that convergence is not sufficient on its own: the *finished*, rib-cut
    wall can read thinner than `tau` at a station the smooth surface already passes, because the
    rib cut removes measurably more material there than the smooth offset predicts, near the
    shallow-angle end of this construction's notch angles. The second pass, after the rib cut
    below, re-measures the finished wall on an independent grid -- a uniform pass everywhere plus
    extra density around each notch edge (`EDGE_SCAN_MARGIN_M`/`EDGE_SCAN_STEP_M`), not merely
    `_refine`'s own row midpoints, which a real build was found to miss the defect at entirely --
    and, where a scanned point exceeds `tau`, inserts the midpoint of the two already-adjacent
    rows that bracket it and re-cuts. Round 0 scans every patch in full; every round after only
    re-scans a `POST_CUT_RESCAN_MARGIN_M` window around that round's own insertions, sized from a
    direct measurement of how far one such insertion's effect actually reaches (OQ-DES-CW22) --
    bounded by `POST_CUT_ROUNDS`, since evidence gathered before this was written shows the gap
    does not always close quickly, and an unconverged build raises rather than ships a wall this
    pass has already measured as thin.

    **`budget` = 64, not `POST_CUT_ROUNDS`, is the limit that actually binds at a tight `tau`, and
    it binds on a tail.** Measured 2026-10-12 (IP-WTM-28): on `tail_shell` at `U` = 0.5 this pass
    raises `Unconverged` at `tau` = 0.02 and 0.01, both times against the station budget while
    applying a round's insertions -- 20 → 36 → 62 → 94 stations and 23 → 43 → 77 -- with round 6
    never reached. It does that while making no progress: this pass's own first-round worst gap is
    0.0601 mm at `tau` = 0.05, 0.02 and 0.01 alike, and 77 of its over-tolerance stations at 0.02
    sit in intervals already at the `2 * MIN_INTERVAL_M` floor, which cannot be split at any budget.
    **So inserting stations is not a lever on the tail's residual**, and raising either constant is
    buying more of something measured not to work (`cowl.md` OQ-DES-CW28, alternative 7).

    **`exterior_split`, opt-in, off by default (IP-WTM-26).** Give it a list and round 0 of the
    post-cut loop appends `(z, gap_to_notched, gap_to_oml)` a station: the same
    `_finished_wall_gap` measure on the same section, once against each of the two exteriors this
    construction necessarily has. Costs one extra distance field per round-0 station and nothing at
    all when left `None`, so production is unaffected.

    **What `tau` is compared against here is not what the acceptance gate reports.**
    `_finished_wall_gap` below is a plain minimum with no corner exclusion; the gate's published
    figure is `wall_measure.candidates.corner_excluded_min` at a finer spacing. On that same
    `U` = 0.5 wall they read 0.03763 and 0.01345 mm, a factor of 2.80, essentially all of it corner
    exclusion rather than sampling. Setting `tau` = `WALL_TOL_M` therefore does not ask for a
    `WALL_TOL_M` wall; which of the two measures should be authoritative is OQ-DES-CW29.

    **`erosion` chooses how each station's arc is eroded** (`ErosionSource`), and nothing else
    changes with it: the same stations, sample counts, fit, ribs and checks. The default is
    today's construction; which one the cowls use on the exact OML blank is oml.md
    OQ-DES-OML25.
    """
    if not isinstance(erosion, ErosionSource):
        raise PreconditionFailed('erosion must be an ErosionSource, not %r' % (erosion,))
    planes = cell_boundary_planes(body)
    lo_m, hi_m = z_extent(body)
    z_lo_m, z_hi_m = lo_m + END_INSET_M, hi_m - END_INSET_M

    arcs = {}
    outers = {}
    fits = {}
    rungs = {}
    finished_outers = {}

    def key(z_m):
        return round(z_m / Z_TOL_M)

    def body_arc(z_m):
        """`(open arc, plane at its start, plane at its end, flip)`, cached -- every user of a
        station's true exterior goes through this, so the cell's construction edges are
        stripped out, and the arc's orientation fixed, exactly once per station."""
        k = key(z_m)
        if k not in arcs:
            wires = _slice_wires(body, z_m)
            if len(wires) != 1:
                raise PreconditionFailed(
                    'P2: the cell body sections into %d loops at z = %.4f mm, not one'
                    % (len(wires), si.mm(z_m)))
            arcs[k] = open_arc(wires[0], planes)
        return arcs[k]

    # **One sample count for the whole part, taken from its widest section.** The fit needs a
    # rectangular grid, so every station in a patch must carry the same number of points; taking
    # it from the widest section makes the spacing finest where the contour is longest and never
    # coarser than `FIT_ARC_M` anywhere.
    widest_m = max(si.length_m(body_arc(z_m)[0])
                   for z_m in (z_lo_m, 0.5 * (z_lo_m + z_hi_m), z_hi_m))
    n_fit = fit_samples(widest_m)
    n_check = check_samples(widest_m)

    # The station floor this loop applies, and the contour every row is built from, are both read
    # through `_probe_floor` and `_probe_contour`. Both are the identity in every build. What a
    # measurement may do with them, and why the floor override is not a way to force a station in,
    # is `wall_measure.probe`.

    def fit_at(z_m):
        """The eroded cell arc at `z_m`, at fit resolution: one row of the grid.

        **The measurement seam is applied here, and here is the only place it works
        (OQ-DES-CW34).** An earlier version of the hook transformed the rows `_refine` returned,
        which looked equivalent and is not: section 5's second pass re-fits with
        `new_rows = [(z, fit_at(z)) for z in new_zs]`, so it rebuilds its rows from this function
        and a perturbation applied downstream of `_refine` is discarded on the first post-cut
        round. Measured, that showed as a cavity whose first fuse differed per dose -- 36399.76,
        36401.90 and 36409.40 mm3 against a 36398.69 control -- and whose *second* fuse came back
        at the control's 36398.64 for every dose, so the finished wall was unperturbed and the
        series read as a null result. Hooking the contour source instead makes every row the
        construction ever builds carry the perturbation, which is what "a different candidate
        interior surface" means.
        """
        k = key(z_m)
        if k not in fits:
            arc, p_start, p_end, flip = body_arc(z_m)
            # The rung is recorded per station, for the reason `eroded_arc`'s own docstring
            # gives: it is selected by whether the kernel refused the rung below, so it is the
            # one thing that makes a changed wall volume attributable (OQ-DES-CW36).
            rungs[k] = {}
            if erosion is ErosionSource.EXACT_POINTWISE:
                eroded = eroded_arc_exact(body, arc, t_m, z_m, p_start, p_end, flip,
                                          record=rungs[k])
            else:
                eroded = eroded_arc(arc, t_m, z_m, p_start, p_end, flip, record=rungs[k])
            pts = _resample_open(eroded, n_fit)
            fits[k] = _probe_contour(z_m, pts)
        return fits[k]

    def outer_at(z_m):
        """The exterior at `z_m` as a dense polyline: what the wall is measured out to.

        **`body`'s exterior, correct only before any buttress cut.** Section 5's first pass
        uses this -- the smooth surface must offset the un-notched OML, since no cut exists yet
        when it is fitted. `finished_outer_at` below is the post-cut equivalent, and the two
        must never be swapped."""
        k = key(z_m)
        if k not in outers:
            arc, _p0, _p1, flip = body_arc(z_m)
            outers[k] = open_contour(arc, n_check, flip)[1]
        return outers[k]

    def finished_outer_at(z_m):
        """The *finished* exterior at `z_m`, from `notched`, not `body`: section 5's second
        pass.

        **Sliced directly, never by cutting `notched` against this function's own cavity.**
        Wherever a buttress tool has already removed exterior material, `body`'s exterior and
        the real, finished part's diverge -- measured 26.5 mm apart at one real thin station's
        worst point, against the 0.56 mm the finished wall's own exterior actually reads there
        (IP-FC-143). A fresh boolean between `notched` and the cavity here would risk exactly
        the "two independently-built shapes, then a boolean between them" mistake
        `shell_solid`'s docstring already recounts three times; comparing two already-sliced
        contours instead is the same safe pattern `outer_at` above already uses.

        **Whole loop, filtered, not `open_arc` -- the same reason and the same fix
        `_finished_wall_gap` already needed for `solid`'s own section.** Tried `open_arc` first
        and it failed the same way: measured 2026-09-26, `_chain` raises `PreconditionFailed`
        ("do not chain into one open run") at the very first station tried, on `tail_shell`
        `U` = 1.0 -- a build with no buttress cut anywhere near a construction plane, so a
        notched cell's section cannot be relied on to chain cleanly even where `body`'s always
        did. The whole closed loop is discretized instead, with points near a construction plane
        dropped exactly as `_finished_wall_gap` already drops them from `inner`.

        **Built open (`closed=False`), never closed, and that is the whole fix.** A first version
        of this passed the filtered points to `_Polyline` at its default `closed=True`, on the
        reasoning that both sides of every comparison exclude the same zone so the closing chord
        could never be nearest to a surviving point -- wrong, measured the same day: the tail's
        one construction plane is the cell's flat diameter side, so the excluded strip spans the
        section's full width (x = -50 to +50 at this build's scale), and the closing chord across
        it is a near-straight line at `y` just above `FINISHED_PLANE_TOL_M` from one side to the
        other -- which sits *close to*, not far from, a legitimate kept point anywhere along that
        same flat side. Measured directly: this gave `_finished_wall_gap` a 'thinnest' of
        0.006-0.09 mm (a 0.59-0.55 mm 'gap') at *every* station near the cell's open end on a
        `U` = 1.0 build previously always clean, because the closing chord passed within a tenth
        of a millimeter of real, legitimate interior points nowhere near any actual notch.
        `outer_at` above never had this failure because `open_contour` already builds its
        polyline `closed=False` -- the same discipline, applied here without `open_arc`'s own
        chain-assembly step, which is what could not be reused in the first place.

        **The filtered points are rotated to start inside the excluded run, not assumed to
        already start there.** `wire.discretize` begins at whatever parameter OCC happens to
        pick, so the excluded construction-plane strip can land split across the start and end of
        the raw point list rather than as one contiguous block in the middle; naively slicing
        would then treat it as if there were two separate exteriors. Rotating so index 0 is
        inside the first excluded run makes everything after it, up to the next excluded run, the
        one true open arc.

        **May see more than one wire where `body_arc` only ever saw one.** A buttress slot can
        make the cell's own exterior boundary trace in and back out around it without splitting
        the wire, but is not guaranteed to -- so, unlike `body_arc`'s strict P2, the largest
        enclosed area (by `_wire_area`, the same measure `check_cowl_interior.wall_thickness`
        was corrected to sort by, IP-FC-143) is taken as the true exterior when there is more
        than one. **A second, separate exclusion run is refused, not merged.** The tail's single
        cell plane crosses the loop's boundary along one contiguous run; the nose's two planes
        have never been exercised through this path, and a second run there would need
        stitching into the comparison rather than being silently dropped."""
        k = key(z_m)
        if k not in finished_outers:
            wires = [w for w in _slice_wires(notched, z_m) if w.isClosed()]
            if not wires:
                raise PreconditionFailed(
                    'P2: the buttress-cut cell has no closed section at z = %.4f mm'
                    % si.mm(z_m))
            wire = (wires[0] if len(wires) == 1
                    else max(wires, key=lambda w: abs(_wire_area_m2(w))))
            # The section crosses into SI here, once, and every test below is meters.
            pts = [(si.m(p.x), si.m(p.y)) for p in wire.discretize(Number=n_check)]

            def excluded(point):
                x, y = point
                return not all(abs(x * n.x + y * n.y) > FINISHED_PLANE_TOL_M for n in planes)

            exc_idx = [i for i, p in enumerate(pts) if excluded(p)]
            if not exc_idx:
                raise PreconditionFailed(
                    'P2: no construction-plane crossing found in the buttress-cut cell\'s '
                    'section at z = %.4f mm' % si.mm(z_m))
            rotated = pts[exc_idx[0]:] + pts[:exc_idx[0]]
            kept, runs = [], 0
            prev_excluded = True
            for point in rotated:
                exc = excluded(point)
                if not exc:
                    kept.append(point)
                    if prev_excluded:
                        runs += 1
                prev_excluded = exc
            if not kept:
                raise PreconditionFailed(
                    'P2: every discretized point of the buttress-cut cell\'s section at '
                    'z = %.4f mm falls within %.2f mm of a construction plane'
                    % (si.mm(z_m), si.mm(FINISHED_PLANE_TOL_M)))
            if runs > 1:
                raise PreconditionFailed(
                    'P2: the buttress-cut cell\'s section at z = %.4f mm crosses a '
                    'construction plane in %d separate places, not one -- only a single '
                    'contiguous exterior run is handled here' % (si.mm(z_m), runs))
            finished_outers[k] = _Polyline(kept, closed=False)
        return finished_outers[k]

    note('interior: z %.3f .. %.3f mm, %d fit points (%.3f mm apart), %d check points '
         '(%.3f mm apart), %d cell plane(s)'
         % (si.mm(z_lo_m), si.mm(z_hi_m), n_fit, si.mm(widest_m / n_fit), n_check,
            si.mm(widest_m / n_check), len(planes)))
    if report is not None:
        # **The circumferential sampling as numbers, not only in the log line above (IP-WTM-26).**
        # IP-WTM-36 showed the *axial* seed is a fixed count and that raising it hits a floor near
        # 0.0071 mm on a nose at `U` = 4. Whether that floor is the **circumferential** fit
        # resolution is the next question, and it cannot be asked from a log string: at `U` = 4 the
        # nose fits at 1.002 mm around the section against a 0.6 mm wall, so the control rows are
        # further apart than the wall is thick. Section 6.8.3 excluded `FIT_ARC_M` as a cause of the
        # `U` *trend*, correctly, because it saturates once its count floor stops binding -- but a
        # quantity that saturates is the right shape for a floor, which is a different claim.
        report.update(fit_points=n_fit, fit_spacing_m=widest_m / n_fit,
                      check_points=n_check, check_spacing_m=widest_m / n_check,
                      widest_section_m=widest_m)

    # **The body's own creases, not the notches'.** The surface follows the un-notched blank
    # now, so a rib start is not a boundary for it -- the rib is subtracted afterwards and
    # brings its own edges. Splitting at every rib end is what made the tail 60 patches.
    features_m = feature_stations(body, z_lo_m, z_hi_m)
    patches = _patches(z_lo_m, z_hi_m, features_m)

    # **The notches' own edges, this time -- for section 5's second-pass scan, not for
    # patching.** The same function, called against the actual tools instead of `body`, reads
    # off exactly where a rib's own ramp starts, ends, or meets the cut plane: the axial
    # positions `EDGE_SCAN_MARGIN_M`/`EDGE_SCAN_STEP_M` sample finely around, below.
    notch_edges_m = feature_stations(notches, z_lo_m, z_hi_m)
    if not patches:
        raise PreconditionFailed('the part is shorter than the %.2f mm interval floor'
                                 % si.mm(MIN_INTERVAL_M))

    # **One closed solid per patch, fused, rather than one sewn shell.** Interpolation makes
    # adjacent patches pass exactly through the station they share, so their edges now coincide
    # rather than merely agreeing to a fitting tolerance -- but capping each patch and fusing is
    # kept regardless. A sew has to be told how far apart two edges may be before it joins them,
    # and a number that is wrong in either direction fails silently: too small and the shell
    # stays open, too large and it welds across a gap that was real. The fuse needs no such
    # number.
    def assemble_patch(surf, rows, is_lo_end, is_hi_end):
        """One patch's closed solid plus its outward end-overrun piece(s), from an already-fit
        surface. Split out from the patch loop below so a post-cut re-fit (section 5, second
        pass) can rebuild one patch without repeating `_refine`'s own convergence."""
        u0, u1, _v0, _v1 = surf.bounds()
        lids = [_lid(surf, u0, rows[0][0], planes), _lid(surf, u1, rows[-1][0], planes)]
        sides = _side_caps(surf, planes)
        main = Part.Solid(Part.Shell([surf.toShape()] + lids + sides))
        extra = []
        # **The two open ends are extended past the part, not stopped at it.** A station may
        # not sit exactly on a planar end -- sectioning there returns the end face's boundary
        # rather than the body's -- so the cavity stops `END_INSET_M` short at each end, and a
        # cavity that stops short leaves a film of solid material closing the very opening the
        # cowl is open at. It renders, it is valid, and it is a cowl with its ends skinned
        # over. Extending the end caps outward removes it, and the extension falls outside the
        # blank so it cuts nothing else.
        if is_lo_end:
            extra.append(lids[0].extrude(si.vec_m(0.0, 0.0, -END_OVERRUN_M)))
        if is_hi_end:
            extra.append(lids[1].extrude(si.vec_m(0.0, 0.0, END_OVERRUN_M)))
        return main, extra

    patch_entries = []
    started = time.time()
    for index, (p_lo_m, p_hi_m) in enumerate(patches):
        at = time.time()
        zs_m = _seed(p_lo_m, p_hi_m, p_lo_m <= z_lo_m, p_hi_m >= z_hi_m)
        # **Front-loaded with the notch topology's own edges (OQ-DES-CW22).** Section 5's second
        # pass used to discover every station it needed one bisection at a time, which is what
        # made real convergence expensive (IP-FC-143): up to six rounds, each re-scanning the
        # whole patch, to reach a station `_refine`'s own uniform seed was never going to suggest
        # on its own. Seeding `_refine` with every notch edge inside this patch up front, before
        # its own convergence ever runs, lets its existing bisection discipline (never an
        # arbitrary station, only ever the exact midpoint of two already-adjacent rows) settle
        # around them from the start -- this is not the "insert an arbitrary station into an
        # already-converged fit" case measured catastrophic before this pass was written; it is a
        # richer starting seed for a convergence that has not run yet.
        zs_m = sorted(set(zs_m)
                      | {e for e in notch_edges_m if p_lo_m < e < p_hi_m})
        # **The union is where a near-duplicate pair gets in** (IP-FC-144, OQ-DES-CW24
        # alternative 2). The seed stations and the notch edges are filtered against
        # themselves but never against each other, so two individually legitimate stations
        # can land arbitrarily close. Measured: this costs no accuracy -- same worst wall
        # error, 0.0496 mm, at 30 rows instead of 36 and 416.9 s instead of 539.8 s.
        default_floor_m = station_floor(t_m)
        floor_m = _probe_floor(default_floor_m)
        kept = _thin_stations(zs_m, floor_m)
        if len(kept) != len(zs_m):
            note('    patch %d: %d stations -> %d on the %.3f mm floor'
                 % (index, len(zs_m), len(kept), si.mm(floor_m)))
        if floor_m != default_floor_m:
            # Printed whenever a measurement is in force, dropped stations or not, so a log can
            # never be read as a production build's station set when it is not one.
            note('    patch %d: %d stations, floor overridden to %.3f mm from %.3f '
                 '(measurement)'
                 % (index, len(zs_m), si.mm(floor_m), si.mm(default_floor_m)))
        zs_m = kept

        # P1 over the patch, on the un-notched cell body, before anything is fitted. The two
        # contours being compared must be in the same order -- point i means the same place on
        # the section at both z -- which is exactly what `flip` guarantees across stations.
        prev = None
        for z_m in zs_m:
            arc, _p0, _p1, flip = body_arc(z_m)
            here, _d = open_contour(arc, n_check, flip)
            if prev is not None:
                _check_slope(prev[1], here, prev[0], z_m, overhang_rad)
            prev = (z_m, here)

        rows, surf, worst = _refine(fit_at, outer_at, zs_m, t_m, tau_m, budget, n_check)
        # Section 4.5: both cowls are open axially -- the tail at both ends, the nose body where
        # it is cut to the closure parts -- so a patch is closed by the two contours it already
        # has and there is no turnover to handle. The caps come from the fitted surface's own iso
        # curves rather than from the sample polygon, so the cap edge *is* the surface edge and
        # the piece closes without a tolerance argument. `_side_caps` closes the *other* pair of
        # free edges, along the cell's construction plane(s), which `_lid` does not reach.
        is_lo_end, is_hi_end = p_lo_m <= z_lo_m, p_hi_m >= z_hi_m
        main, extra = assemble_patch(surf, rows, is_lo_end, is_hi_end)
        patch_entries.append({'p_lo_m': p_lo_m, 'p_hi_m': p_hi_m,
                              'is_lo_end': is_lo_end, 'is_hi_end': is_hi_end,
                              'rows': rows, 'main': main, 'extra': extra})
        if report is not None:
            # **Pass 1's own worst, per patch, which only the log carried before (IP-WTM-36).**
            # It is the figure that shows this pass stopping *coarser* at larger `U` -- 0.0129 mm
            # on a nose at `U` = 1 against 0.0308 at `U` = 4, both inside `TAU_M` = 0.05 and so both
            # accepted -- because `_seed` takes a fixed `SEED_MAX` stations for any patch over
            # `SEED_LONG_M` and bisection stops at the first subdivision that passes. A figure
            # that explains a `U` trend should not be reachable only by parsing a log line.
            report.setdefault('smooth_patches', []).append(
                {'p_lo_m': float(p_lo_m), 'p_hi_m': float(p_hi_m), 'seeded': len(zs_m),
                 'stations': len(rows), 'worst_m': float(worst)})

        note('patch %d/%d  z %9.4f .. %9.4f mm (%6.3f mm)  %2d seeded -> %2d stations  '
             'worst wall %.4f  %5.1f s  [%.0f s total]'
             % (index + 1, len(patches), si.mm(p_lo_m), si.mm(p_hi_m),
                si.mm(p_hi_m - p_lo_m), len(zs_m), len(rows),
                si.mm(worst), time.time() - at, time.time() - started))
        # **The positions, in the log and not only in the report.** Two builds that both settle
        # on the same number of stations have not necessarily settled on the same stations, and
        # a build that lands elsewhere produces a different surface, different end caps and a
        # different wall while the progress line above reads identically.
        note('    at %s mm' % ' '.join('%.4f' % si.mm(z_m) for z_m, _pts in rows))
        # **Which rung of the offset ladder each station landed on** (OQ-DES-CW36). The rung is
        # chosen by whether `makeOffset2D` refused the one below, so it can differ between two
        # builds of the same part while every stated tolerance still holds -- and the contours the
        # rungs produce differ by up to 2.0e-4 mm, which is what carries into the wall's volume.
        # Printed only when some station needed a retry, because the common case is every station
        # on the first rung and a line saying so every build would be noise.
        #
        # **Taken from this patch's own rows rather than from `rungs` as a whole**, which
        # accumulates across patches: `fit_at` caches by station, so a station shared between two
        # patches is recorded once, in whichever patch reached it first. Every shipped
        # configuration is `patch 1/1` and the two readings agree there -- this is correct for the
        # multi-patch case that does not ship, rather than silently counting the whole part.
        here = [rungs[key(z_m)] for z_m, _pts in rows if key(z_m) in rungs]
        retried = sorted((r['z_m'], r['n'], r['n0']) for r in here if r.get('rung'))
        if retried:
            note('    offset ladder: %d of %d station(s) retried -- %s'
                 % (len(retried), len(here),
                    ', '.join('z %.4f to n=%d (from %d)' % (si.mm(z_m), n, n0)
                              for z_m, n, n0 in retried)))

    def fuse_smooth(entries):
        pieces = []
        for entry in entries:
            pieces.append(entry['main'])
            pieces.extend(entry['extra'])
        note('fusing %d pieces' % len(pieces))
        at = time.time()
        fused = pieces[0]
        for piece in pieces[1:]:
            fused = fused.fuse(piece)
        fused = fused.removeSplitter()
        note('smooth interior: %d solids, valid=%s, %.4f mm3, %.0f s to fuse'
             % (len(fused.Solids), fused.isValid(),
                si.volume_m3(fused) * si.MM3_PER_M3, time.time() - at))
        return fused

    smooth = fuse_smooth(patch_entries)

    # Section 4.2's right-hand term, applied here rather than fitted into the surface above.
    # **Fused into one tool, and the result verified against it.** Cutting with a list of
    # twenty-two separate tools is what the earlier code did, and it succeeds on one surface
    # and partially fails on another -- the failure is silent, because a cavity with a rib left
    # in it is still a valid closed solid. Fusing first costs a few seconds and gives the
    # kernel one boolean to reason about instead of twenty-two.
    #
    # **IP-FC-116's route (a) -- cut one tool at a time with the residue check after each --
    # was tried here and reverted, 2026-09-11.** The item cites a harness measurement of 202 s
    # against 256 s for cutting one at a time. Run end to end on the real tail at `U` = 1
    # instead of in that harness, cutting one at a time cost **485 s** against this route's
    # **330 s** -- 47% slower, not faster, and a second attempt deferring `removeSplitter` to
    # once after the loop, in case 22 cleanup passes over a growing shape were the cause,
    # measured 498 s, no better. **What says the geometry was unaffected is the residue and
    # the topology, not the volume**: both variants closed with 0.000000 mm3 of rib left
    # inside, one valid solid, and a worst wall error matching this route's to the fourth
    # decimal (0.0480 against 0.0479). Their `Shape.Volume` figures agree to 0.07% as well,
    # but that is not evidence and is recorded only so the numbers are not mistaken for it --
    # IP-FC-119 measured `Shape.Volume` wrong by 0.16 to 0.24% on exactly these B-spline
    # solids, so a 0.07% agreement sits *inside* the instrument's own error and would look
    # the same whether the walls matched or not. So the geometry was never in question on
    # the evidence that can carry it, only the time, and cutting one
    # tool at a time against a solid whose face count grows with every prior cut is simply
    # more expensive than fusing the tools first and handing the kernel one clean cut against
    # the pristine interior. The harness that produced 202/256 was not this function and
    # evidently was not representative of it; kept as the reference for what to re-examine if
    # this is revisited, not as a result to trust unverified again.
    #
    # **Computed once, outside the post-cut refinement loop below.** The dilated tool depends
    # only on `notches` and `t`, neither of which the loop below ever changes -- only the
    # smooth surface it cuts does -- so re-dilating and re-fusing it on every round would repeat
    # the single most expensive step in the whole build (IP-FC-116: ~72 s dilating, ~260 s
    # fusing at `U` = 1, both growing with `U`) for no reason.
    ribs = _probe_ribs(notches, t_m, report)
    tool = ribs[0] if len(ribs) == 1 else ribs[0].fuse(ribs[1:]).removeSplitter()

    # **The exact rib-cut check needs the tool's inner offset, built once, here** (IP-FC-171,
    # section 7.2.1). A cut leaves rib material `WALL_TOL_M` deep exactly when the cavity reaches
    # the inner offset of the tool that cut it, and that tool does not change between the cuts
    # below. The offset is built in a child process with a time limit, because a kernel cut in it
    # can fail to return and nothing in this process could stop it (OQ-DES-CW41).
    at = time.time()
    try:
        cores, offset_report = rib_offset_worker.bounded_inner_offset(tool, WALL_TOL_M)
    except rib_offset_worker.OffsetNotBuilt as exc:
        # The tool is the evidence: the offset that failed is of this shape, and IP-FC-172's
        # diagnosis needed exactly it, saved by a refusal.
        raise Unconverged('the rib cut cannot be checked: %s' % exc, shape=tool) from exc
    note('rib tool inner offset: %d solid(s), %d cell retries, %.0f s (limit %.0f s)'
         % (len(cores), sum(s['retries'] for s in offset_report['solids']), time.time() - at,
            offset_report['limit_s']))
    if report is not None:
        report.update(rib_offset_s=time.time() - at, rib_offset_limit_s=offset_report['limit_s'])

    def cut_and_check(smooth_shape):
        """One rib cut plus its two existing identity checks (section 4.2's residue, and the
        cavity's own connectivity), factored out so the post-cut refinement loop below can
        redo just this step -- the expensive dilation above is not repeated."""
        at = time.time()
        cut = smooth_shape.cut((tool,), si.RIB_CUT_FUZZ_MM).removeSplitter()
        left = cut.common((tool,), si.RIB_CUT_FUZZ_MM)
        if si.volume_m3(left) > RIB_RESIDUE_M3:
            note('    %.4f mm3 of rib survived the cut; taking it out again'
                 % (si.volume_m3(left) * si.MM3_PER_M3))
            cut = cut.cut((left,), si.RIB_CUT_FUZZ_MM).removeSplitter()
            left = cut.common((tool,), si.RIB_CUT_FUZZ_MM)
        if si.volume_m3(left) > RIB_RESIDUE_M3:
            raise Unconverged(
                '%.4f mm3 of dilated rib is still inside the cavity after the cut and one '
                'retry, in %d piece(s). The cavity is therefore larger than the erosion allows '
                'and the wall will be thin or missing wherever that rib should have been -- '
                'and since the ribs are what bridge the buttress slots, the wall comes out in '
                'pieces. Nothing downstream catches this: the cavity is a valid closed solid '
                'either way.' % (si.volume_m3(left) * si.MM3_PER_M3,
                                 len(left.Solids)), shape=cut)
        if len(cut.Solids) != 1:
            if report is not None:
                report.update(
                    disconnected_pieces=[(si.volume_m3(s), si.bbox_m(s))
                                         for s in cut.Solids],
                    rib_tool=tool)
            raise Unconverged(
                '%d disconnected solids where the cavity should be one. There is no zero rib '
                'residue reading that makes this acceptable: a rib is what bridges a buttress '
                'slot, so a cavity split into pieces means a rib did not form a connection '
                'somewhere, not that the geometry has a legitimate second piece. This is '
                'checked separately from the residue above because a rib can be volumetrically '
                'fully removed and still fail to bridge -- disconnection is a topology defect, '
                'not a volume one, and a disconnected result is refused at any `U`, never '
                'accepted as one more shape mirroring has to handle.' % len(cut.Solids),
                shape=cut)
        # The exact check, after the two above (IP-FC-171): see `refuse_uncut_ribs`. The two
        # above stay: they are cheaper, and each refuses with its own account of what went wrong.
        judged = refuse_uncut_ribs(cut, cores, report)
        note('ribs cut in %.0f s, %.6f mm3 left inside, nearest the inner offset %.6f mm'
             % (time.time() - at, si.volume_m3(left) * si.MM3_PER_M3,
                si.mm(min((d for _k, d in judged if d is not None), default=float('nan')))))
        return cut, si.volume_m3(left)

    solid, rib_residue_m3 = cut_and_check(smooth)

    # **Section 5's second pass: the finished, rib-cut wall, not only the smooth surface above.**
    # Everything up to here converges the smooth interior against the true erosion (section 4.2)
    # before any rib is cut into it -- proven correct by IP-FC-143's own investigation to be
    # insufficient on its own: the finished wall can read thinner than `tau` at a station the
    # smooth surface already passes cleanly, specifically near the tail's shallow-angle diagonal
    # buttresses, because the rib cut removes measurably more material there than the smooth
    # surface's own offset predicts -- a real, bounded property of the dilated rib tool meeting
    # the fitted surface at a shallow angle, not a defect in the fit above.
    #
    # **Extends the existing bisection discipline; does not invent a new one.** Tested directly
    # before this was written: forcing an extra station at an arbitrary `z` -- one that is not
    # the exact midpoint of two already-adjacent rows -- made the finished wall dramatically
    # *thinner* everywhere in the patch (0.10-0.35 mm worse at every flagged station, tail
    # `U` = 3.0), not better. Only a station inserted the same way `_refine` already inserts one
    # -- the exact midpoint of two rows that are already adjacent -- keeps the fit's own row
    # spacing regular enough not to damage it. So this loop checks the same candidate points
    # `_refine` would (every current midpoint, per patch), against a different measurement: the
    # finished solid's own section, not the smooth surface's.
    #
    # **Bounded by round count as well as by station count.** Uniformly tightening `tau` 5x
    # (IP-FC-143, 2026-09-25) moved most flagged stations toward `t`, but the single worst one
    # barely moved (+0.0012 mm of a 0.0531 mm deficit) even at that much finer a grid -- so full
    # convergence at the hardest station is not guaranteed cheaply, and `POST_CUT_ROUNDS` exists
    # so a build that is not converging raises `Unconverged` (refusing to silently ship a wall
    # this pass has caught) rather than repeating the single most expensive step in this
    # function -- the cut, not the dilation, which is cached above -- an unbounded number of
    # times.
    # **Scanned on a grid independent of the smooth-fit rows, not just at their own midpoints.**
    # Checking only the current rows' midpoints (as `_refine`'s own pre-cut pass does) missed the
    # defect entirely, tested 2026-09-25: `tail_shell` `U` = 3.0's rows never happen to bracket
    # z = -217.7270 at a midpoint, so a version of this loop that only checked existing midpoints
    # converged after zero rounds while the acceptance check's own, differently-spaced 12-station
    # grid still read that station 0.0531 mm thin. A failing scan point still only ever causes a
    # midpoint insertion, never a station at the failing point itself -- test 2 in this item's
    # own pre-implementation check showed exactly why that discipline matters -- it is looked up
    # against the two already-adjacent rows that bracket it and *their* midpoint is what gets
    # inserted, same as `_refine` would do if it had found the same interval wanting.
    # **The scan grid itself, built once, not every round.** Each patch's outer bound (its
    # first and last row) never moves once `_refine` has converged -- a round only ever inserts
    # *interior* rows -- so the set of z's worth checking is round-invariant, even though which
    # row-pair brackets each one is not. Uniform coverage stays everywhere a defect could in
    # principle be found anywhere; the extra density around each notch edge targets exactly
    # where this item's own investigation says the sharp local peak actually lives, and does not
    # replace the uniform pass's own coverage of everywhere else.
    round0_scan_by_patch = {}
    for ei, entry in enumerate(patch_entries):
        z0_m, z1_m = entry['rows'][0][0], entry['rows'][-1][0]
        # **1 mm apart, not tied to the row count.** A 76-point scan (4x this patch's own 19
        # rows) missed the defect at `z` = -217.7270 by 2 mm and read 0.0430 mm there against
        # the acceptance check's own 0.0531 mm at the exact station -- close enough that the
        # cause was under-sampling a real, fairly sharp local peak, not a difference in what
        # is being measured.
        n_scan = min(_steps(z1_m - z0_m, POST_CUT_SCAN_STEP_M, 40), 500)
        zs_m = [z0_m + (z1_m - z0_m) * k / float(n_scan - 1) for k in range(n_scan)]
        n_edge = 0
        for edge_m in notch_edges_m:
            if not (z0_m < edge_m < z1_m):
                continue
            lo_m = max(z0_m, edge_m - EDGE_SCAN_MARGIN_M)
            hi_m = min(z1_m, edge_m + EDGE_SCAN_MARGIN_M)
            steps = _steps(hi_m - lo_m, EDGE_SCAN_STEP_M, 2)
            zs_m.extend(lo_m + (hi_m - lo_m) * m / float(steps) for m in range(steps + 1))
            n_edge += steps + 1
        round0_scan_by_patch[ei] = sorted(set(zs_m))
        note('    patch %d/%d scan: %d uniform + %d edge-focused (%d notch edge(s)) -> %d points'
             % (ei + 1, len(patch_entries), n_scan, n_edge, len(notch_edges_m),
                len(round0_scan_by_patch[ei])))

    # **Round 0 scans every patch in full; round 1 onward only re-scans a window around that
    # round's own insertions (OQ-DES-CW22).** A patch with no entry in `current_scan` is not
    # scanned at all that round -- correct, not just cheap, because patches are independent: a
    # change to one patch's fit and cut cannot move another patch's cavity boundary (each
    # contributes its own closed solid to the fuse, which cannot alter geometry outside the piece
    # that changed), and within the *same* patch, `POST_CUT_RESCAN_MARGIN_M` is itself the measured
    # distance beyond which one insertion's own effect is indistinguishable from noise.
    current_scan = round0_scan_by_patch
    worst_finished_m = 0.0
    worst_finished_z_m = None
    round_records = []                             # one entry per round, carried by a refusal
    for round_ in range(POST_CUT_ROUNDS + 1):
        insertions = {}                            # (ei, i) -> worst gap seen in that interval
        interval_bounds = {}                       # (ei, i) -> (z_lo_m, z_hi_m) for that interval
        worst_finished_m = 0.0
        worst_finished_z_m = None
        for ei, entry in enumerate(patch_entries):
            rows = entry['rows']
            i = 0
            for z_m in current_scan.get(ei, ()):
                while i < len(rows) - 2 and rows[i + 1][0] <= z_m:
                    i += 1
                z_a_m, z_b_m = rows[i][0], rows[i + 1][0]
                # **Measure first, decide about splitting second** (IP-FC-144, OQ-DES-CW24).
                # This guard used to skip before `_finished_wall_gap` was ever called, so the
                # *finished* wall was never measured across a short interval and
                # `worst_finished` could not include it -- the same blind spot `_refine` had,
                # one pass later and on the real cut rather than the smooth surface.
                divisible = (z_b_m - z_a_m) > 2 * MIN_INTERVAL_M
                gap_m = _finished_wall_gap(solid, z_m, t_m, finished_outer_at, planes,
                                           n_check)
                if gap_m is None:
                    continue
                if gap_m > worst_finished_m:
                    worst_finished_m = gap_m
                    # **Where, not only how much.** Measured 2026-10-28: a dose that drives this
                    # pass to 0.5999 mm against t = 0.600 -- the wall closed to 0.0001 mm -- left
                    # no record of the station it happened at, because the `note` below prints
                    # only the magnitude and the per-station note fires only for an interval too
                    # narrow to split. The z is what identifies the mechanism, and recovering it
                    # cost a 1.9 hour rebuild that is now unnecessary.
                    worst_finished_z_m = float(z_m)
                if exterior_split is not None and round_ == 0:
                    # **IP-WTM-26: the same measure, the same section, the two exteriors.**
                    # `_refine` converges the wall out to `outer_at` -- `body`'s un-notched OML,
                    # because no cut exists when the surface is fitted -- and this loop measures
                    # it out to `finished_outer_at`, the real exterior after the buttress cut.
                    # IP-WTM-44 measured pass 1 reaching 0.0073 mm on a `tail_shell` at `U` = 2.0
                    # while this pass stayed at 0.0481 mm on the wall it was handed, which says
                    # the residual lives in the difference between those two references rather
                    # than in the fit. This records both so that claim is measured instead of
                    # inferred, and it is the *same* `_finished_wall_gap` call with the exterior
                    # swapped, never a second contour built here -- rebuilding one is how four
                    # earlier attempts at this comparison each produced a plausible wrong number
                    # (section 6.1).
                    #
                    # Round 0 only, because that is the one round that scans every patch in full;
                    # later rounds see a window around their own insertions and would weight the
                    # record toward whatever was already thin.
                    oml_m = _finished_wall_gap(solid, z_m, t_m, outer_at, planes,
                                               n_check)
                    exterior_split.append((float(z_m), float(gap_m),
                                           None if oml_m is None else float(oml_m)))
                if gap_m > tau_m and not divisible:
                    note('    patch %d: finished wall %.4f mm over %.3f at z = %.4f mm, in an '
                         'interval at the %.3f mm subdivision floor; reported, not split'
                         % (ei, si.mm(gap_m), si.mm(tau_m), si.mm(z_m),
                            si.mm(2 * MIN_INTERVAL_M)))
                if gap_m > tau_m and divisible:
                    # **`slot`, not `key`.** `cavity()` already has a `key(z)` helper in this
                    # same scope (the station-position cache above), and reusing that name for
                    # this tuple silently shadowed it for the rest of the function's execution --
                    # found 2026-09-26 when `finished_outer_at` (which calls `key(z)`) started
                    # raising `TypeError: 'tuple' object is not callable` the first time this
                    # branch ever actually ran, since every earlier test of this loop had zero
                    # insertions and never reached this line.
                    slot = (ei, i)
                    insertions[slot] = max(insertions.get(slot, 0.0), gap_m)
                    interval_bounds[slot] = (z_a_m, z_b_m)
        if not insertions:
            break
        # **Where the flags sit, kept for the refusal to carry.** Built from the same dict the
        # loop already fills, so it measures nothing extra and cannot disagree with the count in
        # the message below.
        round_records.append({
            'round': round_ + 1,
            'worst_m': worst_finished_m,
            'worst_z_m': worst_finished_z_m,
            'intervals': tuple(
                (ei_, i_, interval_bounds[(ei_, i_)][0], interval_bounds[(ei_, i_)][1], gap)
                for (ei_, i_), gap in sorted(insertions.items())),
        })
        if round_ == POST_CUT_ROUNDS:
            raise Unconverged(
                'section 5\'s second pass wanted more stations after %d round(s) of re-cutting '
                'the finished wall, worst measured gap %.4f mm against %.3f at z = %s, in %d '
                'interval(s). The smooth surface passes its own criterion already -- this is the '
                'rib cut removing measurably more material than the smooth offset predicts, near '
                'a shallow-angle notch boundary, and more stations have not closed it.'
                % (POST_CUT_ROUNDS, si.mm(worst_finished_m), si.mm(tau_m),
                   'unrecorded' if worst_finished_z_m is None
                   else '%.4f' % si.mm(worst_finished_z_m),
                   len(insertions)),
                shape=solid, z_m=worst_finished_z_m, rounds=round_records)
        note('    post-cut refine: round %d, worst finished-wall gap %.4f mm over %.3f at '
             'z = %s mm, inserting %d station(s)'
             % (round_ + 1, si.mm(worst_finished_m), si.mm(tau_m),
                'unrecorded' if worst_finished_z_m is None
                else '%.4f' % si.mm(worst_finished_z_m),
                len(insertions)))
        by_patch = {}
        for (ei, i) in insertions:
            by_patch.setdefault(ei, []).append(i)
        next_scan = {}
        for ei, indices in sorted(by_patch.items()):
            entry = patch_entries[ei]
            rows = entry['rows']
            midpoints_m = [0.5 * (rows[i][0] + rows[i + 1][0]) for i in indices]
            new_zs_m = sorted(set([z_m for z_m, _pts in rows] + midpoints_m))
            if len(new_zs_m) > budget:
                # The worst gap and where it was is the diagnosis, and this message had neither.
                # Measured 2026-10-28: a 0.5999 mm gap against t = 0.600 is the wall closed to
                # 0.0001 mm, which no amount of budget fixes -- a reader needs the magnitude to
                # tell that from an ordinary tolerance miss, and the z to find the cause.
                raise Unconverged(
                    'section 5\'s second pass wanted more than %d stations in the patch z '
                    '%.4f..%.4f, driven by the finished wall rather than the smooth surface. '
                    'Worst finished-wall gap %.4f mm against %.3f at z = %s; a gap approaching '
                    't itself is material absent, not a tolerance miss, and more stations will '
                    'not close it.'
                    % (budget, si.mm(entry['p_lo_m']), si.mm(entry['p_hi_m']),
                       si.mm(worst_finished_m), si.mm(tau_m),
                       'unrecorded' if worst_finished_z_m is None
                       else '%.4f' % si.mm(worst_finished_z_m)),
                    shape=solid, z_m=worst_finished_z_m, rounds=round_records)
            new_rows = [(z_m, fit_at(z_m)) for z_m in new_zs_m]
            surf2 = _fit(new_rows)
            main2, extra2 = assemble_patch(surf2, new_rows, entry['is_lo_end'],
                                           entry['is_hi_end'])
            patch_entries[ei] = dict(entry, rows=new_rows, main=main2, extra=extra2)
            z0p_m, z1p_m = new_rows[0][0], new_rows[-1][0]
            window_zs_m = []
            for mz_m in midpoints_m:
                lo_w_m = max(z0p_m, mz_m - POST_CUT_RESCAN_MARGIN_M)
                hi_w_m = min(z1p_m, mz_m + POST_CUT_RESCAN_MARGIN_M)
                steps = _steps(hi_w_m - lo_w_m, POST_CUT_SCAN_STEP_M, 10)
                window_zs_m.extend(lo_w_m + (hi_w_m - lo_w_m) * m / float(steps)
                                   for m in range(steps + 1))
            next_scan[ei] = sorted(set(window_zs_m))
        current_scan = next_scan
        smooth = fuse_smooth(patch_entries)
        solid, rib_residue_m3 = cut_and_check(smooth)

    if report is not None:
        # **The shape as well as its measure, and deliberately.** IP-FC-115 compares two ways of
        # assembling the same set -- cut the ribs out of this and cut the result out of the
        # blank, or cut this out of the blank and fuse back the part the ribs occupy -- and the
        # comparison only means anything if both are assembled from the *identical* operands.
        # Handing the surface out here is what makes that one fit instead of two.
        #
        # **Production does pass a report, since 2026-09-11** -- `cowl_tree._CowlShell` wants
        # `partition_slip` out of `shell_solid` for IP-FC-117's soak, and this is the channel
        # that already existed for it. It was true until then that nothing in production
        # passed one, and the note is kept rather than deleted because what it was guarding
        # still holds: everything put in here is either already computed for the `note` below
        # or a length, so a report costs a build nothing measurable, and it must stay that
        # way. The shapes handed out are references, dropped when the caller's dict goes.
        report.update(smooth_volume_m3=si.volume_m3(smooth),
                      smooth_faces=len(smooth.Faces), smooth_shape=smooth)
    if report is not None:
        # `cavity_shape` is the cut cavity itself, a reference like `rib_tool` beside it: IP-FC-169
        # qualifies a rib-cut detector against a known-good cavity, and this is the only place a
        # successful build has one.
        report.update(rib_residue_m3=rib_residue_m3,
                      cavity_volume_m3=si.volume_m3(solid),
                      cavity_faces=len(solid.Faces), rib_tool=tool, cavity_shape=solid)

    # **`worst_wall` now reports the finished-wall criterion, not the smooth-surface one.**
    # The smooth surface passing its own criterion no longer means the finished wall does --
    # that gap is exactly what this section exists to close -- so the number worth reporting
    # (and worth a future soak comparing against) is the one actually gating convergence here:
    # `worst_finished` from the last, passing round of the loop above.
    stations = sum(len(entry['rows']) for entry in patch_entries)
    chosen = [z_m for entry in patch_entries for z_m, _pts in entry['rows']]
    worst_wall_m = worst_finished_m
    note('cavity closed: %d solids, valid=%s, %.4f mm3, worst finished wall error %.4f mm, '
         '%.0f s in all'
         % (len(solid.Solids), solid.isValid(), si.volume_m3(solid) * si.MM3_PER_M3,
            si.mm(worst_wall_m), time.time() - started))
    if report is not None:
        # **`station_positions`, not `stations`.** The count already has that name below, and an
        # earlier version of this function set `stations` to this same list first and then
        # overwrote it with the count a few lines later -- a real footgun, found 2026-09-24 when
        # a diagnostic script trying to read the positions got the count instead and crashed on
        # it. Given a distinct name here instead of fixed in place, since the count is what every
        # existing caller and report field actually means by `stations`.
        report.update(station_positions=chosen)
        report.update(patches=len(patches), stations=stations,
                      features=len(features_m), solids=len(solid.Solids),
                      valid=solid.isValid(), worst_wall_m=worst_wall_m,
                      fit_points=n_fit, check_points=n_check)
    return solid


#: How much of the blank a cut may fail to account for, as a fraction of the blank.
#:
#: **The check it feeds is an identity, not a tolerance on the answer.** Cutting a solid in two
#: partitions it: `notched - cavity` and `notched & cavity` must together be exactly `notched`.
#: A boolean that drops material breaks that, and nothing else in this construction notices --
#: measured 2026-09-04, a nose build produced a 415.5423 mm3 wall where every other run gave
#: 9713.4 mm3, and the section-6 acceptance test passed it `OK` because a wall that is mostly
#: *missing* still measures 0.600 mm wherever it happens to exist.
#:
#: The floor is what the kernel's own reproducibility costs: repeated cuts of one fixed pair of
#: operands agreed to 0.25 mm3 in 581652 mm3, four parts in ten million, so 1e-4 leaves three
#: orders of headroom over that and still catches a loss of a tenth of a percent.
#:
#: **What this check cannot resolve, measured 2026-09-05 under IP-FC-119.** Both sides of the
#: identity come from `Shape.Volume`, which is wrong by 0.16 to 0.24 % on these B-spline solids,
#: and *its error does not reliably cancel across a partition*. Splitting this wall with a plane
#: and adding the pieces back up leaves a slip of **1.604e-03** by `Shape.Volume` where the same
#: partition measured by tessellation slips only 4.4e-05 -- so 38 mm3 of that is the instrument,
#: not the boolean.
#:
#: The slips actually seen on the cavity cut are ~1e-6, three orders inside this tolerance, so
#: nothing is failing. But the resolution here is not the floor below -- it is whatever
#: `Shape.Volume` happens to do on the two operands, and 1.6e-3 has been measured. **Read this
#: check as a gross-failure detector** -- it caught a wall that came out at 415 mm3 instead of
#: 9713, which is 1.6e-2 and unmissable -- and if it ever fires marginally, suspect the
#: measurement before the boolean. A check with real resolution would take its volumes from
#: `solid_measure.converged_difference`, at a cost of minutes per build.
#:
#: **That suspicion was confirmed directly, 2026-09-21, not just theorised.** The tail at
#: `U` = 1.0 fired this check at 3.593e-04 (106.68 mm3 of a 296939.56 mm3 cell body) under the
#: corrected cell-level construction (OQ-DES-CW20) -- real enough to investigate, since it is
#: over the floor this constant used to hold. Two numerical-robustness interventions were tried
#: first and neither explains it: a fuzzy-boolean tolerance that cleanly fixed an unrelated,
#: genuine disconnection defect at `U` = 0.75 (`si.RIB_CUT_FUZZ_MM`) barely moved this slip when
#: applied to the rib cut (3.593e-04 -> 3.233e-04) and did not move it at all when applied to
#: the wall cut itself -- a real geometric defect would be expected to respond to exactly this
#: kind of intervention the way the `U` = 0.75 one did, and this did not. Measured independently
#: instead, per this constant's own prescription: `solid_measure.converged_volume` on `wall`,
#: `kept` and the cell body separately (2707448 triangles at 0.00025 mm for the wall, converged)
#: gives a slip of **1.614e-05** (4.79 mm3) -- 22x smaller than `Shape.Volume`'s reading of the
#: same partition, and itself inside the 1.6e-3 ceiling this constant's own docstring already
#: named. No independent measurement anywhere in this item shows real lost material; every one
#: shows the instrument. **The floor is raised accordingly, to sit above the measured ceiling
#: rather than below it**, so a real gross failure still fires while this specific, now-measured
#: noise level does not.
PARTITION_TOL = 2.0e-3


def _extend_across_cell(solid, normal, depth_m=2.0e-3, tol_m=CELL_ORIGIN_TOL_M):
    """`solid`, continued a short distance past its own exact flat cap(s) at the cell boundary
    plane(s) through the origin.

    **Why this exists.** Cutting `solid` out of another solid that carries that identical exact
    cap is the same degeneracy `_strip_seam`/`mirror_across_cell` already work around for a
    *fuse*, just surfacing in a *cut* instead: two solids meeting at exactly one shared planar
    face and nowhere else is a degenerate case for OCC's general boolean intersector, measured
    2026-09-21 to fail the same way here (`ValueError: Null shape`) when `shell_solid` first
    tried to cut the cell-local cavity straight out of the cell-local buttress-cut body -- both
    of them capped at the identical plane by construction (`_lid`/`_side_caps`, `half_mask`/
    `octant_mask`). Extruding the cap a short distance past the plane turns that cut into an
    ordinary "one solid pokes through a face of the other" boolean, which is not degenerate,
    because the cut's own boundary there no longer coincides with anything in the tool.

    **This cannot leak material the cut should not remove.** A cut only ever removes material the
    base solid already has; extending the *tool* past the base solid's own boundary adds nothing
    the base solid did not already lack there. `body`/`notched` have no material at all past their
    own cell-boundary plane (that is what bounds them to a cell in the first place), so the
    extension contributes nothing to a `.cut()` or `.common()` against them -- the result is
    exactly what a direct cut against the un-extended cavity would have been, had that cut been
    possible.

    **Built by sewing, not by fusing a prism onto the cap.** The first attempt did exactly that --
    `solid.fuse(cap.extrude(...))` -- and hit the identical `ValueError: Null shape`, because a
    prism extruded from `solid`'s own cap face necessarily shares that entire face with `solid`
    itself: fusing it back on is the same degenerate shared-face case this function exists to
    avoid, self-inflicted. Instead the cap is discarded, a far cap and a lateral wall are built
    from its own boundary wires (which is all `f.extrude` on a *wire* gives -- no coincident
    face), and the whole set is sewn: the same construction `mirror_across_cell` already uses,
    linear instead of mirrored.
    """
    n = App.Vector(normal)
    n.normalize()
    keep, caps = [], []
    for f in solid.Faces:
        if not isinstance(f.Surface, Part.Plane):
            keep.append(f)
            continue
        axis = f.Surface.Axis
        axis.normalize()
        # A unit axis dotted with a unit normal is dimensionless; a position dotted with
        # one is a distance. Two tests, two tolerances, as `cell_boundary_planes` separates
        # them for the same reason.
        if _parallel_to(axis, n) and abs(si.m(f.Surface.Position.dot(n))) < tol_m:
            caps.append(f)
        else:
            keep.append(f)
    if not caps:
        return solid
    if len(caps) > 1:
        # **A fuzzy-boolean cut can split one contiguous cap into several coplanar pieces.**
        # Measured 2026-09-21 at the tail's `U` = 0.5/0.75: `cavity()`'s rib cut, with
        # `si.RIB_CUT_FUZZ_MM` applied to resolve a real near-tangency defect (see that constant),
        # left the cell-boundary cap as two adjacent faces (1857.29 + 151.93 mm2) instead of the
        # one contiguous face (2009.22 mm2) a plain cut produces -- same combined area, same
        # plane, sharing an edge that is an artifact of the cut, not a real boundary. Extending
        # each piece separately would extrude a lateral wall along that shared edge twice, once
        # from each side, which is why the very first version of this fix produced a shell that
        # sewed but did not solidify validly. Coplanar faces fuse and merge cleanly -- unlike the
        # near-tangent 3-D fuses this module avoids elsewhere -- so the fix is to merge them back
        # into as few faces as the true boundary actually has, before extending any of them.
        merged = caps[0]
        for f in caps[1:]:
            merged = merged.fuse(f)
        caps = merged.removeSplitter().Faces
    extra = []
    depth_mm = si.mm(depth_m)
    for f in caps:
        far = f.copy()
        far.translate(n * -depth_mm)
        extra.append(far)
        for w in f.Wires:
            extra.append(w.extrude(n * -depth_mm))
    sewn = Part.makeCompound(keep + extra)
    sewn.sewShape()
    shells = [s for s in sewn.Shells if s.isClosed()]
    if not shells:
        raise Unconverged(
            'extending the cell result past its own boundary plane %s did not close into any '
            'shell at all' % normal, shape=sewn)
    if len(shells) != 1:
        raise Unconverged(
            'extending the cell result past its own boundary plane %s produced %d disconnected '
            'shells, not one -- `solid` was already more than one piece, which is refused '
            'upstream, or this extension broke a connection that was there before it.'
            % (normal, len(shells)), shape=sewn)
    solid = Part.Solid(shells[0])
    if not solid.isValid():
        raise Unconverged(
            'extending the cell result past its own boundary plane %s produced a closed shell '
            'that did not solidify validly' % normal, shape=solid)
    return solid


def _strip_seam(solid, normal, tol_m=CELL_ORIGIN_TOL_M):
    """`solid`'s own faces, minus every exact flat cap lying in the mirror plane through the
    origin -- the open shell a mirror should be sewn onto rather than fused against
    (`mirror_across_cell`).

    **Sewn, not fused, and that is the fix for the seam OQ-DES-CW20 kept finding.** A plain
    `fuse` of two solids that meet only at one shared face routinely returned `ValueError: Null
    shape` here even though the shared face is exact by construction (measured 2026-09-20: one
    planar face at 0.000000000 mm from the origin, area 2009.22 mm2, both operands individually
    valid) -- the boolean kernel's general-purpose intersection machinery is simply not the
    robust path for a case this degenerate, two solids abutting over their *entire* shared
    boundary with zero overlap. Removing that face from each side first and sewing the two open
    shells along their now-open edge is the operation this case actually is: not an
    intersection to compute, but two boundaries that are already identical to be zipped
    together.

    **Every** matching face is removed, not exactly one. The tail's half ever has one cap per
    plane, but the nose's octant, three mirrors in, can carry two: mirroring doubles a plane's
    own cap along with everything else, so by the third step (`x = 0`) there is the octant's
    original cap and a second one produced by mirroring it across `y = 0` in the second step,
    both in the same plane and both due to cancel.
    """
    keep = []
    removed = 0
    for f in solid.Faces:
        if not isinstance(f.Surface, Part.Plane):
            keep.append(f)
            continue
        axis = f.Surface.Axis
        axis.normalize()
        if _parallel_to(axis, normal) \
                and abs(si.m(f.Surface.Position.dot(normal))) < tol_m:
            removed += 1
        else:
            keep.append(f)
    if removed < 1:
        raise PreconditionFailed(
            'expected at least one flat cap face in the mirror plane %s, found none -- the '
            'cell cavity was not closed the way section 4.5 requires' % normal)
    return keep


def mirror_across_cell(cell_result, normal):
    """`cell_result` carried one mirror step further: its cell-boundary cap removed, the open
    shell mirrored, and the two sewn together along their now-identical shared edge.

    **This is the one mirror section 4.5 allows, and it runs on the finished cell wall, not on
    the cavity.** An earlier version of this function ran on the cavity instead -- mirroring the
    interior void out to the whole part and only then cutting it out of the separately-mirrored
    outer solid (`notched.cut(...)` in `shell_solid`) -- which is exactly the "boolean between
    two already-full shapes that were each independently mirrored into existence" section 4.5
    forbids, just one level removed from the two attempts it already names: `notched` there is
    `tip`, mirrored by `cowl_tree`'s own `_mirror_union`, and cutting it against a second,
    independently-mirrored full solid is no safer than fusing two of them would have been.
    Measured on the tail at `U` = 1.0, 2026-09-20/21: that version's partition slip was
    2.622e-04, over `PARTITION_TOL`, coinciding with a rib-cut retry -- initially read as
    `Shape.Volume` measurement noise (IP-FC-119's own error on this geometry is ten times
    larger), which is the wrong lesson to have drawn from a build that was never running the
    order the resolution describes. `shell_solid` now cuts the cavity out of the cell's own
    buttress-cut body *before* calling this function at all, so the only thing ever mirrored
    into a full-part shape is the one, already-finished wall -- this function is generic in
    what it mirrors and does not care which.

    See `_strip_seam` for why this sews rather than fuses the capped solid against its mirror.

    **`cell_result` is expected to be one solid, and mirroring it into more than one is refused,
    not accommodated.** An earlier version of this function treated a multi-shell sew result as
    legitimate -- built one `Part.Solid` per closed shell and returned a `Part.Compound` when
    there was more than one, on the reasoning that the tail's own rib slots can split a cell's
    cavity into several disconnected pieces. **That reasoning was wrong, corrected 2026-09-21:
    there is no scale or condition under which a disconnected wall is legitimate geometry** -- a
    rib is what bridges a buttress slot (`cavity`'s own rib-residue check), so a cavity or wall
    that comes apart into pieces means a rib failed to bridge somewhere, not that the part
    legitimately has a second piece. `cavity()` now refuses a multi-solid cavity outright, so by
    the time this function runs, `cell_result` should already be single. If mirroring it still
    produces more than one shell here, that is new evidence of a defect at the seam itself, not a
    second-order case to solidify and pass along -- refusing is what makes it visible instead of
    printing a part that is missing a piece.
    """
    n = App.Vector(normal)
    n.normalize()
    faces = _strip_seam(cell_result, n)
    mirrored = [f.mirror(App.Vector(0, 0, 0), n) for f in faces]
    sewn = Part.makeCompound(faces + mirrored)
    sewn.sewShape()
    shells = [s for s in sewn.Shells if s.isClosed()]
    if not shells:
        raise Unconverged(
            'mirroring the cell result about %s produced no closed shell at all, from %d '
            'faces -- the two open halves did not sew together anywhere.' % (normal, len(faces)),
            shape=sewn)
    if len(shells) != 1:
        raise Unconverged(
            'mirroring the cell result about %s produced %d disconnected shells, not one. A '
            'mirrored part is never legitimately more than one piece -- this is new evidence of '
            'a defect at the seam itself, not a shape to solidify piece by piece and pass '
            'along.' % (normal, len(shells)), shape=sewn)
    solid = Part.Solid(shells[0])
    if not solid.isValid():
        raise Unconverged(
            'mirroring the cell result about %s produced a closed shell that did not solidify '
            'validly. The two open shells should meet exactly along their shared edge -- the '
            'same curve, mirrored onto itself -- so a failure here means that edge is not as '
            'exact as section 4.5 assumes.' % normal, shape=solid)
    return solid


def shell_solid(notched, body, notches, t_m, overhang_rad, mirrors, tau_m=TAU_M,
                 report=None, exterior_split=None, stages=None,
                 erosion=ErosionSource.SMOOTHED_OFFSET):
    """The wall: `notched` with its cavity removed, mirrored out to the whole part.

    Bounded by the exterior, the interior, and an annulus at each open end -- which is what
    cutting the closed cavity out of the closed blank leaves, without the annuli having to be
    constructed.

    **`notched` is the cell's own buttress-cut body -- `cut`/`OctantCut` in `cowl_tree`, the
    same object the outer print solid mirrors into `tip` -- never the full part.** The cavity
    is cut out of it *before* any mirroring happens, entirely within the symmetry cell, and only
    the one resulting wall is ever carried out to the whole part. **Correction, 2026-09-21: an
    earlier version of this function did the opposite, and it was wrong in exactly the way
    section 4.5 warns against.** It mirrored the *cavity* out to the whole part first
    (`mirror_cavity`, now `mirror_across_cell`), then cut that full mirrored cavity out of
    `tip` -- the outer solid, itself already mirrored by `cowl_tree`'s own, separate
    `_mirror_union` step. That final cut was a boolean between two shapes that had each been
    independently carried out to the whole part by their own mirror step, which is precisely the
    "boolean between two already-full shapes that were each independently mirrored into
    existence" the resolution names and rejects -- it was simply one level removed from the two
    attempts already documented there, not a third way around the same problem. Measured on the
    tail at `U` = 1.0 under that wrong order: partition slip 2.622e-04, over `PARTITION_TOL`,
    coinciding with a rib-cut retry -- at the time read as plausible `Shape.Volume` measurement
    noise (IP-FC-119 measured an error on this geometry ten times larger), which was the wrong
    conclusion to draw from a build that was never running the order this resolution describes.
    The fix moves the cut earlier, not just the mirror later: `body.cut`/`body.common` never
    happen here at all, `notches` is subtracted from `body` inside `cavity` alone, and the one
    cut this function performs -- `notched.cut(inside)`, cell-sized -- happens before `mirrors`
    is ever consulted.

    **The cut is verified against the partition identity before it is mirrored.** This boolean
    is between two NURBS solids `t` apart, which is the hardest thing asked of the kernel here,
    and it is not reliable: the same code has produced a correct 23745.581 mm3 tail wall from
    one converged surface and a 21995 mm3 one in five pieces from another, both surfaces
    measured inside `TAU_M` at every station and between them. Checking it at cell size, before
    mirroring, is strictly better than checking the old full-part cut ever was: a defect here is
    caught while `wall`/`kept` are still half or an octant, cheaper to compute and with nothing
    from the mirror step yet able to hide or compound it.

    **`mirrors` is the same ordered list of normals that assembled `notched` from its own cell**
    (one for the tail's half, three for the nose's octant -- `cowl_tree.pieces`), applied here to
    the *finished wall* in that identical order, the same way `_mirror_union` already carries
    `cut` out to `tip`. Each of the wall's flat cell-boundary faces is exact, so its mirror image
    is that same face, not a near-duplicate of it -- but even so, a plain `fuse` of the capped
    wall against its own mirror was measured to fail (`ValueError: Null shape`) on exactly this
    exact-face case when tried against the cavity, and there is no reason to expect the wall's
    own copy of that same face to fare differently: `mirror_across_cell` sews the two open
    shells instead, which is what `_strip_seam` records the reasoning for.

    **The cut against `notched` is not a plain `.cut(inside)` either, for the identical reason.**
    `inside` carries the same exact cell-boundary cap `notched` does, so cutting one straight out
    of the other is the same degenerate shared-face case as the mirror step above, just as a
    `cut` instead of a `fuse` -- measured 2026-09-21 to fail the same way (`ValueError: Null
    shape`). `_extend_across_cell` continues `inside` a short distance past that cap first, which
    cannot change the result (`notched` has no material past its own cell boundary to begin with)
    but does stop the two operands from sharing an exact face at all.

    `erosion` is handed to `cavity` and chooses how each station is eroded (`ErosionSource`).
    """
    # Nothing about measurement is passed down: the seam is a module-level one that `cavity` reads
    # for itself, so this function neither forwards nor mentions it (OQ-DES-CW34, revised
    # 2026-10-28). What a measurement installs, and how, is `wall_measure.probe`.
    # A record of its own when the caller passes none: the ring test below needs `cavity`'s
    # station positions, and `cavity` hands them out only through its report.
    rec = report if report is not None else {}
    inside = cavity(body, notched, notches, t_m, overhang_rad, tau_m=tau_m,
                     report=rec, exterior_split=exterior_split, erosion=erosion)
    # **`stages`, opt-in, off by default (IP-WTM-38).** IP-WTM-37 established that the rib cut
    # inside `cavity` only trims -- identical control nets -- so no boundary-value error can enter
    # there. The three booleans *after* it were never covered, and they cannot be checked from a
    # finished wall: `congruent_identity` compares mirrored copies against each other, so a refit
    # applied before the mirror leaves every copy equally refit and congruent, and passes. Each
    # stage's shape is recorded here instead, which is what lets the surface be compared against
    # the one the previous stage handed over. A reference a step, no copying; nothing when `None`.
    if stages is not None:
        stages.append(('cavity', inside))
    for plane in cell_boundary_planes(body):
        inside = _extend_across_cell(inside, plane)
        if stages is not None:
            stages.append(('extend_across_cell', inside))
    wall = notched.cut(inside)
    if stages is not None:
        stages.append(('notched_cut', wall))
    if len(wall.Solids) != 1:
        raise Unconverged(
            'the cell wall came out as %d disconnected solids, not one, even though its cavity '
            'did not. There is no scale or condition under which a disconnected wall is '
            'legitimate: refused here rather than mirrored piece by piece into a part that is '
            'missing a piece.' % len(wall.Solids), shape=wall)
    kept = notched.common(inside)
    wall_m3, kept_m3 = si.volume_m3(wall), si.volume_m3(kept)
    notched_m3 = si.volume_m3(notched)
    total_m3 = wall_m3 + kept_m3
    slip = abs(total_m3 - notched_m3) / notched_m3
    if report is not None:
        report.update(cell_wall_volume_m3=wall_m3, partition_slip=slip)
    note('cell wall: %.4f mm3 in %d solid(s); the cut and the common account for %.6f%% of the '
         'cell\'s own buttress-cut body'
         % (wall_m3 * si.MM3_PER_M3, len(wall.Solids), 100.0 * (1.0 - slip)))
    if slip > PARTITION_TOL:
        raise Unconverged(
            'the cell wall and the material it was cut from do not add up to the cell\'s own '
            'buttress-cut body: %.4f + %.4f = %.4f against %.4f, off by %.4f mm3 (%.4f%%). '
            'Cutting a solid in two partitions it, so this boolean lost material, and the wall '
            'it returned is not the cell. Section 6 would not catch it -- a wall that is mostly '
            'missing still measures %.3f mm thick wherever it survives.'
            % (wall_m3 * si.MM3_PER_M3, kept_m3 * si.MM3_PER_M3,
               total_m3 * si.MM3_PER_M3, notched_m3 * si.MM3_PER_M3,
               abs(total_m3 - notched_m3) * si.MM3_PER_M3, slip * 100.0,
               si.mm(t_m)), shape=wall)

    for normal in mirrors:
        wall = mirror_across_cell(wall, normal)
        if stages is not None:
            stages.append(('mirror_across_cell', wall))
    if report is not None:
        report.update(wall_volume_m3=si.volume_m3(wall),
                      wall_solids=len(wall.Solids))
    note('wall: %.4f mm3 in %d solid(s) after %d mirror step(s)'
         % (si.volume_m3(wall) * si.MM3_PER_M3, len(wall.Solids), len(mirrors)))

    # **The section ring, on the finished wall at the stations `cavity` fitted and checked**
    # (IP-FC-152, cowl.md OQ-DES-CW26 alternative 2). A hole in the wall was once caught only by
    # section 5's gap reaching `t`, under a message about station budgets; a break narrower than
    # that would pass. One closed loop pair or not is a topological fact with no threshold. Run on
    # the mirrored wall because a ring is a property of the whole section, not of the cell.
    at = time.time()
    zs_m = rec.get('station_positions', [])
    breaks = broken_ring_stations(wall, zs_m)
    if report is not None:
        report.update(ring_stations=len(zs_m), ring_breaks=breaks)
    note('section ring: %d of %d stations broken, %.0f s%s'
         % (len(breaks), len(zs_m), time.time() - at,
            ''.join('; z = %.4f mm: %s face(s), wires %s' % (si.mm(z_m), f, w)
                    for z_m, f, w in breaks)))
    refuse_broken_ring(wall, zs_m, breaks)
    return wall
