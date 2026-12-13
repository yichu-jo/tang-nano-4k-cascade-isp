// A 5x7 bitmap digit drawn at 4x scale, so a phone photo of the panel can still resolve which
// operator is on screen.  At 2x the glyph is 10x14 panel pixels, which is under one pixel of a
// 960x540 video of an 800x480 screen and cannot be read back at all.
// Pixel position is given relative to the glyph's top-left corner.
`timescale 1ns / 1ns

module osd_digit (
    input wire [3:0] value,  // 0..9
    input wire [4:0] col,  // 0..19  (20px wide)
    input wire [4:0] row,  // 0..27  (28px tall)
    output wire on
);

  function [34:0] font(input [3:0] v);
    begin
      case (v)
        4'd0: font = {5'h0E, 5'h11, 5'h11, 5'h11, 5'h11, 5'h11, 5'h0E};
        4'd1: font = {5'h04, 5'h0C, 5'h04, 5'h04, 5'h04, 5'h04, 5'h0E};
        4'd2: font = {5'h0E, 5'h11, 5'h01, 5'h02, 5'h04, 5'h08, 5'h1F};
        4'd3: font = {5'h1F, 5'h02, 5'h04, 5'h02, 5'h01, 5'h11, 5'h0E};
        4'd4: font = {5'h02, 5'h06, 5'h0A, 5'h12, 5'h1F, 5'h02, 5'h02};
        4'd5: font = {5'h1F, 5'h10, 5'h1E, 5'h01, 5'h01, 5'h11, 5'h0E};
        4'd6: font = {5'h0E, 5'h11, 5'h10, 5'h1E, 5'h11, 5'h11, 5'h0E};
        4'd7: font = {5'h1F, 5'h01, 5'h02, 5'h04, 5'h08, 5'h08, 5'h08};
        4'd8: font = {5'h0E, 5'h11, 5'h11, 5'h0E, 5'h11, 5'h11, 5'h0E};
        4'd9: font = {5'h0E, 5'h11, 5'h11, 5'h0F, 5'h01, 5'h01, 5'h0E};
        4'd10: font = {5'h1E, 5'h11, 5'h11, 5'h1E, 5'h10, 5'h10, 5'h10};  // 'P' for Stage-1 pre_mode
        default: font = 35'd0;
      endcase
    end
  endfunction

  wire [2:0] fx = col[4:2];  // 4x horizontal scale -> 0..4
  wire [2:0] fy = row[4:2];  // 4x vertical scale -> 0..6

  wire [34:0] pat = font(value);
  // Rows are concatenated top-first, so the wanted row sits at (6 - fy) * 5 from bit 0.
  wire [5:0] rev = 6'd6 - {3'd0, fy};
  wire [5:0] base = {rev[3:0], 2'd0} + rev;  // *5 without occupying a multiplier
  wire [4:0] glyph_row = pat[base +: 5];

  assign on = glyph_row[4 - fx];

endmodule
