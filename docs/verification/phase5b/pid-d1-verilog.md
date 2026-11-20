---
module: "red_pitaya_pid_block"
source: "/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v"
params: {"ARBITRARY_SATURATION": "1", "DERIVATIVE": "1", "DSR": "10", "FILTERMINBW": "10", "FILTERSHIFTBITS": "5", "FILTERSTAGES": "4", "GAINBITS": "24", "ISR": "32", "PSR": "12"}
scope: "standalone"
frontend: "verilog"
requested_frontend: "verilog"
fallback_reason: null
based_on_revision: "4ffa6e1ed6eb1f9b64cead5fac6f616a52f0c1f7e3378975bacc70738b27b236"
current_revision: "4ffa6e1ed6eb1f9b64cead5fac6f616a52f0c1f7e3378975bacc70738b27b236"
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

Source: elaborated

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
| pidfilter | [$paramod$1b0395e946bb96f718ce89a3f6ee693e39b4a69f&#92;red&#95;pitaya&#95;filter&#95;block](_paramod_1b0395e946bb96f718ce89a3f6ee693e39b4a69f_red_pitaya_filter_bloc-d2dc8cdab75e.md) |  | elaborated | [red&#95;pitaya&#95;pid&#95;block.v:183](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L183) |
<!-- GEN:END hier -->

<!-- GEN:BEGIN diagram -->
## Block diagram

```mermaid
flowchart LR
    p182(["addr"])
    p186(["ren"])
    p189(["wdata"])
    p190(["wen"])
    b0["side inputs: bus/config registers*<br/>11 registers"]
    p191(["ack<br/>addr: 1 clk<br/>ren: 1 clk #124; gated<br/>wen: 1 clk #124; gated"])
    p188(["sync_i"])
    b1["pause_d branch*<br/>no path to a module output<br/>logic"]
    p183(["clk_i"])
    p184(["dat_i"])
    b2["pidfilter: red_pitaya_filter_block"]
    p193(["diff_dat_o<br/>addr: #10226; #8805;1 #124; gated<br/>dat_i: #10226; #8805;0 #124; gated<br/>wdata: #10226; #8805;1 #124; gated<br/>+1 more inputs (see Paths)"])
    p185(["diff_dat_i"])
    b3["error trunk*<br/>add/sub, select, 1 reg"]
    b4["int_* branch*<br/>compare, select, logic, 5 regs<br/>#10226; recurrence: int_reg"]
    b5["rdata stage*<br/>compare, select, 1 reg"]
    p194(["rdata<br/>addr: #10226; #8805;1 #124; gated<br/>dat_i: #10226; #8805;4 #124; gated<br/>diff_dat_i: #10226; #8805;4 #124; gated<br/>+3 more inputs (see Paths)"])
    b6["kp_reg branch*<br/>multiply, 1 reg"]
    b7["kd_* branch*<br/>no path to a module output<br/>add/sub, multiply, select, 3 regs"]
    b8["pid_sum merge*<br/>add/sub"]
    b9["pid_out / dat_o saturation*<br/>compare, select, 3 regs"]
    p192(["dat_o<br/>addr: #10226; #8805;2 #124; gated<br/>dat_i: #10226; #8805;4 #124; gated<br/>diff_dat_i: #10226; #8805;4 #124; gated<br/>+3 more inputs (see Paths)"])
    b0 -.->|"pause_pid_on_sync[2] [0:0] u"| b1
    b0 -.->|"set_filter [31:0] ?"| b2
    b0 -.->|"enable_differential_mode [0:0] ? +1"| b3
    b0 -.->|"set_ki [23:0] s +2"| b4
    b0 -.->|"set_ki [23:0] ? +8"| b5
    b0 -.->|"set_kp [23:0] s"| b6
    b0 -.->|"set_kd [23:0] s"| b7
    b0 -.->|"out_min [13:0] s +3"| b9
    b0 -.->|"ack [0:0] u"| p191
    b1 -.->|"pause_d [0:0] ?"| b7
    b2 -->|"dat_i_filtered [13:0] s +1"| b3
    b2 -->|"dat_i_filtered [13:0] s"| p193
    b3 -->|"error [14:0] s"| b4
    b3 -->|"error [14:0] s"| b6
    b3 -->|"error [14:0] s"| b7
    b4 -->|"int_reg[46:32] [14:0] ? +1"| b5
    b4 -->|"int_reg[46:32] [14:0] s +1"| b8
    b5 -->|"rdata [31:0] u"| p194
    b6 -->|"kp_reg [26:0] s"| b8
    b8 -->|"pid_sum[27] [0:0] u +4"| b9
    b9 -->|"dat_o [13:0] s"| p192
    p182 -->|"addr [15:0] u +24"| b0
    p182 -->|"addr [15:0] u"| b4
    p182 -->|"addr [15:0] u +15"| b5
    p183 -.->|"clk_i [0:0] u clock"| b2
    p184 -->|"dat_i [13:0] s"| b2
    p185 -->|"diff_dat_i [13:0] s"| b3
    p186 -->|"ren [0:0] u +16"| b0
    p188 -->|"sync_i [0:0] u"| b1
    p188 -->|"sync_i [0:0] u"| b4
    p189 -->|"wdata[23:0] [23:0] ? +9"| b0
    p190 -->|"wen [0:0] u +26"| b0
    p190 -->|"wen [0:0] u"| b4
    classDef recurrent stroke-width:3px
    class b4 recurrent
    classDef side stroke-dasharray: 2 2
    class b0 side
```

Edge labels: `net [msb:0] s|u` (`?` = signedness unavailable for this bit range); dotted edges are control (select/enable) or side-input connections. `*` marks an inferred label. ⟲ marks a register recurrence collapsed to one node.

Timing assumes reset is deasserted; gates are unindexed and condition timing not analyzed. Module view: clock domains are symbolic (this module's clock ports); timing that requires instance binding depends on clock binding; parent context not applied. Scope: standalone.

Ports without data-path edges (clock, reset or unused): `rstn&#95;i`.

50 element(s) with no path to any output are not drawn (listed in Blocks).

Undriven inputs: `kd&#95;reg&#95;s`. See Blocks for declaration/consumer source links and scoped-name diagnostics.
<!-- GEN:END diagram -->

<!-- GEN:BEGIN blocks -->
## Blocks

Grouping is presentation only (PLAN 8.2 cone partitioning): trunk = shared fan-in cone of a merge, branch = cone exclusive to one merge input, merge = the combining operator, stage = remaining logic. Config `blocks:` entries rename blocks or move elements.

| Block | Label | Kind | Confidence | Elements | Operators | Register widths | Details | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `config` | side inputs: bus/config registers&#42; | config | inferred | 11 reg / 53 other | compare, logic, select, 11 regs | 1, 3, 14, 16, 24, 32 | - | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| `pause&#95;d&#95;branch` | pause&#95;d branch&#42; | branch | inferred | 0 reg / 2 other | logic | - | no path to a module output; retained scoped branch; side inputs: pause&#95;pid&#95;on&#95;sync | [red&#95;pitaya&#95;pid&#95;block.v:109](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L109) |
| `pidfilter` | pidfilter: red&#95;pitaya&#95;filter&#95;block | instance | confirmed | 0 reg / 1 other | - | - | side inputs: set&#95;filter; module: [$paramod$1b0395e946bb96f718ce89a3f6ee693e39b4a69f&#92;red&#95;pitaya&#95;filter&#95;block](_paramod_1b0395e946bb96f718ce89a3f6ee693e39b4a69f_red_pitaya_filter_bloc-d2dc8cdab75e.md) | [red&#95;pitaya&#95;pid&#95;block.v:183](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L183) |
| `error&#95;trunk` | error trunk&#42; | trunk | inferred | 1 reg / 3 other | add/sub, select, 1 reg | 15 | side inputs: enable&#95;differential&#95;mode, set&#95;sp | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| `int&#95;branch` | int&#95;&#42; branch&#42; | branch | inferred | 5 reg / 15 other | compare, select, logic, 5 regs | 1, 15, 32, 40 | ⟲ recurrence (int&#95;reg); side inputs: pause&#95;pid&#95;on&#95;sync, set&#95;ival, set&#95;ki | [red&#95;pitaya&#95;pid&#95;block.v:105](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L105) |
| `rdata&#95;stage` | rdata stage&#42; | stage | inferred | 1 reg / 17 other | compare, select, 1 reg | 32 | side inputs: enable&#95;differential&#95;mode, out&#95;max, out&#95;min, pause&#95;pid&#95;on&#95;sync, set&#95;filter, set&#95;kd, set&#95;ki, set&#95;kp, set&#95;sp | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| `kp&#95;reg&#95;branch` | kp&#95;reg branch&#42; | branch | inferred | 1 reg / 1 other | multiply, 1 reg | 27 | side inputs: set&#95;kp | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| `kd&#95;branch` | kd&#95;&#42; branch&#42; | branch | inferred | 3 reg / 3 other | add/sub, multiply, select, 3 regs | 29, 30 | no path to a module output; retained scoped branch; side inputs: set&#95;kd | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| `pid&#95;sum&#95;merge` | pid&#95;sum merge&#42; | merge | inferred | 0 reg / 2 other | add/sub | - | - | [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325) |
| `pid&#95;out&#95;dat&#95;o&#95;saturation` | pid&#95;out / dat&#95;o saturation&#42; | stage | inferred | 3 reg / 10 other | compare, select, 3 regs | 1, 13, 14 | side inputs: out&#95;max, out&#95;min | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |

### Connectivity diagnostics

- pid&#95;sum&#95;merge operand B is entirely undefined (undriven) — [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325).
- Undriven input `kd&#95;reg&#95;s` (driverless read bits); bits `&#91;29:0&#93;`; declaration: [red&#95;pitaya&#95;pid&#95;block.v:270](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L270). Used by: pid&#95;sum&#95;merge (B) — [red&#95;pitaya&#95;pid&#95;block.v:325](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L325). The module-level `kd&#95;reg&#95;s` is shadowed by the separately driven generate/local declaration `genblk1.kd&#95;reg&#95;s` — [red&#95;pitaya&#95;pid&#95;block.v:277](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L277); these are distinct nets. No connection to the undriven input is inferred.

Not drawn: 50 element(s) with no path to any output (e.g. hold multiplexers left after enable normalization, or unused logic): and ×1, logic&#95;not ×1, mux ×42, not ×3, reduce&#95;or ×3.

### side inputs: bus/config registers&#42;

```mermaid
flowchart LR
    q9(["addr"])
    q10(["ren"])
    q11(["wdata"])
    q12(["wen"])
    q0["int_* branch"]
    q1["rdata stage"]
    q2["kp_reg branch"]
    q3["pid_out / dat_o saturation"]
    q4["error trunk"]
    q5["pause_d branch"]
    q6["pidfilter: red_pitaya_filter_block"]
    q7["kd_* branch"]
    q8(["ack"])
    subgraph s0 ["side inputs: bus/config registers*"]
        k0[/"bus write/decode logic: 53 elements<br/>eq, or, pmux, reduce_and"/]
        e0[["set_ki<br/>reg sdffe"]]
        e1[["set_kp<br/>reg sdffe"]]
        e2[["out_min<br/>reg sdffe"]]
        e3[["enable_differential_mode<br/>reg sdffe"]]
        e4[["out_max<br/>reg sdffe"]]
        e5[["pause_pid_on_sync<br/>reg sdffe"]]
        e6[["set_filter<br/>reg sdffe"]]
        e7[["set_ival<br/>reg sdffe"]]
        e8[["set_kd<br/>reg sdffe"]]
        e9[["set_sp<br/>reg sdffe"]]
        e10[["ack<br/>reg dffe"]]
    end
    e0 -->|"set_ki [23:0] s"| q0
    e0 -->|"set_ki [23:0] ?"| q1
    e1 -->|"set_kp [23:0] ?"| q1
    e1 -->|"set_kp [23:0] s"| q2
    e10 -->|"ack [0:0] u"| q8
    e2 -->|"out_min [13:0] s"| q1
    e2 -->|"out_min [13:0] s +1"| q3
    e3 -->|"enable_differential_mode [0:0] ?"| q1
    e3 -.->|"enable_differential_mode [0:0] ?"| q4
    e4 -->|"out_max [13:0] s"| q1
    e4 -->|"out_max [13:0] s +1"| q3
    e5 -->|"pause_pid_on_sync[0] [0:0] u"| q0
    e5 -->|"pause_pid_on_sync [2:0] ?"| q1
    e5 -->|"pause_pid_on_sync[2] [0:0] u"| q5
    e6 -->|"set_filter [31:0] ?"| q1
    e6 -->|"set_filter [31:0] ?"| q6
    e7 -->|"set_ival [15:0] s"| q0
    e8 -->|"set_kd [23:0] ?"| q1
    e8 -->|"set_kd [23:0] s"| q7
    e9 -->|"set_sp [13:0] s"| q1
    e9 -->|"set_sp [13:0] s"| q4
    k0 -.->|"internal [0:0] ?"| e0
    k0 -.->|"internal [0:0] ?"| e1
    k0 -.->|"internal [0:0] ?"| e10
    k0 -.->|"internal [0:0] ?"| e2
    k0 -.->|"internal [0:0] ?"| e3
    k0 -.->|"internal [0:0] ?"| e4
    k0 -.->|"internal [0:0] ?"| e5
    k0 -.->|"internal [0:0] ?"| e6
    k0 -.->|"internal [0:0] ?"| e7
    k0 -.->|"internal [0:0] ?"| e8
    k0 -.->|"internal [0:0] ?"| e9
    q10 -->|"ren [0:0] u +16"| k0
    q11 -->|"wdata[23:0] [23:0] ?"| e0
    q11 -->|"wdata[23:0] [23:0] ?"| e1
    q11 -->|"wdata[13:0] [13:0] ?"| e2
    q11 -->|"wdata[3] [0:0] ?"| e3
    q11 -->|"wdata[13:0] [13:0] ?"| e4
    q11 -->|"wdata[2:0] [2:0] ?"| e5
    q11 -->|"wdata [31:0] u"| e6
    q11 -->|"wdata[15:0] [15:0] ?"| e7
    q11 -->|"wdata[23:0] [23:0] ?"| e8
    q11 -->|"wdata[13:0] [13:0] ?"| e9
    q12 -->|"wen [0:0] u +26"| k0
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
    q1["kp_reg branch"]
    q2["int_* branch"]
    q3["kd_* branch"]
    subgraph s0 ["error trunk*"]
        e0["sub"]
        e1["sub"]
        e2["mux"]
        e3[["error<br/>reg sdff"]]
    end
    e0 -->|"internal [14:0] s"| e2
    e1 -->|"internal [14:0] s"| e2
    e2 -->|"internal [14:0] ?"| e3
    e3 -->|"error [14:0] s"| q1
    e3 -->|"error [14:0] s"| q2
    e3 -->|"error [14:0] s"| q3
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
    q3["error trunk"]
    q4(["addr"])
    q5(["sync_i"])
    q6(["wen"])
    q1["pid_sum merge"]
    q2["rdata stage"]
    subgraph s0 ["int_* branch*"]
        k0[/"control logic: 6 elements<br/>and, eq, logic_and, logic_not, mux, sdff"/]
        e0["mul"]
        e1[["ki_mult<br/>reg sdff"]]
        r0{{"#10226; recurrence<br/>int_reg<br/>12 elements collapsed"}}
    end
    e0 -->|"internal [39:0] s"| e1
    e1 -->|"ki_mult [39:0] s"| r0
    k0 -.->|"pause_i [0:0] ? +4"| r0
    q0 -.->|"set_ki [23:0] s"| e0
    q0 -.->|"pause_pid_on_sync[0] [0:0] u"| k0
    q0 -.->|"set_ival [15:0] s"| r0
    q3 -->|"error [14:0] s"| e0
    q4 -->|"addr [15:0] u"| k0
    q5 -->|"sync_i [0:0] u"| k0
    q6 -->|"wen [0:0] u"| k0
    r0 -->|"int_reg[46:32] [14:0] s +1"| q1
    r0 -->|"int_reg[46:32] [14:0] ? +1"| q2
    classDef recurrent stroke-width:3px
    class r0 recurrent
    classDef side stroke-dasharray: 2 2
    class q0 side
```

### rdata stage&#42;

```mermaid
flowchart LR
    q0["side inputs: bus/config registers"]
    q1["int_* branch"]
    q3(["addr"])
    q2(["rdata"])
    subgraph s0 ["rdata stage*"]
        k0[/"control logic: 16 elements<br/>eq"/]
        e0["pmux"]
        e1[["rdata<br/>reg dffe"]]
    end
    e0 -->|"internal [31:0] ?"| e1
    e1 -->|"rdata [31:0] u"| q2
    k0 -.->|"internal [0:0] ? +15"| e0
    q0 -.->|"set_ki [23:0] ? +8"| e0
    q1 -->|"int_reg[46:32] [14:0] ? +1"| e0
    q3 -->|"addr [15:0] u +15"| k0
    classDef side stroke-dasharray: 2 2
    class q0 side
```

### kp&#95;reg branch&#42;

```mermaid
flowchart LR
    q0["side inputs: bus/config registers"]
    q2["error trunk"]
    q1["pid_sum merge"]
    subgraph s0 ["kp_reg branch*"]
        e0["mul"]
        e1[["kp_reg<br/>reg sdff"]]
    end
    e0 -->|"internal [26:0] ?"| e1
    e1 -->|"kp_reg [26:0] s"| q1
    q0 -.->|"set_kp [23:0] s"| e0
    q2 -->|"error [14:0] s"| e0
    classDef side stroke-dasharray: 2 2
    class q0 side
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
    e0 -->|"internal [38:0] s"| e1
    e1 -->|"genblk1.kd_mult[38:10] [28:0] ?"| e2
    e2 -->|"genblk1.kd_reg [28:0] ?"| e3
    e2 -->|"genblk1.kd_reg [28:0] s"| e4
    e3 -->|"genblk1.kd_reg_r [28:0] s"| e4
    e4 -->|"internal [29:0] s"| e5
    q0 -.->|"pause_d [0:0] ?"| e1
    q1 -.->|"set_kd [23:0] s"| e0
    q2 -->|"error [14:0] s"| e0
    classDef side stroke-dasharray: 2 2
    class q1 side
```

### pid&#95;sum merge&#42;

```mermaid
flowchart LR
    q1["int_* branch"]
    q2["kp_reg branch"]
    q0["pid_out / dat_o saturation"]
    subgraph s0 ["pid_sum merge*"]
        e0["add"]
        e1["add"]
    end
    e0 -->|"internal [29:0] s"| e1
    e1 -->|"pid_sum[27] [0:0] u +4"| q0
    q1 -->|"int_reg[46:32] [14:0] s +1"| e0
    q2 -->|"kp_reg [26:0] s"| e0
```

### pid&#95;out / dat&#95;o saturation&#42;

```mermaid
flowchart LR
    q0["pid_sum merge"]
    q1["side inputs: bus/config registers"]
    q2(["dat_o"])
    subgraph s0 ["pid_out / dat_o saturation*"]
        k0[/"control logic: 6 elements<br/>eq, ge, le, reduce_and, reduce_or"/]
        e0["mux"]
        e1[["pid_out[13]<br/>reg sdff"]]
        e2["mux"]
        e3[["pid_out[12:0]<br/>reg sdff"]]
        e4["mux"]
        e5["mux"]
        e6[["dat_o<br/>reg dff"]]
    end
    e0 -->|"internal [0:0] ?"| e1
    e0 -->|"internal [13:0] ?"| e2
    e1 -->|"pid_out[13] [0:0] ?"| e4
    e1 -->|"pid_out[13] [0:0] s +1"| k0
    e2 -->|"internal [12:0] ?"| e3
    e3 -->|"pid_out[12:0] [12:0] ?"| e4
    e3 -->|"pid_out[12:0] [12:0] s +1"| k0
    e4 -->|"internal [13:0] ?"| e5
    e5 -->|"internal [13:0] ?"| e6
    e6 -->|"dat_o [13:0] s"| q2
    k0 -.->|"internal [0:0] ?"| e0
    k0 -.->|"internal [0:0] ?"| e2
    k0 -.->|"internal [0:0] ?"| e4
    k0 -.->|"internal [0:0] ?"| e5
    q0 -->|"#123;pid_sum[12:0], pid_sum[13]#125; [13:0] ?"| e0
    q0 -->|"pid_sum[27] [0:0] u +3"| k0
    q1 -.->|"out_min [13:0] s"| e4
    q1 -.->|"out_max [13:0] s"| e5
    q1 -.->|"out_min [13:0] s +1"| k0
    classDef side stroke-dasharray: 2 2
    class q1 side
```
<!-- GEN:END blocks -->

<!-- GEN:BEGIN regs -->
## Registers

| Q | Width | Clock | Edge | Reset | Enable | Source |
| --- | --- | --- | --- | --- | --- | --- |
| set&#95;ki | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$419) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kp | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$423) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;min | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b10000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$427) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| enable&#95;differential&#95;mode | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$431) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| out&#95;max | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b01111111111111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$435) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| pause&#95;pid&#95;on&#95;sync | 3 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=3'b111 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$439) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;filter | 32 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=32'b00000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$443) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| ival&#95;write | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;ival | 16 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=16'b0000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$448) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;kd | 24 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=24'b000000000000000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$452) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| genblk1.kd&#95;reg&#95;s | 30 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=30'b000000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| genblk1.kd&#95;reg | 29 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=29'b00000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| genblk1.kd&#95;reg&#95;r | 29 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=29'b00000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:278](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L278) |
| pid&#95;out&#91;12:0&#93; | 13 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=13'b0000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |
| pid&#95;out&#91;13&#93; | 1 | clk&#95;i | pos | sync: derived logic (yosys $auto$simple.cc:254:combine&#95;resets$461) active=1 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:311](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L311) |
| ki&#95;mult | 40 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=40'b0000000000000000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;31:0&#93; | 32 | clk&#95;i | pos | sync: derived logic (yosys $auto$simple.cc:254:combine&#95;resets$468) active=1 value=32'b00000000000000000000000000000000 | derived logic (yosys $auto$simple.cc:213:make&#95;patterns&#95;logic$471) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;46:32&#93; | 15 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=15'b000000000000000 | derived logic (yosys $auto$simple.cc:213:make&#95;patterns&#95;logic$474) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| int&#95;reg&#91;47&#93; | 1 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=1'b0 | none | [red&#95;pitaya&#95;pid&#95;block.v:242](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L242) |
| kp&#95;reg | 27 | clk&#95;i | pos | sync: derived logic (yosys $auto$simple.cc:254:combine&#95;resets$480) active=1 value=27'b000000000000000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:218](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L218) |
| error | 15 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=15'b000000000000000 | none | [red&#95;pitaya&#95;pid&#95;block.v:197](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L197) |
| ack | 1 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| rdata | 32 | clk&#95;i | pos | none | rstn&#95;i active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| set&#95;sp | 14 | clk&#95;i | pos | sync: rstn&#95;i active=0 value=14'b00000000000000 | derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$487) active=1 | [red&#95;pitaya&#95;pid&#95;block.v:119](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L119) |
| dat&#95;o | 14 | clk&#95;i | pos | none | none | [red&#95;pitaya&#95;pid&#95;block.v:333](../../../examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_pid_block.v#L333) |
<!-- GEN:END regs -->

<!-- GEN:BEGIN paths -->
## Paths

Timing assumes reset is deasserted. Delays are register depths (PLAN 8.3); kinds use the Decision 7 precedence. Gate names are unindexed structural annotations: condition timing not analyzed (stage-indexed conditions unavailable in v1). Module view: clock domains are symbolic (this module's clock ports); timing that requires instance binding depends on clock binding; parent context not applied. Scope: standalone.

| Path | Kind | Timing | Delays | Gated by | Enables | Domains | Alignment | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| addr → ack | exact | 1 clk | {1} | - | - | clk&#95;i:pos | aligned | - |
| addr → dat&#95;o | recurrent | ⟲ ≥2 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, shift (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| addr → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | filter&#95;on, highpass, shift (condition timing not analyzed) | - | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| addr → rdata | recurrent | ⟲ ≥1 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, pause&#95;i, shift (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1,2} |
| dat&#95;i → dat&#95;o | recurrent | ⟲ ≥4 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history; acyclic alternatives {4} |
| dat&#95;i → diff&#95;dat&#95;o | recurrent | ⟲ ≥0 | null | filter&#95;on, highpass (condition timing not analyzed) | - | clk&#95;i:pos | not applicable (recurrent) | first influence 0 clk, unbounded history; acyclic alternatives {0} |
| dat&#95;i → rdata | recurrent | ⟲ ≥4 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, pause&#95;i (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history |
| diff&#95;dat&#95;i → dat&#95;o | recurrent | ⟲ ≥4 | null | enable&#95;differential&#95;mode, int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history; acyclic alternatives {4} |
| diff&#95;dat&#95;i → rdata | recurrent | ⟲ ≥4 | null | addr, enable&#95;differential&#95;mode, int&#95;sum, pause&#95;i (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 4 clk, unbounded history |
| ren → ack | exact | 1 clk | {1} | addr (condition timing not analyzed) | - | clk&#95;i:pos | aligned | - |
| sync&#95;i → dat&#95;o | recurrent | ⟲ ≥3 | null | int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 3 clk, unbounded history |
| sync&#95;i → rdata | recurrent | ⟲ ≥2 | null | addr, int&#95;sum, pause&#95;i (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history |
| wdata → dat&#95;o | recurrent | ⟲ ≥2 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, shift (condition timing not analyzed) | addr, int&#95;sum, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| wdata → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | filter&#95;on, highpass, shift (condition timing not analyzed) | addr, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| wdata → rdata | recurrent | ⟲ ≥2 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, pause&#95;i, shift (condition timing not analyzed) | addr, int&#95;sum, pause&#95;i, wen | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2} |
| wen → ack | exact | 1 clk | {1} | addr (condition timing not analyzed) | - | clk&#95;i:pos | aligned | - |
| wen → dat&#95;o | recurrent | ⟲ ≥2 | null | enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, out&#95;max, out&#95;min, pause&#95;i, pid&#95;out, shift (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2,4,5} |
| wen → diff&#95;dat&#95;o | recurrent | ⟲ ≥1 | null | filter&#95;on, highpass, shift (condition timing not analyzed) | - | clk&#95;i:pos | not applicable (recurrent) | first influence 1 clk, unbounded history; acyclic alternatives {1} |
| wen → rdata | recurrent | ⟲ ≥2 | null | addr, enable&#95;differential&#95;mode, filter&#95;on, highpass, int&#95;sum, pause&#95;i, shift (condition timing not analyzed) | int&#95;sum, pause&#95;i | clk&#95;i:pos | not applicable (recurrent) | first influence 2 clk, unbounded history; acyclic alternatives {2} |
<!-- GEN:END paths -->

<!-- GEN:BEGIN warn -->
## Warnings

None.
<!-- GEN:END warn -->
