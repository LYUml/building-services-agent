"""Score both issued floor drawings using saved geometry, schedule cells and native Revit readback."""
import argparse
import json
import math
from pathlib import Path
import re

import ezdxf
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from bsa.cli import digest
from bsa.floor_network_check import compare, require


def segments(entities):
    for e in entities:
        if e.dxftype()=="LINE":
            yield LineString([tuple(e.dxf.start)[:2],tuple(e.dxf.end)[:2]])
        elif e.dxftype()=="LWPOLYLINE":
            points=list(e.get_points("xy"))
            if e.closed:
                points.append(points[0])
            if len(points)>1:
                yield LineString(points)


def schedule_row(texts, mark, expected):
    headings=({"FLOW (L/S)","L/S"},{"X (MM)","EAST*"},{"Y (MM)","NORTH*"})
    for tag,_,y in texts:
        if tag!=mark:
            continue
        values=[]
        for names in headings:
            above=[(hy-y,hx) for title,hx,hy in texts if title.upper() in names and hy>y]
            if not above:
                break
            _,column=min(above)
            cells=[s for s,x,cy in texts if abs(x-column)<0.05 and abs(cy-y)<0.05]
            if len(cells)!=1 or not re.fullmatch(r"-?\d+(\.\d+)?",cells[0]):
                break
            values.append(float(cells[0]))
        if len(values)==3 and all(abs(v-ref)<=tol for v,ref,tol in zip(values,expected,(0.5,0.51,0.51))):
            return values
    raise ValueError("Missing or inconsistent flow and XY schedule row for "+mark)


def verify_export(dwg, exported):
    dwg,exported=dwg.resolve(),exported.resolve()
    issue=exported.parent.parent
    receipt=issue/"operator.json"
    if receipt.is_file():
        data=json.loads(receipt.read_text(encoding="utf-8"))
        exported_hash=data["export_sha256"]
    else:
        data=json.loads((issue/"drawing-result.json").read_text(encoding="utf-8"))
        exported_hash=data["native_export_sha256"]
    require(data["dwg_sha256"]==digest(dwg)==digest(exported.parent/"source-copy.dwg") and
            exported_hash==digest(exported),"The issued DWG and native DXF export must match the recorded AutoCAD reopen")


def grade(before, after, brief, model, drawing, export, route_layers, room_layers):
    require(digest(model)==after["model_sha256"],"Saved RVT hash differs from independent native readback")
    branch_check=compare(before,after,brief)
    doc=ezdxf.readfile(export)
    native={e["id"]:e for e in after["elements"]}
    texts=[(e.plain_text(),e.get_placement()[1].x,e.get_placement()[1].y) for e in doc.modelspace().query("TEXT")]
    route=unary_union(list(segments(e for e in doc.modelspace() if e.dxf.layer in route_layers)))
    walls=unary_union(list(segments(e for e in doc.modelspace() if e.dxf.layer in room_layers)))
    printed=" ".join(s for s,_,_ in texts).upper().replace(" ","").replace("×","X")
    all_axes=[]
    schedules=[]
    duct_paths=0
    for branch in branch_check["branches"]:
        room=next(r for r in after["architecture"]["rooms"] if r["number"]==branch["room"])
        ring=[p[:2] for p in room["loops_mm"][0]]
        perimeter=LineString(ring+[ring[0]])
        require(walls.buffer(0.1).covers(perimeter),"A drawn room boundary differs from its native loop")
        xs,ys=zip(*ring)
        west,south=min(xs),min(ys)
        axes=[set(xs),set(ys)]
        for key in [branch["vav"],*branch["terminals"]]:
            device=native[key]
            x,y=device["xyz_mm"][:2]
            q=branch["discharge_l_s"] if key==branch["vav"] else device["flow_l_s"]
            row=schedule_row(texts,device["mark"],(q,x-west,y-south))
            schedules.append(dict(mark=device["mark"],id=key,flow_and_offsets=row))
            axes[0].add(x)
            axes[1].add(y)
        all_axes.append(axes)
        for key in branch["element_ids"]:
            duct=native[key]
            if not duct.get("path_mm"):
                continue
            port=duct["ports"][0]
            size=port["size_mm"]
            label="X".join(f"{v:.1f}" for v in size)
            require(label in printed,"A native duct size is absent from the drawing")
            for a,b in zip(duct["path_mm"],duct["path_mm"][1:]):
                if math.dist(a[:2],b[:2])<0.5:
                    continue
                path=LineString([a[:2],b[:2]])
                require(route.buffer(size[0]/2+0.5).covers(path),
                        f"Projected native duct {key} falls outside its drawn route")
            duct_paths+=1
    dimensions=list(doc.modelspace().query("DIMENSION"))
    require(dimensions,"No editable setting-out dimensions")
    for dim in dimensions:
        angle=dim.dxf.angle%180
        require(min(angle,180-angle,abs(angle-90))<0.01,"Unexpected setting-out dimension direction")
        axis=int(abs(angle-90)<0.01)
        p,q=dim.dxf.defpoint2[axis],dim.dxf.defpoint3[axis]
        require(abs(dim.get_measurement()-abs(p-q))<0.02 and any(
            min(abs(v-p) for v in axes[axis])<0.02 and min(abs(v-q) for v in axes[axis])<0.02 for axes in all_axes),
            "Dimension witness points differ from native room or device coordinates")
    return dict(model_sha256=digest(model),dwg_sha256=digest(drawing),export_sha256=digest(export),
                source_elements_preserved=branch_check["original_elements_preserved"],
                new_elements=branch_check["new_elements"],physical_links=branch_check["physical_links"],
                room_loops=len(all_axes),duct_paths_and_sizes=duct_paths,editable_dimensions=len(dimensions),devices=schedules)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("before","reopened","brief","model","dwg","export"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--route-layers",nargs="+",required=True)
    parser.add_argument("--room-layers",nargs="+",required=True)
    parser.add_argument("--design-brief",type=Path,help="Also grade the issue against the source-bound air design requirements")
    parser.add_argument("--native-case",type=Path,help="Independent private reopen capture of this same issued RVT")
    args=parser.parse_args()
    if bool(args.design_brief) != bool(args.native_case):
        parser.error("Supply both --design-brief and --native-case")
    verify_export(args.dwg,args.export)
    inputs=[json.loads(p.read_text(encoding="utf-8")) for p in (args.before,args.reopened,args.brief)]
    result=grade(*inputs,args.model,args.dwg,args.export,args.route_layers,args.room_layers)
    if args.design_brief:
        from bsa.air_design_review import run
        audit=run(args.design_brief,[args.native_case])
        require(audit["cases"][0]["model_sha256"]==result["model_sha256"],
                "Design evidence must describe the model used in the drawing comparison")
        result["design_review"]=audit
    print(json.dumps(result,indent=2))
    if args.design_brief and result["design_review"]["status"]!="pass":
        raise SystemExit(2)
