module select_bits(input [1:0] bus, output lo, hi);
  assign lo = bus[0];
  assign hi = bus[1];
endmodule
module disjoint_bus(input a, b, d, e, output reg y, z);
  reg q;
  wire lo, hi;
  always @(posedge a) q <= d;
  select_bits u(.bus({e,q}), .lo(lo), .hi(hi));
  always @(posedge b) begin
    y <= hi;
    z <= lo;
  end
endmodule
