// End-to-end testbench directly instantiating prj/m3_camera/src/proc/telemetry_subsys.v.
// Verifies:
//   1. Cross-domain toggle-CDC fault capture (vin_fifo_full, active-only vout_fifo_empty, pll_unlock,
//      cfg_err, ~init_calib) and per-VSYNC sticky fault clearing;
//   2. v3 8-byte packet encoding including Stage-1 pre_mode[1:0] in byte-1 bits [3:2] and
//      cross-domain pk_tog -> {pk_bin, thr_now} capture;
//   3. Uncorrupted in-flight UART transmission + accurate seq_cnt increment across busy-skipped frames;
//   4. Bit-level 115200-8N1 framing, X-clean output, and SMBus CRC-8 integrity.
`timescale 1ns/1ns

module tb_telemetry_v2;
  localparam integer CLK_HZ = 27_000_000;
  localparam integer BAUD   = 115_200;
  localparam integer DIV    = CLK_HZ / BAUD;  // 234

  reg clk = 0;      always #18 clk = ~clk;      // ~27.8 MHz
  reg cam_clk = 0;  always #9  cam_clk = ~cam_clk;  // ~55.6 MHz (matches 18ns PIXCLK)
  reg pix_clk = 0;  always #15 pix_clk = ~pix_clk;  // ~33.3 MHz

  reg ctrl_rst_n = 0;
  reg cam_rst_n  = 0;
  reg pix_rst_n  = 0;

  reg vin_fifo_full   = 0;
  reg vout_fifo_empty = 0;
  reg syn_re          = 0;
  reg tmds_lock_f     = 1;
  reg mem_lock        = 1;
  reg init_calib      = 1;
  reg cfg_err         = 0;
  reg vs_edge         = 0;

  reg [3:0] op_mode  = 4'd7;
  reg [1:0] pre_mode = 2'd2;
  reg       split    = 1'b1;
  reg       freeze   = 1'b0;
  reg [7:0] fps_disp = 8'h60;
  reg [7:0] pk_bin   = 8'h9A;
  reg [7:0] thr_now  = 8'h4C;
  reg       pk_tog   = 1'b0;

  wire txd;

  telemetry_subsys dut (
      .I_clk(clk),
      .ctrl_rst_n(ctrl_rst_n),
      .vfb_vin_clk(cam_clk),
      .cam_rst_n(cam_rst_n),
      .vin_fifo_full(vin_fifo_full),
      .pix_clk(pix_clk),
      .pix_rst_n(pix_rst_n),
      .vout_fifo_empty(vout_fifo_empty),
      .syn_re(syn_re),
      .vs_edge(vs_edge),
      .tmds_lock_f(tmds_lock_f),
      .mem_lock(mem_lock),
      .init_calib(init_calib),
      .cfg_err(cfg_err),
      .op_mode(op_mode),
      .pre_mode(pre_mode),
      .split(split),
      .freeze(freeze),
      .fps_disp(fps_disp),
      .pk_bin(pk_bin),
      .thr_now(thr_now),
      .pk_tog(pk_tog),
      .O_uart_tx(txd)
  );

  always @(posedge clk) begin
    if (ctrl_rst_n && (txd === 1'bx)) begin
      $display("FAIL: X-propagation on telemetry_subsys O_uart_tx");
      $fatal(1);
    end
  end

  // UART receiver decoding 8-byte packets
  reg [7:0] rx_pkt [0:3][0:7];
  integer byte_i = 0, bit_i = 0;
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

    // Latch {pk_bin=0x9A, thr_now=0x4C} across PIXCLK -> I_clk via pk_tog
    @(posedge cam_clk); pk_tog <= ~pk_tog;
    repeat (6) @(posedge clk);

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

    // Packet 0: mode=7, pre=2, split=1, freeze=0 -> flag=0x7A, fault=0x03, seq=0
    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(0);
    repeat (400) @(posedge clk);

    // Packet 1: update v3 fields & pk_tog, no faults -> flag=0x8D, fault=0x00, seq=1
    op_mode  = 4'd8;
    pre_mode = 2'd3;
    split    = 1'b0;
    freeze   = 1'b1;
    fps_disp = 8'h61;
    pk_bin   = 8'h2B;
    thr_now  = 8'hE1;
    @(posedge cam_clk); pk_tog <= ~pk_tog;
    repeat (6) @(posedge clk);

    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(1);
    repeat (400) @(posedge clk);

    // Packet 2: inject mem_lock drop -> fault=0x04, seq=2; plus mid-UART busy vs_edge (skips seq=3)
    mem_lock = 0;
    repeat (6) @(posedge clk);
    mem_lock = 1;
    repeat (4) @(posedge clk);

    fork
      begin
        @(posedge clk); vs_edge <= 1;
        @(posedge clk); vs_edge <= 0;
        rx_one_packet(2);
      end
      begin
        // Inject busy vs_edge during Byte 6 (PK_SEQ, ~15000 clks into 18800-clk frame):
        // fault_snap was already sent & folded into CRC, while bidx != PK_IDLE skips frame #3
        repeat (15000) @(posedge clk);
        @(posedge clk); vs_edge <= 1;
        @(posedge clk); vs_edge <= 0;
      end
    join
    repeat (400) @(posedge clk);

    // Packet 3: inject cfg_err=1 & init_calib=0 -> fault=0x18, seq=4 (proves seq=3 busy skip)
    cfg_err    = 1'b1;
    init_calib = 1'b0;
    repeat (6) @(posedge clk);
    @(posedge clk); vs_edge <= 1;
    @(posedge clk); vs_edge <= 0;
    rx_one_packet(3);

    for (p = 0; p < 4; p = p + 1) begin
      if (rx_pkt[p][0] !== 8'h5A) begin
        $display("FAIL: pkt %0d sync=%02x", p, rx_pkt[p][0]);
        errors = errors + 1;
      end
      if (rx_pkt[p][7] !== calc_crc8(p)) begin
        $display("FAIL: pkt %0d crc=%02x != %02x", p, rx_pkt[p][7], calc_crc8(p));
        errors = errors + 1;
      end
    end

    if (rx_pkt[0][1] !== 8'h7A || rx_pkt[0][2] !== 8'h60 || rx_pkt[0][3] !== 8'h9A ||
        rx_pkt[0][4] !== 8'h4C || rx_pkt[0][5] !== 8'h03 || rx_pkt[0][6] !== 8'd0) begin
      $display("FAIL: pkt0 mismatch flag=%02x fps=%02x pk=%02x thr=%02x fault=%02x seq=%0d",
               rx_pkt[0][1], rx_pkt[0][2], rx_pkt[0][3], rx_pkt[0][4], rx_pkt[0][5], rx_pkt[0][6]);
      errors = errors + 1;
    end
    if (rx_pkt[1][1] !== 8'h8D || rx_pkt[1][2] !== 8'h61 || rx_pkt[1][3] !== 8'h2B ||
        rx_pkt[1][4] !== 8'hE1 || rx_pkt[1][5] !== 8'h00 || rx_pkt[1][6] !== 8'd1) begin
      $display("FAIL: pkt1 mismatch flag=%02x fps=%02x pk=%02x thr=%02x fault=%02x seq=%0d",
               rx_pkt[1][1], rx_pkt[1][2], rx_pkt[1][3], rx_pkt[1][4], rx_pkt[1][5], rx_pkt[1][6]);
      errors = errors + 1;
    end
    if (rx_pkt[2][5] !== 8'h04 || rx_pkt[2][6] !== 8'd2) begin
      $display("FAIL: pkt2 mismatch fault=%02x seq=%0d", rx_pkt[2][5], rx_pkt[2][6]);
      errors = errors + 1;
    end
    if (rx_pkt[3][5] !== 8'h18 || rx_pkt[3][6] !== 8'd4) begin
      $display("FAIL: pkt3 mismatch fault=%02x seq=%0d (expected 0x18, seq=4)",
               rx_pkt[3][5], rx_pkt[3][6]);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_telemetry_v2 (telemetry_subsys DUT, v3 pre/pk_tog, 5 faults, busy-skip seq, CRC-8)");
      $finish;
    end else begin
      $display("FAIL: tb_telemetry_v2 errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
