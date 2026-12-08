"""BSA geometry-only XML/GEO dispatch, adapted from MOOSAS under Apache-2.0."""
from pathlib import Path

from .result import SaveResult


def geometry_paths(file_path):
    path = Path(file_path)
    if path.suffix.lower() != ".xml":
        raise ValueError("Room geometry persists as a MOOSAS XML model and its GEO sidecar")
    return path, path.with_suffix(".geo")


def save_model(model, file_path, **format_options):
    from .xml import writeXml
    from ...transform.importers.geo import writeGeo

    if format_options:
        raise ValueError("Room XML geometry takes no export options")
    target, geometry = geometry_paths(file_path)
    writeXml(str(target), model)
    writeGeo(str(geometry), geoList=model.geometryList)
    return SaveResult(target, (target, geometry))


def load_model(file_path):
    from .xml import loadXml

    target, geometry = geometry_paths(file_path)
    return loadXml(str(target), str(geometry))
