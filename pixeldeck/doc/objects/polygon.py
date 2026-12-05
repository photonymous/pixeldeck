from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Optional, Tuple

from ...pixels import shapes
from ...pixels.rotate import rotate_index, rotate_point
from ...pixels.surface import Raster
from ..style import Style
from .base import ARROWS, DASHES, DITHER, FILL, INK, POINTS, WIDTH, Obj, register
from .line import arrowed


# The point a rotated polygon rotates about: two numbers, each a whole number or a half.
Pivot = Optional[Tuple[float, float]]


def _half(v: float) -> float:
    """`v` to the nearest half, a quarter always up."""
    return math.floor(2 * v + 0.5) / 2


@register
@dataclass(frozen=True)
class Polygon(Obj):
    """Its corners, `points`, are its own. Rotated to an angle that is no
    quarter rotation (`angle`, whole clockwise degrees), it is drawn with each
    corner rotated about `about`, crisp at any angle, and keeps its own box,
    whose walls resize it, as a rotated rectangle does. The point it rotates
    about stays where it is while a corner is moved, so the other corners
    stay where they are. Back at a quarter rotation, its corners are rotated
    for good and it is upright again, with no angle."""
    points: Tuple[Tuple[int, int], ...]
    style: Style = field(default_factory=Style)
    closed: bool = True
    id: int = 0
    angle: int = 0
    about: Pivot = None

    TYPE = "polygon"
    KIND = "POLYGON"
    PROPS = frozenset({INK, FILL, DITHER, WIDTH, DASHES, ARROWS, POINTS})
    GRABS_SIDES = True       # a side is grabbed between its corners (editor/points.py)
    EDITS_POINTS = True      # once gone into: at the object level its walls resize it
    HELP = "kind.polygon"
    INK_NAME = "Outline"

    def __post_init__(self):
        object.__setattr__(self, "points", tuple((int(x), int(y)) for x, y in self.points))
        object.__setattr__(self, "angle", self.angle % 360)
        if not self.angle:
            object.__setattr__(self, "about", None)
        elif self.about is None:                 # rotated about the middle of its own box
            x, y, w, h = _box(replace(self, angle=0))
            object.__setattr__(self, "about", (x + w / 2, y + h / 2))
        else:
            object.__setattr__(self, "about", (_half(self.about[0]), _half(self.about[1])))

    def props(self) -> frozenset:
        """An open polygon is a line of several segments: it has no inside to fill."""
        return self.PROPS if self.closed else self.PROPS - {FILL, DITHER}

    def ink_name(self) -> str:
        return "Outline" if self.closed else "Line"

    def ends(self):
        """((tip, tail) at the start, (tip, tail) at the end) for arrowheads.
        An open polygon's ends are its first and last points. A closed one
        starts and ends at its first point: the end's head points along the
        last side, the start's back along the first."""
        pts = self.points
        first = pts[0]
        after = next((p for p in pts[1:] if p != first), first)
        if self.closed:
            before = next((p for p in reversed(pts) if p != first), first)
            return (first, after), (first, before)
        last = pts[-1]
        before = next((p for p in reversed(pts[:-1]) if p != last), last)
        return (first, after), (last, before)

    def drawn(self) -> "Polygon":
        """The polygon it is drawn as: itself upright, or with each corner
        rotated (`angle`)."""
        return _drawn(self) if self.angle else self

    def line_mask(self, dash=None) -> shapes.Mask:
        """The outline (or line), with its arrowheads: a thick one stops
        short of a tip so that the head stays pointy, as a line's does."""
        return arrowed(shapes.polyline_points(self.points, self.closed), self.style, *self.ends(), dash)

    def raster(self, frame: int = 0) -> Raster:
        if self.angle:
            return _drawn(self).raster()
        s = self.style
        r = Raster()
        if self.closed and (s.fill is not None or s.gradient is not None):
            mask = shapes.polygon_mask(self.points)
            r.add_points(mask, s.fill_paint(mask))
        if s.ink is not None and s.width > 0:
            r.add_points(self.line_mask(s.dash), s.ink)
        return r

    def box(self):
        return _box(self)

    def moved(self, dx, dy):
        about = (self.about[0] + dx, self.about[1] + dy) if self.about else None
        return replace(self, points=tuple((x + dx, y + dy) for x, y in self.points), about=about)

    def pivot(self):
        return self.about if self.about is not None else super().pivot()

    def vertices(self):
        """Its corners where they are drawn (rotated, if it is)."""
        return list(self.drawn().points), self.closed

    def with_vertices(self, pts):
        """With its corners where `pts` has them drawn. Rotated, a corner
        that did not move keeps its own place exactly, and one that moved
        is put where it is drawn under the pointer (or as near as a rotated
        pixel comes)."""
        if not self.angle:
            return replace(self, points=tuple(pts))
        own, now = list(self.points), self.drawn().points
        for i, p in enumerate(pts):
            if tuple(p) != now[i]:
                own[i] = self._own_at(tuple(p))
        return replace(self, points=tuple(own))

    def with_point_added(self, i: int, p):
        """With a new point at index `i`, drawn at slide pixel `p` (rotated,
        it is put where it is drawn there, or as near as a rotated pixel
        comes); every other point stays exactly where it is."""
        q = self._own_at(tuple(p)) if self.angle else tuple(p)
        return replace(self, points=self.points[:i] + (q,) + self.points[i:])

    def _own_at(self, p):
        """The corner of its own drawn at slide pixel `p`, or the nearest."""
        ax, ay = self.about
        ux, uy = rotate_point(p[0] + 0.5, p[1] + 0.5, -self.angle, ax, ay)
        guess = (math.floor(ux), math.floor(uy))
        for q in [guess] + [(guess[0] + i, guess[1] + j) for j in (-1, 0, 1) for i in (-1, 0, 1)]:
            if rotate_index(q[0], q[1], self.angle, ax, ay) == p:
                return q
        return guess

    def rotated(self, angle, cx, cy, flip=False):
        """Upright and rotated by quarters, its corners rotate, exactly.
        Otherwise it keeps its corners and the point it rotates about goes
        round (cx, cy), the whole polygon moved by whole pixels with it,
        and its angle is added to."""
        pts, a0, c = self.points, self.angle, self.pivot()
        style = self.style.rotated(angle, flip)       # an interior gradient rotates with the polygon
        if flip:
            pts = [rotate_index(x, y, 0, cx, cy, True) for x, y in pts]
            c, a0 = (2 * cx - c[0], c[1]), (-a0) % 360
        if not a0 and angle % 90 == 0:
            return replace(self, points=tuple(rotate_index(x, y, angle, cx, cy) for x, y in pts), angle=0,
                           style=style)
        a1 = (a0 + angle) % 360
        nx, ny = rotate_point(c[0], c[1], angle, cx, cy)
        dx, dy = math.floor(nx - c[0] + 0.5), math.floor(ny - c[1] + 0.5)
        pts, c = [(x + dx, y + dy) for x, y in pts], (c[0] + dx, c[1] + dy)
        if a1 % 90 == 0:
            return replace(self, points=tuple(rotate_index(x, y, a1, *c) for x, y in pts), angle=0, style=style)
        return replace(self, points=tuple(pts), angle=a1, about=c, style=style)

    def original(self):
        """Untransform: upright, its own points, the point it rotated
        about where it was."""
        return self.straight()

    def rotated_back(self, angle, cx, cy):
        """Exactly: its corners are its own, and the point it rotates about
        is where it was, so no corner moves but those its walls moved."""
        if angle % 90:
            return replace(self, angle=angle, about=(cx, cy), style=self.style.rotated(angle))
        return self.rotated(angle, cx, cy)

    def resized(self, box):
        """Upright, its corners stretch to fill the box, the outline's
        margin round them kept. Rotated, the box asked for is that of the
        rotated polygon: it keeps its angle and gets the size that fills it,
        as a rotated rectangle does."""
        if self.angle:
            a, cx, cy = self.rotation()
            up = self.straight()
            x, y, w, h = box
            _bx, _by, bw, bh = self.box()
            ux, uy, uw, uh = up.box()
            up = up.resized((ux, uy, max(1, round(uw * w / max(bw, 1))), max(1, round(uh * h / max(bh, 1)))))
            return up.rotated_back(a, cx, cy).anchored_at(x, y)
        ox, oy, ow, oh = self.box()
        px0 = min(p[0] for p in self.points)
        py0 = min(p[1] for p in self.points)
        pw = max(p[0] for p in self.points) - px0
        ph = max(p[1] for p in self.points) - py0
        x, y, w, h = box
        # the stroke's margin around the points stays the same
        nx0, ny0 = x + (px0 - ox), y + (py0 - oy)
        nw = max(0, pw + (w - ow))
        nh = max(0, ph + (h - oh))
        pts = tuple((nx0 + ((px - px0) * nw // pw if pw else 0),
                     ny0 + ((py - py0) * nh // ph if ph else 0)) for px, py in self.points)
        return replace(self, points=pts)


@lru_cache(maxsize=512)
def _drawn(polygon: Polygon) -> Polygon:
    """A rotated polygon as it is drawn: each corner rotated about its pivot."""
    a, (cx, cy) = polygon.angle, polygon.about
    return Polygon(tuple(rotate_index(x, y, a, cx, cy) for x, y in polygon.points), polygon.style,
                   polygon.closed, polygon.id)


@lru_cache(maxsize=512)
def _box(polygon: Polygon):
    """A polygon's box, its outline's outermost pixels (rotated, as it is
    drawn), worked out once for each polygon."""
    return shapes.mask_box(polygon.drawn().line_mask())
