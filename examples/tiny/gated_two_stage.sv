module gated_two_stage (
  input logic clk, select, u,
  output logic y
);
  logic a;
  always_ff @(posedge clk) begin
    a <= select ? u : 0;
    y <= select ? 0 : a;
  end
endmodule
