// KEY2 handling: one button, three gestures, all of them decided when the button is *released*,
// so no gesture can leave a half-applied state behind.
//
//   tap (<600ms)        step through the preprocessing operators
//   hold (>=600ms)      toggle the frame-buffer write freeze
//   long hold (>=2.4s)  toggle the split overlay: the left half of the picture is then drawn
//                       without the operator, so one frame carries the before and the after at the
//                       same instant.  It is implemented inside the window operators (5..9), whose
//                       left half is the window's own centre tap - the same pixel, one clock later
//                       and untouched.  The per-pixel modes (1..4) ignore the bit: a column counter
//                       there costs 12 flops on a device at 95% CLS, and a measured build with one
//                       took the HyperRAM controller its timing.  The histogram modes (10,11) draw
//                       their own panel across the whole picture and the sensor-side modes
//                       (13..15) have no operator to compare with, so the bit is ignored there too.
//                       The OSD flag is gated by the same range, so magenta means a boundary is
//                       actually on the panel rather than that the bit happens to be set.
//
//   0 original  1 grayscale  2 binary  3 invert  4 pseudo-colour
//   5 mean  6 gaussian  7 sobel edge  8 dilate  9 erode
//   10 luminance histogram  11 histogram equalisation
//   13 vertical flip  14 mirror  15 both  (these three are sensor-side, so the picture is raw)
//   12 is the retired synthetic-ramp self-test: nothing draws it, so the tap steps straight over it.
`timescale 1ns / 1ns

module key_ctrl #(
    parameter [25:0] DEBOUNCE = 26'd270_000,  // 10ms at 27MHz
    parameter [25:0] HOLD = 26'd16_200_000,  // 600ms at 27MHz
    parameter [25:0] VLONG = 26'd64_800_000,  // 2.4s at 27MHz
    parameter [3:0] MODE_MAX = 4'd9
) (
    input wire clk,
    input wire rst_n,
    input wire key,  // pulled low while held

    output reg [3:0] mode,
    output reg freeze,
    output reg split
);

  reg key_d1, key_d2;
  reg pressed;
  reg [25:0] db_cnt, hold_cnt;

  wire held = ~key_d2;  // the board's button is active low

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      key_d1 <= 1'b1;
      key_d2 <= 1'b1;
      pressed <= 1'b0;
      db_cnt <= 26'd0;
      hold_cnt <= 26'd0;
      mode <= 4'd0;
      freeze <= 1'b0;
      split <= 1'b0;
    end else begin
      key_d1 <= key;
      key_d2 <= key_d1;
      if (held != pressed) begin
        db_cnt <= (db_cnt == DEBOUNCE - 26'd1) ? 26'd0 : db_cnt + 26'd1;
        if (db_cnt == DEBOUNCE - 26'd1) begin
          pressed <= held;
          if (held) begin  // a press just starts: the decision is taken from this count alone
            hold_cnt <= 26'd0;
          end else if (hold_cnt < HOLD - 26'd1)
            mode <= (mode == MODE_MAX) ? 4'd0 : (mode == 4'd11) ? 4'd13 : mode + 4'd1;
          else if (hold_cnt < VLONG - 26'd1) freeze <= ~freeze;
          else split <= ~split;
        end
      end else begin
        db_cnt <= 26'd0;
        // Saturating, so a press held past the counter's range still reads as "the longest
        // gesture" instead of wrapping back into the tap window.
        if (pressed && (hold_cnt != 26'h3ffffff)) hold_cnt <= hold_cnt + 26'd1;
      end
    end
  end

endmodule
