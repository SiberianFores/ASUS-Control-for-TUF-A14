"""Generate the ASUSControl application icon (no external assets needed).

Run with:  python scripts/generate_icon.py
"""

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFilter

BG = (13, 17, 23, 255)
PANEL = (22, 27, 34, 255)
BORDER = (39, 48, 57, 255)
GOLD = (245, 196, 81, 255)
GOLD_DIM = (199, 154, 44, 255)
COOL = (88, 166, 255, 255)

SIZE = 1024
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")


def blade(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float,
          width: float, angle: float, colour) -> None:
    """Draw one swept fan blade as a filled polygon."""
    points = []
    steps = 24
    for index in range(steps + 1):
        t = index / steps
        r = radius * (0.42 + 0.58 * t)
        a = math.radians(angle + 34.0 * t)
        points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    for index in range(steps, -1, -1):
        t = index / steps
        r = radius * (0.42 + 0.58 * t) - width * (1.0 - 0.45 * t)
        a = math.radians(angle + 34.0 * t)
        points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    draw.polygon(points, fill=colour)


def build(size: int = SIZE) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    scale = size / 1024.0

    # rounded background plate
    margin = int(28 * scale)
    radius = int(210 * scale)
    draw.rounded_rectangle((margin, margin, size - margin, size - margin),
                           radius=radius, fill=PANEL, outline=BORDER,
                           width=max(2, int(10 * scale)))

    # subtle accent ring
    ring = int(340 * scale)
    draw.ellipse((size // 2 - ring, size // 2 - ring,
                  size // 2 + ring, size // 2 + ring),
                 outline=BORDER, width=max(2, int(6 * scale)))

    cx = cy = size / 2.0
    r_outer = 300 * scale
    for angle in (0.0, 120.0, 240.0):
        blade(draw, cx, cy, r_outer, 120 * scale, angle - 90, GOLD if angle == 0 else GOLD_DIM)

    hub = 92 * scale
    draw.ellipse((cx - hub, cy - hub, cx + hub, cy + hub), fill=BG, outline=GOLD,
                 width=max(3, int(12 * scale)))
    dot = 34 * scale
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=COOL)

    # three heat ticks under the fan
    for index in range(3):
        y = size - int((150 - index * 34) * scale)
        half = int((110 - index * 22) * scale)
        draw.line((cx - half, y, cx + half, y), fill=GOLD if index == 0 else GOLD_DIM,
                  width=max(2, int(12 * scale)))
    return image


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    master = build(SIZE)
    master.save(os.path.join(ASSETS, "icon.png"))
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.resize((256, 256), Image.LANCZOS).save(
        os.path.join(ASSETS, "icon.ico"), format="ICO", sizes=sizes)
    print("written", ASSETS)


if __name__ == "__main__":
    main()
