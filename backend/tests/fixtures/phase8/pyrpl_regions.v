// Authored reduced fixture for the topology supplied by the reviewer.
module region_leaf #(parameter AW=16)
 (input clk, wen, ren, input [AW-1:0] addr, input [31:0] wdata,
  output reg [31:0] rdata);
  reg [13:0] set_sp;
  always @(posedge clk) begin
    if(wen && addr=='h104) set_sp <= wdata[13:0];
    if(ren) case(addr)
      'h104: rdata <= {18'b0,set_sp};
      default: rdata <= 0;
    endcase
  end
endmodule

module region_dsp(input clk, input [31:0] sys_addr, sys_wdata,
                  input sys_wen, sys_ren, output [31:0] sys_rdata);
  wire [95:0] data;
  genvar j;
  generate for(j=0;j<3;j=j+1) begin: pids
    region_leaf i_pid(.clk(clk), .addr(sys_addr[15:0]),
      .wen(sys_wen && sys_addr[19:16]==j), .ren(sys_ren && sys_addr[19:16]==j),
      .wdata(sys_wdata), .rdata(data[j*32+:32]));
  end endgenerate
  // A default arm cannot be resolved until the child's local offset is known.
  assign sys_rdata = sys_addr[15:0]==0 ? 32'b0 : data[sys_addr[19:16]*32+:32];
endmodule

module pyrpl_regions(input clk, input [31:0] ps_sys_addr, ps_sys_wdata,
                     input ps_sys_wen, ps_sys_ren, output [31:0] ps_sys_rdata);
  wire [31:0] sys_addr = ps_sys_addr;
  wire [7:0] sys_cs = 8'h01 << sys_addr[22:20];
  wire [7:0] sys_wen = sys_cs & {8{ps_sys_wen}};
  wire [7:0] sys_ren = sys_cs & {8{ps_sys_ren}};
  wire [255:0] sys_rdata;
  region_leaf #(.AW(20)) i_hk(.clk(clk), .addr(sys_addr[19:0]), .wen(sys_wen[0]), .ren(sys_ren[0]), .wdata(ps_sys_wdata), .rdata(sys_rdata[0+:32]));
  region_leaf #(.AW(20)) i_scope(.clk(clk), .addr(sys_addr[19:0]), .wen(sys_wen[1]), .ren(sys_ren[1]), .wdata(ps_sys_wdata), .rdata(sys_rdata[32+:32]));
  region_leaf #(.AW(20)) i_asg(.clk(clk), .addr(sys_addr[19:0]), .wen(sys_wen[2]), .ren(sys_ren[2]), .wdata(ps_sys_wdata), .rdata(sys_rdata[64+:32]));
  region_dsp i_dsp(.clk(clk), .sys_addr(sys_addr), .sys_wen(sys_wen[3]), .sys_ren(sys_ren[3]), .sys_wdata(ps_sys_wdata), .sys_rdata(sys_rdata[96+:32]));
  region_leaf #(.AW(20)) i_ams(.clk(clk), .addr(sys_addr[19:0]), .wen(sys_wen[4]), .ren(sys_ren[4]), .wdata(ps_sys_wdata), .rdata(sys_rdata[128+:32]));
  assign sys_rdata[255:160] = 0;
  assign ps_sys_rdata = sys_rdata[sys_addr[22:20]*32+:32];
endmodule
