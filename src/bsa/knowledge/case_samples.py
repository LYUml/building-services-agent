"""Opt-in, fixed-source buildingSMART community examples. No project-supplied URLs."""
from pathlib import Path
import shutil
from urllib.parse import quote
from urllib.request import urlopen

from bsa import workspace
from bsa.source_refs import file_hash

REVISION = "31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08"
REPO = "buildingsmart-community/Community-Sample-Test-Files"
SOURCE = f"https://github.com/{REPO}/tree/{REVISION}"
SAMPLES = {
    "clinic-hvac": ("clinic", "Medical-Dental Clinic/Clinic_HVAC.ifc",
                    "39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b"),
    "clinic-architecture": ("clinic", "Medical-Dental Clinic/Clinic_Architectural.ifc",
                            "2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880"),
    "duplex-architecture": ("duplex", "Duplex Apartment/Duplex_A_20110907.ifc",
                            "b347a2c8aa8fff6db896a4417a9c50c22ac0ccd7c5cfc22b99b8d29336c606ed"),
    "duplex-mep": ("duplex", "Duplex Apartment/Duplex_MEP_20110907.ifc",
                   "13976a8e223f177a6d7123679e4b02e750cd90c13f7bb20c593be125d9407119"),
}


def sample(key, out):
    from tempfile import TemporaryDirectory
    from .cases import extract

    out = Path(out).resolve()
    if key not in SAMPLES or not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a registered sample and fresh project output")
    project, name, digest = SAMPLES[key]
    relative = quote("IFC 2.3.0.1 (IFC 2x3)/" + name)
    url = f"https://media.githubusercontent.com/media/{REPO}/{REVISION}/{relative}"
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        path = Path(temp) / Path(name).name
        with urlopen(url, timeout=90) as response, path.open("xb") as dest:
            shutil.copyfileobj(response, dest)
        if file_hash(path) != digest:
            raise ValueError("Public IFC differs from its pinned LFS object")
        return extract(path, out, project, "CC-BY-4.0", SOURCE + "/" + relative)
