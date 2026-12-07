`timescale 1ns/1ns

module tb_cam_dvp;
  reg pclk = 0;
  always #12 pclk = ~pclk;  // ~41.67 MHz

  reg rst_n = 0;
  reg href = 0;
  reg vsync = 0;
  reg [7:0] d = 8'd0;

  wire [15:0] data_prod, data_raw, data_bswap;
  wire de_prod, de_raw, de_bswap;
  wire vs_n_prod, vs_n_raw, vs_n_bswap;
  wire ok_prod, ok_raw, ok_bswap;

  // Production config: BYTE_SWAP=0, RB_SWAP=1
  cam_dvp #(.BYTE_SWAP(0), .RB_SWAP(1)) dut_prod (
    .pclk(pclk), .rst_n(rst_n), .href(href), .vsync(vsync), .d(d),
    .data(data_prod), .de(de_prod), .vs_n(vs_n_prod), .stream_ok(ok_prod)
  );

  // Raw config: BYTE_SWAP=0, RB_SWAP=0
  cam_dvp #(.BYTE_SWAP(0), .RB_SWAP(0)) dut_raw (
    .pclk(pclk), .rst_n(rst_n), .href(href), .vsync(vsync), .d(d),
    .data(data_raw), .de(de_raw), .vs_n(vs_n_raw), .stream_ok(ok_raw)
  );

  // Byte swapped config: BYTE_SWAP=1, RB_SWAP=0
  cam_dvp #(.BYTE_SWAP(1), .RB_SWAP(0)) dut_bswap (
    .pclk(pclk), .rst_n(rst_n), .href(href), .vsync(vsync), .d(d),
    .data(data_bswap), .de(de_bswap), .vs_n(vs_n_bswap), .stream_ok(ok_bswap)
  );

  integer errors = 0;
  integer de_count = 0;
  integer frame_idx;
  integer ln, px;
  reg [7:0] b0, b1;
  reg [15:0] exp_raw, exp_prod, exp_bswap;

  task automatic tick;
    begin
      @(posedge pclk);
      #1;
    end
  endtask

  initial begin
    rst_n = 0;
    repeat (4) tick();
    rst_n = 1;
    tick();

    for (frame_idx = 1; frame_idx <= 6; frame_idx = frame_idx + 1) begin
      // VSYNC rising edge
      vsync = 1;
      repeat (4) tick();
      vsync = 0;
      repeat (4) tick();

      if (frame_idx <= 4 && ok_prod !== 1'b0) begin
        $display("FAIL: stream_ok asserted too early at frame %0d", frame_idx);
        errors = errors + 1;
      end
      if (frame_idx >= 5 && ok_prod !== 1'b1) begin
        $display("FAIL: stream_ok not asserted by frame %0d", frame_idx);
        errors = errors + 1;
      end

      for (ln = 0; ln < 4; ln = ln + 1) begin
        for (px = 0; px < 8; px = px + 1) begin
          b0 = (frame_idx * 16 + ln * 8 + px) & 8'hFF;
          b1 = (8'hA0 + ln * 8 + px) & 8'hFF;
          href = 1;
          d = b0;
          tick();
          if (de_prod !== 1'b0) begin
            $display("FAIL: de asserted on first byte phase");
            errors = errors + 1;
          end

          d = b1;
          tick();
          // After 2nd byte clock edge, de is high if frame_idx >= 4
          // Wait: frames increments on rising vsync:
          // frame 1 -> frames=1, frame 4 -> frames=4 -> de enabled!
          exp_raw   = {b0, b1};
          exp_prod  = {exp_raw[4:0], exp_raw[10:5], exp_raw[15:11]};
          exp_bswap = {b1, b0};

          if (frame_idx < 4) begin
            if (de_prod !== 1'b0) begin
              $display("FAIL: de asserted during warmup frame %0d", frame_idx);
              errors = errors + 1;
            end
          end else begin
            if (de_prod !== 1'b1 || de_raw !== 1'b1 || de_bswap !== 1'b1) begin
              $display("FAIL: de missing at frame %0d ln %0d px %0d", frame_idx, ln, px);
              errors = errors + 1;
            end
            if (data_prod !== exp_prod) begin
              $display("FAIL: prod data %h != exp %h", data_prod, exp_prod);
              errors = errors + 1;
            end
            if (data_raw !== exp_raw) begin
              $display("FAIL: raw data %h != exp %h", data_raw, exp_raw);
              errors = errors + 1;
            end
            if (data_bswap !== exp_bswap) begin
              $display("FAIL: bswap data %h != exp %h", data_bswap, exp_bswap);
              errors = errors + 1;
            end
            de_count = de_count + 1;
          end
        end
        href = 0;
        d = 8'h55;
        repeat (3) tick();
        // Inject single odd byte then drop href to verify phase reset
        href = 1;
        d = 8'hFF;
        tick();
        href = 0;
        repeat (2) tick();
      end
    end

    if (de_count !== 3 * 4 * 8) begin
      $display("FAIL: de_count %0d != expected %0d", de_count, 3 * 4 * 8);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_cam_dvp (%0d words verified across 3 configurations)", de_count);
      $finish;
    end else begin
      $display("FAIL: tb_cam_dvp errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
