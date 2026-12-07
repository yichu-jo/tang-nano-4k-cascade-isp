# 640x480 NumPy CPU Baseline vs Tang Nano 4K FPGA

- **Host Environment**: Windows-11-10.0.26200-SP0 | CPU: `Intel64 Family 6 Model 183 Stepping 1, GenuineIntel` (24 logical cores)
- **Runtime**: Python 3.14.4 | NumPy 2.5.4
- **Workload**: `640x480` RGB565 synthetic frame (`307,200` pixels/frame), `warmup=5`, `iters=30`

| Mode | CPU Mean (ms) | CPU p95 (ms) | CPU p99 (ms) | CPU Jitter std (ms) | CPU FPS | FPGA Rate / Latency |
|---|---:|---:|---:|---:|---:|---|
| 01 Grayscale (BT.601) | 6.710 | 7.246 | 7.319 | 0.264 | 149.0 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 02 Adaptive Binary | 5.968 | 6.825 | 7.185 | 0.428 | 167.6 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 03 Invert | 0.257 | 0.262 | 0.266 | 0.003 | 3891.1 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 04 Pseudo-Color | 6.361 | 7.433 | 8.200 | 0.560 | 157.2 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 05 Mean 3x3 | 9.980 | 10.629 | 10.689 | 0.428 | 100.2 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 06 Gaussian 3x3 | 8.569 | 9.062 | 9.357 | 0.333 | 116.7 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 07 Sobel Adaptive | 13.945 | 15.016 | 15.258 | 0.565 | 71.7 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 08 Dilate 3x3 | 6.990 | 7.340 | 7.590 | 0.233 | 143.1 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 09 Erode 3x3 | 7.305 | 8.256 | 9.488 | 0.640 | 136.9 | 60-61 fps (<= 1 frame, 0 OS jitter) |
| 10/11 Hist + CDF Eq | 7.543 | 8.217 | 8.314 | 0.373 | 132.6 | 60-61 fps (<= 1 frame, 0 OS jitter) |

## Interpretation & Methodology Boundary
- **What this proves**: Even on a desktop x86 CPU running vectorized NumPy, window/histogram modes show millisecond-level execution latency and OS scheduling jitter (`p99` tail), whereas the 4K-LUT FPGA processes pixels deterministically on the fly at line rate (`60-61 fps`, <= 1 frame buffering boundary) with zero OS jitter.
- **What this does NOT claim**: Desktop NumPy (single-process Python wrapper + C vector loops) is not an apples-to-apples energy/cost baseline against an embedded MCU/SoC, and `op_sobel_adaptive` approximates the RTL's per-pixel IIR tracker with vectorized frame/line reductions. Therefore we report raw latency, jitter, and FPS directly rather than inflating a marketing speedup factor.
