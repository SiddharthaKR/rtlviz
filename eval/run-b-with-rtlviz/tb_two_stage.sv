`timescale 1ns/1ps
// Testbench for two_stage (W=16).
// rtlviz: x->b and y->b are exact 2 clk, z->b is exact 1 clk (reset deasserted).
// With x=1, y=2, z=3 held constant from reset release:
//   edge 1 after reset: a = x+y = 3, b = a_old*z = 0*3 = 0
//   edge 2 after reset: b = 3*3 = 9   (the 2-clk x/y path dominates)
module tb_two_stage;
  localparam int W = 16;
  logic           clk = 0, rst = 1;
  logic [W-1:0]   x, y, z;
  logic [2*W:0]   b;
  int errors = 0;

  two_stage #(.W(W)) dut (.clk(clk), .rst(rst), .x(x), .y(y), .z(z), .b(b));

  always #5 clk = ~clk;

  initial begin
    x = 1; y = 2; z = 3;
    rst = 1;
    repeat (2) @(posedge clk);
    #1 rst = 0;                    // release reset between edges
    if (b !== 0) begin $display("FAIL: b=%0d during reset (expected 0)", b); errors++; end

    @(posedge clk); #1;            // edge 1 after reset release
    if (b !== 0) begin $display("FAIL: b=%0d after edge 1 (expected 0)", b); errors++; end

    @(posedge clk); #1;            // edge 2 after reset release
    if (b !== 9) begin $display("FAIL: b=%0d after edge 2 (expected 9)", b); errors++; end

    @(posedge clk); #1;            // stays 9 with constant inputs
    if (b !== 9) begin $display("FAIL: b=%0d after edge 3 (expected 9)", b); errors++; end

    if (errors == 0) $display("PASS: b became 9 two clocks after reset release");
    else             $display("FAIL: %0d check(s) failed", errors);
    $finish;
  end
endmodule
