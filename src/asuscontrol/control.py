"""Control engine: fans, power limits and the adaptive thermal walls.

ASUSControl separates *intent* (what the user configured) from *enforcement*
(what the controller keeps writing to the firmware while the machine runs).

The enforcement layer is a small closed loop per heat source:

    temperature -> predictive error -> power budget -> firmware PPT/TGP

Because the firmware of a laptop does not expose a "keep the CPU at 85 C"
knob, the wall is realised by throttling the package power limit.  The loop
removes power when the *predicted* temperature (current temperature plus its
trend) crosses the configured wall, and gives the power back slowly when the
temperature is comfortably below it.  Fan assist is layered on top: once the
power budget has reached its floor and the wall is still crossed, the fans are
driven towards maximum until the temperature is back under control.
"""

from __future__ import annotations

import collections
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from .acpi import AsusAcpi, DeviceId, PerformanceMode
from .config import WALL_TEMP_PANIC, Config
from .telemetry import Sample, Telemetry

log = logging.getLogger("asuscontrol.control")

#: map a fan policy onto the ASUS performance mode
POLICY_TO_MODE = {
    "silent": PerformanceMode.SILENT,
    "balanced": PerformanceMode.BALANCED,
    "turbo": PerformanceMode.TURBO,
    "full": PerformanceMode.FULL_SPEED,
}

MAX_DUTY_CURVE = {
    "temps": [30, 40, 50, 60, 70, 80, 90, 100],
    "duty": [100] * 8,
}


@dataclass
class Event:
    """A user visible event, shown in the log view and the status bar."""

    level: str
    message: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class Snapshot:
    """Immutable view of the engine state, consumed by the GUI thread."""

    sample: Sample = field(default_factory=Sample)
    mode: Optional[int] = None
    cpu_limit: float = 0.0
    gpu_limit: float = 0.0
    cpu_wall_active: bool = False
    gpu_wall_active: bool = False
    cpu_wall_target: int = 0
    gpu_wall_target: int = 0
    fan_policy: str = "auto"
    fan_assist: bool = False
    cpu_curve: List[int] = field(default_factory=list)
    gpu_curve: List[int] = field(default_factory=list)
    capabilities: Dict[str, bool] = field(default_factory=dict)
    connected: bool = False
    running: bool = False
    degraded: List[str] = field(default_factory=list)
    profile: str = ""
    cpu_power_cap: float = 0.0
    gpu_power_cap: float = 0.0


class WallChannel:
    """Predictive power-budget controller for one heat source."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.limit: Optional[float] = None
        self.trend = 0.0
        self.last_temp: Optional[float] = None
        self.active = False
        self.at_floor = False
        self.panic = False
        self._last_panic = False

    def reset(self, limit: float) -> None:
        self.limit = limit
        self.trend = 0.0
        self.active = False
        self.at_floor = False
        self.panic = False

    def update(self, temp: Optional[float], target: int, base_limit: float,
               floor_w: float, gain: float, recover_wps: float,
               predict_seconds: float, dt: float,
               emergency_margin: int) -> Optional[float]:
        """Return the new power budget for this channel."""
        if temp is None or dt <= 0:
            return self.limit
        if self.limit is None:
            self.limit = base_limit

        if self.last_temp is not None:
            instant = (temp - self.last_temp) / dt
            self.trend = self.trend * 0.65 + instant * 0.35
        self.last_temp = temp

        predicted = temp + self.trend * predict_seconds
        error = predicted - target
        previous = self.limit

        if error > 0.5:
            removed = gain * error * dt
            self.limit = previous - max(0.5, removed)
            self.active = True
        elif error < -1.5:
            self.limit = previous + recover_wps * dt
            self.active = False
        else:
            self.active = False

        base_limit = max(base_limit, floor_w)
        self.limit = max(floor_w, min(base_limit, self.limit))

        self.at_floor = self.limit <= floor_w + 0.01
        self.panic = temp >= target + emergency_margin
        self._last_panic = self.panic
        return self.limit


class ControlEngine:
    """Owns the worker thread that keeps the laptop inside the configured walls."""

    def __init__(self, config: Config, acpi: AsusAcpi, telemetry: Telemetry,
                 simulation: bool = False) -> None:
        self.config = config
        self.acpi = acpi
        self.telemetry = telemetry
        self.simulation = simulation

        self.cpu_wall = WallChannel("cpu")
        self.gpu_wall = WallChannel("gpu")

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._reapply = threading.Event()
        self._snapshot = Snapshot()
        self._events: Deque[Event] = collections.deque(maxlen=400)
        self._history_lock = threading.Lock()
        self.history: Dict[str, Deque[float]] = {
            "cpu_temp": collections.deque(maxlen=300),
            "gpu_temp": collections.deque(maxlen=300),
            "cpu_power": collections.deque(maxlen=300),
            "gpu_power": collections.deque(maxlen=300),
            "cpu_fan": collections.deque(maxlen=300),
            "gpu_fan": collections.deque(maxlen=300),
        }

        self._baseline: Dict[str, Optional[int]] = {}
        self._baseline_curves: Dict[str, bytes] = {}
        self._applied: Dict[str, object] = {}
        self._fan_assist = False
        self._degraded: List[str] = []
        self._capabilities: Dict[str, bool] = {}
        self._profile = ""
        self._last_tick = 0.0

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None:
            return
        if self.simulation:
            self._capabilities = {
                "fan_cpu": True, "fan_gpu": True, "fan_mid": False,
                "fan_cpu_curve": True, "fan_gpu_curve": True, "fan_cpu_range": True,
                "fan_hysteresis": True, "performance_mode": True,
                "temp_cpu": True, "temp_gpu": True,
                "ppt_spl": True, "ppt_sppt": True, "ppt_fppt": True, "ppt_cpu": False,
                "cpu_temp_target": False, "gpu_tgp": True, "gpu_boost": True,
                "gpu_temp_target": False,
            }
        else:
            self._capabilities = self.acpi.capabilities() if self.acpi.connected else {}
        self._capture_baseline()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="asuscontrol-engine", daemon=True)
        self._thread.start()

    def stop(self, restore: bool = True) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
            self._thread = None
        if restore and self.config.get("startup.restore_on_exit", True):
            self.restore_baseline()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snapshot

    def events_since(self, index: int) -> Tuple[List[Event], int]:
        with self._lock:
            total = len(self._events)
            start = max(0, min(index, total))
            return list(self._events)[start:], total

    def request_reapply(self) -> None:
        self._reapply.set()

    # -- baseline ----------------------------------------------------------

    def _capture_baseline(self) -> None:
        if not self.acpi.connected:
            return
        self._baseline = self.acpi.read_power_snapshot()
        mode = self._baseline.get("mode") or 0
        for name, device in (("cpu", DeviceId.CPU_FAN_CURVE), ("gpu", DeviceId.GPU_FAN_CURVE)):
            payload = self.acpi.get_fan_curve(device, mode if mode in (0, 1, 2) else 0)
            if payload:
                self._baseline_curves[name] = payload
        log.info("baseline: %s", self._baseline)

    def restore_baseline(self) -> None:
        """Hand the machine back to the firmware defaults."""
        if not self.acpi.connected:
            return
        mode = self._baseline.get("mode")
        if mode is None or mode > 4 or mode < 0:
            mode = int(PerformanceMode.BALANCED)
        try:
            self.acpi.set_performance_mode(int(mode))
            time.sleep(0.35)
            for name, device in (("cpu", DeviceId.CPU_FAN_CURVE), ("gpu", DeviceId.GPU_FAN_CURVE)):
                payload = self._baseline_curves.get(name)
                if payload:
                    self.acpi.set_buffer(device, payload)
            for key, device in (("spl", DeviceId.PPT_SPL), ("sppt", DeviceId.PPT_SPPT),
                                ("fppt", DeviceId.PPT_FPPT), ("cpu_total", DeviceId.PPT_CPU),
                                ("gpu_extra", DeviceId.GPU_TGP_EXTRA),
                                ("gpu_boost", DeviceId.NV_DYNAMIC_BOOST),
                                ("gpu_temp", DeviceId.NV_TEMP_TARGET),
                                ("cpu_temp", DeviceId.PPT_CPU_TEMP)):
                value = self._baseline.get(key)
                if isinstance(value, int) and value > 0 and self.acpi.supported(device):
                    self.acpi.set(device, value)
            self._push_event("info", "Restored the firmware defaults")
        except Exception as exc:  # defensive: shutdown must never raise
            log.warning("restore failed: %s", exc)

    # -- public setters ----------------------------------------------------

    def apply_profile(self, name: str) -> bool:
        if not self.config.apply_profile(name):
            return False
        self._profile = name
        self.request_reapply()
        self._push_event("info", "Profile applied: %s" % name)
        return True

    def set_fan_policy(self, policy: str) -> None:
        self.config.set("fan.policy", policy)
        self.request_reapply()
        self._push_event("info", "Fan policy: %s" % policy)

    def set_wall(self, enabled: bool) -> None:
        self.config.set("wall.enabled", bool(enabled))
        self._push_event("info", "Thermal walls %s" % ("enabled" if enabled else "disabled"))

    def set_wall_target(self, channel: str, celsius: int) -> None:
        self.config.set("wall.%s.target" % channel, int(celsius))
        self._push_event("info", "%s wall target: %d C" % (channel.upper(), celsius))

    def set_power(self, cpu_spl: int, cpu_sppt: int, cpu_fppt: int, gpu_extra: int) -> None:
        self.config.update({
            "power.cpu.spl": int(cpu_spl),
            "power.cpu.sppt": int(cpu_sppt),
            "power.cpu.fppt": int(cpu_fppt),
            "power.gpu.tgp_extra": int(gpu_extra),
        })
        self.request_reapply()

    def set_curves(self, cpu_duty: List[int], gpu_duty: List[int],
                   cpu_temps: Optional[List[int]] = None,
                   gpu_temps: Optional[List[int]] = None) -> None:
        patch: Dict[str, object] = {}
        if cpu_duty:
            patch["fan.cpu_curve.duty"] = list(cpu_duty)
        if gpu_duty:
            patch["fan.gpu_curve.duty"] = list(gpu_duty)
        if cpu_temps:
            patch["fan.cpu_curve.temps"] = list(cpu_temps)
        if gpu_temps:
            patch["fan.gpu_curve.temps"] = list(gpu_temps)
        for key, value in patch.items():
            self.config.set(key, value, save=False)
        self.config.save()
        self.config.set("fan.policy", "custom")
        self.request_reapply()

    # -- worker ------------------------------------------------------------

    def _push_event(self, level: str, message: str) -> None:
        with self._lock:
            self._events.append(Event(level=level, message=message))
        log.log(logging.WARNING if level in ("warn", "error") else logging.INFO, message)

    def _run(self) -> None:
        self._last_tick = time.time()
        self._push_event("info", "Control engine started%s" %
                         (" (simulation)" if self.simulation else ""))
        self.request_reapply()
        while not self._stop.is_set():
            tick_started = time.time()
            try:
                self._tick(tick_started - self._last_tick)
            except Exception as exc:  # never let the loop die
                log.exception("tick failed")
                self._push_event("error", "Controller error: %s" % exc)
            self._last_tick = tick_started
            interval = max(0.2, self.config.get("wall.tick_ms", 500) / 1000.0)
            elapsed = time.time() - tick_started
            self._stop.wait(max(0.02, interval - elapsed))

    def _tick(self, dt: float) -> None:
        if self._reapply.is_set():
            self._reapply.clear()
            self._apply_intent()

        sample = self.telemetry.sample()
        if self.simulation and hasattr(self.telemetry, "_sim") and self.telemetry._sim:
            self.telemetry._sim.configure(
                cpu_limit=self.config.get("power.cpu.spl", 55),
                gpu_limit=55 + self.config.get("power.gpu.tgp_extra", 15),
                fan_bias=100.0 if self._fan_assist else 0.0,
            )

        cpu_target = int(self.config.get("wall.cpu.target", 90))
        gpu_target = int(self.config.get("wall.gpu.target", 87))
        walls_on = bool(self.config.get("wall.enabled", True))
        margin = int(self.config.get("wall.emergency_margin", 6))

        base_cpu = float(self.config.get("power.cpu.spl", 55))
        base_gpu = float(self.config.get("power.gpu.tgp_extra", 15)) + 55.0

        cpu_limit = self.cpu_wall.limit if self.cpu_wall.limit is not None else base_cpu
        gpu_limit = self.gpu_wall.limit if self.gpu_wall.limit is not None else base_gpu

        if walls_on and self.config.get("power.apply", True):
            cpu_limit = self.cpu_wall.update(
                sample.cpu_temp, cpu_target, base_cpu,
                float(self.config.get("wall.cpu.floor_w", 12)),
                float(self.config.get("wall.cpu.gain", 2.0)),
                float(self.config.get("wall.cpu.recover_wps", 1.5)),
                float(self.config.get("wall.cpu.predict_seconds", 3.0)),
                dt, margin,
            ) or cpu_limit
            gpu_limit = self.gpu_wall.update(
                sample.gpu_temp, gpu_target, base_gpu,
                float(self.config.get("wall.gpu.floor_w", 20)),
                float(self.config.get("wall.gpu.gain", 2.0)),
                float(self.config.get("wall.gpu.recover_wps", 1.5)),
                float(self.config.get("wall.gpu.predict_seconds", 3.0)),
                dt, margin,
            ) or gpu_limit
        else:
            self.cpu_wall.limit = base_cpu
            self.gpu_wall.limit = base_gpu
            self.cpu_wall.active = self.gpu_wall.active = False
            cpu_limit, gpu_limit = base_cpu, base_gpu

        self._apply_limits(cpu_limit, gpu_limit)
        self._update_fan_assist(sample, cpu_target, gpu_target, walls_on)
        self._check_panic(sample, cpu_target, gpu_target, walls_on)
        self._publish(sample, cpu_limit, gpu_limit, cpu_target, gpu_target, walls_on)

    # -- firmware writes ---------------------------------------------------

    def _apply_intent(self) -> None:
        """Write the configured fan policy and power limits once."""
        if not self.acpi.connected:
            return
        policy = str(self.config.get("fan.policy", "auto"))
        mode = POLICY_TO_MODE.get(policy)
        manual = bool(self.config.get("fan.manual_mode", True))

        if policy == "custom":
            if manual:
                self._write_mode(PerformanceMode.MANUAL)
            elif self._capabilities.get("performance_mode"):
                self._write_mode(PerformanceMode.BALANCED)
            self._upload_curves(self._custom_curves())
        elif mode is not None:
            self._write_mode(mode)
            self._write_hysteresis()

        if self.config.get("power.apply", True):
            cpu = self.config.get("power.cpu")
            gpu = self.config.get("power.gpu")
            self._write_cpu_power(int(cpu["spl"]), int(cpu["sppt"]), int(cpu["fppt"]))
            self._write_gpu_power(int(gpu["tgp_extra"]))
            self._write_hw_thermal_targets()

        self.cpu_wall.reset(float(self.config.get("power.cpu.spl", 55)))
        self.gpu_wall.reset(float(self.config.get("power.gpu.tgp_extra", 15)) + 55.0)
        self._push_event("info", "Configuration applied (fan: %s)" % policy)

    def _write_mode(self, mode: int) -> None:
        if not self._capabilities.get("performance_mode", True):
            return
        if self._applied.get("mode") == int(mode):
            return
        ok = self.acpi.set_performance_mode(int(mode))
        if ok:
            self._applied["mode"] = int(mode)
        else:
            self._push_event("warn", "Firmware rejected performance mode %d" % mode)

    def _write_hysteresis(self) -> None:
        up = int(self.config.get("fan.hysteresis_up", 3))
        down = int(self.config.get("fan.hysteresis_down", 3))
        if up <= 0 and down <= 0:
            return
        if not self._capabilities.get("fan_hysteresis", False):
            return
        if self._applied.get("hysteresis") == (up, down):
            return
        if self.acpi.set_fan_hysteresis(up, down):
            self._applied["hysteresis"] = (up, down)

    def _custom_curves(self) -> Dict[str, Tuple[List[int], List[int]]]:
        curves = {}
        for name in ("cpu", "gpu"):
            section = self.config.get("fan.%s_curve" % name) or {}
            curves[name] = (list(section.get("temps", [])), list(section.get("duty", [])))
        return curves

    def _upload_curves(self, curves: Dict[str, Tuple[List[int], List[int]]]) -> bool:
        if not self.simulation:
            devices = {"cpu": DeviceId.CPU_FAN_CURVE, "gpu": DeviceId.GPU_FAN_CURVE}
            any_ok = False
            for name, (temps, duty) in curves.items():
                if not duty or len(duty) != 8:
                    continue
                ok = self.acpi.set_fan_curve(devices[name], temps, duty)
                if ok:
                    any_ok = True
                else:
                    self._push_event("warn", "Custom %s fan curve rejected by firmware" % name.upper())
            if not any_ok:
                self._push_event("warn", "Custom fan curves are not supported, using the firmware profile")
                self.config.set("fan.policy", "balanced")
                self._write_mode(PerformanceMode.BALANCED)
                return False
            self._applied["curves"] = True
            return True
        self._applied["curves"] = True
        return True

    def _write_cpu_power(self, spl: int, sppt: int, fppt: int) -> None:
        key = (spl, sppt, fppt)
        if self._applied.get("cpu_power") == key:
            return
        self.acpi.set_cpu_power(spl, sppt, fppt)
        self._applied["cpu_power"] = key

    def _write_gpu_power(self, extra: int) -> None:
        if self._applied.get("gpu_power") == extra:
            return
        self.acpi.set_gpu_power(int(extra))
        self._applied["gpu_power"] = extra

    def _write_hw_thermal_targets(self) -> None:
        cpu_target = int(self.config.get("wall.cpu.target", 90))
        gpu_target = int(self.config.get("wall.gpu.target", 87))
        # the firmware only understands hardware targets of 75 C and above
        if cpu_target >= 75 and self._capabilities.get("cpu_temp_target"):
            self.acpi.set_cpu_thermal_target(cpu_target)
        if gpu_target >= 75 and self._capabilities.get("gpu_temp_target"):
            self.acpi.set_gpu_thermal_target(gpu_target)

    def _apply_limits(self, cpu_limit: float, gpu_limit: float) -> None:
        if not self.acpi.connected or not self.config.get("power.apply", True):
            return
        spl = int(round(cpu_limit))
        if self._applied.get("cpu_dynamic") != spl:
            # Keep the boost headroom proportional to the sustained limit so a
            # throttled package can still burst, but never above the configured
            # ceilings.
            base_sppt = int(self.config.get("power.cpu.sppt", spl))
            base_fppt = int(self.config.get("power.cpu.fppt", spl))
            sppt = max(spl, min(base_sppt, spl + 10))
            fppt = max(sppt, min(base_fppt, sppt + 10))
            self.acpi.set_cpu_power(spl, sppt, fppt)
            self._applied["cpu_dynamic"] = spl

        extra = max(0, int(round(gpu_limit - 55.0)))
        if self._applied.get("gpu_dynamic") != extra:
            self.acpi.set_gpu_power(extra)
            self._applied["gpu_dynamic"] = extra

    def _update_fan_assist(self, sample: Sample, cpu_target: int, gpu_target: int,
                           walls_on: bool) -> None:
        if not walls_on:
            if self._fan_assist:
                self._fan_assist = False
                self._restore_fan_policy()
            return
        over = False
        if sample.cpu_temp is not None and self.cpu_wall.at_floor:
            over = over or sample.cpu_temp >= cpu_target
        if sample.gpu_temp is not None and self.gpu_wall.at_floor:
            over = over or sample.gpu_temp >= gpu_target
        cool = True
        if sample.cpu_temp is not None:
            cool = cool and sample.cpu_temp <= cpu_target - 2
        if sample.gpu_temp is not None:
            cool = cool and sample.gpu_temp <= gpu_target - 2

        if over and not self._fan_assist:
            self._fan_assist = True
            self._push_event("warn", "Power floor reached at the wall, boosting fans")
            self._apply_fan_boost()
        elif self._fan_assist and cool:
            self._fan_assist = False
            self._restore_fan_policy()
            self._push_event("info", "Temperature back under the wall, fans restored")

    def _apply_fan_boost(self) -> None:
        if self.simulation:
            return
        if self._applied.get("fan_boost"):
            return
        if self._capabilities.get("fan_cpu_curve"):
            ok = self.acpi.set_fan_curve(DeviceId.CPU_FAN_CURVE,
                                         MAX_DUTY_CURVE["temps"], MAX_DUTY_CURVE["duty"])
            ok = self.acpi.set_fan_curve(DeviceId.GPU_FAN_CURVE,
                                         MAX_DUTY_CURVE["temps"], MAX_DUTY_CURVE["duty"]) or ok
            if ok:
                self._applied["fan_boost"] = True
                return
        self._write_mode(PerformanceMode.FULL_SPEED)

    def _restore_fan_policy(self) -> None:
        self._applied.pop("fan_boost", None)
        self._applied.pop("mode", None)
        self._apply_intent()

    def _check_panic(self, sample: Sample, cpu_target: int, gpu_target: int,
                     walls_on: bool) -> None:
        if not walls_on:
            return
        margin = int(self.config.get("wall.emergency_margin", 6))
        hottest = 0.0
        if sample.cpu_temp is not None:
            hottest = max(hottest, sample.cpu_temp - cpu_target)
        if sample.gpu_temp is not None:
            hottest = max(hottest, sample.gpu_temp - gpu_target)
        if hottest >= margin + 4:
            self._push_event("error",
                             "Emergency: temperature %.0f C above the wall, restoring defaults"
                             % hottest)
            self.config.set("wall.enabled", False)
            self.config.set("power.apply", False)
            self.restore_baseline()
        elif sample.cpu_temp is not None and sample.cpu_temp >= WALL_TEMP_PANIC:
            self._push_event("error", "CPU above %.0f C, restoring defaults" % WALL_TEMP_PANIC)
            self.config.set("wall.enabled", False)
            self.restore_baseline()

    # -- snapshot ----------------------------------------------------------

    def _publish(self, sample: Sample, cpu_limit: float, gpu_limit: float,
                 cpu_target: int, gpu_target: int, walls_on: bool) -> None:
        if sample.cpu_temp is not None:
            with self._history_lock:
                self.history["cpu_temp"].append(sample.cpu_temp)
        if sample.gpu_temp is not None:
            with self._history_lock:
                self.history["gpu_temp"].append(sample.gpu_temp)
        if sample.cpu_power is not None:
            with self._history_lock:
                self.history["cpu_power"].append(sample.cpu_power)
        if sample.gpu_power is not None:
            with self._history_lock:
                self.history["gpu_power"].append(sample.gpu_power)
        if sample.cpu_fan_rpm is not None:
            with self._history_lock:
                self.history["cpu_fan"].append(sample.cpu_fan_rpm)
        if sample.gpu_fan_rpm is not None:
            with self._history_lock:
                self.history["gpu_fan"].append(sample.gpu_fan_rpm)

        curves = self._custom_curves()
        with self._lock:
            self._snapshot = Snapshot(
                sample=sample,
                mode=self._applied.get("mode"),
                cpu_limit=round(cpu_limit, 1),
                gpu_limit=round(gpu_limit, 1),
                cpu_wall_active=bool(walls_on and self.cpu_wall.active),
                gpu_wall_active=bool(walls_on and self.gpu_wall.active),
                cpu_wall_target=cpu_target,
                gpu_wall_target=gpu_target,
                fan_policy=str(self.config.get("fan.policy", "auto")),
                fan_assist=self._fan_assist,
                cpu_curve=curves["cpu"][1],
                gpu_curve=curves["gpu"][1],
                capabilities=dict(self._capabilities),
                connected=self.acpi.connected,
                running=True,
                degraded=list(self._degraded),
                profile=self._profile,
                cpu_power_cap=float(self.config.get("power.cpu.spl", 55)),
                gpu_power_cap=float(self.config.get("power.gpu.tgp_extra", 15)) + 55.0,
            )

    def history_copy(self) -> Dict[str, List[float]]:
        with self._history_lock:
            return {key: list(values) for key, values in self.history.items()}
