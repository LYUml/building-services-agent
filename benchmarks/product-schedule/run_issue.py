"""Run either arm of the public GRD report-to-drawing comparison."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "floor-network"))
from run_phase import measure

INPUTS = {
    "1400-8in-112cfm.pdf": "0dee7660b2aecd148e5e62dfdf39cb0e30ca9af595594e536db04bca8a1a3234",
    "1400-8in-300cfm.pdf": "e1038b0fda46440e026be54009ccf6fcc9f73e1ee2f35226645af2b96b2b11cc",
    "selection.json": "bbc0a8b0049427aac516b52043d6261f3f75b9e3770fcb6d3ce35cb86d97d0bb",
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("codex", "python", "work", "inputs"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--arm", choices=("stock", "bsa"), required=True)
    parser.add_argument("--model", default="gpt-6.2-sol")
    args = parser.parse_args()
    args.source, args.phase, args.attempt = None, "issue", None
    args.work.mkdir(parents=True, exist_ok=False)
    for name, expected in INPUTS.items():
        source = args.inputs / name
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError("Benchmark input differs: " + name)
        shutil.copyfile(source, args.work / name)
    if args.arm == "bsa":
        (args.work / "AGENTS.md").write_text(
            "BSA is installed. Discover drawing operations with bsa coordination list.\n", encoding="utf-8")
    measure(args, prompt=(HERE / "brief.md").read_text(encoding="utf-8"))
