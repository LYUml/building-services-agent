"""Compatibility entry for the packaged TCF vector reader."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bsa.tcf_vectors import PDF_SHA, SPEEDS, digest, split_lines
from bsa.tcf_vectors import run as extract
from bsa.vector_calibration import provenance


def run(pdf, helper, out):
    pins = provenance()
    if helper is not None and digest(helper) not in {pins[k]["pdf2plot_helper.py"] for k in ("upstream_files", "files")}:
        raise ValueError("Legacy helper differs from the pinned source")
    return extract(pdf, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--helper", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    result = run(**vars(parser.parse_args()))
    print(result["curve_count"], "curves,", result["points_per_curve"], "points each")
