# rtlviz

RTL architecture tooling. Phase 1 currently provides hierarchy-preserving Yosys
elaboration and a semantic-input cache; the visualizer arrives in later v1 phases.

Primary checkout: `/home/siddhartha/rtlviz` in Ubuntu WSL. Open it with:

```bash
cd ~/rtlviz
code .
source ~/tools/oss-cad-suite-20261106/environment
source .venv/bin/activate
python -m rtlviz elaborate examples/tiny/two_stage.sv --top two_stage
python -m pytest backend/tests -q
python scripts/phase1_acceptance.py pid
```

The command returns one JSON object pointing to the netlist and tool log. Repeat
it to see `cache_hit: true`. Syntax/elaboration errors exit nonzero and leave the
previous successful cache intact. `--frontend auto` (default) tries slang, then
retries the whole design using stock `read_verilog -sv` on failure. The response
records the actual/requested frontends and a located fallback warning, retained
with cache metadata. `--frontend slang` never falls back; `--frontend verilog`
uses the stock reader for that elaboration. Explicit split children can use a
different reader in separate processes. `--stub path.v` declares an intentional
blackbox library.

Config files support `frontend: auto | slang | verilog`, with explicit CLI flags
taking precedence. Run `python -m rtlviz elaborate --config examples/pyrpl.yaml`
for the public design. The approved PyRPL strategy keeps the parent design on
stock Verilog and elaborates each distinct PWM parameterization separately with
slang, using a generated pyslang signature-only stub in the parent run. Original
child source is unchanged. Results derived from this split carry design-in-parts
frontend provenance; parent PWM instances remain blackbox/unknown with the split
reason. See `docs/phase-1-progress.md` for current acceptance evidence.

The release matrix in PLAN.md is authoritative. Deferred golden specifications
live under `tests/golden/v2/` and are excluded from v1.

See `docs/phase-1-progress.md` for verification evidence and outstanding blockers.

Phase 1 is accepted and committed (`782c21f`). P1-KI-01 is fixed in `31f2ff8`;
the post-fix Phase 1 suite recorded 22 passing tests. Phase 2 (IR and Markdown
inventory pages, `rtlviz gen`) is accepted: 59 tests pass in WSL, and the PID and
two_stage review pages are in `docs/verification/phase2/`. Phase 3 (zero-config
`rtlviz gen <file-or-dir>`, workspace index) and Phase 4 (VS Code extension shell in
`extension/`; manual VS Code acceptance pending), Phase 5a (timing analysis, `rtlviz analyze`)
and Phase 13 (FSM extraction, `rtlviz fsm`, `gen --fsm`) are accepted, as is v2 Phase 11 (`rtlviz inst`, `rtlviz tb`): 183 tests pass in WSL.
See [the current progress report](docs/progress-report.md).
