module ram_sync #(parameter int AW = 4, DW = 8) (
  input logic clk, wen, ren,
  input logic [AW-1:0] waddr, raddr,
  input logic [DW-1:0] wdata,
  output logic [DW-1:0] rdata_q
);
  logic [DW-1:0] mem [0:(1<<AW)-1];
  logic [DW-1:0] rdata;
  always_ff @(posedge clk) begin
    if (wen) mem[waddr] <= wdata;
    if (ren) rdata <= mem[raddr];
    rdata_q <= rdata;
  end
endmodule
