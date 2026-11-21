// Generic registered read hub: own registers in explicit case arms, a
// default arm selecting child read data by region index (not PyRPL code).
module rd_leaf(input clk, input [15:0] addr, input wen, input ren,
               input [31:0] wdata, output reg [31:0] rdata);
  reg [13:0] gain;
  always @(posedge clk) if (wen && addr == 16'h104) gain <= wdata[13:0];
  always @(posedge clk)
    case (addr)
      16'h104: rdata <= {18'b0, gain};
      default: rdata <= 32'b0;
    endcase
endmodule

module rd_hub(input clk, input [19:0] sys_addr, input sys_wen, input sys_ren,
              input [31:0] sys_wdata, output reg [31:0] sys_rdata);
  reg [7:0] mode;
  wire [31:0] child_rdata [0:3];
  always @(posedge clk) if (sys_wen && sys_addr[15:0] == 16'h0) mode <= sys_wdata[7:0];
  genvar j;
  generate for (j = 0; j < 4; j = j + 1) begin : g
    rd_leaf i_leaf(.clk(clk), .addr(sys_addr[15:0]), .wen(sys_wen & (sys_addr[19:16] == j)),
                   .ren(sys_ren & (sys_addr[19:16] == j)), .wdata(sys_wdata), .rdata(child_rdata[j]));
  end endgenerate
  always @(posedge clk)
    casez (sys_addr[15:0])
      16'h00:  sys_rdata <= {24'b0, mode};
      default: sys_rdata <= child_rdata[sys_addr[17:16]];
    endcase
endmodule

module rd_top(input clk, input [23:0] addr, input wen, input ren,
              input [31:0] wdata, output [31:0] rdata);
  rd_hub i_hub(.clk(clk), .sys_addr(addr[19:0]), .sys_wen(wen & (addr[23:20] == 4'h1)),
               .sys_ren(ren & (addr[23:20] == 4'h1)), .sys_wdata(wdata), .sys_rdata(rdata));
endmodule
