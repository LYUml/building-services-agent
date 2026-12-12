"""Inventory one primary architectural floor, preserving input bytes and native units."""
from pathlib import Path
import shutil

from . import revit_batch, storey_rooms, workspace
from .source_refs import file_hash
from .storey_issue import write


def survey(model, level, family, out, *, revit, runner):
    model, out = Path(model).resolve(), Path(out).resolve()
    if not workspace.allowed(model) or not model.is_file() or model.suffix.lower() != ".rvt":
        raise ValueError("Select an authorised standalone building within the workspace")
    if not workspace.intake_output(out) or not level.strip() or not family.strip():
        raise ValueError("Specify a fresh workspace output, storey and family")
    out.mkdir(parents=True, exist_ok=False)
    copy = out / "Building.rvt"
    digest = file_hash(model)
    shutil.copyfile(model, copy)
    job = dict(model=str(copy), level=level, family=family, output=str(out / "scan.json"))
    body = Path(__file__).with_name("air_survey_node.py").read_text(encoding="utf-8")
    process = revit_batch.start(out / "host", revit, runner, job, body)
    try:
        data = revit_batch.wait(out / "scan.json", process)
    finally:
        exit_code = revit_batch.wait_for_exit(process)
    if file_hash(copy) != digest or file_hash(model) != digest:
        raise ValueError("Architectural source changed")
    if not data["rooms"] or len({r["number"] for r in data["rooms"]}) != len(data["rooms"]):
        raise ValueError("Select a floor with unambiguous primary room numbers")
    data["recognized"] = storey_rooms.recognise(data["rooms"], out / "recognition")
    data.update(model_sha256=digest, revit_exit_code=exit_code)
    for key in ("rooms", "recognized", "obstacles", "walls", "omitted"):
        data[key].sort(key=lambda e: e["id"])
    data["equipment"].sort(key=lambda e: e["type"])
    write(out / "floor.json", data)
    return dict(floor=str(out / "floor.json"), floor_sha256=file_hash(out / "floor.json"),
                rooms=len(data["rooms"]), omitted=len(data["omitted"]), family_types=len(data["equipment"]),
                revit_exit_code=exit_code, design_accepted=False)
