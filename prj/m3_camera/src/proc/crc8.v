// Combinational CRC-8/SMBus byte-step calculator (poly 0x07, MSB-first).
// Feeding ASCII "123456789" starting from 8'h00 yields 8'hF4.
`timescale 1ns / 1ns

module crc8 (
    input  wire [7:0] crc_in,
    input  wire [7:0] data_in,
    output reg  [7:0] crc_out
);

  integer i;
  reg [7:0] c;

  always @(*) begin
    c = crc_in ^ data_in;
    for (i = 0; i < 8; i = i + 1) begin
      c = c[7] ? ({c[6:0], 1'b0} ^ 8'h07) : {c[6:0], 1'b0};
    end
    crc_out = c;
  end

endmodule
