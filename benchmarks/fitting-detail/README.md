# Duct transition model and drawing comparison

One native Codex session and one with BSA received the same [brief](brief.md) and [SI source](source.json). Both had the same isolated CadQuery/OCP and general Python engines. The supplied engineering tolerance was 0.01 mm. The [scoring criteria](criteria.json) were written before either session ran.

| Session | Elapsed time | Tool calls | Saved-file and handoff checks |
| --- | ---: | ---: | ---: |
| Native Codex | 267.20 s | 25 | 9/9 |
| Codex with BSA | 119.42 s | 17 | 9/9 |

Each file reopens as a hollow solid with a 420 × 260 mm clear inlet, a 250 mm clear outlet and 490 mm overall length. Both DXFs preserve editable collar outlines and dimension values. The native drawing also provides an axial dimension chain and more explicit dimension leaders. BSA subsequently added editable dimensions measured from the STEP collar junctions, then reopened and plotted the improved drawing in AutoCAD. The timing above applies to the original measured wheel. [Trial evidence](../../docs/evidence/fitting-detail-comparison.json)

Use the same two environments and authenticated Codex CLI as the [IFC opening comparison](../ifc-openings/README.md). Add `--suite fitting --cadquery-python <isolated-python>` to the paired runner command and select a fresh external output directory. Run the independent grader from an environment with ezdxf and Shapely, naming the STEP, DXF and final answer from each trial.

```powershell
python benchmarks/fitting-detail/grade.py WORK_DIR OUTPUT.step OUTPUT.dxf TRIAL/answer.txt --cadquery-python C:/envs/cadquery/Scripts/python.exe
```

The grader slices the submitted STEP using the two measured end-cap centres, tests successive sections through the taper and both straight collars, and compares DXF entities and dimension values. Read the rendered drawing and final statement to assess legibility and scope. This synthetic pair measures one drawing task. [Engineering integration and scope](../../docs/workflow/COORDINATION_TOOLS.md)
