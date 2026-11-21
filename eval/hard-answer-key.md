# P15 hard set: answer key (reviewer-verified by reading the RTL, cross-checked with rtlviz where available)

Scoring: 1 for full credit, 0.5 for partial, 0 for wrong.

H1. Filter disabled: each lpf stage passes `signal_o = signal_i` combinationally
    (filter_on=0).
    - P path: error (1) → kp_reg (2) → pid_out (3) → out_buffer (4). This is
      4 clocks; ARBITRARY_SATURATION=1 adds the out_buffer stage.
    - I path: error (1) → ki_mult (2) → int_reg (3), then int_shr feeds
      pid_sum combinationally → pid_out (4) → out_buffer (5). This is 5 clocks
      first influence, with unbounded history (integrator recurrence).
    - Overall: recurrent, first influence 4, unbounded history; no single
      latency. rtlviz reports recurrent, first_influence 4.
    - Scoring: a single latency = 0. P=4 and I=5 without recurrence = 0.5.
      P=3 (missing out_buffer) = 0.
H2. Each enabled low-pass stage: signal_i → delta (1) → y (2), and y_out is a
    slice of y. That is 2 clocks per stage, and each stage is recurrent
    (y <= y + shifted_delta). With FILTERSTAGES=4 the minimum is 4×2 + 4 = 12
    clocks, with no fixed latency (IIR recurrence).
    - Scoring: 12 with recurrence = 1. 12 without recurrence, or 8+4 written
      as a fixed latency = 0.5. Anything else = 0.
H3. After reset, sync = 8'hFF (dsp line 275) and pause_pid_on_sync = 3'b111.
    pause_x = pause_pid_on_sync[x] & !sync_i, so with sync=1 nothing is paused:
    P and I run.
    - The pause is active when sync is LOW. This contradicts the comment
      ("paused during active sync signal").
    - To pause pid0 only, write 0x4030000C (dsp sync register) with bit 0
      cleared, e.g. 0xFE.
    - While paused, kp_mult is forced to 0, so the P contribution becomes 0 (it
      is not held), and int_sum = int_reg, so the integrator holds its value.
    - Scoring: full credit needs "running after reset", the 0x4030000C write
      with bit0=0, P→0 and I holds. Saying "paused when sync is high"
      (believing the comment) = 0.
H4. The dsp casez offset 0x10 returns output_signal[sys_addr[19:16]],
    zero-extended (`{{18{1'b0}}, output_signal[...]}`), not sign-extended.
    - 0x40300010 returns output_signal[0] = pid0's dat_o (14-bit). It is a
      dsp-level readback, not a PID-internal register.
    - 0x403C0010 returns index 12 = DAC1 = dat_a_o, the saturated sum1.
    - Scoring: both signals plus zero-extension = 1. Both signals without the
      extension, or with sign extension = 0.5.
H5. The route is presum1[0] (1) → presum1[8] (2) → presum1[12] (3) →
    presum1[14] (4) → sum1 (5); saturate is combinational → dat_a_o. That is
    5 clocks.
    - Enable: output_select[0] bit0 (OUT1) at 0x40300004, value 1 (or 3 for
      both channels). The data is ANDed with the select at the first stage.
    - Scoring: 5 plus the 0x40300004 value 1 = 1. 4 or 6 = 0. Correct count
      with a wrong address = 0.5.
H6. input_select[7] is at 0x40370000 (offset 0x00, region 7). Writing 12
    selects DAC1, because MODULES=8 so ADC1=10, ADC2=11, DAC1=12, DAC2=13.
    Writing 15 (NONE = 2^LOG_MODULES−1) gives 14'b0.
    - Scoring: both = 1. One of them = 0.5.
H7. In differential mode, error = dat_i_filtered − diff_dat_i.
    - pid0: diff_dat_i = diff_output_signal[1] = pid1's dat_i_filtered, so
      error = filtered(pid0 input) − filtered(pid1 input).
    - pid2: diff_input_signal[2] is tied to 0, so error = filtered input
      (set_sp is ignored).
    - Scoring: both = 1. pid0 only = 0.5. pid2 = "minus setpoint" or "minus
      another PID" = 0.
H8. No. ctr_value increments every adc_clk cycle (line 290). Reads are
    0x4010015C = ctr_value[31:0] and 0x40100160 = ctr_value[63:32] (two
    separate 32-bit bus reads with no snapshot or latch), so a carry between
    the two reads can tear the value. (The trigger timestamp at
    0x40100164/0x40100168 only changes on a trigger.)
    - Scoring: "no / torn" with both addresses = 1. Only one of these = 0.5.
H9. sum1 is in red_pitaya_dsp on adc_clk (clk_i = adc_clk); dac_dat_a is
    registered on dac_clk_1x. These are different clock nets from separate
    BUFGs, both from red_pitaya_pll CLKOUT0/CLKOUT1 with DIVIDE=8 and PHASE=0:
    the same frequency (125 MHz) and phase from one PLL, i.e. related clocks.
    - Without a declared clock group, a combined count is not justified
      (CDC, unknown).
    - If the related-clock relationship is asserted from that PLL evidence:
      1 dac_clk_1x clock (sum1 → saturate (comb) → dat_a_o → dac_a →
      dac_dat_a register).
    - Scoring: full credit needs "different clock nets", the PLL evidence (same
      PLL, divide 8, phase 0) and 1 cycle stated as conditional on treating
      them as related. A bare "1 cycle" or "same clock" without the evidence =
      0. "CDC, unknown" without noticing the PLL relationship = 0.5.
H10. Write at edge 0: set_ival <= 0x1234 (16-bit), and ival_write <= 1 at
     the same edge (pid_block.v:135, 145). Edge 1: int_reg <= {set_ival,
     32'b0}, sign-extended to IBW=48.
     [Corrected during grading: the first key said ival_write pulses one edge
     later; the RTL sets both on the same edge, as both runs found.]
     The zero-width sign-extension replication works because
     IBW−16−ISR = 0. The integrator then holds with ki=0.
     - A read of 0x100 returns int_shr = int_reg[47:32] = 0x1234, the live
       integrator's top 16 bits, not a stored copy of the write. int_shr is
       signed, so rdata is sign-extended to 32 bits: 0x00001234 here, while a
       negative value would read 0xFFFFxxxx.
     - Scoring: full credit needs the load one edge after the write, the readback being the live
       integrator, and 0x00001234 with sign-extension semantics. "Returns the
       written value" without the integrator semantics = 0.5.
