"""Replay admission after the independent floor-network checks. No host writes."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from bsa import workspace
from bsa.source_refs import file_hash


TRIALS = {
    "baseline": ("pass", None),
    "disconnected": ("fail", "physical_path"),
    "redistributed": ("fail", "terminal_duty"),
    "missing-dimension": ("pending", "service_gap"),
    "as-issued": ("fail", "service_gap"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


async def check_one(root, out, session, env, name, observed):
    expected, check = TRIALS[name]
    missing = name == "missing-dimension"
    capture = "baseline" if missing else name
    brief = "verification/" + ("missing.json" if missing else "air-review.json")
    cli_dest, mcp_dest = out / "cli" / name, out / "mcp" / name
    project = "sales-office"
    source = "Autodesk Sales Office benchmark, local review exercise"
    cli = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "bsa.cli", "knowledge", "case-admit",
         root / capture, "--brief", root / brief, "--out", cli_dest, "--project", project, "--source", source],
        capture_output=True, encoding="utf-8", env=env)
    passed = expected == "pass"
    require(cli.returncode == (0 if passed else 2), cli.stderr or name)
    result = json.loads(cli.stdout)
    remote = await session.call_tool("bsa_admit_air_case", dict(
        capture=capture, brief=brief, out=mcp_dest.relative_to(root).as_posix(), project=project, source=source))
    require(not remote.isError, "MCP failed for " + name)
    other = dict(remote.structuredContent)
    for folder, report in ((cli_dest, result), (mcp_dest, other)):
        require(report["published"] is passed and folder.exists() == passed, "Unexpected publication " + name)
        if passed:
            require(Path(report.pop("receipt")).resolve() == folder / "case.json" and
                    (folder / "case.json").is_file(), "Missing admission receipt")
    require(other == result and result["status"] == observed["observed"] == expected,
            "CLI, MCP or independent review mismatch for " + name)
    require(result["observation_sha256"] == observed["observation_sha256"] and
            result["model_sha256"] == observed["model_sha256"] and
            result["brief_sha256"] == file_hash(root / brief), "Stale evidence for " + name)
    checks = [dict(check=f["check"], status=f["status"], components=f.get("components", []))
              for f in result["findings"] if f["status"] == expected and f["check"] == check]
    require(bool(checks) == bool(check), "Wrong finding for " + name)
    rooms = sorted(v["number"] for v in result["reviewed_rooms"].values())
    require(rooms == (["010", "011"] if passed else []), "Unexpected reviewed rooms")
    row = dict(case=name, expected=expected, observed=result["status"], published=result["published"],
               cli_exit=cli.returncode, mcp_matches_cli=True, observation_sha256=result["observation_sha256"],
               model_sha256=result["model_sha256"], brief_sha256=result["brief_sha256"], checks=checks)
    if name == "redistributed":
        row["observed_l_s"] = {t["mark"]: t["duty_l_s"] for t in observed["independent_rooms"]["010"]["terminals"]}
        row["target_l_s"] = json.loads((root / "verification/brief.json").read_text(encoding="utf-8"))["room_duties_l_s"]["010"]
        require(list(row["observed_l_s"].values()) == row["target_l_s"][::-1], "Missing equal-total swap")
    return row


async def run(root, out):
    require(out != root and out.is_relative_to(root) and workspace.intake_output(out),
            "Use a new private output directory inside the capture root")
    observed = json.loads((root / "verification/verification.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, BSA_PROJECT_ROOT=str(root))
    server = StdioServerParameters(command=sys.executable, args=["-X", "utf8", "-m", "bsa.mcp_server"], env=env)
    rows = []
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        for name in TRIALS:
            rows.append(await check_one(root, out, session, env, name, observed[name]))
            print(name, rows[-1]["observed"], flush=True)
    (out / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(run(args.root.resolve(), args.out.resolve()))
