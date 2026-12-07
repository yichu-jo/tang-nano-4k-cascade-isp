"""Bit-exact Python/NumPy golden models matching b68 RTL semantics."""

from __future__ import annotations

import numpy as np


def rgb565_to_y(w: int | np.ndarray) -> int | np.ndarray:
    """Exact BT.601 integer luminance used in pre_pixel, win3x3, and hist_eq."""
    if isinstance(w, np.ndarray):
        w_u32 = w.astype(np.uint32)
        r5 = (w_u32 >> 11) & 0x1F
        g6 = (w_u32 >> 5) & 0x3F
        b5 = w_u32 & 0x1F
        r8 = (r5 << 3) | (r5 >> 2)
        g8 = (g6 << 2) | (g6 >> 4)
        b8 = (b5 << 3) | (b5 >> 2)
        ysum = r8 * 77 + g8 * 150 + b8 * 29
        return ((ysum >> 8) & 0xFF).astype(np.uint8)
    r5 = (w >> 11) & 0x1F
    g6 = (w >> 5) & 0x3F
    b5 = w & 0x1F
    r8 = (r5 << 3) | (r5 >> 2)
    g8 = (g6 << 2) | (g6 >> 4)
    b8 = (b5 << 3) | (b5 >> 2)
    return ((r8 * 77 + g8 * 150 + b8 * 29) >> 8) & 0xFF


def gray8_to_rgb565(y: int | np.ndarray) -> int | np.ndarray:
    if isinstance(y, np.ndarray):
        yu = y.astype(np.uint16)
        return ((yu >> 3) << 11) | ((yu >> 2) << 5) | (yu >> 3)
    return (((y >> 3) & 0x1F) << 11) | (((y >> 2) & 0x3F) << 5) | ((y >> 3) & 0x1F)


def pseudo_color(y: int) -> int:
    band = (y >> 5) & 0x7
    lut = (
        (0 << 11) | (0 << 5) | 31,
        (0 << 11) | (20 << 5) | 31,
        (0 << 11) | (42 << 5) | 20,
        (0 << 11) | (63 << 5) | 0,
        (12 << 11) | (63 << 5) | 0,
        (31 << 11) | (42 << 5) | 0,
        (31 << 11) | (0 << 5) | 0,
        (31 << 11) | (0 << 5) | 16,
    )
    return lut[band]


def pre_pixel_golden(mode: int, thr: int, words: np.ndarray) -> np.ndarray:
    """Bit-exact golden model for prj/m3_camera/src/proc/pre_pixel.v."""
    flat = words.reshape(-1)
    out = np.zeros_like(flat, dtype=np.uint16)
    for i, w_np in enumerate(flat):
        w = int(w_np)
        y = int(rgb565_to_y(w))
        if mode == 1:
            out[i] = gray8_to_rgb565(y)
        elif mode == 2:
            out[i] = 0xFFFF if y >= thr else 0x0000
        elif mode == 3:
            out[i] = (~w) & 0xFFFF
        elif mode == 4:
            out[i] = pseudo_color(y)
        else:
            out[i] = w & 0xFFFF
    return out.reshape(words.shape)


def _s20(val: int) -> int:
    val &= 0xFFFFF
    return val - 0x100000 if (val & 0x80000) else val


def win3x3_golden(
    mode: int,
    split: int,
    frame_rgb565: np.ndarray,
    thresh: int = 0x80,
    hblank_clks: int = 16,
) -> np.ndarray:
    """Clock-exact golden model for prj/m3_camera/src/proc/win3x3.v.

    Matches the exact clock-by-clock behavior of win3x3.v (including de_d[3]
    output strobe, 2-PCLK-per-word cadence, and H-blank sync edge timing).
    """
    height, width = frame_rgb565.shape
    assert width == 640

    buf = np.zeros((3, 1024), dtype=np.uint8)
    q = [0, 0, 0]
    ta = tb = tc = 0
    ba = bb = bc = 0
    c0 = c1 = 0
    xc = 0
    phase = 0
    ln = 0

    href_d1 = href_d2 = 0
    vs_d1 = vs_d2 = 0

    a_s9 = a_corner = a_edge = a_ctr = 0
    a_gxp = a_gxm = a_gyp = a_gym = 0
    a_rm0 = a_rm1 = a_rm2 = a_mn0 = a_mn1 = a_mn2 = 0
    a_val = 0
    sl0 = sl1 = 0

    gx_avg = 0
    gy_avg = 0
    gy_en = 1

    b_box_r = b_gauss_r = b_max9_r = b_min9_r = b_ctr = 0
    b_mag = 0
    b_val = 0

    mag_ref = 2040
    line_pk = 0

    de_d = 0
    o_data = 0
    o_de = 0
    captured = []

    def step_clk(i_de: int, i_href: int, i_vsync: int, i_data: int) -> None:
        nonlocal q, ta, tb, tc, ba, bb, bc, c0, c1, xc, phase, ln
        nonlocal href_d1, href_d2, vs_d1, vs_d2
        nonlocal a_s9, a_corner, a_edge, a_ctr
        nonlocal a_gxp, a_gxm, a_gyp, a_gym
        nonlocal a_rm0, a_rm1, a_rm2, a_mn0, a_mn1, a_mn2, a_val, sl0, sl1
        nonlocal gx_avg, gy_avg, gy_en
        nonlocal b_box_r, b_gauss_r, b_max9_r, b_min9_r, b_ctr, b_mag, b_val
        nonlocal mag_ref, line_pk, de_d, o_data, o_de

        if o_de:
            captured.append(o_data)

        line_done = 1 if (href_d2 == 1 and href_d1 == 0) else 0
        frame_done = 1 if (vs_d1 == 1 and vs_d2 == 0) else 0

        y_now = int(rgb565_to_y(i_data))
        y_use = (0xFF if y_now >= thresh else 0x00) if mode >= 8 else y_now

        ph_top = 2 if phase == 0 else phase - 1
        ph_bot = 0 if phase == 2 else phase + 1
        tap_top = q[ph_top]
        tap_bot = q[ph_bot]

        w00, w01, w02 = bc, bb, ba
        w10, w11, w12 = tc, tb, ta
        w20, w21, w22 = c1, c0, y_use

        r0 = w00 + w01 + w02
        r1 = w10 + w11 + w12
        r2 = w20 + w21 + w22
        g_corner = w00 + w02 + w20 + w22
        g_edge = w01 + w10 + w12 + w21
        gxp = w02 + (w12 << 1) + w22
        gxm = w00 + (w10 << 1) + w20
        gyp = w20 + (w21 << 1) + w22
        gym = w00 + (w01 << 1) + w02

        rm0 = max(w00, w01, w02)
        rm1 = max(w10, w11, w12)
        rm2 = max(w20, w21, w22)
        mn0 = min(w00, w01, w02)
        mn1 = min(w10, w11, w12)
        mn2 = min(w20, w21, w22)

        win_valid = 1 if (ln >= 2 and xc >= 2) else 0

        # Stage B combinational
        box = ((a_s9 * 7282) >> 16) & 0xFF
        gauss = ((a_corner + (a_edge << 1) + (a_ctr << 2)) >> 4) & 0xFF
        gx_a = abs(a_gxp - a_gxm)
        gy_a = abs(a_gyp - a_gym)
        max9 = max(a_rm0, a_rm1, a_rm2)
        min9 = min(a_mn0, a_mn1, a_mn2)

        gxf = _s20(gx_a << 8)
        gyf = _s20(gy_a << 8)
        gxd = _s20(gxf - gx_avg)
        gyd = _s20(gyf - gy_avg)
        gxs = _s20((gxd >> 12) + ((gxd >> 11) & 1))
        gys = _s20((gyd >> 12) + ((gyd >> 11) & 1))

        gx_mean = (gx_avg >> 8) & 0x7FF
        gy_floor = (gy_avg >> 8) & 0x7FF
        gy_gate = (gx_mean << 2) + 32
        gy_thr = gy_floor << 1
        gy_use = (gy_a - gy_thr) if (gy_en and gy_a > gy_thr) else 0
        mag = gx_a + gy_use

        # Stage C combinational
        cut = 0xFFF if mag_ref < 96 else (mag_ref - (mag_ref >> 2))
        mu = (b_mag - cut) if b_mag > cut else 0
        mag_use = mu << 2
        if mag_ref <= 45:
            sc = mag_use << 3
        elif mag_ref <= 181:
            sc = mag_use << 1
        elif mag_ref <= 724:
            sc = mag_use >> 1
        else:
            sc = mag_use >> 3
        sobel = 0xFF if sc > 255 else (sc & 0xFF)

        if mode == 5:
            res8 = b_box_r
        elif mode == 6:
            res8 = b_gauss_r
        elif mode == 7:
            res8 = sobel
        elif mode == 8:
            res8 = b_max9_r
        else:
            res8 = b_min9_r

        shown = b_ctr if sl1 else res8
        wout = gray8_to_rgb565(shown) if b_val else 0

        # Non-blocking sequential updates
        href_d1_n, href_d2_n = i_href, href_d1
        vs_d1_n, vs_d2_n = i_vsync, vs_d1

        raddr = (xc + 1) if xc < 639 else 0
        q_next = [int(buf[0, raddr]), int(buf[1, raddr]), int(buf[2, raddr])]

        if frame_done:
            xc_n, phase_n, ln_n = 0, 0, 0
        elif line_done:
            xc_n = 0
            phase_n = 0 if phase == 2 else phase + 1
            ln_n = ln + 1 if ln < 4 else ln
        elif i_de and xc != 0x3FF:
            xc_n = xc + 1
            phase_n, ln_n = phase, ln
        else:
            xc_n, phase_n, ln_n = xc, phase, ln

        if i_de and xc < 640:
            buf[phase, xc] = y_use

        if frame_done or line_done:
            c1 = c0 = 0
            tc = tb = ta = 0
            bc = bb = ba = 0

        if i_de:
            a_ctr_old = a_ctr
            a_val_old = a_val
            sl0_old = sl0

            if not (frame_done or line_done):
                c1, c0 = c0, y_use
                tc, tb, ta = tb, ta, tap_top
                bc, bb, ba = bb, ba, tap_bot

            a_s9 = r0 + r1 + r2
            a_corner = g_corner
            a_edge = g_edge
            a_ctr = w11
            a_gxp, a_gxm, a_gyp, a_gym = gxp, gxm, gyp, gym
            a_rm0, a_rm1, a_rm2 = rm0, rm1, rm2
            a_mn0, a_mn1, a_mn2 = mn0, mn1, mn2
            a_val = win_valid
            sl0 = 1 if (split and xc <= 320) else 0

            if a_val_old:
                gx_avg = _s20(gx_avg + gxs)
                gy_avg = _s20(gy_avg + gys)

            b_box_r, b_gauss_r, b_max9_r, b_min9_r = box, gauss, max9, min9
            b_ctr = a_ctr_old
            b_mag = mag
            b_val = a_val_old
            sl1 = sl0_old

        if line_done:
            gy_en = 1 if gy_floor < gy_gate else 0
            if line_pk > mag_ref:
                mag_ref = mag_ref + ((line_pk - mag_ref) >> 4)
            else:
                mag_ref = mag_ref - ((mag_ref - line_pk) >> 4)
            line_pk = 0
        elif i_de and b_val and b_mag > line_pk:
            line_pk = b_mag

        o_data = wout
        o_de = (de_d >> 3) & 1
        de_d = ((de_d << 1) | i_de) & 0xF

        href_d1, href_d2 = href_d1_n, href_d2_n
        vs_d1, vs_d2 = vs_d1_n, vs_d2_n
        q = q_next
        xc, phase, ln = xc_n, phase_n, ln_n

    # Match tb_win3x3 clock schedule exactly:
    # 1. VSYNC pulse (4 clocks high, 4 clocks low)
    for _ in range(4):
        step_clk(0, 0, 1, 0)
    for _ in range(4):
        step_clk(0, 0, 0, 0)

    # 2. Active lines
    for y in range(height):
        for x in range(width):
            w = int(frame_rgb565[y, x])
            step_clk(1, 1, 0, w)
            step_clk(0, 1, 0, w)
        for _ in range(hblank_clks):
            step_clk(0, 0, 0, 0)

    # 3. Flush trailing o_de
    for _ in range(8):
        step_clk(0, 0, 0, 0)

    return np.array(captured, dtype=np.uint16).reshape(height, width)


def hist_eq_golden(frame_rgb565: np.ndarray) -> dict:
    """Bit-exact golden model for prj/m3_camera/src/proc/hist_eq.v walk & modes."""
    height, width = frame_rgb565.shape
    counts = np.zeros(256, dtype=np.int64)
    y_img = rgb565_to_y(frame_rgb565)
    # Every 8th column (xc[2:0] == 0)
    sampled = y_img[:, ::8].reshape(-1)
    for val in sampled:
        counts[int(val)] += 1

    pix_cnt = int(sampled.size)
    cdf = 0
    eq_map = np.zeros(256, dtype=np.uint8)
    bar4 = np.zeros(256, dtype=np.uint8)
    prev_map = 0
    pk_cnt = 0
    pk_bin = 0
    map_sum = 0

    div_denom = 1 if pix_cnt == 0 else pix_cnt
    for k in range(256):
        c = int(counts[k])
        if (c & 0x1FFF) > pk_cnt:
            pk_cnt = c & 0x1FFF
            pk_bin = k
        cdf += c
        m = ((cdf * 255) // div_denom) & 0xFF
        eq_map[k] = m
        dlt = m - prev_map
        bar4[k] = 15 if dlt >= 15 else dlt
        prev_map = m
        map_sum += m

    q_val = (map_sum * 256) // 255
    q_hi = (q_val >> 8) & 0xFF
    round_bit = 0 if (q_val & 0x80) else 1
    mean_thr = (255 - q_hi + round_bit) & 0xFF

    return {
        "counts": counts,
        "pix_cnt": pix_cnt,
        "eq_map": eq_map,
        "bar4": bar4,
        "pk_bin": pk_bin,
        "mean_thr": mean_thr,
    }


def hist_eq_display_golden(
    frame_rgb565: np.ndarray,
    eq_map: np.ndarray,
    bar4: np.ndarray,
    mode: int,
) -> np.ndarray:
    """Clock-exact display readout golden model for Mode 10 (bar) and Mode 11 (eq)."""
    height, width = frame_rgb565.shape
    assert width == 640

    xc = 0
    ln = 0
    xc_s = 0
    acc_bin = 0
    acc_pipe = 0
    bin_pd = 0
    own_d1 = own_d2 = own_d3 = 0
    bar_hold = 0
    map_addr = 0xFF
    q_eq = 0
    q_bar = 0
    eq_r = 0
    d1 = d2 = 0
    o_data = 0
    o_de = 0
    captured = []

    def step_clk(i_de: int, i_data: int) -> None:
        nonlocal xc, ln, xc_s, acc_bin, acc_pipe, bin_pd
        nonlocal own_d1, own_d2, own_d3, bar_hold, map_addr
        nonlocal q_eq, q_bar, eq_r, d1, d2, o_data, o_de

        if o_de:
            captured.append(o_data)

        y_now = int(rgb565_to_y(i_data))
        want_bar = 1 if mode == 10 else 0
        acc_en = 1 if (i_de and (xc & 7) == 0) else 0
        c0de = acc_en
        acc_hold = 1 if acc_pipe != 0 else 0
        acc_we = 1 if (acc_pipe & 4) else 0
        ram_we = acc_we
        bar_addr = (xc_s >> 1) & 0xFF

        if ram_we:
            rd_addr = acc_bin
        elif acc_hold:
            rd_addr = acc_bin
        elif c0de:
            rd_addr = y_now
        elif want_bar:
            rd_addr = bar_addr
        else:
            rd_addr = bin_pd

        bar_own = 1 if (want_bar and not ram_we and not acc_hold and not c0de) else 0
        ln_f = ln - 480 if ln >= 480 else ln
        above = 479 - ln_f
        bar_h = bar_hold << 5
        g_hist = 0xFFFF if above < bar_h else 0x0000
        g_eq = int(gray8_to_rgb565(q_eq))

        # Sequential updates
        q_eq_n = int(eq_map[rd_addr])
        q_bar_n = int(bar4[rd_addr])
        xc_s_n = xc
        if i_de:
            bin_pd_n = y_now
            if xc == 639:
                xc_n = 0
                ln_n = ln + 1 if ln < 959 else ln
            else:
                xc_n = xc + 1
                ln_n = ln
        else:
            bin_pd_n = bin_pd
            xc_n, ln_n = xc, ln

        if acc_en:
            acc_bin_n = y_now
            acc_pipe_n = 1
        else:
            acc_bin_n = acc_bin
            acc_pipe_n = (acc_pipe << 1) & 0x7

        if own_d1 and own_d2 and own_d3 and bar_addr != map_addr:
            bar_hold_n = q_bar
            map_addr_n = bar_addr
        else:
            bar_hold_n = bar_hold
            map_addr_n = map_addr

        own_d1_n, own_d2_n, own_d3_n = bar_own, own_d1, own_d2
        eq_r_n = g_eq
        d1_n = i_de
        d2_n = d1
        o_data_n = g_hist if want_bar else eq_r
        o_de_n = d2

        q_eq, q_bar = q_eq_n, q_bar_n
        xc, ln, xc_s = xc_n, ln_n, xc_s_n
        bin_pd = bin_pd_n
        acc_bin, acc_pipe = acc_bin_n, acc_pipe_n
        bar_hold, map_addr = bar_hold_n, map_addr_n
        own_d1, own_d2, own_d3 = own_d1_n, own_d2_n, own_d3_n
        eq_r, d1, d2 = eq_r_n, d1_n, d2_n
        o_data, o_de = o_data_n, o_de_n

    # Match drive_frame in tb_hist_eq.v: 6 idle clocks, lines with 16 H-blank, 18 trailing
    for _ in range(6):
        step_clk(0, 0)
    for y in range(height):
        for x in range(width):
            w = int(frame_rgb565[y, x])
            step_clk(1, w)
            step_clk(0, w)
        for _ in range(16):
            step_clk(0, 0)
    for _ in range(18):
        step_clk(0, 0)

    return np.array(captured, dtype=np.uint16).reshape(height, width)
