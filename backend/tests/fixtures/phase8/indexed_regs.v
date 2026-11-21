module indexed_regs #(parameter LOG_MODULES=4)
  (input clk, wen, ren, input [19:0] addr, input [31:0] wdata,
   output reg [31:0] rdata);
  reg [3:0] input_select [0:(1<<LOG_MODULES)-1];
  always @(posedge clk) begin
    if (wen && addr[15:0]==0) input_select[addr[19:16]] <= wdata[3:0];
    if (ren) case (addr[15:0])
      0: rdata <= {28'b0, input_select[addr[19:16]]};
      default: rdata <= 0;
    endcase
  end
endmodule
