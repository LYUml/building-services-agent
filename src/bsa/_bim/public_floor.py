"""Issue the public Level 1 sales floor using the installed Revit and AutoCAD hosts."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import time

from . import floor_branches, floor_network_sheet, revit_floor, workspace


SOURCE = workspace.ROOT / "benchmarks" / "floor-network"


def prepare(target, archive=None):
    target = Path(target).resolve()
    if not workspace.intake_output(target):
        raise ValueError("Select a fresh output directory in the project")
    target.mkdir(parents=True, exist_ok=False)
    loader = runpy.run_path(str(SOURCE / "prepare_source.py"))
    folder = loader["prepare"](target / "model", archive)
    spec = loader["SPEC"]
    model = folder / "M04_01_2024_001.rvt"
    link = folder / "Link Model 2024.rvt"
    anchor = folder / "BSA sample session.rvt"
    shutil.copyfile(model, anchor)
    job = dict(action="sample", model=str(model), anchor=str(anchor), link=str(link),
               original_sha256=spec["model_sha256"][model.name],
               link_sha256=spec["model_sha256"][link.name], output=str(target / "native.json"))
    sources = (Path(revit_floor.__file__).with_name(name) for name in
               ("revit_floor_node.py", "revit_floor_sample_node.py"))
    graph = revit_floor.write_graph(job, "\n".join(p.read_text(encoding="utf-8") for p in sources),
                                   target / "Issue floor.dyn", automatic=True)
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


def issue(target, *, revit, autocad, archive=None):
    target = Path(target).resolve()
    if not all(Path(host).is_file() for host in (revit, autocad)):
        raise ValueError("Existing Revit and AutoCAD Core Console installations required")
    model, journal = prepare(target, archive)
    before, reopened = target / "inventory.json", target / "reopened.json"
    print(f"Opening a dedicated Revit sample. If Dynamo asks, open and run {target / 'Issue floor.dyn'}.", flush=True)
    process = subprocess.Popen([str(revit), str(journal)], cwd=target)
    wait_for(before, target, process, 600)
    try:
        planned = floor_branches.plan(before, model, SOURCE / "brief.json", SOURCE / "family-map.json", target / "rooms")
        temporary = target / "reviewed-plan.tmp"
        temporary.write_text(json.dumps(planned, allow_nan=False), encoding="utf-8")
        temporary.rename(target / "reviewed-plan.json")
    except Exception as exc:
        (target / "planning-error.txt").write_text(str(exc), encoding="utf-8")
        raise
    wait_for(target / "native.json", target, process, 300)
    result = floor_network_sheet.run(before, reopened, SOURCE / "brief.json", model, target / "issue", autocad=autocad)
    return dict(model=str(model), drawing=str(target / "issue" / "sheet" / "Drawing.dwg"),
                evidence=str(target / "issue" / "floor-sheet.json"),
                physical_links=result["model"]["physical_links"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revit", type=Path, required=True)
    parser.add_argument("--autocad", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(issue(args.out, revit=args.revit, autocad=args.autocad, archive=args.archive), indent=2))
