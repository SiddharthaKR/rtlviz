# P15 run-a answers (baseline, manual RTL reading)

1. **two_stage (W=16).** x → b: 2 cycles. y → b: 2 cycles. z → b: 1 cycle. x and y are summed into `a` on the first edge (`a <= x+y`), and `b <= a*z` uses that `a` on the next edge. z feeds the stage-2 multiply directly. While rst is high both registers are held at 0.

2. **ram_bypass on its own.** No single number fits, because y comes from two paths selected by `use_ram`:
   - use_ram=0 (bypass path): 1 cycle (`bypass <= u`, then a combinational mux to y).
   - use_ram=1 (RAM path): at least 1 cycle. With wen=1, u is written to `ram[waddr]` on one edge. The read is asynchronous (`ram[raddr]`), so y shows it in the next cycle if raddr==waddr. The data then stays in RAM until it is overwritten, so u can reach y any number of cycles later. The upper bound depends on the address and write sequence.
   - Both paths have 1 register stage. On the RAM path the latency is 1 cycle minimum with no upper bound, and it depends on wen, waddr, raddr and use_ram. (In `ram_bypass_tied_top`, use_ram=1'b0, so only the 1-cycle bypass path is live there.)

3. **cdc_acc.** No single cycle count is valid.
   - u → acc: 1 `clk_a` cycle, and only when en=1. acc is an accumulator (`acc <= acc + u`), so each sample of u stays in acc indefinitely.
   - acc → y: 1 `clk_b` register. clk_a and clk_b are separate clocks with no stated relationship. This is a multi-bit crossing with no synchroniser (no handshake or gray code), so y can capture a metastable or mixed value.
   - Overall: at least 1 clk_a edge with en=1, then the next clk_b edge. The delay in absolute time, or in either clock's cycles, cannot be stated as one number. Also, acc has no reset, so it starts as X.

4. **accumulator.** u first affects acc 1 cycle later (one register, `acc <= acc + u`, with rst=0). Because acc feeds back into itself, every past u stays in acc until the next rst (in modular W-bit arithmetic). So the latency is 1 cycle, but the effect lasts indefinitely; there is no finite "latency to settle".

5. **fsm_counter.** Count from the clock edge where start=1 is sampled in IDLE (E0):
   - IDLE → LOAD at E0: the 1 accept cycle.
   - LOAD: 1 cycle. At E1 it sets cnt=9 and goes to CALC.
   - CALC: 10 cycles. cnt goes 9→0 at E2..E10 (9 decrements), and at E11 cnt==0 is seen and the state goes to WAIT_RDY.
   - WAIT_RDY: `done = (state==WAIT_RDY) && ready` is combinational (Mealy). It goes high in the first WAIT_RDY cycle if ready=1; otherwise it waits for ready with no bound. It lasts 1 cycle, because the next edge with ready=1 returns to IDLE.
   - Total: state==WAIT_RDY 11 clock edges after the accepting edge (1 LOAD + 10 CALC after the IDLE→LOAD edge). That is the 12th cycle when you count the accept cycle as cycle 1. done is asserted in that cycle only if ready=1, and later if ready is low. A minimum of 11 edges after acceptance, with no upper bound because of ready.

6. **PyRPL pid1 setpoint.** The address is **0x40310104**: CPU base 0x40000000, plus DSP slot 3 in red_pitaya_top (`sys_addr[22:20]=3`, so 0x00300000), plus module 1 in red_pitaya_dsp (`sys_addr[19:16]=1`, so 0x00010000), plus register offset 0x104 in red_pitaya_pid_block. Bit field: **[13:0]** (`set_sp <= wdata[13:0]`, 14-bit signed two's complement). Access: **read/write**. A read returns `{18'b0, set_sp}`, zero-extended rather than sign-extended, so software must sign-extend bit 13. Bits 31:14 read 0 and are ignored on write. The reset value is 0.

7. **pid0 in red_pitaya_dsp.** The `i_pid` instances in the generate loop (j=0..2) have no parameter overrides, so they use the module defaults: **ISR = 32** (the code comment notes that official Red Pitaya uses 18). That gives IBW=48, and `int_shr = int_reg[47:32]`. **D path: not active.** DERIVATIVE defaults to 0, so the generate `else` branch ties `kd_reg_s` to 0 in `pid_sum`. The Kd register (offset 0x110) can still be written and read back, but it has no effect on the output. The DSR=10 readback at 0x208 is also meaningless.

8. **dac_dat_o in red_pitaya_top.** It is driven by the Xilinx `ODDR oddr_dac_dat[13:0]` array (C=dac_clk_1x, D1=dac_dat_b, D2=dac_dat_a, R=dac_rst, CE=1).
   - `dac_dat_a/b` are registers on dac_clk_1x. Each one stores `{dac_x[13], ~dac_x[12:0]}`, which turns signed data into offset binary with negative slope.
   - `dac_a/dac_b` are `i_dsp.dat_a_o/dat_b_o`, the outputs of the combinational `red_pitaya_saturate` (BITS_IN 18 → 14, SHIFT 0) applied to the `sum1/sum2` registers.

   From the DSP output sum register (`sum1`/`sum2`, on adc_clk) to the pins there are **2 register stages** (dac_dat_x, then the ODDR), so 2 dac_clk_1x cycles. The ODDR's DDR_CLK_EDGE is not set, so it defaults to OPPOSITE_EDGE. Under that default, channel B (D1) goes out in the high phase of the clock and channel A (D2) in the low phase, about half a cycle later. So channel A is about 2.5 cycles to the pin and channel B about 2. These counts assume the ODDR's standard behaviour; it is a black-box primitive in this source.
   - Clock caveat: sum1/2 are clocked by adc_clk and the DAC registers by dac_clk_1x. Both come from the same PLLE2 (CLKOUT0 and CLKOUT1, each with divide 8 and phase 0, so 125 MHz), but through separate BUFGs. The crossing is therefore synchronous and phase-aligned rather than a true CDC. Treating it as 1 cycle per stage relies on that.
   - Upstream of sum1 there are more registers in the DSP adder tree (presum pairs, two more tree levels, then sum), so a module's `output_direct` is 4 cycles before sum1.

9. **Testbench.** Saved as `C:\Users\siddh\Documents\Personal\rtlviz-workbench\p15\run-a\tb_two_stage.sv`. It holds x=1, y=2, z=3 and keeps rst high for 2 edges. It checks b==0 after the 1st edge following reset release, b==9 after the 2nd edge, and that b is still 9 after the 3rd. It prints PASS or FAIL and calls `$finish`. Running it with sim.sh (iverilog -g2012 with two_stage.sv) gave `PASS: b == 9 two clocks after reset release` and exit=0.

10. **gated_two_stage.** u can reach y only after **2 clocks** and only by the path u → a → y:
    - At edge t, select must be 1 so that `a <= u` (otherwise a gets 0).
    - At edge t+1, select must be 0 so that `y <= a` (otherwise y gets 0).

    So u affects y two clocks later only when select is 1 at the first edge and 0 at the following edge. If select stays constant, u never reaches y: with select=1, y is always 0; with select=0, a is always 0, so y becomes 0. There is no 1-cycle path from u to y.
