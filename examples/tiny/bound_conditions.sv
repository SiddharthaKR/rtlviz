module bound_child (
  input logic clk, en, sel_a, sel_b, u,
  output logic y
);
  always_ff @(posedge clk)
    if (en) y <= sel_a ? (sel_b ? 1'b0 : u) : 1'b0;
endmodule

module bound_conditions (
  input logic clk, en, select_a, select_b, u,
  output wire y_a, y_b, y_c
);
  bound_child inst_a (.clk(clk), .en(en), .sel_a(select_a),
                      .sel_b(select_b), .u(u), .y(y_a));
  bound_child inst_b (.clk(clk), .en(en), .sel_a(select_a),
                      .sel_b(select_a), .u(u), .y(y_b));
  bound_child inst_c (.clk(clk), .en(1'b1), .sel_a(select_a),
                      .sel_b(select_b), .u(u), .y(y_c));
endmodule
