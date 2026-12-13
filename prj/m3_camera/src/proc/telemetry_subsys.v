// Telemetry & Fault Diagnostics Subsystem (I_clk 27MHz domain).
// Captures cross-domain VFB overflow/underflow pulses (toggle-CDC), PLL unlock, SCCB error,
// HyperRAM calibration state, and emits 8-byte CRC-8/SMBus packets (backwards-compatible with
// v2, carrying Stage-1 `pre_mode[1:0]` in byte-1 bits [3:2]).
`timescale 1ns / 1ns

module telemetry_subsys (
    input wire       I_clk,
    input wire       ctrl_rst_n,

    // Event sources from async domains
    input wire       vfb_vin_clk,
    input wire       cam_rst_n,
    input wire       vin_fifo_full,

    input wire       pix_clk,
    input wire       pix_rst_n,
    input wire       vout_fifo_empty,
    input wire       syn_re,

    input wire       vs_edge,
    input wire       tmds_lock_f,
    input wire       mem_lock,
    input wire       init_calib,
    input wire       cfg_err,

    // Telemetry payload fields
    input wire [3:0] op_mode,
    input wire [1:0] pre_mode,
    input wire       split,
    input wire       freeze,
    input wire [7:0] fps_disp,
    input wire [7:0] pk_bin,
    input wire [7:0] thr_now,
    input wire       pk_tog,

    output wire      O_uart_tx
);

  reg vin_ovf_tog;
  always @(posedge vfb_vin_clk or negedge cam_rst_n) begin
    if (!cam_rst_n) vin_ovf_tog <= 1'b0;
    else if (vin_fifo_full) vin_ovf_tog <= ~vin_ovf_tog;
  end

  reg vout_udf_tog;
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) vout_udf_tog <= 1'b0;
    else if (vout_fifo_empty && syn_re) vout_udf_tog <= ~vout_udf_tog;
  end

  reg [2:0] vo_s, vu_s;
  reg       ml_d1, ml_d2, ic_d1, ic_d2;
  reg       pll_armed;
  reg       f_vin_ovf, f_vout_udf, f_pll_unlock;
  reg [7:0] fault_snap, seq_cnt, seq_snap;

  wire vin_ovf_evt    = vo_s[2] ^ vo_s[1];
  wire vout_udf_evt   = vu_s[2] ^ vu_s[1];
  wire pll_unlock_evt = pll_armed && (!tmds_lock_f || !ml_d2);

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      vo_s <= 3'd0; vu_s <= 3'd0;
      ml_d1 <= 1'b0; ml_d2 <= 1'b0; ic_d1 <= 1'b0; ic_d2 <= 1'b0;
      pll_armed <= 1'b0;
      f_vin_ovf <= 1'b0; f_vout_udf <= 1'b0; f_pll_unlock <= 1'b0;
      fault_snap <= 8'd0; seq_cnt <= 8'd0;
    end else begin
      vo_s <= {vo_s[1:0], vin_ovf_tog};
      vu_s <= {vu_s[1:0], vout_udf_tog};
      ml_d1 <= mem_lock; ml_d2 <= ml_d1;
      ic_d1 <= init_calib; ic_d2 <= ic_d1;
      if (tmds_lock_f && ml_d2) pll_armed <= 1'b1;

      if (vs_edge) begin
        seq_cnt      <= seq_cnt + 8'd1;
        fault_snap   <= {3'b000, ~ic_d2, cfg_err, f_pll_unlock, f_vout_udf, f_vin_ovf};
        f_vin_ovf    <= vin_ovf_evt;
        f_vout_udf   <= vout_udf_evt;
        f_pll_unlock <= pll_unlock_evt;
      end else begin
        if (vin_ovf_evt)    f_vin_ovf    <= 1'b1;
        if (vout_udf_evt)   f_vout_udf   <= 1'b1;
        if (pll_unlock_evt) f_pll_unlock <= 1'b1;
      end
    end
  end

  reg [1:0] pk_s;
  reg [7:0] pk_i, thr_i;
  wire      pk_edge = pk_s[0] ^ pk_s[1];

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      pk_s <= 2'b00; pk_i <= 8'd0; thr_i <= 8'h80;
    end else begin
      pk_s <= {pk_s[0], pk_tog};
      if (pk_edge) begin
        pk_i  <= pk_bin;
        thr_i <= thr_now;
      end
    end
  end

  localparam [3:0] PK_IDLE  = 4'd0,
                   PK_SYNC  = 4'd1, PK_FLAG = 4'd2, PK_FPS   = 4'd3, PK_PEAK = 4'd4,
                   PK_THR   = 4'd5, PK_FAULT = 4'd6, PK_SEQ  = 4'd7, PK_CRC  = 4'd8;
  reg [3:0]  bidx;
  reg [7:0]  crc_acc;
  wire [7:0] crc_next;
  reg        ut_start, busyd;
  wire       ut_busy;
  reg [7:0]  ut_byte;

  always @(*) begin
    case (bidx)
      PK_SYNC:  ut_byte = 8'h5A;
      PK_FLAG:  ut_byte = {op_mode, pre_mode, split, freeze};
      PK_FPS:   ut_byte = fps_disp;
      PK_PEAK:  ut_byte = pk_i;
      PK_THR:   ut_byte = thr_i;
      PK_FAULT: ut_byte = fault_snap;
      PK_SEQ:   ut_byte = seq_snap;
      default:  ut_byte = crc_acc;
    endcase
  end

  crc8 u_crc8 (
      .crc_in(crc_acc),
      .data_in(ut_byte),
      .crc_out(crc_next));

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      bidx     <= PK_IDLE;
      crc_acc  <= 8'd0;
      seq_snap <= 8'd0;
      ut_start <= 1'b0;
      busyd    <= 1'b0;
    end else begin
      ut_start <= 1'b0;
      busyd    <= ut_busy;
      if ((bidx == PK_IDLE) && vs_edge && !ut_busy) begin
        bidx     <= PK_SYNC;
        crc_acc  <= 8'd0;
        seq_snap <= seq_cnt;
        ut_start <= 1'b1;
      end else if ((bidx != PK_IDLE) && busyd && !ut_busy) begin
        if (bidx == PK_CRC) bidx <= PK_IDLE;
        else begin
          crc_acc  <= crc_next;
          bidx     <= bidx + 4'd1;
          ut_start <= 1'b1;
        end
      end
    end
  end

  uart_tx #(
      .CLK_HZ(32'd27_000_000),
      .BAUD(32'd115_200)) u_ut (
      .clk(I_clk),
      .rst_n(ctrl_rst_n),
      .start(ut_start),
      .data(ut_byte),
      .txd(O_uart_tx),
      .busy(ut_busy));

endmodule
