"""Read an existing standalone HVAC model in a private Revit session."""
import json
from pathlib import Path
import shutil

from . import revit_batch, revit_floor, workspace
from .source_refs import file_hash


def stage(model, link, destination):
    model, link, destination = (Path(p).resolve() for p in (model, link, destination))
    if not workspace.intake_output(destination):
        raise ValueError("Select a fresh project directory for the observation")
    if any(not workspace.allowed(p) or not p.is_file() or p.suffix.lower() != ".rvt" for p in (model, link)):
        raise ValueError("Select a saved mechanical RVT and its architectural link in the workspace")
    if model.name.casefold() == link.name.casefold():
        raise ValueError("Host and linked model filenames must be distinct")
    destination.mkdir(parents=True, exist_ok=False)
    folder = destination / "model"
    folder.mkdir()
    for source in (model, link):
        shutil.copyfile(source, folder / source.name)
    return dict(model=str(folder / model.name), link=str(folder / link.name),
                link_sha256=file_hash(link), source_sha256=file_hash(model), output=str(destination / "native.json"),
                action="sample", batch=True)


def observe(destination, job, revit, runner, *, preparation=""):
    root = Path(destination).resolve()
    node = Path(__file__).with_name("air_design_node.py").read_text(encoding="utf-8")
    # The internal benchmark supplies a fixed operation. Public entries only inspect.
    body = revit_floor.native_source() + "\n" + preparation + "\n" + node
    proc = revit_batch.start(root / "host", revit, runner, job, body)
    try:
        receipt = revit_batch.wait(root / "native.json", proc)
    finally:
        exit_code = revit_batch.wait_for_exit(proc)
    receipt.update(schema="bsa.air-design-capture/1", revit_exit_code=exit_code,
                   observed_sha256=file_hash(root / "reopened.json"),
                   model=Path(job["model"]).relative_to(root).as_posix(),
                   link=Path(job["link"]).relative_to(root).as_posix())
    (root / "capture.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return receipt


def run(model, link, out, *, revit, runner):
    return observe(out, stage(model, link, out), revit, runner)
