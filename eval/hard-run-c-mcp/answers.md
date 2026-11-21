# P15 hard set: answers (run C, with rtlviz MCP tools)

The file paths below are relative to `examples/pyrpl_src/pyrpl/fpga/rtl/`. All timing is in `clk_i` (= `adc_clk`) cycles and assumes reset is deasserted, which is the tools' stated assumption too.

What the tools returned:
- `rtl_ports` on the full config (verilog frontend) confirmed that the PID instances use their default parameters: FILTERSTAGES=4, FILTERSHIFTBITS=5, FILTERMINBW=10, GAINBITS=24, PSR=12, ISR=32, DERIVATIVE=0, ARBITRARY_SATURATION=1. `red_pitaya_dsp.v:321` gives no overrides.
- `rtl_path dat_i->dat_o` on `red_pitaya_pid_block` (standalone, slang, same default parameters) returned: kind=recurrent, first_influence=4, history=unbounded, acyclic_delays=[4], no bounded delay set. The segment first-influences were 4 (non-recurrent), then 5, 6, 7, 8, 9, 10, 11, 12, 13 (recurrent, gated by pause_i/ival_write/int_sum, filter_on/highpass, out_min/out_max).
- `rtl_path` on `red_pitaya_dsp` and on the full `red_pitaya_top` (`i_dsp.sum1 -> dac_dat_a`) failed with "module analysis timeout; timing unavailable", even with a larger timeout. `rtl_regmap` on the DSP was truncated and only reported partial address decodes (mask 0xffff/0xfffff, with aliases). It returned no PS mapping because no bus_base was supplied. The H4-H6 and H9 numbers therefore come from the RTL, cited by line.

## H1. pid0 with all filters disabled
When a stage has `filter_on=0`, the LPF stage is a combinational pass-through (`red_pitaya_lpf_block.v:74`). That makes `dat_i_filtered = dat_i` with 0 cycles.
- **Proportional path: 4 cycles.** The registers are `error` (pid:197-207), `kp_reg` (pid:218-227), `pid_out` (pid:311-325) and `out_buffer` (pid:332-341, present because ARBITRARY_SATURATION=1). This matches the tool's acyclic delay [4].
- **Integral path: first influence after 5 cycles.** The chain is `error` -> `ki_mult` (pid:248) -> `int_reg` (pid:249-256) -> `int_shr` (combinational, pid:261) -> `pid_out` -> `out_buffer`. The source comment "Integrator - 2 cycles delay" (pid:230) does not give the end-to-end figure.
- **Overall:** dat_i->dat_o has no single fixed latency. It is a P term delayed by exactly 4 cycles, plus an accumulator (`int_reg <= ki_mult + int_reg`, pid:256/260) whose response starts at 5 cycles and has unbounded memory. The tool reports it as "recurrent, first influence 4 clk, unbounded history, no bounded delay set".
- **Caveats:** the result is also gated by `pause_p`/`pause_i` (pid:105-107, 227, 260), by `ival_write` overriding the integrator, by integrator saturation (pid:251-254), and by output saturation (`pid_out` at pid:316-321, `out_min`/`out_max` at pid:334-339). There is no D path because DERIVATIVE=0 (pid:292-295).

## H2. pid0 with all four input-filter stages set to low-pass
- FILTERSTAGES=4 in the elaborated design. Each low-pass stage goes `signal_i` -> `delta` (reg, lpf:69) -> `y` (reg, lpf:70) -> `y_out` (combinational, lpf:60,74), so it costs at least 2 cycles. The 4 stages add 8 cycles.
- **Minimum through the proportional path: 4 + 8 = 12 cycles.** The integral path starts at 13. The tool's segment first-influences include 12 and 13.
- **There is no fixed latency.** Each stage is a first-order IIR (`y <= y + (delta << shift)`, so `y` feeds back on itself). The response therefore has unbounded history: 12 cycles is only the earliest influence, and the output then settles exponentially at a rate set by `shift`. The tool also marks the path recurrent with no bounded delay set.
- **How to configure it:** stage j is enabled by `set_filter[8j+7]`, highpass is `set_filter[8j+6]`, and the shift is `set_filter[8j+4:8j]` (filter_block:40-42). `set_filter` is PID register 0x120 (pid:140). In high-pass mode the output is `delta` instead, which is 1 cycle per stage.

## H3. pid0 after reset and the pause write
- **After reset P and I are running, not paused.** `pause_p = pause_pid_on_sync[1] & !sync_i` and `pause_i = pause_pid_on_sync[0] & !sync_i` (pid:105-107). The reset values are `pause_pid_on_sync = 3'b111` (pid:123) and the DSP's `sync = {8{1'b1}}` (dsp:275), with `sync_i = sync[0]` (dsp:325). So the pause terms are 0.
- **The pause write:** write **0x000000FE to 0x4030000C**. This is the DSP's shared sync register (dsp:281: offset 0x0C, any module field, `sync <= sys_wdata[7:0]`). It clears sync[0] and leaves sync[1..7] at their reset value of 1, so the other PIDs and IQs are untouched. In general, read-modify-write with `sync & ~1`.
  - Writing pid0's 0x4030012C would not pause anything, because the pause bits are already 1. They only take effect while `sync_i` is low.
  - The write also pulses pid0's `wen` with addr 0x000C (dsp:333). pid0 decodes nothing at that address, so it has no effect.
- **The P contribution while paused is zeroed, not held.** `kp_mult` is forced to 0 (pid:227), so `kp_reg` becomes 0 on the next clock.
- **The integrator while paused is frozen.** `int_sum = int_reg` (pid:260), so `int_reg` keeps its value. The frozen `int_shr` keeps contributing to `pid_sum`/`dat_o` (pid:325).
  - The saturation checks still apply, but with `int_sum == int_reg` they never trigger.
  - A write to 0x100 (`ival_write`) still loads the integrator while paused (pid:249).
  - `error` and `ki_mult` keep updating but are not accumulated.
  - D is not present (DERIVATIVE=0).

## H4. Reads of 0x40300010 and 0x403C0010
DSP offset 0x10 returns `{18'b0, output_signal[sys_addr[19:16]]}` (dsp:299). The result is 14 bits, **zero-extended** to 32 bits and registered into `sys_rdata`, even though the signals are two's-complement. Software must sign-extend bit 13 itself; for example, a negative value reads as 0x2000-0x3FFF.
- **0x40300010** has index 0, so it returns `output_signal[0] = output_direct[0]`, which is pid0's `dat_o` (dsp:327, 339).
- **0x403C0010** has index 0xC = 12 = DAC1 (`MODULES+4`, dsp:118). It returns `output_signal[12] = dat_a_o` (dsp:167): the DSP's saturated DAC channel 1 output, after `red_pitaya_saturate` (dsp:229-237).
- In both cases the case-0x10 decode takes priority over the module default branch (dsp:301).

## H5. pid0 dat_o to dat_a_o
**5 clock cycles.** `output_direct[0]` passes through these registers:
1. `presum1[0]` (pair 0/1, gated by `output_select[0] & OUT1`, dsp:214)
2. `presum1[8]` (= presum[0]+presum[1])
3. `presum1[12]` (= presum[8]+presum[9])
4. `presum1[14]` (= presum[12]+presum[13]) (dsp:218-221)
5. `sum1` (dsp:223)

After `sum1`, the combinational `red_pitaya_saturate` (BITS_IN=18, SHIFT=0, BITS_OUT=14; dsp:229-237, saturate:75-79) drives `dat_a_o`. The latency is fixed and non-recurrent.

**Enabling the route:** write **0x1 (OUT1) to 0x40300004**, which is `output_select[PID0]` (dsp:280; OUT1=2'b01 at dsp:128). Writing 0x3 (BOTH) routes it to both DACs. The reset value is OFF (dsp:244).

The tool could not confirm this count: `rtl_path` on red_pitaya_dsp timed out.

## H6. iq2 input from DAC1, and constant zero
- **DAC1 input:** write **0xC (decimal 12) to 0x40370000**. That is `input_select[7]`: offset 0x00, module field 7 (dsp:279). DAC1 = MODULES+4 = 12, and `output_signal[12] = dat_a_o` (dsp:118, 167).
- **Constant-zero input:** write **0xF** (NONE = 2^4-1 = 15, dsp:108), because `input_signal[j] = (input_select[j]==NONE) ? 0 : ...` (dsp:187).
- For reference, 13 = DAC2, and 14 = iq2's own `signal2_o` (dsp:428).
- This creates a feedback loop through the registered DAC sum pipeline. The loop is registered, not combinational.

## H7. Differential mode (bit 3 of 0x12C)
When `enable_differential_mode=1`, `error <= dat_i_filtered - diff_dat_i`, a 15-bit signed value, and `set_sp` is ignored (pid:202-205).
- **pid0:** `diff_dat_i = diff_output_signal[1]`, which is pid1's `dat_i_filtered` (dsp:316, pid:210). So pid0's error = (pid0's filtered input) − (pid1's filtered input).
- **pid2:** `diff_input_signal[2] = 14'b0` (dsp:318). So pid2's error is just its own filtered input; it is neither a difference nor setpoint-referenced.

Writing 0x12C also overwrites `pause_pid_on_sync` (bits 2:0, pid:143). Writing 0x8 would therefore disable pause-on-sync; write 0xF to keep the defaults.

## H8. Reading the scope's current timestamp
**No, not atomically.** The current timestamp is `ctr_value`, a 64-bit free-running counter that increments every `adc_clk` cycle (scope:269, 290). It is read as two independent 32-bit words:
- low word at **0x4010015C** (scope:905)
- high word at **0x40100160** (scope:906)

The scope is bus region 1 (`sys_cs = 1 << sys_addr[22:20]`, top:240; `sys_wen[1]`/`sys_ren[1]` at top:463-464).

There is no shadow or latch register. Each read samples the live counter, and the two bus reads are many cycles apart, so a carry between them can give a torn value. Software must use a high-low-high read and retry if the high word changed.

By contrast, `timestamp_trigger` (0x40100164 low / 0x40100168 high, scope:908-909) only changes on a trigger or on `adc_rst_do`, which latches `ctr_value` (scope:311-316). It is consistent if read while no trigger is happening. A scope reset write (0x40100000 bit 1, scope:617) snapshots the counter into it, but that also resets the acquisition.

## H9. sum1 (dsp) to dac_dat_a (top)
- **The path:** `sum1` is a register on `clk_i` = `adc_clk` (dsp:223, top:502). It goes through combinational `red_pitaya_saturate` to `dat_a_o` and `dac_a` (top:506). `dac_dat_a <= {dac_a[13], ~dac_a[12:0]}` is a register on `dac_clk_1x` (top:375-377).
- **Two different clock nets:** `adc_clk = BUFG(pll CLKOUT0)` and `dac_clk_1x = BUFG(pll CLKOUT1)` (top:327-328; pll.sv:59-60).
- **Not an asynchronous CDC:** both come from the same PLL with DIVIDE=8, phase 0.000 and duty 0.5 (pll.sv:33-41: CLKFBOUT_MULT=8, CLKIN 8 ns, so 125 MHz each). They are synchronous, related clocks of equal frequency and phase, so this is a related-clock transfer with no synchronizer needed.
- **Latency: 1 cycle** (sum1 at edge N, dac_dat_a at edge N+1).
- **The assumption:** the PLL primitive is phase-aligned, and BUFG skew is covered by Vivado's related-clock timing analysis. A structural tool that treats the Xilinx PLL as a blackbox would see two unrelated clock domains.
- After `dac_dat_a`, the ODDR on `dac_clk_1x` (top:386) adds the final output stage.
- **Tool result:** `rtl_path` for this path on the full design timed out ("timing unavailable"). The tool's warnings output was stale/truncated (shared freshness timeout after 30 s) and gave no CDC row for this path.

## H10. Writing 0x1234 to 0x40310100
Address decode: region 3 is the DSP; module field `sys_addr[19:16]=1` selects pid1 (`wen`, dsp:333); `addr=0x0100`. The DSP-level registers (0x00/0x04/0x0C) are not hit. Cycle by cycle, with `wen` sampled at edge T0 (`adc_clk`):
- **T0:** `set_ival <= wdata[15:0] = 0x1234` (pid:135), `ival_write <= 1` (pid:145-148), and `ack <= 1`. The DSP registers `sys_ack` one cycle later (dsp:301).
- **T1:** `ival_write=1`, so `int_reg <= {set_ival, 32'b0}` (pid:250). IBW=48 and the sign-extension field IBW-16-ISR is 0 bits wide, so `int_reg = 0x1234_0000_0000`. `ival_write` returns to 0.
- **T2:**
  - `pid_out <= sat(kp_reg + int_shr)`, where `int_shr = int_reg[47:32] = 0x1234 = 4660` (pid:261, 316-325). With kp=0 that is 4660, within ±8191, so it does not saturate.
  - With ki=0, `ki_mult=0` and `int_sum = int_reg`. No saturation is triggered (int_sum[48:47]=00), so `int_reg` holds 0x1234<<32. This is the same whether paused or not.
- **T3:** `out_buffer` is clamped to [out_min, out_max], which defaults to [-8192, 8191] (pid:130-131, 334-339). So `dat_o` = 0x1234 (+ the P term). The integrator value appears at the output 3 cycles after the write is sampled.

A later read of 0x40310100 returns `rdata <= int_shr` (pid:151), registered and then re-registered by the DSP (dsp:301). `int_shr` is a 16-bit signed wire assigned into the 32-bit `rdata`, so it is **sign-extended**: the read returns **0x00001234**. A negative integrator value would read as 0xFFFFxxxx. Unlike the DSP's 0x10 reads, this one is sign-extended, not zero-extended.
