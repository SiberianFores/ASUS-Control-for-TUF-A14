"""Low level bridge to the ASUS ACPI control interface (``\\\\.\\ATKACPI``).

The ASUS System Control Interface driver exposes an ACPI method tunnel to
userspace through the ``\\\\.\\ATKACPI`` device.  Every ASUS specific setting
(fan curve, performance mode, power limit, thermal target, ...) is addressed by
a 32 bit "device id" and read/written with the two ACPI methods ``DSTS``
(device status) and ``DEVS`` (device set).

This module is the only place that talks to the driver.  It is defensive by
design: every call is bounds checked, every failure is reported instead of
raised, and a device that is not implemented by the platform BIOS is reported
as *unsupported* rather than as an error.
"""

from __future__ import annotations

import ctypes
import struct
import threading
from ctypes import wintypes
from enum import IntEnum
from typing import Dict, List, Optional, Tuple

# --------------------------------------------------------------------------
# Driver interface constants
# --------------------------------------------------------------------------

DEVICE_PATH = r"\\.\ATKACPI"

IOCTL_CONTROL = 0x0022240C   # "call ACPI method" tunnel
METHOD_DSTS = 0x53545344     # 'DSTS' - device status (read)
METHOD_DEVS = 0x53564544     # 'DEVS' - device set    (write)
METHOD_INIT = 0x54494E49     # 'INIT' - handshake with the EC
METHOD_WDOG = 0x474F4457     # 'WDOG' - watchdog register

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ_WRITE = 0x00000003
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

#: DSTS responds with ``0x00010000 | value``; this is the valid-value bit.
VALUE_FLAG = 0x00010000
#: DSTS returns this when the BIOS does not implement the requested device.
UNSUPPORTED = 0xFFFFFFFE

#: Number of points of an ASUS fan curve.
CURVE_POINTS = 8
CURVE_SIZE = CURVE_POINTS * 2
TEMP_MIN = 0
TEMP_MAX = 120
DUTY_MIN = 0
DUTY_MAX = 100

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CreateFileW.argtypes = (
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
)
_kernel32.DeviceIoControl.restype = wintypes.BOOL
_kernel32.DeviceIoControl.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID,
)
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel32.CloseHandle.restype = wintypes.BOOL

INVALID_HANDLE = ctypes.c_void_p(-1).value


class AsusAcpiError(RuntimeError):
    """Raised when the ASUS ACPI device can not be opened or spoken to."""


class DeviceId(IntEnum):
    """Device identifiers used by the ASUS firmware (public WMI interface)."""

    # Fans and thermal
    THERMAL_CTRL = 0x00110011
    FAN_CTRL = 0x00110012
    CPU_FAN = 0x00110013
    GPU_FAN = 0x00110014
    MID_FAN = 0x00110031
    FAN_BOOST_MODE = 0x00110018
    CPU_FAN_CURVE = 0x00110024
    GPU_FAN_CURVE = 0x00110025
    MID_FAN_CURVE = 0x00110032
    CPU_FAN_RANGE = 0x00110022
    GPU_FAN_RANGE = 0x00110023
    CPU_FAN_FLOOR = 0x00110026
    GPU_FAN_FLOOR = 0x00110027
    FAN_HYSTERESIS = 0x00110034

    # Performance profiles and temperatures
    PERFORMANCE_MODE = 0x00120075
    TEMP_CPU = 0x00120094
    TEMP_GPU = 0x00120097
    PROCESSOR_STATE = 0x00120012

    # CPU power limits (watts)
    PPT_SPPT = 0x001200A0        # slow boost / PL2
    PPT_SPL = 0x001200A3         # sustained      / PL1
    PPT_CPU = 0x001200B0         # total CPU budget on all-AMD models
    PPT_TOTAL = 0x001200B1       # total platform budget
    PPT_FPPT = 0x001200C1        # fast boost     / PL3
    PPT_CPU_TEMP = 0x0012009E    # CPU temperature target (deg C)
    PPT_GPU_TO_CPU = 0x0012009C  # NVIDIA dynamic boost -> CPU
    PPT_CROSSLOAD = 0x0012009F
    PPT_CROSSLOAD_LEGACY = 0x0012009A

    # NVIDIA GPU power limits (watts)
    NV_DYNAMIC_BOOST = 0x001200C0
    NV_TEMP_TARGET = 0x001200C2  # GPU temperature target (deg C)
    GPU_TGP_EXTRA = 0x00120098   # configurable part of the TGP
    GPU_TGP_BASE = 0x00120099    # fixed part of the TGP
    DGPU_POWER_STATE = 0x00120097

    # Misc
    GPU_ECO = 0x00090020
    GPU_MUX = 0x00090016
    APU_MEM = 0x000600C1
    BATTERY_LIMIT = 0x00120057


class PerformanceMode(IntEnum):
    BALANCED = 0
    TURBO = 1
    SILENT = 2
    FULL_SPEED = 3
    MANUAL = 4


class AsusAcpi:
    """Thread safe wrapper around the ``ATKACPI`` device.

    A single instance is shared by the whole program.  All calls are
    serialised with a re-entrant lock because the ACPI method tunnel is not
    re-entrant and must not be called from two threads at once.
    """

    def __init__(self, device_path: str = DEVICE_PATH) -> None:
        self._device_path = device_path
        self._handle: Optional[int] = None
        self._lock = threading.RLock()
        self._support_cache: Dict[int, bool] = {}
        self._last_error: Optional[str] = None
        self._calls = 0

    # -- lifecycle ---------------------------------------------------------

    def open(self) -> bool:
        """Open the driver handle.  Returns ``True`` when the device is usable."""
        with self._lock:
            if self._handle:
                return True
            handle = _kernel32.CreateFileW(
                self._device_path,
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ_WRITE,
                None,
                OPEN_EXISTING,
                FILE_ATTRIBUTE_NORMAL,
                None,
            )
            if handle == INVALID_HANDLE:
                err = ctypes.get_last_error()
                self._last_error = "CreateFile(%s) failed: %d" % (self._device_path, err)
                self._handle = None
                return False
            self._handle = handle
            self._last_error = None
            self._handshake()
            return True

    def close(self) -> None:
        with self._lock:
            if self._handle:
                try:
                    _kernel32.CloseHandle(self._handle)
                except OSError:
                    pass
                self._handle = None

    def __enter__(self) -> "AsusAcpi":
        self.open()
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    @property
    def connected(self) -> bool:
        return self._handle is not None

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    @property
    def call_count(self) -> int:
        return self._calls

    def _handshake(self) -> None:
        """Send INIT/WDOG so the embedded controller accepts later commands.

        Both are optional: a platform that rejects them still accepts DSTS and
        DEVS, so failures are ignored on purpose.
        """
        try:
            self._call(METHOD_WDOG, bytes(8))
            self._call(METHOD_INIT, bytes(8))
        except AsusAcpiError:
            pass

    # -- raw transport -----------------------------------------------------

    def _call(self, method: int, args: bytes) -> bytes:
        if not self._handle:
            raise AsusAcpiError("ATKACPI device is not open")
        payload = struct.pack("<II", method, len(args)) + args
        in_buffer = ctypes.create_string_buffer(payload, len(payload))
        out_buffer = ctypes.create_string_buffer(64)
        returned = wintypes.DWORD(0)
        with self._lock:
            ok = _kernel32.DeviceIoControl(
                self._handle,
                IOCTL_CONTROL,
                ctypes.cast(in_buffer, wintypes.LPVOID),
                len(payload),
                ctypes.cast(out_buffer, wintypes.LPVOID),
                64,
                ctypes.byref(returned),
                None,
            )
            self._calls += 1
            if not ok:
                err = ctypes.get_last_error()
                self._last_error = "DeviceIoControl failed: %d" % err
                raise AsusAcpiError(self._last_error)
        return out_buffer.raw[: max(returned.value, 0)]

    # -- device get / set --------------------------------------------------

    def get_raw(self, device: int, arg: int = 0) -> Optional[bytes]:
        """Return the raw 64 byte answer of a DSTS call, or ``None``."""
        try:
            return self._call(METHOD_DSTS, struct.pack("<II", int(device), int(arg)))
        except AsusAcpiError:
            return None

    def get(self, device: int) -> Optional[int]:
        """Read a single value from the firmware.

        Returns ``None`` when the device is not implemented, otherwise the
        signed value (temp in deg C, watts, fan duty, ...).
        """
        raw = self.get_raw(device)
        if not raw or len(raw) < 4:
            return None
        value = struct.unpack("<i", raw[:4])[0]
        if value == -2 or (value & 0xFFFFFFFF) == UNSUPPORTED:
            return None
        return value - VALUE_FLAG

    def get_buffer(self, device: int, arg: int = 0, size: int = 64) -> Optional[bytes]:
        raw = self.get_raw(device, arg)
        if not raw:
            return None
        return raw[:size] if len(raw) >= size else raw.ljust(size, b"\x00")

    def set(self, device: int, value: int) -> bool:
        """Write a single value.  ``True`` when the firmware acknowledges it."""
        return self.set_buffer(device, struct.pack("<I", int(value) & 0xFFFFFFFF))

    def set_buffer(self, device: int, payload: bytes) -> bool:
        try:
            answer = self._call(METHOD_DEVS, struct.pack("<I", int(device)) + payload)
        except AsusAcpiError:
            return False
        if len(answer) < 4:
            return False
        return struct.unpack("<i", answer[:4])[0] == 1

    def supported(self, device: int) -> bool:
        """Cached capability probe (a DSTS read returning a valid value)."""
        device = int(device)
        if device not in self._support_cache:
            self._support_cache[device] = self.get(device) is not None
        return self._support_cache[device]

    def clear_support_cache(self) -> None:
        self._support_cache.clear()

    # -- fans --------------------------------------------------------------

    def fan_rpm(self, device: int) -> Optional[int]:
        """Fan speed in revolutions per minute.

        The firmware reports the speed in units of 100 rpm in the low word of
        the DSTS answer, so it is scaled here.
        """
        value = self.get(device)
        if value is None:
            return None
        raw = value & 0xFFFF
        if raw == 0 or raw > 120:
            return None
        return raw * 100

    def set_performance_mode(self, mode: int) -> bool:
        mode = int(mode)
        if self.supported(DeviceId.PERFORMANCE_MODE):
            return self.set(DeviceId.PERFORMANCE_MODE, mode)
        return self.set(DeviceId.PERFORMANCE_MODE, mode)

    def get_performance_mode(self) -> Optional[int]:
        return self.get(DeviceId.PERFORMANCE_MODE)

    def set_fan_curve(self, device: int, temps: List[int], duty: List[int]) -> bool:
        """Upload an 8 point fan curve (temperature -> duty in percent)."""
        payload = build_curve(temps, duty)
        if payload is None:
            return False
        return self.set_buffer(device, payload)

    def get_fan_curve(self, device: int, mode: int = 0) -> Optional[bytes]:
        return self.get_buffer(device, mode, CURVE_SIZE)

    def set_fan_range(self, device: int, min_duty: int, max_duty: int) -> bool:
        """Alternative (older) fan interface: only the min/max duty is given."""
        lo = clamp_int(min_duty, DUTY_MIN, DUTY_MAX) * 255 // 100
        hi = clamp_int(max_duty, DUTY_MIN, DUTY_MAX) * 255 // 100
        return self.set_buffer(device, bytes((lo & 0xFF, hi & 0xFF)))

    def set_fan_hysteresis(self, up: int, down: int, slots: int = 2) -> bool:
        payload = bytearray(16)
        for index in range(max(1, min(slots, 4))):
            payload[index * 4] = clamp_int(up, 0, 10)
            payload[index * 4 + 1] = clamp_int(down, 0, 10)
        return self.set_buffer(DeviceId.FAN_HYSTERESIS, bytes(payload))

    # -- thermal / power ---------------------------------------------------

    def cpu_temp(self) -> Optional[int]:
        value = self.get(DeviceId.TEMP_CPU)
        if value is None or value <= 0 or value >= 125:
            return None
        return value

    def gpu_temp(self) -> Optional[int]:
        value = self.get(DeviceId.TEMP_GPU)
        if value is None or value <= 0 or value >= 125:
            return None
        return value

    def set_cpu_power(self, spl: int, sppt: int, fppt: int) -> Dict[str, bool]:
        """Program the three CPU power limits (watts)."""
        result = {}
        if self.supported(DeviceId.PPT_CPU):
            result["cpu_total"] = self.set(DeviceId.PPT_CPU, int(spl))
        if self.supported(DeviceId.PPT_SPL):
            result["spl"] = self.set(DeviceId.PPT_SPL, int(spl))
        if self.supported(DeviceId.PPT_SPPT):
            result["sppt"] = self.set(DeviceId.PPT_SPPT, int(sppt))
        if self.supported(DeviceId.PPT_FPPT):
            result["fppt"] = self.set(DeviceId.PPT_FPPT, int(fppt))
        return result

    def set_gpu_power(self, extra_watts: int) -> Dict[str, bool]:
        result = {}
        if self.supported(DeviceId.GPU_TGP_EXTRA):
            result["tgp"] = self.set(DeviceId.GPU_TGP_EXTRA, int(extra_watts))
        return result

    def set_gpu_thermal_target(self, celsius: int) -> bool:
        if not self.supported(DeviceId.NV_TEMP_TARGET):
            return False
        return self.set(DeviceId.NV_TEMP_TARGET, int(celsius))

    def set_cpu_thermal_target(self, celsius: int) -> bool:
        if not self.supported(DeviceId.PPT_CPU_TEMP):
            return False
        return self.set(DeviceId.PPT_CPU_TEMP, int(celsius))

    # -- inventory ---------------------------------------------------------

    def capabilities(self) -> Dict[str, bool]:
        """Probe the devices that ASUSControl cares about."""
        wanted = {
            "fan_cpu": DeviceId.CPU_FAN,
            "fan_gpu": DeviceId.GPU_FAN,
            "fan_mid": DeviceId.MID_FAN,
            "fan_cpu_curve": DeviceId.CPU_FAN_CURVE,
            "fan_gpu_curve": DeviceId.GPU_FAN_CURVE,
            "fan_cpu_range": DeviceId.CPU_FAN_RANGE,
            "fan_hysteresis": DeviceId.FAN_HYSTERESIS,
            "performance_mode": DeviceId.PERFORMANCE_MODE,
            "temp_cpu": DeviceId.TEMP_CPU,
            "temp_gpu": DeviceId.TEMP_GPU,
            "ppt_spl": DeviceId.PPT_SPL,
            "ppt_sppt": DeviceId.PPT_SPPT,
            "ppt_fppt": DeviceId.PPT_FPPT,
            "ppt_cpu": DeviceId.PPT_CPU,
            "cpu_temp_target": DeviceId.PPT_CPU_TEMP,
            "gpu_tgp": DeviceId.GPU_TGP_EXTRA,
            "gpu_boost": DeviceId.NV_DYNAMIC_BOOST,
            "gpu_temp_target": DeviceId.NV_TEMP_TARGET,
        }
        return {name: self.supported(device) for name, device in wanted.items()}

    def read_power_snapshot(self) -> Dict[str, Optional[int]]:
        """Current limits, used as the baseline that is restored on exit."""
        return {
            "spl": self.get(DeviceId.PPT_SPL),
            "sppt": self.get(DeviceId.PPT_SPPT),
            "fppt": self.get(DeviceId.PPT_FPPT),
            "cpu_total": self.get(DeviceId.PPT_CPU),
            "gpu_extra": self.get(DeviceId.GPU_TGP_EXTRA),
            "gpu_boost": self.get(DeviceId.NV_DYNAMIC_BOOST),
            "gpu_temp": self.get(DeviceId.NV_TEMP_TARGET),
            "cpu_temp": self.get(DeviceId.PPT_CPU_TEMP),
            "mode": self.get(DeviceId.PERFORMANCE_MODE),
        }

    def diagnostics(self, devices: Optional[Dict[str, int]] = None) -> List[Dict[str, object]]:
        """Read a list of devices for the diagnostics report."""
        if devices is None:
            devices = {member.name: int(member) for member in DeviceId}
        rows: List[Dict[str, object]] = []
        for name, device in devices.items():
            raw = self.get_raw(device)
            if raw is None:
                rows.append({"name": name, "device": "0x%08X" % device,
                             "supported": False, "raw": "", "value": None})
                continue
            value = struct.unpack("<i", raw[:4])[0] if len(raw) >= 4 else None
            supported = value is not None and value != -2
            rows.append({
                "name": name,
                "device": "0x%08X" % device,
                "supported": supported,
                "raw": raw.hex(),
                "value": (value - VALUE_FLAG) if supported else None,
            })
        return rows


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def clamp_int(value: int, low: int, high: int) -> int:
    return low if value < low else high if value > high else value


def build_curve(temps: List[int], duty: List[int]) -> Optional[bytes]:
    """Pack two 8 element lists into the 16 byte firmware fan curve."""
    if len(temps) != CURVE_POINTS or len(duty) != CURVE_POINTS:
        return None
    if all(d == 0 for d in duty):
        return None
    t = [clamp_int(int(v), TEMP_MIN, TEMP_MAX) for v in temps]
    d = [clamp_int(int(v), DUTY_MIN, DUTY_MAX) for v in duty]
    # The firmware expects monotonically increasing temperature points.
    for index in range(1, CURVE_POINTS):
        if t[index] <= t[index - 1]:
            t[index] = min(TEMP_MAX, t[index - 1] + 1)
    return struct.pack("<8B8B", *t, *d)


def parse_curve(payload: bytes) -> Tuple[List[int], List[int]]:
    if len(payload) < CURVE_SIZE:
        payload = payload.ljust(CURVE_SIZE, b"\x00")
    temps = list(payload[:CURVE_POINTS])
    duty = list(payload[CURVE_POINTS:CURVE_SIZE])
    return temps, duty


def probedevice() -> Dict[str, object]:
    """Convenience helper used by the CLI diagnostics mode."""
    acpi = AsusAcpi()
    report: Dict[str, object] = {"connected": acpi.open()}
    if not report["connected"]:
        report["error"] = acpi.last_error
        return report
    report["capabilities"] = acpi.capabilities()
    report["devices"] = acpi.diagnostics()
    report["power"] = acpi.read_power_snapshot()
    acpi.close()
    return report
