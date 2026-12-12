"""Fixed read-only operation composed with native_storey_reader for pyRevitRunner."""
import json
import os
import traceback
from Autodesk.Revit import DB


def collect_rooms(architecture, transform):
    rooms = []
    settings = DB.AreaVolumeSettings.GetAreaVolumeSettings(architecture)
    options = DB.SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = settings.GetSpatialElementBoundaryLocation(DB.SpatialElementType.Room)
    for level in DB.FilteredElementCollector(architecture).OfClass(DB.Level):
        rows = spaces_on(architecture, transform, DB.BuiltInCategory.OST_Rooms, level.Name, options)
        for row in rows:
            room = architecture.GetElement(row["uid"])
            if room.DesignOption and not room.DesignOption.IsPrimary:
                continue
            row["phase"] = room.CreatedPhaseId.Value
            row["boundary_basis"] = str(options.SpatialElementBoundaryLocation)
            rooms.append(row)
    return rooms


def collect_hvac(doc):
    elements = []
    for category in ("OST_DuctTerminal", "OST_DuctCurves", "OST_FlexDuctCurves",
                     "OST_DuctFitting", "OST_DuctAccessory", "OST_MechanicalEquipment"):
        items = DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory, category))
        for element in items.WhereElementIsNotElementType():
            if element.DesignOption and not element.DesignOption.IsPrimary:
                continue
            location = element.Location
            level = level_for(doc, element)
            symbol = doc.GetElement(element.GetTypeId())
            flow = element.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
            curve = location.Curve if isinstance(location, DB.LocationCurve) else None
            elements.append(dict(id=element.Id.Value, uid=element.UniqueId, category=category,
                level=level.Name if level else None, family=getattr(symbol, "FamilyName", None),
                type=parameter_text(symbol, DB.BuiltInParameter.SYMBOL_NAME_PARAM) if symbol else None,
                mark=parameter_text(element, DB.BuiltInParameter.ALL_MODEL_MARK),
                flow_l_s=round(flow.AsDouble()*28.316846592, 6) if flow and flow.HasValue else None,
                point_mm=point_mm(location.Point) if isinstance(location, DB.LocationPoint) else None,
                length_mm=round(curve.Length*304.8, 3) if curve else None, ports=end_ports(element)))
    return sorted(elements, key=lambda row: row["id"])


def read_case():
    if __revit__.ActiveUIDocument is not None:
        raise ValueError("Expected an empty dedicated session")
    app = __revit__.Application
    path = JOB["model"]
    options = DB.OpenOptions()
    if DB.BasicFileInfo.Extract(path).IsWorkshared:
        options.DetachFromCentralOption = DB.DetachFromCentralOption.DetachAndPreserveWorksets
    doc = app.OpenDocumentFile(DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(path), options)
    try:
        if doc.IsFamilyDocument or doc.IsLinked:
            raise ValueError("Expected a local project document")
        arch = doc
        transform = DB.Transform.Identity
        if JOB.get("link"):
            links = [link for link in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
                     if link.GetLinkDocument() and os.path.basename(link.GetLinkDocument().PathName).lower()
                     == os.path.basename(JOB["link"]).lower()]
            if len(links) != 1:
                raise ValueError("Expected one loaded architectural link. Loaded links: " +
                    str([l.GetLinkDocument().Title for l in DB.FilteredElementCollector(doc)
                         .OfClass(DB.RevitLinkInstance) if l.GetLinkDocument()]))
            arch = links[0].GetLinkDocument()
            transform = links[0].GetTotalTransform()
        sheets = []
        for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
            if sheet.IsPlaceholder:
                continue
            views = [doc.GetElement(i) for i in sheet.GetAllPlacedViews()]
            sheets.append(dict(uid=sheet.UniqueId, number=sheet.SheetNumber, name=sheet.Name,
                views=[dict(uid=v.UniqueId, name=v.Name, kind=str(v.ViewType), scale=v.Scale) for v in views]))
        return dict(application=app.VersionBuild, architecture_path=arch.PathName if arch != doc else None,
                    project_uid=doc.ProjectInformation.UniqueId, architecture_uid=arch.ProjectInformation.UniqueId,
                    rooms=collect_rooms(arch, transform), elements=collect_hvac(doc), sheets=sheets)
    finally:
        if not doc.Close(False):
            raise ValueError("The private model copy did not close")


try:
    result = read_case()
except Exception:
    result = dict(error=traceback.format_exc())
with open(JOB["receipt"]+".tmp", "w", encoding="utf-8") as stream:
    json.dump(result, stream, ensure_ascii=False, allow_nan=False, default=lambda v: int(str(v)))
os.replace(JOB["receipt"]+".tmp", JOB["receipt"])
