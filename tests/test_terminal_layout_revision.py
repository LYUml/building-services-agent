import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import ezdxf
from bsa.cli import digest
from bsa.terminal_layout_revision import run
from bsa.duct_sheet import snapshot
from bsa.native_cad import DEFAULT_EXE
from tests import test_air_terminal_drawing as fixtures


class TerminalLayoutRevisionTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.TerminalDrawingTests();f.setUp();self.layers=f.layers
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.old=dict(f.allocation,load=dict(supply_flow_L_s=200),turndown=.4)
        self.new=copy.deepcopy(self.old);self.new['terminals'][0]['center_m']=[3,1]
        self.new['terminals'][0]['maximum_flow_L_s']=110;self.new['terminals'][1]['maximum_flow_L_s']=90
        labels={}
        for t in self.old['terminals']:
            x, y = t['center_m']
            e=f.doc.modelspace().add_text(t['id'],dxfattribs=dict(insert=[x+.18,y+.16,0],height=.1))
            labels[t['id']]=dict(handle=e.dxf.handle,expected_text=t['id'])
        self.unrelated=f.doc.modelspace().add_text('Unrelated source note',dxfattribs=dict(insert=[4,4,0],height=.1)).dxf.handle
        f.doc.saveas(self.root/'source.dxf')
        binding=dict(f.binding,source_sha256=digest(self.root/'source.dxf'))
        self.settings=dict(layers=f.layers,labels=labels,basis='Synthetic scoped terminal revision')
        for name,data in [('old.json',self.old),('new.json',self.new),('ducts.json',dict(tree=f.tree)),('binding.json',binding),('settings.json',self.settings)]:
            (self.root/name).write_text(json.dumps(data))

    def execute(self):return run(*(self.root/name for name in ('source.dxf','old.json','new.json','ducts.json','binding.json','settings.json','output')))

    def delivery_fixture(self, *, wrong_flow=False, verify_flow=True):
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        model = doc.modelspace()
        binding_path = self.root / 'binding.json'
        binding = json.loads(binding_path.read_bytes())
        project_path = self.root / 'ducts.json'
        project = json.loads(project_path.read_bytes())
        chart_layers = ['FLOW', 'DUCT-TABLE']
        for layer in chart_layers:
            doc.layers.new(layer)
        node_positions = {'R': [0, 0, 0]}
        for index, (sid, entry) in enumerate(binding['sections'].items()):
            x, y, _ = entry['to_m']
            node_positions[entry['to_node']] = entry['to_m']
            line = next(entity for entity in model.query('LINE[layer=="duct"]') if tuple(entity.dxf.end) == (x, y, 0))
            entry['line_handle'] = line.dxf.handle
            flow = (200 if wrong_flow else 110) if sid == 'A' else 90
            model.add_text(f'{flow} L/s', dxfattribs=dict(insert=(.72, y * .52), height=.09, layer='FLOW'))
            entry['cells'] = []
            for column, value in enumerate([sid, '100.0', '400 x 300', '0.83', '0.040']):
                cell = model.add_text(value, dxfattribs=dict(insert=(3.35 + .83 * column, .65 - .23 * index),
                                                           height=.09, layer='DUCT-TABLE'))
                entry['cells'].append(dict(handle=cell.dxf.handle, expected_text=value))
        doc.saveas(source)
        binding.update(source_sha256=digest(source), basis='Synthetic original duct table and centreline bindings')
        binding_path.write_text(json.dumps(binding), encoding='utf-8')
        project.update(basis='Synthetic sizing parameters for development replay',
                       air=dict(density_kg_m3=1.2, viscosity_Pa_s=1.81e-5, roughness_m=.00009),
                       sections=[dict(id=sid, width_m=.4, height_m=.3,
                                      limits=dict(actual_velocity_m_s=4, friction_Pa_m=2, aspect_ratio=3))
                                 for sid in binding['sections']])
        project_path.write_text(json.dumps(project), encoding='utf-8')
        sheet = dict(source='Synthetic terminal delivery fixture', window_drawing_units=[-1, -2, 7, 5],
                     scale_denominator=50, reference_handle=binding['sections']['A']['line_handle'],
                     pdf_tolerance_mm=.2, required_window_handles=[self.unrelated],
                     text_line_clearance=dict(text_handles=[item['handle'] for item in self.settings['labels'].values()],
                                              line_layers=[self.layers['flex']]))
        native = dict(layers=[*self.layers.values(), '0', *chart_layers], sheet=sheet)
        if verify_flow:
            native['flow_labels'] = dict(
                source=dict(tree=project['tree'], nodes_m=node_positions, required_section_labels=['A', 'B'],
                            terminals=[dict(id='TA', maximum_flow_L_s=110), dict(id='TB', maximum_flow_L_s=90)]),
                binding=dict(centreline_layers=['duct'], label_layers=['FLOW'],
                             endpoint_tolerance_m=.002, label_tolerance_m=.25))
        (self.root / 'native.json').write_text(json.dumps(native), encoding='utf-8')
        return binding

    def preparation_input(self, *, grid=True):
        # These shared layer and grid dimensions come from the fixture's design,
        # independently of the saved handles and values read by preparation.
        spec = dict(basis='Synthetic issued node, label and table layout', layers=self.layers,
                    nodes_m={'R': [0, 0, 0], 'VA': [1, 1, 0], 'VB': [1, -1, 0]},
                    label_layer='0', label_tolerance_m=.3)
        if grid:
            spec['schedule'] = dict(layer='DUCT-TABLE', column_bounds_m=[3.2, 4, 4.8, 5.65, 6.5, 7],
                                    y_bounds_m=[.3, .8], row_tolerance_m=.04)
        (self.root / 'preparation.json').write_text(json.dumps(spec), encoding='utf-8')

    def invoke_preparation(self, *, grid=True):
        self.preparation_input(grid=grid)
        command = [sys.executable, '-m', 'bsa.cli', 'delivery', 'revise-terminal-layout', str(self.root / 'source.dxf')]
        for flag, file in (('old-allocation', 'old.json'), ('duct-project', 'ducts.json'),
                           ('prepare-bindings', 'preparation.json'), ('out', 'prepared-bindings')):
            command.extend(['--' + flag, str(self.root / file)])
        return subprocess.run(command, capture_output=True, text=True,
                              env={**os.environ, 'BSA_PROJECT_ROOT': str(self.root)}, timeout=30)

    def invoke_delivery(self, autocad=DEFAULT_EXE, *, prepared=False):
        command = [sys.executable, '-m', 'bsa.cli', 'delivery', 'revise-terminal-layout', str(self.root / 'source.dxf')]
        binding, settings = ('prepared-bindings/binding.json', 'prepared-bindings/revision-settings.json') if prepared else (
            'binding.json', 'settings.json')
        for flag, file in (('old-allocation', 'old.json'), ('new-allocation', 'new.json'), ('duct-project', 'ducts.json'),
                           ('binding', binding), ('settings', settings), ('native-settings', 'native.json'),
                           ('out', 'delivery')):
            command.extend(['--' + flag, str(self.root / file)])
        return subprocess.run([*command, '--autocad', str(autocad)], capture_output=True, text=True,
                              env={**os.environ, 'BSA_PROJECT_ROOT': str(self.root)}, timeout=180)

    def test_preparation_fills_all_handles_and_preserves_existing_bindings(self):
        expected_binding = self.delivery_fixture()
        sources = [self.root / name for name in ('source.dxf', 'binding.json', 'settings.json')]
        hashes = [digest(path) for path in sources]
        proc = self.invoke_preparation()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        output = self.root / 'prepared-bindings'
        binding = json.loads((output / result['binding']).read_bytes())
        settings = json.loads((output / result['settings']).read_bytes())
        self.assertEqual(binding['sections'], expected_binding['sections'])
        self.assertEqual(binding['source_sha256'], hashes[0])
        self.assertEqual(settings['labels'], self.settings['labels'])
        self.assertEqual((result['prefilled_handle_count'], result['required_handle_count']), (14, 14))
        saved_hash = digest(output / result['binding'])
        self.assertEqual(self.invoke_preparation().returncode, 2)
        self.assertEqual(digest(output / result['binding']), saved_hash)
        self.assertEqual([digest(path) for path in sources], hashes)

    def test_preparation_reports_names_and_table_ambiguity_without_emitting_bindings(self):
        self.delivery_fixture()
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        model = doc.modelspace()
        duplicate = model.add_text('TA', dxfattribs=dict(insert=(2.2, 1.1), height=.1)).dxf.handle
        other_cell = model.add_text('107.0', dxfattribs=dict(insert=(4.2, .66), layer='DUCT-TABLE')).dxf.handle
        doc.saveas(source)
        proc = self.invoke_preparation()
        self.assertEqual(proc.returncode, 2, proc.stderr)
        result = json.loads(proc.stdout)
        label, cell = result['terminal_labels']['TA'], result['schedule_cells']['A']['flow']
        self.assertEqual(label['reason'], 'terminal_id_repeated')
        self.assertIn(duplicate, [candidate['handle'] for candidate in label['candidates']])
        self.assertEqual(cell['reason'], 'multiple_matching_entities')
        self.assertIn(other_cell, [candidate['handle'] for candidate in cell['candidates']])
        self.assertEqual(list((self.root / 'prepared-bindings').iterdir()),
                         [self.root / 'prepared-bindings' / 'binding-review.json'])

    def test_preparation_keeps_schedule_pending_without_row_and_column_evidence(self):
        self.delivery_fixture()
        proc = self.invoke_preparation(grid=False)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result['prefilled_handle_count'], 4)
        self.assertEqual(result['schedule_cells']['A']['dimensions']['reason'], 'schedule_grid_requires_source_evidence')
        self.assertEqual([row['text'] for row in result['schedule_cells']['A']['section']['candidates']], ['A'])

    def test_preparation_rejects_an_exactly_overlaid_centreline(self):
        self.delivery_fixture()
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        duplicate = doc.modelspace().add_line((1, 1), (0, 0), dxfattribs=dict(layer='duct')).dxf.handle
        doc.saveas(source)
        proc = self.invoke_preparation()
        self.assertEqual(proc.returncode, 2, proc.stderr)
        result = json.loads(proc.stdout)
        line = result['centrelines']['A']
        self.assertEqual(line['reason'], 'multiple_matching_entities')
        self.assertEqual(len(line['candidates']), 2)
        self.assertIn(duplicate, [candidate['handle'] for candidate in line['candidates']])
        self.assertNotIn('binding', result)

    def test_preparation_records_source_line_order_for_the_existing_sheet_writer(self):
        self.delivery_fixture()
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        line = doc.modelspace().query('LINE[layer=="duct"]')[0]
        line.dxf.start, line.dxf.end = line.dxf.end, line.dxf.start
        doc.saveas(source)
        proc = self.invoke_preparation()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        binding = json.loads((self.root / 'prepared-bindings' / 'binding.json').read_bytes())
        self.assertEqual((binding['sections']['A']['from_node'], binding['sections']['A']['to_node']), ('VA', 'R'))

    def test_delivery_cli_rejects_stale_airflow_basis_before_native_execution(self):
        self.delivery_fixture()
        native_path = self.root / 'native.json'
        native = json.loads(native_path.read_bytes())
        for row in native['flow_labels']['source']['terminals']:
            row['maximum_flow_L_s'] = 100
        native_path.write_text(json.dumps(native), encoding='utf-8')
        proc = self.invoke_delivery(sys.executable)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('match the revised terminal demands', proc.stderr)
        self.assertFalse((self.root / 'delivery').exists())

    def test_delivery_cli_rejects_misconnected_flex_before_native_execution(self):
        binding = self.delivery_fixture(verify_flow=False)
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        doc.modelspace().query('LINE[layer=="flex"]')[0].dxf.end = (2, -1)
        doc.saveas(source)
        binding['source_sha256'] = digest(source)
        (self.root / 'binding.json').write_text(json.dumps(binding), encoding='utf-8')
        prep = self.invoke_preparation()
        self.assertEqual(prep.returncode, 2, prep.stderr)
        diagnostics = json.loads(prep.stdout)
        self.assertIn('unmatched lines at VAV VA', diagnostics['geometry_issue'])
        self.assertNotIn('binding', diagnostics)
        proc = self.invoke_delivery(sys.executable)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('flex', proc.stderr)
        self.assertFalse((self.root / 'delivery').exists())

    @unittest.skipUnless(os.environ.get('BSA_TEST_AUTOCAD') == '1' and DEFAULT_EXE.is_file(),
                         'requires explicit AutoCAD host')
    def test_delivery_cli_reopens_moved_and_untouched_routes_with_updated_schedule(self):
        from bsa.duct_sheet_native import run as publish_native

        binding = self.delivery_fixture()
        (self.root / 'new.json').write_text(json.dumps(self.new), encoding='utf-8-sig')
        original = self.root / 'source.dxf'
        baseline_spec = json.loads((self.root / 'native.json').read_bytes())
        baseline_spec.pop('flow_labels')
        baseline_spec['source_sha256'] = digest(original)
        baseline_settings = self.root / 'baseline-settings.json'
        baseline_settings.write_text(json.dumps(baseline_spec), encoding='utf-8')
        baseline = self.root / 'baseline'
        publish_native(original, baseline_settings, baseline, DEFAULT_EXE)
        shutil.copyfile(baseline / 'reopened' / 'source-export.dxf', original)
        original_sha = digest(original)
        original_doc = ezdxf.readfile(original)
        self.assertTrue(all(panel.dxf.hasattr('const_width') for panel in original_doc.modelspace().query('LWPOLYLINE')))
        before = snapshot(original_doc, for_write=True)
        prep = self.invoke_preparation()
        self.assertEqual(prep.returncode, 0, prep.stderr)
        proc = self.invoke_delivery(prepared=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        output = self.root / 'delivery'
        result = json.loads(proc.stdout)
        self.assertEqual(result, json.loads((output / 'terminal-delivery.json').read_bytes()))
        self.assertTrue(result['native_reopen_pass'])
        self.assertEqual(result['airflow_review']['status'], 'pass')
        self.assertEqual(result['plot_visual_review'], 'pending')
        self.assertEqual(result['changed_terminal_entity_count'], 3)
        for artifact in result['artifacts'].values():
            self.assertEqual(digest(output / artifact['path']), artifact['sha256'])
        checked = json.loads((output / result['artifacts']['terminal_connections']['path']).read_bytes())
        changed, unchanged = (group['routes'][0] for group in checked['groups'])
        self.assertEqual(changed['saved_terminal_endpoint_m'], [3, 1, 0])
        self.assertEqual(changed['saved_vav_endpoint_m'], [1, 1, 0])
        self.assertEqual(changed['terminal_endpoint_gap_m'], 0)
        self.assertEqual(unchanged['saved_terminal_endpoint_m'], [2, -1, 0])
        self.assertEqual(unchanged['saved_vav_endpoint_m'], [1, -1, 0])
        revised = snapshot(ezdxf.readfile(output / 'sheet' / 'Supply Air Distribution.dxf'))
        revision = json.loads((output / 'revision' / 'revision.json').read_bytes())
        changed_handles = set(revision['changes'][0]['handles'])
        changed_handles.update(cell['handle'] for section in binding['sections'].values() for cell in section['cells'])
        self.assertEqual(set(before), set(revised))
        self.assertTrue(all(before[handle] == revised[handle] for handle in before.keys() - changed_handles))
        self.assertEqual(digest(original), original_sha)
        reopened = ezdxf.readfile(output / result['artifacts']['reopened_dxf']['path'])
        self.assertEqual([entry.dxf.text for entry in reopened.modelspace().query('TEXT[layer=="DUCT-TABLE"]')][1::5],
                         ['110.0', '90.0'])

    @unittest.skipUnless(os.environ.get('BSA_TEST_AUTOCAD') == '1' and DEFAULT_EXE.is_file(),
                         'requires explicit AutoCAD host')
    def test_delivery_cli_blocks_plot_for_unit_total_on_reopened_local_branch(self):
        self.delivery_fixture(wrong_flow=True)
        proc = self.invoke_delivery()
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('unit_total_on_local_section', proc.stderr)
        output = self.root / 'delivery'
        self.assertTrue((output / 'native' / 'reopened' / 'source-export.dxf').is_file())
        report = json.loads((output / 'native' / 'airflow-review.json').read_bytes())
        self.assertEqual(report['status'], 'fail')
        self.assertFalse((output / 'native' / 'Supply Air Distribution.pdf').exists())
        self.assertFalse((output / 'terminal-delivery.json').exists())

    def test_saved_geometry_labels_and_routes_follow_new_centres_only(self):
        source=(self.root/'source.dxf').read_bytes();before=snapshot(ezdxf.readfile(self.root/'source.dxf'))
        r=self.execute();after=snapshot(ezdxf.readfile(self.root/'output/Supply Air Distribution.dxf'))
        self.assertEqual(len(r['changes']),1);self.assertEqual(r['changed_entity_count'],3)
        self.assertEqual(before[self.unrelated],after[self.unrelated]);self.assertEqual((self.root/'source.dxf').read_bytes(),source)
        self.assertAlmostEqual(r['new_correspondence']['maximum_plan_length_m'],2)
        self.assertEqual(r['new_correspondence']['groups'][0]['maximum_flow_L_s'],110)
        self.assertFalse(r['native_reopen_pass']);self.assertFalse(r['design_accepted'])
        with self.assertRaises(ValueError):self.execute()

    def test_missing_label_binding_source_hash_and_flow_drift_reject(self):
        original=copy.deepcopy(self.settings)
        self.settings['labels'].pop('TA');(self.root/'settings.json').write_text(json.dumps(self.settings))
        with self.assertRaisesRegex(ValueError,'Complete explicit'):self.execute()
        (self.root/'settings.json').write_text(json.dumps(original))
        bad=copy.deepcopy(self.new);bad['terminals'][0]['maximum_flow_L_s']=120;(self.root/'new.json').write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError,'conserve'):self.execute()
        (self.root/'new.json').write_text(json.dumps(self.new));(self.root/'source.dxf').write_bytes((self.root/'source.dxf').read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'binding hash'):self.execute()
        self.assertFalse((self.root/'output').exists())

    def test_reversed_flex_is_supported(self):
        doc=ezdxf.readfile(self.root/'source.dxf')
        for e in doc.modelspace():
            if e.dxf.layer==self.layers['flex']:e.dxf.start,e.dxf.end=e.dxf.end,e.dxf.start
        doc.saveas(self.root/'source.dxf');p=self.root/'binding.json';b=json.loads(p.read_text());b['source_sha256']=digest(self.root/'source.dxf');p.write_text(json.dumps(b))
        self.assertTrue(self.execute()['saved_dxf_correspondence'])

    @unittest.skipUnless(os.environ.get('BSA_TEST_AUTOCAD') == '1' and DEFAULT_EXE.is_file(),
                         'requires explicit AutoCAD host')
    def test_native_reopen_verifies_moved_terminal_connection(self):
        from bsa.air_terminal_drawing import inspect
        from bsa.cad_sheet import check_window_entities, plot
        from bsa.duct_sheet_native import run as publish_native
        from bsa.engine import ProjectError

        revision = self.execute()
        dxf = self.root / 'output/Supply Air Distribution.dxf'
        reference = revision['new_correspondence']['rigid_sections'][0]['handle']
        with self.assertRaisesRegex(ProjectError, 'TEXT handle .* exceed the plot window'):
            check_window_entities(ezdxf.readfile(dxf), [self.unrelated], [-1, -2, 5, 5])
        settings = self.root / 'native.json'
        settings.write_text(json.dumps(dict(
            source_sha256=revision['dxf_sha256'], layers=[*self.layers.values(), '0'],
            sheet=dict(source='Synthetic terminal layout fixture', window_drawing_units=[-1, -2, 7, 5],
                       scale_denominator=50, reference_handle=reference, pdf_tolerance_mm=.2,
                       required_window_handles=[self.unrelated],
                       text_line_clearance=dict(
                           text_handles=[row['handle'] for row in self.settings['labels'].values()],
                           line_layers=[self.layers['flex']])),
        )), encoding='utf-8')
        output = self.root / 'native'
        with patch('bsa.duct_sheet_native.plot', wraps=plot) as plotter:
            result = publish_native(dxf, settings, output, DEFAULT_EXE)
        self.assertEqual(plotter.call_args.args[1], (output/'reopened/source-export.dxf').resolve())
        self.assertTrue(result['native_reopen_pass'])
        self.assertEqual(result['plot']['estimated_window_bounds_checked_handles'], [self.unrelated])
        self.assertEqual(result['plot']['estimated_text_line_clearance'], dict(text_count=2, obstacle_line_count=2))
        self.assertEqual(result['plot_visual_review'], 'pending')
        project = json.loads((self.root / 'ducts.json').read_bytes())
        binding = json.loads((self.root / 'binding.json').read_bytes())
        reopened = ezdxf.readfile(output / 'reopened/source-export.dxf')
        checked = inspect(reopened, self.new, project['tree'], binding, self.layers)
        route = checked['groups'][0]['routes'][0]
        self.assertEqual(route['saved_vav_endpoint_m'], [1, 1, 0])
        self.assertEqual(route['saved_terminal_endpoint_m'], [3, 1, 0])
        self.assertEqual(route['terminal_endpoint_gap_m'], 0)

    def test_terminal_move_preserves_saved_flex_elevation_and_vav_endpoint(self):
        source = self.root / 'source.dxf'
        doc = ezdxf.readfile(source)
        symbol = doc.modelspace().query('LWPOLYLINE')[0]
        symbol.dxf.elevation = 6e-9
        flex = doc.modelspace().query('LINE[layer=="flex"]')[0]
        flex.dxf.end = (2 + 3e-9, 1, 6e-9)
        doc.saveas(source)
        path = self.root / 'binding.json'
        binding = json.loads(path.read_text())
        binding['source_sha256'] = digest(source)
        path.write_text(json.dumps(binding))

        checked = self.execute()
        before = checked['old_correspondence']['groups'][0]['routes'][0]
        after = checked['new_correspondence']['groups'][0]['routes'][0]
        self.assertEqual(after['saved_vav_endpoint_m'], before['saved_vav_endpoint_m'])
        self.assertEqual(after['saved_terminal_endpoint_m'], [3 + 3e-9, 1, 6e-9])
        self.assertEqual(after['saved_terminal_center_m'][2], 6e-9)

    def test_source_mutation_before_save_rejects(self):
        from bsa.air_terminal_drawing import inspect
        def mutate(*args):
            result=inspect(*args);p=self.root/'settings.json';p.write_text(p.read_text()+' ');return result
        with patch('bsa.terminal_layout_revision.inspect',side_effect=mutate),self.assertRaisesRegex(ValueError,'changed during'):
            self.execute()
        self.assertFalse((self.root/'output').exists())

    def test_source_mutation_during_saved_verification_publishes_nothing(self):
        from bsa.terminal_layout_revision import inspect

        checks = 0

        def mutate(*args):
            nonlocal checks
            checks += 1
            result = inspect(*args)
            if checks == 3:
                settings = self.root / 'settings.json'
                settings.write_text(settings.read_text() + ' ')
            return result

        with patch('bsa.terminal_layout_revision.inspect', side_effect=mutate):
            with self.assertRaisesRegex(ValueError, 'changed during saved verification'):
                self.execute()
        self.assertFalse((self.root / 'output').exists())
        self.assertEqual(list(self.root.glob('.terminal-revision-*')), [])
