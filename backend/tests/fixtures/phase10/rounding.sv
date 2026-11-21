module rounding(input signed [15:0] x, output signed [15:0] y);
  wire signed [16:0] rounded = x + 17'sd8;
  assign y = rounded >>> 4;
endmodule
