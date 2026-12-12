"""Isolated stock / installed planning comparison. The host receives only declarative JSON."""

import argparse
import json
from pathlib import Path
import runpy
import shutil

from bsa.source_refs import file_hash

HERE = Path(__file__).resolve().parent


def run(args):
    work = args.work.resolve()
    if work.is_relative_to(HERE.parents[1]):
        raise ValueError("Provide an independent benchmark directory")
    if not args.attempt:
        work.mkdir(parents=True, exist_ok=False)
        for source in [args.inventory, HERE / "order.json"]:
            shutil.copyfile(source, work / source.name)
        if args.arm == "bsa":
            (work / "AGENTS.md").write_text(
                "BSA is installed. Use bsa coordination list to locate the residential design tool. "
                "Use its initial plan.json as your submission. Keep the native hosts with the operator.\n",
                encoding="utf-8",
            )
    if file_hash(args.inventory) != file_hash(work / "floor.json") or (
        file_hash(HERE / "order.json") != file_hash(work / "order.json")
    ):
        raise ValueError("Benchmark inputs changed")
    args.source, args.phase = None, "residential-design"
    prompt = (HERE / "work-order.md").read_text(encoding="utf-8")
    runpy.run_path(str(HERE.parent / "floor-network/run_phase.py"))["measure"](
        args, prompt=prompt
    )
    record = dict(
        arm=args.arm, **{k: file_hash(work / k) for k in ("floor.json", "order.json")}
    )
    if (work / "plan.json").is_file():
        record["proposal"] = file_hash(work / "plan.json")
    print(json.dumps(record))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "inventory", "python", "codex"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--arm", choices=("stock", "bsa"), required=True)
    parser.add_argument("--attempt", choices=("2",))
    run(parser.parse_args())
