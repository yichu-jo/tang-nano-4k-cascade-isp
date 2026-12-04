// 27MHz board oscillator feeds both PLLs.
create_clock -name I_clk -period 37.037 -waveform {0 18.518} [get_ports {I_clk}] -add

// Camera pixel clock. The register table gives DVPHO 640 / HTS 1896 / DVPVO 480 / VTS 984
// with XCLK 21.09MHz, so two bytes per pixel come out at about 14.2MHz; 65ns is the
// fastest edge we are willing to sign off on.
create_clock -name PIXCLK -period 65.0 -waveform {0 32.5} [get_ports {PIXCLK}] -add

// The sensor clock is asynchronous to everything the FPGA PLLs generate, and the only
// signals crossing are the DVP stream into the frame-buffer input FIFO.
set_clock_groups -asynchronous -group [get_clocks {I_clk}] -group [get_clocks {PIXCLK}]
