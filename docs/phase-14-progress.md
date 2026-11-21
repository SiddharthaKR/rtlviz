# Phase 14: Facts diff [v2]

Implementation submitted for WSL review. Python, pytest, Yosys and npm tests
have **not** been run in this Windows mirror. No runtime acceptance or timing
result is claimed. No commit, installation, network access, upstream RTL edit,
golden edit or protected-document edit was performed.

## Reviewer round 1 correction (pending WSL rerun)

Reviewer-reported results for the preceding tree: **382 passed, 14 skipped,
2 failed**. Real-PyRPL sources were absent in that worktree. The missing-module
verilog generation test regressed; the cached CLI timing test took 2.1 seconds
under full-suite load and passed in isolation. Those results do not verify the
correction below. No Python, Yosys, pytest or npm command was run locally for
this correction.

The regression came from calling P7's full shared timing analyzer as an
unconditional prerequisite of snapshot collection. Its graph builder correctly
rejects a connected cell with no known port directions; P14 let that ValueError
escape and fail otherwise valid inventory generation. The graph guard and
accepted loader/renderer behavior are unchanged.

- Optional timing/cache failures are now isolated from inventory collection.
  Unsupported timing has `unavailable` status and the original reason; a budget
  timeout remains provisional. Known top-level inventory is retained. An
  unresolved instance records each known invocation pin name with unavailable
  width, direction and signedness, even when slang withholds placeholder
  connections. Pin names come from the recorded missing-module descriptor or
  actual invocation; widths/directions are never inferred from those sources.
- Snapshot publication has a final nonfatal boundary for extraction, storage or
  metadata errors. It emits a located stderr diagnostic and returns without
  changing successful generation into a failure. Explicit `diff` errors retain
  their existing nonzero failure contract.
- One cached `git rev-parse --show-toplevel HEAD` obtains the root and commit
  per generation. Snapshot attribution and every module-page HEAD comparison
  share the same cache, including missing-Git results. Each optional git process
  has a **1-second** timeout, reduced from 10 seconds. No git or snapshot work
  was added to queries: their `inventory_only=True` return remains before the
  publisher hook on both cold and warm paths.
- New tests cover both frontends' unresolved-module CLI generation and its
  persisted unavailable port facts, retained inventory after analysis refusal,
  nonfatal extractor/storage errors through real generation, one git discovery
  with multiple snapshots and page diffs (including unavailable git), the short
  timeout, and a warm query that forbids snapshot, git, elaboration and fresh
  timing propagation calls. The small missing-module fixture is
  `backend/tests/fixtures/phase14/missing.sv`.

Correction files: `backend/rtlviz/facts.py`, `backend/rtlviz/facts_store.py`,
`backend/tests/test_facts.py`, `backend/tests/test_facts_integration.py`, the
missing-module fixture and this report. No protected document, golden,
extension file, graph connectivity guard or upstream RTL was changed.

Exact reviewer rerun commands, from the primary WSL checkout after syncing:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_index.py -k missing_module_preserves_connections_without_port_claims -q --basetemp=.rtlviz/pytest-p14-r1-index
.venv/bin/python -m pytest backend/tests/test_facts.py backend/tests/test_facts_integration.py -q --basetemp=.rtlviz/pytest-p14-r1-facts
.venv/bin/python -m pytest backend/tests/test_queries.py -k cached -q --basetemp=.rtlviz/pytest-p14-r1-queries
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p14-r1-all
(cd extension && npm test)
git diff --check
```

The real-PyRPL commands below still apply when that gitignored checkout is
available. Warm CLI timing under full-suite load and all corrected runtime
results remain unobserved here. Static inspection confirms the cached query's
early return; the new runtime guard test is pending. The combined git discovery
command was run locally and returned exactly the repository root and HEAD.

## Acceptance criteria and implementation

1. **Identity and scope isolation.** `facts.ResultIdentity` implements the five
   fields specified in PLAN section 6. The accepted tree did not yet have this
   type; P14 reuses `frontend.digest`, P3's configuration categories and semantic
   revisions, and P7's shared analyzer cache instead of introducing another
   elaboration/hash engine. Scope, boundary and assumptions each enter the
   snapshot filename hash. Ordinary comparison rejects any difference in these
   fields or instance path, with a located message. Run limits and presentation
   options do not enter the identity. Explicit standalone parameters and the
   P8 bus-base assumption do. Tests cover refusals and coexistence.

2. **Snapshot publication.** Every inventory `gen`/`regmap` publication, including
   warm publication and retained/error inventory, publishes or retains facts at
   `.rtlviz/facts/<result-identity-hash>.json`. The explicit `--facts-dir` option
   on generation and diff supports isolated test/review stores; a custom cache
   directory alone does not move snapshots. `index.json` records the full identity,
   module selection, git commit and eligible commit aliases. Immutable first
   commit baselines under `facts/commits/<commit>/<identity-hash>.json` preserve
   provisional evidence for later same-identity `analysis refined` comparisons.
   Atomic JSON
   replacements and the existing publisher lock serialize writers. A stale
   generation cannot overwrite successful historical evidence. Same-identity
   complete facts survive requests that omit optional FSM/map extraction or
   reduce analysis work. Inventory-only query preparation is not a module-page
   generation and does not publish P14 snapshots.

3. **Facts and instance binding.** Snapshots include ports/ranges, parameters,
   register properties, per-input delay sets and kinds, output alignment,
   requested P13 event timing and requested P8 local/composed register maps.
   Unrequested or unsupported analyses carry reasons. Facts use stable RTL
   names, excluding source-line movement, bit IDs, generated cell IDs and
   evidence/diagnostic changes from comparison. Each instance has its own full
   path. P5a shared routes are rebound through observed ancestor clock pins,
   using the accepted ClockResolver and `_bind`; module-wide timing is never
   substituted after binding fails. Bound register clock identities are retained.
   Ancestor source files enter instance freshness manifests. Independent split
   analyses receive separate standalone identities and design-in-parts provenance;
   they never replace the parent's unknown split cut.

4. **Comparison rules.** `compare_facts(before, after)` is a plain Python,
   I/O-free API. It compares values only with complete evidence on both sides
   and freshness relative to each snapshot's own revision. Historical baselines
   do not have to match today's workspace. Missing facts require a complete
   collection on the missing side before being treated as additions/removals.
   Provisional-to-complete transitions at the same revision are reported as
   `analysis refined`. Status/reason changes are not value changes. Stale,
   provisional, unavailable and unexplained same-revision value changes are
   listed in `skipped` with reasons. Unit tests cover these distinctions,
   independent fact freshness and optional-phase evidence churn.

5. **CLI and HEAD.** `rtlviz diff <module-or-instance> [--against HEAD|PATH]`
   reads the latest persisted selection. JSON contains `changes`, `refined`,
   `skipped`, a human-readable `human` list and identity/freshness metadata;
   stdout remains exactly one JSON object. Errors go to stderr and return
   nonzero with a located JSON error. `--snapshot PATH` explicitly selects the
   current side; `--scope` and `--boundary-root` narrow persisted selection.
   A fresh full result is preferred by default; ambiguous instances or
   assumptions are refused. Explicit unavailable scopes never fall back.
   The default baseline is an indexed snapshot proven to match the local HEAD's
   source bytes via shell-free `git rev-parse HEAD`/`git show` subprocesses.
   Dirty-tree generation is recorded with its commit but cannot become that
   commit's baseline. No historical elaboration, checkout or RTL modification is
   performed. If no baseline exists, generate once from clean HEAD or use an
   explicit saved baseline. Edited current inputs are reported stale until gen.
   Git is optional; explicit-snapshot comparison works without it.

6. **Module page and v1 isolation.** `gen --facts-diff` (also available on regmap)
   adds the generated section `Changes since last commit`, with instance/scope/
   boundary disclosure, human lines and skipped reasons. Ordinary v1 page
   generation has no new visible section. Turning it off clears its previous
   generated content while preserving manual regions. The integration test
   checks ordinary page byte stability and repeated v2 rendering. No v1 or v2
   goldens were changed; v1 golden discovery is untouched. No extension or MCP
   implementation was added; P9 remains deferred.

7. **Pipeline acceptance.** The both-frontend test copies
   `examples/tiny/two_stage.sv` to pytest's temporary directory, adds `z_pipe`,
   resets it and changes only the multiplier's z input to the registered value.
   It asserts exactly `path:z->b:delays` `{1}` to `{2}`, `alignment:b`
   `misaligned` to `aligned`, and new register `z_pipe`, with no other value
   changes. The original example is checked unchanged. Small standalone RTL
   fixtures live under `backend/tests/fixtures/phase14/`. Optional real-PyRPL
   snapshot coverage skips cleanly when its RTL checkout is absent.

## Files touched

- `backend/rtlviz/facts.py`: identity, extraction, conservative comparator and
  human formatting.
- `backend/rtlviz/facts_store.py`: atomic/indexed storage, optional local git
  evidence, selection, generation adapter and CLI adapter.
- `backend/rtlviz/__main__.py`: additive diff parser/dispatch, page flag and
  located facts errors.
- `backend/rtlviz/generate.py`: additive snapshot hook and opt-in page flag.
- `backend/rtlviz/render.py`: optional generated changes section.
- `backend/rtlviz/query_cache.py`: optional execution timeout, preserving P7's
  existing default and cache identity; P14 uses the accepted page-analysis
  30-second limit.
- `backend/tests/test_facts.py`: tool-independent comparison, storage, git and
  JSON CLI tests.
- `backend/tests/test_facts_integration.py`: real frontend, generation,
  temporary pipeline edit, instance binding and optional PyRPL tests.
- `backend/tests/fixtures/phase14/{pipeline,instances,missing}.sv`: standalone fixtures.
- `docs/phase-14-plan.md` and this report.

## Exact reviewer commands

Run after syncing these files into the primary checkout, with existing tools:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/cache
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_facts.py backend/tests/test_facts_integration.py -q --basetemp=.rtlviz/pytest-p14
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p14-all
(cd extension && npm test)
git diff --check

# Clean tracked RTL supplies a HEAD baseline; no example edits.
.venv/bin/python -m rtlviz gen examples/tiny/two_stage.sv --top two_stage --frontend verilog --out .rtlviz/p14-tiny --facts-diff
.venv/bin/python -m rtlviz diff two_stage --against HEAD
```

Independent manual acceptance using a repository-local temporary copy:

```bash
mkdir -p .rtlviz/p14-edit
cp examples/tiny/two_stage.sv .rtlviz/p14-edit/two_stage.sv
.venv/bin/python -m rtlviz gen .rtlviz/p14-edit/two_stage.sv --top two_stage --frontend verilog --cache-dir .rtlviz/p14-edit/cache --facts-dir .rtlviz/p14-edit/facts --out .rtlviz/p14-edit/pages
.venv/bin/python - <<'PY'
import json
from pathlib import Path
from rtlviz.facts_store import FactsStore
directory = Path('.rtlviz/p14-edit')
baseline = FactsStore(directory / 'facts').latest('two_stage')
(directory / 'baseline.json').write_text(json.dumps(baseline) + '\n')
p = directory / 'two_stage.sv'
s = p.read_text()
s = s.replace('  logic [W:0] a;', '  logic [W:0] a;\n  logic [W-1:0] z_pipe;')
s = s.replace("begin a <= '0; b <= '0; end", "begin a <= '0; b <= '0; z_pipe <= '0; end")
s = s.replace('b <= a * z;', 'z_pipe <= z;\n      b <= a * z_pipe;')
p.write_text(s)
PY
.venv/bin/python -m rtlviz gen .rtlviz/p14-edit/two_stage.sv --top two_stage --frontend verilog --cache-dir .rtlviz/p14-edit/cache --facts-dir .rtlviz/p14-edit/facts --out .rtlviz/p14-edit/pages
.venv/bin/python -m rtlviz diff two_stage --facts-dir .rtlviz/p14-edit/facts --against .rtlviz/p14-edit/baseline.json
```

Real PyRPL, only when the gitignored checkout exists; no upstream edits:

```bash
rtl=examples/pyrpl_src/pyrpl/fpga/rtl
driver=examples/pyrpl_src/pyrpl/hardware_modules
if test -d "$rtl"; then
  .venv/bin/python -m rtlviz gen "$rtl/red_pitaya_pid_block.v" "$rtl/red_pitaya_filter_block.v" "$rtl/red_pitaya_lpf_block.v" --top red_pitaya_pid_block --frontend verilog --regmap --driver-dir "$driver" --facts-diff --out .rtlviz/p14-real-pid
  .venv/bin/python - <<'PY'
import json
from pathlib import Path
from rtlviz.facts_store import FactsStore
s = FactsStore('.rtlviz/facts').latest('red_pitaya_pid_block')
Path('.rtlviz/p14-real-pid/baseline.json').write_text(json.dumps(s) + '\n')
PY
  .venv/bin/python -m rtlviz diff red_pitaya_pid_block --against .rtlviz/p14-real-pid/baseline.json
  .venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --regmap --driver-dir "$driver" --facts-diff --out .rtlviz/p14-real-full
fi

# Exercise requested P13 timing snapshots using the existing FSM fixture.
.venv/bin/python -m rtlviz gen examples/tiny/fsm_counter.sv --top fsm_counter --fsm --facts-diff --out .rtlviz/p14-fsm
```

The real-PyRPL baseline above is explicit because its sources are gitignored;
vendor/include dependencies outside git also prevent proof of a HEAD baseline.
This is a disclosed unavailable baseline, never an inferred historical result.
Inspect full-design split snapshots and confirm the parent cuts remain unknown.

## Proposed protected-file rule for the reviewer

AGENTS.md was not edited. Proposed rule text:

> after editing RTL, run the facts diff and confirm every change is intended before reporting done

With this implementation, run generation first to refresh the snapshots, then
run diff; a changed-but-ungenerated workspace is explicitly stale.

## Open risks and verification limits

- Runtime results for the round 1 corrections remain unobserved here; the WSL
  commands above are the acceptance gate. No extension
  changes were needed, but its existing suite remains a regression gate.
- Accepted P5a does not implement v2 indexed feasibility or parent enable/alias
  refinement. P14 does not implement those other phases. Affected instance
  timing is provisional with reasons; snapshots disclose module-local scope of
  feasibility. Unknown/unsupported overall delay sets remain unavailable;
  recurrence retains null delays. This intentionally limits comparable values.
- HEAD needs a previously generated matching baseline. Untracked/generated or
  external inputs cannot be proved to belong to a commit; use an explicit
  snapshot in those cases. No historical baseline is fabricated automatically.
- Storage retains revision snapshots without automatic pruning. Optional
  per-identity completion can replace provisional evidence; save an explicit
  copy if you need to compare successive refinement states of one identity.
- P5a's private `_shared`/`_bind` adapters are reused for exact route binding;
  changes to those interfaces need the P14 instance tests. Full PyRPL time/size
  impact needs measurement; git object reads are cached within each publication.
- Snapshot/index files use atomic individual replacement, not a filesystem-wide
  transaction. A crash between them may leave an unindexed complete snapshot;
  a retry restores the index. Publishers serialize on the existing Linux lock.

## Observed static checks

`git diff --check` produced no diagnostics. The diff for AGENTS.md, PLAN.md,
README.md, docs/progress-report.md and tests/golden was empty. A byte scan found
no carriage-return bytes in the touched/new files; the added files also
had no trailing-whitespace matches. Runtime tests are pending and must not be
inferred from these static checks.

## Reviewer verdict (2026-11-21): ACCEPTED [v2] (pending merge with P9)

Codex implemented P14 over two rounds. Round 2 fixed a regression: a
generation with a missing module failed in snapshot code. The reviewer then
corrected one over-strict test Codex wrote. P7 queries always run in-memory
propagation, so a cached repeat may propagate but must not re-elaborate,
call git or write snapshots.

Worktree suite: 393 passed, 14 skipped (real PyRPL is absent in the
worktree). `test_cached_cli_under_one_second` is flaky only under the slow
/mnt/c full-suite load and passes in isolation. P14 tests: 73 passed.

Acceptance, run by hand: one pipeline register added to two_stage gives
- `path:z->b:delays [1] → [2]`
- `alignment:b misaligned → aligned`
- `register:z_pipe added (clk pos, sync reset rst → 0, 16 bits)`

No other changes are reported. FSM and regmap are listed as skipped, with
reasons.

The MCP tool `rtl_facts_diff` will be added with P9.
