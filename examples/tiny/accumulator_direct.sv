module accumulator_direct #(parameter int W = 16) (
  input logic clk, rst,
  input logic [W-1:0] u,
  output logic [W-1:0] y
);
  logic [W-1:0] acc;
  always_ff @(posedge clk)
    if (rst) begin acc <= '0; y <= '0; end
    else begin acc <= acc + u; y <= u + acc; end
endmodule
