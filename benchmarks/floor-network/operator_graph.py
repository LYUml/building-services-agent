"""Wrap a locally reviewed stock Codex submission in a manual, path-bound Dynamo graph."""
import argparse
import hashlib
import json
from pathlib import Path
from textwrap import indent
from uuid import uuid4


def wrap(template, work, sha, output):
    work=work.resolve()
    body=(work/"edit.py").read_bytes()
    if hashlib.sha256(body).hexdigest()!=sha:
        raise ValueError("Submission differs from the operator-reviewed script")
    node=json.loads(template.read_text(encoding="utf-8"))
    if len(node["Nodes"])!=1 or node["View"]["Dynamo"]["RunType"]!="Manual":
        raise ValueError("Use the neutral single-node manual Dynamo frame")
    guard = """import clr, json, os, traceback
clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')
from Autodesk.Revit import DB
from RevitServices.Persistence import DocumentManager
doc = DocumentManager.Instance.CurrentUIApplication.ActiveUIDocument.Document
if os.path.normcase(doc.PathName)!=os.path.normcase(os.path.join(ROOT,'input','M04_01_2024_001.rvt')):
    raise ValueError('Incorrect active benchmark copy')
links=[v for v in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance) if v.GetLinkDocument()
       and os.path.normcase(v.GetLinkDocument().PathName)==os.path.normcase(os.path.join(ROOT,'input','Link Model 2024.rvt'))]
if len(links)!=1: raise ValueError('Missing or ambiguous benchmark architectural link')
link=links[0]
"""
    code="ROOT="+repr(str(work))+"\n"+guard+"\ntry:\n"+indent(body.decode("utf-8-sig"),"    ")
    code+="\n    execution={'finished':True}\nexcept Exception:\n    execution={'error':traceback.format_exc()}\n"
    code+="with open("+repr(str(output.with_suffix(".json")))+",'w',encoding='utf-8') as f:json.dump(execution,f,indent=2)\nOUT=execution"
    node["Nodes"][0]["Code"]=code
    node["Uuid"]=str(uuid4())
    node["Name"]="Benchmarked native model submission"
    node["View"]["NodeViews"][0]["Name"]=node["Name"]
    with output.open("x",encoding="utf-8") as f:json.dump(node,f,indent=2)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("template","work","output"):parser.add_argument(name,type=Path)
    parser.add_argument("--reviewed-sha",required=True)
    a=parser.parse_args()
    wrap(a.template,a.work,a.reviewed_sha,a.output)
