# VS Code acceptance (2026-11-21, delegated reviewer, unattended)

Real VS Code 1.146 on Windows ran `extension/integration/run.js` through
`--extensionTestsPath`. The backend runs in WSL Ubuntu-22.04 through the new
`rtlviz.wslDistro` setting, which translates paths both ways. The workspace
holds copies of `two_stage.sv` and `cdc_acc.sv`, plus an `rtlviz.yaml`.

| Step | Command | Result |
|---|---|---|
| 1 | Show Architecture (CodeLens arguments) | page with a Mermaid diagram, "misaligned" |
| 2 | Show Drivers on `b` | cone query page |
| 3 | Trace Path (quick pick x → b) | path page, delay 2, misaligned |
| 4 | Check Warnings on cdc_acc | Problems: line 9 CDC "acc -> y without two consecutive destination flops", line 8 MSB drop (accumulator wrap) |
| 5 | Generate All + Open Index | index.md |

Raw results are in `integration-results.json`; screenshots are 01-05.

Re-run from Windows PowerShell with `extension/integration/launch.ps1`.
Edit its paths for your machine, and pre-seed the test profile so the
first-run onboarding is not shown.
