# rtlviz working instructions

Read PLAN.md. Decision 20's release matrix overrides earlier feature requirements;
Decision 22 governs the approved PyRPL split elaboration strategy.
Primary repo: /home/siddhartha/rtlviz in Ubuntu WSL. Windows RTLVIZ is a mirror.
Verification uses source ~/tools/oss-cad-suite-20261106/environment and .venv/bin/python.
Network is off; no writes outside the repo. Use repository-local temp/cache paths.

Phase 1 accepted and committed as 782c21f. P1-KI-01 resolved by scoped hierarchy
-keep_portwidths; the independent width-disagreement guard MUST remain.
Accepted by the delegated reviewer: P2 (2026-11-18), P3, P4-automated, P5a, P13, P11 (2026-11-19).
Review mode (user, 2026-11-18): Codex implements, Claude reviews and verifies each
phase gate unsupervised; follow v1 build order P3, P5a, P4, P5b, P7, P13.
Each phase still ends with its acceptance checks passing and a written report.
v1 is M1 visual core.
Keep Python backend logic independent of the future thin VS Code extension.
Never invent connectivity or silently implement deferred v2 claims.
Never flatten/synth/techmap/wreduce/share/opt-full or move memory output flops.
Use read_slang --keep-hierarchy. Approved frontend config is auto/slang/verilog:
auto retries the entire design with read_verilog -sv after slang failure and
records the located reason. Each elaboration process uses one frontend. The
approved PyRPL split uses a pyslang signature-only generated stub for
red_pitaya_pwm in the parent verilog elaboration, then analyzes original PWM
children separately with slang per distinct parameter set. Never patch upstream
RTL. Split-derived summaries require design-in-parts frontend provenance.
CLI stdout is exactly one JSON object; logs go to stderr; failures exit nonzero.
Hash semantic inputs separately from run/presentation settings.
v1 golden discovery excludes tests/golden/v2. V2 specs are not v1 assertions.

Checks: .venv/bin/python -m pytest backend/tests
Frontend: .venv/bin/python -m rtlviz elaborate <files...> --top <module>
Current progress: docs/progress-report.md.
Historical evidence/rulings: docs/phase-1-progress.md.

Lint loop (P12), for any agent writing RTL or testbenches with rtlviz:
run `.venv/bin/python -m rtlviz lint <files...> [--top T]` and fix only the
reported lines with targeted edits; never rewrite a whole file to fix an error.
Keep `.rtlviz/attempts.md`: per attempt, what was changed and which errors
remain. Stop and ask the user if the same error (code + line) appears twice,
or after 4 attempts.

Facts diff (P14): after editing RTL, run `.venv/bin/python -m rtlviz gen ...`
then `rtlviz diff <module> [--against HEAD|<snapshot>]` (or the MCP tool
`rtl_facts_diff`) and confirm every reported change is intended before
reporting done.
