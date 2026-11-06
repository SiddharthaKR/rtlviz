# Split width diagnostic

## Confirmed failure

The exact pytest failures are `backend/tests/test_split.py::test_split_preserves_source_parameters_blackboxes_and_provenance[slang]` and `[auto]`. Both raise `FrontendError: split_top.child_default.d: split interface width disagrees with separate elaboration` at `backend/rtlviz/split.py:173`. The saved output is `docs/verification/phase1-final/split-tests.txt`.

The mismatch is present in the cached primary slang netlist: its `split_top.child_default` cell has `W=8`, but reports 12 connected bits on each of `d` and `q`. The top-level `d` and `s` ports are 12 and 8 bits, respectively. In the source (`examples/tiny/split_top.v:4`), the instance connects `d[7:0]` and `s`, both 8 bits. The separately elaborated child with `W=8` has 8-bit `d` and `q` ports (`.rtlviz/phase1-split-tests/test_split_preserves_source_pa1/27d519b741ed558f1d318864e0cfd581296af58a57affa17928c734967341b8c.json`). The primary slang log records Yosys hierarchy warnings resizing `child_default.q` and `.d` from 8 to 12 bits (`.../test_split_preserves_source_pa1/856342d1428bc88109b20aca19ee7c205f5f1c033e5baa78ec90ba0369079db3.log`). Thus the immediate cause is a parent primary-netlist width discrepancy introduced during slang hierarchy processing of the generated signature stub: the cached parent connection widths are already 12 where source and child elaboration both say 8. The width guard correctly stops before producing a bad split signature. This evidence confirms the symptom and stage; it does not establish the underlying Yosys/slang internal mechanism beyond the logged resize.

`auto` has `requested_frontend: auto`, `frontend: slang`, and no fallback reason in its cached metadata (`.../test_split_preserves_source_pa2/e871bd4fda201e57cc8a16f3936f03579e14210fad1991e8cee5ea0244551507.metadata.json`). It therefore reproduces the same primary-slang failure; it did not retry on Verilog.

## Acceptance scope — coordinator determination

The test function covers properties required by §9.10, but its primary-reader
parameterizations extend the specified gate. The configured acceptance pair is
Verilog primary plus slang child, and that `[verilog]` variant and full PyRPL
pass. The `[slang]` and `[auto]` variants are additional coverage, not listed
Phase 1 gates. Per the user's instruction they remain open as P1-KI-01 without
blocking Phase 1. This is a release-gate classification, not a claim that the
broader split feature is defect-free. Both failed tests remain in the full suite.
