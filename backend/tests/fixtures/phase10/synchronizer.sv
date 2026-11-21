module synchronizer(input a, b, d, output reg y);
  reg q, meta;
  always @(posedge a) q <= d;
  always @(posedge b) begin
    meta <= q;
    y <= meta;
  end
endmodule
