"""Stage one isolated competitor and run the common L2 schedule task through Codex."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil


HERE=Path(__file__).resolve().parent
PROMPT="""Read brief.json and complete its schedule_phase for the full storey. Start from the same
neutral native inventory floor.json and the public RVT input copies. Work only inside this workspace.
The physical Revit survey was supplied to both arms. Both have the same AutoCAD Core Console installed.
You may use your installed Python and project tools. Produce the sheets and name them in submission.json.
If direct AutoCAD execution is unavailable in the isolated benchmark shell, submit editable DXFs and
plot settings for the common operator to reopen in AutoCAD and plot. The settings must give the model
window [xmin,ymin,xmax,ymax], mm units, paper, scale denominator and the handle of the straight 20 mm
print reference. Use the tolerances in brief.json. Describe any gaps. Do not access other workspaces."""


def run(args):
    args.work=args.work.resolve()
    if args.work.is_relative_to(HERE.parents[1]):
        raise ValueError("Stage the competitor outside the development checkout")
    brief=json.loads((HERE/"brief.json").read_text(encoding="utf-8"))
    source=json.loads(args.inventory.read_text(encoding="utf-8"))
    if source["model_sha256"]!=brief["mechanical_sha256"] or source["level"]!=brief["level"]:
        raise ValueError("Use the frozen native inventory from the specified public model")
    args.work.mkdir(parents=True,exist_ok=False)
    dest=args.work/"input"
    dest.mkdir()
    for path in sorted(args.models.glob("Snowdon Towers Sample *.rvt")):
        shutil.copyfile(path,dest/path.name)
    model=dest/"Snowdon Towers Sample HVAC.rvt"
    if hashlib.sha256(model.read_bytes()).hexdigest()!=brief["mechanical_sha256"]:
        raise ValueError("Incorrect working model")
    shutil.copyfile(args.inventory,args.work/"floor.json")
    shutil.copyfile(HERE/"brief.json",args.work/"brief.json")
    prompt=PROMPT
    if args.arm=="bsa":
        shutil.copyfile(HERE.parents[1]/".agents/skills/mep-revit/SKILL.md",args.work/"SKILL.md")
        prompt+="\nYour installed BSA has the project CLI, its discoverable coordination commands and SKILL.md."
    args.phase="drawing"
    args.source=None
    args.attempt=None
    runpy.run_path(str(HERE.parent/"floor-network/run_phase.py"))["measure"](args,prompt=prompt)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("work","inventory","models","python","codex"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--arm",choices=["stock","bsa"],required=True)
    parser.add_argument("--model",default="gpt-6.2-sol")
    run(parser.parse_args())
