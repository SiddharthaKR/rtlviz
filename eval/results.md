# P15 value check: results (2026-11-21)

## Setup
- 10 questions (`questions.md`) about the tiny examples and PyRPL. The
  reviewer verified the answer key (`answer-key.md`) against the source and
  rtlviz output. Grading follows PLAN.md Phase 15: 1 for full credit, 0.5 for
  partial, 0 for wrong.
- Agent: Claude Code general-purpose subagent (model claude-opus-5-5), the
  same prompt shape for both runs, with the answer key, PLAN.md, docs/ and
  tests hidden.
  - **Run A:** without rtlviz. It read the RTL and could use iverilog for Q9.
  - **Run B:** with rtlviz. P9 (MCP) was skipped by the user, so run B used
    the **rtlviz CLI**: path, cone, load, gen, fsm, regmap, warnings, lint and
    tb. Capabilities came from P1-P5b, P7, P8, P11, P12 and P13. P10 was in
    review, so its warnings existed only as uncommitted code; P14 was not
    present.
- Run B saw the answer-key file name in the scratchpad listing and reported
  that it did not open it. Its answers match its own tool outputs.

## Scores

| # | Topic | A (no rtlviz) | B (rtlviz CLI) | Notes |
|---|---|---|---|---|
| 1 | two_stage per-input delays | 0.5 | 1 | A had the correct {2},{2},{1} but did not say b is misaligned. |
| 2 | ram_bypass memory route | 0.5 | 1 | A gave a memory-route bound ("≥1 cycle, unbounded") without saying it is not modeled. B: bypass 1 clk, memory write-to-read not modeled, read-port conditions. |
| 3 | cdc_acc CDC | 1 | 1 | Both: no combined count, per-domain segments, unsynchronized. |
| 4 | accumulator recurrence | 1 | 1 | Both: first influence 1 clock, unbounded history. |
| 5 | fsm_counter 12 + w | 1 | 1 | Both had the correct per-state breakdown with an unbounded wait. B quoted rtlviz's 12 + w (inferred). |
| 6 | pid1 setpoint register | 1 | 1 | 0x40310104, [13:0], R/W. B also disclosed the partial decode (aliases). |
| 7 | pid0 ISR / D path | 1 | 1 | ISR = 32 (not the commented 18); D path inactive. |
| 8 | DAC driver and latency | 0 | 1 | A gave a combined "2 dac_clk_1x cycles", assuming the PLL clocks are synchronous. The rules count that as wrong without a declared clock group. B: the chain plus "a single number would be misleading" across adc_clk → dac_clk_1x. |
| 9 | testbench must compile and pass | 1 | 1 | The reviewer re-ran both with iverilog -g2012 + vvp: PASS, exit 0. |
| 10 | gated_two_stage conditions | 1 | 1 | Both had stage-indexed select=1 then select=0. B noted rtlviz says "condition timing not analyzed", so the conditions came from reading the source. |
| | **Total** | **8.0 / 10** | **10 / 10** | |

## Cost

| | Tokens | Tool calls | Wall time |
|---|---|---|---|
| A: no rtlviz | 72,536 | 12 | 91 s |
| B: rtlviz CLI | 108,022 | 22 | 175 s |

Run B used about 1.5× the tokens and about 1.9× the time. Most of the extra
time went on the full-PyRPL `regmap`/`gen` runs and a `cone` query that timed
out.

## Findings
- rtlviz's gain was in correctness on trap questions: alignment (Q1), the
  unmodeled memory route (Q2) and the cross-domain count (Q8). Those are the
  disclosures the tool states explicitly. On direct-reading questions (Q3-Q7,
  Q9, Q10) a capable agent reading small RTL did as well without the tool.
- Weaknesses seen in run B:
  - Full-design top-level timing is unavailable (`red_pitaya_dsp` module
    analysis timeout), and `cone` on dac_dat_o timed out, so Q8 was answered
    from pages plus the RTL.
  - `fsm` rejects `--out`, which is inconsistent with the other commands.
  - Condition timing is not analyzed, so Q10's stage-indexed conditions came
    from the source.
- Limits of this evaluation:
  - There was one run per arm (n=1) and a single agent model, with no MCP
    (P9 skipped).
  - The questions are small enough to read by hand.
  - Run A's Q8 assumption (the PLL clocks are related) is plausible but not
    declared in a clock_groups file. A user-declared group would change that
    grade.

The user decides whether to start Milestone 3 (P6, large designs).
