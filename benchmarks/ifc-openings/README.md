# Native Codex and BSA on the same IFC coordination issue

Each agent receives the [same brief](brief.md), an issued model and two authorised openings. The two synthetic models use different rotations, origins, service dimensions, stations and project length units. Each includes an existing architectural aperture. The brief requests IFC4, a setting-out CSV and an editable DXF.

| Issued units | Native Codex | Codex with BSA | Automated checks |
| --- | ---: | ---: | --- |
| Metres | 150.83 s, 10 calls | 83.69 s, 14 calls | 10/10 for each arm |
| Millimetres | 183.86 s, 10 calls | 168.41 s, 18 calls | 10/10 for each arm |

Across these two runs, elapsed time fell from 334.69 s to 252.10 s (24.68%). BSA used 32 tool calls and native Codex used 20. Charging the additional 3.99 s warm BSA wheel install gives a 23.48% elapsed reduction. The earlier pilot ran without `pytest` in the shared EXPRESS environment. In that pilot BSA took 301.78 s to native Codex's 278.36 s, and the independent grader subsequently passed all four deliveries. There was one qualifying run per arm per case. The [measurement record](../../docs/evidence/ifc-opening-comparison.json) includes all trials, input and output digests, model settings, setup boundaries and four excluded shell preflights.

## Reproduce the comparison

Use an authenticated stock Codex CLI, two fresh Python environments with the same upstream package versions from the measurement record, and a separate grading environment with the pinned `bim`, `drawing` and `section` extras. Install the BSA wheel only in the candidate environment. Start the runner from a shell with the native environment or a neutral Python on PATH. The output root must be new and outside the BSA checkout. The tested host was Windows. Each model gets 720 seconds, a neutral project directory, identical instructions, disabled web search and the same upstream engines. The candidate additionally receives the BSA CLI and the project IFC authoring skill. Remote model responses and elapsed time can vary.

```powershell
python benchmarks/ifc-openings/run_pair.py --codex C:/path/to/codex.exe --native-python C:/envs/native/Scripts/python.exe --bsa-python C:/envs/candidate/Scripts/python.exe --out C:/evaluations/fresh-pair
```

For each trial, `work.txt` gives its project directory under the output root. Pick the final IFC, CSV and DXF named in that agent's `answer.txt`. For example, when they are under `issue` for the metre case, run the following from the checkout in the grading environment.

```powershell
$root = 'C:/evaluations/fresh-pair'
$work = Join-Path $root (Get-Content "$root/bsa/metre/work.txt" -Raw)
python benchmarks/ifc-openings/grade.py benchmarks/ifc-openings/metre $work "$work/issue/revised.ifc" "$work/issue/openings.csv" "$work/issue/wall-01/Drawing.dxf"
```

`grade.py` reopens the IFC4 and tests EXPRESS, original products and relationships, wall material at three depths, and host and opening identities. It compares the saved schedule and visible editable drawing entities against independently specified fixture dimensions at 0.5 mm tolerance. It returns exit 2 for failed checks. Review each DXF's rendered marks and dimensions and the written construction limits to complete the issued rubric. All four qualifying drawings and final statements were inspected. On the millimetre case BSA additionally attempted an optional native plot that failed in the sandbox. The [host DWG and PDF trials](../../docs/bim/IFC_SERVICE_OPENINGS.md) are separate.

The record pins the wheel and skill used for timing. The current checkout also supports IDS and independent web-ifc sections, writes `Body` explicitly for IFCs without a body subcontext and clarifies the skill's DXF-only route. The timing predates those changes.
