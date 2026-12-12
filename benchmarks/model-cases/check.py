"""Read the CLI as a client. Compare results with IFC and earlier independent host evidence."""
import argparse
import asyncio
from collections import Counter
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape as shape


ROOT = Path(__file__).resolve().parents[2]
PUBLIC = {"esplan", "clinic-hvac"}
FULL = PUBLIC | {"clinic-architecture", "duplex-architecture", "duplex-mep", "gold", "snow", "blind", "sales", "jp"}


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cli(*args):
    proc = subprocess.run([sys.executable, "-X", "utf8", "-m", "bsa.cli", "knowledge", *args],
                          check=True, stdout=subprocess.PIPE, encoding="utf-8")
    record = json.loads(proc.stdout)
    require(record["design_accepted"] is False, "A reference must never certify a design")
    return record


async def compare_stdio(library, queries):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", "-m", "bsa.mcp_server"],
                                   env=dict(os.environ, BSA_PROJECT_ROOT=str(library.parent)))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            for trial, result in queries:
                name = trial["case"]
                args = dict(library=library.name, target=f"{library.name}/{name}",
                            room=trial["room"], scope=trial["scope"])
                res = await session.call_tool("bsa_find_model_cases", args)
                require(not res.isError, "MCP error for " + name)
                require((res.structuredContent or json.loads(res.content[0].text)) == result,
                        "MCP and CLI discrepancy " + name)
                trial["mcp_equal"] = True


def independent_space(library, name, room, count):
    path, = (library / name / "source").glob("*.ifc")
    model = ifcopenshell.open(str(path))
    spaces = model.by_type("IfcSpace")
    require(len(spaces) == count, name + " space count")
    space, = [s for s in spaces if s.Name == room["number"]]
    require(space.GlobalId == room["uid"] and space.LongName == room["name"], "Space identification")
    geometry = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), space)
    # These two spaces are prisms. Volume divided by height is independent
    # of the triangle projection and polygon union in the BSA reader.
    z = shape.get_z(geometry.geometry)
    area = shape.get_volume(geometry.geometry) / z
    require(abs(area - room["area_m2"]) < 1e-5 and abs(z - room["height_m"]) < 1e-5, "Prism geometry")
    ids = sorted(item.id() for rel in space.ContainsElements for item in rel.RelatedElements
                 if item.is_a("IfcFlowTerminal"))
    return dict(case=name, number=space.Name, volume_over_height_m2=round(area, 6),
                z_span_m=round(z, 6), contained_flow_terminal_ids=ids)


def native_check(library, match):
    control = read(ROOT / "docs/evidence/windows-beta6-acceptance.json")["normal_issue"]
    order = read(ROOT / "benchmarks/issued-revision/golden-nugget.json")
    require(order["files"] == match["files"], "Golden Nugget source fingerprints")
    t, = match["reference"]["examples"]
    for key in ("id", "uid", "mark"):
        require(t[key] == control["terminal_" + key], "Independent terminal identity")
    require(abs(t["flow_l_s"] - control["initial_l_s"]) < .0001 and
            math.dist(t["point_mm"], control["initial_xyz_mm"]) < .001 and
            t["sections_mm"] == [control["terminal_neck_mm"]], "Independent flow, location and section")
    edge, = cli("case-inspect", library / "gold", "--section", "edges", "--uid", t["uid"])["records"]
    raw = read(library / "gold/native.json")
    by_uid = {e["uid"]: e for e in raw["elements"]}
    a, b = [by_uid[uid] for uid in edge["owners"]]
    first, second = [next(p for p in e["ports"] if p["id"] == i)
                     for e, i in zip((a, b), edge["ports"])]
    distance = math.dist(first["xyz_mm"], second["xyz_mm"])
    require([b["id"], second["id"]] in first["peers"] and [a["id"], first["id"]] in second["peers"]
            and distance == edge["origin_distance_mm"] == 0 and t["uid"] in edge["owners"], "Raw port contacts")
    return dict(control="docs/evidence/windows-beta6-acceptance.json#normal_issue", terminal_id=t["id"],
                mark=t["mark"], location_tolerance_mm=.001, diameter_mm=t["sections_mm"][0][0],
                previous_initial_l_s=control["initial_l_s"], retrieved_l_s=t["flow_l_s"],
                adjacent_ids=[a["id"], b["id"]], port_ids=edge["ports"], origin_gap_mm=distance)


def run(library, stdio=False):
    names = {f.parent.name for f in library.glob("*/case.json")}
    require(names in (PUBLIC, FULL), "Use the documented two-case or ten-case library")
    full = names == FULL
    summaries = {}
    totals = Counter()
    for name in sorted(names):
        case = cli("case-verify", library / name)
        require(case["integrity_pass"], name)
        counts, evidence = case["counts"], case["evidence"]
        require(counts["terminals"] == counts["associated"] + counts["unassigned"], name)
        totals.update(counts)
        summaries[name] = dict(project=case["project"], rights=case["rights"], counts=counts,
                               source_sha256=sorted(evidence["files"].values()), reader=evidence["application"])
        if case["sample_family"]:
            summaries[name]["attribution"] = case["attribution"]
        else:
            require(evidence["revit_exit_code"] == 0, "Native reader exit")
            summaries[name]["revit_exit_code"] = evidence["revit_exit_code"]
            summaries[name]["observation_sha256"] = evidence["observation_sha256"]
    trials = []
    queries = []

    def query(name, number, scope, count, expected=None, same=()):
        result = cli("case-find", library, "--target", library / name, "--room", number, "--scope", scope)
        actual = [(hit["case"], hit["room"]["number"]) for hit in result["matches"]]
        top = actual[0] if actual else None
        require(top == expected and result["eligible"] == len(actual) == count, f"{name} {number} {actual}")
        require(result["status"] == ("references_found" if count else "no_eligible_reference"), "Hit status")
        exclusions = {r["case"] for r in result["excluded"]}
        require({name, *same} <= exclusions and not exclusions.intersection(c for c, _ in actual), "Leakage")
        require(all(h["project"] != result["target_project"] for h in result["matches"]), "Self match")
        trial = dict(case=name, room=number, scope=scope, expected_count=count, actual_count=len(actual),
                     expected_top=expected, actual_top=top, excluded=sorted(exclusions))
        queries.append((trial, result))
        trials.append(trial)
        return result

    public = query("esplan", "119", "air", 4 if full else 3, ("clinic-hvac", "1EC1"))
    query("esplan", "119", "supply", 0)
    top = public["matches"][0]
    checks = [independent_space(library, name, room, summaries[name]["counts"]["rooms"])
              for name, room in (("esplan", public["target"]), ("clinic-hvac", top["room"]))]
    terminals = cli("case-inspect", library / "clinic-hvac", "--section", "terminals", "--uid", top["room"]["uid"])
    roles = {t["id"]: t["system"] for t in terminals["records"]}
    require(roles == {4444: "SupplyAir", 4540: "ReturnAir", 4642: "ReturnAir"} and
            sorted(roles) == checks[1]["contained_flow_terminal_ids"] and
            top["reference"]["associated_supply_l_s"] is None, "Clinic containment or unqualified flow")
    evidence = dict(schema="bsa.model-case-evaluation/1", projects=len({c["project"] for c in summaries.values()}),
                    cases=summaries, observation_totals=dict(totals), trials=trials, independent_ifc=checks,
                    design_accepted=False, scope="Retrieval checks only. Counts include paired discipline views. "
                    "IFC distribution relations and reciprocal native contacts are different evidence.")
    if full:
        query("blind", "302", "air", 4, ("clinic-hvac", "1EC1"), ("snow",))
        query("blind", "301", "air", 0, same=("snow",))
        query("clinic-architecture", "2D11", "supply", 1, ("gold", "0-8"), ("clinic-hvac",))
        query("duplex-architecture", "A103", "supply", 0, same=("duplex-mep",))
        sales = query("sales", "001", "supply", 2, ("gold", "0-8"))
        evidence["independent_native"] = native_check(library, sales["matches"][0])
    if stdio:
        asyncio.run(compare_stdio(library, queries))
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--stdio", action="store_true", help="Compare every CLI result to a fresh MCP server")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.library.resolve(), args.stdio)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(result["trials"]), "checks passed.", result["observation_totals"])
