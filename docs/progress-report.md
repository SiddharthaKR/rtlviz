# rtlviz progress report

## Status

Phase 1 is accepted and committed. P1-KI-01 is fixed and committed. Phase 2 is
accepted (2026-11-18) by the delegated reviewer; see the reviewer verdict at the
end of [phase-2-progress.md](phase-2-progress.md). Workflow: Codex edits the
Windows working copy (its sandbox cannot run WSL); the reviewer syncs to primary
WSL, runs all checks there, and commits accepted phases.
Phase 3 (zero-config + workspace index) and Phase 4 (VS Code extension shell)
are accepted 2026-11-19: 90 passed in primary WSL; extension compiles with 15 mocha
tests passing. Phase 4's VS Code WSL acceptance is manual (extension/MANUAL-ACCEPTANCE.md).
P5a (graph/SCC/delay-set timing, `rtlviz analyze`) and P13 (FSM extraction and timing,
`rtlviz fsm`, `gen --fsm`) are accepted 2026-11-19: 164 passed in primary WSL. Codex hit
its usage limit during the last review rounds; the reviewer finished the final P5a gate-naming
fix and P13 diagram wiring. v2 P11 (`rtlviz inst`/`tb`) is accepted 2026-11-19 (183 passed). Remaining v1: P5b (cone partition + Mermaid diagrams), P7 (path queries).
P3 reviewer round 2: **85 passed, 1 skipped (PyRPL)** on the preceding tree;
the reviewer confirmed all three no-config acceptance commands succeed.
Current changes distinguish full design tops from standalone child selections
using workspace parentage, with JSON/IR/page assertions. They await rerun.
No Python/Yosys/WSL tests ran locally.
P5a has not started.

Latest reviewer follow-up: the preceding primary WSL tree ran with **56 passed,
0 skipped**; PID and two_stage inventory facts/source links were reviewed and
regeneration was byte-identical. Full PyRPL generation succeeded in 10.6 seconds
but rendered unused library declarations and duplicate split stubs. Round 4 now
marks unreachable IR modules explicitly, limits active pages/index to reachable
inventory modules, and links split instances directly to independent child
pages. Rerun result: 59 passed in WSL; PyRPL now renders 46 pages. See `phase-2-progress.md`.

The remaining sections below describe the saved state before the 2026-11-18
implementation and are historical. The current user instruction overrides the
primary-checkout instructions: edit only the Windows mirror, do not commit.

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
