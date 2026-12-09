"""Execute a frozen, reviewed sales-office submission, then independently reopen its outputs."""
import ast
import json
from pathlib import Path
from textwrap import indent

from bsa import public_floor, revit_batch, revit_floor, storey_issue
from bsa.source_refs import file_hash


def execute(work,out,revit,runner,reviewed_sha):
    script=work/"edit.py"
    if file_hash(script)!=reviewed_sha:raise ValueError("Changed office submission")
    model,job,_=public_floor.stage(out,models=work/"input")
    job.update(batch=True,benchmark_root=str(work),plots=str(out/"plots"))
    (out/"plots").mkdir()
    native=Path(storey_issue.__file__).parent
    sources=[revit_floor.native_source(),(native/"native_storey_reader.py").read_text(encoding="utf-8"),
             (native/"native_storey_job.py").read_text(encoding="utf-8").split("def execute_document():")[0]]
    submission=script.read_text(encoding="utf-8-sig")
    tree=ast.parse(submission)
    has_entry=any(isinstance(node,ast.FunctionDef) and node.name=="author_submission" for node in tree.body)
    explicit_call=any(isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and
                      getattr(node.value.func,"id",None)=="author_submission" for node in tree.body)
    if not has_entry or explicit_call:
        submission="def author_submission(doc,link,original,ROOT):\n"+indent(submission,"    ")
    sources.extend([submission,(Path(__file__).with_name("native_office_job.py")).read_text(encoding="utf-8")])
    process=revit_batch.start(out/"host",revit,runner,job,"\n".join(sources))
    return revit_batch.wait(out/"native.json",process,900)
