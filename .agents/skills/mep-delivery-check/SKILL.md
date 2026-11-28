---
name: mep-delivery-check
description: Audit building services models, drawings, calculations, CFD evidence and reports before delivery, including missing, incorrect or displaced connections after layout changes.
---

# mep-delivery-check

For supply-air plan labels, trace the flow direction and branch takeoffs in the
reopened drawing. Compare the value on each labelled section against the
terminal duties it serves. Check the actual leader tip or text location on the
plot: moving a label to avoid a clash can move it across a takeoff. A correct
equipment total can then read as an incorrect local flow. Record the section,
expected and displayed values, units, and the saved drawing entity or sheet
location. Mark a leader or branch assignment that cannot be resolved as pending.

When reusing a report or drawing from another assignment as a style reference,
check the current brief independently for deliverables and acceptance criteria.
Carry over layout, typography and section structure where applicable. Bind
every engineering value and claim in the new deliverable to its own sources.
If the user has retained a main solution, keep comparison cases in the
agreed appendix and identify whether each case was adopted.

## Review an existing MEP drawing

For a scoped repair, match the issued record to the affected plan callouts and
schedule cells, including their units. Reopen the saved DWG and compare those
entities and their neighbours. If conversion changes unrelated records, round-trip
an untouched copy through the same engine to distinguish conversion effects from edits.

Use the configured native plot capability for visual acceptance. A service that
only saves and reopens DWGs leaves the native plot review pending. Record that
limit alongside the completed entity checks when the host cannot plot.

Read the reference that matches the requested decision. Local links are relative
to this skill. MCP clients can read the same files under
`bsa://skills/mep-delivery-check/references/{topic}` using the topic in each link.

- [Connections and placement](references/connections.md) covers changed routes, duct and terminal labels, saved schedules, electrical contacts and IFC joints.
- [CFD evidence](references/cfd.md) covers simulation inputs, convergence and smoke-layer results.
- [Release review](references/release.md) covers handovers, native reopening, scale, sheet reviews and dependency checks.
- [Domain checks](references/domain-checks.md) covers calculation, BIM, HVAC, water, electrical and energy evidence for supported workflows.
