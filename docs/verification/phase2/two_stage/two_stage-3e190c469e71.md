---
module: "two_stage"
source: "/home/siddhartha/rtlviz/examples/tiny/two_stage.sv"
params: {"W": "16"}
scope: "full"
frontend: "slang"
requested_frontend: "auto"
fallback_reason: null
based_on_revision: "472b2b9bb3ecd1aea7f1f9b90db0ef5fa9f12b42d7c30b3459dc01fdbb132afa"
current_revision: "472b2b9bb3ecd1aea7f1f9b90db0ef5fa9f12b42d7c30b3459dc01fdbb132afa"
status: "fresh"
stale: false
changed_files: []
---
# two&#95;stage

<!-- MANUAL:BEGIN summary -->
<!-- MANUAL:END -->

<!-- GEN:BEGIN status -->
inventory only; parent context not applied.

Reset assumption: reset is deasserted. Timing, paths, grouping, FSM and register maps are unavailable in Phase 2.

Source: [two&#95;stage.sv:1](../../../../examples/tiny/two_stage.sv#L1)
<!-- GEN:END status -->

<!-- GEN:BEGIN ports -->
## Ports

| Name | Direction | Width | Signed | Source |
| --- | --- | --- | --- | --- |
| clk | input | 1 | false | [two&#95;stage.sv:2](../../../../examples/tiny/two_stage.sv#L2) |
| rst | input | 1 | false | [two&#95;stage.sv:2](../../../../examples/tiny/two_stage.sv#L2) |
| x | input | 16 | false | [two&#95;stage.sv:3](../../../../examples/tiny/two_stage.sv#L3) |
| y | input | 16 | false | [two&#95;stage.sv:3](../../../../examples/tiny/two_stage.sv#L3) |
| z | input | 16 | false | [two&#95;stage.sv:3](../../../../examples/tiny/two_stage.sv#L3) |
| b | output | 33 | false | [two&#95;stage.sv:4](../../../../examples/tiny/two_stage.sv#L4) |
<!-- GEN:END ports -->

<!-- GEN:BEGIN params -->
## Parameters

Source: pyslang elaboration provenance

| Name | Value |
| --- | --- |
| W | 16 |
<!-- GEN:END params -->

<!-- GEN:BEGIN hier -->
## Hierarchy

None.
<!-- GEN:END hier -->

<!-- GEN:BEGIN regs -->
## Registers

| Q | Width | Clock | Edge | Reset | Enable | Source |
| --- | --- | --- | --- | --- | --- | --- |
| b | 33 | clk | pos | sync: rst active=1 value=33'b000000000000000000000000000000000 | none | [two&#95;stage.sv:7](../../../../examples/tiny/two_stage.sv#L7) |
| a | 17 | clk | pos | sync: rst active=1 value=17'b00000000000000000 | none | [two&#95;stage.sv:7](../../../../examples/tiny/two_stage.sv#L7) |
<!-- GEN:END regs -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
