"""Run either independent Codex arm on identical complete sales office inputs."""
import argparse
import json
from pathlib import Path
import runpy
import shutil

HERE = Path(__file__).resolve().parent
PHASE = HERE.parent / "floor-network" / "run_phase.py"
PROMPT = """Work only in this project. Use the original mechanical and architectural RVTs in input,
the neutral Revit inventory floor.json, family-map.json and brief.json. Complete the entire sales floor.
Identify and measure all 16 linked rooms, retain existing services and add the two scheduled VAV branches
with ceiling-supported terminals in rooms 010 and 011. Use the allocated flows, physical HVAC connections,
and the sizes measured from the saved model. Deliver an editable native whole-floor plan, room identification,
member-referenced sizes and airflows, native sheets with title blocks and editable duties for the entire level.
Include setting-out dimensions, tags and the two upstream interfaces for the new branches.
The common operator handles model copy, Revit 2027.3, Save/Close/Reopen, DWG export, AutoCAD reopening and plots.
Submit edit.py (body of author_submission(doc, link, original, ROOT), using Autodesk.Revit.DB as DB and
IronPython 3.4) or submit request.json naming a fixed installed engineering MCP operation with its project-relative
arguments. The operator executes that submission against your own input. Your code owns its transactions in
the supplied private document. It may read this project's input JSON files. Let the operator handle application
state and persistence. Record your entry in model-submission.json. The same blind engineering checks apply to
both routes. You can consult the installed RevitAPI.xml and your installed project tools."""


def run(args):
    phase=runpy.run_path(str(PHASE))
    if not args.attempt:
        phase["setup"](args.work,args.originals,args.inventory)
        if args.arm=="bsa":
            shutil.copyfile(HERE.parents[1]/".agents/skills/mep-revit/SKILL.md",args.work/"SKILL.md")
    args.phase,args.source="office",None
    phase["measure"](args,prompt=PROMPT+("\nYour installed BSA skill is in SKILL.md." if args.arm=="bsa" else ""))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("work","originals","inventory","python","codex"):p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--arm",choices=("stock","bsa"),required=True)
    p.add_argument("--model",default="gpt-6.2-sol")
    p.add_argument("--attempt")
    run(p.parse_args())
