`timescale 1ns/1ps
module tb_two_stage;
  localparam int W = 16;
  logic clk = 0, rst = 1;
  logic [W-1:0] x, y, z;
  logic [2*W:0] b;
  int errors = 0;

  two_stage #(.W(W)) dut (.clk(clk), .rst(rst), .x(x), .y(y), .z(z), .b(b));

  always #5 clk = ~clk;

  initial begin
    x = 1; y = 2; z = 3;
    // reset for two edges
    repeat (2) @(posedge clk);
    #1 rst = 0;
    // edge 1 after reset release: a <= x+y = 3, b <= a(=0)*z = 0
    @(posedge clk); #1;
    if (b !== 0) begin $display("FAIL: cycle1 b=%0d expected 0", b); errors++; end
    // edge 2: b <= a(=3)*z(=3) = 9
    @(posedge clk); #1;
    if (b !== 9) begin $display("FAIL: cycle2 b=%0d expected 9", b); errors++; end
    // stays 9 while inputs are held
    @(posedge clk); #1;
    if (b !== 9) begin $display("FAIL: cycle3 b=%0d expected 9", b); errors++; end
    if (errors == 0) $display("PASS: b == 9 two clocks after reset release");
    else $display("FAIL: %0d error(s)", errors);
    $finish;
  end
endmodule
