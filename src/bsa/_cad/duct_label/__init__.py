"""CAD section labels adapted from Horizun CadDuctSections.Plain and ParseSize."""
import re


_SIZE = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*("|in|mm)?\s*[xX×]\s*(\d+(?:\.\d+)?)\s*("|in|mm)?\s*$', re.IGNORECASE)


def rectangular_mm(text, *, unit):
    """Parse a W × H label to mm, including explicit per-axis unit suffixes."""
    plain = re.sub(r"\\[A-Za-z][^;\\]*;", "", text or "")
    plain = plain.replace(r"\P", " ").replace("{", "").replace("}", "").strip()
    parsed = _SIZE.fullmatch(plain)
    if not parsed:
        return None
    if unit not in ("in", "mm"):
        raise ValueError("Declare the CAD label unit")
    w, wu, h, hu = parsed.groups()
    # A single suffix describes both values, as in 24 x 12 in.
    wu, hu = wu or hu or unit, hu or wu or unit
    sizes = [float(v) * (25.4 if suffix.lower() in ('in', '"') else 1) for v, suffix in ((w,wu),(h,hu))]
    return tuple(sizes) if all(v > 0 for v in sizes) else None
