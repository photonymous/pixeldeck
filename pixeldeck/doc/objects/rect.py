from __future__ import annotations

from dataclasses import dataclass

from ...pixels import shapes
from ...pixels.geom import corners
from ...pixels.surface import Raster
from .base import register
from ...pixels.rotated_shape import box_rows
from .boxshape import BoxShape


@register
@dataclass(frozen=True)
class Rect(BoxShape):
    TYPE = "rect"
    KIND = "RECT"
    HELP = "kind.rect"

    def upright_raster(self) -> Raster:
        s = self.style
        r = Raster()
        paint = s.fill_paint(corners((self.x, self.y, self.w, self.h)))
        if paint:
            r.add_rect(self.x, self.y, self.w, self.h, paint)
        if s.ink is None or s.width <= 0:
            return r
        if s.dash:
            path = shapes.polyline_points(corners(self.box()), closed=True)
            r.add_points(shapes.stroke_mask(path, 1, s.dash), s.ink)
        else:
            for k in range(min(s.width, self.w // 2, self.h // 2)):
                r.add_points(shapes.frame_points(self.x + k, self.y + k,
                                                 self.w - 2 * k, self.h - 2 * k), s.ink)
        return r

    def outline(self):
        return corners((self.x, self.y, self.w, self.h))      # of the box before rotating

    def rotated_rows(self):
        return box_rows((self.x, self.y, self.w, self.h), self.angle, *self.middle())
