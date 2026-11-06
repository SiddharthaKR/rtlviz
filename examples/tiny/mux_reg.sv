module mux_reg (
  input logic clk, select, u, v,
  output logic q
);
  always_ff @(posedge clk)
    q <= select ? u : v;
endmodule
