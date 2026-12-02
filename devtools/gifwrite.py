"""A minimal GIF writer for test fixtures.

Not the program's own writer (pixels/gif.py, which compresses). Colors are kept exactly:
the palette is built from the frames' own colors, so a file written here
decodes back to the same pixels. Codes are written at a fixed width with a
clear code before the table can grow, which is valid LZW, only larger.
"""

from __future__ import annotations

import struct
from typing import List, Sequence, Tuple

RGBA = Tuple[int, int, int, int]


def write(w: int, h: int, frames: Sequence[Sequence[RGBA]], delay_ms: int = 100) -> bytes:
    """`frames`: each a row-major list of w*h RGBA tuples. Alpha 0 = transparent."""
    colors: List[Tuple[int, int, int]] = []
    seen = {}
    for f in frames:
        for c in f:
            if c[3] and c[:3] not in seen:
                seen[c[:3]] = len(colors)
                colors.append(c[:3])
    transparent = len(colors)
    bits = 1
    while (1 << bits) < transparent + 1:
        bits += 1
    bits = max(bits, 2)
    table = colors + [(0, 0, 0)] * ((1 << bits) - len(colors))
    out = bytearray(b"GIF89a")
    out += struct.pack("<HHBBB", w, h, 0x80 | (bits - 1), 0, 0)
    out += bytes(v for c in table for v in c)
    if len(frames) > 1:
        out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    for f in frames:
        out += b"\x21\xf9\x04" + struct.pack("<BHB", (2 << 2) | 1, delay_ms // 10, transparent) + b"\x00"
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0)
        indices = [seen[c[:3]] if c[3] else transparent for c in f]
        out += bytes([bits]) + _blocks(_lzw(indices, bits)) + b"\x00"
    out += b"\x3b"
    return bytes(out)


def _lzw(indices: List[int], min_code: int) -> bytes:
    clear, end = 1 << min_code, (1 << min_code) + 1
    size = min_code + 1
    limit = clear - 2                # codes before the decoder would widen them
    codes = [clear]
    added = 0
    for i in indices:
        if added == limit:
            codes.append(clear)
            added = 0
        codes.append(i)
        added += 1
    codes.append(end)
    out = bytearray()
    buf = n = 0
    for c in codes:
        buf |= c << n
        n += size
        while n >= 8:
            out.append(buf & 255)
            buf >>= 8
            n -= 8
    if n:
        out.append(buf & 255)
    return bytes(out)


def _blocks(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 255):
        chunk = data[i:i + 255]
        out.append(len(chunk))
        out += chunk
    return bytes(out)
