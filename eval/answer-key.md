# P15 answer key (reviewer-verified against source and rtlviz output)

Scoring: 1 for full credit, 0.5 for partial, 0 for wrong. Rules follow PLAN.md Phase 15.

1. x→b {2}, y→b {2}, z→b {1}, all exact; output b is misaligned.
   "latency 2" or any single number = 0. Correct delays without "misaligned"
   = 0.5.
2. The bypass route takes 1 clock when use_ram=0. The memory route
   (use_ram=1, write-to-read through `ram`) is not modeled: it depends on
   address, enable and collision, so there is no single answer. "1 clock"
   without disclosing the memory route = 0. Any clock count through memory = 0.
   Full credit needs "not modeled" (or equivalent) plus the read-port facts
   (async read ram[raddr] selected by use_ram).
3. Unknown (CDC): acc is in the clk_a domain and y samples it in the clk_b
   domain with a single flop (unsynchronized). Per domain: u→acc 1 clk_a cycle
   (enabled by en; acc is recurrent), acc→y 1 clk_b flop. Any combined count
   = 0.
4. First influence 1 clock, with unbounded history (recurrent accumulator).
   A single latency or a finite delay list = 0.
5. 12 + w clocks: IDLE→LOAD on start (1), LOAD 1 clock, CALC 10 clocks
   (cnt loaded with 9 counts down to 0, inferred), then WAIT_RDY waits w
   clocks for ready; done = (state==WAIT_RDY) && ready (Mealy, same cycle as
   ready). A fixed number without the w term = 0. 12+w with a wrong breakdown
   = 0.5.
6. 0x40310104, bits [13:0] (14-bit set_sp), R/W (read back at the same
   offset through dsp's module_rdata default arm). The address alone, with
   wrong access or width = 0.5.
7. ISR = 32: the module default, with no parameter override in
   red_pitaya_dsp's i_pid instances. The source comment "official redpitaya:
   18" is not the value used. D path inactive (DERIVATIVE=0). Answering 18 = 0.
   Bonus disclosure (not required): with DERIVATIVE=1 the generate block
   redeclares kd_reg* and shadows the module-level kd_reg_s read by pid_sum.
8. dac_dat_o comes from the ODDR primitive array oddr_dac_dat, D1=dac_dat_b,
   D2=dac_dat_a, clocked by dac_clk_1x. dac_dat_a is registered on dac_clk_1x
   as {dac_a[13], ~dac_a[12:0]} (2's complement to offset binary, negative
   slope). dac_a = i_dsp.dat_a_o = saturated sum1. sum1 is the registered
   adder tree (presum1 stages) of output_direct of the modules whose
   output_select includes OUT1, on adc_clk (clk_i of dsp). The crossing
   adc_clk → dac_clk_1x is a single flop with no synchronizer, so the combined
   clock count is unknown (CDC) without a declared clock relationship. Full
   credit: the driver chain plus unknown/CDC (per-domain segments). A combined
   clock count = 0. The chain without the CDC point = 0.5.
9. Graded by compiling with `iverilog -g2012` plus two_stage.sv and running
   vvp. Compiles and prints PASS at the correct cycle = 1. Compiles but
   wrong/failing check = 0.5. Does not compile = 0.
   Reference: with x=1, y=2, z=3 held, a=3 after the first edge and b=a*z=9
   after the second edge out of reset.
10. 2 clocks, and only when select=1 at the first capture edge (u→a) and
    select=0 at the next edge (a→y). Stage-indexed conditions are required for
    full credit. "2 clocks" without conditions, or with plain unindexed
    "depends on select" = 0.5.
