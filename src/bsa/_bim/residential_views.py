def terminal_notes(doc, plan, style, changed):
    rows = sorted(
        [r for r in native_elements(doc) if r["category"] == "OST_DuctTerminal"],
        key=lambda r: r["xyz_mm"][1],
    )
    existing = {
        n.Text.split()[0]: n
        for n in els(doc, DB.TextNote)
        if n.OwnerViewId == plan.Id and n.Text.strip()
    }
    last = {True: -14000, False: -14000}
    for row in rows:
        x, y, z = row["xyz_mm"]
        tag = row["mark"]
        left = x < -2250
        ty = max(last[left] + 525, y + 140)
        last[left] = ty
        width = int(round(row["ports"][0]["size_mm"][0]))
        content = (
            tag
            + "   "
            + str(int(round(row["flow_l_s"])))
            + " L/s   "
            + str(width)
            + " sq"
        )
        loc = vec(-11800 if left else 6600, ty, 0)
        if changed:
            note = existing[tag]
            note.Text = content
            note.Coord = loc
            leader = one(note.GetLeaders())
        else:
            note = DB.TextNote.Create(doc, plan.Id, loc, content, style)
            leader = note.AddLeader(
                DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R
                if left
                else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L
            )
        leader.End = vec(x, y, 0)


def sheet_note(doc, sheet, x, y, text, style):
    low = sheet.Outline.Min
    return DB.TextNote.Create(
        doc, sheet.Id, vec(low.U * 304.8 + x, low.V * 304.8 + y, 0), text, style
    )


def system_key(doc, sheet, style, big):
    sheet_note(doc, sheet, 535, 366, "AIR CIRCUIT    /    NTS", big)

    def line(a, b, c, d):
        low = sheet.Outline.Min

        def pt(x, y):
            return vec(low.U * 304.8 + x, low.V * 304.8 + y, 0)

        doc.Create.NewDetailCurve(sheet, DB.Line.CreateBound(pt(a, b), pt(c, d)))

    for x, key in [(535, "RA-01"), (593, "AH-01"), (651, "SUPPLY")]:
        sheet_note(doc, sheet, x + 5, 349, key, style)
        for a, b, c, d in [
            (x, 355, x + 35, 355),
            (x, 355, x, 337),
            (x, 337, x + 35, 337),
            (x + 35, 337, x + 35, 355),
        ]:
            line(a, b, c, d)
    for x in (570, 628):
        line(x, 346, x + 23, 346)
        line(x + 19, 349, x + 23, 346)
        line(x + 19, 343, x + 23, 346)
    line(668, 337, 668, 327)
    line(668, 327, 552, 327)
    line(552, 327, 552, 337)
    line(548, 333, 552, 337)
    line(556, 333, 552, 337)
    sheet_note(doc, sheet, 567, 326, "VIA ROOMS   /   TRANSFER TO CHECK", style)


def annotate_branch(doc, plan, opt, order, changed, style):
    tag = order["revision"]["tag"]
    keyed = {r["mark"]: r for r in native_elements(doc)}
    row = keyed[tag]
    x, y, z = row["xyz_mm"]
    branch = keyed[tag + "-B"]
    start = keyed["SA-M1" if y > opt["jog_y"] else "SA-M3"]["path_mm"][0]
    length = round(doc.GetElement(branch["uid"]).Location.Curve.Length * 304.8, 1)
    note = (
        "Tap to outlet  /  "
        + tag
        + "      %.1f mm c/c     /     straight cut length   %.1f mm"
        % (abs(x - start[0]), length)
    )
    load = "AH-01     /     SUPPLY   %g L/s     /     RETURN   %g L/s" % (
        round(keyed["AH-01"]["flow_l_s"]),
        round(keyed["RA-01"]["flow_l_s"]),
    )
    sheet = one(v for v in els(doc, DB.ViewSheet) if v.SheetNumber == "M-101")
    if changed:
        one(
            n
            for n in els(doc, DB.TextNote)
            if n.OwnerViewId == sheet.Id and n.Text.startswith("Tap to outlet")
        ).Text = note
        one(
            n
            for n in els(doc, DB.TextNote)
            if n.OwnerViewId == sheet.Id and n.Text.startswith("AH-01     /")
        ).Text = load
    else:
        sheet_note(doc, sheet, 365, 169, note, style)
        sheet_note(doc, sheet, 365, 245, load, style)
        main = doc.GetElement(keyed["SA-M1" if y > opt["jog_y"] else "SA-M3"]["uid"])
        term = doc.GetElement(row["uid"])
        refs = DB.ReferenceArray()
        refs.Append(DB.Reference(main))
        refs.Append(
            one(term.GetReferences(DB.FamilyInstanceReferenceType.CenterLeftRight))
        )
        line = DB.Line.CreateBound(vec(x, y + 640, 0), vec(start[0], y + 640, 0))
        doc.Create.NewDimension(plan, line, refs)


def document(doc, opt, order, changed):
    style = schedule_text(doc, "Air labels", 2.5)
    big = schedule_text(doc, "Air titles", 4)
    name = "L1 air distribution"
    if changed:
        plan = one(v for v in els(doc, DB.ViewPlan) if v.Name == name)
        terminal_notes(doc, plan, style, True)
        annotate_branch(doc, plan, opt, order, True, style)
        return
    loaded = clr.Reference[DB.Family]()
    if not doc.LoadFamily(JOB["frame"], loaded):
        raise ValueError("Missing drawing frame")
    title = next(iter(loaded.Value.GetFamilySymbolIds()))
    today = __import__("datetime").date.today().isoformat()
    for key, value in [
        ("PROJECT_NAME", "Pacific Residence"),
        ("PROJECT_NUMBER", "L1"),
        ("CLIENT_NAME", "Coordination study"),
        ("PROJECT_ISSUE_DATE", today),
    ]:
        par = doc.ProjectInformation.get_Parameter(getattr(DB.BuiltInParameter, key))
        if par and not par.IsReadOnly:
            par.Set(value)
    sheet = make_sheet(doc, title, "M-101", "Air distribution", dict(issue_date=today))
    low, high = sheet.Outline.Min, sheet.Outline.Max

    def pos(x, y):
        return DB.XYZ(low.U + x / 304.8, low.V + y / 304.8, 0)

    level = one(l for l in els(doc, DB.Level) if abs(l.ProjectElevation) < 0.001)

    def vt(family):
        return next(t.Id for t in els(doc, DB.ViewFamilyType) if t.ViewFamily == family)

    plan = DB.ViewPlan.Create(doc, vt(DB.ViewFamily.FloorPlan), level.Id)
    plan.ViewTemplateId = DB.ElementId.InvalidElementId
    plan.Name = name
    plan.Discipline = DB.ViewDiscipline.Mechanical
    plan.DetailLevel = DB.ViewDetailLevel.Fine
    plan.Scale = 75
    crop = plan.CropBox
    crop.Min, crop.Max = (
        vec(-8050, -13800, crop.Min.Z * 304.8),
        vec(6500, 15800, crop.Max.Z * 304.8),
    )
    plan.CropBox, plan.CropBoxActive, plan.CropBoxVisible = crop, True, False
    ran = plan.GetViewRange()
    ran.SetOffset(DB.PlanViewPlane.TopClipPlane, 3350 / 304.8)
    ran.SetOffset(DB.PlanViewPlane.CutPlane, 1800 / 304.8)
    plan.SetViewRange(ran)
    doc.Regenerate()
    sec = DB.BoundingBoxXYZ()
    tr = DB.Transform.Identity
    tr.BasisX, tr.BasisY, tr.BasisZ = DB.XYZ.BasisY, DB.XYZ.BasisZ, DB.XYZ.BasisX
    tr.Origin = vec(-5200, 0, 0)
    sec.Transform = tr
    sec.Min, sec.Max = vec(-13800, -250, 0), vec(15800, 3800, 3400)
    section = DB.ViewSection.CreateSection(doc, vt(DB.ViewFamily.Section), sec)
    section.ViewTemplateId = DB.ElementId.InvalidElementId
    section.Name = "Supply section"
    section.Scale = 100
    section.DetailLevel = DB.ViewDetailLevel.Fine
    section.Discipline = DB.ViewDiscipline.Mechanical
    section.CropBoxVisible = False
    for view in (plan, section):
        for item in (
            "OST_Sections",
            "OST_Elev",
            "OST_Levels",
            "OST_Grids",
            "OST_Callouts",
        ):
            cat = DB.Category.GetCategory(doc, getattr(DB.BuiltInCategory, item))
            if cat and view.CanCategoryBeHidden(cat.Id):
                view.SetCategoryHidden(cat.Id, True)
    terminal_notes(doc, plan, style, False)
    sched = DB.ViewSchedule.CreateSchedule(
        doc, DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_DuctTerminal).Id
    )
    sched.Name = "Terminal duties"
    sched.BodyTextTypeId, sched.HeaderTextTypeId, sched.TitleTextTypeId = (
        style,
        style,
        big,
    )
    definition = sched.Definition
    definition.IsItemized = True
    for k, label_, width in [
        ("ALL_MODEL_MARK", "Mark", 35),
        ("ELEM_TYPE_PARAM", "Nominal coordination face", 68),
        ("RBS_DUCT_FLOW_PARAM", "Air flow", 36),
    ]:
        field = definition.AddField(
            DB.ScheduleFieldType.Instance, DB.ElementId(getattr(DB.BuiltInParameter, k))
        )
        field.ColumnHeading = label_
        field.SheetColumnWidth = width / 304.8
        if k == "ALL_MODEL_MARK":
            definition.AddSortGroupField(DB.ScheduleSortGroupField(field.FieldId))
    DB.ScheduleSheetInstance.Create(doc, sheet.Id, sched.Id, pos(365, 366))
    system_key(doc, sheet, style, big)
    sheet_note(doc, sheet, 535, 292, "DESIGN LIMITS", big)
    sheet_note(
        doc,
        sheet,
        535,
        279,
        "All sections in mm. Levels above L1.\nCentral recirculation only. Wet exhaust by others.\nConfirm soffits, access and openings before issue.\nGeneric families. No product approval.",
        style,
    )
    sheet_note(doc, sheet, 365, 193, "COORDINATION     /     PRELIMINARY", big)
    main = one(r for r in native_elements(doc) if r["mark"] == "SA-M1")
    w, h = main["ports"][0]["size_mm"]
    sheet_note(
        doc,
        sheet,
        365,
        180,
        "SA main   %.1f x %.1f     CL +%g     /     SA branches   %g square     /     face +%g"
        % (
            w,
            h,
            order["targets"]["main_z_mm"],
            order["outlet"]["neck_mm"],
            order["targets"]["terminal_z_mm"],
        ),
        style,
    )
    sheet_note(
        doc,
        sheet,
        365,
        152,
        "PLAN KEY     /     ID   -   L/s   -   neck (mm)     /     RA central low return",
        style,
    )
    sheet_note(
        doc,
        sheet,
        365,
        137,
        "SCOPE     /     Verify wall crossings, unmodelled obstacles and room transfer paths.",
        style,
    )
    sheet_note(
        doc,
        sheet,
        365,
        125,
        "HOLD     /     Check manufacturer throw, sound and available fan pressure.",
        style,
    )
    sheet_note(doc, sheet, 738, 555, "B S A", schedule_text(doc, "Project heading", 10))
    sheet_note(doc, sheet, 731, 484, "MECHANICAL", big)
    sheet_note(doc, sheet, 731, 465, "SUPPLY + RETURN", style)
    sheet_note(doc, sheet, 731, 451, "RESIDENTIAL   /   L1", style)
    sheet_note(doc, sheet, 731, 429, "DESIGN STUDY", style)
    sheet_note(doc, sheet, 731, 417, "DO NOT CONSTRUCT", style)
    annotate_branch(doc, plan, opt, order, False, style)
    doc.Regenerate()
    DB.Viewport.Create(doc, sheet.Id, plan.Id, pos(187, 310))
    DB.Viewport.Create(doc, sheet.Id, section.Id, pos(527, 476))
    DB.StartingViewSettings.GetStartingViewSettings(doc).ViewId = sheet.Id


def inspect_views(doc):
    sheet = one(v for v in els(doc, DB.ViewSheet) if v.SheetNumber == "M-101")
    sched = one(v for v in els(doc, DB.ViewSchedule) if v.Name == "Terminal duties")
    cells = sched.GetTableData().GetSectionData(DB.SectionType.Body)
    plan = one(v for v in els(doc, DB.ViewPlan) if v.Name == "L1 air distribution")
    notes = []
    for n in els(doc, DB.TextNote):
        if n.OwnerViewId == plan.Id:
            p = one(n.GetLeaders()).End
            notes.append(
                dict(text=n.Text.strip(), uid=n.UniqueId, xy=[p.X * 304.8, p.Y * 304.8])
            )
    visible = [
        e.Id.Value
        for e in DB.FilteredElementCollector(
            doc, plan.Id
        ).WhereElementIsNotElementType()
    ]
    dims = [
        dict(uid=v.UniqueId, mm=v.Value * 304.8)
        for v in els(doc, DB.Dimension)
        if v.OwnerViewId == plan.Id
    ]
    return dict(
        dimensions=dims,
        sheet=sheet.Id.Value,
        title=sheet.SheetNumber,
        plan=plan.Id.Value,
        visible=visible,
        width=(sheet.Outline.Max.U - sheet.Outline.Min.U) * 304.8,
        height=(sheet.Outline.Max.V - sheet.Outline.Min.V) * 304.8,
        views=[doc.GetElement(i).Name for i in sheet.GetAllPlacedViews()],
        schedule_uid=sched.UniqueId,
        notes=notes,
        schedule=[
            [
                sched.GetCellText(DB.SectionType.Body, i, j)
                for j in range(cells.NumberOfColumns)
            ]
            for i in range(cells.NumberOfRows)
        ],
    )
