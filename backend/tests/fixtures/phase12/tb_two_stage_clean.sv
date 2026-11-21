// Phase 12 lint fixture: clean testbench around examples/tiny/two_stage.sv.
module tb_two_stage_clean;
  logic        clk;
  logic        rst;
  logic [15:0] x;
  logic [15:0] y, z;
  logic [32:0] b;

  initial clk = 1'b0;
  always #5 clk = ~clk;

  two_stage #(.W(16)) dut (
    .clk(clk), .rst(rst),
    .x(x),
    .y(y), .z(z),
    .b(b)
  );

  initial begin
    rst = 1'b1;
    x = '0; y = 16'd0; z = 16'd0;
    @(posedge clk);
    rst = 1'b0;
    y = 16'd3;
    z = 16'd4;
    repeat (3) @(posedge clk);
    if (b !== 33'd0) $display("mismatch: %0d", b);
    $finish;
  end
endmodule
