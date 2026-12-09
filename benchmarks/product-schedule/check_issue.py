"""Native operator and same-source grading for both product schedule submissions."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

import ezdxf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "floor-network"))
from operator_dwg import issue


def check(work, out, exe):
    submission = json.loads((work / "submission.json").read_text(encoding="utf-8-sig"))
    dxf = (work / (submission.get("dxf") or submission["dxf_path"])).resolve()
    if not dxf.is_relative_to(work.resolve()):
        raise ValueError("Drawing outside submission")
    model = ezdxf.readfile(dxf).modelspace()
    references = [e for e in model.query("LINE")
                  if math.isclose(e.dxf.start.distance(e.dxf.end), 20, abs_tol=.001)
                  and ("ref" in e.dxf.layer.casefold() or "scale" in e.dxf.layer.casefold())]
    if len(references) != 1:
        raise ValueError("Expected an identified 20 mm LINE")
    window = submission.get("plot_window", submission.get("window"))
    settings = dict(window_drawing_units=window, source="Submitted fixed A4 plot window", paper="A4",
                    scale_denominator=1, pdf_tolerance_mm=.2, reference_handle=references[0].dxf.handle)
    native = issue(dxf, out, exe, settings)
    reopened = ezdxf.readfile(out / "reopened" / "source-export.dxf").modelspace()
    labels = list(reopened.query("TEXT"))
    def normalized(s):
        return re.sub(r"\s+", "", s.casefold()).replace("×", "x")
    def anchor(e):
        return e.dxf.align_point if e.dxf.halign or e.dxf.valign else e.dxf.insert
    def row(mark):
        identified = [e for e in labels if e.dxf.text == mark]
        if len(identified) != 1:
            return []
        return [normalized(e.dxf.text) for e in sorted(labels, key=lambda e: anchor(e).x)
                if math.isclose(anchor(e).y, anchor(identified[0]).y, abs_tol=1)]
    cells = {}
    # The selected native table column is independent of either submitted drawing.
    for mark, expected in [("CAT-112", (52.86,112,2.49,2.44,None)), ("CAT-300", (141.58,300,27.40,4.27,22))]:
        r = (row(mark) + [""] * 9)[:9]
        cells[mark] = dict(mark=r[0] == normalized(mark),
                           model_module=r[1] in {"1400/24x24", "1400/609.6x609.6"},
                           border=r[2] == "f23t-bar",
                           neck=r[3] in {"203.2/8", "8in", "8in.", "203.2mm", "ø203.2", "%%c203.2"})
        for name, value, actual in zip(("flow_lps","flow_cfm","pressure_pa","throw_m","nc"), expected, r[4:]):
            if value is None:
                cells[mark][name] = actual in ("n/r", "n/a", "-")
            else:
                cells[mark][name] = bool(re.fullmatch(r"\d+(?:\.\d+)?", actual)) and float(actual) == value
    text = " ".join(e.dxf.text.casefold() for e in labels)
    result = dict(rows=cells, table_cells_passed=sum(sum(v.values()) for v in cells.values()),
                  table_cells_checked=18, horizontal_50_fpm="horizontal" in text and bool(re.search(r"50\s*(fpm|ft/min)", text)),
                  sheet_number="hv-02" in text, units=all(unit in text for unit in ("cfm","l/s","pa")),
                  types=dict(Counter(e.dxftype() for e in reopened)), native=native)
    (out / "grade.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "out", "autocad"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    print(json.dumps(check(a.work, a.out, a.autocad), indent=2))
