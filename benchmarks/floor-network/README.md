# Level 1 sales office supply branches

Use Autodesk's public mechanical systems lesson as the common source for a stock Codex run and a BSA run. The publisher supplies the mechanical RVT and its architectural RVT link in one ZIP. Both hashes, the work order, terminal duties and acceptance criteria are frozen in [brief.json](brief.json). The models stay in the local working directory. [Autodesk lesson](https://app.learn-one.autodesk.com/learn/ondemand/tutorial/review-and-understand-mechanical-systems)

```powershell
python benchmarks/floor-network/prepare_source.py runs/floor-network/stock/input
python benchmarks/floor-network/prepare_source.py runs/floor-network/bsa/input --archive runs/floor-network/source/training.zip
```

Each command requires a new destination. The host and architectural link must stay together with their original names. Open a disposable copy in native Revit. Keep the two benchmark arms independent.

## Native source observations

The Revit 2027.3 development preflight read the loaded architectural link, transformed room boundary segments, the bottom faces of ceilings, and the mechanical host's physical HVAC connectors. There are 16 bounded rooms, 11 ceilings and 44 existing MEP elements in the categories examined. The two Sales rooms each have a four-sided boundary and a linked ceiling at 2438.4 mm.

| Room | Linked room ID | Area from Revit (m²) | Ceiling ID | New diffuser duties (L/s) |
| --- | ---: | ---: | ---: | --- |
| Sales 010 | 376139 | 22.705465 | 372662 | 45 and 55 |
| Sales 011 | 376137 | 22.555727 | 372670 | 50 and 60 |

The pre-existing dining VAV has a rectangular supply discharge, six connected diffusers and two air inlets. Both target rooms start without diffusers. Original element identities and connections form the preservation control for the work order. The native family and duct inventory establishes which components can be placed. Newly placed equipment and its saved connections are assessed separately.

## Measured stock Codex and BSA comparison

Each arm received independent copies of the pinned RVTs, floor inventory, family palette and brief. Both ran the same model at medium reasoning effort with web search disabled. Both had the same native applications, isolated workspace rules, common drawing libraries and operator service. BSA's Python environment and project skill were installed only for its arm. The neutral operator reviewed and executed the submitted graphs, relayed the actual native failure, saved and closed the successful model, reopened it in Revit and provided a fresh readback. Both submissions requested DXF conversion through the operator after the restricted session could not initialize native AutoCAD. The operator used each submission's own A3 window and 1:50 settings.

| Measured on the public work order | Stock Codex | BSA |
| --- | ---: | ---: |
| First model submission, seconds | 301.61 | 320.73 |
| Revision after native connector error, seconds | 96.56 | 113.11 |
| Sheet and submitted checks, seconds | 353.08 | 292.95 |
| **Total agent seconds** | **751.25** | **726.79** |
| Tool calls in the three phases | 49 | 79 |
| Native submissions / error feedbacks | 2 / 1 | 2 / 1 |
| Original MEP elements preserved | 44 | 44 |
| New elements / reciprocal connections | 28 / 26 | 22 / 20 |
| Drawn native duct paths and sizes checked | 14 | 10 |
| Device duty and XY schedule rows checked | 6 | 6 |
| Reopened CAD entities / editable dimensions | 222 / 8 | 282 / 8 |
| PDF scale bar, measured / expected mm | 79.968 / 80 | 20.024 / 20 |

Both passed the room, equipment, physical connection, flow, sheet and reopen criteria. Stock drew a primary connection stub and a reducer at each VAV. Its plan labels both inlet interfaces, with two-axis diffuser dimensions and the Revit IDs in the device schedule. BSA drew two discharge schematics, a floor locator and a six-row rigid-duct schedule with independently checked width, flow and velocity. Both terminal schedules resolve every device to its own reopened RVT. The BSA participant used the MOOSAS plan and submitted its own Revit script. The BSA native graph was also executed separately through its normal entry.

BSA saved 60.13 agent seconds on the sheet and spent 35.67 extra seconds on modelling. The 24.46-second overall difference is 3.26% on this single pair. Operator queueing and concurrent development were excluded from agent seconds. The observed wall intervals, 29 min 54 s and 18 min 38 s, include different waits for the shared seat. Two preliminary BSA runs exposed Windows source-ownership and dependency-readability defects and used an additional 310.80 and 319.01 agent seconds. Their fallback scripts were retained locally. Neither ran on Revit. Both defects were fixed before the measured BSA pair submission. [Machine-readable grades and timings](../../docs/evidence/floor-network-comparison.json)

### Reproduction

`run_phase.py` provisions each fresh arm with `--source` and `--inventory` in its model phase. Use separate Python environments, pass the same Codex executable and model, and keep each arm outside the repository. If Revit returns an execution error, record that error as `operator-feedback.json` and use `--attempt 2`. The drawing phase reads the neutral `reopened.json`. Keep all generated models, submissions and logs within the operator workspace.

`operator_graph.py` accepts the digest of the reviewed local script and generates a manual graph bound to the two expected RVTs. `operator_dwg.py` converts a submitted DXF, reopens the saved DWG and measures the plotted reference. `grade_issue.py` checks either arm using the geometry layers named on its own sheet. It compares the two room outlines, projected duct routes, duct sizes, device duty and setting-out columns and the witness points of every editable dimension with the saved RVT. Review the resulting plotted PDF visually. `placement_case.py` prepares a separate reproducible 70 mm diffuser relocation in the upstream HVAC point exchange format.

## Reproduce the supply-air design review

The design review uses the same room duties as the original work order. Its
[additional brief](air-review.json) names the four terminals and the two primary
inlet handoffs. The [project service target](air-review-basis.json) adopts the
vertical part of a published bottom-panel access dimension for the benchmark.
The corrected layout raises both VAVs by 60 mm. A feasible alternative adds
150 mm to each capped main tail, preserving the terminal and supply stations.
Two private Revit controls disconnect a terminal and swap the two Sales 010
duties. Two further brief controls withhold the access dimension and name the
other room's supply. The [recorded results](../../docs/evidence/air-design-review.json)
include the saved RVT, native observation, reopened DWG and plot hashes.

Run in a freshly set up Windows source distribution from its root. The paths
below use the tested Autodesk release. Each output directory is new.

```powershell
$py = ".\.bsa\venv\Scripts\python.exe"
$bsa = ".\.bsa\venv\Scripts\bsa.exe"
$qa = Join-Path (Get-Location) "runs\air-review-example"
$revit = "C:\Program Files\Autodesk\Revit 2027\Revit.exe"
$acad = "C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe"
$runner = (Get-ChildItem ".\.bsa\pyrevit-runner" -Recurse -Filter pyRevitRunner.dll | Select-Object -First 1).FullName
New-Item -ItemType Directory -Path $qa
& $py benchmarks/floor-network/prepare_source.py "$qa\source"
& $bsa coordination issue-office --models "$qa\source" --out "$qa\issued" --without-cases --revit $revit --runner $runner --autocad $acad
& $py benchmarks/floor-network/capture_air_review.py "$qa\source" "$qa\issued\reviewed-plan.json" "$qa\cases" $revit $runner --include-original
& $py benchmarks/floor-network/validate_air_review.py "$qa\cases" --out "$qa\cases\verification"
& $py benchmarks/model-cases/check_admission.py "$qa\cases" --out "$qa\cases\admission"
& $bsa coordination review-air-design benchmarks/floor-network/air-review.json "$qa\cases\baseline" "$qa\cases\alternative"
```

The current issuer raises both VAVs by 47 mm before it delivers the job.
The optional `--include-original` control builds a separate private model
from the planned heights before that correction. It retains the historical
case name `as-issued` and the 30.1625 mm gap. All fault injection stays in
the benchmark. The production reviewer and issuer keep their normal checks.

The validator calls both the CLI and a fresh stdio MCP server, compares their
full JSON results, independently follows the named fitting sequence and reads
the source terminal duties, native lengths and vertical gaps. For the checked
baseline sheet, run the shared drawing grader after AutoCAD saves and reopens it.
Review the resulting fixed-scale PDF at its plotted size.

```powershell
$case = "$qa\cases\baseline"
$model = "$case\model\M04_01_2024_001.rvt"
$sheet = "$qa\baseline-sheet\sheet"
& $bsa coordination floor-sheet "$qa\issued\inventory.json" "$case\reopened.json" benchmarks/floor-network/brief.json $model --out "$qa\baseline-sheet" --autocad $acad
& $py benchmarks/floor-network/grade_issue.py "$qa\issued\inventory.json" "$case\reopened.json" benchmarks/floor-network/brief.json $model "$sheet\Drawing.dwg" "$sheet\reopened\source-export.dxf" --route-layers M-DUCT M-FLEX M-CL --room-layers A-ROOM --design-brief benchmarks/floor-network/air-review.json --native-case $case
```

| Public-office review | Expected | Observed through CLI and MCP |
| --- | --- | --- |
| Corrected baseline | Pass | 38 physical, duty and placement checks passed. VAV discharges were 100 and 110 L/s. Both service gaps were 90.1625 mm. |
| Disconnect SA-010-1 | Fail | Both port frontiers identify connector 1, on flex 1059001 and terminal 1058992. The disconnected terminal retains its design setting. |
| Exchange Sales 010 terminal settings | Fail | The 100 L/s sum passes. SA-010-1 reads 55 against 45 L/s and SA-010-2 reads 45 against 55 L/s. |
| Withdraw the service dimension | Pending | Both VAV service checks remain pending. The physical paths and the independently reconciled pressure remain available. |
| Specify VAV-011 as the supply for room 010 | Fail | Both room 010 terminal paths fail against the named supply. |
| Original issue under the added service target | Fail | Both observed housing-to-ceiling-top gaps were 30.1625 mm against 76.2 mm. |
| Compare two feasible layouts | Pass | 11.9261 and 12.2261 m of duct, zero native elbows in either. The downstream critical pressure remains 79.4898 Pa to SA-011-2 because only the capped tails were extended. |
