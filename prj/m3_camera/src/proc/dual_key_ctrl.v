// Unified dual-button controller sharing a single 10ms tick prescaler for Tang Nano 4K KEY1 & KEY2.
// Cuts two independent 26-bit debounce/hold counter pairs down to one 19-bit prescaler + two
// 8-bit tick counters (~140 LUTs saved).
//
//   KEY1 (Pin 14, active-low, runs on por_rst_n):
//     - Short press (< VLONG_TICKS = 2.4s) on release : cycle Stage-1 pre_mode 0->1->2->3->0
//     - Long hold (>= VLONG_TICKS = 2.4s) while held    : assert soft_rst (resets KEY2 & system)
//   KEY2 (Pin 15, active-low):
//     - Tap (< 0.6s) on release                         : cycle mode 0..11,13..15->0
//     - Hold (0.6s..2.4s) on release                    : toggle freeze
//     - Long hold (>= 2.4s) on release                  : toggle split
`timescale 1ns / 1ns

module dual_key_ctrl #(
    parameter [18:0] TICK_CLKS   = 19'd270_000,  // 10ms @ 27MHz
    parameter [7:0]  HOLD_TICKS  = 8'd60,       // 600ms
    parameter [7:0]  VLONG_TICKS = 8'd240,      // 2.4s
    parameter [3:0]  MODE_MAX    = 4'd15
) (
    input wire       clk,
    input wire       por_rst_n,
    input wire       key1,      // Pin 14 (active low)
    input wire       key2,      // Pin 15 (active low)

    output reg [1:0] pre_mode,
    output reg       soft_rst,
    output reg [3:0] mode,
    output reg       freeze,
    output reg       split
);

  reg [18:0] tick_cnt;
  wire       tick_10ms = (tick_cnt == TICK_CLKS - 19'd1);

  always @(posedge clk or negedge por_rst_n) begin
    if (!por_rst_n) tick_cnt <= 19'd0;
    else tick_cnt <= tick_10ms ? 19'd0 : (tick_cnt + 19'd1);
  end

  // Two-FF input sync + 10ms sampled debounce (two matching 10ms samples = 10..20ms)
  reg k1_d1, k1_d2, k1_s, k1_pr;
  reg k2_d1, k2_d2, k2_s, k2_pr;
  reg [7:0] k1_hold, k2_hold;

  always @(posedge clk or negedge por_rst_n) begin
    if (!por_rst_n) begin
      k1_d1 <= 1'b1; k1_d2 <= 1'b1; k1_s <= 1'b1; k1_pr <= 1'b0;
      k2_d1 <= 1'b1; k2_d2 <= 1'b1; k2_s <= 1'b1; k2_pr <= 1'b0;
      k1_hold  <= 8'd0;
      k2_hold  <= 8'd0;
      pre_mode <= 2'd0;
      soft_rst <= 1'b0;
      mode     <= 4'd0;
      freeze   <= 1'b0;
      split    <= 1'b0;
    end else begin
      k1_d1 <= key1; k1_d2 <= k1_d1;
      k2_d1 <= key2; k2_d2 <= k2_d1;

      if (tick_10ms) begin
        k1_s <= ~k1_d2;
        k2_s <= ~k2_d2;

        // KEY1 handling (runs directly on por_rst_n)
        if (k1_s == ~k1_d2) begin
          if (k1_s != k1_pr) begin
            k1_pr <= k1_s;
            if (k1_s) begin
              k1_hold  <= 8'd0;
              soft_rst <= 1'b0;
            end else begin
              soft_rst <= 1'b0;
              if (k1_hold < VLONG_TICKS) pre_mode <= pre_mode + 2'd1;
            end
          end else if (k1_pr) begin
            if (k1_hold < VLONG_TICKS) k1_hold <= k1_hold + 8'd1;
            else begin
              soft_rst <= 1'b1;
              pre_mode <= 2'd0;
            end
          end else begin
            soft_rst <= 1'b0;
          end
        end

        // KEY2 handling (clears synchronously on soft_rst)
        if (soft_rst) begin
          mode    <= 4'd0;
          freeze  <= 1'b0;
          split   <= 1'b0;
          k2_pr   <= 1'b0;
          k2_hold <= 8'd0;
        end else if (k2_s == ~k2_d2) begin
          if (k2_s != k2_pr) begin
            k2_pr <= k2_s;
            if (k2_s) begin
              k2_hold <= 8'd0;
            end else if (k2_hold < HOLD_TICKS) begin
              mode <= (mode == MODE_MAX) ? 4'd0 : (mode == 4'd11) ? 4'd13 : (mode + 4'd1);
            end else if (k2_hold < VLONG_TICKS) begin
              freeze <= ~freeze;
            end else begin
              split <= ~split;
            end
          end else if (k2_pr && (k2_hold != 8'hFF)) begin
            k2_hold <= k2_hold + 8'd1;
          end
        end
      end
    end
  end

endmodule
