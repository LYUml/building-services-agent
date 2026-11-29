"""Red/green saved drawing replay with independent source-side flow and endpoints."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import ezdxf

from bsa.cli import digest
from bsa.duct_flow_labels import run
from bsa.workspace import ROOT


class DuctFlowLabelsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=ROOT / "runs")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.drawing = self.root / "supply.dxf"
        self.source = self.root / "basis.json"
        self.binding = self.root / "binding.json"
        self.nodes = {"unit": [0, 0, 0], "split": [2, 0, 0],
                      "left": [2, 2, 0], "right": [4, 0, 0]}
        self.edges = [dict(id="main", **{"from": "unit", "to": "split"}),
                      dict(id="A", **{"from": "split", "to": "left"}),
                      dict(id="B", **{"from": "split", "to": "right"})]
        self.source.write_text(json.dumps({
            "tree": {"root": "unit", "sections": self.edges,
                     "leaf_terminals": {"left": ["T1"], "right": ["T2"]},
                     "basis": "Independent specified inlet, branch ports and terminal demands"},
            "nodes_m": self.nodes,
            "terminals": [{"id": "T1", "maximum_flow_L_s": 123.456},
                          {"id": "T2", "maximum_flow_L_s": 276.544}],
        }))

    def replay(self, *, wrong_flow=False, wrong_peer=False, wrong_leader=False,
               ambiguous=False, no_arrow=False, classic=True, unbound=False):
        doc = ezdxf.new()
        doc.units = 4
        model = doc.modelspace()
        sections = {}
        labels = []
        for edge, (text, anchor) in zip(
            self.edges, (("400 L/s TOTAL", (0, 150)),
                         ("500×300 mm  /  400 L/s" if wrong_flow else "500×300 mm  /  123.5 L/s", (900, 1200)),
                         ("276.5 L/s", (2000 if ambiguous else 3000, 0)))
        ):
            sid = edge["id"]
            start, end = edge["from"], edge["to"]
            if wrong_peer and sid in ("A", "B"):
                end = "right" if sid == "A" else "left"
            line = model.add_line(*(tuple(1000 * v for v in self.nodes[key]) for key in (end, start)))
            label = model.add_text(text, dxfattribs={"insert": anchor, "layer": "FLOW"})
            entry = dict(section=None if sid == "main" else sid, text_handle=label.dxf.handle)
            if sid == "A":
                target = (3000, 0) if wrong_leader else (2000, 1000)
                if classic:
                    leader = model.add_leader([target, anchor], dxfattribs={
                        "annotation_type": 0, "annotation_handle": label.dxf.handle,
                        "has_arrowhead": int(not no_arrow),
                    })
                else:
                    leader = model.add_line(anchor, target)
                entry["leader_handle"] = leader.dxf.handle
            sections[sid] = line.dxf.handle
            if sid != "A" or not unbound:
                labels.append(entry)
        doc.saveas(self.drawing)
        self.binding.write_text(json.dumps(dict(
            drawing_sha256=digest(self.drawing), source_sha256=digest(self.source),
            endpoint_tolerance_m=0.002, label_tolerance_m=0.2,
            label_layers=["FLOW"], sections=sections, labels=labels)), encoding="utf-8")
        return run(self.drawing, self.source, self.binding)

    def test_corrected_and_unit_total_replays(self):
        self.assertEqual(self.replay()["status"], "pass")
        report = self.replay(wrong_flow=True)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["labels"][1]["reason"], "unit_total_on_local_section")
        self.assertEqual(self.replay(classic=False)["status"], "pass")

    def test_swapped_saved_endpoints_with_same_counts_and_total(self):
        report = self.replay(wrong_peer=True)
        self.assertEqual(report["status"], "fail")
        self.assertEqual([r["reason"] for r in report["sections"][1:]], ["wrong_section_endpoints"] * 2)

    def test_wrong_leader_and_ambiguous_placement(self):
        self.assertEqual(self.replay(wrong_leader=True)["labels"][1]["reason"], "label_attached_to_wrong_section")
        self.assertEqual(self.replay(ambiguous=True)["status"], "pending")
        self.assertEqual(self.replay(no_arrow=True)["status"], "pending")
        self.assertIn("unbound_flow_label", [r.get("reason") for r in self.replay(unbound=True)["labels"]])

    def test_total_at_inlet_takeoff_requires_unique_placement(self):
        self.replay()
        binding = json.loads(self.binding.read_text())
        drawing = ezdxf.readfile(self.drawing)
        total = drawing.entitydb[binding["labels"][0]["text_handle"]]
        for location, status, reason in (
            ((2000, 0), "pending", "ambiguous_total_at_inlet"),
            ((2000, 1000), "fail", "label_attached_to_wrong_section"),
            ((1000, 0), "pass", None),
        ):
            with self.subTest(location=location):
                total.set_placement(location)
                drawing.saveas(self.drawing)
                binding["drawing_sha256"] = digest(self.drawing)
                self.binding.write_text(json.dumps(binding))
                result = run(self.drawing, self.source, self.binding)
                row = next(r for r in result["labels"] if r["text_handle"] == total.dxf.handle)
                self.assertEqual((row["status"], row.get("reason")), (status, reason))

    def test_saved_leader_overrides_nearby_text_without_a_leader_binding(self):
        self.replay(wrong_leader=True)
        binding = json.loads(self.binding.read_text())
        entry = binding["labels"][1]
        del entry["leader_handle"]
        doc = ezdxf.readfile(self.drawing)
        label = doc.entitydb[entry["text_handle"]]
        label.dxf.insert = (2000, 1000)
        doc.saveas(self.drawing)
        binding["drawing_sha256"] = digest(self.drawing)
        self.binding.write_text(json.dumps(binding))
        result = run(self.drawing, self.source, self.binding)
        self.assertEqual(result["labels"][1].get("reason"), "label_attached_to_wrong_section")

        doc.modelspace().add_leader([(2000, 1000), (1900, 1200)], dxfattribs={
            "annotation_type": 0, "annotation_handle": label.dxf.handle,
        })
        doc.saveas(self.drawing)
        binding["drawing_sha256"] = digest(self.drawing)
        self.binding.write_text(json.dumps(binding))
        result = run(self.drawing, self.source, self.binding)
        self.assertEqual(result["labels"][1]["status"], "pending")

    def test_saved_mixed_units_and_unbound_hourly_label(self):
        self.replay()
        spec = json.loads(self.binding.read_text())
        doc = ezdxf.readfile(self.drawing)
        model = doc.modelspace()
        inlet, branch, other = [doc.entitydb[row["text_handle"]] for row in spec["labels"]]
        inlet.dxf.text = "0.400 m³/s TOTAL"
        branch.dxf.text = "500×300 mm / 444.4 m3/h"
        other.dxf.text = "0.2765 m^3/s"

        def verify_saved():
            doc.saveas(self.drawing)
            spec["drawing_sha256"] = digest(self.drawing)
            self.binding.write_text(json.dumps(spec))
            return run(self.drawing, self.source, self.binding)

        self.assertEqual(verify_saved()["status"], "pass")
        branch.dxf.text = "500×300 mm / 1440 m³/h"
        self.assertEqual(verify_saved()["labels"][1]["reason"], "unit_total_on_local_section")
        branch.dxf.text = "444.4 m3/h"
        model.add_text("990 m³/h", dxfattribs={"layer": "FLOW"})
        report = verify_saved()
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["labels"][-1]["reason"], "unbound_flow_label")

    def test_section_matching_rejects_duplicate_centrelines(self):
        self.replay(wrong_flow=True)
        spec = json.loads(self.binding.read_text())
        handles = spec.pop("sections")
        spec["centreline_layers"] = ["0"]
        self.binding.write_text(json.dumps(spec))
        result = run(self.drawing, self.source, self.binding)
        self.assertEqual(result["labels"][1]["reason"], "unit_total_on_local_section")
        self.assertEqual({s["id"]: s["line_handle"] for s in result["sections"]}, handles)
        doc = ezdxf.readfile(self.drawing)
        line = doc.entitydb[handles["A"]]
        duplicate = doc.modelspace().add_line(line.dxf.end, line.dxf.start)
        doc.saveas(self.drawing)
        spec["drawing_sha256"] = digest(self.drawing)
        self.binding.write_text(json.dumps(spec))
        result = run(self.drawing, self.source, self.binding)
        ambiguous = next(s for s in result["sections"] if s["id"] == "A")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(ambiguous["reason"], "ambiguous_saved_centrelines")
        self.assertCountEqual(ambiguous["candidate_line_handles"], [line.dxf.handle, duplicate.dxf.handle])

    def test_discover_label_targets_without_using_the_displayed_value(self):
        for options, status in [({}, "pass"), ({"wrong_flow": True}, "fail"),
                                ({"wrong_leader": True}, "fail"), ({"ambiguous": True}, "pending")]:
            with self.subTest(options=options):
                self.replay(**options)
                spec = json.loads(self.binding.read_text())
                spec["labels"] = "text_or_linked_leader"
                del spec["sections"]
                spec["centreline_layers"] = ["0"]
                self.binding.write_text(json.dumps(spec))
                report = run(self.drawing, self.source, self.binding)
                self.assertEqual(report["status"], status)
                self.assertEqual(len(report["labels"]), 3)
                if options.get("wrong_leader"):
                    misplaced = next(row for row in report["labels"] if row.get("leader_handle"))
                    self.assertEqual(misplaced["section"], "B")
                    self.assertEqual(misplaced["reason"], "section_flow_mismatch")

    def test_required_section_label_coverage_comes_from_the_source(self):
        self.replay()
        basis = json.loads(self.source.read_text())
        spec = json.loads(self.binding.read_text())
        spec["labels"] = "text_or_linked_leader"

        def check(required):
            basis["required_section_labels"] = required
            self.source.write_text(json.dumps(basis))
            spec["source_sha256"] = digest(self.source)
            self.binding.write_text(json.dumps(spec))
            return run(self.drawing, self.source, self.binding)

        self.assertEqual(check(["A", "B"])["status"], "pass")
        missing = check(["main", "A", "B"])
        self.assertEqual(missing["status"], "fail")
        self.assertEqual(missing["label_coverage"][0]["reason"], "required_local_label_missing")
        with self.assertRaisesRegex(ValueError, "source section"):
            check(["unlisted"])

    def test_inline_discovery_returns_a_replayable_input_binding(self):
        self.replay(wrong_flow=True)
        selection = dict(centreline_layers=["0"], label_layers=["FLOW"],
                         endpoint_tolerance_m=0.002, label_tolerance_m=0.2)
        inline = run(self.drawing, self.source, selection)
        self.assertEqual(inline["status"], "fail")
        self.binding.write_text(json.dumps(inline["replay_binding"]))
        replay = run(self.drawing, self.source, self.binding)
        self.assertEqual(replay["labels"], inline["labels"])
        self.assertEqual(replay["sections"], inline["sections"])
        self.source.write_text(self.source.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "hash differs"):
            run(self.drawing, self.source, self.binding)

    def test_native_publisher_inspects_reopened_drawing_before_plot(self):
        from unittest.mock import patch
        import shutil
        from bsa import duct_sheet_native

        self.replay()
        basis = json.loads(self.source.read_bytes())
        config = dict(source_sha256=digest(self.drawing), layers=["0", "FLOW"], sheet={},
                      flow_labels=dict(source=basis, binding=dict(centreline_layers=["0"],
                           label_layers=["FLOW"], endpoint_tolerance_m=0.002, label_tolerance_m=0.2)))
        settings = self.root / "settings.json"
        settings.write_text(json.dumps(config))
        out = self.root / "publication"
        def save(exe, drawing, script, log, timeout):
            (out / "Supply Air Distribution.dwg").touch()

        def reopen(dwg, folder, exe):
            folder.mkdir()
            path = folder / "saved.dxf"
            shutil.copyfile(self.drawing, path)
            return path

        # The fixture uses classic leaders outside the native comparator's generated subset.
        config["layers"] = ["FLOW"]
        basis["terminals"][0]["maximum_flow_L_s"] += 10
        settings.write_text(json.dumps(config))
        with patch.object(duct_sheet_native, "execute", save), patch.object(duct_sheet_native, "export_dwg", reopen), \
                patch.object(duct_sheet_native, "plot") as plotter:
            with self.assertRaisesRegex(ValueError, "Reopened duct airflow review fail"):
                duct_sheet_native.run(self.drawing, settings, out, Path(sys.executable))
            plotter.assert_not_called()
        receipt = json.loads((out / "airflow-review.json").read_bytes())
        self.assertIn(str(out / "reopened/saved.dxf"), receipt["inputs"])
        self.assertFalse((out / "native-sheet.json").exists())

    def test_source_prefix_checks_both_identity_and_flow_at_the_drawn_location(self):
        self.replay()
        binding = json.loads(self.binding.read_bytes())
        handle = binding["labels"][1]["text_handle"]
        binding["labels"] = "text_or_linked_leader"
        drawing = ezdxf.readfile(self.drawing)
        label = drawing.entitydb[handle]
        for value, status, reason in (
            ("A 123.5 L/s", "pass", None),
            ("B 123.5 L/s", "fail", "source_id_prefix_conflicts_with_target"),
            ("A 400 L/s", "fail", "unit_total_on_local_section"),
            ("UNKNOWN 123.5 L/s", "pending", "unsupported_label_text_or_position"),
        ):
            with self.subTest(value=value):
                label.dxf.text = value
                drawing.saveas(self.drawing)
                binding["drawing_sha256"] = digest(self.drawing)
                self.binding.write_text(json.dumps(binding))
                result = run(self.drawing, self.source, self.binding)
                row = next(r for r in result["labels"] if r["text_handle"] == handle)
                self.assertEqual((row["status"], row.get("reason")), (status, reason))

    def test_cli_and_changed_artifact(self):
        self.replay(wrong_flow=True)
        command = [sys.executable, "-m", "bsa.cli", "delivery", "verify-duct-flow-labels",
                   self.drawing, self.source, self.binding]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "fail")
        self.replay()
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["status"], "pass")
        self.drawing.write_bytes(self.drawing.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "hash differs"):
            run(self.drawing, self.source, self.binding)
