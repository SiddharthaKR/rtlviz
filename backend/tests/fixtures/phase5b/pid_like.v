// Phase 5b fixture: a small PID with the same structure as PyRPL's
// red_pitaya_pid_block (filter -> error -> P / I / optional D -> sum ->
// saturation). Not upstream RTL; used to prove that a parameter-enabled
// branch appears in the block diagram only when it is really connected.
module pid_filter_stage (
   input                    clk_i,
   input  signed [14-1:0]   dat_i,
   output signed [14-1:0]   dat_o
);
reg signed [14-1:0] stage_a;
reg signed [14-1:0] stage_b;
always @(posedge clk_i) begin
   stage_a <= dat_i;
   stage_b <= (stage_a >>> 1) + (dat_i >>> 1);
end
assign dat_o = stage_b;
endmodule

module pid_like #(
   parameter DERIVATIVE = 0
) (
   input                    clk_i,
   input                    rstn_i,
   input  signed [14-1:0]   dat_i,
   output signed [14-1:0]   dat_o,
   input         [16-1:0]   addr,
   input                    wen,
   input         [32-1:0]   wdata
);
reg signed [14-1:0] set_sp;
reg        [12-1:0] set_kp;
reg        [12-1:0] set_ki;
reg        [12-1:0] set_kd;
always @(posedge clk_i) begin
   if (rstn_i == 1'b0) begin
      set_sp <= 14'd0;
      set_kp <= 12'd0;
      set_ki <= 12'd0;
      set_kd <= 12'd0;
   end else if (wen) begin
      if (addr == 16'h104) set_sp <= wdata[14-1:0];
      if (addr == 16'h108) set_kp <= wdata[12-1:0];
      if (addr == 16'h10C) set_ki <= wdata[12-1:0];
      if (addr == 16'h110) set_kd <= wdata[12-1:0];
   end
end

wire signed [14-1:0] dat_filtered;
pid_filter_stage pidfilter (.clk_i(clk_i), .dat_i(dat_i), .dat_o(dat_filtered));

reg signed [15-1:0] error;
always @(posedge clk_i) error <= dat_filtered - set_sp;

reg signed [28-1:0] kp_reg;
always @(posedge clk_i) kp_reg <= error * $signed({1'b0, set_kp});

reg signed [28-1:0] ki_mult;
reg signed [32-1:0] int_reg;
wire signed [33-1:0] int_sum = int_reg + ki_mult;
always @(posedge clk_i) begin
   ki_mult <= error * $signed({1'b0, set_ki});
   if (int_sum[32:31] == 2'b01)
      int_reg <= 32'h7fffffff;
   else if (int_sum[32:31] == 2'b10)
      int_reg <= 32'h80000000;
   else
      int_reg <= int_sum[32-1:0];
end

wire signed [28-1:0] kd_out;
generate
   if (DERIVATIVE == 1) begin : dpath
      reg signed [28-1:0] kd_reg;
      reg signed [28-1:0] kd_reg_r;
      reg signed [29-1:0] kd_reg_s;
      always @(posedge clk_i) begin
         kd_reg   <= error * $signed({1'b0, set_kd});
         kd_reg_r <= kd_reg;
         kd_reg_s <= kd_reg - kd_reg_r;
      end
      assign kd_out = kd_reg_s[29-1:1];
   end else begin : nodpath
      assign kd_out = 28'd0;
   end
endgenerate

wire signed [30-1:0] pid_sum = kp_reg + (int_reg >>> 16) + kd_out;
reg signed [14-1:0] pid_out;
always @(posedge clk_i) begin
   if (pid_sum > 30'sd8191)
      pid_out <= 14'sd8191;
   else if (pid_sum < -30'sd8192)
      pid_out <= -14'sd8192;
   else
      pid_out <= pid_sum[14-1:0];
end
assign dat_o = pid_out;
endmodule
