# P15 run-b answers (with rtlviz)

1. **two_stage (W=16), clock cycles to reach b.** x to b takes 2 clk and y to b takes 2 clk (path through `a <= x + y` and then `b <= a * z`). z to b takes 1 clk (it goes straight into `b <= a * z`). rtlviz rates all three "exact", single clock `clk`. It marks output b as **misaligned** because its inputs arrive with different delays: b(t) = (x+y)(t-2) * z(t-1). Disclosure: this assumes reset is deasserted.

2. **ram_bypass analysed on its own, u to y.** There is no single number. rtlviz reports **unavailable**, because "memory write-to-read requires address, enable and collision modeling".
   - Bypass route (use_ram=0): exactly 1 clk (`bypass <= u`, then the mux). This is the only route rtlviz modeled.
   - RAM route (use_ram=1, gated by `use_ram`): u is written to `ram[waddr]` when `wen` is high. y reads `ram[raddr]` combinationally. So the delay is at least 1 clk after a write with `raddr == waddr`, and after that it is unbounded: the data stays until that address is written again. It depends on wen, waddr and raddr, which rtlviz does not model ("timing withheld: memory route via ram").
   - Output y alignment is "timing incomplete". (In `ram_bypass_tied_top`, use_ram is tied to 0, so only the 1 clk bypass applies. That is not the standalone case asked here.)

3. **cdc_acc, u to y.** There is no valid cycle count. rtlviz reports **unknown (CDC)** with the label "CDC | clk_a ≥1⟲ en, clk_b 1".
   - u goes into a recurrent accumulator on clk_a. It is enabled by `en`, first affects acc after at least 1 clk_a, and has unbounded history.
   - acc is then sampled by y on clk_b, an unrelated clock (1 clk_b).
   - The crossing clk_a to clk_b has no synchronizer ("different clock sources"), so the overall latency is withheld. The multi-bit unsynchronized capture can also be incoherent.

4. **accumulator, u to acc.** The kind is **recurrent**, so there is no fixed latency. u first affects acc 1 clk later (registered `acc <= acc + u`). Because of the feedback, every past sample of u stays in acc indefinitely (unbounded history, alignment not applicable). Assumes reset is deasserted; reset clears the history.

5. **fsm_counter, start accepted in IDLE until done asserted.** rtlviz `fsm` gives **12 + w clocks** (inferred), where w is the number of extra clocks spent waiting for `ready`. Per state:
   - IDLE: 1 clk. This is the cycle in which start=1 is sampled; the next edge goes to LOAD. IDLE itself waits without bound for start; that wait is not counted.
   - LOAD: 1 clk (exact). cnt is loaded with 9.
   - CALC: 10 clk. This is inferred from a counter: cnt counts down 9 to 0, and the state leaves on the clock after cnt==0.
   - WAIT_RDY: done = (state==WAIT_RDY) && ready is a **Mealy output (0 clk)**. If ready is already high, done is asserted in the first WAIT_RDY cycle (w=0). Otherwise it waits w extra clocks for ready, which is unbounded.
   - Counted from the accepting clock edge itself, done goes high 11 edges later (LOAD 1 + CALC 10), in the 12th cycle counting the accept cycle.
   - Assumes reset is deasserted. cnt is not reset, but LOAD always initializes it before CALC.

6. **PyRPL pid1 setpoint register.** `set_sp` in `red_pitaya_top.i_dsp.genblk2[1].i_pid`:
   - CPU address **0x40310104** (bus base 0x40000000 + RTL offset 0x310104; local offset 0x104).
   - Bits **[13:0]**, 14-bit setpoint. Access **R/W**.
   - rtlviz status is "partial: undecoded root address bits; aliases retained". The RTL mask is 0x7fffff, so the register also responds at aliased addresses.

7. **PyRPL pid0 ISR and D path.** pid0 (`i_dsp.genblk2[0].i_pid`) is instantiated without parameter overrides, so it uses the defaults that rtlviz resolved:
   - **ISR = 32.** The source comment says the official RedPitaya value is 18. The integrator width is IBW = ISR+16 = 48, and the value can be read back as RO at 0x40300204.
   - **The D path is not active: DERIVATIVE = 0.** The generate branch ties `kd_reg_s` to 0, so pid_sum = kp + integral only.
   - The `set_kd` register at 0x40300110 (R/W, bits [23:0]) still exists and can be written and read back, but it has no effect on the output. DSR=10 is also reported but unused.

8. **red_pitaya_top, what drives dac_dat_o and the latency from the DSP sum register.**
   - **Driver:** `dac_dat_o[13:0]` is driven by 14 Xilinx **ODDR** primitives (`oddr_dac_dat`, clocked by dac_clk_1x, reset by dac_rst). D1 = `dac_dat_b` and D2 = `dac_dat_a`, so the DDR output interleaves the two channels on one bus.
   - **Chain:** `i_dsp` registers `sum1`/`sum2` on clk_i = **adc_clk**. The `red_pitaya_saturate` instances `dac_saturate` (combinational) produce `dat_a_o`/`dat_b_o`, which become `dac_a`/`dac_b` in top. Top then registers `dac_dat_a/b <= {msb, ~rest}` (sign and offset conversion) on **dac_clk_1x**. That feeds the ODDR, which drives the pins.
   - **Latency:** a single number would be misleading.
     - The path crosses from adc_clk to dac_clk_1x. These are separate PLL outputs on separate BUFGs, and the RTL has no synchronizer.
     - In the RTL fabric there is 1 register stage (dac_dat_a/b on dac_clk_1x) after the sum register, plus the ODDR output register. The ODDR is a vendor blackbox ("implementation unavailable"), so its timing is not modeled. Under standard Xilinx ODDR behaviour it adds about one dac_clk_1x clock or half-cycle of DDR output delay. That is an outside assumption, not a tool fact.
   - **rtlviz limits:** rtlviz could not give a timing number here. Top-level timing is "unavailable: child red_pitaya_dsp analysis failed: module analysis timeout", and the `cone` query on dac_dat_o also timed out. The structure above comes from the generated top and dsp pages plus the RTL.

9. **two_stage testbench.** Saved at `C:\Users\siddh\Documents\Personal\rtlviz-workbench\p15\run-b\tb_two_stage.sv`.
   - It holds x=1, y=2, z=3 and releases reset between clock edges.
   - It checks b==0 after the 1st edge (a=3, b=0*3), **b==9 after the 2nd edge** (the 2-clk x/y path), and that b stays 9 after the 3rd edge. It then prints PASS or FAIL and calls `$finish`.
   - Compiled and run with `sim.sh` (iverilog -g2012): output was `PASS: b became 9 two clocks after reset release`, exit 0.

10. **gated_two_stage, when u affects y.** u affects y after exactly **2 clocks**. rtlviz reports exact 2 clk, gated by `select`. It also discloses "condition timing not analyzed", and the conditions are stage-specific:
    - **select = 1 at the first edge**, so that `a <= u` captures u rather than 0.
    - **select = 0 at the second edge**, so that `y <= a` passes a rather than 0.
    - So select must toggle from 1 to 0 between the two edges. If select is held constant (either 0 or 1), u never reaches y.
