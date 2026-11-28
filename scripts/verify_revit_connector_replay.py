"""Compare three saved-model Horizun connector captures without contacting Revit."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


MM_PER_UNIT = {"mm": 1, "m": 1000, "feet": 304.8}


def read_snapshot(path, endpoints, coordinate_units):
    raw = path.read_bytes()
    data = json.loads(raw)
    document = data["document"]
    if not isinstance(document, str) or not document.strip():
        raise ValueError(f"{path.name}: missing document title")
    if "coordinate_units" in data and data["coordinate_units"] != coordinate_units:
        raise ValueError(f"{path.name}: coordinate units differ from the declared capture units")
    if (data["coverage_complete"] is not True or data["truncated"] is not False
            or data["include_links"] is not False or type(data["unreadable_total"]) is not int
            or data["unreadable_total"] != 0):
        raise ValueError(f"{path.name}: complete uncropped host-only readback required")
    result = {}
    for element, port_id in endpoints:
        rows = [r for r in data["rows"] if r["element_id"] == element and r["source_kind"] == "host"]
        if len(rows) != 1:
            raise ValueError(f"Missing or ambiguous host element {element}")
        row = rows[0]
        owner_id = row["unique_id"]
        if row["source_model"] != document or not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError(f"{path.name}: missing or mismatched host identity for element {element}")
        ports = [p for p in row["mep"]["connectors"] if p["id"] == port_id]
        if len(ports) != 1:
            raise ValueError(f"Missing or ambiguous connector {element}#{port_id}")
        connector = ports[0]
        origin = connector["origin"]
        peers = connector.get("connected_to", [])
        if (len(origin) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in origin)
                or connector["domain"] != "piping" or type(connector["is_connected"]) is not bool
                or not isinstance(peers, list) or any(type(peer) is not int for peer in peers)):
            raise ValueError(f"Invalid piping connector readback {element}#{port_id}")
        origin_mm = [value * MM_PER_UNIT[coordinate_units] for value in origin]
        if not all(math.isfinite(value) for value in origin_mm):
            raise ValueError(f"{path.name}: nonfinite millimetre coordinates")
        result[element] = dict(owner_unique_id=owner_id, connector_id=port_id,
                               origin_mm=origin_mm, peers=peers, connected=connector["is_connected"])
    return dict(sha256=sha256(raw).hexdigest(), document=document, elements=result)


def verify(before, disconnected, reconnected, endpoints, tolerance, coordinate_units):
    if coordinate_units not in MM_PER_UNIT:
        raise ValueError("Unknown coordinate units")
    if len({end[0] for end in endpoints}) != 2 or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Two distinct host elements and a positive finite millimetre tolerance required")
    snapshots = {stage: read_snapshot(path, endpoints, coordinate_units) for stage, path in (
        ("before", before), ("disconnected", disconnected), ("reconnected", reconnected))}
    if len({capture["document"] for capture in snapshots.values()}) != 1:
        raise ValueError("Capture document titles differ")
    a, b = (end[0] for end in endpoints)
    original = snapshots["before"]["elements"]
    issues = []
    for stage, capture in snapshots.items():
        observed = capture["elements"]
        capture["gap_mm"] = math.dist(observed[a]["origin_mm"], observed[b]["origin_mm"])
        if not math.isfinite(capture["gap_mm"]):
            raise ValueError(f"{stage}: nonfinite connector separation")
        if capture["gap_mm"] > tolerance:
            issues.append(dict(stage=stage, finding="connector_gap_exceeds_tolerance"))
        for element, peer in ((a, b), (b, a)):
            current, expected = observed[element], original[element]
            if current["owner_unique_id"] != expected["owner_unique_id"]:
                issues.append(dict(stage=stage, element=element, finding="owner_identity_changed"))
            if math.dist(current["origin_mm"], expected["origin_mm"]) > tolerance:
                issues.append(dict(stage=stage, element=element, finding="connector_moved"))
            linked = stage != "disconnected"
            if current["connected"] != linked or current["peers"] != ([peer] if linked else []):
                issues.append(dict(stage=stage, element=element, finding="unexpected_peer_state"))
    return dict(status="fail" if issues else "pass", tolerance_mm=tolerance,
                declared_coordinate_units=coordinate_units, snapshots=snapshots,
                issues=issues, design_accepted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "disconnected", "reconnected"):
        parser.add_argument(name, type=Path)
    for name in ("a", "b"):
        parser.add_argument("--" + name, required=True, nargs=2, type=int, metavar=("ELEMENT", "PORT"))
    parser.add_argument("--tolerance-mm", type=float, required=True)
    parser.add_argument("--coordinate-units", choices=MM_PER_UNIT, required=True,
                        help="Units used for all three native queries")
    args = parser.parse_args()
    try:
        result = verify(args.before, args.disconnected, args.reconnected,
                        (args.a, args.b), args.tolerance_mm, args.coordinate_units)
    except (ValueError, OSError, KeyError, TypeError, OverflowError) as error:
        parser.exit(2, f"Invalid connector replay evidence: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
