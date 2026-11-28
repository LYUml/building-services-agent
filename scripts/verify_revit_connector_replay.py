"""Compare three saved-model Horizun connector captures without contacting Revit."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


def read_snapshot(path, endpoints):
    raw = path.read_bytes()
    data = json.loads(raw)
    if data["coverage_complete"] is not True or data.get("truncated") or data.get("unreadable_total"):
        raise ValueError("Complete uncropped native element readback required")
    result = {}
    for element, port_id in endpoints:
        rows = [r for r in data["rows"] if r["element_id"] == element and r["source_kind"] == "host"]
        if len(rows) != 1 or not rows[0]["unique_id"]:
            raise ValueError(f"Missing or ambiguous host element {element}")
        row = rows[0]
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
        result[element] = dict(owner_unique_id=row["unique_id"], connector_id=port_id,
                               origin_mm=origin, peers=peers, connected=connector["is_connected"])
    return dict(sha256=sha256(raw).hexdigest(), elements=result)


def verify(before, disconnected, reconnected, endpoints, tolerance):
    if len({end[0] for end in endpoints}) != 2 or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Two distinct host elements and a positive finite millimetre tolerance required")
    snapshots = {stage: read_snapshot(path, endpoints) for stage, path in (
        ("before", before), ("disconnected", disconnected), ("reconnected", reconnected))}
    a, b = (end[0] for end in endpoints)
    original = snapshots["before"]["elements"]
    issues = []
    for stage, capture in snapshots.items():
        observed = capture["elements"]
        capture["gap_mm"] = math.dist(observed[a]["origin_mm"], observed[b]["origin_mm"])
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
                snapshots=snapshots, issues=issues, design_accepted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "disconnected", "reconnected"):
        parser.add_argument(name, type=Path)
    for name in ("a", "b"):
        parser.add_argument("--" + name, required=True, nargs=2, type=int, metavar=("ELEMENT", "PORT"))
    parser.add_argument("--tolerance-mm", type=float, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.before, args.disconnected, args.reconnected, (args.a, args.b), args.tolerance_mm)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
