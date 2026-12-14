// Display, OSD Self-Check & HDMI TMDS Output Subsystem (pix_clk 33.75MHz / serial_clk 168.75MHz).
// Fixes left-edge blue stripe by clamping non-valid fb_de inside active image (osd_x < 640) to black,
// adds Stage-1 pre_mode HUD row (`P0..P3` below FPS using shared osd_digit), and filters tmds_lock.
`timescale 1ns / 1ns

module disp_osd_subsys (
    input wire        I_clk,
    input wire        ctrl_rst_n,

    // Status inputs from control/camera/RAM domains
    input wire        init_calib,
    input wire        stream_ok,
    input wire        cfg_done,
    input wire        id_valid,
    input wire        id_ok,
    input wire        cfg_err,
    input wire [8:0]  cfg_progress,
    input wire [7:0]  fps_disp,
    input wire [3:0]  op_mode,
    input wire [1:0]  pre_mode,
    input wire        freeze,
    input wire        split,

    // Frame buffer read interface
    input wire        fb_de,
    input wire [15:0] fb_data,
    output wire       pix_clk,
    output wire       pix_rst_n,
    output wire       syn_re,
    output wire       syn_vs,
    output wire       tmds_lock_f,
    output wire       xclk_cam,

    // Physical TMDS pairs
    output wire       O_tmds_clk_p,
    output wire       O_tmds_clk_n,
    output wire [2:0] O_tmds_data_p,
    output wire [2:0] O_tmds_data_n
);

  wire serial_clk, tmds_lock, hdmi_arst_n;
  wire syn_hs, out_de;

  pll_tmds u_tmds_pll (
      .clkout(serial_clk),
      .clkoutd(xclk_cam),
      .lock(tmds_lock),
      .clkin(I_clk));

  // 4-bit hysteresis filter on tmds_lock in I_clk domain
  reg tl_d1, tl_d2, tl_f;
  reg [3:0] tl_cnt;
  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      tl_d1 <= 1'b0;
      tl_d2 <= 1'b0;
      tl_cnt <= 4'd0;
      tl_f <= 1'b0;
    end else begin
      tl_d1 <= tmds_lock;
      tl_d2 <= tl_d1;
      if (tl_d2) begin
        if (tl_cnt != 4'hF) tl_cnt <= tl_cnt + 4'd1;
        else tl_f <= 1'b1;
      end else begin
        if (tl_cnt != 4'd0) tl_cnt <= tl_cnt - 4'd1;
        else tl_f <= 1'b0;
      end
    end
  end

  assign tmds_lock_f = tl_f;
  assign hdmi_arst_n = ctrl_rst_n & tl_f;

  CLKDIV u_clkdiv (
      .RESETN(hdmi_arst_n),
      .HCLKIN(serial_clk),
      .CLKOUT(pix_clk),
      .CALIB(1'b1));
  defparam u_clkdiv.DIV_MODE = "5";
  defparam u_clkdiv.GSREN = "false";

  rst_sync #(.STAGES(2)) u_rst_pix (
      .clk(pix_clk),
      .arst_n(hdmi_arst_n),
      .rst_n(pix_rst_n));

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

  localparam N = 2;
  reg [N-1:0] hs_dn, vs_dn, de_dn;
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      hs_dn <= {N{1'b1}};
      vs_dn <= {N{1'b1}};
      de_dn <= {N{1'b0}};
    end else begin
      hs_dn <= {hs_dn[N-2:0], syn_hs};
      vs_dn <= {vs_dn[N-2:0], syn_vs};
      de_dn <= {de_dn[N-2:0], out_de};
    end
  end

  wire disp_de = de_dn[N-1];

  // ---------------- CDC of display status buses ----------------
  reg [5:0] stat_d1, stat;
  reg [8:0] prog_d1, prog;
  reg [7:0] fps_d1, fps_q;
  reg [3:0] mode_d1, mode_q;
  reg [1:0] pre_d1, pre_q;
  reg       fz_d1, fz_q;
  reg       sp_d1, sp_q;

  wire [5:0] stat_async = {init_calib, stream_ok, cfg_done, id_valid, id_ok, ~cfg_err};

  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      stat_d1 <= 6'd0; stat <= 6'd0;
      prog_d1 <= 9'd0; prog <= 9'd0;
      fps_d1  <= 8'd0; fps_q <= 8'd0;
      mode_d1 <= 4'd0; mode_q <= 4'd0;
      pre_d1  <= 2'd0; pre_q <= 2'd0;
      fz_d1   <= 1'b0; fz_q <= 1'b0;
      sp_d1   <= 1'b0; sp_q <= 1'b0;
    end else begin
      stat_d1 <= stat_async; stat <= stat_d1;
      prog_d1 <= cfg_progress; prog <= prog_d1;
      fps_d1  <= fps_disp; fps_q <= fps_d1;
      mode_d1 <= op_mode; mode_q <= mode_d1;
      pre_d1  <= pre_mode; pre_q <= pre_d1;
      fz_d1   <= freeze; fz_q <= fz_d1;
      sp_d1   <= split; sp_q <= sp_d1;
    end
  end

  reg [9:0] osd_x, osd_y;
  reg       de_d, vs_d;
  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      osd_x <= 10'd0; osd_y <= 10'd0;
      de_d <= 1'b0; vs_d <= 1'b0;
    end else begin
      de_d <= disp_de;
      vs_d <= syn_vs;
      if (syn_vs && !vs_d) begin
        osd_y <= 10'd0;
      end else if (de_d && !disp_de) begin
        osd_y <= osd_y + 10'd1;
      end
      // Clear osd_x during HBLANK so pixel 0 starts cleanly at 0 (no 2px left blue stripe)
      if (!disp_de) osd_x <= 10'd0;
      else          osd_x <= osd_x + 10'd1;
    end
  end

  // Compact 8-bit HUD coordinates relative to (648, 0) shrink OSD range comparators
  wire [9:0] ox10    = osd_x - 10'd648;
  wire [7:0] ox      = ox10[7:0];
  wire       ox_ok   = disp_de && (osd_x >= 10'd648);
  wire       oy_hud  = (osd_y[9:8] == 2'b00);
  wire [7:0] oy      = osd_y[7:0];

  wire s0 = (ox <  8'd20);
  wire s1 = (ox >= 8'd24)  && (ox < 8'd44);
  wire s2 = (ox >= 8'd48)  && (ox < 8'd68);
  wire s3 = (ox >= 8'd72)  && (ox < 8'd92);
  wire s4 = (ox >= 8'd96)  && (ox < 8'd116);
  wire s5 = (ox >= 8'd120) && (ox < 8'd140);
  wire [5:0] sel = {s5, s4, s3, s2, s1, s0};
  wire osd_val = sel[0] ? stat[0] : sel[1] ? stat[1] : sel[2] ? stat[2] :
                 sel[3] ? stat[3] : sel[4] ? stat[4] : stat[5];

  wire blk_hit = ox_ok && oy_hud && (oy >= 8'd8) && (oy <= 8'd31) && (|sel);
  wire [7:0] bar_len = {1'b0, prog[8:2]} + {2'b0, prog[8:3]};
  wire bar_hit = ox_ok && oy_hud && (oy >= 8'd40) && (oy <= 8'd47) && (ox < bar_len);

  // Three rows sharing one osd_digit glyph instance:
  //   g0 (56..83):   Stage-2/main mode (00..15)
  //   g1 (84..111):  FPS (BCD)
  //   g2 (116..143): Stage-1 pre_mode (P0..P3)
  wire g0 = oy_hud && (oy >= 8'd56)  && (oy <= 8'd83);
  wire g1 = oy_hud && (oy >= 8'd84)  && (oy <= 8'd111);
  wire g2 = oy_hud && (oy >= 8'd116) && (oy <= 8'd143);
  wire [7:0] mdy = g0 ? (oy - 8'd56) :
                   g1 ? (oy - 8'd84) :
                        (oy - 8'd116);

  wire [3:0] mode_hi = (mode_q >= 4'd10) ? 4'd1 : 4'd0;
  wire [3:0] mode_lo = mode_hi[0] ? (mode_q - 4'd10) : mode_q;
  wire       in_hi   = (ox < 8'd20);
  wire [7:0] ddx     = in_hi ? ox : (ox - 8'd20);
  wire [3:0] dval    = g0 ? (in_hi ? mode_hi    : mode_lo) :
                       g1 ? (in_hi ? fps_q[7:4] : fps_q[3:0]) :
                            (in_hi ? 4'd10      : {2'b00, pre_q});

  wire digit_px;
  osd_digit u_digit (
      .value(dval),
      .col(ddx[4:0]),
      .row(mdy[4:0]),
      .on(digit_px));

  wire digit_hit = ox_ok && (g0 | g1 | g2) && (ddx < 8'd20) && digit_px;
  wire flag_hit  = ox_ok && g0 && (ox >= 8'd46) && (ox < 8'd66);

  reg       blk_v, bar_v, dig_v, flg_v, osd_v, fz_v, sp_v;
  reg       dgrp1_v, dgrp2_v, gutter_v;
  reg       fb_de_d1, hs_d1, vs_d1, de_d1;
  reg [15:0] fb_data_d1;
  reg [1:0] flg_sel;

  wire sp_valid_mode = ((mode_q >= 4'd5) && (mode_q <= 4'd9)) ||
                       ((pre_q != 2'd0) && (mode_q == 4'd1 || mode_q == 4'd2 || mode_q == 4'd4));
  wire sp_shown = sp_v && sp_valid_mode;

  always @(posedge pix_clk or negedge pix_rst_n) begin
    if (!pix_rst_n) begin
      blk_v <= 1'b0; bar_v <= 1'b0; dig_v <= 1'b0; flg_v <= 1'b0;
      osd_v <= 1'b0; fz_v <= 1'b0; sp_v <= 1'b0;
      dgrp1_v <= 1'b0; dgrp2_v <= 1'b0; gutter_v <= 1'b0;
      fb_de_d1 <= 1'b0; fb_data_d1 <= 16'd0;
      hs_d1 <= 1'b1; vs_d1 <= 1'b1; de_d1 <= 1'b0;
      flg_sel <= 2'd0;
    end else begin
      blk_v      <= blk_hit;
      bar_v      <= bar_hit;
      dig_v      <= digit_hit;
      flg_v      <= flag_hit;
      osd_v      <= osd_val;
      fz_v       <= fz_q;
      sp_v       <= sp_q;
      dgrp1_v    <= g1;
      dgrp2_v    <= g2;
      gutter_v   <= (osd_x >= 10'd640);
      fb_de_d1   <= fb_de;
      fb_data_d1 <= fb_data;
      hs_d1      <= hs_dn[N-1];
      vs_d1      <= vs_dn[N-1];
      de_d1      <= disp_de;
      flg_sel    <= {fz_v, sp_shown};
    end
  end

  wire [23:0] fb_rgb = {fb_data_d1[15:11], 3'd0, fb_data_d1[10:5], 2'd0, fb_data_d1[4:0], 3'd0};
  // Gutter (x >= 640) stays clean blue; active region (x < 640) stays black when fb_de_d1 == 0
  wire [23:0] rgb_img  = gutter_v ? 24'h0000ff : (fb_de_d1 ? fb_rgb : 24'h000000);
  wire [23:0] dig_col  = dgrp2_v ? 24'hffe040 : (dgrp1_v ? 24'h00ffff : 24'heeeeee);
  wire [23:0] rgb_data = flg_v ? (flg_sel[1] ? (flg_sel[0] ? 24'hff0000 : 24'h00ffff)
                                             : (flg_sel[0] ? 24'hff00ff : 24'h181818)) :
                         dig_v ? dig_col :
                         bar_v ? 24'h00ffff :
                         blk_v ? (osd_v ? 24'h00ff00 : 24'hff0000) :
                                 rgb_img;

  DVI_TX_Top u_dvi (
      .I_rst_n(hdmi_arst_n),
      .I_serial_clk(serial_clk),
      .I_rgb_clk(pix_clk),
      .I_rgb_vs(vs_d1),
      .I_rgb_hs(hs_d1),
      .I_rgb_de(de_d1),
      .I_rgb_r(rgb_data[23:16]),
      .I_rgb_g(rgb_data[15:8]),
      .I_rgb_b(rgb_data[7:0]),
      .O_tmds_clk_p(O_tmds_clk_p),
      .O_tmds_clk_n(O_tmds_clk_n),
      .O_tmds_data_p(O_tmds_data_p),
      .O_tmds_data_n(O_tmds_data_n));

endmodule
