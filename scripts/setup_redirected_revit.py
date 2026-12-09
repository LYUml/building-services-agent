"""Stage the signed 2027 bridge in an isolated Windows application-data profile."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from setup_drawing_engines import checksum, download, verify_authenticode


UNPACK_REVISION="aa211ee002394ce74dcffa2c35aac22454deaf06"
UNPACK_URL=("https://raw.githubusercontent.com/jrathlev/InnoUnpacker-Windows-GUI/"+UNPACK_REVISION+
            "/innounp-2/bin/innounp-267.zip")
UNPACK_ARCHIVE="ac1d98bba6588072ade06163781938df274f444bec7318069668608d1e5faae8"
UNPACK_EXE="1c8453c198dd3fe7947f3705e59d2294ddce3dfa9f96a737e94449b119f44181"


def known_folder(csidl):
    buffer=ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,csidl,None,0,buffer):
        raise OSError("Windows application data folder unavailable")
    return Path(buffer.value).resolve()


def redirected_roaming():
    return Path(os.environ["APPDATA"]).resolve()!=known_folder(0x1a)


def copy_verified(source,target,rows):
    for row in rows:
        name=Path(row["Path"])
        if name.is_absolute() or ".." in name.parts:raise ValueError("Unexpected path in vendor manifest")
        item=source/name
        if item.stat().st_size!=row["Size"] or checksum(item).hexdigest()!=row["Sha256"]:
            raise ValueError("Signed installer payload differs from its manifest: "+str(name))
        destination=target/name
        destination.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(item,destination)


def install_payload(installer,scratch,commit):
    """The vendor installer uses Windows known folders. An isolated profile supplies different roots."""
    local,roaming=(Path(os.environ[k]).resolve() for k in ("LOCALAPPDATA","APPDATA"))
    if local==known_folder(0x1c) or not redirected_roaming():
        raise ValueError("Both local and roaming profiles must be isolated for a private bridge installation")
    product=local/"Programs/Horizun/MCP"
    registration=roaming/"Autodesk/Revit/Addins/2027/Horizun.addin"
    if product.exists() or registration.exists():raise ValueError("The private profile already contains a bridge")
    for addins in (registration.parent,Path(os.environ["PROGRAMDATA"])/"Autodesk/Revit/Addins/2027"):
        for candidate in addins.glob("*.addin"):
            existing=ET.parse(candidate)
            if any((node.text or "").strip().lower()=="b8e5a2f0-3c1d-4e6a-9f2b-7a4c8d1e5f30"
                   for node in existing.iter("AddInId")):
                raise ValueError("The selected profile already registers a Horizun bridge")
    archive=scratch/"unpacker.zip"
    download(UNPACK_URL,archive)
    if checksum(archive).hexdigest()!=UNPACK_ARCHIVE:raise ValueError("Installer reader archive hash mismatch")
    unpack=scratch/"innounp.exe"
    with zipfile.ZipFile(archive) as bundle:unpack.write_bytes(bundle.read("innounp.exe"))
    if checksum(unpack).hexdigest()!=UNPACK_EXE:raise ValueError("Installer reader binary hash mismatch")
    payload=scratch/"contents"
    payload.mkdir()
    prefix="{tmp}\\HorizunPayload\\"
    selected=("server\\*","plugin\\2027\\*","manifest.json","Horizun.addin")
    subprocess.run([unpack,"-x","-b","-q","-d"+str(payload),installer,*[prefix+k for k in selected]],
                   cwd=payload,check=True,stdout=subprocess.DEVNULL)
    contents=payload/"{tmp}/HorizunPayload"
    manifest=json.loads((contents/"manifest.json").read_text(encoding="utf-8-sig"))
    plugin=next(p for p in manifest["Plugins"] if p["Year"]==2027)
    addin=contents/"Horizun.addin"
    if manifest["Commit"]!=commit or checksum(addin).hexdigest()!=manifest["AddinManifest"]["Sha256"]:
        raise ValueError("Unexpected native bridge identity")
    product.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=product.parent) as temporary:
        staged=Path(temporary)/"MCP"
        copy_verified(contents/"server",staged/"server",manifest["Server"]["Payload"])
        copy_verified(contents/"plugin/2027",staged/"plugin/2027",plugin["Payload"])
        shutil.copyfile(contents/"manifest.json",staged/"manifest.json")
        verify_authenticode(staged/"server/horizun-mcp.exe")
        verify_authenticode(staged/"plugin/2027/Horizun.Revit.dll")
        xml=ET.parse(addin)
        xml.find("AddIn/Assembly").text=str(product/"plugin/2027/Horizun.Revit.dll")
        registration.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=registration.parent) as registered_stage:
            descriptor=Path(registered_stage)/registration.name
            xml.write(descriptor,encoding="utf-8",xml_declaration=True)
            staged.rename(product)
            try:
                descriptor.rename(registration)
            except OSError:
                # This run owns the unpublished directory. Leave an existing registration untouched.
                product.rename(staged)
                raise
