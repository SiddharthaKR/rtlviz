module pipeline(input logic clk, rst, x, z, output logic y);
  logic a;
  always_ff @(posedge clk)
    if (rst) begin a <= 0; y <= 0; end
    else begin a <= x; y <= a ^ z; end
endmodule
