# Phase 3 implementation (2026-11-19)

Implementation is present in the Windows checkout, uncommitted and **not runtime
verified or accepted**. No Python, pytest, Yosys, or WSL command was run. Claude
must sync to primary WSL and run the acceptance gate. Phase 2's reviewer verdict
remains the accepted baseline; its 59 passes are not results for this tree.

## Reviewer round 2 follow-up (awaiting rerun)

Reviewer-supplied preceding-tree result: **85 passed, 1 skipped (PyRPL)**.
The reviewer also confirmed no-config single-file generation, cross-folder
resolution and directory generation succeed. These results predate this round.

Per the reviewer's scope ruling, scope now follows the selected module's
parentage in the workspace syntax index: no instantiation anywhere means `full`;
an instantiated module selected apart from its parent means `standalone`.
The decision occurs after top selection and before parameter normalization,
semantic request construction, caching and publication. Thus JSON, saved IR,
page front matter and standalone/default disclosures stay consistent. This
reviewer instruction supersedes the earlier zero-config standalone labeling.

Updated the no-config/cross-folder/example assertions to require full scope in
JSON, IR and pages. Added parameterized `--module`/`--top` regressions selecting
an actual root (full) and a child (standalone, module defaults rather than its
parent's parameter override). The existing working_top override fixture now has
a workspace parent, checking standalone scope and explicit overrides together.

Removed the incidental generated-plan inventory reference and plugin planning
output. No project specification depended on that plan. No commit or local
Python/Yosys/WSL run; static whitespace/LF checks only. Current edits need WSL
verification with `.venv/bin/python -m pytest backend/tests`.

## Reviewer round 1 follow-up (awaiting rerun)

Reviewer-supplied preceding-tree result: **81 passed, 1 failed, 1 skipped**.
The sole failure was the explicit slang missing-module fixture: installed
sv-elab rejects `--ignore-unknown-modules`, despite that option appearing in
the retained help. The verilog variant passed. These are reviewer results
for the preceding tree, not post-fix verification or a local test run.

Removed both unknown-module flags. Slang missing modules now get generated,
signature-only SV libraries, passed with `-v` and `--blackboxed-module`, matching
the existing explicit-library mechanism. They declare scalar **input** wire
placeholders so constants and arbitrary expressions remain syntactically valid;
`inout`/`output` placeholders would impose unjustified lvalue restrictions. A
provenance attribute identifies generated signatures. `keep` protects these
interface-only instances from cleanup; slang now retains `hierarchy -check`.
The split elaboration strategy and independent width-disagreement guard are
unchanged. The frontend helper fingerprint invalidates earlier missing-module
netlist cache entries; the existing inventory environment fingerprint also
invalidates prior rendered IR.

**Width implications:** scalar input placeholders can introduce implicit
truncation/conversion. They cannot establish the missing module's real wiring.
The normalization step removes placeholder port/net declarations, signedness,
cell port directions, and boundary connection vectors before IR loading. Only
the real instance identity and explicit unknown blackbox cut remain. Converted
vectors are retained separately as diagnostic-only `placeholder_connections` in
the frontend metadata sidecar, never imported as IR facts. Warnings and each
affected instance's reason disclose `placeholder boundary connections withheld`.
Pages still list syntax-only port names with width, direction and signedness
`unknown`. The verilog path still preserves its native exact connection vectors.
This conservatively withholds slang boundary wiring rather than attempting to
recover bits discarded by a placeholder conversion. The Phase 2 schema is stable.

The original regression's 8-bit assertion remains on verilog. Its slang assertion
now requires **no placeholder-derived boundary connections**, an explicit reason,
and unknown interface rows. Added integration coverage for two instances of the
same missing module with 8-bit/3-bit arguments, a concatenation and a constant,
plus a normalization regression checking unrelated top/gate wiring is unchanged.
A pyslang diagnostic test checks scalar port truncation is a warning, not an
error. Integration success under explicit slang additionally checks the installed
sv-elab driver does not promote this fixture's conversions into fatal errors.
**These new diagnostic/severity checks have not been run here.** Actual warning
text remains in the Yosys log for the reviewer's inspection; warnings are not
suppressed and failure remains explicit if the installed driver rejects a case.

Files changed for this round: `frontend.py`, `loader.py`, `yosys/script.ys.j2`,
`test_index.py`, this report and `progress-report.md`. No subprocess PYTHONPATH
helper change, dependency addition, upstream RTL patch or commit.

WSL rerun, with the reviewer's absolute PYTHONPATH retained:

```sh
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests/test_index.py -k 'missing or placeholder' --basetemp=.rtlviz/pytest-p3-round1
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-p3-round1-all
```

## Acceptance items

- `backend/rtlviz/index.py`: pyslang syntax-only module/instance scan. Atomic
  `.rtlviz/index.json` contains per-compilation-unit content hashes and include
  dependencies. Unchanged files reuse their syntax records; edits/removals,
  preprocessor settings, parser/index implementation changes, and newly shadowing
  headers invalidate the appropriate cached scan. Generated/cache/venv/git trees
  and directory symlinks are excluded. No semantic compilation occurs here.
- Top selection: uninstantiated, non-testbench candidates; delayed `initial`
  blocks in portless modules identify testbenches. Their instances do not hide
  the actual design top. Candidate order follows input files and source order.
  `--cursor file:line` prefers a containing candidate; otherwise first candidate.
  JSON and persisted publication metadata record the choice, reason, candidates,
  and source location. Explicit selection remains supported.
- Resolution: recursively add complete source units from the index, across
  folders. Prefer supplied definitions, reject ambiguous external definitions.
  Explicit stubs and actual installed Xilinx library declarations take priority
  over missing-module handling. Original RTL is never rewritten.
- Missing modules: persist content-addressed JSON interface stubs under
  `.rtlviz/stubs/`, listing named ports with literal `unknown` widths/directions.
  JSON responses report stub paths, unresolved descriptors, and warnings.
  Positional/wildcard connections without a declaration fail explicitly rather
  than guess names. The frontend preserves real instance identities and
  materializes empty JSON blackbox declarations only for observed unknown types.
  Verilog connections survive; slang placeholder boundary wiring is withheld
  as detailed in the round-1 follow-up above.
  Pages show the syntax-only names with unknown facts; the IR ports list contains
  no fabricated declarations. No Phase 2 dataclass/schema change was needed.
- `gen <file-or-dir>` discovers configuration upward from the target, using its
  project root, or the invocation directory for an unmarked workspace. It uses
  module defaults when no top/overrides are configured. Uninstantiated roots
  report full scope; selected modules with workspace parents report standalone.
  Selection and overrides are disclosed in pages and configuration snapshots.
- v1 configuration validates/classifies the requested keys, nested split/block
  settings, finite timeout, and positive presentation limits. `blocks` is a
  mapping of group name to optional `label` and `cells`. Diagram settings remain
  presentation-only pending P5b; no timing/grouping analysis is introduced.
  Recognized v2 keys and inherited instance selections fail with `unavailable in
  v1`, even when empty. Unknown keys are errors (top-level errors include line).
- Section 9.8: fresh matching IR can be re-rendered, including at a different
  output directory, without invoking Yosys/shared extraction. Cache checks cover
  input/include/header inventory, analyzer implementation, tool executable,
  plugin and configured vendor libraries. Run/presentation settings do not enter
  the analysis request. Standalone overrides are normalized as assumptions rather
  than also placed in design params. Effective configuration snapshots persist.
- Added `examples/single_sv/pipeline.sv` and the two-folder
  `examples/index_workspace/{rtl,library}` fixture.
- Added index/CLI/config/cache acceptance tests, plus the stock-verilog signedness
  regression. Existing Phase 1/2 tests and split width-disagreement guard remain.

## Missing-interface implementation choice and risks

The durable interface descriptors are JSON with unknown facts. Slang also needs
temporary SV parser signatures; their placeholder declarations/conversions are
removed at the cut, as described above. Slang and ordinary verilog designs keep
`hierarchy -check`; only the verilog missing-module path omits it. Unexpected
unresolved user types are still rejected after emission. No prohibited pass,
flattening, source patch, split composition or fabricated direction enters IR.

**Reviewer priority:** validate explicit slang succeeds with the new signature
libraries, keeps the missing instances, and does not leak placeholder facts.
The preceding-tree verilog path and syntax-index checks passed in round 1.
Syntax scans conservatively see inactive generate branches;
unused missing descriptors can warn, but only observed instances become blackboxes.
Dynamic header addition conservatively rebuilds syntax records. First workspace
scan cost on full PyRPL remains unmeasured.

The inventory cache hashes the resolved tool binary/plugin rather than running
version commands during re-render. Tool runtime changes outside those artifacts
(for example shared-library/environment changes) are not independently detected.

## Phase 2 signedness follow-up

`loader.py` now interprets an absent signed flag as false only with actual
`verilog` frontend provenance, recording `read_verilog write_json default`.
Slang's missing flags remain unknown unless supplementary provenance supplies
them. Split signatures copied from slang are excluded from the verilog default;
their separately elaborated child facts remain authoritative.

The requested stock-Yosys behavior is encoded as an observable integration test:
`test_stock_verilog_json_omits_unsigned_flag` first asserts the raw `write_json`
fixture omits `signed` for unsigned ports/nets and emits 1 for signed ports,
then checks the loaded booleans. The existing synthetic slang regression still
checks false/unknown/true separately. **This checkout's retained raw cache is
slang output; no stock-Yosys observation was made locally. Confirmation of the
backend behavior remains a required WSL reviewer check, not a claimed result.**

## Files touched

- Backend: `index.py` (new), `__main__.py`, `config.py`, `frontend.py`,
  `generate.py`, `loader.py`, `render.py`, `yosys/script.ys.j2`.
- Tests: `test_index.py` (new), `test_config.py`, `test_generate.py`,
  `test_parameter_inventory.py`.
- Fixtures: three RTL files under `single_sv/` and `index_workspace/` above.
- Reports: this file and `docs/progress-report.md`.

## Required WSL verification

After syncing this working tree to `/home/siddhartha/rtlviz`, run there:

```sh
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp
export TMPDIR="$PWD/.rtlviz/tmp"
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/pytest-phase3
.venv/bin/python -m rtlviz gen examples/single_sv/pipeline.sv --out docs/verification/phase3/single
.venv/bin/python -m rtlviz gen examples/index_workspace/rtl/index_top.sv --out docs/verification/phase3/cross-folder
.venv/bin/python -m rtlviz gen examples/index_workspace --out docs/verification/phase3/directory
.venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --out docs/verification/phase3/pyrpl
```

Inspect each command's single stdout JSON object and exit status. Check top-choice
reasons, cross-folder source links and two reachable pages, standalone labels,
missing-module warnings/unknown-interface pages, and raw stock-verilog flags in
the signedness test. Re-run generation to confirm byte-identical pages. Confirm
full PyRPL's split provenance, reachable page count, original RTL unchanged, and
the independent width-disagreement guard test. PyRPL-dependent existing tests
must continue skipping cleanly when its gitignored sources are absent.

Local verification is limited to source review, `git diff --check`, and LF/BOM
inspection. No new dependencies, commits, or writes outside this repository.
Phase 3 stays at the delegated review gate; P5a has not started.

## Reviewer verdict (2026-11-19): Phase 3 ACCEPTED

Verified in WSL by the delegated reviewer: full suite 87 passed, 1 skipped on the Windows
copy (skip = PyRPL, re-run in primary WSL at integration). Acceptance commands with no config
all succeed: `gen examples/single_sv/pipeline.sv`; `gen examples/index_workspace/rtl/index_top.sv`
(index_leaf resolved from library/ via .rtlviz/index.json); `gen examples/index_workspace`.
Result JSON reports `top_selection` (module, reason, candidates) and `scope: full` for an
uninstantiated top. Review rounds fixed: unsupported slang `--ignore-unknown-modules`
(replaced with signature-only `-v`/`--blackboxed-module` stubs whose placeholder ports are
reported `unknown`), and the scope label for auto-detected tops.
