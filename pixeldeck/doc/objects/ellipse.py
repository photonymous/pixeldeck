from __future__ import annotations

import math
from dataclasses import dataclass

from ...pixels import shapes
from ...pixels.surface import Raster
from .base import register
from ...pixels.rotated_shape import ellipse_rows
from .boxshape import BoxShape


@register
@dataclass(frozen=True)
class Ellipse(BoxShape):
    """A circle; width and height are independent, so also an ellipse."""
    TYPE = "circle"
    KIND = "CIRCLE"
    HELP = "kind.circle"

    def upright_raster(self) -> Raster:
        s = self.style
        r = Raster()
        mask = shapes.ellipse_mask(self.x, self.y, self.w, self.h)
        paint = s.fill_paint(mask)
        if paint:
            r.add_points(mask, paint)
        if s.ink is not None and s.width > 0:
            r.add_points(shapes.outline_mask(mask, s.width), s.ink)
        return r

    def outline(self):
        """Enough points that the sides between them stay close to the curve."""
        rx, ry = (self.w - 1) / 2, (self.h - 1) / 2
        cx, cy = self.x + rx, self.y + ry
        n = max(16, int(2 * math.pi * max(rx, ry) / 3))
        pts = []
        for k in range(n):
            a = 2 * math.pi * k / n
            p = (round(cx + rx * math.cos(a)), round(cy + ry * math.sin(a)))
            if not pts or pts[-1] != p:
                pts.append(p)
        return pts

    def rotated_rows(self):
        return ellipse_rows((self.x, self.y, self.w, self.h), self.angle, *self.middle())
