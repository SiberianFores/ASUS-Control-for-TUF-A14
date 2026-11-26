"""Tkinter widgets and the dark theme used by the ASUSControl user interface."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import List, Optional, Sequence

# --------------------------------------------------------------------------
# Palette - a calm dark theme with the ASUS gold accent.
# --------------------------------------------------------------------------

BG = "#0d1117"
PANEL = "#161b22"
PANEL_ALT = "#1b232d"
BORDER = "#273039"
TEXT = "#e6edf3"
TEXT_DIM = "#9aa7b4"
TEXT_FAINT = "#6b7785"
ACCENT = "#f5c451"
ACCENT_DARK = "#c79a2c"
OK = "#3fb950"
WARN = "#e3a008"
DANGER = "#f85149"
COOL = "#58a6ff"
CPU_COLOR = "#f0883e"
GPU_COLOR = "#58a6ff"

FONT_FAMILY_CACHE: Optional[str] = None


def ui_family(language: str = "en") -> str:
    """Pick a font family that renders both Latin and Chinese well."""
    global FONT_FAMILY_CACHE
    if FONT_FAMILY_CACHE:
        return FONT_FAMILY_CACHE
    try:
        available = set(tkfont.families())
    except tk.TclError:
        available = set()
    candidates = ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial")
    for name in candidates:
        if name in available:
            FONT_FAMILY_CACHE = name
            return name
    FONT_FAMILY_CACHE = "TkDefaultFont"
    return FONT_FAMILY_CACHE


def ui_font(size: int = 10, weight: str = "normal", language: str = "en"):
    return (ui_family(language), size, weight)


class Card(tk.Frame):
    """A flat panel with a one pixel border."""

    def __init__(self, master: tk.Misc, padding: int = 14, **kwargs) -> None:
        super().__init__(master, bg=PANEL, highlightthickness=1,
                         highlightbackground=BORDER, bd=0, **kwargs)
        self._padding = padding
        self.inner = tk.Frame(self, bg=PANEL)
        self.inner.pack(fill="both", expand=True, padx=padding, pady=padding)


class FlatButton(tk.Label):
    """A label styled as a button (full control over colours on all platforms)."""

    def __init__(self, master: tk.Misc, text: str, command=None,
                 bg: str = PANEL_ALT, fg: str = TEXT,
                 hover_bg: str = "#243040", padx: int = 14, pady: int = 7,
                 font=None, **kwargs) -> None:
        super().__init__(master, text=text, bg=bg, fg=fg, padx=padx, pady=pady,
                         cursor="hand2", font=font, **kwargs)
        self._bg = bg
        self._hover = hover_bg
        self._command = command
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))
        self.bind("<Button-1>", self._click)

    def _click(self, _event=None) -> None:
        if self._command:
            self._command()

    def set_active(self, active: bool, active_bg: str = ACCENT, active_fg: str = "#101418") -> None:
        if active:
            self._bg = active_bg
            self.configure(bg=active_bg, fg=active_fg)
            self._hover = active_bg
        else:
            self._bg = PANEL_ALT
            self.configure(bg=PANEL_ALT, fg=TEXT)
            self._hover = "#243040"

    def set_text(self, text: str) -> None:
        self.configure(text=text)


class NavButton(FlatButton):
    """Sidebar entry: left aligned, full width."""

    def __init__(self, master: tk.Misc, text: str, command=None, font=None) -> None:
        super().__init__(master, text, command=command, bg=BG, fg=TEXT_DIM,
                         hover_bg=PANEL_ALT, padx=18, pady=11, anchor="w",
                         font=font)
        self._inactive_bg = BG

    def set_active(self, active: bool, active_bg: str = PANEL_ALT,
                   active_fg: str = ACCENT) -> None:
        if active:
            self._bg = active_bg
            self.configure(bg=active_bg, fg=active_fg)
            self._hover = active_bg
        else:
            self._bg = self._inactive_bg
            self.configure(bg=self._inactive_bg, fg=TEXT_DIM)
            self._hover = PANEL_ALT


class MetricCard(Card):
    """Large number, small caption, optional sub line and colour accent."""

    def __init__(self, master: tk.Misc, title: str, unit: str = "", language: str = "en") -> None:
        super().__init__(master, padding=14)
        self.unit = unit
        self.language = language

        self.title = tk.Label(self.inner, text=title, bg=PANEL, fg=TEXT_DIM,
                              font=ui_font(9, language=language), anchor="w")
        self.title.pack(fill="x")

        row = tk.Frame(self.inner, bg=PANEL)
        row.pack(fill="x", pady=(6, 0))
        self.value = tk.Label(row, text="--", bg=PANEL, fg=TEXT,
                              font=ui_font(26, "bold", language), anchor="w")
        self.value.pack(side="left")
        self.unit_label = tk.Label(row, text=unit, bg=PANEL, fg=TEXT_FAINT,
                                   font=ui_font(10, language=language), anchor="sw")
        self.unit_label.pack(side="left", padx=(4, 0), pady=(0, 4))

        self.sub = tk.Label(self.inner, text="", bg=PANEL, fg=TEXT_FAINT,
                            font=ui_font(9, language=language), anchor="w")
        self.sub.pack(fill="x", pady=(2, 0))

    def set(self, value: str, colour: str = TEXT, sub: str = "", sub_colour: str = TEXT_FAINT) -> None:
        self.value.configure(text=value, fg=colour)
        self.sub.configure(text=sub, fg=sub_colour)


class Sparkline(tk.Canvas):
    """Minimal scrolling line chart with grid, fill and an optional wall line."""

    def __init__(self, master: tk.Misc, height: int = 120, series_label: str = "",
                 capacity: int = 120, **kwargs) -> None:
        super().__init__(master, bg=PANEL, highlightthickness=0, height=height, **kwargs)
        self.capacity = capacity
        self._values: List[float] = []
        self._colour = COOL
        self._wall: Optional[float] = None
        self._label = series_label
        self._max_auto = True
        self._fixed_max: Optional[float] = None
        self._min: Optional[float] = None
        self.bind("<Configure>", lambda _e: self._redraw())

    def set_colour(self, colour: str) -> None:
        self._colour = colour

    def set_label(self, text: str) -> None:
        self._label = text

    def set_wall(self, value: Optional[float]) -> None:
        self._wall = value
        self._redraw()

    def set_range(self, maximum: Optional[float] = None, minimum: Optional[float] = None) -> None:
        self._max_auto = maximum is None
        self._fixed_max = maximum
        self._min = minimum

    def push(self, value: Optional[float]) -> None:
        if value is None:
            return
        self._values.append(float(value))
        if len(self._values) > self.capacity:
            del self._values[: len(self._values) - self.capacity]
        self._redraw()

    def set_series(self, values: Sequence[float]) -> None:
        self._values = [float(v) for v in values][-self.capacity:]
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 10)
        height = max(self.winfo_height(), 10)
        pad_left, pad_right, pad_top, pad_bottom = 4, 4, 10, 14
        plot_w = max(1, width - pad_left - pad_right)
        plot_h = max(1, height - pad_top - pad_bottom)

        for fraction in (0.0, 0.5, 1.0):
            y = pad_top + plot_h * fraction
            self.create_line(pad_left, y, width - pad_right, y, fill="#212a33")

        if not self._values:
            return

        if self._max_auto:
            high = max(self._values) if self._values else 1.0
            high = max(high, 1.0)
            high = high * 1.12
        else:
            high = float(self._fixed_max or 1.0)
        if self._wall is not None and self._wall > high:
            high = self._wall * 1.05
        low = 0.0 if self._min is None else float(self._min)
        span = max(0.001, high - low)

        def to_y(value: float) -> float:
            ratio = (value - low) / span
            ratio = max(0.0, min(1.0, ratio))
            return pad_top + plot_h * (1.0 - ratio)

        step = plot_w / max(1, self.capacity - 1)
        offset = plot_w - step * (len(self._values) - 1)
        points = []
        for index, value in enumerate(self._values):
            points.append(offset + index * step)
            points.append(to_y(value))

        if len(points) >= 4:
            polygon = list(points) + [points[-2], pad_top + plot_h,
                                      points[0], pad_top + plot_h]
            # a soft fill below the curve
            self.create_polygon(polygon, fill=self._tint(self._colour), outline="")
            self.create_line(*points, fill=self._colour, width=2, smooth=True)

        if self._wall is not None:
            y = to_y(self._wall)
            self.create_line(pad_left, y, width - pad_right, y,
                             fill=ACCENT, dash=(4, 4), width=1)

        if self._label:
            self.create_text(pad_left + 2, height - 4, text=self._label, anchor="sw",
                             fill=TEXT_FAINT, font=(ui_family(), 8))
        if self._values:
            self.create_text(width - pad_right, height - 4,
                             text="%.0f" % self._values[-1], anchor="se",
                             fill=self._colour, font=(ui_family(), 9, "bold"))

    @staticmethod
    def _tint(colour: str) -> str:
        """Darken a #rrggbb colour towards the panel background."""
        try:
            r = int(colour[1:3], 16)
            g = int(colour[3:5], 16)
            b = int(colour[5:7], 16)
        except (ValueError, IndexError):
            return "#1b232d"
        r = int(r * 0.28 + 0x16 * 0.72)
        g = int(g * 0.28 + 0x1b * 0.72)
        b = int(b * 0.28 + 0x22 * 0.72)
        return "#%02x%02x%02x" % (r, g, b)


class LevelBar(tk.Canvas):
    """Horizontal bar used for fan duty and power budgets."""

    def __init__(self, master: tk.Misc, height: int = 8, colour: str = ACCENT) -> None:
        super().__init__(master, bg=PANEL, highlightthickness=0, height=height)
        self._ratio = 0.0
        self._colour = colour
        self.bind("<Configure>", lambda _e: self._redraw())

    def set_ratio(self, ratio: float, colour: Optional[str] = None) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        if colour:
            self._colour = colour
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 4)
        height = max(self.winfo_height(), 4)
        radius = height / 2
        self.create_rectangle(0, 0, width, height, fill="#212a33", outline="")
        filled = width * self._ratio
        if filled > 2:
            self.create_rectangle(0, 0, filled, height, fill=self._colour, outline="")
        return


class Slider(tk.Canvas):
    """A dark themed slider drawn on a canvas (track, fill and knob).

    ``tk.Scale`` cannot be themed convincingly on Windows, so ASUSControl draws
    its own: a rounded track, an accent coloured fill and a draggable knob.  The
    widget keeps the familiar ``get()``/``set()``/``command`` contract.
    """

    def __init__(self, master: tk.Misc, minimum: int, maximum: int, value: int,
                 orient: str = "horizontal", command=None, colour: str = ACCENT,
                 step: int = 1, height: int = 26, **kwargs) -> None:
        super().__init__(master, bg=PANEL, highlightthickness=0,
                         height=height if orient == "horizontal" else height, **kwargs)
        self.minimum = int(minimum)
        self.maximum = int(maximum)
        self.orient = orient
        self.step = max(1, int(step))
        self.colour = colour
        self._command = command
        self._value = self._clamp(value)
        self._dragging = False

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Left>", lambda _e: self._nudge(-self.step))
        self.bind("<Right>", lambda _e: self._nudge(self.step))
        self.bind("<Up>", lambda _e: self._nudge(self.step))
        self.bind("<Down>", lambda _e: self._nudge(-self.step))
        self.configure(takefocus=True)

    # -- value -------------------------------------------------------------

    def _clamp(self, value: float) -> int:
        return int(max(self.minimum, min(self.maximum, value)))

    def get(self) -> int:
        return self._value

    def set(self, value: float, notify: bool = False) -> None:
        new = self._clamp(value)
        if new == self._value:
            return
        self._value = new
        self._redraw()
        if notify and self._command:
            self._command(new)

    def _nudge(self, delta: int) -> None:
        self.set(self._value + delta, notify=True)

    def _on_wheel(self, event) -> None:
        self._nudge(self.step if event.delta > 0 else -self.step)

    # -- drawing -----------------------------------------------------------

    def _metrics(self):
        width = max(self.winfo_width(), 8)
        height = max(self.winfo_height(), 8)
        pad = 10
        if self.orient == "horizontal":
            return pad, width - pad, height / 2.0, max(1, width - 2 * pad), height
        return pad, height - pad, width / 2.0, max(1, height - 2 * pad), width

    def _ratio(self) -> float:
        span = max(1, self.maximum - self.minimum)
        return (self._value - self.minimum) / span

    def _redraw(self) -> None:
        self.delete("all")
        start, end, mid, length, _ = self._metrics()
        ratio = max(0.0, min(1.0, self._ratio()))
        knob_r = 7
        if self.orient == "horizontal":
            self._round_line(start, mid, end, mid, 3, "#212a33")
            pos = start + length * ratio
            if pos > start:
                self._round_line(start, mid, pos, mid, 3, self.colour)
            self.create_oval(pos - knob_r, mid - knob_r, pos + knob_r, mid + knob_r,
                             fill=self.colour, outline=PANEL, width=2)
        else:
            self._round_line(mid, start, mid, end, 5, "#212a33")
            pos = end - length * ratio
            if pos < end:
                self._round_line(mid, pos, mid, end, 5, self.colour)
            self.create_oval(mid - knob_r, pos - knob_r, mid + knob_r, pos + knob_r,
                             fill=self.colour, outline=PANEL, width=2)

    def _round_line(self, x1, y1, x2, y2, width, fill) -> None:
        self.create_line(x1, y1, x2, y2, fill=fill, width=width,
                         capstyle="round")

    # -- interaction -------------------------------------------------------

    def _value_from_event(self, event) -> int:
        start, end, mid, length, _ = self._metrics()
        if self.orient == "horizontal":
            ratio = (event.x - start) / length
        else:
            ratio = (end - event.y) / length
        ratio = max(0.0, min(1.0, ratio))
        span = self.maximum - self.minimum
        raw = self.minimum + ratio * span
        snapped = round(raw / self.step) * self.step
        return self._clamp(snapped)

    def _on_press(self, event) -> None:
        self.focus_set()
        self._dragging = True
        self.set(self._value_from_event(event), notify=True)

    def _on_drag(self, event) -> None:
        if self._dragging:
            self.set(self._value_from_event(event), notify=True)

    def _on_release(self, _event) -> None:
        self._dragging = False


class ScaleRow(tk.Frame):
    """A labelled slider with a numeric readout and a unit."""

    def __init__(self, master: tk.Misc, label: str, minimum: int, maximum: int,
                 value: int, unit: str = "", language: str = "en",
                 command=None, step: int = 1) -> None:
        super().__init__(master, bg=PANEL)
        self.language = language
        self.unit = unit
        self._command = command
        self.minimum = minimum
        self.maximum = maximum

        header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x")
        tk.Label(header, text=label, bg=PANEL, fg=TEXT_DIM,
                 font=ui_font(9, language=language), anchor="w").pack(side="left")
        self.readout = tk.Label(header, text="", bg=PANEL, fg=TEXT,
                                font=ui_font(10, "bold", language), anchor="e")
        self.readout.pack(side="right")

        self.slider = Slider(self, minimum, maximum, value, "horizontal",
                             command=self._on_change, step=step, width=120)
        self.slider.pack(fill="x", pady=(2, 0))
        self._update_readout()

    def _on_change(self, value: int) -> None:
        self._update_readout()
        if self._command:
            self._command(value)

    def _update_readout(self) -> None:
        self.readout.configure(text="%d %s" % (self.slider.get(), self.unit))

    def get(self) -> int:
        return self.slider.get()

    def set(self, value: int) -> None:
        self.slider.set(value)
        self._update_readout()


class VerticalDutySlider(tk.Frame):
    """One column of the custom fan curve editor."""

    def __init__(self, master: tk.Misc, temp: int, duty: int, language: str = "en",
                 command=None) -> None:
        super().__init__(master, bg=PANEL)
        self.temp = temp
        self._command = command

        self.value_label = tk.Label(self, text="%d%%" % duty, bg=PANEL, fg=ACCENT,
                                    font=ui_font(9, "bold", language))
        self.value_label.pack()

        self.slider = Slider(self, 0, 100, duty, "vertical",
                             command=self._on_change, height=120, width=30)
        self.slider.pack(fill="both", expand=True, pady=2)

        tk.Label(self, text="%d C" % temp, bg=PANEL, fg=TEXT_FAINT,
                 font=ui_font(8, language=language)).pack()

    def _on_change(self, value: int) -> None:
        self.value_label.configure(text="%d%%" % value)
        if self._command:
            self._command()

    def get(self) -> int:
        return self.slider.get()

    def set(self, value: int) -> None:
        self.slider.set(value)
        self.value_label.configure(text="%d%%" % int(value))


class SectionTitle(tk.Label):
    def __init__(self, master: tk.Misc, text: str, language: str = "en") -> None:
        super().__init__(master, text=text, bg=BG, fg=TEXT,
                         font=ui_font(13, "bold", language), anchor="w")
