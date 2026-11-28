# Verification record

## Signed Horizun deployment on Revit 2027

The authorized Horizun 4.0.1 installation completed with exit code 0 and
its receipt reported `fully_installed=yes` for Revit 2027. Windows verified
the signatures of the installed server and Revit DLL. The Revit journal
confirmed signed add-in startup and identified the isolated plumbing RVT
being opened. The bridge reached Revit, but reported that a model-opening
dialog with zero errors and 39 warnings prevented its health command from
starting. After the dialog was dismissed, the bridge verified the full active
path of the isolated, non-workshared RVT on Revit 2027.3 (build 27.3.0.28)
and inventoried 3,051 host pipes.

A dry-run disconnect rolled back and a fresh query confirmed that both ends
still referenced each other. A committed disconnect then removed the reciprocal
references between pipe 1380064 port 0 and plumbing fixture 1373212 port 1. A separate
committed reconnect restored them. The reported port origins matched their
baseline and the measured separation was 0.082 mm. The query omits
`connected_to` for a disconnected port, so readback treats the missing field
as an empty peer list.

The `safe_write` profile declined the MCP save call. The isolated RVT
also had the Windows read-only attribute. After clearing the attribute on
the copy, the disconnect and reconnect both committed again. Revit's
native Save wrote a new file checksum. After closing and reopening that
file, an independent query verified the same owner IDs and connector IDs,
reciprocal owner references and unchanged origins (0.082 mm separation).
The original sample's checksum was unchanged. This verifies one existing
pair through the save/reopen workflow. A persistence control that saves a
topology different from the input remains untested.

## Saved IFC port and BCF fault controls

An isolated HVAC project assembly had two measurable declared connections and
zero BCF topics at a 1 mm diagnostic tolerance. Moving one port origin by
20 mm while keeping both declared connections produced one gap topic.
Removing one relationship with both port origins preserved produced one
missing-pair topic against the reviewed baseline. Swapping the peer ports
kept two relationships and produced two removed-pair topics, two added-pair
topics and two gap topics. Each issue package reopened and reproduced its
findings. The unmodified IFC hash was verified after every trial.

At `3702c16`, a synthetic saved IFC test also swapped two pairs with all
four ports at the same coordinates. The distance-only check passed and the
baseline replay failed with the four expected pair topics. All four tests in
`tests/test_ifc_port_bcf.py` passed. The measured origins and peer pairs are
exported-model evidence. Physical joint geometry and engineering acceptance
require their own checks.

## IFC information delivery gate

At `fe71483`, a real MCP stdio call to `bsa_execute_workflow` ran IfcTester
0.8.5 against a synthetic empty IFC4 model with the tracked pump IDS contract.
The information task failed, its dependent task remained pending and the
dependent output directory was absent. The tool returned workflow evidence
successfully. Inspect task status to determine whether the information gate passed.

## Source candidate installation

Two builds of the committed source at `755564e` produced the same ZIP
SHA-256 `697b207e6c66ef984f22760bf83693550d336d40f0362d2309016ad16de107b2`.
The builder verified 3,443 committed file entries. After a fresh isolated
`Setup.cmd` run with both DWG readback paths, the only tracked differences
in the extracted checkout were the 33 files declared `export-ignore`.
Setup found 11 source skills, checked all 60 MCP tools and completed the
stdio catalogue call. With the configured ACadSharp paths exported into
the test process, the installed virtual environment passed all seven
`test_dwg_readback.py` tests, including CLI and MCP readback.

## Repository-wide Windows snapshot

The pristine detached Windows checkout of `3f90496` collected 2,068 tests
and completed in 3,654.61 seconds with exit code 0. Pytest reported 1,814
passed, 254 skipped and 864 subtests passed. The run used an isolated
ACadSharp worker, default project-root selection and pytest-created scratch
directory. All 23 cases that failed during startup at `3fff35b` passed.
The local `runs/full-git-3f90496-74bde8be` directory retains the commit,
exit code, pytest log and JUnit report. Native Revit execution remains a
separate verification requirement.

The `3fff35b` detached checkout started without `runs/`. The first 23
fixture failures occurred before a later test created that shared scratch
directory. At `607ad8e`, pytest creates it before collection. A pristine
detached checkout of that commit confirmed `runs/` was absent before
launch and passed the exact 23 previously failing cases and 7 subtests.
The full run at `3fff35b` and the focused replay at `607ad8e` are separate
test results.

The detached Git checkout of `b027e8540a0f6c0571ede9e2f09844d918fe7ab0`
completed in 3,606.07 seconds with exit code 0. Pytest reported 1,806 passed,
254 skipped and 864 subtests passed. The run used an isolated ACadSharp
worker and the default project-root selection. The six workspace, knowledge
and MCP cases that failed in the older archive run passed in this checkout,
as did the Windows Automation bundle sharing-retry test. The archive run
and its environment should be kept distinct from this Git-checkout result.
The local `runs/full-git-b027e85-9444ea01` directory contains the commit,
exit code, pytest log and JUnit report. Optional skipped integrations and
native Revit execution require separate evidence.

At `d65a9b9`, an EnergyPlus 25.2.0 follow-up passed 51 tests and 65 subtests.
Set `BSA_TEST_ENERGYPLUS` to the installed executable and run pytest for
`test_annual_energy.py`, `test_energy_completion.py`, `test_hvac_devices.py`,
`test_ifc_equipment.py`, `test_thermal_hvac.py`, `test_thermal_binding.py`,
`test_thermal_materials.py`, `test_thermal_operation.py` and
`test_thermal_windows.py` under `tests/`. The only skipped case also passed
when rerun with `BSA_TEST_AUTOCAD=1` and the installed AutoCAD 2027 Core
Console. That case reopens the generated DWG, checks the expected 9 mm PDF
reference and rejects a sheet window that clips annotation extents.

At `f60e862`, setting `BSA_TEST_THREE_PHASE_PYTHON` to an isolated
pandapower 3.5.6 interpreter enabled 31 passing tests and 7 passing subtests
across `test_three_phase_ifc_project.py` and `test_workflow_three_phase.py`,
`test_workflow_three_phase_drawing.py`, `test_workflow_three_phase_ifc.py`
and `test_workflow_three_phase_topology.py`. A separate run with the same
interpreter and `BSA_TEST_HK_SOURCES` pointing to the official source cache
passed all 18 tests in `test_three_phase_regulations.py`,
`test_workflow_three_phase_rules.py` and `test_workflow_three_phase_ifc_project.py`.
The runs overlap in the IFC project module. The cached `emsd-bec-2024.pdf`
had SHA-256 `9fae5eb2134caa7f5645735d618d82da0cf3f284e576a9f6402de9b8357f95b7`.

The isolated `ebedd93` source snapshot completed with 1,833 passed, 220
skipped, 871 subtests passed and one failure. The sole failure was the
IfcMCP property smoke test in the general Python runtime. The current test
skips there and passed in its dedicated runtime. The full run exited 1.
The ACadSharp worker in the full run's configured directory was rebuilt
during that run. The newer focused CAD checks below used an isolated worker
build and passed independently.

## DWG and Revit adapter regression

At `339072d`, the AutoCAD 2027 Core Console follow-up passed 41 tests and
21 subtests without skips. With `BSA_TEST_AUTOCAD=1`, run pytest on
`test_cad_intake.py`, `test_cad_overlay.py`, `test_ifc_native.py`,
`test_ifc_route_drawing.py`, `test_ifc_views.py`, `test_native_cad.py` and
`test_terminal_layout_revision.py` under `tests/`. These fixtures cover
intake, overlays, IFC view and route outputs, DWG save/reopen and terminal
layout revisions. This run used repository fixtures.

At `73be936`, the focused Windows regression for DWG readback, drawing
revisions, RVT metadata and Revit request, connectivity, workflow and
Automation handling ran with ACadSharp 3.8.35 and rvt 0.25.0 configured.
It passed 50 tests and 56 subtests. The IfcMCP property test was skipped in
the general Python environment and passed separately in the dedicated IfcMCP
runtime. The DWG test compares CLI and MCP output and detects an altered point
position. The Revit test assembly builds against the installed 2027 API.
Revit execution, native model creation and saved reopening remain pending
in an authorized host.

At `bc61c33`, a combined run with AutoCAD Core Console, ACadSharp schema v2
and rvt 0.25.0 passed 57 tests and 26 subtests across DWG, IFC water and duct
geometry, and Revit offline workflows. IfcMCP was skipped in that run and
passed in its dedicated runtime. The four mixed air/water recovery tests
passed separately at `baf74c2`, including forged handoff rejection and early
stopping when no fan candidate meets the declared criteria.

At `c066c61`, 46 focused tests and 19 subtests passed for DWG readback,
project MCP setup, path diagnostics and offline Revit checks. The agent's
project-local MCP profile separately ran the native 4,609-entity revision
comparison with zero differences. The Revit elbow test assembly compiled
against Revit 2027 and is ready for an authorized host run. Its pre-save
schedule records the two expected physical connector pairs and their
pipe-end positions for comparison with the reopened inventory.

## IFC water fitting binding

On the same Windows host and Python environment, the saved finite elbow
binding test passed with four subtests in 144.85 seconds on the default
geometry path and in 30.03 seconds with the shared IfcOpenShell mesh conversion
and batched wall volume calculation (`afa91ca`). These are individual runs
with concurrent regression activity. Fixture checks include saved arc length,
source-linked loss values and invalid geometry or binding rejection.

## Optional Windows runtime checks

The following checks ran separately from the default full suite at `77c2bc3`.

| Configured runtime | Executed coverage | Result |
| --- | --- | --- |
| AutoCAD Core Console, ACadSharp worker schema v2 and rvt 0.25.0 | Saved DWG reopening and plot, layout revision, DWG CLI/MCP readback, RVT metadata, Revit Automation staging and connectivity evidence | 40 passed, 22 subtests |
| Pinned MOOSAS with `BSA_TEST_MOOSAS_TRANSFORM=1` | Transform probe, space recognition provider and recognition workflow | 11 passed, 3 subtests |
| Pinned MOOSAS and EnergyPlus 25.2 | IFC space workflow, external workspace, provider replacement and annual-energy MCP response | 10 passed |
| Isolated pandapower runtime | Balanced analytic check, unbalanced currents, overload target and altered result rejection | 2 passed |

At `f73b5df`, `scripts/run_rectangular_hk_fan_delivery.py --elbow` ran against
local AutoCAD 2027 Core Console and the cached official sources. The scoped
passing case saved and reopened the DWG. ACadSharp matched all 18 modelspace
entities against the reopened export. The 150 dpi raster showed the curved
route and all three labels with no observed overlap or clipping. The 1:20
reference measured 49.996 mm against 50 mm. The plot verifier reported a
duplicate `/PageMode` entry, and Poppler rendered the page successfully.
The over-limit and unknown-input cases were gated before drawing. Workflow,
DWG, PDF and raster evidence were checked against the saved hashes.

2026-11-08 foundation milestone, Windows / Python 3.12.

- Editable package installation succeeded in this repository's .venv.
- `python -m unittest discover -s tests -v`: 4 tests passed. Covers hand calculation, rejection of invalid provenance/topology/numbers, visible cable failures, artifact counts, immutable input and overwrite refusal.
- `python -m bsa.cli run examples/office-electrical/project.json --out runs/office`: executed; calculated checks pass; design_accepted remains false.
- Three synthetic device circles exported, source JSON hash unchanged.
- No native AutoCAD, IFC, EnergyPlus or photometry execution yet. HTML/SVG generated but visual review is pending. No full engineering/design acceptance is claimed.

Run directories are excluded from Git; regenerate them from the tracked example. The current overall goal remains active; see ROADMAP.md for unfulfilled requirements.

Follow-up checks: all five skills passed the host skill-creator validator after installing its PyYAML prerequisite. DXF serialization now uses pinned ezdxf 1.4.5 with explicit metre units and declared layers. Independent reload verified three circles, three labels, units=metres and zero audit errors. Four tests passed again; the updated sample ran in runs/office-v2. AutoCAD 2027 and Revit 2027 installation directories are present; live/native integrations have not yet been executed.

## Native CAD milestone

AutoCAD 2027 Core Console X.118.0.0 executed against a new synthetic overlay under this repository. It saved a DWG, reopened it in a second independent process, and matched three circles (positions/radii/layers), three text entities (positions/labels/layers) and INSUNITS=6. Source DXF hash remained unchanged. PDF plotting was performed from the reopened native DWG without saving plot changes.

Initial extents plotting produced edge crowding; replaced with a padded window. Final PDF was rasterized with Poppler and visually inspected: three symbols and labels complete, legible and without overlap. Evidence: docs/evidence/native-office contains verification hashes, rendered page and a separate visual review tied to the PDF hash. Plotted scale is fit-to-page schematic, not an engineering fixed-scale sheet.

`BSA_TEST_AUTOCAD=1 python -m unittest discover -s tests -v`: **6 tests passed**, including real native save/reopen and PDF output. Integration test does not claim visual acceptance; that is separately documented above. No GUI session was attached, closed or restarted. Existing drawings, full plot layouts and engineering design acceptance remain pending.

## Energy-engine milestone

OpenStudio SDK 3.11.0 generated two adjacent 20 m2 zones, matched both shared-wall surfaces and translated to EnergyPlus 25.2.0. Official engine archive SHA256 matched the upstream asset digest. Baseline (12 W/m2 lights) and variant (6 W/m2) each completed two synthetic design days with zero warnings/severe errors in the final EnergyPlus summary. Original project JSON stayed unchanged. ForwardTranslator emits an informational note about reversing the asymmetric construction on the shared wall; this is retained in run output.

Independent balance: 40 m2 x 12 W/m2 = 480 W baseline lighting; variant 240 W. Extracted coincident peaks match both values; each 24-hour design-day lighting quantity equals power x 24 h. Reduced lighting decreases summer cooling and increases winter heating, as expected under these ideal-load assumptions. Values are not annual energy or plant electricity. See docs/evidence/two-zone-energy for JSON, OSM/IDF and engine diagnostics.

Test run: 8 discovered; 7 passed (including actual engine baseline/variant test), 1 native AutoCAD test skipped because this invocation enabled only the energy test. The previously recorded native test remains independent evidence. Stdio OpenStudio-MCP probe loaded the model and successfully queried spaces/zones. An upstream no-occupants building-summary failure was observed and documented in THIRD_PARTY.md, not treated as a successful query.

Annual weather simulation, broad HVAC system selection, existing-building input fidelity, lighting photometry, hydraulic design, brief-to-data automation and final engineering acceptance remain incomplete.

Combined verification: both BSA_TEST_AUTOCAD and BSA_TEST_ENERGYPLUS enabled; all **8 tests passed with no skips**. The pinned setup script was executed against existing local artifacts and confirmed archive checksum and clean upstream commit before reinstalling the local MCP package. A fresh-machine download path is implemented but not independently tested on another machine.

## Requirement orchestration milestone

Executed examples/workflow-plan.json from a new synthetic brief: electrical calculations/overlay, actual AutoCAD native conversion/reopen/PDF generation and actual EnergyPlus baseline/variant all succeeded. The required manual review remained pending. Every requirement acceptance remains pending review; no claim is made that tool success proves the natural-language acceptance text. The CLI returns nonzero for the pending manual task, preserving the report.

Combined test run with both native and energy engine flags: **12 tests passed**. Tests cover exact-source quote enforcement, stale brief detection, paragraph coverage, path traversal rejection, task identity restrictions, missing engine handling and source locators, in addition to previous native/energy behavior. Subsequent integrity-verifier tests passed (10 passed, 2 engine tests skipped in that focused invocation); changing a generated DXF was detected. `verify runs/workflow-demo-v2` passed input and task-artifact hash checks. Archived workflow report: docs/evidence/workflow/workflow.json.

The plan was authored by this agent from the synthetic brief. No general autonomous PDF/Word/OCR interpretation or arbitrary MEP design is claimed. The generated PDF from this workflow run has not been separately visually reviewed; earlier plot inspections do not count for this file's visual gate.

## Document intake milestone

Added read-only PDF/DOCX extraction and source locators. Parser fixtures cover Chinese Word text, table cells, headers/footnotes, tracked changes, two-page PDF text, unreadable pages, empty briefs and a Word requirement driving electrical execution. Explicit document review is required; blockers cannot be cleared merely by supplying a note.

Actual offline OCR ran on the prior synthetic AutoCAD PDF: three regions recognized; rendered image was inspected and OCR symbol/slash errors retained. Source PDF and page image bindings were verified; changed image/source hashes were rejected. The OCR sidecar, image and review observation are retained at docs/evidence/document-intake. Uncorrected OCR is not accepted as equipment IDs.

Test invocation with BSA_TEST_OCR_INPUT enabled: 19 discovered, 17 passed, 2 CAD/energy engine tests skipped. Prior real engine evidence remains independent. No broad Chinese OCR, handwriting, equation or arbitrary drawing-understanding claim is made.

Combined regression after the final OCR-plan bindings: BSA_TEST_AUTOCAD, BSA_TEST_ENERGYPLUS and BSA_TEST_OCR_INPUT enabled together; all **19 tests passed, no skips**. Updated intake skill passed the host skill validator. Source PDF is retained alongside the OCR evidence for independent read-only reproduction.

## IFC MEP milestone

IfcOpenShell 0.8.5 generated/reopened IFC4 electrical (board and luminaire) and ventilation (fan, duct envelope, terminal) fixtures. Both passed schema/EXPRESS validation, geometry-engine bounds, exact spatial/system membership, port coordinates/directions, connection endpoint and unit checks; source input hashes unchanged. Both also executed through a source-linked BIM workflow and its integrity verification. Evidence: docs/evidence/ifc-models.

Combined regression with AutoCAD, EnergyPlus and OCR enabled plus the new IFC tests: **22 tests passed with no skips**. This includes negative BIM input/topology cases and a BIM task in a requirement workflow. The IFC files have not had BIM-viewer visual acceptance or physical clash/routing checks. Example dimensions are synthetic bounding envelopes, not measured or manufacturer-certified models. No complete electrical, ventilation, hydraulic, photometric or code acceptance is inferred.

## Circular tree pressure milestone

Executed source-quoted air and water network briefs through the new `network` adapter. The level-air tree aggregates 0.2 and 0.3 m3/s terminal withdrawals to 0.5 m3/s at its source and identifies MAIN/BR-B as critical. Under the explicit synthetic assumptions, the source total-pressure requirement is 81.9104 Pa. The water scenario gives 5057.6952 Pa dissipative loss plus 48935.1835 Pa elevation contribution, requiring 153992.8787 Pa source total pressure to retain the specified 100000 Pa outlet total pressure. These are prescribed-flow budget results, not operating-point solutions or code acceptance.

Independent tests compare laminar loss against Hagen-Poiseuille, turbulent factor against the implicit Colebrook residual, branch continuity, elevation, invalid topology, transitional-flow rejection, and visible pressure/velocity failures. A failed pressure budget correctly marks its workflow task failed while retaining its report. Input hashes stayed unchanged and both workflow artifact-integrity checks passed. Evidence is retained under docs/evidence/network; explicit assumptions are in examples/network.

Combined regression with actual AutoCAD, EnergyPlus and OCR plus IFC and network modules: **29 local tests passed, no skips**. New GitHub Actions network job is configured; no remote CI result is inferred from local success. Physical route/BIM binding, rectangular ducts, loops, balancing and fan/pump selection remain pending.

## Shared electrical coordination milestone

The same electrical project now generates saved calculations, DXF and IFC via a geometry-only companion. The companion cannot repeat XY, power, PF or circuit fields; IDs must match exactly. A reopened IFC check verifies XY centres (with explicit centre-to-corner conversion), power/PF/source properties and circuit assignments/properties. Saved calculation values, check outcomes and memberships are compared; DXF centres and labels are independently read and compared. Device schedule ties common IDs to IFC GUIDs.

The coordinated native workflow ran on actual AutoCAD 2027, saved/reopened the nested DXF as DWG and plotted a padded schematic. The resulting PDF was rasterized and visually inspected: all three symbols and labels complete with margins and no overlap. Evidence hashes, IFC, calculation data, native verification, rendered page and visual-review record are under docs/evidence/coordination. The manual engineering review remains pending; the IFC viewer/physical geometry gates are also still pending.

Tests verify missing/duplicate geometry fields rejected, corrected coordinate-reference handling, saved-calculation and IFC-power tamper detection, and propagation of a revised dotted equipment ID, XY, power/PF and circuit phase/breaker values. Full local regression with AutoCAD, EnergyPlus and OCR enabled: **33 tests passed, no skips**. Subsequent stricter saved-check/source/circuit validation passed all 4 targeted coordination tests; all 7 skills passed the host skill validator. No new upstream implementation is copied by this bridge: it reuses the already attributed ezdxf/IfcOpenShell dependencies.

This is an electrical cross-artifact bridge, not a universal building-services data model. Other discipline geometry/analysis binding, supplied-bottom-drawing integration, professional performance and complete acceptance remain unfinished.

## Radiance lighting milestone

Official pinned Radiance Windows archive was downloaded, SHA256-verified and extracted inside tools. Its ies2rad/xform/oconv/rtrace executables ran actual IES-backed optical simulations. Black-room tests matched 1000 cd inverse-square/cosine illuminance on- and off-axis within 0.3 lux; halving maintenance factor halved direct illuminance while IES input-watts metadata stayed unchanged. Invalid tilt/scene/input data is rejected; missing engine stays pending and IES files join workflow source hashes.

A 15-point synthetic rectangular reflective-room example executed through its quoted workflow. Direct and reflected results were computed with increased-bounce/division verification, and its maximum relative change was about 3.5%, below the explicit synthetic 10% tolerance. These are arithmetic sensor statistics, not a regulatory task-area result. Recorded outputs under docs/evidence/lighting preserve scene, points, raw command diagnostics, illuminance and integrity metadata. Actual manufacturer's photometry, exact building geometry, grid coverage, glare/daylight, native coordination and final acceptance remain pending.

Full local regression with actual AutoCAD, EnergyPlus, OCR, IFC, network and Radiance branches: **37 tests passed, no skips**. Later explicit header/unsupported-field hardening passed all 4 targeted lighting tests. Pinned Radiance setup was executed and verified extracted files against archive contents. GitHub Actions lighting job was added; no remote job result is inferred from local success.

### Fixture byte preservation

Found and corrected a cross-platform reproducibility defect: Windows working-tree CRLF bytes differed from the prior Git index's normalized LF bytes, invalidating source-linked brief hashes after non-Windows checkout. .gitattributes now preserves exact example/evidence bytes, and tracked files were re-indexed without changing their working input contents. An independent checkout-index snapshot validated all 5 source-linked example plans with their recorded brief hashes. A regression test now validates every tracked example plan. The line-ending-only index changes also preserve archived artifact hash bindings; no completed coursework file was touched.

Final combined local regression after adding fixture-byte preservation: **38 tests passed with no skips**, with AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled. Raw machine evidence is exempt from whitespace rewriting; example sources retain CRLF-aware whitespace checks while preserving exact bytes.

## Shared fixture lighting milestone

The new electrical_lighting workflow reuses the electrical device positions and geometry space/envelope heights in actual Radiance. Explicit sourced offsets locate the optical origins; translated-room tests preserve local geometry. Missing assignments, duplicated position inputs and nominal IES/electrical watt mismatches are rejected. The fixture's 40 W metadata is checked independently of its synthetic candela distribution and maintenance factor.

The synthetic shared-lighting plan executed coordinated calculations/DXF/IFC, Radiance and actual AutoCAD DWG save/reopen/PDF generation. Both technical tasks passed; manual physical/visual/domain review remains pending and design_accepted stays false. Recorded workflow input/artifact integrity verification passed. This PDF has not been separately visually inspected. Selected reports and the regression log are retained under docs/evidence/shared-lighting; reports retain original run paths and hashes rather than claiming the evidence subset is a complete portable run.

Combined local regression with AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **42 tests passed, no skips**. The previous commit c1da0edbaa5b5cbc2bc2a20c93abd8d9dee05fe8 also completed all four remote GitHub Actions jobs successfully in run 42412285420 (electrical, network, IFC and lighting). That remote result predates this binding change; its updated Windows CI integration has not yet been verified remotely. Full engineering acceptance and the broad project goal remain unfinished.

## IFC/pressure geometry binding milestone

A source-linked synthetic ventilation brief now executes the network_coordination adapter. The model owns the straight duct's 3 m port-centre length, source-backed 0.4 m internal diameter and 2.25 m node elevation; these numbers are omitted from network inputs and derived before the actual fluids calculation. IFC4 is authored/reopened/schema-checked and its saved port coordinates/diameter properties are independently compared with derived network input. Original input hashes and the workflow artifact-integrity check passed. Selected reports, IFC and regression log are retained under docs/evidence/network-binding; this is a selected evidence subset, not a portable complete run directory.

Tests cover derived dimensions without source mutation, duplicate-input rejection, model elongation propagation, endpoint mismatch, missing/oversized internal diameters, connected multi-piece routes, disconnected/reused piece rejection, actual IFC and pressure execution, and detection of a changed diameter in saved IFC. Combined local regression with all installed engine branches enabled: **47 tests passed with no skips**. The network skill passed the host validator; Linux CI is configured to run the new binding tests with BIM/network dependencies, but no remote result for this change is claimed.

The model still uses envelope solids. Circular section and K evidence, junction physical detail, arbitrary routing, clashes, loops, balancing, pump/fan operating point and full professional acceptance remain pending. The broad goal is not complete.

## Source drawing intake milestone

Read-only DXF inventory and isolated AutoCAD DWG export now feed a drawing_intake workflow task. A selected source SHA256 binds boundary handles and an independent LINE dimension. The synthetic millimetre L-shaped boundary gives 18 m2, independently checked as 6*2 + 3*2. Its native DWG was actually created/exported by AutoCAD 2027; original and copied DWG bytes remained unchanged during intake and the derived area stayed 18 m2. Core Console's observed QUIT prompt asks whether to discard changes; the adapter answers yes and verifies the isolated file hash rather than assuming generic save-prompt wording.

Tests cover the nonrectangular area, unit mismatch/unitless handling, stale source selection, open/curved/width-bearing polygons, crossing/nonplanar boundaries, clockwise large-world-coordinate area, nested/unsupported inventory visibility, output/source overlap, workflow source integrity and missing native engine handling. Combined regression with AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **53 tests passed with no skips**. The modified requirements skill passed the host validator. The source-linked DXF workflow and its input/artifact integrity verifier passed. CI now runs the portable example; no remote result for this change is claimed.

Selected native source, exported DXF, selection, inventory, measurements, command log, workflow evidence and regression log are retained under docs/evidence/drawing-intake. Paths in manifests identify original run locations; this subset is not a complete portable run directory. Source-handle/measurement evidence applies to the supplied synthetic fixture only. Nested geometry interpretation, arbitrary DWG fidelity, visual inspection, semantic space inference, existing-base overlay integration and fixed-scale deliverables remain pending. No completed coursework file was used or modified.

## Preserved source base and physical plot scale milestone

The base_overlay adapter now places common electrical devices onto a unit-proven copied source drawing. Supported base geometry, block contents, layer state and INSUNITS are compared after DXF authoring and after actual AutoCAD save/reopen/export. Source DXF and native DWG base routes were both executed on the synthetic L-shaped fixture with three devices. All source hashes stayed unchanged. The final source-quoted native workflow and its artifact-integrity verifier passed; a separate portable workflow also passed.

The A4 landscape model-window plot uses explicit 1:50 scale, not Fit. An independent pypdf graphics-path reader verified the six-metre reference at its expected page location: expected 120 mm, measured 119.9726667 mm, within the supplied 0.2 mm tolerance. Page dimensions were about 297.039 by 209.903 mm. Tests verify matrix stacking and exclusion of nonpainted clipping paths, and reject impossible window/scale settings. AutoCAD's PDF emits a duplicate PageMode dictionary warning; it remains visible in the log. Actual rendering and reference checks passed despite this metadata warning.

Visual inspection exposed text/symbol collisions in initial synthetic placements. A versioned placement/label-offset revision corrected them without editing base entities. The final workflow PDF and the native-DWG-base PDF render to the same SHA256 image bytes; inspected imagery shows all three separate symbols and labels, original text/boundary/block symbol and reference line with margins. The exact final PDF/image hashes and restricted review scope are recorded in docs/evidence/base-overlay/visual-review.json. A limited schematic visual pass does not clear professional title-block, manufacturer, placement, protection or code gates; design_accepted remains false.

Final combined local regression with AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **60 tests passed, no skips**. Overlay tests include source preservation/tamper rejection, metre-to-millimetre rigid transforms, explicit annotation scale, unsupported bases, workflow input tracking, missing sheet engine handling and real native reopen/physical PDF scale. The electrical skill passed the host validator. Portable CI execution was added; no remote result for this commit is claimed. Evidence includes selected native/DXF drawings, PDF, render, verification reports and regression log; reports retain original run paths and do not make the evidence subset a complete portable run.

## Conditional catalogue sizing milestone

The network_design adapter preserves baseline calculations, evaluates every permitted diameter/roughness combination and reruns the chosen feasible network. The synthetic branched-air brief evaluated all 125 combinations, with 18 meeting the unchanged velocity/pressure/continuity checks. Its deliberately undersized baseline failed velocity/pressure and required 734.4568129 Pa against a 300 Pa supply. The minimum supplied material-score result uses MAIN 0.35 m, BR-A 0.20 m and BR-B 0.25 m internal diameters, scores 63 synthetic points and requires 125.5978604 Pa. This choice matches independently calculated per-branch velocity lower bounds; it is not a real product or cost selection.

Independent laminar tests compare each candidate pressure to Hagen-Poiseuille, verify unchanged demand/route/K/targets, deterministic ties, exact enumeration bounds and source preservation. Transitional candidates retain explicit errors; no-feasible workflow tasks fail with their comparison evidence preserved, and changed selected inputs fail artifact-integrity verification. An additional actual CLI infeasibility scenario restricted the air network to its three undersized choices: one candidate, zero feasible, no selected network, exit status 2. Its catalogue and comparison are retained alongside the successful example.

Full local regression with actual AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **67 tests passed with no skips**. The modified network skill passed the host validator. The source-linked design workflow and integrity verification passed; new network CI steps are configured but no remote result for this change is claimed. Selected comparison/CSV/HTML, baseline and selected reports, selected input, no-feasible evidence and regression log are under docs/evidence/network-design. Manifests retain original run paths; this selected subset is not a complete portable run directory.

Search optimality is limited to the explicit finite catalogue, fixed prescribed-demand routes/local K and supported circular tree method. Material score is not money or carbon. Updating outside dimensions and authored BIM, fitting applicability, balancing, operating points and complete professional acceptance remain pending. The broad goal remains active.

## Model-aware sizing and stable IFC revision milestone

The new network_model_design workflow derives baseline network geometry from explicit model port bindings, filters permitted catalogue choices against separately sourced outside envelopes and containing spaces, then authors/reconciles the selected IFC revision. The synthetic example has three supplied choices: C is cheaper but its 2 m outside envelope leaves the containing space, leaving two geometric choices. A is selected at 0.20 m internal / 0.22 m outside diameter with a material score of 3. Its 3 m route endpoints and all unaffected devices remain fixed; the IFC-derived required source total pressure matches the selected sizing result at 61.8273506 Pa. The larger baseline requires 31.7751048 Pa; the objective minimises supplied material score subject to pressure/velocity, not pressure or energy alone.

Source models may now supply an optional canonical project_uuid for stable class/input-ID object and device/port GUIDs. The model revision adapter requires one. Baseline and selected saved IFC objects/ports were independently compared and matched; a separate project namespace generated disjoint device/port IDs. Invalid namespaces and changed saved IDs are rejected. Relationship/representation IDs and byte-identical IFC are outside this stability contract; existing inputs without a namespace keep generated-ID behavior.

Tests cover separate internal/outside dimensions, explicit geometry coverage, preserved sources/endpoints/connections/non-route devices, repeated revision provenance, multi-piece chains and axis permutations, space containment filtering, actual IFC schema/geometry/pressure checks, altered outside-diameter metadata, changed GUIDs and changed workflow IFC bytes. An additional actual CLI run with every outside envelope set to 2 m retained baseline IFC/calculations, rejected all choices, generated no selected model and returned status 2. IFC viewer/visual acceptance is still pending; geometry-engine checks are not a substitute.

Final combined regression with actual AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **73 tests passed, no skips**. The network and IFC skills passed the host validator. The source-linked model-design workflow and its integrity verifier passed. Linux network CI now includes the new tests/example; no remote result for this change is claimed. Baseline/selected IFC, source model/derived network, selected analysis, geometry rejection, identity checks, no-space scenario and regression evidence are retained under docs/evidence/network-model-design. This is a selected subset with original run paths, not a complete portable run directory.

The bridge uses fixed axis-aligned bounding envelopes and stable endpoints. It does not produce detailed circular walls, junction/fitting geometry, automatic rerouting, physical clearance/clash acceptance or operating-point/code approval. The broad project goal remains active.

## Explicit straight circular wall milestone

IFC authoring now accepts an explicit mixed scope and straight circular wall body flag for pipes/ducts with separately sourced inner/outside diameters. It writes native IFC4 IfcCircleHollowProfileDef/IfcExtrudedAreaSolid bodies, not relabelled boxes. Input minimum-corner bounds remain canonical; native body/port frames are independently set from the geometric axis. Unmarked equipment remains envelopes.

Actual saved IFC tests cover all world axes, pipes and ducts, reversed flow/end ports, source preservation and changed native profile/diameter metadata rejection. Reopened hollow radius/thickness/depth and diameter metadata match source; mesh edge orientation, vertex links, connectedness and Euler characteristic zero verify one closed wall boundary with a through bore. Signed triangle volume is independently compared with the annular-cylinder formula. QA uses 1e-5 m linear and 0.02 angular mesh deflection, 2e-5 m bounds tolerance and 0.001 relative volume tolerance; these are not fabrication tolerances.

The synthetic circular network workflow generated baseline and resized IFC, retained endpoint/object/port identities, rejected the oversized choice and reconciled selected pressure at 61.8273506 Pa. Baseline 0.50/0.40 m diameters and 3 m length give analytic wall volume 0.2120575041 m3 versus mesh 0.2120539775 m3. Selected 0.22/0.20 m diameters give analytic 0.01979203372 m3 versus mesh 0.01979170457 m3. Both relative volume errors are about 1.66305e-5, below the stated tolerance. Circular port outward axes passed; no material mass/strength/thermal property is inferred.

Final combined local regression with AutoCAD, EnergyPlus, OCR, IFC, network and Radiance enabled: **78 tests passed, no skips**. The updated IFC skill passed the host validator. The source-linked circular workflow and its input/artifact integrity verifier passed. IFC/network CI steps were added; no remote result for this change is claimed. Selected baseline/updated IFC, geometry/schema/pressure reports, selected input, workflow and regression evidence are under docs/evidence/circular-network. Reports retain original run paths; this is not a complete portable run directory.

BIM-viewer visual acceptance, bends/tees/reducers, manufacturer/product and material detail, insulation/supports, clearance/clashes and complete engineering acceptance remain pending. Analytic straight walls are a geometry capability, not full MEP design acceptance. The broad goal remains active.

## Saved IFC clash and clearance milestone

The new ifc_clash adapter reads saved IFC, validates unit/identity and geometry coverage, checks triangle intersections/clearances and adds Manifold3D 3.5.4 double-precision closed-mesh Boolean overlaps. Independent aligned unit cubes with 0.2 m overlap exposed a miss in the installed triangle interface; Mesh64 correctly measured about 0.2 m3. Full containment measured 0.008 m3 despite no nearby surface violation. A separate 20 mm gap fails a 50 mm policy, including a millimetre-native IFC normalisation test. A small object inside a hollow tube's empty bore is not falsely classified by the overlapping boxes.

Tests also exercise rotated tessellated geometry, coincident reverse-flow tubes, declared contacts that cannot waive overlaps, missing representation coverage, policy validation, sorted issue identities/witness associations, generated-IFC workflow dependency resolution and artifact tamper detection. The contact rule requires real connected SOURCE/SINK port GUIDs, coincident placements and a sourced witness region. It remains a pair minimum-clearance exception, so other-zone clearance and physical connector compatibility are explicitly pending.

The synthetic two-task workflow selected/authored the circular model then checked the saved IFC. All three physical objects were loaded; no intersection or unexcepted clearance pair was found, and two intended end-face contacts were recorded with their limited exception scope. Source and task-artifact integrity verification passed. An additional real CLI overlap case returned status 2 and retained its failure report. Negative overlap/clearance/containment source IFC and numeric reports are retained under docs/evidence/ifc-clash alongside the positive workflow, runtime/licence provenance and regression log. The evidence folder is a selected subset with original run paths, not a complete portable run directory.

Final local regression with AutoCAD, EnergyPlus, OCR, IFC, network, Radiance and Manifold enabled: **87 tests passed, no skips**. Optional `clash` installation and both modified skills were validated; Linux IFC/network CI is configured but no remote result for this change is claimed. Source IFC files remain unchanged. Mesh/volume tolerances, unresolved input/product/insulation fidelity, contact-exempt non-interface zones and BIM-viewer/complete engineering acceptance remain visible. The broad project goal stays active.

## Isolated regression and native drawing checks

The Windows Python 3.12 full-suite run at `9f28f31` collected 2,025 tests
and finished with 1,809 passed, 216 skipped and 862 passing subtests. It used
an isolated checkout and explicitly supplied the pandapower worker and Graphviz.
The result applies to that commit and its selected host capabilities.

The targeted run at `bcb872a` passed 91 tests and 52 subtests without skips
with `BSA_TEST_AUTOCAD=1` and pytest unraisable warnings treated as errors.
It covered HVAC connection fault controls and report replay, DXF source and
schedule integration, native DWG source export, EnergyPlus setup recovery,
saved IFC drawings, and Revit request, bundle and revision contracts. Revit
native creation and reopening remain pending.
