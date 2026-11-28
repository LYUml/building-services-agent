## Reconcile the released package

When a submission folder contains copies, use its handover record and adopted
scenario to identify the canonical report, drawings, native models and
schedules. Rehash the actual copies and compare hashes where copies are intended
to be byte-identical. Check the expected inventory, including required template
pages and appendices; inspect the assembled PDF for crops, readable content and
correct figure/table references. For report numbers and drawing callouts, check
selected governing and failed rows against the bound calculation or native
exports. Keep supplementary cases clearly identified so their values do not
replace the adopted values in the report, schedules, or drawings.

When a release has several review receipts, make one index for the exact
submitted revision. Rehash the current sources, artifacts and receipts,
then cross-check the hashes each receipt claims. Carry unresolved checks
and observed exceptions into the index alongside the checks completed.
If the submission is a ZIP, test the archive and rehash its actual
members against the verified loose files. Check the expected member list
and flag duplicate or unexpected members before relying on the archive.
Use `bsa delivery verify-archive <archive.zip> <sha256-manifest.json>`
or the read-only MCP tool `bsa_verify_delivery_archive`
for a flat JSON mapping of exact in-archive file paths to independently
recorded lowercase SHA-256 values. The verifier reads member bytes in
place and does not extract the archive.

For every released DWG, compare the exact file hash with the native
reopen and plot receipt. A matching schedule or PDF can confirm that
artifact's identity while the DWG itself still needs its own check.
Require a fresh saved-DWG reopen and plot review if the released DWG
hash differs from the verified revision. In a grouped outlet schedule,
check each terminal ID appears exactly once and reconcile maximum and
minimum group flows against the same released coordinate table, allowing
only its documented display rounding.
When rechecking the released supply drawing, independently match terminal
symbol centres to the coordinate table, VAV symbols to unique labels, and
each native flex line's two endpoints to the resulting symbol identities.
Record the matching distance and reject ambiguous matches. Recompute the
group minimum and maximum straight lengths before comparing the displayed
schedule. Keep the label-association distance separate from the endpoint
matching tolerance.
For a declared single-source rigid duct tree, match each native line
to the verified section binding by both endpoints. Check that adjacent
sections share the declared node, every section is used once, and all
terminal groups are reachable from the root. Sum the unrounded released
terminal flows upstream and compare each section with the sizing CSV.
Identify this as a topology and flow-accounting check for the declared case.
When an outlet move changes a directional throw check, reconstruct the
directional distance from the released centres and adopted boundaries.
Track which boundary or eligible facing outlet governs each direction and
recompute the throw at every declared flow case from the adopted curve.
Keep the individual out-of-interval rows visible in the report and tie
their review to the declared classroom or project criterion.
For a released drawing table, recover rows by the saved cell positions
and require a unique row ID. Compare every cell to its source CSV when
the table is small enough to exhaustively check. Reconcile corresponding
report rows using the display precision of each artifact. Record coverage
as row and cell counts so a sample check remains identifiable.

When workspace reorganization changes artifact paths, retain the original
receipt and use an explicit relocation index to find the current file.
Verify the current bytes against the original receipt before reusing a
saved reopen, native calculation or plot result. Treat a path that cannot
be resolved or a hash mismatch as unresolved. Follow each documented move
through subsequent archive renames before marking a path missing. Report
current delivery copies and historical migration records separately, with
matched, missing and changed counts for each audited set. For adopted and comparison
models, bind each approved scenario to its own saved native model, raw
calculation output and report claims.

Determine the review stage from the artifacts present. Requirements notes,
extracted brief pages and reference downloads support intake. Simulation
review requires an executed model, saved outputs and case-specific checks.
An empty workspace provides no project evidence. Record missing stages
before assigning a delivery status.

When an audit flags a conditional engineering result, trace the controlling
assumption or manufacturer quantity to its source. For electrical protection,
for example, verify that a device operating characteristic came from the
applicable protection basis. A calculated conductor or ring-leg current cannot
stand in for that characteristic. Preserve a conditional sizing result and
state any unresolved device or installation evidence in the released report.

After recording actual scoped observations, run a fresh delivery audit and use
its `review_agenda` to select remaining source requirement reviews. Null means
the audit is invalid, not that work is finished. Keep every returned dependency
and input blocker; scoped manual passes do not authorize downstream execution.
Use workflow_status separately for execution recovery. Read docs/workflow/DELIVERY_REVIEW.md.
