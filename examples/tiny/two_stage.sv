module two_stage #(parameter int W = 16) (
  input  logic           clk, rst,
  input  logic [W-1:0]   x, y, z,
  output logic [2*W:0]   b
);
  logic [W:0] a;
  always_ff @(posedge clk)
    if (rst) begin a <= '0; b <= '0; end
    else begin
      a <= x + y;   // stage 1
      b <= a * z;   // stage 2 uses previous a
    end
endmodule
