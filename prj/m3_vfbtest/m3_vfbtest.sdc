// Frame-buffer self-test build: no camera clock, only the board oscillator and the TMDS side.
create_clock -name I_clk -period 37.037 -waveform {0 18.518} [get_ports {I_clk}] -add
