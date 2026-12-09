"""Grade the neutral reopen without using the issue planner or its review results."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import re

from bsa import cad_intake
from bsa import storey_sheet_check
from bsa.storey_sheet_check import texts


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def quantities(text):
    return [float(q.replace(",",".")) for q in re.findall(r"(?<!\d)\d+(?:[.,]\d+)?",text)]


def includes(values, expected, tolerance=.011):
    return any(abs(q-expected)<=tolerance for q in values)


def main(order, original, out, revised, autocad):
    floor,sheets = read(out/"floor.json"), read(out/"sheets.json")
    old = {e["id"]:e for e in original["elements"]}
    new = {e["id"]:e for e in floor["elements"]}
    terminal = next(e for e in new.values() if e["uid"]==order["terminal"]["uid"])
    tid = terminal["id"]
    target = order["change"]["target_xyz_mm"] if revised else order["terminal"]["initial_xyz_mm"]
    duty = order["change"]["target_l_s"] if revised else order["terminal"]["initial_l_s"]
    rows = {}
    rows["whole_primary_floor"] = {(e["uid"],e["id"]) for e in old.values()}=={(e["uid"],e["id"]) for e in new.values()}
    rows["terminal_position_and_duty"] = (math.dist(terminal["path_mm"][0],target)<=order["position_tolerance_mm"]
                                          and abs(terminal["flow_l_s"]-duty)<=order["flow_tolerance_l_s"])
    signature = lambda m:{(e["id"],p["id"]):(sorted(p["peers"]),p["size_mm"],p["shape"])
                          for e in m.values() for p in e["ports"]}
    rows["original_ports_and_sections"] = signature(old)==signature(new)
    fixed = next(e for e in new.values() if e["uid"]==order["handoff"]["uid"])
    found = []
    queue = deque([(tid,[tid])])
    while queue:
        eid,path = queue.popleft()
        if eid==fixed["id"]:
            found=path
            break
        for port in new[eid]["ports"]:
            for other,port_id in port["peers"]:
                if other not in new or other in path:continue
                back = next((p for p in new[other]["ports"] if p["id"]==port_id),None)
                if (back and [eid,port["id"]] in back["peers"] and math.dist(port["xyz_mm"],back["xyz_mm"])<.5
                        and (other!=fixed["id"] or port_id==order["handoff"]["port"])):
                    queue.append((other,path+[other]))
    ducts=[i for i in found if new[i]["category"]=="OST_DuctCurves"]
    rows["physical_route_and_recalculated_duty"] = bool(found and ducts and all(abs(new[i]["flow_l_s"]-duty)<.011 for i in ducts))
    shift=math.dist(target,old[tid]["path_mm"][0])
    changes=[math.dist(*new[i]["path_mm"])-math.dist(*old[i]["path_mm"]) for i in ducts]
    rows["duct_adapted_to_outlet"] = bool(changes) and abs(max(map(abs,changes))-shift)<.5
    rows["fixed_handoff_and_other_geometry"] = all(a["path_mm"]==new[i]["path_mm"] and a["bounds_mm"]==new[i]["bounds_mm"]
                                                   for i,a in old.items() if i not in found[:-1] and i in new)
    notes=[n for sheet in sheets for view in sheet["plans"] for n in view["notes"]]
    rows["all_rooms_on_native_plan"] = all(any((r["number"] in n["text"] and r["name"].casefold() in n["text"].casefold())
                                               or n.get("tagged_room_uid")==r["uid"] for n in notes) for r in original["rooms"])
    neck=terminal["ports"][0]["size_mm"]
    lower,upper=terminal["bounds_mm"]
    def on_device(point):
        return all(lo-.5<=value<=hi+.5 for value,lo,hi in zip(point[:2],lower[:2],upper[:2]))
    rows["terminal_label_and_leader"] = any(terminal["mark"] in n["text"] and includes(quantities(n["text"]),duty)
        and all(includes(quantities(n["text"]),size,.11) for size in neck) and
        any(on_device(p) for p in n["leaders_mm"]) for n in notes)
    required={i for i,e in new.items() if e["category"] in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal")}
    observed={}
    measured={}
    for s in sheets:
        for schedule in s["schedules"]:
            heads=next((r for r in schedule["cells"] if any("flow" in c.casefold() for c in r)),[])
            flow_cols=[i for i,c in enumerate(heads) if "flow" in c.casefold()]
            size_cols=[i for i,c in enumerate(heads) if re.search(r"section|size|width|height|diameter",c,re.I)]
            for cells in schedule["cells"]:
                for cell in cells:
                    match=re.fullmatch(r"(?:[DFT]\s+)?(\d{5,})",cell.strip())
                    if match and int(match[1]) in required:
                        eid=int(match[1])
                        observed.setdefault(eid,[]).append(cells)
                        measured[eid]=(quantities(" ".join(cells[i] for i in flow_cols)),
                                       quantities(" ".join(cells[i] for i in size_cols)))
    rows["editable_native_schedule_census"] = set(observed)==required and all(len(r)==1 for r in observed.values())
    rows["changed_schedule_values"] = all(i in measured and includes(measured[i][0],duty)
                                          and all(includes(measured[i][1],size,.11)
                                                  for size in new[i]["ports"][0]["size_mm"]) for i in [tid,*ducts])
    rows["titled_native_sheets"] = len(sheets)>=2 and all(len(s["titleblocks"])==1 and s["number"] for s in sheets)
    import ezdxf
    printed=set()
    plotted_notes=[]
    dxf_outputs=[]
    pdf_text=[]
    plotted_titles=set()
    import pymupdf
    native_pdf=out/"plots/Mechanical floor issue.pdf"
    paper={}
    if native_pdf.is_file():
        with pymupdf.open(native_pdf) as document:
            for sheet,page in zip(sheets,document):
                paper[sheet["number"]]=[v*25.4/72 for v in (page.rect.width,page.rect.height)]
    for i,dwg in enumerate(sorted((out/"plots").glob("*.dwg"))):
        folder=out/("cad-"+str(i+1))
        dxf=cad_intake.export_dwg(dwg,folder,autocad)
        dxf_outputs.append(str(dxf))
        doc=ezdxf.readfile(dxf)
        plotted_notes.extend(texts(doc.modelspace()))
        for layout in doc.layouts:
            if layout.name=="Model":continue
            labels=list(texts(layout))
            numbers={text for _,_,text in labels}&paper.keys()
            if len(numbers)==1:
                number=numbers.pop()
                media=next((m for m in storey_sheet_check.MEDIA if
                            max(abs(a-b) for a,b in zip(m,paper[number]))<.3),None)
                if media:
                    origin=storey_sheet_check.sheet_origin(layout,media)
                    storey_sheet_check.prepare_title_ink(layout,out/"plots")
                    plot=folder/"Drawing.pdf"
                    storey_sheet_check.plot(dwg,layout.name,media,plot,autocad,origin)
                    with pymupdf.open(plot) as document:
                        text=document[0].get_text()
                    if number in text:plotted_titles.add(number)
                    pdf_text.append(text)
            for x,y,label in labels:
                m=re.fullmatch(r"(?:[DFT]\s+)?(\d{5,})",label)
                if m and int(m[1]) in observed:
                    eid=int(m[1])
                    normalize=lambda text:" ".join(text.split())
                    same_line=[normalize(t) for a,b,t in labels if a>=x-.1 and abs(b-y)<.15]
                    if all(normalize(c) in same_line for c in observed[eid][0] if c.strip()):printed.add(eid)
    rows["dwg_reopened_schedule_census"] = printed==required and bool(required)
    scales=[v["scale"] for sheet in sheets for v in sheet["plans"]]
    rows["dwg_terminal_annotation"]=False
    for x,y,heading in plotted_notes:
        if not re.search(r"(?<!\d)"+re.escape(terminal["mark"])+r"(?!\d)",heading):continue
        for scale in scales:
            adjacent=" ".join(t for a,b,t in plotted_notes if abs(a-x)<scale and abs(b-y)<scale*12)
            if ("l/s" in adjacent.casefold() and includes(quantities(adjacent),duty) and
                    all(includes(quantities(adjacent),q,.11) for q in neck)):
                rows["dwg_terminal_annotation"]=True
    plotted=" ".join(pdf_text)
    rows["plotted_titles_and_member_ids"] = (plotted_titles==set(paper) and bool(paper) and
                                             all(str(i) in plotted for i in required))
    return dict(status="pass" if all(rows.values()) else "fail",checks=rows,passed=sum(rows.values()),total=len(rows),
                terminal_id=tid,position_mm=terminal["path_mm"][0],flow_l_s=terminal["flow_l_s"],physical_path=found,
                duct_length_change_mm=changes,rooms=len(original["rooms"]),members=len(new),schedule_rows=len(observed),
                dwg_rows=len(printed),dwgs=len(dxf_outputs),native_sheets=[s["number"] for s in sheets])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("order","inventory","out","autocad"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--revised",action="store_true")
    args=p.parse_args()
    score=main(read(args.order),read(args.inventory)["storey"],args.out,args.revised,args.autocad)
    (args.out/"grade.json").write_text(json.dumps(score,indent=2),encoding="utf-8")
    print(json.dumps(score))
