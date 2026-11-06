module accumulator #(parameter int W = 16) (
  input logic clk, rst,
  input logic [W-1:0] u,
  output logic [W-1:0] acc
);
  always_ff @(posedge clk)
    if (rst) acc <= '0;
    else acc <= acc + u;
endmodule
