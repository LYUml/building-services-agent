"""Read floor populations and native HVAC duties before selecting a benchmark datum."""
import collections
import json
import os
import traceback
import clr

clr.AddReference("RevitAPI")
clr.AddReference("RevitServices")
from Autodesk.Revit import DB
from RevitServices.Persistence import DocumentManager


def level_name(doc, element):
    level = doc.GetElement(element.LevelId)
    if level is None:
        level = getattr(element, "ReferenceLevel", None)
    if level is None:
        for name in ("FAMILY_LEVEL_PARAM", "INSTANCE_REFERENCE_LEVEL_PARAM", "RBS_START_LEVEL_PARAM"):
            param = element.get_Parameter(getattr(DB.BuiltInParameter, name))
            if param and param.StorageType == DB.StorageType.ElementId:
                level = doc.GetElement(param.AsElementId())
                if level:
                    break
    return level.Name if level else "(unassigned)"


def scan(doc):
    result = {}
    categories = ("OST_Rooms", "OST_MEPSpaces", "OST_DuctTerminal", "OST_MechanicalEquipment",
                  "OST_DuctCurves", "OST_FlexDuctCurves", "OST_DuctFitting", "OST_DuctAccessory")
    for name in categories:
        counts = collections.defaultdict(lambda: [0, 0, 0])
        members = DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory, name))
        for element in members.WhereElementIsNotElementType():
            row = counts[level_name(doc, element)]
            row[0] += 1
            if name in ("OST_Rooms", "OST_MEPSpaces"):
                row[1] += int(element.Area > 0)
            else:
                flow = element.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
                row[1] += int(bool(flow and flow.HasValue))
                row[2] += int(bool(flow and flow.HasValue and flow.AsDouble() > 0))
        result[name] = dict(sorted(counts.items()))
    result["links"] = [[instance.Name, instance.GetLinkDocument().PathName if instance.GetLinkDocument() else None]
                       for instance in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)]
    return result


ui = DocumentManager.Instance.CurrentUIApplication
active = ui.ActiveUIDocument.Document
report = {}
try:
    if os.path.normcase(active.PathName) != os.path.normcase(JOB["anchor"]):
        raise ValueError("Incorrect active survey copy")
    for path in JOB["samples"]:
        if os.path.commonpath((JOB["input"], path)) != JOB["input"]:
            raise ValueError("Sample must be a dedicated local copy")
        options = DB.OpenOptions()
        if DB.BasicFileInfo.Extract(path).IsWorkshared:
            options.DetachFromCentralOption = DB.DetachFromCentralOption.DetachAndPreserveWorksets
        model_path = DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(path)
        doc = ui.Application.OpenDocumentFile(model_path, options)
        try:
            report[os.path.basename(path)] = scan(doc)
        finally:
            doc.Close(False)
        with open(JOB["output"], "w", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
except Exception:
    report["error"] = traceback.format_exc()
    with open(JOB["output"], "w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
OUT = list(report)
