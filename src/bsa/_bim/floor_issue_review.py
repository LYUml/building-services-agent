"""Reconcile an issued branch design with its brief before issuing its sheets."""
import math

from . import air_design_review
from .air_design_pressure import critical_sections


def assess(brief, observed):
    spec, duties, rules = air_design_review.brief_inputs(brief)
    case = air_design_review.evaluate(spec, duties, rules, observed)
    pressure = critical_sections(case, observed)
    verdict = air_design_review.status([case, pressure]) if spec.get("require_pressure") else case["status"]
    return dict(status=verdict, findings=case["findings"], pressure=pressure,
                model_sha256=observed["model_sha256"], link_sha256=observed["link_sha256"])


def corrections(review, planned):
    owned = {r["tag"] for r in planned["branches"]}
    moves = []
    for finding in review["findings"]:
        if finding["status"] == "pass":
            continue
        marks = finding["components"]
        evidence = finding["evidence"]
        if (finding["check"] != "service_gap" or finding["status"] != "fail" or len(marks) != 1
                or marks[0] not in owned or evidence.get("obstructing_hvac_bounds") != []
                or evidence.get("missing_hvac_bounds") != []):
            raise ValueError("Unresolved design finding: " + str(finding))
        deficit = evidence["requirement"]["minimum_mm"] - evidence["measured_vertical_mm"]
        if not math.isfinite(deficit) or deficit <= 0:
            raise ValueError("Cannot derive a vertical correction from the measured clearance")
        moves.append(dict(mark=marks[0], raise_mm=math.ceil(deficit), element=evidence["element"]))
    if review["status"] != "pass" and not moves:
        raise ValueError("Unresolved design assessment: " + str(review["pressure"]))
    return moves
