# Phase P7 implementation report — 2026-11-20

Implementation is present in the Windows mirror, uncommitted. **The P5b block-label
correction awaits a WSL rerun.** No Python, pytest, Yosys, Node, tsc
or Mocha command was run locally. No dependencies were installed.

## Reviewer round 2: preserve module-page block labels (pending rerun)

Reviewer-supplied preceding-tree result: **261 passed, 6 failed**. All failures
were the existing PID-like readable-block-slice tests across path/cone/load and
slang/verilog: the expected `pid_sum merge` label was missing. The real PID page
was otherwise reported as 5.9 KB with 8 nodes, but its merge appeared as
`add @red_pitaya_pid_block.v:325`. These are preceding-tree observations.

Root cause: the projection obtained the P5b block label, then replaced it with
an operator/source fallback when its selected member cells had generated names.
That confused anonymous members with an unnamed block.

The projection now always takes the first label line directly from
`ModuleView.block_lines(original_block)`, exactly as the module page does,
including the inferred `*` marker. Clipped membership and recurrence details
remain slice-specific. Instance qualification is a separate line rather than
a prefix changing the canonical label. The operator/source fallback remains
only for elements without a P5b block; the existing `pid_sum merge` expectations
were not changed.

The JSON sidecar now identifies each projected block by module, block name and
instance location. Each of the six PID readability cases asserts that **every**
query block's label equals the same block's label in `ModuleView.top()`, which
supplies the module-page diagram. Added both-frontend checks for opened child
hierarchy and a configured merge label as well.

This round changes only `backend/rtlviz/query_diagram.py`,
`backend/tests/test_queries.py` and this report. Timing, graph connectivity,
caching, extension code, goldens and protected documents are unchanged; no commit.
The amended tests have not been run locally. Reviewer commands in primary WSL:

```bash
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_queries.py -k 'readable_block_slice or opened_hierarchy_preserves' --basetemp=.rtlviz/pytest-p7-labels
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p7-labels-all
```

Regenerate the real PID query with the commands below and check that its merge
reads `pid_sum merge*`, matching the module page. Post-correction test outcomes
remain pending; no runtime success is claimed here.

## Reviewer round 1: readability correction (superseded by round 2)

Reviewer-supplied results for the preceding tree: **258 pytest passed, 2 skipped;
19 extension tests passed**. Real PID dat_i->dat_o matched the analyze pair
byte-for-byte; warm path/cone/load took **0.34–0.54 seconds**. Located unknown
signal failures and unavailable-in-v1 --deep behavior passed. These results
predate the correction below and are not claimed as its verification.

The blocking finding was the four-part, roughly 25 KB PID query diagram: it
exposed raw cell pins rather than the accepted architectural blocks.

- `query_diagram.py` now builds the existing P5b BlockModel for each opened
  module, then restricts its membership and wiring to the query slice. It keeps
  the architecture page's block labels and configured overrides, collapses
  recurrence groups, and uses ModuleView's block shapes/labels and budgeted
  Mermaid emitter. Normal PID paths are intended to show dat_i -> pidfilter ->
  error trunk -> P / I branches -> pid_sum merge -> saturation -> dat_o in one
  diagram. Splitting happens after block projection, only when its node budget
  requires it. Path, cone and load use the same renderer.
- Drawn edges project actual selected wiring arcs and retain their bit evidence
  in the sidecar. Named net aliases label edges; unnamed wires say `internal
  net`. No diagram node uses generated cell IDs or cell pin labels. Anonymous
  fallback nodes use operator and source location, e.g. `add @pid_block.v:325`.
  Opened hierarchy connects through its observed child ports, without adding a
  second opaque instance box or a traversable cut edge.
- Markdown membership is grouped by element/register, prioritizes registers,
  keeps source links and pin membership, and shows at most 18 rows with an
  explicit `N more` count. Individual names and pin lists are bounded. At most
  12 timing rows are displayed with an omitted-pair count; the CLI and sidecar
  retain every original timing fact and complete membership. No timing/SCC/
  cache semantics or extension logic changed in this correction.
- Added both-frontend PID-like path/cone/load tests for one diagram, fewer than
  20 nodes, required P5b labels and ordered connections, recurrence labels, no
  raw cell/pin labels, full evidence retention, and a path page below 10 KB.
  Additional tests check off-slice removal, presentation overrides, anonymous
  operator/source labels and exact per-edge slice-bit provenance. Existing
  analyze-agreement, determinism, cut, hierarchy and subsecond tests remain.

Correction files: `backend/rtlviz/query_diagram.py` (new),
`backend/rtlviz/queries.py`, `backend/tests/test_queries.py`, and this report.
No goldens, upstream RTL, protected documents or extension files changed in this
round; no commit. New runtime/size/performance outcomes remain unobserved here.

## Acceptance coverage

1. **CLI and configuration.** `path --from A --to B`, `cone --of X` and
   `load --of X` share gen's file/directory discovery, config lookup, module/top
   selection, standalone parameters, missing-module handling, frontend options
   and output-directory resolution. Operands are exact elaborated port/net
   names; `instance.signal` opens the needed hierarchy. An actual net name
   containing dots takes precedence over interpreting dots as instance steps.
   `path --list-ports` supplies elaborated port choices to the extension. Deep,
   no-budget, background and require-complete options report unavailable in v1.

2. **Accepted timing and hierarchy.** Python queries use P5a's shared module
   graphs, bound summary routes, SCC/delay-set DP, unsupported-route detection,
   kind precedence and alignment. Existing top port pairs are returned verbatim
   from `Analyzer.analyze`, including local exclusions and complete delay sets.
   Explicit internal endpoints tap only observed IR bits. Opening their ancestor
   modules replaces summary arcs with exact instance-port boundaries and applies
   clock binding; other children remain summaries. Parent condition/enable/alias
   binding stays deferred. No source RTL or Yosys passes were changed.

3. **Pages and evidence.** Deterministic hashed names go under
   `<output_dir>/queries/`. Pages use P5b's path-table and timing labels,
   blocks.py's full BlockModel restricted to the selected elements/wiring, and
   ModuleView's safe Mermaid emitter. Every diagram respects maxDiagramNodes, including limit 1;
   cross-part edges have a separate table. Node/register membership and source
   links are listed separately from timing. Registers inside collapsed summaries
   are membership evidence, not an invented ordered register trace. Local
   cone/load logic is shown even when it has no top-port timing pair.

4. **Cuts and honesty.** Blackbox, memory storage, split and unsupported relations
   remain outside traversable graphs. Relevant cuts are disclosed in tables and
   JSON; missing boundary vectors are explicitly unavailable. Split results carry
   design-in-parts provenance. Pages say “condition timing not analyzed” and
   “parent context not applied”. Reset-deasserted assumptions, recurrence,
   enables, domain alternatives and alignment follow the accepted engine.

5. **Caching and performance.** generate.py has an inventory-only mode so queries
   reuse its validated inventory cache without rendering every module page.
   query_cache.py persists P5a shared graph/route analyses as tagged JSON, keyed
   by the semantic request, dependency manifest, tool environment and analysis
   implementation fingerprints. Presentation/output settings are excluded.
   Cached analyses can serve different endpoints, rather than just one cached
   query response. New tests prohibit elaboration/shared-analysis rebuilds on a
   warm request and measure both an API query and a full CLI subprocess against
   the **1 second** gate on small fixtures. These timings are unobserved here.

6. **JSON and failures.** Successful query stdout is one JSON object with the
   page, pairs, delay_sets, kinds, outputs/alignment, nodes, disclosures,
   frontend/split provenance, scope, config and revision metadata. Logs use
   stderr. Unknown signals, no path and elaboration/analysis failures exit
   nonzero with a located error. A failed refresh preserves a prior query page
   with a stale banner, attempted revision, changed files and old-line warnings;
   first execution failure publishes an error-only page (CLI preparation errors
   return located JSON before publication). The page's JSON sidecar retains
   original facts/source evidence for repeatable stale rendering. Inputs are
   rechecked immediately before successful query publication.

7. **Thin extension.** The editor context menu offers Show drivers (cone) and
   Show loads for RTL selections. Trace path obtains ports from Python and asks
   for two quick picks; cancellation stops before publishing a path. Commands
   use the existing shell-free CLI runner, status/output handling, Markdown
   preview and save-refresh scheduler. Unsaved RTL is rejected before querying
   disk facts. All connectivity/timing remains Python-owned. Mocha tests cover
   literal argv, selection validation, port response validation and both pick
   cancellation points; existing process/preview/scheduler tests remain intact.

## Files touched

- `backend/rtlviz/__main__.py`: CLI commands, shared preparation and errors.
- `backend/rtlviz/generate.py`: optional inventory-only cache access.
- `backend/rtlviz/queries.py`: endpoint resolution, query graph, pages and failures.
- `backend/rtlviz/query_diagram.py`: slice-restricted P5b block projection and edge evidence.
- `backend/rtlviz/query_cache.py`: JSON persistence of shared P5a analyses.
- `backend/tests/test_queries.py`: P7 acceptance tests.
- `extension/src/backend.ts`: query argv and port-list result validation.
- `extension/src/queries.ts`: identifier selection and quick-pick flow.
- `extension/src/extension.ts`: command registration and existing-runner integration.
- `extension/package.json`: commands and context menus.
- `extension/test/queries.test.ts`: Mocha unit tests.
- `docs/phase-7-plan.md`, this report.

No v1 or v2 golden changed. No protected document, upstream RTL, existing fixture,
dependency manifest version or lockfile changed. No commit was created.

## Exact reviewer commands

Run in the primary WSL checkout after syncing these files, using existing tools:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/cache
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_queries.py -q --basetemp=.rtlviz/pytest-p7
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p7-all

.venv/bin/python -m rtlviz analyze examples/tiny/two_stage.sv --top two_stage --frontend verilog
.venv/bin/python -m rtlviz path examples/tiny/two_stage.sv --top two_stage --from x --to b --frontend verilog --out .rtlviz/p7-tiny
.venv/bin/python -m rtlviz path examples/tiny/two_stage.sv --top two_stage --from z --to b --frontend verilog --out .rtlviz/p7-tiny
.venv/bin/python -m rtlviz cone examples/tiny/two_stage.sv --top two_stage --of b --frontend verilog --out .rtlviz/p7-tiny
.venv/bin/python -m rtlviz load examples/tiny/two_stage.sv --top two_stage --of a --frontend verilog --out .rtlviz/p7-tiny

.venv/bin/python -m rtlviz analyze backend/tests/fixtures/phase5b/pid_like.v --top pid_like --frontend slang
.venv/bin/python -m rtlviz path backend/tests/fixtures/phase5b/pid_like.v --top pid_like --from dat_i --to dat_o --frontend slang --out .rtlviz/p7-pid-like
.venv/bin/python -m rtlviz path backend/tests/fixtures/phase5b/pid_like.v --top pid_like --from pidfilter.stage_a --to dat_o --frontend slang --out .rtlviz/p7-pid-like
.venv/bin/python -m rtlviz cone backend/tests/fixtures/phase5b/pid_like.v --top pid_like --of int_reg --frontend slang --out .rtlviz/p7-pid-like
.venv/bin/python -m rtlviz load backend/tests/fixtures/phase5b/pid_like.v --top pid_like --of error --frontend slang --out .rtlviz/p7-pid-like
.venv/bin/python -m rtlviz path backend/tests/fixtures/phase5b/pid_like.v --top pid_like --from dat_i --to dat_o -G DERIVATIVE=1 --frontend slang --out .rtlviz/p7-pid-like-d

# Expected nonzero, one error JSON object, with unavailable in v1:
.venv/bin/python -m rtlviz path examples/tiny/two_stage.sv --top two_stage --from x --to b --deep

cd extension
npm run compile
npm test
cd ..
git diff --check
```

Real PID, only when the gitignored checkout is present (the test skips cleanly
when absent; RTLVIZ_PYRPL_RTL can select another existing RTL directory):

```bash
rtl=examples/pyrpl_src/pyrpl/fpga/rtl
.venv/bin/python -m rtlviz analyze "$rtl/red_pitaya_pid_block.v" "$rtl/red_pitaya_filter_block.v" "$rtl/red_pitaya_lpf_block.v" --top red_pitaya_pid_block --frontend verilog
.venv/bin/python -m rtlviz path "$rtl/red_pitaya_pid_block.v" "$rtl/red_pitaya_filter_block.v" "$rtl/red_pitaya_lpf_block.v" --top red_pitaya_pid_block --from dat_i --to dat_o --frontend verilog --out .rtlviz/p7-real-pid
.venv/bin/python -m rtlviz cone "$rtl/red_pitaya_pid_block.v" "$rtl/red_pitaya_filter_block.v" "$rtl/red_pitaya_lpf_block.v" --top red_pitaya_pid_block --of int_reg --frontend verilog --out .rtlviz/p7-real-pid
.venv/bin/python -m rtlviz load "$rtl/red_pitaya_pid_block.v" "$rtl/red_pitaya_filter_block.v" "$rtl/red_pitaya_lpf_block.v" --top red_pitaya_pid_block --of error --frontend verilog --out .rtlviz/p7-real-pid
.venv/bin/python -m rtlviz path --config examples/pyrpl.yaml --list-ports
```

Use the last command's actual elaborated ports for additional full-design
queries. The fixture split test is the deterministic split-cut gate.
Do not repair upstream PID's known shadowed D
declarations or invent a D-to-sum path for DERIVATIVE=1.

In VS Code WSL, load the compiled extension, select a signal in two_stage/PID,
exercise both context commands, then Trace path and cancellation at both picks.
Verify the returned page opens beside RTL, offline Mermaid renders, saves refresh
the selected query, and a syntax failure shows a retained stale page plus Output
and status errors. Inspect source links, node budgets and cut disclosures. Repeat
an unchanged query and compare page bytes. Port-pick and UI smoke acceptance
remain manual; Mocha here is a unit suite, not an observed VS Code integration.

## Open risks and verification limits

The rendering correction is unverified in this mirror. Reviewer priorities are
the JSON cache round trip, hierarchical internal endpoints with distinct clocks,
constant/reset exclusion, cut-only dependencies, local-only cone/load logic,
stale source links, and the complete CLI's subsecond warm-request gate. The cache
does not persist unfinished/failed timing as a complete analysis. Large-design
cache serialization, syntax-index scan cost and readable query slice size need
measurement on real PyRPL. Query operands are word-level elaborated names;
arbitrary bit-slice expressions are not parsed by the extension or backend.
Multi-process Markdown and sidecar writes share a publisher lock, with individual
atomic replacements; a process killed between the two replacements can leave a
sidecar from the preceding publication. A successful retry replaces both.

For this rerun, first run the existing `backend/tests/test_queries.py` command
above, then the full backend suite and extension tests. Regenerate the real PID
path/cone/load pages with the listed commands. Confirm the normal PID path has
one diagram well under 30 nodes, meaningful block/net labels and a page near or
below 10 KB; inspect P/I fanout, recurrence and rejoin edges. Repeat the warm
queries to check the original subsecond gate after block projection. The
reported preceding-tree performance does not establish post-correction timing.

## Observed local checks

`git diff --check` exited 0; the diff for PLAN.md, AGENTS.md, README.md and
docs/progress-report.md was empty. PowerShell parsed extension/package.json
successfully. Touched files were normalized to UTF-8 without BOM and LF. These
are static checks, not a Python/TypeScript build or an acceptance result.

## Reviewer verdict (Claude, 2026-11-20): ACCEPTED — v1 (M1 visual core) complete

- WSL suite with real PyRPL: 269 passed, 2 skipped. Extension `npm test` (tsc + mocha): 19 passing.
- Real PID `path dat_i -> dat_o`: pair object is identical (==) to `rtlviz analyze`
  pairs['dat_i->dat_o'] (kind recurrent, first influence 4, history unbounded).
- Timing on cached design: path 0.35 s, cone 0.53 s, load 0.35 s (< 1 s gate).
- Unknown signal exits 1 with a located error; `--deep` reports unavailable in v1.
- Query diagram: one block-level Mermaid diagram (8 nodes) using the module-page P5b labels:
  dat_i -> pidfilter -> error trunk -> int_* (recurrence) / kp_reg -> pid_sum merge
  -> saturation -> dat_o. Page 5.8 KB.
- Reviewer fix: test_queries port lookup made exact (substring matched a block label).
- Remaining manual check: P4/P7 extension commands inside VS Code (MANUAL-ACCEPTANCE.md).
- Evidence: docs/verification/phase7/.
