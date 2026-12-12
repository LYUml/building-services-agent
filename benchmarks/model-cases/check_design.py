"""Grade two saved issues. No host writes and no private path or model in the summary."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

import ezdxf
from shapely.geometry import Polygon

from bsa import air_design_review, case_layout, floor_network_sheet, storey_issue, storey_sheet_check as cad
from bsa.knowledge import cases
from bsa.source_refs import file_hash
from bsa.storey_callouts import exported_boxes

BENCH = Path(__file__).resolve().parents[1] / "floor-network"
WORK = BENCH / "brief.json"
BRIEF = BENCH / "air-review.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, what):
    if not condition:
        raise ValueError(what)


def check_drawing(floor, sheet, work, entry):
    """Recheck the exported annotations, native title fields and printed values."""
    number = sheet["number"]
    dwg, = (floor / "plots").glob(f"* - {number} - *.dwg")
    folder = floor / "cad" / str(sheet["id"])
    plot, export = folder / "Drawing.pdf", folder / "source-export.dxf"
    require(file_hash(dwg) == file_hash(folder / "source-copy.dwg") == entry["dwg_sha256"]
            and file_hash(plot) == entry["plot_sha256"], "Changed DWG or plot")
    doc = ezdxf.readfile(export)
    layout, = [paper for paper in doc.layouts if paper.name != "Model"
               and any(t == number for _, _, t in cad.texts(paper))]
    date = cad.office_title(layout, work)
    groups = [g for g in work["groups"] if g["sheet"] == number]
    notes = work["notes"] if number == work["plan_sheet"] else []
    cells = cad.schedule_cells(layout, groups)
    lines = cad.plan_labels(doc.modelspace(), notes, sheet["plans"][0]["scale"]) if notes else 0
    printed = cad.printed_content(plot, number, notes, groups)
    require((date, cells, lines, printed) == (entry["issue_date"], entry["schedule_cells"],
                                            entry["plan_notes"], entry["printed_strings"]),
            "Changed title block, schedule, notes or plot contents")
    return dict(sheet=number, issue_date=date, dwg_sha256=file_hash(dwg), plot_sha256=file_hash(plot),
                export_sha256=file_hash(export), plan_notes=lines, schedule_cells=cells, printed_strings=printed)


def score(root, name):
    job = root / name
    native = root / (name + "-capture")
    model = job / "model/M04_01_2024_001.rvt"
    detail = job / "issue/sheet"
    floor = job / "whole-storey"
    delivery = read(job / "delivery.json")
    plan = read(job / "reviewed-plan.json")
    work = read(WORK)
    require(plan["model_sha256"] == work["model_sha256"][model.name]
            and plan["link_sha256"] == work["model_sha256"]["Link Model 2024.rvt"]
            and plan["brief_sha256"] == file_hash(WORK)
            and plan["inventory_sha256"] == file_hash(job / "inventory.json")
            and plan["mapping_sha256"] == file_hash(BENCH / "family-map.json"), "Different assignment or inputs")
    command = [sys.executable, "-X", "utf8", BENCH / "grade_issue.py", job / "inventory.json",
               native / "reopened.json", WORK, model, detail / "Drawing.dwg",
               detail / "reopened/source-export.dxf", "--route-layers", "M-DUCT", "M-FLEX", "M-CL",
               "--room-layers", "A-ROOM", "--design-brief", BRIEF, "--native-case", native]
    raw = subprocess.check_output(command, encoding="utf-8")
    grade = json.loads(raw)
    case, = grade.pop("design_review")["cases"]
    require(case["status"] == "pass" and grade["editable_dimensions"] == 8 and grade["physical_links"] == 20,
            "Branch issue failed")
    result = delivery["whole_storey"]
    issued, = (floor / "model").glob("*- Issue.rvt")
    require(file_hash(issued) == result["model_sha256"] and result["saved_closed_reopened"] and
            result["revit_exit_code"] == delivery["revit_exit_code"] == 0, "Incomplete native issue")
    sheets = read(floor / "sheets.json")
    sheet_plan = read(floor / "issue-plan.json")
    before = read(floor / "inventory.json")
    native_sheet = storey_issue.compare(before, read(floor / "reopened.json"), sheets, sheet_plan)
    require(all(result[k] == v for k, v in native_sheet.items()), "Stale native sheet evidence")
    sheet, = [s for s in sheets if s["number"] == sheet_plan["plan_sheet"]]
    export = floor / "cad" / str(sheet["id"]) / "source-export.dxf"
    inventory = read(job / "inventory.json")
    labels = exported_boxes(ezdxf.readfile(export), before["elements"],
                            sheet_plan["notes"], inventory["architecture"]["openings"])
    require(labels["status"] == "pass" and labels["lines"] == 44, "Overlapping exported text frames")
    entries = {e["sheet"]: e for e in result["cad"]}
    drawings = [check_drawing(floor, s, sheet_plan, entries[s["number"]]) for s in sheets]
    require(len(entries) == len(drawings) == 2 and result["schedule_members"] == 38
            and sum(d["schedule_cells"] for d in drawings) == 228, "Plan and schedule coverage")
    correspondence = read(job / "issue/floor-sheet.json")
    correspondence_check = floor_network_sheet.reconcile(
        read(job / "reopened.json"), correspondence["model"],
        read(job / "issue/drawing.json"), detail / "reopened/source-export.dxf")
    require(correspondence_check["checked_terminal_labels"] == 8, "Terminal labels")
    plot = correspondence["drawing"]["plot"]
    require(correspondence["drawing"]["dwg_sha256"] == grade["dwg_sha256"] and
            correspondence["drawing"]["native_export_sha256"] == grade["export_sha256"] and
            correspondence["drawing"]["native_reopen_pass"] and plot["pdf_reference_pass"] and
            file_hash(detail / "Drawing.pdf") == plot["pdf_sha256"], "Detail plot")
    data = read(native / "reopened.json")
    members = {e["mark"]: e for e in data["elements"] if e.get("mark")}
    lengths = [e["native_length_mm"] for e in data["elements"] if e["id"] in case["metrics"]["duct_ids"]]
    require(len(lengths) == 10 and math.isclose(sum(lengths)/1000, case["metrics"]["installed_duct_length_m"]),
            "Independent duct sum")
    locations = {}
    for row in plan["branches"]:
        observed = []
        number = row["room_number"]
        for terminal, duty in zip(row["terminals"], work["room_duties_l_s"][number], strict=True):
            elem = members[terminal["tag"]]
            gap = math.dist(elem["xyz_mm"], [*terminal["xy_mm"], row["ceiling_z_mm"]])
            require(gap <= .5 and abs(elem["flow_l_s"]-duty) <= .5, "Independent terminal check")
            observed.append(dict(mark=terminal["tag"], l_s=elem["flow_l_s"], error_mm=round(gap, 6),
                                 neck_mm=elem["ports"][0]["size_mm"][0]))
        locations[number] = observed
    grade.update(notes=labels, sheets=drawings, issued_model_sha256=result["model_sha256"],
                 terminal_labels=correspondence_check["checked_terminal_labels"],
                 detail_plot_sha256=plot["pdf_sha256"], observation_sha256=case["observation_sha256"],
                 floor_rooms=result["rooms"], scheduled_members=result["schedule_members"],
                 confirmed_terminals=locations, corrections_mm=[m["raise_mm"] for m in delivery["corrections"]],
                 service_gap_mm=[round(f["evidence"]["measured_vertical_mm"], 4) for f in case["findings"]
                                 if f["check"] == "service_gap"],
                 installed_m=round(sum(lengths)/1000, 6), elbows=case["metrics"]["elbow_count"],
                 critical_pa=round(case["pressure"]["critical_drop_pa"], 6), pressure_method=case["pressure"]["method"],
                 air=case["pressure"]["air"], checks=case["counts"], design_review=case["status"])
    return grade, plan


def run(root, assisted="issued"):
    control, initial = score(root, "control")
    revised, plan = score(root, assisted)
    require("case_decisions" not in initial and initial["mapping_sha256"] == plan["mapping_sha256"],
            "The control must use the same family palette without references")
    require(control["air"] == revised["air"] and control["pressure_method"] == revised["pressure_method"],
            "Different air properties or pressure methods")
    require(revised["installed_m"] < control["installed_m"], "No length improvement")
    require(revised["elbows"] <= control["elbows"], "Additional elbow")
    snapshot = root / (assisted + "-sheets-capture")
    final, = air_design_review.run(BRIEF, [snapshot])["cases"]
    positions = case_layout.verify(plan, read(snapshot / "reopened.json"))
    require({p["room"] for p in positions} == {"010", "011"}, "Missing final outlet readback")
    require(final["status"] == "pass" and final["model_sha256"] == revised["issued_model_sha256"]
            and abs(final["metrics"]["installed_duct_length_m"]-revised["installed_m"]) < .00001
            and abs(final["pressure"]["critical_drop_pa"]-revised["critical_pa"]) < .00001,
            "Final sheet-bearing RVT differs from the verified issue")
    summary = []
    inventory = read(root / assisted / "inventory.json")
    for item in plan["case_decisions"]:
        branch, = [b for b in plan["branches"] if b["room_number"] == item["room"]]
        baseline, = [b for b in initial["branches"] if b["room_number"] == item["room"]]
        room, = [r for r in inventory["architecture"]["rooms"] if r["uid"] == baseline["room_uid"]]
        loop, = room["loops_mm"]
        spatial = read(root / assisted / "rooms" / ("room-" + item["room"]) / "recognition/result.json")
        space, = spatial["payload"]["spaces"]
        shape = Polygon([(x * 1000, y * 1000) for x, y in space["boundary_vertices"]])
        require(spatial["execution"]["status"] == "completed" and space["id"] == room["uid"]
                and shape.hausdorff_distance(Polygon([p[:2] for p in loop])) < .5
                and abs(shape.area / 1e6 - room["area_m2"]) < .02, "Room geometry differs from the link")
        # Rebuild the decision from the control and the actual library, including
        # rejected candidates. A saved rank or a provenance label alone is insufficient.
        replay = case_layout.plan(root / "library", "sales-office", inventory, baseline, room,
                                  shape.bounds, initial["type_ids"], item["use_basis"])
        require(replay == item and baseline == branch, "The placement cannot be reproduced from its reference")
        require(case_layout.target_duties(branch, item["hardware"]) == item["recalculated"],
                "Target duty or size differs")
        search = item["search"]
        require(any(row["reason"] in ("source_bytes", "project_key", "shared_room_identity")
                    for row in search["excluded"]), "Missing same-project holdout")
        require(item["outcome"] == "adapted", "No validated placement selected")
        chosen = item["screen"]["selected"]
        require(chosen["xy_mm"] == [t["xy_mm"] for t in branch["terminals"]],
                "Selected geometry differs from the route")
        source = search["matches"][chosen["source_index"]]
        folder = root / "library" / source["case"]
        checked = cases.verify(folder)
        require(source["project"] != search["target_project"] and file_hash(folder / "case.json") ==
                item["source_receipt_sha256"] and source["files"] == checked["evidence"]["files"],
                "Reference or project holdout changed")
        layout = source["reference"]["layout_evidence"]
        require(not layout["transferable_duties"] and not chosen["problems"] and
                source["room"]["number"] == "2D11", "Unexpected layout")
        summary.append(dict(room=item["room"], native_use=item["native_use"], use_basis=item["use_basis"]["basis"],
                            source_room=source["room"]["number"], source_model=list(source["files"].values()),
                            attribution=source["attribution"], source_grade=layout["grade"],
                            source_ids=[t["id"] for t in layout["supply_pair"]],
                            excluded=search["excluded"], recalculated=item["recalculated"], selected=chosen["method"],
                            screens=[dict(method=r["method"], issues=r["problems"]) for r in item["screen"]["candidates"]]))
    require(len(summary) == 2 and {row["room"] for row in summary} == {"010", "011"}, "Expected two rooms")
    return dict(schema="bsa.air-case-comparison/1", brief_sha256=file_hash(WORK), review_sha256=file_hash(BRIEF),
                input_sha256=read(WORK)["model_sha256"], mapping_sha256=plan["mapping_sha256"],
                control=control, case_assisted=revised, choices=summary,
                final_independent_capture_sha256=final["observation_sha256"],
                saved_m=round(control["installed_m"]-revised["installed_m"], 6),
                length_reduction_percent=round(100*(1-revised["installed_m"]/control["installed_m"]), 3),
                scope="Two office bays, four target duties, one supply interface per VAV. "
                      "Diffuser positions vary. No fixed-station pressure ranking, comfort or energy conclusion. "
                      "The room use is a benchmark assumption. Plot appearance requires separate visual inspection.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--assisted", choices=("issued", "final"), default="issued")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.root.resolve(), args.assisted)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("Length reduction (%)", report["length_reduction_percent"])
