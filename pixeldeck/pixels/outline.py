"""Object > Image > Draw outline: where the outline of a picture's pixels
goes, and drawing the outline.

An outline pixel is a fully transparent pixel that shares an edge with a
pixel that is not fully transparent. So the outline is one pixel wide, and
at a step its pixels touch only at their corners. An enclosed hole is
outlined only if at least one of its pixels stays transparent. Otherwise,
the hole is left as it is.

The outline can lie outside the picture, by one pixel on each side. A mask
here therefore covers the picture and a border of one pixel around it. It
has one byte for each pixel: 255 in the outline, 0 elsewhere.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence, Tuple

SOLID = bytes([0]) + bytes([255]) * 255      # bytes.translate: every alpha but 0 becomes 255
Sides = Tuple[int, int, int, int]


def outline_mask(w: int, h: int, rgba: bytes) -> bytes:
    """The outline of the w x h picture `rgba`, as a mask of w + 2 by h + 2
    bytes. The masks are handled as whole numbers, so that each step works
    on every pixel at once. The border is never part of the art, so no
    pixel is moved from the end of one row into the next."""
    wide, size = w + 2, (w + 2) * (h + 2)
    alpha = rgba[3::4].translate(SOLID)
    edge = bytes(wide)
    art = int.from_bytes(edge + b"".join(b"\0" + alpha[j * w:(j + 1) * w] + b"\0" for j in range(h)) + edge, "big")
    clear = int.from_bytes(b"\xff" * size, "big") ^ art

    def beside(mask: int) -> int:
        """The pixels that share an edge with a pixel of `mask`."""
        return mask << 8 | mask >> 8 | mask << 8 * wide | mask >> 8 * wide

    ring = beside(art) & clear
    # A transparent area keeps its outline if a pixel in it stays
    # transparent: `kept` grows from those pixels through the entire area.
    # The corners of the border are such pixels for the area outside the art.
    kept, grown = 0, clear & ~ring
    while grown != kept:
        kept = grown
        grown |= beside(grown) & clear
    return (ring & kept).to_bytes(size, "big")


@lru_cache(maxsize=4)
def outline_masks(w: int, h: int, blocks: Tuple[bytes, ...]) -> Tuple[Tuple[bytes, ...], Sides]:
    """The masks of a picture's frames, each w x h RGBA pixels, and how many
    pixels (0 or 1) the picture grows at its left, top, right and bottom to
    hold the outlines of all of them. Kept while the color is chosen."""
    masks = tuple(outline_mask(w, h, b) for b in blocks)
    wide = w + 2
    return masks, (int(any(any(m[0::wide]) for m in masks)), int(any(any(m[:wide]) for m in masks)),
                   int(any(any(m[wide - 1::wide]) for m in masks)), int(any(any(m[-wide:]) for m in masks)))


def outlined(w: int, h: int, blocks: Sequence[bytes], color) -> Tuple[Tuple[bytes, ...], Sides]:
    """A picture's frames with their outlines drawn in `color`, and how many
    pixels the picture grew at its left, top, right and bottom."""
    masks, sides = outline_masks(w, h, tuple(blocks))
    left, top, right, bottom = sides
    nw, nh = w + left + right, h + top + bottom
    paints = [bytes(255) + bytes([v]) for v in color]        # bytes.translate: 255 becomes the color's value
    out = []
    for block, mask in zip(blocks, masks):
        rows = range(1 - top, 1 - top + nh)
        mask = b"".join(mask[j * (w + 2) + 1 - left:j * (w + 2) + 1 - left + nw] for j in rows)
        before, after = bytes(4 * left), bytes(4 * right)
        data = bytearray(bytes(4 * nw * top) + b"".join(before + block[4 * w * j:4 * w * (j + 1)] + after
                                                        for j in range(h)) + bytes(4 * nw * bottom))
        ring = int.from_bytes(mask, "big")
        for n, paint in enumerate(paints):
            was = int.from_bytes(data[n::4], "big")
            data[n::4] = (was & ~ring | int.from_bytes(mask.translate(paint), "big")).to_bytes(nw * nh, "big")
        out.append(bytes(data))
    return tuple(out), sides
