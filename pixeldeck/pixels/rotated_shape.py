"""A box or an ellipse rotated to any angle, as whole pixels: every pixel
whose middle falls inside it (as an upright ellipse is, `shapes.ellipse_mask`),
worked out once, row by row, from the shape itself. Nothing is rounded
twice: a rotated rectangle or circle is drawn from this, and the twinkling
outline of anything rotated runs on its outermost pixels, so no pixel of a
rotated object is ever outside its outline (editor/outline.py).

Rows are {y: (first x, last x)}; each row is one run, the shapes being
convex.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, List, Set, Tuple

from .geom import Box, Point
from .rotate import cos_sin, rotate_point

Rows = Dict[int, Tuple[int, int]]


@lru_cache(maxsize=256)
def box_rows(box: Box, angle: int, cx: float, cy: float) -> Rows:
    """The pixels whose middles are inside `box` rotated by `angle` about
    (cx, cy), its edges included."""
    x, y, w, h = box
    quad = [rotate_point(px, py, angle, cx, cy) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
    ys = [p[1] for p in quad]
    rows: Rows = {}
    for j in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
        yc = j + 0.5
        xs = []
        for (ax, ay), (bx, by) in zip(quad, quad[1:] + quad[:1]):
            if ay == by:
                if abs(yc - ay) < 1e-9:
                    xs += [ax, bx]
                continue
            t = (yc - ay) / (by - ay)
            if -1e-9 <= t <= 1 + 1e-9:
                xs.append(ax + t * (bx - ax))
        if xs:
            a, b = math.ceil(min(xs) - 0.5 - 1e-9), math.floor(max(xs) - 0.5 + 1e-9)
            if a <= b:
                rows[j] = (a, b)
    return rows


@lru_cache(maxsize=256)
def ellipse_rows(box: Box, angle: int, cx: float, cy: float) -> Rows:
    """The pixels whose middles are inside the ellipse filling `box`,
    rotated by `angle` about (cx, cy)."""
    x, y, w, h = box
    rx, ry = w / 2, h / 2
    mx, my = rotate_point(x + rx, y + ry, angle, cx, cy)
    c, s = cos_sin(angle)
    # A point (mx + u', my + d) is inside when, rotated back, (u / rx)^2 + (v / ry)^2 <= 1.
    qa = c * c / (rx * rx) + s * s / (ry * ry)
    reach = math.sqrt(max((rx * s) ** 2 + (ry * c) ** 2, 0))
    rows: Rows = {}
    for j in range(math.floor(my - reach) - 1, math.ceil(my + reach) + 1):
        d = j + 0.5 - my
        qb = 2 * d * c * s * (1 / (rx * rx) - 1 / (ry * ry))
        qc = d * d * (s * s / (rx * rx) + c * c / (ry * ry)) - 1
        disc = qb * qb - 4 * qa * qc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        lo, hi = (-qb - root) / (2 * qa), (-qb + root) / (2 * qa)
        a, b = math.ceil(mx + lo - 0.5 - 1e-9), math.floor(mx + hi - 0.5 + 1e-9)
        if a <= b:
            rows[j] = (a, b)
    return rows


def has(rows: Rows, x: int, y: int) -> bool:
    run = rows.get(y)
    return run is not None and run[0] <= x <= run[1]


def mask(rows: Rows) -> Set[Point]:
    return {(i, j) for j, (a, b) in rows.items() for i in range(a, b + 1)}


def rows_box(rows: Rows) -> Box:
    if not rows:
        return (0, 0, 0, 0)
    x0 = min(a for a, _b in rows.values())
    x1 = max(b for _a, b in rows.values())
    y0, y1 = min(rows), max(rows)
    return (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def edge(rows: Rows, corners: bool = False) -> List[Point]:
    """Its outermost pixels: those with a side (not a corner) on a pixel
    that is not in it. Along a slant they touch corner to corner, one
    pixel wide, with no doubled corners. With `corners`, also those with
    only a corner on one (each step's inward corner, for the outline
    zoomed in)."""
    reach = 1 if corners else 0
    out = []
    for j, (a, b) in rows.items():
        up, down = rows.get(j - 1), rows.get(j + 1)
        for i in range(a, b + 1):
            if i == a or i == b or up is None or not up[0] + reach <= i <= up[1] - reach \
                    or down is None or not down[0] + reach <= i <= down[1] - reach:
                out.append((i, j))
    return out
