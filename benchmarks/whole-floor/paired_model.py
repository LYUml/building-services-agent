"""Stage the identical Snowdon documentation task for independently run native authoring arms."""
import argparse
import json
from pathlib import Path
import runpy
import shutil

from bsa.source_refs import file_hash

HERE = Path(__file__).resolve().parent
PROMPT = """Complete model_phase in brief.json for the entire Snowdon HVAC L2 storey.
floor.json is the neutral Revit inventory including stable member IDs, native parameters and units.
geometry.json contains independently read room loops, space boundaries and member paths in host mm.
All six linked original RVTs are in input. Preserve native model members, duties and connections.
Create an editable Revit plan for the full storey, with member-referenced section and flow
information, room identification, native sheet and title block. Provide editable schedule or linked
annotations covering every rigid duct, flex duct and terminal. Use area, flow and dimensions from
the provided model. Identify your new native views and sheets in model-submission.json.
You can use your installed project tools. The common licensed native operator runs both submissions.
Submit edit.py as the body of author_submission(doc, original, ROOT) in IronPython 3.4 on Revit
2027.3. DB is Autodesk.Revit.DB, doc is your dedicated working document, original is geometry.json
as a Python dictionary and ROOT is your isolated work directory. Use native transactions inside
that document. The common operator handles opening links, saving, closing, reopening and reading
the output. Leave application state, original files and other projects to the operator.
You can consult the installed RevitAPI.xml. Record any missing work accurately."""


def run(args):
    brief = json.loads((HERE/"brief.json").read_text(encoding="utf-8"))
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    geometry = json.loads(args.geometry.read_text(encoding="utf-8"))
    if inventory["model_sha256"] != brief["mechanical_sha256"] or inventory["level"] != geometry["level"]:
        raise ValueError("The public source and native observations must match the work order")
    work = args.work.resolve()
    if work.is_relative_to(HERE.parents[1]):
        raise ValueError("Select an independent external benchmark workspace")
    work.mkdir(parents=True,exist_ok=False)
    (work/"input").mkdir()
    for sample in args.models.glob("Snowdon Towers Sample *.rvt"):
        shutil.copyfile(sample,work/"input"/sample.name)
    if file_hash(work/"input/Snowdon Towers Sample HVAC.rvt") != brief["mechanical_sha256"]:
        raise ValueError("Unexpected public mechanical source")
    members = {r["element_id"] for c, rows in inventory["groups"].items() if c not in ("Rooms","Spaces") for r in rows}
    geometry["elements"] = [e for e in geometry["elements"] if e["id"] in members]
    if {e["id"] for e in geometry["elements"]} != members:
        raise ValueError("The independent native geometry does not cover the full frozen storey")
    (work/"geometry.json").write_text(json.dumps(geometry), encoding="utf-8")
    shutil.copyfile(args.inventory,work/"floor.json")
    shutil.copyfile(HERE/"brief.json",work/"brief.json")
    prompt = PROMPT
    if args.arm == "bsa":
        shutil.copyfile(HERE.parents[1]/".agents/skills/mep-revit/SKILL.md",work/"SKILL.md")
        prompt += "\nYour installed BSA also provides the project CLI and SKILL.md."
    args.phase, args.source, args.attempt = "model", None, None
    runpy.run_path(str(HERE.parent/"floor-network/run_phase.py"))["measure"](args,prompt=prompt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work","inventory","geometry","models","python","codex"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--arm",choices=("stock","bsa"),required=True)
    parser.add_argument("--model",default="gpt-6.2-sol")
    run(parser.parse_args())
