module truncation(input signed [15:0] x, output signed [7:0] y);
  wire signed [16:0] sum = x + 17'sd1;
  assign y = sum[11:4];
endmodule
