import copy
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest

from bsa.revit_linked_fixtures import export


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "revit-linked-fixtures"
SOURCE = (EXAMPLE / "source.txt").read_bytes()


def fixture_data():
    return tuple(json.loads((EXAMPLE / name).read_text(encoding="utf-8"))
                 for name in ("inventory.json", "basis.json"))


def convert(inventory, basis):
    return export(inventory, basis, inventory_sha256="4" * 64, basis_sha256="5" * 64)


def test_only_verified_parent_is_merged_and_affine_transform_is_applied():
    inventory, basis = fixture_data()
    report = convert(inventory, basis)
    points = report["pontos_consumo"]
    assert [row["id"] for row in points] == ["link/a", "link/b", "link/c"]
    assert [row["xyz_mm"] for row in points] == [[100, 210, 1000], [100, 800, 1000], [100, 210, 4000]]
    assert points[0]["ids_agrupados"] == ["link/a", "link/handle"]
    assert points[1]["ambiente"] == points[0]["ambiente"] != points[2]["ambiente"]
    assert points[0]["accessory_evidence"][0]["classification_source_ref"] == "source.txt:3"
    assert report["bsa_evidence"]["status"] == "ready_for_handoff"


def test_cross_room_scope_and_multiple_room_candidates_remain_pending():
    inventory, basis = fixture_data()
    fixtures = inventory["links"][0]["fixtures"]
    fixtures[0]["room_candidates"] = ["lower", "upper"]
    fixtures[3]["room_candidates"] = ["upper"]
    fixtures[3]["level_unique_id"] = "L2"
    report = convert(inventory, basis)
    assert [row["reason"] for row in report["revisar"]] == [
        "missing_or_ambiguous_room", "accessory_parent_unconfirmed"]
    assert report["bsa_evidence"]["status"] == "pending"


def test_duplicate_occurrences_rejected_but_distinct_placements_preserved():
    inventory, basis = fixture_data()
    duplicate = copy.deepcopy(inventory["links"][0])
    duplicate["unique_id"] = "other"
    inventory["links"].append(duplicate)
    with pytest.raises(ValueError, match="same host transform"):
        convert(inventory, basis)
    duplicate["transform"]["origin_mm"][0] += 1000
    assert len(convert(inventory, basis)["pontos_consumo"]) == 6


def test_nonfinite_transform_is_rejected():
    inventory, basis = fixture_data()
    inventory["links"][0]["transform"]["axes"][0][1] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        convert(inventory, basis)


def test_native_capture_rejects_wrong_or_dirty_active_document_before_api(tmp_path):
    script = EXAMPLE.parents[1] / "scripts" / "revit_linked_fixture_inventory.py"
    capture = runpy.run_path(str(script))["inventory"]
    model = tmp_path / "host.rvt"
    model.write_bytes(b"synthetic model identity only")
    doc = SimpleNamespace(PathName=str(model), IsFamilyDocument=False, IsModified=True)
    with pytest.raises(ValueError, match="does not match"):
        capture(doc, str(tmp_path / "other.rvt"), ["link"])
    with pytest.raises(ValueError, match="unmodified"):
        capture(doc, str(model), ["link"])
    assert model.read_bytes() == b"synthetic model identity only"


def test_cli_pins_source_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[1] / "src"))
    inventory, basis = fixture_data()
    sources = [tmp_path / filename for filename in ("inventory.json", "basis.json", "source.txt")]
    for path, data in zip(sources, (inventory, basis)):
        path.write_text(json.dumps(data), encoding="utf-8")
    sources[2].write_bytes(SOURCE)
    output = tmp_path / "pontos_consumo.json"
    args = [sys.executable, "-m", "bsa.revit_linked_fixtures",
            "--inventory", str(sources[0]), "--basis", str(sources[1]),
            "--source", str(sources[2]), "--out", str(output)]
    def run():
        return subprocess.run(args, capture_output=True, text=True, check=False)

    assert run().returncode == 0
    before = output.read_bytes()
    assert len(json.loads(before)["pontos_consumo"]) == 3
    assert run().returncode == 2
    assert output.read_bytes() == before
    output.unlink()
    sources[2].write_bytes(b"changed classification source")
    assert run().returncode == 2
    assert not output.exists()
    sources[2].write_bytes(SOURCE)
    inventory["links"][0]["fixtures"][0]["room_candidates"] = []
    sources[0].write_text(json.dumps(inventory), encoding="utf-8")
    pending = run()
    assert pending.returncode == 2
    assert json.loads(pending.stdout)["revisar"]
    assert not output.exists()
