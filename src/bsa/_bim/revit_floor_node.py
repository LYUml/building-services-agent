"""Embedded by the BSA floor command in Autodesk Dynamo's native Revit API context."""
import hashlib
import json
import math
import os
import traceback


def same_path(left, right):
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def active_copy():
    if JOB.get("batch"):
        if __revit__.ActiveUIDocument is not None:
            raise ValueError("The private API job requires an empty user interface document")
        return None
    ui = DocumentManager.Instance.CurrentUIApplication.ActiveUIDocument
    if ui is None or not same_path(ui.Document.PathName, JOB.get("anchor", JOB["model"])):
        raise ValueError("The selected standalone RVT must be the active Revit document")
    return ui.Document


def xyz(point):
    return [round(n * 304.8, 6) for n in (point.X, point.Y, point.Z)]


def connectors(element):
    owner = element.MEPModel if isinstance(element, DB.FamilyInstance) else element
    manager = owner.ConnectorManager if owner else None
    return list(manager.Connectors) if manager else []


def hvac(element):
    return [p for p in connectors(element) if p.Domain == DB.Domain.DomainHvac
            and p.ConnectorType not in (DB.ConnectorType.Logical, DB.ConnectorType.Reference)]


def port_row(c):
    peers = sorted([p.Owner.Id.Value, p.Id] for p in c.AllRefs
                   if p.Owner.Id != c.Owner.Id and p.Domain == c.Domain and
                   p.ConnectorType not in (DB.ConnectorType.Logical, DB.ConnectorType.Reference)
                   and c.IsConnectedTo(p))
    shape = str(c.Shape)
    size = [c.Radius * 2] if shape == "Round" else [c.Width, c.Height]
    axis = c.CoordinateSystem.BasisZ
    return dict(id=c.Id, xyz_mm=xyz(c.Origin), axis=[axis.X,axis.Y,axis.Z], peers=peers,
                shape=shape, size_mm=[round(n * 304.8, 4) for n in size], direction=str(c.Direction),
                flow_l_s=round(c.Flow * 28.316846592, 4))


def native_elements(doc):
    cats = (DB.BuiltInCategory.OST_DuctTerminal, DB.BuiltInCategory.OST_MechanicalEquipment,
            DB.BuiltInCategory.OST_DuctCurves, DB.BuiltInCategory.OST_FlexDuctCurves,
            DB.BuiltInCategory.OST_DuctFitting, DB.BuiltInCategory.OST_DuctAccessory)
    rows = []
    for cat in cats:
        for e in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
            mark = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
            param = e.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
            row = dict(id=e.Id.Value, uid=e.UniqueId, category=str(cat), type_id=e.GetTypeId().Value,
                       mark=mark.AsString() if mark else None, ports=[port_row(c) for c in sorted(hvac(e),key=lambda p:p.Id)],
                       flow_l_s=round(param.AsDouble()*28.316846592, 4) if param else None)
            bounds = e.get_BoundingBox(None)
            if bounds:
                row["bounds_mm"] = [xyz(bounds.Min),xyz(bounds.Max)]
            if isinstance(e.Location, DB.LocationPoint):
                row["xyz_mm"] = xyz(e.Location.Point)
            if isinstance(e.Location, DB.LocationCurve):
                row["path_mm"] = [xyz(p) for p in e.Location.Curve.Tessellate()]
            if isinstance(e, DB.Mechanical.FlexDuct):
                row["path_mm"] = [xyz(p) for p in e.Points]
            if isinstance(e, DB.FamilyInstance):
                row["family"] = e.Symbol.FamilyName
                ref = e.HostFace
                if ref is not None:
                    row["host_face"] = [ref.ElementId.Value, ref.LinkedElementId.Value]
                row["flow_parameters"] = [dict(name=p.Definition.Name, id=p.Id.Value,
                    writable=not p.IsReadOnly, value=p.AsDouble()) for p in e.Parameters
                    if p.StorageType == DB.StorageType.Double and "flow" in p.Definition.Name.lower()]
            rows.append(row)
    return sorted(rows, key=lambda row:row["id"])


def architecture(link):
    doc = link.GetLinkDocument()
    tr = link.GetTotalTransform()
    rooms = []
    for room in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        boundaries = room.GetBoundarySegments(DB.SpatialElementBoundaryOptions())
        if not boundaries:
            continue
        loops = []
        for ring in boundaries:
            points = []
            for segment in ring:
                points.extend(xyz(tr.OfPoint(p)) for p in list(segment.GetCurve().Tessellate())[:-1])
            loops.append(points)
        rooms.append(dict(id=room.Id.Value, uid=room.UniqueId, name=room.get_Parameter(
            DB.BuiltInParameter.ROOM_NAME).AsString(), number=room.Number, area_m2=room.Area*.09290304,
            height_mm=room.UnboundedHeight*304.8, loops_mm=loops))
    ceilings = []
    for e in DB.FilteredElementCollector(doc).OfClass(DB.Ceiling):
        for ref in DB.HostObjectUtils.GetBottomFaces(e):
            face = e.GetGeometryObjectFromReference(ref)
            loops = [[xyz(tr.OfPoint(p)) for edge in loop for p in list(edge.Tessellate())[:-1]]
                     for loop in face.EdgeLoops]
            ceilings.append(dict(id=e.Id.Value, uid=e.UniqueId, loops_mm=loops))
    openings = []
    for category in (DB.BuiltInCategory.OST_Doors,DB.BuiltInCategory.OST_Windows):
        for e in DB.FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType():
            w = e.Symbol.get_Parameter(DB.BuiltInParameter.FAMILY_WIDTH_PARAM)
            if not w or not isinstance(e.Location,DB.LocationPoint):
                continue
            axis = tr.OfVector(e.HandOrientation)
            openings.append(dict(category=str(category),uid=e.UniqueId,xyz_mm=xyz(tr.OfPoint(e.Location.Point)),
                            width_mm=w.AsDouble()*304.8,axis=[axis.X,axis.Y,axis.Z]))
    return dict(link_id=link.Id.Value, link_uid=link.UniqueId, rooms=rooms, ceilings=ceilings,openings=openings)


def nearest(element, point):
    return min(hvac(element), key=lambda c:c.Origin.DistanceTo(point))


def one_port(element, predicate):
    hits = [c for c in hvac(element) if predicate(c)]
    if len(hits) != 1:
        raise ValueError("Expected one matching connector on element " + str(element.Id))
    return hits[0]


def turn_to(doc, element, connector, direction):
    before = connector.CoordinateSystem.BasisZ
    angle = math.atan2(direction.Y, direction.X) - math.atan2(before.Y, before.X)
    if abs(angle) > 1e-8:
        origin = element.Location.Point
        axis = DB.Line.CreateBound(origin, origin.Add(DB.XYZ.BasisZ))
        DB.ElementTransformUtils.RotateElement(doc, element.Id, axis, angle)
        doc.Regenerate()


def set_mark(element, value):
    p = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    if not p or p.IsReadOnly or not p.Set(value):
        raise ValueError("Cannot set native mark " + value)
    return element


def on_ceiling(doc, link, row, symbol, xy):
    ceiling = link.GetLinkDocument().GetElement(DB.ElementId(row["ceiling_id"]))
    tr = link.GetTotalTransform()
    point = DB.XYZ(xy[0]/304.8, xy[1]/304.8, row["ceiling_z_mm"]/304.8)
    for ref in DB.HostObjectUtils.GetBottomFaces(ceiling):
        face = ceiling.GetGeometryObjectFromReference(ref)
        projected = face.Project(tr.Inverse.OfPoint(point))
        if projected and face.IsInside(projected.UVPoint) and projected.Distance < 0.002:
            p = tr.OfPoint(projected.XYZPoint)
            return doc.Create.NewFamilyInstance(ref.CreateLinkReference(link), p, DB.XYZ.BasisX, symbol)
    raise ValueError("Diffuser point lies outside the selected linked ceiling bottom face")


def author_branch(doc, link, row, types, level, system_id):
    prefix = row["tag"]
    location = DB.XYZ(*(n/304.8 for n in row["vav_mm"]))
    room = link.GetLinkDocument().GetElement(row["room_uid"])
    inverse = link.GetTotalTransform().Inverse
    if not room or not room.IsPointInRoom(inverse.OfPoint(location)):
        raise ValueError("VAV point is outside its source room")
    if len(row["terminals"])!=2 or any(not math.isfinite(t["flow_l_s"]) or t["flow_l_s"]<=0 for t in row["terminals"]):
        raise ValueError("Two positive, finite diffuser duties are required")
    level_family = DB.Structure.StructuralType.NonStructural
    vav = set_mark(doc.Create.NewFamilyInstance(location, types["vav"], level, level_family), prefix)
    doc.Regenerate()
    discharge = lambda c: c.Direction == DB.FlowDirectionType.Out
    turn_to(doc, vav, one_port(vav,discharge), DB.XYZ.BasisX)
    outlet = one_port(vav, discharge)
    root = outlet.Origin
    end = DB.XYZ(row["main_end_x_mm"]/304.8, root.Y, root.Z)
    if not room.IsPointInRoom(inverse.OfPoint(end)) or not room.IsPointInRoom(inverse.OfPoint(root)):
        raise ValueError("Trunk endpoints are outside the assigned room")
    main = set_mark(DB.Mechanical.Duct.Create(doc, types["rect"].Id, level.Id, outlet, end), prefix+"-M")
    doc.Regenerate()
    cap = set_mark(doc.Create.NewFamilyInstance(end, types["cap"], level, level_family),prefix+"-EC")
    doc.Regenerate()
    turn_to(doc, cap, hvac(cap)[0], DB.XYZ.BasisX.Negate())
    cp = hvac(cap)[0]
    main_port = nearest(main, end)
    cp.Width, cp.Height = main_port.Width, main_port.Height
    doc.Regenerate()
    cp = hvac(cap)[0]
    offset = end.Subtract(cp.Origin)
    if offset.GetLength() > 1e-9:
        DB.ElementTransformUtils.MoveElement(doc, cap.Id, offset)
        doc.Regenerate()
    hvac(cap)[0].ConnectTo(nearest(main, end))
    for index, terminal in enumerate(row["terminals"], 1):
        name = terminal["tag"]
        term = set_mark(on_ceiling(doc,link,row,types["terminal"],terminal["xy_mm"]),name)
        flow = term.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
        if not flow or flow.IsReadOnly or not flow.Set(terminal["flow_l_s"]/28.316846592):
            raise ValueError("Cannot set instance flow on " + name)
        doc.Regenerate()
        neck = hvac(term)[0]
        if not room.IsPointInRoom(inverse.OfPoint(neck.Origin)):
            raise ValueError("Diffuser neck is outside the assigned native room")
        x = neck.Origin.X
        if not root.X < x < end.X or abs(neck.Origin.Y-root.Y)<=400/304.8:
            raise ValueError("The proposed terminal cannot connect to this trunk with the reviewed 400 mm flex approach")
        sign = 1 if neck.Origin.Y > root.Y else -1
        start = DB.XYZ(x, root.Y, root.Z)
        finish = DB.XYZ(x, neck.Origin.Y-sign*400/304.8, root.Z)
        branch = set_mark(DB.Mechanical.Duct.Create(doc, system_id, types["round"].Id, level.Id,
                          start,finish),prefix+"-B"+str(index))
        branch.get_Parameter(DB.BuiltInParameter.RBS_CURVE_DIAMETER_PARAM).Set(neck.Radius*2)
        doc.Regenerate()
        set_mark(doc.Create.NewTakeoffFitting(nearest(branch,start),main),prefix+"-T"+str(index))
        doc.Regenerate()
        tail, neck = nearest(branch,finish), hvac(term)[0]
        start_axis, end_axis = tail.CoordinateSystem.BasisZ, neck.CoordinateSystem.BasisZ
        points = List[DB.XYZ]()
        for p in (tail.Origin,tail.Origin.Add(start_axis.Multiply(120/304.8)),
                  neck.Origin.Add(end_axis.Multiply(150/304.8)),neck.Origin):
            points.Add(p)
        flex = DB.Mechanical.FlexDuct.Create(doc,system_id,types["flex"].Id,level.Id,
                    start_axis,end_axis.Negate(),points)
        set_mark(flex,prefix+"-F"+str(index))
        flex.get_Parameter(DB.BuiltInParameter.RBS_CURVE_DIAMETER_PARAM).Set(neck.Radius*2)
        doc.Regenerate()
        nearest(flex,tail.Origin).ConnectTo(tail)
        nearest(flex,neck.Origin).ConnectTo(neck)
        doc.Regenerate()
        if not hvac(term)[0].IsConnected or not all(c.IsConnected for c in hvac(flex)):
            raise ValueError("Incomplete flex connections at " + name)
    return vav.Id.Value


def author(doc, link, plan):
    if plan["link_sha256"] != JOB["link_sha256"] or plan["schema"] != "bsa.floor-branches/1":
        raise ValueError("Plan and architectural link differ")
    rows = plan["branches"]
    current = native_elements(doc)
    prefixes = {r["tag"] for r in rows}
    if any(r["mark"] and any(r["mark"]==p or r["mark"].startswith(p+"-") for p in prefixes) for r in current):
        raise ValueError("An issued branch already exists. Inspect it before preparing a revision.")
    with open(doc.PathName, "rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != plan["model_sha256"]:
            raise ValueError("Working RVT changed since planning")
    types = {key:doc.GetElement(DB.ElementId(v)) for key,v in plan["type_ids"].items()}
    level = doc.GetElement(DB.ElementId(plan["level_id"]))
    sample = doc.GetElement(DB.ElementId(plan["system_duct_id"]))
    system_id = sample.get_Parameter(DB.BuiltInParameter.RBS_DUCT_SYSTEM_TYPE_PARAM).AsElementId()
    active = active_copy()
    if not same_path(doc.PathName, JOB["model"]) or (doc != active and JOB["action"] != "sample"):
        raise ValueError("Incorrect target for this native transaction")
    group = DB.TransactionGroup(doc, "Issue supply-air branches and plan")
    group.Start()
    tx = DB.Transaction(doc, "Build reviewed supply-air branches")
    try:
        tx.Start()
        for instance_type in types.values():
            if isinstance(instance_type,DB.FamilySymbol) and not instance_type.IsActive:
                instance_type.Activate()
        doc.Regenerate()
        ids = [author_branch(doc,link,r,types,level,system_id) for r in rows]
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Revit did not commit the supply-air branches")
        # Revit calculates airflow on transaction commit. Read the committed connectors
        # before writing measured values into view annotations.
        measured = dict(architecture=architecture(link), elements=native_elements(doc))
        by_mark = {e["mark"]: e for e in measured["elements"] if e["mark"]}
        for row in rows:
            duties = {t["tag"]: t["flow_l_s"] for t in row["terminals"]}
            duties[row["tag"]+"-M"] = sum(duties.values())
            if any(abs(by_mark[mark]["flow_l_s"]-flow)>0.01 for mark,flow in duties.items()):
                raise ValueError("Committed Revit airflow differs from the branch plan")
        tx = DB.Transaction(doc, "Annotate the measured supply-air plan")
        tx.Start()
        create_plan_view(doc, plan, measured["architecture"], measured["elements"])
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Revit did not save the plan annotations")
        measured["delivery_view"] = inspect_plan_view(doc)
        verify_plan_view(measured, plan)
        if group.Assimilate() != DB.TransactionStatus.Committed:
            raise ValueError("Revit did not commit the complete model and view")
        return ids
    except Exception:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        if group.GetStatus() == DB.TransactionStatus.Started:
            group.RollBack()
        raise


def run_floor(doc=None, action=None, plan=None):
    active = active_copy()
    if doc is None:
        doc = active
    action = action or JOB["action"]
    if (not same_path(doc.PathName, JOB["model"]) or doc.IsFamilyDocument or doc.IsWorkshared
            or doc.IsLinked or (doc != active and JOB["action"] != "sample")):
        raise ValueError("Expected the selected standalone working model")
    links = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
             if l.GetLinkDocument() and same_path(l.GetLinkDocument().PathName, JOB["link"])]
    if len(links) != 1:
        raise ValueError("Expected exactly one loaded instance of the selected architectural link")
    with open(JOB["link"], "rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != JOB["link_sha256"]:
            raise ValueError("Architectural source changed after graph preparation")
    result = dict(schema="bsa.native-floor/1", action=action, document=doc.PathName,
                  link_sha256=JOB["link_sha256"], application=doc.Application.VersionBuild,
                  model_modified=doc.IsModified,architecture=architecture(links[0]))
    with open(doc.PathName, "rb") as stream:
        result["model_sha256"] = hashlib.sha256(stream.read()).hexdigest()
    if action == "author":
        result["created"] = author(doc, links[0], plan if plan is not None else JOB["plan"])
    result["elements"] = native_elements(doc)
    if action in ("author", "inspect"):
        result["delivery_view"] = inspect_plan_view(doc)
    return result


def publish_native(path, report):
    with open(path + ".tmp", "w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False, default=lambda value:int(str(value)))
    os.replace(path + ".tmp", path)


if "JOB" in globals() and JOB["action"] != "sample":
    try:
        import clr
        clr.AddReference("RevitServices")
        clr.AddReference("RevitAPI")
        from Autodesk.Revit import DB
        from RevitServices.Persistence import DocumentManager
        from System.Collections.Generic import List
        report = run_floor()
    except Exception:
        report = dict(error=traceback.format_exc(), action=JOB["action"])
    publish_native(JOB["output"], report)
    OUT = report.get("error", JOB["output"])
