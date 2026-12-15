"""Automated RTL regression suite (Icarus Verilog + Python bit-exact golden models)."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from golden_model import (
    hist_eq_display_golden,
    hist_eq_golden,
    pre_pixel_golden,
    rgb565_to_y,
    stage1_filter_golden,
    win3x3_golden,
)
from sim_utils import BUILD_DIR, OUT_DIR, RTL_ROOT, SIM_DIR, ensure_dirs, run_sim


def _write_hex(path: Path, arr: np.ndarray) -> None:
    flat = arr.reshape(-1)
    with path.open("w", encoding="ascii") as f:
        for v in flat:
            f.write(f"{int(v) & 0xFFFF:04x}\n")


def _read_hex(path: Path, shape: tuple[int, ...]) -> np.ndarray:
    vals = [int(line.strip(), 16) for line in path.read_text(encoding="ascii").splitlines() if line.strip()]
    return np.array(vals, dtype=np.uint16).reshape(shape)


def _rgb565_to_rgb888(arr: np.ndarray) -> np.ndarray:
    w = arr.astype(np.uint32)
    r5 = (w >> 11) & 0x1F
    g6 = (w >> 5) & 0x3F
    b5 = w & 0x1F
    r8 = ((r5 << 3) | (r5 >> 2)).astype(np.uint8)
    g8 = ((g6 << 2) | (g6 >> 4)).astype(np.uint8)
    b8 = ((b5 << 3) | (b5 >> 2)).astype(np.uint8)
    return np.stack([r8, g8, b8], axis=-1)


def _make_synthetic_scene(height: int = 24, width: int = 640, seed: int = 42, salt_pepper: bool = False) -> np.ndarray:
    """Rich test frame with gradients, checkerboard, sharp edges, and optional salt-and-pepper noise."""
    rng = np.random.default_rng(seed)
    y_idx, x_idx = np.mgrid[0:height, 0:width]
    r = ((x_idx * 255) // (width - 1)).astype(np.uint8)
    g = ((y_idx * 255) // max(1, height - 1)).astype(np.uint8)
    b = (((x_idx // 16 + y_idx // 4) % 2) * 200 + 20).astype(np.uint8)
    box = (x_idx >= 300) & (x_idx <= 340) & (y_idx >= 6) & (y_idx <= 18)
    r[box] = 255
    g[box] = 255
    b[box] = 255
    noise_mask = x_idx > 480
    r[noise_mask] = rng.integers(0, 256, size=r[noise_mask].shape, dtype=np.uint8)
    if salt_pepper:
        sp = rng.random((height, width))
        salt = sp < 0.025
        pepper = (sp >= 0.025) & (sp < 0.05)
        r[salt] = g[salt] = b[salt] = 255
        r[pepper] = g[pepper] = b[pepper] = 0
    return (((r.astype(np.uint16) >> 3) << 11) | ((g.astype(np.uint16) >> 2) << 5) | (b.astype(np.uint16) >> 3))


def _make_lowlight_banded_scene(height: int = 48, width: int = 640) -> np.ndarray:
    """Low-light frame with row DC banding, edges, specular highlight, and flat dark region."""
    frame = np.zeros((height, width), dtype=np.uint16)
    for y in range(height):
        base = 24 + (14 if (y % 2 == 0) else 0)
        if y >= 34:
            base = 16
        row_y = np.full(width, base, dtype=np.uint16)
        if 8 <= y <= 30:
            row_y[100:220] += 80
            row_y[360:460] += 60
        if y == 14:
            row_y[500] = 255
        row_y = np.clip(row_y, 0, 255)
        frame[y] = ((row_y >> 3) << 11) | ((row_y >> 2) << 5) | (row_y >> 3)
    return frame


def test_cam_dvp() -> None:
    out = run_sim(
        "tb_cam_dvp",
        [SIM_DIR / "tb_cam_dvp.v", RTL_ROOT / "cam" / "cam_dvp.v"],
    )
    assert "PASS: tb_cam_dvp" in out


def test_pre_pixel() -> None:
    ensure_dirs()
    rng = np.random.default_rng(123)
    modes = [0, 1, 2, 3, 4, 13, 14, 15]
    thrs = [0, 64, 128, 200, 255]

    vecs = []
    expected = []
    for m in modes:
        for thr in (thrs if m == 2 else [128]):
            pix = rng.integers(0, 65536, size=64, dtype=np.uint16)
            pix[:4] = np.array([0x0000, 0xFFFF, 0xF800, 0x07E0], dtype=np.uint16)
            # Include low-luma pixels (Y=4..15) to verify R==B==G neutral packing
            pix[4:8] = np.array([0x0020, 0x0821, 0x0841, 0x1082], dtype=np.uint16)
            exp = pre_pixel_golden(m, thr, pix)
            for p, e in zip(pix, exp):
                vecs.append((m, thr, int(p)))
                expected.append(int(e))

    in_hex = BUILD_DIR / "pre_pixel_in.hex"
    out_hex = BUILD_DIR / "pre_pixel_out.hex"
    with in_hex.open("w", encoding="ascii") as f:
        for m, thr, p in vecs:
            f.write(f"{m:x} {thr:02x} {p:04x}\n")

    out = run_sim(
        "tb_pre_pixel",
        [
            SIM_DIR / "tb_pre_pixel.v",
            RTL_ROOT / "proc" / "rgb2gray.v",
            RTL_ROOT / "proc" / "pre_pixel.v",
        ],
        plusargs=[f"+IN_HEX={in_hex.as_posix()}", f"+OUT_HEX={out_hex.as_posix()}"],
    )
    assert "PASS: tb_pre_pixel" in out
    actual = _read_hex(out_hex, (len(expected),))
    np.testing.assert_array_equal(actual, np.array(expected, dtype=np.uint16))


def test_stage1_filter_all_modes_and_split() -> None:
    ensure_dirs()
    scene_sp = _make_synthetic_scene(height=24, width=640, seed=99, salt_pepper=True)
    y_in = rgb565_to_y(scene_sp)

    for tag, pre_mode, split in [
        ("p0_bypass", 0, 0),
        ("p1_gauss", 1, 0),
        ("p1_gauss_split", 1, 1),
        ("p2_median", 2, 0),
        ("p2_median_split", 2, 1),
        ("p3_erode", 3, 0),
        ("p3_erode_split", 3, 1),
    ]:
        in_hex = BUILD_DIR / f"s1_{tag}_in.hex"
        out_hex = BUILD_DIR / f"s1_{tag}_out.hex"
        _write_hex(in_hex, scene_sp)

        out = run_sim(
            "tb_stage1_filter",
            [
                SIM_DIR / "tb_stage1_filter.v",
                RTL_ROOT / "proc" / "rgb2gray.v",
                RTL_ROOT / "proc" / "linebuf_3x3.v",
                RTL_ROOT / "proc" / "stage1_filter.v",
            ],
            plusargs=[
                f"+PRE_MODE={pre_mode}",
                f"+SPLIT={split}",
                "+LINES=24",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_HEX={out_hex.as_posix()}",
            ],
        )
        assert "PASS: tb_stage1_filter" in out
        actual = _read_hex(out_hex, (24, 640)).astype(np.uint8)
        expected = stage1_filter_golden(pre_mode, split, y_in)
        np.testing.assert_array_equal(actual, expected, err_msg=f"Stage-1 mismatch in {tag}")


def test_win3x3_all_modes_and_split() -> None:
    ensure_dirs()
    scene_a = _make_synthetic_scene(height=24, width=640)
    scene_b = _make_lowlight_banded_scene(height=48, width=640)

    cases = [
        ("m5_s0", 5, 0, 128, scene_a),
        ("m5_s1", 5, 1, 128, scene_a),
        ("m6_s0", 6, 0, 128, scene_a),
        ("m7_s0", 7, 0, 128, scene_a),
        ("m7_s1", 7, 1, 128, scene_a),
        ("m7_lowlight", 7, 0, 128, scene_b),
        ("m8_s0", 8, 0, 128, scene_a),
        ("m8_thr64", 8, 0, 64, scene_a),
        ("m9_s0", 9, 0, 128, scene_a),
        ("m9_s1", 9, 1, 128, scene_a),
        ("m9_thr192", 9, 0, 192, scene_a),
    ]

    for tag, mode, split, thr, frame in cases:
        lines = frame.shape[0]
        in_hex = BUILD_DIR / f"win_{tag}_in.hex"
        out_hex = BUILD_DIR / f"win_{tag}_out.hex"
        _write_hex(in_hex, frame)

        out = run_sim(
            "tb_win3x3",
            [
                SIM_DIR / "tb_win3x3.v",
                RTL_ROOT / "proc" / "rgb2gray.v",
                RTL_ROOT / "proc" / "linebuf_3x3.v",
                RTL_ROOT / "proc" / "win3x3.v",
            ],
            plusargs=[
                f"+MODE={mode}",
                f"+SPLIT={split}",
                f"+THR={thr}",
                f"+LINES={lines}",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_HEX={out_hex.as_posix()}",
            ],
        )
        assert "PASS: tb_win3x3" in out

        actual = _read_hex(out_hex, (lines, 640))
        expected = win3x3_golden(mode, split, frame, thresh=thr)
        np.testing.assert_array_equal(
            actual,
            expected,
            err_msg=f"Bit mismatch in win3x3 case {tag}",
        )


def test_hist_eq_walk_and_modes() -> None:
    ensure_dirs()
    scene = _make_synthetic_scene(height=32, width=640)
    black = np.zeros((16, 640), dtype=np.uint16)
    white = np.full((16, 640), 0xFFFF, dtype=np.uint16)

    for tag, frame, exp_thr in [
        ("scene", scene, None),
        ("black", black, 0),
        ("white", white, 255),
    ]:
        lines = frame.shape[0]
        in_hex = BUILD_DIR / f"hist_{tag}_in.hex"
        bar_hex = BUILD_DIR / f"hist_{tag}_bar.hex"
        eq_hex = BUILD_DIR / f"hist_{tag}_eq.hex"
        _write_hex(in_hex, frame)

        out = run_sim(
            "tb_hist_eq",
            [
                SIM_DIR / "tb_hist_eq.v",
                RTL_ROOT / "proc" / "rgb2gray.v",
                RTL_ROOT / "proc" / "hist_eq.v",
            ],
            plusargs=[
                f"+LINES={lines}",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_BAR_HEX={bar_hex.as_posix()}",
                f"+OUT_EQ_HEX={eq_hex.as_posix()}",
            ],
        )
        m = re.search(r"PASS: tb_hist_eq PK_BIN=(\d+) THR=(\d+)", out)
        assert m is not None, f"Unexpected stdout:\n{out}"
        rtl_pk, rtl_thr = int(m.group(1)), int(m.group(2))

        g = hist_eq_golden(frame)
        assert rtl_pk == g["pk_bin"], f"{tag}: pk_bin {rtl_pk} != {g['pk_bin']}"
        assert rtl_thr == g["mean_thr"], f"{tag}: thr {rtl_thr} != {g['mean_thr']}"
        if exp_thr is not None:
            assert rtl_thr == exp_thr

        actual_bar = _read_hex(bar_hex, (lines, 640))
        exp_bar = hist_eq_display_golden(frame, g["eq_map"], g["bar4"], mode=10)
        np.testing.assert_array_equal(actual_bar, exp_bar, err_msg=f"{tag} Mode 10 mismatch")
        # Verify clean black gutter on cols 512..639
        assert np.all(actual_bar[:, 512:] == 0)

        actual_eq = _read_hex(eq_hex, (lines, 640))
        exp_eq = hist_eq_display_golden(frame, g["eq_map"], g["bar4"], mode=11)
        np.testing.assert_array_equal(actual_eq, exp_eq, err_msg=f"{tag} Mode 11 mismatch")


def test_cascade_e2e_pipelines() -> None:
    """Verify full isp_cascade_subsys + dual_key_ctrl across 2-stage cascades and mid-frame glitch."""
    ensure_dirs()
    scene_sp = _make_synthetic_scene(height=24, width=640, seed=77, salt_pepper=True)
    y_raw = rgb565_to_y(scene_sp)

    srcs = [
        SIM_DIR / "tb_cascade_e2e.v",
        RTL_ROOT / "proc" / "dual_key_ctrl.v",
        RTL_ROOT / "proc" / "rgb2gray.v",
        RTL_ROOT / "proc" / "linebuf_3x3.v",
        RTL_ROOT / "proc" / "stage1_filter.v",
        RTL_ROOT / "proc" / "pre_pixel.v",
        RTL_ROOT / "proc" / "win3x3.v",
        RTL_ROOT / "proc" / "hist_eq.v",
        RTL_ROOT / "proc" / "isp_cascade_subsys.v",
    ]

    for tag, mode, pre_mode, split in [
        ("med_sobel", 7, 2, 0),       # P2 Median -> 07 Sobel
        ("open_morph", 8, 3, 0),      # P3 Erode -> 08 Dilate = Morphological Opening
        ("med_gray_sp", 1, 2, 1),     # P2 Median -> 01 Gray with Stage-1 split
        ("gauss_erode_sp", 9, 1, 1),  # P1 Gauss -> 09 Erode with Stage-2 split
    ]:
        in_hex = BUILD_DIR / f"casc_{tag}_in.hex"
        out_hex = BUILD_DIR / f"casc_{tag}_out.hex"
        _write_hex(in_hex, scene_sp)

        out = run_sim(
            "tb_cascade_e2e",
            srcs,
            plusargs=[
                f"+MODE={mode}",
                f"+PRE={pre_mode}",
                f"+SPLIT={split}",
                "+LINES=24",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_HEX={out_hex.as_posix()}",
            ],
        )
        assert "PASS: tb_cascade_e2e" in out
        actual = _read_hex(out_hex, (24, 640))

        # Compute expected cascade output (Stage 1 split only for pixel modes 1/2/4)
        s1_split = split if mode in (1, 2, 4) else 0
        y_s1 = stage1_filter_golden(pre_mode, s1_split, y_raw)
        if mode in (1, 2, 4):
            expected = pre_pixel_golden(mode, 128, scene_sp, y_override=y_s1)
        else:
            expected = win3x3_golden(mode, split, thresh=128, y_override=y_s1)
        np.testing.assert_array_equal(actual, expected, err_msg=f"Cascade mismatch in {tag}")


def test_key_ctrl() -> None:
    out = run_sim(
        "tb_key_ctrl",
        [SIM_DIR / "tb_key_ctrl.v", RTL_ROOT / "proc" / "key_ctrl.v"],
    )
    assert "PASS: tb_key_ctrl" in out


def test_uart_tx() -> None:
    out = run_sim(
        "tb_uart_tx",
        [SIM_DIR / "tb_uart_tx.v", RTL_ROOT / "proc" / "uart_tx.v"],
    )
    assert "PASS: tb_uart_tx" in out


def test_sccb_bringup_and_runtime() -> None:
    out = run_sim(
        "tb_sccb",
        [
            SIM_DIR / "tb_sccb.v",
            RTL_ROOT / "cam" / "sccb_master.v",
            RTL_ROOT / "cam" / "ov5640_regs_rom.v",
            RTL_ROOT / "cam" / "ov5640_sccb.v",
        ],
        timeout=90,
    )
    assert "PASS: tb_sccb" in out


def test_osd_digit() -> None:
    out = run_sim(
        "tb_osd_digit",
        [SIM_DIR / "tb_osd_digit.v", RTL_ROOT / "proc" / "osd_digit.v"],
    )
    assert "PASS: tb_osd_digit" in out


def test_rst_sync_and_pll_glitch_immunity() -> None:
    out = run_sim(
        "tb_rst_cdc",
        [
            SIM_DIR / "tb_rst_cdc.v",
            RTL_ROOT / "proc" / "rst_sync.v",
            RTL_ROOT / "proc" / "key_ctrl.v",
        ],
    )
    assert "PASS: tb_rst_cdc" in out


def test_crc8() -> None:
    out = run_sim(
        "tb_crc8",
        [SIM_DIR / "tb_crc8.v", RTL_ROOT / "proc" / "crc8.v"],
    )
    assert "PASS: tb_crc8" in out


def test_telemetry_v2_end_to_end() -> None:
    out = run_sim(
        "tb_telemetry_v2",
        [
            SIM_DIR / "tb_telemetry_v2.v",
            RTL_ROOT / "proc" / "telemetry_subsys.v",
            RTL_ROOT / "proc" / "crc8.v",
            RTL_ROOT / "proc" / "uart_tx.v",
        ],
    )
    assert "PASS: tb_telemetry_v2" in out


def test_generate_visual_comparison() -> None:
    """Generate composite PNG showcasing v3 cascade pipelines and noise suppression."""
    ensure_dirs()
    height = 48
    scene_sp = _make_synthetic_scene(height=height, width=640, seed=7, salt_pepper=True)
    in_hex = BUILD_DIR / "vis_v3_in.hex"
    _write_hex(in_hex, scene_sp)

    srcs = [
        SIM_DIR / "tb_cascade_e2e.v",
        RTL_ROOT / "proc" / "dual_key_ctrl.v",
        RTL_ROOT / "proc" / "rgb2gray.v",
        RTL_ROOT / "proc" / "linebuf_3x3.v",
        RTL_ROOT / "proc" / "stage1_filter.v",
        RTL_ROOT / "proc" / "pre_pixel.v",
        RTL_ROOT / "proc" / "win3x3.v",
        RTL_ROOT / "proc" / "hist_eq.v",
        RTL_ROOT / "proc" / "isp_cascade_subsys.v",
    ]

    panels: list[tuple[str, np.ndarray]] = [("00 Noisy Input (5% Salt&Pepper)", scene_sp)]
    for label, mode, pre_mode, split in [
        ("P0+01 Split / Raw vs No-Denoise", 1, 0, 0),
        ("P2+01 Split (Left=Raw, Right=Median 3x3)", 1, 2, 1),
        ("P0+07 Sobel Without Pre-Filter (Noise Corrupts)", 7, 0, 0),
        ("P2+07 Cascade: Median 3x3 -> Sobel (Clean Edges)", 7, 2, 0),
        ("P3+08 Cascade: Erode -> Dilate (Morph Opening)", 8, 3, 0),
    ]:
        out_hex = BUILD_DIR / f"vis_v3_{mode}_{pre_mode}_{split}.hex"
        run_sim(
            "tb_cascade_e2e",
            srcs,
            plusargs=[
                f"+MODE={mode}",
                f"+PRE={pre_mode}",
                f"+SPLIT={split}",
                f"+LINES={height}",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_HEX={out_hex.as_posix()}",
            ],
        )
        panels.append((label, _read_hex(out_hex, (height, 640))))

    scale_y = 2
    pad_label = 22
    tile_h = height * scale_y + pad_label
    canvas = Image.new("RGB", (640, tile_h * len(panels)), (24, 24, 28))
    draw = ImageDraw.Draw(canvas)
    for idx, (title, arr) in enumerate(panels):
        rgb = _rgb565_to_rgb888(arr)
        img = Image.fromarray(rgb, mode="RGB").resize((640, height * scale_y), Image.NEAREST)
        y0 = idx * tile_h
        draw.text((8, y0 + 4), title, fill=(230, 230, 230))
        canvas.paste(img, (0, y0 + pad_label))

    out_png = OUT_DIR / "sim_verify_modes.png"
    canvas.save(out_png)
    assert out_png.is_file() and out_png.stat().st_size > 1000
