# P10 implementation plan

The approved P10 specification in PLAN.md is the design authority. Implementation
is in this mirror; runtime verification and the acceptance gate belong to the
delegated WSL reviewer. No commits or dependency installation.

1. Add self-contained RTL and IR tests for fixed-point loss, rounding, CDC,
   opposite edges, group validation, hierarchy and combinational loops.
2. Implement IR-only fixedpt.py and cdc.py, reusing ClockResolver, ModuleGraph
   and classify_sccs. Preserve exact source attributes and explicit missing
   locations. Hierarchy graphs connect declared ports only; blackboxes stay cuts.
3. Add an opt-in warnings CLI and clock_groups config permission limited to that
   command. Keep assumptions outside the frontend semantic revision. Write JSON
   output only when requested; leave v1 page generation untouched.
4. Add a thin extension command and source diagnostics with unit coverage.
5. Inspect diffs and LF/whitespace locally. Document exact WSL tests, PyRPL
   commands, acceptance coverage and unverified risks in phase-10-progress.md.

Tests are written first, but cannot be executed here per the environment rule.
No red/green or runtime acceptance claim will be made in this checkout.

Reviewer round 1 execution adds syntax-backed unique assignment locations,
arithmetic-only loss classification, folded-rounding/guard regressions and
lossless definition/location aggregation with per-kind totals. Exact PID lines
and a full-PyRPL warning-volume regression are required in the next WSL gate.
CDC/comb-loop analysis and v1/P8 scope remain unchanged.

Reviewer round 2 keeps all seven failed assertions, directly exercises the
pyslang syntax protocol, proves retained mux slices folded into SDFF resets,
and replaces padded-width carry guesses with significant arithmetic bounds.
Only Python/tests/docs change; the next WSL gate must observe all exact PID
locations and reject the spurious line-325 MSB-drop claim.
