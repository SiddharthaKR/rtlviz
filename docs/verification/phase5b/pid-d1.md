---
module: "red_pitaya_pid_block"
source: "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v"
params: {"ARBITRARY_SATURATION": "1", "DERIVATIVE": "1", "DSR": "10", "FILTERMINBW": "10", "FILTERSHIFTBITS": "5", "FILTERSTAGES": "4", "GAINBITS": "24", "ISR": "32", "PSR": "12"}
scope: "standalone"
frontend: "slang"
requested_frontend: "auto"
fallback_reason: null
based_on_revision: "861e25dc59c7959b7acf916d420379e722f7b769a588982510ba3520224e9003"
current_revision: "861e25dc59c7959b7acf916d420379e722f7b769a588982510ba3520224e9003"
status: "fresh"
stale: false
changed_files: []
---
# red&#95;pitaya&#95;pid&#95;block

<!-- MANUAL:BEGIN summary -->
<!-- MANUAL:END -->

<!-- GEN:BEGIN status -->
Module view (inventory, block diagram and module-local timing); parent context not applied.

Reset assumption: reset is deasserted. FSM facts require gen --fsm; register maps are unavailable in v1.

standalone; explicit parameter overrides: {"DERIVATIVE": "1"}

Source: [red&#95;pitaya&#95;pid&#95;block.v:64](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L64)
<!-- GEN:END status -->

<!-- GEN:BEGIN ports -->
## Ports

| Name | Direction | Width | Signed | Source |
| --- | --- | --- | --- | --- |
| clk&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:82](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L82) |
| rstn&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:83](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L83) |
| sync&#95;i | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:84](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L84) |
| dat&#95;i | input | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:85](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L85) |
| dat&#95;o | output | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:86](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L86) |
| diff&#95;dat&#95;i | input | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:87](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L87) |
| diff&#95;dat&#95;o | output | 14 | true | [red&#95;pitaya&#95;pid&#95;block.v:88](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L88) |
| addr | input | 16 | false | [red&#95;pitaya&#95;pid&#95;block.v:91](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L91) |
| wen | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:92](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L92) |
| ren | input | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:93](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L93) |
| ack | output | 1 | false | [red&#95;pitaya&#95;pid&#95;block.v:94](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L94) |
| rdata | output | 32 | false | [red&#95;pitaya&#95;pid&#95;block.v:95](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L95) |
| wdata | input | 32 | false | [red&#95;pitaya&#95;pid&#95;block.v:96](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L96) |
<!-- GEN:END ports -->

<!-- GEN:BEGIN params -->
## Parameters

Source: pyslang elaboration provenance

| Name | Value |
| --- | --- |
| ARBITRARY&#95;SATURATION | 1 |
| DERIVATIVE | 1 |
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
| pidfilter | [red&#95;pitaya&#95;filter&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter](red_pitaya_filter_block_red_pitaya_pid_block_pidfilter-bf371bf3047a.md) |  | elaborated | [red&#95;pitaya&#95;pid&#95;block.v:183](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L183) |
<!-- GEN:END hier -->

<!-- GEN:BEGIN diagram -->
## Block diagram

```mermaid
flowchart LR
    p239(["addr"])
    p243(["ren"])
    p246(["wdata"])
    p247(["wen"])
    b0["side inputs: bus/config registers*<br/>11 registers"]
    p248(["ack<br/>addr: 1 clk<br/>ren: 1 clk #124; gated<br/>wen: 1 clk #124; gated"])
    p245(["sync_i"])
    b1["pause_d branch*<br/>no path to a module output<br/>logic"]
    p240(["clk_i"])
    p241(["dat_i"])
    b2["pidfilter: red_pitaya_filter_block"]
    p250(["diff_dat_o<br/>addr: #10226; #8805;1 #124; gated<br/>dat_i: #10226; #8805;0 #124; gated<br/>wdata: #10226; #8805;1 #124; gated<br/>+1 more inputs (see Paths)"])
    p242(["diff_dat_i"])
    b3["error trunk*<br/>add/sub, select, 1 reg"]
    b4["int_* branch*<br/>select, compare, logic, 4 regs<br/>#10226; recurrence: int_reg"]
    b5["rdata stage*<br/>compare, select, 1 reg"]
    p251(["rdata<br/>addr: #10226; #8805;1 #124; gated<br/>dat_i: #10226; #8805;4 #124; gated<br/>diff_dat_i: #10226; #8805;4 #124; gated<br/>+3 more inputs (see Paths)"])
    b6["kd_* branch*<br/>no path to a module output<br/>add/sub, multiply, select, 3 regs"]
    b7["kp_reg branch*<br/>multiply, 1 reg"]
    b8["pid_sum merge*<br/>add/sub"]
    b9["pid_out / out_buffer saturation*<br/>select, compare, 2 regs"]
    p249(["dat_o<br/>addr: #10226; #8805;2 #124; gated<br/>dat_i: #10226; #8805;4 #124; gated<br/>diff_dat_i: #10226; #8805;4 #124; gated<br/>+3 more inputs (see Paths)"])
    b0 -.->|"pause_pid_on_sync[2] [0:0] u"| b1
    b0 -.->|"set_filter [31:0] ?"| b2
    b0 -.->|"set_sp [13:0] s +1"| b3
    b0 -.->|"set_ival [15:0] ? +2"| b4
    b0 -.->|"set_sp [13:0] ? +8"| b5
    b0 -.->|"set_kd [23:0] s"| b6
    b0 -.->|"set_kp [23:0] s"| b7
    b0 -.->|"out_max [13:0] s +3"| b9
    b0 -.->|"ack [0:0] u"| p248
    b1 -.->|"pause_d [0:0] ?"| b6
    b2 -->|"dat_i_filtered [13:0] s +1"| b3
    b2 -->|"dat_i_filtered [13:0] s"| p250
    b3 -->|"error [14:0] s"| b4
    b3 -->|"error [14:0] s"| b6
    b3 -->|"error [14:0] s"| b7
    b4 -->|"int_reg[46:32] [14:0] ? +1"| b5
    b4 -->|"int_reg[46:32] [14:0] s +1"| b8
    b5 -->|"rdata [31:0] u"| p251
    b7 -->|"kp_reg [26:0] s"| b8
    b8 -->|"pid_sum[26:13] [13:0] u +4"| b9
    b9 -->|"dat_o [13:0] s"| p249
    p239 -->|"addr [15:0] u +24"| b0
    p239 -->|"addr [15:0] u"| b4
    p239 -->|"addr [15:0] u +15"| b5
    p240 -.->|"clk_i [0:0] u clock"| b2
    p241 -->|"dat_i [13:0] s"| b2
    p242 -->|"diff_dat_i [13:0] s"| b3
    p243 -->|"ren [0:0] u +16"| b0
    p245 -->|"sync_i [0:0] u"| b1
    p245 -->|"sync_i [0:0] u"| b4
    p246 -->|"wdata[3] [0:0] ? +9"| b0
    p247 -->|"wen [0:0] u +46"| b0
    p247 -->|"wen [0:0] u"| b4
    classDef recurrent stroke-width:3px
    class b4 recurrent
    classDef side stroke-dasharray: 2 2
    class b0 side
```

Edge labels: `net [msb:0] s|u` (`?` = signedness unavailable for this bit range); dotted edges are control (select/enable) or side-input connections. `*` marks an inferred label. ⟲ marks a register recurrence collapsed to one node.

Timing assumes reset is deasserted; gates are unindexed and condition timing not analyzed. Module view: clock domains are symbolic (this module's clock ports); timing that requires instance binding depends on clock binding; parent context not applied. Scope: standalone.

Ports without data-path edges (clock, reset or unused): `rstn&#95;i`.

26 element(s) with no path to any output are not drawn (listed in Blocks).

Undriven inputs: `kd&#95;reg`, `kd&#95;reg&#95;r`, `kd&#95;reg&#95;s`. See Blocks for declaration/consumer source links and scoped-name diagnostics.
<!-- GEN:END diagram -->

<!-- GEN:BEGIN blocks -->
## Blocks

Grouping is presentation only (PLAN 8.2 cone partitioning): trunk = shared fan-in cone of a merge, branch = cone exclusive to one merge input, merge = the combining operator, stage = remaining logic. Config `blocks:` entries rename blocks or move elements.

| Block | Label | Kind | Confidence | Elements | Operators | Register widths | Details | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `config` | side inputs: bus/config registers&#42; | config | inferred | 11 reg / 124 other | compare, select, logic, 11 regs | 1, 3, 14, 16, 24, 32 | - | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| `pause&#95;d&#95;branch` | pause&#95;d branch&#42; | branch | inferred | 0 reg / 2 other | logic | - | no path to a module output; retained scoped branch; side inputs: pause&#95;pid&#95;on&#95;sync | [red&#95;pitaya&#95;pid&#95;block.v:109](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L109) |
| `pidfilter` | pidfilter: red&#95;pitaya&#95;filter&#95;block | instance | confirmed | 0 reg / 1 other | - | - | side inputs: set&#95;filter; module: [red&#95;pitaya&#95;filter&#95;block$red&#95;pitaya&#95;pid&#95;block.pidfilter](red_pitaya_filter_block_red_pitaya_pid_block_pidfilter-bf371bf3047a.md) | [red&#95;pitaya&#95;pid&#95;block.v:183](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L183) |
| `error&#95;trunk` | error trunk&#42; | trunk | inferred | 1 reg / 4 other | add/sub, select, 1 reg | 15 | side inputs: enable&#95;differential&#95;mode, set&#95;sp | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| `int&#95;branch` | int&#95;&#42; branch&#42; | branch | inferred | 4 reg / 21 other | select, compare, logic, 4 regs | 1, 40, 47 | ⟲ recurrence (int&#95;reg); side inputs: pause&#95;pid&#95;on&#95;sync, set&#95;ival, set&#95;ki | [red&#95;pitaya&#95;pid&#95;block.v:105](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L105) |
| `rdata&#95;stage` | rdata stage&#42; | stage | inferred | 1 reg / 18 other | compare, select, 1 reg | 32 | side inputs: enable&#95;differential&#95;mode, out&#95;max, out&#95;min, pause&#95;pid&#95;on&#95;sync, set&#95;filter, set&#95;kd, set&#95;ki, set&#95;kp, set&#95;sp | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| `kd&#95;branch` | kd&#95;&#42; branch&#42; | branch | inferred | 3 reg / 3 other | add/sub, multiply, select, 3 regs | 29, 30 | no path to a module output; retained scoped branch; side inputs: set&#95;kd | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| `kp&#95;reg&#95;branch` | kp&#95;reg branch&#42; | branch | inferred | 1 reg / 1 other | multiply, 1 reg | 27 | side inputs: set&#95;kp | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| `pid&#95;sum&#95;merge` | pid&#95;sum merge&#42; | merge | inferred | 0 reg / 2 other | add/sub | - | - | [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325) |
| `pid&#95;out&#95;out&#95;buffer&#95;saturation` | pid&#95;out / out&#95;buffer saturation&#42; | stage | inferred | 2 reg / 14 other | select, compare, 2 regs | 14 | side inputs: out&#95;max, out&#95;min | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |

- Undriven input `kd&#95;reg` (undefined constant read candidates); bits `&#91;28:0&#93;`; declaration: [red&#95;pitaya&#95;pid&#95;block.v:268](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L268). Undefined x/z literals have no net identity; read matching is conservative and may include same-valued named aliases. Possible consumers of these undefined constants: int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:260](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L260); pid&#95;sum&#95;merge (B) — [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325); error&#95;trunk (A) — [red&#95;pitaya&#95;pid&#95;block.v:199](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L199); rdata&#95;stage (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:142](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L142); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:141](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L141); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:140](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L140); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:139](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L139); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:138](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L138); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:137](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L137); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:136](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L136); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:135](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L135); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:335](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L335); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:317](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L317); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:252](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L252); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243). The module-level `kd&#95;reg` is shadowed by the separately driven generate/local declaration `genblk1.kd&#95;reg` — [red&#95;pitaya&#95;pid&#95;block.v:275](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L275); these are distinct nets. No connection to the undriven input is inferred.
- Undriven input `kd&#95;reg&#95;r` (undefined constant read candidates); bits `&#91;28:0&#93;`; declaration: [red&#95;pitaya&#95;pid&#95;block.v:269](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L269). Undefined x/z literals have no net identity; read matching is conservative and may include same-valued named aliases. Possible consumers of these undefined constants: int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:260](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L260); pid&#95;sum&#95;merge (B) — [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325); error&#95;trunk (A) — [red&#95;pitaya&#95;pid&#95;block.v:199](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L199); rdata&#95;stage (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:142](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L142); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:141](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L141); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:140](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L140); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:139](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L139); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:138](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L138); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:137](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L137); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:136](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L136); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:135](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L135); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:335](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L335); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:317](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L317); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:252](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L252); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243). The module-level `kd&#95;reg&#95;r` is shadowed by the separately driven generate/local declaration `genblk1.kd&#95;reg&#95;r` — [red&#95;pitaya&#95;pid&#95;block.v:276](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L276); these are distinct nets. No connection to the undriven input is inferred.
- Undriven input `kd&#95;reg&#95;s` (undefined constant read candidates); bits `&#91;29:0&#93;`; declaration: [red&#95;pitaya&#95;pid&#95;block.v:270](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L270). Undefined x/z literals have no net identity; read matching is conservative and may include same-valued named aliases. Possible consumers of these undefined constants: int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:260](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L260); pid&#95;sum&#95;merge (B) — [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325); error&#95;trunk (A) — [red&#95;pitaya&#95;pid&#95;block.v:199](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L199); rdata&#95;stage (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:143](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L143); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:142](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L142); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:141](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L141); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:140](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L140); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:139](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L139); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:138](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L138); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:137](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L137); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:136](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L136); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:135](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L135); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:335](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L335); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:134](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L134); config (A) — [red&#95;pitaya&#95;pid&#95;block.v:120](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L120); pid&#95;out&#95;out&#95;buffer&#95;saturation (B) — [red&#95;pitaya&#95;pid&#95;block.v:317](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L317); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); pid&#95;out&#95;out&#95;buffer&#95;saturation (A) — [red&#95;pitaya&#95;pid&#95;block.v:313](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L313); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:252](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L252); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (B) — [red&#95;pitaya&#95;pid&#95;block.v:250](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L250); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243); int&#95;branch (A) — [red&#95;pitaya&#95;pid&#95;block.v:243](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L243). The module-level `kd&#95;reg&#95;s` is shadowed by the separately driven generate/local declaration `genblk1.kd&#95;reg&#95;s` — [red&#95;pitaya&#95;pid&#95;block.v:277](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L277); these are distinct nets. No connection to the undriven input is inferred.

Not drawn: 26 element(s) with no path to any output (e.g. hold multiplexers left after enable normalization, or unused logic): and ×1, logic&#95;not ×1, mux ×22, not ×1, reduce&#95;or ×1.

### side inputs: bus/config registers&#42;

```mermaid
flowchart LR
    q9(["addr"])
    q10(["ren"])
    q11(["wdata"])
    q12(["wen"])
    q0(["ack"])
    q1["error trunk"]
    q2["rdata stage"]
    q3["int_* branch"]
    q4["pause_d branch"]
    q5["kp_reg branch"]
    q6["kd_* branch"]
    q7["pidfilter: red_pitaya_filter_block"]
    q8["pid_out / out_buffer saturation"]
    subgraph s0 ["side inputs: bus/config registers*"]
        k0[/"bus write/decode logic: 124 elements<br/>eq, mux, ne, or, pmux, reduce_and"/]
        e0[["ack<br/>reg dffe"]]
        e1[["out_min<br/>reg sdffe"]]
        e2[["out_max<br/>reg sdffe"]]
        e3[["set_filter<br/>reg sdffe"]]
        e4[["set_kd<br/>reg sdffe"]]
        e5[["set_ki<br/>reg sdffe"]]
        e6[["set_kp<br/>reg sdffe"]]
        e7[["enable_differential_mode<br/>reg sdffe"]]
        e8[["pause_pid_on_sync<br/>reg sdffe"]]
        e9[["set_ival<br/>reg sdffe"]]
        e10[["set_sp<br/>reg sdffe"]]
    end
    e0 -->|"ack [0:0] u"| q0
    e1 -->|"out_min [13:0] ?"| q2
    e1 -->|"out_min [13:0] s +1"| q8
    e10 -->|"set_sp [13:0] s"| q1
    e10 -->|"set_sp [13:0] ?"| q2
    e2 -->|"out_max [13:0] ?"| q2
    e2 -->|"out_max [13:0] s +1"| q8
    e3 -->|"set_filter [31:0] ?"| q2
    e3 -->|"set_filter [31:0] ?"| q7
    e4 -->|"set_kd [23:0] ?"| q2
    e4 -->|"set_kd [23:0] s"| q6
    e5 -->|"set_ki [23:0] ?"| q2
    e5 -->|"set_ki [23:0] s"| q3
    e6 -->|"set_kp [23:0] ?"| q2
    e6 -->|"set_kp [23:0] s"| q5
    e7 -.->|"enable_differential_mode [0:0] ?"| q1
    e7 -->|"enable_differential_mode [0:0] ?"| q2
    e8 -->|"pause_pid_on_sync [2:0] ?"| q2
    e8 -->|"pause_pid_on_sync[0] [0:0] u"| q3
    e8 -->|"pause_pid_on_sync[2] [0:0] u"| q4
    e9 -->|"set_ival [15:0] ?"| q3
    k0 -.->|"internal [0:0] ?"| e0
    k0 -.->|"internal [0:0] ? +1"| e1
    k0 -.->|"internal [0:0] ? +1"| e10
    k0 -.->|"internal [0:0] ? +1"| e2
    k0 -.->|"internal [0:0] ? +1"| e3
    k0 -.->|"internal [0:0] ? +1"| e4
    k0 -.->|"internal [0:0] ? +1"| e5
    k0 -.->|"internal [0:0] ? +1"| e6
    k0 -.->|"internal [0:0] ? +1"| e7
    k0 -.->|"internal [0:0] ? +1"| e8
    k0 -.->|"internal [0:0] ? +1"| e9
    q10 -->|"ren [0:0] u +16"| k0
    q11 -->|"wdata[3] [0:0] ? +9"| k0
    q12 -->|"wen [0:0] u +46"| k0
    q9 -->|"addr [15:0] u +24"| k0
```

### pause&#95;d branch&#42;

```mermaid
flowchart LR
    q1["side inputs: bus/config registers"]
    q2(["sync_i"])
    q0["kd_* branch"]
    subgraph s0 ["pause_d branch*"]
        e0["logic_not"]
        e1["and #8594; pause_d"]
    end
    e0 -->|"internal [0:0] u"| e1
    e1 -.->|"pause_d [0:0] ?"| q0
    q1 -.->|"pause_pid_on_sync[2] [0:0] u"| e1
    q2 -->|"sync_i [0:0] u"| e0
    classDef side stroke-dasharray: 2 2
    class q1 side
```

### error trunk&#42;

```mermaid
flowchart LR
    q0["side inputs: bus/config registers"]
    q4["pidfilter: red_pitaya_filter_block"]
    q5(["diff_dat_i"])
    q1["kd_* branch"]
    q2["kp_reg branch"]
    q3["int_* branch"]
    subgraph s0 ["error trunk*"]
        e0["sub"]
        e1["sub"]
        e2["mux"]
        e3["mux #8594; error"]
        e4[["error<br/>reg sdff"]]
    end
    e0 -->|"internal [14:0] ?"| e2
    e1 -->|"internal [14:0] ?"| e2
    e2 -->|"internal [14:0] ?"| e3
    e3 -->|"internal [14:0] ?"| e4
    e4 -->|"error [14:0] s"| q1
    e4 -->|"error [14:0] s"| q2
    e4 -->|"error [14:0] s"| q3
    q0 -.->|"set_sp [13:0] s"| e1
    q0 -.->|"enable_differential_mode [0:0] ?"| e2
    q4 -->|"dat_i_filtered [13:0] s"| e0
    q4 -->|"dat_i_filtered [13:0] s"| e1
    q5 -->|"diff_dat_i [13:0] s"| e0
    classDef side stroke-dasharray: 2 2
    class q0 side
```

### int&#95;&#42; branch&#42;

```mermaid
flowchart LR
    q0["side inputs: bus/config registers"]
    q1["error trunk"]
    q4(["addr"])
    q5(["sync_i"])
    q6(["wen"])
    q2["pid_sum merge"]
    q3["rdata stage"]
    subgraph s0 ["int_* branch*"]
        k0[/"control logic: 7 elements<br/>and, eq, logic_and, logic_not, mux, sdff"/]
        e0["mul"]
        e1[["ki_mult<br/>reg sdff"]]
        r0{{"#10226; recurrence<br/>int_reg<br/>16 elements collapsed"}}
    end
    e0 -->|"internal [39:0] ?"| e1
    e1 -->|"ki_mult [39:0] s"| r0
    k0 -.->|"pause_i [0:0] ? +5"| r0
    q0 -.->|"set_ki [23:0] s"| e0
    q0 -.->|"pause_pid_on_sync[0] [0:0] u"| k0
    q0 -.->|"set_ival [15:0] ?"| r0
    q1 -->|"error [14:0] s"| e0
    q4 -->|"addr [15:0] u"| k0
    q5 -->|"sync_i [0:0] u"| k0
    q6 -->|"wen [0:0] u"| k0
    r0 -->|"int_reg[46:32] [14:0] s +1"| q2
    r0 -->|"int_reg[46:32] [14:0] ? +1"| q3
    classDef recurrent stroke-width:3px
    class r0 recurrent
    classDef side stroke-dasharray: 2 2
    class q0 side
```

### rdata stage&#42;

```mermaid
flowchart LR
    q1["side inputs: bus/config registers"]
    q2["int_* branch"]
    q3(["addr"])
    q0(["rdata"])
    subgraph s0 ["rdata stage*"]
        k0[/"control logic: 16 elements<br/>eq"/]
        e0["pmux"]
        e1["mux"]
        e2[["rdata<br/>reg dffe"]]
    end
    e0 -->|"internal [31:0] ?"| e1
    e1 -->|"internal [31:0] ?"| e2
    e2 -->|"rdata [31:0] u"| q0
    k0 -.->|"internal [0:0] ? +15"| e0
    q1 -.->|"set_sp [13:0] ? +8"| e0
    q2 -->|"int_reg[46:32] [14:0] ? +1"| e0
    q3 -->|"addr [15:0] u +15"| k0
    classDef side stroke-dasharray: 2 2
    class q1 side
```

### kd&#95;&#42; branch&#42;

```mermaid
flowchart LR
    q0["pause_d branch"]
    q1["side inputs: bus/config registers"]
    q2["error trunk"]
    subgraph s0 ["kd_* branch*"]
        e0["mul"]
        e1["mux #8594; kd_mult"]
        e2[["genblk1.kd_reg<br/>reg sdff"]]
        e3[["genblk1.kd_reg_r<br/>reg sdff"]]
        e4["sub"]
        e5[["genblk1.kd_reg_s<br/>reg sdff"]]
    end
    e0 -->|"internal [38:0] ?"| e1
    e1 -->|"genblk1.kd_mult[38:10] [28:0] ?"| e2
    e2 -->|"genblk1.kd_reg [28:0] ?"| e3
    e2 -->|"genblk1.kd_reg [28:0] s"| e4
    e3 -->|"genblk1.kd_reg_r [28:0] s"| e4
    e4 -->|"internal [29:0] ?"| e5
    q0 -.->|"pause_d [0:0] ?"| e1
    q1 -.->|"set_kd [23:0] s"| e0
    q2 -->|"error [14:0] s"| e0
    classDef side stroke-dasharray: 2 2
    class q1 side
```

### kp&#95;reg branch&#42;

```mermaid
flowchart LR
    q0["side inputs: bus/config registers"]
    q1["error trunk"]
    q2["pid_sum merge"]
    subgraph s0 ["kp_reg branch*"]
        e0["mul"]
        e1[["kp_reg<br/>reg sdff"]]
    end
    e0 -->|"internal [26:0] ?"| e1
    e1 -->|"kp_reg [26:0] s"| q2
    q0 -.->|"set_kp [23:0] s"| e0
    q1 -->|"error [14:0] s"| e0
    classDef side stroke-dasharray: 2 2
    class q0 side
```

### pid&#95;sum merge&#42;

```mermaid
flowchart LR
    q1["kp_reg branch"]
    q2["int_* branch"]
    q0["pid_out / out_buffer saturation"]
    subgraph s0 ["pid_sum merge*"]
        e0["add"]
        e1["add"]
    end
    e0 -->|"internal [29:0] s"| e1
    e1 -->|"pid_sum[26:13] [13:0] u +4"| q0
    q1 -->|"kp_reg [26:0] s"| e0
    q2 -->|"int_reg[46:32] [14:0] s +1"| e0
```

### pid&#95;out / out&#95;buffer saturation&#42;

```mermaid
flowchart LR
    q0["pid_sum merge"]
    q1["side inputs: bus/config registers"]
    q2(["dat_o"])
    subgraph s0 ["pid_out / out_buffer saturation*"]
        k0[/"control logic: 6 elements<br/>eq, ge, le, reduce_and, reduce_or"/]
        e0["mux"]
        e1["mux"]
        e2["mux #8594; pid_out"]
        e3["mux"]
        e4["mux #8594; pid_out"]
        e5[["pid_out<br/>reg sdff"]]
        e6["mux"]
        e7["mux #8594; out_buffer"]
        e8["mux #8594; out_buffer"]
        e9[["dat_o<br/>reg dff"]]
    end
    e0 -->|"internal [13:0] ?"| e1
    e1 -->|"internal [13:0] ?"| e2
    e2 -->|"internal [13:0] ?"| e3
    e3 -->|"internal [13:0] ?"| e4
    e4 -->|"internal [13:0] ?"| e5
    e5 -->|"pid_out [13:0] ?"| e6
    e5 -->|"pid_out [13:0] s +1"| k0
    e6 -->|"internal [13:0] ?"| e7
    e7 -->|"internal [13:0] ?"| e8
    e8 -->|"internal [13:0] ?"| e9
    e9 -->|"dat_o [13:0] s"| q2
    k0 -.->|"internal [0:0] ?"| e0
    k0 -.->|"internal [0:0] ?"| e1
    k0 -.->|"internal [0:0] ?"| e3
    k0 -.->|"internal [0:0] ?"| e6
    k0 -.->|"internal [0:0] ?"| e7
    k0 -.->|"internal [0:0] ?"| e8
    q0 -->|"#123;pid_sum[12:0], pid_sum[13]#125; [13:0] ?"| e0
    q0 -->|"pid_sum[26:13] [13:0] u +3"| k0
    q1 -.->|"out_min [13:0] ?"| e6
    q1 -.->|"out_max [13:0] ?"| e8
    q1 -.->|"out_max [13:0] s +1"| k0
    classDef side stroke-dasharray: 2 2
    class q1 side
```
<!-- GEN:END blocks -->

<!-- GEN:BEGIN regs -->
## Registers

| Q | Width | Clock | Edge | Reset | Enable | Source |
| --- | --- | --- | --- | --- | --- | --- |
| ack | 1 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| rdata | 32 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;sp | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b00000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$369) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;ival | 16 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=16'b0000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$377) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| ival&#95;write | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| pause&#95;pid&#95;on&#95;sync | 3 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=3'b111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$386) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| enable&#95;differential&#95;mode | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$394) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kp | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$402) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;ki | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$410) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kd | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$418) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;filter | 32 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=32'b00000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$426) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;max | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b01111111111111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$434) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;min | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b10000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$442) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| error | 15 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=15'b000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| kp&#95;reg | 27 | clk&#95;i | pos | sync: derived logic (yosys $auto$simple.cc:254:combine&#95;resets$448) active=1 value=27'b000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| ki&#95;mult | 40 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=40'b0000000000000000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;46:0&#93; | 47 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=47'b00000000000000000000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:213:make&#95;patterns&#95;logic$453) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;47&#93; | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| genblk1.kd&#95;reg | 29 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=29'b00000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| genblk1.kd&#95;reg&#95;r | 29 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=29'b00000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| genblk1.kd&#95;reg&#95;s | 30 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=30'b000000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| pid&#95;out | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b00000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |
| dat&#95;o | 14 | clk&#95;i | pos | none | none | [red&#95;pitaya&#95;pid&#95;block.v:333](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L333) |
<!-- GEN:END regs -->

<!-- GEN:BEGIN paths -->
## Paths

Timing assumes reset is deasserted. Delays are register depths (PLAN 8.3); kinds use the Decision 7 precedence. Gate names are unindexed structural annotations: condition timing not analyzed (stage-indexed conditions unavailable in v1). Module view: clock domains are symbolic (this module's clock ports); timing that requires instance binding depends on clock binding; parent context not applied. Scope: standalone.

| Path | Kind | Timing | Delays | Gated by | Enables | Domains | Alignment | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| addr → ack | exact | 1 clk | {1} | - | - | clk&#95;i:pos | aligned | - |
| addr → dat&#95;o | recurrent | ⟲ ≥2 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| addr → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | filter&#95;on, highpass, shift, wen (condition timing not analyzed) | addr, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| addr → rdata | recurrent | ⟲ ≥1 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, pause&#95;i, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1,2} |
| dat&#95;i → dat&#95;o | recurrent | ⟲ ≥4 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history; acyclic alternatives {4} |
| dat&#95;i → diff&#95;dat&#95;o | recurrent | ⟲ ≥0 | null | filter&#95;on, highpass (condition timing not analyzed) | - | clk&#95;i:pos | not applicable (recurrent) | first influence 0 clk, unbounded history; acyclic alternatives {0} |
| dat&#95;i → rdata | recurrent | ⟲ ≥4 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, pause&#95;i (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history |
| diff&#95;dat&#95;i → dat&#95;o | recurrent | ⟲ ≥4 | null | enable&#95;differential&#95;mode, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history; acyclic alternatives {4} |
| diff&#95;dat&#95;i → rdata | recurrent | ⟲ ≥4 | null | addr, enable&#95;differential&#95;mode, int&#95;sum, ival&#95;write, pause&#95;i (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history |
| ren → ack | exact | 1 clk | {1} | addr (condition timing not analyzed) | - | clk&#95;i:pos | aligned | - |
| sync&#95;i → dat&#95;o | recurrent | ⟲ ≥3 | null | int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 3 clk, unbounded history |
| sync&#95;i → rdata | recurrent | ⟲ ≥2 | null | addr, int&#95;sum, ival&#95;write, pause&#95;i (condition timing not analyzed) | int&#95;sum, ival&#95;write, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history |
| wdata → dat&#95;o | recurrent | ⟲ ≥2 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| wdata → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | addr, filter&#95;on, highpass, shift, wen (condition timing not analyzed) | addr, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| wdata → rdata | recurrent | ⟲ ≥2 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, pause&#95;i, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2} |
| wen → ack | exact | 1 clk | {1} | addr (condition timing not analyzed) | - | clk&#95;i:pos | aligned | - |
| wen → dat&#95;o | recurrent | ⟲ ≥2 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, pid&#95;sum, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| wen → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | filter&#95;on, highpass, shift, wen (condition timing not analyzed) | addr, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| wen → rdata | recurrent | ⟲ ≥2 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, ival&#95;write, pause&#95;i, shift, wen (condition timing not analyzed) | addr, int&#95;sum, ival&#95;write, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2} |
<!-- GEN:END paths -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
