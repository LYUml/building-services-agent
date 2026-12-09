"""Read paginated English DIALux room summaries from a saved native report."""
import importlib.metadata
import json
import math
from pathlib import Path
import re

from ..source_refs import file_hash


def configuration():
    """Return the installed PDF reader and the source identities used in replay."""
    try:
        import pypdf
    except ImportError as exc:
        raise ValueError("Install the BSA documents profile") from exc
    if importlib.metadata.version("pypdf") != "7.0.0":
        raise ValueError("Expected the pinned pypdf 7.0.0 reader")
    source = Path(pypdf.__file__).resolve()
    return source.parent, source, {str(source): file_hash(source)}


def external_inputs():
    try:
        return {Path(path) for path in configuration()[2]}
    except (ValueError, OSError):
        return set()


NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
MISSING = r"[-–—]"
WORKPLANE = r"(?:\s*[≥≤<>]=?\s*[\d.]+(?:\s*lx)?|\s*[-–—])?\s+(WP\d+)\b"


def unique(pattern, text, label):
    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    if len(matches) != 1:
        raise ValueError(f"Expected one {label} in the selected room summary")
    return matches[0]


def parse_pages(texts, pages, header):
    """Keep each calculated value tied to its row, room, surface and physical PDF page."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("An explicit room and light-scene header is required")
    normalized = [" ".join(text.split()) for text in texts]
    expected = " ".join(header.split())
    for page_text in texts:
        # A project's cover/title line can precede the header. The room identity
        # ends at the Summary heading and can span multiple PDF text lines.
        matches = re.findall(r"(?m)^([^\n]*·[^\n]*·[^\n]*?\(Light scene\s+\d+\))\s*\nSummary\b", page_text)
        if [" ".join(value.split()) for value in matches] != [expected]:
            raise ValueError("Selected pages have a different or ambiguous room/scene identity")
    geometry, results = normalized
    if "Results" not in results:
        raise ValueError("Missing lighting results table on the second selected page")
    def dimension(label, unit):
        value = float(unique(re.escape(label) + r"\s+(" + NUMBER + r")\s*" + unit,
                             geometry, label).group(1))
        if not math.isfinite(value) or value < 0 or (value == 0 and label != "Height Working plane"):
            raise ValueError("Invalid native room dimension: " + label)
        return value
    area = dimension("Ground area", r"m[²2]")
    height = dimension("Clearance height", r"m\b")
    plane = dimension("Height Working plane", r"m\b")
    readings, unavailable = [], []
    def metric(name, label, suffix, unit, workplane=False):
        pattern = label + r"\s+(" + NUMBER + "|" + MISSING + ")" + suffix
        match = unique(pattern, results, name)
        surface = match.group(2) if workplane else "space"
        row = dict(metric=name, unit=unit, calculation_surface=surface, page=pages[1])
        token = match.group(1)
        if re.fullmatch(MISSING, token):
            unavailable.append(dict(row, reported_value=token))
        else:
            value = float(token)
            if not math.isfinite(value) or name == "uniformity_u0" and not 0 <= value <= 1:
                raise ValueError("Invalid lighting result: " + name)
            readings.append(dict(row, value=value))
    metric("average_perpendicular_illuminance", r"Working plane\s+Ē\s*perpendicular",
           r"(?:\s*lx|(?<=[-–—]))" + WORKPLANE, "lx", True)
    metric("uniformity_u0", r"U[o0]\s*\(g1\)", WORKPLANE, "1", True)
    metric("lighting_power_density", r"Space\s+Lighting power density", r"\s*W/m[²2](?!/)", "W/m2")
    surfaces = {r["calculation_surface"] for r in readings + unavailable if r["metric"] != "lighting_power_density"}
    if len(surfaces) != 1:
        raise ValueError("Illuminance and uniformity refer to different working planes")
    if plane > height:
        raise ValueError("Working plane is above the native room height")
    return dict(room_scene_header=expected, area_m2=area, height_m=height, workplane_m=plane,
                measurements=readings, unavailable_measurements=unavailable,
                compliance_status="not_evaluated", warnings=["Values are recorded native results on the named calculation surfaces."])


def read_summary(pdf, pages, header, out):
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PdfReadError

    _, _, pins = configuration()
    before = file_hash(pdf)
    out = Path(out)
    try:
        with PdfReader(pdf) as reader:
            if (len(pages) != 2 or any(type(n) is not int or not 1 <= n <= len(reader.pages) for n in pages)
                    or pages[1] != pages[0] + 1):
                raise ValueError("Two adjacent physical PDF pages are required")
            selected = [reader.pages[n - 1] for n in pages]
            summary = parse_pages([page.extract_text() for page in selected], pages, header)
            out.mkdir(parents=True, exist_ok=False)
            excerpt = out / "excerpt.pdf"
            with PdfWriter() as writer, excerpt.open("xb") as stream:
                for page in selected:
                    writer.add_page(page)
                writer.write(stream)
    except PdfReadError as exc:
        raise ValueError("Unreadable lighting report PDF") from exc
    if file_hash(pdf) != before:
        raise ValueError("Lighting report changed during reading")
    summary.update(original_pages=list(pages), original_sha256=before, excerpt_sha256=file_hash(excerpt),
                   reader="bsa.lighting_audit.runtime", fresh_native_calculation=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary, pins
