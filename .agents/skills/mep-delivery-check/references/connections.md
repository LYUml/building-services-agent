## Verify connections and placement after a layout change

When the delivery specifies IFC properties or classifications, run
`bsa ids-check <requirements.ids> <saved.ifc> --out <fresh-directory>` with the
`ids` extra installed. In a workflow submitted through `bsa_execute_workflow`,
use an `ids_check` task and require its pass for dependent deliverables.
Use source-backed applicability and require applicable objects where the brief
requires them. Review the IDS report alongside the physical port, geometry
and placement checks below. IDS evaluates declared information requirements.

Use this review for suspected gaps, wrong connections, misplaced equipment or
revised routing. Bind the adopted source layout, equipment and port identities,
expected connections and final artifact revision first. Record drawing units and
coordinate transforms. Keep intentional open ends, schematic continuations and
cross-sheet pairs explicit. If the expected relationship or position lacks a
source, leave that check unresolved.

1. **Check identity and topology.** Extract the actual pairs from the saved
   artifact, then compare with the expected pairs by stable identity. Flag
   missing, extra, duplicate and wrong-peer connections, including across sheets.
   Counts and total flows can agree after a wrong-peer swap. A crossing or
   visually touching line does not establish either endpoint's identity.
2. **Check geometry and placement.** Compare each changed component's position
   and orientation with the adopted source and check both ends of each affected
   connection. Measure endpoint displacement in common coordinates. For a
   physical IFC joint, check port ownership, world positions, opposing frames,
   profile dimensions and material contact wherever the supported method covers
   them. For grid-aligned equipment, use the adopted ceiling grid and compare
   each saved symbol centre with its assigned eligible tile centre. Check tile
   eligibility and footprint against the layout requirements where specified.
   When the source includes allocation areas, also check each centre lies
   in its assigned area. Match to actual closed tiles of the declared size
   inside the adopted boundary, reject ambiguous tile matches and verify
   exclusive use when one device per tile is required.
   Recheck the connection at the new centre or specified port. Keep clearance
   findings separate. Record the comparison tolerance and
   its basis. A numeric matching tolerance is not a construction allowance.
   For a planar obstruction review, bind each obstacle to its saved source
   outline. Recheck the final nominal duct footprints, flex centrelines and
   moved device symbols against that inventory. Record the tested pair counts
   and keep open outlines, missing obstacles and unknown elevations unresolved.
3. **Check the revision as delivered.** Re-read the saved IFC and the DXF
   exported from the actual reopened DWG. Use the supported independent checks
   below, then inspect the actual plot for ambiguous crossings, gaps and
   continuation labels. Record evidence tied to the exact source and artifact
   hashes. Reconcile schedules and calculations affected by the move, including
   route lengths or fitting geometry even if flows and topology are unchanged.
   Compare expected edits and affected neighbors with the previous verified
   revision to detect unintended moves or lost links.

For a supported planar VAV layout with workflow evidence, use
`bsa delivery verify-terminal-connections` or MCP `bsa_verify_terminal_connections`
with the exact plan, run, native task and four scoped layers. Follow
docs/cad/AIR_TERMINAL_DRAWING.md. The review inherits the reopened drawing and the
matching allocation, sizing and rigid binding. A native save/reopen pass only
confirms the declared drawing round trip. Read the terminal correspondence result
before relying on group membership. Use the reported terminal/VAV IDs, DXF handle
and endpoint coordinates to locate a failed line in the saved export.
For revision review, compare `rigid_sections` by section ID and match the
coordinates by node ID in a common drawing frame. Check `saved_from_m`,
`saved_to_m` and `saved_plan_length_m` to detect both translation and
length change. Recheck affected branches and use each flex route's two
reported gaps against `correspondence_tolerance_m`. Carry a changed
plan length into a calculation only when its source and scope support it.
For each terminal ID, compare its assigned VAV, `saved_terminal_center_m`
and `saved_plan_length_m` in the flex route. Compare
`saved_vav_center_m` by VAV ID. An unchanged assignment can still have
a changed route length after a terminal moves.
If a historical run fails workflow integrity after an agent update, read the
individual findings. To recheck the saved geometry, independently match the
reopened DXF and each calculation or binding input to the historical manifest
and review receipt, then run the direct verifier in
docs/cad/AIR_TERMINAL_DRAWING.md with a fresh output. Report the geometry result
with its exact inputs and keep the historical workflow integrity finding open.
Preserve the original manifest and receipts.

For a straight single-source supply tree, run
`bsa delivery verify-duct-flow-labels SAVED.dxf SOURCE.json BINDING.json`
or call MCP `bsa_verify_duct_flow_labels` using the final native readback,
the adopted topology and the saved handles.
See docs/cad/DUCT_SHEET.md for the input format. Review each failed or pending
label before issuing the sheet; after a correction, reopen the new DWG and
check its new export. Keep the earlier receipt with the earlier drawing.

For a configured HVAC package, enable the terminal review when that inherited
scope applies. Inspect the saved package using `bsa delivery inspect-hvac-package`
or MCP `bsa_inspect_hvac_project`. A `blocked` terminal review retains diagnostic
artifacts and suppresses the design-report HTML/PDF. `not_configured` leaves
terminal assignment unverified by this gate. `passed` covers scoped planar
correspondence. Independently review the plot and remaining delivery requirements.
When the issued window must include specified labels or source notes, pass
their modelspace handles in `sheet.required_window_handles` for the native
duct sheet. A retained PDF scale reference can pass while other items are
clipped. Inspect the rendered page for annotation overlap and cropping, and
record the page and exact DWG, PDF and render hashes in a separate review.
After a route changes, also check stationary VAV and equipment labels against
the new lines. Set `sheet.text_line_clearance` with explicit `text_handles`
and `line_layers` to screen crossings of estimated text boxes. Use the
reported handles to locate the conflict and inspect the corresponding PDF
region after correction.
For a saved DWG revision with the optional ACadSharp worker configured,
use `bsa drawing inspect --independent-report` or MCP
`bsa_crosscheck_drawing_revision`. Check `correspondence_pass`,
`geometry_compared_count` and `identity_only_counts_by_type`. Retain the
DWG, reopened DXF, worker and reader hashes with the report. A matched
handle in an identity-only count has type and layer evidence. For regression
of a recurring placement error, move the known object in a separate DXF
control copy and confirm that `bsa dwg-readback` reports the expected handle
and changed field. Keep the generated native revision and export intact.
When equipment identifiers are stored as block attributes, use an
attribute value change as a separate control. The expected finding identifies
the owning `INSERT` handle and its `attributes` field. Review rendered text
and attribute placement on the plotted sheet.
The AutoCAD reopen receipt and actual PDF review are still required for
native delivery. See docs/cad/DRAWING_DOCUMENT.md for setup and scope.

For a three-phase calculation schematic, read `drawing.json` and compare
`dxf_bus_contacts` with `native.bus_contacts` when a native DWG is required.
For a read-only recheck, use `bsa delivery verify-three-phase-contacts
<project.json> <study-directory> <saved.dxf>` or MCP
`bsa_verify_three_phase_contacts` with the same three inputs. For native
evidence, select the DXF exported from the reopened DWG and retain its hash.
Match each circuit ID and declared pair to the saved drawing, then inspect
the measured gaps in drawing millimetres. Investigate a disconnected circuit,
ambiguous pair or contact with an undeclared bus before supplying the sheet.
Use the reported line and bus handles to locate a contact with an undeclared
bus. Review the native PDF for readable phase rows and clear connections.
The schematic geometry and paper scale cover drawing verification only.

For supported physical IFC joints use
docs/bim/INTERFACE_CONTACTS.md. For system sheets spanning multiple pages see
docs/cad/CURRENT_SYSTEM_DRAWINGS.md for source-pair and cross-sheet reconciliation.
These routes cover different aspects of the review. For unsupported geometry,
record the coverage gap and any individually verified observations.

Make failures locatable. Record the sheet/view, component or port IDs, expected
and observed peer or coordinates, measured difference where applicable, and
artifact evidence. Keep untested interfaces and failed checks open in the
delivery review. A successful repair requires a fresh check of the saved result.

For an IFC revision, pass the same reviewed `--baseline`, gap tolerance and
port movement limit to `bsa ifc-port-bcf` and `bsa ifc-port-bcf-verify`, or
their MCP equivalents. Compare peer pairs by port GUID even when the total
connection count is unchanged. For a documented coordinate translation,
also pass the same `--alignment` file tied to both model hashes. Check for
residual movement in aligned coordinates and locate findings in the current
model coordinates. Read the IFC review status and measured relationship
count even when the BCF is empty. For a CLI gate, add `--require-pass` so
both failed and pending reviews return exit code 2 with the evidence retained.
See docs/REUSE_SURVEY.md for the supported comparison and replay evidence.

For an existing verified native HVAC workflow, use bsa.vav_schedule run/verify
per docs/air/VAV_SCHEDULE.md to deliver a bounded group connection table. Reconstruct
native membership/endpoints and inherited maximum/minimum flows; require actual
DWG reopen and actual PDF inspection. Straight XY lengths remain lower bounds,
not installed flex length or product/ADPI/regulatory acceptance.
