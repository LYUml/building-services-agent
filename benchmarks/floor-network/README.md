# Level 1 sales office supply branches

Use Autodesk's public mechanical systems lesson as the common source for a stock Codex run and a BSA run. The publisher supplies the mechanical RVT and its architectural RVT link in one ZIP. Both hashes, the work order, terminal duties and acceptance criteria are frozen in [brief.json](brief.json). The models stay in the local working directory. [Autodesk lesson](https://app.learn-one.autodesk.com/learn/ondemand/tutorial/review-and-understand-mechanical-systems)

```powershell
python benchmarks/floor-network/prepare_source.py runs/floor-network/stock/input
python benchmarks/floor-network/prepare_source.py runs/floor-network/bsa/input --archive runs/floor-network/source/training.zip
```

Each command requires a new destination. The host and architectural link must stay together with their original names. Open a disposable copy in native Revit. Keep the two benchmark arms independent.

## Native source observations

The Revit 2027.3 development preflight read the loaded architectural link, transformed room boundary segments, the bottom faces of ceilings, and the mechanical host's physical HVAC connectors. There are 16 bounded rooms, 11 ceilings and 44 existing MEP elements in the categories examined. The two Sales rooms each have a four-sided boundary and a linked ceiling at 2438.4 mm.

| Room | Linked room ID | Area from Revit (m²) | Ceiling ID | New diffuser duties (L/s) |
| --- | ---: | ---: | ---: | --- |
| Sales 010 | 376139 | 22.705465 | 372662 | 45 and 55 |
| Sales 011 | 376137 | 22.555727 | 372670 | 50 and 60 |

The pre-existing dining VAV has a rectangular supply discharge, six connected diffusers and two air inlets. Both target rooms start without diffusers. Original element identities and connections form the preservation control for the work order. The native family and duct inventory establishes which components can be placed. Newly placed equipment and its saved connections are assessed separately.
