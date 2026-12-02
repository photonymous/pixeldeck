#!/usr/bin/env python3
"""The program's icon, from its drawings.

    python3 devtools/icons.py

The icon is drawn by hand at 16, 32 and 48 pixels (`icons/`: a deck of
slides fanned out, its edges in pixel steps). This writes what the program and the installer use into
`pixeldeck/data/icons/`:

    pixeldeck-16.png, -32.png, -48.png    the drawings, as they are
    pixeldeck-64.png, -128.png, -256.png  the 32 enlarged 2x, 4x and 8x
    pixeldeck.ico                         16, 32, 48 and 256, for Windows

Larger sizes are whole-number enlargements, never resampled, so every
pixel stays a sharp block. The .ico holds each size as a PNG, as Windows
reads since Vista. `tests/unit/test_icons.py` fails while the files differ
from what this makes.
"""

from __future__ import annotations

import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pixeldeck.pixels import png                      # noqa: E402
from pixeldeck.pixels.surface import Image            # noqa: E402

SOURCE = os.path.join(ROOT, "icons")
OUT = os.path.join(ROOT, "pixeldeck", "data", "icons")
DRAWN = (16, 32, 48)
ENLARGED = {64: (32, 2), 128: (32, 4), 256: (32, 8)}
ICO = (16, 32, 48, 256)


def drawing(size: int) -> Image:
    with open(os.path.join(SOURCE, f"pixeldeck-{size}.png"), "rb") as fp:
        img = png.read(fp.read())
    assert (img.w, img.h) == (size, size), f"icons/pixeldeck-{size}.png is {img.w}x{img.h}"
    return img


def enlarged(img: Image, k: int) -> Image:
    rows = []
    for y in range(img.h):
        row = b"".join(img.data[4 * (img.w * y + x):4 * (img.w * y + x + 1)] * k for x in range(img.w))
        rows.append(row * k)
    return Image(img.w * k, img.h * k, b"".join(rows))


def files() -> dict:
    """{file name: its bytes}, everything this writes."""
    pngs = {size: png.write_rgba(drawing(size), 9) for size in DRAWN}
    for size, (base, k) in ENLARGED.items():
        pngs[size] = png.write_rgba(enlarged(drawing(base), k), 9)
    out = {f"pixeldeck-{size}.png": data for size, data in pngs.items()}
    entries, offset = [], 6 + 16 * len(ICO)
    for size in ICO:
        data = pngs[size]
        entries.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    out["pixeldeck.ico"] = struct.pack("<HHH", 0, 1, len(ICO)) + b"".join(entries) + \
        b"".join(pngs[size] for size in ICO)
    return out


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    for name, data in files().items():
        with open(os.path.join(OUT, name), "wb") as fp:
            fp.write(data)
        print(f"wrote pixeldeck/data/icons/{name} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
