`timescale 1ns/1ns

module tb_key_ctrl;
  reg clk = 0;
  always #10 clk = ~clk;

  reg rst_n = 0;
  reg key = 1;  // active low
  wire [3:0] mode;
  wire freeze, split;

  key_ctrl #(
    .DEBOUNCE(26'd8),
    .HOLD(26'd50),
    .VLONG(26'd200),
    .MODE_MAX(4'd15)
  ) dut (
    .clk(clk), .rst_n(rst_n), .key(key),
    .mode(mode), .freeze(freeze), .split(split)
  );

  integer errors = 0;
  integer step;
  reg [3:0] exp_modes [0:14];

  task automatic press_for(input integer clocks);
    begin
      key = 0;
      repeat (clocks) @(posedge clk);
      key = 1;
      repeat (16) @(posedge clk);
    end
  endtask

  initial begin
    exp_modes[0]  = 4'd1;
    exp_modes[1]  = 4'd2;
    exp_modes[2]  = 4'd3;
    exp_modes[3]  = 4'd4;
    exp_modes[4]  = 4'd5;
    exp_modes[5]  = 4'd6;
    exp_modes[6]  = 4'd7;
    exp_modes[7]  = 4'd8;
    exp_modes[8]  = 4'd9;
    exp_modes[9]  = 4'd10;
    exp_modes[10] = 4'd11;
    exp_modes[11] = 4'd13;  // retired mode 12 must be skipped
    exp_modes[12] = 4'd14;
    exp_modes[13] = 4'd15;
    exp_modes[14] = 4'd0;

    rst_n = 0;
    repeat (4) @(posedge clk);
    rst_n = 1;
    repeat (4) @(posedge clk);

    // 1. Contact bounce (< DEBOUNCE=8) must be ignored
    key = 0; repeat (4) @(posedge clk);
    key = 1; repeat (12) @(posedge clk);
    if (mode !== 4'd0 || freeze !== 1'b0 || split !== 1'b0) begin
      $display("FAIL: bounce triggered state change");
      errors = errors + 1;
    end

    // 2. 15 taps verify full sequence 0->1..11->13->14->15->0
    for (step = 0; step < 15; step = step + 1) begin
      press_for(20);
      if (mode !== exp_modes[step]) begin
        $display("FAIL: tap %0d mode=%0d != exp %0d", step, mode, exp_modes[step]);
        errors = errors + 1;
      end
    end

    // 3. Medium hold (>=50, <200) must NOT change freeze while held, only on release
    key = 0;
    repeat (100) @(posedge clk);
    if (freeze !== 1'b0) begin
      $display("FAIL: freeze changed before key release");
      errors = errors + 1;
    end
    key = 1;
    repeat (16) @(posedge clk);
    if (freeze !== 1'b1 || mode !== 4'd0 || split !== 1'b0) begin
      $display("FAIL: medium hold failed (freeze=%b mode=%0d split=%b)", freeze, mode, split);
      errors = errors + 1;
    end

    // 4. Long hold (>=200) must toggle split on release without touching freeze/mode
    key = 0;
    repeat (250) @(posedge clk);
    if (split !== 1'b0) begin
      $display("FAIL: split changed before key release");
      errors = errors + 1;
    end
    key = 1;
    repeat (16) @(posedge clk);
    if (split !== 1'b1 || freeze !== 1'b1 || mode !== 4'd0) begin
      $display("FAIL: long hold failed (split=%b freeze=%b mode=%0d)", split, freeze, mode);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_key_ctrl (bounce, 15-mode skip-12 ring, freeze, split verified)");
      $finish;
    end else begin
      $display("FAIL: tb_key_ctrl errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
