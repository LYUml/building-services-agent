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
