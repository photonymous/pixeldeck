"""A picture distorted: drawn in four corners placed anywhere, as long as
they make a convex outline (Object > Transform > Distort).

The picture's own corners go to the four corners given, and every straight
line in the picture stays straight (a projective mapping). Each pixel of
the result is taken straight back to the picture's own pixels in one
sampling, as a stretched and rotated picture is (pixels/transform.py):

* Nearest: the picture's pixel under the new pixel's center.
* Linear, where the picture is shown at its own size or larger: between
  the four nearest pixel centers (bilinear), the outer edge one pixel soft.
* Linear, where the picture is shown smaller: the average of what the new
  pixel covers, taken at n x n points spread over it. A distorted picture
  is shown smaller in some places than in others, so each row of the
  result chooses for itself, and a row shown much smaller samples a copy
  of the picture that was averaged down first.

`AVERAGE` is for a photo that is not Linear: averaged where it is shown
smaller, and the pixel under the center everywhere else.
"""

from __future__ import annotations

import math
from typing import Callable, List, Optional, Sequence, Tuple

from .geom import PointF
from .resample import LINEAR, NEAREST, resample
from .surface import Image
from .transform import CLEAR, MOST_POINTS, _packed, _unpacked

AVERAGE = "average"
IDENTITY = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0)     # the corners of a picture that is not distorted
LEAST_CORNER = 0.5        # the smallest cross product at a corner, in pixels squared: below it, the outline
                          # is no longer convex enough to draw in


def corner_points(quad: Sequence[float]) -> List[PointF]:
    """Eight numbers as four points: top-left, top-right, bottom-right, bottom-left."""
    return [(quad[2 * i], quad[2 * i + 1]) for i in range(4)]


def convex(pts: Sequence[PointF], least: float = LEAST_CORNER, either: bool = True) -> bool:
    """Do the four points, in order, make a convex outline with no corner
    flatter or sharper than `least` allows? Either direction around the
    outline counts, so a mirrored picture is convex too. Without `either`,
    only the direction of a picture's own corners counts: top-left,
    top-right, bottom-right, bottom-left, as on its box."""
    crosses = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        crosses.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    return all(c >= least for c in crosses) or (either and all(c <= -least for c in crosses))


def from_square(pts: Sequence[PointF]) -> Optional[Callable[[float, float], Optional[PointF]]]:
    """The mapping that takes the unit square's corners (0, 0), (1, 0),
    (1, 1), (0, 1) to `pts`: a function of (s, t) that returns the point,
    or None for a point the mapping cannot reach. None if the points allow
    no such mapping."""
    m = _square_to(pts)
    if m is None:
        return None
    a, b, c, d, e, f, g, h = m

    def at(s: float, t: float) -> Optional[PointF]:
        w = g * s + h * t + 1.0
        if w <= 1e-9:
            return None
        return (a * s + b * t + c) / w, (d * s + e * t + f) / w
    return at


def _square_to(pts: Sequence[PointF]) -> Optional[Tuple[float, ...]]:
    """(a, b, c, d, e, f, g, h) of the mapping from the unit square to `pts`:
    x = (a s + b t + c) / (g s + h t + 1), y = (d s + e t + f) / (g s + h t + 1)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
    dx1, dx2, sx = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, sy = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    den = dx1 * dy2 - dx2 * dy1
    if abs(den) < 1e-12:
        return None
    g = (sx * dy2 - dx2 * sy) / den
    h = (dx1 * sy - sx * dy1) / den
    return (x1 - x0 + g * x1, x3 - x0 + h * x3, x0, y1 - y0 + g * y1, y3 - y0 + h * y3, y0, g, h)


def _back(pts: Sequence[PointF], sw: int, sh: int) -> Optional[Tuple[float, ...]]:
    """The mapping from a point of the result back to the picture's own
    pixels: u = (A x + B y + C) / (G x + H y + I), v = (D x + E y + F) / (the
    same), with G x + H y + I positive inside the outline."""
    m = _square_to(pts)
    if m is None:
        return None
    a, b, c, d, e, f, g, h = m
    A, B, C = e - f * h, c * h - b, b * f - c * e
    D, E, F = f * g - d, a - c * g, c * d - a * f
    G, H, I = d * h - e * g, b * g - a * h, a * e - b * d
    mx, my = sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4
    w = G * mx + H * my + I
    if abs(w) < 1e-12:
        return None
    k = 1.0 / w                                  # positive in the middle, and of a size that is easy on the sums
    return (A * sw * k, B * sw * k, C * sw * k, D * sh * k, E * sh * k, F * sh * k, G * k, H * k, I * k)


def box_of(pts: Sequence[PointF]) -> Tuple[int, int, int, int]:
    """The pixels the outline through `pts` can cover: (x, y, w, h)."""
    x0 = math.floor(min(p[0] for p in pts) + 1e-9)
    y0 = math.floor(min(p[1] for p in pts) + 1e-9)
    x1 = math.ceil(max(p[0] for p in pts) - 1e-9)
    y1 = math.ceil(max(p[1] for p in pts) - 1e-9)
    return x0, y0, max(1, x1 - x0), max(1, y1 - y0)


class _Sides:
    """The four sides of the outline, each as a distance: positive inside,
    in pixels. A row asks for the columns whose centers are at least a
    given distance inside every side."""

    def __init__(self, pts: Sequence[PointF]):
        area = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
        sign = 1.0 if area >= 0 else -1.0
        self.sides = []
        for i in range(4):
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % 4]
            dx, dy = bx - ax, by - ay
            n = math.hypot(dx, dy) or 1.0
            a, b = -dy * sign / n, dx * sign / n
            self.sides.append((a, b, -(a * ax + b * ay)))

    def span(self, y: float, inside: float, width: int) -> Tuple[int, int]:
        """The columns (first, end) of the row whose centers are at height
        `y` that lie `inside` pixels or more within every side (a negative
        number reaches outside the outline)."""
        lo, hi = -1e18, 1e18
        for a, b, c in self.sides:
            rest = inside - b * y - c
            if abs(a) < 1e-12:
                if rest > 0:
                    return 0, 0
            elif a > 0:
                lo = max(lo, rest / a)
            else:
                hi = min(hi, rest / a)
        if hi < lo:
            return 0, 0
        i0, i1 = max(0, math.ceil(lo - 0.5)), min(width, math.floor(hi - 0.5) + 1)
        return (i0, i1) if i0 < i1 else (0, 0)

    def cover(self, x: float, y: float) -> float:
        """How much of the pixel whose center is (x, y) lies inside, from 0
        to 1: an edge that is one pixel soft."""
        part = 1.0
        for a, b, c in self.sides:
            d = a * x + b * y + c + 0.5
            if d <= 0:
                return 0.0
            if d < 1:
                part *= d
        return part


def distorted(img: Image, corners: Sequence[PointF], mode: str = NEAREST) -> Tuple[Image, int, int]:
    """`img` drawn with its corners (top-left, top-right, bottom-right,
    bottom-left) at `corners`, which are points of the slide between
    pixels: (its pixels, their x, their y). Nothing is drawn if the
    corners allow no mapping: corners that are not convex, or so nearly in
    a line that the sums fail."""
    tx, ty, tw, th = box_of(corners)
    pts = [(x - tx, y - ty) for x, y in corners]
    m = _back(pts, img.w, img.h)
    if m is None or not convex(pts, 1e-9):
        return Image(tw, th, CLEAR * (tw * th)), tx, ty
    sides = _Sides(pts)
    try:
        if mode == NEAREST:
            px = _pixels(img)
            rows = [_nearest_row(img, px, m, sides, j, tw) for j in range(th)]
        else:
            rows = _blended(img, m, sides, tw, th, mode)
    except (ArithmeticError, ValueError, IndexError):
        return Image(tw, th, CLEAR * (tw * th)), tx, ty
    return Image(tw, th, b"".join(rows)), tx, ty


def _pixels(img: Image) -> List[bytes]:
    """The picture's pixels, each as four bytes."""
    data = img.data
    return [data[o:o + 4] for o in range(0, len(data), 4)]


def _nearest_row(img: Image, px: List[bytes], m, sides: _Sides, j: int, tw: int) -> bytes:
    """Row j: each pixel the picture's pixel under its center."""
    A, B, C, D, E, F, G, H, I = m
    sw, last_x, last_y = img.w, img.w - 1, img.h - 1
    y = j + 0.5
    i0, i1 = sides.span(y, 0.0, tw)
    if i0 == i1:
        return CLEAR * tw
    x = i0 + 0.5
    un, vn, wn = A * x + B * y + C, D * x + E * y + F, G * x + H * y + I
    row = []
    add = row.append
    for _i in range(i0, i1):
        if wn > 1e-12:
            u, v = int(un / wn), int(vn / wn)
            add(px[(last_y if v > last_y else v if v > 0 else 0) * sw + (last_x if u > last_x else u if u > 0 else 0)])
        else:
            add(CLEAR)
        un += A
        vn += D
        wn += G
    return CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1)


_MOST_SHRINK = 1e6        # no picture is shown smaller than this: a limit for corners that are almost in a line


def _shrink(m, x: float, y: float) -> float:
    """How many of the picture's pixels go to one pixel of the result at
    (x, y), along the side where that is most."""
    A, B, C, D, E, F, G, H, I = m
    w = G * x + H * y + I
    if w <= 1e-12:
        return float(MOST_POINTS)
    u, v = (A * x + B * y + C) / w, (D * x + E * y + F) / w
    most = max(math.hypot((A - u * G) / w, (D - v * G) / w), math.hypot((B - u * H) / w, (E - v * H) / w))
    return min(most, _MOST_SHRINK)


def _blended(img: Image, m, sides: _Sides, tw: int, th: int, mode: str) -> List[bytes]:
    """Every row of a Linear picture (or of an `AVERAGE` one): each row
    blended as its own size asks."""
    levels = {1: (_packed(img), img.w, img.h)}       # the picture, and copies averaged down by 2, 4, ...
    plain = _pixels(img) if mode == AVERAGE else None
    out = []
    for j in range(th):
        y = j + 0.5
        i0, i1 = sides.span(y, -0.75, tw)
        if i0 == i1:
            out.append(CLEAR * tw)
            continue
        k = max(_shrink(m, i0 + 0.5, y), _shrink(m, i1 - 0.5, y))
        if k <= 1.0005:
            if plain is not None:
                out.append(_nearest_row(img, plain, m, sides, j, tw))
            else:
                out.append(_between_row(levels[1], m, sides, j, tw))
            continue
        f = 1
        while k / f > MOST_POINTS / 2 and min(img.w, img.h) >= 4 * f:
            f *= 2
        if f not in levels:
            small = resample(img, max(1, round(img.w / f)), max(1, round(img.h / f)), LINEAR)
            levels[f] = (_packed(small), small.w, small.h)
        _px, lw, lh = levels[f]
        n = min(MOST_POINTS, max(3, math.ceil(2 * k * lw / img.w)))
        out.append(_averaged_row(levels[f], img.size, m, sides, j, tw, n))
    return out


def _between_row(level, m, sides: _Sides, j: int, tw: int) -> bytes:
    """Row j: each pixel between the four pixel centers nearest its own
    (weights in 256ths); a pixel at the edge as transparent as the part of
    it that lies outside the outline."""
    px, sw, sh = level
    A, B, C, D, E, F, G, H, I = m
    last_x, last_y = sw - 1, sh - 1
    full = 1 << 16
    y = j + 0.5
    i0, i1 = sides.span(y, -0.5, tw)
    if i0 == i1:
        return CLEAR * tw
    c0, c1 = sides.span(y, 0.5, tw)               # these lie wholly inside
    x = i0 + 0.5
    un, vn, wn = A * x + B * y + C, D * x + E * y + F, G * x + H * y + I
    row = []
    add = row.append
    for i in range(i0, i1):
        inside = 256
        if not c0 <= i < c1:
            inside = int(256 * sides.cover(i + 0.5, y) + 0.5)
        if inside and wn > 1e-12:
            u, v = un / wn - 0.5, vn / wn - 0.5
            u = 0.0 if u < 0 else last_x if u > last_x else u
            v = 0.0 if v < 0 else last_y if v > last_y else v
            iu, iv = int(u), int(v)
            wu, wv = int((u - iu) * 256 + 0.5), int((v - iv) * 256 + 0.5)
            o = iv * sw + iu
            below = o + sw if wv else o
            if wu:
                acc = ((px[o] * (256 - wu) + px[o + 1] * wu) * (256 - wv)
                       + (px[below] * (256 - wu) + px[below + 1] * wu) * wv)
            else:
                acc = (px[o] * (256 - wv) + px[below] * wv) << 8
            add(_unpacked(acc, full) if inside == 256 else _unpacked(acc * inside, full << 8))
        else:
            add(CLEAR)
        un += A
        vn += D
        wn += G
    return CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1)


def _averaged_row(level, own: Tuple[int, int], m, sides: _Sides, j: int, tw: int, n: int) -> bytes:
    """Row j: each pixel the average of the picture's pixels under n x n
    points spread evenly over it; a point outside the picture is clear."""
    px, sw, sh = level
    ru, rv = sw / own[0], sh / own[1]            # the copy's pixels to one of the picture's own
    A, B, C, D, E, F, G, H, I = m
    A, B, C, D, E, F = A * ru, B * ru, C * ru, D * rv, E * rv, F * rv
    y = j + 0.5
    i0, i1 = sides.span(y, -0.75, tw)
    if i0 == i1:
        return CLEAR * tw
    c0, c1 = sides.span(y, 0.75, tw)             # every point of these is inside
    first = 0.5 / n
    bases = [(B * (j + (q + 0.5) / n) + C, E * (j + (q + 0.5) / n) + F, H * (j + (q + 0.5) / n) + I) for q in range(n)]
    sa, sd, sg = A / n, D / n, G / n
    across = range(n)
    total = n * n
    row = []
    add = row.append
    for i in range(i0, i1):
        x = i + first
        ax, dx, gx = A * x, D * x, G * x
        acc = 0
        inside = c0 <= i < c1
        if inside:
            try:
                for bu, bv, bw in bases:
                    un, vn, wn = ax + bu, dx + bv, gx + bw
                    for _p in across:
                        acc += px[int(vn / wn) * sw + int(un / wn)]
                        un += sa
                        vn += sd
                        wn += sg
            except (IndexError, ZeroDivisionError, OverflowError, ValueError):
                # Corners almost in a line: the sums are too rough to say that every point is inside.
                acc, inside = 0, False
        if not inside:
            for bu, bv, bw in bases:
                un, vn, wn = ax + bu, dx + bv, gx + bw
                for _p in across:
                    if wn > 1e-12:
                        u, v = un / wn, vn / wn
                        if 0 <= u < sw and 0 <= v < sh:
                            acc += px[int(v) * sw + int(u)]
                    un += sa
                    vn += sd
                    wn += sg
        add(_unpacked(acc, total) if acc else CLEAR)
    return CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1)
