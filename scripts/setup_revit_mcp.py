"""Provision the released per-user Revit MCP bridge for the Windows HVAC profile."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from setup_drawing_engines import checksum, download


VERSION="4.0.1"
COMMIT="f0384484ea994c93e16dddf9e023dc18b76cbc67"
SETUP_SHA="4ea0677a0997d511f67870afe73cd41197ce09ede02e92da0e5cb69ff3848edc"
SERVER_SHA="3db268fe093df44938d1b032978807a64021849fc862565e9e74c41e3ee3d4b9"
ADDIN_SHA="8a30a5c10dfb8cd9550ceae343ebdc07a102478bc2171e69f74de5b6d5e0939d"
URL=f"https://github.com/HorizunGroup/horizun-revit-mcp/releases/download/v{VERSION}/horizun-mcp-{VERSION}-setup.exe"


def registered_product(default):
    """Use the vendor's registered install directory for custom or redirected profiles."""
    if default.is_dir() or os.name!="nt":return default
    import winreg
    key=r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{8F3B6A21-9E44-4E77-A0C5-6C1D2E9A7B10}_is1"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as entry:
            return Path(winreg.QueryValueEx(entry,"InstallLocation")[0])
    except FileNotFoundError:
        return default


def locate():
    folders=[Path(os.environ[k])/"Autodesk/Revit/Addins/2027" for k in ("APPDATA","PROGRAMDATA")]
    registered=[root/"Horizun.addin" for root in folders if (root/"Horizun.addin").is_file()]
    product=Path(os.environ["LOCALAPPDATA"])/"Programs/Horizun/MCP"
    if registered:product=registered_product(product)
    server=product/"server/horizun-mcp.exe"
    if not product.exists() and not registered:
        return None
    if len(registered)!=1 or not server.is_file() or not (product/"manifest.json").is_file():
        raise ValueError("The existing Horizun installation has an incomplete or ambiguous 2027 registration")
    xml=ET.parse(registered[0])
    location=xml.findtext("AddIn/Assembly")
    if not location:raise ValueError("Missing Revit bridge assembly in the registered manifest")
    assembly=(registered[0].parent/location).resolve()
    manifest=json.loads((product/"manifest.json").read_text(encoding="utf-8-sig"))
    if (manifest.get("Commit")!=COMMIT or not assembly.is_file() or checksum(server).hexdigest()!=SERVER_SHA
            or checksum(assembly).hexdigest()!=ADDIN_SHA):
        raise ValueError("The existing Revit bridge differs from the supported release; the installation was preserved")
    return dict(version=VERSION,commit=COMMIT,server=str(server),server_sha256=SERVER_SHA,addin_sha256=ADDIN_SHA)


def install(owned):
    present=locate()
    if present:return present
    with tempfile.TemporaryDirectory(prefix="revit-mcp-",dir=owned) as folder:
        exe=Path(folder)/"horizun-setup.exe"
        download(URL,exe)
        if checksum(exe).hexdigest()!=SETUP_SHA:raise ValueError("Revit bridge installer SHA-256 mismatch")
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
            "if ((Get-AuthenticodeSignature -LiteralPath $env:BSA_PACKAGE_TO_VERIFY).Status -ne 'Valid') { exit 1 }"],
            env={**os.environ,"BSA_PACKAGE_TO_VERIFY":str(exe)},check=True)
        subprocess.run([str(exe),"/VERYSILENT","/NORESTART","/NOCLOSEAPPLICATIONS","/NORESTARTAPPLICATIONS",
                        "/HORIZUNCLIENT=None","/TASKS="],check=True)
    result=locate()
    if not result:raise RuntimeError("Revit MCP registration did not complete")
    return result
