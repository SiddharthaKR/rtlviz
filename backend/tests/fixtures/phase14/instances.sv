module stage(input logic clk, d, output logic q);
  always_ff @(posedge clk) q <= d;
endmodule

module instances(input logic clk_a, clk_b, d, output logic a, b);
  stage u_a(.clk(clk_a), .d(d), .q(a));
  stage u_b(.clk(clk_b), .d(d), .q(b));
endmodule
