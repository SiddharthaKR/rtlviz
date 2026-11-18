---
module: "red_pitaya_lpf_block$red_pitaya_pid_block.pidfilter.genblk2[1].lpf"
source: "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v"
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
# red&#95;pitaya&#95;lpf&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter.genblk2&#91;1&#93;.lpf

<!-- MANUAL:BEGIN summary -->
<!-- MANUAL:END -->

<!-- GEN:BEGIN status -->
inventory only; parent context not applied.

Reset assumption: reset is deasserted. Timing, paths, grouping, FSM and register maps are unavailable in Phase 2.

Source: [red&#95;pitaya&#95;lpf&#95;block.v:41](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L41)
<!-- GEN:END status -->

<!-- GEN:BEGIN ports -->
## Ports

| Name | Direction | Width | Signed | Source |
| --- | --- | --- | --- | --- |
| clk&#95;i | input | 1 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:48](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L48) |
| rstn&#95;i | input | 1 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:49](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L49) |
| shift | input | 6 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:50](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L50) |
| filter&#95;on | input | 1 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:51](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L51) |
| highpass | input | 1 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:52](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L52) |
| signal&#95;i | input | 14 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:53](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L53) |
| signal&#95;o | output | 14 | unknown | [red&#95;pitaya&#95;lpf&#95;block.v:54](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L54) |
<!-- GEN:END ports -->

<!-- GEN:BEGIN params -->
## Parameters

Source: unavailable

Unavailable: resolved parameter inventory was not recorded.
<!-- GEN:END params -->

<!-- GEN:BEGIN hier -->
## Hierarchy

None.
<!-- GEN:END hier -->

<!-- GEN:BEGIN regs -->
## Registers

| Q | Width | Clock | Edge | Reset | Enable | Source |
| --- | --- | --- | --- | --- | --- | --- |
| y | 38 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=38'b00000000000000000000000000000000000000 | none | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
| delta | 38 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=38'b00000000000000000000000000000000000000 | none | [red&#95;pitaya&#95;lpf&#95;block.v:103](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_lpf_block.v#L103) |
<!-- GEN:END regs -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
