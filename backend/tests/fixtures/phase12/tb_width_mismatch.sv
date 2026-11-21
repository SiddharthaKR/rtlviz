// Phase 12 lint fixture: injected port width mismatch (8-bit signal on 16-bit port x, line 14).
module tb_width_mismatch;
  logic        clk;
  logic        rst;
  logic [7:0]  x_narrow;
  logic [15:0] y, z;
  logic [32:0] b;

  initial clk = 1'b0;
  always #5 clk = ~clk;

  two_stage #(.W(16)) dut (
    .clk(clk), .rst(rst),
    .x(x_narrow),
    .y(y), .z(z),
    .b(b)
  );

  initial begin
    rst = 1'b1;
    x_narrow = '0; y = 16'd0; z = 16'd0;
    @(posedge clk);
    rst = 1'b0;
    y = 16'd3;
    z = 16'd4;
    repeat (3) @(posedge clk);
    if (b !== 33'd0) $display("mismatch: %0d", b);
    $finish;
  end
endmodule
