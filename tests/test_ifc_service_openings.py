import csv
import importlib.util
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ENGINES = all(importlib.util.find_spec(p) for p in ('ifcopenshell', 'manifold3d', 'textalloc', 'pypdf'))


@unittest.skipUnless(ENGINES, 'IFC opening, drawing and label extras required')
class ServiceOpeningTests(unittest.TestCase):
    def setUp(self):
        from bsa import ifc_openings
        self.adapter = ifc_openings
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        selected = patch.dict(os.environ, BSA_PROJECT_ROOT=str(self.root))
        selected.start()
        self.addCleanup(selected.stop)
        self.generate = runpy.run_path(str(ROOT/'examples/ifc-openings/make_example.py'))['make_example']

    def issue(self, **options):
        path = self.root/'issue'
        self.generate(path, **options)
        return path/'source.ifc', path/'requests.csv', self.root/'delivery'

    def test_reopen_metre_and_millimetre_schedules(self):
        import ifcopenshell
        import ezdxf
        for suffix, mm in [('metric', True), ('si', False)]:
            with self.subTest(suffix=suffix):
                path = self.root/suffix
                self.generate(path, millimetres=mm, rotation=-47)
                args = (path/'source.ifc', path/'requests.csv', path/'output')
                report = self.adapter.run(*args)
                self.assertEqual(report, self.adapter.inspect(*args))
                with (args[-1]/'openings.csv').open(newline='') as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual([float(r['width_mm']) for r in rows], [600, 230])
                self.assertEqual([float(r['centre_height_mm']) for r in rows], [2140, 1460])
                self.assertAlmostEqual(report['openings']['BW-02']['measured_clearance_mm'], 25, places=2)
                revised = ifcopenshell.open(str(args[-1]/'revised.ifc'))
                self.assertEqual(len(revised.by_type('IfcRelVoidsElement')), 3)
                drawing = ezdxf.readfile(args[-1]/'wall-01/Drawing.dxf')
                hole = list(drawing.modelspace().query('CIRCLE[layer=="OPENINGS"]'))[0]
                self.assertAlmostEqual(hole.dxf.radius, 115)
                self.assertEqual(hole.get_xdata('BSA_DRAWING')[0].value, rows[1]['opening_guid'])
                with self.assertRaisesRegex(ValueError, 'fresh'):
                    self.adapter.run(*args)

    def test_missing_aperture_and_modified_schedule_fail_replay(self):
        import ifcopenshell
        source, requests, out = self.issue()
        self.adapter.run(source, requests, out)
        csv_path = out/'openings.csv'
        original = csv_path.read_bytes()
        csv_path.write_bytes(original.replace(b'1530.0', b'1350.0'))
        with self.assertRaisesRegex(ValueError, 'schedule'):
            self.adapter.inspect(source, requests, out)
        csv_path.write_bytes(original)
        model = ifcopenshell.open(str(out/'revised.ifc'))
        opening = next(o for o in model.by_type('IfcOpeningElement') if o.Name == 'BW-02')
        model.remove(opening.VoidsElements[0])
        model.write(str(out/'revised.ifc'))
        with self.assertRaises(ValueError):
            self.adapter.inspect(source, requests, out)

    def test_edge_or_existing_hole_returns_no_issue(self):
        for directory, station in [('edge', .09), ('existing', .445)]:
            with self.subTest(station=station):
                parent = self.root/directory
                self.generate(parent, stations=(2.5, station), heights=(2.1, 1.04))
                with self.assertRaises(ValueError):
                    self.adapter.run(parent/'source.ifc', parent/'requests.csv', parent/'out')
                self.assertFalse((parent/'out').exists())

    def test_oblique_service_is_rejected(self):
        import ifcopenshell
        import ifcopenshell.api as api
        import ifcopenshell.util.placement as placement
        import numpy as np
        source, requests, out = self.issue(millimetres=False, rotation=0)
        model = ifcopenshell.open(str(source))
        duct = model.by_type('IfcDuctSegment')[0]
        matrix = placement.get_local_placement(duct.ObjectPlacement)
        theta = .12
        matrix[:3,:3] = matrix[:3,:3] @ np.array([[np.cos(theta),0,np.sin(theta)],[0,1,0],[-np.sin(theta),0,np.cos(theta)]])
        api.run('geometry.edit_object_placement', model, product=duct, matrix=matrix)
        model.write(str(source))
        with self.assertRaisesRegex(ValueError, 'normally'):
            self.adapter.run(source, requests, out)
        self.assertFalse(out.exists())

    def test_overlapping_requests_are_rejected(self):
        source, requests, out = self.issue(stations=(2., 2.1), heights=(2.,2.))
        with self.assertRaises(ValueError):
            self.adapter.run(source, requests, out)
        self.assertFalse(out.exists())

    def test_project_library_geometry_keeps_millimetre_scale_and_library_records(self):
        import ifcopenshell
        import ifcopenshell.api as api
        source, requests, out = self.issue()
        model = ifcopenshell.open(str(source))
        library = api.run('root.create_entity', model, ifc_class='IfcProjectLibrary', name='Catalogue')
        api.run('project.assign_declaration', model, definitions=[library], relating_context=model.by_type('IfcProject')[0])
        model.write(str(source))
        report = self.adapter.run(source, requests, out)
        self.assertAlmostEqual(report['openings']['BW-01']['removed_m3'], .6*.38*.23)
        saved = ifcopenshell.open(str(out/'revised.ifc'))
        self.assertEqual(saved.by_guid(library.GlobalId).Name, 'Catalogue')
        self.assertTrue(report['original_records_preserved'])

    @unittest.skipUnless(importlib.util.find_spec('ifctester'), 'Optional IDS extra')
    def test_issued_ids_requires_each_mark_even_if_another_opening_passes(self):
        import ifcopenshell
        import ifcopenshell.api as api
        from bsa import ifc_opening_ids
        source, requests, out = self.issue()
        self.adapter.run(source, requests, out)
        result = ifc_opening_ids.run(source, requests, out, self.root/'passed-ids')
        self.assertTrue(result['calculated_checks_pass'])
        self.assertEqual(result['requirements_checked'], 14)
        saved = ifcopenshell.open(str(out/'revised.ifc'))
        hole = next(o for o in saved.by_type('IfcOpeningElement') if o.Name=='BW-02')
        api.run('feature.remove_feature', saved, feature=hole)
        saved.write(str(out/'revised.ifc'))
        failed = ifc_opening_ids.run(source, requests, out, self.root/'failed-ids')
        self.assertFalse(failed['calculated_checks_pass'])

    @unittest.skipUnless((ROOT/'adapters/web-ifc/node_modules/web-ifc').is_dir(), 'Optional web-ifc runtime')
    def test_independent_web_ifc_catches_displaced_equal_area_cut(self):
        import ifcopenshell
        import ifcopenshell.api as api
        import ifcopenshell.util.placement as placement
        source, requests, out = self.issue(millimetres=False, rotation=0)
        self.adapter.run(source, requests, out)
        check = runpy.run_path(str(ROOT/'adapters/web-ifc/check_openings.py'))['check']
        self.assertEqual(len(check(source, requests, out, 'node', .5)['sections']), 3)
        model = ifcopenshell.open(str(out/'revised.ifc'))
        hole = next(o for o in model.by_type('IfcOpeningElement') if o.Name=='BW-02')
        matrix = placement.get_local_placement(hole.ObjectPlacement)
        matrix[0,3] += .08
        api.run('geometry.edit_object_placement', model, product=hole, matrix=matrix)
        model.write(str(out/'revised.ifc'))
        with self.assertRaisesRegex(ValueError, 'Independent wall section differs'):
            check(source, requests, out, 'node', .5)

    @unittest.skipUnless(importlib.util.find_spec('mcp'), 'MCP extra required')
    def test_real_stdio_author_and_inspect(self):
        import asyncio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.issue()

        async def trial():
            params = StdioServerParameters(command=sys.executable, args=['-m', 'bsa.mcp_server'],
                                          cwd=str(ROOT), env=dict(os.environ))
            args = dict(source='issue/source.ifc', requests='issue/requests.csv', out='delivery')
            async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
                await session.initialize()
                for tool in ('bsa_author_ifc_openings', 'bsa_inspect_ifc_openings'):
                    result = await session.call_tool(tool, args)
                    self.assertFalse(result.isError, str(result))
                    self.assertEqual(len(result.structuredContent['openings']), 2)
                for override in [dict(source='../elsewhere.ifc'), dict(autocad='unexpected.exe')]:
                    response = await session.call_tool('bsa_author_ifc_openings', args | override)
                    self.assertTrue(response.isError)
        asyncio.run(trial())
