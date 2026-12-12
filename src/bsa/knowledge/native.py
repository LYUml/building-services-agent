"""Extract an observation from local model copies in a disposable Revit session."""
from pathlib import Path
import shutil

from bsa import module_source, revit_batch
from bsa.source_refs import file_hash


def capture(model, link, out, revit, runner):
    if not revit or not runner:
        raise ValueError("Configure Revit and pyRevitRunner with Setup.cmd")
    if link and (link.suffix.lower() != ".rvt" or model.name.casefold() == link.name.casefold()):
        raise ValueError("Use distinct RVT filenames for architecture and mechanical")
    folder = out / "source"
    folder.mkdir()
    originals = [model, link] if link else [model]
    hashes = {}
    for path in originals:
        copies = folder / path.name
        hashes[path.name] = file_hash(path)
        shutil.copyfile(path, copies)
        if file_hash(copies) != hashes[path.name]:
            raise ValueError("RVT changed during copy")
    receipt = out / "native.json"
    job = dict(model=str(folder / model.name), link=str(folder / link.name) if link else None,
               receipt=str(receipt))
    code = "\n".join(module_source(name).read_text(encoding="utf-8")
                     for name in ("native_storey_reader.py", "native_case_reader.py"))
    proc = revit_batch.start(out / "host", revit, runner, job, code)
    try:
        observed = revit_batch.wait(receipt, proc, timeout=900)
    finally:
        status = revit_batch.wait_for_exit(proc, timeout=120)
    if link and file_hash(Path(observed["architecture_path"])) != hashes[link.name]:
        raise ValueError("Revit resolved different architectural model bytes")
    for path in originals:
        if file_hash(path) != hashes[path.name] or file_hash(folder / path.name) != hashes[path.name]:
            raise ValueError("Source model changed during native extraction")
    return dict(files=hashes, revit_exit_code=status, observation_sha256=file_hash(receipt),
                application=observed["application"])
