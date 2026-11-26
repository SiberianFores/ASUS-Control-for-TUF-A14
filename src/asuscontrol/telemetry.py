"""Telemetry sources: CPU/GPU temperature, package power and fan speed.

ASUSControl deliberately uses several independent providers, because no single
one is available on every ASUS laptop:

* ``ATKACPI``  - the firmware reports the CPU temperature and both fan speeds.
* ``PDH``      - Windows performance counters ("Thermal Zone Information",
                 "Energy Meter") give a fallback temperature and package power.
* ``NVML``     - the NVIDIA driver reports GPU temperature, power and limits.

Each provider degrades silently to ``None``; the user interface shows a dash
instead of a wrong number, and the thermal wall simply does not run for a
channel that has no temperature reading.
"""

from __future__ import annotations

import ctypes
import math
import random
import struct
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .acpi import AsusAcpi, DeviceId

# --------------------------------------------------------------------------
# Windows performance counters (PDH)
# --------------------------------------------------------------------------

_pdh = ctypes.WinDLL("pdh", use_last_error=True)

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2
PDH_CSTATUS_VALID_DATA = 0x00000000
PDH_CSTATUS_NEW_DATA = 0x00000001

PDH_HQUERY = ctypes.c_void_p
PDH_HCOUNTER = ctypes.c_void_p

_pdh.PdhOpenQueryW.argtypes = (wintypes.LPCWSTR, ctypes.c_size_t,
                               ctypes.POINTER(PDH_HQUERY))
_pdh.PdhOpenQueryW.restype = wintypes.LONG
_pdh.PdhAddEnglishCounterW.argtypes = (PDH_HQUERY, wintypes.LPCWSTR,
                                       ctypes.c_size_t, ctypes.POINTER(PDH_HCOUNTER))
_pdh.PdhAddEnglishCounterW.restype = wintypes.LONG
_pdh.PdhCollectQueryData.argtypes = (PDH_HQUERY,)
_pdh.PdhCollectQueryData.restype = wintypes.LONG
_pdh.PdhGetFormattedCounterValue.argtypes = (PDH_HCOUNTER, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD),
                                             ctypes.c_void_p)
_pdh.PdhGetFormattedCounterValue.restype = wintypes.LONG
_pdh.PdhGetFormattedCounterArrayW.argtypes = (PDH_HCOUNTER, wintypes.DWORD,
                                              ctypes.POINTER(wintypes.DWORD),
                                              ctypes.POINTER(wintypes.DWORD),
                                              ctypes.c_void_p)
_pdh.PdhGetFormattedCounterArrayW.restype = wintypes.LONG
_pdh.PdhCloseQuery.argtypes = (PDH_HQUERY,)
_pdh.PdhCloseQuery.restype = wintypes.LONG


class PdhError(RuntimeError):
    pass


class PdhQuery:
    """Small wrapper that reads a set of counters in one query."""

    def __init__(self) -> None:
        self._query = PDH_HQUERY()
        status = _pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
        if status != 0:
            raise PdhError("PdhOpenQuery failed: 0x%08X" % (status & 0xFFFFFFFF))
        self._array: Dict[str, PDH_HCOUNTER] = {}
        self._single: Dict[str, PDH_HCOUNTER] = {}
        self._closed = False

    def add_array(self, key: str, path: str) -> bool:
        counter = PDH_HCOUNTER()
        status = _pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(counter))
        if status != 0:
            return False
        self._array[key] = counter
        return True

    def add_single(self, key: str, path: str) -> bool:
        counter = PDH_HCOUNTER()
        status = _pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(counter))
        if status != 0:
            return False
        self._single[key] = counter
        return True

    def collect(self) -> Dict[str, object]:
        """Refresh the query and return ``{key: value}`` or ``{key: {name: value}}``."""
        result: Dict[str, object] = {}
        if self._closed:
            return result
        if _pdh.PdhCollectQueryData(self._query) != 0:
            return result

        for key, counter in self._single.items():
            value = self._read_single(counter)
            if value is not None:
                result[key] = value

        for key, counter in self._array.items():
            values = self._read_array(counter)
            if values:
                result[key] = values
        return result

    @staticmethod
    def _read_single(counter: PDH_HCOUNTER) -> Optional[float]:
        ctype = wintypes.DWORD(0)
        buffer = ctypes.create_string_buffer(16)
        status = _pdh.PdhGetFormattedCounterValue(
            counter, PDH_FMT_DOUBLE, ctypes.byref(ctype), buffer)
        if status != 0:
            return None
        # PDH_FMT_COUNTERVALUE: DWORD CStatus + padding + double
        return struct.unpack_from("<d", buffer.raw, 8)[0]

    @staticmethod
    def _read_array(counter: PDH_HCOUNTER) -> Dict[str, float]:
        size = wintypes.DWORD(0)
        count = wintypes.DWORD(0)
        status = _pdh.PdhGetFormattedCounterArrayW(
            counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
        if (status & 0xFFFFFFFF) != PDH_MORE_DATA or size.value == 0:
            return {}
        buffer = ctypes.create_string_buffer(size.value)
        status = _pdh.PdhGetFormattedCounterArrayW(
            counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count),
            ctypes.cast(buffer, ctypes.c_void_p))
        if status != 0:
            return {}
        # item: LPWSTR szName (8) | DWORD status (4) | pad | double (8) -> 24 bytes
        values: Dict[str, float] = {}
        for index in range(count.value):
            offset = index * 24
            if offset + 24 > len(buffer.raw):
                break
            name_ptr = struct.unpack_from("<Q", buffer.raw, offset)[0]
            value = struct.unpack_from("<d", buffer.raw, offset + 16)[0]
            name = ""
            if name_ptr:
                try:
                    name = ctypes.wstring_at(name_ptr)
                except (OSError, ValueError):
                    name = ""
            values[name] = value
        return values

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                _pdh.PdhCloseQuery(self._query)
            except OSError:
                pass


# --------------------------------------------------------------------------
# NVIDIA management library (NVML)
# --------------------------------------------------------------------------

NVML_TEMPERATURE_GPU = 0
NVML_CLOCK_SM = 1
NVML_SUCCESS = 0


class Nvml:
    """Minimal ctypes binding for the handful of NVML calls we need."""

    def __init__(self) -> None:
        self._lib = None
        self._handle = None
        self.available = False
        self.error: Optional[str] = None
        try:
            self._lib = ctypes.WinDLL("nvml.dll")
        except OSError as exc:
            self.error = str(exc)
            return
        self._bind()
        for init_name in ("nvmlInit_v2", "nvmlInit"):
            init = getattr(self._lib, init_name, None)
            if init is None:
                continue
            if init() == NVML_SUCCESS:
                self.available = True
                break
        if not self.available:
            self.error = "nvmlInit failed"
            self._lib = None
            return
        try:
            handle = ctypes.c_void_p()
            if self._lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)) == 0:
                self._handle = handle
            else:
                self.available = False
        except (AttributeError, OSError) as exc:
            self.error = str(exc)
            self.available = False

    def _bind(self) -> None:
        lib = self._lib
        sig = {
            "nvmlDeviceGetHandleByIndex_v2": (ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)),
            "nvmlDeviceGetTemperature": (ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceGetPowerUsage": (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceGetPowerManagementLimit": (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceGetPowerManagementLimitConstraints": (
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceGetFanSpeed": (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceGetClockInfo": (ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)),
            "nvmlDeviceSetPowerManagementLimit": (ctypes.c_void_p, ctypes.c_uint),
            "nvmlDeviceGetName": (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint),
        }
        for name, argtypes in sig.items():
            func = getattr(lib, name, None)
            if func is None and name.endswith("_v2"):
                func = getattr(lib, name[:-3], None)
            if func is not None:
                func.argtypes = argtypes
                func.restype = ctypes.c_int

    # -- readings ---------------------------------------------------------

    def _read_uint(self, func_name: str) -> Optional[int]:
        if not self.available or not self._handle:
            return None
        func = getattr(self._lib, func_name, None)
        if func is None:
            return None
        value = ctypes.c_uint(0)
        try:
            if func(self._handle, ctypes.byref(value)) != 0:
                return None
        except OSError:
            return None
        return int(value.value)

    def temperature(self) -> Optional[float]:
        if not self.available or not self._handle:
            return None
        value = ctypes.c_uint(0)
        try:
            if self._lib.nvmlDeviceGetTemperature(
                    self._handle, NVML_TEMPERATURE_GPU, ctypes.byref(value)) != 0:
                return None
        except OSError:
            return None
        temp = float(value.value)
        return temp if 0 < temp < 130 else None

    def power_watts(self) -> Optional[float]:
        milli = self._read_uint("nvmlDeviceGetPowerUsage")
        if milli is None:
            return None
        watts = milli / 1000.0
        # Laptop GPUs never draw more than a few hundred watts; some driver
        # builds report a bogus total board value, so implausible readings are
        # dropped instead of being displayed.
        return watts if 0.0 <= watts <= 300.0 else None

    def power_limit_watts(self) -> Optional[float]:
        milli = self._read_uint("nvmlDeviceGetPowerManagementLimit")
        return milli / 1000.0 if milli is not None else None

    def power_limit_range(self) -> Optional[Tuple[float, float]]:
        if not self.available or not self._handle:
            return None
        low = ctypes.c_uint(0)
        high = ctypes.c_uint(0)
        try:
            if self._lib.nvmlDeviceGetPowerManagementLimitConstraints(
                    self._handle, ctypes.byref(low), ctypes.byref(high)) != 0:
                return None
        except OSError:
            return None
        return low.value / 1000.0, high.value / 1000.0

    def fan_percent(self) -> Optional[int]:
        return self._read_uint("nvmlDeviceGetFanSpeed")

    def sm_clock(self) -> Optional[int]:
        if not self.available or not self._handle:
            return None
        value = ctypes.c_uint(0)
        try:
            if self._lib.nvmlDeviceGetClockInfo(
                    self._handle, NVML_CLOCK_SM, ctypes.byref(value)) != 0:
                return None
        except OSError:
            return None
        return int(value.value)

    def set_power_limit_watts(self, watts: float) -> bool:
        if not self.available or not self._handle:
            return False
        try:
            return self._lib.nvmlDeviceSetPowerManagementLimit(
                self._handle, int(watts * 1000)) == 0
        except OSError:
            return False

    def name(self) -> Optional[str]:
        if not self.available or not self._handle:
            return None
        buffer = ctypes.create_string_buffer(96)
        try:
            if self._lib.nvmlDeviceGetName(self._handle, buffer, 96) != 0:
                return None
        except OSError:
            return None
        return buffer.value.decode("utf-8", "replace")

    def close(self) -> None:
        if self.available and self._lib is not None:
            shutdown = getattr(self._lib, "nvmlShutdown", None)
            if shutdown is not None:
                try:
                    shutdown()
                except OSError:
                    pass
            self.available = False


# --------------------------------------------------------------------------
# Sample model
# --------------------------------------------------------------------------

@dataclass
class Sample:
    """One point of telemetry."""

    timestamp: float = field(default_factory=time.time)
    cpu_temp: Optional[float] = None
    gpu_temp: Optional[float] = None
    cpu_power: Optional[float] = None
    gpu_power: Optional[float] = None
    cpu_fan_rpm: Optional[int] = None
    gpu_fan_rpm: Optional[int] = None
    gpu_clock: Optional[int] = None
    gpu_power_limit: Optional[float] = None
    simulated: bool = False
    sources: Dict[str, str] = field(default_factory=dict)


class Telemetry:
    """Collects one :class:`Sample` per call, trying every provider in turn."""

    def __init__(self, acpi: AsusAcpi, simulation: bool = False) -> None:
        self.acpi = acpi
        self.simulation = simulation
        self.nvml = Nvml()
        self._pdh: Optional[PdhQuery] = None
        self._pdh_ready = False
        self._sim = _SimulatedLoad() if simulation else None

    def _ensure_pdh(self) -> Optional[PdhQuery]:
        if self._pdh_ready:
            return self._pdh
        self._pdh_ready = True
        try:
            query = PdhQuery()
        except PdhError:
            self._pdh = None
            return None
        query.add_array("thermal", r"\Thermal Zone Information(*)\Temperature")
        query.add_array("energy", r"\Energy Meter(*)\Power")
        self._pdh = query
        return query

    # -- individual channels ----------------------------------------------

    def _cpu_temp(self, sample: Sample) -> None:
        temp = self.acpi.cpu_temp()
        if temp is not None:
            sample.cpu_temp = float(temp)
            sample.sources["cpu_temp"] = "ATKACPI"
            return
        query = self._ensure_pdh()
        if query is None:
            return
        values = query.collect().get("thermal")
        if isinstance(values, dict):
            kelvin = [v for v in values.values() if 250.0 < v < 400.0]
            if kelvin:
                sample.cpu_temp = max(kelvin) - 273.15
                sample.sources["cpu_temp"] = "PDH"

    def _cpu_power(self, sample: Sample) -> None:
        query = self._ensure_pdh()
        if query is None:
            return
        values = query.collect().get("energy")
        if not isinstance(values, dict):
            return
        best = None
        for name, value in values.items():
            upper = name.upper()
            if any(token in upper for token in ("APU", "CPU", "PACKAGE", "PKG", "SOC")):
                if best is None or value > best:
                    best = value
        if best is not None and best >= 0:
            sample.cpu_power = float(best)
            sample.sources["cpu_power"] = "PDH"

    def sample(self) -> Sample:
        if self.simulation and self._sim is not None:
            return self._sim.sample()

        out = Sample()
        self._cpu_temp(out)
        self._cpu_power(out)

        gpu_temp = self.nvml.temperature()
        if gpu_temp is not None:
            out.gpu_temp = gpu_temp
            out.sources["gpu_temp"] = "NVML"
        else:
            fallback = self.acpi.gpu_temp()
            if fallback is not None:
                out.gpu_temp = float(fallback)
                out.sources["gpu_temp"] = "ATKACPI"

        out.gpu_power = self.nvml.power_watts()
        out.gpu_power_limit = self.nvml.power_limit_watts()
        out.gpu_clock = self.nvml.sm_clock()

        out.cpu_fan_rpm = self.acpi.fan_rpm(DeviceId.CPU_FAN)
        out.gpu_fan_rpm = self.acpi.fan_rpm(DeviceId.GPU_FAN)
        return out

    def close(self) -> None:
        if self._pdh is not None:
            self._pdh.close()
            self._pdh = None
        self.nvml.close()


class _SimulatedLoad:
    """Deterministic-but-lively synthetic telemetry used by ``--simulation``.

    The model is intentionally simple: an equilibrium temperature that grows
    with the programmed power limits and falls with fan speed, so that the
    thermal wall, the fan curves and the charts can all be exercised without
    touching real hardware.
    """

    def __init__(self) -> None:
        self.cpu_temp = 48.0
        self.gpu_temp = 45.0
        self.cpu_power = 12.0
        self.gpu_power = 8.0
        self.fan_cpu = 2200
        self.fan_gpu = 2100
        self._tick = 0
        self._cpu_limit = 55.0
        self._gpu_limit = 70.0
        self._fan_bias = 0.0

    def configure(self, cpu_limit: Optional[float] = None,
                  gpu_limit: Optional[float] = None,
                  fan_bias: Optional[float] = None) -> None:
        if cpu_limit is not None:
            self._cpu_limit = float(cpu_limit)
        if gpu_limit is not None:
            self._gpu_limit = float(gpu_limit)
        if fan_bias is not None:
            self._fan_bias = float(fan_bias)

    def sample(self) -> Sample:
        self._tick += 1
        # a slow workload oscillation keeps the graphs interesting
        load = 0.75 + 0.25 * math.sin(self._tick / 22.0)
        cpu_target = self._cpu_limit * load
        gpu_target = self._gpu_limit * (0.5 + 0.5 * load)

        self.cpu_power += (cpu_target - self.cpu_power) * 0.25
        self.gpu_power += (gpu_target - self.gpu_power) * 0.20

        cooling = 1.0 + self._fan_bias / 100.0
        cpu_eq = 38.0 + self.cpu_power * 0.85 / cooling + random.uniform(-0.6, 0.6)
        gpu_eq = 34.0 + self.gpu_power * 0.70 / cooling + random.uniform(-0.5, 0.5)
        self.cpu_temp += (cpu_eq - self.cpu_temp) * 0.22
        self.gpu_temp += (gpu_eq - self.gpu_temp) * 0.18

        rpm_cpu = int(1200 + self.cpu_temp * 26 * cooling)
        rpm_gpu = int(1100 + self.gpu_temp * 26 * cooling)
        self.fan_cpu += (rpm_cpu - self.fan_cpu) * 0.3
        self.fan_gpu += (rpm_gpu - self.fan_gpu) * 0.3

        return Sample(
            cpu_temp=round(self.cpu_temp, 1),
            gpu_temp=round(self.gpu_temp, 1),
            cpu_power=round(self.cpu_power, 1),
            gpu_power=round(self.gpu_power, 1),
            cpu_fan_rpm=int(self.fan_cpu),
            gpu_fan_rpm=int(self.fan_gpu),
            gpu_clock=1800,
            gpu_power_limit=self._gpu_limit,
            simulated=True,
            sources={key: "SIM" for key in
                     ("cpu_temp", "gpu_temp", "cpu_power", "gpu_power")},
        )
