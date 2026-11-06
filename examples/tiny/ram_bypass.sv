module ram_bypass #(parameter int AW = 4, DW = 8) (
  input logic clk, wen, use_ram,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] u,
  output wire [DW-1:0] y
);
  logic [DW-1:0] ram [0:(1<<AW)-1];
  logic [DW-1:0] bypass;
  always_ff @(posedge clk) begin
    bypass <= u;
    if (wen) ram[waddr] <= u;
  end
  assign y = use_ram ? ram[raddr] : bypass;
endmodule

module ram_bypass_tied_top (
  input logic clk, wen,
  input logic [3:0] waddr, raddr,
  input logic [7:0] u,
  output wire [7:0] y
);
  ram_bypass ram_inst (
    .clk(clk), .wen(wen), .use_ram(1'b0),
    .waddr(waddr), .raddr(raddr), .u(u), .y(y)
  );
endmodule
