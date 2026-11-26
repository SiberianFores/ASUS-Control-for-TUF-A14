"""Persistent configuration for ASUSControl.

The configuration is a plain JSON document stored in the per user application
data folder, so it is easy to back up, diff and ship inside a profile.  Every
value that reaches the firmware is clamped here first: the configuration file
is user editable and must never be able to push the hardware outside of the
ranges that ASUSControl considers safe.
"""

from __future__ import annotations

import copy
import json
import os
import threading
from typing import Any, Dict, List, Optional

from .version import APP_NAME

#: Minimum temperature a user is allowed to select for a thermal wall.
WALL_TEMP_FLOOR = 65
#: Hard upper bound for a user selectable thermal wall.
WALL_TEMP_CEILING = 100
#: Absolute safety limit - the controller panics above this.
WALL_TEMP_PANIC = 105

DEFAULT_CURVE_TEMPS = [30, 40, 50, 60, 70, 80, 90, 100]


def _curve(duty: List[int]) -> Dict[str, List[int]]:
    return {"temps": list(DEFAULT_CURVE_TEMPS), "duty": list(duty)}


DEFAULTS: Dict[str, Any] = {
    "schema": 1,
    "ui": {
        "language": "auto",          # auto | zh | en
        "show_advanced": False,
        "start_view": "dashboard",
    },
    "startup": {
        "apply_on_launch": True,
        "restore_on_exit": True,
        "confirm_exit": False,
    },
    "fan": {
        "policy": "auto",            # auto | silent | balanced | turbo | full | custom
        "manual_mode": True,         # switch to mode 4 before uploading curves
        "hysteresis_up": 3,
        "hysteresis_down": 3,
        "cpu_curve": _curve([0, 10, 22, 35, 50, 65, 80, 100]),
        "gpu_curve": _curve([0, 10, 22, 35, 50, 65, 80, 100]),
        "mid_curve": _curve([0, 10, 22, 35, 50, 65, 80, 100]),
    },
    "power": {
        "apply": True,
        "cpu": {
            "spl": 55,               # sustained package power (W)
            "sppt": 65,              # slow boost (W)
            "fppt": 75,              # fast boost (W)
        },
        "gpu": {
            "tgp_extra": 15,         # configurable part of the TGP (W)
            "dynamic_boost": 15,     # NVIDIA dynamic boost (W)
        },
    },
    "wall": {
        "enabled": True,
        "tick_ms": 500,
        "emergency_margin": 6,       # deg C above the wall before the panic path
        "cpu": {
            "target": 90,
            "floor_w": 12,           # lowest power the controller may fall back to
            "gain": 2.0,             # watts per deg C and second
            "recover_wps": 1.5,
            "predict_seconds": 3.0,
        },
        "gpu": {
            "target": 87,
            "floor_w": 20,
            "gain": 2.0,
            "recover_wps": 1.5,
            "predict_seconds": 3.0,
        },
    },
    "safety": {
        "panic_action": "restore",   # restore | fans
    },
}

PROFILES: Dict[str, Dict[str, Any]] = {
    "quiet": {
        "label_en": "Quiet",
        "label_zh": "静音",
        "fan": {"policy": "silent"},
        "power": {"cpu": {"spl": 35, "sppt": 45, "fppt": 55},
                  "gpu": {"tgp_extra": 5, "dynamic_boost": 10}},
    },
    "balanced": {
        "label_en": "Balanced",
        "label_zh": "均衡",
        "fan": {"policy": "balanced"},
        "power": {"cpu": {"spl": 55, "sppt": 65, "fppt": 75},
                  "gpu": {"tgp_extra": 15, "dynamic_boost": 15}},
    },
    "performance": {
        "label_en": "Performance",
        "label_zh": "性能",
        "fan": {"policy": "turbo"},
        "power": {"cpu": {"spl": 70, "sppt": 80, "fppt": 90},
                  "gpu": {"tgp_extra": 25, "dynamic_boost": 20}},
    },
    "cool": {
        "label_en": "Cool & Quiet",
        "label_zh": "低温优先",
        "fan": {"policy": "custom",
                "cpu_curve": _curve([25, 45, 60, 72, 82, 90, 96, 100]),
                "gpu_curve": _curve([25, 45, 60, 72, 82, 90, 96, 100])},
        "wall": {"cpu": {"target": 75}, "gpu": {"target": 72}},
        "power": {"cpu": {"spl": 45, "sppt": 55, "fppt": 65},
                  "gpu": {"tgp_extra": 10, "dynamic_boost": 10}},
    },
}

FAN_POLICIES = ("auto", "silent", "balanced", "turbo", "full", "custom")


def app_data_dir() -> str:
    """Return the per user data directory.

    ``%APPDATA%`` is used as a fallback only: the shell API resolves the folder
    correctly even when the process inherited a code page mangled environment
    block (which happens when ASUSControl is started from another launcher).
    """
    path = ""
    try:
        import ctypes
        buffer = ctypes.create_unicode_buffer(260)
        CSIDL_APPDATA = 0x001A
        if ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_APPDATA, None, 0,
                                                  buffer) == 0 and buffer.value:
            path = buffer.value
    except (AttributeError, OSError, ValueError):
        path = ""
    if not path:
        path = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(path, APP_NAME)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _clamp(value: int, low: int, high: int) -> int:
    return low if value < low else high if value > high else value


def normalise(data: Dict[str, Any]) -> Dict[str, Any]:
    """Clamp a configuration document into the supported space."""
    cfg = _deep_merge(DEFAULTS, data or {})

    # fans
    fan = cfg["fan"]
    if fan.get("policy") not in FAN_POLICIES:
        fan["policy"] = "auto"
    fan["hysteresis_up"] = _clamp(int(fan.get("hysteresis_up", 3)), 0, 10)
    fan["hysteresis_down"] = _clamp(int(fan.get("hysteresis_down", 3)), 0, 10)
    for key in ("cpu_curve", "gpu_curve", "mid_curve"):
        curve = fan.get(key) or {}
        temps = [int(v) for v in curve.get("temps", DEFAULT_CURVE_TEMPS)]
        duty = [int(v) for v in curve.get("duty", [0] * 8)]
        if len(temps) != 8:
            temps = list(DEFAULT_CURVE_TEMPS)
        if len(duty) != 8:
            duty = [0, 10, 22, 35, 50, 65, 80, 100]
        fan[key] = {
            "temps": [_clamp(v, 0, 120) for v in temps],
            "duty": [_clamp(v, 0, 100) for v in duty],
        }

    # power
    power = cfg["power"]
    power["apply"] = bool(power.get("apply", True))
    cpu = power["cpu"]
    cpu["spl"] = _clamp(int(cpu.get("spl", 55)), 5, 150)
    cpu["sppt"] = _clamp(int(cpu.get("sppt", 65)), cpu["spl"], 150)
    cpu["fppt"] = _clamp(int(cpu.get("fppt", 75)), cpu["sppt"], 180)
    gpu = power["gpu"]
    gpu["tgp_extra"] = _clamp(int(gpu.get("tgp_extra", 15)), 0, 70)
    gpu["dynamic_boost"] = _clamp(int(gpu.get("dynamic_boost", 15)), 5, 25)

    # wall
    wall = cfg["wall"]
    wall["tick_ms"] = _clamp(int(wall.get("tick_ms", 500)), 200, 2000)
    wall["emergency_margin"] = _clamp(int(wall.get("emergency_margin", 6)), 3, 15)
    for name in ("cpu", "gpu"):
        section = wall[name]
        section["target"] = _clamp(int(section.get("target", 90)), WALL_TEMP_FLOOR, WALL_TEMP_CEILING)
        section["floor_w"] = _clamp(int(section.get("floor_w", 12)), 5, 120)
        section["gain"] = float(max(0.2, min(10.0, float(section.get("gain", 2.0)))))
        section["recover_wps"] = float(max(0.1, min(10.0, float(section.get("recover_wps", 1.5)))))
        section["predict_seconds"] = float(max(0.0, min(10.0, float(section.get("predict_seconds", 3.0)))))

    if cfg["safety"].get("panic_action") not in ("restore", "fans"):
        cfg["safety"]["panic_action"] = "restore"
    if cfg["ui"].get("language") not in ("auto", "zh", "en"):
        cfg["ui"]["language"] = "auto"
    return cfg


class Config:
    """Load/save helper around the JSON document (thread safe)."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or os.path.join(app_data_dir(), "config.json")
        self._lock = threading.RLock()
        self._data: Dict[str, Any] = copy.deepcopy(DEFAULTS)
        self._dirty = False
        self.load()

    # -- io ----------------------------------------------------------------

    def load(self) -> None:
        with self._lock:
            try:
                with open(self.path, "r", encoding="utf-8") as handle:
                    raw = json.load(handle)
                self._data = normalise(raw)
            except FileNotFoundError:
                self._data = copy.deepcopy(DEFAULTS)
                self._dirty = True
            except (json.JSONDecodeError, OSError, TypeError, ValueError):
                # a broken file must not stop the program from starting
                self._data = copy.deepcopy(DEFAULTS)
                self._dirty = True
            if self._dirty:
                self.save()

    def save(self) -> bool:
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                temp = self.path + ".tmp"
                with open(temp, "w", encoding="utf-8") as handle:
                    json.dump(self._data, handle, indent=2, ensure_ascii=False)
                os.replace(temp, self.path)
                self._dirty = False
                return True
            except OSError:
                return False

    # -- access ------------------------------------------------------------

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value: Any, save: bool = True) -> None:
        with self._lock:
            parts = dotted.split(".")
            node = self._data
            for part in parts[:-1]:
                if not isinstance(node.get(part), dict):
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
            self._data = normalise(self._data)
            self._dirty = True
            if save:
                self.save()

    def update(self, patch: Dict[str, Any], save: bool = True) -> None:
        with self._lock:
            self._data = normalise(_deep_merge(self._data, patch))
            self._dirty = True
            if save:
                self.save()

    def as_dict(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def reset(self) -> None:
        with self._lock:
            self._data = copy.deepcopy(DEFAULTS)
            self.save()

    # -- profiles ----------------------------------------------------------

    @staticmethod
    def profile_names() -> List[str]:
        return list(PROFILES.keys())

    def apply_profile(self, name: str) -> bool:
        profile = PROFILES.get(name)
        if not profile:
            return False
        patch = {key: value for key, value in profile.items() if not key.startswith("label_")}
        self.update(patch)
        return True
