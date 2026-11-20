// Independent reproduction of a generate-local declaration shadowing a
// module-level sum operand. Deliberately undriven; never repair the wiring.
module generate_shadow #(parameter DERIVATIVE = 0)(
    input clk, input signed [7:0] x, output signed [10:0] y
);
    reg signed [7:0] error;
    reg signed [9:0] kp_reg;
    reg signed [9:0] ki_mult;
    reg signed [9:0] int_reg;
    reg signed [9:0] kd_reg, kd_reg_r, kd_reg_s;
    always @(posedge clk) begin
        error <= x;
        kp_reg <= error * 2;
        ki_mult <= error * 3;
        int_reg <= int_reg + ki_mult;
    end
    generate if (DERIVATIVE == 1) begin : dpath
        wire signed [9:0] kd_mult = error * 5;
        reg signed [9:0] kd_reg, kd_reg_r, kd_reg_s;
        always @(posedge clk) begin
            kd_reg <= kd_mult;
            kd_reg_r <= kd_reg;
            kd_reg_s <= kd_reg - kd_reg_r;
        end
    end endgenerate
    wire signed [10:0] pid_sum = kp_reg + int_reg + kd_reg_s;
    assign y = pid_sum;
endmodule
