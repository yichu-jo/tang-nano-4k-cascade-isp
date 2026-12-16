# FPGA 实时图像预处理与自诊断视觉前端系统（Tang Nano 4K）

[![RTL Regression CI](https://github.com/yichu-jo/tang-nano-4k-cascade-isp/actions/workflows/ci.yml/badge.svg?branch=feat/v3-cascade-isp)](https://github.com/yichu-jo/tang-nano-4k-cascade-isp/actions/workflows/ci.yml)

> 基于高云 **GW1NSR-LV4CQN48PC6/I5**（4608 LUT / 10 BSRAM / SiP 内嵌 64 Mbit HyperRAM）的实时机器视觉前端：完成 **OV5640 采集 → 写侧硬件图像预处理 → SiP HyperRAM 帧缓冲 → 800×480 HDMI + OSD 输出 → UART CRC-8 遥测与故障自诊断** 全链路。

- **`main` 分支 / Tag `v1.0-b68-competition`**：竞赛最终交付基线（build 68）。
- **`feat/v2-engineering` 分支**：面向企业工程标准的重构演进版（自动化 RTL 仿真与 CI、X 态清零、分时钟域复位与 PLL 抗抖动、自适应形态学、VFB/PLL 故障监测 + CRC-8/帧序号遥测、640×480 软件基线对照）。
- **`feat/v3-cascade-isp` 分支（当前）**：零成本双级联 ISP 与时序收敛升级版——利用单 BSRAM 轮转行缓存（`linebuf_3x3` 将原 3×3 模块从 3 BSRAM 压至 1 BSRAM）与共用 `10ms` 分频器 `dual_key_ctrl`，在不更换 Tang Nano 4K（4608 LUT / 10 BSRAM）的前提下腾出片上存储与逻辑空间，实现 **Stage-1 前置 3×3 滤波（`P0~P3`：Bypass / Gauss / 13-CAS 精确中值 / 灰度腐蚀）→ Stage-2 全功能处理（`01~11`，支持 `P2+07` 去噪边缘、`P3+08` 形态学开运算）**、双 BSRAM 低毛刺直方图均衡（`hist_eq`）、OSD 左边界钳位修复与 **`PIXCLK` 60.971 MHz（满足 ≥55 MHz DVP 实测速率）全时钟 0 违例收敛**。

![Tang Nano 4K v3 Hardware Showcase](./docs/figs/v3_hardware_showcase.jpg)

> **实机 HDMI 800×480@60 屏摄四宫格**：**(a)** `P2+07` 13-CAS 精确中值级联自适应 Sobel（右侧 6 绿块全亮 + `07 / 60 fps / P2` 三行复用字模 HUD）；**(b)** `PIXCLK` 收紧至 `18.0 ns`（Fmax `60.971 MHz`）深流水收敛后的 `05` 档 3×3 均值滤波（原欠约束轮廓白噪环彻底消除）；**(c)** `08` 档单 BSRAM `{y[7:1], bin}` 位打包分屏与冻结复合态（左半屏 7-bit 中性灰度、右半屏自适应二值膨胀，红色复合标志格）；**(d)** `10` 档双 BSRAM 乒乓解耦 256 桶实时直方图（右 128 列洁净黑边）。

---

## 1. 系统架构与数据流

```text
  OV5640 (640x480 RGB565, 8-bit DVP, SCCB)
     │
     ▼
  cam_dvp.v ──► rgb2gray.v (共享 BT.601 灰度前端)
                    │
                    ▼
           stage1_filter.v (Stage-1, 1 BSRAM: P0=Bypass / P1=Gauss / P2=Median 3x3 / P3=Gray Erode)
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   pre_pixel.v   win3x3.v    hist_eq.v
   (00~04 逐像素) (05~09 3x3) (10~11 双BSRAM直方图/CDF)
        │        1 BSRAM        │
        └─────┬─────┴─────┬─────┘
              ▼           │  thr_now (自适应均值阈值 -> 02/08/09 档)
   Video_Frame_Buffer_Top + SiP HyperRAM (159 MHz / 79.5 MHz DMA)
     │  ▲ O_vin0_fifo_full / O_vout0_fifo_empty -> 跨时钟域故障捕获
     ▼
   syn_gen.v (800x480@60) + disp_osd_subsys (左界黑边钳位 / 6状态块 / P0~P3 HUD / 4x字模)
     │
     ▼
   DVI_TX_Top (TMDS 168.75 MHz) ──► HDMI 显示器

  [I_clk 27 MHz 控制与遥测域]
   ├─ dual_key_ctrl.v : KEY1 短按切 P0~P3 / ≥2.4s 软复位；KEY2 短按换档 / 0.6s 冻结 / 2.4s 分屏
   ├─ ov5640_sccb     : 376 项同步 ROM 初始化 + 运行时 0x3820/0x3821 镜像翻转
   ├─ rst_sync.v      : 分时钟域异步复位同步释放 + tmds_lock 4-bit 迟滞防抖（解耦控制域）
   └─ uart_tx.v + crc8.v : 115200-8N1 每帧 8 字节包（0x5A + mode|pre|split|fz + seq + fault + CRC-8）
```

### 四组异步/互斥时钟域
| 时钟域 | 频率 / 周期 | 来源 | 负责模块 |
| --- | --- | --- | --- |
| `I_clk` | 27.000 MHz (37.037 ns) | 板载晶振 (Pin 45) | 双键手势、SCCB、VSYNC 测帧率、故障汇总、UART v3/v2、系统复位 |
| `PIXCLK` | 约束 **55.556 MHz (18.0 ns)** | OV5640 像素时钟 (Pin 41) | `cam_dvp`、`rgb2gray`、`stage1_filter`、`pre_pixel`、`win3x3`、`hist_eq`、VFB 写端口 |
| `serial_clk` / `pix_clk` / `xclk_cam` | 168.75 / 33.75 / 21.09 MHz | `pll_tmds` (`PLLVR`) + `CLKDIV(/5)` | TMDS 串化、`syn_gen`、OSD、VFB 读端口、传感器 `XCLK` |
| `mem_gclk` / `mem_hclk` | 159.0 / 79.5 MHz | `GW_PLLVR` + HyperRAM `CLKDIV` | SiP HyperRAM 控制器 PHY、VFB DMA 读写仲裁 |

---

## 2. 双级联工作模式总览（Stage-1 `P0~P3` × Stage-2 `00~15`，第 12 档跳过）

### Stage-1 前置 3×3 滤波（`KEY1` Pin 14 短按循环，长按 ≥2.4s 软复位）
| 档位 | 模式名称 | 实现原理 / 级联效果 |
| --- | --- | --- |
| `P0` | 直通 (Bypass) | 原图灰度直接送入 Stage-2（等价于单级模式） |
| `P1` | 高斯去噪 3×3 | `[1,2,1;2,4,2;1,2,1]>>4`（配合 `07` 可抑制高频噪声边缘） |
| `P2` | **精确中值 3×3** | 列内 Sort3 + 跨列网络（13 次比较器精确中值），配合 **`07` 构成 `P2+07` 椒盐去噪 Sobel** |
| `P3` | 灰度腐蚀 3×3 | 3×3 灰度最小值滤波，配合 **`08` 构成 `P3+08` 形态学开运算（先腐蚀再自适应二值膨胀）** |

### Stage-2 主处理与显示模式（`KEY2` Pin 15 短按换档 / 0.6s 冻结 / 2.4s 分屏）
| 档位 | 模式名称 | 实现模块 / 原理说明 |
| --- | --- | --- |
| `00` | 原图直通 | RGB565 经帧缓冲直接输出 |
| `01` | 灰度 | 共享 `rgb2gray` BT.601 整数加权 `(77R+150G+29B)>>8`（v3 支持 `P1~P3` 前置分屏对比） |
| `02` | 自适应二值化 | 阈值取自 `hist_eq` 消隐期均值推导 `thr_now`（可叠加 `P1~P3` 去噪分屏） |
| `03` | 反色 | RGB565 按位取反 |
| `04` | 伪彩 | 8 段亮度伪彩色查找表（支持 `P1~P3` 前置平滑） |
| `05` | 均值滤波 | 单 BSRAM 3×3 窗口四级流水 `(*7 + *57>>6)>>7`（≈`s9/9`，支持分屏） |
| `06` | 高斯滤波 | 复用 Sobel 方向和计算 `[1,2,1;2,4,2;1,2,1]>>4`（支持分屏） |
| `07` | Sobel 边缘 | 行带直流噪声对消 + 舍入修正 IIR + 逐行峰值慢跟踪自适应量程（可与 `P1/P2` 级联） |
| `08` | 形态学膨胀 | 1-bit 自适应二值 `|` 归约（保留 7-bit 灰度分屏，与 `P3` 级联构成开运算） |
| `09` | 形态学腐蚀 | 1-bit 自适应二值 `&` 归约（保留 7-bit 灰度分屏） |
| `10` | 亮度直方图 | 双 BSRAM 1/8 棋盘格抽样 256 桶统计，消隐期计算 4-bit 柱高，右 128 列洁净黑边 |
| `11` | 直方图均衡 | 29 步恢复式除法求 CDF 均衡映射，`cnt_mem`/`lut_bar_mem` 乒乓消除读-改-写毛刺 |
| `13~15` | 垂直翻转 / 水平镜像 / 叠加 | 运行时 SCCB 写 OV5640 `0x3820` / `0x3821` 寄存器 |

---

## 3. v1 vs v2 vs v3 量化对比（全部来自同仓实测报告与仿真回归）

| 对比维度 | v1 (`v1.0-b68-competition`) | v2 (`feat/v2-engineering`) | v3 (`feat/v3-cascade-isp`) |
| --- | --- | --- | --- |
| **自动化 RTL 仿真** | 无现役回归测试 | 16/16 `pytest` 通过 | **19/19 `pytest` 通过**（新增 `stage1_filter` 精确中值/分屏、`isp_cascade_subsys` 端到端级联回归及主机 `seq_drops` 跨圈统计单测） |
| **DSP 架构形态** | 单级 00~15 切换；`win3x3` 占用 3 BSRAM | 同左 + 共享 `rgb2gray` + 08/09 动态阈值 | **双级联 ISP**：`stage1_filter` (`P0~P3`, 1 BSRAM) → Stage-2 (`00~11`, `win3x3` 1 BSRAM) |
| **直方图与显示质量** | 单 BSRAM 分时复用 | 同左 | **双 BSRAM** `cnt_mem`+`lut_bar_mem`（1/8 棋盘抽样，三拍流水读）；左界 2px 蓝边钳位清零 |
| **按键与 OSD / UART** | 单键 + 6B XOR 遥测 | 单键 + 8B CRC-8 遥测 | **双键共用 10ms 分频** (`KEY1` 切 `P0~P3`/软复位)；OSD 增显 `P0~P3`；8B CRC-8 复用 `flag[3:2]=pre` + 5 图遥测 |
| **Logic / Register / CLS** | 4099 (89%) / 2046 (57%) / 2213 (97%) | 4213 (92%) / 2106 (59%) / 2232 (97%) | **4290 (94%) / 2469 (69%) / 2272 (99%)** |
| **BSRAM / DSP** | 10/10 (100%) / 2.5/8 (32%) | 10/10 (100%) / 2.5/8 (32%) | **10/10 (100%: 3 SDPB + 6 SDPX9B + 1 pROM) / 2/8 (25%)** |
| **Setup / Hold 违例** | 0 / 0（按 65/24ns PIXCLK） | 0 / 0（按 24ns PIXCLK） | **0 / 0**（7410 路径 / 7144 端点，`PIXCLK` 收紧至 **18.0 ns / 55.556 MHz**） |
| **`PIXCLK` 实际 Fmax** | 44.856 MHz | 42.399 MHz | **60.971 MHz**（较 v2 **+43.8%**，满足 60/61fps 实测 DVP ≥55.06 MHz 速率，裕量 **+1.599 ns**） |
| **`mem_hclk` 实际 Fmax** | 79.760 MHz (+0.33%) | **80.769 MHz (+1.60%)** | **79.797 MHz**（需求 79.498，最差 Setup 余量 `+0.047 ns`） |
| **`I_clk` / `pix_clk` Fmax** | 75.596 / 48.584 MHz | 70.869 / 46.816 MHz | **83.131 / 44.062 MHz** |

### RTL 位精确级联仿真对比（5% 椒盐噪声注入，`iverilog` + Python Golden Model）

![v3 Cascade RTL Simulation Verification](./docs/figs/v3_sim_cascade.png)

> 由 `pytest -v sim/` 自动编译 `isp_cascade_subsys.v` 并在 5% 椒盐噪声合成帧下跑出的真实 RTL 输出：可直观对比单级 `P0+07`（椒盐噪点被 Sobel 梯度放大淹没目标边缘）与双级联 **`P2+07`（Stage-1 13-CAS 中值滤除椒盐后恢复纯净方框边缘）** 及 **`P3+08`（先灰度腐蚀再二值膨胀的形态学开运算）**。

---

## 4. 软件基线对比（640×480）

在同源 640×480 RGB565 测试帧下运行 [bench/sw_baseline.py](./bench/sw_baseline.py)（Intel 24 逻辑核桌面 CPU + Python 3.14 / NumPy 2.5.4，完整 13 项与口径边界见 [bench/benchmark_results.md](./bench/benchmark_results.md)）：
- 常规算子：`07 Sobel Adaptive` 平均 **13.711 ms（p99 14.934 ms，72.9 fps）**，`05 Mean 3x3` 平均 **9.897 ms（101.0 fps）**，`10/11 Hist+CDF Eq` 平均 **7.180 ms（139.3 fps）**；
- v3 新增精确中值与级联算子：单独 **`Stage-1 P2 Median 3x3` 需 25.193 ms（p99 33.060 ms，39.7 fps）**，级联 **`P2+07 (Median -> Sobel)` 需 35.918 ms（p99 50.078 ms，std 4.322 ms，仅 27.8 fps，已掉出 60 fps 实时线）**，**`P3+08 (Morph Opening)` 需 8.134 ms（p99 13.664 ms，122.9 fps）**；
- 本 4K-LUT FPGA 通过双级联行缓冲流水线，在 **像素流入同时完成 `P2+07` / `P3+08` 等全档位算子，稳定输出 60~61 fps**（帧缓存边界 ≤ 1 帧、零 OS 调度抖动）。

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

# 4. 启动 v3/v2 实时串口遥测采集与 5 子图曲线（含 pre=P0..P3；加 --v1 可兼容 b68 旧码流）
python prj/m3_live/host/uart_curve.py COM7
```

---

## 6. 仓库目录导航

- [prj/m3_live/](./prj/m3_live/)：权威工程配置（`.gprj`/`.cst`/`.sdc`/`build.tcl`）、上位机 `host/` 与实测 CSV 日志。
- [prj/m3_camera/src/](./prj/m3_camera/src/)：全部自研 RTL（`top_m3.v`、`cam/`、`proc/`）与官方 IP。
- [sim/](./sim/)：Icarus Verilog 测试平台、Python 位精确 Golden Model、主机解析单测与可视化输出。
- [bench/](./bench/)：640×480 软件基线测试脚本与实测报告。
- [report/](./report/)：技术文档与 [项目复盘与简历_企业版.md](./report/%E9%A1%B9%E7%9B%AE%E5%A4%8D%E7%9B%98%E4%B8%8E%E7%AE%80%E5%8E%86_%E4%BC%81%E4%B8%9A%E7%89%88.md)。
- [docs/figs/](./docs/figs/)：`v3` 实机上板 HDMI 屏摄四宫格与 RTL 位精确级联仿真对比图。
- [提交件/](./%E6%8F%90%E4%BA%A4%E4%BB%B6/)：竞赛原始提交成品归档（保持 `v1.0-b68-competition` 口径不动，本地留档不入库）。

---

## 7. 已知边界与验证状态
- **上板验证口径**：对 `win3x3` / `stage1_filter` / `hist_eq` 实施深流水重构并将 `PIXCLK` 约束由 `24 ns` 收紧至 `18.0 ns` 后，当前码流 [m3_live.fs](./prj/m3_live/impl/pnr/m3_live.fs)（MD5 `e27d9334447b3d5699ec7ffab1110e5c`）已完成 **19/19 `pytest` 回归** 与 **60.971 MHz Fmax / 0 违例** STA 签收；上板实拍已全部通过 `00~11`、`13~15`（原 `05` 档轮廓白噪环已消除）、`P0~P3`、`P2+07` / `P3+08` 级联、冻结/分屏、左界黑边与 `KEY1` ≥2.4s 软复位，并完成 `embFlash Erase, Program, Verify` 固化及断电 ≥5 s 上电自启动验收。`v3` UART 扩展帧编解码与 5 子图解析已通过仿真和主机单测验证；因当前 Pin 48 串口排针未焊接、手按接触易断触，未将含物理断触的调试抓包入库，连续 `115200` 无丢包基线以仓内 [uart_b66_clean_54s.csv](./prj/m3_live/evidence/uart_b66_clean_54s.csv) 为准（焊牢排针后可用 [uart_curve.py](./prj/m3_live/host/uart_curve.py) 随时补录 `v3` 长时曲线）。
- **仍受器件余量限制**：CLS 已达 99%（2272/2304）、BSRAM 10/10，且无空闲 3.3V GPIO（Pin 13 为 1.8V Bank），故当前未在 Tang Nano 4K 上强行加 `uart_rx` 下行控制或真乒乓双缓冲。
- **VFB 写侧无反压（Backpressure）**：已消除“静默丢失不可观测”的盲区（一旦 `O_vin0_fifo_full` 置高即通过 UART `fault[0]` 告警），但受限于厂商加密 VFB 接口本身无 `ready` 信号，若向 Tang Primer 20K / Zynq 迁移，建议升级为全 AXI4-Stream 级联流水线 + DDR3 真双缓冲。
