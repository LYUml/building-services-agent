"""Revise the actual Setup-issued model using the installed stdio MCP configuration."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def invoke(clean, project, phases):
    package=clean/"BSA"
    with (package/".codex/config.toml").open("rb") as stream:
        server=tomllib.load(stream)["mcp_servers"]["building_services"]
    win=Path(os.environ["SystemRoot"])
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","PIP_","BSA_","CONDA","VIRTUAL_ENV","NODE_"))}
    env.update(APPDATA=str(clean/"roaming"),LOCALAPPDATA=str(clean/"local"),TEMP=str(clean/"tmp"),TMP=str(clean/"tmp"),
               PATH=os.pathsep.join(map(str,(win/"System32",win/"System32/WindowsPowerShell/v1.0",win))),
               PYTHONUSERBASE=str(clean/"pip-user"),PYTHONNOUSERSITE="1",PIP_CONFIG_FILE="NUL",
               BSA_PROJECT_ROOT=str(project))
    params=StdioServerParameters(command=server["command"],args=server["args"],cwd=server["cwd"],env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        registered=await session.list_tools()
        if not any(t.name=="bsa_issue_air_floor" for t in registered.tools):
            raise ValueError("The installed server does not advertise the issue operation")
        receipts=[]
        for args in phases:
            reply=await session.call_tool("bsa_issue_air_floor",args)
            if reply.isError:
                raise RuntimeError(" ".join(p.text for p in reply.content if p.type=="text"))
            dest=project/args["out"]
            evidence=json.loads((dest/"air-issue.json").read_text(encoding="utf-8"))
            if evidence["status"]!="pass" or not evidence["saved_closed_reopened"] or evidence["revit_exit_code"]!=0:
                raise ValueError("The installed native issue failed its reopen checks")
            receipts.append(dict(operation="bsa_issue_air_floor",arguments=args,model=evidence["issued"],
                                 changes=evidence["changes"],directory=str(dest)))
        return receipts


async def run(clean, name):
    clean=clean.resolve()
    package=clean/"BSA"
    installed=json.loads((package/".bsa/setup-result.json").read_text(encoding="utf-8"))
    prior=Path(installed["floor_issue"]).relative_to(package)
    if Path(name).name!=name:raise ValueError("One new project output name required")
    args=dict(order=Path(installed["floor_order"]).relative_to(package).as_posix(),models=(prior/"model").as_posix(),
              prior=prior.as_posix(),out=(Path("runs")/name).as_posix())
    return (await invoke(clean,package,[args]))[0]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("clean",type=Path)
    p.add_argument("--name",default="HG coordinated issue")
    p.add_argument("--submission",type=Path,help="Isolated Codex arm with a fixed issue and revision request")
    a=p.parse_args()
    if a.submission:
        root=a.submission.resolve()
        request=json.loads((root/"request.json").read_text(encoding="utf-8"))
        if request["operation"]!="bsa_issue_air_floor":raise ValueError("Expected the installed floor operation")
        defaults={key:request[key] for key in ("order","models") if key in request}
        phases=[dict(defaults,**request["phases"][k]) for k in ("issue","revise")]
        result=asyncio.run(invoke(a.clean.resolve(),root,phases))
    else:
        result=asyncio.run(run(a.clean,a.name))
    print(json.dumps(result,indent=2))
