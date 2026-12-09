# Manufacturer reports to an editable diffuser schedule

## December 2026 comparison

| Candidate and agent | Agent seconds | Tool calls | Correct cells after native DWG reopen |
| --- | ---: | ---: | ---: |
| Previous candidate, stock Codex | 144.64 | 11 | 18 / 18 |
| Previous candidate, BSA | 188.80 | 23 | 18 / 18 |
| Issued application, stock Codex | 180.98 | 18 | 18 / 18 |
| Issued application, BSA | 128.67 | 20 | 18 / 18 |

The issued BSA schedule includes report IDs in each row and a source index on the sheet. The product module also rejected a mismatched neck, a mismatched duty and a swapped report before creating a sheet. The two issued plots used A4 at 1:1. These timings cover individual task runs. The release checker accepts both split and combined model/module columns. [Native grades and source hashes](../../docs/evidence/windows-drawing-release-beta4.json) · [BSA plot](https://github.com/LYUml/building-services-agent/releases/download/v0.1.0-beta.4/HV-02-BSA.pdf) · [Stock Codex plot](https://github.com/LYUml/building-services-agent/releases/download/v0.1.0-beta.4/HV-02-stock-Codex.pdf)

## Reproduction

The work order asks an agent to issue HV-02 using two actual Krueger GRD reports. Both arms receive the same PDFs, marked selections, brief, model, reasoning effort and access to common CAD and PDF libraries. A clean BSA installation supplies the engineering tools to its arm. Each run starts in a new workspace with web search disabled. [Work order](brief.md)

Copy the marked selections and the two pinned PDFs into an input directory. The runner checks the SHA-256 of all three files. The 112 CFM report prints a low-flow NC summary value despite showing a dash in the performance table. Both reports identify horizontal throw at a terminal velocity of 50 fpm. [Marked selections](selection.json) · [112 CFM report](https://raw.githubusercontent.com/LYUml/k-select-agent-toolkit/3eecd3710e976927c4b7c639900e833d12150453/tests/fixtures/1400-8in-112cfm.pdf) · [300 CFM report](https://raw.githubusercontent.com/LYUml/k-select-agent-toolkit/3eecd3710e976927c4b7c639900e833d12150453/tests/fixtures/1400-8in-300cfm.pdf)

Run `run_issue.py --codex CODEX --python PYTHON --arm stock --inputs INPUTS --work STOCK`, then run the BSA arm with its own Python interpreter, `--arm bsa` and a fresh workspace. Both agents submit their editable DXF and fixed plot window. Run `check_issue.py WORK NATIVE_OUT ACCORECONSOLE` for each submission. The operator saves and reopens the DWG using AutoCAD, compares editable entities, plots at 1:1, measures the printed reference and checks each of nine cells in both selection rows. Review the resulting PDFs at their intended size. The elapsed agent time excludes the common native operator.
