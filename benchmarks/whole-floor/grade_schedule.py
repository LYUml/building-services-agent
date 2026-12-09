"""Independently reconcile native input fields with each competitor's editable table cells."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

import ezdxf


def expected(data):
    result={}
    for category in ("Ducts","Flex Ducts","Air Terminals"):
        for item in data["groups"][category]:
            params=item["parameters"]
            if category=="Air Terminals":
                ports=[p for p in item["mep"]["connectors"] if p["domain"]=="hvac"]
                if len(ports)!=1:raise ValueError("A single physical neck is required by this case")
                p=ports[0]
                sizes=[p["diameter"]] if p["shape"]=="round" else [p["width"],p["height"]]
            else:
                keys=["RBS_CURVE_"+s+"_PARAM" for s in ("DIAMETER","WIDTH","HEIGHT")]
                sizes=[params[k]["raw"]*304.8 for k in keys if params[k]["exists"] and params[k]["raw"]>0]
            if len(sizes)==1:
                area=math.pi*sizes[0]**2/4e6
                dh=sizes[0]
            elif len(sizes)==2:
                area=math.prod(sizes)/1e6
                dh=2*math.prod(sizes)/sum(sizes)
            else:raise ValueError("Incomplete frozen section")
            flow=params["RBS_DUCT_FLOW_PARAM"]["raw"]*28.316846592
            result[item["element_id"]]=(sizes,[flow,flow/(area*1000),dh,area])
    return result


ID=re.compile(r"(?:[DFT]\s+)?(\d{7})")
NUMBER=re.compile(r"[-+]?\d+(?:\.\d+)?")


def cells(path, model):
    rows={}
    for text in ezdxf.readfile(path).modelspace().query("TEXT"):
        _,xy,_=text.get_placement()
        rows.setdefault(round(xy.y,2),[]).append((xy.x,text.dxf.text))
    found=Counter()
    errors=[]
    for values in rows.values():
        items=[v for _,v in sorted(values)]
        starts=[i for i,v in enumerate(items) if ID.fullmatch(v) and int(ID.fullmatch(v)[1]) in model]
        for i,end in zip(starts,starts[1:]+[len(items)]):
            key=int(ID.fullmatch(items[i])[1])
            found[key]+=1
            content=items[i+1:end]
            size_index=next((j for j,v in enumerate(content) if NUMBER.search(v) and
                             re.search(r"(?:round|rect|[dDxX×Øø])",v,re.I)),None)
            if size_index is None:
                errors.append([key,"size label missing"])
                continue
            sizes=[float(v) for v in NUMBER.findall(content[size_index])]
            nums=content[size_index+1:size_index+5]
            if not all(NUMBER.fullmatch(v) for v in nums) or len(nums)!=4:
                errors.append([key,"numeric schedule fields missing"])
                continue
            target,metrics=model[key]
            if len(sizes)!=len(target) or any(abs(a-b)>.051 for a,b in zip(sizes,target)):
                errors.append([key,"section",sizes,target])
            for name,actual,required,limit in zip(("flow","velocity","hydraulic diameter","area"),
                    map(float,nums),metrics,(.006,.006,.051,.000051)):
                if abs(actual-required)>limit:errors.append([key,name,actual,required])
    return found,errors


def grade(work, native=None):
    work=Path(work)
    report=json.loads((work/"submission.json").read_text(encoding="utf-8-sig"))
    model=expected(json.loads((work/"floor.json").read_text(encoding="utf-8")))
    seen=Counter()
    errors=[]
    pages=[]
    for sheet in report["sheets"]:
        sheet_id=sheet["sheet_id"]
        path=(Path(native)/sheet_id/"reopened/source-export.dxf") if native else work/sheet["dxf"]
        read,bad=cells(path,model)
        seen.update(read)
        errors+=bad
        pages.append(dict(sheet=sheet_id,members=sum(read.values()),errors=len(bad),
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    missing=sorted(set(model)-set(seen))
    repeated=sorted(key for key,n in seen.items() if n!=1)
    return dict(received_from="AutoCAD reopened DWG" if native else "submitted DXF",
                pages=pages,expected=len(model),unique_members=len(seen),missing=missing,
                repeated=repeated,cell_errors=errors,passed=not (errors or missing or repeated))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("--native",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    a=parser.parse_args()
    result=grade(a.work,a.native)
    with a.out.open("x",encoding="utf-8") as dst:json.dump(result,dst,indent=2)
    print(result["received_from"],result["unique_members"],len(result["cell_errors"]),result["passed"])
