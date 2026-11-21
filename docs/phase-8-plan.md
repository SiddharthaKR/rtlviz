# P8 implementation plan

Authority: PLAN.md Decision 20, sections 6, 8.5, 9, 10 and Phase 8;
the user's detailed P8 request supplies the implementation scope. Work in the
Windows mirror, without commits, installations, upstream edits or WSL execution.

1. Write self-contained decode, hierarchy, driver, publication and CLI tests.
   Runtime RED/GREEN is deferred to the WSL reviewer as explicitly instructed.
2. Add conservative IR-only decode matching: address constraints, mux branches,
   direct write-data slices, strobe conjunctions, readback, reset evidence.
   Preserve masks/aliases and disclose unresolved controls rather than guessing.
3. Compose instance addresses using actual address wiring and enable decodes.
   Keep local results separate from absolute-address evidence and split boundaries.
4. Parse driver declarations with AST only; compare evidenced addresses and bit
   fields; retain unresolved declarations and ambiguous/conflicting candidates.
5. Add opt-in v2 config/CLI and generated module/design pages using existing
   inventory generation and GEN-region preservation. Do not alter default v1 output.
6. Review diffs, line endings and forbidden files; write criterion-by-criterion
   progress report with exact WSL commands and explicit verification limits.

Interfaces: matcher consumes normalized Module dictionaries from graph.module_record;
composition consumes Design dictionaries; publication consumes an additive report.
The register-map semantic fingerprint includes IR revision, matcher implementation,
driver file contents and semantic settings, excluding output paths/presentation.

Review focus: negative mux branches, partial decode/aliases, duplicate addresses,
unknown/derived write data, AXI registered addresses, hierarchy fanout and split
blackboxes; no successful match may depend solely on a name or a sampled value.
