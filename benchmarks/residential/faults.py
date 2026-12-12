"""Regression fixture builder. Damage only disposable copies of the verified base issue."""

import argparse
from pathlib import Path
import shutil

from bsa import (
    residential_design as design,
    residential_issue,
    residential_review,
    revit_batch,
    workspace,
)
from bsa.source_refs import file_hash

SCRIPT = """
def simulate():
    app=__revit__.Application
    if __revit__.ActiveUIDocument is not None: raise ValueError('Empty host required')
    results={}
    for key in ('cut','redistributed'):
        doc=app.OpenDocumentFile(JOB['model'])
        try:
            if not same_path(doc.PathName,JOB['model']):raise ValueError('Unexpected fixture')
            rows={e['mark']:e for e in native_elements(doc)}
            link=one(e for e in els(doc,DB.RevitLinkInstance))
            if not any(same_path(link.GetLinkDocument().PathName,s) for s in JOB['copies']):
                raise ValueError('Different architecture')
            def fault():
                a=doc.GetElement(rows['SA-09-1']['uid'])
                b=doc.GetElement(rows['SA-12-1']['uid'])
                if key=='cut':
                    peer=doc.GetElement(rows['SA-09-1-D']['uid'])
                    port=one(ports(a))
                    port.DisconnectFrom(near(peer,port.Origin))
                    DB.ElementTransformUtils.MoveElement(doc,a.Id,vec(60,0,0))
                else:
                    dut(a,rows['SA-09-1']['flow_l_s']+2)
                    dut(b,rows['SA-12-1']['flow_l_s']-2)
            transaction(doc,'Isolated regression fixture',fault)
            doc.SaveAs(JOB[key])
        finally:doc.Close(False)
        doc=app.OpenDocumentFile(JOB[key])
        try:
            if not same_path(doc.PathName,JOB[key]) or doc.IsModified:raise ValueError('Unverified fixture')
            results[key]=dict(elements=native_elements(doc),view_data=inspect_views(doc))
        finally:doc.Close(False)
    return results

try:
    report=simulate()
except Exception:
    report=dict(error=traceback.format_exc())
publish_native(JOB['output'],report)
"""


def run(issue, out, revit, runner):
    issue, out = issue.resolve(), out.resolve()
    if not workspace.allowed(issue) or not workspace.intake_output(out):
        raise ValueError("Local project required")
    inputs = design.read(issue / "issue.json")
    base = design.read(issue / "base.json")
    design_data = design.read(issue / "design.json")

    def verify(data):
        return residential_review.verify(
            data, design_data["option"], design_data["order"], inputs["unit"], False
        )

    verify(base)
    out.mkdir(parents=True, exist_ok=False)
    frozen = {
        "Air.rvt": inputs["issues"]["base"]["model_sha256"],
        "Building.rvt": inputs["building_sha256"],
    }

    def audit():
        for name, sha in frozen.items():
            if file_hash(out / name) != sha or file_hash(issue / name) != sha:
                raise ValueError("Source changed")

    for name in frozen:
        shutil.copyfile(issue / name, out / name)
    audit()
    job = dict(
        action="sample",
        operation="residential-fixture",
        model=str(out / "Air.rvt"),
        copies=[str(p / "Building.rvt") for p in (issue, out)],
        cut=str(out / "Disconnected.rvt"),
        redistributed=str(out / "Redistributed.rvt"),
        output=str(out / "observed.json"),
    )
    body = residential_issue.native_script().split("def author_system():")[0] + SCRIPT
    compile(body, "Repeated readback fixtures", "exec")
    proc = revit_batch.start(out / "host", revit, runner, job, body)
    try:
        data = revit_batch.wait(out / "observed.json", proc)
    finally:
        code = revit_batch.wait_for_exit(proc)
    audit()
    result = dict(revit_exit_code=code, baseline="pass", unchanged_frozen_sources=True)
    if set(data) != {"cut", "redistributed"}:
        raise ValueError("Incomplete fault fixtures")
    for key, observed in data.items():
        rows = observed["elements"]
        terms = {
            e["mark"]: e["flow_l_s"]
            for e in rows
            if e["category"] == "OST_DuctTerminal"
        }
        total = sum(v for k, v in terms.items() if k.startswith("SA-"))
        if total != inputs["issues"]["base"]["flow_l_s"]:
            raise ValueError("Changed total")
        if key == "redistributed" and (terms["SA-09-1"], terms["SA-12-1"]) != (31, 27):
            raise ValueError("Redistribution did not persist")
        try:
            verify(observed)
        except ValueError as exc:
            reason = str(exc)
            if key == "cut" and "port" not in reason:
                raise
            if key == "redistributed" and not all(
                w in reason for w in ("Duty mismatch", "SA-09-1", "SA-12-1")
            ):
                raise
            result[key] = dict(
                detected=reason,
                flow_l_s=total,
                pair=[terms["SA-09-1"], terms["SA-12-1"]],
                model_sha256=file_hash(Path(job[key])),
            )
        else:
            raise ValueError("Expected a failed check")
    design.write(out / "negative.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("issue", "out", "revit", "runner"):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    print(run(a.issue, a.out, a.revit, a.runner))
