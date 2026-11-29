"""Run the pinned Hydro residential cold-water estimate on reviewed project data."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory

from .workspace import allowed

VENDOR = Path(__file__).resolve().with_name("hydro_vendor")


def positive(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"Expected a positive finite number for {field}")
    return value


def load(path):
    if not allowed(path):
        raise ValueError(f"Input must be within the selected workspace: {path}")
    raw = Path(path).read_bytes()
    return json.loads(raw.decode("utf-8-sig")), sha256(raw).hexdigest()


def inputs(inventory, config, types):
    fixtures = inventory["pontos_consumo"]
    summary = inventory.get("resumo", {})
    if (not fixtures or inventory.get("revisar") or summary.get("pontos_a_revisar")
            or summary.get("pontos_identificados", len(fixtures)) != len(fixtures)):
        raise ValueError("Empty, unresolved or inconsistent fixture inventory")
    observed = Counter()
    ids = set()
    for point in fixtures:
        identity = point["id"]
        if identity is None or identity == "" or identity in ids:
            raise ValueError("Missing or duplicate fixture identity")
        ids.add(identity)
        kind, room = point["tipo_peca"], point["ambiente"]
        if kind not in types or not room.strip():
            raise ValueError("Unknown fixture type or missing room")
        for key in ("peso", "pressao_min_kpa"):
            if positive(point[key], key) != types[kind][key]:
                raise ValueError(f"Fixture {identity} disagrees with reviewed catalogue: {key}")
        observed[kind, room] += 1
    required = Counter()
    for item in config.get("pecas_complementares", []):
        qty = item.get("quantidade", 1)
        if type(qty) is not int or qty <= 0 or not item["ambiente"].strip():
            raise ValueError("Complementary fixtures require a room and positive integer count")
        for key in ("peso", "pressao_min_kpa"):
            positive(types[item["tipo"]][key], key)
        required[item["tipo"], item["ambiente"]] += qty
    af, rv, oc = config["agua_fria"], config["reservacao"], config["ocupacao"]
    for key in ("coef_C", "velocidade_max_ms", "diametro_min_ramal_mm"):
        positive(af[key], key)
    for key, entries in (("diameters", af["diametros_comerciais_mm"]),
                         ("tank volumes", rv["volumes_comerciais_l"]),
                         ("meters", [m["q_max_m3h"] for m in config["hidrometro"]["modelos"]])):
        if not entries:
            raise ValueError(f"Empty catalogue: {key}")
        for value in entries:
            positive(value, key)
    for meter in config["hidrometro"]["modelos"]:
        positive(meter["dn_mm"], "meter bore")
    positive(oc["consumo_per_capita_l_dia"], "daily consumption")
    for key in ("habitantes", "moradores_override", "pessoas_por_dormitorio"):
        if oc.get(key) is not None and (type(oc[key]) is not int or oc[key] < 1):
            raise ValueError(f"Invalid occupancy: {key}")
    positive(rv["dias_reserva"], "storage duration")
    fire = rv.get("reserva_incendio_l", 0)
    if type(fire) not in (int, float) or not math.isfinite(fire) or fire < 0:
        raise ValueError("Invalid reserve volume")
    if rv["tipo"] not in ("superior", "inferior_superior"):
        raise ValueError("Unknown tank arrangement")
    return observed | required


def verify(result, expected, af):
    fixtures = result["pontos_consumo"]
    if Counter((p["tipo_peca"], p["ambiente"]) for p in fixtures) != expected:
        raise ValueError("Upstream complementary fixture allocation disagrees with room-level inventory")
    positive(result["ocupacao"]["moradores"], "calculated occupancy")
    tank = result["reservacao"]
    if tank["volume_adotado_l"] < tank["volume_necessario_l"]:
        raise ValueError("No storage tank meets the project volume")
    weights = defaultdict(float)
    for fixture in fixtures:
        weights[fixture["ambiente"]] += fixture["peso"]
    total = sum(weights.values())
    flow = af["coef_C"] * math.sqrt(total)
    if result["hidrometro"]["q_max_m3h"] < flow * 3.6:
        raise ValueError("No meter meets the unrounded design flow")
    branches = [(total, result["agua_fria"]["diametro_ramal_mm"])]
    branches.extend((weights[b["ambiente"]], b["diametro_mm"]) for b in result["sub_ramais"])
    for weight, diameter in branches:
        q = af["coef_C"] * math.sqrt(weight) / 1000
        velocity = q / (math.pi * (diameter / 2000) ** 2)
        if diameter < af["diametro_min_ramal_mm"] or velocity > af["velocidade_max_ms"]:
            raise ValueError("No available pipe diameter meets minimum size and velocity")


def estimate(inventory_path, config_path, catalogue_path, basis):
    if not basis.strip():
        raise ValueError("Identify the project basis for the weights and selection criteria")
    pin = json.loads((VENDOR / "upstream.json").read_text())
    for name, digest in pin["files"].items():
        if sha256((VENDOR / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Pinned Hydro source changed: {name}")
    inventory, inventory_hash = load(inventory_path)
    config, config_hash = load(config_path)
    if str(catalogue_path) == "upstream":
        catalogue_path = VENDOR / "pecas_br.json"
    catalogue, catalogue_hash = load(catalogue_path)
    try:
        expected = inputs(inventory, config, catalogue["tipos"])
        with TemporaryDirectory() as temp:
            data = Path(temp) / "data"
            data.mkdir()
            for name, obj in (("pontos_consumo", inventory), ("pecas_br", catalogue),
                              ("config_projeto", config)):
                (data / f"{name}.json").write_text(json.dumps(obj, allow_nan=False), encoding="utf-8")
            with redirect_stdout(StringIO()):
                runpy.run_path(str(VENDOR / "m2_dimensionamento.py"),
                               init_globals={"RAIZ": temp, "unicode": str})
            result = json.loads((data / "dimensionamento.json").read_text(encoding="utf-8"))
        verify(result, expected, config["agua_fria"])
    except (ArithmeticError, AttributeError, KeyError, IndexError, TypeError, re.error) as exc:
        raise ValueError(f"Invalid Hydro project data: {exc}") from exc
    return {"scope": "residential weighted-flow estimate using listed pipe diameters; static head only",
            "project_basis": basis, "engine_commit": pin["commit"],
            "input_sha256": {"inventory": inventory_hash, "config": config_hash,
                             "catalogue": catalogue_hash}, "estimate": result}
