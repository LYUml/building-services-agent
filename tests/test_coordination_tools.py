import copy
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from bsa.coordination_tools import catalogue, providers
from bsa.revit_terminal_link import pair_check

ROOT=Path(__file__).resolve().parents[1]


class CoordinationTests(unittest.TestCase):
    def test_drawing_upstreams_cover_the_reference_list_and_link_existing_evidence(self):
        from bsa.drawing_upstreams import catalogue as references
        rows=references()
        names={r["repository"].lower() for r in rows}
        self.assertEqual(len(names),len(rows))
        surveyed=json.loads((ROOT/"docs/research/reuse-candidates-2026-11-09.json").read_text())
        self.assertTrue({r["repo"].lower() for r in surveyed}<=names)
        for row in rows:
            with self.subTest(repository=row["repository"]):
                self.assertTrue(row["evidence"].startswith("https://") or (ROOT/row["evidence"]).is_file())
                if row["status"]=="callable":
                    self.assertTrue(row["entry"])

    def test_source_maintenance_matches_the_published_ledger(self):
        from bsa.drawing_upstreams import catalogue as references

        rows = references()
        audit = (ROOT / "docs/research/DRAWING_UPSTREAM_AUDIT.md").read_text(encoding="utf-8")
        counts = dict(re.findall(r"^\| `([a-z_]+)` \| (\d+) \|", audit, re.MULTILINE))
        self.assertEqual({key: int(value) for key, value in counts.items()},
                         Counter(row["source_boundary"] for row in rows))
        ledger = {line.split("](", 1)[0][3:]: line for line in audit.splitlines() if line.startswith("| [")}
        self.assertEqual(set(ledger), {row["repository"] for row in rows})
        for row in rows:
            with self.subTest(repository=row["repository"]):
                source = row["source_evidence"]
                href = source if source.startswith("https://") else "../../" + source
                self.assertTrue(source.startswith("https://") or (ROOT / source).is_file())
                label = row["source_boundary"].replace("_", " ")
                self.assertIn(f"[{label}]({href})", ledger[row["repository"]])
                if row["source_boundary"] == "vendored_source":
                    path = ROOT / source
                    manifest = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(manifest["repository"], row["url"])
                    self.assertTrue(all((path.parent / part).is_file() for part in manifest["files"]))

    def test_terminal_title_matches_native_sheet_scale(self):
        from bsa.spatial_terminal_native import check_title_scale
        report={'settings':str(ROOT/'examples/moosas-transform/terminal-sheet-title.json')}
        check_title_scale(report,{'scale_denominator':50})
        with self.assertRaisesRegex(ValueError,'title scale'):
            check_title_scale(report,{'scale_denominator':100})

    def test_catalogue_and_registered_providers(self):
        from bsa.providers import get_provider
        from bsa.mcp_worker import resolve
        rows=providers()
        self.assertEqual(len(rows),len({r['id'] for r in rows}))
        self.assertTrue({'moosas.surface-room-recognition','wntr.ifc-steady','ifcopenshell.bim-authoring'}<={r['id'] for r in rows})
        for row in rows:self.assertEqual(row['payload'],get_provider(row['id']).PAYLOAD)
        self.assertIn('bsa_connect_revit_terminal',{row['mcp'] for row in catalogue()})
        self.assertIsNotNone(resolve('bsa.ifc_opening_sections.check'))

    def test_geometric_touch_does_not_pass_as_a_native_connection(self):
        point=[12.,0.,10.];end=[12.,0.,160.]
        near=dict(id=1,domain='hvac',shape='rectangular',width=400.,height=100.,origin=[12.,0.,20.],is_connected=True)
        a=dict(element_id=8,unique_id='terminal',placement=dict(point=point),mep=dict(connectors=[dict(near,connected_to=[9])]))
        b=dict(element_id=9,unique_id='duct',mep=dict(connectors=[dict(near,connected_to=[8]),dict(near,id=2,origin=end,is_connected=False,connected_to=[])]))
        self.assertTrue(pair_check(a,b,point,end,.1)['native_connection_pass'])
        for field,value in [('connected_to',[17]),('width',390.),('is_connected',False),('origin',[12.,0.,21.])]:
            with self.subTest(field=field):
                wrong=copy.deepcopy(b);wrong['mep']['connectors'][0][field]=value
                with self.assertRaises(ValueError):pair_check(a,wrong,point,end,.1)

    @unittest.skipUnless(os.environ.get('BSA_TEST_CADQUERY'),'Host CadQuery runtime required')
    def test_fitting_cli_reopens_editable_dimensions_and_rejects_altered_profile(self):
        import ezdxf
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as d:
            out=Path(d)/'details';source=ROOT/'benchmarks/fitting-detail/source.json'
            def cli(action):
                return subprocess.run([sys.executable,'-m','bsa.cli','coordination','fitting',action,str(source),
                    '--out',str(out),'--cadquery-python',os.environ['BSA_TEST_CADQUERY']],capture_output=True,text=True)
            made=cli('run');self.assertEqual(made.returncode,0,made.stderr)
            self.assertAlmostEqual(json.loads(made.stdout)['sections']['TR-12']['taper_mm'],360.,places=4)
            self.assertEqual(cli('verify').returncode,0)
            path=out/'sheet-TR-12/Drawing.dxf';saved=ezdxf.readfile(path)
            self.assertEqual(len(saved.modelspace().query('DIMENSION')),5)
            saved.modelspace().query('CIRCLE')[0].dxf.radius+=10
            saved.saveas(path);self.assertNotEqual(cli('verify').returncode,0)
