"""Committed source and immutable text references shipped in a BSA release ZIP."""
import hashlib
import json
from pathlib import Path
import re
import zipfile


PACK = ".bsa-references.zip"
MANIFEST = ".bsa-release.json"


def metadata(root):
    path = root / MANIFEST
    if not path.is_file():
        return None
    info = json.loads(path.read_text(encoding="utf-8"))
    if info.get("schema") != "bsa.release-source/2":
        return None
    if not re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", info["commit"]):
        raise ValueError("Invalid release commit")
    return info


def inventory(root, info):
    with (root / PACK).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != info["reference_pack_sha256"]:
            raise ValueError("The shipped reference pack differs from the release manifest")
        with zipfile.ZipFile(stream) as archive:
            index = json.loads(archive.read("index.json"))
    if index["commit"] != info["commit"]:
        raise ValueError("The reference pack identifies a different release")
    return index["files"]


def blob(data, revision):
    algo = "sha1" if len(revision) == 40 else "sha256"
    return hashlib.new(algo, f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def verify(root, info):
    for name, (oid, size) in inventory(root, info).items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"Missing or changed release source: {name}")
        if blob(path.read_bytes(), info["commit"]) != oid:
            raise ValueError(f"Changed release source: {name}")


def read_blob(root, oid, revision):
    with zipfile.ZipFile(root / PACK) as archive:
        data = archive.read("blobs/" + oid)
    if blob(data, revision) != oid:
        raise ValueError("Packed reference differs from the committed blob")
    return data
