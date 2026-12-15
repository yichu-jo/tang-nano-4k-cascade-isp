# 640x480 NumPy CPU Baseline vs Tang Nano 4K FPGA

- **Host Environment**: Windows-11-10.0.26200-SP0 | CPU: `Intel64 Family 6 Model 183 Stepping 1, GenuineIntel` (24 logical cores)
- **Runtime**: Python 3.14.4 | NumPy 2.5.4
- **Workload**: `640x480` RGB565 synthetic frame (`307,200` pixels/frame), `warmup=5`, `iters=30`

| Mode | CPU Mean (ms) | CPU p95 (ms) | CPU p99 (ms) | CPU Jitter std (ms) | CPU FPS | FPGA Rate / Latency |
|---|---:|---:|---:|---:|---:|---|
| 01 Grayscale (BT.601) | 6.680 | 7.313 | 8.256 | 0.457 | 149.7 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 02 Adaptive Binary | 5.594 | 5.916 | 6.163 | 0.211 | 178.8 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 03 Invert | 0.096 | 0.100 | 0.107 | 0.005 | 10406.5 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 04 Pseudo-Color | 6.068 | 6.544 | 6.602 | 0.240 | 164.8 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 05 Mean 3x3 | 9.897 | 10.766 | 11.114 | 0.471 | 101.0 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 06 Gaussian 3x3 | 8.349 | 8.856 | 8.934 | 0.250 | 119.8 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 07 Sobel Adaptive | 13.711 | 14.394 | 14.934 | 0.466 | 72.9 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 08 Dilate 3x3 | 6.930 | 7.516 | 7.691 | 0.290 | 144.3 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 09 Erode 3x3 | 6.937 | 7.420 | 7.479 | 0.240 | 144.1 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 10/11 Hist + CDF Eq | 7.180 | 7.849 | 7.930 | 0.346 | 139.3 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| Stage-1 P2 Median 3x3 | 25.193 | 30.210 | 33.060 | 3.112 | 39.7 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| v3 Cascade P2+07 (Median -> Sobel) | 35.918 | 45.434 | 50.078 | 4.322 | 27.8 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| v3 Cascade P3+08 (Morph Opening) | 8.134 | 8.755 | 13.664 | 1.511 | 122.9 | 60-61 fps (<= 1 frame, 0 OS jitter) |

## Interpretation & Methodology Boundary
- **What this proves**: Even on a desktop x86 CPU running vectorized NumPy, window, median, and dual-stage cascade modes (`P2+07` Median -> Sobel, `P3+08` Morph Opening) show multi-millisecond execution latency and OS scheduling jitter (`p99` tail), whereas the v3 dual-stage 4K-LUT FPGA processes cascading 3x3 neighborhoods deterministically on the fly at line rate (`60-61 fps`, <= 1 frame buffering boundary) with zero OS jitter.
- **What this does NOT claim**: Desktop NumPy (single-process Python wrapper + C vector loops) is not an apples-to-apples energy/cost baseline against an embedded MCU/SoC, `op_median_3x3` uses `np.partition` rather than an open-loop C sort network, and `op_sobel_adaptive` approximates the RTL's per-pixel IIR tracker with vectorized frame/line reductions. Therefore we report raw latency, jitter, and FPS directly rather than inflating a marketing speedup factor.
