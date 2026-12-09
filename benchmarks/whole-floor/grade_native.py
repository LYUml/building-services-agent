"""Measure independently reopened native schedules and their exported DWG paper layouts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from bsa import cad_intake, storey_sheet_check
from bsa.source_refs import file_hash

NUMBER=re.compile(r"[-+]?\d+(?:\.\d+)?")
TARGETS={"OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal"}


def values(record):
    section=record["section_mm"]
    if record["category"]=="OST_DuctTerminal" and len(record["ports"])==1:
        sizes=record["ports"][0]["size_mm"]
    elif "DIAMETER" in section:sizes=[section["DIAMETER"]]
    elif "WIDTH" in section and "HEIGHT" in section:sizes=[section["WIDTH"],section["HEIGHT"]]
    else:sizes=[]
    return sizes,record["flow_l_s"]


def schedule_rows(sheet,elements):
    rows={}
    for schedule in sheet["schedules"]:
        cells=schedule["cells"]
        if not cells:continue
        keys=[v.lower() for v in cells[0]]
        def column(names):
            return next((i for i,key in enumerate(keys) if any(n in key for n in names)),None)
        identifier,section,flow=column(("revit id","element id","member id")),column(("section","size")),column(("flow","duty"))
        if None in (identifier,section,flow):continue
        for row in cells[1:]:
            match=re.fullmatch(r"(?:[A-Za-z]+\s*)?(\d+)",row[identifier].strip())
            if not match or int(match[1]) not in elements:continue
            eid=int(match[1])
            sizes,duty=values(elements[eid])
            dimensions=list(map(float,NUMBER.findall(row[section])))
            airflow=list(map(float,NUMBER.findall(row[flow])))
            size_ok=len(sizes)==len(dimensions) and all(abs(a-b)<=.051 for a,b in zip(sizes,dimensions))
            flow_ok=(not airflow if duty is None else len(airflow)==1 and abs(airflow[0]-duty)<=.006)
            if eid in rows:raise ValueError("Repeated native schedule member")
            rows[eid]=dict(cells=row,id_cell=identifier,size_cell=section,flow_cell=flow,size_ok=size_ok,flow_ok=flow_ok)
    return rows


def audit(directory,geometry,out,exe):
    import ezdxf
    from pypdf import PdfReader
    read=lambda f:json.loads(f.read_text(encoding="utf-8-sig"))
    out.mkdir(parents=True,exist_ok=False)
    elements={e["id"]:e for e in read(geometry)["elements"] if e["category"] in TARGETS}
    sheets=read(directory/"sheets.json")
    exports=directory/"plots"
    pdf=PdfReader(exports/"Mechanical floor issue.pdf")
    dwgs=list(exports.glob("*.dwg"))
    if len(sheets)!=len(pdf.pages) or len(sheets)!=len(dwgs):raise ValueError("Native export count differs")
    seen=Counter()
    issues=[]
    result=[]
    for i,(sheet,page) in enumerate(zip(sheets,pdf.pages)):
        number=sheet["number"]
        matches=[f for f in dwgs if " - "+number+" - " in f.name]
        if len(matches)!=1:raise ValueError("Missing DWG for "+number)
        target=out/str(i+1)
        cad_intake.export_dwg(matches[0],target,exe)
        doc=ezdxf.readfile(target/"source-export.dxf")
        layouts=[l for l in doc.layouts if l.name!="Model" and len(l)>0 and list(storey_sheet_check.texts(l))]
        if len(layouts)!=1:raise ValueError("Ambiguous DWG issue layout")
        layout=layouts[0]
        text=list(storey_sheet_check.texts(layout))
        native=schedule_rows(sheet,elements)
        for eid,spec in native.items():
            seen[eid]+=1
            row=spec["cells"]
            ids=[(x,y) for x,y,t in text if t==row[spec["id_cell"]]]
            matches_dwg=False
            for x,y in ids:
                # Recover the native row by spatial ordering. Other schedules can share the ordinate.
                line=[t for tx,ty,t in sorted(text) if abs(ty-y)<.25 and tx>=x-.1]
                fields=[v for v in row[spec["id_cell"]:] if v.strip()]
                if line[:len(fields)]==fields:matches_dwg=True
            if not (matches_dwg and spec["size_ok"] and spec["flow_ok"]):
                issues.append(dict(id=eid,dwg=matches_dwg,size=spec["size_ok"],flow=spec["flow_ok"]))
        dims=[float(s)*25.4/72 for s in (page.mediabox.width,page.mediabox.height)]
        media=next((m for m in storey_sheet_check.MEDIA if all(abs(a-b)<.2 for a,b in zip(m,dims))),None)
        if not media:raise ValueError("Unsupported print format "+str(dims))
        plot=target/"Drawing.pdf"
        origin=storey_sheet_check.sheet_origin(layout,media)
        storey_sheet_check.plot(matches[0],layout.name,media,plot,exe,origin)
        result.append(dict(sheet=number,dwg_sha256=file_hash(matches[0]),plot_sha256=file_hash(plot),
                           plot_measurement=storey_sheet_check.measure_paper(layout,plot,media,origin),members=len(native)))
    summary=dict(native_sheets=len(sheets),expected_members=len(elements),identified=len(seen),issues=issues,
                 missing=sorted(elements.keys()-seen.keys()),repeated=[eid for eid,k in seen.items() if k!=1],sheets=result)
    (out/"audit.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("directory","geometry","out","autocad"):parser.add_argument("--"+name,type=Path,required=True)
    a=parser.parse_args()
    print(json.dumps(audit(a.directory,a.geometry,a.out,a.autocad)))
