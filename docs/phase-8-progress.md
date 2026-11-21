# Phase 8: Register maps [v2]

## Concrete driver instances and width policy (2026-11-21)

The reviewer ran **354 passed, 2 skipped**, but correctly rejected P8 acceptance:
the green suite did not require concrete DSP driver instances. I read
`.rtlviz/review/pyrpl-absolute.json`, `driver-diff-summary.txt`,
`unverified-by-module.txt`, and the actual declaration/naming excerpts in
`pyrpl_module_binding.txt`. The supplied absolute report has 16 matches (Scope),
8 conflicts, 114 RTL-only, 0 driver-only, 95 unverified, and 96 unresolved RTL
entries; 142 of 238 RTL instance entries have a composed address. These are
observed **pre-change** counts. They are not a passing acceptance claim.

### Acceptance criteria implemented in this correction

| Criterion | Implementation and evidence | Required reviewer result |
| --- | --- | --- |
| Static PyRPL driver instance names | New `regmap_driver_instances.py` reads `RedPitaya.cls_modules`, resolves `rp.Class` through the package's explicit class exports, and evaluates literal lists, concatenation and bounded repetition. It validates the actual `makemodules` and `get_unique_name_list_from_class_list` AST shapes before reproducing lowercase/duplicate-suffix naming. Provenance is exactly "PyRPL naming convention, statically evaluated". Different shapes disclose unavailable binding. | Actual names hk/ams/scope/sampler/asg0/asg1/pwm0/pwm1/iq0..2/pid0..2/trig/iir. |
| Per-instance inherited registers | Existing MRO/declaration resolution is reused for each concrete class/name, including DspModule input/output_direct and FilterModule inputfilter descriptors. Generic base-class rows are no longer emitted as phantom devices when the validated class list is available. The inherited `self.addr_base=dsp_addr_base(name)` is evaluated per name. Constructor overrides must reach the assignment through supported forwarding; no-super, early-return, wrong-parameter and modified-kwargs cases retain an unresolved base. | PID bases 0x40300000/0x40310000/0x40320000; IQ bases at DSP indices 5/6/7; trig 3; iir 4. |
| Driver-to-RTL association | Bindings use composed address regions and decoded masks, never spelling of RTL instance names. Indexed parent controls remain parent-owned registers and do not manufacture child slaves. Name-based address-disagreement fallback is disabled for named driver instances. | Pid.setpoint/p/i/min_voltage/max_voltage match actual pid0/1/2 fields/addresses; native Iq and Trig entries match. |
| Explicit versus omitted width | Only supplied bits (or intrinsic BoolRegister one-bit fields) constrain field comparison. Constructor defaults are retained separately as descriptor_default_bits and shift metadata. Omitted bits match by address with a separate width_unspecified list/note, rather than conflict with a narrower RTL register. Explicit unknown bits/shifts remain unverified; explicit incompatible fields retain conflicts. | HK.led with omitted bits no longer conflicts with led_o[7:0]; inspect all eight preceding conflicts under the new policy. |
| Custom value encodings | FilterRegister/SelectRegister/PWMRegister and GainRegister norm/options do not determine field compatibility. Address and declared bits remain compared; the report explicitly says value encoding is not compared. | Address/declared-bit matches do not remain unverified merely because of custom conversion. |
| Genuine missing registers | Concrete driver declarations with an evidenced address and no RTL candidate enter driver_only. Neither helper routing codes nor generic base classes create missing rows. | A nonempty driver_only report with actual declarations and source locations. |

### Tests, files and semantic inputs

Added a self-contained driver package under
`backend/tests/fixtures/phase8/driver_package/` with RedPitaya class-list creation,
the real naming algorithm, DSP_INPUTS/helper, MRO inheritance, custom register
encodings, schema defaults and an execution trap. Its regression requires all
15 requested PID register matches across pid0..2, inherited parent controls,
native Iq/Trig matches, address association to deliberately unrelated RTL slot
names, omitted-width notes, an explicit-width conflict, and exactly three
genuinely absent PID declarations. Negative tests reject changed naming/list
shapes and unsupported constructor flows. The source-schema test was updated
for the user-authorized width policy: it now checks unspecified comparison
width while preserving the discovered default bits, default shift and source
manifest. Existing strict RTL PID assertions are unchanged.

The real-PyRPL test now requires Pid.setpoint/p/i/min_voltage/max_voltage at
0x403X0104/0108/010C/0124/0128 for X=0,1,2, plus native Iq/Trig matches and a
nonempty driver_only report. These are assertions awaiting execution, not new
observations. Source-absent real-design skips remain in place.

Files touched: `regmap_driver.py`, new `regmap_driver_instances.py`, `regmap.py`
(implementation fingerprint), `regmap_render.py`, `backend/tests/test_regmap.py`,
the new fixture package and this report. redpitaya.py, pyrpl_utils.py and class
export files enter the driver manifest; the new backend implementation enters
the semantic fingerprint. The extension remains thin. No protected documents,
upstream RTL, v1 goldens or example PyRPL configuration were changed.

### Reviewer commands and remaining risks

```bash
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_regmap.py -l --tb=long --basetemp=.rtlviz/phase8/instances-focused
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/instances-all
(cd extension && npm test)
.venv/bin/python -m pytest backend/tests/test_regmap.py -k real_pyrpl -l --tb=long
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --bus-base 0x40000000 \
  > .rtlviz/phase8/instances-absolute.json 2> .rtlviz/phase8/instances-absolute.err
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  > .rtlviz/phase8/instances-relative.json 2> .rtlviz/phase8/instances-relative.err
```

Corrected match/conflict/missing/unverified counts: **pending reviewer**. No
Python/Yosys/pytest/npm execution was possible in this Windows session. Full
source may contain constructor/naming shapes outside the deliberately bounded
recognizers; these disclose unresolved binding and must not be treated as
accepted coverage. Runtime-generated declarations and unknown bit expressions
remain explicit limitations. No commit was made.

Observed local checks: `git diff --check`, LF-only and trailing-whitespace
checks passed for the changed backend, tests, fixture package and report.
Independent static review found no definite regression in the revised naming,
constructor forwarding or explicit-width paths. These checks do not establish
the new real-design acceptance assertions; WSL execution is still required.

## OrderedDict helper correction: 340 passed, 1 failed (2026-11-21)

The reviewer reports **340 passed, 1 failed** before this change. The one
remaining failure is dsp_addr_base AST verification. The reviewer confirms the
real pid0 set_sp address 0x40300104, HK/scope/ASG/AMS regions, and nonempty driver
matches. This supersedes the earlier evidence blocks below: the actual helper
and table are now supplied in `.rtlviz/review/dsp_py_excerpt.txt`.

### Implemented against the actual Python source

The table is an imported `collections.OrderedDict` call containing literal
string/integer pairs, including comments; the helper assigns
`number = DSP_INPUTS[name]` and returns `0x40300000 + number * 0x10000`.
`StaticReader` now recognizes precisely the imported constructor (including an
explicit import alias) without importing or calling it. It requires literal,
statically known str-to-int pairs, rejects constructor rebinding, and uses the
existing subscript/local-assignment/integer-arithmetic interpreter for each
name. Ordinary `dict` literal tables work through the same interpreter.
Unsupported table updates, subscript writes, augmented assignments and alias
mutations invalidate the affected literal snapshot rather than verify stale
addresses. Unknown module-level calls/control flow conservatively invalidate
current mutable tables; unresolved reports list invalidated table names.

All 16 helper outputs are evaluated as address arithmetic, not register
declarations. The eight DSP-hosted names are pid0/pid1/pid2 (indices 0/1/2),
trig (3), iir (4), and iq0/iq1/iq2 (5/6/7). The other eight values are routing
codes: asg0/asg1, in1/in2, out1/out2, iq2_2 and off. Binding metadata requires
agreement of helper base plus observed local offset with a composed RTL entry
over the complete decoded bus window. Indexed DSP control-array aliases cannot
establish a dedicated slave binding. Unbound helper codes are displayed
separately and never manufacture driver declarations or missing-register rows.
Actual driver descriptors using routing codes for DSP parent control arrays
still participate in the normal address/bit comparison.

The runtime constructor `DspModule.__init__(..., name)` is not executed or
expanded into 16 guessed class instances. Parameterized driver declarations
remain explicitly unverified when their concrete runtime name is unknown;
helper-to-RTL address associations are labeled inferred. The new page table
separates bound RTL instances from other evaluated helper codes.

Files touched: `backend/rtlviz/regmap_driver_ast.py`, `regmap_driver.py`,
`regmap_render.py`, `backend/tests/test_regmap.py`, new self-contained fixture
`backend/tests/fixtures/phase8/dsp_driver_table.py`, and this progress report.
The fixture reproduces the exact table/helper pattern and raises at module
scope if executed. Regressions cover all 16 numeric outputs, both constructors,
import aliases/rebinding, table/alias mutations, eight hosted bindings with
and without bus_base, and no false routing-code missing entries through a
parent indexed array. Existing PID and real-design assertions are unchanged.

### Driver-diff handoff numbers

**To be confirmed by reviewer:** the numbers below are the last supplied
`pyrpl-full.json` baseline, not a measured or predicted result of this patch.
The real design/driver tree and a working Python/Yosys runtime are unavailable
here, so corrected full-design counts must be replaced by the reviewer run.

| Metric | Provisional baseline — to be confirmed by reviewer |
| --- | --- |
| Driver matches | 6 — to be confirmed by reviewer |
| Driver conflicts | 6 — to be confirmed by reviewer |
| RTL-only / driver-only | 99 / 16 — to be confirmed by reviewer |
| Unverified driver / unresolved RTL | 91 / 139 — to be confirmed by reviewer |
| Composed / total RTL instance entries | 110 / 249 — to be confirmed by reviewer |

The expected literal helper domain has 16 values and eight dedicated DSP-hosted
names by the supplied source/topology; those are fixture expectations, not a
claim of new real-design observations. No runtime pass or new diff count is
claimed here.

### Exact reviewer commands and remaining risks

```bash
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_regmap.py -l --tb=long --basetemp=.rtlviz/phase8/ordered-focused
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/ordered-all
(cd extension && npm test)
.venv/bin/python -m pytest backend/tests/test_regmap.py -k 'real_pid or real_pyrpl' -l --tb=long
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --bus-base 0x40000000 \
  > .rtlviz/phase8/ordered-absolute.json 2> .rtlviz/phase8/ordered-absolute.err
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  > .rtlviz/phase8/ordered-relative.json 2> .rtlviz/phase8/ordered-relative.err
```

Runtime verification remains pending WSL. Arbitrary driver execution,
mutations, runtime name binding and unsupported Python remain unverified rather
than guessed. Protected documents, upstream RTL, v1 goldens and the example
PyRPL config were not changed. No commit was made.

Observed local verification: `git diff --check`, LF-only and trailing-whitespace
checks passed for all changed files. Static review found no definite regression
in the existing tests or supplied excerpt. A PowerShell arithmetic cross-check
of the 16 literal source pairs against the supplied full JSON's local offsets
and masks identifies exactly the eight hosted instances above and no binding
for the eight routing codes. This checks supplied data/association arithmetic;
it does not execute the Python implementation or establish new diff counts.

## Exact loader-IR review round: 331 passed, 4 failed (2026-11-21)

The reviewer reports **331 passed, 4 failed** for the preceding revision. The
fresh focused log records **62 passed, 4 failed**. I read the regenerated review
log, PID entry reports/netlist, full PyRPL report, and both frontends' exact
loader IR and fixture reports. Plain Python and the Windows launcher both fail
to execute in this environment; Yosys, pytest and npm were not run here.

### Findings and acceptance status

1. **Indexed array / split response register:** The exact Verilog indexed_regs
   IR contains a four-bit `$sdffce` driving rdata[3:0] and a separate 28-bit
   `$dffe` driving rdata[31:4]. Both use CLK bit 2, positive edge, and EN bit 4
   (ren). The low slice's inactive SRST proves addr[15:0]==0; the upper slice's
   D is the zero-padding projection of the retained read mux. Requiring one
   producer for all 32 rdata bits prevented any response crossing. New shared
   `regmap_read.response_branches` crosses only the endpoint response stage,
   traces each slice's D wiring separately, joins compatible capture/reset
   predicates, and restores the original bus-lane order. Multiple producers
   require identical known clocks/edges. Direct bus-written storage remains a
   Q boundary. Existing single-producer behavior does not acquire a new clock
   requirement or an invented edge claim. Second-stage storage and arithmetic
   remain terminals. The existing indexed-array assertions remain strict.

2. **All seven set_sp instances:** Exact Verilog region_leaf IR has the same
   structure: a 14-bit `$sdffce` data response and a separate 18-bit `$dffe`
   padding response, both on clk/ren. Consequently *all* seven local entries
   were WO in the supplied report, before hierarchy composition. In addition,
   top and DSP indexed-part-select selectors retain a `$add` with an all-zero
   B operand between `$mul` and `$shiftx`. `regmap_select.index_terms` now
   inverts this exact zero-add/subtract identity with the actual result width
   and mixed/signed extension rules. Nonzero additions/subtractions remain
   unsupported. This address-index handling does not allow arithmetic copies
   of write data. The previous partial-word hypothesis was insufficient; the
   supplied exact IR establishes these two causes. Local and hierarchical read
   analysis now share the endpoint response helper.

3. **make_patterns feedback disclosure:** In the authored slang fixture,
   `$case.A` is set_sp feedback, S is eq(addr,0x104), and the captured enable
   already proves that equality. Its false arm is contradictory, not an
   unsupported inequality. Mux predicates are now evaluated under the existing
   constraints as well as reset assumptions, while all proving terms remain in
   the returned predicate. The false arm joins the one omission summary.
   Parallel-selector checks also distinguish a known-false competing selector
   from an unsupported selector. The test requiring no per-cell branch-predicate
   disclosure is unchanged.

4. **Real driver helper remains evidence-blocked:** The real full-design test
   still passes the pid0 CPU address, peripheral region, and nonempty driver
   match assertions, then fails `dsp_addr_base.verified_from_ast`. The new
   evidence still provides only an empty helper regions list and parsed=true /
   verified=false; it contains neither dsp.py nor its function AST. That source
   is absent in the Windows mirror. I requested the actual helper and referenced
   table while completing the IR-backed repairs. No address table or Python
   statement shape is guessed. Unresolved helper reports now include bounded
   diagnostic AST and candidate names, so a WSL report retains the missing
   evidence if the source cannot be provided directly. **This fourth failure
   is not claimed fixed.**

### Files and regressions

Changed this round: `backend/rtlviz/regmap.py`, `regmap_hierarchy.py`,
`regmap_select.py`, `regmap_driver_ast.py`; new `regmap_read.py`;
`backend/tests/test_regmap.py`; and this report. The new helper is included in
the semantic implementation fingerprint. Two fixtures preserve the supplied
Verilog loader IR as regression inputs:

- `backend/tests/fixtures/phase8/review-indexed_regs-verilog.ir.json`
- `backend/tests/fixtures/phase8/review-pyrpl_regions-verilog.ir.json`

The direct-IR tests require the exact four-bit indexed R/W entry (one entry,
count/cardinality 16) and all seven exact composed addresses with local and
composed R/W. Negative cases reject combining different response clocks or
write/history capture. Index tests retain signed-width semantics and reject
nonzero arithmetic. Existing frontend tests, strict 17-entry PID checks, and
real-source skip conditions are unchanged. No upstream RTL, protected docs,
v1 goldens or example PyRPL configuration was edited; no commit was made.

### Observed evidence and reviewer commands

The regenerated full report still contains 249 instance entries: 110 composed
RTL addresses, 139 unresolved; 6 driver matches, 6 conflicts, 99 RTL-only,
16 driver-only and 91 unverified. Module audit: 10 matched variants, 31 not
register slaves, 4 unsupported, 427 primitive types skipped. Both supplied PID
entry lists now have the exact 17-entry map and contiguous int_shr[15:0] field.
These are **pre-correction WSL observations**, not results of the edits above.

```bash
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_regmap.py -l --tb=long --basetemp=.rtlviz/phase8/exact-ir-focused
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/exact-ir-all
(cd extension && npm test)

# Real-source PID and full-design tests skip cleanly when PyRPL is absent.
.venv/bin/python -m pytest backend/tests/test_regmap.py -k 'real_pid or real_pyrpl' -l --tb=long
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --bus-base 0x40000000 \
  > .rtlviz/phase8/exact-ir-absolute.json
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  > .rtlviz/phase8/exact-ir-relative.json
```

Corrected-code test results, final diff counts and helper verification remain
**pending reviewer**. The remaining required evidence is dsp_addr_base's actual
source/AST and referenced name table; whitespace/LF/static review is not runtime
verification. The prior indexed-fixture evidence block is resolved by the new
loader-IR files and superseded by this section.

Observed local checks: `git diff --check` passed; changed files contain LF-only
lines and no trailing whitespace; both saved IR fixtures parse as JSON and have
identical SHA-256 hashes to the supplied review inputs. Independent static
review found no further issue in response slicing, selector identities, or
constraint preservation. No corrected-code runtime result is claimed.

## Review evidence round: 325 passed, 4 failed (2026-11-21)

This section supersedes the pending observations below for the **reviewed
revision only**. I read `.rtlviz/review/pytest-regmap.txt`, both PID entry lists
and CLI reports, the actual `pid-slang-yosys.json`, and `pyrpl-full.json`/`.err`.
The supplied focused run records **56 passed, 4 failed**; the reviewer reports
**325 passed, 4 failed** for the backend suite. No Yosys, pytest or npm run was
performed in this Windows session. Changes described below await WSL execution.

### Acceptance criteria and changes in this round

| Criterion / finding | Evidence and implementation | Remaining verification |
| --- | --- | --- |
| Exact PID map on both frontends | Both supplied maps contain the required 17 entries, including set_ival WO and separate int_shr RO. Slang alone splits int_shr fields into 0:14 and 15:15. The raw netlist retains int_shr as the contiguous 16 bits 219 through 234. `Decode.source_fields` now recognizes that complete source wire before partitioning by storage cells. Adjacent portions of that wire form one 0:15 field. The strict ground truth is unchanged. | Both real-PID and self-contained PID tests on both frontends. |
| Packed/indexed hierarchy readback | `regmap_select.read_branches` now selects in the original cell word coordinates and then projects the observed Y lanes, retaining endpoint constants. Shift offsets are proved through the selector IR independently of a potentially narrowed output width. A final partial source word is accepted only if every observed dynamic lane exists; absent observed lanes are never padded or fabricated. New normalized IR regressions exercise both 14- and 32-bit cell outputs and reject a missing observed lane. | The existing seven-instance topology test must retain R/W for all seven entries on both frontends. The synthetic failing frontend netlist was not included, so this correction still needs confirmation against that actual representation. |
| Composed PyRPL addresses | The real-design test already passes the pid0 set_sp address 0x40300104 with bus_base, all four HK/scope/ASG/AMS region assertions, and the nonempty driver-match assertion. Its actual failure is the subsequent AST-helper verification assertion. This is not a zero-composed-address failure in this revision. | Rerun unchanged real-design assertions after the AST correction. |
| Driver helper AST domain | `StaticReader.address_functions` now includes literal list/tuple/dict tables declared inside the helper in its finite candidate domain. Each candidate address still requires successful static interpretation of the helper; no import or execution occurs, and generic runtime self.name remains unresolved. Added a helper-local-table regression alongside the existing global-table regression. The supplied report does not include the actual helper body, so its exact unsupported shape has not been observed here. | Actual dsp_addr_base verified_from_ast and pid0 region assertion; new helper-local-table regression. |
| Indexed memory fixture | The existing real DSP report already recognizes input_select and output_select as indexed R/W arrays. The small Verilog fixture still fails to produce input_select. Its normalized/raw netlist is absent from the supplied artifacts and pytest abbreviates m, so the exact failing representation cannot be determined from this evidence. The acceptance test now reports its full cells, registers, memories and local report when the unchanged required entry is absent. I requested the fixture netlist to resolve this remaining case without guessing. | **Open:** diagnose and correct the actual failing fixture representation; do not consider this criterion complete. |
| PID disclosure noise | Inspected the named raw procmux cells: repeated rstn/wen/address muxes have x-default arms; the read pmux has a constant-zero default; additional warnings came from arithmetic-state/ack logic outside direct bus-write candidates. The write matcher now preflights wiring/mux copies of bus data before analyzing controls. Omitted x, provably contradictory and constant-default branches produce one count summary. Unsupported dynamic branches retain cell-specific diagnostics. No omitted default is claimed to be a decoded register. | Inspect both real PID disclosures after rerun; strict entries must be unchanged. |

Files changed in this round: `backend/rtlviz/regmap.py`,
`backend/rtlviz/regmap_select.py`, `backend/rtlviz/regmap_driver_ast.py`,
`backend/tests/test_regmap.py`, and this report. No protected documents,
upstream RTL, v1 goldens, or PyRPL example configuration were changed.

### Observed full-design summary (supplied pre-correction report)

The no-bus-base `pyrpl-full.json` contains 249 instance entries: **110 with a
composed RTL address and 139 unresolved**. Its comparison mode explicitly uses
only RTL-decoded address bits, without assuming the PS mapping. Driver results
are **6 matches, 6 conflicts, 99 RTL-only, 16 driver-only, 91 unverified**, with
139 unresolved RTL entries. The helper is parsed but unverified, with an empty
regions list. These are observed previous-revision counts, not predictions for
the edits in this round. The audit has 10 matched module variants, 31 classified
as not register slaves, and 4 unsupported patterns; **427 primitive types are
skipped**. The complete per-source audit table below remains historical.

### Reviewer commands and outstanding results

```bash
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests/test_regmap.py -l --tb=long --basetemp=.rtlviz/phase8/review-focused
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/review-all
(cd extension && npm test)

# Real PID, both frontends (sources absent in Windows; real tests skip there).
for frontend in slang verilog; do
  .venv/bin/python -m rtlviz regmap \
    examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
    examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
    examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
    --top red_pitaya_pid_block --frontend "$frontend" \
    > ".rtlviz/phase8/review-pid-$frontend.json"
done
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  > .rtlviz/phase8/review-relative.json
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --bus-base 0x40000000 \
  > .rtlviz/phase8/review-absolute.json
```

Corrected-code test results, exact composed-address totals, helper verification,
and match/missing/conflict counts: **pending reviewer**. Static whitespace/LF
checks passed for the changed files; they do not establish runtime correctness.
A static review also identified signed shift selectors: the packed-read walker
now rejects candidate positive offsets whose selector sign bit would be set,
with negative-selector IR regressions for both supported shift cell types.
The indexed-array fixture remains
an explicit open issue pending its actual IR evidence.

## Actual slang-pattern and PS-region correction (2026-11-21)

Latest supplied result: **313 passed, 3 failed** for the preceding revision.
The following changes use the actual dump `.rtlviz/p8-slang-setsp.txt` and the
top/DSP RTL equations supplied by the reviewer. They have **not** been executed
against Yosys/pytest here. Earlier investigation notes below are historical.

### Actual slang write-enable form

The supplied `set_sp` cell is `$sdffe`, with active-low `rstn_i` SRST, a
`$reduce_and` enable, and two packed `$ne` patterns. The previous implementation
handled positive equality but not the multibit inequality clauses:

```text
({rstn_i, wen} != {1,0}) & ({rstn_i, eq(addr,0x104)} != {1,0})
```

`Decode.unequal` now builds exact mismatch alternatives, removes bit comparisons
already decided by explicit reset deassertion, and returns a conjunction only
when the remaining alternatives are identical/absorbed. With `rstn_i=1`, the
two clauses become `wen` and `addr==0x104`. Without that assumption they remain
disjunctions and are not silently weakened. The resulting enable predicates
select the B arms through the repeated rstn/wen data muxes down to `wdata[13:0]`.
The A-arm `x` bits remain unknown; they are never interpreted as zero or as the
unrelated net names shown by the dump's name formatter.

New authored normalized fixture
`backend/tests/fixtures/phase8/slang_make_patterns.ir.json` reproduces the two
`$ne` cells, `$reduce_and`, `$sdffe`, and the four rstn/wen x-default mux levels
plus the address-selected write-data leaf. The regression checks reset-free
rejection and the exact decoded set_sp offset, width, access and fields under
reset deassertion. The existing strict 17-entry PID checks for both frontends
are unchanged.

### Actual top and DSP address composition

- Bus convention matching now includes the actual PS signals `ps_sys_wen`,
  `ps_sys_ren`, `ps_sys_addr`, `ps_sys_rdata` and interface suffixes `_i`/`_o`.
  These are opaque bus boundaries, not inferred PS internals.
- `sys_cs = 8'h01 << sys_addr[22:20]` provides the exact three-bit region
  predicate. Each vector `$and` output bit is traced through its corresponding
  cs bit and replicated PS strobe. Regions therefore contribute `k << 20`.
- Child `en & (sys_addr[19:16]==j)` provides the four-bit DSP module predicate;
  the child's `addr=sys_addr[15:0]` supplies its local offset. No instance-order
  address table is hardcoded in production.
- New `regmap_select.py` follows actual packed read-data `$shiftx`/`$shr`/`$bmux`
  word selection. Index multiplication by 32 (or another power of two) is
  inverted only after proving unsigned non-overflowing scaling from the IR.
  Other arithmetic remains unavailable. Actual read endpoints, including the
  PS input interface, are preferred over the intermediate packed sys_rdata
  array, so the array itself cannot bypass its selector.
- A parent default arm that excludes its own control-register addresses is
  checked under each child's exact register offset. The read path must still
  reach that child's observed data connection. Missing/ambiguous levels retain
  instance/port/address-bit reasons. Write-history captures remain excluded.

New authored `fixtures/phase8/pyrpl_regions.v` reproduces all five one-hot
regions, the packed read selection, three PID-style j subregions, and a DSP
default arm. Both frontends must produce seven set_sp instances, including RTL
offset `0x300104` and user-based CPU address `0x40300104` for pid0. These are
test expectations derived from the supplied topology, not observed new results.

### Explicit external base assumption

New v2 configuration:

```yaml
regmap:
  bus_base: 0x40000000  # optional; default null
  driver_dir: pyrpl_src/pyrpl/hardware_modules
```

`regmap.bus_base` is categorized as an **assumption**, separately from semantic
driver files and presentation settings. It accepts a nonnegative integer or
null; booleans, negative values and quoted/noninteger values are rejected.
It is applied only by P8 opt-in commands. A normal v1 command still rejects the
deferred regmap feature. `examples/pyrpl.yaml` was not changed.

Equivalent CLI: `rtlviz regmap --config examples/pyrpl.yaml --bus-base 0x40000000`.
The direct Python API is `register_map(ir, bus_base=0x40000000, ...)`.

The result retains `rtl_offset`, `rtl_address_mask`, separate read/write offsets,
and the original alias status. With a base, `address = bus_base + rtl_offset`;
the design page and module sections identify the base as user-supplied. Adding
a base does not prove a mapping-window size or remove the RTL's undecoded high
bits. Without a base, addresses remain RTL offsets and the driver comparison
uses only the RTL-decoded mask (expected `0x7fffff` for this topology), explicitly
disclosing that no PS GP0 base was inferred. With a base, the diff subtracts it
from the absolute driver address before comparing the RTL mask. All displayed
masks remain in the RTL-offset domain.

The base and helper implementations enter the P8 semantic fingerprint.
Changing only output paths/display settings still does not. The real full-design
test now passes `bus_base` explicitly and requires pid0 set_sp at `0x40300104`
plus HK/scope/ASG/AMS addresses in their respective driver regions.

### Indexed DSP registers and Python address helpers

DSP register memories use the existing normalized P2 memory-port IR. An entry
such as `input_select` is represented once with `indexed_by=sys_addr[19:16]`,
its physical count when available, and its index cardinality. Numeric index bits
are preserved instead of fabricating independent scalar registers. R/W is
claimed only if a matching memory write port copies bus data, proves the write
decode/strobe, and uses the same read/write index. The new `indexed_regs.v`
fixture requires this representation for 16 four-bit entries at offset zero.
`output_select` at offset four is handled by the same memory-port matcher.

New `regmap_driver_ast.py` reads literal tables, arithmetic, table indexing and
small function/return/if bodies, without import/eval/exec or arbitrary calls.
It recognizes a function or lambda `dsp_addr_base(name)` and records the table's
addresses in `driver_diff.address_functions.dsp_addr_base.regions`. The real
test requires an AST-verified `pid0 -> 0x40300000` result. A property base can
also resolve when its class supplies a static name; otherwise its runtime
`self.name` remains unverified. No class-to-instance binding is invented from
class spelling. All inspected driver/support files are hashed. Synthetic AST
tests use the supplied eight-name pattern and deliberately include a top-level
raise to ensure drivers are never executed.

### Verification handoff and new diff counts

Latest handoff evidence is recorded above. Numeric diff baselines here are
explicitly **to be confirmed by reviewer**, not corrected-code measurements.

| Reviewer handoff metric | Latest supplied evidence / pending confirmation |
| --- | --- |
| Focused P8 tests | pending reviewer |
| Full backend suite | 340 passed, 1 failed before OrderedDict correction |
| Both frontend PID maps equal the strict ground truth | Passed in the supplied preceding WSL run |
| pid0 set_sp CPU address / RTL offset | 0x40300104 / 0x300104, confirmed by reviewer before this correction |
| Driver matches | 6 baseline — to be confirmed by reviewer |
| Driver RTL-only / driver-only | 99 / 16 baseline — to be confirmed by reviewer |
| Driver conflicts | 6 baseline — to be confirmed by reviewer |
| Driver unverified / unresolved RTL | 91 / 139 baseline — to be confirmed by reviewer |
| AST dsp_addr_base table verification | To be confirmed by reviewer after OrderedDict correction |

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/phase8/cache
export TMPDIR="$PWD/.rtlviz/tmp"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pytest backend/tests/test_regmap.py --basetemp=.rtlviz/phase8/actual-focused -vv --showlocals
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/actual-all
(cd extension && npm test)

.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend slang \
  --out .rtlviz/phase8/actual-pid-slang --cache-dir .rtlviz/phase8/cache
.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend verilog \
  --out .rtlviz/phase8/actual-pid-verilog --cache-dir .rtlviz/phase8/cache
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules --bus-base 0x40000000 \
  --out .rtlviz/phase8/actual-full --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/actual-full.json 2> .rtlviz/phase8/actual-full.stderr
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  --out .rtlviz/phase8/actual-rtl-offsets --cache-dir .rtlviz/phase8/cache
```

Files changed in this round: `regmap.py`, `regmap_hierarchy.py`,
`regmap_select.py`, `regmap_memory.py`, `regmap_driver.py`,
`regmap_driver_ast.py`, `config.py`, `__main__.py`, `regmap_render.py`,
`render.py`, `test_regmap.py`, the three new fixtures above, and this report.
Static review caught and removed an unjustified promotion of alias status after
adding a bus base. Remaining limitations include unsupported index arithmetic,
dynamic Python instance names and ambiguous routing; these stay explicit.
No upstream RTL, protected planning/progress files, v1 goldens or frontend
recipe was changed, and no commit was made. Runtime acceptance remains pending.

## Resumed correction round (2026-11-21; WSL rerun required)

The latest reviewer result is **307 passed, 3 failed**: real PID with slang,
self-contained PID with slang, and full-PyRPL composition. That result applies
to the interrupted working tree, **not** to the corrections below. The PID
ground-truth assertions remain unchanged; both frontends still must satisfy the
same exact 17-entry map. No new runtime pass result is claimed here.

### Corrections completed after resuming

- Boolean truth conversion now handles integer-width zero/sign extension of a
  scalar, including `!(zero_extended_wen)` on its false branch. A word is tested
  for nonzero, not equality against one. Distinct unknown alternatives are
  accepted only if an exact conjunction absorbs the others; genuine disjunctions
  remain unsupported. This covers both explicit `$logic_and` operands and mux
  selectors wrapping a scalar predicate.
- Unequal-width `$eq`/`$ne` checks no longer reject a comparison merely because
  **one** operand is signed. As in the accepted P13 control evaluator, extension
  is signed only when **both** operands are signed. An unsigned address compared
  with a wider signed positive constant therefore uses zero extension. Fully
  signed unequal-width comparisons remain conservatively unavailable.
- `$not` extends its operand according to `A_SIGNED` before selecting an output
  bit. This avoids an upper-bit `IndexError` and distinguishes bitwise inversion
  of a widened unsigned scalar from logical negation. Static review identified
  this additional hole; signed/unsigned wide-inversion regressions were added.
- Hierarchy composition is isolated in `regmap_hierarchy.py`. Read and write
  contexts remain separate; a missing read-data route no longer erases proven
  write-address wiring. `sys_ren`/`bus_ren` and their write counterparts are
  opaque bus controls at PS boundaries. These controls qualify transactions;
  they never supply address bits or an assumed CPU base. A parent read mux can
  supply a read region when read enables are broadcast.
- Registered parent read data requires independent read-response evidence.
  A write-controlled historical capture is not a child read route. An unresolved
  level identifies the concrete instance, enable expression/port and parent
  address vector, or the particular unbound child address bit. The report keeps
  separate `read_address`, `write_address`, reasons and hierarchy evidence.
- Compact aliases, padding removal and significant named fields from the partial
  edits were retained. Symbolic-label extraction also handles sliced case
  expressions and an `ack` assignment beside `rdata`. No offset/name table was
  introduced in production. New parameterized fixtures exercise those source
  forms. The existing exact PID expectations were not relaxed.
- Primitive records are excluded from P8 module maps, audit rows and per-instance
  disclosures using tool-library provenance / internal primitive identity.
  One summary reports `N primitive cell types skipped`. PS/project blackboxes
  retain their distinct unavailable-boundary disclosure. A configured source
  whose actual declaration name differs from its filename no longer gets a
  duplicate fictitious missing-module row.

New normalized-IR tests cover mux-shaped enables, packed Boolean compares,
wide Boolean operands, false logical-not branches, mixed-signed constants,
compact sign-extension names, PS-produced opaque controls, parent read muxes,
write-history capture rejection and primitive summarization. The full-design
test explicitly requires composed entries for PID, ASG, scope and HK, plus
driver matches. New fixture `labeled_read.v` runs under both frontends. All
these new runtime results remain unobserved in this environment.

The raw slang netlist and full design IR are still absent from the mirror;
only the supplied report JSONs are present. Both local WSL filesystem access
and a read-only WSL command were denied. Their paths were requested. Therefore
the actual rejected slang cell topology has **not** been inspected here, and
the fixes above must not be described as a verified PyRPL trace. To avoid losing
the necessary evidence again, P8 JSON now includes bounded `decode_diagnostics`
with exact rejected control bits, polarity, reset assumptions and up to 16 IR
cells per cone. This is diagnostic inventory, not inferred connectivity.

### Observed full-PyRPL summary from supplied artifacts

Read directly from `.rtlviz/p8-full.json` / `p8-diag.txt` (the earlier run):

| Item | Observed count |
| --- | ---: |
| Matched elaborated module identities | 10 |
| Sum of local entries in those identities | 184 |
| Expanded instance entries | 249 |
| Entries with a composed address | 0 |
| Driver matches | 0 |
| Driver conflicts | 0 |
| Driver-only entries | 31 |
| RTL-only entries with resolved addresses | 0 |
| Unresolved RTL entries | 249 |
| Unverified driver entries | 88 |
| Tool primitive audit records to summarize | 427 |

All 249 prior address failures say `address wiring does not resolve to the root
bus`, following parent-select failures. All 88 unverified driver declarations
say `driver base/address unresolved`; they have not been assigned guessed bases.
The 31 static absolute driver addresses remain eligible for comparison once RTL
regions resolve. The corrected matcher must produce its new counts in the WSL
rerun; the counts above are not post-fix results.

### Observed audit of every configured PyRPL source

This supersedes the pending-inventory table in the historical round below.
Evidence is the supplied full report's `module_audit`, grouped by declaration
and original source. Counts are local to module identities, not multiplied by
design instances. A missing elaborated definition is explicitly an unsupported
inventory boundary, not evidence that its original source lacks bus ports.

| Configured source / declaration | Observed classification | Local entries / reason |
| --- | --- | --- |
| axi_master | unsupported pattern | Configured source has no elaborated inventory module. |
| axi_slave | unsupported pattern | Configured source has no elaborated inventory module. |
| axi_wr_fifo | unsupported pattern | Configured source has no elaborated inventory module. |
| red_pitaya_ams | matched | 4 entries. |
| red_pitaya_asg_ch | not a register slave | No input address port. |
| red_pitaya_asg | matched | 25 entries. |
| red_pitaya_dfilt1 | unsupported pattern | Configured source has no elaborated inventory module. |
| red_pitaya_hk | matched | 11 entries. |
| red_pitaya_pid_block | matched (verilog full design) | 17 entries; standalone slang still failed in the latest reviewer run. |
| red_pitaya_dsp | matched | 19 entries; parent regions still failed in the supplied run. |
| red_pitaya_pll | not a register slave | No input address port. |
| red_pitaya_pwm | not a register slave | No input address port in the three reported signature/child identities; split provenance retained. |
| red_pitaya_scope | matched | 21 entries. |
| red_pitaya_top | not a register slave locally | No input address port; its internal sys bus still supplies hierarchy context. |
| red_pitaya_adv_trigger | not a register slave | No input address port. |
| red_pitaya_saturate | not a register slave | No input address port in four specializations. |
| red_pitaya_product_sat | not a register slave | No input address port in three specializations. |
| red_pitaya_iir_block | matched | 10 entries. |
| red_pitaya_iq_modulator_block | not a register slave | No input address port. |
| red_pitaya_lpf_block | not a register slave | No input address port in five specializations. |
| red_pitaya_filter_block | not a register slave | No input address port in six specializations. |
| red_pitaya_iq_demodulator_block | not a register slave | No input address port. |
| red_pitaya_pfd_block | not a register slave | No input address port. |
| red_pitaya_iq_fgen_block | not a register slave | No input address port. |
| red_pitaya_iq_block | matched | 31 entries each in two identities (62 total). |
| red_pitaya_trigger_block | matched | 15 entries. |
| red_pitaya_prng.v / red_pitaya_prng_xor | not a register slave | Actual declaration is a PRNG specialization, with no input address port. The old filename-only missing-module row was redundant. |
| red_pitaya_ps (stub) | not a register slave locally | No input address port; blackbox outputs are opaque bus boundaries, not fabricated PS implementation. |

### Exact reviewer rerun and evidence capture

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/phase8/cache
export TMPDIR="$PWD/.rtlviz/tmp"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pytest backend/tests/test_regmap.py --basetemp=.rtlviz/phase8/resume-focused -vv --showlocals
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/resume-all
(cd extension && npm test)

.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend slang \
  --out .rtlviz/phase8/pid-slang --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pid-slang.json 2> .rtlviz/phase8/pid-slang.stderr
.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend verilog \
  --out .rtlviz/phase8/pid-verilog --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pid-verilog.json 2> .rtlviz/phase8/pid-verilog.stderr
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  --out .rtlviz/phase8/full --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/full.json 2> .rtlviz/phase8/full.stderr
```

Each output directory also contains `design_ir.json` with normalized cells, nets
and exact instance bindings. Those files, or the new rejected-control diagnostic
cones, are needed if either acceptance failure persists. No test or toolchain
command above was executed here. Whitespace, LF and protected-file checks are
performed locally before handoff. No commit or upstream source edit was made.

## Reviewer correction round (2026-11-20; rerun pending)

The reviewer reported **288 passed, 6 failed** in WSL. The supplied focused log
`.rtlviz/p8-fail.txt` records **19 passed, 6 failed**. These are reviewer results
for the previous implementation, not results for this correction. The supplied
`.rtlviz/p8-pid.json` confirms that every PID write was rejected at its enable,
and that RO names/fields were unsuitable. The initial implementation record
below is historical; this correction supersedes its incomplete coverage claims.

### Root causes and corrections

- **False RO entries in the negative tests:** write-copy validation rejected
  arithmetic/repacking, but the readback path then crossed the same storage
  flop's D pin and reused its write-enable address as an RO decode. Response
  crossing now requires independent read-decode evidence with neither a write
  strobe nor combinational write-data dependence. Recognized storage remains a
  readback source. An internal alias such as `response` does not prevent a real
  registered response from being analyzed. The original negative assertions
  remain unchanged.
- **PID write enables:** the accepted PID inventory records synchronous
  active-low `rstn_i` reset alongside derived enables. The previous matcher did
  not apply explicit reset deassertion when analyzing those enables. The new
  partial Boolean evaluator simplifies reset/write OR and reduction/mux logic
  only under reset predicates derived from that register's IR reset pin and
  polarity. The reset literals remain in each entry's evidence. A genuine
  disjunction of unknown controls is still rejected. A normalized IR regression
  exercises `EN = write_decode OR !rstn_i`; the real enable-cell topology still
  needs confirmation from the WSL rerun/raw IR.
- **AXI names:** the inventory name resolver preferred an output alias such as
  `S_AXI_RDATA` over internal storage `slv_reg0`. P8 now prefers complete,
  declared internal RTL aliases, including exact sign/zero-extended named nets.
  Sliced storage retains its declaration name. This does not change the v1
  inventory name resolver.
- **Readback formatting:** fields are maximal contiguous slices. Readback of a
  zero-extended `set_sp` is matched to `set_sp`; the independently named `int_shr`
  is a separate RO source at `0x100`, never merged with write target `set_ival`.
  Nonoverlapping write fields at one offset are grouped, retaining per-field
  names, reset/member records and write conditions. PID `0x12c` is two fields:
  `pause_pid_on_sync [2:0]`, `enable_differential_mode [3]`.
- **Constants:** RO constants expose `value`. Equal-valued parameters cannot be
  distinguished by numeric IR alone. New `regmap_source.py`, following P13's
  supplementary-label approach, preserves simple symbolic readback labels from
  the original source's syntax tree. A label is accepted only when the same
  address and constant value were independently extracted from IR and the
  elaborated parameter value agrees. This supplies spelling/source provenance,
  never connectivity, offsets or numeric values. Unknown labels stay `constant`;
  no PID offset-to-name table is hardcoded in production. Source manifests and
  preprocessing settings enter the P8 semantic fingerprint. Conditional constant
  alternatives retain their distinct values and predicates instead of arbitrary
  deduplication.
- **PyRPL coverage disclosures:** the old generic warning was also emitted for
  every ordinary filter/datapath helper with no bus. Modules now have explicit
  `matched`, `not a register slave`, or `unsupported pattern` classifications,
  port evidence, entry counts and reasons. `bus_*` aliases are supported alongside
  bare `addr/wen/wdata/...`, `sys_*`, and AXI names. These aliases have a focused
  fixture test; their occurrence in individual real modules is not presumed.
  Composition no longer calls ordinary bus-less datapath children unresolved
  register buses.

### Exact PID acceptance assertion

`test_real_pid_decode_when_available` now asserts exactly 17 entries: separate
WO `set_ival` (16 bits) and RO `int_shr` (16 independent bits, plus the 32-bit
bus's explicit sign-copy metadata) at `0x100`; seven RW targets
at `0x104`, `0x108`, `0x10c`, `0x110`, `0x120`, `0x124`, `0x128` with widths
14/24/24/24/32/14/14; the named two-field RW control entry at `0x12c`; and seven
32-bit RO parameter constants PSR/ISR/DSR/GAINBITS/FILTERSTAGES/FILTERSHIFTBITS/
FILTERMINBW at `0x200`/`0x204`/`0x208`/`0x20c`/`0x220`/`0x224`/`0x228`, values
12/32/10/24/4/5/10. No default-zero case entry is permitted. The assertion checks
the exact offset/name set, access, widths, contiguous fields, control field names
and constant values. `WO` is the existing JSON access spelling for the reviewer's
write-only `W` notation.

New self-contained `fixtures/phase8/pid_map.v` tests the same decode/interface
expectations under both accepted frontends without the PyRPL checkout. It is a
small authored fixture, not a patch to or copy of upstream datapath RTL.

### Every configured PyRPL module: evidence and audit gate

The full PyRPL source/IR is **not present in this mirror**. Read access to both
local WSL UNC paths was denied. The supplied full-test failure contains only
truncated locals; `p8-pid.json` is standalone PID. I requested the full inventory's
location rather than inventing per-module matches or absent-port facts. The
following table lists every source in `examples/pyrpl.yaml`, plus its PS stub.
Pending cells are deliberately not assertions that a module is unsupported or
lacks a bus. No post-fix real-module match is claimed without a rerun.

| Configured module | Available classification evidence | Reason / next audit evidence |
| --- | --- | --- |
| axi_master | Pending full IR | Ports/decode not supplied in mirror. |
| axi_slave | Pending full IR | Ports/decode not supplied in mirror. |
| axi_wr_fifo | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_ams | Pending full IR | Inspect original addr/wen convention and write/read cones. |
| red_pitaya_asg_ch | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_asg | Pending full IR | Inspect original addr/wen convention and write/read cones. |
| red_pitaya_dfilt1 | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_hk | Pending full IR | Inspect original addr/wen convention and regional selects. |
| red_pitaya_pid_block | Unsupported pattern in supplied run | All writes rejected at enable; RO entries present. Correction and exact assertion await rerun. |
| red_pitaya_dsp | Pending full IR | Inspect bus routing and per-child selects; routing alone need not create a local map. |
| red_pitaya_pll | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_pwm | Pending full IR | Inspect independent split-child ports; parent split connectivity remains unavailable. |
| red_pitaya_scope | Pending full IR | Inspect original addr/wen convention and write/read cones. |
| red_pitaya_top | Pending full IR | Inspect internal root address bus and region selects; top need not itself be a register slave. |
| red_pitaya_adv_trigger | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_saturate | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_product_sat | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_iir_block | Pending full IR | Inspect original addr/wen convention and write/read cones. |
| red_pitaya_iq_modulator_block | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_lpf_block | Not a register slave in supplied PID inventory | Ports are clk_i/rstn_i/shift/filter_on/highpass/signal_i/signal_o; no addr or wen. Verify any other specialization in full design. |
| red_pitaya_filter_block | Not a register slave in supplied PID inventory | Ports are clk_i/rstn_i/set_filter/dat_i/dat_o; no addr or wen. Verify other specializations in full design. |
| red_pitaya_iq_demodulator_block | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_pfd_block | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_iq_fgen_block | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_iq_block | Pending full IR | Inspect original addr/wen convention and write/read cones. |
| red_pitaya_trigger_block | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_prng | Pending full IR | Ports/decode not supplied in mirror. |
| red_pitaya_ps (stub) | Pending full IR | Preserve PS interface; do not fabricate implementation behind a blackbox. |

The corrected JSON includes `regmap.module_audit` for **every elaborated module**,
including parameter variants and unreachable inventory declarations, plus explicit
rows for configured files without corresponding inventory modules. It lists the
actual input bus ports, classification, reason, entry count, source and
reachability. The same table is generated in design `regmap.md`. Modules with
unsupported decodes retain their specific control/branch disclosures. Configured
files without an elaborated module disclose missing inventory, not guessed ports.
Those observed rows must replace the pending cells above at the acceptance gate.

### Changed files this round / exact rerun

Corrections are in `regmap.py`, new `regmap_source.py`, `regmap_render.py`,
`test_regmap.py`, new `fixtures/phase8/pid_map.v`, and this report. Negative tests
were not weakened. No v1 golden/discovery/frontend recipe or protected file was
changed. No commit was made.

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/phase8/cache
export TMPDIR="$PWD/.rtlviz/tmp"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pytest backend/tests/test_regmap.py --basetemp=.rtlviz/phase8/review-focused -vv --showlocals
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/review-all
(cd extension && npm test)
.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend auto \
  --out .rtlviz/phase8/pid --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pid-response.json 2> .rtlviz/phase8/pid.stderr
.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  --out .rtlviz/phase8/pyrpl --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pyrpl-response.json 2> .rtlviz/phase8/pyrpl.stderr
```

The new runtime results, full-PyRPL audit and real driver matches remain
unobserved locally. Do not use the previous 288 passing tests as verification of
these corrections. A further static review identified conditional-constant
deduplication and response-alias classification issues; both paths were corrected
and have new regression assertions, also awaiting execution.

## Initial implementation record (before the failed reviewer run)

Implementation in the Windows mirror, 2026-11-20. **Awaiting WSL execution and
Claude acceptance.** No Yosys, pytest, node or real-PyRPL command was run here.
No commit, installation, network operation or upstream RTL edit was made.

## Acceptance criteria and implementation

### Local PID / Red Pitaya decode and Xilinx AXI-Lite templates

`regmap.py` consumes the accepted normalized inventory IR, using P5a's
`module_record` and the existing register/name inventory. It does not parse RTL
or consume raw frontend JSON. Bus names recognize conventions and are explicitly
inferred; write-data wiring, strobe conjunctions, equality/zero-test decodes,
literal predicates and mux branches provide structural evidence. It follows
slices and high zero extension, rejecting arithmetic and shifted/repacked write
data. It handles registered read outputs, direct readback, parallel muxes only
when selector exclusivity is proved, RO readback, WO writes, R/W intersections,
reset values present in register IR, and separate read/write bit-lane evidence.
AXI byte strobes may split a word across several IR registers; the diff combines
evidenced lanes at the same instance/address.

Local offsets retain decode masks and bus indices. AXI address slices therefore
produce byte offsets without pretending untested alignment/upper bits were
decoded. Unsupported predicates, omitted/default branches, unrecognized write
paths and a bounded traversal are disclosed. Access labels cover observed paths;
they are not a completeness assertion about omitted logic.

Self-contained `register_bus.v`, `axi_lite.v`, `axi_wstrb.v`, normalized IR tests
and `tests/golden/v2/register_bus.yaml` cover the new logic. The optional real-PID
test skips when original sources are absent. It checks a recognized R/W map;
the exact PID decode-to-map comparison remains an explicit reviewer gate below.
No previously accepted golden or v1 discovery rule was modified.

### Hierarchical address composition / composed PyRPL map

Composition traces exact child address connections and parent select predicates
through actual instance paths, combining local and regional constraints on the
root address vector. It supports conjunction/equality selects and one-hot
`1 << addr_slice` selectors. Full masks are labeled resolved; partial masks
retain canonical addresses plus alias disclosures. Missing/contradictory selects,
unresolved wiring, blackboxes and split boundaries withhold full-address claims.
Different read/write parent regions are conservatively withheld.

No external PS/CPU base is supplied from a name or the Python driver. Where the
top IR decodes only a region slice, an absolute driver address is checked against
that mask and the match is labeled masked. A masked match is **not** proof of a
unique full CPU address. Independent split-child local maps remain available,
with design-in-parts provenance; split connectivity is never invented.

The hierarchy fixture expects child local `0x10` in parent region `0x4000` to
compose to `0x4010`, mask `0xffff`. A real-full-PyRPL test skips cleanly without
the original checkout, and otherwise requires composed entries and at least one
driver match while preserving every mismatch category. Its outcome is unobserved.

### PyRPL driver AST diff

`regmap_driver.py` parses hardware_modules `*.py` with `ast`, without import,
execution or evaluation of arbitrary Python. Nearby `pyrpl/modules.py` and
`pyrpl/attributes.py`, when present, supply base-class literals and constructor
signatures/defaults. Every inspected source is included in a SHA-256 manifest.
Static integer arithmetic, `addr_base`/`_addr_base`, positional/keyword addresses,
bits, shifts and BoolRegister bit declarations are recognized. Known driver
classes use C3 inheritance ordering; inherited descriptor arguments retain their
defining scope, while the module's effective base applies to the instance class.
Unavailable/ambiguous bases and dynamic declarations stay disclosed/unverified.

The report includes matches, RTL-only, driver-only, address/width/bit conflicts,
unresolved RTL and unverified/ambiguous entries. Unique-name address conflicts
are explicitly inferred associations. Driver subfields may select a subset of
an RTL word. Multiple RTL instances at one candidate address are unverified,
never selected by list order. Masked matches remain labeled. Categories cover
recognized patterns; omitted logic cannot establish that an unmatched entry
does not exist anywhere in the design.

### CLI, configuration and output

New commands:

```text
rtlviz regmap <files-or-directory...> --top MODULE [--driver-dir DIR] [--out DIR]
rtlviz regmap --config CONFIG [--driver-dir DIR] [--out DIR]
rtlviz gen ... --regmap [--driver-dir DIR]
```

The commands share P3 discovery, top/module selection, configuration, frontend
options and the validated inventory cache. A normal successful response is one
JSON object containing `regmap`, module `pages`, and the design `page`. The
`regmap` command's `primary` is the design map page. Errors retain nonzero exits,
stderr diagnostics and located JSON messages. Config example (explicit v2 opt-in
is still required):

```yaml
regmap:
  driver_dir: pyrpl_src/pyrpl/hardware_modules
```

Config driver paths are relative to the config directory; CLI driver paths are
relative to invocation. The existing semantic `regmap` category is reused.
`load_config(..., allow_regmap=True)` is enabled only for P8; normal v1 commands
still reject `regmap: {}` as unavailable. Other deferred settings stay deferred.

Publication adds module GEN `regmap` tables, `regmap.md`, `regmap.json` and an
index link. Existing MANUAL/outside spans survive. Default v1 output is unchanged
in a clean output directory. A subsequent generation with P8 disabled invalidates
previous P8 artifacts; failed enabled generation publishes unavailable maps,
not current claims from retained stale inventory.

P8 recomputes from the inventory on publication. It does not need another Yosys
pass or persist a second unvalidated analysis cache. The report semantic hash
includes IR connectivity/revisions, matcher/parser code and driver file contents,
excluding config run/presentation snapshots and output directory settings.
Driver edits therefore update the map/diff without requiring RTL re-elaboration.

## Files touched

- New analysis: `backend/rtlviz/regmap.py`, `regmap_driver.py`.
- New output: `backend/rtlviz/regmap_render.py`.
- Integration: `backend/rtlviz/__main__.py`, `config.py`, `generate.py`, `render.py`.
- Tests: `backend/tests/test_regmap.py`,
  `backend/tests/fixtures/phase8/{register_bus,axi_lite,axi_wstrb}.v`,
  `tests/golden/v2/register_bus.yaml`.
- Plan/report: `docs/phase-8-plan.md`, this file.

PLAN.md, AGENTS.md, README.md and docs/progress-report.md were not edited.
No extension code or frontend/elaboration recipe was changed.

## Static review and observed checks

A read-only independent Codex static review identified five important issues:
unsupported pmux competitors mistaken for exclusivity; shifted/repacked data
mistaken for copies; inherited descriptors reevaluated in subclass scope;
dynamic shifts replaced by zero; and stale design map artifacts after disabling
P8. These implementation paths were corrected, with corresponding regression
tests added. This is not the delegated Claude acceptance review and no RED/GREEN
runtime result is claimed.

Observed locally: `git diff --check` exited zero before this report; edited/new
implementation/test/fixture/plan files were inspected for CR characters and had
LF line endings. Final whitespace/scope checks are repeated before handoff.

## Exact reviewer commands (Ubuntu WSL primary repository)

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
mkdir -p .rtlviz/tmp .rtlviz/phase8/cache
export TMPDIR="$PWD/.rtlviz/tmp"
export PYTHONDONTWRITEBYTECODE=1

.venv/bin/python -m pytest backend/tests/test_regmap.py --basetemp=.rtlviz/phase8/pytest-focused
.venv/bin/python -m pytest backend/tests --basetemp=.rtlviz/phase8/pytest-all
(cd extension && npm test)

.venv/bin/python -m rtlviz regmap backend/tests/fixtures/phase8/register_bus.v \
  --top register_top --frontend verilog --out .rtlviz/phase8/tiny \
  --cache-dir .rtlviz/phase8/cache
.venv/bin/python -m rtlviz regmap backend/tests/fixtures/phase8/axi_wstrb.v \
  --top axi_wstrb --frontend verilog --out .rtlviz/phase8/axi \
  --cache-dir .rtlviz/phase8/cache

.venv/bin/python -m rtlviz regmap \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v \
  examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v \
  --top red_pitaya_pid_block --frontend auto \
  --out .rtlviz/phase8/pid --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pid-response.json 2> .rtlviz/phase8/pid.stderr

.venv/bin/python -m rtlviz regmap --config examples/pyrpl.yaml \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  --out .rtlviz/phase8/pyrpl --cache-dir .rtlviz/phase8/cache \
  > .rtlviz/phase8/pyrpl-response.json 2> .rtlviz/phase8/pyrpl.stderr

.venv/bin/python -m rtlviz gen --config examples/pyrpl.yaml --regmap \
  --driver-dir examples/pyrpl_src/pyrpl/hardware_modules \
  --out .rtlviz/phase8/pyrpl --cache-dir .rtlviz/phase8/cache
```

Repeat the last command unchanged and compare generated bytes. Add a MANUAL note
to regmap.md and a module page before repeating; verify exact preservation.
Inspect `.rtlviz/phase8/pid/regmap.json` alongside the original PID `addr` case
statement, checking every recognized write and read address, lane and reset.
For full PyRPL, inspect module bases and offsets through top/hk/dsp/ps alongside
the mask and unresolved disclosures. Inspect each driver conflict, RTL-only,
driver-only and unverified entry against its original source reference. No
zero-mismatch or full-address success claim is made in this handoff.

## Open risks / limits for the acceptance gate

- All runtime behavior and Python syntax/import compatibility remain unverified
  in this mirror; the new focused suite and full regression suite must run first.
- Real PyRPL inputs are absent here. Exact PID coverage, actual constructor
  idioms and full hierarchy composition require the original WSL sources.
- Dynamic Python factories, runtime module-index/base changes, custom descriptor
  semantics and hidden forwarding-constructor defaults remain unverified rather
  than executed or guessed. Static source manifests include nearby support files.
- Complex/negative/disjunctive decodes, address arithmetic, non-copy data paths
  and unsupported mux predicates may produce incomplete maps, explicitly
  disclosed. Masks preserve aliasing; a driver match does not supply missing RTL
  address bits or establish an external PS base.
- Reset values are reported only when the accepted register inventory already
  derives them. No reset value is invented from an unrelated constant branch.
- This phase has not passed its acceptance gate until the reviewer records the
  WSL results and the per-entry real-PID/PyRPL cross-check.

## Reviewer verdict (2026-11-21): ACCEPTED [v2]

Codex implemented P8 over ten review rounds. Codex hit its usage limit, so the
reviewer (Claude) wrote the last fixes, at the user's direction ("finish P8
yourself"). Each fix is a general HDL or Python pattern. None is a
PyRPL-specific rule, and each has a self-contained fixture test:

- `regmap_driver_instances.py`: package re-exports are followed into
  sub-packages (`from .iir import IIR` where `iir/` is a package). A class
  factory `X = f(...)` is recognized only when f defines exactly one class C
  and its only return is `return C`; `__name__`/`__qualname__` rebinding,
  `type()` and `setattr()` are refused. Such an instance is named, but its
  registers are disclosed, not evaluated. `regmap_driver.py` parses one
  level of sub-packages.
- `regmap_read.py`: caller-supplied address terms (a child's exact local
  offset) are retained as selection proof for a parent's default read arm.
  A synchronous reset that encodes a constant response arm is now a
  constant-capture branch ($sdffce gated by EN, $sdff/$sdffe not); async
  reset and an inactive EN never capture.
- `regmap.py`: a child-instance output is a hierarchy boundary for the
  write-data echo check. `$lt/$le/$gt/$ge` are constant-folded under known
  terms (signed only when both operands are signed), which covers slang's
  array-index bounds checks. `root_word_bits` pairs the root read-data
  port/net with the root address bus by prefix and returns None when the
  pairing is ambiguous.
- `regmap_driver.py`: a driver value wider than the root data word matches
  only when every consecutive word exists in the same RTL scope with each
  wanted bit on a readable lane (byte addressing, low word first, recorded as
  inferred). A `read_fields: None` fallback bug is also fixed.
- New tests: `registered_default_read.v` (both frontends);
  sub-package/factory binding; a factory that renames its class is refused;
  multi-word matching with and without the high word.

WSL results (`.venv/bin/python -m pytest backend/tests`): 369 passed,
2 skipped.

Real PyRPL (`regmap --config examples/pyrpl.yaml --driver-dir
.../hardware_modules --bus-base 0x40000000`): 206 matches, 1 conflict,
0 driver-only, 121 RTL-only, 12 unverified.

- Every class in RedPitaya.cls_modules is bound (hk, ams, scope, sampler,
  pwm0/1, iq0-2, pid0-2, trig, iir). asg0/asg1 are factory-produced and
  disclosed.
- All 16 registers of each PID instance match. pid0 set_sp at 0x40300104 is
  R/W: readback goes through dsp `default: module_rdata[sys_addr[19:16]]`
  and the top word select.
- The one conflict is real. Scope 0x0 bit 1 (`adc_rst_do <= sys_wen &&
  addr==0 && sys_wdata[1]`) is a write-1 pulse with no readable bit, while
  the driver declares a readable BoolRegister.
- PWM is unverified: it sits behind the approved split stub, so its base
  cannot be composed (disclosed).
- RTL-only entries are genuine: parameter readbacks (PSR, ISR, ...), the PID
  set_kd/set_ival registers that the driver does not expose, and the ASG
  (its factory driver is not evaluated).
