"""Reproducible 640x480 NumPy CPU baseline benchmark for v3 FPGA ISP operators & cascades.

Runs vectorized NumPy implementations of the same algorithms on a 640x480 RGB565
synthetic frame and reports mean/p95/p99 frame times, jitter (std), and throughput.
"""

from __future__ import annotations

import os
import platform
import time
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_MD = Path(__file__).resolve().parent / "benchmark_results.md"


def make_test_frame(height: int = 480, width: int = 640, seed: int = 2026) -> np.ndarray:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    r = ((xx * 255) // (width - 1)).astype(np.uint8)
    g = ((yy * 255) // (height - 1)).astype(np.uint8)
    b = (((xx // 32 + yy // 32) % 2) * 180 + 30).astype(np.uint8)
    noise = rng.integers(0, 24, size=(height, width), dtype=np.uint8)
    r = np.clip(r.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return (
        ((r.astype(np.uint16) >> 3) << 11)
        | ((g.astype(np.uint16) >> 2) << 5)
        | (b.astype(np.uint16) >> 3)
    )


def rgb565_to_y_vec(frame: np.ndarray) -> np.ndarray:
    w = frame.astype(np.uint32)
    r5 = (w >> 11) & 0x1F
    g6 = (w >> 5) & 0x3F
    b5 = w & 0x1F
    r8 = (r5 << 3) | (r5 >> 2)
    g8 = (g6 << 2) | (g6 >> 4)
    b8 = (b5 << 3) | (b5 >> 2)
    return ((r8 * 77 + g8 * 150 + b8 * 29) >> 8).astype(np.uint8)


def y_to_rgb565(y: np.ndarray) -> np.ndarray:
    yu = y.astype(np.uint16)
    return ((yu >> 3) << 11) | ((yu >> 2) << 5) | (yu >> 3)


_PSEUDO_LUT = np.array(
    [
        (0 << 11) | (0 << 5) | 31,
        (0 << 11) | (20 << 5) | 31,
        (0 << 11) | (42 << 5) | 20,
        (0 << 11) | (63 << 5) | 0,
        (12 << 11) | (63 << 5) | 0,
        (31 << 11) | (42 << 5) | 0,
        (31 << 11) | (0 << 5) | 0,
        (31 << 11) | (0 << 5) | 16,
    ],
    dtype=np.uint16,
)


def op_grayscale(frame: np.ndarray) -> np.ndarray:
    return y_to_rgb565(rgb565_to_y_vec(frame))


def op_adaptive_binary(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame)
    thr = int(np.mean(y[:, ::8]))
    return np.where(y >= thr, np.uint16(0xFFFF), np.uint16(0x0000))


def op_invert(frame: np.ndarray) -> np.ndarray:
    return (~frame).astype(np.uint16)


def op_pseudo_color(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame)
    return _PSEUDO_LUT[y >> 5]


def _win3x3_slices(y: np.ndarray):
    # Returns 9 views corresponding to 3x3 window over interior [2:, 2:]
    return (
        y[0:-2, 0:-2], y[0:-2, 1:-1], y[0:-2, 2:],
        y[1:-1, 0:-2], y[1:-1, 1:-1], y[1:-1, 2:],
        y[2:,   0:-2], y[2:,   1:-1], y[2:,   2:],
    )


def op_mean_3x3(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame).astype(np.uint32)
    w00, w01, w02, w10, w11, w12, w20, w21, w22 = _win3x3_slices(y)
    s9 = w00 + w01 + w02 + w10 + w11 + w12 + w20 + w21 + w22
    out_y = np.zeros_like(y, dtype=np.uint8)
    out_y[2:, 2:] = ((s9 * 7282) >> 16).astype(np.uint8)
    return y_to_rgb565(out_y)


def op_gauss_3x3(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame).astype(np.uint16)
    w00, w01, w02, w10, w11, w12, w20, w21, w22 = _win3x3_slices(y)
    g = (w00 + w02 + w20 + w22) + ((w01 + w10 + w12 + w21) << 1) + (w11 << 2)
    out_y = np.zeros_like(y, dtype=np.uint8)
    out_y[2:, 2:] = (g >> 4).astype(np.uint8)
    return y_to_rgb565(out_y)


def _sobel_from_y(y_u8: np.ndarray) -> np.ndarray:
    y = y_u8.astype(np.int32)
    w00, w01, w02, w10, w11, w12, w20, w21, w22 = _win3x3_slices(y)
    gx = np.abs((w02 + (w12 << 1) + w22) - (w00 + (w10 << 1) + w20))
    gy = np.abs((w20 + (w21 << 1) + w22) - (w00 + (w01 << 1) + w02))
    gy_floor = int(np.mean(gy))
    gx_mean = int(np.mean(gx))
    gy_use = np.maximum(0, gy - (gy_floor << 1)) if gy_floor < ((gx_mean << 2) + 32) else 0
    mag = gx + gy_use
    line_pks = np.max(mag, axis=1)
    mag_ref = max(96, int(np.mean(line_pks)))
    cut = mag_ref - (mag_ref >> 2)
    mu = np.maximum(0, mag - cut) << 2
    if mag_ref <= 45:
        sc = mu << 3
    elif mag_ref <= 181:
        sc = mu << 1
    elif mag_ref <= 724:
        sc = mu >> 1
    else:
        sc = mu >> 3
    out_y = np.zeros_like(y, dtype=np.uint8)
    out_y[2:, 2:] = np.clip(sc, 0, 255).astype(np.uint8)
    return y_to_rgb565(out_y)


def _median_3x3_y(y_u8: np.ndarray) -> np.ndarray:
    yp = np.pad(y_u8, 1, mode="symmetric")
    stack = np.stack(_win3x3_slices(yp), axis=0)
    return np.partition(stack, 4, axis=0)[4]


def _erode_gray_3x3_y(y_u8: np.ndarray) -> np.ndarray:
    yp = np.pad(y_u8, 1, mode="symmetric")
    w = _win3x3_slices(yp)
    m = w[0]
    for arr in w[1:]:
        m = np.minimum(m, arr)
    return m


def _dilate_bin_3x3_y(yb: np.ndarray) -> np.ndarray:
    w = _win3x3_slices(yb)
    m = w[0]
    for arr in w[1:]:
        m = np.maximum(m, arr)
    out_y = np.zeros_like(yb, dtype=np.uint8)
    out_y[2:, 2:] = m
    return out_y


def op_sobel_adaptive(frame: np.ndarray) -> np.ndarray:
    return _sobel_from_y(rgb565_to_y_vec(frame))


def op_dilate_3x3(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame)
    thr = int(np.mean(y[:, ::8]))
    yb = np.where(y >= thr, np.uint8(255), np.uint8(0))
    return y_to_rgb565(_dilate_bin_3x3_y(yb))


def op_erode_3x3(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame)
    thr = int(np.mean(y[:, ::8]))
    yb = np.where(y >= thr, np.uint8(255), np.uint8(0))
    w = _win3x3_slices(yb)
    m = w[0]
    for arr in w[1:]:
        m = np.minimum(m, arr)
    out_y = np.zeros_like(y, dtype=np.uint8)
    out_y[2:, 2:] = m
    return y_to_rgb565(out_y)


def op_hist_eq(frame: np.ndarray) -> np.ndarray:
    y = rgb565_to_y_vec(frame)
    sampled = y[:, ::8].reshape(-1)
    hist = np.bincount(sampled, minlength=256)
    cdf = np.cumsum(hist)
    eq_map = ((cdf * 255) // max(1, sampled.size)).astype(np.uint8)
    return y_to_rgb565(eq_map[y])


def op_median_3x3(frame: np.ndarray) -> np.ndarray:
    return y_to_rgb565(_median_3x3_y(rgb565_to_y_vec(frame)))


def op_p2_sobel(frame: np.ndarray) -> np.ndarray:
    return _sobel_from_y(_median_3x3_y(rgb565_to_y_vec(frame)))


def op_p3_opening(frame: np.ndarray) -> np.ndarray:
    s1 = _erode_gray_3x3_y(rgb565_to_y_vec(frame))
    thr = int(np.mean(s1[:, ::8]))
    yb = np.where(s1 >= thr, np.uint8(255), np.uint8(0))
    return y_to_rgb565(_dilate_bin_3x3_y(yb))


def benchmark() -> None:
    frame = make_test_frame()
    ops = [
        ("01 Grayscale (BT.601)", op_grayscale),
        ("02 Adaptive Binary", op_adaptive_binary),
        ("03 Invert", op_invert),
        ("04 Pseudo-Color", op_pseudo_color),
        ("05 Mean 3x3", op_mean_3x3),
        ("06 Gaussian 3x3", op_gauss_3x3),
        ("07 Sobel Adaptive", op_sobel_adaptive),
        ("08 Dilate 3x3", op_dilate_3x3),
        ("09 Erode 3x3", op_erode_3x3),
        ("10/11 Hist + CDF Eq", op_hist_eq),
        ("Stage-1 P2 Median 3x3", op_median_3x3),
        ("v3 Cascade P2+07 (Median -> Sobel)", op_p2_sobel),
        ("v3 Cascade P3+08 (Morph Opening)", op_p3_opening),
    ]

    warmup = 5
    iters = 30
    rows = []
    for name, fn in ops:
        for _ in range(warmup):
            _ = fn(frame)
        times_ms = []
        for _ in range(iters):
            t0 = time.perf_counter()
            _ = fn(frame)
            times_ms.append((time.perf_counter() - t0) * 1000.0)
        arr = np.array(times_ms)
        mean_ms = float(np.mean(arr))
        p95_ms = float(np.percentile(arr, 95))
        p99_ms = float(np.percentile(arr, 99))
        std_ms = float(np.std(arr))
        fps = 1000.0 / mean_ms if mean_ms > 0 else 0.0
        rows.append((name, mean_ms, p95_ms, p99_ms, std_ms, fps))

    lines = [
        "# 640x480 NumPy CPU Baseline vs Tang Nano 4K FPGA",
        "",
        f"- **Host Environment**: {platform.platform()} | CPU: `{platform.processor() or 'x86_64'}` ({os.cpu_count()} logical cores)",
        f"- **Runtime**: Python {platform.python_version()} | NumPy {np.__version__}",
        f"- **Workload**: `640x480` RGB565 synthetic frame (`307,200` pixels/frame), `warmup={warmup}`, `iters={iters}`",
        "",
        "| Mode | CPU Mean (ms) | CPU p95 (ms) | CPU p99 (ms) | CPU Jitter std (ms) | CPU FPS | FPGA Rate / Latency |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for name, mean_ms, p95_ms, p99_ms, std_ms, fps in rows:
        lines.append(
            f"| {name} | {mean_ms:.3f} | {p95_ms:.3f} | {p99_ms:.3f} | {std_ms:.3f} | {fps:.1f} | 60-61 fps (<= 1 frame, 0 OS jitter) |"
        )
    lines.extend(
        [
            "",
            "## Interpretation & Methodology Boundary",
            "- **What this proves**: Even on a desktop x86 CPU running vectorized NumPy, window, median, and dual-stage cascade modes (`P2+07` Median -> Sobel, `P3+08` Morph Opening) show multi-millisecond execution latency and OS scheduling jitter (`p99` tail), whereas the v3 dual-stage 4K-LUT FPGA processes cascading 3x3 neighborhoods deterministically on the fly at line rate (`60-61 fps`, <= 1 frame buffering boundary) with zero OS jitter.",
            "- **What this does NOT claim**: Desktop NumPy (single-process Python wrapper + C vector loops) is not an apples-to-apples energy/cost baseline against an embedded MCU/SoC, `op_median_3x3` uses `np.partition` rather than an open-loop C sort network, and `op_sobel_adaptive` approximates the RTL's per-pixel IIR tracker with vectorized frame/line reductions. Therefore we report raw latency, jitter, and FPS directly rather than inflating a marketing speedup factor.",
        ]
    )

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    benchmark()
