"""The points of a selected polygon or line, and a polygon's sides, grabbed
with the Select tool (specification, section 5.4).

A point that has a handle (a polygon gone into, a distorted picture's
corner) is grabbed by its 3x3 handle (`marks.on_handle`, tools/grab.py), and
a side by the rest of its outline. A line's end has no handle, and is
grabbed by its own pixel and the two outline pixels next to it.
A side is grabbed on the outline itself (a thick one across its whole
width), and nowhere off it; to aim finer, zoom in. A point wins over a
side, and the nearer one over another. Dragged, a point moves alone;
a side follows the pointer, both its points moved alike, every other point
staying put. A line is a
polygon of two points and one side, and grabbing its side moves the line,
as before, so only its two ends are grabbed here.

Everything is in slide pixels. Where the ants of the box are, they win
(tools/select.py asks `marks.grab_at` first)."""

from __future__ import annotations

from typing import List, Optional, Sequence, Set, Tuple

from ..pixels.geom import Point, clamp
from ..pixels import shapes

SIDE_GRABBER = 15            # how much of a side lights up under the pointer, at most


def points_of(obj) -> Optional[Tuple[List[Point], bool]]:
    """(its points, closed) for a polygon or a line, else None."""
    return obj.vertices()


def with_points(obj, pts: Sequence[Point]):
    return obj.with_vertices(pts)


def sides(pts: Sequence[Point], closed: bool) -> List[Tuple[int, int]]:
    """Its sides, each as the indexes of its two points."""
    return _sides(pts, closed)


def _sides(pts: Sequence[Point], closed: bool) -> List[Tuple[int, int]]:
    n = len(pts)
    pairs = [(i, i + 1) for i in range(n - 1)]
    if closed and n > 2:
        pairs.append((n - 1, 0))
    return pairs


def _path(a: Point, b: Point) -> List[Point]:
    return shapes.line_points(a[0], a[1], b[0], b[1])


def point_pixels(pts: Sequence[Point], closed: bool, i: int) -> Set[Point]:
    """Point i's own pixel and the outline pixel next to it along each of
    its sides: three pixels. An end, which has one side (a line's, an open
    polygon's), takes the two next to it along that side, so it is three
    pixels too."""
    sides = [(a, b) for a, b in _sides(pts, closed) if i in (a, b)]
    reach = 2 if len(sides) == 1 else 1
    got = {tuple(pts[i])}
    for a, b in sides:
        path = _path(pts[a], pts[b])
        if a == i:
            got.update(path[1:1 + reach] or path[-1:])
        else:
            got.update(path[max(len(path) - 1 - reach, 0):len(path) - 1] or path[:1])
    return got


def _reach(obj) -> int:
    """How far off the middle of its outline a point or side is grabbed:
    the outline's own width either side of it, nothing beyond."""
    if obj.style is None:
        return 0                     # a picture's corner or side: its own pixels
    return (max(obj.style.width, 1) - 1) // 2


def _apart(p: Point, q: Point) -> int:
    return max(abs(p[0] - q[0]), abs(p[1] - q[1]))


def part_at(obj, x: int, y: int) -> Optional[Tuple[str, int]]:
    """("point", i) or ("side", i) grabbed at slide pixel (x, y), or None:
    for a line, whose ends have no handles."""
    got = points_of(obj)
    if got is None:
        return None
    pts, closed = got
    reach = _reach(obj)
    best = None
    for i in range(len(pts)):
        d = min(_apart((x, y), p) for p in point_pixels(pts, closed, i))
        if d <= reach and (best is None or d < best[0]):
            best = (d, i)
    if best is not None:
        return "point", best[1]
    taken = set().union(*(point_pixels(pts, closed, i) for i in range(len(pts))))
    n = side_at(obj, x, y, taken)
    return ("side", n) if n is not None else None


def side_at(obj, x: int, y: int, taken: Set[Point] = frozenset()) -> Optional[int]:
    """The side grabbed at slide pixel (x, y), by its outline except the
    pixels in `taken`, or None."""
    if not obj.GRABS_SIDES:
        return None
    pts, closed = points_of(obj)
    reach = _reach(obj)
    best = None
    for n, (a, b) in enumerate(_sides(pts, closed)):
        rest = [p for p in _path(pts[a], pts[b]) if p not in taken]
        if not rest:
            continue
        d = min(_apart((x, y), p) for p in rest)
        if d <= reach and (best is None or d < best[0]):
            best = (d, n)
    return best[1] if best is not None else None


def moved_point(obj, i: int, dx: int, dy: int):
    pts, _closed = points_of(obj)
    pts[i] = (pts[i][0] + dx, pts[i][1] + dy)
    return with_points(obj, pts)


def moved_side(obj, n: int, dx: int, dy: int):
    """The object with side n moved by (dx, dy): both its points, the same,
    in any direction."""
    pts, closed = points_of(obj)
    for k in _sides(pts, closed)[n]:
        pts[k] = (pts[k][0] + dx, pts[k][1] + dy)
    return with_points(obj, pts)


def lit(obj, part: Tuple[str, int], x: int, y: int) -> Set[Point]:
    """The slide pixels that light up for `part` with the pointer at slide
    pixel (x, y): a point's own pixels, or up to SIDE_GRABBER of a side's,
    centered on the one nearest the pointer."""
    pts, closed = points_of(obj)
    kind, i = part
    if kind == "point":
        return point_pixels(pts, closed, i)
    a, b = _sides(pts, closed)[i]
    taken = set().union(*(point_pixels(pts, closed, k) for k in range(len(pts))))
    rest = [p for p in _path(pts[a], pts[b]) if p not in taken]
    if not rest:
        return set()
    mid = min(range(len(rest)), key=lambda k: _apart((x, y), rest[k]))
    half = SIDE_GRABBER // 2
    lo = clamp(mid - half, 0, len(rest) - SIDE_GRABBER)
    return set(rest[lo:lo + SIDE_GRABBER])
