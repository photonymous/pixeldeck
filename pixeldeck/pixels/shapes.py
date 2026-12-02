"""Shapes as sets of whole pixels (masks).

These functions must keep producing exactly the same pixels: the pinned
digests (tests/unit/test_raster_pinned.py) hold them to it. Nothing here
anti-aliases.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from .geom import Point, mask_box

Mask = Set[Point]


def ellipse_mask(x: int, y: int, w: int, h: int) -> Mask:
    """Filled ellipse exactly filling the box (x, y, w, h)."""
    mask: Mask = set()
    if w <= 0 or h <= 0:
        return mask
    rx, ry = w / 2.0, h / 2.0
    for j in range(h):
        dy = (j + 0.5 - ry) / ry
        span = 1.0 - dy * dy
        if span < 0:
            continue
        half = rx * math.sqrt(span)
        i0 = int(math.ceil(rx - half - 0.5))
        i1 = int(math.floor(rx + half - 0.5))
        for i in range(max(i0, 0), min(i1, w - 1) + 1):
            mask.add((x + i, y + j))
    return mask


def line_points(x0: int, y0: int, x1: int, y1: int) -> List[Point]:
    """Bresenham, in drawing order."""
    pts = []
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        pts.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return pts
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def polyline_points(pts: Sequence[Point], closed: bool = False) -> List[Point]:
    out: List[Point] = []
    seq = list(pts) + ([pts[0]] if closed and pts else [])
    for a, b in zip(seq, seq[1:]):
        seg = line_points(a[0], a[1], b[0], b[1])
        out.extend(seg if not out else seg[1:])
    return out


def pixel_perfect(path: Sequence[Point]) -> List[Point]:
    """A freehand path without its doubled corners: where three pixels in a
    row make an "L" (the first and the last touch only at a corner), the
    one in the elbow is left out, so a curve drawn 1 pixel wide is a clean
    line and not a staircase. Repeated pixels are left out too. Straight
    lines, as Bresenham draws them, have no elbows and stay as they are."""
    out: List[Point] = []
    for p in path:
        if out and p == out[-1]:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if ((a[0] == b[0] or a[1] == b[1]) and (b[0] == p[0] or b[1] == p[1])
                    and abs(a[0] - p[0]) == 1 and abs(a[1] - p[1]) == 1):
                out.pop()
        out.append(p)
    return out


def brush(d: int) -> List[Point]:
    """Offsets of a round tip of diameter d pixels (1 = a single pixel)."""
    if d <= 1:
        return [(0, 0)]
    r = d / 2.0
    limit = r * r - 0.5
    return [(i - d // 2, j - d // 2)
            for j in range(d) for i in range(d)
            if (i + 0.5 - r) ** 2 + (j + 0.5 - r) ** 2 <= limit]


def pencil_tip(d: int) -> List[Point]:
    """Offsets of a pencil tip d pixels across. Pencil tips are square."""
    return [(i - d // 2, j - d // 2) for j in range(d) for i in range(d)]


def stroke_mask(points: Sequence[Point], d: int = 1,
                dash: Optional[Tuple[int, int]] = None, square: bool = False) -> Mask:
    """Stamp a tip along a pixel path, optionally dashed (on, off). Lines use
    a round tip; the pencil (`square`) a square one."""
    tip = pencil_tip(d) if square else brush(d)
    mask: Mask = set()
    for n, (x, y) in enumerate(points):
        if dash and n % (dash[0] + dash[1]) >= dash[0]:
            continue
        for dx, dy in tip:
            mask.add((x + dx, y + dy))
    return mask


def polygon_mask(pts: Sequence[Point]) -> Mask:
    """Even-odd filled polygon, including its 1 px edges."""
    edge: Mask = set(polyline_points(pts, closed=True))
    mask: Mask = set(edge)
    ys = [p[1] for p in pts]
    n = len(pts)
    for y in range(min(ys), max(ys) + 1):
        yc = y + 0.5
        xs = []
        for k in range(n):
            (xa, ya), (xb, yb) = pts[k], pts[(k + 1) % n]
            if (ya <= yc < yb) or (yb <= yc < ya):
                xs.append(xa + (yc - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            for x in range(int(math.ceil(a - 0.5)), int(math.floor(b - 0.5)) + 1):
                mask.add((x, y))
    # A pixel center can be inside the true edge while the drawn edge, a
    # whole-pixel line, passes a row further in. Nothing is filled outside the
    # drawn edge: drop whatever can be reached from outside without crossing it.
    mask -= _outside(edge, mask)
    # The edges are whole-pixel lines and the inside is filled by pixel
    # centers, so now and then one pixel is left between the two. A filled
    # shape never has a one-pixel hole: close them.
    for x, y in {(x + 1, y) for x, y in mask} - mask:
        if (x + 1, y) in mask and (x, y - 1) in mask and (x, y + 1) in mask:
            mask.add((x, y))
    return mask


def _outside(edge: Mask, mask: Mask) -> Mask:
    """The pixels of `mask` reachable from beyond its box, stepping left, right,
    up and down, never onto `edge`. A whole-pixel line has no such gap."""
    xs = [p[0] for p in mask]
    ys = [p[1] for p in mask]
    x0, y0, x1, y1 = min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1
    seen = {(x0, y0)}
    todo = [(x0, y0)]
    while todo:
        x, y = todo.pop()
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and p not in seen and p not in edge:
                seen.add(p)
                todo.append(p)
    return seen & mask


def triangle_mask(a, b, c) -> Mask:
    """A filled triangle; its corners may lie between pixel centers.

    A pixel belongs if its center is inside the triangle or within half a
    pixel step of an edge. Every row is one unbroken run, and a triangle
    that is symmetric comes out symmetric.
    """
    edges = ((a, b), (b, c), (c, a))
    area2 = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if area2 == 0:
        whole = [(int(math.floor(x + 0.5)), int(math.floor(y + 0.5))) for x, y in (a, b, c)]
        return set(polyline_points(whole, closed=True))
    sign = 1 if area2 > 0 else -1
    mask: Mask = set()
    xs, ys = (a[0], b[0], c[0]), (a[1], b[1], c[1])
    for y in range(int(math.floor(min(ys))), int(math.ceil(max(ys))) + 1):
        for x in range(int(math.floor(min(xs))), int(math.ceil(max(xs))) + 1):
            for (px, py), (qx, qy) in edges:
                dx, dy = qx - px, qy - py
                if 2 * sign * (dx * (y - py) - dy * (x - px)) < -max(abs(dx), abs(dy)):
                    break
            else:
                mask.add((x, y))
    return mask


def erode(mask: Mask) -> Mask:
    return {(x, y) for (x, y) in mask
            if (x - 1, y) in mask and (x + 1, y) in mask
            and (x, y - 1) in mask and (x, y + 1) in mask}


def outline_mask(mask: Mask, width: int = 1) -> Mask:
    """The inner border of a filled mask, `width` pixels thick."""
    inner = mask
    for _ in range(width):
        inner = erode(inner)
    return mask - inner


def arrow_head(tip: Point, tail: Point, width: int = 1) -> Mask:
    """Solid triangular arrowhead at `tip`, pointing away from `tail`.

    The tip is exactly the line's end pixel. The other two corners are placed
    exactly at the line's angle, not rounded first, so the head follows the
    line's direction as closely as whole pixels allow.
    """
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    size, half = 3 + 2 * width, 1 + width
    bx, by = tip[0] - ux * size, tip[1] - uy * size
    ox, oy = -uy * half, ux * half
    return triangle_mask(tip, (bx + ox, by + oy), (bx - ox, by - oy))


def frame_points(x: int, y: int, w: int, h: int) -> List[Point]:
    """A 1 px rectangle outline, side by side, so each corner comes twice (which
    shows when the color is see-through)."""
    pts = []
    for i in range(x, x + w):
        pts.append((i, y))
        pts.append((i, y + h - 1))
    for j in range(y, y + h):
        pts.append((x, j))
        pts.append((x + w - 1, j))
    return pts
