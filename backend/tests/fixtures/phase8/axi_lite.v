module axi_lite(input clk, resetn, input [7:0] S_AXI_AWADDR,
                input [31:0] S_AXI_WDATA, input S_AXI_AWVALID,
                S_AXI_WVALID, S_AXI_BREADY, output [31:0] S_AXI_RDATA);
  reg [7:0] axi_awaddr;
  reg [31:0] slv_reg0;
  wire slv_reg_wren = S_AXI_AWVALID & S_AXI_WVALID & S_AXI_BREADY;
  always @(posedge clk) begin
    if (S_AXI_AWVALID) axi_awaddr <= S_AXI_AWADDR;
    if (!resetn) slv_reg0 <= 0;
    else if (slv_reg_wren) case (axi_awaddr[3:2])
      0: slv_reg0 <= S_AXI_WDATA;
    endcase
  end
  assign S_AXI_RDATA = slv_reg0;
endmodule
