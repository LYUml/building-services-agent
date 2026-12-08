"""Prepare source-bound room recognition and two-outlet VAV branches on rectangular bays."""
import json
import math
from pathlib import Path

from . import workspace
from .cli import digest


def read(path):
    path = Path(path)
    if not workspace.allowed(path):
        raise ValueError("Expected a selected project input")
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def recognise(room, directory, upstream, deps):
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    from .coordination_tools import rooms

    loops = room["loops_mm"]
    if len(loops) != 1:
        raise ValueError("This branch planner requires one room boundary with no interior holes")
    floor = loops[0][0][2]/1000
    height = room["height_mm"]/1000
    if height <= 0 or any(abs(p[2]/1000-floor) > 0.0001 for p in loops[0]):
        raise ValueError("Expected a planar bounded room with positive native height")
    polygon = orient(Polygon([(p[0]/1000,p[1]/1000) for p in loops[0]]),sign=1)
    if not polygon.is_valid or abs(polygon.area-room["area_m2"]) > 0.02:
        raise ValueError("Native area and measured room boundary differ")
    ring = list(polygon.exterior.coords)[:-1]
    bottom = [(x,y,floor) for x,y in ring]
    top = [(x,y,floor+height) for x,y in ring]
    faces = [(bottom[::-1],(0,0,-1)),(top,(0,0,1))]
    for i, a in enumerate(bottom):
        j = (i+1)%len(bottom)
        b = bottom[j]
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx,dy)
        faces.append(([a,b,top[j],top[i]],(dy/length,-dx/length,0)))
    lines = []
    for index,(points,normal) in enumerate(faces):
        lines.extend(["f,0,"+str(index),"fn,"+",".join(map(str,normal))])
        lines.extend("fv,"+",".join(map(str,p)) for p in points)
        lines.append(";")
    directory.mkdir()
    geo = directory/"surfaces.geo"
    geo.write_bytes(("\n".join(lines)+"\n").encode())
    expected = directory/"expected.json"
    write(expected, dict(source_sha256=digest(geo), classification="Reopened linked room boundary and native height",
          length_unit="m", length_tolerance_m=0.001, area_tolerance_m2=0.02, expected=[
          dict(id=room["uid"], boundary_vertices=ring, height_m=height, floor_elevation_m=floor)]))
    request = directory/"request.json"
    write(request, dict(schema="bsa.module-request/1", project_id="native-floor",scenario_id=room["number"],
          capability="spatial.surface-room-recognition",coordinate_frame=dict(id="revit-host",kind="source-world-si",
          length_unit="m", georeferenced=False),sources={k:dict(path=p.name,sha256=digest(p))
          for k,p in (("geometry",geo),("expectations",expected))}))
    result = rooms(request,directory/"recognition",upstream=upstream,deps=deps)
    if result["execution"]["status"] != "completed":
        raise ValueError(f"MOOSAS room {room['number']} failed: {result['execution']}")
    return result["payload"]["spaces"][0]


def plan(inventory, model, brief, mapping, out, *, upstream=None, deps=None):
    from shapely.geometry import Point, Polygon
    upstream=upstream or workspace.ROOT/"tools/moosas-review"
    if deps is None:
        installed=workspace.ROOT/"tools/moosas-geometry-deps"
        deps=installed if installed.is_dir() else workspace.ROOT/"tools/moosas-exchange-deps"
    source, work, family = (read(p) for p in (inventory, brief, mapping))
    out = Path(out).resolve()
    model = Path(model).resolve()
    if not workspace.intake_output(out) or not workspace.intake_output(model):
        raise ValueError("Select a project output and native working model")
    if source.get("schema") != "bsa.native-floor/1" or Path(source["document"]).resolve() != model:
        raise ValueError("The native inventory must describe the selected model")
    out.mkdir(parents=True,exist_ok=False)
    architecture = source["architecture"]
    rows = []
    for number, flows in work["room_duties_l_s"].items():
        if len(flows)!=2 or any(type(q) not in (float,int) or not math.isfinite(q) or q<=0 for q in flows):
            raise ValueError("Each room needs two positive terminal duties in L/s")
        matches = [r for r in architecture["rooms"] if r["number"] == number]
        if len(matches)!=1 or not str(number).isalnum():
            raise ValueError("Expected one identifiable native room per room schedule entry")
        room = matches[0]
        recognised = recognise(room,out/("room-"+number),upstream,deps)
        polygon = Polygon([(x*1000,y*1000) for x,y in recognised["boundary_vertices"]])
        if polygon.symmetric_difference(polygon.envelope).area > 1000:
            raise ValueError("This layout requires an axis-aligned rectangular room")
        x0,y0,x1,y1 = polygon.bounds
        if x1-x0<4600 or y1-y0<3000:
            raise ValueError("Insufficient space for the reviewed two-outlet layout")
        ceilings = [c for c in architecture["ceilings"] if len(c["loops_mm"])==1 and
                    Polygon([p[:2] for p in c["loops_mm"][0]]).covers(polygon.buffer(-1))]
        if len(ceilings)!=1 or max(p[2] for p in ceilings[0]["loops_mm"][0])-min(p[2] for p in ceilings[0]["loops_mm"][0])>0.5:
            raise ValueError("Expected one level linked ceiling covering the room")
        for device in source["elements"]:
            if device["category"] in ("OST_DuctTerminal","OST_MechanicalEquipment") and device.get("xyz_mm") and polygon.covers(Point(device["xyz_mm"][:2])):
                raise ValueError("Selected room already has a terminal or a mechanical device")
        z = ceilings[0]["loops_mm"][0][0][2]
        ymid = (y0+y1)/2
        tag = "VAV-"+number
        terms = [dict(tag=f"SA-{number}-{i+1}",xy_mm=[x0+(x1-x0)*f,ymid+s*(y1-y0)*0.26],flow_l_s=q)
                 for i,(f,s,q) in enumerate(zip((0.42,0.76),(1,-1),flows))]
        rows.append(dict(tag=tag,room_uid=room["uid"],room_number=number,area_m2=recognised["floor_area_m2"],
                    ceiling_id=ceilings[0]["id"],ceiling_z_mm=z,vav_mm=[x0+800,ymid,z+family["plenum_centre_above_ceiling_mm"]],
                    main_end_x_mm=x1-450,terminals=terms))
    result = dict(schema="bsa.floor-branches/1",model_sha256=digest(model),link_sha256=source["link_sha256"],
                  inventory_sha256=digest(Path(inventory)),brief_sha256=digest(Path(brief)),mapping_sha256=digest(Path(mapping)),
                  level_id=family["level_id"],system_duct_id=family["system_duct_id"],type_ids=family["type_ids"],branches=rows)
    write(out/"plan.json",result)
    return result
