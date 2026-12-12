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
  with positive observed flow and reciprocal native contact. No scope
  certifies a route to the supply source. A group can span multiple circuits.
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

## Data credits

© Esplan, [Esplan](http://www.esplan.ee/en). BSI (2020) “Medical-Dental
Test Files,” buildingSMART International. BSI (2020) “Duplex Apartment
Test Files,” buildingSMART International. [Original IFC collection](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
BSA derives geometry, relationships, counts and search results. The source IFCs
remain unchanged. Autodesk samples and local project files stay on the host.
See [source reuse decisions](../../docs/REUSE_SURVEY.md).
