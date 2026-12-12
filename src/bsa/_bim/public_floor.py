"""Issue the public Level 1 sales floor using the installed Revit and AutoCAD hosts."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import time

from . import floor_branches, floor_network_sheet, revit_batch, revit_floor, workspace


SOURCE = workspace.ROOT / "benchmarks" / "floor-network"


def stage(target, archive=None, models=None):
    target = Path(target).resolve()
    if not workspace.intake_output(target):
        raise ValueError("Select a fresh output directory in the project")
    target.mkdir(parents=True, exist_ok=False)
    loader = runpy.run_path(str(SOURCE / "prepare_source.py"))
    spec = loader["SPEC"]
    if models is None:
        folder = loader["prepare"](target / "model", archive)
    else:
        from .source_refs import file_hash
        folder = target / "model"
        folder.mkdir()
        for name,expected in spec["model_sha256"].items():
            source=Path(models)/name
            if not workspace.allowed(source) or file_hash(source)!=expected:
                raise ValueError("The original public RVT and its architectural link must match the work order")
            shutil.copyfile(source,folder/name)
    model = folder / "M04_01_2024_001.rvt"
    link = folder / "Link Model 2024.rvt"
    job = dict(action="sample", model=str(model), link=str(link),
               original_sha256=spec["model_sha256"][model.name],
               link_sha256=spec["model_sha256"][link.name], output=str(target / "native.json"))
    job["operation"] = "issue"
    root = Path(revit_floor.__file__).parent
    source = [revit_floor.native_source(), (root/"air_design_node.py").read_text(encoding="utf-8"),
              (root/"revit_floor_sample_node.py").read_text(encoding="utf-8")]
    return model, job, "\n".join(source)


def prepare(target, archive=None):
    target = Path(target).resolve()
    model, job, code = stage(target, archive)
    anchor = model.parent / "BSA sample session.rvt"
    shutil.copyfile(model, anchor)
    job["anchor"] = str(anchor)
    graph = revit_floor.write_graph(job, code, target / "Issue floor.dyn", automatic=True)
    journal = target / "bsa-floor-journal.txt"
    journal.write_text(
        "' BSA native public floor\nDim Jrn\nSet Jrn = CrsJournalScript\n"
        'Jrn.Command "Ribbon", "Open an existing project , ID_REVIT_FILE_OPEN"\n'
        f'Jrn.Data "File Name", "IDOK", "{anchor}"\n'
        'Jrn.RibbonEvent "TabActivated:Manage"\n'
        'Jrn.Command "Ribbon", "Launch Dynamo , ID_VISUAL_PROGRAMMING_DYNAMO"\n'
        'Jrn.Data "APIStringStringMapJournalData" _\n , 4 _\n'
        f' , "dynPath", "{graph}" _\n , "dynShowUI", "True" _\n'
        ' , "dynAutomation", "False" _\n , "dynPathExecute", "True"\n', encoding="utf-8")
    return model, journal


def wait_for(path, target, process, timeout):
    deadline = time.monotonic() + timeout
    while True:
        revit_batch.check_engine_log(target/"host")
        native = target / "native.json"
        if native.is_file():
            status = json.loads(native.read_text(encoding="utf-8"))
            if "error" in status:
                raise RuntimeError(status["error"])
        if path.is_file():
            return
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f"Revit did not return {path.name}. See the journal and graph in {target}.")
        time.sleep(0.5)


def issue(target, *, revit, autocad, archive=None, runner=None, models=None, library=None, without_cases=False):
    target = Path(target).resolve()
    if library is not None and without_cases:
        raise ValueError("Choose either a reference library or the comparison without cases")
    if library is None and not without_cases:
        default = (workspace.project_root() or workspace.ROOT / "runs") / "library"
        if default.is_dir():
            library = default
    if library is not None and (not workspace.allowed(library) or not Path(library).is_dir()):
        raise ValueError("Use an existing library in the selected workspace")
    if not all(Path(host).is_file() for host in (revit, autocad)):
        raise ValueError("Existing Revit and AutoCAD Core Console installations required")
    if runner:
        model, job, code = stage(target, archive, models)
        job["batch"] = True
        process = revit_batch.start(target/"host",revit,runner,job,code)
    else:
        if models is not None:raise ValueError("Issuing local copies requires the native batch runner")
        model, journal = prepare(target, archive)
        print(f"Opening a dedicated Revit sample. If Dynamo asks, open and run {target / 'Issue floor.dyn'}.", flush=True)
        process = subprocess.Popen([str(revit), str(journal)], cwd=target)
    before, reopened = target / "inventory.json", target / "reopened.json"
    try:
        wait_for(before, target, process, 600)
        if runner:
            from . import storey_rooms
            rooms=storey_rooms.recognise(json.loads(before.read_text(encoding="utf-8"))["architecture"]["rooms"],
                                        target/"all-office-rooms")
            (target/"all-room-areas.json").write_text(json.dumps(rooms,indent=2),encoding="utf-8")
        rules = None
        if library is not None:
            rules = dict(uses={"010": "office", "011": "office"},
                         basis="Sales Office benchmark assumption. Treat Sales 010 and 011 as office workspaces "
                               "only for comparing diffuser positions. Retain the original terminal schedule.")
        planned = floor_branches.plan(before, model, SOURCE / "brief.json", SOURCE / "family-map.json", target / "rooms",
                                      library=library, project="sales-office", layout_rules=rules)
        temporary = target / "reviewed-plan.tmp"
        temporary.write_text(json.dumps(planned, allow_nan=False), encoding="utf-8")
        temporary.rename(target / "reviewed-plan.json")
        from . import floor_issue_review
        before_review = target/"design-before.json"
        wait_for(before_review,target,process,600)
        def review(path):
            return floor_issue_review.assess(SOURCE/"air-review.json",json.loads(path.read_text(encoding="utf-8")))
        first = review(before_review)
        (target/"initial-review.json").write_text(json.dumps(first,indent=2),encoding="utf-8")
        moves = floor_issue_review.corrections(first,planned)
        temporary.write_text(json.dumps(moves,allow_nan=False),encoding="utf-8")
        temporary.rename(target/"corrections.json")
        wait_for(target / "native.json", target, process, 300)
    except Exception as exc:
        (target / "planning-error.txt").write_text(str(exc), encoding="utf-8")
        raise
    finally:
        if runner:
            author_exit_code = revit_batch.wait_for_exit(process, timeout=120)
    final = review(target/"design-after.json")
    (target/"final-review.json").write_text(json.dumps(final,indent=2),encoding="utf-8")
    if final["status"] != "pass":
        raise ValueError("Saved design did not pass reinspection. See final-review.json")
    if library is not None:
        from . import case_layout
        checked = case_layout.verify(planned, floor_branches.read(reopened))
        floor_branches.write(target/"case-readback.json", checked)
    result = floor_network_sheet.run(before, reopened, SOURCE / "brief.json", model, target / "issue", autocad=autocad)
    receipt=dict(model=str(model), drawing=str(target / "issue" / "sheet" / "Drawing.dwg"),
                evidence=str(target / "issue" / "floor-sheet.json"),
                physical_links=result["model"]["physical_links"], design_status=final["status"], corrections=moves)
    if library is not None:
        receipt["case_results"] = [dict(room=r["room"], outcome=r["outcome"]) for r in planned["case_decisions"]]
        receipt["case_readback"] = checked
    if runner:
        from . import storey_issue
        receipt["revit_exit_code"] = author_exit_code
        link=model.parent/"Link Model 2024.rvt"
        selection=target/"authored-storey.json"
        storey_issue.office_selection(reopened,model,link,selection,planned["level_id"])
        receipt["whole_storey"]=storey_issue.run(model.parent,selection,target/"whole-storey",revit=revit,runner=runner,autocad=autocad)
    (target/"delivery.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revit", type=Path, required=True)
    parser.add_argument("--autocad", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--runner", type=Path, help="Pinned job-local pyRevitRunner assembly")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--without-cases", action="store_true")
    args = parser.parse_args()
    print(json.dumps(issue(args.out, revit=args.revit, autocad=args.autocad, archive=args.archive, runner=args.runner,
                           library=args.library, without_cases=args.without_cases), indent=2))
