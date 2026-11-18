module pipeline #(
    parameter int W = 8
) (
    input logic clk,
    input logic [W-1:0] data_i,
    output logic [W-1:0] data_o
);
    logic [W-1:0] stage;
    always_ff @(posedge clk) begin
        stage <= data_i;
        data_o <= stage;
    end
endmodule
