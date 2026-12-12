"""Issue two linked design states from a scoped survey and compare post-close observations."""

from pathlib import Path
import shutil

from . import residential_design as design, residential_review as review
from . import revit_batch, revit_floor, workspace
from .source_refs import file_hash


def native_script():
    def part(name):
        return Path(__file__).with_name(name + ".py").read_text(encoding="utf-8")

    body = "\n\n".join(
        (
            revit_floor.native_source(),
            part("air_design_node"),
            part("native_storey_views"),
            part("native_storey_job").split("def await_instruction")[0],
            part("residential_views"),
            part("residential_node"),
        )
    )
    compile(body, "BSA residential host", "exec")
    return body


def source_template(revit):
    import os

    return (
        Path(os.environ["ProgramData"])
        / "Autodesk"
        / ("RVT " + Path(revit).parent.name.split()[-1])
        / "Templates/English/Mechanical-Default_Metric.rte"
    )


def index_issue(out, order, link, report, revit, runner):
    """An independent reader reopens a second copy. Keep it local and out of automatic design admission."""
    from .knowledge import cases

    path = out / "library" / "changed"
    cases.extract(
        report["model"],
        path,
        order["project"],
        "local-authorized",
        order["source"],
        architecture=link,
        revit=revit,
        runner=runner,
    )
    record = cases.verify(path)
    counts = record["counts"]
    by_room = {
        terminal["mark"]: room["number"]
        for room in cases.load(path)["rooms"]
        for terminal in room["terminals"]
        if terminal["system"] == "SupplyAir"
    }
    expected = {
        t["tag"]: t["room"]
        for t in design.read(out / "design.json")["option"]["outlets"]
    }
    if (
        record["evidence"]["files"]["Revised.rvt"] != report["model_sha256"]
        or counts["members"] != report["components"]
        or counts["terminals"] != len(report["paths"])
        or counts["groups"] != 1
        or counts["port_pairs"] != report["components"] - 1
        or by_room != expected
    ):
        raise ValueError(
            "Independent case reader disagrees with the issued member census"
        )
    return dict(
        path=str(path),
        counts=counts,
        verified_supply_rooms=by_room,
        reviewed_for_transfer=False,
        revit_exit_code=record["evidence"]["revit_exit_code"],
    )


def run(inventory, brief, out, *, revit, runner, autocad, proposal=None):
    from . import residential_cad

    inventory, brief, out = map(lambda x: Path(x).resolve(), (inventory, brief, out))
    if out.exists() or not workspace.intake_output(out):
        raise ValueError("Use a new project issue directory")
    floor, order = design.read(inventory), design.read(brief)
    model = inventory.with_name("Building.rvt")
    template = source_template(revit)
    if (
        not workspace.allowed(model)
        or file_hash(model) != order["building_sha256"]
        or file_hash(template) != order["template_sha256"]
        or floor["revit_exit_code"] != 0
    ):
        raise ValueError(
            "Original survey copy, checked template and exited host required"
        )
    automatic = proposal is None
    if automatic:
        proposal = out / "plan.json"
        design.design(inventory, brief, proposal)
    raw = design.read(proposal)
    if raw.get("inputs") and raw["inputs"] != dict(
        floor=file_hash(inventory), order=file_hash(brief)
    ):
        raise ValueError("Inputs have changed since selection")
    checked = design.validate(floor, order, raw)
    plan = checked["options"][checked["selected"]]
    body = native_script()
    out.mkdir(parents=True, exist_ok=True)
    # One known, hosted template and one survey copy. No submitted file path is executed.
    link = out / "Building.rvt"
    shutil.copyfile(model, link)
    design.write(out / "design.json", dict(option=plan, order=order))
    job = dict(
        action="sample",
        operation="residential",
        family=order["family"],
        link=str(link),
        template=str(template),
        model=str(out / "Air.rvt"),
        issued=str(out / "Revised.rvt"),
        base=str(out / "base.json"),
        changed=str(out / "changed.json"),
        output=str(out / "receipt.json"),
        design=str(out / "design.json"),
    )
    process = revit_batch.start(out / "host", revit, runner, job, body)
    try:
        record = revit_batch.wait(out / "receipt.json", process)
    finally:
        code = revit_batch.wait_for_exit(process, timeout=100)
    if (
        not record["saved_closed_reopened"]
        or file_hash(link) != file_hash(model)
        or file_hash(model) != order["building_sha256"]
    ):
        raise ValueError("Unverified reopen or link revision")
    phases = ("base", "changed")
    native = [design.read(job[k]) for k in phases]
    reports = [
        review.verify(view, plan, order, checked["unit"], bool(i))
        for i, view in enumerate(native)
    ]
    review.continuity(*native, reports)
    for i, (phase, view, report) in enumerate(zip(phases, native, reports)):
        issue = Path(job[("model", "issued")[i]])
        report.update(
            model=str(issue),
            model_sha256=file_hash(issue),
            readback_sha256=file_hash(job[phase]),
            cad=residential_cad.drawing(out, phase, Path(autocad), view, report),
        )
    result = dict(
        schema="bsa.residential-issue/1",
        floor_sha256=file_hash(inventory),
        brief_sha256=file_hash(brief),
        proposal_sha256=file_hash(proposal),
        template_sha256=file_hash(template),
        building_sha256=file_hash(link),
        application=record["application"],
        revit_exit_code=code,
        saved_closed_reopened=True,
        native_identity_preserved=True,
        issues=dict(zip(phases, reports)),
        selected=checked["selected"],
        alternatives=checked["options"],
        unit=checked["unit"],
        loads=checked["loads"],
        no_solid=floor["no_solid"],
        omissions=floor["omitted"],
        native_checks="pass",
        engineering_approval=False,
        pending=[
            "Visual review of each AutoCAD plot",
            "Confirm partition openings and protection",
            "Verify access, transfer paths, ceiling clearances and missing solids",
            "Equipment curves, comfort, acoustics, costs, peak loads and ventilation",
        ],
    )
    if automatic:
        result["case"] = index_issue(out, order, link, reports[-1], revit, runner)
    design.write(out / "issue.json", result)
    from .residential_report import publish

    publish(out, order, result)
    return dict(
        evidence=str(out / "issue.json"),
        report=str(out / "Performance.pdf"),
        model=reports[-1]["model"],
        drawing=reports[-1]["cad"]["dwg"],
        native_checks="pass",
        engineering_approval=False,
        revit_exit_code=code,
    )
