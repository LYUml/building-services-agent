"""Appended to the normal Revit floor graph for the isolated public training model."""
import time


def correct_clearance(doc, plan, actions):
    elements = native_elements(doc)
    branches = {r["tag"]:r for r in plan["branches"]}
    tx = DB.Transaction(doc, "Coordinate installed branch clearance")
    tx.Start()
    try:
        for action in actions:
            mark = action["mark"]
            branch = branches[mark]
            required = set([mark,mark+"-M",mark+"-EC"])
            for i in range(1,len(branch["terminals"])+1):
                required.update([mark+"-B"+str(i),mark+"-T"+str(i)])
            members = [e for e in elements if e["mark"] in required]
            if (len(members) != len(required) or {e["mark"] for e in members} != required or
                    not any(e["id"] == action["element"] and e["mark"] == mark for e in members)):
                raise ValueError("The issued branch identities changed before clearance correction")
            ids = List[DB.ElementId]()
            for row in members:
                ids.Add(DB.ElementId(row["id"]))
            DB.ElementTransformUtils.MoveElements(doc,ids,DB.XYZ(0,0,action["raise_mm"]/304.8))
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Could not commit the coordinated branch elevation")
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()


def await_actions(root):
    filename = os.path.join(root,"corrections.json")
    deadline = time.monotonic()+180
    while not os.path.isfile(filename):
        if time.monotonic() >= deadline or os.path.exists(os.path.join(root,"planning-error.txt")):
            raise ValueError("The design review did not authorize this issue")
        time.sleep(.25)
    with open(filename,encoding="utf-8") as stream:
        return json.load(stream)


def sample():
    host = active_copy()
    app = __revit__.Application if JOB.get("batch") else host.Application
    root = os.path.dirname(JOB["output"])
    if os.path.exists(JOB["output"]) or os.path.exists(os.path.join(root, "inventory.json")):
        raise ValueError("This sample has already started. Preserve its results and select a fresh run.")
    with open(JOB["model"], "rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != JOB["original_sha256"]:
            raise ValueError("Working model differs from the public training model")
    doc = app.OpenDocumentFile(JOB["model"])
    before = run_floor(doc, "inventory")
    publish_native(os.path.join(root, "inventory.json"), before)
    # Setup plans in its own Python runtime while Revit holds this private document.
    deadline = time.monotonic() + 180
    plan_file = os.path.join(root, "reviewed-plan.json")
    while not os.path.isfile(plan_file):
        if time.monotonic() >= deadline or os.path.exists(os.path.join(root, "planning-error.txt")):
            raise RuntimeError("The installer did not return a source-checked public floor plan")
        time.sleep(0.25)
    with open(plan_file, encoding="utf-8") as stream:
        plan = json.load(stream)
    written = run_floor(doc, "author", plan)
    publish_native(os.path.join(root, "authored.json"), written)
    active_copy()
    doc.Save()
    if doc.IsModified or not doc.Close(False):
        raise RuntimeError("Could not close the saved sample for independent reopening")
    reopened = app.OpenDocumentFile(JOB["model"])
    if JOB.get("operation") == "issue":
        try:
            observed = read_air_design(reopened)
            publish_native(os.path.join(root,"design-before.json"),observed)
            actions = await_actions(root)
            if actions:
                correct_clearance(reopened,plan,actions)
                reopened.Save()
        finally:
            reopened.Close(False)
        reopened = app.OpenDocumentFile(JOB["model"])
        publish_native(os.path.join(root,"design-after.json"),read_air_design(reopened))
    measured = run_floor(reopened, "inspect")
    if reopened.IsModified:
        raise ValueError("Reopened sample has unsaved changes")
    publish_native(os.path.join(root, "reopened.json"), measured)
    verify_plan_view(measured, plan)
    if not reopened.Close(False):
        raise RuntimeError("Could not close the verified, saved document")
    return dict(action="sample", model=JOB["model"], model_sha256=measured["model_sha256"],
                saved_closed_reopened=True, application=measured["application"])


if "JOB" in globals() and JOB["action"] == "sample":
    try:
        import clr
        clr.AddReference("RevitAPI")
        from Autodesk.Revit import DB
        if not JOB.get("batch"):
            clr.AddReference("RevitServices")
            from RevitServices.Persistence import DocumentManager
        from System.Collections.Generic import List
        report = sample()
    except Exception:
        report = dict(error=traceback.format_exc(), action="sample")
    publish_native(JOB["output"], report)
    OUT = report.get("error", JOB["output"])
