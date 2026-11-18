# Phase 4 implementation and review record

Scope: PLAN.md P4 v1, section 9.4 and Decision 20. User supplied the approved
design and isolated worktree; no additional design approval or commits needed.
This report takes precedence over the generic skill plan location. The shared
progress report is reviewer-owned and is not edited here.

Implementation plan:

1. Add pure CLI result/argument, declaration placement and latest-run scheduling
   tests first; implement these without importing vscode.
2. Add the workspace extension adapter, commands, save listener, preview status
   overlay, diagnostics and offline Mermaid registration.
3. Add exact pinned build dependencies, local Mermaid copy step and manual WSL
   acceptance steps. Review the diff and run locally available static checks.

Constraints: no network, npm install, WSL/Python/Yosys execution, commits or edits
outside this worktree. Tests requiring installed npm dependencies are delegated
to the reviewer. Never claim an unobserved pass.

Interface rulings: actual gen CLI has no --json flag; pages is an object keyed
by module. Python owns semantic revisions, dependency invalidation, persisted
failure pages and atomic publication. maxDiagramNodes needs an additive gen CLI
presentation override; it must not enter semantic hashes.

## Delivered

- New `extension/` workspace TypeScript shell, exact pinned direct devDependencies,
  strict tsconfig, compile/test/prepublish scripts and local Mermaid copy step.
- Commands Show Architecture, Generate All, Open Index and Show Output; CodeLens
  above module declarations, including lifetime and escaped identifiers.
- Configured Python/Yosys executables, shell-free literal argv, one-shot JSON
  validation against the actual CLI (including string warnings and pages map),
  stderr forwarding to Output `rtlviz`, and status-bar error item.
- 500 ms save debounce with immediate cancellation. Linux process groups include
  Python and Yosys; replacement work waits for process close. Results and errors
  from superseded work are discarded. Command selection also waits for cancelled
  publishers before recovering persisted pages.
- All five required settings; default maxDiagramNodes is 30. The only shared
  backend edit adds `gen --max-diagram-nodes` and places it in presentation
  config_snapshot, outside the semantic request. Added focused Python CLI tests.
- First-use progress document; selected-page stale/error preview overlays with
  live age, prior revision, saved-file list and old-source-line notes. Python's
  returned primary page is shown on success and on elaboration failure, retaining
  backend-owned failure metadata and prior facts. Diagnostics are cleared for
  saved files and tagged stale for unchanged files; structured current error
  locations use a separate diagnostic collection.
- Markdown-it Mermaid fence registration, local Mermaid preview scripts and
  offline update handling; existing ordinary code fences keep their renderer.
- `extension/MANUAL-ACCEPTANCE.md` provides WSL build, PID copy/CodeLens/save,
  error/recovery, cancellation, offline Mermaid and cross-phase acceptance steps.

## Observed verification

- `npm test --prefix extension`: blocked before compilation at the Mermaid copy
  step because node_modules is absent. No npm install or network access attempted.
  The normal TypeScript/Mocha suite has **not** been verified here.
- Executed the same 15 pure test cases using repository-local scratch harness
  `.rtlviz/p4-pure-check.cjs`, Node 24's built-in TypeScript transform and
  `node:test` describe/it adapters: **15 passed, 0 failed**. This is a supplemental
  logic check, not a TypeScript typecheck or Mocha verification. The harness is
  ignored scratch, not a new build dependency.
- Node's TypeScript transform parsed every extension source/test file; manifest
  JSON and exact dependency pins checked. `node --check` passed for both preview
  and copy scripts. `git diff --check` passed.
- Python tests, WSL subprocess groups, VS Code preview integration and the PID
  five-second performance target were not executable in this sandbox.

## Remaining reviewer gates and limits

Run from the primary WSL repo after merging (source the approved OSS CAD Suite):

```bash
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests
cd extension
npm install
npm run compile
npm test
```

No lockfile is fabricated without dependency resolution; the reviewer must retain
the resulting package-lock.json, then use npm ci for reproducible later builds.
The generated Mermaid bundle/license are intentionally build outputs; they are
not present until dependencies are installed and compile/copy runs.

Python owns D10 dependency invalidation, sibling freshness, ancestor propagation,
semantic revision hashes and persisted page/index publication. During pending
work this thin shell overlays only the selected page and reports current_revision
as pending. It does not compute or invent a semantic hash. Verify full D10 backend
checks after merging other phases. An emergency extension watchdog (65 seconds,
outside Python's 60-second module limit) can only show a retained-page error
overlay with attempted revision explicitly unavailable if Python itself hangs;
ordinary backend failures carry actual attempted revision in the generated page.

The current backend emits most warnings as strings and often embeds error
locations only in message text. Strings go to Output; Problems requires located
objects supplied by Python. A future backend can supply them without extension
analysis or message parsing.

Generate All requires root rtlviz.yaml with files/top, because this worktree's
CLI cannot discover a zero-config full workspace. CodeLens works on standalone
files without YAML. The current renderer is P2 inventory-only: maxDiagramNodes
is forwarded now and needs merged P5b diagram verification.

No protected shared documents were edited; no commits were created. Implementation
is ready for the delegated reviewer, with phase acceptance still pending the
normal build/test suite and manual VS Code WSL checks above.

## Reviewer verdict (2026-11-19): automated acceptance PASSED; manual gate pending

Reviewer ran on Windows Node 24: `npm install`, `npm test` (tsc compile + mocha): 15 passing.
Python suite with the extension CLI tests: passing in primary WSL (90 passed after P3 merge;
one P4 test was adjusted to create its input file because P3 indexes inputs before generation).
The PLAN acceptance (CodeLens on PID opens the page, save refreshes, Yosys error reaches the
Output channel and status bar) requires a human in VS Code WSL: extension/MANUAL-ACCEPTANCE.md.
