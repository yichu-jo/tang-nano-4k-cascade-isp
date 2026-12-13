`timescale 1ns/1ns

module tb_win3x3;
  reg clk = 0;
  always #12 clk = ~clk;

  reg rst_n = 0;
  reg [3:0] mode = 4'd5;
  reg split = 1'b0;
  reg [7:0] thr = 8'h80;
  reg [15:0] i_data = 16'd0;
  reg i_de = 1'b0;
  reg i_href = 1'b0;
  reg i_vsync = 1'b0;
  wire [7:0] y_shared;
  wire [15:0] o_data;
  wire o_de;

  rgb2gray u_gray (.i_data(i_data), .o_y(y_shared));

  win3x3 dut (
    .clk(clk), .rst_n(rst_n), .mode(mode), .split(split),
    .i_thr(thr), .i_y(y_shared), .i_de(i_de), .i_href(i_href), .i_vsync(i_vsync),
    .o_data(o_data), .o_de(o_de)
  );

  integer m_arg = 5, sp_arg = 0, thr_arg = 128, lines_arg = 24;
  reg [1023:0] in_path, out_path;
  integer fd_in, fd_out, r, idx;
  reg [15:0] frame_mem [0:640*64-1];
  integer total_words, out_cnt = 0;
  integer y, x;

  always @(posedge clk) begin
    if (rst_n && o_de) begin
      if (^o_data === 1'bx) begin
        $display("FAIL: X-propagation detected on o_data at output word %0d", out_cnt);
        $fatal(1);
      end
      $fwrite(fd_out, "%04x\n", o_data);
      out_cnt = out_cnt + 1;
    end
  end

  initial begin
    if (!$value$plusargs("MODE=%d", m_arg))     m_arg = 5;
    if (!$value$plusargs("SPLIT=%d", sp_arg))   sp_arg = 0;
    if (!$value$plusargs("THR=%d", thr_arg))    thr_arg = 128;
    if (!$value$plusargs("LINES=%d", lines_arg)) lines_arg = 24;
    if (!$value$plusargs("IN_HEX=%s", in_path))  in_path  = "sim/build/win3x3_in.hex";
    if (!$value$plusargs("OUT_HEX=%s", out_path)) out_path = "sim/build/win3x3_out.hex";

    mode  = m_arg[3:0];
    split = sp_arg[0];
    thr   = thr_arg[7:0];

    // No BSRAM pre-initialization: M2 RTL must remain 100% X-clean from power-up.

    fd_in = $fopen(in_path, "r");
    if (fd_in == 0) begin
      $display("FAIL: cannot open %0s", in_path);
      $fatal(1);
    end
    total_words = lines_arg * 640;
    for (idx = 0; idx < total_words; idx = idx + 1) begin
      r = $fscanf(fd_in, "%h\n", frame_mem[idx]);
      if (r != 1) begin
        $display("FAIL: short input file at %0d", idx);
        $fatal(1);
      end
    end
    $fclose(fd_in);

    fd_out = $fopen(out_path, "w");
    if (fd_out == 0) begin
      $display("FAIL: cannot open %0s", out_path);
      $fatal(1);
    end

    rst_n = 0;
    repeat (4) @(posedge clk);
    rst_n = 1;

    // 1. VSYNC pulse (4 clocks high, 4 clocks low) - matches golden_model schedule
    for (idx = 0; idx < 4; idx = idx + 1) begin
      i_vsync <= 1'b1; i_href <= 1'b0; i_de <= 1'b0; i_data <= 16'd0;
      @(posedge clk);
    end
    for (idx = 0; idx < 4; idx = idx + 1) begin
      i_vsync <= 1'b0; i_href <= 1'b0; i_de <= 1'b0; i_data <= 16'd0;
      @(posedge clk);
    end

    // 2. Active lines: 2 PCLK per pixel word, 16 clocks H-blank
    for (y = 0; y < lines_arg; y = y + 1) begin
      for (x = 0; x < 640; x = x + 1) begin
        i_href <= 1'b1;
        i_data <= frame_mem[y * 640 + x];
        i_de   <= 1'b1;
        @(posedge clk);
        i_de   <= 1'b0;
        @(posedge clk);
      end
      i_href <= 1'b0;
      i_data <= 16'd0;
      repeat (16) @(posedge clk);
    end

    // 3. Flush trailing o_de through 4-stage pipeline
    repeat (14) @(posedge clk);

    $fclose(fd_out);
    if (out_cnt !== total_words) begin
      $display("FAIL: tb_win3x3 out_cnt=%0d != expected %0d", out_cnt, total_words);
      $fatal(1);
    end
    $display("PASS: tb_win3x3 mode=%0d split=%0d thr=%0d lines=%0d words=%0d (X-clean)", mode, split, thr, lines_arg, out_cnt);
    $finish;
  end
endmodule
