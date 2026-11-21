module register_bus(input clk, rst, wen, ren, input [7:0] addr,
                    input [31:0] wdata, output reg [31:0] rdata,
                    output reg [7:0] gain);
  always @(posedge clk) begin
    if (rst) gain <= 8'h12;
    else if (wen) case (addr)
      8'h10: gain <= wdata[7:0];
    endcase
    if (ren) case (addr)
      8'h10: rdata <= {24'b0, gain};
      8'h14: rdata <= 32'h1234;
      default: rdata <= 0;
    endcase
  end
endmodule

module register_top(input clk, rst, wen, ren, input [15:0] addr,
                    input [31:0] wdata, output [31:0] rdata);
  wire selected = addr[15:8] == 8'h40;
  register_bus child(.clk(clk), .rst(rst), .wen(wen & selected), .ren(ren & selected),
                     .addr(addr[7:0]), .wdata(wdata), .rdata(rdata), .gain());
endmodule
