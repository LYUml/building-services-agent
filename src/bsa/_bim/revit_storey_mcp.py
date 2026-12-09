"""Read a selected live Revit storey through the signed bridge's typed MCP tools."""
import asyncio
import json
import os
from pathlib import Path

from . import workspace
from .revit_terminal_link import call
from .source_refs import file_hash


CATEGORIES = ("Rooms", "Spaces", "Air Terminals", "Mechanical Equipment", "Ducts",
              "Flex Ducts", "Duct Fittings", "Duct Accessories")
ROOM_FIELDS = ["ROOM_NAME", "ROOM_NUMBER", "ROOM_AREA", "ROOM_PERIMETER"]
AIR_FIELDS = ["ALL_MODEL_MARK", "RBS_DUCT_FLOW_PARAM", "RBS_CALCULATED_SIZE", "RBS_SYSTEM_NAME_PARAM",
              "RBS_CURVE_DIAMETER_PARAM", "RBS_CURVE_WIDTH_PARAM", "RBS_CURVE_HEIGHT_PARAM"]


async def verify_active(session, path):
    health = await call(session, "horizun_health", {})
    active = health.get("active_document") or {}
    if not active.get("path") or Path(active["path"]).resolve() != path or active.get("is_family_document") is not False:
        raise ValueError("The selected Revit process must have the exact project copy active")
    return health


async def read_pages(session, model, query):
    members, fingerprints, cursors = {}, set(), set()
    args = dict(query, max_rows=32)
    expected = None
    while True:
        await verify_active(session, model)
        page = await call(session, "horizun_query_model", args)
        if not page.get("coverage_complete") or page.get("unreadable_total") or not page["federated_coverage"]["coverage_complete"]:
            raise ValueError("Incomplete native query: " + str(page.get("unreadable", [])[:2]))
        fingerprints.add(page["result_set_fingerprint"])
        if expected is None:
            expected = page["matched_total"]
        if len(fingerprints) != 1 or page["matched_total"] != expected:
            raise ValueError("The native storey changed during paging")
        for row in page["rows"]:
            key = (row.get("link_instance_id"), row["unique_id"])
            if key in members:
                raise ValueError("Repeated native element across pages")
            members[key] = row
        if not page["truncated"]:
            if len(members) != expected:
                raise ValueError("Native storey census count differs from returned elements")
            return list(members.values())
        cursor = page.get("next_cursor")
        if not cursor or cursor in cursors:
            raise ValueError("Native query stopped before the final page")
        cursors.add(cursor)
        args["cursor"] = cursor


async def inspect(session, model, pid, level, architecture):
    await call(session, "horizun_call_tool", {"name":"horizun_target", "arguments":{"pid":pid}})
    health = await verify_active(session, model)
    title = health["active_document"]["title"]
    groups = {}
    for category in CATEGORIES:
        spatial = category in ("Rooms", "Spaces")
        linked = category == "Rooms" and architecture is not None
        query = dict(target_document=title, categories=[category], level=level, coordinate_units="mm",
                     include_links=linked, source_models=[architecture if linked else "host"],
                     include_bounding_box=True, include_orientation=not spatial, include_mep=not spatial,
                     return_parameters=ROOM_FIELDS if spatial else AIR_FIELDS)
        groups[category] = await read_pages(session, model, query)
    await verify_active(session, model)
    return dict(level=level, architecture=architecture, bridge_commit=health.get("horizun_commit"), groups=groups)


def run(model, pid, level, out, *, architecture=None, bridge=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    model, out = Path(model).resolve(), Path(out).resolve()
    if not workspace.allowed(model) or not workspace.intake_output(out) or out.suffix.lower() != ".json":
        raise ValueError("Use a project RVT and a new project JSON output")
    if model.suffix.lower() != ".rvt" or not model.is_file() or type(pid) != int or pid <= 0 or not level.strip():
        raise ValueError("Supply an existing RVT, positive Revit process id and an exact level name")
    if out.exists():
        raise FileExistsError(out)
    exe = Path(bridge) if bridge else Path(os.environ.get("LOCALAPPDATA", ""))/"Programs/Horizun/MCP/server/horizun-mcp.exe"
    if not exe.is_file():
        raise FileNotFoundError("The configured Revit MCP host executable is missing")
    before = file_hash(model)

    async def execute():
        async with stdio_client(StdioServerParameters(command=str(exe.resolve()), env=dict(os.environ))) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                return await inspect(session, model, pid, level, architecture)

    result = asyncio.run(execute())
    if file_hash(model) != before:
        raise ValueError("The on-disk model changed during native inspection")
    counts = {key:len(value) for key,value in result["groups"].items()}
    result.update(schema="bsa.revit-storey-mcp/1", model_sha256=before, counts=counts, coordinate_units="mm",
                  read_context="live active document", saved_reopen_verified=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return dict(inventory=str(out), sha256=file_hash(out), counts=counts, level=level, model_sha256=before,
                bridge_commit=result["bridge_commit"])
