module guard_polarity(input signed [15:0] a, b,
                      output [7:0] parity, wrong, safe_value);
  wire signed [16:0] sum = a + b;
  assign parity = (^sum[16:7]) ? sum[7:0] : 8'd0;
  assign wrong = (sum[16:7] == 10'd0) ? 8'd0 : sum[7:0];
  assign safe_value = (sum[16:7] == 10'd0) ? sum[7:0] : 8'h7f;
endmodule
