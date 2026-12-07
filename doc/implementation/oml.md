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
same fraction of its own length. IP-OML-20 lofts spiral sections on that rule.

**Design authority:** [oml.md](../design/oml.md), [oml_loft.md](../algorithms/oml_loft.md),
[general.md](../guidelines/general.md) (units, test tiers)

**Last updated:** 2026-12-07

**Status 2026-12-07: 8 items done, 2 `todo`, 10 blocked.**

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
| IP-OML-19 | todo | Remove the per-corner spread rule, which OQ-DES-OML11's decision dropped: the `corner_rule` field from `doc/schemas/oml_definition.md` (with the `/schema` skill), `CornerRule` and its parsing from `oml/definition.py`, its writing from the TOML writer, its default from the import in `oml/vsp_io.py` and its use in `oml/sections.py`; a definition file that writes it is refused, naming the file, station and field. Tests `test_oml_corner_rule_field_refused`; remove `test_oml_corner_rule_selected_per_corner` and `test_oml_corner_rule_defaults_on_import` | IP-OML-2, IP-OML-3, IP-OML-5 | [oml.md §2.3](../design/oml.md#23-the-definition-file), [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) |
| IP-OML-9 | todo | Compute the spiral transition: the Pythagorean-hodograph quintic of least peak dκ/ds at each $L_t/R$ under monotone curvature, its table, the arc-less case, T(Θ), and the R_min and T_max refusals. Tests `test_oml_spiral_corner_curvature_profile`, `test_oml_spiral_transition_gentlest_for_length`, `test_oml_spiral_transition_normal_rational`, `test_oml_spiral_corner_transition_length_constant`, `test_oml_spiral_corner_without_arc`, `test_oml_spiral_corner_setback_matches_formula`, `test_oml_spiral_corner_over_setback_refused`, `test_oml_spiral_corner_under_min_radius_refused` | IP-OML-7 | [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-10 | blocked (IP-OML-9) | Add the spiral section to the definition and export it as a cubic `EDIT_CURVE` with its arcs and transitions split into cubics, symmetry flags off. Test `test_oml_spiral_corner_export_error_stated` | IP-OML-9, IP-OML-4 | [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-11 | blocked (IP-OML-19) | Build the decided loft in SI, span by span, as exact rational Bézier patches, one per piece, for the pieces inside the symmetry cell: the stations' matched pieces, each piece's share of $v$ in proportion to its two stations' lengths averaged, a span touching an ellipse, an `EDIT_CURVE` or a spiral section refused, a circle cut into arcs in its neighbor's proportions and both circles of a span in one layout; each corner in its own form and each half side composed with the monotone polynomial that makes its station's speed continuous at its joints (the cubic up to a slope of 3, a higher degree on a straight half side, refused on a circle's half side); the derivative field round each station, its components blended across every corner by the quintic smoothstep in the corner's own parameter; each patch over the product of its two stations' weights, cut exactly where a mirror plane crosses a corner; two circles in one span whose sides' controls differ refused. Move what it needs from `oml_station_study` (`corner_fixed.py` among it) into `tools/oml/`. Tests `test_oml_loft_circle_arcs_in_neighbor_proportions`, `test_oml_loft_circles_share_one_layout`, `test_oml_loft_corners_keep_own_form`, `test_oml_loft_steep_half_side_degree`, `test_oml_loft_backward_arc_refused`, `test_oml_loft_two_differing_circles_refused`, `test_oml_loft_undecided_type_refused`, `test_oml_loft_shares_by_averaged_length`, `test_oml_loft_patch_degree_within_limit`, `test_oml_corner_controls_quintic`, `test_oml_loft_keeps_shared_symmetry` | IP-OML-7, IP-OML-19 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps), [oml.md §3.7](../design/oml.md#37-the-mathematics-of-the-loft), [oml_loft.md §3.2](../algorithms/oml_loft.md#32-making-a-stations-parameter-speed-continuous-at-its-joints), [oml_loft.md §4](../algorithms/oml_loft.md#4-compatible-cross-sections) |
| IP-OML-20 | blocked (IP-OML-10, IP-OML-11) | Loft spans with a spiral-transition rounded rectangle at either end, lifting IP-OML-11's refusal of them: cut the section into half sides, transitions and arcs; cut each corner at the other station's corner's joints, at the same fraction of its own length; reparameterize the forward station's pieces so the speed ratios agree at every joint and cut, the factors fixed from the corner's middle piece outward; carry the corner spread's parameter ψ linear in each piece, its rate matched at the inner joints. Tests `test_oml_loft_spiral_corner_cut_at_length_fractions`, `test_oml_loft_spiral_inner_joint_reweighted`, `test_oml_spiral_corner_spread_rate_matched` | IP-OML-10, IP-OML-11 | [oml.md §3.3](../design/oml.md#33-curvature-is-continuous-except-where-the-definition-says-it-steps) items 8 and 9, [oml.md §3.6](../design/oml.md#36-the-spiral-transition-rounded-rectangle) |
| IP-OML-12 | blocked (IP-OML-11) | Add `src/Fuselage/freecad/oml_solid.py`: the control net to `Part.BSplineSurface` patches in mm, one symmetry cell, mirrored, closed to a solid. Bridge tests `test_oml_solid_valid_at_each_U`, `test_oml_solid_mirror_symmetric`, `test_oml_section_square_at_mirror_planes`, `test_oml_rounded_rectangle_corner_exact`, `test_oml_no_curvature_overshoot`, `test_oml_loft_no_edge_at_joints`, `test_oml_loft_station_continuous_across_spans` | IP-OML-11 | [oml.md §3.2](../design/oml.md#32-one-symmetry-cell-mirrored), [oml.md §3.4](../design/oml.md#34-requirements-on-the-solid) |
| IP-OML-13 | blocked (IP-OML-11) | Add the export's generated stations: the spans that need them, mid-span placement, the count from each span's constant and the tolerance, derivatives set from the loft's exact derivatives at the side midpoints | IP-OML-4, IP-OML-11 | [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-14 | blocked (IP-OML-12) | Add the equivalence check: two-way distance at and between stations, volume and wetted area against `CompGeom`, written as a `.json` report, with no verdict until the tolerances are set | IP-OML-12, IP-OML-4 | [oml.md §6](../design/oml.md#6-equivalence-check--6) |
| IP-OML-15 | blocked (IP-OML-13) | Mark each generated station's cross-section with the `oml_generated` attribute on export, drop marked cross-sections on import, and extend the round-trip test to an export that has them. Test `test_oml_import_drops_generated_stations` | IP-OML-5, IP-OML-13 | [oml.md §4](../design/oml.md#4-import-from-openvsp--4), [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-16 | blocked (IP-OML-14) | Measure today's nose and tail with the equivalence check and record the four tolerances in §6, then the edit-curve exception and the arc splitting that depend on them. Test `test_oml_equivalence_today_nose_tail` | IP-OML-14 | [oml.md §6](../design/oml.md#6-equivalence-check--6), [oml.md §5](../design/oml.md#5-export-to-openvsp--5) |
| IP-OML-17 | blocked (IP-OML-12) | Add the render workflow under `freecadcmd`: shaded views in VTK, section views and curvature combs in Matplotlib, each labeled with file, `U` and comb scale. Test `test_oml_render_writes_every_view` | IP-OML-12 | [oml.md §7](../design/oml.md#7-rendered-views-for-the-designer--7) |
| IP-OML-18 | blocked (IP-OML-12) | Make `cowl_tree.blank` take the OML solid in place of `oml_blank.surface`, verified by single-combination builds. Tests `test_oml_cowl_builds_at_each_U`, `test_oml_cowl_offsets_not_refused` | IP-OML-12, IP-OML-6 | [oml.md Integration](../design/oml.md#integration), [cowl.md](../design/cowl.md) |

> **IP-OML-10 blocked reason:** It exports the transition IP-OML-9 computes. The splitting is
> decided (OQ-DES-OML13): four cubics per 90° of arc and two per transition until OQ-DES-OML3's
> tolerance has numbers.

> **IP-OML-11 blocked reason:** IP-OML-19 removes the per-corner rule from the definition first,
> so that the loft reads no rule the design has dropped. Every question it waited on is decided.

> **IP-OML-20 blocked reason:** It lofts the spiral section that IP-OML-10 adds to the definition,
> with the loft that IP-OML-11 builds. Every question it waited on is decided (OQ-DES-OML14,
> OQ-DES-OML17 and OQ-DES-OML18).

> **IP-OML-12 blocked reason:** It builds the control net IP-OML-11 computes.

> **IP-OML-13 blocked reason:** Generated stations are sections of the decided loft, with its
> derivatives, which IP-OML-11 computes. Each span's constant for the station count must also be
> measured again on that loft, since OQ-DES-OML12's constants were measured on a surface that
> differs from it on today's nose.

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

**Order.** The definition file, the import and the export (IP-OML-1 to IP-OML-6) need no loft and
go first, because they produce the definition files every later test is built on. The
cross-sections (IP-OML-7, IP-OML-8) are independent of how they are lofted.

**Where each test goes.** A test whose input is built in FreeCAD belongs to IP-OML-12 or an item
after it, since IP-OML-11 computes the loft's patches in Python without FreeCAD. So
`test_oml_loft_no_edge_at_joints` and `test_oml_loft_station_continuous_across_spans`, which
measure the sewn FreeCAD shell, are IP-OML-12's, although they test the loft IP-OML-11 lays out.
