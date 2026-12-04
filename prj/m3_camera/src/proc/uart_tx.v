// A3: 115200-8N1 transmitter, one byte per call.
// 27MHz / 115200 = 234.375, so the divider rounds to 234 and the line actually runs at 115384 baud
// - 0.16% fast.  A receiver samples the middle of each bit, so it tolerates roughly 2% before the
// last bit moves out of its window; a whole packet is only 5 bytes, so nothing accumulates.
`timescale 1ns / 1ns

module uart_tx #(
    parameter [31:0] CLK_HZ = 32'd27_000_000,
    parameter [31:0] BAUD = 32'd115_200
) (
    input wire clk,
    input wire rst_n,

    input wire start,  // one-clock pulse; ignored while a byte is still on the wire
    input wire [7:0] data,

    output wire txd,  // idles high
    output wire busy
);

  // 234 fits in eight bits, which is why the counter is eight bits wide.  A BAUD below about
  // 106k would make this quotient overflow, so the width is the real limit on the parameter.
  localparam [7:0] DIV = (CLK_HZ / BAUD);

  reg       txd_q;
  reg       busy_q;
  reg [3:0] n;  // emission periods still to come after this one
  reg [9:0] frame;  // the byte with its stop bit on top, shifted out from bit 0
  reg [7:0] baud_cnt;

  assign txd = txd_q;
  assign busy = busy_q;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      txd_q <= 1'b1;
      busy_q <= 1'b0;
      n <= 4'd0;
      frame <= 10'h3FF;
      baud_cnt <= 8'd0;
    end else if (!busy_q) begin
      txd_q <= 1'b1;
      baud_cnt <= 8'd0;
      if (start) begin
        // The start bit is driven by this clock itself, so the register is loaded already shifted
        // past it: the first emission after this one has to be data[0], not a second low bit.
        frame <= {2'b11, data};
        n <= 4'd9;
        busy_q <= 1'b1;
        txd_q <= 1'b0;
        baud_cnt <= DIV - 8'd1;
      end
    end else if (baud_cnt == 8'd0) begin
      txd_q <= frame[0];
      frame <= {1'b1, frame[9:1]};
      baud_cnt <= DIV - 8'd1;
      // Busy clears one period AFTER the stop bit was put on the wire, not on the clock that put it
      // there: a stop bit the sequencer could overwrite two clocks later would be 70ns long instead
      // of 8.7us, and the receiver samples it in the middle.
      if (n == 4'd0) busy_q <= 1'b0;
      else n <= n - 4'd1;
    end else baud_cnt <= baud_cnt - 8'd1;
  end

endmodule
