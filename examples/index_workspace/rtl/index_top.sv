module index_top (
    input wire [7:0] data_i,
    output wire [7:0] data_o
);
    index_leaf leaf (.data_i(data_i), .data_o(data_o));
endmodule
