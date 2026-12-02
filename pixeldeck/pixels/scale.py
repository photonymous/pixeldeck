"""The whole-number display scale and where the canvas sits on the screen."""

from __future__ import annotations

from typing import Tuple

from .geom import clamp
from .surface import H, W


def factor(width: int, height: int) -> int:
    """The largest whole number that fits: max(1, min(w // 320, h // 180))."""
    return max(1, min(width // W, height // H))


def placement(width: int, height: int) -> Tuple[int, int, int]:
    """(scale, left bar, top bar): the scaled canvas is centered, the rest black."""
    k = factor(width, height)
    return k, (width - W * k) // 2, (height - H * k) // 2


def to_canvas(x: int, y: int, width: int, height: int) -> Tuple[int, int]:
    """A window position in canvas pixels; positions in the bars fall outside."""
    k, left, top = placement(width, height)
    return (x - left) // k, (y - top) // k


def onto_canvas(x: int, y: int, width: int, height: int) -> Tuple[int, int]:
    """A window position in canvas pixels, held on the canvas: a position
    in the bars, or past the window during a drag, is the nearest canvas
    pixel, so the pointer never leaves the screen."""
    cx, cy = to_canvas(x, y, width, height)
    return clamp(cx, 0, W - 1), clamp(cy, 0, H - 1)


def window_xy(cx: int, cy: int, width: int, height: int) -> Tuple[int, int]:
    """The window position at the middle of canvas pixel (cx, cy)."""
    k, left, top = placement(width, height)
    return left + cx * k + k // 2, top + cy * k + k // 2


def enlarge_row(rgb: bytes, k: int) -> bytearray:
    """One row of RGB pixels with every pixel repeated k times: the only way
    anything is ever made bigger, so nothing is ever blended."""
    big = bytearray(len(rgb) * k)
    for c in range(3):
        chan = rgb[c::3]
        for r in range(k):
            big[3 * r + c::3 * k] = chan
    return big
