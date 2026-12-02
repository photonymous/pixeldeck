"""Reading and writing GIF, still or animated, with a small LZW decoder and
encoder.

Frames are read fully composited at the size of the GIF's logical screen,
as RGBA `Image`s, each with its delay in milliseconds. Disposal methods,
transparency, local color tables and interlacing are honored. Writing
keeps every color exactly, or refuses (a GIF holds 256 in a frame).
"""

from __future__ import annotations

import struct
from typing import List, Sequence, Tuple

from .fewcolors import MOST
from .geom import clamp
from .errors import ImageError
from .surface import Image


SIGNATURES = (b"GIF87a", b"GIF89a")
MAX_PIXELS = 16 * 1024 * 1024     # a larger logical screen, or frame, is refused
MAX_BYTES = 256 * 1024 * 1024     # all its frames decoded, at 4 bytes a pixel: a GIF that needs more is refused


def size(data: bytes) -> Tuple[int, int]:
    if data[:6] not in SIGNATURES or len(data) < 10:
        raise ImageError("not a GIF file")
    return struct.unpack("<HH", data[6:10])


def read(data: bytes) -> Tuple[List[Image], List[int]]:
    """(frames, delays in ms). A still GIF has one frame."""
    return _guarded(_read, data)


def first(data: bytes) -> Tuple[Image, int]:
    """(its first frame, how many frames it has): for a preview, without
    decoding the rest."""
    frames, delays = _guarded(lambda d: _read(d, first_only=True), data)
    return frames[0], len(delays)


def _guarded(read, data: bytes):
    try:
        return read(data)
    except ImageError:
        raise
    except (IndexError, struct.error) as e:
        raise ImageError("GIF file is damaged or truncated") from e
    except Exception as e:                 # anything else a damaged file can cause, running out of memory too
        raise ImageError("GIF file is damaged or too large") from e


def _sub_blocks(data: bytes, pos: int) -> Tuple[List[bytes], int]:
    """The data sub-blocks from `pos` up to their empty terminator, and the
    position after it."""
    out = []
    while True:
        n = data[pos]
        pos += 1
        if n == 0:
            return out, pos
        out.append(data[pos:pos + n])
        pos += n


def _color_table(data: bytes, pos: int, flags: int):
    """(the color table at `pos` if `flags` says there is one, else None;
    the position after it)."""
    if not flags & 0x80:
        return None, pos
    n = 3 << ((flags & 7) + 1)
    return data[pos:pos + n], pos + n


def _compose(canvas: bytearray, sw: int, sh: int, indices, frame: Tuple[int, int, int, int], table,
             transparent) -> None:
    """A frame's indices painted on the canvas, `sw` by `sh`, at its place
    `frame` (x, y, w, h): its see-through index and indices past the table
    leave the canvas as it is; what falls off the canvas is cut off."""
    ix, iy, iw, ih = frame
    ncolors = len(table) // 3
    for y in range(ih):
        ty = iy + y
        if ty >= sh:
            break
        for x in range(iw):
            tx = ix + x
            if tx >= sw:
                break
            k = y * iw + x
            if k >= len(indices):
                break
            c = indices[k]
            if c == transparent or c >= ncolors:
                continue
            o = 4 * (ty * sw + tx)
            canvas[o:o + 4] = bytes((table[3 * c], table[3 * c + 1], table[3 * c + 2], 255))


def _read(data: bytes, first_only: bool = False) -> Tuple[List[Image], List[int]]:
    """`first_only`: the first frame decoded, the others only counted (one
    delay each)."""
    if data[:6] not in SIGNATURES:
        raise ImageError("not a GIF file")
    sw, sh, flags, _bg, _aspect = struct.unpack("<HHBBB", data[6:13])
    if sw == 0 or sh == 0 or sw * sh > MAX_PIXELS:
        raise ImageError("GIF size is not usable")
    gct, pos = _color_table(data, 13, flags)
    canvas = bytearray(4 * sw * sh)        # transparent
    frames: List[Image] = []
    delays: List[int] = []
    delay, transparent, disposal = 0, None, 0
    while pos < len(data):
        block = data[pos]
        pos += 1
        if block == 0x3B:                      # trailer
            break
        if block == 0x21:                      # extension
            label = data[pos]
            sub, pos = _sub_blocks(data, pos + 1)
            if label == 0xF9 and sub and len(sub[0]) >= 4:
                packed, d, t = struct.unpack("<BHB", sub[0][:4])
                delay = d * 10
                disposal = (packed >> 2) & 7
                transparent = t if packed & 1 else None
            continue
        if block != 0x2C:
            raise ImageError("GIF file is damaged")
        ix, iy, iw, ih, iflags = struct.unpack("<HHHHB", data[pos:pos + 9])
        table, pos = _color_table(data, pos + 9, iflags)
        table = table if table is not None else gct
        if table is None:
            raise ImageError("GIF frame has no color table")
        if iw * ih > MAX_PIXELS:
            raise ImageError("GIF frame is too large")
        if 4 * sw * sh * (len(frames) + 1) > MAX_BYTES and not (first_only and frames):
            raise ImageError(f"GIF is too large: more than {len(frames)} frames of {sw}x{sh}")
        min_code = data[pos]
        chunks, pos = _sub_blocks(data, pos + 1)
        if first_only and frames:
            delays.append(delay)
            continue
        indices = _lzw(b"".join(chunks), min_code, iw * ih)
        if iflags & 0x40:
            indices = _deinterlace(indices, iw, ih)
        before = bytes(canvas) if disposal == 3 else None
        _compose(canvas, sw, sh, indices, (ix, iy, iw, ih), table, transparent)
        frames.append(Image(sw, sh, bytes(canvas)))
        delays.append(delay)
        if disposal == 2:                      # back to see-through, where the frame was
            for y in range(iy, min(iy + ih, sh)):
                o = 4 * (y * sw + ix)
                n = 4 * clamp(sw - ix, 0, iw)
                canvas[o:o + n] = bytes(n)
        elif disposal == 3 and before is not None:     # back to what was there before it
            canvas[:] = before
        delay, transparent, disposal = 0, None, 0
    if not frames:
        raise ImageError("GIF file has no pictures")
    return frames, delays


def _lzw(data: bytes, min_code: int, count: int) -> bytearray:
    if not 2 <= min_code <= 11:
        raise ImageError("GIF data is damaged")
    clear = 1 << min_code
    end = clear + 1
    size = min_code + 1
    table: List[bytes] = [bytes((i,)) for i in range(clear)] + [b"", b""]
    out = bytearray()
    prev = None
    bitbuf = bitcount = 0
    pos = 0
    n = len(data)
    while len(out) < count:
        while bitcount < size and pos < n:
            bitbuf |= data[pos] << bitcount
            bitcount += 8
            pos += 1
        if bitcount < size:
            break
        code = bitbuf & ((1 << size) - 1)
        bitbuf >>= size
        bitcount -= size
        if code == clear:
            size = min_code + 1
            table = table[:clear + 2]
            prev = None
            continue
        if code == end:
            break
        if prev is None:
            if code >= len(table):
                raise ImageError("GIF data is damaged")
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        elif code == len(table):
            entry = prev + prev[:1]
            table.append(entry)
        else:
            raise ImageError("GIF data is damaged")
        out += entry
        prev = entry
        if len(table) == (1 << size) and size < 12:
            size += 1
    return out


def _deinterlace(indices: bytearray, w: int, h: int) -> bytearray:
    out = bytearray(w * h)
    rows = []
    for start, step in ((0, 8), (4, 8), (2, 4), (1, 2)):
        rows.extend(range(start, h, step))
    for n, y in enumerate(rows):
        out[y * w:(y + 1) * w] = indices[n * w:(n + 1) * w]
    return out


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
class TooManyColors(ImageError):
    """A frame has more colors than a GIF can hold (256, see-through
    counting as one)."""

    def __init__(self, frame: int, count: int, clear: bool):
        self.frame, self.count, self.clear = frame, count, clear
        super().__init__(f"frame {frame + 1} has {count} colors")


MAX_COLORS = MOST        # a GIF's color table holds at most this many
MIN_DELAY_CS = 2          # viewers slow down anything quicker than 20 ms to 100 ms


def write(frames: Sequence[Image], times_ms: Sequence[int], loop: bool = True) -> bytes:
    """A GIF of these frames, all the same size, each shown for its time in
    milliseconds (kept to whole hundredths of a second, at least two).
    `loop`: it plays again and again; otherwise once. A pixel is see-through
    when its alpha is below 128, and solid in its own color otherwise.

    Colors are kept exactly: one table for every frame when they share 256
    colors or fewer, otherwise a table for each frame. Raises
    TooManyColors for a frame of more. The pixels are LZW compressed."""
    if not frames:
        raise ValueError("a GIF needs at least one frame")
    w, h = frames[0].size
    if any(f.size != (w, h) for f in frames) or not (0 < w < 65536 and 0 < h < 65536):
        raise ValueError("frames of a GIF are one size, and under 65536 pixels a side")
    pixels = [_solid(f.data) for f in frames]
    used = []
    for n, px in enumerate(pixels):
        colors = set(px)
        clear = None in colors
        if len(colors) > MAX_COLORS:
            raise TooManyColors(n, len(colors), clear)
        used.append(colors)
    everything = set().union(*used)
    shared = _table(everything) if len(everything) <= MAX_COLORS else None
    out = bytearray(b"GIF89a")
    if shared is not None:
        out += struct.pack("<HHBBB", w, h, 0x80 | (shared[1] - 1), 0, 0) + shared[0]
    else:
        out += struct.pack("<HHBBB", w, h, 0, 0, 0)
    if loop and len(frames) > 1:
        out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"     # again and again
    for px, colors, ms in zip(pixels, used, times_ms):
        table, bits, index = shared if shared is not None else _table(colors)
        clear = index.get(None)
        cs = clamp((int(ms) + 5) // 10, MIN_DELAY_CS, 0xFFFF)
        # Each frame is whole and is cleared before the next (disposal 2),
        # so what is see-through in one frame never shows the one before.
        out += b"\x21\xf9\x04" + struct.pack("<BHB", (2 << 2) | (clear is not None),
                                             cs, clear or 0) + b"\x00"
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0 if shared is not None else 0x80 | (bits - 1))
        if shared is None:
            out += table
        out.append(bits)
        out += _blocks(_compress(bytes(index[p] for p in px), bits))
        out.append(0)
    out.append(0x3B)
    return bytes(out)


def _solid(rgba: bytes) -> List:
    """Each pixel as an (r, g, b) tuple, or None where it is see-through."""
    return [rgba[i:i + 3] if rgba[i + 3] >= 128 else None for i in range(0, len(rgba), 4)]


def _table(colors):
    """(color table bytes, code size, {color: index}) for these colors;
    see-through (None) gets the last index."""
    solid = sorted(c for c in colors if c is not None)
    index = {c: n for n, c in enumerate(solid)}
    if None in colors:
        index[None] = len(solid)
    bits = 2
    while (1 << bits) < len(index):
        bits += 1
    table = b"".join(solid) + bytes(3 * ((1 << bits) - len(solid)))
    return table, bits, index


def _compress(indices: bytes, min_code: int) -> bytes:
    """GIF's variable-width LZW: codes grow from min_code + 1 bits to 12, and
    a clear code starts the table again when it is full."""
    clear, end = 1 << min_code, (1 << min_code) + 1
    out = bytearray()
    size = min_code + 1
    buf, nbits = clear, size                  # every stream starts with a clear code
    table = {}
    nxt = end + 1
    it = iter(indices)
    prefix = next(it)
    for c in it:
        key = (prefix << 8) | c
        code = table.get(key)
        if code is not None:
            prefix = code
            continue
        buf |= prefix << nbits
        nbits += size
        while nbits >= 8:
            out.append(buf & 255)
            buf >>= 8
            nbits -= 8
        if nxt < 4096:
            table[key] = nxt
            nxt += 1
            if nxt > (1 << size) and size < 12:
                size += 1
        else:
            buf |= clear << nbits
            nbits += size
            table = {}
            nxt = end + 1
            size = min_code + 1
        prefix = c
    buf |= prefix << nbits
    nbits += size
    # Reading that last code, the decoder adds an entry to its table, and
    # may widen its codes for the next one: the end code.
    if nxt == (1 << size) and size < 12:
        size += 1
    buf |= end << nbits
    nbits += size
    while nbits > 0:
        out.append(buf & 255)
        buf >>= 8
        nbits -= 8
    return bytes(out)


def _blocks(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 255):
        chunk = data[i:i + 255]
        out.append(len(chunk))
        out += chunk
    return bytes(out)
