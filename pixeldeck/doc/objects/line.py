from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import lru_cache

from ...pixels import shapes
from ...pixels.rotate import rotate_index
from ...pixels.surface import Raster
from ..style import Style
from .base import ARROWS, DASHES, INK, WIDTH, Obj, register

def arrowed(path, s: Style, start, end, dash) -> shapes.Mask:
    """A stroke along `path` with the style's arrowheads, `start` and `end`
    each (tip, tail): a thick one stops short of a tip so that the head
    stays pointy."""
    trim = (2 * s.width) if s.width > 1 else 0
    if trim and len(path) > 2 * trim + 2:
        if s.arrow_end:
            path = path[:-trim]
        if s.arrow_start:
            path = path[trim:]
    mask = shapes.stroke_mask(path, s.width, dash)
    if s.arrow_end:
        mask |= shapes.arrow_head(end[0], end[1], s.width)
    if s.arrow_start:
        mask |= shapes.arrow_head(start[0], start[1], s.width)
    return mask


@register
@dataclass(frozen=True)
class Line(Obj):
    x0: int
    y0: int
    x1: int
    y1: int
    style: Style = field(default_factory=Style)
    id: int = 0

    TYPE = "line"
    KIND = "LINE"
    PROPS = frozenset({INK, WIDTH, ARROWS, DASHES})
    HELP = "kind.line"
    HAS_WALLS = False        # its ends are what is grabbed: it has no box to resize it

    def mask(self) -> shapes.Mask:
        a, b = (self.x0, self.y0), (self.x1, self.y1)
        return arrowed(shapes.line_points(*a, *b), self.style, (a, b), (b, a), self.style.dash)

    def raster(self, frame: int = 0) -> Raster:
        r = Raster()
        if self.style.ink is not None:
            r.add_points(self.mask(), self.style.ink)
        return r

    def box(self):
        return _box(self)

    def moved(self, dx, dy):
        return replace(self, x0=self.x0 + dx, y0=self.y0 + dy, x1=self.x1 + dx, y1=self.y1 + dy)

    def vertices(self):
        return [(self.x0, self.y0), (self.x1, self.y1)], False

    def with_vertices(self, pts):
        (x0, y0), (x1, y1) = pts
        return replace(self, x0=x0, y0=y0, x1=x1, y1=y1)

    def angle_shown(self):
        """The way it points, from its start to its end: 0 to the right,
        90 down (a line keeps no angle of its own)."""
        if (self.x0, self.y0) == (self.x1, self.y1):
            return 0
        return round(math.degrees(math.atan2(self.y1 - self.y0, self.x1 - self.x0))) % 360

    def rotated(self, angle, cx, cy, flip=False):
        x0, y0 = rotate_index(self.x0, self.y0, angle, cx, cy, flip)
        x1, y1 = rotate_index(self.x1, self.y1, angle, cx, cy, flip)
        return replace(self, x0=x0, y0=y0, x1=x1, y1=y1)

    def resized(self, box):
        ox, oy, ow, oh = self.box()
        x, y, w, h = box

        def mx(v):
            return x + (v - ox) * max(w - 1, 0) // max(ow - 1, 1)

        def my(v):
            return y + (v - oy) * max(h - 1, 0) // max(oh - 1, 1)

        return replace(self, x0=mx(self.x0), y0=my(self.y0), x1=mx(self.x1), y1=my(self.y1))

    def near(self, x, y, raster, reach):
        """A line is grabbed by its own pixels, as every kind is (`reach`
        pixels round them), selected or not: it has no box to be grabbed
        anywhere in."""
        pts = raster.pixels()
        return any((x + dx, y + dy) in pts
                   for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1))


@lru_cache(maxsize=512)
def _box(line: Line):
    """A line's box, its stroke's outermost pixels, worked out once for each
    line (a box is asked for far more often than a line changes)."""
    return shapes.mask_box(line.mask())
