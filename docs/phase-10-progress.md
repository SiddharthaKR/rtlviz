# Phase 10: Warnings [v2]

## Reviewer round 2 corrections (awaiting WSL rerun)

Reviewer-supplied preceding-tree result: **408 passed, 7 failed** in the full
backend suite. The fresh isolated traceback records **31 passed, 7 failed**,
all in the assignment-location/alias/include/PID assertions. Local inspection
of the retained PyRPL JSON confirms **106 entries: 91 warnings, 15 information**,
including two CDC entries and one clock-data note. These are preceding-tree
results, not evidence that the corrections below pass. No tests ran locally.

The mirror has the fresh traceback and JSON files. `pid-slang-lines.txt` and
`pyrpl-summary.txt` were not present in this snapshot; the offending locations
were inspected directly in `pid-{slang,verilog}.json`. The older retained
`.rtlviz/review/pid-slang-yosys.json` supplies the explicit optimized P-path
netlist shape described below. It was read, not regenerated or modified.
The recorded Python package version is `pyslang==11.0.0` in
`docs/verification/python-packages.txt`.

1. **Source traversal and loud failures.** The old visitor selected syntax nodes
   by stringifying their enum kinds, and silently swallowed parser exceptions.
   This made a failed syntax traversal indistinguishable from a genuinely
   unavailable/ambiguous assignment. It now compares actual `SyntaxKind` enum
   values, reads assignment `left`/`right` and declarator `name`/`initializer`
   fields, and identifies declarations with enum comparisons too. Assignment
   patterns are excluded from the binary-assignment kinds. Parser/API exceptions
   are raised with their file and installed pyslang version, rather than hidden
   behind an IR approximation. Missing files and genuine ambiguous matches still
   remain explicitly approximate.

   A direct protocol test now checks continuous assignment line 6, procedural
   assignment line 10, initializer line 3, and the signed `sum` declaration.
   Include extraction must produce actual assignment records before the existing
   exact path/line/hash assertions run. No location assertion was relaxed.
   The signed-declaration recovery also supplies the missing slang evidence for
   the existing polarity-aware overflow guard checks. Guard lines remain
   witnesses; the warning location comes from the unique data assignment.

2. **Missing P slice after opt_dff.** The retained netlist contains the original
   `kp_mult` arithmetic/zero mux and the slice entering the old process mux, but
   the actual SDFF D pin bypasses both and takes the product bits directly.
   Its synchronous reset combines the original reset and pause condition.
   The numeric-use filter therefore discarded the retained slice as unused.

   Added a narrowly proved folded-capture witness: the source mux data slice
   must exactly match SDFF D; its constant alternative, the retained process
   mux's reset alternative and SDFF reset value must agree; inactive SRST must
   imply both muxes select their data branches. Implication uses only supported
   Boolean literal rules, with exact bit correspondence for vector NOT. The
   resulting annotation records the IR witness and uses the unique original
   destination assignment. It does not add a graph edge or alter v1 timing.
   A self-contained IR regression checks the positive case and rejects missing
   control implications and unrelated bits of a vector NOT.

3. **Significant arithmetic widths.** Added `fixedpt_ranges.py`. Explicit
   repeated-bit extension is correlated, and fitting combinational arithmetic
   ranges can refine padded intermediate outputs. An implicit MSB-drop warning
   now requires that significant result width exceed actual output width,
   rather than blindly adding a carry bit to padded operands.

   In the retained PID netlist the first line-325 addition has 27/16 significant
   operand bits and a 30-bit output, sufficient for their sum. The next addition
   consumes that padded output and an X-valued derivative operand. X/Z is not
   silently interpreted as zero or as a proved significant-width loss: it gets
   informational `arithmetic_unknown` with numeric precision unavailable.
   New range tests cover padded addition chains and unknown operands; both real
   PID tests additionally prohibit an MSB-drop claim at line 325. The existing
   positive multiplication-loss assertion remains intact.

4. **Preserved gates and scope.** All seven failing acceptance assertions remain,
   including exact PID **223 / x2^-12**, **261 / x2^-32**, and informational MSB
   drops at **256 / 321**, on both frontends. The negative-rounding IR test now
   marks both operands signed, making its intended negative constant consistent
   with Yosys arithmetic semantics; its assertions are unchanged. Rounding and
   width analysis use the same effective signedness rule. No RTL/testbench,
   frontend pass, loader, v1 golden, CDC/loop, P8, config or extension file was
   changed in this correction round. The new P12 lint loop is not invoked by
   these Python/document edits. No commit or dependency installation was made.

Correction files: `fixedpt_source.py`, `fixedpt.py`, new `fixedpt_ranges.py`,
`backend/tests/test_phase10.py`, `docs/phase-10-plan.md` and this report.

**Verification is pending.** No Python, pytest, Yosys, node, npm or WSL command
was executed in this mirror. No post-correction PID location, count or passing
test result is claimed. After the repository-local temp/cache setup in the
reviewer commands below, run:

```sh
.venv/bin/python -m pytest backend/tests/test_phase10.py -vv --showlocals --basetemp .rtlviz/review/p10/round2-phase10
.venv/bin/python -m pytest backend/tests --basetemp .rtlviz/review/p10/round2-all
```

Then rerun both PID CLI commands and the full-PyRPL CLI command below. Inspect
the four assignment locations, folded capture provenance, absence of a line-325
MSB-drop claim, and preservation of both DAC CDC entries. The source protocol
tests must fail with direct parser/version details if this environment exposes
an unsupported syntax API; a fallback line is not acceptance.

Open risks: pyslang API behavior, the current frontend's optimized capture shape,
real PID guard/location results and range-analysis runtime cost still need the
WSL rerun. Range bounds are conservative; unsupported/indeterminate numeric
values do not establish a definite significant-width loss. P10 remains unaccepted.
Local static checks: `git diff --check` exited 0; all 29 P10 files passed the LF,
final-newline and trailing-whitespace inspection. Protected files have no diff.
These observations do not establish that the seven failures are resolved at runtime.

## Reviewer round 1 corrections (awaiting WSL rerun)

Reviewer-supplied results for the preceding tree: **392 passed, 2 failed** in the
full backend suite; both failures were the rounding fixture, one per frontend.
Extension `npm test`: **21 passing**. P10 was not accepted. These counts are
historical reviewer results, not post-correction results or a local execution.
The retained standalone `pytest-phase10.txt` records a separate missing temporary
directory failure; it is not evidence of the supplied full-suite result.

The following current behavior supersedes the initial implementation description
below, especially its IR-only location policy and single truncation category.

1. **Assignment locations.** Added `fixedpt_source.py`, using pyslang syntax trees
   with the frontend's include paths/defines. Numeric connectivity, offsets and
   widths still come from IR. A location becomes exact only when one continuous
   assignment, variable initializer or procedural assignment to a reachable
   destination selects/shifts the named source. Split register names resolve to
   their declared destination. Multiple assignments, scoped names without proved
   scope correspondence, duplicate declaration names, unavailable files and
   unsupported spellings retain the IR line with
   `location: approximate (<origin>)`. Diagnostics display that qualification.
   No nearest-line selection is used. Source hashes identify the actual source
   file; cached syntax validates included-file hashes before reuse.

   Both real-PID tests now require exact assignments at **223 / x2^-12** and
   **261 / x2^-32**, plus MSB-drop annotations at **256** and **321**. They still
   skip when the real checkout is absent. Those are independent reviewer-pinned
   expectations; they have not been observed passing in this mirror.

2. **Classification and rounding.** Replaced indiscriminate slice reporting with
   bit-position arithmetic lineage through registers, mux data, explicit
   extensions and supported transfer cells. A complete source word must have
   arithmetic provenance; a mixed bus field does not acquire numeric intent
   merely by sharing some arithmetic bits. One-bit selects and selections used
   only as conditions/logic are excluded. Complete aliases embedded in readback
   assembly are routed fields; one canonical alias owns an actual folded slice.

   Arithmetic LSB loss always has `fixed_point` information with `x2^-k`; missing
   rounding additionally produces a `truncation` warning. Arithmetic MSB loss is
   `msb_drop`, with no rounding assertion. Guarded MSB loss becomes information
   only for recognized, polarity-correct zero/sign-extension predicates or the
   complementary positive/negative overflow checks along the actual mux path.
   Arbitrary parity tests, the wrong mux branch and unknown signed interpretation
   cannot establish a signed saturation guard. Explicit unique source signed
   declarations supplement missing slang net signedness for this check.

   `rounding-ir.txt` establishes that both frontends folded the rounding shift
   into a 13-bit slice plus repeated sign bits. The detector now handles that
   shape and checks the feeding positive half-LSB addition through supported
   data transfers. Known-zero discarded bits have their own evidence label;
   they are never described as an addition that did not occur. Signed negative
   constants and multiple drivers do not prove a positive rounding bias.

3. **Noise and aggregation.** Primitive/vendor/blackbox bodies and primitive
   inputs are excluded from numeric extraction. Ordinary child port-width
   mismatches remain covered. Fixed-point extraction runs once per module key.
   Definition-level findings aggregate by module definition, source location and
   kind, with `instance_paths`, `module_variants` and a lossless `findings` list.
   Conflicting detail fields are omitted from the aggregate shortcuts instead
   of advertising one parameter variant as the fact for every instance.

   JSON now includes `totals.by_kind`, `totals.by_severity`, `totals.total` and
   `totals.warning_error`. CDC crossings and combinational cycles remain separate
   contextual entries, so the two top-level DAC crossings are not merged.
   The original `pyrpl.json` has 1576 entries; local PowerShell grouping of that
   historical file gives 443 module-key/location/kind groups. The real-PyRPL
   regression requires fewer than **300 warning/error entries** after semantic
   filtering and definition aggregation. This is a deliberately loose regression
   threshold allowing hundreds of actual sites while catching a return to the
   reviewed field/control/instance noise. Production code has no count cap,
   suppression list or PyRPL-specific exception. The current count is unmeasured.
   The same test requires both `sum1 -> dac_dat_a` and `sum2 -> dac_dat_b` crossings
   at top line 375 and checks the totals against the actual returned entries.

4. **Regressions and scope.** Added self-contained datapath/readback, ambiguous
   assignment, parallel-alias, guard-polarity and unsigned-guard fixtures. Added
   folded-rounding IR, source-include invalidation, aggregation, primitive-skip,
   exact-PID and full-PyRPL volume tests. Existing CDC/clock-group, loop and
   extension tests remain. A new extension test checks approximate-line text.
   No v1 golden, frontend pass, P8 file, config behavior or shared timing/cache
   algorithm changed in this correction round.

Correction files: `fixedpt.py`, new `fixedpt_source.py`, new `warning_report.py`,
small report/cache wiring in `cdc.py` and `warnings_cli.py`, `test_phase10.py`,
`fixtures/phase10/truncation.sv` and new `datapath.sv`, `ambiguous.sv`,
`guard_polarity.sv`, `unsigned_guard.sv`, `aliased_cut.sv`; thin metadata handling
in `extension/src/{backend,warnings}.ts`, `extension/test/warnings.test.ts`, and
this report/phase plan. No regmap/P8 file was edited; no commit was made.

**Verification remains pending.** No Python, pytest, Yosys, node, npm or WSL
command was executed here. Static review prompted additional alias, include-cache,
guard-polarity and signedness regressions. Use the exact reviewer commands below
again, with the existing local temp/cache setup. The phase10 test file now also
runs the real full-PyRPL command when its sources exist. Review new
`pid-{slang,verilog}.json` at the four pinned lines and measure the new
`pyrpl.json` totals; do not reuse the old JSON files as post-fix evidence.
Local static checks: `git diff --check` exited 0; all 28 touched files were LF-only
with final newlines and no trailing spaces/tabs; extension JSON parsed; protected
files had no diff. These checks do not establish runtime correctness.

Open risks: both pyslang source-tree shapes and frontend netlist shapes still
need a WSL rerun; complex scope/typedef/guard constructs can remain approximate
or conservatively warn. Rounding recognition proves only the supported feeding
bias/zero-discarded-bit pattern. The 300-entry threshold and revised runtime cost
must be checked against the real full design. Acceptance is still withheld.

## Initial implementation record (superseded where stated above)

Implementation is present in the Windows mirror, uncommitted, and awaiting the
delegated WSL reviewer. No Python, pytest, Yosys, node, npm, or WSL command was
run here. There are no observed runtime pass counts or acceptance results for
this change. No dependencies were installed and no upstream RTL was changed.

## Acceptance criteria and implementation

1. **Fixed-point annotations and located truncations.** `fixedpt.py` consumes
   normalized IR only. Constant `$shr`/`$sshr`, `$slice`, contiguous named-net
   aliases and consumed slices carry `x2^-k`, output width and source provenance.
   Dynamic right shifts carry symbolic `x2^-k`. It flags loss without an
   evidenced positive half-LSB addition, implicit arithmetic result narrowing,
   signed-to-unsigned uses, evidenced zero-extension of signed vectors, and
   cell/instance port-width discrepancies. Signed negative constants do not
   count as positive rounding constants. Repeated sign-extension bits do not
   become independent slices. The independent frontend width-disagreement
   guard remains unchanged and can reject an invalid design before P10 runs.

   Locations come only from the IR attribute on the consuming cell, named
   alias declaration or output port. `location_origin` states which. Missing
   attributes produce null file/line; P10 never guesses assignment lines.
   The retained `.rtlviz/review/p10/pid_netlist.json` and PID source were inspected:
   slices survive as aliases and pre-extended cell inputs, including `int_shr`.
   Their existence motivated the alias analysis; these are prior WSL artifacts,
   not a new execution result.

2. **Clock tags and CDC.** `cdc.py` reuses P5a `ModuleGraph` and `ClockResolver`.
   Tags retain original clock net/edge and resolved source/edge/group. Declared
   instance ports connect hierarchy graphs with exact bit correspondence;
   input clocks bind upward and implemented exported clocks resolve through
   child output ports. Internal generators remain scoped to their instance.
   Blackboxes, split boundaries, unsupported relations and memory write/read
   cuts retain their boundaries. Split children are independently analyzed and
   the response discloses design-in-parts provenance.

   Every discovered source/destination register crossing has one entry despite
   reconvergent paths. Opposite edges count as separate domains. An exclusive,
   direct pair of consecutive destination flops gets an informational structural
   synchronizer annotation. Enabled stages, unknown edges, intervening logic,
   disjoint bus bits or an exposed first stage do not qualify. This annotation
   does not prove analog metastability safety or multi-bit coherency. Other
   crossings are warnings, including the existing `cdc_acc` single-flop case.

3. **Clock groups.** Only `warnings` opts into this v2 config key. Syntax errors
   locate the YAML key; net existence, active edges and conflicting memberships
   are validated against elaborated IR before groups apply. Members can name
   top-level nets or instance-qualified nets. Dependent warning messages and
   register tags carry `assumed (clock_groups: <name>)`. Assumed-equivalent
   crossings get informational `clock_group` entries. Assumptions are hashed
   separately from the frontend semantic revision, with canonical ordering.
   P10 recomputes reports from cached elaboration; it does not publish bound
   summaries into the v1 timing/query cache or introduce group-based v1 claims.

4. **Combinational loops.** Register arcs are removed, wire and hierarchy bit
   correspondence is retained, and the accepted P5a `classify_sccs` rule detects
   register-free SCCs. Operator hubs preserve P5a word-level dependency semantics
   without expanding every input/output bit pair. Each loop has error severity;
   CLI output includes the report and exits nonzero with a located error when
   a source attribute exists. Disjoint bus feedback has a regression.

5. **CLI.** `rtlviz warnings <files> --top T` supports existing frontend/include/
   define/stub options, `--param`/`--params K=V`, `--cache-dir`, `--config`, and
   optional `--out <JSON-file>`. It prints exactly one JSON object, including
   `warnings`, clock tags, revisions, assumption identity, config snapshot and
   frontend/split provenance. Diagnostic logs use stderr. Error exits are
   nonzero; ordinary warning and informational entries do not fail the command.
   No output path means no warning-report publication. An explicit output file
   is atomically replaced. Existing v1 page generation/rendering is untouched;
   the optional page section was not added.

6. **Extension diagnostics.** `rtlviz.checkWarnings` invokes the Python command.
   The extension only converts valid one-based source lines into VS Code ranges
   and maps error/warning/info severities; unknown locations are omitted. Kind
   becomes the diagnostic code and Python's assumption text is preserved.
   Existing scheduling/cancellation and save invalidation are reused. This
   command does not generate architecture pages or open a progress preview.

7. **Tests.** `backend/tests/test_phase10.py` contains tool-independent IR cases
   plus real frontend fixture tests for both verilog and slang. Fixtures cover
   unsynchronized CDC, two destination flops, truncation, rounding, a loop,
   disjoint bus connectivity/feedback, and an exported generated clock. Tests
   also cover opposite edges, grouped destination stages, unknown edges, width
   and sign gaps, missing source attributes, config locations, deterministic
   report/assumption identity, `cdc_acc`, and CLI JSON/nonzero loop errors.
   Real-PyRPL tests skip when `examples/pyrpl_src` is absent. With sources present,
   both frontends must annotate `kp_mult` at offset 12, `int_reg` at offset 32,
   `int_sum` narrowing and `pid_sum` saturation slices, and every fixed-point
   location must belong to the accepted IR's source inventory. Extension Mocha
   tests exercise argv, JSON parsing, severity, assumption text and source ranges.

## Files touched

- Added `backend/rtlviz/fixedpt.py`, `cdc.py`, `warnings_cli.py`.
- Minimal additive wiring in `backend/rtlviz/__main__.py` and `config.py`.
- Added `backend/tests/test_phase10.py` and
  `backend/tests/fixtures/phase10/{unsynchronized,synchronizer,comb_loop,truncation,rounding,disjoint_bus,disjoint_feedback,exported_clock}.sv`.
- Added `extension/src/warnings.ts`, `extension/test/warnings.test.ts`; updated
  `extension/src/backend.ts`, `extension/src/extension.ts`, `extension/package.json`.
- Added `docs/phase-10-plan.md` and this report.

No regmap files, P8 fixtures/tests/reports, v1/v2 goldens, `PLAN.md`, `AGENTS.md`,
`README.md`, `docs/progress-report.md`, `generate.py`, or `render.py` were edited.

## Exact reviewer commands (not run here)

Run from the primary WSL repository after syncing this change. All temporary,
cache and report paths below stay inside the repository. Use existing installed
tools only.

```sh
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/review/p10 .rtlviz/npm-cache
export TMPDIR="$PWD/.rtlviz/tmp"
export XDG_CACHE_HOME="$PWD/.rtlviz/cache"
.venv/bin/python -m pytest backend/tests/test_phase10.py --basetemp .rtlviz/review/p10/pytest-p10
.venv/bin/python -m pytest backend/tests --basetemp .rtlviz/review/p10/pytest-all
(cd extension && npm_config_cache="$PWD/../.rtlviz/npm-cache" npm test)

.venv/bin/python -m rtlviz warnings backend/tests/fixtures/phase10/unsynchronized.sv --top unsynchronized --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/unsynchronized.json
.venv/bin/python -m rtlviz warnings backend/tests/fixtures/phase10/synchronizer.sv --top synchronizer --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/synchronizer.json
.venv/bin/python -m rtlviz warnings backend/tests/fixtures/phase10/comb_loop.sv --top comb_loop --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/loop.json
# The preceding command must exit nonzero and include an error-severity loop.

.venv/bin/python -m rtlviz warnings examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v --top red_pitaya_pid_block --frontend verilog --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/pid-verilog.json
.venv/bin/python -m rtlviz warnings examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v --top red_pitaya_pid_block --frontend slang --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/pid-slang.json
.venv/bin/python -m rtlviz warnings --config examples/pyrpl.yaml --cache-dir .rtlviz/review/p10/cache --out .rtlviz/review/p10/pyrpl.json
```

Hand-check the PID P/I annotations against IR source attributes and the actual
RTL. Check the extension command on an open fixture: a CDC at its destination
line, synchronizer information, and loop errors. Run the full suite to verify
unchanged v1 goldens. No new golden discovery rule was introduced.

## Verification and open risks

Only static code/diff review is available locally. A separate static review found
and prompted corrections for signed rounding constants, repeated extension bits,
disjoint hierarchy connectivity, synchronizer bit propagation, grouped/unknown
domains, exported clock identity and async extension selection. This is not the
delegated runtime acceptance review. The final whitespace/LF checks are recorded
here: `git diff --check` exited 0, and a PowerShell byte/text inspection of all
21 touched files found no CR characters, missing final LF, or trailing spaces/
tabs. `extension/package.json` parsed with PowerShell `ConvertFrom-Json` and
contained `rtlviz.checkWarnings`. No runtime result is inferred from these checks.

- Runtime correctness, TypeScript compilation, both frontend shapes, complete
  real-PID coverage, v1 regression compatibility and full-PyRPL cost remain
  unverified until the commands above run.
- Slice aliases may provide only a declaration location or a consumer's process
  range start. Exact erased assignment locations cannot be recovered from IR;
  the report exposes this limitation instead of reconstructing lines.
- Operator dependencies retain P5a's structural word-level semantics. Warnings
  are structural and do not prove numeric intent, saturation correctness,
  metastability resolution, clock frequency/phase relationships or memory CDC
  safety. Rounding recognition is the evidenced direct half-LSB addition only.
- Warnings are recomputed and have no resumable bound-result cache. Large-design
  performance and report volume need measurement in primary WSL.
- The warnings command accepts explicit files/config; it does not add P3's
  directory/top auto-selection flow. Supply complete source lists or config for
  designs with dependencies (including extension use).

P10 remains pending WSL verification and delegated acceptance. No commit made.

## Reviewer verdict (2026-11-21): ACCEPTED [v2]

Codex implemented P10 over three review rounds. The reviewer made the final
fixes, because Codex cannot run pyslang or pytest:

- `fixedpt_source.py`:
  - pyslang 11 names the declarator kind `Declarator` (not
    `VariableDeclarator`); both names are accepted.
  - pyslang 11 `getFileName()` returns a path relative to the process cwd,
    which the old join with the file's directory turned into a nonexistent
    path. Every assignment record was dropped and locations silently stayed
    approximate. The location now comes from `getFullPath(start.buffer)`.
- `test_real_pyrpl_pid`: a reviewer instruction from round 2 was wrong. The
  module-level `kd_reg_s` is `[39-DSR:0]` (30 bits) while `pid_sum` is
  MAXBW = 28, so line 325 is a real structural MSB drop of an undriven
  operand. read_verilog reports `msb_drop` and slang reports
  `arithmetic_unknown` (an X operand); either is accepted, but never a
  fixed-point claim.

WSL: `.venv/bin/python -m pytest backend/tests` gives 418 passed, 2 skipped.
`extension npm test` gives 22 passing.

Acceptance, real PID on both frontends:
- Truncations are cited at the assignment lines: 223 `kp_mult[38:12]`
  (×2^-12) and 261 `int_reg[47:32]` (×2^-32).
- The MSB drops at 256 and 321 are info, guarded by the saturation checks at
  251/253 and 316/318.
- Bus field selects and 1-bit condition selects are no longer flagged.

The injected unsynchronized crossing is flagged. The 2-flop synchronizer is
annotated, and the cdc_acc single-flop crossing is flagged.

Full PyRPL gives 102 distinct entries (down from 1,576). That includes the
two top.v:375 adc_clk → dac_clk_1x crossings. Those two clocks are CLKOUT0/1
of one PLL, both divide 8 / phase 0, so they are related. Declare them with
clock_groups to suppress the warning; the analysis does not infer that.
