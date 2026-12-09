"""Locate the shipped MIT vector helper; optionally recreate the legacy isolated test runtime."""
import argparse
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]


def run(install=False):
    sys.path.insert(0, str(ROOT/'src'))
    from bsa.vector_calibration import provenance
    from bsa.pdf2plot import pdf2plot_helper
    provenance()
    destination=Path(pdf2plot_helper.__file__).parent
    if install:
        runtime=ROOT/'tools/pdf2plot-runtime';python=runtime/'Scripts/python.exe'
        if not python.exists():subprocess.run([sys.executable,'-m','venv',str(runtime)],check=True)
        subprocess.run([str(python),'-m','pip','install','-r',str(ROOT/'adapters/pdf2plot/requirements.txt')],check=True)
        subprocess.run([str(python),'-c','import fitz; from importlib.metadata import version; print(version("PyMuPDF"))'],check=True)
    return destination

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--install',action='store_true');print(run(**vars(p.parse_args())))
