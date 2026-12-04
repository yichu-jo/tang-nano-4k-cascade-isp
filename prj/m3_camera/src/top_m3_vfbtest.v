// Frame-buffer self-test build: same board wiring as top_m3, but the frame-buffer input
// is the 640x480 test pattern on I_clk instead of the camera. Proves HyperRAM + VFB +
// 800x480 display before trusting the sensor.
`timescale 1ns / 1ns

module top_m3_vfbtest (
    input wire I_clk,
    input wire I_rst_n,
    input wire key,
    output wire O_led,
    output wire SCL,
    inout wire SDA,
    input wire PIXCLK,
    input wire HREF,
    input wire VSYNC,
    input wire [9:0] PIXDATA,
    output wire XCLK,
    output wire [0:0] O_hpram_ck,
    output wire [0:0] O_hpram_ck_n,
    output wire [0:0] O_hpram_cs_n,
    output wire [0:0] O_hpram_reset_n,
    inout wire [7:0] IO_hpram_dq,
    inout wire [0:0] IO_hpram_rwds,
    output wire O_tmds_clk_p,
    output wire O_tmds_clk_n,
    output wire [2:0] O_tmds_data_p,
    output wire [2:0] O_tmds_data_n
);

  top_m3 #(
      .CAM_EN(0),
      .BYTE_SWAP(0),
      .RB_SWAP(0)) dut (
      .I_clk(I_clk),
      .I_rst_n(I_rst_n),
      .key(key),
      .O_led(O_led),
      .SCL(SCL),
      .SDA(SDA),
      .PIXCLK(PIXCLK),
      .HREF(HREF),
      .VSYNC(VSYNC),
      .PIXDATA(PIXDATA),
      .XCLK(XCLK),
      .O_hpram_ck(O_hpram_ck),
      .O_hpram_ck_n(O_hpram_ck_n),
      .O_hpram_cs_n(O_hpram_cs_n),
      .O_hpram_reset_n(O_hpram_reset_n),
      .IO_hpram_dq(IO_hpram_dq),
      .IO_hpram_rwds(IO_hpram_rwds),
      .O_tmds_clk_p(O_tmds_clk_p),
      .O_tmds_clk_n(O_tmds_clk_n),
      .O_tmds_data_p(O_tmds_data_p),
      .O_tmds_data_n(O_tmds_data_n));

endmodule
