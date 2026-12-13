// Thin top-level integration for Tang Nano 4K v3 Cascade ISP (GW1NSR-LV4CQN48PC6/I5).
// Hardware resources preserved with zero external hardware added:
//   - BSRAMs (10/10): u_hpram(1) + u_vfb(4) + regs_rom(1) + stage1(1) + win3x3(1) + hist_eq(2)
//   - On-board KEY1 (Pin 14): short tap = Stage-1 pre_mode (P0..P3), >=2.4s hold = soft reset
//   - On-board KEY2 (Pin 15): short tap = mode (00..15), 0.6s hold = freeze, >=2.4s hold = split
`timescale 1ns / 1ns

module top_m3 #(
    parameter CAM_EN    = 1,
    parameter BYTE_SWAP = 0,
    parameter RB_SWAP   = 1
) (
    input wire        I_clk,    // 27MHz oscillator, Pin 45
    input wire        I_rst_n,  // KEY1, Pin 14 (active low): tap=pre_mode, long hold=reset
    input wire        key,      // KEY2, Pin 15 (active low): tap=mode, 0.6s=freeze, 2.4s=split

    output wire       O_led,
    output wire       O_uart_tx,

    output wire       SCL,
    inout wire        SDA,
    input wire        PIXCLK,
    input wire        HREF,
    input wire        VSYNC,
    input wire [9:0]  PIXDATA,
    output wire       XCLK,

    output wire [0:0] O_hpram_ck,
    output wire [0:0] O_hpram_ck_n,
    output wire [0:0] O_hpram_cs_n,
    output wire [0:0] O_hpram_reset_n,
    inout wire [7:0]  IO_hpram_dq,
    inout wire [0:0]  IO_hpram_rwds,

    output wire       O_tmds_clk_p,
    output wire       O_tmds_clk_n,
    output wire [2:0] O_tmds_data_p,
    output wire [2:0] O_tmds_data_n
);

  // ---------------- Power-on reset + KEY1 dual-action + domain reset syncs ----------------
  reg [4:0] por_cnt = 5'd0;
  always @(posedge I_clk) begin
    if (por_cnt != 5'h1F) por_cnt <= por_cnt + 5'd1;
  end
  wire por_rst_n = (por_cnt == 5'h1F);

  wire [1:0] pre_mode;
  wire       soft_rst;
  wire [3:0] op_mode;
  wire       freeze, split;
  dual_key_ctrl #(.MODE_MAX(4'd15)) u_dkey (
      .clk(I_clk),
      .por_rst_n(por_rst_n),
      .key1(I_rst_n),
      .key2(key),
      .pre_mode(pre_mode),
      .soft_rst(soft_rst),
      .mode(op_mode),
      .freeze(freeze),
      .split(split));

  wire ctrl_arst_n = por_rst_n & ~soft_rst;
  wire ctrl_rst_n, cam_rst_n, pix_rst_n;

  rst_sync #(.STAGES(4)) u_rst_ctrl (
      .clk(I_clk),
      .arst_n(ctrl_arst_n),
      .rst_n(ctrl_rst_n));

  // ---------------- Sensor bring-up & runtime mirror/flip (matched Bit[2:1]) ----------------
  wire       cfg_done, cfg_err, id_ok, id_valid, stream_ok;
  wire [8:0] cfg_progress;
  wire       mf_wr_done;
  reg  [15:0] mf_addr;
  reg  [7:0]  mf_wdata;
  reg  [1:0]  mf_cur;
  reg         mf_pending, mf_second;

  ov5640_sccb #(
      .DEV_ADDR(7'h3C),
      .CLK_FREQ(27_000_000),
      .SCL_FREQ(250_000)) u_sccb (
      .clk(I_clk),
      .rst_n(ctrl_rst_n),
      .scl(SCL),
      .sda(SDA),
      .cfg_done(cfg_done),
      .cfg_err(cfg_err),
      .id_ok(id_ok),
      .id_valid(id_valid),
      .id_hi(),
      .id_lo(),
      .progress(cfg_progress),
      .wr_req(mf_pending),
      .wr_addr(mf_addr),
      .wr_data(mf_wdata),
      .wr_done(mf_wr_done),
      .wr_busy());

  // Paired Sensor (bit[1]) + ISP (bit[2]) flip/mirror preserves Bayer CFA RGB alignment
  wire [1:0] mf_want = (op_mode == 4'd13) ? 2'b01 :
                       (op_mode == 4'd14) ? 2'b10 :
                       (op_mode == 4'd15) ? 2'b11 : 2'b00;

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      mf_addr <= 16'h3820; mf_wdata <= 8'h41;
      mf_cur <= 2'b00; mf_pending <= 1'b0; mf_second <= 1'b0;
    end else begin
      if (mf_wr_done && mf_pending) begin
        if (!mf_second) begin
          mf_addr   <= 16'h3821;
          mf_wdata  <= mf_want[1] ? 8'h01 : 8'h07;
          mf_second <= 1'b1;
        end else begin
          mf_cur     <= mf_want;
          mf_pending <= 1'b0;
          mf_second  <= 1'b0;
        end
      end else if (cfg_done && !mf_pending && (mf_cur != mf_want)) begin
        mf_addr    <= 16'h3820;
        mf_wdata   <= mf_want[0] ? 8'h47 : 8'h41;
        mf_pending <= 1'b1;
        mf_second  <= 1'b0;
      end
    end
  end

  // ---------------- Camera DVP capture (or internal test pattern) ----------------
  wire        vfb_vin_clk, vfb_vs_n, vfb_de, line_href, frame_vsync;
  wire [15:0] vfb_data;

  rst_sync #(.STAGES(2)) u_rst_cam (
      .clk(vfb_vin_clk),
      .arst_n(ctrl_rst_n),
      .rst_n(cam_rst_n));

  generate
    if (CAM_EN != 0) begin : g_cam
      cam_dvp #(
          .BYTE_SWAP(BYTE_SWAP),
          .RB_SWAP(RB_SWAP)) u_dvp (
          .pclk(PIXCLK),
          .rst_n(cam_rst_n),
          .href(HREF),
          .vsync(VSYNC),
          .d(PIXDATA[9:2]),
          .data(vfb_data),
          .de(vfb_de),
          .vs_n(vfb_vs_n),
          .stream_ok(stream_ok));
      assign vfb_vin_clk = PIXCLK;
      assign line_href   = HREF;
      assign frame_vsync = VSYNC;
    end else begin : g_tp
      wire tp_de, tp_hs, tp_vs;
      wire [7:0] tp_r, tp_g, tp_b;
      testpattern u_tp (
          .I_pxl_clk(I_clk), .I_rst_n(ctrl_rst_n),
          .I_mode(3'd0), .I_single_r(8'd0), .I_single_g(8'd0), .I_single_b(8'd0),
          .I_h_total(12'd1650), .I_h_sync(12'd40), .I_h_bporch(12'd220), .I_h_res(12'd640),
          .I_v_total(12'd750),  .I_v_sync(12'd5),  .I_v_bporch(12'd20),  .I_v_res(12'd480),
          .I_hs_pol(1'b1), .I_vs_pol(1'b1),
          .O_de(tp_de), .O_hs(tp_hs), .O_vs(tp_vs),
          .O_data_r(tp_r), .O_data_g(tp_g), .O_data_b(tp_b));
      assign vfb_data    = {tp_r[7:3], tp_g[7:2], tp_b[7:3]};
      assign vfb_de      = tp_de;
      assign vfb_vs_n    = ~tp_vs;
      assign vfb_vin_clk = I_clk;
      assign line_href   = tp_de;
      assign frame_vsync = tp_vs;

      reg       vs_tp_d, tp_stream;
      reg [3:0] tp_frames;
      assign stream_ok = tp_stream;
      always @(posedge I_clk or negedge ctrl_rst_n) begin
        if (!ctrl_rst_n) begin
          vs_tp_d <= 1'b0; tp_frames <= 4'd0; tp_stream <= 1'b0;
        end else begin
          vs_tp_d <= tp_vs;
          if (tp_vs && !vs_tp_d) begin
            if (tp_frames < 4'd4) tp_frames <= tp_frames + 4'd1;
            else tp_stream <= 1'b1;
          end
        end
      end
    end
  endgenerate

  // ---------------- Measured camera FPS (27MHz free-running 1s BCD window) ----------------
  reg vs_sync1, vs_sync2;
  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      vs_sync1 <= 1'b0; vs_sync2 <= 1'b0;
    end else begin
      vs_sync1 <= frame_vsync; vs_sync2 <= vs_sync1;
    end
  end
  wire vs_edge = vs_sync1 & ~vs_sync2;

  localparam SEC_TICKS = 25'd26_999_999;
  reg [24:0] sec_cnt;
  reg [7:0]  fps_bcd, fps_disp;
  wire       sec_end = (sec_cnt == SEC_TICKS);

  always @(posedge I_clk or negedge ctrl_rst_n) begin
    if (!ctrl_rst_n) begin
      sec_cnt <= 25'd0; fps_bcd <= 8'd0; fps_disp <= 8'd0;
    end else begin
      sec_cnt <= sec_end ? 25'd0 : (sec_cnt + 25'd1);
      if (vs_edge) begin
        if (fps_bcd[3:0] == 4'd9) begin
          fps_bcd[3:0] <= 4'd0;
          fps_bcd[7:4] <= (fps_bcd[7:4] == 4'd9) ? 4'd0 : (fps_bcd[7:4] + 4'd1);
        end else begin
          fps_bcd[3:0] <= fps_bcd[3:0] + 4'd1;
        end
      end
      if (sec_end) begin
        fps_disp <= fps_bcd;
        fps_bcd  <= 8'd0;
      end
    end
  end

  // ---------------- Write-side Cascaded ISP Pipeline ----------------
  wire [15:0] fb_wdata;
  wire        fb_wde;
  wire [7:0]  pk_bin, thr_now;
  wire        pk_tog;

  isp_cascade_subsys u_isp (
      .clk(vfb_vin_clk),
      .rst_n(cam_rst_n),
      .op_mode_async(op_mode),
      .pre_mode_async(pre_mode),
      .split_async(split),
      .vfb_data(vfb_data),
      .vfb_de(vfb_de),
      .line_href(line_href),
      .frame_vsync(frame_vsync),
      .fb_wdata(fb_wdata),
      .fb_wde(fb_wde),
      .pk_bin(pk_bin),
      .pk_tog(pk_tog),
      .thr_now(thr_now));

  // ---------------- SiP HyperRAM Video Frame Buffer ----------------
  wire        pix_clk, syn_re, syn_vs, fb_de, tmds_lock_f;
  wire [15:0] fb_data;
  wire        memory_clk, mem_lock, dma_clk, init_calib;
  wire        cmd, cmd_en, rd_data_valid;
  wire [21:0] addr;
  wire [31:0] wr_data, rd_data;
  wire [3:0]  data_mask;
  wire        vin_fifo_full, vout_fifo_empty;

  Video_Frame_Buffer_Top u_vfb (
      .I_rst_n(init_calib),
      .I_dma_clk(dma_clk),
      .I_wr_halt(freeze),
      .I_rd_halt(1'b0),
      .I_vin0_clk(vfb_vin_clk),
      .I_vin0_vs_n(vfb_vs_n),
      .I_vin0_de(fb_wde),
      .I_vin0_data(fb_wdata),
      .O_vin0_fifo_full(vin_fifo_full),
      .I_vout0_clk(pix_clk),
      .I_vout0_vs_n(~syn_vs),
      .I_vout0_de(syn_re),
      .O_vout0_den(fb_de),
      .O_vout0_data(fb_data),
      .O_vout0_fifo_empty(vout_fifo_empty),
      .O_cmd(cmd),
      .O_cmd_en(cmd_en),
      .O_addr(addr),
      .O_wr_data(wr_data),
      .O_data_mask(data_mask),
      .I_rd_data_valid(rd_data_valid),
      .I_rd_data(rd_data),
      .I_init_calib(init_calib));

  HyperRAM_Memory_Interface_Top u_hpram (
      .clk(I_clk),
      .memory_clk(memory_clk),
      .pll_lock(mem_lock),
      .rst_n(ctrl_rst_n),
      .O_hpram_ck(O_hpram_ck),
      .O_hpram_ck_n(O_hpram_ck_n),
      .IO_hpram_rwds(IO_hpram_rwds),
      .IO_hpram_dq(IO_hpram_dq),
      .O_hpram_reset_n(O_hpram_reset_n),
      .O_hpram_cs_n(O_hpram_cs_n),
      .wr_data(wr_data),
      .rd_data(rd_data),
      .rd_data_valid(rd_data_valid),
      .addr(addr),
      .cmd(cmd),
      .cmd_en(cmd_en),
      .clk_out(dma_clk),
      .data_mask(data_mask),
      .init_calib(init_calib));

  GW_PLLVR u_mem_pll (
      .clkout(memory_clk),
      .lock(mem_lock),
      .clkin(I_clk));

  // ---------------- Display, OSD & TMDS HDMI Output ----------------
  disp_osd_subsys u_disp (
      .I_clk(I_clk),
      .ctrl_rst_n(ctrl_rst_n),
      .init_calib(init_calib),
      .stream_ok(stream_ok),
      .cfg_done(cfg_done),
      .id_valid(id_valid),
      .id_ok(id_ok),
      .cfg_err(cfg_err),
      .cfg_progress(cfg_progress),
      .fps_disp(fps_disp),
      .op_mode(op_mode),
      .pre_mode(pre_mode),
      .freeze(freeze),
      .split(split),
      .fb_de(fb_de),
      .fb_data(fb_data),
      .pix_clk(pix_clk),
      .pix_rst_n(pix_rst_n),
      .syn_re(syn_re),
      .syn_vs(syn_vs),
      .tmds_lock_f(tmds_lock_f),
      .xclk_cam(XCLK),
      .O_tmds_clk_p(O_tmds_clk_p),
      .O_tmds_clk_n(O_tmds_clk_n),
      .O_tmds_data_p(O_tmds_data_p),
      .O_tmds_data_n(O_tmds_data_n));

  // ---------------- Telemetry & Fault Diagnostics ----------------
  telemetry_subsys u_telem (
      .I_clk(I_clk),
      .ctrl_rst_n(ctrl_rst_n),
      .vfb_vin_clk(vfb_vin_clk),
      .cam_rst_n(cam_rst_n),
      .vin_fifo_full(vin_fifo_full),
      .pix_clk(pix_clk),
      .pix_rst_n(pix_rst_n),
      .vout_fifo_empty(vout_fifo_empty),
      .syn_re(syn_re),
      .vs_edge(vs_edge),
      .tmds_lock_f(tmds_lock_f),
      .mem_lock(mem_lock),
      .init_calib(init_calib),
      .cfg_err(cfg_err),
      .op_mode(op_mode),
      .pre_mode(pre_mode),
      .split(split),
      .freeze(freeze),
      .fps_disp(fps_disp),
      .pk_bin(pk_bin),
      .thr_now(thr_now),
      .pk_tog(pk_tog),
      .O_uart_tx(O_uart_tx));

  assign O_led = stream_ok ? ~sec_cnt[24] : 1'b1;

endmodule
