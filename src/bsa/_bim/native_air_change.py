"""Fixed operations inside the private Revit floor-issue session."""
def floor_members(doc, level_id, secondary=False):
    ids = {}
    for category in ("OST_DuctCurves","OST_FlexDuctCurves","OST_DuctTerminal","OST_MechanicalEquipment",
                     "OST_DuctFitting","OST_DuctAccessory"):
        elements = DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory,category)).WhereElementIsNotElementType()
        for element in elements:
            lev = level_for(doc,element)
            option = element.DesignOption
            alternate = bool(option and not option.IsPrimary)
            if lev and lev.Id.Value==level_id and alternate==secondary:
                ids[element.Id.Value]=element.UniqueId
    return ids


def apply_air_change(doc, correction):
    ids = List[DB.ElementId]()
    for index, member in enumerate(correction["members"]):
        e = doc.GetElement(member["uid"])
        if not e or e.Id.Value != member["id"]:
            raise ValueError("A scoped branch member was replaced before the edit")
        if index == 0:
            terminal = e
        ids.Add(e.Id)
    tr = DB.Transaction(doc,"Apply coordinated diffuser airflow and position")
    tr.Start()
    try:
        q = terminal.get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM)
        target = correction["target_l_s"]/28.316846592
        if not q or q.IsReadOnly or (abs(q.AsDouble()-target)>1e-10 and not q.Set(target)):
            raise ValueError("Could not update the native terminal duty")
        delta = DB.XYZ(*[v/304.8 for v in correction["delta_mm"]])
        if delta.GetLength() > 1e-8:
            DB.ElementTransformUtils.MoveElements(doc,ids,delta)
        if tr.Commit()!=DB.TransactionStatus.Committed:
            raise ValueError("Native connected branch correction did not commit")
    finally:
        if tr.GetStatus()==DB.TransactionStatus.Started:
            tr.RollBack()
