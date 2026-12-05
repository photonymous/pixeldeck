"""What a rectangle and a circle share: a box, a style, an angle, and how
they are resized and rotated."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import List, Tuple

from ...pixels import shapes, rotated_shape
from ...pixels.rotate import quarter_box, rotate_index, rotate_point
from ...pixels.surface import Raster
from ...pixels.rotated_shape import Rows, rows_box
from ..style import Style
from .base import DASHES, DITHER, FILL, INK, WIDTH, Obj
from .polygon import Polygon


@dataclass(frozen=True)
class BoxShape(Obj):
    """x, y, w, h are its box before rotating; `angle` is in whole clockwise
    degrees about the middle of that box. Upright (angle 0) it is drawn as
    itself. At an angle it is every pixel whose middle is inside it, rotated
    (pixels/rotated_shape.py), with its style: crisp at any angle, worked out from
    the shape itself and never rounded twice, and still a rectangle or a
    circle that knows its own size."""
    x: int
    y: int
    w: int
    h: int
    style: Style = field(default_factory=Style)
    id: int = 0
    angle: int = 0

    PROPS = frozenset({INK, FILL, DITHER, WIDTH, DASHES})
    INK_NAME = "Outline"

    def outline(self) -> List[Tuple[int, int]]:
        """Points around it, as pixels, for when it is rotated to an angle."""
        raise NotImplementedError

    def upright_raster(self) -> Raster:
        """How it is drawn when it is not rotated."""
        raise NotImplementedError

    def middle(self) -> Tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2

    def pivot(self):
        return self.middle()

    def as_polygon(self) -> Polygon:
        """The polygon it is drawn as while it is rotated."""
        return _rotated_outline(self)

    def rotated_rows(self) -> Rows:
        """Rotated, the pixels whose middles are inside it (pixels/rotated_shape.py)."""
        raise NotImplementedError

    def raster(self, frame: int = 0) -> Raster:
        return _rotated_raster(self) if self.angle else self.upright_raster()

    def box(self):
        if self.angle:
            return rows_box(self.rotated_rows())    # its outermost pixels, as for every kind
        return (self.x, self.y, self.w, self.h)

    def describe(self, frame: int = 0) -> str:
        return f"{self.KIND} {self.w}x{self.h}"    # its own size, whichever way it is rotated

    def original(self):
        """Untransform: upright about its middle, its size kept."""
        return self.straight()

    def resized(self, box):
        """Upright, it takes the box. Rotated, the box asked for is that of
        the rotated shape: it keeps its angle and gets the size that fills
        it, as a rotated bitmap does."""
        x, y, w, h = box
        if not self.angle:
            return replace(self, x=x, y=y, w=max(1, w), h=max(1, h))
        _bx, _by, bw, bh = self.box()
        new = replace(self, w=max(1, round(self.w * w / max(bw, 1))), h=max(1, round(self.h * h / max(bh, 1))))
        return new.anchored_at(x, y)

    def rotated(self, angle, cx, cy, flip=False):
        """A rectangle or a circle stays a rectangle or a circle at any
        angle. When an upright shape is rotated by quarters, its box is
        rotated exactly: the new box is as wide as the old box was high,
        and as high as the old box was wide (`quarter_box`). At any other
        angle, the middle of the shape rotates about (cx, cy) and `angle`
        is added to the shape's own angle. When the shape's angle is again
        a multiple of 90 degrees, the shape is upright and has no angle."""
        style = self.style.rotated(angle, flip)       # an interior gradient rotates with the shape
        if not self.angle and angle % 90 == 0:
            x, y, w, h = quarter_box(self.box(), angle, cx, cy, flip)
            return replace(self, x=x, y=y, w=w, h=h, style=style)
        mx, my = rotate_point(*self.middle(), angle, cx, cy, flip)
        a = ((-self.angle if flip else self.angle) + angle) % 360
        w, h = self.w, self.h
        if a % 90 == 0:
            if a % 180:
                w, h = h, w
            a = 0
        return replace(self, x=round(mx - w / 2), y=round(my - h / 2), w=w, h=h, angle=a, style=style)



def _rotated_raster(shape: BoxShape) -> Raster:
    """A rotated rectangle or circle: every pixel whose middle is inside it,
    filled, and its outermost pixels the outline, as wide as its style
    says, as an upright circle is drawn (a dashed rectangle's outline is
    dashed along its rotated sides). The drawing is not cached here.
    `raster_of` caches every object's drawing in a cache that is limited
    in bytes. A second cache here, limited by its number of entries, held
    hundreds of megabytes of drawings after a shape was rotated through
    many angles."""
    s = shape.style
    inside = rotated_shape.mask(shape.rotated_rows())
    r = Raster()
    paint = s.fill_paint(inside)
    if paint:
        r.add_points(inside, paint)
    if s.ink is None or s.width <= 0:
        return r
    if s.dash and shape.TYPE == "rect":
        r.add_points(shape.as_polygon().line_mask(s.dash), s.ink)
    else:
        r.add_points(shapes.outline_mask(inside, s.width), s.ink)
    return r


@lru_cache(maxsize=512)
def _rotated_outline(shape: BoxShape) -> Polygon:
    mx, my = shape.middle()
    # A rectangle or circle has no ends: what its style says of arrowheads
    # (taken over from a line) does not show on it rotated either.
    return Polygon(tuple(rotate_index(px, py, shape.angle, mx, my) for px, py in shape.outline()),
                   shape.style.with_(arrow_start=False, arrow_end=False), True, shape.id)
