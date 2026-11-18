# Phase 5a implementation report

## Reviewer round 1 corrections (awaiting WSL rerun)

Reviewer-supplied result for the preceding tree: **87 passed, 2 failed,
3 skipped**. The failures were `test_v1_timing_golden[gated_two_stage]` and
`test_v1_timing_golden[two_clock_bindings]`; full evidence is in
`docs/verification-p5a-failures.txt` and `docs/verification/phase5a/`.
Those results are not a run of the corrections below.

1. **Lost gate terms.** The real slang capture shows both original muxes still
   present but their live register data paths absorbed by `opt_dff` into two
   `$sdff` cells. `select` drives opposite SRST polarities. The prior graph
   treated both as ordinary reset exclusion and lost the ordinary mux gates.
   `graph.py` now recovers this representation only with retained mux witnesses:
   same select bits, matching register D bits/width, matching constant reset
   branch and matching polarity for every affected register, with opposite
   synchronous polarities on the shared control. No common deasserted reset
   value exists for that group. Recovery adds the unindexed gate/term and
   select-origin influence arc; it does not make a gate into a stall or perform
   indexed contradiction pruning. The condition timing label is unchanged.
   Inventory reset fields remain unchanged; `gate_provenance` records recovery
   evidence in analysis output. Ordinary single-polarity resets, asynchronous
   resets and groups lacking a retained mux witness keep reset exclusion.
   This deliberately does not guess whether an isolated, unwitnessed SRST was
   originally a data ternary: the optimized netlist alone cannot establish it.

2. **Unshared slang specializations.** Both captured `clock_pair$...` copies
   have equal ports, nets, cells, parameters, bit connectivity and source
   provenance, but the old loader retained the entire specialized key as their
   base_name and the cache keyed only on raw module name. The loader now
   recognizes slang declaration/instance suffixes while retaining exact module
   names and targets. New `analysis/identity.py` computes a conservative sharing
   key from base declaration, parameter inventory and provenance, invocation
   arguments, normalized body (including descendant structural identities),
   source provenance, frontend and revision. Missing resolved inventories are
   not filled with guesses: equal invocation arguments and a complete equal
   body/provenance are additionally required. Different resolved values or
   invocation arguments never share, even for an optimized identical body.
   Different bodies/connections/descendants never share. Bit numbers and cell
   names must match exactly; no renaming/isomorphism equivalence is assumed.
   `Analyzer` reuses one symbolic analysis across matching copies and binds
   each instance's clocks separately. Output exposes `shared_analysis_module`
   and `shared_analysis_key`; the original module identity remains unchanged.
   Existing hdlname/$paramod base-name handling remains in place for verilog.

Regression inputs in `backend/tests/fixtures/phase5a/` are exact copies of the
two reviewer-supplied netlists (LF normalization only). Tests assert the
captured gate recovery, safe reset exclusions, single shared run for both
captured copies, nonsharing for body/parameter/invocation/connection/descendant
differences, and verilog $paramod identity. Live clock-binding tests now run
explicitly under both slang and verilog. The golden runner selects the proved
shared representative and also asserts the summed run count across every
matching specialized copy is exactly the unchanged golden's `analysis_runs: 1`.
No golden file or expected value was changed.

Files changed this round: `graph.py`, `loader.py`,
`analysis/register_depth.py`, new `analysis/identity.py`,
`backend/tests/test_phase5a.py`, the two new captured-netlist fixtures and this
report. No commits, upstream RTL edits or reviewer-owned file edits.

No Python/pytest/Yosys/WSL execution occurred locally. `git diff --check` exited
0; all eight changed/new round files passed LF/trailing-whitespace/final-newline
checks, and both test captures matched the reviewer originals after LF
normalization. Runtime acceptance remains with the reviewer. Exact WSL commands:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_phase5a.py -q
.venv/bin/python -m pytest backend/tests
.venv/bin/python -m rtlviz analyze examples/tiny/gated_two_stage.sv --top gated_two_stage --frontend slang
.venv/bin/python -m rtlviz analyze examples/tiny/two_clock_bindings.sv --top two_clock_bindings --frontend slang
.venv/bin/python -m rtlviz analyze examples/tiny/two_clock_bindings.sv --top two_clock_bindings --frontend verilog
```

The implementation and risk notes below describe the original submission;
this round replaces its raw-module cache identity with proved structural sharing.

Scope: PLAN Decision 20 v1, sections 8.1, 8.3, 8.4, 8.7 and 8.8.
No diagrams; no commits; reviewer-owned files remain untouched.

Implementation sequence:
1. Add library and root-only golden acceptance tests before implementation.
2. Extend the inventory IR additively with source-linked connectivity/memory facts.
3. Build word/pin graphs, SCC metadata and delay-set dynamic programming.
4. Bind symbolic child clocks without binding parent data conditions/constants.
5. Add the JSON analysis CLI and perform available static checks.

Execution constraints: the user explicitly prohibits running Python, Yosys and
WSL here. Tests cannot be observed red or green locally. Claude owns the
independent phase gate and must run the commands recorded below in primary WSL.

## Written implementation (awaiting executable verification)

- `backend/rtlviz/graph.py`: word-level pin-expanded DiGraph; wiring carries
  intersecting actual net bits, names, widths and available signedness. Pin
  boundaries preserve mux branch annotations and memory read/write separation.
  Unsupported cell, blackbox, split and memory storage relations are separate
  cut records, not supported graph edges. Recognized hold muxes normalize to
  enables. Reset pins are excluded from data paths.
- `backend/rtlviz/analysis/loops.py`: SCC classification and condensation;
  combinational cycles fail explicitly. Recurrent SCCs retain internal graphs
  and shortest weighted entry/exit transfers, rather than zero-depth collapse.
- `backend/rtlviz/analysis/register_depth.py`: finite delay-set DP, kinds,
  alignment, recurrence/first influence/unbounded history/acyclic alternatives,
  unindexed gates, local constant exclusions, modeled/unmodeled routes and
  ordered domain alternatives. No indexed feasibility or cycle enumeration.
  There is a per-module timeout, and timeout fails without publishing a partial
  exact result. `Analyzer` caches symbolic analysis by exact module/revision;
  `bind_instance_clocks` can rebind parent clocks without rerunning shared work.
  Internal clock identities are instance-scoped. Instance views disclose
  `parent context not applied`; module views disclose binding dependence.
- `backend/rtlviz/memory.py`: loader-boundary memory normalization for collected
  `$mem`/`$mem_v2` and split read/write/init cells. Read-address timing is 0 for
  async and 1 for synchronous ports, plus explicit downstream registers.
  Unknown split-memory depth remains null if no declaration supplies it.
  Clock, enable, edge, reset/init, transparency and collision facts are retained.
  Write-data/address/enable relations stay unavailable, including with a modeled
  bypass. Read/write clock differences do not create a storage CDC claim.
- `backend/rtlviz/__main__.py`: additive `analyze` command, one JSON object on
  stdout, errors on stderr/nonzero exit. `--module` elaborates a standalone
  module; `--analysis-timeout` is a run setting. Known detailed v2 budgets are
  rejected as unavailable in v1. The JSON header lists deferred capabilities.

## IR compatibility

The accepted Phase 2 inventory schema had registers and instances but no cells,
net connectivity or memory port facts. Timing cannot be derived from that
inventory alone without reading raw netlists inside analysis or inventing edges.
The only schema change is additive: Module gains `cells`, `nets`, `memories`
and `connectivity_available`. Existing fields, register extraction and serialized
inventory meanings are unchanged. `loader.py` is the only netlist-to-analysis
boundary. Old retained IR without connectivity is rejected explicitly for P5a;
reload its elaborated netlist. No renderer/generator changes were made.

## Acceptance fixtures and tests

`backend/tests/test_phase5a.py` discovers **only** `tests/golden/*.yaml` with a
nonrecursive glob and explicitly asserts exclusion of the v2 subtree. Timing
goldens assert their expected keys, including kinds, delays, orthogonal metadata,
alignment, route cuts and clock binding. Existing FSM-only and standalone
inventory-only specs remain discovered but are skipped with their owning-phase
reason; P13 and P3 own those assertions. No existing golden was edited.

Copied absent root specifications verbatim from PLAN 13.5, with comments citing
the source: accumulator, accumulator_direct, cdc_acc, mux_reg, mixed_edge,
ram_sync, ram_async, ram_bypass, ram_bypass_local, two_clock_bindings and
two_filters_standalone. Added gated_two_stage from PLAN 8.3's v1 D3-D5 semantics.
The retained local-constant memory-route exclusion is also exercised through
explicit synthetic IR, as PLAN requires when the frontend removes that route.

Synthetic tests additionally cover multiple depths, actual wire-bit evidence,
combinational-loop errors, opposite unindexed literals retained in v1, inverted
clock equivalence, hold mux normalization, reset exclusion, collected/split
memory forms, synchronous read weight counted once, memory plus opaque routes,
distinct cut prefix depths, timeout failure, and a reconvergent 2**20-route shape
without condition enumeration. CLI success/failure tests parse stdout as one
JSON object. PyRPL-dependent existing tests retain their absent-source skips;
no dependency on the unavailable PyRPL checkout was added.

## Verification status, conflicts and review risks

**Not accepted yet. No Python, pytest, Yosys or WSL execution occurred here.**
Only source inspection, git whitespace checks and LF/UTF-8 checks are available.
No observed golden conflict has been resolved by changing an expectation.
Observed local checks: `git diff --check` exited 0; formatting checks on the 19
new files found no CR characters, trailing whitespace or missing final newline.
All 22 changed/new files were normalized to UTF-8 without BOM and LF. A scoped
git diff listed no changes to the four reviewer-owned files.

The reviewer should particularly inspect frontend-specific memory cell metadata,
whether `opt_dff` produces the expected synchronous/enable register forms, and
SCC boundary counting. The graph is pin-expanded at word granularity, not a
bit-level arithmetic dependency proof. Gate/term sets are structural unions,
not conjunctions with a satisfiability guarantee. Multi-domain recurrent SCCs
retain shortest-route segments and list other domains separately as unordered;
they withhold timing rather than inventing an infinitely repeated domain order.
Multiple opaque cuts may leave entry_depth null when a prefix is itself
unmodeled. Independent review of these less-common cases remains necessary.

The shared cache is in-memory for one loaded design, not a persistent disk
analysis cache. Binding does not refine parent constants, enables or aliases.
No diagrams, FSM timing extraction, background refinement or per-fact freshness
were added. Page-level revision/status is carried from the supplied IR.

Reviewer-owned `docs/progress-report.md`, PLAN.md, AGENTS.md and README.md were
not edited, following the task's specific parallel-work ownership rule. No
commit was made; all edits are confined to this Windows worktree.

## Exact primary WSL verification commands

After the reviewer syncs these changes into `/home/siddhartha/rtlviz`:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_phase5a.py -q
.venv/bin/python -m pytest backend/tests
.venv/bin/python -m rtlviz analyze examples/tiny/two_stage.sv --top two_stage
.venv/bin/python -m rtlviz analyze examples/tiny/accumulator_direct.sv --top accumulator_direct
.venv/bin/python -m rtlviz analyze examples/tiny/cdc_acc.sv --top cdc_acc
.venv/bin/python -m rtlviz analyze examples/tiny/mixed_edge.sv --top mixed_edge
.venv/bin/python -m rtlviz analyze examples/tiny/two_clock_bindings.sv --top two_clock_bindings
.venv/bin/python -m rtlviz analyze examples/tiny/ram_sync.sv --top ram_sync
.venv/bin/python -m rtlviz analyze examples/tiny/ram_bypass.sv --top ram_bypass
.venv/bin/python -m rtlviz analyze examples/tiny/ram_bypass_local.sv --module ram_bypass_local
.venv/bin/python -m rtlviz analyze examples/tiny/two_stage.sv --top two_stage --frontend verilog
.venv/bin/python -m rtlviz analyze examples/tiny/ram_sync.sv --top ram_sync --frontend verilog
```

Run twice for deterministic JSON comparison with stdout redirected to two
repository-local files; check both JSON objects and compare their bytes. Use
repository-local cache/temp directories for all reviewer additions. Report exact
failures without weakening the root goldens, then return them for correction.

## Reviewer verdict (2026-11-19): Phase 5a ACCEPTED

Verified in WSL by the delegated reviewer: suite 103 passed, 3 skipped (PyRPL; two goldens owned
by inventory/FSM phases). v1 goldens (tests/golden/*.yaml only; v2 excluded by a non-recursive
runner) were checked verbatim against PLAN.md 13.5. Review rounds fixed gate collection for
muxes absorbed into opposite-polarity `$sdff` controls (gated_two_stage), shared symbolic
analysis for structurally identical slang per-instance modules (two_clock_bindings,
analysis_runs: 1). Codex hit its usage limit during round 3, so the reviewer implemented the
last fix: gate terms are traced through simple combinational cells to named RTL signals
(D3 unindexed terms), reset sources are excluded under the reset-deasserted assumption, and an
untraceable cone is reported as `derived logic`, never a `$` net name
(test_gate_terms_are_named_and_exclude_reset, both frontends).

Real design: PID (pid+filter+lpf, slang) analyses in ~1.7 s; dat_i→dat_o recurrent,
first_influence 4, acyclic_delays [4]; gates are named mode/saturation signals only
(enable_differential_mode, filter_on, highpass, ival_write, pause_i, int_sum, pid_sum,
pid_out, out_max, out_min). Capture: docs/verification/phase5a/pid.analyze.json.
