"""Compatibility CLI for the installed, file-scoped BSA CAD module."""
import argparse
import json
from pathlib import Path
from bsa.autocad_source import local
from bsa import cad_schedule_entities as drawing

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request")
    request_path = local(parser.parse_args().request)
    request = json.loads(request_path.read_text(encoding="utf-8"))
    request.update(source=str(local(request["source"])), target=str(local(request["target"], True)))
    result = drawing.write(request)
    (local(request_path.parent / "writer.json", True)).write_text(json.dumps(result, indent=2), encoding="utf-8")
