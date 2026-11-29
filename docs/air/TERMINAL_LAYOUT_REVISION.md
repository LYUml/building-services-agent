# Planar terminal layout revision

Use `bsa delivery revise-terminal-layout` to update a bound supply drawing,
recalculate its duct schedule, and create a native DWG and scaled PDF in one run.

```powershell
bsa delivery revise-terminal-layout runs/project/source.dxf `
  --old-allocation runs/project/old-allocation.json --new-allocation runs/project/new-allocation.json `
  --duct-project runs/project/ducts.json --binding runs/project/binding.json `
  --settings runs/project/revision-settings.json --native-settings runs/project/native-settings.json `
  --out runs/project/terminal-delivery --autocad 'C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe'
```

This entry accepts an explicitly bound planar single-line DXF. Its rigid
centrelines and straight flex runs are modelspace LINE, VAV symbols are
CIRCLE, terminal panels are closed rectangular LWPOLYLINE, and IDs and schedule
cells are TEXT. For a DWG, retain the original and use `bsa autocad-source run`
with `--autocad` to independently export the drawing. The intake's saved
`upstream-input.dxf` can be used as the binding source. A legacy drawing with
other representations or missing entity bindings needs further preparation.

## Prefill bindings from a supported saved drawing

Run the same CLI in read-only preparation mode with the original allocation,
duct project and independently confirmed drawing interpretation.

```powershell
bsa delivery revise-terminal-layout runs/project/source.dxf `
  --old-allocation runs/project/old-allocation.json --duct-project runs/project/ducts.json `
  --prepare-bindings runs/project/preparation.json --out runs/project/prepared-bindings
```

For the two-branch development fixture, `preparation.json` has the following
shape. Use the actual project's layers, node locations and schedule grid.

```json
{
  "basis": "Confirmed duct ports and schedule layout from the issued drawing package",
  "layers": {"supply": "duct", "vav": "vav", "terminal": "terminal", "flex": "flex"},
  "nodes_m": {"R": [0, 0, 0], "VA": [1, 1, 0], "VB": [1, -1, 0]},
  "label_layer": "0",
  "label_tolerance_m": 0.3,
  "schedule": {
    "layer": "DUCT-TABLE",
    "column_bounds_m": [3.2, 4, 4.8, 5.65, 6.5, 7],
    "y_bounds_m": [0.3, 0.8],
    "row_tolerance_m": 0.04
  }
}
```

Confirm the schedule's five left-to-right column meanings (section ID, flow,
dimensions, velocity and friction) on the source before supplying its six
world-X boundaries. Rows are anchored by exact section IDs in the first
column. Each cell needs a unique horizontal TEXT anchor within the declared
row tolerance and Y range. The existing cell strings are copied as readback
preconditions. The duct sizing stage still calculates the updated values.
Omit `schedule` if the grid is unconfirmed. Exact section-ID text is retained
as candidate evidence, with the grid left pending. AutoCAD `ACAD_TABLE`
objects require explicit conversion to the supported TEXT representation.

The tool accepts a centreline only when both source endpoints correspond and
the match is unique. For terminal labels it checks exact ID text on the
declared layer and proximity to the original terminal centre. It independently
checks the saved rigid and flex connectivity before emitting the two existing
input files. Pass the generated `binding.json` and `revision-settings.json`
as `--binding` and `--settings` in the delivery command above. Preparation uses
a new directory. If any decision is unresolved, it exits 2 and writes
`binding-review.json` with the candidates and reasons. Existing bindings are
preserved. Confirm unresolved items against the source before trying again.

## Resume the next revision in the same project

With the project selected by the host through `BSA_PROJECT_ROOT`, keep the
prior delivery, preparation output and interpretation. After inspecting the
exact delivered PDF, record the visual review for drafting reuse.

```powershell
bsa delivery approve-terminal-handoff previous/delivery/terminal-delivery.json `
  --preparation previous/bindings/binding-review.json `
  --interpretation previous/preparation.json --reviewer 'Plot reviewer' --out previous/accepted.json
```

The approval binds the existing native delivery, reviewed PDF, matched
binding files and source interpretation by SHA-256. It records the named
reviewer's visual review and the scope of drafting reuse. Engineering
acceptance for the next revision remains separate.

Supply the new DWG, its current allocation and current duct project. For
this mode, `current-basis.json` contains exactly a new `basis` and independently
confirmed `nodes_m` for the current tree. The new allocation, native settings
and any optional airflow source are still supplied at delivery time.

```powershell
bsa delivery revise-terminal-layout current/source.dwg `
  --old-allocation current/old-allocation.json --duct-project current/ducts.json `
  --prepare-bindings current/current-basis.json --resume-from previous/accepted.json `
  --out current/handoff --autocad 'C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe'
```

The handoff independently exports the saved current DWG
with Core Console and rediscovers every handle. It restores the approved
geometry layers, label layer and tolerance, and schedule grid. It recomputes
the current schedule from the supplied allocation and duct project and
compares those formatted values with the cells found on the current DWG.
This check applies to the five-column BSA schedule format. Changed tables or
unresolved matches retain diagnostics. A new interpretation and review can
establish a different grid.

On success use `current/handoff/readback/source-export.dxf`,
`current/handoff/bindings/binding.json` and
`current/handoff/bindings/revision-settings.json` in the normal delivery
command. Retain `current/handoff/interpretation.json` for the next approval.
The general `bsa changes checkpoint` path remains for supported numerical
module results. Terminal handoff uses the same workspace reference mechanism
and the existing native and binding checks.

In two consecutive development revisions, each independently reopened DWG
had 14 newly assigned binding handles. Cold preparation entered the layer,
label and grid settings again. Handoff recovered 16 individual drafting
values each time. Cold export plus matching took about 2.3 and 2.4 seconds.
Handoff took about 2.6 seconds each time and also recalculated and checked the
current schedule. These are process times, excluding manual review and input
entry. The two native deliveries took about 6.9 seconds each. Both outlet
moves and the 114/86 and 112/88 L/s final callouts passed saved checks and
visual review. In the second source the B port changed by 0.15 m, with matching
drift controls covering stale coordinates, swapped schedule cells, stale
demands and the wrong interpretation or altered accepted plot.

## Delivery inputs

The first revision run takes seven input paths, plus the new output directory
and the host's Core Console path.

| Input | Preparation |
| --- | --- |
| Source DXF | Start with the saved source drawing or an export of the original DWG. |
| Original and revised allocation JSON | Supply two calculated allocations. Confirm terminal IDs, revised centres, maximum flows and unchanged load basis. |
| Duct project JSON | Supply the directed section tree, VAV membership, sizing inputs and limits. |
| Original sheet binding JSON | Confirm the DXF hash, the centreline handle and directed endpoints for every section, and five existing TEXT cells per section. |
| Revision settings JSON | Choose four drawing layers, identify one existing ID TEXT handle per terminal, and record the change basis. |
| Native settings JSON | Select layers and plot window, scale and reference. Add independent airflow source and discovery tolerances when needed. |

For the two-terminal, two-section replay, the source binding therefore covers
two centreline handles, ten schedule cell handles and two terminal ID handles
across the two binding files. Existing prepared projects can reuse these
bindings when their source hash still matches. A fresh user request naming a
terminal and a move still needs the drawing and engineering inputs above.
The command generates the replacement sheet binding and inherits the final
sheet hash for native delivery. Include the four terminal/supply layers and
the layers of all bound ID labels, schedule cells and generated arrows in the
native comparison scope. Use a fresh output in `runs` or in the project
selected by the host through `BSA_PROJECT_ROOT`.

If `flow_labels` is present in the native settings, supply the existing
independent source and layer-discovery binding from the native duct sheet
adapter. The source must agree with the revised terminal demands, directed
tree, group membership and bound section ports. The verifier reads saved
flow callouts from the native reopen export. Failed or pending airflow checks
retain their evidence and stop before plotting. Omitting `flow_labels` records
`not_requested`. The command updates the bound schedule cells, while separate
flow callouts in the source must already reflect the revised allocation.

On success, `terminal-delivery.json` records file hashes, the reopened
connection review, the DWG and PDF. A failed run exits 2 and may retain
intermediate evidence. The receipt leaves actual visual and engineering review
pending. Use the reopened connection record to verify the opposite flex ends
and the unchanged branches as well as the moved terminal. The CLI uses the
existing pinned ezdxf dependency and the specified AutoCAD Core Console. It
runs save, independent reopen/export, and plot as separate console operations.

The opt-in CLI replay in `tests/test_terminal_layout_revision.py` uses a
development drawing with two branches. It verifies the moved terminal's flex
ends and the untouched branch after reopening, checks all 23 entities across
the declared layers, and reads the updated 110 and 90 L/s schedule cells.
On AutoCAD 2027 Core Console 26.0.118, the standalone runs took 6.5 seconds
with airflow review and 6.5 seconds without it. A 200 L/s label on the
110 L/s branch stopped the run after reopening in 4.4 seconds. A crossed flex
connection stopped before native work in 0.4 seconds. A Poppler page render
confirmed legible annotations and schedule cells on the successful sheet.
The saved synthetic source and output DWGs were both independently reopened.
Modelspace comparison found 14 identical entities, the three intended terminal
entity changes and six updated schedule cells. The local record binds both
DWGs, both reopened exports and the exact output PDF and render by SHA-256.
The PDF parser reported a duplicate `/PageMode` key.

Replaying preparation against the saved native source export filled all 14
handles in 0.54 seconds, and delivery using those two generated files took
7.0 seconds. It used three independently known node points, four geometry
layers, one label layer and tolerance, and the shared schedule layer and
grid. Original and revised terminal allocations, the sizing project and
native plot settings still need to come from the project. The duplicate ID
left 13 prefilled handles. Without a declared grid, only four were prefilled.
The crossed-flex control found 14 candidate handles but emitted no bindings
because the saved flex connection failed. These three controls took roughly
0.5 seconds each. The native-source replay exposed an optional zero-width DXF
tag that ezdxf omits on save. The writer-aware readback comparison still
checks the saved modelspace tags and the in-memory check preserves the
original unbound entities. Comparing the two native reopen exports found the
same nine intended edits and fourteen equivalent entities at the native
comparison tolerance. The new PDF page render matched the reviewed render.

For geometry-only callers, the lower-level DXF operation remains available.

The adapter reuses pinned ezdxf1.4.5 and existing air_terminal_drawing.inspect,
air_tree_flow.aggregate and duct_sheet.snapshot. It updates an explicitly bound
DXF copy;it does not issue live AutoCAD commands or change an open document.

```powershell
.venv/Scripts/python -m bsa.terminal_layout_revision runs/project/source.dxf runs/project/old-allocation.json runs/project/new-allocation.json runs/project/ducts.json runs/project/binding.json runs/project/revision-settings.json --out runs/project/revised-source
```

Settings contains exactly layers,labels and basis. The four distinct layers name
supply,VAV,terminal and flex scopes under the existing terminal inspection
contract. Labels maps every source terminal ID to handle and expected_text;the
text must be exactly that ID and the handle must identify unique modelspace TEXT.
No nearest-text or regex-based identity guesses are made by the adapter.

The drawing hash must match the original sheet binding. Original rigid section
lines,VAV circles,rectangular panel symbols and straight centre-to-centre flex
lines must match the original allocation/tree. Old/new terminal identities,
classified load and turndown are unchanged;both allocations conserve that total
airflow. New flows may redistribute between terminals and original VAV groups.
The new allocation should come from fresh source-backed layout calculation;
this tool does not authenticate its physical assumptions or reconstruct load
calculations. Rerun the actual allocation and schedule in the downstream workflow.

For each position change,only three explicit entities may change:panel XY
vertices,its ID label position and the flex endpoint at that terminal. Opposite
flex endpoints and original VAV/rigid geometry remain fixed. Panel size,style and
label offset remain unchanged. Source entity snapshots prove all unbound
modelspace tags are preserved. The saved DXF is reopened and checked against
expected tags and fresh terminal/group/route correspondence. Reversed flex
directions are supported. No new entities or replacement equipment are created.

Outputs are Supply Air Distribution.dxf and revision.json in a new directory.
Record the new drawing hash in a separate sheet binding,retain the original
schedule cell text/handles,and execute fresh allocation,lookup,sizing,sheet and
native stages. A DXF pass leaves native_reopen_pass=false and plot review pending.

The opt-in test `tests.test_terminal_layout_revision` with
`BSA_TEST_AUTOCAD=1` runs a synthetic revision through AutoCAD Core Console.
It saves and independently reopens the DWG, checks the scaled PDF reference
and measures both flex endpoints from the reopened export. The moved terminal
has a zero flex-to-symbol gap in this fixture. A separate rendered-page review
found a clipped note and labels overlapping the symbols in the initial fixture.
The revised fixture uses a wider plot window and explicit label offsets.
Review of the regenerated PDF confirmed both branches, both labels and the
unchanged source note are visible without clipping or label overlap.
The sheet settings can specify `required_window_handles` for modelspace
LINE, CIRCLE, LWPOLYLINE or TEXT that must fit inside the plot window.
The preflight checks estimated DXF bounds and identifies any offending handle.
Font rendering and label overlap still require review of the actual PDF.
To screen line crossings, set `sheet.text_line_clearance` with
`text_handles` and `line_layers`. The check reports the modelspace TEXT
and LINE handles when a projected line enters an estimated text box.
For duct outlines, select `polyline_layers` alongside or in place of
`line_layers`. Each selected LWPOLYLINE must be straight and zero-width;
the check uses every segment, including the closing edge of a closed outline.
The result counts outline entities and tested segments separately.
When either scoped check is enabled for a native duct sheet, it runs
before DWG creation and again on the reopened export before plotting.
The original course drawing flagged three VAV labels. After their explicit
relocation in a separate copy, the reopened export passed the screen for
20 labels against 80 flex lines and AutoCAD generated the scaled PDF.
When recording this review, bind the exact DWG, PDF and rendered page by
SHA-256 and identify the page and renderer. Save the observations beside the
native receipt in a new file. Preserve the native receipt's pending visual
status because it records the earlier automated run. The visual review also
records the PDF reader's duplicate `/PageMode` warning for this fixture.
AutoCAD independent reopening and actual plot inspection remain mandatory.

Changed straight plan distances are not installed flex lengths. This tool does
not verify physical VAV ports,ceilings,clearances,fire boundaries,noise,ADPI or
full engineering acceptance. Updated flows can change selected duct sizes even
though the source centrelines remain unchanged. Every original requirement and
unrelated unresolved input must survive the new candidate plan.

Fifteen tests pass across revision,original terminal correspondence and layout
studies. A serialization control exposed ezdxf default elevation/extrusion tags
introduced by polyline translation;explicit XY vertex updates preserve the
source attributes and exact saved-entity check. Native evidence is separate from
these tests. See ../evidence/terminal-layout-revision.json for actual execution.

Actual source-backed execution revises24 terminal positions and exactly72 bound
entities,preserving all unbound source entities. A new eight-stage package has no
stage errors. Fresh saved native review matches80 terminals,20 four-outlet VAV
groups and47 rigid sections. Maximum straight plan flex distance is2.975724m;
physical installed length remains unknown. Changed load distribution selects new
dimensions for9 sections. Independent review checks all47 sections and16779
candidates. Every original34 requirement and unrelated unresolved input survives.

The23-page report retains388 checked numerical rows and14 ADPI paragraphs. All
pages were inspected in contact sheets,with changed basis/lookup/schedule/source
pages individually inspected;unchanged pages match bound reviewed renders. The
actual native full plot and right-hand connection details were inspected. Three
scoped numerical reviews pass and31 requirements remain pending. A separate
selection record chooses this as the continuing design scenario while retaining
the original baseline. This supersedes only the earlier unselected status for
continued design;full design/ADPI,installation and fire acceptance remain pending.
