"""Common native operator. Runs in a dedicated, preselected copy of the public office."""
def examine_office():
    active_copy()
    app=__revit__.Application
    doc=app.OpenDocumentFile(JOB["model"])
    originals={v.Id.Value for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)}
    before=run_floor(doc,"inventory")
    root=os.path.dirname(JOB["output"])
    publish(os.path.join(root,"inventory.json"),before)
    link=next(l for l in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
              if l.GetLinkDocument() and same(l.GetLinkDocument().PathName,JOB["link"]))
    author_submission(doc,link,read_json(os.path.join(JOB["benchmark_root"],"floor.json")),JOB["benchmark_root"])
    if doc.IsModifiable or __revit__.ActiveUIDocument or not same(doc.PathName,JOB["model"]):
        raise ValueError("The submitted transaction did not return control of the working model")
    doc.Save()
    if doc.IsModified or not doc.Close(False):raise ValueError("The submitted model did not save and close")
    reopened=app.OpenDocumentFile(JOB["model"])
    result=run_floor(reopened,"inventory")
    result["action"]="inspect"
    sheets=inspect_documents(reopened,originals)
    publish(os.path.join(root,"reopened.json"),result)
    publish(os.path.join(root,"sheets.json"),sheets)
    palette=read_json(os.path.join(JOB["benchmark_root"],"family-map.json"))
    members={e["id"]:e["uid"] for e in result["elements"]}
    publish(os.path.join(root,"geometry.json"),read_storey(reopened,"Sales floor",JOB["link"],members,palette["level_id"]))
    export_sheets(reopened,sheets,JOB["plots"])
    if reopened.IsModified or not reopened.Close(False):raise ValueError("The submitted model did not reopen cleanly")
    return dict(application=app.VersionBuild,saved_closed_reopened=True,sheets=len(sheets))


try:
    receipt=examine_office()
except Exception:
    receipt=dict(error=traceback.format_exc())
    publish(JOB["output"],receipt)
    if __revit__.ActiveUIDocument is None:
        for own in list(__revit__.Application.Documents):
            if own.IsValidObject and not own.IsLinked and not own.IsModified and not own.IsModifiable and same(own.PathName,JOB["model"]):
                own.Close(False)
else:
    publish(JOB["output"],receipt)
