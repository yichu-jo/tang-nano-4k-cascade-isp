// M4b / v3 Stage-2 3x3 neighbourhood operators using single-BSRAM dual-line buffer (linebuf_3x3).
// Cuts line memory from 3 BSRAMs down to 1 BSRAM, reuses Sobel directional sums for Gaussian
// smoothing, reduces 1-bit binary morphology (modes 8/9) to 9-input OR/AND gates, packs 7-bit
// grayscale alongside binary mask for true grayscale split comparison, and pipelines Sobel
// across 4 shallow stages for generous PIXCLK slack.
//
//   5 mean   6 gaussian   7 sobel (row-band floor removal + slow line-peak range)
//   8 dilate 9 erode (on adaptive-thresholded binary luma)
`timescale 1ns / 1ns

module win3x3 (
    input wire       clk,
    input wire       rst_n,

    input wire [3:0] mode,     // 4'd5..4'd9
    input wire       split,    // 1: left half (col <= 319) shows centre grayscale tap instead
    input wire [7:0] i_thr,    // frame mean luma threshold for adaptive morphology (8, 9)
    input wire [7:0] i_y,      // Stage-1 luminance stream
    input wire       i_de,     // 1-clock strobe every >=2 clocks
    input wire       i_href,
    input wire       i_vsync,

    output reg [15:0] o_data,
    output reg        o_de
);

  wire is_morph = (mode >= 4'd8);
  // In modes 8/9, LSB carries the thresholded binary mask while bits [7:1] preserve grayscale for Split
  wire [7:0] y_pack = is_morph ? {i_y[7:1], (i_y >= i_thr)} : i_y;

  // ---------------- Line Buffer (1 BSRAM, symmetric borders) ----------------
  wire       lb_valid, lb_left, lb_split_half, lb_eol;
  wire [7:0] w00, w01, w02, w10, w11, w12, w20, w21, w22;

  linebuf_3x3 #(
      .LINE_WORDS(10'd640),
      .ENABLE_HREF_WDOG(0)
  ) u_lb (
      .clk(clk),
      .rst_n(rst_n),
      .i_vsync(i_vsync),
      .i_href(i_href),
      .i_de(i_de),
      .i_y(y_pack),
      .o_tap_en(),
      .o_flush_en(),
      .o_tap_t0(),
      .o_tap_t1(),
      .o_tap_t2(),
      .o_win_valid(lb_valid),
      .o_left_edge(lb_left),
      .o_split_half(lb_split_half),
      .o_eol(lb_eol),
      .o_w00(w00), .o_w01(w01), .o_w02(w02),
      .o_w10(w10), .o_w11(w11), .o_w12(w12),
      .o_w20(w20), .o_w21(w21), .o_w22(w22)
  );

  wire _unused_left = lb_left;

  // ---------------- Stage A: Partial sums + 1-bit morphology reductions ----------------
  wire [9:0]  r0   = {2'd0, w00} + {2'd0, w01} + {2'd0, w02};
  wire [9:0]  r1   = {2'd0, w10} + {2'd0, w11} + {2'd0, w12};
  wire [9:0]  r2   = {2'd0, w20} + {2'd0, w21} + {2'd0, w22};
  wire [10:0] gxp  = {2'd0, w02} + {1'b0, w12, 1'b0} + {2'd0, w22};
  wire [10:0] gxm  = {2'd0, w00} + {1'b0, w10, 1'b0} + {2'd0, w20};
  wire [10:0] gyp  = {2'd0, w20} + {1'b0, w21, 1'b0} + {2'd0, w22};
  wire [10:0] gym  = {2'd0, w00} + {1'b0, w01, 1'b0} + {2'd0, w02};
  // Shared center-column weighted sum: gxp + gxm + 2*cmid == Gauss * 16
  wire [10:0] cmid = {2'd0, w01} + {1'b0, w11, 1'b0} + {2'd0, w21};

  wire dil9 = |{w00[0], w01[0], w02[0], w10[0], w11[0], w12[0], w20[0], w21[0], w22[0]};
  wire erd9 = &{w00[0], w01[0], w02[0], w10[0], w11[0], w12[0], w20[0], w21[0], w22[0]};
  wire [7:0] ctr_tap = is_morph ? {w11[7:1], 1'b0} : w11;

  reg [9:0]  a_r0, a_r1, a_r2;
  reg [10:0] a_gxp, a_gxm, a_gyp, a_gym, a_cmid;
  reg        a_dil, a_erd, a_sl, a_eol, a_val;
  reg [7:0]  a_ctr;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      a_r0 <= 10'd0; a_r1 <= 10'd0; a_r2 <= 10'd0;
      a_gxp <= 11'd0; a_gxm <= 11'd0; a_gyp <= 11'd0; a_gym <= 11'd0; a_cmid <= 11'd0;
      a_dil <= 1'b0; a_erd <= 1'b0; a_sl <= 1'b0; a_eol <= 1'b0; a_val <= 1'b0;
      a_ctr <= 8'd0;
    end else begin
      a_val <= lb_valid;
      if (lb_valid) begin
        a_r0   <= r0;
        a_r1   <= r1;
        a_r2   <= r2;
        a_gxp  <= gxp;
        a_gxm  <= gxm;
        a_gyp  <= gyp;
        a_gym  <= gym;
        a_cmid <= cmid;
        a_dil  <= dil9;
        a_erd  <= erd9;
        a_ctr  <= ctr_tap;
        a_sl   <= split && lb_split_half;
        a_eol  <= lb_eol;
      end
    end
  end

  // ---------------- Stage B: Sum 3x3 total, Gauss /16, Sobel |gx| & |gy| ----------------
  wire [11:0] s9_sum = {2'd0, a_r0} + {2'd0, a_r1} + {2'd0, a_r2};
  wire [11:0] gsum   = {1'b0, a_gxp} + {1'b0, a_gxm} + {a_cmid, 1'b0};
  wire [7:0]  gauss  = gsum[11:4];
  wire signed [11:0] gxd_s = $signed({1'b0, a_gxp}) - $signed({1'b0, a_gxm});
  wire signed [11:0] gyd_s = $signed({1'b0, a_gyp}) - $signed({1'b0, a_gym});
  wire [10:0] gx_a   = gxd_s[11] ? (~gxd_s[10:0] + 11'd1) : gxd_s[10:0];
  wire [10:0] gy_a   = gyd_s[11] ? (~gyd_s[10:0] + 11'd1) : gyd_s[10:0];

  reg [11:0] b_s9;
  reg [7:0]  b_gauss, b_ctr;
  reg [10:0] b_gxa, b_gya;
  reg        b_dil, b_erd, b_sl, b_eol, b_val;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      b_s9 <= 12'd0; b_gauss <= 8'd0; b_ctr <= 8'd0;
      b_gxa <= 11'd0; b_gya <= 11'd0;
      b_dil <= 1'b0; b_erd <= 1'b0; b_sl <= 1'b0; b_eol <= 1'b0; b_val <= 1'b0;
    end else begin
      b_val <= a_val;
      if (a_val) begin
        b_s9    <= s9_sum;
        b_gauss <= gauss;
        b_ctr   <= a_ctr;
        b_gxa   <= gx_a;
        b_gya   <= gy_a;
        b_dil   <= a_dil;
        b_erd   <= a_erd;
        b_sl    <= a_sl;
        b_eol   <= a_eol;
      end
    end
  end

  // ---------------- Stage C: Box partial CSD terms + Row-banding floor IIR + Sobel mag ----------------
  // Split (3641 / 32768) = (7 + 57/512) / 64 across Stage C (x7 & x57 parallel) and Stage D (final sum)
  wire [14:0] x7_b  = {b_s9, 3'd0} - {3'd0, b_s9};
  wire [17:0] x65_b = {b_s9, 6'd0} + {6'd0, b_s9};
  wire [17:0] x57_b = x65_b - {3'd0, b_s9, 3'd0};

  reg signed [19:0] gy_avg;
  wire signed [19:0] gyf = {1'b0, b_gya, 8'd0};
  wire signed [19:0] gyd = gyf - gy_avg;
  wire signed [8:0]  gys9 = $signed({gyd[19], gyd[19:12]}) + $signed({8'd0, gyd[11]});
  wire signed [19:0] gys  = {{11{gys9[8]}}, gys9};

  wire [10:0] gy_floor = gy_avg[18:8];
  wire [11:0] gy_thr   = {gy_floor, 1'b0};
  wire [10:0] gy_use   = ({1'b0, b_gya} > gy_thr) ? (b_gya - gy_thr[10:0]) : 11'd0;
  wire [11:0] mag      = {1'b0, b_gxa} + {1'b0, gy_use};

  reg [14:0] c_x7;
  reg [8:0]  c_x57hi;
  reg [7:0]  c_gauss, c_ctr;
  reg [11:0] c_mag;
  reg        c_dil, c_erd, c_sl, c_eol, c_val;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      gy_avg  <= 20'sd0;
      c_x7    <= 15'd0; c_x57hi <= 9'd0;
      c_gauss <= 8'd0;  c_ctr   <= 8'd0;
      c_mag   <= 12'd0;
      c_dil   <= 1'b0; c_erd <= 1'b0; c_sl <= 1'b0; c_eol <= 1'b0; c_val <= 1'b0;
    end else begin
      c_val <= b_val;
      if (b_val) begin
        gy_avg  <= gy_avg + gys;
        c_x7    <= x7_b;
        c_x57hi <= x57_b[17:9];
        c_gauss <= b_gauss;
        c_ctr   <= b_ctr;
        c_mag   <= mag;
        c_dil   <= b_dil;
        c_erd   <= b_erd;
        c_sl    <= b_sl;
        c_eol   <= b_eol;
      end
    end
  end

  // Pipelined line-peak & H-blank Sobel threshold/gain pre-computation (off active pixel critical path)
  reg [11:0] mag_ref, line_pk, c_pk, sob_cut;
  reg [1:0]  sob_sh;
  reg        d_eol, e_eol;

  wire signed [12:0] ref_d   = $signed({1'b0, c_pk}) - $signed({1'b0, mag_ref});
  wire [11:0]        ref_abs = ref_d[12] ? (~ref_d[11:0] + 12'd1) : ref_d[11:0];
  wire [7:0]         ref_stp = ref_abs[11:4];

  wire [9:0]  q_ref   = mag_ref[11:2];
  wire [11:0] cut_raw = (q_ref < 10'd48) ? 12'd48 : {2'b00, q_ref};

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      mag_ref <= 12'd2040;
      line_pk <= 12'd0;
      c_pk    <= 12'd0;
      d_eol   <= 1'b0;
      e_eol   <= 1'b0;
      sob_cut <= 12'd510;
      sob_sh  <= 2'd3;
    end else begin
      d_eol <= c_val && c_eol;
      e_eol <= d_eol;
      if (c_val) begin
        if (c_eol) begin
          c_pk    <= (c_mag > line_pk) ? c_mag : line_pk;
          line_pk <= 12'd0;
        end else if (c_mag > line_pk) begin
          line_pk <= c_mag;
        end
      end
      if (d_eol) begin
        mag_ref <= ref_d[12] ? (mag_ref - {4'd0, ref_stp}) : (mag_ref + {4'd0, ref_stp});
      end
      if (e_eol) begin
        sob_cut <= (mag_ref < 12'd64) ? 12'hfff : cut_raw;
        sob_sh  <= (mag_ref <= 12'd45)  ? 2'd0 :
                   (mag_ref <= 12'd181) ? 2'd1 :
                   (mag_ref <= 12'd724) ? 2'd2 : 2'd3;
      end
    end
  end

  // ---------------- Stage D: Final Box /9 sum + Sobel scale + neutral RGB565 output ----------------
  wire [14:0] box_hi = c_x7 + {6'd0, c_x57hi};
  wire [7:0]  box    = box_hi[14] ? 8'hff : box_hi[13:6];

  wire [11:0] mu  = (c_mag > sob_cut) ? (c_mag - sob_cut) : 12'd0;
  wire [15:0] sc  = (sob_sh == 2'd0) ? {mu[10:0], 5'b00000} :
                    (sob_sh == 2'd1) ? {1'b0, mu, 3'b000}   :
                    (sob_sh == 2'd2) ? {3'b000, mu, 1'b0}   : {5'b00000, mu[11:1]};
  wire [7:0]  sobel = (|sc[15:8]) ? 8'hff : sc[7:0];

  wire [7:0]  res8 = (mode == 4'd5) ? box     :
                     (mode == 4'd6) ? c_gauss :
                     (mode == 4'd7) ? sobel   :
                     (mode == 4'd8) ? {8{c_dil}} :
                                      {8{c_erd}};

  wire [7:0]  shown = c_sl ? c_ctr : res8;
  // Neutral 5-bit grayscale packing eliminates dark-luma green tint
  wire [15:0] wout  = {shown[7:3], shown[7:3], 1'b0, shown[7:3]};

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_data <= 16'd0;
      o_de   <= 1'b0;
    end else begin
      o_de <= c_val;
      if (c_val) o_data <= wout;
    end
  end

endmodule
