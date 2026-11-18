# Phase 2 progress (2026-11-18)

## Reviewer round 4: reachable inventory pages (awaiting rerun)

Reviewer-supplied preceding-tree result: **56 passed, 0 skipped** in primary
WSL with PyRPL present. The reviewer confirmed PID's 13 ports and signedness,
9 RTL-default parameters, all 20 flop-cell inventories, correct source lines,
and byte-identical regeneration; two_stage was also correct. Full PyRPL
generation succeeded in 10.6 seconds, but exposed unused library declarations
and duplicate split-signature pages. These results predate this round's edits.

1. Added exact-instance reachability traversal, rooted at the selected top and
   each independent split-child result. **IR policy: keep all declarations and
   mark unreachable ones `reachable: false`.** This retains raw module identity
   and signature evidence without presenting unused vendor declarations as
   design instances. Renderer page/index/CLI mappings cover reachable inventory
   modules only. Actual instantiated blackboxes keep their interface pages and
   hierarchy reasons. Supplemental dependency preprocessing skips unreachable
   declarations; the frontend's original semantic dependency manifest remains.
2. Specialized split signatures stay reachable blackboxes in IR, preserving
   the parent's unknown cut, parameters and connections. They receive no page.
   Parent hierarchy rows link directly to the independent slang child page for
   that parameterization, retaining blackbox status and split provenance. The
   uninstantiated generic stub remains explicitly unreachable and unpaged.

When rerendering an existing output directory, only obsolete generated module
filenames identified by the previous `design_ir.json` are moved out of the
active directory into `.retired/`. Their exact bytes, manual notes and outside
prose survive. Arbitrary Markdown is not swept. A module that becomes reachable
again recovers those notes. The archive is not linked by the inventory/index.
This also retires the previously generated unused vendor/signature pages when
the reviewer reruns PyRPL generation into the same directory.

Added regressions using a real `-lib` fixture with used and unused blackboxes,
the existing two-parameter-set split fixture (exactly parent + two child pages),
and retirement/restoration of manual notes. Extended existing split checks to
verify reachability and absence of signature pages. No connectivity is composed
across split cuts and no discovery/Phase 3 features were introduced.

No Python, pytest, Yosys or WSL command was run locally. Current tests, page
counts and refreshed review artifacts await reviewer verification. Static
whitespace/LF checks only; no commit. **Stopped at the Phase 2 review gate.**

## Reviewer round 3: mixed timescales and diagnostic filtering (awaiting rerun)

Reviewer-supplied WSL result for the preceding tree: **1 failed, 53 passed**.
The retained diagnostic establishes the PID failure's cause: PID has no time
scale, while another compilation unit declares one. This supersedes the earlier
unconfirmed use-before-declaration hypothesis. The read_slang invocation accepts
that same input set; the bare supplementary compilation did not.

Checked `docs/verification/slang-help.txt`: `--timescale <base>/<precision>` is
documented as the default for design elements without their own declaration.
The repository's frontend invokes read_slang through its driver, whereas the
supplement constructs `CompilationOptions` directly. Upstream yosys-slang driver
source is not included in this checkout; no claim is made about its exact
internal default or diagnostic policy. The supplement now explicitly supplies
`defaultTimeScale = TimeScale.fromString('1ns/1ps')`, using that documented
fallback behavior to match acceptance of mixed declared/missing timescales.

Explicit source timescales are preserved; no RTL is patched. This fallback is
safe for PID's dimensionless integer parameters and integral port signedness.
The supplement extracts no delays or timing claims. It is not a claim that all
time-dependent expressions are independent of timescale. The selected fallback
is recorded in the supplementary metadata for provenance. Its helper fingerprint
invalidates older cache records, including the previous unavailable PID result.

Failure summaries now select only Error/Fatal diagnostics by severity, preserve
their located messages, and cap the result at five diagnostics with an omitted
count. Width/sign-conversion warnings no longer enter the user-facing failure
summary. The explicit unavailable-inventory path remains.

Added two regressions: (1) a two-file signed, parameterized design where only
the leaf declares `timescale, and (2) mixed width-warning/undeclared-function
diagnostics verifying that the failure summary contains only located errors,
with the count cap and omission notice. Existing assertions remain intact.

No Python, pytest, Yosys or WSL command was run here; the new tests, full suite
and updated PID pages await the reviewer's rerun. Static whitespace/LF checks
only. No commit, no upstream RTL edits, and no Phase 3 work.

## Reviewer round 2: inventory corrections (awaiting rerun)

Reviewer-supplied primary WSL result for the preceding tree: **1 failed,
45 passed**. The remaining test incorrectly expected 16 PID ports; the reviewer
hand-counted 13 in the pinned RTL. The reviewer also generated PID/two_stage
pages, checked them against RTL, and verified byte-identical regeneration for
both designs. Those pre-correction pages and IR are now copied into this mirror
under `docs/verification/phase2/{pid,two_stage}` and were inspected here.
They have **not** been regenerated after the changes below.

1. Signedness: removed the missing-field-to-false conversion. Native recorded
   signedness is retained; supplemental pyslang metadata now records the signed
   type of each top port. Each separately elaborated split child gets its own
   metadata; signatures take its declaration facts. Other child ports without
   recorded evidence remain null and render `unknown`. `signed_source` records
   the evidence source. Missing sequential-cell clock/reset/enable polarities
   also remain unknown with warnings instead of defaulting to active high.
2. PID parameters: the copied IR's request contains all three original source
   files and the same defines. Code inspection identified an option mismatch:
   the Yosys invocation uses `--allow-use-before-declare`, while supplementary
   pyslang did not. Added `CompilationFlags.AllowUseBeforeDeclare` to align it.
   **The exact PID diagnostic was not retained by the previous code and the
   original PID sources are not in this mirror, so this is not a confirmed
   diagnosis or a verified PID fix.** Failures now preserve located pyslang
   diagnostics in the warning/metadata instead of just the generic message.
   Missing parameter inventories are labeled `unavailable` in IR and pages;
   `None.` is reserved for a confirmed empty inventory. The helper fingerprint
   changes the slang cache identity, avoiding reuse of the old failed supplement.
3. Port order: source file/line/column sorting in the loader and IR-only renderer;
   tied/missing positions retain stable input order. Added the exact two_stage
   declaration-order assertion and a source-less fallback rendering test.
4. Corrected the PID port assertion to 13 with the requested pinned-RTL review
   comment; added assertions that all four data/differential ports are signed
   and that the named PID parameters are present. No register-bit assertions
   were removed or weakened.
5. Internal control names: reset/enable/clock names beginning with `$` render as
   `derived logic (yosys <exact name>)`; the IR retains the original name.

Added regression coverage for legacy use-before-declaration, signed top/split
ports, explicit false versus unknown signedness, real located error diagnostics,
unavailable parameter rendering, source ordering, internal controls, and unknown
polarities. No local Python, pytest, Yosys or WSL command was run in this round.
Runtime and regenerated-page results remain pending the reviewer's rerun; only
static inspection and whitespace/LF checks are available here. No commit made.

The copied pages remain pre-correction review evidence. Regenerate them in WSL
after the suite passes, confirm PID parameter extraction (or inspect the newly
retained diagnostic), and review the four signed ports and port order again.
**The Phase 2 review gate remains in force. Phase 3 has not started.**

## Reviewer follow-up: missing slang parameters

The reviewer ran the previous working tree in WSL: **1 failed, 42 passed,
1 skipped** (PyRPL sources absent from the mirror). The sole failure was
`test_two_stage_inventory`: expected W=16, received an empty parameter inventory.
These are reviewer-supplied pre-fix results, not a local run or post-fix result.

Inspection of the supplied cached JSON confirmed that `two_stage` has no
`parameter_default_values`; its only attributes are `top` and `src`. Matching
frontend metadata has no parameter overrides, so it cannot supply W's default.
See `verification/phase2/parameter-inspection.txt`.

Added supplementary **top-parameter-only** pyslang evaluation at the frontend
boundary, with the input files, include directories, defines, library signatures
and parameter overrides supplied to the slang invocation. It records resolved
values and explicit provenance in the frontend sidecar. The loader consumes only
revision-matched records when the native netlist inventory is absent. The split
metadata carries primary provenance and each child loads its own sidecar.
No child default is guessed from a module name or imported into a parent cut.
Other modules still rely on their native netlist parameter inventory.

The helper fingerprint enters the slang cache recipe, so pre-fix cache entries
cannot perpetuate the empty inventory. No Yosys commands/passes, frontend
selection/fallback policy, renderer, upstream RTL, or original acceptance tests
were changed. Supplementary elaboration diagnostics produce an explicit
unavailable-parameter warning rather than invented values or a frontend switch.

Added regression tests for include-derived defaults, dependent defaults under
an override, excluded localparams, cache-hit retention, an unused parameter,
and rejection of mismatched-revision provenance. They and the original failing
test **require a reviewer rerun**; Python/WSL was not run here. No commit made.

## Initial implementation record

Implementation is present but **unverified and not accepted**. Work took place
only in the Windows working copy, per the user's environment override. No commit
or push was made. No Phase 3 work was started.
The mirror's only local branch is `master` at baseline `79b4c7c`; the primary
WSL branch `phase-1` is not present here. Branches were left unchanged for the
reviewer's sync to the primary repository.

## Changes

- `ir.py`: serializable inventory dataclasses and per-module provenance/status.
- `loader.py` and `regs.py`: exact module identities, source locations, ports,
  parameters, bit-preserving Q slices/concatenations, clock/reset/enable polarity,
  sequential-cell warnings, and independent split children. Parent cuts remain.
- `render.py`: IR-only Markdown pages, deterministic hashed filenames, encoded
  relative source links, byte-preserved manual notes/outside prose, generated
  inventory regions, navigation, stale and split frontend disclosures.
- `generate.py` and `gen`: synchronous generation, last-successful input
  manifests, per-module/ancestor invalidation, retained facts after failures,
  first-failure pages, standalone module selection, JSON stdout/nonzero failures.
  CLI publishers are serialized; individual output files use atomic replacement.
- Five additional boundary tests cover `$sdffce` polarity, missing source
  locations, generated Q aliases, shared-include failure invalidation, and reverted-file freshness.
  Existing tests are intact. These additional tests have not run either.

No dependencies were added. Phase 1 frontend, split strategy, prohibited-pass
rules, and independent width-disagreement guard were not changed.

## Verification

The WSL test invocation failed before Python started:
`Wsl/Service/E_ACCESSDENIED` (process exit 1). **No tests executed; no current
pass/fail counts are available.** In particular, the historical 22 Phase 1
passes are not evidence for this working tree. See
`verification/phase2/wsl-unavailable.txt` for the command and failure.

Static review and whitespace checking are possible here; runtime behavior,
full-suite compatibility, actual Yosys source attributes and page byte stability
remain unverified. The user expressly allowed implementation with this limitation.

## Review pages and remaining gate

PID and two_stage pages **have not been generated** because WSL cannot start.
Their intended locations are `docs/verification/phase2/pid/` and
`docs/verification/phase2/two_stage/`, each with `index.md`, module pages, and
`design_ir.json`. No replacement facts were fabricated from RTL or old logs.

After syncing/reviewing changes, run from the Windows checkout's WSL mount:

```sh
bash scripts/phase2_review.sh
```

The script uses the existing WSL venv and toolchain, repository-local caches and
pytest temp directories. PID inputs are read from the original WSL checkout
without modifying them. It saves test output and generation results under
`docs/verification/phase2/` and checks repeat-generation SHA-256s.
The PID loader test in the existing suite skips if the Windows mirror lacks the
gitignored PyRPL sources; the script explicitly generates PID from WSL sources.

Remaining acceptance: execute the suite, fix any runtime failures, generate both
designs, and hand-check all PID ports/registers and original-source links. Other
generated primitive-interface locations that cannot be traced to original RTL
are explicitly unavailable with warnings; split signatures use original child
locations. Publication is atomic per file, not a filesystem-wide transaction.

**Stopped at the Phase 2 review gate. Do not begin Phase 3.** Phase 2 remains
incomplete until verification, review artifacts, and human review are finished.

## Reviewer verdict (2026-11-18): Phase 2 ACCEPTED

Review was delegated by the user to Claude (Codex implemented; Claude verified in
primary WSL `/home/siddhartha/rtlviz`, which has the gitignored PyRPL sources).
The "stopped at the review gate" notes above are superseded.

- Full suite in primary WSL: **59 passed, 0 skipped** (`.venv/bin/python -m pytest backend/tests`).
- `scripts/phase2_review.sh`: PID and two_stage pages regenerated byte-identically
  (`pid-stability.txt`, `two_stage-stability.txt`).
- PID page hand-checked against pinned RTL: 13 ports in declaration order with correct
  directions/widths and signedness (dat_i, dat_o, diff_dat_i, diff_dat_o signed);
  9 parameters with values matching lines 66-78; 20 register rows matching the 20 flop
  cells; port/parameter source links open the correct lines.
- two_stage: W=16, ports in declaration order, a[16:0] and b[32:0] sync-reset registers.
- Full PyRPL `gen --config examples/pyrpl.yaml`: ok in ~10.6 s; 46 pages (reachable
  modules only); each pwm[i] instance links to the single slang child page with the
  design-in-parts warning.
- Review rounds fixed: missing top parameters (pyslang provenance), false `signed:false`
  claims, pyslang timescale mismatch, port order, wrong 16-port test expectation (RTL has
  13), unreachable library pages, duplicate split-stub pages.

Follow-ups (non-blocking): ports under the stock verilog frontend report signedness
`unknown` when the netlist omits the flag; Yosys write_json emits `signed` only for signed
wires, so for read_verilog an absent flag could be reported as unsigned — confirm and
apply in Phase 3. Markdown escapes `_` as `&#95;`, which renders correctly but makes page
source hard to read.
