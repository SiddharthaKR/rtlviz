# P14 implementation plan

Use the accepted P3 semantic digest/config categories and P5a/P7 analyzer cache;
introduce the missing five-field ResultIdentity without changing v1 IR. Persist
one snapshot per selected instance identity, plus a locked index of identities
and optional git commit provenance. Git HEAD is eligible as a baseline only
when the snapshot's source manifest matches that commit, including dirty-tree
protection. Never elaborate historical RTL or modify upstream sources.

1. Write comparator/identity/storage tests before implementation: scope refusal,
   completeness, own-revision freshness, refinement, missing facts, and scope
   coexistence. Runtime red/green checks are deferred to WSL by user instruction.
2. Add plain Python snapshot extraction and diff functions. Normalize stable
   semantic values, excluding frontend cell IDs, bit IDs, source lines and
   presentation fields. Use real instance paths and existing clock binding;
   disclose unsupported parent feasibility rather than manufacture conclusions.
3. Add atomic snapshot/index storage, optional local git metadata, explicit
   snapshot and HEAD selection, one-object JSON CLI with human lines inside it.
4. Integrate snapshot publication on generation and opt-in `gen --facts-diff`
   page sections. Keep shared CLI/render changes additive and configuration
   unchanged. Write pipeline-temp-copy, CLI, page and optional PyRPL tests.
5. Inspect diffs, LF and protected files; report exact WSL reviewer commands and
   unobserved runtime acceptance in docs/phase-14-progress.md. Do not commit.
