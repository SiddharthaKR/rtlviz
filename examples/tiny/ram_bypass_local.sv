module ram_bypass_local (
  input logic clk, wen,
  input logic [3:0] waddr, raddr,
  input logic [7:0] u,
  output wire [7:0] y,
    output wire [7:0] v,
  output wire [7:0] m
);
  localparam bit USE_RAM = 1'b0;
  logic [7:0] ram [0:15];
  logic [7:0] bypass;
  always_ff @(posedge clk) begin
    bypass <= v;
    if (wen) ram[waddr] <= v;
  end
  assign y = USE_RAM ? ram[raddr] : bypass;
endmodule
