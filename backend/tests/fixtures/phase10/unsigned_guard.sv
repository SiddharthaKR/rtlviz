module unsigned_guard(input [15:0] a, b, output [7:0] y);
  wire [16:0] sum = a + b;
  assign y = (&sum[16:7]) ? sum[7:0] : 8'd0;
endmodule
