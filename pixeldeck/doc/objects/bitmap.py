"""Bitmaps: pixels of any colors, see-through where they are clear.

An imported PNG, a picture pasted from another program, a marquee or Copy
as bitmap, and a pencil sketch are all bitmaps. The pencil draws into a
selected bitmap; drawing in a fully see-through color clears pixels.

A bitmap keeps its own pixels (`src_w` x `src_h`, RGBA) and shows them
stretched to `w` x `h`, mirrored (`flip`) and rotated (`angle`), always by
sampling the nearest pixel, so it gets blockier and never blurs. In the
file its pixels are a PNG among the deck's assets.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from typing import Iterable, Optional, Tuple

from ...pixels import png
from ...pixels.flood import flood
from ...pixels.recolor import replaced
from ...pixels.surface import CLEAR, H, W, Image, Raster
from ..assets import Asset
from .base import BLENDED, DISTORT, FRAMES, INTERP, ORIGINAL_SIZE, PIXELS, Obj, register
from .gif import Gif
from .mirroring import Mirroring, shifted
from .rotatable import Pin, PlacedImage, Quad, canvas_cut, upright_at



@register
@dataclass(frozen=True)
class Bitmap(PlacedImage, Obj):
    x: int
    y: int
    w: int
    h: int
    src_w: int
    src_h: int
    rgba: bytes                   # src_w * src_h * 4 bytes
    id: int = 0
    angle: int = 0
    flip: bool = False
    interp: str = "nearest"       # resized nearest or linear
    backdrop: str = "checker"     # what the frame list shows it on, edited as a GIF (rotatable.BACKDROPS)
    pin: Optional[Pin] = None     # where its pixels are, once its canvas has grown (rotatable.Pin)
    mirror: Optional[Mirroring] = None   # Tools > Mirror, as it keeps it (objects/mirroring.py)
    quad: Optional[Quad] = None   # where its four corners are, once it is distorted (rotatable.Quad)

    SHRINKS = True           # shown at 1/2, 1/3, ... of its size: every 2nd, 3rd pixel, no averaging
    DISTORTS = True          # Object > Transform > Distort: its corners are grabbed, and its sides between them
    GRABS_SIDES = True
    TYPE = "bitmap"
    KIND = "BITMAP"
    PROPS = frozenset({ORIGINAL_SIZE, PIXELS, FRAMES, INTERP, BLENDED, DISTORT})
    HELP = "kind.bitmap"

    @classmethod
    def from_image(cls, img: Image, x: int, y: int, new_id: int = 0) -> "Bitmap":
        return cls(x, y, img.w, img.h, img.w, img.h, bytes(img.data), new_id)

    def pixel_blocks(self) -> tuple:
        return (self.rgba,)

    def image(self) -> Image:
        return Image(self.src_w, self.src_h, self.rgba)

    def source_size(self):
        return self.src_w, self.src_h

    def raster(self, frame: int = 0) -> Raster:
        return self.placed(self.image())

    def colors(self):
        return _common_colors(self.rgba)

    @cached_property
    def asset(self):
        """Its pixels as a PNG, for the file."""
        return Asset(png.write_rgba(self.image()), "bitmap.png")

    def stored(self) -> tuple:
        return (self.asset,)

    # -- the pencil ------------------------------------------------------------------
    @property
    def as_drawn(self) -> bool:
        """Shown pixel for pixel: not stretched, mirrored, rotated or distorted."""
        return (self.w, self.h) == (self.src_w, self.src_h) and not self.is_rotated and not self.pinned() \
            and self.quad is None

    def upright(self) -> "Bitmap":
        """Pixel for pixel and upright, about the point it rotates about: how
        it looks while the pencil draws in it (`rotatable.upright_at`)."""
        if self.as_drawn:
            return self
        x, y = upright_at(self)
        return replace(self, x=x, y=y, w=self.src_w, h=self.src_h, angle=0, flip=False, pin=None, quad=None)

    def on_canvas(self, box: Tuple[int, int, int, int]) -> "Bitmap":
        """Shown pixel for pixel and upright (see `upright`): the same pixels
        on a canvas that covers `box` of the slide. Every pixel stays where
        it is; the canvas is clear where it grows and the bitmap is cut off
        where it shrinks. Nothing is stretched."""
        x, y, w, h = box[0], box[1], max(1, box[2]), max(1, box[3])
        if (x, y, w, h) == (self.x, self.y, self.src_w, self.src_h):
            return self
        data = canvas_cut(self.rgba, (self.src_w, self.src_h), (self.x, self.y), (x, y, w, h))
        return replace(self, x=x, y=y, w=w, h=h, src_w=w, src_h=h, rgba=data,
                       mirror=shifted(self.mirror, self.x - x, self.y - y))

    def with_cut(self, cut, x, y, w, h, pin) -> "Bitmap":
        left, top, right, bottom = cut
        cw, ch = right - left, bottom - top
        data = canvas_cut(self.rgba, (self.src_w, self.src_h), (0, 0), (left, top, cw, ch))
        return replace(self, x=x, y=y, w=w, h=h, src_w=cw, src_h=ch, rgba=data, pin=pin,
                       mirror=shifted(self.mirror, -left, -top))

    def with_blocks(self, blocks, size, place, **kw) -> "Bitmap":
        x, y, w, h, pin = place
        return replace(self, x=x, y=y, w=w, h=h, pin=pin, src_w=size[0], src_h=size[1], rgba=blocks[0], **kw)

    def painted(self, points: Iterable[Tuple[int, int]], color) -> "Bitmap":
        """Shown pixel for pixel and upright (see `upright`): these slide pixels
        set to `color`. A color that is not fully clear grows the bitmap to
        hold them; a fully clear one only clears pixels already in it."""
        col = bytes(tuple(color)[:3]) + bytes((color[3] if len(color) > 3 else 255,))
        return self.with_pixels({p: col for p in points})

    def stamped(self, img: Image, x: int, y: int) -> "Bitmap":
        """Shown pixel for pixel and upright: the picture `img` put down with
        its top-left at slide pixel (x, y), each of its pixels replacing the
        one beneath, but for its clear pixels, which leave what is there.
        The bitmap grows to hold it."""
        data, w = img.data, img.w
        put = {}
        for j in range(img.h):
            for i in range(w):
                o = 4 * (j * w + i)
                if data[o + 3]:
                    put[(x + i, y + j)] = data[o:o + 4]
        return self.with_pixels(put)

    def pixels_in(self, box: Tuple[int, int, int, int]) -> Image:
        """Its own pixels (shown pixel for pixel and upright) in this box of
        the slide, which lies inside it."""
        x, y, w, h = box
        sw = 4 * self.src_w
        rows = [self.rgba[(y - self.y + j) * sw + 4 * (x - self.x):(y - self.y + j) * sw + 4 * (x - self.x + w)]
                for j in range(h)]
        return Image(w, h, b"".join(rows))

    def with_pixels(self, colors) -> "Bitmap":
        """Shown pixel for pixel and upright: each slide pixel of `colors`
        ({(x, y): 4 RGBA bytes}) set to its color. One that is not fully
        clear grows the bitmap to hold it; a clear one only clears a pixel
        already in it."""
        pts = {p: c for p, c in colors.items()
               if c[3] or (self.x <= p[0] < self.x + self.src_w and self.y <= p[1] < self.y + self.src_h)}
        if not pts:
            return self
        x0 = min([self.x] + [p[0] for p in pts])
        y0 = min([self.y] + [p[1] for p in pts])
        x1 = max([self.x + self.src_w] + [p[0] + 1 for p in pts])
        y1 = max([self.y + self.src_h] + [p[1] + 1 for p in pts])
        w, h = x1 - x0, y1 - y0
        if (x0, y0, w, h) == (self.x, self.y, self.src_w, self.src_h):
            data = bytearray(self.rgba)
        else:
            data = bytearray(4 * w * h)
            sw = 4 * self.src_w
            for j in range(self.src_h):
                o = 4 * ((self.y - y0 + j) * w + (self.x - x0))
                data[o:o + sw] = self.rgba[j * sw:(j + 1) * sw]
        for (px, py), col in pts.items():
            o = 4 * ((py - y0) * w + (px - x0))
            data[o:o + 4] = col
        if bytes(data) == self.rgba and (x0, y0, w, h) == (self.x, self.y, self.src_w, self.src_h):
            return self
        return replace(self, x=x0, y=y0, w=w, h=h, src_w=w, src_h=h, rgba=bytes(data),
                       mirror=shifted(self.mirror, self.x - x0, self.y - y0))

    def recolored(self, old, new) -> Tuple["Bitmap", int]:
        """(itself with every pixel of the color `old` made `new`, how many
        there were). Replace color, in Object > Image."""
        data, n = replaced(self.rgba, old, new)
        return (replace(self, rgba=data) if n else self), n

    def flooded(self, x: int, y: int, color, wrap: bool = False, within=None) -> "Bitmap":
        """Shown pixel for pixel and upright (see `upright`): the area at
        slide pixel (x, y) filled with `color`: every pixel that touches it
        and has its color, as far as the bitmap's walls. See-through counts
        as a color, and a see-through `color` clears. Itself if nothing changes.
        `within`: the slide pixels the flood stays in (a region of Select
        pixels, pixels/region.py), as if their edge were a wall."""
        mask = within.mask((self.x, self.y, self.src_w, self.src_h)) if within is not None else None
        data = flood(self.src_w, self.src_h, self.rgba, x - self.x, y - self.y, color, wrap, mask)
        return self if data is self.rgba else replace(self, rgba=data)


def from_asset(asset, new_id: int, at: Optional[Tuple[int, int]] = None):
    """An imported or pasted picture as an object, at `at` or in the middle
    of the slide: a still one is a Bitmap (the pencil can draw in it), an
    animated GIF stays a GIF."""
    frames = asset.frames
    w, h = frames[0].size
    x, y = at if at is not None else ((W - w) // 2, (H - h) // 2)
    if len(frames) == 1:
        return Bitmap.from_image(frames[0], x, y, new_id)
    return Gif(x, y, w, h, asset, id=new_id)


def new_sketch(points, color, new_id: int) -> Optional[Bitmap]:
    """A bitmap holding just these pixels in `color` (none if it is clear)."""
    pts = set(points)
    if not pts or (len(color) > 3 and color[3] == 0):
        return None
    x0 = min(p[0] for p in pts)
    y0 = min(p[1] for p in pts)
    empty = Bitmap(x0, y0, 1, 1, 1, 1, CLEAR, new_id)
    pic = empty.painted(pts, color)
    if (x0, y0) not in pts:                   # the 1x1 start was only a seed
        pic = pic.painted([(x0, y0)], (0, 0, 0, 0))
    return pic


@lru_cache(maxsize=64)
def _common_colors(rgba: bytes, n: int = 16):
    """The bitmap's most used solid colors (for the color chooser's memory)."""
    counts = Counter(rgba[i:i + 3] for i in range(0, len(rgba), 4) if rgba[i + 3] == 255)
    return [tuple(c) + (255,) for c, _k in counts.most_common(n)]
