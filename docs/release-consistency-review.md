# Release consistency review

Decision 20 governs the release split. v1 is M1 visual core in the order P1, P2, P3, P5a, P4, P5b, P7 and P13. v2 adds M2 agent support, M3 scale and the deferred Decision 20 features. Decisions 21 and 22 govern frontend selection and configured splits.

| Area | Correction |
| --- | --- |
| Setup and Phase 1 | Set Ubuntu WSL as the development and acceptance environment. Use the approved whole-design frontend policy and explicit PyRPL split. Keep separate child analysis and parent timing cuts. |
| Phase dependencies | Separate P5a timing from P5b rendering. Make P7 use the v1 analysis rather than requiring P6. Keep deep queries, background refinement and agent tools in v2. |
| Analysis and IR | Scope indexed conditions, alias contradictions, loop lengths, clock groups, full parent binding, per-fact completeness and scope coexistence to v2. Spell out unindexed gates, module-local constant pruning, a per-module timeout, clock-port binding and page status for v1. |
| Timing boundaries | Preserve modeled bypass facts and withhold overall timing across unmodeled memory, CDC, blackbox or split routes. Keep supported memory read-port depth and explicit downstream register depth. |
| Config and goldens | Separate the v1 PyRPL config from v2 examples. Classify settings without applying deferred ones. Move indexed, recurrence-metadata, inherited-scope and parent-binding assertions out of v1 goldens. Preserve separate v1 module-local and standalone checks. |

The plan audit leaves the existing design questions in section 12 open. The mixed fixed/unknown timing label after an enabled register also remains a v2 specification question in section 8.3. The release boundary needs no new Phase 1 decision. Phase 1 runtime acceptance and its evidence are tracked in [the Phase 1 progress report](phase-1-progress.md).

Coordinator review: §9.10 now explicitly distinguishes the configured Verilog-primary/slang-child acceptance gate from the supplemental primary-slang/auto tests. Both failures remain in the broad suite as P1-KI-01. No Phase 2 work began.
