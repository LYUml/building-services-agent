# Install the prerelease

On Windows x64, download the named `building-services-agent-…-source.zip` asset from the selected
[release assets](https://github.com/LYUml/building-services-agent/releases). Extract
it into a writable folder and double-click **Setup.cmd**. Keep that folder in place.
The first run needs internet access for the pinned drawing engines, Python packages and the public Autodesk
sample. Setup reuses a compatible Python 3.12 or downloads and verifies a private
copy under `%LOCALAPPDATA%\BSA\runtimes`. The archive includes the room engine
and immutable reference library. You can install it on a PC without Git.

```powershell
.\Setup.cmd
.\Setup.cmd --profile hvac --project-root "C:\Projects\My building" --autocad "C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe"
```

The HVAC profile installs the room engine, drawing tools, MCP server, project skills and a
private, pinned pyRevit runner. With an activated Revit 2027 and AutoCAD Core Console,
Setup downloads the verified public Sales Office model and issues the complete floor in
dedicated background documents. It records the output paths in `.bsa/setup-result.json`.

The standard Windows profile uses the vendor installer for the signed live Revit MCP bridge.
When both application-data roots are redirected, Setup extracts the same signed 2027 release into
that profile, verifies the vendor payload hashes and registers the add-in there. It reads the
installer with a pinned console utility. [Installer reader source](https://github.com/jrathlev/InnoUnpacker-Windows-GUI/tree/aa211ee002394ce74dcffa2c35aac22454deaf06/innounp-2)

Open the RVT identified by `floor_model` with its architectural link beside it. Its native
whole-storey sheet shows the 16 linked rooms, the existing air distribution and the two new
VAV branches. The storey schedule covers rigid ducts, flexible ducts and air terminals.
The enlarged Sales 010 and 011 detail, `issue/sheet/Drawing.dwg`, carries the setting-out
dimensions, equipment marks and the two primary supply interfaces. The `floor_plot`
field points to the full-size AutoCAD paper-space plot. The delivery receipt records the
native reopening, individual sheet hashes and measured drawing-border lengths.

Use `--skip-floor` to install the tools only, `--profile cad` for the drawing profile, and
`--revit` for an existing Revit 2027 executable outside its usual location.
Both setup profiles install the manufacturer-report and vector-chart dependencies. BSA includes the GRD verifier, DIALux room-summary reader, CAD inventory/editor, fan-curve calibration, view packing and label placement code.
[Floor workflow and host settings](COORDINATION_TOOLS.md)
The HVAC profile also installs a private CadQuery worker and a hash-verified Node/web-ifc reader, plus IFC, IDS and BCF packages. These are larger downloads on first setup. Other simulation solvers remain opt-in; see [capabilities](CANDIDATE_SUPPORT.md).
Only one detected AutoCAD installation is selected automatically. With multiple
installations, pass `--autocad` explicitly. No detected AutoCAD means native DWG
execution remains unavailable; a successful MCP setup does not claim otherwise.
For independent DWG readback, build the optional worker as described in
[Drawing document](../cad/DRAWING_DOCUMENT.md), then pass both `--dwg-dotnet`
and `--dwg-worker` with absolute paths to `Setup.cmd`. Setup checks the paths
and writes them into the selected project's MCP profile.

Setup creates `.bsa/venv`, verifies pinned direct dependencies, runs the existing
MCP contract audit and a real stdio handshake plus read-only catalogue call.
It writes receipts in `.bsa`, then installs/refreshes only the known BSA entry in
the selected project's `.codex/config.toml`, preserving unrelated settings and
making backups. An unfamiliar launcher is rejected for manual reconciliation.
It also installs all 11 bundled skills into the selected project's
`.agents/skills`. Each receives the actual source/Python/project context so its
documentation and commands remain usable outside the source repository.
`.agents/bsa-skills.json` records managed hashes: unchanged managed skills can
be updated; edited or unrelated conflicting skills cause an early error before
dependency installation or configuration changes. Unrelated skills are retained.
In the source repository itself the original skills are used without rewriting.
Generated skills and their ownership file contain local paths; keep them local.
Open that project in Codex and review normal project trust; other MCP hosts can
reuse the saved command, args, cwd and environment. Host UI connection is a
separate check. Never select an archived workspace.

Current release archives include committed-file identities and the reference bytes.
Setup verifies them locally. Git checkouts use their own history. Rerunning setup reuses its isolated environment and
refreshes pinned dependencies; logs and historical engineering runs are retained.
No existing `.venv` is changed. To start over, extract into a fresh folder rather
than deleting user data. Do not move an installed Python virtual environment.

The source ZIP includes the runtime, contracts, samples and project skills.
Native checks cover the declared two-room work order. Inspect the plot and
apply the project's engineering criteria before issuing a drawing.
The [beta.3 installation and native acceptance record](../evidence/windows-floor-release-beta3.json)
identifies the tested download, model, plots, room areas and measured branch flows.
## Historical CAD evidence in source archives

Source archives omit the historical CAD artifacts marked `export-ignore` in
`.gitattributes`. The Git checkout preserves those artifacts and their original
receipt hashes. Executable tests use the separate synthetic regression fixtures.
