# Reviewing a supply-air layout

Use a standalone saved mechanical RVT with one selected architectural link.
The Revit observation reads the linked rooms and ceiling faces in host coordinates,
editable terminal flow, equipment bounds, real rigid and flexible duct lengths,
fitting part types, physical HVAC references and calculated system sections.
The host copies both RVTs into a new case, closes and reopens its copy, checks
the saved file hashes and exits its private Revit instance.

## Project entries

With the installed host configuration, call `bsa_capture_air_design` with project-relative
`model`, `link` and a fresh `out`. Call `bsa_review_air_design` with the project-relative
`brief` and a list of case directories. The review is read-only and runs offline.
Each additional case is an alternative to compare under the same work order.

```powershell
bsa coordination capture-air-design .\Mechanical.rvt .\Architecture.rvt --out .\review\base --revit $revit --runner $runner
bsa coordination review-air-design .\requirements\air-review.json .\review\base
bsa coordination review-air-design .\requirements\air-review.json .\review\base .\review\option
```

Set the host's `BSA_PROJECT_ROOT` to the project directory before using an external
workspace. CLI exit 0 means the requested scoped checks passed. Exit 2 also carries
a complete JSON review for a failed or pending engineering check. MCP returns the
same structured report. Keep the reviewed capture directory with its RVTs, receipt
and observed JSON when moving a case.

## Binding the task

Start from [the public example](../../../../benchmarks/floor-network/air-review.json).
Use `duty_source` to select the ordered L/s schedule with a relative filename, SHA-256
and JSON pointer. Bind each source position to the terminal mark in the same position.
An explicit null flow retains a missing design input. Set the flow tolerance from
the task. Use `room_uid` to disambiguate repeated room numbers in the selected link.
Every reviewed terminal needs a unique native mark.

Specify the exact supply mark, connector ID and traced side. Use `toward: equipment`
to enter the named equipment at an inlet handoff and `toward: network` to trace an
outgoing physical connection. Declare each reviewed inlet-to-outlet equipment
passage, each room's discharge port and the equipment subject to service checks.
Supported duct and fitting interiors join their physical supply ports. An induction
inlet stays outside a supply passage. An open port reports both sides of a break
with owner ID, UniqueId, connector ID and coordinates. Peers outside the captured
categories and undeclared equipment passages remain pending. Set
`complete_supply_coverage` when all terminals downstream of a boundary belong
to the task. This also checks for extra outlets and unaccounted open ports.

Use `service_requirement` for a common project requirement or `service_by_equipment`
for a mark-specific source reference. The selected JSON object supplies
`kind: vertical_below_housing_mm`, `minimum_mm`, `basis` and a document
`locator`. The check measures from the bottom of the housing to the actual linked
ceiling top across its plan footprint and tests the observed HVAC bounds inside
the required vertical space. It supports horizontal ceiling faces. Missing
coverage or an unavailable project dimension remains pending. Panel extraction
to the side, access doors, structure, other trades, electrical working space
and product approval need their own dimensions and evidence.

## Reading the decision

Each finding gives the room or affected marks and its inputs. The report identifies
native IDs, observed duties, reachable physical ports, open ends, ceiling IDs,
obstructing HVAC bounds, source references and the hashes of both RVTs and
the observation. `feasibility_status` covers the commissioned duty, connectivity
and placement checks. `pressure.status` reports calculated pressure independently.
Set `require_pressure` to include it in the overall decision.

Installed duct length sums each included native rigid and flex curve once.
Elbow count counts native elbow fittings. The pressure check reconciles Revit's
ordered critical sections with the physical discharge and terminal, section flows,
system coverage and independently summed section losses. It retains the active
air properties and Revit calculation method. The result includes the terminal
loss present in the native sections. The public model uses generic families.

A case can instead supply `pressure.json` containing `study`, a hashed file and
JSON pointer to an independent total-pressure station study. Use
`schema: bsa.station-pressure-study/1`, `model_sha256`, `brief_sha256`,
`quantity: total_pressure_pa`, a named method, datum and boundary conditions.
Each station supplies `uid`, `port`, `pa`, `flow_l_s` and its source locator.
The reviewer checks duty and takes the pressure difference from the declared
discharge to each terminal neck. Keep station studies and native section totals
on their respective boundaries. Alternative pressure comparisons require the
same method, air conditions and pressure basis. Geometric comparisons require
feasible alternatives, the same linked building and matching supply, discharge
and terminal positions, port sizes and duties.
