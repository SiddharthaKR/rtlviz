# P15 hard set: answers (run-b2)

Elaborated parameters: `red_pitaya_dsp` instantiates `red_pitaya_pid_block` with no overrides (red_pitaya_dsp.v:321), so pid0..pid2 use the defaults: PSR=12, ISR=32, GAINBITS=24, DERIVATIVE=0, FILTERSTAGES=4, FILTERSHIFTBITS=5, FILTERMINBW=10, ARBITRARY_SATURATION=1 (red_pitaya_pid_block.v:66-78). The DSP uses MODULES=8 and LOG_MODULES=4. File names below are short for `examples/pyrpl_src/pyrpl/fpga/rtl/*`.

What rtlviz gave and where it stopped:
- `path red_pitaya_pid_block` (pid_block + filter_block + lpf_block + saturate, slang) worked.
- `regmap --config examples/pyrpl.yaml --bus-base 0x40000000` worked (249 entries).
- `path red_pitaya_dsp` failed with "module analysis timeout; timing unavailable", even with `--timeout 800`. `--no-budget` is rejected in v1.
- `warnings --config examples/pyrpl.yaml` failed with "fixed-point source matching failed (pyslang 11.0.0): VariableDeclarator" on red_pitaya_top.v.

So H5 and H9 timing comes from reading the RTL by hand, and the tool did not confirm it.

## H1. pid0, all input-filter stages disabled

- **Proportional path: 4 cycles.** rtlviz reports `first_influence 4` and `acyclic_delays [4]`. The chain is:
  - the filter is a combinational bypass when filter_on=0 (lpf_block.v:114);
  - error register (pid_block.v:197-207), cycle 1;
  - kp_reg (pid_block.v:218-227), cycle 2;
  - pid_out sum and saturate (pid_block.v:311-325), cycle 3;
  - out_buffer, the arbitrary-saturation stage, because ARBITRARY_SATURATION=1 (pid_block.v:331-341), cycle 4.
- **Integral path: 5 cycles to first influence.** rtlviz has a recurrent segment with first_influence 5. The chain is error (1), ki_mult (2) (pid_block.v:248), int_reg (3) (pid_block.v:249-256), then int_shr feeds pid_sum combinationally, then pid_out (4), then out_buffer (5).
  - The source comments ("Integrator - 2 cycles", "Sum ... 1 cycle", pid_block.v:230, 299) leave out the error stage and the out_buffer stage.
- **Overall: there is no single fixed latency.** rtlviz labels dat_i→dat_o `kind: recurrent`, `history: unbounded`, and output alignment "not_applicable (recurrent)". The fastest influence is 4 cycles (P). The integrator feeds back on itself (`int_sum = ki_mult + int_reg`, pid_block.v:260), so every past input keeps contributing.
  - rtlviz lists the gates/enables as pause_i, ival_write, int_sum saturation, enable_differential_mode, out_min/out_max, filter_on/highpass.
  - Its disclosures: timing assumes reset is deasserted, condition timing was not analysed, and the module was analysed standalone (parent context not applied).
  - DERIVATIVE=0, so there is no D path (pid_block.v:292-295).

## H2. pid0, all 4 input-filter stages enabled as low-pass

- **Minimum proportional path: 12 cycles.** rtlviz lists a segment path with first_influence 12.
  - Each low-pass stage adds 2 registers: `delta <= signal_i - y_out`, then `y <= y + (delta<<shift)`, with output `y_out = y[MAXSHIFT+13:MAXSHIFT]` (lpf_block.v:100-114).
  - Four stages (filter_block.v:70-87) give 8 cycles, plus the 4 cycles from H1, giving 12.
  - Through the integrator it is 13.
- **There is no fixed latency.** Each stage is a first-order IIR: y feeds back on itself, and y_out feeds back into delta. rtlviz reports the path as recurrent with unbounded history.
  - 12 cycles is only the earliest structural influence.
  - How large the response is depends on the per-stage shift (set_filter bits [j*8+4:j*8], clamped to MAXSHIFT=24 for MINBW=10, lpf_block.v:92, 101). A small step can take many more cycles to show up in the 14-bit y_out.
  - For comparison, a high-pass stage uses `delta` directly, so it costs 1 cycle per stage (the highpass bit is set_filter bit 6 of each byte, filter_block.v:82).

## H3. Pausing pid0's P and I actions

- **After reset, P and I are running.**
  - `pause_pid_on_sync` resets to 3'b111 (pid_block.v:123). This only selects which gains are paused *while sync is low*.
  - `pause_i = pause_pid_on_sync[0] & !sync_i` and `pause_p = pause_pid_on_sync[1] & !sync_i` (pid_block.v:105-107).
  - The DSP `sync` register resets to 8'hFF (dsp.v:275); the regmap confirms reset 8'b11111111. So sync_i=1 and nothing is paused.
- **The write: 0x4030000C ← 0x000000FE.**
  - This clears sync[0] (pid0) and keeps sync[7:1]=1, so pid1..3, IIR and IQ0-2 are unchanged.
  - `sync` is one 8-bit register shared by the whole DSP (dsp.v:281). Its address decode ignores sys_addr[19:16]: the regmap gives mask 0x70FFFF, so 0x403x000C aliases.
  - If software has changed other sync bits, do a read-modify-write (it is R/W at the same address, dsp.v:298).
  - This works with pid0's 0x4030012C left at its reset value (bits 1:0 = 1).
- **While paused:**
  - **P term:** `kp_mult` is forced to 0 (pid_block.v:227), so kp_reg becomes 0 on the next clock. The P contribution is zero, not held.
  - **Integrator:** `int_sum = int_reg` (pid_block.v:260), so int_reg holds its value. The frozen integrator keeps driving the output through int_shr.
  - ki_mult keeps computing but is not added.
  - A write to 0x40300100 (ival_write) still overrides and loads the integrator (pid_block.v:249).
  - D is not built (DERIVATIVE=0).

## H4. Reads of 0x40300010 and 0x403C0010

The DSP decodes offset 0x10 itself (dsp.v:299) and returns `{18'b0, output_signal[sys_addr[19:16]]}`. Both reads are 14 bits, zero-extended (not sign-extended) to 32 bits, so software must sign-extend from bit 13. Each read comes back one clock after the request, from the registered sys_rdata.

- **0x40300010 returns pid0's output.** Index 0 gives output_signal[0] = output_direct[0] (dsp.v:339), which is pid0's `dat_o`, the out_buffer register. The regmap entry is "output_direct[0], 14 bit, RO", with no sign-copy bits.
- **0x403C0010 returns the DSP's DAC-channel-1 output.** Index 12 = MODULES+4 = DAC1, so output_signal[12] = `dat_a_o` (dsp.v:118, 167). That is the saturated sum1. The regmap entry is "output_signal[12], 14 bit, RO".

## H5. pid0 dat_o to dat_a_o

- **5 clock cycles.** I read this from source; the rtlviz DSP timing timed out.
  - output_direct[0] → presum1[0] (cycle 1, dsp.v:214)
  - → presum1[8] (cycle 2)
  - → presum1[12] (cycle 3)
  - → presum1[14] (cycle 4) (tree at dsp.v:218-221)
  - → sum1 (cycle 5, dsp.v:223)
  - → red_pitaya_saturate, which is purely combinational (saturate.v:75), → dat_a_o (dsp.v:229-237).
- **Enabling register: output_select[0] at 0x40300004 ← 1** (OUT1, dsp.v:128, 280). Writing 3 (BOTH) also routes to DAC1. The reset value is OFF (0) (dsp.v:244).

## H6. iq2 input selection

- **DAC channel 1 as input: write 0x40370000 ← 0xC (12 = DAC1).** This is input_select[7]; DAC1 = MODULES+4 (dsp.v:118). input_signal[7] = output_signal[12] = dat_a_o (dsp.v:167, 187, 279).
- **Constant-zero input: write 0xF (NONE = 2^4-1 = 15).** input_signal is then 14'b0 (dsp.v:108, 187).
- input_select is 4 bits wide, and upper wdata bits are ignored.

## H7. `error` in differential mode

The diff input is chosen by `enable_differential_mode`, which is 0x12C bit 3 (pid_block.v:143, 202-205).

- **pid0:** error = pid0's own filtered input − pid1's filtered input. Here diff_dat_i = diff_output_signal[1] = pid1's `dat_i_filtered` (dsp.v:316, pid_block.v:210). pid1's filtered input is the output of pid1's own input filter, applied to whatever pid1's input_select chooses.
- **pid2:** diff_input_signal[2] is tied to 14'b0 (dsp.v:318). So error = pid2's filtered input − 0, which is just its filtered input. The setpoint is ignored, so there is no difference at all.

In both cases the result is registered (1 cycle) into the 15-bit `error`.

## H8. Reading the scope's current 64-bit timestamp

**No. There is no atomic or consistent read of the current timestamp.**

- `ctr_value` is a free-running 64-bit counter that increments every adc_clk cycle (scope.v:290).
- It is read as two separate 32-bit words (scope.v:905-906; regmap entries ctr_value[31:0] and ctr_value[63:32]):
  - **0x4010015C** = low word;
  - **0x40100160** = high word.
- Each read samples the live counter at a different clock. Nothing latches the other half on the first read, and the system bus is 32 bits.
- A carry from bit 31 into bit 32 (about every 2^32 cycles, ~34 s at 125 MHz) can occur between the two reads, giving a torn value. Software has to use a hi-lo-hi retry loop.
- By contrast, `timestamp_trigger` (0x40100164 low / 0x40100168 high) is a snapshot of ctr_value latched on trigger or on adc_rst_do (scope.v:313, 316). It reads consistently as long as no new trigger or reset happens between the two reads.

## H9. sum1 to dac_dat_a in red_pitaya_top

**Structurally this crosses clock nets, but it is a synchronous crossing of 1 clock cycle.** rtlviz could not confirm this: `warnings` failed on red_pitaya_top.v and the DSP path timed out.

- sum1 is registered on i_dsp.clk_i = `adc_clk` (top.v:502, dsp.v:223).
- It passes combinationally through red_pitaya_saturate to dat_a_o, then `dac_a` (top.v:506).
- `dac_dat_a` is registered on `dac_clk_1x`: `dac_dat_a <= {dac_a[13], ~dac_a[12:0]}` (top.v:375-377).
- **Why it is synchronous:**
  - adc_clk = BUFG(CLKOUT0) and dac_clk_1x = BUFG(CLKOUT1) of the same PLL (top.v:327-328, pll.sv:59-60).
  - Both use DIVIDE=8 and PHASE=0.0 (pll.sv:36-41), with CLKFBOUT_MULT=8 and DIVCLK_DIVIDE=1. So they have the same frequency (125 MHz from a 125 MHz input) and are phase-aligned.
  - A CDC checker that treats different clock nets as different domains will flag this. In practice it is a synchronous, same-frequency, related-clock transfer with no synchronizer, and it relies on the PLL's phase alignment and STA.
- **One more stage:** the ODDR (top.v:386) adds a further dac_clk_1x stage before the dac_dat_o pin.

## H10. Software writes 0x1234 to 0x40310100

0x40310100 is pid1 (sys_addr[19:16]=1), local offset 0x100. The regmap shows it as set_ival (WO) for writes and int_shr (RO) for reads, at the same address.

**Cycle by cycle** (edges after the bus write is presented; wen is combinational from sys_wen, dsp.v:333):

- **Edge 1:** set_ival ← 0x1234 (wdata[15:0]; wdata[31:16] is ignored), and the pulse ival_write ← 1 (pid_block.v:135, 145-148).
- **Edge 2:** ival_write has priority, so `int_reg ← {set_ival, 32'b0}` = 0x1234_0000_0000.
  - This is 48-bit, IBW=ISR+16=48. The sign-extension field has zero width because IBW-16-ISR=0 (pid_block.v:236, 249-250).
  - The fractional bits are cleared. int_shr = int_reg[47:32] = 0x1234 (combinational, pid_block.v:261).
  - ival_write drops back to 0.
- **Edge 3:** pid_out ← sat(kp_reg + 0x1234). With no P term that is 0x1234 (4660 < 8191, so no saturation) (pid_block.v:311-325).
- **Edge 4:** dat_o = out_buffer ← clamp(pid_out, out_min, out_max) (pid_block.v:333-340).
- **Afterwards:** with Ki=0, ki_mult = error × 0 = 0, so int_sum = int_reg and the integrator holds 0x1234_0000_0000 indefinitely. If pid1 is paused, it holds anyway.

**A later read of 0x40310100 returns 0x00001234.**

- The read returns `int_shr`, the live top 16 bits of the integrator, not the written set_ival (pid_block.v:151).
- int_shr is a signed 16-bit value, sign-extended into the 32-bit rdata. The regmap shows read_copies of source bit 15 into bus bits 16-31.
- So a positive value reads as 0x00001234. A negative write such as 0x8000 would read back as 0xFFFF8000.
- The read data is registered twice: pid rdata, then DSP sys_rdata through the default branch (dsp.v:301).
