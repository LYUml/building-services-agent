"""Ifc2Graph init_geometry adapted by BSA. BSD-2-Clause, (c) 2022 JBjoernskov.
Read world-SI space meshes keyed by GlobalId, including unassigned spaces.
Omit pickling, implicit naming, dense voxel grids and progress UI.
"""


def space_meshes(model):
    import ifcopenshell.geom
    import numpy as np

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    ifc_storey_list = model.by_type("IfcBuildingStorey")
    storeys = {}
    for storey in ifc_storey_list:
        for ifc_rel_aggregates in storey.IsDecomposedBy:
            for space in ifc_rel_aggregates.RelatedObjects:
                if space.is_a("IfcSpace"):
                    storeys.setdefault(space.GlobalId, set()).add(storey.GlobalId)
    for space in model.by_type("IfcSpace"):
        parents = storeys.get(space.GlobalId, set())
        level = model.by_guid(next(iter(parents))).Name if len(parents) == 1 else None
        try:
            shape = ifcopenshell.geom.create_shape(settings, space)
        except RuntimeError:
            yield space, level, None
            continue
        vertices = shape.geometry.verts
        faces = shape.geometry.faces
        grouped_vertices = np.asarray(vertices, dtype=float).reshape((-1, 3))
        grouped_faces = np.asarray(faces, dtype=int).reshape((-1, 3))
        yield space, level, (grouped_vertices, grouped_faces)
