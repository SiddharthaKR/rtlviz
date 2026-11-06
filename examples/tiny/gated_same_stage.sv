module gated_same_stage (
  input logic clk, select, u, v,
  output logic y
);
  always_ff @(posedge clk)
    y <= select ? (select ? 0 : u) : v;
endmodule
