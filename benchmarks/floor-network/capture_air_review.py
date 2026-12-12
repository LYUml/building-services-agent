"""Create and independently reopen the public RVT design-review cases."""
import argparse
import json
from pathlib import Path

from bsa import air_design_capture, workspace
from bsa.source_refs import file_hash


def capture(models, plan, root, revit, runner, *, include_original=False):
    source = Path(__file__).parent
    brief = json.loads((source / "brief.json").read_text(encoding="utf-8"))
    body = (source / "air_review_controls.py").read_text(encoding="utf-8")
    model_name, link_name = "M04_01_2024_001.rvt", "Link Model 2024.rvt"
    if not workspace.allowed(plan) or any(file_hash(models / name) != sha for name, sha in brief["model_sha256"].items()):
        raise ValueError("The native controls require the original pinned public pair and a project plan")
    controls = ["baseline", "alternative", "disconnected", "redistributed"]
    if include_original:
        controls.append("as-issued")
    for name in controls:
        folder = root / name
        original = root / "baseline" / "model" if name in ("disconnected", "redistributed") else models
        job = air_design_capture.stage(original / model_name, original / link_name, folder)
        job.update(control=name, plan_file=str(plan.resolve()))
        receipt = air_design_capture.observe(folder, job, revit, runner, preparation=body)
        print(name, receipt["model_sha256"], receipt["revit_exit_code"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("models", "plan", "out", "revit", "runner"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--include-original", action="store_true",
                        help="Also author the proposed VAV height before the issuer applies its access correction")
    args = parser.parse_args()
    capture(args.models, args.plan, args.out, args.revit, args.runner, include_original=args.include_original)
