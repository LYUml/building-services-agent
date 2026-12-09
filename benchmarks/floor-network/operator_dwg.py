"""Apply the submitting arm's fixed plot settings to its own editable DXF in native AutoCAD."""
import argparse
import json
from pathlib import Path

from bsa.cad_intake import export_dwg
from bsa.cad_sheet import plot
from bsa.cli import digest
from bsa.drawing_document import audit
from bsa.native_cad import execute, lisp_string


def convert(dxf, out, exe):
    dxf, out, exe = (Path(p).resolve() for p in (dxf, out, exe))
    if dxf.suffix.lower() != ".dxf" or not dxf.is_file() or not exe.is_file():
        raise ValueError("Select the submitted DXF and native AutoCAD Core Console")
    out.mkdir(parents=True, exist_ok=False)
    dwg = out / (dxf.stem + ".dwg")
    script = out / "save.scr"
    active = '(strcase (vl-string-translate (chr 92) "/" (strcat (getvar "DWGPREFIX") (getvar "DWGNAME"))))'
    script.write_text(f'(if (= {active} (strcase {lisp_string(dxf)})) '
                      f'(progn (setvar "FILEDIA" 0) (setvar "CMDDIA" 0) (command "_.SAVEAS" "2018" {lisp_string(dwg)})))\n_.QUIT\n_Y\n',
                      encoding="ascii")
    execute(exe, dxf, script, out / "save.log", 120)
    return dwg


def issue(dxf, out, exe, settings):
    dxf, out, exe = (Path(p).resolve() for p in (dxf, out, exe))
    original = digest(dxf)
    dwg = convert(dxf,out,exe)
    exported = export_dwg(dwg, out / "reopened", exe)
    drawing = audit(dxf, exported)
    trace = plot(dwg, dxf, settings, dwg.with_suffix(".pdf"), exe)
    if digest(dxf) != original:
        raise ValueError("Native conversion changed the submitted DXF")
    result = dict(source_sha256=original, dwg_sha256=digest(dwg), export_sha256=digest(exported),
                  editable=drawing, plot=trace, autocad_sha256=digest(exe))
    (out / "operator.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("dxf","output","autocad","plot_settings"):
        parser.add_argument(name, type=Path)
    args=parser.parse_args()
    print(json.dumps(issue(args.dxf, args.output, args.autocad, json.loads(args.plot_settings.read_text(encoding="utf-8-sig"))), indent=2))
