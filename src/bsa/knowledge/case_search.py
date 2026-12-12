"""Cross-project retrieval with explicit evidence, separate from design acceptance."""
from collections import Counter
import math
from pathlib import Path
import re
import unicodedata

from bsa import workspace
from .bm25 import BM25Plus
from .cases import load, project_key


USES = {
    "office": ("office", "büro", "事務室", "办公室", "辦公室", "ofc"),
    "meeting": ("meeting", "conference", "besprechung", "会议室", "會議室", "会議室"),
    "corridor": ("corridor", "gang", "flur", "koridor", "廊下", "走廊"),
    "storage": ("storage", "lager", "储藏室", "倉庫"),
    "stair": ("stair", "stairs", "staircase", "stiegenhaus", "階段室", "楼梯间"),
    "kitchen": ("kitchen", "küche", "厨房", "廚房"),
    "toilet": ("toilet", "restroom", "tualettruum", "wc", "wc男", "wc女", "卫生间", "洗手间"),
    "bedroom": ("bedroom", "schlafen", "卧室", "臥室"),
}
ALIASES = {term: use for use, terms in USES.items() for term in terms}
GENERIC = {"room", "space", "unit", "mep", "area", "rm", "zimmer"}


def terms(room):
    text = unicodedata.normalize("NFKC", room["name"] or "").casefold()
    words = re.findall(r"[^\W\d_]+", text)
    return [ALIASES.get(word, word) for word in words if len(word) > 1 and word not in GENERIC]


def use(room):
    tokens = terms(room)
    named = set(tokens).intersection(USES)
    if len(named) == 1:
        return next(iter(named))
    if named:
        return None
    return " ".join(tokens) or None


def overlap(target, candidate):
    if project_key(target["project"]) == project_key(candidate["project"]):
        return "project_key"
    if set(target["evidence"]["files"].values()).intersection(candidate["evidence"]["files"].values()):
        return "source_bytes"
    for key in ("sample_family", "ifc_project"):
        if target.get(key) and target[key] == candidate.get(key):
            return key
    # Revit ProjectInformation.UniqueId can be inherited from a common template.
    identifiers = {r["uid"] for r in target["rooms"]}
    if any(r["uid"] in identifiers for r in candidate["rooms"]):
        return "shared_room_identity"
    return None


def eligible(room, scope):
    if room["geometry"] == "missing_or_ambiguous":
        return False
    if scope == "rooms":
        return True
    if scope in ("air", "layout"):
        return bool(room["terminals"])
    if scope == "reviewed":
        return room.get("review", {}).get("status") == "pass"
    return any(t["system"] == "SupplyAir" and t["connection"] == "reciprocal_contact"
               and t["flow_l_s"] is not None and t["flow_l_s"] > 0 for t in room["terminals"])


def describe(room):
    return {k: room[k] for k in ("uid", "number", "name", "level", "area_m2", "height_m", "geometry")}


def rank(target, candidates, limit):
    if not candidates:
        return []
    # Remove the query-constant delta term. It must not reward a missing word.
    model = BM25Plus([terms(room) for _, room in candidates], delta=0)
    raw = model.get_scores(terms(target))
    peak = max(raw) or 1
    matches = []
    for (case, room), text_score in zip(candidates, raw):
        area_ratio = room["area_m2"] / target["area_m2"]
        height_ratio = room["height_m"] / target["height_m"]
        score = .5 * math.exp(-abs(math.log(area_ratio))) + .25 * math.exp(-abs(math.log(height_ratio)))
        score += .25 * text_score / peak
        terminals = room["terminals"]
        supply = [t for t in terminals if t["system"] == "SupplyAir"]
        known = [t["flow_l_s"] for t in supply if t["flow_l_s"] is not None and t["flow_l_s"] > 0]
        observed = dict(terminal_count=len(terminals), supply_count=len(supply),
                        positive_supply_values=len(known),
                        associated_supply_l_s=round(sum(known), 6) if known and len(known) == len(supply) else None,
                        unassigned_in_model=case["counts"]["unassigned"],
                        examples=sorted(terminals, key=lambda t: (t["system"] != "SupplyAir", t["uid"]))[:4])
        if "review" in room:
            observed["native_review"] = room["review"]
        if "layout_evidence" in room:
            observed["layout_evidence"] = room["layout_evidence"]
        matches.append(dict(project=case["project"], case=case["directory"], score=round(score, 6),
            room=describe(room), reference=observed, attribution=case["attribution"], rights=case["rights"],
            files=case["evidence"]["files"], network_basis=case["network_basis"],
            differences=dict(area_m2=round(room["area_m2"]-target["area_m2"], 4),
                             height_m=round(room["height_m"]-target["height_m"], 4),
                             text_score=round(text_score, 6))))
    matches.sort(key=lambda x: (-x["score"], x["project"], x["case"], x["room"]["uid"]))
    return matches[:limit]


def find(library, target, room, *, scope="air", limit=5, max_area_ratio=2.0):
    library = Path(library).resolve()
    if not library.is_dir() or not workspace.allowed(library):
        raise ValueError("Select a project library directory")
    if (type(limit) is not int or not 1 <= limit <= 20 or scope not in ("rooms", "air", "supply", "reviewed", "layout")
            or type(max_area_ratio) not in (int, float) or not 1 <= max_area_ratio <= 10):
        raise ValueError("Use rooms, air, supply, reviewed or layout, limit 1–20 and area ratio 1–10")
    current = load(target)
    selected = [r for r in current["rooms"] if r["uid"] == room]
    if not selected:
        selected = [r for r in current["rooms"] if r["number"] == room]
    if len(selected) != 1:
        raise ValueError("Specify a unique target room UID or number")
    query = selected[0]
    return select(library, current, query, scope=scope, limit=limit, max_area_ratio=max_area_ratio)


def select(library, current, query, *, scope, limit, max_area_ratio):
    """Run the identical holdout and ranking rules on an index or live native inventory."""
    library = Path(library).resolve()
    if not library.is_dir() or not workspace.allowed(library):
        raise ValueError("Select a project library directory")
    if not eligible(query, "rooms") or not use(query):
        raise ValueError("Confirm target room geometry and unambiguous use before searching")
    excluded, candidates, rejected = [], [], Counter()
    seen = set()
    for folder in sorted(library.iterdir()):
        if not folder.is_dir() or folder.resolve().parent != library or not (folder / "case.json").is_file():
            continue
        case = load(folder)
        reason = overlap(current, case)
        identity = tuple(sorted(case["evidence"]["files"].values()))
        if reason or identity in seen:
            excluded.append(dict(case=folder.name, reason=reason or "duplicate_source"))
            continue
        if scope not in ("reviewed", "layout") or "admission" in case["evidence"] or case.get("ifc_project"):
            seen.add(identity)
        shortlist = []
        for reference in case["rooms"]:
            if use(reference) != use(query):
                rejected["other_use"] += 1
            elif not eligible(reference, scope):
                rejected["missing_evidence"] += 1
            elif not 1/max_area_ratio <= reference["area_m2"]/query["area_m2"] <= max_area_ratio:
                rejected["area_outside_filter"] += 1
            else:
                shortlist.append(reference)
        if scope == "layout":
            from .layout_patterns import evaluate
            decisions = evaluate(folder, case, shortlist)
            for reference in shortlist:
                assessment = decisions[reference["uid"]]
                if assessment["status"] == "pass":
                    candidates.append((case, dict(reference, layout_evidence=assessment)))
                else:
                    rejected[assessment["reason"]] += 1
        else:
            candidates.extend((case, reference) for reference in shortlist)
    result = rank(query, candidates, limit)
    return dict(schema="bsa.case-matches/1", target=describe(query), target_project=current["project"],
                use=use(query), scope=scope, max_area_ratio=max_area_ratio, eligible=len(candidates),
                excluded=excluded, rejected=dict(rejected), matches=result,
                status="references_found" if result else "no_eligible_reference",
                design_accepted=False, applicability="Inspect room associations and source conditions. "
                "Recalculate duties, clearances and pressure for the target. Scores are relative ranking only.")
