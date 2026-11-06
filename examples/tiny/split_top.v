module split_top(input clk, input [11:0] d, output [11:0] q, r, output [7:0] s);
    split_child #(.W(12)) child_a (.clk(clk), .d(d), .q(q), .unused());
    split_child #(.W(12)) child_b (.clk(clk), .d(d), .q(r));
    split_child child_default (.clk(clk), .d(d[7:0]), .q(s));
    split_child #(.W(12)) child_unused (.clk(clk), .d(d), .q());
endmodule
