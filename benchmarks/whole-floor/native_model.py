"""Run an inspected competitor submission on a disposable model and independently reopen it."""
import argparse
import json
from pathlib import Path
from textwrap import indent

from bsa import revit_batch, storey_issue
from bsa.source_refs import file_hash


def execute(work, out, revit, runner, reviewed_sha):
    script=work/"edit.py"
    if file_hash(script)!=reviewed_sha:
        raise ValueError("The submitted native code differs from the inspected file")
    member_index=Path(__file__).with_name("member-index.json")
    model,link,index=storey_issue.stage(work/"input",member_index,out)
    job=storey_issue.job_paths(out,model,link,index,"benchmark")
    job["benchmark_root"]=str(work)
    job["benchmark_geometry"]=str(work/"geometry.json")
    src=Path(storey_issue.__file__).parent
    body=(src/"native_storey_reader.py").read_text(encoding="utf-8")
    body+="\ndef author_submission(doc, original, ROOT):\n"+indent(script.read_text(encoding="utf-8-sig"),"    ")
    body+="\n"+(src/"native_storey_job.py").read_text(encoding="utf-8")
    proc=revit_batch.start(out/"host",revit,runner,job,body)
    return revit_batch.wait(job["receipt"],proc,900)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ("work","out","revit","runner"):parser.add_argument("--"+field,required=True,type=Path)
    parser.add_argument("--reviewed-sha",required=True)
    a=parser.parse_args()
    print(json.dumps(execute(a.work.resolve(),a.out.resolve(),a.revit,a.runner,a.reviewed_sha)))
