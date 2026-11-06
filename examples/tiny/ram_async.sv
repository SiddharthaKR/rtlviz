module ram_async #(parameter int AW = 4, DW = 8) (
  input logic clk, wen,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] wdata,
  output wire [DW-1:0] rdata
);
  logic [DW-1:0] mem [0:(1<<AW)-1];
  always_ff @(posedge clk)
    if (wen) mem[waddr] <= wdata;
  assign rdata = mem[raddr];
endmodule
