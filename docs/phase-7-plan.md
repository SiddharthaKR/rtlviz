# Phase P7 implementation plan

Goal: v1 path, cone and load pages using accepted IR, summary timing and CLI publication.
Spec: PLAN.md Decision 20, Phase 7, sections 6/8/9/10; user P7 instructions.

Constraints: no upstream RTL changes, prohibited Yosys passes, v2 refinement,
installations, commits or protected-document edits. Runtime verification belongs
to the WSL reviewer; tests are written first but cannot be executed here.

- [x] Add tests for timing agreement, hierarchy/internal endpoints, cuts,
  deterministic bounded diagrams, cache reuse/invalidation, errors and CLI config.
- [x] Share gen's preparation and fresh inventory cache; persist P5a shared
  analysis separately from presentation. Use summary edges across hierarchy;
  expand only the hierarchy needed to resolve explicitly qualified endpoints.
- [x] Render deterministic query pages with P5b timing tables and Mermaid helpers,
  full node/register evidence, source links and explicit cut disclosures.
- [x] Add thin extension commands, backend-derived port quick picks and Mocha tests.
- [x] Review the diff, check whitespace/LF, write the acceptance report and exact
  WSL commands. Do not claim runtime acceptance.

Checkboxes record implementation/static review only. All runtime gates remain
pending; commands and unobserved checks are in docs/phase-7-progress.md.

Review focus: reset/clock exclusion, constants and aliases, repeated instances
with different clocks, cut-only dependencies, stale/changed sources, signal names
containing hierarchy punctuation, presentation-only changes and cancelled picks.

Execution: inline as requested; Claude's phase gate remains external. User rules
override skill suggestions to commit, create worktrees or run unavailable tools.
