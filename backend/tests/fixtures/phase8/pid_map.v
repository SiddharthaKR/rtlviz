// Self-contained equivalent of the reviewer-supplied PID register interface.
// Not a copy or patch of upstream RTL; no datapath behavior is asserted here.
module pid_map #(parameter PSR=12, ISR=32, DSR=10, GAINBITS=24,
                 FILTERSTAGES=4, FILTERSHIFTBITS=5, FILTERMINBW=10)
  (input clk_i, rstn_i, wen, ren, input [15:0] addr,
   input [31:0] wdata, output reg [31:0] rdata);
  reg [15:0] set_ival;
  reg [13:0] set_sp, out_min, out_max;
  reg [GAINBITS-1:0] set_kp, set_ki, set_kd;
  reg [31:0] set_filter;
  reg [2:0] pause_pid_on_sync;
  reg enable_differential_mode;
  reg signed [15:0] int_reg;
  wire signed [15:0] int_shr = int_reg;
  always @(posedge clk_i) begin
    if (!rstn_i) begin
      set_ival<=0; set_sp<=0; set_kp<=0; set_ki<=0; set_kd<=0;
      set_filter<=0; out_min<=0; out_max<=0;
      pause_pid_on_sync<=0; enable_differential_mode<=0; int_reg<=0;
    end else begin
      int_reg <= int_reg + set_ival;
      if (wen) begin
        if(addr==16'h100) set_ival<=wdata[15:0];
        if(addr==16'h104) set_sp<=wdata[13:0];
        if(addr==16'h108) set_kp<=wdata[GAINBITS-1:0];
        if(addr==16'h10c) set_ki<=wdata[GAINBITS-1:0];
        if(addr==16'h110) set_kd<=wdata[GAINBITS-1:0];
        if(addr==16'h120) set_filter<=wdata;
        if(addr==16'h124) out_min<=wdata[13:0];
        if(addr==16'h128) out_max<=wdata[13:0];
        if(addr==16'h12c) begin
          pause_pid_on_sync<=wdata[2:0]; enable_differential_mode<=wdata[3];
        end
      end
    end
    if(ren) casez(addr)
      16'h100: rdata <= int_shr;
      16'h104: rdata <= {18'b0,set_sp};
      16'h108: rdata <= {{(32-GAINBITS){1'b0}},set_kp};
      16'h10c: rdata <= {{(32-GAINBITS){1'b0}},set_ki};
      16'h110: rdata <= {{(32-GAINBITS){1'b0}},set_kd};
      16'h120: rdata <= set_filter;
      16'h124: rdata <= {18'b0,out_min};
      16'h128: rdata <= {18'b0,out_max};
      16'h12c: rdata <= {28'b0,enable_differential_mode,pause_pid_on_sync};
      16'h200: rdata <= PSR;
      16'h204: rdata <= ISR;
      16'h208: rdata <= DSR;
      16'h20c: rdata <= GAINBITS;
      16'h220: rdata <= FILTERSTAGES;
      16'h224: rdata <= FILTERSHIFTBITS;
      16'h228: rdata <= FILTERMINBW;
      default: rdata <= 0;
    endcase
  end
endmodule
