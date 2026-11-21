module select_high(input [1:0] bus, output y);
  assign y = bus[1];
endmodule
module disjoint_feedback(input a, output y);
  select_high u(.bus({a,y}), .y(y));
endmodule
