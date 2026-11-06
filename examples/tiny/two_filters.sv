module filter #(parameter int W = 4) (
  input logic clk,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  always_ff @(posedge clk) y <= u;
endmodule

module top (
  input logic clk,
  input logic [7:0] u_a,
  input logic [15:0] u_b,
  output wire [7:0] y_a,
  output wire [15:0] y_b
);
  filter #(.W(8)) f_a (.clk(clk), .u(u_a), .y(y_a));
  filter #(.W(16)) f_b (.clk(clk), .u(u_b), .y(y_b));
endmodule
