// Stage 1 Pre-Filter (1 BSRAM): cascaded 3x3 pre-processing ahead of Stage 2 / Hist / PrePixel.
//   pre_mode: 0=Bypass, 1=Gauss 3x3, 2=Median 3x3 (13-CAS exact), 3=Grayscale Erode 3x3
`timescale 1ns / 1ns

module stage1_filter (
    input wire       clk,
    input wire       rst_n,

    input wire [1:0] pre_mode,
    input wire       split,
    input wire [7:0] i_y,
    input wire       i_de,
    input wire       i_href,
    input wire       i_vsync,

    output reg [7:0] o_y,
    output reg       o_de
);

  wire       lb_valid, lb_left, lb_split_half, lb_eol;
  wire       tap_en, flush_en;
  wire [7:0] w00, w01, w02, w10, w11, w12, w20, w21, w22;

  linebuf_3x3 #(
      .LINE_WORDS(10'd640),
      .ENABLE_HREF_WDOG(1)
  ) u_lb (
      .clk(clk),
      .rst_n(rst_n),
      .i_vsync(i_vsync),
      .i_href(i_href),
      .i_de(i_de),
      .i_y(i_y),
      .o_tap_en(tap_en),
      .o_flush_en(flush_en),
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

  wire _unused_eol = lb_eol;
  wire [7:0] _unused_w00 = w00;
  wire [7:0] _unused_w01 = w01;
  wire [7:0] _unused_w10 = w10;
  wire [7:0] _unused_w20 = w20;
  wire [7:0] _unused_w21 = w21;

  // Register window outputs first so Sort3 reads FFs instead of raw BSRAM DO
  reg        tap_d1, flush_d1, d1_val, d1_left, d1_split;
  reg [7:0]  d1_ctr;
  reg [9:0]  d1_corner, d1_edge;

  wire [9:0] g_corner = w00 + w02 + w20 + w22;
  wire [9:0] g_edge   = w01 + w10 + w12 + w21;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      tap_d1 <= 1'b0; flush_d1 <= 1'b0;
      d1_val <= 1'b0; d1_left <= 1'b0; d1_split <= 1'b0;
      d1_ctr <= 8'd0; d1_corner <= 10'd0; d1_edge <= 10'd0;
    end else begin
      tap_d1   <= tap_en;
      flush_d1 <= flush_en;
      d1_val   <= lb_valid;
      if (lb_valid) begin
        d1_left   <= lb_left;
        d1_split  <= split && lb_split_half;
        d1_ctr    <= w11;
        d1_corner <= g_corner;
        d1_edge   <= g_edge;
      end
    end
  end

  // Parallel 3-input Column Sort3: 1 carry-chain depth (fixes 21-level serialized path)
  wire c01 = (w02 <= w12);
  wire c02 = (w02 <= w22);
  wire c12 = (w12 <= w22);
  wire [7:0] col_min = c01 ? (c02 ? w02 : w22) : (c12 ? w12 : w22);
  wire [7:0] col_max = c01 ? (c12 ? w22 : w12) : (c02 ? w22 : w02);
  wire [7:0] col_mid = (c01 ^ c02) ? w02 : ((c01 ^ c12) ? w22 : w12);

  reg [7:0] s0_min, s0_mid, s0_max;
  reg [7:0] s1_min, s1_mid, s1_max;
  reg [7:0] s2_min, s2_mid, s2_max;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      s0_min <= 8'd0; s0_mid <= 8'd0; s0_max <= 8'd0;
      s1_min <= 8'd0; s1_mid <= 8'd0; s1_max <= 8'd0;
      s2_min <= 8'd0; s2_mid <= 8'd0; s2_max <= 8'd0;
    end else if (tap_d1) begin
      s0_min <= s1_min; s0_mid <= s1_mid; s0_max <= s1_max;
      s1_min <= s2_min; s1_mid <= s2_mid; s1_max <= s2_max;
      s2_min <= col_min; s2_mid <= col_mid; s2_max <= col_max;
    end else if (flush_d1) begin
      s0_min <= s1_min; s0_mid <= s1_mid; s0_max <= s1_max;
      s1_min <= s2_min; s1_mid <= s2_mid; s1_max <= s2_max;
    end
  end

  wire [7:0] c0_min = d1_left ? s1_min : s0_min;
  wire [7:0] c0_mid = d1_left ? s1_mid : s0_mid;
  wire [7:0] c0_max = d1_left ? s1_max : s0_max;

  // Stage A: column reductions + registered Gauss sums
  wire [7:0] max_min01 = (c0_min >= s1_min) ? c0_min : s1_min;
  wire [7:0] max_min   = (max_min01 >= s2_min) ? max_min01 : s2_min;

  wire [7:0] min_min01 = (c0_min <= s1_min) ? c0_min : s1_min;
  wire [7:0] erd_min   = (min_min01 <= s2_min) ? min_min01 : s2_min;

  wire [7:0] min_max01 = (c0_max <= s1_max) ? c0_max : s1_max;
  wire [7:0] min_max   = (min_max01 <= s2_max) ? min_max01 : s2_max;

  wire m01 = (c0_mid <= s1_mid);
  wire m02 = (c0_mid <= s2_mid);
  wire m12 = (s1_mid <= s2_mid);
  wire [7:0] mid_tri = (m01 ^ m02) ? c0_mid : ((m01 ^ m12) ? s2_mid : s1_mid);

  reg [7:0] bp_y1;
  reg       bp_de1;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      bp_y1 <= 8'd0; bp_de1 <= 1'b0;
    end else begin
      bp_de1 <= i_de;
      if (i_de) bp_y1 <= i_y;
    end
  end

  reg [7:0] a_max_min, a_mid_tri, a_min_max, a_erode, a_ctr;
  reg [9:0] a_corner, a_edge;
  reg       a_val, a_split;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      a_max_min <= 8'd0; a_mid_tri <= 8'd0; a_min_max <= 8'd0;
      a_erode <= 8'd0; a_ctr <= 8'd0;
      a_corner <= 10'd0; a_edge <= 10'd0;
      a_val <= 1'b0; a_split <= 1'b0;
    end else begin
      a_val <= d1_val;
      if (d1_val) begin
        a_max_min <= max_min;
        a_mid_tri <= mid_tri;
        a_min_max <= min_max;
        a_erode   <= erd_min;
        a_ctr     <= d1_ctr;
        a_corner  <= d1_corner;
        a_edge    <= d1_edge;
        a_split   <= d1_split;
      end
    end
  end

  wire f01 = (a_max_min <= a_mid_tri);
  wire f02 = (a_max_min <= a_min_max);
  wire f12 = (a_mid_tri <= a_min_max);
  wire [7:0] med9 = (f01 ^ f02) ? a_max_min : ((f01 ^ f12) ? a_min_max : a_mid_tri);

  wire [11:0] gsum  = {2'd0, a_corner} + {1'b0, a_edge, 1'b0} + {a_ctr, 2'b0};
  wire [7:0]  gauss = gsum[11:4];

  wire [7:0] filt_y = (pre_mode == 2'd1) ? gauss :
                      (pre_mode == 2'd2) ? med9  :
                                           a_erode;
  wire [7:0] stage1_y = a_split ? a_ctr : filt_y;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_y  <= 8'd0;
      o_de <= 1'b0;
    end else if (pre_mode == 2'd0) begin
      o_y  <= bp_y1;
      o_de <= bp_de1;
    end else begin
      o_de <= a_val;
      if (a_val) o_y <= stage1_y;
    end
  end

endmodule
