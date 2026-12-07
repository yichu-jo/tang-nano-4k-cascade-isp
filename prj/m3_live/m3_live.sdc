// 27MHz board oscillator feeds both PLLs.
create_clock -name I_clk -period 37.037 -waveform {0 18.518} [get_ports {I_clk}] -add

// Camera pixel clock.  The old 65ns here was a derivation from the register table (HTS 1896 /
// VTS 984 / XCLK 21.09MHz) and the bench has now refuted it, so it is set from what the FPGA
// actually receives instead.  Three on-chip counters, each independently validated, and none of
// them counts a signal whose edges we are arguing about:
//   - the 1s window is real: a 7.04s video of the screen moved the uptime digit 40->47;
//   - one VSYNC interval holds exactly 307200 `de` words (the mode-12 self-check proved this
//     bit-exactly per histogram bin, not just in sum);
//   - VSYNC rises 60.5 times a second.
// cam_dvp emits one `de` per two HREF-high PCLK, so the stream carries
// 307200 x 2 x 60.5 = 37.2M PCLK per second while HREF is high.  That is a FLOOR on PIXCLK: it
// is reached only if HREF never goes low, which no sensor does, so the true rate is
// 37.2MHz divided by the HREF duty.  24ns (41.7MHz) is what a ~10% blanking allowance gives, and
// it is also the standard 640x480p60 YUV422 8-bit figure (40MHz class).
// Note what this does to the sign-off: the place-and-route report had been quoting 19.0MHz as
// this domain's Fmax, i.e. the netlist never met the clock it is really running on.
create_clock -name PIXCLK -period 24.0 -waveform {0 12.0} [get_ports {PIXCLK}] -add

// TMDS serial 168.75MHz and the 33.75MHz pixel clock recovered from it by CLKDIV(/5).
create_clock -name serial_clk -period 5.926 -waveform {0 2.963} [get_nets {serial_clk}] -add
create_clock -name pix_clk -period 29.63 -waveform {0 14.815} [get_nets {pix_clk}] -add

// The sensor clock is asynchronous to everything the FPGA PLLs generate, and the only
// signals crossing are the DVP stream into the frame-buffer input FIFO.
set_clock_groups -asynchronous -group [get_clocks {I_clk}] -group [get_clocks {serial_clk pix_clk}] -group [get_clocks {PIXCLK}]

// The HyperRAM subsystem is a third domain, and every crossing into it is a synchronizer the
// vendor put there on purpose: `u_hpram_sync/cs_memsync` (the name says what it is) for the
// 27MHz-side control hand-off, and the VFB's gray-coded read/write pointers for the two video
// sides.  What the tool reports for those paths is not a measurement either: the launch and
// capture edges come out with Relation 0.000, because TA1117 cannot derive a phase for a PLL
// whose reference arrives on general routing (PR1014), so it times a CDC path against a
// zero-length requirement and calls the propagation delay a violation.  Before the memory clocks
// were named, 17 violated endpoints were of that shape and none of them was in our RTL.  Naming
// them replaced the fiction with a real measurement, and the vendor's VFB -> HyperRAM write-DMA
// paths then sat at -0.032 ns (6 endpoints) - until the two-cycle exception at the bottom of this
// file took the window operator off the placer's critical list, at which point the whole device
// closed: Setup 0 and Hold 0 violated endpoints on every clock, at Slow 1.14V/85C and
// Fast 1.26V/0C.
// Mutual exclusion is what Gowin's own reference project does for exactly this situation
// (IDE/data/examples/mjb_npu/src/mjb_npu.sdc: one -exclusive group per clock).  The auto-derived
// names the report prints are not addressable from an SDC (TA2004, with and without wildcards),
// so the memory clocks are given explicit names on their primitive pins first, exactly the way
// that reference names its CLKDIV output.  Inside each group the paths stay timed, including
// serial_clk -> pix_clk, which genuinely is a /5 of the same PLL.
create_clock -name mem_gclk -period 6.289 -waveform {0 3.145} [get_pins {u_mem_pll/pllvr_inst/CLKOUT}] -add
create_clock -name mem_fclk -period 12.579 -waveform {0 6.289} [get_pins {u_mem_pll/pllvr_inst/CLKOUTD}] -add
create_clock -name mem_hclk -period 12.579 -waveform {0 6.289} [get_pins {u_hpram/u_hpram_top/clkdiv/CLKOUT}] -add
set_clock_groups -exclusive -group [get_clocks {mem_gclk mem_fclk mem_hclk}] -group [get_clocks {I_clk PIXCLK serial_clk pix_clk}]

// The window operator's first stage is a two-cycle path, and the tool cannot see why.
// cam_dvp emits one `de` word every two PIXCLK (RGB565 over an 8-bit DVP bus), and inside
// win3x3 the tap chain and stage A are both written under `else if (i_de)`: the launch register
// therefore holds its value for two whole clocks before the capture register is enabled again,
// and the pair is a check against the edge two clocks later, not the next one.  Without this
// exception the report times the 3-input row max/min - thirteen nodes, most of their delay
// routing, at this density - against a single 24ns period and calls it -0.72ns.
// The exception is deliberately narrow: only paths launched by the eight tap registers and
// captured by stage A's own registers.  Everything downstream of stage B is genuinely
// single-cycle - o_data and the strobe shift on every clock - and stage B's own hop, although it
// could claim the same two cycles, is not given them: nothing there fails at one period, and an
// exception nobody needs is one nobody audits.
set_multicycle_path -setup -end 2 -from [get_regs {u_win/ta_* u_win/tb_* u_win/tc_* u_win/ba_* u_win/bb_* u_win/bc_* u_win/c0_* u_win/c1_* u_eq/o_thr_*}] -to [get_regs {u_win/a_*}]
set_multicycle_path -hold -start 1 -from [get_regs {u_win/ta_* u_win/tb_* u_win/tc_* u_win/ba_* u_win/bb_* u_win/bc_* u_win/c0_* u_win/c1_* u_eq/o_thr_*}] -to [get_regs {u_win/a_*}]
