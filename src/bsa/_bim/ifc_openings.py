"""Author and independently reopen a requested IFC4 wall opening coordination issue."""
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil
import uuid

import ifcopenshell
import ifcopenshell.api as api
import ifcopenshell.util.element as element
import ifcopenshell.util.unit as units
import ifcopenshell.validate
import numpy as np

from . import drawing_document, workspace
from .ifc_drawing import open_drawing_model
from .ifc_opening_geometry import Wall, geometry_model, mesh_in_frame, reservation, verify_cut
from .ifc_opening_elevation import elevation
from .solid_clash import from_mesh
from .source_refs import file_hash

REQUEST = ('mark', 'wall_guid', 'service_guid', 'shape', 'clearance_mm', 'basis')
SCHEDULE = (*REQUEST, 'opening_guid', 'station_mm', 'centre_height_mm', 'width_mm', 'height_mm')
PSET = 'BSA_OpeningCoordination'
PENDING = ['Structural approval for wall cutting', 'Fire and acoustic treatment',
           'Insulation, sleeves, installation tolerances and site verification']


@dataclass
class Crossing:
    row: dict
    wall: Wall
    service: object
    section: object
    gap: float
    guid: str

    def schedule(self):
        s = self.section
        dimensions = [round(1000*float(v), 6) for v in (s.x, s.z, s.width, s.height)]
        return dict(self.row, opening_guid=self.guid, **dict(zip(SCHEDULE[-4:], dimensions)))

    def properties(self, unit):
        return dict(ServiceGlobalId=self.service.GlobalId, HostGlobalId=self.wall.element.GlobalId,
                    Basis=self.row['basis'], ClearancePerSide=self.gap/unit)


def load_issue(source, requests):
    model = open_drawing_model(source)
    if model.schema != 'IFC4' or len(model.by_type('IfcProject')) != 1 or not units.get_project_unit(model, 'LENGTHUNIT'):
        raise ValueError('One IFC4 project with explicit length units is required')
    unit = units.calculate_unit_scale(model)
    native = geometry_model(model)
    namespace = uuid.UUID(hex=ifcopenshell.guid.expand(model.by_type('IfcProject')[0].GlobalId))
    walls, crossings, marks, pairs = {}, [], set(), set()
    with requests.open(encoding='utf-8-sig', newline='') as stream:
        records = csv.DictReader(stream)
        if len(records.fieldnames or []) != len(REQUEST) or set(records.fieldnames) != set(REQUEST):
            raise ValueError('Request CSV needs the columns ' + ', '.join(REQUEST))
        for row in records:
            if set(row) != set(REQUEST) or any(not v or not v.strip() or '\n' in v or '\r' in v for v in row.values()):
                raise ValueError('Each request needs a mark, source basis, and a value in every column')
            row = {k: v.strip() for k, v in row.items()}
            wall_id, service_id = row['wall_guid'], row['service_guid']
            pair = wall_id, service_id
            if row['mark'].casefold() in marks or pair in pairs:
                raise ValueError('Duplicate opening mark or host/service pair')
            marks.add(row['mark'].casefold())
            pairs.add(pair)
            gap = float(row['clearance_mm']) / 1000
            if not math.isfinite(gap) or gap <= 0 or row['shape'] not in ('circle', 'rectangle'):
                raise ValueError('Request a circle or rectangle and a finite positive per-side clearance')
            try:
                host, service = model.by_guid(wall_id), model.by_guid(service_id)
            except RuntimeError as exc:
                raise ValueError('Requested IFC host or service GUID is absent') from exc
            if wall_id not in walls:
                walls[wall_id] = Wall.read(host, unit, geometry_element=native.by_guid(wall_id))
            wall = walls[wall_id]
            section = reservation(service, wall, unit, row['shape'], gap)
            guid = ifcopenshell.guid.compress(uuid.uuid5(namespace, 'service opening/'+wall_id+'/'+service_id).hex)
            crossings.append(Crossing(row, wall, service, section, gap, guid))
    if not crossings:
        raise ValueError('At least one issued opening request is required')
    known = {o.GlobalId for o in model.by_type('IfcRoot')}
    if any(c.guid in known or any(c.row['mark'] in (r.RelatedOpeningElement.Name, r.RelatedOpeningElement.Tag)
                                for r in c.wall.element.HasOpenings) for c in crossings):
        raise ValueError('A requested opening already exists in the source model')
    return model, walls, crossings, unit


def add_opening(model, crossing, unit):
    s, wall = crossing.section, crossing.wall
    mark = crossing.row['mark']
    obj = api.run('root.create_entity', model, ifc_class='IfcOpeningElement', predefined_type='OPENING', name=mark)
    obj.GlobalId, obj.Tag = crossing.guid, mark
    if s.kind == 'circle':
        profile = model.create_entity('IfcCircleProfileDef', ProfileType='AREA', Radius=s.width/(2*unit))
    else:
        profile = model.create_entity('IfcRectangleProfileDef', ProfileType='AREA', XDim=s.width/unit, YDim=s.height/unit)
    contexts = [r.ContextOfItems for r in wall.element.Representation.Representations if r.RepresentationIdentifier == 'Body']
    if len(contexts) != 1:
        raise ValueError('The host wall needs one Body representation context')
    rep = api.run('geometry.add_profile_representation', model, context=contexts[0],
                  profile=profile, depth=s.y_max-s.y_min, cardinal_point=None)
    rep.RepresentationIdentifier = 'Body'
    api.run('geometry.assign_representation', model, product=obj, representation=rep)
    local = np.eye(4)
    local[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    local[:3, 3] = [s.x, s.y_max, s.z]
    api.run('feature.add_feature', model, feature=obj, element=wall.element)
    api.run('geometry.edit_object_placement', model, product=obj, matrix=wall.frame @ local)
    pset = api.run('pset.add_pset', model, product=obj, name=PSET)
    properties = crossing.properties(unit)
    properties['ClearancePerSide'] = model.createIfcLengthMeasure(properties['ClearancePerSide'])
    api.run('pset.edit_pset', model, pset=pset, properties=properties)


def check_model(source_model, revised, walls, crossings, unit):
    for old in source_model:
        if revised.by_id(old.id()).to_string() != old.to_string():
            raise ValueError(f'Original IFC record #{old.id()} changed')
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(revised, logger, express_rules=True)
    if logger.statements:
        raise ValueError('IFC4 schema check failed: ' + logger.statements[0]['message'])
    original_roots = {obj.GlobalId for obj in source_model.by_type('IfcRoot')}
    extra = {o.GlobalId for o in revised.by_type('IfcRoot')} - original_roots
    expected_roots = set()
    results = {}
    native = geometry_model(revised)
    for wid, wall in walls.items():
        revised_wall = revised.by_guid(wid)
        after = from_mesh(mesh_in_frame(native.by_guid(wid), wall.frame))
        expected_material = wall.material
        earlier_cutters = []
        for c in (item for item in crossings if item.wall is wall):
            opening = revised.by_guid(c.guid)
            if (opening.is_a() != 'IfcOpeningElement' or opening.PredefinedType != 'OPENING'
                or opening.Name != c.row['mark'] or opening.Tag != c.row['mark']
                or len(opening.VoidsElements) != 1 or opening.VoidsElements[0].RelatingBuildingElement != revised_wall
                or opening.HasFillings or opening.ContainedInStructure
                or opening.ObjectPlacement.PlacementRelTo != revised_wall.ObjectPlacement):
                raise ValueError('Saved opening mark, placement or IFC void relationship differs')
            props = element.get_psets(opening).get(PSET, {})
            expected_props = c.properties(unit)
            expected_gap = expected_props.pop('ClearancePerSide')
            if (any(props.get(k) != v for k, v in expected_props.items())
                    or not math.isclose(props.get('ClearancePerSide', -1), expected_gap, rel_tol=1e-12)):
                raise ValueError('Saved opening service or clearance basis differs')
            definitions = list(opening.IsDefinedBy)
            if len(definitions) != 1 or tuple(definitions[0].RelatedObjects) != (opening,):
                raise ValueError('Opening properties must belong to this opening')
            clearance = [p for p in definitions[0].RelatingPropertyDefinition.HasProperties if p.Name == 'ClearancePerSide']
            if (len(clearance) != 1 or clearance[0].Unit is not None
                    or not clearance[0].NominalValue.is_a('IfcLengthMeasure')):
                raise ValueError('Opening clearance must be a length in the project units')
            expected_roots.update((c.guid, opening.VoidsElements[0].GlobalId, definitions[0].GlobalId,
                                   definitions[0].RelatingPropertyDefinition.GlobalId))
            cutter, checks = verify_cut(wall, after, native.by_guid(c.guid), native.by_guid(c.service.GlobalId),
                                        c.section, unit, c.gap)
            if any(cutter.min_gap(old, .001) <= 1e-7 for old in earlier_cutters):
                raise ValueError('Requested openings touch or overlap')
            earlier_cutters.append(cutter)
            # Test each new reservation against the material remaining after earlier cuts.
            if not math.isclose((expected_material ^ cutter).volume(), checks['removed_m3'], rel_tol=1e-7, abs_tol=1e-11):
                raise ValueError('Requested openings overlap in the wall')
            expected_material = expected_material - cutter
            results[c.row['mark']] = checks
        discrepancy = (expected_material - after).volume() + (after - expected_material).volume()
        cut_volume = wall.material.volume() - expected_material.volume()
        if not math.isfinite(discrepancy) or discrepancy > max(1e-10, .0005*cut_volume):
            raise ValueError('Saved wall material differs from the requested subtraction')
    if extra != expected_roots:
        raise ValueError('Unexpected IFC objects or relationships in the revision')
    return results


def schedule_text(crossings):
    import io
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=SCHEDULE, lineterminator='\n')
    writer.writeheader()
    writer.writerows(c.schedule() for c in crossings)
    return stream.getvalue()


def issue_paths(source, requests, out):
    source, requests, out = (Path(p).resolve() for p in (source, requests, out))
    if not all(workspace.allowed(p) and p.is_file() for p in (source, requests)) or not workspace.intake_output(out):
        raise ValueError('Select project inputs and a host project output directory')
    if any(out == p or out in p.parents for p in (source, requests)):
        raise ValueError('Output must be separate from the issued sources')
    return source, requests, out


def _check_issue(source, requests, out, *, create_sheets, autocad=None):
    source, requests, out = issue_paths(source, requests, out)
    pins = dict(source_ifc=file_hash(source), requests_csv=file_hash(requests))
    original, walls, crossings, unit = load_issue(source, requests)
    target = out/'revised.ifc'
    revised = open_drawing_model(target)
    checks = check_model(original, revised, walls, crossings, unit)
    schedule = out/'openings.csv'
    expected = schedule_text(crossings)
    if create_sheets:
        schedule.write_bytes(expected.encode('utf-8'))
    if schedule.read_bytes() != expected.encode('utf-8'):
        raise ValueError('Opening schedule differs from the issued crossings')
    sheets = []
    for index, (wid, wall) in enumerate(walls.items(), 1):
        sheet = f'wall-{index:02d}'
        spec = elevation(wall, [c for c in crossings if c.wall is wall], sheet)
        recipe = out/(sheet+'.json')
        if create_sheets:
            recipe.write_text(json.dumps(spec, indent=2), encoding='utf-8')
            drawing_document.run(recipe, out/sheet, autocad=autocad)
        if json.loads(recipe.read_text(encoding='utf-8')) != spec:
            raise ValueError('Wall elevation differs from the source model and issued crossings')
        sheet_check = drawing_document.verify(recipe, out/sheet)
        sheets.append(dict(host_guid=wid, directory=sheet, **sheet_check))
    if pins != dict(source_ifc=file_hash(source), requests_csv=file_hash(requests)):
        raise ValueError('Issued files changed during verification')
    report = dict(schema='bsa.ifc-service-openings/1', inputs=pins, revised_ifc_sha256=file_hash(target),
                  schedule_sha256=file_hash(schedule), schema_errors=0, original_records_preserved=True,
                  openings=checks, sheets=sheets, pending=PENDING, design_accepted=False)
    receipt = out/'coordination.json'
    if create_sheets:
        receipt.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    elif json.loads(receipt.read_text(encoding='utf-8')) != report:
        raise ValueError('Coordination receipt differs from the reopened issue')
    return report


def inspect(source, requests, out):
    return _check_issue(source, requests, out, create_sheets=False)


def run(source, requests, out, *, autocad=None):
    source, requests, out = issue_paths(source, requests, out)
    if out.exists():
        raise ValueError('Choose a fresh output directory')
    pins = file_hash(source), file_hash(requests)
    model, _, crossings, unit = load_issue(source, requests)
    for c in crossings:
        add_opening(model, c, unit)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Inherit the project ACL so the project owner can read a sandbox-authored issue.
    staged = out.parent/('.bsa-openings-'+uuid.uuid4().hex)
    staged.mkdir()
    try:
        model.write(str(staged/'revised.ifc'))
        report = _check_issue(source, requests, staged, create_sheets=True, autocad=autocad)
        if pins != (file_hash(source), file_hash(requests)):
            raise ValueError('Issued files changed during authoring')
        staged.rename(out)
    finally:
        if staged.exists():
            shutil.rmtree(staged)
    return report
