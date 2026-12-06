"""QR codes: text kept as a QR code in byte mode (pixels/qr.py).

A QR code keeps its text and its error correction level, and draws its
modules from them. The dark modules are drawn in its ink. The light modules
and the quiet zone of 4 modules around them are drawn in its fill, and are
transparent when the fill is None. A QR code has one pixel of its own per
module and is shown at whole multiples of that size, so that every module
is a square of whole slide pixels. Ctrl resizes it freely, as Ctrl resizes
a bitmap. A QR code rotates only in quarter rotations, because at any other
angle its modules are jagged and it seldom scans.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache

from ...pixels import qr
from ...pixels.surface import Image, Raster
from ..style import Style
from .base import FILL, INK, QR, Obj, register
from .rotatable import PlacedImage

QUIET = 4                        # modules of light around the code, which scanners need


@lru_cache(maxsize=16)
def _picture(text: str, level: str, ink, fill) -> Image:
    rows = qr.matrix(text, level)
    n = len(rows) + 2 * QUIET
    dark, light = bytes(ink or (0, 0, 0, 0)), bytes(fill or (0, 0, 0, 0))
    edge = [light * n] * QUIET
    lines = [light * QUIET + b"".join(dark if m == "1" else light for m in row) + light * QUIET for row in rows]
    return Image(n, n, b"".join(edge + lines + edge))


@register
@dataclass(frozen=True)
class QrCode(PlacedImage, Obj):
    x: int
    y: int
    w: int
    h: int
    text: str
    level: str = "M"              # the error correction level: one of qr.LEVELS
    id: int = 0
    style: Style = Style(ink=(0, 0, 0, 255), fill=(255, 255, 255, 255))
    angle: int = 0
    flip: bool = False

    TYPE = "qr"
    KIND = "QR CODE"
    PROPS = frozenset({INK, FILL, QR})
    HELP = "kind.qr"

    def __post_init__(self):
        super().__post_init__()
        if self.level not in qr.LEVELS:
            raise ValueError(f"unknown error correction level: {self.level!r}")
        if not qr.fits(self.text, self.level):
            raise ValueError("the text is too long for a QR code at its level")

    def source_size(self):
        n = len(qr.matrix(self.text, self.level)) + 2 * QUIET
        return n, n

    def image(self) -> Image:
        return _picture(self.text, self.level, self.style.ink, self.style.fill)

    def raster(self, frame: int = 0) -> Raster:
        return self.placed(self.image())

    def defaults(self) -> dict:
        return {}                 # its colors are its own, not the next object's

    def rotated(self, angle, cx, cy, flip=False):
        return super().rotated(round(angle / 90) * 90 % 360, cx, cy, flip)

    def with_code(self, text: str, level: str) -> "QrCode":
        """With this text and level, its modules the size they were, and its
        middle where it was."""
        old = self.source_size()[0]
        n = len(qr.matrix(text, level)) + 2 * QUIET
        new = replace(self, text=text, level=level, w=max(1, round(n * self.w / old)), h=max(1, round(n * self.h / old)))
        bx, by, bw, bh = self.box()
        _x, _y, nw, nh = new.box()
        return new.anchored_at(bx + (bw - nw) // 2, by + (bh - nh) // 2)

    def describe(self, frame: int = 0) -> str:
        return f"{self.KIND} {self.w}x{self.h} {self.level}"
