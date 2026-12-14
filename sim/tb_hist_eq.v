`timescale 1ns/1ns

module tb_hist_eq;
  reg clk = 0;
  always #12 clk = ~clk;

  reg rst_n = 0;
  reg [3:0] mode = 4'd11;
  reg [15:0] i_data = 16'd0;
  reg i_de = 1'b0;
  reg i_vsync = 1'b0;

  wire [7:0] y_shared;
  wire [15:0] o_data;
  wire o_de;
  wire [7:0] o_pk_bin, o_thr;
  wire o_pk_tog;

  rgb2gray u_gray (.i_data(i_data), .o_y(y_shared));

  hist_eq dut (
    .clk(clk), .rst_n(rst_n), .mode(mode),
    .i_y(y_shared), .i_de(i_de), .i_vsync(i_vsync),
    .o_data(o_data), .o_de(o_de),
    .o_pk_bin(o_pk_bin), .o_pk_tog(o_pk_tog), .o_thr(o_thr)
  );

  integer lines_arg = 32;
  reg [1023:0] in_path, out_bar_path, out_eq_path;
  integer fd_in, fd_bar, fd_eq, r, idx;
  reg [15:0] frame_mem [0:640*64-1];
  integer total_words, y, x;
  integer cap_mode = 0;  // 0=none, 1=bar, 2=eq
  integer bar_cnt = 0, eq_cnt = 0;
  reg prev_tog;
  integer tog_flips = 0;
  reg [7:0] walk1_pk, walk1_thr, walk2_pk, walk2_thr;

  always @(posedge clk) begin
    if (rst_n) begin
      if (o_pk_tog !== prev_tog) begin
        tog_flips = tog_flips + 1;
        prev_tog <= o_pk_tog;
      end
      if (o_de) begin
        if (cap_mode == 1) begin
          if (^o_data === 1'bx) begin
            $display("FAIL: X detected on Mode 10 o_data at %0d", bar_cnt);
            $fatal(1);
          end
          $fwrite(fd_bar, "%04x\n", o_data);
          bar_cnt = bar_cnt + 1;
        end else if (cap_mode == 2) begin
          if (^o_data === 1'bx) begin
            $display("FAIL: X detected on Mode 11 o_data at %0d", eq_cnt);
            $fatal(1);
          end
          $fwrite(fd_eq, "%04x\n", o_data);
          eq_cnt = eq_cnt + 1;
        end
      end
    end
  end

  task automatic drive_frame(input [3:0] m);
    begin
      mode <= m;
      i_vsync <= 1'b1;
      repeat (6) @(posedge clk);
      for (y = 0; y < lines_arg; y = y + 1) begin
        for (x = 0; x < 640; x = x + 1) begin
          i_data <= frame_mem[y * 640 + x];
          i_de   <= 1'b1;
          @(posedge clk);
          i_de   <= 1'b0;
          @(posedge clk);
        end
        i_data <= 16'd0;
        repeat (16) @(posedge clk);
      end
      i_vsync <= 1'b0;
      repeat (10) @(posedge clk);
    end
  endtask

  task automatic wait_blank_walk(input integer exp_flip_total);
    integer k;
    begin
      for (k = 0; k < 16000; k = k + 1) @(posedge clk);
      if (tog_flips !== exp_flip_total) begin
        $display("FAIL: walk did not complete cleanly (tog_flips=%0d != %0d)", tog_flips, exp_flip_total);
        $fatal(1);
      end
    end
  endtask

  initial begin
    if (!$value$plusargs("LINES=%d", lines_arg))          lines_arg = 32;
    if (!$value$plusargs("IN_HEX=%s", in_path))           in_path = "sim/build/hist_in.hex";
    if (!$value$plusargs("OUT_BAR_HEX=%s", out_bar_path)) out_bar_path = "sim/build/hist_bar.hex";
    if (!$value$plusargs("OUT_EQ_HEX=%s", out_eq_path))   out_eq_path = "sim/build/hist_eq.hex";

    // No register pre-initialization: M2 RTL resets bar_hold, map_addr, xc_s, own_d* cleanly.

    fd_in = $fopen(in_path, "r");
    if (fd_in == 0) begin
      $display("FAIL: cannot open %0s", in_path);
      $fatal(1);
    end
    total_words = lines_arg * 640;
    for (idx = 0; idx < total_words; idx = idx + 1) begin
      r = $fscanf(fd_in, "%h\n", frame_mem[idx]);
      if (r != 1) begin
        $display("FAIL: short hist input at %0d", idx);
        $fatal(1);
      end
    end
    $fclose(fd_in);

    fd_bar = $fopen(out_bar_path, "w");
    fd_eq  = $fopen(out_eq_path, "w");

    rst_n = 0;
    prev_tog = 1'b0;
    repeat (4) @(posedge clk);
    rst_n = 1;
    repeat (270) @(posedge clk);

    cap_mode = 0;
    drive_frame(4'd11);
    wait_blank_walk(1);
    walk1_pk  = o_pk_bin;
    walk1_thr = o_thr;
    if ((^walk1_pk === 1'bx) || (^walk1_thr === 1'bx)) begin
      $display("FAIL: X on walk1 pk_bin/thr");
      $fatal(1);
    end

    cap_mode = 1;
    drive_frame(4'd10);
    repeat (8) @(posedge clk);
    cap_mode = 0;
    wait_blank_walk(2);
    walk2_pk  = o_pk_bin;
    walk2_thr = o_thr;

    if (walk1_pk !== walk2_pk || walk1_thr !== walk2_thr) begin
      $display("FAIL: walk1 (%0d, %0d) != walk2 (%0d, %0d) -> stale count leakage!",
               walk1_pk, walk1_thr, walk2_pk, walk2_thr);
      $fatal(1);
    end

    cap_mode = 2;
    drive_frame(4'd11);
    repeat (8) @(posedge clk);
    cap_mode = 0;

    // Also verify OV5640-style VSYNC pulse polarity (high during short pulse, 0 during active video)
    wait_blank_walk(3);
    i_vsync <= 1'b1;
    repeat (200) @(posedge clk);
    i_vsync <= 1'b0;
    repeat (200) @(posedge clk);
    for (y = 0; y < lines_arg; y = y + 1) begin
      for (x = 0; x < 640; x = x + 1) begin
        i_data <= frame_mem[y * 640 + x];
        i_de   <= 1'b1;
        @(posedge clk);
        i_de   <= 1'b0;
        @(posedge clk);
      end
      i_data <= 16'd0;
      repeat (16) @(posedge clk);
    end
    wait_blank_walk(4);
    if (o_pk_bin !== walk1_pk || o_thr !== walk1_thr) begin
      $display("FAIL: OV5640 VSYNC pulse frame mismatch (%0d,%0d) != (%0d,%0d)",
               o_pk_bin, o_thr, walk1_pk, walk1_thr);
      $fatal(1);
    end

    $fclose(fd_bar);
    $fclose(fd_eq);

    if (bar_cnt !== total_words || eq_cnt !== total_words) begin
      $display("FAIL: bar_cnt=%0d eq_cnt=%0d expected=%0d", bar_cnt, eq_cnt, total_words);
      $fatal(1);
    end

    $display("PASS: tb_hist_eq PK_BIN=%0d THR=%0d words=%0d (X-clean)", walk1_pk, walk1_thr, total_words);
    $finish;
  end
endmodule
