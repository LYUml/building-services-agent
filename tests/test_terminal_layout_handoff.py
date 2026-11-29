"""Native cross-revision replay with a separate CLI process for each operation."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import ezdxf

from bsa.duct_sheet_native import run as native_sheet
from bsa.native_cad import DEFAULT_EXE
from bsa.source_refs import file_hash, reference
from tests import test_terminal_layout_revision as fixtures


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf-8')
    return path


class Project:
    def __init__(self, root, *, existing=False):
        self.root = root
        if not existing:
            self.initialize()
        self.profile = root / 'preparation.json'
        self.duct_project = root / 'ducts.json'
        self.native = read(root / 'native.json')
        self.settings = root / 'native.json'

    def initialize(self):
        fixture = fixtures.TerminalLayoutRevisionTests()
        fixture.setUp()
        try:
            fixture.root = self.root
            # setUp creates the initial source files in a temporary directory.
            for name in ('source.dxf', 'old.json', 'new.json', 'ducts.json', 'binding.json', 'settings.json'):
                (self.root / name).write_bytes((Path(fixture.temp.name) / name).read_bytes())
            fixture.delivery_fixture(verify_flow=False)
            fixture.preparation_input()
        finally:
            fixture.doCleanups()

    def cli(self, source, **options):
        command = [sys.executable, '-m', 'bsa.cli', 'delivery', 'revise-terminal-layout', str(source)]
        for name, value in options.items():
            command.extend(['--' + name.replace('_', '-'), str(value)])
        started = time.perf_counter()
        result = subprocess.run(command, capture_output=True, text=True, timeout=120,
                                env={**os.environ, 'BSA_PROJECT_ROOT': str(self.root)})
        return result, time.perf_counter() - started

    def full_delivery(self, drawing, old, new, bindings, settings, output):
        return self.cli(drawing, old_allocation=old, new_allocation=new, duct_project=self.duct_project,
                        binding=bindings / 'binding.json', settings=bindings / 'revision-settings.json',
                        native_settings=settings, out=output, autocad=DEFAULT_EXE)

    def approve(self, out, preparation, interpretation, name, reviewer):
        receipt = out / 'terminal-delivery.json'
        approval = self.root / name
        proc = subprocess.run([sys.executable, '-m', 'bsa.cli', 'delivery', 'approve-terminal-handoff', str(receipt),
                               '--preparation', str(preparation / 'binding-review.json'), '--interpretation', str(interpretation),
                               '--reviewer', reviewer, '--out', str(approval)], capture_output=True, text=True, timeout=30,
                              env={**os.environ, 'BSA_PROJECT_ROOT': str(self.root)})
        if proc.returncode:
            raise AssertionError(proc.stderr)
        return approval

    def reseed_dwg(self, prior, target, *, swap_table_roles=False, new_flows=None, leaf_b_x=None):
        """Model a CAD editor reissuing the file with newly allocated handles."""
        doc = ezdxf.readfile(prior / 'native' / 'reopened' / 'source-export.dxf')
        model = doc.modelspace()
        for entity in list(model):
            if entity.dxf.layer == 'duct' or entity.dxftype() == 'TEXT':
                model.add_entity(entity.copy())
                model.delete_entity(entity)
        if swap_table_roles:
            first_row = sorted((e for e in model.query('TEXT[layer=="DUCT-TABLE"]') if abs(e.dxf.insert.y - .65) < .01),
                               key=lambda row: row.dxf.insert.x)
            first_row[1].dxf.insert, first_row[3].dxf.insert = first_row[3].dxf.insert, first_row[1].dxf.insert
        if new_flows is not None:
            callouts = sorted(model.query('TEXT[layer=="FLOW"]'), key=lambda row: -row.dxf.insert.y)
            for text, flow in zip(callouts, new_flows, strict=True):
                text.dxf.text = f'{flow} L/s'
        if leaf_b_x is not None:
            for entity in model:
                keys = {'duct': ('start', 'end'), 'vav': ('center',), 'flex': ('start', 'end')}.get(entity.dxf.layer, ())
                for key in keys:
                    if tuple(entity.dxf.get(key)) == (1, -1, 0):
                        entity.dxf.set(key, (leaf_b_x, -1, 0))
        dxf = self.root / (target + '.dxf')
        doc.saveas(dxf)
        settings = self.plot_settings(dxf, target + '-plot.json')
        spec = read(settings)
        spec['source_sha256'] = file_hash(dxf)
        baseline_settings = write(self.root / (target + '-source.json'), spec)
        output = self.root / target
        native_sheet(dxf, baseline_settings, output, DEFAULT_EXE)
        return output / 'Supply Air Distribution.dwg'

    def plot_settings(self, drawing, name):
        doc = ezdxf.readfile(drawing)
        spec = copy.deepcopy(self.native)
        spec['sheet'].pop('required_window_handles')
        spec['sheet'].pop('text_line_clearance')
        spec['sheet']['reference_handle'] = doc.modelspace().query('LINE[layer=="duct"]')[0].dxf.handle
        return write(self.root / name, spec)

    def handoff(self, drawing, old, fresh, approval, out):
        return self.cli(drawing, old_allocation=old, duct_project=self.duct_project, prepare_bindings=fresh,
                        resume_from=approval, autocad=DEFAULT_EXE, out=out)


@unittest.skipUnless(os.environ.get('BSA_TEST_AUTOCAD') == '1' and DEFAULT_EXE.is_file(),
                     'requires explicit AutoCAD host')
class TerminalHandoffTests(unittest.TestCase):
    def test_rematches_current_dwg_and_refuses_drift_or_wrong_approval(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project = Project(root)
            original = root / 'source.dxf'
            old, new = root / 'old.json', root / 'new.json'
            prepared, delivered = root / 'initial-bindings', root / 'initial-delivery'
            proc, _ = project.cli(original, old_allocation=old, duct_project=project.duct_project,
                                  prepare_bindings=project.profile, out=prepared)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, _ = project.full_delivery(original, old, new, prepared, project.settings, delivered)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            approval = project.approve(delivered, prepared, project.profile, 'accepted.json', 'Automated approval fixture')
            current = project.reseed_dwg(delivered, 'current-source', leaf_b_x=1.15)
            current_hash = file_hash(current)
            spec = read(project.profile)
            nodes = {'R': [0, 0, 0], 'VA': [1, 1, 0], 'VB': [1.15, -1, 0]}
            fresh = write(root / 'current-basis.json', dict(basis='Fresh independent port survey', nodes_m=nodes))
            out = root / 'handoff'
            proc, _ = project.handoff(current, new, fresh, approval, out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(file_hash(current), current_hash)
            self.assertEqual(set(read(out / 'interpretation.json')), set(spec))
            self.assertEqual(read(out / 'interpretation.json')['basis'], 'Fresh independent port survey')
            self.assertEqual(read(out / 'bindings' / 'binding-review.json')['prefilled_handle_count'], 14)
            saved = read(out / 'bindings' / 'binding.json')['sections']
            prior = read(prepared / 'binding.json')['sections']
            self.assertNotEqual(saved['A']['line_handle'], prior['A']['line_handle'])
            self.assertEqual(saved['A']['cells'][1]['expected_text'], '110.0')
            self.assertIn([1.15, -1, 0], [saved['B']['from_m'], saved['B']['to_m']])

            old_basis = write(root / 'previous-basis.json', dict(basis='Prior coordinates', nodes_m=spec['nodes_m']))
            wrong_nodes = root / 'wrong-nodes'
            proc, _ = project.handoff(current, new, old_basis, approval, wrong_nodes)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            stale_line = read(wrong_nodes / 'bindings' / 'binding-review.json')['centrelines']['B']
            self.assertEqual(stale_line['reason'], 'no_line_at_both_directed_section_endpoints')

            wrong = read(approval)
            with patch.dict(os.environ, {'BSA_PROJECT_ROOT': str(root)}):
                wrong['interpretation'] = reference(write(root / 'wrong-interpretation.json', spec))
            wrong_approval = write(root / 'wrong-approval.json', wrong)
            rejected = root / 'rejected'
            proc, _ = project.handoff(current, new, fresh, wrong_approval, rejected)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn('do not establish this interpretation', proc.stderr)
            self.assertFalse(rejected.exists())

            stale_demands = read(new)
            for terminal in stale_demands['terminals']:
                terminal['maximum_flow_L_s'] = 100
            stale_path = write(root / 'stale-demands.json', stale_demands)
            stale = root / 'stale'
            proc, _ = project.handoff(current, stale_path, fresh, approval, stale)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            comparison = read(stale / 'bindings' / 'binding-review.json')['schedule_cells']['A']['flow']
            self.assertEqual(comparison['expected_current_text'], '100.0')
            self.assertEqual(comparison['candidates'][0]['text'], '110.0')

            delivered_plot = delivered / 'native' / 'Supply Air Distribution.pdf'
            previous_pdf = delivered_plot.read_bytes()
            try:
                delivered_plot.write_bytes(previous_pdf + b' ')
                proc, _ = project.handoff(current, new, fresh, approval, root / 'altered-approval-result')
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn('differs from the accepted artifacts', proc.stderr)
            finally:
                delivered_plot.write_bytes(previous_pdf)

            drift = project.reseed_dwg(delivered, 'drifted-source', swap_table_roles=True, leaf_b_x=1.15)
            pending = root / 'pending'
            proc, _ = project.handoff(drift, new, fresh, approval, pending)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            report = read(pending / 'bindings' / 'binding-review.json')
            self.assertEqual(report['schedule_cells']['A']['flow']['reason'], 'saved_cell_differs_from_current_calculation')
            self.assertFalse((pending / 'bindings' / 'binding.json').exists())
