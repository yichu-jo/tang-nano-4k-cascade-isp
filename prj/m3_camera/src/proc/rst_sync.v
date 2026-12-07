// Asynchronous-assert, synchronous-deassert reset synchronizer.
// Keeps reset deassertion aligned to the destination clock domain.
`timescale 1ns / 1ns

module rst_sync #(
    parameter integer STAGES = 2
) (
    input  wire clk,
    input  wire arst_n,
    output wire rst_n
);

  reg [STAGES-1:0] sync_ff;

  always @(posedge clk or negedge arst_n) begin
    if (!arst_n) sync_ff <= {STAGES{1'b0}};
    else         sync_ff <= {sync_ff[STAGES-2:0], 1'b1};
  end

  assign rst_n = sync_ff[STAGES-1];

endmodule
