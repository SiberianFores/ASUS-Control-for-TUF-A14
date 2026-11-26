"""Command line front end and program entry point.

The same executable provides the graphical interface (default) and a small set
of automation commands, which makes it usable from scripts, scheduled tasks and
the diagnostics workflow requested by support.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime
import json
import os
import platform
import sys
from typing import Dict, List, Optional

from . import version as V
from .acpi import AsusAcpi
from .config import Config, app_data_dir
from .control import ControlEngine
from .i18n import Translator, system_language
from .logging_setup import log_dir, setup_logging
from .telemetry import Telemetry

log = None  # type: ignore[assignment]


# --------------------------------------------------------------------------
# console handling for the windowed executable
# --------------------------------------------------------------------------

CLI_COMMANDS = ("diagnose", "status", "apply", "restore", "set")
_console_owned = False


def argv_wants_console(argv: List[str]) -> bool:
    """True when the invocation is a console style command."""
    if "--version" in argv or "-h" in argv or "--help" in argv:
        return True
    return any(item in CLI_COMMANDS for item in argv)


def attach_console() -> None:
    """Give command line invocations a console to write to.

    A ``--windowed`` build has no standard handles.  Attach to the parent
    console when the process was started from ``cmd.exe`` or a terminal, and
    otherwise create a console of our own so the output is not lost.
    """
    global _console_owned
    if sys.stdout is not None:
        try:
            if sys.stdout.fileno() >= 0:
                return
        except (OSError, ValueError):
            pass
    try:
        kernel32 = ctypes.windll.kernel32
        ATTACH_PARENT_PROCESS = -1
        attached = bool(kernel32.AttachConsole(ATTACH_PARENT_PROCESS))
        if not attached:
            kernel32.FreeConsole()
            kernel32.AllocConsole()
            _console_owned = True
        for name, mode, device in (("stdout", "w", "CONOUT$"),
                                   ("stderr", "w", "CONOUT$"),
                                   ("stdin", "r", "CONIN$")):
            try:
                setattr(sys, name, open(device, mode, encoding="utf-8",
                                        errors="replace", buffering=1))
            except OSError:
                pass
        if attached:
            # the parent shell already printed the prompt on the current line
            print("")
    except (AttributeError, OSError):
        pass


def pause_if_owned() -> None:
    """Keep a self created console window open long enough to read it."""
    if not _console_owned:
        return
    try:
        input("\nPress Enter to close...")
    except (EOFError, OSError, RuntimeError):
        pass


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def machine_model() -> str:
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DESCRIPTION\System\BIOS")
        try:
            manufacturer = winreg.QueryValueEx(key, "SystemManufacturer")[0]
            product = winreg.QueryValueEx(key, "SystemProductName")[0]
            return ("%s %s" % (manufacturer, product)).strip()
        finally:
            key.Close()
    except (ImportError, OSError):
        return platform.node()


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def cmd_diagnose(config: Config) -> int:
    """Write a complete, shareable report of the machine and its capabilities."""
    setup_logging()
    acpi = AsusAcpi()
    connected = acpi.open()
    report: Dict[str, object] = {
        "generated": datetime.datetime.now().isoformat(timespec="seconds"),
        "app": {"name": V.APP_NAME, "version": V.VERSION, "build": V.BUILD},
        "system": {
            "windows": platform.platform(),
            "python": sys.version,
            "machine": platform.machine(),
            "cpu": platform.processor(),
            "model": machine_model(),
            "administrator": is_admin(),
        },
        "acpi_connected": connected,
        "acpi_error": acpi.last_error,
    }
    if connected:
        telemetry = Telemetry(acpi)
        sample = telemetry.sample()
        report["capabilities"] = acpi.capabilities()
        report["devices"] = acpi.diagnostics()
        report["power_snapshot"] = acpi.read_power_snapshot()
        report["telemetry"] = {
            "cpu_temp": sample.cpu_temp,
            "gpu_temp": sample.gpu_temp,
            "cpu_power": sample.cpu_power,
            "gpu_power": sample.gpu_power,
            "cpu_fan_rpm": sample.cpu_fan_rpm,
            "gpu_fan_rpm": sample.gpu_fan_rpm,
            "sources": sample.sources,
        }
        report["nvml"] = {"available": telemetry.nvml.available,
                          "name": telemetry.nvml.name(),
                          "power_limit": telemetry.nvml.power_limit_watts()}
        telemetry.close()
        curves = {}
        from .acpi import DeviceId, parse_curve
        for name, device in (("cpu", DeviceId.CPU_FAN_CURVE), ("gpu", DeviceId.GPU_FAN_CURVE)):
            for mode in range(3):
                payload = acpi.get_fan_curve(device, mode)
                if payload:
                    temps, duty = parse_curve(payload)
                    curves["%s/mode%d" % (name, mode)] = {"temps": temps, "duty": duty}
        report["fan_curves"] = curves
    acpi.close()
    report["configuration"] = config.as_dict()

    directory = log_dir()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = os.path.join(directory, "diagnostics-%s.json" % stamp)
    text_path = os.path.join(directory, "diagnostics-%s.txt" % stamp)
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    with open(text_path, "w", encoding="utf-8") as handle:
        handle.write(_format_report(report))
    print("%s %s" % (Translator(system_language())("cli.report"), text_path))
    print("JSON: %s" % json_path)
    return 0 if connected else 2


def cmd_status(config: Config) -> int:
    setup_logging()
    translator = Translator(config.get("ui.language", "auto"))
    acpi = AsusAcpi()
    if not acpi.open():
        print(translator("cli.no_device"))
        return 2
    telemetry = Telemetry(acpi)
    sample = telemetry.sample()
    mode = acpi.get_performance_mode()
    print("model      : %s" % machine_model())
    print("cpu temp   : %s C" % _fmt(sample.cpu_temp))
    print("gpu temp   : %s C" % _fmt(sample.gpu_temp))
    print("cpu power  : %s W" % _fmt(sample.cpu_power))
    print("gpu power  : %s W" % _fmt(sample.gpu_power))
    print("cpu fan    : %s rpm" % _fmt(sample.cpu_fan_rpm))
    print("gpu fan    : %s rpm" % _fmt(sample.gpu_fan_rpm))
    print("mode       : %s" % _fmt(mode))
    print("wall cpu   : %s C" % config.get("wall.cpu.target"))
    print("wall gpu   : %s C" % config.get("wall.gpu.target"))
    print("fan policy : %s" % config.get("fan.policy"))
    telemetry.close()
    acpi.close()
    return 0


def cmd_apply(config: Config, restore: bool = False) -> int:
    setup_logging()
    translator = Translator(config.get("ui.language", "auto"))
    acpi = AsusAcpi()
    if not acpi.open():
        print(translator("cli.no_device"))
        return 2
    telemetry = Telemetry(acpi)
    engine = ControlEngine(config, acpi, telemetry)
    engine.start()
    import time
    time.sleep(1.5)
    if restore:
        engine.stop(restore=True)
        print("firmware defaults restored")
    else:
        engine.request_reapply()
        time.sleep(0.6)
        engine.stop(restore=False)
        print("configuration applied")
    telemetry.close()
    acpi.close()
    return 0


def cmd_set(config: Config, assignments: List[str]) -> int:
    for item in assignments:
        if "=" not in item:
            print("ignored (expected key=value): %s" % item)
            continue
        key, _, raw = item.partition("=")
        value: object = raw
        try:
            value = int(raw)
        except ValueError:
            try:
                value = float(raw)
            except ValueError:
                if raw.lower() in ("true", "false"):
                    value = raw.lower() == "true"
        config.set(key.strip(), value)
        print("%s = %s" % (key.strip(), value))
    return 0


def _fmt(value: Optional[float]) -> str:
    if value is None:
        return "--"
    if isinstance(value, float):
        return "%.1f" % value
    return str(value)


def _format_report(report: Dict[str, object]) -> str:
    lines = ["ASUSControl diagnostic report", "=" * 34]
    app = report.get("app", {})
    system = report.get("system", {})
    if isinstance(app, dict):
        lines.append("version   : %s (%s)" % (app.get("version"), app.get("build")))
    if isinstance(system, dict):
        for key in ("model", "windows", "cpu", "administrator"):
            lines.append("%-10s: %s" % (key, system.get(key)))
    lines.append("acpi      : %s (%s)" % (report.get("acpi_connected"),
                                          report.get("acpi_error") or "ok"))
    capabilities = report.get("capabilities")
    if isinstance(capabilities, dict):
        lines.append("")
        lines.append("capabilities")
        lines.append("-" * 34)
        for key, value in sorted(capabilities.items()):
            lines.append("  %-20s %s" % (key, "yes" if value else "no"))
    telemetry = report.get("telemetry")
    if isinstance(telemetry, dict):
        lines.append("")
        lines.append("telemetry")
        lines.append("-" * 34)
        for key in ("cpu_temp", "gpu_temp", "cpu_power", "gpu_power",
                    "cpu_fan_rpm", "gpu_fan_rpm"):
            lines.append("  %-14s %s" % (key, telemetry.get(key)))
    devices = report.get("devices")
    if isinstance(devices, list):
        lines.append("")
        lines.append("devices")
        lines.append("-" * 34)
        for row in devices:
            if isinstance(row, dict) and row.get("supported"):
                lines.append("  %-20s %-12s value=%s" %
                             (row.get("name"), row.get("device"), row.get("value")))
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=V.APP_NAME,
        description="Fan, power limit and thermal wall control for ASUS laptops.")
    parser.add_argument("--version", action="version",
                        version="%s %s" % (V.APP_NAME, V.VERSION))
    parser.add_argument("--simulation", "--sim", action="store_true",
                        help="run with synthetic telemetry (no hardware access)")
    parser.add_argument("--config", default=None, help="use an alternative config file")
    parser.add_argument("--verbose", action="store_true", help="verbose logging")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("diagnose", help="write a diagnostic report")
    sub.add_parser("status", help="print the current temperatures and limits")
    sub.add_parser("apply", help="apply the configuration once")
    sub.add_parser("restore", help="restore the firmware defaults")
    set_parser = sub.add_parser("set", help="change and store configuration values")
    set_parser.add_argument("assignments", nargs="+", metavar="KEY=VALUE")

    gui = sub.add_parser("gui", help="open the graphical interface (default)")
    gui.add_argument("--language", choices=("zh", "en", "auto"), default=None)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    global log
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if argv_wants_console(raw_argv):
        attach_console()
    args = build_parser().parse_args(args=raw_argv)
    log = setup_logging(args.verbose)
    config = Config(args.config)
    command = args.command or "gui"

    try:
        if command == "diagnose":
            return cmd_diagnose(config)
        if command == "status":
            return cmd_status(config)
        if command == "apply":
            return cmd_apply(config, restore=False)
        if command == "restore":
            return cmd_apply(config, restore=True)
        if command == "set":
            return cmd_set(config, args.assignments)
        return run_gui(config, simulation=args.simulation,
                       language=getattr(args, "language", None))
    finally:
        pause_if_owned()


def run_gui(config: Config, simulation: bool = False,
            language: Optional[str] = None) -> int:
    from .control import ControlEngine
    from .gui import ASUSControlApp

    if language:
        config.set("ui.language", language)
    acpi = AsusAcpi()
    connected = False if simulation else acpi.open()
    if not simulation and not connected:
        log.warning("ATKACPI not available: %s", acpi.last_error)
    telemetry = Telemetry(acpi, simulation=simulation)
    engine = ControlEngine(config, acpi, telemetry, simulation=simulation)
    engine.start()

    try:
        while True:
            translator = Translator(config.get("ui.language", "auto"))
            app = ASUSControlApp(config, engine, translator, simulation=simulation,
                                 model=machine_model(), admin=is_admin() or simulation)
            app.run()
            if not app.restart:
                break
    finally:
        engine.stop(restore=not simulation)
        telemetry.close()
        acpi.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
