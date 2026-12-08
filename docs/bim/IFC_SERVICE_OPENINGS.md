# IFC4 service openings and setting-out elevations

Given an issued IFC and a CSV of authorised wall/service pairs, BSA produces
a revised IFC4 with editable void features, an opening schedule and a dimensioned
wall elevation for each host. A separate verification command reopens the files.
The host can also produce DWG and fixed-scale PDF with AutoCAD Core Console.

```powershell
python -m pip install -e ".[bim,clash,drawing,drawing-labels]"
python examples/ifc-openings/make_example.py runs/opening-input
bsa ifc-openings run runs/opening-input/source.ifc runs/opening-input/requests.csv --out runs/opening-issue
bsa ifc-openings verify runs/opening-input/source.ifc runs/opening-input/requests.csv --out runs/opening-issue
```

For another project, set host `BSA_PROJECT_ROOT` to its existing directory and
use that project's paths. Add `--autocad <path-to-accoreconsole.exe>` on
`run` for native sheets. The output directory must be new. Through MCP use
`bsa_author_ifc_openings` and `bsa_inspect_ifc_openings` with project-relative
`source`, `requests` and `out`. Set `native_sheets` on the write call when the
host has configured AutoCAD.

| Request CSV column | Meaning |
| --- | --- |
| `mark` | Unique coordination mark on the model, drawing and schedule |
| `wall_guid`, `service_guid` | Issued IFC identities for the host and crossing |
| `shape` | `rectangle` around a rectangular or round section, or `circle` around a round section |
| `clearance_mm` | Target gap on **each side** of the modelled outside section |
| `basis` | Project instruction, assumption or drawing reference for the reservation |

The wall must have an upright local frame and a rectangular gross body.
The pipe or duct must extend beyond both wall faces with one constant, normally
crossing rectangular or circular extrusion. The reader resolves nested placements,
profile offsets, either extrusion sense and project length units. Existing wall
openings are included in the material check and in the mid-wall section shown
on the sheet. Every requested cut must lie inside the host and be separate
from the other requested cuts. A schedule row reports centre station along wall
X and height above the wall base, both measured from the gross bottom-left datum.
IFC clearance properties carry the project length unit.

## What the tools measure

- IfcOpenShell 0.8.5 creates each swept profile, placement, property set and
  `IfcRelVoidsElement`. Reopening checks its host-relative placement, semantic
  through-opening type, service identity and schema including EXPRESS rules.
  Original STEP records and pre-existing features are checked against the issued
  file. The IFC4 exchange definition assigns the opening to its voided host.
  [IFC4 opening semantics](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcproductextension/lexical/ifcopeningelement.htm) · [IfcOpenShell feature API](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_feature/index.html)
- Manifold3D 3.5.4 intersects independently reopened solids. The checks include
  full-depth removed volume, residual material, service clearance and the
  symmetric material difference between the requested revision and the saved wall.
  Curved faces use the repository's pinned chord and angle settings.
- textalloc 1.2.4 places the marks. ezdxf 1.4.5 saves editable geometric outlines,
  leader lines and text. The earlier drawing verifier replays the layout and
  checks the saved entities. With AutoCAD configured, it also checks the
  independently reopened DWG export and a physical reference on the plotted PDF.

The generated example is a software coordination exercise. Clearance in this
workflow is measured from the represented pipe or duct. Structural approval,
firestopping, acoustic treatment, sleeves, insulation allowances and site
dimensions require project-specific evidence. Other crossings, oblique runs,
slabs and arbitrary external profiles require a separate assessment.

The [native trial](../evidence/ifc-service-openings.json) records the exact
files, measurements and visual review for the generated example.

### Issued information requirements

Install the optional `ids` extra and run the following on an existing issue.
It generates a buildingSMART IDS 1.0 specification for each authorised GUID,
then executes IfcTester 0.8.5. Each specified opening must occur once and have
the issued name, tag, opening type, wall and service identity, basis and typed
per-side clearance. IDS length values use SI metres. The report retains failed
requirements and the command returns a nonzero status for an incomplete issue.
[buildingSMART IDS standard](https://www.buildingsmart.org/standards/bsi-standards/information-delivery-specification-ids/)

```powershell
bsa ifc-openings ids runs/opening-input/source.ifc runs/opening-input/requests.csv --out runs/opening-issue --audit-out runs/opening-ids
```

## Independent engine and public model

The optional [web-ifc adapter](../../adapters/web-ifc/README.md) checks each
hole with a second IFC geometry engine. On the buildingSMART wall/window
example, the wall is 3 m long, 0.3 m thick and 2 m high. The file includes an
`IfcProjectLibrary` as well as the project. IfcOpenShell 0.8.5's native
shape converter reported ambiguous context and returned 3000 m for that wall.
The opening adapter isolates the spatial project's context in a private
geometry copy. It writes the revision from the complete issued IFC and
checks all original records, including the library and window.

Download the public file, prepare a separate copy with the test pipe, then
run the same authoring command and independent check. The pipe's 160 mm outside
diameter, position and 20 mm clearance are synthetic inputs. The 200 mm circular
opening is separate from the original window. The [cross-engine evidence](../evidence/web-ifc-openings.json)
includes the exact source hash, contour differences, measured clearance and native sheet.
The original wall/window example is by buildingSMART International Ltd.,
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Pinned source IFC](https://github.com/buildingSMART/Certification-datasets/blob/5030f652e85d3e679b392fcb38bfa3328d6d9f79/IFC%204.0.2.1%20%28IFC%204%20ADD2%20TC1%29/ISO%20Spec%20-%20ReferenceView_V1.2/wall-with-opening-and-window.ifc)

```powershell
python benchmarks/ifc-openings/buildingsmart_case.py path/to/wall-with-opening-and-window.ifc runs/public-input
bsa ifc-openings run runs/public-input/source.ifc runs/public-input/requests.csv --out runs/public-issue
python adapters/web-ifc/check_openings.py runs/public-input/source.ifc runs/public-input/requests.csv runs/public-issue --tolerance-mm 0.5
```
