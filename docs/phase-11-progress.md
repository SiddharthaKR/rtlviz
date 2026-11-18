# Phase 11 progress: instance template and testbench skeleton [v2 / M2]

Branch `p11` (worktree `RTLVIZ-p11`). Not committed; for reviewer merge.

## Implemented

- `rtlviz inst <files> --module M [-G K=V] [--instance NAME] [--net-type logic|wire] [--out FILE] [--allow-stale]`
  prints one JSON object whose `text` is a ready-to-paste instantiation:
  every parameter at its elaborated IR value (named association), every port
  connected by name, and connecting-signal declarations with the exact IR port
  range (`[left:right]`, including ascending ranges) and signedness. `parameters`
  and `ports` are also returned as data.
- `rtlviz tb <files> --module M --style sv|cocotb [--out DIR] [--simulator icarus|verilator] [--allow-stale]`:
  - SV: `tb_<M>.sv` with `` `timescale 1ns/1ps ``, signal declarations, DUT
    instance, one clock generator per clock port (period from
    `rtlviz.yaml clocks.<port>.period_ns`, default 10 ns), `rtlviz_reset()` task
    with the polarity found by register analysis, `$dumpfile/$dumpvars`, timing
    facts comments, and `` `include "tb_<M>_stimulus.svh" ``. The stimulus stub
    (idle input values, reset, 10 cycles, `$finish`) is created once and never
    overwritten. The response includes suggested `verilator` and `iverilog`
    command lines.
  - cocotb: `test_<M>.py` (clock start, reset coroutine, port-width constants,
    `PORTS`, `PARAMETERS`, `CLOCK_PERIODS_NS`, timing comments) and a
    `Makefile` (SIM icarus or verilator; parameters via `-P<top>.<K>=` /
    `-G<K>=`; cocotb 1.x and 2.x variable names). The section between the
    `RTLVIZ STIMULUS` markers is created once and preserved on regeneration;
    a pre-existing test without markers is refused (`stimulus_markers_missing`),
    never overwritten.
  - Register helpers: not implemented (they follow P8). The skeleton says
    "unavailable until register maps (Phase 8)" and the JSON has
    `register_helpers: "unavailable: ..."`.
- Config: `clocks` is no longer a deferred key. It is validated as
  `{<port identifier>: {period_ns: <positive number>}}` (category 2,
  assumptions, already classified in config.py) and is used only by `tb`.
  A `clocks` entry naming a non-clock port yields a JSON warning.
- CLI contract: both commands print exactly one JSON object on stdout, logs on
  stderr, nonzero exit on failure. Error envelopes carry `stage`/`code`
  (`config`, `yosys`, `stale_result`, `incomplete_interface`,
  `stimulus_markers_missing`, `name_collision`) plus revision metadata.

## Rules as implemented

Freshness (D10, PLAN 9.4 / P11). A successful elaboration is fresh. Each
success stores its IR at `<cache-dir>/<digest(module, scope)>.skeleton.json`.
On elaboration failure, the retained IR (or the `gen` output's
`design_ir.json`, if its top/scope match) is passed through the existing
`generate.failed_design()` to obtain stale status, `based_on_revision`,
`current_revision` and `changed_files`. Without `--allow-stale` the command
fails with `stale_result`; with it, every generated file header carries
`WARNING: STALE RESULT`, both revisions, changed files and the current error.
With no retained success, the elaboration error is returned. `--allow-stale`
never waives interface completeness and never authorizes LATENCY.

Interface completeness. Ports need a known direction, width/range and
signedness; parameters need `parameter_source != unavailable` and an exact
literal form. Blackboxes and generated missing-module stubs (unknown
interfaces) are refused with `incomplete_interface` and a per-item list;
nothing is invented. Yosys JSON string parameters are quoted; a bit-string
with the trailing-space marker is restored as a string.

Clocks. Ports resolved by P5a's `ClockResolver` (buffers/inverters traced) as
register clock sources (`symbolic_clock_ports`), with active edges from
`clock_provenance`. If analysis fails, the resolver runs on the module's own
registers.

Reset polarity. For each inventoried register with a sync/async reset (absorbed
data-mux SRSTs excluded, as in graph.py), the reset pin is traced through
`$not/$logic_not` (invert), buffers, and 1-bit `$eq/$ne` against a constant to
an input-port bit; the polarity is `reset_active` XOR inversions. Child-instance
evidence maps through the exact instance connection bits. Conflicting evidence,
or a P5a reset port without traceable evidence, is listed and not driven by
`rtlviz_reset()`. Derived resets (e.g. Yosys `combine_resets`) are not used as
evidence.

LATENCY. Emitted (SV `localparam int`, cocotb constant; `LATENCY` for a
single-output module, else `LATENCY_<output>`) only when all of the following
hold, otherwise a "LATENCY withheld because" list plus the per-input delay table
is written:
- the result is fresh and register analysis completed (no timeout);
- the output alignment is `aligned` and no provisional flag is present
  (`delays_provisional`, `kind_provisional`, `analysis_incomplete`,
  `alignment_provisional`);
- every reaching pair is `exact`, has no unmodeled routes (the comment lists
  unmodeled route types and modeled bypass delays, and states that a known
  bypass does not justify a constant), is single-domain, not FSM-gated, and is
  **ungated**.
The ungated requirement is how the "fresh + complete facts" rule is honoured
with the current analyzer: per-fact status (D11 v2) is not implemented, and
stage-indexed conditions (D4 v2) are not computed. For an ungated pair the
structural DP result is complete (there are no condition terms to refine), so
the constant is justified and the required condition comment is "none (no
gated path)". For a gated pair the stage-indexed conditions that PLAN requires
in the comment cannot be listed, so LATENCY is withheld with that reason. On
the acceptance targets: `fsm_counter.done` is recurrent and gated; PID `dat_o`,
`diff_dat_o`, `rdata` are recurrent and `ack` is aligned exact {1} but its
`wen`/`ren` pairs are gated by `addr`, so no LATENCY is emitted for either
design. An ungated pipeline fixture emits `LATENCY = 2` (tests).

Scope. Selection mirrors `gen`: workspace index, `resolve_design`,
standalone when a non-testbench module instantiates M (standalone params +
`-G`), else full. Testbench modules (port-less with a delayed `initial`, the
existing index heuristic) are excluded, so a generated `tb_<M>` does not flip
M to standalone; the SV clock generator uses `initial ... forever #` so the
index flags it as a testbench (`initial #0;` is emitted when no clock exists).

## Evidence (observed)

- `backend/tests/test_phase11.py`: 19 tests (inst vs IR, parameters and
  signedness, read_verilog parameter path, refusal of unknown interface facts,
  literal rules, SV skeleton/stimulus-once, LATENCY on/off incl. misaligned,
  CDC unmodeled routes, rule matrix incl. provisional/gated/conditional/memory/
  stale/analysis-timeout, reset polarity through child instance and inverter,
  cocotb constants/Makefile/preserved section/marker refusal, clocks config
  validation, stale refusal and `--allow-stale` header, JSON config error,
  real verilator+iverilog compile of generated tiny TBs, and the PID IR match +
  compile when PyRPL sources exist). WSL run: 19 passed.
- Full suite (WSL, worktree, `rtlviz-verify-wt.sh RTLVIZ-p11`): 182 passed,
  3 skipped (baseline 163 passed + 19 new; the 3 skips are the pre-existing
  ones).
- Acceptance (`docs/verification/phase11/run.sh`, outputs alongside;
  generated files copied to `generated/` with a `.txt` suffix so the repo's
  workspace index never treats them as RTL):
  - `ir_match.txt`: PID 13 ports / 9 parameters and fsm_counter 5 ports: zero
    mismatches in inst text and TB declarations (width, signedness, parameter
    name and value) against the loaded IR; parameter and port names also found
    as declarations in the RTL source.
  - `verilator.txt`: fsm_counter TB, `verilator --lint-only --timing --timescale 1ns/1ps`:
    exit 0, no warnings. PID TB with the default warning set exits nonzero only
    because of 19 upstream DUT warnings (IMPLICIT, WIDTHEXPAND, WIDTHTRUNC);
    the DUT alone, without any TB, gives the same set plus TIMESCALEMOD (20)
    and also exits nonzero. With `-Wno-fatal`: exit 0, 0 errors, 0 warnings
    located in generated files, 19 in DUT sources. `-Wall`: 0 warnings located
    in either generated TB.
  - `iverilog.txt`: fsm_counter `iverilog -g2012`: exit 0; `vvp` runs to
    `$finish`. PID: the DUT alone fails plain `-g2012` (upstream
    `red_pitaya_pid_block.v:151` uses `int_shr` before its declaration at
    line 240). With Icarus's documented `-gno-strict-declaration` (mirrors
    rtlviz's own pyslang `AllowUseBeforeDeclare`), TB + DUT compile with exit 0
    and `vvp` runs to `$finish`. No hand edits to generated files or RTL.
  - `cocotb.txt`: cocotb is not installed and was not installed. Generated
    tests pass `python -m py_compile` and `ast` inspection only; Makefiles were
    not executed.

## Open risks / notes for the reviewer

- Acceptance interpretation: "zero errors" for PID relies on (a) Verilator's
  `-Wno-fatal` for pre-existing upstream lint warnings and (b) iverilog
  `-gno-strict-declaration` for upstream use-before-declare. Both are compiler
  flags for upstream RTL issues, reproduced without any TB; no RTL is patched.
  The suggested commands in the `tb` JSON include `-gno-strict-declaration`
  and `--timing --timescale 1ns/1ps` but not `-Wno-fatal`.
- Writing `tb_<M>_stimulus.svh` inside an RTL directory changes that design's
  semantic revision (the frontend conservatively hashes every `.vh/.svh`
  below source directories). Use `--out` outside the RTL tree (default `tb/`
  relative to the current directory).
- `gen` still uses `WorkspaceIndex.is_instantiated`, which counts testbench
  instantiations; generating a TB inside the workspace can make `gen` treat
  M as standalone while `inst`/`tb` keep `full`. Not changed (shared code).
- Parameter values from the read_verilog path are Yosys bit strings rendered as
  unsigned decimals; a negative untyped parameter would appear as its 32-bit
  unsigned value. Neither acceptance design has one; slang/pyslang provenance
  values are signed-correct.
- `config.py` change (shared file): `clocks` removed from the v1 DEFERRED set and
  validated. `gen` accepts but ignores it (category 2, TB-only).
- `__main__.py` change (shared file): additive subparser options and an early
  dispatch to `skeleton.run` for `inst`/`tb`.
- Not implemented (out of scope / later phases): register helpers (P8), MCP
  `rtl_instance`/`rtl_tb_skeleton` (P9), per-fact `require_complete` (D11 v2),
  inherited working_top instance selection.

## Reviewer verdict (2026-11-19): Phase 11 ACCEPTED

Implemented by a Claude subagent; verified independently by the delegated reviewer in WSL:
suite 182 passed, 3 skipped (PyRPL skips on the Windows copy); `docs/verification/phase11/run.sh`
re-run: IR match has zero mismatches for PID (13 ports, 9 parameters) and fsm_counter (5 ports);
fsm_counter TB passes `verilator --lint-only` and `iverilog -g2012` + `vvp` with exit 0; PID TB
passes with zero errors and zero warnings located in generated files. PID needs
`-Wno-fatal` (Verilator: 19 pre-existing warnings in upstream RTL) and `-gno-strict-declaration`
(Icarus: upstream use-before-declare at red_pitaya_pid_block.v:151) — both fail on the RTL alone
without any testbench, so the generated files are not the cause. Reset polarity is traced
(rstn_i active-low); LATENCY is withheld with per-pair reasons. cocotb is not installed: generated
Python is syntax-checked only. Register helpers remain unavailable until Phase 8.
