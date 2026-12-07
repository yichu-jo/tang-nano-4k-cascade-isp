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


def _make_synthetic_scene(height: int = 24, width: int = 640, seed: int = 42) -> np.ndarray:
    """Rich test frame with gradients, checkerboard, sharp edges, and dark/bright bands."""
    rng = np.random.default_rng(seed)
    y_idx, x_idx = np.mgrid[0:height, 0:width]
    r = ((x_idx * 255) // (width - 1)).astype(np.uint8)
    g = ((y_idx * 255) // max(1, height - 1)).astype(np.uint8)
    b = (((x_idx // 16 + y_idx // 4) % 2) * 200 + 20).astype(np.uint8)
    # Sharp white box across split boundary (col 300..340)
    box = (x_idx >= 300) & (x_idx <= 340) & (y_idx >= 6) & (y_idx <= 18)
    r[box] = 255
    g[box] = 255
    b[box] = 255
    # Add some random texture on right side
    noise_mask = x_idx > 480
    r[noise_mask] = rng.integers(0, 256, size=r[noise_mask].shape, dtype=np.uint8)
    return (((r.astype(np.uint16) >> 3) << 11) | ((g.astype(np.uint16) >> 2) << 5) | (b.astype(np.uint16) >> 3))


def _make_lowlight_banded_scene(height: int = 48, width: int = 640) -> np.ndarray:
    """Low-light frame with row DC banding, edges, specular highlight, and flat dark region."""
    frame = np.zeros((height, width), dtype=np.uint16)
    for y in range(height):
        # Alternating row DC offset to trigger gy row-banding floor
        base = 24 + (14 if (y % 2 == 0) else 0)
        if y >= 34:
            # Flat low-gradient tail to exercise mag_ref < 96 absolute floor
            base = 16
        row_y = np.full(width, base, dtype=np.uint16)
        if 8 <= y <= 30:
            # Real edges in middle rows
            row_y[100:220] += 80
            row_y[360:460] += 60
        if y == 14:
            # Single specular outlier pixel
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
        # Verify border blacking on lines 0..1 and columns 0..1
        assert np.all(actual[:2, :] == 0)
        assert np.all(actual[:, :2] == 0)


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

        actual_eq = _read_hex(eq_hex, (lines, 640))
        exp_eq = hist_eq_display_golden(frame, g["eq_map"], g["bar4"], mode=11)
        np.testing.assert_array_equal(actual_eq, exp_eq, err_msg=f"{tag} Mode 11 mismatch")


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
            RTL_ROOT / "proc" / "crc8.v",
            RTL_ROOT / "proc" / "uart_tx.v",
        ],
    )
    assert "PASS: tb_telemetry_v2" in out


def test_generate_visual_comparison() -> None:
    """Generate a composite PNG showing simulated RTL outputs across modes."""
    ensure_dirs()
    height = 48
    scene = _make_synthetic_scene(height=height, width=640, seed=7)
    in_hex = BUILD_DIR / "vis_in.hex"
    _write_hex(in_hex, scene)

    panels: list[tuple[str, np.ndarray]] = [("00 Original", scene)]

    # Mode 04 pseudo-color via tb_pre_pixel
    pp_in = BUILD_DIR / "vis_pp_in.hex"
    pp_out = BUILD_DIR / "vis_pp_out.hex"
    with pp_in.open("w", encoding="ascii") as f:
        for p in scene.reshape(-1):
            f.write(f"4 80 {int(p):04x}\n")
    run_sim(
        "tb_pre_pixel",
        [
            SIM_DIR / "tb_pre_pixel.v",
            RTL_ROOT / "proc" / "rgb2gray.v",
            RTL_ROOT / "proc" / "pre_pixel.v",
        ],
        plusargs=[f"+IN_HEX={pp_in.as_posix()}", f"+OUT_HEX={pp_out.as_posix()}"],
    )
    panels.append(("04 Pseudo-Color", _read_hex(pp_out, (height, 640))))

    # Mode 07 Sobel split & Mode 08 Dilate via tb_win3x3
    for label, mode, split in [("07 Sobel (Split)", 7, 1), ("08 Dilate", 8, 0)]:
        out_hex = BUILD_DIR / f"vis_m{mode}.hex"
        run_sim(
            "tb_win3x3",
            [
                SIM_DIR / "tb_win3x3.v",
                RTL_ROOT / "proc" / "rgb2gray.v",
                RTL_ROOT / "proc" / "win3x3.v",
            ],
            plusargs=[
                f"+MODE={mode}",
                f"+SPLIT={split}",
                f"+LINES={height}",
                f"+IN_HEX={in_hex.as_posix()}",
                f"+OUT_HEX={out_hex.as_posix()}",
            ],
        )
        panels.append((label, _read_hex(out_hex, (height, 640))))

    # Mode 11 Hist Eq via tb_hist_eq
    bar_hex = BUILD_DIR / "vis_bar.hex"
    eq_hex = BUILD_DIR / "vis_eq.hex"
    run_sim(
        "tb_hist_eq",
        [
            SIM_DIR / "tb_hist_eq.v",
            RTL_ROOT / "proc" / "rgb2gray.v",
            RTL_ROOT / "proc" / "hist_eq.v",
        ],
        plusargs=[
            f"+LINES={height}",
            f"+IN_HEX={in_hex.as_posix()}",
            f"+OUT_BAR_HEX={bar_hex.as_posix()}",
            f"+OUT_EQ_HEX={eq_hex.as_posix()}",
        ],
    )
    panels.append(("11 Hist Equalization", _read_hex(eq_hex, (height, 640))))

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
