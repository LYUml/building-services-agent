# Snowdon Towers L2 drawing comparison

The schedule task covers all rigid ducts, flex ducts and air terminals on L2 of the
public Snowdon Towers HVAC model. Both competitors receive the same model copies,
native inventory, units, numerical tolerances and drawing work order. Each runs
independently with the same Codex model and effort. The BSA arm also has the
installed BSA project tools. [Work order](brief.json)

1. Stage the authorized sample with its linked files in an external project. Use
   `bsa_read_revit_storey` or `read_mcp.py` with the selected Revit PID, exact
   active project RVT, architectural link title and level. Preserve the inventory.
2. Run `paired_schedule.py` once per arm with separate fresh work directories.
   Preserve each first submission and its metrics before relaying any host feedback.
3. Set `BSA_PROJECT_ROOT` to the common benchmark directory. Run
   `reopen_schedules.py WORK OUT AUTOCADEXE` on each submission using the installed
   AutoCAD Core Console. It compares native editable entities by their actual
   placement, plots each page and reads the 20 mm reference from the PDF.
4. Use `grade_schedule.py WORK --native OUT --out REPORT` for a separate,
   element-by-element numerical check. Review each native PDF for legibility,
   clipping and title information at the specified page size.

The saved-model census and the schedule-only trial include per-page evidence.
[Snowdon schedule trial](../../docs/evidence/snowdon-l2-mcp-schedules.json)

The independent Sales Office task uses `paired_office.py` to give each arm fresh
copies of the two RVTs, the room inventory, component palette and design flows.
`native_office.py` runs each submitted operation in a dedicated Revit process.
`grade_native.py` compares the measured sizes and flows with the editable
Revit schedule cells and the reopened DWG paper layouts. The existing Snowdon
model task uses `paired_model.py` and the same DWG grader. The release record
also identifies which native submissions needed a correction and what the printed
sheets showed. [Windows package and paired trials](../../docs/evidence/windows-beta5-acceptance.json)
