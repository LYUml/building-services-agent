"""Replay the Sales Office design cases through the installed CLI and stdio MCP."""
import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from bsa.source_refs import file_hash


HERE = Path(__file__).resolve().parent
CASES = {"baseline":"pass", "disconnected":"fail", "redistributed":"fail", "missing-dimension":"pending",
         "wrong-handoff":"fail", "alternative":"pass", "comparison":"pass"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(value, message):
    if not value:
        raise ValueError(message)


def independent_observation(root):
    """Read the original port rows in scheduled order, independently of the reviewer's graph."""
    data = load(root / "reopened.json")
    by_mark = {row["mark"]:row for row in data["elements"] if row.get("mark")}
    rooms = {}
    for number in ("010","011"):
        vav = "VAV-"+number
        duct_lengths, terms, gaps = [], [], []
        for idx in (1,2):
            suffix = str(idx)
            term = "SA-"+number+"-"+suffix
            sequence = [vav,vav+"-M",vav+"-T"+suffix,vav+"-B"+suffix,vav+"-F"+suffix,term]
            breaks = []
            for a,b in zip(sequence,sequence[1:]):
                left,right = by_mark[a],by_mark[b]
                pairs = [(p,q) for p in left["ports"] for q in right["ports"]
                         if [right["id"],q["id"]] in p["peers"] and [left["id"],p["id"]] in q["peers"]]
                if not pairs:
                    breaks.append([a,b])
            e = by_mark[term]
            terms.append(dict(mark=term, duty_l_s=e["flow_l_s"], breaks=breaks))
            roof = next(c for c in data["architecture"]["ceiling_tops"] if c["id"]==e["host_face"][1])
            gaps.append(by_mark[vav]["bounds_mm"][0][2]-roof["loops_mm"][0][0][2])
            for part in ("-B","-F"):
                duct_lengths.append(by_mark[vav+part+suffix]["native_length_mm"])
        duct_lengths.append(by_mark[vav+"-M"]["native_length_mm"])
        rooms[number] = dict(terminals=terms, sum_l_s=sum(t["duty_l_s"] for t in terms),
                             service_gap_mm=min(gaps), duct_length_m=sum(duct_lengths)/1000)
    return rooms


def verify_case(name, report, raw):
    case = report["cases"][0]
    findings = case["findings"]
    failed = [r for r in findings if r["status"]=="fail"]
    pending = [r for r in findings if r["status"]=="pending"]
    def of_type(rows, kind):
        return [r for r in rows if r["check"]==kind]
    def close(a,b):
        return math.isclose(a,b,abs_tol=.001)
    for n in ("010","011"):
        actual = next(r["evidence"]["observed_l_s"] for r in findings if r.get("room")==n and r["check"]=="terminal_sum")
        check(close(actual,raw[n]["sum_l_s"]), "Room total differs from the independent read")
    if name in ("baseline","alternative","comparison"):
        check(not (failed or pending), "Expected all physical and duty findings to pass")
        for n,targets in (("010",[45,55]),("011",[50,60])):
            terms=raw[n]["terminals"]
            check([t["duty_l_s"] for t in terms]==targets and all(not t["breaks"] for t in terms),
                  "Independent named native path or terminal allocation differs")
            check(close(raw[n]["service_gap_mm"],90.1625), "Unexpected corrected equipment height")
        check(close(case["metrics"]["installed_duct_length_m"],sum(r["duct_length_m"] for r in raw.values())),
              "Length differs from the ten named native curve lengths")
        check(case["metrics"]["elbow_count"]==0 and case["pressure"]["critical_terminals"]==["SA-011-2"],
              "Unexpected fitting count or critical outlet")
        check(close(case["pressure"]["critical_drop_pa"],79.489835), "Unexpected native critical pressure")
    elif name=="disconnected":
        row=of_type(failed,"physical_path")[0]
        check(row["components"]==["VAV-010","SA-010-1"] and raw["010"]["terminals"][0]["breaks"]==[["VAV-010-F1","SA-010-1"]],
              "Wrong physical break")
        check({p["mark"] for p in row["evidence"]["terminal_frontier"]}=={"SA-010-1"} and
              "VAV-010-F1" in {p["mark"] for p in row["evidence"]["supply_frontier"]},"Missing physical port frontier")
    elif name=="redistributed":
        check([r["components"][0] for r in of_type(failed,"terminal_duty")]==["SA-010-1","SA-010-2"] and
              [t["duty_l_s"] for t in raw["010"]["terminals"]]==[55,45] and raw["010"]["sum_l_s"]==100,
              "Equal-total terminal redistribution was missed")
        check(not of_type(failed,"terminal_sum") and not of_type(failed,"supply_discharge"),"The room total should still pass")
    elif name=="missing-dimension":
        check(not failed and [r["components"][0] for r in pending]==["VAV-010","VAV-011"]
              and len(of_type(pending,"service_gap"))==2,"An absent service dimension must remain pending")
    elif name=="wrong-handoff":
        check({r["components"][-1] for r in of_type(failed,"physical_path")}=={"SA-010-1","SA-010-2"},
              "A physically intact system was accepted against the wrong specified supply")
    elif name=="as-issued":
        check(len(of_type(failed,"service_gap"))==2 and close(raw["010"]["service_gap_mm"],30.1625),
              "Expected both as-issued boxes to fail the new vertical benchmark target")
    if name=="comparison":
        pair = report["comparison"]
        a,b = pair["alternatives"]
        check(pair["pressure_status"]=="pass" and close(b["installed_duct_length_m"]-a["installed_duct_length_m"],.3)
              and close(a["critical_drop_pa"],b["critical_drop_pa"]), "Different result for the two extra dead-end tails")
    return dict(counts=case["counts"], failures=[dict(check=r["check"],components=r["components"]) for r in failed],
                pending=[dict(check=r["check"],components=r["components"]) for r in pending], pressure=case["pressure"],
                metrics=case["metrics"], comparison=report["comparison"])


async def validate(root, out):
    root,out = root.resolve(),out.resolve()
    check(out!=root and out.is_relative_to(root),"The verification directory must be new and inside the case root")
    out.mkdir(parents=True, exist_ok=False)
    for filename in ("air-review.json","air-review-basis.json","brief.json"):
        shutil.copyfile(HERE/filename,out/filename)
    reduced = load(out/"air-review.json")
    del reduced["service_requirement"]
    (out/"missing.json").write_text(json.dumps(reduced,indent=2),encoding="utf-8")
    wrong = load(out/"air-review.json")
    wrong["rooms"]["010"]["supply"] = wrong["rooms"]["011"]["supply"]
    (out/"wrong-handoff.json").write_text(json.dumps(wrong,indent=2),encoding="utf-8")
    env = dict(os.environ,BSA_PROJECT_ROOT=str(root))
    params = StdioServerParameters(command=sys.executable,args=["-m","bsa.mcp_server"],env=env)
    checks = CASES.copy()
    if (root/"as-issued"/"capture.json").exists():
        checks["as-issued"]="fail"
    results = {}
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        check({"bsa_review_air_design","bsa_capture_air_design"} <= tools,"Missing engineering MCP entry")
        for name,expected in checks.items():
            controls = {"missing-dimension":"missing.json","wrong-handoff":"wrong-handoff.json"}
            filenames = ["baseline","alternative"] if name=="comparison" else ["baseline" if name in controls else name]
            brief = out/controls.get(name,"air-review.json")
            command = [sys.executable,"-m","bsa.cli","coordination","review-air-design",str(brief),
                       *(str(root/n) for n in filenames)]
            cli = subprocess.run(command,capture_output=True,encoding="utf-8",env=env)
            check(cli.returncode==(0 if expected=="pass" else 2), cli.stderr or name+" unexpected CLI status")
            report = json.loads(cli.stdout)
            mcp = await session.call_tool("bsa_review_air_design",dict(brief=brief.relative_to(root).as_posix(),cases=filenames))
            check(not mcp.isError and mcp.structuredContent==report, "CLI and MCP findings differ for "+name)
            check(report["status"]==expected,"Incorrect review decision for "+name)
            raw = independent_observation(root/filenames[0])
            result = verify_case(name,report,raw)
            path = out/(name+"-result.json")
            path.write_text(cli.stdout, encoding="utf-8")
            results[name]=dict(expected=expected, observed=report["status"], cli_exit=cli.returncode, mcp_matches_cli=True,
                               report_sha256=file_hash(path), model_sha256=report["cases"][0]["model_sha256"],
                               capture_sha256=report["cases"][0]["capture_sha256"],
                               observation_sha256=report["cases"][0]["observation_sha256"], independent_rooms=raw, **result)
            print(name,expected,flush=True)
    (out/"verification.json").write_text(json.dumps(results,indent=2,allow_nan=False),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case_root",type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    asyncio.run(validate(args.case_root,args.out))
