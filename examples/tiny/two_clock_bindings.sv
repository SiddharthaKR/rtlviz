module clock_pair (
  input logic clk1, clk2, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk1) a <= u;
  always_ff @(posedge clk2) y <= a;
endmodule

module two_clock_bindings (
  input logic clk_a, clk_b, u,
  output wire y_a, y_b
);
  clock_pair inst_a (.clk1(clk_a), .clk2(clk_a), .u(u), .y(y_a));
  clock_pair inst_b (.clk1(clk_a), .clk2(clk_b), .u(u), .y(y_b));
endmodule
