"""The color chooser's arithmetic: hue, saturation and brightness against
red, green and blue, the rectangle's and the strips' steps, and hex codes."""

from __future__ import annotations

import colorsys

from ....pixels.geom import clamp
from .layout import HS_H, HS_W


HEX_DIGITS = "0123456789ABCDEF"


def typed_color(text: str, alpha: int, finished: bool = False):
    """The color a typed hex code means, or None if it means none yet:
    RRGGBB (keeping `alpha`, or solid where that is 0), RRGGBBAA, and,
    once typing is `finished`, the short RGB (F0A is FF00AA). A leading `#`
    and spaces are overlooked, and so is the case of the letters."""
    t = text.strip().lstrip("#").replace(" ", "").upper()
    if not t or any(ch not in HEX_DIGITS for ch in t):
        return None
    if len(t) == 3 and finished:
        t = "".join(ch * 2 for ch in t)
    if len(t) == 6:
        return (int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16), alpha or 255)
    if len(t) == 8:
        return tuple(int(t[k:k + 2], 16) for k in (0, 2, 4, 6))
    return None


def hex_text(color) -> str:
    """The heading's readout of a color: `# 50AAE6 C8` (a space after the
    `#`, which would crowd the first digit)."""
    return "# %02X%02X%02X %02X" % tuple(color)


# Hue runs 0 to 360 across the rectangle (both ends pure red); saturation, brightness and alpha
# 0 to 255 up it and the strips. Their ends are the rectangle's edges, so a
# drag reaches both; the steps between are the arrows'.
def hue_at(i: int) -> int:
    """The hue of column `i` of the rectangle (clamped to it)."""
    i = clamp(i, 0, HS_W - 1)
    return (i * 360 + (HS_W - 1) // 2) // (HS_W - 1)


def hue_column(h: int) -> int:
    return (h * (HS_W - 1) + 180) // 360


def level_at(j: int) -> int:
    """The saturation, brightness or alpha of row `j` (clamped): 255 at the top."""
    j = clamp(j, 0, HS_H - 1)
    return 255 - (j * 255 + (HS_H - 1) // 2) // (HS_H - 1)


def level_row(v: int) -> int:
    return ((255 - v) * (HS_H - 1) + 127) // 255


def hsv_rgb(h: int, s: int, v: int) -> tuple:
    """Red, green and blue of a hue (0-360, 360 being red again), saturation and brightness (0-255)."""
    return tuple(round(q * 255) for q in colorsys.hsv_to_rgb(h / 360, s / 255, v / 255))


def rgb_hsv(rgb, before=(0, 0, 0)) -> tuple:
    """(hue, saturation, brightness) of a color. A gray has no hue and black
    no saturation either: those are kept from `before`, so that the ring
    stays where it was, and brightening black brings back the color there was."""
    h, s, v = colorsys.rgb_to_hsv(*(q / 255 for q in rgb[:3]))
    h, s, v = round(h * 360) % 360, round(s * 255), round(v * 255)
    if v == 0:
        return (before[0], before[1], 0)
    if s == 0:
        return (before[0], 0, v)
    if h == 0 and before[0] == 360:     # red at the right-hand edge stays there
        return (360, s, v)
    return (h, s, v)
