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
    marks = ("CAT-112", "CAT-300")
    mark_rows = {mark: [e for e in labels if e.dxf.text == mark] for mark in marks}
    top = max((anchor(e).y for lines in mark_rows.values() for e in lines), default=0)
    headers = [e for e in labels if top+1 < anchor(e).y < top+35]
    def row(mark):
        if len(mark_rows[mark]) != 1:
            return {}
        baseline = anchor(mark_rows[mark][0]).y
        entries = [e for e in labels if math.isclose(anchor(e).y, baseline, abs_tol=1)]
        columns = {e.dxf.handle: [] for e in entries}
        for header in headers:
            entry = min(entries, key=lambda e: abs(anchor(e).x-anchor(header).x))
            columns[entry.dxf.handle].append(normalized(header.dxf.text))
        result = {}
        for e in entries:
            words = " ".join(columns[e.dxf.handle])
            for field, pattern in (("mark", r"mark|tag"), ("model", r"model"), ("module", r"module"),
                                   ("border", r"border"), ("neck", r"neck"), ("flow_lps", r"l/s|lps"),
                                   ("flow_cfm", r"cfm"), ("pressure_pa", r"press|\bpa\b"),
                                   ("throw_m", r"throw"), ("nc", r"noise|\bnc\b")):
                if re.search(pattern, words) and field not in result:
                    result[field] = normalized(e.dxf.text)
        return result
    cells = {}
    # Derive each value's meaning from the actual headings, including split model/module columns.
    for mark, expected in zip(marks, ((52.86,112,2.49,2.44,None), (141.58,300,27.40,4.27,22))):
        r = row(mark)
        model, module = r.get("model", ""), r.get("module", "")
        combined = model in {"1400/24x24", "1400/609.6x609.6"} and model == module
        separate = model == "1400" and module in {"24x24", "609.6x609.6"}
        cells[mark] = dict(mark=r.get("mark") == normalized(mark), model_module=combined or separate,
                           border=r.get("border") == "f23t-bar",
                           neck=r.get("neck") in {"203.2/8", "8in", "8in.", "203.2mm", "ø203.2",
                                                   "%%c203.2", "203.2", "8"})
        for name, value in zip(("flow_lps","flow_cfm","pressure_pa","throw_m","nc"), expected):
            actual = r.get(name, "")
            if value is None:
                cells[mark][name] = actual in ("n/r", "nr", "n/a", "-")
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
