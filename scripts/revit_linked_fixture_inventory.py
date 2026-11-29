"""Capture linked fixture evidence in an existing pyRevit Revit API context.

Call inventory(doc, expected_saved_path, link_unique_ids) and serialize the result
in the caller. This reader starts no transaction and writes neither RVT nor JSON.
"""

import hashlib
import os


def model_source(doc):
    path = doc.PathName
    if (not path or not os.path.isabs(path) or not os.path.isfile(path)
            or doc.IsFamilyDocument or doc.IsModified):
        raise ValueError("Expected a saved and unmodified local project: " + str(path))
    sha = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return {"path": path, "title": doc.Title, "sha256": sha.hexdigest()}


def inventory(doc, expected_saved_path, link_unique_ids):
    """Read explicitly selected direct link occurrences, in Revit internal coordinates."""
    if doc is None or not expected_saved_path or not os.path.isabs(expected_saved_path):
        raise ValueError("An active project and absolute expected saved path are required")
    expected = os.path.normcase(os.path.abspath(expected_saved_path))
    if not doc.PathName or os.path.normcase(os.path.abspath(doc.PathName)) != expected:
        raise ValueError("Active document does not match the expected saved path")
    ids = list(link_unique_ids)
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Select distinct direct Revit link instance UniqueIds")
    host = model_source(doc)

    from Autodesk.Revit.DB import (
        BuiltInCategory, Element, FilteredElementCollector, RevitLinkInstance,
        UnitTypeId, UnitUtils,
    )

    def vector(xyz):
        return [xyz.X, xyz.Y, xyz.Z]

    def millimetres(xyz):
        return [UnitUtils.ConvertFromInternalUnits(value, UnitTypeId.Millimeters)
                for value in vector(xyz)]

    def instances(source_doc, category):
        return FilteredElementCollector(source_doc).OfCategory(category).WhereElementIsNotElementType()

    links = []
    for identity in sorted(ids):
        link = doc.GetElement(identity)
        if not isinstance(link, RevitLinkInstance):
            raise ValueError("Selected element is not a direct Revit link instance: " + identity)
        source_doc = link.GetLinkDocument()
        if source_doc is None:
            raise ValueError("Selected Revit link is unloaded: " + identity)
        source = model_source(source_doc)
        transform = link.GetTotalTransform()
        room_elements = []
        rooms = []
        for room in instances(source_doc, BuiltInCategory.OST_Rooms):
            if room.Area <= 0:
                continue
            level = source_doc.GetElement(room.LevelId)
            rooms.append({
                "unique_id": room.UniqueId, "number": room.Number, "name": Element.Name.__get__(room),
                "level_unique_id": level.UniqueId, "level_name": Element.Name.__get__(level),
                "area_m2": UnitUtils.ConvertFromInternalUnits(room.Area, UnitTypeId.SquareMeters),
            })
            room_elements.append(room)
        fixtures = []
        for fixture in instances(source_doc, BuiltInCategory.OST_PlumbingFixtures):
            symbol = source_doc.GetElement(fixture.GetTypeId())
            level = source_doc.GetElement(fixture.LevelId)
            point = getattr(fixture.Location, "Point", None)
            parent = getattr(fixture, "SuperComponent", None)
            fixtures.append({
                "unique_id": fixture.UniqueId, "type_unique_id": symbol.UniqueId,
                "family_name": symbol.FamilyName, "type_name": Element.Name.__get__(symbol),
                "level_unique_id": level.UniqueId if level is not None else None,
                "local_point_mm": millimetres(point) if point is not None else None,
                "parent_unique_id": parent.UniqueId if parent is not None else None,
                "room_candidates": sorted(room.UniqueId for room in room_elements
                                          if point is not None and room.IsPointInRoom(point)),
            })
        links.append({"unique_id": identity, "document": source,
                      "transform": {"origin_mm": millimetres(transform.Origin),
                                    "axes": [vector(transform.BasisX), vector(transform.BasisY),
                                             vector(transform.BasisZ)]},
                      "rooms": sorted(rooms, key=lambda row: row["unique_id"]),
                      "fixtures": sorted(fixtures, key=lambda row: row["unique_id"])})
    return {"schema": "bsa-revit-linked-fixtures/1", "units": "mm", "host": host,
            "revit_version": doc.Application.VersionNumber, "links": links}
