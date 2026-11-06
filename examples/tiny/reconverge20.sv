module reconverge20 #(parameter int W = 16) (
  input logic clk,
  input logic [19:0] sel,
  input logic [W-1:0] u,
  output wire [W-1:0] y
);
  wire [W-1:0] stage [0:20];
  assign stage[0] = u;
  for (genvar i = 0; i < 20; i++) begin : g
    logic [W-1:0] q;
    always_ff @(posedge clk)
      q <= sel[i] ? (stage[i] + W'(i+1)) : (stage[i] ^ W'(i+1));
    assign stage[i+1] = q;
  end
  assign y = stage[20];
endmodule
