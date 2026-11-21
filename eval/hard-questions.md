# rtlviz value check (P15, hard set): questions on the full PyRPL design

Sources (WSL repo `~/rtlviz`, readable from Windows at
`\\wsl.localhost\Ubuntu-22.04\home\siddhartha\rtlviz`):
- PyRPL FPGA RTL: `examples/pyrpl_src/pyrpl/fpga/rtl/*.v`, `*.sv`. The full design
  top is `red_pitaya_top`; the config is `examples/pyrpl.yaml`. The CPU bus base is
  0x40000000, and red_pitaya_dsp occupies 0x40300000-0x403FFFFF.
- Use the parameter values actually elaborated in the full design (instance
  overrides, not just declarations). Where a single number would be
  misleading, say so and give what is actually known.

H1. PID controller pid0 (the first `red_pitaya_pid_block` in `red_pitaya_dsp`),
    with all input-filter stages disabled: how many clock cycles from `dat_i` to
    `dat_o` through the proportional path, and through the integral path? How
    would you characterise the overall dat_i→dat_o timing?

H2. Same pid0, but with all its input-filter stages enabled as low-pass
    filters: what is the minimum number of clock cycles from `dat_i` to `dat_o`
    through the proportional path, and is there a fixed latency?

H3. Directly after reset, are pid0's proportional and integral actions running
    or paused? Give the single bus write (address and value) that pauses pid0's
    P and I actions without touching the other modules, and say exactly what
    happens to the P contribution and the integrator while paused.

H4. What does a CPU read of address 0x40300010 return, and what does a read of
    0x403C0010 return? Give the signal, width and extension.

H5. With pid0's output routed to DAC channel 1, how many clock cycles from
    pid0's `dat_o` to `red_pitaya_dsp`'s `dat_a_o`? Which register (address and
    value) enables that route?

H6. You want iq2 (DSP module index 7) to take the DSP's own DAC channel 1
    output as its input. Which address and value do you write? Which value
    gives iq2 a constant-zero input instead?

H7. In differential mode (bit 3 of the PID register at offset 0x12C), what
    does the `error` signal compute for pid0, and what does it compute for pid2?

H8. Can software read a consistent 64-bit value of the oscilloscope's
    *current* timestamp? Give the word addresses and explain.

H9. From the DSP output sum register `sum1` (in `red_pitaya_dsp`) to the
    `dac_dat_a` register in `red_pitaya_top`: is this a clock-domain crossing,
    and how many clock cycles is it? Justify any assumption from the RTL.

H10. Software writes 0x1234 to 0x40310100. What happens inside pid1, cycle by
     cycle, and what does a later read of 0x40310100 return (exact value and
     width semantics, assuming the integrator gain is 0)?
