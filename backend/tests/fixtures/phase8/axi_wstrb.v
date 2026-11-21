module axi_wstrb(input clk, resetn, input [7:0] S_AXI_AWADDR,
                 input [31:0] S_AXI_WDATA, input [3:0] S_AXI_WSTRB,
                 input S_AXI_AWVALID, S_AXI_WVALID, output [31:0] S_AXI_RDATA);
  reg [31:0] slv_reg0;
  wire slv_reg_wren = S_AXI_AWVALID & S_AXI_WVALID;
  integer i;
  always @(posedge clk) begin
    if (!resetn) slv_reg0 <= 0;
    else if (slv_reg_wren) case (S_AXI_AWADDR[3:2])
      0: for (i=0; i<4; i=i+1)
           if (S_AXI_WSTRB[i]) slv_reg0[8*i+:8] <= S_AXI_WDATA[8*i+:8];
    endcase
  end
  assign S_AXI_RDATA = slv_reg0;
endmodule
