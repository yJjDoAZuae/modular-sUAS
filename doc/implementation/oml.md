# OML — Implementation Plan

**Scope:** Building the OML module designed in [oml.md](../design/oml.md): the definition file
and its reader and writer, the import from and export to OpenVSP's `.vsp3`, the exact cross-sections
and the loft between them, the FreeCAD solid, the equivalence check, the rendered views, and the
replacement of `oml_blank`'s STEP import in the cowl construction. OQ-DES-OML1 to OQ-DES-OML12 are
resolved, OQ-DES-OML2 (the loft's layout, its alternative 6), OQ-DES-OML11 (the quintic blend of
the controls' components across a corner) and OQ-DES-OML15 (today's types only, shares by averaged
length) on 2026-12-05. Planning found three
questions the design had not answered, filed as OQ-DES-OML14 (how a spiral corner's transitions
carry the lengthwise field exactly), OQ-DES-OML15 (which pieces correspond between unlike
cross-sections, and their parameter shares) and OQ-DES-OML16 (how an import recognizes stations
the export added). OQ-DES-OML15 is resolved, and OQ-DES-OML14 on 2026-12-06: each transition is a
Pythagorean-hodograph quintic, reweighted at the corner's inner joints. That replaced the cubic
OQ-DES-OML13 had decided, so OQ-DES-OML13 was reopened the same day for the quintic's shape rule
and resolved again on the same rule, the least peak dκ/ds, with the arcs and transitions split
into cubics for OpenVSP; the spread's parameter across a spiral corner was filed as OQ-DES-OML17.
OQ-DES-OML16 was resolved the same day: the export marks the stations it adds with an OpenVSP
attribute, and the import drops them. OQ-DES-OML17 was resolved 2026-12-07: ψ is linear in each of
a spiral corner's pieces, with its rate matched at the inner joints. It adds no item, since spans
touching a spiral section stayed refused until the section's pieces were decided. OQ-DES-OML18
decided them the same day: each corner is cut at the other station's corner's joints, at the
same fraction of its own length. IP-OML-20 lofts spiral sections on that rule. Building the loft
(IP-OML-11) found two more questions, filed 2026-12-07: OQ-DES-OML19, which direction a point
station's controls are measured from, which blocks the end caps (IP-OML-21) and so the closed solid
(IP-OML-12) and everything after it; and OQ-DES-OML20, what the loft does with a slew or an unset
control, which blocks nothing, since neither occurs today and both are refused. Re-posing
OQ-DES-OML19 the same day, to cover what each direction does at the point itself, found that
today's tail caps fold over themselves in every corner when lofted as written, whatever the
direction; how a flat end cap is built is OQ-DES-OML21. OQ-DES-OML19 was resolved the same day on
its fourth alternative, added when re-posed: a point's derivatives are a differential ellipse made
from its own side controls. IP-OML-21 now builds that for every span from a point but a flat cap,
and IP-OML-23 builds the flat caps. OQ-DES-OML21 was resolved the same day: a flat end is a
planar face closing the first or last station, with no point station, and in FreeCAD so is an end
OpenVSP leaves open. How a definition records whether OpenVSP leaves an end open or caps it, and
what becomes of today's flat point stations, is OQ-DES-OML22, which blocks IP-OML-24 and so
IP-OML-23. OQ-DES-OML22 was widened the same day to every end cap OpenVSP offers, and how
FreeCAD builds the round, edge and sharp caps exactly is OQ-DES-OML23, which blocks IP-OML-25.

**Design authority:** [oml.md](../design/oml.md), [oml_loft.md](../algorithms/oml_loft.md),
[general.md](../guidelines/general.md) (units, test tiers)

**Last updated:** 2026-12-07

**Status 2026-12-07: 13 items done, 3 `todo`, 9 blocked.**

---

## Work Items

| ID | Status | Title | Depends on | Design refs |
| --- | --- | --- | --- | --- |
| IP-OML-1 | done | Write the definition file's schema, `doc/schemas/oml_definition.md`, with the `/schema` skill: one table per station with its cross-section and loft controls as nested tables, the mirror planes, the per-corner spread rule, every key unit-suffixed in SI | — | [oml.md §2.3](../design/oml.md#23-the-definition-file), [oml.md §2.1](../design/oml.md#21-what-it-holds) |
| IP-OML-2 | done | Add `src/Fuselage/tools/oml/definition.py`: the definition as frozen dataclasses with enums for section type, continuity and corner rule, and a `tomllib` reader that checks every constraint of §2.3 and refuses a type outside §3.1's table, naming the file, station and field. Tests `test_oml_definition_file_invalid_value_named`, `test_oml_unsupported_types_refused` | IP-OML-1 | [oml.md §2.3](../design/oml.md#23-the-definition-file), [oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean) |
| IP-OML-3 | done | Write a definition back to TOML in the layout a designer writes by hand. Test `test_oml_definition_file_round_trips` | IP-OML-2 | [oml.md §2.3](../design/oml.md#23-the-definition-file) |
| IP-OML-4 | done | Export a definition's own stations to a `.vsp3` through OpenVSP's API, with ties cleared side by side and positions set in order, then reopen it and compare every value with the definition. **Done 2026-12-02** in `oml/vsp_io.py` for the point, circle, ellipse and rounded rectangle; the edit curve's export comes with IP-OML-8. Today's nose written as a definition and exported is the committed model's surface to 1e-9 m, and a section offset OpenVSP clamps is refused on readback | IP-OML-2 | [oml.md §5](../design/oml.md#5-export-to-openvsp--5), [oml.md §2.4](../design/oml.md#24-how-openvsp-evaluates-the-definition) |
| IP-OML-5 | done | Import a `.vsp3` through OpenVSP's API to a definition, given its mirror planes: read flags as well as values, refuse unsupported types, refuse a plane OpenVSP's surface is not symmetric about, default every corner rule to quintic, write a fresh definition file. **Done 2026-12-02** in `oml/vsp_io.py`, run as `python -m oml.vsp_io`; the mirror-plane check projects each sample's image by OpenVSP's local search from its expected parameters, since the full search costs 0.1 s a point. Its tolerance, `SYMMETRY_TOL_M` = 1e-5 m, is ten times today's measured asymmetry and is to be revisited when §6's tolerances are set. Tests `test_oml_import_definition_round_trips` (no added stations), `test_oml_import_unsupported_type_refused`, `test_oml_import_asymmetric_plane_refused`, `test_oml_corner_rule_defaults_on_import` | IP-OML-3, IP-OML-4 | [oml.md §4](../design/oml.md#4-import-from-openvsp--4), [oml.md §2.4](../design/oml.md#24-how-openvsp-evaluates-the-definition) |
| IP-OML-6 | done | Import today's `cad/modular_sUAS_nose_tail.vsp3` to `oml/nose.toml` and `oml/tail.toml`, with the nose's three mirror planes and the tail's one. **Done 2026-12-02**: planes `y0`, `z0` and `diagonal` on the nose, `y0` on the tail; `test_oml_committed_definitions_are_today_model` pins them to a fresh import | IP-OML-5 | [oml.md §2.3](../design/oml.md#23-the-definition-file), [oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored) |
| IP-OML-7 | done | Build the exact cross-sections in SI as segment sequences (point; circle as a rounded rectangle with zero-length sides; rounded rectangle with per-corner radii, skew and keystone), lines and rational quadratic arcs with their true normals, and the mirror-plane squareness condition. Tests for corner curvature 1/R and zero on the sides, and squareness. **Done 2026-12-02** in `oml/sections.py`. Skew and keystone follow OpenVSP 3.50.5's `CreateRoundedRectangle`, confirmed against OpenVSP's surface: on a skewed, keystoned section with four radii its sides lie on these to 2e-17 m and its cubic corners within 5.4e-7 m. An arc reaching past a side's midpoint is refused (OQ-DES-OML15) | IP-OML-2 | [oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean), [oml_loft.md §3.1](../algorithms/oml_loft.md#31-a-circular-arc-as-a-rational-quadratic), [oml_loft.md §5.1](../algorithms/oml_loft.md#51-meeting-a-mirror-plane-square) |
| IP-OML-8 | done | Build the ellipse and the three `EDIT_CURVE` modes, with OpenVSP's PCHIP slope rule read from its source. Test `test_oml_edit_curve_matches_openvsp`. **Done 2026-12-02** in `oml/sections.py`, with their export and import in `oml/vsp_io.py`. OpenVSP's `PCHIP` is Code-Eli's `set_chip`: central-difference slopes, not monotone. Against OpenVSP's surface the linear mode agrees to rounding, PCHIP and cubic Bezier to 3e-9 m and 8e-8 m, inside its re-approximation tolerance of 1.2e-7 m, and the ellipse within the cubic quarter's 2.7e-4 of the semi-axis | IP-OML-7 | [oml.md §3.1](../design/oml.md#31-cross-sections-are-built-from-what-they-mean) |
| IP-OML-19 | done | Remove the per-corner spread rule, which OQ-DES-OML11's decision dropped: the `corner_rule` field from `doc/schemas/oml_definition.md` (with the `/schema` skill), `CornerRule` and its parsing from `oml/definition.py`, its writing from the TOML writer, its default from the import in `oml/vsp_io.py` and its use in `oml/sections.py`; a definition file that writes it is refused, naming the file, station and field. Tests `test_oml_corner_rule_field_refused`; remove `test_oml_corner_rule_selected_per_corner` and `test_oml_corner_rule_defaults_on_import`. **Done 2026-12-07**: `CornerRule` is gone and `corner_spread(psi)` is the quintic alone; the reader refuses `section.corner_rule` by name before any other key, even when it names the quintic | IP-OML-2, IP-OML-3, IP-OML-5 | [oml.md §2.3](../design/oml.md#23-the-definition-file), [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) |
| IP-OML-9 | done | Compute the spiral transition: the Pythagorean-hodograph quintic of least peak dκ/ds at each $L_t/R$ under monotone curvature, its table, the arc-less case, T(Θ), and the R_min and T_max refusals. Tests `test_oml_spiral_corner_curvature_profile`, `test_oml_spiral_transition_gentlest_for_length`, `test_oml_spiral_transition_normal_rational`, `test_oml_spiral_corner_transition_length_constant`, `test_oml_spiral_corner_without_arc`, `test_oml_spiral_corner_setback_matches_formula`, `test_oml_spiral_corner_over_setback_refused`, `test_oml_spiral_corner_under_min_radius_refused`. **Done 2026-12-07** in `oml/spiral.py` (the transition, cached per $L_t/R$; the arc-less transition; T(Θ)) and `oml/sections.py` (`PHQuintic`, `spiral_rounded_rectangle`), the search moved from `oml_station_study/spiral_transition.py`; it reproduces the study's peaks 1.0022, 1.0479 and 1.1633 at $L_t/R$ = 0.25, 1.132 and 2 and T(90°) = 1.608 R. The reader refuses R below R_min, T above T_max and a setback past a side's midpoint, naming the corner | IP-OML-7 | [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-10 | done | Add the spiral section to the definition and export it as a cubic `EDIT_CURVE` with its arcs and transitions split into cubics, symmetry flags off. Test `test_oml_spiral_corner_export_error_stated`. **Done 2026-12-07** in `oml/vsp_io.py` (`spiral_edit_curve`, `for_openvsp`), the definition already reading the type: each half side is one exact cubic, each transition two Hermite cubics, each arc the standard cubic arc, four per 90°. Measured at $L_t$ = 1.132 R the transitions' cubics are within 2.81 × 10⁻⁴ R and 0.80 % of 1/R, which oml.md had stated as 2.8 × 10⁻⁴ R and 0.8 %, rounded down; it now states 2.82 × 10⁻⁴ R and 0.81 %. `test_oml_export_type_without_export_refused` became `test_oml_export_spiral_as_cubic_edit_curve` | IP-OML-9, IP-OML-4 | [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-11 | done | Build the decided loft in SI, span by span, as exact rational Bézier patches, one per piece, for the pieces inside the symmetry cell: the stations' matched pieces, each piece's share of $v$ in proportion to its two stations' lengths averaged, a span touching an ellipse, an `EDIT_CURVE` or a spiral section refused, a circle cut into arcs in its neighbor's proportions and both circles of a span in one layout; each corner in its own form and each half side composed with the monotone polynomial that makes its station's speed continuous at its joints (the cubic up to a slope of 3, a higher degree on a straight half side, refused on a circle's half side); the derivative field round each station, its components blended across every corner by the quintic smoothstep in the corner's own parameter; each patch over the product of its two stations' weights, cut exactly where a mirror plane crosses a corner; two circles in one span whose sides' controls differ refused. Move what it needs from `oml_station_study` (`corner_fixed.py` among it) into `tools/oml/`. Tests `test_oml_loft_circle_arcs_in_neighbor_proportions`, `test_oml_loft_circles_share_one_layout`, `test_oml_loft_corners_keep_own_form`, `test_oml_loft_steep_half_side_degree`, `test_oml_loft_backward_arc_refused`, `test_oml_loft_two_differing_circles_refused`, `test_oml_loft_undecided_type_refused`, `test_oml_loft_shares_by_averaged_length`, `test_oml_loft_patch_degree_within_limit`, `test_oml_corner_controls_quintic`, `test_oml_loft_keeps_shared_symmetry`. **Done 2026-12-07** in `oml/loft.py`, moved from `oml_station_study/corner_fixed.py` and `measure_joining.py`, with `test_oml_loft_patches_are_the_defining_formula` added: every patch of today's four spans between sections equals the span's definition, evaluated independently, within 10⁻¹⁶ m, at degrees 3 to 12 round the body. Narrower than the design in two places, each refused by name: spans with a point station (IP-OML-21), and one circle whose sides' controls differ, which item 7 allows (IP-OML-22). A slew or an unset angle or curvature is refused too, pending OQ-DES-OML20. The slope above 3 on a circle's half side cannot arise under item 2's layout (slopes stay within 0.82 to 1.41), so its test exercises the refusal directly | IP-OML-7, IP-OML-19 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps), [oml.md §3.7](../design/oml.md#37-the-mathematics-of-the-loft), [oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints), [oml_loft.md §4](../algorithms/oml_loft.md#4-compatible-cross-sections) |
| IP-OML-20 | done | Loft spans with a spiral-transition rounded rectangle at either end, lifting IP-OML-11's refusal of them: cut the section into half sides, transitions and arcs; cut each corner at the other station's corner's joints, at the same fraction of its own length; reparameterize the forward station's pieces so the speed ratios agree at every joint and cut, the factors fixed from the corner's middle piece outward; carry the corner spread's parameter ψ linear in each piece, its rate matched at the inner joints. Tests `test_oml_loft_spiral_corner_cut_at_length_fractions`, `test_oml_loft_spiral_inner_joint_reweighted`, `test_oml_spiral_corner_spread_rate_matched`. **Done 2026-12-07** in `oml/loft.py`, the loft generalized from twelve whole segments to pieces that may cut a corner's segments; spans with no spiral corner lay out exactly as before. Spiral spans beside a rounded rectangle, a circle and another spiral equal their defining formula within 10⁻¹⁶ m, at degrees up to 18, the forward station's factors within 1.05 of 1. A joint's edge is measured to evaluation precision, about 10⁻⁶°, as OQ-DES-OML14's study found | IP-OML-10, IP-OML-11 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) items 8 and 9, [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-21 | todo | Loft spans from a point station, other than one lying in its neighbor's plane, lifting IP-OML-11's refusal of them: the point's pieces all at the point, its derivatives the differential ellipse of its own side controls, on a unit circle laid out and parameterized as a circle station in the same span would be, the parts along the axis blended by $p_y^2$ and $p_z^2$; a point station lying in its neighbor's plane (both stations' controls toward each other at ±90° with zero curvature) still refused, naming OQ-DES-OML22, since lofted it folds. Move what it needs from `oml_station_study/point_tip.py` into `oml/loft.py`. Tests `test_oml_loft_point_patches_are_the_defining_formula`, `test_oml_loft_blunt_tip_one_curvature` | IP-OML-11 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) items 1 and 10, [oml.md §3.8](../design/oml.md#38-why-the-loft-is-laid-out-this-way-what-was-measured) |
| IP-OML-24 | blocked (OQ-DES-OML22) | Write, read, import and export an end's OpenVSP closure (open, or flat, point, edge, sharp or round with its length, offset, strength and sweep flag) as OQ-DES-OML22 decides, in `oml/definition.py` and `oml/vsp_io.py`, and rewrite today's `oml/nose.toml` and `oml/tail.toml` if it decides they change; update the schema and `test_oml_committed_definitions_are_today_model` with them | IP-OML-5 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 11, [OQ-DES-OML22](../design/oml.md#open-questions), [oml_definition.md](../schemas/oml_definition.md) |
| IP-OML-23 | blocked (IP-OML-24) | Close every first or last station that is not a point with a planar face in its own plane, whether OpenVSP leaves that end open or caps it, bounded by its section's exact edges and cut to the symmetry cell (oml.md §3.3 item 11). Test `test_oml_solid_flat_cap_planar` | IP-OML-24 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 11 |
| IP-OML-25 | blocked (OQ-DES-OML23, IP-OML-24) | Build OpenVSP's edge, sharp and round end caps on a first or last station exactly, as OQ-DES-OML23 decides, joined to the body along the end section, and measure each against OpenVSP's own cap. Test `test_oml_solid_end_caps_exact` | IP-OML-24 | [oml.md §3.8](../design/oml.md#38-why-the-loft-is-laid-out-this-way-what-was-measured) (OpenVSP's end caps), [OQ-DES-OML23](../design/oml.md#open-questions) |
| IP-OML-22 | todo | Loft a circle whose sides' controls differ beside a station that is not a circle (oml.md §3.3 item 7): the controls spread across each quarter in the quarter's own parameter, every piece of the quarter over that denominator, patch degree up to 24, derived and not yet built; two such circles in one span stay refused. Test `test_oml_loft_differing_circle_spread_within_limit` | IP-OML-11 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) item 7 |
| IP-OML-12 | blocked (IP-OML-21, IP-OML-23) | Add `src/Fuselage/freecad/oml_solid.py`: the control net to `Part.BSplineSurface` patches in mm, one symmetry cell, mirrored, closed to a solid. Bridge tests `test_oml_solid_valid_at_each_U`, `test_oml_solid_mirror_symmetric`, `test_oml_section_square_at_mirror_planes`, `test_oml_rounded_rectangle_corner_exact`, `test_oml_no_curvature_overshoot`, `test_oml_loft_no_edge_at_joints`, `test_oml_loft_station_continuous_across_spans`, `test_oml_point_span_solid_closes` | IP-OML-11, IP-OML-21, IP-OML-23 | [oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored), [oml.md §3.4](../design/oml.md#34-requirements-on-the-solid) |
| IP-OML-13 | todo | Add the export's generated stations: the spans that need them, mid-span placement, the count from each span's constant and the tolerance, derivatives set from the loft's exact derivatives at the side midpoints | IP-OML-4, IP-OML-11 | [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-14 | blocked (IP-OML-12) | Add the equivalence check: two-way distance at and between stations, volume and wetted area against `CompGeom`, written as a `.json` report, with no verdict until the tolerances are set | IP-OML-12, IP-OML-4 | [oml.md §6](../design/oml.md#6-equivalence-check--6) |
| IP-OML-15 | blocked (IP-OML-13) | Mark each generated station's cross-section with the `oml_generated` attribute on export, drop marked cross-sections on import, and extend the round-trip test to an export that has them. Test `test_oml_import_drops_generated_stations` | IP-OML-5, IP-OML-13 | [oml.md §4](../design/oml.md#4-import-from-openvsp--4), [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-16 | blocked (IP-OML-14) | Measure today's nose and tail with the equivalence check and record the four tolerances in §6, then the edit-curve exception and the arc splitting that depend on them. Test `test_oml_equivalence_today_nose_tail` | IP-OML-14 | [oml.md §6](../design/oml.md#6-equivalence-check--6), [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-17 | blocked (IP-OML-12) | Add the render workflow under `freecadcmd`: shaded views in VTK, section views and curvature combs in Matplotlib, each labeled with file, `U` and comb scale. Test `test_oml_render_writes_every_view` | IP-OML-12 | [oml.md §7](../design/oml.md#7-rendered-views-for-the-designer--7) |
| IP-OML-18 | blocked (IP-OML-12) | Make `cowl_tree.blank` take the OML solid in place of `oml_blank.surface`, verified by single-combination builds. Tests `test_oml_cowl_builds_at_each_U`, `test_oml_cowl_offsets_not_refused` | IP-OML-12, IP-OML-6 | [oml.md Integration](../design/oml.md#integration), [cowl.md](../design/cowl.md) |

> **IP-OML-24 blocked reason:** OQ-DES-OML22 is undecided: how a definition records whether
> OpenVSP leaves an end open or caps it flat, and whether today's point stations lying in their
> neighbor's plane are converted, refused, or kept.

> **IP-OML-25 blocked reason:** OQ-DES-OML23 is undecided: whether the caps are built from the
> FreeCAD section's control net, as OpenVSP builds its own, or from points of the curve. It also
> needs the closure IP-OML-24 lets a definition write.

> **IP-OML-23 blocked reason:** Which ends are points and which are closed flat depends on what
> a definition may write at its ends, which IP-OML-24 settles.

> **IP-OML-12 blocked reason:** It builds the control net IP-OML-11 computes, and a closed solid
> needs its ends closed: spans from point stations (IP-OML-21), and flat ends (IP-OML-23).

> **IP-OML-14 blocked reason:** It compares the FreeCAD solid IP-OML-12 builds.

> **IP-OML-15 blocked reason:** IP-OML-13 generates the stations it marks and drops.

> **IP-OML-16 blocked reason:** It measures with the check IP-OML-14 builds.

> **IP-OML-17 blocked reason:** It renders the solid IP-OML-12 builds.

> **IP-OML-18 blocked reason:** It consumes the solid IP-OML-12 builds.

---

## Notes

**Where the code goes.** Everything up to the control net is pure Python in SI under
`src/Fuselage/tools/oml/`, in the project venv, tested by `pytest` directly; it includes the
OpenVSP import and export, since OpenVSP's API runs there. Only IP-OML-12 and its consumers touch
FreeCAD, converting to millimeters where the control net becomes `Part` geometry, and they are
tested through the geometry bridge. That puts the conversion at one boundary, as §2 requires, and
keeps the expensive tier small.

**Existing code to reuse, not copy.** `tools/vsp_loft_replica.py` holds OpenVSP's evaluation
(§2.4), and `tools/oml_station_study/target.py` the decided loft's closed form for uniform controls
and the mid-span spacing. `tools/oml_export.py` finds and imports OpenVSP. IP-OML-11 and IP-OML-13
move what they need from the study into `tools/oml/` rather than importing a study package from
production code.

**IP-OML-13 is not ready to build as written.** Its station count is the smallest that meets the
equivalence tolerance, which IP-OML-16 sets after IP-OML-14 exists, and its constants must be
measured again on the decided loft. Its sections are also underspecified: §5 writes each added
station as "the FreeCAD OML's section at its place in the span" as an OpenVSP rounded rectangle,
which is flat, but where a station's sides carry different controls, as on today's tail, the loft's
section there is not flat, and the design does not say how it becomes one. That needs a decision
before the item is built.

**Order.** The definition file, the import and the export (IP-OML-1 to IP-OML-6) need no loft and
go first, because they produce the definition files every later test is built on. The
cross-sections (IP-OML-7, IP-OML-8) are independent of how they are lofted.

**Where each test goes.** A test whose input is built in FreeCAD belongs to IP-OML-12 or an item
after it, since IP-OML-11 computes the loft's patches in Python without FreeCAD. So
`test_oml_loft_no_edge_at_joints` and `test_oml_loft_station_continuous_across_spans`, which
measure the sewn FreeCAD shell, are IP-OML-12's, although they test the loft IP-OML-11 lays out.
