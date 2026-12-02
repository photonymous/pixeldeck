"""The program's icon (devtools/icons.py): the drawings at 16, 32
and 48 pixels, and the larger sizes made from the 32 by whole-number
enlargement alone, each pixel a block, never resampled."""

import os
import struct

from devtools import icons
from pixeldeck.pixels import png

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "pixeldeck", "data", "icons")


def read(name):
    with open(os.path.join(DATA, name), "rb") as fp:
        return fp.read()


def pictures(name, data):
    """What a PNG or the .ico holds, its PNGs decoded: compared so, not
    byte for byte, as zlib-ng (Python on Windows since 3.14) compresses the
    same pixels into other bytes than zlib does."""
    if name.endswith(".png"):
        return png.read(data)
    out = [data[:6]]
    for n in range(struct.unpack_from("<HHH", data)[2]):
        *entry, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * n)
        out.append((entry, png.read(data[offset:offset + length])))
    return out


def test_the_icon_files_are_what_the_drawings_make():
    for name, data in icons.files().items():
        assert pictures(name, read(name)) == pictures(name, data), "run: python3 devtools/icons.py"


def test_the_drawn_sizes_are_the_drawings_and_the_larger_ones_are_nearest_neighbor_blocks_of_the_32():
    for size in icons.DRAWN:
        assert png.read(read(f"pixeldeck-{size}.png")).data == icons.drawing(size).data
    src = icons.drawing(32)
    for size, (base, k) in icons.ENLARGED.items():
        assert base == 32
        big = png.read(read(f"pixeldeck-{size}.png"))
        assert (big.w, big.h) == (size, size) == (32 * k, 32 * k)
        assert all(big.pixel(x, y) == src.pixel(x // k, y // k) for y in range(size) for x in range(size))


def test_the_windows_icon_holds_four_sizes_as_png():
    data = read("pixeldeck.ico")
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind, count) == (0, 1, len(icons.ICO))
    for n, size in enumerate(icons.ICO):
        w, h, _c, _r, _planes, _bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * n)
        assert (w, h) == (size % 256, size % 256)
        img = png.read(data[offset:offset + length])
        assert (img.w, img.h) == (size, size)


def test_the_icons_ship_with_the_program():
    with open(os.path.join(DATA, "..", "..", "..", "pyproject.toml"), encoding="utf-8") as fp:
        assert '"data/icons/*"' in fp.read()
