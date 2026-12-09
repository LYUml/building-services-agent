"""Run an isolated Codex arm for the same two-stage native floor work order."""
import argparse
import json
from pathlib import Path
import runpy
import shutil

from bsa.source_refs import file_hash


HERE = Path(__file__).resolve().parent
PROMPT = """Work only in this project using the installed Python and available project tools.
The same operator will run both phases on your submission in Revit 2027.3, save, close, reopen,
export your native sheets to DWG and PDF, and reopen the DWGs in AutoCAD 2027. Inspect order.json,
the two original RVTs in input and the neutral initial inventory floor.json (host coordinates in mm).
First issue a complete mechanical floor plan with every linked room identified and editable native
schedules of every duct, flex duct and terminal on the selected datum, with model member identifiers,
nominal cross sections and actual flows. Issue the main model and primary design option only, and
preserve all secondary-option members. Use native title blocks, readable views and a leader on the
specified diffuser showing its mark, section and flow. Then, on that saved issue, implement the change
instruction. Preserve native identities, the floor mounting, unrelated work and existing physical
connections. The duct geometry and flow must follow the moved diffuser to its fixed branch damper.
Refresh the actual floor plan leader, annotated values and native schedule and check the saved issue.
Submit edit.py defining author_submission(doc, order, phase, ROOT) for the private Autodesk.Revit.DB
document. phase is 'issue' or 'revise'. DB is imported as DB and Revit uses IronPython 3.4. Own your
transactions, leave application lifecycle, file saves, reopen and export to the operator. Alternatively
submit request.json identifying a fixed installed engineering operation for both phases. Include
model-submission.json naming the entry. Do not retrieve other submissions or inspect other workspaces.
The same inputs, native hosts, blind checks and one native-feedback retry are available to both arms."""


def run(args):
    if not args.attempt:
        args.work.mkdir(parents=True,exist_ok=False)
        (args.work/"input").mkdir()
        order = json.loads(args.order.read_text(encoding="utf-8"))
        for name, digest in order["files"].items():
            source = args.originals/name
            if file_hash(source) != digest:
                raise ValueError("Original model hashes differ between arms")
            shutil.copyfile(source,args.work/"input"/name)
        shutil.copyfile(args.order,args.work/"order.json")
        shutil.copyfile(args.inventory,args.work/"floor.json")
        if args.arm == "bsa":
            dest=args.work/".agents/skills/mep-revit"
            dest.mkdir(parents=True)
            shutil.copyfile(HERE.parents[1]/".agents/skills/mep-revit/SKILL.md",dest/"SKILL.md")
            (args.work/"AGENTS.md").write_text("Use the installed mep-revit skill and the engineering operation catalogue for native floor work. The common operator holds the native seats.\n",encoding="utf-8")
    args.source, args.phase = None, "floor-revision"
    runpy.run_path(str(HERE.parent/"floor-network/run_phase.py"))["measure"](args,prompt=PROMPT)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("work","inventory","originals","python","codex"):
        parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--order",type=Path,default=HERE/"golden-nugget.json")
    parser.add_argument("--arm",choices=("stock","bsa"),required=True)
    parser.add_argument("--model",default="gpt-6.2-sol")
    parser.add_argument("--attempt")
    run(parser.parse_args())
