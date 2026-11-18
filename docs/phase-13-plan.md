# Phase 13 implementation plan

Implement PLAN.md P13 under Decision 20's v1 limits. The user has authorized
implementation in this existing worktree and assigned WSL execution/review to
Claude. No commits, network, Python, Yosys, or WSL execution in this sandbox.

1. Add parser tests first for Yosys FSM information and KISS2, including reset,
   wildcard transition conditions, malformed tables and unreachable states.
2. Add a separate-process FSM worker reading the immutable frontend JSON. Save
   pre-extraction and extracted JSON only in repository-local temporary storage.
   Interpret emitted control conditions using the worker's netlist, never RTL
   regular expressions or guessed connections.
3. Recognize conservative counter dwell patterns; retain symbolic loads and
   unsupported/unbounded timing explicitly. Report output dependencies and
   dedicated event timing, separate from general path analysis.
4. Register `fsm` and optional `gen --fsm`; render an additive GEN region without
   changing the Phase 2 IR dataclasses. Preserve split frontend provenance.
5. Add golden/integration checks, inspect diff and whitespace locally, and write
   docs/phase-13-progress.md with exact WSL checks still required.

Review focus: Yosys version formatting, slang enum attributes, counter enable and
reset polarity, ambiguous event routes, and preservation of immutable input JSON.
All executable checks remain pending until the delegated WSL reviewer runs them.
