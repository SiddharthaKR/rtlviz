module fsm_counter (
  input  logic clk, rst, start, ready,
  output logic done
);
  typedef enum logic [1:0] {IDLE, LOAD, CALC, WAIT_RDY} state_t;
  state_t state;
  logic [3:0] cnt;
  always_ff @(posedge clk)
    if (rst) state <= IDLE;
    else case (state)
      IDLE:     if (start) state <= LOAD;
      LOAD:     begin cnt <= 4'd9; state <= CALC; end
      CALC:     if (cnt == 0) state <= WAIT_RDY; else cnt <= cnt - 1;
      WAIT_RDY: if (ready) state <= IDLE;
      default:  state <= IDLE;
    endcase
  assign done = (state == WAIT_RDY) && ready;
endmodule
