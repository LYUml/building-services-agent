"""Common model lifecycle and observation only. The submission owns the design and sheets."""
def operate():
    if __revit__.ActiveUIDocument:
        raise ValueError("An empty private Revit session is required")
    app = __revit__.Application
    out, order = JOB["out"],JOB["order"]
    original = JOB["original_sheets"]
    if JOB["read_only"] and original is None:
        initial = app.OpenDocumentFile(JOB["original_model"])
        try:
            original = [e.Id.Value for e in DB.FilteredElementCollector(initial).OfClass(DB.ViewSheet)]
        finally:
            initial.Close(False)
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        if not same(doc.PathName,JOB["model"]) or doc.IsLinked or doc.IsWorkshared:
            raise ValueError("Expected the private standalone model")
        if original is None:
            original = [e.Id.Value for e in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)]
        publish(os.path.join(out,"original-sheets.json"),original)
        if not JOB["read_only"]:
            author_submission(doc,order,JOB["phase"],JOB["work"])
            if doc.IsModifiable or not same(doc.PathName,JOB["model"]):
                raise ValueError("Submission changed the private document context")
            doc.Save()
    finally:
        if doc.IsValidObject and not doc.IsModifiable:doc.Close(False)
    doc = app.OpenDocumentFile(JOB["model"])
    try:
        import hashlib
        links=[e.GetLinkDocument() for e in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
               if e.GetLinkDocument() and os.path.basename(e.GetLinkDocument().PathName).lower()==order["link"].lower()]
        if len(links)!=1:raise ValueError("Could not resolve the specified original architecture")
        resolved=links[0].PathName
        with open(resolved,"rb") as stream:
            if hashlib.sha256(stream.read()).hexdigest()!=order["files"][order["link"]]:
                raise ValueError("Reopened architecture differs from the original reference bytes")
        data = read_storey(doc,order["level"],resolved,floor_members(doc,order["level_id"]),order["level_id"])
        sheets = inspect_documents(doc,set(original))
        for sheet in sheets:
            for plan in sheet["plans"]:
                view_id = DB.ElementId(plan["id"])
                tags = DB.FilteredElementCollector(doc,view_id).OfCategory(DB.BuiltInCategory.OST_RoomTags).WhereElementIsNotElementType()
                for tag in tags:
                    if tag.OwnerViewId != view_id:continue
                    text = getattr(tag,"TagText","") or ""
                    ref = tag.TaggedRoomId
                    link = doc.GetElement(ref.LinkInstanceId)
                    room = link.GetLinkDocument().GetElement(ref.LinkedElementId) if link and link.GetLinkDocument() else None
                    plan["notes"].append(dict(text=text,xy_mm=point_mm(tag.TagHeadPosition),leaders_mm=[],
                                              tagged_room_uid=room.UniqueId if room else None))
        publish(os.path.join(out,"floor.json"),data)
        publish(os.path.join(out,"sheets.json"),sheets)
        export_sheets(doc,sheets,os.path.join(out,"plots"))
        if doc.IsModified:
            raise ValueError("The independent readback altered the saved model")
    finally:
        doc.Close(False)
    return dict(application=app.VersionBuild,saved_closed_reopened=True,sheets=len(sheets),
                loaded_sibling_reference=same(resolved,JOB["link"]),link_sha256=order["files"][order["link"]])


try:
    outcome = operate()
except Exception:
    outcome = dict(error=traceback.format_exc())
publish(os.path.join(JOB["out"],"receipt.json"),outcome)
