"""Replacing one color with another over a block of RGBA pixels."""

from __future__ import annotations

from typing import Tuple


def replaced(rgba: bytes, old, new) -> Tuple[bytes, int]:
    """(the pixels with every pixel of exactly the color `old` made `new`,
    how many there were). The very same bytes when there were none."""
    old, new = tuple(old), bytes(tuple(new))
    if old[3] == 0:
        idx = [o for o in range(0, len(rgba), 4) if rgba[o + 3] == 0]
    else:
        key = bytes(old)
        idx = []
        o = rgba.find(key)
        while o != -1:
            if o % 4 == 0:
                idx.append(o)
                o = rgba.find(key, o + 4)
            else:
                o = rgba.find(key, o + 1)
    if not idx:
        return rgba, 0
    out = bytearray(rgba)
    for o in idx:
        out[o:o + 4] = new
    return bytes(out), len(idx)
