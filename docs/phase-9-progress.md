# Phase 9: Agent tools [v2]

Implementation is present, uncommitted, and pending the WSL review gate.
No Python, Yosys, pytest, MCP runtime, or npm results were observed here.
The user explicitly assigned runtime verification to the WSL reviewer.

## Acceptance criteria and implementation

| Criterion | Implementation | Verification to run |
| --- | --- | --- |
| Compact gen/path/cone/load | `--format compact` adds a `compact` string to the single JSON stdout object. The same response contains the underlying facts. Compact gen includes P5b blocks and P5a port-to-port summaries; cone/load inspect structural IR without waiting for timing. JSON/default v1 commands retain their prior dispatch. | `test_compact_cli_json`, `test_other_compact_cli_modes`, `test_summary_per_input_depths` |
| Compact regmap/warnings | Register entries, masks, unresolved addresses, driver comparison, assumptions, warnings and source references project the existing P8/P10 dictionaries. `gen --regmap --format compact` propagates nested errors. | `test_other_operations`; reviewer commands below |
| Disclosures | Header includes reset-deasserted timing assumption, revision, stale, changed_files, scope/boundary and frontend/split provenance. Path rows retain all supplied fields, modeled and unmodeled routes, CDC unknown, enables/gates, provisional flags and assumptions. Recurrent rows say first influence and unbounded history, withholding a combined clock claim when first influence is unavailable. Source dictionaries render as `file:line`. | `test_compact_disclosures_and_cap`, tiny-path tests |
| Eight MCP tools | FastMCP stdio exposes rtl_ports, rtl_cone, rtl_path, rtl_regmap, rtl_summary, rtl_lint, rtl_fsm and rtl_warnings. Direct Python APIs only. `python -m rtlviz.mcp_server` is the entry point; backend stdout is redirected to stderr. | In-process tool list/calls and `test_stdio_client` using the installed MCP client |
| Response budget | MCP text is capped at 8,000 characters: an explicit approximation of 4 chars/token, approximately 2,000 tokens. Truncation names trailing facts/rows or a long fact remainder and gives signal/module/depth narrowing guidance. CLI compact text is uncapped. | `test_transport_cap`, renderer cap tests |
| Freshness | Each call attempts current facts. Exact requested projections retain their successful dependency manifest. Failure can serve explicitly stale facts unless require_fresh or require_complete is requested. Fresh-required failure is a located stale-result tool error; first-use failures never fabricate prior facts. Nested module provenance is updated on stale fallback. Semantic config values are checked separately from run/presentation values. Driver sources enter regmap fallback dependencies. | `test_freshness_retains_projection`, unknown-signal revision test |
| Shared deadline | MCP/compact CLI run direct Python operations in a bounded Linux worker. Discovery, elaboration and analysis share the caller's deadline (default MCP 30 s). Timeout stops the worker process group, including frontend children, before stale/error fallback. No CLI subprocess is launched. | `test_shared_deadline_stops_blocking_discovery` |
| Structural DAC question | Lazy traversal follows exact hierarchy port bindings and P5a local graph wiring/operators/registers. It records cell output/input net inventories and source evidence. Vendor/opaque inputs are explicitly candidates, never proven output dependencies. Memory storage remains a cut. Multiple observed capture domains get a CDC-unknown note; no structural answer claims timing. | Self-contained JSON fixture plus `test_real_pyrpl_dac` (skips if sources absent) |
| P14 integration | `register_facts_diff(handler)` is an unregistered hook. No facts-diff logic or tool is advertised until P14 supplies its accepted adapter. | Tool-list test requires exactly the eight requested tools |

`rtl_path` uses `source` and `target` argument names (the PLAN's from/to).
`instance_path` prefixes these endpoints within the selected full elaboration,
using P7's existing hierarchical query and clock binding. It does not claim
deferred parent condition/enable/alias propagation; that limitation is disclosed.
`module` selects a standalone module through the existing P3 selection policy.

`require_complete` rejects requested path facts with unmodeled routes,
provisional analysis, or unindexed gates, and truncated structural traversals.
This does not implement D4 indexed conditions, D11 background refinement, D12
inherited working-top selection, or D15 scope comparison. Configurations requiring
those unavailable analyses get explicit errors. P10 clock_groups are consumed
by rtl_warnings and its assumed-group diagnostics; structural/ports operations
disclose that they make no equivalence claim. P5a timing operations reject
clock_groups rather than presenting a group-dependent timing result they did
not compute. P12's accepted lint API does not accept parameter overrides; the
adapter rejects such overrides explicitly instead of linting defaults silently.

## Files touched

- Added `backend/rtlviz/compact.py`, `compact_cli.py`, `agent_api.py`,
  `structural.py`, `mcp_server.py`.
- Added `backend/tests/test_mcp.py` and the self-contained IR fixture
  `backend/tests/fixtures/phase9/structural.json`.
- Added `docs/phase-9-plan.md` and this report.
- Additive changes to `backend/rtlviz/__main__.py` only: format option and
  compact dispatch. `generate.py` and `render.py` were not edited.

No RTL/testbench edits, goldens, extension files, dependencies or protected
documents were changed. No commit or installation was made. Tests reuse accepted
tiny RTL and lint/FSM/regmap fixtures; no new RTL triggers the P12 lint-edit loop.

## Example MCP client configuration

Use the installed WSL venv, with repo as cwd. Claude Code / VS Code MCP clients
may use different enclosing configuration keys; the stdio server fields are:

```json
{
  "mcpServers": {
    "rtlviz": {
      "command": "/home/siddhartha/rtlviz/.venv/bin/python",
      "args": ["-m", "rtlviz.mcp_server"],
      "cwd": "/home/siddhartha/rtlviz"
    }
  }
}
```

For VS Code's `mcp.json`, place that server object under `servers` and add
`"type": "stdio"`. Launch clients from the repository when they do not honor
`cwd`. The client process must inherit the sourced OSS CAD Suite PATH; do not
point a Windows-hosted Python at this Linux backend. No API credentials or
network connection are required.

## Exact reviewer commands (not run here)

```sh
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/review/p9 .rtlviz/npm-cache
export TMPDIR="$PWD/.rtlviz/tmp"
export XDG_CACHE_HOME="$PWD/.rtlviz/cache"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -c 'import importlib.metadata; print(importlib.metadata.version("mcp"))'
.venv/bin/python -m pytest backend/tests/test_mcp.py --basetemp .rtlviz/review/p9/pytest-focused
.venv/bin/python -m pytest backend/tests --basetemp .rtlviz/review/p9/pytest-all
(cd extension && npm_config_cache="$PWD/../.rtlviz/npm-cache" npm test)

.venv/bin/python -m rtlviz gen examples/tiny/two_stage.sv --top two_stage --format compact --cache-dir .rtlviz/review/p9/cache --out .rtlviz/review/p9/two-stage > .rtlviz/review/p9/two-stage.json
.venv/bin/python -m rtlviz path examples/tiny/cdc_acc.sv --top cdc_acc --from u --to y --format compact --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/cdc.json
.venv/bin/python -m rtlviz path examples/tiny/accumulator.sv --top accumulator --from u --to acc --format compact --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/accumulator.json
.venv/bin/python -m rtlviz path examples/tiny/ram_bypass.sv --top ram_bypass --from u --to y --format compact --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/ram.json
.venv/bin/python -m rtlviz warnings examples/tiny/cdc_acc.sv --top cdc_acc --format compact --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/warnings.json
.venv/bin/python -m rtlviz regmap backend/tests/fixtures/phase8/register_bus.v --top register_top --format compact --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/regmap.json

# Real PyRPL, original sources only; no upstream edits.
.venv/bin/python -m pytest backend/tests/test_mcp.py -k real_pyrpl_dac --basetemp .rtlviz/review/p9/pytest-pyrpl
.venv/bin/python -m rtlviz cone --config examples/pyrpl.yaml --of dac_dat_o --format compact --timeout 120 --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/dac-cone.json
.venv/bin/python -m rtlviz load --config examples/pyrpl.yaml --of i_dsp.sum1 --format compact --timeout 120 --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/dac-load.json
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --format compact --timeout 120 --cache-dir .rtlviz/review/p9/cache > .rtlviz/review/p9/pyrpl-regmap.json
git diff --check
```

The real-PyRPL MCP test queries the full cone, then narrows actual boundary nets
through tool calls. Each response is capped independently. Reviewer must verify
the source-linked chain `dac_dat_o <- ODDR oddr_dac_dat <- dac_dat_a
(dac_clk_1x) <- dac_a <- i_dsp dat_a_o <- saturate <- sum1 (adc_clk)` and
the CDC-unknown disclosure. An ODDR is an opaque boundary: its real D/C pin
wiring is inspectable, but rtlviz does not invent its timing/functional model.

## Verification and open risks

A delegated static code review identified timeout enforcement, stale nested
provenance, first-use error provenance, config-change tracking, unrelated
clock-group blocking, ignored lint parameters and nested-regmap error propagation.
Corrections were made; no runtime outcome is inferred from static review.
Follow-up review prompted a small atomic completion message instead of sending
large facts over the deadline pipe, short mandatory revision/error headers
before long changed-file lists, located worker startup failures, and one shared
budget for combined compact generation.

Observed local checks: `git diff --check` exited 0. A PowerShell byte/text check
of all 10 touched files found no CR bytes, trailing whitespace or missing final
LF; the self-contained JSON fixture parsed with `ConvertFrom-Json`. These are
static checks only, not Python syntax/import or runtime verification.

- MCP 1.9.4 imports, client transport behavior, multiprocessing cancellation,
  frontend shapes and all tests still require WSL execution.
- Full-PyRPL timing is intentionally absent from structural queries. Traversal
  is bounded and disclosures name exhausted depth/node budgets. Large output
  may require multiple narrowed tool calls. Actual runtime and complete DAC
  acceptance remain unobserved until the reviewer runs the commands.
- Unknown/vendor cells expose input candidates with explicit opaque status;
  these do not prove a traversable dependency. Memory write-to-read is never
  traversed. Structural CDC inspection does not infer clock relationships.
- The backend uses Linux fork/process groups and existing fcntl publication
  locks; Windows execution is not supported by this phase.
- No claim is made that the v1 regression suite or extension tests pass for
  this tree. Acceptance remains pending the delegated WSL reviewer.

## Reviewer verdict (2026-11-21): ACCEPTED [v2]

Codex implemented compact output, `agent_api.py`, `structural.py` (cone
without timing) and the 8 tools. The reviewer replaced the FastMCP
transport. The installed `mcp` 1.9.4 cannot import its server or client
modules with the installed pydantic 2.14.3 (`eval_type_backport` is
missing), and the environment is offline.

`mcp_server.py` now implements the MCP stdio transport itself:
- newline-delimited JSON-RPC 2.0: `initialize` (protocol 2025-06-18,
  2025-03-26 or 2024-11-05), `tools/list` with JSON-schema `inputSchema`,
  `tools/call` returning `{content: [{type: text}], isError}`, and `ping`;
- notifications are ignored, unknown methods return -32601, and unknown
  arguments are a tool error;
- one failing tool never stops the server;
- stdout carries only protocol messages.

The stdio test now speaks raw JSON-RPC, exactly as Claude Code or VS Code
would.

WSL suite: 445 passed, 2 skipped. `test_mcp.py`: 27 passed, including the
real-PyRPL "what drives the DAC output?" cone chain:
`dac_dat_o ← ODDR oddr_dac_dat ← dac_dat_a (dac_clk_1x) ← dac_a ← i_dsp.dat_a_o ← saturate ← sum1 (adc_clk)`,
with the CDC note.

Claude Code client config (WSL; run from the repo):

    claude mcp add rtlviz -- wsl.exe -d Ubuntu-22.04 -- bash -lc "cd ~/rtlviz && source ~/tools/oss-cad-suite/environment && .venv/bin/python -m rtlviz.mcp_server"
