"""A picture placed: stretched to a box, mirrored and rotated about the box's
middle, in one sampling (specification, section 5.5).

Each pixel of the rotated box is taken straight back to the picture's own
pixels: rotated back, mirrored back and unstretched in one step. Nothing is
resized first and then sampled a second time.

* Nearest: the picture's pixel under the new pixel's center. Every pixel
  is one of the picture's own, whole or clear.
* Linear, no side shown smaller than the picture's own: between the four
  nearest pixel centers (bilinear), as an upright picture is made bigger.
* Linear, a side shown smaller: the average of what the new pixel covers,
  the picture's pixels being squares of color, as an upright picture is
  made smaller. It is taken at n x n points spread over the new pixel, n
  growing with how much smaller the picture is shown, so that no pixel of
  the picture is passed over.

Linear blends colors weighted by their alpha, and its outer edge is one
pixel soft: an edge pixel is as see-through as it lies outside the picture.

Upright or at a quarter rotation nothing of this is needed: the picture is
resized (pixels/resample.py) and its pixels are moved, exactly.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .resample import LINEAR, NEAREST, resample, resample_at
from .rotate import cos_sin, rotate_image, rotated_box
from .surface import Image

FIELD = 48                     # the bits a channel has in a packed pixel: room for every sum below
_MASK = (1 << FIELD) - 1
CLEAR = bytes(4)
MOST_POINTS = 8                # across a pixel, of a picture shown smaller


def transformed(img: Image, w: int, h: int, angle: int, flip: bool = False,
                mode: str = NEAREST) -> Tuple[Image, int, int]:
    """`img` shown in a box w x h whose top-left is at (0, 0), mirrored left
    to right (`flip`) and then rotated by `angle` about the box's middle:
    (its pixels, their x, their y)."""
    if angle % 90 == 0:
        if (w, h) != img.size:
            img = resample(img, w, h, mode)
        return rotate_image(img, 0, 0, angle, w / 2, h / 2, flip)
    return _sampled(img, Back(w, h, angle, flip), mode)


def transformed_about(img: Image, ox: float, oy: float, w: float, h: float, px: float, py: float,
                      angle: int, flip: bool = False, mode: str = NEAREST) -> Tuple[Image, int, int]:
    """`img` shown in the box (ox, oy, w, h) of the slide, mirrored left to
    right and then rotated by `angle` about (px, py), which need not be the
    box's middle, and none of which need be whole: (its pixels, their x,
    their y), on the slide. A grown picture is drawn so (its walls moved,
    its pixels did not: doc/objects/rotatable.py). With the box's middle
    for (px, py) and whole numbers it is `transformed`, moved."""
    if angle % 90 == 0:                    # resized exactly where it lies, then its pixels moved
        up, x0, y0 = resample_at(img, ox, oy, w, h, mode)
        out, tx, ty = rotate_image(up, 0, 0, angle, px - x0, py - y0, flip)
        return out, x0 + tx, y0 + ty
    ax, ay = math.floor(ox), math.floor(oy)
    f = float
    out, tx, ty = _sampled(img, Back(f(w), f(h), angle, flip, f(px - ox), f(py - oy), f(ox - ax), f(oy - ay)), mode)
    return out, ax + tx, ay + ty


def _sampled(img: Image, back: "Back", mode: str) -> Tuple[Image, int, int]:
    """Every pixel of the rotated box sampled back from `img`."""
    w, h = back.w, back.h
    if mode != LINEAR:
        rows = _nearest(img, back)
    elif w < img.w or h < img.h:
        rows = _averaged(resample(img, *within_reach(img.size, w, h), LINEAR), back)      # exactly: the area average
    else:
        rows = _between(img, back)
    tx, ty, tw, th = back.box
    return Image(tw, th, b"".join(rows)), tx, ty


OPAQUE_MASK = bytes([0] + [255] * 255)    # an alpha value of 0 stays 0, and every other value becomes 255


def cleared(img: Image) -> Image:
    """`img` with no color left in its transparent pixels. Every transparent
    pixel becomes (0, 0, 0, 0), so transparent pixels of different colors
    count as one. The result is `img` itself when no pixel is transparent."""
    data = img.data
    alpha = data[3::4]
    if 0 not in alpha:
        return img
    mask = bytearray(len(data))
    alpha = alpha.translate(OPAQUE_MASK)
    for ch in range(4):
        mask[ch::4] = alpha
    kept = int.from_bytes(data, "little") & int.from_bytes(mask, "little")
    return Image(img.w, img.h, kept.to_bytes(len(data), "little"))


class Back:
    """The way back from the pixels of a rotated box to the box upright.

    The pixel at column i of row j of the rotated box has its center at
    (cx + (across[i] + a), cy + (down[i] + b)) in the upright box, (a, b)
    being `rows[j]`. (The sums are the ones `rotate.sample` makes, in its
    order, so a pixel center that falls on the line between two pixels
    falls the same way here as there.)

    The box rotates about its middle, or about (cx, cy) given from its
    top-left; and its top-left is at (fx, fy) of the pixels it is drawn on,
    a fraction of a pixel from (0, 0) if it is not on a whole pixel."""

    def __init__(self, w: float, h: float, angle: int, flip: bool, cx: Optional[float] = None,
                 cy: Optional[float] = None, fx: float = 0, fy: float = 0):
        self.w, self.h = w, h
        self.cx, self.cy = cx, cy = (w / 2 if cx is None else cx), (h / 2 if cy is None else cy)
        gx, gy = fx + cx, fy + cy                   # the point it rotates about, on the pixels drawn on
        self.box = tx, ty, tw, th = rotated_box((fx, fy, w, h), angle, gx, gy, flip)
        self.c, self.s = c, s = cos_sin(angle)
        self.sign = sign = -1 if flip else 1
        xs = [i + 0.5 - gx for i in range(tx, tx + tw)]
        self.across = [sign * (dx * c) for dx in xs]
        self.down = [-dx * s for dx in xs]
        self.rows = [(sign * (dy * s), dy * c) for dy in (j + 0.5 - gy for j in range(ty, ty + th))]

    def span(self, a: float, b: float, margin: float) -> Tuple[int, int]:
        """The columns of a row that can lie within `margin` of the upright
        box: (first, end), with a column to spare at each end."""
        tw = self.box[2]
        x0, y0 = self.cx + (self.across[0] + a), self.cy + (self.down[0] + b)
        lo, hi = 0.0, float(tw)
        for at, step, size in ((x0, self.sign * self.c, self.w), (y0, -self.s, self.h)):
            if abs(step) < 1e-12:
                if not -margin <= at < size + margin:
                    return 0, 0
                continue
            t0, t1 = (-margin - at) / step, (size + margin - at) / step
            if t0 > t1:
                t0, t1 = t1, t0
            lo, hi = max(lo, t0), min(hi, t1)
        if hi < lo:
            return 0, 0
        return max(0, math.floor(lo) - 1), min(tw, math.ceil(hi) + 2)

    def offset(self, px: float, py: float) -> Tuple[float, float]:
        """How far in the upright box a step of (px, py) in the rotated box goes."""
        return self.sign * (px * self.c + py * self.s), -px * self.s + py * self.c

    def points(self, kx: float, ky: float):
        """n x n points spread evenly over a pixel of the rotated box, for a
        picture that has kx pixels across and ky down to each pixel of the
        upright box: twice as many across as it has pixels to one shown, 3
        at least and MOST_POINTS at most. (Each point from the pixel's
        center, in the picture's pixels; how far inside the picture a
        center must be, across and down, for every point to be on it; how
        far outside the upright box a center can be and a point still on it.)"""
        n = min(MOST_POINTS, max(3, math.ceil(2 * max(kx, ky))))
        steps = [(p + 0.5) / n - 0.5 for p in range(n)]
        points = []
        for py in steps:
            for qx in steps:
                ox, oy = self.offset(qx, py)
                points.append((ox * kx, oy * ky))
        reach_x = max(abs(ou) for ou, _ov in points) + 1e-6
        reach_y = max(abs(ov) for _ou, ov in points) + 1e-6
        margin = max(abs(o) for xy in (self.offset(-0.5, -0.5), self.offset(0.5, -0.5)) for o in xy)
        return points, reach_x, reach_y, margin

def _nearest(img: Image, back: Back) -> List[bytes]:
    """Each pixel the picture's pixel under its center."""
    w, h, cx, cy = back.w, back.h, back.cx, back.cy
    sw, sh, data = img.w, img.h, img.data
    px = [data[o:o + 4] for o in range(0, len(data), 4)]
    own = (w, h) == (sw, sh)
    across, down = back.across, back.down
    tw = back.box[2]
    out = []
    for a, b in back.rows:
        i0, i1 = back.span(a, b, 0.0)
        row = []
        add = row.append
        for i in range(i0, i1):
            x, y = cx + (across[i] + a), cy + (down[i] + b)
            if 0 <= x < w and 0 <= y < h:
                add(px[int(y) * sw + int(x)] if own else px[int(y * sh / h) * sw + int(x * sw / w)])
            else:
                add(CLEAR)
        out.append(CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1))
    return out


def _packed(img: Image) -> List[int]:
    """Each pixel as one number: r*a, g*a, b*a and a, FIELD bits apart, so
    that weighted sums of pixels are sums of numbers."""
    d = img.data
    out = []
    for o in range(0, len(d), 4):
        a = d[o + 3]
        out.append(d[o] * a | (d[o + 1] * a) << FIELD | (d[o + 2] * a) << 2 * FIELD | a << 3 * FIELD)
    return out


def _unpacked(acc: int, total: int) -> bytes:
    """A sum of packed pixels whose weights add up to `total`, as a pixel."""
    a = acc >> 3 * FIELD
    if 2 * a < total:                     # under half a step of alpha: clear
        return CLEAR
    half = a >> 1
    return bytes((((acc & _MASK) + half) // a, (((acc >> FIELD) & _MASK) + half) // a,
                  (((acc >> 2 * FIELD) & _MASK) + half) // a, min(255, (a + (total >> 1)) // total)))


def _between(img: Image, back: Back) -> List[bytes]:
    """Each pixel between the four pixel centers nearest its own (weights in
    256ths); a pixel at the edge as see-through as it lies outside the box."""
    w, h, cx, cy = back.w, back.h, back.cx, back.cy
    sw, sh = img.w, img.h
    px = _packed(img)
    across, down = back.across, back.down
    tw = back.box[2]
    last_x, last_y = sw - 1, sh - 1
    full = 1 << 16
    out = []
    for a, b in back.rows:
        i0, i1 = back.span(a, b, 0.5)
        row = []
        add = row.append
        for i in range(i0, i1):
            x, y = cx + (across[i] + a), cy + (down[i] + b)
            inside = 256
            ex, ey = min(x, w - x) + 0.5, min(y, h - y) + 0.5
            if ex < 1 or ey < 1:
                if ex <= 0 or ey <= 0:
                    add(CLEAR)
                    continue
                inside = int(256 * min(ex, 1.0) * min(ey, 1.0) + 0.5)
            u, v = x * sw / w - 0.5, y * sh / h - 0.5
            u = 0.0 if u < 0 else last_x if u > last_x else u
            v = 0.0 if v < 0 else last_y if v > last_y else v
            iu, iv = int(u), int(v)
            wu, wv = int((u - iu) * 256 + 0.5), int((v - iv) * 256 + 0.5)
            o = iv * sw + iu
            below = o + sw if wv else o          # a weight of nothing never reaches past the last row
            if wu:
                acc = ((px[o] * (256 - wu) + px[o + 1] * wu) * (256 - wv)
                       + (px[below] * (256 - wu) + px[below + 1] * wu) * wv)
            else:
                acc = (px[o] * (256 - wv) + px[below] * wv) << 8
            add(_unpacked(acc, full) if inside == 256 else _unpacked(acc * inside, full << 8))
        out.append(CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1))
    return out


def within_reach(size: Tuple[int, int], w: int, h: int) -> Tuple[int, int]:
    """A picture shown at under a quarter of its size is first made smaller
    by a whole number, so that MOST_POINTS points across a pixel still pass
    over none of its pixels: the size to make it."""
    fx = max(1, math.ceil(size[0] / (w * MOST_POINTS / 2)))
    fy = max(1, math.ceil(size[1] / (h * MOST_POINTS / 2)))
    return max(1, round(size[0] / fx)), max(1, round(size[1] / fy))


def _averaged(img: Image, back: Back) -> List[bytes]:
    """Each pixel the average of the picture's pixels under n x n points
    spread evenly over it; a point outside the picture is clear."""
    w, h, cx, cy = back.w, back.h, back.cx, back.cy
    sw, sh = img.w, img.h
    kx, ky = sw / w, sh / h                # the picture's pixels to one of the box's
    px = _packed(img)
    points, reach_x, reach_y, margin = back.points(kx, ky)
    across, down = back.across, back.down
    tw = back.box[2]
    total = len(points)
    out = []
    for a, b in back.rows:
        i0, i1 = back.span(a, b, margin)
        row = []
        add = row.append
        for i in range(i0, i1):
            u, v = (cx + (across[i] + a)) * kx, (cy + (down[i] + b)) * ky
            acc = 0
            if reach_x <= u < sw - reach_x and reach_y <= v < sh - reach_y:
                for ou, ov in points:
                    acc += px[int(v + ov) * sw + int(u + ou)]
            else:
                for ou, ov in points:
                    pu, pv = u + ou, v + ov
                    if 0 <= pu < sw and 0 <= pv < sh:
                        acc += px[int(pv) * sw + int(pu)]
            add(_unpacked(acc, total) if acc else CLEAR)
        out.append(CLEAR * i0 + b"".join(row) + CLEAR * (tw - i1))
    return out
