# rtlviz progress report

## Status (2026-11-19)

Workflow: implementers (Codex on the Windows mirror, or Claude subagents in per-phase git
worktrees next to it) never commit to the primary repo. The delegated reviewer (Claude) syncs
each phase to primary WSL `/home/siddhartha/rtlviz` (branch `phase-1`), runs the full suite there
with the PyRPL sources present, reviews against PLAN.md, and commits accepted phases.

### Accepted and committed in primary WSL

| Phase | Release | What | Commit | Evidence |
| --- | --- | --- | --- | --- |
| P1 | v1 | toolchain, frontend, split elaboration | `782c21f`, `31f2ff8` | phase-1-progress.md |
| P2 | v1 | IR, registers, Markdown inventory pages, `gen` | `5a5afba`, `af38e95` | phase-2-progress.md |
| P3 | v1 | zero-config `gen`, workspace index, stubs | `0ebd9ce` | phase-3-progress.md |
| P4 | v1 | VS Code extension shell (automated checks) | `0ebd9ce` | phase-4-progress.md |
| P5a | v1 | graph, SCC, delay sets, `analyze` | `ef1e3a6` | phase-5a-progress.md |
| P13 | v1 | FSM extraction/timing, `fsm`, `gen --fsm` | `ef1e3a6` | phase-13-progress.md |
| P11 | v2 | `inst`, `tb` skeletons | `f886f67` | phase-11-progress.md |

Latest full suite in primary WSL: **183 passed, 2 skipped** (the 2 skips are v1 goldens whose
assertions belong to other phases).

### Paused work in progress (not reviewed, not merged)

Each lives in its own git worktree next to the Windows mirror
(`C:\Users\siddh\Documents\Personal\RTLVIZ-<id>`, branch `<id>`). Treat as unverified until reviewed.

| Worktree | Phase | Scope |
| --- | --- | --- |
| RTLVIZ-p5b | P5b (v1) | cone partition (`blocks.py`) + Mermaid diagrams |
| RTLVIZ-p8 | P8 (v2) | register maps, PyRPL driver diff, TB register helpers |
| RTLVIZ-p10 | P10 (v2) | fixed-point/CDC/comb-loop warnings, VS Code diagnostics |
| RTLVIZ-p12 | P12 (v2) | `rtlviz lint` (MCP `rtl_lint` waits for P9) |

## Task backlog (for later)

Manual (needs a human):
1. P4 manual acceptance in VS Code WSL: install `~/rtlviz/extension/rtlviz-0.1.0.vsix`, set
   `rtlviz.pythonPath` to `~/rtlviz/.venv/bin/python`, follow extension/MANUAL-ACCEPTANCE.md.

Review/merge (reviewer):
2. Review each paused worktree: run `rtlviz-verify-wt.sh RTLVIZ-<id>`, check its
   docs/phase-<N>-progress.md claims against PLAN acceptance, merge into the mirror, run
   `rtlviz-integrate.sh <base>` in WSL, commit.
3. P12: apply the proposed AGENTS.md lint-loop rules from docs/phase-12-progress.md.

Remaining implementation, in PLAN build order:
4. P5b (v1) acceptance: PID diagram filter → error → P/I → sum → saturation with integrator
   recurrence; D path only with DERIVATIVE=1; no PyRPL diagram over 30 nodes.
5. P7 (v1): `path`/`cone`/`load` CLI, query pages, extension right-click commands; agrees with
   P5a/P5b; under 1 s on cached designs. Completes v1.
6. P9 (v2): `--format compact`, MCP stdio server (`rtl_ports`, `rtl_cone`, `rtl_path`,
   `rtl_regmap`, `rtl_summary`, plus `rtl_fsm`, `rtl_lint`); `mcp==1.9.4` is installed in the venv.
7. P14 (v2): facts snapshots, `rtlviz diff`, "Changes since last commit", `rtl_facts_diff`.
8. P15 (v2): value check / decision gate — stop and report to the user.
9. P6 (v2/M3): large designs at PyRPL scale.

Known follow-ups:
- Markdown escapes `_` as `&#95;` (renders correctly, hard to read in source).
- cocotb is not installed; generated cocotb tests are syntax-checked only.
- Codex usage limit was hit 2026-11-19 00:30 (reset 04:16).

Primary repository: `/home/siddhartha/rtlviz` in `Ubuntu-22.04` WSL.
Current branch: `phase-1`. Windows RTLVIZ is a mirror, not the working checkout.

## Completed work

| Deliverable | Evidence / status |
| --- | --- |
| Phase 1 toolchain, frontend, split elaboration | Commit `782c21f`: `phase 1: toolchain, frontend, split elaboration` |
| Phase 1 progress and release-consistency reports | Included in `782c21f` |
| P1-KI-01 fix | Commit `31f2ff8`: `fix: preserve slang split instance port widths` |
| Width-disagreement guard | Retained; injected-disagreement regression verifies it raises |
| Post-fix backend verification | Last recorded run: **22 passed**, `verification/ki01/green.txt` |
| Phase 1 acceptance | Tiny fixtures, PID, configured split PyRPL, cache checks and source-preservation evidence retained in `verification/phase1-final/` |
| v1/v2 release-consistency pass | Completed; see `release-consistency-review.md` |

### P1-KI-01 outcome

The generated stub declared `W=8` and `d[W-1:0]`: 8 bits by default. The primary
instance also carried `W=8`, but Yosys's post-slang hierarchy pass resized its
connections to 12 bits using the shared blackbox signature for the W=12 sibling.
The separate child used W=8 and correctly had 8-bit ports.

The fix applies `hierarchy -keep_portwidths` only to configured split elaboration's
slang primary. It preserves resolved instance widths while retaining the independent
child-width check. This was a small fix within the requested 30-minute timebox.
Evidence: `verification/ki01/before.json`, `red.txt`, and `green.txt`.

## Phase 2: saved versus outstanding

| Area | Saved state | Remaining work |
| --- | --- | --- |
| Interface design | `phase-2-contract.md` | Integrate against this contract; record justified changes |
| IR and register extraction | `backend/tests/test_loader.py` | Implement `ir.py`, `loader.py`, `regs.py`; verify source locations, parameters, widths, reset and enable semantics |
| Markdown inventory | `backend/tests/test_render.py` | Implement `render.py` and any templates; verify deterministic output, manual notes, source links and split provenance |
| CLI and retained stale results | `backend/tests/test_generate.py`; initial failing run in `verification/phase2/cli-red.txt` | Implement `gen` and generation orchestration; verify failed elaboration retains old facts with explicit stale metadata |
| Review artifacts | None generated | Generate PID and `two_stage` pages plus serialized IR |
| Phase 2 acceptance | Not run successfully | Integrate, run tests, inspect inventory and source-link targets, then present pages to the user |

The three Phase 2 test files and contract are uncommitted work. They are initial
specifications, not evidence that Phase 2 passes. No `loader.py`, `regs.py`,
`render.py`, or `generate.py` production implementation is currently saved in
`backend/rtlviz`. No inventory-page output has been verified.

The last recorded **22-passing-test result predates the added Phase 2 tests**;
it describes the completed Phase 1/fix suite, not today's entire working tree.
No new test suite was run while preparing this status report.

## Interruption and current constraints

Implementation was interrupted when automatic approval review hit a usage limit.
The attempted generation/CLI implementation command was rejected before execution.
WSL access now works; the checkout was inspected to confirm what is actually saved.
No sub-agents are currently running. Any resumed delegation must use fresh tasks
with the saved contract and current checkout as the source of truth.

Network remains off. Work must stay inside the repository. Do not install packages
or write to `~/tools`, `.bashrc`, or other external locations. Use the existing
OSS CAD Suite and Python venv, with temporary files under `.rtlviz/`.

## Next steps and review gate

1. Implement and test the IR loader and register mapping.
2. Implement and test deterministic inventory rendering from IR only.
3. Integrate `gen`, per-module stale retention, and split-child inventory pages.
4. Verify the integrated suite and regenerate unchanged inputs to check byte stability.
5. Generate pages for `red_pitaya_pid_block` and `examples/tiny/two_stage.sv`.
6. Stop for the user's inspection of ports, registers and source links **before Phase 3**.

Use only the v1 column of Decision 20. Do not add v2 analysis or claim timing,
FSM, register-map, or diagram functionality as part of Phase 2 inventory work.
