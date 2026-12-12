"""Residential supply tree design and the common, data-only handoff to native authoring."""

import json
import math
from pathlib import Path

from . import residential_duty as duty, residential_geometry, workspace
from .source_refs import file_hash


def read(path):
    if not workspace.allowed(path):
        raise ValueError("Use a project input")
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    if not workspace.intake_output(path):
        raise ValueError("Use a fresh project output")
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8") as fp:
        json.dump(value, fp, ensure_ascii=False, allow_nan=False, indent=2)


def resolve(floor, order):
    loads, terms = duty.room_loads(floor, order)
    unit = duty.select(floor, order, terms)
    return loads, terms, residential_geometry.Layout(floor, order, unit)


def number(v):
    if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e6:
        raise ValueError("Invalid floor coordinate")
    return v


def point(v):
    x, y = v
    return [number(x), number(y)]


def validate(floor, order, raw):
    """Normalize both arms to a fixed vocabulary. Never execute submission content."""
    loads, terms, layout = resolve(floor, order)
    options, pick = raw["options"], raw["selected"]
    if (
        not isinstance(options, list)
        or not 3 <= len(options) <= 30
        or type(pick) != int
        or not 0 <= pick < len(options)
    ):
        raise ValueError("Expected 3 to 30 distinct options and a zero-based selection")
    rows, errors, seen = [], [], set()
    for i, o in enumerate(options):
        try:
            items = [
                dict(
                    tag=t["tag"],
                    room=t["room"],
                    l_s=number(t["l_s"]),
                    xy=point(t["xy"]),
                )
                for t in o["outlets"]
            ]
            opt = dict(
                unit_type=o["unit_type"],
                unit_xy=point(o["unit_xy"]),
                return_y=layout.ry,
                jog_y=number(o["jog_y"]),
                south_x=number(o["south_x"]),
                outlets=items,
            )
            layout.feasible(opt, terms)
            edited = dict(opt, outlets=duty.change(items, order["revision"]))
            layout.feasible(edited, duty.change(terms, order["revision"]))
            sig = (
                *opt["unit_xy"],
                opt["jog_y"],
                opt["south_x"],
                *sorted((p["tag"], *p["xy"]) for p in items),
            )
            if sig in seen:
                raise ValueError("Duplicate layout")
            seen.add(sig)
            if not isinstance(o.get("comparison"), dict) or not o["comparison"]:
                raise ValueError("Missing design comparison")
            rows.append(
                dict(
                    opt,
                    comparison=layout.score(opt),
                    revision_comparison=layout.score(edited),
                )
            )
        except (KeyError, ValueError, TypeError, IndexError) as exc:
            errors.append(f"Option {i}: {exc}")
    if errors:
        raise ValueError(" / ".join(errors))
    return dict(loads=loads, unit=layout.unit, options=rows, selected=pick)


def references(floor, order, loads, library):
    from .knowledge import case_search, starter

    if library is None:
        library = starter.library()
        if not library.is_dir():
            return {"status": "no_library"}
    current = dict(
        project=order["project"],
        rooms=floor["rooms"],
        evidence=dict(files={"architecture": floor["model_sha256"]}),
    )
    direct = {r["room"] for r in loads if r["treatment"] == "direct"}
    found = {}
    for row in floor["rooms"]:
        if row["number"] not in direct:
            continue
        query = dict(
            row,
            geometry="survey",
            level=floor["level"],
            height_m=row["height_mm"] / 1000,
        )
        if not case_search.use(query) or query["height_m"] <= 0:
            found[row["number"]] = {"status": "confirm_use_or_height"}
            continue
        result = case_search.select(
            library, current, query, scope="layout", limit=3, max_area_ratio=1.5
        )
        found[row["number"]] = {
            k: result[k]
            for k in ("status", "matches", "eligible", "excluded", "rejected")
        }
    return dict(
        status="searched",
        rooms=found,
        policy="Advisory only. No catalogued duties or coordinates transferred.",
    )


def rank(trials, fields):
    metrics = [
        [max(t[k][f] for k in ("comparison", "revision_comparison")) for f in fields]
        for t in trials
    ]
    ideal = [min(column) for column in zip(*metrics)]
    scores = [
        sum(value / best for value, best in zip(row, ideal)) / len(fields)
        for row in metrics
    ]
    return scores.index(min(scores)), scores


def design(inventory, brief, out, *, library=None):
    floor, order = read(inventory), read(brief)
    loads, terms, layout = resolve(floor, order)
    evidence = references(floor, order, loads, library)
    trials, rejected = layout.propose(terms)
    if len(trials) < 3:
        raise ValueError(
            "Fewer than three passing proposals. Review the route and constraints. "
            + str(rejected[:3])
        )
    fields = ("centreline_m", "critical_pa", "worst_mm")
    initial, _ = rank(trials, fields)
    improved = layout.refine(trials[initial], terms, fields)
    if improved:
        trials.append(improved)
    chosen, scores = rank(trials, fields)
    plan = dict(
        schema="bsa.residential-design/1",
        inputs=dict(floor=file_hash(inventory), order=file_hash(brief)),
        selected=chosen,
        options=trials,
        unit=layout.unit,
        loads=loads,
        case_search=evidence,
        ranking=dict(
            seed=initial,
            policy="Equal mean of worst-issue metrics divided by their column minima",
            fields=fields,
            scores=scores,
        ),
        rejected=rejected,
        limitations=[
            "Trial area allowances. No peak simulation, ventilation or wet exhaust.",
            "Boundary distance is not comfort, noise or throw verification. Costs unavailable.",
            "Return transfer paths, access, partition openings and fire strategy require review.",
            "Coordination families, not equipment procurement or certified fan curves.",
        ],
        unresolved_geometry=floor["no_solid"],
    )
    validate(floor, order, plan)
    write(out, plan)
    return dict(
        plan=str(out),
        option=chosen,
        options=len(trials),
        zones=len({t["room"] for t in terms}),
        supply_count=len(terms),
        supply_l_s=trials[chosen]["comparison"]["flow_l_s"],
        case_search=evidence["status"],
    )
