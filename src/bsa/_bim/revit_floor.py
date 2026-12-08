"""Prepare a manually executed native Dynamo graph for a host-selected Revit copy."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from . import workspace


def graph(model, link, out, *, action="inventory", plan=None):
    model, link, out = (Path(p).resolve() for p in (model, link, out))
    if model == link or any(p.suffix.lower() != ".rvt" or not p.is_file() for p in (model, link)):
        raise ValueError("Select an existing host RVT and a distinct architectural link")
    if not workspace.intake_output(model) or not workspace.allowed(link) or not workspace.intake_output(out):
        raise ValueError("Use a working model and output within the selected project")
    if action not in ("inventory", "author", "inspect"):
        raise ValueError("Unknown floor operation")
    if (action == "author") != (plan is not None):
        raise ValueError("Authoring requires a reviewed project floor plan")
    with link.open("rb") as stream:
        link_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    plan_data = None
    if plan is not None:
        if not workspace.allowed(plan):
            raise ValueError("Select a project plan")
        plan_data = json.loads(Path(plan).read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=False)
    job = dict(action=action, model=str(model), link=str(link), link_sha256=link_digest,
               output=str(out / "native.json"), plan=plan_data)
    source = native_source()
    output = write_graph(job, source, out / (action + ".dyn"))
    return {"graph": str(output), "native_report": job["output"], "action": action}


def native_source():
    return "\n".join(Path(__file__).with_name(name).read_text(encoding="utf-8")
                     for name in ("floor_issue_view.py", "revit_floor_node.py"))


def write_graph(job, source, output, *, automatic=False):
    title = "Floor network " + job["action"]
    script = "JOB = " + repr(job) + "\n" + source
    node_id = uuid4().hex
    port = dict(Name="IN[0]", Description="Host-selected project", UsingDefaultValue=False,
                Level=2, UseLevels=False, KeepListStructure=False)
    node = dict(ConcreteType="PythonNodeModels.PythonNode, PythonNodeModels", Code=script,
                Engine="PythonNet3", VariableInputPorts=True, Id=node_id, NodeType="PythonScriptNode",
                Inputs=[dict(port, Id=uuid4().hex)], Outputs=[dict(port, Id=uuid4().hex, Name="OUT")],
                Replication="Disabled")
    content = dict(Uuid=str(uuid4()), IsCustomNode=False, Name=title, Description=title,
                   ElementResolver={"ResolutionMap": {}}, Inputs=[], Outputs=[], Nodes=[node],
                   Connectors=[], Dependencies=[], NodeLibraryDependencies=[], Bindings=[],
                   ExtensionWorkspaceData=[], View=dict(Dynamo=dict(Version="4.2.1.5887", RunType="Automatic" if automatic else "Manual",
                   ScaleFactor=1, RunPeriod="100", HasRunWithoutCrash=False), NodeViews=[
                   dict(Id=node_id, Name=title, IsSetAsInput=False, IsSetAsOutput=True,
                        Excluded=False, ShowGeometry=False, X=0, Y=0)], Annotations=[], X=0, Y=0, Zoom=1))
    output.write_text(json.dumps(content, indent=2), encoding="utf-8")
    return output
