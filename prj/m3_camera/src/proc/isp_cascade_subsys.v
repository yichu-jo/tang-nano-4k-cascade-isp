// Write-side ISP Cascade Subsystem (vfb_vin_clk domain, 4 BSRAMs total):
//   vfb_data -> rgb2gray -> stage1_filter (1 BSRAM: Bypass/Gauss/Median/Erode)
//                        -> pre_pixel     (00/03 raw RGB565, 01/02/04 denoised Stage-1 luma)
//                        -> win3x3        (1 BSRAM: 05..09 Stage-2 spatial/morph ops)
//                        -> hist_eq       (2 BSRAMs: 100% full-pixel stat + dual-port bar/eq LUT)
// Latches mode/pre_mode/split cleanly on VSYNC frame_start to prevent mid-frame tearing.
`timescale 1ns / 1ns

module isp_cascade_subsys (
    input wire        clk,
    input wire        rst_n,

    input wire [3:0]  op_mode_async,
    input wire [1:0]  pre_mode_async,
    input wire        split_async,

    input wire [15:0] vfb_data,
    input wire        vfb_de,
    input wire        line_href,
    input wire        frame_vsync,

    output wire [15:0] fb_wdata,
    output wire        fb_wde,
    output wire [7:0]  pk_bin,
    output wire        pk_tog,
    output wire [7:0]  thr_now
);

  // Two-FF CDC + VSYNC frame-boundary latch (eliminates half-frame tear on key taps)
  reg [3:0] op_d1, op_d2, mode_cam;
  reg [1:0] pre_d1, pre_d2, pre_cam;
  reg       sp_d1, sp_d2, split_cam;
  reg       vs_d1, vs_d2;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      op_d1     <= 4'd0; op_d2 <= 4'd0; mode_cam <= 4'd0;
      pre_d1    <= 2'd0; pre_d2 <= 2'd0; pre_cam <= 2'd0;
      sp_d1     <= 1'b0; sp_d2 <= 1'b0; split_cam <= 1'b0;
      vs_d1     <= 1'b0; vs_d2 <= 1'b0;
    end else begin
      op_d1  <= op_mode_async;  op_d2  <= op_d1;
      pre_d1 <= pre_mode_async; pre_d2 <= pre_d1;
      sp_d1  <= split_async;    sp_d2  <= sp_d1;
      vs_d1  <= frame_vsync;    vs_d2  <= vs_d1;

      if (vs_d1 && !vs_d2) begin
        mode_cam  <= op_d2;
        pre_cam   <= pre_d2;
        split_cam <= sp_d2;
      end
    end
  end

  wire [7:0] vfb_y;
  rgb2gray u_y (
      .i_data(vfb_data),
      .o_y(vfb_y));

  // Stage 1 split applies to pixel modes 01/02/04 when pre_cam != 0; Stage 2 owns split in 05..09
  wire split_s1 = split_cam && (mode_cam == 4'd1 || mode_cam == 4'd2 || mode_cam == 4'd4);
  wire [7:0] s1_y;
  wire       s1_de;

  stage1_filter u_s1 (
      .clk(clk),
      .rst_n(rst_n),
      .pre_mode(pre_cam),
      .split(split_s1),
      .i_y(vfb_y),
      .i_de(vfb_de),
      .i_href(line_href),
      .i_vsync(frame_vsync),
      .o_y(s1_y),
      .o_de(s1_de));

  // Mode 00/03/13..15 read raw RGB565 `vfb_data`; modes 01/02/04 read cascaded `s1_y`
  wire pp_use_s1 = (mode_cam == 4'd1) || (mode_cam == 4'd2) || (mode_cam == 4'd4);
  wire [15:0] pp_data, win_data, eq_data;
  wire        pp_de, win_de, eq_de;

  pre_pixel u_pp (
      .clk(clk),
      .rst_n(rst_n),
      .mode(mode_cam),
      .i_thr(thr_now),
      .i_data(vfb_data),
      .i_y(s1_y),
      .i_de(pp_use_s1 ? s1_de : vfb_de),
      .o_data(pp_data),
      .o_de(pp_de));

  win3x3 u_win (
      .clk(clk),
      .rst_n(rst_n),
      .mode(mode_cam),
      .split(split_cam),
      .i_thr(thr_now),
      .i_y(s1_y),
      .i_de(s1_de),
      .i_href(line_href),
      .i_vsync(frame_vsync),
      .o_data(win_data),
      .o_de(win_de));

  hist_eq u_eq (
      .clk(clk),
      .rst_n(rst_n),
      .mode(mode_cam),
      .i_y(s1_y),
      .i_de(s1_de),
      .i_vsync(frame_vsync),
      .o_data(eq_data),
      .o_de(eq_de),
      .o_pk_bin(pk_bin),
      .o_pk_tog(pk_tog),
      .o_thr(thr_now));

  wire fb_is_eq  = (mode_cam == 4'd10) || (mode_cam == 4'd11);
  wire fb_is_win = (mode_cam >= 4'd5) && (mode_cam <= 4'd9);

  assign fb_wdata = fb_is_eq ? eq_data : (fb_is_win ? win_data : pp_data);
  assign fb_wde   = fb_is_eq ? eq_de   : (fb_is_win ? win_de   : pp_de);

endmodule
