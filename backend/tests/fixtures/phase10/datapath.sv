module datapath(input clk, input signed [15:0] a, b,
                input [31:0] wdata, output signed [7:0] scaled,
                output reg signed [7:0] clipped, output reg [7:0] field,
                output test_sign, output reg [31:0] rdata);
  wire signed [16:0] sum = a + b;
  assign scaled = sum[11:4];
  always @(posedge clk) begin
    field <= wdata[7:0];
    if (sum[16:7] == 10'b0)
      clipped <= sum[7:0];
    else
      clipped <= 8'h7f;
  end
  assign test_sign = ^sum[16:15];
  always @(posedge clk) rdata <= {24'b0, scaled};
endmodule
