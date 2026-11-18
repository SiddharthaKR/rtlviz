---
module: "red_pitaya_pid_block"
source: "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v"
params: {"ARBITRARY_SATURATION": "1", "DERIVATIVE": "0", "DSR": "10", "FILTERMINBW": "10", "FILTERSHIFTBITS": "5", "FILTERSTAGES": "4", "GAINBITS": "24", "ISR": "32", "PSR": "12"}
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
# red&#95;pitaya&#95;pid&#95;block

<!-- MANUAL:BEGIN summary -->
<!-- MANUAL:END -->

<!-- GEN:BEGIN status -->
inventory only; parent context not applied.

Reset assumption: reset is deasserted. Timing, paths, grouping, FSM and register maps are unavailable in Phase 2.

Source: [red&#95;pitaya&#95;pid&#95;block.v:64](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L64)
<!-- GEN:END status -->

<!-- GEN:BEGIN ports -->
## Ports

| Name | Direction | Width | Signed | Source |
| --- | --- | --- | --- | --- |
| clk&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:82](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L82) |
| rstn&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:83](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L83) |
| sync&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:84](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L84) |
| dat&#95;i | input | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:85](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L85) |
| dat&#95;o | output | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:86](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L86) |
| diff&#95;dat&#95;i | input | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:87](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L87) |
| diff&#95;dat&#95;o | output | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:88](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L88) |
| addr | input | 16 | false | [red&#95;pitaya&#95;pid&#95;block.v:91](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L91) |
| wen | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:92](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L92) |
| ren | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:93](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L93) |
| ack | output | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:94](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L94) |
| rdata | output | 32 | false | [red&#95;pitaya&#95;pid&#95;block.v:95](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L95) |
| wdata | input | 32 | false | [red&#95;pitaya&#95;pid&#95;block.v:96](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L96) |
<!-- GEN:END ports -->

<!-- GEN:BEGIN params -->
## Parameters

Source: pyslang elaboration provenance

| Name | Value |
| --- | --- |
| ARBITRARY&#95;SATURATION | 1 |
| DERIVATIVE | 0 |
| DSR | 10 |
| FILTERMINBW | 10 |
| FILTERSHIFTBITS | 5 |
| FILTERSTAGES | 4 |
| GAINBITS | 24 |
| ISR | 32 |
| PSR | 12 |
<!-- GEN:END params -->

<!-- GEN:BEGIN hier -->
## Hierarchy

| Instance | Module | Parameters | Status | Source |
| --- | --- | --- | --- | --- |
| pidfilter | [red&#95;pitaya&#95;filter&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter](red_pitaya_filter_block_red_pitaya_pid_block_pidfilter-bf371bf3047a.md) |  | elaborated | [red&#95;pitaya&#95;pid&#95;block.v:183](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L183) |
<!-- GEN:END hier -->

<!-- GEN:BEGIN regs -->
## Registers

| Q | Width | Clock | Edge | Reset | Enable | Source |
| --- | --- | --- | --- | --- | --- | --- |
| ack | 1 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| rdata | 32 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;sp | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b00000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$360) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;ival | 16 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=16'b0000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$368) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| ival&#95;write | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| pause&#95;pid&#95;on&#95;sync | 3 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=3'b111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$377) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| enable&#95;differential&#95;mode | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$385) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kp | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$393) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;ki | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$401) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kd | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$409) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;filter | 32 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=32'b00000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$417) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;max | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b01111111111111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$425) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;min | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b10000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$433) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| error | 15 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=15'b000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| kp&#95;reg | 27 | clk&#95;i | pos | sync: derived logic (yosys $auto$simple.cc:254:combine&#95;resets$439) active=1 value=27'b000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| ki&#95;mult | 40 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=40'b0000000000000000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;46:0&#93; | 47 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=47'b00000000000000000000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:213:make&#95;patterns&#95;logic$444) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;47&#93; | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| pid&#95;out | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b00000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |
| dat&#95;o | 14 | clk&#95;i | pos | none | none | [red&#95;pitaya&#95;pid&#95;block.v:333](../../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L333) |
<!-- GEN:END regs -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
