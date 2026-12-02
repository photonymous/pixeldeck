"""Comparing frames, and the expected / actual / difference picture written
when they differ (at 6x, side by side)."""

from __future__ import annotations

import os

from pixeldeck.pixels import png

W, H = 320, 180
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "failures")


def count_diff(a: bytes, b: bytes) -> int:
    if a == b:
        return 0
    return sum(1 for i in range(0, len(a), 3) if a[i:i + 3] != b[i:i + 3])


def first_diffs(a: bytes, b: bytes, n: int = 5):
    out = []
    for i in range(0, len(a), 3):
        if a[i:i + 3] != b[i:i + 3]:
            p = i // 3
            out.append((p % W, p // W, tuple(a[i:i + 3]), tuple(b[i:i + 3])))
            if len(out) >= n:
                break
    return out


def write_diff(name: str, expected: bytes, actual: bytes, scale: int = 6) -> str:
    """expected | actual | difference (differing pixels in magenta)."""
    gap = 4
    w = 3 * W + 2 * gap
    rows = []
    for y in range(H):
        e = expected[3 * W * y:3 * W * (y + 1)]
        a = actual[3 * W * y:3 * W * (y + 1)]
        d = bytearray()
        for x in range(W):
            if e[3 * x:3 * x + 3] == a[3 * x:3 * x + 3]:
                v = e[3 * x:3 * x + 3]
                d += bytes(c // 4 for c in v)
            else:
                d += b"\xff\x00\xff"
        rows.append(e + b"\x30\x30\x30" * gap + a + b"\x30\x30\x30" * gap + bytes(d))
    rgb = png.scale_rgb(w, H, b"".join(rows), scale)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{name}.png")
    with open(path, "wb") as fp:
        fp.write(png.write_rgb(w * scale, H * scale, rgb, level=1))
    return path
