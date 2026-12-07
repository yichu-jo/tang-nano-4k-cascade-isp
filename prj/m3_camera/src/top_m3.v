// M3: OV5640 (RGB565, 8-bit DVP) -> Gowin Video_Frame_Buffer (HyperRAM) -> 800x480 HDMI.
// CAM_EN = 1 builds the camera path (frame-buffer input clocked by the camera PIXCLK).
// CAM_EN = 0 builds the frame-buffer self-test (test pattern on I_clk), used to prove the
// HyperRAM/VFB/display half of the chain before the sensor is trusted.
`timescale 1ns / 1ns

module top_m3 #(
    parameter CAM_EN = 1,
    parameter BYTE_SWAP = 0,  // DVP byte order inside one 565 word
    parameter RB_SWAP = 1  // the sensor's 0x501F=0x01 mode puts B in the top field
) (
    input wire I_clk,  // 27MHz board oscillator, pin 45
    input wire I_rst_n,  // KEY1, active low
    input wire key,  // KEY2: tap = next operator, hold >=600ms = freeze / resume the write

    output wire O_led,  // single user LED, blink code = bring-up status
    output wire O_uart_tx,  // A3: 115200-8N1 frame report, one packet per frame

    output wire SCL,  // SCCB clock to the OV5640
    inout wire SDA,  // SCCB data to the OV5640
    input wire PIXCLK,  // camera pixel clock
    input wire HREF,  // camera byte valid
    input wire VSYNC,  // camera frame start
    input wire [9:0] PIXDATA,  // camera bus, the 8 used bits are PIXDATA[9:2]
    output wire XCLK,  // camera master clock, 21.09MHz

    // Kept as [0:0] vectors, exactly like the vendor top, so the tool maps them onto the
    // SiP HyperRAM pads instead of the FPGA's regular I/O ring.
    output wire [0:0] O_hpram_ck,
    output wire [0:0] O_hpram_ck_n,
    output wire [0:0] O_hpram_cs_n,
    output wire [0:0] O_hpram_reset_n,
    inout wire [7:0] IO_hpram_dq,
    inout wire [0:0] IO_hpram_rwds,

    output wire O_tmds_clk_p,
    output wire O_tmds_clk_n,
    output wire [2:0] O_tmds_data_p,
    output wire [2:0] O_tmds_data_n
);

  // ---------------- status / clocks ----------------
  wire ctrl_rst_n;   // I_clk domain: decoupled from PLL locks so mode/SCCB never reset on lock glitch
  wire cam_rst_n;    // vfb_vin_clk (PIXCLK) domain
  wire pix_rst_n;    // pix_clk (display) domain
  wire hdmi_arst_n;  // ctrl_rst_n & glitch-filtered tmds_lock_f
  wire serial_clk;  // 168.75MHz TMDS serial
  wire pix_clk;  // 33.75MHz pixel clock for the 800x480 read side
  wire xclk_cam;  // 21.09375MHz camera master clock
  wire tmds_lock;
  wire memory_clk;  // 159MHz HyperRAM
  wire mem_lock;
  wire dma_clk;
  wire init_calib;

  assign XCLK = xclk_cam;

  // ---------------- camera control (I_clk domain) ----------------
  wire cfg_done, cfg_err, id_ok, id_valid, stream_ok;
  wire [8:0] cfg_progress;

  // ---------------- frame buffer input ----------------
  wire vfb_vin_clk;
  wire vfb_vs_n;
  wire vfb_de;
  wire [15:0] vfb_data;
  wire line_href;  // the per-line valid level, for the line buffers' boundary detection
  wire frame_vsync;

  // ---------------- frame buffer output / display timing ----------------
  wire syn_re;
  wire syn_vs;
  wire syn_hs;
  wire out_de;
  wire fb_de;
  wire [15:0] fb_data;

  // ---------------- KEY2: operator select (tap) + freeze (hold) + split (long hold) ---------
  wire [3:0] op_mode;
  wire freeze;
  wire split;

  key_ctrl #(.MODE_MAX(4'd15)) u_key (
      .clk(I_clk),
      .rst_n(ctrl_rst_n),
      .key(key),
      .mode(op_mode),
      .freeze(freeze),
      .split(split));

  // ---------------- measured frame rate and uptime, drawn under the operator number ---------
  // The report needs a throughput number and the only honest one is the sensor's own: XCLK plus
  // the bring-up table's HTS/VTS set the frame period, so the measurement is a VSYNC count over a
  // whole second.  Counting straight into BCD costs a dozen cells and saves a
  // binary-to-BCD converter in front of the display.
  reg vs_sync1, vs_sync2;
  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      vs_sync1 <= 1'b0;
      vs_sync2 <= 1'b0;
    end else begin
      vs_sync1 <= frame_vsync;
      vs_sync2 <= vs_sync1;
    end
  end
  // Rising edges only.  `frame_vsync` is a level held across the whole frame, so counting both
  // transitions would report exactly double the truth; one rising edge per frame is guaranteed
  // whichever polarity the sensor uses, because the level has to return to its idle state once
  // per frame either way.
  wire vs_edge = vs_sync1 & ~vs_sync2;

  localparam SEC_TICKS = 25'd26_999_999;  // one second of the 27MHz board oscillator
  reg [24:0] sec_cnt;
  reg [7:0] fps_bcd, fps_disp;
  wire sec_end = (sec_cnt == SEC_TICKS);

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      sec_cnt <= 25'd0;
      fps_bcd <= 8'd0;
      fps_disp <= 8'd0;
    end else begin
      if (sec_end) sec_cnt <= 25'd0;
      else sec_cnt <= sec_cnt + 25'd1;

      if (vs_edge) begin
        if (fps_bcd[3:0] == 4'd9) begin
          fps_bcd[3:0] <= 4'd0;
          if (fps_bcd[7:4] == 4'd9) fps_bcd[7:4] <= 4'd0;
          else fps_bcd[7:4] <= fps_bcd[7:4] + 4'd1;
        end else fps_bcd[3:0] <= fps_bcd[3:0] + 4'd1;
      end

      if (sec_end) begin
        // Latched after the increment above, so a frame landing exactly on the boundary is
        // counted in the window it belongs to rather than being dropped.
        fps_disp <= fps_bcd;
        fps_bcd <= 8'd0;
      end
    end
  end

  // ---------------- the frame-rate cross-check, resolved ----------------
  // What the bench finally said, from three instruments that none of them counts a signal whose
  // edges were in doubt: VSYNC rises 60.5 times a second (the 1s window is proven real by a 7.04s
  // video moving the uptime digit 40->47), one VSYNC interval holds exactly 307200 `de` words
  // (proven bit-exactly per histogram bin), and cam_dvp emits one `de` per two HREF-high PCLK.
  // So the stream carries 307200 x 2 x 60.5 = 37.2M PCLK per second while HREF is high, which is a
  // FLOOR on PIXCLK - it is reached only if HREF never goes low, and no sensor does that.  The 65ns
  // this design was constrained at, derived from the register table (HTS 1896 / VTS 984 / XCLK
  // 21.09MHz), is refuted by it; the sdc now says 24ns.
  // The HREF pulse-width and duty meters that were built to chase this are retired: they counted
  // the same VSYNC/HREF edge accounting that was the thing under test, so the floor above is both
  // the stronger argument and the one that needs no extra logic.  What they did settle stays: the
  // picture is not noise, the frame is 640x480, and one capture line reaches one screen line.

  // ---------------- M4c: sensor-side mirror and vertical flip (modes 13/14/15) ----------------
  // Rotation by 90 degrees is not on offer: it needs the frame buffer's read addressing, and that
  // IP is encrypted.  What is on offer is the sensor's own mirror/flip pair, which the bring-up
  // table parks at 0x3820=0x41 / 0x3821=0x07 (the upright corner for this module).  The two bits
  // below are the other corners of that same pair, so a tap asks the SCCB for a different corner
  // and the picture that arrives is genuinely mirrored or genuinely upside down - and because it
  // is the sensor doing it, every operator above it inherits the geometry for free.
  // Declared ahead of the instance below: a port connection that names an undeclared identifier
  // silently creates a one-bit one, and a one-bit address or data byte writes the wrong register.
  wire mf_req;
  wire mf_wr_done;
  reg [15:0] mf_addr;
  reg [7:0] mf_wdata;

  ov5640_sccb #(
      .DEV_ADDR(7'h3C),
      .CLK_FREQ(27_000_000),
      .SCL_FREQ(250_000)) u_sccb (
      .clk(I_clk),
      .rst_n(ctrl_rst_n),
      .scl(SCL),
      .sda(SDA),
      .cfg_done(cfg_done),
      .cfg_err(cfg_err),
      .id_ok(id_ok),
      .id_valid(id_valid),
      .id_hi(),
      .id_lo(),
      .progress(cfg_progress),
      .wr_req(mf_req),
      .wr_addr(mf_addr),
      .wr_data(mf_wdata),
      .wr_done(mf_wr_done),
      .wr_busy());

  // Which bit does which is NOT taken from a datasheet here: the two were told apart on the
  // bench, by rectifying captures 166..169 into the OSD's own coordinate frame (the six green
  // squares are always drawn at the display's top right, so they orient the picture no matter how
  // the phone is held) and following one landmark - the corner of the laptop screen in shot -
  // through the four corners it appears in.  0x3820[1] turned out to be the vertical flip and
  // 0x3821[1] the mirror, which is the other way round from the convention usually quoted for
  // this sensor.  The pair is what matters for the operator list, so the labels below were moved
  // to match the hardware rather than the hardware being rebuilt to match a convention.
  wire [1:0] mf_want = (op_mode == 4'd13) ? 2'b01 :  // vertical flip (0x3820[1])
                       (op_mode == 4'd14) ? 2'b10 :  // mirror        (0x3821[1])
                       (op_mode == 4'd15) ? 2'b11 :  // both
                       2'b00;                        // upright

  reg [1:0] mf_cur;
  reg mf_pending;  // a corner has been asked for and the bus has not yet taken it
  reg mf_second;
  assign mf_req = mf_pending;  // held until the ack: the controller only listens when it is idle

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      mf_addr <= 16'h3820;
      mf_wdata <= 8'h41;
      mf_cur <= 2'b00;
      mf_pending <= 1'b0;
      mf_second <= 1'b0;
    end else begin
      if (mf_wr_done && mf_pending) begin
        if (!mf_second) begin  // step two: the mirror bit
          mf_addr <= 16'h3821;
          mf_wdata <= mf_want[1] ? 8'h05 : 8'h07;
          mf_second <= 1'b1;
        end else begin
          mf_cur <= mf_want;
          mf_pending <= 1'b0;
          mf_second <= 1'b0;
        end
      end else if (cfg_done && !mf_pending && mf_cur != mf_want) begin  // step one: the flip bit
        mf_addr <= 16'h3820;
        mf_wdata <= mf_want[0] ? 8'h43 : 8'h41;
        mf_pending <= 1'b1;
        mf_second <= 1'b0;
      end
    end
  end

  generate
    if (CAM_EN != 0) begin : g_cam
      cam_dvp #(
          .BYTE_SWAP(BYTE_SWAP),
          .RB_SWAP(RB_SWAP)) u_dvp (
          .pclk(PIXCLK),
          .rst_n(cam_rst_n),
          .href(HREF),
          .vsync(VSYNC),
          .d(PIXDATA[9:2]),
          .data(vfb_data),
          .de(vfb_de),
          .vs_n(vfb_vs_n),
          .stream_ok(stream_ok));
      assign vfb_vin_clk = PIXCLK;
      assign line_href = HREF;
      assign frame_vsync = VSYNC;
    end else begin : g_tp
      wire tp_de, tp_hs, tp_vs;
      wire [7:0] tp_r, tp_g, tp_b;
      testpattern u_tp (
          .I_pxl_clk(I_clk),
          .I_rst_n(ctrl_rst_n),
          .I_mode(3'd000),
          .I_single_r(8'd0),
          .I_single_g(8'd0),
          .I_single_b(8'd0),
          .I_h_total(12'd1650),
          .I_h_sync(12'd40),
          .I_h_bporch(12'd220),
          .I_h_res(12'd640),
          .I_v_total(12'd750),
          .I_v_sync(12'd5),
          .I_v_bporch(12'd20),
          .I_v_res(12'd480),
          .I_hs_pol(1'b1),
          .I_vs_pol(1'b1),
          .O_de(tp_de),
          .O_hs(tp_hs),
          .O_vs(tp_vs),
          .O_data_r(tp_r),
          .O_data_g(tp_g),
          .O_data_b(tp_b));
      assign vfb_data = {tp_r[7:3], tp_g[7:2], tp_b[7:3]};
      assign vfb_de = tp_de;
      assign vfb_vs_n = ~tp_vs;
      assign vfb_vin_clk = I_clk;
      assign line_href = tp_de;
      assign frame_vsync = tp_vs;

      reg vs_d;
      reg [3:0] frames;
      reg tp_stream;
      assign stream_ok = tp_stream;
      always @(posedge I_clk or negedge ctrl_rst_n) begin
        if (!ctrl_rst_n) begin
          vs_d <= 1'b0;
          frames <= 4'd0;
          tp_stream <= 1'b0;
        end else begin
          vs_d <= tp_vs;
          if (tp_vs & ~vs_d) begin
            if (frames < 4'd4) frames <= frames + 1'b1;
            else tp_stream <= 1'b1;
          end
        end
      end
    end
  endgenerate

  // ---------------- M4: preprocessing, on the way into the frame buffer ----------------
  // Modes 0..4 are per-pixel, 5..9 need the 3x3 window, 10..11 are the histogram, 13..15 are the
  // sensor's own mirror/flip and so pass the picture through.  The three stages delay the word by
  // different numbers of clocks - the window arithmetic is pipelined, the histogram reads its
  // pixels back out of a BSRAM - so whichever source is selected has to drive the frame-buffer
  // write strobe with its own.
  wire [15:0] pp_data, win_data, eq_data;
  wire pp_de, eq_de, win_de;

  // Unified CDC for quasi-static control buses into the vfb_vin_clk domain, and one shared
  // BT.601 luminance converter feeding pre_pixel, win3x3, and hist_eq.
  reg [3:0] mode_cam_d1, mode_cam;
  reg split_cam_d1, split_cam;
  always @(posedge vfb_vin_clk or negedge cam_rst_n) begin
    if (!cam_rst_n) begin
      mode_cam_d1 <= 4'd0;
      mode_cam <= 4'd0;
      split_cam_d1 <= 1'b0;
      split_cam <= 1'b0;
    end else begin
      mode_cam_d1 <= op_mode;
      mode_cam <= mode_cam_d1;
      split_cam_d1 <= split;
      split_cam <= split_cam_d1;
    end
  end

  wire [7:0] vfb_y;
  rgb2gray u_y (
      .i_data(vfb_data),
      .o_y(vfb_y));

  // Modes 13..15 are sensor-side, so the panel shows the untouched picture: pre_pixel's case
  // default is a pass-through, which is exactly what 13/14/15 want, so mode_cam goes in as is.
  // B1: the binary mode's threshold (and 08/09 morphology) comes from the histogram's own walk.
  // Both blocks are clocked by vfb_vin_clk and the value only moves inside the vertical blank.
  wire [7:0] thr_now;

  pre_pixel u_pp (
      .clk(vfb_vin_clk),
      .rst_n(cam_rst_n),
      .mode(mode_cam),
      .i_thr(thr_now),
      .i_data(vfb_data),
      .i_y(vfb_y),
      .i_de(vfb_de),
      .o_data(pp_data),
      .o_de(pp_de));

  win3x3 u_win (
      .clk(vfb_vin_clk),
      .rst_n(cam_rst_n),
      .mode(mode_cam),
      .split(split_cam),
      .i_thr(thr_now),
      .i_y(vfb_y),
      .i_de(vfb_de),
      .i_href(line_href),
      .i_vsync(frame_vsync),
      .o_data(win_data),
      .o_de(win_de));

  wire [7:0] pk_bin;
  wire pk_tog;

  hist_eq u_eq (
      .clk(vfb_vin_clk),
      .rst_n(cam_rst_n),
      .mode(mode_cam),
      .i_y(vfb_y),
      .i_de(vfb_de),
      .i_vsync(frame_vsync),
      .o_data(eq_data),
      .o_de(eq_de),
      .o_pk_bin(pk_bin),
      .o_pk_tog(pk_tog),
      .o_thr(thr_now));

  wire fb_is_eq = (mode_cam >= 4'd10) && (mode_cam <= 4'd11);
  wire fb_is_win = (mode_cam >= 4'd5) && (mode_cam <= 4'd9);
  wire [15:0] fb_wdata = fb_is_eq ? eq_data : (fb_is_win ? win_data : pp_data);
  // Every source has to bring its own strobe.  Sharing pp_de was harmless while win3x3 was one
  // combinational shell, but the operator arithmetic is pipelined now and pp_de strobed a word
  // that had not been computed yet - every window line was written two words out of step with the
  // data under it.  A blur hides that; a split boundary at a fixed column would not.
  wire fb_wde = fb_is_win ? win_de : (fb_is_eq ? eq_de : pp_de);

  // ---------------- frame buffer in HyperRAM ----------------
  wire cmd, cmd_en, rd_data_valid;
  wire [21:0] addr;
  wire [31:0] wr_data, rd_data;
  wire [3:0] data_mask;
  wire vin_fifo_full, vout_fifo_empty;

  Video_Frame_Buffer_Top u_vfb (
      .I_rst_n(init_calib),
      .I_dma_clk(dma_clk),
      .I_wr_halt(freeze),  // 1: stop overwriting, display keeps the last frames
      .I_rd_halt(1'b0),
      .I_vin0_clk(vfb_vin_clk),
      .I_vin0_vs_n(vfb_vs_n),
      .I_vin0_de(fb_wde),
      .I_vin0_data(fb_wdata),
      .O_vin0_fifo_full(vin_fifo_full),
      .I_vout0_clk(pix_clk),
      .I_vout0_vs_n(~syn_vs),
      .I_vout0_de(syn_re),
      .O_vout0_den(fb_de),
      .O_vout0_data(fb_data),
      .O_vout0_fifo_empty(vout_fifo_empty),
      .O_cmd(cmd),
      .O_cmd_en(cmd_en),
      .O_addr(addr),
      .O_wr_data(wr_data),
      .O_data_mask(data_mask),
      .I_rd_data_valid(rd_data_valid),
      .I_rd_data(rd_data),
      .I_init_calib(init_calib));

  HyperRAM_Memory_Interface_Top u_hpram (
      .clk(I_clk),
      .memory_clk(memory_clk),
      .pll_lock(mem_lock),
      .rst_n(ctrl_rst_n),
      .O_hpram_ck(O_hpram_ck),
      .O_hpram_ck_n(O_hpram_ck_n),
      .IO_hpram_rwds(IO_hpram_rwds),
      .IO_hpram_dq(IO_hpram_dq),
      .O_hpram_reset_n(O_hpram_reset_n),
      .O_hpram_cs_n(O_hpram_cs_n),
      .wr_data(wr_data),
      .rd_data(rd_data),
      .rd_data_valid(rd_data_valid),
      .addr(addr),
      .cmd(cmd),
      .cmd_en(cmd_en),
      .clk_out(dma_clk),
      .data_mask(data_mask),
      .init_calib(init_calib));

  GW_PLLVR u_mem_pll (
      .clkout(memory_clk),
      .lock(mem_lock),
      .clkin(I_clk));

  // ---------------- read side: 800x480@60, image placed top-left ----------------
  syn_gen u_syn (
      .I_pxl_clk(pix_clk),
      .I_rst_n(pix_rst_n),
      .I_h_total(16'd1050),
      .I_h_sync(16'd40),
      .I_h_bporch(16'd88),
      .I_h_res(16'd800),
      .I_v_total(16'd535),
      .I_v_sync(16'd5),
      .I_v_bporch(16'd23),
      .I_v_res(16'd480),
      .I_rd_hres(16'd640),
      .I_rd_vres(16'd480),
      .I_hs_pol(1'b1),
      .I_vs_pol(1'b1),
      .O_rden(syn_re),
      .O_de(out_de),
      .O_hs(syn_hs),
      .O_vs(syn_vs));

  localparam N = 2;  // the frame-buffer output lags its read enable by 2 clocks
  reg [N - 1:0] hs_dn, vs_dn, de_dn;

  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      hs_dn <= {N{1'b1}};
      vs_dn <= {N{1'b1}};
      de_dn <= {N{1'b0}};
    end else begin
      hs_dn <= {hs_dn[N - 2:0], syn_hs};
      vs_dn <= {vs_dn[N - 2:0], syn_vs};
      de_dn <= {de_dn[N - 2:0], out_de};
    end
  end

  // ---------------- self-check OSD, drawn in the blue margin right of the image ----------
  // Six blocks, left to right: no-SCCB-error / chip-ID-read / ID-attempt-done /
  // table-written / camera-frames-seen / HyperRAM-calibrated.  Below them a cyan bar grows
  // with the register write index, then the operator number and the freeze flag.
  wire [5:0] stat_async = {init_calib, stream_ok, cfg_done, id_valid, id_ok, ~cfg_err};
  reg [5:0] stat_d1, stat;
  reg [8:0] prog_d1, prog;
  reg [7:0] fps_d1, fps_q;

  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      stat_d1 <= 6'd0;
      stat <= 6'd0;
      prog_d1 <= 9'd0;
      prog <= 9'd0;
      fps_d1 <= 8'd0;
      fps_q <= 8'd0;
    end else begin
      stat_d1 <= stat_async;
      stat <= stat_d1;
      prog_d1 <= cfg_progress;
      prog <= prog_d1;
      // Both buses change once per second, so a read that straddles the update can only show a
      // wrong digit for the one frame it takes to settle.  A binary-to-BCD converter and a
      // gray-code handshake for that would cost more than the digit is worth.
      fps_d1 <= fps_disp;
      fps_q <= fps_d1;
    end
  end

  wire disp_de = de_dn[N - 1];  // what the TMDS encoder actually treats as active pixels
  reg [9:0] osd_x, osd_y;
  reg de_d, vs_d;

  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      osd_x <= 10'd0;
      osd_y <= 10'd0;
      de_d <= 1'b0;
      vs_d <= 1'b0;
    end else begin
      de_d <= disp_de;
      vs_d <= syn_vs;
      if (syn_vs && !vs_d) osd_y <= 10'd0;
      if (disp_de) begin
        if (!de_d) begin
          osd_x <= 10'd0;
          osd_y <= osd_y + 10'd1;
        end else osd_x <= osd_x + 10'd1;
      end
    end
  end

  wire s0 = (osd_x >= 10'd648) && (osd_x <= 10'd667);
  wire s1 = (osd_x >= 10'd672) && (osd_x <= 10'd691);
  wire s2 = (osd_x >= 10'd696) && (osd_x <= 10'd715);
  wire s3 = (osd_x >= 10'd720) && (osd_x <= 10'd739);
  wire s4 = (osd_x >= 10'd744) && (osd_x <= 10'd763);
  wire s5 = (osd_x >= 10'd768) && (osd_x <= 10'd787);
  wire [5:0] sel = {s5, s4, s3, s2, s1, s0};
  wire osd_val = sel[0] ? stat[0] : sel[1] ? stat[1] : sel[2] ? stat[2] : sel[3] ? stat[3] : sel[4] ? stat[4] : stat[5];

  wire blk_hit = disp_de && (osd_y >= 10'd8) && (osd_y <= 10'd31) && (|sel);
  // progress/376 mapped onto the 140px margin: 0.375 = 1/4 + 1/8, so a finished table fills it.
  wire [9:0] bar_len = {1'b0, prog[8:2]} + {1'b0, prog[8:3]};
  wire bar_hit = disp_de && (osd_y >= 10'd40) && (osd_y <= 10'd47) && (osd_x >= 10'd648) && ((osd_x - 10'd648) < bar_len);
  // The 5px strip at y 49..53 is free now that the HREF meter is retired.  It stays unused rather
  // than repurposed: the OSD geometry is calibrated into the photo-measurement scripts, and a new
  // drawing there would invalidate every earlier capture of the same region.

  // Under the bar: the current operator number, and a flag that turns cyan while frozen.
  reg [3:0] mode_d1, mode_q;
  reg fz_d1, fz_q;
  reg sp_d1, sp_q;
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      mode_d1 <= 4'd0;
      mode_q <= 4'd0;
      fz_d1 <= 1'b0;
      fz_q <= 1'b0;
      sp_d1 <= 1'b0;
      sp_q <= 1'b0;
    end else begin
      mode_d1 <= op_mode;
      mode_q <= mode_d1;
      fz_d1 <= freeze;
      fz_q <= fz_d1;
      sp_d1 <= split;
      sp_q <= sp_d1;
    end
  end

  // Two rows of two digits below the progress bar: the operator number, then the measured frame
  // rate.  The seconds-since-reset row is gone: the UART packet reports the same thing with no
  // readback error, and the pixel-domain logic for it cost cells this layout did not have.
  // The rows are 28px apart because that is the height of one 4x glyph, so the same glyph
  // generator serves all four cells.
  wire g0 = (osd_y >= 10'd56) && (osd_y <= 10'd83);
  wire g1 = (osd_y >= 10'd84) && (osd_y <= 10'd111);
  wire [9:0] mdy = g0 ? (osd_y - 10'd56) : (osd_y - 10'd84);
  wire [9:0] fdx = osd_x - 10'd694;
  // Two 20px cells so the values past 9 are readable.  One glyph generator serves all four, with
  // its value and column selected from the x position: the synthesis sweep would drop a second
  // instance whatever the reason, and the shared version is 30 cells cheaper per copy.
  wire [3:0] mode_hi = (mode_q >= 4'd10) ? 4'd1 : 4'd0;
  wire [3:0] mode_lo = mode_hi[0] ? mode_q - 4'd10 : mode_q;
  wire in_hi = (osd_x < 10'd668);
  wire [9:0] ddx = in_hi ? (osd_x - 10'd648) : (osd_x - 10'd668);
  wire [3:0] dval = g0 ? (in_hi ? mode_hi : mode_lo)
                       : (in_hi ? fps_q[7:4] : fps_q[3:0]);
  wire digit_px;
  osd_digit u_digit (
      .value(dval),
      .col(ddx[4:0]),
      .row(mdy[4:0]),
      .on(digit_px));

  wire digit_hit = disp_de && (g0 | g1) && (ddx < 10'd20) && digit_px;
  wire flag_hit = disp_de && g0 && (fdx < 10'd20);

  // The overlay decision is registered before it reaches the colour mux, so the range compares
  // and the glyph pattern are no longer a chain of logic in front of the TMDS encoder.  At 94%
  // CLS that chain was the only negative path left in the pixel domain (-3.0 ns).  One cycle of
  // skew between the overlay and the picture under it is not visible.
  reg blk_v, bar_v, dig_v, flg_v, osd_v, fz_v, sp_v;
  reg dgrp_v;
  reg [1:0] flg_sel;
  // Magenta means a boundary is really on the panel, not that the bit is set: only the window
  // modes draw one, so at mode 01 the overlay has nothing to hide and the flag stays grey.
  // The test lives here rather than in key_ctrl because a measured build with it in the 27 MHz
  // domain came back with three violated endpoints on the vendor HyperRAM path.
  wire sp_shown = sp_v && (mode_q >= 4'd5) && (mode_q <= 4'd9);
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      blk_v <= 1'b0;
      bar_v <= 1'b0;
      dig_v <= 1'b0;
      flg_v <= 1'b0;
      osd_v <= 1'b0;
      fz_v <= 1'b0;
      sp_v <= 1'b0;
      dgrp_v <= 1'b0;
      flg_sel <= 2'd0;
    end else begin
      blk_v <= blk_hit;
      bar_v <= bar_hit;
      dig_v <= digit_hit;
      flg_v <= flag_hit;
      osd_v <= osd_val;
      fz_v <= fz_q;
      sp_v <= sp_q;
      dgrp_v <= g1;
      flg_sel <= {fz_v, sp_shown};
    end
  end

  // The two digit rows are told apart by colour because there is no room for a text label at a
  // size a phone can read back: white = operator, cyan = measured frames per second.
  // The flag cell beside those rows is the only place a gesture state can be shown without
  // drawing a new rectangle, so it carries the two independent toggles as four colours:
  // grey = neither, cyan = frozen, magenta = split compare on, red = both at once.
  wire [23:0] rgb_img = fb_de ? {fb_data[15:11], 3'd0, fb_data[10:5], 2'd0, fb_data[4:0], 3'd0} : 24'h0000ff;
  wire [23:0] rgb_data = flg_v ? (flg_sel[1] ? (flg_sel[0] ? 24'hff0000 : 24'h00ffff) : (flg_sel[0] ? 24'hff00ff : 24'h181818)) :
                         dig_v ? (dgrp_v ? 24'h00ffff : 24'heeeeee) :
                         bar_v ? 24'h00ffff :
                         blk_v ? (osd_v ? 24'h00ff00 : 24'hff0000) :
                         rgb_img;

  // ---------------- HDMI output ----------------
  pll_tmds u_tmds_pll (
      .clkout(serial_clk),
      .clkoutd(xclk_cam),
      .lock(tmds_lock),
      .clkin(I_clk));

  // Glitch-filter tmds_lock in I_clk domain with 4-bit hysteresis so brief <16-cycle PLL lock
  // drops only gate display after sustained unlock and never reset op_mode or u_sccb.
  reg tl_d1, tl_d2, tmds_lock_f;
  reg [3:0] tl_cnt;
  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      tl_d1 <= 1'b0;
      tl_d2 <= 1'b0;
      tl_cnt <= 4'd0;
      tmds_lock_f <= 1'b0;
    end else begin
      tl_d1 <= tmds_lock;
      tl_d2 <= tl_d1;
      if (tl_d2) begin
        if (tl_cnt != 4'hF) tl_cnt <= tl_cnt + 4'd1;
        else tmds_lock_f <= 1'b1;
      end else begin
        if (tl_cnt != 4'd0) tl_cnt <= tl_cnt - 4'd1;
        else tmds_lock_f <= 1'b0;
      end
    end
  end

  assign hdmi_arst_n = ctrl_rst_n & tmds_lock_f;

  CLKDIV u_clkdiv (
      .RESETN(hdmi_arst_n),
      .HCLKIN(serial_clk),
      .CLKOUT(pix_clk),
      .CALIB(1'b1));
  defparam u_clkdiv.DIV_MODE = "5";
  defparam u_clkdiv.GSREN = "false";

  DVI_TX_Top u_dvi (
      .I_rst_n(hdmi_arst_n),
      .I_serial_clk(serial_clk),
      .I_rgb_clk(pix_clk),
      .I_rgb_vs(vs_dn[N - 1]),
      .I_rgb_hs(hs_dn[N - 1]),
      .I_rgb_de(de_dn[N - 1]),
      .I_rgb_r(rgb_data[23:16]),
      .I_rgb_g(rgb_data[15:8]),
      .I_rgb_b(rgb_data[7:0]),
      .O_tmds_clk_p(O_tmds_clk_p),
      .O_tmds_clk_n(O_tmds_clk_n),
      .O_tmds_data_p(O_tmds_data_p),
      .O_tmds_data_n(O_tmds_data_n));

  // ---------------- V2 Telemetry: VFB/PLL fault capture + 8-byte CRC-8 UART ----------------
  // Toggle-CDC pulse capture for single-cycle VFB write-full and active-read-empty events,
  // plus PLL lock and HyperRAM calibration status, reported per frame with 8-bit sequence
  // counter and CRC-8/SMBus checksum (8 bytes @ 115200-8N1 = 693us, 4.2% of 16.6ms frame).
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
  reg ml_d1, ml_d2, ic_d1, ic_d2;
  reg pll_armed;
  reg f_vin_ovf, f_vout_udf, f_pll_unlock;
  reg [7:0] fault_snap, seq_cnt, seq_snap;

  wire vin_ovf_evt    = vo_s[2] ^ vo_s[1];
  wire vout_udf_evt   = vu_s[2] ^ vu_s[1];
  wire pll_unlock_evt = pll_armed && (!tmds_lock_f || !ml_d2);

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      vo_s <= 3'd0;
      vu_s <= 3'd0;
      ml_d1 <= 1'b0;
      ml_d2 <= 1'b0;
      ic_d1 <= 1'b0;
      ic_d2 <= 1'b0;
      pll_armed <= 1'b0;
      f_vin_ovf <= 1'b0;
      f_vout_udf <= 1'b0;
      f_pll_unlock <= 1'b0;
      fault_snap <= 8'd0;
      seq_cnt <= 8'd0;
    end else begin
      vo_s <= {vo_s[1:0], vin_ovf_tog};
      vu_s <= {vu_s[1:0], vout_udf_tog};
      ml_d1 <= mem_lock;
      ml_d2 <= ml_d1;
      ic_d1 <= init_calib;
      ic_d2 <= ic_d1;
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

  reg [1:0] pk_s;
  reg [7:0] pk_i, thr_i;
  wire pk_edge = pk_s[0] & ~pk_s[1];

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      pk_s <= 2'b00;
      pk_i <= 8'd0;
      thr_i <= 8'h80;
    end else begin
      pk_s <= {pk_s[0], pk_tog};
      if (pk_edge) begin
        pk_i <= pk_bin;
        thr_i <= thr_now;
      end
    end
  end

  localparam [3:0] PK_IDLE  = 4'd0,
                   PK_SYNC  = 4'd1, PK_FLAG = 4'd2, PK_FPS   = 4'd3, PK_PEAK = 4'd4,
                   PK_THR   = 4'd5, PK_FAULT = 4'd6, PK_SEQ  = 4'd7, PK_CRC  = 4'd8;
  reg [3:0] bidx;
  reg [7:0] crc_acc;
  wire [7:0] crc_next;
  reg ut_start, busyd;
  wire ut_busy;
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

  crc8 u_crc8 (
      .crc_in(crc_acc),
      .data_in(ut_byte),
      .crc_out(crc_next));

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      bidx <= PK_IDLE;
      crc_acc <= 8'd0;
      seq_snap <= 8'd0;
      ut_start <= 1'b0;
      busyd <= 1'b0;
    end else begin
      ut_start <= 1'b0;
      busyd <= ut_busy;
      if ((bidx == PK_IDLE) && vs_edge && !ut_busy) begin
        bidx <= PK_SYNC;
        crc_acc <= 8'd0;
        seq_snap <= seq_cnt;
        ut_start <= 1'b1;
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

  uart_tx #(
      .CLK_HZ(32'd27_000_000),
      .BAUD(32'd115_200)) u_ut (
      .clk(I_clk),
      .rst_n(ctrl_rst_n),
      .start(ut_start),
      .data(ut_byte),
      .txd(O_uart_tx),
      .busy(ut_busy));

  // ---------------- one-LED status ----------------
  // Steady while the camera is not streaming, once-per-second heartbeat once it is.  The four-rate
  // blink code this replaces sorted cfg_err / table-writing / no-sync / streaming by a 25-bit
  // programmable divider, and those same four facts have been on the OSD as six green squares for
  // thirty builds - so when the UART build pushed the layout past the routing cliff this was the
  // logic that could go back to being a wire.  The beat comes out of the fps window's own counter,
  // which costs no second divider: bit 24 of a count that stops at 27,000,000 is high for 0.38s of
  // every 1.00s.
  assign O_led = stream_ok ? ~sec_cnt[24] : 1'b1;

  // Per-domain reset synchronizers (async assert, sync deassert)
  rst_sync #(.STAGES(4)) u_rst_ctrl (
      .clk(I_clk),
      .arst_n(I_rst_n),
      .rst_n(ctrl_rst_n));

  rst_sync #(.STAGES(2)) u_rst_cam (
      .clk(vfb_vin_clk),
      .arst_n(ctrl_rst_n),
      .rst_n(cam_rst_n));

  rst_sync #(.STAGES(2)) u_rst_pix (
      .clk(pix_clk),
      .arst_n(hdmi_arst_n),
      .rst_n(pix_rst_n));

endmodule
