# Room and HVAC case retrieval

Start with the HVAC profile of `Setup.cmd`. Use the installed `bsa` command in
the selected project. If working outside the source tree, the host sets
`BSA_PROJECT_ROOT` to an existing absolute project directory. CLI paths below
are relative to the current directory. Use fresh output folders.

## Two public buildings

From the extracted Windows package, expose its private commands for this
PowerShell session. This example uses the package's default project.

```powershell
$env:Path = "$PWD\.bsa\venv\Scripts;$env:Path"
```

```powershell
bsa knowledge case-sample esplan-architecture --out runs/library/esplan
bsa knowledge case-sample clinic-hvac --out runs/library/clinic-hvac
bsa knowledge case-verify runs/library/clinic-hvac
bsa knowledge case-find runs/library --target runs/library/esplan --room 119 --scope air
```

In this two-case library, the Estonian corridor selects three Clinic rooms.
The first is 1EC1. Its three terminals include one supply and two returns.
Use the room UID returned by the search to see them and a member UID for its
direct port neighbours.

```powershell
bsa knowledge case-inspect runs/library/clinic-hvac --section terminals --uid 1ApixdShTADgzYQQNPEoMq
bsa knowledge case-inspect runs/library/clinic-hvac --section edges --uid 2mEJjBcIX1YQdA7f2wXh6C
bsa knowledge case-find runs/library --target runs/library/esplan --room 119 --scope supply
```

The last query should return `no_eligible_reference`. The IFC does not establish
the flow units or reciprocal native contact needed for that scope. Searches work
offline after indexing. The public downloads are opt-in and checked against the
[registered SHA-256s and credits](../../src/bsa/knowledge/case_samples.py).
Other keys are `clinic-architecture`, `duplex-architecture` and `duplex-mep`.

### Check the results

```powershell
python benchmarks/model-cases/check.py --library runs/library --stdio --out runs/case-review.json
```

The [public run](../../docs/evidence/model-case-install.json) checks both
scopes, the two room identities, prism volumes divided by height, direct IFC
containment, the three terminal IDs and agreement between CLI and MCP.
Both geometry paths read the same IFC with IfcOpenShell. Only the area
calculation is independent. The numbers are specific to the pinned models.

The [local ten-case run](../../docs/evidence/model-case-library.json) uses
the same command with a separate library. It adds the other three public
keys as folder names and these five licensed RVT observations. Only the
architectural target and its own HVAC file share the Snowdon project key.

| Folder | Input | Project key |
|---|---|---|
| blind | Snowdon Towers Sample Architectural | snowdon |
| snow | Snowdon Towers Sample HVAC with architectural link | snowdon |
| gold | [Golden Nugget MEP and link](../issued-revision/golden-nugget.json) | golden-nugget |
| jp | Autodesk サンプル設備 with サンプル意匠 | jp-office |
| sales | BSA-issued Sales Office HVAC and Link Model 2024 | sales-office |

Each RVT case requires local authorisation and the appropriate linked models.
Use the recorded input hashes to confirm identical copies. The sales-office
issue is local. Only the two-building test requires no host files. These
checks cover expected hits and exclusions in fixed examples. They do not
measure the percentage of better designs on unseen projects.

## Local models

```powershell
bsa knowledge case-extract inputs/architecture.ifc --project tower --rights local-authorized --source "Authorised design team export" --out runs/library/tower-architecture
$hosts = (Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json).floor_hosts
bsa knowledge case-extract inputs/HVAC.rvt --architecture inputs/Architecture.rvt --revit $hosts.revit --runner $hosts.runner --project tower --rights local-authorized --source "Authorised linked HVAC project" --out runs/library/tower-air
bsa knowledge case-inspect runs/library/tower-air --section rooms --limit 20 --offset 0
bsa knowledge case-inspect runs/library/tower-air --section sheets
```

Use a licensed Revit with the floor host setup for RVT. Select one loaded
architectural link, or omit it to read rooms from the host. BSA checks the
link bytes, transforms boundaries into host coordinates, and closes its own
reader. Supply the same stable project key for all related files, including
revisions and re-exports. Exact source overlap, common room IDs, IFC project
IDs and pinned sample families provide extra exclusions. A completely re-keyed
copy with regenerated identifiers still depends on the declared project key.
Avoid populating the reference library with multiple revisions of one design.

The equivalent MCP operations are `bsa_load_public_model_case`,
`bsa_extract_model_case`, `bsa_verify_model_case`, `bsa_inspect_model_case`
and `bsa_find_model_cases`. Use project-relative paths in the MCP session.
The library is a directory of case directories. Each includes copies of
the source, derived room and network records and a final `case.json` receipt.
Keep the entire folder private. Verification compares local bytes and records
with the receipt. It provides integrity checking, not authentication of an
untrusted producer. Rebuild changed cases in new directories.

## How to use a result

Use `bsa knowledge case-audit runs/library/clinic-hvac` (MCP
`bsa_audit_model_case`) and `case-inspect runs/library/clinic-hvac --section exceptions`
to follow individual unassigned terminals. The audit reports the nearest
vertical gaps at the actual XY, all competing room UIDs or the original IFC
containers. Do not infer the served space from distance alone.

### Reviewed native references

Use a saved [air design capture and reviewed brief](../../.agents/skills/mep-delivery-check/references/air-design.md).
The following command replays the engineering checks before publishing a
private case. Keep both source RVTs, the reopened observation and the JSON
files referenced by the brief under the selected workspace.

```powershell
bsa knowledge case-admit runs/capture --brief benchmarks/floor-network/air-review.json --out runs/library/sales --project sales-office --source "Local issue of the Autodesk training model"
bsa knowledge case-audit runs/library/sales
```

`bsa_admit_air_case` exposes the same operation through MCP. Use
`case-find --scope reviewed` for the admitted rooms only. The review requires
complete downstream coverage, positive duties, reciprocal connections,
source-bound equipment access and native critical sections. It uses the
full work order as a single decision. A failed or pending check returns
CLI exit 2, with findings and no case. A pass applies to the rooms and
scope in the reviewed brief. All other rooms remain ordinary observations.
Copies of the brief, referenced JSON, RVTs and observation are retained
locally. Verification replays the review on each use. Keep each approved
revision in its own folder. Hashes detect drift within a trusted workspace.
The pressure and length figures refer to the reviewed network as a whole.

* `rooms` requires comparable geometry and use. `air` also requires an
  associated air terminal. `supply` requires at least one supply terminal
  with positive observed flow and reciprocal native contact. Those three
  scopes do not trace the route to a named source. The `reviewed` scope
  checks the upstream handoff specified in the source review.
* Default area ratios range from 0.5 to 2. Use a room UID for repeated
  numbers. Explicit multilingual room-use aliases and matching residual
  names are heuristics. Within the filtered set, rank by smaller/larger
  area (50%), smaller/larger height (25%) and normalised BM25Plus room
  name (25%). Scores depend on the candidates. They are not quality grades.
* IFC uses a projected mesh and Z span with direct spatial containment.
  Revit uses project room boundaries, unbounded height and a unique
  insertion-point match. Neither height establishes available plenum depth.
  A room may contain a terminal serving another space. Check the source
  before adapting positions, sizes or equipment types. An unknown flow is
  left blank. A sum covers only observed, associated supply terminals.
* Verify target loads, air distribution, noise, access, headroom, pressure
  and system continuity against the new brief and reopened deliverables.
  Use references for comparison only. No automatic model edit follows a hit.

## Compare a native design with and without references

The public Sales Office issuer looks under `BSA_PROJECT_ROOT/library/`
or under `runs/library/` in the installation if no project root is set.
A supplied `--library` takes precedence. The general
`bsa coordination floor-plan` entry accepts `--library` with `--project`.
Use an explicit placement separately. Its fixed positions cannot be replaced
by a precedent. For a different room vocabulary, the local floor brief can
supply `layout_rules` containing `uses` keyed by room number and an explicit
`basis`. The public exercise assumes office use for Sales 010 and 011 for
the purpose of geometric comparisons only.

`case-find --scope layout` checks two horizontal supply bodies within the
same projected room, their height, separation and direct port evidence.
IFC is eligible for geometry only. A native pair needs a replayed air
review. A case with missing space evidence or an unclear supply pair
cannot supply a pattern. See `case-audit` for counts by grade or reason.

Only relative XY is transferred. The planner tests direct scaling, a fit
along the actual available trunk, and a reflection to the other side.
It screens face footprints, projected door zones, opposing runouts,
takeoff spacing, room corners and total transverse reach. The routing
reserve uses the 400 mm approach required by this native author, the
trunk half-width and the target neck diameter. The fitted version adds a
neck radius for the straight stub. The square centred on each door is a
graphic precaution with the door width as its side. Neither screening rule
is a statutory clearance. The planner keeps the original when no candidate
reduces reach while preserving outlet separation and the maximum corner
distance. Those two distances cannot establish air distribution performance.

The author checks saved outlet positions and sections, performs the
existing source-bound design review and corrects supported service-gap
failures. Whole-floor notes reserve space using the measured HVAC bounds
and door zones. After AutoCAD reopens the DWG the exported text frames
are tested again. Inspect actual plots for legibility and door arcs.

### Local replay on activated Windows hosts

Run in an extracted package with the private commands on PATH as above.
Use a fresh `runs/air-study`. With no `--models` the control stages the
pinned Autodesk source. Both runs start with its original HVAC and link
hashes. The baseline capture in the library is a deliberate same-building
exclusion control. The only required independent reference is the public
Clinic file. The recorded trial also included the remaining model inventory.

```powershell
$r = 'runs/air-study'
$h = (Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json).floor_hosts
$app = @('--revit',$h.revit,'--runner',$h.runner)
$hostsForIssue = $app + @('--autocad',$h.autocad)
bsa coordination issue-office --out "$r/control" --without-cases @hostsForIssue
bsa coordination capture-air-design "$r/control/model/M04_01_2024_001.rvt" "$r/control/model/Link Model 2024.rvt" --out "$r/control-capture" @app
bsa knowledge case-admit "$r/control-capture" --brief benchmarks/floor-network/air-review.json --out "$r/library/sales" --project sales-office --source "Autodesk training model, local design"
bsa knowledge case-sample clinic-hvac --out "$r/library/clinic-hvac"
bsa coordination issue-office --out "$r/issued" --library "$r/library" @hostsForIssue
bsa coordination capture-air-design "$r/issued/model/M04_01_2024_001.rvt" "$r/issued/model/Link Model 2024.rvt" --out "$r/issued-capture" @app
bsa coordination capture-air-design "$r/issued/whole-storey/model/M04_01_2024_001 - Issue.rvt" "$r/issued/whole-storey/model/Link Model 2024.rvt" --out "$r/issued-sheets-capture" @app
python benchmarks/model-cases/check_design.py $r --out "$r/comparison.json"
bsa knowledge case-admit "$r/issued-sheets-capture" --brief benchmarks/floor-network/air-review.json --out "$r/approved/sales" --project sales-office --source "Sales Office final issue, private benchmark"
bsa knowledge case-verify "$r/approved/sales"
bsa knowledge case-audit "$r/approved/sales"
```

The MCP equivalents are `bsa_issue_public_vav_floor` with `without_cases`
or `library`, `bsa_capture_air_design`, `bsa_admit_air_case` and
`bsa_load_public_model_case`. Keep both plot directories with their native
exports. Inspect `reviewed-plan.json`, `initial-review.json`,
`corrections.json`, `final-review.json` and `case-readback.json` in the
assisted run. The detailed DWG is bound to the branch model. The plan
and schedule DWGs come from the separately saved sheet-bearing model.
The last three commands replay the air review on that model. Keep its
approved copy separate from the input library to avoid duplicate examples.

### Recorded acceptance

The [admission trials](../../docs/evidence/model-case-qualification.json)
cover the baseline, physical disconnect, equal-total duty swap, missing
service requirement and inadequate service space. Recreate the controls
with the [floor-network procedure](../floor-network/README.md). Run
`check_admission.py` after the independent verification step. The script
compares CLI and MCP findings and checks that failed or pending attempts
leave no published case directory.

The [paired run](../../docs/evidence/model-case-design.json) uses the
same Autodesk host, link, assignment and family mapping for both issues.
The comparison tests the effect of enabling BSA references. It does not
measure stock Codex performance. On both runs 38 scoped checks passed.

| Reopened evidence | Without cases | With cases |
| --- | ---: | ---: |
| Sales 010 and 011 outlet duties in L/s | 45, 55 and 50, 60 | 45, 55 and 50, 60 |
| Ten duct lengths in total, m | 11.837513 | 11.069699 |
| Native elbows | 0 | 0 |
| Critical drop recorded by Revit, Pa | 79.474000 | 79.472501 |
| VAV bottom gap in both rooms, mm | 77.1625 | 77.1625 |
| Reciprocal physical links | 20 | 20 |
| Editable detail dimensions | 8 | 8 |
| Floor plan notes and schedule cells | 22 and 228 | 22 and 228 |

The reference was Clinic HVAC 2D11. Direct scaling failed both takeoff
checks. Fitting to the actual discharge and reflecting the pair in 010
cleared a door arc visible in the control. The 0.767814 m reduction applies
only to those two branches. The endpoint positions changed. These trials
provide no fixed-station pressure ranking or evidence of energy savings.
The automatic 47 mm correction met this exercise's 76.2 mm vertical target.
The reference exercise does not cover central plant, full access, comfort,
acoustics, code compliance or the design of the other fourteen rooms.

## Data credits

© Esplan, [Esplan](http://www.esplan.ee/en). BSI (2020) “Medical-Dental
Test Files,” buildingSMART International. BSI (2020) “Duplex Apartment
Test Files,” buildingSMART International. [Original IFC collection](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
BSA derives geometry, relationships, counts and search results. The source IFCs
remain unchanged. Autodesk samples and local project files stay on the host.
See [source reuse decisions](../../docs/REUSE_SURVEY.md).
