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

---

# Hard set on the full PyRPL design (2026-11-21, requested by the user)

Ten harder questions (`hard-questions.md`) cover instance-level, cross-module
and bus facts in the full PyRPL design:
- PID timing with the filter off and on
- the inverted sync-pause semantics
- dsp readback mux extension
- adder-tree depth
- input routing codes
- per-instance differential tie-off
- 64-bit timestamp tearing
- the PLL-related clock crossing
- integrator write/readback semantics

The reviewer verified the key (`hard-answer-key.md`) line by line in the RTL.
One key error (H10: the integrator loads one edge after the write, not two)
was found during grading. Both runs had it right, and the key was corrected
before scoring.

| # | Topic | A (no rtlviz) | B (rtlviz CLI) |
|---|---|---|---|
| H1 | pid0 P/I timing, filter off (4 / 5, recurrent) | 1 | 1 |
| H2 | filter on: ≥12, recurrent IIR | 1 | 1 |
| H3 | pause runs when sync LOW; 0x4030000C←0xFE; P→0, I holds | 1 | 1 |
| H4 | 0x...0010 readbacks, zero-extended | 1 | 1 |
| H5 | pid0 → dat_a_o = 5 clocks; 0x40300004←1 | 1 | 1 |
| H6 | 0x40370000←12 (DAC1); 15 = zero | 1 | 1 |
| H7 | differential error: pid0 − pid1; pid2 − 0 | 1 | 1 |
| H8 | 64-bit ctr_value not atomic (0x15C/0x160) | 1 | 1 |
| H9 | different nets, same PLL div 8 / phase 0 → 1 cycle, with evidence | 1 | 1 |
| H10 | set_ival + ival_write same edge, load next edge; read = live int_shr, sign-extended | 1 | 1 |
| | **Total** | **10 / 10** | **10 / 10** |

| | Tokens | Tool calls | Wall time |
|---|---|---|---|
| A: no rtlviz | 94,429 | 13 | 175 s |
| B: rtlviz CLI | 145,136 | 28 | 262 s |

## What the hard set shows
- **No score gain from rtlviz on these questions; it cost about 1.5× the
  tokens and time.** A strong agent reading about 1,000 lines of
  well-commented RTL gets these right without the tool.
- **rtlviz failed exactly where it should have helped most:**
  - DSP timing: `path` on red_pitaya_dsp timed out even with
    `--timeout 800`, and deep mode is v1-disabled.
  - Top-level timing is unavailable.
  - `warnings --config` crashed on pyslang 11 (`VariableDeclarator`). The
    reviewer has since fixed this in P10.
  - Run B fell back to reading the RTL for H5 and H9.
- **Where rtlviz added confidence:** the PID first-influence/recurrence
  numbers (H1/H2), the register-map extension semantics (H4, H10: the
  sign-copy bits) and the aliasing of 0x403x000C (H3).
- **What to change:**
  - Making full-design timing finish on PyRPL is the main gap. That is
    Milestone 3 / P6 large-design work.
  - Make CLI options consistent (`fsm --out`).
  - A question set that measures the tool's value needs designs too large or
    too obscure to read in a few minutes, or questions that need whole-design
    enumeration (e.g. "list every register R/W with its reset value", "every
    CDC in the top").

---

# P9 acceptance and hard set with MCP tools (2026-11-21)

## P9 acceptance: "what drives the DAC output?" with MCP tools only
An agent with **no source access** used only the stdio MCP tools (10 calls:
rtl_cone ×6, rtl_ports, rtl_path, rtl_warnings, list). It returned the
correct chain:
`dac_dat_o ← ODDR oddr_dac_dat (dac_clk_1x) ← dac_dat_a $dff (dac_clk_1x) ← {dac_a[13],~dac_a[12:0]} ← i_dsp.dat_a_o ← dac_saturate[0] ← sum1 $sdff (adc_clk) ← presum1[14]`.

It correctly refused a combined cycle count (adc_clk → dac_clk_1x), found
the PLL parameters through rtl_ports and labelled them as its own
inference. **Accepted.** Transcript summary: `p9-acceptance.md`.

Gaps it exposed:
- `rtl_path` on the full design times out.
- `rtl_warnings` ignores `signal`.
- The top-level cone is truncated by the 14-bit ODDR fan-out, so the agent
  needed narrower calls.

## Hard set, run C (MCP tools + source)

| | A: no rtlviz | B: rtlviz CLI | C: MCP tools |
|---|---|---|---|
| Score | 10/10 | 10/10 | 10/10 |
| Tokens | 94k | 145k | 106k |
| Time | 175 s | 262 s | 317 s |

Run C's tools covered H1/H2 (PID timing) and H3 (parameters). H4-H6 and H9
came from the RTL:
- `rtl_path` on the DSP and the top timed out.
- `rtl_regmap` on the DSP hit the response cap.
- `rtl_warnings` returned stale results after the shared freshness timeout.

## Conclusion for the decision gate
- **Correctness:** rtlviz's value showed on the trap questions in the
  original set (alignment, unmodeled memory route, cross-domain count),
  where it scored 10 vs 8. On the hard set a strong agent reading the RTL
  matched it.
- **Cost:** the tools cost more tokens and time on this design size.
- **Scale:** the decisive limitation is scale. Every full-design timing
  query on PyRPL timed out, and the regmap/cone responses need paging.
  That is exactly Milestone 3 / P6 (large designs).
- **Smaller fixes:**
  - `rtl_warnings` signal filter
  - paging for capped responses
  - drop raw `$cell` nodes from the compact text
  - `fsm --out` consistency
