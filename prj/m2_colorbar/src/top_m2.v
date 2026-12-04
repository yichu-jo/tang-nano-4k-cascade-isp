// M2: test pattern -> HDMI, with two build-time unknowns resolved at runtime:
//   * O_led tells us whether the pixel domain really runs (CLKDIV / timing generator).
//   * KEY2 cycles 4 timing/polarity variants so the display can tell us which one it accepts.
module top_m2 (
    input  wire       I_clk,        // 27MHz oscillator, pin 45
    input  wire       I_rst_n,      // KEY1,             pin 14
    input  wire       I_key_mode,   // KEY2,             pin 15
    output wire       O_led,        // LED,              pin 10
    output wire       O_tmds_clk_p,
    output wire       O_tmds_clk_n,
    output wire [2:0] O_tmds_data_p,
    output wire [2:0] O_tmds_data_n
);

// pixel clock = 168.75MHz / 5 = 33.75MHz
// variant: {htotal, hsync, hbporch, vtotal, vsync, vbporch, pol}  -> frame rate
//   0: 1050 x 535 = 60.08Hz, positive syncs, colour bars
//   1: 1056 x 530 = 60.65Hz, positive syncs, red grid
//   2: 1050 x 535 = 60.08Hz, negative syncs, grey ramp
//   3: 1024 x 540 = 61.04Hz, positive syncs, solid green
wire [11:0] H_TOTAL  = mode == 2'd1 ? 12'd1056 : mode == 2'd3 ? 12'd1024 : 12'd1050;
wire [11:0] H_SYNC   = mode == 2'd1 ? 12'd128  : 12'd40;
wire [11:0] H_BPORCH = 12'd88;
wire [11:0] V_TOTAL  = mode == 2'd1 ? 12'd530  : mode == 2'd3 ? 12'd540 : 12'd535;
wire [11:0] V_SYNC   = mode == 2'd1 ? 12'd3    : 12'd5;
wire [11:0] V_BPORCH = mode == 2'd1 ? 12'd42   : mode == 2'd3 ? 12'd30 : 12'd23;
wire        POL      = mode == 2'd2 ? 1'b0 : 1'b1;

wire serial_clk;   // 168.75MHz
wire pix_clk;      // 33.75MHz
wire xclk_cam;     // 21.09MHz, unused until M3
wire pll_lock;

// ---------------- reset: PLL lock + external key, released synchronously ----------------
wire rst_n;
reg  [3:0] lock_cnt;
always @(posedge I_clk or negedge (I_rst_n & pll_lock))
    if (!(I_rst_n & pll_lock)) lock_cnt <= 4'd0;
    else                       lock_cnt <= {lock_cnt[2:0], 1'b1};
assign rst_n = &lock_cnt;

// ---------------- mode key: 39ms debounce, one step per press edge ----------------
reg [19:0] mode_key_d;
reg [19:0] dbn_cnt;
reg        key_stable, key_stable_d;
wire       key_press = ~key_stable & key_stable_d;   // active-low key, high->low = press

always @(posedge I_clk or negedge rst_n)
    if (!rst_n) begin
        mode_key_d   <= 20'd0;
        dbn_cnt      <= 20'd0;
        key_stable   <= 1'b1;
        key_stable_d <= 1'b1;
    end else begin
        mode_key_d <= I_key_mode;
        if (I_key_mode == mode_key_d) begin
            if (dbn_cnt == 20'hFFFFF) key_stable <= I_key_mode;
            else                      dbn_cnt    <= dbn_cnt + 20'd1;
        end else dbn_cnt <= 20'd0;
        key_stable_d <= key_stable;
    end

reg [1:0] mode;
always @(posedge I_clk or negedge rst_n)
    if (!rst_n)   mode <= 2'd0;
    else if (key_press) mode <= mode + 2'd1;

// ---------------- pattern generator ----------------
wire        tp_de, tp_hs, tp_vs;
wire [7:0]  tp_r, tp_g, tp_b;

testpattern u_tp (
    .I_pxl_clk  (pix_clk),
    .I_rst_n    (rst_n),
    .I_mode     ({1'b0, mode}),
    .I_single_r (8'd0),
    .I_single_g (8'd255),
    .I_single_b (8'd0),
    .I_h_total  (H_TOTAL),
    .I_h_sync   (H_SYNC),
    .I_h_bporch (H_BPORCH),
    .I_h_res    (12'd800),
    .I_v_total  (V_TOTAL),
    .I_v_sync   (V_SYNC),
    .I_v_bporch (V_BPORCH),
    .I_v_res    (12'd480),
    .I_hs_pol   (POL),
    .I_vs_pol   (POL),
    .O_de       (tp_de),
    .O_hs       (tp_hs),
    .O_vs       (tp_vs),
    .O_data_r   (tp_r),
    .O_data_g   (tp_g),
    .O_data_b   (tp_b)
);

// ---------------- is the pixel domain actually producing frames? ----------------
// One toggle per vsync in the pixel domain, watched by a free-running 27MHz counter.
wire frames_alive;

reg vs_d, fr_tog;
always @(posedge pix_clk or negedge rst_n)
    if (!rst_n) begin
        vs_d   <= 1'b0;
        fr_tog <= 1'b0;
    end else begin
        vs_d <= tp_vs;
        if (tp_vs & ~vs_d) fr_tog <= ~fr_tog;
    end

reg fr_d, frames_alive_q;
reg [23:0] fr_timeout;
always @(posedge I_clk or negedge rst_n)
    if (!rst_n) begin
        fr_d            <= 1'b0;
        frames_alive_q  <= 1'b0;
        fr_timeout      <= 24'd0;
    end else begin
        fr_d <= fr_tog;
        if (fr_tog ^ fr_d) begin
            frames_alive_q <= 1'b1;
            fr_timeout     <= 24'd0;
        end else if (fr_timeout == 24'hFFFFFF) begin
            frames_alive_q <= 1'b0;
            fr_timeout     <= 24'd0;
        end else fr_timeout <= fr_timeout + 24'd1;
    end
assign frames_alive = frames_alive_q;

// LED: off = PLL unlocked, solid = locked but no frames, ~0.8Hz blink = frames running
reg [24:0] blink;
always @(posedge I_clk or negedge rst_n)
    if (!rst_n) blink <= 25'd0;
    else        blink <= blink + 25'd1;
assign O_led = ~pll_lock ? 1'b0 : (frames_alive ? blink[24] : 1'b1);

// ---------------- TMDS clock chain ----------------
pll_tmds u_pll (
    .clkout  (serial_clk),
    .clkoutd (xclk_cam),
    .lock    (pll_lock),
    .clkin   (I_clk)
);

Gowin_CLKDIV u_clkdiv (
    .clkout (pix_clk),
    .hclkin (serial_clk),
    .resetn (rst_n)
);

DVI_TX_Top u_dvi (
    .I_rst_n       (rst_n),
    .I_serial_clk  (serial_clk),
    .I_rgb_clk     (pix_clk),
    .I_rgb_vs      (tp_vs),
    .I_rgb_hs      (tp_hs),
    .I_rgb_de      (tp_de),
    .I_rgb_r       (tp_r),
    .I_rgb_g       (tp_g),
    .I_rgb_b       (tp_b),
    .O_tmds_clk_p  (O_tmds_clk_p),
    .O_tmds_clk_n  (O_tmds_clk_n),
    .O_tmds_data_p (O_tmds_data_p),
    .O_tmds_data_n (O_tmds_data_n)
);

endmodule
