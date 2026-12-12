"""Native read-only inventory in project coordinates. Runs inside a dedicated Revit job."""
from Autodesk.Revit import DB
import json
import os
import traceback


def xyz(p):
    return [round(k * 304.8, 6) for k in (p.X, p.Y, p.Z)]


def primary(e):
    return not e.DesignOption or e.DesignOption.IsPrimary


def bodies(objects):
    for obj in objects:
        if isinstance(obj, DB.GeometryInstance):
            for solid in bodies(obj.GetInstanceGeometry()):
                yield solid
        if isinstance(obj, DB.Solid) and obj.Faces.Size and obj.Volume > 1e-8:
            yield obj


def limits(e):
    opt = DB.Options()
    opt.DetailLevel = DB.ViewDetailLevel.Fine
    solids = e.get_Geometry(opt)
    if not solids:
        return None
    points = []
    for solid in bodies(solids):
        style = e.Document.GetElement(solid.GraphicsStyleId)
        if style and style.GraphicsStyleCategory.Name == "Light Source":
            # The light distribution volume is not a physical obstruction.
            continue
        bb = solid.GetBoundingBox()
        points.extend(xyz(bb.Transform.OfPoint(DB.XYZ(x, y, z))) for x in (bb.Min.X, bb.Max.X)
                      for y in (bb.Min.Y, bb.Max.Y) for z in (bb.Min.Z, bb.Max.Z))
    if points:
        return [[fn(col) for col in zip(*points)] for fn in (min, max)]


def collect(doc, category):
    return DB.FilteredElementCollector(doc).OfCategory(
        getattr(DB.BuiltInCategory, "OST_" + category)).WhereElementIsNotElementType()


def inspect(doc, name):
    levels = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.Level) if l.Name == name]
    level, = levels
    room_rows, omitted, blockers, partitions, no_solid = [], [], [], [], []
    for e in collect(doc, "Rooms"):
        if e.LevelId != level.Id:
            continue
        if not primary(e) or e.Area <= 0:
            omitted.append(dict(id=int(e.Id.Value), number=e.Number, reason="secondary" if not primary(e) else "unplaced"))
            continue
        loops = [[xyz(p) for segment in ring for p in list(segment.GetCurve().Tessellate())[:-1]]
                 for ring in e.GetBoundarySegments(DB.SpatialElementBoundaryOptions())]
        room_rows.append(dict(id=int(e.Id.Value), uid=e.UniqueId, name=e.get_Parameter(
            DB.BuiltInParameter.ROOM_NAME).AsString(), number=e.Number, area_m2=e.Area * .09290304,
            height_mm=e.UnboundedHeight * 304.8, loops_mm=loops))
    for category in ("StructuralFraming", "StructuralColumns", "Columns", "PipeCurves", "DuctCurves",
                     "CableTray", "Conduit", "Sprinklers", "LightingFixtures", "Doors", "Windows",
                     "MechanicalEquipment", "PlumbingFixtures", "Casework", "Walls", "Ceilings"):
        for e in collect(doc, category):
            if not primary(e):
                continue
            box = limits(e)
            if not box:
                no_solid.append([category, int(e.Id.Value)])
                continue
            row = dict(id=int(e.Id.Value), category=category, box=box)
            if category == "Walls":
                row["structural"] = bool(e.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT).AsInteger())
                row["exterior"] = e.WallType.Function == DB.WallFunction.Exterior
                partitions.append(row)
            else:
                blockers.append(row)
    families = []
    tx = DB.Transaction(doc, "Inspect catalogue geometry without saving instances")
    tx.Start()
    try:
        for symbol in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol):
            if symbol.FamilyName != JOB["family"]:
                continue
            if not symbol.IsActive:
                symbol.Activate()
            instance = doc.Create.NewFamilyInstance(DB.XYZ.Zero, symbol, level, DB.Structure.StructuralType.NonStructural)
            doc.Regenerate()
            ports = {}
            for c in instance.MEPModel.ConnectorManager.Connectors:
                if c.Domain != DB.Domain.DomainHvac:
                    continue
                ports[str(c.DuctSystemType)] = dict(offset=xyz(c.Origin), axis=xyz(c.CoordinateSystem.BasisZ),
                                                    size=[round(c.Width * 304.8, 4), round(c.Height * 304.8, 4)])
            def val(unit):
                ps = [p for p in instance.Parameters if p.StorageType == DB.StorageType.Double
                      and p.HasValue and p.Definition.GetDataType() == unit]
                return ps[0] if len(ps) == 1 else None
            flow = instance.LookupParameter("Air Flow") or val(DB.SpecTypeId.AirFlow)
            static = instance.LookupParameter("External Static Pressure") or val(DB.SpecTypeId.HvacPressure)
            families.append(dict(family=symbol.FamilyName, type=DB.Element.Name.GetValue(symbol), ports=ports,
                                 flow_l_s=flow.AsDouble()*28.316846592 if flow else None, bounds=limits(instance),
                                 esp_pa=DB.UnitUtils.ConvertFromInternalUnits(static.AsDouble(), DB.UnitTypeId.Pascals)
                                 if static else None))
    finally:
        tx.RollBack()
    return dict(schema="bsa.air-survey/1", level=name, elevation_mm=level.ProjectElevation*304.8,
                rooms=room_rows, omitted=omitted, obstacles=blockers, walls=partitions,
                no_solid=no_solid, equipment=families, application=doc.Application.VersionBuild)


try:
    document = __revit__.Application.OpenDocumentFile(JOB["model"])
    try:
        if document.IsWorkshared or document.IsFamilyDocument:
            raise ValueError("Use a standalone architectural project")
        result = inspect(document, JOB["level"])
    finally:
        document.Close(False)
except Exception:
    result = dict(error=traceback.format_exc())
with open(JOB["output"] + ".tmp", "w", encoding="utf-8") as stream:
    json.dump(result, stream, allow_nan=False)
os.replace(JOB["output"] + ".tmp", JOB["output"])
