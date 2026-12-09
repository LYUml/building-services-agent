"""Use the same AutoCAD conversion, native reopening and fixed-scale plot for either arm."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

import ezdxf
from bsa.cad_intake import export_dwg
from bsa.cad_sheet import plot
from bsa.source_refs import file_hash


HERE=Path(__file__).resolve().parent


def entity_values(path):
    values=Counter()
    def xyz(point):
        return tuple(round(v,5) for v in point)
    for e in ezdxf.readfile(path).modelspace():
        typ=e.dxftype()
        if typ=="TEXT":
            # AutoCAD recomputes the left edge of right-justified text on save.
            # Its placement is defined by the alignment point in both files.
            align,anchor,other=e.get_placement()
            data=(e.dxf.text,align.name,xyz(anchor),xyz(other) if other is not None else None,
                  round(e.dxf.height,5),round(e.dxf.rotation,5),round(e.dxf.width,5),e.dxf.style.casefold())
        elif typ=="LINE":
            data=tuple(sorted((xyz(e.dxf.start),xyz(e.dxf.end))))
        elif typ=="SOLID":
            data=tuple(xyz(getattr(e.dxf,"vtx"+str(i))) for i in range(4))
        else:raise ValueError("Unexpected submitted entity type "+typ)
        values[(typ,e.dxf.layer,data)]+=1
    return values


def run(work,out,exe):
    work,out,exe=(Path(p).resolve() for p in (work,out,exe))
    convert=runpy.run_path(str(HERE.parent/"floor-network/operator_dwg.py"))["convert"]
    sheets=json.loads((work/"submission.json").read_text(encoding="utf-8-sig"))["sheets"]
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for sheet in sheets:
        source=(work/sheet["dxf"]).resolve()
        key=sheet["sheet_id"]
        if Path(key).name!=key or not source.is_relative_to(work):
            raise ValueError("Submission references a path outside the benchmark")
        folder=out/key
        dwg=convert(source,folder,exe)
        reopened=export_dwg(dwg,folder/"reopened",exe)
        before,after=entity_values(source),entity_values(reopened)
        if before!=after:
            raise ValueError("Editable drawing geometry changed on reopening " + key)
        p=sheet["plot_settings"]
        if "A3" not in p["paper"] or p["units"]!="mm" or p["orientation"]!="landscape":
            raise ValueError("Submitted plot settings differ from the work order")
        settings=dict(paper="A3",source="Competitor's submitted fixed-scale plot settings",
                      window_drawing_units=p["model_window"],scale_denominator=p["scale_denominator"],
                      reference_handle=p["print_reference_handle"],pdf_tolerance_mm=.2)
        trace=plot(dwg,source,settings,dwg.with_suffix(".pdf"),exe)
        rows.append(dict(sheet=key,dwg_sha256=file_hash(dwg),reopened_sha256=file_hash(reopened),
                         pdf_sha256=file_hash(dwg.with_suffix(".pdf")),entities=sum(after.values()),
                         reference_mm=trace["reference_measured_mm"]))
    grade=runpy.run_path(str(HERE/"grade_schedule.py"))["grade"](work,out)
    (out/"operator.json").write_text(json.dumps(dict(pages=rows,grade=grade),indent=2),encoding="utf-8")
    return grade


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("work","out","autocad"):p.add_argument(k,type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.work,a.out,a.autocad)))
