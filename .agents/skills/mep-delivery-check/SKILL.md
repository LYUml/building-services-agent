---
name: mep-delivery-check
description: Audit building services models, drawings, calculations, CFD evidence and reports before delivery. Check room and terminal duties, physical supply paths, service clearance, native critical pressure loss and changed connections.
---

# mep-delivery-check

For a supply-air design review, start with the source room schedule, ordered terminal
marks, named supply and discharge ports, and project service dimensions. Use
`bsa_capture_air_design` on the saved mechanical model and link, then
`bsa_review_air_design` on one or more independent captures. Read each terminal
duty and reciprocal path even when the room total agrees. Review the physical
break point, ceiling top, clearance basis and native critical sections. The
[air design review reference](references/air-design.md) covers inputs, evidence,
comparison boundaries and CLI replay.

Use `bsa_admit_air_case` to put an authorised capture through the review gate
for later reuse. Require `published=true` before treating its scoped rooms as
reviewed. Check `bsa_audit_model_case` and inspect the `exceptions` section
for unresolved room associations. A geometry-only IFC match does not establish
design flow, service access or a continuous physical supply path.

For supply-air plan labels, use `bsa_verify_duct_flow_labels` when a reopened
DXF, an independently sourced airflow tree and the drawing layers are available.
Pass centreline layers, label layers and justified endpoint and label tolerances
in metres directly as `binding`, or supply an existing binding file. Inspect the
section and leader target when the unit total appears on a branch. An ambiguous
target stays pending. See the connections reference for manual checks and CLI replay.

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
