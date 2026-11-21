module clock_child(input a, d, output reg clk_o, y);
  always @(posedge a) clk_o <= ~clk_o;
  always @(posedge clk_o) y <= d;
endmodule
module exported_clock(input a, d, output y);
  wire generated_clk;
  reg x;
  clock_child u(.a(a), .d(x), .clk_o(generated_clk), .y(y));
  always @(posedge generated_clk) x <= d;
endmodule
