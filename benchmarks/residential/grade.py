"""Second implementation of selected brief checks. No design, graph or scoring imports from BSA."""

import argparse
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, what):
    if not test:
        raise ValueError(what)


def schedule(floor, order):
    basis = order["basis"]
    watts = defaultdict(float)
    for space in floor["rooms"]:
        key = space["number"]
        (kind,) = [
            k
            for k, values in order["use_keywords"].items()
            if any(w.lower() in space["name"].lower() for w in values)
        ]
        if key == order["plant"] or kind in order["excluded_uses"]:
            continue
        # Use measured native areas here, independent of the room reconstruction.
        watts[order["transfer_to"].get(key, key)] += (
            space["area_m2"] * basis["cooling_w_m2"][kind]
        )
    limit = math.floor(
        order["targets"]["max_effective_m_s"]
        * 1000
        * order["outlet"]["effective_area_m2"]
    )
    flows = {}
    for key, value in watts.items():
        q = math.ceil(
            1000
            * value
            * basis["sensible_fraction"]
            / basis["temperature_difference"]
            / basis["specific_heat"]
            / basis["density"]
        )
        n = (q + limit - 1) // limit
        for i in range(n):
            flows[f"SA-{key}-{i + 1}"] = q // n + int(i < q % n)
    return flows


def inspect_air(data, flows):
    by_id = {e["id"]: e for e in data["elements"]}
    by_tag = {e["mark"]: e for e in by_id.values()}
    expected = dict(flows, **{"RA-01": sum(flows.values())})
    actual = {
        e["mark"]: e["flow_l_s"]
        for e in by_id.values()
        if e["category"] == "OST_DuctTerminal"
    }
    require(actual == expected, "per-outlet allocation")
    cells = {s[0]: s[-1] for s in data["view_data"]["schedule"] if s and s[0] in actual}
    require(
        cells == {k: f"{v:.1f} L/s" for k, v in expected.items()}, "terminal schedule"
    )
    labels = {
        e["text"].split()[0]: e["text"].split()[1] for e in data["view_data"]["notes"]
    }
    require(labels == {k: str(v) for k, v in expected.items()}, "outlet annotations")
    # Collapse only passive two-way components. Remove equipment, then flood from each
    # equipment socket separately and demand a reciprocal, unique path to every outlet.
    adj = defaultdict(set)
    root = by_tag["AH-01"]["id"]
    starts = {}
    for owner, row in by_id.items():
        for port in row["ports"]:
            require(len(port["peers"]) == 1, "physical disconnect")
            target, other = port["peers"][0]
            require(
                target in by_id
                and any(
                    p["id"] == other and p["peers"] == [[owner, port["id"]]]
                    for p in by_id[target]["ports"]
                ),
                "physical disconnect",
            )
            if owner == root:
                starts[port["direction"]] = target
            elif target != root:
                adj[owner].add(target)
    traced = set()
    for direction, tags in [("Out", set(flows)), ("In", {"RA-01"})]:
        todo = [starts[direction]]
        reached = set()
        while todo:
            item = todo.pop()
            if item in reached:
                continue
            reached.add(item)
            todo.extend(adj[item] - reached)
        require(
            not traced.intersection(reached)
            and sum(len(adj[i]) for i in reached) == 2 * (len(reached) - 1),
            "short or loop",
        )
        traced.update(reached)
        require(
            {
                by_id[i]["mark"]
                for i in reached
                if by_id[i]["category"] == "OST_DuctTerminal"
            }
            == tags,
            "wrong equipment port",
        )
    require(traced | {root} == set(by_id), "orphan members")
    require(not data["coordination"]["conflicts"], "linked model conflict")
    for system in data["pressure"]["systems"]:
        subtotal = sum(
            s["total_loss_pa"]
            for s in system["sections"]
            if s["number"] in system["critical_numbers"]
        )
        require(abs(subtotal - system["critical_pa"]) < 0.01, "loss sum")
    return by_tag


def counterexamples(base, flows):
    a, b = list(flows)[:2]

    def delta(data):
        for e in data["elements"]:
            e["flow_l_s"] = e.get("flow_l_s", 0) + (
                1 if e["mark"] == a else -1 if e["mark"] == b else 0
            )

    def cut(data):
        next(e for e in data["elements"] if e["mark"] == a)["ports"][0]["peers"].clear()

    def stale(data):
        data["view_data"]["notes"][0]["text"] = "stale 0"

    tested = []
    for fn, reason in [
        (cut, "physical disconnect"),
        (delta, "per-outlet allocation"),
        (stale, "outlet annotations"),
    ]:
        data = deepcopy(base)
        fn(data)
        try:
            inspect_air(data, flows)
        except ValueError as error:
            require(str(error) == reason, str(error))
            tested.append(reason)
        else:
            raise ValueError("Undetected " + reason)
    return tested


def grade(inventory, out):
    import ezdxf
    import pymupdf

    order = read(HERE / "order.json")
    floor = read(inventory)
    result = read(out / "issue.json")
    require(
        floor["model_sha256"]
        == digest(out / "Building.rvt")
        == order["building_sha256"],
        "source model",
    )
    require(
        result["floor_sha256"] == digest(inventory)
        and result["brief_sha256"] == digest(HERE / "order.json"),
        "input drift",
    )
    require(
        result["revit_exit_code"] == 0 and result["saved_closed_reopened"],
        "host receipt",
    )
    flows = schedule(floor, order)
    revision = order["revision"]
    tag = revision["tag"]
    records = []
    for key, name in [("base", "Air.rvt"), ("changed", "Revised.rvt")]:
        record = result["issues"][key]
        require(digest(out / name) == record["model_sha256"], "model changed")
        observation = out / (key + ".json")
        require(digest(observation) == record["readback_sha256"], "readback changed")
        data = read(observation)
        if key == "changed":
            flows[tag] += revision["extra_l_s"]
        members = inspect_air(data, flows)
        if key == "base":
            tests = counterexamples(data, flows)
            first = members
        else:
            require(
                {k: v["uid"] for k, v in first.items()}
                == {k: v["uid"] for k, v in members.items()},
                "replaced",
            )
            for label in flows:
                goal = list(first[label]["xyz_mm"])
                if label == tag:
                    goal[0] += revision["east_delta_mm"]
                require(math.dist(goal, members[label]["xyz_mm"]) < 0.1, "location")
        cad = record["cad"]
        (dwg,) = (out / (key + "-drawing")).glob("*.dwg")
        readback = out / (key + "-reopen")
        require(
            digest(dwg) == cad["dwg_sha256"]
            and digest(readback / "plot.pdf") == cad["plot_sha256"],
            "DWG or plot changed",
        )
        model = ezdxf.readfile(readback / "source-export.dxf").modelspace()
        (dimension,) = model.query("DIMENSION")
        x = members[tag]["xyz_mm"][0]
        width = abs(members["SA-M1"]["path_mm"][0][0] - x)
        require(abs(dimension.get_measurement() - width) < 0.1, "dimension")
        blocks = [
            e
            for e in model.query("INSERT")
            if e.dxf.name.startswith("M_Supply Diffuser")
            and e.dxf.name.endswith("-L1 air distribution")
        ]
        require(
            len(blocks) == len(flows)
            and all(
                any(
                    math.dist(e.dxf.insert.xyz[:2], members[k]["xyz_mm"][:2]) < 0.1
                    for e in blocks
                )
                for k in flows
            ),
            "DWG blocks",
        )
        with pymupdf.open(readback / "plot.pdf") as doc:
            plot = " ".join(doc[0].get_text().split())
            for label, q in flows.items():
                require(f"{label} {q} L/s" in plot, "printed duty")
        records.append(
            dict(
                flow_l_s=sum(flows.values()),
                outlets=len(flows),
                members=len(members),
                branch_mm=round(members[tag + "-B"]["native_length_mm"], 2),
                span_mm=round(width, 2),
                selected_l_s=flows[tag],
                straight_m=round(
                    sum(v.get("native_length_mm", 0) for v in members.values()) / 1000,
                    4,
                ),
                system_pa={
                    s["name"]: round(s["critical_pa"], 5)
                    for s in data["pressure"]["systems"]
                },
                partition_contacts=len(data["coordination"]["crossings"]),
                rvt=digest(out / name),
                dwg=digest(dwg),
                autocad_plot=digest(readback / "plot.pdf"),
            )
        )
    require(
        abs(
            records[1]["branch_mm"]
            - records[0]["branch_mm"]
            + revision["east_delta_mm"]
        )
        < 0.1,
        "branch did not resize",
    )
    with pymupdf.open(out / "Performance.pdf") as doc:
        require(
            len(doc) >= 4 and records[1]["rvt"] in doc[0].get_text(),
            "report provenance",
        )
    chosen = result["alternatives"][result["selected"]]
    return dict(
        automated="pass",
        rooms=len(floor["rooms"]),
        supply_zones=len(set(k.split("-")[1] for k in flows)),
        inventory_sha256=digest(inventory),
        order_sha256=result["brief_sha256"],
        plan_sha256=result["proposal_sha256"],
        alternatives=len(result["alternatives"]),
        index=result["selected"],
        states=records,
        worst_boundary_mm=round(chosen["revision_comparison"]["worst_mm"], 2),
        trial_pa=round(chosen["revision_comparison"]["critical_pa"], 4),
        detected=tests,
        engineering_approval=False,
        visual_review="separate",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    print(json.dumps(grade(a.inventory, a.output), indent=2))
