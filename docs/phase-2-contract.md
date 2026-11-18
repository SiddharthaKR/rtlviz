# Phase 2 implementation contract

v1 inventory only. No path timing, grouping, FSM, register maps, agent tools or
Phase 3 discovery claims. Raw Yosys JSON is read only by loader/regs; rendering
uses the following serialized IR. Dataclasses may add fields but keep these names.

`load_design(result: Elaboration, *, top: str, scope: str="full") -> Design`
in rtlviz.loader; `Design.to_dict()` is JSON-serializable.

Design: top, modules (dict keyed by exact Yosys module name), based_on_revision,
current_revision, frontend, requested_frontend, warnings (list[str]), scope,
status (fresh|stale|failed), changed_files (list[str]), split_results (list[dict]).
Module: name, base_name, ports (list), parameters (dict name->display string),
parameter_source (str), registers (list), instances (list), src, blackbox (bool),
warnings (list[str]). Additional module provenance/status fields allowed.
Reviewer clarification (round 4): `reachable` records whether a module is reached
from the selected top's exact instance targets or an independent split-child
root. Unreachable declarations remain in IR with `reachable: false`.
Source: {file: absolute path, line: int, col: int|None}; absent -> null.
Port: name, direction (input|output|inout), width, signed, src, bits.
Reviewer clarification (2026-11-18): absent signedness is null/unknown, never
false. Supplementary revision-matched pyslang provenance may supply the signed
flag for separately elaborated tops and split children; unproven descendant
flags remain unknown. Missing register polarities/edge likewise remain null.
Ports render by source file/line/column with a stable fallback when unavailable.
Register: id, q (named slice/concatenation, not invented net), width, clock, edge
(pos|neg), reset_kind (none|sync|async), reset_net, reset_value, reset_active (0|1),
enable, enable_active (0|1), src, q_bits. Use Q cell widths, do not count removed
constant registers as present. Source-grounded aliases and split flops must not
hide bits. Unrecognized sequential cells must warn, never be silently dropped.
Instance: name, module (exact module key), parameters, connections, src, blackbox,
reason. Keep parent split unknown; separately load child result netlists with
unique keys per parameter set and link them using split_results/parent_type.
Do not merge separate child logic into the parent.

Renderer API in rtlviz.render: `render_design(design: dict, out_dir: Path) ->
dict[str,str]` maps page-eligible module keys to absolute page paths, writes
`design_ir.json` and a simple navigation index. Only reachable modules get pages;
generated split signatures never get pages even when reachable. Each distinct
split child parameterization has one independent inventory page, linked directly
from the parent's blackbox hierarchy row. Ordinary instantiated blackboxes retain
an interface page and reason. Obsolete pages from the prior generated manifest
are retired to `.retired/` with their bytes/manual notes preserved; this archive
is outside the active inventory/index. Stable
filename from module name/hash, no timestamps. Frontmatter provenance+scope,
manual summary retained byte-for-byte, GEN regions Ports/Parameters/Hierarchy/
Registers/Warnings. Relative source links #Lline; no fabricated link if src absent.
Pages explicitly state reset assumption, inventory-only, parent context not applied,
and split frontend warnings on every affected parent/child page. Stale banner
from module status/based_on_revision/current_revision/changed_files/error overriding
design fields; old source links noted when changed. Rendering never reads RTL.

Root owns CLI/generation orchestration and stale retention. Loader agent owns
ir.py, loader.py, regs.py and test_loader.py. Renderer agent owns render.py,
templates and test_render.py. No overlapping writes. Existing sources stay intact.
