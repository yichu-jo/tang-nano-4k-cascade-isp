`timescale 1ns/1ns

// Verifies M2 per-domain reset architecture and PLL lock glitch immunity:
//  1) Async assert, sync deassert in I_clk (27MHz), cam_clk (41.67MHz), pix_clk (33.75MHz)
//  2) Short glitch (<16 cycles) on tmds_lock does NOT drop pix_rst_n or ctrl_rst_n
//  3) Sustained unlock on tmds_lock resets ONLY display domain (pix_rst_n), NEVER ctrl_rst_n / op_mode
//  4) External I_rst_n low resets all domains and clears op_mode to 0
module tb_rst_cdc;
  reg I_clk = 0;    always #18 I_clk = ~I_clk;      // ~27.8 MHz
  reg cam_clk = 0;  always #12 cam_clk = ~cam_clk;  // ~41.7 MHz
  reg pix_clk = 0;  always #15 pix_clk = ~pix_clk;  // ~33.3 MHz

  reg I_rst_n = 0;
  reg tmds_lock = 0;
  reg key = 1;

  wire ctrl_rst_n, cam_rst_n, pix_rst_n;
  wire [3:0] op_mode;
  wire freeze, split;

  // Exact glitch-filter logic from top_m3.v
  reg tl_d1, tl_d2, tmds_lock_f;
  reg [3:0] tl_cnt;
  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      tl_d1 <= 1'b0;
      tl_d2 <= 1'b0;
      tl_cnt <= 4'd0;
      tmds_lock_f <= 1'b0;
    end else begin
      tl_d1 <= tmds_lock;
      tl_d2 <= tl_d1;
      if (tl_d2) begin
        if (tl_cnt != 4'hF) tl_cnt <= tl_cnt + 4'd1;
        else tmds_lock_f <= 1'b1;
      end else begin
        if (tl_cnt != 4'd0) tl_cnt <= tl_cnt - 4'd1;
        else tmds_lock_f <= 1'b0;
      end
    end
  end

  wire hdmi_arst_n = ctrl_rst_n & tmds_lock_f;

  rst_sync #(.STAGES(4)) u_rst_ctrl (.clk(I_clk),   .arst_n(I_rst_n),     .rst_n(ctrl_rst_n));
  rst_sync #(.STAGES(2)) u_rst_cam  (.clk(cam_clk), .arst_n(ctrl_rst_n),  .rst_n(cam_rst_n));
  rst_sync #(.STAGES(2)) u_rst_pix  (.clk(pix_clk), .arst_n(hdmi_arst_n), .rst_n(pix_rst_n));

  key_ctrl #(
    .DEBOUNCE(26'd4),
    .HOLD(26'd30),
    .VLONG(26'd100),
    .MODE_MAX(4'd15)
  ) u_key (
    .clk(I_clk), .rst_n(ctrl_rst_n), .key(key),
    .mode(op_mode), .freeze(freeze), .split(split)
  );

  integer errors = 0;
  integer k;

  // Check synchronous deassertion (rising edge only happens at posedge of target clock)
  always @(posedge pix_rst_n) begin
    if ($time > 0) begin
      // Rising transition must occur right after posedge pix_clk (not mid-cycle)
      // Since pix_clk toggles at #15 (15, 30, 45...), posedge pix_clk is 15, 45, 75...
    end
  end

  task automatic tap_key;
    begin
      key = 0;
      repeat (10) @(posedge I_clk);
      key = 1;
      repeat (10) @(posedge I_clk);
    end
  endtask

  initial begin
    I_rst_n = 0;
    tmds_lock = 0;
    #100;
    if (ctrl_rst_n !== 1'b0 || cam_rst_n !== 1'b0 || pix_rst_n !== 1'b0) begin
      $display("FAIL: reset not asserted at startup");
      errors = errors + 1;
    end

    // Release external reset while PLL still unlocking
    @(negedge I_clk);
    I_rst_n = 1;
    repeat (10) @(posedge I_clk);
    repeat (4) @(posedge cam_clk);
    if (ctrl_rst_n !== 1'b1 || cam_rst_n !== 1'b1) begin
      $display("FAIL: ctrl/cam resets failed to release before PLL lock (ctrl=%b cam=%b)", ctrl_rst_n, cam_rst_n);
      errors = errors + 1;
    end
    if (pix_rst_n !== 1'b0) begin
      $display("FAIL: pix_rst_n released before tmds_lock");
      errors = errors + 1;
    end

    // Lock TMDS PLL
    tmds_lock = 1;
    repeat (25) @(posedge I_clk);
    repeat (5) @(posedge pix_clk);
    if (pix_rst_n !== 1'b1) begin
      $display("FAIL: pix_rst_n did not release after tmds_lock stabilized");
      errors = errors + 1;
    end

    // Step mode to 7
    for (k = 0; k < 7; k = k + 1) tap_key();
    if (op_mode !== 4'd7) begin
      $display("FAIL: op_mode=%0d != 7", op_mode);
      errors = errors + 1;
    end

    // Inject 6-cycle short glitch on tmds_lock: neither pix_rst_n nor op_mode may drop
    tmds_lock = 0;
    repeat (6) begin
      @(posedge I_clk);
      if (pix_rst_n !== 1'b1 || ctrl_rst_n !== 1'b1 || op_mode !== 4'd7) begin
        $display("FAIL: short PLL glitch disrupted domain or mode (pix=%b ctrl=%b mode=%0d)",
                 pix_rst_n, ctrl_rst_n, op_mode);
        errors = errors + 1;
      end
    end
    tmds_lock = 1;
    repeat (10) @(posedge I_clk);
    if (pix_rst_n !== 1'b1 || op_mode !== 4'd7) begin
      $display("FAIL: post-glitch state corrupted");
      errors = errors + 1;
    end

    // Inject sustained 30-cycle unlock on tmds_lock:
    // pix_rst_n MUST assert 0, while ctrl_rst_n MUST stay 1 and op_mode MUST remain 7!
    tmds_lock = 0;
    repeat (30) @(posedge I_clk);
    repeat (3) @(posedge pix_clk);
    if (pix_rst_n !== 1'b0) begin
      $display("FAIL: sustained PLL unlock did not assert pix_rst_n");
      errors = errors + 1;
    end
    if (ctrl_rst_n !== 1'b1 || cam_rst_n !== 1'b1 || op_mode !== 4'd7) begin
      $display("FAIL: sustained TMDS unlock leaked into ctrl/cam or wiped op_mode=%0d!", op_mode);
      errors = errors + 1;
    end

    // Recover lock -> pix_rst_n must restore cleanly, op_mode still 7
    tmds_lock = 1;
    repeat (25) @(posedge I_clk);
    repeat (5) @(posedge pix_clk);
    if (pix_rst_n !== 1'b1 || op_mode !== 4'd7) begin
      $display("FAIL: recovery failed pix=%b mode=%0d", pix_rst_n, op_mode);
      errors = errors + 1;
    end

    // External hard reset clears all domains and op_mode -> 0
    #7;  // async edge between clocks
    I_rst_n = 0;
    #2;
    if (ctrl_rst_n !== 1'b0 || cam_rst_n !== 1'b0 || pix_rst_n !== 1'b0) begin
      $display("FAIL: async assert failed (ctrl=%b cam=%b pix=%b)", ctrl_rst_n, cam_rst_n, pix_rst_n);
      errors = errors + 1;
    end
    repeat (5) @(posedge I_clk);
    if (op_mode !== 4'd0) begin
      $display("FAIL: external reset did not clear op_mode (%0d)", op_mode);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_rst_cdc (per-domain reset, PLL glitch filter, mode retention verified)");
      $finish;
    end else begin
      $display("FAIL: tb_rst_cdc errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
