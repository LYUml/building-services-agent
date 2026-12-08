"""Review HVAC placement interchange files without executing the producer."""
import json
import math
from pathlib import Path

from . import workspace
from .source_refs import file_hash


PRODUCER_COMMIT = '7ece1f83fb8e3de0dde3bfb565f825edca978a3f'
METRES_PER_FOOT = 0.3048
GROUPS = {'SupplyDiffusers': 'SupplyDiffuser', 'ReturnDiffusers': 'ReturnDiffuser', 'VAVUnits': 'VAV'}
CATEGORIES = {'SupplyDiffuser': 'OST_DuctTerminal', 'ReturnDiffuser': 'OST_DuctTerminal', 'VAV': 'OST_MechanicalEquipment'}
TERMINAL_CLASSIFICATIONS = {'SupplyDiffuser': 'SupplyAir', 'ReturnDiffuser': 'ReturnAir'}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON field {key!r}')
        result[key] = value
    return result


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_object)


def label(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError('Expected a nonempty unpadded identity')
    return value


def array(value):
    if not isinstance(value, list):
        raise ValueError('Expected a JSON array')
    return value


def number(value):
    if type(value) not in (int, float):
        raise ValueError('Expected a finite numeric coordinate or tolerance')
    try:
        converted = float(value)
    except OverflowError as error:
        raise ValueError('Expected a finite numeric coordinate or tolerance') from error
    if not math.isfinite(converted):
        raise ValueError('Expected a finite numeric coordinate or tolerance')
    return converted


def positive_id(value):
    if type(value) is not int or value < 1:
        raise ValueError('Expected a positive Revit element ID')
    return value


def xyz_m(row):
    return [number(row[axis]) * METRES_PER_FOOT for axis in 'XYZ']


def floor_index(export):
    from shapely.geometry import Polygon

    by_name, by_id = {}, set()
    for row in array(export['Floors']):
        name, floor_id = label(row['FloorName']), positive_id(row['FloorId'])
        if name.casefold() in by_name or floor_id in by_id:
            raise ValueError(f'Ambiguous floor export identity: {name!r} or ID {floor_id}')
        by_id.add(floor_id)
        rings, bad = [], []
        for index, boundary in enumerate(array(row['FloorBoundaries'])):
            points = [xyz_m(point)[:2] for point in array(boundary['Points'])]
            polygon = Polygon(points) if len({tuple(point) for point in points}) >= 3 else None
            if polygon is None or not polygon.is_valid or not math.isfinite(polygon.area) or polygon.area <= 0:
                bad.append(index)
            else:
                rings.append((index, polygon))
        height = row.get('HeightToNextFloor')
        by_name[name.casefold()] = dict(name=name, source_floor_id=floor_id,
                                        elevation_m=number(row['Elevation']) * METRES_PER_FOOT,
                                        height_to_next_floor_m=number(height) * METRES_PER_FOOT if height is not None else None,
                                        rings=rings, invalid_boundary_indices=bad)
    if not by_name:
        raise ValueError('At least one exported floor required')
    return by_name


def inspect(export, placement, tolerance):
    from shapely.geometry import Point

    project = label(export['ProjectName'])
    if project != label(placement['ProjectName']):
        raise ValueError('Floor and placement exports are from different named projects')
    floors = floor_index(export)
    placements, floor_issues, seen = [], [], set()
    for planned in array(placement['Floors']):
        name = label(planned['FloorName'])
        if name.casefold() in seen:
            raise ValueError(f'Repeated plan floor: {name!r}')
        seen.add(name.casefold())
        floor = floors.get(name.casefold())
        if floor is None or floor['name'] != name:
            floor_issues.append(dict(floor=name, status='fail', reason='no_exact_exported_floor'))
        unknown = sorted(set(planned) - {'FloorName', *GROUPS})
        if unknown:
            floor_issues.append(dict(floor=name, status='pending', fields=unknown, reason='unrecognized_plan_floor_fields'))
        for group, role in GROUPS.items():
            if planned.get(group) is None:
                floor_issues.append(dict(floor=name, status='pending', group=group, reason='placement_group_unspecified'))
                continue
            for index, item in enumerate(array(planned[group])):
                point = xyz_m(item)
                floor_elevation_m = number(item['FloorElevation']) * METRES_PER_FOOT
                notes = item.get('Notes')
                if notes is not None and not isinstance(notes, str):
                    raise ValueError('Placement Notes must be text or null')
                result = dict(source_index=index, source_group=group, role=role, floor=name,
                              point_m=point, declared_floor_elevation_m=floor_elevation_m, notes=notes,
                              status='pass', xy_boundary_candidates=[])
                if (item['ComponentType'] != role or item['FloorName'] != name
                        or floor is None or floor['name'] != name):
                    result.update(status='fail', reason='component_role_or_floor_mismatch')
                elif abs(floor['elevation_m'] - floor_elevation_m) > tolerance:
                    result.update(status='fail', reason='declared_level_elevation_mismatch')
                else:
                    result['source_floor_id'] = floor['source_floor_id']
                    result['offset_from_level_m'] = point[2] - floor['elevation_m']
                    xy = Point(point[:2])
                    near = [i for i, poly in floor['rings'] if poly.boundary.distance(xy) <= tolerance]
                    inside = [i for i, poly in floor['rings'] if poly.contains(xy)]
                    result['xy_boundary_candidates'] = sorted(set(inside + near))
                    if floor['invalid_boundary_indices'] or not floor['rings']:
                        result.update(status='pending', reason='missing_or_invalid_floor_outline',
                                      invalid_boundary_indices=floor['invalid_boundary_indices'])
                    elif near or len(inside) > 1:
                        result.update(status='pending', reason='boundary_or_unclassified_overlap')
                    elif not inside:
                        result.update(status='fail', reason='outside_floor_outline')
                placements.append(result)
    by_point = {}
    for row in placements:
        by_point.setdefault(tuple(row['point_m']), []).append(row)
    for duplicates in by_point.values():
        if len(duplicates) > 1:
            for row in duplicates:
                if row['status'] != 'fail':
                    row.update(status='fail', reason='duplicate_placement_point')
    states = {row['status'] for row in [*placements, *floor_issues]}
    status = 'fail' if 'fail' in states else 'pending' if not placements or 'pending' in states else 'pass'
    return dict(project=project, status=status, floors=[{k: v for k, v in row.items() if k != 'rings'} for row in floors.values()],
                unplanned_floors=[row['name'] for key, row in floors.items() if key not in seen],
                placements=placements, floor_issues=floor_issues)


def rehearse(report, mapping, model_sha256, tolerance):
    """Translate a checked plan using explicitly sourced, current host identities."""
    if (set(mapping) != {'model_sha256', 'basis', 'coordinate_frame', 'levels', 'types'}
            or mapping['model_sha256'] != model_sha256
            or mapping['coordinate_frame'] != 'revit_internal_origin'):
        raise ValueError('Native mapping must bind the saved model and internal origin')
    label(mapping['basis'])
    levels, ids = {}, set()
    for level in array(mapping['levels']):
        name, eid = label(level['name']), positive_id(level['id'])
        if name.casefold() in levels or eid in ids:
            raise ValueError('Ambiguous native level identity')
        levels[name.casefold()] = level
        ids.add(eid)
    types = mapping['types']
    if set(types) != {row['role'] for row in report['placements']}:
        raise ValueError('Explicit native type for each proposed role required')
    for role, item in types.items():
        eid = positive_id(item['id'])
        if (item['category'] != CATEGORIES[role] or item['placement_type'] not in ('OneLevelBased','RehearsedLevelPoint') or eid in ids):
            raise ValueError(f'Unverified, hosted, reused or wrong-category native type for {role}')
        label(item['family'])
        label(item['type'])
        if role in TERMINAL_CLASSIFICATIONS and item.get('connector_classifications') != [TERMINAL_CLASSIFICATIONS[role]]:
            raise ValueError(f'Native air-terminal connector classification is unclear or incorrect for {role}')
        ids.add(eid)
    elements = []
    for row in report['placements']:
        level = levels.get(row['floor'].casefold())
        if (level is None or level['name'] != row['floor']
                or abs(number(level['elevation_m']) - row['declared_floor_elevation_m']) > tolerance):
            raise ValueError(f"Exact native level name and elevation required for {row['floor']}")
        elements.append(dict(kind='family_instance', type_id=types[row['role']]['id'], level_id=level['id'],
                             point=[round(number(value * 1000), 9) for value in row['point_m']], coordinate_mode='absolute'))
    return dict(units='mm', dry_run=True, elements=elements)


def run(floor_export, placement, output, tolerance_m, *, model=None, mapping=None):
    from shapely import __version__ as shapely_version

    tolerance_m = number(tolerance_m)
    if tolerance_m <= 0:
        raise ValueError('Positive placement review tolerance in metres required')
    if (model is None) != (mapping is None):
        raise ValueError('Provide both a saved RVT and a sourced native mapping, or neither')
    sources = (floor_export, placement) if model is None else (floor_export, placement, model, mapping)
    paths = [Path(path).resolve() for path in sources]
    output = Path(output).resolve()
    if (not all(workspace.allowed(path) for path in paths) or not workspace.intake_output(output)
            or output.exists() or output in paths or output.suffix.lower() != '.json'):
        raise ValueError('Use selected project inputs and a fresh JSON output')
    pins = {str(path): file_hash(path) for path in paths}
    result = inspect(load(paths[0]), load(paths[1]), tolerance_m)
    result.update(producer_commit=PRODUCER_COMMIT, inputs=pins, tolerance_m=tolerance_m, input_length_unit='ft',
                  geometry_runtime=f'Shapely {shapely_version}',
                  native_reopen_pass=False, design_accepted=False)
    if model is not None:
        model_path, mapping_path = paths[2:]
        result['source_roles'] = {k:str(p) for k,p in zip(('floor','placement','model','mapping'),paths,strict=True)}
        if model_path.suffix.lower() != '.rvt':
            raise ValueError('Native mapping requires a saved RVT')
        from .revit_file_metadata import inspect as inspect_model
        metadata = inspect_model(model_path, engine_release=2027)
        result['model_metadata'] = metadata
        if result['status'] == 'pass':
            try:
                if (metadata['revit_version'] != 2027 or metadata['workshared'] is not False
                        or metadata['single_user_cloud_model'] is not False):
                    raise ValueError('Handoff requires a standalone saved Revit 2027 project copy')
                request = rehearse(result, load(mapping_path), pins[str(model_path)], tolerance_m)
                result['horizun_rehearsal'] = dict(request, target_document=str(model_path))
            except (KeyError, TypeError, ValueError) as error:
                result.update(status='pending', native_mapping_issue=str(error))
    if any(file_hash(path) != pins[str(path)] for path in paths):
        raise ValueError('Placement review inputs changed')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    return result
