import math
from System.Collections.Generic import List


def vec(x, y, z):
    return DB.XYZ(x / 304.8, y / 304.8, z / 304.8)


def one(items):
    (found,) = list(items)
    return found


def els(doc, typ):
    return list(DB.FilteredElementCollector(doc).OfClass(typ))


def nm(e):
    return DB.Element.Name.GetValue(e)


def ports(e):
    manager = (
        e.MEPModel.ConnectorManager
        if isinstance(e, DB.FamilyInstance)
        else e.ConnectorManager
    )
    return [
        p
        for p in manager.Connectors
        if p.Domain == DB.Domain.DomainHvac
        and p.ConnectorType != DB.ConnectorType.Logical
    ]


def near(e, point):
    return min(ports(e), key=lambda c: c.Origin.DistanceTo(point))


def move_port(doc, e, p, goal):
    delta = goal.Subtract(p.Origin)
    if delta.GetLength() > 1e-7:
        DB.ElementTransformUtils.MoveElement(doc, e.Id, delta)
        doc.Regenerate()


def label(e, key):
    if not e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(key):
        raise ValueError("Cannot mark " + key)
    return e


def put(doc, s, p, l, key):
    if not s.IsActive:
        s.Activate()
    e = label(
        doc.Create.NewFamilyInstance(
            p, s, l, DB.Structure.StructuralType.NonStructural
        ),
        key,
    )
    doc.Regenerate()
    return e


def dut(e, q):
    par = e.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
    if not par or par.IsReadOnly or not par.Set(q / 28.316846592):
        raise ValueError("Instance flow not assignable")


def rect(doc, sys, dt, l, p, q, w, h, key):
    e = label(DB.Mechanical.Duct.Create(doc, sys.Id, dt.Id, l.Id, p, q), key)
    for k, v in [("RBS_CURVE_WIDTH_PARAM", w), ("RBS_CURVE_HEIGHT_PARAM", h)]:
        e.get_Parameter(getattr(DB.BuiltInParameter, k)).Set(v / 304.8)
    doc.Regenerate()
    return e


def elbow(doc, a, b, p, key):
    e = label(doc.Create.NewElbowFitting(near(a, p), near(b, p)), key)
    doc.Regenerate()
    return e


def sizing(doc, fam, dim):
    s = one(
        s
        for s in els(doc, DB.FamilySymbol)
        if s.FamilyName == fam and nm(s).startswith("600 x")
    )
    s = s.Duplicate("BSA " + str(dim[0]) + " x " + str(dim[1]))
    for k, v in zip(
        ("Diffuser Width", "Diffuser Height", "Duct Width", "Duct Height"), dim
    ):
        s.LookupParameter(k).Set(v / 304.8)
    doc.Regenerate()
    return s


class ResolveDuplicates(DB.IDuplicateTypeNamesHandler):
    def OnDuplicateTypeNamesFound(self, args):
        return DB.DuplicateTypeAction.UseDestinationTypes


def ahusym(doc, src, typ):
    symbol = one(
        s
        for s in els(src, DB.FamilySymbol)
        if s.FamilyName == JOB["family"] and nm(s) == typ
    )
    li = List[DB.ElementId]()
    li.Add(symbol.Id)
    opts = DB.CopyPasteOptions()
    opts.SetDuplicateTypeNamesHandler(ResolveDuplicates())
    DB.ElementTransformUtils.CopyElements(src, li, doc, DB.Transform.Identity, opts)
    doc.Regenerate()
    return one(
        s
        for s in els(doc, DB.FamilySymbol)
        if s.FamilyName == symbol.FamilyName and nm(s) == typ
    )


def add_cap(doc, main, end, level, symbol):
    e = put(doc, symbol, end, level, "SA-CAP")
    p = one(ports(e))
    m = near(main, end)
    axis = DB.Line.CreateBound(end, end.Add(DB.XYZ.BasisZ))
    a = p.CoordinateSystem.BasisZ.AngleOnPlaneTo(
        m.CoordinateSystem.BasisZ.Negate(), DB.XYZ.BasisZ
    )
    DB.ElementTransformUtils.RotateElement(doc, e.Id, axis, a)
    doc.Regenerate()
    p = one(ports(e))
    p.Width, p.Height = m.Width, m.Height
    doc.Regenerate()
    move_port(doc, e, one(ports(e)), end)
    one(ports(e)).ConnectTo(near(main, end))
    doc.Regenerate()
    return e


def create_network(doc, link, option, design):
    src = link.GetLinkDocument()
    level = one(l for l in els(doc, DB.Level) if abs(l.ProjectElevation) < 0.001)
    typ = one(
        t
        for t in els(doc, DB.Mechanical.MechanicalSystemType)
        if str(t.SystemClassification) == "SupplyAir"
    )
    dt = one(
        t
        for t in els(doc, DB.Mechanical.DuctType)
        if nm(t) == "Mitered Elbows / Taps" and str(t.Shape) == "Rectangular"
    )
    sy = ahusym(doc, src, option["unit_type"])
    x, y = option["unit_xy"]
    ah = put(doc, sy, vec(x, y, 0), level, "AH-01")
    sp = one(p for p in ports(ah) if str(p.DuctSystemType) == "SupplyAir")
    w, h = sp.Width * 304.8, sp.Height * 304.8
    z = design["targets"]["main_z_mm"]
    top = DB.XYZ(sp.Origin.X, sp.Origin.Y, z / 304.8)
    up = label(DB.Mechanical.Duct.Create(doc, dt.Id, level.Id, sp, top), "SA-UP")
    doc.Regenerate()
    j, sx = option["jog_y"], option["south_x"]
    a, b = vec(x, j, z), vec(sx, j, z)
    end = vec(
        sx,
        min(t["xy"][1] for t in option["outlets"]) - design["targets"]["cap_tail_mm"],
        z,
    )
    upper = rect(doc, typ, dt, level, top, a, w, h, "SA-M1")
    step = rect(doc, typ, dt, level, a, b, w, h, "SA-M2")
    lower = rect(doc, typ, dt, level, b, end, w, h, "SA-M3")
    elbow(doc, up, upper, top, "SA-E1")
    elbow(doc, upper, step, a, "SA-E2")
    elbow(doc, step, lower, b, "SA-E3")
    add_cap(
        doc,
        lower,
        end,
        level,
        one(
            s
            for s in els(doc, DB.FamilySymbol)
            if s.FamilyName == "M_Rectangular Endcap"
        ),
    )
    f = design["outlet"]
    neck = f["neck_mm"]
    sy = sizing(doc, "M_Supply Diffuser", [f["face_mm"]] * 2 + [neck] * 2)
    for row in option["outlets"]:
        dx, dy = row["xy"]
        key = row["tag"]
        station = vec(x if dy > j else sx, dy, z)
        corner = vec(dx, dy, z)
        term = put(doc, sy, vec(dx, dy, design["targets"]["terminal_z_mm"]), level, key)
        dut(term, row["l_s"])
        doc.Regenerate()
        drop = label(
            DB.Mechanical.Duct.Create(doc, dt.Id, level.Id, one(ports(term)), corner),
            key + "-D",
        )
        doc.Regenerate()
        branch = rect(doc, typ, dt, level, station, corner, neck, neck, key + "-B")
        label(
            doc.Create.NewTakeoffFitting(
                near(branch, station), upper if dy > j else lower
            ),
            key + "-T",
        )
        doc.Regenerate()
        elbow(doc, branch, drop, corner, key + "-E")
    ra = sizing(
        doc, "M_Return Diffuser", [f["return_face_mm"]] * 2 + [f["return_neck_mm"]] * 2
    )
    rport = one(p for p in ports(ah) if str(p.DuctSystemType) == "ReturnAir")
    target = DB.XYZ(rport.Origin.X, option["return_y"] / 304.8, rport.Origin.Z)
    gr = put(doc, ra, target, level, "RA-01")
    dut(gr, sum(t["l_s"] for t in option["outlets"]))
    axis = DB.Line.CreateBound(target, target.Add(DB.XYZ.BasisX))
    DB.ElementTransformUtils.RotateElement(doc, gr.Id, axis, -math.pi / 2)
    doc.Regenerate()
    mid = target.Add(rport.Origin.Subtract(target).Multiply(0.55))
    label1 = label(DB.Mechanical.Duct.Create(doc, dt.Id, level.Id, rport, mid), "RA-D1")
    label2 = label(
        DB.Mechanical.Duct.Create(doc, dt.Id, level.Id, one(ports(gr)), mid), "RA-D2"
    )
    doc.Regenerate()
    label(
        doc.Create.NewTransitionFitting(near(label1, mid), near(label2, mid)), "RA-TR"
    )
    doc.Regenerate()


def revise(doc, option, order):
    rev = order["revision"]
    keyed = {r["mark"]: doc.GetElement(r["uid"]) for r in native_elements(doc)}
    tag = rev["tag"]
    group = List[DB.ElementId]()
    for suffix in ("", "-E", "-D"):
        group.Add(keyed[tag + suffix].Id)
    DB.ElementTransformUtils.MoveElements(doc, group, vec(rev["east_delta_mm"], 0, 0))
    doc.Regenerate()
    dut(
        keyed[tag],
        one(p for p in option["outlets"] if p["tag"] == tag)["l_s"] + rev["extra_l_s"],
    )
    dut(keyed["RA-01"], sum(t["l_s"] for t in option["outlets"]) + rev["extra_l_s"])
    doc.Regenerate()


def linked(doc):
    link = one(
        l
        for l in els(doc, DB.RevitLinkInstance)
        if l.GetLinkDocument() and same_path(l.GetLinkDocument().PathName, JOB["link"])
    )
    if not link.GetTotalTransform().IsIdentity:
        raise ValueError("World coordinate frame changed")
    return link


def transaction(doc, title, fn):
    tx = DB.Transaction(doc, title)
    tx.Start()
    try:
        fn()
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Revit rejected " + title)
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()


def solids(items):
    for item in items:
        if isinstance(item, DB.GeometryInstance):
            for child in solids(item.GetInstanceGeometry()):
                yield child
        elif isinstance(item, DB.Solid) and item.Volume > 1e-8:
            yield item


def intersection(member_solids, element, options):
    # Revit's quick candidate set can include hidden objects inside a family.
    points = []
    volume = 0
    for other in solids(element.get_Geometry(options)):
        style = element.Document.GetElement(other.GraphicsStyleId)
        if style and style.GraphicsStyleCategory.Name == "Light Source":
            continue
        for solid in member_solids:
            overlap = DB.BooleanOperationsUtils.ExecuteBooleanOperation(
                solid, other, DB.BooleanOperationsType.Intersect
            )
            if overlap.Volume <= 1e-8:
                continue
            volume += overlap.Volume
            for edge in overlap.Edges:
                points.extend(list(edge.Tessellate()))
    if not points:
        return None
    bounds = [
        [func(getattr(p, k) for p in points) * 304.8 for k in ("X", "Y", "Z")]
        for func in (min, max)
    ]
    return dict(bounds_mm=bounds, intersection_mm3=volume * 304.8**3)


def coordination(doc, src, rows):
    # The identity transform has been checked. Refuse to infer openings from a bounding box.
    categories = List[DB.BuiltInCategory]()
    for name in (
        "StructuralFraming StructuralColumns Columns PipeCurves DuctCurves CableTray "
        "Conduit Sprinklers LightingFixtures Doors Windows MechanicalEquipment PlumbingFixtures "
        "Casework Walls Ceilings Floors Roofs"
    ).split():
        categories.Add(getattr(DB.BuiltInCategory, "OST_" + name))
    allowed = DB.ElementMulticategoryFilter(categories)
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    crossings, conflicts, missing, dismissed = [], [], [], []
    for row in rows:
        member = doc.GetElement(row["uid"])
        objects = list(solids(member.get_Geometry(options)))
        if not objects:
            missing.append(row["mark"])
        hits = set()
        for solid in objects:
            contacts = DB.ElementIntersectsSolidFilter(solid)
            for e in (
                DB.FilteredElementCollector(src)
                .WherePasses(allowed)
                .WherePasses(contacts)
            ):
                if (
                    e.DesignOption and not e.DesignOption.IsPrimary
                ) or e.Id.Value in hits:
                    continue
                hits.add(e.Id.Value)
                record = dict(mark=row["mark"], id=e.Id.Value, category=e.Category.Name)
                cut = intersection(objects, e, options)
                if cut is None:
                    dismissed.append(record)
                    continue
                partition = (
                    isinstance(e, DB.Wall)
                    and e.WallType.Function == DB.WallFunction.Interior
                    and not e.get_Parameter(
                        DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT
                    ).AsInteger()
                )
                target = crossings if partition else conflicts
                target.append(dict(record, **cut))
    return dict(
        crossings=crossings,
        conflicts=conflicts,
        missing_solids=missing,
        zero_volume=dismissed,
    )


def observation(doc):
    src = linked(doc).GetLinkDocument()
    rows = native_elements(doc)
    for row in rows:
        if row.get("path_mm"):
            row["native_length_mm"] = (
                doc.GetElement(row["uid"]).Location.Curve.Length * 304.8
            )
    return dict(
        elements=rows,
        coordination=coordination(doc, src, rows),
        pressure=pressure_systems(doc),
        application=doc.Application.VersionBuild,
        link=src.Title,
        view_data=inspect_views(doc),
        warnings=[w.GetDescriptionText() for w in doc.GetWarnings()],
    )


def author_system():
    app = __revit__.Application
    if __revit__.ActiveUIDocument is not None:
        raise ValueError("Private host required")
    with open(JOB["design"], encoding="utf-8") as fp:
        data = json.load(fp)
    opt, order = data["option"], data["order"]

    def create(doc):
        path = DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(JOB["link"])
        row = DB.RevitLinkType.Create(doc, path, DB.RevitLinkOptions(False))
        link = DB.RevitLinkInstance.Create(doc, row.ElementId)
        doc.Regenerate()
        create_network(doc, link, opt, order)

    doc = app.NewProjectDocument(JOB["template"])
    try:
        transaction(doc, "Build coordinated supply and return", lambda: create(doc))
        JOB["frame"] = os.path.join(
            os.path.dirname(JOB["output"]), "Residential Study.rfa"
        )
        issue_frame(doc, project_title_type(doc), JOB["frame"], "residential")
        transaction(
            doc, "Document the air system", lambda: document(doc, opt, order, False)
        )
        doc.SaveAs(JOB["model"])
    finally:
        doc.Close(False)
    for phase, key in [("base", "model"), ("changed", "issued")]:
        doc = app.OpenDocumentFile(JOB[key])
        try:
            if not same_path(doc.PathName, JOB[key]):
                raise ValueError("Wrong issue model")
            observed = observation(doc)
            if doc.IsModified:
                raise ValueError("Modified on reopen")
            publish_native(JOB[phase], observed)
            directory = os.path.join(os.path.dirname(JOB["output"]), phase + "-drawing")
            os.makedirs(directory)
            export_sheets(doc, [dict(id=observed["view_data"]["sheet"])], directory)
            if phase == "base":
                transaction(
                    doc,
                    "Revise bedroom terminal and rebalance return",
                    lambda: revise(doc, opt, order),
                )
                transaction(
                    doc, "Refresh annotations", lambda: document(doc, opt, order, True)
                )
                doc.SaveAs(JOB["issued"])
        finally:
            doc.Close(False)
    return dict(saved_closed_reopened=True, application=app.VersionBuild)


try:
    receipt = author_system()
except Exception:
    receipt = dict(error=traceback.format_exc())
publish_native(JOB["output"], receipt)
