# FSM parser fixtures

`fsm_info.txt` and `fsm.kiss2` pin the Yosys text formats without requiring a
Yosys process in parser tests. They are representative, hand-authored fixtures,
not outputs claimed to have been captured in this Windows sandbox. The WSL
reviewer should compare them with the installed suite's actual output and add a
real capture if the format differs. `test_fsm.py` also contains an explicit
synthetic worker-netlist fixture and real-tool integration checks for both
approved frontends.

Round 1 adds regression tests against the reviewer's real frontend netlists and
extracted FSM JSON in `docs/verification/phase13/`. Keep those evidence files
with the tests. Raw FSM text was not preserved by round 1; the worker now
persists it as `fsm_info.stdout.log`. Tests consume the real text at
`docs/verification/phase13/fsm_info-{verilog,slang}.txt` once the reviewer copies
it there. Those two fixture checks explicitly skip until the files exist; the
real-tool integration checks also reparse the persisted stdout on every run.
