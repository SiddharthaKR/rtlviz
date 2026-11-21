# P9 acceptance: PyRPL DAC driver chain (rtlviz MCP tools only)

I did not read any RTL or repo file. All facts below come from rtlviz MCP tool output. Every full-design response reported stale=false, revision 109e238b…, frontend verilog, design-in-parts provenance.

## (1) Answer

Driver chain for `red_pitaya_top.dac_dat_o[13:0]`, from the pins back to the DSP sum:

| # | Element (instance / net) | Kind | Clock | Source |
|---|---|---|---|---|
| 1 | `oddr_dac_dat[0..13]`, Q drives `dac_dat_o[i]` | ODDR primitive (blackbox). D1=`dac_dat_b[i]`, D2=`dac_dat_a[i]`, R=`dac_rst`, CE=1, S=0 | `dac_clk_1x` | red_pitaya_top.v:386 |
| 2 | `dac_dat_a`, `dac_dat_b` (`$procdff$18895` / `$18896`) | `$dff` | `dac_clk_1x` | red_pitaya_top.v:375 |
| – | D = `{dac_a[13], ~dac_a[12:0]}` (same for b) | combinational `$not` on the low 13 bits; the MSB passes through | – | red_pitaya_top.v:377/378 |
| – | `dac_a` / `dac_b` = `i_dsp.dat_a_o` / `dat_b_o` | port binding of `i_dsp` (red_pitaya_dsp) | – | red_pitaya_top.v:500 |
| – | `i_dsp.dat_a_o` = `i_dsp.dac_saturate[0].output_o` (input `sum1`); `dat_b_o` comes from `dac_saturate[1]` (input `sum2`) | combinational saturation `$mux` (red_pitaya_saturate) | – | red_pitaya_dsp.v:233, red_pitaya_saturate.v:75 |
| 3 | `i_dsp.sum1` (`$auto$ff.cc:337:slice$19207`), D = `presum1[14]` | `$sdff`, sync reset `rstn_i` | `i_dsp.clk_i` = top `adc_clk` | red_pitaya_dsp.v:202 |
| (3') | `i_dsp.presum1[14]`, D = adder `$add$8610` | `$sdff` | `clk_i` (`adc_clk`) | red_pitaya_dsp.v:202/219 |

Clock sources:
- `dac_clk_1x` = `BUFG bufg_dac_clk_1x` ← `pll_dac_clk_1x` ← `pll.pll` (PLLE2_ADV) `CLKOUT1`.
- `adc_clk` = `BUFG bufg_adc_clk` ← `pll_adc_clk` ← the same PLLE2_ADV `CLKOUT0`.
- `dac_rst` is a `$dff` on `dac_clk_1x` (red_pitaya_top.v:339).

Register stages from the DSP sum to the pins:
1. `sum1`/`sum2` on `adc_clk`.
2. `dac_dat_a`/`dac_dat_b` on `dac_clk_1x`.
3. The ODDR on `dac_clk_1x`.

`presum1` sits one stage before the sum if "DSP output sum" means the adder rather than the `sum1` register.

**Is one clock-cycle count from the DSP sum to the pins valid? No, not as a tool-backed fact.**
- **Two clock domains.** The chain crosses from `adc_clk` (stage 1) into `dac_clk_1x` (stages 2 and 3), and the tools never assert that these clocks are equivalent. `rtl_cone` says "CDC unknown: multiple observed capture domains; structural inspection does not establish clock equivalence or combined delay" and "no combined clock claim". `rtl_path`, the tool that would give delay sets, timed out on the full design.
- **The last stage is DDR.** The ODDR muxes channel B (D1) and channel A (D2) onto the same 14 pins on the two edges of `dac_clk_1x`. Each channel therefore reaches the pins on a different edge, half a `dac_clk_1x` cycle apart, so even within the DAC domain no single whole-cycle number covers both channels.
- **What would be needed.** A count such as "3 cycles" (1 `adc_clk` + 2 `dac_clk_1x`) only holds once someone establishes that the two clocks are the same frequency and phase-aligned.
- **My inference, not a tool claim.** `rtl_ports` on red_pitaya_pll shows PLLE2_ADV with CLKIN1_PERIOD=8 ns, CLKFBOUT_MULT=8, DIVCLK_DIVIDE=1, CLKOUT0_DIVIDE=8 (adc) and CLKOUT1_DIVIDE=8 (dac_1x), both at phase 0. That suggests both clocks are 125 MHz and phase-aligned outputs of one PLL. Each passes through its own BUFG, and the tools treat the PLL and BUFGs as blackboxes.

## (2) Tool calls made

All calls used `config: examples/pyrpl.yaml` unless noted.

1. `mcp.sh list`: ok.
2. `rtl_cone {signal: dac_dat_o, depth: 16, timeout: 300}`: ok, but the output was capped and TRUNCATED. It still showed the ODDRs, `dac_dat_a`/`dac_dat_b` dffs, the `$not` cells, `i_dsp`, `bufg_dac_clk_1x` and `dac_rst`.
3. `rtl_cone {signal: i_dsp.dat_a_o, depth: 3, timeout: 300}`: ok. Found `dac_saturate[0]` driven by `sum1`.
4. `rtl_cone {signal: i_dsp.sum1, depth: 2, timeout: 300}`: ok. `sum1` is an `$sdff` on `clk_i` with D=`presum1[14]`; OBSERVED_DOMAINS `i_dsp.clk_i:pos`.
5. `rtl_path {source: i_dsp.sum1, target: dac_dat_o, timeout: 300}`: **ERROR**, "module analysis timeout; timing unavailable".
6. `rtl_cone {signal: adc_clk, depth: 3, timeout: 300}`: ok. Traced BUFG to `pll.clk_adc`.
7. `rtl_cone {signal: pll_dac_clk_1x, depth: 2, timeout: 300}`: ok. Traced PLLE2_ADV `CLKOUT1`.
8. `rtl_ports {module: red_pitaya_pll, timeout: 300}`: ok (standalone scope). Returned the PLLE2_ADV parameters.
9. `rtl_warnings {signal: dac_dat_a, timeout: 300}`: returned ok, but it **ignored the signal filter**. It gave design-wide warnings (asg / adv_trigger fixed-point and MSB drop) that were TRUNCATED, with no CDC finding visible for this path.
10. `rtl_cone {signal: i_dsp.dat_b_o, depth: 2, timeout: 300}`: ok. Found `dac_saturate[1]` driven by `sum2`.

## (3) What the tools could not tell me

- **Clock relationship.** No tool states whether `adc_clk` and `dac_clk_1x` are the same clock, or what their frequency and phase are. The PLL and BUFGs are blackboxes, and cone explicitly withholds any combined clock claim. Only the raw PLL parameters were available.
- **Path timing and latency.** `rtl_path` timed out on the full design, so no delay set or cycle count was produced for sum1 to `dac_dat_o`.
- **CDC evidence.** `rtl_warnings` did not narrow to the requested signal. The visible output showed no CDC entry for the `sum1` → `dac_dat_a` crossing, and truncation may have hidden one.
- **ODDR semantics.** The edge assignment (D1 on rising, D2 on falling) comes from Xilinx ODDR convention, not from tool output. The tools mark ODDR as a primitive with no modeled dependency, and the ODDR's DDR_CLK_EDGE / SRTYPE parameters were not shown by cone.
- **Truncation.** The top-level cone was truncated at the 2,000-token cap, so the 14-bit ODDR fan-out crowded out the deeper `i_dsp` rows. Getting the deeper rows required narrower follow-up calls.
- **Upstream of the sum.** The `presum1` adder's operands, i.e. what is summed in the DSP, were not traced.
