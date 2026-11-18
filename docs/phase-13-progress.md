# Phase 13: FSM extraction and timing (v1)

## Reviewer round 1 follow-up

Reviewer-observed WSL result: **73 passed, 4 failed, 1 skipped (PyRPL)**.
Failures were both real-frontend golden checks, CLI event timing, and the
optional-page timing assertion. This supersedes any implication below that
the acceptance gate has passed. No new Python/Yosys executions were possible
in this sandbox after the feedback.

Root causes identified in the supplied netlists and extracted reports:

1. JSON bit integers were reused across the pre-extraction and post-extraction
   snapshots. These are independent namespaces. The worker now binds each
   extracted CTRL_IN/CLK/ARST bit to the control snapshot by wire name and bit
   offset, and fails explicitly on absent/ambiguous identities.
2. State enables use packed `$ne` comparisons and `$reduce_and`. Evaluation
   previously returned unknown whenever any packed input was unknown, even
   when a known mismatch decided the result. Added partial comparison and
   reduction evaluation. Dependencies now simplify with reset deasserted and
   the current state's encoding, visiting only usable transition cubes and
   selected mux branches. This is state-local FSM analysis, not general
   path-condition enumeration.
3. Slang drops enum attributes in the real capture. Added pyslang elaboration
   of the recorded top/parameters to recover the enum type of the matched
   state variable. Labels are matched by encoding, with explicit provenance.
   If unavailable, the diagram shows encodings and the unavailable reason.
4. The temporary worker directory was deleted without preserving evidence.
   Each run now atomically publishes exact stdout/stderr text, the script,
   controls.json, fsm.json, and analysis.json under
   `<cache-dir>/fsm/<elaboration-revision>/`. JSON replies include artifact paths.
   Evidence survives tool failure where the tool returned output.

Control descriptions use named leaves, expression slices, zero extensions,
and explicit derived-logic labels; raw integer-bit lists are no longer a
display fallback. Added regressions against both supplied real frontend JSON
files and extracted transition tables. These pin per-state enable dependencies,
LOAD's constant load, decrement behavior, dwell/timing, enum recovery, and the
actual source's existing default branch. Integration checks also assert no
missing-default warning and reparse the real persisted FSM stdout.

The raw FSM pass text did not exist in the supplied round-1 evidence. Tests are
ready to consume `docs/verification/phase13/fsm_info-verilog.txt` and
`fsm_info-slang.txt` once captured; they explicitly skip until present. No
hand-authored text is represented as a real capture. Keep the reviewer-supplied
JSON evidence alongside these regression tests.

Round-2 WSL rerun (after sourcing the suite and setting repository-local TMPDIR
as below):

```bash
.venv/bin/python -m rtlviz fsm examples/tiny/fsm_counter.sv --top fsm_counter --frontend verilog --cache-dir .rtlviz/phase13-r2-verilog
.venv/bin/python -m rtlviz fsm examples/tiny/fsm_counter.sv --top fsm_counter --frontend slang --cache-dir .rtlviz/phase13-r2-slang
```

Copy each JSON reply's `artifacts["fsm_info.stdout.log"]` to the corresponding
`docs/verification/phase13/fsm_info-<frontend>.txt`, then run:

```bash
.venv/bin/python -m pytest backend/tests/test_fsm.py -q
.venv/bin/python -m pytest backend/tests -q
git diff --check
```

Remaining runtime risks: verify pyslang enum API compatibility and the alias
join on the actual worker snapshots. The original four failures and the new
real-evidence regressions must pass before claiming P13 acceptance.

---

Implementation is ready for delegated WSL verification; this is not a passing
phase-gate claim. No Python, Yosys, WSL, or network commands were run here. No
commits were made. Reviewer-owned PLAN.md, AGENTS.md, README.md and
docs/progress-report.md were left untouched as requested.

## Implementation

- Added `backend/rtlviz/fsm.py`: independent extraction process, fsm_info and
  KISS2 parsers, $fsm parameter-table fallback, state encodings/reset/transition
  cubes, dedicated dwell/event timing, reachability diagnostics and Mermaid.
- Worker recipe: `read_json <immutable frontend output>; dffunmap;
  opt -nosdff -nodffe; write_json <worker controls>; fsm_detect; fsm_extract;
  fsm_info; write_json <worker extraction>`. Unmapping exists only in the worker
  because the frontend's existing opt_dff can produce enabled/synchronous-reset
  cells before FSM detection. No primary netlist is rewritten. No prohibited
  synthesis/flattening/memory-flop movement was introduced.
- Added `fsm_netlist.py`: conservative control-cone descriptions/evaluation;
  unsupported cells/unknown values remain unknown. Constant counter timing
  requires feedback arithmetic, a unique predecessor load, and deterministic
  exit; bounded to 65,536 dwell steps. Symbolic unsigned decrement-to-zero loads
  report `N + 1`, `inferred`, and the sampled source signal. Other symbolic
  arithmetic stays unavailable.
- Added `fsm_source.py`: pyslang syntax-only missing-default checks. It never
  supplies connectivity; missing source evidence explicitly reports diagnostic
  unavailability. Arithmetic feedback registers are listed as counters, not
  invented FSMs. Reachability is relative to the extracted graph/reset state.
- Mealy/Moore outputs report same-cycle behavior. Simple registered outputs add
  one clock; enable/feedback or clock boundaries withhold event timing.
- Added `fsm` CLI JSON command and optional `gen --fsm`. Stdout remains one JSON
  object; tool failures use the existing nonzero JSON-error path. `rtl_fsm` is
  explicitly unavailable in v1; no MCP implementation was added.
- Generator stores optional `fsm_analysis` beside the Phase 2 inventory payload;
  Phase 2 dataclasses/schema fields are unchanged. Rendering adds a GEN `fsm`
  section, fixed/waiting styles, inferred `*`, timing terms and source links.
  Subsequent generation without `--fsm` clears the previous FSM section.
- Split children are analyzed separately with their own frontend/revision and
  prefixed module identities matching the loader. The report retains
  design-in-parts provenance; no stub-to-child timing is composed.

## Acceptance tests written

`backend/tests/test_fsm.py` includes parser-only tests and an explicit synthetic
worker netlist which assert LOAD=1, CALC=10 inferred, IDLE/WAIT_RDY waits,
start→done=`12 + w`, Mealy dependencies, symbolic counter loads, registered
output +1, clock-boundary withholding, unknown-cell behavior and reachability.
It includes pyslang default-branch checks, real Yosys tests for slang/verilog,
immutable frontend JSON, CLI JSON, optional page determinism/manual-note
preservation and removal of the optional section. The v1 golden YAML now pins
classifications and inference flags; its `on` keys are quoted to avoid YAML 1.1
boolean-key coercion by PyYAML.

The text parser fixtures are representative hand-authored fsm_info/KISS2 text.
They are **not verified captures**: actual capture/format validation remains a
reviewer action because this sandbox cannot run Yosys. The integration tests are
intended to expose actual tool-format or frontend differences.

## Verification and open risks

Observed local verification: `git diff --check` returned exit 0. A PowerShell
inspection found zero CR bytes in every touched file and no trailing whitespace
in the added files (including fixtures and this report).
No executable test results are claimed.

Reviewer must validate Yosys text/$fsm packing and enum-name retention with
both frontends, pyslang syntax API compatibility, extraction after worker-only
dffunmap, and Mermaid rendering in the extension. Counter inference intentionally
withholds unsupported patterns, signed symbolic loads, ambiguous/cyclic event
routes and unknown conditions. Event formulas use the accepted event edge,
exclude initial idle waiting, and count extra waiting clocks symbolically.
No general stage-indexed path enumeration or structural-path replacement is
implemented.

Run in the primary Ubuntu checkout after syncing/merging this worktree:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/cache .rtlviz/phase13-pages
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_fsm.py -q
.venv/bin/python -m pytest backend/tests -q
.venv/bin/python -m rtlviz fsm examples/tiny/fsm_counter.sv --top fsm_counter --frontend verilog --cache-dir .rtlviz/cache
.venv/bin/python -m rtlviz fsm examples/tiny/fsm_counter.sv --top fsm_counter --frontend slang --cache-dir .rtlviz/cache
.venv/bin/python -m rtlviz gen examples/tiny/fsm_counter.sv --top fsm_counter --fsm --out .rtlviz/phase13-pages --cache-dir .rtlviz/cache
git diff --check
```

Capture actual FSM text by reading the generated frontend JSON into a separate
Yosys process with the worker recipe above and redirecting its log into a
repository-local file. Do not run the passes in the primary analysis process.

## Reviewer verdict (2026-11-19): Phase 13 ACCEPTED

Codex hit its usage limit mid-round; the reviewer (Claude) finished the final wiring:
`display_transitions` (state-local simplification in fsm_conditions.py) is now attached to
each machine and used by the renderer; reset is drawn once as `[*] --> IDLE` with a
"rst returns to IDLE" note; "1 clock" grammar; heading uses the state register name.

Verified in WSL against real Yosys captures (docs/verification/phase13/): suite 87 passed,
1 skipped (PyRPL). On examples/tiny/fsm_counter.sv, under both verilog and slang:
IDLE waits for start, LOAD = 1 clock, CALC = 10 clocks (inferred), WAIT_RDY waits for ready,
start → done = 12 + w; enum names recovered under slang; no missing-default warning; `cnt`
reported as a counter. The rendered stateDiagram-v2 has exactly 7 transitions
(IDLE↔LOAD/self, LOAD→CALC, CALC self/→WAIT_RDY, WAIT_RDY self/→IDLE) and is identical across
frontends. FSM passes run on a separate copy; the shared netlist is asserted unchanged.
