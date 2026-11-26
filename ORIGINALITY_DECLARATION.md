# ASUSControl 原创性声明 / Originality Declaration

**软件名称 / Software name:** ASUSControl（华硕笔记本控制中心 / ASUS laptop control center）
**版本号 / Version:** 1.0.0
**开发者 / Developer:** SiberianFores
**发布日期 / Release date:** 2026-11-26
**联系方式 / Contact:** 781028500@qq.com
**开发语言 / Languages:** Python 3（核心代码约 3,400 行，13 个源文件）
**运行平台 / Platform:** Windows 10 / 11 x64
**许可证 / Licence:** MIT

---

## 一、中文声明

### 1. 开发与权属声明

本人 SiberianFores 声明：ASUSControl（以下简称"本软件"）系本人独立设计、独立
编码完成的原创计算机软件作品，于 2026 年 11 月 26 日首次发布。本软件从需求
分析、架构设计、模块划分、算法设计、界面设计到全部源代码实现，均由本人独立
完成，未抄袭、未翻译、未改编任何第三方软件的源代码。

本软件不存在以下情形：复制或翻译他人享有著作权的计算机程序；使用反编译、
反汇编手段获取他人代码；将开源项目代码直接嵌入；将他人软件改名后作为原创
作品发表。

本软件的著作权归开发者 SiberianFores 所有。

### 2. 核心原创内容

1. **华硕 ACPI 控制抽象层**：将固件 `DSTS`（设备读取）与 `DEVS`（设备写入）
   方法封装为线程安全、带能力探测与失败降级的高层接口，并把风扇曲线、功耗
   限制、温度目标等设备号建模为可枚举常量。
2. **自适应温度墙算法**：原创的"温度趋势预测 + 比例削峰 + 缓慢恢复"闭环控制器，
   把温度墙目标（最低 65 ℃）转换为封装功耗预算；预算触底后引入风扇补偿；每个
   散热对象（CPU / GPU）拥有独立的增益、功率下限、恢复速率与迟滞带。
3. **多源遥测融合**：ATKACPI 固件读数、Windows PDH 性能计数器、NVIDIA NVML
   三路数据源按可用性自动降级并做合理性校验。
4. **安全写入机制**：参数范围钳制、写前去重、启动快照、退出恢复、越界应急回退、
   写失败上报。
5. **界面与交互**：深色主题自绘滑块、滚动曲线图、8 点风扇曲线编辑器、中英双语
   词条体系、事件日志视图。
6. **工程化交付**：命令行子命令、模拟模式、诊断报告、单文件打包脚本、图标生成
   脚本。

### 3. 使用的公共知识与第三方组件

| 名称 | 用途 | 授权 / 性质 |
| --- | --- | --- |
| Python 标准库（`ctypes`、`tkinter`、`json`、`logging` 等） | 运行库 | Python Software Foundation License |
| PyInstaller | 打包为单文件可执行程序 | GPL 2.0（仅作为构建工具，不进入软件源码） |
| 华硕公开 WMI / ACPI 设备号定义 | 硬件接口常数 | 公开接口事实，非表达性代码 |
| Linux 内核 `asus-wmi` 驱动文档与头文件 | 接口语义参考 | GPL 2.0（仅参考接口常数与语义，未复制任何代码） |

本软件与华硕（ASUSTeK COMPUTER INC.）无隶属关系，未使用华硕任何私有代码、
图标或商标素材；软件名称仅用于说明其适用对象。

### 4. 许可与分发

本软件以 MIT 许可证发布，任何个人或组织均可自由使用、修改与再分发，但必须
在副本或实质性部分中保留原始版权声明与许可声明。MIT 许可证不改变本软件的
著作权归属。

### 5. 免责声明

1. 本软件按"现状"提供，不附带任何明示或默示的担保，包括但不限于适销性、
   特定用途适用性与不侵权的担保。
2. 本软件通过华硕固件接口直接调整风扇转速、功耗限制与温度目标，属于对硬件
   工作状态的修改。**请谨慎使用。** 因使用、误用或无法使用本软件所造成的一切
   后果（包括硬件损坏、性能异常、数据丢失、系统不稳定、保修失效、人身或
   财产损失等），由使用者自行承担，开发者不承担任何责任。
3. 开发者对使用者在**本软件基础上进行的任何修改**、以及由此产生的衍生版本
   及其后果，不承担任何责任；此类修改与衍生版本亦不属于开发者的作品。
4. 使用前请自行评估风险并做好数据备份；如出现异常，可执行
   `ASUSControl.exe restore` 恢复固件默认值或重启计算机。

### 6. 联系方式

如有问题、建议或许可相关事宜，请联系：**781028500@qq.com**

---

## 二、English Declaration

### 1. Development and ownership

I, **SiberianFores**, declare that **ASUSControl** (the "Software") is an
original work of software authorship, independently designed and independently
implemented by me and first released on **26 November 2026**. Requirements
analysis, architecture, module decomposition, algorithm design, user interface
design and the complete source code were produced by me alone. No third-party
source code was copied, translated or adapted.

The Software does not copy, modify or translate a copyrighted program of
another party; does not incorporate code obtained by decompiling or
disassembling another program; does not embed the source code of an open source
project; and does not republish another party's software under a new name.

Copyright in the Software belongs to the developer, SiberianFores.

### 2. Original technical content

1. **ASUS ACPI control abstraction layer** — a thread safe, capability aware
   wrapper around the firmware `DSTS` (device read) and `DEVS` (device write)
   methods, with graceful degradation and a typed device identifier model for
   fan curves, power limits and thermal targets.
2. **Adaptive thermal wall algorithm** — an original closed loop controller
   ("temperature trend prediction + proportional power shedding + slow
   recovery") that translates a wall target (65 °C and above) into a package
   power budget, with fan assist once the budget reaches its floor. Each heat
   source (CPU, GPU) carries its own gain, floor, recovery rate and hysteresis.
3. **Multi-source telemetry fusion** — ATKACPI firmware readings, Windows PDH
   performance counters and NVIDIA NVML, selected by availability and sanity
   checked against each other.
4. **Safe write path** — range clamping, write de-duplication, start-up snapshot
   with restore on exit, emergency fallback and explicit reporting of rejected
   writes.
5. **Interface and interaction** — a dark theme with custom drawn sliders,
   scrolling charts, an eight point fan curve editor, a bilingual string
   catalogue and an event log view.
6. **Engineering deliverables** — command line subcommands, a simulation mode, a
   diagnostic report, a single file packaging script and an icon generator.

### 3. Public knowledge and third-party components

| Component | Purpose | Licence / nature |
| --- | --- | --- |
| Python standard library (`ctypes`, `tkinter`, `json`, `logging`, ...) | Runtime | Python Software Foundation License |
| PyInstaller | Packaging into a single executable | GPL 2.0 (build tool only, not part of the source) |
| Public ASUS WMI/ACPI device identifiers | Hardware interface constants | Public interface facts, not expressive code |
| Linux kernel `asus-wmi` driver header | Interface semantics reference | GPL 2.0 (constants and semantics only, no code copied) |

ASUSControl is not affiliated with ASUSTeK COMPUTER INC. and contains no
proprietary ASUS code, icons or trademark assets. The product name only
describes the class of hardware the Software targets.

### 4. Licence and distribution

The Software is released under the MIT licence. Anyone may use, modify and
redistribute it, provided the original copyright notice and permission notice
are retained in all copies or substantial portions. The MIT licence does not
change the ownership of the copyright.

### 5. Disclaimer

1. The Software is provided "AS IS", without warranty of any kind, express or
   implied, including but not limited to the warranties of merchantability,
   fitness for a particular purpose and non-infringement.
2. The Software adjusts fan speed, power limits and thermal targets through the
   ASUS firmware interface and therefore modifies the operating state of the
   hardware. **Use it with caution.** Any consequence of using, misusing or
   being unable to use the Software — including hardware damage, abnormal
   performance, data loss, system instability, voided warranty, personal injury
   or property damage — is borne entirely by the user. The developer accepts no
   liability whatsoever.
3. The developer accepts no responsibility for **any modification made to the
   Software**, nor for any derived version or its consequences. Such
   modifications and derived versions are not works of the developer.
4. Evaluate the risks and back up your data before use. If anything goes wrong,
   run `ASUSControl.exe restore` to return to the firmware defaults, or reboot.

### 6. Contact

Questions, suggestions and licensing enquiries: **781028500@qq.com**
