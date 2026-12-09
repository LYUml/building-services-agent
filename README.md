# Building Services Agent

I built this becuz my BIM course made me draw BIM models by hand and I hated it.

## Capabilities

- Reads the project brief and drawings, then flags missing dimensions and design assumptions.
- Runs building services calculations for HVAC, electrical, lighting, water and energy.
- Creates editable models and sheets, tracks revisions and checks the drawings against the calculations.

## Inputs and outputs

### Inputs

- Project brief and design criteria
- Reference floor plans or an existing building model
- Equipment specifications and calculation inputs for the selected system

### Outputs

Depending on the workflow, BSA produces:

- Editable BIM models (RVT or IFC) or CAD drawings (DWG)
- Drawing sheets for review (PDF)
- Calculation results and equipment schedules
- Verification records with outstanding review items

## Architecture

```text
building-services-agent/
├── .agents/skills/    Task instructions for the AI host
├── src/bsa/
│   ├── _platform/     CLI and MCP entry points
│   ├── _workflow/     Project workflows and delivery checks
│   ├── _cad/          Drawing authoring
│   ├── _bim/          BIM authoring
│   └── _networks/     Duct and pipe network calculations
├── contracts/         Shared engineering data schemas
└── adapters/          Integrations with Revit and external tools
```

[Supported workflows](docs/workflow/CANDIDATE_SUPPORT.md)

## Installation

1. On Windows x64, download the named `building-services-agent-…-source.zip` asset from [GitHub Releases](https://github.com/LYUml/building-services-agent/releases).
2. Extract it into a writable folder and run `Setup.cmd` with internet access. For tools only, run `.\Setup.cmd --skip-floor` in PowerShell.
3. To run the included HVAC floor example, use activated Revit 2027 and AutoCAD with Core Console. Setup records the model and sheet paths in `.bsa/setup-result.json`.

[Installation options](docs/workflow/INSTALL.md) · [Start your own project](docs/workflow/START_USING.md)
