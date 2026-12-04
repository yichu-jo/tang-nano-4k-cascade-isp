// TMDS PLL for 800x480@60: CLKOUT = 27 * 25/4 = 168.75MHz (serial), CLKOUTD = 168.75/8 = 21.09MHz (camera XCLK)
// Validity: f_PFD = 27/4 = 6.75MHz (3~400) | f_CLKOUT = 168.75MHz (3.125~600) | f_VCO = 168.75*4 = 675MHz (400~1200)
// PFD is kept well inside the 3MHz lower limit on purpose: the 33.6MHz plan needed IDIV=9 (PFD = 3.000MHz exactly).
module pll_tmds (
    output clkout,      // 168.75MHz -> TMDS serial clock
    output clkoutd,     // 21.09MHz  -> OV5640 XCLK (unused until M3)
    output lock,
    input  clkin        // 27MHz     -> board oscillator
);

localparam IDIV_SEL  = 4 - 1;  // IDIV  = 4
localparam FBDIV_SEL = 25 - 1; // FBDIV = 25
localparam ODIV_SEL  = 4;      // VCO   = 675MHz
localparam SDIV_SEL  = 8;      // CLKOUTD = 21.09MHz (must be even, 2~128)

wire gw_vcc = 1'b1;
wire gw_gnd = 1'b0;
wire clkoutp_o;
wire clkoutd3_o;

PLLVR #(
    .FCLKIN        ("27"),
    .DYN_IDIV_SEL  ("false"),
    .IDIV_SEL      (IDIV_SEL),
    .DYN_FBDIV_SEL ("false"),
    .FBDIV_SEL     (FBDIV_SEL),
    .DYN_ODIV_SEL  ("false"),
    .ODIV_SEL      (ODIV_SEL),
    .PSDA_SEL      ("0000"),
    .DYN_DA_EN     ("false"),
    .DUTYDA_SEL    ("1000"),
    .CLKOUT_FT_DIR (1'b1),
    .CLKOUTP_FT_DIR(1'b1),
    .CLKOUT_DLY_STEP   (0),
    .CLKOUTP_DLY_STEP  (0),
    .CLKFB_SEL     ("internal"),
    .CLKOUT_BYPASS ("false"),
    .CLKOUTP_BYPASS("false"),
    .CLKOUTD_BYPASS("false"),
    .DYN_SDIV_SEL  (SDIV_SEL),
    .CLKOUTD_SRC   ("CLKOUT"),
    .CLKOUTD3_SRC  ("CLKOUT"),
    .DEVICE        ("GW1NSR-4C")
) pll_inst (
    .CLKOUT  (clkout),
    .LOCK    (lock),
    .CLKOUTP (clkoutp_o),
    .CLKOUTD (clkoutd),
    .CLKOUTD3(clkoutd3_o),
    .RESET   (gw_gnd),
    .RESET_P (gw_gnd),
    .CLKIN   (clkin),
    .CLKFB   (gw_gnd),
    .FBDSEL  ({gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .IDSEL   ({gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .ODSEL   ({gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .PSDA    ({gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .DUTYDA  ({gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .FDLY    ({gw_gnd,gw_gnd,gw_gnd,gw_gnd}),
    .VREN    (gw_vcc)
);

endmodule
