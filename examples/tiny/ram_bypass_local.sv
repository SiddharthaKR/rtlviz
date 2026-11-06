module ram_bypass_local (
  input logic clk, wen,
  input logic [3:0] waddr, raddr,
  input logic [7:0] u,
  output wire [7:0] y
);
  localparam bit USE_RAM = 1'b0;
  logic [7:0] ram [0:15];
  logic [7:0] bypass;
  always_ff @(posedge clk) begin
    bypass <= u;
    if (wen) ram[waddr] <= u;
  end
  assign y = USE_RAM ? ram[raddr] : bypass;
endmodule
