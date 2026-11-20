# Phase 5b implementation report (v1)

Implementation submitted for review; acceptance is **not verified locally**.
Scope is PLAN Decision 20's v1 column, section 8.2, P5b's diagram/path output,
and Decision 22's existing split boundaries. No goldens were changed.

## Blocking disclosure review follow-up

Latest reviewer-observed WSL result for the preceding tree: **228 passed,
2 skipped**. The reviewer also observed structurally correct real PID diagrams
and all **187 PyRPL diagrams at or below 30 nodes**. These results precede the
changes in this section. Acceptance remained blocked by misleading, unbounded
value-based consumer attribution; a green test suite did not establish that
the diagnostic text was correct.

Removed all matching of x/z literal values to named-net consumers. There is no
"Possible consumers" output. Named constant nets now require separate evidence
that their declarations are actually read. The existing supplementary pyslang
elaboration records read declaration identities (name/file/line/column), with
assignment-LHS occurrences excluded. The loader adds source-read provenance to
an IR net only on an exact declaration match. This supplies diagnostic evidence,
never source-to-cell connectivity; unused `kd_reg` and `kd_reg_r` declarations
do not inherit `kd_reg_s`'s readers. The existing `parameters.py` hash invalidates
the frontend/inventory cache, ensuring this evidence is regenerated. No IR
dataclass or connectivity schema changed; net records gain optional source-read
provenance. If the supplementary compiler cannot provide it, constant-net names
are omitted rather than guessed. It currently supplements the selected top;
other module pages still receive the cell-local operand diagnostics below.

Named-net rows list affected declared bit ranges and declaration links. Exact
integer-wire consumers remain listed (up to two per row, then an omitted count).
For undefined constants, the section says once:
"consumers not recoverable: the frontend replaced this undriven net with undefined constants".
Scoped shadowing links remain separate declaration facts, not consumer claims.

Added operator-level diagnostics derived only from each cell's input operand
bits. Supported arithmetic/logic/compare cells with an entirely x/z or entirely
driverless operand get one source-linked line naming their block and operand.
An integer bit without a driver represents the same undefined-input condition
under verilog. Defined 0/1 or partially defined operands do not trigger this
whole-operand fact. Mux/pmux/bmux/demux, registers, wiring and clock buffers are
excluded. The real PID test requires a pid_sum merge warning at source line 325
under both frontends, independent of named-net disclosure.

The combined **Connectivity diagnostics** section is limited to ten entries
plus an omitted count and a UTF-8 byte budget below 4 KiB. Operator facts precede
named-net facts. The diagram's list of undriven names is capped at ten as well.
Tests cover no value-based attribution, unused same-literal declarations,
read/write and shadowed declaration identity, exact loader provenance binding,
undefined versus defined operands, exclusion of mux/register defaults, bounded
diagnostics, and real-PID declaration/operand links without config/rdata reader
noise. The synthetic connected-D and 30-node assertions remain unchanged.

Files changed this round: `parameters.py`, `loader.py`, `blocks.py`,
`diagram_sections.py`, `backend/tests/test_phase5b.py`, and this report. No
goldens, upstream RTL, protected documentation or commits were changed.
No Python, pytest or Yosys execution was possible here. The new supplementary
AST traversal and matching must be verified in WSL, including its behavior when
source-read provenance is unavailable. Rerun the focused phase tests and full
backend suite using the commands below, and inspect the actual D=1 diagnostic
section. Static check results for this correction round are recorded below.

Observed correction-round checks: `git diff --check` exited 0; all six correction
files passed strict UTF-8/LF, trailing-whitespace and final-newline checks. The
diff for the four prohibited documentation files was empty. A source search
found no remaining value-matched consumer-attribution code. No commit was made.

## Previous slang undefined-bit follow-up (superseded diagnostic policy)

Latest reviewer-reported WSL result for the preceding tree: **220 passed,
5 failed**, all slang-only: the four
`test_disconnected_generate_branch_survives_and_discloses_shadowing[*-slang]`
cases and `test_real_pid_derivative_one_acceptance[slang]`. The local reviewer
capture `.rtlviz/p5b-slang-fail.txt` shows the first missing-disclosure failure.
The reviewer verified slang emits module-level `kd_reg_s` with string `x` bits,
where verilog preserves driverless integer wire bits. These results precede
the correction below; no new executable results are claimed.

At that submission, the P2 loader already copied string constant bits verbatim into IR net vectors
and cell connections. No loader, IR schema, frontend, graph or timing changes
are needed. `blocks.py` now detects named read nets with undefined `x`/`z`
constants as well as driverless integer bits. Valid `0`/`1` constants are never
classified as undriven. `diagram_sections.py` uses the same helper to disclose
affected declared bit ranges (including offset/ascending declarations), source
links and the existing local-shadowing evidence.

The previous diagnostic policy handled partial undefined vectors conservatively at bit granularity: only
driverless/undefined positions are listed, rather than declaring the whole bus
undriven. Constant literals have no wire identity in the IR: if logic reads an
`x`/`z`, multiple named vectors containing that literal may be candidates. The
page explicitly discloses this ambiguity and labels literal-based consumer
matches **Possible consumers**; it does not claim a wire alias. Driverless
integer-bit consumers remain exact. The existing graph continues to omit all
constant bits from wiring; disclosure detection adds no diagram edges.

Frontend-independent tests construct P2-shaped IR and exercise the real
ModuleGraph/detection/disclosure path for all-x and all-z inputs, valid 0/1
constants, unread unknowns, same-literal candidate names, source-linked
shadowing, absence of constant wire edges, and partial driverless/undefined
ranges in both declaration directions. The existing real/synthetic frontend
tests remain in place. This round changes only `blocks.py`,
`diagram_sections.py`, `test_phase5b.py` and this report; no goldens changed.

The reviewer must rerun `.venv/bin/python -m pytest backend/tests/test_phase5b.py -q`
and `.venv/bin/python -m pytest backend/tests` in the configured WSL environment.
No Python/pytest/Yosys execution was performed here under the existing Windows
constraints. Static-check results for this round are recorded below.

Observed static checks: `git diff --check` exited 0. All four correction files
passed strict UTF-8, LF, trailing-whitespace and final-newline checks. The diff
for PLAN.md, AGENTS.md, README.md and docs/progress-report.md was empty. No commit.

## Reviewer follow-up: amended real-PID acceptance

Reviewer-reported WSL results for the preceding tree: **215 passed, 2 failed**,
`test_real_pid_derivative_one_acceptance[slang]` and `[verilog]`.
These are not results for the corrections below. The reviewer verified the
unmodified stock PID: module-level `kd_reg`, `kd_reg_r`, `kd_reg_s` are declared
at lines 268-270; the enabled generate block at lines 272-296 redeclares/drives
local registers at lines 275-277. `pid_sum` at line 325 reads the undriven
module-level `kd_reg_s`. The frontends faithfully represent that shadowing bug.

The user relayed this reviewer ruling, which amends real-PID P5b acceptance:

- DERIVATIVE=0: D logic stays absent.
- DERIVATIVE=1: show the generate-local D arithmetic/register cone as a distinct
  branch fed by error, separate from P/I. Explicitly disclose the sum's undriven
  module-level `kd_reg_s`, the local declaration shadowing it, and source links.
  There must be **no D-to-sum edge**. Keep the 30-node diagram checks.
- The independent `pid_like` fixture retains strict connected-D acceptance.

Corrections for review:

1. `yosys/script.ys.j2` preserves source-named scoped wires before `opt_clean`
   using `setattr -set keep 1 w:*.* w:$* %d`. The selection subtracts internal
   `$` wires, whose source filenames can also contain dots. This retains
   disconnected named/unnamed generate declarations and their driving cones;
   it adds no connections, optimization passes or source edits. The existing script hash
   invalidates frontend and inventory caches, so regeneration re-elaborates
   instead of trying to recover missing logic from an older pruned IR.
2. `blocks.py` uses driven scoped declarations as additional inspection roots,
   retaining their ancestors. Dead-end core components become separate branch
   blocks, rather than merging into the observable trunk or disappearing.
   Blocks with no output path carry an explicit dead-end annotation.
3. `diagram_sections.py` links undriven declaration, consuming cell/merge, and
   separately driven same-leaf scoped declaration locations from the IR. It
   identifies module-level/local shadowing, states the nets are distinct, and
   adds no driver or edge. The diagram points readers to these diagnostics.
4. Updated the two real-PID tests to the amended ruling, including D arithmetic,
   scoped register membership, error-to-D connectivity, absent D-to-sum edge,
   linked disclosure and node budget. Register matching now removes individual
   packed/generate index brackets rather than dropping everything after the
   first bracket. Added independent `generate_shadow.v` regressions for both
   frontends, named/unnamed generates and DERIVATIVE=0/1. These catch both
   frontend pruning and renderer omission; the connected fixture is unchanged.

No pytest/Yosys/Python run was possible locally in this correction round; the
same Windows restrictions apply. The real source remains absent here. Review
must rerun the phase file and full backend suite using the commands below,
including both real-PID cases. No acceptance or green-suite result is claimed.
Correction-round static checks: `git diff --check` exited 0; all ten phase files
passed UTF-8/LF, trailing-whitespace and final-newline checks. The diff for the
four prohibited documentation files was empty. No commit was made.

## Implementation and acceptance coverage

- `blocks.py` partitions the accepted P5a graph into shared trunks, exclusive
  branches, merge operators and remaining stages. Ancestor traversal stops at
  ports and inferred bus/config side inputs. P5a register-containing SCCs are
  collapsed and marked as recurrences. Child instances, memories and blackboxes
  retain explicit boundaries. Labels use net-name prefixes/operators and `*`
  for inferred names. Existing P3 YAML `blocks` label/membership overrides are
  applied only during presentation, including module/base-module qualification;
  moving a recurrent element moves the whole recurrence.
- `diagram_sections.py` adds generated diagram, blocks and paths sections to
  module pages. Top diagrams show block connections; block sub-diagrams show
  registers distinctly and collapse recurrences/control groups. Tables include
  operators, register widths, explicit shift-cell amounts when retained in IR,
  source links and child-page links. Output timing labels, unindexed gates,
  recurrence/first influence, memory cuts and misalignment come from P5a.
  Clock binding and parent-context limitations are disclosed. Timing failures
  show an unavailable reason and fall back to local connectivity where possible.
- `mermaid.py` emits deterministic IDs and escaped labels in a constrained
  flowchart grammar. Every diagram respects `maxDiagramNodes` (default 30),
  including grouping frames. Larger diagrams split deterministically; crossing
  edges remain listed between the parts. A budget of one omits grouping frames
  and still preserves all nodes/connections. A structural validator checks the
  emitted subset before publication; this is not an actual Mermaid-engine run.
- PID acceptance tests assert filter -> error trunk -> separate P/I branches ->
  sum -> saturation and an integrator recurrence. Both frontends and derivative
  settings are covered by an independent, connected PID-shaped RTL fixture.
  Optional stock PID tests assert the same chain, D absent by default, and D
  present/disconnected at DERIVATIVE=1 under the ruling above. Optional full-stock PyRPL generation checks
  every emitted diagram against 30 nodes and checks split provenance/child pages.
  Real-source tests skip when their required checkout files are missing.
- Every block-model edge retains actual graph net bits and source/destination
  pins. Tests compare this evidence to IR connections and compare top-diagram
  edges to that model. Grouping, bundling and splitting add no connectivity.
  Unsupported storage/split/blackbox relations remain explicitly unmodeled.

## Review of the interrupted work

Retained the graph-based partition/render implementation and PID fixture, then
corrected common-trunk calculation for three or more merge inputs: the trunk
is the intersection of all cones, not the union of pairwise intersections.
Partially shared logic remains separate and every element is assigned once.
Also fixed override-name collisions and base-module scoping, one-node budgets,
and signedness fallback (a producer's A_SIGNED does not establish its output's
signedness). Added edge provenance and retained-shift details.

The original submission kept strict connected-D acceptance pending independent
source verification. The reviewer has now confirmed upstream generate shadowing
and amended real-PID acceptance as recorded above. The synthetic fixture remains
independent RTL with a connected derivative path. Neither RTL nor the graph is
patched to manufacture a connection.

Retained the narrowly related `frontend.py` correction: numeric Verilog
`chparam` values are emitted as numeric literals rather than quoted strings,
with cache-recipe invalidation and a width/generate regression test. This is
needed for numeric DERIVATIVE overrides on the verilog frontend. Frontend
selection, hierarchy preservation, split strategy and optimization pass sequence
are unchanged; the scoped-wire preservation attribute is described above.

## Files touched

- Added/reworked `backend/rtlviz/blocks.py`, `diagram_sections.py`, `mermaid.py`.
- Completed the partial edits to `backend/rtlviz/render.py` and retained the
  parameter fix in `frontend.py`. `generate.py` was inspected and left unchanged:
  its fresh/cached paths both call `render_design`, so both obtain the new sections.
- Added/reworked `backend/tests/test_phase5b.py` and
  `backend/tests/fixtures/phase5b/pid_like.v`; the correction round adds
  `backend/tests/fixtures/phase5b/generate_shadow.v` and updates
  `backend/rtlviz/yosys/script.ys.j2`.
- Added this report. No dependencies, IR-schema changes, upstream RTL edits,
  commits, or changes to PLAN.md, AGENTS.md, README.md or progress-report.md.

Tests additionally cover deterministic regeneration through the inventory cache,
manual-note preservation, optional FSM coexistence, YAML presentation changes
without elaboration/revision changes, memory/blackbox cuts, missing connectivity,
timing failure, three-way cone intersections, unique override names, label
escaping, malformed Mermaid rejection, and split connection preservation.

## Verification and reviewer commands

No pytest, Yosys, WSL, Python syntax compilation or Python logic test was run.
Both `python --version` and `py --version` failed because the Windows launchers
were inaccessible. Local verification is limited to source inspection and Git/
PowerShell whitespace, encoding and scope checks; see final local-check note.

Original submission local checks: `git diff --check` exited 0. All eight touched/new files
passed UTF-8 without BOM, zero-CR, no-trailing-whitespace and final-LF checks.
The diff for the four prohibited documentation files was empty. Git emitted
warnings about an inaccessible global ignore file; repository status/diff
commands still completed. Existing inventory-only IR retains its inventory-only
status text, with explicit unavailability of diagram/timing connectivity.

Run in the primary Ubuntu repository after syncing this worktree:

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/cache .rtlviz/phase5b-pages
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_phase5b.py -q
.venv/bin/python -m pytest backend/tests
.venv/bin/python -m rtlviz gen backend/tests/fixtures/phase5b/pid_like.v --top pid_like --frontend slang --out .rtlviz/phase5b-pages --cache-dir .rtlviz/cache
.venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --out .rtlviz/phase5b-pyrpl --cache-dir .rtlviz/cache
git diff --check
```

The full-stock command requires the gitignored PyRPL checkout. Inspect the real
PID page under defaults and a repository-local YAML config with
`params: {DERIVATIVE: 1}`. The parameterized real-PID tests exercise both frontends;
the full-stock test uses the approved verilog/slang PWM split. Capture failures
and source/frontend evidence without changing existing v1 goldens or upstream
RTL. Preview Mermaid in the extension to verify rendering/readability, alongside
the automated grammar, provenance, determinism and node-budget checks.

## Open risks

The corrected frontend retention/renderer behavior and new test assertions have
not been executed. The upstream scoping issue is now reviewer-verified; the
amended DERIVATIVE=1 gate still needs a WSL rerun. Verify scoped-wire selection
under both readers, declaration/consumer source retention, and the complete
PyRPL node budgets/runtime after preserving scoped declarations. An old pruned
IR cannot supply a missing branch; regenerate with the changed script.
Bus/config identification and functional names are structural heuristics, marked
inferred and overridable. They are not semantic classification proofs. Large
PyRPL runtime, fallback behavior and visual readability require reviewer checks;
inline child expansion remains unavailable and is disclosed for display_depth
settings other than one. No deferred v2 timing/condition claims are added.

## Reviewer verdict (Claude, 2026-11-20): ACCEPTED

- WSL suite with real PyRPL: 231 passed, 2 skipped.
- Real PID, DERIVATIVE=0: filter -> error trunk -> kp_reg / int_* branches -> pid_sum merge
  -> saturation; integrator recurrence marked; no D logic.
- Real PID, DERIVATIVE=1 (amended ruling): upstream red_pitaya_pid_block.v redeclares
  kd_reg/kd_reg_r/kd_reg_s inside the generate block (lines 275-277), so the module-level
  kd_reg_s read by pid_sum (line 325) is undriven. rtlviz shows the D branch as a separate
  cone with no path to an output, no D->sum edge, and discloses the undefined pid_sum operand
  and the shadowed declaration on both slang and verilog frontends. Upstream RTL not patched.
- Full PyRPL config: 187 diagrams, max 30 nodes. PID regeneration byte-identical.
- Evidence: docs/verification/phase5b/.
