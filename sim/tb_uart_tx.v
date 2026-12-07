`timescale 1ns/1ns

module tb_uart_tx;
  localparam integer CLK_HZ = 27_000_000;
  localparam integer BAUD   = 115_200;
  localparam integer DIV    = CLK_HZ / BAUD;  // 234

  reg clk = 0;
  always #1 clk = ~clk;  // fast sim ticks

  reg rst_n = 0;
  reg start = 0;
  reg [7:0] data = 8'd0;
  wire txd, busy;

  uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) dut (
    .clk(clk), .rst_n(rst_n), .start(start), .data(data), .txd(txd), .busy(busy)
  );

  reg [7:0] pkt [0:5];
  reg [7:0] rx_byte;
  integer i, b, errors = 0;

  task automatic send_and_check(input [7:0] tx_val, input integer inject_collision);
    begin
      @(posedge clk);
      data <= tx_val;
      start <= 1'b1;
      @(posedge clk);
      start <= 1'b0;

      // Sample center of start bit
      repeat (DIV / 2) @(posedge clk);
      if (txd !== 1'b0) begin
        $display("FAIL: start bit not low for %02x", tx_val);
        errors = errors + 1;
      end

      // Sample 8 data bits (LSB first)
      for (b = 0; b < 8; b = b + 1) begin
        repeat (DIV) @(posedge clk);
        rx_byte[b] = txd;
        if (inject_collision && b == 3) begin
          // Pulse start while busy; must be ignored
          data <= 8'hFF;
          start <= 1'b1;
          @(posedge clk);
          start <= 1'b0;
        end
      end

      // Sample center of stop bit
      repeat (DIV) @(posedge clk);
      if (txd !== 1'b1) begin
        $display("FAIL: stop bit not high for %02x", tx_val);
        errors = errors + 1;
      end

      // Wait until busy drops (must hold full stop bit period)
      while (busy) @(posedge clk);

      if (rx_byte !== tx_val) begin
        $display("FAIL: rx %02x != tx %02x", rx_byte, tx_val);
        errors = errors + 1;
      end
    end
  endtask

  initial begin
    pkt[0] = 8'hA5;
    pkt[1] = 8'h73;
    pkt[2] = 8'h60;
    pkt[3] = 8'h80;
    pkt[4] = 8'h55;
    pkt[5] = pkt[0] ^ pkt[1] ^ pkt[2] ^ pkt[3] ^ pkt[4];

    rst_n = 0;
    repeat (4) @(posedge clk);
    rst_n = 1;
    repeat (4) @(posedge clk);

    if (txd !== 1'b1 || busy !== 1'b0) begin
      $display("FAIL: idle state wrong");
      $fatal(1);
    end

    for (i = 0; i < 6; i = i + 1) begin
      send_and_check(pkt[i], (i == 2) ? 1 : 0);
    end

    if (errors == 0) begin
      $display("PASS: tb_uart_tx (6-byte packet + busy collision guard verified)");
      $finish;
    end else begin
      $display("FAIL: tb_uart_tx errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
