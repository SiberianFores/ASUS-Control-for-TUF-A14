"""The ASUSControl desktop user interface (Tkinter, dark theme, bilingual)."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox
from typing import Dict, List, Optional

from . import widgets as W
from .config import WALL_TEMP_CEILING, WALL_TEMP_FLOOR, PROFILES, Config
from .control import ControlEngine, Snapshot
from .i18n import Translator
from .version import (APP_NAME, AUTHOR, BUILD, CONTACT, COPYRIGHT, LICENSE_NAME,
                      TARGET_MODELS, VERSION)

log = logging.getLogger("asuscontrol.gui")

CAPABILITY_LABELS = {
    "performance_mode": ("Performance profiles", "性能模式"),
    "fan_cpu": ("CPU fan", "CPU 风扇"),
    "fan_gpu": ("GPU fan", "GPU 风扇"),
    "fan_mid": ("Middle fan", "中置风扇"),
    "fan_cpu_curve": ("Custom CPU curve", "CPU 自定义曲线"),
    "fan_gpu_curve": ("Custom GPU curve", "GPU 自定义曲线"),
    "fan_cpu_range": ("Fan range", "风扇范围"),
    "fan_hysteresis": ("Fan hysteresis", "风扇迟滞"),
    "temp_cpu": ("CPU temperature", "CPU 温度"),
    "temp_gpu": ("GPU temperature", "GPU 温度"),
    "ppt_spl": ("CPU sustained limit", "CPU 持续功耗"),
    "ppt_sppt": ("CPU slow boost", "CPU 慢速加速"),
    "ppt_fppt": ("CPU fast boost", "CPU 快速加速"),
    "ppt_cpu": ("CPU total budget", "CPU 总功耗"),
    "cpu_temp_target": ("CPU hardware target", "CPU 硬件温度目标"),
    "gpu_tgp": ("GPU TGP offset", "GPU TGP 增量"),
    "gpu_boost": ("GPU dynamic boost", "GPU 动态加速"),
    "gpu_temp_target": ("GPU hardware target", "GPU 硬件温度目标"),
}

PROFILE_LABELS = {
    "quiet": ("limits.profile.quiet", "静音"),
    "balanced": ("limits.profile.balanced", "均衡"),
    "performance": ("limits.profile.performance", "性能"),
    "cool": ("limits.profile.cool", "低温优先"),
}


class ASUSControlApp:
    """Main window.  One instance owns the engine and every view."""

    def __init__(self, config: Config, engine: ControlEngine,
                 translator: Translator, simulation: bool = False,
                 model: str = "", admin: bool = True) -> None:
        self.config = config
        self.engine = engine
        self.tr = translator
        self.simulation = simulation
        self.model = model
        self.is_admin = admin

        self.root = tk.Tk()
        self.root.title("%s %s" % (APP_NAME, VERSION))
        self.root.configure(bg=W.BG)
        self.root.geometry("1180x760")
        self.root.minsize(1000, 660)
        self._icon_photo: Optional[tk.PhotoImage] = None
        self._set_icon()

        self.views: Dict[str, tk.Frame] = {}
        self.nav_buttons: Dict[str, W.NavButton] = {}
        self.current_view = "dashboard"

        self._event_index = 0
        self._last_snapshot: Optional[Snapshot] = None
        self._curve_sliders: Dict[str, List[W.VerticalDutySlider]] = {}
        self._suspend_scale_callbacks = False
        self.restart = False

        self._build_shell()
        self._build_views()
        self._select_view("dashboard")
        self._refresh()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<F5>", lambda _e: self.engine.request_reapply())

    # -- window chrome -----------------------------------------------------

    def _set_icon(self) -> None:
        icon_path = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(__file__)),
                                 "assets", "icon.png")
        if os.path.exists(icon_path):
            try:
                self._icon_photo = tk.PhotoImage(file=icon_path)
                self.root.iconphoto(True, self._icon_photo)
            except tk.TclError:
                pass

    def _build_shell(self) -> None:
        self.header = tk.Frame(self.root, bg=W.BG, height=74)
        self.header.pack(fill="x", padx=0, pady=0)
        self.header.pack_propagate(False)

        left = tk.Frame(self.header, bg=W.BG)
        left.pack(side="left", padx=22, pady=14)
        tk.Label(left, text="ASUSControl", bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(19, "bold", self.tr.language)).pack(anchor="w")
        tk.Label(left, text=self.tr("app.subtitle"), bg=W.BG, fg=W.TEXT_DIM,
                 font=W.ui_font(9, language=self.tr.language)).pack(anchor="w")

        right = tk.Frame(self.header, bg=W.BG)
        right.pack(side="right", padx=22)

        badge_text = self.tr("state.simulation") if self.simulation else (
            self.tr("state.connected") if self.is_admin else self.tr("state.readonly"))
        badge_colour = W.ACCENT if not self.simulation else W.WARN
        if not self.is_admin and not self.simulation:
            badge_colour = W.DANGER
        self.state_badge = tk.Label(right, text="  %s  " % badge_text, bg=badge_colour,
                                    fg="#101418", font=W.ui_font(9, "bold", self.tr.language))
        self.state_badge.pack(side="right", padx=(10, 0), pady=22)

        self.lang_button = W.FlatButton(
            right, "EN" if self.tr.language == "zh" else "中文",
            command=self._toggle_language, padx=12, pady=6,
            font=W.ui_font(9, language=self.tr.language))
        self.lang_button.pack(side="right", padx=(10, 0), pady=22)

        self.profile_label = tk.Label(right, text="", bg=W.BG, fg=W.TEXT_DIM,
                                      font=W.ui_font(9, language=self.tr.language))
        self.profile_label.pack(side="right", pady=22)

        self.body = tk.Frame(self.root, bg=W.BG)
        self.body.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(self.body, bg=W.BG, width=196)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.content = tk.Frame(self.body, bg=W.BG)
        self.content.pack(side="left", fill="both", expand=True, padx=(0, 18))

        self.statusbar = tk.Frame(self.root, bg=W.PANEL, height=30)
        self.statusbar.pack(fill="x", side="bottom")
        self.statusbar.pack_propagate(False)
        self.status_left = tk.Label(self.statusbar, text="", bg=W.PANEL, fg=W.TEXT_DIM,
                                    font=W.ui_font(9, language=self.tr.language), anchor="w")
        self.status_left.pack(side="left", padx=16)
        self.status_right = tk.Label(self.statusbar, text="", bg=W.PANEL, fg=W.TEXT_FAINT,
                                     font=W.ui_font(9, language=self.tr.language), anchor="e")
        self.status_right.pack(side="right", padx=16)

        nav_items = (
            ("dashboard", "nav.dashboard"),
            ("fans", "nav.fans"),
            ("limits", "nav.limits"),
            ("log", "nav.log"),
            ("about", "nav.about"),
        )
        tk.Frame(self.sidebar, bg=W.BG, height=6).pack(fill="x")
        for key, label in nav_items:
            button = W.NavButton(self.sidebar, self.tr(label),
                                 command=lambda k=key: self._select_view(k),
                                 font=W.ui_font(10, language=self.tr.language))
            button.pack(fill="x", padx=10, pady=1)
            self.nav_buttons[key] = button

        user = tk.Frame(self.sidebar, bg=W.BG)
        user.pack(side="bottom", fill="x", padx=18, pady=12)
        tk.Label(user, text="%s %s" % (APP_NAME, VERSION), bg=W.BG, fg=W.TEXT_FAINT,
                 font=W.ui_font(8, language=self.tr.language)).pack(anchor="w")
        tk.Label(user, text="© 2026 SiberianFores", bg=W.BG, fg=W.TEXT_FAINT,
                 font=W.ui_font(7, language=self.tr.language)).pack(anchor="w")

    # -- views -------------------------------------------------------------

    def _build_views(self) -> None:
        self.views["dashboard"] = self._build_dashboard()
        self.views["fans"] = self._build_fans()
        self.views["limits"] = self._build_limits()
        self.views["log"] = self._build_log()
        self.views["about"] = self._build_about()

    def _view_frame(self, parent: tk.Misc) -> tk.Frame:
        frame = tk.Frame(parent, bg=W.BG)
        frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        return frame

    # -- dashboard ---------------------------------------------------------

    def _build_dashboard(self) -> tk.Frame:
        frame = self._view_frame(self.content)

        header = tk.Frame(frame, bg=W.BG)
        header.pack(fill="x", pady=(6, 10))
        tk.Label(header, text=self.tr("nav.dashboard"), bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(16, "bold", self.tr.language)).pack(side="left")
        self.dash_subtitle = tk.Label(header, text="", bg=W.BG, fg=W.TEXT_FAINT,
                                      font=W.ui_font(9, language=self.tr.language))
        self.dash_subtitle.pack(side="left", padx=(12, 0))
        W.FlatButton(header, "⟳  " + ("刷新" if self.tr.language == "zh" else "Refresh"),
                     command=self.engine.request_reapply, padx=12, pady=5,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="right")

        metrics = tk.Frame(frame, bg=W.BG)
        metrics.pack(fill="x")
        for index in range(4):
            metrics.columnconfigure(index, weight=1, uniform="metric")

        self.card_cpu_temp = W.MetricCard(metrics, self.tr("metric.cpu_temp"), "°C",
                                          self.tr.language)
        self.card_gpu_temp = W.MetricCard(metrics, self.tr("metric.gpu_temp"), "°C",
                                          self.tr.language)
        self.card_cpu_power = W.MetricCard(metrics, self.tr("metric.cpu_power"), "W",
                                           self.tr.language)
        self.card_gpu_power = W.MetricCard(metrics, self.tr("metric.gpu_power"), "W",
                                           self.tr.language)
        for column, card in enumerate((self.card_cpu_temp, self.card_gpu_temp,
                                       self.card_cpu_power, self.card_gpu_power)):
            padx = (0, 10) if column < 3 else 0
            card.grid(row=0, column=column, sticky="nsew", padx=padx, pady=(0, 10))

        charts = tk.Frame(frame, bg=W.BG)
        charts.pack(fill="both", expand=True, pady=(0, 10))
        charts.columnconfigure(0, weight=1)
        charts.columnconfigure(1, weight=1)
        charts.rowconfigure(0, weight=1)

        temp_card = W.Card(charts)
        temp_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        tk.Label(temp_card.inner, text=self.tr("dash.temp_history"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")
        self.spark_cpu_temp = W.Sparkline(temp_card.inner, height=88,
                                          series_label="CPU °C")
        self.spark_cpu_temp.configure(bg=W.PANEL)
        self.spark_cpu_temp.set_colour(W.CPU_COLOR)
        self.spark_cpu_temp.set_range(maximum=105, minimum=30)
        self.spark_cpu_temp.pack(fill="both", expand=True, pady=(6, 2))
        self.spark_gpu_temp = W.Sparkline(temp_card.inner, height=88,
                                          series_label="GPU °C")
        self.spark_gpu_temp.configure(bg=W.PANEL)
        self.spark_gpu_temp.set_colour(W.GPU_COLOR)
        self.spark_gpu_temp.set_range(maximum=105, minimum=30)
        self.spark_gpu_temp.pack(fill="both", expand=True, pady=(2, 0))

        power_card = W.Card(charts)
        power_card.grid(row=0, column=1, sticky="nsew")
        tk.Label(power_card.inner, text=self.tr("dash.power_history"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")
        self.spark_cpu_power = W.Sparkline(power_card.inner, height=88,
                                           series_label="CPU W")
        self.spark_cpu_power.configure(bg=W.PANEL)
        self.spark_cpu_power.set_colour(W.CPU_COLOR)
        self.spark_cpu_power.set_range(maximum=100, minimum=0)
        self.spark_cpu_power.pack(fill="both", expand=True, pady=(6, 2))
        self.spark_gpu_power = W.Sparkline(power_card.inner, height=88,
                                           series_label="GPU W")
        self.spark_gpu_power.configure(bg=W.PANEL)
        self.spark_gpu_power.set_colour(W.GPU_COLOR)
        self.spark_gpu_power.set_range(maximum=140, minimum=0)
        self.spark_gpu_power.pack(fill="both", expand=True, pady=(2, 0))

        bottom = tk.Frame(frame, bg=W.BG)
        bottom.pack(fill="x")
        bottom.columnconfigure(0, weight=1)
        bottom.columnconfigure(1, weight=1)

        fan_card = W.Card(bottom)
        fan_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        tk.Label(fan_card.inner, text=self.tr("dash.fan"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")

        row = tk.Frame(fan_card.inner, bg=W.PANEL)
        row.pack(fill="x", pady=(8, 4))
        tk.Label(row, text=self.tr("metric.cpu_fan"), bg=W.PANEL, fg=W.TEXT_DIM,
                 font=W.ui_font(9, language=self.tr.language)).pack(side="left")
        self.fan_cpu_value = tk.Label(row, text="--", bg=W.PANEL, fg=W.CPU_COLOR,
                                      font=W.ui_font(11, "bold", self.tr.language))
        self.fan_cpu_value.pack(side="right")
        self.bar_cpu_fan = W.LevelBar(fan_card.inner, colour=W.CPU_COLOR)
        self.bar_cpu_fan.pack(fill="x", pady=(0, 8))

        row = tk.Frame(fan_card.inner, bg=W.PANEL)
        row.pack(fill="x", pady=(0, 4))
        tk.Label(row, text=self.tr("metric.gpu_fan"), bg=W.PANEL, fg=W.TEXT_DIM,
                 font=W.ui_font(9, language=self.tr.language)).pack(side="left")
        self.fan_gpu_value = tk.Label(row, text="--", bg=W.PANEL, fg=W.GPU_COLOR,
                                      font=W.ui_font(11, "bold", self.tr.language))
        self.fan_gpu_value.pack(side="right")
        self.bar_gpu_fan = W.LevelBar(fan_card.inner, colour=W.GPU_COLOR)
        self.bar_gpu_fan.pack(fill="x")

        wall_card = W.Card(bottom)
        wall_card.grid(row=0, column=1, sticky="nsew")
        tk.Label(wall_card.inner, text=self.tr("dash.walls"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")
        self.wall_cpu_status = tk.Label(wall_card.inner, text="", bg=W.PANEL, fg=W.TEXT_DIM,
                                        font=W.ui_font(9, language=self.tr.language),
                                        anchor="w", justify="left")
        self.wall_cpu_status.pack(fill="x", pady=(8, 2))
        self.wall_gpu_status = tk.Label(wall_card.inner, text="", bg=W.PANEL, fg=W.TEXT_DIM,
                                        font=W.ui_font(9, language=self.tr.language),
                                        anchor="w", justify="left")
        self.wall_gpu_status.pack(fill="x", pady=(0, 2))
        self.wall_power_status = tk.Label(wall_card.inner, text="", bg=W.PANEL, fg=W.TEXT_FAINT,
                                          font=W.ui_font(9, language=self.tr.language),
                                          anchor="w", justify="left")
        self.wall_power_status.pack(fill="x")
        return frame

    # -- fans --------------------------------------------------------------

    def _build_fans(self) -> tk.Frame:
        frame = self._view_frame(self.content)

        header = tk.Frame(frame, bg=W.BG)
        header.pack(fill="x", pady=(6, 10))
        tk.Label(header, text=self.tr("fan.title"), bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(16, "bold", self.tr.language)).pack(side="left")

        policy_card = W.Card(frame)
        policy_card.pack(fill="x", pady=(0, 10))
        tk.Label(policy_card.inner, text=self.tr("fan.policy"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")

        buttons = tk.Frame(policy_card.inner, bg=W.PANEL)
        buttons.pack(fill="x", pady=(8, 0))
        self.policy_buttons: Dict[str, W.FlatButton] = {}
        policies = ("auto", "silent", "balanced", "turbo", "full", "custom")
        for index, policy in enumerate(policies):
            button = W.FlatButton(buttons, self.tr("fan.policy." + policy),
                                  command=lambda p=policy: self._set_policy(p),
                                  padx=14, pady=7,
                                  font=W.ui_font(9, language=self.tr.language))
            button.grid(row=0, column=index, padx=(0, 6))
            self.policy_buttons[policy] = button

        self.policy_hint = tk.Label(policy_card.inner, text="", bg=W.PANEL, fg=W.TEXT_FAINT,
                                    font=W.ui_font(9, language=self.tr.language),
                                    anchor="w", justify="left", wraplength=880)
        self.policy_hint.pack(fill="x", pady=(8, 0))

        curve_card = W.Card(frame)
        curve_card.pack(fill="both", expand=True)
        curve_header = tk.Frame(curve_card.inner, bg=W.PANEL)
        curve_header.pack(fill="x")
        tk.Label(curve_header, text=self.tr("fan.curve.title"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(side="left")
        tk.Label(curve_header, text=self.tr("fan.manual_note"), bg=W.PANEL, fg=W.TEXT_FAINT,
                 font=W.ui_font(8, language=self.tr.language)).pack(side="left", padx=(10, 0))

        self._build_curve_block(curve_card.inner, "cpu", "fan.curve.cpu")
        self._build_curve_block(curve_card.inner, "gpu", "fan.curve.gpu")

        actions = tk.Frame(curve_card.inner, bg=W.PANEL)
        actions.pack(fill="x", pady=(8, 0))
        W.FlatButton(actions, self.tr("fan.curve.write"), command=self._upload_curves,
                     bg=W.ACCENT, fg="#101418", hover_bg=W.ACCENT_DARK,
                     font=W.ui_font(9, "bold", self.tr.language)).pack(side="left")
        W.FlatButton(actions, self.tr("fan.curve.reset"), command=self._reset_curves,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="left", padx=(8, 0))
        self.curve_status = tk.Label(actions, text="", bg=W.PANEL, fg=W.TEXT_FAINT,
                                     font=W.ui_font(9, language=self.tr.language))
        self.curve_status.pack(side="left", padx=(12, 0))
        return frame

    def _build_curve_block(self, parent: tk.Misc, channel: str, title_key: str) -> None:
        block = tk.Frame(parent, bg=W.PANEL)
        block.pack(fill="x", pady=(6, 0))

        head = tk.Frame(block, bg=W.PANEL)
        head.pack(fill="x")
        tk.Label(head, text=self.tr(title_key), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(side="left")

        row = tk.Frame(block, bg=W.PANEL, height=158)
        row.pack(fill="x")
        row.pack_propagate(False)

        section = self.config.get("fan.%s_curve" % channel) or {}
        temps = list(section.get("temps", [30, 40, 50, 60, 70, 80, 90, 100]))
        duties = list(section.get("duty", [0, 10, 22, 35, 50, 65, 80, 100]))
        sliders: List[W.VerticalDutySlider] = []
        for index in range(8):
            column = W.VerticalDutySlider(row, temps[index] if index < len(temps) else 0,
                                          duties[index] if index < len(duties) else 0,
                                          self.tr.language,
                                          command=lambda c=channel: self._on_curve_change(c))
            column.pack(side="left", fill="both", expand=True, padx=3)
            sliders.append(column)
        self._curve_sliders[channel] = sliders

    def _on_curve_change(self, channel: str) -> None:
        if self._suspend_scale_callbacks:
            return
        duties = [slider.get() for slider in self._curve_sliders.get(channel, [])]
        if len(duties) == 8:
            self.config.set("fan.%s_curve.duty" % channel, duties, save=False)

    def _set_policy(self, policy: str) -> None:
        self.engine.set_fan_policy(policy)
        self._update_policy_buttons(policy)

    def _update_policy_buttons(self, policy: str) -> None:
        for key, button in getattr(self, "policy_buttons", {}).items():
            button.set_active(key == policy)
        hint = {
            "auto": "fan.hint.auto",
            "silent": "fan.hint.mode",
            "balanced": "fan.hint.mode",
            "turbo": "fan.hint.mode",
            "full": "fan.hint.mode",
            "custom": "fan.hint.custom",
        }.get(policy, "fan.hint.auto")
        try:
            self.policy_hint.configure(text=self.tr(hint))
        except tk.TclError:
            pass

    def _upload_curves(self) -> None:
        cpu = self.config.get("fan.cpu_curve") or {}
        gpu = self.config.get("fan.gpu_curve") or {}
        self.engine.set_curves(list(cpu.get("duty", [])), list(gpu.get("duty", [])),
                               list(cpu.get("temps", [])), list(gpu.get("temps", [])))
        self.config.set("fan.policy", "custom")
        self._update_policy_buttons("custom")
        self.curve_status.configure(text=("曲线已上传" if self.tr.language == "zh" else "Curve uploaded"),
                                    fg=W.OK)

    def _reset_curves(self) -> None:
        defaults = {
            "cpu_curve": {"temps": [30, 40, 50, 60, 70, 80, 90, 100],
                          "duty": [0, 10, 22, 35, 50, 65, 80, 100]},
            "gpu_curve": {"temps": [30, 40, 50, 60, 70, 80, 90, 100],
                          "duty": [0, 10, 22, 35, 50, 65, 80, 100]},
        }
        self.config.update({"fan.cpu_curve": defaults["cpu_curve"],
                            "fan.gpu_curve": defaults["gpu_curve"]})
        self._suspend_scale_callbacks = True
        for channel, sliders in self._curve_sliders.items():
            duties = self.config.get("fan.%s_curve.duty" % channel)
            for slider, value in zip(sliders, duties):
                slider.set(value)
        self._suspend_scale_callbacks = False
        self.curve_status.configure(
            text=("已恢复默认曲线" if self.tr.language == "zh" else "Default curve restored"),
            fg=W.TEXT_FAINT)

    # -- limits ------------------------------------------------------------

    def _build_limits(self) -> tk.Frame:
        frame = self._view_frame(self.content)

        header = tk.Frame(frame, bg=W.BG)
        header.pack(fill="x", pady=(6, 10))
        tk.Label(header, text=self.tr("limits.title"), bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(16, "bold", self.tr.language)).pack(side="left")

        columns = tk.Frame(frame, bg=W.BG)
        columns.pack(fill="both", expand=True)
        columns.columnconfigure(0, weight=1)
        columns.columnconfigure(1, weight=1)
        columns.rowconfigure(0, weight=1)

        left = W.Card(columns)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        tk.Label(left.inner, text=self.tr("limits.cpu"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")

        cpu = self.config.get("power.cpu")
        self.scale_spl = W.ScaleRow(left.inner, self.tr("limits.spl"), 15, 120,
                                    int(cpu["spl"]), "W", self.tr.language)
        self.scale_spl.pack(fill="x", pady=(8, 0))
        self.scale_sppt = W.ScaleRow(left.inner, self.tr("limits.sppt"), 15, 140,
                                     int(cpu["sppt"]), "W", self.tr.language)
        self.scale_sppt.pack(fill="x")
        self.scale_fppt = W.ScaleRow(left.inner, self.tr("limits.fppt"), 15, 160,
                                     int(cpu["fppt"]), "W", self.tr.language)
        self.scale_fppt.pack(fill="x")

        tk.Label(left.inner, text=self.tr("limits.gpu"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w", pady=(14, 0))
        gpu = self.config.get("power.gpu")
        self.scale_tgp = W.ScaleRow(left.inner, self.tr("limits.tgp_extra"), 0, 60,
                                    int(gpu["tgp_extra"]), "W", self.tr.language)
        self.scale_tgp.pack(fill="x", pady=(8, 0))
        self.scale_boost = W.ScaleRow(left.inner, self.tr("limits.dynamic_boost"), 5, 25,
                                      int(gpu["dynamic_boost"]), "W", self.tr.language)
        self.scale_boost.pack(fill="x")

        apply_row = tk.Frame(left.inner, bg=W.PANEL)
        apply_row.pack(fill="x", pady=(14, 0))
        W.FlatButton(apply_row, self.tr("limits.apply"), command=self._apply_limits,
                     bg=W.ACCENT, fg="#101418", hover_bg=W.ACCENT_DARK,
                     font=W.ui_font(10, "bold", self.tr.language)).pack(side="left")
        W.FlatButton(apply_row, self.tr("limits.reset"), command=self._reset_limits,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="left", padx=(8, 0))

        right = W.Card(columns)
        right.grid(row=0, column=1, sticky="nsew")
        tk.Label(right.inner, text=self.tr("dash.walls"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")

        wall = self.config.get("wall")
        self.scale_wall_cpu = W.ScaleRow(right.inner, self.tr("limits.wall_cpu"),
                                         WALL_TEMP_FLOOR, WALL_TEMP_CEILING,
                                         int(wall["cpu"]["target"]), "°C", self.tr.language,
                                         command=lambda _v: self._on_wall_change())
        self.scale_wall_cpu.pack(fill="x", pady=(8, 0))
        self.scale_wall_gpu = W.ScaleRow(right.inner, self.tr("limits.wall_gpu"),
                                         WALL_TEMP_FLOOR, WALL_TEMP_CEILING,
                                         int(wall["gpu"]["target"]), "°C", self.tr.language,
                                         command=lambda _v: self._on_wall_change())
        self.scale_wall_gpu.pack(fill="x", pady=(6, 0))

        self.wall_note = tk.Label(right.inner, text=self.tr("limits.wall_min"), bg=W.PANEL,
                                  fg=W.TEXT_FAINT, font=W.ui_font(8, language=self.tr.language),
                                  anchor="w", justify="left", wraplength=420)
        self.wall_note.pack(fill="x", pady=(8, 0))

        tk.Label(right.inner, text=self.tr("limits.profiles"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w", pady=(16, 0))
        profile_row = tk.Frame(right.inner, bg=W.PANEL)
        profile_row.pack(fill="x", pady=(8, 0))
        for index, name in enumerate(PROFILES):
            label = PROFILES[name].get("label_zh" if self.tr.language == "zh" else "label_en", name)
            button = W.FlatButton(profile_row, label,
                                  command=lambda n=name: self._apply_profile(n),
                                  padx=12, pady=6,
                                  font=W.ui_font(9, language=self.tr.language))
            button.grid(row=0, column=index, padx=(0, 6))

        tk.Label(right.inner, text=self.tr("limits.live"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w", pady=(18, 0))
        live = tk.Frame(right.inner, bg=W.PANEL)
        live.pack(fill="x", pady=(6, 0))
        self.live_labels: Dict[str, tk.Label] = {}
        for index, key in enumerate(("cpu_temp", "gpu_temp", "cpu_budget", "gpu_budget")):
            row = tk.Frame(live, bg=W.PANEL)
            row.grid(row=index // 2, column=index % 2, sticky="w", padx=(0, 26), pady=2)
            tk.Label(row, text=self.tr("limits." + key), bg=W.PANEL, fg=W.TEXT_DIM,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="left")
            value = tk.Label(row, text="--", bg=W.PANEL, fg=W.TEXT,
                             font=W.ui_font(9, "bold", self.tr.language))
            value.pack(side="left", padx=(8, 0))
            self.live_labels[key] = value
        return frame

    def _on_wall_change(self) -> None:
        if self._suspend_scale_callbacks:
            return
        self.engine.set_wall_target("cpu", self.scale_wall_cpu.get())
        self.engine.set_wall_target("gpu", self.scale_wall_gpu.get())

    def _apply_limits(self) -> None:
        spl = self.scale_spl.get()
        sppt = max(spl, self.scale_sppt.get())
        fppt = max(sppt, self.scale_fppt.get())
        self.engine.set_power(spl, sppt, fppt, self.scale_tgp.get())
        self.config.set("power.gpu.dynamic_boost", self.scale_boost.get())
        self.status_left.configure(
            text=("已应用功耗限制" if self.tr.language == "zh" else "Power limits applied"))

    def _reset_limits(self) -> None:
        self.config.reset()
        defaults = self.config.get("power.cpu")
        self._suspend_scale_callbacks = True
        self.scale_spl.set(int(defaults["spl"]))
        self.scale_sppt.set(int(defaults["sppt"]))
        self.scale_fppt.set(int(defaults["fppt"]))
        self.scale_tgp.set(int(self.config.get("power.gpu.tgp_extra")))
        self.scale_boost.set(int(self.config.get("power.gpu.dynamic_boost")))
        self.scale_wall_cpu.set(int(self.config.get("wall.cpu.target")))
        self.scale_wall_gpu.set(int(self.config.get("wall.gpu.target")))
        self._suspend_scale_callbacks = False
        self.engine.request_reapply()

    def _apply_profile(self, name: str) -> None:
        if self.engine.apply_profile(name):
            cpu = self.config.get("power.cpu")
            self._suspend_scale_callbacks = True
            self.scale_spl.set(int(cpu["spl"]))
            self.scale_sppt.set(int(cpu["sppt"]))
            self.scale_fppt.set(int(cpu["fppt"]))
            self.scale_tgp.set(int(self.config.get("power.gpu.tgp_extra")))
            self.scale_wall_cpu.set(int(self.config.get("wall.cpu.target")))
            self.scale_wall_gpu.set(int(self.config.get("wall.gpu.target")))
            self._suspend_scale_callbacks = False
            self._update_policy_buttons(str(self.config.get("fan.policy")))

    # -- log ---------------------------------------------------------------

    def _build_log(self) -> tk.Frame:
        frame = self._view_frame(self.content)
        header = tk.Frame(frame, bg=W.BG)
        header.pack(fill="x", pady=(6, 10))
        tk.Label(header, text=self.tr("log.title"), bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(16, "bold", self.tr.language)).pack(side="left")

        W.FlatButton(header, self.tr("log.clear"), command=self._clear_log,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="right")
        W.FlatButton(header, self.tr("log.folder"), command=self._open_log_folder,
                     font=W.ui_font(9, language=self.tr.language)).pack(side="right", padx=(0, 8))

        card = W.Card(frame, padding=8)
        card.pack(fill="both", expand=True)
        self.log_text = tk.Text(card.inner, bg="#0b0f14", fg=W.TEXT_DIM, bd=0,
                                insertbackground=W.TEXT, wrap="word",
                                font=(W.ui_family(), 9), relief="flat")
        scroll = tk.Scrollbar(card.inner, command=self.log_text.yview,
                              bg=W.PANEL_ALT, troughcolor=W.PANEL, bd=0)
        self.log_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        self.log_text.tag_configure("warn", foreground=W.WARN)
        self.log_text.tag_configure("error", foreground=W.DANGER)
        self.log_text.tag_configure("info", foreground=W.TEXT_DIM)
        self.log_text.tag_configure("stamp", foreground=W.TEXT_FAINT)
        self.log_text.configure(state="disabled")
        return frame

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    @staticmethod
    def _open_log_folder() -> None:
        from .logging_setup import log_dir
        try:
            os.startfile(log_dir())
        except OSError:
            pass

    def _append_logs(self, events) -> None:
        if not hasattr(self, "log_text") or not events:
            return
        self.log_text.configure(state="normal")
        for event in events:
            stamp = "  %s  " % _format_time(event.timestamp)
            self.log_text.insert("end", stamp, "stamp")
            self.log_text.insert("end", event.message + "\n", event.level)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # -- about -------------------------------------------------------------

    def _build_about(self) -> tk.Frame:
        frame = self._view_frame(self.content)
        header = tk.Frame(frame, bg=W.BG)
        header.pack(fill="x", pady=(6, 10))
        tk.Label(header, text=self.tr("about.title"), bg=W.BG, fg=W.TEXT,
                 font=W.ui_font(16, "bold", self.tr.language)).pack(side="left")

        card = W.Card(frame)
        card.pack(fill="x", pady=(0, 10))
        rows = (
            (self.tr("about.version"), VERSION),
            (self.tr("about.build"), BUILD),
            (self.tr("about.license"), LICENSE_NAME),
            (self.tr("about.author"), AUTHOR),
            (self.tr("about.contact"), CONTACT),
            (self.tr("about.model"), self.model or "ASUS laptop"),
        )
        for index, (label, value) in enumerate(rows):
            tk.Label(card.inner, text=label, bg=W.PANEL, fg=W.TEXT_DIM,
                     font=W.ui_font(9, language=self.tr.language),
                     anchor="w").grid(row=index, column=0, sticky="w", pady=2)
            tk.Label(card.inner, text=str(value), bg=W.PANEL, fg=W.TEXT,
                     font=W.ui_font(9, "bold", self.tr.language),
                     anchor="w").grid(row=index, column=1, sticky="w", padx=(18, 0), pady=2)

        caps_card = W.Card(frame)
        caps_card.pack(fill="both", expand=True, pady=(0, 10))
        tk.Label(caps_card.inner, text=self.tr("about.platform"), bg=W.PANEL, fg=W.TEXT,
                 font=W.ui_font(10, "bold", self.tr.language)).pack(anchor="w")

        self.caps_frame = tk.Frame(caps_card.inner, bg=W.PANEL)
        self.caps_frame.pack(fill="both", expand=True, pady=(8, 0))
        self._populate_capabilities()

        footer = W.Card(frame)
        footer.pack(fill="x")
        tk.Label(footer.inner, text=self.tr("about.disclaimer"), bg=W.PANEL, fg=W.TEXT_FAINT,
                 font=W.ui_font(8, language=self.tr.language), anchor="w",
                 justify="left", wraplength=1150).pack(fill="x")
        tk.Label(footer.inner, text=self.tr("about.made"), bg=W.PANEL, fg=W.TEXT_FAINT,
                 font=W.ui_font(8, language=self.tr.language), anchor="w").pack(fill="x",
                                                                                pady=(6, 0))
        return frame

    def _populate_capabilities(self) -> None:
        if not hasattr(self, "caps_frame"):
            return
        for child in self.caps_frame.winfo_children():
            child.destroy()
        capabilities = {}
        snapshot = self._last_snapshot
        if snapshot is not None:
            capabilities = snapshot.capabilities
        if not capabilities:
            tk.Label(self.caps_frame, text="--", bg=W.PANEL, fg=W.TEXT_FAINT,
                     font=W.ui_font(9, language=self.tr.language)).grid(row=0, column=0, sticky="w")
            return
        for index, (key, value) in enumerate(sorted(capabilities.items())):
            en, zh = CAPABILITY_LABELS.get(key, (key, key))
            label = zh if self.tr.language == "zh" else en
            tk.Label(self.caps_frame, text=label, bg=W.PANEL, fg=W.TEXT_DIM,
                     font=W.ui_font(9, language=self.tr.language),
                     anchor="w").grid(row=index, column=0, sticky="w", pady=1)
            tk.Label(self.caps_frame,
                     text=self.tr("cap.yes") if value else self.tr("cap.no"),
                     bg=W.PANEL, fg=W.OK if value else W.TEXT_FAINT,
                     font=W.ui_font(9, "bold" if value else "normal", self.tr.language),
                     anchor="w").grid(row=index, column=1, sticky="w", padx=(24, 0), pady=1)

    # -- navigation / language --------------------------------------------

    def _select_view(self, key: str) -> None:
        self.current_view = key
        for name, button in self.nav_buttons.items():
            button.set_active(name == key)
        frame = self.views.get(key)
        if frame is not None:
            frame.tkraise()

    def _toggle_language(self) -> None:
        language = self.tr.toggle()
        self.config.set("ui.language", language)
        # The whole interface is rebuilt in the new language by the caller.
        self.restart = True
        self.root.destroy()

    # -- refresh -----------------------------------------------------------

    def _refresh(self) -> None:
        try:
            snapshot = self.engine.snapshot()
            self._last_snapshot = snapshot
            self._update_dashboard(snapshot)
            self._update_status(snapshot)
            events, index = self.engine.events_since(self._event_index)
            if events:
                self._event_index = index
                self._append_logs(events)
                latest = events[-1]
                self.status_right.configure(text=latest.message,
                                            fg=W.DANGER if latest.level == "error" else W.TEXT_FAINT)
        except tk.TclError as exc:
            log.debug("ui refresh: %s", exc)
        except Exception:  # keep the UI alive whatever happens
            log.exception("refresh failed")
        finally:
            try:
                if self.root.winfo_exists():
                    self.root.after(500, self._refresh)
            except tk.TclError:
                pass

    def _update_dashboard(self, snapshot: Snapshot) -> None:
        sample = snapshot.sample
        cpu_temp = sample.cpu_temp
        gpu_temp = sample.gpu_temp

        self.card_cpu_temp.set(
            "--" if cpu_temp is None else "%.0f" % cpu_temp,
            W.DANGER if (cpu_temp and cpu_temp >= snapshot.cpu_wall_target) else W.TEXT,
            "%s %d °C" % (self.tr("metric.wall"), snapshot.cpu_wall_target),
            W.ACCENT if snapshot.cpu_wall_active else W.TEXT_FAINT)
        self.card_gpu_temp.set(
            "--" if gpu_temp is None else "%.0f" % gpu_temp,
            W.DANGER if (gpu_temp and gpu_temp >= snapshot.gpu_wall_target) else W.TEXT,
            "%s %d °C" % (self.tr("metric.wall"), snapshot.gpu_wall_target),
            W.ACCENT if snapshot.gpu_wall_active else W.TEXT_FAINT)
        self.card_cpu_power.set(
            "--" if sample.cpu_power is None else "%.0f" % sample.cpu_power,
            W.TEXT, "%.0f W %s" % (snapshot.cpu_limit,
                                   self.tr("metric.throttling") if snapshot.cpu_wall_active
                                   else self.tr("metric.under_wall")),
            W.ACCENT if snapshot.cpu_wall_active else W.TEXT_FAINT)
        self.card_gpu_power.set(
            "--" if sample.gpu_power is None else "%.0f" % sample.gpu_power,
            W.TEXT, "%.0f W %s" % (snapshot.gpu_limit,
                                   self.tr("metric.throttling") if snapshot.gpu_wall_active
                                   else self.tr("metric.under_wall")),
            W.ACCENT if snapshot.gpu_wall_active else W.TEXT_FAINT)

        history = self.engine.history_copy()
        self.spark_cpu_temp.set_series(history["cpu_temp"])
        self.spark_gpu_temp.set_series(history["gpu_temp"])
        self.spark_cpu_power.set_series(history["cpu_power"])
        self.spark_gpu_power.set_series(history["gpu_power"])
        self.spark_cpu_temp.set_wall(snapshot.cpu_wall_target)
        self.spark_gpu_temp.set_wall(snapshot.gpu_wall_target)

        if sample.cpu_fan_rpm:
            self.fan_cpu_value.configure(text="%d %s" % (sample.cpu_fan_rpm, self.tr("metric.rpm")))
            self.bar_cpu_fan.set_ratio(min(1.0, sample.cpu_fan_rpm / 6000.0))
        else:
            self.fan_cpu_value.configure(text=self.tr("metric.none"))
            self.bar_cpu_fan.set_ratio(0.0)
        if sample.gpu_fan_rpm:
            self.fan_gpu_value.configure(text="%d %s" % (sample.gpu_fan_rpm, self.tr("metric.rpm")))
            self.bar_gpu_fan.set_ratio(min(1.0, sample.gpu_fan_rpm / 6000.0))
        else:
            self.fan_gpu_value.configure(text=self.tr("metric.none"))
            self.bar_gpu_fan.set_ratio(0.0)

        zh = self.tr.language == "zh"
        cpu_state = ("限流中" if zh else "throttling") if snapshot.cpu_wall_active else (
            "正常" if zh else "within wall")
        gpu_state = ("限流中" if zh else "throttling") if snapshot.gpu_wall_active else (
            "正常" if zh else "within wall")
        self.wall_cpu_status.configure(
            text="CPU  %d °C  ·  %s  ·  %.0f W" % (snapshot.cpu_wall_target, cpu_state,
                                                   snapshot.cpu_limit),
            fg=W.ACCENT if snapshot.cpu_wall_active else W.TEXT_DIM)
        self.wall_gpu_status.configure(
            text="GPU  %d °C  ·  %s  ·  %.0f W" % (snapshot.gpu_wall_target, gpu_state,
                                                   snapshot.gpu_limit),
            fg=W.ACCENT if snapshot.gpu_wall_active else W.TEXT_DIM)
        self.wall_power_status.configure(
            text=("风扇补偿：%s" if zh else "Fan assist: %s") %
                 (("开" if zh else "on") if snapshot.fan_assist else ("关" if zh else "off")))

    def _update_status(self, snapshot: Snapshot) -> None:
        profile = snapshot.profile or "-"
        policy = snapshot.fan_policy
        mode = {0: "Balanced", 1: "Turbo", 2: "Silent", 3: "Full speed", 4: "Manual"}
        state = self.tr("state.connected") if snapshot.connected else self.tr("state.disconnected")
        if self.simulation:
            state = self.tr("state.simulation")
        text = "%s  ·  %s: %s  ·  %s: %s" % (
            state, self.tr("metric.mode"), mode.get(snapshot.mode, "--"),
            self.tr("fan.policy"), self.tr("fan.policy." + policy))
        self.status_left.configure(text=text)
        self.profile_label.configure(text="%s: %s" % (self.tr("metric.profile"), profile))
        self.dash_subtitle.configure(
            text="%s  ·  %s  ·  %s" % (self.model or "ASUS", self.tr("nav.dashboard"),
                                       self.tr("state.running") if snapshot.running
                                       else self.tr("state.stopped")))
        caps = snapshot.capabilities
        if caps and caps != getattr(self, "_caps_signature", None):
            # re-render whenever the capability set becomes known or changes
            self._caps_signature = dict(caps)
            self._populate_capabilities()
        self._update_policy_buttons(policy)
        labels = getattr(self, "live_labels", None)
        if labels:
            sample = snapshot.sample
            labels["cpu_temp"].configure(
                text="--" if sample.cpu_temp is None else "%.0f °C" % sample.cpu_temp)
            labels["gpu_temp"].configure(
                text="--" if sample.gpu_temp is None else "%.0f °C" % sample.gpu_temp)
            labels["cpu_budget"].configure(text="%.0f W" % snapshot.cpu_limit)
            labels["gpu_budget"].configure(text="%.0f W" % snapshot.gpu_limit)

    # -- lifecycle ---------------------------------------------------------

    def _on_close(self) -> None:
        if self.config.get("startup.confirm_exit", False):
            if not messagebox.askokcancel(self.tr("app.title"), self.tr("exit.confirm")):
                return
        try:
            self.engine.stop(restore=True)
        finally:
            self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def _format_time(timestamp: float) -> str:
    import datetime
    return datetime.datetime.fromtimestamp(timestamp).strftime("%H:%M:%S")
