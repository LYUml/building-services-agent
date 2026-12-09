"""Reopen exported Revit DWGs and measure their editable paper-space schedules and plots."""
import math
from collections import Counter
from pathlib import Path

from . import cad_intake, cad_sheet, native_cad
from .source_refs import file_hash


MEDIA = (
    (1066.8,762,"ARCH full bleed E1 (42.00 x 30.00 Inches)"),
    (914.4,609.6,"ARCH full bleed D (36.00 x 24.00 Inches)"),
    (1189,841,"ISO full bleed A0 (1189.00 x 841.00 MM)"),
    (841,594,"ISO full bleed A1 (841.00 x 594.00 MM)"),
    (594,420,"ISO full bleed A2 (594.00 x 420.00 MM)"),
    (420,297,"ISO full bleed A3 (420.00 x 297.00 MM)"),
    (297,210,"ISO full bleed A4 (297.00 x 210.00 MM)"),
)


def texts(layout):
    from ezdxf.lldxf.encoding import decode_dxf_unicode
    for entity in layout.query("TEXT MTEXT"):
        if entity.dxftype()=="MTEXT":
            position=entity.dxf.insert
            text=entity.plain_text()
        else:
            _,position,_=entity.get_placement()
            text=entity.dxf.text
        yield position.x,position.y,decode_dxf_unicode(text.strip())


def schedule_cells(layout, groups):
    labels=list(texts(layout))
    expected={tuple(row["cells"]) for g in groups for row in g["rows"]}
    member_ids={row[0] for row in expected}
    observed=[]
    for x,y,label in labels:
        if label not in member_ids:continue
        # Revit exports schedule cells as editable text, left-aligned on each row.
        # Start at the member ID so a second table at the same Y cannot be mixed in.
        row=sorted((cx,cell) for cx,cy,cell in labels if abs(cy-y)<.1 and cx>=x-.05)
        observed.append(tuple(cell for _,cell in row[:6]))
    if Counter(observed)!=Counter(expected):
        missing=expected-set(observed)
        raise ValueError("DWG schedule differs from its measured member rows: "+str(list(missing)[:2]))
    return len(observed)*6


def plan_labels(model, notes, scale):
    labels=list(texts(model))
    for note in notes:
        x,y=note["xy_mm"]
        for line,text in enumerate(note["text"].splitlines()):
            # A native text note is exported at the top of each typeset line.
            if not any(value==text and abs(tx-x)<scale*.25 and
                       -scale*(6*line+3)<ty-y<scale for tx,ty,value in labels):
                raise ValueError("DWG plan lost or displaced native text: "+text)
    return len(notes)


def office_title(layout,work):
    labels={value for _,_,value in texts(layout)}
    required={work["office_title"],work["issue_date"],"M04_01_2024_001","BSA","Model readback"}
    if required-labels or {"Issue Date","Project Name","Author"} & labels or any("01/01/1970" in s for s in labels):
        raise ValueError("The reopened office DWG has incomplete or stale title fields")
    return work["issue_date"]


def plot(dwg, layout, media, output, exe):
    quote=native_cad.lisp_string
    guard=f'(= (strcase (vl-string-translate (chr 92) "/" (strcat (getvar "DWGPREFIX") (getvar "DWGNAME")))) (strcase {quote(dwg)}))'
    width,height,name=media
    args=["_.-PLOT","_Y",layout,"DWG To PDF.pc3",name,"_M","_L","_N","_W","0,0",
          f"{width},{height}","1=1","_C","_Y","monochrome.ctb","_Y","_N","_Y","_N",str(output),"_N","_Y"]
    command="(command "+" ".join(map(quote,args))+")"
    body=f'(setvar "FILEDIA" 0) (setvar "CMDDIA" 0) (setvar "BACKGROUNDPLOT" 0) (setvar "CTAB" {quote(layout)})'
    script=output.with_suffix(".scr")
    script.write_text(f'(if {guard} (progn {body} {command}))\n_.QUIT\n_Y\n',encoding="ascii")
    before=file_hash(dwg)
    native_cad.execute(Path(exe),dwg,script,output.with_suffix(".log"),120)
    if not output.is_file() or file_hash(dwg)!=before:raise ValueError("Paper-space plot or DWG preservation failed")


def measure_paper(layout, pdf, media):
    from ezdxf.disassemble import recursive_decompose
    size,lines=cad_sheet.pdf_lines(pdf)
    if max(abs(expected-actual) for expected,actual in zip(media[:2],size))>.2:
        raise ValueError("Native DWG plot paper differs from the Revit sheet")
    segments=[]
    for e in recursive_decompose(layout):
        if e.dxftype()=="LINE":
            start,end=e.dxf.start,e.dxf.end
            segments.append(((start.x,start.y),(end.x,end.y)))
    for a,b in sorted(segments,key=lambda pair:math.dist(*pair),reverse=True):
        if math.dist(a,b)<min(size)*.5:break
        for u,v in lines:
            if min(max(math.dist(a,u),math.dist(b,v)),max(math.dist(a,v),math.dist(b,u)))<=.2:
                return dict(paper_mm=size,expected_mm=math.dist(a,b),measured_mm=math.dist(u,v))
    raise ValueError("Could not verify the position and physical scale of a drawn sheet border")


def verify(plots, sheets, work, out, autocad):
    import ezdxf
    from pypdf import PdfReader
    plots,out=Path(plots).resolve(),Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    pages=PdfReader(plots/"Mechanical floor issue.pdf").pages
    if len(pages)!=len(sheets):raise ValueError("Native sheet and PDF counts differ")
    drawings=list(plots.glob("*.dwg"))
    if len(drawings)!=len(sheets):raise ValueError("Native sheet and DWG counts differ")
    result=[]
    for sheet,page in zip(sheets,pages):
        number=sheet["number"]
        matches=[d for d in drawings if " - "+number+" - " in d.name]
        if len(matches)!=1:raise ValueError("Missing unique DWG for sheet "+number)
        path=matches[0]
        directory=out/str(sheet["id"])
        cad_intake.export_dwg(path,directory,autocad)
        doc=ezdxf.readfile(directory/"source-export.dxf")
        layouts=[l for l in doc.layouts if l.name!="Model" and any(t==number for _,_,t in texts(l))]
        if len(layouts)!=1:raise ValueError("Cannot verify editable paper-space title "+number)
        layout=layouts[0]
        date=office_title(layout,work) if work.get("office_title") else None
        groups=[g for g in work["groups"] if g["sheet"]==number]
        cells=schedule_cells(layout,groups)
        notes=plan_labels(doc.modelspace(),work["notes"],sheet["plans"][0]["scale"]) if number==work["plan_sheet"] else 0
        native=[float(d)*25.4/72 for d in (page.mediabox.width,page.mediabox.height)]
        media=next((m for m in MEDIA if max(abs(v-d) for v,d in zip(m,native))<.2),None)
        if media is None:raise ValueError("Unsupported native paper dimensions: "+str(native))
        pdf=directory/"Drawing.pdf"
        # Plot the issued DWG beside its original raster references after checking the active path.
        plot(path,layout.name,media,pdf,autocad)
        result.append(dict(sheet=number,dwg=str(path),dwg_sha256=file_hash(path),plot=str(pdf),plot_sha256=file_hash(pdf),
                           schedule_cells=cells,plan_notes=notes,scale=measure_paper(layout,pdf,media)))
        if date:result[-1]["issue_date"]=date
    return result
