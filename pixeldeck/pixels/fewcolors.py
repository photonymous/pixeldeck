"""Pictures of few colors: 256 at most, as one drawn in a palette has.

Such a picture is kept as what it is whatever is done to it here, each
pixel one of its own colors and never a blend:

* `Nearest` finds which of some colors a pixel is nearest to, `indexed`
  does so for every pixel of a picture and `painted` makes the picture
  back from those; `snapped` is the two together.
* `colors_of` gives a picture's colors, the most used first, and each
  pixel's place among them.
* `resized` makes it smaller without blending: each new pixel is the most
  central color of the block it stands for, the one with the least
  distance in all to the block's pixels (for grays, the median), so it is
  always one of the block's own colors. `transformed` is the picture
  stretched, mirrored and rotated: made smaller it takes the most central
  color in the same way, of the pixels each new pixel covers, and else
  the pixel under each center.
* `grays` gives each color its brightness.

Nothing here knows where the colors came from: pixels/autopal.py finds the
palette a JPEG was drawn in, and uses these.
"""

from __future__ import annotations

import math
import sys
from collections import Counter
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from . import transform
from .patterns import Color3, luma
from .resample import NEAREST
from .surface import Image


MOST = 256                   # colors in a palette, at most

_LITTLE = sys.byteorder == "little"
RGB = 0x00FFFFFF if _LITTLE else 0xFFFFFF00           # a pixel's color, without how see-through it is
# `Nearest`: red, green and blue as they are.
PLAIN = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0))


def rgb(v: int) -> Color3:
    """The color of a pixel given as the four bytes it is, read as one number."""
    if _LITTLE:
        return v & 255, (v >> 8) & 255, (v >> 16) & 255
    return v >> 24, (v >> 16) & 255, (v >> 8) & 255


# ---------------------------------------------------------------------------
# The nearest color
# ---------------------------------------------------------------------------
class Nearest:
    """Which of some colors is nearest to a pixel: plainly in red, green
    and blue, or as `rows` places them, three rows of four numbers that
    make a color's red, green and blue (and 1) into the three distances
    are measured in (pixels/autopal.py measures in a JPEG's noise).
    `points`: where the colors are, if that is already known in those
    three; else they are placed by `rows`.

    The colors that can be nearest anywhere in a block of 8 x 8 x 8 colors
    are worked out once for the block, so most pixels are compared with one
    or two colors and not with 256."""

    def __init__(self, colors, rows=PLAIN, points=None):
        self.rows = rows
        self.points = list(points) if points is not None else [self.at(*c) for c in colors]
        # How far the corner of a block is from its middle.
        self.corner = 3.5 * math.sqrt(sum((abs(r[0]) + abs(r[1]) + abs(r[2])) ** 2 for r in self.rows))
        self.blocks: Dict[int, Tuple[int, ...]] = {}

    def at(self, r: float, g: float, b: float) -> Tuple[float, float, float]:
        (a0, a1, a2, a3), (b0, b1, b2, b3), (c0, c1, c2, c3) = self.rows
        return a0 * r + a1 * g + a2 * b + a3, b0 * r + b1 * g + b2 * b + b3, c0 * r + c1 * g + c2 * b + c3

    def index(self, r: int, g: int, b: int) -> int:
        key = (r >> 3) << 10 | (g >> 3) << 5 | b >> 3
        some = self.blocks.get(key)
        if some is None:
            some = self.blocks[key] = self.in_block(r | 7, g | 7, b | 7)
        if len(some) == 1:
            return some[0]
        x, y, z = self.at(r, g, b)
        points = self.points
        best, near = some[0], 1e30
        for i in some:
            p = points[i]
            d = (x - p[0]) ** 2 + (y - p[1]) ** 2 + (z - p[2]) ** 2
            if d < near:
                best, near = i, d
        return best

    def in_block(self, r: int, g: int, b: int) -> Tuple[int, ...]:
        """The colors that can be nearest to some color of the block whose
        last color is (r, g, b): those no farther from its middle than the
        nearest one is, by more than twice the way to a corner."""
        x, y, z = self.at(r - 3.5, g - 3.5, b - 3.5)
        far = [(x - p[0]) ** 2 + (y - p[1]) ** 2 + (z - p[2]) ** 2 for p in self.points]
        limit = (math.sqrt(min(far)) + 2 * self.corner) ** 2
        return tuple(i for i, d in enumerate(far) if d <= limit)

class Lookup(dict):
    """A pixel as the four bytes it is, read as one number, to the index of
    its nearest color; worked out the first time each is asked for."""

    def __init__(self, near: Nearest):
        super().__init__()
        self.near = near

    def __missing__(self, v: int) -> int:
        got = self[v] = self.near.index(*rgb(v))
        return got


def indexed(img: Image, near: Nearest) -> bytes:
    """For each pixel, the index of its nearest color (256 at most)."""
    table = Lookup(near)
    return bytes([table[v & RGB] for v in memoryview(img.data).cast("I")])


def painted(w: int, h: int, index: bytes, colors: Sequence[Color3], alpha: Optional[bytes] = None) -> Image:
    """The picture whose pixels are these colors, by index."""
    out = bytearray(b"\xff" * (4 * w * h))
    for ch in range(3):
        out[ch::4] = index.translate(bytes(c[ch] for c in colors).ljust(256, b"\0"))
    if alpha is not None:
        out[3::4] = alpha
    return Image(w, h, bytes(out))


def snapped(img: Image, colors: Sequence[Color3]) -> Image:
    """`img` with each pixel the nearest of `colors` (256 at most), plainly
    in red, green and blue."""
    colors = list(colors)[:MOST]
    return painted(img.w, img.h, indexed(img, Nearest(colors)), colors, img.data[3::4])


# ---------------------------------------------------------------------------
# Its colors, at another size, in grays
# ---------------------------------------------------------------------------
@lru_cache(maxsize=8)
def colors_of(img: Image) -> Optional[Tuple[List[Color3], bytes]]:
    """The colors of a picture that has 256 or fewer, the most used first,
    and each pixel's index among them; None if it has more. (Kept for the
    last few pictures asked about: a picture shown is asked about often.)"""
    view = memoryview(img.data).cast("I")
    counts = Counter(v & RGB for v in view)
    if len(counts) > MOST:
        return None
    order = sorted(counts, key=lambda v: (-counts[v], rgb(v)))
    where = {v: i for i, v in enumerate(order)}
    return [rgb(v) for v in order], bytes([where[v & RGB] for v in view])


def resized(img: Image, w: int, h: int) -> Image:
    """A picture of few colors at w x h, nothing blended: each pixel is the
    most central color of the block of pixels it stands for (`_central`).
    Made larger, a pixel stands for one. (A picture of more than 256 colors
    is not one of these: it is taken one pixel in every so many.)"""
    if (w, h) == (img.w, img.h):
        return img
    got = colors_of(img)
    if got is None:
        return img.resize(w, h)
    colors, index = got
    xs, ys = _blocks(img.w, w), _blocks(img.h, h)
    far: Dict[int, float] = {}
    sw = img.w
    out = bytearray(w * h)
    at = 0
    for y0, y1 in ys:
        rows = [index[y * sw:(y + 1) * sw] for y in range(y0, y1)]
        one = rows[0] if len(rows) == 1 else None
        for x0, x1 in xs:
            block = one[x0:x1] if one is not None else b"".join([row[x0:x1] for row in rows])
            first = block[0]
            out[at] = first if block.count(first) == len(block) else _central(block, colors, far)
            at += 1
    return painted(w, h, bytes(out), colors)


def _blocks(src: int, dst: int) -> List[Tuple[int, int]]:
    """The pixels each of `dst` pixels stands for, along one side: every
    pixel of `src` in one block and no other, each block at least one."""
    out = []
    for i in range(dst):
        a = i * src // dst
        out.append((a, max(a + 1, (i + 1) * src // dst)))
    return out


def _central(block: bytes, colors: Sequence[Color3], far: Dict[int, float]) -> int:
    """The most central color of a block: of the colors in it, the one with
    the least distance in all to the block's pixels. Where two are equally
    central, the one more of its pixels have, then the more used in the
    whole picture."""
    counts = Counter(block)
    best = None
    for i, n in counts.items():
        cost = 0.0
        for j, m in counts.items():
            if i != j:
                key = i << 8 | j if i < j else j << 8 | i
                d = far.get(key)
                if d is None:
                    a, b = colors[i], colors[j]
                    d = far[key] = math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)
                cost += m * d
        rank = (round(cost, 6), -n, i)
        if best is None or rank < best:
            best = rank
    return best[2]


def transformed(img: Image, w: int, h: int, angle: int, flip: bool = False) -> Tuple[Image, int, int]:
    """An opaque picture of few colors shown in a box w x h whose top-left
    is at (0, 0), mirrored and rotated about the box's middle as
    `transform.transformed` places any picture, and nothing blended: (its
    pixels, their x, their y).

    No side smaller than its own, each pixel is the picture's pixel under
    its center. Smaller, and upright or at a quarter rotation, it is
    `resized` and its pixels are moved. Smaller at any other angle, each
    pixel is the most central color (`_central`) of the picture's pixels
    under points spread over it, as `resized` takes it of a block; a pixel
    with more of its points off the picture than on it is clear."""
    if not (w < img.w or h < img.h):
        return transform.transformed(img, w, h, angle, flip, NEAREST)
    if angle % 90 == 0:
        return transform.transformed(resized(img, w, h), w, h, angle, flip, NEAREST)
    img = resized(img, *transform.within_reach(img.size, w, h))
    got = colors_of(img)
    if got is None:
        return transform.transformed(img, w, h, angle, flip, NEAREST)
    colors, index = got
    back = transform.Back(w, h, angle, flip)
    tx, ty, tw, th = back.box
    sw, sh = img.w, img.h
    kx, ky = sw / w, sh / h
    points, reach_x, reach_y, margin = back.points(kx, ky)
    least = len(points) / 2
    cx, cy, across, down = back.cx, back.cy, back.across, back.down
    far: Dict[int, float] = {}
    chosen, alpha = bytearray(tw * th), bytearray(tw * th)
    at = 0
    for a, b in back.rows:
        i0, i1 = back.span(a, b, margin)
        for i in range(i0, i1):
            u, v = (cx + (across[i] + a)) * kx, (cy + (down[i] + b)) * ky
            if reach_x <= u < sw - reach_x and reach_y <= v < sh - reach_y:
                block = bytes([index[int(v + ov) * sw + int(u + ou)] for ou, ov in points])
            else:
                block = bytes([index[int(v + ov) * sw + int(u + ou)] for ou, ov in points
                               if 0 <= u + ou < sw and 0 <= v + ov < sh])
                if len(block) < least or not block:
                    continue
            first = block[0]
            chosen[at + i] = first if block.count(first) == len(block) else _central(block, colors, far)
            alpha[at + i] = 255
        at += tw
    return transform.cleared(painted(tw, th, bytes(chosen), colors, bytes(alpha))), tx, ty


def grays(img: Image) -> Image:
    """A picture of few colors with each color its gray: its brightness
    (the Rec. 601 weights, as Pillow's "L")."""
    got = colors_of(img)
    if got is None:
        return img
    colors, index = got
    as_gray = []
    for r, g, b in colors:
        v = min(255, int(luma(r, g, b) + 0.5))
        as_gray.append((v, v, v))
    return painted(img.w, img.h, index, as_gray, img.data[3::4])
