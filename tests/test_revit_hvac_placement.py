import copy
from importlib.util import find_spec
import json
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bsa.revit_hvac_placement import inspect, run
from bsa.source_refs import file_hash


def fixtures():
    def point(x, y, z):
        return dict(X=x, Y=y, Z=z)

    outline = [point(0, 0, 12), point(40, 0, 12), point(40, 40, 12), point(0, 40, 12)]
    floor = dict(FloorName='First', FloorId=101, Elevation=12, HeightToNextFloor=12,
                 FloorBoundaries=[dict(Points=outline)])
    export = dict(ProjectName='Development', Floors=[floor])
    placement_floor = dict(FloorName='First')
    for group, role, x, z in (('SupplyDiffusers', 'SupplyDiffuser', 10, 11),
                              ('ReturnDiffusers', 'ReturnDiffuser', 20, 11), ('VAVUnits', 'VAV', 30, 10)):
        placement_floor[group] = [dict(point(x, 10, z), ComponentType=role, FloorName='First',
                                       FloorElevation=12, Notes='Synthetic placement')]
    return export, dict(ProjectName='Development', Floors=[placement_floor])


@unittest.skipUnless(find_spec('shapely'), 'requires the spatial extra')
class RevitHvacPlacementTests(unittest.TestCase):
    def test_public_shapes_and_internal_feet(self):
        export, plan = fixtures()
        result = inspect(export, plan, .001)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual([row['role'] for row in result['placements']], ['SupplyDiffuser', 'ReturnDiffuser', 'VAV'])
        for actual, expected in zip(result['placements'][0]['point_m'], (3.048, 3.048, 3.3528), strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(result['placements'][0]['offset_from_level_m'], -.3048)
        self.assertEqual(result['placements'][2]['source_floor_id'], 101)

    def test_role_floor_level_and_out_of_outline_controls(self):
        export, plan = fixtures()
        row = plan['Floors'][0]
        row['SupplyDiffusers'][0]['ComponentType'] = 'ReturnDiffuser'
        row['ReturnDiffusers'][0]['FloorElevation'] = 12000
        row['VAVUnits'][0]['X'] = 41
        report = inspect(export, plan, .001)
        self.assertEqual(report['status'], 'fail')
        self.assertEqual([row['reason'] for row in report['placements']], [
            'component_role_or_floor_mismatch', 'declared_level_elevation_mismatch', 'outside_floor_outline'])

    def test_nested_ring_and_outline_edge_are_pending(self):
        export, plan = fixtures()
        export['Floors'][0]['FloorBoundaries'].append(dict(Points=[dict(X=x, Y=y, Z=12) for x, y in
                                                                 ((8, 8), (12, 8), (12, 12), (8, 12))]))
        plan['Floors'][0]['ReturnDiffusers'][0]['X'] = 0
        report = inspect(export, plan, .001)
        self.assertEqual(report['status'], 'pending')
        self.assertEqual(report['placements'][0]['xy_boundary_candidates'], [0, 1])
        self.assertEqual(report['placements'][1]['reason'], 'boundary_or_unclassified_overlap')

    def test_repeated_floor_and_unspecified_group(self):
        export, plan = fixtures()
        plan['Floors'][0]['VAVUnits'] = None
        self.assertEqual(inspect(export, plan, .001)['floor_issues'][0]['reason'], 'placement_group_unspecified')
        duplicate = copy.deepcopy(export['Floors'][0])
        duplicate.update(FloorName='FIRST', FloorId=102)
        export['Floors'].append(duplicate)
        with self.assertRaisesRegex(ValueError, 'Ambiguous floor export identity'):
            inspect(export, plan, .001)

    def test_host_roles_ids_and_saved_identity_control_rehearsal(self):
        export, plan = fixtures()
        metadata = dict(revit_version=2027, workshared=False, single_user_cloud_model=False)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.dict(os.environ, {'BSA_PROJECT_ROOT': str(root)}), patch('bsa.revit_file_metadata.inspect', return_value=metadata):
                model = root / 'model.rvt'
                model.write_bytes(b'test-only metadata stub')
                mapping = dict(model_sha256=file_hash(model), basis='Development host observation fixture',
                               coordinate_frame='revit_internal_origin', levels=[dict(id=7, name='First', elevation_m=3.6576)],
                               types={role: dict(id=i, family=role, type='Demo', placement_type='OneLevelBased', category=category,
                                                 connector_classifications=classifier)
                                      for i, role, category, classifier in (
                                          (10, 'SupplyDiffuser', 'OST_DuctTerminal', ['SupplyAir']),
                                          (11, 'ReturnDiffuser', 'OST_DuctTerminal', ['ReturnAir']),
                                          (12, 'VAV', 'OST_MechanicalEquipment', []))})
                for name, data in [('Floors.json', export), ('Placement.json', plan), ('mapping.json', mapping)]:
                    (root / name).write_text(json.dumps(data), encoding='utf-8')
                def execute(name):
                    return run(root / 'Floors.json', root / 'Placement.json', root / (name + '.json'), .001,
                               model=model, mapping=root / 'mapping.json')
                good = execute('good')
                self.assertFalse(good['native_reopen_pass'])
                self.assertEqual(good['horizun_rehearsal']['elements'][0]['point'], [3048.0, 3048.0, 3352.8])
                self.assertTrue(good['horizun_rehearsal']['dry_run'])
                mapping['types']['ReturnDiffuser']['connector_classifications'] = ['SupplyAir']
                (root / 'mapping.json').write_text(json.dumps(mapping), encoding='utf-8')
                bad = execute('bad')
                self.assertEqual(bad['status'], 'pending')
                self.assertIn('connector classification', bad['native_mapping_issue'])
                self.assertNotIn('horizun_rehearsal', bad)
                model.write_bytes(b'changed model')
                stale = execute('stale')
                self.assertIn('must bind the saved model', stale['native_mapping_issue'])

    def test_normal_cli_saves_pass_and_pending(self):
        export, plan = fixtures()
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            floor, proposed = root / 'floor.json', root / 'plan.json'
            floor.write_text(json.dumps(export), encoding='utf-8')
            for name, expected in [('green', 0), ('pending', 2)]:
                if expected:
                    plan['Floors'][0]['SupplyDiffusers'][0]['Y'] = 0
                proposed.write_text(json.dumps(plan), encoding='utf-8')
                output = root / (name + '.json')
                proc = subprocess.run([sys.executable, '-m', 'bsa.cli', 'revit-prepare-hvac-placement', str(floor), str(proposed),
                                       '--tolerance-m', '.001', '--out', str(output)], text=True, capture_output=True, timeout=40,
                                      env={**os.environ, 'BSA_PROJECT_ROOT': str(root)})
                self.assertEqual(proc.returncode, expected, proc.stderr)
                self.assertFalse(json.loads(output.read_text())['design_accepted'])
