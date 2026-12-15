// v3.1 Dual-BSRAM 256-bin luminance histogram, CDF equalisation LUT, and bar graph.
// Frees single-port contention while respecting Gowin SDPB BSRAM silicon timing:
//   - BSRAM #1 (`cnt_mem` 256x16 SDPB): 1/8 checkerboard-staggered pixel sampling (`xc[2:0] == ln[2:0]`,
//     38,400 samples/frame < 65,535 -> 0 SDPX9B, 16-clock spacing between samples) with a 3-clock
//     address hold (`acc_pipe[2]` & 3-clock `S_RD`) matching hardware-verified Gowin BSRAM latency.
//   - BSRAM #2 (`lut_bar_mem` 256x12 SDPB): stores {bar4[3:0], eq_map[7:0]}; updated during V-blank
//     walk, read-only during active video. Unconditional `o_de` guarantees VFB never drops frames.
//
//   10 histogram bar graph   11 histogram equalisation
`timescale 1ns / 1ns

module hist_eq (
    input wire       clk,
    input wire       rst_n,

    input wire [3:0] mode,      // 4'd10 (bar graph), 4'd11 (equalisation)
    input wire [7:0] i_y,       // Stage-1 BT.601 luminance
    input wire       i_de,      // one-clock strobe every >=2 clocks
    input wire       i_vsync,   // camera frame sync

    output reg [15:0] o_data,
    output reg        o_de,

    output reg [7:0]  o_pk_bin,
    output reg        o_pk_tog,
    output reg [7:0]  o_thr
);

  localparam [15:0] CNT_MAX = 16'hFFFF;  // supports 38,400 staggered samples/frame with margin
  localparam [4:0]  DIV_N   = 5'd24;     // 25-step restoring divider (covers 17-bit*255 < 2^25)

  // ---------------- frame / line tracking ----------------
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

  wire blank_start = !vs_d1 && vs_d2;
  wire frame_start = vs_d1 && !vs_d2;

  reg [9:0] xc;
  reg [8:0] ln;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      xc <= 10'd0;
      ln <= 9'd0;
    end else if (frame_start) begin
      xc <= 10'd0;
      ln <= 9'd0;
    end else if (i_de) begin
      if (xc == 10'd639) begin
        xc <= 10'd0;
        ln <= (ln == 9'd479) ? 9'd0 : (ln + 9'd1);
      end else begin
        xc <= xc + 10'd1;
      end
    end
  end

  // ---------------- V-blank walk FSM ----------------
  localparam [2:0] S_IDLE = 3'd0, S_RD = 3'd1, S_RD2 = 3'd2, S_RD3 = 3'd3,
                   S_LD   = 3'd4, S_DIV = 3'd5, S_WR = 3'd6;

  reg [2:0]  state;
  reg [7:0]  w_idx;
  reg [16:0] cdf;
  reg [15:0] pix_cnt;
  reg [24:0] dv_num, dv_q;
  reg [16:0] dv_rem;
  reg [15:0] dv_div;
  reg [4:0]  dv_i;
  reg [7:0]  map_v, prev_map;
  reg [16:0] map_sum;
  reg        extra;

  // ---------------- power-up BSRAM clear ----------------
  reg [7:0] init_i;
  reg       initing;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      init_i  <= 8'd0;
      initing <= 1'b1;
    end else if (initing) begin
      if (init_i == 8'd255) initing <= 1'b0;
      else init_i <= init_i + 8'd1;
    end
  end

  // ---------------- BSRAM #1: cnt_mem (256 x 16 SDPB, 3-clock read hold) ----------------
  reg [15:0] cnt_mem [0:255];
  reg [15:0] cnt_q, cnt_inc_r;
  reg [7:0]  acc_bin;
  reg [2:0]  acc_pipe;

  // Staggered 1/8 sampling across columns & rows: 38,400 samples/frame, 16-clock spacing
  wire       sample_hit = (xc[2:0] == ln[2:0]);
  wire       acc_issue  = i_de && sample_hit && (state == S_IDLE) && !initing;
  wire       acc_hold   = (acc_pipe != 3'd0) && (state == S_IDLE);
  wire       acc_we     = acc_pipe[2] && (state == S_IDLE) && !initing;
  wire       walk_clr   = (state == S_WR) && !extra;
  wire       cnt_we     = initing || acc_we || walk_clr;
  wire [7:0] cnt_waddr  = initing ? init_i : (walk_clr ? w_idx : acc_bin);
  wire [15:0] cnt_next  = (&cnt_q) ? CNT_MAX : (cnt_q + 16'd1);
  wire [15:0] cnt_wdata = (initing || walk_clr) ? 16'd0 : cnt_inc_r;
  wire [7:0] cnt_raddr  = (state != S_IDLE) ? w_idx : (acc_hold ? acc_bin : i_y);

  always @(posedge clk) begin
    if (cnt_we) cnt_mem[cnt_waddr] <= cnt_wdata;
    cnt_q <= cnt_mem[cnt_raddr];
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      acc_pipe  <= 3'd0;
      acc_bin   <= 8'd0;
      cnt_inc_r <= 16'd0;
    end else if (state != S_IDLE) begin
      acc_pipe <= 3'd0;
    end else if (acc_issue) begin
      acc_pipe <= 3'b001;
      acc_bin  <= i_y;
    end else begin
      acc_pipe <= {acc_pipe[1:0], 1'b0};
      if (acc_pipe[1]) cnt_inc_r <= cnt_next;
    end
  end

  // ---------------- BSRAM #2: lut_bar_mem (256 x 12 SDPB = {bar4, map_v}) ----------------
  reg [11:0] lut_bar_mem [0:255];
  reg [11:0] lut_q;

  wire [7:0]  bar_dlt   = map_v - prev_map;
  wire [3:0]  bar4      = (bar_dlt >= 8'd15) ? 4'd15 : bar_dlt[3:0];
  wire        lut_we    = initing || ((state == S_WR) && !extra);
  wire [7:0]  lut_waddr = initing ? init_i : w_idx;
  wire [11:0] lut_wdata = initing ? 12'd0 : {bar4, map_v};
  wire [7:0]  lut_raddr = (mode == 4'd10) ? xc[8:1] : i_y;

  always @(posedge clk) begin
    if (lut_we) lut_bar_mem[lut_waddr] <= lut_wdata;
    lut_q <= lut_bar_mem[lut_raddr];
  end

  // ---------------- V-blank quiet timer & walk arithmetic ----------------
  reg [11:0] qdc;
  reg        vs_req;
  wire       walk_go = vs_req && qdc[11] && (state == S_IDLE) && (|pix_cnt);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      qdc    <= 12'd0;
      vs_req <= 1'b0;
    end else begin
      qdc <= i_de ? 12'd0 : ((qdc != 12'hfff) ? (qdc + 12'd1) : qdc);
      if (blank_start) vs_req <= 1'b1;
      else if (walk_go) vs_req <= 1'b0;
    end
  end

  wire [16:0] rd_cnt  = {1'b0, cnt_q};
  wire [16:0] cdf_nx  = cdf + rd_cnt;
  wire [24:0] num_map = {cdf, 8'd0} - {8'd0, cdf};  // cdf * 255 (< 2^24)

  wire [17:0] rem_nx = {dv_rem, dv_num[24]};
  wire        ge     = (rem_nx >= {2'd0, dv_div});
  wire [17:0] rem_su = ge ? (rem_nx - {2'd0, dv_div}) : rem_nx;

  reg [15:0] pk_cnt;
  wire       pk_take = (state == S_RD3) && (cnt_q > pk_cnt);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) pk_cnt <= 16'd0;
    else if (walk_go) pk_cnt <= 16'd0;
    else if (pk_take) pk_cnt <= cnt_q;
  end

  wire [7:0] q_hi     = dv_q[15:8];
  wire [7:0] mean_thr = 8'd255 - q_hi + {7'd0, ~dv_q[7]};

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state    <= S_IDLE;
      w_idx    <= 8'd0;
      cdf      <= 17'd0;
      pix_cnt  <= 16'd0;
      o_pk_bin <= 8'd0;
      o_pk_tog <= 1'b0;
      o_thr    <= 8'h80;
      map_sum  <= 17'd0;
      extra    <= 1'b0;
      dv_num   <= 25'd0;
      dv_q     <= 25'd0;
      dv_rem   <= 17'd0;
      dv_div   <= 16'd1;
      dv_i     <= 5'd0;
      map_v    <= 8'd0;
      prev_map <= 8'd0;
    end else case (state)
      S_IDLE: begin
        if (acc_we) pix_cnt <= pix_cnt + 16'd1;
        if (walk_go) begin
          state    <= S_RD;
          w_idx    <= 8'd0;
          cdf      <= 17'd0;
          prev_map <= 8'd0;
          extra    <= 1'b0;
          map_sum  <= 17'd0;
        end
      end
      S_RD:  state <= S_RD2;
      S_RD2: state <= S_RD3;
      S_RD3: begin
        cdf <= cdf_nx;
        if (pk_take) o_pk_bin <= w_idx;
        state <= S_LD;
      end
      S_LD: begin
        dv_rem <= 17'd0;
        dv_q   <= 25'd0;
        if (extra) begin
          dv_num <= {map_sum, 8'd0};
          dv_div <= 16'd255;
          dv_i   <= DIV_N;
        end else begin
          dv_num <= num_map;
          dv_div <= pix_cnt;  // walk_go guarantees pix_cnt != 0
          dv_i   <= DIV_N;
        end
        state <= S_DIV;
      end
      S_DIV: begin
        dv_num <= dv_num << 1;
        dv_rem <= rem_su[16:0];
        dv_q   <= {dv_q[23:0], ge};
        if (dv_i == 5'd0) begin
          map_v <= {dv_q[6:0], ge};
          state <= S_WR;
        end else begin
          dv_i <= dv_i - 5'd1;
        end
      end
      S_WR: begin
        if (!extra) begin
          map_sum  <= map_sum + {9'd0, map_v};
          prev_map <= map_v;
          if (w_idx != 8'd255) begin
            w_idx <= w_idx + 8'd1;
            state <= S_RD;
          end else begin
            extra <= 1'b1;
            state <= S_LD;
          end
        end else begin
          o_thr    <= mean_thr;
          extra    <= 1'b0;
          pix_cnt  <= 16'd0;
          o_pk_tog <= ~o_pk_tog;
          state    <= S_IDLE;
        end
      end
      default: state <= S_IDLE;
    endcase
  end

  // ---------------- Display readout (unconditional o_de prevents VFB frame stalls) ----------------
  reg       d1;
  reg       gutter_d1;
  reg [3:0] above_hi;
  wire [8:0] inv_ln = 9'd479 - ln;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      d1        <= 1'b0;
      gutter_d1 <= 1'b0;
      above_hi  <= 4'd0;
    end else begin
      d1 <= i_de;
      if (i_de) begin
        gutter_d1 <= xc[9];  // xc == 512..639 iff bit 9 is high
        above_hi  <= inv_ln[8:5];
      end
    end
  end

  wire [3:0] rd_bar  = lut_q[11:8];
  wire [7:0] rd_map  = lut_q[7:0];
  wire [15:0] g_hist = (!gutter_d1 && (above_hi < rd_bar)) ? 16'hffff : 16'h0000;
  wire [15:0] g_eq   = {rd_map[7:3], rd_map[7:3], 1'b0, rd_map[7:3]};
  wire        draw_hist = (mode == 4'd10);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      o_data <= 16'd0;
      o_de   <= 1'b0;
    end else begin
      o_de <= d1;
      if (d1) o_data <= draw_hist ? g_hist : g_eq;
    end
  end

endmodule
