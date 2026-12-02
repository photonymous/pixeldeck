"""Floodfill: every pixel that touches the one clicked, edge to edge, and
has its color, set to another color.

Fully see-through pixels count as one color whatever their hidden red,
green and blue, and filling with a fully see-through color clears. The
flood stops at the edges of the picture.
"""

from __future__ import annotations

from typing import Optional

from .surface import CLEAR


def area(w: int, h: int, rgba: bytes, x: int, y: int, wrap: bool = False,
         within: Optional[bytes] = None) -> bytearray:
    """The area at (x, y) of a `w` x `h` picture: w x h bytes, row by row,
    1 for every pixel that touches it edge to edge and has its color (fully
    see-through pixels one color, whatever their hidden red, green and
    blue). `wrap`: the picture is a tile, and the area goes on across each
    edge from the opposite one. `within`: w x h bytes, nonzero where the
    area may go; it stops at their edge as at a wall. Empty if (x, y) is
    off the picture or outside `within`."""
    mask = bytearray(w * h)
    if not (0 <= x < w and 0 <= y < h) or (within is not None and not within[y * w + x]):
        return mask
    o = 4 * (y * w + x)
    old = bytes(rgba[o:o + 4])
    if old[3] == 0:
        def free(i: int) -> bool:
            return not mask[i] and rgba[4 * i + 3] == 0
    else:
        def free(i: int) -> bool:
            return not mask[i] and rgba[4 * i:4 * i + 4] == old
    if wrap or within is not None:
        _by_pixel(w, h, mask, free, x, y, wrap, within)
        return mask
    stack = [(x, y)]
    while stack:
        cx, cy = stack.pop()
        row = cy * w
        if not free(row + cx):
            continue
        left = cx
        while left > 0 and free(row + left - 1):
            left -= 1
        right = cx
        while right < w - 1 and free(row + right + 1):
            right += 1
        mask[row + left:row + right + 1] = b"\x01" * (right - left + 1)
        for ny in (cy - 1, cy + 1):
            if 0 <= ny < h:
                nrow = ny * w
                inside = False
                for i in range(left, right + 1):
                    if free(nrow + i):
                        if not inside:
                            stack.append((i, ny))
                            inside = True
                    else:
                        inside = False
    return mask


def _by_pixel(w: int, h: int, mask: bytearray, free, x: int, y: int, wrap: bool,
              within: Optional[bytes]) -> None:
    """`area` pixel by pixel: on a tile (`wrap`), where a pixel on an edge
    touches the one on the opposite edge, and kept `within` some pixels."""
    seen = {(x, y)}
    stack = [(x, y)]
    while stack:
        cx, cy = stack.pop()
        if not free(cy * w + cx):
            continue
        mask[cy * w + cx] = 1
        if wrap:
            near = (((cx + 1) % w, cy), ((cx - 1) % w, cy), (cx, (cy + 1) % h), (cx, (cy - 1) % h))
        else:
            near = [(nx, ny) for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1))
                    if 0 <= nx < w and 0 <= ny < h]
        for nx, ny in near:
            if within is not None and not within[ny * w + nx]:
                continue
            if (nx, ny) not in seen:
                seen.add((nx, ny))
                stack.append((nx, ny))


def runs(mask, w: int, h: int):
    """(x, y, length) of each run of nonzero bytes in each row of a mask."""
    for y in range(h):
        row = mask[y * w:(y + 1) * w]
        start = row.find(1)
        while start != -1:
            end = row.find(0, start)
            end = w if end == -1 else end
            yield start, y, end - start
            start = row.find(1, end)


def flood(w: int, h: int, rgba: bytes, x: int, y: int, color, wrap: bool = False,
          within: Optional[bytes] = None) -> bytes:
    """The pixels of a `w` x `h` picture with the area at (x, y) (`area`)
    filled with `color`. The same bytes back if nothing changes."""
    if not (0 <= x < w and 0 <= y < h) or (within is not None and not within[y * w + x]):
        return rgba
    new = bytes(tuple(color)[:3]) + bytes((color[3] if len(color) > 3 else 255,))
    if new[3] == 0:
        new = CLEAR
    o = 4 * (y * w + x)
    old = bytes(rgba[o:o + 4])
    if old[3] == 0:
        old = CLEAR
    if old == new:
        return rgba
    mask = area(w, h, rgba, x, y, wrap, within)
    data = bytearray(rgba)
    if old == CLEAR:                       # see-through pixels all become alike first
        for i in range(3, len(data), 4):
            if data[i] == 0:
                data[i - 3:i + 1] = CLEAR
    for rx, ry, n in runs(mask, w, h):
        o = 4 * (ry * w + rx)
        data[o:o + 4 * n] = new * n
    return bytes(data)
