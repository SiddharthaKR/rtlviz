module mixed_edge_grouped (
  input logic clk, u,
  output logic y
);
  wire clk_n = ~clk;
  logic a;
  always_ff @(posedge clk) a <= u;
  always_ff @(negedge clk_n) y <= a;
endmodule
