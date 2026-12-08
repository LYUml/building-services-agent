"""Bind native K-Select reports to an editable diffuser schedule."""
import json
from pathlib import Path
import subprocess

from . import drawing_document, workspace
from .cli import digest


PIN = "3eecd3710e976927c4b7c639900e833d12150453"
READER = """
from hashlib import sha256
from importlib.util import find_spec
import json, sys
from pathlib import Path
from cli_anything.kselect import __version__
source = Path(find_spec('cli_anything.kselect.core').origin).read_bytes().replace(b'\\r\\n', b'\\n')
if __version__ != '0.1.1' or sha256(source).hexdigest() != '4c7cbc281c9029f35ff744ce74649f5f138f26ba51cb379613b5cd8b5244243c':
    raise ValueError('Expected the pinned K-Select report verifier')
from cli_anything.kselect.core import KSelectError, PerformanceRequest, verify_report
try:
    print(json.dumps(verify_report(sys.argv[1], PerformanceRequest(**json.loads(sys.argv[2])))))
except KSelectError as exc:
    print(json.dumps(exc.as_dict()))
"""


def sheet(rows, source):
    entities=[]
    def label(x,y,value,height,origin):
        entities.append(dict(id="cell-"+str(len(entities)+1),kind="text",layer="M-SCHEDULE",
                             source=origin,classification="given",height=height,rotation=0,
                             insert=[x,y],text=str(value)))
    columns=(9,43,83,120,143,171,199,224,257)
    for x,name in zip(columns,("MARK","MODEL / MODULE","BORDER","NECK","Q (L/s)","Q (cfm)","P (Pa)","THROW (m)","NC")):
        label(x,151,name,2.5,source)
    for i,row in enumerate(rows):
        report=row["report"]
        si=report["si"]
        nc=report["selected"]["nc"]
        values=(row["mark"],report["model"]+" / "+report["module"],report["border"],f'{report["neck_in"]:g} in',f'{si["airflow_lps"]:.2f}',
                f'{report["selected"]["airflow_cfm"]:g}',f'{si["pressure_pa"]:.2f}',f'{si["throw_m"]:.2f}',
                "N/R" if nc is None else str(nc))
        for x,value in zip(columns,values):
            label(x,141-i*9,value,2.6,report["sha256"])
    label(9,165,"Native GRD specified-airflow selections",2.6,source)
    label(9,42,"Horizontal throw at 50 fpm terminal velocity. P is the catalogue pressure at the selected duty.",2.4,source)
    label(9,35,"N/R indicates the catalogue has no numeric noise criterion at the selected duty.",2.4,source)
    return dict(schema="bsa.drawing-document/1",source=source,units="mm",blocks={},
                layers={"M-SCHEDULE":dict(color=7,lineweight=18)},entities=entities,
                sheet=dict(paper="A4",window=[0,0,277,190],scale=1,title="DIFFUSER PRODUCT SCHEDULE",
                           number="HV-02",reference_length=20))


def run(schedule,out,python,*,autocad=None):
    schedule,out=Path(schedule).resolve(),Path(out).resolve()
    if not workspace.allowed(schedule) or not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a project schedule and a fresh output directory")
    if not python or not Path(python).is_file():
        raise ValueError("Configure the pinned K-Select toolkit interpreter on the host")
    source=digest(schedule)
    data=json.loads(schedule.read_text(encoding="utf-8-sig"))
    if data.get("schema")!="bsa.terminal-product/1" or not 1<=len(data.get("terminals",[]))<=10:
        raise ValueError("A product sheet requires one to ten scheduled marks")
    rows=[]
    marks=set()
    for row in data["terminals"]:
        tag=row["mark"]
        if not isinstance(tag,str) or not tag.strip() or len(tag)>16 or not tag.isascii() or not tag.isprintable() or tag in marks:
            raise ValueError("Expected unique printable terminal marks of up to 16 characters")
        marks.add(tag)
        pdf=(schedule.parent/row["pdf"]).resolve()
        if not workspace.allowed(pdf) or pdf.suffix.lower()!=".pdf" or not pdf.is_file():
            raise ValueError("Select the saved manufacturer PDF in the project")
        expected={"model","neck_in","module","border","airflow","airflow_unit"}
        if set(row["request"])!=expected:
            raise ValueError("Supply the product identity and explicit design airflow with units")
        identity=digest(pdf)
        process=subprocess.run([str(Path(python).resolve()),"-I","-c",READER,str(pdf),json.dumps(row["request"])],
                               capture_output=True,text=True,timeout=45,check=True)
        verified=json.loads(process.stdout)
        if not verified.get("ok"):
            raise ValueError(f"{tag}: {verified.get('error',{}).get('message','Report mismatch')}")
        if verified["report"]["sha256"]!=identity or digest(pdf)!=identity or not all(verified["checks"].values()):
            raise ValueError("Manufacturer report changed or failed verification")
        rows.append(dict(mark=tag,**verified))
    if digest(schedule)!=source:
        raise ValueError("Product schedule changed during verification")
    out.mkdir(parents=True,exist_ok=False)
    project=out/"drawing.json"
    project.write_text(json.dumps(sheet(rows,source),indent=2),encoding="utf-8")
    drawing=drawing_document.run(project,out/"sheet",autocad=autocad)
    result=dict(schema="bsa.terminal-product-result/1",upstream_commit=PIN,input_sha256=source,
                selections=rows,drawing=drawing)
    (out/"product-schedule.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
