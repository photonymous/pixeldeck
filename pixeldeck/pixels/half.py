"""Pictures at half size, for the 50% view (the slide and what is around it,
editor/view.py): the one place where the slide being edited is shown smaller.

Every half-size pixel stands for a block of four slide pixels: the even
column and row it starts at, and the next. Of those four the *most opaque*
one shows, the first of them in reading order where they tie. Nothing is
blended here (previews in the dialogs average; this is the editing view). So:

* a thin line, a single pixel, the tip of a letter never vanish: wherever
  an object has a pixel, its half-size picture has one;
* inside what is filled, the top-left pixel of each block shows: a dither
  of two colors shows as one of them.

It is worked out for each object on its own, from the object's own drawing,
and the half-size pictures are then laid over each other in stacking order
(doc/render.py, `render_around`): a line lying over a filled shape is still
all there. (Averaging the four would make a one-pixel line faint, and
taking one pixel of the four whichever it was would make it vanish.)

Blocks are aligned to the slide's even pixels, whatever the picture's own
place, so that an object moved by two slide pixels looks the same one
half-size pixel on, and nothing shimmers as it is dragged.
"""

from __future__ import annotations

from typing import Tuple

from .surface import Image, Surface


def half_image(img: Image, ox: int, oy: int) -> Tuple[Image, int, int]:
    """`img`, whose top-left pixel is slide pixel (ox, oy), at half size:
    (the picture, the half-size pixel its top-left is). Half-size pixel
    (hx, hy) stands for slide pixels (2hx, 2hy) to (2hx + 1, 2hy + 1)."""
    hx0, hy0 = ox >> 1, oy >> 1
    hw, hh = ((ox + img.w + 1) >> 1) - hx0, ((oy + img.h + 1) >> 1) - hy0
    if img.w <= 0 or img.h <= 0:
        return Image(0, 0), hx0, hy0
    left = bytes(4 * (ox & 1))                               # see-through, to bring each row to an even start
    right = bytes(4 * (2 * hw - img.w - (ox & 1)))
    blank = bytes(8 * hw)
    data, stride = img.data, 4 * img.w
    out = bytearray(4 * hw * hh)

    def row(y: int) -> bytes:                                # slide row y of the picture, 2 * hw pixels wide
        j = y - oy
        return left + data[j * stride:(j + 1) * stride] + right if 0 <= j < img.h else blank

    for n in range(hh):
        top, low = row(2 * (hy0 + n)), row(2 * (hy0 + n) + 1)
        o = 4 * hw * n
        line = bytearray(4 * hw)
        line[0::4], line[1::4], line[2::4] = top[0::8], top[1::8], top[2::8]
        a0, a1, a2, a3 = top[3::8], top[7::8], low[3::8], low[7::8]
        line[3::4] = a0
        if not (a0.count(255) == hw or a0 == a1 == a2 == a3):   # else the top-left of each block is as opaque as any
            for i in range(hw):
                best, src, at = a0[i], top, 8 * i
                if a1[i] > best:
                    best, at = a1[i], 8 * i + 4
                if a2[i] > best:
                    best, src, at = a2[i], low, 8 * i
                if a3[i] > best:
                    src, at = low, 8 * i + 4
                if src is not top or at != 8 * i:
                    line[4 * i:4 * i + 4] = src[at:at + 4]
        out[o:o + 4 * hw] = line
    return Image(hw, hh, bytes(out)), hx0, hy0


def half_surface(s: Surface) -> Surface:
    """A whole opaque picture (a slide's background) at half size: the
    top-left pixel of each block, by the same rule, every pixel being as
    opaque as the next. `s` is an even number of pixels each way."""
    w, h = s.w // 2, s.h // 2
    out = Surface(w, h)
    stride = 3 * s.w
    for y in range(h):
        line = s.buf[2 * y * stride:(2 * y + 1) * stride]
        o = 3 * w * y
        out.buf[o:o + 3 * w:3], out.buf[o + 1:o + 3 * w:3], out.buf[o + 2:o + 3 * w:3] = \
            line[0::6], line[1::6], line[2::6]
    return out
