# Building Services Agent

I built this becuz my BIM course made me draw BIM models by hand and I hated it.

## What it does

- Reads the project brief and drawings, then flags missing dimensions and design assumptions.
- Runs building services calculations for HVAC, electrical, lighting, water and energy.
- Creates editable models and sheets, tracks revisions and checks the drawings against the calculations.

## Inputs and outputs

| | What goes in or comes out |
|---|---|
| Inputs | A brief, floor plans or an existing model, plus the design criteria and equipment data for the job. |
| Outputs | Depending on the workflow, an editable RVT, IFC or DWG, PDF sheets, calculation results, schedules and a record of checks still open. |

## Architecture

The AI host reads the brief and calls BSA tools through MCP. The same tools are available from the command line. BSA keeps track of sources, units and assumptions, then passes each task to a calculation engine or a drawing adapter such as Revit, AutoCAD or IFC. Reviewers can trace a result back to its inputs. [Supported workflows](docs/workflow/CANDIDATE_SUPPORT.md)

## Set it up

1. On Windows x64, download the named `building-services-agent-…-source.zip` asset from [GitHub Releases](https://github.com/LYUml/building-services-agent/releases).
2. Extract it into a writable folder and run `Setup.cmd` with internet access. For tools only, run `.\Setup.cmd --skip-floor` in PowerShell.
3. To run the included HVAC floor example, use activated Revit 2027 and AutoCAD with Core Console. Setup records the model and sheet paths in `.bsa/setup-result.json`.

[Installation options](docs/workflow/INSTALL.md) · [Start your own project](docs/workflow/START_USING.md)
