module ambiguous(input clk, sel, input signed [15:0] a, b,
                 output reg signed [7:0] y);
  wire signed [16:0] sum = a + b;
  always @(posedge clk) begin
    if (sel) y <= sum[11:4];
    else y <= sum[12:5];
  end
endmodule
