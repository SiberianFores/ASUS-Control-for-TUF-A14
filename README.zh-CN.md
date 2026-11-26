# ASUSControl

**华硕笔记本风扇、功耗与温度墙控制软件 —— 纯标准库实现的 Windows 桌面应用。**

ASUSControl 直接驱动华硕 ACPI/WMI 接口（`\\.\ATKACPI`，即 Armoury Crate 使用
的同一条通道），把它封装成一个干净、可脚本化的控制器：

* CPU / GPU 风扇 8 点自定义曲线，或使用固件内置模式；
* CPU 封装功耗限制（SPL / SPPT / FPPT）与 NVIDIA TGP 增量；
* **自适应温度墙**，目标温度最低可选 **65 ℃**；
* 实时温度、功耗、风扇转速、曲线图表与事件日志；
* 单文件 `ASUSControl.exe`，无需运行库、无需安装、不做任何联网上报。

![仪表盘](docs/screenshot-dashboard.png)

---

## 功能

| 模块 | 说明 |
| --- | --- |
| 风扇 | `自动`（跟随固件）、`静音`、`均衡`、`增强`、`全速`，或为每个风扇上传 **8 点自定义曲线**。 |
| CPU 功耗 | 持续功耗 SPL、慢速加速 SPPT、快速加速 FPPT（单位：瓦）。 |
| GPU 功耗 | TGP 增量与 NVIDIA 动态加速。 |
| 温度墙 | 闭环控制：预测温度越过温度墙就削减功耗预算，回落后再缓慢恢复。功耗预算触底后自动补偿风扇。 |
| 硬件温度目标 | 温度墙 ≥ 75 ℃ 时同时写入华硕硬件温度目标，让固件与软件双重生效。 |
| 安全 | 所有写入前做范围钳制；退出时恢复固件默认值；温度越界 6 ℃ 触发应急回退。 |
| 可观测 | 实时曲线、事件日志、`ASUSControl.exe diagnose` 生成可分享的能力报告。 |
| 界面 | 深色主题、中英双语、可键盘操作的滑块，无外部运行库。 |

### 为什么温度墙需要"控制器"

笔记本固件并没有"把 CPU 维持在 85 ℃"这样的开关。它只提供封装功耗限制，以及
在部分机型上一个只接受 75 ℃ 以上的硬件温度目标。因此 ASUSControl 自己实现
温度墙：

```
温度 ──► 趋势估计 ──► 预测温度
                        │
          温度墙目标 ────┴──► 误差
                            │
                功耗预算 ◄──┘  （瓦，带速率限制）
                        │
                 风扇（预算触底时补偿）
```

控制器按预测超调量成比例削减功耗，等待温度稳定，只有在温度明显低于温度墙时
才逐步归还功耗。CPU 与 GPU 各自拥有独立的控制器实例、功率下限、增益与恢复
速率，全部可在 `config.json` 中调整。

温度墙支持从 **65 ℃** 起设置。当目标 ≥ 75 ℃ 时，同时写入华硕硬件温度目标；
低于 75 ℃ 时只能由 ASUSControl 闭环实现，因为固件最低只接受 75 ℃。

---

## 运行环境

* Windows 10 / 11 x64。
* 已安装 **ASUS System Control Interface** 驱动的华硕笔记本（随 Armoury Crate /
  MyASUS 安装，设备 `\\.\ATKACPI` 必须存在）。
* 管理员权限（写入嵌入式控制器必需，程序通过清单请求提权）。

开发与验证机型：**ASUS TUF Gaming A14（FA401UV，Ryzen 7 8845H，RTX 4060）**。
整个 TUF / ROG 系列使用同一套协议，程序在运行时检测实际支持的能力。

## 安装

1. 下载 `ASUSControl-1.0.0-win64.zip`。
2. 解压到任意目录，双击 `ASUSControl.exe`。
3. 在 UAC 提示中点击"是"。

无需安装、不写注册表。配置保存在 `%APPDATA%\ASUSControl\config.json`，
日志保存在 `%APPDATA%\ASUSControl\logs`。

## 使用

* **仪表盘**：温度、功耗、风扇转速、带温度墙虚线的历史曲线、当前限流状态。
* **风扇**：选择策略，或拖动 8 个曲线点后点击"上传曲线"。自定义曲线会让机器
  进入华硕手动模式，从而让嵌入式控制器按你的表格运行。
* **功耗与温度墙**：设置 SPL / SPPT / FPPT、TGP 增量、两个温度墙目标，或直接
  套用四个预设（静音、均衡、性能、低温优先）。
* 任意页面按 **F5** 可重新应用配置。

### 命令行

```
ASUSControl.exe status                 # 输出一次实时数据
ASUSControl.exe diagnose               # 生成能力诊断报告（txt + json）
ASUSControl.exe apply                  # 应用一次 config.json
ASUSControl.exe restore                # 恢复固件默认值
ASUSControl.exe set wall.cpu.target=80 wall.gpu.target=75
ASUSControl.exe --simulation gui       # 模拟模式，不访问硬件
```

## 从源码构建

只需要 Python 3.11+ 与 PyInstaller，程序本身仅依赖标准库（`ctypes`、`tkinter`、
`json`）。

```powershell
python scripts/generate_icon.py     # 重新生成图标（可选）
python -m pip install pyinstaller
.\build.ps1                         # 生成 dist\ASUSControl-1.0.0-win64.zip
```

直接运行源码：

```powershell
$env:PYTHONPATH = "src"
python -m asuscontrol               # 图形界面
python -m asuscontrol status        # 命令行
```

## 硬件接口对应表

| 设置项 | ASUS 设备号 | 说明 |
| --- | --- | --- |
| CPU 风扇曲线 | `0x00110024` | 8 个温度点 + 8 个转速值，共 16 字节 |
| GPU 风扇曲线 | `0x00110025` | 布局相同 |
| 风扇范围（备用） | `0x00110022` / `0x00110023` | 最小/最大转速，0–255 |
| 风扇迟滞 | `0x00110034` | 上升/下降 ℃，每风扇 4 字节 |
| 性能模式 | `0x00120075` | 0 均衡、1 增强、2 静音、3 全速、4 手动 |
| CPU 温度 | `0x00120094` | ℃，失败时回退到 PDH 热区计数器 |
| 风扇转速 | `0x00110013` / `0x00110014` | 数值 ×100 rpm |
| CPU SPL / SPPT / FPPT | `0x001200A3` / `0x001200A0` / `0x001200C1` | 瓦 |
| CPU 硬件温度目标 | `0x0012009E` | ℃，≥75 |
| GPU TGP 增量 | `0x00120098` | 瓦 |
| GPU 动态加速 | `0x001200C0` | 瓦 |
| GPU 硬件温度目标 | `0x001200C2` | ℃，≥75 |
| GPU 温度 | NVML | 失败时回退到 ASUS 数值 |

设备号来自 Linux 内核 `asus-wmi` 驱动所记录的华硕公开 WMI 接口，本仓库中的
实现是完全独立的 Python 代码。

## 安全说明

ASUSControl 与华硕公司无任何隶属关系。它写入的是通常由 Armoury Crate 管理的
固件接口。

**请谨慎使用。** 本软件按"现状"提供，不附带任何担保。因使用、误用或无法使用
本软件所造成的一切后果（硬件损坏、运行异常、数据丢失、保修失效等）由使用者
自行承担，开发者不承担任何责任；对在本软件基础上进行的任何修改及其衍生版本
与后果，开发者同样不承担责任。

* 所有写入前均做范围检查（风扇 0–100 %、温度墙 65–100 ℃、功耗限制在公开窗口内）。
* 默认开启 `restore_on_exit`：退出时把启动时读取到的性能模式、风扇曲线、功耗
  限制写回固件。
* 温度超过温度墙 `emergency_margin`（默认 6 ℃）时，控制器会恢复固件默认值并
  关闭温度墙。
* 请勿同时使用 Armoury Crate 的手动模式，两者会争抢同一组嵌入式控制器寄存器。

## 作者

**SiberianFores**　联系邮箱：781028500@qq.com
首次发布：2026-11-26

## 许可证

MIT，详见 [LICENSE](LICENSE)。原创性声明见
[ORIGINALITY_DECLARATION.md](ORIGINALITY_DECLARATION.md)（中英双语）。
