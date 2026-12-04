// OV5640 bring-up controller: power-on wait, chip-ID read, then the 375-entry
// register table from ov5640_regs_rom, one SCCB write at a time, with NACK retry.
`timescale 1ns / 1ns

module ov5640_sccb #(
    parameter DEV_ADDR = 7'h3C,  // OV5640 7-bit SCCB address (0x78 >> 1)
    parameter WAIT_CLKS = 22'd2_700_000,  // 100ms @ 27MHz before the first SCCB access
    parameter CLK_FREQ = 27_000_000,
    parameter SCL_FREQ = 250_000
) (
    input wire clk,  // 27MHz
    input wire rst_n,  // active low

    output wire scl,
    inout wire sda,

    output reg cfg_done,  // whole table written
    output reg cfg_err,  // a register still NACKed after retries
    output reg id_ok,  // chip ID read back as 0x56 0x40
    output reg id_valid,  // an ID read has completed (either way)
    output reg [7:0] id_hi,  // 0x300A, expect 0x56
    output reg [7:0] id_lo,  // 0x300B, expect 0x40
    output reg [8:0] progress,  // registers written so far

    // Runtime single-register write, for the knobs that are not part of the bring-up table
    // (sensor mirror and flip).  wr_req is a one-clock request; it is only accepted once the
    // table is down, because until then the bus is busy and a lost request would be invisible.
    input wire wr_req,
    input wire [15:0] wr_addr,
    input wire [7:0] wr_data,
    output reg wr_done,  // one clock: the write landed (or its retries ran out)
    output wire wr_busy  // the controller is not listening for requests
);

  localparam [8:0] REG_NUM = 9'd376;  // entries in ov5640_regs_rom, incl. the stream-on write

  localparam S_WAIT = 4'd0,
  S_ID_H_REQ = 4'd1,
  S_ID_H_GOT = 4'd2,
  S_ID_L_REQ = 4'd3,
  S_ID_L_GOT = 4'd4,
  S_ID_SETTLE = 4'd5,
  S_ROM_ADDR = 4'd6,
  S_ROM_DATA = 4'd7,
  S_WR_REQ = 4'd8,
  S_WR_WAIT = 4'd9,
  S_WR_CHECK = 4'd10,
  S_DONE = 4'd11,
  S_R_WAIT = 4'd12,
  S_R_CHECK = 4'd13;

  reg [3:0] state;
  reg [21:0] cnt_wait;
  reg [2:0] retry;
  reg [8:0] rom_addr;
  reg [8:0] rom_addr_d;
  wire [23:0] rom_q;
  reg start;
  reg rw;
  reg [15:0] reg_addr;
  reg [7:0] wdata;
  reg [7:0] id_hi_r;
  wire [7:0] rdata;
  wire done;
  wire nack;

  assign wr_busy = (state != S_DONE);

  ov5640_regs_rom regs_rom (  // .REG_NUM not used, table size is the localparam above
      .clk(clk),
      .addr(rom_addr),
      .q(rom_q));

  sccb_master #(
      .CLK_FREQ(CLK_FREQ),
      .SCL_FREQ(SCL_FREQ)) master (
      .clk(clk),
      .rst_n(rst_n),
      .start(start),
      .rw(rw),
      .dev_addr(DEV_ADDR),
      .reg_addr(reg_addr),
      .wdata(wdata),
      .rdata(rdata),
      .done(done),
      .nack(nack),
      .scl(scl),
      .sda(sda));

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= S_WAIT;
      cnt_wait <= 22'd0;
      retry <= 3'd0;
      rom_addr <= 9'd0;
      rom_addr_d <= 9'd0;
      start <= 1'b0;
      rw <= 1'b0;
      reg_addr <= 16'd0;
      wdata <= 8'd0;
      id_hi_r <= 8'd0;
      id_hi <= 8'd0;
      id_lo <= 8'd0;
      id_ok <= 1'b0;
      id_valid <= 1'b0;
      cfg_done <= 1'b0;
      cfg_err <= 1'b0;
      progress <= 9'd0;
      wr_done <= 1'b0;
    end else begin
      start <= 1'b0;
      wr_done <= 1'b0;
      case (state)
        S_WAIT: begin  // let XCLK run and the sensor settle before talking SCCB
          if (cnt_wait == WAIT_CLKS - 22'd1) state <= S_ID_H_REQ;
          else cnt_wait <= cnt_wait + 1'b1;
        end
        S_ID_H_REQ: begin
          rw <= 1'b0;
          reg_addr <= 16'h300A;
          start <= 1'b1;
          state <= S_ID_H_GOT;
        end
        S_ID_H_GOT: begin
          if (done) begin
            id_hi_r <= rdata;
            state <= S_ID_L_REQ;
          end
        end
        S_ID_L_REQ: begin
          rw <= 1'b0;
          reg_addr <= 16'h300B;
          start <= 1'b1;
          state <= S_ID_L_GOT;
        end
        S_ID_L_GOT: begin
          if (done) begin
            id_hi <= id_hi_r;
            id_lo <= rdata;
            id_ok <= (id_hi_r == 8'h56) && (rdata == 8'h40);
            id_valid <= 1'b1;
            retry <= retry + 3'd1;
            state <= S_ID_SETTLE;
          end
        end
        S_ID_SETTLE: begin  // up to 4 ID reads spaced 5ms apart, then configure the sensor regardless
          if (id_ok || retry >= 3'd4) begin
            retry <= 3'd0;
            rom_addr <= 9'd0;
            cnt_wait <= 22'd0;
            state <= S_ROM_ADDR;
          end else if (cnt_wait == 22'd135_000) begin
            cnt_wait <= 22'd0;
            state <= S_ID_H_REQ;
          end else cnt_wait <= cnt_wait + 22'd1;
        end
        S_ROM_ADDR: begin  // synchronous ROM: one clock of read latency
          rom_addr_d <= rom_addr;
          state <= S_ROM_DATA;
        end
        S_ROM_DATA: begin
          rw <= 1'b1;
          reg_addr <= rom_q[23:8];
          wdata <= rom_q[7:0];
          start <= 1'b1;
          state <= S_WR_WAIT;
        end
        S_WR_WAIT: begin
          if (done) state <= S_WR_CHECK;
        end
        S_WR_CHECK: begin
          if (nack && retry < 3'd3) begin
            retry <= retry + 3'd1;
            state <= S_ROM_DATA;  // resend the same register
          end else begin
            retry <= 3'd0;
            if (nack) cfg_err <= 1'b1;
            progress <= rom_addr_d;
            if (rom_addr_d == REG_NUM - 9'd1) state <= S_DONE;
            else begin
              rom_addr <= rom_addr_d + 9'd1;
              state <= S_ROM_ADDR;
            end
          end
        end
        S_DONE: begin
          cfg_done <= 1'b1;
          // The table is down and the bus is idle: this is the only place a runtime request is
          // taken, so a request that arrives during bring-up is simply not acknowledged and the
          // requester keeps it pending until the next pass.  !wr_done is what stops the request
          // being taken twice: wr_done pulses in the same interval that the state comes back here,
          // and a requester that holds its level until the ack would otherwise re-issue it.
          if (wr_req && !wr_done) begin
            rw <= 1'b1;
            reg_addr <= wr_addr;
            wdata <= wr_data;
            retry <= 3'd0;
            start <= 1'b1;
            state <= S_R_WAIT;
          end
        end
        S_R_WAIT: begin  // a runtime write, not part of the table, so progress stays put
          if (done) state <= S_R_CHECK;
        end
        S_R_CHECK: begin
          if (nack && retry < 3'd3) begin
            retry <= retry + 3'd1;
            rw <= 1'b1;
            start <= 1'b1;
            state <= S_R_WAIT;
          end else begin
            wr_done <= 1'b1;  // no cfg_err: a failed knob write must not read as a broken sensor
            state <= S_DONE;
          end
        end
        default: state <= S_WAIT;
      endcase
    end
  end

endmodule
