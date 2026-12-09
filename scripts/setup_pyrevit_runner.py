"""Extract the pinned native external-command runtime into the private Setup directory."""
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from setup_drawing_engines import check_files, checksum, download, verify_authenticode


def install(root, owned):
    pins=json.loads((root/"locks/pyrevit-runner-windows.json").read_text(encoding="utf-8"))
    # The signed loader searches two levels above its engine for shared assemblies.
    parent=owned/"pyrevit-runner"
    parent.mkdir(exist_ok=True)
    target=parent/pins["version"]
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=owned,prefix="revit-") as scratch:
            scratch=Path(scratch)
            archive=scratch/"distribution.zip"
            download(pins["archive_url"],archive)
            if checksum(archive).hexdigest()!=pins["archive_sha256"]:
                raise ValueError("Native Revit runner archive differs from its upstream release")
            stage=scratch/"runner"
            stage.mkdir()
            with zipfile.ZipFile(archive) as bundle:
                for name in pins["files"]:
                    path=stage/name
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with bundle.open(pins["prefix"]+name) as source, path.open("xb") as dest:
                        shutil.copyfileobj(source,dest)
            if not check_files(stage,pins):
                raise ValueError("Extracted Revit runner files differ from the release")
            stage.rename(target)
    if not check_files(target,pins):
        raise ValueError("The private Revit runner differs from the pinned release")
    runner=target/pins["runner"]
    verify_authenticode(runner)
    return runner
