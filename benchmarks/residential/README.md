# Residential air distribution

This is a bounded preliminary coordination exercise for the primary L1 of Autodesk's
Pacific Continental Residence Sample, an installed Revit 2027 teaching project. A locally licensed
English metric mechanical template is required. The building and template are identified by their
SHA-256 in [order.json](order.json). They stay on the operator's machine. Use the same folder for
the two mechanical issues and Building.rvt to keep the link intact.

## Repeat with Setup

Run Setup.cmd in a fresh source package on a Windows machine with the two hosts installed.
Run the following from that package in PowerShell. Use a fresh output path for each run.

```powershell
$python = ".\.bsa\venv\Scripts\python.exe"
$hosts = (Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json).floor_hosts
$order = "benchmarks/residential/order.json"
$brief = Get-Content $order -Raw | ConvertFrom-Json
$job = "runs/Residence"
New-Item -ItemType Directory $job -ErrorAction Stop
Copy-Item -LiteralPath (Join-Path (Split-Path $hosts.revit) "Samples/Pacific Continental Residence Sample.rvt") -Destination "$job/Source.rvt"
& $python -m bsa.cli coordination survey-air "$job/Source.rvt" --level $brief.level --family $brief.family --out "$job/input" --revit $hosts.revit --runner $hosts.runner
& $python -m bsa.cli coordination issue-residential "$job/input/floor.json" $order --out "$job/issue"
& $python benchmarks/residential/grade.py "$job/input/floor.json" "$job/issue"
```

The matching MCP calls are `bsa_survey_air_floor` and `bsa_issue_residential_air`. To review the
design alone use `bsa coordination design-air FLOOR BRIEF --out PLAN`. Supplying that plan with
`--proposal PLAN` runs the common operator for a planning comparison without creating a library case.
A normal automatic issue also reopens an independent copy in a second process. It indexes the result
under `issue/library/changed` for local inspection and search. A valid hash or complete physical path
does not qualify an example for design transfer. The central grille sits on the room boundary.

## Reading the evidence

* `plan.json` records load basis, nominal family parameters, eligible references, rejected routes,
  initial selection and subsequent local search. The objective weights total centreline length, trial
  pressure and maximum sampled boundary distance equally after normalisation. Check both issues.
  Local moves must preserve each direct zone's boundary coverage in both issues.
* `Air.rvt` and `Revised.rvt` contain the linked architecture, a native supply tree, a low central
  return, an editable dimension and sheet M-101 with the plan, section, schematic and live schedule.
  Text notes are refreshed by the explicit revision operation. Unrelated later edits made outside the
  operation do not automatically relabel text. This is a single-offset layout with a specified
  recirculation topology and an exercise-specific drawing frame.
* `base.json` and `changed.json` record the two closed and reopened states. `issue.json` binds
  the outputs, port paths, actual intersection volumes, section sums and nominal alternatives.
  `Performance.pdf` separates the host pressure calculation from the trial assumptions.
  Inspect both `*-reopen/plot.pdf` files from AutoCAD. The operator leaves visual sign-off separate.
* The independent grade imports no BSA modules. It derives duties from Revit areas, traverses
  reciprocal connections, checks a physical disconnection, an equal-total redistribution and a
  stale label in memory, and reads the DXF exported from each reopened DWG, plot and report.
  Scope excludes weather-based peak simulation, outdoor air, exhaust sizing, room transfer capacity,
  comfort, noise, costs, full access checks, opening construction and fire approval.

## Paired planning protocol

Use [the same prompt](work-order.md) and input copies in two fresh external directories.
`paired.py --work DIR --inventory FLOOR --python PY --codex EXE --arm stock` uses an isolated
Python with NumPy and Shapely and no BSA. Repeat with another directory, installed BSA Python
and `--arm bsa`. Both runs use the same model, no web, ephemeral workspace-write sessions and
a 1,500 s time limit. The BSA arm gets tool-discovery instructions. Copy only the data file
plan.json from each output into the project. Use each as `--proposal` and run grade.py as above.
Planning time excludes survey, common native authoring, plots, and operator grading. Neither an
independent stock drafting test nor a general performance estimate follows from this comparison.

## Clean MCP replay and failure fixtures

After building a source archive with `scripts/build_candidate.py` and verifying it with
`benchmarks/whole-floor/clean_release.py`, pass its fresh output folder to the test driver.
Use the installed Python and the driver from this checkout. This uses the installed runtime,
host paths and local user profile. The operator invokes the three scoped tools through stdio
and compares the plan-only response with the automatic issue. No desktop automation is required.

```powershell
$clean = Join-Path $HOME "bsa-residence-clean"
& "$clean/BSA/.bsa/venv/Scripts/python.exe" benchmarks/residential/replay.py $clean
```

For a separate negative test in the source workspace, use the already verified automatic issue
and the same Revit host and runner from the Setup instructions.

```powershell
& $python benchmarks/residential/faults.py "$job/issue" "$job/negative" $hosts.revit $hosts.runner
```

The fixture builder verifies hashes, copies the original design and creates two new files. It
disconnects one terminal in the first and redistributes 2 L/s between two bedrooms in the second.
Both files are saved, closed and reopened. The expected failures and observed IDs are in
`negative.json`. The original files are checked against their initial hashes after the run.
