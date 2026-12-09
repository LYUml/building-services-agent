"""Compatibility CLI for the installed, file-scoped BSA CAD module."""
import argparse
import json
from pathlib import Path
from bsa.autocad_source import local
from bsa import cad_schedule_entities as drawing

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "baseline", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    drawing.inspect(local(args.source), local(args.baseline), local(args.out, True))
