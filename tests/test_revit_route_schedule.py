"""Check schedule reconciliation with arbitrary native element and port IDs."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.verify_revit_route_schedule import reconcile_schedule, verify


def captured_parameter(raw, storage_type):
    return dict(exists=True, scope="instance", storage_type=storage_type, raw=raw)


def route():
    def port(cid, x, owner=None):
        return dict(id=cid, origin=[x, 0, 0], domain="piping", shape="round",
                    diameter=63.5, is_connected=owner is not None,
                    connected_to=[] if owner is None else [owner], flow_direction="Bidirectional")

    def row(owner, category, mark, ports):
        params = {"Mark": captured_parameter(mark, "String"),
                  "System Type": captured_parameter(90, "ElementId")}
        if category == "Pipes":
            params.update(Length=captured_parameter(1000 / 304.8, "Double"),
                          Diameter=captured_parameter(63.5 / 304.8, "Double"))
            params["Reference Level"] = captured_parameter(91, "ElementId")
        return dict(element_id=owner, unique_id=f"uid-{owner}", source_model="test",
                    source_kind="host", category=category, type_id=89, family="Family",
                    type="Type", level="Test Level", parameters=params, mep=dict(connectors=ports))

    return dict(document="test", coverage_complete=True, truncated=False, include_links=False,
                unreadable_total=0, rows=[
                    row(30, "Pipes", "P1", [port(10, 0), port(14, 1000, 60)]),
                    row(60, "Pipe Fittings", "F1", [port(7, 1000, 30), port(25, 1100)]),
                ])


class RevitRouteScheduleTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.baseline = self.save("before.json", route())
        self.saved = route()
        self.table = dict(
            schedule_id=123, name="Test pipes", include_links=False, truncated=False,
            body_rows=3, body_columns=3,
            federated_coverage=dict(coverage_complete=True,
                                    sources=[dict(source_kind="host", source_model="test")]),
            body=[["Mark", "Length (mm)", "Diameter (mm)"], ["", "", ""],
                  ["P1", "1000.0", "63.5"]],
        )

    def save(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def model(self):
        return verify(self.baseline, self.save("saved.json", self.saved), 0.01)

    def test_matches_native_schedule_and_preserves_fitting_ports(self):
        result = self.model()
        self.assertEqual(reconcile_schedule(self.save("table.json", self.table), result, 0.1)["matched_pipes"], 1)
        fitting, pipe = result["elements"]
        self.assertIsNone(fitting["centreline_length_mm"])
        self.assertAlmostEqual(pipe["centreline_length_mm"], 1000)
        self.assertEqual(fitting["ports"][7]["peer_owner"], 30)
        self.assertIsNone(fitting["ports"][25]["peer_owner"])

    def test_wrong_peer_with_unchanged_coordinates_fails(self):
        self.saved["rows"][0]["mep"]["connectors"][1]["connected_to"] = [40]
        with self.assertRaisesRegex(ValueError, "peer_owner changed"):
            self.model()

    def test_unreciprocated_baseline_is_not_accepted(self):
        port = self.saved["rows"][1]["mep"]["connectors"][0]
        port.update(is_connected=False, connected_to=[])
        self.baseline = self.save("before.json", self.saved)
        with self.assertRaisesRegex(ValueError, "Unresolved reciprocal port"):
            self.model()

    def test_native_chord_and_length_parameter_must_agree(self):
        self.saved["rows"][0]["parameters"]["Length"]["raw"] += 0.1
        with self.assertRaisesRegex(ValueError, "length does not reconcile"):
            self.model()

    def test_rejects_wrong_duplicate_or_missing_schedule_rows(self):
        result = self.model()
        for update, error in (
            ([["P1", "1000.2", "63.5"]], "length_mm differs"),
            ([["P1", "1000.0", "63.6"]], "diameter_mm differs"),
            ([["P1", "1000", "63.5"]] * 2, "duplicate"),
            ([], "omits"),
        ):
            with self.subTest(update=update):
                bad = copy.deepcopy(self.table)
                bad["body"][2:] = update
                bad["body_rows"] = len(bad["body"])
                with self.assertRaisesRegex(ValueError, error):
                    reconcile_schedule(self.save("bad-table.json", bad), result, 0.1)
