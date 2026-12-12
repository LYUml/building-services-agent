"""Replay the residential exercise against a clean installation through its stdio MCP server."""

import argparse
import asyncio
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def installed(folder):
    root = folder / "BSA"
    install = read(root / ".bsa/setup-result.json")
    conf = tomllib.loads((root / ".codex/config.toml").read_text(encoding="utf-8"))[
        "mcp_servers"
    ]["building_services"]
    python = root / ".bsa/venv/Scripts/python.exe"
    env = dict(os.environ)
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "BSA_PROJECT_ROOT",
        "CONDA_PREFIX",
        "NODE_PATH",
        "PYTHONPYCACHEPREFIX",
        "PIP_FIND_LINKS",
        "PIP_EXTRA_INDEX_URL",
        "PIP_INDEX_URL",
        "PIP_NO_INDEX",
    ):
        env.pop(key, None)
    win = Path(os.environ["SystemRoot"])
    env.update(
        PATH=os.pathsep.join(
            str(p)
            for p in (win / "System32", win / "System32/WindowsPowerShell/v1.0", win)
        ),
        APPDATA=str(folder / "roaming"),
        LOCALAPPDATA=str(folder / "local"),
        TEMP=str(folder / "tmp"),
        TMP=str(folder / "tmp"),
        PIP_CACHE_DIR=str(folder / "pip-cache"),
        PYTHONUSERBASE=str(folder / "pip-user"),
        PYTHONNOUSERSITE="1",
        PIP_CONFIG_FILE="NUL",
        BSA_PROJECT_ROOT=str(root / "runs"),
    )
    if (
        any(
            shutil.which(n, path=env["PATH"])
            for n in ("py", "python", "git", "bsa", "pip", "node")
        )
        or Path(conf["command"]) != python
        or Path(conf["cwd"]) != root
        or Path(conf["env"]["BSA_PROJECT_ROOT"]) != root / "runs"
    ):
        raise ValueError("Different runtime or checkout")
    args = ["-X", "utf8", "-m", "bsa.mcp_server"]
    if conf["args"][:4] != args:
        raise ValueError("Expected the installed BSA server")
    for name, key in (
        ("autocad", "autocad"),
        ("revit", "revit"),
        ("pyrevit-runner", "runner"),
    ):
        value = Path(install["floor_hosts"][key])
        if Path(conf["args"][conf["args"].index("--" + name) + 1]) != value:
            raise ValueError("Different host setting")
        args.extend(["--" + name, str(value)])
    return StdioServerParameters(
        command=str(python), args=args, cwd=root, env=env
    ), install


async def run(folder):
    folder = folder.resolve()
    server, install = installed(folder)
    root = folder / "BSA"
    job = root / "runs" / "Residence"
    job.mkdir(exist_ok=False)
    order = root / "benchmarks/residential/order.json"
    brief = read(order)
    model = (
        Path(install["floor_hosts"]["revit"]).parent
        / "Samples/Pacific Continental Residence Sample.rvt"
    )
    if hashlib.sha256(model.read_bytes()).hexdigest() != brief["building_sha256"]:
        raise ValueError("Different model")
    shutil.copyfile(model, job / "Source.rvt")
    shutil.copyfile(order, job / "order.json")
    records = {}
    async with (
        stdio_client(server) as (rx, tx),
        ClientSession(rx, tx, read_timeout_seconds=timedelta(seconds=1200)) as session,
    ):
        await session.initialize()
        names = {v.name for v in (await session.list_tools()).tools}

        async def call(tool, **kwargs):
            if tool not in names:
                raise ValueError("Missing tool " + tool)
            print("Starting", tool, flush=True)
            start = time.monotonic()
            response = await session.call_tool(tool, arguments=kwargs)
            if response.isError:
                raise ValueError(str(response.content))
            records[tool] = dict(
                elapsed_seconds=round(time.monotonic() - start, 2),
                result=response.structuredContent,
            )
            print(tool, json.dumps(records[tool]), flush=True)

        await call(
            "bsa_survey_air_floor",
            model="Residence/Source.rvt",
            level=brief["level"],
            family=brief["family"],
            out="Residence/input",
        )
        args = dict(
            inventory="Residence/input/floor.json", brief="Residence/order.json"
        )
        await call(
            "bsa_design_residential_air", out="Residence/check-plan.json", **args
        )
        await call("bsa_issue_residential_air", out="Residence/issue", **args)
    issue = job / "issue"
    plan = read(issue / "plan.json")
    if (
        plan != read(job / "check-plan.json")
        or plan["case_search"]["status"] != "searched"
    ):
        raise ValueError(
            "Planning and issue did not reproduce the same plan and reference checks"
        )
    result = subprocess.check_output(
        [
            server.command,
            "-X",
            "utf8",
            "benchmarks/residential/grade.py",
            job / "input/floor.json",
            issue,
        ],
        cwd=root,
        env=server.env,
        text=True,
    )
    (job / "replay.json").write_text(
        json.dumps(dict(calls=records, grade=json.loads(result)), indent=2),
        encoding="utf-8",
    )
    print("Independent checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clean_release", type=Path)
    asyncio.run(run(parser.parse_args().clean_release))
