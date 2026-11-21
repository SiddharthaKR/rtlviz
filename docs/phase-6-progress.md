# Phase 6: Large designs (v2)

Implementation is present, uncommitted; executable acceptance belongs to the WSL reviewer.
No Python, pytest, Yosys or Node execution is available in this mirror.

## Implementation plan and decisions

The approved specification is PLAN sections 6, 8.1–8.4, 9, 10 and Phase 6,
plus the user's traced PyRPL acceptance facts. Work stays in this checkout;
no commits, installations, upstream RTL changes or v1 golden changes.

1. Reuse P5a's route algebra, SCC transfers, clocks and classification. Cache
   graph preparation and unsupported suffix propagation instead of rebuilding
   them per input/output pair. Add bounded indexed condition refinement and
   immutable instance binding in summary.py. Keep caches mode-separated.
2. Add opt-in large-design pages: identical sibling arrays, bundled edges,
   parameterization groups, hierarchy links and contextual instance pages.
3. Add a backend edit-refresh API/CLI and a thin extension save hook, using
   existing cancellation/debounce machinery. Publish standalone results into
   a separate directory before full-design generation.
4. Add self-contained netlist fixtures and tests, optional real-PyRPL checks,
   static review, exact WSL verification and performance commands.

Ruling: use the existing approved plan and Claude review workflow; do not
introduce additional approval gates or agent dispatches. Tests are authored
before implementation but cannot be observed red/green in this environment.

## Verification

No Python, pytest, Yosys, Node, TypeScript compiler or Mocha command was run here.
No dependencies were installed. PowerShell parsed both new JSON netlist fixtures
and extension/package.json. `git diff --check` returned exit 0. Edited files
were normalized to LF without a BOM. These checks do not establish runtime
correctness or the performance target.

The protected documents, v1 goldens, upstream RTL, mcp_server.py, agent_api.py
and compact*.py were not edited. Fixtures are explicit Yosys-format netlists,
not new RTL/testbenches, so the P12 RTL lint/P14 RTL-edit loop is not triggered.

## Acceptance criteria and implementation

### Hierarchical summaries and default-budget DSP/top timing

`backend/rtlviz/summary.py` supplies `SummaryAnalyzer`, reusing P5a `Analyzer`,
`Route`, `Segment`, `Cut`, `join`, `coalesce`, `summarize`, SCC classification
and alignment. Child implementations remain port-to-port summary edges. No
flattening or synthesis pass is introduced. Split implementations stay cuts;
instance artifacts retain design-in-parts provenance.

The P5a engine now exposes algebra/preparation hooks. SCC-local annotations
are collected once, shortest-path prefixes are reused rather than walked from
the entry again for every exit, and equal SCC annotation sets are shared.
The P6 subclass memoizes condensation, recurrent entry/exit transfers,
propagation by source, cut-relation reachability and unsupported suffix work.
Excluded-free structural and retained graphs share a propagation. This targets
the repeated parent work while retaining v1 route classification and values.
The optimized structural engine is also used by existing query-cache and
module-block consumers, including callers behind MCP, without editing those
reviewer-owned entry points. The query cache invalidates on implementation
changes and separates structural and indexed modes.

`IndexedRoute` adds immutable condition alternatives. Composition shifts known
offsets and uses unknown offsets after variable timing/cuts/domain changes.
Only observed select/enable bits become literal propositions; leaf names from
an arbitrary logic cone remain annotations. Instance binding relabels exact
port-bit aliases/constants and clocks, applies coincident-edge groups at the
bound context, records reset bindings and exclusions, and keeps shared analyses
unchanged. Proven child exclusions are removed from retained parent edges;
structural evidence remains available. Memory, split, blackbox and CDC routes
keep overall timing withheld, with modeled alternatives and local segments.

The bounded condition-state limit defaults to 128 states per propagation node;
overflow preserves structural states, marks affected refinement provisional,
and keeps proved exclusions separate from unchecked routes. Conditional SCC
history is not treated as an exhaustive feasibility proof: unresolved SCC
conditions remain provisional, never an unqualified exact claim. Gate-free
recurrences can be complete. Every contextual artifact includes result identity,
freshness, binding notes, bound conditions/enables, CDC entries, per-pair fact
status, LATENCY eligibility, config, run hash and separate presentation hash.
The `large_designs` switch is a run setting, not an RTL semantic input; the
frontend inventory remains reusable across rendering/refinement modes.

### Arrays, bundled nets and input-select crossbar

Enable P6 pages with `gen --large-designs` or `large_designs: true` in config.
The default v1 visual layout remains selected without the opt-in. P6 extracts
architectural child boundaries even when a parent feedback SCC spans the
crossbar and children. Identical sibling module/body/parameter identities plus
equal invocation parameters become a confirmed `array` block labeled `×N`.
Different parameterizations and explicit block overrides remain separate.
Array-internal wiring is retained as an observed self-edge and in sub-diagrams.

All nets projected between a block pair share one edge; P6 labels up to three
distinct observed net names, with an explicit count for longer bundles. Repeated
mux/select cones feeding an indexed signal family become one inferred crossbar
block. This uses normalized IR net bits, not PyRPL names or source-line rules.
Registers, storage, instances and user overrides remain grouping boundaries.
Grouping updates ownership only; original edge/bit evidence is unchanged.
The existing P5b emitter still enforces maxDiagramNodes.

### Hierarchy index, shared parameter pages and instance views

`hierarchy_pages.py` groups shared module pages by base module and proves reuse
with the accepted P5a structural identity. The index lists unique pages and the
complete instance hierarchy; independent split analyses have their own section.
Diagram-adjacent instance-link tables lead to `instances/*.md` and matching
JSON contextual artifacts. Shared pages aggregate links from all equivalent
module copies. Instance pages preserve MANUAL spans and replace their GEN span;
freshness/provenance remains explicit. Publication checks the source manifest
again after analysis, before writing assembled pages, to reject an intervening
save. Full and standalone edited-module publications use different locations.

### Edited-module-first refresh and background full elaboration

`edit_refresh.edit_refresh_plan()` is the backend API: it validates the edited
declaration using the accepted syntax index, resolves only its compilation unit
and dependencies for the fast standalone pass, and describes the full-design
request. `gen --edited-file FILE --module M --large-designs` executes the fast
pass under `OUT/edited/<selection hash>` using defaults/standalone parameters,
never inheriting the full top's parameter overrides.

The extension's opt-in `rtlviz.largeDesigns` setting invokes the fast request,
publishes its page, then starts a full config request in the background. The
existing LatestRun machinery debounces saves by 500 ms, cancels old processes,
and prevents old UI results from publishing. Headers/config saves without an
edited declaration use the existing full refresh. Python owns dependency,
scope, parameter and destination decisions. The full-design transport watchdog
is 905 seconds (frontend per-module timeout stays 60 seconds), rather than the
65-second single-module watchdog that would terminate the supplied 196-second
baseline. The extension contains no graph or timing analysis.

### Tests and hand-traced facts

`backend/tests/test_phase6.py` covers:

- v1 structural equivalence, one analysis per shared child and memoized work;
- indexed shift/literal checks, unknown offsets after recurrence, immutable
  binding, parent constants, independent scope, explicit clock groups and
  unknown-group validation;
- recurrence, gates, modeled/unmodeled routes, excluded-route evidence and
  provisional status across composition and cache serialization;
- arrays, parameter mismatch, feedback-SCC child visibility, multi-net bundles,
  generic select-family collapse and hierarchy/instance artifact publication;
- the v2-only hub golden, with two-register and one-register paths;
- an optional real-PyRPL acceptance test, skipped when the stock DSP source is
  absent, for all pages, DSP crossbar/arrays, PID first influence 4 and unbounded
  recurrence, direct-output summer first influence 5, and the actual composed
  ADC input prefix 1 + PID 4 + summer 5 = 10. It checks input/output selection
  gates and the ADC-to-DAC CDC disclosure with no combined count.

The real test obtains segment routes from actual IR/query graphs; the synthetic
route test separately pins the reviewer's supplied 1+4+5 interpretation. The
minimum PID influence is asserted as 4 and the recurrent I-route minimum as 5;
I-history is retained, not replaced with a finite latency. The real external
DAC output also must disclose the ODDR blackbox. A synthetic clock-group test demonstrates
that combined counts require an explicit assumption.

`extension/test/editRefresh.test.ts` checks fast-before-full publication, full
configuration selection, argv, cancellation before publication, and continued
full generation after a located fast failure. Existing LatestRun Mocha tests
cover debounce and cancellation/serialization. No v1 golden was changed.

## Files touched

- New backend modules: `summary.py`, `hierarchy_pages.py`, `edit_refresh.py`.
- Backend integration: `analysis/register_depth.py`, `graph.py`, `query_cache.py`,
  `queries.py`, `diagram_sections.py`, `render.py`, `generate.py`, `config.py`,
  `__main__.py`.
- Tests/artifacts: `backend/tests/test_phase6.py`,
  `backend/tests/fixtures/phase6/{hub,crossbar}.json`,
  `tests/golden/v2/p6_hub.yaml`.
- Extension: `src/backend.ts`, `src/extension.ts`, new `src/editRefresh.ts`,
  new `test/editRefresh.test.ts`, `package.json`.
- This report.

## Exact WSL reviewer commands

Run from the primary repository; do not run the tools in the Windows mirror.

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/review/p6/after
export TMPDIR="$PWD/.rtlviz/tmp"
export XDG_CACHE_HOME="$PWD/.rtlviz/cache-local"
export npm_config_cache="$PWD/.rtlviz/npm-cache"
.venv/bin/python -m pytest backend/tests/test_phase6.py -k 'not real_pyrpl' --basetemp=.rtlviz/pytest-p6-unit
.venv/bin/python -m pytest backend/tests/test_phase6.py -k real_pyrpl --basetemp=.rtlviz/pytest-p6-real
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p6-all
(cd extension && npm test)
git diff --check
```

Real PyRPL timing/publication commands, with the default query analysis budget
(no `--timeout 800` override). Keep gen, cold DSP selection and warm DSP timings
separate; a first standalone DSP selection may require a frontend invocation.

```bash
/usr/bin/time -f '%e' -o .rtlviz/review/p6/after/gen.seconds \
  .venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --large-designs \
  --out .rtlviz/review/p6/after/pages --cache-dir .rtlviz/review/p6/after/cache \
  --facts-dir .rtlviz/review/p6/after/facts \
  > .rtlviz/review/p6/after/gen.json 2> .rtlviz/review/p6/after/gen.log
/usr/bin/time -f '%e' -o .rtlviz/review/p6/after/dsp-cold.seconds \
  .venv/bin/python -m rtlviz path --config examples/pyrpl.yaml --large-designs \
  --module red_pitaya_dsp --from dat_a_i --to dat_a_o \
  --out .rtlviz/review/p6/after/dsp-query --cache-dir .rtlviz/review/p6/after/cache \
  > .rtlviz/review/p6/after/dsp-cold.json 2> .rtlviz/review/p6/after/dsp-cold.log
/usr/bin/time -f '%e' -o .rtlviz/review/p6/after/dsp-warm.seconds \
  .venv/bin/python -m rtlviz path --config examples/pyrpl.yaml --large-designs \
  --module red_pitaya_dsp --from dat_a_i --to dat_a_o \
  --out .rtlviz/review/p6/after/dsp-query --cache-dir .rtlviz/review/p6/after/cache \
  > .rtlviz/review/p6/after/dsp-warm.json 2> .rtlviz/review/p6/after/dsp-warm.log
/usr/bin/time -f '%e' -o .rtlviz/review/p6/after/adc-dac.seconds \
  .venv/bin/python -m rtlviz path --config examples/pyrpl.yaml --large-designs \
  --from adc_dat_a_i --to dac_dat_a \
  --out .rtlviz/review/p6/after/top-query --cache-dir .rtlviz/review/p6/after/cache \
  > .rtlviz/review/p6/after/adc-dac.json 2> .rtlviz/review/p6/after/adc-dac.log
```

Also exercise the unchanged default v1 entry path and the fast backend hook:

```bash
.venv/bin/python -m rtlviz path --config examples/pyrpl.yaml \
  --module red_pitaya_dsp --from dat_a_i --to dat_a_o \
  --out .rtlviz/review/p6/after/v1-query --cache-dir .rtlviz/review/p6/after/cache
.venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --large-designs \
  --edited-file examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  --module red_pitaya_pid_block --out .rtlviz/review/p6/after/edit \
  --cache-dir .rtlviz/review/p6/after/cache --facts-dir .rtlviz/review/p6/after/facts
```

Inspect DSP/top pages for absence of `Timing unavailable:`, the inferred
input-select crossbar and PID/IQ `×N` arrays, and follow the diagram's instance
links and index tree. Check the final top ODDR remains an explicit blackbox;
the ADC/DAC clock total must stay withheld without a clock-group declaration.
Check generated stdout files each parse as one JSON object and failures retain
located diagnostics/nonzero status. No test or command above has been observed
to pass in this submission.

## Performance evidence and open risks

| Operation | Before (user/reviewer supplied) | After |
| --- | --- | --- |
| Full stock PyRPL gen | 45 pages, 196 s; DSP/top timing unavailable | Reviewer: 46 pages + 145 instance views in ~195 s, peak RSS 4.7 GB; no page or instance view says timing unavailable |
| DSP path | Times out, including invocation with `--timeout 800`; completed wall time unavailable | Reviewer: v1 pass ~21.5 s; v2 condition pass exceeds its budget and falls back to provisional structural timing |
| MCP DSP/top path | Reported analysis timeout | Shares the same cached analyzer (`facts_store`, 30 s per module) |

The principal gate is still unverified: DSP/top analyses and DSP queries must
finish within their default analysis budget on WSL. Memoization increases
memory use in exchange for eliminating repeated graph work; measure it on the
real hierarchy. Gated recurrent SCCs and unrepresented compound condition
logic remain explicitly provisional rather than claiming exhaustive indexed
feasibility. This phase does not enable P7 deep/background condition refinement.
Crossbar grouping depends on an observed indexed output family and select
operators; if a frontend represents the real crossbar differently, inspect the
captured IR and generalize that pattern without source-specific exceptions.
Shared-page reuse is deliberately conservative when structural identity cannot
be proved. PyRPL waveform simulation and the real ODDR implementation are not
claimed.

The concurrently maintained agent_api.py currently has its own restriction on
clock_groups for path/summary operations. That file is intentionally untouched;
CLI/backend P6 grouping is implemented here, and the reviewer must reconcile
its entry-point policy if it exposes those assumptions through MCP. Default
MCP path calls already reach the optimized query-cache engine.

## Reviewer verification and fixes (Claude, 2026-11-21)

Status: **implemented, fast gate green; real-PyRPL gate partially verified.** Not yet accepted.

Reviewer fixes made directly (Codex was usage-limited):

- `module_blocks` read `.get` on Module objects; it now uses `analyzer.modules`.
- Hierarchy instance contexts re-ran timed-out module analyses (gen >900 s). Now
  `render_design` builds one analyzer (`design_analyzer`) and shares it with the
  timing sections and hierarchy pages, and `query_cache.shared_analyzer(reuse=True)`
  keeps it live in process. A failed module is memoized, so later callers don't
  retry it.
- The v2 `_coalesce` fallback was quadratic. It now runs once per coalesce.
- v1 hot paths (`join`/`coalesce`/`_unsupported`/`_bind`): identity short-circuits,
  a no-op merge skip and per-call domain memo. The top v1 pass went from 35 s to 21.5 s.
- **Condition budget (PLAN v2 rule):**
  - When the v2 condition pass exceeds its time budget, or its memory budget
    (1.5 GB RSS growth, sampled), the module publishes the v1 structural routes
    instead of "unavailable".
  - Routes carrying gates, enables or terms are marked
    `conditions_complete=False`, so those pairs are provisional with the reason
    `condition exploration budget exhausted`.
  - Pure wire/register routes stay exact.
  - Parents of an exhausted child skip their own v2 pass
    (`child condition budget exhausted`).
- OOM (exit 137 at 7.4 GB): the ~530 MB query cache was decoded/encoded twice.
  The in-process reuse plus streamed `save_cache` brought the peak to 4.7 GB.
- New `modeled_first_influence`, plus a compact `MODELED` line: when an unmodeled
  memory route withholds overall timing, the timing of the modeled routes is
  still reported. Example: PyRPL PID→summer reports 5 clk, which matches the hand
  trace.
- `prepare` gives an actionable error when explicit files are not part of the
  config's design.

Verified:
- Fast suite: all pass (`-k "not real_pyrpl and not stock_pyrpl"`).
- Extension mocha: 28 passing.
- Real PyRPL gen as in the performance table above.
- PID first influence 4 clk and integrator 5 clk.

Still to run (stopped by host memory pressure, not by a failure):
- The full suite including `test_real_pyrpl_pages_and_pid_route`, which covers
  the `×3` array and the provisional DSP pairs.
- The `--edited-file` fast path on PyRPL.
- The extension `.vsix` rebuild with edit-refresh.
