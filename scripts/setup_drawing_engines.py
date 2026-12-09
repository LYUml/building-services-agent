"""Provision the pinned isolated fitting and IFC section engines for Windows Setup."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile


def checksum(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm)


def download(url, path):
    with urlopen(url, timeout=120) as response, path.open("xb") as stream:
        shutil.copyfileobj(response, stream)


def verify_authenticode(path):
    """Use the Windows PowerShell system module even when launched by a PowerShell 7 host."""
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    env={k:v for k,v in os.environ.items() if k.upper()!="PSMODULEPATH"}
    env["BSA_PACKAGE_TO_VERIFY"]=str(path)
    check=("Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Security/"
           "Microsoft.PowerShell.Security.psd1') -ErrorAction Stop\n"
           "if ((Get-AuthenticodeSignature -LiteralPath $env:BSA_PACKAGE_TO_VERIFY).Status -ne 'Valid') { exit 1 }")
    subprocess.run([shell,"-NoProfile","-NonInteractive","-Command",check],env=env,check=True)


def check_files(runtime, pins):
    return all((runtime / name).is_file() and checksum(runtime / name).hexdigest() == expected
               for name, expected in pins["files"].items())


def install_web_ifc(root, owned):
    adapter = root / "adapters/web-ifc"
    pins = json.loads((adapter / "windows-runtime.json").read_text())
    package = json.loads((adapter / "package-lock.json").read_text())["packages"]["node_modules/web-ifc"]
    runtime = owned / "web-ifc"
    if runtime.exists():
        if not check_files(runtime, pins):
            raise ValueError("Installed web-ifc or Node files differ from the release manifest")
        return runtime
    with tempfile.TemporaryDirectory(dir=owned, prefix="web-ifc-") as scratch:
        stage = Path(scratch) / "runtime"
        node = Path(scratch) / "node.zip"
        library = Path(scratch) / "web-ifc.tgz"
        download(pins["node_url"], node)
        if checksum(node).hexdigest() != pins["node_archive_sha256"]:
            raise ValueError("Node archive checksum differs")
        download(package["resolved"], library)
        if "sha512-" + base64.b64encode(checksum(library, "sha512").digest()).decode() != package["integrity"]:
            raise ValueError("web-ifc archive checksum differs")
        with zipfile.ZipFile(node) as z, tarfile.open(library) as tar:
            for relative in pins["files"]:
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if relative.startswith("node/"):
                    reader = z.open(pins["node_archive_directory"] + "/" + target.name)
                else:
                    reader = tar.extractfile("package/" + target.name)
                with reader, target.open("xb") as w:
                    shutil.copyfileobj(reader, w)
        if not check_files(stage, pins):
            raise ValueError("Extracted drawing runtime differs from the pinned files")
        stage.rename(runtime)
    return runtime


def install(root, owned, python):
    web = install_web_ifc(root, owned)
    subprocess.run([web / "node/node.exe", "-e",
                    "new (require('web-ifc').IfcAPI)().Init().catch(e=>{console.error(e);process.exit(1)})"],
                   cwd=web, check=True)
    target = owned / "cadquery"
    worker = target / "Scripts/python.exe"
    if not worker.is_file():
        subprocess.run([python, "-m", "venv", target], check=True)
    subprocess.run([worker, "-m", "pip", "install", "--only-binary=:all:",
                    "-r", root / "adapters/cadquery/requirements.lock"], check=True)
    subprocess.run([worker, "-m", "pip", "check"], check=True)
    subprocess.run([worker, "-I", "-c", "import cadquery as c; assert c.Workplane().box(1,1,1).val().isValid()"],
                   check=True)
    return dict(cadquery_python=str(worker), web_ifc_runtime=str(web), node=str(web / "node/node.exe"))
