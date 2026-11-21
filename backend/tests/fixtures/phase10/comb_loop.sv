module comb_loop(input a, output y);
  wire x, z;
  assign x = z ^ a;
  assign z = ~x;
  assign y = z;
endmodule
