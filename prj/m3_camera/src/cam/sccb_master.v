// OV5640 SCCB/I2C master: 16-bit register address, write and read, every ACK checked.
// Single clock domain (sys_clk 27MHz) - no derived or gated clocks.
// SCL is push-pull (the sensor is the only slave), SDA is open-drain.
`timescale 1ns / 1ns

module sccb_master #(
    parameter CLK_FREQ = 27_000_000,  // sys_clk in Hz
    parameter SCL_FREQ = 250_000  // target SCL in Hz
) (
    input wire clk,  // 27MHz
    input wire rst_n,  // active low, asynchronous

    input wire start,  // 1-clock pulse: launch one transfer
    input wire rw,  // 0 = read, 1 = write
    input wire [6:0] dev_addr,  // 7-bit slave address, OV5640 = 7'h3C
    input wire [15:0] reg_addr,  // 16-bit register address, MSB first
    input wire [7:0] wdata,  // byte written in write mode
    output reg [7:0] rdata,  // byte read in read mode, valid with done
    output reg done,  // 1-clock pulse at transfer end
    output reg nack,  // sticky: some ACK slot returned NACK, cleared on start

    output wire scl,  // to sensor SCCB clock
    inout wire sda  // to sensor SCCB data
);

  // One SCL period is split into four quarters: SCL low, SCL low, SCL high, SCL high+sample.
  localparam BIT_T = CLK_FREQ / SCL_FREQ;  // sys clk per SCL bit, 108 at 27MHz/250kHz
  localparam [7:0] Q1 = BIT_T / 4;  // 27
  localparam [7:0] Q2 = BIT_T / 2;  // 54
  localparam [7:0] Q3 = (BIT_T * 3) / 4;  // 81
  localparam [7:0] Q4 = BIT_T - 1;  // 107, last count of a bit slot

  localparam OP_START = 3'd0,
  OP_STOP = 3'd1,
  OP_WR = 3'd2,
  OP_RD = 3'd3,
  OP_ACK_IN = 3'd4,
  OP_ACK_OUT = 3'd5;

  localparam E_IDLE = 1'd0,
  E_RUN = 1'd1;

  reg engine;  // E_IDLE / E_RUN
  reg [3:0] sel_step;  // index of the op being executed
  reg [7:0] cnt;  // position inside the current bit slot
  reg [2:0] bit_cnt;  // remaining bits of a byte op
  reg [7:0] shift;  // byte transmitted / received, MSB first
  reg [7:0] ld;  // byte to load for the next op
  wire [3:0] ns;  // next step
  reg [2:0] op;  // op of the current step
  reg [3:0] step_max;  // last step index of the transfer

  // latched transfer request
  reg rw_r;
  reg [6:0] dev_r;
  reg [15:0] reg_r;
  reg [7:0] data_r;

  reg sda_out;
  reg sda_oe;
  reg scl_q;
  reg fresh;  // 1: the next cnt==0 is the first bit slot of a new op

  wire sda_in = sda;
  wire is_rd = ~rw_r;  // rw=1 writes, rw=0 reads

  assign scl = scl_q;
  assign sda = sda_oe ? sda_out : 1'bz;

  assign ns = sel_step + 4'd1;

  // op list: write = START, W(dev|0), A, W(addr_h), A, W(addr_l), A, W(data), A, STOP
  //          read  = ... A, START, W(dev|1), A, R, NACK, STOP
  always @(*) begin
    if (is_rd) begin
      case (sel_step)
        4'd0: op = OP_START;
        4'd1, 4'd3, 4'd5, 4'd8: op = OP_WR;
        4'd2, 4'd4, 4'd6, 4'd9: op = OP_ACK_IN;
        4'd7: op = OP_START;
        4'd10: op = OP_RD;
        4'd11: op = OP_ACK_OUT;
        default: op = OP_STOP;
      endcase
    end else begin
      case (sel_step)
        4'd0: op = OP_START;
        4'd1, 4'd3, 4'd5, 4'd7: op = OP_WR;
        4'd2, 4'd4, 4'd6, 4'd8: op = OP_ACK_IN;
        default: op = OP_STOP;
      endcase
    end
  end

  // byte to be loaded for the step that follows the current one
  always @(*) begin
    ld = 8'hFF;
    if (is_rd) begin
      case (ns)
        4'd1: ld = {dev_r, 1'b0};
        4'd3: ld = reg_r[15:8];
        4'd5: ld = reg_r[7:0];
        4'd8: ld = {dev_r, 1'b1};
        default: ld = 8'hFF;
      endcase
    end else begin
      case (ns)
        4'd1: ld = {dev_r, 1'b0};
        4'd3: ld = reg_r[15:8];
        4'd5: ld = reg_r[7:0];
        4'd7: ld = data_r;
        default: ld = 8'hFF;
      endcase
    end
  end

  // is the current op finished after this bit slot?
  wire op_last_bit = (bit_cnt == 3'd0);
  wire op_is_byte = (op == OP_WR) || (op == OP_RD);
  wire op_done = op_is_byte ? op_last_bit : 1'b1;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      engine <= E_IDLE;
      sel_step <= 4'd0;
      cnt <= 8'd0;
      bit_cnt <= 3'd7;
      shift <= 8'd0;
      rw_r <= 1'b0;
      dev_r <= 7'd0;
      reg_r <= 16'd0;
      data_r <= 8'd0;
      sda_out <= 1'b1;
      sda_oe <= 1'b0;
      scl_q <= 1'b1;
      fresh <= 1'b0;
      done <= 1'b0;
      nack <= 1'b0;
      rdata <= 8'd0;
    end else begin
      done <= 1'b0;
      case (engine)
        E_IDLE: begin
          scl_q <= 1'b1;
          sda_oe <= 1'b0;
          sda_out <= 1'b1;
          if (start) begin
            rw_r <= rw;
            dev_r <= dev_addr;
            reg_r <= reg_addr;
            data_r <= wdata;
            step_max <= (rw) ? 4'd9 : 4'd12;
            nack <= 1'b0;
            sel_step <= 4'd0;
            cnt <= 8'd0;
            fresh <= 1'b1;
            engine <= E_RUN;
          end
        end
        E_RUN: begin
          // cnt must advance on every cycle; only the end of a bit slot wraps it.
          if (cnt == Q4) begin
            cnt <= 8'd0;
            if (op == OP_RD && op_last_bit) rdata <= shift;
            if (op_done) begin
              if (sel_step == step_max) begin
                engine <= E_IDLE;
                done <= 1'b1;
                scl_q <= 1'b1;
                sda_oe <= 1'b0;
                sda_out <= 1'b1;
              end else begin
                sel_step <= ns;
                shift <= ld;
                fresh <= 1'b1;
              end
            end else begin
              bit_cnt <= bit_cnt - 1'b1;
              if (op == OP_WR) shift <= {shift[6:0], 1'b0};
            end
          end else begin
            cnt <= cnt + 1'b1;
            if (cnt == 8'd0) begin
              // start of a bit slot: SCL low, put the bit on SDA
              scl_q <= 1'b0;
              if (fresh) begin
                bit_cnt <= 3'd7;
                fresh <= 1'b0;
              end
              case (op)
                OP_START: begin
                  sda_oe <= 1'b1;
                  sda_out <= 1'b1;
                end
                OP_STOP: begin
                  sda_oe <= 1'b1;
                  sda_out <= 1'b0;
                end
                OP_WR: begin
                  sda_oe <= 1'b1;
                  sda_out <= shift[7];
                end
                OP_RD, OP_ACK_IN: sda_oe <= 1'b0;
                OP_ACK_OUT: begin
                  sda_oe <= 1'b1;
                  sda_out <= 1'b1;
                end
                default: ;
              endcase
            end else if (cnt == Q1) begin
              if (op == OP_START) scl_q <= 1'b1;  // SCL up first, SDA falls one quarter later
            end else if (cnt == Q2) begin
              if (op == OP_START) sda_out <= 1'b0;  // SDA falls while SCL is high: START
              else scl_q <= 1'b1;  // byte and ACK slots: SCL up, sample near the end
            end else if (cnt == Q3) begin
              if (op == OP_STOP) sda_out <= 1'b1;  // SDA rises while SCL is high: STOP
            end else if (cnt == (Q4 - 8'd2)) begin
              if (op == OP_ACK_IN && sda_in) nack <= 1'b1;
              else if (op == OP_RD) shift <= {shift[6:0], sda_in};
            end
          end
        end
        default: engine <= E_IDLE;
      endcase
    end
  end

endmodule
