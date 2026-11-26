"""Bilingual user interface strings (Simplified Chinese / English).

The language is selected from the configuration, defaulting to the Windows UI
language.  Keys are shared with the command line interface so that both front
ends speak with one voice.
"""

from __future__ import annotations

import ctypes
import locale
from typing import Dict

EN: Dict[str, str] = {
    "app.title": "ASUSControl",
    "app.subtitle": "Fan, power and thermal wall control for ASUS laptops",
    "nav.dashboard": "Dashboard",
    "nav.fans": "Fans",
    "nav.limits": "Power & Walls",
    "nav.log": "Event log",
    "nav.about": "About",

    "state.connected": "Connected",
    "state.disconnected": "Not connected",
    "state.simulation": "SIMULATION",
    "state.readonly": "Read only",
    "state.running": "Running",
    "state.stopped": "Stopped",
    "state.admin_hint": "Administrator rights are required to control the hardware.",

    "metric.cpu_temp": "CPU temperature",
    "metric.gpu_temp": "GPU temperature",
    "metric.cpu_power": "CPU package power",
    "metric.gpu_power": "GPU power",
    "metric.cpu_fan": "CPU fan",
    "metric.gpu_fan": "GPU fan",
    "metric.mode": "Performance mode",
    "metric.profile": "Profile",
    "metric.rpm": "rpm",
    "metric.watts": "W",
    "metric.none": "--",
    "metric.wall": "wall",
    "metric.under_wall": "under wall",
    "metric.throttling": "throttling",

    "dash.temp_history": "Temperature history",
    "dash.power_history": "Power history",
    "dash.walls": "Thermal walls",
    "dash.fan": "Cooling",

    "fan.title": "Fan control",
    "fan.policy": "Fan policy",
    "fan.policy.auto": "Auto (firmware)",
    "fan.policy.silent": "Silent",
    "fan.policy.balanced": "Balanced",
    "fan.policy.turbo": "Turbo",
    "fan.policy.full": "Full speed",
    "fan.policy.custom": "Custom curve",
    "fan.hint.auto": "The fans follow the profile selected by the firmware. Nothing is written.",
    "fan.hint.mode": "The ASUS performance profile is switched to the matching fan table.",
    "fan.hint.custom": "An 8 point curve is uploaded to the embedded controller.",
    "fan.curve.cpu": "CPU fan curve",
    "fan.curve.gpu": "GPU fan curve",
    "fan.curve.title": "8 point fan curves",
    "fan.curve.duty": "Duty %",
    "fan.curve.temp": "C",
    "fan.curve.write": "Upload curve",
    "fan.curve.reset": "Reset curve",
    "fan.curve.failed": "The firmware rejected the custom curve, the profile was restored.",
    "fan.manual_note": "Custom curves switch the machine to manual mode, the firmware then uses this table.",

    "limits.title": "Power limits and thermal walls",
    "limits.cpu": "CPU package limits",
    "limits.spl": "Sustained (SPL)",
    "limits.sppt": "Slow boost (SPPT)",
    "limits.fppt": "Fast boost (FPPT)",
    "limits.gpu": "GPU power",
    "limits.tgp_extra": "TGP offset",
    "limits.dynamic_boost": "Dynamic boost",
    "limits.wall_cpu": "CPU temperature wall",
    "limits.wall_gpu": "GPU temperature wall",
    "limits.wall_min": "Minimum selectable wall: 65 C. Below 75 C the wall is enforced by ASUSControl itself, because the ASUS firmware target only accepts 75 C and above.",
    "limits.apply": "Apply",
    "limits.reset": "Defaults",
    "limits.profiles": "Profiles",
    "limits.live": "Live state",
    "limits.cpu_temp": "CPU now",
    "limits.gpu_temp": "GPU now",
    "limits.cpu_budget": "CPU budget",
    "limits.gpu_budget": "GPU budget",
    "limits.profile.quiet": "Quiet",
    "limits.profile.balanced": "Balanced",
    "limits.profile.performance": "Performance",
    "limits.profile.cool": "Cool & quiet",

    "log.title": "Event log",
    "log.clear": "Clear view",
    "log.folder": "Open log folder",
    "log.empty": "No events yet.",

    "about.title": "About ASUSControl",
    "about.version": "Version",
    "about.build": "Build",
    "about.license": "License",
    "about.author": "Developer",
    "about.contact": "Contact",
    "about.model": "This machine",
    "about.platform": "Platform capabilities",
    "about.disclaimer": (
        "ASUSControl talks to the ASUS ACPI interface of your own laptop. "
        "Changing fans, power limits or temperature targets is done at your own risk. "
        "The software never writes a value outside the ranges documented for ASUS hardware, "
        "restores the firmware defaults on exit and falls back to the safe profile when a "
        "temperature leaves the configured band."),
    "about.support": "Supported models",
    "about.made": "Made for the ASUS TUF Gaming A14 and the wider ASUS laptop family.",

    "cap.name": "Capability",
    "cap.state": "State",
    "cap.yes": "supported",
    "cap.no": "not available",

    "btn.close": "Close",
    "btn.save": "Save",
    "btn.cancel": "Cancel",
    "btn.exit": "Exit",
    "btn.minimise": "Minimise",

    "exit.confirm": "Restore the firmware defaults and exit?",

    "cli.no_device": "The ASUS ACPI interface is not available. Run ASUSControl as administrator.",
    "cli.report": "Diagnostic report written to",
    "cli.unknown": "Unknown command",
}

ZH: Dict[str, str] = {
    "app.title": "ASUSControl",
    "app.subtitle": "华硕笔记本风扇、功耗与温度墙控制中心",
    "nav.dashboard": "仪表盘",
    "nav.fans": "风扇",
    "nav.limits": "功耗与温度墙",
    "nav.log": "事件日志",
    "nav.about": "关于",

    "state.connected": "已连接",
    "state.disconnected": "未连接",
    "state.simulation": "模拟模式",
    "state.readonly": "只读",
    "state.running": "运行中",
    "state.stopped": "已停止",
    "state.admin_hint": "需要管理员权限才能控制硬件。",

    "metric.cpu_temp": "CPU 温度",
    "metric.gpu_temp": "GPU 温度",
    "metric.cpu_power": "CPU 封装功耗",
    "metric.gpu_power": "GPU 功耗",
    "metric.cpu_fan": "CPU 风扇",
    "metric.gpu_fan": "GPU 风扇",
    "metric.mode": "性能模式",
    "metric.profile": "配置文件",
    "metric.rpm": "转/分",
    "metric.watts": "瓦",
    "metric.none": "--",
    "metric.wall": "温度墙",
    "metric.under_wall": "低于温度墙",
    "metric.throttling": "正在限流",

    "dash.temp_history": "温度历史",
    "dash.power_history": "功耗历史",
    "dash.walls": "温度墙",
    "dash.fan": "散热",

    "fan.title": "风扇控制",
    "fan.policy": "风扇策略",
    "fan.policy.auto": "自动（固件）",
    "fan.policy.silent": "静音",
    "fan.policy.balanced": "均衡",
    "fan.policy.turbo": "增强",
    "fan.policy.full": "全速",
    "fan.policy.custom": "自定义曲线",
    "fan.hint.auto": "风扇完全交由固件按当前性能模式控制，软件不写入任何参数。",
    "fan.hint.mode": "切换华硕性能模式，使用固件内置的对应风扇曲线。",
    "fan.hint.custom": "向嵌入式控制器上传 8 点自定义风扇曲线。",
    "fan.curve.cpu": "CPU 风扇曲线",
    "fan.curve.gpu": "GPU 风扇曲线",
    "fan.curve.title": "8 点风扇曲线",
    "fan.curve.duty": "转速 %",
    "fan.curve.temp": "℃",
    "fan.curve.write": "上传曲线",
    "fan.curve.reset": "恢复默认曲线",
    "fan.curve.failed": "固件拒绝了自定义曲线，已恢复原配置。",
    "fan.manual_note": "自定义曲线会使机器进入手动模式，固件将改用本表控制风扇。",

    "limits.title": "功耗限制与温度墙",
    "limits.cpu": "CPU 封装功耗限制",
    "limits.spl": "持续功耗 (SPL)",
    "limits.sppt": "慢速加速 (SPPT)",
    "limits.fppt": "快速加速 (FPPT)",
    "limits.gpu": "GPU 功耗",
    "limits.tgp_extra": "TGP 增量",
    "limits.dynamic_boost": "动态加速",
    "limits.wall_cpu": "CPU 温度墙",
    "limits.wall_gpu": "GPU 温度墙",
    "limits.wall_min": "温度墙最低可选 65 ℃。低于 75 ℃ 时由 ASUSControl 闭环控制实现，因为华硕固件的硬件温度目标最低只支持 75 ℃。",
    "limits.apply": "应用",
    "limits.reset": "恢复默认",
    "limits.profiles": "预设方案",
    "limits.live": "实时状态",
    "limits.cpu_temp": "当前 CPU",
    "limits.gpu_temp": "当前 GPU",
    "limits.cpu_budget": "CPU 预算",
    "limits.gpu_budget": "GPU 预算",
    "limits.profile.quiet": "静音",
    "limits.profile.balanced": "均衡",
    "limits.profile.performance": "性能",
    "limits.profile.cool": "低温优先",

    "log.title": "事件日志",
    "log.clear": "清空视图",
    "log.folder": "打开日志目录",
    "log.empty": "暂无事件。",

    "about.title": "关于 ASUSControl",
    "about.version": "版本",
    "about.build": "构建",
    "about.license": "许可证",
    "about.author": "开发者",
    "about.contact": "联系方式",
    "about.model": "本机型号",
    "about.platform": "平台能力检测",
    "about.disclaimer": (
        "ASUSControl 通过本机华硕 ACPI 接口直接与嵌入式控制器通信。"
        "调整风扇、功耗限制与温度目标存在风险，请自行承担。"
        "软件不会写入超出华硕硬件公开范围的数值，退出时恢复固件默认值，"
        "温度越界时会自动回退到安全配置。"),
    "about.support": "支持的机型",
    "about.made": "为华硕 TUF Gaming A14 及更广泛的华硕笔记本产品线打造。",

    "cap.name": "能力项",
    "cap.state": "状态",
    "cap.yes": "支持",
    "cap.no": "不可用",

    "btn.close": "关闭",
    "btn.save": "保存",
    "btn.cancel": "取消",
    "btn.exit": "退出",
    "btn.minimise": "最小化",

    "exit.confirm": "恢复固件默认值并退出？",

    "cli.no_device": "无法访问华硕 ACPI 接口，请以管理员身份运行 ASUSControl。",
    "cli.report": "诊断报告已写入",
    "cli.unknown": "未知命令",
}

CATALOGS = {"en": EN, "zh": ZH}


def system_language() -> str:
    """Return ``zh`` or ``en`` based on the Windows UI language."""
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        primary = lang_id & 0x3FF
        if primary == 0x04:  # LANG_CHINESE
            return "zh"
    except (AttributeError, OSError):
        pass
    try:
        code = locale.getdefaultlocale()[0] or ""
        if code.lower().startswith("zh"):
            return "zh"
    except (ValueError, TypeError):
        pass
    return "en"


class Translator:
    def __init__(self, language: str = "auto") -> None:
        self.language = system_language() if language in (None, "", "auto") else language
        if self.language not in CATALOGS:
            self.language = "en"

    def set_language(self, language: str) -> None:
        if language in ("zh", "en"):
            self.language = language

    def __call__(self, key: str, **kwargs: object) -> str:
        text = CATALOGS[self.language].get(key)
        if text is None:
            text = EN.get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError):
                return text
        return text

    def toggle(self) -> str:
        self.language = "en" if self.language == "zh" else "zh"
        return self.language
