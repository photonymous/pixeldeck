"""Reading and writing PNG with nothing but `zlib` and `struct`.

The reader handles every color type and bit depth in the PNG standard,
transparency (`tRNS`) and Adam7 interlacing, and returns an RGBA `Image`.
It never guesses: a file it cannot read raises `ImageError`.
"""

from __future__ import annotations

import struct
import zlib
from typing import List, Tuple

from .errors import ImageError
from .scale import enlarge_row
from .surface import Image

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def size(data: bytes) -> Tuple[int, int]:
    """Width and height from the header alone, without decoding."""
    if data[:8] != SIGNATURE or data[12:16] != b"IHDR" or len(data) < 24:
        raise ImageError("not a PNG file")
    return struct.unpack(">II", data[16:24])


MAX_PIXELS = 64 * 1024 * 1024     # a larger picture is refused, not decoded
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}     # each color type's samples a pixel
ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def _chunks(data: bytes):
    """(kind, body, crc, length) of each chunk after the signature, in
    order, up to IEND or the end of the data; a body or CRC the data ends
    inside is short (`length` is the body's as the chunk gives it)."""
    pos = 8
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        yield kind, data[pos + 8:pos + 8 + length], data[pos + 8 + length:pos + 12 + length], length
        if kind == b"IEND":
            return
        pos += 12 + length


def _header(body) -> Tuple[int, int, int, int, int, int]:
    """(width, height, bit depth, color type, interlace, channels) from an
    IHDR chunk's body, or ImageError for one this reader cannot read."""
    if body is None:
        raise ImageError("PNG file has no header")
    w, h, depth, ctype, _comp, _filt, interlace = struct.unpack(">IIBBBBB", body)
    channels = CHANNELS.get(ctype)
    if channels is None or depth not in (1, 2, 4, 8, 16) or w == 0 or h == 0:
        raise ImageError("unsupported PNG format")
    if w * h > MAX_PIXELS:
        raise ImageError("PNG picture is too large")
    return w, h, depth, ctype, interlace, channels


def _pixel(ctype: int, depth: int, palette: bytes, trns):
    """The function from a pixel's samples to (r, g, b, a), chosen once for
    the file: its color type, depth, palette and see-through color."""
    scale = 255 // ((1 << depth) - 1) if depth < 16 else 0

    def levels(s):
        return [v >> 8 for v in s] if depth == 16 else s if ctype == 3 else [v * scale for v in s]

    if ctype == 0:
        clear = struct.unpack(">H", trns[:2])[0] if trns is not None and len(trns) >= 2 else None

        def gray(s):
            g = levels(s)[0]
            return (g, g, g, 0 if s[0] == clear else 255)
        return gray
    if ctype == 2:
        clear = struct.unpack(">HHH", trns[:6]) if trns is not None and len(trns) >= 6 else None

        def rgb(s):
            v = levels(s)
            return (v[0], v[1], v[2], 0 if tuple(s) == clear else 255)
        return rgb
    if ctype == 3:
        def indexed(s):
            i = s[0]
            if 3 * i + 3 > len(palette):
                raise ImageError("PNG palette index out of range")
            a = trns[i] if trns is not None and i < len(trns) else 255
            return (palette[3 * i], palette[3 * i + 1], palette[3 * i + 2], a)
        return indexed
    if ctype == 4:
        def gray_alpha(s):
            v = levels(s)
            return (v[0], v[0], v[0], v[1])
        return gray_alpha

    def rgba(s):
        v = levels(s)
        return (v[0], v[1], v[2], v[3])
    return rgba


def read(data: bytes) -> Image:
    """The picture, or ImageError for anything this reader cannot read, a
    damaged file of any kind included."""
    try:
        return _read(data)
    except ImageError:
        raise
    except Exception as e:                 # running out of memory too
        raise ImageError("PNG file is damaged") from e


def _read(data: bytes) -> Image:
    if data[:8] != SIGNATURE:
        raise ImageError("not a PNG file")
    header = None
    palette = b""
    trns = None
    idat: List[bytes] = []
    for kind, body, _crc, length in _chunks(data):
        if len(body) != length:
            raise ImageError("PNG file is truncated")
        if kind == b"IHDR":
            header = body
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
    w, h, depth, ctype, interlace, channels = _header(header)
    stride = (w * channels * depth + 7) // 8
    most = h * (1 + stride) + (8 * h + 8 * (stride + 1) if interlace else 0)   # what the pixels can need
    try:
        raw = zlib.decompressobj().decompress(b"".join(idat), most + 1)
    except zlib.error as e:
        raise ImageError("PNG data is damaged") from e
    if len(raw) > most:
        raise ImageError("PNG data is damaged")
    bpp = max(1, channels * depth // 8)       # bytes per pixel, for filtering
    out = bytearray(4 * w * h)
    if interlace == 0 and depth == 8 and ctype in (2, 6) and trns is None:
        _fast_rgb(raw, w, h, channels, out)
        return Image(w, h, bytes(out))
    if interlace == 0 and depth == 8 and ctype == 3:
        _fast_indexed(raw, w, h, palette, trns, out)
        return Image(w, h, bytes(out))
    pixel = _pixel(ctype, depth, palette, trns)
    pos = 0
    for x0, y0, dx, dy in ADAM7 if interlace else ((0, 0, 1, 1),):
        pw, ph = (w - x0 + dx - 1) // dx, (h - y0 + dy - 1) // dy
        if not (pw and ph):
            continue
        stride = (pw * channels * depth + 7) // 8
        for row, line in enumerate(_scanlines(raw, pos, stride, ph, bpp)):
            y = y0 + row * dy
            for n, s in enumerate(_samples(line, pw, channels, depth)):
                o = 4 * (y * w + x0 + n * dx)
                out[o:o + 4] = bytes(pixel(s))
        pos += ph * (1 + stride)
    return Image(w, h, bytes(out))


def _scanlines(raw: bytes, pos: int, stride: int, rows: int, bpp: int):
    """The rows of a picture (or of an interlaced pass) starting at `pos`,
    each unfiltered: `stride` bytes after its filter byte."""
    prev = bytearray(stride)
    for _ in range(rows):
        if pos + 1 + stride > len(raw):
            raise ImageError("PNG data is truncated")
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        _unfilter(raw[pos], line, prev, bpp)
        pos += 1 + stride
        yield line
        prev = line


def _fast_rgb(raw: bytes, w: int, h: int, channels: int, out: bytearray) -> None:
    """8-bit RGB or RGBA, not interlaced: the common case, done by slices."""
    for y, line in enumerate(_scanlines(raw, 0, w * channels, h, channels)):
        o = 4 * w * y
        if channels == 4:
            out[o:o + 4 * w] = line
        else:
            row = bytearray(b"\xff" * (4 * w))
            row[0::4], row[1::4], row[2::4] = line[0::3], line[1::3], line[2::3]
            out[o:o + 4 * w] = row


def _fast_indexed(raw: bytes, w: int, h: int, palette: bytes, trns, out: bytearray) -> None:
    """8-bit indexed color, not interlaced (the usual pixel-art PNG): each
    row's indices become its red, green, blue and alpha bytes by four
    translation tables, made once."""
    colors = len(palette) // 3
    tables = [bytes(palette[3 * i + k] if i < colors else 0 for i in range(256)) for k in range(3)]
    tables.append(bytes((trns[i] if trns is not None and i < len(trns) else 255) if i < colors else 0
                        for i in range(256)))
    for y, line in enumerate(_scanlines(raw, 0, w, h, 1)):
        if max(line) >= colors:
            raise ImageError("PNG palette index out of range")
        o = 4 * w * y
        row = bytearray(4 * w)
        for k in range(4):
            row[k::4] = line.translate(tables[k])
        out[o:o + 4 * w] = row


def _unfilter(ftype: int, line: bytearray, prev: bytearray, bpp: int) -> None:
    n = len(line)
    if ftype == 0:
        return
    if ftype == 1:
        for i in range(bpp, n):
            line[i] = (line[i] + line[i - bpp]) & 255
    elif ftype == 2:
        for i in range(n):
            line[i] = (line[i] + prev[i]) & 255
    elif ftype == 3:
        for i in range(n):
            left = line[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
    elif ftype == 4:
        for i in range(n):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            if pa <= pb and pa <= pc:
                pr = a
            elif pb <= pc:
                pr = b
            else:
                pr = c
            line[i] = (line[i] + pr) & 255
    else:
        raise ImageError("PNG data is damaged")


def _samples(line: bytes, w: int, channels: int, depth: int) -> List[List[int]]:
    if depth == 8:
        return [list(line[i * channels:(i + 1) * channels]) for i in range(w)]
    if depth == 16:
        return [[(line[2 * (i * channels + c)] << 8) | line[2 * (i * channels + c) + 1]
                 for c in range(channels)] for i in range(w)]
    per = 8 // depth
    mask = (1 << depth) - 1
    vals = []
    for i in range(w * channels):
        byte = line[i // per]
        shift = 8 - depth * (i % per + 1)
        vals.append((byte >> shift) & mask)
    return [vals[i * channels:(i + 1) * channels] for i in range(w)]


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def _chunk(kind: bytes, body: bytes) -> bytes:
    return (struct.pack(">I", len(body)) + kind + body
            + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))


def _write(w: int, h: int, data: bytes, channels: int, ctype: int, level: int, extra=()) -> bytes:
    stride = channels * w
    raw = b"".join(b"\0" + data[y * stride:(y + 1) * stride] for y in range(h))
    return (SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, level))
            + b"".join(_chunk(kind, body) for kind, body in extra) + _chunk(b"IEND", b""))


def write_rgb(w: int, h: int, rgb: bytes, level: int = 6) -> bytes:
    """An 8-bit RGB PNG from w*h*3 bytes."""
    return _write(w, h, rgb, 3, 2, level)


def write_rgba(img: Image, level: int = 6, extra=()) -> bytes:
    """An 8-bit RGBA PNG. `extra`: (kind, body) chunks of its own, after
    the pixels: a private ancillary kind (lower-case first and second
    letters) is passed over by every other program."""
    return _write(img.w, img.h, img.data, 4, 6, level, extra)


def chunk(data: bytes, kind: bytes):
    """The body of the first chunk of this kind in a PNG, or None if it has
    none, or the file or that chunk is damaged (its CRC does not match)."""
    if data[:8] != SIGNATURE:
        return None
    for k, body, crc, length in _chunks(data):
        if len(body) != length or len(crc) != 4:
            return None
        if k == kind:
            ok = struct.unpack(">I", crc)[0] == zlib.crc32(k + body) & 0xFFFFFFFF
            return body if ok else None
    return None


def scale_rgb(w: int, h: int, rgb: bytes, k: int) -> bytes:
    """Every pixel becomes a k x k block: the whole-number export scale."""
    rows = []
    for y in range(h):
        rows.extend([bytes(enlarge_row(rgb[3 * w * y:3 * w * (y + 1)], k))] * k)
    return b"".join(rows)
