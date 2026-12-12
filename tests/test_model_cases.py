"""Engineering controls independent of Autodesk seats and the public network."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsa import workspace
from bsa.knowledge import case_admission, case_quality, case_search, cases, case_samples
from bsa.knowledge.case_features import revit_features
from bsa.source_refs import file_hash


def inventory(tag, side=5000, flow=80, name="Office"):
    boundary = [[0, 0, 0], [side, 0, 0], [side, side, 0], [0, side, 0]]
    room = dict(uid=tag, number="101", name=name, level="Ground", area_m2=(side/1000)**2,
                height_mm=3000, loops_mm=[boundary])
    port = dict(id=1, system_type="SupplyAir", size_mm=[150], connector_type="End",
                xyz_mm=[800, 800, 2500], peers=[[2, 1]])
    terminal = dict(uid=tag+"-terminal", id=1, category="OST_DuctTerminal", point_mm=[800, 800, 2500],
                    flow_l_s=flow, family="Diffuser", type="Test", mark="01", ports=[port])
    duct = dict(uid=tag+"-duct", id=2, category="OST_DuctCurves", ports=[dict(port, peers=[[1, 1]])])
    return dict(rooms=[room], elements=[terminal, duct], sheets=[])


class ModelCases(unittest.TestCase):
    def setUp(self):
        root = workspace.ROOT / "runs"
        root.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(temp.cleanup)
        self.library = Path(temp.name)

    def case(self, directory, project=None, identity=None, content=None, **criteria):
        folder = self.library / directory
        source = folder / "source" / "fixture.json"
        source.parent.mkdir(parents=True)
        source.write_text(content or directory)
        data = inventory(identity or directory, **criteria)
        cases.publish(folder, project or directory, "local-authorized", "Synthetic control",
                      dict(files={source.name: file_hash(source)}), revit_features(data))
        return folder

    def test_no_same_project_alias_duplicate_or_ranking_leakage(self):
        target = self.case("target")
        self.case("changed", project="target")
        self.case("exact", content="target")
        self.case("renamed", identity="target")
        self.case("candidate", name="Büro")
        self.case("duplicate", content="candidate")
        result = case_search.find(self.library, target, "101", scope="supply")
        self.assertEqual([x["case"] for x in result["matches"]], ["candidate"])
        self.assertEqual({x["reason"] for x in result["excluded"]},
                         {"project_key", "source_bytes", "shared_room_identity", "duplicate_source"})
        self.assertFalse(result["design_accepted"])

    def test_ambiguous_missing_and_outside_terminals(self):
        for mutation in ("overlap", "hole", "above", "area"):
            with self.subTest(mutation=mutation):
                data = inventory("a")
                room = data["rooms"][0]
                if mutation == "overlap":
                    data["rooms"].append(dict(room, uid="other"))
                elif mutation == "hole":
                    room["loops_mm"].append([[500,500,0], [500,1500,0], [1500,1500,0], [1500,500,0]])
                    room["area_m2"] -= 1
                elif mutation == "above":
                    data["elements"][0]["point_mm"][2] = 4000
                else:
                    room["area_m2"] += 1
                self.assertEqual(revit_features(data)["counts"]["unassigned"], 1)

    def test_one_sided_separated_and_native_tap(self):
        data = inventory("a")
        peer = data["elements"][1]["ports"][0]
        peer["xyz_mm"] = [900, 800, 2500]
        self.assertEqual(revit_features(data)["counts"]["groups"], 2)
        peer["connector_type"] = "Curve"
        self.assertEqual(revit_features(data)["network"]["edges"][0]["contact"], "native_curve_tap")
        peer["peers"] = []
        self.assertEqual(revit_features(data)["counts"]["port_pairs"], 0)

    def test_exceptions_keep_ambiguous_and_submillimetre_misses_unassigned(self):
        for point, expected in ((None, "no_insertion_point"), ([0, 200, 2200], "on_boundary"),
                                ([-1, 200, 2200], "outside_footprints"),
                                ([250, 300, 3000.04], "outside_height"),
                                ([250, 300, 2500], "overlapping_prisms")):
            data = inventory("A")
            data["elements"][0]["point_mm"] = point
            if expected == "overlapping_prisms":
                data["rooms"].append(dict(data["rooms"][0], uid="B"))
            self.assertEqual(revit_features(data)["counts"]["unassigned"], 1)
            record, = case_quality.native_exceptions(data, {"A-terminal"})
            self.assertEqual(record["reason"], expected)
            if expected == "outside_height":
                self.assertEqual(record["candidates"][0]["vertical_gap_mm"], .04)
            if expected == "overlapping_prisms":
                self.assertEqual(len(record["candidates"]), 2)

    def test_rejects_unknown_flow_and_out_of_range_even_if_same_name(self):
        target = self.case("target")
        self.case("big", side=10000)
        self.case("absent", flow=None)
        self.case("zero", flow=0)
        self.case("other-use", name="Corridor")
        report = case_search.find(self.library, target, "target", scope="supply")
        self.assertEqual(report["status"], "no_eligible_reference")
        self.assertEqual(report["rejected"], dict(other_use=1, area_outside_filter=1, missing_evidence=2))
        with self.assertRaises(ValueError):
            case_search.find(self.library, target, "target", max_area_ratio=float("nan"))

    def test_ranking_and_page_trace(self):
        target = self.case("target", name="办公室")
        self.case("close", side=5100)
        self.case("far", side=7000)
        best = case_search.find(self.library, target, "101", limit=1)["matches"][0]
        self.assertEqual(best["case"], "close")
        uid = best["reference"]["examples"][0]["uid"]
        page = cases.inspect(self.library / "close", section="edges", uid=uid)
        self.assertEqual(page["records"][0]["owners"], ["close-terminal", "close-duct"])
        self.assertEqual(cases.inspect(target, offset=1)["records"], [])

    def test_stale_files_stop_search(self):
        target = self.case("target")
        reference = self.case("source")
        for part in ("source/fixture.json", "network.json", "rooms.json"):
            with self.subTest(part=part):
                file = reference / part
                content = file.read_bytes()
                file.write_bytes(content + b" ")
                with self.assertRaisesRegex(ValueError, "Stale"):
                    case_search.find(self.library, target, "101")
                file.write_bytes(content)

    def test_scope_requires_replay_even_for_connected_supplies(self):
        target = self.case("target")
        other = self.case("other")
        self.assertEqual(case_search.find(self.library, target, "101", scope="supply")["eligible"], 1)
        self.assertEqual(case_search.find(self.library, target, "101", scope="reviewed")["eligible"], 0)
        # A status field in an otherwise valid room record is never an admission.
        data = json.loads((other / "rooms.json").read_text())
        data["rooms"][0]["review"] = {"status": "pass"}
        (other / "rooms.json").write_text(json.dumps(data))
        receipt = json.loads((other / "case.json").read_text())
        receipt["data_sha256"]["rooms.json"] = file_hash(other / "rooms.json")
        (other / "case.json").write_text(json.dumps(receipt))
        self.assertEqual(case_search.find(self.library, target, "101", scope="reviewed")["eligible"], 0)

    def test_admission_needs_full_coverage_pressure_and_a_pass(self):
        brief = self.library / "brief.json"
        for key in ("complete_supply_coverage", "require_pressure"):
            spec = dict(complete_supply_coverage=True, require_pressure=True)
            spec[key] = False
            brief.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "coverage"):
                case_admission.assess(brief, self.library)
        for status in ("fail", "pending"):
            with patch.object(case_admission, "assess", return_value=({"status":status}, None, None, None)):
                result = case_admission.admit(self.library, brief, self.library/"new", "test", "Synthetic")
            self.assertFalse(result["published"])
            self.assertFalse((self.library/"new").exists())

    def test_unauthorized_download_and_source_rejected(self):
        with patch.object(case_samples, "urlopen") as get:
            with self.assertRaises(ValueError):
                case_samples.sample("https://example.org/test", self.library / "unused")
            get.assert_not_called()
        with self.assertRaises(ValueError):
            cases.extract("unknown.rvt", self.library / "unused", "example", "unknown", "")
        self.assertFalse((self.library / "unused").exists())

    def test_pinned_sample_retry_and_project_attribution(self):
        out = self.library / "new"
        with patch.object(case_samples, "urlopen", return_value=io.BytesIO(b"wrong")):
            with self.assertRaisesRegex(ValueError, "pinned"):
                case_samples.sample("clinic-hvac", out)
        self.assertFalse(out.exists())
        a = self.case("architect", name="KORIDOR")
        b = self.case("mechanical", name="Corridor")
        pins = {key: ("clinic", "Medical-Dental Clinic/fake.ifc", file_hash(folder / "source/fixture.json"))
                for key, folder in (("architect", a), ("mechanical", b))}
        with patch.dict(case_samples.SAMPLES, pins):
            self.assertIn("buildingSMART International", cases.verify(b)["attribution"])
            result = case_search.find(self.library, a, "101")
            self.assertEqual(result["use"], "corridor")
            self.assertIn(dict(case="mechanical", reason="sample_family"), result["excluded"])
            with patch.object(case_samples, "urlopen", return_value=io.BytesIO(b"mechanical")), \
                    patch("bsa.knowledge.case_features.ifc_features", side_effect=ValueError("broken mesh")):
                with self.assertRaisesRegex(ValueError, "broken mesh"):
                    case_samples.sample("mechanical", out)
            self.assertFalse(out.exists())
            with patch.object(case_samples, "urlopen", return_value=io.BytesIO(b"mechanical")), \
                    patch("bsa.knowledge.case_features.ifc_features", return_value=revit_features(inventory("a"))):
                receipt = case_samples.sample("mechanical", out)
            self.assertEqual(Path(receipt["receipt"]), out / "case.json")
            self.assertEqual(json.loads((out / "case.json").read_text(encoding="utf-8"))["rights"], "CC-BY-4.0")
