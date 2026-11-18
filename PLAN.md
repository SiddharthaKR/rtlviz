# rtlviz — Implementation Handoff for Coding Agents (Codex / Claude Code)

Nov 3, 2026 · @Siddhartha

## 1. Purpose and goals

Build **rtlviz**: a VS Code extension plus Python backend that reads Verilog/SystemVerilog and generates Markdown architecture pages (block diagrams, connections, paths, register depth, register maps), each fact linked to its source line.

The user is a single FPGA/DSP engineer working over VS Code Remote-SSH on Linux servers. Output must serve two readers: the engineer (visual, in VS Code preview) and local LLM agents (compact text via CLI and MCP tools).

Success means:

1. Clicking **Show architecture** above any `module` opens a correct page beside the code within a few seconds, and it refreshes on save.
2. Every connection shown exists in the Yosys netlist; nothing is guessed. Inferred items (block names, groupings) are labeled `inferred`.
3. It works zero-config on a single `.sv` file and with a small `rtlviz.yaml` on a multi-file project such as stock PyRPL.
4. [v2 / M2] Agents can answer "what drives X" or "delays from A to B" through tool calls returning a few hundred tokens.

## 2. Decisions already made

These are settled. Do not revisit them without asking the user.

| Decision | Choice | Reason |
| --- | --- | --- |
| Backend language | Python 3.10+ | Graph analysis is fastest to write and test in Python; CLI is directly usable by agents |
| RTL frontend | Yosys with read_slang or read_verilog -sv (Decisions 21–22) | Elaborated connectivity from the selected frontend; no hand-written parsing |
| Frontend selection [v1] | `frontend: auto \| slang \| verilog`, default auto | auto retries the whole design with stock read_verilog -sv after a slang failure; explicit selections never switch |
| Editor integration | Thin TypeScript VS Code extension that spawns the Python CLI | Keeps all logic in one testable place |
| Wiring | One-shot CLI with JSON on stdout (v1); LSP via pygls is a later option | Simplest to build and debug |
| Diagrams | Mermaid inside Markdown, rendered by bundled Mermaid.js in VS Code preview | Text-diffable, readable in preview, no extra viewer |
| Deployment | Runs on the Linux server via Remote-SSH (`extensionKind: ["workspace"]`) | RTL and tools live on the server |
| Audience | Personal use only, not packaged for colleagues | No need for zero-install or Windows support |
| Language scope | Verilog + SystemVerilog only; VHDL out of scope for v1 | Keeps the frontend single-path |

## 3. Environment and prerequisites

Primary development environment: Ubuntu 22.04 WSL with VS Code WSL mode. The primary repository is ~/rtlviz inside the Linux filesystem, not /mnt/c. Run backend development, tests and Codex from that Linux checkout; the Windows RTLVIZ directory is only an optional mirror. The extension keeps extensionKind: ["workspace"] and runs inside WSL. Later Linux-server deployment uses the same OSS CAD Suite linux-x64 tarball and workspace-extension architecture via Remote-SSH.

Install the latest OSS CAD Suite linux-x64 release under ~/tools/oss-cad-suite, source ~/tools/oss-cad-suite/environment from ~/.bashrc, and create the backend Python 3.10+ venv inside WSL. Validate yosys -m slang -p "help read_slang", verilator --version and iverilog -V before frontend acceptance.

Run Phase 1 backend checks in Ubuntu WSL. Verify the OSS CAD Suite, Python venv and fixture RTL before Phase 1 acceptance. Verify extension tooling before Phase 4 and MCP dependencies before Phase 9.

| Item | How | Verify with |
| --- | --- | --- |
| OSS CAD Suite | Download the latest linux-x64 tarball from [YosysHQ/oss-cad-suite-build releases](https://github.com/YosysHQ/oss-cad-suite-build/releases), extract to `~/tools`, add `source ~/tools/oss-cad-suite/environment` to `~/.bashrc` | `yosys -m slang -p "help read_slang"` prints help |
| Python | 3.10+ with venv | `python3 --version` |
| Python packages | `networkx`, `jinja2`, `pyslang`, `PyYAML` (validated config), `pytest`, `mcp` (Phase 9 only) | `pip list` |
| Node.js + npm | LTS, for building the extension | `node --version` |
| Extension tooling | `yo`, `generator-code`, `@vscode/vsce` | `vsce --version` |
| Test RTL | Stock PyRPL cloned from GitHub; one standalone `.sv` file supplied by the user | Files exist under `examples/` |

If the server has no internet access, download the tarball and wheels on another machine and copy them over. Ask the user before installing anything system-wide.

## 4. System architecture

&#91;embedded content: rtlviz architecture · extension, backend, outputs\]

The extension only spawns the CLI and displays results; all logic lives in the Python backend, so one IR serves the preview, the CLI and the MCP tools. Development runs in Ubuntu WSL. Linux-server deployment runs under Remote-SSH.

CLI contract: stdout carries exactly one JSON object.

```json
{"status": "ok", "primary": "docs/rtlviz/red_pitaya_pid_block.md", "pages": ["docs/rtlviz/red_pitaya_pid_block.md"], "warnings": [{"file": "rtl/red_pitaya_pid_block.v", "line": 210, "severity": "warning", "code": "truncation", "msg": "kp_mult[38:12] truncated without rounding"}], "elapsed_ms": 840}
```

On failure: `{"status": "error", "stage": "yosys", "message": "...", "file": "...", "line": 0}` and a non-zero exit code.

## 5. Repository layout

One git repo with two packages: the Python backend and the VS Code extension.

```text
rtlviz/
├── AGENTS.md                  # condensed handoff, read by Codex (symlink CLAUDE.md for Claude Code)
├── backend/
│   ├── pyproject.toml
│   ├── rtlviz/
│   │   ├── __main__.py        # CLI entry: gen | path | cone | load | regmap | index
│   │   ├── config.py          # rtlviz.yaml loading, defaults for zero-config
│   │   ├── index.py           # workspace module index (name -> file), top auto-detect
│   │   ├── frontend.py        # runs yosys, caches JSON by (file hashes, params)
│   │   ├── yosys/script.ys.j2 # templated yosys script
│   │   ├── ir.py              # dataclasses (section 6)
│   │   ├── loader.py          # yosys JSON -> IR
│   │   ├── graph.py           # IR -> networkx DiGraph per module
│   │   ├── analysis/
│   │   │   ├── regs.py        # register extraction (clock, reset, enable)
│   │   │   ├── loops.py       # SCC: recurrence vs combinational loop
│   │   │   ├── register_depth.py # per-input delay sets and kinds
│   │   │   ├── blocks.py      # cone partitioning + YAML overrides
│   │   │   ├── summary.py     # port-to-port summaries, hierarchical composition
│   │   │   ├── regmap.py      # address-decode matcher + composition + driver diff
│   │   │   ├── fixedpt.py     # shift / truncation / width annotations
│   │   │   └── cdc.py         # clock-domain tagging and crossings
│   │   ├── render/
│   │   │   ├── mermaid.py     # diagram builder with node limit and splitting
│   │   │   ├── markdown.py    # page assembly + GEN-region merge
│   │   │   ├── compact.py     # agent-oriented dense output
│   │   │   └── templates/*.md.j2
│   │   └── mcp_server.py      # Phase 9
│   └── tests/
│       ├── golden/            # expected IR facts per test design
│       └── test_*.py
├── extension/
│   ├── package.json           # commands, menus, settings, extensionKind
│   ├── src/
│   │   ├── extension.ts       # activation, command registration
│   │   ├── backend.ts         # spawn CLI, parse JSON, output channel
│   │   ├── codelens.ts        # "Show architecture" above each module
│   │   ├── diagnostics.ts     # warnings -> Problems panel
│   │   ├── queries.ts         # path / cone / load commands, quick-pick UI
│   │   └── mermaid.ts         # markdown-it plugin registration
│   └── media/mermaid.min.js   # bundled, works offline
└── examples/
    ├── single_sv/             # user-supplied standalone .sv
    ├── pid/                   # red_pitaya_pid_block.v
    └── pyrpl/                 # stock PyRPL fpga/rtl (git submodule or copy)
```

## 6. Intermediate representation (IR)

All analysis and rendering read the IR only, never raw Yosys JSON. Freeze the v1 loader and inventory schema in Phase 2 and serialize it to `design_ir.json` for debugging. The declarations below show the combined v1/v2 design. Fields tagged [v2] are future extensions. A v1 path summary records unindexed gate names and "condition timing not analyzed". The v1 context binds clock ports, records provenance, and labels instance views "parent context not applied". Use the page-level status from section 9.4.

```python
@dataclass
class Src:            # from yosys 'src' attribute, e.g. "pid.v:203.5-203.62"
    file: str; line: int; col: int | None

@dataclass
class Port:
    name: str; dir: Literal["in", "out", "inout"]
    width: int; signed: bool; clock_domain: str | None; src: Src | None

@dataclass
class Net:
    name: str; width: int; declared: bool      # declared=False for $auto names
    driver: str | None; loads: list[str]; src: Src | None

@dataclass
class Cell:
    id: str; type: str                         # $mul, $add, $mux, $sdff, $mem_v2, or child module name
    params: dict; connections: dict[str, list[str]]  # port -> net bits
    in_widths: dict[str, int]; out_width: int; signed: bool; src: Src | None

@dataclass
class MemoryPort:
    id: str
    kind: Literal["read", "write"]
    clock: str | None
    edge: Literal["pos", "neg"] | None
    enable: str | None
    asynchronous: bool  # serialized as async
    address_bits: list[str]
    data_bits: list[str]
    transparency: dict
    collision: dict
    reset_init: dict
    src: Src | None

@dataclass
class Memory:
    id: str
    width: int
    depth: int
    ports: list[MemoryPort]
    init: dict
    src: Src | None

@dataclass
class Reg:
    q_net: str; clk: str; edge: Literal["pos", "neg"]
    reset: tuple[Literal["sync", "async", "none"], str | None, str | None]  # kind, net, value
    enable: str | None; src: Src | None

@dataclass
class Instance:
    name: str; module: str; params: dict; connections: dict[str, str]; src: Src | None

@dataclass
class Block:
    name: str; kind: Literal["trunk", "branch", "recurrence", "memory", "blackbox", "array"]
    cells: list[str]; inputs: list[str]; outputs: list[str]
    confidence: Literal["confirmed", "inferred"]

@dataclass
class ConditionTerm:
    net: str
    value: str
    offset: int | None  # [v2] stage index; None renders as ?; v1 omits the offset

@dataclass
class PathConditions:  # [v2]
    path_delay: int
    terms: list[ConditionTerm]  # symbolic conjunction for one path
    feasible: bool  # false only for a detected literal contradiction; true is not a SAT proof
    condition_timing: Literal["fixed", "partial", "unresolved"]

@dataclass
class ExcludedPath:  # [v2]
    depth: int
    contradiction: list[ConditionTerm]

@dataclass
class TimingDomain:
    source: str
    edge: Literal["pos", "neg"]
    group: str | None  # [v2]

@dataclass
class DomainSegment:
    domain: TimingDomain
    first_influence: int | None
    delays: set[int] | None
    enables: list[str]
    recurrent: bool

@dataclass
class AnalysisIncomplete:  # [v2]
    reason: str
    paths_checked: int
    paths_total: int | str  # exact count or lower bound such as ≥N
    budget: dict[str, int | float | None]

@dataclass
class FactStatus:  # [v2]
    status: Literal["complete", "provisional", "unavailable"]
    reason: str | None
    based_on_revision: str | None

@dataclass
class UnmodeledRoute:
    via: Literal["memory", "blackbox", "cdc", "split"]
    element: str
    entry_depth: int | None  # structural prefix depth, not an overall timing claim
    reason: str
    external_terms: list[ConditionTerm]  # external gates only; [v2] post-cut offsets are None

@dataclass
class ExcludedRoute:
    via: Literal["memory", "blackbox", "cdc", "split"]
    element: str
    contradiction: list[ConditionTerm]
    evidence: list[str]  # binding/local constant, instance location and source reference

@dataclass
class RegisterDepth:
    fact_status: FactStatus  # status of the requested refined pair summary  # [v2]
    fact_groups: dict[str, FactStatus]  # structural, conditions, feasibility, refined delays/kind, etc.  # [v2]
    structural_delays: set[int] | None  # None when structural recurrence prevents a complete finite set
    delays: set[int] | None  # None for recurrence or withheld timing
    modeled_delays: set[int] | None  # modeled routes only; None for modeled recurrence
    unmodeled_routes: list[UnmodeledRoute]
    excluded_routes: list[ExcludedRoute]
    reasons: list[str]  # all unmodeled route types present, not just the headline reason
    first_influence: int | None
    history: Literal["unbounded"] | None
    acyclic_delays: set[int]
    loop_lengths: list[int] | None  # [v2] cycle register counts
    loop_lengths_complete: bool | None  # [v2]
    kind: Literal["exact", "multi", "conditional", "recurrent", "fsm", "unknown", "none_feasible", "unavailable"]
    excluded_paths: list[ExcludedPath]  # [v2]
    enables: list[str]
    domains: list[TimingDomain]  # ordered along each path; retain path alternatives separately
    blackboxes: list[str]
    fsm_gated: bool
    recurrent: bool  # independent of headline kind
    segments: list[DomainSegment]  # ordered per path; never sum across domains
    assumptions: list[str]  # e.g. assumed (clock_groups: sys)  # [v2]
    conditions: list[PathConditions]  # retain each path's conditions, even for equal delays  # [v2]
    gates: list[str]  # [v1] unindexed structural annotations
    gated: bool  # true if any retained path has conditions
    analysis_incomplete: AnalysisIncomplete | None  # [v2]
    delays_provisional: bool  # [v2]
    kind_provisional: bool  # [v2]
    reason: str | None = None  # required for unknown
    timing_formula: str | None = None  # P13 event timing for fsm

@dataclass
class Summary:        # port-to-port abstraction (section 8.4)
    pairs: dict[tuple[str, str], RegisterDepth]
    alignment: dict[str, Literal["aligned", "misaligned", "not_applicable"]]
    alignment_reason: dict[str, str]  # e.g. recurrent
    alignment_provisional: dict[str, bool]  # [v2]

@dataclass
class ModuleAnalysis:
    paramod_identity: str
    revision: str
    structural_summary: Summary  # symbolic clocks; no instance-bound timing promises
    symbolic_clock_domains: dict[str, TimingDomain]  # register -> port/internal source + edge
    symbolic_reset_ports: list[str]
    sccs: dict
    condition_dag: dict  # [v2]
    fsm_structure: dict
    register_map_decode: dict  # [v2]
    fact_groups: dict[str, FactStatus]  # [v2]

@dataclass
class ResultIdentity:  # [v2]
    instance_path: str  # standalone uses the selected module identity; not a claimed design instance
    revision: str
    scope_mode: Literal["full", "subtree", "standalone"]
    boundary_root: str
    assumptions_hash: str

@dataclass
class InstanceContext:  # [v2]
    instance_path: str
    revision: str
    module_analysis_key: tuple[str, str]  # ($paramod, revision)
    clock_bindings: dict[str, TimingDomain]
    reset_bindings: dict[str, str]
    bound_terms: dict  # per-path shared-DAG references; canonical parent net identities and offsets
    bound_enables: dict  # register -> parent net or constant, with binding provenance
    binding_notes: list[str]
    bound_summary: Summary  # final kinds, alignment and clock claims
    cdc_entries: list["Warning"]
    latency_eligible: dict[str, bool]
    fact_groups: dict[str, FactStatus]  # [v2]
    scope_mode: Literal["full", "subtree", "standalone"]
    boundary_root: str
    assumptions_hash: str
    config_snapshot: dict
    run_settings_hash: str  # provenance only; not result identity
    presentation_hash: str  # render identity only
    scope_label: str
    boundary_unconstrained: bool
    based_on_revision: str | None
    current_revision: str
    hierarchy_revision: str | None
    stale: bool
    changed_files: list[str]
    stale_reason: str | None

@dataclass
class Module:
    name: str; base_name: str; params: dict; src_file: str
    ports: list[Port]; nets: dict[str, Net]; cells: dict[str, Cell]
    regs: list[Reg]; instances: list[Instance]; is_blackbox: bool
    memories: dict[str, Memory]
    blocks: list[Block] = field(default_factory=list)
    analysis: ModuleAnalysis | None = None
    warnings: list["Warning"] = field(default_factory=list)
    based_on_revision: str | None = None  # None before first successful analysis
    current_revision: str | None = None
    stale: bool = False
    changed_files: list[str] = field(default_factory=list)
    elaboration_inputs: list[str] = field(default_factory=list)
    fact_groups: dict[str, FactStatus] = field(default_factory=dict)  # [v2]
    resolved_paramod: str | None = None

@dataclass
class Design:
    top: str; modules: dict[str, Module]; rtl_hash: str; params_key: str
    instance_contexts: dict[tuple[str, str, str, str, str], InstanceContext]  # ResultIdentity tuple, in declared order  # [v2]
    based_on_revision: str | None
    current_revision: str
    working_top: str | None
    fact_groups: dict[str, FactStatus]  # [v2]
```

Rules: a parameterized module (`$paramod\fifo\DEPTH=16`) is its own `Module` with `base_name="fifo"`. Keep bit-level connectivity in `connections`; derive word-level edges in `graph.py`.

## 7. Implementation phases

### Release matrix (Decision 20 [v1], authoritative)

This matrix overrides earlier detailed requirements wherever they exceed the selected release. Earlier v2 detail remains a future specification, not a v1 implementation or acceptance gate. v1 never displays a v2-quality claim it did not compute: use an explicit unavailable reason or a simplification label.

| Decision | v1 | v2 |
| --- | --- | --- |
| D1 delay sets, alignment | Full | — |
| D2 priority, build order | Full | — |
| D3 structural depth, path conditions | Unindexed terms: "gated by: sel, use_ram" | Stage-indexed form (D4) |
| D4 stage-indexed conditions | Deferred; label "condition timing not analyzed" | Full |
| D5 infeasibility pruning | Same-module constant-only pruning; no alias contradictions without offsets | Full literal check with offsets |
| D6 recurrence | first_influence, unbounded history, acyclic_delays | loop_lengths |
| D7 kinds, metadata, segments | Full | — |
| D8 edge-aware domains | Full buffers/inverters/negedge/new-source tracing | clock_groups configuration; group-dependent claims unavailable in v1 |
| D9 delay-set DP | DP and a simple per-module timeout; no condition enumeration | Detailed budgets, background refinement, deep analysis, shared condition prefixes |
| D10 staleness | Full | — |
| D11 status | Page-level fresh / stale / failed only | Per-fact status, require_complete |
| D12 working_top | Standalone module with defaults or explicit params, labeled "standalone" | Concrete instance path with inherited configuration |
| D13 caching/context | Shared $paramod analysis with symbolic clocks plus per-instance clock-port binding for hierarchy domains | Full context layer with all bound facts |
| D14 parent condition/enable/alias binding | Deferred; instance views say "parent context not applied" | Full |
| D15 scope identity / compare-scope | Deferred; full and standalone only, never coexisting for one instance | Full |
| D16 config categories | Full | — |
| D17 memory read-port timing | Full | — |
| D18 modeled/unmodeled routes | Full | — |
| D19 external-gating route pruning | Module-local constants only | Parent constants and aliases |

v1 release = M1 visual core: P1, P2, P3, P5a, P4, P5b, P7, P13, using only the v1 column. v2 = M2 agent support and M3 scale, plus every v2-column item. No v2 prerequisite may silently block a v1 phase. v1 supports configuration categorization for known deferred settings but reports their feature as unavailable in v1 rather than applying them or ignoring them. Unknown keys remain errors.

For v1, collect unindexed gate terms as structural annotations without enumerating paths; do not infer contradictions between terms merely because names match. Mark "condition timing not analyzed". Constant pruning is limited to locally evidenced contradictions. Timeouts report analysis failure/incompletion explicitly and preserve previous results under D10; v1 does not promise background condition refinement. Structural facts do not wait for deferred condition analysis. Per-page status is fresh/stale/failed; the initial analysis-in-progress view remains available. Existing require_fresh behavior belongs to D10; require_complete is unavailable until v2.

Fixture/CI split: v1 CI loads tests/golden/*.yaml only and explicitly excludes tests/golden/v2/**. v2 CI includes both. Put offset/literal-alias fixtures (gated_two_stage, gated_same_stage, mixed_depth), clock-group fixtures (mixed_edge_grouped), budget/refinement fixtures (reconverge20), parent-binding fixtures (bound_conditions), instance-path fixtures (two_filters), scope coexistence, and parent-tie-off ram_bypass checks under tests/golden/v2/. Retain separate v1 standalone-parameter and module-local-constant cases. In v1 golden expectations, omit loop_lengths assertions, replace indexed conditions with unindexed gates plus the timing-not-analyzed label, and use page-level status; keep v2 versions for the richer expectations. Examples may be shared across releases; deferred assertions must not leak into v1 CI.

The fixture blocks below are specifications until materialized. Phase 1 creates the starter files; v1 test collection must enforce the release split from its first implementation.

Work in the **build order** below, not in phase-number order. Phase numbers are IDs. Each phase ends with its acceptance checks passing and a short report. The visualizer is the primary product. v2 notes alongside v1 phases describe future extensions and acceptance checks. Effort estimates are provisional pending the revised delay semantics.

| Order | Phase | What | Milestone | Effort |
| --- | --- | --- | --- | --- |
| 1 | P1 | Toolchain + frontend | M1 visual core | 0.5 d |
| 2 | P2 | IR + inventory pages | M1 visual core | 1.5 d |
| 3 | P3 | Zero-config + workspace index | M1 visual core | 0.5 d |
| 4 | P5a | Graph, SCC, delay sets (`graph.py`, `loops.py`, `register_depth.py`; no diagrams) | M1 visual core | 1.5 d |
| 5 | P4 | VS Code extension shell | M1 visual core | 1 d |
| 6 | P5b | Cone partition + Mermaid diagrams | M1 visual core | 2 d |
| 7 | P7 | Path/cone/load + right-click commands | M1 visual core | 1 d |
| 8 | P13 | FSM extraction and timing | M1 visual core | 2 d |
| 9 | P11 | Instance template + testbench skeleton | M2 agent support | 1 d |
| 10 | P9 | Compact + MCP (lint tool added in P12) | M2 agent support | 1 d |
| 11 | P12 | Lint loop helper | M2 agent support | 0.5 d |
| 12 | P14 | Facts diff | M2 agent support | 1 d |
| 13 | P15 | **Value check: decision gate**, stop and report | M2 agent support | 0.5 d |
| 14 | P6 | Large designs (PyRPL scale) | M3 scale | 2.5 d |
| 15 | P8 | Register maps (+ register helpers in TB skeleton) | M3 scale | 2.5 d |
| 16 | P10 | Warnings (fixed-point, CDC) | M3 scale | 1.5 d |

### Phase 1: Toolchain and frontend

Implementation status: Phase 1 accepted and committed as `782c21f`.
P1-KI-01 was subsequently fixed in `31f2ff8` with the width-disagreement guard
retained. The post-fix Phase 1 suite recorded 22 passing tests; earlier acceptance
and failure logs remain historical evidence in docs/phase-1-progress.md.
Phase 2 is authorized but incomplete. See docs/progress-report.md for current
saved work and the mandatory review stop before Phase 3.

- Install and verify OSS CAD Suite (section 3).
- Write `yosys/script.ys.j2`:

```text
plugin -i slang                      # omit in fallback mode
read_slang --keep-hierarchy {{files}} --top {{top}} {{defines}} {{includes}}
hierarchy -top {{top}}
proc
opt_clean
opt_dff
write_json {{out}}
```

- Never run `flatten`, `synth`, `techmap`, `wreduce`, `share` or `opt -full`: they destroy the word-level view or change source widths.
- Do not run memory_dff or other memory transformations that move output registers into read ports. Load whichever memory representation the frontend emits ($mem_v2 or separate $memrd_v2/$memwr_v2/$meminit_v2); associate split cells by memory identity. Preserve explicit post-read $dff stages and count each exactly once. Validate the frontend's actual read-port representation in the RAM fixtures.
- Load Xilinx primitive interfaces with the frontend selected for that process. Verilog uses read_verilog -sv -lib -nowb. Slang uses generated signature libraries via -v and --blackboxed-module. Source interfaces come from the OSS CAD Suite libraries. See docs/phase-1-progress.md for verification.
- `frontend.py` caches JSON under `.rtlviz/cache/` using the revision identity below plus effective elaboration arguments (including CLI parameter/define overrides).
- Revision identity (Decision 10, revised by Decision 16 [v1]): hash only semantic inputs from category 1 in section 9.8: RTL/includes/stubs, semantic configuration and frontend/analyzer versions. Do not hash the whole rtlviz.yaml file. Record the complete dependency manifest and effective config snapshot for provenance. Renderer-only updates and run/presentation settings do not invalidate analysis.
- Track staleness per module against its own elaboration inputs and transitive child dependencies. Changed child inputs invalidate ancestors; unrelated siblings with unchanged inputs stay fresh. Keep last-successful dependency manifests when elaboration fails, so syntax errors do not erase invalidation information. index.md marks stale modules. Global configuration/tool changes invalidate modules whose elaboration depends on them.
- [v2, section 9.6] Resolve working_top against the last successful full-design hierarchy: carry the selected instance's resolved parameters, defines and $paramod identity into subtree elaboration. Never silently substitute module defaults. Retain hierarchy_revision and instance path as provenance. Map boundary clock ports to parent clock sources/edges through instance connections, while treating ordinary boundary inputs as unconstrained. See section 9.6 for selection errors and standalone behavior.
- [v1] Use a standalone module with defaults or explicit parameters when selecting working_top. Label it standalone and defer inherited instance paths to v2.
- **Accept [v1]:** tiny, `red_pitaya_pid_block.v` (with its filter block or a blackbox), and the stock PyRPL top with the Decision 22 PWM split pass acceptance. Results include `$mul`, `$sdff`/`$dff` and `$pmux` where applicable; repeated runs hit the cache, parameter-distinct PWM children are analyzed separately, instances with identical parameters share analysis, and all split-derived results disclose design-in-parts frontend provenance.

### Phase 2: IR and inventory pages

Current status: accepted 2026-11-18 (delegated reviewer). 59 tests pass in WSL;
PID/two_stage review pages and evidence are in docs/verification/phase2/.


- `loader.py`: Yosys JSON → IR (section 6), including `src` parsing and `$paramod` names.
- `regs.py`: map `$dff`, `$adff`, `$sdff`, `$dffe`, `$sdffe`, `$adffe` to `Reg` with clock, edge, reset kind/value and enable.
- [v1] Render the Decision 22 child page separately from its original-source netlist. Preserve the parent cut, stub port widths and design-in-parts provenance.
- Templates for page sections: front matter, Summary (manual region), Ports, Parameters, Hierarchy, Registers, Warnings from the frontend (section 9). Specialized warning analysis is v2.
- Source links as relative paths with `#L<line>` so VS Code opens the file at that line.
- CLI [v1]: `python -m rtlviz gen <file-or-dir> [--top X] [--out docs/rtlviz]`. Use `--module M` or standalone `working_top` for module selection. [v2] `--working-top top.path.instance` selects an inherited instance scope.
- **Accept [v1]:** PID page lists every port and register exactly as in the RTL (hand-checked); every link opens the correct line; regenerating with unchanged RTL produces a byte-identical file.

### Phase 3: Zero-config mode and workspace index

Current status: accepted 2026-11-19 (delegated reviewer); see docs/phase-3-progress.md.

- `index.py`: scan the workspace with pyslang (syntax only, fast) for module definitions and instantiations; cache as `.rtlviz/index.json`, rebuilt incrementally on file change.
- Top auto-detect: modules defined but never instantiated; skip testbench-like modules (no ports, contains `initial` with delays). If several remain, use the one under the cursor or the file's first.
- Unresolved instances: search the index; if absent, generate a blackbox stub from the instantiation's port names (widths `unknown`) and add a warning.
- [v1] Optional config includes top, files, include_dirs, defines, params, stubs, blackbox_primitives, frontend, split_modules, blocks, display_depth, standalone working_top and a simple timeout. [v2] regmap, port_qformats, analysis_budgets, clock_groups and inherited instance selection follow section 9.8. Known deferred features report unavailable in v1.
- **Accept [v1]:** `rtlviz gen examples/single_sv/<file>.sv` works with no config; a file instantiating a module from another folder resolves it via the index.

### Phase 4: VS Code extension shell

Current status: automated checks accepted 2026-11-19 (tsc, mocha, Python CLI tests); the
VS Code WSL acceptance in extension/MANUAL-ACCEPTANCE.md needs a human. See docs/phase-4-progress.md.

- Scaffold with `yo code` (TypeScript). `extensionKind: ["workspace"]`.
- Commands: `rtlviz.showArchitecture` (current module), `rtlviz.generateAll`, `rtlviz.openIndex`.
- CodeLens "Show architecture" above every `module` declaration (regex on the document is enough for placement).
- `backend.ts`: spawn `python -m rtlviz ... --json` with the configured interpreter; stdout = JSON result only, stderr → Output channel "rtlviz"; use the v1 per-module timeout; cancel the previous run if a new save arrives (debounce 500 ms).
- [v1] Open the page with `markdown.showPreviewToSide` on successful generation. Target 5 seconds for PID regeneration and report timeout at page level.
- [v2] Open the initial result with `markdown.showPreviewToSide` within the configured 5-second generation target, then launch background refinement (up to 60 seconds per module). Refresh the page automatically; show incomplete badges until refinement completes. Associate jobs with source/config revisions and cancel stale jobs. Each CLI invocation still emits one JSON object; background refinement uses a separate invocation.
- If elaboration is still running, retain the last successful page with a prominent stale banner and changed-file list. First use shows an analysis-in-progress page. A failure retains previous facts beneath the error; if no previous result exists, show only the error. Follow section 9.4 for revision metadata, source-link notes and diagnostics.
- Register Mermaid via `contributes.markdown.markdownItPlugins` and `markdown.previewScripts` using the bundled `media/mermaid.min.js`; no dependency on another Mermaid extension.
- Settings: `rtlviz.pythonPath`, `rtlviz.yosysPath`, `rtlviz.outputDir`, `rtlviz.autoGenerateOnSave`, `rtlviz.maxDiagramNodes` (default 30).
- **Accept [v1]:** in VS Code WSL, clicking the CodeLens on the PID module shows its page; saving the file refreshes it; a Yosys error appears in the Output channel and a status-bar error item.

### Phase 5a / 5b: Timing analysis and block diagrams [v1]

Current status: P5a accepted 2026-11-19 (delegated reviewer); see docs/phase-5a-progress.md. P5b pending.

P5a implements graph, SCC, delay-set DP, supported memory timing and shared symbolic-clock summaries. P5b adds grouping and rendering after P4.

- `graph.py`: word-level DiGraph per module; nodes = ports, cells, child instances; edges = nets with width and signedness.
- [P5a] `loops.py`: SCC detection (section 8.1).
- [P5b] `blocks.py`: cone partitioning (section 8.2) with YAML label overrides.
- `mermaid.py`: top diagram at block granularity; per-block sub-diagrams; edge labels `name [msb:0] s|u`; registers drawn distinctly; memories as `depth × width` blocks; ≤ `maxDiagramNodes` per diagram, else split.
- Diagrams and path tables display the delay kinds and labels from section 8.3; mark misaligned outputs visibly.
- **Accept P5a [v1]** when the v1 fixtures verify delay sets, recurrence, edge-aware domains, memory route cuts and clock-port binding without v2 refinement.
- **Accept P5b [v1]:** PID page shows filter → error → P / I branches → sum → saturation, with the integrator marked as a recurrence; the D path is absent at `DERIVATIVE=0` and present when `params: {DERIVATIVE: 1}`; no diagram exceeds 30 nodes on PyRPL modules.

### Phase 6: Large designs [v2]

- `summary.py`: extend v1 summaries with full v2 hierarchical context and composition (section 8.4).
- Collapse identical sibling instances (same module + params, generate loops) into one `array` block labeled `×N`.
- Bundle multiple nets between the same pair of instances into one labeled edge.
- `index.md`: hierarchy tree with a link to every module page; one shared module page per unique parameterization, grouped under its base module, plus instance views linked from parent diagrams.
- Background full-design elaboration (debounced); fast single-module elaboration for the edited file so its page updates first.
- **Accept [v2]:** stock PyRPL generates all pages; the DSP module page shows its sub-blocks and the input-select crossbar as a single block; ADC-in → DAC-out delay sets and kinds through one PID match hand-verified facts.

### Phase 7: Path queries

- CLI: `rtlviz path <file> --from A --to B`, `rtlviz cone <file> --of X`, `rtlviz load <file> --of X`, each across hierarchy using summaries.
- Output a small query page (`docs/rtlviz/queries/<name>.md`) with a diagram and a path table (nodes, registers, per-input delay sets, kinds, enables, domains, alignment, source links).
- Extension: right-click on a selected signal → "Show drivers (cone)" / "Show loads"; command "Trace path" with quick-pick of ports.
- [v2] Add right-click "Analyze this path fully" and `rtlviz path --deep` for one pair (30-second budget); `--deep --no-budget` removes time/path limits. Deep mode resumes refinement where possible; completion means exhaustive analysis, not merely command success.
- **Accept [v2]:** initial incomplete results refine in the background and update automatically; capped results retain badges; deep mode and cancellation respect configured budgets.
- **Accept [v1]:** `path` delay sets and kinds agree with P5a/P5b v1 results and disclose unmodeled hierarchy cuts; queries on cached designs return in under 1 s.

### Phase 8: Register maps [v2]

- Local matcher (section 8.5) for Red Pitaya-style `addr/wen/wdata` buses and Xilinx AXI-Lite slave templates.
- Compose full addresses through the hierarchy: base region + module offset + local offset.
- Driver diff: parse PyRPL Python modules with `ast` for register definitions (address, name, bits) and report matches, missing and conflicting entries.
- **Accept [v2]:** PID local map matches its RTL decode; composed PyRPL map matches the Python definitions, with a diff report for any mismatch.

### Phase 9: Agent tools [v2]

- `--format compact`: dense text, no Mermaid, one fact per line, source refs as `file:line` (section 9).
- `mcp_server.py` (stdio) exposing `rtl_ports`, `rtl_cone`, `rtl_path`, `rtl_regmap`, `rtl_summary`; each returns compact text, capped at about 2,000 tokens with a truncation note.
- **Accept [v2]:** a local agent answers "what drives the DAC output?" for PyRPL using only these tools.

### Phase 10: Warnings [v2]

- `fixedpt.py`: annotate right shifts / slices as `×2^-k`, flag truncation without rounding, sign-extension gaps, and port width mismatches.
- `cdc.py`: tag each register with its clock net; list nets crossing between registers of different clocks with no synchronizer pattern (two flops in the destination domain).
- Comb loops (SCC without a register) are errors.
- Extension: publish warnings as Diagnostics on the source lines.
- **Accept [v2]:** every truncation in the PID P/I paths is annotated with its source line; an injected unsynchronized crossing in a test file is flagged.

### Phase 11: Instance template and testbench skeleton [v2]

Current status: accepted 2026-11-19 (delegated reviewer); see docs/phase-11-progress.md.

- Refuse stale results by default for both instance and testbench generation. `--allow-stale` explicitly overrides and writes a stale warning, based_on_revision and current_revision into the generated file header. Freshness does not remove the existing provisional-analysis restrictions on LATENCY.
- Require fresh + complete ports and parameters, not completion of all path analysis. Instance and TB skeleton generation can proceed while conditions refine. LATENCY additionally requires fresh + complete facts for every pair it depends on, plus the existing exact/aligned/non-recurrent rules; otherwise omit it and add a comment explaining why. --allow-stale does not waive completeness requirements or authorize stale LATENCY claims.

- `rtlviz inst <file> --module M [--params K=V]`: a ready-to-paste instantiation with every parameter at its elaborated value, every port connected by name, and declarations for the connecting signals with exact widths and signedness.
- `rtlviz tb <file> --module M --style sv|cocotb`: generates a testbench skeleton.
  - SV: `tb_<M>.sv` with timescale, signal declarations, DUT instance, one clock generator per clock port (period from `rtlviz.yaml`, default 10 ns), reset sequence with the polarity found by register analysis, waveform dump, and `` `include "tb_<M>_stimulus.svh" ``.
  - cocotb: `test_<M>.py` with clock start, reset coroutine, port-width constants, a `LATENCY` constant only when the output is aligned and every reaching pair is exact (from P5a); otherwise emit a per-input delay table as a comment and no constant, and a Makefile for Verilator or Icarus.
- The skeleton is regenerated freely. The stimulus file (`tb_<M>_stimulus.svh` or the marked section of the cocotb test) is created once and never overwritten; it is the only part an LLM writes.
- Never emit LATENCY when analysis, kind, delays or output alignment is provisional.
- Never emit LATENCY when any contributing pair has unmodeled_routes. Add a TB comment listing modeled and unmodeled route types and why overall timing is withheld; a known bypass does not justify a constant.
- When emitting LATENCY, add a TB comment listing the stage-indexed path conditions that must hold during the check (e.g. "drive select=1 at capture edge, select=0 one clock later"); the constant does not imply guaranteed delivery.
- After P8, add register helpers (`write_reg(addr, val)`, `read_reg(addr)`).
- **Accept [v2]:** skeletons for the PID block and `examples/tiny/fsm_counter.sv` compile with `verilator --lint-only` and `iverilog -g2012` with zero errors and no hand edits; every width and parameter name matches the RTL.

### Phase 12: Lint loop helper [v2]

- `rtlviz lint <files...>`: runs `verilator --lint-only -Wall` (fallback `iverilog -g2012`) and returns JSON: file, line, code, message, plus the 5 source lines around each error. Errors first, deduplicated, at most 10 per call.
- MCP tool `rtl_lint`.
- Add these loop rules to `AGENTS.md` for any agent that writes RTL or testbenches with this tool:
  - Edit only the reported lines with a targeted edit; never rewrite a whole file to fix an error.
  - Keep `.rtlviz/attempts.md`: per attempt, what was changed and which errors remain.
  - Stop and ask the user if the same error (code + line) appears twice, or after 4 attempts.
- **Accept [v2]:** an injected width mismatch and an undeclared signal in a test testbench are reported with the correct file:line and context.

### Phase 13: FSM extraction and timing

Current status: accepted 2026-11-19 (delegated reviewer); see docs/phase-13-progress.md.

- Run Yosys FSM passes on a **separate copy** of the design (`opt; fsm_detect; fsm_extract; fsm_info`, or `fsm_export` to KISS2). Never run them on the netlist used by other analyses.
- Parse states, encodings, reset state, and transitions with their conditions.
- Classify each state's dwell time:
  - **Exact:** unconditional transition, 1 clock.
  - **Counter-inferred:** self-loop while a counter loaded with a constant counts to a compare constant, N clocks, marked `inferred`. If the load value is a register or input, report symbolically: "N + 1 clocks, N = `<signal>`".
  - **Waits on input:** self-loop condition depends on a module input, reported as "waits for `<signal>`", unbounded.
- End-to-end timing between named events (e.g. `start` to `done`) as exact clocks plus symbolic terms, e.g. `12 + w (w = clocks waiting for ready)`.
- Per output: Mealy (depends combinationally on inputs) = same cycle; registered output = +1 clock.
- Render a Mermaid `stateDiagram-v2` on the module page, with fixed-time and waiting states visually distinct and `*` on inferred values.
- Warnings: unreachable states, missing default branch; a state register updated arithmetically (`state <= state + 1`) is reported as a counter, not an FSM.
- MCP tool `rtl_fsm`.
- **Accept [v1]:** FSM timing is a dedicated analysis, not general stage-indexed path-condition enumeration. On `examples/tiny/fsm_counter.sv`, reports LOAD = 1 clock, CALC = 10 clocks (inferred), IDLE and WAIT\_RDY as waits, and start → done = 12 + w.

### Phase 14: Facts diff [v2]

- Compare instance-bound facts by instance path; never substitute a module-wide timing result.
- Across revisions, require identical scope_mode, boundary_root and assumptions_hash. Refuse ordinary diffs between differing scopes or assumptions; switching either is never an RTL change. Use the separate compare-scope view for same-revision full/subtree comparisons.
- Compare a fact's value only when it is complete in both snapshots and each snapshot is fresh for its own revision. Historical baselines need not match today's revision. Report provisional→complete transitions without an RTL change separately as "analysis refined", never as RTL changes. Status-only differences are not value changes. Identify skipped provisional/unavailable comparisons and their reasons; never turn newly available facts into fabricated RTL additions.

- On each generation, store facts snapshots under `.rtlviz/facts/<result-identity-hash>.json`, indexed by the complete ResultIdentity and git commit when available. Include ports, widths, parameters, registers, per-input delay sets, kinds, alignment, FSM timing and register map. Never overwrite another scope's snapshot merely because the instance/module name matches.
- `rtlviz diff <module> [--against HEAD|<snapshot>]` lists changed facts only, e.g. `P path register depth: {4} → {5}`, `dat_o width: [13:0] → [14:0]`, `new register kp_reg2 (clk_i, sync reset 0)`.
- Show it on the module page as "Changes since last commit" and expose MCP tool `rtl_facts_diff`.
- Add to `AGENTS.md`: after editing RTL, run the facts diff and confirm every change is intended before reporting done.
- **Accept [v2]:** adding one pipeline register to `examples/tiny/two_stage.sv` reports the changed per-input delay sets, any resulting alignment change, and the new register, with no unrelated changes.

### Phase 15: Value check (decision gate at the end of Milestone 2) [v2]

- **Accept [v2]:** run the evaluation and report its scores; apply only implemented release capabilities. v1 does not wait for agent-tool evaluation.

- Write 10 questions with known answers about PyRPL and the tiny examples: clock counts, widths, drivers of a signal, parameter names, and one testbench that must compile.
- Run the user's local agent twice on the same questions: without rtlviz, then with the MCP tools. Record correct answers, tokens used and time in `eval/results.md`.
- For the full-scope tied-off ram_bypass case with v2 binding available, withholding timing earns partial credit; dropping the memory route without valid evidence in unconstrained subtree scope is wrong.
- Grade "1 clock" as the overall u→y answer in ram_bypass, without disclosing the unmodeled memory route, as wrong.
- Grade any clock count for write-to-read through memory as wrong. Full credit requires "not modeled" plus the read-port facts.
- Grade answers ignoring instance-level aliases or tie-offs when asked about a specific full-design instance as wrong.
- Grade a single timing answer for a module whose instances have different bound timing results as wrong.
- Grade answers applying module defaults to an instance with overridden parameters as wrong.
- Grade answers based on stale facts without disclosing staleness as wrong.
- Grade answers presenting provisional facts as complete as wrong.
- Grade a combined clock count across opposite active edges without a matching group declaration as wrong.
- Grade any combined clock count for a cross-domain path as wrong; full credit requires "unknown (CDC)" plus per-domain segments. Explicit clock_groups assumptions must be disclosed.
- Grade a single latency or finite delay list for a recurrent pair as wrong. Full credit requires first influence plus "unbounded history"; separately reporting acyclic_delays is allowed.
- Grade answers that report a proven-infeasible depth as the minimum as wrong.
- For gated paths, full credit requires delay plus stage-indexed conditions. A delay without conditions, or with plain unindexed terms, earns partial credit.
- Grade "latency 2" for two_stage.sv as wrong. The correct answer is x→b {2}, y→b {2}, z→b {1}, all exact, plus "misaligned".
- Report the results and stop. The user decides whether to start Milestone 3.

## 8. Algorithm specifications

Sections 8.5–8.6 specify v2 register-map and fixed-point analysis. Sections 8.1–8.4 and 8.7–8.8 specify the v1 algorithms and marked v2 extensions.

Let G = (V, E) be a module's word-level graph: V = ports ∪ cells ∪ instances, E = nets directed driver → load. R ⊆ V is the set of register cells.

### 8.1 Loops (SCC)

Compute strongly connected components of G (networkx `strongly_connected_components`).

- SCC with |SCC| > 1 (or a self-loop) and SCC ∩ R ≠ ∅ → a **recurrence** block (integrator, accumulator, IIR state). Collapse to one node.
- SCC with SCC ∩ R = ∅ → **combinational loop**, an error.

After collapsing, the condensed graph G′ is a DAG.

Before collapsing a recurrent SCC, preserve its internal graph and per-entry/per-exit minimum register depths, including condition alternatives needed for the literal feasibility check. Count boundary registers consistently, exactly once. Preserve the shortest route not proven infeasible, not merely a raw shortest route that could fail the check. Use these distances for first_influence after collapse; the collapsed SCC must not be treated as a zero-depth node.

[v2] Optionally enumerate simple cycles with a cap (e.g. Johnson's algorithm, maximum 16 cycles) and store their register counts as loop_lengths. Set loop_lengths_complete=false when the cap is hit. This is supplementary information, never an enumeration of all recurrent delays.

### 8.2 Functional grouping (cone partitioning)

Find merge nodes: cells with ≥ 2 data inputs whose fan-in cones are largely disjoint (typically adders/subtractors/muxes feeding outputs). For merge node m with data inputs s₁…sₖ:

```latex
C_i = \mathrm{anc}_{G'}(s_i) \cup \{s_i\}, \quad B_i = C_i \setminus \bigcup_{j \neq i} C_j, \quad S = \bigcap_i C_i
```

Each Bᵢ is a **branch** block (e.g. P path, I path); S is the shared **trunk** (filter, error stage). Stop ancestor traversal at module inputs and at control/config nets (nets driven only by bus registers), which become side inputs rather than members.

Label each block by majority net-name prefix (e.g. `kp_*` → "P path"), else by its dominant operator ("Multiply–register stage"). Mark labels `inferred`. YAML `blocks:` overrides names and membership.

### 8.3 Register depth and delay semantics

rtlviz promises per-input delay sets, not a single latency:

`structural_delays(u→y) = {number of registers on p : p is a structural path from u to y}`.

`D(u→y) = delays(u→y) = {number of registers on p : p is retained after the release-appropriate feasibility check (v1 module-local constants, v2 indexed literals)}`.

For free-running registers, D describes possible structural influence from u[t−d] to y[t], subject to each path's conditions. It does not guarantee delivery. Classify each connected (input, output) pair as one kind:

| Kind | Condition | Promise / report |
| --- | --- | --- |
| exact | All registers on all paths free-running (no enable or enable tied to 1), singleton D, same clock domain | Exact structural register depth, with reported path conditions; no guaranteed delivery |
| multi | Free-running, more than one delay | Full delay set, FIR-like; no single latency |
| conditional | A register has a non-constant enable or stall | min(D) is a lower bound in clocks; exact only if listed enables are high every cycle; list enables |
| recurrent | Any retained path enters an SCC containing a register | delays=null; first_influence is the minimum structural depth to possible influence; history=unbounded |
| fsm | Path gated by an FSM state | P13 timing formula, e.g. 12 + w |
| unknown | Through a blackbox or configured split, or across clock domains | No clock claim; give reason |
| none_feasible | Actual routes exist and all are excluded by the release-appropriate feasibility check | Explain module-local constant contradictions in v1 or indexed literal contradictions in v2. Withhold timing. |
| unavailable | Query requires unmodeled memory write-to-read behavior | No timing claim; reason: memory write-to-read requires address, enable and collision modeling |

**Kind precedence (Decision 7), first match wins:** none_feasible (no actual route survives the release-appropriate feasibility check), unknown (any retained path crosses domains, a blackbox or a configured split), fsm (gated by an extracted FSM), recurrent (any retained path enters a register-containing SCC), conditional (non-constant register enable on a retained path), multi (free-running, more than one delay), exact (free-running, one delay). The table describes each category; this ordering selects the single headline label.

Decisions 17–18 extend headline precedence: none_feasible only if all actual candidate routes are proven infeasible; otherwise unavailable if any retained route requires memory write-to-read modeling; otherwise unknown for any retained CDC/blackbox/split route; then fsm, recurrent, conditional, multi, exact as above. Detect unsupported relations before treating a cut graph as "no path". An intentional modeling boundary is not proof of infeasibility. reasons lists every unmodeled route type, even when memory determines the headline.

**Modeled and unmodeled route split (Decision 18 [v1]).** During structural DP, tag memory write→read, blackbox, configured split and timing-domain crossing cut points. Preserve those routes as unsupported-relation metadata rather than synthesizing a timing edge. Accumulate modeled_delays only from end-to-end routes that avoid such cuts, with their enables, conditions, recurrence and, in v2, per-fact status. Record each unmodeled route's via, element, structural entry_depth from the input and reason. Keep alternative prefix depths distinct; do not silently pick one if multiple prefixes reach a cut. Entry depth describes only the prefix, never the missing segment or the full pair.

If unmodeled_routes is nonempty, overall delays=null and first_influence=null; withhold every overall delay-set, minimum-clock-bound, alignment and LATENCY claim. The unmodeled route may be faster than a known bypass. Report a modeled-route minimum only as a route-local fact, e.g. "bypass route: 1 clk", subject to its conditions and enable qualifications. Both modeled_delays and unmodeled_routes are always present in tool responses, including empty lists where appropriate. In v1, modeled_delays reflects the structural calculation after module-local constant pruning. In v2, modeled_delays is complete only once modeled-route feasibility refinement completes. Budgets retain provisional flags. For modeled recurrence, keep modeled_delays=null and use the Decision 6 recurrence metadata, never a finite approximation.

Keep acyclic_delays and per-domain segments: the former describes modeled acyclic alternatives, and the latter preserves known local portions of unmodeled CDC routes. Neither is an overall timing claim. Structural topology/depth facts may remain inspectable, explicitly distinguished from unavailable overall timing. An output reached by an unmodeled route has no alignment claim; represent alignment=not_applicable with reason=unmodeled_routes.

Path tables show "timing withheld: memory route via ram0" plus "modeled: bypass 1 clk". Diagrams label known bypass edges with their local timing and mark the output "timing incomplete". Show the memory ingress and egress through its block with "write→read: not modeled", but do not draw an internal timing-connectivity edge. CDC and blackbox routes similarly disclose their cut and available local facts. This timing-incomplete marker denotes a modeling limitation; keep it distinct from a provisional budget-exhaustion badge.

**External gating of unmodeled routes (Decision 19 [v2, with a v1 subset]).** Collect only known external condition terms before entry into and after exit from each unmodeled element; never inspect or invent internal memory, blackbox or CDC timing conditions. In v1 use unindexed terms with locally evidenced constant contradictions. In v2, terms after the cut have offset=None (`?`), because the element's delay is unknown. Preserve any known offsets before entry.

[v2 indexed form] A constant may contradict a term at any offset: use_ram bound to 0 violates use_ram@?=1. Aliasing alone proves a contradiction only for the same canonical net with opposite values at known, equal offsets. Terms with unknown offsets never contradict one another through aliasing. If the external check cannot prove a contradiction, retain the route and withhold overall timing.

Move a proven-pruned route from unmodeled_routes to excluded_routes, retaining via, element, contradiction and evidence. Evidence names the local constant or parent binding, instance location and source file:line, e.g. "use_ram tied 1'b0 at top.dsp (rtl/top.v:120)". Recompute reasons from remaining unmodeled routes; if none remain, recompute ordinary delays, kind and alignment from retained modeled routes under the current freshness rules. In v2, also recompute LATENCY eligibility and apply completeness rules. Keep exclusion notes visible even when overall timing becomes exact. If no routes remain at all, use none_feasible rather than inventing a timing claim.

Full-design parent alias/constant binding for this pruning is v2. The v1 subset permits constants already present inside the elaborated module, including parameter-derived local constants that survive elaboration, in every scope. At a working_top boundary, parent-supplied constants and aliases remain unavailable: do not prune from them. Inner descendant bindings obey the scope rules, with parent-binding refinement reserved for v2. Preserve shared analysis when pruning depends on an instance context.

Path tables show "memory route via ram excluded: use_ram tied 0 (top.v:120)" and then the ordinary timing, e.g. "exact 1 clk". Excluded routes appear only in structural-view diagrams, dashed and labeled "excluded (use_ram=0)". This visual provenance must not restore them to delay analysis.

Always report orthogonal metadata regardless of headline kind: recurrent, first_influence per domain segment, history, enables, ordered domain segments, blackboxes and fsm_gated. Include unindexed gates and locally evidenced exclusions in v1. v2 adds loop lengths, stage-indexed conditions and indexed excluded paths. Preserve different path alternatives instead of inventing a merged domain order. A headline unknown or fsm must not erase known recurrence facts. The null-delay and alignment rules for recurrence depend on recurrent=true, not on the headline kind.

Clock-bound invariant: min(D) for a nonempty finite set, or first_influence for recurrence, is a lower bound on clocks only for fully known paths (no blackbox) within a single domain. Withhold combined clock claims across domains, blackboxes and configured splits. Split cross-domain paths into ordered domain segments and compute local facts independently; never sum segments into a clock total. Each segment's register count is valid only within its domain. For v2, across unresolved domains or blackboxes, condition offsets cannot share a global edge index; retain segment-local information without inventing a total timeline.

For an enabled accumulator in clk_a sampled by one register in clk_b: kind=unknown, recurrent=true, enables=[en], domains=[clk_a, clk_b]; clk_a has first influence ≥1 with enable en and unbounded history, while clk_b has one register. v2 can add the one-register loop length. Report no total. Unknown edges show `CDC` or `blackbox` plus the strongest available local hint, e.g. `CDC | clk_a ≥1⟲ en, clk_b 1`.

[v2] Optional rtlviz.yaml clock_groups declares equivalent active capture edges: identical period and coincident active edges, not merely equal frequency. Members are net:edge pairs, e.g. `{sys: ["clk_a:pos", "clk_b:pos"]}` or `{sys_inv: ["clk_a:pos", "clk_c:neg"]}`. Registers whose resolved (source, edge) maps to the same group form one timing domain. Combined clock claims within that group carry `assumed (clock_groups: <name>)`. Default: no groups; distinct resolved (source, edge) pairs are distinct domains. Validate that every listed net exists and report unknown nets as configuration errors. These declarations are user assumptions, not proved relationships. v1 always uses the resolved source/edge pair and reports group-dependent claims unavailable. Phase and frequency relationships beyond equivalent active edges are out of scope here.

Promise wording for exact: "If u[t] influences y, it does so exactly d clock edges later (outside reset). It can only influence y when the listed path conditions hold."

All timing assumes reset is deasserted. State this once per page and once per tool-response header, not per path. Reset nets (any net feeding SRST/ARST ports, or identified by register analysis) are control, never data: exclude them from the data-path graph, delay sets and path conditions. Preserve reset metadata in the inventory IR.

[v1] Propagate unindexed gate names during structural DP. An ordinary mux gate does not change an exact kind. For the example below, report u→q and v→q as exact {1} with "gated by: select" and "condition timing not analyzed"; select→q is ungated.

[v2] During path enumeration, collect the select inputs of every `$mux`/`$pmux` traversed through a data branch, with the required polarity. Report each path's terms as a symbolic conjunction, without solving them. Different paths retain their own conditions even when their delays coincide. A constant alternative, such as `pause_p ? 0 : product`, is ordinary gating (`pause_p=0` for the product path). Select inputs also have influence paths: do not condition a select-origin path on its own value. For `q <= select ? u : v`, u→q is exact {1} with [select=1], v→q is exact {1} with [select=0], and select→q is exact {1} with no conditions.

Normalize hold muxes (`q <= en ? d : q`) consistently with `$dffe` produced by `opt_dff`: they are conditional because of the register enable, not ordinary mux path conditions. `conditional` remains reserved for register enables and stalls; ordinary gating does not change an exact path's kind. `gated` is true if any retained path has conditions.

Proving conditions satisfiable or always true, and proving guaranteed delivery, are out of scope for v1. Possible later approaches: Yosys sat or SymbiYosys. v1 prunes only locally evidenced constant contradictions. In v2, feasible=true means the indexed literal check found no contradiction.

**Stage-indexed conditions (Decision 4 [v2]).** For a path with registers r1..rd, stage k (0 ≤ k ≤ d) is the combinational logic between register k and register k+1. Stage 0 precedes r1; stage d follows rd and precedes output y. If the input sample is captured into r1 at edge t, a condition in stage k refers to the select value sampled at edge t+k. At stage d, it is the value in the cycle the output is observed. Track the register count so far during path enumeration and attach that offset to each select term. Reference the named select net without expanding it, even if it is itself registered. Render single-bit terms as `net@k=value`, and multi-bit or `$pmux` terms as `sel@k==const`.

For `a <= select ? u : 0; y <= select ? 0 : a;`, u→y is exact {2}, with `select@0=1` and `select@1=0`, feasible=true. These terms are compatible because they refer to different stages.

Run a literal contradiction check per path: opposite values for the same net at the same fixed offset mark the path feasible=false. Keep the path in the IR, hide it from diagrams and path tables by default, and expose it on request. Terms at different offsets never contradict. Unknown offsets (`?`) do not establish that two conditions refer to the same time and must not be used to infer a contradiction.

**Feasibility filtering (Decision 5 [v2 indexed detail]).** Retain every structural path in the IR, including its feasible flag. Store structural_delays and delays separately per pair, and record excluded_paths as depth plus contradiction terms. Derive kind, alignment, min/max, labels, P11 LATENCY constants, facts diffs, MCP answers and P15 grading only from paths not proven infeasible. No SAT-level guarantee is implied. The lower-bound invariant applies to the remaining nonempty delay set, only for fully known single-domain paths as qualified above.

Make exclusions visible in path tables and tool responses, including when structural_delays differs from delays: e.g. "1 path excluded (infeasible: sel@0=1 ∧ sel@0=0)". Also report an exclusion when another retained path has the same depth, so the sets happen to be equal. If no path remains, use none_feasible and the message above; do not calculate a minimum or make a timing claim. Omit such edges by default; a structural-view toggle shows them dashed and labeled "infeasible". This is distinct from a pair with no structural path at all.

After the first register with a non-constant enable, offsets are not fixed: render subsequent terms with `?` and set condition_timing=unresolved. For recurrence, terms before entry keep fixed offsets; terms on or after the SCC use `?`. Use partial when recurrent path conditions mix fixed and unknown offsets, unresolved when all their offsets are unknown, and fixed when all reported terms have fixed offsets. FSM-gated paths refer to their FSM timing formula instead of invented offsets. The partial/unresolved distinction for mixed enable-controlled paths remains to be reconciled with Decision 4's explicit unresolved rule.

**Structural DP (Decision 9 [v1]).** Compute structural delay sets without enumerating paths. In topological order, S(v) = union over predecessors p of (S(p) + w(v)), where w(v)=1 for a register and 0 otherwise. For ordinary acyclic register-weighted graphs, sets are bounded by maximum register depth and the set propagation costs O(E × maxdepth) per input. Use SCC entry/exit metadata for condensed recurrent regions; never substitute a finite set for recurrence. Propagate structural enables, domain membership, blackboxes, recurrence and gated flags by union/OR. Preserve shared path structure for ordered domain segments; a union of domains alone is not an ordered path. Structural flags and the structural headline are complete before condition pruning, but the refined kind can change.

v1 uses this DP, unindexed gates, module-local constant pruning and a simple per-module timeout. A timeout reports page-level failure and preserves any prior result under Decision 10.

**Budgeted refinement (Decision 9 [v2]).** Budget only condition exploration and infeasibility refinement; do not enumerate paths to obtain structural delay sets. Internally store per-node offset condition sets as a DAG of shared term sets (hash-consed). The per-path records in the conceptual IR are inspection views of that shared representation, not a requirement to materialize every path. Check literal contradictions incrementally as prefixes extend; prune infeasible prefixes early while retaining exclusion provenance. Explore remaining alternatives under the limits below.

If refinement exhausts its budget, set analysis_incomplete={reason, paths_checked, paths_total, budget}; paths_total may be an exact count or a lower bound such as ≥N. Keep unchecked paths as potentially feasible. delays contains the depths still supported after removing paths proven infeasible so far, and delays_provisional=true. Do not subtract an excluded path's depth if any surviving or unchecked path still supports that depth. Keep recurrent delays=null. Mark kind and output alignment provisional; never claim exact, label refined delays or conditions complete, or emit a LATENCY constant. A candidate kind may be retained internally with kind_provisional=true, but must not appear as an unqualified exact claim. List conditions found so far with "conditions incomplete". Show an incomplete badge and reason on affected pairs and edges, in compact output and tool responses, and in facts diffs.

The complete structural delay set is a superset of retained feasible depths. Its minimum remains a conservative lower bound only under Decision 7's fully known single-domain qualification. Empty sets have no minimum; recurrence uses its separate first-influence representation. Provisional refinements may remove impossible alternatives but never promote unchecked paths to proven feasible.

Default budgets in rtlviz.yaml: initial edited-module page generation 5 seconds total, condition exploration 10,000 paths per pair; background refinement up to 60 seconds per module; on-demand single-pair deep analysis 30 seconds. `--no-budget` removes time and path limits for an explicit deep request. Publish the initial page promptly, refine in the background, and update automatically on completion; retain incomplete status if the background cap is reached. Preserve exploration progress between initial and background work rather than repeatedly checking the same prefixes. New source/config revisions cancel stale work and must not receive stale refinement results. The 5-second target includes structural analysis; benchmark it rather than assuming a universal runtime guarantee for arbitrary module sizes.

**Recurrence representation (Decision 6).** For `acc <= acc + u`, acc[t] = acc[t-1] + u[t-1]; with zero-reset initial state, its history is the sum of prior inputs since reset (subject to RTL width arithmetic), with potential structural delays {1,2,3,...}. Entry/exit depths and repeatable cycle lengths describe this history; never enumerate it. In a general SCC, actual entry/exit walks constrain which cycle combinations are possible, so loop lengths alone are not a complete path-language description.

For any pair with a retained recurrent path, set delays=null and history=unbounded. first_influence is the minimum structural depth over all paths not proven infeasible, including shortest feasible SCC traversals and any acyclic alternatives. Store acyclic_delays separately as the complete finite set for paths avoiding recurrent SCCs; it may be empty. Optional v2 loop_lengths and their completeness flag are informational only. The same non-enumeration rule applies to structural_delays when structural recurrence is present, even if filtering removes that recurrence from the derived view. Preserve the structural graph and path-family provenance rather than infinitely many individual walk records.

Never present a bounded unrolling as a recurrent delay set in diagrams, tables, compact output, MCP or facts diffs. Diagram labels use `⟲ ≥1`; tables say `first influence 1 clk, unbounded history` (v2 may append `loop 1 clk`) and include acyclic_delays when nonempty. Apply Decision 7: across domains or blackboxes, report local segments only, with no combined clock claim.

Alignment is a separate per-output fact: any unmodeled route makes alignment=not_applicable with reason=unmodeled_routes; otherwise any recurrent input makes it not_applicable with reason=recurrent. Otherwise aligned if every retained input reaching y has the same single delay; otherwise misaligned, with per-input delays. Misaligned outputs get a visible marker on the block diagram. P11 never emits LATENCY for an output with recurrent or unmodeled contributing routes.

For `two_stage.sv`: `b[t] = (x[t-2] + y[t-2]) * z[t-1]`; x→b {2}, y→b {2}, z→b {1}, all exact. Output b is misaligned: no single input sample produces it.

Diagrams and path tables display delay kinds. Ungated exact labels show `1 clk`. In v1, show unindexed "gated by" names and "condition timing not analyzed". In v2, path tables show full stage-indexed conditions, e.g. `2 clk | select@0=1, select@1=0`; diagram edges show the full form where space allows, otherwise `2 clk | gated`, with full conditions in the path table and tooltip text. Otherwise use `{1,2}`, `≥2 (en: valid_i)`, `⟲ ≥1`, or `fsm`. Unknown paths show the reason. Use register depth in IR and algorithms; reserve clock claims for exact, except explicitly qualified lower bounds and P13 timing formulas above.

### 8.4 Hierarchical summaries

**Shared analysis and instance binding (Decision 13).** ModuleAnalysis is cached by ($paramod identity, revision), analyzed once for identical parameterizations. It owns internal connectivity/register analysis, structural delay sets, SCCs, unindexed gate names and FSM structure. v2 adds loop lengths, indexed shared condition structure and local register-map decode. Register clocks are symbolic (clock port or internal source, plus active edge); internal dividers and PLL/MMCM sources are identified within the module. Resets are symbolic as well: identify reset ports and apply their data-path exclusion before binding. Split symbolic segments at symbolic domain changes, preserving boundaries without deciding whether different clock ports ultimately bind to equivalent edges.

In v1, bind per-instance clock ports to traced parent sources and active edges and merge segments with the same resolved source and edge. Derive local kinds and timing claims from those segments. Reuse the shared module analysis and show "parent context not applied".

[v2] InstanceContext is cached by (instance_path, revision, scope_mode, boundary_root, assumptions_hash) and references the shared analysis. Bind clock ports to traced parent sources/edges, bind reset ports to parent nets, and apply clock_groups. Merge symbolic segments whose bindings resolve to the same source/edge or declared group. Then compute final headline kinds, clock claims, alignment, CDC entries, LATENCY eligibility, scope labels, freshness and per-fact status. Keep these conclusions out of the shared cache. Rebinding context does not rerun shared module analysis; preserve the shared analysis and binding provenance in each result.

**Condition and enable binding (Decision 14 [v2]).** In full-design instance context, after clock binding, map every child input used by a condition or register enable to its parent net identity, not merely a display name. Relabel terms while preserving their offsets. Aliased ports become the same literal: sel_a@0=1 and sel_b@0=0, both bound to select, contradict after relabeling. Rerun the literal check on the bound shared condition DAG. Different offsets never contradict; registered copies remain distinct nets. Do not infer equivalence through arbitrary logic or SAT.

For unmodeled-route external terms, apply Decision 19 after relabeling: constant contradictions work at unknown offsets, while alias contradictions require known equal offsets. Record binding evidence and recompute the instance result after proven exclusions. Parent-driven refinement is v2; module-local constant pruning is the v1 subset. Phase scheduling must retain this distinction instead of implicitly requiring parent pruning in v1.

Substitute parent constants only through direct connections or plain wires/buffers. Drop a condition term satisfied by that constant; mark a path infeasible if a term is violated. Restrict this binding step to direct connections and plain wires/buffers. A register enable bound to active constant 1 makes that register free-running for the instance; constant 0 makes paths through it infeasible. Preserve register enable polarity when normalizing the active-enable predicate so these rules refer to enabled/disabled values, not an unchecked physical pin level.

Repeat relabeling at each parent-instance boundary until terms reach the highest-level net identity fully known. Display parent net names while retaining canonical identities and binding provenance. Recompute per-instance retained delays, kind, alignment, LATENCY eligibility, conditions and fact status, respecting exclusion rules and keeping depths supported by other retained/unchecked paths. Shared analysis remains untouched. Binding is relabeling plus incremental literal checks over shared prefixes; apply Decision 9 budgets and mark affected facts provisional if refinement is incomplete.

Instance views explain differences from unbound module facts, e.g. "path infeasible in this instance: sel_a, sel_b both bound to select" or "en tied 1'b1: exact". Store bound_terms, bound_enables and binding_notes in InstanceContext. Never promote a contextual exclusion into the shared module cache.

At a working_top boundary, keep ordinary inputs independent and unconstrained: do not import parent aliases, constants or enable tie-offs. Clock binding remains as specified in Decision 12. Both pages and tools state "scope: <instance path>, boundary unconstrained; feasibility, enables and kinds may differ in full-design context". Bind actual child connections inside that subtree normally; the unconstrained boundary is the selected root, not every nested module boundary.

For each module bottom-up, store RegisterDepth per structurally connected input/output pair: structural_delays, delays, excluded_paths, kind, enables, domains, blackboxes, fsm_gated, recurrent, segments, assumptions, per-path conditions and gated, plus an unknown reason or FSM timing formula where applicable. In v1 use unindexed gates and local-constant exclusion evidence; excluded_paths, indexed per-path conditions and group assumptions are v2. Pass first_influence, history, acyclic_delays and optional loop metadata through hierarchy as well; recurrent summaries never become finite delay sets during composition. Store alignment per output. An unconnected pair has no path, not a zero-depth path. Preserve structural paths and exclusion provenance for inspection, but pass only paths not proven infeasible into the parent's derived analysis.

Replace each child instance by input→output summary edges. In v1, compose modeled structural summaries with symbolic clock-port binding and unindexed gates. Keep split children cut in the parent, with Decision 22 provenance. In v2, shift child condition offsets by the parent path's register depth before the child entry point, then rerun the literal check on the combined path. Preserve unknown offsets and use unresolved timing after variable-timing regions. A child path not proven infeasible can become infeasible in the parent; never re-include a path proven infeasible at a lower level. Recompute delays and derived facts from the surviving combined paths. Propagate kinds, enables, domains and conditions, then run 8.1–8.3. Blackboxes yield unknown with a reason, never an invented clock count. Runtime depends on graph size, path alternatives and delay-set cardinality as well as unique modules.

### 8.5 Register-map matching

For each register r with enable EN(r) and data D(r):

1. D(r) traces back (through slices/zero-extension only) to the bus write-data port → candidate.
2. Walk EN(r) back through `$and`/`$logic_and`/`$reduce_and` to an `$eq(addr_bits, CONST)`; the constant gives the local address. The write strobe must also appear in the conjunction.
3. AXI-Lite templates: the compare is on `axi_awaddr[ADDR_LSB+OPT_MEM_ADDR_BITS:ADDR_LSB]`, so byte address = CONST << ADDR\_LSB.
4. Readback: find the `$pmux`/`$mux` tree driving read data; each `$eq` selector gives an address → source net; mark registers readable/writable.

Compose across hierarchy by tracing the parent's address-select logic to each child's bus enable: full address = base + offset + local.

### 8.6 Fixed-point annotation

For a slice y = x\[h:k\] of a product or sum: annotate `×2^-k`, output width h − k + 1, and flag "truncation" when no rounding constant 2^(k−1) is added before the slice. Flag signed→unsigned use, width mismatches at ports and instance connections, and implicit truncation in assignments (Yosys cell `Y_WIDTH` < natural result width).

### 8.7 Clock domains

A port is a clock port when it traces to register clock pins, not because of its name. Warn if a port is used both as clock and data. Shared analysis detects symbolic clock and reset ports and internal clock sources. v1 instance binding resolves parent clock connections. v2 adds reset-port binding. Merge resolved clock segments before deriving timing and CDC results. Keep internal source identity scoped to its instance when binding; identically named internal generators in different instances are not automatically the same physical source.

A timing domain in v1 is (clock source, active edge). The v2 serialization may add group, as in `{source, edge, group}`. Trace clocks backward through plain wires and recognized buffers (including BUFG and BUFGCE with constant enable), preserving the edge. Each clock-path inverter flips the edge. Thus a negedge register on clk and a posedge register on ~clk share an active edge; posedge and negedge registers on the same source do not.

PLL/MMCM outputs, clocks gated by logic with a non-constant enable, and blackbox outputs start new sources unless a v2 clock_groups declaration supplies equivalence. Gated clocks also raise a warning. Retain original clock-net and edge provenance in addition to the resolved source and edge. The treatment of a constant-disabled clock is an open case: tracing alone must not imply that capture edges exist.

Split paths whenever the resolved timing domain changes, using resolved source/edge equality in v1. v2 also permits declared group equivalence. Compute local delays or recurrent first_influence, enables and recurrence per segment. Never sum different-domain segments into a clock claim. Keep blackboxes explicit and do not infer their internal register counts. Opposite-edge, phase-shifted and ratio-clock paths stay segmented unless their actual active capture edges are declared equivalent; phase-aware timing is outside v1.

[v2 / P10] Every timing-domain crossing creates a CDC entry, including opposite edges of one source. Annotate the existing two-consecutive-destination-flop pattern when present; flag crossings without that pattern. The cdc_acc fixture's acc→y is a single-flop crossing and must be flagged. Claims depending on clock_groups carry `assumed (clock_groups: <name>)`, including labels, tables, tool responses and TB comments. Validate net existence and edge syntax (`pos` or `neg`) before applying a group.

### 8.8 Memories and supported read-port timing (Decision 17 [v1])

Memory is a distinct node type, not a combinational cell or an ordinary register. Write address, write data and write enable terminate at write-side pins; stored read data originates at read-side pins. No write-side-to-read-side graph edge is admitted to delay sets, SCCs or alignment. Preserve a separate unsupported-relation marker for queries so the cut is reported as "not modeled", never as proof that writes cannot affect reads.

Model a read port's address→data timing as an explicit supported read-port arc: asynchronous read has weight 0; synchronous read has weight 1 in its read clock/active-edge domain. A non-constant synchronous read enable makes that route conditional and is listed. These read-address paths participate in downstream delay sets, kinds and alignment; they do not cross the memory's unmodeled write/state relation. Explicit registers after a read port remain ordinary registers counted in addition to the read-port weight.

Load $mem_v2 or the separate $memrd_v2/$memwr_v2/$meminit_v2 representation without requiring collection passes. Preserve port clock, edge, enable, async, reset/init behavior, transparency and collision parameters as source-linked facts. Do not derive write-to-read timing from those parameters in v1. Report differing read/write clocks as a memory clock-domain note, not a CDC timing claim across the stored data.

Any requested write-side→downstream-read relation returns kind=unavailable (and in v2, fact status=unavailable) with reason "memory write-to-read requires address, enable and collision modeling"; no clock count, finite delay set, inferred recurrence or LATENCY claim for that relation. Read-port facts remain independently queryable and can be complete. Do not replace unavailable with none_feasible or unknown.

Render a memory block as depth × width, with labeled read/write pins and read timing on read edges: "0 clk" for async, "1 clk" for sync, "≥1 en" for enabled sync reads. Draw no write→read edge; display "write→read: not modeled". Include read/write port tables and transparency/collision parameters for manual interpretation. Apply page freshness, clock binding and local constants in v1. v2 also applies per-fact completeness and full binding/scope rules.

## 9. Output specification

v1 uses the shared IR for module pages and visual queries. v2 adds compact agent output and MCP tools.

### 9.1 Module page (`docs/rtlviz/<module>.md`)

```markdown
---
module: red_pitaya_pid_block
source: rtl/red_pitaya_pid_block.v
params: {PSR: 12, ISR: 32, DSR: 10, GAINBITS: 24, DERIVATIVE: 0}
rtl_hash: 3f9a...
based_on_revision: 3f9a...
current_revision: 3f9a...
stale: false
changed_files: []
---
# red_pitaya_pid_block

<!-- MANUAL:BEGIN summary -->
(user notes, never overwritten)
<!-- MANUAL:END -->

<!-- GEN:BEGIN ports -->   ## Ports        name | dir | width | signed | clock | src
<!-- GEN:BEGIN params -->  ## Parameters   name | value | used by
<!-- GEN:BEGIN hier -->    ## Hierarchy    instances, links to child pages
<!-- GEN:BEGIN diagram --> ## Block diagram   mermaid flowchart LR
<!-- GEN:BEGIN blocks -->  ## Blocks       per block: ops, widths, shifts, sub-diagram, src
<!-- GEN:BEGIN regs -->    ## Registers    q | clk | reset kind/value | enable | src
<!-- GEN:BEGIN paths -->   ## Paths        in -> out | delays | kind | conditions | gated | enables | domain | alignment
<!-- GEN:BEGIN regmap -->  ## Register map [v2] addr | name | access | bits | reset | src
<!-- GEN:BEGIN config -->  ## Config-dependent  blocks present only for some params
<!-- GEN:BEGIN warn -->    ## Warnings     severity | message | src
```

Rules: regenerate only `GEN` regions; keep `MANUAL` regions verbatim. Deterministic ordering (ports in declaration order, blocks in topological order, tables sorted), no timestamps in the body, so unchanged RTL gives a byte-identical file. Source links: `[pid.v:203](../../rtl/red_pitaya_pid_block.v#L203)`.

Mermaid conventions: `flowchart LR`; blocks as `subgraph`; registers as `[[name]]`; memories as `[(name depth×width)]`; blackboxes dashed; recurrences labeled `⟲`; edge labels `name [w] s|u`; inferred labels end with `*`.

### 9.2 Compact agent format [v2] (`--format compact`)

Plain text, no Mermaid, one fact per line, for LLM context:

```text
MODULE red_pitaya_pid_block  src=rtl/red_pitaya_pid_block.v  params=PSR=12,ISR=32,DERIVATIVE=0
PORT in  dat_i[13:0] s clk=clk_i  @L45
REG  kp_reg[26:0] s clk=clk_i rst=sync:0  d=kp_mult[38:12]  @L210
EDGE error[14:0] -> $mul(set_kp) -> $mux(pause_p) -> kp_reg  @L203
BLOCK P_path* branch cells=3 in=error out=kp_reg
PATH x -> b delays={2} kind=exact domains=[clk:pos]
PATH y -> b delays={2} kind=exact domains=[clk:pos]
PATH z -> b delays={1} kind=exact domains=[clk:pos]
ALIGN b misaligned
WARN truncation kp_mult[38:12] no rounding  @L210
```

### 9.3 MCP tools (stdio server) [v2]

| Tool | Arguments | Returns |
| --- | --- | --- |
| `rtl_ports` | `module` | Ports, params, instances (compact) |
| `rtl_cone` | `module`, `signal`, `depth?` | Drivers of the signal across hierarchy |
| `rtl_path` | `instance_path` (preferred) or `module`, `from`, `to` | Per-input delay sets, kinds, conditions, enables, domains and alignment |
| `rtl_regmap` | `module?` | Register map (local or composed) |
| `rtl_summary` | `module` | Blocks, port-to-port summary, warnings |

Every tool and compact response carries stale, based_on_revision, current_revision when different, and changed_files (including error responses where available). Tools accept require_fresh=true with a default 30-second wait; on timeout or failure return an explicit stale-result error, never a successful stale payload. Tools also accept require_complete independently; both requirements share one timeout (default 30 seconds). The CLI exposes --require-fresh and --timeout in v1 and adds --require-complete in v2 (with --fresh-timeout as an alias). See section 9.5 for per-fact errors. Each tool response header states that all timing assumes reset is deasserted; gated paths include their conditions. Each result is compact text capped at about 2,000 tokens, with a note when truncated.

Added by phases 11–14: `rtl_instance` (module → ready-to-paste instantiation), `rtl_tb_skeleton` (module, style → skeleton files), `rtl_lint` (files → located errors with context), `rtl_fsm` (module → states, transitions, timing), `rtl_facts_diff` (module → changed facts since last commit).

### 9.4 Revision identity, staleness and retained results

Every page, compact output and MCP/CLI response carries based_on_revision and, when different, current_revision. Also expose stale and changed_files. Revision identity is the category-1 semantic hash only (section 9.8), not a whole-config-file hash. Track module-specific dependencies so a workspace change does not falsely mark unrelated siblings stale. Retain the exact revision provenance of each module in mixed-freshness multi-module output; a design-level revision must not overwrite module provenance.

A module is stale when inputs relevant to its last successful elaboration differ from current inputs; propagate this to ancestors whose summaries include the module. Keep previous results during elaboration and failures. index.md marks each stale module. Successful publication must be atomic and tied to the analyzed revision: a job for an older revision cannot overwrite a newer result.

Stale page banner: "Stale: based on <rev short> (<age>). Analyzing newer RTL...", followed by changed files. After failure: "Stale: elaboration failed for <rev>", with the error and file:line, followed by the previous facts. With no prior success, show "Analysis in progress", or only the error on failure; based_on_revision is null. Do not fabricate previous facts. Render live age/status in the preview layer so age changes do not violate deterministic generated fact bodies; persist revision/stale metadata and failure details as needed.

Source links on stale pages retain the old result's line numbers. If a linked file changed, place "line refs from <rev>; file changed" next to the link; do not imply the current file's line identifies the old construct. Clear old Problems-panel diagnostics for files changed since the stale revision; retain diagnostics for unchanged files tagged "(stale)". Display the new elaboration error separately with its current file:line.

CLI and, in v2, MCP/compact stale response metadata: stale=true, based_on_revision, current_revision, changed_files. Tools accept require_fresh=true, waiting up to the configured timeout (default 30 seconds) for current analysis. If fresh data is unavailable, return an error saying the result is stale, with revision/error context; never silently return stale facts as a successful fresh response. Without require_fresh, retain stale facts with explicit metadata. P11 generation refuses stale results unless --allow-stale is given and the generated header discloses staleness. P14 compares only facts complete in both snapshots and fresh for their own revisions; analysis-only refinement is reported separately.

### Revision and stale-state acceptance checks (D10 [v1] unless marked)

- Generate a successful page, then introduce a syntax error: retain the previous page with the failure banner, attempted revision and located error. Ordinary tools return old facts marked stale; require_fresh returns an error. First-use syntax failure shows only the error.
- Edit a child module: that child's page and ancestor pages become stale; a sibling whose own inputs did not change remains fresh. index.md reflects this per-module state.
- Change an include, stub, semantic configuration or frontend/analyzer version: verify revision invalidation of affected modules. Renderer-only, budget and presentation changes do not mark facts stale. A source edit during a background job must prevent stale publication over newer results.
- On stale pages, changed-file links carry the old-line warning; old diagnostics for changed files are cleared and unchanged-file diagnostics carry the stale tag.
- [v2] P11 refuses stale input by default; --allow-stale writes the warning and both revisions. P14 excludes facts stale for their snapshot revision and reports skipped comparisons. require_fresh waits no longer than its configured timeout and never returns stale data as success.

### 9.5 Per-fact completeness and request requirements (Decision 11 [v2])

v1 uses page-level fresh/stale/failed status (section 9.4), with an initial analysis-in-progress view. Timing limitations remain visible as reasons. require_fresh remains available; require_complete is unavailable in v1.

Every fact group and each input/output pair carries status and reason, plus its revision provenance. Status is complete (fully computed within the stated method), provisional (refinement stopped by a budget), or unavailable (not computed, with a reason such as elaboration_failed, out_of_scope, blackbox or not_yet_analyzed). Complete never means SAT-proven; feasibility remains the literal check. For retained older facts, completeness describes computation at based_on_revision, while stale independently describes its mismatch with current_revision. A failed current elaboration can leave current facts unavailable while older complete facts remain visible as stale.

Ports, parameters, hierarchy, registers and clock domains are complete once their elaboration-derived extraction succeeds. Structural delays, kinds and flags are complete after structural DP. Conditions, feasibility and their refined delays/kind/alignment can be provisional per pair. FSM timing and register maps may be provisional or unavailable. Do not mark a port query incomplete merely because path conditions are still refining. Unknown timing may be a complete classification while the actual timing value is unavailable; report status at that fact's granularity.

require_fresh checks revision identity. require_complete checks that every requested/returned fact is complete. They are independent and combinable. Use a single shared timeout (default 30 seconds); wait for required facts, not unrelated module work. On failure, name each incomplete fact and its reason, separately from freshness failure. Never silently weaken either requirement. Only include facts within the requested projection, so optional unrelated facts do not unexpectedly block a ports query.

Example failure envelope (the error reports both requirements independently):

```json
{"status":"error","based_on_revision":"old","current_revision":"new","stale":true,"changed_files":["rtl/child.sv"],"errors":[{"code":"stale_result","message":"requested facts do not match current revision"},{"code":"incomplete_facts","facts":[{"fact":"M.u->y.conditions","status":"provisional","reason":"condition exploration budget exhausted"}]}]}
```

Display distinct stale and provisional badges; a page may have both. Retain the Decision 9 incomplete explanation and reason under the provisional badge. Unavailable facts display their reason rather than an empty value that could be mistaken for a computed result.

### 9.6 Display depth and working scope (D12)

Direct module pages show shared structural facts. Timing claims requiring instance binding read "depends on clock binding"; show a per-instance table when bound results differ. Instance views reached from a parent's diagram or by instance path show that instance's bound facts. CLI timing queries accept --instance-path; v2 MCP timing queries accept instance_path. A module-level timing query returns separate per-instance results when they differ, never a merged timing answer. Preserve shared-fact versus bound-fact provenance and scope labels in all views.

display_depth defaults to 1 and controls only how many hierarchy levels expand inline in a page's block diagram. It never limits elaboration or analysis depth. Deeper modules remain analyzed and available through navigation/queries.

In v1, working_top selects a standalone module with defaults or explicit overrides. Label the result accordingly and disclose any overrides. Instance views of an elaborated full design can show clock binding and say "parent context not applied". Requests for inherited instance scopes report unavailable in v1.

**Inherited working_top [v2].** working_top selects a concrete hierarchical instance path, e.g. top.dsp.filter_a. Resolve it against the last successful full-design elaboration to obtain resolved parameters, defines and $paramod identity. Analyze that subtree and all descendants, never silently elaborating module defaults. A bare module name is accepted only when exactly one instance exists in that elaborated design; otherwise return an error listing matching instance paths and their parameters. Without any successful full elaboration, a bare module name requires explicit parameters in config or CLI; without them, error. A hierarchical path cannot be resolved without the hierarchy. Explicit parameters alone do not establish a parent clock context; do not fabricate one.

Zero-config single-file mode and `rtlviz gen <file> --module M` are separate standalone modes, elaborating M with defaults. Label every page and fact `standalone (defaults)`, never as an instance. Standalone mode does not silently inherit parameters from an unrelated cached instance.

working_top-scoped pages and facts say `scope: <instance path>, boundary unconstrained; feasibility, enables and kinds may differ in full-design context`. Ordinary inputs at the selected boundary are independent and unconstrained: do not apply parent aliases, tie-offs or constants. A path dead under parent constants can therefore appear in the subtree; the full-design result is authoritative. Boundary clock ports retain their mapping to parent clock sources and active edges so timing-domain identity and clock_groups remain consistent with the full design. Retain the hierarchy revision used for this context. A full-design instance view instead applies Decision 14's contextual bindings and does not claim an unconstrained boundary.

Cache ModuleAnalysis by ($paramod identity, revision) and InstanceContext by (instance_path, revision, scope_mode, boundary_root, assumptions_hash). Identical parameterizations share structural analysis; instance-bound timing and CDC conclusions remain separate. Context rebinding must not rerun shared analysis. A working_top result becomes stale if a newer full elaboration no longer contains its instance path or resolves different parameters; report the specific removed path or parameter changes. Do not silently retarget it to another instance.

Facts outside the active scope are unavailable with reason=out_of_scope. Run the full top in the background or on demand, keeping scope/revision provenance distinct. There is no analysis-depth cutoff that skips deeper modules.

Additional acceptance checks [v2]:

- On reconverge20, a ports request with require_complete succeeds as soon as elaboration-derived port facts are ready, without waiting for path refinement.
- A path request with require_complete and a tiny exploration/wait budget returns incomplete_facts listing affected facts and reasons. Combined requirements report stale and incomplete failures separately under one timeout.
- Completing refinement without RTL changes produces "analysis refined" in P14, not an RTL change. Status-only changes do not produce value-change entries.
- P11 succeeds with fresh complete ports/parameters while path refinement is provisional; it omits LATENCY with an explanatory comment.
- [v2] working_top pages label scope; outside facts report unavailable/out_of_scope.
- [v1] display_depth changes diagram expansion without changing facts or limiting analysis depth. Standalone selection uses defaults or explicit overrides and discloses which.

### 9.7 Scope-aware result identity (Decision 15 [v2])

Cache, query and diff identity is `(instance_path, revision, scope_mode, boundary_root, assumptions_hash)`. scope_mode is full (configured full top), subtree (working_top), or standalone (explicit module analysis). boundary_root is the full top, selected working_top instance, or standalone module respectively. For standalone identity, the selected module occupies the selection slot without claiming that it is an elaborated design instance.

assumptions_hash covers category-2 inputs, including clock_groups, explicit standalone parameter overrides and future declared constraints. Budgets are excluded: they change status, not intended values. Decision 16 excludes budget settings from semantic revision too, so increased budgets resume the existing identity. Canonicalize configuration serialization before hashing. Different identities coexist and may not overwrite one another's cache entries, pages or snapshots.

Every page and response states scope_mode and boundary_root, with the existing human-readable boundary disclosure and assumption labels. Accept optional MCP scope / CLI --scope selection, with boundary_root when needed to identify a subtree. Default to full when a fresh full-design result exists; otherwise use an available scope and explicitly state it. If an explicitly requested scope is unavailable, return unavailable with the reason; do not substitute another scope. Scope selection does not waive require_fresh or require_complete. Preserve identity in query results, background jobs and publication checks.

P14 ordinary facts diffs compare the same instance across revisions only when scope_mode, boundary_root and assumptions_hash match. A change in scope or assumptions is not an RTL change. Retain Decision 11's per-fact completeness and snapshot freshness requirements.

`rtlviz compare-scope <instance>` is a separate command and view titled "differences due to boundary assumptions". Compare full and subtree results for the same revision, listing differing facts with both identities, statuses and explanatory binding notes. Do not present it as an RTL-change diff. Unavailable or provisional inputs remain visibly labeled and cannot imply a definitive value difference. A corresponding explicit tool operation can expose this comparison without overloading rtl_facts_diff.

Acceptance case using bound_conditions.sv: at one revision, bound_conditions.inst_b in full scope has u→y none_feasible, while subtree scope rooted at bound_conditions.inst_b has conditional {1}. Keep both entries simultaneously; ordinary facts diff refuses this pair. compare-scope lists the feasibility/kind/delay differences and the full-context note that sel_a and sel_b both bind to select_a, alongside the subtree's unconstrained-boundary disclosure. Switching views must neither overwrite the other result nor generate an RTL-change event.

```yaml
# Additional tests/golden/v2/bound_conditions.yaml scope-identity expectations
scope_identity_checks:
  instance_path: bound_conditions.inst_b
  same_revision: true
  results:
    - scope_mode: full
      boundary_root: bound_conditions
      kind: none_feasible
      delays: []
    - scope_mode: subtree
      boundary_root: bound_conditions.inst_b
      kind: conditional
      delays: [1]
  cache_entries_coexist: true
  ordinary_diff: refused_scope_mismatch
  compare_scope:
    title: "differences due to boundary assumptions"
    required_note: "sel_a, sel_b both bound to select_a"
    rtl_change: false
```

Additional checks: pages and successful/error responses disclose selected scope; explicit unavailable scope never falls back; default prefers a fresh full result; changing assumptions prevents ordinary comparison even within the same scope; changing only budgets does not change assumptions_hash.

### 9.8 Configuration categories and cache invalidation (Decision 16 [v1])

Every accepted YAML key and extension setting belongs to exactly one of five categories, declared in a code-owned schema. Reject unknown keys with a located config error; never ignore them or silently classify them as semantic. Validate nested keys as well. Normalize aliases and effective defaults before hashing. Keep the complete effective config snapshot on every result/publication for provenance; only categories 1–3 participate in analysis identity.

| Category | Keys / inputs | Effect |
| --- | --- | --- |
| 1: Semantic revision | RTL and include contents, stub contents; YAML top, files, include_dirs, defines, params, stubs, blackbox_primitives, frontend, split_modules; Yosys/slang versions; rtlviz analyzer version | Change semantic revision; invalidate affected analysis |
| 2: Assumptions | Explicit standalone params [v1]; clock_groups and future registered user constraints [v2] | Select the correct standalone parameterization in v1; change assumptions_hash and bound identity in v2 |
| 3: Scope | Standalone working_top [v1]; inherited working_top, scope_mode, boundary_root and full/subtree/standalone selection [v2] | Select a standalone module in v1; select and preserve distinct scope results in v2 |
| 4: Run settings | Simple timeout [v1]; analysis_budgets.page_seconds, condition_paths_per_pair, background_seconds, deep_seconds and background refinement scheduling [v2] | Record provenance and limit work without changing value identity; resume refinement in v2 |
| 5: Presentation | display_depth, maxDiagramNodes, output_dir, blocks (labels and grouping only), diagram style options; rtlviz renderer version | Re-render cached facts without elaboration or analysis |

Complete classification of additional keys/settings already used elsewhere in this plan (implementation choices for underspecified keys):

| Setting | Category | Interpretation |
| --- | --- | --- |
| port_qformats [v2] | 2: Assumptions | User-declared numeric interpretation, not an RTL-derived fact |
| clocks, including clocks.<port>.period_ns [v2] | 2: Assumptions | User-declared clock periods used by generated TBs; does not itself equate timing domains |
| regmap options [v2] | 1: Semantic revision | Matcher configuration changes extracted register-map facts; declare each supported nested option in the schema |
| rtlviz.pythonPath, rtlviz.yosysPath | 4: Run settings | Tool locations select executables; detected analyzer/frontend versions enter category 1 independently |
| rtlviz.autoGenerateOnSave | 4: Run settings | Scheduling only |
| rtlviz.outputDir | 5: Presentation | Alias for output_dir |
| rtlviz.maxDiagramNodes | 5: Presentation | Alias for maxDiagramNodes |
| CLI timeout / fresh-timeout [v1], deep / no-budget [v2] | 4: Run settings | Request waiting/exploration policy only |
| CLI top, files, defines and design parameter overrides | 1: Semantic revision | Normalize into semantic config before hashing |
| Explicit standalone parameter overrides | 2: Assumptions | Normalize separately as standalone_params; do not also hash the same override as category-1 params |

Use standalone_params as the distinct normalized assumption key to avoid classifying one params key twice. Design params remains semantic. Explicit standalone overrides change the elaborated parameterization and must select the correct shared $paramod analysis; they never reuse an incompatible IR just because semantic revision is unchanged. The standalone label must disclose explicit overrides rather than claim defaults when overrides are present.

The schema must enumerate actual supported timeout, background, style and regmap keys before accepting them; the descriptive families above are not wildcards permitting arbitrary keys. New user constraints require an explicit category-2 schema entry. Unknown keys are errors in every category.

Split rtlviz versions into analyzer and renderer versions. Analyzer changes are semantic; renderer-only changes re-render cached IR. Keep shared analysis keyed by ($paramod, semantic revision) with its necessary elaboration inputs, and retain per-instance clock binding in v1. In v2, key bound IR by semantic revision plus instance/scope/assumption identity from Decision 15. Render cache adds presentation_hash to the result identity. In v2, refinement progress/status must also invalidate the displayed representation when it changes, without changing semantic identity. Full snapshots preserve run/presentation provenance without adding those settings to the analysis key.

Presentation changes trigger immediate re-rendering from cached analysis, no Yosys invocation. blocks overrides affect labels/group membership in diagrams only; timing algorithms must never consume overridden presentation groups. A v1 timeout change affects execution only. In v2, raising a budget resumes refinement and reducing a budget preserves completed facts. Changing an inherited working_top selects another identity. Category-2 changes select different assumptions without overwriting other v2 results or appearing as RTL changes in P14.

Acceptance checks:

- Change display_depth, maxDiagramNodes, blocks or renderer version: re-render from cached IR; Yosys and shared-analysis call counters do not increase; revision and stale flags are unchanged.
- [v2] Increase a condition/time budget: resume the existing refinement state and identity without re-elaboration. Decrease it after completion: retain complete facts.
- Change defines: affected module semantic revisions change and their previous results become stale; unaffected modules follow dependency-based invalidation.
- Reject unknown YAML/extension keys and invalid nested keys. Config snapshots retain all effective settings; budget/presentation hashes never enter semantic or assumptions identity.
- [v1] Change only output_dir to publish cached results at the new location without reanalysis. A known deferred key reports unavailable; an unknown key errors.
- [v2] Change clock_groups: semantic revision stays unchanged, assumptions identity changes, and both contexts coexist.

### 9.9 Frontend selection and explicit fallback (Decision 21 [v1])

Approved by the user under section 11: frontend is a semantic YAML setting with
values auto, slang, verilog; default auto. slang uses read_slang only; verilog
uses stock read_verilog -sv only. auto attempts the whole design with slang and,
if elaboration fails (including unavailable plugin), retries the whole design in
a fresh Yosys process with read_verilog -sv. Each elaboration process uses one
frontend. Decision 22 permits the narrowly scoped split in section 9.10. Do not
patch input RTL or suppress errors silently.

Every page/tool result records the actual frontend and requested_frontend. On an
auto fallback, include fallback_reason with the first slang error and available
file:line, plus the warning "elaborated with read_verilog (slang failed: <first
error, file:line>)". Persist this provenance beside the cached netlist and retain
it on cache hits. If both attempts fail, report both failures; never label an
unsuccessful fallback as a successful result. Explicit verilog produces no
auto-fallback warning. Include the requested policy and actual frontend in cache
provenance/semantic identity.

The PyRPL example config at examples/pyrpl.yaml sets frontend: verilog explicitly,
with a comment identifying red_pitaya_iq_block.v:138–140. Its source list comes
from the upstream synthesis Tcl; original source files are unchanged. The absent
generated processing-system wrapper remains an explicit source-interface
blackbox. The PLL source is now included, rather than hidden behind the earlier
slang-workaround blackbox.

Installed-tool investigation: the mixed_assign.v reproducer still fails under
default slang, --compat vcs, --compat-mode, --suppress-warnings *, -Wno-error and
-Wnone. --compat all fails with a separate unsupported error-disabling message.
No safe downgrade was found. Exact commands, logs and exit codes are recorded in
docs/verification/mixed-assign-probe/. Do not claim this investigation proves
behavior of every other slang release.

Acceptance: mixed_assign.v fails with explicit slang, succeeds with explicit
verilog, and auto succeeds using verilog with the located slang reason and
warning. Verify cache-hit provenance, no fallback for explicit slang, both-error
reporting, YAML enum/unknown-key errors, CLI overrides, and unchanged semantic
revision for presentation-only config edits. Full PyRPL acceptance must still
pass independently; a working fallback mechanism does not imply every source
construct is supported by the fallback frontend.

### 9.10 Configured split elaboration (Decision 22 [v1])

Approved under section 11 after both official frontends failed on the complete
stock source set. Use the latest OSS CAD Suite alongside the existing install.
The setting applies to any explicitly listed module, not only PyRPL. Auto mode
may propose a split but never applies one absent configuration. The parent
PyRPL design uses `frontend: verilog`; `split_modules` configures
`red_pitaya_pwm` for separate slang analysis:

```yaml
split_modules:
  red_pitaya_pwm:
    frontend: slang
```

The verilog parent process consumes a generated pyslang signature-only stub for
the child module. It must not alter the original child body. Elaborate each
distinct child instance parameterization separately from the original source;
instances sharing parameters reuse that child analysis. The parent instance
remains blackbox/unknown, with unmodeled route `via: split` and reason
`split elaboration: <module> analyzed separately`. No timing claim crosses it
in v1. Its parameters and port widths remain visible. Every affected page or
tool result states `design elaborated in parts: <list>; frontends: verilog
(primary), slang (red_pitaya_pwm)`. Phase 2 renders a separate child page from
its normally analyzed netlist. Only v2 may replace the blackbox route with the
child's port-to-port summary, after matching parameters.
Implementation supports dedicated source compilation units and ANSI integral
signatures; unsupported signatures must fail safely with a clear error.

This is a narrow exception to the earlier whole-design frontend policy: each
elaboration process still uses exactly one frontend, and no process mixes
frontends. No upstream RTL edits, hierarchy flattening, or prohibited Yosys
optimization passes are allowed.

Phase 1 acceptance is the tiny design, PID design, and full PyRPL with the PWM
split, including checks that source is unchanged, parameter-distinct children
are separately analyzed, identical parameters share analysis, and provenance is
retained. The split acceptance configuration is verilog primary with a slang
child, as in Decision 22's fixture pair and PyRPL config. Supplemental tests of
slang/auto as the primary reader are not additional Phase 1 release gates. Their
former parameter-width failure P1-KI-01 was fixed in `31f2ff8`; both variants now
pass in the recorded post-fix suite. The original failure remains documented in
docs/phase-1-progress.md for provenance. This gate
classification follows the user's instruction to record nonlisted failures
without blocking Phase 1. The user accepted Phase 1 and authorized Phase 2; the next review gate is the
PID and two_stage inventory pages before Phase 3.

## 10. Testing and validation

Correctness of connections is non-negotiable; every phase adds tests before moving on.

| Test design | Purpose | Introduced in |
| --- | --- | --- |
| Tiny synthetic modules (adder chain, 2-stage pipeline, accumulator, comb loop, CDC pair, AXI-Lite slave from the Vivado template) | Frontend, IR, delay sets/kinds/alignment and SCC [v1]; register map and CDC warning checks [v2] | P1 onward |
| User's standalone `.sv` file | Zero-config mode, SystemVerilog constructs | Phase 3 |
| `red_pitaya_pid_block.v` | Golden datapath: P/I branches and integrator recurrence [v1]; truncation points and local register map [v2] | Phase 2 onward |
| Stock PyRPL `fpga/rtl` | Phase 1 configured split/frontend acceptance [v1]; scale, arrays, crossbar and composed regmap [v2] | P1, P6, P8 |

Validation rules:

- **Edge traceability test:** every edge in every generated diagram maps to a net in the Yosys JSON. Run on all test designs in CI (`pytest`).
- **Golden facts:** `tests/golden/<design>.yaml` lists hand-verified facts (ports, registers, key paths with delay sets and kinds, output alignment, register addresses). Tests assert the implemented phase capabilities. v1 discovers root YAML fixtures only; v2 adds tests/golden/v2/.
- **Determinism test:** generate twice; files must be byte-identical.
- **Register map cross-check [v2]:** composed PyRPL map vs PyRPL Python driver definitions (Phase 8).
- **Hierarchy cross-check [v2 / P6]:** compare `index.md` hierarchy with the Vivado elaborated hierarchy once, manually, and record the result in `tests/golden/pyrpl_notes.md`.
- **Extension smoke test:** `@vscode/test-electron` test that runs the command on the PID file and checks the page exists.

## 11. Working rules for the coding agent

1. **Read this document first**, then create `AGENTS.md` in the repo root with a condensed version (decisions, layout, phase status, commands). Codex reads this file automatically; if using Claude Code, add a CLAUDE.md symlink pointing to it.
2. **One phase at a time.** Do not start the next phase until the current acceptance checks pass. Commit at the end of each phase with message `phase N: <summary>`.
3. **Report after each phase:** what was built, test results, the commands to try it, deviations from this plan and why. Keep it short.
4. **Never invent connectivity.** Every edge, register and address must come from the Yosys netlist. Heuristic results (block names, groupings) are marked `inferred`.
5. **Do not change the frontend strategy** (Decisions 21–22, with hierarchy preserved and prohibited passes excluded) without asking. If a construct fails to elaborate, report the exact error and the file/line.
6. **Ask before** installing system-wide packages, changing the IR schema after Phase 2, or adding dependencies beyond section 3.
7. **Code style:** Python type hints, dataclasses, `ruff` + `pytest`; TypeScript strict mode, ESLint. Small modules matching section 5.
8. **CLI contract:** stdout carries only the JSON result (`{"status": "ok" | "error", ...}`); logs and tracebacks go to stderr. Exit code 0 on success.
9. **Performance budget:** cached query < 1 s; single-module regeneration < 5 s on the PID file; full PyRPL elaboration may be slower. Background full-design jobs and condition refinement are v2.
10. **Keep outputs deterministic** (section 9.1) so `git diff` on generated pages reflects only RTL changes.
11. **When unsure about RTL semantics**, write a tiny test module reproducing the case, check the Yosys output, then implement.

## 12. Limitations, risks and open items

| Risk / limitation | Mitigation |
| --- | --- |
| Yosys renames intermediate expressions (`$mul$pid.v:203$12`) | Label by operator + source line; declared wire names are preserved as netnames |
| RTL construct unsupported by the selected frontend | Follow Decisions 21–22. Report located failures; use an explicit stub or configured split where available. |
| Vendor / encrypted IP, Vivado block designs | Blackbox using Vivado-generated `*_stub.v` listed in `rtlviz.yaml` |
| Wrong functional grouping | Deterministic cone algorithm, `inferred` marking, YAML overrides |
| Mermaid unreadable for big modules | Node limit, block-level top diagram, sub-diagrams, `×N` collapse, bus bundling |
| Struct/interface names flattened to bit vectors | Restore field names for labels from pyslang source info (best effort) |
| Unusual register-decode styles [v2] | Matcher reports "no map found"; add a new pattern as a separate function |
| VHDL | Out of scope for v1; possible later via the GHDL Yosys plugin |

Open items to confirm with the user:

- [ ] Phase-aware timing for half-cycle shifts, arbitrary phase relationships and ratio clocks (outside v1).

- [ ] Future satisfiability / guaranteed-delivery proofs via Yosys sat or SymbiYosys (out of scope for v1).

- [ ] Location of the standalone `.sv` test file.
- [ ] Output folder convention (default `docs/rtlviz/`) and whether generated pages are committed to git (default yes).
- [ ] Whether to move from one-shot CLI to a pygls language server after Phase 7 (hover info on signals).

## 13. Starter kit: setup, prompts and test files

Section 13.1 describes initial WSL setup. Sections 13.3–13.5 contain the starter config and fixture specifications. Materialize release-specific assertions in their owning phases.

### 13.1 User setup (before the agent starts)

```bash
# initial setup in Ubuntu WSL
tar xzf oss-cad-suite-linux-x64-*.tgz -C ~/tools
echo 'source ~/tools/oss-cad-suite/environment' >> ~/.bashrc && source ~/.bashrc
yosys -m slang -p "help read_slang"     # must print help
verilator --version && iverilog -V | head -1

# new primary checkout in the Linux home directory
cd ~
mkdir rtlviz && cd rtlviz && git init
cp ~/Downloads/<this-doc>.md PLAN.md
mkdir -p examples/tiny examples/pid examples/single_sv
git clone https://github.com/lneuhaus/pyrpl examples/pyrpl_src
cp examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v examples/pid/
cp examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v examples/pid/   # if present
cp <your standalone file>.sv examples/single_sv/
```

Use only public RTL (PyRPL, the tiny examples) with a cloud coding agent. Confidential RTL stays local; rtlviz itself needs no LLM.

### 13.2 Prompts

Kickoff:

```text
Read PLAN.md fully. Create AGENTS.md with a condensed version (decisions, repo layout,
build order, working rules, commands); if you are Claude Code, also create CLAUDE.md as a
symlink to AGENTS.md. Create the files in PLAN.md sections 13.3-13.5. Then do Phase 1 only.
Stop and report as described in section 11.
```

Continue (after reviewing a report):

```text
Phase <N> accepted. Continue with the next phase in the build order (section 7). Same rules.
```

When stuck or looping:

```text
Stop. Summarize: what you tried, the exact error, file:line. Do not edit anything further.
Propose two options and wait for my choice.
```

### 13.3 Example config (PyRPL)

[v1] Use the complete source list in `examples/pyrpl.yaml`, derived from the upstream synthesis Tcl. This excerpt shows the approved frontend settings. The full config keeps the PLL RTL and the PS wrapper interface, with upstream RTL unmodified.

```yaml
top: red_pitaya_top
frontend: verilog
split_modules:
  red_pitaya_pwm:
    frontend: slang
blackbox_primitives: xilinx
timeout: 120
```

Optional v1 presentation settings include `display_depth` (default 1), `blocks` and `output_dir`. A standalone `working_top` may select a module with defaults or explicit parameters.

[v2] The following settings illustrate future features. Use the v1 config above for Phase 1 acceptance.

```yaml
clocks: {clk_i: {period_ns: 8}}
working_top: top.dsp.filter_a  # inherited instance configuration
analysis_budgets:
  page_seconds: 5
  condition_paths_per_pair: 10000
  background_seconds: 60
  deep_seconds: 30
clock_groups: {sys: ["clk_a:pos", "clk_b:pos"]}
```

### 13.4 Tiny test modules (`examples/tiny/`)

`two_stage.sv`: the case where an LLM reported 1 clock instead of 2.

```systemverilog
module two_stage #(parameter int W = 16) (
  input  logic           clk, rst,
  input  logic [W-1:0]   x, y, z,
  output logic [2*W:0]   b
);
  logic [W:0] a;
  always_ff @(posedge clk)
    if (rst) begin a <= '0; b <= '0; end
    else begin
      a <= x + y;   // stage 1
      b <= a * z;   // stage 2 uses previous a
    end
endmodule
```

`mux_reg.sv`: exact structural depth with conditional influence (create as `examples/tiny/mux_reg.sv`).

```systemverilog
module mux_reg (
  input logic clk, select, u, v,
  output logic q
);
  always_ff @(posedge clk)
    q <= select ? u : v;
endmodule
```

`gated_two_stage.sv`: fixed stage offsets (create as `examples/tiny/gated_two_stage.sv`).

```systemverilog
module gated_two_stage (
  input logic clk, select, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk) begin
    a <= select ? u : 0;
    y <= select ? 0 : a;
  end
endmodule
```

`gated_same_stage.sv`: contradictory literal terms at the same stage.

```systemverilog
module gated_same_stage (
  input logic clk, select, u, v,
  output logic y
);
  always_ff @(posedge clk)
    y <= select ? (select ? 0 : u) : v;
endmodule
```

`mixed_depth.sv`: a depth-1 contradictory branch and a depth-3 retained branch (create as `examples/tiny/mixed_depth.sv`).

```systemverilog
module mixed_depth (
  input logic clk, sel, u,
  output logic y
);
  logic short_path, r1, r2, r3;
  always_ff @(posedge clk) begin
    short_path <= sel ? (sel ? 1'b0 : u) : 1'b0;
    r1 <= u;
    r2 <= r1;
    r3 <= r2;
  end
  assign y = short_path | r3;
endmodule
```

`accumulator.sv`: recurrence with synchronous reset (create as `examples/tiny/accumulator.sv`).

```systemverilog
module accumulator #(parameter int W = 16) (
  input logic clk, rst,
  input logic [W-1:0] u,
  output logic [W-1:0] acc
);
  always_ff @(posedge clk)
    if (rst) acc <= '0;
    else acc <= acc + u;
endmodule
```

`accumulator_direct.sv`: direct depth-1 route plus accumulated history.

```systemverilog
module accumulator_direct #(parameter int W = 16) (
  input logic clk, rst,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  logic [W-1:0] acc;
  always_ff @(posedge clk)
    if (rst) begin acc <= '0; y <= '0; end
    else begin acc <= acc + u; y <= u + acc; end
endmodule
```

`cdc_acc.sv`: enabled recurrence crossing into another domain (create as `examples/tiny/cdc_acc.sv`).

```systemverilog
module cdc_acc #(parameter int W = 16) (
  input logic clk_a, clk_b, en,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  logic [W-1:0] acc;
  always_ff @(posedge clk_a)
    if (en) acc <= acc + u;
  always_ff @(posedge clk_b)
    y <= acc;
endmodule
```

`mixed_edge.sv`: opposite capture edges on one source (create as `examples/tiny/mixed_edge.sv`).

```systemverilog
module mixed_edge (
  input logic clk, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk) a <= u;
  always_ff @(negedge clk) y <= a;
endmodule
```

`mixed_edge_grouped.sv`: inverted clock with coincident capture edges, plus an explicit group declaration.

```systemverilog
module mixed_edge_grouped (
  input logic clk, u,
  output logic y
);
  wire clk_n = ~clk;
  logic a;
  always_ff @(posedge clk) a <= u;
  always_ff @(negedge clk_n) y <= a;
endmodule
```

Configuration for the grouped fixture: `clock_groups: {g: ["clk:pos", "clk_n:neg"]}`. Clock tracing resolves both capture edges to clk:pos even without the declaration; when the explicit group is applied, record and display `assumed (clock_groups: g)` as requested. This fixture checks inverter edge tracking as well as group labeling.

`reconverge20.sv`: twenty registered reconverging mux stages (create as `examples/tiny/reconverge20.sv`). Each u→y alternative has depth 20; each stage contributes a branch condition.

```systemverilog
module reconverge20 #(parameter int W = 16) (
  input logic clk,
  input logic [19:0] sel,
  input logic [W-1:0] u,
  output wire [W-1:0] y
);
  wire [W-1:0] stage [0:20];
  assign stage[0] = u;
  for (genvar i = 0; i < 20; i++) begin : g
    logic [W-1:0] q;
    always_ff @(posedge clk)
      q <= sel[i] ? (stage[i] + W'(i+1)) : (stage[i] ^ W'(i+1));
    assign stage[i+1] = q;
  end
  assign y = stage[20];
endmodule
```

Verify that frontend output retains the intended reconverging graph. Also use a synthetic IR fixture to make the exploration-budget test independent of frontend simplification. The default condition explorer must exercise the path cap; a future implementation that proves completeness through symbolic sharing without enumeration must justify updated expectations rather than falsely labeling a complete result incomplete.

`two_filters.sv`: inherited instance parameters versus standalone defaults (create as `examples/tiny/two_filters.sv`).

```systemverilog
module filter #(parameter int W = 4) (
  input logic clk,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  always_ff @(posedge clk) y <= u;
endmodule

module top (
  input logic clk,
  input logic [7:0] u_a,
  input logic [15:0] u_b,
  output wire [7:0] y_a,
  output wire [15:0] y_b
);
  filter #(.W(8)) f_a (.clk(clk), .u(u_a), .y(y_a));
  filter #(.W(16)) f_b (.clk(clk), .u(u_b), .y(y_b));
endmodule
```

`two_clock_bindings.sv`: identical shared structure with different instance clock bindings (create as `examples/tiny/two_clock_bindings.sv`).

```systemverilog
module clock_pair (
  input logic clk1, clk2, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk1) a <= u;
  always_ff @(posedge clk2) y <= a;
endmodule

module two_clock_bindings (
  input logic clk_a, clk_b, u,
  output wire y_a, y_b
);
  clock_pair inst_a (.clk1(clk_a), .clk2(clk_a), .u(u), .y(y_a));
  clock_pair inst_b (.clk1(clk_a), .clk2(clk_b), .u(u), .y(y_b));
endmodule
```

`bound_conditions.sv`: shared conditions specialized by parent aliases and enables (create as `examples/tiny/bound_conditions.sv`).

```systemverilog
module bound_child (
  input logic clk, en, sel_a, sel_b, u,
  output logic y
);
  always_ff @(posedge clk)
    if (en) y <= sel_a ? (sel_b ? 1'b0 : u) : 1'b0;
endmodule

module bound_conditions (
  input logic clk, en, select_a, select_b, u,
  output wire y_a, y_b, y_c
);
  bound_child inst_a (.clk(clk), .en(en), .sel_a(select_a),
                      .sel_b(select_b), .u(u), .y(y_a));
  bound_child inst_b (.clk(clk), .en(en), .sel_a(select_a),
                      .sel_b(select_a), .u(u), .y(y_b));
  bound_child inst_c (.clk(clk), .en(1'b1), .sel_a(select_a),
                      .sel_b(select_b), .u(u), .y(y_c));
endmodule
```

`ram_sync.sv`: enabled synchronous read followed by an explicit output register (create as `examples/tiny/ram_sync.sv`).

```systemverilog
module ram_sync #(parameter int AW = 4, DW = 8) (
  input logic clk, wen, ren,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] wdata,
  output logic [DW-1:0] rdata_q
);
  logic [DW-1:0] mem [0:(1<<AW)-1];
  logic [DW-1:0] rdata;
  always_ff @(posedge clk) begin
    if (wen) mem[waddr] <= wdata;
    if (ren) rdata <= mem[raddr];
    rdata_q <= rdata;
  end
endmodule
```

`ram_async.sv`: asynchronous read address→data path.

```systemverilog
module ram_async #(parameter int AW = 4, DW = 8) (
  input logic clk, wen,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] wdata,
  output wire [DW-1:0] rdata
);
  logic [DW-1:0] mem [0:(1<<AW)-1];
  always_ff @(posedge clk)
    if (wen) mem[waddr] <= wdata;
  assign rdata = mem[raddr];
endmodule
```

`ram_bypass.sv`: modeled bypass plus an unmodeled memory route (create as `examples/tiny/ram_bypass.sv`).

```systemverilog
module ram_bypass #(parameter int AW = 4, DW = 8) (
  input logic clk, wen, use_ram,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] u,
  output wire [DW-1:0] y
);
  logic [DW-1:0] ram [0:(1<<AW)-1];
  logic [DW-1:0] bypass;
  always_ff @(posedge clk) begin
    bypass <= u;
    if (wen) ram[waddr] <= u;
  end
  assign y = use_ram ? ram[raddr] : bypass;
endmodule
```

Extend `ram_bypass.sv` with a parent tie-off fixture (v2 context binding):

```systemverilog
module ram_bypass_tied_top (
  input logic clk, wen,
  input logic [3:0] waddr, raddr,
  input logic [7:0] u,
  output wire [7:0] y
);
  ram_bypass ram_inst (
    .clk(clk), .wen(wen), .use_ram(1'b0),
    .waddr(waddr), .raddr(raddr), .u(u), .y(y)
  );
endmodule
```

`ram_bypass_local.sv`: module-local constant fixture (v1, full and standalone views).

```systemverilog
module ram_bypass_local (
  input logic clk, wen,
  input logic [3:0] waddr, raddr,
  input logic [7:0] u,
  output wire [7:0] y
);
  localparam bit USE_RAM = 1'b0;
  logic [7:0] ram [0:15];
  logic [7:0] bypass;
  always_ff @(posedge clk) begin
    bypass <= u;
    if (wen) ram[waddr] <= u;
  end
  assign y = USE_RAM ? ram[raddr] : bypass;
endmodule
```

`fsm_counter.sv`: FSM with a fixed state, a counter state and two waiting states.

```systemverilog
module fsm_counter (
  input  logic clk, rst, start, ready,
  output logic done
);
  typedef enum logic [1:0] {IDLE, LOAD, CALC, WAIT_RDY} state_t;
  state_t state;
  logic [3:0] cnt;
  always_ff @(posedge clk)
    if (rst) state <= IDLE;
    else case (state)
      IDLE:     if (start) state <= LOAD;
      LOAD:     begin cnt <= 4'd9; state <= CALC; end
      CALC:     if (cnt == 0) state <= WAIT_RDY; else cnt <= cnt - 1;
      WAIT_RDY: if (ready) state <= IDLE;
      default:  state <= IDLE;
    endcase
  assign done = (state == WAIT_RDY) && ready;
endmodule
```

### 13.5 Golden facts (`tests/golden/`)

Hand-verified specifications. Root fixtures are v1; the v2/ subtree adds richer assertions. Activate checks in their owning phases and keep v2 fixtures out of v1 discovery.

```yaml
# tests/golden/two_stage.yaml
# assumes rst=0
module: two_stage
params: {W: 16}
ports:
  - {name: x, dir: in,  width: 16}
  - {name: y, dir: in,  width: 16}
  - {name: z, dir: in,  width: 16}
  - {name: b, dir: out, width: 33}
registers:
  - {name: a, width: 17, clk: clk, reset: [sync, rst, 0]}
  - {name: b, width: 33, clk: clk, reset: [sync, rst, 0]}
paths:
  - {from: x, to: b, delays: [2], kind: exact, enables: [], domains: [{source: clk, edge: pos}], conditions: [], gated: false}
  - {from: y, to: b, delays: [2], kind: exact, enables: [], domains: [{source: clk, edge: pos}], conditions: [], gated: false}
  - {from: z, to: b, delays: [1], kind: exact, enables: [], domains: [{source: clk, edge: pos}], conditions: [], gated: false}
outputs:
  b:
    alignment: misaligned
    expression: "b[t] = (x[t-2]+y[t-2])*z[t-1]"
```

```yaml
# tests/golden/fsm_counter.yaml
module: fsm_counter
fsm:
  reset_state: IDLE
  states:
    IDLE:     {dwell: waits, on: start}
    LOAD:     {dwell: 1}
    CALC:     {dwell: 10, inferred: true}
    WAIT_RDY: {dwell: waits, on: ready}
  timing:
    - {from: start, to: done, clocks: "12 + w", w: "clocks waiting for ready"}
  outputs:
    done: {type: mealy, depends_on: [state, ready]}
```

```yaml
# tests/golden/mux_reg.yaml
# Timing assumes reset is deasserted (this module has no reset).
module: mux_reg
paths:
  - from: u
    to: q
    delays: [1]
    kind: exact
    enables: []
    domains: [{source: clk, edge: pos}]
    gates: [select]
    condition_timing_label: "condition timing not analyzed"
    gated: true
  - from: v
    to: q
    delays: [1]
    kind: exact
    enables: []
    domains: [{source: clk, edge: pos}]
    gates: [select]
    condition_timing_label: "condition timing not analyzed"
    gated: true
  - from: select
    to: q
    delays: [1]
    kind: exact
    enables: []
    domains: [{source: clk, edge: pos}]
    conditions: []
    gated: false
outputs:
  q: {alignment: aligned}
```

```yaml
# tests/golden/v2/mux_reg_indexed.yaml
module: mux_reg
paths:
  - from: u
    to: q
    conditions: [{path_delay: 1, terms: [{net: select, value: "1", offset: 0}], feasible: true, condition_timing: fixed}]
  - from: v
    to: q
    conditions: [{path_delay: 1, terms: [{net: select, value: "0", offset: 0}], feasible: true, condition_timing: fixed}]
```

```yaml
# tests/golden/v2/gated_two_stage.yaml
# Timing assumes reset is deasserted (this module has no reset).
module: gated_two_stage
paths:
  - from: u
    to: y
    delays: [2]
    kind: exact
    enables: []
    domains: [{source: clk, edge: pos, group: null}]
    gated: true
    conditions:
      - path_delay: 2
        terms:
          - {net: select, value: "1", offset: 0}
          - {net: select, value: "0", offset: 1}
        feasible: true
        condition_timing: fixed
```

```yaml
# tests/golden/v2/gated_same_stage.yaml
# Retain contradictory paths in IR; hide in default diagrams/path tables.
module: gated_same_stage
paths:
  - from: u
    to: y
    structural_delays: [1]
    delays: []
    kind: none_feasible
    message: "no feasible path under the literal check"
    excluded_paths:
      - depth: 1
        contradiction:
          - {net: select, value: "1", offset: 0}
          - {net: select, value: "0", offset: 0}
    enables: []
    domains: [{source: clk, edge: pos, group: null}]
    gated: false
    conditions:
      - path_delay: 1
        terms:
          - {net: select, value: "1", offset: 0}
          - {net: select, value: "0", offset: 0}
        feasible: false
        condition_timing: fixed
    visible_by_default: false
```

If elaboration eliminates the contradictory mux branch, do not invent a netlist path to satisfy the golden. Exercise the literal checker on an explicit IR fixture as well; verify frontend preservation during the toolchain spike.

```yaml
# tests/golden/v2/mixed_depth.yaml
# Use an explicit structural IR fixture if frontend simplification removes the short path.
module: mixed_depth
paths:
  - from: u
    to: y
    structural_delays: [1, 3]
    delays: [3]
    kind: exact
    enables: []
    domains: [{source: clk, edge: pos, group: null}]
    gated: false  # derived from retained paths only
    conditions:
      - path_delay: 1
        terms:
          - {net: sel, value: "1", offset: 0}
          - {net: sel, value: "0", offset: 0}
        feasible: false
        condition_timing: fixed
      - {path_delay: 3, terms: [], feasible: true, condition_timing: fixed}
    excluded_paths:
      - depth: 1
        contradiction:
          - {net: sel, value: "1", offset: 0}
          - {net: sel, value: "0", offset: 0}
    note: "1 path excluded (infeasible: sel@0=1 ∧ sel@0=0)"
```

```yaml
# tests/golden/accumulator.yaml
# assumes rst=0; zero state established by synchronous reset
module: accumulator
paths:
  - from: u
    to: acc
    structural_delays: null
    delays: null
    kind: recurrent
    first_influence: 1
    history: unbounded
    acyclic_delays: []
    enables: []
    domains: [{source: clk, edge: pos}]
outputs:
  acc: {alignment: not_applicable, reason: recurrent}
```

```yaml
# tests/golden/v2/accumulator_loop_metadata.yaml
module: accumulator
loop_metadata: {loop_lengths: [1], loop_lengths_complete: true}
```

```yaml
# tests/golden/accumulator_direct.yaml
# assumes rst=0; direct path must not be lost when reporting recurrence
module: accumulator_direct
paths:
  - from: u
    to: y
    structural_delays: null
    delays: null
    kind: recurrent
    first_influence: 1
    history: unbounded
    acyclic_delays: [1]
    enables: []
    domains: [{source: clk, edge: pos}]
outputs:
  y: {alignment: not_applicable, reason: recurrent}
```

```yaml
# tests/golden/v2/accumulator_direct_loop_metadata.yaml
module: accumulator_direct
loop_metadata: {loop_lengths: [1], loop_lengths_complete: true}
```

```yaml
# tests/golden/cdc_acc.yaml
# Structural analysis; no reset or initialization guarantee. No clock_groups override.
module: cdc_acc
paths:
  - from: u
    to: y
    kind: unknown
    reason: CDC
    recurrent: true
    structural_delays: null
    delays: null
    first_influence: null  # no combined clock claim
    history: unbounded
    acyclic_delays: []
    enables: [en]
    domains: [{source: clk_a, edge: pos}, {source: clk_b, edge: pos}]
    blackboxes: []
    fsm_gated: false
    segments:
      - domain: {source: clk_a, edge: pos}
        first_influence: 1
        delays: null
        enables: [en]
        recurrent: true
      - domain: {source: clk_b, edge: pos}
        first_influence: 1
        delays: [1]
        enables: []
        recurrent: false
    label: "CDC | clk_a ≥1⟲ en, clk_b 1"
outputs:
  y: {alignment: not_applicable, reason: unmodeled_routes}
```

```yaml
# tests/golden/v2/cdc_acc_loop_metadata.yaml
module: cdc_acc
loop_metadata: {loop_lengths: [1], loop_lengths_complete: true}
# loop metadata is local to clk_a; P10 also checks this single-flop crossing.
warnings:
  - {code: cdc, from: acc, to: y, source_domain: clk_a, destination_domain: clk_b, synchronizer: false}
```

```yaml
# tests/golden/mixed_edge.yaml
module: mixed_edge
paths:
  - from: u
    to: y
    kind: unknown
    reason: CDC
    recurrent: false
    structural_delays: [2]
    delays: null  # overall timing withheld for CDC
    modeled_delays: []
    unmodeled_routes:
      - {via: cdc, element: "clk:pos→clk:neg", entry_depth: 1, reason: "different active capture edges"}
    reasons: [cdc]
    first_influence: null
    domains: [{source: clk, edge: pos}, {source: clk, edge: neg}]
    blackboxes: []
    enables: []
    fsm_gated: false
    assumptions: []
    segments:
      - domain: {source: clk, edge: pos}
        first_influence: 1
        delays: [1]
        enables: []
        recurrent: false
      - domain: {source: clk, edge: neg}
        first_influence: 1
        delays: [1]
        enables: []
        recurrent: false
    combined_clock_claim: false
```

```yaml
# tests/golden/v2/mixed_edge_grouped.yaml
module: mixed_edge_grouped
config:
  clock_groups: {g: ["clk:pos", "clk_n:neg"]}
paths:
  - from: u
    to: y
    kind: exact
    recurrent: false
    structural_delays: [2]
    delays: [2]
    first_influence: 2
    domains: [{source: clk, edge: pos, group: g}]
    enables: []
    blackboxes: []
    fsm_gated: false
    assumptions: ["assumed (clock_groups: g)"]
    segments:
      - domain: {source: clk, edge: pos, group: g}
        first_influence: 2
        delays: [2]
        enables: []
        recurrent: false
    label: "2 clk — assumed (clock_groups: g)"
```

Config validation checks: an unknown net in clock_groups is an error; invalid edge syntax is an error. Half-cycle and ratio relationships must not silently become group equivalences.

```yaml
# tests/golden/v2/reconverge20.yaml
# Initial publication under default budgets, before background completion.
module: reconverge20
initial_page_max_seconds: 5
paths:
  - from: u
    to: y
    structural_delays: [20]
    structural_delays_complete: true
    delays: [20]
    delays_provisional: true
    kind_provisional: true
    conditions_complete: false
    analysis_incomplete:
      reason: condition exploration budget exhausted
      paths_checked_max: 10000
      paths_total: 1048576  # synthetic two-branch-per-stage graph
      budget: {page_seconds: 5, condition_paths_per_pair: 10000}
    required_badges: [incomplete]
    required_text: "conditions incomplete"
    unqualified_exact_claim: false
outputs:
  y: {alignment_provisional: true, emit_latency_constant: false}
```

Additional checks: initial-to-background refinement preserves progress; reaching the 60-second cap keeps provisional flags; successful completion clears them only after exhaustive refinement; a new save prevents stale results from overwriting the current page. Use deterministic exploration limits for budget correctness tests, and measure the five-second initial-page target separately on the target Linux environment.

```yaml
# tests/golden/two_filters_standalone.yaml
module: filter
checks:
  - select: {mode: standalone, module: filter}
    expected:
      params: {W: 4}
      port_widths: {u: 4, y: 4}
      label: "standalone (defaults)"
  - select: {mode: standalone, module: filter, params: {W: 16}}
    expected:
      params: {W: 16}
      port_widths: {u: 16, y: 16}
      label: "standalone"
      disclose_explicit_params: true
```

```yaml
# tests/golden/v2/two_filters.yaml
# First elaborate full top successfully to establish instance context.
module: top
instances:
  top.f_a: {module: filter, params: {W: 8}, input_width: 8, output_width: 8}
  top.f_b: {module: filter, params: {W: 16}, input_width: 16, output_width: 16}
checks:
  - select: {working_top: top.f_a}
    expected:
      params: {W: 8}
      port_widths: {u: 8, y: 8}
      label: "scope: top.f_a, boundary unconstrained; feasibility, enables and kinds may differ in full-design context"
      boundary_clock: {source: top.clk, edge: pos, group: null}
  - select: {working_top: filter}
    expected_error:
      code: ambiguous_instance
      matches:
        - {path: top.f_a, params: {W: 8}}
        - {path: top.f_b, params: {W: 16}}
  - select: {mode: standalone, module: filter}
    expected:
      params: {W: 4}
      port_widths: {u: 4, y: 4}
      label: "standalone (defaults)"
```

Additional working_top checks: without a full hierarchy, a bare module selection without explicit params errors; a unique instance resolves its inherited configuration. Changing f_a's W in a newer full elaboration marks its old subtree result stale with the parameter change; deleting f_a reports that its path no longer exists. Identical $paramod instances reuse module analysis; different parameterizations do not. Parent constants do not prune unconstrained subtree paths, while mapped clocks retain parent identity.

```yaml
# tests/golden/two_clock_bindings.yaml
module: two_clock_bindings
shared:
  module: clock_pair
  analysis_runs: 1  # assert via shared-analysis cache counter
  structural_delays: [2]
  symbolic_segments:
    - {source: clk1, edge: pos, delays: [1]}
    - {source: clk2, edge: pos, delays: [1]}
instances:
  two_clock_bindings.inst_a:
    kind: exact
    delays: [2]
    domains: [{source: two_clock_bindings.clk_a, edge: pos}]
    merged_segment_count: 1
    clock_claim: "2 clk"
  two_clock_bindings.inst_b:
    kind: unknown
    reason: CDC
    domains:
      - {source: two_clock_bindings.clk_a, edge: pos}
      - {source: two_clock_bindings.clk_b, edge: pos}
    segment_delays: [[1], [1]]
    combined_clock_claim: false
module_view:
  binding_dependent_label: "depends on clock binding"
  per_instance_results: true
```

Additional binding checks [v1]: repeat clock binding or change only a parent clock connection and verify the unchanged shared-analysis counter. Check clock ports also used as data and separate identities for internal clock generators in different instances. Instance views say "parent context not applied". [v2] Check reset-port binding, CDC diagnostics and instance-path-based facts diffs.

```yaml
# tests/golden/v2/bound_conditions.yaml
# Expected pair in each case is child input u -> child output y.
module: bound_conditions
shared:
  module: bound_child
  analysis_runs: 1
  structural_delays: [1]
  enables: [en]
  terms: ["sel_a@0=1", "sel_b@0=0"]
instances:
  bound_conditions.inst_a:
    kind: conditional
    delays: [1]
    feasible: true  # not proven infeasible by the literal check
    bound_terms: ["select_a@0=1", "select_b@0=0"]
    bound_enables: {en: en}
  bound_conditions.inst_b:
    kind: none_feasible
    structural_delays: [1]
    delays: []
    feasible: false
    bound_terms: ["select_a@0=1", "select_a@0=0"]
    binding_notes: ["path infeasible in this instance: sel_a, sel_b both bound to select_a"]
  bound_conditions.inst_c:
    kind: exact
    delays: [1]
    feasible: true
    enables: []
    bound_enables: {en: "1'b1"}
    bound_terms: ["select_a@0=1", "select_b@0=0"]
    binding_notes: ["en tied 1'b1: exact"]
working_top_checks:
  bound_conditions.inst_b:
    kind: conditional
    delays: [1]
    feasible: true
    terms: ["sel_a@0=1", "sel_b@0=0"]
    boundary_unconstrained: true
  bound_conditions.inst_c:
    kind: conditional
    enables: [en]
    boundary_unconstrained: true
```

Additional condition-binding checks: an enable tied inactive excludes paths; a satisfied constant term disappears and a violated term excludes its path; constants through plain wires/buffers behave identically; no logic-based propagation is inferred. Aliases at different offsets do not contradict, and a registered copy is a distinct net. Exercise recursive parent relabeling, unchanged shared-cache contents, provisional status under binding budgets, and the full working_top disclosure. If frontend specialization removes branches before this check, also test binding on an explicit shared-IR fixture.

```yaml
# tests/golden/ram_sync.yaml
module: ram_sync
params: {AW: 4, DW: 8}
memories:
  mem:
    depth: 16
    width: 8
    required_port_facts: [kind, clock, edge, enable, async, transparency, collision, reset_init]
    write_to_read: not_modeled
paths:
  - from: raddr
    to: rdata_q
    kind: conditional
    delays: [2]
    enables: [ren]
    domains: [{source: clk, edge: pos}]
  - from: wdata
    to: rdata_q
    kind: unavailable
    delays: null
    reason: "memory write-to-read requires address, enable and collision modeling"
```

```yaml
# tests/golden/ram_async.yaml
module: ram_async
params: {AW: 4, DW: 8}
memories:
  mem:
    depth: 16
    width: 8
    required_port_facts: [kind, clock, edge, enable, async, transparency, collision, reset_init]
    read_async: true
    write_to_read: not_modeled
paths:
  - from: raddr
    to: rdata
    kind: exact
    delays: [0]
    enables: []
  - from: wdata
    to: rdata
    kind: unavailable
    delays: null
    reason: "memory write-to-read requires address, enable and collision modeling"
```

Verify the actual frontend split between a memory read port and explicit read/output registers without memory_dff. Whether synchronous RTL reads arrive as clocked memory ports or as async read ports plus explicit registers, count their total depth exactly once and preserve emitted port parameters. Use loader fixtures for both collected and split memory cell forms and for synchronous read-port metadata. Confirm write-address/write-enable queries receive the same not-modeled result, and read/write clock differences produce only the memory-domain note for the storage relation.

```yaml
# tests/golden/ram_bypass.yaml
module: ram_bypass
paths:
  - from: u
    to: y
    kind: unavailable
    reasons: [memory]
    delays: null
    first_influence: null
    modeled_delays: [1]
    acyclic_delays: [1]
    modeled_gates: [use_ram]
    condition_timing_label: "condition timing not analyzed"
    unmodeled_routes:
      - via: memory
        element: ram
        entry_depth: 0
        reason: "write-to-read not modeled"
    overall_clock_claim: false
    required_text: ["timing withheld: memory route via ram", "modeled: bypass 1 clk"]
outputs:
  y:
    alignment: not_applicable
    reason: unmodeled_routes
    marker: "timing incomplete"
```

Additional route-split checks: modeled bypasses alongside CDC and blackbox routes retain route-local facts while overall timing stays unknown; a pair with memory plus CDC/blackbox uses unavailable and lists all reasons. Responses always include both modeled_delays and unmodeled_routes. Empty modeled routes do not imply no dependency. No overall minimum or alignment is derived from a modeled subset. In v2, also withhold LATENCY and disclose provisional condition exploration independently. Diagram memory ingress/egress must not create a traversable write-to-read analysis edge.

```yaml
# tests/golden/v2/ram_bypass_indexed.yaml
module: ram_bypass
paths:
  - from: u
    to: y
    modeled_conditions:
      - path_delay: 1
        terms: [{net: use_ram, value: "0", offset: 1}]
        feasible: true
        condition_timing: fixed
outputs:
  y: {emit_latency_constant: false}
```

```yaml
# tests/golden/v2/ram_bypass_external_gating.yaml
# Instance-bound u→y results. Evidence line numbers come from the actual fixture.
instance: ram_bypass_tied_top.ram_inst
full_v2:
  kind: exact
  delays: [1]
  modeled_delays: [1]
  unmodeled_routes: []
  reasons: []
  excluded_routes:
    - via: memory
      element: ram
      contradiction: [{net: use_ram, value: "1", offset: null}]
      evidence_contains: ["use_ram tied 1'b0", "ram_bypass_tied_top.ram_inst", "ram_bypass.sv:"]
  exclusion_note_visible: true
subtree_v2:
  boundary_root: ram_bypass_tied_top.ram_inst
  kind: unavailable
  reasons: [memory]
  delays: null
  modeled_delays: [1]
  excluded_routes: []
  unmodeled_routes:
    - via: memory
      element: ram
      entry_depth: 0
      reason: "write-to-read not modeled"
      external_terms: [{net: use_ram, value: "1", offset: null}]
```

```yaml
# tests/golden/ram_bypass_local.yaml
module: ram_bypass_local
local_constant:
  full_and_standalone:
    kind: exact
    delays: [1]
    modeled_delays: [1]
    unmodeled_routes: []
  retained_route_fixture:
    excluded_routes:
      - via: memory
        element: ram
        contradiction: [{net: USE_RAM, value: "1"}]
        evidence_contains: ["USE_RAM", "1'b0", "ram_bypass_local.sv:"]
```

If frontend optimization removes the local-constant memory route before IR loading, assert the exact bypass result but do not invent a removed netlist route or its exclusion evidence. Use a synthetic retained-route IR fixture to test constant pruning and evidence. Additional checks [v2]: opposite alias literals with unknown offsets do not prune; equal known offsets may prune; a known constant contradicts at any offset; failed checks retain the route; exclusions persist in tables and structural view after timing becomes exact. Full-scope v2 and subtree entries coexist under distinct result identities.
