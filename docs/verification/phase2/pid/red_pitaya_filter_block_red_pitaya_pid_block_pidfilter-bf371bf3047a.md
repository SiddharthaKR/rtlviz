---
module: "red_pitaya_filter_block$red_pitaya_pid_block.pidfilter"
source: "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v"
params: {}
scope: "full"
frontend: "slang"
requested_frontend: "auto"
fallback_reason: null
based_on_revision: "48a8aabdb43ccc6676137cd761c15fe521d268611da9c8469bdc08d29161217d"
current_revision: "48a8aabdb43ccc6676137cd761c15fe521d268611da9c8469bdc08d29161217d"
status: "fresh"
stale: false
changed_files: []
---
# red&#95;pitaya&#95;filter&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter

<!-- MANUAL:BEGIN summary -->
<!-- MANUAL:END -->

<!-- GEN:BEGIN status -->
inventory only; parent context not applied.

Reset assumption: reset is deasserted. Timing, paths, grouping, FSM and register maps are unavailable in Phase 2.

Source: [red&#95;pitaya&#95;filter&#95;block.v:41](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L41)
<!-- GEN:END status -->

<!-- GEN:BEGIN ports -->
## Ports

| Name | Direction | Width | Signed | Source |
| --- | --- | --- | --- | --- |
| clk&#95;i | input | 1 | unknown | [red&#95;pitaya&#95;filter&#95;block.v:49](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L49) |
| rstn&#95;i | input | 1 | unknown | [red&#95;pitaya&#95;filter&#95;block.v:50](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L50) |
| set&#95;filter | input | 32 | unknown | [red&#95;pitaya&#95;filter&#95;block.v:51](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L51) |
| dat&#95;i | input | 14 | unknown | [red&#95;pitaya&#95;filter&#95;block.v:52](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L52) |
| dat&#95;o | output | 14 | unknown | [red&#95;pitaya&#95;filter&#95;block.v:53](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L53) |
<!-- GEN:END ports -->

<!-- GEN:BEGIN params -->
## Parameters

Source: unavailable

Unavailable: resolved parameter inventory was not recorded.
<!-- GEN:END params -->

<!-- GEN:BEGIN hier -->
## Hierarchy

| Instance | Module | Parameters | Status | Source |
| --- | --- | --- | --- | --- |
| genblk2&#91;0&#93;.lpf | [red&#95;pitaya&#95;lpf&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter.genblk2&#91;0&#93;.lpf](red_pitaya_lpf_block_red_pitaya_pid_block_pidfilter_genblk2_0__lpf-73fd3e4fc91a.md) |  | elaborated | [red&#95;pitaya&#95;filter&#95;block.v:76](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L76) |
| genblk2&#91;1&#93;.lpf | [red&#95;pitaya&#95;lpf&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter.genblk2&#91;1&#93;.lpf](red_pitaya_lpf_block_red_pitaya_pid_block_pidfilter_genblk2_1__lpf-14772bdf3fc3.md) |  | elaborated | [red&#95;pitaya&#95;filter&#95;block.v:76](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L76) |
| genblk2&#91;2&#93;.lpf | [red&#95;pitaya&#95;lpf&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter.genblk2&#91;2&#93;.lpf](red_pitaya_lpf_block_red_pitaya_pid_block_pidfilter_genblk2_2__lpf-adfc3977ca13.md) |  | elaborated | [red&#95;pitaya&#95;filter&#95;block.v:76](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L76) |
| genblk2&#91;3&#93;.lpf | [red&#95;pitaya&#95;lpf&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter.genblk2&#91;3&#93;.lpf](red_pitaya_lpf_block_red_pitaya_pid_block_pidfilter_genblk2_3__lpf-172e18651edf.md) |  | elaborated | [red&#95;pitaya&#95;filter&#95;block.v:76](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_filter_block.v#L76) |
<!-- GEN:END hier -->

<!-- GEN:BEGIN regs -->
## Registers

None.
<!-- GEN:END regs -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
