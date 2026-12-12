"""Private, independently replaceable cases. The case.json receipt is published last."""
from pathlib import Path
import re
import shutil

from bsa import workspace
from bsa.module_contract import read_json
from bsa.source_refs import file_hash
from .case_samples import SAMPLES, attribution

RIGHTS = ("local-authorized", "host-sample", "CC-BY-4.0")
SCHEMA = "bsa.model-case/1"


def project_key(project):
    if not isinstance(project, str) or not re.fullmatch(r"[\w.-]{1,96}", project):
        raise ValueError("Use a stable project key across all disciplines and revisions")
    return project.casefold()


def extract(model, out, project, rights, source, *, architecture=None, revit=None, runner=None):
    from .case_features import ifc_features, revit_features

    model, out = Path(model).resolve(), Path(out).resolve()
    link = Path(architecture).resolve() if architecture else None
    project = project_key(project)
    if rights not in RIGHTS or not isinstance(source, str) or not 1 <= len(source.strip()) <= 500:
        raise ValueError("Declare source attribution and local use rights")
    if not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a fresh case directory in the project")
    for path in [model, link] if link else [model]:
        if not workspace.allowed(path) or not path.is_file():
            raise ValueError("Select existing project model files")
    kind = model.suffix.lower()
    if kind not in (".rvt", ".ifc") or (link and kind != ".rvt"):
        raise ValueError("Use a saved RVT with optional architectural RVT, or one IFC")
    out.mkdir(parents=True)
    if kind == ".rvt":
        from .native import capture
        evidence = capture(model, link, out, revit, runner)
        observed = read_json(out / "native.json")
        features = revit_features(observed)
    else:
        folder = out / "source"
        folder.mkdir()
        original = file_hash(model)
        local = folder / model.name
        shutil.copyfile(model, local)
        if file_hash(local) != original:
            raise ValueError("IFC changed during copy")
        features = ifc_features(local)
        if file_hash(model) != original or file_hash(local) != original:
            raise ValueError("IFC changed during extraction")
        evidence = dict(files={model.name: original}, application="IfcOpenShell 0.8.5")
    return publish(out, project, rights, source, evidence, features)


def sample_identity(evidence):
    return next(((family, path) for family, path, digest in SAMPLES.values()
                 if digest in evidence["files"].values()), None)


def publish(out, project, rights, source, evidence, features):
    from bsa.storey_issue import write
    network = features.pop("network")
    identity = sample_identity(evidence)
    if identity:
        source = attribution(*identity)
        rights = "CC-BY-4.0"
    write(out / "network.json", network)
    write(out / "rooms.json", features)
    hashes = {name: file_hash(out / name) for name in ("rooms.json", "network.json")}
    if "observation_sha256" in evidence:
        hashes["native.json"] = evidence["observation_sha256"]
    receipt = dict(schema=SCHEMA, project=project, sample_family=identity[0] if identity else None,
                   rights=rights, attribution=source.strip(), counts=features["counts"], evidence=evidence,
                   data_sha256=hashes, network_basis=network["basis"], design_accepted=False)
    write(out / "case.json", receipt)
    return dict(receipt=str(out / "case.json"), **receipt)


def checked_file(folder, name):
    path = folder / name
    if not name or Path(name).name != name or path.resolve().parent != folder or not path.is_file():
        raise ValueError("Expected a local case file inside the selected directory")
    return path


def load(folder):
    folder = Path(folder).resolve()
    if not workspace.allowed(folder):
        raise ValueError("Case folder outside project")
    case = read_json(checked_file(folder, "case.json"))
    if case["schema"] != SCHEMA or case["rights"] not in RIGHTS:
        raise ValueError("Unknown case schema or rights")
    project_key(case["project"])
    evidence = case["evidence"]
    required = {"rooms.json", "network.json"}
    if "observation_sha256" in evidence:
        required.add("native.json")
        if evidence["revit_exit_code"] != 0 or case["data_sha256"].get("native.json") != evidence["observation_sha256"]:
            raise ValueError("Invalid Revit receipt")
    if set(case["data_sha256"]) != required or not evidence["files"]:
        raise ValueError("Incomplete model case")
    identity = sample_identity(evidence)
    if identity:
        # A re-labelled receipt cannot bypass the cross-discipline exclusion or attribution.
        case.update(sample_family=identity[0], rights="CC-BY-4.0", attribution=attribution(*identity))
    source = folder / "source"
    if source.resolve() != source:
        raise ValueError("Case sources must be local")
    for root, hashes in ((source, evidence["files"]), (folder, case["data_sha256"])):
        for name, expected in hashes.items():
            if file_hash(checked_file(root, name)) != expected:
                raise ValueError("Stale case evidence: " + name)
    features = read_json(folder / "rooms.json")
    if features["counts"] != case["counts"]:
        raise ValueError("Case counts disagree")
    for room in features["rooms"]:
        room.pop("review", None)
        room.pop("layout_evidence", None)
    if "admission" in evidence:
        from .case_admission import replay
        result = replay(folder, evidence, features)
        for room in features["rooms"]:
            if room["uid"] in result["reviewed_rooms"]:
                room["review"] = result
    return dict(case, rooms=features["rooms"], ifc_project=features.get("ifc_project"), directory=folder.name)


def verify(folder):
    record = load(folder)
    record.pop("rooms")
    return dict(record, integrity_pass=True, design_accepted=False)


def inspect(folder, *, section="rooms", uid=None, offset=0, limit=20):
    """Read a bounded page. A UID selects a room's terminals or a member's direct edges."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Use a nonnegative offset and a page of 1–50 records")
    if section not in ("rooms", "terminals", "sheets", "members", "edges", "exceptions"):
        raise ValueError("Unknown inspection section")
    if uid and section not in ("terminals", "edges"):
        raise ValueError("Use a room UID for terminals or a member UID for edges")
    folder = Path(folder).resolve()
    record = load(folder)
    if section == "exceptions":
        from .case_quality import exceptions
        rows = exceptions(folder, record)
    elif section == "rooms":
        rows = [dict({k: v for k, v in r.items() if k != "terminals"}, terminal_count=len(r["terminals"]))
                for r in record["rooms"]]
    elif section == "sheets":
        rows = read_json(folder / "rooms.json")["sheets"]
    elif section == "terminals":
        if uid and uid not in {r["uid"] for r in record["rooms"]}:
            raise ValueError("Unknown room UID")
        rows = [dict(t, room_uid=r["uid"]) for r in record["rooms"] if not uid or r["uid"] == uid
                for t in r["terminals"]]
    else:
        network = read_json(folder / "network.json")
        if section == "members":
            rows = network["elements"]
        else:
            if uid and uid not in {e["uid"] for e in network["elements"]}:
                raise ValueError("Unknown member UID")
            rows = [e for e in network["edges"] if not uid or uid in e["owners"]]
    return dict(project=record["project"], section=section, offset=offset, total=len(rows),
                records=rows[offset:offset+limit], source=record["evidence"]["files"],
                basis=record["network_basis"], design_accepted=False)
