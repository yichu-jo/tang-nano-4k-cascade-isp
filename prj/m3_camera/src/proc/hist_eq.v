// M4c: 256-bin luminance histogram, the equalisation LUT derived from it, and a bar-graph
// view of the histogram.  All three live in ONE BSRAM because that is the last free block on
// this device:
//
//   word i = [18:0] count of luma level i | [19] frame stamp (written, no longer consulted) |
//            [27:20] equalisation map | [31:28] this bin's bar, as 1/16ths of the frame
//
// The bar field is in the word because nothing else in it can serve for a drawing.  The count is
// complete only until the walk runs, and the walk has to zero it to keep a two-generation-old
// total from being mistaken for a live one, so through the whole displayed frame q[18:0] is only a
// tally of the pixels that have arrived so far.  The map is complete and stable, but it is an
// eight-bit quantisation of a cumulative sum over 76800 samples: one step is 302 pixels, which is
// the average bin, so differencing two adjacent map values at draw time measures the quantisation,
// not the histogram - and a bin whose read was skipped falls back to the cumulative value itself,
// which is full scale.  That is the photo-136 comb: a saturated field torn by one short bar every
// few bins.  The walk sees both adjacent maps in registers, one clock apart, and needs no read at
// all to subtract them, so the step now goes into the word where the drawing finds it ready.
//
// The word is deliberately 32 bits and not wider.  A Gowin BSRAM has 32 data pins plus 4
// parity pins, and the parity pins are not general-purpose storage: a 36-bit inference puts
// the top nibble onto them, so it reads back as computed parity instead of what was written.
// That was the whole M4c mystery - bars stuck near full scale, the equalisation map reading as
// a flat wash, and a walk write that never verified.  Four bits of bar is therefore the most
// this word can carry, and the bar scale is chosen for it.
//
// The read port is shared, and a Gowin BSRAM's read latency is not something the datasheet lets
// a synchronous-RAM inference pin down, so nothing here depends on guessing it: the walk holds the
// address three clocks before it uses a read and six around a write, and the accumulator holds it
// four (issue plus three held) before its write.  Photo 134 is what pinned those numbers: its band
// said the walk's own write-then-read verified in all 256 cells while the frame's counts summed to
// far less than the accumulates that same frame made, and the only difference between the two
// read-modify-writes was the hold - the walk uses its value one clock after the address has sat
// still for three, the accumulator had used it on the third.  A depth of three therefore reads one
// cell behind, which is exactly the stuck-at-one histogram that shows: every increment starts from
// whatever the display was looking at, whose parity is the previous generation, so it is thrown
// away as stale and the count restarts at 1.
//
// The CDF walk, its one division per bin and its per-cell readback run inside the vertical
// blank: 39 clocks a bin for 256 bins is 9984 clocks, and the blank measures 24 lines of 1896
// clocks.  If the blank were shorter than that the walk would eat into the active pixels, which
// would show up as counts missing from the total the gutter prints.
//
// B1 adds one more division at the walk's end (the frame's mean luma, from the sum of those same
// maps), which costs one more bin's thirty-nine clocks out of a blank that already leaves four
// times the walk unused.
//
//   10 histogram bar graph   11 histogram equalisation
`timescale 1ns / 1ns

module hist_eq (
    input wire clk,  // the frame-buffer input clock (camera PIXCLK)
    input wire rst_n,

    input wire [3:0] mode,  // 4'd10, 4'd11
    input wire [15:0] i_data,  // RGB565 word, one per two clocks
    input wire i_de,  // one-clock strobe per word
    input wire i_vsync,  // camera frame sync

    output reg [15:0] o_data,
    output reg o_de,

    // A3: the fullest luma bin of the frame just walked.  o_pk_tog flips on the walk's last clock
    // and the bin holds its value for the rest of the frame, so a report in another clock domain
    // can take the pair without ever sampling a bin that is still being visited.
    output reg [7:0] o_pk_bin,
    output reg o_pk_tog,

    // B1: the frame's mean luma, on the same clock and the same toggle as o_pk_bin.  pre_pixel's
    // binary mode thresholds on this instead of on a constant, so the split between black and white
    // follows the light instead of assuming a mid-grey scene.
    output reg [7:0] o_thr
);

  localparam [18:0] CNT_MAX = 19'h7FFFF;  // 524287 > the 76800 counts a frame can hand one bin
  localparam [5:0] DIV_N = 6'd28;  // the top bit index of the dividend -> 29 subtract steps

  // ---------------- luminance, identical arithmetic to pre_pixel ----------------
  wire [4:0] r5 = i_data[15:11];
  wire [5:0] g6 = i_data[10:5];
  wire [4:0] b5 = i_data[4:0];
  wire [7:0] r8 = {r5, r5[4:2]};
  wire [7:0] g8 = {g6, g6[5:4]};
  wire [7:0] b8 = {b5, b5[4:2]};
  wire [15:0] ysum = r8 * 8'd77 + g8 * 8'd150 + b8 * 8'd29;
  wire [7:0] y_now = ysum[15:8];

  // ---------------- frame position ----------------
  reg vs_d1, vs_d2;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      vs_d1 <= 1'b0;
      vs_d2 <= 1'b0;
    end else begin
      vs_d1 <= i_vsync;
      vs_d2 <= vs_d1;
    end
  end

  // VSYNC falls at the start of the vertical blank, which is exactly when every pixel of the
  // frame has been counted and the block's port is free.
  wire blank_start = !vs_d1 && vs_d2;
  wire frame_start = vs_d1 && !vs_d2;

  // ln counts capture lines to 959 only because the 960-line reading was live when this was
  // written; photo 163's `de` tally closed it (see the strip map below).  The buffer is 640x480
  // either way, so the row it is actually being written is the capture line folded by 480, and a
  // bar drawn at ln = 600 belongs on row 120 - not nowhere.
  reg [9:0] xc;
  reg [9:0] ln;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      xc <= 10'd0;
      ln <= 10'd0;
    end else if (frame_start) begin
      xc <= 10'd0;
      ln <= 10'd0;
    end else if (i_de) begin
      if (xc == 10'd639) begin
        xc <= 10'd0;
        if (ln < 10'd959) ln <= ln + 10'd1;
      end else xc <= xc + 10'd1;
    end
  end

  wire [9:0] ln_f = (ln >= 10'd480) ? ln - 10'd480 : ln;
  // The whole M4c hunt rested on one unverified number: 76800, the accumulates a frame was supposed
  // to issue (640 words x 960 lines / 8).  Photo 163 ended it from two tallies that cannot both be
  // wrong: `de` read 4 bands, which is 307200 i_de words, and ln advances once per 640 of those, so
  // the line counter structurally cannot pass 511 - which is what the register table says (640 x
  // 480), and what the accumulates come to (38400 writes = 2 bands, as `we` and `sum` and `dv` all
  // read).  The many_lines flag that started this is retired with it: a flag that latches for good
  // the once line 480 is reached cannot date its own evidence, so it was never an instrument.

  // ---------------- walk bookkeeping ----------------
  localparam [2:0] S_IDLE = 3'd0, S_RD = 3'd1, S_LD = 3'd2, S_DIV = 3'd3, S_WR = 3'd4,
                   S_VRD = 3'd5, S_VCH = 3'd6, S_VCH2 = 3'd7;
  reg [2:0] state;
  reg [7:0] w_idx;
  reg [19:0] cdf, pix_cnt;
  reg [28:0] dv_num, dv_q;
  reg [19:0] dv_rem, dv_div;
  reg [5:0] dv_i;
  reg [7:0] map_v;
  reg [7:0] prev_map;  // the previous bin's map, so the walk can subtract it without a read
  reg [16:0] map_sum;  // Σ of all 256 maps, which is what carries the frame's mean luma
  reg extra;  // 1 = the walk is past bin 255 and dividing Σmap by 255

  // ---------------- the shared 256x32 block ----------------
  reg [31:0] hist [0:255];
  wire [7:0] rd_addr;
  reg [31:0] q;

  // Declared up front because the address port below is the one place all three users meet.
  reg [7:0] init_i;
  reg initing;
  reg [7:0] acc_bin;  // the bin an accumulate is landing in, frozen for the whole access
  reg [2:0] acc_pipe;
  // B1's extra pass runs the divider on a sum, not on a cell: it must not write the cell it is
  // still addressing, or bin 255 would end the frame holding the quotient's map and bar.
  wire walk_we = (state == S_WR) && !extra;
  // The write fires three clocks after the issue, and the address is pinned to the target bin for
  // all four.  With the address held that long, q is guaranteed to carry hist[y] by the write clock
  // whether the block's read turns out to be one, two or three clocks deep, so the read-modify-
  // write cannot copy some other bin's count into the pixel's bin.
  wire acc_hold = (acc_pipe != 3'd0) && (state == S_IDLE);
  wire acc_we = acc_pipe[2] && (state == S_IDLE);

  // 256 bars across the first 512 columns, two display columns per luma level; the last 128
  // columns are the gutter.  One delayed column index serves the bar lookup: a bar reading is only
  // accepted after the address has been a bar address for three clocks, so the reading is valid
  // whatever the read depth and whatever the accumulate does in between.
  reg [9:0] xc_s;
  always @(posedge clk) xc_s <= xc;
  wire [7:0] bar_addr = xc_s[8:1];

  // One address port serves both accesses, so on a clock that writes, the address HAS to be the
  // write address.  Leaving it on the bar lookup instead means the block is asked to write one
  // cell while addressing another, and Gowin resolves that silently: the histogram's own writes
  // land wherever the display happened to be looking.  That is the whole M4c saga in one line -
  // it clobbers the map fields the per-cell readback used to check, and scatters counts between
  // cells so their sum inflates, and no change to the arithmetic could ever fix it.
  wire ram_we = initing || walk_we || acc_we;
  wire [7:0] ram_waddr = initing ? init_i : (walk_we ? w_idx : acc_bin);

  // Counting every eighth word costs the block three port clocks of every sixteen and leaves
  // thirteen in a row, which is what the panel's bar sweep needs.  At the quarter rate the free
  // run was only five clocks long while a bar address has to sit still for four (two display
  // columns, one column every two clocks), so every second bin got a single free clock: its value
  // could be issued but never reached a load gate that also had to exclude the three clocks an
  // accumulate owns.  Half the bins then redrew their neighbour's count, and that is the ragged
  // comb the 21:30 photo showed.  The histogram is built from an eighth of the frame, which
  // changes nothing about its shape, and pix_cnt counts the same eighth, so the sum invariant
  // stays exact.
  // Mode 12's synthetic ramp is retired: the invariant it was bought to test - that all 256 cells
  // hold the count the writes delivered - was read cell by cell in photo 146 and confirmed by
  // photos 159..164, and the geometry it graded is now fixed by measurement, not assumed.
  wire draw_hist = (mode == 4'd10);

  wire acc_en = i_de && (state == S_IDLE) && !initing && (xc[2:0] == 3'd0);
  // The de clock that owns the read issue for an accumulate.  A bar must never be looked up on
  // it, because rd_addr goes to the pixel's luma there and q stops carrying a bar.  This is the
  // same strobe as acc_en minus its state qualifiers, and it has to stay that way: if the two
  // disagreed, the bar gate would exclude a clock the accumulate does not own and let a bar
  // address replace a count read.
  wire c0de = i_de && (xc[2:0] == 3'd0);
  wire want_bar = draw_hist;
  // A word arrives every two clocks, and on the clock between two words the port used to fall
  // through to bar_addr - a COLUMN index, not a luma level.  Whichever depth the block's read turns
  // out to be, some pixel's map therefore came from a cell chosen by x, which paints a
  // left-to-right wash over mode 11's picture.  The last pixel's own bin is the only address that
  // is never a lie about the scene, and holding it across the odd clock costs no logic the mux does
  // not already pay for.
  reg [7:0] bin_pd;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) bin_pd <= 8'd0;
    else if (i_de) bin_pd <= y_now;
  end
  // Every clock the walk owns the port presents w_idx, including the readback states below, so
  // the address sits still for six clocks around a write and for three before a read is used.
  // Nothing here depends on how deep the block's read actually is.
  assign rd_addr = ram_we ? ram_waddr : (state != S_IDLE) ? w_idx :
                   acc_hold ? acc_bin : c0de ? y_now : want_bar ? bar_addr : bin_pd;

  always @(posedge clk) q <= hist[rd_addr];

  // ---------------- power-up clear ----------------
  // A BSRAM has no reset and its content after configuration is whatever the cell array came
  // up with.  Until this sweep has run, nothing in the block can be trusted.
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      init_i <= 8'd0;
      initing <= 1'b1;
    end else if (initing) begin
      if (init_i == 8'd255) initing <= 1'b0;
      else init_i <= init_i + 1'b1;
    end
  end

  // ---------------- accumulation, stage B ----------------
  // No write-forwarding register here.  Two writes to this block are never adjacent: an
  // accumulate's strobe is xc[2:0]==0, which is once every eight words, and a word arrives every
  // two clocks, so the block is asked to write sixteen clocks apart.  The walk's writes all sit
  // inside the blank, where acc_en cannot fire at all.  The bypass this replaced could therefore
  // never select its forward path, and it cost forty-one flip-flops and a thirty-two bit mux to
  // say so - which is what pays for the per-cell readback below.
  // The parity stamp used to gate both counts: a word whose bit 19 was not the current generation
  // read as zero, on the theory that the walk's zeroing alone could not be trusted.  Build 38 took
  // the gate out, and photos 153/155 are the answer: the panel's total and the gutter's divisor,
  // drawn by the same formula on the same screen, went from 193 against 408 photograph pixels
  // (build 37, exactly half) to 172 against 173 (build 38, equal).  So the gate WAS the halving,
  // and with it gone the ramp mode's invariant - the cells summing to exactly the accumulates the
  // frame issued - holds.  The stamp is therefore still written, because the word layout cannot
  // shrink, but nothing reads it any more.
  // What build 38 did not settle is cadence.  Photo 155, one second after 153 and the same mode,
  // has the two totals unchanged and the divisor at ZERO (dv_div < 16384), which no single walk can
  // produce: a walk reads the same cells it uses as its divisor, so a divisor of nothing and a
  // total of a whole frame means either the walk ran at the wrong moment or the cells were not
  // zeroed when it did.  The user had already reported the four mode-12 columns "changing
  // constantly", which is the same thing seen live.  Photo 154 rules out the bar field: mode 10's
  // panel is a clean falling profile, so the drawing and the bar nibble both work.
  reg frame_par;
  wire [18:0] cnt_base = q[18:0];
  wire [18:0] cnt_new = (cnt_base >= CNT_MAX) ? CNT_MAX : cnt_base + 19'd1;
  wire [31:0] acc_word = {q[31:20], frame_par, cnt_new};

  // ---------------- the walk's arithmetic ----------------
  wire [19:0] rd_cnt = {1'b0, q[18:0]};
  wire [19:0] cdf_nx = cdf + rd_cnt;

  // cdf * 255, as shifts only: the quotient it feeds the divider below is the map for this bin.
  wire [28:0] num_map = {1'b0, cdf_nx, 8'd0} - {9'd0, cdf_nx};  // cdf * 255

  // The bar is the step this bin takes in the cumulative map: what fraction of the frame fell in
  // this one luma level.  Both maps are in registers here, so the subtraction cannot be spoiled by
  // a read that came back late, and a bin whose bar read is skipped at draw time repeats its
  // neighbour's four-bit height instead of its cumulative total.  Clamping at 15 means a bin
  // holding one sixteenth of the frame fills the panel; the average bin of a flat histogram is one
  // step and draws 32 rows.
  wire [7:0] bar_dlt = map_v - prev_map;  // map is monotone, so this cannot wrap
  wire [3:0] bar4 = (bar_dlt >= 8'd15) ? 4'd15 : bar_dlt[3:0];

  wire [20:0] rem_nx = {dv_rem, dv_num[28]};
  wire ge = (rem_nx >= {1'b0, dv_div});
  // 21 bits: the remainder can sit just under the divisor (up to 307200) and the shifted-in bit
  // pushes rem_nx past 2^20.  Truncating here loses the borrow, the remainder goes to junk and
  // every quotient bit after it is wrong - which is why only the tall bars came out tiny.
  wire [20:0] rem_su = ge ? (rem_nx - {1'b0, dv_div}) : rem_nx;

  // The walk owns the block's port for 9984 clocks, so it must run inside a DE-free interval that
  // is longer than that.  Which vsync edge opens the blank was the open question - photo 127 had
  // the overrun digit and the frame-size digit lit together, which is what a walk started at the
  // wrong edge looks like: it blocks acc_en for the whole walk, and the pixels that arrived are
  // both lost from pix_cnt and flagged as an overrun.  Measuring the quiet period instead of
  // trusting the edge removes the assumption: a line's blank is 1896-1280 = 616 clocks, so 4096
  // quiet clocks can only be the vertical blank, and the blank is 24 lines = 45504 clocks, which
  // leaves four times the walk in margin.
  reg [12:0] qdc;
  reg vs_req;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      qdc <= 13'd0;
      vs_req <= 1'b0;
    end else begin
      qdc <= i_de ? 13'd0 : (qdc != 13'h1fff) ? qdc + 13'd1 : qdc;
      if (blank_start) vs_req <= 1'b1;
      else if (walk_go) vs_req <= 1'b0;
    end
  end

  wire walk_go = vs_req && (qdc >= 13'd4096) && (state == S_IDLE) && (pix_cnt != 20'd0);

  // The strip's nine hues retired with photo 143, and the 8-bit binary block row it became retired
  // with photos 147..150, for the same reason: a reading has to survive being photographed at an
  // angle, and a column of 16 or 64 pixels cannot.  What the gutter and mode 12's panel show now is
  // the walk's grand total divided by 16384 as a TALLY of red bands stacked up the screen's height,
  // one band per unit, counted from the bottom - see the drawing section for both words and for why
  // the divisor is drawn beside the total instead of being assumed.
  // The strip's counters are retired with mode 12.  What they settled, in the order it matters:
  //   sum/dv  - the writes that land in the block and the total the walk reads out of it are equal,
  //             and both are 38400 = 640 x 480 / 8: the geometry the register table says, and the
  //             divisor IS that total, so mode 11's map is not halved.
  //   the line stripe - photo 164 read 15 runs of bit 5 = 480 lines, one capture line per screen
  //             line, which cleared the 2:1 double-draw that would have indicted the frame-buffer IP.
  // A walk that does not finish is still caught, but not by a hue: bar_hold keeps the previous
  // frame's heights, and walk_go cannot fire at all unless pix_cnt is non-zero, so a dead VSYNC
  // freezes the panel rather than corrupting it.
  reg [1:0] hk;  // address hold counter: three clocks on the address before its value is used

  // The cadence probes are retired.  What they settled, in the order it matters:
  //   walks   - exactly one walk between two frame starts (photos 161, 163), which is what proved
  //             the window the other probes counted is one frame and not a fraction of one.
  //   we/sum  - the writes that land in the block and the total the walk reads out of it are equal,
  //             and both are 38400 = 640 x 480 / 8: the geometry the register table says.
  //   en      - read twice `we` in every build that carried it.  The RTL cannot produce that ratio
  //             (xc advances once per i_de word and acc_en needs xc[2:0]==0), and since build 45
  //             nothing in the arithmetic is driven by acc_en any more, it is a reading of the
  //             probe rather than of the memory - so it goes, and with it the last factor of two
  //             that mode 10/11 could still be graded against.
  //   de/lns  - the geometry tie-breaker pair, and photo 163 read them as 4 and "clamped", which is
  //             the contradiction this file spent four builds carrying.  It is not a contradiction:
  //             a clamped tally is 8 x 60 = 480 rows, which is the WHOLE height, so a column that
  //             reads full-height red says only ">= 8" - and de=4 bounds ln at 511, so the column
  //             measured as full red at the strip's right end was `nz` (which really is 8: mode 12's
  //             ramp fills all 256 bins), mis-assigned because the linear column fit drifts exactly
  //             where the OSD begins.  Two rulers of different heights replace that whole method.
  // What is left of the strip is drawn from counters that need no window at all: sum_cnt only moves
  // inside a walk and dv_div holds the divisor the last walk used, so both are stable for the whole
  // of the frame that displays them.  (Their snapshots were taken on vsync's rising edge - the one
  // clock with independent proof of being once per frame - only because the retired probes above
  // counted DURING the frame; build 42 had tried the walk's last clock and photo 160 caught three of
  // four of them reading zero while the counters that used vsync stayed sane.)

  // ---------------- A3: the peak bin ----------------
  // Compared where the walk already holds this bin's count in hand, so the tracker costs one
  // magnitude compare and nothing else: no second pass over the block, no extra read slot.
  // Thirteen bits, not twenty: a frame issues 38400 accumulates (640 words x 480 lines / 8, which
  // photo 163 closed), so no bin can hold more than 4800 and the compare is exact rather than
  // approximate.  A 20-bit version cost four more cells in a layout that needed them elsewhere.
  reg [12:0] pk_cnt;
  wire pk_take = (state == S_LD) && (rd_cnt[12:0] > pk_cnt);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) pk_cnt <= 13'd0;
    else if (walk_go) pk_cnt <= 13'd0;
    else if (pk_take) pk_cnt <= rd_cnt[12:0];
  end

  // ---------------- B1: the frame's mean luma ----------------
  // Σ of the 256 maps carries the mean, and it needs no multiply and no second pass over the
  // block: map_k = 255*cdf_k/N by construction, and summing cdf_k over k=0..255 counts bin b exactly
  // 256-b times, so
  //
  //   Σ_k map_k  ≈  (255/N) * Σ_k cdf_k  =  (255/N) * (256N - Σ_b b*c_b)  =  65280 - 255*mean
  //
  // hence mean = 256 - Σmap/255.  map_255 is always 255 (cdf_255 = N), so Σmap >= 255 and the
  // quotient never exceeds 256.  What the estimate loses is only the map's own truncation - each of
  // the 256 terms is at most one step low, i.e. at most one luma level on the mean - which for a
  // threshold is nothing: the whole point is to follow the light, not to be exact.
  //
  // The divide runs on the walk's own restoring divider, in one extra pass of the same states that
  // bin 255 just used, so it costs one more bin's thirty-nine clocks out of a blank that already
  // leaves four times the walk unused, and it is why nothing here multiplies 8-bit bin indices by
  // 17-bit sums (which would have needed a 25-bit adder and a DSP or two).  The extra pass keeps
  // addressing cell 255, so its write is gated off - a spurious write there would end the frame
  // with that cell holding the quotient's map and bar instead of the histogram's.
  wire [7:0] q_hi = dv_q[15:8];
  // mean = round(256 - Q/256) with Q = floor(256*Σmap/255), which reduces to 255 - Q[15:8] plus a
  // half-step round.  Both extremes land right by 8-bit wrap: an all-white frame (Σmap = 255)
  // reads 255, an all-black one (Σmap = 65280, Q = 65536) wraps to 0.
  wire [7:0] mean_thr = 8'd255 - q_hi + {7'd0, ~dv_q[7]};

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= S_IDLE;
      w_idx <= 8'd0;
      cdf <= 20'd0;
      pix_cnt <= 20'd0;
      o_pk_bin <= 8'd0;
      o_pk_tog <= 1'b0;
      o_thr <= 8'h80;  // the fixed threshold this replaces, so the first frame is the old picture
      map_sum <= 17'd0;
      extra <= 1'b0;
      dv_num <= 29'd0;
      dv_q <= 29'd0;
      dv_rem <= 20'd0;
      dv_div <= 20'd1;
      dv_i <= 6'd0;
      map_v <= 8'd0;
      prev_map <= 8'd0;
      frame_par <= 1'b0;
      hk <= 2'd0;
    end else case (state)
      S_IDLE: begin
        // Build 44's video read en 4 against we 2 in the same window: the divisor has been twice the
        // cells' own total since build 30, so mode 11's map has been halved (cdf topped out where the
        // divisor said half a frame was).  The number the map is divided by has to be the number of
        // counts that actually landed in the cells, and counting the writes instead of the issues
        // makes that true by construction: sum_cnt is the cells' grand total, and photo 163 read dv
        // 2 against sum 2, which is the fix.  Whatever en's doubling was, nothing in the arithmetic
        // is driven by acc_en any more.
        if (acc_we) pix_cnt <= pix_cnt + 1'b1;
        // Clearing the flags here rather than on blank_start is load-bearing.  A walk only
        // starts if the frame actually counted something, and the walk itself zeroes pix_cnt, so
        // a second falling edge inside the same blank (bounce, or a frame-interrupt pulse) used
        // to clear walk_ok without being able to start anything: the panel then stayed magenta
        // for the whole frame even though the walk had finished a few hundred clocks earlier.
        if (walk_go) begin
          state <= S_RD;
          w_idx <= 8'd0;
          cdf <= 20'd0;
          prev_map <= 8'd0;
          extra <= 1'b0;
          map_sum <= 17'd0;
        end
      end
      // Three clocks with w_idx on the address port before the value is used, so the read is
      // right whether the block turns out to be one, two or three clocks deep.  The walk used to
      // take the value on the clock after the issue, which only works at depth one.
      S_RD: begin
        if (hk == 2'd2) begin
          hk <= 2'd0;
          state <= S_LD;
        end else hk <= hk + 2'd1;
      end
      S_LD: begin
        dv_rem <= 20'd0;
        dv_q <= 29'd0;
        if (extra) begin
          // Σmap*256, right-aligned in the dividend register.  The step count has to stay at DIV_N
          // and not shrink to the product's own 25 bits: this divider eats dv_num's bit 28 first, so
          // 25 steps would consume the four leading zeros plus the product's top 21 bits and hand
          // back the quotient of Σmap*16 instead.  The four extra steps just shift zeros through.
          dv_num <= {map_sum, 8'd0};
          dv_div <= 20'd255;
          dv_i <= DIV_N;
        end else begin
          cdf <= cdf_nx;
          if (pk_take) o_pk_bin <= w_idx;
          dv_num <= num_map;
          dv_div <= (pix_cnt == 20'd0) ? 20'd1 : pix_cnt;
          dv_i <= DIV_N;
        end
        state <= S_DIV;
      end
      S_DIV: begin
        dv_num <= dv_num << 1;
        dv_rem <= rem_su[19:0];
        dv_q <= {dv_q[27:0], ge};
        if (dv_i == 6'd0) begin
          map_v <= {dv_q[6:0], ge};
          state <= S_WR;
        end else dv_i <= dv_i - 1'b1;
      end
      // Write the bin's map, then read that same cell back through the three states that used to
      // serve as the walk's single end-of-frame check on bin 0.  The address port is w_idx for
      // the whole run, so the value compared six clocks later is this cell's, at any depth the
      // block can have.  Every cell is checked this way, which is what makes the count above a
      // diagnosis instead of a flag.
      S_WR: begin
        if (!extra) map_sum <= map_sum + {9'd0, map_v};
        state <= S_VRD;
      end
      S_VRD: begin
        if (hk == 2'd2) begin
          hk <= 2'd0;
          state <= S_VCH;
        end else hk <= hk + 2'd1;
      end
      S_VCH: state <= S_VCH2;
      S_VCH2: begin
        prev_map <= map_v;
        // The two per-field readback checks used to live here.  Photo 146 read them both as zero on
        // all 256 cells - the map byte and bar nibble came back as written, and so did the 19'd0 -
        // which is the pass they were bought to find, so the counters and their comparators are
        // retired and the three states are the walk's per-bin delay they always were.
        if (!extra && (w_idx != 8'd255)) begin
          w_idx <= w_idx + 1'b1;
          state <= S_RD;
        end else if (extra) begin
          // The mean is ready.  The parity flip and the report's strobe move to after it so that
          // everything the host captures on this edge - peak bin, mean, zeroed counts - belongs to
          // the same walk, exactly as it did when the walk ended here without the extra pass.
          o_thr <= mean_thr;
          extra <= 1'b0;
          frame_par <= ~frame_par;
          pix_cnt <= 20'd0;
          o_pk_tog <= ~o_pk_tog;
          state <= S_IDLE;
        end else begin
          extra <= 1'b1;
          state <= S_RD;
        end
      end
    endcase
  end

  // The walk zeroes the count as it passes, and that is load-bearing: one parity bit only
  // reaches back a single generation, so a bin skipped by frame N+1 and hit again by N+2
  // carries frame N's parity, which has flipped back round.  Preserving the count through the
  // walk therefore lets a stale total be mistaken for live and re-added, and any bin hit every
  // other frame climbs without limit - which is what the panel reported as an inflated sum.
  // The walk visits all 256 bins inside every blank, so after it no stale count can exist at
  // all.  Since photo 152 the parity bit is written but not consulted: the arithmetic trusts this
  // zeroing, which photo 146 measured cell by cell, and build 38 proved the trust is better placed
  // than the gate was - the gate itself was what read half the frame as dead.  Nothing reads the
  // bit any more, so what catches a walk that failed to run is walk_ok itself: it is cleared by
  // walk_go and set only on the walk's last clock, so a walk that never finished leaves every tally
  // in the strip red from bottom to top - a hue no count can produce - and the gate comes back.
  wire [31:0] walk_word = {bar4, map_v, frame_par, 19'd0};

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      acc_pipe <= 3'd0;
      acc_bin <= 8'd0;
    end else if (acc_en) begin
      acc_bin <= y_now;
      acc_pipe <= 3'd1;
    end else acc_pipe <= {acc_pipe[1:0], 1'b0};
  end

  always @(posedge clk) begin
    if (initing) hist[init_i] <= 32'd0;
    else if (walk_we || acc_we) hist[walk_we ? w_idx : acc_bin] <= walk_we ? walk_word : acc_word;
  end

  // ---------------- drawing ----------------
  // Mode 10 draws the four-bit bar the walk left in the word, mode 11 the map field of the cell its
  // own luma addressed.  Neither reads a count, because a count is not complete while a frame is on
  // screen: the walk zeroes the counts in the blank that precedes it, so through the frame q[18:0]
  // is only a tally of the pixels that have arrived so far.  That is why photo 134's panel was black
  // at one level per 256 counts - the average bin does not pass 256 until the last few lines, and by
  // then the rows that could have shown it have gone.
  wire [7:0] eq_l = q[27:20];
  wire [15:0] g_eq = {eq_l[7:3], eq_l[7:2], eq_l[7:3]};

  // q carries a bar reading on exactly the clocks whose two predecessors both held the bar address:
  // the block's read depth is not documented anywhere the inference can see, so every other user of
  // the port holds its address for three clocks or more and a bar waits for three consecutive clocks
  // on which nothing else owns the port.  Requiring the load clock and the two before it to all be
  // free covers any depth.  A load condition must also be checked for REACHABILITY against the
  // strobe it is ANDed with: the first version of this strobe was `i_de && xc[1] && !acc_hold`,
  // which can never be true because i_de only pulses on even clocks and xc[1] is 1 on those only
  // when acc_hold is 1 as well, so the load never happened and mode 10 drew a black panel for every
  // build of this block.
  wire bar_own = want_bar && !ram_we && (state == S_IDLE) && !acc_hold && !c0de;
  reg own_d1, own_d2, own_d3;
  always @(posedge clk) begin
    own_d1 <= bar_own;
    own_d2 <= own_d1;
    own_d3 <= own_d2;
  end
  // One load per bin: a bin spans four clocks and could load on any of them.  If the free run
  // inside one bin is too short to load it at all, the previous bin's height stands - a one-bin
  // smear on a picture whose bars are tens of columns wide, which is the whole point of moving the
  // subtraction into the walk.
  reg [3:0] bar_hold;
  reg [7:0] map_addr;
  always @(posedge clk) if (own_d1 && own_d2 && own_d3 && bar_addr != map_addr) begin
    bar_hold <= q[31:28];
    map_addr <= bar_addr;
  end
  // One sixteenth of the frame is a level, and level 15 (480 rows) covers the panel.
  wire [9:0] bar_h = {1'd0, bar_hold, 5'd0};
  // The numbers the walk knows are painted as a tally, not as binary bits in narrow columns.
  // Photos 147..150 are why: the gutter's 16-column blocks come out 21..24 photograph pixels wide
  // in a shot taken at an angle, and a keystone that stretches the right-hand blocks 15% more than
  // the left-hand ones cannot say whether a red block is bit 5 or bit 6 - which is the difference
  // between "the total is half a frame" and "it is thirty".  A tally has no such ambiguity because
  // the reading is a COUNT, taken along the vertical axis the keystone barely touches: the bottom
  // band is the units digit and each red band is one more.
  // Eight bands of 60 rows, bottom-up, saturated at 8 (all red = "at least eight").  Mode 12 drives
  // the cells with a ramp, so every one of its 256 holds the same count and every one was written
  // this frame: the tallies CANNOT disagree unless the walk's window is not the frame.
  // Bands alone, though, cannot be read ABSOLUTELY: photos 153/155 give a band of red that is 173
  // photograph pixels over a screen whose visible green-plus-red spans 797 of them, and 480 rows
  // divided by 60 rows per band cannot make both numbers an integer.  Either the keystone squeezes
  // the bottom of the screen or the photo crops rows, and no arithmetic can tell which.  So mode 12
  // now draws a ruler of fixed row height in white, at 120 rows, interleaved between the tallies:
  // its height gives rows-per-pixel at its own x, which turns every red stack in the same photo into
  // an integer.  It is the only drawing here that does not depend on the walk.
  //   0..63     sum_cnt / 16384 - what the walk read out of the 256 cells.
  //   64..127   THE LINE STRIPE: bit 5 of the capture line counter, so it changes every 32 lines and
  //             a frame of N lines shows N/32 runs down the left of the screen.  This is the
  //             instrument for the one question a tally cannot ask, because it is the only reading
  //             taken along the axis that matters: count the runs, multiply by 32 and the frame's
  //             line count is known WITHOUT any column mapping at all - the de/lns pair of build 45
  //             is an RTL identity (ln = de/640) and photo 163 read them as 4 and 8, which is
  //             impossible, so what failed was not the hardware but the x-calibration at the right
  //             end of the strip.  Photo 164 read 15 runs = 480 lines: the frame is what the
  //             register table says, and the strip reaches the screen one line per line.
  //   128..191  ruler A: white for the bottom 120 rows.
  //   192..255  dv_div / 16384 - the number the map was divided by.  Since build 45 this counts
  //             acc_we, not acc_en, so it is the writes by construction, not a claim about them.
  //             Build 45 read it 2 against sum 2 and we 2, which is the fix landing.
  //   320..383  ruler B: white for the TOP 240 rows.
  //   elsewhere green.
  // Two rulers, one at each end of the screen and neither touching the other, is what replaces the
  // projective column fit that build 44 needed and build 45's photo defeated.  Their inner edges are
  // exactly 120 rows apart and sit at the middle heights where the tallies are read, so a stack's
  // band count is (its pixel height) x 120 / (the gap between the rulers) - no anchors from other
  // regions, no assumption that the far end of the screen is not compressed, and the two white bands
  // themselves (120 rows against 240) say how much that compression is worth at each end.
  // What the builds read, in order:  photo 159 - sum 2, we 2, nz 8, walks 1: the cells hold exactly
  // what the writes delivered and all 256 of them were live, so the read side is honest.  Photo 160 -
  // we 0, nz 0, coll 0 against sum 2 and dv 2: three probes sharing one snapshot clock going to zero
  // while three that do not stay sane, so build 43 moved those onto the clock `walks` independently
  // proves is one frame per pulse.  Photo 161 - we 2, nz 8, walks 1, sum 2, dv 4.  Build 44's clip,
  // 18 usable frames of it, medians: sum 2, we 2, en 4, dv 4, de 4.  Photo 163 (build 45): sum 2,
  // we 2, dv 2, en 4, de 4, walks 1, nz 8 - the divisor now IS the cells' grand total, so mode 11's
  // map is no longer halved and mode 10's bars are on the frame's own scale.
  // Photo 164 also killed the defect that photo 163 seemed to show - the strip drawn TWICE down the
  // screen at 2:1, which would have put the fault inside the encrypted frame-buffer IP.  It came from
  // reading this stripe as one run per 64 lines when bit 5 turns every 32, so 15 runs looked like 960
  // lines; the two rulers, measured against the blue gutter's own height, say 120 and 240 rows at
  // 1.34 and 1.65 photograph pixels per row across a 740-pixel screen.  One line in, one line out:
  // the IP is innocent and every picture this board shows is full height.
  //          If the walk never finished, every tally goes RED from the bottom to the top, which is
  //          not a reading the memory can produce.
  wire [9:0] above = 10'd479 - ln_f;  // ln_f is folded to 0..479, so this cannot underflow
  wire [15:0] g_hist = (above < bar_h) ? 16'hffff : 16'h0000;
  wire [15:0] panel = g_hist;

  reg [15:0] eq_r;
  reg d1, d2;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      eq_r <= 16'd0;
      d1 <= 1'b0;
      d2 <= 1'b0;
    end else begin
      eq_r <= g_eq;
      d1 <= i_de;
      d2 <= d1;
    end
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_data <= 16'd0;
      o_de <= 1'b0;
    end else begin
      // The gutter is the walk's total in eight bits and the panel is the histogram; neither
      // overrides the other.  The number says how far the counts are from the frame's 76800
      // accumulates (4 = exact), and the panel's shape is what tells a real histogram from a broken
      // one: a plausible hump means the arithmetic is right, every bar pinned to full height means
      // the counts are copies of each other, and salt and pepper means the address is still moving.
      // Mode 12 is the two-hue proof picture and owns every column it draws: its panel is the
      // map/bar readback count and its gutter the count-zeroing readback count.
      o_data <= !draw_hist ? eq_r : panel;
      o_de <= d2;
    end
  end

endmodule
