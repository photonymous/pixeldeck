"""Rotating and mirroring, in pixel-area coordinates: pixel (i, j) covers the
square from (i, j) to (i + 1, j + 1), so its center is (i + 0.5, j + 0.5).

Angles are whole degrees, clockwise on screen (y grows downward). A mirror
(`flip`) reverses left and right and comes before the rotation. Here a
picture is rotated by sampling: each new pixel takes the color of the old
pixel under its center, so quarter rotations are exact and nothing is ever
blended. That is how a text object's pixels rotate by quarters, and a
picture's; a Hard text object rotated to any other angle uses RotSprite
(rotsprite.py), and a picture stretched and rotated to any other angle is
sampled once for both, blended if it is Linear (transform.py).
"""

from __future__ import annotations

import math
from typing import Callable, Iterable, Optional, Set, Tuple

from .geom import PointF, mask_box
from .surface import Image



def cos_sin(angle: int) -> Tuple[float, float]:
    """The cosine and sine of a whole angle, made exact where they can be:
    0, 1, a half (30°, 60°, ...), and at 45° the same number for both. A
    pixel center that falls exactly on the line between two pixels then
    falls the same way wherever the picture is worked out from, instead of
    by the last bit of a rounding (a picture's canvas grown must not
    change a pixel of it: doc/objects/rotatable.py)."""
    a = angle % 360
    exact = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}
    if a in exact:
        return exact[a]
    r = math.radians(a)
    return _tidy(math.cos(r)), _tidy(math.sin(r))


_ROOT_HALF = math.sqrt(0.5)


def _tidy(v: float) -> float:
    for exact in (0.5, _ROOT_HALF):
        if abs(abs(v) - exact) < 1e-12:
            return math.copysign(exact, v)
    return v


def rotate_point(x: float, y: float, angle: int, cx: float, cy: float, flip: bool = False) -> PointF:
    """(x, y) mirrored about the vertical line through cx (if `flip`), then
    rotated by `angle` about (cx, cy)."""
    dx, dy = x - cx, y - cy
    if flip:
        dx = -dx
    c, s = cos_sin(angle)
    return cx + dx * c - dy * s, cy + dx * s + dy * c


def rotate_index(px: int, py: int, angle: int, cx: float, cy: float, flip: bool = False) -> Tuple[int, int]:
    """A point given as a pixel index (a line's end, a polygon's corner),
    rotated as the pixel's center and rounded back to a pixel."""
    x, y = rotate_point(px + 0.5, py + 0.5, angle, cx, cy, flip)
    return math.floor(x), math.floor(y)


def rotated_box(box, angle: int, cx: float, cy: float, flip: bool = False) -> Tuple[int, int, int, int]:
    """The pixels a rotated box can cover: (x, y, w, h)."""
    x, y, w, h = box
    pts = [rotate_point(px, py, angle, cx, cy, flip) for px, py in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))]
    x0 = math.floor(min(p[0] for p in pts) + 1e-9)
    y0 = math.floor(min(p[1] for p in pts) + 1e-9)
    x1 = math.ceil(max(p[0] for p in pts) - 1e-9)
    y1 = math.ceil(max(p[1] for p in pts) - 1e-9)
    return x0, y0, x1 - x0, y1 - y0


def _source(i: int, j: int, c: float, s: float, cx: float, cy: float, flip: bool) -> Tuple[int, int]:
    """Return the source pixel that the rotated pixel (i, j) takes its
    color from. The center of the rotated pixel is rotated back by the
    angle whose cosine and sine are `c` and `s`, and then mirrored. A
    center that lands exactly on the line between two source pixels takes
    the pixel on the right of the line, or the pixel below the line."""
    dx, dy = i + 0.5 - cx, j + 0.5 - cy
    ux, uy = dx * c + dy * s, -dx * s + dy * c
    if flip:
        ux = -ux
    return math.floor(cx + ux), math.floor(cy + uy)


def quarter_pivot(cx: float, cy: float) -> PointF:
    """Return the point that a box rotates about in a quarter rotation,
    so that every pixel lands exactly on a pixel. The middle of the box is
    at (cx, cy).

    A quarter rotation maps the pixel grid onto itself only about a point
    whose two coordinates are both whole numbers or both halves. The
    middle of a box whose width plus height is even is such a point. The
    middle of a box whose width plus height is odd has one whole
    coordinate and one half coordinate. That box rotates about a point
    half a pixel from its middle instead. Two points with whole-number
    coordinates lie beside the middle, and the box rotates about the
    point whose coordinates add up to an even number.

    A box and each of its three quarter rotations about that point give
    the same point. Rotate right followed by Rotate left therefore
    returns the original box, and so do four rotations in one direction."""
    whole_x, whole_y = cx == math.floor(cx), cy == math.floor(cy)
    if whole_x == whole_y:
        return cx, cy
    if whole_x:
        n = math.floor(cy)
        return cx, float(n if (int(cx) + n) % 2 == 0 else n + 1)
    m = math.floor(cx)
    return float(m if (m + int(cy)) % 2 == 0 else m + 1), cy


def quarter_box(box, angle: int, cx: float, cy: float, flip: bool = False) -> Tuple[int, int, int, int]:
    """Return the box that holds the pixels of `box` after a rotation by a
    multiple of 90 degrees about (cx, cy). The result has exactly the
    width and the height of `box`, exchanged by one or three quarters.
    `rotated_box` rounds outward. That is correct for any other angle,
    but it gives one pixel too many here when the corners of the box
    rotate onto half pixels. The result agrees with `sample`: it holds
    exactly the pixels that `sample` fills."""
    x, y, w, h = box
    tx, ty, tw, th = rotated_box(box, angle, cx, cy, flip)
    if w <= 0 or h <= 0:
        return tx, ty, tw, th
    c, s = cos_sin(angle)
    quarter = angle % 180 == 90

    def taken(i: int, j: int, across: bool) -> bool:
        """Does column i (`across`) or row j of the rotated box take pixels from the box?"""
        sx, sy = _source(i, j, c, s, cx, cy, flip)
        if across != quarter:                     # a column of the rotated box takes its pixels from a column
            return x <= sx < x + w                # of the box, or from a row of the box after an odd quarter
        return y <= sy < y + h
    if tw > 1 and not taken(tx, ty, True):
        tx, tw = tx + 1, tw - 1
    if tw > 1 and not taken(tx + tw - 1, ty, True):
        tw -= 1
    if th > 1 and not taken(tx, ty, False):
        ty, th = ty + 1, th - 1
    if th > 1 and not taken(tx, ty + th - 1, False):
        th -= 1
    return tx, ty, tw, th


def placed_box(box, angle: int, cx: float, cy: float, flip: bool = False) -> Tuple[int, int, int, int]:
    """Return the box that holds the rotated pixels of `box`. The result
    is exact for a multiple of 90 degrees (`quarter_box`) and rounded
    outward for any other angle (`rotated_box`)."""
    return quarter_box(box, angle, cx, cy, flip) if angle % 90 == 0 else rotated_box(box, angle, cx, cy, flip)


def sample(box, angle: int, cx: float, cy: float, flip: bool,
           lookup: Callable[[int, int], Optional[object]]):
    """Every pixel of the rotated box whose center falls on a source pixel
    that `lookup` gives a value for: yields (x, y, value)."""
    tx, ty, tw, th = placed_box(box, angle, cx, cy, flip)
    c, s = cos_sin(angle)
    for j in range(ty, ty + th):
        for i in range(tx, tx + tw):
            v = lookup(*_source(i, j, c, s, cx, cy, flip))
            if v is not None:
                yield i, j, v


def rotate_mask(points: Iterable[Tuple[int, int]], angle: int, cx: float, cy: float,
              flip: bool = False) -> Set[Tuple[int, int]]:
    pts = set(points)
    if not pts:
        return set()
    if angle % 360 == 0 and not flip:
        return pts
    box = mask_box(pts)
    return {(x, y) for x, y, _v in sample(box, angle, cx, cy, flip,
                                          lambda x, y: True if (x, y) in pts else None)}


def rotate_image(img: Image, x: int, y: int, angle: int, cx: float, cy: float,
               flip: bool = False) -> Tuple[Image, int, int]:
    """The picture drawn at (x, y), rotated: (new picture, its x, its y).
    Pixels outside the old picture are clear."""
    if angle % 360 == 0 and not flip:
        return img, x, y
    box = (x, y, img.w, img.h)
    tx, ty, tw, th = placed_box(box, angle, cx, cy, flip)
    data = img.data
    w, h = img.w, img.h

    def lookup(px, py):
        i, j = px - x, py - y
        if 0 <= i < w and 0 <= j < h:
            o = 4 * (j * w + i)
            return data[o:o + 4]
        return None

    out = bytearray(4 * tw * th)
    for i, j, v in sample(box, angle, cx, cy, flip, lookup):
        o = 4 * ((j - ty) * tw + (i - tx))
        out[o:o + 4] = v
    return Image(tw, th, bytes(out)), tx, ty


def quarter_rotated(img: Image, quarters: int) -> Image:
    """An RGBA picture rotated by whole quarter rotations, clockwise (1, 2 or 3;
    negative is counterclockwise), pixel for pixel."""
    q = quarters % 4
    w, h, data = img.w, img.h, img.data
    if q == 0:
        return img
    nw, nh = (h, w) if q % 2 else (w, h)
    out = bytearray(4 * nw * nh)
    for j in range(h):
        for i in range(w):
            if q == 1:
                ni, nj = h - 1 - j, i
            elif q == 2:
                ni, nj = w - 1 - i, h - 1 - j
            else:
                ni, nj = j, w - 1 - i
            o, no = 4 * (j * w + i), 4 * (nj * nw + ni)
            out[no:no + 4] = data[o:o + 4]
    return Image(nw, nh, bytes(out))


def mirrored(img: Image, across: bool) -> Image:
    """An RGBA picture mirrored left to right (`across`) or top to bottom."""
    w, h, data = img.w, img.h, img.data
    rows = [data[4 * w * j:4 * w * (j + 1)] for j in range(h)]
    if not across:
        return Image(w, h, b"".join(reversed(rows)))
    out = []
    for row in rows:
        px = [row[4 * i:4 * i + 4] for i in range(w)]
        out.append(b"".join(reversed(px)))
    return Image(w, h, b"".join(out))
