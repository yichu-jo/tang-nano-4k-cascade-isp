// M4a: per-pixel image operators, inserted between the DVP capture and the frame-buffer
// write input.  No line buffer and no BSRAM, so it costs almost nothing and works on both
// the camera path and the test-pattern path.  The window operators live in win3x3.v.
//
//   0 original  1 grayscale  2 binary  3 invert  4 pseudo-colour
//
// The binary mode's threshold is measured, not assumed: i_thr is the frame's mean luma as hist_eq's
// walk computes it, so a bright scene and a dark one both split at their own middle instead of at a
// constant that is right for neither.  Before the first walk finishes that input holds 8'h80, which
// is the fixed threshold this replaced.
//
// No split overlay here, although one would be trivial to write: the column counter it needs is
// 12 flops and the device is at 95% CLS, and a measured build with it cost the HyperRAM
// controller its timing (7 violated endpoints, 76.9 MHz against a 79.5 MHz requirement).  These
// four operators are also the ones a viewer can compare by tapping through them live.
`timescale 1ns / 1ns

module pre_pixel (
    input wire clk,  // the frame-buffer input clock (camera PIXCLK, or I_clk for the test pattern)
    input wire rst_n,

    input wire [3:0] mode,  // synchronized to clk at top level
    input wire [7:0] i_thr,  // B1: this frame's mean luma, stable outside the vertical blank
    input wire [15:0] i_data,  // RGB565 word
    input wire [7:0] i_y,  // shared BT.601 luminance from rgb2gray
    input wire i_de,  // one-cycle strobe per word

    output reg [15:0] o_data,
    output reg o_de
);

  wire [7:0] y = i_y;

  wire bin = (y >= i_thr);
  wire [4:0] bin5 = {5{bin}};
  wire [5:0] bin6 = {6{bin}};

  // Dark to hot: blue, cyan, green, yellow, red, magenta.
  reg [15:0] pseudo;
  always @(*) begin
    case (y[7:5])
      3'd0: pseudo = {5'd0, 6'd0, 5'd31};
      3'd1: pseudo = {5'd0, 6'd20, 5'd31};
      3'd2: pseudo = {5'd0, 6'd42, 5'd20};
      3'd3: pseudo = {5'd0, 6'd63, 5'd0};
      3'd4: pseudo = {5'd12, 6'd63, 5'd0};
      3'd5: pseudo = {5'd31, 6'd42, 5'd0};
      3'd6: pseudo = {5'd31, 6'd0, 5'd0};
      default: pseudo = {5'd31, 6'd0, 5'd16};
    endcase
  end

  reg [15:0] sel;
  always @(*) begin
    case (mode)
      // Neutral 5-bit grayscale (R5=G6[5:1]=B5) eliminates low-luma green snow (G6=1 while R=B=0)
      4'd1: sel = {y[7:3], y[7:3], 1'b0, y[7:3]};
      4'd2: sel = {bin5, bin6, bin5};
      4'd3: sel = ~i_data;
      4'd4: sel = pseudo;
      default: sel = i_data;
    endcase
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_data <= 16'd0;
      o_de <= 1'b0;
    end else begin
      o_data <= sel;
      o_de <= i_de;
    end
  end

endmodule
