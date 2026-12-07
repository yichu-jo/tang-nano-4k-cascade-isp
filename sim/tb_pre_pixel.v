`timescale 1ns/1ns

module tb_pre_pixel;
  reg clk = 0;
  always #12 clk = ~clk;

  reg rst_n = 0;
  reg [3:0] mode = 0;
  reg [7:0] i_thr = 8'h80;
  reg [15:0] i_data = 0;
  reg i_de = 0;
  wire [15:0] o_data;
  wire o_de;

  pre_pixel dut (
    .clk(clk), .rst_n(rst_n), .mode(mode), .i_thr(i_thr),
    .i_data(i_data), .i_de(i_de), .o_data(o_data), .o_de(o_de)
  );

  integer fd_in, fd_out, r, count = 0;
  reg [3:0] vec_mode, cur_mode;
  reg [7:0] vec_thr;
  reg [15:0] vec_pix;
  reg [1023:0] in_path, out_path;

  initial begin
    if (!$value$plusargs("IN_HEX=%s", in_path))  in_path  = "sim/build/pre_pixel_in.hex";
    if (!$value$plusargs("OUT_HEX=%s", out_path)) out_path = "sim/build/pre_pixel_out.hex";

    fd_in  = $fopen(in_path, "r");
    fd_out = $fopen(out_path, "w");
    if (fd_in == 0 || fd_out == 0) begin
      $display("FAIL: cannot open hex files");
      $fatal(1);
    end

    rst_n = 0;
    cur_mode = 4'hF;
    repeat (4) @(posedge clk);
    rst_n = 1;
    @(posedge clk);

    while (!$feof(fd_in)) begin
      r = $fscanf(fd_in, "%h %h %h\n", vec_mode, vec_thr, vec_pix);
      if (r == 3) begin
        if (vec_mode !== cur_mode) begin
          mode <= vec_mode;
          cur_mode = vec_mode;
          i_de <= 1'b0;
          // Wait 3 clocks for 2-FF mode synchronizer in pre_pixel to settle
          repeat (3) @(posedge clk);
        end
        i_thr <= vec_thr;
        i_data <= vec_pix;
        i_de <= 1'b1;
        @(posedge clk);
        i_de <= 1'b0;
        @(posedge clk);
        if (o_de !== 1'b1) begin
          $display("FAIL: o_de missed at vector %0d", count);
          $fatal(1);
        end
        $fwrite(fd_out, "%04x\n", o_data);
        count = count + 1;
      end
    end

    $fclose(fd_in);
    $fclose(fd_out);
    $display("PASS: tb_pre_pixel processed %0d vectors", count);
    $finish;
  end
endmodule
