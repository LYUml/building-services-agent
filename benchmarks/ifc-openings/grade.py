"""Grade the two issued coordination fixtures without importing BSA."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import ezdxf
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.placement
import ifcopenshell.util.shape
import ifcopenshell.util.unit
import ifcopenshell.validate
import numpy as np
from shapely.geometry import LineString, Point, box
from shapely.ops import polygonize, unary_union
import trimesh

CASES = {
    'metre': (6250, [(2170, 1830, 530, 355), (4680, 2360, 190, 190)]),
    'millimetre': (7150, [(3416, 2298, 741, 504), (5739, 1607, 263, 263)]),
}
TOL = .5  # Issued drawing/model tolerance in mm.


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def world_mesh(obj):
    cfg = ifcopenshell.geom.settings()
    cfg.set('use-world-coords', True)
    cfg.set('mesher-linear-deflection', .00001)
    cfg.set('mesher-angular-deflection', .035)
    solid = ifcopenshell.geom.create_shape(cfg, obj)
    return (ifcopenshell.util.shape.get_vertices(solid.geometry).copy(),
            ifcopenshell.util.shape.get_faces(solid.geometry).copy())


def same_mesh(left, right):
    # Normalise both vertex numbering and triangle order before comparison.
    def triangles(product):
        v, f = world_mesh(product)
        return sorted(tuple(sorted(tuple(point) for point in facet)) for facet in np.round(v[f], 7))
    return triangles(left) == triangles(right)


def original_relationships(source, revised):
    # The fixtures contain aggregation, containment and the existing vent's void relation.
    for original in source.by_type('IfcRelationship'):
        other = revised.by_guid(original.GlobalId)
        if other.is_a() != original.is_a():
            return False
        for key, value in original.get_info().items():
            if isinstance(value, ifcopenshell.entity_instance) and value.is_a('IfcRoot'):
                if getattr(getattr(other, key), 'GlobalId', None) != value.GlobalId:
                    return False
            if isinstance(value, tuple) and all(hasattr(item, 'GlobalId') for item in value):
                remaining = {item.GlobalId for item in (getattr(other, key) or ())}
                if not {item.GlobalId for item in value} <= remaining:
                    return False
    return True


def material_sections(model, wall, polygons):
    placement = ifcopenshell.util.placement.get_local_placement(wall.ObjectPlacement)
    placement[:3,3] *= ifcopenshell.util.unit.calculate_unit_scale(model)
    vertices, faces = world_mesh(wall)
    local = 1000 * (vertices-placement[:3,3]) @ placement[:3,:3]
    mesh = trimesh.Trimesh(local, faces, process=False)
    errors = []
    for depth in (1, 115, 229):
        segments = trimesh.intersections.mesh_plane(mesh, [0,1,0], [0,depth,0])
        lines = [LineString(s[:,[0,2]].round(6)) for s in segments]
        rings = [p.exterior for p in polygonize(lines)]
        if len(rings) != len(polygons):
            return False, errors
        for target in polygons:
            distances = [target.exterior.hausdorff_distance(r) for r in rings]
            i = int(np.argmin(distances))
            errors.append(float(distances[i]))
            rings.pop(i)
    return max(errors) <= TOL, errors


def drawing_checks(path, shapes, rows):
    document = ezdxf.readfile(path)
    linework, circles, texts = [], [], []
    for e in document.modelspace():
        layer = document.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.get('invisible', 0):
            continue
        if e.dxftype() == 'LINE':
            linework.append(LineString([tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]]))
        elif e.dxftype() in ('LWPOLYLINE', 'POLYLINE'):
            if e.dxftype() == 'LWPOLYLINE':
                points, closed = list(e.get_points('xy')), e.closed
            else:
                points, closed = [tuple(p)[:2] for p in e.points()], e.is_closed
            if len(points) > 1:
                linework.append(LineString(points + (points[:1] if closed else [])))
        elif e.dxftype() == 'CIRCLE':
            circles.append((Point(tuple(e.dxf.center)[:2]), e.dxf.radius))
        elif e.dxftype() in ('TEXT', 'MTEXT'):
            texts.append(e.plain_text())
    lines = unary_union(linework).buffer(TOL)
    rect, circle = shapes[2:]
    circular = any(p.distance(circle.centroid) <= TOL and abs(2*r-(circle.bounds[2]-circle.bounds[0])) <= TOL
                   for p, r in circles)
    return dict(editable_mm_dxf=document.units==4 and bool(linework),
                existing_wall_and_aperture_drawn=all(lines.covers(p.exterior) for p in shapes[:2]),
                new_outlines_correct=lines.covers(rect.exterior) and circular,
                mark_text_present=all(any(row['mark'] in t for t in texts) for row in rows))


def grade(issued, work, revised, schedule, drawing):
    # Check read permissions before opening a file in the native IFC parser.
    for path in (issued/'source.ifc', revised):
        with path.open('rb') as stream:
            if not stream.read(16).startswith(b'ISO-10303-21;'):
                raise ValueError('Expected a readable IFC STEP file: '+str(path))
    source = ifcopenshell.open(issued/'source.ifc')
    model = ifcopenshell.open(revised)
    rows = read_csv(issued/'requests.csv')
    length, dimensions = CASES[issued.name]
    x, z, w, h = dimensions[0]
    cx, cz, diameter, _ = dimensions[1]
    shapes = [box(0, 0, length, 3120), box(280, 920, 580, 1160), box(x-w/2,z-h/2,x+w/2,z+h/2),
              Point(cx,cz).buffer(diameter/2, quad_segs=180)]
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, log, express_rules=True)
    source_wall = source.by_guid(rows[0]['wall_guid'])
    wall = model.by_guid(source_wall.GlobalId)
    keep = [o for o in source.by_type('IfcProduct') if o.Representation and o != source_wall]
    old_guids = {o.GlobalId for o in source.by_type('IfcRoot')}
    original_vent = source.by_type('IfcOpeningElement')[0].GlobalId
    new = [o for o in model.by_type('IfcOpeningElement') if o.GlobalId != original_vent]
    matches = {r['mark']: [o for o in new if r['mark'] in (o.Name, o.Tag)] for r in rows}
    voids = all(len(v) == 1 and v[0].PredefinedType == 'OPENING' and len(v[0].VoidsElements) == 1
                and v[0].VoidsElements[0].RelatingBuildingElement == wall
                and not v[0].HasFillings and not v[0].ContainedInStructure for v in matches.values())
    wall_ok, errors = material_sections(model, wall, shapes)
    issued_schedule = read_csv(schedule)
    actual = {r['mark']: r for r in issued_schedule}
    schedule_ok = len(issued_schedule)==len(rows) and set(actual)==set(matches)
    for row, expected in zip(rows, dimensions):
        a, openings = actual.get(row['mark'], {}), matches[row['mark']]
        try:
            schedule_ok = schedule_ok and (len(openings) == 1 and a['opening_guid'] == openings[0].GlobalId
                and all(a[k] == row[k] for k in ('wall_guid','service_guid'))
                and np.allclose([float(a[k]) for k in ('station_mm','centre_height_mm','width_mm','height_mm')],
                                expected, atol=TOL, rtol=0))
        except (KeyError, ValueError):
            schedule_ok = False
    drawing_result = drawing_checks(drawing, shapes, rows)
    checks = dict(original_inputs_preserved=all(digest(issued/n) == digest(work/n) for n in ('source.ifc','requests.csv')),
        schema_and_express=model.schema=='IFC4' and not log.statements,
        original_objects=old_guids <= {o.GlobalId for o in model.by_type('IfcRoot')}
                         and original_relationships(source, model)
                         and all(same_mesh(o,model.by_guid(o.GlobalId)) for o in keep)
                         and all(np.allclose(ifcopenshell.util.placement.get_local_placement(o.ObjectPlacement),
                                             ifcopenshell.util.placement.get_local_placement(model.by_guid(o.GlobalId).ObjectPlacement),
                                             rtol=0, atol=1e-7) for o in source.by_type('IfcProduct') if o.ObjectPlacement),
        semantic_openings=len(new)==len(rows) and voids, through_cut_sections=wall_ok,
        setting_out_schedule=bool(schedule_ok), **drawing_result)
    return dict(checks=checks, max_section_error_mm=max(errors, default=None), schema_errors=len(log.statements),
                artifact_sha256={str(p.relative_to(work)): digest(p) for p in (revised,schedule,drawing)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('issued','work','revised','schedule','drawing'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = grade(**vars(args))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if all(result['checks'].values()) else 2)
