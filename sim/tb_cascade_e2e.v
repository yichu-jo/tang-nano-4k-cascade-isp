// End-to-end testbench for isp_cascade_subsys + dual_key_ctrl:
// Verifies cascaded pipelines (P2 Median->07 Sobel, P3 Erode->08 Dilate Opening, P2 Median->01 Gray),
// VSYNC-latched tear-free mode switching, and KEY1/KEY2 dual-button control + soft reset.
`timescale 1ns/1ns

module tb_cascade_e2e;
  reg clk = 0;
  always #12 clk = ~clk;

  reg sys_clk = 0;
  always #18 sys_clk = ~sys_clk;

  reg por_rst_n = 0;
  reg key1 = 1'b1;
  reg key2 = 1'b1;
  wire [1:0] pre_mode_key;
  wire soft_rst;
  wire [3:0] mode_key;
  wire freeze_key, split_key;

  dual_key_ctrl #(
    .TICK_CLKS(19'd4),
    .HOLD_TICKS(8'd10),
    .VLONG_TICKS(8'd25)
  ) u_dkey (
    .clk(sys_clk),
    .por_rst_n(por_rst_n),
    .key1(key1),
    .key2(key2),
    .pre_mode(pre_mode_key),
    .soft_rst(soft_rst),
    .mode(mode_key),
    .freeze(freeze_key),
    .split(split_key)
  );

  reg rst_n = 0;
  reg [3:0] op_mode_async = 4'd0;
  reg [1:0] pre_mode_async = 2'd0;
  reg split_async = 1'b0;
  reg [15:0] vfb_data = 16'd0;
  reg vfb_de = 1'b0;
  reg line_href = 1'b0;
  reg frame_vsync = 1'b0;

  wire [15:0] fb_wdata;
  wire fb_wde;
  wire [7:0] pk_bin, thr_now;
  wire pk_tog;

  isp_cascade_subsys dut (
    .clk(clk),
    .rst_n(rst_n),
    .op_mode_async(op_mode_async),
    .pre_mode_async(pre_mode_async),
    .split_async(split_async),
    .vfb_data(vfb_data),
    .vfb_de(vfb_de),
    .line_href(line_href),
    .frame_vsync(frame_vsync),
    .fb_wdata(fb_wdata),
    .fb_wde(fb_wde),
    .pk_bin(pk_bin),
    .pk_tog(pk_tog),
    .thr_now(thr_now)
  );

  integer mode_arg = 7, pre_arg = 2, sp_arg = 0, lines_arg = 24;
  reg [1023:0] in_path, out_path;
  integer fd_in, fd_out, r, idx, y, x;
  reg [15:0] frame_mem [0:640*64-1];
  integer out_cnt = 0;
  integer errors = 0;

  always @(posedge clk) begin
    if (rst_n && fb_wde) begin
      if (^fb_wdata === 1'bx) begin
        $display("FAIL: X-propagation on isp_cascade_subsys fb_wdata at %0d", out_cnt);
        $fatal(1);
      end
      $fwrite(fd_out, "%04x\n", fb_wdata);
      out_cnt = out_cnt + 1;
    end
  end

  initial begin
    if (!$value$plusargs("MODE=%d", mode_arg))   mode_arg = 7;
    if (!$value$plusargs("PRE=%d", pre_arg))     pre_arg = 2;
    if (!$value$plusargs("SPLIT=%d", sp_arg))    sp_arg = 0;
    if (!$value$plusargs("LINES=%d", lines_arg)) lines_arg = 24;
    if (!$value$plusargs("IN_HEX=%s", in_path))  in_path  = "sim/build/casc_in.hex";
    if (!$value$plusargs("OUT_HEX=%s", out_path)) out_path = "sim/build/casc_out.hex";

    // 1. Test dual_key_ctrl KEY1 short taps (0->1->2->3->0), KEY2 tap/hold/vlong, and KEY1 long reset
    por_rst_n = 0;
    repeat (4) @(posedge sys_clk);
    por_rst_n = 1;
    repeat (8) @(posedge sys_clk);

    for (idx = 1; idx <= 4; idx = idx + 1) begin
      key1 = 1'b0;
      repeat (20) @(posedge sys_clk);
      key1 = 1'b1;
      repeat (20) @(posedge sys_clk);
      if (pre_mode_key !== idx[1:0] || soft_rst !== 1'b0) begin
        $display("FAIL: dual_key key1 tap %0d gave pre_mode=%0d soft_rst=%b", idx, pre_mode_key, soft_rst);
        errors = errors + 1;
      end
    end
    // Tap KEY1 -> pre_mode=1; KEY2 tap -> mode=1, hold -> freeze=1, vlong -> split=1
    key1 = 1'b0; repeat (20) @(posedge sys_clk); key1 = 1'b1; repeat (20) @(posedge sys_clk);
    key2 = 1'b0; repeat (20) @(posedge sys_clk); key2 = 1'b1; repeat (20) @(posedge sys_clk);
    key2 = 1'b0; repeat (64) @(posedge sys_clk); key2 = 1'b1; repeat (20) @(posedge sys_clk);
    key2 = 1'b0; repeat (125) @(posedge sys_clk); key2 = 1'b1; repeat (20) @(posedge sys_clk);
    if (pre_mode_key !== 2'd1 || mode_key !== 4'd1 || freeze_key !== 1'b1 || split_key !== 1'b1) begin
      $display("FAIL: dual_key state pre=%0d mode=%0d freeze=%b split=%b",
               pre_mode_key, mode_key, freeze_key, split_key);
      errors = errors + 1;
    end
    // Long KEY1 hold (>= 25 ticks = 100+8 clks) asserts soft_rst and clears KEY1 + KEY2 states
    key1 = 1'b0; repeat (130) @(posedge sys_clk);
    if (soft_rst !== 1'b1 || pre_mode_key !== 2'd0 || mode_key !== 4'd0 || freeze_key !== 1'b0 || split_key !== 1'b0) begin
      $display("FAIL: dual_key long reset failed soft_rst=%b pre=%0d mode=%0d frz=%b spl=%b",
               soft_rst, pre_mode_key, mode_key, freeze_key, split_key);
      errors = errors + 1;
    end
    key1 = 1'b1;
    repeat (20) @(posedge sys_clk);
    if (soft_rst !== 1'b0) begin
      $display("FAIL: soft_rst stayed high after key1 release");
      errors = errors + 1;
    end

    // 2. Test isp_cascade_subsys
    fd_in = $fopen(in_path, "r");
    fd_out = $fopen(out_path, "w");
    for (idx = 0; idx < lines_arg * 640; idx = idx + 1) begin
      r = $fscanf(fd_in, "%h\n", frame_mem[idx]);
      if (r != 1) $fatal(1);
    end
    $fclose(fd_in);

    op_mode_async  = mode_arg[3:0];
    pre_mode_async = pre_arg[1:0];
    split_async    = sp_arg[0];

    rst_n = 0;
    repeat (4) @(posedge clk);
    rst_n = 1;
    repeat (270) @(posedge clk);

    // Frame start VSYNC latches mode_cam/pre_cam cleanly
    for (idx = 0; idx < 4; idx = idx + 1) begin
      frame_vsync <= 1'b1;
      @(posedge clk);
    end
    for (idx = 0; idx < 4; idx = idx + 1) begin
      frame_vsync <= 1'b0;
      @(posedge clk);
    end

    for (y = 0; y < lines_arg; y = y + 1) begin
      // Mid-frame async mode glitch must NOT tear the active frame!
      if (y == 3) op_mode_async = 4'd3;
      for (x = 0; x < 640; x = x + 1) begin
        line_href <= 1'b1;
        vfb_data  <= frame_mem[y * 640 + x];
        vfb_de    <= 1'b1;
        @(posedge clk);
        vfb_de    <= 1'b0;
        @(posedge clk);
      end
      line_href <= 1'b0;
      vfb_data  <= 16'd0;
      repeat (16) @(posedge clk);
    end
    repeat (20) @(posedge clk);

    $fclose(fd_out);
    if (out_cnt !== lines_arg * 640) begin
      $display("FAIL: tb_cascade_e2e out_cnt=%0d != %0d", out_cnt, lines_arg * 640);
      errors = errors + 1;
    end
    if (errors != 0) $fatal(1);
    $display("PASS: tb_cascade_e2e mode=%0d pre=%0d split=%0d words=%0d (tear-free, X-clean)",
             mode_arg, pre_arg, sp_arg, out_cnt);
    $finish;
  end
endmodule
