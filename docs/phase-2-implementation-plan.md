# Phase 2 implementation plan

Spec: `phase-2-contract.md`, PLAN.md Decisions 20–22 and sections 6, 9, 11.
The user authorized direct implementation in this Windows checkout, no commits.

1. Implement serializable inventory dataclasses in `ir.py`, Yosys-only register
   extraction in `regs.py`, and `load_design` in `loader.py`. Preserve every Q
   bit, exact module keys, original source locations, and separate split children.
   Validate with the unchanged `test_loader.py`.
2. Implement `render_design` in `render.py`, consuming serialized IR only.
   Preserve manual bytes and other prose, deterministic paths/ordering, escaped
   tables, encoded relative links, status and split provenance. Validate with
   unchanged `test_render.py`.
3. Add `generate.py` and `gen` CLI orchestration, keeping existing `elaborate`.
   Retain previous facts on failure, invalidate changed modules and ancestors,
   retain unrelated fresh siblings. Validate with unchanged `test_generate.py`.
4. Run all backend tests in WSL, generate PID and two_stage inventory pages under
   `docs/verification/phase2/`, verify repeat bytes and inspect source links.
   Stop for human review before Phase 3.

Review focus: split source restoration; partial/ascending Q aliases; missing
source locations; include/config changes on failed elaboration; manual CRLF
preservation. No dependency additions or changes to the frontend recipe.

Execution record: initial full-suite invocation could not start WSL:
`Wsl/Service/E_ACCESSDENIED`. The user explicitly permits implementation when
WSL is unavailable. Runtime verification and page generation remain pending;
no Python or Yosys is run on Windows as a substitute.
