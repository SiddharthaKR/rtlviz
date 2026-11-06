module cdc_acc #(parameter int W = 16) (
  input logic clk_a, clk_b, en,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  logic [W-1:0] acc;
  always_ff @(posedge clk_a)
    if (en) acc <= acc + u;
  always_ff @(posedge clk_b)
    y <= acc;
endmodule
