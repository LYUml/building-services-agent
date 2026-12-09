# Real AutoCAD source intake through a reused upstream backend

BSA includes the WCS entity, layer, dimension, hatch and geometric measurement code from U-C4N/Autocad-MCP commit `6f6a538255ca9f885232e845ac32f10b4433fe3e` under its MIT licence. BSA applies these readers to a guarded native DXF export in the selected project. The package supplies the implementation and Setup installs ezdxf. [Source manifest](../../src/bsa/_cad/uc4n/upstream.json)

## Host usage

```powershell
$env:BSA_PROJECT_ROOT='C:/ABSOLUTE/COURSEWORK'
python -m bsa.autocad_source run C:/ABSOLUTE/COURSEWORK/source.dwg --out C:/ABSOLUTE/COURSEWORK/fresh-inspection --autocad "C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"
python -m bsa.autocad_source verify C:/ABSOLUTE/COURSEWORK/fresh-inspection
```

The source is copied before native export and the isolated active-document path
is checked before DXFOUT. The DXF backend receives a separate exported copy.
Source, engine and method hashes, native intake, worker output, raw inspection
and artifact hashes remain in the selected project. The verifier independently
re-reads exported handles/types/layers and layout names and checks current
provider/dependency identity. Failed worker/native evidence remains failed.
This is a host CLI/library path; no new client MCP tool or desktop setup is claimed.

## Actual same-source result

On the HVAC project original source DWG, the adapter preserves original bytes and
matches 3,894 model-space entity handles/types/layer assignments, 16 layers and
three layouts. Header INSUNITS=4 reports millimetres; it does not independently
prove actual building dimensions or physical scale. Blocks/attributes, layout
and other raw metadata are available for interpretation; nested block/proxy/
xref geometry and paper-space contents/plot scale are not fully accepted.
Five tests use the pinned backend with a synthetic DXF to exercise block and
layout coverage, source and result tampering, the CLI and project confinement.
With `BSA_TEST_AUTOCAD=1`, a sixth uses AutoCAD Core Console to export the
repository's synthetic DWG, verifies the independently read inventory and
compares the original drawing and export copies byte for byte.

## Other candidate's actual failure

The pinned dcc-mcp-autocad 0.1.3 trial used commit
d2acd4859b5a724b6032bd3044684291972a26e2, dcc-mcp-core 0.20.36 and
dcc-mcp-server 0.20.53 in an isolated ignored environment. Import of its framework
_core failed under host Application Control, before any native AutoCAD call.
The source remained unchanged. No policy override, DLL renaming, security-setting
change or success claim was used. This result does not mean AutoCAD itself failed;
the existing native exporter completed on the same source. That framework path
is not selected for this host at present.

This milestone establishes source intake only. Actual engineering changes,
editable DWG write/reopen and every required scale/visual plot remain the next
real-task gate. All original ordinary gaps and complete Hong Kong/engineering
acceptance remain pending. Public evidence is aggregate only; private source,
raw inventory and runtime records remain ignored in the project.
See ../evidence/autocad-source-provider.json and AUTOCAD_PRIORITY.md.

The subsequent [schedule writer comparison](AUTOCAD_SCHEDULE_PROVIDER.md) now
executes bounded changes, native reopening and scoped visual review. The intake
checkpoint above retains its original narrower scope.
