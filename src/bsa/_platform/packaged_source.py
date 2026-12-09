"""Identify installed source files for engineering replay, including wheel installs."""
import json
from hashlib import sha256
from pathlib import Path


def manifest(folder):
    record = json.loads((folder / "upstream.json").read_text(encoding="utf-8"))
    for name, expected in record["files"].items():
        if sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Packaged source differs from manifest: {folder.name}/{name}")
    return record


def sources(folder):
    return {folder / name for name in [*manifest(folder)["files"], "upstream.json"]}
