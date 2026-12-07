`timescale 1ns/1ns

module tb_sccb;
  reg clk = 0;
  always #10 clk = ~clk;

  reg rst_n = 0;
  wire scl;
  wire sda;
  pullup(sda);

  wire cfg_done, cfg_err, id_ok, id_valid;
  wire [7:0] id_hi, id_lo;
  wire [8:0] progress;
  reg wr_req = 0;
  reg [15:0] wr_addr = 16'd0;
  reg [7:0] wr_data = 8'd0;
  wire wr_done, wr_busy;

  // BIT_T = 4_000_000 / 250_000 = 16 -> Q1=4, Q2=8, Q3=12, Q4=15, sample=13 (> Q3)
  ov5640_sccb #(
    .DEV_ADDR(7'h3C),
    .WAIT_CLKS(22'd20),
    .CLK_FREQ(4_000_000),
    .SCL_FREQ(250_000)
  ) dut (
    .clk(clk), .rst_n(rst_n),
    .scl(scl), .sda(sda),
    .cfg_done(cfg_done), .cfg_err(cfg_err),
    .id_ok(id_ok), .id_valid(id_valid),
    .id_hi(id_hi), .id_lo(id_lo),
    .progress(progress),
    .wr_req(wr_req), .wr_addr(wr_addr), .wr_data(wr_data),
    .wr_done(wr_done), .wr_busy(wr_busy)
  );

  // Second instance to verify NACK exhaustion sets cfg_err
  reg rst_n_err = 0;
  wire scl_err;
  wire sda_err;
  pullup(sda_err);
  wire cfg_done_e, cfg_err_e, id_ok_e, id_valid_e;
  wire [8:0] prog_e;

  ov5640_sccb #(
    .DEV_ADDR(7'h3C),
    .WAIT_CLKS(22'd10),
    .CLK_FREQ(4_000_000),
    .SCL_FREQ(250_000)
  ) dut_no_slave (
    .clk(clk), .rst_n(rst_n_err),
    .scl(scl_err), .sda(sda_err),
    .cfg_done(cfg_done_e), .cfg_err(cfg_err_e),
    .id_ok(id_ok_e), .id_valid(id_valid_e),
    .id_hi(), .id_lo(),
    .progress(prog_e),
    .wr_req(1'b0), .wr_addr(16'd0), .wr_data(8'd0),
    .wr_done(), .wr_busy()
  );

  // Behavioral OV5640 SCCB slave connected to (scl, sda)
  reg slave_sda_drive_low = 0;
  assign sda = slave_sda_drive_low ? 1'b0 : 1'bz;

  integer st_state = 0;  // 0=idle, 1=rx_byte, 2=ack_tx, 3=tx_byte, 4=ack_rx
  integer bit_idx = 7;
  integer byte_idx = 0;
  reg [7:0] rx_sh = 0;
  reg [7:0] tx_sh = 0;
  reg [7:0] dev_byte = 0;
  reg [15:0] ptr_addr = 0;
  integer wr_count = 0;
  integer nack_injected = 0;
  reg [23:0] log_writes [0:399];
  reg [23:0] expected_rom [0:375];

  // Start / Stop detector on SDA while SCL is high
  always @(negedge sda) begin
    if (scl === 1'b1) begin
      st_state = 1;
      bit_idx = 7;
      byte_idx = 0;
      slave_sda_drive_low <= 1'b0;
    end
  end

  always @(posedge sda) begin
    if (scl === 1'b1) begin
      st_state = 0;
      slave_sda_drive_low <= 1'b0;
    end
  end

  always @(posedge scl) begin
    if (st_state == 1) begin
      rx_sh[bit_idx] = sda;
      if (bit_idx == 0) begin
        st_state = 2;
      end else begin
        bit_idx = bit_idx - 1;
      end
    end else if (st_state == 3) begin
      if (bit_idx == 0) begin
        st_state = 4;
      end else begin
        bit_idx = bit_idx - 1;
      end
    end
  end

  always @(negedge scl) begin
    slave_sda_drive_low <= 1'b0;
    if (st_state == 2) begin
      // Send ACK unless testing retry NACK twice on write #5
      if (byte_idx == 0) dev_byte = rx_sh;
      else if (byte_idx == 1) ptr_addr[15:8] = rx_sh;
      else if (byte_idx == 2) ptr_addr[7:0] = rx_sh;
      else if (byte_idx == 3 && dev_byte[0] == 1'b0) begin
        // Inject 2 transient NACKs on the 5th register write data byte
        if (wr_count == 5 && nack_injected < 2) begin
          nack_injected = nack_injected + 1;
          slave_sda_drive_low <= 1'b0;  // NACK!
          st_state = 0;
        end else begin
          log_writes[wr_count] = {ptr_addr, rx_sh};
          wr_count = wr_count + 1;
        end
      end

      if (st_state == 2) begin
        slave_sda_drive_low <= 1'b1;  // ACK low
        st_state = 5;  // hold ACK across next posedge scl
      end
    end else if (st_state == 5) begin
      byte_idx = byte_idx + 1;
      if (byte_idx == 1 && dev_byte[0] == 1'b1) begin
        // Read phase
        if (ptr_addr == 16'h300A) tx_sh = 8'h56;
        else if (ptr_addr == 16'h300B) tx_sh = 8'h40;
        else tx_sh = 8'hAA;
        bit_idx = 7;
        slave_sda_drive_low <= (tx_sh[7] == 1'b0);
        st_state = 3;
      end else begin
        bit_idx = 7;
        st_state = 1;
      end
    end else if (st_state == 3) begin
      slave_sda_drive_low <= (tx_sh[bit_idx] == 1'b0);
    end else if (st_state == 4) begin
      st_state = 0;
    end
  end

  integer i, errors = 0, wr_done_cnt = 0;

  always @(posedge clk) begin
    if (rst_n && wr_done) wr_done_cnt = wr_done_cnt + 1;
  end

  initial begin
    for (i = 0; i < 376; i = i + 1) begin
      expected_rom[i] = dut.regs_rom.mem[i];
    end

    rst_n = 0;
    rst_n_err = 0;
    repeat (5) @(posedge clk);
    rst_n = 1;
    rst_n_err = 1;

    // Wait for full 376-entry bring-up table to finish
    wait (cfg_done == 1'b1);
    repeat (10) @(posedge clk);

    if (!id_valid || !id_ok || id_hi !== 8'h56 || id_lo !== 8'h40) begin
      $display("FAIL: ID check failed valid=%b ok=%b id=%02x%02x", id_valid, id_ok, id_hi, id_lo);
      errors = errors + 1;
    end
    if (cfg_err !== 1'b0) begin
      $display("FAIL: unexpected cfg_err=%b (retry should have recovered)", cfg_err);
      errors = errors + 1;
    end
    if (nack_injected !== 2) begin
      $display("FAIL: expected 2 transient NACKs tested, got %0d", nack_injected);
      errors = errors + 1;
    end
    if (progress !== 9'd375 || wr_count !== 376) begin
      $display("FAIL: progress=%0d wr_count=%0d (expected 375 and 376)", progress, wr_count);
      errors = errors + 1;
    end
    for (i = 0; i < 376; i = i + 1) begin
      if (log_writes[i] !== expected_rom[i]) begin
        $display("FAIL: ROM write[%0d] = %06x != %06x", i, log_writes[i], expected_rom[i]);
        errors = errors + 1;
      end
    end

    // Runtime writes: mirror/flip 0x3820=0x43, 0x3821=0x05 (hold wr_req like top_m3)
    wr_addr <= 16'h3820;
    wr_data <= 8'h43;
    wr_req  <= 1'b1;
    wait (wr_done == 1'b1);
    @(posedge clk);
    wr_addr <= 16'h3821;
    wr_data <= 8'h05;
    @(posedge clk);
    wait (wr_done == 1'b1);
    wr_req <= 1'b0;
    repeat (20) @(posedge clk);

    if (wr_count !== 378 || wr_done_cnt !== 2) begin
      $display("FAIL: runtime wr_count=%0d wr_done_cnt=%0d", wr_count, wr_done_cnt);
      errors = errors + 1;
    end
    if (log_writes[376] !== 24'h382043 || log_writes[377] !== 24'h382105) begin
      $display("FAIL: runtime writes %06x %06x", log_writes[376], log_writes[377]);
      errors = errors + 1;
    end

    // Verify no-slave instance flagged cfg_err and id_ok==0
    wait (cfg_done_e == 1'b1);
    repeat (4) @(posedge clk);
    if (!id_valid_e || id_ok_e !== 1'b0 || cfg_err_e !== 1'b1) begin
      $display("FAIL: no-slave err check id_valid=%b id_ok=%b cfg_err=%b", id_valid_e, id_ok_e, cfg_err_e);
      errors = errors + 1;
    end

    if (errors == 0) begin
      $display("PASS: tb_sccb (ID read, 376 ROM writes + NACK retry, 2 runtime writes, err flag verified)");
      $finish;
    end else begin
      $display("FAIL: tb_sccb errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
