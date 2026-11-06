module mixed_edge (
  input logic clk, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk) a <= u;
  always_ff @(negedge clk) y <= a;
endmodule
