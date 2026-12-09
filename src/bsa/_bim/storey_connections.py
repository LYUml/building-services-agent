"""Compare reciprocal native HVAC connector references and port locations on one storey."""
from collections import Counter
import json
import math
from pathlib import Path

from . import workspace
from .revit_storey_mcp import CATEGORIES
from .source_refs import file_hash


def reciprocal_port(ports, owner_id, origin, tolerance_mm):
    candidates = [port for port in ports if owner_id in port["connected_to"]]
    if len(candidates) == 1:
        return candidates[0], None
    nearby = [port for port in candidates if math.dist(port["origin"], origin) <= tolerance_mm]
    if len(nearby) == 1:
        return nearby[0], None
    return None, "ambiguous" if candidates else "one_sided"


def audit(groups, tolerance_mm):
    if type(tolerance_mm) not in (int, float) or not math.isfinite(tolerance_mm) or tolerance_mm < 0:
        raise ValueError("A finite nonnegative connector tolerance in mm is required")
    owners, locations = {}, {}
    for category, rows in groups.items():
        if category in ("Rooms", "Spaces"):
            continue
        for row in rows:
            owner_id = row["element_id"]
            if owner_id in owners:
                raise ValueError(f"Duplicate host HVAC member {owner_id}")
            ports = [port for port in row["mep"]["connectors"] if port["domain"] == "hvac"]
            owners[owner_id] = ports
            for port in ports:
                key = (owner_id, port["id"])
                xyz = port["origin"]
                if len(xyz) != 3 or not all(math.isfinite(v) for v in xyz) or key in locations:
                    raise ValueError(f"Invalid or duplicate native port {key}")
                locations[key] = xyz

    pairs, unresolved = {}, set()
    for owner_id, ports in owners.items():
        for port in ports:
            key = (owner_id, port["id"])
            peers = port["connected_to"]
            if not peers:
                unresolved.add((key, -1, "no_peer_id" if port["is_connected"] else "open"))
            for peer_id in peers:
                if peer_id not in owners:
                    unresolved.add((key, peer_id, "outside_storey"))
                    continue
                other, reason = reciprocal_port(owners[peer_id], owner_id, port["origin"], tolerance_mm)
                if other is not None:
                    back, reason = reciprocal_port(ports, peer_id, other["origin"], tolerance_mm)
                    if back is not port:
                        reason = reason or "ambiguous"
                if reason:
                    unresolved.add((key, peer_id, reason))
                    continue
                pair = tuple(sorted((key, (peer_id, other["id"]))))
                distance = math.dist(port["origin"], other["origin"])
                pairs[pair] = (distance, "coincident" if distance <= tolerance_mm else "offset")
    return locations, pairs, unresolved


def read_inventory(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "bsa.revit-storey-mcp/1" or data.get("coordinate_units") != "mm":
        raise ValueError("Native MCP storey inventories in millimetres are required")
    if set(data["groups"]) != set(CATEGORIES) or any(data["counts"][c] != len(data["groups"][c]) for c in CATEGORIES):
        raise ValueError("Incomplete native storey inventory")
    return data


def member_ids(data):
    return {(category, row.get("link_instance_id") or -1, row["element_id"], row["unique_id"])
            for category, rows in data["groups"].items() for row in rows}


def compare(before, after, *, tolerance_mm=0.1):
    first, second = (Path(path).resolve() for path in (before, after))
    if first == second or not all(workspace.allowed(path) for path in (first, second)):
        raise ValueError("Use two distinct native inventories in the selected project")
    old, new = read_inventory(first), read_inventory(second)
    if (old["level"], old["architecture"]) != (new["level"], new["architecture"]):
        raise ValueError("Native floor scope or architectural source changed")
    start, left, previously_unresolved = audit(old["groups"], tolerance_mm)
    finish, right, unresolved = audit(new["groups"], tolerance_mm)
    old_members, new_members = member_ids(old), member_ids(new)
    moved = [key for key in start.keys() & finish.keys() if math.dist(start[key], finish[key]) > tolerance_mm]
    offsets = [dict(ports=key, distance_mm=round(distance, 4))
               for key, (distance, status) in sorted(right.items()) if status == "offset"]
    return dict(level=old["level"], tolerance_mm=tolerance_mm,
                before_sha256=file_hash(first), after_sha256=file_hash(second),
                removed_members=sorted(old_members - new_members), added_members=sorted(new_members - old_members),
                removed_connections=sorted(left.keys() - right.keys()), added_connections=sorted(right.keys() - left.keys()),
                changed_alignment=sorted(key for key in left.keys() & right.keys() if left[key][1] != right[key][1]),
                removed_ports=sorted(start.keys() - finish.keys()), added_ports=sorted(finish.keys() - start.keys()),
                moved_ports=sorted(moved), resolved_references=sorted(previously_unresolved - unresolved),
                new_unresolved_references=sorted(unresolved - previously_unresolved),
                before_offsets=sum(status == "offset" for _, status in left.values()), after_offsets=len(offsets),
                observed_ports=len(finish), reciprocal_pairs=len(right), coincident_pairs=len(right)-len(offsets),
                offset_pairs=offsets, unresolved_reference_counts=dict(Counter(ref[2] for ref in unresolved)),
                unresolved_references=sorted(unresolved), native_reopen_verified=False)
