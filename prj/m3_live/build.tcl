open_project "D:/qoderproject/qiansai/prj/m3_live/m3_live.gprj"
set_option -top_module "top_m3"
set_option -output_base_name "m3_live"
# The QN48 package of the GW1NSR-4C has no spare 3.3V pad: every pad of banks 1/2 is taken by the
# camera, the display and the SCCB, and the only free pad of bank 3 (pin 13) sits on the 1.8V rail
# that the SiP HyperRAM forces.  Pin 48 (MO/D6) is a master-config pad, which is the FPGA's own
# output toward the on-board P25Q32 - releasing it as GPIO is safe for us because nothing in this
# design reads that flash, and it gives the UART a level every USB-TTL module accepts.
# If M5 ever needs the external flash (exFlash) instead of the embedded one, drop this line and move
# O_uart_tx to pin 13.
set_option -use_mspi_as_gpio 1
# mem_hclk (79.498 MHz) is the tight domain and every endpoint that ever failed there lives inside
# the encrypted HyperRAM/VFB IP (u_vfb/.../u_dma_read_ctrl -> u_hpram/.../data_lane_gen), so it can
# only be moved by re-rolling the layout, not by editing our own RTL.  What the knobs actually do,
# measured on build 65 (CLS 2144, the netlist after the A3 UART was added):
#   place 0 route 0 (tool default) -> 3 violated endpoints, mem_hclk 78.489
#   place 1 route 0                -> 2,  78.581  (worst -0.147 ns, still inside the vendor IP)
#   place 1 route 1                -> 0,  79.528  (0.04% margin - too thin to trust across PVT)
#   place 1 route 2                -> 0,  80.315  (1.0% margin, PIXCLK 45.80 vs the 41.667 needed)
# place_option and route_option are only effective as a pair: on the *previous* netlist (build 62)
# the same sweep collapsed to one worse layout (23 endpoints) and route options were byte-identical
# no-ops, which is why an earlier note here called them useless.  They are not no-ops - they are
# netlist-dependent.  So after any RTL change, re-run this pair and re-read
# "Numbers of Setup Violated Endpoints"; if it stops being 0, sweep route_option 1 and 2 again
# before touching structure.
# The same sweep re-run on the build-68 netlist (the Sobel display reference moved from the frame
# maximum to a per-line maximum average - 5 cells more than b67) gave, for the nine knob pairs that
# could be rolled, mem_hclk against the 79.498 need and PIXCLK against the 41.667 need:
#   place 0 route 0 -> SETUP=4,  79.354  (the tool default still fails, as it did for b65)
#   place 0 route 1 -> SETUP=0,  79.518  PIXCLK 48.049   (0.025% - no margin at all)
#   place 1 route 0 -> SETUP=0,  79.760  PIXCLK 44.856   <- chosen: 0.33% on the domain we cannot
#   place 2 route 0 -> SETUP=0,  79.760  PIXCLK 44.856      fix by hand, and 7.6% on our own
#   place 1 route 1 -> SETUP=0,  79.581  PIXCLK 48.036
#   place 1 route 2 -> SETUP=0,  79.625  PIXCLK 46.058
#   place 2 route 2, place 3 route 0, place 3 route 1 -> all identical to p1r2 (79.625, 46.058)
# So the change cost the vendor IP 0.9 of the 1.46% margin b67 had, and no knob pair recovers it;
# the choice is only which of the four closing layouts to take, and it goes to the fattest mem_hclk
# margin because PIXCLK has 7.6% left wherever we land and the HyperRAM clock has less than half a
# percent everywhere.
# v2 (M3: shared rgb2gray + per-domain reset/CDC + VFB/PLL fault monitor + CRC-8/seq UART)
# 9-pair PnR sweep (against mem_hclk 79.498 MHz and PIXCLK 41.667 MHz):
#   place 0 route 0 -> SETUP=21, HOLD=0, mem_hclk 73.041, PIXCLK 42.672
#   place 0 route 1 -> SETUP=7,  HOLD=0, mem_hclk 77.402, PIXCLK 47.864
#   place 0 route 2 -> SETUP=8,  HOLD=0, mem_hclk 77.401, PIXCLK 43.559
#   place 1 route 0 -> SETUP=0,  HOLD=0, mem_hclk 79.811, PIXCLK 44.630 (CLS=2232)
#   place 1 route 1 -> SETUP=0,  HOLD=0, mem_hclk 79.772, PIXCLK 47.818 (CLS=2232)
#   place 1 route 2 -> SETUP=0,  HOLD=0, mem_hclk 80.769, PIXCLK 42.399 <- chosen (+1.60% mem_hclk, +1.76% PIXCLK)
#   place 2 route 0/1/2 -> identical to place 1 route 0/1/2 respectively
set_option -place_option 1
set_option -route_option 2
run all
