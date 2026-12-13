"""Bit-exact Python/NumPy golden models matching v3 Cascade ISP RTL semantics."""

from __future__ import annotations

import numpy as np


def rgb565_to_y(w: int | np.ndarray) -> int | np.ndarray:
    """Exact BT.601 integer luminance used in rgb2gray.v."""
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
    """Neutral 5-bit balanced grayscale RGB565 packing (eliminates low-luma green snow)."""
    if isinstance(y, np.ndarray):
        g5 = (y.astype(np.uint16) >> 3) & 0x1F
        return (g5 << 11) | (g5 << 6) | g5
    g5 = (int(y) >> 3) & 0x1F
    return (g5 << 11) | (g5 << 6) | g5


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


def pre_pixel_golden(mode: int, thr: int, words: np.ndarray, y_override: np.ndarray | None = None) -> np.ndarray:
    """Bit-exact golden model for prj/m3_camera/src/proc/pre_pixel.v."""
    flat = words.reshape(-1)
    y_flat = y_override.reshape(-1) if y_override is not None else None
    out = np.zeros_like(flat, dtype=np.uint16)
    for i, w_np in enumerate(flat):
        w = int(w_np)
        y = int(y_flat[i]) if y_flat is not None else int(rgb565_to_y(w))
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


def _linebuf_windows(y_arr: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build exact 3x3 replicate-clamped row windows matching linebuf_3x3.v:
    row 0 -> [0,0,0], row 1 -> [0,0,1], row r>=2 -> [r-2,r-1,r]; cols [max(0,c-1), c, min(W-1,c+1)].
    """
    h, w = y_arr.shape
    r0_idx = np.array([0 if r <= 1 else r - 2 for r in range(h)])
    r1_idx = np.array([0 if r == 0 else r - 1 for r in range(h)])
    r2_idx = np.arange(h)

    y_r0 = y_arr[r0_idx, :]
    y_r1 = y_arr[r1_idx, :]
    y_r2 = y_arr[r2_idx, :]

    def horiz(row_mat: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        left = np.concatenate([row_mat[:, :1], row_mat[:, :-1]], axis=1).astype(np.int32)
        mid = row_mat.astype(np.int32)
        right = np.concatenate([row_mat[:, 1:], row_mat[:, -1:]], axis=1).astype(np.int32)
        return left, mid, right

    return horiz(y_r0), horiz(y_r1), horiz(y_r2)  # type: ignore[return-value]


def stage1_filter_golden(pre_mode: int, split: int, y_in: np.ndarray) -> np.ndarray:
    """Bit-exact golden model for prj/m3_camera/src/proc/stage1_filter.v (uint8 array)."""
    y_u8 = y_in.astype(np.uint8)
    if pre_mode == 0:
        return y_u8.copy()

    (w00, w01, w02), (w10, w11, w12), (w20, w21, w22) = _linebuf_windows(y_u8)

    if pre_mode == 1:
        gsum = (w00 + w02 + w20 + w22) + ((w01 + w10 + w12 + w21) << 1) + (w11 << 2)
        filt = (gsum >> 4) & 0xFF
    elif pre_mode == 2:
        stack = np.stack([w00, w01, w02, w10, w11, w12, w20, w21, w22], axis=0)
        filt = np.median(stack, axis=0).astype(np.int32)
    else:
        stack = np.stack([w00, w01, w02, w10, w11, w12, w20, w21, w22], axis=0)
        filt = np.min(stack, axis=0).astype(np.int32)

    out = filt.copy()
    if split:
        out[:, :320] = w11[:, :320]
    return out.astype(np.uint8)


def win3x3_golden(
    mode: int,
    split: int,
    frame_rgb565: np.ndarray | None = None,
    thresh: int = 0x80,
    y_override: np.ndarray | None = None,
) -> np.ndarray:
    """Bit-exact golden model for upgraded 1-BSRAM symmetric-border v3 win3x3.v."""
    y_in = y_override.astype(np.uint8) if y_override is not None else rgb565_to_y(frame_rgb565).astype(np.uint8)
    h, width = y_in.shape
    assert width == 640

    is_morph = mode >= 8
    if is_morph:
        y_pack = ((y_in.astype(np.uint8) & 0xFE) | (y_in >= thresh).astype(np.uint8)).astype(np.uint8)
    else:
        y_pack = y_in

    (w00, w01, w02), (w10, w11, w12), (w20, w21, w22) = _linebuf_windows(y_pack)
    ctr_tap = (w11 & 0xFE) if is_morph else w11

    if mode == 5:
        s9 = w00 + w01 + w02 + w10 + w11 + w12 + w20 + w21 + w22
        res8 = ((s9 * 7282) >> 16) & 0xFF
    elif mode == 6:
        gxp = w02 + (w12 << 1) + w22
        gxm = w00 + (w10 << 1) + w20
        cmid = w01 + (w11 << 1) + w21
        res8 = ((gxp + gxm + (cmid << 1)) >> 4) & 0xFF
    elif mode == 8:
        mask = (w00 | w01 | w02 | w10 | w11 | w12 | w20 | w21 | w22) & 1
        res8 = mask * 255
    elif mode == 9:
        mask = (w00 & w01 & w02 & w10 & w11 & w12 & w20 & w21 & w22) & 1
        res8 = mask * 255
    else:
        # Mode 7: Sobel with row-band IIR floor removal and per-line peak slow tracker
        gxp = w02 + (w12 << 1) + w22
        gxm = w00 + (w10 << 1) + w20
        gyp = w20 + (w21 << 1) + w22
        gym = w00 + (w01 << 1) + w02
        gxa = np.abs(gxp - gxm)
        gya = np.abs(gyp - gym)

        # Stage D: Sobel magnitude & Stage-C->D registered mag_ref update at c_eol
        res8 = np.zeros((h, width), dtype=np.int32)
        gx_avg = 0
        gy_avg = 0
        gy_en = 1
        mag_ref = 2040
        for r in range(h):
            line_pk = 0
            for c in range(width):
                gx_cur = int(gxa[r, c])
                gy_cur = int(gya[r, c])

                gxf = _s20(gx_cur << 8)
                gyf = _s20(gy_cur << 8)
                gxd = _s20(gxf - gx_avg)
                gyd = _s20(gyf - gy_avg)
                gxs = _s20((gxd >> 12) + ((gxd >> 11) & 1))
                gys = _s20((gyd >> 12) + ((gyd >> 11) & 1))

                gx_mean = (gx_avg >> 8) & 0x7FF
                gy_floor = (gy_avg >> 8) & 0x7FF
                gy_gate = (gx_mean << 2) + 32
                gy_thr = gy_floor << 1
                gy_use = (gy_cur - gy_thr) if (gy_en and gy_cur > gy_thr) else 0
                mag = gx_cur + gy_use

                eol_pk = line_pk
                if c == width - 1:
                    eol_pk = mag if mag > line_pk else line_pk
                    gy_en = 1 if gy_floor < gy_gate else 0
                elif mag > line_pk:
                    line_pk = mag

                gx_avg = _s20(gx_avg + gxs)
                gy_avg = _s20(gy_avg + gys)

                cut = 0xFFF if mag_ref < 96 else (mag_ref - (mag_ref >> 2))
                mu = (mag - cut) if mag > cut else 0
                mag_use = mu << 2
                if mag_ref <= 45:
                    sc = mag_use << 3
                elif mag_ref <= 181:
                    sc = mag_use << 1
                elif mag_ref <= 724:
                    sc = mag_use >> 1
                else:
                    sc = mag_use >> 3
                res8[r, c] = 0xFF if sc > 255 else (sc & 0xFF)

                if c == width - 1:
                    if eol_pk > mag_ref:
                        mag_ref = mag_ref + ((eol_pk - mag_ref) >> 4)
                    else:
                        mag_ref = mag_ref - ((mag_ref - eol_pk) >> 4)

    shown = res8.copy()
    if split:
        shown[:, :320] = ctr_tap[:, :320]
    return gray8_to_rgb565(shown).astype(np.uint16)


def hist_eq_golden(frame_rgb565: np.ndarray | None = None, y_override: np.ndarray | None = None) -> dict:
    """Bit-exact golden model for v3 100% full-pixel dual-BSRAM hist_eq.v."""
    y_img = y_override.astype(np.uint8) if y_override is not None else rgb565_to_y(frame_rgb565).astype(np.uint8)
    counts = np.bincount(y_img.reshape(-1), minlength=256).astype(np.int64)

    pix_cnt = int(y_img.size)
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
        if c > pk_cnt:
            pk_cnt = c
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
    y_override: np.ndarray | None = None,
) -> np.ndarray:
    """Bit-exact display output golden model for dual-BSRAM v3 Mode 10 (bar) and Mode 11 (eq)."""
    y_img = y_override.astype(np.uint8) if y_override is not None else rgb565_to_y(frame_rgb565).astype(np.uint8)
    height, width = y_img.shape
    assert width == 640

    if mode == 11:
        mapped = eq_map[y_img]
        return gray8_to_rgb565(mapped).astype(np.uint16)

    # Mode 10: 256 bins across cols 0..511 (2 px per bin), cols 512..639 clean black gutter
    out = np.zeros((height, width), dtype=np.uint16)
    bins_x = np.arange(512) >> 1
    bar_h = bar4[bins_x].astype(np.int32) << 5  # [512]
    rows = np.arange(height)
    ln_f = np.where(rows >= 480, rows - 480, rows)
    above = (479 - ln_f)[:, None]  # [H, 1]
    out[:, :512] = np.where(above < bar_h[None, :], 0xFFFF, 0x0000).astype(np.uint16)
    return out
