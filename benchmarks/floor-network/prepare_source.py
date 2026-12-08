"""Prepare one independent copy of the pinned Autodesk mechanical training floor."""
import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen


SPEC = json.loads(Path(__file__).with_name("brief.json").read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(output, archive=None):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"Use a new working directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        scratch = Path(scratch)
        if archive is None:
            archive = scratch / "source.zip"
            request = Request(SPEC["archive_url"], headers={"User-Agent": "BSA training sample"})
            with urlopen(request, timeout=90) as source, archive.open("xb") as dest:
                shutil.copyfileobj(source, dest)
        if digest(archive) != SPEC["archive_sha256"]:
            raise ValueError("Unexpected training archive hash")
        result = scratch / "floor"
        result.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            for name, expected in SPEC["model_sha256"].items():
                matches = [m for m in bundle.infolist() if Path(m.filename).name == name]
                if len(matches) != 1:
                    raise ValueError(f"Expected one archive member for {name}")
                target = result / name
                with bundle.open(matches[0]) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                if digest(target) != expected:
                    raise ValueError(f"Unexpected model hash for {name}")
        result.rename(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path, help="Reuse a previously downloaded, pinned ZIP")
    args = parser.parse_args()
    print(prepare(args.output, args.archive))
