"""Performance sheets from reopened element and pressure evidence, with scope kept explicit."""

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

NAVY = "#142D40"
TEAL = "#00766E"
GREY = "#4A6273"
WARN = "#9B480C"


def publish(folder, order, data):
    pdf = Canvas(str(folder / "Performance.pdf"), pagesize=A4)
    pdf.setTitle("Residential air distribution | Performance and verification")
    pdf.setAuthor("Building Services BIM Agent")
    selected = data["alternatives"][data["selected"]]
    a, b = data["issues"]["base"], data["issues"]["changed"]
    width, height = A4
    n = 0

    def text(x, y, line, size=10, color=NAVY, bold=False, w=505):
        pdf.setFillColor(HexColor(color))
        font = "Helvetica-Bold" if bold else "Helvetica"
        line = str(line)
        size = min(size, size * w / max(pdf.stringWidth(line, font, size), 1))
        if size < 6:
            raise ValueError("Report text exceeds available column width")
        pdf.setFont(font, size)
        pdf.drawString(x, height - y, line)

    def rect(x, y, w, h, fill):
        pdf.setFillColor(HexColor(fill))
        pdf.rect(x, height - y - h, w, h, fill=1, stroke=0)

    def page(theme, title, sub):
        nonlocal n
        if n:
            pdf.showPage()
        n += 1
        rect(42, 37, 30, 4, TEAL)
        text(
            42,
            65,
            "BSA    /    AIR DISTRIBUTION                                      L1     /     RESIDENTIAL COORDINATION",
            9,
            TEAL,
            True,
        )
        text(42, 109, title, 25, NAVY, True)
        text(42, 134, sub, 10, GREY)
        rect(42, 781, 511, 1, "#BDD1D1")
        text(
            42, 802, "COORDINATION STUDY    /    OPEN ENGINEERING CHECKS", 8, WARN, True
        )
        text(395, 802, theme.upper(), 8, GREY, True, 120)
        text(534, 802, f"{n:02}", 9, TEAL, True)

    def grid(y, xs, columns, rows, dy=21):
        for i, row in enumerate([columns] + list(rows)):
            rect(42, y, 511, dy, NAVY if i == 0 else "#EFF5F5" if i % 2 else "#FAFCFC")
            for j, (x, v) in enumerate(zip(xs, row)):
                stop = xs[j + 1] if j + 1 < len(xs) else 553
                text(
                    x + 5,
                    y + dy * 0.69,
                    v,
                    8.6,
                    "#FFFFFF" if not i else NAVY,
                    not i or not j,
                    stop - x - 10,
                )
            y += dy
        return y

    def lines(y, title, body):
        text(42, y, title, 12, TEAL, True)
        for i, line in enumerate(body):
            text(42, y + 21 + i * 15, line, 9.5)

    page(
        "Native evidence",
        "Airflow and change control",
        "M-101    /    Saved, closed and reopened Revit issues with AutoCAD drawing readback",
    )
    for i, (label, value) in enumerate(
        [
            ("REVISED SUPPLY", f"{b['flow_l_s']:g} L/s"),
            ("OUTLET PATHS", len(b["paths"])),
            ("NATIVE MEMBERS", b["components"]),
        ]
    ):
        x = 42 + i * 172
        rect(x, 165, 165, 75, "#E7F3F1")
        text(x + 12, 189, label, 8, TEAL, True)
        text(x + 12, 222, value, 22, NAVY, True)
    rows = []
    for label, key, unit in [
        ("Supply / return", "flow_l_s", "L/s"),
        (a["device"], "device_l_s", "L/s"),
        ("Branch centres", "dimension_mm", "mm"),
        ("Branch straight length", "branch_mm", "mm"),
        ("All straight ducts", "straight_duct_m", "m"),
    ]:
        rows.append(
            [label, unit, f"{a[key]:.3f}", f"{b[key]:.3f}", f"{b[key] - a[key]:+.3f}"]
        )
    for side in ("supply", "return"):
        u, v = [item["native_pressure_pa"][side] for item in (a, b)]
        rows.append(
            [
                side.title() + " critical path",
                "Pa",
                f"{u:.3f}",
                f"{v:.3f}",
                f"{v - u:+.3f}",
            ]
        )
    grid(
        264,
        [42, 215, 273, 368, 471],
        ["Reopened reading", "Unit", "Initial", "Changed", "Delta"],
        rows,
        23,
    )
    lines(
        489,
        "Change instruction",
        [
            order["revision"]["basis"],
            "Terminal, schedule, dimension and annotation identities were retained across the edit.",
            "Physical port paths, terminal positions and duties are recorded in issue.json.",
        ],
    )
    lines(
        585,
        "How to read the pressures",
        [
            "Revit section losses use the host calculation settings. The alternative study uses trial K values.",
            "These estimates have different bases. Neither verifies fan performance or balancing.",
            "Straight duct lengths exclude fittings. Comparison centrelines also include turns and terminal offsets.",
        ],
    )
    lines(
        682,
        "Trace to source",
        [
            "Architecture SHA-256    " + data["building_sha256"],
            "Brief SHA-256                " + data["brief_sha256"],
            "Revised RVT SHA-256    " + b["model_sha256"],
            "Revised DWG SHA-256  " + b["cad"]["dwg_sha256"],
        ],
    )
    loads = data["loads"]
    for start in range(0, len(loads), 26):
        page(
            "Load basis",
            "Room-by-room demand",
            "Design assumptions    /    Concurrent cooling allowances applied to measured primary areas",
        )
        rows = []
        for row in loads[start : start + 26]:

            def fmt(k, decimals):
                return f"{row[k]:.{decimals}f}" if k in row else "-"

            rows.append(
                [
                    row["room"],
                    row["use"],
                    row.get("zone", row["treatment"].split()[0]),
                    fmt("area_m2", 2),
                    fmt("allowance", 0),
                    fmt("kw", 3),
                    fmt("l_s", 2),
                ]
            )
        grid(
            156,
            [42, 92, 187, 255, 327, 395, 475],
            ["Room", "Class", "To zone", "Area m2", "W/m2", "kW th", "L/s"],
            rows,
            16.5,
        )
        basis = order["basis"]
        lines(
            640,
            "Concurrent estimate    /    %.3f kW thermal"
            % sum(l.get("kw", 0) for l in loads),
            [
                "Each zone includes the unrounded sensible flows of its transfer spaces. Round up once per zone.",
                f"Sensible fraction {basis['sensible_fraction']}   /   density {basis['density']} kg/m3   /   cp {basis['specific_heat']} J/kg K   /   temperature difference {basis['temperature_difference']} K.",
                "L/s = sensible W x 1000 / (density x cp x temperature difference). Wet exhaust is outside this circuit.",
                "Areas come from the linked primary room survey. Source room identities are retained in issue.json.",
                "The change is an additional duty instruction. The area allowances remain unchanged.",
            ],
        )
    unit = data["unit"]
    for start in range(0, len(data["alternatives"]), 10):
        page(
            "Alternatives",
            "Route selection",
            "Common duty and unit    /    Lower values are preferable for all three screening metrics",
        )
        rows = []
        for i, t in enumerate(data["alternatives"][start : start + 10], start):
            e, c = t["comparison"], t["revision_comparison"]
            rows.append(
                [
                    str(i + 1) + ("  selected" if i == data["selected"] else ""),
                    f"{e['centreline_m']:.2f}",
                    f"{c['centreline_m']:.2f}",
                    e["elbows"],
                    f"{e['critical_pa']:.2f}",
                    f"{c['critical_pa']:.2f}",
                    f"{max(e['worst_mm'], c['worst_mm']) / 1000:.3f}",
                ]
            )
        grid(
            157,
            [42, 125, 194, 264, 323, 388, 456],
            [
                "Layout",
                "First m",
                "Final m",
                "Elbows",
                "First Pa",
                "Final Pa",
                "Max gap m",
            ],
            rows,
            20,
        )
        lines(
            413,
            "Selected equipment and path",
            [
                f"{unit['family']}   /   Type {unit['type']}   /   nominal {unit['flow_l_s']:.1f} L/s   /   {unit['esp_pa']:.1f} Pa.",
                "Observed family parameters screen capacity only. Confirm the manufacturer's fan curve and service access.",
                "Revised index outlet   "
                + selected["revision_comparison"]["index"]
                + "     /     Trial pressure margin   %.2f Pa."
                % selected["revision_comparison"]["unit_static_margin_pa"],
            ],
        )
        loss = order["loss"]
        lines(
            518,
            "Comparison method",
            [
                "Centreline includes supply, return, drops and the end tail. Duct friction uses Darcy-Weisbach.",
                "Each section carries the sum of downstream demands. Loss = (f L / Dh + sum K) x rho V^2 / 2.",
                f"Elbow K {loss['elbow_k']}   /   tap K {loss['tap_k']}   /   through K {loss['through_k']}   /   return transition K {loss['return_transition_k']}.",
                f"Grille {loss['grille_pa']} Pa   /   diffuser {loss['diffuser_pa']} Pa. Assumptions are listed in the brief, not measured.",
                "Max gap samples the room boundary every 250 mm or less. This is a coverage proxy only.",
            ],
        )
        lines(
            667,
            "Limits of this decision",
            [
                "Costs, noise, throw, occupied-zone comfort and energy use remain unverified.",
                "Only the selected route was authored for this submission. Other candidates passed geometric screens.",
                order["outlet"]["source"],
            ],
        )
    cuts = b["coordination"]["crossings"]
    for start in range(0, max(1, len(cuts)), 20):
        page(
            "Coordination",
            "Partition contact register",
            "Changed issue    /    Actual solid intersections in link coordinates, mm. No architectural cuts made.",
        )
        rows = []
        for t in cuts[start : start + 20]:
            lo, hi = t["bounds_mm"]
            rows.append(
                [
                    t["mark"],
                    t["id"],
                    *["%.0f" % ((lo[k] + hi[k]) / 2) for k in range(3)],
                    " x ".join("%.0f" % (h - l) for h, l in zip(hi, lo)),
                ]
            )
        grid(
            159,
            [42, 136, 210, 264, 320, 376],
            ["Member", "Wall ID", "X", "Y", "Z", "Overlap X x Y x Z"],
            rows,
            18,
        )
        lines(
            581,
            "Required review",
            [
                "Contacts on the same wall may describe the same opening. Combine by location before detailing.",
                "The extents describe overlap only. Allow for insulation, damper access, tolerances and fire protection.",
                f"{len(data['no_solid'])} architectural records lack usable solids. {len(data['omissions'])} non-primary or unplaced rooms were excluded.",
                "Clearance envelopes are exercise targets. Confirm access and return transfer paths with the designer.",
            ],
        )
        lines(
            703,
            "Issue status",
            [
                "Reopen checks passed for this scoped exercise. Review both AutoCAD plots before accepting the sheets.",
                "No statutory, fabrication or construction approval is implied.",
            ],
        )
    pdf.save()
