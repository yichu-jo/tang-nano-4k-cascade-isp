// OV5640 8-bit DVP capture: packs two byte phases into one RGB565 word and hands
// the frame-buffer input a word-aligned strobe. Everything runs on the camera PIXCLK.
`timescale 1ns / 1ns

module cam_dvp #(
    parameter BYTE_SWAP = 0,  // 1: send the second DVP byte as the high half
    parameter RB_SWAP = 0  // 1: swap the R and B fields of the 565 word
) (
    input wire pclk,  // camera pixel clock
    input wire rst_n,  // active low

    input wire href,  // camera data valid, one byte per clock
    input wire vsync,  // camera frame sync, rising edge = start of frame
    input wire [7:0] d,  // camera byte bus

    output reg [15:0] data,  // RGB565 word, valid when de is high
    output reg de,  // one-clock strobe per completed word
    output wire vs_n,  // negative-polarity frame sync for the frame buffer
    output reg stream_ok  // at least a few frames seen: the sensor is really streaming
);

  localparam [3:0] FRAME_WAIT = 4'd4;

  reg vsync_d;
  reg phase;  // 0: first byte of the pair, 1: second byte
  reg [7:0] first_byte;
  reg [3:0] frames;

  wire [15:0] raw_word = (BYTE_SWAP) ? {d, first_byte} : {first_byte, d};
  wire [15:0] swapped = {raw_word[4:0], raw_word[10:5], raw_word[15:11]};

  always @(posedge pclk or negedge rst_n) begin
    if (!rst_n) begin
      vsync_d <= 1'b0;
      phase <= 1'b0;
      first_byte <= 8'd0;
      data <= 16'd0;
      de <= 1'b0;
      frames <= 4'd0;
      stream_ok <= 1'b0;
    end else begin
      vsync_d <= vsync;
      de <= 1'b0;
      if (vsync & ~vsync_d) begin  // rising edge: one frame boundary
        if (frames < FRAME_WAIT) frames <= frames + 1'b1;
        else stream_ok <= 1'b1;
      end
      if (href) begin
        phase <= ~phase;
        first_byte <= d;
        if (phase) begin  // second byte of the pair completes a word
          if (frames == FRAME_WAIT) begin
            data <= (RB_SWAP) ? swapped : raw_word;
            de <= 1'b1;
          end
        end
      end else phase <= 1'b0;
    end
  end

  // The frame buffer only accepts a negative-polarity frame pulse.
  assign vs_n = ~vsync_d;

endmodule
