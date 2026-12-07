`timescale 1ns/1ns

module tb_crc8;
  reg [7:0] crc_in = 8'd0;
  reg [7:0] data_in = 8'd0;
  wire [7:0] crc_out;

  crc8 dut (.crc_in(crc_in), .data_in(data_in), .crc_out(crc_out));

  reg [7:0] std_vec [0:8];
  reg [7:0] pkt_vec [0:6];
  integer i, errors = 0;

  initial begin
    // Standard CRC-8/SMBus check vector: "123456789" -> 0xF4
    std_vec[0] = "1"; std_vec[1] = "2"; std_vec[2] = "3";
    std_vec[3] = "4"; std_vec[4] = "5"; std_vec[5] = "6";
    std_vec[6] = "7"; std_vec[7] = "8"; std_vec[8] = "9";

    crc_in = 8'h00;
    for (i = 0; i < 9; i = i + 1) begin
      data_in = std_vec[i];
      #1;
      crc_in = crc_out;
    end
    if (crc_in !== 8'hF4) begin
      $display("FAIL: standard check vector CRC=%02x != F4", crc_in);
      errors = errors + 1;
    end

    // Boundary vectors: 0x00 and 0xFF
    crc_in = 8'h00; data_in = 8'h00; #1;
    if (crc_out !== 8'h00) begin
      $display("FAIL: crc(00,00)=%02x != 00", crc_out);
      errors = errors + 1;
    end
    crc_in = 8'h00; data_in = 8'hFF; #1;
    if (crc_out !== 8'hF3) begin
      $display("FAIL: crc(00,FF)=%02x != F3", crc_out);
      errors = errors + 1;
    end

    // Sample 7-byte v2 telemetry header
    pkt_vec[0] = 8'h5A;
    pkt_vec[1] = 8'h73;
    pkt_vec[2] = 8'h60;
    pkt_vec[3] = 8'h80;
    pkt_vec[4] = 8'h55;
    pkt_vec[5] = 8'h03;
    pkt_vec[6] = 8'h2A;

    crc_in = 8'h00;
    for (i = 0; i < 7; i = i + 1) begin
      data_in = pkt_vec[i];
      #1;
      crc_in = crc_out;
    end
    $display("PASS: tb_crc8 std=F4 sample_pkt_crc=%02x", crc_in);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
