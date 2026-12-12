"""Measured labels and editable Revit plan for the native two-room floor issue."""

VIEW_PREFIX = "HV-01 - "


def labels(architecture, elements, branches):
    rooms = {r["number"]: r for r in architecture["rooms"]}
    by_mark = {e["mark"]: e for e in elements if e["mark"]}
    notes, corners = [], []
    for row in branches:
        room = rooms[row["room_number"]]
        loop = room["loops_mm"][0]
        corners.extend(loop)
        west, north = min(p[0] for p in loop), max(p[1] for p in loop)
        vav = by_mark[row["tag"]]
        x, y = vav["xyz_mm"][:2]
        main = by_mark[row["tag"] + "-M"]
        width, height = main["ports"][0]["size_mm"]
        notes.extend([
            (room["name"].upper() + " " + room["number"], west+180, north-220),
            (vav["mark"], west+180, y+720),
            ('{:g} x {:g} mm   {:g} L/s'.format(width,height,main["flow_l_s"]), x+1900, y+420),
        ])
        for terminal in row["terminals"]:
            device = by_mark[terminal["tag"]]
            tx, ty = device["xyz_mm"][:2]
            diameter = device["ports"][0]["size_mm"][0]
            label = '{}\rD{:g} mm\r{:g} L/s'.format(device["mark"],diameter,device["flow_l_s"])
            width = 110*max(map(len,label.splitlines()))
            x = tx+385 if tx+385+width+95 <= max(p[0] for p in loop) else tx-385-width
            notes.append((label, x, ty+210))
    return notes, corners


def create_plan_view(doc, plan, architecture, elements):
    # DB is Autodesk.Revit.DB in the generated Dynamo graph.
    level = doc.GetElement(DB.ElementId(plan["level_id"]))
    plans = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
             if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan and v.GenLevel and v.GenLevel.Id == level.Id]
    if plans:
        source = min(plans, key=lambda v: (v.Discipline != DB.ViewDiscipline.Mechanical,
                                           v.Name != "1 - Mech", v.Id.Value))
        view = doc.GetElement(source.Duplicate(DB.ViewDuplicateOption.Duplicate))
    else:
        view_type = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                         if v.ViewFamily == DB.ViewFamily.FloorPlan)
        view = DB.ViewPlan.Create(doc, view_type.Id, level.Id)
    level_name = "Level " + level.Name if level.Name.isdecimal() else level.Name
    view.Name = VIEW_PREFIX + level_name + " Supply Air"
    view.ViewTemplateId = DB.ElementId.InvalidElementId
    view.Discipline = DB.ViewDiscipline.Mechanical
    view.Scale = 50
    for category in (DB.BuiltInCategory.OST_MEPSpaceTags, DB.BuiltInCategory.OST_RoomTags):
        cat = DB.Category.GetCategory(doc, category)
        if cat and view.CanCategoryBeHidden(cat.Id):
            view.SetCategoryHidden(cat.Id, True)
    notes, corners = labels(architecture, elements, plan["branches"])
    bounds = view.CropBox
    points = [bounds.Transform.Inverse.OfPoint(DB.XYZ(*[n/304.8 for n in p])) for p in corners]
    margin = 650/304.8
    bounds.Min = DB.XYZ(min(p.X for p in points)-margin,min(p.Y for p in points)-margin,bounds.Min.Z)
    bounds.Max = DB.XYZ(max(p.X for p in points)+margin,max(p.Y for p in points)+margin,bounds.Max.Z)
    view.CropBox = bounds
    view.CropBoxActive = True
    view.CropBoxVisible = False
    default = doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
    style = default.Duplicate("HV-01 plan labels")
    style.get_Parameter(DB.BuiltInParameter.TEXT_SIZE).Set(2.2/304.8)
    for text, x, y in notes:
        DB.TextNote.Create(doc, view.Id, DB.XYZ(x/304.8, y/304.8, view.GenLevel.Elevation), text, style.Id)
    DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId = view.Id


def inspect_plan_view(doc):
    start = DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId
    view = doc.GetElement(start)
    if not isinstance(view,DB.ViewPlan) or not view.Name.startswith(VIEW_PREFIX) or not view.Name.endswith(" Supply Air"):
        return None
    notes = [dict(text=e.Text.strip().replace("\r\n","\n").replace("\r","\n"), xy_mm=xyz(e.Coord)[:2], id=e.Id.Value)
             for e in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.TextNote) if e.OwnerViewId == view.Id]
    return dict(id=view.Id.Value, name=view.Name, scale=view.Scale, notes=notes,
                starting_view=start == view.Id)


def verify_plan_view(native, plan):
    view = native["delivery_view"]
    expected, _ = labels(native["architecture"], native["elements"], plan["branches"])
    if not view or view["scale"] != 50 or not view["starting_view"] or len(view["notes"]) != len(expected):
        raise ValueError("Saved RVT delivery view, starting view or label count differs")
    for text, x, y in expected:
        if not any(n["text"] == text.replace("\r","\n") and abs(n["xy_mm"][0]-x)<0.1 and abs(n["xy_mm"][1]-y)<0.1
                   for n in view["notes"]):
            raise ValueError("Saved native view label or location differs: " + text)
