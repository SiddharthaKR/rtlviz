module unsynchronized(input a, b, d, output reg y);
  reg q;
  always @(posedge a) q <= d;
  always @(posedge b) y <= q;
endmodule
