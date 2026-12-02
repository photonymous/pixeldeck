"""Boxes: (x, y, w, h) tuples, and what is done with them in more than one
place. A box is a plain tuple, so it compares, hashes and unpacks as one."""

from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

Box = Tuple[int, int, int, int]
Point = Tuple[int, int]
PointF = Tuple[float, float]     # a point between pixels (a middle to rotate about)


def clamp(v, lo, hi):
    """`v`, but no less than `lo` and no more than `hi` (`lo` if they cross)."""
    return max(lo, min(hi, v))


def from_corners(a: Point, b: Point) -> Box:
    """The box with a and b as opposite corners, both included."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def corners(box: Box) -> List[Point]:
    """Its corner pixels, clockwise from the top-left."""
    x, y, w, h = box
    return [(x, y), (x + w - 1, y), (x + w - 1, y + h - 1), (x, y + h - 1)]


def inside(box: Box, x: int, y: int) -> bool:
    bx, by, bw, bh = box
    return bx <= x < bx + bw and by <= y < by + bh


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box holding all of `boxes` (at least one)."""
    boxes = list(boxes)
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes)
    y1 = max(b[1] + b[3] for b in boxes)
    return (x0, y0, x1 - x0, y1 - y0)


def with_sides_moved(box: Box, sides: str, dx: int, dy: int) -> Box:
    """The box with some of its sides dragged by (dx, dy): `sides` names them
    by compass letters ("e", "nw"). A side stops at the one opposite, so the
    box never turns inside out and is at least one pixel each way."""
    x, y, w, h = box
    left, top, right, bottom = x, y, x + w - 1, y + h - 1
    if "w" in sides:
        left = min(left + dx, right)
    if "e" in sides:
        right = max(right + dx, left)
    if "n" in sides:
        top = min(top + dy, bottom)
    if "s" in sides:
        bottom = max(bottom + dy, top)
    return (left, top, right - left + 1, bottom - top + 1)


def with_sides_crossed(box: Box, sides: str, dx: int, dy: int) -> Tuple[Box, bool, bool]:
    """The box with some of its sides dragged by (dx, dy), as
    `with_sides_moved`, except that a side dragged past the one opposite
    carries on: the box then reaches from the line that side was on to the
    pixel the dragged side has come to, turned inside out that way. (The
    box, turned inside out across, turned inside out down.)"""
    x, y, w, h = box
    left, top, right, bottom = x, y, x + w - 1, y + h - 1
    across = down = False
    if "w" in sides:
        if left + dx <= right:
            left += dx
        else:
            left, right, across = right + 1, left + dx, True
    if "e" in sides:
        if right + dx >= left:
            right += dx
        else:
            left, right, across = right + dx, left - 1, True
    if "n" in sides:
        if top + dy <= bottom:
            top += dy
        else:
            top, bottom, down = bottom + 1, top + dy, True
    if "s" in sides:
        if bottom + dy >= top:
            bottom += dy
        else:
            top, bottom, down = bottom + dy, top - 1, True
    return (left, top, right - left + 1, bottom - top + 1), across, down


def gap(box: Box, p: Tuple[int, int]) -> int:
    """How many pixels from the point to the box; 0 inside it."""
    x, y, w, h = box
    return max(x - p[0], p[0] - (x + w - 1), y - p[1], p[1] - (y + h - 1), 0)


def reaches(a: Box, b: Box) -> bool:
    """Do the two boxes overlap or touch?"""
    return a[0] <= b[0] + b[2] and b[0] <= a[0] + a[2] and a[1] <= b[1] + b[3] and b[1] <= a[1] + a[3]


def covered(a: Box, b: Box) -> int:
    """How many pixels the two boxes share."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def grown(box: Box, by: int) -> Box:
    """The box with `by` pixels more on every side."""
    return (box[0] - by, box[1] - by, box[2] + 2 * by, box[3] + 2 * by)


def mask_box(mask: Iterable[Point]) -> Tuple[int, int, int, int]:
    """The box round these pixels; empty at (0, 0) if there are none."""
    xs = [p[0] for p in mask]
    ys = [p[1] for p in mask]
    if not xs:
        return (0, 0, 0, 0)
    return (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def clip(box: Box, within: Box) -> Optional[Box]:
    """The part of `box` inside `within`, or None if there is none."""
    x0, y0 = max(box[0], within[0]), max(box[1], within[1])
    x1 = min(box[0] + box[2], within[0] + within[2])
    y1 = min(box[1] + box[3], within[1] + within[3])
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


# -- how far off the slide anything may be -----------------------------------------------------------
# Nothing may be put more than half a slide past the slide (`surface.AROUND`
# is that area: the slide in the middle of one twice as wide and twice as
# high), so that nothing is ever out of reach: the 50% view shows all of it.
# The rule is about what a move, a paste or a resize may do. A box that
# already sticks out (a rotation or typed text pushed it there, or it is bigger
# than the area) is left, but may not be moved or stretched further out.
def out_of(box: Box, within: Box) -> Tuple[int, int, int, int]:
    """How far `box` sticks out of `within` on its (left, top, right,
    bottom): 0 where it does not."""
    x, y, w, h = box
    wx, wy, ww, wh = within
    return (max(0, wx - x), max(0, wy - y), max(0, x + w - wx - ww), max(0, y + h - wy - wh))


def limited(dx: int, dy: int, boxes: Iterable[Box], within: Box) -> Point:
    """The move (dx, dy) of `boxes`, cut short so that none of them sticks
    out of `within` further than it does now: they stop together, at the
    first of them to reach an edge, and keep their places to each other."""
    wx, wy, ww, wh = within
    for x, y, w, h in boxes:
        if dx < 0:
            dx = max(dx, -max(0, x - wx))
        elif dx > 0:
            dx = min(dx, max(0, wx + ww - x - w))
        if dy < 0:
            dy = max(dy, -max(0, y - wy))
        elif dy > 0:
            dy = min(dy, max(0, wy + wh - y - h))
    return dx, dy


def limited_sides(box: Box, sides: str, dx: int, dy: int, within: Box) -> Point:
    """The drag (dx, dy) of some of `box`'s sides ("e", "nw": see
    `with_sides_moved`), cut short so that no side goes out of `within`
    further than it is now."""
    x, y, w, h = box
    wx, wy, ww, wh = within
    if "w" in sides:
        dx = max(dx, -max(0, x - wx))
    if "e" in sides:
        dx = min(dx, max(0, wx + ww - x - w))
    if "n" in sides:
        dy = max(dy, -max(0, y - wy))
    if "s" in sides:
        dy = min(dy, max(0, wy + wh - y - h))
    return dx, dy


def further_out(new: Box, old: Box, within: Box) -> bool:
    """Does `new` stick out of `within` further than `old` did, on any side?"""
    return any(a > b for a, b in zip(out_of(new, within), out_of(old, within)))


def pulled_in(box: Box, within: Box) -> Point:
    """How far to move a box that lies wholly outside `within` so that it
    lies wholly inside it, by the shortest way (one bigger than `within`:
    its left or top edge on `within`'s); (0, 0) for a box any part of
    which is inside."""
    if clip(box, within) is not None:
        return 0, 0
    x, y, w, h = box
    wx, wy, ww, wh = within
    nx = clamp(x, wx, wx + ww - w)
    ny = clamp(y, wy, wy + wh - h)
    return nx - x, ny - y


# -- what Shift does to a drag -------------------------------------------------------------------
def _sign(v: int) -> int:
    return -1 if v < 0 else 1


def squared(a: Point, b: Point) -> Point:
    """b moved so that the box from a to b is square: as far across as down,
    by the longer of the two, toward where b is."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = max(abs(dx), abs(dy))
    return a[0] + _sign(dx) * n, a[1] + _sign(dy) * n


def toward_eight(a: Point, b: Point) -> Point:
    """b moved onto the nearest of the eight directions from a: straight
    along, straight up or down, or a clean diagonal."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ax, ay = abs(dx), abs(dy)
    if 1000 * ay <= 414 * ax:                 # within 22.5 degrees of level
        return b[0], a[1]
    if 1000 * ax <= 414 * ay:
        return a[0], b[1]
    n = max(ax, ay)
    return a[0] + _sign(dx) * n, a[1] + _sign(dy) * n


def along_one_axis(dx: int, dy: int) -> Point:
    """A move kept to the axis it is mostly along."""
    return (dx, 0) if abs(dx) >= abs(dy) else (0, dy)


def in_proportion(box: Box, corner: str, dx: int, dy: int) -> Point:
    """How far to drag a corner ("nw", "se", ...) of `box` so that it keeps
    its proportions, as near as whole pixels allow, going by whichever of
    (dx, dy) asks for the larger size; past the opposite sides too, where
    it is turned inside out (`with_sides_crossed`)."""
    _x, _y, w, h = box
    (_nx, _ny, nw, nh), across, down = with_sides_crossed(box, corner, dx, dy)
    k = max(nw / w, nh / h)
    tw, th = max(1, round(w * k)), max(1, round(h * k))
    return _drag_for(corner, "w", w, tw, across), _drag_for(corner, "n", h, th, down)


def _drag_for(corner: str, near: str, size: int, to: int, crossed: bool) -> int:
    """How far a corner's side goes so that the box is `to` pixels across
    that way (down, for "n"), from `size`: on the side it is on now, past
    the one opposite if it has crossed it (`with_sides_crossed`)."""
    if near in corner:
        return to + size - 1 if crossed else size - to
    return 1 - size - to if crossed else to - size
