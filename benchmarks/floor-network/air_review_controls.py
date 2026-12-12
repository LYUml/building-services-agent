"""Fixed native operations for the public Sales Office design-review controls."""


def prepare_benchmark_case(doc, control):
    if control in ("baseline", "alternative", "as-issued"):
        with open(JOB["plan_file"], encoding="utf-8") as stream:
            plan = json.load(stream)
        links = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance)
                 if l.GetLinkDocument() and same_path(l.GetLinkDocument().PathName, JOB["link"])]
        if len(links) != 1:
            raise ValueError("Expected the public Sales Office link")
        for branch in plan["branches"]:
            # Proposed coordination revision in mm. The published room and ceiling stay fixed.
            # The public issuer now corrects the gap automatically. Keep a real
            # uncorrected model in the private control set for the access test.
            if control != "as-issued":
                branch["vav_mm"][2] += 60
            if control == "alternative":
                branch["main_end_x_mm"] += 150
        author(doc, links[0], plan)
        return

    marks = {e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).AsString():e for e in
             DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_DuctTerminal).WhereElementIsNotElementType()}
    terminal = marks["SA-010-1"]
    tx = DB.Transaction(doc, "Public design review fault control")
    tx.Start()
    try:
        if control == "disconnected":
            port = hvac(terminal)[0]
            others = [p for p in port.AllRefs if p.Owner.Id != terminal.Id and p.Domain == port.Domain
                      and p.ConnectorType not in (DB.ConnectorType.Logical, DB.ConnectorType.Reference)]
            if len(others) != 1:
                raise ValueError("Expected exactly one physical terminal connection")
            port.DisconnectFrom(others[0])
        elif control == "redistributed":
            for mark, value in (("SA-010-1",55), ("SA-010-2",45)):
                if not marks[mark].get_Parameter(DB.BuiltInParameter.RBS_DUCT_FLOW_PARAM).Set(value/28.316846592):
                    raise ValueError("Could not apply the terminal allocation control")
        else:
            raise ValueError("Unknown public benchmark control")
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Revit did not commit the control")
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
