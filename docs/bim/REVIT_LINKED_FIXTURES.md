# Revit linked fixture inventory and Hydro Designer handoff

The adapter reads plumbing fixture instances and placed rooms from explicitly selected direct Revit links. The offline exporter joins the inventory to a supplied classification basis and writes the `pontos_consumo.json` input expected by Hydro Designer. The inventory code uses no Revit transaction. The handoff carries source and file identities, room and level IDs, link-local positions, and transformed host positions.

## Capture and export

In a pyRevit Python context that can load the Revit API, call [`inventory(doc, expected_saved_path, link_unique_ids)`](../../scripts/revit_linked_fixture_inventory.py). The caller serializes its returned dictionary to a project input JSON file. Supply the exact absolute saved path of the active project and the UniqueIds of the selected link instances. The reader requires saved, unmodified local documents with readable RVT bytes and rejects unloaded or non-link selections. It enumerates the plumbing fixtures in the selected architectural links. Use the linked model that actually owns the fixture elements. Rooms from other links or nested links, cloud and unsaved models, inaccessible linked files and fixtures without usable room/location evidence remain outside this scope.

The inventory records the source document byte hash, link occurrence UniqueId, transform origin in millimetres and dimensionless basis vectors, plus room candidates observed in link space. The exporter transforms positions into host-internal millimetres. If a fixture point falls in multiple rooms, including phase or option overlaps, or the fixture and room have mismatched levels, the exporter returns a pending record. It requires confirmation from the source before export. Byte hashes bind the files observed at capture. The offline step can verify the inventory and classification source files it receives, while native document state must be checked in the Revit session.

Provide a classification basis with schema `bsa-revit-fixture-basis/1`. For each linked source model hash and fixture type UniqueId, supply the upstream type key, description, flow in L/s, fixture weight, minimum pressure in kPa, drainage UHC and a precise source reference. Supply the source document SHA-256 and project coefficient. For an accessory, explicitly declare the parent type, source reference and a project-supported proximity tolerance in millimetres. An accessory groups only with its observed direct `SuperComponent`, with matching room and level evidence and within that tolerance in 3D. Independent fixtures remain separate at any distance. Stable IDs include the link occurrence. Equal room names get distinct labels because upstream M2 groups by name. Distinct placements of the same link model are retained. Repeated occurrences at the same host transform are rejected.

Set the host's `BSA_PROJECT_ROOT` to an existing local project folder to work outside the repository. The module accepts explicit paths to inventory, basis, source and a new output. A completely offline example uses the [synthetic inventory and basis](../../examples/revit-linked-fixtures/).

```powershell
python -m bsa.revit_linked_fixtures `
  --inventory examples/revit-linked-fixtures/inventory.json `
  --basis examples/revit-linked-fixtures/basis.json `
  --source examples/revit-linked-fixtures/source.txt `
  --out runs/pontos_consumo.json
```

The output parent directory must exist. A pending result is printed to stdout and exits with status 2. The module creates no upstream input in that case because the upstream calculation skips pending rows. Complete output is exclusive-create. To run upstream M2 in a dedicated synthetic project, direct the clean output to that project's new `data/pontos_consumo.json` and supply its matching configuration and independently verified tables. This adapter does not run or install the upstream package.

## Reuse decisions

The reference is [Thayna Barreiro's Revit Hydro Designer at c08b5a0f12e40110e230338fce3e55c6781f302b](https://github.com/Thaynabarreiro/revit-hydro-designer/tree/c08b5a0f12e40110e230338fce3e55c6781f302b), distributed with the [MIT license](https://github.com/Thaynabarreiro/revit-hydro-designer/blob/c08b5a0f12e40110e230338fce3e55c6781f302b/LICENSE). BSA implements its own bounded collector and exporter. The collector reuses the field conventions and linked-document workflow. The separate BSA cold-water calculation ships the pinned MIT script and optional catalogue.

| Stage | Review and reuse decision |
| --- | --- |
| M0 native audit | Template, routing and warning inventory are useful patterns. BSA keeps its own native inventory and active-path checks. |
| M1 reader | Upstream reads rooms from the first linked model with rooms and fixture instances from the active document. Its XY proximity and room-name clustering merged separate fixtures 600 mm apart and fixtures 3 m apart vertically in homonymous rooms. Input order changed the cluster count. This adapter preserves the handoff schema and substitutes explicit linked instances, room IDs, model hashes and confirmed parent evidence. |
| Cold water M2–M4 | Public snapshot and example settings replayed 900 L/day, a 2,000 L tank option, 0.704 L/s and a 3.0 m³/h meter. Example configuration selected DN25, while the README states DN20. BSA executes the pinned cold-water estimator with an explicit catalogue and guards against out-of-range tank, pipe and meter selections. |
| Other sizing stages | Offline hot-water, drainage, rain, treatment and pump scripts ran. The rain and site treatment examples use fixed defaults. An overrange demand requiring 4.69 CV fell back to a 0.25 CV pump. Use BSA's source-bound network and pump-curve interfaces. |
| M5–M7 native placement, routing and sheets | Read-only source review. Main M6 clears pipe and fitting categories across the active model, commits in stages and attempts to save. The sanitary helper collapsed both vertical test spans to zero length. Family placement and actual Revit sheet export require independent host tests. |
| M8/M9 reports and pressure | HTML generation ran offline. The cold pressure routine rebuilt a single coordinate-ordered spine from fixture positions and omitted connector relationships. A two-sided model produced synthetic lengths of 1 m and 3 m for independent 1 m and 2 m branches. The hot calculation understated the test loss by a factor of 10⁹ for its stated SI coefficient. Keep BSA's source-bound pressure workflow. |
| M10 writeback / dev bridge | Positional writes and automatic dialog responses carry active-document risk. The development bridge can run submitted code in the host. Neither enters this integration. |

## Executed checks and native coverage

- Tests cover rotated and translated links, same-name rooms on different levels, two independent same-room fixtures, an accessory tied to its parent, ambiguous room candidates, misplaced accessories, duplicate link poses, nonfinite input, source hash changes, and output preservation.
- The committed synthetic sample was exported through the public module entry point and consumed by the pinned upstream cold-water, hot-water and sanitary sizing scripts in an isolated local copy. The cold script needed the minimal Python 2 compatibility name `unicode=str` under CPython. Observed 3 fixture points in 2 distinct rooms, aggregate 3 UHC, aggregate weight 0.90, and cold design flow 0.2846049894 L/s. The archived output SHA-256 was `98b4c140964f502e434410f62cf558dcc2fd6a104d68eba7fa462aec9fcacf1b`.
- The live collector's active-path and dirty-document guards were checked offline. It has not been executed in native Revit on a saved linked project. No host files, Revit models, calculation approvals or confirmed statutory rules are part of these measurements. The next native check requires a dedicated saved Revit copy with selected links, two homonymous rooms on different levels, and a real shared nested accessory. Compare independent native IDs, transforms and room assignment before accepting the capture as host-verified.

Pass the exported points, project sizing settings and the same classification basis to the [cold-water estimator](../water/HYDRO_COLD_WATER.md).
