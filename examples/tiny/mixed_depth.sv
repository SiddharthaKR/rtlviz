module mixed_depth (
  input logic clk, sel, u,
  output logic y
);
  logic short_path, r1, r2, r3;
  always_ff @(posedge clk) begin
    short_path <= sel ? (sel ? 1'b0 : u) : 1'b0;
    r1 <= u;
    r2 <= r1;
    r3 <= r2;
  end
  assign y = short_path | r3;
endmodule
