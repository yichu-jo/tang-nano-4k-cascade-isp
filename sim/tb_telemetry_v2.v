`timescale 1ns/1ns

module tb_telemetry_v2;
  localparam integer CLK_HZ = 27_000_000;
  localparam integer BAUD   = 115_200;
  localparam integer DIV    = CLK_HZ / BAUD;  // 234

  reg clk = 0;      always #18 clk = ~clk;      // ~27.8 MHz
  reg cam_clk = 0;  always #12 cam_clk = ~cam_clk;  // ~41.7 MHz
  reg pix_clk = 0;  always #15 pix_clk = ~pix_clk;  // ~33.3 MHz

  reg ctrl_rst_n = 0;
  reg cam_rst_n = 0;
  reg pix_rst_n = 0;

  reg vin_fifo_full = 0;
  reg vout_fifo_empty = 0;
  reg syn_re = 0;
  reg tmds_lock_f = 1;
  reg mem_lock = 1;
  reg init_calib = 1;
  reg cfg_err = 0;
  reg vs_edge = 0;
  reg [3:0] op_mode = 4'd7;
  reg split = 1'b1;
  reg freeze = 1'b0;
  reg [7:0] fps_disp = 8'h60;
  reg [7:0] pk_i = 8'h9A;
  reg [7:0] thr_i = 8'h4C;

  // Toggle-CDC fault capture (exact replica of top_m3.v)
  reg vin_ovf_tog;
  always @(posedge cam_clk or negedge cam_rst_n) begin
    if (!cam_rst_n) vin_ovf_tog <= 1'b0;
    else if (vin_fifo_full) vin_ovf_tog <= ~vin_ovf_tog;
  end

  reg vout_udf_tog;
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) vout_udf_tog <= 1'b0;
    else if (vout_fifo_empty && syn_re) vout_udf_tog <= ~vout_udf_tog;
  end

  reg [2:0] vo_s, vu_s;
  reg ml_d1, ml_d2, ic_d1, ic_d2;
  reg pll_armed;
  reg f_vin_ovf, f_vout_udf, f_pll_unlock;
  reg [7:0] fault_snap, seq_cnt, seq_snap;

  wire vin_ovf_evt    = vo_s[2] ^ vo_s[1];
  wire vout_udf_evt   = vu_s[2] ^ vu_s[1];
  wire pll_unlock_evt = pll_armed && (!tmds_lock_f || !ml_d2);

  always @(posedge clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      vo_s <= 3'd0; vu_s <= 3'd0;
      ml_d1 <= 1'b0; ml_d2 <= 1'b0;
      ic_d1 <= 1'b0; ic_d2 <= 1'b0;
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
        seq_cnt <= seq_cnt + 8'd1;
        fault_snap <= {3'b000, ~ic_d2, cfg_err, f_pll_unlock, f_vout_udf, f_vin_ovf};
        f_vin_ovf <= vin_ovf_evt;
        f_vout_udf <= vout_udf_evt;
        f_pll_unlock <= pll_unlock_evt;
      end else begin
        if (vin_ovf_evt)    f_vin_ovf    <= 1'b1;
        if (vout_udf_evt)   f_vout_udf   <= 1'b1;
        if (pll_unlock_evt) f_pll_unlock <= 1'b1;
      end
    end
  end

  localparam [3:0] PK_IDLE = 4'd0,
                   PK_SYNC = 4'd1, PK_FLAG = 4'd2, PK_FPS = 4'd3, PK_PEAK = 4'd4,
                   PK_THR  = 4'd5, PK_FAULT = 4'd6, PK_SEQ = 4'd7, PK_CRC = 4'd8;
  reg [3:0] bidx;
  reg [7:0] crc_acc;
  wire [7:0] crc_next;
  reg ut_start, busyd;
  wire ut_busy, txd;
  reg [7:0] ut_byte;
  always @(*)
  case (bidx)
    PK_SYNC:  ut_byte = 8'h5A;
    PK_FLAG:  ut_byte = {op_mode, 2'b00, split, freeze};
    PK_FPS:   ut_byte = fps_disp;
    PK_PEAK:  ut_byte = pk_i;
    PK_THR:   ut_byte = thr_i;
    PK_FAULT: ut_byte = fault_snap;
    PK_SEQ:   ut_byte = seq_snap;
    default:  ut_byte = crc_acc;
  endcase

  crc8 u_crc8 (.crc_in(crc_acc), .data_in(ut_byte), .crc_out(crc_next));

  always @(posedge clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      bidx <= PK_IDLE; crc_acc <= 8'd0; seq_snap <= 8'd0; ut_start <= 1'b0; busyd <= 1'b0;
    end else begin
      ut_start <= 1'b0;
      busyd <= ut_busy;
      if ((bidx == PK_IDLE) && vs_edge && !ut_busy) begin
        bidx <= PK_SYNC; crc_acc <= 8'd0; seq_snap <= seq_cnt; ut_start <= 1'b1;
      end else if ((bidx != PK_IDLE) && busyd && !ut_busy) begin
        if (bidx == PK_CRC) bidx <= PK_IDLE;
        else begin
          crc_acc <= crc_next;
          bidx <= bidx + 4'd1;
          ut_start <= 1'b1;
        end
      end
    end
  end

  uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_ut (
    .clk(clk), .rst_n(ctrl_rst_n), .start(ut_start), .data(ut_byte), .txd(txd), .busy(ut_busy)
  );

  // UART receiver decoding 8-byte packets
  reg [7:0] rx_pkt [0:2][0:7];
  integer pkt_idx = 0, byte_i = 0, bit_i = 0;
  reg [7:0] rx_b;

  task automatic rx_one_packet(input integer pidx);
    begin
      for (byte_i = 0; byte_i < 8; byte_i = byte_i + 1) begin
        @(negedge txd);
        repeat (DIV / 2) @(posedge clk);
        if (txd !== 1'b0) begin
          $display("FAIL: start bit high at pkt %0d byte %0d", pidx, byte_i);
          $fatal(1);
        end
        for (bit_i = 0; bit_i < 8; bit_i = bit_i + 1) begin
          repeat (DIV) @(posedge clk);
          rx_b[bit_i] = txd;
        end
        repeat (DIV) @(posedge clk);
        if (txd !== 1'b1) begin
          $display("FAIL: stop bit low at pkt %0d byte %0d", pidx, byte_i);
          $fatal(1);
        end
        rx_pkt[pidx][byte_i] = rx_b;
      end
    end
  endtask

  function [7:0] calc_crc8(input integer pidx);
    integer bi, k;
    reg [7:0] c;
    begin
      c = 8'd0;
      for (bi = 0; bi < 7; bi = bi + 1) begin
        c = c ^ rx_pkt[pidx][bi];
        for (k = 0; k < 8; k = k + 1)
          c = c[7] ? ({c[6:0], 1'b0} ^ 8'h07) : {c[6:0], 1'b0};
      end
      calc_crc8 = c;
    end
  endfunction

  integer errors = 0, p;

  initial begin
    ctrl_rst_n = 0; cam_rst_n = 0; pix_rst_n = 0;
    #200;
    ctrl_rst_n = 1; cam_rst_n = 1; pix_rst_n = 1;
    repeat (10) @(posedge clk);

    // Frame 0: inject blanking vout_fifo_empty (syn_re=0 -> MUST be ignored),
    // then 1-cycle vin_fifo_full + 1-cycle active vout_fifo_empty (syn_re=1)
    @(posedge pix_clk); vout_fifo_empty <= 1; syn_re <= 0;
    @(posedge pix_clk); vout_fifo_empty <= 0;
    repeat (4) @(posedge pix_clk);

    @(posedge cam_clk); vin_fifo_full <= 1;
    @(posedge cam_clk); vin_fifo_full <= 0;

    @(posedge pix_clk); vout_fifo_empty <= 1; syn_re <= 1;
    @(posedge pix_clk); vout_fifo_empty <= 0; syn_re <= 0;

    repeat (10) @(posedge clk);

    // Trigger Frame 0 packet (captures fault=0x03, seq=0)
    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(0);
    repeat (400) @(posedge clk);

    // Frame 1: no faults injected -> fault=0x00, seq=1
    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(1);
    repeat (400) @(posedge clk);

    // Frame 2: inject mem_lock drop -> pll_unlock fault=0x04, seq=2
    mem_lock = 0;
    repeat (6) @(posedge clk);
    mem_lock = 1;
    repeat (4) @(posedge clk);
    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(2);

    for (p = 0; p < 3; p = p + 1) begin
      if (rx_pkt[p][0] !== 8'h5A) begin
        $display("FAIL: pkt %0d sync=%02x", p, rx_pkt[p][0]);
        errors = errors + 1;
      end
      if (rx_pkt[p][6] !== p[7:0]) begin
        $display("FAIL: pkt %0d seq=%0d != %0d", p, rx_pkt[p][6], p);
        errors = errors + 1;
      end
      if (rx_pkt[p][7] !== calc_crc8(p)) begin
        $display("FAIL: pkt %0d crc=%02x != %02x", p, rx_pkt[p][7], calc_crc8(p));
        errors = errors + 1;
      end
    end
    if (rx_pkt[0][5] !== 8'h03) begin
      $display("FAIL: pkt0 fault=%02x != 03", rx_pkt[0][5]);
      errors = errors + 1;
    end
    if (rx_pkt[1][5] !== 8'h00) begin
      $display("FAIL: pkt1 fault=%02x != 00 (sticky did not clear!)", rx_pkt[1][5]);
      errors = errors + 1;
    end
    if (rx_pkt[2][5] !== 8'h04) begin
      $display("FAIL: pkt2 fault=%02x != 04", rx_pkt[2][5]);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_telemetry_v2 (CDC fault capture, 3-packet seq/CRC-8 verified)");
      $finish;
    end else begin
      $display("FAIL: tb_telemetry_v2 errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
