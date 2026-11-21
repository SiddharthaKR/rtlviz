module aliased_cut(input signed [15:0] a, b, output signed [7:0] y);
  wire signed [16:0] sum = a + b;
  wire signed [7:0] cut = sum[11:4];
  assign y = cut;
endmodule
