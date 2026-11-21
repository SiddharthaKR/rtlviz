module labeled_read #(parameter PSR=12)
  (input clk, ren, input [3:0] addr, output reg [31:0] rdata, output reg ack);
  always @(posedge clk) if (ren) casez(addr[3:0])
    4'h2: begin ack <= 1'b1; rdata <= PSR; end
    default: begin ack <= 1'b0; rdata <= 0; end
  endcase
endmodule
