"""Reopen and plot actual issued DWGs in AutoCAD, then compare drawing data with the RVT."""

from pathlib import Path
import math

from . import cad_intake, storey_sheet_check as sheet
from .source_refs import file_hash
from .residential_review import require


def drawing(folder, phase, autocad, observed, report, *, directory=None):
    import ezdxf
    from ezdxf import bbox
    import pymupdf

    source = Path(folder) / (phase + "-drawing")
    (dwg,) = source.glob("*.dwg")
    out = directory or Path(folder) / (phase + "-reopen")
    digest = file_hash(dwg)
    cad_intake.export_dwg(dwg, out, autocad)
    doc = ezdxf.readfile(out / "source-export.dxf")
    (layout,) = [
        v
        for v in doc.layouts
        if v.name != "Model" and any(t == "M-101" for _, _, t in sheet.texts(v))
    ]
    paper = list(sheet.texts(layout))
    labels = {t for _, _, t in paper}
    require(
        {"Air distribution", "Supply section", "BSA", "L1", "M-101", "Terminal duties"}
        <= labels,
        "Incomplete title or schedule",
    )
    require(not any("01/01/1970" in t for t in labels), "Invalid export clock")
    scales = {
        round(e.dxf.view_height / e.dxf.height, 4)
        for e in layout.query("VIEWPORT")
        if e.dxf.height > 0
    }
    require({75, 100} <= scales, "Changed viewport scales")
    for row in report["editable_rows"]:
        x, y, tag = next(c for c in paper if c[2] == row[0])
        fields = [
            t
            for _, t in sorted(
                (cx, t) for cx, cy, t in paper if abs(cy - y) < 0.1 and cx >= x - 0.05
            )
        ]
        require(fields[:3] == row, "AutoCAD schedule drift: " + tag)
    model = doc.modelspace()
    notes = [t for _, _, t in sheet.texts(model)]
    require(
        sorted(notes) == sorted(t["text"] for t in observed["view_data"]["notes"]),
        "DWG plan note mismatch",
    )
    terminals = [e for e in observed["elements"] if e["category"] == "OST_DuctTerminal"]
    inserts = list(model.query("INSERT"))
    for term in terminals:
        x, y, _ = term["xyz_mm"]
        if term["mark"] == "RA-01":
            bounds = [
                bbox.extents([e])
                for e in inserts
                if e.dxf.name.startswith("M_Return Diffuser")
            ]
            require(
                sum(math.dist([b.center.x, b.extmin.y], [x, y]) < 0.1 for b in bounds)
                == 1,
                "Return grill location mismatch",
            )
        else:
            require(
                sum(
                    e.dxf.name.startswith("M_Supply Diffuser")
                    and math.dist(e.dxf.insert.xyz[:2], [x, y]) < 0.1
                    for e in inserts
                )
                == 1,
                "Lost or moved block: " + term["mark"],
            )
    (dimension,) = model.query("DIMENSION")
    require(
        abs(dimension.get_measurement() - report["dimension_mm"]) < 0.1,
        "AutoCAD dimension changed",
    )
    require(
        any(
            f"{report['dimension_mm']:.1f} mm c/c" in t
            and f"{report['branch_mm']:.1f} mm" in t
            for t in labels
        ),
        "Incorrect branch length on sheet",
    )
    require(
        any(
            "AH-01" in t and t.count(f"{report['flow_l_s']:g} L/s") == 2 for t in labels
        ),
        "Sheet total did not update",
    )
    media = sheet.MEDIA[3]
    view = observed["view_data"]
    require(
        abs(view["width"] - 840) < 0.1 and abs(view["height"] - 594) < 0.1,
        "Expected the metric mechanical frame",
    )
    x, y = sheet.sheet_origin(layout, (view["width"], view["height"]))
    origin = (x - (media[0] - view["width"]) / 2, y)
    pdf = out / "plot.pdf"
    sheet.plot(dwg, layout.name, media, pdf, autocad, origin)
    scale = sheet.measure_paper(layout, pdf, media, origin)
    with pymupdf.open(pdf) as pages:
        require(len(pages) == 1, "Unexpected sheet count")
        content = " ".join(pages[0].get_text().split())
        require(
            not any(
                s in content for s in ("Consultant", "01/01/1970", "www.autodesk.com")
            ),
            "Unresolved title data",
        )
        for note in notes + [
            "M-101",
            "Supply section",
            "Terminal duties",
            "DESIGN STUDY",
        ]:
            require(" ".join(note.split()) in content, "Missing print text: " + note)
    require(file_hash(dwg) == digest, "Issued drawing changed during checks")
    return dict(
        dwg=str(dwg),
        plot=str(pdf),
        dwg_sha256=digest,
        plot_sha256=file_hash(pdf),
        scale=scale,
        editable_terminal_blocks=len(terminals),
        plan_notes=len(notes),
        schedule_cells=len(terminals) * 3,
        dimension_mm=dimension.get_measurement(),
        visual_review="required",
    )
