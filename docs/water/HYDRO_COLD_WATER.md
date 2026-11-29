# Residential cold-water estimate from a reviewed fixture inventory

From the BSA checkout with the project selected via BSA_PROJECT_ROOT, run:

    bsa hydro-cold-water pontos_consumo.json config_projeto.json --catalogue upstream --basis "Project design assumptions, section 4"

Use absolute paths if calling outside the project directory. Supply a JSON file instead of `upstream` for a reviewed project-specific catalogue with the same fields. The explicit upstream option selects illustrative Brazilian fixture data. The project engineer must establish its applicability. STDOUT is a single JSON report containing input fingerprints, fixture IDs, totals, room branches, tank, meter, calculation steps and the pinned engine revision. The calculation uses a unique staging directory inside the selected workspace and removes it on exit. Originals are preserved.

The input inventory uses M1 field names. Each fixture needs a stable id, room (ambiente), type (tipo_peca), weight (peso) and minimum pressure (pressao_min_kpa) consistent with the catalogue. Include the room list (ambientes) and resolve outstanding classifications first. The configuration supplies the occupancy rule, per-capita demand, storage days and tank options, weighted-flow coefficient, maximum velocity, pipe sizes, meter capacities, and any room-specific complementary fixture counts. See the [upstream example configuration](https://github.com/Thaynabarreiro/revit-hydro-designer/blob/c08b5a0f12e40110e230338fce3e55c6781f302b/data/config_projeto.example.json) and [executable two-room control](../../tests/test_hydro_estimate.py).

The BSA check compares calculated demand against catalogue limits before releasing an estimate. Pipe velocity uses the listed diameter as the bore. Verify manufacturer internal dimensions before construction selection. The static-head figure excludes pipe and fitting losses. Native Revit geometry, residual pressure and jurisdictional compliance require separate evidence.

For a [linked Revit fixture export](../bim/REVIT_LINKED_FIXTURES.md), pass the same classification basis JSON as `--catalogue`. BSA reads its hydraulic properties directly and checks the basis hash and design coefficient. Distinct family types mapping to one fixture kind must have compatible hydraulic properties.
