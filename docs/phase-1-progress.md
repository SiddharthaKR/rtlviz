# Phase 1 progress — PLAN.md

## Current status

Phase 1 was accepted and committed as `782c21f`. P1-KI-01 was resolved and committed
as `31f2ff8`, with 22 tests passing in the post-fix run. Phase 2 is authorized but
incomplete. [Current progress](progress-report.md) is the status source of truth;
the earlier acceptance snapshot below is retained as history.

## Historical acceptance snapshot

Phase 1 acceptance is complete under Decision 22 / PLAN.md §9.10 and the user's
explicit non-blocking treatment of additional slang/auto-primary checks.
Stopped for user review before Phase 2. No inventory pages or timing analysis
are claimed by this phase. The full regression suite is NOT entirely green.

Primary checkout: `/home/siddhartha/rtlviz`, branch `phase-1`. Documentation from
the Windows mirror was synchronized into this checkout before verification.
All commands in this verification run were offline and wrote only inside the
repository. Frontend scratch directories now live inside their cache directory;
pytest temporary directories live under `.rtlviz/`. No package/tool installation,
`~/tools` write, or `.bashrc` modification occurred in this run.

## Verification evidence

Use the already-installed alongside suite; sourcing its environment only reads it:

```bash
cd ~/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python scripts/verify_phase1.py
```

The runner records actual subprocess return codes in
`docs/verification/phase1-final/report.json` and full stdout/stderr alongside it.

- Acceptance tests: **19 passed, 2 explicitly deselected** (the known issue below).
- Broad regression run: **19 passed, 2 failed**. Tests are neither deleted nor
  marked xfail; the broad run retains both failures.
- Fourteen v1 tiny source fixtures elaborate and hit the cache on repetition.
  This verifies frontend elaboration, not their later-phase timing goldens.
- PID: six hierarchy modules, arithmetic/register/pmux cells retained, cache hit.
- Full unmodified PyRPL: 467 modules including loaded primitive declarations and
  specialized blackbox signatures; verilog primary. Four PWM instance cells share
  one separate slang analysis at `CCW=24`, `FULL=255`.
- PWM remains a blackbox in the parent, marked `via: split`, `kind: unknown`,
  reason `split elaboration: red_pitaya_pwm analyzed separately`. It has a separate
  source-grounded child netlist, not a composed parent timing claim.
- Parent and child provenance lists the frontends and the design-in-parts warning.
- All PyRPL RTL file hashes match before/after; upstream `git status --porcelain`
  is empty. Pinned upstream commit: `7b0ac7a037a0d71f994fef42749176c8c596e186`.

## Known issue P1-KI-01: slang/auto primary with parameterized split children

Exact test names:

- `backend/tests/test_split.py::test_split_preserves_source_parameters_blackboxes_and_provenance[slang]`
- `backend/tests/test_split.py::test_split_preserves_source_parameters_blackboxes_and_provenance[auto]`

Actual reproduction command used (after the environment commands above):

```bash
.venv/bin/python -m pytest backend/tests/test_split.py -vv --tb=long --basetemp=.rtlviz/phase1-split-tests
```

Result: **2 failed, 4 passed**. Full, untruncated tracebacks are in
`docs/verification/phase1-final/split-tests.txt`. The complete exception text is:

```text
rtlviz.frontend.FrontendError: split_top.child_default.d: split interface width disagrees with separate elaboration
```

Raised at `/home/siddhartha/rtlviz/backend/rtlviz/split.py:173`, called by
`/home/siddhartha/rtlviz/backend/tests/test_split.py:18`. The instance is at
`/home/siddhartha/rtlviz/examples/tiny/split_top.v:4`; its declared default is
`W=8` at `/home/siddhartha/rtlviz/examples/tiny/split_child.sv:2`.
This is rtlviz's consistency-check error, not a new RTL parser diagnostic.

**Acceptance classification:** these two primary-reader variants are not in the
§9.10 Phase 1 acceptance list, which uses **verilog primary + slang child** for
the split pair and PyRPL. The verilog variant passes, as do dependent-default,
source-preservation, blackbox-signature and body-invalidation checks. Per the
user's instruction, P1-KI-01 is recorded rather than blocking Phase 1. It remains
an implementation defect in the broader configured split feature; this record
does not redefine supported frontend policy or claim the variants work.

Diagnostic evidence is recorded in
`docs/verification/phase1-final/width-diagnostic.md`: the primary slang hierarchy
pass resizes the default instance connections from 8 to 12 bits despite W=8;
the separate child remains 8 bits. Auto selected slang and did not fall back
after this later consistency-check failure. The guard rejects the inconsistent
result. No speculative fix is applied
as part of this acceptance/release-consistency pass.

## Implemented and verified

- Hierarchy-preserving frontend API and JSON-only CLI output contract.
- Validated YAML frontend selection, explicit whole-design fallback and located
  fallback reason, semantic dependency hashes, cached provenance, and preservation
  of previous successful results on failure.
- Generated signature-only primitive interfaces, parameter/port preservation,
  split signatures per parameter set, unconnected outputs and dependent defaults.
- Vendor libraries use `read_verilog -sv -lib -nowb` so whitebox simulation
  processes cannot survive into the explicitly blackboxed library inventory.
- For slang, parsed interface-only libraries are supplied through `-v` and
  `--blackboxed-module`; source bodies are not rewritten or fed to another reader.
- Tests cover includes outside source roots, paths with spaces, parameter changes,
  fallback policies, both-reader failure, CLI overrides, and config errors.

## Toolchain and decisions

- Ubuntu WSL + VS Code WSL is the primary development environment. Python 3.10
  venv and backend dependencies are installed; no download is needed to reproduce.
- Latest suite tested: official 2026-11-06, installed alongside 2026-11-05 at
  `~/tools/oss-cad-suite-20261106`; Yosys `0.70+344 (2f2307ad6)`.
  Archive SHA-256: `2e405693c0a0a34a71959d3f167646e51442df829ca44762a01af0eda9f14cfc`.
- Both whole-design readers failed on that release: slang on a PLL real parameter;
  stock Verilog on PWM line 33 (`TOK_INT`). Exact logs:
  `docs/verification/latest-suite/`. This justified the approved split.
- Earlier mixed-assignment probes found no safe slang downgrade in the tested
  release: `docs/verification/mixed-assign-probe/`. Decision 21 handles fallback;
  Decision 22 explicitly permits separate frontend processes, never mixing them
  within a single elaboration.
- Ruling: `--keep-hierarchy` and `--allow-use-before-declare` preserve hierarchy
  while accommodating legacy Verilog. No flatten/synth/techmap or memory_dff.
- Ruling: use the upstream synthesis Tcl source list, not every RTL file; the
  upstream directory also contains unfinished compressor source outside that build.
- Missing generated Vivado `system_wrapper`: PS is an explicit original-interface
  blackbox. PLL RTL is included in the verilog primary, not silently blackboxed.
- Ruling: dedicated compilation units and ANSI integral signatures are the current
  split-interface subset. Unsupported forms fail explicitly; no cached source
  rewriting or behavioral substitute is permitted.
- Ruling: the new repo already has a `phase-1` branch; no separate worktree needed.

## Historical review boundary (superseded by the follow-up below)

No Phase 2 work has started. Rendering inventory/child pages, timing kinds and
path diagrams are later-phase work; Phase 1 supplies their netlists/provenance.
Permanent source provenance for temporary generated primitive interfaces remains
a Phase 2 concern. P1-KI-01 remains open for the broader primary-reader variants.

PLAN.md's release-consistency pass is recorded separately in
`docs/release-consistency-review.md`. The phase-end commit requested by §11 is
not made: Git author identity is not configured, and no identity was invented.
Changes are left reviewable in the repository.


## P1-KI-01 follow-up (2026-11-07)

Phase 1 was accepted and committed as `782c21f` with the requested message.
The subsequent root-cause timebox took under 10 minutes (limit 30 minutes).
Before the fix, the generated signature was `parameter [31:0] W=8` with
`d[W-1:0]` (8 bits at the default); the primary instance cell still carried W=8
but its d/q connections were resized to 12 bits. Its shared blackbox module
signature was 12 bits, matching the W=12 sibling. The separately elaborated
child used W=8 and had 8-bit d/q ports. Thus the default and override transfer
were correct; the damaging step was post-slang `hierarchy` width normalization
against a shared parameterized blackbox declaration, not typed-default evaluation
or a missing child override. Evidence: docs/verification/ki01/before.json.

The minimal fix adds `hierarchy -keep_portwidths` only for the primary slang
process of configured split elaboration. That preserves slang's already resolved
instance connection widths; the existing independent child-width check is
unchanged, and signatures are still specialized only after it passes. The setting
is included in the frontend cache recipe. The two failing cases now pass, and a
new injected-disagreement test proves the guard still raises. Full suite:
22 passed (docs/verification/ki01/green.txt). P1-KI-01 is resolved; earlier failure
logs and acceptance reports above remain historical evidence.

User authorized Phase 2 after this bounded investigation. Stop again for review
of generated PID and two_stage inventory pages before Phase 3.
