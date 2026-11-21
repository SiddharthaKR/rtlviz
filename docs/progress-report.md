# rtlviz progress report

## Status (2026-11-21)

Workflow: Codex implements on the Windows mirror (no worktree sprawl). The delegated
reviewer (Claude) verifies in primary WSL `/home/siddhartha/rtlviz` with the real PyRPL
sources and commits accepted phases. When Codex is blocked (usage limit, or it cannot run
pyslang/pytest), the reviewer fixes the code directly and records that in the phase verdict.

### Accepted and committed in primary WSL

| Phase | Release | What | Commit | Evidence |
| --- | --- | --- | --- | --- |
| P1 | v1 | toolchain, frontend, split elaboration | `782c21f`, `31f2ff8` | phase-1-progress.md |
| P2 | v1 | IR, registers, Markdown pages, `gen` | `5a5afba`, `af38e95` | phase-2-progress.md |
| P3 | v1 | zero-config `gen`, workspace index, stubs | `0ebd9ce` | phase-3-progress.md |
| P4 | v1 | VS Code extension. Real VS Code acceptance passed 2026-11-21 | `0ebd9ce`, `3a1ba96` | docs/verification/vscode |
| P5a | v1 | graph, SCC, delay sets | `ef1e3a6` | phase-5a-progress.md |
| P5b | v1 | cone partition, Mermaid diagrams | `5c1da40` | phase-5b-progress.md |
| P7 | v1 | path/cone/load queries (**v1 complete**) | `684b419` | phase-7-progress.md |
| P13 | v1 | FSM extraction and timing | `ef1e3a6` | phase-13-progress.md |
| P8 | v2 | register maps, PyRPL driver diff (206 matches, 1 genuine conflict) | `cc956a3` | phase-8-progress.md |
| P9 | v2 | compact output, stdio MCP server, 9 `rtl_*` tools, paging | `cb16066`, `da42d70` | phase-9-progress.md |
| P10 | v2 | fixed-point/CDC/comb-loop warnings, VS Code diagnostics | `18af5bf` | phase-10-progress.md |
| P11 | v2 | `inst`, `tb` skeletons | `f886f67` | phase-11-progress.md |
| P12 | v2 | `rtlviz lint`, AGENTS.md lint-loop rules | `e82bbf1` | phase-12-progress.md |
| P14 | v2 | facts snapshots, `rtlviz diff`, `rtl_facts_diff` | `4b6887c` | phase-14-progress.md |
| P15 | v2 | value check: 3 question sets, CLI/MCP/no-tool runs | `6f8f57e`..`860c348` | eval/results.md |

Latest full suite in primary WSL: **487 passed, 2 skipped**. Extension: 25 mocha tests plus
the real VS Code integration run (`extension/integration/run.js`).

### In progress
- P6 (Milestone 3, large designs). Implemented and committed, with reviewer fixes;
  the fast suite is green. Full PyRPL `gen`: about 195 s and 4.7 GB peak. Every
  DSP/top/instance page now has timing; pages where the condition budget ran out
  are marked provisional. Remaining before acceptance: the real-PyRPL test,
  the full suite and the edited-file path (see phase-6-progress.md).
- Local-model evaluation with Ollama (qwen3:8b, gemma4-e4b), with and without the rtlviz
  tools, harness in `rtlviz-workbench/local-eval`.

## Task backlog
- Fixed-point warnings on arithmetic-cell MSB drops (e.g. `acc <= acc + u`) report the IR
  line marked "approximate". Verify the source assignment to make them exact.
- Markdown escapes `_` as `&#95;` (renders correctly, hard to read in source).
- cocotb is not installed; generated cocotb tests are syntax-checked only.
- The installed `mcp` 1.9.4 is incompatible with pydantic 2.14, so rtlviz ships its own
  stdio MCP transport. Revisit if the venv is upgraded.
- Manual: delete the old `RTLVIZ-p*` worktree folders next to the mirror (removal was
  blocked for the reviewer).

Primary repository: `/home/siddhartha/rtlviz` in `Ubuntu-22.04` WSL. Windows RTLVIZ is a mirror.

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
