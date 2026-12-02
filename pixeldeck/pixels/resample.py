"""Resizing a picture: nearest (blocky, every pixel a source pixel) or linear.

Linear, made smaller, averages the source pixels each new pixel covers, each
weighted by how much of it is covered. Made bigger, it interpolates between
the two nearest source pixels across and down (bilinear), pixel centers on
pixel centers. Both work on colors weighted by their alpha, so a clear
pixel gives no color to its neighbors, only see-through.

Where each new pixel's center falls is worked out exactly, in whole numbers
and fractions, never by a rounding: nearest takes the source pixel under
the center (one exactly on the line between two takes the second). So a
picture grown by whole pixels of its own, or placed a fraction of a pixel
over, samples every pixel it had exactly as before (doc/objects/rotatable.py).
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import List, Tuple

from .surface import Image

NEAREST, LINEAR = "nearest", "linear"
MODES = (NEAREST, LINEAR)

Taps = List[List[Tuple[int, float]]]
HALF = Fraction(1, 2)


def taps(src: int, dst: int, mode: str) -> Taps:
    """For each of `dst` pixels along one axis, the source pixels that make
    it: (index, weight), the weights adding up to 1."""
    return taps_at(src, 0, dst, mode)[1]


def taps_at(src: int, at, size, mode: str) -> Tuple[int, Taps]:
    """Along one axis, `src` pixels shown over `size` pixels from `at` (each
    may be a fraction): (the first pixel drawn, and for each pixel drawn
    the source pixels that make it, (index, weight)). A pixel is drawn
    when its center lies within."""
    at, size = Fraction(at), Fraction(size)
    first, end = math.ceil(at - HALF), math.ceil(at + size - HALF)
    scale = src / size                               # source pixels to one drawn
    out: Taps = []
    for x in range(first, end):
        if mode == NEAREST or size == src:
            out.append([(min(src - 1, math.floor((x + HALF - at) * scale)), 1.0)])
        elif size < src:                             # each covers `scale` source pixels
            a, b = (x - at) * scale, (x + 1 - at) * scale
            row = []
            for k in range(max(0, math.floor(a)), min(src, math.ceil(b))):
                cover = min(b, k + 1) - max(a, k)
                if cover > 0:
                    row.append((k, float(cover / scale)))
            out.append(row)
        else:                                        # between the two nearest centers
            u = min(max((x + HALF - at) * scale - HALF, Fraction(0)), Fraction(src - 1))
            k = math.floor(u)
            t = u - k
            out.append([(k, 1.0)] if t == 0 or k + 1 >= src else [(k, float(1 - t)), (k + 1, float(t))])
    return first, out


def whole_blocks(size: int, n: int) -> Tuple[int, int, int]:
    """Along one axis of `size` pixels made 1/n: (blocks, first pixel, block
    size). Every block is exactly n pixels; the size % n left over, fewer
    than one block, is dropped, split between the two ends. An axis shorter
    than n is one block of all of it."""
    if size < n:
        return 1, 0, size
    count = size // n
    return count, (size - count * n) // 2, n


def reduced(img: Image, n: int) -> Image:
    """`img` made 1/n of its size by whole blocks: each pixel exactly the
    average of the n x n it stands for (whole_blocks), alpha-weighted."""
    (w, x0, bw), (h, y0, bh) = whole_blocks(img.w, n), whole_blocks(img.h, n)
    cw, ch = w * bw, h * bh
    if (cw, ch) != img.size:
        rows = [img.data[4 * ((y0 + j) * img.w + x0):4 * ((y0 + j) * img.w + x0 + cw)] for j in range(ch)]
        img = Image(cw, ch, b"".join(rows))
    return resample(img, w, h, LINEAR)


def resample(img: Image, w: int, h: int, mode: str = NEAREST) -> Image:
    """`img` at w x h."""
    if (w, h) == (img.w, img.h):
        return img
    if mode != LINEAR:
        return img.resize(w, h)
    return _weighed(img, taps(img.w, w, mode), taps(img.h, h, mode))


def resample_at(img: Image, x, y, w, h, mode: str = NEAREST) -> Tuple[Image, int, int]:
    """`img` shown in the box (x, y, w, h), any of which may be a fraction:
    (its pixels, the pixel their top-left is on). With whole numbers it is
    `resample`, moved."""
    x0, xs = taps_at(img.w, x, w, mode)
    y0, ys = taps_at(img.h, y, h, mode)
    if not xs or not ys:
        return Image(1, 1, bytes(4)), x0, y0
    if mode != LINEAR:
        cols = [t[0][0] for t in xs]
        data, sw = img.data, img.w
        rows = []
        for t in ys:
            base = 4 * t[0][0] * sw
            rows.append(b"".join(data[base + 4 * c:base + 4 * c + 4] for c in cols))
        return Image(len(cols), len(ys), b"".join(rows)), x0, y0
    return _weighed(img, xs, ys), x0, y0


def _weighed(img: Image, xs: Taps, ys: Taps) -> Image:
    """Each new pixel the weighed sum its taps say, across and then down."""
    w, h = len(xs), len(ys)
    src, sw = img.data, img.w
    # Across: each source row to w pixels, alpha-weighted (r*a, g*a, b*a, a).
    rows = []
    for j in range(img.h):
        base = 4 * j * sw
        pre = []
        for i in range(sw):
            o = base + 4 * i
            a = src[o + 3]
            pre.append((src[o] * a, src[o + 1] * a, src[o + 2] * a, a))
        row = []
        for tap in xs:
            r = g = b = a = 0.0
            for k, wt in tap:
                p = pre[k]
                r += p[0] * wt
                g += p[1] * wt
                b += p[2] * wt
                a += p[3] * wt
            row.append((r, g, b, a))
        rows.append(row)
    # Down: the rows to h, then back to plain colors.
    out = bytearray(4 * w * h)
    o = 0
    for tap in ys:
        for i in range(w):
            r = g = b = a = 0.0
            for k, wt in tap:
                p = rows[k][i]
                r += p[0] * wt
                g += p[1] * wt
                b += p[2] * wt
                a += p[3] * wt
            if a >= 0.5:
                out[o] = min(255, round(r / a))
                out[o + 1] = min(255, round(g / a))
                out[o + 2] = min(255, round(b / a))
                out[o + 3] = min(255, round(a))
            o += 4
    return Image(w, h, bytes(out))
