"""Reconcile a selected straight-pipe route with a reopened native schedule."""
import argparse
import csv
from hashlib import sha256
import json
import math
import re
from pathlib import Path

from . import workspace
from .source_refs import file_hash

FEET_TO_MM = 304.8
CATEGORIES = {"Pipes", "Pipe Fittings"}


def positive(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("Expected a finite positive number")
    return value


def capture(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    document = data["document"]
    if not isinstance(document, str) or not document.strip() or data.get("coordinate_units", "mm") != "mm":
        raise ValueError("Expected a named millimetre capture")
    if (data["coverage_complete"] is not True or data["include_links"] is not False
            or data["truncated"] is not False or not data["rows"]
            or data["unreadable_total"] != 0):
        raise ValueError("Expected a complete host-only element capture")
    elements = {}
    owners = set()
    for row in data["rows"]:
        owner = row["element_id"]
        uid = row["unique_id"]
        if (row["source_kind"] != "host" or row["source_model"] != data["document"]
                or row["category"] not in CATEGORIES or not uid or uid in elements
                or type(owner) is not int or owner in owners):
            raise ValueError("Expected unique host pipes and pipe fittings")
        elements[uid] = row
        owners.add(owner)
    return document, elements, sha256(raw).hexdigest()


def parameter(row, name, storage):
    parameter = row["parameters"][name]
    if not parameter["exists"] or parameter["scope"] != "instance" or parameter["storage_type"] != storage:
        raise ValueError(f"Missing usable instance parameter {name}")
    return parameter["raw"]


def observe(row):
    ports = {}
    for p in row["mep"]["connectors"]:
        cid = p["id"]
        origin = p["origin"]
        peers = p.get("connected_to", [])
        if (type(cid) is not int or cid in ports or p["domain"] != "piping" or p["shape"] != "round"
                or len(origin) != 3 or not all(type(v) in (int, float) and math.isfinite(v) for v in origin)
                or type(p["is_connected"]) is not bool or not isinstance(peers, list)
                or not all(type(owner) is int for owner in peers) or len(peers) > 1
                or bool(peers) != p["is_connected"]):
            raise ValueError("Invalid or ambiguous native round piping connector")
        ports[cid] = dict(origin_mm=origin, peer_owner=next(iter(peers), None),
                          nominal_diameter_mm=positive(p["diameter"]), flow_direction=p.get("flow_direction"))
    if len(ports) != 2:
        raise ValueError("Scope requires exactly two native ports per pipe or fitting")
    return ports


def verify(before, reopened, tolerance):
    tolerance = positive(tolerance)
    baseline_document, original, baseline_hash = capture(before)
    document, current, current_hash = capture(reopened)
    if baseline_document != document:
        raise ValueError("Capture document titles differ")
    if original.keys() != current.keys():
        raise ValueError("Selected host UniqueIds changed")
    rows = []
    ports_by_owner = {}
    marks = set()
    for uid, row in current.items():
        old = original[uid]
        identity = ("category", "element_id", "type_id", "family", "type", "level")
        if any(old[field] != row[field] for field in identity):
            raise ValueError(f"Native element identity changed for {uid}")
        mark = parameter(row, "Mark", "String")
        if not isinstance(mark, str) or not mark.strip() or mark in marks:
            raise ValueError("Expected unique nonempty schedule marks")
        if mark != parameter(old, "Mark", "String"):
            raise ValueError(f"Native mark changed across save/reopen for {uid}")
        marks.add(mark)
        ports = observe(row)
        previous = observe(old)
        if previous.keys() != ports.keys():
            raise ValueError(f"Connector IDs changed for {mark}")
        for cid, port in ports.items():
            for field in ("peer_owner", "flow_direction"):
                if port[field] != previous[cid][field]:
                    raise ValueError(f"Connector {field} changed for {mark}#{cid}")
            if (math.dist(port["origin_mm"], previous[cid]["origin_mm"]) > tolerance
                    or abs(port["nominal_diameter_mm"] - previous[cid]["nominal_diameter_mm"]) > tolerance):
                raise ValueError(f"Connector geometry changed for {mark}#{cid}")
        length = None
        sizes = {p["nominal_diameter_mm"] for p in ports.values()}
        diameter = next(iter(sizes)) if len(sizes) == 1 else None
        system = parameter(row, "System Type", "ElementId")
        if system != parameter(old, "System Type", "ElementId"):
            raise ValueError(f"Native system type changed for {mark}")
        if row["category"] == "Pipes":
            length = positive(parameter(row, "Length", "Double")) * FEET_TO_MM
            diameter = positive(parameter(row, "Diameter", "Double")) * FEET_TO_MM
            old_length = positive(parameter(old, "Length", "Double")) * FEET_TO_MM
            old_diameter = positive(parameter(old, "Diameter", "Double")) * FEET_TO_MM
            if (parameter(row, "Reference Level", "ElementId") != parameter(old, "Reference Level", "ElementId")
                    or abs(diameter - old_diameter) > tolerance):
                raise ValueError(f"Native pipe level or diameter changed for {mark}")
            chord = math.dist(*(p["origin_mm"] for p in ports.values()))
            if abs(length - chord) > tolerance or abs(length - old_length) > tolerance:
                raise ValueError(f"Native straight centreline length does not reconcile for {mark}")
            if any(abs(diameter - p["nominal_diameter_mm"]) > tolerance for p in ports.values()):
                raise ValueError(f"Native nominal diameter does not reconcile for {mark}")
        ports_by_owner[row["element_id"]] = ports
        rows.append(dict(mark=mark, category=row["category"], element_id=row["element_id"],
                         unique_id=uid, family=row["family"], type=row["type"], level=row["level"], system_type_id=system,
                         centreline_length_mm=length, nominal_diameter_mm=diameter, ports=ports))
    for owner, ports in ports_by_owner.items():
        for cid, port in ports.items():
            peer = port["peer_owner"]
            if peer is None:
                continue
            matches = [peer_port for peer_port in ports_by_owner.get(peer, {}).values()
                       if peer != owner and peer_port["peer_owner"] == owner
                       and math.dist(port["origin_mm"], peer_port["origin_mm"]) <= tolerance]
            if len(matches) != 1:
                raise ValueError(f"Unresolved reciprocal port for {owner}#{cid}")
    return dict(status="pass", document=document, baseline_capture_sha256=baseline_hash, reopened_capture_sha256=current_hash,
                elements=sorted(rows, key=lambda row: row["mark"]), design_accepted=False)


def reconcile_schedule(path, result, rounding):
    rounding = positive(rounding)
    raw = path.read_bytes()
    schedule = json.loads(raw)
    coverage = schedule["federated_coverage"]
    sources = coverage["sources"]
    if (schedule["include_links"] is not False or schedule["truncated"] is not False
            or coverage["coverage_complete"] is not True or len(sources) != 1
            or sources[0]["source_kind"] != "host" or sources[0]["source_model"] != result["document"]):
        raise ValueError("Expected a complete host-only native schedule for the reopened document")
    rows = schedule["body"]
    headings = ["Mark", "Length (mm)", "Diameter (mm)"]
    if (schedule["body_rows"] != len(rows) or schedule["body_columns"] != len(headings)
            or not rows or rows[0] != headings or any(len(row) != len(headings) for row in rows)):
        raise ValueError("Expected three native schedule columns with explicit millimetre headings")
    expected = {r["mark"]: r for r in result["elements"] if r["category"] == "Pipes"}
    seen = set()
    for mark, length, diameter in rows[1:]:
        if (mark, length, diameter) == ("", "", ""):
            continue
        if mark in seen or mark not in expected:
            raise ValueError(f"Unexpected or duplicate native schedule mark {mark!r}")
        seen.add(mark)
        for displayed, field in ((length, "centreline_length_mm"), (diameter, "nominal_diameter_mm")):
            value = expected[mark][field]
            if (not isinstance(displayed, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", displayed)
                    or abs(float(displayed) - value) > rounding / 2 + 4 * math.ulp(value)):
                raise ValueError(f"Native schedule {field} differs from reopened element {mark}")
    if not expected or seen != expected.keys():
        raise ValueError("Native schedule omits a selected pipe")
    return dict(id=schedule["schedule_id"], name=schedule["name"],
                capture_sha256=sha256(raw).hexdigest(), matched_pipes=len(seen), rounding_step_mm=rounding)


def run(manifest):
    """Verify host-recorded evidence locally. The receipt does not authenticate the host."""
    root = (workspace.project_root() or workspace.ROOT / "runs").resolve()
    manifest = Path(manifest).resolve()
    if not manifest.is_relative_to(root) or workspace.protected(manifest):
        raise ValueError("Revit schedule manifest must be in the selected project")
    raw = manifest.read_bytes()
    manifest_hash = sha256(raw).hexdigest()
    try:
        spec = json.loads(raw)
        if set(spec) != {"schema", "host", "model", "before", "reopened", "native_schedule",
                         "tolerance_mm", "schedule_rounding_mm"} or spec["schema"] != "bsa.revit-schedule-replay/1":
            raise ValueError("Expected bsa.revit-schedule-replay/1 manifest")
        host = spec["host"]
        if (set(host) != {"active_document_path", "revit_build", "bridge_commit", "coordinate_units"}
                or host["coordinate_units"] != "mm"
                or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", host["revit_build"])
                or not re.fullmatch(r"[0-9a-f]{40}", host["bridge_commit"])):
            raise ValueError("Host record requires Revit build, bridge commit, active RVT path and mm")
        paths = {}
        for key in ("model", "before", "reopened", "native_schedule"):
            entry = spec[key]
            if set(entry) != {"path", "sha256"} or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
                raise ValueError(f"Expected one relative path and SHA-256 for {key}")
            relative = Path(entry["path"])
            if relative.is_absolute() or relative.anchor or ".." in relative.parts:
                raise ValueError(f"Use a project-relative evidence path for {key}")
            path = (manifest.parent / relative).resolve()
            if not path.is_relative_to(root) or workspace.protected(path):
                raise ValueError(f"Evidence path escapes the selected project for {key}")
            if file_hash(path) != entry["sha256"]:
                raise ValueError(f"Evidence hash differs for {key}")
            paths[key] = path
        if (paths["model"].suffix.lower() != ".rvt" or len(set(paths.values())) != len(paths)
                or not Path(host["active_document_path"]).is_absolute()
                or Path(host["active_document_path"]).resolve() != paths["model"]):
            raise ValueError("Require distinct evidence files and the exact host RVT path")
        result = verify(paths["before"], paths["reopened"], spec["tolerance_mm"])
        if result["document"] != paths["model"].stem:
            raise ValueError("Capture title differs from the declared RVT")
        result["native_schedule"] = reconcile_schedule(paths["native_schedule"], result, spec["schedule_rounding_mm"])
        if (result["baseline_capture_sha256"] != spec["before"]["sha256"]
                or result["reopened_capture_sha256"] != spec["reopened"]["sha256"]
                or result["native_schedule"]["capture_sha256"] != spec["native_schedule"]["sha256"]
                or file_hash(paths["model"]) != spec["model"]["sha256"]
                or file_hash(manifest) != manifest_hash):
            raise ValueError("Revit replay input changed during verification")
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError(f"Invalid Revit schedule replay evidence: {error}") from error
    return dict(**result, manifest_sha256=manifest_hash, model_sha256=spec["model"]["sha256"],
                host_declaration=host, native_operation_independently_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("reopened", type=Path)
    parser.add_argument("--coordinate-units", choices=["mm"], required=True,
                        help="Units requested for connector coordinates in both native captures")
    parser.add_argument("--tolerance-mm", required=True, type=float)
    parser.add_argument("--native-schedule", type=Path)
    parser.add_argument("--schedule-rounding-mm", type=float)
    parser.add_argument("--csv", type=Path, help="Fresh external CSV table")
    args = parser.parse_args()
    try:
        result = verify(args.before, args.reopened, args.tolerance_mm)
        if (args.native_schedule is None) != (args.schedule_rounding_mm is None):
            raise ValueError("Provide both the native schedule capture and its declared rounding step")
        if args.native_schedule is not None:
            result["native_schedule"] = reconcile_schedule(args.native_schedule, result, args.schedule_rounding_mm)
        if args.csv is not None:
            columns = list(result["elements"][0])
            with args.csv.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, columns)
                writer.writeheader()
                for row in result["elements"]:
                    writer.writerow({**row, "ports": json.dumps(row["ports"])})
        print(json.dumps(result, indent=2, allow_nan=False))
    except (KeyError, TypeError, ValueError, OSError, OverflowError) as error:
        parser.exit(2, f"Invalid route evidence: {error}\n")


if __name__ == "__main__":
    main()
