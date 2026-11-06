module split_child #(
    int unsigned W = 8
)(input logic clk, input logic [W-1:0] d, output logic [W-1:0] q, output wire unused);
    always_ff @(posedge clk) q <= d;
    assign unused = q[0];
endmodule
