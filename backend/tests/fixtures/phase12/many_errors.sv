// Phase 12 lint fixture: more than ten diagnostics, including duplicates,
// to exercise ordering, deduplication and the per-call cap.
module many_errors (
  input  logic       clk,
  input  logic [3:0] a,
  output logic [3:0] y
);
  logic [7:0] unused_wide;
  logic [3:0] r;
  always_ff @(posedge clk) r <= a + u0;
  assign y = r + u1 + u2 + u3;
  assign unused_wide = {u4, u5, u6, u7, u8, u9, u10, u11};
  assign y = u0;
endmodule
