# ASUSControl

**Fan, power limit and thermal wall control for ASUS laptops — a small, dependency free Windows desktop application.**

ASUSControl drives the ASUS ACPI/WMI interface (`\\.\ATKACPI`) directly, the same
tunnel that Armoury Crate uses, and turns it into a clean, scriptable controller:

* real 8 point fan curves for the CPU and GPU fan, or the firmware profiles,
* CPU package power limits (SPL / SPPT / FPPT) and NVIDIA TGP offset,
* **adaptive thermal walls** with a user selectable target down to **65 °C**,
* live temperatures, package power, fan speed, charts and an event log,
* a single `ASUSControl.exe` with no runtime, no installer, no telemetry.

![Dashboard](docs/screenshot-dashboard.png)

---

## Features

| Area | What ASUSControl does |
| --- | --- |
| Fans | `Auto` (firmware), `Silent`, `Balanced`, `Turbo`, `Full speed`, or a **custom 8 point curve** per fan, uploaded to the embedded controller with the ASUS fan hysteresis values. |
| CPU power | Sustained (SPL), slow boost (SPPT) and fast boost (FPPT) limits in watts. |
| GPU power | Configurable TGP offset plus NVIDIA dynamic boost, written through the ASUS interface. |
| Thermal wall | Closed loop controller: predicted temperature above the wall reduces the power budget, below the wall it is given back slowly. Optional fan assist when the power budget already sits at its floor. |
| Hardware targets | When the wall is 75 °C or above, the ASUS hardware temperature target is programmed as well, so the firmware and ASUSControl both enforce it. |
| Safety | Values are clamped to the documented ASUS ranges, firmware defaults are restored on exit, and a panic path restores everything if a temperature leaves the band by more than 6 °C. |
| Observability | Live charts, an event log, `ASUSControl.exe diagnose` for a shareable capability report. |
| Interface | Dark UI, Chinese / English, keyboard accessible sliders, no external runtime. |

### Why a "thermal wall" needs a controller

The firmware does not expose a knob called "keep the CPU at 85 °C". What it does
expose is a package power limit and, on many models, a hardware temperature
target that only accepts 75 °C and above. ASUSControl therefore implements the
wall itself:

```
temperature ──► trend estimate ──► predicted temperature
                                          │
                     wall target ─────────┴──► error
                                                 │
                                   power budget ◄┘  (watts, rate limited)
                                          │
                     fans (assist when the budget is at its floor)
```

The controller removes power proportionally to the predicted overshoot, waits
for the temperature to settle, and only gives power back when the temperature is
comfortably below the wall. Each channel (CPU, GPU) has its own instance, floor,
gain and recovery rate, all editable in `config.json`.

Targets from **65 °C** upwards are accepted. For targets of 75 °C and above the
ASUS hardware temperature target is *also* programmed; below 75 °C the wall is
enforced by ASUSControl alone, because that is the lowest value the firmware
accepts.

---

## Requirements

* Windows 10 / 11, x64.
* An ASUS laptop with the **ASUS System Control Interface** driver installed
  (it ships with Armoury Crate / MyASUS; the device `\\.\ATKACPI` must exist).
* Administrator rights — writing to the embedded controller requires them.
  ASUSControl requests elevation through its manifest.

Developed and validated on an **ASUS TUF Gaming A14 (FA401UV, Ryzen 7 8845H,
RTX 4060)**. The whole TUF and ROG family speaks the same protocol; capability
detection decides at runtime what is actually available.

## Install

1. Download `ASUSControl-1.0.0-win64.zip` from the releases page.
2. Extract it anywhere and run `ASUSControl.exe`.
3. Accept the UAC prompt.

No installer, no registry entries. Settings live in
`%APPDATA%\ASUSControl\config.json`, logs in `%APPDATA%\ASUSControl\logs`.

## Use

* **Dashboard** — temperatures, power, fan speed, charts with the wall drawn as
  a dashed line, plus the current throttling state.
* **Fans** — pick a policy or drag the eight curve points and press
  *Upload curve*. Custom curves switch the machine to ASUS manual mode, which is
  what makes the embedded controller follow your table.
* **Power & Walls** — set SPL/SPPT/FPPT, TGP offset, the two wall targets, or
  apply one of the four bundled profiles (Quiet, Balanced, Performance,
  Cool & quiet).
* Press **F5** anywhere to re-apply the configuration.

### Command line

```
ASUSControl.exe status                 # one shot telemetry
ASUSControl.exe diagnose               # capability report (txt + json)
ASUSControl.exe apply                  # apply config.json once
ASUSControl.exe restore                # restore firmware defaults
ASUSControl.exe set wall.cpu.target=80 wall.gpu.target=75
ASUSControl.exe --simulation gui       # demo mode, no hardware access
```

## Build from source

Only Python 3.11+ and PyInstaller are needed; the application itself uses the
standard library only (`ctypes`, `tkinter`, `json`).

```powershell
python scripts/generate_icon.py     # regenerate assets (optional)
python -m pip install pyinstaller
.\build.ps1                         # -> dist\ASUSControl-1.0.0-win64.zip
```

Running from source:

```powershell
$env:PYTHONPATH = "src"
python -m asuscontrol               # GUI
python -m asuscontrol status        # CLI
```

## How it maps onto the hardware

| Setting | ASUS device | Notes |
| --- | --- | --- |
| CPU fan curve | `0x00110024` | 8 temperature points + 8 duty values, 16 bytes |
| GPU fan curve | `0x00110025` | same layout |
| Fan range (fallback) | `0x00110022` / `0x00110023` | min/max duty, 0–255 |
| Fan hysteresis | `0x00110034` | up/down °C, 4 bytes per fan |
| Performance profile | `0x00120075` | 0 balanced, 1 turbo, 2 silent, 3 full, 4 manual |
| CPU temperatures | `0x00120094` | °C, falls back to PDH thermal zones |
| Fan speed | `0x00110013` / `0x00110014` | value × 100 rpm |
| CPU SPL / SPPT / FPPT | `0x001200A3` / `0x001200A0` / `0x001200C1` | watts |
| CPU hardware target | `0x0012009E` | °C, 75 and above |
| GPU TGP offset | `0x00120098` | watts |
| GPU dynamic boost | `0x001200C0` | watts |
| GPU hardware target | `0x001200C2` | °C, 75 and above |
| GPU temperature | NVML | falls back to the ASUS value |

Device identifiers follow the public ASUS WMI interface as documented by the
`asus-wmi` driver in the Linux kernel; the implementation in this repository is
independent Python code.

## Safety

ASUSControl is not affiliated with ASUS. It writes to firmware interfaces that
are normally managed by Armoury Crate.

**Use it at your own risk.** The software is provided "as is", without warranty
of any kind. Any consequence of using, misusing or being unable to use it —
hardware damage, abnormal behaviour, data loss, voided warranty — is borne by
the user; the developer accepts no liability. The developer is likewise not
responsible for any modification made to the software, nor for derived versions
and their consequences.

* Every value is range checked before it is written (fans 0–100 %, walls
  65–100 °C, power limits within the published windows).
* `restore_on_exit` is enabled by default: the profile, fan curves and power
  limits captured at start-up are written back when the program exits.
* If a temperature exceeds the wall by more than `emergency_margin` (6 °C by
  default) the controller restores the firmware defaults and disables the walls.
* Do not run ASUSControl and Armoury Crate's manual mode at the same time: both
  will fight over the same embedded controller registers.

## Author

**SiberianFores** — contact: 781028500@qq.com
First released on 2026-11-26.

## License

MIT — see [LICENSE](LICENSE). See also
[ORIGINALITY_DECLARATION.md](ORIGINALITY_DECLARATION.md) for the authorship and
originality statement (中文 / English).
