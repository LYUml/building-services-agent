"""Submit a BSA-owned external command to a dedicated Revit process using pyRevitRunner."""
import json
from pathlib import Path
import subprocess
from textwrap import indent
import time
import xml.etree.ElementTree as ET

from .source_refs import file_hash


RUNNER_SHA256 = "257ee47cedb556465e998de52297f93769dd912378659ba8249fb069053adf6d"


def start(directory, revit, runner, job, body):
    """Internal controller used by fixed engineering operations. No global add-in registration."""
    directory, revit, runner = (Path(p).resolve() for p in (directory, revit, runner))
    if not revit.is_file() or revit.name.lower() != "revit.exe" or file_hash(runner) != RUNNER_SHA256:
        raise ValueError("The installed Revit host and pinned pyRevitRunner build are required")
    directory.mkdir(parents=True, exist_ok=False)
    script = directory / "Issue.py"
    # Exit only this newly launched, empty session, after its own documents have closed.
    finish = ("finally:\n"
              "    if __revit__.ActiveUIDocument is None and __revit__.Application.Documents.Size == 0:\n"
              "        from Autodesk.Revit import UI\n"
              "        exit_id = UI.RevitCommandId.LookupPostableCommandId(UI.PostableCommand.ExitRevit)\n"
              "        if __revit__.CanPostCommand(exit_id): __revit__.PostCommand(exit_id)\n")
    script.write_text("# coding: utf-8\nJOB = " + repr(job) + "\ntry:\n" + indent(body,"    ") + "\n" + finish,
                      encoding="utf-8")
    xml = ET.Element("RevitAddIns")
    addin = ET.SubElement(xml, "AddIn", Type="Application")
    for key, value in (("Name","pyRevitRunner"),("Assembly",str(runner)),
                       ("AddInId","D49D3677-61C4-47A8-BFFF-49E6616D54C1"),
                       ("FullClassName","PyRevitRunner.PyRevitRunnerApplication"),("VendorId","eirannejad")):
        ET.SubElement(addin,key).text = value
    ET.ElementTree(xml).write(directory/"PyRevitRunner.addin", encoding="utf-8", xml_declaration=True)
    journal = directory/"BSA batch.txt"
    journal.write_text(
        "' BSA private native API job\nDim Jrn\nSet Jrn = CrsJournalScript\n"
        'Jrn.RibbonEvent "TabActivated:Add-Ins"\n'
        'Jrn.RibbonEvent "Execute external command:CustomCtrl_%CustomCtrl_%Add-Ins%pyRevitRunner%PyRevitRunnerCommand:PyRevitRunner.PyRevitRunnerCommand"\n'
        'Jrn.Data "APIStringStringMapJournalData" _\n , 5 _\n'
        f' , "ScriptSource", "{script}" _\n , "SearchPaths", "" _\n , "Models", "" _\n'
        f' , "EngineConfigs", "{{""full_frame"": true}}" _\n , "LogFile", "{directory / "native.log"}"\n',
        encoding="utf-8")
    return subprocess.Popen([str(revit),str(journal)],cwd=directory)


def wait(receipt, process, timeout=600):
    receipt = Path(receipt)
    deadline = time.monotonic() + timeout
    while not receipt.exists():
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f"Revit did not return {receipt.name}. Inspect the private batch journal.")
        time.sleep(0.5)
    result=json.loads(receipt.read_text(encoding="utf-8-sig"))
    if "error" in result:
        raise ValueError(result["error"])
    return result
