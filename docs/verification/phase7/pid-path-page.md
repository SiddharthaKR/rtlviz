---
status: "fresh"
stale: false
based_on_revision: "c19ba3bba4ce92f983158294506a8a739cc81c5de6edfc15637be27eb4128d2b"
current_revision: "c19ba3bba4ce92f983158294506a8a739cc81c5de6edfc15637be27eb4128d2b"
changed_files: []
scope: "standalone"
frontend: "slang"
config_snapshot: {"blackbox_primitives": null, "blocks": {}, "defines": {}, "display_depth": 1, "files": ["/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v", "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v", "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v"], "frontend": "auto", "include_dirs": [], "maxDiagramNodes": 30, "output_dir": "/home/siddhartha/rtlviz/.rtlviz/p7/out", "params": {}, "split_modules": {}, "standalone_params": {}, "stubs": [], "timeout": 60, "top": "red_pitaya_pid_block", "working_top": "red_pitaya_pid_block"}
---

<!-- QUERY FACTS -->

# path: dat&#95;i -&gt; dat&#95;o

timing assumes reset is deasserted; condition timing not analyzed; parent context not applied; child gates and enables retain module-local names; P5b blocks restricted to this structural slice; inferred labels have &#42;; hierarchy summaries hide child internals

```mermaid
flowchart LR
    n0(["dat_i"])
    n1["pidfilter: red_pitaya_filter_block"]
    n2["error trunk*"]
    n3["int_* branch*<br/>#10226; recurrence: int_reg"]
    n4["kp_reg branch*"]
    n5["pid_sum merge*"]
    n6["pid_out / out_buffer saturation*"]
    n7(["dat_o"])
    n2 -->|"error"| n3
    n2 -->|"error"| n4
    n3 -->|"int_reg[46:32], int_reg[47]"| n5
    n4 -->|"kp_reg"| n5
    n6 -->|"dat_o"| n7
    n5 -->|"pid_sum, pid_sum[26:13]#59; 1 more"| n6
    n1 -->|"dat_i_filtered"| n2
    n0 -->|"dat_i"| n1
    classDef recurrent stroke-width:3px
    class n3 recurrent
```

## Paths

Timing assumes reset is deasserted. Delays are register depths (PLAN 8.3); kinds use the Decision 7 precedence. Gate names are unindexed structural annotations: condition timing not analyzed (stage-indexed conditions unavailable in v1). Hierarchy uses P5a summaries.

| Path | Kind | Timing | Delays | Gated by | Enables | Domains | Alignment | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dat&#95;i → dat&#95;o | recurrent | ⟲ ≥4 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history; acyclic alternatives {4} |

## Nodes and registers

| Element / register | Kind | Pins | Source |
| --- | --- | --- | --- |
| dat&#95;o | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:333](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L333) |
| error | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| int&#95;reg&#91;46:0&#93; | register | D, EN, Q | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;47&#93; | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| ki&#95;mult | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| kp&#95;reg | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| pid&#95;out | register | D, Q | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |
| pidfilter.genblk2&#91;0&#93;.lpf.delta | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;0&#93;.lpf.y | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;1&#93;.lpf.delta | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;1&#93;.lpf.y | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;2&#93;.lpf.delta | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;2&#93;.lpf.y | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;3&#93;.lpf.delta | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| pidfilter.genblk2&#91;3&#93;.lpf.y | register (inside summary) | - | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| $101y | cell | A, B, Y | [red&#95;pitaya&#95;pid&#95;block.v:260](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L260) |
| $108y | cell | A, Y | [red&#95;pitaya&#95;pid&#95;block.v:316](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L316) |
| $109y | cell | A, Y | [red&#95;pitaya&#95;pid&#95;block.v:316](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L316) |

36 more elements/registers; complete membership is in the JSON sidecar.
