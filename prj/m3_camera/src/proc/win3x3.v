// M4b: 3x3 neighbourhood operators.  Three 1024x8 line buffers are rotated mod 3 so the
// write buffer is never the one being read, which removes read/write aliasing entirely.
// The window is centred one word behind the word that is arriving, so the taps only ever
// come from history.  Line ends come from the HREF fall edge and frame ends from the VSYNC
// rise edge; counting blank clocks cannot work here because the horizontal blank is longer
// than the shortest gap a frame boundary would show.
//
//   5 mean  6 gaussian  7 sobel, y-floor removed, top quarter of the frame's range shown  8 dilate  9 erode, on binarised luma
// With `split` the left half of every line shows the window's centre pixel instead of the
// operator, so one frame carries the before and the after side by side.
`timescale 1ns / 1ns

module win3x3 #(
    parameter [7:0] THRESH = 8'h80  // binarisation level, same one mode 2 uses
) (
    input wire clk,  // the frame-buffer input clock (camera PIXCLK)
    input wire rst_n,

    input wire [3:0] mode,  // 4'd5..4'd9
    input wire split,  // 1: left half of the line shows the untouched centre pixel instead
    input wire [15:0] i_data,  // RGB565 word, one per two clocks
    input wire i_de,  // one-clock strobe per word
    input wire i_href,  // camera byte valid, high for the whole line
    input wire i_vsync,  // camera frame sync, rising edge starts a frame

    output reg [15:0] o_data,
    output reg o_de
);

  localparam [9:0] LINE_WORDS = 10'd640;

  // ---------------- luminance, identical arithmetic to pre_pixel ----------------
  wire [4:0] r5 = i_data[15:11];
  wire [5:0] g6 = i_data[10:5];
  wire [4:0] b5 = i_data[4:0];
  wire [7:0] r8 = {r5, r5[4:2]};
  wire [7:0] g8 = {g6, g6[5:4]};
  wire [7:0] b8 = {b5, b5[4:2]};
  wire [15:0] ysum = r8 * 8'd77 + g8 * 8'd150 + b8 * 8'd29;
  wire [7:0] y_now = ysum[15:8];

  // Grey dilation/erosion on this sensor just makes the noise bigger, so 8 and 9 run on the
  // binarised luma, which is what morphology is drawn with in the textbooks.  The buffers
  // refill every line, so the mode change settles within two lines.
  wire [7:0] y_use = (mode >= 4'd8) ? ((y_now >= THRESH) ? 8'hff : 8'h00) : y_now;

  // ---------------- line and frame boundaries ----------------
  // The horizontal blank (about 2500 pixel clocks) is longer than the threshold any
  // blank-duration counter would need for a frame, so only the real sync edges can tell a
  // line end apart from a frame end.  Both pins come from the sensor and are sampled twice.
  reg href_d1, href_d2, vs_d1, vs_d2;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      href_d1 <= 1'b0;
      href_d2 <= 1'b0;
      vs_d1 <= 1'b0;
      vs_d2 <= 1'b0;
    end else begin
      href_d1 <= i_href;
      href_d2 <= href_d1;
      vs_d1 <= i_vsync;
      vs_d2 <= vs_d1;
    end
  end

  wire line_done = href_d2 && !href_d1;  // fall edge: the last word is already in the buffer
  wire frame_done = vs_d1 && !vs_d2;  // rise edge: a new frame starts

  reg [9:0] xc;  // index of the word being processed
  reg [1:0] phase;  // buffer the current line is written into
  reg [2:0] ln;  // lines finished since the frame start, saturated at 4

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      xc <= 10'd0;
      phase <= 2'd0;
      ln <= 3'd0;
    end else begin
      if (frame_done) begin
        xc <= 10'd0;
        phase <= 2'd0;
        ln <= 3'd0;
      end else if (line_done) begin
        xc <= 10'd0;
        phase <= (phase == 2'd2) ? 2'd0 : phase + 2'd1;
        if (ln < 3'd4) ln <= ln + 3'd1;
      end else if (i_de && xc != 10'h3ff) xc <= xc + 10'd1;
    end
  end

  // ---------------- the three line buffers ----------------
  reg [7:0] buf0 [0:1023];
  reg [7:0] buf1 [0:1023];
  reg [7:0] buf2 [0:1023];

  wire [9:0] waddr = xc;
  // q latches every clock but the tap chain only samples it on a de clock, so the address
  // that lands under the centre column is xc+1, not xc+2.
  wire [9:0] raddr = xc + 10'd1;
  wire [1:0] ph_top = (phase == 2'd0) ? 2'd2 : phase - 2'd1;  // holds line n-1
  wire [1:0] ph_bot = (phase == 2'd2) ? 2'd0 : phase + 2'd1;  // holds line n-2

  reg [7:0] q0, q1, q2;
  always @(posedge clk) begin
    q0 <= buf0[raddr];
    q1 <= buf1[raddr];
    q2 <= buf2[raddr];
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      // nothing to clear, the arrays are written before they are ever read
    end else if (i_de && xc < LINE_WORDS) begin
      case (phase)
        2'd0: buf0[waddr] <= y_use;
        2'd1: buf1[waddr] <= y_use;
        default: buf2[waddr] <= y_use;
      endcase
    end
  end

  wire [7:0] tap_top = (ph_top == 2'd0) ? q0 : (ph_top == 2'd1) ? q1 : q2;
  wire [7:0] tap_bot = (ph_bot == 2'd0) ? q0 : (ph_bot == 2'd1) ? q1 : q2;

  // ---------------- tap chains: all three rows read as columns k-2, k-1, k ----------------
  reg [7:0] ta, tb, tc, ba, bb, bc, c0, c1;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ta <= 8'd0;
      tb <= 8'd0;
      tc <= 8'd0;
      ba <= 8'd0;
      bb <= 8'd0;
      bc <= 8'd0;
      c0 <= 8'd0;
      c1 <= 8'd0;
    end else if (i_de) begin
      c1 <= c0;
      c0 <= y_use;
      tc <= tb;
      tb <= ta;
      ta <= tap_top;
      bc <= bb;
      bb <= ba;
      ba <= tap_bot;
    end
  end

  wire [7:0] w00 = bc, w01 = bb, w02 = ba;  // line n-2
  wire [7:0] w10 = tc, w11 = tb, w12 = ta;  // line n-1, the centre row
  wire [7:0] w20 = c1, w21 = c0, w22 = y_use;  // line n

  // ---------------- operators, split across three register stages ----------------
  // The whole camera domain's timing failure is one cone: 23 of the 25 worst setup paths start at
  // bc[2] and end at o_data or at the peak tracker's clock enable, 31 logic levels and 46.8 ns long.
  // That is not a fast-clock problem to be optimized away - the pixel stream is proven to arrive at
  // no less than 37.2M PCLK/s (see m3_live.sdc), so the domain has to close in 24ns and a single
  // clock cannot hold both the window sums and the gradient scaling.
  // The cut is placed where the arithmetic is narrowest and shared by every operator: the sums that
  // touch each tap at most twice.  Stage A registers those, stage B registers the operator
  // magnitudes, and the display scaling and the mode mux that remain combinational are the two
  // shallow tails of the old path.  Every stage advances on the same i_de strobe the tap chain
  // already uses, so a word is still one word every two clocks and none of these registers costs
  // the pixel geometry anything but latency - which is paid for by delaying o_de to match.
  // Widths are exactly what the single-stage version used.  Narrowing them was tried and the
  // sobel's self-scaled range needs the full 12-bit magnitude to keep its floor honest.

  // Stage A.  Row sums folded all the way to s9 so the divide-by-9 gets a stage to itself; the
  // gaussian's corners, edges and centre separated so its /16 is two adds in stage B; the sobel's
  // four 3-tap column sums; and morphology's three row maxima and minima, which are two compare
  // levels deep and therefore have to be in the first stage or the last three rows cost a clock.
  wire [9:0] r0 = w00 + w01 + w02;
  wire [9:0] r1 = w10 + w11 + w12;
  wire [9:0] r2 = w20 + w21 + w22;
  wire [9:0] g_corner = w00 + w02 + w20 + w22;
  wire [9:0] g_edge = w01 + w10 + w12 + w21;
  wire [10:0] gxp = {2'd0, w02} + {w12, 1'b0} + {2'd0, w22};
  wire [10:0] gxm = {2'd0, w00} + {w10, 1'b0} + {2'd0, w20};
  wire [10:0] gyp = {2'd0, w20} + {w21, 1'b0} + {2'd0, w22};
  wire [10:0] gym = {2'd0, w00} + {w01, 1'b0} + {2'd0, w02};

  wire [7:0] d01 = (w00 > w01) ? w00 : w01;
  wire [7:0] rm0 = (w02 > d01) ? w02 : d01;
  wire [7:0] d12 = (w10 > w11) ? w10 : w11;
  wire [7:0] rm1 = (w12 > d12) ? w12 : d12;
  wire [7:0] d21 = (w20 > w21) ? w20 : w21;
  wire [7:0] rm2 = (w22 > d21) ? w22 : d21;

  wire [7:0] e01 = (w00 < w01) ? w00 : w01;
  wire [7:0] mn0 = (w02 < e01) ? w02 : e01;
  wire [7:0] e12 = (w10 < w11) ? w10 : w11;
  wire [7:0] mn1 = (w12 < e12) ? w12 : e12;
  wire [7:0] e21 = (w20 < w21) ? w20 : w21;
  wire [7:0] mn2 = (w22 < e21) ? w22 : e21;

  // The taps reach from xc-2 to xc, and the two buffered rows have to be complete, so the
  // first two columns and the first two rows have no window; black is cheaper than padding
  // and reads as a frame edge.
  wire win_valid = (ln >= 3'd2) && (xc >= 10'd2);

  reg [11:0] a_s9;
  reg [9:0] a_corner, a_edge;
  reg [7:0] a_ctr;
  reg [10:0] a_gxp, a_gxm, a_gyp, a_gym;
  reg [7:0] a_rm0, a_rm1, a_rm2, a_mn0, a_mn1, a_mn2;
  reg a_val;  // win_valid, carried along the same strobe
  // The window computed at the edge where xc=k is centred on column k-1, so "left half" is
  // xc<=320 sampled with it, not xc<320.  Carried down the pipe one word at a time beside the
  // data it belongs to, which is why the split boundary cannot drift when the pipeline depth
  // changes - the two always move together.
  reg sl0, sl1;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      a_s9 <= 12'd0;
      a_corner <= 10'd0;
      a_edge <= 10'd0;
      a_ctr <= 8'd0;
      a_gxp <= 11'd0;
      a_gxm <= 11'd0;
      a_gyp <= 11'd0;
      a_gym <= 11'd0;
      a_rm0 <= 8'd0;
      a_rm1 <= 8'd0;
      a_rm2 <= 8'd0;
      a_mn0 <= 8'd0;
      a_mn1 <= 8'd0;
      a_mn2 <= 8'd0;
      a_val <= 1'b0;
      sl0 <= 1'b0;
    end else if (i_de) begin
      a_s9 <= r0 + r1 + r2;
      a_corner <= g_corner;
      a_edge <= g_edge;
      a_ctr <= w11;
      a_gxp <= gxp;
      a_gxm <= gxm;
      a_gyp <= gyp;
      a_gym <= gym;
      a_rm0 <= rm0;
      a_rm1 <= rm1;
      a_rm2 <= rm2;
      a_mn0 <= mn0;
      a_mn1 <= mn1;
      a_mn2 <= mn2;
      a_val <= win_valid;
      sl0 <= split && (xc <= 10'd320);
    end
  end

  // Stage B.  One divide, one four-term sum, two absolute differences and one three-input max or
  // min - each of those was a middle segment of the 31-level path and each now owns a clock.
  // *7282/65536 is exactly 1/9 for every s9 up to 2295, so no rounding stage is needed
  wire [27:0] box_p = a_s9 * 16'd7282;
  wire [7:0] box = box_p[23:16];

  wire [11:0] gsum = {2'd0, a_corner} + {1'b0, a_edge, 1'b0} + {a_ctr, 2'b0};
  wire [7:0] gauss = gsum[11:4];  // /16

  wire [10:0] gx_a = (a_gxp > a_gxm) ? (a_gxp - a_gxm) : (a_gxm - a_gxp);
  wire [10:0] gy_a = (a_gyp > a_gym) ? (a_gyp - a_gym) : (a_gym - a_gyp);

  wire [7:0] dm0 = (a_rm1 > a_rm0) ? a_rm1 : a_rm0;
  wire [7:0] max9 = (a_rm2 > dm0) ? a_rm2 : dm0;
  wire [7:0] em0 = (a_mn1 < a_mn0) ? a_mn1 : a_mn0;
  wire [7:0] min9 = (a_mn2 < em0) ? a_mn2 : em0;

  // Row banding on this sensor is a per-row DC offset.  It cancels exactly in gx, because both
  // sides of gx sum the same three rows, and it is integrated straight into gy.  So gy carries a
  // floor that no global threshold can separate from real edges: the floor is what sets the mean,
  // which is why raising the limit blacks the frame out and lowering it leaves only the strongest
  // stripes.  So instead of thresholding over it, take the floor off gy, stop trusting gy at all
  // once its floor says the banding has grown past what gx says the scene's real texture is, and
  // let the frame's own peak set the display range.  Every constant here is relative to a
  // measured quantity; none of them is a guess that has to be re-flashed per room.
  reg signed [19:0] gx_avg, gy_avg;
  wire signed [19:0] gxf = {1'b0, gx_a, 8'd0};  // 8 fractional bits, and 1020 << 8 still clears the sign
  wire signed [19:0] gyf = {1'b0, gy_a, 8'd0};
  // step = round((tgt-avg)/4096), which is the arithmetic shift plus one when the discarded
  // half is >= 1/2.  Truncating instead of rounding makes every negative difference move the
  // register down by one LSB, so the average ratchets up to a high percentile of the gradient
  // rather than its mean; measured on a banded scene that is 342 for a true mean of 90, and it
  // silences gy completely.  Rounding costs one incrementer and no compare.
  wire signed [19:0] gxd = gxf - gx_avg;
  wire signed [19:0] gyd = gyf - gy_avg;
  wire signed [19:0] gxs = (gxd >>> 12) + $signed({19'd0, gxd[11]});
  wire signed [19:0] gys = (gyd >>> 12) + $signed({19'd0, gyd[11]});
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      gx_avg <= 20'sd0;
      gy_avg <= 20'sd0;
    end else if (i_de) begin
      gx_avg <= gx_avg + gxs;
      gy_avg <= gy_avg + gys;
    end
  end
  wire [10:0] gx_mean = gx_avg[18:8];
  wire [10:0] gy_floor = gy_avg[18:8];
  // Decided once a line, not per pixel: comparing the two averages every pixel flips the verdict
  // mid-line and speckles the output.
  wire [12:0] gy_gate = {gx_mean, 2'b00} + 13'd32;
  reg gy_en;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) gy_en <= 1'b1;
    else if (line_done) gy_en <= {2'b0, gy_floor} < gy_gate;
  end
  wire [11:0] gy_thr = {gy_floor, 1'b0};
  wire [10:0] gy_use = (gy_en && ({1'b0, gy_a} > gy_thr)) ? (gy_a - gy_thr[10:0]) : 11'd0;
  wire [11:0] mag = {1'b0, gx_a} + {1'b0, gy_use};

  reg [7:0] b_box_r, b_gauss_r, b_max9_r, b_min9_r, b_ctr;
  reg [11:0] b_mag;
  reg b_val;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      b_box_r <= 8'd0;
      b_gauss_r <= 8'd0;
      b_max9_r <= 8'd0;
      b_min9_r <= 8'd0;
      b_ctr <= 8'd0;
      b_mag <= 12'd0;
      b_val <= 1'b0;
      sl1 <= 1'b0;
    end else if (i_de) begin
      b_box_r <= box;
      b_gauss_r <= gauss;
      b_max9_r <= max9;
      b_min9_r <= min9;
      b_ctr <= a_ctr;
      b_mag <= mag;
      b_val <= a_val;
      sl1 <= sl0;
    end
  end

  // Stage C.  What is left of the old path's tail: the scene's own edge scale, the floor and the
  // gain ladder, then the mode mux and the RGB565 pack.  b_mag is two words behind the window it came
  // from, which costs the per-line tracker and the per-pixel display nothing - the reference moves
  // once a line, and the two-word lag is paid for by delaying o_de to match the data.
  //
  // The reference is the average of the per-line maxima, and the reason it is not the frame maximum is
  // photo 220: a keyboard under a lamp, mode 07 entirely black while mode 01 showed every keycap.
  // Measured on that frame's own luma the gradient field runs p50 15, p99 168, max 698, so the frame
  // maximum sits three to four times above everything in the picture - it is whatever the one specular
  // highlight produced - and a floor a quarter below it lands at 523, which 16 pixels of 307200 clear.
  // That is not a dim edge map, it is black, and no scene can be chosen to avoid it.
  // Sampling once per line keeps the same meaning, "how strong are this scene's strongest edges", but
  // a single pixel can no longer hijack it: on that frame the per-line maxima average 210 against the
  // 698 maximum, and forcing one pixel of a line to full scale moves the reference by nothing at all,
  // because it decays away inside the ~32-line window the step keeps.  Measured with the step this
  // block uses, the reference settles at 300 and the floor at 225, which shows 908 pixels as the
  // outlines themselves - against the 16 the frame maximum showed.
  // The step is 1/16 per line, so it is a follower with a 32-line memory rather than a true frame
  // mean, and that is deliberate: an integer register cannot average over a whole frame with a shift,
  // because the shift's dead band is the step denominator - at 1/256 per line it stops moving 255
  // below its target and reads 348 on this same frame.  A 21-bit accumulator with fractional bits,
  // which is the honest version of the same average, was 20 cells cheaper than the frame maximum and
  // still cost the vendor HyperRAM IP its 79.5 MHz on seven consecutive layouts, so the reference
  // stays on the hardware the frame maximum already had: one running maximum, one up/down first-order
  // stage, once per period.  b_val keeps the first two columns out of that maximum as well, since
  // their buffered taps are what the previous line's tail left behind - a wrap artifact, not an edge.
  reg [11:0] mag_ref, line_pk;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      mag_ref <= 12'd2040;
      line_pk <= 12'd0;
    end else if (line_done) begin
      mag_ref <= (line_pk > mag_ref) ? (mag_ref + ((line_pk - mag_ref) >> 4))
                                     : (mag_ref - ((mag_ref - line_pk) >> 4));
      line_pk <= 12'd0;
    end else if (i_de && b_val && (b_mag > line_pk)) line_pk <= b_mag;
  end
  // Photo 171 is why the floor is not a fraction of the field's average: the mean sits so far under
  // the edges that any multiple of it is at or over everything worth showing - build 48's three times
  // the mean gradient came back ENTIRELY BLACK, which is the measurement that settles the shape of
  // the distribution (a median of 0.42 of the peak means the mean is about 0.45 of it, so the clamp
  // engaged and the span went to zero).  What has to exist instead is the top of the range, so the
  // floor is a quarter below the strong-edge scale computed above and nothing is a per-room constant.
  // One absolute floor still has to stay, and frame f0004 of the 173 video is why: a purely
  // self-scaled range means the FLATTER the scene, the SMALLER mag_ref and so the BIGGER the gain
  // step chosen below, so pointing the camera at a wall turned the whole panel white.  Below a
  // gradient of 96 - a 24-level luma step across a four-tap sum, which is an edge and not texture -
  // there is nothing to show, so the picture is painted black instead of amplified.
  wire [11:0] cut = (mag_ref < 12'd96) ? 12'hfff : (mag_ref - (mag_ref >> 2));
  wire [11:0] mu = (b_mag > cut) ? (b_mag - cut) : 12'd0;
  // The quarter span is multiplied back up by four so the gain ladder below still sees the range it
  // was tuned for, and its thresholds key off the same reference.
  wire [13:0] mag_use = {mu, 2'b00};
  wire [15:0] sc = (mag_ref <= 12'd45) ? (mag_use << 3) :
                   (mag_ref <= 12'd181) ? (mag_use << 1) :
                   (mag_ref <= 12'd724) ? (mag_use >> 1) : (mag_use >> 3);
  wire [7:0] sobel = (sc > 16'd255) ? 8'hff : sc[7:0];

  wire [7:0] res8 = (mode == 4'd5) ? b_box_r :
                    (mode == 4'd6) ? b_gauss_r :
                    (mode == 4'd7) ? sobel :
                    (mode == 4'd8) ? b_max9_r : b_min9_r;

  // The split's left half is the window's own centre tap, which is the untouched pixel the
  // operator was computed from - so the two halves are the same pixel of the same frame, taken
  // at the same instant, and the comparison is not a frame-to-frame trick.
  wire [7:0] shown = sl1 ? b_ctr : res8;

  wire [15:0] wout = b_val ? {shown[7:3], shown[7:2], shown[7:3]} : 16'd0;

  // Two i_de-gated stages sit between the window and wout, and a word arrives every two clocks, so
  // a word leaves this block five clocks after the strobe that brought it in.  o_de has to carry
  // that delay: with the frame buffer strobed by the per-pixel stage instead, every window line was
  // written several words out of step with the data under it.
  reg [3:0] de_d;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) de_d <= 4'd0;
    else de_d <= {de_d[2:0], i_de};
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_data <= 16'd0;
      o_de <= 1'b0;
    end else begin
      o_data <= wout;
      o_de <= de_d[3];
    end
  end

endmodule
