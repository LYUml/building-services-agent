"""Prepare an HVAC exchange-format revision from the checked room geometry and a source plan."""
import argparse
import hashlib
import json
from pathlib import Path


def write(path, value):
    path.write_text(json.dumps(value,indent=2),encoding="utf-8")
    return dict(path=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def prepare(inventory,plan,out):
    out.mkdir(parents=True,exist_ok=False)
    arch=inventory["architecture"]
    floor_name="Level 1"
    def point(x,y,z):
        return dict(X=x/304.8,Y=y/304.8,Z=z/304.8)
    def device(xyz,role):
        return dict(**point(*xyz),ComponentType=role,FloorName=floor_name,FloorElevation=0)
    boundaries=[]
    vavs=[]
    diffusers=[]
    selection={}
    for row in plan["branches"]:
        room=next(r for r in arch["rooms"] if r["uid"]==row["room_uid"])
        ring=room["loops_mm"][0]
        if any(abs(p[2])>0.01 for p in ring):
            raise ValueError("Use the source Level 1 benchmark")
        boundaries.append(dict(Points=[point(*coords) for coords in ring]))
        selection[row["room_number"]]=dict(vav=len(vavs),supply=[len(diffusers),len(diffusers)+1])
        vavs.append(device(row["vav_mm"],"VAV"))
        for t in row["terminals"]:
            x,y=t["xy_mm"]
            diffusers.append(device([x+70,y,row["ceiling_z_mm"]],"SupplyDiffuser"))
    # The Level 1 identifier serves as this locally prepared exchange floor key.
    # The boundaries come from linked rooms. The source has no native floor slabs.
    floor=dict(FloorId=plan["level_id"],FloorName=floor_name,Elevation=0,FloorBoundaries=boundaries)
    project="Autodesk mechanical systems lesson"
    floor_ref=write(out/"floor-export.json",dict(ProjectName=project,Floors=[floor]))
    proposed=dict(FloorName=floor_name,VAVUnits=vavs,SupplyDiffusers=diffusers,ReturnDiffusers=[])
    proposal_ref=write(out/"placements.json",dict(ProjectName=project,Floors=[proposed]))
    write(out/"binding.json",dict(schema="bsa.floor-placement/1",model_sha256=plan["model_sha256"],
          link_sha256=plan["link_sha256"],coordinate_frame="revit_internal_origin",floor=floor_name,
          rooms=selection,floor_export=floor_ref,placement=proposal_ref))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("inventory","plan","out"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    prepare(*(json.loads(p.read_text(encoding="utf-8")) for p in (args.inventory,args.plan)),args.out)
