# Phase 4 acceptance in VS Code WSL

These steps require the reviewer to run the build; no npm packages were installed
by the implementation agent. Use the primary Linux checkout after merging this
worktree. Run from `/home/siddhartha/rtlviz`, not `/mnt/c`.

## Build and automated verification

```bash
cd /home/siddhartha/rtlviz
source ~/tools/oss-cad-suite-20261106/environment
.venv/bin/python -m pytest backend/tests
cd extension
npm install
npm run compile
npm test
test -s media/mermaid.min.js
test -s media/mermaid.LICENSE
```

All direct devDependency versions are exact. There is deliberately no invented
lockfile: the sandbox cannot resolve packages. After the reviewer creates and
retains `package-lock.json`, subsequent builds should use `npm ci`.
The compile/prepublish step copies Mermaid from the installed package; the
resulting extension is offline and needs no other Mermaid extension.

Check the presentation override against the real CLI:

```bash
cd /home/siddhartha/rtlviz
.venv/bin/python -m rtlviz gen examples/tiny/two_stage.sv --module two_stage \
  --out .rtlviz/p4-smoke --max-diagram-nodes 30 --timeout 60
```

Expect exactly one stdout JSON object: `status: "ok"`, an absolute `primary`,
`pages` as an object mapping module names to paths, revision and stale metadata.
With `--max-diagram-nodes 0`, expect a config error JSON object and exit code 1.
Do not pass `--json`; that flag does not exist in this CLI.

## Launch the remote Extension Development Host

1. Ensure the backend is already installed in the WSL venv (`.venv/bin/python -m
   rtlviz --help` must work from a workspace directory). Ensure `yosys` and the
   slang plugin are available in the sourced environment.
2. From that WSL terminal run:

   ```bash
   code --new-window --extensionDevelopmentPath=/home/siddhartha/rtlviz/extension \
     /home/siddhartha/rtlviz
   ```

3. Confirm the new window says WSL in its remote indicator. In **Developer: Show
   Running Extensions**, confirm rtlviz runs in the remote workspace host.
4. In that window's workspace settings set `rtlviz.pythonPath` to
   `/home/siddhartha/rtlviz/.venv/bin/python`, `rtlviz.yosysPath` to the absolute
   executable printed by `command -v yosys`, `rtlviz.outputDir` to
   `.rtlviz/p4-manual`, `rtlviz.autoGenerateOnSave` to `true`, and
   `rtlviz.maxDiagramNodes` to `30`. Use absolute remote paths, not `~` or a
   command with embedded arguments.

## PID CodeLens and save refresh

Use a standalone copy so the error exercises do not modify upstream RTL:

```bash
cd /home/siddhartha/rtlviz
mkdir -p .rtlviz/p4-fixture
cp examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v \
  .rtlviz/p4-fixture/red_pitaya_pid_block.v
```

If the local PyRPL checkout has a different root, locate the stock file with
`rg --files examples/pyrpl_src | rg '(^|/)red_pitaya_pid_block.v$'` and copy that
file instead. Do not edit the source checkout. Open the **fixture directory** in
the development window as the workspace (File → Open Folder). This avoids a
workspace-root `rtlviz.yaml` overriding the standalone file list. Reapply the
settings above in that folder; use an output directory inside the repository,
for example `/home/siddhartha/rtlviz/.rtlviz/p4-manual`.

1. Open the copied PID file. Confirm **Show architecture** appears above its
   `module` declaration. Click it. First use shows **Analysis in progress**, then
   the generated Markdown preview opens beside the RTL. Check the module name,
   ports, source links and standalone provenance against the source.
2. Record regeneration time for PID (target 5 seconds; do not confuse this with
   the 60-second module timeout). Confirm Output → **rtlviz** shows the invocation
   with `-m rtlviz gen`, `--module red_pitaya_pid_block`, and no `--json`.
3. Save a valid RTL edit that changes an inventory fact. During generation, the
   old page must remain visible with its prior revision, changed-file list and
   stale banner. Changed-file source links must say **line refs from ...; file
   changed**. After success the page refreshes and the overlay disappears.
4. Save twice less than 500 ms apart. Confirm only the final save starts a run.
   Save while a run is active. Confirm the old process is terminated immediately,
   the replacement waits for exit, and only the replacement updates the preview.
5. Invoke **rtlviz: Open Index** and check its module links. For **rtlviz: Generate
   All**, use a workspace with a valid root `rtlviz.yaml` containing `files` and
   `top`; this command uses the configured full design rather than selecting a
   standalone module. Without that config it must show an actionable error.

## Error, retained result and recovery

1. After successful PID generation, introduce a syntax error in the **copy** and
   save. Expect the preview to keep the previous facts beneath Python's failure
   banner with attempted revision and located error. Output → **rtlviz** opens
   with stderr/error details and an **rtlviz** error status-bar item appears.
   Clicking the item opens the same Output channel.
2. Check Problems: old warnings for changed files disappear; unchanged-file
   warnings are marked `(stale)`. Located JSON errors, when supplied by Python,
   appear in a separate current-elaboration diagnostic collection. The present
   backend often includes the location only in its error message; verify that
   location is visible in the page/Output.
3. Fix and save. Expect fresh facts, no failure banner and the status-bar error
   item hidden. Set `rtlviz.yosysPath` to an invalid executable to exercise a
   tool-launch failure, then restore it and verify recovery.
4. Use a new empty output directory and introduce a first-use syntax error.
   Expect only the error, `based_on_revision: null`, and no invented old facts.
5. Test a deliberately slow/hung tool. Python's module timeout should produce a
   failed page preserving previous results. The extension's 65-second emergency
   watchdog also bounds lock/render hangs; if forced to kill Python, its preview
   overlay explicitly says attempted revision is unavailable rather than
   inventing a semantic hash. Confirm no Yosys process remains after cancellation.

## Offline Mermaid

Open a Markdown file with a `mermaid` fence, for example `graph LR; A-->B`.
Disable other Mermaid extensions and disconnect networking. Preview it: the
diagram must render from the bundled scripts, including after editing the fence.
Other fenced code blocks must keep the normal Markdown rendering.

## Cross-phase verification

Python remains responsible for dependency-specific child/ancestor invalidation,
fresh siblings, persisted index status, semantic hash categories and atomic
publication. Run the backend D10 regression checks after merge. While a request
is pending, the extension overlays the selected page; it does not reimplement
dependency analysis, fabricate a pending semantic hash or rewrite fact bodies.
Persisted failure pages are rendered by Python. Verify merged P3/P5b behavior
with `maxDiagramNodes`, since this worktree's renderer is still the P2 inventory
renderer and therefore contains no diagrams to split.
