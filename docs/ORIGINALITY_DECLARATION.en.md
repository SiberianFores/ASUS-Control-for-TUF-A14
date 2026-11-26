# ASUSControl Originality Declaration (English)

**软件名称 / Software name:** ASUSControl（华硕笔记本控制中心 / ASUS laptop control center）
**版本号 / Version:** 1.0.0
**开发者 / Developer:** SiberianFores
**发布日期 / Release date:** 2026-11-26
**联系方式 / Contact:** 781028500@qq.com
**开发语言 / Languages:** Python 3（核心代码约 3,400 行，13 个源文件）
**运行平台 / Platform:** Windows 10 / 11 x64
**许可证 / Licence:** MIT

---

## Declaration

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
