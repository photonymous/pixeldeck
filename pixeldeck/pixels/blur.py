"""A blurred, semi-transparent background: the pixels beneath a box,
blurred by the kernel [1 2 1; 2 4 2; 1 2 1] / 16 and mixed into a panel's
color (`blurred_mix`). The command bar draws its background this way.

The blur works on whole rows at once. Each row of the box becomes one
Python `int`, with a field of 16 bits for each color channel. One shift
lines up every channel with the same channel of the next pixel, so one
addition adds two whole rows of channels. Python's big-integer arithmetic
runs in C, so the blur costs a few operations for each row, not a few for
each channel.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Tuple

from .patterns import Color, rgb_bytes
from .surface import Surface

Box = Tuple[int, int, int, int]

PIXEL_BITS = 48          # 3 channels of 16 bits each
# The panel color's part of the mix, in 64ths: 48 / 64 = 75%. The blurred
# pixels make up the other 16 / 64, the sum of the kernel's weights. A
# change here also changes the largest sum in a field (`blurred_mix`).
PANEL_SHARE = 48


def beneath(s: Surface, box: Box) -> bytes:
    """The pixels that `blurred_mix` reads for `box`: the rows of the box,
    one pixel wider on each side, and the row above and the row below. A
    caller compares these bytes with the last call's bytes to know when to
    blur again."""
    x, y, w, h = box
    left, right = max(0, x - 1), min(s.w, x + w + 1)
    return b"".join(s.row(j, left, right - left) for j in range(max(0, y - 1), min(s.h, y + h + 1)))


@lru_cache(maxsize=8)
def masks(w: int) -> Tuple[int, int]:
    """For a row of `w` pixels: the mask of all its fields, and the mask
    that keeps the low 8 bits of each field."""
    return (1 << (PIXEL_BITS * w)) - 1, int.from_bytes(b"\x00\xff" * (3 * w), "big")


@lru_cache(maxsize=8)
def share(color: Color, w: int) -> int:
    """The color's part of the mix, in each field of a row of `w` pixels:
    PANEL_SHARE / 64 of the color, plus 32 so that the division by 64
    rounds to the nearest value."""
    fields = b"".join((PANEL_SHARE * v + 32).to_bytes(2, "big") for v in rgb_bytes(color))
    return int.from_bytes(fields * w, "big")


def across(s: Surface, j: int, x: int, w: int, mask: int) -> int:
    """Row j of `s` from pixel x, `w` pixels, blurred by [1 2 1] across
    it. The pixels just outside the box take part. At the screen's left and
    right edges, the edge pixel repeats."""
    row = s.row(j, x, w)
    left = s.row(j, x - 1, 1) if x > 0 else row[:3]
    right = s.row(j, x + w, 1) if x + w < s.w else row[-3:]
    padded = bytearray(2 * (3 * w + 6))
    padded[1::2] = left + row + right
    p = int.from_bytes(padded, "big")
    # Each field now holds its channel plus twice the channel one pixel to
    # the left plus the channel two pixels to the left. The fields of the
    # two padding pixels fall away with the mask.
    return (p + ((p >> PIXEL_BITS) << 1) + (p >> (2 * PIXEL_BITS))) & mask


def blurred_mix(s: Surface, box: Box, color: Color) -> Surface:
    """The pixels of `s` in `box`, blurred by [1 2 1; 2 4 2; 1 2 1] / 16,
    then mixed into `color`: 3/4 `color` and 1/4 the blurred pixels, each
    channel rounded to the nearest value. The rows above and below the box
    take part. At the screen's top and bottom edges, the edge row repeats.
    The result is a surface of the box's size."""
    x, y, w, h = box
    mask, low8 = masks(w)
    part = share(color, w)
    rows = [across(s, min(max(j, 0), s.h - 1), x, w, mask) for j in range(y - 1, y + h + 1)]
    out = Surface(w, h)
    for n in range(h):
        # A field holds at most 16 * 255 from the blur plus 48 * 255 + 32
        # from the color: 16,352, less than 2 ** 16. No field ever carries
        # into the next field. The shift divides every field by 64. The
        # mask then clears the bits that the shift moved down from the
        # field above.
        v = (rows[n] + (rows[n + 1] << 1) + rows[n + 2] + part) >> 6
        out.put_row(n, (v & low8).to_bytes(6 * w, "big")[1::2])
    return out
