"""Run a reviewed submission or read a finished issue using the same neutral native operator."""
import argparse
import json
from pathlib import Path
import shutil

from bsa import revit_batch, storey_issue
from bsa.source_refs import file_hash


HERE = Path(__file__).resolve().parent


def execute(work, out, revit, runner, *, reviewed_sha=None, issued=None, phase="issue", baseline=None):
    order = json.loads((work/"order.json").read_text(encoding="utf-8"))
    root = Path(storey_issue.__file__).parent
    parts = [(root/"native_storey_reader.py").read_text(encoding="utf-8"),
             (root/"native_storey_job.py").read_text(encoding="utf-8").split("def await_instruction")[0],
             (root/"native_air_change.py").read_text(encoding="utf-8").split("def apply_air_change")[0]]
    if issued is None:
        edit = work/"edit.py"
        if file_hash(edit)!=reviewed_sha:
            raise ValueError("Select the exact reviewed native submission")
        parts.append(edit.read_text(encoding="utf-8-sig"))
    folder = out/"model"
    out.mkdir(parents=True,exist_ok=False)
    folder.mkdir()
    source = issued or (baseline/"model"/order["model"] if phase=="revise" else work/"input"/order["model"])
    if not issued and phase=="issue" and file_hash(source)!=order["files"][order["model"]]:
        raise ValueError("The original mechanical arm input changed")
    link = work/"input"/order["link"]
    if file_hash(link)!=order["files"][order["link"]]:
        raise ValueError("The original architectural arm input changed")
    shutil.copyfile(source,folder/order["model"])
    shutil.copyfile(link,folder/order["link"])
    (out/"plots").mkdir()
    job=dict(order=order,phase=phase,model=str(folder/order["model"]),link=str(folder/link.name),out=str(out),
             work=str(work),read_only=bool(issued),original_model=str(work/"input"/order["model"]),original_sheets=None)
    if baseline:
        job["original_sheets"]=storey_issue.read(baseline/"original-sheets.json")
    parts.append((HERE/"neutral_node.py").read_text(encoding="utf-8"))
    proc = revit_batch.start(out/"host",revit,runner,job,"\n".join(parts))
    try:
        report = revit_batch.wait(out/"receipt.json",proc,600)
    finally:
        exit_code = revit_batch.wait_for_exit(proc,90)
    report.update(revit_exit_code=exit_code,model_sha256=file_hash(folder/order["model"]))
    storey_issue.write(out/"operator.json",report)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("work","out","revit","runner"):p.add_argument("--"+name,type=Path,required=True)
    for name in ("baseline","issued"):p.add_argument("--"+name,type=Path)
    p.add_argument("--phase",choices=("issue","revise"),default="issue")
    p.add_argument("--reviewed-sha")
    a=p.parse_args()
    print(json.dumps(execute(a.work.resolve(),a.out.resolve(),a.revit,a.runner,phase=a.phase,baseline=a.baseline,
                             issued=a.issued,reviewed_sha=a.reviewed_sha),indent=2))
