import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bsa.hydro_estimate import VENDOR, estimate


class HydroEstimateTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name)
        env = patch.dict(os.environ, BSA_PROJECT_ROOT=str(root))
        env.start()
        self.addCleanup(env.stop)
        self.inventory = root / "pontos_consumo.json"
        self.config = root / "config_projeto.json"
        self.catalogue = VENDOR / "pecas_br.json"
        self.fixtures = {"ambientes": [{"nome": "Suite A"}], "pontos_consumo": [
            {"id": 81, "ambiente": "Kitchen", "tipo_peca": "pia", "peso": 0.7, "pressao_min_kpa": 5},
            {"id": 82, "ambiente": "Bath", "tipo_peca": "lavatorio", "peso": 0.3, "pressao_min_kpa": 5}]}
        self.settings = {
            "projeto": {"nome": "Synthetic two-room control"},
            "ocupacao": {"regex_dormitorio": "suite", "pessoas_por_dormitorio": 2, "consumo_per_capita_l_dia": 150},
            "reservacao": {"tipo": "superior", "dias_reserva": 2, "volumes_comerciais_l": [500, 750]},
            "agua_fria": {"coef_C": 0.3, "velocidade_max_ms": 2, "diametro_min_ramal_mm": 20,
                          "diametros_comerciais_mm": [15, 20, 25]},
            "hidrometro": {"modelos": [{"nome": "Control", "dn_mm": 20, "q_max_m3h": 1.5}]}}

    def write_inputs(self):
        self.inventory.write_text(json.dumps(self.fixtures), encoding="utf-8")
        self.config.write_text(json.dumps(self.settings), encoding="utf-8")

    def calculate(self):
        self.write_inputs()
        return estimate(self.inventory, self.config, self.catalogue, "synthetic control")

    def test_actual_cli(self):
        self.write_inputs()
        before = self.inventory.read_bytes(), self.config.read_bytes()
        run = subprocess.run([sys.executable, "-m", "bsa.cli", "hydro-cold-water", str(self.inventory),
                              str(self.config), "--catalogue", str(self.catalogue), "--basis", "test brief"],
                             check=True, capture_output=True, text=True)
        result = json.loads(run.stdout)["estimate"]
        self.assertEqual(result["ocupacao"]["moradores"], 2)
        self.assertEqual(result["agua_fria"]["vazao_projeto_ls"], 0.3)
        self.assertEqual(result["agua_fria"]["vazao_projeto_m3h"], 1.08)
        self.assertEqual(result["agua_fria"]["diametro_ramal_mm"], 20)
        self.assertEqual(result["reservacao"]["volume_necessario_l"], 600)
        self.assertEqual(result["reservacao"]["volume_adotado_l"], 750)
        self.assertEqual([b["vazao_ls"] for b in result["sub_ramais"]], [0.164, 0.251])
        self.assertEqual(before, (self.inventory.read_bytes(), self.config.read_bytes()))

    def test_reject_catalogue_fallbacks(self):
        for group, key, value, error in [
                ("reservacao", "volumes_comerciais_l", [500], "tank"),
                ("hidrometro", "modelos", [{"nome": "Small", "dn_mm": 20, "q_max_m3h": 1.0799}], "meter"),
                ("agua_fria", "diametros_comerciais_mm", [15], "diameter"),
                ("agua_fria", "velocidade_max_ms", 0.1, "diameter")]:
            with self.subTest(group=group, key=key), patch.dict(self.settings[group], {key: value}):
                with self.assertRaisesRegex(ValueError, error):
                    self.calculate()

    def test_linked_project_handoff(self):
        from bsa.revit_linked_fixtures import main as export
        sample = Path(__file__).resolve().parents[1] / "examples/revit-linked-fixtures"
        self.write_inputs()
        self.inventory.unlink()
        basis = sample / "basis.json"
        self.assertEqual(export(["--inventory", str(sample / "inventory.json"), "--basis", str(basis),
                                 "--source", str(sample / "source.txt"), "--out", str(self.inventory)]), 0)
        self.settings["ocupacao"]["habitantes"] = 2
        self.config.write_text(json.dumps(self.settings))
        result = estimate(self.inventory, self.config, basis, "Synthetic linked model")["estimate"]
        self.assertEqual(result["agua_fria"]["n_pontos"], 3)
        self.assertEqual(result["agua_fria"]["vazao_projeto_ls"], 0.285)
        self.assertEqual(len(result["sub_ramais"]), 2)
        changed = self.inventory.with_name("changed-basis.json")
        changed.write_bytes(basis.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "original reviewed"):
            estimate(self.inventory, self.config, changed, "Synthetic linked model")
        self.settings["agua_fria"]["coef_C"] = 0.4
        self.config.write_text(json.dumps(self.settings))
        with self.assertRaisesRegex(ValueError, "coefficient"):
            estimate(self.inventory, self.config, basis, "Synthetic linked model")

    def test_cross_room_complement(self):
        self.settings["pecas_complementares"] = [{"tipo": "pia", "ambiente": "New kitchen"}]
        with self.assertRaisesRegex(ValueError, "room-level"):
            self.calculate()

    def test_unresolved_and_duplicate_fixture(self):
        with patch.dict(self.fixtures, {"revisar": ["unclassified fixture"]}):
            with self.assertRaisesRegex(ValueError, "unresolved"):
                self.calculate()
        self.fixtures["pontos_consumo"][1]["id"] = 81
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.calculate()
