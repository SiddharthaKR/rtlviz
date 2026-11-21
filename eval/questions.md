# rtlviz value check (P15): questions

Sources (WSL repo `~/rtlviz`, readable from Windows at
`\\wsl.localhost\Ubuntu-22.04\home\siddhartha\rtlviz`):
- Tiny examples: `examples/tiny/*.sv`
- PyRPL FPGA RTL: `examples/pyrpl_src/pyrpl/fpga/rtl/*.v`. The full design top is
  `red_pitaya_top`; the config is `examples/pyrpl.yaml`. The CPU bus base is 0x40000000.

Answer every question precisely. Where a single number would be misleading,
say so and give what is actually known.

1. `examples/tiny/two_stage.sv` (default W=16): how many clock cycles does it
   take for each input x, y and z to reach output b?
2. `examples/tiny/ram_bypass.sv`, module `ram_bypass` analysed on its own: how
   many clock cycles from input u to output y?
3. `examples/tiny/cdc_acc.sv`: how many clock cycles from input u to output y?
4. `examples/tiny/accumulator.sv`: what is the latency from u to acc?
5. `examples/tiny/fsm_counter.sv`: how many clock cycles from `start` being
   accepted in IDLE until `done` is asserted? Break it down per state.
6. PyRPL: give the absolute CPU address, bit field and read/write access of the
   setpoint register of the second PID controller (PyRPL instance `pid1`).
7. PyRPL full design: what integrator right-shift (ISR) does the PID instance
   pid0 inside `red_pitaya_dsp` actually use, and is its derivative (D) path
   active?
8. PyRPL `red_pitaya_top`: what drives the DAC output data pins `dac_dat_o`, and
   how many clock cycles is it from the DSP output sum register to the pins?
9. Write a SystemVerilog testbench `tb_two_stage.sv` for `two_stage` (W=16) that
   applies x=1, y=2, z=3 (held constant after reset), checks that b becomes 9
   at the correct cycle, prints PASS or FAIL, and ends with `$finish`. It must
   compile with `iverilog -g2012` together with `examples/tiny/two_stage.sv`.
   Save it to the path given in your task.
10. `examples/tiny/gated_two_stage.sv`: after how many clocks, and under which
    conditions, does input u affect output y?
