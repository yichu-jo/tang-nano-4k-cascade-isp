// Single-BSRAM (1024x16 SDPB) 3x3 sliding-window line buffer for 2-clock-per-pixel DVP streams.
// Packs {Line N-2, Line N-1} into one 16-bit BSRAM word; uses 2-bit saturating line index and
// compact boolean flags (`o_split_half`, `o_eol`) to minimize downstream LUT comparators.
`timescale 1ns / 1ns

module linebuf_3x3 #(
    parameter [9:0] LINE_WORDS       = 10'd640,
    parameter       ENABLE_HREF_WDOG = 1
) (
    input wire       clk,
    input wire       rst_n,

    input wire       i_vsync,
    input wire       i_href,
    input wire       i_de,
    input wire [7:0] i_y,

    output wire       o_tap_en,
    output wire       o_flush_en,
    output wire [7:0] o_tap_t0,
    output wire [7:0] o_tap_t1,
    output wire [7:0] o_tap_t2,

    output reg        o_win_valid,
    output reg        o_left_edge,
    output reg        o_split_half,
    output reg        o_eol,
    output wire [7:0] o_w00,
    output wire [7:0] o_w01,
    output wire [7:0] o_w02,
    output wire [7:0] o_w10,
    output wire [7:0] o_w11,
    output wire [7:0] o_w12,
    output wire [7:0] o_w20,
    output wire [7:0] o_w21,
    output wire [7:0] o_w22
);

  reg vs_d1, vs_d2;
  reg href_d1, href_d2;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      vs_d1   <= 1'b0; vs_d2 <= 1'b0;
      href_d1 <= 1'b0; href_d2 <= 1'b0;
    end else begin
      vs_d1   <= i_vsync; vs_d2 <= vs_d1;
      href_d1 <= i_href;  href_d2 <= href_d1;
    end
  end

  wire frame_start = vs_d1 && !vs_d2;

  reg [15:0] mem [0:1023];
  reg [15:0] mem_q;

  reg [9:0] xc;
  reg [1:0] ln;  // 0: row 0, 1: row 1, 2: row >= 2
  reg [9:0] k_lat;
  reg [7:0] d_lat;
  reg       rd_pend;
  reg [1:0] eol_cnt;
  reg [2:0] short_blank;

  wire mem_we    = rd_pend && (k_lat < LINE_WORDS);
  wire [7:0] wr_hi = (ln == 2'd0) ? d_lat : mem_q[7:0];
  wire [15:0] mem_wdata = {wr_hi, d_lat};
  wire [9:0] raddr_safe = (xc < LINE_WORDS) ? xc : 10'd0;

  always @(posedge clk) begin
    if (mem_we) mem[k_lat] <= mem_wdata;
    mem_q <= mem[raddr_safe];
  end

  wire [7:0] t0_col = (ln == 2'd0) ? d_lat : (ln == 2'd1) ? mem_q[7:0] : mem_q[15:8];
  wire [7:0] t1_col = (ln == 2'd0) ? d_lat : mem_q[7:0];
  wire [7:0] t2_col = d_lat;

  assign o_tap_en   = rd_pend && (k_lat < LINE_WORDS);
  assign o_flush_en = (eol_cnt == 2'd2);
  assign o_tap_t0   = t0_col;
  assign o_tap_t1   = t1_col;
  assign o_tap_t2   = t2_col;

  reg [7:0] w00_r, w01_r, w02_r;
  reg [7:0] w10_r, w11_r, w12_r;
  reg [7:0] w20_r, w21_r, w22_r;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      xc <= 10'd0; ln <= 2'd0; k_lat <= 10'd0; d_lat <= 8'd0;
      rd_pend <= 1'b0; eol_cnt <= 2'd0; short_blank <= 3'd0;
      o_win_valid <= 1'b0; o_left_edge <= 1'b0; o_split_half <= 1'b0; o_eol <= 1'b0;
      w00_r <= 8'd0; w01_r <= 8'd0; w02_r <= 8'd0;
      w10_r <= 8'd0; w11_r <= 8'd0; w12_r <= 8'd0;
      w20_r <= 8'd0; w21_r <= 8'd0; w22_r <= 8'd0;
    end else if (frame_start) begin
      xc <= 10'd0; ln <= 2'd0; k_lat <= 10'd0; d_lat <= 8'd0;
      rd_pend <= 1'b0; eol_cnt <= 2'd0; short_blank <= 3'd0;
      o_win_valid <= 1'b0; o_left_edge <= 1'b0; o_split_half <= 1'b0; o_eol <= 1'b0;
    end else begin
      o_win_valid <= 1'b0;
      rd_pend     <= 1'b0;

      if (i_de && (xc < LINE_WORDS)) begin
        k_lat       <= xc;
        d_lat       <= i_y;
        rd_pend     <= 1'b1;
        xc          <= xc + 10'd1;
        eol_cnt     <= 2'd0;
        short_blank <= 3'd0;
      end else if (ENABLE_HREF_WDOG && !href_d2 && (xc > 10'd0) && (xc < LINE_WORDS) &&
                   !rd_pend && (eol_cnt == 2'd0)) begin
        if (short_blank == 3'd6) begin
          xc          <= 10'd0;
          short_blank <= 3'd0;
        end else begin
          short_blank <= short_blank + 3'd1;
        end
      end else begin
        short_blank <= 3'd0;
      end

      if (o_tap_en) begin
        w00_r <= w01_r; w01_r <= w02_r; w02_r <= t0_col;
        w10_r <= w11_r; w11_r <= w12_r; w12_r <= t1_col;
        w20_r <= w21_r; w21_r <= w22_r; w22_r <= t2_col;
        if (k_lat >= 10'd1) begin
          o_win_valid  <= 1'b1;
          o_left_edge  <= (k_lat == 10'd1);
          o_split_half <= (k_lat <= 10'd320);  // output col = k_lat - 1 <= 319
          o_eol        <= 1'b0;
        end
        if (k_lat == LINE_WORDS - 10'd1) eol_cnt <= 2'd1;
      end else if (eol_cnt == 2'd1) begin
        eol_cnt <= 2'd2;
      end else if (eol_cnt == 2'd2) begin
        w00_r <= w01_r; w01_r <= w02_r; w02_r <= w02_r;
        w10_r <= w11_r; w11_r <= w12_r; w12_r <= w12_r;
        w20_r <= w21_r; w21_r <= w22_r; w22_r <= w22_r;
        o_win_valid  <= 1'b1;
        o_left_edge  <= 1'b0;
        o_split_half <= 1'b0;
        o_eol        <= 1'b1;
        eol_cnt      <= 2'd0;
        xc           <= 10'd0;
        if (ln < 2'd2) ln <= ln + 2'd1;
      end
    end
  end

  assign o_w00 = o_left_edge ? w01_r : w00_r;
  assign o_w01 = w01_r;
  assign o_w02 = w02_r;
  assign o_w10 = o_left_edge ? w11_r : w10_r;
  assign o_w11 = w11_r;
  assign o_w12 = w12_r;
  assign o_w20 = o_left_edge ? w21_r : w20_r;
  assign o_w21 = w21_r;
  assign o_w22 = w22_r;

endmodule
