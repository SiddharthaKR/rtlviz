# P15 hard set: baseline answers (manual RTL reading, no rtlviz)

All paths are relative to `examples/pyrpl_src/pyrpl/fpga/rtl/`. Parameters in the elaborated design:
the pid0..pid2 instances (`red_pitaya_dsp.v:320-341`) have no parameter overrides, so the
defaults apply: PSR=12, ISR=32, GAINBITS=24, DERIVATIVE=0, FILTERSTAGES=4, FILTERSHIFTBITS=5,
FILTERMINBW=10, ARBITRARY_SATURATION=1 (`red_pitaya_pid_block.v:66-78`). red_pitaya_dsp is
instantiated with no override, so MODULES=8 and LOG_MODULES=4 (`red_pitaya_dsp.v:55,95`; `red_pitaya_top.v:500`).
Below, "N cycles" means N rising edges of clk_i (adc_clk, 125 MHz) from a change on the input until it shows on the output.

## H1. pid0 latency with the filters disabled

With the filters off (`set_filter`=0, which is also the reset value at pid_block:128), each lpf stage is a
combinational pass-through: `signal_o = filter_on==0 ? signal_i : ...` (`red_pitaya_lpf_block.v:114`).
So the filter adds 0 cycles.

- **Proportional path: 4 cycles.** dat_i -> `error` reg (pid_block:197-207) [1] -> `kp_reg` (pid_block:218-227) [2]
  -> `pid_out` (pid_block:311-325, where pid_sum is combinational) [3] -> `out_buffer` (pid_block:332-341, because
  ARBITRARY_SATURATION=1) [4] = dat_o.
- **Integral path: 5 cycles to its first effect.** `error` [1] -> `ki_mult` reg (pid_block:248) [2] -> `int_reg`
  (pid_block:249-256) [3] -> `int_shr` (combinational, pid_block:261) -> `pid_out` [4] -> `out_buffer` [5].
- **Overall:** this is not a single fixed-latency pipeline. There are two parallel paths, P at 4 cycles and I at 5 cycles.
  The I path is also recursive: `int_reg` accumulates `int_sum = ki_mult + int_reg` every cycle (pid_block:260), so an input
  sample affects dat_o from cycle 5 onward indefinitely. Its effect only shows once the accumulated value carries into bits
  [47:32] (ISR=32 fractional bits, int_shr = int_reg[47:32]). The output also passes through two non-linear stages: the
  14-bit overflow saturation (pid_block:316-321) and the out_min/out_max clamp (pid_block:334-339). The derivative path does
  not exist because DERIVATIVE=0 (pid_block:292-295). The best summary is: P is a pure 4-cycle delay, I is an accumulator
  that first responds after 5 cycles, and the sum is saturated and clamped.

## H2. pid0 with all 4 input filter stages enabled as low-pass

Each `red_pitaya_lpf_block` low-pass stage has 2 registers in series: `delta <= signal_i - y_out` [1] and then
`y <= y + shifted_delta` [2]. The stage output is `y_out = y[MAXSHIFT+13:MAXSHIFT]` (lpf:100, 109-110, 114). There are
4 stages in cascade (FILTERSTAGES=4, `red_pitaya_filter_block.v:62-87`), giving 8 cycles. Adding the 4-cycle P path gives:

- **Minimum: 12 cycles** from dat_i to dat_o on the P path (13 on the I path).
- **The latency is not fixed.** Each stage is a first-order IIR accumulator, so the output is an exponential settling
  response, not a delayed copy of the input. MAXSHIFT = CLOG2(125e6/10) = 24 (lpf:92). The shift is
  set_filter[j*8+4:j*8], a 5-bit field clipped to 24 (lpf:101; filter_block:80). The increment
  `delta << shift` only reaches y_out's LSB (bit 24) after 2 cycles if |delta|*2^shift >= 2^24. That needs a large shift
  or a large step. With smaller shifts, y_out first moves several or many cycles later, and it settles with a time
  constant of about 2^(24-shift) cycles. So 12 is a lower bound, reached only at maximum bandwidth. The actual delay
  depends on the shift setting and the signal amplitude.

## H3. Are pid0's P and I actions running after reset? How to pause them

**They are running after reset.** `pause_p = pause_pid_on_sync[1] & !sync_i` and `pause_i = pause_pid_on_sync[0] & !sync_i`
(pid_block:105,107). Reset sets pause_pid_on_sync to 3'b111 (pid_block:123), but it also sets the DSP `sync` to all
ones (`red_pitaya_dsp.v:275`). pid0 gets sync_i = sync[0] (dsp:325), so pause = 1 & !1 = 0.

**Single write: address 0x4030000C, value 0x000000FE.** The DSP decodes `sys_addr[15:0]==16'h0C` into
`sync <= sys_wdata[7:0]` (dsp:281). This clears only sync[0] (pid0). Bits 1, 2 (pid1, pid2) and 5-7 (iq0-iq2) stay
at 1, so the other modules keep running. Bits 3 and 4 have no consumer, because the trigger and IIR blocks take no sync.
This assumes the other sync bits are still at their reset value of 1. Otherwise, read 0x4030000C and write back with
bit 0 cleared. At 0x4030000C, pid0's own wen is also asserted with addr 0x000C, but pid0 has no register there
(pid_block:135-143). Writing to pause_pid_on_sync (0x12C) alone cannot pause anything while sync=1.

**While paused:**
- **P contribution is forced to zero, not held.** `kp_mult = 0` when pause_p (pid_block:227), so `kp_reg` becomes 0 on the next edge.
- **Integrator is frozen.** `int_sum = int_reg` when pause_i (pid_block:260), so int_reg reloads its own value and no
  saturation branch fires. `int_shr` keeps adding its held value to the output.
- error and ki_mult keep updating but are ignored. A write to 0x100 (ival_write) can still load the integrator, because
  it has priority in pid_block:249.
- dat_o becomes the held integral term only, still saturated and clamped. There is no D term (DERIVATIVE=0).

## H4. CPU reads of 0x40300010 and 0x403C0010

The DSP region is sys_cs index 3 (`red_pitaya_top.v:240,526-528`). For any `sys_addr[15:0]==0x10`, the DSP returns
`{18'b0, output_signal[sys_addr[19:16]]}` (dsp:299). The returned value is registered: it comes from sys_rdata on the next clk_i edge.

- **0x40300010**: index 0 -> `output_signal[0] = output_direct[0]`. This is pid0's `dat_o`, i.e. its `out_buffer`
  (dsp:327,339; pid_block:341). It is 14-bit signed two's-complement data, **zero-extended** to 32 bits by an unsigned
  concatenation. A negative value such as -1 reads as 0x00003FFF, so software must sign-extend from bit 13.
- **0x403C0010**: index 0xC = 12 = MODULES+4 = DAC1 (dsp:118) -> `output_signal[12] = dat_a_o` (dsp:167). This is the DSP's
  channel-A output: `sum1` after `red_pitaya_saturate`, in 14-bit two's complement (dsp:229-237), before top's
  offset-binary conversion. It is also **zero-extended** to 32 bits (bits 31:14 = 0). Index 12 is above MODULES, but the
  0x10 branch is handled in the DSP itself and acks with sys_en, so the read returns this value rather than a module read.

## H5. Latency from pid0 dat_o to dat_a_o, and the register that enables the route

**5 cycles.** `output_direct[0]` -> `presum1[0]` [1] -> `presum1[8]` = p[0]+p[1] [2] -> `presum1[12]` = p[8]+p[9] [3]
-> `presum1[14]` = p[12]+p[13] [4] -> `sum1` [5] (dsp:202-226; CHANNELS=16, so the final node is presum1[14]).
After sum1, `red_pitaya_saturate` (BITS_IN=18, SHIFT=0, BITS_OUT=14) is purely combinational to `dat_a_o`
(dsp:229-237; saturate:75-79).

**Enable register:** write `output_select[0]` at **0x40300004** with value **1** (OUT1, bit 0) (dsp:128,280).
A value of 3 (BOTH) also routes to DAC1. Reset is OFF=0 (dsp:244). The select gates the term in presum1[0] (dsp:214).

## H6. iq2 input selection

iq2 is module 7. Its input mux is `input_select[7]`, written at `sys_addr[15:0]==0x00` with the module index in
bits [19:16], using wdata[3:0] (dsp:279).

- **DAC channel 1 output: write 0x40370000 = 0x0000000C** (DAC1 = MODULES+4 = 12, dsp:118). This selects
  `output_signal[12] = dat_a_o` (dsp:167,187).
- **Constant zero: write 0x40370000 = 0x0000000F** (NONE = 2**4-1 = 15, dsp:108). With NONE, `input_signal` is forced
  to 14'b0 (dsp:187).
- Do not use 14 for zero: it selects `output_signal[14]`, which is iq2's own `signal2_o` (dsp:428). 13 selects DAC2.

## H7. The error signal in differential mode

Bit 3 of 0x12C is `enable_differential_mode` (`{enable_differential_mode,pause_pid_on_sync} <= wdata[3:0]`, pid_block:143).
In that mode, `error <= dat_i_filtered - diff_dat_i` replaces `dat_i_filtered - set_sp`, so the setpoint is ignored
(pid_block:202-205). The result is a 15-bit signed register.

- **pid0:** `diff_dat_i = diff_output_signal[1]`, which is **pid1's filtered input** (dsp:316; pid_block:210). So
  error = pid0's filtered dat_i - pid1's filtered dat_i, each after its own 4-stage input filter.
- **pid2:** `diff_dat_i = 14'b0` (dsp:318). So error = pid2's filtered dat_i - 0: just its own filtered input,
  with no setpoint subtracted.

## H8. Reading a consistent 64-bit current timestamp from the scope

**No, not atomically.** The scope is sys_cs index 1, at 0x40100000 (top:240,463-465). The free-running counter
`ctr_value` (64 bits, +1 every adc_clk, reset only by adc_rstn; scope:269,280,290) is exposed as two independent words:
- **0x4010015C** = ctr_value[31:0] (scope:905)
- **0x40100160** = ctr_value[63:32] (scope:906)

Each word is a separate bus read of the live counter. There is no shadow register or latch that snapshots the high word
when the low word is read. The counter advances at 125 MHz between the two transactions, so if the low word wraps
(every 2^32 cycles, about 34.4 s) between the reads, the two halves come from different counts. That gives a torn result
off by about 2^32. Software has to work around this, for example by reading hi, lo, hi and retrying if hi changed.
`timestamp_trigger` (0x40100164 low / 0x40100168 high, scope:908-909) is different: it is a captured snapshot
(scope:313,316), stable unless a new trigger or reset rewrites it. It is consistent only in that sense, and it is the
trigger time, not the current time.

## H9. From sum1 to dac_dat_a: clock crossing and latency

The path is: `sum1` (DSP register, clk_i = adc_clk; top:502) -> combinational `red_pitaya_saturate` -> `dat_a_o` ->
`dac_a` (top:506) -> `dac_dat_a <= {dac_a[13], ~dac_a[12:0]}` on **posedge dac_clk_1x** (top:375-377).

**It crosses between two different clock nets, but they are synchronous, related clocks, not an asynchronous CDC.**
- adc_clk = BUFG(pll CLKOUT0) and dac_clk_1x = BUFG(pll CLKOUT1) (top:327-328; pll.sv:59-60).
- Both come from the same PLLE2_ADV, with CLKFBOUT_MULT=8 and DIVCLK_DIVIDE=1 (pll.sv:33-34).
- CLKOUT0_DIVIDE=8, phase 0.0 and CLKOUT1_DIVIDE=8, phase 0.0 (pll.sv:36-40). CLKIN1_PERIOD is 8 ns (pll.sv:54).
- So both are 125 MHz, phase-aligned outputs of one PLL. Static timing analysis times the path as an ordinary single-cycle path; no synchronizer is needed or present.

**Latency: 1 cycle** (sum1 -> dac_dat_a at the next edge), assuming the PLL settings above. The ODDR (top:386, D2=dac_dat_a,
clocked by dac_clk_1x) adds one more register stage to the pin. The reset domains differ: adc_rstn (top:335-336) versus
dac_rst (top:339-340), and dac_dat_a has no reset. With `digital_loop`, dac_a also feeds back to adc_a (top:367).

## H10. Writing 0x1234 to 0x40310100

0x40310100 is DSP index 1 = **pid1**, offset 0x100. pid1 gets `wen = sys_wen & addr[19:16]==1` (dsp:333).
IBW = ISR+16 = 48.

- **Edge E0 (write cycle, wen=1):** `set_ival <= wdata[15:0] = 0x1234` (pid_block:135). `ival_write <= 1` (pid_block:145-146).
  Also `ack <= 1` and `rdata <= int_shr` (the old value).
- **Edge E1:** ival_write=1, so `int_reg <= {set_ival, 32'b0} = 48'h1234_0000_0000` (pid_block:249-250). The
  sign-extension replication `{IBW-16-ISR{..}}` has width 0. ival_write returns to 0.
- **Edge E2:** `int_shr = int_reg[47:32] = 0x1234` (pid_block:261) enters pid_sum. `pid_out <= kp_reg + 0x1234`
  (+ kd 0). 0x1234 = 4660 is below 8191, so it does not saturate unless the P term pushes it over. With Ki=0,
  ki_mult=0, so `int_sum = int_reg` and the integrator holds 0x1234_0000_0000 from now on (it also holds if paused).
- **Edge E3:** `out_buffer <= clamp(pid_out, out_min, out_max)` -> dat_o (pid_block:333-341). Including the bus write
  cycle, the loaded value reaches dat_o after 4 edges.

**Later read of 0x40310100 returns 0x00001234.** `rdata <= int_shr` (pid_block:151). int_shr is a **16-bit signed** wire
(pid_block:240), assigned to the 32-bit rdata, so it is **sign-extended** from bit 15. 0x1234 is positive, so the
upper half is 0. A negative value written, such as 0x8000, would read back 0xFFFF8000. The read is not the raw written
register: it is int_reg[47:32], so it would drift if Ki != 0. The read data is registered in pid_block (rdata) and
again in the DSP (`sys_rdata <= module_rdata[1]`, ack from module_ack[1], dsp:301), so it takes 2 clk_i cycles.
