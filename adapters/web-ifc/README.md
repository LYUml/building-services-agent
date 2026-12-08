# Independent IFC opening readback

This optional adapter reopens the issued and revised IFC in That Open's
web-ifc 0.0.81 Node/WASM runtime. BSA supplies the authorised hosts, frames
and service dimensions from the issued model and CSV. The worker reads both
files independently, resolves void relationships and slices the actual wall
at 1%, 50% and 99% of its thickness. Shapely reconstructs material polygons
from those segments in wall coordinates. The checker compares the material
and each new hole's contour, so a displaced cut of equal area can fail.

```powershell
npm ci --prefix adapters/web-ifc --ignore-scripts --no-audit
bsa ifc-openings sections source.ifc requests.csv --out issue --tolerance-mm 0.5
```

Use the BSA environment with the opening extras and Shapely 2.2.0
(`.[spatial]`). Run inside the selected project scope. The command prints
its JSON result and reads existing files. The tolerance is an explicit
numerical comparison tolerance in millimetres. The independent cuts add
interoperability evidence at three depths. The main verifier separately
checks material volumes, service clearance, the original records and saved
drawings.

The Python reader and JavaScript worker ship in the BSA wheel. The MCP entry
is `bsa_section_ifc_openings`. Configure `--web-ifc-runtime` on the CLI or MCP
host for an npm installation outside the checkout. The earlier standalone
Python entry point delegates to the same reader.

The [upstream source](https://github.com/ThatOpen/engine_web-ifc/tree/43189a7d65cd6e471d3fb674939dd1844ee46ac6)
is licensed under [MPL-2.0](../../third_party/licenses/web-ifc-0.0.81.txt).
The package lock records the registry tarball integrity. The adapter calls
the distributed library unchanged. See [executed readback evidence](../../docs/evidence/web-ifc-openings.json).
