"""Where a selected object's walls are, and its twinkling outline on the
canvas (specification, section 5.4).

An object's walls are its own box's. Upright, or rotated by quarters, that
box is the screen's, and everything here is what the upright box always
did (`marks.ants`, `marks.grab_at`, `marks.grabber`, `marks.strobe`). Rotated
to any other angle, its own box rotates with it: its pixels are those whose
middles are inside it (pixels/rotated_shape.py), the outline runs on their
outermost pixels as an upright box's does (zoomed in, on the outer canvas
pixels of each), so nothing of the object is ever outside it; a wall is
grabbed by its outline alone; a dragged wall
resizes it along its own sides (tools/grab.py); and the rotation handle
stands off the middle of its own top wall. A line has no walls: its
outline runs along it, from end to end, and its ends are what is grabbed.
"""

from __future__ import annotations

import math
from typing import List, NamedTuple, Optional, Tuple

from ..pixels import shapes, rotated_shape
from ..pixels.geom import Box, clamp
from ..pixels.rotate import rotate_point
from ..pixels.surface import H, W
from . import marks

Pixel = Tuple[int, int]


class Walls(NamedTuple):
    """Where an object's walls are, in slide pixels: its own box before
    rotating, and for a box rotated to an angle that is no quarter rotation, the
    angle and the point it rotates about."""
    box: Box
    angle: int = 0
    cx: float = 0.0
    cy: float = 0.0


def walls_of(obj) -> Optional[Walls]:
    """Where `obj`'s walls are; None for a kind that has none (a line)."""
    if not obj.HAS_WALLS:
        return None
    t = obj.rotation()
    if t is None:
        return Walls(obj.box())
    a, cx, cy = t
    return Walls(obj.straight().box(), a, cx, cy)


def outline_of(obj, view, walls: Optional[Walls] = None):
    """The object's outline on the canvas: its walls' (or `walls`, a
    snapping picture's being dragged), or a line's path."""
    walls = walls if walls is not None else walls_of(obj)
    if walls is None:
        (a, b), _closed = obj.vertices()
        return PathOutline(view.pt(*a), view.pt(*b))
    return RotatedOutline(view, walls) if walls.angle else BoxOutline(view, walls)


def _on_screen(p: Pixel) -> bool:
    return 2 <= p[0] < W - 2 and 2 <= p[1] < H - 2


def box_outline_shows(box: Box) -> bool:
    """Does any pixel of the outline on the outermost pixels of `box` (in
    canvas pixels) lie on the screen? Not when the box is off the screen,
    and not when the box covers the entire screen with every wall past an
    edge."""
    x, y, w, h = box
    x1, y1 = x + w - 1, y + h - 1
    if w <= 0 or h <= 0 or x >= W or y >= H or x1 < 0 or y1 < 0:
        return False
    return 0 <= x or x1 < W or 0 <= y or y1 < H


def pixels_show(pixels) -> bool:
    """Does any of these canvas pixels lie on the screen?"""
    return any(0 <= px < W and 0 <= py < H for px, py in pixels)


class BoxOutline:
    """A box's outline on the canvas, upright: everything here is what the
    upright box always did."""

    angle = 0

    def __init__(self, view, walls: Walls):
        self.box = view.box(walls.box)                  # in canvas pixels

    def draw(self, c, phase: int) -> None:
        marks.ants(c, self.box, phase)

    def bounds(self) -> Box:
        return self.box

    def shows(self) -> bool:
        """Does any pixel of the outline lie on the screen?"""
        return box_outline_shows(self.box)

    def handle_at(self) -> Pixel:
        return marks.rotation_handle_at(self.box)

    def strobe(self, c, step: int) -> None:
        marks.strobe(c, self.box, step)

    def inside(self, px: int, py: int) -> bool:
        x, y, w, h = self.box
        return x <= px < x + w and y <= py < y + h

    def grab_at(self, px: int, py: int) -> str:
        return marks.grab_at(self.box, px, py)

    def grabber(self, c, kind: str, at: Pixel, under=None) -> None:
        marks.grabber(c, kind, self.box, at, under)


class RotatedOutline:
    """A box rotated to an angle that is no quarter rotation: its pixels are
    those whose middles are inside it (pixels/rotated_shape.py), the same pixels a
    rotated rectangle is drawn on, and its outline runs on their outermost
    pixels, as an upright box's runs on its own: at 1x those pixels
    themselves, zoomed in the outermost canvas pixels of each, on the sides
    where the next is not in it, and at each step's inward corner (as a
    region's ants, pixels/region.py `edge`). So nothing of the object is ever outside
    its outline. Each of those pixels belongs to the nearest of its own
    walls, which it grabs, the corner
    pixel and the 2 next to it along each wall grabbing the corner."""

    def __init__(self, view, walls: Walls):
        self.view, self.own, self.angle = view, walls.box, walls.angle
        self.cx, self.cy = walls.cx, walls.cy
        self.rows = rotated_shape.box_rows(walls.box, walls.angle, walls.cx, walls.cy)
        self.k = 0.5 if view.half else view.k
        ox, oy, w, h = walls.box
        self.corners = {name: self._canvas_px(*self._rotated_point(u, v)) for name, (u, v) in
                        (("nw", (ox + 0.5, oy + 0.5)), ("ne", (ox + w - 0.5, oy + 0.5)),
                         ("se", (ox + w - 0.5, oy + h - 0.5)), ("sw", (ox + 0.5, oy + h - 0.5)))}
        self.slide_of = {}                               # canvas pixel of the outline: the slide pixel it is of
        rows, k = self.rows, view.k
        for p in rotated_shape.edge(rows, corners=k > 1 and not view.half):
            if view.half:
                self.slide_of.setdefault(view.block(*p), p)
                continue
            bx, by = view.block(*p)
            if bx >= W or by >= H or bx + k <= 0 or by + k <= 0:
                continue                                 # off the screen
            i, j = p
            west, east = rotated_shape.has(rows, i - 1, j), rotated_shape.has(rows, i + 1, j)
            north, south = rotated_shape.has(rows, i, j - 1), rotated_shape.has(rows, i, j + 1)
            sides = []
            if not west:
                sides += [(bx, by + t) for t in range(k)]
            if not east:
                sides += [(bx + k - 1, by + t) for t in range(k)]
            if not north:
                sides += [(bx + t, by) for t in range(k)]
            if not south:
                sides += [(bx + t, by + k - 1) for t in range(k)]
            if k > 1:                                    # a step's inward corner (Region.edge)
                for (di, dj), ins, (qx, qy) in (((-1, -1), north and west, (bx, by)),
                                                ((1, -1), north and east, (bx + k - 1, by)),
                                                ((-1, 1), south and west, (bx, by + k - 1)),
                                                ((1, 1), south and east, (bx + k - 1, by + k - 1))):
                    if ins and not rotated_shape.has(rows, i + di, j + dj):
                        sides.append((qx, qy))
            for q in sides:
                self.slide_of.setdefault(q, p)
        self.pixels = list(self.slide_of)
        self._walls = {}

    # -- its own coordinates -----------------------------------------------------------------
    def _rotated_point(self, u: float, v: float) -> Tuple[float, float]:
        return rotate_point(u, v, self.angle, self.cx, self.cy)

    def _canvas_px(self, x: float, y: float) -> Pixel:
        cx, cy = self.view.at(x, y)
        return math.floor(cx), math.floor(cy)

    def _own(self, x: float, y: float) -> Tuple[float, float]:
        return rotate_point(x, y, -self.angle, self.cx, self.cy)

    def walls_of(self, p: Pixel) -> str:
        """The wall (or corner) slide pixel `p`, one of its outermost, grabs."""
        got = self._walls.get(p)
        if got is None:
            got = self._walls[p] = self._nearest(*self._own(p[0] + 0.5, p[1] + 0.5))
        return got

    def _nearest(self, u: float, v: float) -> str:
        ox, oy, w, h = self.own
        gaps = {"n": v - oy, "s": oy + h - v, "w": u - ox, "e": ox + w - u}
        wall = min(gaps, key=gaps.get)
        if wall in "ns":
            reach = min(marks.GRAB_CORNER, (w - 2) // 2) + 1
            end = "w" if u - ox <= reach else "e" if ox + w - u <= reach else ""
            return wall + end
        reach = min(marks.GRAB_CORNER, (h - 2) // 2) + 1
        end = "n" if v - oy <= reach else "s" if oy + h - v <= reach else ""
        return end + wall

    def _along(self, p: Pixel, wall: str) -> float:
        """Where slide pixel `p` is along `wall`, in canvas pixels."""
        u, v = self._own(p[0] + 0.5, p[1] + 0.5)
        return (u if wall in "ns" else v) * self.k

    # -- drawn -----------------------------------------------------------------------------
    def draw(self, c, phase: int) -> None:
        marks._ants_on(c, self.pixels, phase, by_place=True)

    def shows(self) -> bool:
        """Does any pixel of the outline lie on the screen?"""
        return pixels_show(self.pixels)

    def bounds(self) -> Box:
        if not self.pixels:
            return self.view.box(rotated_shape.rows_box(self.rows))
        xs, ys = [p[0] for p in self.pixels], [p[1] for p in self.pixels]
        return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1

    def handle_at(self) -> Pixel:
        """The rotation handle: off the middle of its own top wall, or of
        its own bottom wall when there is no room on the screen above."""
        ox, oy, w, h = self.own
        gap = marks.ROTATE_GAP / self.k
        above = self._canvas_px(*self._rotated_point(ox + w / 2, oy - gap))
        return above if _on_screen(above) else self._canvas_px(*self._rotated_point(ox + w / 2, oy + h + gap))

    def _side(self, p: Pixel) -> str:
        ox, oy, w, h = self.own
        u, v = self._own(p[0] + 0.5, p[1] + 0.5)
        gaps = {"n": v - oy, "s": oy + h - v, "w": u - ox, "e": ox + w - u}
        return min(gaps, key=gaps.get)

    def strobe(self, c, step: int) -> None:
        """The hover strobe on the outline of this rotated box: every pixel
        of the outline strobes together, as on an upright box
        (`marks.strobe`)."""
        ink = marks.strobe_ink(step)
        if ink is not None:
            for q in self.slide_of:
                c.put(*q, ink)

    # -- grabbed ---------------------------------------------------------------------------
    def inside(self, px: int, py: int) -> bool:
        return rotated_shape.has(self.rows, *self.view.to_slide(px, py))

    def grab_at(self, px: int, py: int) -> str:
        """The walls canvas pixel (px, py) grabs: an outline pixel grabs
        the wall that pixel is on (or its corner); nothing else grabs. A box under 3 canvas pixels either
        way has no inside, and nothing grabs."""
        _ox, _oy, w, h = self.own
        if w * self.k < 3 or h * self.k < 3:
            return ""
        p = self.slide_of.get((px, py))
        return self.walls_of(p) if p is not None else ""

    def grabber(self, c, kind: str, at: Pixel, under=None) -> None:
        """What the pointer is over a wall or a corner (`marks.grabber`),
        lying on the outline: a bar GRAB_BAR long along the wall, or the
        corner's arms GRAB_ARM long."""
        walls = kind.split("_", 1)[1]
        ox, oy, w, h = self.own
        k = self.k
        on = []
        if len(walls) == 2:
            v, hz = walls
            ends = {"w": ox * k, "e": (ox + w) * k, "n": oy * k, "s": (oy + h) * k}
            for q, p in self.slide_of.items():
                side = self._side(p)
                if side == v and abs(self._along(p, v) - ends[hz]) <= marks.GRAB_ARM:
                    on.append(q)
                elif side == hz and abs(self._along(p, hz) - ends[v]) <= marks.GRAB_ARM:
                    on.append(q)
        else:
            mine = [(q, self._along(p, walls)) for q, p in self.slide_of.items() if self._side(p) == walls]
            if mine:
                u, v = self._own(*self.view.slide_at(at[0] + 0.5, at[1] + 0.5))
                pa = (u if walls in "ns" else v) * k
                lo, hi = min(a for _q, a in mine), max(a for _q, a in mine)
                half = marks.GRAB_BAR / 2
                mid = clamp(pa, lo + half, hi - half) if hi - lo > marks.GRAB_BAR else (lo + hi) / 2
                on = [q for q, a in mine if abs(a - mid) <= half]
        marks._keylined(c, on, marks._round(on), marks.grabber_ink(under, on))


class PathOutline:
    """A line's outline: along it, from the middle of one end's pixel to
    the other's. It has no walls; its ends are grabbed (editor/points.py)."""

    def __init__(self, a: Pixel, b: Pixel):
        self.a, self.b = a, b
        self.pixels = shapes.line_points(a[0], a[1], b[0], b[1])

    def draw(self, c, phase: int) -> None:
        marks._ants_on(c, self.pixels, phase)

    def shows(self) -> bool:
        """Does any pixel of the outline lie on the screen?"""
        return pixels_show(self.pixels)

    def bounds(self) -> Box:
        xs, ys = [p[0] for p in self.pixels], [p[1] for p in self.pixels]
        return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1

    def handle_at(self) -> Pixel:
        """The rotation handle: off the middle of the line, square to it,
        on its upper side (its left, if it is upright), or on the other when
        there is no room on the screen there."""
        (x0, y0), (x1, y1) = self.a, self.b
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy)
        nx, ny = (dy / n, -dx / n) if n else (0.0, -1.0)
        if ny > 0 or (ny == 0 and nx > 0):
            nx, ny = -nx, -ny
        mx, my = (x0 + x1) / 2 + 0.5, (y0 + y1) / 2 + 0.5
        gap = marks.ROTATE_GAP
        one = (math.floor(mx + nx * gap), math.floor(my + ny * gap))
        return one if _on_screen(one) else (math.floor(mx - nx * gap), math.floor(my - ny * gap))

    def strobe(self, c, step: int) -> None:
        """The hover strobe along this line, which strobes the same way as
        a box's outline."""
        ink = marks.strobe_ink(step)
        if ink is not None:
            for p in self.pixels:
                c.put(*p, ink)

    def inside(self, px: int, py: int) -> bool:
        return False

    def grab_at(self, px: int, py: int) -> str:
        return ""

    def grabber(self, c, kind: str, at: Pixel, under=None) -> None:
        pass
