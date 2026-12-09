"""Calibrate PDF vector paths in the installed process using the packaged pdf2plot algorithm."""
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from .packaged_source import manifest
from .pdf2plot import pdf2plot_helper


def provenance():
    return manifest(Path(pdf2plot_helper.__file__).parent)


def export_paths(paths_json, target, x_left, x_right, y_bottom, y_top, series, *, logarithmic=False):
    provenance()
    def anchor(pair):
        return ("pixel", *pair)
    args = SimpleNamespace(paths_json=paths_json, output=target, data=list(series), plot=False,
                           x_left=anchor(x_left), x_right=anchor(x_right), y_bottom=anchor(y_bottom),
                           y_top=anchor(y_top), x_log=logarithmic, y_log=logarithmic)
    with (target.parent / "export.log").open("x", encoding="utf-8") as log, redirect_stdout(log):
        pdf2plot_helper.export_cmd(args)
