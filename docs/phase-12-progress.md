# Phase 12 progress: lint loop helper [v2]

Status: ACCEPTED 2026-11-21. Implemented by the delegated reviewer (Claude), on
the user's instruction to run P12 in parallel with P14, which Codex is
implementing.

## Implemented

- `backend/rtlviz/lint.py`, CLI `rtlviz lint <files...> [--top T] [-I DIR]
  [-D K=V] [--tool auto|verilator|iverilog] [--max N] [--timeout S]`.
  - `auto` runs `verilator --lint-only -Wall`, or falls back to
    `iverilog -g2012 -Wall -o /dev/null` when verilator is not on PATH.
  - stdout is one JSON object: `status, tool, command, clean, errors,
    warnings, total, shown, truncated, diagnostics[], notes[]`.
  - Each diagnostic carries `severity, code` (the Verilator warning code, or
    null), `file` (absolute), `line, column, message`, optional `notes`, and
    `context`: the 5 source lines around the line, with a marker.
  - Diagnostics are deduplicated by (file, line, code, message), errors come
    first, and at most `--max` (default 10) are shown. `truncated` counts the
    rest.
  - Lint findings are a successful response (exit 0). A missing source,
    missing tool, timeout, or a tool failure with no located diagnostics
    exits 1 with `stage: lint` and a located message.
  - Verilator stops before width checks when elaboration errors exist. The
    response then says so in `notes` rather than implying it is complete.
    The iverilog fallback reports both faults in one call.
- The AGENTS.md lint-loop rules: targeted edits only, `.rtlviz/attempts.md`,
  and stop after a repeated error or 4 attempts.
- The MCP tool `rtl_lint` is deferred with P9 (the user skipped P9 for
  now). `lint()` is a plain function for the later MCP layer.

## Acceptance

Fixtures are in `backend/tests/fixtures/phase12/`; tests are in
`backend/tests/test_lint.py` (8 passed).

- Injected width mismatch: tb_width_mismatch.sv:14 `WIDTHEXPAND`, with
  context lines 12-16 and the marker on `.x(x_narrow),`.
- Injected undeclared signal: tb_undeclared.sv:27 `expected_b`, with context.
- Combined fixture with iverilog: error at line 27 and the width warning at
  line 12 (the instance line), in one call.
- Cap/dedup/order on many_errors.sv; a clean testbench is clean; the parsers
  are also tested on recorded output, independent of tool versions.

Reviewer command: `.venv/bin/python -m pytest backend/tests/test_lint.py`.
