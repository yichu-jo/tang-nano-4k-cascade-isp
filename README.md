# FPGA 实时图像预处理与自诊断视觉前端系统（Tang Nano 4K）

> 基于高云 **GW1NSR-LV4CQN48PC6/I5**（4608 LUT / 10 BSRAM / SiP 内嵌 64 Mbit HyperRAM）的实时机器视觉前端：完成 **OV5640 采集 → 写侧硬件图像预处理 → SiP HyperRAM 帧缓冲 → 800×480 HDMI + OSD 输出 → UART CRC-8 遥测与故障自诊断** 全链路。

- **`main` 分支 / Tag `v1.0-b68-competition`**：竞赛最终交付基线（build 68）。
- **`feat/v2-engineering` 分支**：面向企业工程标准的重构演进版（自动化 RTL 仿真与 CI、X 态清零、分时钟域复位与 PLL 抗抖动、自适应形态学、VFB/PLL 故障监测 + CRC-8/帧序号遥测、640×480 软件基线对照）。

---

## 1. 系统架构与数据流

```text
  OV5640 (640x480 RGB565, 8-bit DVP, SCCB)
     │
     ▼
  cam_dvp.v ──► rgb2gray.v (共享 BT.601 灰度前端)
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   pre_pixel.v   win3x3.v    hist_eq.v
   (00~04 逐像素) (05~09 3x3) (10~11 消隐期直方图/CDF)
        │           │           │
        └─────┬─────┴─────┬─────┘
              ▼           │  thr_now (自适应均值阈值 -> 02/08/09 档)
   Video_Frame_Buffer_Top + SiP HyperRAM (159 MHz / 79.5 MHz DMA)
     │  ▲ O_vin0_fifo_full / O_vout0_fifo_empty -> 跨时钟域故障捕获
     ▼
   syn_gen.v (800x480@60) + OSD 自诊断叠加 (6状态块/进度条/4x字模/四色标志格)
     │
     ▼
   DVI_TX_Top (TMDS 168.75 MHz) ──► HDMI 显示器

  [I_clk 27 MHz 控制与遥测域]
   ├─ key_ctrl.v  : 单键三手势（短按换档 / 0.6s 冻结 / 2.4s 分屏）
   ├─ ov5640_sccb : 376 项同步 ROM 初始化 + 运行时 0x3820/0x3821 镜像翻转
   ├─ rst_sync.v  : 分时钟域异步复位同步释放 + tmds_lock 迟滞防抖（解耦控制域）
   └─ uart_tx.v + crc8.v : 115200-8N1 每帧 8 字节定长包（0x5A + seq + fault + CRC-8）
```

### 四组异步/互斥时钟域
| 时钟域 | 频率 / 周期 | 来源 | 负责模块 |
| --- | --- | --- | --- |
| `I_clk` | 27.000 MHz (37.037 ns) | 板载晶振 (Pin 45) | 按键手势、SCCB、VSYNC 测帧率、故障汇总、UART v2、系统复位 |
| `PIXCLK` | 约束 41.667 MHz (24.0 ns) | OV5640 像素时钟 (Pin 41) | `cam_dvp`、`rgb2gray`、`pre_pixel`、`win3x3`、`hist_eq`、VFB 写端口 |
| `serial_clk` / `pix_clk` / `xclk_cam` | 168.75 / 33.75 / 21.09 MHz | `pll_tmds` (`PLLVR`) + `CLKDIV(/5)` | TMDS 串化、`syn_gen`、OSD、VFB 读端口、传感器 `XCLK` |
| `mem_gclk` / `mem_hclk` | 159.0 / 79.5 MHz | `GW_PLLVR` + HyperRAM `CLKDIV` | SiP HyperRAM 控制器 PHY、VFB DMA 读写仲裁 |

---

## 2. 15 档工作模式总览（第 12 档自检已退役跳过）

| 档位 | 模式名称 | 实现模块 / 原理说明 |
| --- | --- | --- |
| `00` | 原图直通 | RGB565 经帧缓冲直接输出 |
| `01` | 灰度 | 共享 `rgb2gray` BT.601 整数加权 `(77R+150G+29B)>>8` |
| `02` | 自适应二值化 | 阈值取自 `hist_eq` 消隐期均值推导 `thr_now` |
| `03` | 反色 | RGB565 按位取反 |
| `04` | 伪彩 | 8 段亮度伪彩色查找表 |
| `05` | 均值滤波 | 三行 BSRAM 模 3 轮转 3×3 窗口，`*7282>>16` 免除法（支持分屏） |
| `06` | 高斯滤波 | `[1,2,1;2,4,2;1,2,1]>>4`（支持分屏） |
| `07` | Sobel 边缘 | 行带直流噪声对消 + 舍入修正 IIR + 逐行峰值慢跟踪自适应量程（支持分屏） |
| `08` | 形态学膨胀 | 3×3 最大值（v2 已接入动态阈值 `thr_now`，支持分屏） |
| `09` | 形态学腐蚀 | 3×3 最小值（v2 已接入动态阈值 `thr_now`，支持分屏） |
| `10` | 亮度直方图 | 单 BSRAM 1/8 抽样 256 桶统计，消隐期计算 4-bit 柱高 |
| `11` | 直方图均衡 | 29 步恢复式除法求 CDF 均衡映射，下一帧生效 |
| `13~15` | 垂直翻转 / 水平镜像 / 叠加 | 运行时 SCCB 写 OV5640 `0x3820` / `0x3821` 寄存器 |

---

## 3. v1 (b68 竞赛基线) vs v2 (工程化演进版) 量化对比

| 对比维度 | v1 (`v1.0-b68-competition`) | v2 (`feat/v2-engineering`) |
| --- | --- | --- |
| **自动化 RTL 仿真** | 无现役回归测试 | **16/16 `pytest` 通过**（8 个自研模块 + 复位抗抖动 + CRC-8 + UART v2 + 上位机解析器，全 X-clean 无 TB 初始化 hack） |
| **CI 流程** | 无 | GitHub Actions 自动安装 `iverilog` 运行 `pytest -v sim/` |
| **灰度前端与形态学** | 三处独立编写 BT.601 表达式；08/09 固定阈值 128 | 显式抽离共享 [rgb2gray.v](prj/m3_camera/src/proc/rgb2gray.v)；08/09 复用动态 `thr_now` |
| **复位与 CDC 架构** | `tmds_lock & mem_lock` 连坐全局异步复位（快速换档偶发归 00） | [rst_sync.v](prj/m3_camera/src/proc/rst_sync.v) 分三域异步复位同步释放；`tmds_lock` 4-bit 迟滞滤波；`mode_cam`/`split_cam` 统一两拍 CDC |
| **FIFO/PLL 异常可观测** | `O_vin0_fifo_full` / `O_vout0_fifo_empty` 悬空 | Toggle-CDC 跨时钟域单周期脉冲捕获 + `pll_unlock` / `cfg_err` / `~init_calib` |
| **UART 遥测协议** | 6 字节 `0xA5` + XOR 校验，无帧序号与故障字 | 8 字节 `0x5A` + `fault` + 8-bit `seq` + **CRC-8/SMBus**（Pin 48，上位机实时统计 `bad_crc` 与 `seq_drops`） |
| **Logic / Register / CLS** | 4099 (89%) / 2046 (57%) / 2213 (97%) | 4213 (92%) / 2106 (59%) / 2232 (97%) |
| **BSRAM / DSP** | 10/10 (100%) / 2.5/8 (32%) | 10/10 (100%) / 2.5/8 (32%) |
| **Setup / Hold 违例** | **0 / 0** | **0 / 0**（无 `TA1117` 告警） |
| **`mem_hclk` 实际 Fmax** | 79.760 MHz（需求 79.498，余量 +0.33%） | **80.769 MHz**（需求 79.498，**余量 +1.60%**） |
| **`PIXCLK` / `pix_clk` / `I_clk` Fmax** | 44.856 / 48.584 / 75.596 MHz | **42.399 / 46.816 / 70.869 MHz** |

---

## 4. 软件基线对比（640×480）

在同源 640×480 RGB565 测试帧下运行 [bench/sw_baseline.py](bench/sw_baseline.py)（详细环境与方法边界见 [bench/benchmark_results.md](bench/benchmark_results.md)）：
- 桌面 24 逻辑核 x86 CPU 上跑向量化 NumPy，`07 Sobel Adaptive` 单帧平均 **13.945 ms（p99 15.258 ms，抖动 std 0.565 ms，71.7 fps）**，`05 Mean 3x3` 平均 **9.980 ms（100.2 fps）**，`10/11 Hist+CDF Eq` 平均 **7.543 ms**；
- 本 4K-LUT FPGA 以确定性硬件流水线在像素流入同时完成算子，维持 **60~61 fps**（架构延迟 ≤ 1 帧、零操作系统调度抖动）。

---

## 5. 快速复现命令

```powershell
# 1. 运行全部 RTL 仿真与上位机回归测试（需先安装 iverilog + numpy/pillow/pytest）
pytest -v sim/

# 2. 使用高云云源命令行一键综合、布局布线与静态时序签收（产出 impl/pnr/m3_live.fs）
cd prj/m3_live
gw_sh build.tcl

# 3. 运行 640x480 NumPy CPU 基线对比脚本
python bench/sw_baseline.py

# 4. 启动 v2 实时串口遥测采集与曲线（默认 8 字节 CRC-8；加 --v1 可兼容 b68 旧码流）
python prj/m3_live/host/uart_curve.py COM7
```

---

## 6. 仓库目录导航

- [prj/m3_live/](prj/m3_live/)：权威交付与 v2 工程配置（`.gprj`/`.cst`/`.sdc`/`build.tcl`）、上位机 `host/` 与实测 CSV 日志。
- [prj/m3_camera/src/](prj/m3_camera/src/)：全部自研 RTL（`top_m3.v`、`cam/`、`proc/`）与官方 IP。
- [sim/](sim/)：Icarus Verilog 测试平台、Python 位精确 Golden Model、主机解析单测与可视化输出。
- [bench/](bench/)：640×480 软件基线测试脚本与实测报告。
- [report/](report/)：技术文档与 [项目复盘与简历_企业版.md](report/项目复盘与简历_企业版.md)。
- [提交件/](提交件/)：竞赛原始提交成品归档（保持 `v1.0-b68-competition` 口径不动）。

---

## 7. 已知边界与下一步演进方向
- **仍受器件余量限制**：CLS 已达 97%、BSRAM 10/10，且无空闲 3.3V GPIO（Pin 13 为 1.8V Bank），故当前未在 Tang Nano 4K 上强行加 `uart_rx` 下行控制或真乒乓双缓冲。
- **VFB 写侧无反压（Backpressure）**：M3 已消除“静默丢失不可观测”的盲区（一旦 `O_vin0_fifo_full` 置高即通过 UART `fault[0]` 告警），但受限于厂商加密 VFB 接口本身无 `ready` 信号，若向 Tang Primer 20K / Zynq 迁移，建议升级为全 AXI4-Stream 级联流水线 + DDR3 真双缓冲。
