// Shared BT.601 RGB565-to-8-bit luminance converter.
// Replicates the leading bits of each channel before integer-weighted summation
// so all write-side preprocessing blocks (pre_pixel, win3x3, hist_eq) share one DSP path.
`timescale 1ns / 1ns

module rgb2gray (
    input  wire [15:0] i_data,
    output wire [7:0]  o_y
);

  wire [4:0] r5 = i_data[15:11];
  wire [5:0] g6 = i_data[10:5];
  wire [4:0] b5 = i_data[4:0];

  wire [7:0] r8 = {r5, r5[4:2]};
  wire [7:0] g8 = {g6, g6[5:4]};
  wire [7:0] b8 = {b5, b5[4:2]};

  wire [15:0] ysum = r8 * 8'd77 + g8 * 8'd150 + b8 * 8'd29;
  assign o_y = ysum[15:8];

endmodule
